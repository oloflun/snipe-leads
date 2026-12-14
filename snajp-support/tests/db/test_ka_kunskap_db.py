"""Mot en riktig Postgres, som approllen snajp_app: kunskapsfilens läge på den kodande agentens varv
(migration 222, planen 2026-12-13, uppgift 5.5).

* `andra_ka_kunskap` skriver bara kunskapsfilen, med villkoret på dess läge, och rör inte varvets
  updated_at: varvets tidsgränser och säkringen gäller rättningen.
* `list_ka_varv_med_kunskap` ger varven vars kunskapsfil står i ett av lägena.
* Postgres och minnet svarar lika på samma följd av anrop.
* Databasens villkor fäller ett okänt läge som skrivits förbi lagret.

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
        "kund_workspace_id": str(uuid.uuid4()), "kund_tenant_slug": "kund-test", "vy": "leads", "roll": "agare",
        "besok_av_admin": False, "sida": "/leads", "gjorde": "Klickade på Kör", "hande": "Inget hände",
        "vantade": "En körning", "bild": None,
    }


async def _foljd(lager, arende_id: str) -> list:
    """Samma anrop mot båda lagren. Varvets id och tider skiljer sig och lämnas ute."""
    logg: list = []
    v = await lager.skapa_ka_varv(arende_id, varv=1)
    logg.append(v["kunskap"])
    godkand = {"lage": "godkand", "sha256": "a" * 64, "brister": [], "arende": "F-TEST1", "varv": 1,
               "gren": "ka/F-TEST1-v1-kunskap"}
    skrivet = await lager.andra_ka_kunskap(v["id"], kunskap=godkand, kraver=(None, "falld", "godkand"))
    logg.append((skrivet["kunskap"], skrivet["updated_at"] == v["updated_at"], skrivet["lage"]))
    # Fel läge före skrivningen: ingenting skrivs.
    logg.append(await lager.andra_ka_kunskap(v["id"], kunskap={**godkand, "lage": "publiceras"}, kraver=(None,)))
    vantar = {**godkand, "lage": "vantar_manniska", "andringsbegaran": 31, "version": "k1"}
    logg.append((await lager.andra_ka_kunskap(v["id"], kunskap=vantar, kraver=("godkand",)))["kunskap"])
    logg.append([x["kunskap"]["lage"] for x in await lager.list_ka_varv_med_kunskap(lagen=("vantar_manniska",))
                 if str(x["arende_id"]) == str(arende_id)])
    logg.append([x for x in await lager.list_ka_varv_med_kunskap(lagen=("ihopslagen",))
                 if str(x["arende_id"]) == str(arende_id)])
    ihop = {**vantar, "lage": "ihopslagen", "ihopslagen_version": "k1", "ihopslagen_at": "2026-12-14T10:00:00+00:00"}
    logg.append((await lager.andra_ka_kunskap(v["id"], kunskap=ihop, kraver=("vantar_manniska",)))["kunskap"])
    # Ett okänt läge, ett okänt fält och varvets egen skrivväg för fältet vägras i lagret.
    for fel in ({"lage": "okant"}, {**ihop, "kundens_text": "x"}):
        try:
            await lager.andra_ka_kunskap(v["id"], kunskap=fel)
            logg.append("släpptes")
        except ValueError:
            logg.append("vägrat")
    try:
        await lager.andra_ka_varv(v["id"], falt={"kunskap": ihop})
        logg.append("släpptes")
    except ValueError:
        logg.append("vägrat")
    # Kunskapsfilen tas bort; ett varv som inte finns och ett id som inte är ett uuid ger None.
    logg.append((await lager.andra_ka_kunskap(v["id"], kunskap=None))["kunskap"])
    logg.append(await lager.andra_ka_kunskap(str(uuid.uuid4()), kunskap=None))
    logg.append(await lager.andra_ka_kunskap("inte-ett-uuid", kunskap=None))
    return logg


@pytest.mark.anyio
async def test_kunskapsfilen_skrivs_for_sig_och_lagren_svarar_lika():
    from app.storage.memory import MemoryStorage
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    arende_id = None
    try:
        lager = PostgresStorage(pool)
        arende_id = (await lager.skapa_plattformsarende(_falt()))["id"]
        pg = await _foljd(lager, arende_id)
        minne = MemoryStorage()
        i_minnet = await _foljd(minne, (await minne.skapa_plattformsarende(_falt()))["id"])
        assert pg == i_minnet
        assert pg[1] == (pg[1][0], True, "underlag") and pg[1][0]["lage"] == "godkand"
        assert pg[2] is None and pg[4] == ["vantar_manniska"] and pg[5] == []
        assert pg[6]["ihopslagen_version"] == "k1" and pg[7:10] == ["vägrat", "vägrat", "vägrat"]
        assert pg[10] is None and pg[11] is None and pg[12] is None
        # Kunskapsfilen null i databasen, inte jsonb-värdet null.
        assert await agare.fetchval("select kunskap is null from ka_varv where arende_id = $1::uuid", arende_id)
        # Databasens villkor: ett okänt läge, skrivet förbi lagret, fälls.
        with pytest.raises(asyncpg.CheckViolationError):
            await agare.execute("update ka_varv set kunskap = '{\"lage\": \"okant\"}'::jsonb where arende_id = $1::uuid",
                                arende_id)
        with pytest.raises(asyncpg.CheckViolationError):
            await agare.execute("update ka_varv set kunskap = '[1]'::jsonb where arende_id = $1::uuid", arende_id)
    finally:
        await pool.close()
        if arende_id:
            await agare.execute("delete from plattformsarenden where id = $1::uuid", arende_id)
        await agare.close()
