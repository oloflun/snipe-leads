"""Mötet som post i lagringen (migration 179, planen 2026-12-04 del E steg 2).

Minneslagret speglar check-villkoren och det delvis unika indexet; paritet
med Postgres prövas av INV-STORE-001 (signaturerna) och värdemängderna bor i
base.py (kontrollera_mote), som båda lagringarna anropar."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.leads import moten
from app.storage.memory import MemoryStorage

pytestmark = pytest.mark.anyio

T = "tenant-moten"
START = datetime(2026, 12, 8, 9, 30, tzinfo=timezone.utc)


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _lead(storage: MemoryStorage) -> tuple[str, str]:
    storage.tenants[T] = {"id": T, "name": "Prov AB"}
    prospekt = await storage.create_prospect(T, company_name="Låtsas AB", contact_email="info@latsas.se")
    trad = await storage.ensure_outreach_thread(T, prospect_id=prospekt["id"])
    return prospekt["id"], trad["id"]


async def test_ett_aktivt_mote_per_trad_och_tider_i_forhandlingen():
    storage = MemoryStorage()
    pid, tid = await _lead(storage)
    mote = await storage.skapa_mote(
        T, prospect_id=pid, thread_id=tid,
        falt={"deltagare_epost": " Sara@Latsas.se ", "deltagare_namn": "Sara Prov", "inbjuden_av": "kunden"},
    )
    assert mote["lage"] == "forhandlas" and mote["deltagare_epost"] == "sara@latsas.se"
    # Ett andra möte i samma tråd ger det befintliga, inte ett nytt.
    igen = await storage.skapa_mote(T, prospect_id=pid, thread_id=tid)
    assert igen["id"] == mote["id"] and len(storage.lead_moten) == 1

    forslag = await storage.skapa_motestid(
        T, mote_id=mote["id"], riktning="prospektet", start_at=START, slut_at=START + timedelta(hours=2),
        slag="fonster", uttryck="imorgon förmiddag mellan 09:30 och 12:00",
    )
    await storage.satt_motestid_lage(T, forslag["id"], lage="vald")
    [rad] = await storage.list_motestider(T, mote["id"])
    assert rad["lage"] == "vald" and rad["slag"] == "fonster"

    bekraftad = await storage.uppdatera_mote(
        T, mote["id"],
        falt={"lage": "bekraftad", "start_at": START, "slut_at": START + timedelta(minutes=30),
              "bekraftat_genom": "fonster"},
    )
    assert bekraftad["lage"] == "bekraftad"
    assert (await storage.aktivt_mote(T, tid))["id"] == mote["id"]
    assert [m["id"] for m in await storage.list_moten(T, fran=START - timedelta(days=1))] == [mote["id"]]


async def test_checkvillkoren_speglas():
    storage = MemoryStorage()
    pid, tid = await _lead(storage)
    with pytest.raises(ValueError):
        await storage.skapa_mote(T, prospect_id=pid, thread_id=tid, lage="bokad")
    with pytest.raises(ValueError):
        # Ett bekräftat möte har en tid och ett sätt.
        await storage.skapa_mote(T, prospect_id=pid, thread_id=tid, lage="bekraftad")
    with pytest.raises(ValueError):
        await storage.skapa_mote(T, prospect_id=pid, thread_id=tid, falt={"okant": 1})
    mote = await storage.skapa_mote(T, prospect_id=pid, thread_id=tid)
    with pytest.raises(ValueError):
        await storage.uppdatera_mote(T, mote["id"], falt={"lage": "bekraftad", "start_at": START})
    with pytest.raises(ValueError):
        await storage.skapa_motestid(
            T, mote_id=mote["id"], riktning="vi", start_at=START, slut_at=START, slag="exakt"
        )


async def test_avbokat_mote_slapper_traden_for_ett_nytt():
    storage = MemoryStorage()
    pid, tid = await _lead(storage)
    forsta = await storage.skapa_mote(T, prospect_id=pid, thread_id=tid)
    await storage.uppdatera_mote(T, forsta["id"], falt={"lage": "avbokad"})
    andra = await storage.skapa_mote(T, prospect_id=pid, thread_id=tid)
    assert andra["id"] != forsta["id"]


async def test_motet_raderas_med_prospektet():
    storage = MemoryStorage()
    pid, tid = await _lead(storage)
    mote = await storage.skapa_mote(T, prospect_id=pid, thread_id=tid)
    await storage.skapa_motestid(
        T, mote_id=mote["id"], riktning="vi", start_at=START, slut_at=START + timedelta(minutes=30), slag="exakt"
    )
    await storage.radera_prospekt(T, [pid])
    assert storage.lead_moten == [] and storage.lead_mote_tider == []


async def test_utkastets_motesdata_sparas_bredvid_texten():
    storage = MemoryStorage()
    pid, tid = await _lead(storage)
    rad = (await storage.queue_outreach_message(
        T, thread_id=tid, subject="Re: möte", body="Hej", humanizer_variant="x", scheduled_at=START
    ))["message"]
    await storage.satt_mote_data(T, rad["id"], data={"bekrafta": {"start": START.isoformat()}})
    [m] = [m for m in await storage.list_outreach_messages(T, tid) if m["id"] == rad["id"]]
    assert m["mote_data"]["bekrafta"]["start"] == START.isoformat()


def test_mötesinställningarna_har_standard_och_tal_bort_ogiltigt():
    assert moten.normalisera(None) == moten.STANDARD_INSTALLNINGAR
    val = moten.normalisera(
        {"tidszon": "Mars/Olympus", "langd_minuter": 7, "dagar": [0, 9, 2], "fran": "17:00", "till": "08:00",
         "form": "fax"}
    )
    assert val["tidszon"] == "Europe/Stockholm"
    assert val["langd_minuter"] == 30
    assert val["dagar"] == [0, 2]
    assert (val["fran"], val["till"]) == ("09:00", "16:00")
    assert val["form"] == "teams"
    assert moten.installningar_ur({"moten": {"langd_minuter": 45}})["langd_minuter"] == 45
