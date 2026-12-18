"""Mot en riktig Postgres: protokollet när en människa tar över (migration 225, uppgift 6.3).

* Lagringen: samma följd av anrop ger samma protokoll i Postgres och i minnet. Utlösaren i
  databasen och `ka.lardomar.agentens_del` räknar alltså fram samma sak.
* Av sig självt: ett varv som når ett lärdomsläge får sitt protokoll också när skrivningen går
  förbi lagringen, som approllen och som ägarrollen, och aldrig två.
* Inga kundord: villkoren nekar en text med mellanslag i protokollets fält, en okänd punkt eller
  ett okänt värde i skillnaden och en okänd åtgärd. En bedömning med fri text fäller aldrig
  varvets skrivning: protokollet skrivs utan agentens del och märks bortrensat.
* Radskyddet: bara backendens roll utan kundkontext, ingen radering, ingen rätt för webben.
  Gallringen: protokollet följer med när ärendet raderas.
* Migrationen kördes flera gånger (kedjan och byggets migrationer två gånger till): utlösaren
  finns en gång.

Vägrar allt annat än en lokal databas utan spegelmarkör. Allt är påhittat och raderas
efteråt av ägarrollen.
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

BEDOMNING = {"spar": ["rattning"], "skal": None, "manniska": False, "delas_av": 1, "systemarende": "F-0007",
             "lage": {"las": {"LEADS_AUTOPILOT": "av"}}}
SHA = "b" * 64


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


def _ren(rader: list[dict], ider: list[str]) -> list[dict]:
    """Protokollen utan id och tider, med ärendet som sin plats i följden."""
    ut = []
    for p in rader:
        rad = {k: v for k, v in p.items() if k not in ("id", "arende_id", "varv_id", "nummer", "created_at", "updated_at")}
        rad["arende"] = ider.index(p["arende_id"])
        ut.append(rad)
    return sorted(ut, key=lambda r: (r["arende"], r["varv"]))


async def _foljd(lager, ider: list[str]) -> list:
    """Samma anrop mot båda lagren. `ider` är sex ärenden som finns."""
    logg: list = []
    # Granskartaket efter en ändring: bedömningen och lösningen.
    v = await lager.skapa_ka_varv(ider[0], varv=1, bedomning=BEDOMNING)
    await lager.andra_ka_varv(v["id"], falt={
        "lage": "eskalerad", "eskalering": "granskartaket", "andring_sha256": SHA, "kostnad_ore": 120,
        "granskarvarv": 2, "andringsbegaran": 41,
        "grind_utslag": {"godkand": True, "vyer": ["oversikt", "Inte en vy", 5], "profil": "granssnitt",
                         "brister": [{"regel": "kundord", "var": "Knappen Spara"}]},
        "granskare_utslag": {"beslut": "nej", "skal": ["bilder_saknas", "fri text"]},
    })
    # Fler skrivningar på varvet: inget nytt protokoll.
    await lager.andra_ka_varv(v["id"], falt={"kostnad_ore": 130})
    # Ett varv som skapas stoppat, och ett skuggat varv vars utfall skrivs efter läget.
    await lager.skapa_ka_varv(ider[1], varv=1, lage="stoppad")
    s = await lager.skapa_ka_varv(ider[2], varv=1, lage="skuggad", skugga=True)
    await lager.andra_ka_varv(s["id"], falt={"skuggans_utfall": {"utfall": "kontrollfraga"}})
    # Ett varv som når kunden och avslutas av henne: inget protokoll.
    k = await lager.skapa_ka_varv(ider[3], varv=1)
    await lager.andra_ka_varv(k["id"], falt={"lage": "lost", "andring_sha256": SHA})
    # En bedömning med fri text: protokollet skrivs ändå, utan agentens del.
    f = await lager.skapa_ka_varv(ider[4], varv=1, bedomning={"spar": ["miljo"], "skal": "Kunden skrev så här"})
    await lager.andra_ka_varv(f["id"], falt={"lage": "eskalerad", "eskalering": "Inte en kod"})
    # Återställningen som slogs ihop.
    a = await lager.skapa_ka_varv(ider[5], varv=2, slag="aterstallning", lage="publiceras")
    await lager.andra_ka_varv(a["id"], falt={"lage": "aterstalld", "eskalering": "aterstalld"})

    protokollen = await lager.list_ka_lardomar(arende_ids=ider)
    logg.append(_ren(protokollen, ider))
    # Människans del.
    forsta = next(p for p in protokollen if p["arende_id"] == ider[0])
    ny = await lager.andra_ka_lardom(forsta["id"], falt={
        "manniskans_vag": {"commits": ["0123456789abcdef0123456789abcdef01234567"],
                           "filer": ["app/epost/signatur/[id]/route.ts"], "gjordes": "rattning", "minuter": 25},
        "skillnad": {"diagnosen": "annan", "svaret": "samma"}, "atgard": "prov_i_facit"})
    logg.append(_ren([ny], ider))
    try:
        await lager.andra_ka_lardom(forsta["id"], falt={"atgard": "skriv en artikel"})
    except ValueError:
        logg.append("nekad")
    logg.append(await lager.andra_ka_lardom(str(uuid.uuid4()), falt={"atgard": None}))
    # Agentens del följer varvet, människans del står kvar.
    await lager.andra_ka_varv(v["id"], falt={"forsok": 1})
    logg.append(_ren(await lager.list_ka_lardomar(arende_ids=[ider[0]]), ider))
    logg.append(len(await lager.list_ka_lardomar(arende_ids=ider, sedan=datetime.now(timezone.utc) - timedelta(hours=1))))
    logg.append(await lager.list_ka_lardomar(arende_ids=ider, sedan=datetime.now(timezone.utc) + timedelta(days=1)))
    return logg


@pytest.mark.anyio
async def test_samma_foljd_ger_samma_protokoll_i_postgres_och_i_minnet():
    from app.ka import lardomar
    from app.storage.memory import MemoryStorage
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    ider: list[str] = []
    try:
        lager = PostgresStorage(pool)
        for _ in range(6):
            ider.append((await lager.skapa_plattformsarende(_falt()))["id"])
        pg = await _foljd(lager, ider)

        minne = MemoryStorage()
        m_ider = [(await minne.skapa_plattformsarende(_falt()))["id"] for _ in range(6)]
        assert pg == await _foljd(minne, m_ider)

        forsta = pg[0]
        assert [(p["arende"], p["slutlage"], p["skal"]) for p in forsta] == [
            (0, "eskalerad", "granskartaket"), (1, "stoppad", "stoppad"), (2, "skuggad", "skuggad"),
            (4, "eskalerad", "eskalerad"), (5, "aterstalld", "aterstalld")]
        assert forsta[0]["losning"] == {
            "andring_sha256": SHA, "profil": "granssnitt", "vyer": ["oversikt"], "grind_godkand": True,
            "granskaren": "nej", "granskarens_skal": ["bilder_saknas"], "andringsbegaran": 41, "granskarvarv": 2,
            "forsok": 0, "kostnad_ore": 130}
        assert forsta[0]["bedomning"] == BEDOMNING and forsta[2]["skugga"] is True
        assert forsta[2]["losning"]["skuggans_utfall"] == {"utfall": "kontrollfraga"}
        assert (forsta[3]["bedomning"], forsta[3]["losning"], forsta[3]["bortrensat"]) == (None, None, True)
        assert pg[2] == "nekad" and pg[3] is None
        assert pg[4][0]["losning"]["forsok"] == 1 and pg[4][0]["atgard"] == "prov_i_facit"
        assert pg[5] == 5 and pg[6] == []
        for p in forsta:
            assert lardomar.bara_tillatet(p["bedomning"]) and lardomar.bara_tillatet(p["losning"])
        # Kundens ord står ingenstans i tabellen.
        text = json.dumps([dict(r) for r in await agare.fetch(
            "select * from ka_lardomar where arende_id = any($1::uuid[])", ider)], default=str)
        for ord_ in ("Klickade", "Inget hände", "En körning", "Testsson", "Knappen Spara", "Kunden skrev"):
            assert ord_ not in text
    finally:
        await pool.close()
        for arende_id in ider:
            await agare.execute("delete from plattformsarenden where id = $1::uuid", arende_id)
        await agare.close()


@pytest.mark.anyio
async def test_utlosaren_skriver_protokollet_for_en_skrivning_forbi_lagringen():
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    ider: list[str] = []
    try:
        lager = PostgresStorage(pool)
        for _ in range(2):
            ider.append((await lager.skapa_plattformsarende(_falt()))["id"])
        v = await lager.skapa_ka_varv(ider[0], varv=1)
        async with pool.acquire() as app:
            assert await app.execute(
                "update ka_varv set lage = 'kodar' where id = $1::uuid", v["id"]) == "UPDATE 1"
            assert await app.fetchval("select count(*) from ka_lardomar where varv_id = $1::uuid", v["id"]) == 0
            await app.execute(
                "update ka_varv set lage = 'eskalerad', eskalering = 'tidsgransen' where id = $1::uuid", v["id"])
            await app.execute("update ka_varv set kostnad_ore = 15000 where id = $1::uuid", v["id"])
        # Ägarrollen: ett varv som skapas stoppat.
        await agare.execute(
            "insert into ka_varv (arende_id, varv, lage) values ($1::uuid, 1, 'stoppad')", uuid.UUID(ider[1]))
        rader = await agare.fetch(
            "select arende_id::text, slutlage, skal, bedomning, losning from ka_lardomar "
            "where arende_id = any($1::uuid[]) order by slutlage", ider)
        assert [(r["arende_id"], r["slutlage"], r["skal"]) for r in rader] == [
            (ider[0], "eskalerad", "tidsgransen"), (ider[1], "stoppad", "stoppad")]
        assert all(r["bedomning"] is None and r["losning"] is None for r in rader)
    finally:
        await pool.close()
        for arende_id in ider:
            await agare.execute("delete from plattformsarenden where id = $1::uuid", arende_id)
        await agare.close()


@pytest.mark.anyio
@pytest.mark.parametrize("kolumn, varde", [
    ("manniskans_vag", '{"gjordes": "rättade knappen"}'),
    ("manniskans_vag", '{"filer": ["en fil.ts"]}'),
    ("manniskans_vag", '["inte ett objekt"]'),
    ("skillnad", '{"tonen": "samma"}'),
    ("skillnad", '{"diagnosen": "kanske"}'),
    ("atgard", "skriv en artikel"),
])
async def test_villkoren_nekar_fri_text_och_okanda_varden(kolumn, varde):
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    arende_id = None
    try:
        lager = PostgresStorage(pool)
        arende_id = (await lager.skapa_plattformsarende(_falt()))["id"]
        await lager.skapa_ka_varv(arende_id, varv=1, lage="stoppad")
        typ = "::text" if kolumn == "atgard" else "::jsonb"
        async with pool.acquire() as app:
            with pytest.raises(asyncpg.exceptions.CheckViolationError):
                await app.execute(
                    f"update ka_lardomar set {kolumn} = $2{typ} where arende_id = $1::uuid", arende_id, varde)
        # Agentens del likaså, för ägarrollen.
        with pytest.raises(asyncpg.exceptions.CheckViolationError):
            await agare.execute("update ka_lardomar set losning = '{\"skal\": \"fri text\"}'::jsonb "
                                "where arende_id = $1::uuid", uuid.UUID(arende_id))
        with pytest.raises(asyncpg.exceptions.CheckViolationError):
            await agare.execute("update ka_lardomar set skal = 'Fri text' where arende_id = $1::uuid",
                                uuid.UUID(arende_id))
    finally:
        await pool.close()
        if arende_id:
            await agare.execute("delete from plattformsarenden where id = $1::uuid", arende_id)
        await agare.close()


@pytest.mark.anyio
async def test_en_nyckel_med_fri_text_nekas_och_ger_ett_bortrensat_protokoll():
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    arende_id = None
    try:
        lager = PostgresStorage(pool)
        arende_id = (await lager.skapa_plattformsarende(_falt()))["id"]
        v = await lager.skapa_ka_varv(arende_id, varv=1, bedomning={"lage": {"las": {"Kunden skrev": "av"}}})
        await lager.andra_ka_varv(v["id"], falt={"lage": "eskalerad", "eskalering": "spar_oklart"})
        [p] = await lager.list_ka_lardomar(arende_ids=[arende_id])
        assert (p["skal"], p["bedomning"], p["bortrensat"]) == ("spar_oklart", None, True)
        for kolumn in ("bedomning", "losning", "manniskans_vag"):
            with pytest.raises(asyncpg.exceptions.CheckViolationError):
                await agare.execute(f"update ka_lardomar set {kolumn} = '{{\"a\": {{\"Fri text\": 1}}}}'::jsonb "
                                    "where arende_id = $1::uuid", uuid.UUID(arende_id))
        await agare.execute("update ka_lardomar set bedomning = '{\"lage\": {\"las\": {\"LEADS_AUTOPILOT\": \"av\"}}}'"
                            "::jsonb where arende_id = $1::uuid", uuid.UUID(arende_id))
    finally:
        await pool.close()
        if arende_id:
            await agare.execute("delete from plattformsarenden where id = $1::uuid", arende_id)
        await agare.close()


@pytest.mark.anyio
async def test_radskyddet_rattigheterna_och_gallringen():
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    arende_id = None
    try:
        lager = PostgresStorage(pool)
        arende_id = (await lager.skapa_plattformsarende(_falt()))["id"]
        v = await lager.skapa_ka_varv(arende_id, varv=1, lage="stoppad")
        assert len(await lager.list_ka_lardomar(arende_ids=[arende_id])) == 1
        async with pool.acquire() as app:
            # Med en kund satt ser approllen ingenting och kan inte skriva.
            async with app.transaction():
                await app.execute("select set_config('app.tenant_id', $1, true)", str(uuid.uuid4()))
                assert await app.fetchval("select count(*) from ka_lardomar") == 0
                assert await app.execute("update ka_lardomar set atgard = 'prov_i_facit'") == "UPDATE 0"
            # Ingen radering för approllen.
            with pytest.raises(asyncpg.exceptions.InsufficientPrivilegeError):
                await app.execute("delete from ka_lardomar where arende_id = $1::uuid", arende_id)
        assert await agare.fetchval("select relrowsecurity from pg_class where oid = 'public.ka_lardomar'::regclass")
        for rattighet in ("select", "insert", "update", "delete"):
            assert not await agare.fetchval(
                "select has_table_privilege('snajp_web', 'public.ka_lardomar', $1)", rattighet)
        assert not await agare.fetchval("select has_table_privilege('snajp_app', 'public.ka_lardomar', 'delete')")
        # Gallringen: protokollet följer med ärendet.
        await agare.execute("delete from plattformsarenden where id = $1::uuid", arende_id)
        assert await agare.fetchval("select count(*) from ka_lardomar where varv_id = $1::uuid", v["id"]) == 0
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
               and t.tgname = 'ka_lardom_av_varvet'
            """
        )
        assert len(rader) == 1
        definition = rader[0]["def"].lower()
        assert "after insert or update on public.ka_varv" in definition and "for each row" in definition
        assert not await agare.fetchval(
            "select has_function_privilege('snajp_app', 'public.ka_lardom_av_varvet()', 'execute')")
        # Ett protokoll per varv.
        assert await agare.fetchval(
            "select count(*) from pg_indexes where tablename = 'ka_lardomar' and indexdef ilike '%unique%varv_id%'") == 1
    finally:
        await agare.close()
