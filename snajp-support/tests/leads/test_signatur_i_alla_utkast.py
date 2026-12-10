"""En ändrad signatur byts i alla osända utkast, granskade och köade (Anton 2026-12-10).

"Om Henrik uppdaterar signaturen innan utkasten gått iväg, även om de är
schemalagda, måste den bytas ut i alla. Det gäller alla kunder, även oss."
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from app.config import SNAJP_TENANT_ID, get_settings
from app.leads import signatur
from app.storage.memory import MemoryStorage
from tests.leads import test_scheduler as ts

GAMMAL = {"namn": "Kim Exempel", "titel": "VD", "telefon": "070-111 11 11", "aktiv": True}
NY = {"namn": "Kim Exempel", "titel": "VD", "telefon": "070-222 22 22", "aktiv": True}
FOT = "--\nTestbolaget AB, org.nr 556000-0000\nVill du inte få fler mejl från oss? Klicka här: https://snajp.se/a/abcdefghijklmnop"


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _brev(sig: dict) -> str:
    text = signatur.med_signatur("Hej,\n\nEtt kort och relevant erbjudande.", signatur.normalisera(sig), halsning="Vänliga hälsningar,")
    return f"{text}\n\n{FOT}"


def _utkast(storage: MemoryStorage, monkeypatch, tenant: str, *, status: str, sig: dict) -> str:
    monkeypatch.setattr(ts, "TENANT", tenant)
    item_id, _, message_id = ts._seed(storage, scheduled_at=ts.WITHIN_WINDOW_UTC, body=_brev(sig))
    next(i for i in storage.send_queue[tenant] if i["id"] == item_id)["status"] = status
    return message_id


def _text(storage: MemoryStorage, tenant: str, message_id: str) -> str:
    return next(m for m in storage.outreach_messages[tenant] if m["id"] == message_id)["body"]


@pytest.mark.anyio
async def test_granskade_och_koade_utkast_far_den_nya_signaturen(monkeypatch):
    storage = MemoryStorage()
    granskas = _utkast(storage, monkeypatch, "tenant-a", status="awaiting_review", sig=GAMMAL)
    koad = _utkast(storage, monkeypatch, "tenant-a", status="queued", sig=GAMMAL)
    storage.agent_settings[("tenant-a", "leads")]["signatur"] = NY

    assert await signatur.byt_i_utkast(storage, "tenant-a") == 2
    for mid in (granskas, koad):
        text = _text(storage, "tenant-a", mid)
        assert "070-222 22 22" in text and "070-111 11 11" not in text
        assert text.count("Kim Exempel") == 1
        # Foten står kvar sist, orörd.
        assert text.endswith(FOT)
    # Idempotent: ett andra svep ändrar ingenting.
    assert await signatur.byt_i_utkast(storage, "tenant-a") == 0


@pytest.mark.anyio
async def test_skickade_och_kasserade_rors_inte(monkeypatch):
    storage = MemoryStorage()
    mid = _utkast(storage, monkeypatch, "tenant-a", status="sent", sig=GAMMAL)
    storage.agent_settings[("tenant-a", "leads")]["signatur"] = NY
    assert await signatur.byt_i_utkast(storage, "tenant-a") == 0
    assert "070-111 11 11" in _text(storage, "tenant-a", mid)


@pytest.mark.anyio
async def test_snajps_utkast_far_foretagets_signatur_aven_med_egen(monkeypatch):
    """Snajps konto bär alltid företagets signatur (avsandare.plattformens_egen)."""
    monkeypatch.setenv("SNAJP_EGEN_AVSANDARE", "Sebastian Bergman <sebastian@plattform.test>")
    get_settings.cache_clear()
    try:
        storage = MemoryStorage()
        mid = _utkast(storage, monkeypatch, SNAJP_TENANT_ID, status="awaiting_review", sig=GAMMAL)
        storage.agent_settings[(SNAJP_TENANT_ID, "leads")].update(
            {"signatur": NY, "signaturer": {"u1": {"namn": "Anton Lundin", "titel": "Medgrundare", "aktiv": True}}}
        )
        assert await signatur.byt_i_utkast(storage, SNAJP_TENANT_ID) == 1
        text = _text(storage, SNAJP_TENANT_ID, mid)
        assert "070-222 22 22" in text and "Anton Lundin" not in text
    finally:
        get_settings.cache_clear()


@pytest.mark.anyio
async def test_sparad_signatur_byts_i_ett_schemalagt_utkast_via_api(monkeypatch):
    """PUT /api/leads/signaturer/standard byter signaturen i ett köat utkast
    schemalagt dagar fram, och svaret säger hur många som byttes."""
    import uuid

    from httpx import ASGITransport, AsyncClient

    from app.main import app
    from tests.leads.test_signatur_flik import ADMIN, MASTER

    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            svar = await client.post("/api/keys", headers=MASTER, json={"tenant_name": f"Utkast {uuid.uuid4().hex[:6]}"})
            assert svar.status_code == 201, svar.text
            tenant_id = svar.json()["tenant_id"]
            storage = app.state.storage
            storage.medlemmar[tenant_id] = {ADMIN}
            monkeypatch.setattr(ts, "TENANT", tenant_id)
            kunden = dict(storage.tenants[tenant_id])
            _, _, mid = ts._seed(storage, scheduled_at=ts.WITHIN_WINDOW_UTC + timedelta(days=3), body=_brev(GAMMAL))
            # _seed skriver en egen tenantrad; nyckelns rad (active m.m.) behålls.
            storage.tenants[tenant_id] = {**storage.tenants[tenant_id], **kunden}
            storage.agent_settings[(tenant_id, "leads")]["signatur"] = GAMMAL
            huvud = {"X-API-Key": svar.json()["api_key"], "X-Snajp-User": ADMIN, "X-Snajp-Roll": "admin"}
            sparat = await client.put(
                "/api/leads/signaturer/standard", headers=huvud,
                json={"aktiv": True, "html": "<div><b>Kim Exempel</b></div><div>VD</div><div>070-222 22 22</div>"},
            )
            assert sparat.status_code == 200, sparat.text
            assert sparat.json()["utkast_uppdaterade"] == 1
            text = _text(storage, tenant_id, mid)
            assert "070-222 22 22" in text and "070-111 11 11" not in text and text.endswith(FOT)
