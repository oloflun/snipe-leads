"""Mot en riktig Postgres, som approllen snajp_app: historikens meddelanden
lästa med EN fråga (2026-12-01).

`get_messages_for_conversations` anropas före och efter varje chattsvar
(app/minne/arbetsminne.alla_samtalsrader). Ett fel i den frågan fäller varje
svar, och minneslagret kan inte visa det. Testet jämför den med
`get_messages`, som den ersätter: samma rader i samma ordning per samtal, och
aldrig en annan kunds.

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


async def _ny_kund(agare: asyncpg.Connection) -> str:
    tid = uuid.uuid4()
    await agare.execute(
        "insert into ss_tenants (id, slug, name) values ($1, $2, 'Samtalsrader-test')", tid, f"sr-{tid.hex[:12]}"
    )
    return str(tid)


async def _stada(agare: asyncpg.Connection, tid: str) -> None:
    for tabell in ("ss_messages", "ss_conversations", "ss_tickets", "ss_customer_identifiers", "ss_customers"):
        await agare.execute(f"delete from {tabell} where tenant_id = $1", tid)
    await agare.execute("delete from ss_tenants where id = $1::uuid", tid)


async def _samtal(lager, tid: str, texter: list[str]) -> str:
    kund = await lager.find_or_create_customer(
        tid, email=f"{uuid.uuid4()}@session.snajp.se", phone=None, name=None
    )
    arende = await lager.create_ticket(tid, customer_id=kund["id"], subject="Fråga", category="ovrigt", channel="web")
    for n, text in enumerate(texter):
        await lager.save_message(
            tid,
            conversation_id=arende["conversation_id"],
            direction="inbound" if n % 2 == 0 else "outbound",
            content=text,
        )
    return arende["conversation_id"]


@pytest.mark.anyio
async def test_en_fraga_ger_samma_meddelanden_som_en_per_samtal():
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    tid, annan = await _ny_kund(agare), await _ny_kund(agare)
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=2)
    try:
        lager = PostgresStorage(pool)
        forsta = await _samtal(lager, tid, ["Ett", "Två", "Tre"])
        andra = await _samtal(lager, tid, ["Fyra"])
        tomt = await _samtal(lager, tid, [])
        framling = await _samtal(lager, annan, ["Inte ditt"])

        svar = await lager.get_messages_for_conversations(
            tid, [forsta, andra, tomt, framling, str(uuid.uuid4())]
        )

        assert set(svar) == {forsta, andra}, "ett tomt, ett okänt eller en annan kunds samtal kom med"
        for cid in (forsta, andra):
            assert svar[cid] == await lager.get_messages(tid, cid)
        assert [m["content"] for m in svar[forsta]] == ["Ett", "Två", "Tre"]
        assert await lager.get_messages_for_conversations(tid, []) == {}
    finally:
        await pool.close()
        await _stada(agare, tid)
        await _stada(agare, annan)
        await agare.close()
