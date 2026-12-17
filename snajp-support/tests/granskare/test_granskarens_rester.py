"""Granskarens rester efter säkerhetsläsningarna (K2, K2b och K3).

1. Granskarens tenant sätter användaren till biljettens id, vilket huvud anropet än bär:
   vägar som läser `X-Snajp-User` direkt (kalenderkopplingen, inkorgens inloggning,
   lägesbilden, triagen, CRM-API:ts aktör) kan inte peka på en annan användare.
2. Listan över det granskarens vy saknar bär läsningarna som går genom serveråtgärder och
   vyerna per användare, så att rapporten aldrig kallar dem kundens fel.
3. Rapportens kodfält `svarsfel` räknar inte ett anrop som nekats med 403 `granskare_las`.
4. Listans egen väg: 403 är noll rader (behörigheten skiljer), 401 ger ingen jämförelse.
5. En runda startar högst `GRANSKARE_PER_RUNDA` granskningar, äldst först; resten tas
   nästa runda.

Genom den riktiga appen med MemoryStorage, och dirigenten med påhittade motparter. Alla
namn och värden är påhittade.
"""

from __future__ import annotations

import json
from datetime import timedelta

import pytest
from httpx import ASGITransport, AsyncClient

from app.api import kalenderkoppling
from app.config import get_settings
from app.granskare import miljolage, vyn
from app.granskare import rapport as r
from app.granskare import session as gs
from app.ka import dirigent as d
from app.main import app

from .test_granskningens_start import (
    AVSANDARE,
    BAS_URL,
    INKORGAR,
    INKORGARNAS_SIDA,
    NU,
    Prov,
    _listsvar,
    instaellningar,
)

pytestmark = pytest.mark.anyio

MASTER = {"X-API-Key": get_settings().snajp_master_api_key}
ARBETSYTA = "00000000-0000-4000-8000-0000000000ad"
RAPPORTOR = "00000000-0000-4000-8000-0000000000e1"
ANNAN = "00000000-0000-4000-8000-0000000000ee"
FALT = {
    "rapportor_user_id": RAPPORTOR, "rapportor_namn": "Rapportör Prov",
    "vy": "egen", "roll": "owner", "sida": "/dashboard/kalender",
    "gjorde": "Öppnade kalendern.", "hande": "Ingen koppling syntes.", "vantade": "Min koppling.",
}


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


async def _session(c: AsyncClient, slug: str) -> tuple[str, str]:
    """Kunden, rapportören som ägare, ett ärende och en inlöst session: kundens id och sessionen."""
    svar = await c.post("/api/keys", headers=MASTER, json={"tenant_name": slug, "slug": slug, "kraver_avtal": False})
    assert svar.status_code in (200, 201), svar.text
    kund = str(next(t for t in await app.state.storage.list_tenants() if t.get("slug") == slug)["id"])
    lager = app.state.storage
    lager._arbetsytor()[ARBETSYTA] = {"id": ARBETSYTA, "ss_tenant_id": kund, "name": "Prov", "products": ["leads"],
                                      "addons": []}
    lager._profiler()[RAPPORTOR] = {"workspace_id": ARBETSYTA, "role": "owner"}
    arende = await lager.skapa_plattformsarende({**FALT, "kund_tenant_slug": slug, "kund_workspace_id": ARBETSYTA})
    biljett = await gs.utfarda_biljett(lager, arende_id=arende["id"], arbetsyta=ARBETSYTA)
    inlost = await c.post("/api/granskare/inlos", headers={**MASTER, "X-Snajp-Biljett": biljett})
    assert inlost.status_code == 200, inlost.text
    return kund, inlost.json()["session"]


# -- 1. Användaren är biljettens id ------------------------------------------------------


async def test_granskarens_anvandare_ar_biljettens_id_vilket_huvud_anropet_an_bar(pa, monkeypatch):
    fragade: list[str] = []

    async def anvandarens(_storage, _tenant_id, user_id):
        fragade.append(user_id)
        return []

    monkeypatch.setattr(kalenderkoppling.koppling, "anvandarens", anvandarens)
    async with app.router.lifespan_context(app), _klient() as c:
        _, session = await _session(c, "rester-a")
        biljett_id = (await c.get("/api/granskare/session", headers={"X-API-Key": session})).json()["biljett_id"]
        for rubriker in (
            {"X-API-Key": session, "X-Snajp-User": ANNAN},
            {"X-API-Key": session, "X-Snajp-User": RAPPORTOR},
            {"X-API-Key": session, "X-Snajp-User": "inte-ett-id"},
            {"X-API-Key": session},
        ):
            fragade.clear()
            svar = await c.get("/api/kalender/kopplingar", headers=rubriker)
            assert svar.status_code == 200, svar.text
            assert fragade == [biljett_id], rubriker.get("X-Snajp-User")

        # Två huvuden med samma namn: bara biljettens id når vägen.
        fragade.clear()
        svar = await c.get("/api/kalender/kopplingar",
                           headers=[("X-API-Key", session), ("X-Snajp-User", ANNAN), ("x-snajp-user", RAPPORTOR)])
        assert svar.status_code == 200, svar.text
        assert fragade == [biljett_id]


async def test_en_vanlig_nyckel_bar_huvudet_som_forut(pa, monkeypatch):
    fragade: list[str] = []

    async def anvandarens(_storage, _tenant_id, user_id):
        fragade.append(user_id)
        return []

    monkeypatch.setattr(kalenderkoppling.koppling, "anvandarens", anvandarens)
    async with app.router.lifespan_context(app), _klient() as c:
        svar = await c.get("/api/kalender/kopplingar",
                           headers={"X-API-Key": get_settings().snajp_demo_api_key, "X-Snajp-User": ANNAN})
        assert svar.status_code == 200, svar.text
        assert fragade == [ANNAN]


# -- 2. Det granskarens vy saknar ------------------------------------------------------------


def test_vyn_saknar_serveratgardernas_lasningar_och_vyerna_per_anvandare():
    rader = dict(vyn.SAKNAS_I_GRANSKARENS_VY)
    serveratgarder = rader.get("serveratgardernas_lasningar", "")
    for ord in ("Team", "Företaget", "säljlistan", "serveråtgärd"):
        assert ord in serveratgarder, ord
    per_anvandare = rader.get("vyerna_per_anvandare", "")
    for ord in ("kalender", "inkorg"):
        assert ord in per_anvandare.lower(), ord
    system = r._SYSTEM
    assert serveratgarder in system and per_anvandare in system
    assert serveratgarder in vyn.instruktionsrad() and per_anvandare in vyn.instruktionsrad()


# -- 3. Svarsfelen ------------------------------------------------------------------------


def _anrop(metod: str, vag: str, status: int, kropp=None) -> dict:
    return {"vy": "bred", "metod": metod, "url": f"{BAS_URL}{vag}", "typ": "fetch", "status": status,
            "innehallstyp": "application/json", **({"kropp": json.dumps(kropp)} if kropp is not None else {})}


GRANSKARE_LAS = {"detail": {"code": "granskare_las", "message": "The reviewer session can only read.",
                            "meddelande": "Granskarens session får bara läsa."}}


def test_svarsfel_raknar_inte_granskarens_eget_skrivskydd():
    fangst = r.Fangst(adress=f"{BAS_URL}/dashboard/kalender", bilder={"bred": "data:image/png;base64,AA=="},
                      text="", status={"bred": 200}, svar=[
                          _anrop("POST", "/dashboard/kalender", 403, GRANSKARE_LAS),
                          _anrop("PATCH", "/api/snajp-support/crm/bolag/x", 403, GRANSKARE_LAS),
                          _anrop("POST", "/api/snajp-support/kb", 403, {"detail": {"code": "lasroll"}}),
                          _anrop("GET", "/api/snajp-support/crm/bolag", 500, {"detail": "fel"}),
                          _anrop("POST", "/api/snajp-support/leads", 403, None),
                          _anrop("GET", "/api/snajp-support/kalender/kopplingar", 200, {"kopplingar": []}),
                      ])
    falt = r._kodens_falt({"nummer": "F-AAAA", "sida": "/dashboard/kalender"}, fangst)
    assert falt["svarsfel"] == [
        {"metod": "POST", "vag": "/api/snajp-support/kb", "status": 403},
        {"metod": "GET", "vag": "/api/snajp-support/crm/bolag", "status": 500},
        {"metod": "POST", "vag": "/api/snajp-support/leads", "status": 403},
    ]


# -- 4. Listans egen väg ----------------------------------------------------------------------


@pytest.mark.parametrize("sida,svar,ut", [
    (INKORGARNAS_SIDA, [_listsvar(INKORGAR, {"detail": "nekad"}, status=403)], 0),
    (INKORGARNAS_SIDA, [_listsvar(INKORGAR, {"detail": "ej inloggad"}, status=401)], None),
    (INKORGARNAS_SIDA, [_listsvar(INKORGAR, None, status=401)], None),
    (INKORGARNAS_SIDA, [_listsvar(INKORGAR, {"detail": "nekad"}, status=403),
                        _listsvar(INKORGAR, {"detail": "nekad"}, status=403, vy="telefon")], 0),
    (INKORGARNAS_SIDA, [_listsvar(INKORGAR, {"detail": "nekad"}, status=403),
                        _listsvar(INKORGAR, None, status=401, vy="telefon")], None),
    ("/dashboard/mejl/avsandare", [_listsvar(AVSANDARE, None, status=401)], None),
])
def test_listans_vag_403_ar_noll_rader_och_401_ingen_jamforelse(sida, svar, ut):
    assert miljolage.vyns_antal(sida, svar) == ut


# -- 5. Taket per runda ----------------------------------------------------------------------


def test_taket_per_runda_ar_en_installning_med_rimligt_forval():
    from pathlib import Path

    from app.config import Settings

    assert Settings().granskare_per_runda == d.GRANSKNINGAR_PER_RUNDA
    assert 1 <= d.GRANSKNINGAR_PER_RUNDA <= 5
    text = (Path(__file__).resolve().parents[3] / "DEPLOY.md").read_text(encoding="utf-8")
    assert "`GRANSKARE_PER_RUNDA`" in text


async def test_en_runda_startar_hogst_taket_av_granskningar_aldst_forst():
    p = Prov()
    await p.kund()
    arenden = []
    for i in range(5):
        a = await p.arende(sida=f"/dashboard/leads/kampanjer/{i}")
        arenden.append(a)
    # Det äldsta ärendet skapades sist: ordningen är tiden, inte skapandet i provet.
    for i, a in enumerate(arenden):
        p.s._plattformsarenden()[a["id"]]["created_at"] = NU - timedelta(minutes=10 * (len(arenden) - i))
    p.s._plattformsarenden()[arenden[4]["id"]]["created_at"] = NU - timedelta(hours=5)
    ordning = [arenden[4], arenden[0], arenden[1], arenden[2], arenden[3]]

    settings = instaellningar(granskare_per_runda=2)
    logg = await p.kor(settings=settings)
    granskade = [a for a in ordning if await p.s.list_granskningar(a["id"])]
    assert granskade == ordning[:2]
    assert [x["adress"] for x in p.fangst.anrop] == [BAS_URL + a["sida"] for a in ordning[:2]]
    assert any("rundans tak" in rad for rad in logg)
    # Ingen av de väntande får ett varv eller en biljett i rundan: de tas nästa runda.
    for a in ordning[2:]:
        assert await p.varv(a["id"]) == []
    assert len(p.s._granskarbiljetter()) == 2

    await p.kor(settings=settings)
    assert [a for a in ordning if await p.s.list_granskningar(a["id"])] == ordning[:4]
    await p.kor(settings=settings)
    assert all([await p.s.list_granskningar(a["id"]) for a in ordning])
    assert len(p.fangst.anrop) == 5


async def test_utan_installning_galler_forvalet_och_ett_tak_under_ett_ar_ett():
    for varde, vantat in ((None, d.GRANSKNINGAR_PER_RUNDA), (0, 1), (-3, 1)):
        p = Prov()
        await p.kund()
        for i in range(d.GRANSKNINGAR_PER_RUNDA + 2):
            await p.arende(sida=f"/dashboard/leads/kampanjer/{i}")
        settings = instaellningar() if varde is None else instaellningar(granskare_per_runda=varde)
        await p.kor(settings=settings)
        assert len(p.fangst.anrop) == vantat, varde
