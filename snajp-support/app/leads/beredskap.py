"""Utskicksberedskapen: vad som saknas innan kundens leadsmejl kan gå ut
(planen 2026-12-04, P1 "Redo att skicka", docs/plan-buddy/p1.md).

Buddy fastnade 2026-12-04 på förhandskrav de inte kunde se eller åtgärda
själva: policylänken saknades, ingen lista nämnde den, och sändspärren
pekade på "kundregistret", som bara plattformsadmin når. Den här modulen är
den enda platsen som säger vad som krävs. Kom igång, Godkänn-knappen och
felraden i Leads läser den genom `GET /api/leads/beredskap`.

## Två register

* `KRAV`: kraven själva, med rubrik och åtgärd på två språk, var de åtgärdas
  och vad de stoppar när de saknas. Ett nytt krav (P2: avsändare, svarsväg
  och mejlval) läggs till här och får en kontroll i `utskicksberedskap`;
  formen ändras inte.
* `SPARR_KRAV`: varje sändspärr som beror på kundens egna uppgifter, parad
  med kravet och fältet som åtgärdar den. `UTAN_KRAV` är resten av
  spärrarna, med skälet till att de inte gör det. INV-SPARR-001
  (tests/invariants/test_inv_sparr_001.py) fäller en stoppande spärr som
  inte står i något av dem. P4 läser `SPARR_KRAV` för att avgöra vilka stopp
  som blir ett plattformsärende.

Beredskapen påstår aldrig mer än spärrarna gör: ett krav "stoppar" bara det
sändspärren faktiskt stoppar (regel 1 och 2 i send_guard.py, testläget i
scheduler och api/leads.py). Det som bara är en rekommendation säger det.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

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
        Kravdata(
            "avsandare", KRAV_SLAG, None,
            ("Avsändaren", "The sender"),
            ("Läs om avsändaren", "About the sender"),
            "iris", flik="utskick", ankare="iris-avsandare", atgardas_av="snajp",
        ),
        Kravdata(
            "svarsvag", KRAV_SLAG, None,
            ("Vart svaren går", "Where replies go"),
            ("Koppla en inkorg", "Connect a mailbox"),
            "inkorgar", atgardas_av="kund",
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
    )
}

#: Signupens namn innan kunden döpt arbetsytan ("<kontots namn> workspace") och
#: provisioneringens reserv ("Ny kund"). Regel 1 släpper dem, men mottagaren
#: hade fått se dem i foten (uppmätt 2026-11-18).
_PLATSHALLARNAMN = ("ny kund",)


def ar_platshallarnamn(namn: str) -> bool:
    n = " ".join(namn.split()).casefold()
    return n in _PLATSHALLARNAMN or n.endswith(" workspace")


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
    namn = str(tenant.get("company_name") or tenant.get("name") or "").strip()
    if not namn:
        krav.append(_krav("foretagsnamn", uppfyllt=False, galler=galler(ALLA, False), lage=(
            "Företagsnamnet saknas. Utan det stoppas varje utskick, eftersom mottagaren ska kunna se vem som skriver.",
            "The company name is missing. Without it every email is stopped, because the recipient must be able to see who is writing.",
        )))
    elif ar_platshallarnamn(namn):
        krav.append(_krav("foretagsnamn", uppfyllt=False, stoppar=None, galler=False, lage=(
            f"Foten under leadsmejlen säger \"{namn}\" som företagsnamn. Skriv in bolagets riktiga namn så att mottagaren ser vem som skriver.",
            f"The footer of your lead emails gives \"{namn}\" as the company name. Enter the company's real name so the recipient sees who is writing.",
        )))
    else:
        krav.append(_krav("foretagsnamn", uppfyllt=True, galler=galler(ALLA, True), lage=(
            f"Foten under leadsmejlen säger \"{namn}\" som företagsnamn.", f"The footer of your lead emails gives \"{namn}\" as the company name.",
        )))

    # Policylänken (regel 2, bara vid en personlig adress).
    policy = str(tenant.get("policy_url") or "").strip()
    if policy:
        krav.append(_krav("policylank", uppfyllt=True, galler=galler(PERSONLIG, True), lage=(
            f"Foten under leadsmejlen länkar till er integritetspolicy: {policy}.", f"The footer of your lead emails links to your privacy policy: {policy}.",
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

    # Avsändaren: verifierad sändningsdomän, annars plattformens adress
    # (scheduler._avsandaridentitet). Stoppar inget i P1; P2 ändrar det.
    domancfg: dict | None = None
    try:
        from ..sending_domains import get_config

        domancfg = await get_config(storage, tenant_id)
    except Exception:  # noqa: BLE001 — läget får aldrig fälla beredskapen
        logger.exception("Sändningsdomänen gick inte att läsa för %s", tenant_id)
    verifierad = bool(domancfg and domancfg.get("status") == "verified")
    if verifierad:
        fran = f"{domancfg['from_local_part']}@{domancfg['sending_domain']}"
        krav.append(_krav("avsandare", uppfyllt=True, galler=galler(None, True), lage=(
            f"Leadsmejlen går från {fran}.", f"Your lead emails go from {fran}.",
        )))
    else:
        krav.append(_krav("avsandare", uppfyllt=False, galler=galler(None, False), lage=(
            "Leadsmejlen går från Snajps gemensamma avsändaradress, med ert företagsnamn i foten. Vill ni skicka från er egen domän ordnar Snajp det med er.",
            "Your lead emails go from Snajp's shared sender address, with your company name in the footer. If you want to send from your own domain, Snajp sets it up with you.",
        )))

    # Svarsvägen: aktiv brevlåda (leads först), annars domänens reply_to.
    svar_till = None
    try:
        rang = {"leads": 0, "bada": 1}
        brevlador = [
            m for m in await storage.list_mailboxes(tenant_id)
            if m.get("status") == "active" and m.get("provider") != "mock" and m.get("address")
        ]
        if brevlador:
            svar_till = min(brevlador, key=lambda m: rang.get(m.get("syfte") or "support", 2))["address"]
    except Exception:  # noqa: BLE001
        logger.exception("Brevlådorna gick inte att läsa för %s", tenant_id)
    if not svar_till and verifierad and domancfg.get("reply_to"):
        svar_till = str(domancfg["reply_to"])
    if svar_till:
        krav.append(_krav("svarsvag", uppfyllt=True, galler=galler(None, True), lage=(
            f"Svaren på leadsmejlen går till {svar_till} och syns i Snajp.", f"Replies to your lead emails go to {svar_till} and show in Snajp.",
        )))
    else:
        krav.append(_krav("svarsvag", uppfyllt=False, galler=galler(None, False), lage=(
            "Ingen inkorg är kopplad. Svaren på leadsmejlen går till avsändaradressen och syns inte i Snajp förrän en inkorg är kopplad.",
            "No mailbox is connected. Replies to your lead emails go to the sender address and do not show in Snajp until a mailbox is connected.",
        )))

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

    # Autopilotens läge: bara information.
    try:
        from . import autopilot

        ap = await autopilot.lage(storage, tenant_id, slug=slug)
    except Exception:  # noqa: BLE001
        logger.exception("Autopilotens läge gick inte att läsa för %s", tenant_id)
        ap = {"pa": False, "utfall": "av"}
    krav.append(_krav("autopilot", uppfyllt=bool(ap.get("pa")), stoppar=None, galler=galler(None, True), lage=_autopilottext(ap)))

    redo = not any(k["stoppar"] == ALLA for k in krav)
    return {"redo": redo, "krav": krav}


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
