"""Mot en riktig Postgres, som approllen snajp_app: produkter, upplägg och test
(migration 195, planen P6 steg 1).

Tre saker som minneslagret inte kan visa:

* Lagringen svarar som minnet. `scenario`, `tradscenario` och
  `utfallsscenario` är samma följder som tests/leads/test_produkter_lagring.py
  kör mot MemoryStorage, här genom radnivåskyddet.
* Radnivåskyddet håller också utan lagringens egna villkor: approllen ser
  aldrig en annan kunds rad i de tre tabellerna.
* Flytten ur agent_configs.settings går att köra om utan att något dubbleras
  eller kommer tillbaka: migrationens fil körs en gång till, som den är.

Körs i CI-jobbet `databas` (.github/workflows/verify.yml). Vägrar allt annat än
en lokal databas utan spegelmarkör. Kunderna är syntetiska och raderas efteråt.
"""

from __future__ import annotations

import json
import os
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import asyncpg
import pytest

from tests.leads.test_produkter_lagring import scenario, tradscenario, utfallsscenario

DSN = os.environ.get("GALLRING_TEST_DSN", "")
APP_DSN = os.environ.get("GALLRING_TEST_APP_DSN", "")
_LOKALA = {"localhost", "127.0.0.1", "::1"}
MIGRATION_195 = (
    Path(__file__).resolve().parents[3] / "db" / "migrations" / "20261205140000_195_produkter_upplagg_tester.sql"
)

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
        "insert into ss_tenants (id, slug, name) values ($1, $2, 'Produkter-test')", tid, f"pr-{tid.hex[:12]}"
    )
    return str(tid)


async def _stada(agare: asyncpg.Connection, tid: str) -> None:
    for tabell in (
        "send_queue", "outreach_messages", "outreach_threads", "prospects", "offers",
        "leads_tester", "leads_upplagg", "leads_produkter", "agent_configs",
    ):
        await agare.execute(f"delete from {tabell} where tenant_id = $1::uuid", tid)
    await agare.execute("delete from ss_tenants where id = $1::uuid", tid)


@pytest.mark.anyio
async def test_lagringen_svarar_som_minnet_genom_radnivaskyddet():
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    a, b = await _ny_kund(agare), await _ny_kund(agare)
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=2)
    try:
        lager = PostgresStorage(pool)
        ids = await scenario(lager, a, b)
        await tradscenario(lager, a, b, ids)
        await utfallsscenario(lager, a, b, ids)
    finally:
        await pool.close()
        await _stada(agare, a)
        await _stada(agare, b)
        await agare.close()


@pytest.mark.anyio
async def test_approllen_ser_aldrig_en_annan_kunds_rader():
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    a, b = await _ny_kund(agare), await _ny_kund(agare)
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=2)
    try:
        lager = PostgresStorage(pool)
        ids = await scenario(lager, a, b)
        async with lager._scoped(b) as conn:
            # Utan lagringens `tenant_id = $1`: bara policyn står emellan.
            for tabell in ("leads_produkter", "leads_upplagg", "leads_tester"):
                framlingar = await conn.fetchval(
                    f"select count(*) from {tabell} where tenant_id = $1::uuid", a
                )
                assert framlingar == 0, f"{tabell}: kund b ser kund a:s rader"
            andrade = await conn.execute(
                "update leads_produkter set namn = 'Kapad' where id = $1::uuid", ids["p1"]
            )
            assert andrade == "UPDATE 0"
        # Och en rad kan inte skrivas in hos en annan kund.
        with pytest.raises(asyncpg.PostgresError):
            async with lager._scoped(b) as conn:
                await conn.execute(
                    "insert into leads_produkter (tenant_id, namn) values ($1::uuid, 'Smyg')", a
                )
    finally:
        await pool.close()
        await _stada(agare, a)
        await _stada(agare, b)
        await agare.close()


@pytest.mark.anyio
async def test_flytten_gar_att_kora_om_utan_att_dubblera_eller_aterinfora():
    agare = await _agare()
    tid = await _ny_kund(agare)
    sql = MIGRATION_195.read_text(encoding="utf-8")
    installningar = {
        "produkter": [
            {"namn": "Städ", "nytta": "Rent på en dag."},
            {"namn": "städ", "nytta": "Samma namn en gång till."},
            {"namn": "  ", "nytta": "Utan namn."},
            {"namn": "Fönsterputs"},
        ],
        "segment": [{"bransch": "Kontor", "varfor": "Stora ytor"}],
        "offentlig_sektor": True,
        "automation": {"struktur": "b"},
    }
    try:
        await agare.execute(
            "insert into agent_configs (tenant_id, agent_type, settings) values ($1::uuid, 'leads', $2::jsonb)",
            tid,
            json.dumps(installningar),
        )
        await agare.execute(sql)

        async def lage():
            produkter = await agare.fetch(
                "select id, namn, nytta, ordning, malgrupp, arkiverad from leads_produkter "
                "where tenant_id = $1::uuid order by ordning",
                tid,
            )
            upplagg = await agare.fetch(
                "select produkt_id, bas, last, standard from leads_upplagg where tenant_id = $1::uuid "
                "order by produkt_id, bas",
                tid,
            )
            return produkter, upplagg

        produkter, upplagg = await lage()
        assert [(p["namn"], p["nytta"]) for p in produkter] == [("Städ", "Rent på en dag."), ("Fönsterputs", "")]
        # Kundens segment och offentlig sektor följer med till den första produkten.
        assert json.loads(produkter[0]["malgrupp"]) == {
            "segment": [{"bransch": "Kontor", "varfor": "Stora ytor"}],
            "offentlig_sektor": True,
        }
        assert json.loads(produkter[1]["malgrupp"]) == {}
        # A och B, låsta, för varje produkt, och standard är det automationen körde.
        assert [(u["bas"], u["last"], u["standard"]) for u in upplagg] == [
            ("a", True, False), ("b", True, True), ("a", True, False), ("b", True, True),
        ]
        # JSON-listan står kvar som reserv.
        kvar = await agare.fetchval(
            "select settings->'produkter' from agent_configs where tenant_id = $1::uuid", tid
        )
        assert len(json.loads(kvar)) == 4

        # Kunden arkiverar en produkt, byter namn på en och väljer A som standard.
        await agare.execute("update leads_produkter set arkiverad = true where id = $1", produkter[1]["id"])
        await agare.execute("update leads_produkter set nytta = 'Ändrad av kunden.' where id = $1", produkter[0]["id"])
        await agare.execute(
            "update leads_upplagg set standard = false where produkt_id = $1 and bas = 'b'", produkter[0]["id"]
        )
        await agare.execute(
            "update leads_upplagg set standard = true where produkt_id = $1 and bas = 'a'", produkter[0]["id"]
        )

        await agare.execute(sql)
        await agare.execute(sql)

        efter, upplagg_efter = await lage()
        assert [p["id"] for p in efter] == [p["id"] for p in produkter], "en rad dubblerades eller kom tillbaka"
        assert efter[0]["nytta"] == "Ändrad av kunden." and efter[1]["arkiverad"] is True
        assert len(upplagg_efter) == 4
        standard = [(u["bas"]) for u in upplagg_efter if u["produkt_id"] == produkter[0]["id"] and u["standard"]]
        assert standard == ["a"], "omkörningen skrev över kundens val av standard"
    finally:
        await _stada(agare, tid)
        await agare.close()
