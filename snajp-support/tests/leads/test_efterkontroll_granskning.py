"""Granskningen av P8 (2026-12-05): de bevisade felen som tester.

Varje fall återskapar ett fel som granskaren visade med en körning (fall A–I
i granskningens prov). Facitfallen med samma mönster står också i
fixtures/efterkontroll_facit_2026-12-05.json, så att grinden håller dem.
"""

from __future__ import annotations

import pytest

from app.leads import efterkontroll
from tests.leads.test_efterkontroll_facit import PahittatNat, fall

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def _pa(monkeypatch):
    monkeypatch.setenv("LEADS_EFTERKONTROLL", "1")
    monkeypatch.delenv("EFTERKONTROLL_BETALT", raising=False)


def _sida(*delar: str) -> str:
    return "<html><body>" + "".join(delar) + "</body></html>"


async def _kontrollera(f: dict, **k) -> tuple[efterkontroll.Utfall, PahittatNat]:
    nat = PahittatNat(f)
    return await efterkontroll.kontrollera(f["kandidat"], nat=nat, budget=efterkontroll.Budget(), **k), nat


# -- Fynd 3: katalogsidan som sajt -------------------------------------------------


async def test_a_katalogsidan_ur_sokningen_godtas_aldrig():
    """Fall A: sökningen gav en katalogsida med sökväg som inte stod i
    discoverys lista; den godtogs och katalogens kundtjänstadress blev
    kontakten."""
    utfall, _nat = await _kontrollera(fall("katalog_via_sokningen"))
    assert utfall.webbplats is None and utfall.kontakt is None
    [sok] = [s for s in utfall.spar["steg"] if s["steg"] == "sokning"]
    assert sok["provat"][0]["utfall"] == "inte_bolagets"


async def test_a2_katalogsidan_gor_aldrig_bolaget_till_iris_kandidat(monkeypatch):
    """Fall A2: samma genom körningens väg (_komplettera_iris)."""
    from app.leads import discovery, katalog
    from app.leads.sources import merinfo as m

    async def _webbplats(k, *, betald=True, utom=frozenset()):
        return None

    async def _kontakt(webb, vd=None, **_k):
        return None

    async def _berika(k):
        return k

    monkeypatch.setattr(m, "_webbplats", _webbplats)
    monkeypatch.setattr(discovery, "hamta_person_kontakt", _kontakt)
    monkeypatch.setattr(katalog, "berika", _berika)
    f = fall("katalog_via_sokningen")
    monkeypatch.setattr(efterkontroll, "standardnat", PahittatNat(f))
    k = {**f["kandidat"], "vd_namn": "Test Testsson", "_epost": None, "website": None, "source_name": "allabolag"}
    listspar: list[dict] = []
    ut = await m._komplettera([k], 1, lage="iris", puls=None, listspar=listspar)
    assert ut == []
    assert [r["spar"] for r in listspar] == ["ring"]
    assert listspar[0]["contact_email"] is None


async def test_sokningens_traff_kraver_namnet_i_domanen():
    """Som merinfo._webbplats: ett varumärke utan namnet i domänen fälls,
    även när namnet och org.nr står på sidan."""
    utfall, _nat = await _kontrollera(fall("sokningen_ger_annat_varumarke"))
    assert utfall.webbplats is None
    [sok] = [s for s in utfall.spar["steg"] if s["steg"] == "sokning"]
    assert sok["provat"] == [{"url": "https://lasexperten.se", "utfall": "doman_utan_namn"}]


async def test_en_adress_med_sokvag_godtas_aldrig_som_sajtens_rot():
    f = {
        "kandidat": {"company_name": "Nordbygg AB", "orgnr": "559900-3131", "ort": "Umeå"},
        "register": {"hemsidor": ["https://www.byggfirman.se/kunder/nordbygg"]},
        "sidor": {"https://www.byggfirman.se/kunder/nordbygg": _sida(
            "<h1>Nordbygg AB</h1><p>Org.nr 559900-3131, Umeå. info@byggfirman.se</p>")},
    }
    utfall, nat = await _kontrollera(f)
    assert utfall.webbplats is None
    assert utfall.spar["steg"][0]["provat"] == [
        {"url": "https://www.byggfirman.se/kunder/nordbygg", "utfall": "inte_startsida"}
    ]
    assert nat.anrop["las"] == []


async def test_sajten_ur_sokningen_ger_aldrig_en_annan_domans_adress():
    """En sajt som kom ur sökningen: kontaktadressen måste ligga på sajtens
    egen domän (webbyråns eller hotellets adress i sidfoten är någon annans)."""
    f = {
        "kandidat": {"company_name": "Hammarby Låsservice AB", "orgnr": "559900-0707", "ort": "Stockholm"},
        "sok": "https://hammarbylas.se",
        "sidor": {"https://hammarbylas.se": _sida(
            "<h1>Hammarby Låsservice AB</h1><p>Låsöppning i Stockholm. Telefon 08-55 55 55</p>",
            "<p>Sajten byggd av Webbyrån, hej@webbyran.se</p>")},
    }
    utfall, _nat = await _kontrollera(f)
    assert utfall.webbplats == "https://hammarbylas.se"
    assert not (utfall.kontakt or {}).get("contact_email")
    assert utfall.spar["utfall"] != "mejl"


# -- Fynd 4: avvecklat bara på bolagets egen sida -----------------------------------


async def test_b_ett_annat_bolags_konkurssida_kastar_inte_vart_bolag():
    """Fall B: delnamnets domän var ett annat bolags konkurssida."""
    utfall, _nat = await _kontrollera(fall("tredje_parts_konkurs"))
    assert not utfall.avvecklat and utfall.spar["utfall"] != "avvecklat"
    rader = [r for s in utfall.spar["steg"] for r in s.get("provat") or []]
    assert {"url": "https://elresurser.se", "utfall": "fel_bolag"} in rader


async def test_b2_epostdomanens_nedlagda_sida_kastar_inte_vart_bolag():
    """Fall B2: e-postens domän (redovisningsbyrån) har lagt ner."""
    f = {
        "kandidat": {"company_name": "Hagens Åkeri AB", "orgnr": "559900-1919", "ort": "Sundsvall",
                     "_epost": "hagen@gamlabyran.se"},
        "sidor": {"https://gamlabyran.se": _sida(
            "<h1>Gamla Byrån</h1><p>Vi har lagt ner verksamheten. Tack för allt.</p>")},
    }
    utfall, _nat = await _kontrollera(f)
    assert not utfall.avvecklat


async def test_bolagets_egen_avvecklingssida_kastar_bolaget():
    utfall, _nat = await _kontrollera(fall("avvecklat"))
    assert utfall.avvecklat and utfall.spar["utfall"] == "avvecklat"


# -- Fynd 6: gissade domäner ----------------------------------------------------------


async def test_d_en_namne_pa_com_godtas_inte_pa_domannamnet():
    """Fall D: hela namnet på .com, utan org.nr och utan orten."""
    utfall, _nat = await _kontrollera(fall("namne_com"))
    assert utfall.webbplats is None


async def test_com_och_nu_godtas_med_namnet_och_orten():
    for fall_id, sajt in (("com", "https://fjallvindkonsult.com"), ("nu", "https://ekdalenstradgard.nu")):
        utfall, _nat = await _kontrollera(fall(fall_id))
        assert utfall.webbplats == sajt, fall_id


async def test_bindestrecket_kraver_namnet_och_orten():
    f = {
        "kandidat": {"company_name": "Nordkust Måleri AB", "orgnr": "559900-0404", "ort": "Umeå"},
        "sidor": {"https://nordkust-maleri.se": _sida("<h1>Nordkust Måleri</h1><p>Målare i Göteborg.</p>")},
    }
    utfall, _nat = await _kontrollera(f)
    assert utfall.webbplats is None


async def test_e_en_omdirigerad_gissning_far_ingen_betald_sida():
    """Fall E: gissningen svarade på HEAD med en omdirigering bort; den lästes
    med betald JavaScript och koncernens adress blev kontakten."""
    utfall, nat = await _kontrollera(fall("omdirigerad_gissning"))
    assert utfall.webbplats is None and utfall.kontakt is None
    assert nat.anrop["las_js"] == []
    assert utfall.spar["kostnad"]["js_sidor"] == 0


async def test_e2_en_gissning_last_med_javascript_kraver_namnet_och_orten():
    """Samma omdirigering som nätet inte ser: sidan läst med JavaScript bär
    orten men inte namnet, och godtas inte."""
    f = {**fall("omdirigerad_gissning"), "omdirigerade": {}, "levande": ["https://sveabygg.se"]}
    utfall, nat = await _kontrollera(f)
    assert nat.anrop["las_js"] == ["https://sveabygg.se"]
    assert utfall.webbplats is None


async def test_en_gissning_last_med_javascript_godtas_med_namnet_och_orten():
    utfall, nat = await _kontrollera(fall("javascript"))
    assert utfall.webbplats == "https://ljusgardenelektriska.se"
    assert len(nat.anrop["las_js"]) == 1


# -- Standardlägen: sökningen kostar bara när anropet gick iväg ----------------------


async def test_sokningen_kostar_bara_nar_anropet_gick_ivag():
    f = fall("ingenting")
    budget = efterkontroll.Budget(sokningar=5)
    nat = PahittatNat(f, sok_fel=efterkontroll.EJ_ANROPAD + "Ingen Gemini-nyckel")
    utfall = await efterkontroll.kontrollera(f["kandidat"], nat=nat, budget=budget)
    assert nat.anrop["sok"] == [f["kandidat"]["company_name"]]
    assert utfall.spar["kostnad"]["sokningar"] == 0 and budget.anvant["sokningar"] == 0
    assert {"steg": "sokning", "skal": "nyckel_saknas"} in utfall.spar["stangt"]


async def test_riktiga_natet_skiljer_ett_anrop_som_aldrig_gick_ivag(monkeypatch):
    from app.leads import discovery

    async def utan_nyckel(prompt: str) -> str:
        raise discovery.DiscoveryError("Ingen Gemini-nyckel, sokningen kan inte kora.")

    monkeypatch.setattr(discovery, "_gemini_med_sokning", utan_nyckel)
    url, fel = await efterkontroll.RiktigtNat().sok("Svea Elresurser AB", "Sundsvall")
    assert url is None and fel.startswith(efterkontroll.EJ_ANROPAD)

    async def kvot_slut(prompt: str) -> str:
        discovery._SOKNING_ANROPAD.set(True)
        raise discovery.DiscoveryError("Sokningen avvisades (429).")

    monkeypatch.setattr(discovery, "_gemini_med_sokning", kvot_slut)
    url, fel = await efterkontroll.RiktigtNat().sok("Svea Elresurser AB", "Sundsvall")
    assert url is None and "429" in fel and not fel.startswith(efterkontroll.EJ_ANROPAD)
