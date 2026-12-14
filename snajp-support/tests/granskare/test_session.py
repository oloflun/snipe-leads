"""Granskarsessionen (den autonoma supportagenten, uppgift 2.1).

Planens fem prov, genom den riktiga appen med MemoryStorage:

1. En skrivning nekas i API:t (webbens del står i lib/snajp/granskare.test.ts).
2. En annan arbetsyta nekas: vid utfärdandet, och sessionen ser bara ärendets kund.
3. En adminsida nekas.
4. En gammal eller använd biljett nekas, och en session som gått ut likaså.
5. Biljetten och sessionen står aldrig i en adress, en logg eller ett felmeddelande.

Och brytaren: av som standard, och av betyder att ingenting godtas.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import get_settings
from app.granskare import session as gs
from app.main import app

MASTER = {"X-API-Key": get_settings().snajp_master_api_key}

ARBETSYTA_A = "00000000-0000-4000-8000-0000000000aa"
ARBETSYTA_B = "00000000-0000-4000-8000-0000000000bb"

FALT = {
    "rapportor_user_id": "00000000-0000-4000-8000-000000000001", "rapportor_namn": "Rapportör Prov",
    "vy": "egen", "roll": "owner", "sida": "/dashboard/leads/kampanjer",
    "gjorde": "Tryckte på Spara.", "hande": "Knappen blev grå.", "vantade": "Att det sparas.",
}

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def pa(monkeypatch):
    """Slår på GRANSKARE_PA för ett test, och av igen efteråt."""
    monkeypatch.setenv("GRANSKARE_PA", "1")
    get_settings.cache_clear()
    yield
    monkeypatch.delenv("GRANSKARE_PA")
    get_settings.cache_clear()


def _klient() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _kund(c: AsyncClient, slug: str) -> dict:
    svar = await c.post("/api/keys", headers=MASTER, json={"tenant_name": slug, "slug": slug, "kraver_avtal": False})
    assert svar.status_code in (200, 201), svar.text
    return {"X-API-Key": svar.json()["api_key"]}


async def _arende(slug: str, arbetsyta: str) -> dict:
    return await app.state.storage.skapa_plattformsarende(
        {**FALT, "kund_tenant_slug": slug, "kund_workspace_id": arbetsyta}
    )


async def _artikel(c: AsyncClient, nyckel: dict, titel: str) -> None:
    svar = await c.post("/api/kb", headers=nyckel,
                        json={"articles": [{"title": titel, "content": "Innehållet i artikeln.", "category": "ovrigt"}]})
    assert svar.status_code == 201, svar.text


async def _losa_in(c: AsyncClient, biljett: str):
    return await c.post("/api/granskare/inlos", headers={**MASTER, "X-Snajp-Biljett": biljett})


async def _uppsattning(c: AsyncClient) -> tuple[dict, dict, dict, str]:
    """Två kunder med var sin artikel, ett ärende hos A och en inlöst session för det."""
    a = await _kund(c, "granskprov-a")
    b = await _kund(c, "granskprov-b")
    await _artikel(c, a, "Artikel hos A")
    await _artikel(c, b, "Artikel hos B")
    arende = await _arende("granskprov-a", ARBETSYTA_A)
    biljett = await gs.utfarda_biljett(app.state.storage, arende_id=arende["id"], arbetsyta=ARBETSYTA_A)
    svar = await _losa_in(c, biljett)
    assert svar.status_code == 200, svar.text
    return a, b, arende, svar.json()["session"]


# -- Brytaren ------------------------------------------------------------------


async def test_brytaren_ar_av_som_standard():
    assert get_settings().granskare_pa is False
    async with app.router.lifespan_context(app):
        arende = await _arende("granskprov-a", ARBETSYTA_A)
        with pytest.raises(gs.GranskareAv):
            await gs.utfarda_biljett(app.state.storage, arende_id=arende["id"], arbetsyta=ARBETSYTA_A)


async def test_av_godtas_ingen_session_som_utfardats_medan_den_var_pa(monkeypatch):
    monkeypatch.setenv("GRANSKARE_PA", "1")
    get_settings.cache_clear()
    try:
        async with app.router.lifespan_context(app), _klient() as c:
            _, _, arende, session = await _uppsattning(c)
            biljett = await gs.utfarda_biljett(app.state.storage, arende_id=arende["id"], arbetsyta=ARBETSYTA_A)
            monkeypatch.setenv("GRANSKARE_PA", "0")
            get_settings.cache_clear()
            assert (await c.get("/api/kb", headers={"X-API-Key": session})).status_code == 401
            assert (await c.get("/api/granskare/session", headers={"X-API-Key": session})).status_code == 401
            assert (await _losa_in(c, biljett)).status_code == 404
    finally:
        monkeypatch.delenv("GRANSKARE_PA")
        get_settings.cache_clear()


def test_bara_1_och_true_ar_pa(monkeypatch):
    for varde, vantat in (("1", True), ("true", True), ("TRUE", True), ("yes", False), ("on", False), ("", False)):
        monkeypatch.setenv("GRANSKARE_PA", varde)
        get_settings.cache_clear()
        assert get_settings().granskare_pa is vantat, varde
    monkeypatch.delenv("GRANSKARE_PA")
    get_settings.cache_clear()


# -- Prov 1: en skrivning nekas i API:t ------------------------------------------


async def test_sessionen_laser_men_varje_skrivning_nekas(pa):
    async with app.router.lifespan_context(app), _klient() as c:
        _, _, _, session = await _uppsattning(c)
        nyckel = {"X-API-Key": session}

        las = await c.get("/api/kb", headers=nyckel)
        assert las.status_code == 200, las.text
        assert [a["title"] for a in las.json()["articles"] if a["title"].startswith("Artikel hos")] == ["Artikel hos A"]

        artikel_id = las.json()["articles"][0]["id"]
        for metod, vag, kropp in (
            ("POST", "/api/kb", {"articles": [{"title": "Ny artikel", "content": "Innehållet i artikeln.", "category": "ovrigt"}]}),
            ("DELETE", f"/api/kb/{artikel_id}", None),
            ("PUT", "/api/leads/soul", {"innehall": "x"}),
            ("PATCH", "/api/crm/v1/companies/00000000-0000-4000-8000-000000000001", {"name": "x"}),
            ("POST", "/api/crm/v1/companies", {"name": "x"}),
        ):
            svar = await c.request(metod, vag, headers=nyckel, json=kropp)
            assert svar.status_code == 403, (metod, vag, svar.status_code, svar.text)
            assert svar.json()["detail"]["code"] == "granskare_las", (metod, vag)

        # Ingenting skrevs: A har fortfarande bara sin egen artikel.
        efter = await c.get("/api/kb", headers=nyckel)
        assert [a["title"] for a in efter.json()["articles"]] == [a["title"] for a in las.json()["articles"]]


async def test_en_lasning_som_annars_skriver_gor_det_inte_at_granskaren(pa, monkeypatch):
    from app.api import leads_produkter

    anrop: list[dict] = []

    async def lista(storage, tenant_id, **kw):
        anrop.append(kw)
        return []

    monkeypatch.setattr(leads_produkter.produkter, "lista", lista)
    async with app.router.lifespan_context(app), _klient() as c:
        a, _, _, session = await _uppsattning(c)
        assert (await c.get("/api/leads/produkter", headers={"X-API-Key": session})).status_code == 200
        assert (await c.get("/api/leads/produkter", headers=a)).status_code == 200
    # Granskaren flyttar inte kundens lista; kunden själv gör det som förut.
    assert [k["flytta"] for k in anrop] == [False, True]


async def test_utkastkon_rattar_inte_kundens_utkast_at_granskaren(pa, monkeypatch):
    """GET /api/leads/queue rättar ett äldre utkast i lagret när det läses. Granskaren
    får se det rättade utkastet, men ingenting skrivs åt den."""
    from app.api import leads as leads_api

    sparade: list[str] = []

    async def kon(tenant_id, limit=200):
        return [{"message_id": "00000000-0000-4000-8000-0000000000c1", "body": "Hej", "subject": "Ämne"}]

    async def spara(tenant_id, message_id, *, subject, body):
        sparade.append(body)

    monkeypatch.setattr(leads_api, "sla_ihop", lambda *a, **kw: "Rättad text")
    async with app.router.lifespan_context(app), _klient() as c:
        a, _, _, session = await _uppsattning(c)
        monkeypatch.setattr(app.state.storage, "list_review_queue", kon)
        monkeypatch.setattr(app.state.storage, "update_outreach_message_text", spara)
        granskarens = await c.get("/api/leads/queue", headers={"X-API-Key": session})
        assert granskarens.status_code == 200, granskarens.text
        assert granskarens.json()["items"][0]["body"] == "Rättad text"
        assert sparade == []
        # Kunden själv rättar utkastet i lagret som förut.
        assert (await c.get("/api/leads/queue", headers=a)).status_code == 200
    assert sparade == ["Rättad text"]


# -- Prov 2: en annan arbetsyta nekas --------------------------------------------


async def test_biljetten_utfardas_bara_for_arendets_arbetsyta(pa):
    async with app.router.lifespan_context(app), _klient() as c:
        await _kund(c, "granskprov-a")
        arende = await _arende("granskprov-a", ARBETSYTA_A)
        with pytest.raises(gs.BiljettNekad) as fel:
            await gs.utfarda_biljett(app.state.storage, arende_id=arende["id"], arbetsyta=ARBETSYTA_B)
        assert fel.value.skal == "annan_arbetsyta"
        with pytest.raises(gs.BiljettNekad):
            await gs.utfarda_biljett(app.state.storage, arende_id="00000000-0000-4000-8000-0000000000ff",
                                     arbetsyta=ARBETSYTA_A)
        # Ett ärende vars kund inte finns ger ingen biljett.
        okand = await _arende("finns-inte", ARBETSYTA_A)
        with pytest.raises(gs.BiljettNekad) as fel:
            await gs.utfarda_biljett(app.state.storage, arende_id=okand["id"], arbetsyta=ARBETSYTA_A)
        assert fel.value.skal == "kunden_saknas"
        # Hjälpens gemensamma kund, som alla kunder delar, får aldrig en biljett.
        await _kund(c, get_settings().hjalp_tenant_slug)
        hjalpen = await _arende(get_settings().hjalp_tenant_slug, ARBETSYTA_A)
        with pytest.raises(gs.BiljettNekad) as fel:
            await gs.utfarda_biljett(app.state.storage, arende_id=hjalpen["id"], arbetsyta=ARBETSYTA_A)
        assert fel.value.skal == "hjalpens_kund"


async def test_sessionen_ser_bara_arendets_kund(pa):
    async with app.router.lifespan_context(app), _klient() as c:
        _, b, arende, session = await _uppsattning(c)
        info = await c.get("/api/granskare/session", headers={"X-API-Key": session})
        assert info.status_code == 200, info.text
        assert info.json()["kund_tenant_slug"] == "granskprov-a"
        assert info.json()["kund_workspace_id"] == ARBETSYTA_A
        assert info.json()["arende_id"] == arende["id"]

        artiklar = (await c.get("/api/kb", headers={"X-API-Key": session})).json()["articles"]
        assert "Artikel hos B" not in [a["title"] for a in artiklar]

        # B:s artikel med B:s id gäller inte A: varken som läsning eller radering.
        b_id = next(a["id"] for a in (await c.get("/api/kb", headers=b)).json()["articles"]
                    if a["title"] == "Artikel hos B")
        assert (await c.delete(f"/api/kb/{b_id}", headers={"X-API-Key": session})).status_code == 403
        assert "Artikel hos B" in [a["title"] for a in (await c.get("/api/kb", headers=b)).json()["articles"]]


# -- Prov 3: en adminsida nekas --------------------------------------------------


async def test_adminvagarna_nekas(pa):
    async with app.router.lifespan_context(app), _klient() as c:
        _, _, arende, session = await _uppsattning(c)
        nyckel = {"X-API-Key": session}
        for vag in ("/api/admin/tenants", "/api/admin/plattformsarenden", "/api/admin/runs"):
            svar = await c.get(vag, headers=nyckel)
            assert svar.status_code == 403, (vag, svar.status_code)
        # Hjälpens och plattformsärendenas vägar svarar som för varje annan kunds nyckel.
        assert (await c.get("/api/plattformsarenden", headers=nyckel)).status_code in (403, 404)
        # Inlösningen kräver master-nyckeln: en session kan inte lösa in en ny biljett.
        biljett = await gs.utfarda_biljett(app.state.storage, arende_id=arende["id"], arbetsyta=ARBETSYTA_A)
        assert (await c.post("/api/granskare/inlos", headers={**nyckel, "X-Snajp-Biljett": biljett})).status_code == 403


# -- Prov 4: en gammal eller använd biljett nekas ----------------------------------


async def test_en_anvand_biljett_nekas(pa):
    async with app.router.lifespan_context(app), _klient() as c:
        await _kund(c, "granskprov-a")
        arende = await _arende("granskprov-a", ARBETSYTA_A)
        biljett = await gs.utfarda_biljett(app.state.storage, arende_id=arende["id"], arbetsyta=ARBETSYTA_A)
        forsta = await _losa_in(c, biljett)
        assert forsta.status_code == 200
        andra = await _losa_in(c, biljett)
        assert andra.status_code == 401
        assert andra.json()["detail"]["code"] == "biljetten_galler_inte"


async def test_en_gammal_biljett_nekas(pa):
    async with app.router.lifespan_context(app), _klient() as c:
        await _kund(c, "granskprov-a")
        arende = await _arende("granskprov-a", ARBETSYTA_A)
        gammal = await gs.utfarda_biljett(app.state.storage, arende_id=arende["id"], arbetsyta=ARBETSYTA_A,
                                          nu=datetime.now(timezone.utc) - timedelta(minutes=10, seconds=1))
        svar = await _losa_in(c, gammal)
        assert svar.status_code == 401
        assert svar.json()["detail"]["code"] == "biljetten_galler_inte"


async def test_biljetten_galler_tio_minuter_och_sessionen_inte_langre(pa):
    async with app.router.lifespan_context(app), _klient() as c:
        await _kund(c, "granskprov-a")
        arende = await _arende("granskprov-a", ARBETSYTA_A)
        nu = datetime.now(timezone.utc)
        biljett = await gs.utfarda_biljett(app.state.storage, arende_id=arende["id"], arbetsyta=ARBETSYTA_A, nu=nu)
        utfall = await gs.losa_in(app.state.storage, biljett, nu=nu + timedelta(minutes=9))
        assert utfall is not None
        assert datetime.fromisoformat(utfall["giltig_till"]) == nu + gs.GILTIGHET
        session = utfall["session"]
        assert await gs.las_session(app.state.storage, session, nu=nu + timedelta(minutes=9, seconds=59))
        assert await gs.las_session(app.state.storage, session, nu=nu + timedelta(minutes=10)) is None

        # Genom API:t: sessionen som gått ut nekas, med samma svar som en okänd.
        for rad in app.state.storage._granskarbiljetter().values():
            rad["giltig_till"] = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
        utgangen = await c.get("/api/kb", headers={"X-API-Key": session})
        assert utgangen.status_code == 401


async def test_tva_samtidiga_inlosningar_ger_en_session(pa):
    import asyncio

    async with app.router.lifespan_context(app), _klient() as c:
        await _kund(c, "granskprov-a")
        arende = await _arende("granskprov-a", ARBETSYTA_A)
        biljett = await gs.utfarda_biljett(app.state.storage, arende_id=arende["id"], arbetsyta=ARBETSYTA_A)
        svar = await asyncio.gather(*(_losa_in(c, biljett) for _ in range(5)))
        assert sorted(s.status_code for s in svar) == [200, 401, 401, 401, 401]


async def test_en_biljett_ar_ingen_sessionsnyckel_och_tvartom(pa):
    async with app.router.lifespan_context(app), _klient() as c:
        await _kund(c, "granskprov-a")
        arende = await _arende("granskprov-a", ARBETSYTA_A)
        biljett = await gs.utfarda_biljett(app.state.storage, arende_id=arende["id"], arbetsyta=ARBETSYTA_A)
        assert (await c.get("/api/kb", headers={"X-API-Key": biljett})).status_code == 401
        session = (await _losa_in(c, biljett)).json()["session"]
        assert (await _losa_in(c, session)).status_code == 401
        assert (await c.get("/api/kb", headers={"X-API-Key": session + "x"})).status_code == 401


# -- Prov 5: aldrig i en adress, en logg eller ett felmeddelande --------------------


async def test_biljetten_star_aldrig_i_adressen_loggen_eller_felet(pa, caplog):
    caplog.set_level(logging.DEBUG)
    async with app.router.lifespan_context(app), _klient() as c:
        await _kund(c, "granskprov-a")
        arende = await _arende("granskprov-a", ARBETSYTA_A)
        biljett = await gs.utfarda_biljett(app.state.storage, arende_id=arende["id"], arbetsyta=ARBETSYTA_A)

        # I adressen godtas den inte: inlösningen läser bara huvudet.
        i_adressen = await c.post(f"/api/granskare/inlos?biljett={biljett}&x_snajp_biljett={biljett}",
                                  headers=MASTER)
        assert i_adressen.status_code == 401
        assert biljett not in i_adressen.text

        ratt = await _losa_in(c, biljett)
        session = ratt.json()["session"]
        assert biljett not in ratt.text
        assert ratt.headers.get("cache-control") == "no-store"

        # Felen säger inte vilket villkor som föll och upprepar aldrig det som skickades.
        # Ett annat sista tecken än nyckelns eget (var sextonde nyckel slutar på A).
        fel_nyckel = session[:-1] + ("B" if session[-1] != "B" else "C")
        for svar in (await _losa_in(c, biljett), await c.get("/api/kb", headers={"X-API-Key": fel_nyckel}),
                     await c.post("/api/kb", headers={"X-API-Key": session}, json={"articles": []})):
            assert svar.status_code in (401, 403)
            assert biljett not in svar.text and session not in svar.text
            assert session[len(gs.SESSION_PREFIX):][:12] not in svar.text

        # Lagret bär bara summorna.
        for rad in app.state.storage._granskarbiljetter().values():
            assert biljett not in str(rad) and session not in str(rad)

    # httpx loggar provklientens egen adress, där provet självt lade biljetten ovan. Allt
    # annat är appens loggar, och där står den aldrig.
    for post in caplog.records:
        if post.name == "httpx":
            continue
        text = post.getMessage()
        assert biljett not in text and session not in text, text


# -- Sessionens liv (K1) --------------------------------------------------------------

_STANG = {"typ": "status", "meddelande": None, "synlig_for_kund": False, "aktor": "plattformsadmin"}


async def test_sessionen_slutar_galla_direkt_nar_arendet_stangs(pa):
    async with app.router.lifespan_context(app), _klient() as c:
        _, _, arende, session = await _uppsattning(c)
        nyckel = {"X-API-Key": session}
        assert (await c.get("/api/kb", headers=nyckel)).status_code == 200
        # En biljett utfärdad före stängningen löses inte heller in efteråt.
        biljett = await gs.utfarda_biljett(app.state.storage, arende_id=arende["id"], arbetsyta=ARBETSYTA_A)
        await app.state.storage.andra_plattformsarende(arende["id"], status="stangd", handelse=_STANG)
        svar = await c.get("/api/kb", headers=nyckel)
        assert svar.status_code == 401, svar.text
        assert (await c.get("/api/granskare/session", headers=nyckel)).status_code == 401
        assert (await _losa_in(c, biljett)).status_code == 401
        # Ett återöppnat ärende väcker inte den gamla sessionen förrän den gäller igen: den
        # gäller så länge biljetten gäller och ärendet är öppet.
        await app.state.storage.andra_plattformsarende(arende["id"], status="undersoks", handelse=_STANG)
        assert (await c.get("/api/kb", headers=nyckel)).status_code == 200


async def test_sessionen_slutar_galla_direkt_nar_kunden_stangs_av_eller_pausas(pa):
    async with app.router.lifespan_context(app), _klient() as c:
        _, _, _, session = await _uppsattning(c)
        nyckel = {"X-API-Key": session}
        tid = next(t["id"] for t in await app.state.storage.list_tenants() if t.get("slug") == "granskprov-a")
        assert (await c.get("/api/kb", headers=nyckel)).status_code == 200
        await app.state.storage.set_tenant_active(tid, active=False)
        assert (await c.get("/api/kb", headers=nyckel)).status_code == 401
        await app.state.storage.set_tenant_active(tid, active=True)
        assert (await c.get("/api/kb", headers=nyckel)).status_code == 200
        await app.state.storage.set_tenant_status(tid, status="pausad")
        assert (await c.get("/api/kb", headers=nyckel)).status_code == 401


async def test_biljetten_utfardas_bara_for_en_aktiv_kund_och_ett_oppet_arende(pa):
    async with app.router.lifespan_context(app), _klient() as c:
        await _kund(c, "granskprov-a")
        arende = await _arende("granskprov-a", ARBETSYTA_A)
        biljett = await gs.utfarda_biljett(app.state.storage, arende_id=arende["id"], arbetsyta=ARBETSYTA_A)
        tid = next(t["id"] for t in await app.state.storage.list_tenants() if t.get("slug") == "granskprov-a")
        await app.state.storage.set_tenant_active(tid, active=False)
        with pytest.raises(gs.BiljettNekad) as fel:
            await gs.utfarda_biljett(app.state.storage, arende_id=arende["id"], arbetsyta=ARBETSYTA_A)
        assert fel.value.skal == "kunden_saknas"
        # En biljett som utfärdades medan kunden var aktiv löses inte in när den stängts av.
        assert (await _losa_in(c, biljett)).status_code == 401
        await app.state.storage.set_tenant_active(tid, active=True)
        await app.state.storage.andra_plattformsarende(arende["id"], status="stangd", handelse=_STANG)
        with pytest.raises(gs.BiljettNekad) as fel:
            await gs.utfarda_biljett(app.state.storage, arende_id=arende["id"], arbetsyta=ARBETSYTA_A)
        assert fel.value.skal == "arendet_stangt"
