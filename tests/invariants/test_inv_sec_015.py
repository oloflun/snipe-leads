"""INV-SEC-015 — Inget riktigt mejl under kundbesök (SEC-10, 2026-11-29).

När plattformsadmin tittar som kund lägger proxyn `is_test` på varje
skrivning, men vägarna som skickar läser inte fältet. Proxyn
(`app/api/snajp-support/_auth.ts`) stoppar dem därför med 403
`impersonation_no_send` när `UTSKICK_VAGAR` matchar. Testet fäller på två sätt:

1. **Täckningen.** Varje skrivande backendrutt vars handler, själv eller genom
   en hjälpfunktion i samma modul, når `skicka_godkant`, `get_send_provider`
   eller `skicka_supportsvar` ska matcha `UTSKICK_VAGAR`. Dessutom de vägar som
   bara schemalägger eller köar ett utskick (`SCHEMALAGGER`), som analysen inte
   ser. Admin-routrarna (`api/admin*.py`) går över master-nyckeln och aldrig
   genom kundproxyn, så de räknas inte.
2. **Grenen.** Spärren står i `_auth.ts` och kommer före `is_test`-grenen.

Taket: analysen följer bara funktioner i samma modul. En sändning som når
`skicka_godkant` genom en annan moduls hjälpfunktion syns inte här; lägg då
vägen i `SCHEMALAGGER`.
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "snajp-support"))

from app.main import app  # noqa: E402

AUTH = ROOT / "app" / "api" / "snajp-support" / "_auth.ts"
API = ROOT / "snajp-support" / "app" / "api"
FROE = {"skicka_godkant", "get_send_provider", "skicka_supportsvar"}
SKRIVANDE = {"POST", "PUT", "PATCH", "DELETE"}

#: Vägar som inte skickar själva men schemalägger eller köar ett riktigt utskick.
SCHEMALAGGER = (
    "/api/leads/queue/schemalagg",
    "/api/leads/listor/{list_id}/items/{item_id}/koa",
)

#: Vägar som når kundens EGEN kund utan att vara ett mejl ur Iris: medarbetarens
#: svar i ett överlämnat samtal (står i slutkundens chattfönster, eller skickas i
#: WhatsApp, Messenger, Slack eller Teams) och återlämningen, som ändrar vem som
#: svarar slutkunden. `MedarbetarsvarRequest` läser inte `is_test`. Sedan
#: 2026-12-02 nås de från CRM:ets vy Överlämnade genom kundproxyn.
NAR_SLUTKUND = (
    "/api/chattar/{customer_id}/svar",
    "/api/chattar/{customer_id}/aterlamna",
)

#: Provningar som anropar något utanför Snajp med kundens nycklar: kanalens prov
#: (Meta, Slack, Microsoft) och integrationens prov, som gör ett riktigt anrop mot
#: kundens eget system och kan skriva där. Ingen av dem läser `is_test`. Sedan
#: 2026-12-02 nås de från CRM:ets inställningar genom kundproxyn.
ANROPAR_UTAT = (
    "/api/kanaler/{anslutning_id}/prova",
    "/api/integrationer/{integration_id}/prova",
)


def _utskicksvagar() -> re.Pattern[str]:
    kalla = AUTH.read_text(encoding="utf-8")
    traff = re.search(r"export const UTSKICK_VAGAR =\s*/(.+)/;", kalla)
    assert traff, "UTSKICK_VAGAR saknas i _auth.ts"
    return re.compile(traff.group(1).replace("\\/", "/"))


def _namn(nod: ast.AST) -> set[str]:
    """Namnen en funktion nämner: anrop, attribut och lokala importer."""
    ut: set[str] = set()
    for n in ast.walk(nod):
        if isinstance(n, ast.Name):
            ut.add(n.id)
        elif isinstance(n, ast.Attribute):
            ut.add(n.attr)
        elif isinstance(n, ast.ImportFrom):
            ut |= {a.name for a in n.names}
    return ut


def _sandande() -> set[tuple[str, str]]:
    """(modul, funktion) för varje modulnivåfunktion i api/ som når en sändning."""
    ut: set[tuple[str, str]] = set()
    for fil in API.glob("*.py"):
        trad = ast.parse(fil.read_text(encoding="utf-8"))
        refs = {n.name: _namn(n) for n in trad.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
        sander = {f for f, r in refs.items() if r & FROE}
        while nya := {f for f, r in refs.items() if f not in sander and r & sander}:
            sander |= nya
        ut |= {(f"app.api.{fil.stem}", f) for f in sander}
    return ut


def _alla_routes() -> list:
    ut = []
    for r in app.routes:
        if hasattr(r, "endpoint") and hasattr(r, "methods"):
            ut.append(r)
        elif hasattr(r, "effective_route_contexts"):
            ut.extend(c for c in r.effective_route_contexts() if hasattr(c, "endpoint"))
    return ut


def _exempel(vag: str) -> str:
    return re.sub(r"\{[^}]+\}", "x1", vag)


def test_varje_sandande_route_star_i_proxyns_sparr():
    sandande = _sandande()
    monster = _utskicksvagar()
    hittade = sorted(
        r.path
        for r in _alla_routes()
        if (r.endpoint.__module__, r.endpoint.__name__) in sandande
        and set(r.methods or ()) & SKRIVANDE
        and not r.endpoint.__module__.startswith("app.api.admin")
    )
    # Ett tomt urval hade gjort testet meningslöst grönt.
    assert len(hittade) >= 8, hittade
    saknas = [v for v in [*hittade, *SCHEMALAGGER, *NAR_SLUTKUND, *ANROPAR_UTAT] if not monster.match(_exempel(v))]
    assert not saknas, (
        "De här vägarna kan skicka ett riktigt mejl men stoppas inte under kundbesök "
        "(UTSKICK_VAGAR i app/api/snajp-support/_auth.ts): " + ", ".join(saknas)
    )


def test_sparren_stoppar_inte_vanliga_skrivningar():
    monster = _utskicksvagar()
    for vag in ("/api/leads/queue/x1", "/api/leads/queue/x1/reject", "/api/leads/prospects/x1",
                "/api/leads/konversationer/x1/utkast", "/api/leads/listor/x1/utkast", "/api/drafts/x1/reject"):
        assert not monster.match(vag), vag
    assert monster.match("/api/leads/queue/x1/approve?is_test=true")


def test_overlamnade_samtal_gar_att_lasa_men_inte_svara_i():
    monster = _utskicksvagar()
    assert monster.match("/api/chattar/x1/svar")
    assert monster.match("/api/chattar/x1/aterlamna?is_test=true")
    # Listan och samtalet är läsningar, och en väg som bara liknar ska inte fastna.
    for vag in ("/api/chattar", "/api/chattar/x1", "/api/chattar/x1/svarsmall"):
        assert not monster.match(vag), vag
    vagar = {r.path for r in _alla_routes()}
    for v in NAR_SLUTKUND:
        assert v in vagar, f"{v} finns inte längre i backenden: rätta NAR_SLUTKUND"


def test_provningar_mot_kundens_system_stoppas_men_inte_kanalernas_webhookar():
    monster = _utskicksvagar()
    assert monster.match("/api/kanaler/x1/prova")
    assert monster.match("/api/integrationer/x1/prova?is_test=true")
    # Listor, poster och verktygslistan stoppas inte här, och kanalens egen
    # webhook (som aldrig går genom kundproxyn) ska inte råka matcha.
    for vag in ("/api/kanaler", "/api/kanaler/x1", "/api/integrationer", "/api/integrationer/x1",
                "/api/integrationer/x1/verktyg", "/api/kanaler/slack/x1/x2/webhook"):
        assert not monster.match(vag), vag
    vagar = {r.path for r in _alla_routes()}
    for v in ANROPAR_UTAT:
        assert v in vagar, f"{v} finns inte längre i backenden: rätta ANROPAR_UTAT"


def test_sparren_kommer_fore_is_test_grenen():
    kalla = AUTH.read_text(encoding="utf-8")
    sparr = kalla.index("tenant.impersonerar && arSkrivning && UTSKICK_VAGAR.test(backendPath)")
    is_test = kalla.index("if (tenant.impersonerar && arSkrivning) {")
    assert sparr < is_test
    assert '"impersonation_no_send"' in kalla[sparr:is_test]
