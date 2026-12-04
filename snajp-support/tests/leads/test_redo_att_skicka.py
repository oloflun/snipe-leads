"""Redo att skicka, hela vägen (planen 2026-12-04, P1).

Buddy hade kört Iris och fått utkast, men varje mejl till en namngiven person
stoppades av policylänken, och fältet fanns bara i adminens kundregister.
Målet: en kund med bara Leads går från uppstart till första godkända utskick
utan att Snajp gör något för hand. Här, mot MemoryStorage och en påhittad
sändare:

1. Beredskapen säger att policylänken stoppar just det här utkastet.
2. Godkänn och skicka stoppas, och svaret pekar ut kravet och fältet.
3. Kunden fyller i länken själv (PUT /api/kunduppgifter).
4. Beredskapen är uppfylld, och samma utkast går ut med länken i foten.

Inget riktigt utskick, inget nätverk.
"""

from __future__ import annotations

import uuid

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.api import beredskap as beredskap_api
from app.api import leads as leads_api
from app.leads import scheduler
from app.storage.memory import MemoryStorage
from tests.leads.test_scheduler import TENANT, WITHIN_WINDOW_UTC, _FakeSendProvider, _seed

pytestmark = pytest.mark.anyio

POLICY = "https://testbolaget.example/integritetspolicy"


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def test_fran_stopp_till_skickat_utan_snajps_hand(monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "publik_bas_url", "https://snajp.test")
    storage, provider = MemoryStorage(), _FakeSendProvider()
    # Ett utkast i granskningskön till en namngiven person, hos en kund utan policylänk.
    item_id, thread_id, _ = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC, autonomy="draft", body="Hej Anna, jag såg en signal.\n")
    storage.outreach_messages[TENANT] = [m for m in storage.outreach_messages[TENANT] if m["thread_id"] != "historik"]
    storage.send_queue[TENANT][-1]["status"] = "awaiting_review"
    storage.outreach_threads[TENANT][thread_id]["prospect_email"] = "anna.svensson@exempel.test"
    storage.tenants[TENANT].update({"slug": "kund-ab12cd34", "active": True, "kraver_avtal": False})
    nyckel = f"snajp_live_{uuid.uuid4().hex}"
    await storage.create_api_key(TENANT, tenant_name="Testbolaget AB", raw_key=nyckel)

    # Sändfönstret är vardagar 08–16: testet ska inte bero på när det körs.
    riktig = scheduler.skicka_godkant
    monkeypatch.setattr(scheduler, "skicka_godkant", lambda *a, now, **k: riktig(*a, now=WITHIN_WINDOW_UTC, **k))
    monkeypatch.setattr("app.leads.send_provider.get_send_provider", lambda: provider)

    app = FastAPI()
    app.include_router(beredskap_api.router)
    app.include_router(leads_api.router)
    app.state.storage = storage
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", headers={"X-API-Key": nyckel}) as k:
        # 1. Beredskapen pekar ut policylänken för just det här utkastet.
        fore = (await k.get("/api/leads/beredskap", params={"ko": item_id})).json()
        policy = next(x for x in fore["krav"] if x["nyckel"] == "policylank")
        assert policy["galler"] is True and policy["atgard"]["ankare"] == "kund-policy"
        assert fore["redo"] is True  # info@-adresser hade gått ut

        # 2. Godkänn stoppas, och svaret bär kravet och vägen till fältet.
        stopp = (await k.post(f"/api/leads/queue/{item_id}/approve")).json()
        assert stopp["utfall"] == "blocked", stopp
        assert stopp["krav"]["nyckel"] == "policylank" and stopp["krav"]["falt"] == "policy_url"
        assert stopp["krav"]["atgard"]["sektion"] == "foretaget"
        assert "Inställningar › Företaget" in stopp["skal"]
        assert provider.sent == []

        # 3. Kunden fyller i länken själv.
        sparat = await k.put("/api/kunduppgifter", json={"policy_url": POLICY})
        assert sparat.status_code == 200 and sparat.json()["policy_url"] == POLICY

        # 4. Kravet är uppfyllt och samma utkast går ut, med länken i foten.
        efter = (await k.get("/api/leads/beredskap", params={"ko": item_id})).json()
        assert next(x for x in efter["krav"] if x["nyckel"] == "policylank")["galler"] is False
        skickat = (await k.post(f"/api/leads/queue/{item_id}/approve")).json()
    assert skickat["utfall"] == "sent", skickat
    assert skickat["krav"] is None
    assert len(provider.sent) == 1 and POLICY in provider.sent[0]["body"]
