"""Mot en riktig Postgres, som approllen snajp_app: kundens uppgifter i
utskicken (P1 Redo att skicka, migration 187 och rättningarna 2026-12-05).

* `spara_kunduppgifter`: fyra fält, namnet också på nycklarnas kopia, None rör
  inte och tom sträng nollställer. En annan kunds rad rörs aldrig.
* `fyll_policylank_om_tom`: sökningens skrivning sker bara när fältet är tomt,
  i samma sats, och märker länken som hittad på webbplatsen. När kunden eller
  plattformsadmin sparar länken är märkningen borta.
* `create_tenant` vid ett omtag: namnet följer arbetsytan tills kunden sparat
  sitt eget (`namn_fran_kund`), sedan står kundens namn kvar.
* Postgres och minnet svarar lika på samma följd av anrop.

Körs i CI-jobbet `databas` (.github/workflows/verify.yml), samma form som
test_avsandare_db.py. Vägrar allt annat än en lokal databas utan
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

HITTAD = "https://exempelbolaget.test/integritetspolicy"
KUNDENS = "https://exempelbolaget.test/var-egen-policy"


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _agare() -> asyncpg.Connection:
    assert urlsplit(DSN).hostname in _LOKALA, "Testet körs bara mot en lokal databas."
    conn = await asyncpg.connect(DSN)
    assert not await conn.fetchval("select to_regclass('public.mirror_meta') is not null")
    return conn


async def _stada(agare: asyncpg.Connection, sluggar: list[str]) -> None:
    kunder = [r["id"] for r in await agare.fetch("select id from ss_tenants where slug = any($1::text[])", sluggar)]
    await agare.execute("delete from ss_api_keys where tenant_id = any($1::uuid[])", kunder)
    await agare.execute("delete from ss_customer_details where tenant_id = any($1::uuid[])", kunder)
    await agare.execute("delete from ss_tenants where id = any($1::uuid[])", kunder)


def _syn(tenant: dict | None) -> tuple:
    t = tenant or {}
    return (t.get("name"), t.get("orgnr"), t.get("postal_address"), t.get("policy_url"), t.get("policy_url_kalla"),
            bool(t.get("namn_fran_kund")))


async def _foljd(lager, slug_a: str, slug_b: str) -> list:
    """Samma anrop mot båda lagren. Id:n byts mot sant/falskt."""
    logg: list = []
    a = (await lager.create_tenant(slug=slug_a, name="Kim Exempel workspace", kraver_avtal=False))["id"]
    b = (await lager.create_tenant(slug=slug_b, name="Ny kund", kraver_avtal=False))["id"]
    nyckel = f"snajp_live_{uuid.uuid4().hex}"
    await lager.create_api_key(a, tenant_name="Kim Exempel workspace", raw_key=nyckel)
    logg.append((_syn(await lager.get_tenant(a)), _syn(await lager.get_tenant(b))))

    # Ett omtag innan kunden sparat något: namnet följer arbetsytan.
    igen = await lager.create_tenant(slug=slug_a, name="Bolaget i Exempelstad", kraver_avtal=False)
    logg.append((igen["id"] == a, igen["name"]))

    # Kunden sparar sina fyra fält.
    logg.append(await lager.spara_kunduppgifter(
        a, foretagsnamn="  Exempelbolaget   AB ", orgnr="556824-9022",
        foretagsadress="Exempelgatan 1, 123 45 Exempelstad", policy_url=KUNDENS,
    ))
    logg.append((await lager.validate_api_key(nyckel))["tenant_name"])
    logg.append(_syn(await lager.get_tenant(b)))  # kund B orörd

    # Omtaget efteråt: kundens namn står kvar, och nyckelkopian likaså.
    efter = await lager.create_tenant(slug=slug_a, name="Kim Exempel workspace", kraver_avtal=False)
    logg.append((efter["id"] == a, efter["name"], _syn(await lager.get_tenant(a))))

    # None rör inte, tom sträng nollställer, tomt namn nekas.
    logg.append(await lager.spara_kunduppgifter(a, orgnr=""))
    logg.append(await lager.spara_kunduppgifter(a))
    for fel in ({"foretagsnamn": "   "},):
        try:
            await lager.spara_kunduppgifter(a, **fel)
            logg.append("släpptes")
        except ValueError:
            logg.append("vägrat")

    # Sökningens skrivning: bara ett tomt fält, och länken märks.
    logg.append(await lager.fyll_policylank_om_tom(a, HITTAD))  # kunden har en länk
    logg.append(_syn(await lager.get_tenant(a)))
    logg.append(await lager.fyll_policylank_om_tom(b, HITTAD))  # tomt hos B, ingen registerrad än
    logg.append(_syn(await lager.get_tenant(b)))
    logg.append(await lager.fyll_policylank_om_tom(b, KUNDENS))  # redan fylld
    logg.append(await lager.fyll_policylank_om_tom(b, "  "))
    # Ett annat fält sparas: märkningen står kvar.
    logg.append(await lager.spara_kunduppgifter(b, foretagsadress="Exempelvägen 2, 123 45 Exempelstad"))
    # Kunden sparar länken, oförändrad: då är den kundens.
    logg.append(await lager.spara_kunduppgifter(b, policy_url=HITTAD))
    # Nollställd, hittad igen, och sedan sparad av plattformsadmin.
    logg.append(await lager.spara_kunduppgifter(b, policy_url=""))
    logg.append(await lager.fyll_policylank_om_tom(b, HITTAD))
    logg.append(_syn(await lager.get_tenant(b)))
    admin = await lager.upsert_customer_details(b, {"policy_url": KUNDENS})
    logg.append((admin.get("policy_url"), admin.get("policy_url_kalla")))
    logg.append(_syn(await lager.get_tenant(b)))
    # B har aldrig sparat sitt namn: ett omtag byter det.
    logg.append((await lager.create_tenant(slug=slug_b, name="Bolag B AB", kraver_avtal=False))["name"])
    return logg


@pytest.mark.anyio
async def test_kunduppgifterna_skrivs_lika_i_postgres_och_i_minnet():
    from app.storage.memory import MemoryStorage
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    slug_a, slug_b = f"kupp-a-{uuid.uuid4().hex[:10]}", f"kupp-b-{uuid.uuid4().hex[:10]}"
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=2)
    try:
        pg = await _foljd(PostgresStorage(pool), slug_a, slug_b)
        i_minnet = await _foljd(MemoryStorage(), slug_a, slug_b)
        assert pg == i_minnet

        # Det viktigaste, utläst ur följden: kundens namn och länk står kvar.
        assert pg[5] == (True, "Exempelbolaget AB", ("Exempelbolaget AB", "556824-9022",
                                                      "Exempelgatan 1, 123 45 Exempelstad", KUNDENS, None, True))
        assert pg[9] is False and pg[11] is True

        # Kolumnerna själva, utan lagrets hjälp.
        rad = await agare.fetchrow(
            "select t.name, t.namn_fran_kund, d.policy_url, d.policy_url_kalla from ss_tenants t "
            "left join ss_customer_details d on d.tenant_id = t.id where t.slug = $1", slug_b,
        )
        assert (rad["name"], rad["namn_fran_kund"], rad["policy_url"], rad["policy_url_kalla"]) == (
            "Bolag B AB", False, KUNDENS, None,
        )
        # Märkningen tar bara det kända värdet.
        with pytest.raises(asyncpg.CheckViolationError):
            await agare.execute(
                "update ss_customer_details set policy_url_kalla = 'gissad' where tenant_id = "
                "(select id from ss_tenants where slug = $1)", slug_b,
            )
    finally:
        await pool.close()
        await _stada(agare, [slug_a, slug_b])
        await agare.close()
