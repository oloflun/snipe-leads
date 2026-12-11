"""Den lagstadgade bottenraden i varje kallmejl — byggd i KOD, aldrig av modellen.

## Varför den här filen finns

`send_guard.py` BLOCKERAR ett utskick som saknar avsändaridentifikation
(regel 1), avregistreringslänk (regel 2) eller GDPR art. 14-information vid en
personlig mottagaradress (regel 4). Fram till nu fanns ingen kod som LADE DIT
den informationen. Den enda som kunde skriva den var språkmodellen, i löpande
text, om den råkade komma ihåg det.

Det är fel ansvarsfördelning på exakt samma sätt som INV-SEC-004: det som
avgör om något är lagligt får inte vara en instruktion i en prompt. En modell
som glömmer ett stycke ger inget felmeddelande — den ger ett mejl som ser
komplett ut och saknar det enda som var obligatoriskt.

Här byggs texten i stället av kod, ur data vi redan har, och läggs på efter
att modellen skrivit klart. Modellen kan inte välja bort den, kan inte skriva
om den till något vagare, och kan inte råka formulera "hämtad" som "vi hittade
er" — vilket regel 4 hade fällt.

## Varför den läggs på vid KÖNING och inte vid utskick

Vid köning är brödtexten den text en människa granskar i dashboarden. Läggs
foten på först i sändningsögonblicket granskar granskaren en annan text än den
som skickas, och då är granskningen inte en granskning.

## Vad som INTE står här

Ingenting om Snajp. Utskicket är hyreskundens, avsändaren är hyreskunden, och
en mottagare som vill invända ska nå dem — inte oss. Se send_guard regel 1.
"""

from __future__ import annotations

import base64
import re
import secrets

#: Adresser dit den som vill invända ska skriva. Faller tillbaka på
#: avsändarens egen adress om tenanten inte satt en särskild dataskyddsadress.
_FALLBACK_KONTAKT = ""


def ny_token() -> str:
    """16 tecken ur `secrets` (a–z och 2–7, 80 bitar), inte `uuid4` och inte
    `random`: en gissningsbar kod låter någon avregistrera någon annan.

    Kortare än förut (32 hexdecimaler) så att länken i foten blir kort
    (planen 2026-12-04, P3); 80 bitar är samma styrka som svarskoden. Koden är
    text i `ss_avregistreringslankar.token` och idempotent per kund och adress,
    så en adress som redan fått en 32-teckenskod behåller den, och den gäller.
    """
    return base64.b32encode(secrets.token_bytes(10)).decode("ascii").lower()


#: Fotens sista rad före länken. I HTML-delen bär bara de sista orden ("Klicka
#: här", "Click here") länken (signatur._fot_html). Den engelska raden när
#: utkastet är på engelska; resten av foten är svensk, eftersom regel 4 läser
#: art. 14-textens svenska nyckelord.
AVREGISTRERA = "Vill du inte få fler mejl från oss? Klicka här"
AVREGISTRERA_EN = "Don't want more emails from us? Click here"
#: Samma rad när avsändaren skriver i jag-form (Anton 2026-12-10, Buddys
#: önskan: "…mejl från mig"). Kundval i leads-inställningarna, se FOT_JAG.
AVREGISTRERA_JAG = "Vill du inte få fler mejl från mig? Klicka här"
AVREGISTRERA_JAG_EN = "Don't want more emails from me? Click here"

#: Nyckeln i agent_configs.settings (leads) som ger foten jag-form: "jag".
#: Utan värdet, eller med något annat, skriver foten "oss".
FOT_JAG = "fot_avsandare"


def jagform(installningar: dict | None) -> bool:
    """Om kundens fot ska säga "från mig" i stället för "från oss"."""
    return isinstance(installningar, dict) and installningar.get(FOT_JAG) == "jag"


#: Nyckeln i agent_configs.settings (leads) som ger den minimala foten:
#: "minimal". Bolaget med org.nr, policylänken och avregistreringen, inget
#: annat (Anton 2026-12-11, Buddys önskan). Utan värdet gäller den vanliga foten.
FOT_FORM = "fot_form"


def minimalfot(installningar: dict | None) -> bool:
    """Om kunden valt den minimala foten. Kunden är personuppgiftsansvarig och
    låter då sin integritetspolicy bära upplysningarna i art. 14; se `bygg_fot`."""
    return isinstance(installningar, dict) and installningar.get(FOT_FORM) == "minimal"


#: Nyckeln i agent_configs.settings (leads) med kundens egen fot (Anton
#: 2026-12-11: "den delen av foten ska också kunna anpassas, så länge den
#: innehåller länkarna som behövs"). Tre delar: `text` (kundens egna rader),
#: `policytext` och `avregistreringstext` (det de två länkarna säger).
#: Länkarnas adresser sätter koden, så länkarna finns alltid kvar.
#: Sparas bara genom `egen_fot.normalisera`, som prövar den mot spärrarna.
FOT_EGEN = "fot_egen"

#: Det standardfotens två länkar säger, utan adress. Förvalet i editorn.
POLICYTEXT = "Så behandlar {} personuppgifter"


def egen_fot(installningar: dict | None) -> dict[str, str] | None:
    """Kundens egen fot ur inställningarna, eller None när den saknas eller
    saknar någon av länktexterna."""
    varde = installningar.get(FOT_EGEN) if isinstance(installningar, dict) else None
    if not isinstance(varde, dict):
        return None
    delar = {k: str(varde.get(k) or "").strip() for k in ("text", "policytext", "avregistreringstext")}
    return delar if delar["policytext"] and delar["avregistreringstext"] else None


def _jamforbar(text: str) -> str:
    return " ".join(str(text).casefold().split())


def bar_foretagsnamnet(egen: dict[str, str], foretagsnamn: str) -> bool:
    """Om kundens egen fot säger företagsnamnet. Regel 1 (send_guard) kräver
    att mottagaren ser vem som skriver; en egen fot utan namnet hade stoppat
    varje utskick, så den sparas inte och används inte."""
    namn = _jamforbar(foretagsnamn)
    return bool(namn) and namn in _jamforbar(" ".join(egen.values()))


def standarddelar(*, foretagsnamn: str, orgnr: str, jag: bool = False) -> dict[str, str]:
    """Den minimala fotens tre delar, som förval när kunden börjar skriva sin egen."""
    return {
        "text": f"{foretagsnamn}, org.nr {orgnr}" if orgnr.strip() else foretagsnamn,
        "policytext": POLICYTEXT.format(foretagsnamn),
        "avregistreringstext": (AVREGISTRERA_JAG if jag else AVREGISTRERA).split("?")[0],
    }


def avregistreringsrad(lank: str, sprak: str = "sv", *, jag: bool = False) -> str:
    """Fotens sista rad: frågan och länken.

    På engelska bär länken språket (`?l=en`), så att sidan `/a/<kod>` möter en
    engelsk mottagare på engelska (granskningen 2026-12-06, S5). Mönstren som
    känner igen länken (send_guard, utskicksfot, signatur) tillåter
    frågesträngen efter koden."""
    if sprak == "en":
        return f"{AVREGISTRERA_JAG_EN if jag else AVREGISTRERA_EN}: {lank}?l=en"
    return f"{AVREGISTRERA_JAG if jag else AVREGISTRERA}: {lank}"


def avregistreringslank(bas_url: str, token: str) -> str:
    """URL:en som hamnar i mejlet: `{PUBLIC_BASE_URL}/a/<kod>` (P3).

    `send_guard`s regel 2 känner igen den på formen (`/a/` följt av en kod,
    se `_HAR_LANK`), inte på ordet avregistrera. `/avregistrera/<kod>` står
    kvar för länkar i mejl som redan gått ut.
    """
    return f"{bas_url.rstrip('/')}/a/{token}"


#: Provlänkens kod: `/a/prov` visar "Det här är ett prov, ingen avregistreras"
#: (app/a/prov/page.tsx) och avregistrerar aldrig. Fyra tecken, så att den
#: aldrig är en kod (16 eller 32 tecken) och aldrig känns igen som en fot.
PROVKOD = "prov"

#: En avregistreringslänk med en riktig kod, i den korta formen (P3) eller den
#: gamla, med eller utan språket (`?l=en`, P3 S5). Koden skiftlägeskänslig,
#: som `avregistrera_via_token` slår upp den.
_KODLANK = re.compile(
    r"(?P<origin>https?://[^\s/]+)/(?:a|avregistrera)/(?:[a-z2-7]{16}|[0-9a-f]{32})(?![A-Za-z0-9/])"
    r"(?P<sprak>\?l=(?:sv|en)(?![A-Za-z0-9]))?"
)


def provlank(bas_url: str, sprak: str = "sv") -> str:
    """Provlänken på den publika adressen, på utkastets språk."""
    return f"{bas_url.rstrip('/')}/a/{PROVKOD}" + ("?l=en" if sprak == "en" else "")


def med_provlank(text: str, bas_url: str | None) -> str:
    """Texten med varje avregistreringslänk utbytt mot provlänken.

    För mejl till KUNDEN som bär leadets fot (granskningen 2026-12-06, M1):
    provmejlet och kopian av leadets svar, som citerar vårt mejl. Länken med
    leadets riktiga kod hade låtit kunden avregistrera leadet. Provlänken går
    till den publika adressen, eller till länkens egen värd när den saknas.
    Språket i länken följer med."""
    bas = str(bas_url or "").strip().rstrip("/")

    def _byt(m: re.Match[str]) -> str:
        return provlank(bas or m.group("origin"), "en" if m.group("sprak") == "?l=en" else "sv")

    return _KODLANK.sub(_byt, text or "")


def policyrad(foretagsnamn: str, policy_url: str) -> str:
    """Fotens rad med länken till avsändarens integritetspolicy.

    En egen funktion så att beredskapen (leads/beredskap.py) kan pröva exakt
    den rad som hamnar i mejlet mot exakt det mönster spärren läser
    (`send_guard.har_policylank`). Två egna bedömningar gled isär: en länk
    utan https:// var "uppfylld" i beredskapen och stoppad av spärren."""
    return f"{POLICYTEXT.format(foretagsnamn)}: {policy_url.strip()}"


#: Fotens källa per `prospects.kontakt_kalla` (migration 203, P12). GDPR art. 14.2 f:
#: när uppgiften inte kommer från personen själv ska mejlet säga varifrån den kom, och
#: Kasprs villkor (15.2) lägger samma skyldighet på den som använder deras data. Ett nytt
#: värde i migrationens check kräver en rad här; utan den skrivs källan aldrig.
KALLOR: dict[str | None, str] = {
    None: "offentliga företagsuppgifter",
    "kaspr": "Kaspr, en leverantör av yrkesmässiga kontaktuppgifter,",
}


def fotkalla(kontakt_kalla: str | None) -> str:
    """Källan i fotens mening ("hämtad ur …") för leadets kontaktkälla. En okänd källa
    ger standardtexten; checken i migration 203 släpper inte in någon annan än `kaspr`."""
    return KALLOR.get(kontakt_kalla or None, KALLOR[None])


def bygg_fot(
    *,
    foretagsnamn: str,
    orgnr: str,
    postadress: str,
    lank: str,
    kontakt_epost: str = "",
    policy_url: str = "",
    kalla: str = "offentliga företagsuppgifter",
    personlig: bool = True,
    sprak: str = "sv",
    jag: bool = False,
    minimal: bool = False,
    egen: dict[str, str] | None = None,
) -> str:
    """Bottenraden. Fyra stycken, i den ordning en mottagare läser dem.

    `egen` (kundens egen fot, `egen_fot`): kundens rader, sedan de två
    länkarna med kundens text och kodens adresser. Som den minimala foten
    gäller den bara när kunden har en policylänk, och den går före `minimal`.

    `minimal` (kundval, `minimalfot`): bara bolaget med org.nr, policylänken
    och avregistreringen. Ingen postadress och inget stycke om
    personuppgifter: policyn bär upplysningarna. Därför gäller valet bara när
    kunden HAR en policylänk; utan den byggs den vanliga foten, så att ett
    mejl till en namngiven person aldrig går ut helt utan upplysningarna.

    Formuleringarna är inte fritt valda. `send_guard._ART14_KRAV` letar efter
    fyra saker i texten — vem som är ansvarig, varför, varifrån uppgiften kom
    och rätten att invända — och orden nedan är valda för att träffa de
    nyckelorden OCH gå att läsa av en människa. Ändras en formulering här ska
    testet i tests/leads/test_utskicksfot.py falla; gör det inte det är testet
    trasigt, inte texten.

    `orgnr` och `postadress` skrivs ordagrant. Regel 1 jämför sidfotens text
    mot tenantens sparade värden efter mellanrumsnormalisering — en
    "snyggare" formatering här (mellanslag i organisationsnumret, förkortad
    gatuadress) hade blockerat varje utskick.
    """
    if egen and policy_url.strip():
        # Länken bär språket för en engelsk mottagare, som i avregistreringsrad.
        avregistrering = f"{lank}?l=en" if sprak == "en" else lank
        return "\n".join([
            "--",
            *[rad.strip() for rad in egen["text"].split("\n") if rad.strip()],
            f"{egen['policytext']}: {policy_url.strip()}",
            f"{egen['avregistreringstext']}: {avregistrering}",
        ])

    if minimal and policy_url.strip():
        return "\n".join([
            "--",
            f"{foretagsnamn}, org.nr {orgnr}" if orgnr.strip() else foretagsnamn,
            policyrad(foretagsnamn, policy_url),
            avregistreringsrad(lank, sprak, jag=jag),
        ])

    kontakt = (kontakt_epost or _FALLBACK_KONTAKT).strip()
    kontaktrad = f" Du når oss på {kontakt}." if kontakt else ""

    # Org.nr och postadress när kundregistret har dem (Anton 2026-10-10:
    # de får aldrig stoppa ett utskick).
    identitet = [
        "--",
        f"{foretagsnamn}, org.nr {orgnr}" if orgnr.strip() else foretagsnamn,
        *([postadress] if postadress.strip() else []),
    ]
    if not personlig:
        # Kort fot till en funktionsadress (info@, kontakt@; Sebbe
        # 2026-10-24). Art. 14 gäller bara personuppgifter (send_guard
        # regel 4), och fyra meningar GDPR-text lika långa som mejlet fick
        # varje utskick att se ut som ett massutskick. Avsändaren och
        # avregistreringen står kvar: de krävs i alla mejl (regel 1 och 2).
        # Policylänken står med när kunden har en (Anton 2026-12-10: Snajps
        # egna mejl till info@ saknade den fast länken fanns i kundregistret).
        # En rad, ingen GDPR-text: den korta foten förblir kort.
        policy = [policyrad(foretagsnamn, policy_url)] if policy_url.strip() else []
        return "\n".join([*identitet, *policy, avregistreringsrad(lank, sprak, jag=jag)])

    # Två meningar i stället för fyra (Anton 2026-11-23: "utan gdpr-block";
    # blocket var lika långt som mejlet). Art. 14 gäller fortfarande en
    # personlig adress, så de fyra upplysningarna regel 4 kräver står kvar:
    # varifrån uppgiften kom ("hämtad"), varför ("därför att"), vem som är
    # ansvarig ("personuppgiftsansvarig") och rätten att invända. Resten bär
    # policylänken (ett informationslager till). I mejlets HTML-del sätts
    # foten finstilt med länktext (signatur._fot_html); här står adresserna
    # ut, eftersom det här är textdelen och det guarden läser.
    rader = [
        *identitet,
        f"Du får mejlet därför att din adress är hämtad ur {kalla} och vi vill ta "
        f"en första affärskontakt. {foretagsnamn} är personuppgiftsansvarig, och du "
        f"kan invända mot behandlingen eller få dina uppgifter raderade.{kontaktrad}",
    ]
    if policy_url.strip():
        # Art. 14.2 pekar mot mer än två meningar rymmer — lagringstid,
        # mottagare, rätten att klaga till IMY. Länken bär resten, och
        # send_guard blockerar utskick som saknar den, så raden är inte
        # kosmetik. Ordet "personuppgifter" på samma rad som länken är det
        # guarden letar efter — se _POLICY_MONSTER i send_guard.py.
        rader.append(policyrad(foretagsnamn, policy_url))
    rader.append(avregistreringsrad(lank, sprak, jag=jag))
    return "\n".join(rader)


#: Samma mönster som `send_guard._OPT_OUT_MONSTER`. Duplicerat med flit — den
#: här filen ska kunna svara "finns foten redan?" utan att importera guarden
#: och därmed knyta ihop den som DÖMER med den som SKRIVER. Faller mönstren
#: isär fångas det av tests/leads/test_utskicksfot.py, som kör guarden på det
#: den här filen producerar.
#: Den korta länken (P3) känns igen på formen: värden, `/a/` och en kod, 16
#: tecken ur base32 eller en äldre kod på 32 hexdecimaler, och inget mer i
#: sökvägen.
_HAR_LANK = re.compile(
    r"https?://\S*(avregistrera|avanmal|unsubscribe|optout|opt-out)\S*"
    r"|https?://[^\s/]+/a/(?-i:[a-z2-7]{16}|[0-9a-f]{32})(?![A-Za-z0-9/])",
    re.I,
)


def har_fot(brodtext: str) -> bool:
    """Om brödtexten redan bär en avregistreringslänk.

    Grunden för idempotens: en uppföljning som byggts ur ett tidigare mejl kan
    redan ha foten, och två sidfötter är värre än en. Kontrollen görs på
    LÄNKEN och inte på hela texten, eftersom länken är det enda som är unikt
    för foten — resten är prosa som en modell kan ha skrivit av sig själv.
    """
    return bool(_HAR_LANK.search(brodtext or ""))


def med_fot(brodtext: str, *, fot: str) -> str:
    """Lägger på foten om den saknas. Idempotent."""
    if har_fot(brodtext):
        return brodtext
    return f"{brodtext.rstrip()}\n\n{fot}"


#: Fotens blockstart — samma markör som signatur._FOTSTART. Raden "--" skrivs
#: bara av bygg_fot; signaturen har ingen egen avdelare.
_FOTSTART = "\n--\n"


def byt_fot(brodtext: str, *, fot: str) -> str:
    """Texten med den AKTUELLA foten: en befintlig byts ut, en saknad läggs på.

    Samma princip som signatur.med_aktuell_signatur: foten är kodens text, och
    en fot byggd när kundregistret var ofyllt (utan policyrad eller org.nr) ska
    bytas när registret fyllts i — inte stå kvar och blockera utskicket i
    regel 2 för evigt (65 köposter i main 2026-10-20). Ett befintligt block
    känns igen på "--"-raden följd av en avregistreringslänk; utan länken rörs
    texten inte (en "--"-rad i brödtexten är inte en fot).
    """
    text = (brodtext or "").rstrip()
    i = text.rfind(_FOTSTART)
    if i >= 0 and _HAR_LANK.search(text[i:]):
        text = text[:i].rstrip()
    return f"{text}\n\n{fot}"
