"""INV-GRANSK-001 — Granskarsessionen skriver aldrig, i webben eller i backenden.

Granskaren (den autonoma supportagenten, uppgift 2.1) öppnar kundens sida med en
sessionsnyckel som backenden gett för ett ärende. Den ska kunna läsa allt kunden ser och
aldrig ändra något. Två lås, och vart och ett ska hålla utan det andra:

1. **Backenden.** `deps.require_api_key` är den enda vägen en nyckel prövas på, och den
   nekar varje metod utom GET, HEAD och OPTIONS med en granskarsession (403
   `granskare_las`), innan vägen körs. Testet går igenom VARJE skrivande väg i den riktiga
   appen som har nyckelprövningen i sitt beroendeträd och skickar en giltig session: varje
   svar ska vara det nekandet. En ny väg i morgon prövas av sig själv.
2. **Webben.** Proxyn (`app/api/snajp-support/_auth.ts`) frågar `granskarNekar` före allt
   annat, och reglerna där nekar varje skrivning (beteendet i lib/snajp/granskare.test.ts).
"""

from __future__ import annotations

import inspect
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "snajp-support"))

from fastapi.routing import APIRoute  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.api.deps import require_api_key  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.granskare import session as gs  # noqa: E402
from app.main import app  # noqa: E402

ARBETSYTA = "00000000-0000-4000-8000-0000000000aa"
ETT_ID = "00000000-0000-4000-8000-000000000001"
SKRIVANDE = {"POST", "PUT", "PATCH", "DELETE"}


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def pa(monkeypatch):
    monkeypatch.setenv("GRANSKARE_PA", "1")
    get_settings.cache_clear()
    yield
    monkeypatch.delenv("GRANSKARE_PA")
    get_settings.cache_clear()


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


def _nyckelgrindar() -> set:
    """Varje beroende som prövar nyckeln: `require_api_key` och varje funktion som anropar
    en sådan (`require_tenant`, `require_crm_nyckel`, `require_master_key`, hjälpens grind
    och de som kommer i morgon), tills inget nytt tillkommer."""
    alla = {d for r in _alla_routes() for d in _beroenden(r.dependant) if callable(d)}
    grindar = {require_api_key}
    while True:
        namn = [g.__name__ for g in grindar]
        nya = set()
        for d in alla - grindar:
            try:
                kalla = inspect.getsource(d)
            except (OSError, TypeError):
                continue
            if any(re.search(rf"\b{re.escape(n)}\(", kalla) for n in namn):
                nya.add(d)
        if not nya:
            return grindar
        grindar |= nya


def _skrivande_med_nyckel() -> list[tuple[str, str]]:
    ut = []
    grindar = _nyckelgrindar()
    for route in _alla_routes():
        if not grindar & set(_beroenden(route.dependant)):
            continue
        for metod in sorted(set(route.methods) & SKRIVANDE):
            ut.append((metod, re.sub(r"\{[^}/]+(:[^}]+)?\}", ETT_ID, route.path)))
    return ut


def test_det_finns_skrivande_vagar_att_prova():
    # Ett tomt urval hade gjort resten meningslöst grönt.
    assert len(_skrivande_med_nyckel()) >= 100


@pytest.mark.anyio
async def test_varje_skrivande_vag_nekar_granskarsessionen(pa):
    master = {"X-API-Key": get_settings().snajp_master_api_key}
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False),
                               base_url="http://test") as c:
            svar = await c.post("/api/keys", headers=master,
                                json={"tenant_name": "granskinv", "slug": "granskinv", "kraver_avtal": False})
            assert svar.status_code in (200, 201), svar.text
            arende = await app.state.storage.skapa_plattformsarende({
                "rapportor_user_id": ETT_ID, "rapportor_namn": "Prov", "kund_workspace_id": ARBETSYTA,
                "kund_tenant_slug": "granskinv", "vy": "egen", "roll": "owner", "sida": "/dashboard",
                "gjorde": "Prov.", "hande": "Prov.", "vantade": "",
            })
            biljett = await gs.utfarda_biljett(app.state.storage, arende_id=arende["id"], arbetsyta=ARBETSYTA)
            session = (await gs.losa_in(app.state.storage, biljett))["session"]

            fel = []
            for metod, vag in _skrivande_med_nyckel():
                s = await c.request(metod, vag, headers={"X-API-Key": session}, json={})
                kod = (s.json().get("detail") or {}).get("code") if s.headers.get("content-type", "").startswith(
                    "application/json") and isinstance(s.json().get("detail"), dict) else None
                if s.status_code != 403 or kod != "granskare_las":
                    fel.append(f"{metod} {vag}: {s.status_code} {kod}")
            # En läsning går igenom, så att nekandet ovan inte bara är en nyckel som inte gäller.
            assert (await c.get("/api/kb", headers={"X-API-Key": session})).status_code == 200
    assert not fel, "Skrivningar som granskarsessionen inte nekades: " + ", ".join(fel)


def test_backendens_grind_sitter_dar_varje_nyckel_provas():
    kalla = (ROOT / "snajp-support" / "app" / "api" / "deps.py").read_text(encoding="utf-8")
    kropp = kalla.split("async def require_api_key", 1)[1].split("\nasync def ", 1)[0]
    # Före demonyckeln, kundnycklarna och master-nyckeln: först av allt efter att nyckeln finns.
    assert kropp.index("granskarsession.SESSION_PREFIX") < kropp.index("snajp_demo_api_key")
    granskare = kalla.split("async def _granskartenant", 1)[1].split("\nasync def ", 1)[0]
    assert "far_anvandas(request.method)" in granskare
    assert "NEKAD_SKRIVNING" in granskare
    assert gs.LASMETODER == frozenset({"GET", "HEAD", "OPTIONS"})
    assert '"master": False' in granskare


def test_webbens_proxy_nekar_fore_allt_annat():
    kalla = (ROOT / "app" / "api" / "snajp-support" / "_auth.ts").read_text(encoding="utf-8")
    spärr = kalla.index("granskarNekar(metod, backendPath)")
    assert kalla.index("if (tenant.granskare) {") < spärr
    for senare in ("{ error: LASROLL_FEL", "await loggaOmKundbesok(", "await proxyWithApiKey("):
        assert kalla.index(senare) > spärr, senare
    regler = (ROOT / "lib" / "snajp" / "granskare.ts").read_text(encoding="utf-8")
    assert 'const LASMETODER = new Set(["GET", "HEAD", "OPTIONS"]);' in regler
    assert 'code: "granskare_las"' in regler
