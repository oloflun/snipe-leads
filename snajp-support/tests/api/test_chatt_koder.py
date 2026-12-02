"""Varje besked som kan nå en besökare i chatten bär en kod (2026-12-01).

Chatten översätter koden till sin egen text på svenska och engelska
(lib/snajp/chattbesked.ts) och visar aldrig serverns text. Den svenska texten
skickas med bredvid koden, för en äldre klient som fortfarande läser den
(docs/PLAN-CHATT-STABILITET-2026-12-01.md, avsnitt 5.4).
"""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from app.api import chat as chat_api
from app.api import rate_limit_db
from app.budget import SupportBudgetExceededError
from app.config import get_settings
from app.jobs.store import TIDSGRANS_FEL
from app.main import app

pytestmark = pytest.mark.anyio

DEMO_KEY = get_settings().snajp_demo_api_key
HUVUD = {"X-API-Key": DEMO_KEY}


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _session(n: int) -> str:
    return f"{n:08d}-5555-4555-8555-555555555555@session.snajp.se"


def _fraga(n: int = 1) -> dict:
    return {"message": "Vad ingår i en Säkerhetsdag?", "customer_email": _session(n)}


async def _klient():
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def _ar_svensk_mening(detalj: dict) -> bool:
    text = detalj.get("message")
    return isinstance(text, str) and len(text.split()) >= 4 and text.strip().endswith(".")


@pytest.mark.parametrize(
    ("konstant", "andra_session", "kod"),
    [
        ("CHATT_SESSION_TIMME", 1, "tak_timme"),
        ("CHATT_SESSION_DYGN", 1, "tak_dygn"),
        ("CHATT_KUND_TIMME", 2, "tak_kund"),
    ],
)
async def test_varje_tak_bar_sin_kod_och_en_svensk_text(monkeypatch, konstant, andra_session, kod):
    monkeypatch.setattr(rate_limit_db, konstant, 1)
    async with app.router.lifespan_context(app):
        async with await _klient() as client:
            assert (await client.post("/api/chat", headers=HUVUD, json=_fraga(1))).status_code == 202
            nekad = await client.post("/api/chat", headers=HUVUD, json=_fraga(andra_session))
            assert nekad.status_code == 429
            assert nekad.json()["detail"]["kod"] == kod
            assert _ar_svensk_mening(nekad.json()["detail"])


async def test_slut_budget_bar_koden_budget(monkeypatch):
    async def slut(*_a, **_kw):
        raise SupportBudgetExceededError("Chatten har nått sitt kapacitetstak för dygnet.")

    monkeypatch.setattr(chat_api, "kontrollera_support_budget", slut)
    async with app.router.lifespan_context(app):
        async with await _klient() as client:
            nekad = await client.post("/api/chat", headers=HUVUD, json=_fraga())
            assert nekad.status_code == 429
            assert nekad.json()["detail"]["kod"] == "budget"
            assert _ar_svensk_mening(nekad.json()["detail"])


async def test_stangd_avtalsgrind_bar_koden_avtal(monkeypatch):
    async def saknas(*_a, **_kw):
        return True

    monkeypatch.setattr(chat_api, "avtal_saknas", saknas)
    async with app.router.lifespan_context(app):
        async with await _klient() as client:
            nekad = await client.post("/api/chat", headers=HUVUD, json=_fraga())
            assert nekad.status_code == 403
            assert nekad.json()["detail"]["kod"] == "avtal"
            assert _ar_svensk_mening(nekad.json()["detail"])


@pytest.mark.parametrize(
    ("feltext", "kod"),
    [(TIDSGRANS_FEL, "tidsgrans"), (chat_api.ALLMANT_FEL, "allmant")],
)
async def test_ett_fallet_jobb_bar_en_kod(feltext, kod):
    async with app.router.lifespan_context(app):
        job_id = await app.state.jobs.create(tenant_id=None, status="queued")
        async with await _klient() as client:
            # Jobbet tillhör demokunden: läs dess id ur ett riktigt jobb.
            riktigt = (await client.post("/api/chat", headers=HUVUD, json=_fraga())).json()["job_id"]
            app.state.jobs.jobs[job_id]["tenant_id"] = app.state.jobs.jobs[riktigt]["tenant_id"]
            await app.state.jobs.fail(job_id, feltext)
            svar = (await client.get(f"/api/jobs/{job_id}", headers=HUVUD)).json()
            assert svar["status"] == "failed"
            assert svar["error_kod"] == kod
