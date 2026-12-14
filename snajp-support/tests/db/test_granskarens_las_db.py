"""Mot en riktig Postgres, som approllen snajp_app: granskarens lås i lagringen (K1).

* Med granskarens märke satt nekar databasen själv varje skrivning: genom kundens omfång
  (`_scoped`), genom en anslutning direkt ur poolen utan omfång, och genom poolens genvägar.
  Läsningar går som vanligt.
* Anslutningen går tillbaka till poolen utan skyddet: kundens nästa skrivning på samma
  anslutning går igenom. Utan märket skriver lagret som förut.
* Sessionen dör direkt när ärendet stängs eller kunden stängs av, och en biljett som
  utfärdades före löses inte in efteråt. Postgres och minnet svarar lika.

Vägrar allt annat än en lokal databas utan spegelmarkör. Allt är påhittat och raderas
efteråt av ägarrollen.
"""

from __future__ import annotations

import hashlib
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

_STANG = {"typ": "status", "meddelande": None, "synlig_for_kund": False, "aktor": "plattformsadmin"}


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _agare() -> asyncpg.Connection:
    assert urlsplit(DSN).hostname in _LOKALA, "Testet körs bara mot en lokal databas."
    conn = await asyncpg.connect(DSN)
    assert not await conn.fetchval("select to_regclass('public.mirror_meta') is not null")
    return conn


def _summa(varde: str) -> str:
    return hashlib.sha256(varde.encode()).hexdigest()


def _falt(slug: str, arbetsyta: str) -> dict:
    return {
        "rapportor_user_id": str(uuid.uuid4()), "rapportor_namn": "Test Testsson", "kund_workspace_id": arbetsyta,
        "kund_tenant_slug": slug, "vy": "leads", "roll": "agare", "besok_av_admin": False, "sida": "/leads",
        "gjorde": "Klickade på Kör", "hande": "Inget hände", "vantade": "En körning", "bild": None,
    }


class _Markt:
    """Granskarens märke, som `deps._granskartenant` sätter det."""

    def __enter__(self):
        from app.granskare import session

        self._token = session.satt_endast_lasning(True)

    def __exit__(self, *a):
        from app.granskare import session

        session.nolla_endast_lasning(self._token)


@pytest.mark.anyio
async def test_databasen_nekar_varje_skrivning_med_granskarens_market():
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    tid = uuid.uuid4()
    slug = f"gl-{tid.hex[:12]}"
    await agare.execute("insert into ss_tenants (id, slug, name) values ($1, $2, 'Låstest')", tid, slug)
    # En enda anslutning: samma anslutning används under märket och efter det.
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    try:
        lager = PostgresStorage(pool)
        with _Markt():
            # Läsningar går.
            assert any(t["slug"] == slug for t in await lager.list_tenants())
            assert await lager.list_kb(str(tid)) == []
            # Genom kundens omfång.
            with pytest.raises(asyncpg.exceptions.ReadOnlySQLTransactionError):
                await lager.add_kb_article(str(tid), title="Nekad", content="Ska aldrig sparas.", category="ovrigt")
            # Utan omfång, genom en lagringsmetod som tar poolen direkt.
            with pytest.raises(asyncpg.exceptions.ReadOnlySQLTransactionError):
                await lager.set_tenant_active(str(tid), active=False)
            with pytest.raises(asyncpg.exceptions.ReadOnlySQLTransactionError):
                await lager.skapa_plattformsarende(_falt(slug, str(uuid.uuid4())))
            # En anslutning direkt ur lagringens pool, som CRM och konverteringen tar den.
            async with lager.pool.acquire() as conn:
                assert await conn.fetchval("show transaction_read_only") == "on"
                with pytest.raises(asyncpg.exceptions.ReadOnlySQLTransactionError):
                    await conn.execute("update ss_tenants set name = 'Nekad' where id = $1", tid)
                # Inte heller en uttrycklig transaktion tar sig förbi.
                with pytest.raises(asyncpg.exceptions.ReadOnlySQLTransactionError):
                    async with conn.transaction():
                        await conn.execute("update ss_tenants set name = 'Nekad' where id = $1", tid)
            # Poolens genvägar går genom samma anskaffning.
            with pytest.raises(asyncpg.exceptions.ReadOnlySQLTransactionError):
                await lager.pool.execute("update ss_tenants set name = 'Nekad' where id = $1", tid)

        # Ingenting skrevs.
        rad = await agare.fetchrow("select name, active from ss_tenants where id = $1", tid)
        assert (rad["name"], rad["active"]) == ("Låstest", True)
        assert await agare.fetchval("select count(*) from ss_knowledge_base where tenant_id = $1", tid) == 0
        assert await agare.fetchval(
            "select count(*) from plattformsarenden where kund_tenant_slug = $1", slug
        ) == 0

        # Samma anslutning, utan märket: kunden skriver som förut.
        async with lager.pool.acquire() as conn:
            assert await conn.fetchval("show transaction_read_only") == "off"
        await lager.add_kb_article(str(tid), title="Kundens", content="Kundens egen artikel.", category="ovrigt")
        assert [a["title"] for a in await lager.list_kb(str(tid))] == ["Kundens"]
    finally:
        await pool.close()
        await agare.execute("delete from ss_knowledge_base where tenant_id = $1", tid)
        await agare.execute("delete from ss_tenants where id = $1", tid)
        await agare.close()


async def _livsfoljd(lager, *, kund: str, slug: str, nu: datetime) -> list:
    """Sessionen och biljetten genom granskarens egen väg, medan ärendet stängs och
    öppnas och kunden stängs av och slås på."""
    from types import SimpleNamespace

    from app.granskare import session

    installning = SimpleNamespace(granskare_pa=True, hjalp_tenant_slug="snajp-hjalp")
    arbetsyta = str(uuid.uuid4())
    arende = await lager.skapa_plattformsarende(_falt(slug, arbetsyta))
    logg: list = []

    async def gaar(nyckel: str) -> bool:
        return await session.las_session(lager, nyckel, settings=installning, nu=nu) is not None

    biljett = await session.utfarda_biljett(lager, arende_id=arende["id"], arbetsyta=arbetsyta,
                                            settings=installning, nu=nu)
    inlost = await session.losa_in(lager, biljett, settings=installning, nu=nu)
    nyckel = inlost["session"]
    reserv = await session.utfarda_biljett(lager, arende_id=arende["id"], arbetsyta=arbetsyta,
                                           settings=installning, nu=nu)
    logg.append(await gaar(nyckel))
    # Ärendet stängs: sessionen dör, biljetten som väntar löses inte in, ingen ny utfärdas.
    await lager.andra_plattformsarende(arende["id"], status="stangd", handelse=_STANG)
    logg.append(await gaar(nyckel))
    logg.append(await session.losa_in(lager, reserv, settings=installning, nu=nu))
    try:
        await session.utfarda_biljett(lager, arende_id=arende["id"], arbetsyta=arbetsyta,
                                      settings=installning, nu=nu)
        logg.append("utfärdad")
    except session.BiljettNekad as fel:
        logg.append(fel.skal)
    # Öppnas igen: sessionen gäller igen så länge tiden räcker.
    await lager.andra_plattformsarende(arende["id"], status="undersoks", handelse=_STANG)
    logg.append(await gaar(nyckel))
    # Kunden stängs av: sessionen dör, och ingen biljett utfärdas.
    await lager.set_tenant_active(kund, active=False)
    logg.append(await gaar(nyckel))
    try:
        await session.utfarda_biljett(lager, arende_id=arende["id"], arbetsyta=arbetsyta,
                                      settings=installning, nu=nu)
        logg.append("utfärdad")
    except session.BiljettNekad as fel:
        logg.append(fel.skal)
    logg.append(await session.losa_in(lager, reserv, settings=installning, nu=nu))
    # Pausad räknas som avstängd.
    await lager.set_tenant_active(kund, active=True)
    logg.append(await gaar(nyckel))
    await lager.set_tenant_status(kund, status="pausad")
    logg.append(await gaar(nyckel))
    await lager.set_tenant_status(kund, status="aktiv")
    # Tiden gäller fortfarande: tio minuter efter utfärdandet är sessionen slut.
    logg.append(await session.las_session(lager, nyckel, settings=installning,
                                          nu=nu + timedelta(minutes=10)) is not None)
    return logg


@pytest.mark.anyio
async def test_sessionen_dor_nar_arendet_stangs_eller_kunden_stangs_av_och_lagren_svarar_lika():
    from app.storage.memory import MemoryStorage
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    tid = uuid.uuid4()
    slug = f"gs-{tid.hex[:12]}"
    await agare.execute("insert into ss_tenants (id, slug, name) values ($1, $2, 'Livstest')", tid, slug)
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    try:
        lager = PostgresStorage(pool)
        nu = datetime.now(timezone.utc)
        pg = await _livsfoljd(lager, kund=str(tid), slug=slug, nu=nu)

        minne = MemoryStorage()
        m_kund = str(uuid.uuid4())
        minne.tenants[m_kund] = {"id": m_kund, "slug": "gs-minne", "name": "Livstest", "active": True}
        i_minnet = await _livsfoljd(minne, kund=m_kund, slug="gs-minne", nu=nu)
        assert pg == i_minnet
        assert pg == [True, False, None, "arendet_stangt", True, False, "kunden_saknas", None, True, False, False]
    finally:
        await pool.close()
        await agare.execute("delete from audit_logs where tenant_id = $1", tid)
        await agare.execute("delete from plattformsarenden where kund_tenant_slug = $1", slug)
        await agare.execute("delete from ss_tenants where id = $1", tid)
        await agare.close()
