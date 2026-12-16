"""Andra granskningen av P11, punkt 8: en säljare som kör Iris med egna
bolagsnamn får inte ta med, röra eller få veta något om ett befintligt lead
utanför sin insyn. Bolaget räknas som "fanns redan", utan namn och utan id.

Körningen går i bakgrunden utan begärans filter (dubblettskyddet ska se hela
kunden), så insynen bärs av körningens post (`insyn`) och prövas där.
"""

from __future__ import annotations

import asyncio

import pytest
from httpx import ASGITransport, AsyncClient

from app.api import leads as leads_api
from app.config import get_settings
from app.main import app
from tests.api.test_omfang_crm import _crm_kund, _rubriker

pytestmark = pytest.mark.anyio

FEJKAD = "sk-" + "a" * 37


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def live_llm(monkeypatch):
    # Låtsas att en nyckel är satt; inget anrop lämnar testet (uppslaget och researchen är stubbar).
    monkeypatch.setenv("LLM_PROVIDER", "deepseek")
    monkeypatch.setenv("MODEL", "deepseek-v4-flash")
    monkeypatch.setenv("DEEPSEEK_API_KEY", FEJKAD)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


async def _vanta(client, jobb: str, rubriker: dict) -> dict:
    data: dict = {}
    for _ in range(100):
        data = (await client.get(f"/api/jobs/{jobb}", headers=rubriker)).json()
        if data.get("status") in ("completed", "failed"):
            return data
        await asyncio.sleep(0.03)
    raise AssertionError(f"jobb {jobb} blev aldrig klart: {data}")


def _stubba(monkeypatch) -> list[str]:
    startade: list[str] = []

    async def _research(state, job_id, tenant, *, prospect_id, scope, overrides, is_test=False, batch_id=None,
                        struktur="a", **_):
        startade.append(str(prospect_id))

    async def _webb(namn, *, geografi=None):
        return None

    monkeypatch.setattr(leads_api, "_run_batch_prospect", _research)
    monkeypatch.setattr(leads_api, "sla_upp_webbplats", _webb)
    return startade


@pytest.mark.parametrize("scope", ["research", "sok"])
async def test_egna_namn_tar_inte_med_ett_lead_utanfor_insynen(live_llm, monkeypatch, scope):
    startade = _stubba(monkeypatch)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", timeout=30) as client:
            kund, tid, ids, _ = await _crm_kund(client)
            saljare = {**kund, **_rubriker("saljare", {"produkter": [ids["produkt_a"]], "kor_iris": True})}
            b = await app.state.storage.get_prospect(tid, ids["b"]["prospekt"])
            fore = {k: b.get(k) for k in ("produkt_id", "website", "status", "ansvarig_anvandare")}

            start = await client.post("/api/leads/runs/batch", headers=saljare, json={
                "limit": 2, "scope": scope, "produkt_id": ids["produkt_a"],
                "company_names": ["Bolaget Beta AB", "Nytt Exempelbolaget AB"],
            })
            assert start.status_code == 202, start.text
            klart = await _vanta(client, start.json()["jobs"][0]["job_id"], saljare)
            assert klart["status"] == "completed", klart

            text = str(klart)
            assert "Bolaget Beta AB" not in text, "körningen nämner bolaget utanför insynen"
            assert str(ids["b"]["prospekt"]) not in text
            assert str(ids["b"]["prospekt"]) not in startade, "B:s lead researchas"
            efter = await app.state.storage.get_prospect(tid, ids["b"]["prospekt"])
            assert {k: efter.get(k) for k in fore} == fore, "körningen ändrade B:s lead"
            assert klart["result"].get("fanns_redan") == 1, klart["result"]
            if scope == "research":
                # Det nya bolaget körs som förut.
                assert len(klart["result"]["jobs"]) == 1 and len(startade) == 1


async def test_egna_namn_tar_med_ett_lead_inom_insynen_som_forut(live_llm, monkeypatch):
    startade = _stubba(monkeypatch)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", timeout=30) as client:
            kund, tid, ids, _ = await _crm_kund(client)
            saljare = {**kund, **_rubriker("saljare", {"produkter": [ids["produkt_a"]], "kor_iris": True})}
            start = await client.post("/api/leads/runs/batch", headers=saljare, json={
                "limit": 1, "produkt_id": ids["produkt_a"], "company_names": ["Bolaget Alfa AB"],
            })
            assert start.status_code == 202, start.text
            klart = await _vanta(client, start.json()["jobs"][0]["job_id"], saljare)
            assert klart["status"] == "completed", klart
            assert startade == [str(ids["a_kim"]["prospekt"])]
            assert not klart["result"].get("fanns_redan")


def test_insynen_i_posten_tal_json_och_ett_trasigt_varde_ger_ingenting():
    import json

    from app import omfang

    o = omfang.Omfang(anvandare="kim", roll="saljare", produkter=frozenset({"p1"}), bara_tilldelade=True, kor_iris=True)
    tillbaka = omfang.ur_post(json.loads(json.dumps(omfang.till_post(o))))
    assert tillbaka == o
    assert omfang.till_post(omfang.Omfang(anvandare="kim", roll="admin")) is None, "admin ser allt"
    assert omfang.till_post(None) is None and omfang.ur_post(None) is None
    trasig = omfang.ur_post("nonsens")
    assert trasig is not None and not omfang.syns_prospekt_for({"produkt_id": "p1"}, trasig)
