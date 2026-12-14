"""Kraschens spår (uppgift 2.7): appens egna kraschrapporter bär spårets
filnamn, funktionsnamn och rader, aldrig felmeddelandets text.

Bakom brytaren `GRANSKARE_PA`, av som standard: utan den är ärendet som förut.
Genom den riktiga appen med MemoryStorage, som tests/api/test_felrapporter.py.
"""

import asyncio

import pytest
from fastapi import APIRouter
from httpx import ASGITransport, AsyncClient

from app import felrapport
from app.config import get_settings
from app.main import app

MASTER = {"X-API-Key": get_settings().snajp_master_api_key}

_prov = APIRouter()


def _djupt_nere(adress: str) -> None:
    raise RuntimeError(f"Kunde inte nå {adress}")


@_prov.get("/api/_prov_spar/krasch")
async def _krasch_med_adress():
    _djupt_nere("anna@example.com")


app.include_router(_prov)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def _rent(monkeypatch):
    felrapport.nollstall_minnet()
    skickade: list[dict] = []

    async def falsk(rubrik, **kw):
        skickade.append({"rubrik": rubrik, **kw})
        return True

    monkeypatch.setattr(felrapport, "skicka_prioriterat", falsk)
    monkeypatch.delenv("GRANSKARE_PA", raising=False)
    yield skickade
    felrapport.nollstall_minnet()


def _klient():
    return AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test")


async def _klart():
    for _ in range(3):
        if felrapport._pagaende:
            await asyncio.gather(*list(felrapport._pagaende), return_exceptions=True)
        await asyncio.sleep(0)


def _arenden() -> list[dict]:
    return [a for a in app.state.storage._plattformsarenden().values() if a["rapportor_user_id"] == felrapport.FELRAPPORTOR]


def test_sparet_ur_ett_undantag_bar_filer_funktioner_och_rader_men_inte_meddelandet():
    try:
        _djupt_nere("anna@example.com")
    except RuntimeError as fel:
        spar = felrapport.spar_ur_undantag(fel)
    assert spar is not None
    forsta, andra = spar.split("\n")[:2]
    # Innerst först: där felet uppstod, sedan vägen dit.
    assert forsta.startswith("test_felrapport_spar.py:") and forsta.endswith(" _djupt_nere")
    assert andra.endswith(" test_sparet_ur_ett_undantag_bar_filer_funktioner_och_rader_men_inte_meddelandet")
    assert "example" not in spar and "@" not in spar and "Kunde" not in spar
    assert felrapport.spar_ur_undantag(None) is None
    assert felrapport.spar_ur_undantag(RuntimeError("aldrig kastat")) is None


def test_appens_egna_filer_bar_sin_vag_inom_appen():
    try:
        felrapport.ren_vag(object())  # type: ignore[arg-type]  # kastar inne i felrapport.py
    except Exception as fel:  # noqa: BLE001
        spar = felrapport.spar_ur_undantag(fel)
    assert spar is not None and spar.split("\n")[0].startswith("app/felrapport.py:")


def _räkna_om() -> None:
    raise ValueError("anna@example.com")


def test_en_ram_vars_funktionsnamn_inte_haller_behaller_fil_och_rad():
    # Appen har funktioner med svenska bokstäver i namnet (`slå_ihop`). Ramen
    # där felet uppstod får inte försvinna för det: filen och raden står kvar.
    try:
        _räkna_om()
    except ValueError as fel:
        spar = felrapport.spar_ur_undantag(fel)
    assert spar is not None
    forsta = spar.split("\n")[0]
    assert forsta.startswith("test_felrapport_spar.py:") and forsta.endswith(" ?")
    assert "example" not in spar and "@" not in spar


def test_bara_spar_i_fast_form_slapps_igenom():
    ren = "page-abc123.js:1:4521 hamtaLista\napp/leads/korning.py:88 kor\nmain.js:2 ?"
    assert felrapport.ren_spar(ren) == ren
    for rad in ("anna@example.com:1 x", "example.com:1 x", "../hemlig.py:1 x", "/etc/x.py:1 x", "a//b.js:1 x",
                "page.js x", "page.js:1 anna@example.com", "page.js:1 med blank", "a" * 90 + ".js:1 x"):
        assert felrapport.ren_spar(rad) is None, rad
    assert len(felrapport.ren_spar("\n".join(f"a.js:{i + 1} f" for i in range(20))).split("\n")) == felrapport.SPARRADER
    assert felrapport.ren_spar(None) is None and felrapport.ren_spar("") is None


@pytest.mark.anyio
async def test_ett_felmeddelande_med_en_mejladress_nar_aldrig_arendet(_rent, monkeypatch):
    monkeypatch.setenv("GRANSKARE_PA", "1")
    async with app.router.lifespan_context(app), _klient() as c:
        assert (await c.get("/api/_prov_spar/krasch")).status_code == 500
        # Webbens rapport: en spårrad som bär en adress stryks, de andra följer med.
        kropp = {"kalla": "webb", "vag": "/crm/leads", "feltyp": "felgrans",
                 "spar": "page-abc123.js:1:4521 hamtaLista\nanna@example.com:1 x\npage.js:1 anna@example.com"}
        assert (await c.post("/api/felrapporter", headers=MASTER, json=kropp)).status_code == 200
        await _klart()
    api, webb = sorted(_arenden(), key=lambda a: a["gjorde"])
    assert api["gjorde"] == "Fel 500 i api: GET /api/_prov_spar/krasch"
    assert "Spår (innerst först):" in api["hande"] and " _djupt_nere" in api["hande"] and " _krasch_med_adress" in api["hande"]
    assert "test_felrapport_spar.py:" in api["hande"]
    assert "page-abc123.js:1:4521 hamtaLista" in webb["hande"]
    for arende in (api, webb):
        assert "example" not in str(arende) and "@" not in arende["hande"]
    assert "example" not in str(_rent)


@pytest.mark.anyio
async def test_samma_krasch_hos_trettio_kunder_ar_fortfarande_ett_arende(_rent, monkeypatch):
    monkeypatch.setenv("GRANSKARE_PA", "1")
    kropp = {"kalla": "webb", "vag": "/crm/leads", "feltyp": "felgrans",
             "spar": "page-abc123.js:1:4521 hamtaLista\nLista.tsx:88:17 Object.ladda"}
    async with app.router.lifespan_context(app), _klient() as c:
        for i in range(30):
            # Varannan gång glöms processens minne, så att också uppslaget i databasen prövas.
            if i % 2:
                felrapport.nollstall_minnet()
            svar = await c.post("/api/felrapporter", headers=MASTER, json={**kropp, "kund": f"kund-{i:04d}"})
            assert svar.json() == {"mottagen": True, "arende": True}
            await _klart()
    (arende,) = _arenden()
    assert arende["gjorde"] == "Fel utan kod i webb: /crm/leads"
    assert "Först hos kund: kund-0000" in arende["hande"] and "page-abc123.js:1:4521 hamtaLista" in arende["hande"]
    assert len(_rent) == 1


@pytest.mark.anyio
async def test_utan_brytaren_ar_arendet_som_forut(_rent):
    async with app.router.lifespan_context(app), _klient() as c:
        assert (await c.get("/api/_prov_spar/krasch")).status_code == 500
        assert (await c.post("/api/felrapporter", headers=MASTER, json={
            "kalla": "webb", "vag": "/crm/leads", "feltyp": "felgrans", "spar": "page.js:1:2 hamtaLista"})).status_code == 200
        await _klart()
    assert len(_arenden()) == 2
    for arende in _arenden():
        assert "Spår" not in arende["hande"] and "hamtaLista" not in arende["hande"] and "_djupt_nere" not in arende["hande"]


def test_brytaren_lases_som_pa_bara_for_ett_ja(monkeypatch):
    for varde, pa in (("", False), ("0", False), ("nej", False), ("1", True), ("true", True), (" JA ", True), ("on", True)):
        monkeypatch.setenv("GRANSKARE_PA", varde)
        assert felrapport.granskare_pa() is pa, varde
