"""Demoförfrågningarna når Snajp (app/demoforfragan.py, Antons beslut 2026-12-03).

Genom den riktiga appen med MemoryStorage, som tests/api/test_felrapporter.py.
Det som prövas är beslutet: en förfrågan blir en notis för plattformsadmin
(ett plattformsärende ingen kund ser) och ett mejl till Snajp, mejlet bär
inga personuppgifter, missbruk ger inte fler ärenden, och ett fel i mejlet
eller ärendet når oss genom felrapporten.
"""

import asyncio

import pytest
from httpx import ASGITransport, AsyncClient

from app import demoforfragan, felrapport
from app.config import get_settings
from app.main import app
from app.notifications.prioriterat_mejl import felrapportlank

MASTER = {"X-API-Key": get_settings().snajp_master_api_key}
FORFRAGAN = {
    "namn": "Kim Exempel",
    "foretag": "Exempelbolaget AB",
    "epost": "kim@exempelbolaget.test",
    "onskad_tid": "tisdag förmiddag",
    "meddelande": "Vi vill se Iris mot vår egen målgrupp.",
    "kalla": "/boka-demo?utm=x",
}


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def _rent(monkeypatch):
    """Tomt minne och inget riktigt mejl. Ger listan över mejl som skulle gått."""
    demoforfragan.nollstall_minnet()
    felrapport.nollstall_minnet()
    skickade: list[dict] = []

    async def falsk(rubrik, **kw):
        skickade.append({"rubrik": rubrik, **kw})
        return True

    monkeypatch.setattr(demoforfragan, "skicka_prioriterat", falsk)
    monkeypatch.setattr(felrapport, "skicka_prioriterat", falsk)
    yield skickade
    demoforfragan.nollstall_minnet()
    felrapport.nollstall_minnet()


def _klient():
    return AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test")


async def _klart():
    for _ in range(4):
        pagaende = list(demoforfragan._pagaende) + list(felrapport._pagaende)
        if pagaende:
            await asyncio.gather(*pagaende, return_exceptions=True)
        await asyncio.sleep(0)


def _arenden(rapportor: str) -> list[dict]:
    return [a for a in app.state.storage._plattformsarenden().values() if a["rapportor_user_id"] == rapportor]


@pytest.mark.anyio
async def test_en_forfragan_blir_en_notis_och_ett_mejl_utan_personuppgifter(_rent):
    async with app.router.lifespan_context(app), _klient() as c:
        svar = await c.post("/api/demoforfragningar", json=FORFRAGAN, headers=MASTER)
        await _klart()
    assert svar.status_code == 200 and svar.json()["arende"] is True

    (arende,) = _arenden(demoforfragan.DEMORAPPORTOR)
    # Plattformens ärende, aldrig en kunds: ingen kund ser det i Hjälprutan.
    assert arende["kund_tenant_slug"] == felrapport.PLATTFORMENS_SLUG
    assert arende["kund_workspace_id"] == felrapport.PLATTFORMENS_ARBETSYTA
    assert arende["gjorde"] == demoforfragan.RUBRIK and arende["status"] == "mottagen"
    # Sidan är bara sökvägen; förfrågan står i ärendet, där plattformsadmin läser den.
    assert arende["sida"] == "/boka-demo"
    for del_ in ("Kim Exempel", "kim@exempelbolaget.test", "tisdag förmiddag", "Iris mot vår egen målgrupp"):
        assert del_ in arende["hande"]

    (mejl,) = _rent
    assert mejl["rubrik"] == "Ny demoförfrågan" and arende["nummer"] in mejl["vad"]
    assert mejl["nyckel"] == f"demoforfragan:{arende['id']}"
    assert mejl["lank"] == felrapportlank(get_settings().publik_bas_url, arende["id"])
    for del_ in ("Kim", "exempelbolaget", "tisdag", "Iris"):
        assert del_ not in str(mejl), del_


@pytest.mark.anyio
async def test_vagen_kraver_master_nyckeln(_rent):
    async with app.router.lifespan_context(app), _klient() as c:
        utan = await c.post("/api/demoforfragningar", json=FORFRAGAN)
    assert utan.status_code in (401, 403)
    assert _arenden(demoforfragan.DEMORAPPORTOR) == [] and _rent == []


@pytest.mark.anyio
async def test_samma_adress_igen_ger_ingen_ny_notis(_rent):
    async with app.router.lifespan_context(app), _klient() as c:
        for _ in range(3):
            await c.post("/api/demoforfragningar", json={**FORFRAGAN, "epost": "KIM@exempelbolaget.test"}, headers=MASTER)
            await _klart()
    assert len(_arenden(demoforfragan.DEMORAPPORTOR)) == 1 and len(_rent) == 1


@pytest.mark.anyio
async def test_taket_stoppar_en_flod(_rent, monkeypatch):
    monkeypatch.setattr(demoforfragan, "_TAK_PER_TIMME", 3)
    async with app.router.lifespan_context(app), _klient() as c:
        utfall = []
        for i in range(5):
            svar = await c.post("/api/demoforfragningar", json={**FORFRAGAN, "epost": f"person{i}@exempel.test"}, headers=MASTER)
            utfall.append(svar.json()["skal"])
        await _klart()
    assert utfall == [None, None, None, "taket", "taket"]
    assert len(_arenden(demoforfragan.DEMORAPPORTOR)) == 3


@pytest.mark.anyio
async def test_ett_mejl_som_faller_nar_oss_genom_felrapporten(_rent, monkeypatch):
    async def faller(rubrik, **kw):
        _rent.append({"rubrik": rubrik, **kw})
        return rubrik != "Ny demoförfrågan"

    monkeypatch.setattr(demoforfragan, "skicka_prioriterat", faller)
    async with app.router.lifespan_context(app), _klient() as c:
        svar = await c.post("/api/demoforfragningar", json=FORFRAGAN, headers=MASTER)
        await _klart()
    # Notisen finns ändå, och felet är ett eget ärende med ett eget mejl.
    assert svar.json()["arende"] is True and len(_arenden(demoforfragan.DEMORAPPORTOR)) == 1
    (fel,) = _arenden(felrapport.FELRAPPORTOR)
    assert fel["gjorde"] == "Fel utan kod i api: POST /api/demoforfragningar" and "demomejl" in fel["hande"]
    assert "exempelbolaget" not in str(fel)


@pytest.mark.anyio
async def test_ett_arende_som_inte_kan_skrivas_ger_mejl_och_felrapport(_rent, monkeypatch):
    async with app.router.lifespan_context(app), _klient() as c:
        lagring = app.state.storage
        riktig = lagring.skapa_plattformsarende
        anrop = {"n": 0}

        async def faller_forst(falt, **kw):
            anrop["n"] += 1
            if falt["rapportor_user_id"] == demoforfragan.DEMORAPPORTOR:
                raise RuntimeError("databasen svarar inte")
            return await riktig(falt, **kw)

        monkeypatch.setattr(lagring, "skapa_plattformsarende", faller_forst)
        svar = await c.post("/api/demoforfragningar", json=FORFRAGAN, headers=MASTER)
        await _klart()
    assert svar.status_code == 200 and svar.json() == {"mottagen": True, "arende": False, "skal": "fel"}
    rubriker = sorted(m["rubrik"] for m in _rent)
    assert rubriker == ["Fel i plattformen", "Ny demoförfrågan"]
    (fel,) = _arenden(felrapport.FELRAPPORTOR)
    assert "demoarende" in fel["hande"]


@pytest.mark.anyio
async def test_en_ogiltig_forfragan_ger_inget_arende(_rent):
    async with app.router.lifespan_context(app), _klient() as c:
        tom = await c.post("/api/demoforfragningar", json={**FORFRAGAN, "namn": ""}, headers=MASTER)
        fel_adress = await c.post("/api/demoforfragningar", json={**FORFRAGAN, "epost": "kim@"}, headers=MASTER)
        await _klart()
    assert tom.status_code == 422
    assert fel_adress.status_code == 200 and fel_adress.json()["skal"] == "ogiltig"
    assert _arenden(demoforfragan.DEMORAPPORTOR) == [] and _rent == []


def test_gdpr_raderingen_hittar_forfragan_i_arendet():
    """Ärendet bär besökarens adress: raderingsskriptet ska hitta det på adressen."""
    from pathlib import Path

    skript = (Path(__file__).resolve().parents[3] / "scripts" / "gdpr_radera.py").read_text(encoding="utf-8")
    assert f'_DEMORAPPORTOR = "{demoforfragan.DEMORAPPORTOR}"' in skript
    assert "position(lower(%s) in lower(hande))" in skript
