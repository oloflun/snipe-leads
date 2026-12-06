"""Utskicksberedskapen (P1 Redo att skicka, app/leads/beredskap.py)."""

from __future__ import annotations

import pytest

from app.leads import beredskap as b
from app.leads.send_guard import BLOCKERA, GuardBeslut
from app.storage.memory import MemoryStorage

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _kund(storage: MemoryStorage, *, namn: str = "Exempelbolaget AB", slug: str = "kund-ab12cd34") -> str:
    tenant = await storage.create_tenant(slug=slug, name=namn)
    return tenant["id"]


def _krav(svar: dict, nyckel: str) -> dict:
    return next(k for k in svar["krav"] if k["nyckel"] == nyckel)


async def test_ny_kund_utan_policy_ar_redo_for_info_men_inte_for_en_person():
    storage = MemoryStorage()
    tid = await _kund(storage)
    svar = await b.utskicksberedskap(storage, tid)
    assert svar["redo"] is True
    policy = _krav(svar, "policylank")
    assert policy["uppfyllt"] is False and policy["stoppar"] == b.PERSONLIG
    assert policy["atgard"]["sektion"] == "foretaget" and policy["atgard"]["ankare"] == "kund-policy"
    assert policy["galler"] is None

    till_person = await b.utskicksberedskap(storage, tid, mottagare="anna.svensson@kund.test")
    assert _krav(till_person, "policylank")["galler"] is True
    till_info = await b.utskicksberedskap(storage, tid, mottagare="info@kund.test")
    assert _krav(till_info, "policylank")["galler"] is False


async def test_policylanken_i_kundregistret_uppfyller_kravet():
    storage = MemoryStorage()
    tid = await _kund(storage)
    await storage.upsert_customer_details(tid, {"policy_url": "https://kund.test/integritetspolicy"})
    svar = await b.utskicksberedskap(storage, tid, mottagare="anna@kund.test")
    policy = _krav(svar, "policylank")
    assert policy["uppfyllt"] is True and policy["stoppar"] is None and policy["galler"] is False
    assert "https://kund.test/integritetspolicy" in policy["lage"]["sv"]


async def test_tomt_foretagsnamn_stoppar_alla():
    storage = MemoryStorage()
    tid = await _kund(storage)
    storage.tenants[tid]["name"] = "  "
    svar = await b.utskicksberedskap(storage, tid, mottagare="info@kund.test")
    namn = _krav(svar, "foretagsnamn")
    assert namn["uppfyllt"] is False and namn["stoppar"] == b.ALLA and namn["galler"] is True
    assert svar["redo"] is False


@pytest.mark.parametrize("platshallare", ["Ny kund", "kim@exempel.test workspace", "Kim Exempel workspace", "Mitt workspace workspace"])
async def test_platshallarnamn_ar_ouppfyllt_men_stoppar_inte(platshallare):
    storage = MemoryStorage()
    tid = await _kund(storage, namn=platshallare)
    svar = await b.utskicksberedskap(storage, tid)
    namn = _krav(svar, "foretagsnamn")
    assert namn["uppfyllt"] is False and namn["stoppar"] is None
    # Utan mottagare är `galler` None på varje krav, också det här.
    assert namn["galler"] is None
    assert svar["redo"] is True
    till = await b.utskicksberedskap(storage, tid, mottagare="info@kund.test")
    assert _krav(till, "foretagsnamn")["galler"] is False


@pytest.mark.parametrize("riktigt", ["Nordic Workspace", "Malmö Workspace AB", "Workspace", "NY KUND", "Ny Kund AB", "Coworkspace", "Nordic WORKSPACE"])
async def test_ett_riktigt_bolagsnamn_ar_ingen_platshallare(riktigt):
    """Granskningen 2026-12-05: "Nordic Workspace" räknades som platshållare.
    Bara uppstartens egna standardnamn räknas: "Ny kund" och "<kontot> workspace"."""
    storage = MemoryStorage()
    tid = await _kund(storage, namn=riktigt)
    assert b.ar_platshallarnamn(riktigt) is False
    namn = _krav(await b.utskicksberedskap(storage, tid), "foretagsnamn")
    assert namn["uppfyllt"] is True and riktigt in namn["lage"]["sv"]


async def test_ett_namn_kunden_sjalv_sparat_ar_aldrig_platshallare():
    """Kunden som heter "Nordic workspace" och har sparat det själv får inte höra att namnet är fel."""
    storage = MemoryStorage()
    tid = await _kund(storage, namn="Kim Exempel workspace")
    assert _krav(await b.utskicksberedskap(storage, tid), "foretagsnamn")["uppfyllt"] is False
    await storage.spara_kunduppgifter(tid, foretagsnamn="Nordic workspace")
    namn = _krav(await b.utskicksberedskap(storage, tid), "foretagsnamn")
    assert namn["uppfyllt"] is True and "Nordic workspace" in namn["lage"]["sv"]


async def test_testlaget_stoppar_alla():
    storage = MemoryStorage()
    tid = await _kund(storage, slug="testkund-ab12cd34")
    svar = await b.utskicksberedskap(storage, tid, mottagare="info@kund.test")
    test = _krav(svar, "testlage")
    assert test["stoppar"] == b.ALLA and test["galler"] is True and svar["redo"] is False
    # En vanlig kund får inget testlägeskrav alls.
    vanlig = await _kund(storage, slug="kund-00000001")
    assert all(k["nyckel"] != "testlage" for k in (await b.utskicksberedskap(storage, vanlig))["krav"])


async def test_tomt_mejlval_stoppar_alla_och_pekar_pa_mejlsidan():
    """Tillägg A: utan gjort mejlval går inget utskick, och kravet säger var valet görs."""
    storage = MemoryStorage()
    tid = await _kund(storage)
    storage.tenants[tid]["mejlval"] = None
    svar = await b.utskicksberedskap(storage, tid, mottagare="info@kund.test")
    val = _krav(svar, "mejlval")
    assert val["uppfyllt"] is False and val["stoppar"] == b.ALLA and val["galler"] is True and svar["redo"] is False
    assert val["atgard"]["sektion"] == "mejl" and val["atgardas_av"] == "agare" and val["falt"] == "mejlval"
    # Avsändaren och svarsvägen bestäms av valet: de stoppar inte en gång till.
    assert _krav(svar, "avsandare")["stoppar"] is None and _krav(svar, "svarsvag")["stoppar"] is None

    await storage.satt_mejlval(tid, "snajp_adress")
    svar = await b.utskicksberedskap(storage, tid)
    assert _krav(svar, "mejlval")["uppfyllt"] is True and "Snajp-adress" in _krav(svar, "mejlval")["lage"]["sv"]


async def test_avsandare_saknas_stoppar_alla_och_faller_aldrig_pa_plattformens_adress(monkeypatch):
    """Utan avsändardomän finns ingen Snajp-adress: kravet stoppar, inget annat tar över."""
    from app.config import get_settings

    monkeypatch.setenv("SNAJP_AVSANDARDOMAN", "")
    monkeypatch.setenv("SMTP_FROM", "plattformen@plattform.test")
    get_settings.cache_clear()
    storage = MemoryStorage()
    tid = await _kund(storage)
    storage.tenants[tid]["mejlval"] = "egen_doman"
    svar = await b.utskicksberedskap(storage, tid, mottagare="info@kund.test")
    avs = _krav(svar, "avsandare")
    assert avs["uppfyllt"] is False and avs["stoppar"] == b.ALLA and avs["galler"] is True and svar["redo"] is False
    assert "Avsändare saknas" in avs["lage"]["sv"] and "plattform.test" not in str(svar)
    assert avs["atgard"]["sektion"] == "mejl"


async def test_snajp_adress_utan_svarsvag_stoppar_pa_svarsvagen():
    storage = MemoryStorage()
    tid = await _kund(storage)
    storage.tenants[tid]["mejlval"] = "snajp_adress"
    svar = await b.utskicksberedskap(storage, tid)
    assert _krav(svar, "avsandare")["uppfyllt"] is True and "@utskick.test" in _krav(svar, "avsandare")["lage"]["sv"]
    svarsvag = _krav(svar, "svarsvag")
    assert svarsvag["uppfyllt"] is False and svarsvag["stoppar"] == b.ALLA and svar["redo"] is False

    rad = next(r for r in await storage.list_avsandare(tid) if r["slag"] == "snajp")
    await storage.andra_avsandare(tid, rad["id"], {"vidare_till": "vd@kund.test"})
    svar = await b.utskicksberedskap(storage, tid)
    svarsvag = _krav(svar, "svarsvag")
    # Svaren går till vidare-adressen men syns inte i Snajp: en rekommendation, inget stopp.
    assert svarsvag["uppfyllt"] is False and svarsvag["stoppar"] is None and svar["redo"] is True
    assert "vd@kund.test" in svarsvag["lage"]["sv"] and "syns inte i Snajp" in svarsvag["lage"]["sv"]


async def test_egen_doman_och_inkorg_beskrivs_som_de_ar():
    storage = MemoryStorage()
    tid = await _kund(storage)
    storage.tenants[tid]["mejlval"] = "egen_doman"
    storage._sending_domains = {tid: {"status": "pending", "from_local_part": "hej", "sending_domain": "kund.test", "reply_to": None}}
    await storage.upsert_mailbox(tid, provider="imap", address="salj@kund.test", syfte="leads")
    svar = await b.utskicksberedskap(storage, tid)
    avs = _krav(svar, "avsandare")
    # Tillägg A punkt 4: tills domänen är kontrollerad går mejlen från Snajp-adressen, och det sägs.
    assert avs["uppfyllt"] is True and "@utskick.test" in avs["lage"]["sv"] and "inte klar än" in avs["lage"]["sv"]

    storage._sending_domains[tid]["status"] = "verified"
    svar = await b.utskicksberedskap(storage, tid)
    assert _krav(svar, "avsandare")["uppfyllt"] is True and "hej@kund.test" in _krav(svar, "avsandare")["lage"]["sv"]
    assert "inte klar än" not in _krav(svar, "avsandare")["lage"]["sv"]
    assert _krav(svar, "svarsvag")["uppfyllt"] is True and "salj@kund.test" in _krav(svar, "svarsvag")["lage"]["sv"]
    assert svar["redo"] is True


async def test_signaturen_och_autopiloten():
    storage = MemoryStorage()
    tid = await _kund(storage)
    svar = await b.utskicksberedskap(storage, tid)
    assert _krav(svar, "signatur")["uppfyllt"] is False and _krav(svar, "signatur")["stoppar"] is None
    assert _krav(svar, "autopilot")["slag"] == b.INFO_SLAG and _krav(svar, "autopilot")["uppfyllt"] is False
    await storage.set_agent_settings(
        tid, agent_type="leads",
        settings={"signatur": {"namn": "Kim Exempel"}, "automation": {"autopilot": {"pa": True, "leads_per_dag": 5}}},
    )
    svar = await b.utskicksberedskap(storage, tid)
    assert _krav(svar, "signatur")["uppfyllt"] is True
    assert _krav(svar, "autopilot")["uppfyllt"] is True


async def test_kasprs_policykrav_visas_bara_nar_brytaren_ar_pa():
    """P12 (spår D) vid sammanslagningen: kaspr.BEREDSKAPSKRAV står i KRAV och
    visas bara för en kund vars brytare är på. Det stoppar aldrig ett utskick."""
    from app.leads.sources import kaspr

    assert b.KRAV["policy_kontaktleverantor"] == b.Kravdata(**kaspr.BEREDSKAPSKRAV)
    storage = MemoryStorage()
    tid = await _kund(storage)
    svar = await b.utskicksberedskap(storage, tid)
    assert "policy_kontaktleverantor" not in {k["nyckel"] for k in svar["krav"]}
    # Ett värde som inte är exakt True slår inte på något, som i kaspr.saknas.
    await storage.satt_agent_installning(tid, agent_type="leads", nyckel=kaspr.BRYTARE, varde="true")
    assert "policy_kontaktleverantor" not in {k["nyckel"] for k in (await b.utskicksberedskap(storage, tid))["krav"]}

    await storage.satt_agent_installning(tid, agent_type="leads", nyckel=kaspr.BRYTARE, varde=True)
    fore = await b.utskicksberedskap(storage, tid, mottagare="anna@kund.test")
    krav = _krav(fore, "policy_kontaktleverantor")
    assert krav["uppfyllt"] is False and krav["stoppar"] is None and krav["galler"] is False
    assert krav["atgard"]["sektion"] == "foretaget" and krav["falt"] == "policy_url"
    assert krav["lage"]["sv"] != krav["lage"]["en"]
    await storage.satt_agent_installning(tid, agent_type="leads", nyckel=kaspr.POLICYKRAV, varde=True)
    efter = await b.utskicksberedskap(storage, tid)
    assert _krav(efter, "policy_kontaktleverantor")["uppfyllt"] is True
    assert efter["redo"] == fore["redo"]


async def test_varje_krav_har_text_pa_bada_sprak():
    storage = MemoryStorage()
    tid = await _kund(storage, slug="testkund-0000abcd")
    from app.leads.sources import kaspr

    await storage.satt_agent_installning(tid, agent_type="leads", nyckel=kaspr.BRYTARE, varde=True)
    for krav in (await b.utskicksberedskap(storage, tid))["krav"]:
        for falt in ("rubrik", "lage"):
            assert krav[falt]["sv"] and krav[falt]["en"] and krav[falt]["sv"] != krav[falt]["en"]
            assert "—" not in krav[falt]["sv"] + krav[falt]["en"]


def test_sparr_krav_slar_upp_kravet_ur_grindarna():
    assert b.krav_ur_grindar({"send_guard_regel": "2_avregistrering", "send_guard_orsak": "policylank"}).krav == "policylank"
    assert b.krav_ur_grindar({"send_guard_regel": "1_avsandaridentifikation", "send_guard_orsak": "foretagsnamn"}).falt == "foretagsnamn"
    assert b.krav_ur_grindar({"send_guard_regel": "3_suppression"}) is None
    assert b.krav_ur_grindar(None) is None
    assert GuardBeslut(BLOCKERA, "x", "y").orsak is None


async def test_api_svarar_med_kundens_krav():
    import uuid

    from fastapi import FastAPI
    from httpx import ASGITransport, AsyncClient

    from app.api import beredskap as api

    app = FastAPI()
    app.include_router(api.router)
    app.state.storage = storage = MemoryStorage()
    tenant = await storage.create_tenant(slug="kund-ab12cd34", name="Exempelbolaget AB", kraver_avtal=False)
    tid = tenant["id"]
    nyckel = f"snajp_live_{uuid.uuid4().hex}"
    await storage.create_api_key(tid, tenant_name=tenant["name"], raw_key=nyckel)
    from datetime import datetime, timezone

    prospekt = await storage.create_prospect(tid, company_name="Mottagaren AB", contact_email="anna.svensson@kund.test")
    trad = await storage.ensure_outreach_thread(tid, prospect_id=prospekt["id"])
    ko = await storage.queue_outreach_message(
        tid, thread_id=trad["id"], body="Hej Anna", subject="Hej",
        humanizer_variant="snajp:humanizer-svenska", scheduled_at=datetime.now(timezone.utc),
    )
    ko_id = ko["queue_item"]["id"]
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", headers={"X-API-Key": nyckel}) as klient:
        utan = await klient.get("/api/leads/beredskap")
        med = await klient.get("/api/leads/beredskap", params={"ko": ko_id})
        okand = await klient.get("/api/leads/beredskap", params={"ko": "finns-inte"})
        utan_nyckel = await AsyncClient(transport=ASGITransport(app=app), base_url="http://test").get("/api/leads/beredskap")
    assert utan.status_code == 200 and utan.json()["redo"] is True
    assert _krav(utan.json(), "policylank")["galler"] is None
    assert _krav(med.json(), "policylank")["galler"] is True
    assert _krav(okand.json(), "policylank")["galler"] is None
    assert utan_nyckel.status_code in (401, 403)
