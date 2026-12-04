"""Kalendern genom HTTP-lagret, mot MemoryStorage (planen 2026-12-04, del H).

Mötena, Iris uppgifter, återkomdatumen och samtalens återkomster för den med
Leads; CRM:ets uppgifter bara med tillägget. Webbplatsbedömningen följer
aldrig med, och ingenting lagras."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import DEFAULT_TENANT_ID, get_settings
from app.crm import lagring, tillgang
from app.main import app

DEMO = {"X-API-Key": get_settings().snajp_demo_api_key}
T = DEFAULT_TENANT_ID

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def _nollstallt():
    tillgang.nollstall()
    yield
    tillgang.nollstall()


def _klient() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def _intervall(idag: date) -> dict[str, str]:
    return {"fran": idag.isoformat(), "till": (idag + timedelta(days=13)).isoformat()}


async def _underlag(storage) -> dict[str, str]:
    """Ett lead med ett bekräftat möte, ett avbokat och ett utanför intervallet,
    en uppgift hos Iris, ett återkomdatum och ett samtal med Återkom."""
    nu = datetime.now(timezone.utc)
    idag = nu.date()
    lead = await storage.create_prospect(T, company_name="Kalender AB", contact_email="vd@kalender.se",
                                         contact_name="Vera Dahl")
    # Bedömningen ligger på prospektet, som i Postgres (minnet har ingen skrivväg för den här).
    next(p for p in storage.prospects[T] if p["id"] == lead["id"]).update(
        webbrevision={"betyg": 3, "brister": ["hemlig"]}, webbniva="dalig")
    trad = await storage.ensure_outreach_thread(T, prospect_id=lead["id"])
    start = datetime.combine(idag + timedelta(days=2), datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=9)
    mote = await storage.skapa_mote(T, prospect_id=lead["id"], thread_id=trad["id"], falt={"deltagare_namn": "Vera Dahl"})
    await storage.uppdatera_mote(T, mote["id"], falt={
        "lage": "bekraftad", "start_at": start, "slut_at": start + timedelta(minutes=30),
        "bekraftat_genom": "manuell", "form": "teams"})

    annan = await storage.create_prospect(T, company_name="Avbokat AB", contact_email="a@avbokat.se")
    avbokat = await storage.skapa_mote(T, prospect_id=annan["id"], thread_id=None)
    await storage.uppdatera_mote(T, avbokat["id"], falt={"lage": "avbokad", "start_at": start, "slut_at": start + timedelta(hours=1)})
    sent = await storage.create_prospect(T, company_name="Långt Bort AB", contact_email="b@bort.se")
    langt = await storage.skapa_mote(T, prospect_id=sent["id"], thread_id=None)
    await storage.uppdatera_mote(T, langt["id"], falt={
        "lage": "bekraftad", "start_at": start + timedelta(days=40), "slut_at": start + timedelta(days=40, hours=1),
        "bekraftat_genom": "manuell"})

    uppgift = await storage.add_lead_task(T, prospect_id=lead["id"], titel="Skicka offert",
                                          forfaller=(idag + timedelta(days=3)).isoformat())
    await storage.satt_trad_steg(T, trad["id"], steg="aterkom", aterkom_datum=idag + timedelta(days=5))
    await storage.logga_handelse(T, prospect_id=lead["id"], thread_id=trad["id"], typ="steg")

    ringd = await storage.create_prospect(T, company_name="Ring AB", contact_email="c@ring.se", contact_name="Rut")
    await storage.update_prospect(T, ringd["id"], status="contacted")
    next(p for p in storage.prospects[T] if p["id"] == ringd["id"])["contact_phone"] = "+46701234567"
    await storage.add_lead_samtal(T, prospect_id=ringd["id"], utfall="aterkom",
                                  aterkom_datum=(idag + timedelta(days=6)).isoformat(), anteckning="Ring efter lunch")
    return {"lead": lead["id"], "trad": trad["id"], "mote": mote["id"], "uppgift": uppgift["id"],
            "ringd": ringd["id"], "idag": idag.isoformat()}


async def test_leads_far_moten_uppgifter_och_aterkomster_men_aldrig_bedomningen():
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        u = await _underlag(storage)
        async with _klient() as klient:
            svar = await klient.get("/api/kalender", params=_intervall(date.fromisoformat(u["idag"])), headers=DEMO)
        assert svar.status_code == 200, svar.text
        kropp = svar.json()
        assert kropp["kallor"] == {"leads": True, "crm": False}
        typer = {p["id"]: p for p in kropp["poster"]}

        mote = typer[f"mote:{u['mote']}"]
        assert mote["rubrik"] == "Kalender AB" and mote["under"] == "Vera Dahl" and not mote["heldag"]
        assert mote["lank"] == {"slag": "konversation", "id": u["trad"]}
        assert mote["detalj"]["form"] == "teams" and mote["detalj"]["lage"] == "bekraftad"
        assert typer[f"irisuppgift:{u['uppgift']}"]["lank"] == {"slag": "lead", "id": u["lead"]}
        assert typer[f"aterkom:{u['trad']}"]["heldag"] is True
        samtal = [p for p in kropp["poster"] if p["typ"] == "samtal"]
        assert [p["lank"] for p in samtal] == [{"slag": "samtal", "id": u["ringd"]}]
        # Det avbokade och det som ligger utanför intervallet står inte.
        rubriker = {p["rubrik"] for p in kropp["poster"]}
        assert "Avbokat AB" not in rubriker and "Långt Bort AB" not in rubriker
        # Webbplatsbedömningen följer aldrig med, under något namn.
        assert "webbrevision" not in svar.text and "hemlig" not in svar.text
        # Tidsordning: dagarna stiger.
        dagar = [p["start"][:10] for p in kropp["poster"]]
        assert dagar == sorted(dagar)


async def test_crm_uppgifter_bara_med_tillagget():
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        idag = datetime.now(timezone.utc).date()
        forfaller = datetime.combine(idag + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=12)
        uppgift = await lagring.skapa_post(storage, T, "uppgift", {"titel": "Ring revisorn", "forfaller_at": forfaller.isoformat()})
        await lagring.skapa_post(storage, T, "uppgift", {"titel": "Redan klar", "status": "klar", "forfaller_at": forfaller.isoformat()})
        async with _klient() as klient:
            utan = (await klient.get("/api/kalender", params=_intervall(idag), headers=DEMO)).json()
            assert not [p for p in utan["poster"] if p["typ"] == "uppgift"]

            storage.__dict__.setdefault("_crm_tillgang", {})[T] = {"addons": ["crm"], "trial_slut": None}
            tillgang.nollstall()
            med = (await klient.get("/api/kalender", params=_intervall(idag), headers=DEMO)).json()
        assert med["kallor"]["crm"] is True
        crm = [p for p in med["poster"] if p["typ"] == "uppgift"]
        assert [p["lank"] for p in crm] == [{"slag": "uppgift", "id": uppgift["id"]}]


async def test_utan_leads_och_utan_tillagget_finns_ingen_kalender():
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        fore = storage.tenants[T].get("products")
        storage.tenants[T]["products"] = ["support"]
        try:
            async with _klient() as klient:
                svar = await klient.get("/api/kalender", params=_intervall(date.today()), headers=DEMO)
            assert svar.status_code == 404
        finally:
            storage.tenants[T]["products"] = fore


async def test_intervallet_provas():
    async with app.router.lifespan_context(app):
        async with _klient() as klient:
            bakvant = await klient.get("/api/kalender", params={"fran": "2026-12-10", "till": "2026-12-01"}, headers=DEMO)
            for_langt = await klient.get("/api/kalender", params={"fran": "2026-01-01", "till": "2026-06-01"}, headers=DEMO)
        assert bakvant.status_code == 422 and for_langt.status_code == 422
