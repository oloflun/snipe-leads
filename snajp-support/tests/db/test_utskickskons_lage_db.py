"""Mot en riktig Postgres, som approllen snajp_app: kundens utskickskö i tal för
granskarens läge (`utskickskons_lage`, uppgift 2.5, app/granskare/miljolage.py).

* Antal per status, spärrarna i koder för köade och stoppade poster (och hur många av dem
  som är köade, inte stoppade utkast som väntar på en människa), de försenade och
  tiden för senaste skickade, där tiden är när posten skickades (köns status ändrades,
  migration 141), inte när den var planerad.
* En kund ser aldrig en annan kunds kö, och svaret bär aldrig en mottagare, ett ämne eller
  en text.
* Postgres och minnet svarar lika på samma följd av anrop.

Vägrar allt annat än en lokal databas utan spegelmarkör. Allt är påhittat och raderas
efteråt av ägarrollen.
"""

from __future__ import annotations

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


async def _stada(agare: asyncpg.Connection, kunder: list[uuid.UUID]) -> None:
    await agare.execute("delete from send_queue where tenant_id = any($1::uuid[])", kunder)
    await agare.execute("delete from outreach_messages where tenant_id = any($1::uuid[])", kunder)
    await agare.execute("delete from outreach_threads where tenant_id = any($1::uuid[])", kunder)
    await agare.execute("delete from prospects where tenant_id = any($1::uuid[])", kunder)
    await agare.execute("delete from ss_tenants where id = any($1::uuid[])", kunder)


def _lage(svar: dict, nu: datetime) -> dict:
    """Svaret med spärrarna i fast ordning och tiden för senaste skickade som "nyss" när
    den ligger inom två minuter från provets klocka."""
    senast = svar["senast_skickad"]
    if isinstance(senast, str):
        senast = datetime.fromisoformat(senast)
    if senast is not None and abs((senast - nu).total_seconds()) < 120:
        senast = "nyss"
    return {
        "nycklar": sorted(svar),
        "per_status": svar["per_status"],
        "sparrar": sorted(svar["sparrar"], key=lambda s: (str(s["regel"]), str(s["orsak"]))),
        "forsenade": svar["forsenade"],
        "senast_skickad": senast,
    }


async def _koa(lager, kund: str, trad: str, *, nar: datetime, status: str = "queued", grind: dict | None = None):
    return (await lager.queue_outreach_message(
        kund, thread_id=trad, body="Hej, en påhittad text.", subject="Påhittat ämne",
        humanizer_variant="snajp:humanizer-svenska", scheduled_at=nar, status=status, gate_checks=grind,
    ))["queue_item"]


async def _foljd(lager, a: str, b: str, ta: str, tb: str) -> list:
    nu = datetime.now(timezone.utc)
    logg: list = []
    logg.append(_lage(await lager.utskickskons_lage(a, nu=nu), nu))
    sparr = {"send_guard_regel": "R7", "send_guard_orsak": "dagstaket"}
    await _koa(lager, a, ta, nar=nu - timedelta(hours=3), grind=sparr)
    await _koa(lager, a, ta, nar=nu - timedelta(minutes=30))
    await _koa(lager, a, ta, nar=nu + timedelta(hours=1), grind={"approved_by": "human"})
    await _koa(lager, a, ta, nar=nu - timedelta(hours=5), status="blocked", grind=sparr)
    await _koa(lager, a, ta, nar=nu - timedelta(hours=5), status="blocked",
               grind={"send_guard_regel": "R2", "send_guard_orsak": "avregistrerad"})
    # Skickad: planerad för två timmar sedan, skickad nu.
    skickas = await _koa(lager, a, ta, nar=nu - timedelta(hours=2))
    await lager.update_send_queue_status(a, skickas["id"], status="sent", gate_checks={"approved_by": "human"})
    kasseras = await _koa(lager, a, ta, nar=nu - timedelta(hours=4))
    await lager.update_send_queue_status(a, kasseras["id"], status="cancelled", gate_checks={})
    # Kund B:s kö.
    await _koa(lager, b, tb, nar=nu - timedelta(hours=9), grind=sparr)

    logg.append(_lage(await lager.utskickskons_lage(a, nu=nu), nu))
    logg.append(_lage(await lager.utskickskons_lage(b, nu=nu), nu))
    # Två timmar fram: också posten som var planerad om en halvtimme sedan är försenad.
    logg.append(_lage(await lager.utskickskons_lage(a, nu=nu + timedelta(hours=2)), nu))
    return logg


@pytest.mark.anyio
async def test_koens_lage_i_tal_ar_kundens_egen_och_lagren_svarar_lika():
    from app.storage.memory import MemoryStorage
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    a, b = uuid.uuid4(), uuid.uuid4()
    tradar = []
    for tid in (a, b):
        await agare.execute(
            "insert into ss_tenants (id, slug, name) values ($1, $2, 'Kötest')", tid, f"ko-{tid.hex[:12]}"
        )
        prospekt = await agare.fetchval(
            "insert into prospects (tenant_id, company_name, contact_email) values ($1, 'Exempelbolaget AB', $2)"
            " returning id",
            tid, f"vd@{tid.hex[:10]}.test",
        )
        tradar.append(str(await agare.fetchval(
            "insert into outreach_threads (tenant_id, prospect_id) values ($1, $2) returning id", tid, prospekt
        )))
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    try:
        lager = PostgresStorage(pool)
        pg = await _foljd(lager, str(a), str(b), tradar[0], tradar[1])

        minne = MemoryStorage()
        ma, mb = str(uuid.uuid4()), str(uuid.uuid4())
        m_tradar = []
        for tid in (ma, mb):
            minne.tenants[tid] = {"id": tid, "slug": f"ko-{tid[:8]}", "name": "Kötest", "active": True}
            p = await minne.create_prospect(tid, company_name="Exempelbolaget AB", contact_email=f"vd@{tid[:8]}.test")
            m_tradar.append((await minne.ensure_outreach_thread(tid, prospect_id=p["id"]))["id"])
        i_minnet = await _foljd(minne, ma, mb, m_tradar[0], m_tradar[1])
        assert pg == i_minnet

        tom, kund_a, kund_b, senare = pg
        assert tom == {"nycklar": ["forsenade", "per_status", "senast_skickad", "sparrar"],
                       "per_status": {}, "sparrar": [], "forsenade": 0, "senast_skickad": None}
        assert kund_a["per_status"] == {"queued": 3, "blocked": 2, "sent": 1, "cancelled": 1}
        assert kund_a["sparrar"] == [
            {"regel": None, "orsak": None, "antal": 2, "koade": 2},
            {"regel": "R2", "orsak": "avregistrerad", "antal": 1, "koade": 0},
            {"regel": "R7", "orsak": "dagstaket", "antal": 2, "koade": 1},
        ]
        assert kund_a["forsenade"] == 1 and kund_a["senast_skickad"] == "nyss"
        # B ser bara sin egen post, aldrig A:s.
        assert kund_b["per_status"] == {"queued": 1} and kund_b["forsenade"] == 1
        assert kund_b["sparrar"] == [{"regel": "R7", "orsak": "dagstaket", "antal": 1, "koade": 1}]
        assert kund_b["senast_skickad"] is None
        assert senare["forsenade"] == 2

        # Radspärren själv, utan lagrets hjälp: B:s omfång ser inget av A:s kö.
        async with lager._scoped(str(b)) as conn:
            assert await conn.fetchval("select count(*) from send_queue where tenant_id = $1", a) == 0
    finally:
        await pool.close()
        await _stada(agare, [a, b])
        await agare.close()
