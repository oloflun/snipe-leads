"""Adminbeviset: plattformsadmin ser driftens uppgifter i kundens vyer (orkestratörens beslut 2026-12-06, S9).

Next-proxyn sätter `X-Snajp-Admin-Bevis: <userId>.<ts>.<hmac>` när sessionens användare är
plattformsadmin, hmac = HMAC-SHA256(master-nyckeln, "<sha256(kundens nyckel)>|<userId>|<ts>").
Api:t godtar det bara om HMAC:en stämmer, tiden ligger inom fem minuter och id:t står i
platform_admins. Då behålls kostnaden och felets klassnamn; annars strippas de som för kunden.

Varje förfalskning prövas mot samma vägar som ett giltigt bevis: körningen (en och listan),
jobbets pollning, ringlistan, prospektet och listraden. Lagringen är MemoryStorage
(`plattformsadmins`); funktionen i Postgres (migration 193) har samma villkor som adminloggen.
"""

from __future__ import annotations

import time

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.adminbevis import BEVIS_RUBRIK, GILTIGHET_S, las_bevis, signera
from app.config import DEFAULT_TENANT_ID, get_settings
from app.main import app

from .test_kontaktspar_for_kund import EFTERKONTROLL, SPAR

T = DEFAULT_TENANT_ID
NYCKEL = get_settings().snajp_demo_api_key
MASTER = get_settings().snajp_master_api_key
ADMIN = "11111111-2222-4333-8444-555555555555"
OKAND = "99999999-2222-4333-8444-555555555555"
JOBB = "00000000-0000-4000-9000-00000000adb1"

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _bevis(*, user=ADMIN, ts=None, master=MASTER, nyckel=NYCKEL, hmac_=None) -> str:
    ts = int(time.time()) if ts is None else ts
    return f"{user}.{ts}.{hmac_ or signera(master, nyckel, user, ts)}"


# -- Den rena prövningen ------------------------------------------------------

def test_ett_giltigt_bevis_ger_admins_id():
    assert las_bevis(_bevis(), api_nyckel=NYCKEL, master=MASTER) == ADMIN


@pytest.mark.parametrize("rubrik", [
    None, "", "trasig", "a.b", "a.b.c.d", f"{ADMIN}.inte_tal.{'0' * 64}", f"{ADMIN}.{int(time.time())}.kort",
])
def test_en_trasig_rubrik_ar_inget_bevis(rubrik):
    assert las_bevis(rubrik, api_nyckel=NYCKEL, master=MASTER) is None


def test_utan_master_nyckel_finns_inget_bevis():
    assert las_bevis(_bevis(), api_nyckel=NYCKEL, master="") is None


def test_tiden_galler_fem_minuter_at_bada_hall():
    nu = int(time.time())
    assert las_bevis(_bevis(ts=nu - GILTIGHET_S + 5), api_nyckel=NYCKEL, master=MASTER) == ADMIN
    assert las_bevis(_bevis(ts=nu - GILTIGHET_S - 5), api_nyckel=NYCKEL, master=MASTER) is None
    assert las_bevis(_bevis(ts=nu + GILTIGHET_S + 5), api_nyckel=NYCKEL, master=MASTER) is None


# -- Genom HTTP-lagret -------------------------------------------------------

#: Varje förfalskning ska ge exakt det kunden får.
FORFALSKNINGAR = {
    "fel_hmac": lambda: _bevis(hmac_="0" * 64),
    "fel_nyckel_i_hmac": lambda: _bevis(master="inte-master-nyckeln"),
    "gammal_ts": lambda: _bevis(ts=int(time.time()) - GILTIGHET_S - 60),
    "okand_admin": lambda: _bevis(user=OKAND),
    "annan_kund_i_underlaget": lambda: _bevis(nyckel="snajp_annan_kunds_nyckel"),
    "admin_id_bytt": lambda: _bevis().replace(ADMIN, OKAND, 1),
}


async def _forbered(storage) -> dict:
    storage.plattformsadmins.add(ADMIN)
    await storage.set_leads_job_status(
        T, job_id=JOBB, status="completed", scope="batch",
        korning={"klar": True, "mal": 5, "levererade": 5, "efterkontroll": EFTERKONTROLL,
                 "listspar_fel": "UndefinedColumnError"},
    )
    # Jobbets pollning (/api/jobs/{id}) bär hela tillståndet för en Iris-körning.
    pollat = await app.state.jobs.create(tenant_id=T)
    await app.state.jobs.complete(pollat, {"korning": {"efterkontroll": EFTERKONTROLL,
                                                      "listspar_fel": "UndefinedColumnError"}})
    ring = await storage.create_prospect(
        T, company_name="Bevisbolaget AB", contact_email="info@bevisbolaget.test", origin="ring",
        profil={"website": "https://bevisbolaget.test", "ort": "Umeå", "contact_phone": "090-12 34 56"},
    )
    await storage.spara_kontaktspar(T, prospect_id=ring["id"], spar=SPAR)
    iris = await storage.create_prospect(T, company_name="Bevisiris AB", contact_email="info@bevisiris.test", origin="iris")
    await storage.spara_kontaktspar(T, prospect_id=iris["id"], spar=SPAR)
    lista = await storage.create_lead_list(T, titel="Ej kvalificerade, bevis", icp={}, antal=1)
    rad = await storage.add_lead_list_item(T, list_id=lista["id"], company_name="Bevislistan AB")
    await storage.spara_kontaktspar(T, item_id=rad["id"], spar=SPAR)
    return {"ring": ring["id"], "iris": iris["id"], "lista": lista["id"], "jobb": pollat}


async def _las(huvud: dict, id_: dict) -> dict:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as k:
        en = await k.get(f"/api/leads/korningar/{JOBB}", headers=huvud)
        alla = await k.get("/api/leads/korningar", headers=huvud)
        ring = await k.get("/api/leads/samtal?lista=ring", headers=huvud)
        ett = await k.get(f"/api/leads/prospects/{id_['ring']}", headers=huvud)
        prospekt = await k.get("/api/leads/prospects", headers=huvud)
        lista = await k.get(f"/api/leads/listor/{id_['lista']}", headers=huvud)
        jobb = await k.get(f"/api/jobs/{id_['jobb']}", headers=huvud)
    for s in (en, alla, ring, ett, prospekt, lista, jobb):
        assert s.status_code == 200, s.text
    p = prospekt.json()
    p = p["prospects"] if isinstance(p, dict) else p
    return {
        "korningar": [
            en.json()["korning"],
            next(r for r in alla.json()["korningar"] if r["job_id"] == JOBB)["korning"],
            jobb.json()["result"]["korning"],
        ],
        "spar": [
            next(r for r in ring.json()["rader"] if r["prospect_id"] == id_["ring"])["kontaktspar"],
            ett.json()["prospect"]["kontaktspar"],
            next(r for r in p if r["id"] == id_["iris"])["kontaktspar"],
            lista.json()["items"][0]["kontaktspar"],
        ],
    }


def _strippat(svar: dict) -> None:
    for k in svar["korningar"]:
        assert "kostnad" not in k["efterkontroll"] and "fel" not in k["efterkontroll"]
        assert k["efterkontroll"]["fore_placering"] == {"provade": 9, "till_iris": 2}
        assert k["listspar_fel"] is True
        assert "UndefinedColumnError" not in str(k) and "TimeoutError" not in str(k)
    for spar in svar["spar"]:
        assert "kostnad" not in spar


def _behallet(svar: dict) -> None:
    for k in svar["korningar"]:
        assert k["efterkontroll"]["kostnad"] == EFTERKONTROLL["kostnad"]
        assert k["efterkontroll"]["fel"] == "TimeoutError"
        assert k["efterkontroll"]["fore_placering"] == EFTERKONTROLL["fore_placering"]
        assert k["listspar_fel"] == "UndefinedColumnError"
    for spar in svar["spar"]:
        assert spar["kostnad"] == SPAR["kostnad"]


async def test_utan_bevis_strippas_driftens_uppgifter():
    async with app.router.lifespan_context(app):
        id_ = await _forbered(app.state.storage)
        _strippat(await _las({"X-API-Key": NYCKEL}, id_))


@pytest.mark.parametrize("namn", sorted(FORFALSKNINGAR))
async def test_ett_forfalskat_bevis_strippas_som_for_kunden(namn):
    async with app.router.lifespan_context(app):
        id_ = await _forbered(app.state.storage)
        _strippat(await _las({"X-API-Key": NYCKEL, BEVIS_RUBRIK: FORFALSKNINGAR[namn]()}, id_))


async def test_ett_giltigt_bevis_fran_plattformsadmin_behaller_kostnaden_och_felklassen():
    async with app.router.lifespan_context(app):
        id_ = await _forbered(app.state.storage)
        _behallet(await _las({"X-API-Key": NYCKEL, BEVIS_RUBRIK: _bevis()}, id_))
        # Beviset ändrar inte webbplatsbedömningens grind: den följer kunden (DEMO ser den inte här).


def _req(nyckel: str, bevis: str | None = None):
    from starlette.requests import Request

    huvud = [(b"x-api-key", nyckel.encode())]
    if bevis is not None:
        huvud.append((BEVIS_RUBRIK.encode(), bevis.encode()))
    return Request({"type": "http", "app": app, "headers": huvud})


async def test_beviset_galler_bara_med_den_nyckel_det_signerats_for():
    """Samma bevis bredvid en annan kunds nyckel är inget bevis."""
    from app.api.adminbevis import har_adminbevis

    async with app.router.lifespan_context(app):
        app.state.storage.plattformsadmins.add(ADMIN)
        assert await har_adminbevis(_req(NYCKEL, _bevis()), {"master": False}) is True
        assert await har_adminbevis(_req("snajp_annan_kunds_nyckel", _bevis()), {"master": False}) is False


async def test_master_anrop_behaller_faltet_utan_bevis():
    from app.api.adminbevis import har_adminbevis

    async with app.router.lifespan_context(app):
        req = _req(MASTER)
        assert await har_adminbevis(req, {"master": True}) is True
        assert await har_adminbevis(req, {"master": False}) is False


async def test_ett_uppslag_som_faller_ar_inget_bevis(monkeypatch):
    async with app.router.lifespan_context(app):
        id_ = await _forbered(app.state.storage)

        async def faller(_):
            raise RuntimeError("databasen svarar inte")

        monkeypatch.setattr(app.state.storage, "ar_plattformsadmin", faller)
        _strippat(await _las({"X-API-Key": NYCKEL, BEVIS_RUBRIK: _bevis()}, id_))
