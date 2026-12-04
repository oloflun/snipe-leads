"""Dagstaket för Iris-leads (Antons beslut 2026-11-29, app/leads/dagstak.py).

"Cappa leads för kunder (ej Admin) till 50 per dag." Per kund och svensk
kalenderdag: summan av beställda Iris-leads i körningar som inte är test och
inte misslyckats. En körning som skulle passera taket avvisas med 422
`dagstak_natt` och det som återstår; den sänks aldrig (regel 23).
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from httpx import ASGITransport, AsyncClient

import app.api.leads as leads_api
from app.api import dubbelstart
from app.config import DEFAULT_TENANT_ID, get_settings
from app.jobs.store import MemoryJobStore
from app.leads import autopilot, dagstak
from app.main import app
from app.storage.memory import MemoryStorage

DEMO = {"X-API-Key": get_settings().snajp_demo_api_key}
T = DEFAULT_TENANT_ID

pytestmark = pytest.mark.anyio

#: Tisdag 2026-12-01 09:00 svensk tid (vardag, efter KORTIMME).
TISDAG_09 = datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc)


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _klockan(monkeypatch, nu: datetime) -> None:
    """Liggarens created_at i minnet följer testets klocka."""
    import app.storage.memory as minne

    monkeypatch.setattr(minne, "_now", lambda: nu.isoformat())


def _installning(monkeypatch, *, tak: int = 50, undantag: str = "") -> None:
    monkeypatch.setattr(
        dagstak, "get_settings", lambda: SimpleNamespace(leads_dagstak=tak, leads_dagstak_undantag=undantag)
    )


@pytest.fixture
def startbar(monkeypatch):
    """Starten når köläggningen utan modell, budget eller sökning. Körningen
    körs aldrig: den står kvar i kö, med korning = null."""
    korda: list[dict] = []

    async def _inget(*_a, **_k):
        return None

    async def _run_batch(_state, post):
        korda.append(post)

    monkeypatch.setattr(leads_api, "_require_live_llm", lambda: None)
    monkeypatch.setattr(leads_api, "_kraev_leads_budget", _inget)
    monkeypatch.setattr(leads_api, "_validera_batch_kan_starta", _inget)
    monkeypatch.setattr(leads_api, "_run_batch", _run_batch)
    _installning(monkeypatch)
    dubbelstart.nollstall()
    yield korda
    dubbelstart.nollstall()


def _klient() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _kor(klient: AsyncClient, limit: int, **extra):
    # Utanför dubbelstartens fönster: en likadan beställning är en ny körning.
    dubbelstart.nollstall()
    return await klient.post(
        "/api/leads/runs/batch", headers=DEMO, json={"limit": limit, "scope": "research", **extra}
    )


# -- Kundens start (POST /api/leads/runs/batch) --------------------------------


async def test_andra_korningen_pa_30_avvisas_med_det_som_aterstar(startbar):
    async with app.router.lifespan_context(app):
        async with _klient() as klient:
            forsta = await _kor(klient, 30)
            andra = await _kor(klient, 30)
            tjugo = await _kor(klient, 20)
            en_till = await _kor(klient, 1)

    assert forsta.status_code == 202, forsta.text
    assert andra.status_code == 422, andra.text
    detalj = andra.json()["detail"]
    assert detalj["kod"] == "dagstak_natt"
    assert detalj["tak"] == 50 and detalj["kvar"] == 20 and detalj["bestallt"] == 30
    assert "20" in detalj["message"] and "20" in detalj["message_en"]
    # Det som återstår går att beställa, och sedan är dagen full.
    assert tjugo.status_code == 202, tjugo.text
    assert en_till.status_code == 422 and en_till.json()["detail"]["kvar"] == 0
    assert len(startbar) == 2, "bara de godkända körningarna köas"


async def test_en_korning_i_ko_raknas(startbar):
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        async with _klient() as klient:
            forsta = await _kor(klient, 40)
            job_id = forsta.json()["jobs"][0]["job_id"]
            rad = storage.leads_job_ledger[job_id]
            assert rad["status"] == "queued" and rad["korning"] is None and rad["bestallt"] == 40
            andra = await _kor(klient, 11)
    assert andra.status_code == 422 and andra.json()["detail"]["kvar"] == 10


async def test_tva_samtidiga_starter_ryms_inte_bada(startbar):
    async with app.router.lifespan_context(app):
        async with _klient() as klient:
            a, b = await asyncio.gather(_kor(klient, 30), _kor(klient, 31))
    koder = sorted([a.status_code, b.status_code])
    assert koder == [202, 422], (a.text, b.text)


async def test_en_misslyckad_korning_raknas_inte(startbar):
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        async with _klient() as klient:
            forsta = await _kor(klient, 50)
            await storage.set_leads_job_status(
                T, job_id=forsta.json()["jobs"][0]["job_id"], status="failed", scope="batch", error="föll"
            )
            andra = await _kor(klient, 50)
    assert andra.status_code == 202, andra.text


async def test_testkorning_raknas_inte_och_stoppas_inte(startbar):
    async with app.router.lifespan_context(app):
        async with _klient() as klient:
            test_a = await _kor(klient, 50, is_test=True)
            skarp = await _kor(klient, 50)
            test_b = await _kor(klient, 200, is_test=True)
    assert test_a.status_code == 202, test_a.text
    assert skarp.status_code == 202, "testkörningen får inte ha ätit av taket"
    assert test_b.status_code == 202, "en testkörning stoppas inte av taket"


async def test_snabbsokningen_raknas_inte(startbar):
    async with app.router.lifespan_context(app):
        async with _klient() as klient:
            sok = await klient.post("/api/leads/runs/batch", headers=DEMO, json={"limit": 100, "scope": "sok"})
            skarp = await _kor(klient, 50)
    assert sok.status_code == 202 and skarp.status_code == 202, (sok.text, skarp.text)


async def test_undantagen_kund_stoppas_inte(startbar, monkeypatch):
    _installning(monkeypatch, undantag=f"annan-kund, {T.upper()}")
    async with app.router.lifespan_context(app):
        async with _klient() as klient:
            svar = [await _kor(klient, 200), await _kor(klient, 150)]
    assert [s.status_code for s in svar] == [202, 202]


async def test_ny_dag_nollstaller(startbar):
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        async with _klient() as klient:
            forsta = await _kor(klient, 50)
            storage.leads_job_ledger[forsta.json()["jobs"][0]["job_id"]]["created_at"] = (
                dagstak.dagens_start() - timedelta(minutes=1)
            ).isoformat()
            andra = await _kor(klient, 50)
    assert andra.status_code == 202, andra.text


async def test_taket_av_med_noll(startbar, monkeypatch):
    _installning(monkeypatch, tak=0)
    async with app.router.lifespan_context(app):
        async with _klient() as klient:
            svar = [await _kor(klient, 200), await _kor(klient, 200)]
    assert [s.status_code for s in svar] == [202, 202]


# -- Undantag per slug och dagens gräns ----------------------------------------


async def test_undantag_per_slug(monkeypatch):
    storage = MemoryStorage()
    kund = await storage.create_tenant(slug="umea-webdesign", name="Umeå Webdesign")
    _installning(monkeypatch, undantag="umea-webdesign")
    assert await dagstak.tak_for(storage, kund["id"]) is None
    _installning(monkeypatch, undantag="nagon-annan")
    assert await dagstak.tak_for(storage, kund["id"]) == 50


def test_dagen_borjar_vid_svensk_midnatt():
    # 23:30 UTC den 30 nov är 00:30 svensk tid den 1 dec (vintertid, +1).
    start = dagstak.dagens_start(datetime(2026, 11, 30, 23, 30, tzinfo=timezone.utc))
    assert start == datetime(2026, 11, 30, 23, 0, tzinfo=timezone.utc)


def test_beställt_antal():
    assert dagstak.iris_antal(scope="research", limit=30) == 30
    assert dagstak.iris_antal(scope="sok", limit=30) == 0
    assert dagstak.iris_antal(scope="research", limit=30, company_names=["A", " ", "B"]) == 2
    assert dagstak.iris_antal(scope="research", limit=1, company_names=["A", "B"]) == 1


# -- Autopiloten ---------------------------------------------------------------


def _autopilot_state(storage):
    koade: list[dict] = []

    class Strom:
        async def enqueue(self, post):
            koade.append(post)

    return SimpleNamespace(storage=storage, jobs=MemoryJobStore(), leadsstrom=Strom()), koade


async def _med_autopilot(storage, antal: int) -> str:
    tenant = (await storage.list_tenants())[0]
    await storage.set_agent_settings(
        tenant["id"], agent_type="leads",
        settings={"automation": {"autopilot": {"pa": True, "leads_per_dag": antal}}},
    )
    return tenant["id"]


async def test_autopilotens_korning_raknas_in(monkeypatch):
    _installning(monkeypatch)
    _klockan(monkeypatch, TISDAG_09)
    monkeypatch.setenv("LEADS_AUTOPILOT", "1")
    storage = MemoryStorage()
    tid = await _med_autopilot(storage, 30)
    state, koade = _autopilot_state(storage)
    startade = await autopilot.svep(state, nu=TISDAG_09)
    assert len(startade) == 1 and koade[0]["limit"] == 30
    assert storage.leads_job_ledger[startade[0]]["bestallt"] == 30
    assert await dagstak.kvar_idag(storage, tid, nu=TISDAG_09) == 20

    # Kundens egen start på 30 samma dag ryms inte.
    with pytest.raises(leads_api.HTTPException) as fel:
        jobb = await state.jobs.create(tenant_id=tid, status="queued")
        await dagstak.boka(state, tid, job_id=jobb, scope="research", limit=30, is_test=False, nu=TISDAG_09)
    assert fel.value.status_code == 422 and fel.value.detail["kvar"] == 20


async def test_autopiloten_startar_inte_over_taket(monkeypatch):
    _installning(monkeypatch)
    _klockan(monkeypatch, TISDAG_09)
    monkeypatch.setenv("LEADS_AUTOPILOT", "1")
    storage = MemoryStorage()
    tid = await _med_autopilot(storage, 10)
    state, koade = _autopilot_state(storage)
    # Kunden har redan beställt 45 i dag.
    jobb = await state.jobs.create(tenant_id=tid, status="queued")
    await dagstak.boka(state, tid, job_id=jobb, scope="research", limit=45, is_test=False, nu=TISDAG_09)

    assert await autopilot.svep(state, nu=TISDAG_09) == []
    assert koade == [], "autopilotens körning sänks aldrig till det som återstår"
    assert await autopilot.svep(state, nu=TISDAG_09) == [], "och försöker inte igen varje minut med ett fel"
