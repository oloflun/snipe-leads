"""Mot en riktig Postgres, som approllen snajp_app: den anonyma chattens tak.

Två saker som minneslagret inte kan visa (docs/PLAN-CHATT-STABILITET-2026-12-01.md):

* Kundens chattak bokförs med `scope_kind` 'tenant' och prefixet `chatt:` på
  identiteten. Tabellens villkor (migration 019) tillåter bara 'tenant',
  'user' och 'ip', och bokföringen sväljer fel: en rad som tabellen avvisar
  hade gett ett tak som aldrig gäller, utan att något test i minnet föll.
* Kontroll och bokföring är två steg. Verkligt samtidiga anrop kan passera
  några fler än taket, men överskottet har en gräns: så många som hinner tas
  emot samtidigt.

Körs i CI-jobbet `databas` (.github/workflows/verify.yml). Vägrar allt annat än
en lokal databas utan spegelmarkör. Räknarna är syntetiska och raderas efteråt.
"""

from __future__ import annotations

import asyncio
import os
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import asyncpg
import pytest

from app.api import rate_limit_db

DSN = os.environ.get("GALLRING_TEST_DSN", "")
APP_DSN = os.environ.get("GALLRING_TEST_APP_DSN", "")
_LOKALA = {"localhost", "127.0.0.1", "::1"}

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


async def _stada(agare: asyncpg.Connection, scopes: list[rate_limit_db.Scope]) -> None:
    for scope in scopes:
        await agare.execute(
            "delete from platform_rate_events where scope_kind = $1 and scope_id = $2",
            scope.scope_kind,
            scope.id,
        )


async def _bokforda(lager, scope: rate_limit_db.Scope) -> int:
    return await lager.count_rate_events(
        scope_kind=scope.scope_kind,
        scope_id=scope.id,
        kind=scope.event_kind,
        since=datetime.now(timezone.utc) - timedelta(hours=1),
    )


@pytest.mark.anyio
async def test_kundens_chattrakning_tas_emot_av_tabellen():
    from app.storage.postgres import PostgresStorage

    tenant = str(uuid.uuid4())
    scopes = rate_limit_db.anonyma_chattscopes(
        tenant,
        session=f"{uuid.uuid4()}@session.snajp.se",
        ip_id=rate_limit_db.chatt_ip_id(tenant, "203.0.113.7"),
    )
    agare = await _agare()
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=2)
    try:
        lager = PostgresStorage(pool)
        await rate_limit_db.forboka(lager, scopes)
        kundens = scopes[-1]
        assert (kundens.scope_kind, kundens.id) == ("tenant", "chatt:" + tenant)
        # Varje tak som bokför har exakt en rad. Dygnstaket läser sessionens.
        for scope in scopes:
            assert await _bokforda(lager, scope) == 1, f"{scope.scope_kind}:{scope.id} bokfördes inte"
        # Kundens vanliga räknare (testchatten, skanningen, kanalerna) är orörd.
        assert (
            await lager.count_rate_events(
                scope_kind="tenant",
                scope_id=tenant,
                kind=rate_limit_db.LLM_CALL,
                since=datetime.now(timezone.utc) - timedelta(hours=1),
            )
            == 0
        )
    finally:
        await pool.close()
        await _stada(agare, scopes)
        await agare.close()


@pytest.mark.anyio
async def test_samtidiga_fragor_overskrider_taket_med_hogst_antalet_samtidiga():
    from app.storage.postgres import PostgresStorage

    tak, samtidiga, omgangar = 10, 8, 5
    scope = rate_limit_db.Scope("user", "chatt:prov-" + uuid.uuid4().hex, tak, per_fraga=True)
    agare = await _agare()
    pool = await asyncpg.create_pool(APP_DSN, min_size=2, max_size=samtidiga)
    try:
        lager = PostgresStorage(pool)

        async def ta_emot() -> bool:
            try:
                await rate_limit_db.enforce(lager, [scope])
            except rate_limit_db.RateLimitDbExceededError:
                return False
            await rate_limit_db.forboka(lager, [scope])
            return True

        mottagna = 0
        for _ in range(omgangar):
            fore = await _bokforda(lager, scope)
            utfall = await asyncio.gather(*(ta_emot() for _ in range(samtidiga)))
            if fore >= tak:
                assert not any(utfall), "en fråga togs emot fast taket redan var passerat"
            mottagna += sum(utfall)

        assert mottagna >= tak, "taket stoppade före sitt eget tal"
        assert mottagna <= tak + samtidiga, f"{mottagna} mottagna mot taket {tak}: överskottet har ingen gräns"
        assert await _bokforda(lager, scope) == mottagna
    finally:
        await pool.close()
        await _stada(agare, [scope])
        await agare.close()
