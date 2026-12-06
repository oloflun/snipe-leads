"""Supportåtkomsten och kundbesökets logg mot en riktig Postgres (P10,
migration 201):

* kunden sätter och stänger åtkomsten som approllen snajp_app, i sitt eget
  omfång, och en annan kund ser eller ändrar den inte (radnivåskyddet);
* `supportatkomst_galler` svarar bara en plattformsadmin, och bara ja medan
  tiden gäller;
* `logga_kundbesok` ger en läsning eller en ändring i åtkomstloggen, och bara
  för en plattformsadmin;
* `kundens_atkomstlogg` lämnar kundens rader utan adminens id, och ingenting i
  en annan kunds omfång;
* webbrollen snajp_web når funktionerna men inte tabellen.

Körs i CI-jobbet `databastester` (.github/workflows/verify.yml). Vägrar allt
annat än en lokal databas utan spegelmarkör. Kunderna är syntetiska och raderas.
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
WEB_DSN = os.environ.get("GALLRING_TEST_WEB_DSN", "")
_LOKALA = {"localhost", "127.0.0.1", "::1"}

pytestmark = pytest.mark.skipif(
    not (DSN and APP_DSN and WEB_DSN),
    reason="Kräver GALLRING_TEST_DSN, GALLRING_TEST_APP_DSN och GALLRING_TEST_WEB_DSN mot en tom testdatabas.",
)


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _anslut(dsn: str) -> asyncpg.Connection:
    assert urlsplit(dsn).hostname in _LOKALA, "Testet körs bara mot en lokal databas."
    conn = await asyncpg.connect(dsn)
    assert not await conn.fetchval("select to_regclass('public.mirror_meta') is not null")
    return conn


async def _kund(agare: asyncpg.Connection) -> tuple[str, str]:
    tid = uuid.uuid4()
    slug = f"supp-{tid.hex[:12]}"
    await agare.execute("insert into ss_tenants (id, slug, name) values ($1, $2, 'Supporttest')", tid, slug)
    return str(tid), slug


async def _admin(agare: asyncpg.Connection, *, plattformsadmin: bool) -> uuid.UUID:
    uid = await agare.fetchval(
        "insert into auth.users (email) values ($1) returning id", f"supp-{uuid.uuid4().hex[:10]}@example.com"
    )
    if plattformsadmin:
        await agare.execute("insert into platform_admins (user_id) values ($1)", uid)
    return uid


async def _som(web: asyncpg.Connection, anvandare: uuid.UUID | None, sats: str, *args):
    """Samma som `sqlAsUser` i lib/db.ts: identiteten bara i transaktionen."""
    async with web.transaction():
        if anvandare:
            await web.execute("select set_config('app.user_id', $1, true)", str(anvandare))
        return await web.fetchval(sats, *args)


async def _stada(agare, kunder: list[str], konton: list[uuid.UUID]) -> None:
    for tid in kunder:
        await agare.execute("delete from audit_logs where tenant_id = $1::uuid", tid)
    for uid in konton:
        await agare.execute("delete from audit_logs where actor_user_id = $1", uid)
        await agare.execute("delete from platform_admins where user_id = $1", uid)
        ws = await agare.fetchval("select workspace_id from public.profiles where id = $1", uid)
        await agare.execute("delete from public.profiles where id = $1", uid)
        await agare.execute("delete from auth.users where id = $1", uid)
        if ws:
            await agare.execute("delete from public.workspaces where id = $1", ws)
    for tid in kunder:
        await agare.execute("delete from ss_tenants where id = $1::uuid", tid)


@pytest.mark.anyio
async def test_kunden_satter_atkomsten_och_en_annan_kund_nar_den_inte():
    from app import supportatkomst
    from app.storage.postgres import PostgresStorage

    agare = await _anslut(DSN)
    (a, _), (b, _) = await _kund(agare), await _kund(agare)
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    try:
        lager = PostgresStorage(pool)
        assert await lager.supportatkomst(a) is None
        till = datetime.now(timezone.utc) + timedelta(days=7)
        rad = await lager.satt_supportatkomst(a, tillaten_till=till)
        # Lagret svarar med ISO-text (_row), som supportatkomst.tid läser.
        assert datetime.fromisoformat(str(rad["tillaten_till"])) == till and rad["satt_av"] == "kund"
        assert await supportatkomst.galler(lager, a) is True
        # Den andra kunden: ingen rad, och ingen åtkomst.
        assert await lager.supportatkomst(b) is None
        assert await supportatkomst.galler(lager, b) is False

        async with pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute("select set_config('app.tenant_id', $1, true)", b)
                assert await conn.fetchval("select count(*) from ss_supportatkomst") == 0
                # Varken ändring eller skrivning i en annan kunds namn.
                assert await conn.execute(
                    "update ss_supportatkomst set tillaten_till = now() + interval '30 days' where tenant_id = $1::uuid", a
                ) == "UPDATE 0"
                with pytest.raises(asyncpg.PostgresError):
                    async with conn.transaction():
                        await conn.execute(
                            "insert into ss_supportatkomst (tenant_id, tillaten_till) values ($1::uuid, now() + interval '1 day')",
                            uuid.uuid4(),
                        )
        # Utan kund satt ser approllen ingen rad alls.
        async with pool.acquire() as conn:
            assert await conn.fetchval("select count(*) from ss_supportatkomst") == 0

        # Stängd: raden står kvar utan tid.
        rad = await lager.satt_supportatkomst(a, tillaten_till=None)
        assert rad["tillaten_till"] is None and await supportatkomst.galler(lager, a) is False
    finally:
        await pool.close()
        await _stada(agare, [a, b], [])
        await agare.close()


@pytest.mark.anyio
async def test_fragan_svarar_bara_en_plattformsadmin_och_bara_medan_tiden_galler():
    agare, web = await _anslut(DSN), await _anslut(WEB_DSN)
    tid, slug = await _kund(agare)
    admin = await _admin(agare, plattformsadmin=True)
    annan = await _admin(agare, plattformsadmin=False)
    galler = "select public.supportatkomst_galler($1)"
    try:
        assert await _som(web, admin, galler, slug) is False
        await agare.execute(
            "insert into ss_supportatkomst (tenant_id, tillaten_till) values ($1::uuid, now() + interval '1 day')", tid
        )
        assert await _som(web, admin, galler, slug) is True
        # Den som inte är plattformsadmin, och den som inte är inloggad, får nej.
        assert await _som(web, annan, galler, slug) is False
        assert await _som(web, None, galler, slug) is False
        # En kund som inte finns.
        assert await _som(web, admin, galler, "finns-inte") is False
        # Tiden har gått ut.
        await agare.execute("update ss_supportatkomst set tillaten_till = now() - interval '1 minute' where tenant_id = $1::uuid", tid)
        assert await _som(web, admin, galler, slug) is False
        # Webbrollen når funktionen men inte tabellen.
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await web.fetchval("select count(*) from public.ss_supportatkomst")
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await web.execute(
                "insert into public.ss_supportatkomst (tenant_id, tillaten_till) values ($1::uuid, now() + interval '1 day')", tid
            )
    finally:
        await web.close()
        await _stada(agare, [tid], [admin, annan])
        await agare.close()


@pytest.mark.anyio
async def test_kundbesokets_lasningar_loggas_och_kunden_ser_dem_utan_admin():
    from app.storage.postgres import PostgresStorage

    agare, web = await _anslut(DSN), await _anslut(WEB_DSN)
    (a, slug_a), (b, _) = await _kund(agare), await _kund(agare)
    admin = await _admin(agare, plattformsadmin=True)
    annan = await _admin(agare, plattformsadmin=False)
    logga = "select public.logga_kundbesok($1, $2, $3)"
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    try:
        await _som(web, admin, "select public.log_admin_impersonation($1)", slug_a)
        await _som(web, admin, logga, slug_a, "GET", "/leads/prospects/{id}")
        await _som(web, admin, logga, slug_a, "POST", "/leads/prospects/{id}/note")
        # Ingen rad för den som inte är plattformsadmin, för den oinloggade eller utan metod.
        await _som(web, annan, logga, slug_a, "GET", "/leads/prospects")
        await _som(web, None, logga, slug_a, "GET", "/leads/prospects")
        await _som(web, admin, logga, slug_a, "", "/leads/prospects")

        rader = await agare.fetch(
            "select action, kanal, metod, resurs, actor_user_id, entity_type from audit_logs "
            "where tenant_id = $1::uuid order by created_at, id", a,
        )
        assert [(r["action"], r["metod"], r["resurs"]) for r in rader] == [
            ("oppna", None, f"arbetsyta:{slug_a}"),
            ("las", "GET", "/leads/prospects/{id}"),
            ("andra", "POST", "/leads/prospects/{id}/note"),
        ]
        assert all(r["kanal"] == "kundbesok" and r["actor_user_id"] == admin and r["entity_type"] == "arbetsyta" for r in rader)

        lager = PostgresStorage(pool)
        logg = await lager.kundens_atkomstlogg(a)
        assert [(r["kanal"], r["atgard"], r["resurs"], r["aktor"]) for r in logg] == [
            ("kundbesok", "andra", "/leads/prospects/{id}/note", "support"),
            ("kundbesok", "las", "/leads/prospects/{id}", "support"),
            ("kundbesok", "oppna", f"arbetsyta:{slug_a}", "support"),
        ]
        assert all(set(r) == {"nar", "kanal", "atgard", "resurs", "aktor"} for r in logg)
        assert str(admin) not in str(logg)
        # Den andra kunden ser ingenting, och inte heller genom att fråga efter den första.
        assert await lager.kundens_atkomstlogg(b) == []
        async with pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute("select set_config('app.tenant_id', $1, true)", b)
                assert await conn.fetch("select * from public.kundens_atkomstlogg($1::uuid, 100)", a) == []
            # Utan kund satt: ingenting.
            assert await conn.fetch("select * from public.kundens_atkomstlogg($1::uuid, 100)", a) == []
        # Webbrollen når inte kundens logg.
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await web.fetch("select * from public.kundens_atkomstlogg($1::uuid, 100)", a)
    finally:
        await pool.close()
        await web.close()
        await _stada(agare, [a, b], [admin, annan])
        await agare.close()


@pytest.mark.anyio
async def test_kundens_fraga_loggas_som_kund_och_gallringen_ar_sallsynt():
    """Granskningen av P10 2026-12-06: (2b) varje fråga mot den skyddade listan blir
    en rad i kanalen `kund` med åtgärden `fraga` och utan person, och kunden ser den
    som sin egen; (småsak) gallringen körs inte i varje anrop."""
    from app.storage.postgres import PostgresStorage

    agare = await _anslut(DSN)
    a, _ = await _kund(agare)
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    try:
        await agare.execute(
            "select public.logga_adminatkomst('kund', null, $1::uuid, 'POST', '/api/leads/uteslutning/finns')", a
        )
        rad = await agare.fetchrow(
            "select action, kanal, aktor, actor_user_id, entity_type, resurs from audit_logs where tenant_id = $1::uuid", a
        )
        assert dict(rad) == {"action": "fraga", "kanal": "kund", "aktor": "kund", "actor_user_id": None,
                             "entity_type": "uteslutning", "resurs": "/api/leads/uteslutning/finns"}
        logg = await PostgresStorage(pool).kundens_atkomstlogg(a)
        assert [(r["kanal"], r["atgard"], r["aktor"]) for r in logg] == [("kund", "fraga", "kund")]

        # En gammal rad överlever ett anrop när slumpen inte faller under en procent.
        await agare.execute(
            "insert into audit_logs (action, entity_type, metadata, tenant_id, kanal, aktor, resurs, created_at) "
            "values ('las', 'admin_api', '{}'::jsonb, $1::uuid, 'master', 'master-nyckel', '/gammal', now() - interval '400 days')", a
        )
        await agare.execute("select setseed(0.42)")
        forsta = await agare.fetchval("select random()")
        assert forsta >= 0.01
        await agare.execute("select setseed(0.42)")
        await agare.execute(
            "select public.logga_adminatkomst('kund', null, $1::uuid, 'POST', '/api/leads/uteslutning/finns')", a
        )
        assert await agare.fetchval("select count(*) from audit_logs where tenant_id = $1::uuid and resurs = '/gammal'", a) == 1
        kalla = await agare.fetchval("select prosrc from pg_proc where proname = 'logga_adminatkomst'")
        assert "random() < 0.01" in kalla
    finally:
        await pool.close()
        await _stada(agare, [a], [])
        await agare.close()
