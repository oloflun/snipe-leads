"""Granskarens arbetsyta (K2): `GET /api/granskare/session` bär kundens namn, produkter och
tillägg ur ärendets arbetsyta, så att webbens layout kan rita kundens sidor som kunden ser
dem, prövade mot backenden vid varje sida.

* Bara ärendets arbetsyta, och bara när den hör till sessionens kund: en arbetsyta med
  samma id hos en annan kund ger ingenting.
* Saknas raden ser granskaren mindre, aldrig mer: inget namn, inga produkter, inga tillägg.
* Svaret bär inga andra fält ur arbetsytan.

Genom den riktiga appen med MemoryStorage. Postgres-delen står i
tests/db/test_granskarens_arbetsyta_db.py.
"""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import get_settings
from app.granskare import session as gs
from app.main import app

MASTER = {"X-API-Key": get_settings().snajp_master_api_key}
ARBETSYTA = "00000000-0000-4000-8000-0000000000ac"

FALT = {
    "rapportor_user_id": "00000000-0000-4000-8000-000000000001", "rapportor_namn": "Rapportör Prov",
    "vy": "egen", "roll": "owner", "sida": "/dashboard/leads/kampanjer",
    "gjorde": "Tryckte på Spara.", "hande": "Knappen blev grå.", "vantade": "Att det sparas.",
}

pytestmark = pytest.mark.anyio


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


def _klient() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _session(c: AsyncClient, slug: str) -> tuple[str, str]:
    """Kunden, ett ärende i ARBETSYTA och en inlöst session. Svarar med kundens id och sessionen."""
    svar = await c.post("/api/keys", headers=MASTER, json={"tenant_name": slug, "slug": slug, "kraver_avtal": False})
    assert svar.status_code in (200, 201), svar.text
    kund = next(t for t in await app.state.storage.list_tenants() if t.get("slug") == slug)
    arende = await app.state.storage.skapa_plattformsarende({**FALT, "kund_tenant_slug": slug, "kund_workspace_id": ARBETSYTA})
    biljett = await gs.utfarda_biljett(app.state.storage, arende_id=arende["id"], arbetsyta=ARBETSYTA)
    inlost = await c.post("/api/granskare/inlos", headers={**MASTER, "X-Snajp-Biljett": biljett})
    assert inlost.status_code == 200, inlost.text
    return str(kund["id"]), inlost.json()["session"]


async def test_sessionen_bar_arendets_arbetsyta(pa):
    async with app.router.lifespan_context(app), _klient() as c:
        kund, session = await _session(c, "granskyta-a")
        app.state.storage._arbetsytor()[ARBETSYTA] = {
            "id": ARBETSYTA, "ss_tenant_id": kund, "name": "Granskyta A",
            "products": ["leads", "support"], "addons": ["crm"], "slug": "granskyta-a",
        }
        svar = await c.get("/api/granskare/session", headers={"X-API-Key": session})
        assert svar.status_code == 200, svar.text
        assert svar.json()["arbetsyta"] == {"namn": "Granskyta A", "produkter": ["leads", "support"], "tillagg": ["crm"]}
        assert svar.headers["cache-control"] == "no-store"


async def test_en_arbetsyta_hos_en_annan_kund_eller_ingen_rad_ger_ingenting(pa):
    async with app.router.lifespan_context(app), _klient() as c:
        _, session = await _session(c, "granskyta-b")
        tom = {"namn": None, "produkter": [], "tillagg": []}
        app.state.storage._arbetsytor().pop(ARBETSYTA, None)
        svar = await c.get("/api/granskare/session", headers={"X-API-Key": session})
        assert svar.json()["arbetsyta"] == tom

        # Samma id, en annan kunds rad: ärendets arbetsyta prövas mot sessionens kund.
        app.state.storage._arbetsytor()[ARBETSYTA] = {
            "id": ARBETSYTA, "ss_tenant_id": "00000000-0000-4000-8000-00000000dead", "name": "Annans yta",
            "products": ["leads"], "addons": ["crm"],
        }
        svar = await c.get("/api/granskare/session", headers={"X-API-Key": session})
        assert svar.json()["arbetsyta"] == tom
        assert "Annans yta" not in svar.text


async def test_arbetsytan_lagret_svarar_bara_med_tre_falt(pa):
    async with app.router.lifespan_context(app), _klient() as c:
        kund, _ = await _session(c, "granskyta-c")
        app.state.storage._arbetsytor()[ARBETSYTA] = {
            "id": ARBETSYTA, "ss_tenant_id": kund, "name": "Granskyta C", "products": None, "addons": None,
            "slug": "granskyta-c", "trial_slut": "2027-01-01",
        }
        rad = await app.state.storage.hamta_granskarens_arbetsyta(tenant_id=kund, kund_workspace_id=ARBETSYTA)
        assert rad == {"name": "Granskyta C", "products": [], "addons": []}
        assert await gs.arbetsyta(app.state.storage, {"tenant_id": kund, "kund_workspace_id": ARBETSYTA}) == {
            "namn": "Granskyta C", "produkter": [], "tillagg": [],
        }
        # Ett id i fel form ger ingenting, utan att fråga.
        assert await app.state.storage.hamta_granskarens_arbetsyta(tenant_id=kund, kund_workspace_id="x") is None
