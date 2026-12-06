"""Radnivåskyddets täckning mot en riktig Postgres (planen P10, steg 9):

* varje tabell i `public` med kolumnen `tenant_id` har radnivåskydd påslaget
  och minst en policy;
* approllen `snajp_app` med en kund satt ser noll rader ur en annan kunds
  prospekt, listor, listrader, summor, salt och supportåtkomst, och ingen rad
  med en annan kunds `tenant_id` i någon tabell den får läsa;
* den andra kunden får en rad i VARJE kundtabell testet kan fylla, inte bara de
  sex ovan (granskningen 2026-12-06, 2d): kolumnerna läses ur katalogen och varje
  kolumn som kräver ett värde får det minsta giltiga (`minsta_varde`; första
  tillåtna värdet ur en kontroll eller enum, en befintlig rad för en främmande
  nyckel). En tabell som inte går att fylla hoppas över med skälet utskrivet,
  och listan över de prövade och de överhoppade tabellerna skrivs ut i CI-loggen.
  Det är de tabellerna, och bara de, som kontrollen ovan prövar på riktigt;
* en kundtabell som approllen läser utan kundfilter (en policy `using (true)`,
  också med blanktecken, parenteser eller versaler: `ar_oppen_policy`) står i
  `OPPNA_FOR_APPROLLEN` med skälet, och den allmänna kontrollen ovan hoppar bara
  över dem;
* undantaget i migration 029 (INV-SEC-016) gäller bara de åtta tabellerna i
  `app/storage/oskopat.py:TABELLER_029`: utan kund ser approllen den andra
  kundens prospekt, men aldrig listor, summor, salt eller supportåtkomst.

Körs i CI-jobbet `databastester` (.github/workflows/verify.yml). Vägrar allt
annat än en lokal databas utan spegelmarkör. Kunderna är syntetiska och raderas.
"""

from __future__ import annotations

import os
import re
import uuid
from urllib.parse import urlsplit

import asyncpg
import pytest

from app.storage.oskopat import TABELLER_029

DSN = os.environ.get("GALLRING_TEST_DSN", "")
APP_DSN = os.environ.get("GALLRING_TEST_APP_DSN", "")
_LOKALA = {"localhost", "127.0.0.1", "::1"}

pytestmark = pytest.mark.skipif(
    not (DSN and APP_DSN),
    reason="Kräver GALLRING_TEST_DSN och GALLRING_TEST_APP_DSN mot en tom testdatabas.",
)

#: Tabellerna som planen räknar upp; var och en får en rad hos den andra kunden.
UPPRAKNADE = (
    "prospects",
    "lead_lists",
    "lead_list_items",
    "uteslutning_summor",
    "uteslutning_salt",
    "ss_supportatkomst",
)


#: Kundtabeller där approllen har en policy utan kundfilter (`using (true)`),
#: avsiktligt: plattformens egna loggar. En ny sådan policy på en kundtabell
#: fäller testet tills den skrivs in här med skälet.
OPPNA_FOR_APPROLLEN: dict[str, str] = {
    "platform_events": (
        "Plattformens notiscenter (026): bakgrundsjobben skriver och adminytan läser händelser "
        "över alla kunder. Ingen kundvänd väg läser tabellen."
    ),
    "ss_gallringslogg": "Gallringens logg (119): jobbet läser den över alla kunder. Bär antal, aldrig innehåll.",
    "ss_gallringspolicy": "Gallringens tider per kund (119): jobbet läser dem över alla kunder.",
}


#: Minsta antal kundtabeller som ska ha fått en rad hos den andra kunden (de sex
#: uppräknade och minst sex till ur den generiska fyllningen). Under det har
#: fyllningen gått sönder och kontrollen prövar nästan ingenting.
MINST_FYLLDA = 12


def ar_oppen_policy(qual: str | None) -> bool:
    """Policyuttrycket släpper allt (`true`), med eller utan blanktecken, parenteser
    och versaler. Saknat uttryck räknas som öppet, som i Postgres."""
    if qual is None:
        return True
    return re.sub(r"[\s()]", "", qual).lower() == "true"


_KONTROLLVARDE = re.compile(r"'((?:[^']|'')*)'::")


def minsta_varde(typ: str, kontroller: list[str], etiketter: list[str]) -> str | None:
    """Det minsta giltiga värdet, som text, för en kolumn av typen `typ`
    (`format_type`). En enum ger sin första etikett och en kontroll på kolumnen
    sitt första strängvärde (`status in ('ny', ...)`). None när testet inte kan
    hitta på ett värde (vektor, tsvector): tabellen hoppas då över med skälet."""
    if etiketter:
        return etiketter[0]
    for kontroll in kontroller:
        traff = _KONTROLLVARDE.search(kontroll)
        if traff:
            return traff.group(1).replace("''", "'")
    t = typ.lower()
    if t.endswith("[]") or t in ("json", "jsonb"):
        return "{}"
    if t == "uuid":
        return str(uuid.uuid4())
    if t == "boolean":
        return "false"
    if t.startswith(("integer", "bigint", "smallint", "numeric", "real", "double precision")):
        return "1"
    if t.startswith("timestamp"):
        return "now"
    if t == "date":
        return "today"
    if t.startswith("time"):
        return "00:00"
    if t.startswith(("text", "character", "citext", "name")):
        return "rls-tackning"
    if t == "bytea":
        return "\\x00"
    if t == "inet":
        return "127.0.0.1"
    if t == "interval":
        return "1 day"
    return None


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _anslut(dsn: str) -> asyncpg.Connection:
    assert urlsplit(dsn).hostname in _LOKALA, "Testet körs bara mot en lokal databas."
    conn = await asyncpg.connect(dsn)
    assert not await conn.fetchval("select to_regclass('public.mirror_meta') is not null")
    return conn


async def _kund(agare: asyncpg.Connection) -> str:
    tid = uuid.uuid4()
    await agare.execute("insert into ss_tenants (id, slug, name) values ($1, $2, 'Täckningstest')", tid, f"rls-{tid.hex[:12]}")
    return str(tid)


async def _kundtabeller(conn: asyncpg.Connection) -> list[str]:
    rader = await conn.fetch(
        """
        select c.relname
          from pg_class c
          join pg_namespace n on n.oid = c.relnamespace
          join pg_attribute a on a.attrelid = c.oid and a.attname = 'tenant_id' and not a.attisdropped
         where n.nspname = 'public' and c.relkind in ('r', 'p')
         order by c.relname
        """
    )
    return [r["relname"] for r in rader]


async def _fyll(agare: asyncpg.Connection, tid: str) -> None:
    """En rad per uppräknad tabell hos kunden `tid`."""
    await agare.execute("insert into prospects (tenant_id, company_name) values ($1::uuid, 'Andra kundens bolag AB')", tid)
    lista = await agare.fetchval(
        "insert into lead_lists (tenant_id, titel, icp, antal) values ($1::uuid, 'Andra kundens lista', '{}', 1) returning id",
        tid,
    )
    await agare.execute(
        "insert into lead_list_items (list_id, tenant_id, company_name) values ($1, $2::uuid, 'Andra kundens rad AB')",
        lista, tid,
    )
    skyddad = await agare.fetchval(
        "insert into lead_lists (tenant_id, titel, icp, antal, kalla, skyddad) values ($1::uuid, 'Kunder', '{}', 1, 'crm', true) returning id",
        tid,
    )
    await agare.execute(
        "insert into uteslutning_summor (tenant_id, list_id, summor) values ($1::uuid, $2, $3::text[])",
        tid, skyddad, ["ab" * 32],
    )
    await agare.execute("insert into uteslutning_salt (tenant_id, salt) values ($1::uuid, $2)", tid, "cd" * 32)
    await agare.execute(
        "insert into ss_supportatkomst (tenant_id, tillaten_till) values ($1::uuid, now() + interval '1 day')", tid
    )


async def _kolumner(agare: asyncpg.Connection, tabell: str) -> list[dict]:
    """Kolumnerna som måste få ett värde (not null, inget standardvärde, inte
    genererade), plus `tenant_id`, med typ, kontroller, enumetiketter och en
    främmande nyckel i en kolumn."""
    rader = await agare.fetch(
        """
        select a.attname as namn,
               format_type(a.atttypid, a.atttypmod) as typ,
               a.attname = 'tenant_id' as ar_kund,
               coalesce((select array_agg(e.enumlabel order by e.enumsortorder)
                           from pg_enum e where e.enumtypid = a.atttypid), '{}') as etiketter,
               coalesce((select array_agg(pg_get_constraintdef(k.oid))
                           from pg_constraint k
                          where k.conrelid = a.attrelid and k.contype = 'c'
                            and k.conkey = array[a.attnum]), '{}') as kontroller,
               (select f.confrelid::regclass::text
                  from pg_constraint f
                 where f.conrelid = a.attrelid and f.contype = 'f'
                   and f.conkey = array[a.attnum] limit 1) as fk_tabell,
               (select fa.attname
                  from pg_constraint f
                  join pg_attribute fa on fa.attrelid = f.confrelid and fa.attnum = f.confkey[1]
                 where f.conrelid = a.attrelid and f.contype = 'f'
                   and f.conkey = array[a.attnum] limit 1) as fk_kolumn
          from pg_attribute a
         where a.attrelid = $1::regclass and a.attnum > 0 and not a.attisdropped
           and a.attgenerated = '' and a.attidentity = ''
           and (a.attname = 'tenant_id' or (a.attnotnull and not a.atthasdef))
         order by a.attnum
        """,
        f"public.{tabell}",
    )
    return [dict(r) for r in rader]


async def _fyll_generiskt(agare: asyncpg.Connection, tid: str, tabeller: list[str]) -> tuple[list[str], dict[str, str]]:
    """En rad hos kunden `tid` i varje kundtabell som går att fylla. Ger de fyllda
    tabellerna (i den ordning de fylldes) och skälet för varje överhoppad."""
    rader: dict[str, dict] = {}
    fyllda: list[str] = []
    for tabell in tabeller:
        try:
            rad = await agare.fetchrow(f"select * from public.{tabell} where tenant_id::text = $1 limit 1", tid)
        except (asyncpg.PostgresError, asyncpg.InterfaceError, ValueError):
            rad = None
        if rad is not None:
            rader[tabell] = dict(rad)
    skal: dict[str, str] = {}
    kvar = [t for t in tabeller if t not in rader]
    for _ in range(len(kvar) + 1):
        framsteg = False
        for tabell in list(kvar):
            kolumner, varden = [], []
            vantar = None
            for kol in await _kolumner(agare, tabell):
                if kol["ar_kund"]:
                    varde = tid
                elif kol["fk_tabell"]:
                    mal = kol["fk_tabell"].removeprefix("public.").strip('"')
                    if mal == "ss_tenants":
                        varde = tid
                    elif mal in rader and rader[mal].get(kol["fk_kolumn"]) is not None:
                        varde = str(rader[mal][kol["fk_kolumn"]])
                    else:
                        vantar = f"främmande nyckel {kol['namn']} → {mal} utan rad"
                        break
                else:
                    varde = minsta_varde(kol["typ"], list(kol["kontroller"]), list(kol["etiketter"]))
                    if varde is None:
                        skal[tabell] = f"inget påhittat värde för {kol['namn']} ({kol['typ']})"
                        kvar.remove(tabell)
                        break
                kolumner.append((kol["namn"], kol["typ"]))
                varden.append(varde)
            else:
                if vantar is None:
                    namn = ", ".join(f'"{n}"' for n, _ in kolumner)
                    platser = ", ".join(f"${i}::text::{typ}" for i, (_, typ) in enumerate(kolumner, 1))
                    try:
                        async with agare.transaction():
                            rad = await agare.fetchrow(
                                f"insert into public.{tabell} ({namn}) values ({platser}) returning *", *varden
                            )
                    except (asyncpg.PostgresError, asyncpg.InterfaceError, ValueError) as fel:
                        skal[tabell] = f"{type(fel).__name__}: {(str(fel).splitlines() or [''])[0][:160]}"
                    else:
                        rader[tabell] = dict(rad)
                        fyllda.append(tabell)
                        skal.pop(tabell, None)
                    kvar.remove(tabell)
                    framsteg = True
                    continue
            if vantar is not None:
                skal[tabell] = vantar
        if not framsteg:
            break
    return fyllda, {t: s for t, s in skal.items() if t not in rader}


async def _stada_generiskt(agare: asyncpg.Connection, tid: str, fyllda: list[str]) -> None:
    for tabell in reversed(fyllda):
        try:
            await agare.execute(f"delete from public.{tabell} where tenant_id::text = $1", tid)
        except asyncpg.PostgresError:
            pass


async def _stada(agare: asyncpg.Connection, kunder: list[str]) -> None:
    # Städningen får inte dölja testets utfall: databasen i CI kastas efteråt.
    for tid in kunder:
        for sql in (
            "delete from prospects where tenant_id = $1::uuid",
            "delete from lead_lists where tenant_id = $1::uuid",
            "delete from ss_tenants where id = $1::uuid",
        ):
            try:
                await agare.execute(sql, tid)
            except asyncpg.PostgresError as fel:
                print(f"städningen: {sql.split(' where')[0]}: {fel}")


@pytest.mark.anyio
async def test_varje_kundtabell_har_radnivaskydd_och_en_policy():
    agare = await _anslut(DSN)
    try:
        tabeller = await _kundtabeller(agare)
        assert len(tabeller) > 30, f"för få kundtabeller hittade: {tabeller}"
        assert set(UPPRAKNADE) <= set(tabeller)
        utan_skydd = [
            t for t in tabeller
            if not await agare.fetchval("select relrowsecurity from pg_class where oid = $1::regclass", f"public.{t}")
        ]
        assert not utan_skydd, f"Kundtabeller utan radnivåskydd: {utan_skydd}"
        utan_policy = [
            t for t in tabeller
            if not await agare.fetchval(
                "select count(*) from pg_policies where schemaname = 'public' and tablename = $1", t
            )
        ]
        assert not utan_policy, f"Kundtabeller utan policy: {utan_policy}"
        oppna = {
            r["tablename"]
            for r in await agare.fetch(
                """
                select tablename, qual from pg_policies
                 where schemaname = 'public' and permissive = 'PERMISSIVE'
                   and cmd in ('SELECT', 'ALL')
                   and (roles && array['snajp_app', 'public']::name[])
                """
            )
            if ar_oppen_policy(r["qual"])
        } & set(tabeller)
        nya = sorted(oppna - set(OPPNA_FOR_APPROLLEN))
        assert not nya, (
            f"Kundtabeller som approllen läser utan kundfilter: {nya}. "
            "Filtrera på app.tenant_id, eller skriv in tabellen i OPPNA_FOR_APPROLLEN med skälet."
        )
    finally:
        await agare.close()


@pytest.mark.anyio
async def test_approllen_ser_ingen_annan_kunds_rader():
    agare = await _anslut(DSN)
    a, b = await _kund(agare), await _kund(agare)
    app = await _anslut(APP_DSN)
    fyllda: list[str] = []
    try:
        await _fyll(agare, b)
        for tabell in UPPRAKNADE:
            assert await agare.fetchval(f"select count(*) from public.{tabell} where tenant_id = $1::uuid", b) >= 1, tabell
        kundtabeller = [t for t in await _kundtabeller(agare) if t != "ss_tenants"]
        fyllda, overhoppade = await _fyll_generiskt(agare, b, kundtabeller)
        provade = sorted(set(fyllda) | set(UPPRAKNADE))
        print(f"\nRadnivåtestet prövar {len(provade)} av {len(kundtabeller)} kundtabeller: {provade}")
        for tabell, skal in sorted(overhoppade.items()):
            print(f"  överhoppad {tabell}: {skal}")
        assert len(provade) >= MINST_FYLLDA, (
            f"Den generiska fyllningen fyllde bara {provade}; överhoppade: {overhoppade}"
        )

        # Med kund A satt: ingenting ur B:s uppräknade tabeller, och ingen rad med
        # en annan kunds tenant_id i någon kundtabell approllen får läsa.
        lasbara = [
            t for t in await _kundtabeller(agare)
            if t not in OPPNA_FOR_APPROLLEN
            and await agare.fetchval("select has_table_privilege('snajp_app', $1, 'select')", f"public.{t}")
        ]
        async with app.transaction():
            await app.execute("select set_config('app.tenant_id', $1, true)", a)
            for tabell in UPPRAKNADE:
                assert await app.fetchval(
                    f"select count(*) from public.{tabell} where tenant_id = $1::uuid", b
                ) == 0, f"snajp_app med kund A ser kund B:s rader i {tabell}"
            lackor = []
            for tabell in lasbara:
                if await app.fetchval(f"select count(*) from public.{tabell} where tenant_id::text <> $1", a):
                    lackor.append(tabell)
            assert not lackor, f"snajp_app med kund A ser andra kunders rader i {lackor}"

        # Utan kund: undantaget i 029 öppnar bara sina åtta tabeller.
        async with app.transaction():
            await app.execute("select set_config('app.tenant_id', '', true)")
            assert "prospects" in TABELLER_029
            assert await app.fetchval("select count(*) from prospects where tenant_id = $1::uuid", b) == 1
            for tabell in (t for t in UPPRAKNADE if t not in TABELLER_029):
                assert await app.fetchval(
                    f"select count(*) from public.{tabell} where tenant_id = $1::uuid", b
                ) == 0, f"snajp_app utan kund ser kund B:s rader i {tabell}, som inte hör till undantaget i 029"
    finally:
        await app.close()
        await _stada_generiskt(agare, b, fyllda)
        await _stada(agare, [a, b])
        await agare.close()
