"""Utkast i mängd är en körning (granskningen S2).

`POST /api/leads/listor/{id}/utkast` och `POST /api/leads/uppfoljningar/skapa`
startar research och utkast för många bolag: de kräver körrätt, som Kör Iris.
Dubblettkontrollen inne i listans väg ser hela kunden: ett bolag som redan är
ett lead utanför säljarens insyn hoppas över, utan att säljaren får se vilket
lead det är.
"""

from __future__ import annotations

import json
import uuid

import pytest
from httpx import ASGITransport, AsyncClient

import app.api.leads as leads_api
from app.config import get_settings
from app.main import app
from tests.leads.test_omfang_lagring import B_NAMN, KIM, _bygg

MASTER = {"X-API-Key": get_settings().snajp_master_api_key}


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _saljare(produkt: str, *, kor_iris: bool) -> dict:
    return {"X-Snajp-User": KIM, "X-Snajp-Roll": "saljare",
            "X-Snajp-Insyn": json.dumps({"produkter": [produkt], "kor_iris": kor_iris})}


@pytest.mark.anyio
async def test_utkast_i_mangd_kraver_korratt_och_hoppar_over_bolag_utanfor_insynen(monkeypatch):
    monkeypatch.setattr(leads_api, "_require_live_llm", lambda: None)
    koade: list[list[str]] = []

    async def _lagg(_app, _tenant, prospekt, **_k):
        koade.append([p["company_name"] for p in prospekt])
        return []

    monkeypatch.setattr(leads_api, "_lagg_prospektjobb", _lagg)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", timeout=30) as client:
            svar = await client.post("/api/keys", headers=MASTER, json={"tenant_name": f"Korratt {uuid.uuid4().hex[:6]}"})
            kund, tid = {"X-API-Key": svar.json()["api_key"]}, svar.json()["tenant_id"]
            storage = app.state.storage
            ids = await _bygg(storage, tid)
            lista = await storage.create_lead_list(tid, titel="Ringlistan", icp={}, antal=2)
            for namn in (B_NAMN[0], "Exempelbolaget AB"):
                await storage.add_lead_list_item(tid, list_id=lista["id"], company_name=namn)

            utan = {**kund, **_saljare(ids["produkt_a"], kor_iris=False)}
            for vag, kropp in ((f"/api/leads/listor/{lista['id']}/utkast", {}),
                               ("/api/leads/uppfoljningar/skapa", {"prospect_ids": [str(ids["a_kim"]["prospekt"])]})):
                nekad = await client.post(vag, headers=utan, json=kropp)
                assert nekad.status_code == 403 and nekad.json()["detail"]["code"] == "roll_saknar_ratt", (vag, nekad.text)

            med = {**kund, **_saljare(ids["produkt_a"], kor_iris=True)}
            svar = await client.post(f"/api/leads/listor/{lista['id']}/utkast", headers=med, json={})
            assert svar.status_code == 202, svar.text
            # B-bolaget finns redan som lead i produkt B: det hoppas över och syns inte.
            assert koade == [["Exempelbolaget AB"]]
            assert str(ids["b"]["prospekt"]) not in svar.text and B_NAMN[0] not in svar.text
            assert svar.json()["hoppade"].get("utanfor_insyn") == 1


@pytest.mark.anyio
async def test_en_skyddad_lista_tas_bort_bara_av_agare_och_admin():
    """Orkestratörens beslut efter granskningen av samlat (småsak 8): körrätt
    räcker för en vanlig lista men inte för kundens skyddade uteslutningslista."""
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", timeout=30) as client:
            svar = await client.post("/api/keys", headers=MASTER, json={"tenant_name": f"Skyddad {uuid.uuid4().hex[:6]}"})
            kund, tid = {"X-API-Key": svar.json()["api_key"]}, svar.json()["tenant_id"]
            storage = app.state.storage
            ids = await _bygg(storage, tid)
            saljare = {**kund, **_saljare(ids["produkt_a"], kor_iris=True)}
            admin = {**kund, "X-Snajp-User": KIM, "X-Snajp-Roll": "admin"}

            vanlig = await storage.create_lead_list(tid, titel="Ringlistan", icp={}, antal=1)
            await storage.set_lead_list_status(tid, vanlig["id"], status="klar")
            svar = await client.delete(f"/api/leads/listor/{vanlig['id']}", headers=saljare)
            assert svar.status_code == 200, svar.text

            from tests.leads.test_skyddad_lista import _rad
            salt = (await client.get("/api/leads/uteslutning", headers=kund)).json()["salt"]
            skapad = await client.post("/api/leads/uteslutning", headers=kund,
                                       json={"titel": "Kunder", "rader": [_rad(salt, namn="Kunden AB")]})
            assert skapad.status_code == 201, skapad.text
            skyddad = skapad.json()["list"]
            assert skyddad["skyddad"] is True
            nekad = await client.delete(f"/api/leads/listor/{skyddad['id']}", headers=saljare)
            assert nekad.status_code == 403 and nekad.json()["detail"]["code"] == "roll_saknar_ratt", nekad.text
            assert await storage.get_lead_list(tid, skyddad["id"])
            svar = await client.delete(f"/api/leads/listor/{skyddad['id']}", headers=admin)
            assert svar.status_code == 200, svar.text
