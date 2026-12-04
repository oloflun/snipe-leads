"""Varje fel når Snajp direkt (app/felrapport.py, Antons beställning 2026-11-30).

Genom den riktiga appen med MemoryStorage, som tests/api/test_plattformsarenden.py:
varje test startar appen (lifespan) och får en egen, tom lagring.
Det som prövas är det beställningen säger: ett framkallat fel i backenden och
ett i webben blir var sitt ärende och ett mejl, och samma fel två gånger blir
ett ärende.
"""

import asyncio

import pytest
from fastapi import APIRouter
from httpx import ASGITransport, AsyncClient

from app import felrapport
from app.config import get_settings
from app.main import app

MASTER = {"X-API-Key": get_settings().snajp_master_api_key}

# Två vägar som bara finns för testet: ett ohanterat fel, med och utan id i vägen.
_prov = APIRouter()


@_prov.get("/api/_prov/small")
async def _small():
    raise RuntimeError("kund@example.com fick inte sitt svar")


@_prov.get("/api/_prov/poster/{post_id}/small")
async def _small_med_id(post_id: str):
    raise ValueError(post_id)


app.include_router(_prov)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def _rent(monkeypatch):
    """Tomt minne och inget riktigt mejl. Ger listan över mejl som skulle gått."""
    felrapport.nollstall_minnet()
    skickade: list[dict] = []

    async def falsk(rubrik, **kw):
        skickade.append({"rubrik": rubrik, **kw})
        return True

    monkeypatch.setattr(felrapport, "skicka_prioriterat", falsk)
    yield skickade
    felrapport.nollstall_minnet()


def _klient():
    # Ett ohanterat fel ska bli ett 500-svar här, som i drift, inte ett undantag i testet.
    return AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test")


async def _klart():
    """Väntar in rapporterna och mejlen som går i bakgrunden."""
    for _ in range(3):
        if felrapport._pagaende:
            await asyncio.gather(*list(felrapport._pagaende), return_exceptions=True)
        await asyncio.sleep(0)


def _arenden() -> list[dict]:
    return [a for a in app.state.storage._plattformsarenden().values() if a["rapportor_user_id"] == felrapport.FELRAPPORTOR]


@pytest.mark.anyio
async def test_ett_fel_i_backenden_blir_ett_arende_och_ett_mejl(_rent):
    async with app.router.lifespan_context(app), _klient() as c:
        svar = await c.get("/api/_prov/small")
        assert svar.status_code == 500
        referens = svar.json()["referens"]
        await _klart()

    (arende,) = _arenden()
    assert arende["gjorde"] == "Fel 500 i api: GET /api/_prov/small"
    assert arende["sida"] == "/api/_prov/small" and arende["status"] == "mottagen"
    assert arende["kund_tenant_slug"] == felrapport.PLATTFORMENS_SLUG
    assert f"Referens (sök på den i loggen): {referens}" in arende["hande"]
    assert "RuntimeError" in arende["hande"]
    # Felmeddelandet kan bära kunddata och följer aldrig med, varken i ärendet eller i mejlet.
    assert "example.com" not in str(arende)
    (mejl,) = _rent
    assert mejl["rubrik"] == "Fel i plattformen" and arende["nummer"] in mejl["vad"]
    assert "example.com" not in str(mejl) and mejl["nyckel"] == f"systemfel:{arende['id']}"


@pytest.mark.anyio
async def test_samma_fel_tva_ganger_blir_ett_arende(_rent):
    async with app.router.lifespan_context(app), _klient() as c:
        for _ in range(2):
            assert (await c.get("/api/_prov/small")).status_code == 500
            await _klart()
    assert len(_arenden()) == 1 and len(_rent) == 1


@pytest.mark.anyio
async def test_samma_fel_pa_tva_poster_ar_samma_fel(_rent):
    """Id:t i vägen är en kunds post: det byts mot :id, och felet är detsamma."""
    async with app.router.lifespan_context(app), _klient() as c:
        await c.get("/api/_prov/poster/3f0a1b2c-4d5e-6f70-8a9b-c0d1e2f30456/small")
        await _klart()
        await c.get("/api/_prov/poster/9d8c7b6a-5e4f-4a3b-9c2d-1e0f9a8b7c6d/small")
        await _klart()
    (arende,) = _arenden()
    assert arende["gjorde"] == "Fel 500 i api: GET /api/_prov/poster/:id/small"
    assert "3f0a1b2c" not in str(arende) and len(_rent) == 1


@pytest.mark.anyio
async def test_efter_fonstret_far_det_oppna_arendet_en_handelse_och_inget_nytt_mejl(_rent, monkeypatch):
    async with app.router.lifespan_context(app), _klient() as c:
        await c.get("/api/_prov/small")
        await _klart()
        monkeypatch.setattr(felrapport, "_FONSTER_SEKUNDER", 0)
        await c.get("/api/_prov/small")
        await _klart()
    (arende,) = _arenden()
    assert [(h["typ"], h["aktor"], h["synlig_for_kund"]) for h in arende["handelser"]] == [
        ("skapad", "system", False), ("fel", "system", False)]
    assert arende["handelser"][1]["meddelande"].startswith("Samma fel igen")
    assert len(_rent) == 1


@pytest.mark.anyio
async def test_ett_stangt_arende_ger_ett_nytt(_rent, monkeypatch):
    monkeypatch.setattr(felrapport, "_FONSTER_SEKUNDER", 0)
    async with app.router.lifespan_context(app), _klient() as c:
        await c.get("/api/_prov/small")
        await _klart()
        (forsta,) = _arenden()
        await app.state.storage.andra_plattformsarende(
            forsta["id"], status="stangd", handelse={"typ": "status", "aktor": "plattformsadmin"})
        await c.get("/api/_prov/small")
        await _klart()
    assert len(_arenden()) == 2 and len(_rent) == 2


@pytest.mark.anyio
async def test_webbens_rapport_blir_ett_arende_och_ett_mejl(_rent):
    kropp = {"kalla": "webb", "kod": 502, "metod": "post", "vag": "/api/snajp-support/leads/korningar",
             "referens": "a1b2c3d4e5f60718", "feltyp": "fetch", "kund": "kund-1234abcd"}
    async with app.router.lifespan_context(app), _klient() as c:
        svar = await c.post("/api/felrapporter", headers=MASTER, json=kropp)
        assert svar.status_code == 200 and svar.json() == {"mottagen": True, "arende": True}
        # Samma fel igen, från en annan kund: samma ärende.
        svar = await c.post("/api/felrapporter", headers=MASTER, json={**kropp, "kund": "kund-9999ffff"})
        assert svar.json() == {"mottagen": True, "arende": True}
        await _klart()
    (arende,) = _arenden()
    assert arende["gjorde"] == "Fel 502 i webb: POST /api/snajp-support/leads/korningar"
    assert "Först hos kund: kund-1234abcd" in arende["hande"] and len(_rent) == 1


@pytest.mark.anyio
async def test_felgransen_utan_kod_och_serverns_fel_ar_egna_arenden(_rent):
    async with app.router.lifespan_context(app), _klient() as c:
        for kropp in ({"kalla": "webb", "vag": "/crm/iris/leads", "feltyp": "felgrans"},
                      {"kalla": "webbserver", "kod": 500, "metod": "GET", "vag": "/crm/iris/leads", "feltyp": "render"}):
            assert (await c.post("/api/felrapporter", headers=MASTER, json=kropp)).status_code == 200
        await _klart()
    assert sorted(a["gjorde"] for a in _arenden()) == [
        "Fel 500 i webbserver: GET /crm/iris/leads", "Fel utan kod i webb: /crm/iris/leads"]
    assert len(_rent) == 2


@pytest.mark.anyio
async def test_rapportvagen_kraver_masternyckeln_och_en_ren_sokvag(_rent):
    kropp = {"kalla": "webb", "kod": 500, "vag": "/crm/oversikt"}
    async with app.router.lifespan_context(app), _klient() as c:
        assert (await c.post("/api/felrapporter", json=kropp)).status_code in (401, 403)
        kund = await c.post("/api/keys", headers=MASTER, json={"tenant_name": "Kund", "slug": "kund-felrapport"})
        assert (await c.post("/api/felrapporter", headers={"X-API-Key": kund.json()["api_key"]}, json=kropp)).status_code == 403
        for fel in ({**kropp, "vag": "/crm/iris/leads?lead=anna@example.com"}, {**kropp, "vag": "crm/oversikt"},
                    {**kropp, "kalla": "api"}, {**kropp, "kod": 200}, {**kropp, "vag": "//ond.example"}):
            assert (await c.post("/api/felrapporter", headers=MASTER, json=fel)).status_code == 422, fel
        await _klart()
    assert _arenden() == [] and _rent == []


@pytest.mark.anyio
async def test_taket_for_nya_arenden_haller(_rent, monkeypatch):
    """Sökvägen styrs av webbläsaren: utan tak kunde en användare fylla adminytan."""
    monkeypatch.setattr(felrapport, "_TAK_PER_TIMME", 3)
    async with app.router.lifespan_context(app), _klient() as c:
        svar = [await c.post("/api/felrapporter", headers=MASTER, json={"kalla": "webb", "kod": 500, "vag": f"/crm/sida-{bokstav}"})
                for bokstav in "abcde"]
        await _klart()
    assert [s.json()["arende"] for s in svar] == [True, True, True, False, False]
    assert len(_arenden()) == 3


@pytest.mark.anyio
async def test_avstangt_och_trasig_lagring_faller_aldrig_svaret(_rent, monkeypatch):
    monkeypatch.setenv("FELRAPPORTER", "0")
    async with app.router.lifespan_context(app), _klient() as c:
        assert (await c.get("/api/_prov/small")).status_code == 500
        await _klart()
        assert _arenden() == []
        monkeypatch.setenv("FELRAPPORTER", "1")

        async def trasig(**kw):
            raise ConnectionError("databasen svarar inte")

        monkeypatch.setattr(app.state.storage, "hitta_oppet_plattformsarende", trasig)
        svar = await c.get("/api/_prov/small")
        assert svar.status_code == 500 and svar.json()["referens"]
        await _klart()
    assert _arenden() == [] and _rent == []


def test_vagen_tvattas_fran_fragestrang_och_id():
    assert felrapport.ren_vag("/api/leads/prospects/3f0a1b2c-4d5e-6f70-8a9b-c0d1e2f30456?q=anna") == "/api/leads/prospects/:id"
    assert felrapport.ren_vag("/api/leads/korningar/1234567/steg") == "/api/leads/korningar/:id/steg"
    assert felrapport.ren_vag("/crm/iris/leads") == "/crm/iris/leads"
    assert felrapport.ren_vag("https://ond.example/x") == "/" and felrapport.ren_vag(None) == "/"
