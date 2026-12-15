"""Mot en riktig Postgres, som approllen snajp_app: varvlägena vantar_main och kontroll_main och
kontrollens utfall (migration 226, uppgift 8.2b).

* Lägena skrivs och läses tillbaka, och kontrollens utfall (`main_kontroll`) går fram och tillbaka
  som samma objekt i Postgres och i minnet.
* Databasens villkor fäller ett utfall utan `ja` eller `nej`, och ett okänt läge, också förbi
  lagrets prövning.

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

UTFALL = {"driftsatt": True, "sett": False, "las": True, "andra_kunder": True, "svaret": True, "kunskapen": True,
          "delas_av": 1, "utfall": "nej"}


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
    """Samma följd av anrop i båda lagren: kundens ja, merge mot main, kontrollen som inte höll."""
    arende_id = (await lager.skapa_plattformsarende(_falt()))["id"]
    varv = await lager.skapa_ka_varv(arende_id, varv=1, lage="hos_kunden")
    logg = []
    v = await lager.andra_ka_varv(varv["id"], falt={"lage": "vantar_main"}, kraver_lage=("hos_kunden",))
    logg.append((v["lage"], v["main_kontroll"]))
    v = await lager.andra_ka_varv(varv["id"], falt={"main_andringsbegaran": 512}, kraver_lage=("vantar_main",))
    v = await lager.andra_ka_varv(varv["id"], falt={"lage": "kontroll_main"}, kraver_lage=("vantar_main",))
    logg.append((v["lage"], v["main_andringsbegaran"]))
    v = await lager.andra_ka_varv(varv["id"], falt={"lage": "eskalerad", "eskalering": "kontroll_main_foll",
                                                   "main_kontroll": UTFALL}, kraver_lage=("kontroll_main",))
    logg.append((v["lage"], v["eskalering"], v["main_kontroll"]))
    logg.append([x["main_kontroll"] for x in await lager.list_ka_varv(arende_ids=[arende_id])])
    return logg, arende_id


@pytest.mark.anyio
async def test_lagena_och_kontrollens_utfall_som_i_minnet_och_databasens_villkor():
    from app.storage.memory import MemoryStorage
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    arende_id = None
    try:
        pg, arende_id = await _vagen(PostgresStorage(pool))
        minne, _ = await _vagen(MemoryStorage())
        assert pg == minne
        assert pg[0] == ("vantar_main", None) and pg[1] == ("kontroll_main", 512)
        assert pg[2] == ("eskalerad", "kontroll_main_foll", UTFALL) and pg[3] == [UTFALL]
        varv_id = await agare.fetchval("select id from ka_varv where arende_id = $1::uuid", arende_id)
        for sats in (
            "update ka_varv set main_kontroll = '{\"utfall\": \"kanske\"}'::jsonb where id = $1::uuid",
            "update ka_varv set main_kontroll = '[\"ja\"]'::jsonb where id = $1::uuid",
            "update ka_varv set lage = 'kontroll_i_main' where id = $1::uuid",
        ):
            with pytest.raises(asyncpg.exceptions.CheckViolationError):
                async with pool.acquire() as conn:
                    await conn.execute(sats, varv_id)
    finally:
        await pool.close()
        if arende_id:
            await agare.execute("delete from plattformsarenden where id = $1::uuid", arende_id)
        await agare.close()
