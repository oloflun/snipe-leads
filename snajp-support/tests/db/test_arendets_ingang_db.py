"""Mot en riktig Postgres, som approllen snajp_app: ärendets ingång (migration 221,
planen för den autonoma supportagenten uppgift 4.6).

* PostgresStorage sparar och läser ingången som minneslagret
  (tests/ka/test_ingang.py).
* Villkoret i 221 vägrar en ingång som inte stämmer med källan, också när
  lagringens egen kontroll går förbi.
* En rad utan ingång (skriven av kod före migrationen) läses med ingången ur källan.

Samma form som test_plattformsarenden_db.py. Vägrar allt annat än en lokal databas utan
spegelmarkör. Allt är syntetiskt och raderas efteråt av ägarrollen.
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


def _falt() -> dict:
    return {
        "rapportor_user_id": str(uuid.uuid4()),
        "rapportor_namn": "Test Testsson",
        "kund_workspace_id": str(uuid.uuid4()),
        "kund_tenant_slug": "kund-test",
        "vy": "leads",
        "roll": "agare",
        "besok_av_admin": False,
        "sida": "/leads",
        "gjorde": "Klickade på Spara",
        "hande": "Inget hände",
        "vantade": "Att det sparas",
        "bild": None,
    }


@pytest.mark.anyio
async def test_ingangen_sparas_lases_och_villkoret_haller_ihop_den_med_kallan():
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    ider: list[str] = []
    try:
        lager = PostgresStorage(pool)
        hjalp = await lager.skapa_plattformsarende(_falt())
        mejl = await lager.skapa_plattformsarende(_falt(), ingang="mejl")
        chatt = await lager.skapa_plattformsarende(_falt(), ingang="chatt")
        system = await lager.skapa_plattformsarende(_falt(), aktor="system", synlig_for_kund=False)
        ider = [a["id"] for a in (hjalp, mejl, chatt, system)]
        assert [a["ingang"] for a in (hjalp, mejl, chatt, system)] == ["hjalpruta", "mejl", "chatt", "system"]
        assert (await lager.hamta_plattformsarende(chatt["id"]))["ingang"] == "chatt"
        listan = {a["id"]: a["ingang"] for a in await lager.list_plattformsarenden(kalla="kund")}
        assert {i: listan[i] for i in ider[:3]} == {ider[0]: "hjalpruta", ider[1]: "mejl", ider[2]: "chatt"}

        with pytest.raises(ValueError):
            await lager.skapa_plattformsarende(_falt(), ingang="system")

        # Villkoret i 221 håller samma regel när lagringens kontroll går förbi.
        for kalla, ingang in (("kund", "system"), ("system", "chatt"), ("kund", "telefon")):
            with pytest.raises(asyncpg.exceptions.CheckViolationError):
                await agare.execute(
                    "update plattformsarenden set kalla = $2, ingang = $3 where id = $1::uuid",
                    hjalp["id"], kalla, ingang,
                )

        # En rad utan ingång läses med ingången ur källan.
        await agare.execute("update plattformsarenden set ingang = null where id = any($1::uuid[])",
                            [hjalp["id"], system["id"]])
        assert (await lager.hamta_plattformsarende(hjalp["id"]))["ingang"] == "hjalpruta"
        assert (await lager.hamta_plattformsarende(system["id"]))["ingang"] == "system"
    finally:
        await pool.close()
        if ider:
            await agare.execute("delete from plattformsarenden where id = any($1::uuid[])", ider)
        await agare.close()
