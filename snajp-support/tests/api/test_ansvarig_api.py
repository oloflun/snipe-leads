"""Leadets ansvariga (planen P11 steg 5, migration 196): vem som sätter den,
vem som får byta den och att en säljare med bara tilldelade ser just sina."""

from __future__ import annotations

import json
import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app import omfang
from app.api import leads as leads_api
from app.config import get_settings
from app.main import app

settings = get_settings()
MASTER = {"X-API-Key": settings.snajp_master_api_key}
KIM = str(uuid.uuid4())
ADMIN = str(uuid.uuid4())


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _som(roll: str, anvandare: str, insyn: dict | None = None) -> dict:
    h = {"X-Snajp-User": anvandare, "X-Snajp-Roll": roll}
    if insyn is not None:
        h["X-Snajp-Insyn"] = json.dumps(insyn)
    return h


async def _kund(client) -> dict:
    svar = await client.post("/api/keys", headers=MASTER, json={"tenant_name": f"Ansvarig {uuid.uuid4().hex[:6]}"})
    assert svar.status_code == 201, svar.text
    # Kim och admin är medlemmar i kundens arbetsyta (profiles i Postgres).
    app.state.storage.medlemmar[svar.json()["tenant_id"]] = {KIM, ADMIN}
    return {"X-API-Key": svar.json()["api_key"]}


@pytest.mark.anyio
async def test_den_som_lagger_till_ett_lead_blir_ansvarig_och_admin_kan_byta():
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            kund = await _kund(client)
            saljare = {**kund, **_som("saljare", KIM, {"produkter": None})}
            skapat = await client.post("/api/leads/prospects", headers=saljare, json={"company_name": "Exempelbolaget AB"})
            assert skapat.status_code == 201, skapat.text
            pid = skapat.json()["prospect"]["id"] if "prospect" in skapat.json() else skapat.json()["id"]
            admin = {**kund, **_som("admin", ADMIN)}
            las = await client.get(f"/api/leads/prospects/{pid}", headers=admin)
            assert las.status_code == 200, las.text
            assert KIM in las.text

            vag = f"/api/leads/prospects/{pid}/ansvarig"
            # Säljaren byter inte ansvarig, läsaren skriver aldrig.
            nekad = await client.put(vag, headers=saljare, json={"ansvarig_anvandare": ADMIN})
            assert nekad.status_code == 403 and nekad.json()["detail"]["code"] == "roll_saknar_ratt"
            lasare = await client.put(vag, headers={**kund, **_som("lasare", KIM)}, json={"ansvarig_anvandare": KIM})
            assert lasare.status_code == 403 and lasare.json()["detail"]["code"] == "lasroll"
            # Kundbesöket och demonyckeln ändrar inget.
            besok = await client.put(vag + "?is_test=true", headers=admin, json={"ansvarig_anvandare": ADMIN})
            assert besok.status_code == 403 and besok.json()["detail"]["code"] == "kundbesok"
            demo = await client.put(vag, headers={"X-API-Key": settings.snajp_demo_api_key}, json={"ansvarig_anvandare": ADMIN})
            assert demo.status_code == 403 and demo.json()["detail"]["code"] == "demo"
            # Ett id som inte är ett id.
            fel = await client.put(vag, headers=admin, json={"ansvarig_anvandare": "kim"})
            assert fel.status_code == 422 and fel.json()["detail"]["code"] == "ogiltig_anvandare"
            assert fel.json()["detail"]["message"] and fel.json()["detail"]["meddelande"]

            bytt = await client.put(vag, headers=admin, json={"ansvarig_anvandare": ADMIN})
            assert bytt.status_code == 200, bytt.text
            assert bytt.json()["prospect"]["ansvarig_anvandare"] == ADMIN

            # Kim med bara tilldelade ser inte längre leadet: samma svar som för ett id som inte finns.
            tilldelade = {**kund, **_som("saljare", KIM, {"produkter": None, "tilldelade": True})}
            borta = await client.get(f"/api/leads/prospects/{pid}", headers=tilldelade)
            assert borta.status_code == 404 and borta.json()["detail"]["code"] == "finns_inte"
            tillbaka = await client.put(vag, headers=admin, json={"ansvarig_anvandare": KIM})
            assert tillbaka.status_code == 200
            assert (await client.get(f"/api/leads/prospects/{pid}", headers=tilldelade)).status_code == 200

            # Null tar bort den ansvariga.
            ingen = await client.put(vag, headers=admin, json={"ansvarig_anvandare": None})
            assert ingen.status_code == 200 and ingen.json()["prospect"]["ansvarig_anvandare"] is None
            # Ett lead som inte finns hos kunden.
            saknas = await client.put(f"/api/leads/prospects/{uuid.uuid4()}/ansvarig", headers=admin, json={})
            assert saknas.status_code == 404 and saknas.json()["detail"]["code"] == "finns_inte"


@pytest.mark.anyio
async def test_korningen_bar_den_som_startade_den_genom_kon(monkeypatch):
    """Posten till kön bär `startad_av`, och jobbet skapar prospekt med den som skapare."""
    sett = {}

    async def inre(app_state, payload):
        sett["skapare"] = omfang.skapare()
        sett["filter"] = omfang.aktivt()

    monkeypatch.setattr(leads_api, "_run_batch_inre", inre)
    await leads_api._run_batch(None, {"startad_av": KIM})
    assert sett == {"skapare": KIM, "filter": None}
    # Utanför jobbet är skaparen orörd.
    assert omfang.skapare() is None
    await leads_api._run_batch(None, {"startad_av": "inte-ett-id"})
    assert sett["skapare"] is None


@pytest.mark.anyio
async def test_ansvarig_maste_vara_medlem_i_kundens_arbetsyta():
    """Granskningen S11: ett id som inte är en medlem ger 422 `inte_medlem`,
    och leadet står orört. Förut gav det ett lead som ingen säljare ser."""
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            kund = await _kund(client)
            admin = {**kund, **_som("admin", ADMIN)}
            skapat = await client.post("/api/leads/prospects", headers=admin, json={"company_name": "Exempelbolaget AB"})
            assert skapat.status_code == 201, skapat.text
            pid = skapat.json()["prospect"]["id"] if "prospect" in skapat.json() else skapat.json()["id"]
            vag = f"/api/leads/prospects/{pid}/ansvarig"
            framling = str(uuid.uuid4())
            nekad = await client.put(vag, headers=admin, json={"ansvarig_anvandare": framling})
            assert nekad.status_code == 422 and nekad.json()["detail"]["code"] == "inte_medlem", nekad.text
            assert nekad.json()["detail"]["message"] and nekad.json()["detail"]["meddelande"]
            las = await client.get(f"/api/leads/prospects/{pid}", headers=admin)
            assert framling not in las.text
            assert (await client.put(vag, headers=admin, json={"ansvarig_anvandare": KIM})).status_code == 200
