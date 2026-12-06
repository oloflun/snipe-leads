"""Policysökningens skydd (granskningen av P1, 2026-12-05, rättning 2).

`POST /api/kunduppgifter/policylank` hämtar sidor på en adress kunden anger.
Granskningen visade att vägen saknade tak, att en långsam sajt höll en tråd i
den delade trådpoolen långt efter att svaret gått, att svaren lästes utan
rimligt storlekstak och att demonyckeln fick skriva demokundens uppgifter.

Allt går mot stubbar: `httpx.MockTransport` i stället för nätet, och en
påhittad sökning i vägens tester. Ingen nätverkstrafik.
"""

from __future__ import annotations

import asyncio
import threading
import time
import uuid

import httpx
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.api import beredskap as api
from app.config import DEFAULT_TENANT_ID, get_settings
from app.kb_skanning import HamtningsFel
from app.leads import policylank as pl
from app.storage.memory import MemoryStorage

SAJT = "https://www.bolaget.se/"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def _publik(monkeypatch):
    """Namnuppslaget är en stubb: bolaget.se är publik, allt annat inte."""
    monkeypatch.setattr("app.kb_skanning.ar_publik_vard", lambda url: "bolaget.se" in url)


def _hamtare(svara, **mer) -> pl.SnabbHamtare:
    return pl.SnabbHamtare(transport=httpx.MockTransport(svara), **mer)


# -- Hämtaren -------------------------------------------------------------------


def test_en_intern_adress_hamtas_aldrig():
    anrop: list[str] = []

    def svara(request: httpx.Request) -> httpx.Response:
        anrop.append(str(request.url))
        return httpx.Response(200, text="<title>Hemligt</title>")

    with _hamtare(svara) as hamtare:
        for intern in ("http://169.254.169.254/latest/meta-data", "http://postgres.railway.internal:5432/", "http://localhost/"):
            with pytest.raises(HamtningsFel):
                hamtare.hamta(intern)
    assert anrop == []


def test_en_omdirigering_till_en_intern_adress_foljs_inte():
    anrop: list[str] = []

    def svara(request: httpx.Request) -> httpx.Response:
        anrop.append(str(request.url))
        return httpx.Response(302, headers={"location": "http://169.254.169.254/latest/meta-data"})

    with _hamtare(svara) as hamtare, pytest.raises(HamtningsFel):
        hamtare.hamta(SAJT)
    assert anrop == [SAJT]


def test_svaret_kapas_vid_storlekstaket():
    stor = b"<title>Integritetspolicy</title>" + b"x" * (3 * pl.MAX_SVARSBYTES)
    with _hamtare(lambda request: httpx.Response(200, content=stor, headers={"content-type": "text/html"})) as hamtare:
        svar = hamtare.hamta(SAJT)
    assert svar.status == 200 and len(svar.text) <= pl.MAX_SVARSBYTES
    assert pl.MAX_SVARSBYTES <= 1024 * 1024


def test_en_sajt_som_droppar_bytes_avbryts_av_den_totala_klockan():
    """Varje bit kommer inom lästiden, så httpx egna tidsgränser slår aldrig till.
    Den totala klockan gör det: hämtningen avbryts när sökningens tid är slut."""
    nu = [0.0]

    def droppar():
        for _ in range(1000):
            nu[0] += 1.0
            yield b"<p>en bit till</p>"

    def svara(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=droppar(), headers={"content-type": "text/html"})

    with _hamtare(svara, slut=5.0, klocka=lambda: nu[0]) as hamtare, pytest.raises(HamtningsFel):
        hamtare.hamta(SAJT)
    assert nu[0] <= 7.0, "hämtningen fortsatte långt efter att tiden var slut"


def test_ingen_hamtning_startas_nar_tiden_ar_slut():
    anrop: list[str] = []

    def svara(request: httpx.Request) -> httpx.Response:
        anrop.append(str(request.url))
        return httpx.Response(200, text="x")

    with _hamtare(svara, slut=1.0, klocka=lambda: 2.0) as hamtare, pytest.raises(HamtningsFel):
        hamtare.hamta(SAJT)
    assert anrop == []


def test_namnuppslaget_far_inte_ta_langre_an_sokningens_tid(monkeypatch):
    """`getaddrinfo` har ingen egen tidsgräns: ett uppslag som hänger får inte hålla sökningen."""
    slapp = threading.Event()
    monkeypatch.setattr("app.kb_skanning.ar_publik_vard", lambda url: slapp.wait(10) or True)
    start = time.monotonic()
    try:
        with _hamtare(lambda request: httpx.Response(200, text="x"), slut=time.monotonic() + 0.3) as hamtare, pytest.raises(HamtningsFel):
            hamtare.hamta(SAJT)
    finally:
        slapp.set()
    assert time.monotonic() - start < 3.0


def test_sokningen_stanger_hamtaren_den_sjalv_oppnade(monkeypatch):
    stangda: list[bool] = []

    class Spion(pl.SnabbHamtare):
        def __init__(self, **mer):
            super().__init__(transport=httpx.MockTransport(lambda request: httpx.Response(500)), **mer)

        def close(self) -> None:
            stangda.append(True)
            super().close()

    monkeypatch.setattr(pl, "SnabbHamtare", Spion)
    assert pl.hitta_policylank(SAJT) is None
    assert stangda == [True]


# -- Vägen ----------------------------------------------------------------------


async def _app(monkeypatch, sok):
    app = FastAPI()
    app.include_router(api.router)
    app.state.storage = storage = MemoryStorage()
    tenant = await storage.create_tenant(slug="kund-ab12cd34", name="Bolaget AB", kraver_avtal=False)
    nyckel = f"snajp_live_{uuid.uuid4().hex}"
    await storage.create_api_key(tenant["id"], tenant_name=tenant["name"], raw_key=nyckel)
    monkeypatch.setattr(api, "_policysok", sok)
    klient = AsyncClient(transport=ASGITransport(app=app), base_url="http://test", headers={"X-API-Key": nyckel})
    return app, tenant, klient


@pytest.mark.anyio
async def test_demonyckeln_far_lasa_men_aldrig_skriva(monkeypatch):
    """Demonyckeln står som standardvärde i källkoden. Med den döpte granskaren om demokunden."""
    app, _tenant, _klient = await _app(monkeypatch, lambda url: "https://bolaget.se/integritetspolicy")
    await _klient.aclose()
    storage = app.state.storage
    fore = dict(await storage.get_tenant(DEFAULT_TENANT_ID) or {})
    demo = {"X-API-Key": get_settings().snajp_demo_api_key}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", headers=demo) as k:
        las = await k.get("/api/kunduppgifter")
        skriv = await k.put("/api/kunduppgifter", json={"foretagsnamn": "Kapad AB", "policy_url": "https://evil.example/privacy"})
        sok = await k.post("/api/kunduppgifter/policylank", json={"webbplats": "bolaget.se"})
    assert las.status_code == 200
    for svar in (skriv, sok):
        assert svar.status_code == 403, svar.text
        detalj = svar.json()["detail"]
        assert detalj["code"] == "demonyckel" and detalj["meddelande"] and detalj["message"] and detalj["meddelande"] != detalj["message"]
    efter = dict(await storage.get_tenant(DEFAULT_TENANT_ID) or {})
    assert efter.get("name") == fore.get("name") and efter.get("policy_url") == fore.get("policy_url")


@pytest.mark.anyio
async def test_sokningen_har_ett_tak_per_kund_och_timme(monkeypatch):
    sokta: list[str] = []
    app, tenant, klient = await _app(monkeypatch, lambda url: sokta.append(url))
    async with klient as k:
        svar = [await k.post("/api/kunduppgifter/policylank", json={"webbplats": "bolaget.se"}) for _ in range(api.POLICYSOK_PER_TIMME + 2)]
    assert [s.status_code for s in svar] == [200] * api.POLICYSOK_PER_TIMME + [429, 429]
    assert len(sokta) == api.POLICYSOK_PER_TIMME
    detalj = svar[-1].json()["detail"]
    assert detalj["code"] == "for_manga_sokningar" and detalj["meddelande"] != detalj["message"]


@pytest.mark.anyio
async def test_en_trog_sajt_haller_hogst_en_trad_per_kund_och_aldrig_den_delade_poolen(monkeypatch):
    """Granskningens prov: 40 anrop mot en sökning som tar tre sekunder svarade efter en halv,
    men 40 trådar levde kvar i den delade poolen. Nu: en sökning per kund i taget, i egna trådar."""
    slapp = threading.Event()
    tradar: list[str] = []

    def trog(url: str) -> None:
        tradar.append(threading.current_thread().name)
        slapp.wait(10)

    monkeypatch.setattr(api, "POLICYSOK_S", 0.3)
    app, tenant, klient = await _app(monkeypatch, trog)
    try:
        async with klient as k:
            start = time.monotonic()
            svar = await asyncio.gather(*[k.post("/api/kunduppgifter/policylank", json={"webbplats": "bolaget.se"}) for _ in range(40)])
            assert time.monotonic() - start < 5.0
            koder = sorted(s.status_code for s in svar)
            assert koder == [200] + [409] * 39, koder
            assert {s.json()["detail"]["code"] for s in svar if s.status_code == 409} == {"sokning_pagar"}
            assert len(tradar) == 1 and tradar[0].startswith("policysok"), tradar
            # Tråden lever fortfarande: kunden får inte starta en till förrän den är klar.
            igen = await k.post("/api/kunduppgifter/policylank", json={"webbplats": "bolaget.se"})
            assert igen.status_code == 409
            slapp.set()
            for _ in range(100):
                if tenant["id"] not in api._pagaende:
                    break
                await asyncio.sleep(0.02)
            efter = await k.post("/api/kunduppgifter/policylank", json={"webbplats": "bolaget.se"})
            assert efter.status_code == 200 and len(tradar) == 2
    finally:
        slapp.set()
