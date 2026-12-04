"""Mot en riktig Postgres, som approllen snajp_app: kunskapsluckorna räknas i en
sats, och ett förslag godkänns bara en gång (app/kunskapsluckor.py).

Körs i CI-jobbet `databas` (.github/workflows/verify.yml). Vägrar allt annat än
en lokal databas utan spegelmarkör. Kunden är syntetisk och raderas efteråt.
"""

from __future__ import annotations

import asyncio
import os
import uuid
from urllib.parse import urlsplit

import asyncpg
import pytest

from app import kunskapsluckor as kl

DSN = os.environ.get("GALLRING_TEST_DSN", "")
APP_DSN = os.environ.get("GALLRING_TEST_APP_DSN", "")

pytestmark = pytest.mark.skipif(
    not (DSN and APP_DSN),
    reason="Kräver GALLRING_TEST_DSN och GALLRING_TEST_APP_DSN mot en tom testdatabas.",
)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_luckan_raknas_och_godkanns_en_gang():
    from app.storage.postgres import PostgresStorage

    assert urlsplit(DSN).hostname in {"localhost", "127.0.0.1", "::1"}
    agare = await asyncpg.connect(DSN)
    assert not await agare.fetchval("select to_regclass('public.mirror_meta') is not null")
    tid = uuid.uuid4()
    await agare.execute("insert into ss_tenants (id, slug, name) values ($1, $2, 'Luck-test')", tid, f"lk-{tid.hex[:12]}")
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=4)
    try:
        lager = PostgresStorage(pool)
        t = str(tid)
        # Ett äldre förslag, utan antal och nycklar.
        rad = await lager.save_agent_suggestion(
            t, agent_type="support", kind="kb_article", title="Leverans",
            content={"title": "Leverans", "content": "Text"}, dedupe_key="a",
        )
        # Samtidiga frågor räknas alla, och samma nyckel läggs till en gång.
        await asyncio.gather(*(lager.rakna_agent_suggestion(t, rad["id"], nyckel="leveran norge") for _ in range(6)))
        for i in range(kl.MAX_NYCKLAR + 3):
            await lager.rakna_agent_suggestion(t, rad["id"], nyckel=f"ord {i}")
        await lager.rakna_agent_suggestion(t, rad["id"])

        luckor = kl.oppna_luckor(await lager.list_agent_suggestions(t, status="ny"))
        nycklar = kl.innehall(luckor[0])["nycklar"]
        assert kl.antal(luckor[0]) == 1 + 6 + kl.MAX_NYCKLAR + 3 + 1
        assert nycklar[0] == "leveran norge" and len(nycklar) == len(set(nycklar)) == kl.MAX_NYCKLAR
        assert kl.innehall(luckor[0])["content"] == "Text"
        assert kl.med_nyckel(luckor, "leveran norge")["id"] == rad["id"]

        beslut = await asyncio.gather(
            *(lager.update_agent_suggestion_status(t, rad["id"], status="godkand", fran="ny") for _ in range(4))
        )
        assert len([b for b in beslut if b]) == 1
        assert await lager.rakna_agent_suggestion(t, rad["id"], nyckel="x y") is None
    finally:
        await pool.close()
        await agare.execute("delete from agent_suggestions where tenant_id = $1", tid)
        await agare.execute("delete from ss_tenants where id = $1", tid)
        await agare.close()
