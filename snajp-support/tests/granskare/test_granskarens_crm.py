"""Granskarens session i CRM-API:t (dirigentens beslut efter varv 3c).

1. Granskarens session får aldrig CRM-API:ts adminomfång (`crm:admin`: webhooks och deras
   hemliga adresser, anslutningarna), vilken roll rapportören än har. Det nekas med en egen
   kod som rapporten inte räknar som kundens fel, precis som skrivskyddet.
2. Granskarens läsningar räknas inte mot kundens gräns för CRM-anrop. Sessionen har ett
   eget tak, så att den inte heller kan anropa obegränsat.

Genom den riktiga appen med MemoryStorage.
"""

from __future__ import annotations

import json

import pytest
from httpx import ASGITransport, AsyncClient

from app.api import crm_v1
from app.api.rate_limit import RateLimitRule
from app.config import get_settings
from app.crm import tillgang
from app.granskare import rapport as r
from app.granskare import session as gs
from app.main import app

MASTER = {"X-API-Key": get_settings().snajp_master_api_key}
ARBETSYTA = "00000000-0000-4000-8000-0000000000ad"
RAPPORTOR = "00000000-0000-4000-8000-0000000000e1"

FALT = {
    "rapportor_user_id": RAPPORTOR, "rapportor_namn": "Rapportör Prov",
    "vy": "egen", "roll": "agare", "sida": "/dashboard/crm/utvecklare",
    "gjorde": "Öppnade sidan.", "hande": "Inget hände.", "vantade": "Mina webhooks.",
}

#: Adminomfångets läsningar. Varje väg kräver `crm:admin`.
ADMINVAGAR = (
    "/api/crm/v1/webhooks",
    "/api/crm/v1/webhooks/00000000-0000-4000-8000-000000000001",
    "/api/crm/v1/webhooks/00000000-0000-4000-8000-000000000001/deliveries",
)

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def pa(monkeypatch):
    monkeypatch.setenv("GRANSKARE_PA", "1")
    get_settings.cache_clear()

    async def alltid(_lager, _kund):
        return True

    # Tillägget är påslaget för provets kund; tillgången prövas för sig i tests/crm.
    monkeypatch.setattr(tillgang, "har_tillgang", alltid)
    crm_v1.nollstall_tak()
    yield
    crm_v1.nollstall_tak()
    monkeypatch.delenv("GRANSKARE_PA")
    get_settings.cache_clear()


def _klient() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def _registrera(kund: str, *, roll: str) -> None:
    lager = app.state.storage
    lager._arbetsytor()[ARBETSYTA] = {
        "id": ARBETSYTA, "ss_tenant_id": kund, "name": "Rapportörens yta", "products": ["leads"], "addons": ["crm"],
    }
    lager._profiler()[RAPPORTOR] = {"workspace_id": ARBETSYTA, "role": roll}
    lager._medlemsinsyn().pop((ARBETSYTA, RAPPORTOR), None)


async def _session(c: AsyncClient, slug: str) -> tuple[str, str, str]:
    """Kunden, kundens fulla nyckel och en inlöst granskarsession."""
    svar = await c.post("/api/keys", headers=MASTER, json={"tenant_name": slug, "slug": slug, "kraver_avtal": False})
    assert svar.status_code in (200, 201), svar.text
    kundnyckel = svar.json()["api_key"]
    kund = str(next(t for t in await app.state.storage.list_tenants() if t.get("slug") == slug)["id"])
    arende = await app.state.storage.skapa_plattformsarende(
        {**FALT, "kund_tenant_slug": slug, "kund_workspace_id": ARBETSYTA}
    )
    biljett = await gs.utfarda_biljett(app.state.storage, arende_id=arende["id"], arbetsyta=ARBETSYTA)
    inlost = await c.post("/api/granskare/inlos", headers={**MASTER, "X-Snajp-Biljett": biljett})
    assert inlost.status_code == 200, inlost.text
    return kund, kundnyckel, inlost.json()["session"]


# -- 1. Inget adminomfång ------------------------------------------------------------------


@pytest.mark.parametrize("lagrad_roll", ["owner", "admin", "member", "saljare", "viewer"])
async def test_granskaren_far_aldrig_crm_admin_vilken_roll_rapportoren_an_har(pa, lagrad_roll):
    async with app.router.lifespan_context(app), _klient() as c:
        kund, kundnyckel, session = await _session(c, f"crmadmin-{lagrad_roll}")
        _registrera(kund, roll=lagrad_roll)
        # Webben (eller vem som helst med sessionen) skickar ägarens rubriker: de läses inte.
        nyckel = {"X-API-Key": session, "X-Snajp-User": RAPPORTOR, "X-Snajp-Roll": "agare"}
        for vag in ADMINVAGAR:
            svar = await c.get(vag, headers=nyckel)
            assert svar.status_code == 403, f"{vag}: {svar.status_code} {svar.text}"
            assert svar.json()["detail"]["code"] == gs.NEKAD_ADMIN["code"], vag

        # Kontrollen: kundens egen nyckel med ägarens rubriker når samma väg.
        if lagrad_roll == "owner":
            agare = {"X-API-Key": kundnyckel, "X-Snajp-User": RAPPORTOR, "X-Snajp-Roll": "agare"}
            assert (await c.get(ADMINVAGAR[0], headers=agare)).status_code == 200


async def test_granskaren_laser_fortfarande_crm_las_med_rapportorens_roll(pa):
    async with app.router.lifespan_context(app), _klient() as c:
        kund, _, session = await _session(c, "crmadmin-las")
        _registrera(kund, roll="owner")
        svar = await c.get("/api/crm/v1/companies", headers={"X-API-Key": session})
        assert svar.status_code == 200, svar.text


def test_rapporten_raknar_inte_adminspärren_som_kundens_fel():
    svar = {"metod": "GET", "url": "https://x.test/api/crm/v1/webhooks", "status": 403,
            "kropp": json.dumps({"detail": dict(gs.NEKAD_ADMIN)})}
    assert r._granskarens_skrivskydd(svar)
    annat = {**svar, "kropp": json.dumps({"detail": {"code": "roll_saknar_ratt"}})}
    assert not r._granskarens_skrivskydd(annat)


# -- 2. Inte kundens gräns ------------------------------------------------------------------


async def test_granskarens_lasningar_raknas_inte_mot_kundens_crm_grans(pa, monkeypatch):
    monkeypatch.setattr(crm_v1, "_TAK", RateLimitRule(max_requests=3, window_seconds=60))
    async with app.router.lifespan_context(app), _klient() as c:
        kund, kundnyckel, session = await _session(c, "crmtak")
        _registrera(kund, roll="owner")
        for _ in range(3):
            svar = await c.get("/api/crm/v1/companies", headers={"X-API-Key": session})
            assert svar.status_code == 200, svar.text

        # Kundens hela gräns finns kvar efter granskarens tre läsningar.
        for _ in range(3):
            svar = await c.get("/api/crm/v1/companies", headers={"X-API-Key": kundnyckel})
            assert svar.status_code == 200, svar.text
        assert (await c.get("/api/crm/v1/companies", headers={"X-API-Key": kundnyckel})).status_code == 429

        # Granskaren har ett eget tak: den fjärde läsningen nekas, kundens påverkas inte.
        assert (await c.get("/api/crm/v1/companies", headers={"X-API-Key": session})).status_code == 429


async def test_en_granskares_tak_tar_inte_kundens_nar_kunden_redan_ar_slut(pa, monkeypatch):
    monkeypatch.setattr(crm_v1, "_TAK", RateLimitRule(max_requests=2, window_seconds=60))
    async with app.router.lifespan_context(app), _klient() as c:
        kund, kundnyckel, session = await _session(c, "crmtak-b")
        _registrera(kund, roll="owner")
        for _ in range(2):
            assert (await c.get("/api/crm/v1/companies", headers={"X-API-Key": kundnyckel})).status_code == 200
        assert (await c.get("/api/crm/v1/companies", headers={"X-API-Key": kundnyckel})).status_code == 429
        # Kunden är slut, granskaren läser ändå.
        assert (await c.get("/api/crm/v1/companies", headers={"X-API-Key": session})).status_code == 200
