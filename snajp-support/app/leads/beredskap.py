"""Utskicksberedskapen: vad som saknas innan kundens leadsmejl kan gå ut
(planen 2026-12-04, P1 "Redo att skicka", docs/plan-buddy/p1.md).

Buddy fastnade 2026-12-04 på förhandskrav de inte kunde se eller åtgärda
själva: policylänken saknades, ingen lista nämnde den, och sändspärren
pekade på "kundregistret", som bara plattformsadmin når. Den här modulen är
den enda platsen som säger vad som krävs. Kom igång, Godkänn-knappen och
felraden i Leads läser den genom `GET /api/leads/beredskap`.

## Två register

* `KRAV`: kraven själva, med rubrik och åtgärd på två språk, var de åtgärdas
  och vad de stoppar när de saknas. Ett nytt krav läggs till här och får en
  kontroll i `utskicksberedskap`; formen ändras inte. P2 (2026-12-05) lade
  till mejlvalet och gjorde avsändaren och svarsvägen stoppande.
* `SPARR_KRAV`: varje sändspärr som beror på kundens egna uppgifter, parad
  med kravet och fältet som åtgärdar den. `UTAN_KRAV` är resten av
  reglerna, med skälet till att de inte gör det. INV-SPARR-001
  (tests/invariants/test_inv_sparr_001.py) fäller en stoppande spärr, och
  varje regel som skrivs på en köpost (`send_guard_regel`), som inte står i
  något av dem. P4 läser `SPARR_KRAV` för att avgöra vilka stopp som blir
  ett plattformsärende.

Beredskapen påstår aldrig mer än spärrarna gör: ett krav "stoppar" bara det
sändspärren faktiskt stoppar (regel 1 och 2 i send_guard.py, testläget i
scheduler och api/leads.py). Det som bara är en rekommendation säger det.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from .sources import kaspr

logger = logging.getLogger("snajp-support.leads.beredskap")

#: Vad ett ouppfyllt krav stoppar.
ALLA = "alla"
PERSONLIG = "personlig"

#: Kravets slag: `krav` hör till det som ska göras, `info` är bara läget.
KRAV_SLAG = "krav"
INFO_SLAG = "info"


@dataclass(frozen=True)
class Sparrkrav:
    """En sändspärr (regel och orsak ur `GuardBeslut`) som beror på kundens
    uppgifter, och kravet som åtgärdar den. `falt` är kundens fält, eller None
    när kunden inte kan åtgärda saken själv."""

    regel: str
    orsak: str | None
    krav: str
    falt: str | None


SPARR_KRAV: tuple[Sparrkrav, ...] = (
    # Regel 1: företagsnamnet saknas i tenanten. Kunden fyller i det under
    # Inställningar › Företaget (PUT /api/kunduppgifter → ss_tenants.name).
    Sparrkrav("1_avsandaridentifikation", "foretagsnamn", "foretagsnamn", "foretagsnamn"),
    # Regel 1: namnet finns men står inte i texten. Foten kunde inte byggas
    # (publik adress eller mottagaradress saknades när utkastet godkändes).
    # Inget kundfält: det är Snajps sak, och P4 gör det till ett ärende.
    Sparrkrav("1_avsandaridentifikation", "fot", "fot", None),
    # Regel 2: avregistreringslänken saknas, samma orsak som ovan: foten saknas.
    Sparrkrav("2_avregistrering", "avregistreringslank", "fot", None),
    # Regel 2: policylänken saknas vid en personlig adress.
    Sparrkrav("2_avregistrering", "policylank", "policylank", "policy_url"),
    # Mejlvalet är inte gjort (tillägg A, scheduler.avsandarens_sparr): varje
    # godkännande och köläggning stoppas tills ägaren valt hur kunden skickar.
    Sparrkrav("mejlval", None, "mejlval", "mejlval"),
    # Ingen avsändare: sättet kunden valt är inte klart, och ett kundutskick
    # går aldrig från plattformens adress (INV-AVS-001).
    Sparrkrav("avsandare", "saknas", "avsandare", "avsandare"),
    # Snajp-adressen har ingen brevlåda: utan inkorg, mottagning eller
    # vidare-adress hade svaret försvunnit.
    Sparrkrav("avsandare", "svarsvag", "svarsvag", "svarsvag"),
    # Testläget (app/testlage.py): kunden lyfter det själv genom att starta
    # provperioden.
    Sparrkrav("testlage", None, "testlage", None),
)

#: Stoppande spärrar som INTE beror på kundens uppgifter, med skälet. Nyckeln
#: är (regel, orsak); orsak None betyder spärren utan underorsak.
UTAN_KRAV: dict[tuple[str, str | None], str] = {
    ("3_suppression", None): "Mottagaren har avregistrerat sig, är kund eller redan kontaktad: ett beslut om mottagaren.",
    ("4_personuppgiftsflagga", None): "Kodens fot bär art. 14-texten; ett stopp här är ett fel i texten, inte i kundens uppgifter.",
    ("5_volymtak", None): "Karensen per företag skyddar mottagaren och avsändardomänen.",
    ("begransad_behandling", None): "Mottagaren har begärt begränsning (art. 18).",
    ("sparrad_doman", None): "Kundens spärrlista, ett beslut om mottagaren.",
    ("exempelbolag", None): "Påhittade bolag kontaktas aldrig.",
    ("testkorning", None): "Provkörningens bolag kontaktas aldrig.",
    ("ej_styrkt", None): "Bolaget är inte bedömt mot källmaterial.",
    ("arkiverad", None): "Leadet är arkiverat.",
    ("avslutad", None): "Leadet har avböjt eller bett att slippa.",
    ("sparrat_orgnr", None): "Kundens spärrlista, ett beslut om bolaget.",
    # P10 (val 2): bolaget står i kundens uppladdade kundlista. Stoppet följer av
    # listan, inte av en uppgift som saknas hos kunden (sammanslagningen, p10.md 3f).
    ("kundlista", None): "Bolaget står i kundens kundlista: ett beslut om mottagaren.",
    # Regler som håller eller köar om utan att stoppa (send_guard.py, scheduler.py).
    ("5_leveransstopp", None): "För många studsar eller klagomål: skyddar avsändardomänen, Snajp ser över det.",
    ("6_granskningsko", None): "De första utskicken granskas av en människa: ett godkännande släpper dem.",
    ("begransning_okand", None): "Begränsningslistan gick inte att läsa just nu: mejlet prövas igen.",
    ("kundlista_okand", None): "Kundlistan gick inte att läsa just nu: mejlet prövas igen.",
    # Regler som skrivs på köposten utan att vara en av de sex spärrarna
    # (scheduler._process_due_item, testlage.py, kalender/utskick.py).
    ("testlage_fore_lyft", None): "Utkastet skrevs i testläget: en människa läser det och säger ja på nytt.",
    ("fore_svaret", None): "Leadet har svarat efter att utkastet skrevs: ett beslut om konversationen.",
    ("provperiod_tre_manader", None): "Texten nämner en provperiod som inte gäller: rättas i utkastet.",
    ("gammal_amnesrad_eller_form", None): "Utkastet skrevs i en gammal form (ämnesrad ur listan, utan presentation eller före Snajps egen form): skapas om.",
    ("motesautomatik", None): "Iris egen möteslogistik lämnas över till en människa.",
    ("mote_bekraftelse", None): "Mötestiden håller inte längre: ett beslut om mötet.",
    ("inaktuell_dag", None): "Dagen i utkastet har passerat: texten ändras, inget krav saknas.",
    ("takt", None): "Minsta tid mellan två utskick: mejlet går i tur och ordning.",
    ("leverans", None): "Mejltjänsten tog inte emot mejlet: mottagarens adress eller leverantören, inte kundens uppgifter.",
    ("avsandare_okand", None): "Avsändaren gick inte att läsa just nu: ett tillfälligt fel hos Snajp, mejlet prövas igen.",
    ("snajpadress_dagstak", None): "Det gemensamma taket för Snajp-adresser skyddar avsändardomänens rykte.",
    # Kalenderinbjudan före mötets bekräftelse (kalender/utskick.py).
    ("spegel", None): "Spegeln av produktionen skapar inga händelser i en riktig kalender.",
    ("ingen_mottagare", None): "Mötet har ingen deltagare: ett beslut om mötet.",
    ("mote", None): "Mötet går inte längre att bekräfta: ett beslut om mötet.",
    ("ingen_koppling", None): "Värdens kalender är inte kopplad: värden kopplar sin egen kalender.",
    ("kalender_avvisad", None): "Kalenderleverantören avvisade nycklarna: värden kopplar om sin kalender.",
    ("kalender_fel", None): "Kalenderleverantören svarade inte: prövas igen.",
    ("sparr", None): "En mottagarspärr utan namn: samma beslut om mottagaren som de namngivna.",
    ("sparr_okand", None): "Spärrarna gick inte att pröva: inget släpps igenom.",
}


def krav_for(regel: object, orsak: object) -> Sparrkrav | None:
    """Kravet bakom en spärr, eller None när spärren inte beror på kundens uppgifter."""
    for par in SPARR_KRAV:
        if par.regel == regel and par.orsak == orsak:
            return par
    return None


def krav_ur_grindar(gate_checks: dict | None) -> Sparrkrav | None:
    """Kravet bakom köpostens senaste stopp (`send_guard_regel` och `send_guard_orsak`)."""
    gc = gate_checks or {}
    return krav_for(gc.get("send_guard_regel"), gc.get("send_guard_orsak"))


@dataclass(frozen=True)
class Kravdata:
    """Ett kravs fasta data. `stoppar` är vad som stoppas när kravet inte är
    uppfyllt (ALLA, PERSONLIG eller None). `sektion` är inställningssektionen
    (lib/crm/vyregister.ts) där det åtgärdas, `flik` och `ankare` leder till
    rätt fält. `atgardas_av` är `kund` eller `snajp`."""

    nyckel: str
    slag: str
    stoppar: str | None
    rubrik: tuple[str, str]
    atgard: tuple[str, str] | None
    sektion: str | None
    flik: str | None = None
    ankare: str | None = None
    atgardas_av: str = "kund"
    falt: str | None = None


KRAV: dict[str, Kravdata] = {
    k.nyckel: k
    for k in (
        Kravdata(
            "foretagsnamn", KRAV_SLAG, ALLA,
            ("Företagsnamnet i utskicken", "The company name in your emails"),
            ("Fyll i företagsnamnet", "Fill in the company name"),
            "foretaget", ankare="kund-foretagsnamn", falt="foretagsnamn",
        ),
        Kravdata(
            "policylank", KRAV_SLAG, PERSONLIG,
            ("Länk till er integritetspolicy", "Link to your privacy policy"),
            ("Fyll i policylänken", "Fill in the policy link"),
            "foretaget", ankare="kund-policy", falt="policy_url",
        ),
        Kravdata(
            "testlage", KRAV_SLAG, ALLA,
            ("Testläget", "Test mode"),
            ("Starta provperioden", "Start the trial"),
            "provperiod",
        ),
        # Foten byggs av koden. Kravet visas bara när en spärr pekat ut den.
        Kravdata(
            "fot", KRAV_SLAG, None,
            ("Den lagstadgade foten", "The legal footer"),
            None, None, atgardas_av="snajp",
        ),
        # Mejlvalet (tillägg A): ägaren väljer hur kunden skickar. Tomt val
        # stoppar varje godkännande och köläggning.
        Kravdata(
            "mejlval", KRAV_SLAG, ALLA,
            ("Hur ni skickar mejl", "How you send email"),
            ("Välj hur ni skickar", "Choose how you send"),
            "mejl", ankare="mejl-satt", atgardas_av="agare", falt="mejlval",
        ),
        Kravdata(
            "avsandare", KRAV_SLAG, ALLA,
            ("Avsändaren", "The sender"),
            ("Gör klart avsändaren", "Finish setting up the sender"),
            "mejl", ankare="mejl-satt", atgardas_av="agare", falt="avsandare",
        ),
        Kravdata(
            "svarsvag", KRAV_SLAG, ALLA,
            ("Vart svaren går", "Where replies go"),
            ("Ange vart svaren går", "Set where replies go"),
            "mejl", ankare="mejl-svar", atgardas_av="agare", falt="svarsvag",
        ),
        Kravdata(
            "signatur", KRAV_SLAG, None,
            ("Signaturen", "The signature"),
            ("Lägg in signaturen", "Add the signature"),
            "iris", flik="utskick", ankare="iris-signatur",
        ),
        Kravdata(
            "autopilot", INFO_SLAG, None,
            ("Autopiloten", "The autopilot"),
            ("Autopilotens inställning", "Autopilot setting"),
            "iris", flik="automation",
        ),
        # Kaspr (P12, spår D): policyn ska nämna leverantörer av kontaktuppgifter.
        # Formen och texterna ägs av kaspr.py; visas bara när kundens brytare är på.
        Kravdata(**kaspr.BEREDSKAPSKRAV),
    )
}

#: Uppstartens standardnamn, exakt som de skrivs: signupens "<kontots namn>
#: workspace" (migration 001/006: `display_name || ' workspace'`, med gement w)
#: och provisioneringens reserv "Ny kund" (lib/snajp/provisionering.ts). Regel 1
#: släpper dem, men mottagaren hade fått se dem i foten (uppmätt 2026-11-18).
_RESERVNAMN = "Ny kund"
_SIGNUPSVANS = " workspace"


def ar_platshallarnamn(namn: str, *, sparat_av_kund: bool = False) -> bool:
    """Sant bara för uppstartens egna standardnamn.

    Skiftlägeskänsligt och exakt (granskningen 2026-12-05): "Nordic Workspace"
    är ett bolagsnamn, "Kim Exempel workspace" är signupens. Ett namn kunden
    själv sparat (`ss_tenants.namn_fran_kund`, migration 187) är aldrig en
    platshållare, vad det än heter."""
    if sparat_av_kund:
        return False
    n = " ".join(namn.split())
    return n == _RESERVNAMN or n.endswith(_SIGNUPSVANS)


def policylank_duger(foretagsnamn: str, policy_url: str) -> bool:
    """Sant när länken, så som foten skriver den, går igenom spärrens regel 2.

    Ett predikat och inte två bedömningar: raden byggs av samma funktion som
    foten använder (`utskicksfot.policyrad`) och prövas med samma mönster som
    spärren (`send_guard.har_policylank`). Granskningen 2026-12-05: en länk
    utan https:// stod som uppfylld här medan spärren stoppade varje mejl till
    en namngiven person."""
    from . import send_guard, utskicksfot

    lank = str(policy_url or "").strip()
    return bool(lank) and send_guard.har_policylank(utskicksfot.policyrad(foretagsnamn or "Bolaget", lank))


def _kort(text: str, langd: int = 80) -> str:
    return text if len(text) <= langd else text[: langd - 1] + "…"


def _sprak(par: tuple[str, str]) -> dict[str, str]:
    return {"sv": par[0], "en": par[1]}


def _krav(
    nyckel: str,
    *,
    uppfyllt: bool,
    lage: tuple[str, str],
    stoppar: str | None | type = ...,
    galler: bool | None = None,
) -> dict[str, Any]:
    k = KRAV[nyckel]
    stopp = k.stoppar if stoppar is ... else stoppar
    return {
        "nyckel": k.nyckel,
        "slag": k.slag,
        "uppfyllt": uppfyllt,
        # Vad som stoppas JUST NU: inget när kravet är uppfyllt.
        "stoppar": None if uppfyllt else stopp,
        "galler": galler,
        "rubrik": _sprak(k.rubrik),
        "lage": _sprak(lage),
        "atgard": (
            {
                "etikett": _sprak(k.atgard),
                "sektion": k.sektion,
                "flik": k.flik,
                "ankare": k.ankare,
            }
            if k.atgard and k.sektion
            else None
        ),
        "atgardas_av": k.atgardas_av,
        "falt": k.falt,
    }


def kravsvar(par: Sparrkrav | None) -> dict[str, Any] | None:
    """Kravet bakom ett stopp, i svaret från Godkänn och skicka: nyckeln,
    rubriken och vägen till fältet. Felraden i listan länkar dit. None när
    stoppet inte beror på kundens uppgifter."""
    if par is None:
        return None
    k = KRAV[par.krav]
    return {
        "nyckel": k.nyckel,
        "rubrik": _sprak(k.rubrik),
        "atgard": (
            {"etikett": _sprak(k.atgard), "sektion": k.sektion, "flik": k.flik, "ankare": k.ankare}
            if k.atgard and k.sektion
            else None
        ),
        "atgardas_av": k.atgardas_av,
        "falt": k.falt,
    }


def _ar_personlig(adress: str) -> bool:
    from .sources.base import Prospect

    return Prospect(company_name="", contact_email=adress).epost_ar_personlig


async def utskicksberedskap(
    storage: Any,
    tenant_id: str,
    *,
    slug: str | None = None,
    mottagare: str | None = None,
) -> dict[str, Any]:
    """Kundens krav för att leadsmejlen ska kunna gå ut.

    `mottagare`: en adress att pröva kraven mot. Då säger `galler` för varje
    krav om det stoppar just den adressen (policylänken stoppar bara en
    personlig adress, samma bedömning som regel 2 och 4). Utan adress är
    `galler` None.

    `redo` är sant när inget ouppfyllt krav stoppar alla utskick. Ett krav som
    bara stoppar personliga adresser gör inte kunden oredo: mejl till info@
    går ut.
    """
    tenant = await storage.get_tenant(tenant_id) or {}
    slug = slug or tenant.get("slug")
    personlig = _ar_personlig(mottagare) if mottagare and "@" in mottagare else None

    def galler(stoppar: str | None, uppfyllt: bool) -> bool | None:
        if mottagare is None:
            return None
        if uppfyllt or stoppar is None:
            return False
        return stoppar == ALLA or (stoppar == PERSONLIG and bool(personlig))

    krav: list[dict[str, Any]] = []

    # Företagsnamnet (regel 1). Samma fält som spärren läser.
    namn = str(tenant.get("juridiskt_namn") or tenant.get("company_name") or tenant.get("name") or "").strip()
    if not namn:
        krav.append(_krav("foretagsnamn", uppfyllt=False, galler=galler(ALLA, False), lage=(
            "Företagsnamnet saknas. Utan det stoppas varje utskick, eftersom mottagaren ska kunna se vem som skriver.",
            "The company name is missing. Without it every email is stopped, because the recipient must be able to see who is writing.",
        )))
    elif ar_platshallarnamn(namn, sparat_av_kund=bool(tenant.get("namn_fran_kund"))):
        krav.append(_krav("foretagsnamn", uppfyllt=False, stoppar=None, galler=galler(None, False), lage=(
            f"Foten under leadsmejlen säger \"{namn}\" som företagsnamn. Skriv in bolagets riktiga namn så att mottagaren ser vem som skriver.",
            f"The footer of your lead emails gives \"{namn}\" as the company name. Enter the company's real name so the recipient sees who is writing.",
        )))
    else:
        krav.append(_krav("foretagsnamn", uppfyllt=True, galler=galler(ALLA, True), lage=(
            f"Foten under leadsmejlen säger \"{namn}\" som företagsnamn.", f"The footer of your lead emails gives \"{namn}\" as the company name.",
        )))

    # Policylänken (regel 2, bara vid en personlig adress).
    policy = str(tenant.get("policy_url") or "").strip()
    if policy and policylank_duger(namn, policy):
        krav.append(_krav("policylank", uppfyllt=True, galler=galler(PERSONLIG, True), lage=(
            f"Foten under leadsmejlen länkar till er integritetspolicy: {policy}.", f"The footer of your lead emails links to your privacy policy: {policy}.",
        )))
    elif policy:
        # Ett värde finns men spärren godtar det inte (i praktiken: det börjar
        # inte med https://). Säg det, i stället för "uppfyllt" eller "saknas".
        visad = _kort(policy)
        krav.append(_krav("policylank", uppfyllt=False, galler=galler(PERSONLIG, False), lage=(
            f"Länken till er integritetspolicy går inte att använda: \"{visad}\" är ingen hel webbadress. Den ska börja med https://. "
            "Leadsmejl till en namngiven person stoppas tills den är rättad. Mejl till adresser som info@ går ut.",
            f"The link to your privacy policy cannot be used: \"{visad}\" is not a full web address. It must start with https://. "
            "Lead emails to a named person are stopped until it is fixed. Emails to addresses like info@ go out.",
        )))
    else:
        krav.append(_krav("policylank", uppfyllt=False, galler=galler(PERSONLIG, False), lage=(
            "Länken till er integritetspolicy saknas. Leadsmejl till en namngiven person stoppas tills den finns, eftersom mottagaren har rätt att läsa hur ni behandlar uppgifterna. Mejl till adresser som info@ går ut.",
            "The link to your privacy policy is missing. Lead emails to a named person are stopped until it is there, because the recipient has the right to read how you handle their data. Emails to addresses like info@ go out.",
        )))

    # Testläget: inget skickas (scheduler, api/leads.py: testlage.sparr).
    from .. import testlage

    try:
        i_testlage = await testlage.ar_testlage(storage, tenant_id, slug=slug)
    except Exception:  # noqa: BLE001 — som testläget självt: okänt läge räknas som testläge
        logger.exception("Testläget gick inte att läsa för %s", tenant_id)
        i_testlage = True
    if i_testlage:
        krav.append(_krav("testlage", uppfyllt=False, galler=galler(ALLA, False), lage=(
            "Arbetsytan är i testläge. Körningar och utkast fungerar, men inget mejl skickas förrän provperioden startar.",
            "The workspace is in test mode. Runs and drafts work, but no email is sent until the trial starts.",
        )))

    # Mejlvalet, avsändaren och svarsvägen (P2): samma avgörande som sändaren
    # gör (app/leads/avsandare.py), så att beredskapen aldrig säger något
    # annat än spärren.
    from . import avsandare as avsandarval

    try:
        val = await avsandarval.valj(storage, tenant_id, tenant=tenant)
    except Exception:  # noqa: BLE001 — läget får aldrig fälla beredskapen
        logger.exception("Avsändaren gick inte att läsa för %s", tenant_id)
        val = None
    stum = await _stum_inkorg(storage, tenant_id, slug) if tenant.get("mejlval") == "inkorg" else None
    krav.extend(_mejlkrav(tenant.get("mejlval"), val, galler, stum=stum))

    # Signaturen: en rekommendation, ingen spärr.
    installningar: dict = {}
    try:
        installningar = await storage.get_agent_settings(tenant_id, agent_type="leads") or {}
    except Exception:  # noqa: BLE001
        logger.exception("Leadsinställningarna gick inte att läsa för %s", tenant_id)
    from .signatur import normalisera as normalisera_signatur

    if normalisera_signatur(installningar.get("signatur")):
        krav.append(_krav("signatur", uppfyllt=True, galler=galler(None, True), lage=(
            "Er signatur läggs under varje leadsmejl.", "Your signature is added below every lead email.",
        )))
    else:
        krav.append(_krav("signatur", uppfyllt=False, galler=galler(None, False), lage=(
            "Leadsmejlen har ingen signatur. De slutar med texten och foten. Ett namn och ett telefonnummer under texten gör det lättare att svara.",
            "Your lead emails have no signature. They end with the text and the footer. A name and a phone number below the text make it easier to reply.",
        )))

    # Kaspr (P12, spår D, kraven vid sammanslagningen i p12.md): bara för en kund
    # vars brytare är på. Stoppar inget utskick: utan bekräftad policy frågas
    # Kaspr aldrig (kaspr.saknas), och kontakterna kommer då från sajten och
    # registret som förut.
    if installningar.get(kaspr.BRYTARE) is True:
        bekraftad = installningar.get(kaspr.POLICYKRAV) is True
        krav.append(_krav("policy_kontaktleverantor", uppfyllt=bekraftad, galler=galler(None, bekraftad), lage=(
            "Er integritetspolicy nämner leverantörer av kontaktuppgifter. Iris får hämta kontaktuppgifter från en sådan leverantör."
            if bekraftad else
            "Iris kan hämta kontaktuppgifter från en leverantör, men det görs inte förrän er integritetspolicy nämner "
            "leverantörer av kontaktuppgifter och Snajp har bekräftat det. Utskicken påverkas inte.",
            "Your privacy policy names providers of contact details. Iris may fetch contact details from such a provider."
            if bekraftad else
            "Iris can fetch contact details from a provider, but does not until your privacy policy names providers "
            "of contact details and Snajp has confirmed it. Your emails are not affected.",
        )))

    # Autopilotens läge: bara information.
    try:
        from . import autopilot

        ap = await autopilot.lage(storage, tenant_id, slug=slug)
    except Exception:  # noqa: BLE001
        logger.exception("Autopilotens läge gick inte att läsa för %s", tenant_id)
        ap = {"pa": False, "utfall": "av"}
    krav.append(_krav("autopilot", uppfyllt=bool(ap.get("pa")), stoppar=None, galler=galler(None, True), lage=_autopilottext(ap)))

    redo = not any(k["stoppar"] == ALLA for k in krav)
    # Kundens öppna ärenden om stoppade utskick för krav som nu är uppfyllda stängs
    # (P4, granskningen 2026-12-06 A3). Testläget står bara med när det gäller.
    from . import stoppat_utskick

    uppfyllda = [k["nyckel"] for k in krav if k["uppfyllt"]] + ([] if i_testlage else ["testlage"])
    await stoppat_utskick.stang_uppfyllda(storage, tenant_id, uppfyllda)
    return {"redo": redo, "krav": krav}


_VALETS_NAMN = {
    "egen_doman": ("er egen domän", "your own domain"),
    "inkorg": ("er kopplade inkorg", "your connected mailbox"),
    "snajp_adress": ("er Snajp-adress", "your Snajp address"),
}
_VALETS_SLAG = {"egen_doman": "egen", "inkorg": "inkorg", "snajp_adress": "snajp"}


async def _stum_inkorg(storage: Any, tenant_id: str, slug: str | None) -> tuple[str, str | None] | None:
    """Den första aktiva inkorgen som inte kan skicka, och leverantören den kan
    loggas in hos i stället: (adress, "google" | "microsoft" | None). None när
    ingen inkorg är kopplad eller alla kan skicka. Buddy 2026-12-10: inkorgen
    var kopplad med app-lösenord, och beskedet sa bara att den "inte är klar"."""
    from ..email_pipeline import inkorg_oauth
    from . import avsandare as avsandarval
    from .inkorg_sandning import sandsatt

    try:
        for m in await avsandarval.aktiva_inkorgar(storage, tenant_id):
            if not sandsatt(m, slug or ""):
                return str(m.get("address") or "").strip().lower(), inkorg_oauth.inloggning_for_inkorg(m)
    except Exception:  # noqa: BLE001 — beskedet får aldrig fälla beredskapen
        logger.exception("Inkorgarna gick inte att läsa för %s", tenant_id)
    return None


_LEV_NAMN = {"google": "Google", "microsoft": "Microsoft"}


def _saknad_avsandare(sv: str, en: str, stum: tuple[str, str | None] | None) -> tuple[str, str]:
    """Beskedet när det valda sättet inte kan skicka: det steg som saknas, när det går att säga."""
    if stum and stum[1]:
        adress, lev = stum[0], _LEV_NAMN[stum[1]]
        return (
            f"Inkorgen {adress} är kopplad med app-lösenord. Den tar emot svaren men kan inte skicka. "
            f"Logga in med {lev} under Inställningar › Mejl, så går mejlen från adressen. "
            "Inget utskick går förrän det är gjort.",
            f"The mailbox {adress} is connected with an app password. It receives the replies but cannot send. "
            f"Sign in with {lev} under Settings › Email, and the emails go from the address. "
            "No email goes out until that is done.",
        )
    if stum:
        return (
            f"Inkorgen {stum[0]} tar emot svaren men kan inte skicka. Koppla en inkorg med Google- eller "
            "Microsoft-inloggning, eller välj er egen domän. Inget utskick går förrän det är gjort.",
            f"The mailbox {stum[0]} receives the replies but cannot send. Connect a mailbox with Google or "
            "Microsoft sign-in, or choose your own domain. No email goes out until that is done.",
        )
    return (
        f"Avsändare saknas. Ni har valt {sv}, men den är inte klar än, och Snajp-adresser går inte att "
        "använda just nu. Inget utskick går förrän en avsändare finns.",
        f"No sender. You chose {en}, but it is not ready yet, and Snajp addresses cannot be used right now. "
        "No email goes out until there is a sender.",
    )


def _mejlkrav(mejlval: object, val: Any, galler: Any, *, stum: tuple[str, str | None] | None = None) -> list[dict[str, Any]]:
    """Kraven mejlval, avsandare och svarsvag ur avsändarens val (`avsandare.Val`).
    `val` är None när avsändaren inte gick att läsa: då sägs det rakt ut, och
    inget påstås om vad som stoppar."""
    ut: list[dict[str, Any]] = []
    valt = str(mejlval or "")
    if valt not in _VALETS_NAMN:
        ut.append(_krav("mejlval", uppfyllt=False, galler=galler(ALLA, False), lage=(
            "Ni har inte valt hur ni skickar mejl. Inget utskick går förrän valet är gjort. "
            "Körningar och utkast fungerar som vanligt.",
            "You have not chosen how you send email. No email goes out until the choice is made. "
            "Runs and drafts work as usual.",
        )))
        ut.append(_krav("avsandare", uppfyllt=False, stoppar=None, galler=False, lage=(
            "Avsändaren bestäms när ni valt hur ni skickar.", "The sender is set once you have chosen how you send.",
        )))
        ut.append(_krav("svarsvag", uppfyllt=False, stoppar=None, galler=False, lage=(
            "Vart svaren går bestäms när ni valt hur ni skickar.",
            "Where replies go is set once you have chosen how you send.",
        )))
        return ut
    sv, en = _VALETS_NAMN[valt]
    ut.append(_krav("mejlval", uppfyllt=True, galler=galler(ALLA, True), lage=(
        f"Ni har valt att skicka med {sv}.", f"You have chosen to send with {en}.",
    )))
    if val is None:
        ut.append(_krav("avsandare", uppfyllt=False, stoppar=None, galler=False, lage=(
            "Avsändaren gick inte att läsa just nu. Ladda om sidan om en stund.",
            "The sender could not be read right now. Reload the page in a moment.",
        )))
        return ut
    if val.hinder == "saknas" or not val.fran_adress:
        ut.append(_krav("avsandare", uppfyllt=False, galler=galler(ALLA, False), lage=_saknad_avsandare(
            sv, en, stum if valt == "inkorg" else None,
        )))
        ut.append(_krav("svarsvag", uppfyllt=False, stoppar=None, galler=False, lage=(
            "Vart svaren går bestäms när avsändaren finns.", "Where replies go is set once there is a sender.",
        )))
        return ut
    if val.slag != _VALETS_SLAG[valt] or (val.slag == "inkorg" and val.fran_snajpdoman):
        # Tillägg A punkt 4: tills det valda sättet är klart går mejlen från Snajp-adressen.
        skal = (
            ("Mejlen går från er Snajp-adress och svaren kommer till inkorgen.",
             "The emails go from your Snajp address and replies come to the mailbox.")
            if val.slag == "inkorg" else
            (f"Ni har valt {sv}, men den är inte klar än. Så länge går mejlen från er Snajp-adress.",
             f"You chose {en}, but it is not ready yet. Until then the emails go from your Snajp address.")
        )
        ut.append(_krav("avsandare", uppfyllt=True, galler=galler(ALLA, True), lage=(
            f"Leadsmejlen går från {val.fran_adress}. {skal[0]}", f"Your lead emails go from {val.fran_adress}. {skal[1]}",
        )))
    else:
        ut.append(_krav("avsandare", uppfyllt=True, galler=galler(ALLA, True), lage=(
            f"Leadsmejlen går från {val.fran_adress}.", f"Your lead emails go from {val.fran_adress}.",
        )))
    if val.hinder == "svarsvag":
        ut.append(_krav("svarsvag", uppfyllt=False, galler=galler(ALLA, False), lage=(
            "Svaren har ingenstans att ta vägen: Snajp-adressen har ingen egen inkorg. Koppla en inkorg eller "
            "ange en adress som svaren skickas till. Inget utskick går förrän det är gjort.",
            "Replies have nowhere to go: the Snajp address has no mailbox of its own. Connect a mailbox or give "
            "an address the replies are sent to. No email goes out until that is done.",
        )))
    elif val.svarsvag == "inkorg":
        ut.append(_krav("svarsvag", uppfyllt=True, galler=galler(ALLA, True), lage=(
            f"Svaren på leadsmejlen går till {val.svar_till} och syns i Snajp.",
            f"Replies to your lead emails go to {val.svar_till} and show in Snajp.",
        )))
    elif val.svarsvag == "via_snajp":
        ut.append(_krav("svarsvag", uppfyllt=True, galler=galler(ALLA, True), lage=(
            "Svaren på leadsmejlen tas emot av Snajp, syns i Snajp och skickas vidare till er.",
            "Replies to your lead emails are received by Snajp, show in Snajp and are forwarded to you.",
        )))
    else:
        vart = val.svar_till or val.fran_adress
        ut.append(_krav("svarsvag", uppfyllt=False, stoppar=None, galler=False, lage=(
            f"Svaren på leadsmejlen går till {vart}. De syns inte i Snajp förrän en inkorg är kopplad.",
            f"Replies to your lead emails go to {vart}. They do not show in Snajp until a mailbox is connected.",
        )))
    return ut


def _autopilottext(ap: dict) -> tuple[str, str]:
    if not ap.get("pa"):
        return (
            "Autopiloten är av. Iris kör när ni startar en körning.",
            "The autopilot is off. Iris runs when you start a run.",
        )
    if ap.get("utfall") == "avstangd":
        return (
            "Autopiloten är på hos er men avstängd hos Snajp just nu. Kör Iris själv så länge.",
            "The autopilot is on for you but switched off at Snajp right now. Run Iris yourself in the meantime.",
        )
    if ap.get("utfall") == "testlage":
        return (
            "Autopiloten är på men startar inga körningar i testläget.",
            "The autopilot is on but starts no runs in test mode.",
        )
    per_dag = ap.get("leads_per_dag")
    if per_dag:
        return (
            f"Autopiloten är på: en körning varje vardag från 06:00, {per_dag} leads om dagen.",
            f"The autopilot is on: one run every weekday from 06:00, {per_dag} leads a day.",
        )
    return (
        "Autopiloten är på: en körning varje vardag från 06:00.",
        "The autopilot is on: one run every weekday from 06:00.",
    )
