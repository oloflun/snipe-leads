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

Det andra testet går stegspecens väg (docs/plan-buddy/p1.md steg 8): en ny kund
via POST /api/keys, och länken hittad av policysökningen mot en påhittad sajt.
Mejlvalet (P2) ger testsvitens genväg i conftest.py; regeln prövas i
test_mejlval_sparr.py.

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


# -- Stegspecens väg (docs/plan-buddy/p1.md steg 8) ------------------------------
#
# Granskningen 2026-12-05 (rättning 16): testet ovan sår kunden direkt i minnet
# och fyller i länken för hand. Stegspecen säger en NY kund via POST /api/keys
# och en länk som policysökningen hittar. Här går båda genom sina vägar, och
# hämtaren är en stubb: ingen sida hämtas på nätet.

SAJT = "https://bolaget.se"
HITTAD = "https://bolaget.se/integritetspolicy"
SIDOR = {
    "/": (
        "<html><head><title>Nybolaget AB</title></head><body><main><h1>Välkommen</h1></main>"
        '<footer><a href="/om-oss">Om oss</a> <a href="/integritetspolicy">Integritetspolicy</a></footer></body></html>'
    ),
    "/integritetspolicy": (
        "<html><head><title>Integritetspolicy | Nybolaget AB</title></head><body><main>"
        "<h1>Integritetspolicy</h1><p>Så behandlar vi uppgifter.</p></main></body></html>"
    ),
}


def _utkast_hos(storage: MemoryStorage, tenant_id: str, *, mottagare: str) -> str:
    """Ett utkast i granskningskön hos kunden, utan fot: den läggs på vid godkännandet."""
    trad, meddelande, post = (str(uuid.uuid4()) for _ in range(3))
    storage.agent_settings[(tenant_id, "leads")] = {"autonomy": "draft"}
    storage.outreach_threads.setdefault(tenant_id, {})[trad] = {
        "id": trad, "language_state": "sv", "last_inbound_at": None, "prospect_email": mottagare,
    }
    storage.outreach_messages.setdefault(tenant_id, []).append({
        "id": meddelande, "thread_id": trad, "direction": "outbound", "sent_at": None,
        "body": "Hej Anna, jag såg en signal.\n", "subject": "En idé till er",
        "humanizer_variant": "snajp:humanizer-svenska",
    })
    storage.send_queue.setdefault(tenant_id, []).append({
        "id": post, "thread_id": trad, "scheduled_at": WITHIN_WINDOW_UTC, "status": "awaiting_review", "gate_checks": {},
    })
    return post


async def test_ny_kund_via_nyckeln_far_lanken_hittad_och_skickar(monkeypatch):
    import httpx

    from app.api import keys as keys_api
    from app.config import get_settings
    from app.leads import policylank

    monkeypatch.setattr(get_settings(), "publik_bas_url", "https://snajp.test")
    hamtade: list[str] = []

    def svara(request: httpx.Request) -> httpx.Response:
        hamtade.append(str(request.url))
        html = SIDOR.get(request.url.path) if request.url.host == "bolaget.se" else None
        if html is None:
            return httpx.Response(404, text="")
        return httpx.Response(200, text=html, headers={"content-type": "text/html; charset=utf-8"})

    class Stubbhamtare(policylank.SnabbHamtare):
        def __init__(self, **mer):
            super().__init__(transport=httpx.MockTransport(svara), **mer)

    # Sökningens egen kod körs, mot en påhittad sajt. Namnuppslaget är också en stubb.
    monkeypatch.setattr(policylank, "SnabbHamtare", Stubbhamtare)
    monkeypatch.setattr("app.kb_skanning.ar_publik_vard", lambda url: "bolaget.se" in url)

    storage, provider = MemoryStorage(), _FakeSendProvider()
    riktig = scheduler.skicka_godkant
    monkeypatch.setattr(scheduler, "skicka_godkant", lambda *a, now, **k: riktig(*a, now=WITHIN_WINDOW_UTC, **k))
    monkeypatch.setattr("app.leads.send_provider.get_send_provider", lambda: provider)

    app = FastAPI()
    for router in (keys_api.router, beredskap_api.router, leads_api.router):
        app.include_router(router)
    app.state.storage = storage
    master = {"X-API-Key": get_settings().snajp_master_api_key}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as k:
        # 1. Kunden skapas som uppstarten gör det: en nyckel för en ny kund.
        ny = await k.post("/api/keys", headers=master, json={"tenant_name": "Nybolaget AB", "slug": "kund-ab12cd34", "kraver_avtal": False})
        assert ny.status_code == 201, ny.text
        tid, nyckel = ny.json()["tenant_id"], {"X-API-Key": ny.json()["api_key"]}
        item_id = _utkast_hos(storage, tid, mottagare="anna.svensson@exempel.test")

        # 2. Utan länken stoppas mejlet till en namngiven person, med kravet policylank.
        fore = (await k.get("/api/leads/beredskap", headers=nyckel, params={"ko": item_id})).json()
        assert next(x for x in fore["krav"] if x["nyckel"] == "policylank")["galler"] is True
        stopp = (await k.post(f"/api/leads/queue/{item_id}/approve", headers=nyckel)).json()
        assert stopp["utfall"] == "blocked" and stopp["krav"]["nyckel"] == "policylank", stopp
        assert provider.sent == []

        # 3. Uppstartens sökning hittar länken på kundens webbplats och fyller det tomma fältet.
        sokt = await k.post("/api/kunduppgifter/policylank", headers=nyckel, json={"webbplats": "bolaget.se"})
        assert sokt.status_code == 200 and sokt.json() == {"policy_url": HITTAD, "hittad": True, "redan": False}, sokt.text
        assert hamtade and all(u.startswith(SAJT) for u in hamtade)
        uppgifter = (await k.get("/api/kunduppgifter", headers=nyckel)).json()
        assert uppgifter["policy_url"] == HITTAD and uppgifter["policy_url_kalla"] == "webbplats"

        # 4. Beredskapen är redo för utkastet, och samma utkast går ut med fot och policyrad.
        efter = (await k.get("/api/leads/beredskap", headers=nyckel, params={"ko": item_id})).json()
        assert efter["redo"] is True
        assert next(x for x in efter["krav"] if x["nyckel"] == "policylank")["galler"] is False
        skickat = (await k.post(f"/api/leads/queue/{item_id}/approve", headers=nyckel)).json()
    assert skickat["utfall"] == "sent" and skickat["krav"] is None, skickat
    assert len(provider.sent) == 1 and provider.sent[0]["to"] == "anna.svensson@exempel.test"
    brev = provider.sent[0]["body"]
    assert brev.startswith("Hej Anna, jag såg en signal.")
    assert "Nybolaget AB" in brev and "https://snajp.test/" in brev and "klicka här: https://snajp.test/a/" in brev.lower()
    # Fotens policyrad, som regel 2 läser den (utskicksfot.policyrad).
    from app.leads.utskicksfot import policyrad

    assert policyrad("Nybolaget AB", HITTAD) in brev
