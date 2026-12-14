"""`anvandare_for_adress` mot en riktig Postgres (planen, uppgift 4.2), som
approllen snajp_app:

* en registrerad adress ger användaren, arbetsytan och kunden, utan skillnad
  på stora och små bokstäver;
* en adress som liknar en registrerad ger inget, och jokertecken matchar
  ingenting;
* en adress som finns hos två kunder ger inget (registrets unikhet gäller
  lower(email), så den andra raden skiljer sig bara med ett mellanslag, vilket
  jämförelsen inte gör skillnad på);
* en arbetsyta som inte pekar på någon kund ger inget.

Körs i CI-jobbet för databasproven (.github/workflows/verify.yml), samma form
som test_supportatkomst_db.py. Vägrar allt annat än en lokal databas utan
spegelmarkör. Allt är påhittat och raderas efteråt av ägarrollen.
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


async def _anslut(dsn: str) -> asyncpg.Connection:
    assert urlsplit(dsn).hostname in _LOKALA, "Testet körs bara mot en lokal databas."
    conn = await asyncpg.connect(dsn)
    assert not await conn.fetchval("select to_regclass('public.mirror_meta') is not null")
    return conn


async def _kund(agare: asyncpg.Connection) -> str:
    tid = uuid.uuid4()
    await agare.execute(
        "insert into ss_tenants (id, slug, name) values ($1, $2, 'Adresstest')", tid, f"adr-{tid.hex[:12]}"
    )
    return str(tid)


async def _anvandare(agare: asyncpg.Connection, adress: str, kund: str | None) -> tuple[uuid.UUID, str]:
    """En användare med egen arbetsyta (registreringens utlösare skapar
    profilen och arbetsytan), kopplad till kunden."""
    uid = await agare.fetchval("insert into auth.users (email) values ($1) returning id", adress)
    yta = await agare.fetchval("select workspace_id::text from public.profiles where id = $1", uid)
    assert yta, "Registreringens utlösare skapade ingen arbetsyta."
    await agare.execute("update public.workspaces set ss_tenant_id = $2::uuid where id = $1::uuid", yta, kund)
    return uid, yta


async def _stada(agare: asyncpg.Connection, konton: list[uuid.UUID], kunder: list[str]) -> None:
    for uid in konton:
        ws = await agare.fetchval("select workspace_id from public.profiles where id = $1", uid)
        await agare.execute("delete from public.profiles where id = $1", uid)
        await agare.execute("delete from auth.users where id = $1", uid)
        if ws:
            await agare.execute("delete from public.workspaces where id = $1", ws)
    for tid in kunder:
        await agare.execute("delete from ss_tenants where id = $1::uuid", tid)


@pytest.mark.anyio
async def test_anvandare_for_adress_mot_postgres():
    from app.storage.postgres import PostgresStorage

    agare = await _anslut(DSN)
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    konton: list[uuid.UUID] = []
    kunder: list[str] = []
    try:
        lager = PostgresStorage(pool)
        a, b = await _kund(agare), await _kund(agare)
        kunder += [a, b]
        stam = uuid.uuid4().hex[:10]
        kim = f"Kim.{stam}@Exempelbolaget.test"
        kim_id, kim_yta = await _anvandare(agare, kim, a)
        konton.append(kim_id)

        svar = await lager.anvandare_for_adress(f"  kim.{stam}@exempelbolaget.TEST ")
        assert svar is not None
        assert (svar["user_id"], svar["workspace_id"], svar["tenant_id"], svar["email"]) == (
            str(kim_id), kim_yta, a, kim
        )

        for liknande in (
            f"kim.{stam}@exempelbolaget.tes",
            f"kim.{stam}@exempelbolaget.test.example",
            f"kim.{stam}+x@exempelbolaget.test",
            f"%{stam}@exempelbolaget.test",
            f"kim.{stam}@%",
            f"_im.{stam}@exempelbolaget.test",
        ):
            assert await lager.anvandare_for_adress(liknande) is None, liknande

        # Ingen kund bakom arbetsytan: inget.
        utan = f"utan.{stam}@exempelbolaget.test"
        utan_id, _ = await _anvandare(agare, utan, None)
        konton.append(utan_id)
        assert await lager.anvandare_for_adress(utan) is None

        # Samma adress hos en andra kund: inget, för någon av dem.
        tvilling_id, _ = await _anvandare(agare, f" {kim} ", b)
        konton.append(tvilling_id)
        assert await lager.anvandare_for_adress(kim) is None
    finally:
        await _stada(agare, konton, kunder)
        await pool.close()
        await agare.close()
