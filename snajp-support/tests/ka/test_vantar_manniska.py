"""Läget `vantar_manniska`, dirigentens sida (planen 2026-12-13, uppgift 5.3).

En ändring i backendens profil slås aldrig ihop av dirigenten. Ändringsbegäran öppnas och
förhandsmiljön byggs som för en rättning i gränssnittet, men sedan väntar varvet på en
människa: kunden ser Rättning pågår, och adminen ser en rad "väntar på dig" med länken. Slår en
människa ihop går varvet vidare som efter en vanlig ihopslagning. Stänger hon den utan att slå
ihop går ärendet till en människa med överlämningskortet. Efter sju dagar utan något av det
lämnas ärendet över med ett eget skäl, som inte räknas mot säkringen.

Inget här når nätet eller en modell: motparterna är påhittade (`app/ka/pahittade.py`).
"""

from __future__ import annotations

from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from app.api.plattformsarenden import andringsbegarans_adress, kavy_admin, kavy_kund
from app.ka import dirigent as d
from app.ka import overlamning
from app.ka.motparter import Andring, Granskning
from tests.ka.test_dirigent import (
    APPENS_BAS, APPFIL, BACKEND_PA, FALT, PA, Prov, _backend_till_grinden, _ett_varv_till_kunden, backenddiff,
)

PREVIEW = "https://forhand-exempel.invalid"


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _backend_till_forhandsvisningen(p: Prov, *, pr: int = 23, settings=BACKEND_PA,
                                          sista=None) -> tuple[dict, dict]:
    """Ett backendärende genom grinden, granskningen (provet föll först) och publiceringen, tills
    förhandsmiljön svarat. `settings` gäller rundorna efter grinden, `sista` den sista."""
    p.m.github.filer[APPFIL] = APPENS_BAS
    a = await p.s.skapa_plattformsarende(FALT)
    v = await _backend_till_grinden(p, a, BACKEND_PA, backenddiff())
    assert v["lage"] == "granskas", v.get("grind_utslag")
    p.m.claude.granskningar[v["granskorning"]] = Granskning(
        "ja", andring_sha256=v["andring_sha256"], vyer=("okand",), prov_forst="faller_forst")
    await p.kor(settings=settings)  # granskarens ja -> publiceras, publiceringen startas
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "publiceras", v
    p.publicerad(v["gren"], pr=pr, version="c-b1")
    await p.kor(settings=settings)  # ändringsbegäran öppen och grön -> förhandsvisning
    p.m.railway.adresser[a["id"]] = PREVIEW
    await p.kor(settings=sista or settings)  # förhandsmiljön svarar
    return a, (await p.varv(a["id"]))[-1]


def _ihopslagningar(p: Prov) -> list[dict]:
    return [k for namn, k in p.m.github.anrop if namn == "sla_ihop"]


@pytest.mark.anyio
async def test_en_backendandring_vantar_pa_en_manniska_och_slas_aldrig_ihop_av_dirigenten():
    p = Prov()
    a, v = await _backend_till_forhandsvisningen(p)
    assert v["lage"] == "vantar_manniska" and v["andringsbegaran"] == 23
    assert v["forhandsvisning_url"] == PREVIEW
    assert _ihopslagningar(p) == []
    # Kunden ser Rättning pågår, utan förhandsvisning: ingenting är ihopslaget än.
    arende = await p.arende(a["id"])
    assert arende["status"] == "rattning_pagar" and not arende.get("testversion_url")
    assert kavy_kund(await p.varv(a["id"]))["i_forhandsvisning"] is False
    # Plattformsadmin aviseras en gång att ärendet väntar på en människa.
    assert p.aviseringar == [(a["nummer"], "vantar_manniska")]
    # Rundorna efter läser ändringsbegäran och väntar: ingen ihopslagning, ingen ny avisering,
    # och lägets tidsgräns för en körning (en timme för merge) gäller inte en människa.
    sedan = datetime.fromisoformat(v["updated_at"])
    for timmar in (1, 24, 24 * 6):
        await p.kor(nu=sedan + timedelta(hours=timmar))
    assert (await p.varv(a["id"]))[-1]["lage"] == "vantar_manniska"
    assert _ihopslagningar(p) == [] and p.aviseringar == [(a["nummer"], "vantar_manniska")]


@pytest.mark.anyio
async def test_en_manniska_som_slar_ihop_ger_en_vanlig_merge_ocksa_med_egna_andringar():
    p = Prov()
    a, v = await _backend_till_forhandsvisningen(p)
    # Människan lade till en commit innan hon slog ihop: versionen är en annan, och det är hennes val.
    p.m.github.andringar[23] = Andring(version="c-b2", kontroller="grona", oppen=False, ihopslagen=True)
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "hos_kunden" and v["version"] == "c-b1"
    arende = await p.arende(a["id"])
    assert arende["status"] == "redo_att_testa" and arende["testversion_url"] == PREVIEW
    assert _ihopslagningar(p) == [] and p.aviseringar == [(a["nummer"], "vantar_manniska")]


@pytest.mark.anyio
async def test_en_stangd_andringsbegaran_lamnar_arendet_till_en_manniska_med_kortet():
    p = Prov()
    a, v = await _backend_till_forhandsvisningen(p)
    p.m.github.andringar[23] = Andring(version="c-b1", kontroller="grona", oppen=False, ihopslagen=False)
    await p.kor()
    varven = await p.varv(a["id"])
    assert (varven[-1]["lage"], varven[-1]["eskalering"]) == ("eskalerad", "andringsbegaran_stangd")
    arende = await p.arende(a["id"])
    assert arende["status"] == "undersoks" and not arende.get("testversion_url")
    assert p.aviseringar == [(a["nummer"], "vantar_manniska"), (a["nummer"], "andringsbegaran_stangd")]
    kort = overlamning.kort(arende, varven, [], settings=SimpleNamespace(granskare_pa=True))
    assert kort is not None and kort["skal"] == "andringsbegaran_stangd" and kort["steg"] == "ta_rattningen"
    assert _ihopslagningar(p) == []


@pytest.mark.anyio
async def test_sju_dagar_utan_svar_lamnar_over_med_ett_eget_skal_som_inte_stannar_agenten():
    p = Prov()
    a, v = await _backend_till_forhandsvisningen(p)
    sedan = datetime.fromisoformat(v["updated_at"])
    await p.kor(nu=sedan + timedelta(days=6, hours=23))
    assert (await p.varv(a["id"]))[-1]["lage"] == "vantar_manniska"
    await p.kor(nu=sedan + timedelta(days=7, minutes=1))
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["eskalering"]) == ("eskalerad", "vantade_for_lange")
    # Säkringen räknar körningar som dött, inte en människa som inte hunnit.
    assert not d.sakringen_har_gatt([v, v, v], fel_i_rad=3)
    assert _ihopslagningar(p) == []


@pytest.mark.anyio
async def test_brytaren_av_efter_grinden_slar_anda_inte_ihop_en_backendandring():
    """Profilen räknas ur underlaget och brytaren, men grinden sparar den profil den prövade
    med: en ändring som gick igenom backendens profil väntar alltid på en människa."""
    p = Prov()
    a, v = await _backend_till_forhandsvisningen(p, sista=PA)  # brytaren är av när förhandsmiljön svarar
    assert v["grind_utslag"]["profil"] == "backend"
    assert v["lage"] == "vantar_manniska" and _ihopslagningar(p) == []


@pytest.mark.anyio
async def test_en_andring_i_granssnittet_slas_ihop_som_forut():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    await _ett_varv_till_kunden(p, a)
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "hos_kunden" and len(_ihopslagningar(p)) == 1
    assert v["grind_utslag"]["profil"] == "granssnitt"
    assert all(kod != "vantar_manniska" for _, kod in p.aviseringar)


@pytest.mark.anyio
async def test_en_aterstallning_av_en_backendandring_vantar_ocksa_pa_en_manniska():
    """En återställning kör ingen agent och ingen grind, men den rör samma filer: källvarvets
    profil avgör."""
    p = Prov()
    a, v = await _backend_till_forhandsvisningen(p)
    p.m.github.andringar[23] = Andring(version="c-b2", kontroller="grona", oppen=False, ihopslagen=True)
    await p.kor()
    assert (await p.varv(a["id"]))[-1]["lage"] == "hos_kunden"
    # Kunden säger att det blev sämre: ett återställningsvarv, utan agent och utan grind.
    await p.s.andra_plattformsarende(a["id"], status="rattning_pagar", kraver_status=("redo_att_testa",),
                                     handelse={"typ": "utslag_samre", "meddelande": None, "synlig_for_kund": True,
                                               "aktor": "kund"})
    await p.kor()  # ett återställningsvarv i publiceras
    await p.kor()  # förra varvets fil publiceras baklänges
    v = (await p.varv(a["id"]))[-1]
    assert (v["slag"], v["lage"]) == ("aterstallning", "publiceras") and not v.get("grind_utslag")
    p.publicerad(d.gren_for(a["nummer"], 2), pr=24, version="r-1")
    await p.kor()  # ändringsbegäran öppen och grön -> förhandsvisning
    await p.kor()  # förhandsmiljön svarar
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "vantar_manniska" and _ihopslagningar(p) == []
    # En människa slår ihop: återställningen slutar som förut, hos en människa.
    p.m.github.andringar[24] = Andring(version="r-1", kontroller="grona", oppen=False, ihopslagen=True)
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["eskalering"]) == ("aterstalld", "aterstalld")


# -- Adminens rad -----------------------------------------------------------------------------


def test_adminens_varv_bar_lanken_till_andringsbegaran_bara_med_ett_giltigt_repo():
    varv = [{"varv": 1, "lage": "vantar_manniska", "andringsbegaran": 23}]
    [rad] = kavy_admin(varv, repo="exempel-org/exempel-repo")
    assert rad["andringsbegaran_url"] == "https://github.com/exempel-org/exempel-repo/pull/23"
    assert kavy_admin(varv, repo="")[0]["andringsbegaran_url"] is None
    assert kavy_admin([{**varv[0], "andringsbegaran": None}], repo="a/b")[0]["andringsbegaran_url"] is None
    for fel in ("utan-snedstreck", "a/b/c", "a/b?x=1", "https://ond.example/a/b", "a b/c", "../a/b"):
        assert andringsbegarans_adress(fel, 23) is None, fel
    assert andringsbegarans_adress("a/b", 0) is None and andringsbegarans_adress("a/b", True) is None


def test_adminens_varv_bar_kunskapsfilens_lage_och_andringsbegaran_utan_annat():
    """Kunskapsfilen (uppgift 5.5) på varvets rad: läget, numret och länken, byggd som
    rättningens. Inga brister, ingen kontrollsumma och ingen gren: bara det raden visar."""
    kunskap = {"lage": "vantar_manniska", "sha256": "a" * 64, "brister": [{"regel": "r", "var": "v"}],
               "arende": "F-0001", "varv": 1, "gren": "ka/f-0001-kunskap", "andringsbegaran": 24,
               "version": "b" * 40, "ihopslagen_version": None, "ihopslagen_at": None}
    [rad] = kavy_admin([{"varv": 1, "lage": "hos_kunden", "andringsbegaran": 23, "kunskap": kunskap}],
                       repo="exempel-org/exempel-repo")
    assert rad["kunskap"] == {
        "lage": "vantar_manniska", "andringsbegaran": 24,
        "andringsbegaran_url": "https://github.com/exempel-org/exempel-repo/pull/24",
    }
    # Utan kunskapsfil, och före publiceringen (inget nummer än): ingen länk.
    assert kavy_admin([{"varv": 1, "lage": "kodar"}], repo="a/b")[0]["kunskap"] is None
    [falld] = kavy_admin([{"varv": 1, "lage": "kodar", "kunskap": {"lage": "falld", "brister": []}}], repo="a/b")
    assert falld["kunskap"] == {"lage": "falld", "andringsbegaran": None, "andringsbegaran_url": None}
    # Ett läge som inte är kunskapsfilens visas inte.
    assert kavy_admin([{"varv": 1, "lage": "kodar", "kunskap": {"lage": "okant"}}], repo="a/b")[0]["kunskap"] is None
