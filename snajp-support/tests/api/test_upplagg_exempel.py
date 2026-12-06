"""Visa exempel (planen P6 steg 6): provutkastet för ett sparat upplägg.
Modellen är stubbad: utkastkedjan byts mot en funktion som svarar direkt.
Ingen köpost, inget meddelande och ingen tråd skapas. Kör i minne."""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient

from app.api import leads_produkter
from app.config import get_settings
from app.leads import upplaggsexempel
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


async def _kund(client) -> dict:
    svar = await client.post("/api/keys", headers=MASTER, json={"tenant_name": f"Exempelkund {uuid.uuid4().hex[:6]}"})
    assert svar.status_code == 201, svar.text
    return {"X-API-Key": svar.json()["api_key"]}


async def _upplagg(client, kund) -> tuple[dict, dict, str]:
    golv = (await client.post("/api/leads/produkter", headers=kund, json={"namn": "Golv", "nytta": "Nya golv."})).json()
    eget = (await client.post(
        f"/api/leads/produkter/{golv['id']}/upplagg", headers=kund,
        json={"namn": "Kort", "falt": {"langd": "kort", "avslut": "fraga"}},
    )).json()
    tid = next(p["tenant_id"] for p in app.state.storage.leads_produkter if p["id"] == golv["id"])
    return golv, eget, tid


async def _korning_med_research(
    storage, tid: str, monkeypatch, *, citat=("Vi lägger golv i hela Umeå.",), namn="Umeå Golv AB"
) -> dict:
    prospekt = await storage.create_prospect(
        tid, company_name=namn, contact_email=f"info@{uuid.uuid4().hex[:8]}.se"
    )
    await storage.set_leads_job_status(
        tid, job_id=f"korning-{uuid.uuid4().hex[:8]}", status="completed", scope="batch",
        korning={"mal": 1, "jobs": [{"job_id": "barn", "prospect_id": prospekt["id"]}], "tratt": []},
    )

    async def _sparad(_storage, _tid, prospect_id):
        if str(prospect_id) != str(prospekt["id"]):
            return None
        return {"company_summary": "Golvläggare i Umeå.", "citat": list(citat), "research_evidence": list(citat)}

    monkeypatch.setattr(upplaggsexempel.sparad_research, "las", _sparad)
    return prospekt


async def _vanta(client, kund, upplagg_id: str) -> dict:
    for _ in range(80):
        ex = (await client.get(f"/api/leads/upplagg/{upplagg_id}", headers=kund)).json()["exempel"]
        if ex and ex["status"] != "pagar":
            return ex
        await asyncio.sleep(0.05)
    raise AssertionError("provet blev aldrig klart")


@pytest.mark.anyio
async def test_provet_sparas_pa_upplagget_och_koar_ingenting(live_llm, monkeypatch):
    anrop: list[dict] = []
    slapp = asyncio.Event()

    async def _utkast(storage, tenant_id, **kw):
        anrop.append(kw)
        await slapp.wait()
        # För långt för ett kort upplägg och utan fråga sist: grinden ska säga det.
        return {"subject": "Nya golv", "body": "Hej,\n\n" + "Vi lägger nya golv på en dag. " * 30, "escalated": False}

    monkeypatch.setattr(leads_produkter, "_skriv_provutkast", _utkast)
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        async with _client() as client:
            kund = await _kund(client)
            golv, eget, tid = await _upplagg(client, kund)
            prospekt = await _korning_med_research(storage, tid, monkeypatch)
            fore = (len(storage.outreach_threads.get(tid, {})), len(storage.outreach_messages.get(tid, [])))

            svar = await client.post(f"/api/leads/upplagg/{eget['id']}/exempel", headers=kund)
            assert svar.status_code == 202, svar.text
            assert svar.json()["exempel"]["status"] == "pagar" and svar.json()["exempel"]["bolag"] == "Umeå Golv AB"
            # Förloppet står på upplägget medan provet skrivs, och ett till startar inte.
            pagar = (await client.get(f"/api/leads/upplagg/{eget['id']}", headers=kund)).json()["exempel"]
            assert pagar["status"] == "pagar" and pagar["startad_at"] and pagar["klar_at"] is None
            dubbel = await client.post(f"/api/leads/upplagg/{eget['id']}/exempel", headers=kund)
            assert dubbel.status_code == 409 and dubbel.json()["detail"]["code"] == "pagar"

            slapp.set()
            klart = await _vanta(client, kund, eget["id"])
            assert klart["status"] == "klar" and klart["amne"] == "Nya golv" and klart["text"].startswith("Hej,")
            assert klart["bolag"] == "Umeå Golv AB" and klart["klar_at"] and klart["fel"] is None
            koder = {f["kod"] for f in klart["fynd"]}
            assert {"for_langt", "slutar_utan_fraga"} <= koder, klart["fynd"]
            assert all(f["beskrivning"] for f in klart["fynd"])
            # Utfallet finns kvar i listan (efter en omladdning).
            lista = (await client.get(f"/api/leads/produkter/{golv['id']}/upplagg", headers=kund)).json()["upplagg"]
            assert next(u for u in lista if u["id"] == eget["id"])["exempel"]["status"] == "klar"

            # Kedjan fick det sparade upplägget, provläget och inget namn på mottagaren.
            (kw,) = anrop
            assert kw["struktur"] == eget["id"] and kw["torr_prospekt"] == str(prospekt["id"]) and kw["is_test"] is True
            assert kw["company_name"] == "Umeå Golv AB" and kw["offer_summary"] == "Golv: Nya golv."
            assert '"namn": null' in kw["research_summary"] and "Vi lägger golv i hela Umeå." in kw["research_summary"]
            # Ingen tråd, inget meddelande.
            assert (len(storage.outreach_threads.get(tid, {})), len(storage.outreach_messages.get(tid, []))) == fore


@pytest.mark.anyio
async def test_ett_fel_i_modellen_blir_fel_med_skal_och_ett_stoppat_utkast_sager_varfor(live_llm, monkeypatch):
    svar_nu: list = [RuntimeError("leverantören svarade 500 med nyckeln sk-hemlig")]

    async def _utkast(storage, tenant_id, **kw):
        nasta = svar_nu.pop(0)
        if isinstance(nasta, Exception):
            raise nasta
        return nasta

    monkeypatch.setattr(leads_produkter, "_skriv_provutkast", _utkast)
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        async with _client() as client:
            kund = await _kund(client)
            _, eget, tid = await _upplagg(client, kund)
            await _korning_med_research(storage, tid, monkeypatch)

            assert (await client.post(f"/api/leads/upplagg/{eget['id']}/exempel", headers=kund)).status_code == 202
            fel = await _vanta(client, kund, eget["id"])
            # En kod, aldrig felklassens namn (granskningen av P6, S4).
            assert fel["status"] == "fel" and fel["fel"] == "okant" and fel["text"] == ""
            # Felmeddelandet lämnas inte ut: det kan bära en nyckel.
            assert "sk-hemlig" not in str(fel)

            # Efter ett fel går provet att starta igen.
            svar_nu.append({"subject": "", "body": "", "escalated": True, "escalation_reason": "Playbooken producerade ingen brödtext."})
            assert (await client.post(f"/api/leads/upplagg/{eget['id']}/exempel", headers=kund)).status_code == 202
            stoppat = await _vanta(client, kund, eget["id"])
            assert stoppat["status"] == "klar" and stoppat["fynd"] == [{
                "kod": "stoppat", "beskrivning": "Playbooken producerade ingen brödtext.",
                "beskrivning_en": upplaggsexempel.FYND_EN["stoppat"],
            }]


@pytest.mark.anyio
async def test_utan_korning_med_research_isolering_och_sparrar(live_llm, monkeypatch):
    startade: list = []

    async def _utkast(storage, tenant_id, **kw):
        startade.append(kw)
        return {"subject": "x", "body": "y"}

    monkeypatch.setattr(leads_produkter, "_skriv_provutkast", _utkast)
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        async with _client() as client:
            kund, annan = await _kund(client), await _kund(client)
            golv, eget, tid = await _upplagg(client, kund)
            vag = f"/api/leads/upplagg/{eget['id']}/exempel"

            # Ingen körning än: 409 med text om att köra Iris först.
            tomt = await client.post(vag, headers=kund)
            assert tomt.status_code == 409 and tomt.json()["detail"]["code"] == "ingen_korning"
            assert tomt.json()["detail"]["meddelande"] != tomt.json()["detail"]["message"]
            # En körning vars bolag saknar citat räcker inte.
            await _korning_med_research(storage, tid, monkeypatch, citat=(), namn="Tunt Underlag AB")
            assert (await client.post(vag, headers=kund)).json()["detail"]["code"] == "ingen_korning"

            await _korning_med_research(storage, tid, monkeypatch)
            # En annan kund, demonyckeln och ett kundbesök startar inget.
            assert (await client.post(vag, headers=annan)).status_code == 404
            assert (await client.post("/api/leads/upplagg/inte-ett-id/exempel", headers=kund)).status_code == 404
            demo = await client.post(vag, headers=DEMO)
            assert demo.status_code == 403 and demo.json()["detail"]["code"] == "demo"
            besok = await client.post(f"{vag}?is_test=true", headers=kund)
            assert besok.status_code == 403 and besok.json()["detail"]["code"] == "kundbesok"
            # Ett arkiverat upplägg skrivs det inga prov för.
            arkiverat = (await client.post(
                f"/api/leads/produkter/{golv['id']}/upplagg", headers=kund, json={"namn": "Borta"}
            )).json()
            await client.delete(f"/api/leads/upplagg/{arkiverat['id']}", headers=kund)
            assert (await client.post(f"/api/leads/upplagg/{arkiverat['id']}/exempel", headers=kund)).status_code == 404
            await asyncio.sleep(0.05)
            assert startade == []
            assert (await client.get(f"/api/leads/upplagg/{eget['id']}", headers=kund)).json()["exempel"] is None


def test_ett_prov_som_statt_over_fem_minuter_ar_avbrutet():
    nu = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)
    farskt = {"status": "pagar", "startad_at": (nu - timedelta(minutes=4)).isoformat(), "bolag": "Bolag AB"}
    gammalt = {**farskt, "startad_at": (nu - timedelta(minutes=6)).isoformat()}
    assert upplaggsexempel.for_kunden(farskt, nu=nu)["status"] == "pagar"
    assert upplaggsexempel.pagar(farskt, nu=nu) is True
    assert upplaggsexempel.for_kunden(gammalt, nu=nu)["status"] == "avbrutet"
    assert upplaggsexempel.pagar(gammalt, nu=nu) is False
    # Utan starttid går det inte att veta: avbrutet, så att det går att starta om.
    assert upplaggsexempel.for_kunden({"status": "pagar"}, nu=nu)["status"] == "avbrutet"
    # Oläsbart är inget exempel, och fälten har alltid samma form.
    assert upplaggsexempel.for_kunden(None) is None and upplaggsexempel.for_kunden({"status": "skum"}) is None
    klar = upplaggsexempel.for_kunden({"status": "klar", "fynd": [{"kod": "for_langt"}, "skräp"]})
    assert klar["fynd"] == [{"kod": "for_langt", "beskrivning": "", "beskrivning_en": upplaggsexempel.FYND_EN["for_langt"]}] and klar["text"] == "" and klar["fel"] is None


@pytest.mark.anyio
async def test_andrade_falt_tommer_provet_och_ett_gammalt_prov_skriver_inte_over(live_llm, monkeypatch):
    slapp = asyncio.Event()

    async def _utkast(storage, tenant_id, **kw):
        await slapp.wait()
        return {"subject": "Gammalt", "body": "Hej,\n\nSkrivet i de gamla fälten?", "escalated": False}

    monkeypatch.setattr(leads_produkter, "_skriv_provutkast", _utkast)
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        async with _client() as client:
            kund = await _kund(client)
            _, eget, tid = await _upplagg(client, kund)
            await _korning_med_research(storage, tid, monkeypatch)
            vag = f"/api/leads/upplagg/{eget['id']}"
            assert (await client.post(f"{vag}/exempel", headers=kund)).status_code == 202

            # Samma fält igen tömmer inget; ett nytt val gör det.
            samma = await client.put(vag, headers=kund, json={"falt": eget["falt"]})
            assert samma.json()["exempel"]["status"] == "pagar"
            andrat = await client.put(vag, headers=kund, json={"falt": {**eget["falt"], "langd": "utforlig"}})
            assert andrat.status_code == 200 and andrat.json()["exempel"] is None

            slapp.set()
            for _ in range(20):
                await asyncio.sleep(0.02)
            assert (await client.get(vag, headers=kund)).json()["exempel"] is None
