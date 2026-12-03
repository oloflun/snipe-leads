"""Chattens utfallslogg och felprocentlarm (app/chattlarm.py, 2026-12-01).

Larmet finns för felet som hälsokontrollen inte ser: tjänsten svarar, men
varje chattsvar misslyckas. Testerna låser att det löser ut vid liten trafik,
inte löser ut av ett enstaka fel, inte blir en flod, och aldrig fäller ett svar.
"""

from __future__ import annotations

import json
import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from app import chattlarm
from app.api.chat import _process
from app.api.schemas import ChatRequest
from app.jobs.store import MemoryJobStore
from app.sparning import _JsonFormat
from app.storage.memory import MemoryStorage

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def _rent_fonster():
    chattlarm.nollstall()
    yield
    chattlarm.nollstall()


@pytest.fixture
def mejl(monkeypatch):
    """Fångar larmmejlen i stället för att skicka dem."""
    skickade: list[dict] = []

    async def fejk(rubrik, **kw):
        skickade.append({"rubrik": rubrik, **kw})
        return True

    monkeypatch.setattr("app.notifications.prioriterat_mejl.skicka_prioriterat", fejk)
    return skickade


async def _bokfor(storage, lyckades: bool, **kw):
    await chattlarm.bokfor(
        storage, tenant_id=kw.pop("tenant_id", "t-1"), job_id="jobb", lyckades=lyckades, ms=kw.pop("ms", 1200), **kw
    )


# -- Fönstret ----------------------------------------------------------------


def test_fonstret_glomer_det_som_ar_aldre_an_en_halvtimme():
    fonster = chattlarm.Felfonster()
    for n in range(3):
        fonster.registrera(chattlarm.Utfall(tid=float(n), lyckades=False, ms=1))
    assert fonster.lage(10.0).larma is True
    efter = fonster.lage(chattlarm.FONSTER_SEKUNDER + 100.0)
    assert (efter.antal, efter.fel, efter.larma) == (0, 0, False)


def test_tre_fel_bland_manga_lyckade_svar_ar_inget_larm():
    """Andelen ska med: tre fel av femtio svar är en vanlig halvtimme."""
    fonster = chattlarm.Felfonster()
    for n in range(47):
        fonster.registrera(chattlarm.Utfall(tid=float(n), lyckades=True, ms=1))
    for n in range(3):
        lage = fonster.registrera(chattlarm.Utfall(tid=50.0 + n, lyckades=False, ms=1))
    assert lage.fel == 3 and lage.larma is False


# -- Larmet ------------------------------------------------------------------


async def test_ett_enstaka_fel_larmar_inte(mejl):
    storage = MemoryStorage()
    await _bokfor(storage, False, klass="TimeoutError")
    await _bokfor(storage, False, klass="TimeoutError")
    assert mejl == []


async def test_tre_fel_i_rad_larmar_ocksa_vid_liten_trafik(mejl):
    """En pilotkund har några samtal i timmen. Larmet måste lösa ut där."""
    storage = MemoryStorage()
    for _ in range(3):
        await _bokfor(storage, False, klass="TimeoutError")

    assert len(mejl) == 1
    larm = mejl[0]
    assert larm["rubrik"] == "Chatten misslyckas ofta"
    assert "3 av 3 svar" in larm["vad"] and "TimeoutError (3)" in larm["vad"]
    assert larm["tenant_id"] == "t-1"
    assert larm["nyckel"].startswith("chattfel:")

    handelser = [h for h in storage.platform_events if h["source"] == "chat"]
    assert len(handelser) == 1
    assert handelser[0]["level"] == "error"
    assert handelser[0]["detail"]["klass"] == "felprocent"
    assert handelser[0]["detail"]["fel"] == 3


async def test_larmet_gar_en_gang_per_timme_inte_en_gang_per_fel(mejl):
    storage = MemoryStorage()
    for _ in range(12):
        await _bokfor(storage, False, klass="TimeoutError")
    assert len(mejl) == 1
    assert len([h for h in storage.platform_events if h["source"] == "chat"]) == 1


async def test_fel_hos_flera_kunder_pekar_inte_ut_en_av_dem(mejl):
    storage = MemoryStorage()
    await _bokfor(storage, False, tenant_id="t-1", klass="TimeoutError")
    await _bokfor(storage, False, tenant_id="t-2", klass="RuntimeError")
    await _bokfor(storage, False, tenant_id="t-2", klass="RuntimeError")
    assert mejl[0]["tenant_id"] == "flera kunder"
    assert "RuntimeError (2)" in mejl[0]["vad"] and "TimeoutError (1)" in mejl[0]["vad"]


async def test_testkorningar_och_kreditslut_raknas_inte(mejl):
    """Testchatten ska inte kunna väcka oss, och kreditslut har eget larm."""
    storage = MemoryStorage()
    for _ in range(5):
        await _bokfor(storage, False, klass="RuntimeError", is_test=True)
        await _bokfor(storage, False, klass="kreditslut", raknas=False)
    assert mejl == []


async def test_lyckade_svar_haller_larmet_borta(mejl):
    storage = MemoryStorage()
    for _ in range(4):
        await _bokfor(storage, True)
    for _ in range(3):
        await _bokfor(storage, False, klass="TimeoutError")
    # 3 av 7 är under hälften.
    assert mejl == []
    await _bokfor(storage, False, klass="TimeoutError")
    # 4 av 8 är hälften.
    assert len(mejl) == 1


async def test_bokforingen_kastar_aldrig(monkeypatch):
    """Ett fel i larmet får inte göra ett lyckat svar till ett misslyckat jobb."""

    async def trasigt(*_, **__):
        raise RuntimeError("mejltjänsten är nere")

    monkeypatch.setattr("app.notifications.prioriterat_mejl.skicka_prioriterat", trasigt)

    class TrasigLagring:
        async def log_platform_event(self, **_):
            raise RuntimeError("databasen svarar inte")

    for _ in range(4):
        await chattlarm.bokfor(TrasigLagring(), tenant_id="t", job_id="j", lyckades=False, ms=1, klass="X")
    await chattlarm.bokfor(None, tenant_id=None, job_id="j", lyckades=True, ms="inte ett tal")  # type: ignore[arg-type]


# -- Loggraden ---------------------------------------------------------------


async def test_loggraden_bar_utfall_tid_och_klass_som_falt(caplog):
    caplog.set_level(logging.INFO, logger="snajp-support.chatt")
    storage = MemoryStorage()
    await chattlarm.bokfor(storage, tenant_id="t-1", job_id="j-1", lyckades=True, ms=1234.6)
    await chattlarm.bokfor(storage, tenant_id="t-1", job_id="j-2", lyckades=False, ms=20000, klass="TimeoutError")
    await chattlarm.bokfor(storage, tenant_id="t-1", job_id="j-3", lyckades=True, ms=chattlarm.LANGSAMT_MS + 1)

    poster = [p for p in caplog.records if p.name == "snajp-support.chatt"]
    assert [p.levelno for p in poster] == [logging.INFO, logging.ERROR, logging.WARNING]

    rad = json.loads(_JsonFormat().format(poster[1]))
    assert rad["handelse"] == "chattsvar"
    assert rad["utfall"] == "fel" and rad["klass"] == "TimeoutError"
    assert rad["ms"] == 20000 and rad["job"] == "j-2" and rad["tenant"] == "t-1"
    # De fasta nycklarna går inte att skriva över med ett fält.
    assert rad["level"] == "error" and rad["message"].startswith("chattsvar utfall=fel")


def test_ett_falt_kan_inte_skriva_over_niva_eller_meddelande():
    post = logging.LogRecord("x", logging.INFO, __file__, 1, "riktigt meddelande", None, None)
    post.falt = {"level": "critical", "message": "förfalskat", "eget": 1, "tomt": None}
    rad = json.loads(_JsonFormat().format(post))
    assert rad["level"] == "info" and rad["message"] == "riktigt meddelande"
    assert rad["eget"] == 1 and "tomt" not in rad


# -- Hela vägen genom chattens körning ---------------------------------------


async def test_ett_kraschat_chattjobb_bokfors_med_felets_slag_inte_dess_text(monkeypatch, caplog, mejl):
    """Undantagets TEXT kan bära kundens ord eller leverantörens svar. Loggens
    fält och larmet ska bara bära dess slag."""
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key-not-a-real-credential-000000")
    from app.config import get_settings

    get_settings.cache_clear()
    caplog.set_level(logging.INFO, logger="snajp-support.chatt")

    storage = MemoryStorage()
    jobs = MemoryJobStore()
    app_state = SimpleNamespace(storage=storage, jobs=jobs)
    hemligt = "kundens personnummer 19121212-1212 stod i felet"
    try:
        with patch(
            "app.agent.support_agent.run_support_agent",
            new=AsyncMock(side_effect=RuntimeError(hemligt)),
        ):
            for _ in range(3):
                job_id = await jobs.create(tenant_id="t-1")
                await _process(app_state, job_id, "t-1", ChatRequest(message="Hej!"), attachments=[])
    finally:
        get_settings.cache_clear()

    poster = [p for p in caplog.records if p.name == "snajp-support.chatt"]
    assert len(poster) == 3
    assert all(p.falt["utfall"] == "fel" and p.falt["klass"] == "RuntimeError" for p in poster)
    assert all(hemligt not in p.getMessage() for p in poster)

    assert len(mejl) == 1
    assert hemligt not in mejl[0]["vad"] and "RuntimeError (3)" in mejl[0]["vad"]


async def test_ett_lyckat_chattjobb_bokfors_som_lyckat(caplog):
    """Simuleringsläget (testsvitens standard) ger ett riktigt svar utan modell."""
    caplog.set_level(logging.INFO, logger="snajp-support.chatt")
    storage = MemoryStorage()
    jobs = MemoryJobStore()
    app_state = SimpleNamespace(storage=storage, jobs=jobs)
    tenant = await storage.create_tenant(slug="testkund", name="Testkund AB", kraver_avtal=False)
    job_id = await jobs.create(tenant_id=tenant["id"])

    await _process(app_state, job_id, tenant["id"], ChatRequest(message="Hur betalar jag?"), attachments=[])

    assert (await jobs.get(job_id))["status"] == "completed"
    poster = [p for p in caplog.records if p.name == "snajp-support.chatt"]
    assert len(poster) == 1 and poster[0].falt["utfall"] == "ok" and poster[0].falt["ms"] >= 0


# -- Stopp: besökare som nekas innan något jobb finns (2026-12-01) ------------
#
# Felprocentlarmet ser bara körningar. En besökare som stoppas av ett tak, en
# slut budget eller en full kö får aldrig ett jobb, och syntes därför ingenstans.
# Sedan chatten slutade visa serverns texter (lib/snajp/chattbesked.ts) är det
# här det enda stället vi ser dem.


async def test_tio_stopp_av_samma_slag_larmar_en_gang(mejl):
    storage = MemoryStorage()
    for _ in range(9):
        await chattlarm.bokfor_stopp(storage, tenant_id="t-1", slag="tak_timme")
    assert mejl == []

    await chattlarm.bokfor_stopp(storage, tenant_id="t-1", slag="tak_timme")
    assert len(mejl) == 1
    larm = mejl[0]
    assert larm["rubrik"] == "Besökare stoppas i chatten"
    assert "10" in larm["vad"] and "tak_timme" in larm["vad"]
    assert larm["tenant_id"] == "t-1"
    assert larm["nyckel"].startswith("chattstopp:t-1:tak_timme:")

    handelser = [h for h in storage.platform_events if h["detail"].get("klass") == "chattstopp"]
    assert len(handelser) == 1
    assert handelser[0]["level"] == "warning"
    assert handelser[0]["detail"]["slag"] == "tak_timme" and handelser[0]["detail"]["antal"] == 10

    # Samma timme: fler stopp ger inget nytt larm.
    for _ in range(15):
        await chattlarm.bokfor_stopp(storage, tenant_id="t-1", slag="tak_timme")
    assert len(mejl) == 1


async def test_stopp_raknas_per_kund_och_slag(mejl):
    storage = MemoryStorage()
    for _ in range(9):
        await chattlarm.bokfor_stopp(storage, tenant_id="t-1", slag="tak_timme")
        await chattlarm.bokfor_stopp(storage, tenant_id="t-1", slag="budget")
        await chattlarm.bokfor_stopp(storage, tenant_id="t-2", slag="tak_timme")
    assert mejl == []

    # Den tionde av ett slag för en kund larmar, och bara den.
    await chattlarm.bokfor_stopp(storage, tenant_id="t-2", slag="tak_timme")
    assert [(m["tenant_id"], m["nyckel"].split(":")[2]) for m in mejl] == [("t-2", "tak_timme")]


async def test_stopp_aldre_an_en_timme_raknas_inte(mejl, monkeypatch):
    storage = MemoryStorage()
    klocka = {"nu": 1000.0}
    monkeypatch.setattr(chattlarm.time, "monotonic", lambda: klocka["nu"])
    for _ in range(9):
        await chattlarm.bokfor_stopp(storage, tenant_id="t-1", slag="ko_full")
    klocka["nu"] += chattlarm.STOPP_FONSTER_SEKUNDER + 1
    await chattlarm.bokfor_stopp(storage, tenant_id="t-1", slag="ko_full")
    assert mejl == []


async def test_stopploggen_bar_slag_och_kund_men_ingen_text(caplog):
    with caplog.at_level(logging.INFO, logger="snajp-support.chatt"):
        await chattlarm.bokfor_stopp(MemoryStorage(), tenant_id="t-1", slag="tak_dygn")
    rader = [r for r in caplog.records if getattr(r, "falt", {}).get("handelse") == "chattstopp"]
    assert len(rader) == 1
    assert rader[0].falt == {"handelse": "chattstopp", "slag": "tak_dygn", "tenant": "t-1"}
    assert rader[0].levelno == logging.WARNING


async def test_stoppbokforingen_kastar_aldrig(mejl):
    class Trasig:
        def __getattr__(self, _namn):
            raise RuntimeError("lagringen svarar inte")

    for _ in range(12):
        await chattlarm.bokfor_stopp(Trasig(), tenant_id="t-1", slag="tak_timme")  # ska inte kasta


async def test_talen_for_stopplarmet():
    assert chattlarm.STOPP_FONSTER_SEKUNDER == 3600
    assert chattlarm.STOPP_MINST == 10
    assert chattlarm.KOTID_LARM_S == 60


# -- Kötid ---------------------------------------------------------------------


@pytest.mark.parametrize(("vantat_s", "fel"), [(61, 1), (59, 0)])
async def test_lang_kotid_raknas_som_fel_i_felprocentlarmet(vantat_s, fel):
    """En fråga som stått i kö i över en minut är ett fel för besökaren, också
    om svaret sedan blir bra. Utan det såg larmet en full kö som en frisk chatt."""
    import time as _time

    from app.api import chat as chat_api

    jobs = MemoryJobStore()
    job_id = await jobs.create(tenant_id="t-1", status="queued")
    jobs.jobs[job_id]["created"] = _time.time() - vantat_s
    app_state = SimpleNamespace(storage=MemoryStorage(), jobs=jobs)

    with patch("app.api.chat._process", new=AsyncMock()):
        await chat_api.hantera_strom_jobb(
            app_state, {"job_id": job_id, "tenant_id": "t-1", "message": "Hej", "customer_email": None}
        )

    lage = chattlarm._fonster.lage(_time.monotonic())
    assert lage.fel == fel
    assert lage.klasser == ({"kotid": 1} if fel else {})


async def test_ett_jobb_som_stod_lange_i_ko_ar_ett_fel_aven_nar_svaret_blir_bra():
    """Varje långsamt jobb bokfördes som ett fel (kötiden) OCH ett lyckat svar.
    Andelen fel kunde då aldrig nå larmets hälft så länge något annat fanns i
    fönstret: femtio långsamma och två snabba gav inget larm
    (slutgranskningen 2026-12-02). Ett jobb är ett utfall."""
    import time as _time

    from httpx import ASGITransport, AsyncClient

    from app.api import chat as chat_api
    from app.config import get_settings
    from app.main import app

    class Strom:
        def __init__(self) -> None:
            self.poster: list[dict] = []

        async def kolangd(self):
            return 0

        async def enqueue(self, payload: dict) -> str:
            self.poster.append(payload)
            return "1-0"

    async with app.router.lifespan_context(app):
        strom = Strom()
        app.state.chattstrom = strom
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            svar = await client.post(
                "/api/chat",
                headers={"X-API-Key": get_settings().snajp_demo_api_key},
                json={"message": "Hej", "customer_email": "66666666-6666-4666-8666-666666666666@session.snajp.se"},
            )
            job_id = svar.json()["job_id"]
        app.state.jobs.jobs[job_id]["created"] = _time.time() - 61
        chattlarm.nollstall()
        await chat_api.hantera_strom_jobb(app.state, strom.poster[0])
        assert (await app.state.jobs.get(job_id))["status"] == "completed"

    lage = chattlarm._fonster.lage(_time.monotonic())
    assert (lage.antal, lage.fel) == (1, 1)
    assert lage.klasser == {"kotid": 1}
