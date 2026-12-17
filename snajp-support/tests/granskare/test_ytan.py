"""Ytan (den autonoma supportagenten, uppgift 2.6).

Planens prov: kunden ser en rad per ärende. Bilderna på desktop och mobil tar dirigenten
själv i förhandsvisningen; här prövas det backenden lämnar till ytan:

1. Adminens lista bär ärendets senaste granskning utan kundens ord och utan bilderna, och
   ingenting alls när brytaren är av. En granskning som inte går att läsa sägs, och listan
   står kvar.
2. Granskarens bilder hämtas en i taget på adminens begäran, bara för ärendets egen
   granskning, och läsningen står i kundens åtkomstlogg.
3. Varje inlöst biljett ger en rad i kundens åtkomstlogg, och kunden ser en rad per ärende.
   Går raden inte att skriva blir det inget besök.
4. Migration 216 är additiv och idempotent.

Alla namn och värden är påhittade.
"""

from __future__ import annotations

import base64
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import get_settings
from app.granskare import session as gs
from app.main import app

pytestmark = pytest.mark.anyio

MASTER = {"X-API-Key": get_settings().snajp_master_api_key}
ADMIN = "00000000-0000-4000-8000-00000000ad01"

ARBETSYTA = "00000000-0000-4000-8000-0000000000aa"

FALT = {
    "rapportor_user_id": "00000000-0000-4000-8000-000000000001", "rapportor_namn": "Rapportör Prov",
    "vy": "egen", "roll": "owner", "sida": "/dashboard/leads/kampanjer",
    "gjorde": "Tryckte på Spara i kampanjen.", "hande": "Knappen blev grå.", "vantade": "Att det sparas.",
}

#: Kundens ord i rapporten. De får aldrig stå i adminens lista genom granskningen.
KUNDEN_SAGER = "Kunden säger att knappen blev grå hos Påhittat Bolag AB."
KONTROLLFRAGA = "Vilken kampanj gällde det, Påhittat Bolag AB?"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def pa(monkeypatch):
    monkeypatch.setenv("GRANSKARE_PA", "1")
    get_settings.cache_clear()
    yield
    monkeypatch.delenv("GRANSKARE_PA")
    get_settings.cache_clear()


def _klient() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def _bild(innehall: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + innehall).decode()


def _rapport(**extra) -> dict:
    return {
        "arende": "F-PROV", "sida": "/dashboard/leads/kampanjer", "adress": "/dashboard/leads/kampanjer",
        "status": {"bred": 200, "telefon": 200}, "bilder": ["bred", "telefon"], "konsolfel": 1, "sidfel": 0,
        "svarsfel": [], "nekade": 0, "styrforsok_i_fangsten": False,
        "kategori": "granssnitt", "slag": "fel", "kunden_sager": KUNDEN_SAGER,
        "granskaren_sag": "Knappen Spara är grå på båda bilderna.", "stammer_med_kunden": "ja",
        "kontrollfraga": KONTROLLFRAGA, "besked_utan_nasta_steg": False, "ror": [], "visshet": "hog",
        **extra,
    }


async def _kund(c: AsyncClient, slug: str) -> tuple[dict, str]:
    svar = await c.post("/api/keys", headers=MASTER, json={"tenant_name": slug, "slug": slug, "kraver_avtal": False})
    assert svar.status_code in (200, 201), svar.text
    tenant_id = next(t["id"] for t in await app.state.storage.list_tenants() if t.get("slug") == slug)
    return {"X-API-Key": svar.json()["api_key"]}, tenant_id


async def _arende(slug: str) -> dict:
    return await app.state.storage.skapa_plattformsarende({**FALT, "kund_tenant_slug": slug, "kund_workspace_id": ARBETSYTA})


async def _granskning(arende: dict, *, nu: datetime | None = None, **extra) -> dict:
    nu = nu or datetime.now(timezone.utc)
    falt = {
        "arende_id": arende["id"], "varv": None, "utfall": "rapport", "skal": None, "rapport": _rapport(),
        "modell": "gemini-prov", "bild_bred": _bild(b"bred"), "bild_telefon": _bild(b"telefon"),
        "bilder_gallras_at": nu + timedelta(days=30), **extra,
    }
    return await app.state.storage.spara_granskning(**falt)


async def _lista(c: AsyncClient) -> list[dict]:
    svar = await c.get("/api/admin/plattformsarenden", headers=MASTER)
    assert svar.status_code == 200, svar.text
    return svar.json()["arenden"]


def _ett(arenden: list[dict], arende: dict) -> dict:
    return next(a for a in arenden if a["id"] == arende["id"])


# -- 1. Rapporten i adminens lista ---------------------------------------------


async def test_listan_bar_senaste_granskningen_utan_kundens_ord_och_utan_bilderna(pa):
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            await _kund(c, "ytan-a")
            arende = await _arende("ytan-a")
            await _granskning(arende, rapport=_rapport(granskaren_sag="Den äldre granskningen."))
            senaste = await _granskning(arende)
            svar = await c.get("/api/admin/plattformsarenden", headers=MASTER)
            vy = _ett(svar.json()["arenden"], arende)

    g = vy["granskning"]
    assert g["id"] == senaste["id"]
    assert g["utfall"] == "rapport" and g["skal"] is None
    assert g["granskaren_sag"] == "Knappen Spara är grå på båda bilderna."
    assert (g["kategori"], g["slag"], g["visshet"], g["stammer_med_kunden"]) == ("granssnitt", "fel", "hog", "ja")
    assert g["bilder"] == ["bred", "telefon"] and g["bilder_gallrade"] is False
    assert g["konsolfel"] == 1 and g["sidfel"] == 0
    assert vy["granskning_kunde_inte_lasas"] is False
    # Kundens ord och frågan till kunden följer aldrig med, och bilderna aldrig i listan.
    assert "kunden_sager" not in g and "kontrollfraga" not in g
    for forbjudet in ("Påhittat Bolag", "data:image", "Den äldre granskningen"):
        assert forbjudet not in svar.text, forbjudet


async def test_en_overlamning_bar_skalet_och_inga_av_modellens_falt(pa):
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            await _kund(c, "ytan-b")
            arende = await _arende("ytan-b")
            await _granskning(arende, utfall="overlamning", skal="fangsten_foll",
                              rapport={"arende": "F-PROV", "bilder": [], "konsolfel": 0, "sidfel": 0},
                              bild_bred=None, bild_telefon=None)
            g = _ett(await _lista(c), arende)["granskning"]
    assert g["utfall"] == "overlamning" and g["skal"] == "fangsten_foll"
    assert g["bilder"] == [] and g["granskaren_sag"] is None and g["kategori"] is None


async def test_ett_arende_utan_granskning_har_ingen(pa):
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            await _kund(c, "ytan-c")
            arende = await _arende("ytan-c")
            vy = _ett(await _lista(c), arende)
    assert vy["granskning"] is None and vy["granskning_kunde_inte_lasas"] is False


async def test_gallrade_bilder_syns_som_gallrade_och_rapporten_star_kvar(pa):
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            await _kund(c, "ytan-d")
            arende = await _arende("ytan-d")
            gammal = datetime.now(timezone.utc) - timedelta(days=40)
            await _granskning(arende, nu=gammal)
            await app.state.storage.gallra_granskningsbilder(nu=datetime.now(timezone.utc))
            g = _ett(await _lista(c), arende)["granskning"]
    assert g["bilder"] == [] and g["bilder_gallrade"] is True
    assert g["granskaren_sag"] == "Knappen Spara är grå på båda bilderna."


async def test_brytaren_av_ger_ingen_granskning_och_ingen_lasning(monkeypatch):
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            await _kund(c, "ytan-e")
            arende = await _arende("ytan-e")
            await _granskning(arende)
            lasta: list = []
            original = app.state.storage.senaste_granskningar

            async def raknad(*args, **kwargs):
                lasta.append(args)
                return await original(*args, **kwargs)

            monkeypatch.setattr(app.state.storage, "senaste_granskningar", raknad)
            svar = await c.get("/api/admin/plattformsarenden", headers=MASTER)
    vy = _ett(svar.json()["arenden"], arende)
    assert vy["granskning"] is None and vy["granskning_kunde_inte_lasas"] is False
    assert lasta == []
    assert "Knappen Spara" not in svar.text


async def test_en_granskning_som_inte_gar_att_lasa_sags_och_listan_star_kvar(pa, monkeypatch):
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            await _kund(c, "ytan-f")
            arende = await _arende("ytan-f")

            async def faller(*args, **kwargs):
                raise ConnectionError("databasen svarar inte")

            monkeypatch.setattr(app.state.storage, "senaste_granskningar", faller)
            vy = _ett(await _lista(c), arende)
    assert vy["granskning"] is None and vy["granskning_kunde_inte_lasas"] is True


async def test_listan_laser_granskningarna_en_gang_for_alla_arenden(pa, monkeypatch):
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            await _kund(c, "ytan-g")
            for _ in range(4):
                await _granskning(await _arende("ytan-g"))
            anrop: list = []
            original = app.state.storage.senaste_granskningar

            async def raknad(arende_ids):
                anrop.append(list(arende_ids))
                return await original(arende_ids)

            monkeypatch.setattr(app.state.storage, "senaste_granskningar", raknad)
            await _lista(c)
    assert len(anrop) == 1 and len(anrop[0]) >= 4


# -- 2. Bilderna på adminens begäran --------------------------------------------


def _bildvag(arende: dict, granskning: dict, vy: str) -> str:
    return f"/api/admin/plattformsarenden/{arende['id']}/granskningar/{granskning['id']}/bilder/{vy}"


async def test_bilden_hamtas_en_i_taget_och_star_i_kundens_atkomstlogg(pa):
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            nyckel, _ = await _kund(c, "ytan-h")
            arende = await _arende("ytan-h")
            g = await _granskning(arende)
            bred = await c.get(_bildvag(arende, g, "bred"), headers={**MASTER, "X-Snajp-Admin": ADMIN})
            telefon = await c.get(_bildvag(arende, g, "telefon"), headers=MASTER)
            logg = (await c.get("/api/sakerhet/atkomstlogg", headers=nyckel)).json()["rader"]
    assert bred.status_code == 200 and bred.json() == {"bild": _bild(b"bred")}
    assert telefon.json() == {"bild": _bild(b"telefon")}
    assert bred.headers["cache-control"] == "no-store"
    assert bred.headers["x-content-type-options"] == "nosniff"
    vag = "/api/admin/plattformsarenden/{arende_id}/granskningar/{granskning_id}/bilder/{vy}"
    assert [(r["kanal"], r["atgard"], r["resurs"], r["aktor"]) for r in logg] == [
        ("master", "las", vag, "system"),
        ("master", "las", vag, "support"),
    ]
    assert ADMIN not in str(logg)


async def test_en_bild_hamtas_bara_for_arendets_egen_granskning(pa):
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            await _kund(c, "ytan-i")
            ett = await _arende("ytan-i")
            annat = await _arende("ytan-i")
            g = await _granskning(annat)
            fel_arende = await c.get(_bildvag(ett, g, "bred"), headers=MASTER)
            okand = await c.get(_bildvag(ett, {"id": "00000000-0000-4000-8000-0000000000ff"}, "bred"), headers=MASTER)
            fel_vy = await c.get(_bildvag(annat, g, "hela"), headers=MASTER)
            inte_uuid = await c.get(_bildvag(annat, {"id": "inte-ett-id"}, "bred"), headers=MASTER)
            utan_nyckel = await c.get(_bildvag(annat, g, "bred"))
    assert fel_arende.status_code == 404 and okand.status_code == 404
    assert fel_vy.status_code in (404, 422)
    assert inte_uuid.status_code in (400, 404, 422)
    assert utan_nyckel.status_code in (401, 403)
    assert "data:image" not in fel_arende.text + okand.text + fel_vy.text + utan_nyckel.text


async def test_en_gallrad_eller_saknad_bild_ger_404(pa):
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            await _kund(c, "ytan-j")
            arende = await _arende("ytan-j")
            utan_telefon = await _granskning(arende, bild_telefon=None)
            saknas = await c.get(_bildvag(arende, utan_telefon, "telefon"), headers=MASTER)
            gammal = await _granskning(arende, nu=datetime.now(timezone.utc) - timedelta(days=40))
            await app.state.storage.gallra_granskningsbilder(nu=datetime.now(timezone.utc))
            gallrad = await c.get(_bildvag(arende, gammal, "bred"), headers=MASTER)
    assert saknas.status_code == 404 and gallrad.status_code == 404


async def test_bilderna_finns_inte_med_brytaren_av():
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            await _kund(c, "ytan-k")
            arende = await _arende("ytan-k")
            g = await _granskning(arende)
            svar = await c.get(_bildvag(arende, g, "bred"), headers=MASTER)
    assert svar.status_code == 404 and "data:image" not in svar.text


# -- 3. Raden i kundens åtkomstlogg ---------------------------------------------


async def _besok(arende: dict) -> dict | None:
    biljett = await gs.utfarda_biljett(app.state.storage, arende_id=arende["id"], arbetsyta=ARBETSYTA)
    return await gs.losa_in(app.state.storage, biljett)


async def test_kunden_ser_en_rad_per_arende(pa):
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            nyckel, _ = await _kund(c, "ytan-l")
            andra, _ = await _kund(c, "ytan-m")
            ett = await _arende("ytan-l")
            annat = await _arende("ytan-l")
            # Tre besök på det första ärendet och ett på det andra.
            for _ in range(3):
                assert await _besok(ett) is not None
            assert await _besok(annat) is not None
            # Granskarens egna läsningar med sessionen ger inga fler rader.
            session = (await _besok(ett))["session"]
            await c.get("/api/kb", headers={"X-API-Key": session})
            rader = (await c.get("/api/sakerhet/atkomstlogg", headers=nyckel)).json()["rader"]
            andras = (await c.get("/api/sakerhet/atkomstlogg", headers=andra)).json()["rader"]
            internt = [r for r in app.state.storage.adminlogg if r["kanal"] == "granskare"]

    assert sorted((r["kanal"], r["atgard"], r["resurs"], r["aktor"]) for r in rader) == sorted([
        ("granskare", "granska", f"arende:{ett['nummer']}", "agent"),
        ("granskare", "granska", f"arende:{annat['nummer']}", "agent"),
    ])
    # Ett ärende visar sitt senaste besök först i loggen, och allt finns kvar internt.
    assert rader[0]["resurs"] == f"arende:{ett['nummer']}"
    assert len([r for r in internt if r["entity_id"] == ett["id"]]) == 4
    assert all(r["admin_user_id"] is None and r["metod"] is None for r in internt)
    assert andras == []


async def test_raden_bar_inget_ur_kundens_text_och_bara_de_fem_falten(pa):
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            nyckel, _ = await _kund(c, "ytan-n")
            arende = await _arende("ytan-n")
            await _besok(arende)
            svar = await c.get("/api/sakerhet/atkomstlogg", headers=nyckel)
    rader = svar.json()["rader"]
    assert len(rader) == 1 and set(rader[0]) == {"nar", "kanal", "atgard", "resurs", "aktor"}
    assert re.fullmatch(r"arende:F-[A-Z0-9]{4}", rader[0]["resurs"])
    for forbjudet in ("Spara", "grå", "kampanjer", arende["id"], "Rapportör"):
        assert forbjudet not in svar.text, forbjudet


async def test_gar_raden_inte_att_skriva_blir_det_inget_besok(pa, monkeypatch):
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            await _kund(c, "ytan-o")
            arende = await _arende("ytan-o")
            biljett = await gs.utfarda_biljett(app.state.storage, arende_id=arende["id"], arbetsyta=ARBETSYTA)

            async def faller(**kwargs):
                raise ConnectionError("loggen svarar inte")

            monkeypatch.setattr(app.state.storage, "logga_adminatkomst", faller)
            svar = await c.post("/api/granskare/inlos", headers={**MASTER, "X-Snajp-Biljett": biljett})
    assert svar.status_code == 401
    assert gs.SESSION_PREFIX not in svar.text and svar.json()["detail"] == gs.GALLER_INTE


async def test_brytaren_av_ger_ingen_rad():
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            nyckel, _ = await _kund(c, "ytan-p")
            fore = len(app.state.storage.adminlogg)
            assert await gs.losa_in(app.state.storage, gs.BILJETT_PREFIX + "a" * 43) is None
            rader = (await c.get("/api/sakerhet/atkomstlogg", headers=nyckel)).json()["rader"]
    assert rader == [] and len(app.state.storage.adminlogg) == fore


# -- 4. Migration 216 -----------------------------------------------------------


def _migration() -> str:
    return next((Path(__file__).resolve().parents[3] / "db" / "migrations").glob("*_216_granskarens_besok_i_atkomstloggen.sql")).read_text(
        encoding="utf-8"
    )


def test_migration_216_ar_additiv_och_idempotent():
    sql = _migration()
    lag = sql.lower()
    for namn in re.findall(r"add constraint (\w+)", sql):
        assert sql.find(f"drop constraint if exists {namn};") < sql.find(f"add constraint {namn}"), namn
    assert "create table" not in lag and "drop column" not in lag and "drop table" not in lag
    # Kanalen granskare, och kundens vy med en rad per ärende för den.
    assert re.search(r"kanal in \('master', 'kundbesok', 'kund', 'granskare'\)", sql)
    # Kontrollen läggs utan genomsökning av audit_logs: den nya mängden rymmer den gamla, så
    # varje befintlig rad uppfyller den redan. En validering i samma transaktion hade sökt
    # igenom tabellen under tabellåset och hållit varje skrivning till åtkomstloggen.
    kontroll = re.search(r"add constraint audit_logs_kanal_check\s+check \([^;]*\)\s*not valid;", lag)
    assert kontroll, "kontrollen ska läggas not valid"
    assert "validate constraint audit_logs_kanal_check" not in lag
    assert "create or replace function public.logga_adminatkomst(" in sql
    assert "create or replace function public.kundens_atkomstlogg(" in sql
    assert "distinct on" in lag
    # Rättigheterna står kvar som i 201: bara backendens roll läser kundens logg.
    assert "revoke all on function public.kundens_atkomstlogg(uuid, integer) from public;" in sql
    assert "revoke all on function public.logga_adminatkomst(" in sql


def test_postgres_laser_senaste_granskningen_per_arende_i_en_fraga():
    import inspect

    from app.storage.postgres import PostgresStorage

    kod = inspect.getsource(PostgresStorage.senaste_granskningar)
    assert "distinct on (arende_id)" in kod and "any($1::uuid[])" in kod
    assert "bild_bred," not in kod.replace("bild_bred is not null", "")
