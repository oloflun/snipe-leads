"""Ett bekräftat möte gör leadet till ett bolag (planen 2026-12-04, del I steg 1 och 2).

Med tillägget: bolaget (hittat eller skapat), kontakten och den som svarade som
personer, en affär i steget Möte bokat, mötet knutet till bolag och affär, och
händelsen meeting.booked utan personuppgifter. En gång, hur många gånger det än
körs. Utan tillägget: ingenting i CRM:et. Bytet till Möte når kundens eget CRM
också när systemet gör det.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest

from app.crm import fran_lead, lagring, tillgang, webhooks
from app.leads import moten

from .conftest import ORGNR_A

pytestmark = pytest.mark.anyio

START = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=3)


@pytest.fixture(autouse=True)
def _rent():
    webhooks.nollstall()
    yield
    webhooks.nollstall()


async def _lead(storage, tenant_id: str, *, origin: str | None = None, svarsadress: str | None = None) -> tuple[dict, dict]:
    p = await storage.create_prospect(tenant_id, company_name="Byggarna i Umeå AB", contact_email="vd@byggarna.se",
                                      contact_name="Bo Ek", **({"origin": origin} if origin else {}))
    await storage.update_prospect(tenant_id, p["id"], orgnr=ORGNR_A)
    # Det som aldrig ska följa med: telefonnumret (kan komma ur registret) och webbplatsbedömningen.
    rad = next(x for x in storage.prospects[tenant_id] if x["id"] == p["id"])
    rad.update(contact_role="VD", contact_phone="+46701112233", webbrevision={"betyg": 2, "brister": ["hemlig brist"]}, webbniva="akut",
               website="https://www.byggarna.se")
    trad = await storage.ensure_outreach_thread(tenant_id, prospect_id=p["id"])
    if svarsadress:
        storage.outreach_threads[tenant_id][trad["id"]].update(svarsadress=svarsadress, svarsnamn="Sara Prov")
    return p, await storage.get_outreach_thread(tenant_id, trad["id"])


async def _bekrafta(storage, tenant_id: str, trad: dict, start: datetime = START) -> dict:
    with patch("app.notifications.kundnotis.skicka_kundnotis", new=AsyncMock(return_value=1)), \
         patch("app.leads.crm_synk.synka_prospekt", new=AsyncMock()) as synk:
        mote = await moten.bekrafta_manuellt(storage, tenant_id, thread=trad, start=start)
    mote["_synk"] = synk
    return mote


def _rader(storage, tabell: str, tenant_id: str) -> list[dict]:
    return [r for r in lagring._minne(storage, tabell).values() if r["tenant_id"] == tenant_id and not r.get("raderad_at")]


async def test_motet_ger_bolag_personer_och_affar_en_gang(buddy, annan, storage):
    await lagring._in(storage, buddy.id, "crm_webhooks", {"url": "https://mottagare.test/h", "handelser": ["meeting.booked"],
                                                          "hemlighet": "x"})
    p, trad = await _lead(storage, buddy.id, svarsadress="sara@byggarna.se")
    mote = await _bekrafta(storage, buddy.id, trad)

    (bolag,) = _rader(storage, "crm_bolag", buddy.id)
    assert bolag["namn"] == "Byggarna i Umeå AB" and bolag["prospect_id"] == p["id"] and bolag["relation"] == "prospekt"
    assert bolag["kalla"] == "iris" and not bolag.get("telefon")
    personer = {r["epost"]: r for r in _rader(storage, "crm_personer", buddy.id)}
    assert set(personer) == {"vd@byggarna.se", "sara@byggarna.se"}
    assert personer["vd@byggarna.se"]["kalla_typ"] == "bolagets_webbplats"
    assert personer["sara@byggarna.se"]["kalla_typ"] == "svar_pa_mejl"
    assert not any(r.get("telefon") or r.get("mobil") for r in personer.values())
    (affar,) = _rader(storage, "crm_affarer", buddy.id)
    steg = {s["id"]: s["namn"] for s in _rader(storage, "crm_affarssteg", buddy.id)}
    assert steg[affar["steg_id"]] == "Möte bokat" and affar["bolag_id"] == bolag["id"]
    assert mote["crm_bolag_id"] == bolag["id"] and mote["crm_affar_id"] == affar["id"]
    # Webbplatsbedömningen följer aldrig med, i någon post.
    allt = json.dumps([*_rader(storage, "crm_bolag", buddy.id), *personer.values(), affar], default=str)
    assert "hemlig brist" not in allt and "webbrevision" not in allt and "akut" not in allt

    # Händelsen till webhooken: id, tid och form, aldrig deltagaren.
    (leverans,) = _rader(storage, "crm_webhook_leveranser", buddy.id)
    assert leverans["handelsetyp"] == "meeting.booked"
    data = leverans["kropp"]["data"]
    assert data["company_id"] == bolag["id"] and data["deal_id"] == affar["id"] and data["lead_id"] == p["id"]
    assert "Sara" not in json.dumps(data) and "sara@" not in json.dumps(data) and data["rescheduled"] is False

    # En gång till (en ombokning bekräftas på nytt): samma bolag, samma personer, samma affär.
    trad = await storage.get_outreach_thread(buddy.id, trad["id"])
    igen = await _bekrafta(storage, buddy.id, trad, START + timedelta(days=1))
    assert len(_rader(storage, "crm_bolag", buddy.id)) == 1
    assert len(_rader(storage, "crm_personer", buddy.id)) == 2
    assert len(_rader(storage, "crm_affarer", buddy.id)) == 1
    assert igen["crm_bolag_id"] == bolag["id"] and igen["crm_affar_id"] == affar["id"]
    assert [r["kropp"]["data"]["rescheduled"] for r in _rader(storage, "crm_webhook_leveranser", buddy.id)] == [False, True]
    # Den andra kunden får ingenting.
    assert _rader(storage, "crm_bolag", annan.id) == []


async def test_befintligt_bolag_andras_inte_och_en_oppen_affar_aterbrukas(buddy, storage):
    async with buddy.klient() as k:
        bolag = (await k.post("/api/crm/v1/companies", json={"name": "Byggarna AB", "org_number": ORGNR_A, "relation": "customer"})).json()
        oppen = (await k.post("/api/crm/v1/deals", json={"name": "Ramavtal", "company_id": bolag["id"]})).json()
    _, trad = await _lead(storage, buddy.id)
    mote = await _bekrafta(storage, buddy.id, trad)
    (rad,) = _rader(storage, "crm_bolag", buddy.id)
    assert rad["namn"] == "Byggarna AB" and rad["relation"] == "kund"
    assert mote["crm_bolag_id"] == bolag["id"] and mote["crm_affar_id"] == oppen["id"]
    assert len(_rader(storage, "crm_affarer", buddy.id)) == 1


async def test_ringlistans_lead_tar_inte_med_kontakten(buddy, storage):
    _, trad = await _lead(storage, buddy.id, origin="ring")
    await _bekrafta(storage, buddy.id, trad)
    assert len(_rader(storage, "crm_bolag", buddy.id)) == 1
    # Kontakten kan vara registrets VD: den följer inte med. Deltagaren är samma adress.
    assert _rader(storage, "crm_personer", buddy.id) == []


async def test_utan_tillagget_hander_ingenting_i_crm(buddy, storage):
    storage._crm_tillgang[buddy.id] = {"addons": [], "trial_slut": None}
    tillgang.nollstall()
    _, trad = await _lead(storage, buddy.id)
    mote = await _bekrafta(storage, buddy.id, trad)
    assert mote["lage"] == "bekraftad" and mote["crm_bolag_id"] is None
    assert _rader(storage, "crm_bolag", buddy.id) == [] and _rader(storage, "crm_affarer", buddy.id) == []


async def test_systemets_byte_till_mote_nar_kundens_crm(buddy, storage):
    p, trad = await _lead(storage, buddy.id)
    with patch("app.notifications.kundnotis.skicka_kundnotis", new=AsyncMock(return_value=1)), \
         patch("app.leads.crm_synk.synka_prospekt", new=AsyncMock()) as synk:
        await moten.bekrafta_manuellt(storage, buddy.id, thread=trad, start=START)
        import asyncio

        await asyncio.sleep(0)
    (anrop,) = synk.await_args_list
    assert anrop.args[2]["id"] == p["id"] and anrop.kwargs == {"handelse": "status", "text": "meeting"}


async def test_ett_fel_i_crm_faller_aldrig_bekraftelsen(buddy, storage):
    _, trad = await _lead(storage, buddy.id)
    with patch.object(fran_lead, "_bolag", side_effect=RuntimeError("trasigt")):
        mote = await _bekrafta(storage, buddy.id, trad)
    assert mote["lage"] == "bekraftad" and mote["crm_bolag_id"] is None
