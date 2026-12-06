"""CRM-API:t bär samma roller och insyn som kundvägarna (granskningen M1).

Webbens proxy når /api/crm/v1 med kundens nyckel med fullt omfång och den
inloggades rubriker. `require_crm_nyckel` läser dem då, som `require_tenant`:
läsningarna filtreras på insynen (också tidslinjens och kundlistans egna
SQL-frågor), en läsare skriver aldrig, och att häva en spärr, webhooks,
anslutningar, synk och affärsstegen är företagets (ägare och admin). En nyckel
med begränsat omfång (en integration) bär inga rubriker och påverkas inte.

Kunddata ur tests/leads/test_omfang_lagring.py:_bygg, i minne.
"""

from __future__ import annotations

import json
import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import get_settings
from app.main import app
from tests.leads.test_omfang_lagring import KIM, _bygg

MASTER = {"X-API-Key": get_settings().snajp_master_api_key}
V1 = "/api/crm/v1"
ORGNR_A = "556036-0793"
ORGNR_B = "556016-0680"


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _rubriker(roll: str, insyn: dict | None) -> dict:
    h = {"X-Snajp-User": KIM, "X-Snajp-Roll": roll}
    if insyn is not None:
        h["X-Snajp-Insyn"] = json.dumps(insyn)
    return h


async def _crm_kund(client) -> tuple[dict, str, dict, dict]:
    from app import avtalsgrind
    from app.crm import tillgang

    tillgang.nollstall()
    svar = await client.post("/api/keys", headers=MASTER, json={"tenant_name": f"CRM-omfång {uuid.uuid4().hex[:6]}"})
    assert svar.status_code == 201, svar.text
    kund, tid = {"X-API-Key": svar.json()["api_key"]}, svar.json()["tenant_id"]
    app.state.storage.__dict__.setdefault("_crm_tillgang", {})[tid] = {"addons": ["crm"], "trial_slut": None}
    await app.state.storage.set_tenant_kraver_avtal(tid, kraver_avtal=False)
    avtalsgrind.nollstall_cache()
    ids = await _bygg(app.state.storage, tid)
    bolag = {}
    for n, orgnr, namn in (("a_kim", ORGNR_A, "Alfa CRM AB"), ("b", ORGNR_B, "Beta CRM AB")):
        await app.state.storage.update_prospect(tid, ids[n]["prospekt"], orgnr=orgnr, status="won")
        # Ägaren (nyckeln utan rubriker, som en integration) lägger bolaget i CRM:et.
        rad = await client.post(f"{V1}/companies", headers=kund, json={"name": namn, "org_number": orgnr})
        assert rad.status_code in (200, 201), rad.text
        bolag[n] = rad.json()["id"]
    return kund, tid, ids, bolag


@pytest.mark.anyio
async def test_saljaren_i_a_ser_inga_b_leads_genom_crm():
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", timeout=30) as client:
            kund, tid, ids, bolag = await _crm_kund(client)
            saljare = {**kund, **_rubriker("saljare", {"produkter": [ids["produkt_a"]]})}
            spar = ("Bolaget Beta AB", str(ids["b"]["prospekt"]), "info@b.test", str(ids["b"]["trad"]))
            lackor = []
            for del_ in ("iris", "threads", "timeline", "meetings"):
                svar = await client.get(f"{V1}/companies/{bolag['b']}/{del_}", headers=saljare)
                funna = [s for s in spar if s in svar.text]
                if funna:
                    lackor.append((del_, svar.status_code, funna))
            kunder = await client.get(f"{V1}/customers", headers=saljare)
            assert kunder.status_code == 200, kunder.text
            lackor += [("customers", 200, [s]) for s in spar if s in kunder.text]
            assert not lackor, f"CRM-vägarna lämnar ut B till säljaren i A: {lackor}"
            # A:s lead syns som förut.
            egen = await client.get(f"{V1}/companies/{bolag['a_kim']}/iris", headers=saljare)
            assert str(ids["a_kim"]["prospekt"]) in egen.text
            # Ägaren med nyckeln utan rubriker ser B.
            agare = await client.get(f"{V1}/companies/{bolag['b']}/iris", headers=kund)
            assert str(ids["b"]["prospekt"]) in agare.text


@pytest.mark.anyio
async def test_saljaren_skriver_inte_utanfor_roll_och_insyn():
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", timeout=30) as client:
            kund, tid, ids, bolag = await _crm_kund(client)
            sparr = await client.post(f"{V1}/suppressions", headers=kund, json={
                "channel": "email", "kind": "email", "value": "nej@b.test", "reason": "objection"})
            assert sparr.status_code == 201, sparr.text
            saljare = {**kund, **_rubriker("saljare", {"produkter": [ids["produkt_a"]]})}
            hav = await client.delete(f"{V1}/suppressions/{sparr.json()['id']}", headers=saljare)
            assert hav.status_code == 403 and hav.json()["detail"]["code"] == "roll_saknar_ratt", hav.text
            krok = await client.post(f"{V1}/webhooks", headers=saljare,
                                     json={"url": "https://exempel.example.com/krok", "events": ["*"]})
            assert krok.status_code == 403, krok.text
            # Utfall på ett bolag vars lead ligger utanför insynen nekas, och leadet står orört.
            utfall = await client.post(f"{V1}/companies/{bolag['b']}/outcome", headers=saljare, json={"outcome": "not_interested"})
            assert utfall.status_code == 403 and utfall.json()["detail"]["code"] == "utanfor_insyn", utfall.text
            assert (await app.state.storage.get_prospect(tid, ids["b"]["prospekt"]))["status"] == "won"
            # Inom insynen är utfallet säljarens arbete.
            eget = await client.post(f"{V1}/companies/{bolag['a_kim']}/outcome", headers=saljare,
                                     json={"outcome": "meeting_booked"})
            assert eget.status_code == 200, eget.text
            # En spärr läggs av säljaren (det stänger åt rätt håll); att häva den är företagets.
            ny = await client.post(f"{V1}/suppressions", headers=saljare, json={
                "channel": "email", "kind": "email", "value": "sluta@a.test", "reason": "objection"})
            assert ny.status_code == 201, ny.text
            admin = {**kund, **_rubriker("admin", None)}
            assert (await client.delete(f"{V1}/suppressions/{ny.json()['id']}", headers=admin)).status_code == 204


@pytest.mark.anyio
async def test_lasaren_skriver_aldrig_i_crm():
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", timeout=30) as client:
            kund, tid, ids, bolag = await _crm_kund(client)
            lasare = {**kund, **_rubriker("lasare", None)}
            for metod, vag, kropp in (
                ("POST", f"{V1}/companies", {"name": "Exempelbolaget AB"}),
                ("PATCH", f"{V1}/companies/{bolag['a_kim']}", {"name": "Nytt namn"}),
                ("POST", f"{V1}/notes", {"company_id": bolag["a_kim"], "body": "Hej"}),
            ):
                svar = await client.request(metod, vag, headers=lasare, json=kropp)
                assert svar.status_code == 403 and svar.json()["detail"]["code"] == "lasroll", (vag, svar.text)
            assert (await client.get(f"{V1}/companies", headers=lasare)).status_code == 200
