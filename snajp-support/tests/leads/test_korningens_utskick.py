"""Översikten per körning (Anton 2026-12-04): kontaktade, uppföljningar, svar och bokade möten
(planen 2026-12-04, del G punkt 8)."""

from datetime import datetime, timedelta, timezone

import pytest

from app.storage.memory import MemoryStorage

TENANT = "00000000-0000-4000-a000-000000000001"
NU = datetime(2026, 12, 4, 9, 0, tzinfo=timezone.utc)


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _lead(storage, namn: str, *, skickade: int, svar: str | None = None, autosvar: bool = False) -> str:
    p = await storage.create_prospect(TENANT, company_name=namn, contact_email=f"info@{namn.lower()}.se")
    t = await storage.ensure_outreach_thread(TENANT, prospect_id=p["id"])
    for i in range(skickade):
        koat = await storage.queue_outreach_message(
            TENANT, thread_id=t["id"], body="x", subject="s", humanizer_variant="v", scheduled_at=NU,
        )
        await storage.mark_outreach_message_sent(TENANT, koat["message"]["id"], NU - timedelta(days=10 - i))
    if svar:
        inkommet = await storage.record_inbound_reply(TENANT, thread_id=t["id"], body=svar)
        if autosvar:
            await storage.markera_autosvar(TENANT, thread_id=t["id"], message_id=inkommet["id"])
    return p["id"]


@pytest.mark.anyio
async def test_kontaktade_uppfoljningar_och_svar():
    storage = MemoryStorage()
    ids = [
        await _lead(storage, "Ett", skickade=1),
        await _lead(storage, "Tva", skickade=3, svar="Låter bra."),
        await _lead(storage, "Tre", skickade=2, svar="Out of office", autosvar=True),
        await _lead(storage, "Fyra", skickade=0),
    ]
    annan = await _lead(storage, "Utanfor", skickade=4, svar="Ja!")
    assert annan not in ids
    # Bokade möten: ett bekräftat möte räknas, ett som förhandlas inte, och ett lead räknas en gång.
    tva = ids[1]
    trad = (await storage.ensure_outreach_thread(TENANT, prospect_id=tva))["id"]
    tid = {"start_at": NU + timedelta(days=2), "slut_at": NU + timedelta(days=2, minutes=30), "bekraftat_genom": "manuell"}
    await storage.skapa_mote(TENANT, prospect_id=tva, thread_id=trad, lage="bekraftad", falt=tid)
    await storage.skapa_mote(TENANT, prospect_id=tva, thread_id=None, lage="genomford", falt=tid)
    await storage.skapa_mote(TENANT, prospect_id=ids[0], thread_id=None, lage="forhandlas")
    await storage.skapa_mote(TENANT, prospect_id=annan, thread_id=None, lage="bekraftad", falt=tid)
    assert await storage.utskick_for_prospekt(TENANT, ids) == {
        "kontaktade": 3, "uppfoljningar": 3, "svar": 1, "moten": 1,
    }
    assert await storage.utskick_for_prospekt(TENANT, []) == {
        "kontaktade": 0, "uppfoljningar": 0, "svar": 0, "moten": 0,
    }
