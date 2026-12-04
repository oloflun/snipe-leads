"""Chattens kö (2026-12-01): läget `queued`, beskedet till den som väntar,
gränsen för kölängden och köns längd i hälsan.

Före det här skapades chattens jobb som `processing` redan när frågan togs
emot. Kötiden räknades då in i jobbets tio minuter, besökaren fick inget veta
om att frågan stod i kö, och en kö som var längre än någon hann vänta tog
ändå emot fler frågor (docs/PLAN-CHATT-STABILITET-2026-12-01.md).
"""

from __future__ import annotations

import time

import fakeredis.aioredis as fakeredis_aio
import pytest
from httpx import ASGITransport, AsyncClient

from app.api import chat as chat_api
from app.config import get_settings
from app.jobs.store import MemoryJobStore, RedisJobStore
from app.jobs.stream import ChattStrom
from app.main import app

pytestmark = pytest.mark.anyio

DEMO_KEY = get_settings().snajp_demo_api_key
HUVUD = {"X-API-Key": DEMO_KEY}
SESSION = "33333333-3333-4333-8333-333333333333@session.snajp.se"


@pytest.fixture
def anyio_backend():
    return "asyncio"


class FalskStrom:
    """Strömmen utan arbetare: tar emot posterna och säger hur lång kön är."""

    def __init__(self, ko=0) -> None:
        self.ko = ko
        self.poster: list[dict] = []

    async def kolangd(self):
        if isinstance(self.ko, Exception):
            raise self.ko
        return self.ko

    async def enqueue(self, payload: dict) -> str:
        self.poster.append(payload)
        return "1-0"


def _fraga(**extra) -> dict:
    return {"message": "Vad ingår i en Säkerhetsdag?", "customer_email": SESSION, **extra}


async def _klient():
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def _bokforda_fragor() -> int:
    return sum(len(v) for (_, sid, _), v in app.state.storage.rate_events.items() if sid.startswith("chatt:"))


# -- Jobblagret --------------------------------------------------------------


@pytest.mark.parametrize("lager", ["minne", "redis"])
async def test_ett_koat_jobb_sager_hur_lange_det_vantat(lager):
    jobs = MemoryJobStore() if lager == "minne" else RedisJobStore(fakeredis_aio.FakeRedis(decode_responses=True))
    job_id, nytt = await jobs.reservera("nyckel-1", tenant_id="t", status="queued")
    assert nytt is True
    koat = await jobs.get(job_id)
    assert koat["status"] == "queued"
    assert 0 <= koat["kotid_s"] < 5
    assert "created" not in koat

    await jobs.start(job_id)
    startat = await jobs.get(job_id)
    assert startat["status"] == "processing"
    assert "kotid_s" not in startat


# -- Strömmens kölängd -------------------------------------------------------


class _Klient:
    def __init__(self, svar) -> None:
        self.svar = svar

    async def xinfo_groups(self, _nyckel):
        if isinstance(self.svar, Exception):
            raise self.svar
        return self.svar


@pytest.mark.parametrize(
    ("svar", "vantat"),
    [
        ([{"name": "agenter", "pending": 4, "lag": 7}], 7),
        ([{"name": "annan", "lag": 99}, {"name": "agenter", "lag": 0}], 0),
        # Redis kan inte alltid räkna ut eftersläpningen, och en äldre Redis har inte fältet.
        ([{"name": "agenter", "pending": 4, "lag": None}], None),
        ([{"name": "agenter", "pending": 4}], None),
        ([], None),
        (RuntimeError("redis svarar inte"), None),
    ],
)
async def test_kolangden_ar_det_gruppen_inte_fatt_an(svar, vantat):
    strom = ChattStrom(_Klient(svar))
    assert await strom.kolangd() == vantat


# -- Hela vägen genom API:et -------------------------------------------------


async def test_chattens_jobb_ar_koat_tills_arbetet_borjar():
    async with app.router.lifespan_context(app):
        strom = FalskStrom()
        app.state.chattstrom = strom
        async with await _klient() as client:
            svar = await client.post("/api/chat", headers=HUVUD, json=_fraga())
            assert svar.status_code == 202
            job_id = svar.json()["job_id"]
            jobs = app.state.jobs
            assert (await jobs.get(job_id))["status"] == "queued"

            # Jobbet har väntat länge i kön. Tio minuter räknas från att arbetet
            # börjar, så det ska gå att köra, inte falla på tidsgränsen.
            jobs.jobs[job_id]["created"] = time.time() - 700
            assert (await jobs.get(job_id))["status"] == "queued"
            await chat_api.hantera_strom_jobb(app.state, strom.poster[0])
            klart = await jobs.get(job_id)
            assert klart["status"] == "completed"
            assert "started" in jobs.jobs[job_id]


async def test_den_som_vantat_i_ko_far_fasen_ko():
    async with app.router.lifespan_context(app):
        app.state.chattstrom = FalskStrom()
        async with await _klient() as client:
            job_id = (await client.post("/api/chat", headers=HUVUD, json=_fraga())).json()["job_id"]

            app.state.jobs.jobs[job_id]["created"] = time.time() - 2
            nyss = (await client.get(f"/api/jobs/{job_id}", headers=HUVUD)).json()
            assert nyss["status"] == "queued"
            assert "fas" not in nyss

            app.state.jobs.jobs[job_id]["created"] = time.time() - 6
            vantat = (await client.get(f"/api/jobs/{job_id}", headers=HUVUD)).json()
            assert vantat["status"] == "queued"
            assert vantat["fas"] == "ko"
            assert "kotid_s" not in vantat


async def test_full_ko_tar_inte_emot_fragan():
    async with app.router.lifespan_context(app):
        strom = FalskStrom(ko=chat_api.MAX_VANTANDE + 1)
        app.state.chattstrom = strom
        async with await _klient() as client:
            jobb_fore, fragor_fore = len(app.state.jobs.jobs), _bokforda_fragor()
            svar = await client.post("/api/chat", headers=HUVUD, json=_fraga())
            assert svar.status_code == 429
            assert svar.json()["detail"]["kod"] == "ko_full"
            assert "många" in svar.json()["detail"]["message"]
            assert svar.headers["retry-after"] == "30"
            assert strom.poster == []
            assert len(app.state.jobs.jobs) == jobb_fore
            assert _bokforda_fragor() == fragor_fore

            # Precis vid gränsen tas frågan emot.
            strom.ko = chat_api.MAX_VANTANDE
            assert (await client.post("/api/chat", headers=HUVUD, json=_fraga())).status_code == 202


@pytest.mark.parametrize("ko", [None, RuntimeError("redis svarar inte")])
async def test_okand_kolangd_tar_emot_fragan(ko):
    """Går köns längd inte att läsa ska chatten svara, inte stänga."""
    async with app.router.lifespan_context(app):
        strom = FalskStrom(ko=ko)
        app.state.chattstrom = strom
        async with await _klient() as client:
            svar = await client.post("/api/chat", headers=HUVUD, json=_fraga())
            assert svar.status_code == 202
            assert len(strom.poster) == 1


async def test_halsan_visar_kons_langd():
    async with app.router.lifespan_context(app):
        async with await _klient() as client:
            utan = (await client.get("/health/ready")).json()
            assert "chattko" not in utan

            app.state.chattstrom = FalskStrom(ko=3)
            assert (await client.get("/health/ready")).json()["chattko"] == {"vantande": 3}

            app.state.chattstrom = FalskStrom(ko=RuntimeError("redis svarar inte"))
            assert (await client.get("/health/ready")).json()["chattko"] == {"vantande": None}


def test_tolv_svar_tas_fram_at_gangen():
    """Fyra räckte inte: åtta samtidiga frågor kom i två omgångar (2026-11-10)."""
    from app.config import Settings

    assert Settings.model_fields["chat_workers"].default == 12
