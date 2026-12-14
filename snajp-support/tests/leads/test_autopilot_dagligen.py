"""Autopiloten kör verkligen varje dag, och uppföljningarna dras av kvoten.

Antons handoff 2026-11-30 § 4.1: "Verifiera: att den startar varje vardag
enligt kundens inställningar, att den respekterar autonominivån, att helgdagar
hoppas över, att den inte dubblar, och att utfallet syns för kunden där
körningarna visas. Skriv ett test per punkt."

§ 4.3 (Antons beslut 2026-11-30): "Det ska gå att generera uppföljningar själv,
och då görs de inte automatiskt av autopiloten. Men autopiloten måste kunna
följa upp själv, och då dras uppföljningarna av kvoten."
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

import pytest

import app.storage.memory as minne
from app.agent.leads_context import OutreachContext
from app.agent.leads_tools import _queue_outreach_draft_impl
from app.config import get_settings
from app.jobs.store import MemoryJobStore
from app.leads import autopilot, dagstak
from app.leads.follow_up_generator import generate_due_follow_ups
from app.leads.timing_gate import STOCKHOLM, swedish_no_send_dates
from app.storage.memory import MemoryStorage

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


def svensk(ar: int, manad: int, dag: int, timme: int, minut: int = 0) -> datetime:
    """En svensk klocktid som UTC."""
    return datetime(ar, manad, dag, timme, minut, tzinfo=STOCKHOLM).astimezone(timezone.utc)


#: Vecka 42 2026: måndag 12 till fredag 16 oktober, ingen helgdag.
MANDAG = svensk(2026, 10, 12, 6)
TISDAG = svensk(2026, 10, 13, 9)


@pytest.fixture
def miljo(monkeypatch):
    """Autopilotens lås på, dagstaket 50, och liggarens klocka följer testets."""
    monkeypatch.setenv("LEADS_AUTOPILOT", "1")
    monkeypatch.setattr(
        dagstak, "get_settings", lambda: SimpleNamespace(leads_dagstak=50, leads_dagstak_undantag="")
    )
    autopilot._DAGSTAK_LOGGAT.clear()

    def stall(nu: datetime) -> None:
        monkeypatch.setattr(minne, "_now", lambda: nu.isoformat())

    return stall


async def _kund(storage: MemoryStorage, *, antal: int = 7, pa: bool = True, struktur: str = "a", **extra) -> str:
    tid = (await storage.list_tenants())[0]["id"]
    await storage.set_agent_settings(
        tid, agent_type="leads",
        settings={"automation": {"autopilot": {"pa": pa, "leads_per_dag": antal}, "struktur": struktur}, **extra},
    )
    return tid


def _state(storage: MemoryStorage):
    """Körningen läggs i kö och körs aldrig: `korning` är null, som när motorns
    arbetare är upptagna."""
    koade: list[dict] = []

    class Strom:
        async def enqueue(self, post):
            koade.append(post)

    return SimpleNamespace(storage=storage, jobs=MemoryJobStore(), leadsstrom=Strom()), koade


# -- § 4.1, punkt 1: startar varje vardag enligt kundens inställningar ---------------


async def test_startar_varje_vardag_med_kundens_antal_och_struktur(miljo):
    storage = MemoryStorage()
    tid = await _kund(storage, antal=7, struktur="b")
    state, koade = _state(storage)
    for dag in range(5):  # måndag till fredag
        nu = MANDAG + timedelta(days=dag)
        miljo(nu - timedelta(minutes=1))
        assert await autopilot.svep(state, nu=nu - timedelta(minutes=1)) == [], "före 06:00 startar inget"
        miljo(nu)
        startade = await autopilot.svep(state, nu=nu)
        assert len(startade) == 1, f"dag {dag}: en körning från 06:00"
        post = koade[-1]
        assert (post["limit"], post["struktur"], post["scope"]) == (7, "b", "research_and_draft")
        assert post["autopilot"] is True and post["is_test"] is False and post["tenant_id"] == tid
        assert storage.leads_job_ledger[startade[0]]["bestallt"] == 7
    assert len(koade) == 5

    # Kunden ändrar antalet: nästa vardag gäller det nya.
    await _kund(storage, antal=12)
    mandag_efter = MANDAG + timedelta(days=7)
    miljo(mandag_efter)
    await autopilot.svep(state, nu=mandag_efter)
    assert koade[-1]["limit"] == 12

    # Och stänger av: ingen körning.
    await _kund(storage, pa=False)
    tisdag_efter = mandag_efter + timedelta(days=1)
    miljo(tisdag_efter)
    assert await autopilot.svep(state, nu=tisdag_efter) == []


# -- § 4.1, punkt 2: respekterar autonominivån ------------------------------------


@pytest.mark.parametrize(("niva", "vantat"), [("draft", "awaiting_review"), ("first_contact", "queued"), (None, "awaiting_review")])
async def test_autopilotens_utkast_foljer_kundens_autonominiva(miljo, monkeypatch, niva, vantat):
    """Autopiloten startar bara körningen. Vad som går ut utan en människa
    avgörs som för varje annan körning av kundens nivå, när utkastet köas:
    på `draft` (standard) väntar varje utkast på ett ja."""
    monkeypatch.setenv("SEND_QUEUE_POLL_SECONDS", "60")  # schemaläggaren på: nivån gäller
    get_settings.cache_clear()
    try:
        storage = MemoryStorage()
        tid = await _kund(storage, **({"autonomy": niva} if niva else {}))
        state, koade = _state(storage)
        miljo(TISDAG)
        assert len(await autopilot.svep(state, nu=TISDAG)) == 1
        # Körningens post bär inget som rör nivån: ingen väg förbi den.
        assert set(koade[0]) == {
            "kind", "job_id", "tenant_id", "tenant_name", "scope", "overrides", "is_test", "limit",
            "company_names", "autopilot", "struktur",
        }
        prospekt = await storage.create_prospect(tid, company_name="Alfa Bygg AB", contact_email="info@alfabygg.se")
        trad = await storage.ensure_outreach_thread(tid, prospect_id=prospekt["id"])
        svar = await _queue_outreach_draft_impl(
            OutreachContext(storage=storage, tenant_id=tid, thread_id=trad["id"], prospect_email="info@alfabygg.se"),
            subject="Snabb fråga", body="Hej! Vi såg att ni bygger nytt i Mölndal.",
            language_state="sv", humanizer_variant="snajp:humanizer-svenska",
        )
        assert json.loads(svar)["status"] == vantat
    finally:
        get_settings.cache_clear()


# -- § 4.1, punkt 3: helgdagar hoppas över ----------------------------------------


async def test_helger_och_helgdagar_hoppas_over_och_nasta_vardag_kor(miljo):
    storage = MemoryStorage()
    await _kund(storage)
    state, koade = _state(storage)
    # Röda vardagar: juldagen 2026 (fredag), nyårsdagen 2027 (fredag),
    # trettondagen 2027 (onsdag), långfredagen 2027, och julafton 2026 (torsdag).
    roda = [d for d in sorted(swedish_no_send_dates(2026) | swedish_no_send_dates(2027)) if d.weekday() < 5]
    assert len(roda) >= 8
    for dag in roda:
        nu = svensk(dag.year, dag.month, dag.day, 9)
        miljo(nu)
        assert await autopilot.svep(state, nu=nu) == [], f"{dag} är helgdag"
    for lordag_sondag in (svensk(2026, 10, 17, 9), svensk(2026, 10, 18, 9)):
        miljo(lordag_sondag)
        assert await autopilot.svep(state, nu=lordag_sondag) == []
    assert koade == []
    # Måndagen efter jul (2026-12-28) är en vanlig vardag.
    efter_jul = svensk(2026, 12, 28, 6)
    miljo(efter_jul)
    assert len(await autopilot.svep(state, nu=efter_jul)) == 1


# -- § 4.1, punkt 4: dubblar inte ---------------------------------------------------


async def test_en_koad_autopilotkorning_dubblas_inte_av_nasta_minutsvep(miljo):
    """Felet 2026-11-30: körningens rad bär ingen autopilotmärkning förrän
    motorn tagit den (`korning` är null i kön), så nästa minutsvep startade en
    till. Dagens start står nu som en egen markör i liggaren."""
    storage = MemoryStorage()
    tid = await _kund(storage, antal=10)
    state, koade = _state(storage)
    for minut in range(0, 600, 1):  # 06:00 till 16:00, ett svep i minuten
        nu = TISDAG.replace(hour=4, minute=0) + timedelta(minutes=minut)
        miljo(nu)
        await autopilot.svep(state, nu=nu)
    assert len(koade) == 1, f"{len(koade)} körningar samma dag"
    assert await dagstak.kvar_idag(storage, tid, nu=TISDAG) == 40


async def test_tva_svep_samtidigt_startar_en_korning(miljo):
    storage = MemoryStorage()
    await _kund(storage, antal=10)
    state, koade = _state(storage)
    miljo(TISDAG)
    utfall = await asyncio.gather(*(autopilot.svep(state, nu=TISDAG) for _ in range(4)))
    assert sum(len(u) for u in utfall) == 1 and len(koade) == 1


async def test_en_start_som_faller_slapper_markoren_sa_att_nasta_varv_forsoker(miljo, monkeypatch):
    storage = MemoryStorage()
    tid = await _kund(storage, antal=10)
    state, koade = _state(storage)
    miljo(TISDAG)

    async def trasig(*_a, **_k):
        raise RuntimeError("budgeten går inte att läsa")

    monkeypatch.setattr(autopilot, "_starta", trasig)
    assert await autopilot.svep(state, nu=TISDAG) == []
    assert await storage.get_leads_job_status(tid, autopilot.markor_id(tid, TISDAG)) == "failed"
    monkeypatch.undo()
    monkeypatch.setenv("LEADS_AUTOPILOT", "1")
    monkeypatch.setattr(dagstak, "get_settings", lambda: SimpleNamespace(leads_dagstak=50, leads_dagstak_undantag=""))
    assert len(await autopilot.svep(state, nu=TISDAG + timedelta(minutes=1))) == 1
    assert len(koade) == 1


# -- § 4.1, punkt 5: utfallet syns där körningarna visas ----------------------------


async def test_autopilotens_lage_sager_vad_som_hant_i_dag(miljo, monkeypatch):
    storage = MemoryStorage()
    tid = await _kund(storage, antal=10)
    state, _ = _state(storage)

    tidigt = svensk(2026, 10, 13, 5)
    miljo(tidigt)
    lage = await autopilot.lage(storage, tid, nu=tidigt)
    assert (lage["pa"], lage["utfall"], lage["leads_per_dag"], lage["starttimme"]) == (True, "vantar", 10, 6)

    miljo(TISDAG)
    assert (await autopilot.lage(storage, tid, nu=TISDAG))["utfall"] == "strax"
    startade = await autopilot.svep(state, nu=TISDAG)
    lage = await autopilot.lage(storage, tid, nu=TISDAG)
    assert (lage["utfall"], lage["korning"], lage["kvar"]) == ("startad", 10, 40)
    # Körningen står bland kundens körningar.
    assert startade[0] in [k["job_id"] for k in await storage.list_leads_korningar(tid, limit=20)]

    lordag = svensk(2026, 10, 17, 9)
    miljo(lordag)
    assert (await autopilot.lage(storage, tid, nu=lordag))["utfall"] == "helg"

    # Miljöns lås av: kunden får veta att inget startas, inte tystnad.
    onsdag = svensk(2026, 10, 14, 9)
    miljo(onsdag)
    monkeypatch.delenv("LEADS_AUTOPILOT")
    assert (await autopilot.lage(storage, tid, nu=onsdag))["utfall"] == "avstangd"
    monkeypatch.setenv("LEADS_AUTOPILOT", "1")

    await _kund(storage, antal=10, pa=False)
    assert await autopilot.lage(storage, tid, nu=onsdag) == {"pa": False, "utfall": "av", "leads_per_dag": 10}


async def test_laget_sager_nar_dagstaket_stoppade_korningen(miljo):
    storage = MemoryStorage()
    tid = await _kund(storage, antal=10)
    state, koade = _state(storage)
    miljo(TISDAG)
    jobb = await state.jobs.create(tenant_id=tid, status="queued")
    await dagstak.boka(state, tid, job_id=jobb, scope="research", limit=45, is_test=False, nu=TISDAG)
    assert await autopilot.svep(state, nu=TISDAG) == [] and koade == []
    lage = await autopilot.lage(storage, tid, nu=TISDAG)
    assert (lage["utfall"], lage["kvar"], lage["korning"]) == ("dagstak", 5, None)


# -- § 4.3: uppföljningarna dras av kvoten -----------------------------------------


def _stegsvar():
    from app.agent.step_runner import StepResult

    async def _run_step(step, ledger, trace, *, task, case_context, **kwargs):
        output = {
            "sa:draft-outreach": {"subject": "Kort uppföljning", "body": "Hej igen! Du godkänner varje svar själv. Vill du se hur det ser ut?"},
            "snajp:humanizer-svenska": {
                "final_subject": "Kort uppföljning", "final_body": "Hej igen! Du godkänner varje svar själv. Vill du se hur det ser ut?",
            },
        }.get(step.skill, {})
        ledger.mark_skill_injected(step.skill)
        trace.steps.append(StepResult(
            skill=step.skill, output=output, attempts=1, escalated=False,
            escalation_reason=None, latency_ms=1, tokens_in=10, tokens_out=5,
        ))
        return output

    return _run_step


async def _skickade_tradar(storage: MemoryStorage, tid: str, antal: int, *, nu: datetime) -> list[dict]:
    """`antal` trådar vars första mejl gick för sex dagar sedan: förfallna för uppföljning 1."""
    tradar = []
    for i in range(antal):
        prospekt = await storage.create_prospect(
            tid, company_name=f"Nordiska Verktyg {i} AB", contact_email=f"vd@nordiskaverktyg{i}.se"
        )
        trad = await storage.ensure_outreach_thread(tid, prospect_id=prospekt["id"])
        rad = await storage.queue_outreach_message(
            tid, thread_id=trad["id"], body="Första mejlet.", subject="Snabb fråga",
            humanizer_variant="snajp:humanizer-svenska", scheduled_at=nu - timedelta(days=6),
        )
        await storage.mark_outreach_message_sent(tid, rad["message"]["id"], (nu - timedelta(days=6)).isoformat())
        await storage.update_send_queue_status(tid, rad["queue_item"]["id"], status="sent", gate_checks={})
        tradar.append({"id": trad["id"], "prospect_id": prospekt["id"]})
    return tradar


async def _svep_uppfoljningar(storage: MemoryStorage, tid: str, nu: datetime, kedja=None) -> list[dict]:
    with patch("app.leads.follow_up_generator.run_step", new=kedja or _stegsvar()):
        return await generate_due_follow_ups(
            storage, tid, now=nu, tenant_name="Snajp", context_pack="## Kontextpaket\nSnajp säljer AI-support.",
        )


async def test_autopilotens_uppfoljningar_minskar_dagens_kvot(miljo):
    """Tre uppföljningar före 06:00 och 10 per dag: dagens körning beställer 7,
    och taket räknar alla tio."""
    storage = MemoryStorage()
    tid = await _kund(storage, antal=10)
    state, koade = _state(storage)
    natt = svensk(2026, 10, 13, 1)
    miljo(natt)
    await _skickade_tradar(storage, tid, 3, nu=natt)
    rader = await _svep_uppfoljningar(storage, tid, natt)
    assert [r["queued"] for r in rader] == [True, True, True]
    assert await dagstak.kvar_idag(storage, tid, nu=natt) == 47
    assert (await storage.autopilot_idag(tid, sedan=dagstak.dagens_start(natt))) == {"korning": None, "uppfoljningar": 3}

    miljo(TISDAG)
    assert len(await autopilot.svep(state, nu=TISDAG)) == 1
    assert koade[0]["limit"] == 7, "resten av dagens tio är nya leads"
    assert await dagstak.kvar_idag(storage, tid, nu=TISDAG) == 40
    lage = await autopilot.lage(storage, tid, nu=TISDAG)
    assert (lage["utfall"], lage["korning"], lage["uppfoljningar"]) == ("startad", 7, 3)


async def test_uppfoljningar_och_nya_leads_gar_aldrig_over_kundens_antal(miljo):
    """Körningen har tagit hela antalet: en uppföljning som förfaller senare
    samma dag skrivs inte i dag, och tråden står kvar till i morgon."""
    storage = MemoryStorage()
    tid = await _kund(storage, antal=5)
    state, koade = _state(storage)
    miljo(TISDAG)
    assert len(await autopilot.svep(state, nu=TISDAG)) == 1 and koade[0]["limit"] == 5
    await _skickade_tradar(storage, tid, 2, nu=TISDAG)
    rader = await _svep_uppfoljningar(storage, tid, TISDAG)
    assert [(r["queued"], r.get("hoppad"), r.get("kvot")) for r in rader] == [(False, "kvoten_slut", "dagsmal")] * 2
    assert await storage.list_agent_runs(tid, agent_type="leads_followup") == [], "ingen modell körs för en uppföljning utan kvot"
    assert await dagstak.kvar_idag(storage, tid, nu=TISDAG) == 45

    # Nästa dag går uppföljningarna först, och körningen får resten.
    onsdag_natt = svensk(2026, 10, 14, 1)
    miljo(onsdag_natt)
    assert [r["queued"] for r in await _svep_uppfoljningar(storage, tid, onsdag_natt)] == [True, True]
    onsdag = svensk(2026, 10, 14, 6)
    miljo(onsdag)
    await autopilot.svep(state, nu=onsdag)
    assert koade[-1]["limit"] == 3


async def test_uppfoljningarna_tar_hela_antalet_och_da_startar_ingen_korning(miljo):
    storage = MemoryStorage()
    tid = await _kund(storage, antal=2)
    state, koade = _state(storage)
    natt = svensk(2026, 10, 13, 1)
    miljo(natt)
    await _skickade_tradar(storage, tid, 3, nu=natt)
    rader = await _svep_uppfoljningar(storage, tid, natt)
    assert [r["queued"] for r in rader] == [True, True, False], "den tredje ryms inte i dagens två"
    miljo(TISDAG)
    assert await autopilot.svep(state, nu=TISDAG) == [] and koade == []
    lage = await autopilot.lage(storage, tid, nu=TISDAG)
    assert (lage["utfall"], lage["uppfoljningar"]) == ("uppfoljningar", 2)


async def test_taket_haller_med_bade_korningar_och_uppfoljningar(miljo):
    """Kundens egna körningar har tagit 49 av dagens 50: en uppföljning ryms,
    den andra inte, och en körning på en till avvisas sedan."""
    storage = MemoryStorage()
    tid = await _kund(storage, pa=False)
    state, _ = _state(storage)
    miljo(TISDAG)
    jobb = await state.jobs.create(tenant_id=tid, status="queued")
    await dagstak.boka(state, tid, job_id=jobb, scope="research", limit=49, is_test=False, nu=TISDAG)
    await _skickade_tradar(storage, tid, 2, nu=TISDAG)
    rader = await _svep_uppfoljningar(storage, tid, TISDAG)
    assert [(r["queued"], r.get("kvot")) for r in rader] == [(True, None), (False, "dagstak")]
    assert await dagstak.kvar_idag(storage, tid, nu=TISDAG) == 0
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as fel:
        nytt = await state.jobs.create(tenant_id=tid, status="queued")
        await dagstak.boka(state, tid, job_id=nytt, scope="research", limit=1, is_test=False, nu=TISDAG)
    assert fel.value.detail["kod"] == "dagstak_natt"


async def test_en_stoppad_uppfoljning_ater_inte_av_kvoten(miljo):
    """Kedjan skrev inget som gick att köa: bokningen släpps."""
    from app.agent.step_runner import StepResult

    async def tom_kedja(step, ledger, trace, *, task, case_context, **kwargs):
        ledger.mark_skill_injected(step.skill)
        trace.steps.append(StepResult(
            skill=step.skill, output={}, attempts=1, escalated=False,
            escalation_reason=None, latency_ms=1, tokens_in=1, tokens_out=1,
        ))
        return {}

    storage = MemoryStorage()
    tid = await _kund(storage, antal=10)
    miljo(TISDAG)
    tradar = await _skickade_tradar(storage, tid, 1, nu=TISDAG)
    rader = await _svep_uppfoljningar(storage, tid, TISDAG, kedja=tom_kedja)
    assert rader[0]["queued"] is False
    assert await dagstak.kvar_idag(storage, tid, nu=TISDAG) == 50
    assert await storage.get_leads_job_status(tid, dagstak.uppfoljnings_id(tradar[0]["id"], 1)) == "failed"


async def test_kundens_egna_uppfoljningar_raknas_inte_och_autopiloten_avstar_sedan(miljo):
    """Läge (a): kunden skapar uppföljningen själv. Den dras inte av kvoten,
    och autopiloten skriver inga fler uppföljningar i den tråden."""
    storage = MemoryStorage()
    tid = await _kund(storage, antal=10)
    miljo(TISDAG)
    egen, autopilotens = await _skickade_tradar(storage, tid, 2, nu=TISDAG)
    await dagstak.markera_manuell(storage, tid, thread_id=egen["id"], prospect_id=egen["prospect_id"])
    assert await dagstak.kvar_idag(storage, tid, nu=TISDAG) == 50, "kundens egen uppföljning kostar inget av kvoten"

    rader = await _svep_uppfoljningar(storage, tid, TISDAG)
    assert [r["thread_id"] for r in rader] == [autopilotens["id"]], "tråden kunden följer upp själv lämnas"
    assert await dagstak.kvar_idag(storage, tid, nu=TISDAG) == 49
    assert await storage.manuellt_uppfoljda(tid) == {egen["id"]}


@pytest.mark.parametrize("behall", [True, False])
async def test_omskrivning_av_kon_later_autopiloten_folja_upp(miljo, monkeypatch, behall):
    """behall_autopilot följer med hela vägen: från processa-om, genom kön, till
    jobbet. Utan den gäller Antons regel 2026-11-30 som förut."""
    import app.api.leads as leads_api

    storage = MemoryStorage()
    tid = await _kund(storage, antal=10)
    state, _ = _state(storage)
    miljo(TISDAG)
    (trad,) = await _skickade_tradar(storage, tid, 1, nu=TISDAG)
    tenant = {"tenant_id": tid, "tenant_name": "Snajp"}

    async def kontext(*_a, **_k):
        return "## Kontextpaket\nSnajp säljer AI-support.", []

    poster: list[dict] = []

    class Strom:
        async def enqueue(self, post):
            poster.append(post)

    monkeypatch.setattr(leads_api, "build_context_pack", kontext)
    state.leadsstrom = Strom()
    await leads_api._lagg_prospektjobb(
        state, tenant, [{"id": trad["prospect_id"]}], scope="utkast", overrides=None, is_test=False, limit=1,
        behall_autopilot=behall,
    )
    with patch("app.leads.follow_up_generator.run_step", new=_stegsvar()):
        await leads_api.hantera_leads_jobb(state, poster[0])
    assert await storage.manuellt_uppfoljda(tid) == (set() if behall else {trad["id"]})
    assert (await storage.utkast_lagen(tid))[trad["prospect_id"]]["antal_osanda"] == 1


async def test_skapa_uppfoljning_markerar_traden_som_kundens(miljo, monkeypatch):
    """Den manuella vägen (Skapa uppföljning, Skapa om utkast) sätter markören
    när utkastet är köat."""
    import app.api.leads as leads_api
    from app.leads.follow_up_generator import uppfoljningstrad

    storage = MemoryStorage()
    tid = await _kund(storage, antal=10)
    state, _ = _state(storage)
    miljo(TISDAG)
    (trad,) = await _skickade_tradar(storage, tid, 1, nu=TISDAG)
    jobb = await state.jobs.create(tenant_id=tid, status="queued")

    async def kontext(*_a, **_k):
        return "## Kontextpaket\nSnajp säljer AI-support.", []

    monkeypatch.setattr(leads_api, "build_context_pack", kontext)
    with patch("app.leads.follow_up_generator.run_step", new=_stegsvar()):
        await leads_api._run_uppfoljningsjobb(
            state, jobb, {"tenant_id": tid, "tenant_name": "Snajp"}, prospect_id=trad["prospect_id"],
            trad=await uppfoljningstrad(storage, tid, trad["prospect_id"]),
        )
    assert await storage.manuellt_uppfoljda(tid) == {trad["id"]}
    assert await dagstak.kvar_idag(storage, tid, nu=TISDAG) == 50
    # Svepet rör inte tråden mer, inte heller när nästa steg förfaller.
    senare = TISDAG + timedelta(days=30)
    miljo(senare)
    assert await _svep_uppfoljningar(storage, tid, senare) == []


async def test_en_kund_utan_tak_bokar_men_stoppas_inte(miljo, monkeypatch):
    monkeypatch.setattr(dagstak, "get_settings", lambda: SimpleNamespace(leads_dagstak=0, leads_dagstak_undantag=""))
    storage = MemoryStorage()
    tid = await _kund(storage, pa=False)
    miljo(TISDAG)
    await _skickade_tradar(storage, tid, 3, nu=TISDAG)
    assert [r["queued"] for r in await _svep_uppfoljningar(storage, tid, TISDAG)] == [True, True, True]
    assert (await storage.autopilot_idag(tid, sedan=dagstak.dagens_start(TISDAG)))["uppfoljningar"] == 3
