"""Inbjudan, avbokning och avläsningen mot den påhittade leverantören (planen 2026-12-04, del F steg 7 och 8).

Spärrarna före inbjudan (en spärrad mottagare får ingen), testläget och
spegelmarkören, att händelsen skapas före bekräftelsen och skrivs på mötet
efter den, att ett omtag inte skapar två, avbokningen genom kön, och
avläsningen av flyttad tid, borttagen händelse och prospektets svar."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse
from unittest.mock import AsyncMock

import pytest

from app.kalender import avlasning, flode, utskick
from app.kalender.leverantor import Upptagen
from app.leads import moten

from .conftest import ny_kund

pytestmark = pytest.mark.anyio

NU = datetime.now(timezone.utc).replace(microsecond=0)


async def _koppla(storage, kund, user_id: str) -> None:
    adress = await flode.starta(storage, kund.id, user_id=user_id, namn="pahittad")
    fraga = parse_qs(urlparse(adress).query)
    await flode.aterkomst(storage, kund.id, user_id=user_id, namn="pahittad",
                          kod=fraga["code"][0], tillstand=fraga["state"][0])


async def _bokat(storage, kund, *, epost: str = "vd@lead.se") -> tuple[dict, dict, dict]:
    """Ett bekräftat möte i en tråd, och bekräftelsens mejl med inbjudan från kalendern."""
    kund.anvandare[0]["roll"] = "owner"
    lead = await storage.create_prospect(kund.id, company_name="Lead AB", contact_email=epost, contact_name="Vera Dahl")
    trad = await storage.ensure_outreach_thread(kund.id, prospect_id=lead["id"])
    trad = await storage.get_outreach_thread(kund.id, trad["id"])
    start = NU + timedelta(days=3)
    mote = await storage.skapa_mote(kund.id, prospect_id=lead["id"], thread_id=trad["id"],
                                    falt={"deltagare_epost": epost, "deltagare_namn": "Vera Dahl", "form": "teams"})
    mote = await storage.uppdatera_mote(kund.id, mote["id"], falt={
        "lage": "bekraftad", "start_at": start, "slut_at": start + timedelta(minutes=30), "bekraftat_genom": "exakt_tid"})
    meddelande = {"id": "00000000-0000-4000-8000-0000000000aa",
                  "mote_data": {"mote_id": mote["id"], "kalender": True, "inbjudan": "kalender"}}
    return trad, mote, meddelande


@pytest.fixture
async def bokat(storage, kund):
    await _koppla(storage, kund, kund.anvandare[0]["user_id"])
    return await _bokat(storage, kund)


async def test_inbjudan_skapas_fore_bekraftelsen_och_skrivs_pa_motet_efter(storage, kund, pahittad, bokat):
    trad, mote, meddelande = bokat
    utfall = await utskick.fore_bekraftelse(storage, kund.id, thread=trad, message=meddelande, nu=NU)
    assert utfall.ok, utfall
    [handelse] = pahittad.handelser.values()
    assert handelse.deltagare == "vd@lead.se" and handelse.utskick == ["inbjudan"]
    # Ett omtag av samma mejl (sändfel efter inbjudan) skapar ingen andra.
    igen = await utskick.fore_bekraftelse(storage, kund.id, thread=trad, message=meddelande, nu=NU)
    assert igen.ok and igen.extern_id == utfall.extern_id and len(pahittad.handelser) == 1

    await utskick.efter_bekraftelse(storage, kund.id, utfall)
    efter = await storage.get_mote(kund.id, mote["id"])
    assert efter["lage"] == "inbjuden" and efter["extern_id"] == handelse.extern_id
    assert efter["extern_leverantor"] == "pahittad" and efter["vard_user_id"] == kund.anvandare[0]["user_id"]
    assert efter["plats"] == handelse.lank


@pytest.mark.parametrize("sparr", ["avregistrerad", "kontakta_inte_lead", "begransad"])
async def test_en_sparrad_mottagare_far_ingen_inbjudan(storage, kund, pahittad, bokat, sparr):
    trad, mote, meddelande = bokat
    if sparr == "avregistrerad":
        await storage.add_suppression(kund.id, email="vd@lead.se", reason="avregistrerad")
    elif sparr == "kontakta_inte_lead":
        await storage.update_prospect(kund.id, mote["prospect_id"], status="suppressed")
    else:
        storage.__dict__.setdefault("_begransade", None)
        storage.list_begransade = AsyncMock(return_value={"vd@lead.se"})
    utfall = await utskick.fore_bekraftelse(storage, kund.id, thread=trad, message=meddelande, nu=NU)
    assert not utfall.ok and utfall.regel and utfall.skal and utfall.skal_en
    assert pahittad.handelser == {}
    [post] = storage.kalender_utskick
    assert post["status"] == "stoppad" and post["regel"] == utfall.regel


async def test_spegeln_skapar_ingen_handelse(storage, kund, pahittad, bokat):
    trad, _mote, meddelande = bokat
    storage.spegel_info = AsyncMock(return_value={"lage": "tvavags", "environment": "development"})
    utfall = await utskick.fore_bekraftelse(storage, kund.id, thread=trad, message=meddelande, nu=NU)
    assert not utfall.ok and utfall.regel == "spegel" and pahittad.handelser == {}


async def test_testkunden_skapar_ingen_handelse(app, storage, pahittad):
    testkund = await ny_kund(app, "testkund-inbjudan")
    trad, _mote, meddelande = await _bokat(storage, testkund)
    # Ingen koppling går att göra i testläge; även med en koppling stoppar spärren.
    storage.kalenderkopplingar.append({
        "id": "k1", "tenant_id": testkund.id, "user_id": testkund.anvandare[0]["user_id"], "leverantor": "pahittad",
        "lage": "aktiv", "nycklar": None, "created_at": NU, "updated_at": NU})
    utfall = await utskick.fore_bekraftelse(storage, testkund.id, thread=trad, message=meddelande, nu=NU)
    assert not utfall.ok and utfall.regel == "testlage" and pahittad.handelser == {}
    assert await utskick.vardens_koppling(storage, testkund.id) is None


async def test_utan_koppling_vantar_mejlet_med_skal(storage, kund, pahittad):
    trad, _mote, meddelande = await _bokat(storage, kund)
    utfall = await utskick.fore_bekraftelse(storage, kund.id, thread=trad, message=meddelande, nu=NU)
    assert not utfall.ok and utfall.regel == "ingen_koppling"


async def test_avbokningen_gar_genom_kon_och_spararna(storage, kund, pahittad, bokat):
    trad, mote, meddelande = bokat
    utfall = await utskick.fore_bekraftelse(storage, kund.id, thread=trad, message=meddelande, nu=NU)
    await utskick.efter_bekraftelse(storage, kund.id, utfall)
    tradrad = await storage.get_outreach_thread(kund.id, trad["id"])
    await moten.registrera_svar(storage, kund.id, thread=tradrad, klass="negativt", body="Vi får ställa in.",
                                utlasning=moten.MotesUtlasning(avbokning=True), mottaget=NU, meddelande_id=None)
    assert [p["atgard"] for p in storage.kalender_utskick if p["status"] == "koad"] == ["stall_in"]
    rader = await utskick.behandla_kon(storage, nu=NU)
    assert [r["utfall"] for r in rader] == ["skickad"]
    assert pahittad.handelser[utfall.extern_id].utskick == ["inbjudan", "avbokning"]


async def test_avlasningen_ser_ja_flytt_och_borttagen(storage, kund, pahittad, bokat):
    trad, mote, meddelande = bokat
    utfall = await utskick.fore_bekraftelse(storage, kund.id, thread=trad, message=meddelande, nu=NU)
    await utskick.efter_bekraftelse(storage, kund.id, utfall)

    pahittad.svara(utfall.extern_id, "accepterad")
    assert await avlasning.las_av(storage, nu=NU) == [{"tenant": kund.tenant["slug"], "mote": mote["id"], "andrat": ["accepterad"]}]
    assert (await storage.get_mote(kund.id, mote["id"]))["lage"] == "accepterad"

    ny = NU + timedelta(days=4)
    pahittad.flytta_i_kalendern(utfall.extern_id, ny, ny + timedelta(minutes=45))
    await avlasning.las_av(storage, nu=NU)
    flyttat = await storage.get_mote(kund.id, mote["id"])
    assert flyttat["start_at"] == ny and flyttat["ical_sekvens"] == 1

    pahittad.ta_bort_i_kalendern(utfall.extern_id)
    await avlasning.las_av(storage, nu=NU)
    assert (await storage.get_mote(kund.id, mote["id"]))["lage"] == "avbokad"
    typer = [h["typ"] for h in storage.lead_handelser if h.get("thread_id") == trad["id"]]
    assert typer.count("mote_andrat") == 3
    # Inget mer att läsa av för ett avbokat möte.
    assert await avlasning.las_av(storage, nu=NU) == []


async def test_avlasningen_laser_inget_i_en_spegel(storage, kund, pahittad, bokat):
    storage.spegel_info = AsyncMock(return_value={"lage": "envags"})
    assert await avlasning.las_av(storage, nu=NU) == []


async def test_tidsforslagen_undviker_vardens_upptagna_tider(storage, kund, pahittad):
    await _koppla(storage, kund, kund.anvandare[0]["user_id"])
    kund.anvandare[0]["roll"] = "owner"
    installningar = moten.normalisera({})
    fran = datetime(2026, 12, 7, 8, 0, tzinfo=timezone.utc)  # en måndag
    utan = moten.foresla_tider(installningar, fran=fran)
    forsta = utan[0]
    pahittad.upptaget = [Upptagen(start=forsta[0], slut=forsta[1])]
    vardens = await utskick.vardens_koppling(storage, kund.id)
    upptaget = await utskick.vardens_upptagna(storage, kund.id, vardens, fran=fran)
    assert upptaget == [(forsta[0], forsta[1])]
    med = moten.foresla_tider(installningar, fran=fran, upptaget=upptaget)
    assert forsta not in med and len(med) == 3
    assert all(not (a < forsta[1] and forsta[0] < b) for a, b in med)


async def test_motesvarden_ar_den_valda_annars_agaren(storage, kund):
    anna, bo = kund.anvandare[0], kund.anvandare[1]
    anna["roll"] = "owner"
    assert await utskick.vard_for(storage, kund.id) == anna["user_id"]
    await storage.set_agent_settings(kund.id, agent_type="leads", settings={"moten": {"vard_user_id": bo["user_id"]}})
    assert await utskick.vard_for(storage, kund.id) == bo["user_id"]
    # En vald värd som lämnat arbetsytan: ägaren igen.
    storage.notismottagare[kund.id] = [anna]
    assert await utskick.vard_for(storage, kund.id) == anna["user_id"]
