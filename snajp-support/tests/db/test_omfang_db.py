"""Mot en riktig Postgres, som approllen snajp_app: lagringen filtrerar på
omfånget (planen P11 steg 3, storage/postgres.py:_omfang_prospekt).

`omfangsscenario` är samma följd som tests/leads/test_omfang_lagring.py kör mot
MemoryStorage: en säljare med insyn i produkt A får aldrig en rad, ett id eller
ett bolagsnamn ur B, bara tilldelade ger bara de egna, och ägaren och ett jobb
ser allt. Här går den genom frågornas villkor och radnivåskyddet, och den
prövar också att varje villkor är giltig SQL med rätt numrering.

Körs i CI-jobbet `databas` (.github/workflows/verify.yml). Vägrar allt annat än
en lokal databas utan spegelmarkör. Kunden är syntetisk och raderas efteråt.
"""

from __future__ import annotations

import os
import uuid
from urllib.parse import urlsplit

import asyncpg
import pytest

from tests.leads.test_omfang_lagring import leadtabellscenario, omfangsscenario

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


@pytest.mark.anyio
async def test_postgres_filtrerar_varje_lasning_som_minnet():
    await _kor(omfangsscenario)


@pytest.mark.anyio
async def test_postgres_filtrerar_varje_tabell_som_bar_ett_lead():
    await _kor(leadtabellscenario)


async def _kor(scenario):
    from app.storage.postgres import PostgresStorage

    assert urlsplit(DSN).hostname in _LOKALA, "Testet körs bara mot en lokal databas."
    agare = await asyncpg.connect(DSN)
    assert not await agare.fetchval("select to_regclass('public.mirror_meta') is not null")
    tid = uuid.uuid4()
    await agare.execute("insert into ss_tenants (id, slug, name) values ($1, $2, 'Omfang-test')", tid, f"om-{tid.hex[:12]}")
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=2)
    try:
        await scenario(PostgresStorage(pool), str(tid))
    finally:
        await pool.close()
        for tabell in (
            "ss_demolank_handelser", "ss_demolankar", "lead_handelser", "lead_moten", "lead_uppgifter",
            "lead_samtal", "lead_anteckningar", "prospect_status_logg", "agent_runs", "send_queue", "outreach_messages",
            "outreach_threads", "leads_job_ledger", "prospects", "leads_tester", "leads_upplagg", "leads_produkter",
        ):
            if tabell == "ss_demolank_handelser":
                await agare.execute(
                    "delete from ss_demolank_handelser where token in (select token from ss_demolankar where tenant_id = $1)",
                    tid,
                )
                continue
            await agare.execute(f"delete from {tabell} where tenant_id = $1", tid)
        await agare.execute("delete from ss_tenants where id = $1", tid)
        await agare.close()
