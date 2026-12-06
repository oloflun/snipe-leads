"""Tillägg A punkt 5 och 9: en kund med tomt mejlval kan inte godkänna eller
köa ett utskick på någon väg, och kan det efter valet.

Vägarna: Godkänn och skicka (`/approve`), Skicka nu, konversationens svar,
körningens och kampanjens utskick (direkt och som jobb), sändaren (kön och
autopiloten) och köläggningen (agentens verktyg). På varje väg bär svaret
kravet `mejlval` med vägen till Inställningar › Mejl, och ingenting skrivs:
utkastet står kvar som det var.

Mot MemoryStorage och en påhittad sändare. Inget riktigt utskick.
"""

from __future__ import annotations

import uuid

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.api import beredskap as beredskap_api
from app.api import leads as leads_api
from app.api import leads_kampanjer, leads_konversationer
from app.leads import scheduler
from app.storage.memory import MemoryStorage
from tests.leads.test_scheduler import TENANT, WITHIN_WINDOW_UTC, _FakeSendProvider, _seed

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _uppsattning(monkeypatch, *, mejlval=None, autonomy="draft"):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "publik_bas_url", "https://snajp.test")
    storage, provider = MemoryStorage(), _FakeSendProvider()
    item_id, thread_id, message_id = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC, autonomy=autonomy)
    storage.send_queue[TENANT][-1]["status"] = "awaiting_review" if autonomy == "draft" else "queued"
    storage.tenants[TENANT].update({"slug": "kund-ab12cd34", "active": True, "kraver_avtal": False, "mejlval": mejlval})
    nyckel = f"snajp_live_{uuid.uuid4().hex}"
    await storage.create_api_key(TENANT, tenant_name="Testbolaget AB", raw_key=nyckel)
    riktig = scheduler.skicka_godkant
    monkeypatch.setattr(scheduler, "skicka_godkant", lambda *a, now, **k: riktig(*a, now=WITHIN_WINDOW_UTC, **k))
    monkeypatch.setattr("app.leads.send_provider.get_send_provider", lambda: provider)
    app = FastAPI()
    for router in (beredskap_api.router, leads_api.router, leads_kampanjer.router, leads_konversationer.router):
        app.include_router(router)
    app.state.storage = storage
    klient = AsyncClient(transport=ASGITransport(app=app), base_url="http://test", headers={"X-API-Key": nyckel})
    return storage, provider, klient, item_id, thread_id


def _ar_mejlvalskrav(krav: dict | None) -> bool:
    return bool(krav) and krav["nyckel"] == "mejlval" and krav["falt"] == "mejlval" and krav["atgard"]["sektion"] == "mejl"


async def test_tomt_mejlval_kan_inte_godkanna_pa_nagon_vag_och_kan_efter_valet(monkeypatch):
    storage, provider, klient, item_id, thread_id = await _uppsattning(monkeypatch)
    fore = dict(storage.send_queue[TENANT][-1])
    async with klient as k:
        # Beredskapen säger det före klicket.
        beredskap = (await k.get("/api/leads/beredskap", params={"ko": item_id})).json()
        assert beredskap["redo"] is False
        assert next(x for x in beredskap["krav"] if x["nyckel"] == "mejlval")["galler"] is True

        # Godkänn och skicka, Skicka nu.
        for vag in (f"/api/leads/queue/{item_id}/approve", f"/api/leads/queue/{item_id}/skicka-nu"):
            svar = (await k.post(vag)).json()
            assert svar["utfall"] == "blocked" and _ar_mejlvalskrav(svar["krav"]), (vag, svar)
            assert "Inställningar › Mejl" in svar["skal"]

        # Körningens och kampanjens utskick, direkt och som jobb: ett svar med kravet, inget jobb startas.
        for vag in (
            "/api/leads/korningar/batch-1/utkast/skicka",
            "/api/leads/kampanjer/11111111-1111-4111-8111-111111111111/skicka",
            "/api/leads/kampanjer/11111111-1111-4111-8111-111111111111/skicka-jobb",
        ):
            svar = await k.post(vag)
            assert svar.status_code == 409, (vag, svar.text)
            detalj = svar.json()["detail"]
            assert detalj["kod"] == "krav" and _ar_mejlvalskrav(detalj["krav"]), (vag, detalj)
            assert detalj["message"] and detalj["message_en"] and detalj["message"] != detalj["message_en"]

        # Ingenting skrevs och ingenting gick ut: utkastet står kvar som det var.
        assert storage.send_queue[TENANT][-1] == fore
        assert provider.sent == []

        # Efter valet går samma utkast ut.
        await storage.satt_mejlval(TENANT, "snajp_adress")
        from app.leads import avsandare

        rad = await avsandare.sakra_snajp_adress(storage, TENANT)
        await storage.andra_avsandare(TENANT, rad["id"], {"vidare_till": "vd@testbolaget.test"})
        efter = (await k.get("/api/leads/beredskap", params={"ko": item_id})).json()
        assert efter["redo"] is True
        skickat = (await k.post(f"/api/leads/queue/{item_id}/approve")).json()
    assert skickat["utfall"] == "sent" and skickat["krav"] is None, skickat
    assert len(provider.sent) == 1


async def test_korningens_jobb_startar_inte_med_tomt_mejlval(monkeypatch):
    storage, provider, klient, _item, _trad = await _uppsattning(monkeypatch)

    async def _finns(*_a, **_k):
        return {"job_id": "batch-1"}

    monkeypatch.setattr(storage, "get_leads_korning", _finns)
    async with klient as k:
        svar = await k.post("/api/leads/korningar/batch-1/utkast/skicka-jobb")
    assert svar.status_code == 409 and _ar_mejlvalskrav(svar.json()["detail"]["krav"])
    assert provider.sent == []


async def test_konversationens_svar_stoppas_med_kravet(monkeypatch):
    storage, provider, klient, item_id, thread_id = await _uppsattning(monkeypatch)
    prospekt = await storage.create_prospect(TENANT, company_name="Exempelbolaget AB", contact_email="info@example.se")
    storage.outreach_threads[TENANT][thread_id]["prospect_id"] = prospekt["id"]
    async with klient as k:
        svar = await k.post(f"/api/leads/konversationer/{thread_id}/utkast/skicka", json={})
    assert svar.status_code == 200, svar.text
    assert svar.json()["utfall"] == "blocked" and _ar_mejlvalskrav(svar.json()["krav"])
    assert provider.sent == []


async def test_sandaren_haller_en_koad_post_i_kon_och_slapper_den_efter_valet(monkeypatch):
    """Kön och autopiloten: en post som redan är köad går inte ut, byter inte
    status och tappar inget. När valet är gjort går den ut av sig själv."""
    storage, provider, klient, item_id, thread_id = await _uppsattning(monkeypatch, autonomy="first_contact")
    await klient.aclose()
    post = {"id": item_id, "thread_id": thread_id}
    utfall = await scheduler.process_due_item(storage, TENANT, post, provider, now=WITHIN_WINDOW_UTC)
    rad = storage.send_queue[TENANT][-1]
    assert utfall == "requeued" and rad["status"] == "queued" and provider.sent == []
    assert rad["gate_checks"]["send_guard_regel"] == "mejlval"
    assert rad["gate_checks"]["send_guard_skal"] and rad["gate_checks"]["send_guard_skal_en"]

    await storage.satt_mejlval(TENANT, "snajp_adress")
    from app.leads import avsandare

    snajp = await avsandare.sakra_snajp_adress(storage, TENANT)
    await storage.andra_avsandare(TENANT, snajp["id"], {"vidare_till": "vd@testbolaget.test"})
    assert await scheduler.process_due_item(storage, TENANT, post, provider, now=WITHIN_WINDOW_UTC) == "sent"
    assert len(provider.sent) == 1


async def test_ett_tidigare_godkannande_gar_inte_ut_utan_val(monkeypatch):
    """Ett utkast som godkänts tidigare och väntar på sändfönstret hålls också."""
    storage, provider, klient, item_id, thread_id = await _uppsattning(monkeypatch)
    await klient.aclose()
    godkant = {"approved_by": "human", "via": "granskningskön", "godkand_at": WITHIN_WINDOW_UTC.isoformat(), "godkand_i": "main"}
    storage.send_queue[TENANT][-1].update({"status": "queued", "gate_checks": godkant})
    utfall = await scheduler.process_due_item(
        storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider, now=WITHIN_WINDOW_UTC, godkant=godkant
    )
    rad = storage.send_queue[TENANT][-1]
    assert utfall == "requeued" and rad["status"] == "queued" and provider.sent == []
    assert rad["gate_checks"]["approved_by"] == "human", "Godkännandet tappas inte."


async def test_kolaggningen_lagger_utkastet_for_granskning_med_skalet(monkeypatch):
    """Agentens verktyg köar inget utskick utan mejlval: utkastet skrivs och väntar på en människa."""
    from app.agent.leads_tools import OutreachContext, _queue_outreach_draft_impl
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "send_queue_poll_seconds", 60)
    for mejlval, vantad in ((None, "awaiting_review"), ("snajp_adress", "queued")):
        storage = MemoryStorage()
        storage.tenants[TENANT] = {"id": TENANT, "slug": "kund-ab12cd34", "name": "Testbolaget AB", "mejlval": mejlval}
        storage.agent_settings[(TENANT, "leads")] = {"autonomy": "auto_send"}
        if mejlval:
            from app.leads import avsandare

            rad = await avsandare.sakra_snajp_adress(storage, TENANT)
            await storage.andra_avsandare(TENANT, rad["id"], {"vidare_till": "vd@testbolaget.test"})
        prospekt = await storage.create_prospect(TENANT, company_name="Exempelbolaget AB", contact_email="info@example.se")
        trad = await storage.ensure_outreach_thread(TENANT, prospect_id=prospekt["id"])
        ctx = OutreachContext(storage=storage, tenant_id=TENANT, thread_id=trad["id"], prospect_email="info@example.se")
        await _queue_outreach_draft_impl(
            ctx, subject="En idé till er", body="Hej! Vi hjälper er spara tid.", language_state="sv",
            humanizer_variant="snajp:humanizer-svenska",
        )
        post = storage.send_queue[TENANT][-1]
        assert post["status"] == vantad, (mejlval, post)
        if mejlval is None:
            assert "Inställningar › Mejl" in (post.get("gate_checks") or {}).get("held", "")


async def test_kravet_kommer_ur_anropets_beslut_inte_ur_postens_gamla_anteckning(monkeypatch):
    """Granskningen av P1: efter att kunden åtgärdat kravet svarade nästa Godkänn
    `blocked: Utkastet finns inte längre` med `krav: policylank` ur den gamla anteckningen."""
    storage, provider, klient, item_id, thread_id = await _uppsattning(monkeypatch, mejlval="snajp_adress")
    from app.leads import avsandare

    rad = await avsandare.sakra_snajp_adress(storage, TENANT)
    await storage.andra_avsandare(TENANT, rad["id"], {"vidare_till": "vd@testbolaget.test"})
    # En stoppad post med ett gammalt krav, vars utkast inte längre finns.
    storage.send_queue[TENANT][-1].update({
        "status": "blocked",
        "gate_checks": {"send_guard_regel": "2_avregistrering", "send_guard_orsak": "policylank"},
    })
    storage.outreach_messages[TENANT] = [m for m in storage.outreach_messages[TENANT] if m["thread_id"] != thread_id]
    async with klient as k:
        svar = (await k.post(f"/api/leads/queue/{item_id}/approve")).json()
    assert svar["utfall"] == "blocked" and "finns inte längre" in svar["skal"]
    assert svar["krav"] is None, "Kravet hör till ett äldre beslut och får inte följa med."
