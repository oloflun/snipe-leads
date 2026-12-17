#!/usr/bin/env python3
"""Synk av körningar och supportärenden mellan development och main.

    python scripts/railway_synk.py                    # torrkörning: vad som skulle ändras
    python scripts/railway_synk.py --apply            # synka main → development (kräver första synken)
    python scripts/railway_synk.py --apply --forsta   # första synken: allt åt båda hållen, development vinner

Antons beslut 2026-10-17 (docs/BESLUT.md), som ersätter tvåvägssynken från
2026-10-10: första synken för över alla körningar från development till main.
Därefter är main sanningen och speglas till development; körningar gjorda i
development flyttas aktivt till main med Flytta till main (admin_flytt).
Provkörningar (is_test, prospekt med origin 'test'/'example' och allt under
dem) synkas aldrig.

## Regler per rad (tabellerna i SYNK, nyckeln är primärnyckeln)

* Finns i båda och är lika: inget.
* Finns i båda och skiljer sig: main vinner (första synken: development).
* Finns bara i main: kopieras till development.
* Finns bara i development: står kvar tills den flyttas, utom när main har
  raderat den (main:s `synk_raderingar`, migration 111), då raderas den.
  Första synken kopierar den till main.
* Provkörningar och rader hos en kund som bara finns i en av miljöerna rörs
  aldrig.

## Jämförelsen (Anton 2026-12-13)

Varje rads innehåll jämförs med en md5 i båda databaserna. En tung tabell
(stora fält över TUNG_TOAST_BYTE, i dag agent_runs) jämförs först på
synk_andrad_at, och innehållet läses bara för raderna vars stämplar skiljer
sig: samma stämpel betyder samma innehåll (se stampellage). Det sparar ~1 GB
läsning per databas och synk. `--fullstandig` läser allt som förut.

## Development före main (Anton 2026-11-16)

En migration körs i development vid pushen och i main först vid releasen
(.github/workflows/migrera.yml). Synken körs ändå: development får ligga
före main. Raderna jämförs då på de kolumner båda miljöerna har, en rad som
skrivs över behåller sina värden i developments egna kolumner, och en ny rad
får kolumnernas standardvärden. Main före development, en kolumn som bara
finns i main eller en gemensam kolumn med olika typ stoppar synken som förut.
Första synken (som skriver till main) kräver fortfarande samma schema.

## Utskicken

Development skickar inget i det här läget (`mirror_meta.lage = 'envags'`,
`scheduler.skickas_har`): en spegelrad som development skickade hade fått
tillbaka main:s status vid nästa synk och kunnat gå ut igen. Första synken
skriver därför om `godkand_i` från development till main på de köade
utkasten, så att main skickar dem.
* Ett inkommande mejl som bara finns i main men vars provider_message_id redan
  finns i development (båda miljöerna läste samma brevlåda före synken)
  kopieras inte: development har redan mejlet.

Första synken raderar ingenting: det som bara finns i main (kundmejl som kom in
efter den senaste speglingen) kopieras till development. Före första synken
sparas en kopia av varje synkad tabell i schemat `synk_kopia_<tid>` i båda
databaserna.

## Skrivningen

Replica-läge på målet: främmande nycklar och triggrar är av, så den kopierade
`synk_andrad_at` står kvar och raderingstriggern loggar inte synkens egna
raderingar. Varje rad skrivs som radera + infoga ur radens JSON
(jsonb_populate_record), med en savepoint per rad: en rad som krockar med ett
unikt villkor rapporteras och hoppas över, resten går igenom.

## Var den körs (docs/compliance/synkflytt-plan.md, 2026-11-18)

Från GitHub Actions (synk.yml) eller en utvecklardator läses anslutningarna som
förut: .env.deploy, och för värden som saknas där miljövariablerna
RAILWAY_<MILJÖ>_PG_* (Actions smala hemligheter).

Inne hos Railway (tjänsten `synk` i miljön main, upplägg A) läses de ur
SYNK_MAIN_PG_URL (läsrollen synk_las över mains privata nät, migration 122)
och SYNK_DEVELOPMENT_PG_URL (developments publika port, med TLS). Då gäller
spärrarna i kontrollera_anslutningar och main_kan_skriva före första
frågan: fel miljö, samma databas på båda sidor, developments värd på mains
privata nät (där pekar postgres.railway.internal på produktionen), sträcka
utan TLS, --forsta, eller en main-anslutning som kan skriva.

Med --apply tar synken ett rådgivande lås på development (LAS): två synkar
skriver aldrig samtidigt, och den som inte får låset avslutar utan att göra
något. Försök och utfall skrivs i developments mirror_meta (senaste_forsok_at,
senaste_utfall, senaste_antal: bara tid, utfall och antal per tabell), även när
körningen avbryts, så att flödet går att följa.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))

import psycopg2  # noqa: E402
import psycopg2.extras  # noqa: E402

import begransning_spegel  # noqa: E402
from railway_migrate import dsn  # noqa: E402
from railway_provision import env_read  # noqa: E402

DEV, MAIN = "development", "main"

#: Anslutningarna inne hos Railway (tjänsten synk i miljön main). Inget
#: RAILWAY_-prefix: Railway sätter egna variabler med det prefixet.
URL_MAIN, URL_DEV = "SYNK_MAIN_PG_URL", "SYNK_DEVELOPMENT_PG_URL"

#: Rådgivande lås på development: en synk åt gången, oavsett var den körs.
LAS = "snajp:railway_synk"

_TEST_PROSPEKT = "select id from public.prospects where origin in ('test', 'example')"
_TEST_TRADAR = (
    "select t.id from public.outreach_threads t join public.prospects p on p.id = t.prospect_id "
    "where p.origin in ('test', 'example')"
)
_TEST_ARENDEN = "select id from public.ss_tickets where is_test"
_TEST_MEJL = "select id from public.ss_emails where is_test"

#: Tabell → villkoret som gör en rad till en provkörning (aldrig synkad).
#: Ordningen spelar ingen roll i replica-läge men följer föräldrar → barn.
SYNK: dict[str, str] = {
    "ss_customers": "false",
    "ss_customer_identifiers": "false",
    "ss_tickets": "x.is_test",
    "ss_conversations": f"x.ticket_id in ({_TEST_ARENDEN})",
    "ss_messages": f"x.conversation_id in (select c.id from public.ss_conversations c where c.ticket_id in ({_TEST_ARENDEN}))",
    "ss_emails": "x.is_test",
    "ss_email_attachments": f"x.email_id in ({_TEST_MEJL})",
    "ss_classifications": f"x.email_id in ({_TEST_MEJL})",
    "ss_decision_log": f"x.email_id in ({_TEST_MEJL})",
    "ss_drafts": f"(x.email_id in ({_TEST_MEJL}) or x.ticket_id in ({_TEST_ARENDEN}))",
    "ss_human_reviews": "false",
    "ss_agent_metrics": f"x.ticket_id in ({_TEST_ARENDEN})",
    "customer_memory": "false",
    "agent_suggestions": "false",
    "prospects": "x.origin in ('test', 'example')",
    "prospect_sources": f"x.prospect_id in ({_TEST_PROSPEKT})",
    "prospect_status_logg": f"x.prospect_id in ({_TEST_PROSPEKT})",
    "outreach_threads": f"x.prospect_id in ({_TEST_PROSPEKT})",
    "outreach_messages": f"x.thread_id in ({_TEST_TRADAR})",
    "send_queue": f"x.thread_id in ({_TEST_TRADAR})",
    # En skyddad uteslutningslista (migration 200) speglas aldrig: kundens
    # kundlista ska inte finnas i testmiljön, inte heller som antal och titel.
    # Kolumnen läses ur radens JSON, så att villkoret går också mot en miljö
    # där migrationen inte körts än. Summorna och saltet (uteslutning_summor,
    # uteslutning_salt) står med flit inte här: det som inte står i SYNK
    # kopieras inte (tests/test_railway_synk.py).
    "lead_lists": "(x.is_test or coalesce((to_jsonb(x.*) ->> 'skyddad')::boolean, false))",
    "lead_list_items": "x.list_id in (select id from public.lead_lists where is_test)",
    "lead_samtal": f"x.prospect_id in ({_TEST_PROSPEKT})",
    "lead_anteckningar": f"x.prospect_id in ({_TEST_PROSPEKT})",
    "lead_uppgifter": f"x.prospect_id in ({_TEST_PROSPEKT})",
    # Konversationernas händelser och notiser (migration 149).
    "lead_handelser": f"x.prospect_id in ({_TEST_PROSPEKT})",
    # Mötet som post och förhandlingen om tid (migration 179).
    "lead_moten": f"x.prospect_id in ({_TEST_PROSPEKT})",
    "lead_mote_tider": f"x.mote_id in (select m.id from public.lead_moten m where m.prospect_id in ({_TEST_PROSPEKT}))",
    "suppressions": "false",
    "leads_job_ledger": "x.is_test",
    "agent_runs": "x.is_test",
}

# -- Main är sanningen i allt (Antons beslut 2026-12-07, docs/BESLUT.md) ----------
#
# Development ska visa samma kunder, inställningar, siffror och leads som main,
# så att en ändring kan provas på en riktig kunds konto utan att nå kunden.
# Tre saker ändrades:
#
# * Kunderna: varje kund i main speglas, inte bara de som redan fanns i båda
#   miljöerna. Tidigare fick development aldrig kunder som skapats i main efter
#   seedningen 2026-10-04.
# * Kundens uppsättning: tabellerna i KONFIG (inställningar, kunskapsbas, CRM,
#   produkter m.m.) speglas som körningarna i SYNK.
# * Ändringar i development är tillfälliga: en rad som ändrats eller skapats i
#   development står kvar i TTL_TIMMAR (räknat från ändringen), eller så länge
#   kunden har en förlängning i developments `spegel_behall`
#   (scripts/spegel_behall.py, högst MAX_BEHALL_DAGAR). Därefter skriver main
#   över den, eller raderar den om den bara finns i development. En kund som
#   bara finns i development raderas på samma sätt. "Flytta till main"
#   (admin_flytt) fungerar som förut inom fönstret.

#: Hur länge en ändring i development står kvar utan förlängning.
TTL_TIMMAR = 48
#: Längsta förlängning som spegel_behall.py tar emot.
MAX_BEHALL_DAGAR = 14

#: Kundens uppsättning: speglas main → development. Villkoret är som i SYNK
#: (ingen av tabellerna har provrader).
KONFIG: dict[str, str] = {t: "false" for t in (
    "ss_tenants",
    # Arbetsytan och dess nyckel mot backenden (2026-12-07): utan dem syns en
    # ny main-kund inte i Byt kund, och arbetsytan kan inte anropa sin kund.
    "workspaces", "workspace_tenant_keys",
    "ss_customer_details", "ss_customer_contacts", "ss_category_rules", "ss_channel_configs",
    "ss_gallringspolicy", "ss_sending_domains",
    "ss_knowledge_base", "ss_kb_version", "ss_kb_forslag", "ss_kb_skanningar",
    "agent_configs", "agent_context_docs", "agent_feedback",
    "ab_variants", "ab_results", "offers", "lead_vyer",
    "crm_bolag", "crm_personer", "crm_affarer", "crm_affarssteg", "crm_aktiviteter",
    "crm_anteckningar", "crm_bilagor", "crm_externa_id", "crm_handelser", "crm_sparrar", "crm_uppgifter",
    "bk_underlag", "bk_verifikat", "bk_verifikat_rad",
    # Tabeller från planen 2026-12-04 (migration 186–205). De finns i main
    # först efter releasen; till dess hoppas de över (tabellen saknas i main).
    # medlemsinsyn (migration 196) står i EJ_SPEGLAS: den saknar tenant_id.
    "ss_avsandare", "leads_produkter", "leads_upplagg", "leads_tester",
)}
#: Kunskapsbaserna för Snajps egna kunder (`snajp`, chatten på snajp.se, och hjälpens
#: kund `snajp-hjalp`) ägs av filerna och synkas av varje miljös api vid uppstart
#: (snajp-support/app/tenants/egen_kb.py). Development bär då grenens artiklar, och en
#: spegling hade lagt tillbaka mains äldre rader och raderat developments efter
#: fönstret. Villkoret läses på båda sidor (rader, stamplar), så raderna varken
#: kopieras eller raderas. Sluggarna är egen_kb:s; hjälpens är förvalet i
#: Settings.hjalp_tenant_slug.
KONFIG["ss_knowledge_base"] = (
    "x.tenant_id in (select t.id from public.ss_tenants t where t.slug in ('snajp', 'snajp-hjalp'))"
)

#: Kundens nyckelkolumn, där den inte heter tenant_id.
TENANTKOLUMN: dict[str, str] = {"ss_tenants": "id", "workspaces": "ss_tenant_id", "workspace_tenant_keys": "ss_tenant_id"}

#: KONFIG-tabeller utan synk_andrad_at (migration 206 täcker dem inte): main
#: skriver över en ändring i development vid nästa synk, utan 48-timmarsfönster.
UTAN_FONSTER = {"workspaces", "workspace_tenant_keys"}

#: Kundtabeller som ALDRIG speglas, med skälet. En kundtabell i main som varken
#: står här, i SYNK eller i KONFIG ger en varning vid varje synk.
EJ_SPEGLAS: dict[str, str] = {
    # Hemligheter och kopplingar: development ska aldrig kunna läsa en kunds
    # brevlåda, anropa kundens system eller logga in med kundens nycklar.
    "ss_mailboxes": "inkorgens lösenord", "ss_integrations": "krypterade hemligheter",
    "ss_channel_connections": "krypterade hemligheter", "kalenderkopplingar": "kalenderns token",
    "kalender_tillstand": "kalenderns synkläge", "crm_anslutningar": "kundens externa CRM",
    "crm_webhooks": "kundens webhookadresser", "ss_api_keys": "API-nycklar",
    # Utskick och spår som bara gäller den miljö de skapades i.
    "kalender_utskick": "utskick", "notis_utskick": "utskick", "crm_webhook_leveranser": "utskick",
    "crm_idempotens": "miljöns egen", "crm_synkkorningar": "miljöns egen",
    "ss_channel_contacts": "kanalens kontakter, hör till kopplingen",
    "ss_channel_inbound_seen": "miljöns egen", "ss_chat_state": "miljöns egen",
    "kvitto_mejl_lasta": "miljöns egen", "dev_flytt_ko": "miljöns egen",
    "ss_avregistreringslankar": "avregistreringens koder hör till main",
    "ss_demolankar": "demolänkens koder", "ss_demolank_handelser": "demolänkens besök",
    # Loggar och cache.
    "audit_logs": "logg", "platform_events": "logg", "ss_gallringslogg": "logg",
    "leads_sidcache": "cache", "agent_evals": "mätningar",
    # Den skyddade kundlistan (P10) och dess summor speglas aldrig.
    "uteslutning_summor": "skyddad lista", "uteslutning_salt": "skyddad lista",
    "ss_supportatkomst": "kundens eget beslut om Snajps åtkomst",
    # Medlemmarnas insyn hänger på workspace_id och auth.users, inte på
    # tenant_id. Arbetsytor och användare speglas inte, så raderna hade pekat
    # på medlemmar som inte finns i development. Den stod i KONFIG och fällde
    # synken (x.tenant_id saknas) när migration 196 kördes i main 2026-12-06.
    "medlemsinsyn": "medlemmarnas insyn, hör till arbetsytan och dess användare",
}

#: Allt som speglas efter första synken.
SPEGLAS: dict[str, str] = {**SYNK, **KONFIG}


def pk(cur, tabell: str) -> list[str]:
    cur.execute(
        """select a.attname from pg_index i
           join pg_attribute a on a.attrelid = i.indrelid and a.attnum = any(i.indkey)
           where i.indrelid = ('public.' || %s)::regclass and i.indisprimary order by a.attnum""",
        (tabell,),
    )
    return [r[0] for r in cur.fetchall()]


def nyckeluttryck(kolumner: list[str]) -> str:
    return "concat_ws('|', " + ", ".join(f"x.{k}::text" for k in kolumner) + ")"


def nyckelvillkor(cur, tabell: str, kolumner: list[str]) -> tuple[str, str]:
    """(villkor för en nyckel, villkor för en lista nycklar) i skriv.

    Med en nyckelkolumn jämförs kolumnen mot sin egen typ, så att
    primärnyckelns index används. concat_ws('|', x.id::text) = … kan inte
    använda något index, och varje rad blev en läsning av hela tabellen:
    synken efter en veckas uppehåll (2026-10-30, ~5 000 rader) hann inte klart
    på 15 minuter och avbröts mitt i outreach_threads. Sammansatta nycklar
    behåller uttrycket; nycklarnas textform är densamma i båda fallen."""
    if len(kolumner) != 1:
        uttryck = nyckeluttryck(kolumner)
        return f"{uttryck} = %s", f"{uttryck} = any(%s)"
    cur.execute(
        "select format_type(atttypid, atttypmod) from pg_attribute "
        "where attrelid = ('public.' || %s)::regclass and attname = %s",
        (tabell, kolumner[0]),
    )
    typ = cur.fetchone()[0]
    kolumn = f"x.{kolumner[0]}"
    return f"{kolumn} = %s::{typ}", f"{kolumn} = any(%s::{typ}[])"


def schemalage(dev: set[str], main: set[str]) -> tuple[list[str], list[str]]:
    """Ren funktion: (migrationer bara i development, migrationer bara i main).

    Development får ligga FÖRE main (Anton 2026-11-16, docs/BESLUT.md): en
    migration körs i development vid pushen och i main först vid releasen, och
    kravet på exakt samma version stoppade synken hela den tiden (sex dagar
    2026-11-10 till 16). Main före development går inte: då finns kolumner i
    main som spegeln inte kan ta emot.

    Jämförelsen görs mot den högsta versionen i varje miljö, som den gamla
    spärren (max(version)), och inte som mängder: developments liggare bär
    äldre poster under namn som sedan bytts (056, 066, 092), och de är inget
    schema som skiljer. Den verkliga säkerheten är kolumnkontrollen per
    tabell (jamfor_kolumner)."""
    if not dev or not main:
        return sorted(dev), sorted(main)
    hogst_dev, hogst_main = max(dev), max(main)
    return sorted(v for v in dev if v > hogst_main), sorted(v for v in main if v > hogst_dev)


def tabellkolumner(cur, tabell: str) -> dict[str, tuple[str, bool]]:
    """Kolumn → (typ, genererad), i tabellens ordning. Tom när tabellen saknas."""
    cur.execute("select to_regclass('public.' || %s) is not null", (tabell,))
    if not cur.fetchone()[0]:
        return {}
    cur.execute(
        "select attname, format_type(atttypid, atttypmod), attgenerated <> '' from pg_attribute "
        "where attrelid = ('public.' || %s)::regclass and attnum > 0 and not attisdropped order by attnum",
        (tabell,),
    )
    return {namn: (typ, bool(genererad)) for namn, typ, genererad in cur.fetchall()}


def jamfor_kolumner(
    dev: dict[str, tuple[str, bool]], main: dict[str, tuple[str, bool]]
) -> tuple[list[str], list[str], list[str]]:
    """Ren funktion: (kolumner bara i development, bara i main, gemensamma
    med olika typ). Development före main ger bara den första listan."""
    bara_dev = [k for k in dev if k not in main]
    bara_main = [k for k in main if k not in dev]
    olika = [k for k in dev if k in main and dev[k][0] != main[k][0]]
    return bara_dev, bara_main, olika


def rader(
    cur, tabell: str, kolumner: list[str], tenants: list[str], utan: list[str] | None = None
) -> dict[str, dict]:
    """Nyckel → {andrad, hash, pmid} för de rader som får synkas. Själva raden
    hämtas först när den skrivs (skriv): alla körningar med spår på en gång
    tog slut på minnet 2026-10-17. Saknas synk_andrad_at (migration 111 inte
    körd, bara i torrkörning) blir tiden null.

    `utan` är kolumner som bara finns i den här miljön (development före
    main): de hålls utanför jämförelsen, annars hade varje rad sett ändrad ut
    och skrivits om vid varje synk."""
    cur.execute("select to_regclass('public.' || %s) is not null", (tabell,))
    if not cur.fetchone()[0]:
        return {}  # tabellen finns bara i den andra miljön: inget att jämföra
    cur.execute(
        "select exists (select 1 from information_schema.columns where table_schema = 'public' "
        "and table_name = %s and column_name = 'synk_andrad_at')", (tabell,),
    )
    andrad = "x.synk_andrad_at" if cur.fetchone()[0] else "null::timestamptz"
    tk = TENANTKOLUMN.get(tabell, "tenant_id")
    villkor = SPEGLAS[tabell]
    if utan:
        cur.execute(
            f"""select {nyckeluttryck(kolumner)}, {andrad},
                       {_HASH},
                       to_jsonb(x)->>'provider_message_id', x.{tk}::text
                  from public.{tabell} x
                 where x.{tk} = any(%s::uuid[]) and not coalesce(({villkor}), false)""",
            (list(utan), tenants),
        )
    else:
        cur.execute(
            f"""select {nyckeluttryck(kolumner)}, {andrad},
                       md5((to_jsonb(x) - 'synk_andrad_at')::text), to_jsonb(x)->>'provider_message_id',
                       x.{tk}::text
                  from public.{tabell} x
                 where x.{tk} = any(%s::uuid[]) and not coalesce(({villkor}), false)""",
            (tenants,),
        )
    return {k: {"andrad": a, "hash": h, "pmid": pm, "tenant": tn} for k, a, h, pm, tn in cur.fetchall()}


# -- Jämförelsen på stämpeln för tunga tabeller (Anton 2026-12-13) -----------------
#
# rader() läser hela radens innehåll (to_jsonb) i båda databaserna vid varje
# synk. För agent_runs är det ~1 GB stora fält (TOAST) per databas, var tionde
# minut: Postgres höll då hela tabellen i minnet dygnet runt, och minnet var
# hälften av Railway-räkningen (december 2026, ~20 USD i månaden).
#
# En tung tabell jämförs därför i två steg. Först nyckel och synk_andrad_at
# för varje rad, vilket bara läser radernas korta del. Sedan läses innehållet
# (samma md5 som rader()) bara för raderna vars stämplar skiljer sig eller
# saknas. Det är lika träffsäkert som att läsa allt, därför att samma stämpel
# betyder samma innehåll:
#
# * triggern synk_markera (migration 111/206) sätter stämpeln vid varje insert
#   och update i båda databaserna, och kontrolleras före varje synk
#   (stampellage): saknas den eller är den avslagen i någon av databaserna
#   läses hela tabellen som förut;
# * det enda som skriver utan trigger är synken själv (replica-läge), och den
#   kopierar main:s rad med main:s stämpel, så en rad med samma stämpel i båda
#   är main:s rad och ingen har skrivit i den sedan.
#
# Rader som bara finns i den ena miljön behöver inget innehåll alls (planera
# läser bara stämpeln för dem). `--fullstandig` läser allt som förut.

#: En tabell vars stora fält (TOAST) är större än så här i någon av
#: databaserna jämförs på stämpeln. Under gränsen läses allt som förut: det
#: kostar lite och är exakt den gamla jämförelsen.
TUNG_TOAST_BYTE = 50 * 1024 * 1024

#: Hashvärdet för en rad som har samma stämpel i båda miljöerna.
STAMPEL_LIKA = "samma synk_andrad_at"

#: Hashuttrycket, samma i rader() och hashar().
_HASH = "md5(((to_jsonb(x) - 'synk_andrad_at') - %s::text[])::text)"


def stampellage(dc, mc, tabell: str) -> tuple[bool, str | None]:
    """(jämförs på stämpeln, varning). Stämpeln används bara när tabellen är
    tung och båda databaserna har kolumnen och en påslagen synk_markera."""
    storst, saknas = 0, []
    for c, namn in ((dc, DEV), (mc, MAIN)):
        c.execute(
            """select coalesce(pg_total_relation_size(nullif(c.reltoastrelid, 0)), 0),
                      exists (select 1 from pg_attribute a where a.attrelid = c.oid
                               and a.attname = 'synk_andrad_at' and not a.attisdropped),
                      exists (select 1 from pg_trigger g where g.tgrelid = c.oid
                               and g.tgname = 'synk_markera' and g.tgenabled in ('O', 'A'))
                 from pg_class c where c.oid = ('public.' || %s)::regclass""",
            (tabell,),
        )
        toast, stampel, trigger = c.fetchone()
        storst = max(storst, toast or 0)
        if not (stampel and trigger):
            saknas.append(namn)
    if storst < TUNG_TOAST_BYTE:
        return False, None
    if saknas:
        return False, (f"{tabell} är tung men saknar synk_andrad_at eller en påslagen synk_markera i "
                       f"{', '.join(saknas)}: hela tabellen läses")
    return True, None


def stamplar(cur, tabell: str, kolumner: list[str], tenants: list[str]) -> dict[str, dict]:
    """Som rader(), men utan innehållet: nyckel → {andrad, hash: None, pmid,
    tenant}. Läser bara kolumnerna frågan nämner, aldrig to_jsonb(x), så att
    de stora fälten inte hämtas."""
    tk = TENANTKOLUMN.get(tabell, "tenant_id")
    villkor = SPEGLAS[tabell]
    cur.execute(
        "select exists (select 1 from information_schema.columns where table_schema = 'public' "
        "and table_name = %s and column_name = 'provider_message_id')", (tabell,),
    )
    pmid = "x.provider_message_id::text" if cur.fetchone()[0] else "null::text"
    cur.execute(
        f"""select {nyckeluttryck(kolumner)}, x.synk_andrad_at, {pmid}, x.{tk}::text
              from public.{tabell} x
             where x.{tk} = any(%s::uuid[]) and not coalesce(({villkor}), false)""",
        (tenants,),
    )
    return {k: {"andrad": a, "hash": None, "pmid": pm, "tenant": tn} for k, a, pm, tn in cur.fetchall()}


def att_jamfora(dev: dict[str, dict], main: dict[str, dict]) -> list[str]:
    """Ren funktion: nycklarna i båda miljöerna vars innehåll måste läsas,
    alltså de vars stämplar skiljer sig eller saknas på någon sida."""
    return sorted(
        k for k in dev.keys() & main.keys()
        if dev[k]["andrad"] is None or main[k]["andrad"] is None or dev[k]["andrad"] != main[k]["andrad"]
    )


#: Nycklar per fråga i hashar.
HASHPARTI = 500


def hashar(cur, tabell: str, kolumner: list[str], nycklar: list[str], utan: list[str] | None = None) -> dict[str, str]:
    """Nyckel → innehållets md5 (samma uttryck som rader()) för de nycklar
    som ges, ett parti om HASHPARTI åt gången."""
    if not nycklar:
        return {}
    _, flera = nyckelvillkor(cur, tabell, kolumner)
    ut: dict[str, str] = {}
    for i in range(0, len(nycklar), HASHPARTI):
        cur.execute(
            f"select {nyckeluttryck(kolumner)}, {_HASH} from public.{tabell} x where {flera}",
            (list(utan or []), nycklar[i:i + HASHPARTI]),
        )
        ut.update(dict(cur.fetchall()))
    return ut


def satt_hashar(dev: dict[str, dict], main: dict[str, dict], lasta: list[str],
                hd: dict[str, str], hm: dict[str, str]) -> None:
    """Ren funktion: fyller i hash för raderna i båda miljöerna, så att
    planera kan användas oförändrad. En läst rad får sitt innehålls md5 (en
    rad som försvunnit mellan frågorna får ett värde som skiljer sig, och
    skrivs om eller hoppas över av skriv), en rad med samma stämpel får
    STAMPEL_LIKA på båda sidor."""
    lasta_ = set(lasta)
    for k in dev.keys() & main.keys():
        if k in lasta_:
            dev[k]["hash"] = hd.get(k, "saknas i development")
            main[k]["hash"] = hm.get(k, "saknas i main")
        else:
            dev[k]["hash"] = main[k]["hash"] = STAMPEL_LIKA


def raderingar(cur, tabell: str) -> dict[str, datetime]:
    cur.execute("select to_regclass('public.synk_raderingar') is not null")
    if not cur.fetchone()[0]:
        return {}
    cur.execute("select nyckel, raderad_at from public.synk_raderingar where tabell = %s", (tabell,))
    return dict(cur.fetchall())


def planera(
    dev: dict[str, dict], main: dict[str, dict], rad_main: dict[str, datetime], *, forsta: bool,
    kvar=None,
) -> dict[str, list]:
    """Ren funktion: nycklarna som ska skrivas och raderas i varje miljö.
    Main skrivs bara av första synken; därefter är main sanningen.

    `kvar(rad)` säger om en developmentrad ligger inom sitt fönster (ändrad
    inom TTL_TIMMAR eller kunden förlängd, 2026-12-07). Med `kvar` står en
    ändring gjord i development kvar tills fönstret gått ut, och en rad som
    bara finns i development raderas när det gått ut. Utan `kvar` gäller den
    gamla regeln: main vinner varje skillnad direkt och developments egna
    rader står kvar tills de flyttas."""
    plan: dict[str, list] = {"till_main": [], "till_dev": [], "radera_main": [], "radera_dev": []}
    for k in dev.keys() | main.keys():
        d, m = dev.get(k), main.get(k)
        if d and m:
            if d["hash"] != m["hash"]:
                if forsta:
                    plan["till_main"].append(k)
                elif kvar is not None and _nyare(d, m) and kvar(d):
                    continue  # ändrad i development efter main, inom fönstret
                else:
                    plan["till_dev"].append(k)
        elif d:
            if forsta:
                plan["till_main"].append(k)
            elif k in rad_main:
                plan["radera_dev"].append(k)
            elif kvar is not None and not kvar(d):
                plan["radera_dev"].append(k)
            # annars: gjord i development, står kvar (eller flyttas till main)
        else:
            plan["till_dev"].append(k)
    return plan


def _nyare(d: dict, m: dict) -> bool:
    """Är developmentraden ändrad efter main-raden? Utan tid i main (tabellen
    saknar synk_andrad_at där) räknas en tid i development som nyare."""
    if d.get("andrad") is None:
        return False
    return m.get("andrad") is None or d["andrad"] > m["andrad"]


def fonster(nu: datetime, behall: dict, ttl_timmar: int = TTL_TIMMAR):
    """Ren funktion: kvar(rad) för planera. En rad står kvar om den ändrats
    inom ttl_timmar, eller om dess kund (eller alla kunder, nyckeln None) är
    förlängd till en tid som inte passerats."""
    grans = nu - timedelta(hours=ttl_timmar)
    alla = behall.get(None)

    def kvar(rad: dict) -> bool:
        if alla and alla > nu:
            return True
        egen = behall.get(rad.get("tenant"))
        if egen and egen > nu:
            return True
        andrad = rad.get("andrad")
        return andrad is not None and andrad > grans

    return kvar


#: Rader per parti i skriv: en hämtning, en borttagning och en insert.
PARTI = 100

#: Egna kolumner som bara gäller så länge en annan kolumn är oförändrad
#: (granskningen 2026-12-06, K5). Kontaktens källa (migration 203) hör till
#: adressen: skriver synken över contact_email från main behålls källan, tiden
#: och profilen bara om målets adress är densamma som källans.
BUNDNA_EGNA: dict[str, dict[str, str]] = {
    "prospects": {
        "kontakt_kalla": "contact_email",
        "kontakt_hamtad_at": "contact_email",
        "kontakt_profil_url": "contact_email",
    },
}


def skriv(
    kalla, cur, tabell: str, kolumner: list[str], nycklar: list[str], radera: list[str], *,
    ersatt_krockar: bool = False, egna: list[str] | None = None,
) -> list[str]:
    """Raderar och skriver i replica-läge, ett parti om PARTI rader åt gången
    (en savepoint per parti, per rad bara när partiet faller). Returnerar
    felen.

    `egna` är målets egna kolumner, de som källan saknar (development före
    main, 2026-11-16). En rad som redan finns i målet behåller sina värden i
    dem, och en ny rad får kolumnernas standardvärden. Utan `egna` är
    skrivningen exakt den gamla: hela raden, alla kolumner."""
    fel: list[str] = []
    nyckel = nyckeluttryck(kolumner)
    en, flera = nyckelvillkor(cur, tabell, kolumner)
    # Genererade kolumner (prospects.foretagsnyckel) räknas fram av målet och
    # får inte skrivas; 855 prospekt föll på det 2026-10-17.
    cur.execute(
        "select array_agg(attname::text order by attnum) from pg_attribute "
        "where attrelid = ('public.' || %s)::regclass and attnum > 0 and not attisdropped and attgenerated = ''",
        (tabell,),
    )
    skrivbara = list(cur.fetchone()[0] or [])
    kol = ", ".join(_citera(k) for k in skrivbara)
    egna = [k for k in (egna or []) if k in skrivbara]
    gemensamma = ", ".join(_citera(k) for k in skrivbara if k not in egna)
    for i in range(0, len(radera), PARTI):
        cur.execute(f"delete from public.{tabell} x where {flera}", (radera[i:i + PARTI],))
    for i in range(0, len(nycklar), PARTI):
        kalla.execute(
            f"select {nyckel}, to_jsonb(x)::text from public.{tabell} x where {flera}",
            (nycklar[i:i + PARTI],),
        )
        parti = kalla.fetchall()
        if not parti:
            continue
        if not egna:
            _skriv_parti(cur, tabell, kolumner, kol, en, flera, parti, fel, ersatt_krockar)
            continue
        # Målets egna värden läses innan raden tas bort, och läggs ovanpå
        # källans rad i databasen (jsonb, så att tal och tider inte tolkas om
        # på vägen genom Python).
        bundna = BUNDNA_EGNA.get(tabell, {})
        par = ", ".join(
            f"{_sqltext(k)}, case when x.{_citera(bundna[k])} is not distinct from "
            f"(s.rad ->> {_sqltext(bundna[k])}) then x.{_citera(k)} end"
            if k in bundna
            else f"{_sqltext(k)}, x.{_citera(k)}"
            for k in egna
        )
        cur.execute(
            f"select {nyckel}, (s.rad || jsonb_build_object({par}))::text "
            f"from public.{tabell} x, lateral (select %s::jsonb -> ({nyckel}) as rad) s where {flera}",
            ("{" + ",".join(f"{_jsontext(k)}:{rad}" for k, rad in parti) + "}", [k for k, _ in parti]),
        )
        sammanslagna = dict(cur.fetchall())
        befintliga = [(k, sammanslagna[k]) for k, _ in parti if k in sammanslagna]
        nya = [(k, rad) for k, rad in parti if k not in sammanslagna]
        if befintliga:
            _skriv_parti(cur, tabell, kolumner, kol, en, flera, befintliga, fel, ersatt_krockar)
        if nya:
            # Bara de gemensamma kolumnerna: målets egna får sina standardvärden.
            _skriv_parti(cur, tabell, kolumner, gemensamma, en, flera, nya, fel, ersatt_krockar)
    return fel


def _citera(namn: str) -> str:
    """Kolumnnamnet som SQL-identifierare (samma som quote_ident för namn
    med specialtecken; alltid citerat här)."""
    return '"' + namn.replace('"', '""') + '"'


def _sqltext(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def _jsontext(text: str) -> str:
    import json

    return json.dumps(text)


def _skriv_parti(
    cur, tabell: str, kolumner: list[str], kol: str, en: str, flera: str,
    parti: list[tuple[str, str]], fel: list[str], ersatt_krockar: bool,
) -> None:
    """Ett parti (nyckel, radens JSON) in i målet med kolumnlistan `kol`."""
    # Hela partiet i två anrop (2026-10-30): synken körs från GitHub mot
    # Railway, och fyra rundresor per rad var det mesta av tiden. Faller
    # partiet (en trasig rad) görs det om rad för rad nedan, så att felet
    # pekar ut raden och resten skrivs som förut.
    cur.execute("savepoint parti")
    try:
        cur.execute(f"delete from public.{tabell} x where {flera}", ([k for k, _ in parti],))
        cur.execute(
            f"insert into public.{tabell} ({kol}) select {kol} "
            f"from jsonb_populate_recordset(null::public.{tabell}, %s::jsonb)",
            ("[" + ",".join(rad for _, rad in parti) + "]",),
        )
        cur.execute("release savepoint parti")
        return
    except psycopg2.Error:
        cur.execute("rollback to savepoint parti")
    for k, rad in parti:
        cur.execute("savepoint rad")
        try:
            cur.execute(f"delete from public.{tabell} x where {en}", (k,))
            cur.execute(
                f"insert into public.{tabell} ({kol}) select {kol} from jsonb_populate_record(null::public.{tabell}, %s::jsonb)",
                (rad,),
            )
            cur.execute("release savepoint rad")
        except psycopg2.Error as e:
            cur.execute("rollback to savepoint rad")
            # 23505 = unique_violation. Felkoden och inte psycopg2.errors:
            # INV-DATA-003 laddar skriptet med en psycopg2-stubbe utan
            # undermoduler.
            krock = getattr(e, "pgcode", None) == "23505"
            if not (krock and ersatt_krockar and _ersatt_krock(cur, tabell, kolumner, kol, en, k, rad, e)):
                fel.append(f"{tabell} {k}: {str(e).splitlines()[0]}")


def _ersatt_krock(cur, tabell: str, kolumner: list[str], kol: str, en: str, k: str, rad: str, e) -> bool:
    """Main-raden krockar med en ANNAN rad i development på ett unikt index
    (2026-10-30: agent_suggestions_dedupe_ny_idx, samma förslag skapat i båda
    miljöerna med olika id). Main är sanningen: development-raden som krockar
    tas bort och main-raden skrivs. Bara index på vanliga kolumner; ett
    uttrycksindex rapporteras som förut. True = ersatt."""
    index = getattr(getattr(e, "diag", None), "constraint_name", None)
    if not index:
        return False
    cur.execute(
        """select array(select a.attname from unnest(i.indkey) with ordinality k(attnum, ord)
                        join pg_attribute a on a.attrelid = i.indrelid and a.attnum = k.attnum
                        order by k.ord),
                  0 = any(i.indkey), pg_get_expr(i.indpred, i.indrelid)
             from pg_index i join pg_class c on c.oid = i.indexrelid
            where c.relname = %s and i.indisunique""",
        (index,),
    )
    rad_index = cur.fetchone()
    if not rad_index or rad_index[1] or not rad_index[0]:
        return False
    indexkolumner, _, predikat = rad_index
    lika = " and ".join(f"x.{c} is not distinct from n.{c}" for c in indexkolumner)
    annan = " or ".join(f"x.{c} is distinct from n.{c}" for c in kolumner)
    cur.execute("savepoint krock")
    try:
        cur.execute(
            f"""delete from public.{tabell} where ctid in (
                  select x.ctid from public.{tabell} x, jsonb_populate_record(null::public.{tabell}, %s::jsonb) n
                   where {lika} and ({annan}))"""
            + (f" and ({predikat})" if predikat else ""),
            (rad,),
        )
        cur.execute(f"delete from public.{tabell} x where {en}", (k,))
        cur.execute(
            f"insert into public.{tabell} ({kol}) select {kol} from jsonb_populate_record(null::public.{tabell}, %s::jsonb)",
            (rad,),
        )
        cur.execute("release savepoint krock")
        print(f"ERSATT: {tabell} {k}: development-raden som krockade på {index} togs bort", flush=True)
        return True
    except psycopg2.Error:
        cur.execute("rollback to savepoint krock")
        return False


def kopiera_tabeller(cur, schema: str, tabeller=None) -> None:
    cur.execute(f"create schema if not exists {schema}")
    for t in (tabeller or SYNK):
        cur.execute("select to_regclass('public.' || %s) is not null", (t,))
        if cur.fetchone()[0]:
            cur.execute(f"create table {schema}.{t} as table public.{t}")


def kontrollera(dc, mc, *, skriver: bool, forsta: bool = False) -> list[str]:
    """Spärrarna: rätt databaser, ett schema som går att spegla, synkens
    infrastruktur på plats. En torrkörning varnar för schema och infrastruktur
    i stället för att avbryta. Returnerar migrationerna development ligger
    före main med (tom lista = samma schema)."""
    dc.execute("select to_regclass('public.mirror_meta') is not null")
    if not dc.fetchone()[0]:
        sys.exit("AVBRYT: development saknar mirror_meta. Fel databas?")
    dc.execute("select environment from public.mirror_meta")
    if (dc.fetchone() or [None])[0] != DEV:
        sys.exit("AVBRYT: development-databasens markör säger inte 'development'.")
    mc.execute("select to_regclass('public.mirror_meta') is not null")
    if mc.fetchone()[0]:
        mc.execute("select count(*) from public.mirror_meta")
        if mc.fetchone()[0]:
            sys.exit("AVBRYT: main-databasen har en spegelmarkör. Det är inte main.")
    versioner = []
    for c in (dc, mc):
        c.execute("select version from supabase_migrations.schema_migrations")
        versioner.append({r[0] for r in c.fetchall()})
    fore, efter = schemalage(versioner[0], versioner[1])
    stopp = sys.exit if skriver else (lambda text: print("VARNING:", text.removeprefix("AVBRYT: ")))
    if efter:
        stopp(f"AVBRYT: main har migrationer som development saknar ({', '.join(efter)}). "
              "Kör railway_migrate.py mot development.")
    if fore and forsta:
        stopp(f"AVBRYT: första synken skriver till main och kräver samma schema, men development ligger "
              f"före med {', '.join(fore)}. Kör railway_migrate.py mot main.")
    elif fore:
        print(f"development ligger {len(fore)} migration(er) före main ({', '.join(fore)}): "
              "de gemensamma kolumnerna synkas, developments egna står kvar.")
    for c, namn in ((dc, DEV), (mc, MAIN)):
        c.execute("select to_regclass('public.synk_raderingar') is not null")
        if not c.fetchone()[0]:
            stopp(f"AVBRYT: {namn} saknar synk_raderingar (migration 111).")
    return fore


# -- Var synken körs, låset och utfallet (2026-11-18) ------------------------------


def anslutningar() -> tuple[str, str, bool]:
    """(main, development, hos Railway). Hos Railway ur SYNK_*_PG_URL, annars
    som förut ur .env.deploy med miljövariablerna som reserv (dsn)."""
    main_url = os.environ.get(URL_MAIN, "").strip()
    dev_url = os.environ.get(URL_DEV, "").strip()
    if main_url or dev_url:
        if not (main_url and dev_url):
            sys.exit(f"AVBRYT: bara en av {URL_MAIN} och {URL_DEV} är satt. Sätt båda eller ingen.")
        return main_url, dev_url, True
    env = env_read()
    return dsn(env, MAIN), dsn(env, DEV), False


def kontrollera_anslutningar(main_url: str, dev_url: str, *, railway: bool, forsta: bool, miljo: str | None) -> None:
    """Ren funktion: spärrarna före första frågan. `miljo` är
    RAILWAY_ENVIRONMENT_NAME (None utanför Railway)."""
    m, d = urlsplit(main_url), urlsplit(dev_url)
    if (m.hostname, m.port or 5432, m.path) == (d.hostname, d.port or 5432, d.path):
        sys.exit("AVBRYT: main och development pekar på samma databas.")
    if miljo is not None and miljo != MAIN:
        # Tjänsten kopierad till en annan miljö: där betyder anslutningarna
        # något annat än de gör i main.
        sys.exit(f"AVBRYT: synken hos Railway körs bara i miljön main, inte i {miljo or '(tom)'}.")
    if not railway:
        return
    if forsta:
        sys.exit("AVBRYT: --forsta skriver till main och körs aldrig från tjänsten hos Railway.")
    if (d.hostname or "").endswith(".railway.internal"):
        sys.exit("AVBRYT: developments värd ligger på railway.internal. Inom miljön main är det mains "
                 "egna nät (postgres.railway.internal är produktionen). Använd developments publika port.")
    if parse_qs(d.query).get("sslmode", [""])[0] not in ("require", "verify-ca", "verify-full"):
        sys.exit(f"AVBRYT: {URL_DEV} går över en publik port och ska kräva TLS (sslmode=require).")


def main_kan_skriva(mc) -> bool:
    """True om main-anslutningen är superanvändare eller får ändra någon
    tabell i public. Hos Railway ska den vara läsrollen synk_las (migration
    122), så att riktningen gäller även om koden ändras."""
    mc.execute(
        """select (select rolsuper from pg_roles where rolname = current_user)
                  or coalesce(bool_or(has_table_privilege(c.oid, 'INSERT, UPDATE, DELETE, TRUNCATE')), false)
             from pg_class c join pg_namespace n on n.oid = c.relnamespace
            where n.nspname = 'public' and c.relkind in ('r', 'p')"""
    )
    return bool(mc.fetchone()[0])


def ta_las(dc) -> bool:
    """Rådgivande sessionslås på development. False = en annan synk pågår.
    Låset släpps när anslutningen stängs (processens slut)."""
    dc.execute("select pg_try_advisory_lock(hashtext(%s))", (LAS,))
    return bool(dc.fetchone()[0])


def replikamal(dc, mc, *, forsta: bool) -> tuple:
    """Anslutningarna som får replica-läge. Main bara i första synken: annars
    skrivs main inte, och läsrollen får inte sätta parametern."""
    return (dc, mc) if forsta else (dc,)


def antal_per_tabell(planer: dict[str, tuple[list[str], dict]]) -> dict[str, dict[str, int]]:
    """Ren funktion: antal per tabell och åtgärd, bara det som inte är noll.
    Inga nycklar, inga värden."""
    return {
        t: {k: len(v) for k, v in plan.items() if v}
        for t, (_, plan) in planer.items() if any(plan.values())
    }


def skriv_utfall(dev, utfall: str, antal: dict | None = None) -> None:
    """Senaste försök och utfall i developments mirror_meta, i en egen
    transaktion. Skriver bara där markören säger development (en felkopplad
    databas rörs inte), och ett fel här fäller aldrig synken."""
    try:
        dev.rollback()
        cur = dev.cursor()
        cur.execute("select to_regclass('public.mirror_meta') is not null")
        if not cur.fetchone()[0]:
            return
        cur.execute("select count(*) from public.mirror_meta where environment = %s", (DEV,))
        if cur.fetchone()[0] != 1:
            return
        cur.execute("alter table public.mirror_meta add column if not exists senaste_forsok_at timestamptz")
        cur.execute("alter table public.mirror_meta add column if not exists senaste_utfall text")
        cur.execute("alter table public.mirror_meta add column if not exists senaste_antal jsonb")
        cur.execute(
            "update public.mirror_meta set senaste_forsok_at = now(), senaste_utfall = %s, "
            "senaste_antal = %s::jsonb where environment = %s",
            (utfall[:500], json.dumps(antal or {}, ensure_ascii=False), DEV),
        )
        dev.commit()
    except psycopg2.Error as e:
        print("VARNING: synkens utfall kunde inte skrivas:", str(e).splitlines()[0] if str(e) else type(e).__name__)
        try:
            dev.rollback()
        except psycopg2.Error:
            pass


def las_begransningar(mc) -> list[dict] | None:
    """Alla rader i main:s behandlingsbegransningar (art. 18), eller None om
    tabellen inte går att läsa (migration 124 eller läsrättigheten i 147 inte
    körd i main). Läses i en savepoint: ett fel här fäller inte synken, men
    spegeln får då ingen ny stämpel och dess gallring står still."""
    mc.execute("savepoint begransningar")
    try:
        mc.execute(begransning_spegel.LAS_SQL)
        rader_ = [r[0] for r in mc.fetchall()]
    except psycopg2.Error:
        mc.execute("rollback to savepoint begransningar")
        return None
    mc.execute("release savepoint begransningar")
    return rader_


def skriv_begransningar(dc, rader_: list[dict] | None) -> list[str]:
    """För över main:s begränsningar till development och stämpla, i synkens
    transaktion (Codex runda 15). Utan läsbara rader ingen stämpel: då står
    spegelns gallring still (migration 147) i stället för att gallra bort det
    en begränsning i main skyddar. En krock (en annan aktiv rad för adressen
    finns redan i spegeln) är inget fel: den raden skyddar adressen lika mycket."""
    if rader_ is None:
        print("VARNING: behandlingsbegransningar gick inte att läsa i main; spegelns gallring väntar.")
        return []
    krockar = sum(1 for r in rader_ if begransning_spegel.spegla_rad(dc, r) == "krock")
    begransning_spegel.stampla(dc)
    print(f"skrivet: behandlingsbegransningar ({len(rader_)} rader, {krockar} redan skyddade "
          "av en egen aktiv rad i development)", flush=True)
    return []


def las_behall(dc, *, skriver: bool) -> dict:
    """Developments förlängningar: kund (None = alla) → senaste behall_till.
    Tabellen bor bara i development och skapas här, som mirror_meta."""
    if skriver:
        dc.execute(
            """create table if not exists public.spegel_behall (
                 id bigserial primary key,
                 tenant_id uuid,
                 behall_till timestamptz not null,
                 satt_av text,
                 skal text,
                 satt_at timestamptz not null default now())"""
        )
        dc.connection.commit()
    dc.execute("select to_regclass('public.spegel_behall') is not null")
    if not dc.fetchone()[0]:
        return {}
    dc.execute("select tenant_id::text, max(behall_till) from public.spegel_behall group by tenant_id")
    return {k: t for k, t in dc.fetchall()}


def oklassade_tabeller(mc) -> list[str]:
    """Kundtabeller i main som varken speglas eller står i EJ_SPEGLAS."""
    mc.execute(
        """select c.table_name from information_schema.columns c
             join information_schema.tables t on t.table_schema = c.table_schema and t.table_name = c.table_name
            where c.table_schema = 'public' and c.column_name = 'tenant_id' and t.table_type = 'BASE TABLE'"""
    )
    return sorted(r[0] for r in mc.fetchall() if r[0] not in SPEGLAS and r[0] not in EJ_SPEGLAS)


def utgangna_kunder(dc, bara_dev: list[str], kvar) -> list[str]:
    """Kunder som bara finns i development och vars fönster gått ut: skapade
    eller senast ändrade före fönstret, och utan förlängning."""
    if not bara_dev:
        return []
    dc.execute(
        """select x.id::text,
                  greatest((to_jsonb(x)->>'created_at')::timestamptz, (to_jsonb(x)->>'synk_andrad_at')::timestamptz)
             from public.ss_tenants x where x.id = any(%s::uuid[])""",
        (bara_dev,),
    )
    return sorted(k for k, t in dc.fetchall() if not kvar({"tenant": k, "andrad": t}))


def radera_foraldralosa_arbetsytor(dc) -> int:
    """Arbetsytor (och deras nycklar) i development vars kund inte finns:
    rester efter kunder som raderats. De gav "Ogiltig API-nyckel" i Byt kund
    (2026-12-07). Arbetsytor utan kund (plattformens egna) rörs inte."""
    villkor = "x.ss_tenant_id is not null and not exists (select 1 from public.ss_tenants t where t.id = x.ss_tenant_id)"
    dc.execute(f"delete from public.workspace_tenant_keys x where {villkor}")
    dc.execute(f"delete from public.workspaces x where {villkor}")
    return dc.rowcount


#: Gör varje speglad arbetsytenyckel giltig i development. `ss_api_keys`
#: speglas aldrig (EJ_SPEGLAS: kundernas egna integrationsnycklar ska inte gälla
#: i development), men arbetsytans nyckel mot backenden speglas i klartext i
#: `workspace_tenant_keys`. Utan en rad med nyckelns kontrollsumma svarar
#: developments backend "Ogiltig API-nyckel" på varje sida hos en kund som
#: kommit till i main efter den första speglingen (Buddy, 2026-12-11).
#: Bara arbetsytans egen nyckel, bara för en kund som finns, och en rad som
#: redan finns rörs inte: en nyckel som spärrats i development förblir spärrad.
ARBETSYTENYCKLAR_SQL = """
insert into public.ss_api_keys (tenant_id, tenant_name, key_prefix, key_hash)
select k.ss_tenant_id, t.name, left(k.api_key, 12), encode(sha256(convert_to(k.api_key, 'UTF8')), 'hex')
  from public.workspace_tenant_keys k
  join public.ss_tenants t on t.id = k.ss_tenant_id
 where coalesce(k.api_key, '') <> ''
on conflict (key_hash) do nothing
"""


def sakra_arbetsytenycklar(dc) -> int:
    """Antalet arbetsytenycklar som fick sin rad i developments `ss_api_keys`."""
    dc.execute(ARBETSYTENYCKLAR_SQL)
    return dc.rowcount


def radera_kunder(dc, kunder: list[str]) -> int:
    """Raderar kundernas rader i varje tabell i development som bär tenant_id,
    och sist kunden själv. Körs i replica-läge (inga främmande nycklar, ingen
    raderingslogg). Returnerar antalet raderade rader."""
    dc.execute(
        """select c.table_name from information_schema.columns c
             join information_schema.tables t on t.table_schema = c.table_schema and t.table_name = c.table_name
            where c.table_schema = 'public' and c.column_name = 'tenant_id' and t.table_type = 'BASE TABLE'
            order by 1"""
    )
    antal = 0
    for (t,) in dc.fetchall():
        dc.execute(f"delete from public.{_citera(t)} where tenant_id = any(%s::uuid[])", (kunder,))
        antal += dc.rowcount
    dc.execute("delete from public.ss_tenants where id = any(%s::uuid[])", (kunder,))
    return antal + dc.rowcount


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--forsta", action="store_true", help="första synken: development vinner varje konflikt")
    ap.add_argument("--fullstandig", action="store_true",
                    help="läs varje rads innehåll även i de tunga tabellerna (annars jämförs de på synk_andrad_at)")
    ap.add_argument("--kopia", action="store_true",
                    help="spara en kopia av de speglade tabellerna i development (schemat spegel_kopia_<tid>) före skrivningen")
    args = ap.parse_args()

    main_url, dev_url, railway = anslutningar()
    kontrollera_anslutningar(main_url, dev_url, railway=railway, forsta=args.forsta,
                             miljo=os.environ.get("RAILWAY_ENVIRONMENT_NAME"))
    print(f"anslutningar: {'miljövariabler (Railway)' if railway else '.env.deploy / Actions-hemligheter'}")
    dev = psycopg2.connect(dev_url, connect_timeout=20)
    mn = psycopg2.connect(main_url, connect_timeout=20)
    dc, mc = dev.cursor(), mn.cursor()
    if railway and main_kan_skriva(mc):
        sys.exit("AVBRYT: main-anslutningen kan skriva. Hos Railway läser synken main som synk_las (migration 122).")
    if args.apply and not ta_las(dc):
        print("En annan synk pågår (låset är taget). Den här körningen gör ingenting.")
        return 0
    if not args.apply:
        return synka(args, dev, mn, dc, mc)
    try:
        return synka(args, dev, mn, dc, mc)
    except SystemExit as e:
        if isinstance(e.code, str):
            skriv_utfall(dev, "avbruten: " + e.code.removeprefix("AVBRYT: "))
        raise
    except Exception as e:
        # Bara felets typ och kod: felets text kan bära radvärden.
        skriv_utfall(dev, f"fel: {type(e).__name__} {getattr(e, 'pgcode', '') or ''}".strip())
        raise


def synka(args, dev, mn, dc, mc) -> int:
    kontrollera(dc, mc, skriver=args.apply, forsta=args.forsta)

    if args.apply:
        dc.execute("alter table public.mirror_meta add column if not exists lage text")
        dc.execute("alter table public.mirror_meta add column if not exists synkad_at timestamptz")
        dev.commit()
    dc.execute("select to_jsonb(m) from public.mirror_meta m")
    meta = dc.fetchone()[0]
    lage, synkad = meta.get("lage"), meta.get("synkad_at")
    if args.apply and lage != "envags" and not args.forsta:
        sys.exit("AVBRYT: första synken är inte gjord. Kör den för hand med --apply --forsta.")
    if args.apply and args.forsta and lage == "envags":
        sys.exit("AVBRYT: första synken är redan gjord; main är sanningen. Kör utan --forsta.")
    forsta = args.forsta or lage != "envags"
    if not forsta:
        # Main är sanningen (Anton 2026-10-21): utanför första synken öppnas
        # main skrivskyddat, så att synken mekaniskt inte kan skriva dit.
        # Körningar från development når main bara via Flytta till main.
        mn.rollback()
        mn.set_session(readonly=True)
    print(f"läge: {'första synken (development vinner)' if forsta else 'main → development'}; "
          f"senast synkad: {synkad or 'aldrig'}")

    dc.execute("select id::text from public.ss_tenants")
    dev_kunder = {r[0] for r in dc.fetchall()}
    mc.execute("select id::text from public.ss_tenants")
    main_kunder = {r[0] for r in mc.fetchall()}
    gemensamma = sorted(dev_kunder & main_kunder)
    # Main är sanningen i allt (2026-12-07): varje kund i main speglas. Första
    # synken (som skriver till main) håller sig till de gemensamma som förut.
    kunder = gemensamma if forsta else sorted(main_kunder)
    tabeller = SYNK if forsta else SPEGLAS
    nu = datetime.now(timezone.utc)
    behall = las_behall(dc, skriver=args.apply)
    kvar = None if forsta else fonster(nu, behall)
    if not forsta:
        print(f"kunder: {len(main_kunder)} i main, {len(main_kunder - dev_kunder)} saknas i development; "
              f"{len(dev_kunder - main_kunder)} bara i development; fönster {TTL_TIMMAR} h, "
              f"förlängda: {len([k for k, t in behall.items() if t > nu])}")
        oklassade = oklassade_tabeller(mc)
        if oklassade:
            print("VARNING: kundtabeller i main som varken speglas eller står i EJ_SPEGLAS: " + ", ".join(oklassade))

    mc.execute("select provider_message_id from public.ss_emails where provider_message_id is not null")
    dc.execute("select provider_message_id from public.ss_emails where provider_message_id is not null")
    mejl_dev = {r[0] for r in dc.fetchall()}

    # Kolumnerna per tabell i båda miljöerna (2026-11-16): development får ha
    # egna kolumner (en migration som inte nått main än). Main får inte ha
    # kolumner som development saknar, och en gemensam kolumn ska ha samma typ:
    # annars går raden inte att spegla, och det sägs före första skrivningen.
    stopp = sys.exit if args.apply else (lambda text: print("VARNING:", text.removeprefix("AVBRYT: ")))
    egna: dict[str, list[str]] = {}
    i_bada: list[str] = []
    for t in tabeller:
        dk, mk = tabellkolumner(dc, t), tabellkolumner(mc, t)
        if not dk or not mk:
            # Tabellen finns bara i den ena miljön (en migration som inte nått
            # main än): inget att jämföra, och developments rader rörs inte.
            continue
        i_bada.append(t)
        bara_dev, bara_main, olika = jamfor_kolumner(dk, mk)
        if bara_main:
            stopp(f"AVBRYT: {t} har kolumner i main som development saknar ({', '.join(bara_main)}). "
                  "Kör railway_migrate.py mot development.")
        if olika:
            stopp(f"AVBRYT: {t} har kolumner med olika typ i development och main ({', '.join(olika)}).")
        if bara_dev and forsta:
            stopp(f"AVBRYT: första synken kräver samma kolumner, men {t} har egna i development "
                  f"({', '.join(bara_dev)}).")
        if bara_dev:
            egna[t] = bara_dev
            print(f"{t}: developments egna kolumner hålls utanför synken ({', '.join(bara_dev)})")

    planer: dict[str, tuple[list[str], dict]] = {}
    # Första synken och --fullstandig läser varje rads innehåll som förut.
    fullstandig = forsta or args.fullstandig
    jamforelse: list[str] = []
    print(f"{'tabell':26} {'→ main':>7} {'→ dev':>7} {'rad main':>9} {'rad dev':>8}")
    for t in i_bada:
        kol = pk(dc, t)
        pa_stampel, varning = (False, None) if fullstandig else stampellage(dc, mc, t)
        if varning:
            jamforelse.append("VARNING: " + varning)
        if pa_stampel:
            d, m = stamplar(dc, t, kol, kunder), stamplar(mc, t, kol, kunder)
            lasta = att_jamfora(d, m)
            satt_hashar(d, m, lasta, hashar(dc, t, kol, lasta, utan=egna.get(t)), hashar(mc, t, kol, lasta))
            jamforelse.append(f"{t}: jämförd på synk_andrad_at, innehållet lästes för {len(lasta)} "
                              f"av {len(d.keys() & m.keys())} rader som finns i båda miljöerna")
        else:
            d, m = rader(dc, t, kol, kunder, utan=egna.get(t)), rader(mc, t, kol, kunder)
        plan = planera(d, m, raderingar(mc, t), forsta=forsta, kvar=kvar)
        if t == "ss_emails":
            plan["till_dev"] = [k for k in plan["till_dev"] if not (m[k]["pmid"] in mejl_dev and k not in d)]
        planer[t] = (kol, plan)
        if any(plan.values()):
            print(f"{t:26} {len(plan['till_main']):>7} {len(plan['till_dev']):>7} "
                  f"{len(plan['radera_main']):>9} {len(plan['radera_dev']):>8}")
    for rad in jamforelse:
        print(rad)

    utgangna = [] if forsta else utgangna_kunder(dc, sorted(dev_kunder - main_kunder), kvar)
    if not forsta:
        print(f"kunder bara i development vars fönster gått ut (raderas): {len(utgangna)}")

    begransningar = las_begransningar(mc)
    print(f"behandlingsbegransningar: {'kan inte läsas i main' if begransningar is None else len(begransningar)}"
          " rader från main (förs över utan provfilter, se begransning_spegel.py)")

    if not args.apply:
        print("\nTorrkörning: inget skrivet. Kör med --apply (första gången --apply --forsta).")
        return 0

    stampel = datetime.now(timezone.utc).strftime("%Y%m%d%H%M")
    if forsta:
        for c in (dc, mc):
            kopiera_tabeller(c, f"synk_kopia_{stampel}")
        print(f"kopia sparad i schemat synk_kopia_{stampel} i båda databaserna")
    elif args.kopia:
        kopiera_tabeller(dc, f"spegel_kopia_{stampel}", list(tabeller))
        dev.commit()
        print(f"kopia sparad i schemat spegel_kopia_{stampel} i development")

    fel: list[str] = []
    for c in replikamal(dc, mc, forsta=forsta):
        c.execute("set session_replication_role = replica")
    for t, (kol, plan) in planer.items():
        fel += skriv(dc, mc, t, kol, plan["till_main"], plan["radera_main"])
        # Main är sanningen: en krock i development på ett unikt index ger vika.
        fel += skriv(mc, dc, t, kol, plan["till_dev"], plan["radera_dev"], ersatt_krockar=True, egna=egna.get(t))
        print(f"skrivet: {t}", flush=True)
    if forsta:
        # Köade utkast godkända i development skickas av main från och med nu
        # (lika i båda miljöerna, så raderna förblir synkade).
        for c in (dc, mc):
            c.execute(
                f"""update public.send_queue x
                       set gate_checks = jsonb_set(x.gate_checks, '{{godkand_i}}', '"main"')
                     where x.gate_checks->>'godkand_i' = 'development'
                       and x.tenant_id = any(%s::uuid[]) and not coalesce(({SYNK['send_queue']}), false)""",
                (gemensamma,),
            )
            print(f"godkand_i → main på {c.rowcount} köade utkast i {'development' if c is dc else 'main'}")
    if utgangna:
        print(f"raderat: {radera_kunder(dc, utgangna)} rader hos {len(utgangna)} kunder som bara fanns i development",
              flush=True)
    if not forsta:
        print(f"raderat: {radera_foraldralosa_arbetsytor(dc)} arbetsytor i development vars kund inte finns", flush=True)
        print(f"nycklar: {sakra_arbetsytenycklar(dc)} arbetsytenycklar gjorda giltiga i development", flush=True)
    for c in replikamal(dc, mc, forsta=forsta):
        c.execute("set session_replication_role = origin")
    fel += skriv_begransningar(dc, begransningar)
    dc.execute("update public.mirror_meta set lage = 'envags', synkad_at = now()")
    mn.commit()
    dev.commit()
    for f in fel:
        print("HOPPAD:", f)
    skriv_utfall(dev, f"hoppade:{len(fel)}" if fel else "ok", antal_per_tabell(planer))
    print(f"\nSynk klar. {len(fel)} rader hoppades över.")
    return 1 if fel else 0


if __name__ == "__main__":
    sys.exit(main())
