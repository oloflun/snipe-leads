"""Kundens egna uppgifter i utskicken (P1 Redo att skicka, app/api/beredskap.py).

`GET`/`PUT /api/kunduppgifter` och lagringens `spara_kunduppgifter`: fyra fält,
tenanten ur nyckeln, kundbesöket nekas, och foten och sändspärren läser de nya
värdena.
"""

from __future__ import annotations

import uuid

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.agent.leads_tools import lagstadgad_fot
from app.api import beredskap as api
from app.config import get_settings
from app.leads import beredskap
from app.storage.memory import MemoryStorage

pytestmark = pytest.mark.anyio

ORGNR = "556824-9022"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def app() -> FastAPI:
    app = FastAPI()
    app.include_router(api.router)
    app.state.storage = MemoryStorage()
    return app


async def _kund(app: FastAPI, slug: str = "kund-ab12cd34", namn: str = "Ny kund") -> tuple[dict, str]:
    storage = app.state.storage
    tenant = await storage.create_tenant(slug=slug, name=namn, kraver_avtal=False)
    nyckel = f"snajp_live_{uuid.uuid4().hex}"
    await storage.create_api_key(tenant["id"], tenant_name=tenant["name"], raw_key=nyckel)
    return tenant, nyckel


def _klient(app: FastAPI, nyckel: str) -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test", headers={"X-API-Key": nyckel})


async def test_skriv_och_las(app):
    tenant, nyckel = await _kund(app)
    async with _klient(app, nyckel) as k:
        svar = await k.put("/api/kunduppgifter", json={
            "foretagsnamn": "  Exempelbolaget   AB ", "orgnr": "5568249022",
            "foretagsadress": "Storgatan 1, 111 22 Stockholm", "policy_url": "exempelbolaget.se/integritet",
        })
        assert svar.status_code == 200, svar.text
        data = svar.json()
        assert data["foretagsnamn"] == "Exempelbolaget AB"
        assert data["orgnr"] == ORGNR
        assert data["policy_url"] == "https://exempelbolaget.se/integritet"
        assert data["sparat"] == ["foretagsadress", "foretagsnamn", "orgnr", "policy_url"]
        last = (await k.get("/api/kunduppgifter")).json()
    assert last == {k: v for k, v in data.items() if k != "sparat"}
    # Nycklarnas namnkopia, som utkasten skriver avsändarnamnet ur, följer med.
    assert (await app.state.storage.validate_api_key(nyckel))["tenant_name"] == "Exempelbolaget AB"
    # Bara registrets tre fält rördes (och länkens ursprung, som nollställs
    # när kunden sparar den själv): inget annat i raden.
    rad = await app.state.storage.get_customer_details(tenant["id"])
    assert set(rad) <= {"tenant_id", "orgnr", "foretagsadress", "policy_url", "policy_url_kalla", "updated_at"}
    assert rad.get("policy_url_kalla") is None


async def test_none_ror_inte_och_tom_strang_nollstaller(app):
    tenant, nyckel = await _kund(app, namn="Exempelbolaget AB")
    async with _klient(app, nyckel) as k:
        await k.put("/api/kunduppgifter", json={"orgnr": ORGNR, "policy_url": "https://exempel.test/p"})
        svar = (await k.put("/api/kunduppgifter", json={"policy_url": ""})).json()
        assert svar["policy_url"] is None and svar["orgnr"] == ORGNR
        assert svar["foretagsnamn"] == "Exempelbolaget AB" and svar["sparat"] == ["policy_url"]
        tomt = (await k.put("/api/kunduppgifter", json={})).json()
        assert tomt["sparat"] == [] and tomt["orgnr"] == ORGNR


@pytest.mark.parametrize(
    "kropp,kod",
    [
        ({"foretagsnamn": "   "}, "foretagsnamn"),
        ({"orgnr": "123"}, "orgnr"),
        ({"orgnr": "556824-9023"}, "orgnr"),
        ({"policy_url": "inte en adress"}, "policy_url"),
        ({"policy_url": "ftp://exempel.test/p"}, "policy_url"),
    ],
)
async def test_felkoder(app, kropp, kod):
    _, nyckel = await _kund(app)
    async with _klient(app, nyckel) as k:
        svar = await k.put("/api/kunduppgifter", json=kropp)
    assert svar.status_code == 422
    detalj = svar.json()["detail"]
    assert detalj["code"] == kod and detalj["meddelande"] and detalj["message"] != detalj["meddelande"]


async def test_okant_falt_nekas(app):
    _, nyckel = await _kund(app)
    async with _klient(app, nyckel) as k:
        svar = await k.put("/api/kunduppgifter", json={"faktureringsadress": "x"})
    assert svar.status_code == 422


async def test_kundbesoket_skriver_ingenting(app):
    tenant, nyckel = await _kund(app, namn="Exempelbolaget AB")
    async with _klient(app, nyckel) as k:
        i_fragan = await k.put("/api/kunduppgifter?is_test=true", json={"foretagsnamn": "Annat AB"})
        i_kroppen = await k.put("/api/kunduppgifter", json={"foretagsnamn": "Annat AB", "is_test": True})
        las = await k.get("/api/kunduppgifter?is_test=true")
    for svar in (i_fragan, i_kroppen):
        assert svar.status_code == 403 and svar.json()["detail"]["code"] == "kundbesok"
    assert las.status_code == 200 and las.json()["foretagsnamn"] == "Exempelbolaget AB"


async def test_en_annan_kunds_nyckel_ser_aldrig_raden(app):
    a, nyckel_a = await _kund(app, slug="kund-aaaa1111", namn="Kund A AB")
    _, nyckel_b = await _kund(app, slug="kund-bbbb2222", namn="Kund B AB")
    async with _klient(app, nyckel_a) as k:
        await k.put("/api/kunduppgifter", json={"policy_url": "https://a.test/policy", "orgnr": ORGNR})
    async with _klient(app, nyckel_b) as k:
        b = (await k.get("/api/kunduppgifter")).json()
        await k.put("/api/kunduppgifter", json={"foretagsnamn": "Kund B Nytt AB"})
    assert b == {
            "foretagsnamn": "Kund B AB", "orgnr": None, "foretagsadress": None,
            "policy_url": None, "policy_url_kalla": None,
        }
    assert app.state.storage.tenants[a["id"]]["name"] == "Kund A AB"
    assert (await app.state.storage.validate_api_key(nyckel_a))["tenant_name"] == "Kund A AB"


async def test_foten_och_beredskapen_laser_de_nya_vardena(app, monkeypatch):
    monkeypatch.setenv("PUBLIK_BAS_URL", "https://app.exempel.test")
    get_settings.cache_clear()
    try:
        tenant, nyckel = await _kund(app, namn="Ny kund")
        storage = app.state.storage
        fore = await beredskap.utskicksberedskap(storage, tenant["id"], mottagare="anna@kund.test")
        assert {k["nyckel"]: k["galler"] for k in fore["krav"]}["policylank"] is True
        async with _klient(app, nyckel) as k:
            await k.put("/api/kunduppgifter", json={
                "foretagsnamn": "Exempelbolaget AB", "policy_url": "https://exempelbolaget.se/integritet",
            })
        efter = await beredskap.utskicksberedskap(storage, tenant["id"], mottagare="anna@kund.test")
        krav = {k["nyckel"]: k for k in efter["krav"]}
        assert krav["policylank"]["uppfyllt"] and krav["foretagsnamn"]["uppfyllt"]
        fot = await lagstadgad_fot(storage, tenant["id"], "anna@kund.test", "Hej Anna,\n\nEn rad.")
        assert "Exempelbolaget AB" in fot and "https://exempelbolaget.se/integritet" in fot
    finally:
        get_settings.cache_clear()
