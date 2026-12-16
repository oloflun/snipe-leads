"""Postgres-lagring mot Railway-Postgres (multi-tenant, pgvector + svensk fulltext-fallback).

Varje operation körs i en transaktion som först sätter app.tenant_id via
set_config — då verkställs RLS-policyerna från 003_snajp_multitenant.sql —
och varje query filtrerar dessutom explicit på tenant_id (försvar-på-djupet).

Vektorsökningen använder cosine-operatorn `<=>` med tröskel 0.25 och topp 3,
precis som referensarkitekturen. Saknas embeddings används
`websearch_to_tsquery('swedish', ...)` som fallback.
"""

import hashlib
import json
import logging
import os
import secrets
import time
import uuid
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Sequence

import asyncpg

from .. import kunskapsluckor, omfang
from ..leads import upptagna
from ..tenants import arbetsytekoppling as kopplingar
from .lasskydd import skyddad_pool

from .base import (
    _ar_uuid,
    _avsandaradress,
    ar_svarskod,
    kontrollera_avsandare,
    kontrollera_mejlval,
    ny_svarskod,
    utgaende_avsandare,
    _kundfalt,
    _kundnamn,
    _kunduppgifter,
    AGENT_RUN_SAMMANDRAG,
    BEDOMNINGSFALT,
    ANALYTICS_COVERAGE,
    KUNDDATA_FALT,
    POLICY_FRAN_WEBBPLATS,
    LEADS_BUDGET_AGENT_TYPES,
    MEDDELANDE_AVSANDARE,
    RIKTADE_INSTALLNINGAR,
    SUPPORT_BUDGET_AGENT_TYPES,
    AKTIVA_MOTESLAGEN,
    KALENDERLEVERANTORER,
    MOTESTID_LAGEN,
    PRODUKTFALT,
    TESTSTATUS,
    UPPLAGGSFALT,
    kontrollera_kalenderkoppling,
    kontrollera_kalenderutskick,
    bk_belopp,
    bk_datum,
    giltigt_message_id,
    kontrollera_mote,
    kontrollera_mote_rad,
    kontrollera_motestid,
    kontrollera_bk_balans,
    kontrollera_bk_betalstatus,
    kontrollera_bk_granskningsstatus,
    kontrollera_bk_kalla,
    kontrollera_bk_riktning,
    kontrollera_bk_status,
    kontrollera_samtalslage,
    normalisera_kunddata,
    standard_samtalslage,
    status_transition_allowed,
)

logger = logging.getLogger("snajp-support.storage")

#: Prospektets profilfält (migration 031). ALLOWLIST, inte en genomsläpp:
#: kolumnnamnen sätts in i SQL-satsen som text, och det enda som gör det säkert
#: är att de aldrig kan komma från anroparen. Värdena går som parametrar.
_PROSPEKT_PROFILFALT = frozenset(
    {
        "orgnr",
        "ort",
        "postnr",
        "sni",
        "website",
        "anstallda",
        "omsattning",
        # Kontaktfältets fallback-trappa (migration 058) — se
        # app/leads/discovery.py:KONTAKTNIVAER. contact_name/contact_email
        # är EGNA kolumner sedan migration 010 och går inte via allowlisten.
        "contact_role",
        "contact_level",
        "contact_form_url",
        # Migration 081: kontaktpersonens telefon (registerkällan).
        "contact_phone",
        # Migration 108: länet (webbpoolens fördelning).
        "lan",
        # importerad_fran är INTE en kolumn (085: "ingen ny kolumn"). Den stod
        # här och fällde varje insert från Flytta till main med en
        # UndefinedColumnError, rapporterad som "migration 039 är inte körd"
        # (2026-10-18). Spårningen är flyttloggen och plattformshändelsen.
    }
)

#: Kolumnerna en projektion av prospects får be om (list_prospects(kolumner=)).
#: ALLOWLIST av samma skäl som profilfälten ovan: namnen sätts in i SQL:en.
_PROSPEKT_LASKOLUMNER = frozenset(
    {
        "id", "tenant_id", "company_name", "contact_name", "contact_email", "language_state",
        "status", "created_at", "icp_fit", "qualified", "disqualifiers", "score_breakdown",
        "score_total", "foretagsnyckel", "origin", "motivering", "niva", "profil_version",
        "jev", "lagesbeskrivning", "signaler", "webbrevision", "arkiverad_at", "synk_andrad_at",
        # Migration 158: påfyllnadens märkning (Antons regel 2026-11-24).
        "pafylld", "pafylld_skal",
        # Migration 190: efterkontrollens spår (P8).
        "kontaktspar", "efterkontroll_at",
        # Produkten (195) och den ansvariga (196, planen P11).
        "produkt_id", "ansvarig_anvandare",
    }
    | _PROSPEKT_PROFILFALT
)


def _prospektkolumner(kolumner: Sequence[str] | None) -> str:
    """`*` utan projektion, annars de begärda kolumnerna (alltid med id).
    En okänd kolumn är ett programmeringsfel och fäller anropet."""
    if kolumner is None:
        return "*"
    okanda = [k for k in kolumner if k not in _PROSPEKT_LASKOLUMNER]
    if okanda:
        raise ValueError(f"Okända prospektkolumner: {okanda}")
    return ", ".join(dict.fromkeys(("id", *kolumner)))


async def _init_connection(conn: asyncpg.Connection) -> None:
    # Frågornas antal och tid per anrop (app/matning.py, Server-Timing).
    from ..matning import logga_fraga

    conn.add_query_logger(logga_fraga)
    # pgvector skickas som text: '[0.1,0.2,...]'
    await conn.set_type_codec(
        "vector",
        encoder=lambda v: json.dumps(v, separators=(",", ":")),
        decoder=lambda v: json.loads(v),
        schema="public",
        format="text",
    )


async def _ingen_sessionsaterstallning(conn: asyncpg.Connection) -> None:
    """Poolens återställning vid release — medvetet tom.

    asyncpg:s standard kör `pg_advisory_unlock_all(); CLOSE ALL; UNLISTEN *;
    RESET ALL` vid varje release: en extra rundtur per lagringsanrop, ~20 %
    av frågorna i ett typiskt API-anrop (uppmätt 2026-10-10). Koden har inget
    sessionstillstånd att städa: set_config och `set local` är
    transaktionslokala, låsen är pg_advisory_xact_lock, och ingen LISTEN.
    En transaktion som lämnats öppen rullas ändå tillbaka av asyncpg innan
    den här anropas (Connection._reset).
    """


#: Giltiga API-nycklar i minnet: sha256 → (rad, giltig till). Se validate_api_key.
_NYCKEL_TTL_S = 30.0
#: last_used_at skrivs högst så här ofta per nyckel.
_SENAST_ANVAND_S = 300.0

#: mirror_meta-kolumner som synken skapar själv och som därför kan saknas i en
#: äldre spegel (se spegel_info). Ordningen är svarets ordning.
_SPEGEL_VALFRIA = ("lage", "synkad_at", "senaste_forsok_at", "senaste_utfall", "senaste_antal")


# -- Omfånget (planen P11 steg 3, app/omfang.py) ---------------------------
# Varje läsning av prospekt, trådar, meddelanden, kö och körningar som en
# användares begäran kan nå lägger till villkoret nedan. Utan aktivt omfång
# (ägare, admin, schemaläggaren, ett jobb) blir villkoret tomt och frågan är
# densamma som förut. Registret över läsningar som med flit inte filtreras står
# i storage/omfangsregister.py, och tests/invariants/test_inv_sec_019.py fäller
# en ny läsning som varken filtrerar eller står där.


def _omfang_prospekt(alias: str, nasta: int) -> tuple[str, list[Any]]:
    """Villkoret på ett prospekt (`alias.produkt_id`, `alias.ansvarig_anvandare`)
    och dess argument, numrerade från `$nasta`. Ett lead utan produkt syns inte
    för den som har valda produkter."""
    o = omfang.aktivt()
    if o is None:
        return "", []
    villkor: list[str] = []
    args: list[Any] = []
    if o.produkter is not None:
        villkor.append(f"{alias}.produkt_id = any(${nasta}::uuid[])")
        args.append(sorted(o.produkter))
        nasta += 1
    if o.bara_tilldelade:
        villkor.append(f"{alias}.ansvarig_anvandare::text = ${nasta}")
        args.append(o.anvandare)
    return "".join(f" and {v}" for v in villkor), args


def _omfang_via_prospekt(kolumn: str, nasta: int, *, valfritt: bool = False) -> tuple[str, list[Any]]:
    """Villkoret för en rad som pekar på ett prospekt (`kolumn` är id:t). Med
    `valfritt` syns en rad utan prospekt (supportens agentkörning, en listrad
    utan lead): den bär ingen insyn."""
    villkor, args = _omfang_prospekt("omf_p", nasta)
    if not villkor:
        return "", []
    finns = f"exists (select 1 from prospects omf_p where omf_p.id = {kolumn}{villkor})"
    if valfritt:
        return f" and ({kolumn} is null or {finns})", args
    return f" and {finns}", args


def _omfang_via_trad(kolumn: str, nasta: int) -> tuple[str, list[Any]]:
    """Villkoret för en rad som pekar på en tråd (`kolumn` är trådens id)."""
    villkor, args = _omfang_prospekt("omf_p", nasta)
    if not villkor:
        return "", []
    return (
        " and exists (select 1 from outreach_threads omf_t join prospects omf_p on omf_p.id = omf_t.prospect_id"
        f" where omf_t.id = {kolumn}{villkor})"
    ), args


def _omfang_korning(nasta: int) -> tuple[str, list[Any]]:
    """Villkoret på en körning i leads_job_ledger: körningens produkt och, vid
    bara tilldelade, den som startade den (`korning.startad_av`)."""
    o = omfang.aktivt()
    if o is None:
        return "", []
    villkor: list[str] = []
    args: list[Any] = []
    if o.produkter is not None:
        villkor.append(f"korning ->> 'produkt_id' = any(${nasta}::text[])")
        args.append(sorted(o.produkter))
        nasta += 1
    if o.bara_tilldelade:
        villkor.append(f"korning ->> 'startad_av' = ${nasta}")
        args.append(o.anvandare)
    return "".join(f" and {v}" for v in villkor), args


def _row(record: asyncpg.Record | None) -> dict[str, Any] | None:
    if record is None:
        return None
    data = dict(record)
    for key, value in data.items():
        if hasattr(value, "isoformat"):
            data[key] = value.isoformat()
        elif key == "id" or key.endswith("_id"):
            data[key] = str(value) if value is not None else None
        elif key == "sentiment" and value is not None:
            data[key] = float(value)
    return data


#: jsonb-kolumnerna i produkternas tabeller (migration 195). asyncpg lämnar
#: jsonb som text utan en registrerad kodare.
_PRODUKT_JSON = ("lankar", "malgrupp")
_UPPLAGG_JSON = ("falt", "exempel")
_TEST_JSON = ("armar",)


def _jsonrad(record: asyncpg.Record | None, jsonfalt: tuple[str, ...]) -> dict[str, Any] | None:
    """`_row` med jsonb-kolumnerna avkodade."""
    rad = _row(record)
    if rad is None:
        return None
    for falt in jsonfalt:
        if isinstance(rad.get(falt), str):
            rad[falt] = json.loads(rad[falt])
    return rad


def _satt_sats(falt: dict[str, Any], jsonfalt: tuple[str, ...]) -> tuple[str, list[Any]]:
    """`kolumn = $n, ` för varje fält, från $3 (efter tenant_id och id), och
    värdena i samma ordning. Kolumnnamnen kommer ur en fast lista hos anroparen."""
    delar, varden = [], []
    for plats, (kolumn, varde) in enumerate(falt.items(), start=3):
        if kolumn in jsonfalt:
            delar.append(f"{kolumn} = ${plats}::jsonb, ")
            varden.append(None if varde is None else json.dumps(varde, ensure_ascii=False, default=str))
        else:
            delar.append(f"{kolumn} = ${plats}, ")
            varden.append(varde)
    return "".join(delar), varden


def _forslag_rad(record: asyncpg.Record) -> dict[str, Any]:
    """Ett utkast ur ss_kb_forslag. `varningar` är jsonb, som asyncpg lämnar
    som text utan en registrerad kodare."""
    rad = _row(record)
    if isinstance(rad.get("varningar"), str):
        rad["varningar"] = json.loads(rad["varningar"])
    if rad.get("confidence") is not None:
        rad["confidence"] = round(float(rad["confidence"]), 2)
    # skapad_av (157) är uuid men slutar inte på _id: text, som i minneslagret.
    if rad.get("skapad_av") is not None:
        rad["skapad_av"] = str(rad["skapad_av"])
    return _avkoda_jsonb(rad, "belagg")

#: jsonb-fälten på en rad i ss_kb_skanningar (migration 191).
_SKANNING_JSONB = ("profiler", "adresser", "forlopp", "utfall")

def _json_eller_null(varde: Any) -> str | None:
    """Text till en jsonb-kolumn. NUL går inte att lagra i jsonb och tas bort."""
    return None if varde is None else json.dumps(_utan_nul(varde), ensure_ascii=False)

def _krav_saljfalt(slag: str | None, ursprung: str | None) -> None:
    """Samma ValueError som minneslagret, i stället för databasens
    CheckViolation (ss_knowledge_base_slag_check, migration 191)."""
    from ..config import KB_URSPRUNG, SALJSLAG

    if slag is not None and slag not in SALJSLAG:
        raise ValueError(f"okänt slag för ett säljfaktum: {slag!r}")
    if ursprung is not None and ursprung not in KB_URSPRUNG:
        raise ValueError(f"okänt ursprung för en artikel: {ursprung!r}")

#: RRF-konstanten. 60 är standarden (Elasticsearch, OpenSearch, Qdrant) och
#: fungerar utan korpus-specifik tuning — poängen 1/(k+rang) gör att en
#: förstaplats väger tungt utan att ensam dominera en artikel som rankar
#: hyggligt i BÅDA listorna.
_RRF_K = 60

def _rrf_fusion(
    vektor: list[dict[str, Any]], fulltext: list[dict[str, Any]], *, limit: int
) -> list[dict[str, Any]]:
    """Reciprocal Rank Fusion över två rankade träfflistor.

    Ren funktion med flit — sammanslagningen är det enda i hybridssökningen
    som går att falsifiera utan databas, och då ska den ligga där ett test
    når den. Poäng per dokument: summan av 1/(k + rang) i varje lista där
    det förekommer. Dokumentets FÄLT tas från den lista som rankade det
    först (vektorns similarity är den mer informativa siffran när båda
    hittade samma artikel).
    """
    poang: dict[str, float] = {}
    rader: dict[str, dict[str, Any]] = {}
    for lista in (vektor, fulltext):
        for rang, rad in enumerate(lista):
            nyckel = str(rad["id"])
            poang[nyckel] = poang.get(nyckel, 0.0) + 1.0 / (_RRF_K + rang + 1)
            rader.setdefault(nyckel, rad)
    ordnade = sorted(poang, key=lambda n: poang[n], reverse=True)
    return [rader[n] for n in ordnade[:limit]]


def _bk_rad(record: asyncpg.Record | None) -> dict[str, Any] | None:
    """En bk_underlag-rad med `granskning` (jsonb, migration 096) avkodad."""
    return _avkoda_jsonb(_row(record), "granskning")


def _avkoda_jsonb(data: dict[str, Any] | None, *nycklar: str) -> dict[str, Any] | None:
    """jsonb-kolumner kommer tillbaka som TEXT från asyncpg.

    Utan en typkodare avkodar asyncpg varken json eller jsonb — värdet blir en
    sträng som SER rätt ut i en logg och i ett JSON-svar, och först konsumenten
    märker något. `step_log` nådde adminytans spårvy som en sträng, och sidan
    föll på `steps.map is not a function`; det syntes aldrig i sviten, eftersom
    MemoryStorage lämnar riktiga listor.

    Kodaren sätts INTE globalt i `_init_connection`: fyra anropsställen i den
    här filen avkodar redan för hand (`json.loads` med isinstance-vakt), och en
    global kodare hade gett dem en dict att köra json.loads på. Avkodningen bor
    därför där kolumnen läses, som redan är mönstret här.
    """
    if data is None:
        return None
    for nyckel in nycklar:
        if isinstance(data.get(nyckel), str):
            try:
                data[nyckel] = json.loads(data[nyckel])
            except (ValueError, TypeError):
                # Ett ovärderbart fält är bättre än en 500 i ett driftverktyg.
                pass
    return data


def _avkoda_prospekt(data: dict[str, Any] | None) -> dict[str, Any] | None:
    """Prospektets enda jsonb-kolumn, avkodad EN gång för alla fyra läsvägar.

    `score_breakdown` är den enda jsonb-kolumnen på `prospects` (migration 031),
    och den nådde frontenden som en sträng. Följden var att /dashboard/leads,
    /admin/leads och /admin/contacts kraschade i webbläsaren med

        e.score_breakdown?.find is not a function

    och sidan ersattes av webbläsarens egen felruta — alltså inget serverfel,
    ingenting i loggen, och statuskoden 200 hela vägen.

    Det är SAMMA fel som docstringen ovanför redan beskriver för `step_log`,
    och det uppstod igen av samma två skäl: avkodningen bor per anropsställe,
    och sviten kör mot MemoryStorage, som lämnar riktiga listor. En kolumn som
    läggs till senare (031 kom långt efter de här funktionerna) ärver alltså
    ingenting och testas inte.

    Egen funktion och inte fyra `_avkoda_jsonb(...)`-anrop: nästa jsonb-kolumn
    på prospects ska behöva läggas till på ETT ställe, inte fyra. Fyra platser
    som måste ändras tillsammans är hur den här buggen såg ut från början.
    """
    return _avkoda_jsonb(
        data, "score_breakdown", "jev", "signaler", "webbrevision", "kontaktspar", "handelser", "handelser_utfall"
    )


def _utan_nul(varde: Any) -> Any:
    """NUL-tecknet ur varje sträng: Postgres text och jsonb vägrar det, och en
    skrapad sida eller en sökträff kan bära det. Minnet släpper igenom det."""
    if isinstance(varde, str):
        return varde.replace("\x00", "")
    if isinstance(varde, dict):
        return {str(k).replace("\x00", ""): _utan_nul(v) for k, v in varde.items()}
    if isinstance(varde, (list, tuple)):
        return [_utan_nul(v) for v in varde]
    return varde


def _spar_json(spar: Any) -> str:
    """Efterkontrollens spår (migration 190) som jsonb-text, utan NUL."""
    return json.dumps(_utan_nul(spar), ensure_ascii=False, default=str)


#: Kontaktfälten efterkontrollen får skriva på raden (app/leads/efterkontroll.py).
#: ALLOWLIST: namnen sätts in i SQL:en.
_EFTERKONTROLL_FALT = ("website", "contact_email", "contact_phone")

#: Ett avslutat ringprospekt kontrolleras inte igen (app/leads/samtal.py:_KLARA).
_KLARA_STATUSAR = ("lost", "suppressed", "meeting", "won")


#: Namnet i create_tenants upsert: kundens sparade namn står kvar, annars det
#: nya. En konstant utan anroparens värden; satsen byggs aldrig ur indata.
_NAMN_VID_OMTAG = (
    "case when coalesce((to_jsonb(ss_tenants) ->> 'namn_fran_kund')::boolean, false) "
    "then ss_tenants.name else excluded.name end"
)


class PostgresStorage:
    name = "postgres"

    def __init__(self, pool: asyncpg.Pool) -> None:
        # Granskarens lås (K1, app/storage/lasskydd.py): varje anslutning lagringen lämnar
        # ut, också de utan kundens omfång, öppnas skrivskyddad under granskarens session.
        self.pool = skyddad_pool(pool)
        self._nycklar: dict[str, tuple[dict[str, Any], float]] = {}

    @classmethod
    async def connect(cls, database_url: str) -> "PostgresStorage":
        # 20, inte 5 (2026-10-09): leadsarbetarna (LEADS_WORKERS), chatten och
        # webbens anrop delar poolen, och med fler parallella researchjobb
        # köade de om anslutningarna. Railways Postgres tar 100.
        pool = await asyncpg.create_pool(
            database_url,
            min_size=1,
            max_size=int(os.environ.get("DB_POOL_MAX", "20")),
            init=_init_connection,
            reset=_ingen_sessionsaterstallning,
            # Tidsgränser (2026-11-09, Fas 0-fyndet K6). Utan dem väntade en
            # anslutning 60 s på en död värd och en fråga hur länge som helst
            # på en låst rad, med en av poolens platser upptagen så länge.
            # Tio sekunder att ansluta; en fråga får en minut (den långsammaste
            # läsvägen tog 2 s vid mätningen). Miljövariablerna finns för den
            # som måste köra något tyngre för hand.
            timeout=float(os.environ.get("DB_CONNECT_TIMEOUT_S", "10")),
            command_timeout=float(os.environ.get("DB_COMMAND_TIMEOUT_S", "60")),
            # Statement-cachen PÅ (asyncpg:s standard, 100 per anslutning).
            # Den stod på 0 för Supabases transaction pooler, som inte finns
            # kvar: utan cache förbereddes varje parametriserad fråga i en
            # egen rundtur före körningen. Efter en migrering kan en cachad
            # `select *` fallera en gång (InvalidCachedStatementError) —
            # app/main.py tömmer då poolen och svarar 503 utan kropp, som
            # webbens proxy gör om för GET.
        )
        return cls(pool)

    @asynccontextmanager
    async def _scoped(self, tenant_id: str):
        """Transaktion med app.tenant_id satt, så RLS-policyerna gäller."""
        try:
            async with self.pool.acquire() as conn:
                async with conn.transaction():
                    await conn.fetchval(
                        "select set_config('app.tenant_id', $1, true)", tenant_id
                    )
                    yield conn
        except (asyncpg.exceptions.InvalidCachedStatementError, asyncpg.exceptions.OutdatedSchemaCacheError):
            # En migrering ändrade en tabell som en cachad fråga läser
            # (statement-cachen, se connect). asyncpg gör om sådana frågor
            # själv utanför transaktioner, men inte här. Alla anslutningar
            # byts så att nästa försök — även bakgrundsjobbens — förbereder
            # frågan på nytt; HTTP-anropet svarar 503 (app/main.py).
            await self.pool.expire_connections()
            raise

    # -- Tenants ------------------------------------------------------------

    async def create_tenant(
        self, *, slug: str, name: str, kraver_avtal: bool | None = None
    ) -> dict[str, Any]:
        # Administrativ operation — körs utan tenant-kontext (kräver master-nyckel i API-lagret).
        #
        # kraver_avtal: None utelämnar kolumnen så att databasens standard
        # gäller (true sedan migration 118). Upserten skriver bara name, så en
        # befintlig tenants avtalsgrind ändras aldrig av ett omtag.
        #
        # Namnet skrivs INTE över när kunden själv sparat det (namn_fran_kund,
        # migration 187). Varje ny nyckel går hit med arbetsytans namn, och
        # kundens företagsnamn i foten blev då "… workspace" igen
        # (granskningen 2026-12-05). Kolumnen läses ur to_jsonb så att
        # uppstarten av en ny kund inte faller om migrationen inte körts än.
        async with self.pool.acquire() as conn:
            if kraver_avtal is None:
                record = await conn.fetchrow(
                    f"""
                    insert into ss_tenants (slug, name) values ($1, $2)
                    on conflict (slug) do update set name = {_NAMN_VID_OMTAG}
                    returning *
                    """,
                    slug,
                    name,
                )
            else:
                record = await conn.fetchrow(
                    f"""
                    insert into ss_tenants (slug, name, kraver_avtal) values ($1, $2, $3)
                    on conflict (slug) do update set name = {_NAMN_VID_OMTAG}
                    returning *
                    """,
                    slug,
                    name,
                    kraver_avtal,
                )
        return _row(record)

    async def set_tenant_kraver_avtal(
        self, tenant_id: str, *, kraver_avtal: bool
    ) -> dict[str, Any] | None:
        # Samma väg och samma policy (ss_tenants_admin_write, 029) som
        # set_tenant_active: oskopad, bakom require_master_key.
        async with self.pool.acquire() as conn:
            record = await conn.fetchrow(
                "update ss_tenants set kraver_avtal = $2 where id = $1 returning *",
                tenant_id,
                kraver_avtal,
            )
        return _row(record)

    async def get_tenant(self, tenant_id: str) -> dict[str, Any] | None:
        # Kundregistrets avsändaruppgifter (orgnr, företagsadress, policy_url)
        # läggs ovanpå tenantraden: utskicksfoten och send_guard läser dem ur
        # tenant-dicten, och utan joinen fanns fälten bara i MemoryStorage —
        # varje skarpt utskick föll på regel 1 utan att någon förstod varför.
        # Läsningen kräver policyn ss_customer_details_tenant_read (073).
        #
        # policy_url_kalla (187) läses ur to_jsonb(d) och inte som d.kolumn:
        # get_tenant ligger på vägen för varje utskick, och en kolumn som
        # saknas (migrationen inte körd än) ska ge null, inte fälla frågan.
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                select t.*,
                       d.orgnr,
                       d.foretagsadress as postal_address,
                       d.policy_url,
                       to_jsonb(d) ->> 'policy_url_kalla' as policy_url_kalla,
                       to_jsonb(d) ->> 'juridiskt_namn' as juridiskt_namn
                from ss_tenants t
                left join ss_customer_details d on d.tenant_id = t.id
                where t.id = $1
                """,
                tenant_id,
            )
        return _row(record)

    async def set_tenant_active(self, tenant_id: str, *, active: bool) -> dict[str, Any] | None:
        # OSKOPAD med flit: administrativ skrivning bakom require_master_key,
        # samma policy (ss_tenants_admin_write, 029) som create_tenant.
        #
        # Status (080) skrivs i SAMMA sats: en avstängning via den gamla
        # aktiv-vägen ska inte lämna etiketten på 'aktiv' — spärren och
        # avsikten får aldrig säga olika saker. En PAUSAD kund som
        # återaktiveras här blir 'aktiv' igen, vilket är rätt: båda vägarna
        # öppnar kontot.
        async with self.pool.acquire() as conn:
            record = await conn.fetchrow(
                """
                update ss_tenants
                   set active = $2,
                       status = case when $2 then 'aktiv' else 'avstangd' end
                 where id = $1 returning *
                """,
                tenant_id,
                active,
            )
        # Avstängningen ska gälla direkt i den här processen, inte efter
        # nyckelcachens 30 s (validate_api_key).
        self._nycklar.clear()
        return _row(record)

    async def set_tenant_status(self, tenant_id: str, *, status: str) -> dict[str, Any] | None:
        # Samma väg och samma policy som set_tenant_active. active härleds ur
        # status — check-villkoret ss_tenants_status_valid (080) är domaren
        # för värdemängden, API-lagret validerar dessutom före anropet.
        async with self.pool.acquire() as conn:
            record = await conn.fetchrow(
                """
                update ss_tenants
                   set status = $2,
                       active = ($2 = 'aktiv')
                 where id = $1 returning *
                """,
                tenant_id,
                status,
            )
        # Avstängningen ska gälla direkt i den här processen, inte efter
        # nyckelcachens 30 s (validate_api_key).
        self._nycklar.clear()
        return _row(record)

    async def get_tenant_products(self, tenant_id: str) -> list[str] | None:
        # OSKOPAD med flit, samma väg och samma policy som
        # list_tenants_with_stats (064_workspaces_admin_read): `workspaces`
        # bär workspace-RLS, inte tenant-RLS, så en tenant-skopad anslutning
        # ser noll rader. Policyn tillåter snajp_app att läsa när INGEN
        # tenant-kontext är satt, och frågan läser bara products-kolumnen.
        # Tidigast skapade arbetsytan vinner när flera delar tenant.
        async with self.pool.acquire() as conn:
            record = await conn.fetchrow(
                """
                select products from workspaces
                where ss_tenant_id = $1
                order by created_at
                limit 1
                """,
                tenant_id,
            )
        if record is None:
            return None
        return list(record["products"] or [])

    async def list_tenants(self) -> list[dict[str, Any]]:
        # Administrativ, körs utan tenant-kontext: pollern måste se alla tenants
        # för att kunna hämta post åt var och en. RLS-policyn tenant_lookup
        # tillåter select när app.tenant_id inte är satt.
        async with self.pool.acquire() as conn:
            records = await conn.fetch(
                "select * from ss_tenants where active order by created_at"
            )
        return [_row(r) for r in records]

    async def list_alla_tenant_ids(self) -> list[str]:
        # Som list_tenants utan tenant-kontext (tenant_lookup), men bara id:t
        # och även inaktiva kunder: städjobbets löfte gäller en pausad kund också.
        async with self.pool.acquire() as conn:
            records = await conn.fetch("select id from ss_tenants order by created_at")
        return [str(r["id"]) for r in records]

    # -- Inkorgar -----------------------------------------------------------

    async def list_mailboxes(self, tenant_id: str) -> list[dict[str, Any]]:
        # secret_enc följer med (Fernet-krypterat, migration 077): pollern och
        # synken behöver det för att låsa upp lösenordet. API-svaren plockar
        # ALDRIG med fältet ut till klienten — se list_inbox_mailboxes.
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select id, tenant_id, provider, address, status, imap_host,
                       secret_enc, last_sync_at, last_error, syfte,
                       imap_last_uid, imap_uidvalidity
                from ss_mailboxes where tenant_id = $1 order by created_at
                """,
                tenant_id,
            )
        return [_row(r) for r in records]

    async def upsert_mailbox(
        self,
        tenant_id: str,
        *,
        provider: str,
        address: str,
        imap_host: str | None = None,
        secret_enc: str | None = None,
        syfte: str = "support",
    ) -> dict[str, Any]:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                insert into ss_mailboxes
                    (tenant_id, provider, address, status, imap_host, secret_enc, syfte)
                values ($1, $2, lower(trim($3)), 'active', $4, $5, $6)
                on conflict (tenant_id, address) do update set
                    provider = excluded.provider,
                    imap_host = excluded.imap_host,
                    secret_enc = excluded.secret_enc,
                    syfte = excluded.syfte,
                    status = 'active',
                    last_error = null
                returning *
                """,
                tenant_id, provider, address, imap_host, secret_enc, syfte,
            )
        return _row(record)

    async def delete_mailbox(self, tenant_id: str, mailbox_id: str) -> bool:
        async with self._scoped(tenant_id) as conn:
            resultat = await conn.execute(
                "delete from ss_mailboxes where tenant_id = $1 and id = $2",
                tenant_id, mailbox_id,
            )
        return resultat.endswith("1")

    # -- Kunddata -----------------------------------------------------------

    async def touch_mailbox_sync(
        self, tenant_id: str, mailbox_id: str, *, last_error: str | None
    ) -> None:
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                """update ss_mailboxes set last_sync_at = now(), last_error = $3
                   where tenant_id = $1 and id = $2""",
                tenant_id, mailbox_id, last_error,
            )

    async def satt_imap_marke(
        self, tenant_id: str, mailbox_id: str, *, last_uid: int, uidvalidity: int | None
    ) -> None:
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                """update ss_mailboxes set imap_last_uid = $3, imap_uidvalidity = $4
                   where tenant_id = $1 and id = $2""",
                tenant_id, mailbox_id, int(last_uid), uidvalidity,
            )

    async def find_or_create_customer(
        self, tenant_id: str, *, email: str | None, phone: str | None, name: str | None
    ) -> dict[str, Any]:
        async with self._scoped(tenant_id) as conn:
            for id_type, value in (("email", email), ("phone", phone)):
                if not value:
                    continue
                record = await conn.fetchrow(
                    """
                    select c.* from ss_customers c
                    join ss_customer_identifiers i on i.customer_id = c.id
                    where c.tenant_id = $1 and i.tenant_id = $1
                      and i.type = $2 and lower(i.value) = lower($3)
                    """,
                    tenant_id,
                    id_type,
                    value,
                )
                if record:
                    return _row(record)
            customer = await conn.fetchrow(
                "insert into ss_customers (tenant_id, name) values ($1, $2) returning *",
                tenant_id,
                name,
            )
            for id_type, value in (("email", email), ("phone", phone)):
                if value:
                    await conn.execute(
                        """
                        insert into ss_customer_identifiers (tenant_id, customer_id, type, value)
                        values ($1, $2, $3, lower($4)) on conflict do nothing
                        """,
                        tenant_id,
                        customer["id"],
                        id_type,
                        value,
                    )
            return _row(customer)

    async def get_customer_history(
        self, tenant_id: str, customer_id: str
    ) -> list[dict[str, Any]]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                -- Tiebreakern gör radordningen DEFINIERAD. Utan andra
                -- sorteringsnyckel är ordningen mellan rader med samma
                -- created_at odefinierad i SQL, och support_agent plockar då
                -- fel tre ärenden ur history[:MAX_HISTORY_TICKETS].
                --
                -- Här räcker id, till skillnad från i MemoryStorage: exakt
                -- lika created_at kan bara uppstå för ärenden skapade i SAMMA
                -- transaktion (now() är transaktionens tidsstämpel), och varje
                -- ärende skapas i sin egen request. Ordningen mellan två
                -- sådana är godtycklig men stabil, vilket är tillräckligt —
                -- de är samtidiga och har ingen sann inbördes ordning.
                -- conversation_id kommer ur joinen, INTE ur ss_tickets:
                -- kolumnen finns inte där (se 002_snajp_support.sql), den
                -- sitter på ss_conversations.ticket_id, som är unique — ett
                -- ärende har högst ett samtal.
                --
                -- Utan joinen saknade ticket-dicten fältet helt, medan
                -- MemoryStorage sätter det (memory.py). Följden var att
                -- arbetsminne.alla_samtalsrader kastade KeyError mot Postgres
                -- men aldrig i sviten, och kraschen kom EFTER att svaret
                -- redan tagits fram — LLM-anropet betalt, svaret bortkastat,
                -- kunden fick "Svaret gick inte att ta fram".
                --
                -- LEFT join, inte inner: ett ärende utan samtal ska ligga kvar
                -- i historiken med conversation_id = NULL, inte försvinna ur
                -- den. Läsaren måste tåla NULL.
                select t.*, c.id as conversation_id
                from ss_tickets t
                left join ss_conversations c
                  on c.ticket_id = t.id and c.tenant_id = t.tenant_id
                where t.tenant_id = $1 and t.customer_id = $2
                order by t.created_at desc, t.id desc limit 20
                """,
                tenant_id,
                customer_id,
            )
        return [_row(r) for r in records]

    async def create_ticket(
        self,
        tenant_id: str,
        *,
        customer_id: str,
        subject: str,
        category: str,
        channel: str,
        priority: str = "normal",
        is_test: bool = False,
    ) -> dict[str, Any]:
        async with self._scoped(tenant_id) as conn:
            ticket = await conn.fetchrow(
                """
                insert into ss_tickets (tenant_id, customer_id, subject, category, channel, priority, is_test)
                values ($1, $2, $3, $4, $5, $6, $7) returning *
                """,
                tenant_id,
                customer_id,
                subject,
                category,
                channel,
                priority,
                is_test,
            )
            conversation = await conn.fetchrow(
                "insert into ss_conversations (tenant_id, ticket_id, channel) values ($1, $2, $3) returning *",
                tenant_id,
                ticket["id"],
                channel,
            )
        result = _row(ticket)
        result["conversation_id"] = str(conversation["id"])
        return result

    async def get_ticket(self, tenant_id: str, ticket_id: str) -> dict[str, Any] | None:
        async with self._scoped(tenant_id) as conn:
            ticket = await conn.fetchrow(
                "select * from ss_tickets where tenant_id = $1 and id = $2",
                tenant_id,
                ticket_id,
            )
            if not ticket:
                return None
            conversation = await conn.fetchrow(
                "select id from ss_conversations where tenant_id = $1 and ticket_id = $2",
                tenant_id,
                ticket_id,
            )
            messages = []
            if conversation:
                messages = await conn.fetch(
                    """
                    select * from ss_messages
                    where tenant_id = $1 and conversation_id = $2
                    order by created_at
                    """,
                    tenant_id,
                    conversation["id"],
                )
        result = _row(ticket)
        result["conversation_id"] = str(conversation["id"]) if conversation else None
        result["messages"] = [_row(m) for m in messages]
        return result

    async def update_ticket(
        self,
        tenant_id: str,
        ticket_id: str,
        *,
        status: str | None = None,
        category: str | None = None,
        priority: str | None = None,
        escalation_reason: str | None = None,
        is_test: bool | None = None,
    ) -> dict[str, Any] | None:
        async with self._scoped(tenant_id) as conn:
            current = await conn.fetchrow(
                "select * from ss_tickets where tenant_id = $1 and id = $2",
                tenant_id,
                ticket_id,
            )
            if not current:
                return None
            new_status = current["status"]
            if status and status_transition_allowed(current["status"], status):
                new_status = status
            record = await conn.fetchrow(
                """
                update ss_tickets set
                  status = $3,
                  category = coalesce($4, category),
                  priority = coalesce($5, priority),
                  escalation_reason = coalesce($6, escalation_reason),
                  is_test = case when $7::boolean is null then is_test else $7 end,
                  updated_at = now()
                where tenant_id = $1 and id = $2 returning *
                """,
                tenant_id,
                ticket_id,
                new_status,
                category,
                priority,
                escalation_reason,
                is_test,
            )
        return _row(record)

    async def save_message(
        self,
        tenant_id: str,
        *,
        conversation_id: str,
        direction: str,
        content: str,
        sentiment: float | None = None,
        has_image: bool = False,
        author: str | None = None,
    ) -> dict[str, Any]:
        if author is not None and author not in MEDDELANDE_AVSANDARE:
            # Samma villkor som ss_messages_author_check — kontrollerat före
            # anropet så att minnet och Postgres avvisar exakt samma värden.
            raise ValueError(f"Okänd avsändare: {author!r}")
        async with self._scoped(tenant_id) as conn:
            owner = await conn.fetchval(
                "select tenant_id from ss_conversations where id = $1", conversation_id
            )
            if owner is None or str(owner) != tenant_id:
                raise ValueError("Konversationen tillhör inte denna tenant.")
            record = await conn.fetchrow(
                """
                insert into ss_messages
                  (tenant_id, conversation_id, direction, content, sentiment, has_image, author)
                values ($1, $2, $3, $4, $5, $6, $7) returning *
                """,
                tenant_id,
                conversation_id,
                direction,
                content,
                sentiment,
                has_image,
                author,
            )
        return _row(record)

    async def find_customer(self, tenant_id: str, *, email: str) -> dict[str, Any] | None:
        if not email:
            return None
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                select c.* from ss_customers c
                join ss_customer_identifiers i on i.customer_id = c.id
                where c.tenant_id = $1 and i.tenant_id = $1
                  and i.type = 'email' and lower(i.value) = lower($2)
                """,
                tenant_id,
                email,
            )
        return _row(record)

    async def list_trial_paminnelse_kandidater(self, *, idag: date) -> list[dict[str, Any]]:
        # OSKOPAD: plattformssvep över alla arbetsytor, samma villkor som
        # 029/064 (läsning bara utan tenant-kontext). Ägarens mejl läses ur
        # auth.users via profiles (grant + policy i migration 074). En ägare
        # per arbetsyta — den först skapade profilen vinner vid flera.
        async with self.pool.acquire() as conn:
            records = await conn.fetch(
                """
                select distinct on (w.id)
                       w.id::text as workspace_id,
                       w.name,
                       w.trial_slut,
                       u.email,
                       (w.trial_slut - $1::date) as dagar_kvar
                from workspaces w
                join profiles p on p.workspace_id = w.id and p.role = 'owner'
                join auth.users u on u.id = p.id
                left join ss_customer_details d on d.tenant_id = w.ss_tenant_id
                where coalesce(w.is_demo, false) = false
                  and w.trial_slut in ($1::date + 7, $1::date + 1)
                  and d.avtal_signerat is null
                  and not exists (
                      select 1 from trial_paminnelser tp
                      where tp.workspace_id = w.id
                        and tp.typ = case
                              when w.trial_slut = $1::date + 7 then '7_dagar'
                              else '1_dag'
                            end
                  )
                order by w.id, p.created_at
                """,
                idag,
            )
        return [dict(r) for r in records]

    async def ar_medlem(self, tenant_id: str, anvandare: str) -> bool:
        """Är användaren medlem i en arbetsyta som pekar på kunden?
        (granskningen S11). OSKOPAD som list_notismottagare: profiles läses
        bara utan tenant-kontext (074)."""
        async with self.pool.acquire() as conn:
            return bool(
                await conn.fetchval(
                    """
                    select exists (
                      select 1 from workspaces w
                        join profiles p on p.workspace_id = w.id
                       where w.ss_tenant_id = $1::uuid and p.id = $2::uuid
                    )
                    """,
                    tenant_id,
                    anvandare,
                )
            )

    async def list_notismottagare(self, tenant_id: str) -> list[dict[str, Any]]:
        # OSKOPAD, som list_trial_paminnelse_kandidater: profiles och
        # auth.users läses bara utan tenant-kontext (074), och
        # notification_preferences har en läspolicy för snajp_app (043).
        # Alla medlemmar i arbetsytor som pekar på kunden, en rad per person.
        async with self.pool.acquire() as conn:
            records = await conn.fetch(
                """
                select distinct on (p.id)
                       p.id::text as user_id,
                       u.email,
                       p.role as roll,
                       w.locale,
                       np.email_enabled,
                       np.events
                from workspaces w
                join profiles p on p.workspace_id = w.id
                join auth.users u on u.id = p.id
                left join notification_preferences np on np.user_id = p.id
                where w.ss_tenant_id = $1::uuid
                  and u.email is not null
                order by p.id, p.created_at
                """,
                tenant_id,
            )
        return [
            {**dict(r), "events": list(r["events"]) if r["events"] is not None else None}
            for r in records
        ]

    async def spara_signaturfil(
        self, tenant_id: str, *, filnamn: str, mime: str, data: bytes
    ) -> dict[str, Any]:
        # Plattformstabell (210): skrivs utan tenant-kontext, med kundens id i raden.
        async with self.pool.acquire() as conn:
            rad = await conn.fetchrow(
                """
                insert into signaturfiler (tenant_id, filnamn, mime, storlek, data)
                values ($1::uuid, $2, $3, $4, $5)
                returning id::text as id, filnamn, mime, storlek
                """,
                tenant_id,
                filnamn,
                mime,
                len(data),
                data,
            )
        return dict(rad)

    async def hamta_signaturfil(self, fil_id: str) -> dict[str, Any] | None:
        async with self.pool.acquire() as conn:
            rad = await conn.fetchrow(
                "select mime, filnamn, data from signaturfiler where id = $1::uuid", fil_id
            )
        return {"mime": rad["mime"], "filnamn": rad["filnamn"], "data": bytes(rad["data"])} if rad else None

    async def rakna_signaturfiler(self, tenant_id: str) -> tuple[int, int]:
        async with self.pool.acquire() as conn:
            rad = await conn.fetchrow(
                "select count(*) as antal, coalesce(sum(storlek), 0) as byte from signaturfiler where tenant_id = $1::uuid",
                tenant_id,
            )
        return int(rad["antal"]), int(rad["byte"])

    async def reservera_notis(
        self, tenant_id: str, *, user_id: str, handelse: str, objekt: str
    ) -> str | None:
        async with self.pool.acquire() as conn:
            varde = await conn.fetchval(
                """
                insert into notis_utskick (tenant_id, user_id, handelse, objekt)
                values ($1::uuid, $2::uuid, $3, $4)
                on conflict (tenant_id, user_id, handelse, objekt) do nothing
                returning id::text
                """,
                tenant_id,
                user_id,
                handelse,
                objekt,
            )
        return varde

    async def rakna_notiser(self, tenant_id: str, *, user_id: str, sedan: datetime) -> int:
        async with self.pool.acquire() as conn:
            antal = await conn.fetchval(
                """
                select count(*) from notis_utskick
                where user_id = $1::uuid and created_at >= $2
                  and utfall in ('skickad', 'samlad')
                """,
                user_id,
                sedan,
            )
        return int(antal or 0)

    async def satt_notis_utfall(self, tenant_id: str, notis_id: str, utfall: str) -> None:
        async with self.pool.acquire() as conn:
            await conn.execute(
                "update notis_utskick set utfall = $3 where id = $2::uuid and tenant_id = $1::uuid",
                tenant_id,
                notis_id,
                utfall,
            )

    async def slapp_notis(self, tenant_id: str, notis_id: str) -> None:
        async with self.pool.acquire() as conn:
            await conn.execute(
                "delete from notis_utskick where id = $2::uuid and tenant_id = $1::uuid",
                tenant_id,
                notis_id,
            )

    async def spara_trial_paminnelse(
        self, *, workspace_id: str, typ: str, skickad_till: str
    ) -> bool:
        async with self.pool.acquire() as conn:
            record = await conn.fetchrow(
                """
                insert into trial_paminnelser (workspace_id, typ, skickad_till)
                values ($1, $2, $3)
                on conflict (workspace_id, typ) do nothing
                returning id
                """,
                workspace_id,
                typ,
                skickad_till,
            )
        return record is not None

    async def list_customer_emails(self, tenant_id: str) -> list[str]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select lower(value) as email from ss_customer_identifiers
                where tenant_id = $1 and type = 'email'
                order by 1
                """,
                tenant_id,
            )
        return [r["email"] for r in records]

    async def anvandare_for_adress(self, adress: str) -> dict[str, Any] | None:
        # OSKOPAD, som list_notismottagare: profiles och auth.users läses bara
        # utan tenant-kontext (074), och frågan ställs innan kunden är känd.
        # Exakt jämförelse (aldrig like), och alla träffar hämtas, även de
        # utan kund, så att mer än en träff ger None: hellre inget än fel kund.
        from .base import anvandaradress

        text = anvandaradress(adress)
        if text is None:
            return None
        async with self.pool.acquire() as conn:
            records = await conn.fetch(
                """
                select p.id::text as user_id,
                       p.workspace_id::text as workspace_id,
                       w.ss_tenant_id::text as tenant_id,
                       u.email,
                       p.role as roll,
                       w.locale
                from auth.users u
                join profiles p on p.id = u.id
                join workspaces w on w.id = p.workspace_id
                where lower(btrim(u.email)) = $1
                limit 2
                """,
                text,
            )
        if len(records) != 1 or not records[0]["tenant_id"]:
            return None
        return dict(records[0])

    # -- Samtalsläge (migration 066) ----------------------------------------

    async def get_chat_state(self, tenant_id: str, customer_id: str) -> dict[str, Any]:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                "select * from ss_chat_state where tenant_id = $1 and customer_id = $2",
                tenant_id,
                customer_id,
            )
        return _row(record) or standard_samtalslage(tenant_id, customer_id)

    async def save_chat_state(
        self,
        tenant_id: str,
        customer_id: str,
        *,
        lage: str,
        misslyckade_i_rad: int,
        erbjod_manniska: bool,
        overlamnad_orsak: str | None = None,
        overlamnad_ticket_id: str | None = None,
        sprak: str | None = None,
    ) -> dict[str, Any]:
        kontrollera_samtalslage(lage, misslyckade_i_rad)
        async with self._scoped(tenant_id) as conn:
            # overlamnad_at: behålls när ett redan överlämnat samtal
            # uppdateras (en medarbetare svarar), sätts när läget BLIR
            # överlämnat, nollas när det går tillbaka till agenten.
            record = await conn.fetchrow(
                """
                insert into ss_chat_state as s
                  (tenant_id, customer_id, lage, misslyckade_i_rad, erbjod_manniska,
                   overlamnad_orsak, overlamnad_ticket_id, sprak, overlamnad_at, updated_at)
                values ($1, $2, $3, $4, $5, $6, $7, $8,
                        case when $3 = 'overlamnad' then now() end, now())
                on conflict (tenant_id, customer_id) do update set
                  lage = excluded.lage,
                  misslyckade_i_rad = excluded.misslyckade_i_rad,
                  erbjod_manniska = excluded.erbjod_manniska,
                  overlamnad_orsak = excluded.overlamnad_orsak,
                  overlamnad_ticket_id = excluded.overlamnad_ticket_id,
                  sprak = excluded.sprak,
                  overlamnad_at = case
                    when excluded.lage <> 'overlamnad' then null
                    when s.lage = 'overlamnad' and s.overlamnad_at is not null
                      then s.overlamnad_at
                    else now()
                  end,
                  updated_at = now()
                returning *
                """,
                tenant_id,
                customer_id,
                lage,
                misslyckade_i_rad,
                erbjod_manniska,
                overlamnad_orsak,
                overlamnad_ticket_id,
                sprak,
            )
        return _row(record)

    async def list_chat_handovers(
        self, tenant_id: str, *, limit: int = 50
    ) -> list[dict[str, Any]]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select s.*, c.name as customer_name, t.subject, t.category, t.channel,
                       coalesce(t.is_test, false) as is_test
                from ss_chat_state s
                join ss_customers c on c.id = s.customer_id and c.tenant_id = s.tenant_id
                left join ss_tickets t
                  on t.id = s.overlamnad_ticket_id and t.tenant_id = s.tenant_id
                where s.tenant_id = $1 and s.lage = 'overlamnad'
                order by s.updated_at desc
                limit $2
                """,
                tenant_id,
                limit,
            )
        return [_row(r) for r in records]

    async def get_messages(
        self, tenant_id: str, conversation_id: str
    ) -> list[dict[str, Any]]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select * from ss_messages
                where tenant_id = $1 and conversation_id = $2
                order by created_at
                """,
                tenant_id,
                conversation_id,
            )
        return [_row(r) for r in records]

    async def get_messages_for_conversations(
        self, tenant_id: str, conversation_ids: list[str]
    ) -> dict[str, list[dict[str, Any]]]:
        """Meddelandena för flera samtal med EN fråga (se Storage-protokollet).

        Varje chattmeddelande öppnar ett eget ärende, och historiken bär upp
        till tjugo. Arbetsminnet läste dem med en fråga per ärende, före och
        efter varje svar (2026-12-01). Samma kolumner, samma tenantvillkor och
        samma ordning som get_messages."""
        if not conversation_ids:
            return {}
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select * from ss_messages
                where tenant_id = $1 and conversation_id = any($2::uuid[])
                order by created_at
                """,
                tenant_id,
                conversation_ids,
            )
        svar: dict[str, list[dict[str, Any]]] = {}
        for record in records:
            rad = _row(record)
            svar.setdefault(str(rad["conversation_id"]), []).append(rad)
        return svar

    # -- Kunskapsbas --------------------------------------------------------

    #: Under den här likheten räknas en vektorträff som brus. Tröskeln är
    #: konservativ med flit — en artikel som inte handlar om frågan är sämre
    #: underlag än ingen artikel alls, eftersom modellen grundar sig i den.
    VEKTOR_MIN_LIKHET = 0.25

    async def search_kb(
        self,
        tenant_id: str,
        query: str,
        embedding: list[float] | None = None,
        limit: int = 3,
    ) -> list[dict[str, Any]]:
        """Vektorsökning när det finns en vektor, ANNARS OCH DESSUTOM fulltext.

        Fallbacken är inte kosmetik. Vektorvägen filtrerar på
        `embedding is not null`, och noll av kundernas artiklar bar en vektor
        under hela den period Gemini-API:t svarade 403 (se agent/embeddings.py).
        En kund som seedat sin bas EFTER att embeddings började fungera har
        alltså vektorer på de nya artiklarna och inga på de gamla — och den
        gamla koden returnerade då tom lista så fort de nyaste tre låg under
        likhetströskeln, trots att svaret stod i en äldre artikel.

        Tom träfflista är dessutom ett HÅRT eskaleringsvillkor i
        agent/support_agent.py. En retrievalmiss blir därför inte ett sämre
        svar utan ett ärende hos en människa, vilket är exakt det fel som
        rapporterades som "eskalerar trots att underlag finns".
        """
        async with self._scoped(tenant_id) as conn:
            # HYBRID, inte antingen/eller (2026-08-26). Kedjan föll förut
            # bara tillbaka när vektorlistan var HELT tom — en enda svag
            # vektorträff över tröskeln räckte för att fulltexten aldrig
            # tillfrågades, även när svaret stod i en artikel fulltexten
            # hade hittat direkt.
            #
            # Sammanslagningen är Reciprocal Rank Fusion (k=60) — standarden i
            # Elasticsearch/OpenSearch/Qdrant, vald för att den viktar RANG i
            # stället för poäng: cosinuslikhet och ts_rank lever på olika
            # skalor och går inte att jämföra direkt, men "artikeln båda
            # vägarna rankar högt" är en robust signal oavsett skala.
            # Referensmätningar (digitalapplied 2026, ParadeDB) visar
            # recall@10 65-78 % för en väg ensam mot ~91 % för RRF-hybrid.
            vektor: list[dict[str, Any]] = []
            if embedding is not None:
                # Fler kandidater än limit in i fusionen: RRF:s poäng bygger
                # på rang i BÅDA listorna, och en lista kapad till limit har
                # redan kastat de dokument fusionen skulle ha lyft.
                vektor = await self._sok_vektor(conn, tenant_id, embedding, limit * 3)
            fulltext = await self._sok_fulltext(conn, tenant_id, query, limit * 3)
        return _rrf_fusion(vektor, fulltext, limit=limit)

    async def _sok_vektor(
        self, conn, tenant_id: str, embedding: list[float], limit: int
    ) -> list[dict[str, Any]]:
        # Standardinställningen skannar bara ett kluster och missar artiklar.
        await conn.execute("set local ivfflat.probes = 10")
        records = await conn.fetch(
            """
            select id, title, content, category, source_url,
                   1 - (embedding <=> $2::vector) as similarity
            from ss_knowledge_base
            where tenant_id = $1 and embedding is not null
              -- Migration 117: utgångna artiklar är inte underlag. Svensk dag;
              -- artikeln gäller hela sin sista dag.
              and (giltig_till is null
                   or giltig_till >= (now() at time zone 'Europe/Stockholm')::date)
              -- P7 (beslut 3.2): ogranskade säljfakta ur webbplatsen är Iris
              -- underlag, aldrig supportagentens.
              and not (category = 'salj' and coalesce(ursprung, '') = 'webbplats')
            order by embedding <=> $2::vector
            limit $3
            """,
            tenant_id,
            embedding,
            limit,
        )
        return [
            {**_row(r), "similarity": round(float(r["similarity"]), 2)}
            for r in records
            if float(r["similarity"]) >= self.VEKTOR_MIN_LIKHET
        ]

    async def _sok_fulltext(
        self, conn, tenant_id: str, query: str, limit: int
    ) -> list[dict[str, Any]]:
        # websearch_to_tsquery ANDar alla ord. En riktig kundfråga innehåller
        # alltid "vad", "hur", "kommer" och liknande, så villkoret att SAMMA
        # artikel ska innehålla varje ord uppfylls i praktiken aldrig:
        # "frakt" gav 1 träff, men "Vad kostar frakten och hur snabbt kommer
        # varan?" gav 0. Fallbacken var alltså i praktiken död, och varje
        # fråga eskalerades så fort embeddings saknades.
        #
        # plainto_tsquery ANDar också, medan `|` mellan orden ger OR: minst
        # ett ord ska finnas, och ts_rank rangordnar efter hur många och hur
        # ovanliga de är. Ord som saknas i det svenska ordförrådet faller
        # bort av to_tsquery själv.
        records = await conn.fetch(
            """
            with q as (
              select array_to_string(
                array(
                  select lexeme from unnest(to_tsvector('swedish', $2))
                ), ' | '
              ) as expr
            )
            select k.id, k.title, k.content, k.category, k.source_url,
                   ts_rank(k.search_tsv, to_tsquery('swedish', q.expr)) as rank
            from ss_knowledge_base k, q
            where k.tenant_id = $1
              and q.expr <> ''
              and k.search_tsv @@ to_tsquery('swedish', q.expr)
              -- Samma giltighetsfilter som vektorvägen (migration 117).
              and (k.giltig_till is null
                   or k.giltig_till >= (now() at time zone 'Europe/Stockholm')::date)
              -- Och samma undantag för ogranskade säljfakta (P7, beslut 3.2).
              and not (k.category = 'salj' and coalesce(k.ursprung, '') = 'webbplats')
            order by rank desc
            limit $3
            """,
            tenant_id,
            query,
            limit,
        )
        return [
            {"id": str(r["id"]), "title": r["title"], "content": r["content"],
             "category": r["category"], "source_url": r["source_url"],
             "similarity": round(float(r["rank"]), 2)}
            for r in records
        ]

    async def kb_cachestatus(self, tenant_id: str) -> tuple[str, date | None]:
        async with self._scoped(tenant_id) as conn:
            rad = await conn.fetchrow(
                """
                select
                  coalesce((select version from ss_kb_version where tenant_id = $1), 0) as version,
                  (select min(giltig_till) from ss_knowledge_base
                    where tenant_id = $1
                      and giltig_till >= (now() at time zone 'Europe/Stockholm')::date) as utgang
                """,
                tenant_id,
            )
        return str(rad["version"]), rad["utgang"]

    async def list_kb(self, tenant_id: str) -> list[dict[str, Any]]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select id, title, content, category, source_url, giltig_till, is_placeholder, created_at,
                       slag, produkt, belagg, ursprung, uppdaterad_at
                from ss_knowledge_base where tenant_id = $1 order by created_at
                """,
                tenant_id,
            )
        return [_avkoda_jsonb(_row(r), "belagg") for r in records]

    async def add_kb_article(
        self,
        tenant_id: str,
        *,
        title: str,
        content: str,
        category: str,
        embedding: list[float] | None = None,
        source_url: str | None = None,
        giltig_till: date | None = None,
        is_placeholder: bool = False,
        slag: str | None = None,
        produkt: str | None = None,
        belagg: list[dict[str, Any]] | None = None,
        ursprung: str | None = None,
    ) -> dict[str, Any] | None:
        _krav_saljfalt(slag, ursprung)
        # asyncpg kräver ett date-objekt för en date-kolumn, aldrig en sträng.
        if isinstance(giltig_till, str):
            giltig_till = date.fromisoformat(giltig_till)
        async with self._scoped(tenant_id) as conn:
            if not is_placeholder:
                # Eget innehåll: exempelraderna går i samma transaktion.
                await conn.execute(
                    "delete from ss_knowledge_base where tenant_id = $1 and is_placeholder",
                    tenant_id,
                )
            record = await conn.fetchrow(
                """
                insert into ss_knowledge_base
                  (tenant_id, title, content, category, embedding, source_url, giltig_till, is_placeholder,
                   slag, produkt, belagg, ursprung)
                values ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11::jsonb, $12)
                -- Det enda unika indexet utöver nyckeln är 192:s: högst en
                -- artikel ur webbplatsen per produkt och slag. Krocken ger
                -- ingen rad, och metoden lämnar None.
                on conflict do nothing
                returning id, title, category, source_url, giltig_till, is_placeholder, slag, produkt, ursprung
                """,
                tenant_id,
                title,
                content,
                category,
                embedding,
                source_url,
                giltig_till,
                is_placeholder,
                slag,
                produkt,
                _json_eller_null(belagg),
                ursprung,
            )
        return _row(record) if record is not None else None

    async def delete_kb_article(self, tenant_id: str, artikel_id: str) -> bool:
        """Se Storage.delete_kb_article. Ett id som inte är en uuid är en
        artikel som inte finns, inte ett 500."""
        try:
            uuid.UUID(str(artikel_id))
        except ValueError:
            return False
        async with self._scoped(tenant_id) as conn:
            resultat = await conn.execute(
                "delete from ss_knowledge_base where tenant_id = $1 and id = $2::uuid",
                tenant_id,
                str(artikel_id),
            )
        return str(resultat).endswith(" 1")

    async def kb_utan_vektor(self, tenant_id: str, *, limit: int = 50) -> list[dict[str, Any]]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select id, title, content from ss_knowledge_base
                where tenant_id = $1 and embedding is null order by created_at limit $2
                """,
                tenant_id,
                limit,
            )
        return [_row(r) for r in records]

    # -- Webbplatsskanningens utfall (migration 121) ---------------------------

    async def skapa_kb_skanning(
        self,
        tenant_id: str,
        *,
        webbplats: str,
        startad_av: str,
        status: str = "pagar",
        fel: str | None = None,
        profiler: list[str] | None = None,
        adresser: list[str] | None = None,
        fel_kod: str | None = None,
    ) -> dict[str, Any] | None:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                insert into ss_kb_skanningar
                  (tenant_id, webbplats, startad_av, status, fel, klar_at, profiler, adresser, fel_kod)
                values ($1, $2, $3, $4, $5, case when $4 = 'pagar' then null else now() end,
                        $6::jsonb, $7::jsonb, $8)
                -- Högst en pågående per kund (det unika indexet i migration
                -- 192). Krocken ger ingen rad, och metoden lämnar None.
                on conflict do nothing
                returning *
                """,
                tenant_id, webbplats, startad_av, status, fel,
                _json_eller_null(profiler), _json_eller_null(adresser), fel_kod,
            )
        if record is None:
            return None
        return _avkoda_jsonb(_row(record), *_SKANNING_JSONB)

    async def avbryt_pagaende_kb_skanningar(self, tenant_id: str, *, fel: str, fel_kod: str) -> int:
        async with self._scoped(tenant_id) as conn:
            resultat = await conn.execute(
                """
                update ss_kb_skanningar
                   set status = 'fel', fel = $2, fel_kod = $3, klar_at = now()
                 where tenant_id = $1 and status = 'pagar'
                """,
                tenant_id, fel, fel_kod,
            )
        try:
            return int(str(resultat).rsplit(" ", 1)[-1])
        except ValueError:
            return 0

    async def satt_kb_skanning_forlopp(self, tenant_id: str, skanning_id: str, forlopp: dict[str, Any]) -> None:
        try:
            uuid.UUID(str(skanning_id))
        except ValueError:
            return
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                """
                update ss_kb_skanningar set forlopp = $3::jsonb
                 where tenant_id = $1 and id = $2::uuid and status = 'pagar'
                """,
                tenant_id, str(skanning_id), _json_eller_null(forlopp),
            )

    async def list_kb_skanningar(self, tenant_id: str, *, limit: int = 20) -> list[dict[str, Any]]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                "select * from ss_kb_skanningar where tenant_id = $1 order by startad_at desc, id limit $2",
                tenant_id, max(0, int(limit)),
            )
        return [_avkoda_jsonb(_row(r), *_SKANNING_JSONB) for r in records]

    async def avsluta_kb_skanning(
        self,
        tenant_id: str,
        skanning_id: str,
        *,
        status: str,
        sidor: int | None = None,
        lasbara_sidor: int | None = None,
        forslag: int = 0,
        redan_fanns: int = 0,
        fel: str | None = None,
        utfall: dict[str, Any] | None = None,
        fel_kod: str | None = None,
    ) -> None:
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                """
                update ss_kb_skanningar
                   set status = $3, sidor = $4, lasbara_sidor = $5, forslag = $6,
                       redan_fanns = $7, fel = $8, klar_at = now(), utfall = $9::jsonb, fel_kod = $10
                 where tenant_id = $1 and id = $2::uuid
                """,
                tenant_id, str(skanning_id), status, sidor, lasbara_sidor, forslag, redan_fanns, fel,
                _json_eller_null(utfall), fel_kod,
            )

    async def senaste_kb_skanning(self, tenant_id: str) -> dict[str, Any] | None:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                "select * from ss_kb_skanningar where tenant_id = $1 order by startad_at desc limit 1",
                tenant_id,
            )
        return _avkoda_jsonb(_row(record), *_SKANNING_JSONB)

    async def list_kb_forslag(self, tenant_id: str, *, status: str | None = None) -> list[dict[str, Any]]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select * from ss_kb_forslag
                 where tenant_id = $1 and ($2::text is null or status = $2)
                 order by created_at, id
                """,
                tenant_id, status,
            )
        return [_forslag_rad(r) for r in records]

    async def add_kb_forslag(
        self, tenant_id: str, skanning_id: str, forslag: list[dict[str, Any]]
    ) -> int:
        if not forslag:
            return 0
        async with self._scoped(tenant_id) as conn:
            await conn.executemany(
                """
                insert into ss_kb_forslag
                  (tenant_id, skanning_id, title, content, category, source_url, confidence, varningar,
                   slag, produkt, belagg, ersatter_artikel_id)
                values ($1, $2::uuid, $3, $4, $5, $6, $7, $8::jsonb, $9, $10, $11::jsonb, $12::uuid)
                """,
                [
                    (
                        tenant_id, str(skanning_id), f["title"], f["content"], f["category"],
                        f.get("source_url"), f.get("confidence"), json.dumps(list(f.get("varningar") or [])),
                        f.get("slag"), f.get("produkt"), _json_eller_null(f.get("belagg")),
                        str(f["ersatter_artikel_id"]) if f.get("ersatter_artikel_id") else None,
                    )
                    for f in forslag
                ],
            )
        return len(forslag)

    async def besluta_kb_forslag(
        self, tenant_id: str, forslag_id: str, *, status: str, artikel_id: str | None = None
    ) -> dict[str, Any] | None:
        try:
            uuid.UUID(str(forslag_id))
        except ValueError:
            return None
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                update ss_kb_forslag
                   set status = $3, artikel_id = $4::uuid, beslutad_at = now()
                 where tenant_id = $1 and id = $2::uuid and status = 'vantar'
                returning *
                """,
                tenant_id, str(forslag_id), status, artikel_id,
            )
        return _forslag_rad(record) if record else None

    async def hamta_vantande_kb_forslag(self, tenant_id: str, forslag_id: str) -> dict[str, Any] | None:
        try:
            uuid.UUID(str(forslag_id))
        except ValueError:
            return None
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                "select * from ss_kb_forslag where tenant_id = $1 and id = $2::uuid and status = 'vantar'",
                tenant_id, str(forslag_id),
            )
        return _forslag_rad(record) if record else None

    async def lagg_till_kb_forslag(
        self, tenant_id: str, forslag_id: str, *, embedding: list[float] | None
    ) -> dict[str, Any] | None:
        # En transaktion: radlåset på förslaget, artikeln och beslutet. Ett
        # avbrott någonstans (CancelledError, processen dör) rullar tillbaka
        # allt, och förslaget står kvar som väntande (Codex 2026-11-19).
        try:
            uuid.UUID(str(forslag_id))
        except ValueError:
            return None
        async with self._scoped(tenant_id) as conn:
            forslag = await conn.fetchrow(
                """
                select * from ss_kb_forslag
                 where tenant_id = $1 and id = $2::uuid and status = 'vantar'
                 for update
                """,
                tenant_id, str(forslag_id),
            )
            if not forslag:
                return None
            _krav_saljfalt(forslag["slag"], None)
            ursprung = "forslag" if forslag["slag"] else None
            artikel = None
            if forslag["ersatter_artikel_id"]:
                # P7: förslaget ersätter en artikel som själv kom från
                # webbplatsen (ursprung satt), på samma id. Kundens egna
                # artiklar skrivs aldrig över, och raden måste vara kundens:
                # tenant_id står i villkoret utöver radnivåskyddet.
                artikel = await conn.fetchrow(
                    """
                    update ss_knowledge_base
                       set title = $3, content = $4, category = $5, embedding = $6, source_url = $7,
                           slag = $8, produkt = $9, belagg = $10::jsonb,
                           ursprung = coalesce($11, ursprung), uppdaterad_at = now()
                     where tenant_id = $1 and id = $2::uuid and ursprung is not null
                    returning id, title, category, source_url, giltig_till, is_placeholder, slag, produkt, ursprung
                    """,
                    tenant_id, str(forslag["ersatter_artikel_id"]), forslag["title"], forslag["content"],
                    forslag["category"], embedding, forslag["source_url"], forslag["slag"], forslag["produkt"],
                    forslag["belagg"], ursprung,
                )
            if artikel is None:
                # Ett godkänt förslag är eget innehåll: exemplen går i samma
                # transaktion. Ett väntande förslag rör dem inte.
                await conn.execute(
                    "delete from ss_knowledge_base where tenant_id = $1 and is_placeholder",
                    tenant_id,
                )
                artikel = await conn.fetchrow(
                    """
                    insert into ss_knowledge_base
                      (tenant_id, title, content, category, embedding, source_url, slag, produkt, belagg, ursprung)
                    values ($1, $2, $3, $4, $5, $6, $7, $8, $9::jsonb, $10)
                    returning id, title, category, source_url, giltig_till, is_placeholder, slag, produkt, ursprung
                    """,
                    tenant_id, forslag["title"], forslag["content"], forslag["category"],
                    embedding, forslag["source_url"], forslag["slag"], forslag["produkt"],
                    forslag["belagg"], ursprung,
                )
            await conn.execute(
                """
                update ss_kb_forslag
                   set status = 'tillagd', artikel_id = $3::uuid, beslutad_at = now()
                 where tenant_id = $1 and id = $2::uuid
                """,
                tenant_id, str(forslag_id), str(artikel["id"]),
            )
        return _row(artikel)

    async def satt_kb_vektor(self, tenant_id: str, artikel_id: str, embedding: list[float]) -> None:
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                "update ss_knowledge_base set embedding = $3 where tenant_id = $1 and id = $2::uuid",
                tenant_id,
                str(artikel_id),
                embedding,
            )

    async def satt_kb_produkt(
        self, tenant_id: str, artikel_id: str, *, produkt: str | None, title: str
    ) -> bool:
        try:
            uuid.UUID(str(artikel_id))
        except ValueError:
            return False
        try:
            async with self._scoped(tenant_id) as conn:
                resultat = await conn.execute(
                    """
                    update ss_knowledge_base set produkt = $3, title = $4
                     where tenant_id = $1 and id = $2::uuid and category = 'salj' and slag is not null
                    """,
                    tenant_id, str(artikel_id), produkt, title,
                )
        except asyncpg.UniqueViolationError:
            # Målet har redan en artikel ur webbplatsen för samma slag (192).
            return False
        return str(resultat).endswith(" 1")

    async def satt_kb_forslag_produkt(
        self, tenant_id: str, forslag_id: str, *, produkt: str | None, title: str
    ) -> bool:
        try:
            uuid.UUID(str(forslag_id))
        except ValueError:
            return False
        async with self._scoped(tenant_id) as conn:
            resultat = await conn.execute(
                """
                update ss_kb_forslag set produkt = $3, title = $4
                 where tenant_id = $1 and id = $2::uuid and status = 'vantar' and slag is not null
                """,
                tenant_id, str(forslag_id), produkt, title,
            )
        return str(resultat).endswith(" 1")

    # -- Kanaler & metrics --------------------------------------------------

    async def get_channel_config(self, tenant_id: str, channel: str) -> dict[str, Any]:
        async with self._scoped(tenant_id) as conn:
            # Tenant-specifik rad vinner; annars global default (tenant_id is null).
            record = await conn.fetchrow(
                """
                select * from ss_channel_configs
                where channel = $2 and (tenant_id = $1 or tenant_id is null)
                order by tenant_id nulls last limit 1
                """,
                tenant_id,
                channel,
            )
            if not record:
                record = await conn.fetchrow(
                    """
                    select * from ss_channel_configs
                    where channel = 'web' and tenant_id is null limit 1
                    """
                )
        return _row(record) or {"channel": "web", "tone": "halvformell", "max_length": 1500}

    async def get_agent_taxonomy(self, tenant_id: str) -> tuple[str, ...]:
        from ..config import CATEGORIES  # undvik cirkulär import vid modulnivå

        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                select taxonomy from agent_configs
                where tenant_id = $1 and agent_type = 'support'
                """,
                tenant_id,
            )
        taxonomy = record["taxonomy"] if record else None
        return tuple(taxonomy) if taxonomy else CATEGORIES

    async def save_context_doc(
        self, tenant_id: str, *, kind: str, content: str, source: str = ""
    ) -> dict[str, Any]:
        async with self._scoped(tenant_id) as conn:
            existing = await conn.fetchval(
                "select max(version) from agent_context_docs where tenant_id = $1 and kind = $2",
                tenant_id,
                kind,
            )
            record = await conn.fetchrow(
                """
                insert into agent_context_docs (tenant_id, kind, content, source, version)
                values ($1, $2, $3, $4, $5) returning *
                """,
                tenant_id,
                kind,
                content,
                source,
                (existing or 0) + 1,
            )
        return _row(record)

    async def list_context_docs(
        self, tenant_id: str, *, kind: str | None = None
    ) -> list[dict[str, Any]]:
        async with self._scoped(tenant_id) as conn:
            if kind:
                records = await conn.fetch(
                    """
                    select * from agent_context_docs where tenant_id = $1 and kind = $2
                    order by created_at desc, version desc
                    """,
                    tenant_id,
                    kind,
                )
            else:
                records = await conn.fetch(
                    "select * from agent_context_docs where tenant_id = $1 order by created_at desc, version desc",
                    tenant_id,
                )
        return [_row(r) for r in records]

    async def get_latest_context_doc(self, tenant_id: str, *, kind: str) -> dict[str, Any] | None:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                select * from agent_context_docs where tenant_id = $1 and kind = $2
                order by version desc limit 1
                """,
                tenant_id,
                kind,
            )
        return _row(record)

    async def list_due_send_queue(self, tenant_id: str, now) -> list[dict[str, Any]]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                # Äldst först: under ett dagstak (uppvärmningen, regel 5c) tog
                # en osorterad fråga godtyckliga poster, och samma utkast kunde
                # förbigås i dagar (main: köade 2026-10-08, ej skickade 10-20).
                # trad_svarad_at (2026-11-16): sändaren hoppar över kallmejlen
                # när bara trådsvar kan gå ut, utan ett trådupplägg per post.
                "select q.*, t.last_inbound_at as trad_svarad_at from send_queue q"
                " left join outreach_threads t on t.id = q.thread_id"
                " where q.tenant_id = $1 and q.status = 'queued' and q.scheduled_at <= $2"
                " order by q.scheduled_at, q.created_at",
                tenant_id,
                now,
            )
        return [_row(r) for r in records]

    async def godkand_ko_ordning(self, tenant_id: str) -> list[dict[str, Any]]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                "select id, scheduled_at from send_queue where tenant_id = $1 and status = 'queued'"
                " and gate_checks->>'approved_by' = 'human' order by scheduled_at, created_at",
                tenant_id,
            )
        return [_row(r) for r in records]

    async def utskickskons_lage(self, tenant_id: str, *, nu) -> dict[str, Any]:
        async with self._scoped(tenant_id) as conn:
            per_status = await conn.fetch(
                "select status, count(*) as antal from send_queue where tenant_id = $1 group by status",
                tenant_id,
            )
            sparrar = await conn.fetch(
                "select gate_checks->>'send_guard_regel' as regel, gate_checks->>'send_guard_orsak' as orsak,"
                " count(*) as antal, count(*) filter (where status = 'queued') as koade"
                " from send_queue where tenant_id = $1 and status in ('queued', 'blocked')"
                " group by 1, 2 order by 3 desc limit 50",
                tenant_id,
            )
            forsenade = await conn.fetchval(
                "select count(*) from send_queue where tenant_id = $1 and status = 'queued'"
                " and scheduled_at < $2::timestamptz - interval '1 hour'",
                tenant_id,
                nu,
            )
            senast = await conn.fetchval(
                "select max(coalesce(behandlad_at, scheduled_at)) from send_queue"
                " where tenant_id = $1 and status = 'sent'",
                tenant_id,
            )
        return {
            "per_status": {str(r["status"]): int(r["antal"]) for r in per_status},
            "sparrar": [{"regel": r["regel"], "orsak": r["orsak"], "antal": int(r["antal"]), "koade": int(r["koade"])}
                        for r in sparrar],
            "forsenade": int(forsenade or 0),
            "senast_skickad": senast,
        }

    async def update_send_queue_status(
        self, tenant_id: str, item_id: str, *, status: str, gate_checks: dict[str, Any]
    ) -> None:
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                "update send_queue set status = $2, gate_checks = $3 where tenant_id = $1 and id = $4",
                tenant_id,
                status,
                json.dumps(gate_checks),
                item_id,
            )

    async def get_outreach_thread(self, tenant_id: str, thread_id: str) -> dict[str, Any] | None:
        villkor, args = _omfang_prospekt("p", 3)
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                select t.*, p.contact_email as prospect_email, p.company_name,
                       coalesce(nullif(t.svarsadress, ''), p.contact_email) as mottagare
                from outreach_threads t
                left join prospects p on p.id = t.prospect_id
                where t.tenant_id = $1 and t.id = $2
                """ + villkor,
                tenant_id,
                thread_id,
                *args,
            )
        return _row(record)

    # -- Underlaget send_guard dömer på (DEL 2.3) ---------------------------
    # Spegelbild av MemoryStorage. Skiljer de sig åt är minnesvägen en lögn om
    # vad produktionen gör — precis den luckan som dolde agent_type-buggen.

    async def list_suppressions(self, tenant_id: str) -> set[str]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                "select email from suppressions where tenant_id = $1", tenant_id
            )
        return {str(r["email"]).strip().casefold() for r in records}

    async def list_begransade(self, tenant_id: str) -> set[str]:
        # Global tabell (migration 124): policyn släpper igenom alla rader,
        # skopningen av anslutningen påverkar inte svaret.
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                "select email from behandlingsbegransningar where havd_at is null"
            )
        return {str(r["email"]).strip().casefold() for r in records}

    async def add_suppression(self, tenant_id: str, *, email: str, reason: str) -> None:
        adress = str(email or "").strip().casefold()
        if not adress:
            raise ValueError("add_suppression kräver en e-postadress.")
        async with self._scoped(tenant_id) as conn:
            # workspace_id hämtas ur kopplingen NÄR DEN FINNS, annars NULL.
            #
            # Här stod tidigare en `insert ... select ... from workspaces
            # where ss_tenant_id = $1`, och kommentaren påstod att en saknad
            # workspace vore "ett riktigt fel". Det var värre än så: en select
            # utan träffar infogar noll rader. Ingen krasch, inget
            # felmeddelande, ingen avregistrering — exakt det utfall
            # kommentaren sa att den ville undvika.
            #
            # Upptäckt 2026-08-24 när avregistreringskedjan provkördes skarpt:
            # två tenants i development saknar arbetsyta. Kolumnen är nullbar
            # sedan migration 049, och `send_guard` regel 3 läser ändå via
            # tenant_id — skyddet gäller alltså oavsett workspace_id.
            await conn.execute(
                """
                insert into suppressions (workspace_id, tenant_id, email, reason)
                values (
                    (select w.id from workspaces w where w.ss_tenant_id = $1 limit 1),
                    $1, $2, $3
                )
                on conflict do nothing
                """,
                tenant_id,
                adress,
                reason,
            )

    async def avregistreringstoken(self, tenant_id: str, *, email: str) -> str:
        adress = str(email or "").strip().casefold()
        if not adress:
            raise ValueError("avregistreringstoken kräver en e-postadress.")
        from ..leads.utskicksfot import ny_token

        async with self._scoped(tenant_id) as conn:
            # `do update` och inte `do nothing`: en `do nothing`-konflikt
            # returnerar INGEN rad, och då hade anroparen fått None för en
            # adress som redan har en giltig länk. Uppdateringen är en no-op
            # på värdet men tvingar fram returraden.
            return await conn.fetchval(
                """
                insert into ss_avregistreringslankar (token, tenant_id, email)
                values ($1, $2, $3)
                on conflict (tenant_id, lower(email))
                do update set email = excluded.email
                returning token
                """,
                ny_token(),
                tenant_id,
                adress,
            )

    async def count_sent_outreach(self, tenant_id: str, *, since=None) -> int:
        async with self._scoped(tenant_id) as conn:
            return await conn.fetchval(
                """
                select count(*) from outreach_messages
                 where tenant_id = $1
                   and direction = 'outbound'
                   and sent_at is not null
                   and ($2::timestamptz is null or sent_at >= $2)
                """,
                tenant_id,
                since,
            )

    async def storsta_dagsvolym(self, tenant_id: str, *, dagar: int = 7) -> int:
        # Innevarande svensk dag räknas INTE: taket är 2 × den här volymen,
        # och med dagens skickade inräknade jagar det sin egen svans (varje
        # skickat mejl höjer taket) och binder aldrig.
        async with self._scoped(tenant_id) as conn:
            return await conn.fetchval(
                """
                select coalesce(max(antal), 0) from (
                    select count(*) as antal
                      from outreach_messages
                     where tenant_id = $1
                       and direction = 'outbound'
                       and sent_at is not null
                       and sent_at >= now() - make_interval(days => $2)
                       and (sent_at at time zone 'Europe/Stockholm')::date
                           < (now() at time zone 'Europe/Stockholm')::date
                     group by (sent_at at time zone 'Europe/Stockholm')::date
                ) per_dag
                """,
                tenant_id,
                dagar,
            )

    async def leveransutfall(self, tenant_id: str, *, dagar: int = 14) -> dict[str, int]:
        try:
            async with self._scoped(tenant_id) as conn:
                rad = await conn.fetchrow(
                    """
                    select count(*) as skickade,
                           count(*) filter (where leverans = 'studs') as studsade,
                           count(*) filter (where leverans = 'klagomal') as klagomal
                      from outreach_messages
                     where tenant_id = $1
                       and direction = 'outbound'
                       and sent_at is not null
                       and sent_at >= now() - make_interval(days => $2)
                    """,
                    tenant_id,
                    dagar,
                )
        except asyncpg.UndefinedColumnError:
            # Migration 113 inte körd. Läsningen sker före varje utskick
            # (send_guard regel 5e), och utan fallet hade en release som
            # hann före migrationen stoppat alla utskick. Inga händelser kan
            # heller ha skrivits utan kolumnen, så nollor är sanningen.
            logger.warning("outreach_messages.leverans saknas: kör migration 113. Leveransstoppet är verkningslöst.")
            return {"skickade": 0, "studsade": 0, "klagomal": 0}
        return {k: int(rad[k] or 0) for k in ("skickade", "studsade", "klagomal")}

    async def utskick_for_studs(
        self, tenant_id: str, *, fran_adress: str, mottagare: str, original_id: str | None, dagar: int = 30
    ) -> str | None:
        # Ingen omfångsgrind (_omfang_prospekt): anroparen är inkorgssynken,
        # som arbetar för hela kunden och inte för en medlem.
        async with self._scoped(tenant_id) as conn:
            mid = await conn.fetchval(
                """
                select m.id::text
                  from outreach_messages m
                  join outreach_threads t on t.id = m.thread_id and t.tenant_id = m.tenant_id
                  left join prospects p on p.id = t.prospect_id
                 where m.tenant_id = $1
                   and m.direction = 'outbound'
                   and m.sent_at is not null
                   and m.sent_at >= now() - make_interval(days => $5)
                   and lower(m.fran_adress) = $2
                   and lower(coalesce(nullif(t.svarsadress, ''), p.contact_email)) = $3
                 order by ($4::text is not null and m.leverantor_id is not distinct from $4::text) desc, m.sent_at desc
                 limit 1
                """,
                tenant_id,
                fran_adress.strip().lower(),
                mottagare.strip().lower(),
                original_id,
                dagar,
            )
        return str(mid) if mid else None

    async def markera_leverans(self, tenant_id: str, message_id: str, *, utfall: str, at):
        # Saknas kolumnen (migration 113 inte körd) kastar uppdateringen, och
        # webhooken svarar fel så att Resend skickar händelsen igen senare
        # (sending_domains.apply_email_event släpper igenom 42703).
        async with self._scoped(tenant_id) as conn:
            rad = await conn.fetchrow(
                """
                update outreach_messages
                   set leverans = case when leverans = 'klagomal' then leverans else $3 end,
                       leverans_at = case when leverans = 'klagomal' then leverans_at else $4 end
                 where tenant_id = $1 and id = $2::uuid and direction = 'outbound'
                returning id, thread_id, leverans
                """,
                tenant_id,
                message_id,
                utfall,
                at,
            )
        return _row(rad) if rad else None

    async def last_contact_with_company(
        self, tenant_id: str, foretagsnyckel: str, *, utom_trad: str | None = None
    ):
        if not foretagsnyckel:
            return None
        async with self._scoped(tenant_id) as conn:
            return await conn.fetchval(
                """
                -- foretagsnyckel är en GENERERAD kolumn (migration 031). Att
                -- räkna fram den här också hade varit en andra uträkning av
                -- samma sak, alltså ett andra tillfälle att räkna fel.
                select max(m.sent_at)
                  from outreach_messages m
                  join outreach_threads t on t.id = m.thread_id
                  left join prospects p on p.id = t.prospect_id
                 where m.tenant_id = $1
                   and m.direction = 'outbound'
                   and m.sent_at is not null
                   and p.foretagsnyckel = $2
                   -- Leadets egen tråd räknas inte (uppföljning, svarsutkast).
                   and ($3::uuid is null or m.thread_id <> $3::uuid)
                """,
                tenant_id,
                foretagsnyckel,
                utom_trad,
            )

    async def get_send_queue_item(self, tenant_id: str, item_id: str) -> dict[str, Any] | None:
        villkor, args = _omfang_via_trad("send_queue.thread_id", 3)
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                "select * from send_queue where tenant_id = $1 and id = $2" + villkor, tenant_id, item_id, *args
            )
        return _avkoda_jsonb(_row(record), "gate_checks") if record else None

    async def senaste_ko_for_trad(self, tenant_id: str, thread_id: str) -> dict[str, Any] | None:
        villkor, args = _omfang_via_trad("send_queue.thread_id", 3)
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                "select * from send_queue where tenant_id = $1 and thread_id = $2" + villkor
                + " order by scheduled_at desc limit 1",
                tenant_id,
                thread_id,
                *args,
            )
        return _avkoda_jsonb(_row(record), "gate_checks") if record else None

    async def update_outreach_message_text(
        self, tenant_id: str, message_id: str, *, subject: str, body: str
    ) -> None:
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                """
                update outreach_messages set subject = $3, body = $4
                 where tenant_id = $1 and id = $2 and sent_at is null
                """,
                tenant_id, message_id, subject, body,
            )

    async def get_pending_outreach_message(
        self, tenant_id: str, thread_id: str
    ) -> dict[str, Any] | None:
        villkor, args = _omfang_via_trad("outreach_messages.thread_id", 3)
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                select * from outreach_messages
                where tenant_id = $1 and thread_id = $2 and direction = 'outbound'
                  and sent_at is null and kasserad_at is null
                """ + villkor + " order by created_at desc, id desc limit 1",
                tenant_id,
                thread_id,
                *args,
            )
        return _avkoda_jsonb(_row(record), "mote_data")

    async def mark_outreach_message_sent(
        self, tenant_id: str, message_id: str, sent_at, *, avsandare: dict[str, Any] | None = None
    ) -> None:
        async with self._scoped(tenant_id) as conn:
            if avsandare is None:
                await conn.execute(
                    "update outreach_messages set sent_at = $2 where tenant_id = $1 and id = $3",
                    tenant_id,
                    sent_at,
                    message_id,
                )
                return
            a = utgaende_avsandare(avsandare)
            await conn.execute(
                """update outreach_messages
                      set sent_at = $2, fran_adress = $4, fran_namn = $5, svar_till = $6, leverantor_id = $7
                    where tenant_id = $1 and id = $3""",
                tenant_id, sent_at, message_id,
                a["fran_adress"], a["fran_namn"], a["svar_till"], a["leverantor_id"],
            )

    # -- Avsändare, mejlval och svarskod (migration 186) ---------------------

    _AVSANDARKOLUMNER = (
        "id, tenant_id, namn, adress, slag, signatur, svarslage, vidare_till, anvandare_id, standard, "
        "created_at, updated_at"
    )

    async def list_avsandare(self, tenant_id: str) -> list[dict[str, Any]]:
        async with self._scoped(tenant_id) as conn:
            rader = await conn.fetch(
                f"select {self._AVSANDARKOLUMNER} from ss_avsandare where tenant_id = $1 "
                "order by standard desc, created_at, id",
                tenant_id,
            )
        return [_row(r) for r in rader]

    async def spara_avsandare(self, tenant_id: str, falt: dict[str, Any]) -> dict[str, Any]:
        async with self._scoped(tenant_id) as conn:
            adress = _avsandaradress(falt)
            finns = await conn.fetchval(
                "select id from ss_avsandare where tenant_id = $1 and adress = $2", tenant_id, adress
            )
            if finns is None:
                f = kontrollera_avsandare(falt, ny=True)
                try:
                    # Spärrpunkt: ett fel i en transaktion gör den obrukbar,
                    # och den upptagna Snajp-adressen ska bli ett vanligt nej.
                    async with conn.transaction():
                        rad = await conn.fetchrow(
                            f"""insert into ss_avsandare
                                  (tenant_id, namn, adress, slag, signatur, svarslage, vidare_till, anvandare_id)
                                values ($1, $2, $3, $4, $5, $6, $7, $8)
                                on conflict (tenant_id, adress) do update set updated_at = now()
                                returning {self._AVSANDARKOLUMNER}""",
                            tenant_id, f.get("namn", ""), f["adress"], f["slag"], f.get("signatur"),
                            f.get("svarslage", "direkt"), f.get("vidare_till"), f.get("anvandare_id"),
                        )
                except asyncpg.exceptions.UniqueViolationError as fel:
                    # Det unika indexet på Snajp-adresser över alla kunder (186).
                    raise ValueError("Snajp-adressen är upptagen av en annan kund.") from fel
                return _row(rad)
            f = kontrollera_avsandare(falt, ny=False)
            f.pop("adress", None)
            rad = await self._andra_avsandare(conn, tenant_id, str(finns), f)
        return rad

    async def _andra_avsandare(self, conn, tenant_id: str, avsandare_id: str, f: dict[str, Any]) -> dict | None:
        satser, varden = [], [tenant_id, avsandare_id]
        for nyckel in ("namn", "slag", "signatur", "svarslage", "vidare_till", "anvandare_id"):
            if nyckel in f:
                varden.append(f[nyckel])
                satser.append(f"{nyckel} = ${len(varden)}")
        rad = await conn.fetchrow(
            f"update ss_avsandare set {', '.join(satser + ['updated_at = now()'])} "
            f"where tenant_id = $1 and id = $2 returning {self._AVSANDARKOLUMNER}",
            *varden,
        )
        return _row(rad)

    async def andra_avsandare(
        self, tenant_id: str, avsandare_id: str, falt: dict[str, Any]
    ) -> dict[str, Any] | None:
        f = kontrollera_avsandare(falt, ny=False)
        f.pop("adress", None)
        if not _ar_uuid(avsandare_id):
            return None
        async with self._scoped(tenant_id) as conn:
            return await self._andra_avsandare(conn, tenant_id, avsandare_id, f)

    async def satt_standardavsandare(self, tenant_id: str, avsandare_id: str) -> bool:
        if not _ar_uuid(avsandare_id):
            return False
        async with self._scoped(tenant_id) as conn:
            finns = await conn.fetchval(
                "select 1 from ss_avsandare where tenant_id = $1 and id = $2", tenant_id, avsandare_id
            )
            if not finns:
                return False
            # Två steg i samma transaktion: det delvis unika indexet tillåter
            # aldrig två standarder, inte ens ett ögonblick.
            await conn.execute(
                "update ss_avsandare set standard = false where tenant_id = $1 and standard and id <> $2",
                tenant_id, avsandare_id,
            )
            await conn.execute(
                "update ss_avsandare set standard = true, updated_at = now() where tenant_id = $1 and id = $2",
                tenant_id, avsandare_id,
            )
        return True

    async def ta_bort_avsandare(self, tenant_id: str, avsandare_id: str) -> bool:
        if not _ar_uuid(avsandare_id):
            return False
        async with self._scoped(tenant_id) as conn:
            svar = await conn.execute(
                "delete from ss_avsandare where tenant_id = $1 and id = $2", tenant_id, avsandare_id
            )
        return svar.endswith(" 1")

    async def satt_mejlval(self, tenant_id: str, mejlval: str | None) -> None:
        val = kontrollera_mejlval(mejlval)
        async with self._scoped(tenant_id) as conn:
            await conn.execute("update ss_tenants set mejlval = $2 where id = $1", tenant_id, val)

    async def sakra_svarskod(self, tenant_id: str, thread_id: str) -> str | None:
        if not _ar_uuid(thread_id):
            return None
        for _ in range(5):
            try:
                async with self._scoped(tenant_id) as conn:
                    return await conn.fetchval(
                        """update outreach_threads set svarskod = coalesce(svarskod, $3)
                            where tenant_id = $1 and id = $2 returning svarskod""",
                        tenant_id, thread_id, ny_svarskod(),
                    )
            except asyncpg.exceptions.UniqueViolationError:
                continue  # koden fanns redan på en annan tråd: slumpa en ny
        raise RuntimeError("Svarskoden gick inte att skapa.")

    async def trad_for_svarskod(self, kod: str) -> dict[str, Any] | None:
        if not ar_svarskod(kod):
            return None
        # Utan kundskop med flit: funktionen (security definer, migration 186)
        # är den enda dörren till en tråd utan att kunden är känd.
        async with self.pool.acquire() as conn:
            rad = await conn.fetchrow("select tenant_id, thread_id from ss_svarskod_trad($1)", kod)
        return {"tenant_id": str(rad["tenant_id"]), "thread_id": str(rad["thread_id"])} if rad else None

    async def kund_for_snajpadress(self, adress: str) -> dict[str, Any] | None:
        text = str(adress or "").strip().lower()
        if not text or "\x00" in text or len(text) > 320:
            return None
        async with self.pool.acquire() as conn:
            rad = await conn.fetchrow("select tenant_id, avsandare_id from ss_snajpadress_kund($1)", text)
        return {"tenant_id": str(rad["tenant_id"]), "avsandare_id": str(rad["avsandare_id"])} if rad else None

    async def kund_har_mejlat(self, tenant_id: str, adress: str) -> bool:
        text = str(adress or "").strip().lower()
        if not text or "\x00" in text or len(text) > 320:
            return False
        async with self._scoped(tenant_id) as conn:
            return bool(await conn.fetchval(
                """
                select exists (
                  select 1 from outreach_threads t
                  left join prospects p on p.id = t.prospect_id
                  where t.tenant_id = $1
                    and (lower(btrim(t.svarsadress)) = $2 or lower(btrim(p.contact_email)) = $2)
                )
                """,
                tenant_id, text,
            ))

    async def vidarebefordringar_sedan(self, tenant_id: str, sedan) -> int:
        # I kundens omfång (INV-SEC-029): frågan gäller bara kundens egna rader.
        async with self._scoped(tenant_id) as conn:
            return int(await conn.fetchval(
                """
                select count(*) from platform_events
                where tenant_id = $1 and source = 'svarsmottagning_vidare' and created_at >= $2
                """,
                tenant_id, sedan,
            ) or 0)

    async def snajpadress_skickade(self, doman: str, fran) -> int:
        text = str(doman or "").strip().lower()
        if not text or "\x00" in text:
            return 0
        async with self.pool.acquire() as conn:
            return int(await conn.fetchval("select ss_snajpadress_skickade($1, $2)", text, fran) or 0)

    async def queue_outreach_message(
        self,
        tenant_id: str,
        *,
        thread_id: str,
        body: str,
        subject: str,
        humanizer_variant: str,
        scheduled_at,
        status: str = "queued",
        gate_checks: dict[str, Any] | None = None,
        kampanj_id: str | None = None,
    ) -> dict[str, Any]:
        async with self._scoped(tenant_id) as conn:
            message = await conn.fetchrow(
                """
                insert into outreach_messages
                  (tenant_id, thread_id, direction, body, subject, humanizer_variant, sent_at)
                values ($1, $2, 'outbound', $3, $4, $5, null)
                returning *
                """,
                tenant_id,
                thread_id,
                body,
                subject,
                humanizer_variant,
            )
            if kampanj_id:
                # Egen sats: köningen utan kampanj rör aldrig kolumnen och tål att
                # migration 114 saknas. En kampanj utan den fälls här, högljutt.
                message = await conn.fetchrow(
                    "update outreach_messages set kampanj_id = $2 where id = $1 returning *",
                    message["id"],
                    kampanj_id,
                )
            queue_item = await conn.fetchrow(
                """
                insert into send_queue (tenant_id, thread_id, scheduled_at, status, gate_checks)
                values ($1, $2, $3, $4, $5::jsonb)
                returning *
                """,
                tenant_id,
                thread_id,
                scheduled_at,
                status,
                json.dumps(gate_checks or {}, ensure_ascii=False),
            )
        return {"message": _row(message), "queue_item": _row(queue_item)}

    async def kampanjens_poster(self, tenant_id: str, kampanj_id: str) -> list[dict[str, Any]]:
        # Kampanjens poster följer leadens insyn (granskningen M2, fråga 3 struken).
        villkor, args = _omfang_via_trad("m.thread_id", 3)
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select q.id as queue_item_id, q.status, t.prospect_id, p.company_name,
                       p.contact_email as email, m.sent_at,
                       (m.sent_at is not null and exists (
                          select 1 from outreach_messages i
                           where i.thread_id = m.thread_id and i.direction = 'inbound'
                             and i.created_at > m.sent_at)) as svar
                  from outreach_messages m
                  join outreach_threads t on t.id = m.thread_id
                  left join prospects p on p.id = t.prospect_id
                  left join lateral (
                    select sq.id, sq.status from send_queue sq
                     where sq.thread_id = m.thread_id and sq.created_at >= m.created_at
                     order by sq.created_at limit 1
                  ) q on true
                 where m.tenant_id = $1 and m.kampanj_id = $2 and m.direction = 'outbound'
                """ + villkor + """
                 order by p.company_name
                """,
                tenant_id,
                kampanj_id,
                *args,
            )
        return [_row(r) for r in records]

    async def tilldela_erbjudande(self, tenant_id: str, thread_id: str, *, nyckel: str) -> str:
        async with self._scoped(tenant_id) as conn:
            # offers saknar unique(tenant_id, name) (010) och en migration för
            # det är inte värd det: två samtidiga utkast kan i värsta fall ge
            # två rader med samma namn, och utfallet grupperas på namnet.
            offer_id = await conn.fetchval(
                """
                with befintlig as (
                  select id from offers where tenant_id = $1 and name = $2
                  order by created_at limit 1
                ), ny as (
                  insert into offers (tenant_id, name)
                  select $1, $2 where not exists (select 1 from befintlig)
                  returning id
                )
                select id from befintlig union all select id from ny limit 1
                """,
                tenant_id,
                nyckel,
            )
            await conn.execute(
                "update outreach_threads set offer_id = $3 where tenant_id = $1 and id = $2",
                tenant_id,
                thread_id,
                offer_id,
            )
        return str(offer_id)

    #: Trådarnas utfall (erbjudande_utfall, struktur_utfall). Härledningen står
    #: i base.py. Statuslistan speglar memory.SVARSSTATUS; klassen ur
    #: statusloggen speglar svar.py (meeting = positivt, lost = negativt,
    #: suppressed = avregistrering, replied = fråga/invändning).
    _TRADUTFALL = """
        with tradar as (
          select o.name as nyckel, t.struktur, t.test_id, t.test_arm,
            exists (select 1 from outreach_messages m
                    where m.tenant_id = t.tenant_id and m.thread_id = t.id
                      and m.direction = 'outbound') as utkast,
            exists (select 1 from outreach_messages m
                    where m.tenant_id = t.tenant_id and m.thread_id = t.id
                      and m.direction = 'outbound' and m.sent_at is not null) as skickat,
            coalesce(t.svarsklass, (
              select case l.till when 'meeting' then 'positivt' when 'lost' then 'negativt'
                                 when 'suppressed' then 'avregistrering' else 'fraga' end
                from prospect_status_logg l
               where l.tenant_id = t.tenant_id and l.prospect_id = t.prospect_id
                 and l.created_at >= t.created_at and l.kalla = 'kod'
                 and l.till in ('replied', 'meeting', 'lost', 'suppressed')
               order by l.created_at desc limit 1
            )) as klass,
            exists (select 1 from prospect_status_logg l
                    where l.tenant_id = t.tenant_id and l.prospect_id = t.prospect_id
                      and l.created_at >= t.created_at and l.kalla = 'kod'
                      and l.till = 'meeting') as positivt,
            (exists (select 1 from lead_samtal s
                     where s.tenant_id = t.tenant_id and s.prospect_id = t.prospect_id
                       and s.utfall = 'mote')
             {motesregistret}
             or exists (select 1 from prospect_status_logg l
                        where l.tenant_id = t.tenant_id and l.prospect_id = t.prospect_id
                          and l.created_at >= t.created_at
                          and (l.till = 'won' or (l.till = 'meeting' and l.kalla = 'manuell')))
            ) as mote,
            exists (select 1 from ss_demolankar d join ss_demolank_handelser h on h.token = d.token
                    where d.tenant_id = t.tenant_id and d.thread_id = t.id and d.slag = 'demo'
                      and not h.skanner) as klick,
            exists (select 1 from ss_demolankar d join ss_demolank_handelser h on h.token = d.token
                    where d.tenant_id = t.tenant_id and d.thread_id = t.id and d.slag = 'demo'
                      and h.typ = 'besok' and not h.skanner) as besok
          from outreach_threads t
          left join offers o on o.id = t.offer_id
          where t.tenant_id = $1
        )
        select {grupp} as nyckel,
               count(*) filter (where utkast) as utkast,
               count(*) filter (where skickat) as skickade,
               count(*) filter (where skickat and klass is not null) as svar,
               count(*) filter (where skickat and positivt) as positiva,
               count(*) filter (where skickat and mote) as moten,
               count(*) filter (where skickat and klass = 'positivt') as ja,
               count(*) filter (where skickat and klass in ('negativt', 'avregistrering')) as nej,
               count(*) filter (where skickat and klass = 'aterkom') as kanske,
               count(*) filter (where skickat and klass in ('fraga', 'invandning')) as fragor,
               count(*) filter (where skickat and klick) as klick,
               count(*) filter (where skickat and besok) as besok
        from tradar
        where {grupp} is not null {filter}
        group by {grupp}
    """

    #: Ett bokat möte i mötesregistret (migration 195) räknas bara i
    #: produkttestets mätning (testarm_utfall), bara trådens eget och bara
    #: efter trådens första utskick (granskningen av P6, S2). Erbjudandenas och
    #: A/B:s mätning är den den var före P6.
    _MOTESREGISTRET = """
             or exists (select 1 from lead_moten lm
                        where lm.tenant_id = t.tenant_id and lm.thread_id = t.id
                          and lm.lage in ('bekraftad', 'inbjuden', 'accepterad', 'genomford')
                          and lm.created_at >= (select min(m.sent_at) from outreach_messages m
                                                 where m.tenant_id = t.tenant_id and m.thread_id = t.id
                                                   and m.direction = 'outbound' and m.sent_at is not null))"""

    async def erbjudande_utfall(self, tenant_id: str) -> list[dict[str, Any]]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                self._TRADUTFALL.format(grupp="nyckel", filter="", motesregistret=""), tenant_id
            )
        return [_row(r) for r in records]

    async def struktur_utfall(self, tenant_id: str) -> list[dict[str, Any]]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                self._TRADUTFALL.format(grupp="struktur", filter="", motesregistret=""), tenant_id
            )
        return [_row(r) for r in records]

    async def markera_uppfoljningsstopp(
        self, tenant_id: str, thread_id: str, sekvens: int, *, nar: Any = None
    ) -> int:
        async with self._scoped(tenant_id) as conn:
            antal = await conn.fetchval(
                """
                update outreach_threads set
                  uppfoljning_stopp_antal = case when uppfoljning_stopp_sekvens = $3
                                                 then uppfoljning_stopp_antal + 1 else 1 end,
                  uppfoljning_stopp_sekvens = $3,
                  uppfoljning_stoppad_at = coalesce($4::timestamptz, now())
                where tenant_id = $1 and id = $2
                returning uppfoljning_stopp_antal
                """,
                tenant_id,
                thread_id,
                sekvens,
                nar,
            )
        return int(antal or 0)

    async def nollstall_uppfoljningsstopp(self, tenant_id: str, thread_id: str) -> None:
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                "update outreach_threads set uppfoljning_stopp_sekvens = null, uppfoljning_stopp_antal = 0, "
                "uppfoljning_stoppad_at = null where tenant_id = $1 and id = $2 and uppfoljning_stopp_antal > 0",
                tenant_id,
                thread_id,
            )

    async def satt_svarsklass(self, tenant_id: str, thread_id: str, klass: str) -> None:
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                "update outreach_threads set svarsklass = $3, svarsklass_at = now() "
                "where tenant_id = $1 and id = $2",
                tenant_id,
                thread_id,
                klass,
            )

    async def satt_trad_struktur(self, tenant_id: str, thread_id: str, struktur: str) -> None:
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                "update outreach_threads set struktur = $3 "
                "where tenant_id = $1 and id = $2 and struktur is null",
                tenant_id,
                thread_id,
                struktur,
            )

    async def satt_trad_upplagg(
        self,
        tenant_id: str,
        thread_id: str,
        *,
        upplagg_id: str,
        test_id: str | None = None,
        test_arm: str | None = None,
    ) -> None:
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                "update outreach_threads set upplagg_id = $3, test_id = $4, test_arm = $5 "
                "where tenant_id = $1 and id = $2 and upplagg_id is null",
                tenant_id,
                thread_id,
                upplagg_id,
                test_id,
                test_arm,
            )

    async def byt_trad_upplagg(
        self, tenant_id: str, thread_id: str, *, upplagg_id: str, struktur: str
    ) -> None:
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                "update outreach_threads set upplagg_id = $3, struktur = $4, test_id = null, test_arm = null "
                "where tenant_id = $1 and id = $2",
                tenant_id,
                thread_id,
                upplagg_id,
                struktur,
            )

    async def satt_prospekt_produkt(
        self, tenant_id: str, prospect_id: str, produkt_id: str | None, *, bara_tom: bool = False
    ) -> None:
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                "update prospects set produkt_id = $3 "
                "where tenant_id = $1 and id = $2 and (not $4 or produkt_id is null)",
                tenant_id,
                prospect_id,
                produkt_id,
                bara_tom,
            )

    async def satt_ansvarig(
        self, tenant_id: str, prospect_id: str, anvandare: str | None
    ) -> dict[str, Any] | None:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                "update prospects set ansvarig_anvandare = $3::uuid where tenant_id = $1 and id = $2 returning *",
                tenant_id,
                prospect_id,
                anvandare,
            )
        return _avkoda_prospekt(_row(record)) if record else None

    async def testarm_utfall(self, tenant_id: str, test_id: str) -> list[dict[str, Any]]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                self._TRADUTFALL.format(
                    grupp="test_arm", filter="and test_id = $2::uuid", motesregistret=self._MOTESREGISTRET
                ),
                tenant_id,
                test_id,
            )
        return [_row(r) for r in records]

    # -- Produkter, upplägg och test (migration 195) -------------------------

    async def lista_produkter(
        self, tenant_id: str, *, med_arkiverade: bool = False
    ) -> list[dict[str, Any]]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                "select * from leads_produkter where tenant_id = $1 and ($2 or not arkiverad) "
                "order by ordning, created_at",
                tenant_id,
                med_arkiverade,
            )
        return [_jsonrad(r, _PRODUKT_JSON) for r in records]

    async def hamta_produkt(self, tenant_id: str, produkt_id: str) -> dict[str, Any] | None:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                "select * from leads_produkter where tenant_id = $1 and id = $2", tenant_id, produkt_id
            )
        return _jsonrad(record, _PRODUKT_JSON)

    async def skapa_produkt(
        self,
        tenant_id: str,
        *,
        namn: str,
        nytta: str = "",
        instruktion: str = "",
        lankar: list[dict[str, Any]] | None = None,
        malgrupp: dict[str, Any] | None = None,
        ordning: int | None = None,
    ) -> dict[str, Any]:
        try:
            async with self._scoped(tenant_id) as conn:
                record = await conn.fetchrow(
                    """
                    insert into leads_produkter (tenant_id, namn, nytta, instruktion, lankar, malgrupp, ordning)
                    values ($1, $2, $3, $4, $5::jsonb, $6::jsonb, coalesce($7::integer, (
                      select max(ordning) + 1 from leads_produkter where tenant_id = $1
                    ), 0))
                    returning *
                    """,
                    tenant_id,
                    namn.strip(),
                    nytta,
                    instruktion,
                    json.dumps(lankar or [], ensure_ascii=False),
                    json.dumps(malgrupp or {}, ensure_ascii=False),
                    ordning,
                )
        except asyncpg.UniqueViolationError:
            raise ValueError("namn_upptaget") from None
        return _jsonrad(record, _PRODUKT_JSON)

    async def uppdatera_produkt(
        self, tenant_id: str, produkt_id: str, **falt: Any
    ) -> dict[str, Any] | None:
        okanda = set(falt) - set(PRODUKTFALT)
        if okanda:
            raise ValueError(f"Okända produktfält: {sorted(okanda)}")
        if "namn" in falt:
            falt["namn"] = str(falt["namn"]).strip()
        satt, varden = _satt_sats(falt, _PRODUKT_JSON)
        try:
            async with self._scoped(tenant_id) as conn:
                record = await conn.fetchrow(
                    f"update leads_produkter set {satt} updated_at = now() "
                    "where tenant_id = $1 and id = $2 returning *",
                    tenant_id,
                    produkt_id,
                    *varden,
                )
        except asyncpg.UniqueViolationError:
            raise ValueError("namn_upptaget") from None
        return _jsonrad(record, _PRODUKT_JSON)

    async def ordna_produkter(self, tenant_id: str, ids: list[str]) -> None:
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                """
                update leads_produkter p set ordning = (o.plats - 1)::integer
                  from unnest($2::uuid[]) with ordinality as o(id, plats)
                 where p.tenant_id = $1 and p.id = o.id
                """,
                tenant_id,
                [str(i) for i in ids],
            )

    async def lista_upplagg(
        self, tenant_id: str, produkt_id: str, *, med_arkiverade: bool = False
    ) -> list[dict[str, Any]]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                "select * from leads_upplagg where tenant_id = $1 and produkt_id = $2 "
                "and ($3 or not arkiverad) order by created_at, id",
                tenant_id,
                produkt_id,
                med_arkiverade,
            )
        return [_jsonrad(r, _UPPLAGG_JSON) for r in records]

    async def hamta_upplagg(self, tenant_id: str, upplagg_id: str) -> dict[str, Any] | None:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                "select * from leads_upplagg where tenant_id = $1 and id = $2", tenant_id, upplagg_id
            )
        return _jsonrad(record, _UPPLAGG_JSON)

    async def skapa_upplagg(
        self,
        tenant_id: str,
        *,
        produkt_id: str,
        namn: str,
        bas: str = "eget",
        falt: dict[str, Any] | None = None,
        last: bool = False,
        standard: bool = False,
    ) -> dict[str, Any]:
        if last != (bas in ("a", "b")):
            raise ValueError("last_fel")
        try:
            async with self._scoped(tenant_id) as conn:
                # Främmande nyckeln prövas utan radnivåskyddet: produkten ska
                # vara kundens egen, så den läses med skyddet först.
                finns = await conn.fetchval(
                    "select 1 from leads_produkter where tenant_id = $1 and id = $2", tenant_id, produkt_id
                )
                if not finns:
                    raise ValueError("produkt_saknas")
                if standard:
                    await conn.execute(
                        "update leads_upplagg set standard = false "
                        "where tenant_id = $1 and produkt_id = $2 and standard",
                        tenant_id,
                        produkt_id,
                    )
                record = await conn.fetchrow(
                    """
                    insert into leads_upplagg (tenant_id, produkt_id, namn, bas, falt, last, standard)
                    values ($1, $2, $3, $4, $5::jsonb, $6, $7)
                    returning *
                    """,
                    tenant_id,
                    produkt_id,
                    namn.strip(),
                    bas,
                    json.dumps(falt or {}, ensure_ascii=False),
                    last,
                    standard,
                )
        except asyncpg.UniqueViolationError:
            raise ValueError("last_finns") from None
        return _jsonrad(record, _UPPLAGG_JSON)

    async def uppdatera_upplagg(
        self, tenant_id: str, upplagg_id: str, **falt: Any
    ) -> dict[str, Any] | None:
        okanda = set(falt) - set(UPPLAGGSFALT)
        if okanda:
            raise ValueError(f"Okända uppläggsfält: {sorted(okanda)}")
        if "namn" in falt:
            falt["namn"] = str(falt["namn"]).strip()
        satt, varden = _satt_sats(falt, _UPPLAGG_JSON)
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                f"update leads_upplagg set {satt} updated_at = now() "
                "where tenant_id = $1 and id = $2 returning *",
                tenant_id,
                upplagg_id,
                *varden,
            )
        return _jsonrad(record, _UPPLAGG_JSON)

    async def borja_upplaggsexempel(
        self, tenant_id: str, upplagg_id: str, exempel: dict[str, Any], *, pagar_sedan: datetime
    ) -> bool:
        async with self._scoped(tenant_id) as conn:
            satt = await conn.fetchval(
                "update leads_upplagg set exempel = $3::jsonb, updated_at = now() "
                "where tenant_id = $1 and id = $2 and not arkiverad "
                "and (exempel is null or exempel ->> 'status' is distinct from 'pagar' "
                "or coalesce(nullif(exempel ->> 'startad_at', '')::timestamptz, '-infinity') < $4) "
                "returning id",
                tenant_id,
                upplagg_id,
                json.dumps(exempel, ensure_ascii=False, default=str),
                pagar_sedan,
            )
        return satt is not None

    async def satt_standardupplagg(
        self, tenant_id: str, produkt_id: str, upplagg_id: str
    ) -> dict[str, Any] | None:
        async with self._scoped(tenant_id) as conn:
            finns = await conn.fetchval(
                "select 1 from leads_upplagg where tenant_id = $1 and produkt_id = $2 and id = $3 "
                "and not arkiverad",
                tenant_id,
                produkt_id,
                upplagg_id,
            )
            if not finns:
                return None
            # Två satser: det unika indexet tål inte två standard ens ett ögonblick.
            await conn.execute(
                "update leads_upplagg set standard = false "
                "where tenant_id = $1 and produkt_id = $2 and standard and id <> $3",
                tenant_id,
                produkt_id,
                upplagg_id,
            )
            record = await conn.fetchrow(
                "update leads_upplagg set standard = true, updated_at = now() "
                "where tenant_id = $1 and id = $2 returning *",
                tenant_id,
                upplagg_id,
            )
        return _jsonrad(record, _UPPLAGG_JSON)

    async def lista_tester(self, tenant_id: str, produkt_id: str) -> list[dict[str, Any]]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                "select * from leads_tester where tenant_id = $1 and produkt_id = $2 "
                "order by created_at desc, id",
                tenant_id,
                produkt_id,
            )
        return [_jsonrad(r, _TEST_JSON) for r in records]

    async def hamta_test(self, tenant_id: str, test_id: str) -> dict[str, Any] | None:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                "select * from leads_tester where tenant_id = $1 and id = $2", tenant_id, test_id
            )
        return _jsonrad(record, _TEST_JSON)

    async def aktivt_test(self, tenant_id: str, produkt_id: str) -> dict[str, Any] | None:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                "select * from leads_tester where tenant_id = $1 and produkt_id = $2 and status = 'aktivt'",
                tenant_id,
                produkt_id,
            )
        return _jsonrad(record, _TEST_JSON)

    async def oavslutat_test(self, tenant_id: str, produkt_id: str) -> dict[str, Any] | None:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                "select * from leads_tester where tenant_id = $1 and produkt_id = $2 and status <> 'avslutat'",
                tenant_id,
                produkt_id,
            )
        return _jsonrad(record, _TEST_JSON)

    async def skapa_test(
        self, tenant_id: str, *, produkt_id: str, armar: list[dict[str, Any]]
    ) -> dict[str, Any]:
        try:
            async with self._scoped(tenant_id) as conn:
                finns = await conn.fetchval(
                    "select 1 from leads_produkter where tenant_id = $1 and id = $2", tenant_id, produkt_id
                )
                if not finns:
                    raise ValueError("produkt_saknas")
                record = await conn.fetchrow(
                    "insert into leads_tester (tenant_id, produkt_id, armar) values ($1, $2, $3::jsonb) "
                    "returning *",
                    tenant_id,
                    produkt_id,
                    json.dumps(armar, ensure_ascii=False),
                )
        except asyncpg.UniqueViolationError:
            raise ValueError("test_finns") from None
        return _jsonrad(record, _TEST_JSON)

    async def satt_teststatus(
        self, tenant_id: str, test_id: str, status: str
    ) -> dict[str, Any] | None:
        if status not in TESTSTATUS:
            raise ValueError(f"Okänd teststatus: {status}")
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                update leads_tester
                   set status = $3::text, updated_at = now(),
                       avslutat_at = case when $3::text = 'avslutat' then now() end
                 where tenant_id = $1 and id = $2 and status <> 'avslutat'
                returning *
                """,
                tenant_id,
                test_id,
                status,
            )
        return _jsonrad(record, _TEST_JSON)

    async def demolanktoken(
        self, tenant_id: str, *, thread_id: str, mal_url: str, slag: str = "demo"
    ) -> str:
        from ..leads.demolank import ny_token

        async with self._scoped(tenant_id) as conn:
            # `do update` av samma skäl som avregistreringstoken: en
            # `do nothing`-konflikt returnerar ingen rad. En token per tråd
            # och slag (migration 173). En befintlig token behåller sitt mål:
            # länken i ett redan skickat mejl ska fortsätta räknas när kunden
            # byter adress (granskningen 2026-12-03, fynd 9).
            return await conn.fetchval(
                """
                insert into ss_demolankar (token, tenant_id, thread_id, mal_url, slag)
                values ($1, $2, $3, $4, $5)
                on conflict (tenant_id, thread_id, slag)
                do update set token = ss_demolankar.token
                returning token
                """,
                ny_token(),
                tenant_id,
                thread_id,
                mal_url,
                slag,
            )

    async def webblank_provtoken(self, tenant_id: str, *, mal_url: str) -> str:
        from ..leads.demolank import ny_token

        async with self._scoped(tenant_id) as conn:
            return await conn.fetchval(
                """
                insert into ss_demolankar (token, tenant_id, thread_id, mal_url, slag)
                values ($1, $2, null, $3, 'prov')
                on conflict (tenant_id) where slag = 'prov'
                do update set mal_url = excluded.mal_url
                returning token
                """,
                ny_token(),
                tenant_id,
                mal_url,
            )

    async def webblank_skript_hort(self, tenant_id: str) -> Any:
        async with self._scoped(tenant_id) as conn:
            return await conn.fetchval(
                """
                select max(h.created_at)
                  from ss_demolankar d
                  join ss_demolank_handelser h on h.token = d.token
                 where d.tenant_id = $1 and d.slag in ('webbplats', 'prov')
                """,
                tenant_id,
            )

    async def registrera_demolank(
        self, token: str, *, typ: str, user_agent: str | None = None, origin: str | None = None
    ) -> str | None:
        async with self.pool.acquire() as conn:
            if typ == "klick" and origin is None:
                # GET /prova/<token>: bara demolänkar leds vidare.
                return await conn.fetchval("select public.demolank_klick($1, $2)", token, user_agent or "")
            # POST /prova/<token>: slaget avgörs av tokenen i databasen (lank_handelse).
            svar = await conn.fetchval(
                "select public.lank_handelse($1, $2, $3, $4)", token, typ, origin, user_agent or ""
            )
            return "ok" if svar == "ok" else None

    async def demobesok(
        self, tenant_id: str, *, limit: int = 200, slag: str = "demo"
    ) -> list[dict[str, Any]]:
        villkor, args = _omfang_prospekt("p", 4)
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select t.prospect_id, p.company_name as foretag, p.contact_name as kontakt,
                       p.contact_email as epost,
                       o.name as erbjudande, t.struktur,
                       count(*) filter (where h.typ = 'klick' and not h.skanner) as klick,
                       count(*) filter (where h.skanner) as skanner_klick,
                       min(h.created_at) filter (where h.typ = 'klick' and not h.skanner) as forsta_klick,
                       max(h.created_at) filter (where h.typ = 'klick' and not h.skanner) as senaste_klick,
                       count(*) filter (where h.typ = 'besok' and not h.skanner) as besok,
                       min(h.created_at) filter (where h.typ = 'besok' and not h.skanner) as forsta_besok,
                       max(h.created_at) filter (where h.typ = 'besok' and not h.skanner) as senaste_besok
                  from ss_demolankar d
                  join ss_demolank_handelser h on h.token = d.token
                  join outreach_threads t on t.id = d.thread_id and t.tenant_id = d.tenant_id
                  left join prospects p on p.id = t.prospect_id
                  left join offers o on o.id = t.offer_id
                 where d.tenant_id = $1 and d.slag = $3
                """ + villkor + """
                 group by t.id, t.prospect_id, p.company_name, p.contact_name, p.contact_email, o.name, t.struktur
                 order by max(h.created_at) desc
                 limit $2
                """,
                tenant_id,
                limit,
                slag,
                *args,
            )
        return [_row(r) for r in records]

    async def demolank_totalt(self, tenant_id: str, *, slag: str = "demo") -> dict[str, int]:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                select count(*) as lankar,
                       count(*) filter (where exists (
                         select 1 from ss_demolank_handelser h where h.token = d.token
                            and not h.skanner)) as klickade,
                       count(*) filter (where exists (
                         select 1 from ss_demolank_handelser h where h.token = d.token
                            and h.typ = 'besok' and not h.skanner)) as besokta
                  from ss_demolankar d
                 where d.tenant_id = $1 and d.slag = $2
                """,
                tenant_id,
                slag,
            )
        return {k: int(record[k] or 0) for k in ("lankar", "klickade", "besokta")}

    async def demolank_konton(self, tenant_id: str) -> set[str]:
        # Två frågor, med flit. Mottagarna läses i kundens kontext (RLS på
        # prospects och ss_demolankar). Kontona läses OSKOPAT, som
        # list_notismottagare: profiles och auth.users går bara att läsa utan
        # tenant-kontext (074), och snajp_app läser bara id och email ur
        # auth.users (126), så kontots ålder kommer ur profiles.created_at.
        villkor, args = _omfang_prospekt("p", 2)
        async with self._scoped(tenant_id) as conn:
            mottagare = await conn.fetch(
                """
                select lower(p.contact_email) as epost, min(d.created_at) as sedan
                  from ss_demolankar d
                  join outreach_threads t on t.id = d.thread_id and t.tenant_id = d.tenant_id
                  join prospects p on p.id = t.prospect_id
                 where d.tenant_id = $1 and d.slag = 'demo'
                   and coalesce(p.contact_email, '') <> ''
                """ + villkor + " group by lower(p.contact_email)",
                tenant_id,
                *args,
            )
        if not mottagare:
            return set()
        async with self.pool.acquire() as conn:
            records = await conn.fetch(
                """
                select m.epost
                  from unnest($1::text[], $2::timestamptz[]) as m(epost, sedan)
                 where exists (
                         select 1
                           from auth.users u
                           join profiles pr on pr.id = u.id
                          where lower(u.email) = m.epost
                            and pr.created_at >= m.sedan)
                """,
                [r["epost"] for r in mottagare],
                [r["sedan"] for r in mottagare],
            )
        return {r["epost"] for r in records}

    async def lankhandelser(
        self, tenant_id: str, *, thread_id: str, slag: str
    ) -> list[dict[str, Any]]:
        villkor, args = _omfang_via_trad("d.thread_id", 4)
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select h.id, h.typ, h.skanner, h.created_at
                  from ss_demolankar d
                  join ss_demolank_handelser h on h.token = d.token
                 where d.tenant_id = $1 and d.thread_id = $2 and d.slag = $3
                """ + villkor + """
                 order by h.created_at
                """,
                tenant_id,
                thread_id,
                slag,
                *args,
            )
        return [_row(r) for r in records]

    async def find_outreach_thread(
        self, tenant_id: str, *, prospect_id: str
    ) -> dict[str, Any] | None:
        # Samma fråga som läsdelen i ensure_outreach_thread nedan — men utan
        # skapandet. Se base.py för varför en GET aldrig får lämna spår.
        villkor, args = _omfang_via_prospekt("outreach_threads.prospect_id", 3)
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                "select * from outreach_threads where tenant_id = $1 and prospect_id = $2" + villkor
                + " order by created_at limit 1",
                tenant_id,
                prospect_id,
                *args,
            )
        return _row(record) if record else None

    async def ensure_outreach_thread(
        self, tenant_id: str, *, prospect_id: str
    ) -> dict[str, Any]:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                select * from outreach_threads
                where tenant_id = $1 and prospect_id = $2
                order by created_at limit 1
                """,
                tenant_id,
                prospect_id,
            )
            if record is None:
                record = await conn.fetchrow(
                    """
                    insert into outreach_threads (tenant_id, prospect_id)
                    values ($1, $2)
                    returning *
                    """,
                    tenant_id,
                    prospect_id,
                )
        return _row(record)

    async def record_inbound_reply(
        self,
        tenant_id: str,
        *,
        thread_id: str,
        body: str,
        avsandare_epost: str | None = None,
        avsandare_namn: str | None = None,
        rfc_message_id: str | None = None,
    ) -> dict[str, Any]:
        epost = (avsandare_epost or "").strip().casefold() or None
        namn = (avsandare_namn or "").strip()[:200] or None
        async with self._scoped(tenant_id) as conn:
            message = await conn.fetchrow(
                """
                insert into outreach_messages
                  (tenant_id, thread_id, direction, body, sent_at, avsandare_epost, avsandare_namn,
                   rfc_message_id)
                values ($1, $2, 'inbound', $3, now(), $4, $5, $6)
                returning *
                """,
                tenant_id,
                thread_id,
                body,
                epost,
                namn,
                giltigt_message_id(rfc_message_id),
            )
            await conn.execute(
                "update outreach_threads set last_inbound_at = now() where tenant_id = $1 and id = $2",
                tenant_id,
                thread_id,
            )
        return _row(message)

    async def satt_svarsadress(
        self, tenant_id: str, thread_id: str, *, epost: str | None, namn: str | None
    ) -> None:
        adress = (epost or "").strip().casefold() or None
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                "update outreach_threads set svarsadress = $3, svarsnamn = $4 where tenant_id = $1 and id = $2",
                tenant_id,
                thread_id,
                adress,
                ((namn or "").strip()[:200] or None) if adress else None,
            )

    async def satt_tradsprak(self, tenant_id: str, thread_id: str, *, language_state: str) -> None:
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                "update outreach_threads set language_state = $3 where tenant_id = $1 and id = $2",
                tenant_id,
                thread_id,
                language_state,
            )

    async def utskick_for_prospekt(self, tenant_id: str, prospect_ids: list[str]) -> dict[str, int]:
        if not prospect_ids:
            return {"kontaktade": 0, "uppfoljningar": 0, "svar": 0, "moten": 0}
        villkor, args = _omfang_via_prospekt("t.prospect_id", 3)
        villkor_mote, args_mote = _omfang_via_prospekt("lead_moten.prospect_id", 3)
        async with self._scoped(tenant_id) as conn:
            rad = await conn.fetchrow(
                """
                with per_trad as (
                  select t.id,
                         count(*) filter (where m.direction = 'outbound' and m.sent_at is not null) as skickade,
                         bool_or(m.direction = 'inbound' and not m.autosvar) as svarat
                    from outreach_threads t
                    join outreach_messages m on m.thread_id = t.id and m.tenant_id = t.tenant_id
                   where t.tenant_id = $1 and t.prospect_id = any($2::uuid[])
                """ + villkor + """
                   group by t.id
                )
                select count(*) filter (where skickade > 0)::int as kontaktade,
                       coalesce(sum(greatest(skickade - 1, 0)), 0)::int as uppfoljningar,
                       count(*) filter (where svarat)::int as svar
                  from per_trad
                """,
                tenant_id,
                [str(p) for p in prospect_ids],
                *args,
            )
            # Bokade möten (del G punkt 8): leads med ett möte som räknas som bokat (moten.BOKADE).
            moten = await conn.fetchval(
                """
                select count(distinct prospect_id)::int
                  from lead_moten
                 where tenant_id = $1 and prospect_id = any($2::uuid[])
                   and lage in ('bekraftad', 'inbjuden', 'accepterad', 'genomford')
                """ + villkor_mote,
                tenant_id,
                [str(p) for p in prospect_ids],
                *args_mote,
            )
        return {"kontaktade": rad["kontaktade"], "uppfoljningar": rad["uppfoljningar"], "svar": rad["svar"],
                "moten": int(moten or 0)}

    async def markera_autosvar(self, tenant_id: str, *, thread_id: str, message_id: str) -> None:
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                """
                update outreach_messages set autosvar = true
                 where tenant_id = $1 and thread_id = $2 and id = $3 and direction = 'inbound'
                """,
                tenant_id,
                thread_id,
                message_id,
            )
            await conn.execute(
                """
                update outreach_threads t
                   set last_inbound_at = (
                     select max(m.sent_at) from outreach_messages m
                      where m.tenant_id = t.tenant_id and m.thread_id = t.id
                        and m.direction = 'inbound' and not m.autosvar
                   )
                 where t.tenant_id = $1 and t.id = $2
                """,
                tenant_id,
                thread_id,
            )

    async def list_outreach_threads(self, tenant_id: str) -> list[dict[str, Any]]:
        villkor, args = _omfang_prospekt("p", 2)
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select t.*,
                       p.company_name,
                       p.contact_email,
                       p.origin,
                       p.status as prospect_status,
                       p.arkiverad_at,
                       -- distinct: joinen mot send_queue multiplicerar
                       -- meddelanderaderna (två köposter = varje mejl två gånger).
                       count(distinct m.id) filter (
                         where m.direction = 'outbound' and m.sent_at is not null
                       ) as outbound_sent_count,
                       min(m.sent_at) filter (
                         where m.direction = 'outbound'
                       ) as first_outbound_sent_at,
                       max(m.sent_at) filter (
                         where m.direction = 'outbound'
                       ) as last_outbound_sent_at,
                       (count(distinct m.id) filter (
                          where m.direction = 'outbound' and m.sent_at is null
                            and m.kasserad_at is null
                        ) > 0
                        or count(distinct q.id) filter (
                          where q.status in ('queued', 'awaiting_review')
                        ) > 0) as has_pending_item
                from outreach_threads t
                left join prospects p on p.id = t.prospect_id
                left join outreach_messages m on m.thread_id = t.id
                left join send_queue q on q.thread_id = t.id
                where t.tenant_id = $1
                """ + villkor + """
                group by t.id, p.company_name, p.contact_email, p.origin, p.status, p.arkiverad_at
                """,
                tenant_id,
                *args,
            )
        return [_row(r) for r in records]

    async def cancel_pending_sends(self, tenant_id: str, thread_id: str) -> int:
        async with self._scoped(tenant_id) as conn:
            resultat = await conn.execute(
                """
                update send_queue set status = 'cancelled'
                where tenant_id = $1 and thread_id = $2
                  and status in ('queued', 'awaiting_review')
                """,
                tenant_id,
                thread_id,
            )
            # Utkastet bakom en inställd post skickas aldrig: kasserat, så att
            # det inte väljs som väntande text eller spärrar uppföljningar (107).
            await conn.execute(
                """
                update outreach_messages set kasserad_at = now()
                where tenant_id = $1 and thread_id = $2 and direction = 'outbound'
                  and sent_at is null and kasserad_at is null
                """,
                tenant_id,
                thread_id,
            )
        return int(resultat.split()[-1])

    async def list_pending_sends(self, tenant_id: str, thread_id: str) -> list[dict[str, Any]]:
        villkor, args = _omfang_via_trad("send_queue.thread_id", 3)
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select * from send_queue
                where tenant_id = $1 and thread_id = $2
                  and status in ('queued', 'awaiting_review')
                """ + villkor + " order by created_at, scheduled_at",
                tenant_id,
                thread_id,
                *args,
            )
        return [_avkoda_jsonb(_row(r), "gate_checks") for r in records]

    async def reschedule_pending_sends(
        self, tenant_id: str, thread_id: str, *, until
    ) -> int:
        async with self._scoped(tenant_id) as conn:
            resultat = await conn.execute(
                """
                update send_queue set scheduled_at = $3
                where tenant_id = $1 and thread_id = $2 and status = 'queued'
                """,
                tenant_id,
                thread_id,
                until,
            )
        return int(resultat.split()[-1])

    # -- Iris-konversationer (migration 149) --------------------------------

    # -- Mötet som post (migration 179) ------------------------------------

    async def skapa_mote(
        self,
        tenant_id: str,
        *,
        prospect_id: str,
        thread_id: str | None,
        lage: str = "forhandlas",
        falt: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        varden = kontrollera_mote({**(falt or {}), "lage": lage})
        kontrollera_mote_rad(varden)
        kolumner = ["tenant_id", "prospect_id", "thread_id", *varden]
        parametrar = [tenant_id, prospect_id, thread_id, *varden.values()]
        platser = ", ".join(f"${i}" for i in range(1, len(kolumner) + 1))
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                f"""
                insert into lead_moten ({", ".join(kolumner)})
                values ({platser})
                on conflict (tenant_id, thread_id)
                  where thread_id is not null
                    and lage in ('forhandlas', 'bekraftad', 'inbjuden', 'accepterad', 'ombokas', 'utan_tid')
                  do nothing
                returning *
                """,
                *parametrar,
            )
            if record is None and thread_id:
                record = await conn.fetchrow(
                    "select * from lead_moten where tenant_id = $1 and thread_id = $2 and lage = any($3::text[])",
                    tenant_id, thread_id, list(AKTIVA_MOTESLAGEN),
                )
        return _row(record)

    async def uppdatera_mote(
        self, tenant_id: str, mote_id: str, *, falt: dict[str, Any]
    ) -> dict[str, Any] | None:
        varden = kontrollera_mote(dict(falt))
        if not varden:
            return await self.get_mote(tenant_id, mote_id)
        satt = ", ".join(f"{k} = ${i}" for i, k in enumerate(varden, start=3))
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                f"update lead_moten set {satt}, updated_at = now() where tenant_id = $1 and id = $2 returning *",
                tenant_id, mote_id, *varden.values(),
            )
        return _row(record)

    async def get_mote(self, tenant_id: str, mote_id: str) -> dict[str, Any] | None:
        villkor, args = _omfang_via_prospekt("prospect_id", 3)
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                "select * from lead_moten where tenant_id = $1 and id = $2" + villkor, tenant_id, mote_id, *args
            )
        return _row(record)

    async def aktivt_mote(self, tenant_id: str, thread_id: str) -> dict[str, Any] | None:
        villkor, args = _omfang_via_prospekt("prospect_id", 4)
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                "select * from lead_moten where tenant_id = $1 and thread_id = $2 and lage = any($3::text[])" + villkor,
                tenant_id, thread_id, list(AKTIVA_MOTESLAGEN), *args,
            )
        return _row(record)

    async def list_moten(
        self,
        tenant_id: str,
        *,
        prospect_id: str | None = None,
        thread_ids: list[str] | None = None,
        lagen: list[str] | None = None,
        fran: Any = None,
        till: Any = None,
    ) -> list[dict[str, Any]]:
        villkor, args = _omfang_via_prospekt("prospect_id", 7)
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select * from lead_moten
                 where tenant_id = $1
                   and ($2::uuid is null or prospect_id = $2::uuid)
                   and ($3::uuid[] is null or thread_id = any($3::uuid[]))
                   and ($4::text[] is null or lage = any($4::text[]))
                   and ($5::timestamptz is null or start_at >= $5::timestamptz)
                   and ($6::timestamptz is null or start_at < $6::timestamptz)
                """ + villkor + """
                 order by start_at nulls last, created_at
                """,
                tenant_id, prospect_id, thread_ids, lagen, fran, till, *args,
            )
        return [_row(r) for r in records]

    async def skapa_motestid(
        self,
        tenant_id: str,
        *,
        mote_id: str,
        riktning: str,
        start_at: Any,
        slut_at: Any,
        slag: str,
        uttryck: str | None = None,
        meddelande_id: str | None = None,
    ) -> dict[str, Any]:
        kontrollera_motestid(riktning=riktning, slag=slag, start_at=start_at, slut_at=slut_at)
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                insert into lead_mote_tider
                  (tenant_id, mote_id, riktning, start_at, slut_at, slag, uttryck, meddelande_id)
                values ($1, $2, $3, $4, $5, $6, $7, $8)
                returning *
                """,
                tenant_id, mote_id, riktning, start_at, slut_at, slag,
                (uttryck or "").strip()[:300] or None, meddelande_id,
            )
        return _row(record)

    async def list_motestider(self, tenant_id: str, mote_id: str) -> list[dict[str, Any]]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                "select * from lead_mote_tider where tenant_id = $1 and mote_id = $2 order by created_at, id",
                tenant_id, mote_id,
            )
        return [_row(r) for r in records]

    async def satt_motestid_lage(self, tenant_id: str, tid_id: str, *, lage: str) -> None:
        if lage not in MOTESTID_LAGEN:
            raise ValueError(f"lage={lage!r} bryter mot checken (179).")
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                "update lead_mote_tider set lage = $3 where tenant_id = $1 and id = $2", tenant_id, tid_id, lage
            )

    async def satt_mote_data(self, tenant_id: str, message_id: str, *, data: dict[str, Any] | None) -> None:
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                "update outreach_messages set mote_data = $3::jsonb where tenant_id = $1 and id = $2",
                tenant_id, message_id, json.dumps(data, ensure_ascii=False, default=str) if data else None,
            )

    # -- Kalenderkopplingen (migration 181) ------------------------------------

    async def spara_kalendertillstand(
        self,
        tenant_id: str,
        *,
        nonce: str,
        user_id: str,
        leverantor: str,
        verifierare: str,
        giltig_till: Any,
    ) -> None:
        if leverantor not in KALENDERLEVERANTORER:
            raise ValueError(f"leverantor={leverantor!r} bryter mot checken (181).")
        async with self._scoped(tenant_id) as conn:
            # Gamla, aldrig använda tillstånd städas i samma steg.
            await conn.execute("delete from kalender_tillstand where tenant_id = $1 and giltig_till < now()", tenant_id)
            await conn.execute(
                """
                insert into kalender_tillstand (nonce, tenant_id, user_id, leverantor, verifierare, giltig_till)
                values ($1, $2, $3::uuid, $4, $5, $6)
                """,
                nonce, tenant_id, user_id, leverantor, verifierare, giltig_till,
            )

    async def ta_kalendertillstand(self, tenant_id: str, nonce: str) -> dict[str, Any] | None:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                "delete from kalender_tillstand where tenant_id = $1 and nonce = $2 returning *", tenant_id, nonce
            )
        return _row(record)

    async def spara_kalenderkoppling(
        self,
        tenant_id: str,
        *,
        user_id: str,
        leverantor: str,
        konto_epost: str | None,
        behorigheter: list[str],
        nycklar: str,
        atkomst_giltig_till: Any,
    ) -> dict[str, Any]:
        varden = kontrollera_kalenderkoppling({
            "leverantor": leverantor, "konto_epost": konto_epost, "behorigheter": behorigheter,
            "nycklar": nycklar, "atkomst_giltig_till": atkomst_giltig_till,
        })
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                insert into kalenderkopplingar
                  (tenant_id, user_id, leverantor, konto_epost, behorigheter, nycklar, atkomst_giltig_till)
                values ($1, $2::uuid, $3, $4, $5::text[], $6, $7)
                on conflict (user_id, leverantor) do update
                  set konto_epost = excluded.konto_epost, behorigheter = excluded.behorigheter,
                      nycklar = excluded.nycklar, atkomst_giltig_till = excluded.atkomst_giltig_till,
                      lage = 'aktiv', senaste_fel = null, fornyas_till = null, updated_at = now()
                  where kalenderkopplingar.tenant_id = excluded.tenant_id
                returning *
                """,
                tenant_id, user_id, varden["leverantor"], varden["konto_epost"], varden["behorigheter"],
                varden["nycklar"], varden["atkomst_giltig_till"],
            )
        if record is None:
            raise ValueError("Användaren har kopplingen hos en annan kund (181, unik per användare).")
        return _row(record)

    async def get_kalenderkoppling(self, tenant_id: str, koppling_id: str) -> dict[str, Any] | None:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                "select * from kalenderkopplingar where tenant_id = $1 and id = $2::uuid", tenant_id, koppling_id
            )
        return _row(record)

    async def list_kalenderkopplingar(
        self, tenant_id: str, *, user_id: str | None = None, lage: str | None = None
    ) -> list[dict[str, Any]]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select * from kalenderkopplingar
                 where tenant_id = $1
                   and ($2::uuid is null or user_id = $2::uuid)
                   and ($3::text is null or lage = $3::text)
                 order by created_at, id
                """,
                tenant_id, user_id, lage,
            )
        return [_row(r) for r in records]

    async def uppdatera_kalenderkoppling(
        self, tenant_id: str, koppling_id: str, *, falt: dict[str, Any]
    ) -> dict[str, Any] | None:
        varden = kontrollera_kalenderkoppling(dict(falt))
        varden.pop("leverantor", None)
        if not varden:
            return await self.get_kalenderkoppling(tenant_id, koppling_id)
        satt = ", ".join(
            f"{k} = ${i}::text[]" if k == "behorigheter" else f"{k} = ${i}" for i, k in enumerate(varden, start=3)
        )
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                f"update kalenderkopplingar set {satt}, updated_at = now() "
                "where tenant_id = $1 and id = $2::uuid returning *",
                tenant_id, koppling_id, *varden.values(),
            )
        return _row(record)

    async def las_kalenderkoppling_for_fornyelse(
        self, tenant_id: str, koppling_id: str, *, nu: Any, till: Any
    ) -> dict[str, Any] | None:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                update kalenderkopplingar set fornyas_till = $4
                 where tenant_id = $1 and id = $2::uuid
                   and (fornyas_till is null or fornyas_till <= $3)
                returning *
                """,
                tenant_id, koppling_id, nu, till,
            )
        return _row(record)

    async def radera_kalenderkoppling(self, tenant_id: str, koppling_id: str) -> bool:
        async with self._scoped(tenant_id) as conn:
            resultat = await conn.execute(
                "delete from kalenderkopplingar where tenant_id = $1 and id = $2::uuid", tenant_id, koppling_id
            )
        return resultat.split()[-1] != "0"

    async def koa_kalenderutskick(
        self,
        tenant_id: str,
        *,
        mote_id: str,
        atgard: str,
        start_at: Any = None,
        slut_at: Any = None,
        meddelande_id: str | None = None,
    ) -> dict[str, Any]:
        kontrollera_kalenderutskick({"atgard": atgard})
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                insert into kalender_utskick (tenant_id, mote_id, atgard, start_at, slut_at, meddelande_id)
                values ($1, $2::uuid, $3, $4, $5, $6::uuid)
                on conflict (tenant_id, mote_id, atgard) where status = 'koad' do nothing
                returning *
                """,
                tenant_id, mote_id, atgard, start_at, slut_at, meddelande_id,
            )
            if record is None:
                record = await conn.fetchrow(
                    "select * from kalender_utskick where tenant_id = $1 and mote_id = $2::uuid "
                    "and atgard = $3 and status = 'koad'",
                    tenant_id, mote_id, atgard,
                )
        return _row(record)

    async def list_kalenderutskick(
        self, tenant_id: str, *, mote_id: str | None = None, status: str | None = None
    ) -> list[dict[str, Any]]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select * from kalender_utskick
                 where tenant_id = $1
                   and ($2::uuid is null or mote_id = $2::uuid)
                   and ($3::text is null or status = $3::text)
                 order by created_at, id
                """,
                tenant_id, mote_id, status,
            )
        return [_row(r) for r in records]

    async def satt_kalenderutskick(self, tenant_id: str, utskick_id: str, *, falt: dict[str, Any]) -> None:
        varden = kontrollera_kalenderutskick(dict(falt))
        varden.pop("atgard", None)
        if not varden:
            return
        satt = ", ".join(f"{k} = ${i}" for i, k in enumerate(varden, start=3))
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                f"update kalender_utskick set {satt}, updated_at = now() where tenant_id = $1 and id = $2::uuid",
                tenant_id, utskick_id, *varden.values(),
            )

    async def logga_handelse(
        self,
        tenant_id: str,
        *,
        prospect_id: str,
        thread_id: str | None,
        typ: str,
        kalla: str = "kod",
        detalj: dict[str, Any] | None = None,
        notis: bool = False,
        last: bool = False,
    ) -> dict[str, Any]:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                insert into lead_handelser
                  (tenant_id, prospect_id, thread_id, typ, kalla, detalj, notis, last_at)
                values ($1, $2, $3, $4, $5, $6::jsonb, $7, case when $7 and $8 then now() end)
                returning *
                """,
                tenant_id,
                prospect_id,
                thread_id,
                typ,
                kalla,
                json.dumps(detalj or {}, ensure_ascii=False, default=str),
                notis,
                last,
            )
        return _avkoda_jsonb(_row(record), "detalj")

    async def list_handelser(self, tenant_id: str, *, thread_id: str) -> list[dict[str, Any]]:
        villkor, args = _omfang_via_trad("thread_id", 3)
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select * from lead_handelser
                 where tenant_id = $1 and thread_id = $2
                """ + villkor + """
                 order by created_at, id
                """,
                tenant_id,
                thread_id,
                *args,
            )
        return [_avkoda_jsonb(_row(r), "detalj") for r in records]

    async def list_notiser(self, tenant_id: str, *, limit: int = 30) -> list[dict[str, Any]]:
        villkor, args = _omfang_via_prospekt("h.prospect_id", 3)
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select h.*, p.company_name
                  from lead_handelser h
                  left join prospects p on p.id = h.prospect_id
                 where h.tenant_id = $1 and h.notis
                """ + villkor + """
                 order by h.created_at desc, h.id desc
                 limit $2
                """,
                tenant_id,
                limit,
                *args,
            )
        return [_avkoda_jsonb(_row(r), "detalj") for r in records]

    async def antal_olasta_notiser(self, tenant_id: str) -> int:
        # Räkningen följer insynen som list_notiser (granskningen S6).
        villkor, args = _omfang_via_prospekt("prospect_id", 2)
        async with self._scoped(tenant_id) as conn:
            return int(
                await conn.fetchval(
                    "select count(*) from lead_handelser where tenant_id = $1 and notis and last_at is null" + villkor,
                    tenant_id,
                    *args,
                )
                or 0
            )

    async def markera_notiser_lasta(
        self, tenant_id: str, *, ids: list[str] | None = None, thread_id: str | None = None
    ) -> int:
        # Bara notiser inom insynen (granskningen M3); räkningen följer list_notiser.
        villkor, args = _omfang_via_prospekt("prospect_id", 4)
        async with self._scoped(tenant_id) as conn:
            resultat = await conn.execute(
                """
                update lead_handelser set last_at = now()
                 where tenant_id = $1 and notis and last_at is null
                   and ($2::uuid[] is null or id = any($2::uuid[]))
                   and ($3::uuid is null or thread_id = $3::uuid)
                """ + villkor,
                tenant_id,
                ids,
                thread_id,
                *args,
            )
        return int(resultat.split()[-1])

    async def konversationstradar(self, tenant_id: str) -> list[dict[str, Any]]:
        villkor, args = _omfang_prospekt("p", 2)
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select t.id as thread_id, t.prospect_id, t.svarsklass, t.steg, t.aterkom_datum,
                       t.last_inbound_at, p.company_name, p.contact_name, p.contact_email,
                       p.status,
                       sv.id as svar_id, sv.body as svar_body, sv.sent_at as svar_at,
                       u.id as utkast_id, u.subject as utkast_subject, u.body as utkast_body,
                       u.created_at as utkast_at,
                       agg.senast_skickat_at, coalesce(agg.antal, 0) as antal_meddelanden,
                       coalesce(h.olasta, 0) as olasta, h.senaste_handelse_at
                  from outreach_threads t
                  join prospects p on p.id = t.prospect_id
                  left join lateral (
                    select count(*) filter (where notis and last_at is null)::int as olasta,
                           max(created_at) as senaste_handelse_at,
                           bool_or(typ in ('extern', 'steg', 'mote')) as manuell
                      from lead_handelser where thread_id = t.id
                  ) h on true
                  left join lateral (
                    select m.id, m.body, m.sent_at from outreach_messages m
                     where m.thread_id = t.id and m.direction = 'inbound' and not m.autosvar
                     order by m.sent_at desc nulls last, m.created_at desc, m.id desc limit 1
                  ) sv on true
                  left join lateral (
                    select m.id, m.subject, m.body, m.created_at from outreach_messages m
                     where m.thread_id = t.id and m.direction = 'outbound'
                       and m.sent_at is null and m.kasserad_at is null
                     order by m.created_at desc, m.id desc limit 1
                  ) u on true
                  left join lateral (
                    select max(m.sent_at) filter (where m.direction = 'outbound') as senast_skickat_at,
                           (count(*) filter (where m.direction = 'inbound' or m.sent_at is not null))::int as antal
                      from outreach_messages m where m.thread_id = t.id
                  ) agg on true
                 where t.tenant_id = $1
                   and p.arkiverad_at is null and p.origin <> 'example'
                   and (t.last_inbound_at is not null or coalesce(h.manuell, false)
                        or p.status in ('meeting', 'won'))
                """ + villkor,
                tenant_id,
                *args,
            )
        return [_row(r) for r in records]

    async def satt_trad_steg(self, tenant_id: str, thread_id: str, *, steg: str | None, aterkom_datum: Any) -> None:
        if isinstance(aterkom_datum, str):
            aterkom_datum = date.fromisoformat(aterkom_datum)
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                "update outreach_threads set steg = $3, aterkom_datum = $4 where tenant_id = $1 and id = $2",
                tenant_id,
                thread_id,
                steg,
                aterkom_datum,
            )

    async def nolla_trad_steg(self, tenant_id: str, thread_id: str) -> None:
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                "update outreach_threads set steg = null where tenant_id = $1 and id = $2 and steg is not null",
                tenant_id,
                thread_id,
            )

    async def aterkom_datum(self, tenant_id: str) -> dict[str, Any]:
        villkor, args = _omfang_via_prospekt("outreach_threads.prospect_id", 2)
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                "select prospect_id, aterkom_datum from outreach_threads "
                "where tenant_id = $1 and aterkom_datum is not null" + villkor,
                tenant_id,
                *args,
            )
        return {str(r["prospect_id"]): r["aterkom_datum"] for r in records}

    async def aterstall_utkast(self, tenant_id: str, thread_id: str, message_id: str) -> bool:
        async with self._scoped(tenant_id) as conn:
            resultat = await conn.execute(
                """
                update outreach_messages set kasserad_at = null
                 where tenant_id = $1 and thread_id = $2 and id = $3 and direction = 'outbound'
                   and sent_at is null and kasserad_at is not null
                """,
                tenant_id,
                thread_id,
                message_id,
            )
        return resultat.split()[-1] == "1"

    async def ny_granskningspost(self, tenant_id: str, thread_id: str, *, scheduled_at: Any) -> dict[str, Any]:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                insert into send_queue (tenant_id, thread_id, scheduled_at, status, gate_checks)
                values ($1, $2, $3, 'awaiting_review', '{}'::jsonb)
                returning *
                """,
                tenant_id,
                thread_id,
                scheduled_at,
            )
        return _avkoda_jsonb(_row(record), "gate_checks")

    async def utkast_lagen(
        self, tenant_id: str, *, med_text: bool = False, prospect_id: str | None = None,
        bara: list[str] | None = None,
    ) -> dict[str, dict[str, Any]]:
        if bara is not None and not bara:
            return {}
        # Texten bara på begäran: listan över alla leads ska inte bära 500
        # mejlkroppar. Väntande meddelande först (osänt, icke-kasserat),
        # därefter det senaste; created_at kom med 107, och äldre rader har
        # samma värde — sent_at och id bryter den oavgjorda ordningen.
        villkor, args = _omfang_via_prospekt("t.prospect_id", 4)
        text_kolumner = ", m.id as message_id, m.subject, m.body" if med_text else ""
        text_join = (
            """
              left join lateral (
                select om.id, om.subject, om.body from outreach_messages om
                 where om.thread_id = t.id and om.direction = 'outbound'
                 order by (om.sent_at is null and om.kasserad_at is null) desc,
                          om.created_at desc, om.sent_at desc nulls last, om.id desc
                 limit 1
              ) m on true
            """
            if med_text
            else ""
        )
        # Två former av samma fråga (2026-11-10). För ETT prospekt slås
        # meddelanden och köpost upp per tråd (lateral). För HELA kunden gav
        # den formen en genomläsning av send_queue per tråd, som saknar index
        # på thread_id: uppmätt i development 3 184 genomläsningar och 1,8 s
        # per anrop, från varje vy som visar utkastens läge. Då läses båda
        # tabellerna i stället EN gång och paras ihop. Formerna ger samma
        # rader (jämfört rad för rad mot development, 1 826 ms mot 99 ms).
        if prospect_id is not None:
            underlag = """
                  left join lateral (
                    select max(om.sent_at) as skickat_at,
                           (count(*) filter (where om.sent_at is not null))::int as antal_skickade,
                           (count(*) filter (where om.sent_at is null and om.kasserad_at is null))::int as antal_osanda
                      from outreach_messages om
                     where om.thread_id = t.id and om.direction = 'outbound'
                  ) s on true
                  left join lateral (
                    select sq.id, sq.status, sq.gate_checks, sq.scheduled_at
                      from send_queue sq
                     where sq.thread_id = t.id
                     order by sq.created_at desc, sq.scheduled_at desc
                     limit 1
                  ) q on true
            """
        else:
            underlag = """
                  left join (
                    select om.thread_id, max(om.sent_at) as skickat_at,
                           (count(*) filter (where om.sent_at is not null))::int as antal_skickade,
                           (count(*) filter (where om.sent_at is null and om.kasserad_at is null))::int as antal_osanda
                      from outreach_messages om
                     where om.tenant_id = $1 and om.direction = 'outbound'
                     group by om.thread_id
                  ) s on s.thread_id = t.id
                  left join (
                    select distinct on (sq.thread_id)
                           sq.thread_id, sq.id, sq.status, sq.gate_checks, sq.scheduled_at
                      from send_queue sq
                     where sq.tenant_id = $1
                     order by sq.thread_id, sq.created_at desc, sq.scheduled_at desc
                  ) q on q.thread_id = t.id
            """
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                f"""
                select distinct on (t.prospect_id)
                       t.prospect_id, t.id as thread_id,
                       s.skickat_at, coalesce(s.antal_skickade, 0) as antal_skickade,
                       coalesce(s.antal_osanda, 0) as antal_osanda,
                       q.id as queue_item_id, q.status as ko_status, q.gate_checks, q.scheduled_at
                       {text_kolumner}
                  from outreach_threads t
                  {underlag}
                  {text_join}
                 where t.tenant_id = $1
                   and ($2::uuid is null or t.prospect_id = $2::uuid)
                   and ($3::uuid[] is null or t.prospect_id = any($3::uuid[]))
                   {villkor}
                 order by t.prospect_id, t.created_at
                """,
                tenant_id,
                prospect_id,
                bara,
                *args,
            )
        return {str(r["prospect_id"]): _avkoda_jsonb(_row(r), "gate_checks") for r in records}

    # -- Agentens föreslagna lärdomar (migration 051) -----------------------

    async def save_agent_suggestion(
        self,
        tenant_id: str,
        *,
        agent_type: str,
        kind: str,
        title: str,
        content: dict[str, Any],
        dedupe_key: str,
    ) -> dict[str, Any] | None:
        async with self._scoped(tenant_id) as conn:
            # `on conflict do nothing` mot det partiella unika indexet — en
            # dubblett ger None till anroparen i stället för en ny rad, samma
            # kontrakt som MemoryStorage.
            record = await conn.fetchrow(
                """
                insert into agent_suggestions
                  (tenant_id, agent_type, kind, title, content, dedupe_key)
                values ($1, $2, $3, $4, $5, $6)
                on conflict (tenant_id, dedupe_key) where status = 'ny'
                do nothing
                returning *
                """,
                tenant_id,
                agent_type,
                kind,
                title,
                json.dumps(content, ensure_ascii=False),
                dedupe_key,
            )
        return _row(record)

    async def list_agent_suggestions(
        self, tenant_id: str, *, status: str | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 200))
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select * from agent_suggestions
                where tenant_id = $1 and ($2::text is null or status = $2)
                order by created_at desc
                limit $3
                """,
                tenant_id,
                status,
                limit,
            )
        return [_row(r) for r in records]

    async def rakna_agent_suggestion(
        self, tenant_id: str, suggestion_id: str, *, nyckel: str = ""
    ) -> dict[str, Any] | None:
        # En sats: två samtidiga frågor räknas båda. Samma regel som
        # kunskapsluckor.rakna_upp, som minneslagret använder.
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                update agent_suggestions set content = content || jsonb_build_object(
                  'antal', coalesce((content->>'antal')::int, 1) + 1,
                  'nycklar', coalesce(content->'nycklar', '[]'::jsonb) || case
                    when $3::text = ''
                      or coalesce(content->'nycklar', '[]'::jsonb) ? $3::text
                      or jsonb_array_length(coalesce(content->'nycklar', '[]'::jsonb)) >= $4::int
                    then '[]'::jsonb else jsonb_build_array($3::text) end)
                where tenant_id = $1 and id = $2 and status = 'ny'
                returning *
                """,
                tenant_id,
                suggestion_id,
                nyckel,
                kunskapsluckor.MAX_NYCKLAR,
            )
        return _row(record)

    async def update_agent_suggestion_status(
        self, tenant_id: str, suggestion_id: str, *, status: str, fran: str | None = None
    ) -> dict[str, Any] | None:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                update agent_suggestions set status = $3
                where tenant_id = $1 and id = $2 and ($4::text is null or status = $4)
                returning *
                """,
                tenant_id,
                suggestion_id,
                status,
                fran,
            )
        return _row(record)

    # -- Kundens dom över en körning (agent_feedback, migration 010) --------

    async def save_agent_feedback(
        self,
        tenant_id: str,
        *,
        run_id: str,
        verdict: str,
        comment: str | None = None,
        corrected_output: str | None = None,
    ) -> dict[str, Any]:
        # Kolumncheck och FK kastar i Postgres av sig själva; run-ägarskapet
        # kontrolleras explicit så att ett run_id från EN ANNAN tenant ger
        # samma fel som ett som inte finns — FK:n ensam skiljer inte på dem.
        async with self._scoped(tenant_id) as conn:
            ags = await conn.fetchval(
                "select 1 from agent_runs where tenant_id = $1 and id = $2",
                tenant_id,
                run_id,
            )
            if not ags:
                raise ValueError(f"run_id={run_id!r} finns inte i agent_runs hos tenanten.")
            record = await conn.fetchrow(
                """
                insert into agent_feedback
                  (tenant_id, run_id, verdict, comment, corrected_output)
                values ($1, $2, $3, $4, $5)
                returning *
                """,
                tenant_id,
                run_id,
                verdict,
                comment,
                corrected_output,
            )
        return _row(record)

    async def list_agent_feedback(
        self, tenant_id: str, *, verdict: str | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 200))
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select * from agent_feedback
                where tenant_id = $1 and ($2::text is null or verdict = $2)
                order by created_at desc
                limit $3
                """,
                tenant_id,
                verdict,
                limit,
            )
        return [_row(r) for r in records]

    # -- Kundminne (migration 052) ------------------------------------------

    async def add_customer_facts(
        self, tenant_id: str, customer_id: str, *, fakta: list[str]
    ) -> int:
        rensade = [str(r or "").strip() for r in fakta]
        rensade = [r for r in rensade if r]
        if not rensade:
            return 0
        antal = 0
        async with self._scoped(tenant_id) as conn:
            for text in rensade:
                # Dubblettspärr per (kund, fakta) — exakt samma rad två gånger
                # är ett dubbelklick, inte ny kunskap. Ingen unik constraint i
                # schemat (fakta är fritext utan normaliserad form), så
                # kontrollen görs här, i samma transaktionsscope.
                finns = await conn.fetchval(
                    """
                    select 1 from customer_memory
                    where tenant_id = $1 and customer_id = $2
                      and lower(fakta) = lower($3)
                    """,
                    tenant_id,
                    customer_id,
                    text,
                )
                if finns:
                    continue
                await conn.execute(
                    """
                    insert into customer_memory (tenant_id, customer_id, fakta)
                    values ($1, $2, $3)
                    """,
                    tenant_id,
                    customer_id,
                    text,
                )
                antal += 1
        return antal

    async def get_customer_facts(
        self, tenant_id: str, customer_id: str, *, limit: int = 12
    ) -> list[str]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select fakta from (
                  select fakta, created_at from customer_memory
                  where tenant_id = $1 and customer_id = $2
                  order by created_at desc
                  limit $3
                ) senaste
                order by created_at asc
                """,
                tenant_id,
                customer_id,
                max(1, limit),
            )
        return [str(r["fakta"]) for r in records]

    # -- Golden eval-cases (agent_evals) ------------------------------------

    async def save_eval_case(
        self,
        tenant_id: str,
        *,
        agent_type: str,
        input_text: str,
        expected_traits: dict[str, Any],
        approved_output: str | None = None,
    ) -> dict[str, Any]:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                insert into agent_evals
                  (tenant_id, agent_type, input, expected_traits, approved_output)
                values ($1, $2, $3, $4, $5)
                returning *
                """,
                tenant_id,
                agent_type,
                input_text,
                json.dumps(expected_traits, ensure_ascii=False),
                approved_output,
            )
        rad = _row(record)
        rad["expected_traits"] = expected_traits
        return rad

    async def list_eval_cases(
        self, tenant_id: str, *, agent_type: str | None = None, limit: int = 100
    ) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 500))
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select * from agent_evals
                where tenant_id = $1 and ($2::text is null or agent_type = $2)
                order by created_at
                limit $3
                """,
                tenant_id,
                agent_type,
                limit,
            )
        rader = []
        for r in records:
            rad = _row(r)
            try:
                rad["expected_traits"] = json.loads(rad.get("expected_traits") or "{}")
            except (TypeError, ValueError):
                rad["expected_traits"] = {}
            rader.append(rad)
        return rader

    async def create_prospect(
        self,
        tenant_id: str,
        *,
        company_name: str,
        contact_name: str | None = None,
        contact_email: str | None = None,
        origin: str = "manual",
        profil: dict[str, Any] | None = None,
        ansvarig_anvandare: str | None = None,
    ) -> dict[str, Any]:
        # Profilfälten (migration 031) sätts i SAMMA insert och inte med en
        # efterföljande update. En prospektrad som existerar utan sin ort och
        # sitt org.nr, om än bara i en millisekund, är en rad granskningsvyn kan
        # hinna läsa — och `update_prospect` tar med flit bara bedömningsfälten.
        extra = {
            namn: värde
            for namn, värde in (profil or {}).items()
            if namn in _PROSPEKT_PROFILFALT and värde is not None
        }
        # Den som startade körningen eller lade till bolaget blir ansvarig
        # (migration 196, planen P11). Autopiloten och schemaläggaren har ingen.
        if ansvarig := (omfang.som_uuid(ansvarig_anvandare) or omfang.skapare()):
            extra["ansvarig_anvandare"] = ansvarig

        async with self._scoped(tenant_id) as conn:
            if origin not in ("example", "test"):
                # Ett bolag, ett prospekt (Antons krav 2026-10-08): finns bolaget
                # redan returneras det befintliga. Låset per kund gör att två
                # samtidiga körningar inte båda hinner se "finns inte".
                # ponytail: läser kundens riktiga prospekt varje gång; en
                # nyckelkolumn med unikt index när en kund har tiotusentals.
                await conn.execute("select pg_advisory_xact_lock(hashtext($1))", f"prospekt:{tenant_id}")
                for rad in await conn.fetch(
                    """select * from prospects where tenant_id = $1
                       and coalesce(origin, '') not in ('example', 'test')""",
                    tenant_id,
                ):
                    if upptagna.samma_bolag(dict(rad), company_name, extra.get("orgnr")):
                        befintlig = _avkoda_prospekt(_row(rad))
                        return omfang.dubblett_utanfor(befintlig, company_name) or {**befintlig, "fanns_redan": True}
            record = None
            if "ansvarig_anvandare" in extra:
                try:
                    async with conn.transaction():
                        record = await self._skapa_prospektrad(
                            conn, tenant_id, company_name, contact_name, contact_email, origin, extra
                        )
                except asyncpg.UndefinedColumnError:
                    # Migration 196 är inte körd: prospektet skapas utan ansvarig.
                    logger.warning("prospects.ansvarig_anvandare saknas (migration 196 är inte körd).")
                    extra.pop("ansvarig_anvandare")
            try:
                if record is None:
                    record = await self._skapa_prospektrad(
                        conn, tenant_id, company_name, contact_name, contact_email, origin, extra
                    )
            except asyncpg.UndefinedColumnError:
                # Migration 039 är inte körd i den här databasen ännu.
                #
                # Koden deployas från grenen, migrationerna körs av en människa
                # med databaslösenordet — de två landar alltså inte samtidigt.
                # Utan den här grenen slutar VARJE prospekt att gå att skapa
                # under mellantiden, inklusive de som inte har med exempelbolag
                # att göra: en ny kolumn hade tagit ner den befintliga
                # pipelinen.
                #
                # Exempelbolag kan däremot inte skapas säkert utan kolumnen —
                # utan `origin` finns ingen markering, och utan markering kan
                # send-guarden inte skilja dem från riktiga prospekt.
                if origin != "manual":
                    raise RuntimeError(
                        "Kolumnen prospects.origin saknas (migration 039 är inte körd). "
                        "Exempelbolag kan inte skapas utan den — de skulle inte gå att "
                        "skilja från riktiga prospekt i utskicksspärren."
                    ) from None
                logger.warning(
                    "prospects.origin saknas — migration 039 är inte körd. "
                    "Skapar prospektet utan ursprungsmarkering."
                )
                record = await conn.fetchrow(
                    """
                    insert into prospects (tenant_id, company_name, contact_name, contact_email)
                    values ($1, $2, $3, $4) returning *
                    """,
                    tenant_id,
                    company_name,
                    contact_name,
                    contact_email,
                )
        return _avkoda_prospekt(_row(record))

    @staticmethod
    async def _skapa_prospektrad(
        conn: asyncpg.Connection, tenant_id: str, company_name: str, contact_name: str | None,
        contact_email: str | None, origin: str, extra: dict[str, Any],
    ) -> asyncpg.Record:
        kolumner = ", ".join(extra)
        platshallare = ", ".join(f"${i}" for i in range(6, 6 + len(extra)))
        return await conn.fetchrow(
            f"""
            insert into prospects
              (tenant_id, company_name, contact_name, contact_email, origin
               {", " + kolumner if extra else ""})
            values ($1, $2, $3, $4, $5{", " + platshallare if extra else ""})
            returning *
            """,
            tenant_id,
            company_name,
            contact_name,
            contact_email,
            origin,
            *extra.values(),
        )

    async def get_prospect(self, tenant_id: str, prospect_id: str) -> dict[str, Any] | None:
        villkor, args = _omfang_prospekt("prospects", 3)
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                "select * from prospects where tenant_id = $1 and id = $2" + villkor, tenant_id, prospect_id, *args
            )
        return _avkoda_prospekt(_row(record))

    async def get_prospects(self, tenant_id: str, prospect_ids: list[str]) -> list[dict[str, Any]]:
        villkor, args = _omfang_prospekt("prospects", 3)
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                "select * from prospects where tenant_id = $1 and id = any($2::uuid[])" + villkor,
                tenant_id,
                list(prospect_ids),
                *args,
            )
        return [_avkoda_prospekt(_row(r)) for r in records]

    async def list_prospects(
        self,
        tenant_id: str,
        *,
        limit: int = 500,
        offset: int = 0,
        kolumner: Sequence[str] | None = None,
    ) -> list[dict[str, Any]]:
        urval = _prospektkolumner(kolumner)
        villkor, args = _omfang_prospekt("prospects", 4)
        async with self._scoped(tenant_id) as conn:
            # id som andra nyckel: lika created_at (en flytt skapar hundratals
            # samma sekund) får en fast ordning, annars glider sidorna.
            records = await conn.fetch(
                f"select {urval} from prospects where tenant_id = $1{villkor}"
                " order by created_at desc, id limit $2 offset $3",
                tenant_id,
                limit,
                offset,
                *args,
            )
        return [_avkoda_prospekt(_row(r)) for r in records]

    async def arkivera_prospekt(
        self, tenant_id: str, prospect_ids: list[str], *, arkivera: bool
    ) -> list[str]:
        # Omfånget i själva uppdateringen (granskningen M3): ett id utanför
        # insynen rörs inte och saknas i svaret, som ett id som inte finns.
        villkor, args = _omfang_prospekt("prospects", 4)
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                update prospects
                   set arkiverad_at = case when $3 then coalesce(arkiverad_at, now()) else null end
                 where tenant_id = $1 and id = any($2::uuid[])
                """ + villkor + """
                returning id
                """,
                tenant_id,
                list(prospect_ids),
                arkivera,
                *args,
            )
        return [str(r["id"]) for r in records]

    async def radera_prospekt(self, tenant_id: str, prospect_ids: list[str]) -> dict[str, list[str]]:
        async with self._scoped(tenant_id) as conn:
            # Kontrollen och raderingen i SAMMA transaktion (_scoped): ett
            # utskick som hinner gå mellan dem ska inte ge ett raderat lead
            # med en skickad tråd. Barnraderna följer med via on delete
            # cascade (010, 086, 107); agent_runs.prospect_id blir null (025).
            kontaktade = await conn.fetch(
                """
                select distinct t.prospect_id
                  from outreach_threads t
                  join outreach_messages m on m.thread_id = t.id
                 where t.tenant_id = $1 and t.prospect_id = any($2::uuid[])
                   and m.direction = 'outbound' and m.sent_at is not null
                """,
                tenant_id,
                list(prospect_ids),
            )
            spärrade = [str(r["prospect_id"]) for r in kontaktade]
            raderade = await conn.fetch(
                """
                delete from prospects
                 where tenant_id = $1 and id = any($2::uuid[]) and not (id = any($3::uuid[]))
                returning id
                """,
                tenant_id,
                list(prospect_ids),
                spärrade,
            )
        return {"raderade": [str(r["id"]) for r in raderade], "kontaktade": sorted(spärrade)}

    async def update_prospect(
        self,
        tenant_id: str,
        prospect_id: str,
        *,
        status: str | None = None,
        icp_fit: float | None = None,
        qualified: bool | None = None,
        disqualifiers: list[str] | None = None,
        origin: str | None = None,
        orgnr: str | None = None,
        website: str | None = None,
        contact_email: str | None = None,
        contact_name: str | None = None,
        contact_role: str | None = None,
        contact_level: str | None = None,
        contact_form_url: str | None = None,
        kontakt_kalla: str | None = None,
        kontakt_hamtad_at: Any = None,
        kontakt_profil_url: str | None = None,
        status_kalla: str = "kod",
    ) -> dict[str, Any] | None:
        # Dynamisk SET-lista: en PATCH ska kunna sätta ETT fält utan att nolla
        # de andra, och en fast update-sats hade krävt att anroparen skickar
        # allt varje gång — vilket är hur en bedömning råkar skrivas över.
        updates = {
            "status": status,
            "icp_fit": icp_fit,
            "qualified": qualified,
            "disqualifiers": disqualifiers,
            "origin": origin,
            "orgnr": orgnr,
            "website": website,
            "contact_email": contact_email,
            "contact_name": contact_name,
            "contact_role": contact_role,
            "contact_level": contact_level,
            "contact_form_url": contact_form_url,
            # Kontaktens källa (migration 203, P12): sätts bara av sources/kaspr.berika.
            "kontakt_kalla": kontakt_kalla,
            "kontakt_hamtad_at": kontakt_hamtad_at,
            "kontakt_profil_url": kontakt_profil_url,
        }
        fields = {name: value for name, value in updates.items() if value is not None}
        if not fields:
            return await self.get_prospect(tenant_id, prospect_id)

        # Kolumnnamnen kommer ur dicten ovan, aldrig ur anroparen — värdena
        # går som parametrar.
        delar = [f"{name} = ${index}" for index, name in enumerate(fields, start=3)]
        # En ny adress utan ny källa är inte källans (granskningen 2026-12-06,
        # K5): källa, tid och profil nollas i samma SET när adressen faktiskt
        # byts. SET läser radens värden FÖRE uppdateringen, så `contact_email`
        # till höger är den gamla adressen.
        kallnollning: list[str] = []
        if "contact_email" in fields and "kontakt_kalla" not in fields:
            ny_adress = f"${list(fields).index('contact_email') + 3}"
            kallnollning = [
                f"{falt} = case when contact_email is distinct from {ny_adress} then null else {falt} end"
                for falt in ("kontakt_kalla", "kontakt_hamtad_at", "kontakt_profil_url")
            ]
        try:
            record = await self._uppdatera_prospekt(
                tenant_id, prospect_id, ", ".join(delar + kallnollning), fields, status, status_kalla
            )
        except asyncpg.UndefinedColumnError:
            if not kallnollning:
                raise
            # Migration 203 är inte körd: kolumnerna finns inte, inget att nolla.
            record = await self._uppdatera_prospekt(
                tenant_id, prospect_id, ", ".join(delar), fields, status, status_kalla
            )
        return _avkoda_prospekt(_row(record))

    async def _uppdatera_prospekt(
        self,
        tenant_id: str,
        prospect_id: str,
        assignments: str,
        fields: dict[str, Any],
        status: str | None,
        status_kalla: str,
    ) -> Any:
        async with self._scoped(tenant_id) as conn:
            # Statusloggen (migration 086) i SAMMA transaktion: radlåset gör
            # att `fran` är den status uppdateringen faktiskt ersatte.
            fore = None
            if status is not None:
                fore = await conn.fetchrow(
                    "select status from prospects where tenant_id = $1 and id = $2 for update",
                    tenant_id,
                    prospect_id,
                )
            record = await conn.fetchrow(
                f"update prospects set {assignments} where tenant_id = $1 and id = $2 returning *",
                tenant_id,
                prospect_id,
                *fields.values(),
            )
            if record is not None and fore is not None and fore["status"] != status:
                await conn.execute(
                    """
                    insert into prospect_status_logg (tenant_id, prospect_id, fran, till, kalla)
                    values ($1, $2, $3, $4, $5)
                    """,
                    tenant_id,
                    prospect_id,
                    fore["status"],
                    status,
                    status_kalla,
                )
        return record

    # -- Leads Suite (migration 086) -----------------------------------------

    async def add_lead_note(self, tenant_id: str, *, prospect_id: str, text: str) -> dict[str, Any]:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                insert into lead_anteckningar (tenant_id, prospect_id, text)
                values ($1, $2, $3) returning *
                """,
                tenant_id,
                prospect_id,
                text,
            )
        return _row(record)

    async def add_lead_samtal(
        self,
        tenant_id: str,
        *,
        prospect_id: str,
        utfall: str,
        aterkom_datum: str | None,
        anteckning: str | None,
    ) -> dict[str, Any]:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                insert into lead_samtal (tenant_id, prospect_id, utfall, aterkom_datum, anteckning)
                values ($1, $2, $3, $4, $5) returning *
                """,
                tenant_id,
                prospect_id,
                utfall,
                date.fromisoformat(aterkom_datum) if aterkom_datum else None,
                anteckning,
            )
        return _row(record)

    async def list_lead_samtal(
        self, tenant_id: str, *, prospect_id: str | None = None
    ) -> list[dict[str, Any]]:
        villkor, args = _omfang_via_prospekt("prospect_id", 3)
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select * from lead_samtal
                where tenant_id = $1 and ($2::uuid is null or prospect_id = $2::uuid)
                """ + villkor + """
                order by created_at, id
                """,
                tenant_id,
                prospect_id,
                *args,
            )
        return [_row(r) for r in records]

    async def list_lead_notes(self, tenant_id: str, prospect_id: str) -> list[dict[str, Any]]:
        villkor, args = _omfang_via_prospekt("prospect_id", 3)
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select * from lead_anteckningar
                where tenant_id = $1 and prospect_id = $2
                """ + villkor + """
                order by created_at, id
                """,
                tenant_id,
                prospect_id,
                *args,
            )
        return [_row(r) for r in records]

    async def add_lead_task(
        self, tenant_id: str, *, prospect_id: str, titel: str, forfaller: str | None
    ) -> dict[str, Any]:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                insert into lead_uppgifter (tenant_id, prospect_id, titel, forfaller)
                values ($1, $2, $3, $4) returning *
                """,
                tenant_id,
                prospect_id,
                titel,
                date.fromisoformat(forfaller) if forfaller else None,
            )
        return _row(record)

    async def update_lead_task(
        self, tenant_id: str, task_id: str, *, klar: bool | None = None
    ) -> dict[str, Any] | None:
        # Utanför insynen: samma svar som en uppgift som inte finns (M2).
        villkor, args = _omfang_via_prospekt("prospect_id", 3 if klar is None else 4)
        async with self._scoped(tenant_id) as conn:
            if klar is None:
                record = await conn.fetchrow(
                    "select * from lead_uppgifter where tenant_id = $1 and id = $2" + villkor,
                    tenant_id,
                    task_id,
                    *args,
                )
            else:
                # klar_at rörs bara när klar faktiskt byter värde, så en
                # upprepad PATCH inte flyttar tidpunkten.
                record = await conn.fetchrow(
                    """
                    update lead_uppgifter
                    set klar_at = case
                          when klar = $3 then klar_at
                          when $3 then now()
                          else null
                        end,
                        klar = $3
                    where tenant_id = $1 and id = $2
                    """ + villkor + """
                    returning *
                    """,
                    tenant_id,
                    task_id,
                    klar,
                    *args,
                )
        return _row(record) if record else None

    async def list_lead_tasks(
        self, tenant_id: str, *, prospect_id: str | None = None, bara_oppna: bool = False
    ) -> list[dict[str, Any]]:
        villkor, args = _omfang_via_prospekt("prospect_id", 4)
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select * from lead_uppgifter
                where tenant_id = $1
                  and ($2::uuid is null or prospect_id = $2::uuid)
                  and (not $3 or not klar)
                """ + villkor + """
                order by forfaller asc nulls last, created_at
                """,
                tenant_id,
                prospect_id,
                bara_oppna,
                *args,
            )
        return [_row(r) for r in records]

    async def list_status_logg(
        self, tenant_id: str, *, prospect_id: str | None = None
    ) -> list[dict[str, Any]]:
        villkor, args = _omfang_via_prospekt("prospect_id", 3)
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select * from prospect_status_logg
                where tenant_id = $1 and ($2::uuid is null or prospect_id = $2::uuid)
                """ + villkor + """
                order by created_at desc, id
                """,
                tenant_id,
                prospect_id,
                *args,
            )
        return [_row(r) for r in records]

    async def list_lead_views(self, tenant_id: str) -> list[dict[str, Any]]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                "select * from lead_vyer where tenant_id = $1 order by created_at",
                tenant_id,
            )
        return [_avkoda_jsonb(_row(r), "filter") for r in records]

    async def create_lead_view(
        self, tenant_id: str, *, namn: str, filter: dict[str, Any]
    ) -> dict[str, Any]:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                "insert into lead_vyer (tenant_id, namn, filter) values ($1, $2, $3::jsonb) returning *",
                tenant_id,
                namn,
                json.dumps(filter, ensure_ascii=False),
            )
        return _avkoda_jsonb(_row(record), "filter")

    async def delete_lead_view(self, tenant_id: str, view_id: str) -> bool:
        async with self._scoped(tenant_id) as conn:
            resultat = await conn.execute(
                "delete from lead_vyer where tenant_id = $1 and id = $2",
                tenant_id,
                view_id,
            )
        return resultat.split()[-1] != "0"

    async def spara_bedomning(
        self, tenant_id: str, prospect_id: str, *, bedomning: dict[str, Any]
    ) -> dict[str, Any] | None:
        # Påfyllnadens märkning (migration 158, Antons regel 2026-11-24): ett
        # påfyllt lead behåller sin bedömning och bär flaggan och skälet
        # (pafylld, pafylld_skal står i BEDOMNINGSFALT, base.py).
        fields = {f: bedomning[f] for f in BEDOMNINGSFALT if bedomning.get(f) is not None}
        for falt in ("score_breakdown", "jev", "signaler", "webbrevision", "handelser", "handelser_utfall"):
            if falt in fields:
                fields[falt] = json.dumps(fields[falt], ensure_ascii=False)
        if not fields:
            return await self.get_prospect(tenant_id, prospect_id)
        # Kolumnnamnen kommer ur BEDOMNINGSFALT, aldrig ur anroparen.
        assignments = ", ".join(
            f"{name} = ${index}" + ("::jsonb" if name in ("score_breakdown", "jev", "signaler", "webbrevision", "handelser", "handelser_utfall") else "")
            for index, name in enumerate(fields, start=3)
        )
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                f"update prospects set {assignments} where tenant_id = $1 and id = $2 returning *",
                tenant_id,
                prospect_id,
                *fields.values(),
            )
        return _avkoda_prospekt(_row(record))

    async def create_prospect_source(
        self,
        tenant_id: str,
        *,
        prospect_id: str,
        source_url: str,
        source_type: str,
        lawful_basis: str,
    ) -> dict[str, Any]:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                insert into prospect_sources (tenant_id, prospect_id, source_url, source_type, lawful_basis)
                values ($1, $2, $3, $4, $5) returning *
                """,
                tenant_id,
                prospect_id,
                source_url,
                source_type,
                lawful_basis,
            )
        return _row(record)

    async def list_prospect_source_urls(self, tenant_id: str, prospect_id: str) -> set[str]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                "select source_url from prospect_sources where tenant_id = $1 and prospect_id = $2",
                tenant_id,
                prospect_id,
            )
        return {r["source_url"] for r in records}

    async def log_agent_run(
        self,
        tenant_id: str,
        *,
        agent_type: str,
        pack_version: str,
        skills_used: list[str],
        input_text: str,
        output_text: str,
        step_log: list[dict[str, Any]],
        tokens_in: int,
        tokens_out: int,
        latency_ms: int,
        # Default false och inte None: "vet inte" ska inte vara ett möjligt
        # tillstånd för om en körning räknas som kundvolym. Se migration 036.
        is_test: bool = False,
        # Migration 055. Se base.py:s docstring för värdemängden.
        model: str | None = None,
        prompt_lager: dict[str, str] | None = None,
        prospect_id: str | None = None,
    ) -> dict[str, Any]:
        if prompt_lager:
            # Egen anslutning och egen transaktion, FÖRE körningen: ett fel här
            # (tabellen saknas därför att migration 101 inte körts) hade annars
            # avbrutit transaktionen och tagit körningsraden med sig. Lagren
            # är visningens råvara; körningen är revisionsloggen.
            try:
                async with self.pool.acquire() as conn:
                    await conn.execute(
                        """
                        insert into prompt_lager (hash, text)
                        select * from unnest($1::text[], $2::text[])
                        on conflict (hash) do nothing
                        """,
                        list(prompt_lager.keys()),
                        list(prompt_lager.values()),
                    )
            except Exception:  # noqa: BLE001 — se kommentaren ovan
                logger.exception("Kunde inte spara promptlagren (migration 101 körd?).")
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                insert into agent_runs
                  (tenant_id, agent_type, pack_version, skills_used, input, output,
                   step_log, tokens_in, tokens_out, latency_ms, is_test, prospect_id, model)
                values ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13)
                returning *
                """,
                tenant_id,
                agent_type,
                pack_version,
                skills_used,
                input_text,
                output_text,
                json.dumps(step_log, ensure_ascii=False),
                tokens_in,
                tokens_out,
                latency_ms,
                is_test,
                prospect_id,
                model,
            )
        return _row(record)

    async def get_prompt_lager(self, hashar: list[str]) -> dict[str, str]:
        if not hashar:
            return {}
        async with self.pool.acquire() as conn:
            records = await conn.fetch(
                "select hash, text from prompt_lager where hash = any($1::text[])", list(hashar)
            )
        return {r["hash"]: r["text"] for r in records}

    async def list_agent_runs(
        self, tenant_id: str, *, agent_type: str | None = None, limit: int = 50,
        sammandrag: bool = False, prospect_id: str | None = None,
    ) -> list[dict[str, Any]]:
        # Sammandraget läser inte input/output/step_log alls (samma skäl som
        # i list_agent_runs_all): 50 hela rader var 8,5 MB som lästes ur
        # TOAST, avkodades och kodades om för en lista med mätvärden.
        kolumner = ", ".join(AGENT_RUN_SAMMANDRAG) if sammandrag else "*"
        # En körning utan lead (supportens) bär ingen insyn (granskningen M2).
        villkor, args = _omfang_via_prospekt("prospect_id", 5, valfritt=True)
        async with self._scoped(tenant_id) as conn:
            # Ett bolags körningar (prospect_id, INV-SEC-016) och användarens insyn (P11).
            records = await conn.fetch(
                f"""select {kolumner} from agent_runs
                    where tenant_id = $1 and ($2::text is null or agent_type = $2)
                      and ($4::uuid is null or prospect_id = $4::uuid)""" + villkor + """
                    order by created_at desc limit $3""",
                tenant_id,
                agent_type or None,
                limit,
                prospect_id or None,
                *args,
            )
        if sammandrag:
            return [_row(r) for r in records]
        # Samma avkodning som list_agent_runs_all och get_agent_run redan gör.
        # Saknades här, och det syntes inte på ett halvår av EN anledning: den
        # enda konsumenten — översiktens körningsräknare — frågade efter
        # `agent_type=leads`, en sträng ingen kodväg skriver, och fick alltid
        # noll rader. Så fort filtret rättades kom raderna fram, och adminytans
        # arbetsyta föll på `step_log.filter is not a function`.
        #
        # Två fel som gömde varandra: det ena gjorde det andra osynligt.
        return [_avkoda_jsonb(_row(r), "step_log", "grounding") for r in records]

    # -- Leads-jobbens liggare (INV-JOB-002, migration 059) -----------------

    async def set_leads_job_status(
        self,
        tenant_id: str,
        *,
        job_id: str,
        status: str,
        scope: str = "research",
        prospect_id: str | None = None,
        korning: dict[str, Any] | None = None,
        error: str | None = None,
        is_test: bool | None = None,
    ) -> None:
        async with self._scoped(tenant_id) as conn:
            # coalesce(excluded.x, befintligt): None rör inte kolumnen, så ett
            # rent statusbyte aldrig raderar tillståndet från steget innan
            # (migration 080, INV-JOB-003).
            await conn.execute(
                """
                insert into leads_job_ledger
                  (job_id, tenant_id, prospect_id, scope, status, korning, error, is_test)
                values ($1, $2, $3, $4, $5, $6::jsonb, $7, coalesce($8, false))
                on conflict (job_id) do update set
                  status = excluded.status,
                  -- `styrning` (paus/avbrott) ägs av set_korning_styrning:
                  -- motorns helskrivning av tillståndet får aldrig skriva över den.
                  korning = case when excluded.korning is null then leads_job_ledger.korning
                    else (excluded.korning - 'styrning')
                         || case when leads_job_ledger.korning ? 'styrning'
                              then jsonb_build_object('styrning', leads_job_ledger.korning -> 'styrning')
                              else '{}'::jsonb end
                  end,
                  error = coalesce(excluded.error, leads_job_ledger.error),
                  is_test = coalesce($8, leads_job_ledger.is_test),
                  updated_at = now(),
                  completed_at = case
                    when excluded.status in ('completed', 'failed') then now()
                    else leads_job_ledger.completed_at
                  end
                """,
                job_id,
                tenant_id,
                prospect_id,
                scope,
                status,
                json.dumps(korning, ensure_ascii=False) if korning is not None else None,
                error,
                is_test,
            )

    #: Dagstakets förbrukning (app/leads/dagstak.py, migration 171).
    _IRIS_BESTALLT_SQL = """
        select coalesce(sum(bestallt), 0)
          from leads_job_ledger
         where tenant_id = $1 and scope in ('batch', 'uppfoljning') and not is_test
           and status <> 'failed' and bestallt is not null and created_at >= $2
    """

    #: Liggarens markörrader (base.ledger_reservera): en färdig rad om ingen
    #: finns, eller om den som finns är släppt ('failed'). Kundens rad får
    #: aldrig tas över av en annan kund med samma id.
    _RESERVERA_SQL = """
        insert into leads_job_ledger
          (job_id, tenant_id, prospect_id, scope, status, bestallt, completed_at)
        values ($1, $2, $3, $4, 'completed', $5, now())
        on conflict (job_id) do update set
          status = 'completed', bestallt = excluded.bestallt, prospect_id = excluded.prospect_id,
          created_at = now(), updated_at = now(), completed_at = now()
        where leads_job_ledger.status = 'failed' and leads_job_ledger.tenant_id = excluded.tenant_id
        returning job_id
    """
    _AUTOPILOT_IDAG_SQL = """
        select (select bestallt from leads_job_ledger
                 where tenant_id = $1 and scope = 'autopilot' and status <> 'failed' and created_at >= $2
                 order by created_at desc limit 1) as korning,
               (select coalesce(sum(bestallt), 0) from leads_job_ledger
                 where tenant_id = $1 and scope = 'uppfoljning' and status <> 'failed'
                   and bestallt is not null and created_at >= $2) as uppfoljningar
    """

    async def ledger_reservera(
        self,
        tenant_id: str,
        *,
        job_id: str,
        scope: str,
        prospect_id: str | None = None,
        bestallt: int | None = None,
    ) -> bool:
        try:
            async with self._scoped(tenant_id) as conn:
                return bool(await conn.fetchval(self._RESERVERA_SQL, job_id, tenant_id, prospect_id, scope, bestallt))
        except asyncpg.exceptions.InsufficientPrivilegeError:
            # Raden med det id:t är en annan kunds: radskyddet fäller uppdateringen
            # i stället för att hoppa över den. Den är inte vår att ta.
            return False

    async def ledger_slapp(self, tenant_id: str, job_id: str) -> None:
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                "update leads_job_ledger set status = 'failed', updated_at = now()"
                " where job_id = $1 and tenant_id = $2",
                job_id,
                tenant_id,
            )

    async def autopilot_idag(self, tenant_id: str, *, sedan: datetime) -> dict[str, Any]:
        async with self._scoped(tenant_id) as conn:
            rad = await conn.fetchrow(self._AUTOPILOT_IDAG_SQL, tenant_id, sedan)
        return {
            "korning": None if rad is None or rad["korning"] is None else int(rad["korning"]),
            "uppfoljningar": int((rad["uppfoljningar"] if rad else 0) or 0),
        }

    async def boka_uppfoljning(
        self,
        tenant_id: str,
        *,
        job_id: str,
        prospect_id: str | None,
        tak: int | None,
        dagsmal: int | None,
        sedan: datetime,
        dagsmal_sedan: datetime | None = None,
    ) -> dict[str, Any]:
        async with self._scoped(tenant_id) as conn:
            # Samma lås som boka_iris_korning: körningarna och uppföljningarna
            # räknas mot samma tak och får inte räkna förbi varandra.
            await conn.execute(
                "select pg_advisory_xact_lock(hashtext($1))", f"leads_dagstak:{tenant_id}"
            )
            status = await conn.fetchval(
                "select status from leads_job_ledger where job_id = $1 and tenant_id = $2", job_id, tenant_id
            )
            if status is not None and status != "failed":
                return {"bokad": True, "skal": None}
            if tak is not None:
                forbrukat = int(await conn.fetchval(self._IRIS_BESTALLT_SQL, tenant_id, sedan) or 0)
                if forbrukat + 1 > tak:
                    return {"bokad": False, "skal": "dagstak"}
            if dagsmal is not None:
                idag = await conn.fetchrow(self._AUTOPILOT_IDAG_SQL, tenant_id, dagsmal_sedan or sedan)
                if int(idag["korning"] or 0) + int(idag["uppfoljningar"] or 0) + 1 > dagsmal:
                    return {"bokad": False, "skal": "dagsmal"}
            fick = await conn.fetchval(self._RESERVERA_SQL, job_id, tenant_id, prospect_id, "uppfoljning", 1)
            return {"bokad": bool(fick), "skal": None}

    async def autopilot_period(self, tenant_id: str, *, sedan: datetime) -> dict[str, Any]:
        async with self._scoped(tenant_id) as conn:
            rad = await conn.fetchrow(
                """
                select coalesce(sum(bestallt) filter (where scope = 'autopilot'), 0) as korningar,
                       coalesce(sum(bestallt) filter (where scope = 'uppfoljning'), 0) as uppfoljningar
                  from leads_job_ledger
                 where tenant_id = $1 and scope in ('autopilot', 'uppfoljning')
                   and status <> 'failed' and bestallt is not null and created_at >= $2
                """,
                tenant_id,
                sedan,
            )
        return {"korningar": int(rad["korningar"] or 0), "uppfoljningar": int(rad["uppfoljningar"] or 0)}

    async def manuellt_uppfoljda(self, tenant_id: str) -> set[str]:
        async with self._scoped(tenant_id) as conn:
            rader = await conn.fetch(
                "select job_id from leads_job_ledger"
                " where tenant_id = $1 and scope = 'uppfoljning_manuell' and status <> 'failed'",
                tenant_id,
            )
        return {str(r["job_id"]).split(":", 1)[1] for r in rader if ":" in str(r["job_id"])}

    async def antal_godkanda_utkast(self, tenant_id: str) -> int:
        async with self._scoped(tenant_id) as conn:
            return int(
                await conn.fetchval(
                    "select count(*) from send_queue"
                    " where tenant_id = $1 and (status = 'sent' or gate_checks ->> 'approved_by' = 'human')",
                    tenant_id,
                )
                or 0
            )

    async def summa_iris_bestallt(self, tenant_id: str, *, sedan: datetime) -> int:
        async with self._scoped(tenant_id) as conn:
            return int(await conn.fetchval(self._IRIS_BESTALLT_SQL, tenant_id, sedan) or 0)

    async def boka_iris_korning(
        self,
        tenant_id: str,
        *,
        job_id: str,
        bestallt: int,
        is_test: bool,
        tak: int | None,
        sedan: datetime,
    ) -> dict[str, Any]:
        async with self._scoped(tenant_id) as conn:
            # Låset gäller transaktionen ut: nästa start för samma kund räknar
            # först när den här raden är skriven (eller avvisningen klar).
            await conn.execute(
                "select pg_advisory_xact_lock(hashtext($1))", f"leads_dagstak:{tenant_id}"
            )
            forbrukat = int(await conn.fetchval(self._IRIS_BESTALLT_SQL, tenant_id, sedan) or 0)
            if tak is not None and not is_test and forbrukat + bestallt > tak:
                return {"bokad": False, "forbrukat": forbrukat}
            await conn.execute(
                """
                insert into leads_job_ledger (job_id, tenant_id, scope, status, is_test, bestallt)
                values ($1, $2, 'batch', 'queued', $3, $4)
                on conflict (job_id) do update set
                  status = 'queued', is_test = excluded.is_test, bestallt = excluded.bestallt,
                  updated_at = now()
                """,
                job_id,
                tenant_id,
                bool(is_test),
                int(bestallt),
            )
            return {"bokad": True, "forbrukat": forbrukat}

    async def get_leads_job_status(self, tenant_id: str, job_id: str) -> str | None:
        villkor, args = _omfang_korning(3)
        async with self._scoped(tenant_id) as conn:
            return await conn.fetchval(
                "select status from leads_job_ledger where job_id = $1 and tenant_id = $2" + villkor,
                job_id,
                tenant_id,
                *args,
            )

    _KORNING_SQL = """
        select job_id, status, scope, is_test, created_at, updated_at, completed_at,
               error, korning
          from leads_job_ledger
         where tenant_id = $1 and scope in ('batch', 'lista')
    """
    #: Samma rad utan motorns arbetsminne (api/leads.py:_ARBETSMINNE), bortskuret
    #: i Postgres så att det aldrig lämnar databasen. En körning på 200 (main
    #: 2026-11-07) bar flera MB kandidater, listspår och utslag; listan,
    #: städaren och autopiloten avkodade det för varje körning i händelseloopen
    #: och API:t slutade svara ("Assistenten har svårt att nå sin motor").
    _KORNING_SQL_LATT = """
        select job_id, status, scope, is_test, created_at, updated_at, completed_at,
               error,
               korning - 'kandidater' - 'webbpool' - 'listspar' - 'utslag' - 'rapporterade' as korning
          from leads_job_ledger
         where tenant_id = $1 and scope in ('batch', 'lista')
    """
    #: Körningslistans form (app/leads/listvy.py:korning_sammandrag): som den
    #: lätta raden, men trattens och barnjobbens listor ersatta av sina antal.
    #: De var 98 % av listans 2,8 MB för 100 körningar (development 2026-11-15)
    #: och visas bara i den utfällda raden, som hämtar körningen för sig.
    _KORNING_SQL_SAMMANDRAG = """
        select job_id, status, scope, is_test, created_at, updated_at, completed_at,
               error,
               korning - 'kandidater' - 'webbpool' - 'listspar' - 'utslag' - 'rapporterade'
                       - 'tratt' - 'jobs'
                 || jsonb_build_object(
                      'tratt_antal', case when jsonb_typeof(korning -> 'tratt') = 'array'
                                          then jsonb_array_length(korning -> 'tratt') else 0 end,
                      'jobs_antal', case when jsonb_typeof(korning -> 'jobs') = 'array'
                                         then jsonb_array_length(korning -> 'jobs') else 0 end
                    ) as korning
          from leads_job_ledger
         where tenant_id = $1 and scope in ('batch', 'lista')
    """

    async def list_prospekt_i_research(self, tenant_id: str) -> set[str]:
        villkor, args = _omfang_via_prospekt("leads_job_ledger.prospect_id", 2)
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select distinct prospect_id from leads_job_ledger
                 where tenant_id = $1 and prospect_id is not null
                   and status in ('queued', 'processing')
                   and scope in ('research', 'research_and_draft')
                """ + villkor,
                tenant_id,
                *args,
            )
        return {str(r["prospect_id"]) for r in records}

    async def utkastjobb_lage(self, tenant_id: str) -> dict[str, dict[str, Any]]:
        villkor, args = _omfang_via_prospekt("leads_job_ledger.prospect_id", 2)
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select distinct on (prospect_id) prospect_id, status, error
                  from leads_job_ledger
                 where tenant_id = $1 and prospect_id is not null and scope = 'utkast'
                """ + villkor + " order by prospect_id, created_at desc",
                tenant_id,
                *args,
            )
        return {str(r["prospect_id"]): {"status": r["status"], "error": r["error"]} for r in records}

    async def list_leads_korningar(
        self,
        tenant_id: str,
        *,
        limit: int = 20,
        arbetsminne: bool = False,
        status: str | None = None,
        utom: str | None = None,
        sammandrag: bool = False,
        produkt_id: str | None = None,
    ) -> list[dict[str, Any]]:
        sql = (
            self._KORNING_SQL
            if arbetsminne
            else self._KORNING_SQL_SAMMANDRAG
            if sammandrag
            else self._KORNING_SQL_LATT
        )
        villkor, args = _omfang_korning(6)
        sql += (
            " and ($3::text is null or status = $3) and ($4::text is null or job_id <> $4)"
            " and ($5::text is null or korning ->> 'produkt_id' = $5)"
        ) + villkor
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                sql + " order by created_at desc limit $2", tenant_id, limit, status, utom, produkt_id, *args
            )
        return [_avkoda_jsonb(_row(r), "korning") for r in records]

    #: Dubblettskyddets fråga (base.list_andra_korningars_bolag): bara namn och
    #: org.nr lämnar databasen, inte de andra körningarnas hela arbetsminne.
    #: `_SANT` är Pythons sanningsvärde för ett jsonb-fält (klar, vilande).
    _SANT = (
        "coalesce(korning -> '{f}', 'null'::jsonb) not in "
        "('null'::jsonb, 'false'::jsonb, '0'::jsonb, '\"\"'::jsonb, '[]'::jsonb, '{{}}'::jsonb)"
    )
    _ANDRA_KORNINGARS_BOLAG_SQL = """
        with rad as (
          select job_id, created_at, korning, {vilande} as vilande
            from leads_job_ledger
           where tenant_id = $1 and scope in ('batch', 'lista') and status = 'processing'
             and job_id <> $2
           order by created_at desc
           limit $3
        )
        select job_id, vilande,
               coalesce((select jsonb_agg(jsonb_build_object('company_name', e -> 'company_name',
                                                             'orgnr', e -> 'orgnr'))
                           from jsonb_array_elements(case when jsonb_typeof(korning -> 'kandidater') = 'array'
                                                          then korning -> 'kandidater' else '[]'::jsonb end) e
                          where jsonb_typeof(e) = 'object'), '[]'::jsonb) as kandidater,
               coalesce((select jsonb_agg(jsonb_build_object('company_name', e -> 'company_name',
                                                             'orgnr', e -> 'orgnr'))
                           from jsonb_array_elements(case when not vilande and jsonb_typeof(korning -> 'listspar') = 'array'
                                                          then korning -> 'listspar' else '[]'::jsonb end) e
                          where jsonb_typeof(e) = 'object'), '[]'::jsonb) as listspar,
               coalesce((select jsonb_agg(e -> 'namn')
                           from jsonb_array_elements(case when not vilande and jsonb_typeof(korning -> 'tratt') = 'array'
                                                          then korning -> 'tratt' else '[]'::jsonb end) e
                          where jsonb_typeof(e) = 'object'), '[]'::jsonb) as tratt
          from rad
         where korning is not null and korning <> '{{}}'::jsonb and not {klar}
         order by created_at desc
    """.format(vilande=_SANT.format(f="vilande"), klar=_SANT.format(f="klar"))

    async def list_andra_korningars_bolag(
        self, tenant_id: str, *, utom: str, limit: int = 20
    ) -> list[dict[str, Any]]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(self._ANDRA_KORNINGARS_BOLAG_SQL, tenant_id, utom, limit)
        return [_avkoda_jsonb(_row(r), "kandidater", "listspar", "tratt") for r in records]

    async def get_sidcache(self, tenant_id: str, url: str) -> dict[str, Any] | None:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                "select innehall, fel, hamtad_at from leads_sidcache where tenant_id = $1 and url = $2",
                tenant_id, url,
            )
        return _row(record) if record else None

    async def put_sidcache(self, tenant_id: str, url: str, *, innehall: str | None, fel: str | None) -> None:
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                """
                insert into leads_sidcache (tenant_id, url, innehall, fel, hamtad_at)
                values ($1, $2, $3, $4, now())
                on conflict (tenant_id, url) do update
                  set innehall = excluded.innehall, fel = excluded.fel, hamtad_at = now()
                """,
                tenant_id, url, innehall, (fel or "")[:500] or None,
            )

    async def ta_sidcacheplats(self, tenant_id: str, url: str, *, tak: int) -> bool:
        if tak < 1:
            return False
        # Ett uttryck: insert eller ökning, och ökningen bara under taket. Raden låses av
        # on conflict, så två samtidiga anrop kan aldrig båda ta den sista platsen.
        async with self._scoped(tenant_id) as conn:
            return await conn.fetchval(
                """
                insert into leads_sidcache (tenant_id, url, innehall, fel, hamtad_at)
                values ($1, $2, '1', null, now())
                on conflict (tenant_id, url) do update
                  set innehall = ((case when leads_sidcache.innehall ~ '^[0-9]+$'
                                        then leads_sidcache.innehall::int else 0 end) + 1)::text,
                      fel = null, hamtad_at = now()
                  where (case when leads_sidcache.innehall ~ '^[0-9]+$'
                              then leads_sidcache.innehall::int else 0 end) < $3
                returning innehall
                """,
                tenant_id, url, tak,
            ) is not None

    async def slapp_sidcacheplats(self, tenant_id: str, url: str) -> None:
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                """
                update leads_sidcache
                   set innehall = greatest(0, (case when innehall ~ '^[0-9]+$' then innehall::int else 0 end) - 1)::text
                 where tenant_id = $1 and url = $2
                """,
                tenant_id, url,
            )

    async def set_korning_styrning(self, tenant_id: str, job_id: str, styrning: str | None) -> bool:
        async with self._scoped(tenant_id) as conn:
            # coalesce: to_jsonb(null) är SQL-null, och jsonb_set med null nollar hela tillståndet.
            return bool(await conn.fetchval(
                """
                update leads_job_ledger
                   set korning = jsonb_set(korning, '{styrning}', coalesce(to_jsonb($3::text), 'null'::jsonb)),
                       updated_at = now()
                 where job_id = $1 and tenant_id = $2 and scope = 'batch' and status = 'processing'
                   and korning is not null and not coalesce((korning ->> 'klar')::boolean, false)
                returning true
                """,
                job_id, tenant_id, styrning,
            ))

    async def get_leads_korning(
        self, tenant_id: str, job_id: str, *, arbetsminne: bool = True
    ) -> dict[str, Any] | None:
        sql = self._KORNING_SQL if arbetsminne else self._KORNING_SQL_LATT
        villkor, args = _omfang_korning(3)
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(sql + " and job_id = $2" + villkor, tenant_id, job_id, *args)
        return _avkoda_jsonb(_row(record), "korning")

    async def get_korning_styrning(self, tenant_id: str, job_id: str) -> str | None:
        villkor, args = _omfang_korning(3)
        async with self._scoped(tenant_id) as conn:
            return await conn.fetchval(
                "select korning ->> 'styrning' from leads_job_ledger"
                " where tenant_id = $1 and job_id = $2 and scope in ('batch', 'lista')" + villkor,
                tenant_id, job_id, *args,
            )

    # -- Leadslistor (tillägget 'leadlists', migration 060) -----------------

    async def create_lead_list(
        self,
        tenant_id: str,
        *,
        titel: str,
        icp: dict[str, Any],
        antal: int,
        is_test: bool = False,
        kalla: str = "sok",
        kallistor: list[str] | None = None,
        kontaktfilter: str | None = None,
        importinfo: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        # importinfo (152) skrivs bara när den finns: varje annan lista byggs
        # då som förut, även i en miljö där migrationen inte körts än.
        med_kvitto = importinfo is not None
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                f"""
                insert into lead_lists (tenant_id, titel, icp, antal, is_test, kalla, kallistor, kontaktfilter
                                        {", importinfo" if med_kvitto else ""})
                values ($1, $2, $3, $4, $5, $6, $7::uuid[], $8{", $9::jsonb" if med_kvitto else ""})
                returning *
                """,
                tenant_id,
                titel,
                json.dumps(icp, ensure_ascii=False),
                antal,
                is_test,
                kalla,
                kallistor,
                kontaktfilter,
                *([json.dumps(importinfo, ensure_ascii=False, default=str)] if med_kvitto else []),
            )
        rad = _avkoda_jsonb(_row(record), "icp", "importinfo")
        # asyncpg ger uuid[] som en lista av UUID-objekt; API:t talar strängar.
        if rad.get("kallistor"):
            rad["kallistor"] = [str(x) for x in rad["kallistor"]]
        return rad

    async def set_lead_list_status(
        self, tenant_id: str, list_id: str, *, status: str, felorsak: str | None = None
    ) -> None:
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                """
                update lead_lists set
                  status = $3,
                  felorsak = $4,
                  completed_at = case when $3 in ('klar', 'fel') then now() else completed_at end
                where id = $2 and tenant_id = $1
                """,
                tenant_id,
                list_id,
                status,
                felorsak,
            )

    async def list_lead_lists(self, tenant_id: str, *, limit: int = 50) -> list[dict[str, Any]]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select l.*, count(i.id)::int as item_count
                from lead_lists l
                left join lead_list_items i on i.list_id = l.id and coalesce(i.signal, '') <> 'flyttad'
                where l.tenant_id = $1
                group by l.id
                order by l.created_at desc
                limit $2
                """,
                tenant_id,
                limit,
            )
        return [_avkoda_jsonb(_row(r), "icp", "importinfo") for r in records]

    async def saljlista_fyll_pa(self, tenant_id: str, rader: list[dict[str, Any]]) -> int:
        """Via 105:ans security definer-funktion: säljlistan ägs av webben
        (RLS för snajp_web) och funktionen är motorns enda väg in."""
        if not rader:
            return 0
        async with self._scoped(tenant_id) as conn:
            varde = await conn.fetchval(
                "select public.saljlista_fyll_pa($1::uuid, $2::jsonb)",
                tenant_id,
                json.dumps(rader, ensure_ascii=False),
            )
        return int(varde or 0)

    async def get_lead_list(self, tenant_id: str, list_id: str) -> dict[str, Any] | None:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                "select * from lead_lists where id = $2 and tenant_id = $1",
                tenant_id,
                list_id,
            )
        return _avkoda_jsonb(_row(record), "icp", "processering", "importinfo") if record else None

    async def satt_importinfo(self, tenant_id: str, list_id: str, importinfo: dict[str, Any] | None) -> None:
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                "update lead_lists set importinfo = $3::jsonb where tenant_id = $1 and id = $2",
                tenant_id, list_id,
                json.dumps(importinfo, ensure_ascii=False, default=str) if importinfo is not None else None,
            )

    async def satt_listprocessering(self, tenant_id: str, list_id: str, processering: dict[str, Any] | None) -> None:
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                "update lead_lists set processering = $3::jsonb where tenant_id = $1 and id = $2",
                tenant_id, list_id,
                json.dumps(processering, ensure_ascii=False, default=str) if processering is not None else None,
            )

    async def listkopplade_prospekt(self, tenant_id: str) -> set[str]:
        villkor, args = _omfang_via_prospekt("prospect_id", 2)
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                "select distinct prospect_id from lead_list_items where tenant_id = $1 and prospect_id is not null"
                + villkor,
                tenant_id,
                *args,
            )
        return {str(r["prospect_id"]) for r in records}

    async def add_lead_list_item(
        self, tenant_id: str, *, list_id: str, **falt: Any
    ) -> dict[str, Any]:
        # Importens kolumner (152) skrivs bara när de har ett värde: varje
        # annat listbygge skriver som förut, även före migrationen.
        importkolumner: list[tuple[str, str, Any]] = []
        if falt.get("avtalsslut"):
            importkolumner.append(("avtalsslut", "::date", date.fromisoformat(str(falt["avtalsslut"])[:10])))
        if falt.get("extra") is not None:
            importkolumner.append(("extra", "::jsonb", json.dumps(falt["extra"], ensure_ascii=False)))
        if falt.get("kontaktspar") is not None:
            # Efterkontrollens spår (migration 190), bara när raden bär ett.
            importkolumner.append(("kontaktspar", "::jsonb", _spar_json(falt["kontaktspar"])))
            importkolumner.append(("efterkontroll_at", "::timestamptz", datetime.now(timezone.utc)))
        kolumner = "".join(f", {k}" for k, _, _ in importkolumner)
        platser = "".join(f", ${i}{typ}" for i, (_, typ, _) in enumerate(importkolumner, start=21))
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                f"""
                insert into lead_list_items
                  (list_id, tenant_id, item_typ, company_name, website, ort,
                   contact_name, contact_role, contact_email, contact_level,
                   source_name, source_url, signal, signal_detalj,
                   contact_phone, orgnr, lan, postnr, webbniva, webbrevision{kolumner})
                values ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16,
                        $17, $18, $19, $20::jsonb{platser})
                returning *
                """,
                list_id,
                tenant_id,
                falt.get("item_typ") or "bolag",
                falt.get("company_name") or "",
                falt.get("website"),
                falt.get("ort"),
                falt.get("contact_name"),
                falt.get("contact_role"),
                falt.get("contact_email"),
                falt.get("contact_level"),
                falt.get("source_name"),
                falt.get("source_url"),
                falt.get("signal"),
                falt.get("signal_detalj"),
                falt.get("contact_phone"),
                falt.get("orgnr"),
                falt.get("lan"),
                falt.get("postnr"),
                falt.get("webbniva"),
                json.dumps(falt["webbrevision"]) if falt.get("webbrevision") is not None else None,
                *(v for _, _, v in importkolumner),
            )
        return _avkoda_jsonb(_row(record), "webbrevision", "extra", "kontaktspar")

    async def list_lead_list_items(
        self, tenant_id: str, list_id: str, *, med_flyttade: bool = False
    ) -> list[dict[str, Any]]:
        # En listrad med ett lead följer leadets insyn; en rad utan lead är
        # listans egen (granskningen M2).
        villkor, args = _omfang_via_prospekt("prospect_id", 4, valfritt=True)
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """select * from lead_list_items
                   where list_id = $2 and tenant_id = $1
                     and ($3 or coalesce(signal, '') <> 'flyttad')""" + villkor + """
                   order by created_at""",
                tenant_id,
                list_id,
                med_flyttade,
                *args,
            )
        return [_avkoda_jsonb(_row(r), "utkast", "webbrevision", "kallor", "extra", "kontaktspar") for r in records]

    async def uppdatera_listrad(self, tenant_id: str, item_id: str, falt: dict[str, Any]) -> None:
        from .base import LISTRAD_JSONB, LISTRAD_UPPDATERBARA

        valda = {
            k: (json.dumps(v, ensure_ascii=False, default=str) if k in LISTRAD_JSONB and v is not None else v)
            for k, v in falt.items() if k in LISTRAD_UPPDATERBARA
        }
        if not valda:
            return
        satt = ", ".join(
            f"{k} = ${i}" + ("::jsonb" if k in LISTRAD_JSONB else "") for i, k in enumerate(valda, start=3)
        )
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                f"update lead_list_items set {satt} where tenant_id = $1 and id = $2",
                tenant_id,
                item_id,
                *valda.values(),
            )

    # -- Efterkontrollen (P8, migration 190) ------------------------------------

    async def spara_kontaktspar(
        self,
        tenant_id: str,
        *,
        prospect_id: str | None = None,
        item_id: str | None = None,
        spar: dict[str, Any],
        falt: dict[str, Any] | None = None,
        kontrollerad: datetime | None = None,
    ) -> None:
        if (prospect_id is None) == (item_id is None):
            raise ValueError("Ange exakt ett av prospect_id och item_id.")
        tabell = "prospects" if prospect_id else "lead_list_items"
        rad_id = prospect_id or item_id
        try:
            uuid.UUID(str(rad_id))
        except ValueError:
            return
        valda = {
            f: _utan_nul(str(v)).strip()
            for f, v in (falt or {}).items()
            if f in _EFTERKONTROLL_FALT and v not in (None, "") and _utan_nul(str(v)).strip()
        }
        # Kontaktfälten fyller bara ett tomt fält (granskningen 2026-12-05):
        # ringprospektets nummer skrivs aldrig över av svepet.
        satt = "".join(
            f", {f} = ${i}" if f == "website" else f", {f} = coalesce(nullif(btrim({f}), ''), ${i})"
            for i, f in enumerate(valda, start=5)
        )
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                f"""update {tabell} set kontaktspar = $3::jsonb,
                       efterkontroll_at = coalesce($4::timestamptz, now()){satt}
                     where tenant_id = $1 and id = $2::uuid""",
                tenant_id,
                str(rad_id),
                _spar_json(spar),
                kontrollerad,
                *valda.values(),
            )

    async def efterkontroll_urval(
        self, tenant_id: str, *, aldre_an: datetime, skapad_efter: datetime, limit: int,
        max_dagliga: int = 2,
    ) -> list[dict[str, Any]]:
        if limit <= 0:
            return []
        # Rader som är aldrig kontrollerade, eller vars spår ber om ett nytt
        # försök och som det dagliga svepet skrivit färre än max_dagliga
        # gånger; skapade inom fönstret (INV-DATA-005); aldrig en enskild
        # firma (orgnr med månadssiffrorna 01-12, som forfilter.ar_enskild_firma).
        villkor = """
                     and {t}.created_at >= $5
                     and ({t}.kontaktspar is null
                          or (({t}.kontaktspar ->> 'omprova') = 'true'
                              and coalesce(({t}.kontaktspar ->> 'dagliga')::int, 0) < $6))
                     and not coalesce(
                           length(regexp_replace(coalesce({t}.orgnr, ''), '[^0-9]', '', 'g')) >= 10
                           and substr(right(regexp_replace({t}.orgnr, '[^0-9]', '', 'g'), 10), 3, 2)
                               between '01' and '12', false)"""
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                f"""
                select * from (
                  select 'prospekt'::text as typ, p.id, p.company_name, p.orgnr, p.ort, p.postnr,
                         p.website, p.contact_email, p.contact_phone, p.contact_name, p.contact_role,
                         p.kontaktspar, p.efterkontroll_at, p.created_at
                    from prospects p
                   where p.tenant_id = $1 and p.origin = 'ring' and p.arkiverad_at is null
                     and coalesce(p.status, 'new') <> all($4::text[])
                     and (p.efterkontroll_at is null or p.efterkontroll_at < $2){villkor.format(t="p")}
                  union all
                  select 'listrad'::text, i.id, i.company_name, i.orgnr, i.ort, i.postnr,
                         i.website, i.contact_email, i.contact_phone, i.contact_name, i.contact_role,
                         i.kontaktspar, i.efterkontroll_at, i.created_at
                    from lead_list_items i
                    join lead_lists l on l.id = i.list_id and l.tenant_id = i.tenant_id
                   where i.tenant_id = $1 and i.signal in ('listspar', 'ring')
                     and not coalesce(l.is_test, false)
                     and coalesce(i.signal_detalj, '') not ilike '%enskild%'
                     and (i.efterkontroll_at is null or i.efterkontroll_at < $2){villkor.format(t="i")}
                ) urval
                order by efterkontroll_at nulls first, created_at, id
                limit $3
                """,
                tenant_id,
                aldre_an,
                limit,
                list(_KLARA_STATUSAR),
                skapad_efter,
                max_dagliga,
            )
        return [{**_avkoda_jsonb(_row(r), "kontaktspar"), "id": str(r["id"])} for r in records]

    async def byt_prospekt_ursprung(
        self, tenant_id: str, prospect_id: str, *, fran: str, till: str
    ) -> dict[str, Any] | None:
        try:
            uuid.UUID(str(prospect_id))
        except ValueError:
            return None
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """update prospects set origin = $4
                    where tenant_id = $1 and id = $2::uuid and origin = $3
                returning *""",
                tenant_id,
                str(prospect_id),
                fran,
                till,
            )
        return _avkoda_prospekt(_row(record)) if record is not None else None

    async def efterkontroll_antal_sedan(self, tenant_id: str, sedan: datetime) -> int:
        async with self._scoped(tenant_id) as conn:
            antal = await conn.fetchval(
                """
                select (select count(*) from prospects
                         where tenant_id = $1 and efterkontroll_at >= $2 and kontaktspar ->> 'nar' = 'dagligt')
                     + (select count(*) from lead_list_items
                         where tenant_id = $1 and efterkontroll_at >= $2 and kontaktspar ->> 'nar' = 'dagligt')
                """,
                tenant_id,
                sedan,
            )
        return int(antal or 0)

    async def markera_listrad_flyttad(self, tenant_id: str, item_id: str, *, signal_detalj: str) -> None:
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                """update lead_list_items set signal = 'flyttad', signal_detalj = $3
                   where tenant_id = $1 and id = $2""",
                tenant_id,
                item_id,
                signal_detalj,
            )

    async def spara_listutkast(
        self, tenant_id: str, item_id: str, utkast: dict[str, Any] | None
    ) -> None:
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                "update lead_list_items set utkast = $3::jsonb where tenant_id = $1 and id = $2",
                tenant_id,
                item_id,
                json.dumps(utkast, ensure_ascii=False) if utkast is not None else None,
            )

    # -- Skyddad uteslutningslista (migration 200) --------------------------
    #
    # Läsningarna tål att tabellerna saknas: upptagna.hamta läser dem före
    # varje skrivning i en körning, och koden får ligga före migrationen.

    async def uteslutningssalt(self, tenant_id: str, *, skapa: bool = False) -> str | None:
        try:
            async with self._scoped(tenant_id) as conn:
                salt = await conn.fetchval("select salt from uteslutning_salt where tenant_id = $1", tenant_id)
                if salt or not skapa:
                    return salt
                # Två samtidiga första läsningar: den som kommer sist får den förstas salt.
                await conn.execute(
                    "insert into uteslutning_salt (tenant_id, salt) values ($1, $2) on conflict (tenant_id) do nothing",
                    tenant_id,
                    secrets.token_hex(32),
                )
                return await conn.fetchval("select salt from uteslutning_salt where tenant_id = $1", tenant_id)
        except asyncpg.UndefinedTableError:
            return None

    async def skapa_skyddad_lista(self, tenant_id: str, *, titel: str) -> dict[str, Any]:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """insert into lead_lists (tenant_id, titel, icp, antal, kalla, skyddad, status, completed_at)
                   values ($1, $2, '{}', 1, 'crm', true, 'klar', now())
                   returning *""",
                tenant_id,
                titel,
            )
        return _avkoda_jsonb(_row(record), "icp", "importinfo")

    async def lagg_uteslutningssummor(self, tenant_id: str, list_id: str, rader: list[list[str]]) -> int:
        lagda = 0
        async with self._scoped(tenant_id) as conn:
            for summor in rader:
                # Samma bolag två gånger i SAMMA lista blir en rad: en befintlig rad
                # som redan bär varje summa. Mellan listor dedupliceras inget, så att
                # en ny version av listan bär hela kundbasen när den gamla raderas.
                status = await conn.execute(
                    """insert into uteslutning_summor (tenant_id, list_id, summor)
                       select $1::uuid, $2::uuid, $3::text[]
                        where not exists (select 1 from uteslutning_summor s
                                           where s.tenant_id = $1::uuid and s.list_id = $2::uuid
                                             and s.summor @> $3::text[])""",
                    tenant_id,
                    list_id,
                    summor,
                )
                lagda += int(str(status).rsplit(" ", 1)[-1] or 0)
        return lagda

    async def lista_uteslutningssummor(self, tenant_id: str) -> list[str]:
        try:
            async with self._scoped(tenant_id) as conn:
                records = await conn.fetch(
                    "select unnest(summor) as summa from uteslutning_summor where tenant_id = $1", tenant_id
                )
        except asyncpg.UndefinedTableError:
            return []
        return [r["summa"] for r in records]

    async def rakna_uteslutningssummor(self, tenant_id: str) -> dict[str, int]:
        try:
            async with self._scoped(tenant_id) as conn:
                records = await conn.fetch(
                    "select list_id, count(*)::int as antal from uteslutning_summor where tenant_id = $1 group by list_id",
                    tenant_id,
                )
        except asyncpg.UndefinedTableError:
            return {}
        return {str(r["list_id"]): r["antal"] for r in records}

    async def finns_uteslutningssumma(self, tenant_id: str, summor: list[str]) -> bool:
        try:
            async with self._scoped(tenant_id) as conn:
                return bool(await conn.fetchval(
                    "select exists (select 1 from uteslutning_summor where tenant_id = $1 and summor && $2::text[])",
                    tenant_id,
                    summor,
                ))
        except asyncpg.UndefinedTableError:
            return False

    async def lista_kundlistans_bolag(self, tenant_id: str) -> list[dict[str, Any]]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """select i.company_name, i.orgnr, 'crm' as kalla, i.list_id, i.website, i.contact_email
                     from lead_list_items i join lead_lists l on l.id = i.list_id
                    where i.tenant_id = $1 and l.kalla = 'crm'""",
                tenant_id,
            )
        return [_row(r) for r in records]

    async def lista_upptagna_bolag(self, tenant_id: str) -> list[dict[str, Any]]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                # Webbplats och mejl följer bara med för kundlistans rader: domänen
                # utesluter för kundens kunder, aldrig för leads (upptagna.py, P10).
                """select company_name, orgnr, 'lead' as kalla, null::uuid as list_id,
                          null::text as website, null::text as contact_email
                     from prospects where tenant_id = $1
                   union
                   select i.company_name, i.orgnr,
                          case when l.kalla = 'crm' then 'crm' else 'lead' end, i.list_id,
                          case when l.kalla = 'crm' then i.website end,
                          case when l.kalla = 'crm' then i.contact_email end
                     from lead_list_items i join lead_lists l on l.id = i.list_id
                    where i.tenant_id = $1""",
                tenant_id,
            )
        # Kundens CRM (migration 160): varje levande bolag där är upptaget.
        # Egen läsning som tål att tabellen saknas, så att koden får ligga
        # före migrationen.
        from ..crm import lagring as crm_lagring

        return [_row(r) for r in records] + await crm_lagring.upptagna_rader(self, tenant_id)

    async def rensa_lead_list_items(self, tenant_id: str, list_id: str) -> int:
        async with self._scoped(tenant_id) as conn:
            status = await conn.execute(
                "delete from lead_list_items where list_id = $2 and tenant_id = $1",
                tenant_id,
                list_id,
            )
        # asyncpg returnerar kommandotaggen, t.ex. "DELETE 3".
        try:
            return int(str(status).rsplit(" ", 1)[-1])
        except ValueError:
            return 0

    async def delete_lead_list(self, tenant_id: str, list_id: str) -> bool:
        async with self._scoped(tenant_id) as conn:
            # Raderna följer med via on delete cascade (060); delete-grant på
            # lead_lists finns sedan 060.
            raderad = await conn.fetchval(
                "delete from lead_lists where tenant_id = $1 and id = $2 returning id",
                tenant_id,
                list_id,
            )
        return raderad is not None

    async def stada_hangande_leadsjobb(
        self, tenant_id: str, *, aldre_an_minuter: int, utom: list[str] | None = None
    ) -> list[str]:
        from ..jobs.stadare import HANGFEL_JOBB, VACKNING_RESERV_MINUTER

        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                update leads_job_ledger set
                  status = 'failed',
                  -- INV-JOB-003: felet i klartext i liggaren, som listvyn läser.
                  error = coalesce(nullif(error, ''), $4),
                  completed_at = now()
                where tenant_id = $1
                  and status in ('queued', 'processing')
                  -- updated_at (080), inte created_at: en Iris-körning skriver
                  -- liggaren efter varje steg och får leva längre än en timme.
                  and updated_at < now() - make_interval(mins => $2)
                  and coalesce(korning ->> 'styrning', '') <> 'paus'
                  -- En Iris-körning som inte är klar och inte har något bolag
                  -- i research väcks av vack_stillastaende_korningar i stället
                  -- (2026-11-24): motorn har sitt tillstånd här och kan alltid
                  -- fortsätta. Listjobb ('kalla' = 'lista') städas som förut.
                  -- Bara 'processing' (det väckaren läser), och bara i $5
                  -- minuter: en körning väckaren inte får i gång fälls ändå.
                  and not (
                    -- coalesce: ett null här gör hela villkoret null och raden ostädad.
                    status = 'processing'
                    -- En vilande körning (korning.vila, 2026-11-24) väcks en gång
                    -- per dygn och fälls aldrig av städaren.
                    and (
                      updated_at >= now() - make_interval(mins => $5)
                      or coalesce(jsonb_typeof(korning -> 'vilande'), '') = 'object'
                    )
                    and coalesce(scope, '') = 'batch'
                    and coalesce(jsonb_typeof(korning), '') = 'object'
                    and coalesce(korning ->> 'klar', 'false') <> 'true'
                    and coalesce(korning ->> 'kalla', '') <> 'lista'
                    and coalesce(korning ->> 'pagaende', '0') in ('0', '0.0')
                  )
                  and not (job_id = any($3::text[]))
                returning job_id
                """,
                tenant_id,
                int(aldre_an_minuter),
                list(utom or ()),
                HANGFEL_JOBB,
                int(VACKNING_RESERV_MINUTER),
            )
        return [str(r["job_id"]) for r in records]

    async def stada_hangande_leadslistor(
        self,
        tenant_id: str,
        *,
        aldre_an_minuter: int,
        felorsak: str,
        utom: list[str] | None = None,
    ) -> list[str]:
        # EN transaktion (_scoped): statusen och raderingen av raderna syns
        # samtidigt eller inte alls — en läsare ska aldrig se "fel" med
        # skräprader kvar, eller tomma rader under "byggs".
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                update lead_lists set
                  status = 'fel',
                  felorsak = $3,
                  completed_at = now()
                where tenant_id = $1
                  and status in ('bestalld', 'byggs')
                  and created_at < now() - make_interval(mins => $2)
                  and not (id::text = any($4::text[]))
                returning id
                """,
                tenant_id,
                int(aldre_an_minuter),
                felorsak,
                list(utom or ()),
            )
            stadade = [str(r["id"]) for r in records]
            if stadade:
                await conn.execute(
                    """delete from lead_list_items
                       where tenant_id = $1 and list_id::text = any($2::text[])""",
                    tenant_id,
                    stadade,
                )
        return stadade

    async def sum_leads_tokens(self, tenant_id: str, *, hours: int = 24) -> int:
        async with self._scoped(tenant_id) as conn:
            # is_test filtreras MEDVETET inte bort: testkörningar kostar
            # samma pengar hos leverantören som skarpa. Indexet i migration
            # 059 (tenant_id, agent_type, created_at) bär frågan.
            summa = await conn.fetchval(
                """
                select coalesce(sum(tokens_in + tokens_out), 0)
                from agent_runs
                where tenant_id = $1
                  and agent_type = any($2::text[])
                  and created_at > now() - make_interval(hours => $3)
                """,
                tenant_id,
                list(LEADS_BUDGET_AGENT_TYPES),
                hours,
            )
        return int(summa or 0)

    async def sum_support_tokens(self, tenant_id: str, *, hours: int = 24) -> int:
        async with self._scoped(tenant_id) as conn:
            # Samma fråga som sum_leads_tokens med supportens agenttyper —
            # inklusive is_test-resonemanget: testkörningar kostar samma
            # pengar hos leverantören som skarpa.
            summa = await conn.fetchval(
                """
                select coalesce(sum(tokens_in + tokens_out), 0)
                from agent_runs
                where tenant_id = $1
                  and agent_type = any($2::text[])
                  and created_at > now() - make_interval(hours => $3)
                """,
                tenant_id,
                list(SUPPORT_BUDGET_AGENT_TYPES),
                hours,
            )
        return int(summa or 0)

    async def daily_support_usage(
        self, tenant_id: str, *, days: int = 30
    ) -> list[dict[str, Any]]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select created_at::date as datum,
                       count(*) filter (where not is_test) as korningar,
                       count(*) filter (where is_test) as korningar_test,
                       coalesce(sum(tokens_in), 0) as tokens_in,
                       coalesce(sum(tokens_out), 0) as tokens_out
                from agent_runs
                where tenant_id = $1
                  and agent_type = any($2::text[])
                  and created_at > now() - make_interval(days => $3)
                group by created_at::date
                order by datum desc
                """,
                tenant_id,
                list(SUPPORT_BUDGET_AGENT_TYPES),
                days,
            )
        return [
            {
                "datum": str(r["datum"]),
                "korningar": int(r["korningar"]),
                "korningar_test": int(r["korningar_test"]),
                "tokens_in": int(r["tokens_in"]),
                "tokens_out": int(r["tokens_out"]),
            }
            for r in records
        ]

    async def support_oversikt_underlag(
        self, tenant_id: str, *, sedan: str, is_test: bool | None
    ) -> dict[str, Any]:
        # Se protokollet i base.py. kb_sources läses rått och avkodas i
        # Python: en dubbelkodad jsonb-sträng hade gett jsonb_array_length
        # ett fel i stället för ett tal.
        from datetime import datetime as _dt

        fran = _dt.fromisoformat(sedan)
        async with self._scoped(tenant_id) as conn:
            mejl = await conn.fetch(
                """
                select e.id, e.received_at, e.status,
                       c.category, c.escalate, c.kb_sources,
                       (select min(d.created_at) from ss_decision_log d
                         where d.email_id = e.id
                           and d.event in ('auto_sent', 'approved_and_sent')) as forsta_svar
                  from ss_emails e
                  left join lateral (
                    select c.category, c.escalate, c.kb_sources
                      from ss_classifications c
                     where c.email_id = e.id
                     order by c.created_at desc
                     limit 1
                  ) c on true
                 where e.tenant_id = $1
                   and e.received_at >= $2
                   and e.status not in ('att_hantera', 'lead', 'ej_relaterat')
                   and coalesce(e.klass, 'support') = 'support'
                   and ($3::boolean is null or e.is_test = $3)
                """,
                tenant_id,
                fran,
                is_test,
            )
            korning = await conn.fetchrow(
                """
                select count(*) as antal,
                       coalesce(sum(tokens_in), 0) as tokens_in,
                       coalesce(sum(tokens_out), 0) as tokens_out,
                       count(*) filter (where model = 'svarscache') as cache,
                       mode() within group (order by model)
                         filter (where model is not null and model <> 'svarscache') as modell
                  from agent_runs
                 where tenant_id = $1 and agent_type = 'support'
                   and not is_test and created_at >= $2
                """,
                tenant_id,
                fran,
            )
            kb = await conn.fetchval(
                "select count(*) from ss_knowledge_base where tenant_id = $1",
                tenant_id,
            )

        def _traffar(varde: Any) -> int | None:
            if varde is None:
                return None
            if isinstance(varde, str):
                try:
                    varde = json.loads(varde)
                except ValueError:
                    return None
            return len(varde) if isinstance(varde, list) else None

        return {
            "mejl": [
                {
                    "id": str(r["id"]),
                    "received_at": r["received_at"].isoformat(),
                    "status": r["status"],
                    "category": r["category"],
                    "escalate": r["escalate"],
                    "kb_traffar": _traffar(r["kb_sources"]),
                    "forsta_svar": r["forsta_svar"].isoformat() if r["forsta_svar"] else None,
                }
                for r in mejl
            ],
            "korningar": {
                "antal": int(korning["antal"]),
                "tokens_in": int(korning["tokens_in"]),
                "tokens_out": int(korning["tokens_out"]),
                "cache": int(korning["cache"]),
                "modell": korning["modell"],
            },
            "kb_artiklar": int(kb or 0),
        }

    async def weekly_analytics(self, tenant_id: str, *, weeks: int = 8) -> dict[str, Any]:
        # Se protokollet i base.py för varför `coverage` finns.
        #
        # Veckorna genereras ur en serie och inte ur raderna. Skillnaden är inte
        # kosmetisk: grupperar man bara det som finns FÖRSVINNER en tyst vecka
        # ur tabellen, och en kurva utan hål ser ut som att inget hände fastän
        # den i själva verket saknar sin sämsta vecka. Här blir en vecka utan
        # trafik en rad med nollor, vilket är ett mätvärde — till skillnad från
        # ett mätvärde vi inte samlar in alls, som blir `coverage: false`.
        #
        # `is_test` räknas bort: adminytans provkörningar är våra, inte kundens
        # (migration 036).
        weeks = max(1, min(weeks, 52))

        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                with veckor as (
                  select generate_series(
                    date_trunc('week', now()) - make_interval(weeks => $2::int - 1),
                    date_trunc('week', now()),
                    interval '1 week'
                  ) as vecka
                ),
                utskick as (
                  select date_trunc('week', m.sent_at) as vecka,
                         count(*) filter (where m.direction = 'outbound') as skick,
                         count(*) filter (where m.direction = 'inbound')  as svar
                    from outreach_messages m
                   where m.tenant_id = $1 and m.sent_at is not null
                   group by 1
                ),
                korningar as (
                  select date_trunc('week', r.created_at) as vecka,
                         count(*) filter (where r.agent_type like 'leads%')     as leads_runs,
                         count(*) filter (where r.agent_type = 'support')       as support_runs
                    from agent_runs r
                   where r.tenant_id = $1 and not r.is_test
                   group by 1
                ),
                nya as (
                  select date_trunc('week', p.created_at) as vecka, count(*) as nya_leads
                    from prospects p
                   -- 'ring': obearbetade ringlistebolag är inga nya leads (2026-11-24).
                   where p.tenant_id = $1 and coalesce(p.origin, '') not in ('example', 'test', 'ring')
                   group by 1
                ),
                arenden as (
                  select date_trunc('week', t.created_at) as vecka,
                         count(*)                                              as arenden,
                         count(*) filter (where t.status = 'escalated')         as eskalerade,
                         count(*) filter (where t.status in ('resolved','closed')) as avslutade
                    from ss_tickets t
                   where t.tenant_id = $1
                   group by 1
                )
                select v.vecka,
                       coalesce(u.skick, 0)         as skick,
                       coalesce(u.svar, 0)          as svar,
                       coalesce(k.leads_runs, 0)    as leads_runs,
                       coalesce(k.support_runs, 0)  as support_runs,
                       coalesce(a.arenden, 0)       as arenden,
                       coalesce(a.eskalerade, 0)    as eskalerade,
                       coalesce(a.avslutade, 0)     as avslutade,
                       coalesce(n.nya_leads, 0)     as nya_leads
                  from veckor v
                  left join utskick   u on u.vecka = v.vecka
                  left join korningar k on k.vecka = v.vecka
                  left join arenden   a on a.vecka = v.vecka
                  left join nya       n on n.vecka = v.vecka
                 order by v.vecka
                """,
                tenant_id,
                weeks,
            )

        return {
            "weeks": [
                {
                    "week": f"v{r['vecka'].isocalendar().week}",
                    "start": r["vecka"].isoformat(),
                    "sent": r["skick"],
                    "replies": r["svar"],
                    "leads_runs": r["leads_runs"],
                    "support_runs": r["support_runs"],
                    "tickets": r["arenden"],
                    "escalated": r["eskalerade"],
                    "resolved": r["avslutade"],
                    "new_leads": r["nya_leads"],
                }
                for r in records
            ],
            "coverage": ANALYTICS_COVERAGE,
        }

    async def list_skill_files(self, *, manifest_hash: str) -> list[dict[str, Any]]:
        # AVSIKTLIGT ingen _scoped(tenant_id): agent_skill_files har ingen
        # tenant_id-kolumn (migration 016, delad baselinekatalog). Det är
        # inte en glömd RLS-scoping — det finns inget att scopa på.
        async with self._pool.acquire() as conn:
            records = await conn.fetch(
                """select namespace, relative_path, content, sha256
                   from agent_skill_files where manifest_hash = $1""",
                manifest_hash,
            )
        return [_row(r) for r in records]

    async def publish_skill_files(
        self, *, manifest_hash: str, rows: list[dict[str, Any]], published_by: str = ""
    ) -> int:
        # snajp_app har REVOKE insert på tabellen (migration 016) — tjänsten
        # kan inte skriva om sina egna skills. Publicering körs därför med en
        # administrativ anslutning via scripts/publish_skills.py.
        async with self._pool.acquire() as conn:
            result = await conn.executemany(
                """insert into agent_skill_files
                     (manifest_hash, namespace, relative_path, content, sha256,
                      byte_size, published_by)
                   values ($1, $2, $3, $4, $5, $6, $7)
                   on conflict (manifest_hash, namespace, relative_path) do nothing""",
                [
                    (
                        manifest_hash,
                        row["namespace"],
                        row["relative_path"],
                        row["content"],
                        row["sha256"],
                        row["byte_size"],
                        published_by,
                    )
                    for row in rows
                ],
            )
        return len(rows) if result is None else len(rows)

    # Webbpoolen (migration 108, INV-SEC-008): plattformstabeller utan
    # tenant_id, som prompt_lager. AVSIKTLIGT ingen _scoped(): det finns inget
    # kundsammanhang, och raderna bär bara bolagsnivå.

    async def webbpool_hamta(self, domaner: list[str]) -> dict[str, dict[str, Any]]:
        if not domaner:
            return {}
        async with self.pool.acquire() as conn:
            records = await conn.fetch("select * from webbpool where doman = any($1::text[])", domaner)
        return {r["doman"]: _avkoda_jsonb(_row(r), "webbrevision") for r in records}

    async def webbpool_spara(self, rad: dict[str, Any]) -> None:
        from ..leads.webbpool import POOLFALT

        falt = ["doman", *(f for f in POOLFALT if f in rad)]
        varden = [json.dumps(rad[f]) if f == "webbrevision" and rad[f] is not None else rad[f] for f in falt]
        platser = ", ".join(f"${i + 1}" + ("::jsonb" if f == "webbrevision" else "") for i, f in enumerate(falt))
        uppdatera = ", ".join([f"{f} = coalesce(excluded.{f}, webbpool.{f})" for f in falt[1:]] + ["sedd_at = now()"])
        if "website" not in rad:
            # Bara en bedömning på en befintlig rad. En upsert hade fallit:
            # Postgres prövar NOT NULL (website) innan konflikten avgörs
            # (livetestet mot development 2026-10-08).
            satt = ", ".join([f"{f} = coalesce(${i + 2}{'::jsonb' if f == 'webbrevision' else ''}, {f})"
                              for i, f in enumerate(falt[1:])] + ["sedd_at = now()"])
            async with self.pool.acquire() as conn:
                await conn.execute(f"update webbpool set {satt} where doman = $1", *varden)
            return
        async with self.pool.acquire() as conn:
            await conn.execute(
                f"insert into webbpool ({', '.join(falt)}) values ({platser}) "
                f"on conflict (doman) do update set {uppdatera}",
                *varden,
            )

    async def webbpool_ofordelade(
        self, mottagare: str, *, lan: list[str], nivaer: list[str], limit: int = 200
    ) -> list[dict[str, Any]]:
        async with self.pool.acquire() as conn:
            records = await conn.fetch(
                """select w.* from webbpool w
                   where w.lan = any($2::text[]) and w.webbniva = any($3::text[])
                     and not exists (select 1 from webbpool_fordelad f
                                     where f.doman = w.doman and f.mottagare = $1::uuid)
                   order by w.bedomd_at nulls last limit $4""",
                mottagare, lan, nivaer, limit,
            )
        return [_avkoda_jsonb(_row(r), "webbrevision") for r in records]

    async def webbpool_markera_fordelad(self, mottagare: str, domaner: list[str], list_id: str | None) -> None:
        async with self.pool.acquire() as conn:
            await conn.executemany(
                """insert into webbpool_fordelad (doman, mottagare, list_id) values ($1, $2::uuid, $3::uuid)
                   on conflict do nothing""",
                [(d, mottagare, list_id) for d in domaner],
            )

    async def get_segment_ab_aggregate(self) -> list[dict[str, Any]]:
        # AVSIKTLIGT ingen _scoped(tenant_id) — den här funktionen har inget
        # tenant-sammanhang. select * from segment_ab_aggregate() kör som
        # funktionens SECURITY DEFINER-ägare (BYPASSRLS), inte som
        # snajp_app-sessionen, och returnerar bara aggregerade rader för
        # segment med >= 3 bidragande tenants (HAVING i själva funktionen).
        async with self.pool.acquire() as conn:
            records = await conn.fetch("select * from segment_ab_aggregate()")
        return [_row(r) for r in records]

    async def log_metric(
        self, tenant_id: str, *, ticket_id: str | None, metric_name: str, value: float | None
    ) -> None:
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                """
                insert into ss_agent_metrics (tenant_id, ticket_id, metric_name, value)
                values ($1, $2, $3, $4)
                """,
                tenant_id,
                ticket_id,
                metric_name,
                value,
            )

    # -- Email-pipeline -------------------------------------------------------

    async def delete_emails_by_provider(self, tenant_id: str, provider: str) -> int:
        """Se Storage.delete_emails_by_provider.

        Bilagor, klassificeringar, utkast och beslutsloggens mailrader följer
        med via `on delete cascade` (migration 004). Ärendena (`ss_tickets`)
        gör det INTE — de refereras av mailet, inte tvärtom, och spåret av att
        ett ärende funnits ska inte försvinna för att en demoinkorg städas.
        """
        async with self._scoped(tenant_id) as conn:
            resultat = await conn.execute(
                "delete from ss_emails where tenant_id = $1 and provider = $2",
                tenant_id,
                provider,
            )
        # asyncpg returnerar kommandotaggen, t.ex. "DELETE 6".
        try:
            return int(str(resultat).rsplit(" ", 1)[-1])
        except ValueError:
            return 0

    async def save_email(
        self,
        tenant_id: str,
        *,
        provider: str,
        provider_message_id: str,
        from_email: str,
        from_name: str | None,
        subject: str,
        body_text: str,
        received_at: str | None = None,
        is_test: bool = False,
        automatutskick: bool = False,
        mailbox_id: str | None = None,
        last_i_brevladan: bool = False,
        besvarat_i_brevladan: bool = False,
        autentisering: str | None = None,
        fran_styrkt: bool | None = None,
    ) -> dict[str, Any] | None:
        # Postgres vägrar NUL i text, och ett mejl med NUL stoppade annars
        # hämtningen (granskningen av P2 2026-12-05, läst men inte provad).
        provider_message_id, from_email, from_name, subject, body_text, autentisering = (
            _utan_nul(v) for v in (provider_message_id, from_email, from_name, subject, body_text, autentisering)
        )
        # Äktheten (migration 221) skrivs bara när den skickas (brytaren
        # MEJLINGANG_PA). Utan den är frågan densamma som före migrationen.
        med_akthet = autentisering is not None or fran_styrkt is not None
        kolumner = ", autentisering, fran_styrkt" if med_akthet else ""
        varden = ", $14, $15" if med_akthet else ""
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                f"""
                insert into ss_emails
                  (tenant_id, provider, provider_message_id, from_email, from_name,
                   subject, body_text, received_at, is_test, automatutskick, mailbox_id,
                   last_i_brevladan, besvarat_i_brevladan{kolumner})
                values ($1, $2, $3, $4, $5, $6, $7, coalesce($8::timestamptz, now()), $9, $10,
                        $11::uuid, $12, $13{varden})
                on conflict (tenant_id, provider_message_id) do nothing
                returning *
                """,
                tenant_id,
                provider,
                provider_message_id,
                from_email,
                from_name,
                subject,
                body_text,
                received_at,
                is_test,
                automatutskick,
                mailbox_id,
                bool(last_i_brevladan),
                bool(besvarat_i_brevladan),
                *((autentisering, fran_styrkt) if med_akthet else ()),
            )
        return _row(record)

    async def delete_mock_emails(self, tenant_id: str, *, category: str | None = None) -> int:
        """Se Storage.delete_mock_emails.

        Bilagor, klassificeringar, utkast och beslutsloggens mailrader följer
        med via `on delete cascade` (migration 004). Ärendena (`ss_tickets`)
        gör det INTE — de refereras av mailet, inte tvärtom, och spåret av att
        ett ärende funnits ska inte försvinna för att en demoinkorg städas.
        """
        async with self._scoped(tenant_id) as conn:
            resultat = await conn.execute(
                """
                delete from ss_emails e
                 where e.tenant_id = $1
                   and e.provider = 'mock'
                   and ($2::text is null or exists(
                         select 1 from ss_classifications c
                          where c.email_id = e.id and c.category = $2))
                """,
                tenant_id,
                category,
            )
        try:
            return int(str(resultat).rsplit(" ", 1)[-1])
        except ValueError:
            return 0

    async def list_emails(
        self,
        tenant_id: str,
        *,
        status: str | None = None,
        category: str | None = None,
        search: str | None = None,
        limit: int = 50,
        is_test: bool | None = False,
        inkludera_larm: bool = False,
        klass: str | None = None,
    ) -> list[dict[str, Any]]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select e.*,
                  (select row_to_json(c) from ss_classifications c
                   where c.email_id = e.id order by c.created_at desc limit 1) as classification,
                  (select row_to_json(d) from ss_drafts d
                   where d.email_id = e.id order by d.created_at desc limit 1) as draft,
                  (select count(*) from ss_email_attachments a where a.email_id = e.id) as attachment_count,
                  exists(select 1 from ss_email_attachments a
                         where a.email_id = e.id and a.is_image) as has_image
                from ss_emails e
                where e.tenant_id = $1
                  -- Utan statusfilter visas inte larmen (migration 078):
                  -- de bor i fliken Att hantera, som frågar efter statusen.
                  -- get_email slår upp via den här listan och måste se ALLA
                  -- rader, därav inkludera_larm ($7).
                  and (($2::text is null and ($7::boolean or e.status <> 'att_hantera'))
                       or e.status = $2)
                  -- Klass (084): filtrerat när det ges; utan klass- och
                  -- statusfilter syns varken leads eller dolda här.
                  and ($8::text is null or e.klass = $8)
                  and ($8::text is not null or $2::text is not null or $7::boolean
                       or e.status not in ('lead', 'ej_relaterat'))
                  and ($3::text is null or exists(
                        select 1 from ss_classifications c
                        where c.email_id = e.id and c.category = $3))
                  and ($4::text is null or
                       e.subject ilike '%' || $4 || '%' or e.body_text ilike '%' || $4 || '%'
                       or e.from_email ilike '%' || $4 || '%')
                  and ($6::boolean is null or e.is_test = $6)
                order by e.received_at desc
                limit $5
                """,
                tenant_id,
                status,
                category,
                search,
                limit,
                is_test,
                inkludera_larm,
                klass,
            )
        results = []
        for record in records:
            data = _row(record)
            for key in ("classification", "draft"):
                if isinstance(data.get(key), str):
                    data[key] = json.loads(data[key])
            results.append(data)
        return results

    async def get_email(self, tenant_id: str, email_id: str) -> dict[str, Any] | None:
        rows = await self.list_emails(tenant_id, limit=1000, is_test=None, inkludera_larm=True)
        email = next((e for e in rows if e["id"] == email_id), None)
        if not email:
            return None
        async with self._scoped(tenant_id) as conn:
            attachments = await conn.fetch(
                "select * from ss_email_attachments where tenant_id = $1 and email_id = $2",
                tenant_id,
                email_id,
            )
        email["attachments"] = [_row(a) for a in attachments]
        email["decisions"] = await self.list_decisions(tenant_id, email_id)
        return email

    async def update_email(
        self,
        tenant_id: str,
        email_id: str,
        *,
        status: str | None = None,
        ticket_id: str | None = None,
        is_test: bool | None = None,
        hanterad: bool | None = None,
        klass: str | None = None,
        klass_kalla: str | None = None,
    ) -> dict[str, Any] | None:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                update ss_emails set
                  status = coalesce($3, status),
                  ticket_id = coalesce($4::uuid, ticket_id),
                  is_test = case when $5::boolean is null then is_test else $5 end,
                  hanterad_at = case
                    when $6::boolean is null then hanterad_at
                    when $6 then coalesce(hanterad_at, now())
                    else null
                  end,
                  klass = coalesce($7, klass),
                  klass_kalla = coalesce($8, klass_kalla),
                  updated_at = now()
                where tenant_id = $1 and id = $2 returning *
                """,
                tenant_id,
                email_id,
                status,
                ticket_id,
                is_test,
                hanterad,
                klass,
                klass_kalla,
            )
        return _row(record)

    async def add_attachment(
        self,
        tenant_id: str,
        *,
        email_id: str,
        filename: str,
        content_type: str,
        data_url: str | None,
        is_image: bool,
        size_bytes: int = 0,
    ) -> dict[str, Any]:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                insert into ss_email_attachments
                  (tenant_id, email_id, filename, content_type, data_url, is_image, size_bytes)
                values ($1, $2, $3, $4, $5, $6, $7) returning *
                """,
                tenant_id,
                email_id,
                filename,
                content_type,
                data_url,
                is_image,
                size_bytes,
            )
        return _row(record)

    async def save_classification(
        self,
        tenant_id: str,
        *,
        email_id: str,
        category: str,
        priority: str,
        sentiment: float | None,
        confidence: float,
        escalate: bool,
        escalation_reason: str | None,
        reasoning: str,
        kb_sources: list[dict[str, Any]],
        model: str,
        offertforfragan: bool = False,
        utbildningsintresse: bool = False,
    ) -> dict[str, Any]:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                insert into ss_classifications
                  (tenant_id, email_id, category, priority, sentiment, confidence,
                   escalate, escalation_reason, reasoning, kb_sources, model,
                   offertforfragan, utbildningsintresse)
                values ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10::jsonb, $11, $12, $13)
                returning *
                """,
                tenant_id,
                email_id,
                category,
                priority,
                sentiment,
                confidence,
                escalate,
                escalation_reason,
                reasoning,
                json.dumps(kb_sources, ensure_ascii=False),
                model,
                offertforfragan,
                utbildningsintresse,
            )
        return _row(record)

    async def create_draft(
        self,
        tenant_id: str,
        *,
        email_id: str,
        ticket_id: str | None,
        content: str,
        status: str,
        auto: bool,
        confidence: float,
    ) -> dict[str, Any]:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                insert into ss_drafts
                  (tenant_id, email_id, ticket_id, content, status, auto, confidence)
                values ($1, $2, $3::uuid, $4, $5, $6, $7) returning *
                """,
                tenant_id,
                email_id,
                ticket_id,
                content,
                status,
                auto,
                confidence,
            )
        return _row(record)

    async def get_draft(self, tenant_id: str, draft_id: str) -> dict[str, Any] | None:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                "select * from ss_drafts where tenant_id = $1 and id = $2",
                tenant_id,
                draft_id,
            )
        return _row(record)

    async def update_draft(
        self,
        tenant_id: str,
        draft_id: str,
        *,
        status: str | None = None,
        content: str | None = None,
    ) -> dict[str, Any] | None:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                update ss_drafts set
                  status = coalesce($3, status),
                  content = coalesce($4, content),
                  updated_at = now()
                where tenant_id = $1 and id = $2 returning *
                """,
                tenant_id,
                draft_id,
                status,
                content,
            )
        return _row(record)

    async def add_review(
        self,
        tenant_id: str,
        *,
        draft_id: str,
        action: str,
        edited_content: str | None = None,
        note: str | None = None,
    ) -> dict[str, Any]:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                insert into ss_human_reviews (tenant_id, draft_id, action, edited_content, note)
                values ($1, $2, $3, $4, $5) returning *
                """,
                tenant_id,
                draft_id,
                action,
                edited_content,
                note,
            )
        return _row(record)

    async def get_category_rules(self, tenant_id: str) -> dict[str, str]:
        from ..config import DEFAULT_CATEGORY_RULES

        rules = dict(DEFAULT_CATEGORY_RULES)
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                "select category, mode from ss_category_rules where tenant_id = $1",
                tenant_id,
            )
        for record in records:
            rules[record["category"]] = record["mode"]
        return rules

    async def set_category_rule(self, tenant_id: str, category: str, mode: str) -> None:
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                """
                insert into ss_category_rules (tenant_id, category, mode)
                values ($1, $2, $3)
                on conflict (tenant_id, category) do update set mode = excluded.mode
                """,
                tenant_id,
                category,
                mode,
            )

    async def log_decision(
        self, tenant_id: str, *, email_id: str | None, event: str, detail: dict[str, Any]
    ) -> None:
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                """
                insert into ss_decision_log (tenant_id, email_id, event, detail)
                values ($1, $2::uuid, $3, $4::jsonb)
                """,
                tenant_id,
                email_id,
                event,
                json.dumps(detail, ensure_ascii=False),
            )

    async def list_decisions(
        self, tenant_id: str, email_id: str
    ) -> list[dict[str, Any]]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select * from ss_decision_log
                where tenant_id = $1 and email_id = $2 order by created_at
                """,
                tenant_id,
                email_id,
            )
        results = []
        for record in records:
            data = _row(record)
            if isinstance(data.get("detail"), str):
                data["detail"] = json.loads(data["detail"])
            results.append(data)
        return results

    async def senaste_beslut(self, tenant_id: str, event: str) -> datetime | None:
        async with self._scoped(tenant_id) as conn:
            return await conn.fetchval(
                "select max(created_at) from ss_decision_log where tenant_id = $1 and event = $2",
                tenant_id,
                event,
            )

    async def boka_beslut(
        self, tenant_id: str, *, event: str, sedan: datetime, detail: dict[str, Any]
    ) -> bool:
        # Låset gäller transaktionen ut: två repliker som larmar samtidigt för
        # samma kund ställer sig i kö, och den andra ser den förstas rad.
        async with self._scoped(tenant_id) as conn:
            await conn.execute("select pg_advisory_xact_lock(hashtext($1))", f"beslut:{event}:{tenant_id}")
            finns = await conn.fetchval(
                "select 1 from ss_decision_log where tenant_id = $1 and event = $2 and created_at >= $3 limit 1",
                tenant_id,
                event,
                sedan,
            )
            if finns:
                return False
            await conn.execute(
                "insert into ss_decision_log (tenant_id, email_id, event, detail) values ($1, null, $2, $3::jsonb)",
                tenant_id,
                event,
                json.dumps(detail, ensure_ascii=False),
            )
            return True

    async def antal_oppna_kontomejl(self, tenant_id: str) -> int:
        async with self._scoped(tenant_id) as conn:
            return int(
                await conn.fetchval(
                    """
                    select count(distinct e.id) from ss_emails e
                    join ss_decision_log d
                      on d.tenant_id = e.tenant_id and d.email_id = e.id and d.event = 'kontomejl'
                    where e.tenant_id = $1 and e.status = 'att_hantera' and not coalesce(e.is_test, false)
                    """,
                    tenant_id,
                )
                or 0
            )

    # -- API-nycklar --------------------------------------------------------

    async def validate_api_key(self, raw_key: str) -> dict[str, Any] | None:
        # Körs INNAN tenant är känd — utan tenant-kontext (se api_key_lookup-policyn).
        #
        # Körs på VARJE anrop. Uppslaget plus `last_used_at`-skrivningen var
        # tre av ett enkelt anrops åtta frågor, och skrivningen tog radlås på
        # samma nyckelrad: Att görans sju parallella anrop köade på varandra
        # (uppmätt 2026-10-10). En giltig nyckel hålls därför i minnet i
        # _NYCKEL_TTL_S — en spärrad nyckel eller avstängd tenant slutar alltså
        # gälla inom 30 s, inte direkt — och last_used_at skrivs högst var
        # femte minut. Ogiltiga nycklar cachas aldrig.
        key_hash = hashlib.sha256(raw_key.encode()).hexdigest()
        nu = time.monotonic()
        traff = self._nycklar.get(key_hash)
        if traff and traff[1] > nu:
            return dict(traff[0])
        async with self.pool.acquire() as conn:
            record = await conn.fetchrow(
                """
                select k.*, t.active as tenant_active, t.slug as tenant_slug from ss_api_keys k
                join ss_tenants t on t.id = k.tenant_id
                where k.key_hash = $1 and k.active
                """,
                key_hash,
            )
            if record and record["tenant_active"]:
                senast = record["last_used_at"]
                if senast is None or (time.time() - senast.timestamp()) > _SENAST_ANVAND_S:
                    await conn.execute(
                        "update ss_api_keys set last_used_at = now() where id = $1", record["id"]
                    )
                rad = _row(record)
                self._nycklar[key_hash] = (rad, nu + _NYCKEL_TTL_S)
                return dict(rad)
        self._nycklar.pop(key_hash, None)
        return None

    async def create_api_key(
        self, tenant_id: str, *, tenant_name: str, raw_key: str
    ) -> dict[str, Any]:
        key_hash = hashlib.sha256(raw_key.encode()).hexdigest()
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                insert into ss_api_keys (tenant_id, tenant_name, key_prefix, key_hash)
                values ($1, $2, $3, $4)
                on conflict (key_hash) do update set active = true
                returning *
                """,
                tenant_id,
                tenant_name,
                raw_key[:12],
                key_hash,
            )
        return _row(record)

    async def list_replies(self, tenant_id: str, *, limit: int = 50) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 200))
        villkor, args = _omfang_prospekt("p", 3)
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select m.id, m.body, m.sent_at, m.thread_id,
                       p.company_name, p.contact_name, p.contact_email, p.status
                  from outreach_messages m
                  join outreach_threads t on t.id = m.thread_id and t.tenant_id = m.tenant_id
                  join prospects p on p.id = t.prospect_id and p.tenant_id = m.tenant_id
                 where m.tenant_id = $1
                   and m.direction = 'inbound'
                """ + villkor + """
                 order by m.sent_at desc nulls last
                 limit $2
                """,
                tenant_id,
                limit,
                *args,
            )
        return [_row(r) for r in records]

    async def list_skickade(self, tenant_id: str, *, limit: int = 200) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 500))
        villkor, args = _omfang_prospekt("p", 3)
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select m.id, m.subject, m.body, m.sent_at, m.thread_id,
                       t.last_inbound_at,
                       p.id as prospect_id, p.company_name, p.contact_name,
                       p.contact_email as prospect_email, p.status
                  from outreach_messages m
                  join outreach_threads t on t.id = m.thread_id and t.tenant_id = m.tenant_id
                  left join prospects p on p.id = t.prospect_id and p.tenant_id = m.tenant_id
                 where m.tenant_id = $1
                   and m.direction = 'outbound'
                   and m.sent_at is not null
                """ + villkor + """
                 order by m.sent_at desc
                 limit $2
                """,
                tenant_id,
                limit,
                *args,
            )
        return [_row(r) for r in records]

    async def antal_skickade(self, tenant_id: str, *, sedan: Any) -> dict[str, int]:
        async with self._scoped(tenant_id) as conn:
            rad = await conn.fetchrow(
                """
                select count(*)::int as skickat,
                       (count(*) filter (where t.last_inbound_at >= m.sent_at))::int as svarat
                  from outreach_messages m
                  join outreach_threads t on t.id = m.thread_id and t.tenant_id = m.tenant_id
                 where m.tenant_id = $1
                   and m.direction = 'outbound'
                   and m.sent_at is not null
                   and m.sent_at >= $2
                """,
                tenant_id,
                sedan,
            )
        return {"skickat": int(rad["skickat"] or 0), "svarat": int(rad["svarat"] or 0)}

    async def list_konversationer(self, tenant_id: str, thread_ids: list[str]) -> list[dict[str, Any]]:
        if not thread_ids:
            return []
        villkor, args = _omfang_via_trad("m.thread_id", 3)
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select m.id, m.thread_id, m.direction, m.subject, m.body, m.sent_at
                  from outreach_messages m
                 where m.tenant_id = $1
                   and m.thread_id = any($2::uuid[])
                   and m.sent_at is not null
                   and m.kasserad_at is null
                """ + villkor + " order by m.thread_id, m.sent_at, m.created_at, m.id",
                tenant_id,
                list(thread_ids),
                *args,
            )
        return [_row(r) for r in records]

    async def list_outreach_messages(
        self, tenant_id: str, thread_id: str
    ) -> list[dict[str, Any]]:
        villkor, args = _omfang_via_trad("outreach_messages.thread_id", 3)
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                "select * from outreach_messages where tenant_id = $1 and thread_id = $2" + villkor
                # created_at (107), inte id: id är ett slumpmässigt uuid, och
                # "senaste meddelandet" var därför slumpen. Rader från före
                # 107 har samma created_at; sent_at ordnar dem.
                + " order by created_at, sent_at nulls last, id",
                tenant_id,
                thread_id,
                *args,
            )
        return [_avkoda_jsonb(_row(r), "mote_data") for r in records]

    # -- Agentkonfiguration (autonomi + ICP, migration 023) -----------------

    async def alla_agent_settings(self, tenant_ids: list[str], *, agent_type: str) -> dict[str, dict[str, Any]]:
        # agent_configs har tvingad RLS och snajp_app är nobypassrls (010): en
        # fråga utan app.tenant_id ser inga rader. Därför en anslutning och en
        # transaktion där kontexten sätts om per kund, i stället för en
        # scoped anslutning per kund (granskningen 2026-12-06, N+1).
        ut: dict[str, dict[str, Any]] = {}
        if not tenant_ids:
            return ut
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                for tid in tenant_ids:
                    await conn.fetchval("select set_config('app.tenant_id', $1, true)", str(tid))
                    v = await conn.fetchval(
                        "select settings from agent_configs where tenant_id = $1 and agent_type = $2",
                        str(tid),
                        agent_type,
                    )
                    if v is not None:
                        ut[str(tid)] = json.loads(v) if isinstance(v, str) else dict(v)
        return ut

    async def get_agent_settings(self, tenant_id: str, *, agent_type: str) -> dict[str, Any]:
        async with self._scoped(tenant_id) as conn:
            value = await conn.fetchval(
                "select settings from agent_configs where tenant_id = $1 and agent_type = $2",
                tenant_id,
                agent_type,
            )
        if value is None:
            return {}
        return json.loads(value) if isinstance(value, str) else dict(value)

    async def set_agent_settings(
        self, tenant_id: str, *, agent_type: str, settings: dict[str, Any]
    ) -> dict[str, Any]:
        async with self._scoped(tenant_id) as conn:
            # Raden kan saknas helt: agent_configs skapas inte vid onboarding,
            # bara när någon faktiskt konfigurerar agenten. unique(tenant_id,
            # agent_type) finns sedan 010 och gör upserten säker.
            # De riktade nycklarna (testläget, RIKTADE_INSTALLNINGAR) skrivs
            # aldrig härifrån: de tas bort ur det nya och det sparade står
            # kvar, i samma sats, så att en kunds sparning av en gammal kopia
            # inte kan återinföra ett borttaget undantag.
            value = await conn.fetchval(
                """
                insert into agent_configs (tenant_id, agent_type, settings)
                values ($1, $2, $3::jsonb - $4::text[])
                on conflict (tenant_id, agent_type)
                do update set
                  settings = (excluded.settings - $4::text[])
                             || coalesce(
                                  (select jsonb_object_agg(n.key, n.value)
                                     from jsonb_each(agent_configs.settings) n
                                    where n.key = any($4::text[])),
                                  '{}'::jsonb),
                  updated_at = now()
                returning settings
                """,
                tenant_id,
                agent_type,
                json.dumps(settings, ensure_ascii=False),
                list(RIKTADE_INSTALLNINGAR),
            )
        return json.loads(value) if isinstance(value, str) else dict(value)

    async def las_agent_installning(self, tenant_id: str, *, agent_type: str, nyckel: str) -> Any:
        async with self._scoped(tenant_id) as conn:
            value = await conn.fetchval(
                "select settings -> $3 from agent_configs where tenant_id = $1 and agent_type = $2",
                tenant_id,
                agent_type,
                nyckel,
            )
        return json.loads(value) if isinstance(value, str) else value

    async def satt_agent_installning(self, tenant_id: str, *, agent_type: str, nyckel: str, varde: Any) -> None:
        # EN nyckel i ett steg: `||` byter bara den nyckeln, resten av raden
        # rörs inte och läses inte tillbaka från applikationen.
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                """
                insert into agent_configs (tenant_id, agent_type, settings)
                values ($1, $2, jsonb_build_object($3::text, $4::jsonb))
                on conflict (tenant_id, agent_type)
                do update set settings = coalesce(agent_configs.settings, '{}'::jsonb)
                                         || jsonb_build_object($3::text, $4::jsonb),
                              updated_at = now()
                """,
                tenant_id,
                agent_type,
                nyckel,
                json.dumps(varde, ensure_ascii=False),
            )

    # -- Instruktionslagret (migration 049) ---------------------------------

    async def get_global_instructions(self, agent_type: str = "alla") -> dict[str, Any] | None:
        # Ingen tenant-scoping: tabellen är plattformens och har ingen
        # tenant_id. Vägen hit går bara via master-nyckeln (api/deps.py).
        async with self.pool.acquire() as conn:
            record = await conn.fetchrow(
                "select * from agent_global_instructions where aktiv and agent_type = $1", agent_type
            )
        return _row(record)

    async def get_global_instruction(self, instruktion_id: str) -> dict[str, Any] | None:
        async with self.pool.acquire() as conn:
            record = await conn.fetchrow(
                "select * from agent_global_instructions where id = $1::uuid", instruktion_id
            )
        return _row(record)

    async def save_global_instructions(
        self,
        *,
        ravtext: str,
        strukturerad_md: str,
        kalla: str = "ai",
        uppdaterad_av: str | None = None,
        agent_type: str = "alla",
        feedback: str = "",
    ) -> dict[str, Any]:
        async with self.pool.acquire() as conn:
            # EN transaktion. Det partiella unika indexet tillåter exakt en
            # aktiv rad, så avaktivering och insert måste lyckas ihop — annars
            # kan ett avbrott mellan dem lämna noll aktiva rader, och agenten
            # faller tyst tillbaka på filen som om ingen instruktion fanns.
            async with conn.transaction():
                await conn.execute(
                    "update agent_global_instructions set aktiv = false where aktiv and agent_type = $1",
                    agent_type,
                )
                record = await conn.fetchrow(
                    """
                    insert into agent_global_instructions
                        (ravtext, strukturerad_md, kalla, uppdaterad_av, aktiv, agent_type, feedback)
                    values ($1, $2, $3, $4, true, $5, $6)
                    returning *
                    """,
                    ravtext,
                    strukturerad_md,
                    kalla,
                    uppdaterad_av,
                    agent_type,
                    feedback,
                )
        return _row(record)

    async def list_global_instructions(
        self, *, limit: int = 20, agent_type: str = "alla", med_text: bool = False
    ) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 200))
        text_kolumner = ", strukturerad_md, feedback" if med_text else ""
        async with self.pool.acquire() as conn:
            records = await conn.fetch(
                f"""
                select id, agent_type, kalla, aktiv, uppdaterad_av, created_at,
                       length(ravtext) as ravtext_tecken,
                       length(strukturerad_md) as strukturerad_tecken{text_kolumner}
                from agent_global_instructions
                where agent_type = $2
                order by created_at desc
                limit $1
                """,
                limit,
                agent_type,
            )
        return [_row(r) for r in records]

    async def get_agent_config(self, tenant_id: str, *, agent_type: str) -> dict[str, Any]:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                select instructions_md, instructions_rav, tone, taxonomy,
                       language_policy, status, pinned_pack_version
                from agent_configs where tenant_id = $1 and agent_type = $2
                """,
                tenant_id,
                agent_type,
            )
        # En saknad rad är inte ett fel: agent_configs skapas först när någon
        # konfigurerar agenten. Tomma strängar betyder "inget lager", vilket är
        # exakt vad läsvägen ska göra av det.
        return _row(record) or {
            "instructions_md": "",
            "instructions_rav": "",
            "tone": "",
            "taxonomy": [],
            "language_policy": "sv_default",
            "status": "draft",
            "pinned_pack_version": None,
        }

    async def set_agent_instructions(
        self,
        tenant_id: str,
        *,
        agent_type: str,
        instructions_md: str,
        instructions_rav: str = "",
        tone: str | None = None,
    ) -> dict[str, Any]:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                insert into agent_configs
                    (tenant_id, agent_type, instructions_md, instructions_rav, tone)
                values ($1, $2, $3, $4, coalesce($5, ''))
                on conflict (tenant_id, agent_type) do update set
                    instructions_md = excluded.instructions_md,
                    instructions_rav = excluded.instructions_rav,
                    -- coalesce på $5 och inte på excluded.tone: null betyder
                    -- "rör inte tonen", tom sträng betyder "nollställ den".
                    -- Utan skillnaden kan ett sparande av instruktioner inte
                    -- undvika att också skriva över tonen.
                    tone = coalesce($5, agent_configs.tone),
                    updated_at = now()
                returning instructions_md, instructions_rav, tone, taxonomy,
                          language_policy, status, pinned_pack_version
                """,
                tenant_id,
                agent_type,
                instructions_md,
                instructions_rav,
                tone,
            )
        return _row(record)

    async def list_review_queue(self, tenant_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
        villkor, args = _omfang_prospekt("p", 3)
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select q.*, m.subject, m.body, m.id as message_id,
                       t.language_state, t.last_inbound_at,
                       -- Avslutningsfrasen följer tråden (signatur.halsning_i).
                       (select count(*) from outreach_messages x
                         where x.thread_id = t.id and x.direction = 'outbound'
                           and x.sent_at is not null) as outbound_sent_count,
                       p.contact_email as prospect_email, p.company_name,
                       -- Kontexten AI-knapparna (Förbättra, Personalisera …)
                       -- skriver om utifrån: vem mejlet går till och läget hos bolaget.
                       p.id as prospect_id, p.contact_name, p.contact_role, p.website,
                       p.lagesbeskrivning, p.signaler
                from send_queue q
                join outreach_threads t on t.id = q.thread_id
                left join prospects p on p.id = t.prospect_id
                left join lateral (
                  -- Samma val som get_pending_outreach_message: det senaste
                  -- osända, icke-kasserade utkastet (107). Granskaren ser
                  -- alltså exakt den text som skickas.
                  select * from outreach_messages om
                  where om.thread_id = q.thread_id and om.direction = 'outbound'
                    and om.sent_at is null and om.kasserad_at is null
                  order by om.created_at desc, om.id desc limit 1
                ) m on true
                where q.tenant_id = $1 and q.status = 'awaiting_review'
                """ + villkor + """
                -- Nyaste utkastet först (Sebbe 2026-10-29). Förut kom de äldsta
                -- först och gränsen klippte bort de nya, så att en ny körnings
                -- utkast bara syntes under Körningar.
                order by coalesce(m.created_at, q.created_at) desc, q.id desc
                limit $2
                """,
                tenant_id,
                limit,
                *args,
            )
        return [_row(r) for r in records]

    async def osanda_utkast(self, tenant_id: str) -> list[dict[str, Any]]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select distinct on (m.id)
                       m.id as message_id, m.body, m.thread_id,
                       t.language_state, p.ansvarig_anvandare,
                       -- Fotbytet (egen_fot.byt_i_utkast): adressen mejlet går till och kontaktens källa.
                       coalesce(nullif(t.svarsadress, ''), p.contact_email) as mottagare,
                       to_jsonb(p)->>'kontakt_kalla' as kontakt_kalla,
                       (select count(*) from outreach_messages x
                         where x.thread_id = t.id and x.direction = 'outbound'
                           and x.sent_at is not null) as outbound_sent_count
                from send_queue q
                join outreach_threads t on t.id = q.thread_id
                left join prospects p on p.id = t.prospect_id
                join lateral (
                  -- Samma val som get_pending_outreach_message: texten som skickas.
                  select om.id, om.body, om.thread_id from outreach_messages om
                  where om.thread_id = q.thread_id and om.direction = 'outbound'
                    and om.sent_at is null and om.kasserad_at is null
                  order by om.created_at desc, om.id desc limit 1
                ) m on true
                where q.tenant_id = $1 and q.status in ('awaiting_review', 'queued')
                """,
                tenant_id,
            )
        return [_row(r) for r in records]

    async def skriv_utkasttexter(self, tenant_id: str, texter: list[tuple[str, str]]) -> None:
        if not texter:
            return
        async with self._scoped(tenant_id) as conn:
            await conn.executemany(
                """
                update outreach_messages set body = $3
                 where tenant_id = $1 and id = $2 and sent_at is null
                """,
                [(tenant_id, mid, body) for mid, body in texter],
            )

    # -- Rate limiting ------------------------------------------------------

    async def count_rate_events(
        self, *, scope_kind: str, scope_id: str, kind: str, since: Any
    ) -> int:
        # Oskopad anslutning: tabellen har ingen tenant-kolumn, och ett av
        # scopen (ip) tillhör den anonyma demon som saknar tenant helt.
        async with self.pool.acquire() as conn:
            return await conn.fetchval(
                """
                select count(*) from platform_rate_events
                where scope_kind = $1 and scope_id = $2 and kind = $3 and created_at >= $4
                """,
                scope_kind,
                scope_id,
                kind,
                since,
            )

    async def record_rate_events(
        self, *, scope_kind: str, scope_id: str, kind: str, count: int
    ) -> None:
        if count <= 0:
            return
        async with self.pool.acquire() as conn:
            await conn.execute(
                """
                insert into platform_rate_events (scope_kind, scope_id, kind)
                select $1, $2, $3 from generate_series(1, $4)
                """,
                scope_kind,
                scope_id,
                kind,
                count,
            )
            # Städning i samma anslutning. Fönstret är en timme; allt äldre än
            # ett dygn är avfall. Ser dyrt ut att köra varje gång, är det inte:
            # med platform_rate_events_created_idx hittar den noll rader på en
            # indexskanning i normalfallet. Det är billigare än pg_cron att
            # underhålla och kan inte glömmas bort vid en miljöflytt.
            await conn.execute(
                "delete from platform_rate_events where created_at < now() - interval '1 day'"
            )

    async def reservera_rate_events(
        self, *, scope_kind: str, scope_id: str, kind: str, count: int, cap: int, since: Any, hela: bool = False
    ) -> int:
        if count <= 0:
            return 0
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                # Låset gäller transaktionen: två samtidiga reservationer för
                # samma räknare går en i taget, så räkningen och bokföringen är
                # en sats för den som väntar.
                await conn.execute(
                    "select pg_advisory_xact_lock(hashtext($1))", f"rate:{scope_kind}:{scope_id}:{kind}"
                )
                anvanda = await conn.fetchval(
                    """
                    select count(*) from platform_rate_events
                    where scope_kind = $1 and scope_id = $2 and kind = $3 and created_at >= $4
                    """,
                    scope_kind, scope_id, kind, since,
                )
                ledigt = max(0, int(cap) - int(anvanda or 0))
                antal = count if ledigt >= count else (0 if hela else ledigt)
                if antal > 0:
                    await conn.execute(
                        """
                        insert into platform_rate_events (scope_kind, scope_id, kind)
                        select $1, $2, $3 from generate_series(1, $4)
                        """,
                        scope_kind, scope_id, kind, antal,
                    )
        return antal

    async def aterlamna_rate_events(
        self, *, scope_kind: str, scope_id: str, kind: str, count: int
    ) -> None:
        if count <= 0:
            return
        async with self.pool.acquire() as conn:
            await conn.execute(
                """
                delete from platform_rate_events
                 where id in (
                   select id from platform_rate_events
                    where scope_kind = $1 and scope_id = $2 and kind = $3
                    order by created_at desc, id desc
                    limit $4
                 )
                """,
                scope_kind, scope_id, kind, count,
            )

    # -- Admin: cross-tenant-läsning (Fas 6) --------------------------------
    #
    # Oskopade anslutningar med flit: de här frågorna spänner över alla
    # tenants och kan inte köras under app.tenant_id. Skyddet ligger i
    # API-lagret (require_master_key) och i att metoderna bara anropas
    # därifrån — inte i RLS, som per definition inte kan uttrycka
    # "alla tenants".

    async def schema_versioner(self) -> list[str]:
        # Bara filnamn ur liggaren (migration 129 ger snajp_app läsrätt).
        async with self.pool.acquire() as conn:
            if not await conn.fetchval("select to_regclass('supabase_migrations.schema_migrations') is not null"):
                return []
            rader = await conn.fetch("select version from supabase_migrations.schema_migrations")
        return [r["version"] for r in rader]

    async def har_prospektkolumn(self, namn: str) -> bool:
        # En flytt frågar per lead; svaret gäller i fem minuter (granskningen P9, småsak 7),
        # så att en migration som körs under drift syns utan omstart.
        import time as _tid

        minne = self.__dict__.setdefault("_prospektkolumner", {})
        traff = minne.get(namn)
        if traff and _tid.monotonic() - traff[1] < 300:
            return traff[0]
        async with self.pool.acquire() as conn:
            svar = bool(
                await conn.fetchval(
                    """
                    select exists (
                      select 1 from information_schema.columns
                      where table_schema = 'public' and table_name = 'prospects' and column_name = $1
                    )
                    """,
                    namn,
                )
            )
        minne[namn] = (svar, _tid.monotonic())
        return svar

    async def spegel_info(self) -> dict[str, Any] | None:
        async with self.pool.acquire() as conn:
            finns = await conn.fetchval("select to_regclass('public.mirror_meta') is not null")
            if not finns:
                return None
            # Kolumnerna utöver environment/seeded_at skapas av synken själv
            # (scripts/railway_synk.py): lage/synkad_at vid första lyckade
            # synken, senaste_forsok_at/senaste_utfall/senaste_antal av
            # skriv_utfall (synkflytt-planen § 3 Insyn). En äldre spegel saknar
            # dem, så bara de som finns läses. Namnen kommer ur listan nedan,
            # aldrig ur databasen, och kan därför sättas in i frågan.
            finns_kol = {
                r["column_name"]
                for r in await conn.fetch(
                    "select column_name from information_schema.columns "
                    "where table_schema = 'public' and table_name = 'mirror_meta'"
                )
            }
            valfria = [k for k in _SPEGEL_VALFRIA if k in finns_kol]
            rad = await conn.fetchrow(
                "select " + ", ".join(["environment", "seeded_at", *valfria])
                + " from public.mirror_meta limit 1"
            )
        if not rad:
            return None
        data = _row(rad)
        # jsonb kommer som text (poolen har ingen jsonb-kodek); antal per
        # tabell och åtgärd, inga nycklar eller värden.
        antal = data.get("senaste_antal")
        if isinstance(antal, str):
            try:
                data["senaste_antal"] = json.loads(antal)
            except ValueError:
                data["senaste_antal"] = None
        return data

    async def logga_flytt(self, tenant_id: str, *, typ: str, ref_id: str, resultat: str) -> None:
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                """
                insert into dev_flytt_ko (tenant_id, typ, ref_id, flyttad_at, resultat)
                values ($1, $2, $3, case when $4 = 'ok' then now() else null end, $4)
                """,
                tenant_id, typ, ref_id, resultat,
            )

    async def list_flytt(self, tenant_id: str, *, limit: int = 50) -> list[dict[str, Any]]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                "select * from dev_flytt_ko where tenant_id = $1 order by skapad_at desc limit $2",
                tenant_id, limit,
            )
        return [_row(r) for r in records]

    async def list_tenants_with_stats(self) -> list[dict[str, Any]]:
        async with self.pool.acquire() as conn:
            records = await conn.fetch(
                """
                select t.id, t.slug, t.name, t.active, t.status, t.created_at,
                       coalesce(k.tickets, 0)      as tickets,
                       coalesce(k.escalated, 0)    as escalated,
                       coalesce(r.runs, 0)         as runs,
                       coalesce(r.test_runs, 0)    as test_runs,
                       coalesce(r.tokens_in, 0)    as tokens_in,
                       coalesce(r.tokens_out, 0)   as tokens_out,
                       coalesce(e.errors, 0)       as errors,
                       r.last_activity,
                       -- Kundregistret (053): registrets datum vinner, annars
                       -- tenantens skapelsedatum. Avtalet är null tills någon
                       -- registrerat ett — null ÄR "inget avtal".
                       coalesce(d.kund_sedan, t.created_at::date) as kund_sedan,
                       d.avtal_signerat
                from ss_tenants t
                left join ss_customer_details d on d.tenant_id = t.id
                left join lateral (
                  -- `escalated` bär fliken Fel & eskaleringar. Samma
                  -- statusvillkor som veckoanalysen (get_weekly_analytics).
                  select count(*) as tickets,
                         count(*) filter (where status = 'escalated') as escalated
                  from ss_tickets where tenant_id = t.id
                ) k on true
                left join lateral (
                  -- `runs` är KUNDVOLYM och räknar inte våra egna provkörningar.
                  -- Kolumnen finns sedan migration 036 men var alltid false
                  -- eftersom ingen anropsplats satte den; nu när den fylls i
                  -- kan siffran betyda det den påstår.
                  --
                  -- Tokens räknar däremot ALLA körningar. En provkörning kostar
                  -- lika mycket som en riktig, och en kostnadssiffra som döljer
                  -- vår egen förbrukning är en kostnadssiffra man planerar fel
                  -- efter.
                  select count(*) filter (where not is_test) as runs,
                         count(*) filter (where is_test) as test_runs,
                         sum(tokens_in) as tokens_in,
                         sum(tokens_out) as tokens_out,
                         max(created_at) as last_activity
                  from agent_runs where tenant_id = t.id
                ) r on true
                left join lateral (
                  select count(*) as errors from platform_events
                  where tenant_id = t.id and level = 'error'
                ) e on true
                order by r.last_activity desc nulls last, t.created_at
                """
            )

            # Paketet ur workspaces.products, i en EGEN fråga och inte en join.
            #
            # Adminvyn härledde tidigare paketet ur aktivitet, vilket gav fel
            # paket för varje kund som betalar utan att använda — och aldrig
            # Trio, eftersom bokföringen inte syns i agent_runs.
            #
            # Varför separat: `workspaces` har RLS vars enda läspolicy går via
            # current_workspace_id(). Under `snajp_app` (nobypassrls) kan den
            # ge noll rader, och saknas en grant kastar den. Som join hade
            # det senare fällt HELA kundlistan för ett extra fält; här blir det
            # `products: None` och vyn faller tillbaka på härledningen.
            # Tidigast skapade arbetsytan vinner när flera delar tenant (den
            # gamla delade `testkund`-tenanten, migration 038).
            produkter: dict[str, list[str]] = {}
            trial: dict[str, Any] = {}
            arbetsytor: list[dict[str, Any]] = []
            try:
                arbetsytor = [
                    dict(r)
                    for r in await conn.fetch(
                        """
                        select id, name, ss_tenant_id, products, trial_slut
                        from workspaces
                        where ss_tenant_id is not null
                        order by created_at
                        """
                    )
                ]
                for rad in arbetsytor:
                    nyckel = str(rad["ss_tenant_id"])
                    if nyckel in produkter:
                        continue
                    produkter[nyckel] = list(rad["products"] or [])
                    trial[nyckel] = rad["trial_slut"]
            except Exception:  # noqa: BLE001 — ett extra fält får inte fälla adminlistan
                logger.warning(
                    "list_tenants_with_stats: kunde inte läsa workspaces.products", exc_info=True
                )

        rader = [_row(r) for r in records]
        for rad in rader:
            rad["products"] = produkter.get(str(rad["id"]))
            # Trial (074): datumet per kopplad arbetsyta. None = ingen
            # arbetsyta (configfil-kund) eller kolumnen kunde inte läsas.
            rad["trial_slut"] = trial.get(str(rad["id"]))
        kopplingar.satt_arbetsytor(rader, arbetsytor)
        return rader

    async def list_agent_runs_all(
        self,
        *,
        tenant_id: str | None = None,
        agent_type: str | None = None,
        limit: int = 50,
        prospect_id: str | None = None,
        sammandrag: bool = False,
    ) -> list[dict[str, Any]]:
        # Sammandraget läser inte input/output/step_log alls: 200 leadskörningar
        # var 17 MB JSON som avkodades i händelseloopen för en tabell som visar
        # tokens och latens. Bokföringens delning (underlag/frågor) behöver bara
        # veta OM chattsteget finns i loggen — det avgörs i databasen.
        #
        # Urvalet görs FÖRST (`urval`, med ordningen och taket) och stegloggen
        # läses bara för de raderna. Stod uttrycket i samma select som
        # `order by ... limit` räknades det för VARJE körning så fort frågan
        # fick en generisk plan (asyncpg förbereder frågan, och med `$1 is
        # null or ...` blir planen seq scan + sort): 35 sekunder i development
        # 2026-12-03, mot 0,2 med urvalet först, och adminloggen gav 503.
        if sammandrag:
            sql = """
                with urval as (
                    select r.id, r.tenant_id, r.agent_type, r.pack_version, r.tokens_in,
                           r.tokens_out, r.latency_ms, r.is_test, r.prospect_id, r.created_at
                    from agent_runs r
                    where ($1::uuid is null or r.tenant_id = $1)
                      and ($2::text is null or r.agent_type = $2)
                      and ($4::uuid is null or r.prospect_id = $4)
                    order by r.created_at desc
                    limit $3
                )
                select u.*,
                       coalesce(r.step_log::text like '%bokforing-chatt%', false) as bokforingschatt,
                       t.slug as tenant_slug, t.name as tenant_name
                from urval u
                join agent_runs r on r.id = u.id
                join ss_tenants t on t.id = u.tenant_id
                order by u.created_at desc
                """
        else:
            sql = """
                select r.*, t.slug as tenant_slug, t.name as tenant_name
                from agent_runs r
                join ss_tenants t on t.id = r.tenant_id
                where ($1::uuid is null or r.tenant_id = $1)
                  and ($2::text is null or r.agent_type = $2)
                  and ($4::uuid is null or r.prospect_id = $4)
                order by r.created_at desc
                limit $3
                """
        async with self.pool.acquire() as conn:
            records = await conn.fetch(sql, tenant_id, agent_type, limit, prospect_id)
        if sammandrag:
            return [_row(r) for r in records]
        return [_avkoda_jsonb(_row(r), "step_log", "grounding") for r in records]

    async def hamta_agent_run(self, tenant_id: str, run_id: str) -> dict[str, Any] | None:
        villkor, args = _omfang_via_prospekt("prospect_id", 3, valfritt=True)
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                "select * from agent_runs where tenant_id = $1 and id = $2" + villkor, tenant_id, run_id, *args
            )
        return _avkoda_jsonb(_row(record), "step_log", "grounding") if record else None

    async def get_agent_run(self, run_id: str) -> dict[str, Any] | None:
        async with self.pool.acquire() as conn:
            record = await conn.fetchrow(
                """
                select r.*, t.slug as tenant_slug, t.name as tenant_name
                from agent_runs r join ss_tenants t on t.id = r.tenant_id
                where r.id = $1
                """,
                run_id,
            )
        return _avkoda_jsonb(_row(record), "step_log", "grounding")

    async def list_platform_events(
        self,
        *,
        level: str | None = None,
        tenant_id: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        async with self.pool.acquire() as conn:
            records = await conn.fetch(
                """
                select e.*, t.slug as tenant_slug
                from platform_events e
                left join ss_tenants t on t.id = e.tenant_id
                where ($1::text is null or e.level = $1)
                  and ($2::uuid is null or e.tenant_id = $2)
                order by e.created_at desc
                limit $3
                """,
                level,
                tenant_id,
                limit,
            )
        return [_avkoda_jsonb(_row(r), "detail") for r in records]

    async def log_platform_event(
        self,
        *,
        level: str,
        source: str,
        message: str,
        tenant_id: str | None = None,
        run_id: str | None = None,
        detail: dict[str, Any] | None = None,
    ) -> None:
        async with self.pool.acquire() as conn:
            await conn.execute(
                """
                insert into platform_events (tenant_id, level, source, message, detail, run_id)
                values ($1, $2, $3, $4, $5::jsonb, $6)
                """,
                tenant_id,
                level,
                source,
                message,
                json.dumps(detail or {}, ensure_ascii=False),
                run_id,
            )

    # -- Supportåtkomsten (migration 201) -----------------------------------
    #
    # I kundens omfång: radnivåskyddet på ss_supportatkomst släpper bara
    # kundens egen rad, och kundens_atkomstlogg kräver samma omfång.

    async def supportatkomst(self, tenant_id: str) -> dict[str, Any] | None:
        try:
            async with self._scoped(tenant_id) as conn:
                record = await conn.fetchrow(
                    "select tillaten_till, satt_av, updated_at from ss_supportatkomst where tenant_id = $1", tenant_id
                )
        except asyncpg.UndefinedTableError:
            return None
        return _row(record) if record else None

    async def satt_supportatkomst(
        self, tenant_id: str, *, tillaten_till: datetime | None, satt_av: str = "kund"
    ) -> dict[str, Any]:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """insert into ss_supportatkomst (tenant_id, tillaten_till, satt_av, updated_at)
                   values ($1, $2, $3, now())
                   on conflict (tenant_id) do update
                     set tillaten_till = excluded.tillaten_till, satt_av = excluded.satt_av, updated_at = now()
                   returning tillaten_till, satt_av, updated_at""",
                tenant_id,
                tillaten_till,
                satt_av,
            )
        return _row(record)

    async def kundens_atkomstlogg(self, tenant_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
        try:
            async with self._scoped(tenant_id) as conn:
                rader = await conn.fetch(
                    "select nar, kanal, atgard, resurs, aktor from public.kundens_atkomstlogg($1::uuid, $2)",
                    tenant_id,
                    limit,
                )
        except asyncpg.UndefinedFunctionError:
            return []
        return [_row(r) for r in rader]

    # -- Åtkomstloggen (migration 123) --------------------------------------
    #
    # Oskopad anslutning: master-anropen har ingen tenant-kontext, och
    # funktionen är säkerhetsdefinierad (snajp_app får inte skriva i
    # audit_logs direkt).

    async def logga_adminatkomst(
        self,
        *,
        kanal: str,
        admin_user_id: str | None,
        tenant_id: str | None,
        metod: str | None,
        resurs: str,
        entity_id: str | None = None,
        request_id: str | None = None,
    ) -> None:
        async with self.pool.acquire() as conn:
            await conn.execute(
                "select public.logga_adminatkomst($1, $2::uuid, $3::uuid, $4, $5, $6::uuid, $7)",
                kanal,
                admin_user_id,
                tenant_id,
                metod,
                resurs,
                entity_id,
                request_id,
                timeout=5,
            )

    async def ar_plattformsadmin(self, user_id: str) -> bool:
        # Oskopad: frågan gäller ingen kund. Säkerhetsdefinierad funktion,
        # eftersom snajp_app inte kan läsa platform_admins (RLS, 033).
        try:
            uid = str(uuid.UUID(str(user_id)))
        except ValueError:
            return False
        async with self.pool.acquire() as conn:
            return bool(await conn.fetchval("select public.ar_plattformsadmin($1::uuid)", uid, timeout=5))

    # -- Gallring (migration 119) -------------------------------------------
    #
    # Oskopade anslutningar: gallra_alla går över alla kunder med policy och
    # är säkerhetsdefinierad; loggtabellerna har en läspolicy för snajp_app
    # (119). Läsvägarna anropas bara bakom require_master_key.

    async def gallra_dygnet(self, *, tak: int) -> dict[str, Any]:
        async with self.pool.acquire() as conn:
            # Ingen tidsgräns på 60 s här: en kund med lång historik kan ta
            # längre, och hela körningen är EN transaktion (dygnsspärren och
            # raderingarna går tillbaka tillsammans om något faller).
            svar = await conn.fetchval(
                "select public.gallra_alla($1, 'schemalagd')", tak, timeout=900
            )
        return json.loads(svar) if isinstance(svar, str) else (svar or {})

    async def list_gallringslogg(
        self, *, tenant_id: str | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        async with self.pool.acquire() as conn:
            records = await conn.fetch(
                """
                select g.*, t.slug as tenant_slug
                  from ss_gallringslogg g
                  left join ss_tenants t on t.id = g.tenant_id
                 where ($1::uuid is null or g.tenant_id = $1)
                 order by g.kord_at desc, g.id desc
                 limit $2
                """,
                tenant_id,
                limit,
            )
        return [_avkoda_jsonb(_row(r), "antal") for r in records]

    async def list_gallringspolicyer(self) -> list[dict[str, Any]]:
        async with self.pool.acquire() as conn:
            records = await conn.fetch(
                """
                select t.id as tenant_id, t.slug as tenant_slug,
                       p.dagar, p.beslutad_av, p.beslutad_at,
                       (select max(g.kord_at) from ss_gallringslogg g
                         where g.tenant_id = t.id and not g.torrkorning) as senast_kord_at
                  from ss_tenants t
                  left join ss_gallringspolicy p on p.tenant_id = t.id
                 order by t.slug
                """
            )
        return [_row(r) for r in records]

    async def list_gallringskorningar(self, *, limit: int = 14) -> list[dict[str, Any]]:
        async with self.pool.acquire() as conn:
            records = await conn.fetch(
                "select * from ss_gallringskorning order by dag desc limit $1", limit
            )
        return [_row(r) for r in records]

    # -- Kundregister (migration 053) ---------------------------------------
    #
    # Oskopade anslutningar av samma skäl som adminläsningarna ovan: RLS-
    # policyn i 053 släpper bara fram snajp_app när INGEN tenant-kontext är
    # satt, och den enda anropsplatsen är admin_kunddata.py bakom
    # require_master_key.

    async def get_customer_details(self, tenant_id: str) -> dict[str, Any] | None:
        async with self.pool.acquire() as conn:
            record = await conn.fetchrow(
                "select * from ss_customer_details where tenant_id = $1", tenant_id
            )
        return _row(record) if record else None

    async def upsert_customer_details(
        self, tenant_id: str, falt: dict[str, Any]
    ) -> dict[str, Any]:
        andringar = normalisera_kunddata(falt)
        # Kolumnnamnen kommer ur KUNDDATA_FALT (allowlist i base.py), aldrig
        # ur anroparens nycklar — normalisera_kunddata har redan fällt allt
        # okänt, men SQL:en byggs ändå bara av namn vi själva skrivit.
        kolumner = [namn for namn in KUNDDATA_FALT if namn in andringar]
        if not kolumner:
            befintlig = await self.get_customer_details(tenant_id)
            if befintlig:
                return befintlig
            kolumner = []
        satta = ", ".join(
            f"{namn} = ${i + 2}" for i, namn in enumerate(kolumner)
        )
        if "policy_url" in kolumner:
            # Sparad för hand: inte längre sökningens träff (migration 187).
            satta += ", policy_url_kalla = null"
        varden = [andringar[namn] for namn in kolumner]
        async with self.pool.acquire() as conn:
            record = await conn.fetchrow(
                f"""
                insert into ss_customer_details (tenant_id{"".join("," + n for n in kolumner)})
                values ($1{"".join(f", ${i + 2}" for i in range(len(kolumner)))})
                on conflict (tenant_id) do update
                set {satta + ", " if satta else ""}updated_at = now()
                returning *
                """,
                tenant_id,
                *varden,
            )
        return _row(record)

    async def fyll_policylank_om_tom(self, tenant_id: str, policy_url: str) -> bool:
        # Oskopad som spara_kunduppgifter (policyn i 053). Villkoret står i
        # satsen: en länk som kunden hunnit spara under sökningen står kvar.
        lank = str(policy_url or "").strip()
        if not lank:
            return False
        async with self.pool.acquire() as conn:
            rad = await conn.fetchrow(
                """
                insert into ss_customer_details (tenant_id, policy_url, policy_url_kalla)
                values ($1, $2, $3)
                on conflict (tenant_id) do update
                   set policy_url = excluded.policy_url,
                       policy_url_kalla = excluded.policy_url_kalla,
                       updated_at = now()
                 where coalesce(ss_customer_details.policy_url, '') = ''
                returning tenant_id
                """,
                tenant_id,
                lank,
                POLICY_FRAN_WEBBPLATS,
            )
        return rad is not None

    async def spara_kunduppgifter(
        self,
        tenant_id: str,
        *,
        foretagsnamn: str | None = None,
        orgnr: str | None = None,
        foretagsadress: str | None = None,
        policy_url: str | None = None,
    ) -> dict[str, Any]:
        # Kundens egen väg till fyra fält (P1). Namnet och registerraden skrivs
        # OSKOPADE i en transaktion, samma policyer som adminvägen (029 för
        # ss_tenants, 053 för ss_customer_details): kunden har ingen
        # skrivpolicy på någon av dem, och en migration för fyra fält vore en
        # bredare öppning än en metod som bara rör dem. Nycklarnas namnkopia
        # (ss_api_keys.tenant_name, som utkasten skriver avsändarnamnet ur)
        # skrivs SKOPAT efteråt: tabellen har bara tenant_isolation.
        namn = _kundnamn(foretagsnamn)
        andringar = _kundfalt(orgnr=orgnr, foretagsadress=foretagsadress, policy_url=policy_url)
        kolumner = [n for n in KUNDDATA_FALT if n in andringar]
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                if namn is not None:
                    # namn_fran_kund: create_tenant skriver inte över namnet (187).
                    await conn.execute(
                        "update ss_tenants set name = $2, namn_fran_kund = true where id = $1", tenant_id, namn
                    )
                if kolumner:
                    satta = ", ".join(f"{n} = ${i + 2}" for i, n in enumerate(kolumner))
                    if "policy_url" in kolumner:
                        # Kunden sparade länken: inte längre sökningens träff (187).
                        satta += ", policy_url_kalla = null"
                    await conn.execute(
                        f"""
                        insert into ss_customer_details (tenant_id{"".join("," + n for n in kolumner)})
                        values ($1{"".join(f", ${i + 2}" for i in range(len(kolumner)))})
                        on conflict (tenant_id) do update set {satta}, updated_at = now()
                        """,
                        tenant_id,
                        *[andringar[n] for n in kolumner],
                    )
        if namn is not None:
            async with self._scoped(tenant_id) as conn:
                await conn.execute(
                    "update ss_api_keys set tenant_name = $2 where tenant_id = $1", tenant_id, namn
                )
            # Nyckelcachen bär namnkopian i 30 s: nästa utkast ska ha det nya.
            self._nycklar.clear()
        return _kunduppgifter(await self.get_tenant(tenant_id))

    async def list_customer_contacts(self, tenant_id: str) -> list[dict[str, Any]]:
        async with self.pool.acquire() as conn:
            records = await conn.fetch(
                """
                select * from ss_customer_contacts
                where tenant_id = $1
                order by created_at
                """,
                tenant_id,
            )
        return [_row(r) for r in records]

    async def create_customer_contact(
        self,
        tenant_id: str,
        *,
        namn: str,
        roll: str | None = None,
        mejl: str | None = None,
        telefon: str | None = None,
    ) -> dict[str, Any]:
        async with self.pool.acquire() as conn:
            record = await conn.fetchrow(
                """
                insert into ss_customer_contacts (tenant_id, namn, roll, mejl, telefon)
                values ($1, $2, $3, $4, $5)
                returning *
                """,
                tenant_id,
                namn.strip(),
                (roll or "").strip() or None,
                (mejl or "").strip() or None,
                (telefon or "").strip() or None,
            )
        return _row(record)

    async def update_customer_contact(
        self,
        tenant_id: str,
        contact_id: str,
        *,
        namn: str | None = None,
        roll: str | None = None,
        mejl: str | None = None,
        telefon: str | None = None,
    ) -> dict[str, Any] | None:
        async with self.pool.acquire() as conn:
            record = await conn.fetchrow(
                """
                update ss_customer_contacts
                   set namn    = case when $3::text is not null and btrim($3) <> ''
                                      then btrim($3) else namn end,
                       roll    = case when $4::text is not null
                                      then nullif(btrim($4), '') else roll end,
                       mejl    = case when $5::text is not null
                                      then nullif(btrim($5), '') else mejl end,
                       telefon = case when $6::text is not null
                                      then nullif(btrim($6), '') else telefon end,
                       updated_at = now()
                 -- Båda villkoren: ett kontakt-id ur en annan kunds lista ska
                 -- ge 404, inte en uppdatering över tenant-gränsen.
                 where id = $2 and tenant_id = $1
                returning *
                """,
                tenant_id,
                contact_id,
                namn,
                roll,
                mejl,
                telefon,
            )
        return _row(record) if record else None

    async def delete_customer_contact(self, tenant_id: str, contact_id: str) -> bool:
        async with self.pool.acquire() as conn:
            resultat = await conn.execute(
                "delete from ss_customer_contacts where id = $1 and tenant_id = $2",
                contact_id,
                tenant_id,
            )
        return resultat.endswith("1")

    # -- Bokföring (migration 045) ------------------------------------------
    #
    # Samma validering som MemoryStorage, via de DELADE hjälparna i base.py.
    # Två kopior av ett check-villkor blir förr eller senare två olika
    # villkor — se AGENT_RUN_TYPES.

    async def create_bk_underlag(
        self,
        tenant_id: str,
        *,
        sha256: str,
        filnamn: str,
        mimetyp: str,
        status: str,
        datum: date | None = None,
        motpart: str | None = None,
        brutto: Decimal | None = None,
        momssats: Decimal | None = None,
        riktning: str | None = None,
        kategori: str | None = None,
        betalstatus: str | None = None,
        anmarkning: str = "",
        kalla: str = "uppladdning",
        mejl_id: str | None = None,
        mejl_amne: str | None = None,
        mejl_avsandare: str | None = None,
        valuta: str = "SEK",
        belopp_original: str | None = None,
        granskning: dict[str, Any] | None = None,
        granskningsstatus: str | None = None,
    ) -> dict[str, Any]:
        kontrollera_bk_status(status)
        kontrollera_bk_riktning(riktning)
        kontrollera_bk_betalstatus(betalstatus)
        kontrollera_bk_kalla(kalla)
        kontrollera_bk_granskningsstatus(granskningsstatus)
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                insert into bk_underlag
                  (tenant_id, sha256, filnamn, mimetyp, status, datum, motpart,
                   brutto, momssats, riktning, kategori, betalstatus, anmarkning,
                   kalla, mejl_id, mejl_amne, mejl_avsandare, valuta, belopp_original,
                   granskning, granskningsstatus)
                values ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13,
                        $14, $15, $16, $17, $18, $19, $20::jsonb, $21)
                returning *
                """,
                tenant_id,
                sha256,
                filnamn,
                mimetyp,
                status,
                bk_datum(datum),
                motpart,
                bk_belopp(brutto, "brutto"),
                bk_belopp(momssats, "momssats"),
                riktning,
                kategori,
                betalstatus,
                anmarkning,
                kalla,
                mejl_id,
                mejl_amne,
                mejl_avsandare,
                valuta,
                belopp_original,
                None if granskning is None else json.dumps(granskning, ensure_ascii=False),
                granskningsstatus,
            )
        return _bk_rad(record)

    async def markera_kvittomejl_last(
        self, tenant_id: str, fingeravtryck: str, *, klass: str
    ) -> None:
        async with self._scoped(tenant_id) as conn:
            await conn.execute(
                """
                insert into kvitto_mejl_lasta (tenant_id, fingeravtryck, klass)
                values ($1, $2, $3)
                on conflict (tenant_id, fingeravtryck) do nothing
                """,
                tenant_id,
                fingeravtryck,
                klass,
            )

    async def ar_kvittomejl_last(self, tenant_id: str, fingeravtryck: str) -> bool:
        async with self._scoped(tenant_id) as conn:
            varde = await conn.fetchval(
                "select 1 from kvitto_mejl_lasta where fingeravtryck = $1 limit 1",
                fingeravtryck,
            )
        return varde is not None

    async def get_bk_underlag(self, tenant_id: str, underlag_id: str) -> dict[str, Any] | None:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow("select * from bk_underlag where id = $1", underlag_id)
        return _bk_rad(record)

    async def get_bk_underlag_by_sha256(
        self, tenant_id: str, sha256: str
    ) -> dict[str, Any] | None:
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                "select * from bk_underlag where sha256 = $1 order by created_at limit 1",
                sha256,
            )
        return _bk_rad(record)

    async def list_bk_underlag(
        self,
        tenant_id: str,
        *,
        fran: date | None = None,
        till: date | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select * from bk_underlag
                where (datum is null or $1::date is null or datum >= $1)
                  and (datum is null or $2::date is null or datum <= $2)
                order by datum nulls last, created_at
                limit $3
                """,
                bk_datum(fran),
                bk_datum(till),
                limit,
            )
        return [_bk_rad(r) for r in records]

    async def update_bk_underlag(
        self,
        tenant_id: str,
        underlag_id: str,
        *,
        status: str | None = None,
        datum: date | None = None,
        motpart: str | None = None,
        brutto: Decimal | None = None,
        momssats: Decimal | None = None,
        riktning: str | None = None,
        kategori: str | None = None,
        betalstatus: str | None = None,
        anmarkning: str | None = None,
    ) -> dict[str, Any] | None:
        if status is not None:
            kontrollera_bk_status(status)
        if riktning is not None:
            kontrollera_bk_riktning(riktning)
        if betalstatus is not None:
            kontrollera_bk_betalstatus(betalstatus)

        # Dynamisk SET-lista: bara satta fält skrivs. Samma mönster som
        # update_prospect — en fast lista hade nollställt det anroparen
        # utelämnade, vilket för ett underlag betyder att en människas
        # rättelse raderar de fält hen inte rörde.
        satta: list[tuple[str, Any]] = []
        for kolumn, varde in (
            ("status", status),
            ("datum", bk_datum(datum)),
            ("motpart", motpart),
            ("brutto", bk_belopp(brutto, "brutto")),
            ("momssats", bk_belopp(momssats, "momssats")),
            ("riktning", riktning),
            ("kategori", kategori),
            ("betalstatus", betalstatus),
            ("anmarkning", anmarkning),
        ):
            if varde is not None:
                satta.append((kolumn, varde))

        if not satta:
            return await self.get_bk_underlag(tenant_id, underlag_id)

        set_sql = ", ".join(f"{kolumn} = ${i + 2}" for i, (kolumn, _) in enumerate(satta))
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                f"update bk_underlag set {set_sql} where id = $1 returning *",
                underlag_id,
                *[varde for _, varde in satta],
            )
        return _bk_rad(record)

    async def create_bk_verifikat(
        self,
        tenant_id: str,
        *,
        underlag_id: str,
        serie: str,
        nummer: str | None = None,
        datum: date,
        text: str,
        rader: list[dict[str, Any]],
    ) -> dict[str, Any]:
        kontrollera_bk_balans(rader)
        # `nummer=None`: nästa lediga räknas i SAMMA insert som skriver raden.
        # Det unika indexet (migration 072) gör att två samtidiga skrivningar
        # inte kan få samma nummer — förloraren får UniqueViolation och
        # försöker om med ett nytt max. Tre försök räcker: varje omtag kräver
        # att ytterligare en skrivning hann emellan.
        for forsok in range(3):
            try:
                return await self._skriv_bk_verifikat(
                    tenant_id,
                    underlag_id=underlag_id,
                    serie=serie,
                    nummer=nummer,
                    datum=datum,
                    text=text,
                    rader=rader,
                )
            except asyncpg.UniqueViolationError:
                if nummer is not None or forsok == 2:
                    raise
        raise RuntimeError("ohittbar: retry-loopen returnerar eller kastar")

    async def _skriv_bk_verifikat(
        self,
        tenant_id: str,
        *,
        underlag_id: str,
        serie: str,
        nummer: str | None,
        datum: date,
        text: str,
        rader: list[dict[str, Any]],
    ) -> dict[str, Any]:
        # EN transaktion för huvud och rader. _scoped öppnar redan en, så ett
        # fel på någon rad rullar tillbaka hela verifikatet — ett halvskrivet
        # verifikat balanserar inte och gör varje senare periodrapport fel.
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                insert into bk_verifikat (tenant_id, underlag_id, serie, nummer, datum, text)
                values (
                    $1, $2, $3,
                    coalesce($4, (
                        select (coalesce(max(nummer::int), 0) + 1)::text
                        from bk_verifikat
                        where tenant_id = $1 and serie = $3 and nummer ~ '^[0-9]+$'
                    )),
                    $5, $6
                )
                returning *
                """,
                tenant_id,
                underlag_id,
                serie,
                nummer,
                bk_datum(datum),
                text,
            )
            verifikat_id = record["id"]
            await conn.executemany(
                """
                insert into bk_verifikat_rad (tenant_id, verifikat_id, konto, debet, kredit, text)
                values ($1, $2, $3, $4, $5, $6)
                """,
                [
                    (
                        tenant_id,
                        verifikat_id,
                        str(rad["konto"]),
                        bk_belopp(rad.get("debet"), "debet") or Decimal(0),
                        bk_belopp(rad.get("kredit"), "kredit") or Decimal(0),
                        rad.get("text", ""),
                    )
                    for rad in rader
                ],
            )
            radposter = await conn.fetch(
                """
                select konto, debet, kredit, text from bk_verifikat_rad
                where verifikat_id = $1 order by id
                """,
                verifikat_id,
            )
        post = _row(record)
        post["rader"] = [dict(r) for r in radposter]
        return post

    async def list_bk_verifikat(
        self,
        tenant_id: str,
        *,
        fran: date | None = None,
        till: date | None = None,
    ) -> list[dict[str, Any]]:
        async with self._scoped(tenant_id) as conn:
            records = await conn.fetch(
                """
                select * from bk_verifikat
                where ($1::date is null or datum >= $1)
                  and ($2::date is null or datum <= $2)
                order by datum, nummer
                """,
                bk_datum(fran),
                bk_datum(till),
            )
            # EN fråga för raderna, inte en per verifikat: en period med 200
            # verifikat hade annars blivit 201 rundturer.
            radposter = await conn.fetch(
                """
                select r.verifikat_id, r.konto, r.debet, r.kredit, r.text
                from bk_verifikat_rad r
                join bk_verifikat v on v.id = r.verifikat_id
                where ($1::date is null or v.datum >= $1)
                  and ($2::date is null or v.datum <= $2)
                order by r.id
                """,
                bk_datum(fran),
                bk_datum(till),
            )

        per_verifikat: dict[str, list[dict[str, Any]]] = {}
        for rad in radposter:
            data = dict(rad)
            per_verifikat.setdefault(str(data.pop("verifikat_id")), []).append(data)

        poster = []
        for record in records:
            post = _row(record)
            post["rader"] = per_verifikat.get(post["id"], [])
            poster.append(post)
        return poster

    async def rensa_bk_period(
        self,
        tenant_id: str,
        *,
        fran: date | None = None,
        till: date | None = None,
    ) -> int:
        # Villkoret är ORDAGRANT `list_bk_underlag`:s, `datum is null`
        # inräknat. Skrivs det snävare här raderar knappen ett annat urval än
        # vyn visade, och kvar blir just de odaterade underlagen — de som
        # grinden fällt och som listan lyfter fram.
        #
        # bk_verifikat och bk_verifikat_rad följer med via `on delete cascade`
        # (migration 045). Ingen egen delete behövs, och en sådan hade dessutom
        # kunnat lämna rader efter sig om ordningen blev fel.
        #
        # `delete`-rättigheten finns sedan migration 045 — den skrevs in från
        # rad ett just för att en kodväg som behöver den annars svarar 500 i
        # drift medan sviten är grön mot minnet.
        async with self._scoped(tenant_id) as conn:
            status = await conn.execute(
                """
                delete from bk_underlag
                where (datum is null or $1::date is null or datum >= $1)
                  and (datum is null or $2::date is null or datum <= $2)
                """,
                bk_datum(fran),
                bk_datum(till),
            )
        # asyncpg ger tillbaka kommandotaggen, "DELETE <n>".
        return int(status.rsplit(" ", 1)[-1])

    async def close(self) -> None:
        await self.pool.close()

    # -- Hjälprutan: plattformsärenden och förslag ur chatten (migration 156, 157)
    #
    # plattformsarenden och plattformsarende_handelser saknar tenant_id: de är
    # Snajps egna ärenden om plattformen. De nås OSKOPAT (ingen app.tenant_id),
    # och radskyddet i migration 156 släpper bara igenom snajp_app utan
    # tenant-kontext. En kundskopad anslutning (_scoped) ser alltså inga rader.
    # Bilden väljs aldrig ut här (den kan väga flera MB); `har_bild` räcker.

    _ARENDE_KOLUMNER = """
        a.id, a.nummer, a.status, a.rapportor_user_id, a.rapportor_namn,
        a.kund_workspace_id, a.kund_tenant_slug, a.vy, a.roll, a.besok_av_admin,
        a.sida, a.gjorde, a.hande, a.vantade, (a.bild is not null) as har_bild,
        a.testversion_url, a.created_at, a.updated_at, a.lage, a.kalla,
        coalesce(a.ingang, case when a.kalla = 'kund' then 'hjalpruta' else 'system' end) as ingang
    """
    # Ingången (migration 221): en rad som skrevs av kod före migrationen saknar den och får
    # den ur källan, samma regel som migrationens ifyllnad och `plattformsarendets_ingang`.

    async def _plattformsarenden_med_handelser(
        self, conn, arenden: list[asyncpg.Record]
    ) -> list[dict[str, Any]]:
        if not arenden:
            return []
        ider = [r["id"] for r in arenden]
        handelser = await conn.fetch(
            """
            select id, arende_id, tid, typ, status, meddelande, synlig_for_kund, aktor
              from plattformsarende_handelser
             where arende_id = any($1::uuid[])
             order by tid, id
            """,
            ider,
        )
        per_arende: dict[str, list[dict[str, Any]]] = {}
        for h in handelser:
            per_arende.setdefault(str(h["arende_id"]), []).append(_row(h))
        ut = []
        for r in arenden:
            # Lägesbilden (migration 180) är jsonb och kommer som text.
            rad = _avkoda_jsonb(_row(r), "lage")
            rad["handelser"] = per_arende.get(rad["id"], [])
            ut.append(rad)
        return ut

    async def skapa_plattformsarende(
        self, falt: dict[str, Any], *, aktor: str = "kund", synlig_for_kund: bool = True,
        ingang: str | None = None,
    ) -> dict[str, Any]:
        from .base import nytt_arendenummer, plattformsarendets_ingang

        # Ingången prövas innan något skrivs (migration 221, villkoret håller samma regel).
        ingang = plattformsarendets_ingang(aktor, ingang)
        async with self.pool.acquire() as conn:
            for forsok in range(8):
                try:
                    async with conn.transaction():
                        arende = await conn.fetchrow(
                            """
                            insert into plattformsarenden
                              (nummer, rapportor_user_id, rapportor_namn, kund_workspace_id,
                               kund_tenant_slug, vy, roll, besok_av_admin, sida, gjorde, hande,
                               vantade, bild, lage, kalla, ingang)
                            values ($1, $2::uuid, $3, $4::uuid, $5, $6, $7, $8, $9, $10, $11, $12, $13,
                                    $14::jsonb, $15, $16)
                            returning id
                            """,
                            nytt_arendenummer(),
                            str(falt["rapportor_user_id"]),
                            falt.get("rapportor_namn"),
                            str(falt["kund_workspace_id"]),
                            falt["kund_tenant_slug"],
                            falt["vy"],
                            falt["roll"],
                            bool(falt.get("besok_av_admin")),
                            falt["sida"],
                            falt["gjorde"],
                            falt["hande"],
                            falt.get("vantade") or "",
                            falt.get("bild"),
                            json.dumps(falt["lage"]) if falt.get("lage") else None,
                            # Källan (migration 183): bara kundens egna ärenden tas av dirigenten.
                            "kund" if aktor == "kund" else "system",
                            # Ingången (migration 221, uppgift 4.6).
                            ingang,
                        )
                        await conn.execute(
                            """
                            insert into plattformsarende_handelser
                              (arende_id, typ, status, meddelande, synlig_for_kund, aktor)
                            values ($1, 'skapad', 'mottagen', null, $2::boolean, $3::text)
                            """,
                            arende["id"],
                            bool(synlig_for_kund),
                            aktor,
                        )
                    break
                except asyncpg.exceptions.UniqueViolationError:
                    # Numret var taget (ett på ~234 000 per befintligt ärende).
                    if forsok == 7:
                        raise
            rad = await conn.fetchrow(
                f"select {self._ARENDE_KOLUMNER} from plattformsarenden a where a.id = $1",
                arende["id"],
            )
            return (await self._plattformsarenden_med_handelser(conn, [rad]))[0]

    async def hitta_oppet_plattformsarende(
        self, *, rapportor_user_id: str, kund_workspace_id: str, kund_tenant_slug: str, gjorde: str
    ) -> dict[str, Any] | None:
        # Riktad fråga utan händelser: synken frågar så vid varje körning med
        # fel. Indexet plattformsarenden_rapportor_idx bär rapportören.
        async with self.pool.acquire() as conn:
            rad = await conn.fetchrow(
                """
                select a.id, a.nummer, a.status from plattformsarenden a
                 where a.rapportor_user_id = $1::text::uuid
                   and a.kund_workspace_id = $2::text::uuid
                   and a.kund_tenant_slug = $3::text
                   and a.gjorde = $4::text
                   and a.status <> 'stangd'
                 order by a.created_at desc, a.id
                 limit 1
                """,
                str(rapportor_user_id),
                str(kund_workspace_id),
                kund_tenant_slug,
                gjorde,
            )
        if rad is None:
            return None
        return {"id": str(rad["id"]), "nummer": rad["nummer"], "status": rad["status"]}

    async def hamta_plattformsarende(self, arende_id: str) -> dict[str, Any] | None:
        try:
            uuid.UUID(str(arende_id))
        except ValueError:
            return None
        async with self.pool.acquire() as conn:
            rad = await conn.fetchrow(
                f"select {self._ARENDE_KOLUMNER} from plattformsarenden a where a.id = $1::uuid",
                str(arende_id),
            )
            if rad is None:
                return None
            return (await self._plattformsarenden_med_handelser(conn, [rad]))[0]

    async def hamta_plattformsarende_bild(self, arende_id: str) -> str | None:
        # Den enda frågan som väljer ut bilden: ett ärende, på adminens begäran.
        try:
            uuid.UUID(str(arende_id))
        except ValueError:
            return None
        async with self.pool.acquire() as conn:
            return await conn.fetchval(
                "select a.bild from plattformsarenden a where a.id = $1::uuid", str(arende_id)
            )

    async def rakna_upp_stopp(self, arende_id: str, *, dag: str) -> dict[str, Any] | None:
        # En enda update: i READ COMMITTED läser en väntande sats om raden efter
        # låset, så två samtidiga stopp räknas båda. `lage` är räknarna för ett
        # stoppat utskick (objekt med tal och dagar, inom 4000 byte, migration 180).
        try:
            uuid.UUID(str(arende_id))
        except ValueError:
            return None
        async with self.pool.acquire() as conn:
            lage = await conn.fetchval(
                """
                update plattformsarenden a
                   set lage = jsonb_build_object(
                         'stopp_antal', coalesce((a.lage->>'stopp_antal')::int, 0) + 1,
                         'stopp_dygn', coalesce((a.lage->>'stopp_dygn')::int, 0)
                                       + case when a.lage->>'stopp_senast' = $2::text then 0 else 1 end,
                         'stopp_idag', case when a.lage->>'stopp_senast' = $2::text
                                            then coalesce((a.lage->>'stopp_idag')::int, 0) + 1 else 1 end,
                         'stopp_forst', coalesce(a.lage->>'stopp_forst', $2::text),
                         'stopp_senast', $2::text),
                       updated_at = now()
                 where a.id = $1::uuid and a.status <> 'stangd'
                returning a.lage
                """,
                str(arende_id),
                str(dag),
            )
        if lage is None:
            return None
        return json.loads(lage) if isinstance(lage, str) else dict(lage)

    async def list_plattformsarenden(
        self, *, rapportor_user_id: str | None = None, status: str | None = None, limit: int = 200,
        kalla: str | None = None, oppna: bool = False,
    ) -> list[dict[str, Any]]:
        async with self.pool.acquire() as conn:
            rader = await conn.fetch(
                f"""
                select {self._ARENDE_KOLUMNER} from plattformsarenden a
                 where ($1::uuid is null or a.rapportor_user_id = $1::uuid)
                   and ($2::text is null or a.status = $2)
                   and ($4::text is null or a.kalla = $4)
                   and (not $5::boolean or a.status <> 'stangd')
                 order by a.created_at desc, a.id
                 limit $3
                """,
                rapportor_user_id,
                status,
                limit,
                kalla,
                bool(oppna),
            )
            return await self._plattformsarenden_med_handelser(conn, list(rader))

    async def andra_plattformsarende(
        self,
        arende_id: str,
        *,
        status: str,
        handelse: dict[str, Any],
        kraver_status: tuple[str, ...] | None = None,
        rapportor_user_id: str | None = None,
        testversion_url: str | None = None,
        satt_testversion: bool = False,
    ) -> dict[str, Any] | None:
        from .base import kontrollera_plattformsarende_status

        kontrollera_plattformsarende_status(status)
        try:
            uuid.UUID(str(arende_id))
        except ValueError:
            return None
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                # Villkoren står i samma update som bytet: två samtidiga klick
                # på "Fungerade det?" kan inte båda gå igenom.
                andrad = await conn.fetchrow(
                    """
                    update plattformsarenden
                       set status = $2,
                           updated_at = now(),
                           testversion_url = case when $5 then $6 else testversion_url end
                     where id = $1::uuid
                       and ($3::text[] is null or status = any($3::text[]))
                       and ($4::uuid is null or rapportor_user_id = $4::uuid)
                    returning id
                    """,
                    str(arende_id),
                    status,
                    list(kraver_status) if kraver_status is not None else None,
                    rapportor_user_id,
                    satt_testversion,
                    testversion_url,
                )
                if andrad is None:
                    return None
                await conn.execute(
                    """
                    insert into plattformsarende_handelser
                      (arende_id, typ, status, meddelande, synlig_for_kund, aktor)
                    values ($1, $2, $3, $4, $5, $6)
                    """,
                    andrad["id"],
                    handelse["typ"],
                    status,
                    handelse.get("meddelande"),
                    bool(handelse.get("synlig_for_kund")),
                    handelse["aktor"],
                )
            rad = await conn.fetchrow(
                f"select {self._ARENDE_KOLUMNER} from plattformsarenden a where a.id = $1",
                andrad["id"],
            )
            return (await self._plattformsarenden_med_handelser(conn, [rad]))[0]

    # -- Den kodande agentens varv (migration 183) -----------------------------
    #
    # Oskopat som plattformsärendena (radskyddet släpper bara backendens roll utan
    # tenant-kontext). jsonb-kolumnerna avkodas där de läses.

    _KA_VARV_KOLUMNER = """
        id, arende_id, varv, slag, lage, granskarvarv, gren, andringsbegaran, version, underlag,
        grind_utslag, granskare_utslag, bilder, forhandsvisning_url, kostnad_ore, eskalering,
        bas, kodkorning, granskorning, andring_sha256, forsok, main_andringsbegaran, bedomning,
        ihopslagen_version, ihopslagen_at, kunskap, skugga, skuggans_utfall, main_kontroll, slutkontroll,
        created_at, updated_at
    """

    def _ka_varv_ut(self, rad: asyncpg.Record | None) -> dict[str, Any] | None:
        from .base import KA_VARV_JSONB

        return _avkoda_jsonb(_row(rad), *KA_VARV_JSONB) if rad is not None else None

    async def skapa_ka_varv(
        self, arende_id: str, *, varv: int, slag: str = "rattning", lage: str = "underlag", skugga: bool = False,
        bedomning: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        from .base import kontrollera_ka_varv_falt

        kontrollera_ka_varv_falt({"lage": lage, "bedomning": bedomning})
        if slag not in ("rattning", "aterstallning"):
            raise ValueError(f"Okänt slag för ett varv: {slag!r}")
        try:
            uuid.UUID(str(arende_id))
        except ValueError:
            return None
        async with self.pool.acquire() as conn:
            rad = await conn.fetchrow(
                f"""
                insert into ka_varv (arende_id, varv, slag, lage, skugga, bedomning)
                select a.id, $2::int, $3::text, $4::text, $5::boolean, $6::jsonb
                  from plattformsarenden a where a.id = $1::uuid
                on conflict (arende_id, varv) do nothing
                returning {self._KA_VARV_KOLUMNER}
                """,
                str(arende_id),
                int(varv),
                slag,
                lage,
                skugga is True,
                json.dumps(bedomning) if bedomning is not None else None,
            )
        return self._ka_varv_ut(rad)

    async def andra_ka_varv(
        self, varv_id: str, *, falt: dict[str, Any], kraver_lage: tuple[str, ...] | None = None
    ) -> dict[str, Any] | None:
        from .base import KA_VARV_FALT, KA_VARV_JSONB, BedomningenArLast, kontrollera_ka_varv_falt

        kontrollera_ka_varv_falt(falt)
        try:
            uuid.UUID(str(varv_id))
        except ValueError:
            return None
        satt: list[str] = []
        varden: list[Any] = [str(varv_id), list(kraver_lage) if kraver_lage is not None else None]
        for namn in KA_VARV_FALT:  # fast ordning och fasta namn, aldrig ur anroparen
            if namn not in falt:
                continue
            varden.append(json.dumps(falt[namn]) if namn in KA_VARV_JSONB and falt[namn] is not None else falt[namn])
            typ = "::jsonb" if namn in KA_VARV_JSONB else ""
            satt.append(f"{namn} = ${len(varden)}{typ}")
        satt.append("updated_at = now()")
        try:
            async with self.pool.acquire() as conn:
                rad = await conn.fetchrow(
                    f"""
                    update ka_varv set {", ".join(satt)}
                     where id = $1::uuid and ($2::text[] is null or lage = any($2::text[]))
                    returning {self._KA_VARV_KOLUMNER}
                    """,
                    *varden,
                )
        except asyncpg.exceptions.RestrictViolationError as fel:
            # Den låsta bedömningen (uppgift 6.2): utlösaren i migration 224 nekade skrivningen.
            if getattr(fel, "constraint_name", None) == "ka_varv_bedomning_last":
                raise BedomningenArLast("Varvet bär redan agentens första bedömning, och den skrivs aldrig om.") from fel
            raise
        return self._ka_varv_ut(rad)

    async def list_ka_varv(self, *, arende_ids: list[str]) -> list[dict[str, Any]]:
        ider: list[str] = []
        for a in arende_ids:
            try:
                ider.append(str(uuid.UUID(str(a))))
            except ValueError:
                continue
        if not ider:
            return []
        async with self.pool.acquire() as conn:
            rader = await conn.fetch(
                f"select {self._KA_VARV_KOLUMNER} from ka_varv where arende_id = any($1::uuid[]) "
                "order by arende_id, varv",
                ider,
            )
        return [self._ka_varv_ut(r) for r in rader]

    async def list_ka_varv_sedan(self, *, sedan: datetime) -> list[dict[str, Any]]:
        async with self.pool.acquire() as conn:
            rader = await conn.fetch(
                f"select {self._KA_VARV_KOLUMNER} from ka_varv where updated_at >= $1::timestamptz "
                "order by updated_at, id",
                sedan,
            )
        return [self._ka_varv_ut(r) for r in rader]

    async def andra_ka_kunskap(
        self, varv_id: str, *, kunskap: dict[str, Any] | None, kraver: tuple[str | None, ...] | None = None
    ) -> dict[str, Any] | None:
        from .base import kontrollera_ka_kunskap

        kontrollera_ka_kunskap(kunskap)
        try:
            uuid.UUID(str(varv_id))
        except ValueError:
            return None
        # Inget läge skrivs som tom text i villkoret: ingen kunskapsfil.
        kravs = [k or "" for k in kraver] if kraver is not None else None
        async with self.pool.acquire() as conn:
            rad = await conn.fetchrow(
                f"""
                update ka_varv set kunskap = $2::jsonb
                 where id = $1::uuid and ($3::text[] is null or coalesce(kunskap->>'lage', '') = any($3::text[]))
                returning {self._KA_VARV_KOLUMNER}
                """,
                str(varv_id),
                json.dumps(kunskap, default=str) if kunskap is not None else None,
                kravs,
            )
        return self._ka_varv_ut(rad)

    async def list_ka_varv_med_kunskap(self, *, lagen: tuple[str, ...]) -> list[dict[str, Any]]:
        async with self.pool.acquire() as conn:
            rader = await conn.fetch(
                f"select {self._KA_VARV_KOLUMNER} from ka_varv "
                "where kunskap is not null and kunskap->>'lage' = any($1::text[]) order by updated_at, id",
                list(lagen),
            )
        return [self._ka_varv_ut(r) for r in rader]

    # -- Protokollet (migration 225, uppgift 6.3) -------------------------------
    #
    # Raden skrivs av utlösaren `ka_lardom_av_varvet` när ett varv lämnas i ett lärdomsläge, i
    # samma transaktion som skrivningen av varvet. Här läses den, och människans del skrivs.

    _KA_LARDOM_KOLUMNER = """
        id, arende_id, varv_id, nummer, varv, slutlage, skal, skugga, bedomning, losning, bortrensat,
        manniskans_vag, skillnad, atgard, created_at, updated_at
    """
    _KA_LARDOM_JSONB = ("bedomning", "losning", "manniskans_vag", "skillnad")

    def _ka_lardom_ut(self, rad: asyncpg.Record | None) -> dict[str, Any] | None:
        return _avkoda_jsonb(_row(rad), *self._KA_LARDOM_JSONB) if rad is not None else None

    async def list_ka_lardomar(
        self, *, arende_ids: list[str] | None = None, sedan: datetime | None = None,
    ) -> list[dict[str, Any]]:
        ider: list[str] | None = None
        if arende_ids is not None:
            ider = []
            for a in arende_ids:
                try:
                    ider.append(str(uuid.UUID(str(a))))
                except ValueError:
                    continue
            if not ider:
                return []
        async with self.pool.acquire() as conn:
            rader = await conn.fetch(
                f"select {self._KA_LARDOM_KOLUMNER} from ka_lardomar "
                "where ($1::uuid[] is null or arende_id = any($1::uuid[])) "
                "and ($2::timestamptz is null or created_at >= $2::timestamptz) "
                "order by arende_id, varv",
                ider,
                sedan,
            )
        return [self._ka_lardom_ut(r) for r in rader]

    async def andra_ka_lardom(self, lardom_id: str, *, falt: dict[str, Any]) -> dict[str, Any] | None:
        from ..ka.lardomar import LARDOMENS_FALT, kontrollera_falt

        kontrollera_falt(falt)
        try:
            uuid.UUID(str(lardom_id))
        except ValueError:
            return None
        satt: list[str] = []
        varden: list[Any] = [str(lardom_id)]
        for namn in LARDOMENS_FALT:  # fast ordning och fasta namn, aldrig ur anroparen
            if namn not in falt:
                continue
            jsonb = namn in self._KA_LARDOM_JSONB
            varden.append(json.dumps(falt[namn]) if jsonb and falt[namn] is not None else falt[namn])
            satt.append(f"{namn} = ${len(varden)}{'::jsonb' if jsonb else '::text'}")
        satt.append("updated_at = now()")
        async with self.pool.acquire() as conn:
            rad = await conn.fetchrow(
                f"update ka_lardomar set {', '.join(satt)} where id = $1::uuid "
                f"returning {self._KA_LARDOM_KOLUMNER}",
                *varden,
            )
        return self._ka_lardom_ut(rad)

    # -- Dirigentens inställningar (migration 212) -----------------------------
    #
    # En enda rad (id = true). Samma radskydd som varven: bara backendens roll utan
    # tenant-kontext.

    _KA_INSTALLNINGAR_KOLUMNER = "pausad, pausad_av, pausad_at, aterupptagen_at, sparr, sparr_at, updated_at"

    async def hamta_ka_installningar(self) -> dict[str, Any]:
        from .base import KA_INSTALLNINGAR_STANDARD

        async with self.pool.acquire() as conn:
            rad = await conn.fetchrow(f"select {self._KA_INSTALLNINGAR_KOLUMNER} from ka_installningar where id")
        return _row(rad) if rad is not None else dict(KA_INSTALLNINGAR_STANDARD)

    async def andra_ka_installningar(self, *, falt: dict[str, Any]) -> dict[str, Any]:
        from .base import KA_INSTALLNINGAR_FALT, kontrollera_ka_installningar

        kontrollera_ka_installningar(falt)
        namn = [n for n in KA_INSTALLNINGAR_FALT if n in falt]  # fasta namn, aldrig ur anroparen
        varden = [falt[n] for n in namn]
        kolumner = "".join(f", {n}" for n in namn)
        platser = "".join(f", ${i}" for i in range(1, len(namn) + 1))
        satt = "".join(f"{n} = excluded.{n}, " for n in namn)
        async with self.pool.acquire() as conn:
            rad = await conn.fetchrow(
                f"""
                insert into ka_installningar (id{kolumner}) values (true{platser})
                on conflict (id) do update set {satt}updated_at = now()
                returning {self._KA_INSTALLNINGAR_KOLUMNER}
                """,
                *varden,
            )
        return _row(rad)

    # -- Granskarens biljetter (migration 213) -----------------------------------
    #
    # Samma radskydd som varven: bara backendens roll utan tenant-kontext. Summorna
    # lämnar aldrig lagret: de står inte bland kolumnerna som returneras.

    _GRANSKARBILJETT_KOLUMNER = (
        "id, arende_id, tenant_id, kund_workspace_id, kund_tenant_slug, giltig_till, inlost_at, created_at"
    )

    #: K1: biljetten och sessionen gäller bara medan ärendet är öppet och kunden aktiv, så att
    #: en session dör direkt när ärendet stängs eller kunden stängs av eller pausas.
    _GRANSKARBILJETT_GALLER = (
        "exists (select 1 from plattformsarenden a"
        " where a.id = granskare_biljetter.arende_id and a.status <> 'stangd')"
        " and exists (select 1 from ss_tenants t where t.id = granskare_biljetter.tenant_id and t.active)"
    )

    async def skapa_granskarbiljett(
        self,
        *,
        arende_id: str,
        tenant_id: str,
        kund_workspace_id: str,
        kund_tenant_slug: str,
        biljett_hash: str,
        giltig_till: datetime,
    ) -> dict[str, Any]:
        async with self.pool.acquire() as conn:
            rad = await conn.fetchrow(
                f"""
                insert into granskare_biljetter
                  (arende_id, tenant_id, kund_workspace_id, kund_tenant_slug, biljett_hash, giltig_till)
                values ($1::uuid, $2::uuid, $3::uuid, $4, $5, $6)
                returning {self._GRANSKARBILJETT_KOLUMNER}
                """,
                str(arende_id),
                str(tenant_id),
                str(kund_workspace_id),
                kund_tenant_slug,
                biljett_hash,
                giltig_till,
            )
        return _row(rad)

    async def losa_in_granskarbiljett(
        self, *, biljett_hash: str, session_hash: str, nu: datetime
    ) -> dict[str, Any] | None:
        # Villkoren och skrivningen i samma sats: två samtidiga inlösningar ger en session.
        async with self.pool.acquire() as conn:
            rad = await conn.fetchrow(
                f"""
                update granskare_biljetter
                   set session_hash = $2, inlost_at = now()
                 where biljett_hash = $1 and inlost_at is null and giltig_till > $3
                   and {self._GRANSKARBILJETT_GALLER}
                returning {self._GRANSKARBILJETT_KOLUMNER}
                """,
                biljett_hash,
                session_hash,
                nu,
            )
        return _row(rad)

    async def hamta_granskarsession(self, *, session_hash: str, nu: datetime) -> dict[str, Any] | None:
        async with self.pool.acquire() as conn:
            rad = await conn.fetchrow(
                f"""
                select {self._GRANSKARBILJETT_KOLUMNER} from granskare_biljetter
                 where session_hash = $1 and inlost_at is not null and giltig_till > $2
                   and {self._GRANSKARBILJETT_GALLER}
                """,
                session_hash,
                nu,
            )
        return _row(rad)

    async def hamta_granskarens_arbetsyta(self, *, tenant_id: str, kund_workspace_id: str) -> dict[str, Any] | None:
        # Oskopad med flit, samma väg och policy som get_tenant_products (064): `workspaces`
        # bär workspace-RLS, och en kundskopad anslutning ser noll rader. Arbetsytan prövas
        # mot kunden i samma fråga, och bara de tre fälten lämnar lagret.
        try:
            arbetsyta, kund = uuid.UUID(str(kund_workspace_id)), uuid.UUID(str(tenant_id))
        except ValueError:
            return None
        async with self.pool.acquire() as conn:
            rad = await conn.fetchrow(
                "select name, products, addons from workspaces where id = $1 and ss_tenant_id = $2",
                arbetsyta,
                kund,
            )
        if rad is None:
            return None
        return {"name": rad["name"], "products": list(rad["products"] or []), "addons": list(rad["addons"] or [])}

    async def hamta_granskarens_rapportor(self, *, arende_id: str, tenant_id: str) -> dict[str, Any] | None:
        # Oskopad, genom funktionen i migration 217: snajp_app läser profiles (074) men inte
        # medlemsinsyn, och funktionen lämnar bara ärendets rapportör i ärendets arbetsyta hos
        # kunden, aldrig en annan medlems rad.
        try:
            arende, kund = uuid.UUID(str(arende_id)), uuid.UUID(str(tenant_id))
        except ValueError:
            return None
        async with self.pool.acquire() as conn:
            rad = await conn.fetchrow("select * from public.granskarens_rapportor($1, $2)", arende, kund)
        if rad is None:
            return None
        return {
            "anvandare": str(rad["anvandare"]),
            "besok_av_admin": bool(rad["besok_av_admin"]),
            "roll": rad["roll"],
            "insyn": {
                "produkter": None if rad["produkter"] is None else [str(p) for p in rad["produkter"]],
                "bara_tilldelade": bool(rad["bara_tilldelade"]),
                "far_kora_iris": bool(rad["far_kora_iris"]),
            } if rad["har_insyn"] else None,
        }

    # -- Granskarens rapporter och bilder (migration 214) -------------------------
    #
    # Samma radskydd som varven. Bilderna står inte bland kolumnerna som returneras med
    # raden: de hämtas för sig (`hamta_granskningsbilder`).

    _GRANSKNING_KOLUMNER = (
        "id, arende_id, varv, utfall, skal, rapport, modell, bilder_gallras_at, bilder_gallrade_at, created_at, "
        "(bild_bred is not null or bild_telefon is not null) as har_bilder"
    )

    def _granskning_ut(self, rad: asyncpg.Record | None) -> dict[str, Any] | None:
        return _avkoda_jsonb(_row(rad), "rapport") if rad is not None else None

    async def spara_granskning(
        self,
        *,
        arende_id: str,
        varv: int | None,
        utfall: str,
        skal: str | None,
        rapport: dict[str, Any],
        modell: str | None,
        bild_bred: str | None,
        bild_telefon: str | None,
        bilder_gallras_at: datetime,
        svarspaket: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        from .base import kontrollera_granskning

        kontrollera_granskning(utfall=utfall, skal=skal, varv=varv, rapport=rapport, svarspaket=svarspaket)
        try:
            uuid.UUID(str(arende_id))
        except ValueError:
            raise ValueError("Ärendet finns inte.") from None
        async with self.pool.acquire() as conn:
            rad = await conn.fetchrow(
                f"""
                insert into plattformsarende_granskningar
                  (arende_id, varv, utfall, skal, rapport, modell, bild_bred, bild_telefon, bilder_gallras_at,
                   svarspaket)
                select a.id, $2::int, $3, $4, $5::jsonb, $6, $7, $8, $9, $10::jsonb
                  from plattformsarenden a where a.id = $1::uuid
                returning {self._GRANSKNING_KOLUMNER}
                """,
                str(arende_id),
                varv,
                utfall,
                skal,
                json.dumps(rapport),
                modell,
                bild_bred,
                bild_telefon,
                bilder_gallras_at,
                None if svarspaket is None else json.dumps(svarspaket, ensure_ascii=False),
            )
        if rad is None:
            raise ValueError("Ärendet finns inte.")
        return self._granskning_ut(rad)  # type: ignore[return-value]

    async def hamta_svarspaket(self, arende_id: str) -> dict[str, Any] | None:
        try:
            uuid.UUID(str(arende_id))
        except ValueError:
            return None
        async with self.pool.acquire() as conn:
            varde = await conn.fetchval(
                """
                select svarspaket from plattformsarende_granskningar
                 where arende_id = $1::uuid
                 order by created_at desc, id
                 limit 1
                """,
                str(arende_id),
            )
        if isinstance(varde, str):
            varde = json.loads(varde)
        return varde if isinstance(varde, dict) else None

    async def list_granskningar(self, arende_id: str) -> list[dict[str, Any]]:
        try:
            uuid.UUID(str(arende_id))
        except ValueError:
            return []
        async with self.pool.acquire() as conn:
            rader = await conn.fetch(
                f"""
                select {self._GRANSKNING_KOLUMNER} from plattformsarende_granskningar
                 where arende_id = $1::uuid
                 order by created_at desc, id
                """,
                str(arende_id),
            )
        return [self._granskning_ut(r) for r in rader]  # type: ignore[misc]

    async def senaste_granskningar(self, arende_ids: list[str]) -> dict[str, dict[str, Any]]:
        ids: list[str] = []
        for arende_id in arende_ids:
            try:
                ids.append(str(uuid.UUID(str(arende_id))))
            except ValueError:
                continue
        if not ids:
            return {}
        # En fråga för hela listan, inte en per ärende. Bilderna läses aldrig här:
        # kolumnlistan bär bara `har_bilder`.
        async with self.pool.acquire() as conn:
            rader = await conn.fetch(
                f"""
                select distinct on (arende_id) {self._GRANSKNING_KOLUMNER}
                  from plattformsarende_granskningar
                 where arende_id = any($1::uuid[])
                 order by arende_id, created_at desc, id
                """,
                ids,
            )
        ut: dict[str, dict[str, Any]] = {}
        for r in rader:
            rad = self._granskning_ut(r)
            if rad is not None:
                ut[str(rad["arende_id"])] = rad
        return ut

    async def hamta_granskningsbilder(self, granskning_id: str) -> dict[str, Any] | None:
        try:
            uuid.UUID(str(granskning_id))
        except ValueError:
            return None
        async with self.pool.acquire() as conn:
            rad = await conn.fetchrow(
                "select bild_bred, bild_telefon from plattformsarende_granskningar where id = $1::uuid",
                str(granskning_id),
            )
        return None if rad is None else {"bred": rad["bild_bred"], "telefon": rad["bild_telefon"]}

    async def gallra_granskningsbilder(self, *, nu: datetime) -> dict[str, int]:
        # En uppdatering, inte en radering: rapporten står kvar och backendens roll har
        # ingen rätt att radera (migration 214).
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                hade = await conn.fetch(
                    """
                    with mal as (
                      select id, (bild_bred is not null or bild_telefon is not null) as hade
                        from plattformsarende_granskningar
                       where bilder_gallrade_at is null and bilder_gallras_at <= $1
                       for update
                    )
                    update plattformsarende_granskningar g
                       set bild_bred = null, bild_telefon = null, bilder_gallrade_at = $1
                      from mal
                     where g.id = mal.id
                    returning mal.hade
                    """,
                    nu,
                )
                kvar = await conn.fetchval(
                    """
                    select count(*) from plattformsarende_granskningar
                     where bild_bred is not null or bild_telefon is not null
                    """
                )
        return {"gallrade": sum(1 for r in hade if r["hade"]), "kvar": int(kvar or 0)}

    async def skapa_kb_forslag(
        self,
        tenant_id: str,
        *,
        title: str,
        content: str,
        category: str,
        kalla: str,
        kalla_ref: str | None = None,
        skapad_av: str | None = None,
    ) -> dict[str, Any]:
        from .base import KB_FORSLAG_KALLOR

        if kalla not in KB_FORSLAG_KALLOR:
            raise ValueError(f"Okänd källa för ett förslag: {kalla!r}")
        async with self._scoped(tenant_id) as conn:
            record = await conn.fetchrow(
                """
                insert into ss_kb_forslag
                  (tenant_id, skanning_id, title, content, category, kalla, kalla_ref, skapad_av)
                values ($1, null, $2, $3, $4, $5, $6, $7::uuid)
                returning *
                """,
                tenant_id, title, content, category, kalla, kalla_ref, skapad_av,
            )
        return _forslag_rad(record)
