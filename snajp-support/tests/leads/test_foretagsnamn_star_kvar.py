"""Företagsnamnet kunden sparat står kvar när en ny nyckel utfärdas.

Granskningen 2026-12-05 (P1 rättning 12): `POST /api/keys` anropar
`create_tenant`, vars upsert skrev arbetsytans namn över `ss_tenants.name`.
Kunden som döpt om sig till "Exempelbolaget AB" under Inställningar ›
Företaget hette "Kim Exempel workspace" i foten igen efter nästa nyckel, och
då stoppade spärren varje utskick.

Här prövas vägen och minneslagringen. Postgres-satsen prövas i
tests/db/test_kunduppgifter_db.py (bara i CI).
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.api import beredskap as kundapi
from app.api import keys as nyckelapi
from app.api.deps import require_master_key
from app.storage.memory import MemoryStorage

pytestmark = pytest.mark.anyio

SLUG = "kund-ab12cd34"


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _app() -> FastAPI:
    app = FastAPI()
    app.include_router(nyckelapi.router)
    app.include_router(kundapi.router)
    app.state.storage = MemoryStorage()
    app.dependency_overrides[require_master_key] = lambda: {"master": True, "tenant_id": None}
    return app


async def _ny_nyckel(k: AsyncClient, namn: str) -> dict:
    svar = await k.post("/api/keys", json={"tenant_name": namn, "slug": SLUG, "kraver_avtal": False})
    assert svar.status_code == 201, svar.text
    return svar.json()


async def test_en_ny_nyckel_skriver_inte_over_namnet_kunden_sparat():
    app = _app()
    storage = app.state.storage
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as k:
        forsta = await _ny_nyckel(k, "Kim Exempel workspace")
        tid = forsta["tenant_id"]
        sparat = await k.put(
            "/api/kunduppgifter", json={"foretagsnamn": "Exempelbolaget AB"}, headers={"X-API-Key": forsta["api_key"]}
        )
        assert sparat.status_code == 200, sparat.text
        assert (await storage.get_tenant(tid))["namn_fran_kund"] is True

        # Kunden loggar in på en ny enhet, nyckeln roteras: arbetsytans namn skickas igen.
        andra = await _ny_nyckel(k, "Kim Exempel workspace")
        assert andra["tenant_id"] == tid
        assert andra["tenant_name"] == "Exempelbolaget AB"
        assert (await storage.get_tenant(tid))["name"] == "Exempelbolaget AB"
        # Nycklarnas namnkopia, som utkasten skriver avsändarnamnet ur, är också kundens.
        assert (await storage.validate_api_key(andra["api_key"]))["tenant_name"] == "Exempelbolaget AB"
        las = await k.get("/api/kunduppgifter", headers={"X-API-Key": andra["api_key"]})
        assert las.json()["foretagsnamn"] == "Exempelbolaget AB"


async def test_utan_sparat_namn_foljer_namnet_arbetsytan_som_forut():
    """Minnet speglar Postgres: ett omtag byter namnet tills kunden sparat ett eget."""
    storage = MemoryStorage()
    forsta = await storage.create_tenant(slug=SLUG, name="Ny kund", kraver_avtal=False)
    assert forsta.get("namn_fran_kund") is False
    andra = await storage.create_tenant(slug=SLUG, name="Bolaget i Exempelstad", kraver_avtal=False)
    assert andra["id"] == forsta["id"] and andra["name"] == "Bolaget i Exempelstad"
    assert len([t for t in storage.tenants.values() if t.get("slug") == SLUG]) == 1

    await storage.spara_kunduppgifter(forsta["id"], foretagsnamn="Exempelbolaget AB")
    tredje = await storage.create_tenant(slug=SLUG, name="Något annat", kraver_avtal=False)
    assert tredje["name"] == "Exempelbolaget AB" and tredje["namn_fran_kund"] is True


async def test_ett_annat_falt_marker_inte_namnet_som_kundens():
    storage = MemoryStorage()
    tenant = await storage.create_tenant(slug=SLUG, name="Ny kund", kraver_avtal=False)
    await storage.spara_kunduppgifter(tenant["id"], orgnr="556824-9022")
    assert (await storage.get_tenant(tenant["id"]))["namn_fran_kund"] is False


async def test_en_kund_utan_slug_i_minnet_faller_inte_create_tenant():
    """Tester sår kunder direkt i `tenants` utan slug. Granskarens prov föll på KeyError."""
    storage = MemoryStorage()
    storage.tenants["sadd"] = {"id": "sadd", "name": "Sådd kund", "active": True}
    ny = await storage.create_tenant(slug=SLUG, name="Ny kund", kraver_avtal=False)
    assert ny["slug"] == SLUG and ny["id"] != "sadd"
