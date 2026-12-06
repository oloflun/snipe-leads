"""Poängsättningen under huven syns aldrig för kunden (Antons fynd i development 2026-12-06).

Leadpanelen visade rutan "Förbedömning: förbedömning 0.0 av 3 · bra lead 15 % · prioritet låg,
Stödrad: …". Antons ord: poängsättningen är under huven och ska aldrig visas för kunden.

Grinden sitter i API-svaret, som webbplatsbedömningens: varje prospektrad går genom
`webbpool.for_kund`, och förbedömningen (`jev`: triage och klassning) lämnar den bara med
adminbeviset (`drift`, plattformsadmin). Lagringen har kvar allt.
"""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import DEFAULT_TENANT_ID, get_settings
from app.leads import webbpool
from app.main import app

DEMO = {"X-API-Key": get_settings().snajp_demo_api_key}
T = DEFAULT_TENANT_ID

JEV = {
    "triage": {"fit": 0.0, "skulle_falla": True, "fall_skal": ["fel bransch"], "stodrad": "Vi säljer verktyg."},
    "klassning": {"lage": "skugga", "sannolikhet": 0.15, "trafikniva": "låg", "insats": "liten"},
}

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


def test_for_kund_tar_bort_forbedomningen_utan_adminbeviset():
    rad = {"id": "p1", "company_name": "Bolaget AB", "jev": JEV, "score_breakdown": {"x": 1}}
    for far_se_webb in (False, True):
        ut = webbpool.for_kund(rad, far_se_webb, drift=False)
        assert "jev" not in ut
        # Motiveringen (kriterierna) är kundens; den står kvar.
        assert ut["score_breakdown"] == {"x": 1}
        assert webbpool.for_kund(rad, far_se_webb, drift=True)["jev"] == JEV
    lista = webbpool.listrad_for_kund(rad, None, False, drift=False)
    assert "jev" not in lista
    # Raden i lagringen rörs inte.
    assert rad["jev"] == JEV


async def test_prospektet_och_listan_bar_ingen_forbedomning_for_kunden(monkeypatch):
    monkeypatch.delenv("WEBBBEDOMNING_SYNLIG", raising=False)
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        p = await storage.create_prospect(T, company_name="Poängbolaget AB", contact_email="info@poang.test", origin="iris")
        await storage.spara_bedomning(T, p["id"], bedomning={"jev": JEV})
        assert (await storage.get_prospect(T, p["id"])).get("jev") == JEV
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as klient:
            ett = await klient.get(f"/api/leads/prospects/{p['id']}", headers=DEMO)
            alla = await klient.get("/api/leads/prospects", headers=DEMO)
        assert ett.status_code == 200, ett.text
        assert "jev" not in ett.json()["prospect"]
        lista = alla.json()
        rader = lista["prospects"] if isinstance(lista, dict) else lista
        rad = next(r for r in rader if r["id"] == p["id"])
        assert "jev" not in rad
        # Lagringen har kvar förbedömningen: motorn och plattformsadmin läser den.
        assert (await storage.get_prospect(T, p["id"])).get("jev") == JEV
