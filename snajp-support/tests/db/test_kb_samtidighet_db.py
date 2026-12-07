"""Mot en riktig Postgres, som approllen snajp_app: det bara databasen kan visa
om webbplatshämtningens samtidighet (P7, migration 192, rättningsrundan
2026-12-05).

- Högst en pågående hämtning per kund (det unika indexet), också när två
  anslutningar skriver samtidigt, och `fel_kod` på raden.
- Högst en artikel ur webbplatsen per kund, produkt och slag.
- Taken räknas och bokförs i en sats (`reservera_rate_events`): samtidiga
  reservationer får aldrig samma lediga plats.
- Ogranskade säljfakta ur webbplatsen når inte supportagentens sökning
  (beslut 3.2), i fulltextvägen.

Samma beteende som minneslagret (tests/api/test_kb_skanning_samtidighet.py,
tests/leads/test_context_pack_ogranskat.py).

Körs i CI-jobbet `databas` (.github/workflows/verify.yml). Vägrar allt annat än
en lokal databas utan spegelmarkör. Kunderna är syntetiska och raderas efteråt.
"""

from __future__ import annotations

import asyncio
import os
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import asyncpg
import pytest

DSN = os.environ.get("GALLRING_TEST_DSN", "")
APP_DSN = os.environ.get("GALLRING_TEST_APP_DSN", "")
_LOKALA = {"localhost", "127.0.0.1", "::1"}
SAJT = "https://www.nordvaxel-exempel.se"
SIDA = SAJT + "/tjanster"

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
        await agare.execute("delete from platform_rate_events where scope_id = $1", tid)
        await agare.execute("delete from ss_tenants where id = $1::uuid", tid)


def _artikel(**kw) -> dict:
    rad = {
        "title": "Mobil växel: Vad ni säljer", "content": "- Mobil växel för företag.", "category": "salj",
        "source_url": SIDA, "slag": "erbjudande", "produkt": "Mobil växel", "ursprung": "webbplats",
        "belagg": [{"text": "Mobil växel för företag.", "citat": "Vi levererar mobil växel till företag."}],
    }
    rad.update(kw)
    return rad


@pytest.mark.anyio
async def test_indexen_ur_migration_192_finns():
    agare = await _agare()
    try:
        en_pagaende = await agare.fetchval(
            "select indexdef from pg_indexes where indexname = 'ss_kb_skanningar_en_pagaende_idx'"
        )
        assert en_pagaende and "UNIQUE" in en_pagaende and "pagar" in en_pagaende
        en_per_slag = await agare.fetchval(
            "select indexdef from pg_indexes where indexname = 'ss_knowledge_base_webbplats_slag_idx'"
        )
        assert en_per_slag and "UNIQUE" in en_per_slag and "webbplats" in en_per_slag
        assert await agare.fetchval(
            """select 1 from information_schema.columns
                where table_name = 'ss_kb_skanningar' and column_name = 'fel_kod'"""
        )
    finally:
        await agare.close()


@pytest.mark.anyio
async def test_hogst_en_pagaende_hamtning_per_kund_ocksa_nar_tva_skriver_samtidigt():
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    a, b = await _kund(agare), await _kund(agare)
    pool = await asyncpg.create_pool(APP_DSN, min_size=2, max_size=4)
    try:
        lager = PostgresStorage(pool)
        # Två anslutningar skriver samtidigt: exakt en får raden.
        utfall = await asyncio.gather(
            *[lager.skapa_kb_skanning(a, webbplats=SAJT, startad_av="onboarding", profiler=["salj"]) for _ in range(4)]
        )
        skapade = [u for u in utfall if u is not None]
        assert len(skapade) == 1 and skapade[0]["status"] == "pagar" and skapade[0]["fel_kod"] is None
        assert await agare.fetchval("select count(*) from ss_kb_skanningar where tenant_id = $1", a) == 1
        # En annan kund, och en rad som sparas som misslyckad, berörs inte.
        assert (await lager.skapa_kb_skanning(b, webbplats=SAJT, startad_av="kund"))["status"] == "pagar"
        nekad = await lager.skapa_kb_skanning(
            a, webbplats="https://www.allabolag.se", startad_av="onboarding", status="fel",
            fel="Ange er egen webbplats.", fel_kod="inte_egen_webbplats", profiler=["salj"],
        )
        assert nekad["status"] == "fel" and nekad["fel_kod"] == "inte_egen_webbplats" and nekad["klar_at"]

        # Koden följer med när raden avslutas, och en ny hämtning får starta.
        await lager.avsluta_kb_skanning(a, skapade[0]["id"], status="fel", fel="Avbröts.", fel_kod="tiden_ute")
        rad = next(r for r in await lager.list_kb_skanningar(a) if r["id"] == skapade[0]["id"])
        assert rad["status"] == "fel" and rad["fel_kod"] == "tiden_ute"
        ny = await lager.skapa_kb_skanning(a, webbplats=SAJT, startad_av="kund")
        assert ny is not None and ny["status"] == "pagar"

        # Uppstartens städning: kundens pågående avslutas med skäl, andras rörs inte.
        assert await lager.avbryt_pagaende_kb_skanningar(a, fel="Avbröts av omstarten.", fel_kod="omstart") == 1
        assert await lager.avbryt_pagaende_kb_skanningar(a, fel="Avbröts av omstarten.", fel_kod="omstart") == 0
        avbruten = await lager.senaste_kb_skanning(a)
        assert avbruten["status"] == "fel" and avbruten["fel_kod"] == "omstart" and avbruten["klar_at"]
        assert (await lager.senaste_kb_skanning(b))["status"] == "pagar"
    finally:
        await pool.close()
        await _stada(agare, a, b)
        await agare.close()


@pytest.mark.anyio
async def test_samma_artikel_ur_webbplatsen_laggs_aldrig_till_tva_ganger():
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    a, b = await _kund(agare), await _kund(agare)
    pool = await asyncpg.create_pool(APP_DSN, min_size=2, max_size=4)
    try:
        lager = PostgresStorage(pool)
        utfall = await asyncio.gather(*[lager.add_kb_article(a, **_artikel()) for _ in range(4)])
        assert len([u for u in utfall if u is not None]) == 1
        assert await lager.add_kb_article(a, **_artikel(title="Mobil växel: Erbjudande")) is None
        assert await lager.add_kb_article(a, **_artikel(produkt="  mobil VÄXEL ")) is None
        assert await agare.fetchval("select count(*) from ss_knowledge_base where tenant_id = $1", a) == 1
        # Ett annat slag, en annan produkt, hela företaget och en annan kund går in.
        pris = await lager.add_kb_article(a, **_artikel(slag="pris", title="Mobil växel: Pris"))
        assert pris is not None
        fast = await lager.add_kb_article(a, **_artikel(produkt="Fast telefoni", title="Fast telefoni: Vad ni säljer"))
        assert fast is not None
        assert await lager.add_kb_article(a, **_artikel(produkt=None, title="Nordväxel: Vad ni säljer")) is not None
        assert await lager.add_kb_article(a, **_artikel(produkt="", title="Nordväxel: Erbjudande")) is None
        assert await lager.add_kb_article(b, **_artikel()) is not None
        # Kundens egna artiklar och godkända förslag har ingen sådan gräns.
        assert await lager.add_kb_article(a, **_artikel(ursprung=None, title="Egen")) is not None
        assert await lager.add_kb_article(a, **_artikel(ursprung="forslag", title="Godkänd")) is not None

        # Flytten till en annan produkt (rättning 2.11) skriver aldrig över.
        assert await lager.satt_kb_produkt(a, str(fast["id"]), produkt="Mobil växel", title="Mobil växel: Vad ni säljer") is False
        assert await lager.satt_kb_produkt(a, str(fast["id"]), produkt="Växeln i fickan", title="Växeln i fickan: Vad ni säljer") is True
        rad = next(r for r in await lager.list_kb(a) if str(r["id"]) == str(fast["id"]))
        assert rad["produkt"] == "Växeln i fickan" and rad["title"] == "Växeln i fickan: Vad ni säljer"
        assert rad["ursprung"] == "webbplats" and rad["belagg"]
        # En annan kunds artikel, och ett id som inte är ett uuid, flyttas inte.
        assert await lager.satt_kb_produkt(b, str(fast["id"]), produkt="X", title="X") is False
        assert await lager.satt_kb_produkt(a, "inte-ett-uuid", produkt="X", title="X") is False
    finally:
        await pool.close()
        await _stada(agare, a, b)
        await agare.close()


@pytest.mark.anyio
async def test_taket_raknas_och_bokfors_i_en_sats():
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    a = await _kund(agare)
    pool = await asyncpg.create_pool(APP_DSN, min_size=2, max_size=6)
    try:
        lager = PostgresStorage(pool)
        sedan = datetime.now(timezone.utc) - timedelta(hours=24)

        async def bokfort(kind: str) -> int:
            return await lager.count_rate_events(scope_kind="tenant", scope_id=a, kind=kind, since=sedan)

        # Sex samtidiga reservationer om fem mot taket tjugo: aldrig över taket.
        fick = await asyncio.gather(
            *[
                lager.reservera_rate_events(scope_kind="tenant", scope_id=a, kind="kb_js", count=5, cap=20, since=sedan)
                for _ in range(6)
            ]
        )
        assert sum(fick) == 20 and sorted(fick) == [0, 0, 5, 5, 5, 5]
        assert await bokfort("kb_js") == 20
        # Det som inte användes lämnas tillbaka, och ryms sedan igen (delvis).
        await lager.aterlamna_rate_events(scope_kind="tenant", scope_id=a, kind="kb_js", count=3)
        assert await bokfort("kb_js") == 17
        assert await lager.reservera_rate_events(
            scope_kind="tenant", scope_id=a, kind="kb_js", count=5, cap=20, since=sedan
        ) == 3

        # Allt eller inget (sidtaket): tre får plats av fyra samtidiga om två mot taket sju.
        hela = await asyncio.gather(
            *[
                lager.reservera_rate_events(
                    scope_kind="tenant", scope_id=a, kind="kb_sida", count=2, cap=7, since=sedan, hela=True
                )
                for _ in range(4)
            ]
        )
        assert sorted(hela) == [0, 2, 2, 2] and await bokfort("kb_sida") == 6
        assert await lager.reservera_rate_events(
            scope_kind="tenant", scope_id=a, kind="kb_sida", count=0, cap=7, since=sedan, hela=True
        ) == 0
        await lager.aterlamna_rate_events(scope_kind="tenant", scope_id=a, kind="kb_sida", count=99)
        assert await bokfort("kb_sida") == 0
    finally:
        await pool.close()
        await _stada(agare, a)
        await agare.close()


@pytest.mark.anyio
async def test_ogranskade_saljfakta_ur_webbplatsen_nar_inte_supportens_sokning():
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    a = await _kund(agare)
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    try:
        lager = PostgresStorage(pool)
        await lager.add_kb_article(
            a, **_artikel(slag="pris", title="Mobil växel: Pris", content="- Mobil växel kostar 89 kr per användare.")
        )
        await lager.add_kb_article(
            a, **_artikel(slag="bevis", title="Mobil växel: Bevis", content="- Mobil växel sänkte kostnaden.", ursprung="forslag")
        )
        await lager.add_kb_article(
            a, title="Priser mobil växel", content="Mobil växel kostar 149 kr per användare.", category="salj"
        )
        await lager.add_kb_article(
            a, title="Leverans av mobil växel", content="Mobil växel levereras inom 3 dagar.", category="leverans"
        )
        traffar = await lager.search_kb(a, "mobil växel", embedding=None, limit=10)
        titlar = {t["title"] for t in traffar}
        assert titlar == {"Mobil växel: Bevis", "Priser mobil växel", "Leverans av mobil växel"}
        assert not any("89 kr" in t["content"] for t in traffar)
        # Artikeln finns kvar i basen: det är bara sökningen som utesluter den.
        assert "Mobil växel: Pris" in {r["title"] for r in await lager.list_kb(a)}
    finally:
        await pool.close()
        await _stada(agare, a)
        await agare.close()
