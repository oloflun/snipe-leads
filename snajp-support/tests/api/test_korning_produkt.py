"""Kör Iris väljer produkt (planen P6 steg 4): körningen bär `produkt_id`,
barnjobben sätter den på leadet, produktens segment blir körningens branscher
när ingen angett egna, och strukturvalet tar också ett uppläggs id. Ingen
modell anropas: sökningen och barnjobbet är stubbade. Kör i minne."""

from __future__ import annotations

import asyncio
import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.api import leads as leads_api
from app.api.schemas import LeadsBatchRequest, OutreachDraftRequest, ProcessaOmRequest
from app.config import DEFAULT_TENANT_ID, get_settings
from app.leads import automation, produkter
from app.main import app

settings = get_settings()
DEMO = {"X-API-Key": settings.snajp_demo_api_key}
MASTER = {"X-API-Key": settings.snajp_master_api_key}
FEJKAD = "sk-" + "a" * 37


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def live_llm(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "deepseek")
    monkeypatch.setenv("MODEL", "deepseek-v4-flash")
    monkeypatch.setenv("DEEPSEEK_API_KEY", FEJKAD)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _client():
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _vanta_jobb(client, job_id: str) -> dict:
    for _ in range(80):
        data = (await client.get(f"/api/jobs/{job_id}", headers=DEMO)).json()
        if data["status"] in ("completed", "failed"):
            return data
        await asyncio.sleep(0.05)
    raise AssertionError(f"jobb {job_id} blev aldrig klart")


def test_strukturvalet_tar_a_b_ett_id_eller_inget():
    uid = str(uuid.uuid4())
    for modell in (LeadsBatchRequest, OutreachDraftRequest, ProcessaOmRequest):
        falt = {"thread_id": uid} if modell is OutreachDraftRequest else {"prospect_ids": [uid]} if modell is ProcessaOmRequest else {}
        if modell is OutreachDraftRequest:
            falt.update(prospect_email="a@b.se", company_name="Bolag", offer_summary="x", brief="x")
        for givet, vantat in (("a", "a"), ("B", "b"), (uid.upper(), uid), ("produkt", None), (None, None)):
            assert modell(**falt, struktur=givet).struktur == vantat, (modell, givet)
        for fel in ("c", "eget", "inte-ett-id", 3):
            with pytest.raises(ValueError):
                modell(**falt, struktur=fel)
    # Utelämnad struktur i en körning betyder att produkten avgör.
    assert LeadsBatchRequest().struktur is None and LeadsBatchRequest().produkt_id is None
    with pytest.raises(ValueError):
        LeadsBatchRequest(produkt_id="inte-ett-id")


def test_automationens_standard_ar_produkten_och_a_och_b_star_kvar():
    assert automation.normalisera(None)["struktur"] == "produkt"
    assert automation.normalisera({"struktur": "b"})["struktur"] == "b"
    assert automation.normalisera({"struktur": "produkt"})["struktur"] == "produkt"
    assert automation.normalisera({"struktur": "eget"})["struktur"] == "produkt"


@pytest.mark.anyio
async def test_korningen_bar_produkten_till_varje_lead(live_llm, monkeypatch):
    varv = iter(range(100))
    sokningar: list[dict] = []

    async def _hittat(icp, antal, *, uteslut_namn=None, profil=None, ring=0):
        sokningar.append(dict(icp))
        n = next(varv)
        return [{
            "company_name": f"Produktbolag {n} AB", "website": f"https://produktbolag{n}.se", "orgnr": None,
            "ort": "Umeå", "contact_email": f"info@produktbolag{n}.se", "anstallda": 8,
        }][:antal]

    sedda: list[tuple] = []

    async def _spion(state, job_id, tenant, *, prospect_id, scope, overrides, is_test=False, batch_id=None, struktur="a", **_):
        sedda.append((prospect_id, struktur, overrides))

    monkeypatch.setattr(leads_api, "hitta_bolag", _hittat)
    monkeypatch.setattr(leads_api, "_run_batch_prospect", _spion)

    async with app.router.lifespan_context(app):
        storage = app.state.storage
        golv = await produkter.skapa(
            storage, DEFAULT_TENANT_ID, namn=f"Golv {uuid.uuid4().hex[:5]}", nytta="Nya golv på en dag.",
            malgrupp={"segment": [{"bransch": "Fastighetsbolag", "varfor": "Många lägenheter."}]},
        )
        upplagg = await storage.skapa_upplagg(
            DEFAULT_TENANT_ID, produkt_id=golv["id"], namn="Kort", bas="eget", falt={"langd": "kort"}
        )
        async with _client() as client:
            svar = await client.post(
                "/api/leads/runs/batch", headers=DEMO,
                json={"limit": 1, "is_test": True, "scope": "research_and_draft",
                      "produkt_id": golv["id"], "struktur": upplagg["id"]},
            )
            assert svar.status_code == 202, svar.text
            kropp = svar.json()
            assert kropp["produkt_id"] == golv["id"] and kropp["struktur"] == upplagg["id"]
            # Produktens segment blev körningens branscher.
            assert kropp["overrides"]["industries"] == ["Fastighetsbolag"]
            assert (await _vanta_jobb(client, kropp["jobs"][0]["job_id"]))["status"] == "completed"
            await asyncio.sleep(0.05)

            # Egna branscher går före produktens.
            egna = await client.post(
                "/api/leads/runs/batch", headers=DEMO,
                json={"limit": 1, "is_test": True, "scope": "research_and_draft", "produkt_id": golv["id"],
                      "overrides": {"industries": ["Bygg"]}},
            )
            assert egna.status_code == 202, egna.text
            assert egna.json()["overrides"]["industries"] == ["Bygg"] and egna.json()["struktur"] is None
            assert (await _vanta_jobb(client, egna.json()["jobs"][0]["job_id"]))["status"] == "completed"
            await asyncio.sleep(0.05)

            # Utan produkt: som förut, och ingen produkt sätts på leadet.
            utan = await client.post(
                "/api/leads/runs/batch", headers=DEMO,
                json={"limit": 1, "is_test": True, "scope": "research_and_draft",
                      "overrides": {"industries": ["Bygg"]}},
            )
            assert utan.status_code == 202 and utan.json()["produkt_id"] is None
            assert (await _vanta_jobb(client, utan.json()["jobs"][0]["job_id"]))["status"] == "completed"
            await asyncio.sleep(0.05)

        assert [s[1] for s in sedda] == [upplagg["id"], None, None]
        satta = [(await storage.get_prospect(DEFAULT_TENANT_ID, s[0]) or {}).get("produkt_id") for s in sedda]
        assert [str(p) if p else None for p in satta] == [golv["id"], golv["id"], None]
        assert sokningar[0].get("industries") == ["Fastighetsbolag"]


@pytest.mark.anyio
async def test_en_okand_arkiverad_eller_annans_produkt_startar_ingen_korning(live_llm, monkeypatch):
    startade: list = []

    async def _spion(*a, **k):
        startade.append(a)

    monkeypatch.setattr(leads_api, "_run_batch", _spion)
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        async with _client() as client:
            annan = await client.post("/api/keys", headers=MASTER, json={"tenant_name": f"Annan {uuid.uuid4().hex[:6]}"})
            annans = await client.post(
                "/api/leads/produkter", headers={"X-API-Key": annan.json()["api_key"]},
                json={"namn": "Deras", "nytta": "Deras nytta."},
            )
            assert annans.status_code == 201, annans.text
            borta = await produkter.skapa(storage, DEFAULT_TENANT_ID, namn=f"Borta {uuid.uuid4().hex[:5]}", nytta="x")
            await produkter.arkivera(storage, DEFAULT_TENANT_ID, borta["id"])
            for produkt_id in (str(uuid.uuid4()), annans.json()["id"], borta["id"]):
                svar = await client.post(
                    "/api/leads/runs/batch", headers=DEMO,
                    json={"limit": 1, "is_test": True, "overrides": {"industries": ["Bygg"]}, "produkt_id": produkt_id},
                )
                assert svar.status_code == 404, svar.text
                detalj = svar.json()["detail"]
                assert detalj["code"] == "produkt_saknas" and detalj["meddelande"] != detalj["message"]
            ogiltig = await client.post(
                "/api/leads/runs/batch", headers=DEMO, json={"limit": 1, "produkt_id": "inte-ett-id"}
            )
            assert ogiltig.status_code == 422
    assert startade == []


@pytest.mark.anyio
async def test_produktens_korningar_listas_per_kund():
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        async with _client() as client:
            nycklar = []
            for _ in range(2):
                ny = await client.post("/api/keys", headers=MASTER, json={"tenant_name": f"Körkund {uuid.uuid4().hex[:6]}"})
                nycklar.append({"X-API-Key": ny.json()["api_key"]})
            a, b = nycklar
            golv = (await client.post("/api/leads/produkter", headers=a, json={"namn": "Golv", "nytta": "x"})).json()
            tak = (await client.post("/api/leads/produkter", headers=a, json={"namn": "Tak", "nytta": "y"})).json()
            tid = next(p["tenant_id"] for p in storage.leads_produkter if p["id"] == golv["id"])
            for job_id, produkt_id in (("jobb-golv", golv["id"]), ("jobb-tak", tak["id"]), ("jobb-utan", None)):
                await storage.set_leads_job_status(
                    tid, job_id=f"{job_id}-{tid}", status="processing", scope="batch",
                    korning={"mal": 3, "produkt_id": produkt_id, "jobs": [], "tratt": []},
                )
            svar = await client.get(f"/api/leads/produkter/{golv['id']}/korningar", headers=a)
            assert svar.status_code == 200, svar.text
            assert [r["job_id"] for r in svar.json()["korningar"]] == [f"jobb-golv-{tid}"]
            assert svar.json()["korningar"][0]["korning"]["mal"] == 3
            # En annan kund ser varken produkten eller körningarna.
            assert (await client.get(f"/api/leads/produkter/{golv['id']}/korningar", headers=b)).status_code == 404
            assert (await client.get("/api/leads/produkter/inte-ett-id/korningar", headers=a)).status_code == 404


class _Jobb:
    async def create(self, **_kw):
        return str(uuid.uuid4())

    async def start(self, *_a, **_kw):
        return None


class _State:
    def __init__(self, storage):
        self.storage = storage
        self.jobs = _Jobb()
        self.leadsstrom = None


@pytest.mark.anyio
async def test_ett_utkast_utan_angiven_struktur_lamnar_valet_till_produkten(monkeypatch):
    """Granskningen av P6 (S1): `_lagg_prospektjobb` hade kvar standardvärdet "a".
    Inkorgsleadens automatiska utkast (email_pipeline/processor.py) anger ingen
    struktur och fick då ett UTTRYCKLIGT A, som går före produktens test och
    standardupplägg i upplagg.for_trad."""
    from app.storage.memory import MemoryStorage

    storage = MemoryStorage()
    tid = str(uuid.uuid4())
    storage.tenants[tid] = {"id": tid, "name": "Prov AB", "slug": f"prov-{tid[:8]}"}
    prospekt = await storage.create_prospect(tid, company_name="Exempelbolaget AB", contact_email="info@exempel.test")
    sedda: list = []

    async def _spion(_state, _job_id, _tenant, *, prospect_id, scope, overrides=None, is_test=False, batch_id=None, **kw):
        sedda.append(kw.get("struktur", "saknas"))

    async def _jobbstatus(*_a, **_kw):
        return None

    monkeypatch.setattr(leads_api, "_run_batch_prospect", _spion)
    monkeypatch.setattr(storage, "set_leads_job_status", _jobbstatus, raising=False)
    # Samma anrop som email_pipeline/processor.py gör för ett inkorgslead.
    await leads_api._lagg_prospektjobb(
        _State(storage), {"tenant_id": tid, "tenant_name": "Prov AB"}, [prospekt],
        scope="research_and_draft", overrides=None, is_test=False, limit=1,
    )
    await asyncio.sleep(0.05)
    assert sedda == [None]


def test_inga_standardvarden_valjer_a_at_produkten():
    """Granskningen av P6 (S1): samma standardvärde i barnjobbet, utkastkedjan
    och autopilotens start. None betyder att produkten avgör."""
    import inspect

    from app.agent.leads_research_v2 import run_outreach_draft_v2
    from app.leads import autopilot

    for fn in (leads_api._lagg_prospektjobb, leads_api._run_batch_prospect, run_outreach_draft_v2, autopilot._starta):
        assert inspect.signature(fn).parameters["struktur"].default is None, fn.__qualname__


@pytest.mark.anyio
async def test_korningen_bar_produktens_namn_till_listan(live_llm, monkeypatch):
    """Granskningen av P6 (S5): körningslistan visade produktens namn bara medan
    körningen stod som köad, ur webbläsarens lokala start. Motortillståndet bär
    nu namnet, så att det syns i Pågår och efter en omladdning."""

    async def _fyll_pa(*_a, **_kw):
        return None

    monkeypatch.setattr(leads_api, "_fyll_pa", _fyll_pa)
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        async with _client() as client:
            svar = await client.post("/api/keys", headers=MASTER, json={"tenant_name": f"Namn {uuid.uuid4().hex[:6]}"})
            kund, tid = {"X-API-Key": svar.json()["api_key"]}, svar.json()["tenant_id"]
            golv = await produkter.skapa(storage, tid, namn="Golvläggning", nytta="Nya golv.")
            job_id = await app.state.jobs.create(tenant_id=tid, status="queued")
            await leads_api._run_batch(app.state, {
                "kind": "batch", "job_id": job_id, "tenant_id": tid, "tenant_name": "Namn AB",
                "scope": "research_and_draft", "overrides": {"industries": ["Bygg"]}, "is_test": True, "limit": 2,
                "company_names": [], "struktur": None, "produkt_id": golv["id"],
            })
            rader = (await client.get("/api/leads/korningar", headers=kund)).json()["korningar"]
            under = (await client.get(f"/api/leads/produkter/{golv['id']}/korningar", headers=kund)).json()["korningar"]
    rad = next(r for r in rader if r["job_id"] == job_id)
    assert rad["korning"]["produkt_id"] == golv["id"] and rad["korning"]["produkt_namn"] == "Golvläggning"
    assert under[0]["korning"]["produkt_namn"] == "Golvläggning"
