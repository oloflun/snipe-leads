"""Frågan om autopiloten efter de tre första godkända utkasten.

Antons specifikation 2026-11-30 (handoffen § 4.2): frågan ställs efter de 3
första godkända utkasten. "Påminn mig senare" kommer tillbaka om 1 dag, sedan
om 2 dagar, sedan varje vecka, tills kunden valt något högre än första utkast.
En inställning stänger av påminnelsen. Potten samlar veckans oanvända leads.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from httpx import ASGITransport, AsyncClient

import app.storage.memory as minne
from app.config import DEFAULT_TENANT_ID, get_settings
from app.jobs.store import MemoryJobStore
from app.leads import autopilotforslag as forslag
from app.leads import dagstak
from app.leads.timing_gate import STOCKHOLM
from app.main import app
from app.storage.memory import MemoryStorage

DEMO = {"X-API-Key": get_settings().snajp_demo_api_key}
T = DEFAULT_TENANT_ID
NU = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


# -- Reglerna, rena -----------------------------------------------------------------


def test_fragan_stalls_forst_efter_tre_godkanda_utkast():
    tomt = forslag.normalisera(None)
    assert tomt == {"senare": 0, "nasta": None, "av": False}
    for godkanda in (0, 1, 2):
        assert not forslag.ska_visas(tomt, godkanda=godkanda, autonomy="draft", nu=NU)
    assert forslag.ska_visas(tomt, godkanda=3, autonomy="draft", nu=NU)
    assert forslag.ska_visas(tomt, godkanda=40, autonomy=None, nu=NU), "okänd nivå är utkast"


def test_paminnelsen_kommer_om_en_dag_sedan_tva_sedan_varje_vecka():
    t = forslag.normalisera(None)
    vantan = []
    nu = NU
    for _ in range(5):
        t = forslag.efter_senare(t, nu)
        nasta = datetime.fromisoformat(t["nasta"])
        vantan.append((nasta - nu).days)
        assert not forslag.ska_visas(t, godkanda=3, autonomy="draft", nu=nasta - timedelta(seconds=1))
        assert forslag.ska_visas(t, godkanda=3, autonomy="draft", nu=nasta)
        nu = nasta
    assert vantan == [1, 2, 7, 7, 7]
    assert t["senare"] == 5


@pytest.mark.parametrize("niva", ["first_contact", "meeting", "auto_send"])
def test_den_som_valt_nagot_hogre_an_utkast_far_inga_fler_paminnelser(niva):
    t = forslag.efter_svar(forslag.efter_senare(forslag.normalisera(None), NU), autonomy=niva, nu=NU)
    assert t["nasta"] is None
    assert not forslag.ska_visas(t, godkanda=30, autonomy=niva, nu=NU + timedelta(days=365))


def test_den_som_stannar_pa_utkast_far_fragan_igen_om_en_vecka():
    t = forslag.efter_svar(forslag.normalisera(None), autonomy="draft", nu=NU)
    assert datetime.fromisoformat(t["nasta"]) == NU + timedelta(days=7)
    assert not forslag.ska_visas(t, godkanda=5, autonomy="draft", nu=NU + timedelta(days=6))
    assert forslag.ska_visas(t, godkanda=5, autonomy="draft", nu=NU + timedelta(days=7))


def test_avstangd_paminnelse_visas_aldrig():
    av = {"av": True}
    assert not forslag.ska_visas(av, godkanda=100, autonomy="draft", nu=NU)
    assert forslag.ska_visas({"av": False}, godkanda=100, autonomy="draft", nu=NU)


def test_trasigt_tillstand_blir_standard():
    assert forslag.normalisera({"senare": "tre", "nasta": "i morgon", "av": "ja"}) == {"senare": 0, "nasta": None, "av": False}
    assert forslag.normalisera("skräp") == {"senare": 0, "nasta": None, "av": False}


def test_uppfoljningarnas_andel_ar_uppmatt_eller_ingen_siffra():
    assert forslag.uppfoljningsandel({"korningar": 0, "uppfoljningar": 0}) is None
    assert forslag.uppfoljningsandel({"korningar": 12, "uppfoljningar": 5}) is None, "för litet underlag"
    assert forslag.uppfoljningsandel({"korningar": 70, "uppfoljningar": 30}) == 0.3
    assert forslag.uppfoljningsandel({"korningar": 0, "uppfoljningar": 25}) == 1.0


# -- API:t ---------------------------------------------------------------------------


def _klient() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _godkann(storage: MemoryStorage, antal: int) -> None:
    """`antal` utkast som en människa godkänt."""
    for i in range(antal):
        prospekt = await storage.create_prospect(T, company_name=f"Alfa {i} AB", contact_email=f"info@alfa{i}.se")
        trad = await storage.ensure_outreach_thread(T, prospect_id=prospekt["id"])
        rad = await storage.queue_outreach_message(
            T, thread_id=trad["id"], body="Hej.", subject="En fråga", humanizer_variant="snajp:humanizer-svenska",
            scheduled_at=NU, status="awaiting_review",
        )
        await storage.update_send_queue_status(
            T, rad["queue_item"]["id"], status="queued", gate_checks={"approved_by": "human", "godkand_at": NU.isoformat()}
        )


async def test_raknaren_raknar_godkanda_och_skickade_men_inte_vantande():
    storage = MemoryStorage()
    await _godkann(storage, 2)
    prospekt = await storage.create_prospect(T, company_name="Vantar AB", contact_email="info@vantar.se")
    trad = await storage.ensure_outreach_thread(T, prospect_id=prospekt["id"])
    vantar = await storage.queue_outreach_message(
        T, thread_id=trad["id"], body="Hej.", subject="En fråga", humanizer_variant="snajp:humanizer-svenska",
        scheduled_at=NU, status="awaiting_review",
    )
    assert await storage.antal_godkanda_utkast(T) == 2
    await storage.update_send_queue_status(T, vantar["queue_item"]["id"], status="sent", gate_checks={})
    assert await storage.antal_godkanda_utkast(T) == 3
    assert await storage.antal_godkanda_utkast("00000000-0000-4000-a000-00000000ffff") == 0


async def test_dialogen_visas_efter_tre_godkanda_och_sparar_niva_antal_och_autopilot(monkeypatch):
    monkeypatch.delenv("LEADS_AUTOPILOT", raising=False)
    monkeypatch.delenv("LEADS_POTT", raising=False)
    async with app.router.lifespan_context(app), _klient() as c:
        storage = app.state.storage
        await _godkann(storage, 2)
        svar = (await c.get("/api/leads/autopilot/forslag", headers=DEMO)).json()
        assert (svar["visa"], svar["godkanda"], svar["grans"]) == (False, 2, 3)
        assert svar["niva"] == "draft" and svar["nivaer"] == ["draft", "first_contact", "meeting"]
        assert svar["autopilot"] == {"pa": False, "leads_per_dag": 10, "max": 50, "aktiv": False, "starttimme": 6}
        assert svar["uppfoljningar"] == {"andel": None, "dagar": 14}
        assert svar["pott"] is None

        await _godkann(storage, 1)
        assert (await c.get("/api/leads/autopilot/forslag", headers=DEMO)).json()["visa"] is True

        # Utan nivå eller antal sparas inget.
        fel = await c.post("/api/leads/autopilot/forslag", headers=DEMO, json={"val": "spara", "niva": "first_contact"})
        assert fel.status_code == 422
        for ogiltig in ({"val": "spara", "niva": "auto_send", "leads_per_dag": 5}, {"val": "spara", "niva": "draft", "leads_per_dag": 51},
                        {"val": "spara", "niva": "draft", "leads_per_dag": 0}, {"val": "strunta"}):
            assert (await c.post("/api/leads/autopilot/forslag", headers=DEMO, json=ogiltig)).status_code == 422, ogiltig

        fore = await storage.get_agent_settings(T, agent_type="leads")
        svar = (await c.post("/api/leads/autopilot/forslag", headers=DEMO, json={"val": "spara", "niva": "first_contact", "leads_per_dag": 25})).json()
        assert (svar["visa"], svar["niva"]) == (False, "first_contact")
        assert svar["autopilot"]["pa"] is True and svar["autopilot"]["leads_per_dag"] == 25
        efter = await storage.get_agent_settings(T, agent_type="leads")
        assert efter["autonomy"] == "first_contact"
        assert efter["automation"]["autopilot"] == {"pa": True, "leads_per_dag": 25}
        # Inget annat i kundens inställningar rörs.
        assert {k: v for k, v in efter.items() if k not in ("autonomy", "automation", "autopilotforslag")} == {
            k: v for k, v in fore.items() if k not in ("autonomy", "automation", "autopilotforslag")
        }


async def test_paminn_mig_senare_och_den_gomda_avstangningen():
    async with app.router.lifespan_context(app), _klient() as c:
        storage = app.state.storage
        await _godkann(storage, 3)
        svar = (await c.post("/api/leads/autopilot/forslag", headers=DEMO, json={"val": "senare"})).json()
        assert svar["visa"] is False and svar["paminnelse"]["senare"] == 1
        nasta = datetime.fromisoformat(svar["paminnelse"]["nasta"])
        assert timedelta(hours=23) < nasta - datetime.now(timezone.utc) < timedelta(hours=25)
        # Autopiloten och nivån är orörda av "senare".
        installningar = await storage.get_agent_settings(T, agent_type="leads")
        assert "autonomy" not in installningar and "automation" not in installningar

        av = (await c.post("/api/leads/autopilot/forslag", headers=DEMO, json={"val": "av"})).json()
        assert av["paminnelse"]["av"] is True and av["visa"] is False
        # Sparningen av andra leadsinställningar tappar inte påminnelsens läge.
        assert (await c.put("/api/leads/config", headers=DEMO, json={"automation": {"struktur": "b"}})).status_code == 200
        assert (await c.get("/api/leads/autopilot/forslag", headers=DEMO)).json()["paminnelse"]["av"] is True
        pa = (await c.post("/api/leads/autopilot/forslag", headers=DEMO, json={"val": "pa"})).json()
        assert pa["paminnelse"]["av"] is False


async def test_svaret_kraver_kundens_nyckel():
    async with app.router.lifespan_context(app), _klient() as c:
        assert (await c.get("/api/leads/autopilot/forslag")).status_code in (401, 403)
        assert (await c.post("/api/leads/autopilot/forslag", json={"val": "senare"})).status_code in (401, 403)


# -- Potten ----------------------------------------------------------------------------


def svensk(ar: int, manad: int, dag: int, timme: int) -> datetime:
    return datetime(ar, manad, dag, timme, tzinfo=STOCKHOLM).astimezone(timezone.utc)


@pytest.fixture
def tak50(monkeypatch):
    monkeypatch.setattr(dagstak, "get_settings", lambda: SimpleNamespace(leads_dagstak=50, leads_dagstak_undantag=""))

    def stall(nu: datetime) -> None:
        monkeypatch.setattr(minne, "_now", lambda: nu.isoformat())

    return stall


async def _boka(storage, state, nu: datetime, antal: int) -> None:
    jobb = await state.jobs.create(tenant_id=T, status="queued")
    await dagstak.boka(state, T, job_id=jobb, scope="research", limit=antal, is_test=False, nu=nu)


async def test_utan_potten_galler_dagens_tak_som_forut(tak50, monkeypatch):
    monkeypatch.delenv("LEADS_POTT", raising=False)
    storage = MemoryStorage()
    state = SimpleNamespace(storage=storage, jobs=MemoryJobStore())
    mandag, onsdag = svensk(2026, 11, 30, 9), svensk(2026, 12, 2, 9)
    tak50(mandag)
    await _boka(storage, state, mandag, 10)
    tak50(onsdag)
    assert await dagstak.kvar_idag(storage, T, nu=onsdag) == 50, "det som inte användes i måndags är borta"


async def test_potten_samlar_veckans_oanvanda_leads_och_borjar_om_pa_mandag(tak50, monkeypatch):
    """Antons specifikation: det som inte används samlas i en pott som kunden
    kan använda själv, och potten nollställs varje vecka."""
    from fastapi import HTTPException

    monkeypatch.setenv("LEADS_POTT", "1")
    storage = MemoryStorage()
    state = SimpleNamespace(storage=storage, jobs=MemoryJobStore())
    mandag, onsdag = svensk(2026, 11, 30, 9), svensk(2026, 12, 2, 9)
    assert dagstak.veckans_start(onsdag) == svensk(2026, 11, 30, 0)
    assert dagstak.ram(50, onsdag) == (150, svensk(2026, 11, 30, 0))

    tak50(mandag)
    await _boka(storage, state, mandag, 10)
    assert await dagstak.kvar_idag(storage, T, nu=mandag) == 40
    tak50(onsdag)
    assert await dagstak.kvar_idag(storage, T, nu=onsdag) == 140, "tre dagars tak minus måndagens tio"
    await _boka(storage, state, onsdag, 120)  # mer än dagens 50: taget ur det sparade
    assert await dagstak.kvar_idag(storage, T, nu=onsdag) == 20
    with pytest.raises(HTTPException) as fel:
        await _boka(storage, state, onsdag, 21)
    assert fel.value.detail["kod"] == "dagstak_natt" and fel.value.detail["pott"] is True and fel.value.detail["kvar"] == 20
    assert "pott" in fel.value.detail["message"] and "pot" in fel.value.detail["message_en"]

    nasta_mandag = svensk(2026, 12, 7, 9)
    tak50(nasta_mandag)
    assert await dagstak.kvar_idag(storage, T, nu=nasta_mandag) == 50, "potten börjar om på måndag"


async def test_dialogens_svar_bar_potten_bara_nar_den_ar_paslagen(monkeypatch):
    monkeypatch.setattr(dagstak, "get_settings", lambda: SimpleNamespace(leads_dagstak=50, leads_dagstak_undantag=""))
    async with app.router.lifespan_context(app), _klient() as c:
        monkeypatch.delenv("LEADS_POTT", raising=False)
        assert (await c.get("/api/leads/autopilot/forslag", headers=DEMO)).json()["pott"] is None
        monkeypatch.setenv("LEADS_POTT", "1")
        svar = (await c.get("/api/leads/autopilot/forslag", headers=DEMO)).json()
        assert svar["pott"]["per_dag"] == 50 and svar["pott"]["kvar"] >= 50
        assert svar["dagstak"] == 50
