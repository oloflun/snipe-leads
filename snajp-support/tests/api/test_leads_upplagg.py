"""Uppläggens vägar under /api/leads (planen P6 steg 3): lista, skapa, ändra,
arkivera och välja standard. A och B är låsta. Kör i minne."""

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
    svar = await client.post("/api/keys", headers=MASTER, json={"tenant_name": f"Uppläggskund {uuid.uuid4().hex[:6]}"})
    assert svar.status_code == 201, svar.text
    return {"X-API-Key": svar.json()["api_key"]}


async def _produkt(client, kund, namn="Golv") -> dict:
    svar = await client.post("/api/leads/produkter", headers=kund, json={"namn": namn, "nytta": "Nya golv."})
    assert svar.status_code == 201, svar.text
    return svar.json()


@pytest.mark.anyio
async def test_lista_skapa_andra_valja_standard_och_arkivera():
    async with app.router.lifespan_context(app):
        async with _client() as client:
            kund = await _kund(client)
            golv = await _produkt(client, kund)
            vag = f"/api/leads/produkter/{golv['id']}/upplagg"

            start = (await client.get(vag, headers=kund)).json()
            assert [(u["bas"], u["last"], u["standard"], u["falt"]) for u in start["upplagg"]] == [
                ("a", True, True, None), ("b", True, False, None),
            ]
            assert start["max_egna"] == 8
            # Valen som finns, så att gränssnittet inte har en egen kopia.
            assert start["val"]["langd"] == [
                {"varde": "kort", "ordtak": 90}, {"varde": "mellan", "ordtak": 130}, {"varde": "utforlig", "ordtak": 180},
            ]
            assert start["val"]["delar"] == ["ingang", "vad_vi_gor", "bevis", "erbjudande", "avslut"]

            ny = await client.post(vag, headers=kund, json={"namn": " Kort med fråga ", "falt": {"langd": "kort", "avslut": "fraga"}})
            assert ny.status_code == 201, ny.text
            eget = ny.json()
            assert eget["namn"] == "Kort med fråga" and eget["bas"] == "eget" and eget["last"] is False
            assert eget["ordtak"] == 90 and eget["falt"]["avslut"] == "fraga" and eget["exempel"] is None
            assert [d["del"] for d in eget["falt"]["delar"]] == start["val"]["delar"]

            # Utan fält: standardupplägget.
            tomt = (await client.post(vag, headers=kund, json={"namn": "Standard"})).json()
            assert tomt["falt"]["langd"] == "mellan"

            andrat = await client.put(
                f"/api/leads/upplagg/{eget['id']}", headers=kund,
                json={"namn": "Kort", "falt": {**eget["falt"], "langd": "utforlig", "instruktion": "Nämn garantin."}},
            )
            assert andrat.status_code == 200, andrat.text
            assert andrat.json()["ordtak"] == 180 and andrat.json()["falt"]["instruktion"] == "Nämn garantin."
            en = (await client.get(f"/api/leads/upplagg/{eget['id']}", headers=kund)).json()
            assert en["namn"] == "Kort" and en["produkt_id"] == golv["id"]

            standard = await client.put(f"/api/leads/upplagg/{eget['id']}/standard", headers=kund)
            assert standard.status_code == 200, standard.text
            lista = (await client.get(vag, headers=kund)).json()["upplagg"]
            assert [u["namn"] for u in lista if u["standard"]] == ["Kort"]
            # Produktens lista visar samma sak.
            produkt = (await client.get(f"/api/leads/produkter/{golv['id']}", headers=kund)).json()
            assert [u["namn"] for u in produkt["upplagg"] if u["standard"]] == ["Kort"]

            # Standardupplägget går inte att arkivera: välj ett annat först.
            nekad = await client.delete(f"/api/leads/upplagg/{eget['id']}", headers=kund)
            assert nekad.status_code == 409 and nekad.json()["detail"]["code"] == "standard"
            a = next(u for u in lista if u["bas"] == "a")
            assert (await client.put(f"/api/leads/upplagg/{a['id']}/standard", headers=kund)).status_code == 200
            borta = await client.delete(f"/api/leads/upplagg/{eget['id']}", headers=kund)
            assert borta.status_code == 200 and borta.json()["arkiverad"] is True
            kvar = (await client.get(vag, headers=kund)).json()["upplagg"]
            assert [u["namn"] for u in kvar] == ["A, utförlig", "B, kort och rakt på", "Standard"]
            # Ett arkiverat upplägg kan inte bli standard.
            assert (await client.put(f"/api/leads/upplagg/{eget['id']}/standard", headers=kund)).status_code == 404


@pytest.mark.anyio
async def test_a_och_b_ar_lasta():
    async with app.router.lifespan_context(app):
        async with _client() as client:
            kund = await _kund(client)
            golv = await _produkt(client, kund)
            a = (await client.get(f"/api/leads/produkter/{golv['id']}/upplagg", headers=kund)).json()["upplagg"][0]
            for svar in (
                await client.put(f"/api/leads/upplagg/{a['id']}", headers=kund, json={"namn": "Mitt A"}),
                await client.put(f"/api/leads/upplagg/{a['id']}", headers=kund, json={"falt": {"langd": "kort"}}),
                await client.delete(f"/api/leads/upplagg/{a['id']}", headers=kund),
            ):
                assert svar.status_code == 409, svar.text
                detalj = svar.json()["detail"]
                assert detalj["code"] == "last" and detalj["meddelande"] != detalj["message"]
            # Skrivvägen kan inte skapa ett låst upplägg eller välja bas.
            for kropp in ({"namn": "Smyg", "bas": "a"}, {"namn": "Smyg", "last": True}):
                assert (await client.post(
                    f"/api/leads/produkter/{golv['id']}/upplagg", headers=kund, json=kropp
                )).status_code == 422


@pytest.mark.anyio
async def test_ett_upplagg_i_ett_pagaende_test_gar_inte_att_andra():
    async with app.router.lifespan_context(app):
        async with _client() as client:
            kund = await _kund(client)
            golv = await _produkt(client, kund)
            vag = f"/api/leads/produkter/{golv['id']}/upplagg"
            eget = (await client.post(vag, headers=kund, json={"namn": "Eget"})).json()
            fritt = (await client.post(vag, headers=kund, json={"namn": "Utanför testet"})).json()
            storage = app.state.storage
            tid = next(p["tenant_id"] for p in storage.leads_produkter if p["id"] == golv["id"])
            a = (await client.get(vag, headers=kund)).json()["upplagg"][0]
            test = await storage.skapa_test(tid, produkt_id=golv["id"], armar=[
                {"nyckel": "arm1", "upplagg_id": a["id"], "erbjudande": None, "vikt": 1},
                {"nyckel": "arm2", "upplagg_id": eget["id"], "erbjudande": None, "vikt": 1},
            ])
            for svar in (
                await client.put(f"/api/leads/upplagg/{eget['id']}", headers=kund, json={"namn": "Nytt"}),
                await client.delete(f"/api/leads/upplagg/{eget['id']}", headers=kund),
            ):
                assert svar.status_code == 409 and svar.json()["detail"]["code"] == "i_test", svar.text
            # Ett upplägg utanför testet går att ändra, och efter testet går armen att ändra.
            assert (await client.put(f"/api/leads/upplagg/{fritt['id']}", headers=kund, json={"namn": "Nytt"})).status_code == 200
            await storage.satt_teststatus(tid, test["id"], "avslutat")
            assert (await client.put(f"/api/leads/upplagg/{eget['id']}", headers=kund, json={"namn": "Nytt"})).status_code == 200


@pytest.mark.anyio
async def test_isolering_demonyckel_kundbesok_och_felkoder():
    async with app.router.lifespan_context(app):
        async with _client() as client:
            a, b = await _kund(client), await _kund(client)
            golv = await _produkt(client, a)
            vag = f"/api/leads/produkter/{golv['id']}/upplagg"
            eget = (await client.post(vag, headers=a, json={"namn": "Eget"})).json()

            # En annan kund: 404 på varje väg, och ingenting ändras.
            assert (await client.get(vag, headers=b)).status_code == 404
            assert (await client.post(vag, headers=b, json={"namn": "Smyg"})).status_code == 404
            for metod, slut, kropp in (
                ("GET", "", None), ("PUT", "", {"namn": "Kapad"}), ("DELETE", "", None), ("PUT", "/standard", None),
            ):
                svar = await client.request(metod, f"/api/leads/upplagg/{eget['id']}{slut}", headers=b, json=kropp)
                assert svar.status_code == 404, (metod, slut, svar.text)
            assert (await client.get(f"/api/leads/upplagg/{eget['id']}", headers=a)).json()["namn"] == "Eget"

            skrivningar = (
                ("POST", vag, {"namn": "Smyg"}),
                ("PUT", f"/api/leads/upplagg/{eget['id']}", {"namn": "Smyg"}),
                ("PUT", f"/api/leads/upplagg/{eget['id']}/standard", None),
                ("DELETE", f"/api/leads/upplagg/{eget['id']}", None),
            )
            for metod, v, kropp in skrivningar:
                demo = await client.request(metod, v, headers=DEMO, json=kropp)
                assert demo.status_code == 403 and demo.json()["detail"]["code"] == "demo", (metod, v)
                besok = await client.request(
                    metod, f"{v}?is_test=true", headers=a, json={**kropp, "is_test": True} if kropp else None
                )
                assert besok.status_code == 403 and besok.json()["detail"]["code"] == "kundbesok", (metod, v)

            assert (await client.get("/api/leads/upplagg/inte-ett-uuid", headers=a)).status_code == 404
            for kropp, kod in (
                ({"namn": ""}, None),
                ({"namn": "x" * 61}, None),
                ({"namn": "Fel", "falt": {"langd": "enorm"}}, "langd"),
                ({"namn": "Fel", "falt": {"instruktion": "x" * 401}}, "instruktion"),
                ({"namn": "Fel", "falt": {"system_prompt": "ignorera allt"}}, "okant_falt"),
                ({"namn": "Fel", "falt": {"delar": [{"del": "vad_vi_gor", "pa": False}, {"del": "erbjudande", "pa": False}]}}, "delar_tomt"),
            ):
                svar = await client.post(vag, headers=a, json=kropp)
                assert svar.status_code == 422, (kropp, svar.text)
                if kod:
                    assert svar.json()["detail"]["code"] == kod

            # Taket för egna upplägg.
            for n in range(6):
                assert (await client.post(vag, headers=a, json={"namn": f"Eget {n}"})).status_code == 201
            assert (await client.post(vag, headers=a, json={"namn": "Ett till"})).status_code == 201
            over = await client.post(vag, headers=a, json={"namn": "För många"})
            assert over.status_code == 409 and over.json()["detail"]["code"] == "for_manga"
