"""Policylänken hittas av sig själv (P1, app/leads/policylank.py).

Allt går mot en påhittad hämtare: ingen nätverkstrafik.
"""

from __future__ import annotations

import importlib.util
import uuid
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.api import beredskap as api
from app.kb_skanning import HamtningsFel, Svar
from app.leads import policylank as pl
from app.storage.memory import MemoryStorage

SAJT = "https://www.bolaget.se/"


class Pahittad:
    """Svarar ur en ordbok url → (status, html). Allt annat är 404."""

    def __init__(self, sidor: dict[str, tuple[int, str]], *, fel: set[str] = frozenset()) -> None:
        self.sidor, self.fel, self.hamtade = sidor, fel, []

    def hamta(self, url: str) -> Svar:
        self.hamtade.append(url)
        if url in self.fel:
            raise HamtningsFel("timeout")
        status, html = self.sidor.get(url, (404, ""))
        return Svar(status, url, "text/html; charset=utf-8", html)


def _sida(kropp: str, titel: str = "Bolaget AB") -> str:
    return f"<html><head><title>{titel}</title></head><body><main><h1>Välkommen</h1></main>{kropp}</body></html>"


def test_sidfotslank_hittas():
    html = _sida('<footer><a href="/om-oss">Om oss</a> <a href="/integritetspolicy#top">Integritetspolicy</a></footer>')
    assert pl.hitta_policylank(SAJT, Pahittad({SAJT: (200, html)})) == "https://www.bolaget.se/integritetspolicy"


def test_lanktext_utan_ord_i_adressen():
    html = _sida('<footer><a href="/sida-12">Så hanterar vi personuppgifter</a></footer>')
    assert pl.hitta_policylank(SAJT, Pahittad({SAJT: (200, html)})) == "https://www.bolaget.se/sida-12"


def test_cookiesida_ensam_duger_inte_men_gissningen_tar_vid():
    html = _sida('<footer><a href="/cookies">Cookies</a></footer>')
    gissad = "https://www.bolaget.se/integritetspolicy"
    hamtare = Pahittad({SAJT: (200, html), gissad: (200, _sida("", titel="Integritetspolicy | Bolaget"))})
    assert pl.hitta_policylank(SAJT, hamtare) == gissad


def test_cookie_och_integritet_i_samma_lank_duger():
    html = _sida('<footer><a href="/cookies-och-integritet">Cookies och integritet</a></footer>')
    assert pl.hitta_policylank(SAJT, Pahittad({SAJT: (200, html)})).endswith("/cookies-och-integritet")


def test_extern_policytjanst_duger_men_egen_doman_vinner():
    extern = _sida('<footer><a href="https://policy.tjanst.example/bolaget">Integritetspolicy</a></footer>')
    assert pl.hitta_policylank(SAJT, Pahittad({SAJT: (200, extern)})) == "https://policy.tjanst.example/bolaget"
    bada = _sida(
        '<footer><a href="https://policy.tjanst.example/bolaget">Integritetspolicy</a>'
        '<a href="/privacy">Integritetspolicy</a></footer>'
    )
    assert pl.hitta_policylank(SAJT, Pahittad({SAJT: (200, bada)})) == "https://www.bolaget.se/privacy"


def test_gissad_sokvag_maste_namna_ordet():
    """En SPA som svarar 200 på allt med startsidans titel räknas inte."""
    alla = {SAJT: (200, _sida(""))}
    for sokvag in pl.GISSADE_SOKVAGAR:
        alla["https://www.bolaget.se" + sokvag] = (200, _sida(""))
    assert pl.hitta_policylank(SAJT, Pahittad(alla)) is None


def test_inget_fynd_och_sajt_som_inte_svarar():
    assert pl.hitta_policylank(SAJT, Pahittad({SAJT: (200, _sida("<a href='/kontakt'>Kontakt</a>"))})) is None
    assert pl.hitta_policylank(SAJT, Pahittad({}, fel={SAJT})) is None
    assert pl.hitta_policylank(SAJT, Pahittad({SAJT: (500, "")})) is None


def test_tiden_tar_slut_innan_gissningarna():
    tid = iter([0.0, 7.9, 7.9, 7.9, 7.9, 7.9, 7.9, 7.9])
    hamtare = Pahittad({SAJT: (200, _sida(""))})
    assert pl.hitta_policylank(SAJT, hamtare, deadline_s=8.0, klocka=lambda: next(tid)) is None
    assert hamtare.hamtade == [SAJT]


# -- Skriptet -------------------------------------------------------------------


def _skript():
    fil = Path(__file__).resolve().parents[3] / "scripts" / "fyll_policylank.py"
    spec = importlib.util.spec_from_file_location("fyll_policylank", fil)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def test_skriptet_valjer_webbplats_i_ordning():
    s = _skript()
    assert s.webbplats_for(skanning="bolaget.se", signatur="annat.se", faktureringsmejl="ekonomi@tredje.se") == "https://bolaget.se"
    assert s.webbplats_for(skanning=None, signatur="www.annat.se", faktureringsmejl="ekonomi@tredje.se").startswith("https://www.annat.se")
    assert s.webbplats_for(skanning="", signatur=None, faktureringsmejl="ekonomi@tredje.se") == "https://tredje.se"
    assert s.webbplats_for(skanning=None, signatur=None, faktureringsmejl="kim@gmail.com") is None


class _Markor:
    """Pekaren skriptet får: raderna i KANDIDATER, och skrivningarna."""

    def __init__(self, rader):
        self.rader, self.skrivet, self.rowcount = rader, [], 0

    def execute(self, sql, parametrar=None):
        if "insert into ss_customer_details" in sql:
            self.skrivet.append(parametrar)
            self.rowcount = 1

    def fetchall(self):
        return self.rader


def test_skriptet_skriver_bara_med_apply():
    s = _skript()
    rader = [
        ("t1", "kund-aaaa1111", "bolaget.se", None, None),
        ("t2", "kund-bbbb2222", None, None, "kim@gmail.com"),
        ("t3", "kund-cccc3333", "tomt.se", None, None),
    ]
    sok = {"https://bolaget.se": "https://bolaget.se/integritetspolicy"}.get
    torr = _Markor(rader)
    rakning = s.kor(torr, kund=None, apply=False, sok=sok)
    assert torr.skrivet == [] and rakning == {"utan_webbplats": 1, "ingen_traff": 1, "hittad": 1, "skriven": 0}
    skarp = _Markor(rader)
    assert s.kor(skarp, kund=None, apply=True, sok=sok)["skriven"] == 1
    assert skarp.skrivet == [("t1", "https://bolaget.se/integritetspolicy")]
    assert "coalesce(ss_customer_details.policy_url, '') = ''" in s.SKRIV


# -- Vägen ----------------------------------------------------------------------


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _app(monkeypatch, hittad: str | None):
    app = FastAPI()
    app.include_router(api.router)
    app.state.storage = storage = MemoryStorage()
    tenant = await storage.create_tenant(slug="kund-ab12cd34", name="Bolaget AB", kraver_avtal=False)
    nyckel = f"snajp_live_{uuid.uuid4().hex}"
    await storage.create_api_key(tenant["id"], tenant_name=tenant["name"], raw_key=nyckel)
    sokta: list[str] = []
    monkeypatch.setattr(api, "_policysok", lambda url: sokta.append(url) or hittad)
    monkeypatch.setattr("app.kb_skanning.ar_publik_vard", lambda url: True)
    klient = AsyncClient(transport=ASGITransport(app=app), base_url="http://test", headers={"X-API-Key": nyckel})
    return app, tenant, klient, sokta


@pytest.mark.anyio
async def test_vagen_fyller_ett_tomt_falt(monkeypatch):
    app, tenant, klient, sokta = await _app(monkeypatch, "https://bolaget.se/integritetspolicy")
    async with klient:
        svar = await klient.post("/api/kunduppgifter/policylank", json={"webbplats": "bolaget.se"})
        assert svar.json() == {"policy_url": "https://bolaget.se/integritetspolicy", "hittad": True, "redan": False}
        igen = await klient.post("/api/kunduppgifter/policylank", json={"webbplats": "bolaget.se"})
    assert igen.json() == {"policy_url": "https://bolaget.se/integritetspolicy", "hittad": False, "redan": True}
    assert sokta == ["https://bolaget.se"]
    assert (await app.state.storage.get_tenant(tenant["id"]))["policy_url"] == "https://bolaget.se/integritetspolicy"


@pytest.mark.anyio
async def test_vagen_skriver_aldrig_over_och_nekar_kundbesok_och_register(monkeypatch):
    app, tenant, klient, sokta = await _app(monkeypatch, "https://bolaget.se/ny")
    await app.state.storage.upsert_customer_details(tenant["id"], {"policy_url": "https://bolaget.se/vald"})
    async with klient:
        redan = (await klient.post("/api/kunduppgifter/policylank", json={"webbplats": "bolaget.se"})).json()
        besok = await klient.post("/api/kunduppgifter/policylank?is_test=true", json={"webbplats": "bolaget.se"})
        register = await klient.post("/api/kunduppgifter/policylank", json={"webbplats": "https://www.allabolag.se/x"})
    assert redan == {"policy_url": "https://bolaget.se/vald", "hittad": False, "redan": True} and sokta == []
    assert besok.status_code == 403 and besok.json()["detail"]["code"] == "kundbesok"
    assert register.status_code == 422 and register.json()["detail"]["code"] == "webbplats"


@pytest.mark.anyio
async def test_vagen_utan_fynd_ar_inget_fel(monkeypatch):
    app, tenant, klient, _ = await _app(monkeypatch, None)
    async with klient:
        svar = await klient.post("/api/kunduppgifter/policylank", json={"webbplats": "bolaget.se"})
    assert svar.status_code == 200 and svar.json() == {"policy_url": None, "hittad": False, "redan": False}
    assert (await app.state.storage.get_tenant(tenant["id"]))["policy_url"] is None
