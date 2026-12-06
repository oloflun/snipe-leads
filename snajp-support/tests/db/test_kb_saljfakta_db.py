"""Mot en riktig Postgres, som approllen snajp_app: lagringen av säljfakta ur
webbplatsen (P7, migration 191). Samma beteende som minneslagret
(tests/test_kb_saljfakta_lagring.py), plus det bara databasen kan visa:
jsonb-fälten kommer tillbaka avkodade, ett NUL-tecken i ett citat fäller inte
skrivningen, och en annan kunds artikel går aldrig att ersätta.

Körs i CI-jobbet `databas` (.github/workflows/verify.yml). Vägrar allt annat än
en lokal databas utan spegelmarkör. Kunderna är syntetiska och raderas efteråt.
"""

from __future__ import annotations

import os
import uuid
from urllib.parse import urlsplit

import asyncpg
import pytest

DSN = os.environ.get("GALLRING_TEST_DSN", "")
APP_DSN = os.environ.get("GALLRING_TEST_APP_DSN", "")
_LOKALA = {"localhost", "127.0.0.1", "::1"}
SIDA = "https://www.nordvaxel-exempel.se/tjanster"

pytestmark = pytest.mark.skipif(
    not (DSN and APP_DSN),
    reason="Kräver GALLRING_TEST_DSN och GALLRING_TEST_APP_DSN mot en tom testdatabas.",
)


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _agare() -> asyncpg.Connection:
    assert urlsplit(DSN).hostname in _LOKALA, "Testet körs bara mot en lokal databas."
    conn = await asyncpg.connect(DSN)
    assert not await conn.fetchval("select to_regclass('public.mirror_meta') is not null")
    return conn


async def _kund(agare: asyncpg.Connection) -> str:
    tid = uuid.uuid4()
    await agare.execute(
        "insert into ss_tenants (id, slug, name) values ($1, $2, 'P7-test')", tid, f"p7-{tid.hex[:12]}"
    )
    return str(tid)


async def _stada(agare: asyncpg.Connection, *kunder: str) -> None:
    for tid in kunder:
        await agare.execute("delete from ss_kb_forslag where tenant_id = $1", tid)
        await agare.execute("delete from ss_kb_skanningar where tenant_id = $1", tid)
        await agare.execute("delete from ss_knowledge_base where tenant_id = $1", tid)
        await agare.execute("delete from ss_tenants where id = $1::uuid", tid)


def _forslag(**kw) -> dict:
    rad = {
        "title": "Mobil växel: Vad ni säljer", "content": "- Mobil växel och fast telefoni för företag.",
        "category": "salj", "source_url": SIDA, "confidence": 0.8, "varningar": [],
        "slag": "erbjudande", "produkt": "Mobil växel",
        "belagg": [{"text": "Mobil växel och fast telefoni.", "citat": "Vi levererar mobil växel och fast telefoni."}],
    }
    rad.update(kw)
    return rad


@pytest.mark.anyio
async def test_artikeln_och_hamtningens_rad_bar_de_nya_falten():
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    tid = await _kund(agare)
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    try:
        lager = PostgresStorage(pool)
        skapad = await lager.add_kb_article(
            tid, title="Mobil växel: Vad ni säljer", content="- Mobil växel för företag.", category="salj",
            source_url=SIDA, slag="erbjudande", produkt="Mobil växel",
            # Ett NUL-tecken ur en skrapad sida får inte fälla skrivningen.
            belagg=[{"text": "Mobil växel för företag.", "citat": "Vi levererar mobil\x00 växel till företag."}],
            ursprung="webbplats",
        )
        assert skapad["slag"] == "erbjudande" and skapad["ursprung"] == "webbplats"
        [rad] = await lager.list_kb(tid)
        assert rad["slag"] == "erbjudande" and rad["produkt"] == "Mobil växel" and rad["ursprung"] == "webbplats"
        assert rad["belagg"] == [{"text": "Mobil växel för företag.", "citat": "Vi levererar mobil växel till företag."}]
        assert rad["uppdaterad_at"] is None

        with pytest.raises(ValueError):
            await lager.add_kb_article(tid, title="Rykte", content="Något någon sagt.", category="salj", slag="rykte")
        with pytest.raises(ValueError):
            await lager.add_kb_article(tid, title="Rykte", content="Något någon sagt.", category="salj", ursprung="x")
        assert len(await lager.list_kb(tid)) == 1

        skanning = await lager.skapa_kb_skanning(
            tid, webbplats="https://www.nordvaxel-exempel.se", startad_av="kund",
            profiler=["support", "salj"], adresser=[SIDA],
        )
        assert skanning["profiler"] == ["support", "salj"] and skanning["adresser"] == [SIDA]
        assert skanning["forlopp"] is None and skanning["utfall"] is None
        await lager.satt_kb_skanning_forlopp(tid, skanning["id"], {"steg": "hamtar", "sidor": 3, "sidtak": 40})
        assert (await lager.senaste_kb_skanning(tid))["forlopp"] == {"steg": "hamtar", "sidor": 3, "sidtak": 40}
        await lager.avsluta_kb_skanning(
            tid, skanning["id"], status="klar", sidor=4, lasbara_sidor=4, forslag=2, utfall={"fakta": {"godkanda": 5}}
        )
        klar = await lager.senaste_kb_skanning(tid)
        assert klar["status"] == "klar" and klar["utfall"] == {"fakta": {"godkanda": 5}}
        # Ett sent förlopp skriver aldrig över en avslutad rad.
        await lager.satt_kb_skanning_forlopp(tid, skanning["id"], {"steg": "hamtar", "sidor": 9, "sidtak": 40})
        assert (await lager.senaste_kb_skanning(tid))["forlopp"]["sidor"] == 3
        # Ett id som inte är ett uuid är en rad som inte finns, inget fel.
        await lager.satt_kb_skanning_forlopp(tid, "inte-ett-uuid", {"steg": "hamtar"})
        rader = await lager.list_kb_skanningar(tid)
        assert [r["id"] for r in rader] == [skanning["id"]]
        assert await lager.list_kb_skanningar(tid, limit=0) == []
    finally:
        await pool.close()
        await _stada(agare, tid)
        await agare.close()


@pytest.mark.anyio
async def test_ett_forslag_ersatter_bara_kundens_egen_artikel_fran_webbplatsen():
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    a, b = await _kund(agare), await _kund(agare)
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    try:
        lager = PostgresStorage(pool)
        gammal = await lager.add_kb_article(
            a, title="Mobil växel: Vad ni säljer", content="- Mobil växel för företag.", category="salj",
            source_url=SIDA, slag="erbjudande", produkt="Mobil växel", belagg=[], ursprung="webbplats",
        )
        egen = await lager.add_kb_article(a, title="Vad vi säljer", content="Kundens egen text.", category="salj")
        andras = await lager.add_kb_article(
            b, title="B: Vad ni säljer", content="- B:s text.", category="salj", source_url=SIDA,
            slag="erbjudande", belagg=[], ursprung="webbplats",
        )
        skanning = await lager.skapa_kb_skanning(a, webbplats="https://www.nordvaxel-exempel.se", startad_av="kund")
        await lager.add_kb_forslag(a, skanning["id"], [
            _forslag(ersatter_artikel_id=gammal["id"]),
            _forslag(title="Från webbplatsen", content="- Skulle skriva över kundens egen.", produkt=None,
                     ersatter_artikel_id=egen["id"]),
            _forslag(title="Mot B", content="- A:s text.", ersatter_artikel_id=andras["id"]),
            _forslag(title="Mobil växel: Bevis", content="- Norrbygg bytte på en vecka.", slag="bevis"),
        ])
        forslag = {f["title"]: f for f in await lager.list_kb_forslag(a, status="vantar")}
        assert forslag["Mobil växel: Vad ni säljer"]["ersatter_artikel_id"] == str(gammal["id"])
        assert forslag["Mobil växel: Bevis"]["ersatter_artikel_id"] is None
        assert forslag["Mobil växel: Bevis"]["belagg"][0]["citat"].startswith("Vi levererar")

        # 1. Ersätter artikeln från webbplatsen, på samma id.
        artikel = await lager.lagg_till_kb_forslag(a, forslag["Mobil växel: Vad ni säljer"]["id"], embedding=None)
        assert str(artikel["id"]) == str(gammal["id"]) and artikel["ursprung"] == "forslag"
        rad = next(r for r in await lager.list_kb(a) if str(r["id"]) == str(gammal["id"]))
        assert rad["content"] == "- Mobil växel och fast telefoni för företag." and rad["uppdaterad_at"]
        assert rad["belagg"][0]["text"] == "Mobil växel och fast telefoni."

        # 2. Kundens egen artikel skrivs aldrig över: förslaget blir en ny.
        ny = await lager.lagg_till_kb_forslag(a, forslag["Från webbplatsen"]["id"], embedding=None)
        assert str(ny["id"]) != str(egen["id"])
        assert await agare.fetchval(
            "select content from ss_knowledge_base where id = $1::uuid", str(egen["id"])
        ) == "Kundens egen text."

        # 3. En annan kunds artikel går aldrig att ersätta.
        mot_b = await lager.lagg_till_kb_forslag(a, forslag["Mot B"]["id"], embedding=None)
        assert str(mot_b["id"]) != str(andras["id"])
        assert await agare.fetchval(
            "select content from ss_knowledge_base where id = $1::uuid", str(andras["id"])
        ) == "- B:s text."

        # 4. Ett förslag utan artikel att ersätta blir en ny artikel med slaget.
        bevis = await lager.lagg_till_kb_forslag(a, forslag["Mobil växel: Bevis"]["id"], embedding=None)
        assert bevis["slag"] == "bevis" and bevis["ursprung"] == "forslag"
        assert await lager.list_kb_forslag(a, status="vantar") == []
        assert await agare.fetchval("select count(*) from ss_knowledge_base where tenant_id = $1", a) == 5
        assert await agare.fetchval("select count(*) from ss_knowledge_base where tenant_id = $1", b) == 1
    finally:
        await pool.close()
        await _stada(agare, a, b)
        await agare.close()
