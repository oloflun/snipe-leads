"""Mot en riktig Postgres: den låsta bedömningen på varvet (migration 224, uppgift 6.2).

* Lagringen: bedömningen sparas när varvet skapas eller skrivs första gången, och ett försök
  att skriva över den (ett annat värde, null eller samma värde igen) nekas med
  `BedomningenArLast`. Ingenting i den nekade skrivningen når raden. Postgres och minnet
  svarar lika på samma följd av anrop.
* Databasen: utlösaren nekar en skrivning förbi lagringen, som approllen och som ägarrollen,
  med felkoden restrict_violation och villkorsnamnet ka_varv_bedomning_last. Den första
  bedömningen och varvets övriga kolumner skrivs som förut, och raden raderas som förut.
* Migrationen kördes flera gånger (kedjan och byggets migrationer två gånger till): utlösaren
  finns en gång.

Vägrar allt annat än en lokal databas utan spegelmarkör. Allt är påhittat och raderas
efteråt av ägarrollen.
"""

from __future__ import annotations

import json
import os
import uuid
from urllib.parse import urlsplit

import asyncpg
import pytest

from app.storage.base import BedomningenArLast

DSN = os.environ.get("GALLRING_TEST_DSN", "")
APP_DSN = os.environ.get("GALLRING_TEST_APP_DSN", "")
_LOKALA = {"localhost", "127.0.0.1", "::1"}

pytestmark = pytest.mark.skipif(
    not (DSN and APP_DSN),
    reason="Kräver GALLRING_TEST_DSN och GALLRING_TEST_APP_DSN mot en tom testdatabas.",
)

BEDOMNING = {"spar": ["rattning"], "skal": None, "manniska": False, "delas_av": 1,
             "lage": {"las": {"LEADS_AUTOPILOT": "av"}}}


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
        "roll": "agare", "besok_av_admin": False, "sida": "/leads", "gjorde": "Klickade på Kör",
        "hande": "Inget hände", "vantade": "En körning", "bild": None,
    }


def _ren(rad: dict | None) -> dict | None:
    if rad is None:
        return None
    return {k: rad[k] for k in ("varv", "lage", "forsok", "bedomning")}


async def _foljd(lager, ett: str, tva: str) -> list:
    """Samma anrop mot båda lagren. `ett` och `tva` är två ärenden som finns."""
    logg: list = []

    async def forsok(varv_id: str, falt: dict, kraver_lage=None):
        try:
            logg.append(_ren(await lager.andra_ka_varv(varv_id, falt=falt, kraver_lage=kraver_lage)))
        except BedomningenArLast:
            logg.append("låst")

    # Bedömningen sparad när varvet skapas.
    forsta = await lager.skapa_ka_varv(ett, varv=1, bedomning=BEDOMNING)
    logg.append(_ren(forsta))
    for annan in ({**BEDOMNING, "skal": "spar_miljo"}, None, dict(BEDOMNING)):
        await forsok(forsta["id"], {"bedomning": annan, "forsok": 7})
    # Övriga fält skrivs som förut; ett villkor på läget som inte håller ger None, inte ett nekande.
    await forsok(forsta["id"], {"forsok": 2, "lage": "kodar"}, ("underlag",))
    await forsok(forsta["id"], {"bedomning": None}, ("grind",))

    # Bedömningen skriven första gången på ett varv som saknade en, sedan låst.
    andra = await lager.skapa_ka_varv(tva, varv=1)
    logg.append(_ren(andra))
    await forsok(andra["id"], {"bedomning": None, "forsok": 1})
    await forsok(andra["id"], {"bedomning": BEDOMNING, "lage": "eskalerad"}, ("underlag",))
    await forsok(andra["id"], {"bedomning": {"spar": ["miljo"]}})
    logg.append([_ren(v) for v in await lager.list_ka_varv(arende_ids=[ett])]
                + [_ren(v) for v in await lager.list_ka_varv(arende_ids=[tva])])
    return logg


@pytest.mark.anyio
async def test_lagringen_nekar_en_overskrivning_och_lagren_svarar_lika():
    from app.storage.memory import MemoryStorage
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    ider: list[str] = []
    try:
        lager = PostgresStorage(pool)
        for _ in range(2):
            ider.append((await lager.skapa_plattformsarende(_falt()))["id"])
        pg = await _foljd(lager, ider[0], ider[1])

        minne = MemoryStorage()
        m_ider = [(await minne.skapa_plattformsarende(_falt()))["id"] for _ in range(2)]
        assert pg == await _foljd(minne, m_ider[0], m_ider[1])

        assert pg[0]["bedomning"] == BEDOMNING
        assert pg[1:4] == ["låst", "låst", "låst"]
        assert pg[4]["forsok"] == 2 and pg[4]["bedomning"] == BEDOMNING and pg[5] is None
        assert pg[7]["bedomning"] is None and pg[8]["bedomning"] == BEDOMNING and pg[9] == "låst"
        # I databasen står de första bedömningarna kvar, och inget av de nekade försökens fält.
        rader = await agare.fetch(
            "select bedomning, forsok from ka_varv where arende_id = any($1::uuid[])", ider)
        assert len(rader) == 2
        for rad in rader:
            assert json.loads(rad["bedomning"]) == BEDOMNING and rad["forsok"] in (1, 2)
    finally:
        await pool.close()
        for arende_id in ider:
            await agare.execute("delete from plattformsarenden where id = $1::uuid", arende_id)
        await agare.close()


@pytest.mark.anyio
async def test_databasen_nekar_en_skrivning_forbi_lagringen_for_varje_roll():
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    arende_id = None
    try:
        lager = PostgresStorage(pool)
        arende_id = (await lager.skapa_plattformsarende(_falt()))["id"]
        varv = await lager.skapa_ka_varv(arende_id, varv=1)

        async with pool.acquire() as app:
            # Den första bedömningen skrivs, också direkt i databasen.
            assert await app.execute(
                "update ka_varv set bedomning = $2::jsonb where id = $1::uuid", varv["id"], '{"spar": ["rattning"]}'
            ) == "UPDATE 1"
            for varde in ('{"spar": ["miljo"]}', '{"spar": ["rattning"]}', None):
                with pytest.raises(asyncpg.exceptions.RestrictViolationError) as fel:
                    await app.execute(
                        "update ka_varv set bedomning = $2::jsonb where id = $1::uuid", varv["id"], varde)
                assert fel.value.constraint_name == "ka_varv_bedomning_last"
            # Samma kolumn ändrad i jsonb på plats: också en skrivning av kolumnen.
            with pytest.raises(asyncpg.exceptions.RestrictViolationError):
                await app.execute(
                    "update ka_varv set bedomning = bedomning || '{\"skal\": \"x\"}'::jsonb where id = $1::uuid",
                    varv["id"])
            # Varvets övriga kolumner skrivs som förut.
            assert await app.execute(
                "update ka_varv set forsok = 4, lage = 'kodar' where id = $1::uuid", varv["id"]) == "UPDATE 1"

        # Ägarrollen nekas lika.
        with pytest.raises(asyncpg.exceptions.RestrictViolationError) as fel:
            await agare.execute("update ka_varv set bedomning = null where id = $1::uuid", uuid.UUID(varv["id"]))
        assert fel.value.constraint_name == "ka_varv_bedomning_last"

        [kvar] = await lager.list_ka_varv(arende_ids=[arende_id])
        assert kvar["bedomning"] == {"spar": ["rattning"]} and kvar["forsok"] == 4 and kvar["lage"] == "kodar"

        # Raden raderas som förut när ärendet raderas.
        await agare.execute("delete from plattformsarenden where id = $1::uuid", arende_id)
        assert await agare.fetchval("select count(*) from ka_varv where id = $1::uuid", varv["id"]) == 0
        arende_id = None
    finally:
        await pool.close()
        if arende_id:
            await agare.execute("delete from plattformsarenden where id = $1::uuid", arende_id)
        await agare.close()


@pytest.mark.anyio
async def test_utlosaren_finns_en_gang_efter_att_migrationen_korts_flera_ganger():
    agare = await _agare()
    try:
        rader = await agare.fetch(
            """
            select t.tgname, pg_get_triggerdef(t.oid) as def
              from pg_trigger t
             where t.tgrelid = 'public.ka_varv'::regclass and not t.tgisinternal
               and t.tgname = 'ka_varv_bedomning_last'
            """
        )
        assert len(rader) == 1
        definition = rader[0]["def"].lower()
        assert "before update of bedomning" in definition and "for each row" in definition
        # Approllen kan inte anropa funktionen direkt (rättigheterna är återkallade från public).
        assert not await agare.fetchval(
            "select has_function_privilege('snajp_app', 'public.ka_varv_bedomning_last()', 'execute')")
    finally:
        await agare.close()
