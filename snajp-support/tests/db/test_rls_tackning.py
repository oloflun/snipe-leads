"""Radnivåskyddets täckning mot en riktig Postgres (planen P10, steg 9):

* varje tabell i `public` med kolumnen `tenant_id` har radnivåskydd påslaget
  och minst en policy;
* approllen `snajp_app` med en kund satt ser noll rader ur en annan kunds
  prospekt, listor, listrader, summor, salt och supportåtkomst, och ingen rad
  med en annan kunds `tenant_id` i någon tabell den får läsa;
* en kundtabell som approllen läser utan kundfilter (en policy `using (true)`)
  står i `OPPNA_FOR_APPROLLEN` med skälet, och den allmänna kontrollen ovan
  hoppar bara över dem;
* undantaget i migration 029 (INV-SEC-016) gäller bara de åtta tabellerna i
  `app/storage/oskopat.py:TABELLER_029`: utan kund ser approllen den andra
  kundens prospekt, men aldrig listor, summor, salt eller supportåtkomst.

Körs i CI-jobbet `databastester` (.github/workflows/verify.yml). Vägrar allt
annat än en lokal databas utan spegelmarkör. Kunderna är syntetiska och raderas.
"""

from __future__ import annotations

import os
import uuid
from urllib.parse import urlsplit

import asyncpg
import pytest

from app.storage.oskopat import TABELLER_029

DSN = os.environ.get("GALLRING_TEST_DSN", "")
APP_DSN = os.environ.get("GALLRING_TEST_APP_DSN", "")
_LOKALA = {"localhost", "127.0.0.1", "::1"}

pytestmark = pytest.mark.skipif(
    not (DSN and APP_DSN),
    reason="Kräver GALLRING_TEST_DSN och GALLRING_TEST_APP_DSN mot en tom testdatabas.",
)

#: Tabellerna som planen räknar upp; var och en får en rad hos den andra kunden.
UPPRAKNADE = (
    "prospects",
    "lead_lists",
    "lead_list_items",
    "uteslutning_summor",
    "uteslutning_salt",
    "ss_supportatkomst",
)


#: Kundtabeller där approllen har en policy utan kundfilter (`using (true)`),
#: avsiktligt: plattformens egna loggar. En ny sådan policy på en kundtabell
#: fäller testet tills den skrivs in här med skälet.
OPPNA_FOR_APPROLLEN: dict[str, str] = {
    "platform_events": (
        "Plattformens notiscenter (026): bakgrundsjobben skriver och adminytan läser händelser "
        "över alla kunder. Ingen kundvänd väg läser tabellen."
    ),
    "ss_gallringslogg": "Gallringens logg (119): jobbet läser den över alla kunder. Bär antal, aldrig innehåll.",
    "ss_gallringspolicy": "Gallringens tider per kund (119): jobbet läser dem över alla kunder.",
}


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _anslut(dsn: str) -> asyncpg.Connection:
    assert urlsplit(dsn).hostname in _LOKALA, "Testet körs bara mot en lokal databas."
    conn = await asyncpg.connect(dsn)
    assert not await conn.fetchval("select to_regclass('public.mirror_meta') is not null")
    return conn


async def _kund(agare: asyncpg.Connection) -> str:
    tid = uuid.uuid4()
    await agare.execute("insert into ss_tenants (id, slug, name) values ($1, $2, 'Täckningstest')", tid, f"rls-{tid.hex[:12]}")
    return str(tid)


async def _kundtabeller(conn: asyncpg.Connection) -> list[str]:
    rader = await conn.fetch(
        """
        select c.relname
          from pg_class c
          join pg_namespace n on n.oid = c.relnamespace
          join pg_attribute a on a.attrelid = c.oid and a.attname = 'tenant_id' and not a.attisdropped
         where n.nspname = 'public' and c.relkind in ('r', 'p')
         order by c.relname
        """
    )
    return [r["relname"] for r in rader]


async def _fyll(agare: asyncpg.Connection, tid: str) -> None:
    """En rad per uppräknad tabell hos kunden `tid`."""
    await agare.execute("insert into prospects (tenant_id, company_name) values ($1::uuid, 'Andra kundens bolag AB')", tid)
    lista = await agare.fetchval(
        "insert into lead_lists (tenant_id, titel, icp, antal) values ($1::uuid, 'Andra kundens lista', '{}', 1) returning id",
        tid,
    )
    await agare.execute(
        "insert into lead_list_items (list_id, tenant_id, company_name) values ($1, $2::uuid, 'Andra kundens rad AB')",
        lista, tid,
    )
    skyddad = await agare.fetchval(
        "insert into lead_lists (tenant_id, titel, icp, antal, kalla, skyddad) values ($1::uuid, 'Kunder', '{}', 1, 'crm', true) returning id",
        tid,
    )
    await agare.execute(
        "insert into uteslutning_summor (tenant_id, list_id, summor) values ($1::uuid, $2, $3::text[])",
        tid, skyddad, ["ab" * 32],
    )
    await agare.execute("insert into uteslutning_salt (tenant_id, salt) values ($1::uuid, $2)", tid, "cd" * 32)
    await agare.execute(
        "insert into ss_supportatkomst (tenant_id, tillaten_till) values ($1::uuid, now() + interval '1 day')", tid
    )


async def _stada(agare: asyncpg.Connection, kunder: list[str]) -> None:
    for tid in kunder:
        await agare.execute("delete from prospects where tenant_id = $1::uuid", tid)
        await agare.execute("delete from lead_lists where tenant_id = $1::uuid", tid)
        await agare.execute("delete from ss_tenants where id = $1::uuid", tid)


@pytest.mark.anyio
async def test_varje_kundtabell_har_radnivaskydd_och_en_policy():
    agare = await _anslut(DSN)
    try:
        tabeller = await _kundtabeller(agare)
        assert len(tabeller) > 30, f"för få kundtabeller hittade: {tabeller}"
        assert set(UPPRAKNADE) <= set(tabeller)
        utan_skydd = [
            t for t in tabeller
            if not await agare.fetchval("select relrowsecurity from pg_class where oid = $1::regclass", f"public.{t}")
        ]
        assert not utan_skydd, f"Kundtabeller utan radnivåskydd: {utan_skydd}"
        utan_policy = [
            t for t in tabeller
            if not await agare.fetchval(
                "select count(*) from pg_policies where schemaname = 'public' and tablename = $1", t
            )
        ]
        assert not utan_policy, f"Kundtabeller utan policy: {utan_policy}"
        oppna = {
            r["tablename"]
            for r in await agare.fetch(
                """
                select tablename from pg_policies
                 where schemaname = 'public' and permissive = 'PERMISSIVE'
                   and cmd in ('SELECT', 'ALL') and coalesce(qual, 'true') = 'true'
                   and (roles && array['snajp_app', 'public']::name[])
                """
            )
        } & set(tabeller)
        nya = sorted(oppna - set(OPPNA_FOR_APPROLLEN))
        assert not nya, (
            f"Kundtabeller som approllen läser utan kundfilter: {nya}. "
            "Filtrera på app.tenant_id, eller skriv in tabellen i OPPNA_FOR_APPROLLEN med skälet."
        )
    finally:
        await agare.close()


@pytest.mark.anyio
async def test_approllen_ser_ingen_annan_kunds_rader():
    agare = await _anslut(DSN)
    a, b = await _kund(agare), await _kund(agare)
    app = await _anslut(APP_DSN)
    try:
        await _fyll(agare, b)
        for tabell in UPPRAKNADE:
            assert await agare.fetchval(f"select count(*) from public.{tabell} where tenant_id = $1::uuid", b) >= 1, tabell

        # Med kund A satt: ingenting ur B:s uppräknade tabeller, och ingen rad med
        # en annan kunds tenant_id i någon kundtabell approllen får läsa.
        lasbara = [
            t for t in await _kundtabeller(agare)
            if t not in OPPNA_FOR_APPROLLEN
            and await agare.fetchval("select has_table_privilege('snajp_app', $1, 'select')", f"public.{t}")
        ]
        async with app.transaction():
            await app.execute("select set_config('app.tenant_id', $1, true)", a)
            for tabell in UPPRAKNADE:
                assert await app.fetchval(
                    f"select count(*) from public.{tabell} where tenant_id = $1::uuid", b
                ) == 0, f"snajp_app med kund A ser kund B:s rader i {tabell}"
            lackor = []
            for tabell in lasbara:
                if await app.fetchval(f"select count(*) from public.{tabell} where tenant_id <> $1::uuid", a):
                    lackor.append(tabell)
            assert not lackor, f"snajp_app med kund A ser andra kunders rader i {lackor}"

        # Utan kund: undantaget i 029 öppnar bara sina åtta tabeller.
        async with app.transaction():
            await app.execute("select set_config('app.tenant_id', '', true)")
            assert "prospects" in TABELLER_029
            assert await app.fetchval("select count(*) from prospects where tenant_id = $1::uuid", b) == 1
            for tabell in (t for t in UPPRAKNADE if t not in TABELLER_029):
                assert await app.fetchval(
                    f"select count(*) from public.{tabell} where tenant_id = $1::uuid", b
                ) == 0, f"snajp_app utan kund ser kund B:s rader i {tabell}, som inte hör till undantaget i 029"
    finally:
        await app.close()
        await _stada(agare, [a, b])
        await agare.close()
