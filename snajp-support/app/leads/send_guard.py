"""De sex spärrar varje utskick passerar innan det får lämna huset.

**Ta inte bort en regel härifrån utan att läsa varför den finns.** Varje regel
har sitt skäl skrivet på plats, och skälet är i fem fall av sex juridiskt eller
ekonomiskt, inte estetiskt. Nästa person som frestas ta bort en spärr ska möta
motivet i samma skärmbild som koden.

## Varför det här är ren logik utan I/O

Samma val som `send_decision.py` gjorde, av samma skäl: det här är exakt det
som avgör om ett mejl går till en riktig människa, och det ska gå att testa
fullständigt utan en databas, utan en klocka och utan en mejlserver. Anroparen
samlar in fakta; den här modulen dömer.

Följden är att `TenantHistorik` måste fyllas i korrekt av anroparen. Fälten
har därför inga defaults — ett glömt fält blir ett TypeError vid anropet, inte
en spärr som tyst betedde sig som om historiken var tom.

## Ordningen mellan reglerna är inte godtycklig

Först det som ALDRIG får skickas (samtycke och uteslutning), sedan det som är
fel i innehållet, sedan det som bara är fel i tiden, sist granskningskön. En
kontroll som svarar "vänta till imorgon" på ett mejl som aldrig borde skickas
hade dolt ett regelbrott bakom en fördröjning.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

STOCKHOLM = ZoneInfo("Europe/Stockholm")

#: Åtgärder guarden kan besluta om.
SKICKA = "skicka"
GRANSKA = "granska"
BLOCKERA = "blockera"
KOLA_OM = "köa_om"

# -- Regel 5:s tal, samlade så att de går att läsa på ett ställe -------------

#: Domänuppvärmning. En ny avsändardomän som börjar med hundra mejl om dagen
#: hamnar i skräpposten permanent — mottagarnas filter lär sig av volymkurvan,
#: inte av innehållet. Tjugo om dagen i två veckor är den kurva en riktig
#: verksamhet har.
UPPVARMNING_DAGAR = 14
UPPVARMNING_TAK_PER_DAG = 20

#: Upptrappningen efter uppvärmningen, flack sedan 2026-10-24 (Sebbe):
#: dagens tak är den största dagsvolymen de senaste sju dagarna plus
#: UPPTRAPPNING_STEG, aldrig under uppvärmningens golv och aldrig över
#: TAK_PER_DAG. Ersätter dubblingen från 2026-10-21 (20 → 40 → 80 → 160),
#: som släppte ut ~600 kallmejl på några dagar från en domän nästan utan
#: svar: 2 mänskliga svar av 600 och knappt några autosvar tydde på att
#: filtren slutat släppa in dem (docs/UTSKICK-SVARSFREKVENS-DIAGNOS-2026-10-24.md).
#: Sju dagars fönster, så att en helg inte nollställer kurvan.
UPPTRAPPNING_STEG = 5
UPPTRAPPNING_FONSTER_DAGAR = 7
#: Tak per dag och tenant oavsett historik. 100 sedan 2026-11-16 (Sebbe: "100
#: är takt per dag, börja med de äldre utskicken"; förut 50). Upptrappningen
#: ovan gäller fortfarande, så taket nås fem mejl om dagen i taget och aldrig
#: med ett hopp: hoppet var det som skickade 600 mejl i skräpposten i oktober.
#: Mejlen sprids dessutom över morgonen, ett i minuten (scheduler.TAKT_SEKUNDER).
TAK_PER_DAG = 100

#: Leveransstoppet (regel 5e, Sebbe 2026-10-24). Studsar och klagomål kommer
#: från Resends webhook (api/sending_domains_api.py) och, för utskick som gått
#: genom kundens kopplade inkorg, från leveransrapporterna i samma inkorg
#: (email_pipeline/studs.py, 2026-12-15). Över gränserna står ALLA
#: tenantens utskick still tills händelserna är äldre än fönstret: en domän som
#: fortsätter skicka med hög studs eller klagomål blir spärrad, och en spärr
#: går inte att överklaga. Gränserna är leverantörernas egna (Google: under
#: 0,1 % klagomål; studs över några procent läses som en köpt lista).
LEVERANS_FONSTER_DAGAR = 14
STUDS_GRANS = 0.03
KLAGOMAL_GRANS = 0.001
#: Studsandelen bedöms först med så här många skickade i fönstret: två
#: studsar av de tio första är inte en trend. Klagomål räknas från första.
STUDS_MIN_UNDERLAG = 20

#: Ett företag kontaktas högst en gång per kvartal. Det är inte en artighet:
#: upprepade kallmejl till samma bolag är den enskilt vanligaste orsaken till
#: att en avsändardomän blir spärrad, och den kunden är då förlorad för alla
#: våra tenants som delar infrastruktur.
KARENS_DAGAR_PER_FORETAG = 90

#: Kontorstid, svensk tid. Ett kallmejl klockan 03:14 läses som maskinellt
#: även när texten är bra.
TIDIGAST_TIMME = 8
SENAST_TIMME = 17

#: De tre första utskicken för en ny tenant granskas alltid av en människa.
GRANSKADE_FORSTA_UTSKICK = 3


@dataclass(frozen=True)
class Avsandare:
    """Hyreskundens identitet. Alla tre fälten är lagkrav i sidfoten."""

    foretagsnamn: str
    orgnr: str
    postadress: str
    #: Kunden har valt den minimala foten (utskicksfot.minimalfot, Anton
    #: 2026-12-11): bolaget, org.nr, policylänken och avregistreringen. Regel 4
    #: godtar då policylänken i stället för stycket om personuppgifter.
    minimal_fot: bool = False


@dataclass(frozen=True)
class Utskick:
    mottagare: str
    amne: str
    brodtext: str
    #: Normaliserad företagsidentitet (org.nr om det finns, annars domänen).
    #: Används för karensregeln — inte mottagaradressen, eftersom ett bolag
    #: som byter kontaktperson annars hade fått ett nytt mejl dagen efter.
    foretagsnyckel: str
    #: True när mottagaradressen är personlig (`anna@`, `fornamn.efternamn@`)
    #: snarare än funktionell. Sätts av `Prospect.epost_ar_personlig`.
    personlig_adress: bool
    #: Skicka nu ur kön (Anton 2026-10-10): en människa har valt att mejlet
    #: går direkt. Bara kontorstiden (regel 5a) släpps; övriga spärrar gäller.
    direkt: bool = False
    #: Ett kampanjutskick till kundens befintliga lista (migration 114, Anton
    #: 2026-10-25), inget kallmejl: regel 3 släpper det till egna kunder och
    #: redan kontaktade. Avregistreringen gäller alltid.
    kampanj: bool = False


@dataclass(frozen=True)
class Leveransutfall:
    """Skickade, studsade och klagomål de senaste LEVERANS_FONSTER_DAGAR.

    Studsade och klagomål räknas bland de skickade i fönstret, så andelen
    går att läsa direkt."""

    skickade: int
    studsade: int
    klagomal: int


@dataclass(frozen=True)
class TenantHistorik:
    skickade_totalt: int
    skickade_idag: int
    tenant_alder_dagar: int
    #: Största antal skickade på EN dag de senaste sju dagarna
    #: (UPPTRAPPNING_FONSTER_DAGAR), svensk kalenderdag, innevarande dag
    #: ORÄKNAD — med dagens skickade inräknade hade taket jagat sin egen
    #: svans och aldrig bundit. Underlaget för upptrappningstaket i regel 5d.
    #: Inget default, som resten av fälten: ett glömt fält ska bli ett
    #: TypeError, inte en tyst tom historik.
    storsta_dagsvolym: int
    #: Underlaget för leveransstoppet (regel 5e). Inget default, som resten.
    leverans: Leveransutfall
    senaste_kontakt_med_foretaget: datetime | None
    #: Adresser som avregistrerat sig. Gäller HELA tenanten, inte kampanjen.
    suppressions: frozenset[str]
    #: Adresser som redan kontaktats.
    tidigare_kontaktade: frozenset[str]
    #: Kundens egen kundlista — befintliga kunder ska inte kallmejlas.
    egna_kunder: frozenset[str]


@dataclass(frozen=True)
class GuardBeslut:
    atgard: str
    regel: str | None
    skal: str
    #: Underorsaken när en regel kan stoppa av flera skäl (regel 1 och 2).
    #: Paret (regel, orsak) slås upp i beredskap.SPARR_KRAV, som säger vilket
    #: av kundens krav som åtgärdar stoppet (INV-SPARR-001).
    orsak: str | None = None
    #: Skälet på engelska. Sändaren skriver det som `send_guard_skal_en` på
    #: köposten, som de nyare spärrarna (testläget, mejlvalet): varje text
    #: kunden ser finns på båda språken (granskningen av P1, 2026-12-05).
    skal_en: str | None = None

    @property
    def tillaten(self) -> bool:
        return self.atgard == SKICKA


def check_send_guard(
    *,
    avsandare: Avsandare,
    utskick: Utskick,
    historik: TenantHistorik,
    nu: datetime,
) -> GuardBeslut:
    """Kör alla sex reglerna i ordning och returnerar FÖRSTA avvikelsen."""
    for regel in (
        _regel_3_suppression,
        _regel_1_avsandaridentifikation,
        _regel_2_avregistrering,
        _regel_4_personuppgiftsflagga,
        _regel_5_volymtak,
        _regel_6_granskningsko,
    ):
        beslut = regel(avsandare=avsandare, utskick=utskick, historik=historik, nu=nu)
        if beslut is not None:
            return beslut

    return GuardBeslut(SKICKA, None, "Alla sex spärrar godkände utskicket.")


# -- Regel 1 ----------------------------------------------------------------


def _regel_1_avsandaridentifikation(*, avsandare, utskick, historik, nu) -> GuardBeslut | None:
    """Företagsnamnet i varje mejls sidfot (org.nr och adress när de finns).

    VARFÖR: marknadsföringslagen kräver att avsändaren går att identifiera, och
    e-handelslagen kräver organisationsnummer. Kravet gäller HYRESKUNDEN, inte
    Snajp — det är deras produkt som säljs, och en mottagare som vill klaga
    ska nå dem, inte oss.

    Kontrollen görs på den färdiga brödtexten och inte på en mall, eftersom
    det är brödtexten som skickas. En mall som är rätt hjälper inte om
    sammanslagningen tappade fältet.
    """
    # Antons beslut 2026-10-10 (docs/BESLUT.md): org.nr och postadress får
    # aldrig stoppa ett utskick. Foten bär dem när kundregistret har dem
    # (leads_tools.lagstadgad_fot); spärren kräver bara att avsändaren går att
    # identifiera med namn.
    namn = avsandare.foretagsnamn
    if not str(namn).strip():
        return GuardBeslut(
            BLOCKERA,
            "1_avsandaridentifikation",
            "Företagsnamnet saknas. Marknadsföringslagen kräver att mottagaren ser "
            "vem som skriver. Fyll i det under Inställningar › Företaget.",
            orsak="foretagsnamn",
            skal_en="The company name is missing. The Swedish Marketing Act requires that "
            "the recipient can see who is writing. Fill it in under Settings › Company.",
        )
    if _normaliserad(namn) not in _normaliserad(utskick.brodtext):
        return GuardBeslut(
            BLOCKERA,
            "1_avsandaridentifikation",
            "Mejlet saknar den lagstadgade foten med företagsnamnet. Foten läggs på "
            "av Snajp; godkänn utkastet igen, och hör av er till Snajp om det stoppas på nytt.",
            orsak="fot",
            skal_en="The email lacks the statutory footer with the company name. Snajp adds "
            "the footer; approve the draft again, and contact Snajp if it is stopped once more.",
        )
    return None


# -- Regel 2 ----------------------------------------------------------------

#: En avregistreringslänk ska vara en länk, inte en uppmaning att svara på
#: mejlet. "Svara STOPP" lägger arbetet på mottagaren och går inte att
#: verifiera maskinellt.
_OPT_OUT_MONSTER = re.compile(
    r"https?://\S*(avregistrera|avanmal|unsubscribe|optout|opt-out)\S*"
    # Den korta länken (P3, utskicksfot.avregistreringslank): värden, /a/ och
    # en kod (16 tecken base32 eller äldre 32 hex), inget mer i sökvägen.
    r"|https?://[^\s/]+/a/(?-i:[a-z2-7]{16}|[0-9a-f]{32})(?![A-Za-z0-9/])",
    re.IGNORECASE,
)

#: De två formerna var för sig: den med ordet (vilken värd som helst, som förut) och den
#: korta, med värden fångad så att regel 2 kan kräva den publika adressens värd.
_OPT_OUT_ORD = re.compile(r"https?://\S*(avregistrera|avanmal|unsubscribe|optout|opt-out)\S*", re.IGNORECASE)
_OPT_OUT_KORT = re.compile(
    r"https?://(?P<vard>[^\s/]+)/a/(?-i:[a-z2-7]{16}|[0-9a-f]{32})(?![A-Za-z0-9/])", re.IGNORECASE
)


def har_avregistreringslank(text: str, bas_url: str | None = None) -> bool:
    """Bär texten en avregistreringslänk? Den korta formen `/a/<kod>` godtas bara på
    den publika adressens värd (`publik_bas_url`, granskningen 2026-12-06): formen
    ensam släppte igenom vilken länk som helst, till exempel en artikel på
    `medium.com/a/<16 bokstäver>`. Utan `bas_url` läses inställningen; är den tom
    finns ingen värd att jämföra med och formen räcker, som förut."""
    if _OPT_OUT_ORD.search(text or ""):
        return True
    if bas_url is None:
        from ..config import get_settings

        bas_url = get_settings().publik_bas_url
    from urllib.parse import urlsplit

    var = urlsplit(str(bas_url or "").strip()).netloc.lower()
    return any(not var or m.group("vard").lower() == var for m in _OPT_OUT_KORT.finditer(text or ""))

#: Länken till avsändarens integritetspolicy. Två sätt att träffa: ett
#: policyord i själva URL:en (integritetspolicy, privacy, …), eller ett
#: policyord på SAMMA rad som en länk — det senare för kunder vars
#: policysida heter något annat (/om-oss/policy). Utskicksfoten skriver
#: raden "Hur <kund> behandlar personuppgifter: <url>" och träffar alltid.
#: Sedan 2026-12-11 samma ord på raden som i adressen: en kund som skriver
#: sin egen fot och kallar länken "Integritetspolicy" stoppades annars när
#: adressen inte sa det (leads/egen_fot.py prövar raden mot det här mönstret).
_POLICYORD = r"integritet|privacy|personuppgift|dataskydd|gdpr"
_POLICY_MONSTER = re.compile(
    rf"https?://\S*({_POLICYORD})\S*"
    rf"|({_POLICYORD})[^\n]*https?://\S+",
    re.IGNORECASE,
)


def har_policylank(brodtext: str) -> bool:
    """Sant när texten bär en länk till avsändarens integritetspolicy som
    regel 2 godtar. Samma predikat avgör kravet `policylank` i beredskapen
    (leads/beredskap.py: `policylank_duger`), så att kunden aldrig får höra
    "uppfyllt" om en länk som spärren sedan stoppar."""
    return bool(_POLICY_MONSTER.search(brodtext))


def _regel_2_avregistrering(*, avsandare, utskick, historik, nu) -> GuardBeslut | None:
    """Fungerande opt-out-länk OCH integritetspolicylänk i varje mejl.

    VARFÖR opt-out: utan den finns ingen laglig väg ut ur utskicken, och en
    mottagare som inte kan avregistrera sig anmäler i stället. En klick ska
    skriva till `suppressions` och gälla OMEDELBART för hela tenanten — inte
    bara den kampanjen. Det sistnämnda är det vanliga felet: en avregistrering
    som bara gäller en kampanj betyder att samma person får nästa kampanj, och
    då är löftet i mejlet ett brutet löfte.

    VARFÖR policylänken (tillagd 2026-09-20, sedan 2026-10-24 bara vid en
    personlig adress): art. 14-styckena i foten rymmer
    inte allt art. 14.2 kräver — lagringstid, mottagarkategorier, rätten att
    klaga till IMY. Länken till avsändarens integritetspolicy bär resten.
    Kravet ligger i samma regel som opt-out-länken eftersom båda är
    obligatoriska LÄNKAR i varje mejl; en tenant utan `policy_url` i
    kundregistret (migration 073) får sitt utskick blockerat här, med besked.
    """
    if not har_avregistreringslank(utskick.brodtext):
        return GuardBeslut(
            BLOCKERA,
            "2_avregistrering",
            "Mejlet saknar en klickbar avregistreringslänk. Länken ligger i foten "
            "som Snajp lägger på; godkänn utkastet igen, och hör av er till Snajp "
            "om det stoppas på nytt.",
            orsak="avregistreringslank",
            skal_en="The email lacks a clickable unsubscribe link. The link is in the footer "
            "that Snajp adds; approve the draft again, and contact Snajp if it is stopped "
            "once more.",
        )
    # Policylänken bär art. 14.2 och krävs därför bara där art. 14 gäller:
    # vid en personlig adress (regel 4). Till info@ och kontakt@ går den
    # korta foten utan GDPR-stycken (Sebbe 2026-10-24).
    if utskick.personlig_adress and not har_policylank(utskick.brodtext):
        return GuardBeslut(
            BLOCKERA,
            "2_avregistrering",
            "Mejlet går till en namngiven person och saknar länken till er "
            "integritetspolicy. Fyll i länken under Inställningar › Företaget, "
            "så lägger foten in den när utkastet godkänns.",
            orsak="policylank",
            skal_en="The email goes to a named person and lacks the link to your privacy "
            "policy. Fill in the link under Settings › Company, and the footer adds it "
            "when the draft is approved.",
        )
    return None


# -- Regel 3 ----------------------------------------------------------------


def _regel_3_suppression(*, avsandare, utskick, historik, nu) -> GuardBeslut | None:
    """Kontroll mot suppressions, tidigare kontaktade och kundens kundlista.

    VARFÖR KONTROLLEN SKER HÄR OCH INTE VID KÖNINGEN: ett utkast kan ha legat
    i kön i dagar. Avregistrerar sig mottagaren under tiden är det den här
    kontrollen — i sändningsögonblicket — som är den enda som ser det. En
    kontroll vid köningen hade varit en kontroll mot gårdagens sanning.

    Den ligger FÖRST av alla sex regler därför att den är den enda vars brott
    är oåterkalleligt mot en person som uttryckligen bett att slippa.
    """
    adress = _normaliserad_adress(utskick.mottagare)

    if adress in {_normaliserad_adress(a) for a in historik.suppressions}:
        return GuardBeslut(
            BLOCKERA,
            "3_suppression",
            f"{utskick.mottagare} har avregistrerat sig. Avregistreringen gäller "
            "hela tenanten och är permanent.",
            skal_en=f"{utskick.mottagare} has unsubscribed. The unsubscription applies "
            "to the whole account and is permanent.",
        )

    if utskick.kampanj:
        # Kampanjen går till kundens egen lista: att adressen är kund eller
        # redan kontaktad är skälet till utskicket, inte ett hinder.
        return None

    if adress in {_normaliserad_adress(a) for a in historik.egna_kunder}:
        return GuardBeslut(
            BLOCKERA,
            "3_suppression",
            f"{utskick.mottagare} finns i kundens egen kundlista. En befintlig "
            "kund ska inte få ett kallmejl om det de redan köpt.",
            skal_en=f"{utskick.mottagare} is in your own customer list. An existing "
            "customer should not get a cold email about what they already bought.",
        )

    if adress in {_normaliserad_adress(a) for a in historik.tidigare_kontaktade}:
        return GuardBeslut(
            BLOCKERA,
            "3_suppression",
            f"{utskick.mottagare} har redan kontaktats i en tidigare körning.",
            skal_en=f"{utskick.mottagare} has already been contacted in an earlier run.",
        )

    return None


# -- Regel 4 ----------------------------------------------------------------

#: De fyra upplysningar GDPR art. 14 kräver när uppgiften inte samlats in från
#: personen själv. Alla fyra måste finnas — en text som säger vem vi är men
#: inte varifrån uppgiften kom uppfyller inte artikeln.
_ART14_KRAV = {
    "vem som samlar in": ("personuppgiftsansvarig", "ansvarig för dina uppgifter", "vi som behandlar"),
    "varför": ("ändamål", "därför att", "syftet"),
    "varifrån uppgiften kom": ("hämtad", "hämtat", "källa", "offentlig"),
    "rätten att invända": ("invända", "motsätta", "radera dina uppgifter"),
}

#: Samma fyra upplysningar på engelska, för spärrens engelska skäl.
_ART14_EN = {
    "vem som samlar in": "who collects the data",
    "varför": "why",
    "varifrån uppgiften kom": "where the data came from",
    "rätten att invända": "the right to object",
}


def _regel_4_personuppgiftsflagga(*, avsandare, utskick, historik, nu) -> GuardBeslut | None:
    """Personlig mottagaradress kräver GDPR art. 14-information i mejlet.

    VARFÖR: `fornamn.efternamn@bolaget.se` är en personuppgift. Art. 14 gäller
    när uppgiften INTE samlats in från personen själv, vilket per definition är
    fallet vid kallmejl — och den kräver att informationen lämnas vid första
    kontakten, inte på begäran.

    `info@` och `kontakt@` är funktionsadresser och omfattas inte. Det är
    därför `Prospect.epost_ar_personlig` hellre flaggar en funktionsadress för
    mycket än missar en personlig: den här regelns kostnad vid falskt utslag
    är ett extra stycke text, och vid missat utslag ett regelbrott.
    """
    if not utskick.personlig_adress:
        return None
    # Kundens val (Anton 2026-12-11, Buddys önskan): den minimala foten låter
    # integritetspolicyn bära upplysningarna, ett lager till i stället för ett
    # stycke i mejlet. Kunden är personuppgiftsansvarig och väljer formen;
    # spärren kräver då att länken till policyn FINNS i mejlet. Utan den
    # gäller de fyra upplysningarna som förut.
    if avsandare.minimal_fot and har_policylank(utskick.brodtext):
        return None

    text = _normaliserad(utskick.brodtext)
    saknade = [
        etikett
        for etikett, nycklar in _ART14_KRAV.items()
        if not any(nyckel in text for nyckel in nycklar)
    ]
    saknade_en = [_ART14_EN[etikett] for etikett in saknade]
    if saknade:
        return GuardBeslut(
            BLOCKERA,
            "4_personuppgiftsflagga",
            f"{utskick.mottagare} är en personlig adress, men mejlet saknar "
            "GDPR art. 14-information om " + ", ".join(saknade) + ".",
            skal_en=f"{utskick.mottagare} is a personal address, but the email lacks "
            "GDPR Art. 14 information about " + ", ".join(saknade_en) + ".",
        )
    return None


# -- Regel 5 ----------------------------------------------------------------

#: %A ger engelska veckodagar oavsett tidszon — kundtexten ska vara svensk.
_VECKODAGAR = ("måndag", "tisdag", "onsdag", "torsdag", "fredag", "lördag", "söndag")
_VECKODAGAR_EN = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def _regel_5_volymtak(*, avsandare, utskick, historik, nu) -> GuardBeslut | None:
    """Tak per dag (uppvärmning och upptrappning), karens per företag,
    kontorstid och leveransstopp vid studs eller klagomål.

    VARFÖR DE HÖR IHOP: alla tre skyddar samma sak — att avsändardomänen
    fortsätter nå fram. En domän som blir spärrad tar med sig varje framtida
    utskick för den kunden, och en spärrad domän går inte att överklaga.
    """
    lokal_tid = nu.astimezone(STOCKHOLM)

    # 5a hoppas över för Skicka nu (utskick.direkt): människan har valt tiden.
    if utskick.direkt:
        pass
    # 5a. Kontorstid, vardagar. Ett kallmejl 03:14 läses som maskinellt även
    # när texten är bra. Söndag är inte en arbetsdag för mottagaren heller.
    elif lokal_tid.weekday() >= 5:
        veckodag = _VECKODAGAR[lokal_tid.weekday()]
        return GuardBeslut(
            KOLA_OM,
            "5_volymtak",
            f"{veckodag.capitalize()} är helg. Utskick sker på vardagar "
            f"{TIDIGAST_TIMME}–{SENAST_TIMME} svensk tid.",
            skal_en=f"{_VECKODAGAR_EN[lokal_tid.weekday()]} is the weekend. Emails go out on "
            f"weekdays {TIDIGAST_TIMME}–{SENAST_TIMME} Swedish time.",
        )
    elif not (TIDIGAST_TIMME <= lokal_tid.hour < SENAST_TIMME):
        return GuardBeslut(
            KOLA_OM,
            "5_volymtak",
            f"Klockan är {lokal_tid:%H:%M} svensk tid. Utskick sker "
            f"{TIDIGAST_TIMME}–{SENAST_TIMME} på vardagar.",
            skal_en=f"It is {lokal_tid:%H:%M} Swedish time. Emails go out "
            f"{TIDIGAST_TIMME}–{SENAST_TIMME} on weekdays.",
        )

    # 5b. Karens per företag. Nyckeln är FÖRETAGET, inte adressen — ett bolag
    # som byter kontaktperson ska inte kunna få ett nytt mejl dagen efter.
    senaste = historik.senaste_kontakt_med_foretaget
    if senaste is not None:
        dagar_sedan = (nu - senaste).days
        if dagar_sedan < KARENS_DAGAR_PER_FORETAG:
            return GuardBeslut(
                BLOCKERA,
                "5_volymtak",
                f"{utskick.foretagsnyckel} kontaktades för {dagar_sedan} dagar sedan. "
                f"Karenstiden är {KARENS_DAGAR_PER_FORETAG} dagar per företag.",
                skal_en=f"{utskick.foretagsnyckel} was contacted {dagar_sedan} days ago. "
                f"The waiting period is {KARENS_DAGAR_PER_FORETAG} days per company.",
            )

    return kundens_volymgrind(historik)


def dagens_tak(historik: TenantHistorik) -> int:
    """Hur många mejl kunden får skicka i dag (regel 5c och 5d)."""
    # 5c. Domänuppvärmning de första två veckorna.
    if historik.tenant_alder_dagar < UPPVARMNING_DAGAR:
        return UPPVARMNING_TAK_PER_DAG
    # 5d. Flack upptrappning efter uppvärmningen (Sebbe 2026-10-24): fem fler
    # per dag än den största dagsvolymen senaste sju dagarna, lägst golvet och
    # högst TAK_PER_DAG.
    return min(TAK_PER_DAG, max(UPPVARMNING_TAK_PER_DAG, historik.storsta_dagsvolym + UPPTRAPPNING_STEG))


def kundens_volymgrind(historik: TenantHistorik) -> GuardBeslut | None:
    """Regel 5e, 5c och 5d: de delar av regel 5 som gäller hela kunden och
    inte ett enskilt mejl. Säger de nej, säger de nej till varje mejl i kön,
    och sändaren (scheduler.process_godkanda) prövar dem därför en gång per
    kund och varv i stället för per köpost (2026-11-16: 3 868 köposter
    prövades förut var för sig, varje minut). Gäller också Skicka nu (direkt),
    precis som 5b: domänens rykte skyddas mot volymen, inte mot klockslaget.
    """
    # 5e. Leveransstopp, före volymtaken: under ett stopp går inget ut, hur
    # lite som än skickats i dag. Gäller också Skicka nu.
    stopp = _leveransstopp(historik.leverans)
    if stopp:
        return GuardBeslut(KOLA_OM, "5_leveransstopp", stopp[0], skal_en=stopp[1])

    tak = dagens_tak(historik)
    if historik.skickade_idag < tak:
        return None
    if historik.tenant_alder_dagar < UPPVARMNING_DAGAR:
        return GuardBeslut(
            KOLA_OM,
            "5_volymtak",
            f"Dagens tak är nått ({historik.skickade_idag} av "
            f"{UPPVARMNING_TAK_PER_DAG}). Avsändardomänen är {historik.tenant_alder_dagar} "
            f"dagar gammal och värms upp i {UPPVARMNING_DAGAR} dagar.",
            skal_en=f"Today's limit is reached ({historik.skickade_idag} of "
            f"{UPPVARMNING_TAK_PER_DAG}). The sender domain is {historik.tenant_alder_dagar} "
            f"days old and is warmed up for {UPPVARMNING_DAGAR} days.",
        )
    return GuardBeslut(
        KOLA_OM,
        "5_volymtak",
        f"Dagens tak är nått ({historik.skickade_idag} av {tak}). Volymen "
        f"trappas upp med högst {UPPTRAPPNING_STEG} om dagen, till som mest "
        f"{TAK_PER_DAG}. Resten av kön skickas kommande dagar, äldst först.",
        skal_en=f"Today's limit is reached ({historik.skickade_idag} of {tak}). The volume "
        f"goes up by at most {UPPTRAPPNING_STEG} a day, to at most {TAK_PER_DAG}. The rest "
        "of the queue is sent over the coming days, oldest first.",
    )


def _procent(andel: float) -> str:
    return f"{andel * 100:.1f}".replace(".", ",") + " %"


def _procent_en(andel: float) -> str:
    return f"{andel * 100:.1f}%"


def _leveransstopp(utfall: Leveransutfall) -> tuple[str, str] | None:
    """Skälet till att utskicken står still på svenska och engelska, eller None."""
    skickade = max(utfall.skickade, 0)
    if skickade and utfall.klagomal / skickade > KLAGOMAL_GRANS:
        return (
            f"Utskicken är pausade: {utfall.klagomal} av {skickade} mottagare de senaste "
            f"{LEVERANS_FONSTER_DAGAR} dagarna har markerat mejlet som skräppost "
            f"({_procent(utfall.klagomal / skickade)}, gränsen är {_procent(KLAGOMAL_GRANS)}). "
            f"Utskicken fortsätter när klagomålen är äldre än {LEVERANS_FONSTER_DAGAR} dagar. "
            "Se över målgruppen och texten innan dess."
        ), (
            f"Sending is paused: {utfall.klagomal} of {skickade} recipients in the last "
            f"{LEVERANS_FONSTER_DAGAR} days marked the email as spam "
            f"({_procent_en(utfall.klagomal / skickade)}, the limit is {_procent_en(KLAGOMAL_GRANS)}). "
            f"Sending resumes when the complaints are older than {LEVERANS_FONSTER_DAGAR} days. "
            "Review the target group and the text before then."
        )
    if skickade >= STUDS_MIN_UNDERLAG and utfall.studsade / skickade > STUDS_GRANS:
        return (
            f"Utskicken är pausade: {utfall.studsade} av {skickade} mejl de senaste "
            f"{LEVERANS_FONSTER_DAGAR} dagarna studsade ({_procent(utfall.studsade / skickade)}, "
            f"gränsen är {_procent(STUDS_GRANS)}). Studsade adresser kontaktas aldrig igen, "
            "och utskicken fortsätter när andelen är under gränsen."
        ), (
            f"Sending is paused: {utfall.studsade} of {skickade} emails in the last "
            f"{LEVERANS_FONSTER_DAGAR} days bounced ({_procent_en(utfall.studsade / skickade)}, "
            f"the limit is {_procent_en(STUDS_GRANS)}). Bounced addresses are never contacted again, "
            "and sending resumes when the share is below the limit."
        )
    return None


# -- Regel 6 ----------------------------------------------------------------


def _regel_6_granskningsko(*, avsandare, utskick, historik, nu) -> GuardBeslut | None:
    """De tre första utskicken för en ny tenant granskas ALLTID av en människa,
    oavsett autonominivå.

    VARFÖR: det är första gången kundens produktbeskrivning, ICP och tonläge
    möter verkligheten samtidigt. Är något fel i underlaget syns det i det
    första mejlet — och då är tre mejl skadan, inte trehundra.

    Den ligger SIST därför att de tidigare reglerna ska ha sagt sitt först:
    ett mejl som bryter mot regel 2 ska blockeras, inte läggas i en
    granskningskö där en människa förväntas upptäcka samma sak.
    """
    if historik.skickade_totalt < GRANSKADE_FORSTA_UTSKICK:
        return GuardBeslut(
            GRANSKA,
            "6_granskningsko",
            f"Utskick nr {historik.skickade_totalt + 1} för den här kunden. De "
            f"{GRANSKADE_FORSTA_UTSKICK} första granskas alltid manuellt, oavsett "
            "autonominivå.",
            skal_en=f"Email number {historik.skickade_totalt + 1} for this customer. The "
            f"first {GRANSKADE_FORSTA_UTSKICK} are always reviewed by hand, whatever the "
            "autonomy level.",
        )
    return None


# -- Hjälpare ---------------------------------------------------------------


def _normaliserad(text: object) -> str:
    """Gemener och ihopdragna mellanrum.

    Sidfotens org.nr kan stå som '556824-9022' eller '5568249022'; adressen kan
    ha radbrytning där mallen hade mellanslag. Utan normalisering hade regel 1
    fällt korrekta mejl på formatering, och den sortens falsklarm är hur en
    spärr blir bortkommenterad.
    """
    return re.sub(r"\s+", " ", str(text or "")).strip().casefold()


def _normaliserad_adress(adress: object) -> str:
    return str(adress or "").strip().casefold()


def foretagsnyckel(*, orgnr: str | None, epost: str | None, hemsida: str | None) -> str:
    """Den identitet karensregeln räknar på.

    Org.nr först: det är den enda identifierare som överlever att bolaget
    byter domän. Domänen är näst bäst. Adressen är sista utvägen och är
    medvetet svagast — den gör karensen per person i stället för per företag,
    vilket är en lucka vi hellre ser i koden än gömmer bakom en gissning.
    """
    if orgnr and orgnr.strip():
        return re.sub(r"\D", "", orgnr)
    for kandidat in (hemsida, epost):
        if kandidat and "@" in str(kandidat):
            return str(kandidat).split("@", 1)[-1].strip().casefold()
        if kandidat and str(kandidat).strip():
            text = str(kandidat).strip().casefold()
            for prefix in ("https://", "http://"):
                if text.startswith(prefix):
                    text = text[len(prefix) :]
            text = text.split("/", 1)[0]
            return text[4:] if text.startswith("www.") else text
    return ""
