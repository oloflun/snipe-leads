"""Den skyddade uteslutningslistan mot en riktig Postgres, som approllen
snajp_app (P10, migration 200):

* lagringens metoder går mot det riktiga schemat, och en kandidat känns igen
  genom `upptagna.hamta`;
* en annan kund ser varken salt, summor eller lista (radnivåskyddet);
* tabellen vägrar klartext (villkoret på summornas form);
* webbrollen snajp_web har ingen rättighet på de två tabellerna.

Körs i CI-jobbet `databastester` (.github/workflows/verify.yml). Vägrar allt
annat än en lokal databas utan spegelmarkör. Kunderna är syntetiska och raderas.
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


async def _kund(agare: asyncpg.Connection) -> str:
    tid = uuid.uuid4()
    await agare.execute("insert into ss_tenants (id, slug, name) values ($1, $2, 'Skyddstest')", tid, f"skydd-{tid.hex[:12]}")
    return str(tid)


@pytest.mark.anyio
async def test_skyddad_lista_mot_schemat_och_radnivaskyddet():
    from app.leads import upptagna
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    a, b = await _kund(agare), await _kund(agare)
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    try:
        lager = PostgresStorage(pool)
        assert await lager.uteslutningssalt(a) is None
        salt = await lager.uteslutningssalt(a, skapa=True)
        assert len(salt) == 64 and await lager.uteslutningssalt(a, skapa=True) == salt
        salt_b = await lager.uteslutningssalt(b, skapa=True)
        assert salt_b != salt

        lista = await lager.skapa_skyddad_lista(a, titel="Befintliga kunder")
        assert lista["skyddad"] is True and lista["kalla"] == "crm" and lista["status"] == "klar"
        rader = [
            upptagna.radsummor(salt, "Nummerkunden", "556036-0793"),
            upptagna.radsummor(salt, "Varumärket", None, webbplats="https://domankunden.se"),
        ]
        assert await lager.lagg_uteslutningssummor(a, lista["id"], rader) == 2
        # Samma bolag en gång till blir ingen ny rad.
        assert await lager.lagg_uteslutningssummor(a, lista["id"], rader[:1]) == 0
        assert await lager.rakna_uteslutningssummor(a) == {str(lista["id"]): 2}
        assert await lager.finns_uteslutningssumma(a, rader[0][:1]) is True
        # En ny version av listan bär samma bolag igen: dedupliceringen gäller
        # bara inom en lista, så att den gamla kan raderas utan att bolaget släpps.
        ny = await lager.skapa_skyddad_lista(a, titel="Befintliga kunder 2027")
        assert await lager.lagg_uteslutningssummor(a, ny["id"], rader[:1]) == 1
        assert await lager.delete_lead_list(a, ny["id"]) is True

        sedda = await upptagna.hamta(lager, a)
        assert upptagna.upptagen(sedda, "Annat registernamn AB", "5560360793")
        assert upptagna.upptagen(sedda, "Tredje namnet AB", None, webbplats="www.domankunden.se")
        assert not upptagna.upptagen(sedda, "Fria Bolaget AB", "5560160680")
        # Listan syns med antalet noll rader i lead_list_items: bara summor finns.
        assert await lager.list_lead_list_items(a, lista["id"]) == []
        assert await agare.fetchval("select count(*) from lead_list_items where list_id = $1::uuid", lista["id"]) == 0

        # Den andra kunden: inget salt, inga summor, ingen träff, och listan syns inte.
        assert await lager.lista_uteslutningssummor(b) == []
        assert await lager.rakna_uteslutningssummor(b) == {}
        assert await lager.finns_uteslutningssumma(b, rader[0]) is False
        assert await lager.get_lead_list(b, lista["id"]) is None
        assert not upptagna.upptagen(await upptagna.hamta(lager, b), "Annat registernamn AB", "5560360793")
        async with pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute("select set_config('app.tenant_id', $1, true)", b)
                assert await conn.fetchval("select count(*) from uteslutning_summor") == 0
                assert await conn.fetchval("select count(*) from uteslutning_salt where tenant_id = $1::uuid", a) == 0
                # Skrivning i en annan kunds namn nekas av WITH CHECK.
                with pytest.raises(asyncpg.PostgresError):
                    async with conn.transaction():
                        await conn.execute(
                            "insert into uteslutning_summor (tenant_id, list_id, summor) values ($1::uuid, $2::uuid, $3)",
                            a, lista["id"], [("ab" * 32)],
                        )

        # Raderas listan följer summorna med (on delete cascade).
        assert await lager.delete_lead_list(a, lista["id"]) is True
        assert await agare.fetchval("select count(*) from uteslutning_summor where tenant_id = $1::uuid", a) == 0
    finally:
        await pool.close()
        for tid in (a, b):
            await agare.execute("delete from lead_lists where tenant_id = $1::uuid", tid)
            await agare.execute("delete from ss_tenants where id = $1::uuid", tid)
        await agare.close()


@pytest.mark.anyio
async def test_tabellen_vagrar_klartext_och_webbrollen_har_ingen_rattighet():
    agare = await _agare()
    a = await _kund(agare)
    try:
        lista = await agare.fetchval(
            "insert into lead_lists (tenant_id, titel, icp, antal, kalla, skyddad) values ($1::uuid, 'K', '{}', 1, 'crm', true) returning id",
            a,
        )
        for summor in (["Kunden AB"], ["556036-0793"], ["AB" * 32], [], ["ab" * 32] * 5):
            with pytest.raises(asyncpg.PostgresError):
                async with agare.transaction():
                    await agare.execute(
                        "insert into uteslutning_summor (tenant_id, list_id, summor) values ($1::uuid, $2, $3::text[])",
                        a, lista, summor,
                    )
        with pytest.raises(asyncpg.PostgresError):
            async with agare.transaction():
                await agare.execute("insert into uteslutning_salt (tenant_id, salt) values ($1::uuid, 'kort')", a)

        if await agare.fetchval("select exists (select 1 from pg_roles where rolname = 'snajp_web')"):
            for tabell in ("uteslutning_summor", "uteslutning_salt"):
                for ratt in ("select", "insert", "update", "delete"):
                    assert not await agare.fetchval(
                        "select has_table_privilege('snajp_web', $1, $2)", f"public.{tabell}", ratt
                    ), f"snajp_web har {ratt} på {tabell}"
        # Approllen byter aldrig ett salt: varje sparad summa hade blivit oläslig.
        assert not await agare.fetchval("select has_table_privilege('snajp_app', 'public.uteslutning_salt', 'update')")
        for tabell in ("uteslutning_summor", "uteslutning_salt"):
            assert await agare.fetchval(
                "select relrowsecurity and relforcerowsecurity from pg_class where oid = $1::regclass", f"public.{tabell}"
            ), f"radnivåskyddet är inte tvingat på {tabell}"
    finally:
        await agare.execute("delete from lead_lists where tenant_id = $1::uuid", a)
        await agare.execute("delete from ss_tenants where id = $1::uuid", a)
        await agare.close()


@pytest.mark.anyio
async def test_gallringen_lamnar_den_skyddade_listan():
    """Granskningen 2026-12-06 (3a): en gammal skyddad lista och dess summor står
    kvar efter gallringen, medan en lika gammal tom läsbar lista gallras som förut."""
    import json

    agare = await _agare()
    tid = await _kund(agare)
    try:
        await agare.execute(
            "insert into ss_gallringspolicy (tenant_id, dagar, beslutad_av) values ($1::uuid, 30, 'test')", tid
        )
        skyddad = await agare.fetchval(
            "insert into lead_lists (tenant_id, titel, icp, antal, kalla, skyddad, created_at) "
            "values ($1::uuid, 'Kunder', '{}', 1, 'crm', true, now() - interval '1000 days') returning id",
            tid,
        )
        await agare.execute(
            "insert into uteslutning_summor (tenant_id, list_id, summor) values ($1::uuid, $2, $3::text[])",
            tid, skyddad, ["ef" * 32],
        )
        lasbar = await agare.fetchval(
            "insert into lead_lists (tenant_id, titel, icp, antal, kalla, created_at) "
            "values ($1::uuid, 'Gammal', '{}', 1, 'crm', now() - interval '1000 days') returning id",
            tid,
        )
        svar = await agare.fetchval("select gallra_tenant($1::uuid, false)", tid)
        svar = json.loads(svar) if isinstance(svar, str) else svar
        assert await agare.fetchval("select count(*) from lead_lists where id = $1", skyddad) == 1, svar
        assert await agare.fetchval("select count(*) from uteslutning_summor where list_id = $1", skyddad) == 1
        assert await agare.fetchval("select count(*) from lead_lists where id = $1", lasbar) == 0, svar
    finally:
        # Städningen får inte dölja utfallet (gallringens logg kan peka på kunden).
        for sql in (
            "delete from lead_lists where tenant_id = $1::uuid",
            "delete from ss_gallringspolicy where tenant_id = $1::uuid",
            "delete from ss_tenants where id = $1::uuid",
        ):
            try:
                await agare.execute(sql, tid)
            except asyncpg.PostgresError as fel:
                print(f"städningen: {fel}")
        await agare.close()
