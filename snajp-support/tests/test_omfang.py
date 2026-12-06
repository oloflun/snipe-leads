"""Omfånget för en begäran (planen P11 steg 2, app/omfang.py och
api/deps.py:require_tenant). Kör i minne."""

from __future__ import annotations

import asyncio
import json
import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app import omfang
from app.config import get_settings
from app.main import app

settings = get_settings()
MASTER = {"X-API-Key": settings.snajp_master_api_key}
KIM = str(uuid.uuid4())
PROD_A = str(uuid.uuid4())


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _client():
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def _som(roll: str | None, insyn: dict | None = None, anvandare: str = KIM) -> dict:
    h = {"X-Snajp-User": anvandare}
    if roll is not None:
        h["X-Snajp-Roll"] = roll
    if insyn is not None:
        h["X-Snajp-Insyn"] = json.dumps(insyn)
    return h


def test_rubrikerna_tolkas():
    assert omfang.ur_rubriker({}) is None
    agare = omfang.ur_rubriker(_som("agare", {"produkter": [PROD_A], "tilldelade": True}))
    # Ägare och admin ser allt, vad insynen än säger.
    assert agare.roll == "agare" and agare.filtrerar is False and agare.far("kora_iris")
    saljare = omfang.ur_rubriker(_som("saljare", {"produkter": [PROD_A, "inte-ett-id"], "tilldelade": True, "kor_iris": True}))
    assert saljare.produkter == frozenset({PROD_A}) and saljare.bara_tilldelade and saljare.far("kora_iris")
    assert saljare.produktlista == [PROD_A] and saljare.tilldelad == KIM
    alla = omfang.ur_rubriker(_som("saljare", {"produkter": None}))
    assert alla.produkter is None and alla.filtrerar is False and not alla.far("kora_iris")


def test_anvandare_utan_roll_eller_med_trasig_insyn_far_ingenting():
    for h in (_som(None), _som("root"), {**_som("saljare"), "X-Snajp-Insyn": "{inte json"}, _som("saljare", {"produkter": "alla"})):
        o = omfang.ur_rubriker(h)
        assert o.filtrerar and o.produkter == frozenset(), h
    assert omfang.ur_rubriker(_som(None)).roll == "lasare"


def test_saljare_och_lasare_utan_insyn_far_ingenting_aldrig_allt():
    """Granskningen S1: insynen faller stängd. Bara ett uttryckligt `produkter: null` ger alla."""
    for roll in ("saljare", "lasare"):
        for h in (_som(roll), _som(roll, {}), _som(roll, {"tilldelade": False})):
            o = omfang.ur_rubriker(h)
            assert o.filtrerar and o.produkter == frozenset(), (roll, h)
        assert omfang.ur_rubriker(_som(roll, {"produkter": None})).produkter is None


@pytest.mark.anyio
async def test_ett_jobb_fran_en_begaran_ser_allt_men_behaller_skaparen():
    omfang.satt(omfang.ur_rubriker(_som("saljare", {"produkter": [PROD_A]})))
    try:
        assert omfang.aktivt() is not None and omfang.skapare() == KIM

        async def jobb():
            return omfang.aktivt(), omfang.skapare()

        i_jobbet = await asyncio.create_task(omfang.bakgrund(jobb()))
        assert i_jobbet == (None, KIM)
        # Begäran själv har kvar sitt filter.
        assert omfang.aktivt() is not None
    finally:
        omfang.satt(None)


async def _kund(client) -> tuple[dict, str]:
    svar = await client.post("/api/keys", headers=MASTER, json={"tenant_name": f"Testkund {uuid.uuid4().hex[:6]}"})
    assert svar.status_code == 201, svar.text
    return {"X-API-Key": svar.json()["api_key"]}, svar.json()["tenant_id"]


@pytest.mark.anyio
async def test_en_lasare_skriver_aldrig_och_en_roll_far_bara_sina_handlingar():
    async with app.router.lifespan_context(app):
        async with _client() as client:
            kund, _ = await _kund(client)
            ny_produkt = {"namn": "Golv", "nytta": "Nya golv."}

            lasare = await client.post("/api/leads/produkter", headers={**kund, **_som("lasare")}, json=ny_produkt)
            assert lasare.status_code == 403 and lasare.json()["detail"]["code"] == "lasroll"
            detalj = lasare.json()["detail"]
            assert detalj["message"] and detalj["meddelande"] and detalj["message"] != detalj["meddelande"]

            saljare = await client.post("/api/leads/produkter", headers={**kund, **_som("saljare", {"produkter": None})}, json=ny_produkt)
            assert saljare.status_code == 403 and saljare.json()["detail"]["code"] == "roll_saknar_ratt"

            # En användare utan roll (en glömd webbväg) är en läsare.
            utan = await client.post("/api/leads/produkter", headers={**kund, **_som(None)}, json=ny_produkt)
            assert utan.status_code == 403 and utan.json()["detail"]["code"] == "lasroll"

            admin = await client.post("/api/leads/produkter", headers={**kund, **_som("admin")}, json=ny_produkt)
            assert admin.status_code == 201, admin.text
            # Utan användare (schemaläggaren, en integration): som i dag.
            maskin = await client.post("/api/leads/produkter", headers=kund, json={"namn": "Tak", "nytta": "Nya tak."})
            assert maskin.status_code == 201, maskin.text


@pytest.mark.anyio
async def test_saljaren_kor_iris_bara_med_ratten():
    async with app.router.lifespan_context(app):
        async with _client() as client:
            kund, _ = await _kund(client)
            kropp = {"count": 1, "is_test": True}
            utan = await client.post("/api/leads/runs/batch", headers={**kund, **_som("saljare", {"produkter": None})}, json=kropp)
            assert utan.status_code == 403 and utan.json()["detail"]["code"] == "roll_saknar_ratt"
            med = await client.post("/api/leads/runs/batch", headers={**kund, **_som("saljare", {"produkter": None, "kor_iris": True})}, json=kropp)
            # Rollen släpper igenom; vad vägen sedan svarar är vägens sak.
            assert med.status_code != 403 or med.json().get("detail", {}).get("code") != "roll_saknar_ratt", med.text


@pytest.mark.anyio
async def test_ett_id_i_adressen_som_inte_ar_ett_id_ger_404_med_kod():
    async with app.router.lifespan_context(app):
        async with _client() as client:
            kund, _ = await _kund(client)
            svar = await client.get("/api/leads/prospects/inte-ett-id", headers={**kund, **_som("saljare", {"produkter": [PROD_A]})})
            assert svar.status_code == 404 and svar.json()["detail"]["code"] == "finns_inte"
