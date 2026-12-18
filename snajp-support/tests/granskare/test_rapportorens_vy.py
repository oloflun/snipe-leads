"""Granskarens vy är rapportörens vy (resten av K2).

Granskaren fotograferar kundens sida, och jämförelsen mellan databasen och appen (2.5)
kräver samma rader som den som anmälde felet ser. Därför:

1. Sessionens omfång är rapportörens: rollen och insynen läses i backenden ur ärendet
   (`rapportor_user_id`, `kund_workspace_id`) och registret (`profiles`, `medlemsinsyn`),
   aldrig ur rubrikerna webben skickar och aldrig ur något fångsten skickar.
   `GET /api/granskare/session` bär samma roll och insyn till webbens tillstånd.
2. Skrivskyddet hänger inte på rollen: en rapportör med rollen ägare ger granskaren inte
   en enda skrivning, varken i API:t eller i lagret.
3. Ett ärende som anmäldes under ett kundbesök av en plattformsadmin granskas inte: där
   utfärdas ingen biljett, och en session för ett sådant ärende gäller inte.
4. Det granskarens vy saknar jämfört med kundens står i en fast lista, och rapportens
   instruktion säger att de sakerna inte är fel.

Genom den riktiga appen med MemoryStorage. Postgres-delen står i
tests/db/test_granskarens_rapportor_db.py.
"""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from app import omfang as omfang_modul
from app.config import get_settings
from app.granskare import rapport as r
from app.granskare import session as gs
from app.granskare import vyn
from app.main import app

MASTER = {"X-API-Key": get_settings().snajp_master_api_key}
ARBETSYTA = "00000000-0000-4000-8000-0000000000ad"
RAPPORTOR = "00000000-0000-4000-8000-0000000000e1"
PRODUKT = "00000000-0000-4000-8000-0000000000f1"

FALT = {
    "rapportor_user_id": RAPPORTOR, "rapportor_namn": "Rapportör Prov",
    "vy": "egen", "roll": "saljare", "sida": "/dashboard/leads/alla",
    "gjorde": "Öppnade listan.", "hande": "Listan var tom.", "vantade": "Mina leads.",
}

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def pa(monkeypatch):
    monkeypatch.setenv("GRANSKARE_PA", "1")
    get_settings.cache_clear()
    yield
    monkeypatch.delenv("GRANSKARE_PA")
    get_settings.cache_clear()


def _klient() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def _registrera(kund: str, *, roll: str, insyn: dict | None = None, arbetsyta: str = ARBETSYTA) -> None:
    """Rapportören i registret, som `profiles` och `medlemsinsyn` i Postgres."""
    lager = app.state.storage
    lager._arbetsytor()[ARBETSYTA] = {
        "id": ARBETSYTA, "ss_tenant_id": kund, "name": "Rapportörens yta", "products": ["leads"], "addons": [],
    }
    lager._profiler()[RAPPORTOR] = {"workspace_id": arbetsyta, "role": roll}
    if insyn is None:
        lager._medlemsinsyn().pop((ARBETSYTA, RAPPORTOR), None)
    else:
        lager._medlemsinsyn()[(ARBETSYTA, RAPPORTOR)] = insyn


async def _kund(c: AsyncClient, slug: str) -> str:
    svar = await c.post("/api/keys", headers=MASTER, json={"tenant_name": slug, "slug": slug, "kraver_avtal": False})
    assert svar.status_code in (200, 201), svar.text
    return str(next(t for t in await app.state.storage.list_tenants() if t.get("slug") == slug)["id"])


async def _session(c: AsyncClient, slug: str, **ovrigt) -> tuple[str, str, dict]:
    """Kunden, ett ärende i ARBETSYTA och en inlöst session. Svarar med kundens id,
    sessionen och ärendet."""
    kund = await _kund(c, slug)
    arende = await app.state.storage.skapa_plattformsarende(
        {**FALT, "kund_tenant_slug": slug, "kund_workspace_id": ARBETSYTA, **ovrigt}
    )
    biljett = await gs.utfarda_biljett(app.state.storage, arende_id=arende["id"], arbetsyta=ARBETSYTA)
    inlost = await c.post("/api/granskare/inlos", headers={**MASTER, "X-Snajp-Biljett": biljett})
    assert inlost.status_code == 200, inlost.text
    return kund, inlost.json()["session"], arende


# -- 1. Rapportörens roll och insyn ------------------------------------------------------


async def test_sessionen_bar_rapportorens_roll_och_insyn_ur_registret(pa):
    async with app.router.lifespan_context(app), _klient() as c:
        kund, session, _ = await _session(c, "rapportor-a")
        nyckel = {"X-API-Key": session}

        _registrera(kund, roll="saljare", insyn={"produkter": [PRODUKT], "bara_tilldelade": True, "far_kora_iris": False})
        svar = await c.get("/api/granskare/session", headers=nyckel)
        assert svar.status_code == 200, svar.text
        assert svar.json()["rapportor"] == {
            "roll": "saljare", "insyn": {"produkter": [PRODUKT], "tilldelade": True, "kor_iris": False},
        }

        # Ägaren och adminen ser allt: ingen insyn, som i webbens tillstånd för dem.
        for lagrat, roll in (("owner", "agare"), ("admin", "admin"), ("member", "admin")):
            _registrera(kund, roll=lagrat)
            assert (await c.get("/api/granskare/session", headers=nyckel)).json()["rapportor"] == {"roll": roll, "insyn": None}

        # Läsaren med alla produkter, och en säljare utan rad i medlemsinsyn: ingenting.
        _registrera(kund, roll="viewer", insyn={"produkter": None, "bara_tilldelade": False, "far_kora_iris": False})
        assert (await c.get("/api/granskare/session", headers=nyckel)).json()["rapportor"] == {
            "roll": "lasare", "insyn": {"produkter": None, "tilldelade": False, "kor_iris": False},
        }
        _registrera(kund, roll="saljare")
        assert (await c.get("/api/granskare/session", headers=nyckel)).json()["rapportor"] == {
            "roll": "saljare", "insyn": {"produkter": [], "tilldelade": False, "kor_iris": False},
        }


async def test_omfanget_kommer_ur_registret_aldrig_ur_rubrikerna(pa, monkeypatch):
    satta: list = []
    riktig = omfang_modul.satt

    def spela_in(o):
        satta.append(o)
        riktig(o)

    monkeypatch.setattr(omfang_modul, "satt", spela_in)
    async with app.router.lifespan_context(app), _klient() as c:
        kund, session, _ = await _session(c, "rapportor-b")
        _registrera(kund, roll="saljare", insyn={"produkter": [PRODUKT], "bara_tilldelade": True, "far_kora_iris": True})
        # Webben (eller vem som helst med sessionen) skickar ägarens rubriker: de läses inte.
        rubriker = {
            "X-API-Key": session, "X-Snajp-User": "00000000-0000-4000-8000-0000000000ee",
            "X-Snajp-Roll": "agare", "X-Snajp-Insyn": '{"produkter": null}',
        }
        satta.clear()
        svar = await c.get("/api/leads/prospects", headers=rubriker)
        assert svar.status_code == 200, svar.text
        assert satta, "omfånget sattes"
        o = satta[-1]
        assert (o.anvandare, o.roll, o.produkter, o.bara_tilldelade, o.kor_iris) == (
            RAPPORTOR, "saljare", frozenset({PRODUKT}), True, True,
        )

        # Rapportören har bytt roll: nästa läsning följer registret, utan ny biljett.
        _registrera(kund, roll="owner")
        satta.clear()
        assert (await c.get("/api/leads/prospects", headers=rubriker)).status_code == 200
        assert (satta[-1].roll, satta[-1].filtrerar) == ("agare", False)


async def test_en_rapportor_utanfor_arendets_arbetsyta_ger_ingen_insyn(pa, monkeypatch):
    """Rapportören har lämnat arbetsytan (eller finns i en annan): granskaren ser mindre,
    aldrig mer. Läsarens roll utan insyn, som för en medlem utan rad i medlemsinsyn."""
    satta: list = []
    riktig = omfang_modul.satt
    monkeypatch.setattr(omfang_modul, "satt", lambda o: (satta.append(o), riktig(o)))
    async with app.router.lifespan_context(app), _klient() as c:
        kund, session, _ = await _session(c, "rapportor-c")
        _registrera(kund, roll="owner", arbetsyta="00000000-0000-4000-8000-0000000000fe")
        nyckel = {"X-API-Key": session}
        assert (await c.get("/api/granskare/session", headers=nyckel)).json()["rapportor"] == {
            "roll": "lasare", "insyn": {"produkter": [], "tilldelade": False, "kor_iris": False},
        }
        satta.clear()
        assert (await c.get("/api/leads/prospects", headers=nyckel)).status_code == 200
        assert (satta[-1].roll, satta[-1].produkter) == ("lasare", frozenset())

        # Arbetsytan hos en annan kund: samma sak, fast rapportören står i den.
        _registrera("00000000-0000-4000-8000-00000000dead", roll="owner")
        assert (await c.get("/api/granskare/session", headers=nyckel)).json()["rapportor"]["roll"] == "lasare"


# -- 2. Skrivskyddet hänger inte på rollen -------------------------------------------------


async def test_en_agare_som_rapportor_ger_granskaren_ingen_skrivning(pa):
    async with app.router.lifespan_context(app), _klient() as c:
        kund, session, _ = await _session(c, "rapportor-d")
        _registrera(kund, roll="owner")
        nyckel = {"X-API-Key": session, "X-Snajp-User": RAPPORTOR, "X-Snajp-Roll": "agare"}
        assert (await c.get("/api/granskare/session", headers=nyckel)).json()["rapportor"]["roll"] == "agare"

        fore = await app.state.storage.list_kb(kund)
        for metod, vag, kropp in (
            ("POST", "/api/kb", {"articles": [{"title": "Ny", "content": "Text.", "category": "ovrigt"}]}),
            ("PUT", "/api/leads/erbjudanden", {}),
            ("PATCH", "/api/leads/prospects/00000000-0000-4000-8000-000000000001", {}),
            ("DELETE", "/api/kb/00000000-0000-4000-8000-000000000001", None),
            ("POST", "/api/leads/korningar/00000000-0000-4000-8000-000000000001/utkast/skriv", {}),
        ):
            svar = await c.request(metod, vag, headers=nyckel, json=kropp)
            assert svar.status_code == 403, f"{metod} {vag}: {svar.status_code}"
            assert svar.json()["detail"]["code"] == "granskare_las", f"{metod} {vag}"
        assert await app.state.storage.list_kb(kund) == fore


async def test_lagrets_las_galler_ocksa_med_agarens_omfang():
    """Lagrets lås (K1) frågar inte efter rollen: med märket och ägarens omfång vägrar
    minnet en skrivning lika väl."""
    from app.storage.lasskydd import SkrivningNekad
    from app.storage.memory import MemoryStorage

    lager = MemoryStorage()
    kund = await lager.create_tenant(slug="rapportor-las", name="Låsprov")
    omfang_modul.satt(omfang_modul.Omfang(anvandare=RAPPORTOR, roll="agare", kor_iris=True))
    token = gs.satt_endast_lasning(True)
    try:
        with pytest.raises(SkrivningNekad):
            await lager.create_lead_list(kund["id"], titel="Ny lista", icp={}, antal=5)
    finally:
        gs.nolla_endast_lasning(token)
        omfang_modul.satt(None)


# -- 3. Ett kundbesök av en admin granskas inte ------------------------------------------------


async def test_ett_arende_fran_ett_kundbesok_far_ingen_biljett_och_ingen_session(pa):
    async with app.router.lifespan_context(app), _klient() as c:
        kund = await _kund(c, "rapportor-e")
        _registrera(kund, roll="owner")
        arende = await app.state.storage.skapa_plattformsarende(
            {**FALT, "kund_tenant_slug": "rapportor-e", "kund_workspace_id": ARBETSYTA, "besok_av_admin": True}
        )
        with pytest.raises(gs.BiljettNekad) as nej:
            await gs.utfarda_biljett(app.state.storage, arende_id=arende["id"], arbetsyta=ARBETSYTA)
        assert nej.value.skal == "besok_av_admin"

        # En biljett som ändå finns i lagret (skapad förbi utfärdandet) ger ingen läsning.
        from datetime import datetime, timedelta, timezone

        biljett = gs.BILJETT_PREFIX + "x" * 43
        await app.state.storage.skapa_granskarbiljett(
            arende_id=arende["id"], tenant_id=kund, kund_workspace_id=ARBETSYTA, kund_tenant_slug="rapportor-e",
            biljett_hash=gs._summa(biljett), giltig_till=datetime.now(timezone.utc) + timedelta(minutes=5),
        )
        inlost = await c.post("/api/granskare/inlos", headers={**MASTER, "X-Snajp-Biljett": biljett})
        assert inlost.status_code == 401, inlost.text
        # Och läsningens eget uppslag: ärendet ger ingen rapportör att låna vyn av.
        assert await gs.rapportoren(app.state.storage, {
            "arende_id": arende["id"], "tenant_id": kund, "biljett_id": "00000000-0000-4000-8000-0000000000b1",
        }) is None


# -- 4. Det granskarens vy saknar ----------------------------------------------------------------


def test_listan_over_det_vyn_saknar_ar_fast_och_star_i_rapportens_instruktion():
    assert isinstance(vyn.SAKNAS_I_GRANSKARENS_VY, tuple) and len(vyn.SAKNAS_I_GRANSKARENS_VY) >= 5
    nycklar = [n for n, _ in vyn.SAKNAS_I_GRANSKARENS_VY]
    assert len(set(nycklar)) == len(nycklar)
    for nyckel in ("hjalprutan", "notiserna", "arbetsytemenyns_inloggade_lage", "skrivningar", "adminytan"):
        assert nyckel in nycklar, nyckel
    instruktion = r.prompt({"id": "x", "nummer": "F-AAAA", "sida": "/dashboard"},
                           r.Fangst(adress="/dashboard", bilder={"bred": "data:image/png;base64,AA=="}, text="", status={}))
    system = instruktion[0]["content"]
    assert vyn.instruktionsrad() in system
    for _, beskrivning in vyn.SAKNAS_I_GRANSKARENS_VY:
        assert beskrivning in system, beskrivning
    assert "inte fel" in vyn.instruktionsrad()
    assert "granskare_las" in vyn.instruktionsrad()
