"""P4 steg 1: ett stoppat utskick vars skäl beror på kundens uppgifter når Snajp.

Ett plattformsärende per kund, krav och svenskt dygn (`app/leads/stoppat_utskick.py`).
Fler stopp samma dygn räknar upp det öppna ärendet med en intern händelse.
Ärendet bär kravet och sidan där kunden åtgärdar det, aldrig mottagaren, ämnet,
mejltexten eller leadet. Kunden ser det inte bland sina egna ärenden.

Mot MemoryStorage och en påhittad sändare. Inget riktigt utskick.
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from app.leads import scheduler, stoppat_utskick
from tests.leads.test_mejlval_sparr import _uppsattning
from tests.leads.test_scheduler import TENANT, WITHIN_WINDOW_UTC

pytestmark = pytest.mark.anyio

WS = "11111111-2222-4333-8444-555555555555"


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _med_arbetsyta(monkeypatch, **k):
    storage, provider, klient, item_id, thread_id = await _uppsattning(monkeypatch, **k)
    await klient.aclose()
    storage.__dict__.setdefault("_crm_arbetsytor", {})[TENANT] = WS
    return storage, provider, item_id, thread_id


async def _arenden(storage) -> list[dict]:
    return await storage.list_plattformsarenden(rapportor_user_id=stoppat_utskick.STOPPRAPPORTOR)


async def test_ett_stopp_med_krav_blir_ett_arende_utan_mottagare_eller_text(monkeypatch):
    storage, provider, item_id, thread_id = await _med_arbetsyta(monkeypatch, autonomy="first_contact")
    trad = await storage.get_outreach_thread(TENANT, thread_id)
    meddelande = await storage.get_pending_outreach_message(TENANT, thread_id)

    utfall = await scheduler.process_due_item(
        storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider, now=WITHIN_WINDOW_UTC
    )

    assert utfall == "requeued" and provider.sent == []
    arenden = await _arenden(storage)
    assert len(arenden) == 1
    arende = await storage.hamta_plattformsarende(arenden[0]["id"])
    assert arende["kund_workspace_id"] == WS and arende["kund_tenant_slug"] == "kund-ab12cd34"
    assert arende["vy"] == stoppat_utskick.VY and arende["kalla"] == "system"
    assert "mejlval" in arende["gjorde"] and arende["sida"] == "/dashboard/installningar/mejl"
    hela = str(arende)
    for hemligt in (trad.get("prospect_email"), meddelande.get("subject"), meddelande.get("body"), thread_id, item_id):
        if hemligt:
            assert str(hemligt) not in hela, hemligt


async def test_samma_kopost_raknar_inte_upp_arendet_varje_varv(monkeypatch):
    storage, provider, item_id, thread_id = await _med_arbetsyta(monkeypatch, autonomy="first_contact")
    post = {"id": item_id, "thread_id": thread_id}
    for minut in range(5):
        await scheduler.process_due_item(storage, TENANT, post, provider, now=WITHIN_WINDOW_UTC + timedelta(minutes=minut))
    arenden = await _arenden(storage)
    assert len(arenden) == 1
    arende = await storage.hamta_plattformsarende(arenden[0]["id"])
    assert [h["typ"] for h in arende["handelser"]] == ["skapad"]
    assert storage.send_queue[TENANT][-1]["gate_checks"]["stopp_anmalt"].endswith(":mejlval")


async def test_nasta_dygn_blir_ett_nytt_arende(monkeypatch):
    storage, provider, item_id, thread_id = await _med_arbetsyta(monkeypatch, autonomy="first_contact")
    post = {"id": item_id, "thread_id": thread_id}
    await scheduler.process_due_item(storage, TENANT, post, provider, now=WITHIN_WINDOW_UTC)
    await scheduler.process_due_item(storage, TENANT, post, provider, now=WITHIN_WINDOW_UTC + timedelta(days=1))
    assert len(await _arenden(storage)) == 2


async def test_andra_stoppet_samma_dygn_raknar_upp_samma_arende(monkeypatch):
    storage, _provider, _item, _trad = await _med_arbetsyta(monkeypatch)
    await stoppat_utskick.anmal(storage, TENANT, "mejlval", None, now=WITHIN_WINDOW_UTC)
    await stoppat_utskick.anmal(storage, TENANT, "mejlval", None, now=WITHIN_WINDOW_UTC + timedelta(hours=1))
    arenden = await _arenden(storage)
    assert len(arenden) == 1
    arende = await storage.hamta_plattformsarende(arenden[0]["id"])
    assert [h["typ"] for h in arende["handelser"]] == ["skapad", "stoppat_utskick"]
    assert all(h["synlig_for_kund"] is False for h in arende["handelser"])


async def test_ett_annat_krav_ger_ett_eget_arende(monkeypatch):
    storage, _provider, _item, _trad = await _med_arbetsyta(monkeypatch)
    await stoppat_utskick.anmal(storage, TENANT, "mejlval", None, now=WITHIN_WINDOW_UTC)
    await stoppat_utskick.anmal(storage, TENANT, "2_avregistrering", "policylank", now=WITHIN_WINDOW_UTC)
    assert len(await _arenden(storage)) == 2


@pytest.mark.parametrize(("regel", "orsak"), [("3_suppression", None), ("5_volymtak", None), ("takt", None), ("okand", "x")])
async def test_ett_stopp_utan_krav_blir_inget_arende(monkeypatch, regel, orsak):
    storage, _provider, _item, _trad = await _med_arbetsyta(monkeypatch)
    assert await stoppat_utskick.anmal(storage, TENANT, regel, orsak, now=WITHIN_WINDOW_UTC) is None
    assert await _arenden(storage) == []


async def test_godkann_och_skicka_som_stoppas_anmaler_ocksa(monkeypatch):
    from app.leads.scheduler import skicka_godkant

    storage, provider, item_id, _trad = await _med_arbetsyta(monkeypatch)
    svar = await skicka_godkant(storage, TENANT, item_id, provider, now=WITHIN_WINDOW_UTC)
    assert svar[0] == "blocked" and provider.sent == []
    assert len(await _arenden(storage)) == 1


async def test_utan_arbetsyta_loggas_en_plattformshandelse_och_inget_kastas(monkeypatch):
    storage, _provider, _item, _trad = await _med_arbetsyta(monkeypatch)
    storage._crm_arbetsytor.pop(TENANT)
    handelser: list[str] = []

    async def _logga(**k):
        handelser.append(k["message"])

    monkeypatch.setattr(storage, "log_platform_event", _logga)
    assert await stoppat_utskick.anmal(storage, TENANT, "mejlval", None, now=WITHIN_WINDOW_UTC) is None
    assert await _arenden(storage) == [] and handelser and "mejlval" in handelser[0]


async def test_lagringen_som_faller_faller_aldrig_sandaren(monkeypatch):
    storage, provider, item_id, thread_id = await _med_arbetsyta(monkeypatch, autonomy="first_contact")

    async def _trasig(*_a, **_k):
        raise RuntimeError("databasen svarar inte")

    monkeypatch.setattr(storage, "hitta_oppet_plattformsarende", _trasig)
    utfall = await scheduler.process_due_item(
        storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider, now=WITHIN_WINDOW_UTC
    )
    assert utfall == "requeued"


async def test_kunden_ser_inte_arendet_bland_sina_egna(monkeypatch):
    storage, _provider, _item, _trad = await _med_arbetsyta(monkeypatch)
    await stoppat_utskick.anmal(storage, TENANT, "mejlval", None, now=WITHIN_WINDOW_UTC)
    # Kundens lista är rapportörens egna ärenden (api/plattformsarenden.py:lista_arenden).
    assert await storage.list_plattformsarenden(rapportor_user_id=WS) == []
    from app.api.plattformsarenden import adminvy

    arende = await storage.hamta_plattformsarende((await _arenden(storage))[0]["id"])
    assert adminvy(arende)["stoppat_utskick"] is True and adminvy(arende)["demoforfragan"] is False


async def test_adminen_stanger_ett_stoppat_utskick_utan_meddelande_till_kund():
    """Kunden ser inte ärendet, så inget meddelande krävs och händelsen är intern
    (som en demoförfrågan, admin_plattformsarenden.byt_status)."""
    from httpx import ASGITransport, AsyncClient

    from app.api.schemas import PlattformsarendeRequest
    from app.config import get_settings
    from app.main import app

    master = {"X-API-Key": get_settings().snajp_master_api_key}
    async with app.router.lifespan_context(app):
        falt = PlattformsarendeRequest(
            rapportor_user_id=stoppat_utskick.STOPPRAPPORTOR, rapportor_namn=stoppat_utskick.STOPPRAPPORTOR_NAMN,
            kund_workspace_id=WS, kund_tenant_slug="kund-ab12cd34", vy=stoppat_utskick.VY, roll="system",
            sida="/dashboard/installningar/mejl", gjorde="Utskicken stoppas av kravet mejlval (2026-12-06).",
            hande="Ett utskick hos kunden stoppades.",
        ).model_dump()
        arende = await app.state.storage.skapa_plattformsarende(falt, aktor="system", synlig_for_kund=False)
        async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test") as c:
            svar = await c.post(f"/api/admin/plattformsarenden/{arende['id']}/status", json={"status": "stangd"}, headers=master)
    assert svar.status_code == 200, svar.text
    kropp = svar.json()
    assert kropp["status"] == "stangd" and kropp["stoppat_utskick"] is True
    sista = kropp["handelser"][-1]
    assert sista["synlig_for_kund"] is False and "Kunden ser inte ärendet" in sista["meddelande"]
