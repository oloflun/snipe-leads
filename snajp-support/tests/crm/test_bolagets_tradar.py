"""Bolagets trådar och möten (planen 2026-12-04, del I steg 3 och 4): vägarna bakom
helsidans flikar Mejl och Möten. Matchade som tidslinjen, och bara det som gått ut
eller kommit in."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest

from app.leads import moten

from .conftest import ORGNR_A, ORGNR_B

V1 = "/api/crm/v1"
APPNYCKEL = "snajp_live_appens_egen_nyckel_tradar"
pytestmark = pytest.mark.anyio


async def _lead_med_trad(storage, tenant_id: str, namn: str, orgnr: str, *, svar: bool = True) -> tuple[dict, dict]:
    p = await storage.create_prospect(tenant_id, company_name=namn, contact_email=f"vd@{orgnr[:3]}.se", contact_name="Bo Ek")
    await storage.update_prospect(tenant_id, p["id"], orgnr=orgnr)
    trad = await storage.ensure_outreach_thread(tenant_id, prospect_id=p["id"])
    ut = await storage.queue_outreach_message(tenant_id, thread_id=trad["id"], subject="Förslag om växeln", body="Hej Bo",
                                              humanizer_variant="a", scheduled_at=None)
    await storage.mark_outreach_message_sent(tenant_id, ut["message"]["id"], "2026-11-20T09:00:00+00:00")
    if svar:
        await storage.record_inbound_reply(tenant_id, thread_id=trad["id"], body="Gärna ett möte.")
    return p, await storage.get_outreach_thread(tenant_id, trad["id"])


async def test_bolagets_tradar_och_moten(buddy, storage):
    await storage.create_api_key(buddy.id, tenant_name="Buddy", raw_key=APPNYCKEL)
    async with buddy.klient() as k:
        bolag = (await k.post(f"{V1}/companies", json={"name": "Bygg AB", "org_number": ORGNR_A})).json()
        await k.post(f"{V1}/people", json={"first_name": "Anna", "email": "anna@bygg.se", "company_id": bolag["id"]})
    p, trad = await _lead_med_trad(storage, buddy.id, "Byggarna AB", ORGNR_A)
    # Ett annat bolags lead, och ett lead med bara ett osänt utkast: ingen av dem är bolagets tråd.
    await _lead_med_trad(storage, buddy.id, "Annat AB", ORGNR_B)
    kund = await storage.find_or_create_customer(buddy.id, email="anna@bygg.se", phone=None, name="Anna")
    arende = await storage.create_ticket(buddy.id, customer_id=kund["id"], subject="Fakturan", category="faktura", channel="email")
    await storage.create_ticket(buddy.id, customer_id=kund["id"], subject="Prov", category="ovrigt", channel="email", is_test=True)

    start = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=2)
    with patch("app.notifications.kundnotis.skicka_kundnotis", new=AsyncMock(return_value=1)), \
         patch("app.leads.crm_synk.synka_prospekt", new=AsyncMock()):
        mote = await moten.bekrafta_manuellt(storage, buddy.id, thread=trad, start=start)

    async with buddy.klient(APPNYCKEL) as k:
        tradar = (await k.get(f"{V1}/companies/{bolag['id']}/threads")).json()["data"]
        motena = (await k.get(f"{V1}/companies/{bolag['id']}/meetings")).json()["data"]
    # Ärendet och konversationen, inte testärendet och inte det andra bolagets lead; senast först.
    assert sorted((t["kind"], t["id"]) for t in tradar) == sorted([("ticket", arende["id"]), ("conversation", trad["id"])])
    assert [t["last_at"] for t in tradar] == sorted((t["last_at"] for t in tradar), reverse=True)
    konv = next(t for t in tradar if t["kind"] == "conversation")
    assert konv["subject"] == "Förslag om växeln" and konv["messages"] == 2 and konv["lead_id"] == p["id"]
    ((m),) = motena
    assert m["id"] == mote["id"] and m["status"] == "confirmed" and m["conversation_id"] == trad["id"]
    assert m["participant_name"] == "Bo Ek" and "vd@" not in json.dumps(m)
    # Mötet knöt bolaget och affären (del I steg 1): affären står på mötet.
    assert m["deal_id"] == mote["crm_affar_id"]

    # En integrations nyckel får veta att trådarna och mötet finns, men varken ämnet eller namnet.
    async with buddy.klient() as k:
        tradar = (await k.get(f"{V1}/companies/{bolag['id']}/threads")).json()["data"]
        motena = (await k.get(f"{V1}/companies/{bolag['id']}/meetings")).json()["data"]
    assert all(t["subject"] is None for t in tradar) and motena[0]["participant_name"] is None


async def test_ett_annat_bolag_och_en_annan_kund_ser_ingenting(buddy, annan, storage):
    async with buddy.klient() as k:
        tomt = (await k.post(f"{V1}/companies", json={"name": "Tomt AB", "org_number": ORGNR_B})).json()
        assert (await k.get(f"{V1}/companies/{tomt['id']}/threads")).json()["data"] == []
        assert (await k.get(f"{V1}/companies/{tomt['id']}/meetings")).json()["data"] == []
    async with annan.klient() as k:
        assert (await k.get(f"{V1}/companies/{tomt['id']}/threads")).status_code == 404


async def test_senast_hos_kunderna_pa_oversikten(buddy, storage):
    """Del I steg 5: Översiktens panel säger vad som senast hänt hos bolagen, ur tidslinjen. Ett svar till
    Iris ändrar inte bolagets post, men står först när det är det senaste."""
    await storage.create_api_key(buddy.id, tenant_name="Buddy", raw_key=APPNYCKEL)
    async with buddy.klient() as k:
        bygg = (await k.post(f"{V1}/companies", json={"name": "Bygg AB", "org_number": ORGNR_A})).json()
        annat = (await k.post(f"{V1}/companies", json={"name": "Annat AB", "org_number": ORGNR_B})).json()
    p, trad = await _lead_med_trad(storage, buddy.id, "Byggarna AB", ORGNR_A, svar=False)
    # Bolaget knyts till leadet som när ett möte bekräftas (del I steg 1).
    from app.crm import lagring

    await lagring.uppdatera_post(storage, buddy.id, "bolag", bygg["id"], {"prospect_id": p["id"]})
    await storage.record_inbound_reply(buddy.id, thread_id=trad["id"], body="Gärna ett möte.")

    async with buddy.klient(APPNYCKEL) as k:
        oversikt = (await k.get("/api/crm/oversikt")).json()
    rader = oversikt["senast_hos_kunderna"]
    assert {r["company"]["id"] for r in rader} == {bygg["id"], annat["id"]}
    forsta = rader[0]
    assert forsta["company"] == {"id": bygg["id"], "name": "Bygg AB", "relation": forsta["company"]["relation"]}
    assert forsta["entry"]["type"] == "reply_received" and forsta["entry"]["origin"] == "iris"
    assert rader[1]["entry"]["type"] == "record_created"
    # Webbplatsbedömningen följer aldrig med.
    assert "webbrevision" not in json.dumps(oversikt) and "webbniva" not in json.dumps(oversikt)
