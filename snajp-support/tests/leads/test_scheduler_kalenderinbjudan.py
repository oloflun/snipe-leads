"""Bekräftelsen med inbjudan från värdens kalender (planen 2026-12-04, del F steg 7).

Schemaläggaren skapar händelsen FÖRE mejlet och skickar bekräftelsen bara när
inbjudan gått. Stoppas inbjudan (spärr, ingen koppling, kalendern svarar inte)
väntar mejlet på en människa med skälet, och ingen kalenderfil bifogas när
inbjudan går från kalendern."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import AsyncMock

import pytest

from app.kalender import utskick as kalenderutskick
from app.leads.scheduler import godkannande, process_due_item
from app.storage.memory import MemoryStorage

from .test_scheduler import TENANT, WITHIN_WINDOW_UTC, _godkand_post, _meddelande, _seed

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


class _Provider:
    def __init__(self):
        self.sent: list[dict] = []

    async def send(self, *, to: str, subject: str, body: str, bilagor=None) -> None:
        self.sent.append({"to": to, "bilagor": bilagor})


async def _med_bokat_mote(storage: MemoryStorage) -> tuple[str, str, str]:
    item_id, thread_id, message_id = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC)
    lead = await storage.create_prospect(TENANT, company_name="Exempel AB", contact_email="info@example.se")
    storage.outreach_threads[TENANT][thread_id]["prospect_id"] = lead["id"]
    start = WITHIN_WINDOW_UTC + timedelta(days=2)
    mote = await storage.skapa_mote(TENANT, prospect_id=lead["id"], thread_id=thread_id,
                                    falt={"deltagare_epost": "info@example.se"})
    await storage.uppdatera_mote(TENANT, mote["id"], falt={
        "lage": "bekraftad", "start_at": start, "slut_at": start + timedelta(minutes=30), "bekraftat_genom": "exakt_tid"})
    _meddelande(storage, message_id)["mote_data"] = {"mote_id": mote["id"], "kalender": True, "inbjudan": "kalender"}
    return item_id, thread_id, mote["id"]


async def test_stoppad_inbjudan_haller_bekraftelsen(monkeypatch):
    storage = MemoryStorage()
    item_id, thread_id, _ = await _med_bokat_mote(storage)
    monkeypatch.setattr(kalenderutskick, "fore_bekraftelse", AsyncMock(return_value=kalenderutskick._nej("3_suppression")))
    provider = _Provider()
    post = _godkand_post(storage, item_id, godkand_at=WITHIN_WINDOW_UTC)
    utfall = await process_due_item(storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider,
                                    now=WITHIN_WINDOW_UTC, godkant=godkannande(post))
    assert utfall == "awaiting_review" and provider.sent == []
    rad = next(i for i in storage.send_queue[TENANT] if i["id"] == item_id)
    assert rad["gate_checks"]["send_guard_regel"] == "3_suppression"
    assert rad["gate_checks"]["send_guard_skal_en"]


async def test_lyckad_inbjudan_skickar_bekraftelsen_utan_kalenderfil(monkeypatch):
    storage = MemoryStorage()
    item_id, thread_id, mote_id = await _med_bokat_mote(storage)
    inbjudan = kalenderutskick.Inbjudan(ok=True, mote_id=mote_id, leverantor="pahittad", extern_id="h1",
                                        lank="https://mote.exempel.test/h1", vard_user_id="u1")
    monkeypatch.setattr(kalenderutskick, "fore_bekraftelse", AsyncMock(return_value=inbjudan))
    provider = _Provider()
    post = _godkand_post(storage, item_id, godkand_at=WITHIN_WINDOW_UTC)
    utfall = await process_due_item(storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider,
                                    now=WITHIN_WINDOW_UTC, godkant=godkannande(post))
    assert utfall == "sent"
    assert provider.sent[0]["bilagor"] is None
    mote = await storage.get_mote(TENANT, mote_id)
    assert mote["lage"] == "inbjuden" and mote["extern_id"] == "h1" and mote["plats"] == "https://mote.exempel.test/h1"
