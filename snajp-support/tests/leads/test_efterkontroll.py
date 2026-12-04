"""Efterkontrollens tak, stängda lägen och robusthet (P8).

Facit och grind: test_efterkontroll_facit.py. Lagringen:
test_efterkontroll_lagring.py. Inga nätanrop: PahittatNat svarar ur fixturen.
"""

from __future__ import annotations

import time
from typing import Any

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


def test_av_i_testsviten_och_pa_i_driften(monkeypatch):
    monkeypatch.setenv("LEADS_EFTERKONTROLL", "")
    assert not efterkontroll.aktiv()
    monkeypatch.delenv("LEADS_EFTERKONTROLL")
    assert efterkontroll.aktiv()
    monkeypatch.setenv("EFTERKONTROLL_BETALT", "0")
    assert not efterkontroll.betalt_pa()


async def test_betalt_avstangt_ger_spar_och_ofullstandig(monkeypatch):
    monkeypatch.setenv("EFTERKONTROLL_BETALT", "0")
    f = fall("bara_sokningen")
    nat = PahittatNat(f)
    utfall = await efterkontroll.kontrollera(f["kandidat"], nat=nat, budget=efterkontroll.Budget())
    assert nat.anrop["sok"] == []
    assert utfall.webbplats is None
    assert utfall.spar["stangt"] == [{"steg": "sokning", "skal": "avstangt"}]
    assert utfall.spar["ofullstandig"] is True
    assert utfall.spar["kostnad"] == {"sokningar": 0, "js_sidor": 0}


async def test_javascript_stangt_markerar_kraver_js(monkeypatch):
    f = fall("javascript")
    nat = PahittatNat(f, js_stangt="nyckel_saknas")
    utfall = await efterkontroll.kontrollera(f["kandidat"], nat=nat, budget=efterkontroll.Budget())
    assert nat.anrop["las_js"] == []
    assert utfall.webbplats is None
    gissning = next(s for s in utfall.spar["steg"] if s["steg"] == "gissning")
    assert {"url": "https://ljusgardenelektriska.se", "utfall": "kraver_js"} in gissning["provat"]
    assert {"steg": "js", "skal": "nyckel_saknas"} in utfall.spar["stangt"]
    assert utfall.spar["ofullstandig"] is True


async def test_tak_per_bolag_tre_javascriptsidor():
    f = {
        "kandidat": {"company_name": "Kronans Data AB", "orgnr": "559900-1313", "ort": "Kalmar"},
        "register": {"hemsidor": ["https://kronansdata.se"]},
        "sidor": {"https://kronansdata.se": "<html><body><h1>Kronans Data AB</h1><p>IT i Kalmar.</p></body></html>"},
        "js_sidor": {
            "https://kronansdata.se": "<html><body><h1>Kronans Data AB</h1>"
            + "".join(f'<a href="/kontakt-{i}">Kontakt {i}</a>' for i in range(6))
            + "</body></html>",
        },
    }
    nat = PahittatNat(f)
    utfall = await efterkontroll.kontrollera(f["kandidat"], nat=nat, budget=efterkontroll.Budget())
    assert len(nat.anrop["las_js"]) == efterkontroll.TAK_JS_SIDOR == 3
    assert utfall.spar["kostnad"]["js_sidor"] == 3
    assert utfall.spar["utfall"] == "sajt_utan_kontakt"


async def test_budgeten_stanger_sokningen_med_skalet_tak():
    budget = efterkontroll.Budget(sokningar=1)
    for fid, sokt in (("bara_sokningen", True), ("ingenting", False)):
        f = fall(fid)
        nat = PahittatNat(f)
        utfall = await efterkontroll.kontrollera(f["kandidat"], nat=nat, budget=budget)
        assert bool(nat.anrop["sok"]) is sokt
    assert utfall.spar["stangt"] == [{"steg": "sokning", "skal": "tak"}]
    assert budget.anvant["sokningar"] == 1


async def test_kreditfel_stanger_sokningen_i_processen():
    f = fall("ingenting")
    forsta = PahittatNat(f, sok_fel="429 RESOURCE_EXHAUSTED: quota exceeded")
    utfall = await efterkontroll.kontrollera(f["kandidat"], nat=forsta, budget=efterkontroll.Budget())
    assert {"steg": "sokning", "skal": "kredit_slut"} in utfall.spar["stangt"]
    assert efterkontroll._SOK_STANGD_TILL[0] > time.monotonic()
    andra = PahittatNat(fall("bara_sokningen"))
    utfall = await efterkontroll.kontrollera(fall("bara_sokningen")["kandidat"], nat=andra,
                                             budget=efterkontroll.Budget())
    assert andra.anrop["sok"] == []
    assert utfall.spar["stangt"] == [{"steg": "sokning", "skal": "kredit_slut"}]


async def test_ett_fel_i_natet_faller_aldrig_kontrollen():
    class TrasigtNat(PahittatNat):
        async def register(self, k: dict[str, Any]) -> dict[str, Any]:
            raise RuntimeError("nere")

    f = fall("svea_elresurser")
    utfall = await efterkontroll.kontrollera(f["kandidat"], nat=TrasigtNat(f), budget=efterkontroll.Budget())
    assert utfall.webbplats is None and utfall.spar["ofullstandig"] is True


async def test_falld_adress_provas_inte_igen():
    f = fall("svea_elresurser")
    nat = PahittatNat(f)
    utfall = await efterkontroll.kontrollera(
        {**f["kandidat"], "_fallda": ["https://sveahus.se"]}, nat=nat, budget=efterkontroll.Budget()
    )
    assert "https://sveahus.se" not in nat.anrop["las"]
    assert utfall.webbplats == "https://elresurser.se"


async def test_sokningens_fel_foljer_med_till_efterkontrollen(monkeypatch):
    """discovery.sok_webbplats: samma uppslag som sla_upp_webbplats (som ensam
    anropar sökningen, INV-DATA-007), med felet så att kvoten kan stänga."""
    from app.leads import discovery

    async def kvot_slut(prompt: str) -> str:
        try:
            raise RuntimeError("429 RESOURCE_EXHAUSTED")
        except RuntimeError as orsak:
            raise discovery.DiscoveryError("Sökningen misslyckades.") from orsak

    monkeypatch.setattr(discovery, "_gemini_med_sokning", kvot_slut)
    url, fel = await discovery.sok_webbplats("Svea Elresurser AB", geografi="Sundsvall")
    assert url is None and "429" in fel and efterkontroll._KREDITFEL.search(fel)
    assert await discovery.sla_upp_webbplats("Svea Elresurser AB") is None

    async def svar(prompt: str) -> str:
        return '[{"company_name": "Svea Elresurser AB", "website": "https://elresurser.se"}]'

    monkeypatch.setattr(discovery, "_gemini_med_sokning", svar)
    url, fel = await discovery.sok_webbplats("Svea Elresurser AB")
    assert fel is None and url and "elresurser.se" in url


def test_gissningarna():
    gissat = efterkontroll.gissade_adresser("Svea Elresurser AB", ["info@sveahus.se", "x@gmail.com"])
    assert gissat[0] == ("https://sveahus.se", False)
    assert ("https://elresurser.se", True) in gissat
    assert ("https://svea-elresurser.se", False) in gissat
    assert not any("gmail" in u for u, _ in gissat)
    assert len(efterkontroll.gissade_adresser("Stora Norrlands Bygg och Fastighetsförvaltning AB", [])) <= 15
    assert efterkontroll.namnled("AB Ståltornet") == ["staltornet"]


def test_orgnr_pa_sidan():
    assert efterkontroll.orgnr_pa_sidan("Org.nr 559900-0707", "5599000707")
    assert efterkontroll.orgnr_pa_sidan("Orgnr: 5599000707.", "559900-0707")
    assert not efterkontroll.orgnr_pa_sidan("Tel 559900-0708", "559900-0707")
