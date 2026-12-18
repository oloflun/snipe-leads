"""Granskningens svarspaket mot en riktig Postgres (migration 218, uppgift 3.4).

Samma följd mot Postgres och minneslagret, och lagren ska svara lika: ett paket sparas med
granskningen, den senaste granskningen avgör vilket paket som läses, raden bär aldrig paketet,
och ett paket i fel form eller för stort vägras av båda. Migrationens villkor prövas också
direkt i databasen. Alla värden är påhittade.
"""

from __future__ import annotations

import json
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

PAKET = {"version": 1, "adress": "/dashboard/bolag", "status": {"bred": 200},
         "svar": [{"vy": "bred", "metod": "GET", "url": "/api/snajp-support/crm/v1/companies?limit=&sort=-updated",
                   "typ": "fetch", "status": 200, "innehallstyp": "application/json",
                   "kropp": "{\"data\":[{\"name\":\"Exempel 1\"}],\"next_cursor\":null}"}]}


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _falt(slug: str) -> dict:
    return {
        "rapportor_user_id": str(uuid.uuid4()), "rapportor_namn": "Test Testsson",
        "kund_workspace_id": str(uuid.uuid4()), "kund_tenant_slug": slug, "vy": "leads", "roll": "agare",
        "besok_av_admin": False, "sida": "/dashboard/bolag", "gjorde": "Öppnade Bolag", "hande": "Listan var tom",
        "vantade": "Bolagen", "bild": None,
    }


async def _foljd(lager, ett: str, tva: str, nu: datetime) -> list:
    logg: list = []
    falt = dict(varv=None, utfall="rapport", skal=None, rapport={}, modell="modell-a", bild_bred=None,
                bild_telefon=None, bilder_gallras_at=nu + timedelta(days=30))
    # Inget paket förrän en granskning finns.
    logg.append(await lager.hamta_svarspaket(ett))
    rad = await lager.spara_granskning(arende_id=ett, svarspaket=PAKET, **falt)
    # Raden bär aldrig paketet: det läses för sig.
    logg.append(sorted(rad))
    logg.append(await lager.hamta_svarspaket(ett))
    logg.append([sorted(g) for g in await lager.list_granskningar(ett)])
    logg.append(sorted((await lager.senaste_granskningar([ett]))[ett]))
    # Den senaste granskningen avgör: utan paket är svaret None, också om en äldre bar ett.
    await lager.spara_granskning(arende_id=ett, **falt)
    logg.append(await lager.hamta_svarspaket(ett))
    andra = {**PAKET, "adress": "/dashboard/personer"}
    await lager.spara_granskning(arende_id=ett, svarspaket=andra, **falt)
    logg.append(await lager.hamta_svarspaket(ett))
    # Ett annat ärende har sitt eget, och ett id som inte är ett uuid ger None.
    logg.append(await lager.hamta_svarspaket(tva))
    logg.append(await lager.hamta_svarspaket("inte-ett-uuid"))
    logg.append(await lager.hamta_svarspaket(str(uuid.uuid4())))
    for fel in (["lista"], "text", {"svar": "x" * 4_000_001}):
        try:
            await lager.spara_granskning(arende_id=tva, svarspaket=fel, **falt)
            logg.append("släpptes")
        except ValueError:
            logg.append("vägrat")
    logg.append(await lager.hamta_svarspaket(tva))
    return logg


@pytest.mark.anyio
async def test_svarspaketet_sparas_och_lases_och_lagren_svarar_lika():
    from app.storage.memory import MemoryStorage
    from app.storage.postgres import PostgresStorage

    assert urlsplit(DSN).hostname in _LOKALA, "Testet körs bara mot en lokal databas."
    agare = await asyncpg.connect(DSN)
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    ider: list[str] = []
    try:
        assert not await agare.fetchval("select to_regclass('public.mirror_meta') is not null")
        lager = PostgresStorage(pool)
        nu = datetime.now(timezone.utc)
        for _ in range(2):
            ider.append((await lager.skapa_plattformsarende(_falt("kund-test")))["id"])
        pg = await _foljd(lager, ider[0], ider[1], nu)

        minne = MemoryStorage()
        m_ider = [(await minne.skapa_plattformsarende(_falt("kund-test")))["id"] for _ in range(2)]
        i_minnet = await _foljd(minne, m_ider[0], m_ider[1], nu)
        assert pg == i_minnet
        assert pg[0] is None and pg[2] == PAKET and pg[5] is None and pg[6]["adress"] == "/dashboard/personer"
        assert "svarspaket" not in pg[1] and pg[-4:-1] == ["vägrat", "vägrat", "vägrat"]

        # Migrationens villkor håller också utan lagrets kontroll.
        for varde in ("[1]", '"text"', json.dumps({"x": "y" * 4_000_001})):
            with pytest.raises(asyncpg.CheckViolationError):
                await agare.execute(
                    "update plattformsarende_granskningar set svarspaket = $1::jsonb where arende_id = $2::uuid",
                    varde, ider[0])
        # Kolumnen är bara backendens: webbens roll har ingen rätt på tabellen.
        if await agare.fetchval("select exists (select 1 from pg_roles where rolname = 'snajp_web')"):
            assert not await agare.fetchval(
                "select has_column_privilege('snajp_web', 'public.plattformsarende_granskningar', 'svarspaket', 'select')")
    finally:
        await pool.close()
        for arende_id in ider:
            await agare.execute("delete from plattformsarenden where id = $1::uuid", arende_id)
        await agare.close()
