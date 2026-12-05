"""Policylänken som sökningen hittat är märkt, och skriver aldrig över kundens.

Granskningen 2026-12-05 (P1 rättning 1 och 15):

* En länk som sökningen hittat ska synas som hittad automatiskt
  (`policy_url_kalla == "webbplats"`) tills kunden sparat den själv.
* Sökningens skrivning är villkorad på att fältet är tomt. En länk som kunden
  sparar medan sökningen pågår skrivs inte över.

Hämtaren är en stubb: inga nätanrop.
"""

from __future__ import annotations

import uuid

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.api import beredskap as api
from app.storage.memory import MemoryStorage

pytestmark = pytest.mark.anyio

HITTAD = "https://bolaget.se/integritetspolicy"
KUNDENS = "https://bolaget.se/var-egen-policy"


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _app(monkeypatch, sok) -> tuple[FastAPI, dict, AsyncClient]:
    app = FastAPI()
    app.include_router(api.router)
    app.state.storage = storage = MemoryStorage()
    tenant = await storage.create_tenant(slug="kund-ab12cd34", name="Bolaget AB", kraver_avtal=False)
    nyckel = f"snajp_live_{uuid.uuid4().hex}"
    await storage.create_api_key(tenant["id"], tenant_name=tenant["name"], raw_key=nyckel)
    monkeypatch.setattr(api, "_policysok", sok)
    klient = AsyncClient(transport=ASGITransport(app=app), base_url="http://test", headers={"X-API-Key": nyckel})
    return app, tenant, klient


async def test_en_hittad_lank_ar_markt_tills_kunden_sparar_den(monkeypatch):
    app, _tenant, klient = await _app(monkeypatch, lambda url: HITTAD)
    async with klient as k:
        fore = (await k.get("/api/kunduppgifter")).json()
        assert fore["policy_url"] is None and fore["policy_url_kalla"] is None

        sok = (await k.post("/api/kunduppgifter/policylank", json={"webbplats": "bolaget.se"})).json()
        assert sok == {"policy_url": HITTAD, "hittad": True, "redan": False}
        last = (await k.get("/api/kunduppgifter")).json()
        assert last["policy_url"] == HITTAD and last["policy_url_kalla"] == "webbplats"

        # Ett annat fält sparas: länken är fortfarande den sökningen hittade.
        annat = (await k.put("/api/kunduppgifter", json={"orgnr": "556824-9022"})).json()
        assert annat["policy_url_kalla"] == "webbplats"

        # Kunden sparar länken själv, också oförändrad: då är den kundens.
        sparad = (await k.put("/api/kunduppgifter", json={"policy_url": HITTAD})).json()
        assert sparad["policy_url"] == HITTAD and sparad["policy_url_kalla"] is None
        assert (await k.get("/api/kunduppgifter")).json()["policy_url_kalla"] is None


async def test_adminens_lank_ar_inte_markt(monkeypatch):
    app, tenant, klient = await _app(monkeypatch, lambda url: HITTAD)
    storage = app.state.storage
    async with klient as k:
        await k.post("/api/kunduppgifter/policylank", json={"webbplats": "bolaget.se"})
        await storage.upsert_customer_details(tenant["id"], {"policy_url": KUNDENS})
        last = (await k.get("/api/kunduppgifter")).json()
    assert last["policy_url"] == KUNDENS and last["policy_url_kalla"] is None


async def test_en_lank_kunden_sparar_under_sokningen_skrivs_inte_over(monkeypatch):
    """Sökningen tar sekunder. Kunden hinner spara sin länk under tiden."""
    hallare: dict = {}

    def sok(url: str) -> str:
        # Det som hände medan sökningen hämtade sidor: kunden sparade sin länk.
        hallare["storage"].customer_details[hallare["tid"]] = {
            "tenant_id": hallare["tid"],
            "policy_url": KUNDENS,
        }
        return HITTAD

    app, tenant, klient = await _app(monkeypatch, sok)
    hallare.update(storage=app.state.storage, tid=tenant["id"])
    async with klient as k:
        svar = (await k.post("/api/kunduppgifter/policylank", json={"webbplats": "bolaget.se"})).json()
        last = (await k.get("/api/kunduppgifter")).json()
    assert svar == {"policy_url": KUNDENS, "hittad": False, "redan": True}
    assert last["policy_url"] == KUNDENS and last["policy_url_kalla"] is None
    handelser = [h for h in app.state.storage.platform_events if h.get("source") == "kunduppgifter"]
    assert handelser == [], "ingen händelse om en sparad länk när inget sparades"


async def test_lagringen_fyller_bara_ett_tomt_falt():
    storage = MemoryStorage()
    tenant = await storage.create_tenant(slug="kund-ab12cd34", name="Bolaget AB", kraver_avtal=False)
    tid = tenant["id"]
    assert await storage.fyll_policylank_om_tom(tid, HITTAD) is True
    assert (await storage.get_tenant(tid))["policy_url"] == HITTAD
    assert (await storage.get_customer_details(tid))["policy_url_kalla"] == "webbplats"
    # En andra sökning rör inte den första träffen, och aldrig kundens länk.
    assert await storage.fyll_policylank_om_tom(tid, "https://bolaget.se/annan") is False
    await storage.spara_kunduppgifter(tid, policy_url=KUNDENS)
    assert await storage.fyll_policylank_om_tom(tid, HITTAD) is False
    assert (await storage.get_tenant(tid))["policy_url"] == KUNDENS
    assert (await storage.get_customer_details(tid))["policy_url_kalla"] is None
    # Nollställd länk: fältet är tomt igen och får fyllas.
    await storage.spara_kunduppgifter(tid, policy_url="")
    assert await storage.fyll_policylank_om_tom(tid, HITTAD) is True


def test_hjalpen_sager_nar_lanken_soks_och_att_den_ska_kontrolleras():
    """P1 rättning 5: artikeln sa att länken letas upp när arbetsytan skapas. För den som
    började med Testa först söks den när provperioden startar, och en hittad länk är märkt."""
    from app.tenants.snajp_hjalp_crm import PRODUKTHJALP_CRM

    text = next(a for a in PRODUKTHJALP_CRM if a["title"] == "Snajp CRM: Inställningar")["content"]
    assert "startar provperioden" in text and "Testa först" in text
    assert "Hittad på er webbplats" in text and "Spara uppgifterna" in text
