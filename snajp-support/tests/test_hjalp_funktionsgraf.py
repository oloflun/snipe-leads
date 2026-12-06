"""Hjälpens artiklar mot funktionsgrafen (planen docs/crm/plan-2026-12-04/PLAN-STORA-DELAR.md, del J2).

Grafen skrivs ur webbens register (lib/crm/funktionsgraf.ts, scripts/funktionsgraf.mjs) till
app/tenants/funktionsgraf.json, och lib/crm/funktionsgraf.test.ts fäller när filen avviker.
Här hålls hjälpens sida:

  * Varje plats en kund kan stå på har en artikel, och varje artikels nod finns (åt båda
    hållen, som sidtabellen mot ruttkatalogen).
  * Sidtabellen (CRM_SIDOR) är grafens.
  * Plattformsadminens artiklar är märkta och lämnas bara ut när lägesbilden säger
    plattformsadmin.
  * Varje artikel bär ett kontrolltal över sina noder. Ändras en nod faller testet tills
    artikeln lästs om och talet förts in: det fångar ett ändrat villkor som inte bytt namn.
"""

from __future__ import annotations

import functools
from unittest.mock import AsyncMock, patch

import pytest

from app.config import get_settings
from app.storage.memory import MemoryStorage
from app.tenants import egen_kb, hjalp_funktionsgraf, snajp_hjalp
from app.tenants.snajp_hjalp_crm import PRODUKTHJALP_CRM
from tests.sokfragor import HJALPFRAGOR

BUNDNA = [a for a in snajp_hjalp.KB_ARTICLES if a.get("noder")]
ADMIN = [a for a in BUNDNA if a.get("bara_plattformsadmin")]


@pytest.fixture
def anyio_backend():
    return "asyncio"


def test_grafen_finns_och_bar_platserna():
    ider = {n["id"] for n in hjalp_funktionsgraf.noder()}
    assert {"vy:oversikt", "vy:leads/utkast", "installning:iris", "kategori:leads", "paket:duo"} <= ider
    assert hjalp_funktionsgraf.kundnoder() and hjalp_funktionsgraf.adminnoder()


def test_varje_artikel_om_snajp_crm_ar_bunden_till_grafen():
    assert all(a.get("noder") for a in PRODUKTHJALP_CRM), [a["title"] for a in PRODUKTHJALP_CRM if not a.get("noder")]


def test_varje_plats_for_kunder_har_en_artikel_och_varje_artikel_en_plats():
    beskrivna = {n for a in BUNDNA for n in a["noder"]}
    saknas = [n["id"] for n in hjalp_funktionsgraf.kundnoder() if n["id"] not in beskrivna]
    assert not saknas, f"Platser utan artikel i hjälpen: {saknas}. Skriv en artikel i snajp_hjalp_crm.py."
    for artikel in BUNDNA:
        okanda = [n for n in artikel["noder"] if hjalp_funktionsgraf.nod(n) is None]
        assert not okanda, f"{artikel['title']!r} pekar på noder som inte finns i grafen: {okanda}"


def test_plattformsadminens_platser_har_markta_artiklar():
    admin = {n["id"] for n in hjalp_funktionsgraf.adminnoder()}
    assert admin <= {n for a in ADMIN for n in a["noder"]}, "en plattformsadmins sida saknar artikel"
    for artikel in BUNDNA:
        bara_admin = all(n in admin for n in artikel["noder"])
        assert bool(artikel.get("bara_plattformsadmin")) == bara_admin, (
            f"{artikel['title']!r}: en artikel om plattformsadminens sidor ska vara märkt bara_plattformsadmin, "
            "och en artikel om kundernas sidor får inte beskriva adminens."
        )


@pytest.mark.parametrize("artikel", BUNDNA, ids=lambda a: a["title"])
def test_artikeln_ar_last_mot_sina_noder(artikel):
    nu = hjalp_funktionsgraf.kontrolltal(artikel["noder"])
    assert artikel.get("kontrolltal") == nu, (
        f"Noderna för {artikel['title']!r} har ändrats i funktionsgrafen (ett krav, en kod, en plats i menyn). "
        f"Läs om artikeln mot vyn och rätta texten, och för sedan in kontrolltal {nu!r} i snajp_hjalp_crm.py."
    )


def test_en_andrad_nod_faller_artikeln(monkeypatch):
    """Ett nytt krav på en vy, utan namnbyte: etikettestet ser det inte, kontrolltalet gör det."""
    artikel = next(a for a in BUNDNA if a["noder"] == ("vy:leads/utkast",))
    fore = hjalp_funktionsgraf.kontrolltal(artikel["noder"])
    andrad = {**hjalp_funktionsgraf.nod("vy:leads/utkast"), "kraver": {"produkt": "leads", "tillagg": "crm"}}
    monkeypatch.setattr(hjalp_funktionsgraf, "nod", lambda i: andrad if i == "vy:leads/utkast" else None)
    assert hjalp_funktionsgraf.kontrolltal(artikel["noder"]) != fore


def test_sidtabellen_ar_grafens():
    assert snajp_hjalp.CRM_SIDOR == hjalp_funktionsgraf.crm_sidor()
    assert snajp_hjalp.CRM_SIDOR["leads/utkast"] == "Leads › Leads › Utkast"
    assert snajp_hjalp.CRM_SIDOR["admin/kunder"] == "Plattform › Kunder"
    # Kontots sektioner har inget eget sidnamn: de heter Inställningar.
    assert "installningar/plan" not in snajp_hjalp.CRM_SIDOR


def test_en_artikel_utan_text_far_skelettet_ur_grafen():
    admin = ADMIN[0]
    assert admin["content"].startswith("Plattform är en del i menyn")
    assert "syns bara för Snajps plattformsadmin" in admin["content"]
    kalender = hjalp_funktionsgraf.skelett(("vy:kalender",))
    assert "Kalender står i menyn under Kunder." in kalender
    assert "Leads eller tillägget Snajp CRM" in kalender
    assert "/dashboard" not in kalender and "kod:" not in kalender


def test_urvalet_lamnar_adminens_artiklar_bara_till_plattformsadmin():
    alla = snajp_hjalp.KB_ARTICLES
    titel = ADMIN[0]["title"]
    for lage in (None, {"roll": "lasare"}, {"roll": "agare"}, {"roll": "medlem"}):
        assert titel not in {a["title"] for a in snajp_hjalp.urval(alla, snajp_hjalp.CRM, lage)}
        assert titel not in {a["title"] for a in snajp_hjalp.urval(alla, None, lage)}
    assert titel in {a["title"] for a in snajp_hjalp.urval(alla, snajp_hjalp.CRM, {"roll": "plattformsadmin"})}
    # Det andra gränssnittets artiklar går fortfarande bort.
    klassiska = {a["title"] for a in alla if a.get("yta") == snajp_hjalp.KLASSISK}
    assert not klassiska & {a["title"] for a in snajp_hjalp.urval(alla, snajp_hjalp.CRM, {"roll": "plattformsadmin"})}


NYA = [f for f in HJALPFRAGOR if f[2] in {
    "Snajp CRM: Att göra, det som väntar på ditt beslut",
    "Snajp CRM: Starta provperioden, från testkonto till alla funktioner",
}]


def test_de_nya_artiklarna_har_fragor_i_sokprovet():
    assert len(NYA) >= 4


@pytest.mark.anyio
@pytest.mark.parametrize(("sida", "fraga", "vantad"), NYA)
async def test_en_fraga_om_en_ny_artikel_hittar_den(sida, fraga, vantad):
    """Minnets sökning räknar gemensamma ord; databasens fulltext prövas med samma frågor i
    tests/db/test_hjalp_kb_sok.py (CI) och lokalt i scripts/hjalp_sokprov.py."""
    from app.agent.support_agent import _sok_kb

    storage = MemoryStorage()
    await snajp_hjalp.seed_hjalp(storage)
    tenant = await egen_kb.kund_med_slug(storage, get_settings().hjalp_tenant_slug)
    yta, sidnamn = snajp_hjalp.plats(sida)
    ord_ = snajp_hjalp.sokord(sidnamn)
    traffar = await _sok_kb(
        storage, tenant["id"], f"{fraga} {ord_}".strip(), urval=functools.partial(snajp_hjalp.urval, yta=yta)
    )
    assert vantad in [a["title"] for a in traffar]


@pytest.mark.anyio
async def test_agenten_ser_adminens_artikel_bara_som_plattformsadmin():
    from app.agent.support_agent import run_support_agent
    from tests.agent.test_support_eskalering import _LLM

    storage = MemoryStorage()
    await snajp_hjalp.seed_hjalp(storage)
    hjalp = await egen_kb.kund_med_slug(storage, get_settings().hjalp_tenant_slug)

    async def prompt(roll: str) -> str:
        llm = _LLM()
        with patch("app.agent.step_runner.get_llm_client", return_value=llm), patch(
            "app.agent.support_agent.classify_cancellation_risk", new=AsyncMock(return_value=(0.0, 0.0))
        ):
            await run_support_agent(
                storage, hjalp["id"], message="Var hittar jag Paket och avtal och Logg under Plattform?", subject="",
                channel="web", customer_email="00000000-0000-4000-8000-000000000003@kund.snajp.se",
                customer_name="Kim", attachments=[], sida="/dashboard",
                lage={"produkter": ["leads"], "tillagg": [], "roll": roll, "testkonto": False, "vy": "kund",
                      "sprak": "sv", "sidan": {}, "paneler": []},
            )
        return "\n".join(t for texter in llm.user_by_skill.values() for t in texter)

    assert ADMIN[0]["title"] not in await prompt("agare")
    assert ADMIN[0]["title"] in await prompt("plattformsadmin")
