"""Granskningen RM2 (P11, 2026-12-06): att häva Kontakta inte på en CRM-post
är ägarens och adminens oavsett väg (PATCH, en ny post med samma adress), och
en raderad post tar inte spärren med sig: den står kvar i spärrlistan, där
bara ägaren och admin häver den.
"""

from __future__ import annotations


import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.api.test_omfang_crm import V1, _crm_kund, _rubriker

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _saljare(kund: dict, ids: dict, **extra) -> dict:
    return {**kund, **_rubriker("saljare", {"produkter": [ids["produkt_a"]], **extra})}


async def test_saljaren_haver_inte_kontakta_inte_med_patch():
    from app.crm import lagring

    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", timeout=30) as client:
            kund, tid, ids, bolag = await _crm_kund(client)
            ny = await client.post(f"{V1}/companies", headers=kund, json={
                "name": "Nejtack AB", "email": "vd@nejtack.test", "do_not_contact": True})
            assert ny.status_code in (200, 201), ny.text
            for roll, insyn in (("saljare", {"produkter": None}), ("lasare", {"produkter": None})):
                h = {**kund, **_rubriker(roll, insyn)}
                svar = await client.patch(f"{V1}/companies/{ny.json()['id']}", headers=h, json={"do_not_contact": False})
                assert svar.status_code == 403, svar.text
                assert svar.json()["detail"]["code"] in ("roll_saknar_ratt", "lasroll"), svar.text
            assert "vd@nejtack.test" in await lagring.kontakta_inte_adresser(app.state.storage, tid)
            # Säljaren får ändra annat på posten.
            annat = await client.patch(f"{V1}/companies/{ny.json()['id']}", headers=_saljare(kund, ids),
                                       json={"website": "https://nejtack.test"})
            assert annat.status_code == 200, annat.text
            # Ägaren häver.
            agare = {**kund, **_rubriker("agare", None)}
            hav = await client.patch(f"{V1}/companies/{ny.json()['id']}", headers=agare, json={"do_not_contact": False})
            assert hav.status_code == 200, hav.text
            assert "vd@nejtack.test" not in await lagring.kontakta_inte_adresser(app.state.storage, tid)


async def test_saljaren_haver_inte_kontakta_inte_genom_en_ny_post_med_samma_adress():
    from app.crm import lagring

    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", timeout=30) as client:
            kund, tid, ids, bolag = await _crm_kund(client)
            ny = await client.post(f"{V1}/people", headers=kund, json={
                "first_name": "Nora", "last_name": "Nej", "email": "nora@nejtack.test", "do_not_contact": True})
            assert ny.status_code in (200, 201), ny.text
            igen = await client.post(f"{V1}/people", headers=_saljare(kund, ids), json={
                "first_name": "Nora", "last_name": "Nej", "email": "nora@nejtack.test", "do_not_contact": False})
            assert igen.status_code == 403 and igen.json()["detail"]["code"] == "roll_saknar_ratt", igen.text
            assert "nora@nejtack.test" in await lagring.kontakta_inte_adresser(app.state.storage, tid)


@pytest.mark.parametrize("objekt,kropp,adress", [
    ("people", {"first_name": "Nora", "last_name": "Nej", "email": "nora@nejtack.test", "do_not_contact": True},
     "nora@nejtack.test"),
    ("companies", {"name": "Nejtack AB", "email": "vd@nejtack.test", "do_not_contact": True}, "vd@nejtack.test"),
])
@pytest.mark.parametrize("permanent", [False, True])
async def test_en_raderad_post_tar_inte_sparren_med_sig(objekt, kropp, adress, permanent):
    from app.crm import lagring

    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", timeout=30) as client:
            kund, tid, ids, bolag = await _crm_kund(client)
            ny = await client.post(f"{V1}/{objekt}", headers=kund, json=kropp)
            assert ny.status_code in (200, 201), ny.text
            fraga = "?permanent=true" if permanent else ""
            svar = await client.delete(f"{V1}/{objekt}/{ny.json()['id']}{fraga}", headers=_saljare(kund, ids))
            assert svar.status_code == 204, svar.text
            assert adress in await lagring.kontakta_inte_adresser(app.state.storage, tid), (
                "spärren försvann med posten")
            # Spärren står i spärrlistan, där bara ägaren och admin häver den.
            lista = await client.get(f"{V1}/suppressions", headers=kund)
            assert adress in lista.text, lista.text


async def test_personen_hos_ett_bolag_med_kontakta_inte_behaller_sparren_nar_bolaget_raderas():
    from app.crm import lagring

    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", timeout=30) as client:
            kund, tid, ids, bolag = await _crm_kund(client)
            ny = await client.post(f"{V1}/companies", headers=kund, json={"name": "Nejtack AB", "do_not_contact": True})
            assert ny.status_code in (200, 201), ny.text
            person = await client.post(f"{V1}/people", headers=kund, json={
                "first_name": "Pia", "last_name": "Nej", "email": "pia@nejtack.test", "company_id": ny.json()["id"]})
            assert person.status_code in (200, 201), person.text
            assert "pia@nejtack.test" in await lagring.kontakta_inte_adresser(app.state.storage, tid)
            svar = await client.delete(f"{V1}/companies/{ny.json()['id']}", headers=_saljare(kund, ids))
            assert svar.status_code == 204, svar.text
            assert "pia@nejtack.test" in await lagring.kontakta_inte_adresser(app.state.storage, tid)




async def test_en_ny_adress_pa_posten_slapper_inte_den_gamla():
    """Säljaren byter adressen på en person med Kontakta inte: den gamla
    adressen står kvar i spärrlistan, och den nya spärras av posten."""
    from app.crm import lagring

    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", timeout=30) as client:
            kund, tid, ids, bolag = await _crm_kund(client)
            ny = await client.post(f"{V1}/people", headers=kund, json={
                "first_name": "Nora", "last_name": "Nej", "email": "nora@nejtack.test", "do_not_contact": True})
            assert ny.status_code in (200, 201), ny.text
            svar = await client.patch(f"{V1}/people/{ny.json()['id']}", headers=_saljare(kund, ids),
                                      json={"email": "nora.ny@nejtack.test"})
            assert svar.status_code == 200, svar.text
            sparrade = await lagring.kontakta_inte_adresser(app.state.storage, tid)
            assert {"nora@nejtack.test", "nora.ny@nejtack.test"} <= sparrade
