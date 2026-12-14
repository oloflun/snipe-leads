"""Granskarsessionen läser och ändrar ingenting (uppgift 2.1).

Grinden i `deps.require_api_key` nekar varje metod utom GET, HEAD och OPTIONS. Några
läsningar skriver ändå i lagret när kunden själv läser: de rättar, städar eller sparar
något som räknats fram. Med granskarens session ska ingen läsning ändra lagret.

Provet går igenom varje läsande väg i den riktiga appen som prövar nyckeln, med en giltig
session, och lyssnar på lagrets skrivande metoder under tiden. En ny väg i morgon prövas
av sig själv. Vägarna med data som gör att skrivningen annars sker prövas också för sig.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import get_settings
from app.granskare import session as gs
from app.main import app

MASTER = {"X-API-Key": get_settings().snajp_master_api_key}
ARBETSYTA = "00000000-0000-4000-8000-0000000000aa"
ETT_ID = "00000000-0000-4000-8000-000000000001"

#: Lagrets metoder som skriver, efter namnet.
SKRIVANDE_METOD = re.compile(
    r"^(set_|update_|create_|insert|upsert|delete_|remove_|add_|save_|mark_|skapa|spara|satt_|uppdatera|"
    r"markera|ta_bort|radera|lagg_|flytta|registrera|record_|increment|bump|touch|claim|link_|unlink_|"
    r"revoke|rotate|losa_in|enqueue|koa_|append_|stada)"
)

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


def _avlyssna(storage, monkeypatch) -> list[str]:
    """Varje anrop till en skrivande metod, och till en läsning som ombeds skapa eller
    flytta något, hamnar i listan. Anropet går vidare som vanligt.

    Bara anrop under granskarens session räknas (`endast_lasning`): appens egna
    bakgrundsjobb, som städaren, skriver under tiden och hör inte till begäran. En uppgift
    som begäran själv startar ärver märket och räknas."""
    skrivet: list[str] = []
    for namn in dir(storage):
        if namn.startswith("_"):
            continue
        metod = getattr(storage, namn)
        if not callable(metod):
            continue

        def _lyssnare(*args, __namn=namn, __metod=metod, **kwargs):
            if not gs.endast_lasning():
                return __metod(*args, **kwargs)
            if SKRIVANDE_METOD.match(__namn) and not (__namn == "update_lead_task" and "klar" not in kwargs):
                skrivet.append(__namn)
            elif kwargs.get("skapa") is True or kwargs.get("flytta") is True:
                skrivet.append(f"{__namn}({', '.join(k for k in ('skapa', 'flytta') if kwargs.get(k))})")
            return __metod(*args, **kwargs)

        monkeypatch.setattr(storage, namn, _lyssnare)
    return skrivet


async def _session(c: AsyncClient, slug: str) -> tuple[dict, str, dict]:
    svar = await c.post("/api/keys", headers=MASTER, json={"tenant_name": slug, "slug": slug, "kraver_avtal": False})
    assert svar.status_code in (200, 201), svar.text
    nyckel = {"X-API-Key": svar.json()["api_key"]}
    arende = await app.state.storage.skapa_plattformsarende({
        "rapportor_user_id": ETT_ID, "rapportor_namn": "Prov", "kund_workspace_id": ARBETSYTA,
        "kund_tenant_slug": slug, "vy": "egen", "roll": "owner", "sida": "/dashboard",
        "gjorde": "Prov.", "hande": "Prov.", "vantade": "",
    })
    biljett = await gs.utfarda_biljett(app.state.storage, arende_id=arende["id"], arbetsyta=ARBETSYTA)
    session = (await gs.losa_in(app.state.storage, biljett))["session"]
    return nyckel, session, arende


def _lasande_vagar() -> list[str]:
    """Varje GET i appen som har nyckelprövningen i sitt beroendeträd, med id:n ifyllda."""
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tests" / "invariants"))
    import test_inv_gransk_001 as inv  # noqa: PLC0415

    grindar = inv._nyckelgrindar()
    ut = []
    for route in inv._alla_routes():
        if "GET" not in route.methods or not grindar & set(inv._beroenden(route.dependant)):
            continue
        if route.path.startswith("/api/admin") or route.path.startswith("/api/granskare"):
            continue
        ut.append(re.sub(r"\{[^}/]+(:[^}]+)?\}", ETT_ID, route.path))
    return sorted(set(ut))


def test_det_finns_lasande_vagar_att_prova():
    assert len(_lasande_vagar()) >= 100


async def test_ingen_lasande_vag_skriver_med_granskarsessionen(pa, monkeypatch):
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False),
                               base_url="http://test") as c:
            _, session, _ = await _session(c, "granskles")
            skrivet = _avlyssna(app.state.storage, monkeypatch)
            fel = []
            for vag in _lasande_vagar():
                skrivet.clear()
                await c.get(vag, headers={"X-API-Key": session})
                if skrivet:
                    fel.append(f"GET {vag}: {sorted(set(skrivet))}")
    assert not fel, "Läsningar som skrev med granskarens session: " + "; ".join(fel)


async def test_listans_forlopp_och_stadningen_skriver_inte_med_granskarsessionen(pa, monkeypatch):
    """Listvyn städar hängande jobb och skriver tillbaka utkastförloppet när kunden läser."""
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False),
                               base_url="http://test") as c:
            _, session, _ = await _session(c, "grankslista")
            storage = app.state.storage
            tenant_id = next(t["id"] for t in await storage.list_tenants() if t.get("slug") == "grankslista")
            lista = await storage.create_lead_list(tenant_id, titel="Provlista", icp={}, antal=10)
            await storage.satt_listprocessering(
                tenant_id, lista["id"], {"typ": "utkast", "status": "pagar", "job_id": ETT_ID}
            )
            app.state.senast_stadad_lat = {}
            skrivet = _avlyssna(storage, monkeypatch)
            svar = await c.get(f"/api/leads/listor/{lista['id']}", headers={"X-API-Key": session})
            assert svar.status_code == 200, svar.text
            svar = await c.get("/api/leads/listor", headers={"X-API-Key": session})
            assert svar.status_code == 200, svar.text
    assert not skrivet, sorted(set(skrivet))


async def test_market_foljer_inte_med_till_kundens_egen_lasning(pa):
    """Kundens egen läsning efter granskarens skriver som förut, i samma uppgift."""
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            kund, session, _ = await _session(c, "granskmarke")
            svar = await c.get("/api/leads/uteslutning", headers={"X-API-Key": session})
            assert svar.status_code == 200, svar.text
            assert svar.json() == {"salt": None, "listor": []}
            assert gs.endast_lasning() is False
            svar = await c.get("/api/leads/uteslutning", headers=kund)
            assert svar.status_code == 200, svar.text
            assert svar.json()["salt"]
