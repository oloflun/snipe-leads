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
async def test_samma_adress_igen_blir_en_handelse_pa_samma_arende(_rent):
    """Den andra förfrågan tappas inte: den står som en händelse på det första ärendet."""
    async with app.router.lifespan_context(app), _klient() as c:
        skal = []
        for i in range(3):
            svar = await c.post("/api/demoforfragningar", json={**FORFRAGAN, "epost": "KIM@exempelbolaget.test", "meddelande": f"Försök {i}"}, headers=MASTER)
            skal.append(svar.json()["skal"])
            await _klart()
        (arende,) = _arenden(demoforfragan.DEMORAPPORTOR)
        helt = await app.state.storage.hamta_plattformsarende(arende["id"])
    assert skal == [None, "samma_adress", "samma_adress"] and len(_rent) == 1
    extra = [h for h in helt["handelser"] if h["typ"] == "demoforfragan"]
    assert len(extra) == 2 and "Försök 1" in extra[0]["meddelande"] and "Försök 2" in extra[1]["meddelande"]
    assert not any(h["synlig_for_kund"] for h in extra)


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
    # Taket tappar inte tyst: ett larm (en felrapport) säger att förfrågningar blev utan ärende,
    # utan personuppgifter, högst en gång i timmen.
    (larm,) = _arenden(felrapport.FELRAPPORTOR)
    assert "demotak" in larm["hande"] and "1-utan-arende" in larm["hande"]
    assert "exempel.test" not in str(larm)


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


def _gdpr():
    """scripts/gdpr_radera.py som modul (den ligger utanför paketet)."""
    import importlib.util
    from pathlib import Path

    import sys

    vag = Path(__file__).resolve().parents[3] / "scripts" / "gdpr_radera.py"
    # Skriptet importerar sina grannar i scripts/ (som tests/test_gdpr_radera.py).
    if str(vag.parent) not in sys.path:
        sys.path.insert(0, str(vag.parent))
    spec = importlib.util.spec_from_file_location("gdpr_radera_test", vag)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def _text(**over) -> str:
    falt = {"namn": "Kim Exempel", "foretag": "", "epost": "kim@exempelbolaget.test", "onskad_tid": "",
            "meddelande": "", "kalla": "/boka-demo"}
    falt.update(over)
    for nyckel in ("namn", "foretag", "epost", "onskad_tid"):
        falt[nyckel] = demoforfragan._enradig(falt[nyckel])
    return demoforfragan._hande(falt)


def test_gdpr_raderingen_hittar_forfragan_pa_adressraden():
    gdpr = _gdpr()
    assert gdpr._DEMORAPPORTOR == demoforfragan.DEMORAPPORTOR
    assert gdpr._DEMOADRESSRAD in gdpr._FELRAPPORT
    hande = _text(epost="Kim@Exempelbolaget.test")
    # Hela raden, skiftlägesokänsligt.
    assert gdpr.demoadressrad_traffar(hande, "kim@exempelbolaget.test")


def test_gdpr_en_delstrang_av_adressen_traffar_inte():
    gdpr = _gdpr()
    hande = _text(epost="anna@b.test")
    assert not gdpr.demoadressrad_traffar(hande, "a@b.test")
    assert not gdpr.demoadressrad_traffar(hande, "anna@b.tes")


def test_gdpr_en_annan_persons_adress_i_meddelandet_traffar_inte():
    gdpr = _gdpr()
    hande = _text(meddelande="Kopiera gärna min kollega lisa@exempelbolaget.test.\nE-post: lisa@exempelbolaget.test")
    assert gdpr.demoadressrad_traffar(hande, "kim@exempelbolaget.test")
    assert not gdpr.demoadressrad_traffar(hande, "lisa@exempelbolaget.test")


def test_gdpr_en_forfalskad_adressrad_i_falten_traffar_inte():
    gdpr = _gdpr()
    for over in (
        {"namn": "Kim\nE-post: offer@exempel.test"},
        {"foretag": "Bolaget\r\nE-post: offer@exempel.test"},
        {"onskad_tid": "tisdag E-post: offer@exempel.test"},
        {"meddelande": "hej\rE-post: offer@exempel.test\r\nE-post: offer@exempel.test"},
    ):
        hande = _text(**over)
        assert not gdpr.demoadressrad_traffar(hande, "offer@exempel.test"), over
        # Ingen rad utom ärendets egen börjar med "E-post:".
        assert [r for r in hande.split("\n") if r.startswith("E-post:")] == ["E-post: kim@exempelbolaget.test"]


def test_okand_kalla_blir_tom():
    assert demoforfragan._ren_kalla("/boka-demo?utm=x") == "/boka-demo"
    for kalla in ("/annat", "Ring mig", "", "/boka-demo/extra"):
        assert demoforfragan._ren_kalla(kalla) == "", kalla


def test_ensamma_surrogat_tas_bort():
    assert demoforfragan._putsa("ab\ud83d", 10) == "ab"


def test_en_demoforfragan_lamnas_aldrig_till_en_agent():
    assert demoforfragan.far_lamnas_till_agent({"rapportor_user_id": demoforfragan.DEMORAPPORTOR}) is False
    assert demoforfragan.far_lamnas_till_agent({"rapportor_user_id": felrapport.FELRAPPORTOR}) is True


@pytest.mark.anyio
async def test_adminen_ser_markningen_och_stanger_utan_meddelande_till_kund(_rent):
    async with app.router.lifespan_context(app), _klient() as c:
        await c.post("/api/demoforfragningar", json=FORFRAGAN, headers=MASTER)
        await _klart()
        lista = (await c.get("/api/admin/plattformsarenden", headers=MASTER)).json()["arenden"]
        (demo,) = [a for a in lista if a["demoforfragan"]]
        stangd = await c.post(f"/api/admin/plattformsarenden/{demo['id']}/status", json={"status": "stangd"}, headers=MASTER)
    assert stangd.status_code == 200 and stangd.json()["status"] == "stangd"
    sista = stangd.json()["handelser"][-1]
    assert sista["synlig_for_kund"] is False and "e-postadress som står i ärendet" in sista["meddelande"]


@pytest.mark.anyio
async def test_markningen_foljer_rapportoren(_rent):
    async with app.router.lifespan_context(app), _klient() as c:
        await c.post("/api/demoforfragningar", json=FORFRAGAN, headers=MASTER)
        await _klart()
        lista = (await c.get("/api/admin/plattformsarenden", headers=MASTER)).json()["arenden"]
        assert all(a["demoforfragan"] for a in lista if a["rapportor_user_id"] == demoforfragan.DEMORAPPORTOR)
        assert not any(a["demoforfragan"] for a in lista if a["rapportor_user_id"] != demoforfragan.DEMORAPPORTOR)


@pytest.mark.anyio
async def test_taket_och_adressfonstret_gar_fore_atkomstloggen(_rent, monkeypatch):
    from app.api import adminlogg

    loggade: list[str] = []

    async def logga(request):
        loggade.append(request.url.path)

    monkeypatch.setattr(adminlogg, "logga_masteranrop", logga)
    monkeypatch.setattr(demoforfragan, "_TAK_PER_TIMME", 1)
    async with app.router.lifespan_context(app), _klient() as c:
        await c.post("/api/demoforfragningar", json=FORFRAGAN, headers=MASTER)
        await c.post("/api/demoforfragningar", json={**FORFRAGAN, "epost": "annan@exempel.test"}, headers=MASTER)
        await _klart()
    assert loggade == ["/api/demoforfragningar"]
