"""Flytta till main (plan del E, migration 085, INV-DATA-003): den enda vägen
från development till main är ett HMAC-signerat paket som mottagaren vägrar i
en spegel. Avsändarsidan ligger bakom masternyckeln; mottagarsidan bakom
signaturen."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app.api import admin_flytt
from app.config import DEFAULT_TENANT_ID, get_settings
from app.main import app

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("FLYTT_NYCKEL", "test-flyttnyckel-inte-riktig-0000")
    get_settings.cache_clear()
    with TestClient(app) as test_client:
        yield test_client
    get_settings.cache_clear()


def _master(client: TestClient) -> dict[str, str]:
    return {"X-API-Key": get_settings().snajp_master_api_key}


def _demo(client: TestClient) -> dict[str, str]:
    return {"X-API-Key": get_settings().snajp_demo_api_key}


def _slug(client) -> str:
    rad = client.get("/api/admin/tenants", headers=_master(client)).json()
    tenants = rad["tenants"] if isinstance(rad, dict) else rad
    return next(t["slug"] for t in tenants if t["id"] == DEFAULT_TENANT_ID)


def test_avsandarsidan_ar_bara_for_masternyckeln(client):
    assert client.get("/api/admin/flytt/status").status_code == 401
    assert client.get("/api/admin/flytt/status", headers=_demo(client)).status_code == 403
    svar = client.get("/api/admin/flytt/status", headers=_master(client))
    assert svar.status_code == 200
    assert svar.json()["spegel"] is None  # minneslagret är ingen spegel
    assert svar.json()["nyckel_konfigurerad"] is True


def test_status_visar_synkens_utfall_och_alder(client, monkeypatch):
    """Runbookens steg 11: panelen får senaste försök, utfall och antal ur
    spegeln, plus åldern sedan senaste lyckade synk och om den är försenad."""
    from datetime import datetime, timedelta, timezone

    nu = datetime.now(timezone.utc)
    spegel = {
        "environment": "development", "seeded_at": None, "lage": "envags",
        "synkad_at": (nu - timedelta(minutes=95)).isoformat(),
        "senaste_forsok_at": (nu - timedelta(minutes=4)).isoformat(),
        "senaste_utfall": "avbruten: development-databasens markör säger inte 'development'.",
        "senaste_antal": {},
    }

    async def _spegel():
        return spegel

    monkeypatch.setattr(app.state.storage, "spegel_info", _spegel, raising=False)
    svar = client.get("/api/admin/flytt/status", headers=_master(client)).json()
    assert svar["spegel"]["senaste_utfall"] == spegel["senaste_utfall"]
    assert svar["spegel"]["senaste_forsok_at"] == spegel["senaste_forsok_at"]
    assert svar["spegel"]["senaste_antal"] == {}
    assert svar["synk_alder_min"] in (95, 96)
    assert svar["synk_forsenad"] is True

    spegel["synkad_at"] = (nu - timedelta(minutes=8)).isoformat()
    spegel["senaste_utfall"] = "ok"
    svar = client.get("/api/admin/flytt/status", headers=_master(client)).json()
    assert svar["synk_alder_min"] in (8, 9) and svar["synk_forsenad"] is False


def test_status_utan_spegel_har_okand_alder(client):
    svar = client.get("/api/admin/flytt/status", headers=_master(client)).json()
    assert svar["synk_alder_min"] is None and svar["synk_forsenad"] is False


def test_importera_vagrar_utan_och_med_fel_signatur(client):
    paket = {"version": 1, "fran": "development", "tenant_id": DEFAULT_TENANT_ID, "tenant_slug": "x", "typ": "mejl", "poster": []}
    kropp = json.dumps(paket, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    assert client.post("/api/admin/flytt/importera", content=kropp, headers={"Content-Type": "application/json"}).status_code == 403
    assert client.post(
        "/api/admin/flytt/importera", content=kropp,
        headers={"Content-Type": "application/json", admin_flytt.SIGNATURHUVUD: "0" * 64},
    ).status_code == 403


def test_importera_vagrar_i_en_spegel(client, monkeypatch):
    async def _spegel():
        return {"environment": "development", "seeded_at": None}

    monkeypatch.setattr(app.state.storage, "spegel_info", _spegel, raising=False)
    paket = {"version": 1, "fran": "development", "tenant_id": DEFAULT_TENANT_ID, "tenant_slug": "x", "typ": "mejl", "poster": []}
    kropp = json.dumps(paket, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    sig = admin_flytt.signera(paket, get_settings().flytt_nyckel)
    svar = client.post(
        "/api/admin/flytt/importera", content=kropp,
        headers={"Content-Type": "application/json", admin_flytt.SIGNATURHUVUD: sig},
    )
    assert svar.status_code == 409


async def test_paket_och_import_hela_vagen(client):
    """Mejl: paketet byggs av avsändarsidan, signeras, och importeras
    idempotent — andra gången är kvittot 'redan flyttad'."""
    storage = app.state.storage
    e = await storage.save_email(
        DEFAULT_TENANT_ID, provider="imap", provider_message_id="flytt-1", from_email="kund@exempel.se",
        from_name="Kund", subject="Fråga om garanti", body_text="Hej, gäller garantin?", is_test=True,
    )
    await storage.update_email(DEFAULT_TENANT_ID, e["id"], klass="support", klass_kalla="standard")
    slug = _slug(client)
    svar = client.post("/api/admin/flytt/paket", headers=_master(client), json={"slug": slug, "typ": "mejl", "ids": [e["id"]]})
    assert svar.status_code == 200, svar.text
    paket, signatur = svar.json()["paket"], svar.json()["signatur"]
    assert paket["poster"][0]["provider_message_id"] == "flytt-1" and paket["poster"][0]["klass"] == "support"
    assert signatur == admin_flytt.signera(paket, get_settings().flytt_nyckel)

    # Mottagaren: samma lager → mejlet finns redan → redan flyttad (idempotent).
    kropp = json.dumps(paket, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    ut = client.post("/api/admin/flytt/importera", content=kropp,
                     headers={"Content-Type": "application/json", admin_flytt.SIGNATURHUVUD: signatur})
    assert ut.status_code == 200, ut.text
    assert ut.json()["rader"][0]["resultat"] == "redan_flyttad"

    # Ett nytt provider_message_id importeras på riktigt, med klass och beslutslogg.
    paket["poster"][0]["provider_message_id"] = "flytt-2"
    kropp = json.dumps(paket, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    sig = admin_flytt.signera(paket, get_settings().flytt_nyckel)
    ut = client.post("/api/admin/flytt/importera", content=kropp,
                     headers={"Content-Type": "application/json", admin_flytt.SIGNATURHUVUD: sig})
    assert ut.status_code == 200 and ut.json()["importerade"] == 1
    ny = await storage.get_email(DEFAULT_TENANT_ID, ut.json()["rader"][0]["id"])
    assert ny["klass"] == "support"
    assert any(d.get("event") == "importerad" for d in ny.get("decisions") or [])


async def test_korning_importeras_med_prospekt(client):
    storage = app.state.storage
    p = await storage.create_prospect(DEFAULT_TENANT_ID, company_name="Flyttbolaget AB", contact_name="Test Testsson",
                                      contact_email="vd@flyttbolaget.se", origin="test", profil={"contact_phone": "070-1"})
    k = {"mal": 1, "levererade": 1, "undersokta": 1, "pagaende": 0, "klar": True, "jobs": [{"job_id": "j1", "prospect_id": p["id"], "company_name": "Flyttbolaget AB"}], "tratt": []}
    await storage.set_leads_job_status(DEFAULT_TENANT_ID, job_id="batch-flytt", status="completed", scope="batch", korning=k, is_test=True)
    slug = _slug(client)
    svar = client.post("/api/admin/flytt/paket", headers=_master(client), json={"slug": slug, "typ": "korning", "ids": ["batch-flytt"]})
    assert svar.status_code == 200, svar.text
    paket = svar.json()["paket"]
    assert paket["poster"][0]["prospekt"][0]["contact_phone"] == "070-1"

    # Importera som en NY körning (annat job_id) i samma lager: prospektet finns → återanvänds, raden skrivs.
    paket["poster"][0]["korning"]["job_id"] = "batch-flytt-2"
    paket["poster"][0]["ref_id"] = "batch-flytt-2"
    kropp = json.dumps(paket, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    sig = admin_flytt.signera(paket, get_settings().flytt_nyckel)
    ut = client.post("/api/admin/flytt/importera", content=kropp,
                     headers={"Content-Type": "application/json", admin_flytt.SIGNATURHUVUD: sig})
    assert ut.status_code == 200, ut.text
    assert ut.json()["rader"][0] == {"ref_id": "batch-flytt-2", "resultat": "importerad", "prospekt": 0, "utkast": 0}
    rad = await storage.get_leads_korning(DEFAULT_TENANT_ID, "batch-flytt-2")
    assert rad and rad["korning"]["importerad_fran"] == "development"


def test_skicka_utan_mal_ger_503(client):
    slug = _slug(client)
    svar = client.post("/api/admin/flytt/skicka", headers=_master(client), json={"slug": slug, "typ": "mejl", "ids": ["x"]})
    assert svar.status_code == 503


@pytest.mark.anyio
async def test_bedomningen_foljer_med_till_main(client):
    """2026-10-05: create_prospect tar bara grundfälten, så nivå, poäng,
    motivering och webbrevision föll bort och leadet landade obedömt i main."""
    storage = app.state.storage
    p = await storage.create_prospect(DEFAULT_TENANT_ID, company_name="Bedömda Bolaget AB", origin="iris")
    await storage.spara_bedomning(DEFAULT_TENANT_ID, p["id"], bedomning={
        "niva": "A", "score_total": 91, "motivering": "Gammal sajt i målområdet.",
        "score_breakdown": [{"nyckel": "k1", "utfall": "träff"}], "webbrevision": {"modernitet": 3},
    })
    k = {"mal": 1, "levererade": 1, "undersokta": 1, "pagaende": 0, "klar": True,
         "jobs": [{"job_id": "j9", "prospect_id": p["id"]}], "tratt": []}
    await storage.set_leads_job_status(DEFAULT_TENANT_ID, job_id="batch-bed", status="completed", scope="batch", korning=k, is_test=True)
    paket = client.post("/api/admin/flytt/paket", headers=_master(client),
                        json={"slug": _slug(client), "typ": "korning", "ids": ["batch-bed"]}).json()["paket"]
    # Mottagaren: samma lager, så byt namn och job_id för att få en ny rad.
    paket["poster"][0]["korning"]["job_id"] = paket["poster"][0]["ref_id"] = "batch-bed-2"
    paket["poster"][0]["prospekt"][0]["company_name"] = "Bedömda Bolaget Main AB"
    kropp = json.dumps(paket, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    ut = client.post("/api/admin/flytt/importera", content=kropp, headers={
        "Content-Type": "application/json", admin_flytt.SIGNATURHUVUD: admin_flytt.signera(paket, get_settings().flytt_nyckel)})
    assert ut.status_code == 200 and ut.json()["rader"][0]["prospekt"] == 1, ut.text
    ny = next(x for x in await storage.list_prospects(DEFAULT_TENANT_ID, limit=500) if x["company_name"] == "Bedömda Bolaget Main AB")
    assert (ny["niva"], ny["score_total"], ny["motivering"]) == ("A", 91, "Gammal sajt i målområdet.")
    assert ny["webbrevision"] == {"modernitet": 3} and ny["score_breakdown"]


async def test_utkastet_foljer_med_korningen(client):
    """Sebbe 2026-10-20 (handoffen 2026-10-17, punkt 4): körningsflytten bar
    prospekt och körning men inte utkasten — mejlen blev kvar i development.
    Nu bär varje prospekt sitt väntande utkast med köpostens status, och en
    omflytt av en redan flyttad körning KOMPLETTERAR det som saknas."""
    from datetime import datetime, timezone

    storage = app.state.storage
    p = await storage.create_prospect(
        DEFAULT_TENANT_ID, company_name="Utkastbolaget AB", contact_email="info@utkastbolaget.se", origin="iris",
    )
    trad = await storage.ensure_outreach_thread(DEFAULT_TENANT_ID, prospect_id=p["id"])
    await storage.queue_outreach_message(
        DEFAULT_TENANT_ID, thread_id=trad["id"], body="Hej,\n\nEtt utkast.", subject="En fråga",
        humanizer_variant="snajp:humanizer-svenska", scheduled_at=datetime.now(timezone.utc),
        status="awaiting_review",
        gate_checks={"approved_by": "human", "godkand_i": "development", "godkand_at": "2026-10-19T10:00:00+00:00"},
    )
    k = {"mal": 1, "levererade": 1, "undersokta": 1, "pagaende": 0, "klar": True,
         "jobs": [{"job_id": "j-u1", "prospect_id": p["id"]}], "tratt": []}
    await storage.set_leads_job_status(DEFAULT_TENANT_ID, job_id="batch-utkast", status="completed", scope="batch", korning=k, is_test=True)

    paket = client.post("/api/admin/flytt/paket", headers=_master(client),
                        json={"slug": _slug(client), "typ": "korning", "ids": ["batch-utkast"]}).json()["paket"]
    utkast = paket["poster"][0]["prospekt"][0]["utkast"]
    assert utkast["subject"] == "En fråga" and utkast["ko_status"] == "awaiting_review"

    # Mottagaren: nytt job_id och nytt bolagsnamn → prospekt OCH utkast skapas,
    # och godkännandet skrivs om till main (det är main som skickar).
    paket["poster"][0]["korning"]["job_id"] = paket["poster"][0]["ref_id"] = "batch-utkast-2"
    paket["poster"][0]["prospekt"][0]["company_name"] = "Utkastbolaget Main AB"
    kropp = json.dumps(paket, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    ut = client.post("/api/admin/flytt/importera", content=kropp, headers={
        "Content-Type": "application/json", admin_flytt.SIGNATURHUVUD: admin_flytt.signera(paket, get_settings().flytt_nyckel)})
    assert ut.status_code == 200, ut.text
    assert ut.json()["rader"][0] == {"ref_id": "batch-utkast-2", "resultat": "importerad", "prospekt": 1, "utkast": 1}
    ny = next(x for x in await storage.list_prospects(DEFAULT_TENANT_ID, limit=500) if x["company_name"] == "Utkastbolaget Main AB")
    ny_trad = await storage.find_outreach_thread(DEFAULT_TENANT_ID, prospect_id=ny["id"])
    m = await storage.get_pending_outreach_message(DEFAULT_TENANT_ID, ny_trad["id"])
    assert m and m["subject"] == "En fråga"
    lage = (await storage.utkast_lagen(DEFAULT_TENANT_ID, prospect_id=ny["id"]))[ny["id"]]
    assert lage["ko_status"] == "awaiting_review"
    gc = lage["gate_checks"]
    assert gc["godkand_i"] == "main" and gc["importerad_fran"] == "development"

    # Omflytt av SAMMA paket: körningen och bolaget finns, utkastet finns → redan flyttad.
    ut = client.post("/api/admin/flytt/importera", content=kropp, headers={
        "Content-Type": "application/json", admin_flytt.SIGNATURHUVUD: admin_flytt.signera(paket, get_settings().flytt_nyckel)})
    assert ut.json()["rader"][0]["resultat"] == "redan_flyttad"

    # Självläkningen: tråden tappar sitt väntande utkast (kasseras) → en ny
    # flytt av samma körning kompletterar med utkastet i stället för att
    # stanna vid job_id-dubbletten.
    await storage.cancel_pending_sends(DEFAULT_TENANT_ID, ny_trad["id"])
    ut = client.post("/api/admin/flytt/importera", content=kropp, headers={
        "Content-Type": "application/json", admin_flytt.SIGNATURHUVUD: admin_flytt.signera(paket, get_settings().flytt_nyckel)})
    rad = ut.json()["rader"][0]
    assert rad["resultat"] == "kompletterad" and rad["utkast"] == 1, ut.text
    assert await storage.get_pending_outreach_message(DEFAULT_TENANT_ID, ny_trad["id"])


async def test_prospekt_flyttas_enskilt(client):
    """typ='prospekt' (Sebbe 2026-10-06): markerade leads flyttas utan sin
    körning. Dedup på bolagsnamnet — finns bolaget är det redan flyttat."""
    storage = app.state.storage
    p = await storage.create_prospect(
        DEFAULT_TENANT_ID, company_name="Flyttbart AB", contact_name="Vera VD",
        contact_email="vera@flyttbart.example", origin="iris", profil={"ort": "Umeå", "niva": "A"},
    )
    slug = _slug(client)
    svar = client.post("/api/admin/flytt/paket", headers=_master(client),
                       json={"slug": slug, "typ": "prospekt", "ids": [p["id"]]})
    assert svar.status_code == 200, svar.text
    paket, signatur = svar.json()["paket"], svar.json()["signatur"]
    assert paket["poster"][0]["prospekt"][0]["company_name"] == "Flyttbart AB"

    # Samma lager: bolaget finns redan → redan_flyttad (idempotent).
    kropp = json.dumps(paket, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    ut = client.post("/api/admin/flytt/importera", content=kropp,
                     headers={"Content-Type": "application/json", admin_flytt.SIGNATURHUVUD: signatur})
    assert ut.status_code == 200 and ut.json()["rader"][0]["resultat"] == "redan_flyttad"

    # Ett nytt namn importeras på riktigt, med profilen i behåll.
    paket["poster"][0]["prospekt"][0]["company_name"] = "Flyttbart Syd AB"
    kropp = json.dumps(paket, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    sig = admin_flytt.signera(paket, get_settings().flytt_nyckel)
    ut = client.post("/api/admin/flytt/importera", content=kropp,
                     headers={"Content-Type": "application/json", admin_flytt.SIGNATURHUVUD: sig})
    assert ut.status_code == 200 and ut.json()["importerade"] == 1, ut.text
    ny = await storage.get_prospect(DEFAULT_TENANT_ID, ut.json()["rader"][0]["id"])
    assert ny["company_name"] == "Flyttbart Syd AB" and ny.get("ort") == "Umeå"


async def test_enskilt_lead_behaller_bedomningen(client):
    """Samma fel som körningsflytten hade 2026-10-05, i den enskilda vägen:
    create_prospect tar bara grundfälten, så bedömningen måste sparas för sig."""
    storage = app.state.storage
    p = await storage.create_prospect(DEFAULT_TENANT_ID, company_name="Enskilt Bedömt AB", origin="iris")
    await storage.spara_bedomning(DEFAULT_TENANT_ID, p["id"], bedomning={
        "niva": "A", "score_total": 88, "motivering": "Nyöppnad butik.", "webbrevision": {"modernitet": 2},
    })
    paket = client.post("/api/admin/flytt/paket", headers=_master(client),
                        json={"slug": _slug(client), "typ": "prospekt", "ids": [p["id"]]}).json()["paket"]
    paket["poster"][0]["prospekt"][0]["company_name"] = "Enskilt Bedömt Main AB"
    kropp = json.dumps(paket, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    ut = client.post("/api/admin/flytt/importera", content=kropp, headers={
        "Content-Type": "application/json", admin_flytt.SIGNATURHUVUD: admin_flytt.signera(paket, get_settings().flytt_nyckel)})
    assert ut.status_code == 200 and ut.json()["importerade"] == 1, ut.text
    ny = await storage.get_prospect(DEFAULT_TENANT_ID, ut.json()["rader"][0]["id"])
    assert (ny["niva"], ny["score_total"], ny["motivering"]) == ("A", 88, "Nyöppnad butik.")
    assert ny["webbrevision"] == {"modernitet": 2}


async def test_lista_flyttas_skarp_med_raderna(client):
    """Sebbe 2026-10-18: Alunix listor saknades i main, eftersom allt som görs
    när admin testar som kund märks som test och synken aldrig för över test.
    typ='lista' flyttar listan med raderna och gör den skarp i main."""
    storage = app.state.storage
    lista = await storage.create_lead_list(
        DEFAULT_TENANT_ID, titel="Webb Göteborg", icp={"ort": "Göteborg"}, antal=2, is_test=True, kalla="kombinerad",
    )
    await storage.add_lead_list_item(
        DEFAULT_TENANT_ID, list_id=lista["id"], company_name="Listbolaget AB", website="listbolaget.se",
        webbniva="akut", webbrevision={"modernitet": 2}, lan="Västra Götaland",
    )
    await storage.add_lead_list_item(DEFAULT_TENANT_ID, list_id=lista["id"], company_name="Andra Listbolaget AB")
    await storage.set_lead_list_status(DEFAULT_TENANT_ID, lista["id"], status="klar")

    kandidater = client.get(f"/api/admin/flytt/kandidater?slug={_slug(client)}", headers=_master(client)).json()
    assert any(rad["id"] == lista["id"] for rad in kandidater["listor"])

    paket = client.post("/api/admin/flytt/paket", headers=_master(client),
                        json={"slug": _slug(client), "typ": "lista", "ids": [lista["id"]]}).json()["paket"]
    assert len(paket["poster"][0]["rader"]) == 2
    # Samma lager: titeln finns redan → redan_flyttad.
    kropp = json.dumps(paket, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    ut = client.post("/api/admin/flytt/importera", content=kropp, headers={
        "Content-Type": "application/json", admin_flytt.SIGNATURHUVUD: admin_flytt.signera(paket, get_settings().flytt_nyckel)})
    assert ut.json()["rader"][0]["resultat"] == "redan_flyttad"

    # Ny titel och nya bolag (källans bolag är upptagna hos samma kund).
    paket["poster"][0]["lista"]["titel"] = "Webb Göteborg (main)"
    for i, rad in enumerate(paket["poster"][0]["rader"]):
        rad["company_name"] = f"Mainbolag {i} AB"
    kropp = json.dumps(paket, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    ut = client.post("/api/admin/flytt/importera", content=kropp, headers={
        "Content-Type": "application/json", admin_flytt.SIGNATURHUVUD: admin_flytt.signera(paket, get_settings().flytt_nyckel)})
    rad = ut.json()["rader"][0]
    assert rad["resultat"] == "importerad" and rad["rader"] == 2, ut.text
    ny = await storage.get_lead_list(DEFAULT_TENANT_ID, rad["id"])
    assert ny["is_test"] is False and ny["status"] == "klar" and ny["kalla"] == "kombinerad"
    raderna = await storage.list_lead_list_items(DEFAULT_TENANT_ID, rad["id"])
    forsta = next(r for r in raderna if r["company_name"] == "Mainbolag 0 AB")
    # Samma kund: webbplatsbedömningen följer med.
    assert forsta["webbniva"] == "akut" and forsta["webbrevision"] == {"modernitet": 2}


async def test_testbolag_blir_skarpt_i_main(client):
    """Ett prospekt med origin 'test' (skapat när admin testar som kund) ska
    inte landa osynligt i main: flytten är valet att spara det på riktigt."""
    storage = app.state.storage
    p = await storage.create_prospect(DEFAULT_TENANT_ID, company_name="Provbolaget AB", origin="test")
    paket = client.post("/api/admin/flytt/paket", headers=_master(client),
                        json={"slug": _slug(client), "typ": "prospekt", "ids": [p["id"]]}).json()["paket"]
    paket["poster"][0]["prospekt"][0]["company_name"] = "Provbolaget Main AB"
    kropp = json.dumps(paket, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    ut = client.post("/api/admin/flytt/importera", content=kropp, headers={
        "Content-Type": "application/json", admin_flytt.SIGNATURHUVUD: admin_flytt.signera(paket, get_settings().flytt_nyckel)})
    ny = await storage.get_prospect(DEFAULT_TENANT_ID, ut.json()["rader"][0]["id"])
    assert ny["origin"] == "import"


async def test_paketet_tal_decimal_och_datum(client):
    """Flytten föll med 500 för Alunix bolag 2026-10-18: ett Decimal-fält ur
    databasen (omsättning) gick inte att serialisera i signeringen."""
    from datetime import datetime, timezone
    from decimal import Decimal

    storage = app.state.storage
    p = await storage.create_prospect(
        DEFAULT_TENANT_ID, company_name="Decimalbolaget AB", origin="test",
        profil={"omsattning": Decimal("12500.50"), "anstallda": Decimal("7")},
    )
    tenant = next(t for t in await storage.list_tenants() if str(t["id"]) == DEFAULT_TENANT_ID)
    paket = await admin_flytt._bygg_paket(storage, tenant, "prospekt", [p["id"]])
    paket["poster"][0]["prospekt"][0]["skapad"] = datetime.now(timezone.utc).isoformat()
    assert admin_flytt._kanonisk(paket)  # kastar inte
    assert admin_flytt.signera(paket, get_settings().flytt_nyckel)


def test_prospektets_faltlista_ar_riktiga_kolumner():
    """Postgres-insertens allowlist får bara ha kolumner som någon migration
    skapar. `importerad_fran` stod där utan kolumn (085: "ingen ny kolumn"),
    och varje flytt av ett lead föll i main med en UndefinedColumnError som
    minneslagret aldrig visade (2026-10-18)."""
    import re
    from pathlib import Path

    from app.storage.postgres import _PROSPEKT_PROFILFALT

    sql = "\n".join(
        p.read_text(encoding="utf-8")
        for p in (Path(__file__).resolve().parents[3] / "db" / "migrations").glob("*.sql")
    )
    sql = re.sub(r"--[^\n]*", "", sql)  # kommentarer räknas inte
    for falt in _PROSPEKT_PROFILFALT:
        assert re.search(rf"\b{falt}\s+(text|int|integer|numeric|bigint|jsonb|uuid|smallint|boolean)", sql), falt


# -- Tidsstämpeln (Fas 0-fyndet H14, 2026-11-09) ------------------------------
#
# Signaturen sa förut bara ATT paketet kom från en miljö med nyckeln, inte NÄR.
# Ett paket som fångats en gång gick att spela upp i all framtid mot
# produktionen. Nu bär paketet sin tid, tiden är signerad, och mottagaren tar
# bara emot färska paket.


def _signerat(paket: dict) -> tuple[str, dict[str, str]]:
    kropp = json.dumps(paket, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    sig = admin_flytt.signera(paket, get_settings().flytt_nyckel)
    return kropp, {"Content-Type": "application/json", admin_flytt.SIGNATURHUVUD: sig}


def _tomt_paket(**extra) -> dict:
    return {"version": 1, "fran": "development", "tenant_id": DEFAULT_TENANT_ID, "tenant_slug": "x",
            "typ": "mejl", "poster": [], **extra}


async def test_paketet_bar_sin_tid(client):
    from datetime import datetime, timezone

    e = await app.state.storage.save_email(
        DEFAULT_TENANT_ID, provider="imap", provider_message_id="flytt-tid-1", from_email="kund@exempel.se",
        from_name="Kund", subject="Fråga", body_text="Hej", is_test=True,
    )
    svar = client.post("/api/admin/flytt/paket", headers=_master(client),
                       json={"slug": _slug(client), "typ": "mejl", "ids": [e["id"]]})
    assert svar.status_code == 200, svar.text
    skapad = datetime.fromisoformat(svar.json()["paket"]["skapad"])
    assert abs((datetime.now(timezone.utc) - skapad).total_seconds()) < 60


def test_importera_vagrar_ett_paket_utan_tid(client):
    kropp, huvud = _signerat(_tomt_paket())
    svar = client.post("/api/admin/flytt/importera", content=kropp, headers=huvud)
    assert svar.status_code == 403
    assert "tid" in svar.json()["detail"].lower()


def test_importera_vagrar_ett_gammalt_paket(client):
    from datetime import datetime, timedelta, timezone

    gammalt = (datetime.now(timezone.utc) - admin_flytt.PAKET_MAX_ALDER - timedelta(seconds=5)).isoformat()
    kropp, huvud = _signerat(_tomt_paket(skapad=gammalt))
    assert client.post("/api/admin/flytt/importera", content=kropp, headers=huvud).status_code == 403


def test_importera_vagrar_ett_paket_fran_framtiden(client):
    from datetime import datetime, timedelta, timezone

    framtid = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
    kropp, huvud = _signerat(_tomt_paket(skapad=framtid))
    assert client.post("/api/admin/flytt/importera", content=kropp, headers=huvud).status_code == 403


def test_importera_tar_emot_ett_farskt_paket(client):
    from datetime import datetime, timezone

    kropp, huvud = _signerat(_tomt_paket(skapad=datetime.now(timezone.utc).isoformat()))
    svar = client.post("/api/admin/flytt/importera", content=kropp, headers=huvud)
    assert svar.status_code == 200, svar.text
    assert svar.json() == {"rader": [], "importerade": 0}


async def test_en_skyddad_lista_flyttas_inte_till_main(client):
    """Granskningen 2026-12-06 (3d): en skyddad lista bär inga rader, bara
    summor räknade med developments salt. Flyttad hade den blivit en tom läsbar
    lista i main och kundens spärr hade inte följt med. Paketet vägras med en
    felkod och ett besked på båda språken: listan laddas upp på nytt i main.
    Mottagaren vägrar också, om ett paket ändå bär en."""
    storage = app.state.storage
    lista = await storage.skapa_skyddad_lista(DEFAULT_TENANT_ID, titel="Befintliga kunder")
    svar = client.post("/api/admin/flytt/paket", headers=_master(client),
                       json={"slug": _slug(client), "typ": "lista", "ids": [lista["id"]]})
    assert svar.status_code == 409, svar.text
    detalj = svar.json()["detail"]
    assert detalj["code"] == "skyddad_lista"
    assert "Ladda upp listan på nytt i main" in detalj["meddelande"] and "upload" in detalj["message"].lower()

    from datetime import datetime, timezone

    paket = {"version": 1, "typ": "lista", "tenant_slug": _slug(client), "tenant_id": DEFAULT_TENANT_ID,
             "fran": "development", "skapad": datetime.now(timezone.utc).isoformat(), "poster": [
                 {"ref_id": "x", "lista": {"titel": "Smugglad", "skyddad": True, "kalla": "crm"}, "rader": []}]}
    kropp = json.dumps(paket, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    ut = client.post("/api/admin/flytt/importera", content=kropp, headers={
        "Content-Type": "application/json", admin_flytt.SIGNATURHUVUD: admin_flytt.signera(paket, get_settings().flytt_nyckel)})
    assert ut.json()["rader"][0]["resultat"] == "fel", ut.text
    assert not [x for x in await storage.list_lead_lists(DEFAULT_TENANT_ID, limit=500) if x.get("titel") == "Smugglad"]


# -- Kontaktens källa följer med (granskningen 2026-12-06, K1) ----------------
#
# Foten byggs om vid godkännandet i main ur prospektets källa. Utan fälten i
# paketet landade ett Kaspr-lead i main utan källa, och foten byttes till
# "offentliga företagsuppgifter" fast adressen kom från Kaspr.


async def _kaspr_lead(storage, namn: str) -> dict:
    p = await storage.create_prospect(
        DEFAULT_TENANT_ID, company_name=namn, contact_email="kim.exempel@exempelbolaget.test", origin="iris",
    )
    await storage.update_prospect(
        DEFAULT_TENANT_ID, p["id"], kontakt_kalla="kaspr", kontakt_hamtad_at="2026-12-07T09:00:00+00:00",
        kontakt_profil_url="https://www.linkedin.com/in/kim-exempel",
    )
    return p


def _importera(client, paket: dict):
    kropp = json.dumps(paket, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return client.post("/api/admin/flytt/importera", content=kropp, headers={
        "Content-Type": "application/json", admin_flytt.SIGNATURHUVUD: admin_flytt.signera(paket, get_settings().flytt_nyckel)})


async def test_kontaktens_kalla_foljer_med_ett_enskilt_lead(client, monkeypatch):
    from app.agent.leads_tools import lagstadgad_fot

    monkeypatch.setenv("PUBLIK_BAS_URL", "https://snajp.se")  # foten kräver avregistreringslänkens bas
    get_settings.cache_clear()

    storage = app.state.storage
    p = await _kaspr_lead(storage, "Källbolaget AB")
    paket = client.post("/api/admin/flytt/paket", headers=_master(client),
                        json={"slug": _slug(client), "typ": "prospekt", "ids": [p["id"]]}).json()["paket"]
    flyttad = paket["poster"][0]["prospekt"][0]
    assert flyttad["kontakt_kalla"] == "kaspr" and flyttad["kontakt_profil_url"].endswith("/kim-exempel")
    flyttad["company_name"] = "Källbolaget Main AB"
    ut = _importera(client, paket)
    assert ut.status_code == 200 and ut.json()["importerade"] == 1, ut.text
    ny = await storage.get_prospect(DEFAULT_TENANT_ID, ut.json()["rader"][0]["id"])
    assert ny["kontakt_kalla"] == "kaspr"
    assert str(ny["kontakt_hamtad_at"]).startswith("2026-12-07")
    assert ny["kontakt_profil_url"] == "https://www.linkedin.com/in/kim-exempel"
    fot = await lagstadgad_fot(storage, DEFAULT_TENANT_ID, ny["contact_email"], "Hej,\n\nText.", kontakt_kalla=ny["kontakt_kalla"])
    assert "Kaspr" in fot


async def test_kontaktens_kalla_foljer_med_korningen(client):
    storage = app.state.storage
    p = await _kaspr_lead(storage, "Körningskällan AB")
    paket = await admin_flytt._bygg_paket(storage, {"id": DEFAULT_TENANT_ID, "slug": "x"}, "prospekt", [str(p["id"])])
    post = {"ref_id": "jobb-kalla-1", "korning": {"job_id": "jobb-kalla-1"},
            "prospekt": [{**paket["poster"][0]["prospekt"][0], "company_name": "Körningskällan Main AB"}]}
    await admin_flytt._importera_korning(storage, DEFAULT_TENANT_ID, post, "development")
    ny = next(x for x in await storage.list_prospects(DEFAULT_TENANT_ID, limit=500) if x["company_name"] == "Körningskällan Main AB")
    assert ny["kontakt_kalla"] == "kaspr"


async def test_main_utan_migration_203_vagrar_ett_lead_med_kalla(client, monkeypatch):
    """Saknas kolumnerna i main hade leadet landat utan källa. Hellre 409 med skälet."""
    storage = app.state.storage
    p = await _kaspr_lead(storage, "Utan Kolumn AB")
    paket = client.post("/api/admin/flytt/paket", headers=_master(client),
                        json={"slug": _slug(client), "typ": "prospekt", "ids": [p["id"]]}).json()["paket"]
    paket["poster"][0]["prospekt"][0]["company_name"] = "Utan Kolumn Main AB"

    async def saknas(namn: str) -> bool:
        return namn not in ("kontakt_kalla", "kontakt_hamtad_at", "kontakt_profil_url")

    monkeypatch.setattr(storage, "har_prospektkolumn", saknas)
    ut = _importera(client, paket)
    assert ut.status_code == 409 and "203" in ut.json()["detail"]
    assert not [x for x in await storage.list_prospects(DEFAULT_TENANT_ID, limit=500) if x["company_name"] == "Utan Kolumn Main AB"]
    # Ett lead utan källa flyttas som förut, också utan kolumnerna.
    q = await storage.create_prospect(DEFAULT_TENANT_ID, company_name="Utan Källa AB", origin="iris")
    paket = client.post("/api/admin/flytt/paket", headers=_master(client),
                        json={"slug": _slug(client), "typ": "prospekt", "ids": [q["id"]]}).json()["paket"]
    paket["poster"][0]["prospekt"][0]["company_name"] = "Utan Källa Main AB"
    assert _importera(client, paket).json()["importerade"] == 1


# -- De nya prospektkolumnerna (granskningen av samlat, S4) --------------------
#
# Flytten bar inte produkten, den ansvariga eller efterkontrollens spår. Leadet
# landade i main utan produkt, och en säljare med produktinsyn såg det inte.


def test_varje_ny_prospektkolumn_flyttas_eller_star_med_skal():
    """Varje kolumn som migration 184 och senare lägger på prospects står i
    flyttens fält, eller i EJ_FLYTTADE_PROSPEKTKOLUMNER med skälet."""
    import re
    from pathlib import Path

    kolumner: dict[str, str] = {}
    for fil in sorted((Path(__file__).resolve().parents[3] / "db" / "migrations").glob("*.sql")):
        nummer = re.match(r"(?:\d{14}_)?(\d{3})_", fil.name)
        if not nummer or int(nummer.group(1)) < 184:
            continue
        sql = re.sub(r"--[^\n]*", "", fil.read_text(encoding="utf-8"))
        for sats in re.findall(r"alter\s+table\s+(?:if\s+exists\s+)?(?:public\.)?prospects\b([^;]*);", sql, re.I):
            for namn in re.findall(r"add\s+column\s+(?:if\s+not\s+exists\s+)?(\w+)", sats, re.I):
                kolumner[namn] = fil.name
    assert {"produkt_id", "ansvarig_anvandare", "kontaktspar", "efterkontroll_at", "kontakt_kalla"} <= set(kolumner)
    glomda = {k: fil for k, fil in kolumner.items()
              if k not in admin_flytt._PROSPEKTFALT and k not in admin_flytt.EJ_FLYTTADE_PROSPEKTKOLUMNER}
    assert not glomda, f"Kolumner som flytten till main tappar: {glomda}"
    for k, skal in admin_flytt.EJ_FLYTTADE_PROSPEKTKOLUMNER.items():
        assert k in kolumner and len(skal) > 15, k
    # Det som inte går i create_prospect har en metod och en migration att pröva i main.
    for k in kolumner:
        if k in admin_flytt._PROSPEKTFALT and k not in ("handelser", "handelser_utfall"):
            assert k in admin_flytt._SENARE_FALT, k


async def _nytt_lead(storage, namn: str, *, medlem: str) -> tuple[dict, dict]:
    produkt = await storage.skapa_produkt(DEFAULT_TENANT_ID, namn=f"Produkt {namn}")
    p = await storage.create_prospect(DEFAULT_TENANT_ID, company_name=namn, origin="iris")
    await storage.satt_prospekt_produkt(DEFAULT_TENANT_ID, p["id"], produkt["id"])
    storage.medlemmar.setdefault(DEFAULT_TENANT_ID, set()).add(medlem)
    await storage.satt_ansvarig(DEFAULT_TENANT_ID, p["id"], medlem)
    from datetime import datetime, timezone
    await storage.spara_kontaktspar(
        DEFAULT_TENANT_ID, prospect_id=p["id"], spar={"v": 1, "utfall": "mejl"},
        kontrollerad=datetime(2026, 12, 5, 8, 0, tzinfo=timezone.utc),
    )
    return p, produkt


async def test_produkten_den_ansvariga_och_sparet_foljer_med(client):
    storage = app.state.storage
    kim = "00000000-0000-4000-a000-00000000c0a1"
    p, produkt = await _nytt_lead(storage, "Produktbolaget AB", medlem=kim)
    paket = client.post("/api/admin/flytt/paket", headers=_master(client),
                        json={"slug": _slug(client), "typ": "prospekt", "ids": [p["id"]]}).json()["paket"]
    flyttad = paket["poster"][0]["prospekt"][0]
    assert flyttad["produkt_id"] == produkt["id"] and flyttad["ansvarig_anvandare"] == kim
    flyttad["company_name"] = "Produktbolaget Main AB"
    ut = _importera(client, paket)
    assert ut.status_code == 200 and ut.json()["importerade"] == 1, ut.text
    ny = await storage.get_prospect(DEFAULT_TENANT_ID, ut.json()["rader"][0]["id"])
    assert ny["produkt_id"] == produkt["id"]
    assert ny["ansvarig_anvandare"] == kim
    assert ny["kontaktspar"] == {"v": 1, "utfall": "mejl"}
    assert str(ny["efterkontroll_at"]).startswith("2026-12-05")
    # Samma i körningsflytten.
    post = {"ref_id": "jobb-s4", "korning": {"job_id": "jobb-s4"},
            "prospekt": [{**flyttad, "company_name": "Produktbolaget Körning AB"}]}
    await admin_flytt._importera_korning(storage, DEFAULT_TENANT_ID, post, "development")
    rad = next(x for x in await storage.list_prospects(DEFAULT_TENANT_ID, limit=500)
               if x["company_name"] == "Produktbolaget Körning AB")
    assert rad["produkt_id"] == produkt["id"] and rad["ansvarig_anvandare"] == kim


async def test_en_produkt_eller_ansvarig_som_main_saknar_lamnas_tom(client):
    storage = app.state.storage
    p, _ = await _nytt_lead(storage, "Okändbolaget AB", medlem="00000000-0000-4000-a000-00000000c0a2")
    paket = client.post("/api/admin/flytt/paket", headers=_master(client),
                        json={"slug": _slug(client), "typ": "prospekt", "ids": [p["id"]]}).json()["paket"]
    flyttad = paket["poster"][0]["prospekt"][0]
    flyttad["company_name"] = "Okändbolaget Main AB"
    flyttad["produkt_id"] = "00000000-0000-4000-a000-00000000dead"   # finns inte hos kunden i main
    flyttad["ansvarig_anvandare"] = "00000000-0000-4000-a000-00000000beef"  # ingen medlem i main
    ut = _importera(client, paket)
    assert ut.status_code == 200, ut.text
    ny = await storage.get_prospect(DEFAULT_TENANT_ID, ut.json()["rader"][0]["id"])
    assert ny.get("produkt_id") is None and ny.get("ansvarig_anvandare") is None
    assert ny["kontaktspar"] == {"v": 1, "utfall": "mejl"}


@pytest.mark.parametrize("kolumn, migration", [("produkt_id", "195"), ("ansvarig_anvandare", "196"), ("kontaktspar", "190")])
async def test_main_utan_kolumnen_vagrar_leadet(client, monkeypatch, kolumn, migration):
    storage = app.state.storage
    p, _ = await _nytt_lead(storage, f"Utan {kolumn} AB", medlem="00000000-0000-4000-a000-00000000c0a3")
    paket = client.post("/api/admin/flytt/paket", headers=_master(client),
                        json={"slug": _slug(client), "typ": "prospekt", "ids": [p["id"]]}).json()["paket"]
    paket["poster"][0]["prospekt"][0]["company_name"] = f"Utan {kolumn} Main AB"

    async def saknas(namn: str) -> bool:
        return namn != kolumn

    monkeypatch.setattr(storage, "har_prospektkolumn", saknas)
    ut = _importera(client, paket)
    assert ut.status_code == 409 and migration in ut.json()["detail"], ut.text
    assert not [x for x in await storage.list_prospects(DEFAULT_TENANT_ID, limit=500)
                if x["company_name"] == f"Utan {kolumn} Main AB"]
