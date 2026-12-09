"""Mot en riktig Postgres, som approllen snajp_app: kontomejlens larmspärr
(app/notifications/kontomejl_larm.py, Anton 2026-12-09).

* `boka_beslut` loggar högst en gång sedan en tidpunkt, också när två anrop
  kommer samtidigt (två repliker).
* `antal_oppna_kontomejl` räknar bara kundens egna kontomejl i Att hantera,
  inte testmejl och inte en annan kunds.
* `senaste_beslut` ger tiden för kundens senaste händelse.

Körs i CI-jobbet `databas` (.github/workflows/verify.yml), samma form som
test_avsandare_db.py. Vägrar allt annat än en lokal databas utan
spegelmarkör. Allt är påhittat och raderas efteråt av ägarrollen.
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


async def _mejl(agare: asyncpg.Connection, kund: uuid.UUID, *, status: str, is_test: bool = False,
                kontomejl: bool = True) -> uuid.UUID:
    eid = await agare.fetchval(
        """
        insert into ss_emails (tenant_id, provider, provider_message_id, from_email, subject, body_text, status, is_test)
        values ($1, 'test', $2, 'faktura@leverantor.test', 'Faktura', 'Påhittad.', $3, $4) returning id
        """,
        kund, uuid.uuid4().hex, status, is_test,
    )
    if kontomejl:
        await agare.execute(
            "insert into ss_decision_log (tenant_id, email_id, event, detail) values ($1, $2, 'kontomejl', '{}'::jsonb)",
            kund, eid,
        )
    return eid


@pytest.mark.anyio
async def test_larmsparren_haller_i_postgres():
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    a, b = uuid.uuid4(), uuid.uuid4()
    for tid in (a, b):
        await agare.execute(
            "insert into ss_tenants (id, slug, name) values ($1, $2, 'Larmtest')", tid, f"larm-{tid.hex[:12]}"
        )
    pool = await asyncpg.create_pool(APP_DSN, min_size=2, max_size=4)
    try:
        await _mejl(agare, a, status="att_hantera")
        await _mejl(agare, a, status="att_hantera")
        await _mejl(agare, a, status="att_hantera", is_test=True)
        await _mejl(agare, a, status="sent")
        await _mejl(agare, a, status="att_hantera", kontomejl=False)
        await _mejl(agare, b, status="att_hantera")
        pg = PostgresStorage(pool)

        assert await pg.antal_oppna_kontomejl(str(a)) == 2
        assert await pg.antal_oppna_kontomejl(str(b)) == 1
        assert await pg.senaste_beslut(str(a), "kontomejl_larm") is None

        sedan = datetime.now(timezone.utc) - timedelta(hours=1)
        utfall = await asyncio.gather(
            pg.boka_beslut(str(a), event="kontomejl_larm", sedan=sedan, detail={"n": 1}),
            pg.boka_beslut(str(a), event="kontomejl_larm", sedan=sedan, detail={"n": 2}),
        )
        assert sorted(utfall) == [False, True]
        tid = await pg.senaste_beslut(str(a), "kontomejl_larm")
        assert tid is not None and tid >= sedan
        # En annan kund och en senare tidpunkt bokas fritt.
        assert await pg.senaste_beslut(str(b), "kontomejl_larm") is None
        assert await pg.boka_beslut(str(b), event="kontomejl_larm", sedan=sedan, detail={})
        assert await pg.boka_beslut(
            str(a), event="kontomejl_larm", sedan=datetime.now(timezone.utc) + timedelta(minutes=1), detail={}
        )
        assert await agare.fetchval(
            "select count(*) from ss_decision_log where tenant_id = $1 and event = 'kontomejl_larm'", a
        ) == 2
    finally:
        await pool.close()
        await agare.execute("delete from ss_decision_log where tenant_id = any($1::uuid[])", [a, b])
        await agare.execute("delete from ss_emails where tenant_id = any($1::uuid[])", [a, b])
        await agare.execute("delete from ss_tenants where id = any($1::uuid[])", [a, b])
        await agare.close()
