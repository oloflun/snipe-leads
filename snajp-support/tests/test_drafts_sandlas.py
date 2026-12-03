"""Supportens Godkänn har ett sändlås (handoffen 2026-12-02, § 4).

`POST /api/drafts/{id}/approve` läste utkastet, skickade och skrev sedan
'approved'. Två samtidiga godkännanden (dubbelklick, två granskare) läste båda
'pending' och skickade båda mejlet. Nu går hela läs-skicka-skriv under samma
sändlås som Iris Godkänn och skicka (leads/scheduler.sandlas), och den som
kommer efter läser om utkastet och får samma 409 som ett senare godkännande.

Testet går mot MemoryStorage. Låset ligger i processen och är oberoende av
lagringen, så samma skydd gäller mot Postgres (en replika, som Iris).
"""

from __future__ import annotations

import asyncio

import pytest
from httpx import ASGITransport, AsyncClient

import app.api.drafts as drafts_modul
from app.config import DEFAULT_TENANT_ID, get_settings
from app.leads import scheduler
from app.main import app

pytestmark = pytest.mark.anyio

DEMO = {"X-API-Key": get_settings().snajp_demo_api_key}


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _pending_draft(client: AsyncClient) -> str:
    seeded = await client.post("/api/inbox/mock", headers=DEMO, json={"count": 3})
    assert seeded.status_code in (200, 201)
    for mejl in (await client.get("/api/inbox", headers=DEMO)).json()["emails"]:
        if (mejl.get("draft") or {}).get("status") == "pending":
            return mejl["draft"]["id"]
    raise AssertionError("Inget pending-utkast bland testmejlen.")


def _rakna_utskick(monkeypatch) -> list[str]:
    """Ersätter sändningen med en långsam som räknar: den släpper kontrollen
    mitt i, så att det andra anropet hinner läsa utkastet om inget lås finns."""
    skickade: list[str] = []

    async def langsam(email, *, content, tenant_id=None, storage=None):
        await asyncio.sleep(0.05)
        skickade.append(content)
        return "Skickat (test)."

    monkeypatch.setattr(drafts_modul, "skicka_supportsvar", langsam)
    return skickade


async def _tva_samtidiga(client: AsyncClient, draft_id: str) -> list:
    return await asyncio.gather(
        client.post(f"/api/drafts/{draft_id}/approve", headers=DEMO, json={}),
        client.post(f"/api/drafts/{draft_id}/approve", headers=DEMO, json={}),
    )


async def test_tva_samtidiga_godkannanden_ger_exakt_ett_utskick(monkeypatch):
    skickade = _rakna_utskick(monkeypatch)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            draft_id = await _pending_draft(client)
            svar = await _tva_samtidiga(client, draft_id)

    assert len(skickade) == 1, f"mejlet gick ut {len(skickade)} gånger"
    koder = sorted(s.status_code for s in svar)
    assert koder == [200, 409], [s.text for s in svar]
    ok = next(s for s in svar if s.status_code == 200)
    andra = next(s for s in svar if s.status_code == 409)
    assert ok.json()["status"] == "sent"
    # Samma tydliga svar som ett senare godkännande av ett redan skickat utkast.
    assert andra.json()["detail"] == "Utkastet är redan godkänt."


async def test_godkann_och_avvisa_samtidigt_ger_ett_utfall(monkeypatch):
    """Avvisa mitt i en sändning skrev 'rejected' på ett mejl som gick ut."""
    skickade = _rakna_utskick(monkeypatch)
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            draft_id = await _pending_draft(client)
            godkann, avvisa = await asyncio.gather(
                client.post(f"/api/drafts/{draft_id}/approve", headers=DEMO, json={}),
                client.post(f"/api/drafts/{draft_id}/reject", headers=DEMO, json={}),
            )
        draft = await storage.get_draft(DEFAULT_TENANT_ID, draft_id)

    assert (godkann.status_code, avvisa.status_code) == (200, 409), (godkann.text, avvisa.text)
    assert len(skickade) == 1
    assert avvisa.json()["detail"] == "Utkastet är redan godkänt."
    assert draft["status"] == "approved"


async def test_utan_laset_skickas_mejlet_tva_ganger(monkeypatch):
    """Falsifiering: med ett lås som inte låser (nytt lås per anrop) går
    mejlet ut två gånger. Det är luckan testet ovan stänger."""
    skickade = _rakna_utskick(monkeypatch)
    monkeypatch.setattr(scheduler, "sandlas", lambda nyckel: asyncio.Lock())
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            draft_id = await _pending_draft(client)
            svar = await _tva_samtidiga(client, draft_id)

    assert len(skickade) == 2
    assert [s.status_code for s in svar] == [200, 200]


def test_iris_och_supporten_delar_samma_las():
    """Samma nyckel ger samma lås, och supportens nycklar krockar inte med
    send_queue-postens id."""
    assert scheduler.sandlas("utkast:abc") is scheduler.sandlas("utkast:abc")
    assert scheduler.sandlas("utkast:abc") is not scheduler.sandlas("abc")
