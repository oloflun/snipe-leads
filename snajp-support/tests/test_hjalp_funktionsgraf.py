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
from tests.sokfragor import HJALPFRAGOR, VAGFACIT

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
    # Skelettet bär orden på skärmen, inte registrets namn: Admin-översikten står överst som Översikt.
    admin_oversikt = hjalp_funktionsgraf.skelett(("vy:admin",))
    assert "Admin-översikt står överst i menyn, som Översikt" in admin_oversikt
    assert "under Plattform" not in admin_oversikt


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


# --- Vägarna, lägena och talen (planen för den autonoma supportagenten, fas 7) ----------------------
CRM_ARTIKLAR = [a for a in snajp_hjalp.KB_ARTICLES if a.get("yta") == snajp_hjalp.CRM]
UR_GRAFEN = [a for a in snajp_hjalp.KB_ARTICLES if a.get("ur_grafen")]


@pytest.mark.parametrize(("svar", "haller"), VAGFACIT, ids=[s for s, _ in VAGFACIT])
def test_hjalpagentens_facit_faller_ett_svar_med_en_vag_utanfor_grafen(svar, haller):
    okanda = hjalp_funktionsgraf.okanda_vagar(svar)
    assert (not okanda) == haller, f"{svar!r}: {okanda or 'varje väg står i grafen'}"


def test_facit_bar_bade_svar_som_haller_och_svar_som_falls():
    assert sum(h for _, h in VAGFACIT) >= 5 and sum(not h for _, h in VAGFACIT) >= 5


@pytest.mark.parametrize("artikel", CRM_ARTIKLAR, ids=lambda a: a["title"])
def test_varje_vag_i_en_artikel_om_snajp_crm_star_i_grafen(artikel):
    """Artiklarna är det hjälpagenten upprepar: en väg i dem som grafen inte kan belägga är en väg ur minnet."""
    okanda = hjalp_funktionsgraf.okanda_vagar(f"{artikel['title']}\n{artikel['content']}")
    assert not okanda, f"{artikel['title']!r} beskriver vägar som inte står i funktionsgrafen: {okanda}"


def test_varje_vag_grafen_bar_haller_i_varje_lage_och_pa_bada_spraken():
    for n in hjalp_funktionsgraf.noder():
        for lage in (n.get("vagar") or {}):
            for sprak in ("sv", "en"):
                svar = f"Gå till {hjalp_funktionsgraf.vagtext(n['id'], lage, sprak)}."
                assert not hjalp_funktionsgraf.okanda_vagar(svar), (n["id"], lage, sprak)


def test_vagarna_skiljer_lagena_at():
    v = hjalp_funktionsgraf.vagtext
    assert v("vy:oversikt", "kund") == "Översikt" and v("vy:oversikt", "admin") == "Arbetsytan"
    assert v("vy:admin/kunder", "kund") is None and v("vy:admin/kunder", "kundbesok") == "Plattform › Kunder"
    assert v("vy:leads/samtal", "mobil") == "Öppna navigering › Leads › Konversationer › Samtal"
    assert v("installning:team", "kundbesok") is None and v("installning:team", "kund") == "Inställningar › Team"
    # Två poster heter Kunder (underlagets Ä17): grafen säger det.
    assert hjalp_funktionsgraf.nod("vy:admin/kunder")["sammaOrd"] == ["kategori:kunder"]


def test_kontrolltalet_raknar_inte_vagarna(monkeypatch):
    """Vägarna prövas mot artiklarnas text ovan. Kontrolltalet fäller ett ändrat krav, inte en ny väg."""
    nu = hjalp_funktionsgraf.nod("vy:leads/utkast")
    fore = hjalp_funktionsgraf.kontrolltal(("vy:leads/utkast",))
    ny_vag = {**nu, "vagar": {"kund": [{"sv": "Någon", "en": "Some"}]}}
    monkeypatch.setattr(hjalp_funktionsgraf, "nod", lambda i: ny_vag)
    assert hjalp_funktionsgraf.kontrolltal(("vy:leads/utkast",)) == fore
    monkeypatch.setattr(hjalp_funktionsgraf, "nod", lambda i: {**nu, "kraver": {"produkt": "support"}})
    assert hjalp_funktionsgraf.kontrolltal(("vy:leads/utkast",)) != fore


def test_varje_tal_i_grafen_forklaras_i_en_artikel():
    texter = "\n".join(a["content"] for a in UR_GRAFEN)
    for t in hjalp_funktionsgraf.tal():
        assert f"{t['etikett']['sv']}: {t['raknar']['sv']}" in texter, t["id"]
        for rad in t["rader"]:
            vag = hjalp_funktionsgraf.vagtext(rad["nod"], "kund") or hjalp_funktionsgraf.vagtext(rad["nod"], "admin")
            assert vag in texter, (t["id"], rad["nod"])


def test_talet_som_inte_gick_att_hitta_har_sina_rader():
    """Underlagets Ä21: talet efter "av" på Leads-översikten är Att bearbeta och Bearbetade tillsammans."""
    leads = next(a for a in UR_GRAFEN if a["ur_grafen"] == ("tal", "vy:leads"))["content"]
    assert "Leads › Leads, vyn Att bearbeta" in leads and "Leads › Leads, vyn Bearbetade" in leads


def test_artiklarna_ur_grafen_foljer_grafen(monkeypatch):
    graf = hjalp_funktionsgraf.graf()
    andrad = {**graf, "tal": [{**t, "raknar": {"sv": "Något annat.", "en": "Something else."}} if t["id"] == "tal:leads/svar" else t
                              for t in graf["tal"]]}
    monkeypatch.setattr(hjalp_funktionsgraf, "graf", lambda: andrad)
    assert "Svar, 4 veckor: Något annat." in hjalp_funktionsgraf.artikeltext(("tal", "vy:leads"))


def test_lagena_for_kunden_och_for_adminen_halls_isar():
    kund = next(a for a in UR_GRAFEN if a["ur_grafen"] == ("lagen", ("kund", "mobil")))
    admin = next(a for a in UR_GRAFEN if a["ur_grafen"] == ("lagen", ("admin", "kundbesok")))
    assert not kund.get("bara_plattformsadmin") and "Plattform" not in kund["content"]
    assert "Öppna navigering" in kund["content"] and "Sök eller hoppa till" in kund["content"]
    assert admin.get("bara_plattformsadmin") is True
    assert "Plattform › Kunder" in admin["content"] and "Avsluta besöket" in admin["content"]
    assert admin["title"] not in {a["title"] for a in snajp_hjalp.urval(snajp_hjalp.KB_ARTICLES, snajp_hjalp.CRM, {"roll": "agare"})}
    # Fråga först var kunden står (underlagets Ä17).
    assert "Fråga först vad som står överst i sidofältet" in kund["content"]
