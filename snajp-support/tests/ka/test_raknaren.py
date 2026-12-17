"""Räknaren (planen 2026-12-13, uppgift 5.4): hur många backendändringar som slagits ihop utan
att en människa ändrat dem.

En ändring räknas som orörd när ändringsbegärans sista commit vid ihopslagningen är den som
publiceringen lade dit, alltså agentens. Dirigenten sparar den ihopslagna versionen och tiden på
varvet (migration 220) ur det GitHub-motparten redan läser, och räknaren räknar ur varven. Talet
läses av veckorapporten (fas 6) och står i adminens lägesrad bara när backendspåret är på.

Inget här når nätet eller en modell: motparterna är påhittade (`app/ka/pahittade.py`).
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.ka import raknaren
from app.ka.motparter import Andring
from tests.ka.test_dirigent import FALT, NU, Prov, _ett_varv_till_kunden
from tests.ka.test_vantar_manniska import _backend_till_forhandsvisningen

ROT = Path(__file__).resolve().parents[3]
VECKA = NU - timedelta(days=7)


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _varv(**falt) -> dict:
    """Ett ihopslaget varv i backendens profil, orört, en dag före NU. `falt` byter ut delar."""
    v = {
        "slag": "rattning", "lage": "hos_kunden", "version": "c-1", "ihopslagen_version": "c-1",
        "ihopslagen_at": (NU - timedelta(days=1)).isoformat(),
        "grind_utslag": {"godkand": True, "profil": "backend"},
    }
    v.update(falt)
    return v


# -- Räkningen ur varven -------------------------------------------------------------------------


def test_raknar_ihopslagna_backendandringar_och_de_som_ingen_manniska_andrat():
    varv = [
        _varv(),
        _varv(ihopslagen_version="c-2"),  # en människa lade till en commit
        _varv(lage="lost"),  # orörd, och kunden sa löst efteråt
    ]
    assert raknaren.backendens_ihopslagningar(varv, sedan=VECKA, till=NU) == {"ihopslagna": 3, "utan_andring": 2}


@pytest.mark.parametrize(
    "falt",
    [
        {"grind_utslag": {"godkand": True, "profil": "granssnitt"}},  # gränssnittet slås ihop av dirigenten
        {"grind_utslag": None},  # ingen grind: inget backendvarv
        {"slag": "aterstallning"},  # en återställning är publiceringens commit, inte agentens
        {"ihopslagen_version": None, "ihopslagen_at": None},  # aldrig ihopslagen
        {"ihopslagen_at": (VECKA - timedelta(seconds=1)).isoformat()},  # före perioden
        {"ihopslagen_at": (NU + timedelta(seconds=1)).isoformat()},  # efter perioden
        {"ihopslagen_at": None},  # utan tid: inte i någon period
    ],
    ids=["granssnitt", "ingen_grind", "aterstallning", "inte_ihopslagen", "fore", "efter", "utan_tid"],
)
def test_raknar_inte_det_som_inte_ar_en_ihopslagen_backendandring_i_perioden(falt):
    assert raknaren.backendens_ihopslagningar([_varv(**falt)], sedan=VECKA, till=NU) == {
        "ihopslagna": 0, "utan_andring": 0}


def test_perioden_tar_med_sin_borjan_och_utan_slut_allt_darefter():
    pa_grans = _varv(ihopslagen_at=VECKA.isoformat())
    sent = _varv(ihopslagen_at=(NU + timedelta(days=30)).isoformat())
    assert raknaren.backendens_ihopslagningar([pa_grans, sent], sedan=VECKA) == {"ihopslagna": 2, "utan_andring": 2}
    # Tiden går också som datetime (minnets lager sparar den så), och utan tidszon som UTC.
    som_tid = _varv(ihopslagen_at=NU - timedelta(hours=1))
    naiv = _varv(ihopslagen_at=(NU - timedelta(hours=1)).replace(tzinfo=None).isoformat())
    assert raknaren.backendens_ihopslagningar([som_tid, naiv], sedan=VECKA, till=NU)["ihopslagna"] == 2


def test_utan_publicerad_version_ar_ingen_andring_orord():
    """Okänt vad agenten lämnade: räknas som ihopslagen men aldrig som orörd."""
    assert raknaren.backendens_ihopslagningar([_varv(version=None)], sedan=VECKA, till=NU) == {
        "ihopslagna": 1, "utan_andring": 0}


# -- Dirigenten sparar det räknaren läser ----------------------------------------------------------


@pytest.mark.anyio
async def test_en_manniska_som_slar_ihop_agentens_commit_ger_en_orord_backendandring():
    p = Prov()
    a, v = await _backend_till_forhandsvisningen(p)
    assert v["lage"] == "vantar_manniska" and v["version"] == "c-b1"
    p.m.github.andringar[23] = Andring(version="c-b1", kontroller="grona", oppen=False, ihopslagen=True)
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "hos_kunden"
    assert v["ihopslagen_version"] == "c-b1" and v["ihopslagen_at"] is not None
    assert raknaren.backendens_ihopslagningar([v], sedan=VECKA) == {"ihopslagna": 1, "utan_andring": 1}


@pytest.mark.anyio
async def test_en_manniska_som_andrat_innan_hon_slog_ihop_raknas_inte_som_orord():
    p = Prov()
    a, _ = await _backend_till_forhandsvisningen(p)
    p.m.github.andringar[23] = Andring(version="c-b2", kontroller="grona", oppen=False, ihopslagen=True)
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["version"], v["ihopslagen_version"]) == ("hos_kunden", "c-b1", "c-b2")
    assert raknaren.backendens_ihopslagningar([v], sedan=VECKA) == {"ihopslagna": 1, "utan_andring": 0}


@pytest.mark.anyio
async def test_en_stangd_andringsbegaran_ar_ingen_ihopslagning():
    p = Prov()
    a, _ = await _backend_till_forhandsvisningen(p)
    p.m.github.andringar[23] = Andring(version="c-b1", kontroller="grona", oppen=False, ihopslagen=False)
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "eskalerad" and v["ihopslagen_version"] is None and v["ihopslagen_at"] is None
    assert raknaren.backendens_ihopslagningar([v], sedan=VECKA) == {"ihopslagna": 0, "utan_andring": 0}


@pytest.mark.anyio
async def test_dirigentens_egen_ihopslagning_i_gransnittet_sparas_men_raknas_inte_som_backend():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    await _ett_varv_till_kunden(p, a)
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "hos_kunden" and v["ihopslagen_version"] == "c-v1" and v["ihopslagen_at"] is not None
    assert raknaren.backendens_ihopslagningar([v], sedan=VECKA) == {"ihopslagna": 0, "utan_andring": 0}


# -- Lägesraden hos adminen ------------------------------------------------------------------------


def test_lagesraden_bar_talet_bara_nar_backendsparet_ar_pa():
    varv = [_varv(ihopslagen_at=NU.isoformat()), _varv(ihopslagen_at=NU.isoformat(), ihopslagen_version="c-9")]
    av = SimpleNamespace(ka_backend_pa=False)
    pa = SimpleNamespace(ka_backend_pa=True)
    assert raknaren.lagesradens_backend(varv, settings=av, nu=NU) is None
    assert raknaren.lagesradens_backend(varv, settings=SimpleNamespace(), nu=NU) is None
    assert raknaren.lagesradens_backend(varv, settings=pa, nu=NU) == {"ihopslagna": 2, "utan_andring": 1}
    # Månaden, som kostnaden bredvid: en ihopslagning förra månaden räknas inte.
    forra = _varv(ihopslagen_at=datetime(2026, 11, 30, 22, 59, tzinfo=timezone.utc).isoformat())
    assert raknaren.lagesradens_backend([forra], settings=pa, nu=NU) == {"ihopslagna": 0, "utan_andring": 0}


def test_lagesraden_bar_kunskapsfilernas_tal_bara_nar_kunskapsfilen_ar_pa():
    """Samma räknare för kunskapsfilen (uppgift 5.5), samma månad som backendens."""
    def k(**falt) -> dict:
        return {"kunskap": {"lage": "ihopslagen", "version": "k1", "ihopslagen_version": "k1",
                            "ihopslagen_at": NU.isoformat(), **falt}}

    varv = [k(), k(ihopslagen_version="k2"),
            k(ihopslagen_at=datetime(2026, 11, 30, 22, 59, tzinfo=timezone.utc).isoformat())]
    assert raknaren.lagesradens_kunskap(varv, settings=SimpleNamespace(ka_kunskap_pa=False), nu=NU) is None
    assert raknaren.lagesradens_kunskap(varv, settings=SimpleNamespace(), nu=NU) is None
    assert raknaren.lagesradens_kunskap(varv, settings=SimpleNamespace(ka_kunskap_pa=True), nu=NU) == {
        "ihopslagna": 2, "utan_andring": 1}


@pytest.mark.anyio
async def test_adminens_lage_bar_kunskapsfilernas_tal_ocksa_for_ett_varv_som_inte_rorts_i_manaden(monkeypatch):
    """Kunskapsfilen rör aldrig varvets updated_at: en kunskapsfil som slås ihop i månaden på ett
    varv som slutade förra månaden räknas ändå. Av: null."""
    from tests.api.test_plattformsarenden import MASTER, _klient

    from app.config import get_settings
    from app.main import app

    async with app.router.lifespan_context(app):
        storage = app.state.storage
        a = await storage.skapa_plattformsarende(FALT)
        v = await storage.skapa_ka_varv(a["id"], varv=1)
        await storage.andra_ka_kunskap(v["id"], kunskap={
            "lage": "ihopslagen", "version": "k1", "ihopslagen_version": "k1",
            "ihopslagen_at": datetime.now(timezone.utc).isoformat()})
        storage._ka_varv()[v["id"]]["updated_at"] = "2020-01-01T00:00:00+00:00"
        async with _klient() as c:
            av = (await c.get("/api/admin/ka/lage", headers=MASTER)).json()
            monkeypatch.setattr(get_settings(), "ka_kunskap_pa", True)
            pa = (await c.get("/api/admin/ka/lage", headers=MASTER)).json()
    assert "kunskap" in av and av["kunskap"] is None
    assert pa["kunskap"] == {"ihopslagna": 1, "utan_andring": 1}


@pytest.mark.anyio
async def test_adminens_lage_bar_backend_som_null_nar_brytaren_ar_av():
    from tests.api.test_plattformsarenden import MASTER, _klient

    from app.main import app

    async with app.router.lifespan_context(app):
        async with _klient() as c:
            lage = (await c.get("/api/admin/ka/lage", headers=MASTER)).json()
    assert "backend" in lage and lage["backend"] is None


# -- Migration 220 ------------------------------------------------------------------------------


def test_migration_220_ar_additiv_och_idempotent_och_lagren_laser_falten():
    from app.storage.base import KA_VARV_FALT, KA_VARV_JSONB
    from app.storage.postgres import PostgresStorage

    sql = next((ROT / "db" / "migrations").glob("*_220_ka_varv_ihopslagen.sql")).read_text(encoding="utf-8")
    for namn, typ in (("ihopslagen_version", "text"), ("ihopslagen_at", "timestamptz")):
        assert f"add column if not exists {namn} {typ};" in sql, namn
        assert namn in KA_VARV_FALT and namn not in KA_VARV_JSONB, namn
        assert namn in PostgresStorage._KA_VARV_KOLUMNER, namn
    tillagda = re.findall(r"add constraint (\w+)", sql)
    assert tillagda == ["ka_varv_ihopslagen_check"]
    assert sql.find("drop constraint if exists ka_varv_ihopslagen_check;") < sql.find("add constraint ka_varv_ihopslagen_check")
    lagre = sql.lower()
    assert "create table" not in lagre and "drop column" not in lagre and "ka_varv_lage_check" not in lagre


@pytest.mark.anyio
async def test_ett_nytt_varv_i_minnet_har_falten_tomma_och_de_skrivs():
    from app.storage.memory import MemoryStorage

    s = MemoryStorage()
    a = await s.skapa_plattformsarende(FALT)
    v = await s.skapa_ka_varv(a["id"], varv=1)
    assert (v["ihopslagen_version"], v["ihopslagen_at"]) == (None, None)
    nytt = await s.andra_ka_varv(v["id"], falt={"ihopslagen_version": "c" * 40, "ihopslagen_at": NU})
    assert nytt["ihopslagen_version"] == "c" * 40 and nytt["ihopslagen_at"] == NU
