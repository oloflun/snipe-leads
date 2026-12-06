"""Efterkontrollens lagring (P8, migration 190) i minnet. Samma beteende mot
Postgres prövas i tests/db/test_efterkontroll_db.py (CI-jobbet databas)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.storage.memory import MemoryStorage

TENANT = "00000000-0000-4000-a000-0000000f0e02"
ANNAN = "00000000-0000-4000-a000-0000000f0e03"
pytestmark = pytest.mark.anyio

SPAR = {"v": 1, "nar": "fore_placering", "utfall": "mejl", "steg": [], "kostnad": {"sokningar": 0, "js_sidor": 0}}


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _ring(lager, tenant=TENANT, namn="Alfa Bygg AB", **profil):
    return await lager.create_prospect(
        tenant, company_name=namn, contact_email=None, origin="ring",
        profil={"orgnr": "556000-0001", "contact_phone": "031-12 34 56", **profil},
    )


async def test_sparet_och_falten_skrivs_pa_prospektet():
    lager = MemoryStorage()
    p = await _ring(lager)
    await lager.spara_kontaktspar(
        TENANT, prospect_id=p["id"], spar=SPAR,
        falt={"website": "https://alfabygg.se", "contact_email": "info@alfabygg.se", "contact_phone": "", "origin": "iris"},
    )
    rad = await lager.get_prospect(TENANT, p["id"])
    assert rad["kontaktspar"] == SPAR
    assert rad["efterkontroll_at"]
    assert (rad["website"], rad["contact_email"]) == ("https://alfabygg.se", "info@alfabygg.se")
    # Tomt skriver aldrig över, och bara kontaktfälten får skrivas.
    assert rad["contact_phone"] == "031-12 34 56"
    assert rad["origin"] == "ring"


async def test_exakt_ett_id():
    lager = MemoryStorage()
    with pytest.raises(ValueError):
        await lager.spara_kontaktspar(TENANT, spar=SPAR)
    with pytest.raises(ValueError):
        await lager.spara_kontaktspar(TENANT, prospect_id="a", item_id="b", spar=SPAR)


async def test_listraden_bar_sparet_fran_start_och_efter_uppdatering():
    lager = MemoryStorage()
    lista = await lager.create_lead_list(TENANT, titel="Ej kvalificerade, Iris", icp={}, antal=1)
    rad = await lager.add_lead_list_item(
        TENANT, list_id=lista["id"], company_name="Beta AB", signal="listspar", kontaktspar=SPAR
    )
    assert rad["kontaktspar"] == SPAR and rad["efterkontroll_at"]
    await lager.spara_kontaktspar(TENANT, item_id=rad["id"], spar={**SPAR, "nar": "dagligt"},
                                  falt={"contact_email": "info@beta.se"})
    [ut] = await lager.list_lead_list_items(TENANT, lista["id"])
    assert ut["kontaktspar"]["nar"] == "dagligt"
    assert ut["contact_email"] == "info@beta.se"


async def test_urvalet_tar_ringprospekt_och_listspar_aldrig_kontrollerade_forst():
    lager = MemoryStorage()
    nu = datetime.now(timezone.utc)
    gammal = await _ring(lager, namn="Gammal AB")
    farsk = await _ring(lager, namn="Färsk AB", orgnr="556000-0002")
    aldrig = await _ring(lager, namn="Aldrig AB", orgnr="556000-0003")
    avslutad = await _ring(lager, namn="Klar AB", orgnr="556000-0004")
    await lager.update_prospect(TENANT, avslutad["id"], status="lost")
    arkiverad = await _ring(lager, namn="Arkiv AB", orgnr="556000-0005")
    await lager.arkivera_prospekt(TENANT, [arkiverad["id"]], arkivera=True)
    iris = await lager.create_prospect(TENANT, company_name="Iris AB", origin="iris", profil={"orgnr": "556000-0006"})
    await lager.spara_kontaktspar(TENANT, prospect_id=gammal["id"], spar=SPAR)
    await lager.spara_kontaktspar(TENANT, prospect_id=farsk["id"], spar=SPAR)
    # Gammal kontrollerades för 20 dagar sedan.
    for p in lager.prospects[TENANT]:
        if p["id"] == gammal["id"]:
            p["efterkontroll_at"] = (nu - timedelta(days=20)).isoformat()

    skarp = await lager.create_lead_list(TENANT, titel="Ej kvalificerade, Iris", icp={}, antal=2)
    prov = await lager.create_lead_list(TENANT, titel="Ringlista, Iris", icp={}, antal=1, is_test=True)
    rad = await lager.add_lead_list_item(TENANT, list_id=skarp["id"], company_name="Lista AB", signal="listspar")
    await lager.add_lead_list_item(TENANT, list_id=skarp["id"], company_name="Annan signal AB", signal="jobtech")
    await lager.add_lead_list_item(TENANT, list_id=prov["id"], company_name="Prov AB", signal="ring")
    await _ring(lager, tenant=ANNAN, namn="Annan kund AB")

    fonster = nu - timedelta(days=90)
    urval = await lager.efterkontroll_urval(TENANT, aldre_an=nu - timedelta(days=1), skapad_efter=fonster, limit=10)
    namn = [(r["typ"], r["company_name"]) for r in urval]
    # Ingen periodisk omkontroll (INV-DATA-005): Gammal AB:s kontroll var hel
    # och tas aldrig om, hur gammal den än är.
    assert set(namn) == {("prospekt", "Aldrig AB"), ("listrad", "Lista AB")}
    assert {r["id"] for r in urval} == {aldrig["id"], rad["id"]}
    assert iris["id"] not in {r["id"] for r in urval}
    # Ett spår som ber om ett nytt försök tas, och det äldst kontrollerade sist.
    await lager.spara_kontaktspar(TENANT, prospect_id=gammal["id"], spar={**SPAR, "omprova": True, "dagliga": 1})
    for p in lager.prospects[TENANT]:
        if p["id"] == gammal["id"]:
            p["efterkontroll_at"] = (nu - timedelta(days=20)).isoformat()
    urval = await lager.efterkontroll_urval(TENANT, aldre_an=nu - timedelta(days=1), skapad_efter=fonster, limit=10)
    assert [r["company_name"] for r in urval][-1] == "Gammal AB"
    # ... men inte en tredje gång.
    await lager.spara_kontaktspar(TENANT, prospect_id=gammal["id"], spar={**SPAR, "omprova": True, "dagliga": 2})
    urval = await lager.efterkontroll_urval(TENANT, aldre_an=nu + timedelta(minutes=1), skapad_efter=fonster, limit=10)
    assert "Gammal AB" not in [r["company_name"] for r in urval]
    # Utanför fönstret tas ingenting.
    assert await lager.efterkontroll_urval(TENANT, aldre_an=nu, skapad_efter=nu + timedelta(minutes=1), limit=10) == []
    assert len(await lager.efterkontroll_urval(TENANT, aldre_an=nu, skapad_efter=fonster, limit=1)) == 1
    assert await lager.efterkontroll_urval(TENANT, aldre_an=nu, skapad_efter=fonster, limit=0) == []


async def test_svepet_fyller_bara_tomma_kontaktfalt():
    """Ringprospektets nummer skrivs aldrig över av svepet (granskningen
    2026-12-05); en tom adress fylls."""
    lager = MemoryStorage()
    p = await _ring(lager)
    await lager.spara_kontaktspar(
        TENANT, prospect_id=p["id"], spar=SPAR,
        falt={"contact_phone": "070-999 99 99", "contact_email": "info@alfabygg.se"},
    )
    rad = await lager.get_prospect(TENANT, p["id"])
    assert (rad["contact_phone"], rad["contact_email"]) == ("031-12 34 56", "info@alfabygg.se")
    await lager.spara_kontaktspar(TENANT, prospect_id=p["id"], spar=SPAR, falt={"contact_email": "ny@alfabygg.se"})
    assert (await lager.get_prospect(TENANT, p["id"]))["contact_email"] == "info@alfabygg.se"


async def test_dagstaket_raknar_bara_dagliga_kontroller():
    lager = MemoryStorage()
    nu = datetime.now(timezone.utc)
    a = await _ring(lager, namn="A AB")
    b = await _ring(lager, namn="B AB", orgnr="556000-0009")
    await lager.spara_kontaktspar(TENANT, prospect_id=a["id"], spar={**SPAR, "nar": "dagligt"})
    await lager.spara_kontaktspar(TENANT, prospect_id=b["id"], spar=SPAR)
    assert await lager.efterkontroll_antal_sedan(TENANT, nu - timedelta(hours=1)) == 1
    assert await lager.efterkontroll_antal_sedan(ANNAN, nu - timedelta(hours=1)) == 0
