"""Mot en riktig Postgres, som approllen snajp_app: den kodande agentens varv och
dirigentens inställningar (migration 211, 212, 215, 219, 220 och 223).

* Varvets nya fält (211: bas, körningarna, kontrollsumman, försöken, ändringsbegäran
  mot main och läget publiceras) och sorteringens bedömning (215) skrivs och läses
  tillbaka. Ett försök att skriva om bedömningen nekas (224, uppgift 6.2).
* Dirigentens inställningar: pausens fält som `dirigent.pausens_falt` skriver dem,
  spärren som tas bort med ett fält satt till null, och raden som skapas när den saknas.
* Postgres och minnet svarar lika på samma följd av anrop.
* Radskyddet: en kundskopad anslutning ser varken varven eller inställningarna och kan
  inte skriva dem, approllen får inte radera, och webbens roll har inga rättigheter.

Vägrar allt annat än en lokal databas utan spegelmarkör. Allt är påhittat och raderas
efteråt av ägarrollen, och inställningarnas enda rad återställs som den var.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone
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

#: Fälten som skiljer sig mellan lagren av sig själva: id och stämplar.
_TIDSFALT = ("id", "created_at", "updated_at")


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _agare() -> asyncpg.Connection:
    assert urlsplit(DSN).hostname in _LOKALA, "Testet körs bara mot en lokal databas."
    conn = await asyncpg.connect(DSN)
    assert not await conn.fetchval("select to_regclass('public.mirror_meta') is not null")
    return conn


def _falt(slug: str) -> dict:
    return {
        "rapportor_user_id": str(uuid.uuid4()),
        "rapportor_namn": "Test Testsson",
        "kund_workspace_id": str(uuid.uuid4()),
        "kund_tenant_slug": slug,
        "vy": "leads",
        "roll": "agare",
        "besok_av_admin": False,
        "sida": "/leads",
        "gjorde": "Klickade på Kör",
        "hande": "Inget hände",
        "vantade": "En körning",
        "bild": None,
    }


def _tid(varde):
    if isinstance(varde, str):
        varde = datetime.fromisoformat(varde)
    if isinstance(varde, datetime) and varde.tzinfo is None:
        varde = varde.replace(tzinfo=timezone.utc)
    return varde


def _varv(rad: dict | None, ider: dict[str, str]) -> dict | None:
    """Varvet utan id och stämplar, med ärendets id utbytt mot en etikett."""
    if rad is None:
        return None
    ut = {k: v for k, v in rad.items() if k not in _TIDSFALT}
    ut["arende_id"] = ider.get(str(rad["arende_id"]), "okant")
    return ut


async def _varvfoljd(lager, ett: str, tva: str) -> list:
    """Samma anrop mot båda lagren. `ett` och `tva` är två ärenden som finns."""
    ider = {ett: "ett", tva: "tva"}
    logg: list = []
    forsta = await lager.skapa_ka_varv(ett, varv=1)
    logg.append(_varv(forsta, ider))
    # Samma varv igen, ett okänt ärende och ett id som inte är ett uuid: inget varv.
    logg.append(await lager.skapa_ka_varv(ett, varv=1))
    logg.append(await lager.skapa_ka_varv(str(uuid.uuid4()), varv=1))
    logg.append(await lager.skapa_ka_varv("inte-ett-uuid", varv=1))
    andra = await lager.skapa_ka_varv(tva, varv=1, slag="aterstallning", lage="kodar")
    logg.append(_varv(andra, ider))
    try:
        await lager.skapa_ka_varv(ett, varv=2, slag="annat")
        logg.append("släpptes")
    except ValueError:
        logg.append("vägrat slag")

    # 211: bas, körningarna, kontrollsumman, försöken, ändringsbegäran mot main och läget
    # publiceras. 215: bedömningen. Allt i en skrivning, med villkoret på läget.
    bedomning = {
        "spar": "snajp", "skal": ["avsandarens_hinder"], "till_snajp": True, "las_forst": "lage",
        "delas_av": 3, "systemarende": "F-ACDE", "lage": {"mejlval": "egen_doman", "las": False},
    }
    skrivet = await lager.andra_ka_varv(
        forsta["id"],
        falt={
            "lage": "publiceras", "bas": "a" * 40, "kodkorning": "kod-123", "granskorning": "gransk-456",
            "andring_sha256": "b" * 64, "forsok": 2, "main_andringsbegaran": 4711, "bedomning": bedomning,
            "bilder": [{"vy": "leads", "bred": True}], "kostnad_ore": 340,
        },
        kraver_lage=("underlag",),
    )
    logg.append(_varv(skrivet, ider))
    # Fel läge: villkoret håller inte, ingenting skrivs.
    logg.append(await lager.andra_ka_varv(forsta["id"], falt={"forsok": 9}, kraver_lage=("kodar",)))
    # Bedömningen är låst (6.2, migration 224): ett försök att nolla den nekas, och försöken bredvid
    # skrivs inte. Utan bedömningen i skrivningen räknas försöken upp.
    try:
        await lager.andra_ka_varv(forsta["id"], falt={"bedomning": None, "forsok": 9})
        logg.append("släpptes")
    except BedomningenArLast:
        logg.append("bedömningen är låst")
    nollad = await lager.andra_ka_varv(forsta["id"], falt={"forsok": 3})
    logg.append(_varv(nollad, ider))
    logg.append(await lager.andra_ka_varv(str(uuid.uuid4()), falt={"forsok": 1}))
    logg.append(await lager.andra_ka_varv("inte-ett-uuid", falt={"forsok": 1}))
    for fel in ({"okant_falt": 1}, {"lage": "inget_lage"}):
        try:
            await lager.andra_ka_varv(forsta["id"], falt=fel)
            logg.append("släpptes")
        except ValueError:
            logg.append("vägrat")

    # Ordningen på ärendets id prövas för sig: id:n är slumpade och skiljer sig mellan lagren.
    logg.append(_varv(await lager.skapa_ka_varv(ett, varv=2), ider))
    listan = await lager.list_ka_varv(arende_ids=[tva, ett, "inte-ett-uuid"])
    logg.append([(str(v["arende_id"]), v["varv"]) for v in listan] == sorted([(ett, 1), (ett, 2), (tva, 1)]))
    logg.append(sorted((_varv(v, ider) for v in listan), key=lambda v: (v["arende_id"], v["varv"])))
    logg.append(await lager.list_ka_varv(arende_ids=["inte-ett-uuid"]))
    sedan = datetime.now(timezone.utc) - timedelta(minutes=5)
    egna = [v for v in await lager.list_ka_varv_sedan(sedan=sedan) if str(v["arende_id"]) in ider]
    # Ordnade på ärende och nummer, inte på texten: jsonb ordnar den låsta bedömningens nycklar
    # på sitt eget sätt, och objekten jämförs som objekt.
    logg.append(sorted((_varv(v, ider) for v in egna), key=lambda v: (v["arende_id"], v["varv"])))
    framtid = datetime.now(timezone.utc) + timedelta(hours=1)
    logg.append([v for v in await lager.list_ka_varv_sedan(sedan=framtid) if str(v["arende_id"]) in ider])
    return logg


@pytest.mark.anyio
async def test_varvets_nya_falt_och_bedomningen_och_lagren_svarar_lika():
    from app.storage.memory import MemoryStorage
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    ider: list[str] = []
    try:
        lager = PostgresStorage(pool)
        for _ in range(2):
            ider.append((await lager.skapa_plattformsarende(_falt("kund-test")))["id"])
        pg = await _varvfoljd(lager, ider[0], ider[1])

        # Den låsta bedömningen står kvar i databasen efter det nekade försöket att nolla den.
        assert await agare.fetchval(
            "select (bedomning->>'delas_av')::int from ka_varv where arende_id = $1::uuid and varv = 1", ider[0]
        ) == 3
        # Det andra ärendets varv bär ingen bedömning: null skrivs utan att något låses, och sedan
        # skrivs ett jsonb-objekt som ett objekt.
        async with pool.acquire() as conn:
            varv_id = await conn.fetchval("select id from ka_varv where arende_id = $1::uuid", ider[1])
        await lager.andra_ka_varv(str(varv_id), falt={"bedomning": None})
        assert await agare.fetchval("select bedomning is null from ka_varv where id = $1", varv_id)
        await lager.andra_ka_varv(str(varv_id), falt={"bedomning": {"spar": "svar", "delas_av": 1}})
        assert await agare.fetchval(
            "select jsonb_typeof(bedomning) from ka_varv where id = $1", varv_id
        ) == "object"

        minne = MemoryStorage()
        m_ider = [(await minne.skapa_plattformsarende(_falt("kund-test")))["id"] for _ in range(2)]
        i_minnet = await _varvfoljd(minne, m_ider[0], m_ider[1])
        assert pg == i_minnet

        # Bedömningen kom tillbaka som ett objekt med samma koder och tal.
        skrivet = pg[6]
        assert skrivet["bedomning"]["delas_av"] == 3 and skrivet["lage"] == "publiceras"
        assert skrivet["bas"] == "a" * 40 and skrivet["main_andringsbegaran"] == 4711
        assert pg[8] == "bedömningen är låst"
        assert pg[9]["bedomning"]["delas_av"] == 3 and pg[9]["forsok"] == 3
    finally:
        await pool.close()
        for arende_id in ider:
            await agare.execute("delete from plattformsarenden where id = $1::uuid", arende_id)
        await agare.close()


@pytest.mark.anyio
async def test_varvets_villkor_i_databasen_haller_det_lagret_inte_provar():
    """Villkoren i 211 som bara databasen prövar: försöken under noll och en för lång
    kontrollsumma fälls av databasen, inte tyst."""
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    arende_id = None
    try:
        lager = PostgresStorage(pool)
        arende_id = (await lager.skapa_plattformsarende(_falt("kund-test")))["id"]
        varv = await lager.skapa_ka_varv(arende_id, varv=1)
        assert varv["forsok"] == 0 and varv["bedomning"] is None and varv["bas"] is None
        for fel in ({"forsok": -1}, {"andring_sha256": "c" * 65}, {"bas": "d" * 65}):
            with pytest.raises(asyncpg.exceptions.CheckViolationError):
                await lager.andra_ka_varv(varv["id"], falt=fel)
        # En bedömning som inte är ett objekt fälls av 215.
        with pytest.raises(asyncpg.exceptions.CheckViolationError):
            async with pool.acquire() as conn:
                await conn.execute(
                    "update ka_varv set bedomning = '[1, 2]'::jsonb where id = $1::uuid", varv["id"]
                )
        assert (await lager.list_ka_varv(arende_ids=[arende_id]))[0]["forsok"] == 0
    finally:
        await pool.close()
        if arende_id:
            await agare.execute("delete from plattformsarenden where id = $1::uuid", arende_id)
        await agare.close()


@pytest.mark.anyio
async def test_lage_vantar_manniska_tas_av_databasen_och_ett_okant_lage_falls():
    """Migration 219 (uppgift 5.3): läget vantar_manniska skrivs och läses som approllen, och
    databasens villkor fäller fortfarande ett läge som inte finns, också förbi lagrets prövning."""
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    arende_id = None
    try:
        lager = PostgresStorage(pool)
        arende_id = (await lager.skapa_plattformsarende(_falt("kund-test")))["id"]
        varv = await lager.skapa_ka_varv(arende_id, varv=1)
        await lager.andra_ka_varv(varv["id"], falt={"lage": "forhandsvisning", "andringsbegaran": 446})
        nytt = await lager.andra_ka_varv(varv["id"], falt={"lage": "vantar_manniska"},
                                         kraver_lage=("forhandsvisning",))
        assert (nytt["lage"], nytt["andringsbegaran"]) == ("vantar_manniska", 446)
        assert (await lager.list_ka_varv(arende_ids=[arende_id]))[0]["lage"] == "vantar_manniska"
        with pytest.raises(asyncpg.exceptions.CheckViolationError):
            async with pool.acquire() as conn:
                await conn.execute("update ka_varv set lage = 'vantar_pa_nagon' where id = $1::uuid", varv["id"])
    finally:
        await pool.close()
        if arende_id:
            await agare.execute("delete from plattformsarenden where id = $1::uuid", arende_id)
        await agare.close()


async def _skuggfoljd(lager, arende_id: str) -> list:
    """Skugglägets följd (migration 223, uppgift 6.1), samma anrop mot båda lagren."""
    logg: list = []
    vanligt = await lager.skapa_ka_varv(arende_id, varv=1)
    logg.append((vanligt["skugga"], vanligt["skuggans_utfall"]))
    skuggat = await lager.skapa_ka_varv(arende_id, varv=2, lage="granskas", skugga=True)
    logg.append((skuggat["skugga"], skuggat["lage"]))
    utfall = {"utfall": "hade_publicerats", "profil": "granssnitt", "filer": 2, "tillagda": 5, "borttagna": 1,
              "vyer": ["oversikt"], "bilder": 2, "kunskapsfil": False, "kraver_manniskans_merge": False}
    nytt = await lager.andra_ka_varv(skuggat["id"], falt={"lage": "skuggad", "skuggans_utfall": utfall},
                                     kraver_lage=("granskas",))
    logg.append((nytt["lage"], nytt["skugga"], nytt["skuggans_utfall"]))
    # Markeringen går inte att skriva om, och utfallet tar bara koder och tal.
    for fel in ({"skugga": False}, {"skuggans_utfall": {"utfall": "Fri text"}}, {"skuggans_utfall": {"filer": 1}}):
        try:
            await lager.andra_ka_varv(skuggat["id"], falt=fel)
            logg.append("släpptes")
        except ValueError:
            logg.append("vägrat")
    nollad = await lager.andra_ka_varv(skuggat["id"], falt={"skuggans_utfall": None})
    logg.append(nollad["skuggans_utfall"])
    listan = await lager.list_ka_varv(arende_ids=[arende_id])
    logg.append([(v["varv"], v["skugga"], v["lage"]) for v in listan])
    return logg


@pytest.mark.anyio
async def test_skugglaget_skrivs_och_lases_och_lagren_svarar_lika():
    """Migration 223 (uppgift 6.1): markeringen sätts när varvet skapas, läget skuggad och utfallet
    skrivs och läses som approllen, och minnet svarar lika. Databasen fäller ett utfall som inte är
    ett objekt och ett okänt läge, också förbi lagrets prövning."""
    from app.storage.memory import MemoryStorage
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    arende_id = None
    try:
        lager = PostgresStorage(pool)
        arende_id = (await lager.skapa_plattformsarende(_falt("kund-test")))["id"]
        pg = await _skuggfoljd(lager, arende_id)
        minne = MemoryStorage()
        i_minnet = await _skuggfoljd(minne, (await minne.skapa_plattformsarende(_falt("kund-test")))["id"])
        assert pg == i_minnet
        assert pg[2][0:2] == ("skuggad", True) and pg[2][2]["vyer"] == ["oversikt"]
        assert pg[3:6] == ["vägrat", "vägrat", "vägrat"] and pg[6] is None
        assert await agare.fetchval(
            "select skuggans_utfall is null from ka_varv where arende_id = $1::uuid and varv = 2", arende_id)
        async with pool.acquire() as conn:
            varv_id = await conn.fetchval("select id from ka_varv where arende_id = $1::uuid and varv = 1", arende_id)
            with pytest.raises(asyncpg.exceptions.CheckViolationError):
                await conn.execute("update ka_varv set skuggans_utfall = '[1]'::jsonb where id = $1", varv_id)
            with pytest.raises(asyncpg.exceptions.CheckViolationError):
                await conn.execute("update ka_varv set lage = 'skuggat' where id = $1", varv_id)
    finally:
        await pool.close()
        if arende_id:
            await agare.execute("delete from plattformsarenden where id = $1::uuid", arende_id)
        await agare.close()


@pytest.mark.anyio
async def test_ihopslagningen_skrivs_och_lases_och_raknaren_raknar_ur_databasen():
    """Migration 220 (uppgift 5.4): den ihopslagna versionen och tiden skrivs som dirigenten
    skriver dem (en tid, inte en text), läses tillbaka och räknas av räknaren. Databasen fäller
    en för lång version."""
    from app.ka import raknaren
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    arende_id = None
    nu = datetime.now(timezone.utc).replace(microsecond=0)
    try:
        lager = PostgresStorage(pool)
        arende_id = (await lager.skapa_plattformsarende(_falt("kund-test")))["id"]
        varv = await lager.skapa_ka_varv(arende_id, varv=1)
        assert (varv["ihopslagen_version"], varv["ihopslagen_at"]) == (None, None)
        await lager.andra_ka_varv(varv["id"], falt={
            "lage": "vantar_manniska", "version": "a" * 40, "andringsbegaran": 446,
            "grind_utslag": {"godkand": True, "profil": "backend"},
        })
        nytt = await lager.andra_ka_varv(
            varv["id"], falt={"lage": "hos_kunden", "ihopslagen_version": "a" * 40, "ihopslagen_at": nu},
            kraver_lage=("vantar_manniska",),
        )
        assert nytt["ihopslagen_version"] == "a" * 40 and _tid(nytt["ihopslagen_at"]) == nu
        [last] = await lager.list_ka_varv(arende_ids=[arende_id])
        sedan = nu - timedelta(days=7)
        assert raknaren.backendens_ihopslagningar([last], sedan=sedan) == {"ihopslagna": 1, "utan_andring": 1}
        # En människa lade till en commit: samma varv räknas som ihopslaget men inte orört.
        await lager.andra_ka_varv(varv["id"], falt={"ihopslagen_version": "b" * 40})
        [last] = await lager.list_ka_varv(arende_ids=[arende_id])
        assert raknaren.backendens_ihopslagningar([last], sedan=sedan) == {"ihopslagna": 1, "utan_andring": 0}
        with pytest.raises(asyncpg.exceptions.CheckViolationError):
            await lager.andra_ka_varv(varv["id"], falt={"ihopslagen_version": "c" * 65})
    finally:
        await pool.close()
        if arende_id:
            await agare.execute("delete from plattformsarenden where id = $1::uuid", arende_id)
        await agare.close()


def _inst(rad: dict) -> dict:
    """Inställningarna utan updated_at, med tiderna som datum."""
    return {k: _tid(v) if k.endswith("_at") else v for k, v in rad.items() if k != "updated_at"}


async def _installningsfoljd(lager, nu: datetime) -> list:
    from app.ka.dirigent import pausens_falt

    logg: list = []
    nollat = {"pausad": False, "pausad_av": None, "pausad_at": None, "aterupptagen_at": None,
              "sparr": None, "sparr_at": None}
    logg.append(_inst(await lager.andra_ka_installningar(falt=nollat)))
    logg.append(_inst(await lager.hamta_ka_installningar()))

    # Pausa: pausens början stämplas.
    inst = await lager.hamta_ka_installningar()
    logg.append(_inst(await lager.andra_ka_installningar(falt=pausens_falt(inst, pausad=True, nu=nu))))
    # Pausa igen medan pausen gäller: början flyttas inte.
    inst = await lager.hamta_ka_installningar()
    logg.append(_inst(await lager.andra_ka_installningar(
        falt=pausens_falt(inst, pausad=True, nu=nu + timedelta(minutes=5), av="annan")
    )))
    # Säkringen går medan pausen gäller.
    logg.append(_inst(await lager.andra_ka_installningar(
        falt={"sparr": "sakringen", "sparr_at": nu + timedelta(minutes=6)}
    )))
    # Återuppta: spärren och dess tid sätts till null, återupptagandet stämplas.
    inst = await lager.hamta_ka_installningar()
    logg.append(_inst(await lager.andra_ka_installningar(
        falt=pausens_falt(inst, pausad=False, nu=nu + timedelta(minutes=10))
    )))
    # Återuppta utan paus: pausens början sätts till null.
    inst = await lager.hamta_ka_installningar()
    logg.append(_inst(await lager.andra_ka_installningar(
        falt=pausens_falt(inst, pausad=False, nu=nu + timedelta(minutes=20))
    )))
    # Månadstaket står kvar tills det släpps, och ett fält som inte skickas rörs inte.
    logg.append(_inst(await lager.andra_ka_installningar(falt={"sparr": "manadstaket", "sparr_at": nu})))
    logg.append(_inst(await lager.andra_ka_installningar(falt={"pausad_av": "plattformsadmin"})))
    for fel in ({"sparr": "okand"}, {"okant": True}, {"pausad": "ja"}):
        try:
            await lager.andra_ka_installningar(falt=fel)
            logg.append("släpptes")
        except ValueError:
            logg.append("vägrat")
    logg.append(_inst(await lager.hamta_ka_installningar()))
    return logg


@pytest.mark.anyio
async def test_installningarna_pausen_och_null_och_lagren_svarar_lika():
    from app.storage.base import KA_INSTALLNINGAR_FALT
    from app.storage.memory import MemoryStorage
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    kolumner = ", ".join(KA_INSTALLNINGAR_FALT)
    fore = await agare.fetchrow(f"select {kolumner} from ka_installningar where id")
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    try:
        lager = PostgresStorage(pool)
        nu = datetime.now(timezone.utc).replace(microsecond=0)

        # Utan rad: standardvärdena, och den första skrivningen skapar raden.
        await agare.execute("delete from ka_installningar")
        standard = await lager.hamta_ka_installningar()
        assert standard["pausad"] is False and standard["sparr"] is None and standard["updated_at"] is None
        skapad = await lager.andra_ka_installningar(falt={"pausad_av": "plattformsadmin"})
        assert skapad["pausad"] is False and skapad["pausad_av"] == "plattformsadmin"
        assert skapad["updated_at"] is not None
        assert await agare.fetchval("select count(*) from ka_installningar") == 1

        pg = await _installningsfoljd(lager, nu)
        i_minnet = await _installningsfoljd(MemoryStorage(), nu)
        assert pg == i_minnet

        # Pausens början står kvar vid andra trycket, och spärren är null efter återupptagandet.
        assert pg[2]["pausad_at"] == nu and pg[3]["pausad_at"] == nu and pg[3]["pausad_av"] == "annan"
        assert pg[5]["sparr"] is None and pg[5]["sparr_at"] is None and pg[5]["pausad_at"] == nu
        assert pg[6]["pausad_at"] is None and pg[6]["aterupptagen_at"] == nu + timedelta(minutes=20)
        assert await agare.fetchval("select sparr_at from ka_installningar where id") == nu

        # Villkoret i 212 som bara databasen prövar: ett för långt namn fälls.
        with pytest.raises(asyncpg.exceptions.CheckViolationError):
            await lager.andra_ka_installningar(falt={"pausad_av": "x" * 81})
        # En andra rad går inte att lägga till.
        with pytest.raises(asyncpg.exceptions.CheckViolationError):
            async with pool.acquire() as conn:
                await conn.execute("insert into ka_installningar (id) values (false)")
    finally:
        await pool.close()
        await agare.execute("delete from ka_installningar")
        if fore is not None:
            platser = ", ".join(f"${i}" for i in range(1, len(KA_INSTALLNINGAR_FALT) + 1))
            await agare.execute(
                f"insert into ka_installningar (id, {kolumner}) values (true, {platser})", *fore.values()
            )
        await agare.close()


@pytest.mark.anyio
async def test_kundens_anslutning_ser_varken_varven_eller_installningarna():
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    tid = uuid.uuid4()
    await agare.execute(
        "insert into ss_tenants (id, slug, name) values ($1, $2, 'Varvtest')", tid, f"kv-{tid.hex[:12]}"
    )
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    arende_id = None
    try:
        lager = PostgresStorage(pool)
        arende_id = (await lager.skapa_plattformsarende(_falt(f"kv-{tid.hex[:12]}")))["id"]
        varv = await lager.skapa_ka_varv(arende_id, varv=1)
        await lager.andra_ka_varv(varv["id"], falt={"bedomning": {"spar": "snajp"}})
        inst_fore = await agare.fetchrow("select sparr, updated_at from ka_installningar where id")

        async with lager._scoped(str(tid)) as conn:
            assert await conn.fetchval("select count(*) from ka_varv") == 0
            assert await conn.fetchval("select count(*) from ka_installningar") == 0
            # En uppdatering når ingen rad: radskyddet släpper inte igenom den.
            assert await conn.execute(
                "update ka_varv set forsok = 7 where id = $1::uuid", varv["id"]
            ) == "UPDATE 0"
            assert await conn.execute("update ka_installningar set sparr = 'manadstaket' where id") == "UPDATE 0"
        with pytest.raises(asyncpg.exceptions.InsufficientPrivilegeError):
            async with lager._scoped(str(tid)) as conn:
                await conn.execute("insert into ka_varv (arende_id, varv) values ($1::uuid, 2)", arende_id)
        assert (await lager.list_ka_varv(arende_ids=[arende_id]))[0]["forsok"] == 0
        assert await agare.fetchrow("select sparr, updated_at from ka_installningar where id") == inst_fore

        # Approllen får inte radera, och webbens roll har inga rättigheter alls.
        async with pool.acquire() as conn:
            for tabell in ("ka_varv", "ka_installningar"):
                with pytest.raises(asyncpg.exceptions.InsufficientPrivilegeError):
                    await conn.execute(f"delete from {tabell}")
        if await agare.fetchval("select exists (select 1 from pg_roles where rolname = 'snajp_web')"):
            for tabell in ("ka_varv", "ka_installningar"):
                assert not await agare.fetchval(
                    "select has_table_privilege('snajp_web', $1, 'select')", f"public.{tabell}"
                )
    finally:
        await pool.close()
        if arende_id:
            await agare.execute("delete from plattformsarenden where id = $1::uuid", arende_id)
        await agare.execute("delete from ss_tenants where id = $1", tid)
        await agare.close()
