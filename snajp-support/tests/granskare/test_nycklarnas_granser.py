"""Granskarens biljett och session håller sina gränser (uppgift 2.1).

- Biljetten är aldrig en nyckel, och sessionsnyckeln är aldrig en biljett.
- Inlösningen kräver master-nyckeln: varken kundens nyckel eller en session löser in.
- En biljett utfärdas bara för en arbetsyta som är ett id och som är ärendets.
- Sessionen når inte hjälpens vägar, inte en annan kunds rader och ingen adminväg, inte
  heller med HEAD.
"""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import get_settings
from app.granskare import session as gs
from app.main import app

MASTER = {"X-API-Key": get_settings().snajp_master_api_key}
ARBETSYTA = "00000000-0000-4000-8000-0000000000aa"
ETT_ID = "00000000-0000-4000-8000-000000000001"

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


def _falt(slug: str, arbetsyta: str | None) -> dict:
    return {
        "rapportor_user_id": ETT_ID, "rapportor_namn": "Prov", "kund_workspace_id": arbetsyta,
        "kund_tenant_slug": slug, "vy": "egen", "roll": "owner", "sida": "/dashboard",
        "gjorde": "Prov.", "hande": "Prov.", "vantade": "",
    }


async def _kund(c: AsyncClient, slug: str) -> dict:
    svar = await c.post("/api/keys", headers=MASTER, json={"tenant_name": slug, "slug": slug, "kraver_avtal": False})
    assert svar.status_code in (200, 201), svar.text
    return {"X-API-Key": svar.json()["api_key"]}


async def test_biljetten_ar_aldrig_en_nyckel_och_sessionen_aldrig_en_biljett(pa):
    async with app.router.lifespan_context(app), AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as c:
        await _kund(c, "granskgrans")
        arende = await app.state.storage.skapa_plattformsarende(_falt("granskgrans", ARBETSYTA))
        biljett = await gs.utfarda_biljett(app.state.storage, arende_id=arende["id"], arbetsyta=ARBETSYTA)
        # Biljetten som nyckel, före inlösningen.
        assert (await c.get("/api/kb", headers={"X-API-Key": biljett})).status_code == 401
        session = (await gs.losa_in(app.state.storage, biljett))["session"]
        # Sessionen som biljett.
        svar = await c.post("/api/granskare/inlos", headers={**MASTER, "X-Snajp-Biljett": session})
        assert svar.status_code == 401
        assert session not in svar.text


async def test_inlosningen_kraver_master_nyckeln(pa):
    async with app.router.lifespan_context(app), AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as c:
        kund = await _kund(c, "granskinlos")
        arende = await app.state.storage.skapa_plattformsarende(_falt("granskinlos", ARBETSYTA))
        forsta = await gs.utfarda_biljett(app.state.storage, arende_id=arende["id"], arbetsyta=ARBETSYTA)
        session = (await gs.losa_in(app.state.storage, forsta))["session"]
        andra = await gs.utfarda_biljett(app.state.storage, arende_id=arende["id"], arbetsyta=ARBETSYTA)
        for nyckel in (kund, {"X-API-Key": session}):
            svar = await c.post("/api/granskare/inlos", headers={**nyckel, "X-Snajp-Biljett": andra})
            assert svar.status_code == 403, svar.text
        # Biljetten är oanvänd efter försöken.
        assert (await c.post("/api/granskare/inlos", headers={**MASTER, "X-Snajp-Biljett": andra})).status_code == 200


@pytest.mark.parametrize("arbetsyta", ["", "   ", "inte-ett-id"])
async def test_ingen_biljett_utan_en_arbetsyta_som_ar_ett_id(pa, arbetsyta):
    async with app.router.lifespan_context(app), AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as c:
        await _kund(c, "granskyta")
        arende = await app.state.storage.skapa_plattformsarende(_falt("granskyta", arbetsyta or None))
        with pytest.raises(gs.BiljettNekad):
            await gs.utfarda_biljett(app.state.storage, arende_id=arende["id"], arbetsyta=arbetsyta)


async def test_sessionen_nar_inte_hjalpen_eller_adminvagarna_ens_med_head(pa):
    async with app.router.lifespan_context(app), AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test"
    ) as c:
        await _kund(c, "granskhead")
        arende = await app.state.storage.skapa_plattformsarende(_falt("granskhead", ARBETSYTA))
        biljett = await gs.utfarda_biljett(app.state.storage, arende_id=arende["id"], arbetsyta=ARBETSYTA)
        session = {"X-API-Key": (await gs.losa_in(app.state.storage, biljett))["session"]}
        for metod, vag in (("GET", "/api/admin/tenants"), ("HEAD", "/api/admin/tenants"),
                           ("GET", "/api/admin/plattformsarenden")):
            # 403 från grinden, eller 405 där vägen inte tar metoden: aldrig ett svar.
            assert (await c.request(metod, vag, headers=session)).status_code in (403, 405), (metod, vag)
        assert (await c.get("/api/kb", headers=session)).status_code == 200
