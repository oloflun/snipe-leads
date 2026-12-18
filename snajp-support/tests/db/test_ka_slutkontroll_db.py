"""Mot en riktig Postgres, som approllen snajp_app: varvläget slutkontroll och slutkontrollens
utfall (migration 227, uppgift 8.1b).

* Läget skrivs och läses tillbaka, och slutkontrollens utfall (`slutkontroll`) går fram och tillbaka
  som samma objekt i Postgres och i minnet.
* Databasens villkor fäller ett utfall utanför de tre, ett utfall som inte är ett objekt och ett
  okänt läge, också förbi lagrets prövning.

Vägrar allt annat än en lokal databas utan spegelmarkör. Allt är påhittat och raderas efteråt av
ägarrollen.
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

STAMMER_INTE = {"utfall": "stammer_inte", "skal": "felet_syns", "sidfel": 0, "svarsfel": 0,
                "visar_vantat": "ja", "visar_faktiskt": "ja"}
STAMMER = {"utfall": "stammer", "skal": None, "sidfel": 0, "svarsfel": 0, "visar_vantat": "ja",
           "visar_faktiskt": "nej"}


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _agare() -> asyncpg.Connection:
    assert urlsplit(DSN).hostname in _LOKALA, "Testet körs bara mot en lokal databas."
    conn = await asyncpg.connect(DSN)
    assert not await conn.fetchval("select to_regclass('public.mirror_meta') is not null")
    return conn


def _falt() -> dict:
    return {
        "rapportor_user_id": str(uuid.uuid4()), "rapportor_namn": "Test Testsson",
        "kund_workspace_id": str(uuid.uuid4()), "kund_tenant_slug": "kund-test", "vy": "leads",
        "roll": "owner", "sida": "/dashboard/leads", "gjorde": "Prov", "hande": "Prov", "vantade": "Prov",
    }


async def _vagen(lager) -> tuple[list, str]:
    """Samma följd av anrop i båda lagren: ihopslagen till slutkontrollen, tillbaka, ett nytt varv
    som stämmer och går till kunden."""
    arende_id = (await lager.skapa_plattformsarende(_falt()))["id"]
    forsta = await lager.skapa_ka_varv(arende_id, varv=1, lage="merge")
    logg = []
    v = await lager.andra_ka_varv(forsta["id"], falt={"lage": "slutkontroll"}, kraver_lage=("merge",))
    logg.append((v["lage"], v["slutkontroll"]))
    v = await lager.andra_ka_varv(forsta["id"], falt={"lage": "nytt_varv", "slutkontroll": STAMMER_INTE},
                                  kraver_lage=("slutkontroll",))
    logg.append((v["lage"], v["slutkontroll"]))
    andra = await lager.skapa_ka_varv(arende_id, varv=2, lage="merge")
    await lager.andra_ka_varv(andra["id"], falt={"lage": "slutkontroll"}, kraver_lage=("merge",))
    v = await lager.andra_ka_varv(andra["id"], falt={"lage": "hos_kunden", "slutkontroll": STAMMER},
                                  kraver_lage=("slutkontroll",))
    logg.append((v["lage"], v["slutkontroll"]))
    logg.append(sorted((x["varv"], x["lage"], x["slutkontroll"]["utfall"])
                       for x in await lager.list_ka_varv(arende_ids=[arende_id])))
    return logg, arende_id


@pytest.mark.anyio
async def test_laget_och_slutkontrollens_utfall_som_i_minnet_och_databasens_villkor():
    from app.storage.memory import MemoryStorage
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    arende_id = None
    try:
        pg, arende_id = await _vagen(PostgresStorage(pool))
        minne, _ = await _vagen(MemoryStorage())
        assert pg == minne
        assert pg[0] == ("slutkontroll", None) and pg[1] == ("nytt_varv", STAMMER_INTE)
        assert pg[2] == ("hos_kunden", STAMMER)
        assert pg[3] == [(1, "nytt_varv", "stammer_inte"), (2, "hos_kunden", "stammer")]
        varv_id = await agare.fetchval("select id from ka_varv where arende_id = $1::uuid and varv = 1", arende_id)
        for sats in (
            "update ka_varv set slutkontroll = '{\"utfall\": \"kanske\"}'::jsonb where id = $1::uuid",
            "update ka_varv set slutkontroll = '[\"stammer\"]'::jsonb where id = $1::uuid",
            "update ka_varv set lage = 'slutkontrollen' where id = $1::uuid",
        ):
            with pytest.raises(asyncpg.exceptions.CheckViolationError):
                async with pool.acquire() as conn:
                    await conn.execute(sats, varv_id)
    finally:
        await pool.close()
        if arende_id:
            await agare.execute("delete from plattformsarenden where id = $1::uuid", arende_id)
        await agare.close()
