"""Mot en riktig Postgres, som approllen snajp_app: liggarens vägar för
autopiloten och uppföljningarnas kvot (Antons beslut 2026-11-30, handoffen
§ 4.1 och § 4.3; app/leads/autopilot.py, app/leads/dagstak.py).

* Dagens autopilotkörning reserveras av EN: `ledger_reservera` svarar sant en
  gång, också när två frågar samtidigt, och en släppt rad går att ta igen.
* En annan kund kan aldrig ta över en rad med samma id.
* En uppföljning bokas mot dagstaket och mot autopilotens dagsmål, räknas en
  gång hur ofta den än bokas, och räknas inte när den släppts.
* Postgres och minnet svarar likadant på samma följd av anrop.

Körs i CI-jobbet `databas` (.github/workflows/verify.yml), samma form som
test_plattformsarenden_db.py. Vägrar allt annat än en lokal databas utan
spegelmarkör. Allt är syntetiskt och raderas efteråt av ägarrollen.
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


async def _stada(agare: asyncpg.Connection, kunder: list[uuid.UUID]) -> None:
    jobb = [r["job_id"] for r in await agare.fetch(
        "select job_id from leads_job_ledger where tenant_id = any($1::uuid[])", kunder)]
    await agare.execute("delete from leads_job_ledger where tenant_id = any($1::uuid[])", kunder)
    await agare.execute(
        "delete from synk_raderingar where tabell = 'leads_job_ledger' and nyckel = any($1::text[])", jobb
    )
    await agare.execute("delete from ss_tenants where id = any($1::uuid[])", kunder)


@pytest.mark.anyio
async def test_markoren_far_en_och_en_annan_kund_tar_den_aldrig():
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    a, b = uuid.uuid4(), uuid.uuid4()
    for tid in (a, b):
        await agare.execute(
            "insert into ss_tenants (id, slug, name) values ($1, $2, 'Autopilottest')", tid, f"ap-{tid.hex[:12]}"
        )
    pool = await asyncpg.create_pool(APP_DSN, min_size=2, max_size=4)
    try:
        lager = PostgresStorage(pool)
        markor = f"autopilot:{a}:2026-12-01"
        # Fyra frågar samtidigt: en får raden.
        svar = await asyncio.gather(*(
            lager.ledger_reservera(str(a), job_id=markor, scope="autopilot", bestallt=7) for _ in range(4)
        ))
        assert sorted(svar) == [False, False, False, True]
        assert await lager.get_leads_job_status(str(a), markor) == "completed"
        # En annan kund med samma id får den inte, inte heller när den är släppt.
        assert await lager.ledger_reservera(str(b), job_id=markor, scope="autopilot", bestallt=1) is False
        await lager.ledger_slapp(str(a), markor)
        assert await lager.get_leads_job_status(str(a), markor) == "failed"
        assert await lager.ledger_reservera(str(b), job_id=markor, scope="autopilot", bestallt=1) is False
        assert await agare.fetchval("select tenant_id from leads_job_ledger where job_id = $1", markor) == a
        # Kunden själv tar tillbaka sin släppta rad, med nytt antal.
        assert await lager.ledger_reservera(str(a), job_id=markor, scope="autopilot", bestallt=5) is True
        sedan = datetime.now(timezone.utc) - timedelta(hours=1)
        assert await lager.autopilot_idag(str(a), sedan=sedan) == {"korning": 5, "uppfoljningar": 0}
        # Markören är ingen körning: den syns inte i körningslistan och räknas inte mot taket.
        assert await lager.list_leads_korningar(str(a), limit=20) == []
        assert await lager.summa_iris_bestallt(str(a), sedan=sedan) == 0
    finally:
        await pool.close()
        await _stada(agare, [a, b])
        await agare.close()


@pytest.mark.anyio
async def test_uppfoljningarna_bokas_mot_taket_och_dagsmalet_lika_i_postgres_och_minnet():
    from app.storage.memory import MemoryStorage
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    tid = uuid.uuid4()
    await agare.execute(
        "insert into ss_tenants (id, slug, name) values ($1, $2, 'Autopilottest')", tid, f"ap-{tid.hex[:12]}"
    )
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=2)
    sedan = datetime.now(timezone.utc) - timedelta(hours=1)
    try:
        utfall = {}
        for namn, lager in (("pg", PostgresStorage(pool)), ("minne", MemoryStorage())):
            t = str(tid)
            logg: list = []

            async def boka(nr: int, *, tak, dagsmal, lager=lager, t=t):
                return await lager.boka_uppfoljning(
                    t, job_id=f"uppf:{tid}-{namn}-{nr}:1", prospect_id=None, tak=tak, dagsmal=dagsmal, sedan=sedan
                )

            # En körning på 3 är bokad, och autopilotens markör säger 3 av dagens 5.
            logg.append(await lager.boka_iris_korning(
                t, job_id=f"batch-{tid}-{namn}", bestallt=3, is_test=False, tak=6, sedan=sedan))
            logg.append(await lager.ledger_reservera(t, job_id=f"autopilot:{tid}:{namn}", scope="autopilot", bestallt=3))
            logg.append(await boka(1, tak=6, dagsmal=5))          # ryms: 3 + 1 av 6, 3 + 1 av 5
            logg.append(await boka(1, tak=6, dagsmal=5))          # samma igen: bokad, räknas inte om
            logg.append(await boka(2, tak=6, dagsmal=5))          # ryms: 3 + 2 av 6, 3 + 2 av 5
            logg.append(await boka(3, tak=6, dagsmal=5))          # dagsmålet är fullt
            logg.append(await boka(3, tak=5, dagsmal=None))       # utan autopilot: taket är fullt
            logg.append(await boka(3, tak=None, dagsmal=None))    # utan tak och utan autopilot: bokas
            logg.append(await lager.summa_iris_bestallt(t, sedan=sedan))
            logg.append(await lager.autopilot_idag(t, sedan=sedan))
            # En släppt uppföljning räknas inte, och går att boka igen.
            await lager.ledger_slapp(t, f"uppf:{tid}-{namn}-3:1")
            logg.append(await lager.summa_iris_bestallt(t, sedan=sedan))
            logg.append(await boka(3, tak=None, dagsmal=None))
            logg.append(await lager.autopilot_period(t, sedan=sedan))
            # Inget av det räknas före fönstret.
            logg.append(await lager.summa_iris_bestallt(t, sedan=datetime.now(timezone.utc) + timedelta(hours=1)))
            # Trådar kunden följer upp själv.
            trad = str(uuid.uuid4())
            logg.append(await lager.ledger_reservera(t, job_id=f"uppf-manuell:{trad}", scope="uppfoljning_manuell"))
            logg.append(await lager.manuellt_uppfoljda(t) == {trad})
            logg.append(await lager.antal_godkanda_utkast(t))
            utfall[namn] = logg

        assert utfall["pg"] == utfall["minne"]
        assert utfall["pg"] == [
            {"bokad": True, "forbrukat": 0},
            True,
            {"bokad": True, "skal": None},
            {"bokad": True, "skal": None},
            {"bokad": True, "skal": None},
            {"bokad": False, "skal": "dagsmal"},
            {"bokad": False, "skal": "dagstak"},
            {"bokad": True, "skal": None},
            6,
            {"korning": 3, "uppfoljningar": 3},
            5,
            {"bokad": True, "skal": None},
            {"korningar": 3, "uppfoljningar": 3},
            0,
            True,
            True,
            0,
        ]
    finally:
        await pool.close()
        await _stada(agare, [tid])
        await agare.close()
