"""Testets vägar under /api/leads (planen P6 steg 5): starta, läsa, pausa,
återuppta och avsluta. Kör i minne."""

from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import get_settings
from app.main import app

settings = get_settings()
DEMO = {"X-API-Key": settings.snajp_demo_api_key}
MASTER = {"X-API-Key": settings.snajp_master_api_key}


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _client():
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _kund(client) -> dict:
    svar = await client.post("/api/keys", headers=MASTER, json={"tenant_name": f"Testkund {uuid.uuid4().hex[:6]}"})
    assert svar.status_code == 201, svar.text
    return {"X-API-Key": svar.json()["api_key"]}


async def _produkt(client, kund, namn="Golv") -> tuple[dict, dict, dict, dict]:
    golv = (await client.post("/api/leads/produkter", headers=kund, json={"namn": namn, "nytta": "Nya golv."})).json()
    vag = f"/api/leads/produkter/{golv['id']}/upplagg"
    eget = (await client.post(vag, headers=kund, json={"namn": "Kort"})).json()
    lista = (await client.get(vag, headers=kund)).json()["upplagg"]
    return golv, next(u for u in lista if u["bas"] == "a"), next(u for u in lista if u["bas"] == "b"), eget


@pytest.mark.anyio
async def test_starta_lasa_pausa_ateruppta_och_avsluta():
    async with app.router.lifespan_context(app):
        async with _client() as client:
            kund = await _kund(client)
            golv, a, b, eget = await _produkt(client, kund)
            vag = f"/api/leads/produkter/{golv['id']}/test"

            tomt = (await client.get(vag, headers=kund)).json()
            assert tomt["test"] is None and tomt["tidigare"] == [] and tomt["erbjudanden"] == []
            assert (tomt["min_armar"], tomt["max_armar"], tomt["min_skickade"]) == (2, 4, 30)

            startat = await client.post(vag, headers=kund, json={"armar": [
                {"upplagg_id": a["id"]}, {"upplagg_id": eget["id"], "vikt": 2},
            ]})
            assert startat.status_code == 201, startat.text
            test = startat.json()
            assert test["status"] == "aktivt" and test["ledare"] is None
            assert [(arm["nyckel"], arm["namn"], arm["vikt"], arm["skickade"], arm["lage"]) for arm in test["armar"]] == [
                ("arm1", "A, utförlig", 1, 0, "for_tidigt"), ("arm2", "Kort", 2, 0, "for_tidigt"),
            ]
            assert (await client.get(vag, headers=kund)).json()["test"]["id"] == test["id"]
            # Produktens rad i listan visar testet.
            rad = (await client.get(f"/api/leads/produkter/{golv['id']}", headers=kund)).json()
            assert rad["test"] == {"id": test["id"], "status": "aktivt", "armar": 2}

            # Ett test i taget.
            dubbel = await client.post(vag, headers=kund, json={"armar": [{"upplagg_id": a["id"]}, {"upplagg_id": b["id"]}]})
            assert dubbel.status_code == 409 and dubbel.json()["detail"]["code"] == "test_finns"

            for status in ("pausat", "aktivt", "avslutat"):
                svar = await client.put(f"/api/leads/tester/{test['id']}", headers=kund, json={"status": status})
                assert svar.status_code == 200 and svar.json()["status"] == status, svar.text
            assert svar.json()["avslutat"]
            # Ett avslutat test väcks inte.
            vackt = await client.put(f"/api/leads/tester/{test['id']}", headers=kund, json={"status": "aktivt"})
            assert vackt.status_code == 409 and vackt.json()["detail"]["code"] == "avslutat"

            efter = (await client.get(vag, headers=kund)).json()
            assert efter["test"] is None and [t["id"] for t in efter["tidigare"]] == [test["id"]]
            # Nu går ett nytt att starta.
            nytt = await client.post(vag, headers=kund, json={"armar": [{"upplagg_id": a["id"]}, {"upplagg_id": b["id"]}]})
            assert nytt.status_code == 201, nytt.text


@pytest.mark.anyio
async def test_felkoder_isolering_demonyckel_och_kundbesok():
    async with app.router.lifespan_context(app):
        async with _client() as client:
            kund, annan = await _kund(client), await _kund(client)
            golv, a, b, eget = await _produkt(client, kund)
            _, annans_a, _, _ = await _produkt(client, annan, namn="Deras")
            vag = f"/api/leads/produkter/{golv['id']}/test"
            tva = {"armar": [{"upplagg_id": a["id"]}, {"upplagg_id": b["id"]}]}

            for kropp, kod in (
                ({"armar": [{"upplagg_id": a["id"]}]}, None),
                ({"armar": [{"upplagg_id": a["id"]}] * 5}, None),
                ({"armar": [{"upplagg_id": a["id"], "vikt": 11}, {"upplagg_id": b["id"]}]}, None),
                ({"armar": [{"upplagg_id": a["id"], "nyckel": "arm9"}, {"upplagg_id": b["id"]}]}, None),
                ({"armar": [{"upplagg_id": a["id"]}, {"upplagg_id": annans_a["id"]}]}, "upplagg_saknas"),
                ({"armar": [{"upplagg_id": a["id"]}, {"upplagg_id": "inte-ett-id"}]}, "upplagg_saknas"),
                ({"armar": [{"upplagg_id": a["id"]}, {"upplagg_id": a["id"]}]}, "dubbel_arm"),
                ({"armar": [{"upplagg_id": a["id"], "erbjudande": "finns_inte"}, {"upplagg_id": b["id"]}]}, "erbjudande_saknas"),
            ):
                svar = await client.post(vag, headers=kund, json=kropp)
                assert svar.status_code == 422, (kropp, svar.text)
                if kod:
                    detalj = svar.json()["detail"]
                    assert detalj["code"] == kod and detalj["meddelande"] != detalj["message"]
            assert (await client.get(vag, headers=kund)).json()["test"] is None

            # En annan kund når varken produkten eller testet.
            assert (await client.get(vag, headers=annan)).status_code == 404
            assert (await client.post(vag, headers=annan, json=tva)).status_code == 404
            test = (await client.post(vag, headers=kund, json=tva)).json()
            kapad = await client.put(f"/api/leads/tester/{test['id']}", headers=annan, json={"status": "avslutat"})
            assert kapad.status_code == 404
            assert (await client.get(vag, headers=kund)).json()["test"]["status"] == "aktivt"
            assert (await client.put("/api/leads/tester/inte-ett-id", headers=kund, json={"status": "pausat"})).status_code == 404
            assert (await client.put(f"/api/leads/tester/{test['id']}", headers=kund, json={"status": "klart"})).status_code == 422

            for metod, v, kropp in (
                ("POST", vag, tva),
                ("PUT", f"/api/leads/tester/{test['id']}", {"status": "pausat"}),
            ):
                demo = await client.request(metod, v, headers=DEMO, json=kropp)
                assert demo.status_code == 403 and demo.json()["detail"]["code"] == "demo", (metod, v)
                besok = await client.request(metod, f"{v}?is_test=true", headers=kund, json=kropp)
                assert besok.status_code == 403 and besok.json()["detail"]["code"] == "kundbesok", (metod, v)
            assert (await client.get(vag, headers=kund)).json()["test"]["status"] == "aktivt"

            # En arkiverad produkt startar inget test.
            await client.put(f"/api/leads/tester/{test['id']}", headers=kund, json={"status": "avslutat"})
            assert (await client.delete(f"/api/leads/produkter/{golv['id']}", headers=kund)).status_code == 200
            assert (await client.post(vag, headers=kund, json=tva)).status_code == 404


@pytest.mark.anyio
async def test_utkastet_sager_om_traden_star_i_ett_test():
    """Granskningen av P6 (M2): panelen vid Skriv om säger "Tråden lämnar testet"
    före ett uttryckligt A eller B, och läser det ur `i_test` i utkastets svar."""
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        async with _client() as client:
            svar = await client.post("/api/keys", headers=MASTER, json={"tenant_name": f"Testkund {uuid.uuid4().hex[:6]}"})
            kund, tid = {"X-API-Key": svar.json()["api_key"]}, svar.json()["tenant_id"]
            golv, a, b, eget = await _produkt(client, kund)
            test = (await client.post(f"/api/leads/produkter/{golv['id']}/test", headers=kund, json={"armar": [
                {"upplagg_id": a["id"]}, {"upplagg_id": eget["id"]},
            ]})).json()
            prospekt = await storage.create_prospect(tid, company_name="Exempelbolaget AB", contact_email="kim@exempel.test")
            trad = await storage.ensure_outreach_thread(tid, prospect_id=prospekt["id"])
            await storage.satt_trad_upplagg(tid, trad["id"], upplagg_id=eget["id"], test_id=test["id"], test_arm="arm2")
            fore = (await client.get(f"/api/leads/prospects/{prospekt['id']}/utkast", headers=kund)).json()
            assert fore["i_test"] is True
            await client.put(f"/api/leads/tester/{test['id']}", headers=kund, json={"status": "avslutat"})
            efter = (await client.get(f"/api/leads/prospects/{prospekt['id']}/utkast", headers=kund)).json()
            assert efter["i_test"] is False
