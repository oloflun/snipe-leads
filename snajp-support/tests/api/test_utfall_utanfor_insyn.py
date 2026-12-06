"""Granskningens småsak (P11, 2026-12-06): ett utfall på ett bolag med leads
utanför insynen ger samma svar som en post som inte finns (404 not_found),
så att säljaren inte kan pröva vilka bolag som är leads i en annan produkt.
"""

from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.api.test_omfang_crm import V1, _crm_kund, _rubriker

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _saljare(kund: dict, ids: dict, **extra) -> dict:
    return {**kund, **_rubriker("saljare", {"produkter": [ids["produkt_a"]], **extra})}


async def test_utfall_utanfor_insynen_ar_samma_svar_som_en_post_som_inte_finns():
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", timeout=30) as client:
            kund, tid, ids, bolag = await _crm_kund(client)
            saljare = _saljare(kund, ids)
            utanfor = await client.post(f"{V1}/companies/{bolag['b']}/outcome", headers=saljare,
                                        json={"outcome": "no_answer"})
            saknas = await client.post(f"{V1}/companies/{uuid.uuid4()}/outcome", headers=saljare,
                                       json={"outcome": "no_answer"})
            assert utanfor.status_code == saknas.status_code == 404, (utanfor.text, saknas.text)
            assert utanfor.json() == saknas.json()
            assert (await app.state.storage.get_prospect(tid, ids["b"]["prospekt"]))["status"] == "won"


