"""Dubbelsändningsskyddet får inte låsa en fråga (2026-12-01).

Skyddet ger ett omskickat meddelande samma jobb tillbaka. Det gjorde det också
när jobbet var dött: föll köläggningen efter reservationen, eller tog ingen
arbetare jobbet, svarade samma frågetext med det döda jobbet i upp till en
timme (nyckelns livslängd). Sebbes krav 2026-12-01: "säkerställ att den inte
låser sig" (docs/PLAN-CHATT-STABILITET-2026-12-01.md, avsnitt 5.3).
"""

from __future__ import annotations

import time

import fakeredis.aioredis as fakeredis_aio
import pytest
from httpx import ASGITransport, AsyncClient

from app.api import chat as chat_api
from app.config import get_settings
from app.jobs.store import MemoryJobStore, RedisJobStore
from app.main import app

pytestmark = pytest.mark.anyio

DEMO_KEY = get_settings().snajp_demo_api_key
HUVUD = {"X-API-Key": DEMO_KEY}
SESSION = "44444444-4444-4444-8444-444444444444@session.snajp.se"
KLIENT_ID = "ffffffff-ffff-4fff-8fff-ffffffffffff"


@pytest.fixture
def anyio_backend():
    return "asyncio"


class FalskStrom:
    """Strömmen utan arbetare. `trasig` får köläggningen att falla."""

    def __init__(self) -> None:
        self.trasig = False
        self.poster: list[dict] = []

    async def kolangd(self):
        return 0

    async def enqueue(self, payload: dict) -> str:
        if self.trasig:
            raise ConnectionError("redis svarar inte")
        self.poster.append(payload)
        return "1-0"


def _fraga(klient_id: str | None = KLIENT_ID) -> dict:
    kropp = {"message": "Vad ingår i en Säkerhetsdag?", "customer_email": SESSION}
    if klient_id:
        kropp["klient_id"] = klient_id
    return kropp


async def _klient():
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def _lager(namn: str):
    return MemoryJobStore() if namn == "minne" else RedisJobStore(fakeredis_aio.FakeRedis(decode_responses=True))


# -- Jobblagret --------------------------------------------------------------


@pytest.mark.parametrize("namn", ["minne", "redis"])
async def test_ett_misslyckat_jobb_slapper_sin_nyckel(namn):
    jobs = _lager(namn)
    forsta, _ = await jobs.reservera("nyckel-1", tenant_id="t", status="queued")
    assert await jobs.hitta_reserverat("nyckel-1") == forsta

    await jobs.fail(forsta, "Svaret gick inte att ta fram.")
    assert await jobs.hitta_reserverat("nyckel-1") is None
    andra, nytt = await jobs.reservera("nyckel-1", tenant_id="t", status="queued")
    assert nytt is True and andra != forsta
    assert await jobs.hitta_reserverat("nyckel-1") == andra


@pytest.mark.parametrize("namn", ["minne", "redis"])
async def test_ett_pagaende_eller_klart_jobb_behaller_sin_nyckel(namn):
    jobs = _lager(namn)
    job_id, _ = await jobs.reservera("nyckel-1", tenant_id="t", status="queued")
    assert await jobs.hitta_reserverat("nyckel-1") == job_id
    await jobs.start(job_id)
    assert await jobs.hitta_reserverat("nyckel-1") == job_id
    await jobs.complete(job_id, {"reply": "Hej"})
    assert await jobs.hitta_reserverat("nyckel-1") == job_id
    assert await jobs.reservera("nyckel-1", tenant_id="t") == (job_id, False)


@pytest.mark.parametrize("namn", ["minne", "redis"])
async def test_en_slappt_reservation_ger_ett_nytt_jobb(namn):
    jobs = _lager(namn)
    forsta, _ = await jobs.reservera("nyckel-1", tenant_id="t")
    await jobs.slapp_reservation("nyckel-1")
    assert await jobs.hitta_reserverat("nyckel-1") is None
    andra, nytt = await jobs.reservera("nyckel-1", tenant_id="t")
    assert nytt is True and andra != forsta
    await jobs.slapp_reservation("finns-inte")  # ska inte kasta


async def test_en_nyckel_vars_jobb_stadats_bort_ger_ett_nytt_jobb_i_redis():
    klient = fakeredis_aio.FakeRedis(decode_responses=True)
    jobs = RedisJobStore(klient)
    forsta, _ = await jobs.reservera("nyckel-1", tenant_id="t")
    await klient.delete(jobs._key(forsta))
    assert await jobs.hitta_reserverat("nyckel-1") is None
    andra, nytt = await jobs.reservera("nyckel-1", tenant_id="t")
    assert nytt is True and andra != forsta


# -- Hela vägen genom API:et -------------------------------------------------


async def test_fallen_kolaggning_slapper_fragan():
    async with app.router.lifespan_context(app):
        strom = FalskStrom()
        strom.trasig = True
        app.state.chattstrom = strom
        async with await _klient() as client:
            fallet = await client.post("/api/chat", headers=HUVUD, json=_fraga())
            assert fallet.status_code == 503
            assert fallet.json()["detail"] == {"message": chat_api.ALLMANT_FEL, "kod": "kunde_inte_ta_emot"}
            # Jobbet som hann skapas står inte kvar som väntande.
            assert [j["status"] for j in app.state.jobs.jobs.values()] == ["failed"]

            strom.trasig = False
            igen = await client.post("/api/chat", headers=HUVUD, json=_fraga())
            assert igen.status_code == 202
            assert "dubblett" not in igen.json()
            assert len(strom.poster) == 1
            assert (await app.state.jobs.get(igen.json()["job_id"]))["status"] == "queued"


async def test_misslyckat_jobb_ger_nytt_forsok_for_samma_fraga():
    async with app.router.lifespan_context(app):
        strom = FalskStrom()
        app.state.chattstrom = strom
        async with await _klient() as client:
            forsta = (await client.post("/api/chat", headers=HUVUD, json=_fraga())).json()
            await app.state.jobs.fail(forsta["job_id"], chat_api.ALLMANT_FEL)

            igen = await client.post("/api/chat", headers=HUVUD, json=_fraga())
            assert igen.status_code == 202
            assert igen.json()["job_id"] != forsta["job_id"]
            assert "dubblett" not in igen.json()
            assert len(strom.poster) == 2


async def test_pagaende_jobb_ges_fortfarande_tillbaka():
    async with app.router.lifespan_context(app):
        strom = FalskStrom()
        app.state.chattstrom = strom
        async with await _klient() as client:
            forsta = (await client.post("/api/chat", headers=HUVUD, json=_fraga())).json()
            jobs = app.state.jobs

            jobs.jobs[forsta["job_id"]]["created"] = time.time() - 10
            koat = (await client.post("/api/chat", headers=HUVUD, json=_fraga())).json()
            assert koat == {"job_id": forsta["job_id"], "status": "processing", "dubblett": True}

            await jobs.start(forsta["job_id"])
            jobs.jobs[forsta["job_id"]]["created"] = time.time() - 400
            pagar = (await client.post("/api/chat", headers=HUVUD, json=_fraga())).json()
            assert pagar == {"job_id": forsta["job_id"], "status": "processing", "dubblett": True}
            assert len(strom.poster) == 1


async def test_koat_jobb_som_ingen_tar_slapps_efter_300_sekunder():
    """Arbetarna är döda: jobbet står köat och ingen tar det. Samma fråga ska
    då få ett nytt försök, inte vara låst tills nyckeln löper ut efter en timme."""
    async with app.router.lifespan_context(app):
        strom = FalskStrom()
        app.state.chattstrom = strom
        async with await _klient() as client:
            forsta = (await client.post("/api/chat", headers=HUVUD, json=_fraga())).json()
            jobs = app.state.jobs

            jobs.jobs[forsta["job_id"]]["created"] = time.time() - (chat_api.KOTID_GRANS_S - 1)
            an = (await client.post("/api/chat", headers=HUVUD, json=_fraga())).json()
            assert an.get("dubblett") is True and an["job_id"] == forsta["job_id"]

            jobs.jobs[forsta["job_id"]]["created"] = time.time() - (chat_api.KOTID_GRANS_S + 1)
            igen = await client.post("/api/chat", headers=HUVUD, json=_fraga())
            assert igen.status_code == 202
            assert igen.json()["job_id"] != forsta["job_id"]
            assert "dubblett" not in igen.json()
            gammalt = await jobs.get(forsta["job_id"])
            assert gammalt["status"] == "failed" and gammalt["error"] == chat_api.ALLMANT_FEL


def test_ett_koat_jobb_slapps_efter_fem_minuter():
    assert chat_api.KOTID_GRANS_S == 300


async def test_uppgivet_jobb_marks_misslyckat_direkt():
    async with app.router.lifespan_context(app):
        jobs = app.state.jobs
        uppgivet = await jobs.create(tenant_id="t", status="queued")
        await chat_api.uppgivet_strom_jobb(app.state, {"job_id": uppgivet, "tenant_id": "t"})
        efter = await jobs.get(uppgivet)
        assert efter["status"] == "failed" and efter["error"] == chat_api.ALLMANT_FEL

        klart = await jobs.create(tenant_id="t", status="queued")
        await jobs.complete(klart, {"reply": "Hej"})
        await chat_api.uppgivet_strom_jobb(app.state, {"job_id": klart, "tenant_id": "t"})
        assert (await jobs.get(klart))["status"] == "completed"

        # En post utan jobb, eller med ett jobb som städats bort, får inte kasta.
        await chat_api.uppgivet_strom_jobb(app.state, {"job_id": "finns-inte", "tenant_id": "t"})
        await chat_api.uppgivet_strom_jobb(app.state, {})


async def test_chattstrommen_byggs_med_kroken_for_uppgivna_jobb(monkeypatch):
    """Utan kroken stod ett jobb som strömmen gett upp om som pågående i tio minuter."""
    import redis.asyncio as redis_asyncio

    fake_client = fakeredis_aio.FakeRedis(decode_responses=True)
    monkeypatch.setenv("REDIS_URL", "redis://fakeredis-test/0")
    monkeypatch.setattr(redis_asyncio, "from_url", lambda *a, **kw: fake_client)
    get_settings.cache_clear()
    try:
        async with app.router.lifespan_context(app):
            strom = app.state.chattstrom
            assert strom is not None and strom.vid_uppgivet is not None
            job_id = await app.state.jobs.create(tenant_id="t", status="queued")
            await strom.vid_uppgivet({"job_id": job_id, "tenant_id": "t"})
            assert (await app.state.jobs.get(job_id))["status"] == "failed"
    finally:
        get_settings.cache_clear()
        await fake_client.aclose()


# -- Övergivna jobb (slutgranskningen 2026-12-02) -----------------------------
#
# Ett jobb som chatten gett upp om har kvar sin post i strömmen. Kommer
# arbetarna tillbaka levereras posten, och jobbet kördes då ändå: ett
# chattmeddelande gav två ärenden, två svar och dubbel modellkostnad.


async def test_ett_overgivet_jobb_kors_inte_nar_dess_post_levereras():
    async with app.router.lifespan_context(app):
        strom = FalskStrom()
        app.state.chattstrom = strom
        async with await _klient() as client:
            forsta = (await client.post("/api/chat", headers=HUVUD, json=_fraga())).json()["job_id"]
            jobs, storage = app.state.jobs, app.state.storage
            jobs.jobs[forsta]["created"] = time.time() - (chat_api.KOTID_GRANS_S + 1)
            nytt = (await client.post("/api/chat", headers=HUVUD, json=_fraga())).json()["job_id"]
            assert nytt != forsta and len(strom.poster) == 2
            arenden_fore = len(storage.tickets)

            # Arbetarna är tillbaka: den gamla posten levereras först.
            await chat_api.hantera_strom_jobb(app.state, strom.poster[0])
            assert (await jobs.get(forsta))["status"] == "failed"
            assert len(storage.tickets) == arenden_fore, "det övergivna jobbet kördes ändå"

            await chat_api.hantera_strom_jobb(app.state, strom.poster[1])
            assert (await jobs.get(nytt))["status"] == "completed"
            assert len(storage.tickets) == arenden_fore + 1


async def test_ett_jobb_vars_kolaggning_foll_kors_inte_om_posten_anda_kom_in():
    """Redis kan ha tagit emot posten fast klienten såg ett fel (tidsgräns på
    svaret). Besökaren har redan fått "försök igen", så posten får inte köras."""

    class HalvStrom(FalskStrom):
        async def enqueue(self, payload: dict) -> str:
            self.poster.append(payload)
            raise TimeoutError("svaret från redis kom aldrig")

    async with app.router.lifespan_context(app):
        strom = HalvStrom()
        app.state.chattstrom = strom
        async with await _klient() as client:
            fallet = await client.post("/api/chat", headers=HUVUD, json=_fraga())
            assert fallet.status_code == 503
            arenden_fore = len(app.state.storage.tickets)
            await chat_api.hantera_strom_jobb(app.state, strom.poster[0])
            assert len(app.state.storage.tickets) == arenden_fore
            assert [j["status"] for j in app.state.jobs.jobs.values()] == ["failed"]


async def test_ett_jobb_som_misslyckats_av_sig_sjalvt_far_fortfarande_en_andra_chans():
    """Bara ett ÖVERGIVET jobb hoppas över. Ett jobb som märktes misslyckat av
    ett hanterat fel och sedan kraschade tas om med flit (INV-JOB-001)."""
    async with app.router.lifespan_context(app):
        strom = FalskStrom()
        app.state.chattstrom = strom
        async with await _klient() as client:
            job_id = (await client.post("/api/chat", headers=HUVUD, json=_fraga())).json()["job_id"]
            await app.state.jobs.fail(job_id, chat_api.ALLMANT_FEL)
            await chat_api.hantera_strom_jobb(app.state, strom.poster[0])
            assert (await app.state.jobs.get(job_id))["status"] == "completed"


async def test_ett_jobb_som_ingen_arbetare_tog_syns_i_felprocentlarmet():
    """En kö som ingen läser gav inget larm alls: kötiden bokfördes bara när en
    arbetare till slut tog jobbet. Nu bokförs den också när chatten ger upp."""
    import time as _time

    from app import chattlarm

    chattlarm.nollstall()
    async with app.router.lifespan_context(app):
        app.state.chattstrom = FalskStrom()
        async with await _klient() as client:
            forsta = (await client.post("/api/chat", headers=HUVUD, json=_fraga())).json()["job_id"]
            app.state.jobs.jobs[forsta]["created"] = time.time() - (chat_api.KOTID_GRANS_S + 1)
            await client.post("/api/chat", headers=HUVUD, json=_fraga())
    lage = chattlarm._fonster.lage(_time.monotonic())
    chattlarm.nollstall()
    assert lage.fel == 1 and lage.klasser == {"kotid": 1}
