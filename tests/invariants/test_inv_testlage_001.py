"""INV-TESTLAGE-001 — Ingen sändväg går förbi testläget.

Antons beställning 2026-12-03 (docs/crm/TESTLAGE.md): en kund i testläge
skickar ingenting och gör inga riktiga kopplingar. Spärren sitter i det lägsta
gemensamma lagret för varje sändväg OCH i ändpunkten. Testet fäller på två sätt:

1. **Lagret.** Varje fil i backenden som anropar en utgående väg (en
   sändares `send(`, en kanals `adapter.skicka(`, nätvaktens anrop ut,
   supportsvaret) frågar testläget (`testlage`), eller står i `UNDANTAG` med
   skälet att mottagaren är kunden själv, Snajp, eller att vägen bara nås
   genom en spärrad väg. En ny sändväg som inte frågar fäller här.
2. **Ändpunkten.** Varje route som godkänner eller skickar (sökvägen slutar på
   approve, skicka, skicka-nu eller skicka-jobb) har `testlage.sparr` i sitt
   beroendeträd, eller `testlage.sparr_utskick`: samma spärr, som också anmäler
   det nekade utskicket till Snajp (P4, granskningen 2026-12-06 S1).
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "snajp-support" / "app"
sys.path.insert(0, str(ROOT / "snajp-support"))

from fastapi.routing import APIRoute  # noqa: E402

from app import testlage  # noqa: E402
from app.main import app  # noqa: E402

#: Utgående anrop: e-post, kanaler, kundens system.
UTGAENDE = re.compile(
    r"(?:provider|mailer)\.send\(|adapter\.skicka\(|natvakt\.anropa\(|skicka_supportsvar\(|crm_synk\.synka_prospekt\("
)

#: Filer som anropar en utgående väg utan att fråga testläget, med skälet.
UNDANTAG = {
    "notifications/prioriterat_mejl.py": "Mejl till Snajp, aldrig till någon för kundens räkning.",
    "jobs/trial_paminnare.py": "Påminnelse till kunden själv om provperioden (mejl till kunden går som vanligt).",
    "api/admin.py": "Master-nyckelns provmejl av sändvägen till en adress adminen anger.",
    "crm/scb.py": "Uppslag i SCB:s register, inget anrop till kundens system.",
    "kanaler/meta.py": "Kanaladaptern. Nås bara genom kanaler/leverans.py och mottagning.py.",
    "kanaler/slack.py": "Kanaladaptern. Nås bara genom kanaler/leverans.py och mottagning.py.",
    "kanaler/teams.py": "Kanaladaptern. Nås bara genom kanaler/leverans.py och mottagning.py.",
    "kanaler/mottagning.py": "Svarar i kanalen på ett inkommande meddelande; webhooken som tar emot det är spärrad "
    "(api/kanaler.py:ta_emot_webhook).",
    "email_pipeline/processor.py": "Autosvaret går genom skicka_supportsvar, som frågar testläget.",
    "api/leads_suite.py": "Anropar crm_synk, som frågar testläget.",
    "leads/exempelbolag.py": "Nämner bara provider.send() i modulens docstring.",
}

#: Sökvägar som godkänner eller skickar.
SANDANDE = re.compile(r"/(approve|skicka|skicka-nu|skicka-jobb)$")


def _filer_med_utgaende() -> dict[str, str]:
    ut = {}
    for fil in APP.rglob("*.py"):
        text = fil.read_text(encoding="utf-8")
        if UTGAENDE.search(text):
            ut[fil.relative_to(APP).as_posix()] = text
    return ut


def test_det_finns_sandvagar_att_prova():
    filer = _filer_med_utgaende()
    assert {"leads/scheduler.py", "email_pipeline/sender.py", "kanaler/leverans.py"} <= set(filer), sorted(filer)


def test_varje_sandvag_fragar_testlaget():
    saknar = [
        namn for namn, text in _filer_med_utgaende().items()
        if "testlage" not in text and namn not in UNDANTAG
    ]
    assert not saknar, (
        "De här filerna anropar en utgående väg utan att fråga testläget (app/testlage.py, "
        "INV-TESTLAGE-001). Fråga `testlage.ar_testlage` före anropet, eller lägg filen i "
        "UNDANTAG med skälet: " + ", ".join(sorted(saknar))
    )


def test_undantagen_finns_kvar():
    """Ett undantag för en fil som inte längre finns eller inte längre skickar
    tas bort, så att listan inte växer med döda rader."""
    filer = _filer_med_utgaende()
    doda = [namn for namn in UNDANTAG if namn not in filer]
    assert not doda, f"Undantag utan utgående anrop: {doda}"


def _beroenden(dependant) -> list:
    ut = []
    for dep in dependant.dependencies:
        ut.append(dep.call)
        ut.extend(_beroenden(dep))
    return ut


def _alla_routes() -> list:
    ut = []
    for r in app.routes:
        if isinstance(r, APIRoute):
            ut.append(r)
        elif hasattr(r, "effective_route_contexts"):
            ut.extend(c for c in r.effective_route_contexts() if hasattr(c, "dependant"))
    return ut


#: Testlägets spärrar; `sparr_utskick` är `sparr` plus anmälan till Snajp.
SPARRAR = {testlage.sparr, testlage.sparr_utskick}


def test_varje_sandande_route_har_sparren():
    # Adminvägarna (master-nyckeln) skickar inget för en kunds räkning: flytten
    # till main är ett paket mellan miljöerna.
    sandande = [
        r for r in _alla_routes()
        if SANDANDE.search(r.path) and "POST" in r.methods and not r.path.startswith("/api/admin")
    ]
    assert len(sandande) >= 8, [r.path for r in sandande]
    saknar = [
        r.path for r in sandande
        if not SPARRAR & set(_beroenden(r.dependant))
    ]
    assert not saknar, (
        "De här vägarna godkänner eller skickar utan testlägets spärr (INV-TESTLAGE-001): "
        + ", ".join(sorted(saknar))
    )


#: CRM-API:ts vägar som kopplar eller synkar mot kundens system.
CRM_KOPPLANDE = re.compile(r"^/api/crm/v1/(webhooks|connections(?!/systems)|sync)")


def test_crm_apits_kopplande_vagar_ar_oppna_i_testlaget():
    """Antons besked 2026-12-04: CRM:ets datavyer (anslutningar, synk, webhooks) ska gå att använda i
    testkontot. De gäller kundens egna system och inget går till prospekt. Förut bar vägarna
    `kraev(..., testlage=True)`; nu får ingen av dem det. Webhookleveranser som går ut av sig själva
    hålls ändå i testläget (nästa test)."""
    import inspect

    vagar = [
        r for r in _alla_routes()
        if CRM_KOPPLANDE.search(r.path) and ({"POST", "PATCH"} & set(r.methods))
        and not r.path.endswith("/preview")
    ]
    assert len(vagar) >= 10, [r.path for r in vagar]
    sparrade = [r.path for r in vagar if "testlage=True" in inspect.getsource(r.endpoint)]
    assert not sparrade, "CRM-vägar som fortfarande spärras i testläget: " + ", ".join(sorted(sparrade))


def test_webhookleveranser_halls_fortfarande_i_testlaget():
    from app.testlage import Lage, leverans_halls

    falt = {f: None for f in Lage.__dataclass_fields__}
    aktiv = Lage(**{**falt, "testkund": True, "aktiv": True})
    lyft = Lage(**{**falt, "testkund": True, "aktiv": False})
    assert leverans_halls(aktiv, {}) is True
    assert leverans_halls(lyft, {}) is False