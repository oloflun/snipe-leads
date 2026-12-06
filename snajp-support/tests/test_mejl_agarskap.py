"""Bara arbetsytans ägare och admin ändrar hur kunden skickar, också i backenden
(granskningen av P2 2026-12-05, fynd 2, 3 och 12; admin sedan orkestratörens
beslut 2026-12-06, rolltabellens handling `mejl`).

Före rättningen satt ägarregeln bara i Next-proxyn (`lib/crm/mejl.ts: mejlsparr`).
Backenden tog demonyckeln, som står som standardvärde i källkoden (prov test_05
fall a), och egen domän gick att lägga till, ersätta och kontrollera av vem som
helst med kundens nyckel, genom den generella proxyn.

Nu läser backenden rollen så som de nyare vägarna gör: Next-proxyn skickar den
inloggades id i X-Snajp-User (satt ur sessionen, aldrig från klienten), och
backenden slår upp personens roll i arbetsytan (`list_notismottagare`, samma
uppslag som kalenderns värdar). Ägare och admin skriver (`member` räknas som
admin, P11 val 1); säljare och läsare gör det inte. Demonyckeln, demoarbetsytan
(X-Snajp-Demo) och kundbesöket (`is_test`) skriver aldrig.
"""

from __future__ import annotations

import uuid

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.api import mejl as mejl_api
from app.api import sending_domains_api
from app.config import DEFAULT_TENANT_ID, get_settings
from app.storage.memory import MemoryStorage

pytestmark = pytest.mark.anyio

AGARE = "00000000-0000-4000-a000-00000000a6a1"
MEDLEM = "00000000-0000-4000-a000-00000000a6a2"
LASARE = "00000000-0000-4000-a000-00000000a6a3"
ADMIN = "00000000-0000-4000-a000-00000000a6a4"
SALJARE = "00000000-0000-4000-a000-00000000a6a5"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def app(monkeypatch) -> FastAPI:
    from app import sending_domains

    async def _resend(method, path, **kw):
        # Ingen riktig leverantör: domänen "skapas" och "kontrolleras" här.
        return {"id": "d1", "status": "not_started", "records": []} if method == "POST" and path == "/domains" else {}

    monkeypatch.setattr(sending_domains, "_request", _resend)
    app = FastAPI()
    app.include_router(mejl_api.router)
    app.include_router(sending_domains_api.router)
    app.state.storage = MemoryStorage()
    return app


async def _kund(app: FastAPI, tenant_id: str | None = None) -> tuple[str, str]:
    storage = app.state.storage
    if tenant_id is None:
        tenant = await storage.create_tenant(slug="exempelbolaget", name="Exempelbolaget AB", kraver_avtal=False)
        tenant_id = tenant["id"]
    storage.tenants[tenant_id]["mejlval"] = None
    storage.notismottagare[tenant_id] = [
        {"user_id": AGARE, "email": "agare@exempel.test", "roll": "owner"},
        {"user_id": MEDLEM, "email": "medlem@exempel.test", "roll": "member"},
        {"user_id": LASARE, "email": "lasare@exempel.test", "roll": "viewer"},
        {"user_id": ADMIN, "email": "admin@exempel.test", "roll": "admin"},
        {"user_id": SALJARE, "email": "saljare@exempel.test", "roll": "saljare"},
    ]
    nyckel = f"snajp_live_{uuid.uuid4().hex}"
    await storage.create_api_key(tenant_id, tenant_name="Exempelbolaget AB", raw_key=nyckel)
    return tenant_id, nyckel


#: Rollen Next-proxyn skickar för personen (omfangsrubriker, planen P11): det lagrade
#: värdet genom app.roller.roll_ur, så `member` är admin. Ett okänt id får ingen roll.
PROXYNS_ROLL = {AGARE: "agare", MEDLEM: "admin", LASARE: "lasare", ADMIN: "admin", SALJARE: "saljare"}


def _klient(app: FastAPI, nyckel: str, **huvuden: str) -> AsyncClient:
    roll = PROXYNS_ROLL.get(huvuden.get("X-Snajp-User") or "")
    if roll and "X-Snajp-Roll" not in huvuden:
        huvuden = {**huvuden, "X-Snajp-Roll": roll}
    return AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test", headers={"X-API-Key": nyckel, **huvuden}
    )


async def _skrivningar(k: AsyncClient, avsandare_id: str, fraga: str = "") -> list:
    return [
        await k.put(f"/api/mejl/val{fraga}", json={"mejlval": "snajp_adress", "vidare_till": "svar@exempel.test"}),
        await k.put(f"/api/mejl/avsandare/{avsandare_id}{fraga}", json={"namn": "Nytt namn"}),
        await k.post(f"/api/sending-domain{fraga}", json={"domain": "exempel.test", "reply_to": "svar@exempel.test"}),
        await k.post(f"/api/sending-domain/verify{fraga}"),
    ]


async def _snajprad(app: FastAPI, tenant_id: str) -> str:
    from app.leads import avsandare

    return (await avsandare.sakra_snajp_adress(app.state.storage, tenant_id))["id"]


async def test_demonyckeln_skriver_aldrig(app):
    app.state.storage.tenants[DEFAULT_TENANT_ID] = {
        "id": DEFAULT_TENANT_ID, "slug": "nordlys-handel", "name": "Nordlys Handel", "active": True, "mejlval": None,
    }
    rad = await _snajprad(app, DEFAULT_TENANT_ID)
    async with _klient(app, get_settings().snajp_demo_api_key, **{"X-Snajp-User": AGARE}) as k:
        svar = await _skrivningar(k, rad)
        las = await k.get("/api/mejl")
    assert [s.status_code for s in svar] == [403] * 4, [s.text for s in svar]
    assert {s.json()["detail"]["code"] for s in svar} == {"demo"}
    assert las.status_code == 200
    assert app.state.storage.tenants[DEFAULT_TENANT_ID]["mejlval"] is None


async def test_demoarbetsytan_skriver_aldrig(app):
    tid, nyckel = await _kund(app)
    rad = await _snajprad(app, tid)
    async with _klient(app, nyckel, **{"X-Snajp-User": AGARE, "X-Snajp-Demo": "true"}) as k:
        svar = await _skrivningar(k, rad)
    assert [s.status_code for s in svar] == [403] * 4
    assert {s.json()["detail"]["code"] for s in svar} == {"demo"}


async def test_testkunden_valjer_trots_demomarkeringen(app):
    """En testkund (`testkund-<…>`) bär X-Snajp-Demo tills provperioden startar (migration
    040 och 172). Före rättningen nekades valet med 403 `demo`, och rutan Välj hur ni
    skickar visades aldrig för en ny kund som valt Testkund i onboardingen (Antons fynd
    i development 2026-12-06). Demoarbetsytan ovan nekas som förut."""
    storage = app.state.storage
    tenant = await storage.create_tenant(slug="testkund-ab12cd34", name="Testbolaget AB", kraver_avtal=False)
    tid, nyckel = await _kund(app, tenant["id"])
    await _snajprad(app, tid)
    async with _klient(app, nyckel, **{"X-Snajp-User": AGARE, "X-Snajp-Demo": "true"}) as k:
        svar = await k.put("/api/mejl/val", json={"mejlval": "snajp_adress", "vidare_till": "svar@exempel.test"})
    assert svar.status_code == 200, svar.text
    assert storage.tenants[tid]["mejlval"] == "snajp_adress"


@pytest.mark.parametrize("anvandare", [SALJARE, LASARE, None, "inte-ett-id", str(uuid.uuid4())])
async def test_saljare_lasare_och_okanda_skriver_aldrig(app, anvandare):
    tid, nyckel = await _kund(app)
    rad = await _snajprad(app, tid)
    huvuden = {"X-Snajp-User": anvandare} if anvandare else {}
    async with _klient(app, nyckel, **huvuden) as k:
        svar = await _skrivningar(k, rad)
    assert [s.status_code for s in svar] == [403] * 4, [s.text for s in svar]
    detalj = svar[0].json()["detail"]
    # Läsaren, säljaren och en person utan roll stoppas redan av rolltabellen (P11,
    # `lasroll` för läsaren, `roll_saknar_ratt` för säljaren); når anropet mejlkontrollen
    # svarar den `bara_agare`.
    assert detalj["code"] in ("bara_agare", "lasroll", "roll_saknar_ratt") and detalj["meddelande"]
    if detalj["code"] == "bara_agare":
        assert detalj["message_en"]
    assert app.state.storage.tenants[tid]["mejlval"] is None
    assert getattr(app.state.storage, "_sending_domains", {}).get(tid) is None


@pytest.mark.parametrize("anvandare", [AGARE, ADMIN, MEDLEM])
async def test_agaren_och_admin_skriver(app, anvandare):
    """Orkestratörens beslut 2026-12-06: handlingen `mejl` är ägarens och adminens."""
    tid, nyckel = await _kund(app)
    rad = await _snajprad(app, tid)
    async with _klient(app, nyckel, **{"X-Snajp-User": anvandare}) as k:
        svar = await _skrivningar(k, rad)
    assert [s.status_code for s in svar] == [200] * 4, [s.text for s in svar]
    assert app.state.storage.tenants[tid]["mejlval"] == "snajp_adress"


async def test_kundbesoket_skriver_aldrig(app):
    """Proxyn lägger `is_test=true` på varje skrivning under ett kundbesök. Domänvägarna tog det inte."""
    tid, nyckel = await _kund(app)
    rad = await _snajprad(app, tid)
    async with _klient(app, nyckel, **{"X-Snajp-User": AGARE}) as k:
        svar = await _skrivningar(k, rad, "?is_test=true")
        kropp = await k.post("/api/sending-domain", json={"domain": "exempel.test", "reply_to": "a@exempel.test", "is_test": True})
    assert [s.status_code for s in svar] == [403] * 4
    assert {s.json()["detail"]["code"] for s in svar} == {"kundbesok"}
    assert kropp.status_code == 403 and kropp.json()["detail"]["code"] == "kundbesok"


@pytest.mark.parametrize("stavning", ["yes", "on", "YES", "On", "True", "1", "t", "y"])
async def test_kundbesoket_skriver_aldrig_hur_is_test_an_stavas(app, stavning):
    """Andra rättningsrundan (2026-12-06): ägarkontrollen godtog bara true och 1,
    medan FastAPI läser yes, on och fler som sant. Med en annan stavning nådde
    ett kundbesök ägarkontrollen i stället för att nekas (granskarens prov2)."""
    tid, nyckel = await _kund(app)
    rad = await _snajprad(app, tid)
    async with _klient(app, nyckel, **{"X-Snajp-User": AGARE}) as k:
        svar = await _skrivningar(k, rad, f"?is_test={stavning}")
        verify = await k.post(f"/api/sending-domain/verify?is_test={stavning}")
    assert [s.status_code for s in [*svar, verify]] == [403] * 5
    assert {s.json()["detail"]["code"] for s in [*svar, verify]} == {"kundbesok"}


@pytest.mark.parametrize("stavning", ["false", "0", "no", "off", "False"])
async def test_ett_falskt_is_test_ar_inget_kundbesok(app, stavning):
    tid, nyckel = await _kund(app)
    rad = await _snajprad(app, tid)
    async with _klient(app, nyckel, **{"X-Snajp-User": AGARE}) as k:
        svar = await _skrivningar(k, rad, f"?is_test={stavning}")
    assert [s.status_code for s in svar] == [200] * 4, [s.text for s in svar]


async def test_domanen_tar_inga_okanda_falt(app):
    tid, nyckel = await _kund(app)
    async with _klient(app, nyckel, **{"X-Snajp-User": AGARE}) as k:
        svar = await k.post(
            "/api/sending-domain",
            json={"domain": "exempel.test", "reply_to": "a@exempel.test", "status": "verified", "tenant_id": "x"},
        )
    assert svar.status_code == 422
    assert getattr(app.state.storage, "_sending_domains", {}).get(tid) is None


async def test_mejlkontrollen_laser_den_lagrade_rollen_inte_rubriken(app):
    """En säljare som skickar rollen admin i rubriken skriver ändå inte: kontrollen
    slår upp den lagrade rollen (rubriken kan bara begränsa, aldrig höja)."""
    from app.api import deps

    tid, nyckel = await _kund(app)
    rad = await _snajprad(app, tid)
    async with _klient(app, nyckel, **{"X-Snajp-User": SALJARE, "X-Snajp-Roll": "admin"}) as k:
        svar = await _skrivningar(k, rad)
    assert [s.status_code for s in svar] == [403] * 4
    assert {s.json()["detail"]["code"] for s in svar} == {"bara_agare"}
    assert "admin" in deps._AGARFEL["bara_agare"][0] and "admins" in deps._AGARFEL["bara_agare"][1]
