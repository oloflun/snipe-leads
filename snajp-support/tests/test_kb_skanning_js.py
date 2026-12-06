"""JavaScript-reserven i webbplatshämtningen (P7, tillägg B punkt 3).

En sida som bygger innehållet i webbläsaren ger en tom mall vid vanlig
hämtning. Den hämtas då en gång till med JavaScript, som kostar krediter: högst
fem sidor per hämtning och bara så länge kundens dygnstak räcker. Är reserven
stängd (avstängd, nyckel saknas, krediten slut, taket nått) går inget anrop ut,
och svaret säger vilket läge som gällde och vilka sidor som inte lästes.

Inget nät och ingen modell: hämtaren, läsaren och modellen är stubbar.
"""

from __future__ import annotations

import json

import pytest

from app import kb_skanning as ks

SAJT = "https://www.nordvaxel-exempel.se"

MALL = (
    '<html><head><title>Nordväxel</title></head><body><div id="root"></div>'
    '<noscript>You need to enable JavaScript to run this app.</noscript>'
    '<script src="/static/app.js"></script></body></html>'
)
RIKTIG = (
    "<html><body><main><h1>Om Nordväxel</h1><p>Nordväxel är ett påhittat telefonibolag i Umeå som "
    "levererar mobil växel till mindre företag i norra Sverige.</p></main></body></html>"
)
JS_TEXT = (
    "# Mobil växel\n\nMed **mobil växel** svarar hela kontoret i mobilen, och [växeln](https://www.nordvaxel-exempel.se/vaxel) "
    "följer med ut på bygget.\n\n- Ingen bindningstid\n- Support på svenska alla vardagar"
)


@pytest.fixture
def anyio_backend():
    return "asyncio"


class Minneshamtare:
    def __init__(self, sidor: dict[str, str]) -> None:
        self.sidor = sidor

    def hamta(self, url: str) -> ks.Svar:
        if url.endswith("/robots.txt") or url.endswith("/sitemap.xml") or url not in self.sidor:
            return ks.Svar(404, url, "text/plain", "")
        return ks.Svar(200, url, "text/html; charset=utf-8", self.sidor[url])


class Lasare:
    """Stubben för den betalda läsaren. Räknar anropen."""

    def __init__(self, text: str | None = JS_TEXT, stangt: str | None = None, stang_efter: int | None = None) -> None:
        self.text = text
        self._stangt = stangt
        self.stang_efter = stang_efter
        self.anrop: list[str] = []

    def stangt(self) -> str | None:
        return self._stangt

    async def las(self, url: str) -> tuple[str | None, str | None]:
        self.anrop.append(url)
        if self.stang_efter is not None and len(self.anrop) > self.stang_efter:
            return None, "kredit_slut"
        return self.text, None


def _sajt(tunna: int) -> Minneshamtare:
    lankar = "".join(f'<a href="/tjanster/t{i}">Tjänst {i}</a>' for i in range(tunna))
    sidor = {SAJT: RIKTIG.replace("</main>", f"{lankar}</main>")}
    for i in range(tunna):
        sidor[f"{SAJT}/tjanster/t{i}"] = MALL
    return Minneshamtare(sidor)


async def _tyst(_system: str, _anvandare: str) -> str:
    return json.dumps({"artiklar": [], "saknas": []})


async def _skanna(hamtare, **kw) -> dict:
    return await ks.skanna(SAJT, "Nordväxel", _tyst, hamtare=hamtare, fordrojning=0.0, **kw)


def test_en_tom_mall_ar_en_tunn_sida_men_en_kort_riktig_sida_ar_det_inte():
    assert ks.ar_tunn(MALL, ks.html_till_text(MALL, SAJT).text)
    assert not ks.ar_tunn(RIKTIG, ks.html_till_text(RIKTIG, SAJT).text)
    # En app-rot med serverrenderat innehåll är ingen tom mall.
    fylld = '<html><body><div id="__next"><main><h1>Priser</h1><p>' + "Mobil växel kostar 149 kr per användare. " * 8
    fylld += "</p></main></div></body></html>"
    assert not ks.ar_tunn(fylld, ks.html_till_text(fylld, SAJT).text)
    # Under 40 tecken egen text är alltid tunt.
    assert ks.ar_tunn("<html><body><main><p>Hej.</p></main></body></html>", "Hej.")


@pytest.mark.anyio
async def test_en_tunn_sida_hamtas_med_javascript_och_far_text():
    lasare = Lasare()
    resultat = await _skanna(_sajt(1), js_lasare=lasare)
    assert lasare.anrop == [f"{SAJT}/tjanster/t0"]
    assert resultat["js"] == {
        "lage": "oppet", "behovde": [f"{SAJT}/tjanster/t0"], "hamtade": [f"{SAJT}/tjanster/t0"],
        "ej_hamtade": [], "anrop": 1, "misslyckade": 0,
    }
    assert resultat["sidor"] == 2 and resultat["lasbara_sidor"] == 2


@pytest.mark.anyio
async def test_markdown_fran_lasaren_blir_ren_text_som_ett_citat_kan_sta_i():
    sida = ks.Sida(url=SAJT, titel="", h1="", text="")
    ks.satt_js_text(sida, JS_TEXT)
    assert sida.text.splitlines() == [
        "# Mobil växel",
        "Med mobil växel svarar hela kontoret i mobilen, och växeln följer med ut på bygget.",
        "- Ingen bindningstid",
        "- Support på svenska alla vardagar",
    ]
    assert sida.h1 == "Mobil växel" and sida.tunn is False and sida.via == "js"


@pytest.mark.anyio
async def test_taket_per_hamtning_haller_och_resten_redovisas():
    lasare = Lasare()
    resultat = await _skanna(_sajt(8), js_lasare=lasare)
    assert ks.KB_JS_PER_SKANNING == 5 and len(lasare.anrop) == 5
    js = resultat["js"]
    assert js["lage"] == "tak" and len(js["behovde"]) == 8 and len(js["hamtade"]) == 5 and len(js["ej_hamtade"]) == 3
    assert js["anrop"] == 5


@pytest.mark.anyio
async def test_dygnstaket_som_ar_kvar_galler_fore_taket_per_hamtning():
    lasare = Lasare()
    resultat = await _skanna(_sajt(4), js_lasare=lasare, js_tak=2)
    assert len(lasare.anrop) == 2 and resultat["js"]["lage"] == "tak" and len(resultat["js"]["ej_hamtade"]) == 2
    inget_kvar = Lasare()
    resultat = await _skanna(_sajt(2), js_lasare=inget_kvar, js_tak=0)
    assert inget_kvar.anrop == [] and resultat["js"]["lage"] == "tak" and resultat["js"]["anrop"] == 0


@pytest.mark.anyio
@pytest.mark.parametrize("skal", ["avstangt", "nyckel_saknas", "kredit_slut"])
async def test_stangt_lage_ger_noll_anrop_och_star_i_svaret(skal):
    lasare = Lasare(stangt=skal)
    resultat = await _skanna(_sajt(2), js_lasare=lasare)
    assert lasare.anrop == []
    js = resultat["js"]
    assert js["lage"] == skal and js["hamtade"] == [] and len(js["ej_hamtade"]) == 2 and js["anrop"] == 0
    # Sidorna står kvar som hämtade men inte läsbara, som förut.
    assert resultat["sidor"] == 3 and resultat["lasbara_sidor"] == 1


@pytest.mark.anyio
async def test_krediten_tar_slut_mitt_i_och_da_gar_inga_fler_anrop_ut():
    lasare = Lasare(stang_efter=1)
    resultat = await _skanna(_sajt(4), js_lasare=lasare)
    assert len(lasare.anrop) == 2, "det andra anropet fick beskedet, det tredje gick aldrig ut"
    js = resultat["js"]
    assert js["lage"] == "kredit_slut" and len(js["hamtade"]) == 1 and len(js["ej_hamtade"]) == 3 and js["anrop"] == 2


@pytest.mark.anyio
async def test_utan_tunna_sidor_gar_inget_anrop_ut_och_laget_ar_oppet():
    lasare = Lasare()
    resultat = await _skanna(_sajt(0), js_lasare=lasare)
    assert lasare.anrop == []
    assert resultat["js"] == {
        "lage": "oppet", "behovde": [], "hamtade": [], "ej_hamtade": [], "anrop": 0, "misslyckade": 0,
    }


@pytest.mark.anyio
async def test_utan_lasare_ar_reserven_avstangd():
    resultat = await _skanna(_sajt(1))
    assert resultat["js"]["lage"] == "avstangt" and resultat["js"]["ej_hamtade"] == [f"{SAJT}/tjanster/t0"]


@pytest.mark.anyio
async def test_en_lasare_som_inte_ger_text_lamnar_sidan_som_ej_hamtad():
    lasare = Lasare(text="")
    resultat = await _skanna(_sajt(1), js_lasare=lasare)
    js = resultat["js"]
    assert lasare.anrop and js["hamtade"] == [] and js["ej_hamtade"] == [f"{SAJT}/tjanster/t0"] and js["lage"] == "oppet"


@pytest.mark.anyio
async def test_faller_varje_anrop_star_laget_inte_som_oppet_och_reserven_ger_upp():
    """Granskningen 2026-12-05: med en ogiltig nyckel föll varje anrop, och
    läget stod ändå som `oppet`. Nu säger läget `fel`, och efter två anrop i
    följd som faller prövas inga fler."""
    lasare = Lasare(text=None)
    js = (await _skanna(_sajt(4), js_lasare=lasare))["js"]
    assert len(lasare.anrop) == ks.JS_FEL_I_RAD == 2
    assert js["lage"] == "fel" and js["anrop"] == 2 and js["misslyckade"] == 2
    assert js["hamtade"] == [] and len(js["ej_hamtade"]) == 4
    # Ett enda anrop som faller räcker när det var det enda.
    ett = (await _skanna(_sajt(1), js_lasare=Lasare(text=None)))["js"]
    assert ett["lage"] == "fel" and ett["anrop"] == 1 and ett["misslyckade"] == 1


@pytest.mark.anyio
async def test_en_lasare_som_kastar_raknas_som_ett_anrop_som_foll():
    class Trasig(Lasare):
        async def las(self, url: str):
            self.anrop.append(url)
            raise RuntimeError("tjänsten svarar inte")

    js = (await _skanna(_sajt(3), js_lasare=Trasig()))["js"]
    assert js["lage"] == "fel" and js["anrop"] == 2 and js["misslyckade"] == 2 and len(js["ej_hamtade"]) == 3


@pytest.mark.anyio
async def test_ett_anrop_som_faller_mellan_tva_som_gar_stanger_inte_reserven():
    class Vacklar(Lasare):
        async def las(self, url: str):
            self.anrop.append(url)
            return (None, None) if len(self.anrop) == 2 else (self.text, None)

    lasare = Vacklar()
    js = (await _skanna(_sajt(3), js_lasare=lasare))["js"]
    assert len(lasare.anrop) == 3 and js["lage"] == "oppet"
    assert len(js["hamtade"]) == 2 and js["misslyckade"] == 1 and len(js["ej_hamtade"]) == 1


@pytest.mark.anyio
@pytest.mark.parametrize("skal", ["raknare_fel", "avstangt", "tak"])
async def test_ett_lage_anroparen_redan_avgjort_stanger_reserven_utan_anrop(skal):
    lasare = Lasare()
    js = (await _skanna(_sajt(2), js_lasare=lasare, js_stangt=skal))["js"]
    assert lasare.anrop == [] and js["lage"] == skal and js["anrop"] == 0 and len(js["ej_hamtade"]) == 2
    assert skal in ks.JS_LAGEN


def test_standardlasaren_ar_stangd_utan_nyckel_och_nar_den_stangts_av(monkeypatch):
    """Testsviten har ingen ScrapeGraph-nyckel: standardläsaren säger då
    `nyckel_saknas` och anropar ingenting. `KB_SKANNING_JS=0` stänger den helt."""
    lasare = ks.SidhamtningJs()
    assert lasare.stangt() == "nyckel_saknas"
    monkeypatch.setenv("KB_SKANNING_JS", "0")
    assert lasare.stangt() == "avstangt"
    monkeypatch.delenv("KB_SKANNING_JS")
    from app.config import get_settings
    from app.leads import sidhamtning

    monkeypatch.setattr(get_settings(), "scrapegraphai_api_key", "sg-test")
    assert lasare.stangt() is None
    monkeypatch.setattr(sidhamtning, "_KREDIT_SLUT_TILL", [10**12])
    assert lasare.stangt() == "kredit_slut"
