"""In-memory-lagring (multi-tenant) med samma gränssnitt som PostgresStorage.

Används när DATABASE_URL saknas eller databasen inte går att nå. All data
partitioneras per tenant: kunder, ärenden, kunskapsbas och API-nycklar är
helt isolerade mellan tenants, precis som RLS-policyerna i Postgres-läget.
Default-tenanten (Nordlys Handel) seedas med demo-kunskapsbasen.
"""

import copy
import functools
import hashlib
import json
import re
import secrets
import unicodedata
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Sequence

from .. import klocka, kunskapsluckor, omfang
from ..config import (
    DEFAULT_TENANT_ID,
    DEFAULT_TENANT_NAME,
    DEFAULT_TENANT_SLUG,
    PUBLIC_DEMO_TENANT_ID,
    PUBLIC_DEMO_TENANT_NAME,
    PUBLIC_DEMO_TENANT_SLUG,
)
from ..kb_articles import DEMO_KB_ARTICLES, KB_ARTICLES
from .lasskydd import skyddat_minne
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
    AGENT_RUN_TYPES,
    ANALYTICS_COVERAGE,
    FEEDBACK_VERDICTS,
    LEADS_BUDGET_AGENT_TYPES,
    MEDDELANDE_AVSANDARE,
    POLICY_FRAN_WEBBPLATS,
    RIKTADE_INSTALLNINGAR,
    SUPPORT_BUDGET_AGENT_TYPES,
    AKTIVA_MOTESLAGEN,
    BOKADE_MOTESLAGEN,
    PRODUKTFALT,
    TESTSTATUS,
    UPPLAGGSFALT,
    KALENDERLEVERANTORER,
    MOTESTID_LAGEN,
    kontrollera_kalenderkoppling,
    kontrollera_kalenderutskick,
    bk_belopp,
    bk_datum,
    giltigt_message_id,
    kontrollera_mote,
    kontrollera_mote_rad,
    kontrollera_motestid,
    kontrollera_bk_balans,
    normalisera_kunddata,
    kontrollera_bk_betalstatus,
    kontrollera_bk_granskningsstatus,
    kontrollera_bk_kalla,
    kontrollera_bk_riktning,
    kontrollera_bk_status,
    kontrollera_samtalslage,
    standard_samtalslage,
    status_transition_allowed,
)

_STOPWORDS = {
    "och", "att", "det", "som", "en", "ett", "jag", "har", "min", "mitt", "mina",
    "den", "med", "för", "inte", "på", "är", "av", "om", "till", "kan", "ni",
    "vad", "hur", "när", "var", "vill", "skulle", "hej", "tack", "mvh", "man",
    "får", "blir", "vara", "denna", "detta", "era", "er", "din", "ditt",
}

_GLOBAL_CHANNEL_CONFIGS = {
    "web": {"channel": "web", "tone": "halvformell, vänlig och lösningsorienterad", "max_length": 1500},
    "email": {"channel": "email", "tone": "formell, professionell och tydlig", "max_length": 2500},
    "whatsapp": {"channel": "whatsapp", "tone": "kortfattad och vardaglig men artig", "max_length": 800},
}


def _produktindex(produkt: str | None) -> str:
    """Produktnamnet som databasens unika index jämför det (migration 192):
    lower(btrim(coalesce(produkt, '')))."""
    return str(produkt or "").strip().lower()


def _tokenize(text: str) -> set[str]:
    text = unicodedata.normalize("NFC", text.lower())
    tokens = re.findall(r"[a-zåäöé0-9]{3,}", text)
    # Grov stamning: kapa vanliga svenska ändelser så "leveransen" matchar "leverans".
    stemmed = set()
    for token in tokens:
        if token in _STOPWORDS:
            continue
        for suffix in ("arna", "erna", "orna", "ande", "ende", "aste", "en", "et", "ar", "er", "or", "na", "a", "s"):
            if len(token) > 4 and token.endswith(suffix):
                token = token[: -len(suffix)]
                break
        stemmed.add(token)
    return stemmed


# Kundens ord är sällan artikelns ord. "Vad kostar den?" besvaras av en artikel
# som heter "Priser och offert", och den grova stamningen gör det värre:
# "kostar" kapas till "kost", som är för kort för prefixmatchning och dessutom
# ett helt annat ord. Frågan hittade därför ingenting och lämnades över trots
# att svaret fanns.
#
# Utvidgningen sker BARA på frågesidan och kan bara lägga till kandidater.
# Att den inte kan orsaka fel svar beror på fackfiltret i sim_agent: en
# tillagd kandidat används ändå bara om den hör till ärendets fack.
_QUERY_SYNONYMS: dict[str, tuple[str, ...]] = {
    "kost": ("pris", "kostnad"),          # "kostar" → "kost" efter stamning
    "kostnad": ("pris",),
    "pris": ("kostnad",),
    "delbetal": ("delbetalning", "avbetalning", "faktur"),
    "avbetal": ("delbetalning",),
    "fraktbolag": ("frakt", "leverans"),
    "frakt": ("leverans",),
    "leverans": ("frakt",),
    "snabbt": ("leveranstid", "arbetsdag"),
    "ångra": ("ångerrätt", "öppet köp", "retur"),
    "byta": ("retur", "reklamation"),
    "trasig": ("reklamation", "skadad"),
    "kurs": ("utbildning",),
    "utbildning": ("kurs",),
}


def _expand_query(tokens: set[str]) -> set[str]:
    """Frågans tokens plus kända synonymer. Rör aldrig artiklarnas tokens."""
    expanded = set(tokens)
    for token in tokens:
        expanded.update(_QUERY_SYNONYMS.get(token, ()))
    return expanded


def _now() -> str:
    # Appens klocka, aldrig samma stämpel två gånger (app/klocka.py): Windows
    # klocka gav svaret och svarsutkastet samma tid, och sändvägen höll då
    # utkastet som skrivet före svaret.
    return klocka.nu()


def _meddelandetid() -> str:
    """Tiden på ett meddelande i en tråd: aldrig samma två gånger, och aldrig
    före en stämpel ur CRM-lagret (`app.crm.lagring.nu`, samma klocka).

    I Postgres skrivs ett inkommet svar och utkastet som följer i var sin
    transaktion och får var sin tid. Här gav Windows klocka dem samma tid, och
    då höll sändvägen utkastet som "skrivet före svaret" (strikt jämförelse i
    `scheduler.skrivet_fore_svaret`), ett andra nej räknades inte, och ett
    svar som kom efter att bolaget lagts upp i CRM hamnade före det på
    tidslinjen: CRM-lagrets klocka går en mikrosekund före när klockan står
    still. Tre tester föll av det (2026-12-05)."""
    from ..crm.lagring import nu

    return nu()


def _tidpunkt(v: Any) -> datetime:
    """En tidsstämpel som datetime, vare sig raden bär den som datetime eller ISO-text."""
    t = v if isinstance(v, datetime) else datetime.fromisoformat(str(v))
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


#: Statusarna app/leads/svar.py sätter (källa 'kod') när ett svar kommit in;
#: autosvar ändrar ingen status. Samma lista som i PostgresStorage.erbjudande_utfall.
SVARSSTATUS = ("replied", "meeting", "lost", "suppressed")


def _iso(d: date | None) -> str | None:
    return d.isoformat() if d is not None else None


def _kb_row(tenant_id: str, article: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(uuid.uuid4()),
        "tenant_id": tenant_id,
        "title": article["title"],
        "content": article["content"],
        "category": article["category"],
        "tokens": _tokenize(article["title"] + " " + article["content"]),
        "title_tokens": _tokenize(article["title"]),
        "created_at": _now(),
    }


def _omfangsfilter(slag: str):
    """Filtrerar en läsnings resultat på begärans omfång (planen P11 steg 3,
    app/omfang.py). Utan aktivt omfång är resultatet orört. `slag` säger hur
    raden hittar sitt prospekt: raden är ett prospekt, bär `prospect_id` eller
    `thread_id`, är en körning, eller är en mängd eller en karta nycklad på
    prospektets id. Postgres filtrerar samma läsningar i frågan
    (storage/postgres.py:_omfang_prospekt); tests/invariants/test_inv_sec_019.py
    håller de två lika."""

    def dekor(fn):
        @functools.wraps(fn)
        async def filtrerad(self, tenant_id, *args, **kwargs):
            resultat = await fn(self, tenant_id, *args, **kwargs)
            if omfang.aktivt() is None or resultat is None:
                return resultat
            return self._omfang_filtrera(tenant_id, resultat, slag)

        return filtrerad

    return dekor


# Granskarens lås (K1, app/storage/lasskydd.py): med granskarens märke ändrar ingen metod lagret.
@skyddat_minne
class MemoryStorage:
    name = "memory"

    def __init__(self) -> None:
        self.tenants: dict[str, dict[str, Any]] = {}
        # Trial (074): kandidatrader sätts av tester, loggen speglar
        # trial_paminnelser-tabellen med (workspace_id, typ) som nyckel.
        self.trial_kandidater: list[dict[str, Any]] = []
        self.trial_paminnelser: dict[tuple[str, str], dict[str, Any]] = {}
        # Kundnotiser (176): arbetsytans användare per kund sätts av tester
        # (samma fält som Postgres-frågan), utskicken speglar notis_utskick.
        self.notismottagare: dict[str, list[dict[str, Any]]] = {}
        # Medlemmarna i kundens arbetsyta (profiles i Postgres), per kund: användarnas id.
        self.medlemmar: dict[str, set[str]] = {}
        self.notis_utskick: list[dict[str, Any]] = []
        # Signaturens bilder och filer (migration 210).
        self.signaturfiler: list[dict[str, Any]] = []
        self.customers: dict[str, dict[str, Any]] = {}
        # (tenant_id, typ, värde) → customer_id: samma e-post kan finnas hos flera tenants.
        self.identifiers: dict[tuple[str, str, str], str] = {}
        self.tickets: dict[str, dict[str, Any]] = {}
        # ticket_id → insättningsnummer. Håller ordningen stabil när flera
        # ärenden delar created_at. Ligger BREDVID ärendet och inte i det, så
        # att ett internt sorteringshjälpmedel inte läcker ut i API-svar.
        self._ticket_order: dict[str, int] = {}
        self.conversations: dict[str, dict[str, Any]] = {}
        self.messages: dict[str, list[dict[str, Any]]] = {}
        self.metrics: list[dict[str, Any]] = []
        self.api_keys: dict[str, dict[str, Any]] = {}
        self.kb: dict[str, list[dict[str, Any]]] = {}
        self.kb_skanningar: dict[str, list[dict[str, Any]]] = {}
        self.kb_forslag: dict[str, list[dict[str, Any]]] = {}
        self.channel_overrides: dict[tuple[str, str], dict[str, Any]] = {}
        self.taxonomy_overrides: dict[str, tuple[str, ...]] = {}
        self.context_docs: dict[str, list[dict[str, Any]]] = {}
        # Leads Fas C-E (Del J/scheduler). Ingen API-yta bygger dessa än
        # (Fas C-E:s persistenslager är en egen, senare ökning) — seedas
        # direkt i tester tills vidare.
        self.send_queue: dict[str, list[dict[str, Any]]] = {}
        # Avregistreringar, tenant-skopade. Motsvarar public.suppressions med
        # tenant_id från migration 030.
        self.suppressions: dict[str, list[dict[str, Any]]] = {}
        # Begränsning av behandling (GDPR art. 18), GLOBAL som
        # public.behandlingsbegransningar (migration 124). Seedas i tester;
        # i drift skrivs den bara av scripts/gdpr_radera.py.
        self.behandlingsbegransningar: list[dict[str, Any]] = []
        # tenant -> adress -> token. Speglar ss_avregistreringslankar.
        self.avregistreringslankar: dict[str, dict[str, str]] = {}
        #: Demolänkarna (migration 116): token -> {tenant_id, thread_id, mal_url, handelser}.
        self.demolankar: dict[str, dict[str, Any]] = {}
        # Registrerade konton för demolank_konton: adress (gemener) -> när kontot skapades.
        self.konton: dict[str, Any] = {}
        self.outreach_threads: dict[str, dict[str, dict[str, Any]]] = {}
        self.outreach_messages: dict[str, list[dict[str, Any]]] = {}
        # Agentens föreslagna lärdomar (migration 051). Skrivs av support-
        # och leads-körningarna, godkänns av en människa (INV-LEARN-001).
        self.agent_suggestions: dict[str, list[dict[str, Any]]] = {}
        # Kundens dom över körningar (agent_feedback, migration 010 — första
        # kodvägen 2026-08-26).
        self.agent_feedback: dict[str, list[dict[str, Any]]] = {}
        # Kundminne (migration 052): (tenant_id, customer_id) -> faktarader.
        self.customer_memory: dict[tuple[str, str], list[dict[str, Any]]] = {}
        # Samtalsläge (migration 066): (tenant_id, customer_id) -> läget.
        self.chat_states: dict[tuple[str, str], dict[str, Any]] = {}
        # Golden eval-cases (agent_evals, migration 010 — första kodvägen
        # 2026-08-27).
        self.eval_cases: dict[str, list[dict[str, Any]]] = {}
        # G11: (tenant_id, segment, lever) -> {sent, replies, positive}. Seedas
        # direkt i tester — ingen API-yta skriver hit än (samma status som
        # send_queue/outreach_* ovan).
        self.ab_results: list[dict[str, Any]] = []
        #: Kundens erbjudanden (offers, migration 010), en rad per kund och nyckel.
        self.offers: list[dict[str, Any]] = []
        self.prospects: dict[str, list[dict[str, Any]]] = {}
        self.prospect_sources: dict[str, list[dict[str, Any]]] = {}
        self.agent_runs: dict[str, list[dict[str, Any]]] = {}
        #: Åtkomstloggen (audit_logs, migration 123): en post per master-anrop.
        self.adminlogg: list[dict[str, Any]] = []
        #: Supportåtkomsten per kund (migration 201).
        self.supportatkomster: dict[str, dict[str, Any]] = {}
        #: platform_admins (020) som en uppsättning id, för adminbeviset
        #: (app/api/adminbevis.py). Testerna lägger in sina admins här.
        self.plattformsadmins: set[str] = set()
        #: prompt_lager (migration 101): {hash: text}, global som tabellen.
        self.prompt_lager: dict[str, str] = {}
        # Leads-jobbens liggare (INV-JOB-002, migration 059). Nycklad på
        # job_id precis som Postgres-tabellens primärnyckel.
        self.leads_job_ledger: dict[str, dict[str, Any]] = {}
        # Leadslistor (tillägget 'leadlists', migration 060).
        self.lead_lists: dict[str, list[dict[str, Any]]] = {}
        #: Säljlistan (public.saljlista) som motorn fyller på (migration 105).
        self._saljlista: dict[str, list[dict[str, Any]]] = {}
        self.lead_list_items: list[dict[str, Any]] = []
        self.webbpool: dict[str, dict[str, Any]] = {}
        self.webbpool_fordelad: set[tuple[str, str]] = set()
        # Leads Suite (migration 086): platta listor, samma form som tabellerna.
        self.lead_anteckningar: list[dict[str, Any]] = []
        self.lead_samtal: list[dict[str, Any]] = []
        #: Konversationernas händelselogg och notiser (migration 149).
        self.lead_handelser: list[dict[str, Any]] = []
        # Mötet som post och förhandlingen om tid (migration 179).
        self.lead_moten: list[dict[str, Any]] = []
        # Migration 195: produkter, upplägg och test.
        self.leads_produkter: list[dict[str, Any]] = []
        self.leads_upplagg: list[dict[str, Any]] = []
        self.leads_tester: list[dict[str, Any]] = []
        self.lead_mote_tider: list[dict[str, Any]] = []
        # Kalenderkopplingen (migration 181) och sändkön för kalenderinbjudningar (182).
        self.kalenderkopplingar: list[dict[str, Any]] = []
        self.kalender_tillstand: dict[str, dict[str, Any]] = {}
        self.kalender_utskick: list[dict[str, Any]] = []
        self.lead_uppgifter: list[dict[str, Any]] = []
        self.prospect_status_logg: list[dict[str, Any]] = []
        self.lead_vyer: list[dict[str, Any]] = []
        # Bokföring (migration 045). Filen sparas aldrig — bara sha256:n.
        self.bk_underlag: dict[str, list[dict[str, Any]]] = {}
        self.kvittomejl_lasta: dict[str, dict[str, str]] = {}
        self.bk_verifikat: dict[str, list[dict[str, Any]]] = {}
        # (scope_kind, scope_id, kind) -> tidsstämplar. Inte tenant-nycklad,
        # eftersom demons IP-scope inte har någon tenant (migration 019).
        self.rate_events: dict[tuple[str, str, str], list[datetime]] = {}
        # (tenant_id, agent_type) -> agent_configs.settings (migration 023)
        self.agent_settings: dict[tuple[str, str], dict[str, Any]] = {}
        # (tenant_id, agent_type) -> instructions_md/instructions_rav/tone
        # (migration 049). Skild från agent_settings av samma skäl som i
        # PostgresStorage: settings läses av varje leads-körning, det här
        # läses bara av admin och av promptbygget.
        self.agent_instructions: dict[tuple[str, str], dict[str, Any]] = {}
        # Plattformsövergripande instruktioner, nyast först. Lista och inte en
        # rad: historiken är hela poängen med att versionera dem.
        self.global_instructions: list[dict[str, Any]] = []
        # Plattformsnivå, inte tenant-nycklad: ett fel i proxyn eller i
        # schemaläggaren innan den vet vilken kund det gäller hör hemma här
        # också (migration 026, tenant_id nullable).
        self.platform_events: list[dict[str, Any]] = []
        # Kundregistret (migration 053): en detaljrad per tenant_id, och
        # kontaktpersoner som platt lista — samma form som Postgres-tabellerna.
        self.customer_details: dict[str, dict[str, Any]] = {}
        self.customer_contacts: list[dict[str, Any]] = []
        # Nycklad på manifest_hash, inte tenant_id — delad baselinekatalog
        # (migration 016). Samma undantag som segmentaggregatet.
        self.skill_files: dict[str, list[dict[str, Any]]] = {}

        # Email-pipeline
        # In-memory-läget har inga riktiga inkorgar — mock-mail matas in direkt
        # via /api/inbox. Dicten finns för att lagringsgränssnittet ska vara
        # detsamma i båda lägena.
        self.mailboxes: dict[str, dict[str, Any]] = {}
        self.flytt_ko: list[dict[str, Any]] = []  # dev_flytt_ko (085)
        self.emails: dict[str, dict[str, Any]] = {}
        self.email_dedupe: set[tuple[str, str]] = set()  # (tenant_id, provider_message_id)
        self.attachments: dict[str, list[dict[str, Any]]] = {}  # email_id → [...]
        self.classifications: dict[str, dict[str, Any]] = {}  # email_id → senaste
        self.drafts: dict[str, dict[str, Any]] = {}
        self.drafts_by_email: dict[str, str] = {}  # email_id → draft_id
        self.reviews: list[dict[str, Any]] = []
        self.category_rules: dict[tuple[str, str], str] = {}  # (tenant_id, category) → mode
        self.decisions: list[dict[str, Any]] = []

        # Default-tenanten med demo-kunskapsbasen (motsvarar migrationens backfill + seed).
        self.tenants[DEFAULT_TENANT_ID] = {
            "id": DEFAULT_TENANT_ID,
            "slug": DEFAULT_TENANT_SLUG,
            "name": DEFAULT_TENANT_NAME,
            "active": True,
            "created_at": _now(),
        }
        self.kb[DEFAULT_TENANT_ID] = [_kb_row(DEFAULT_TENANT_ID, a) for a in KB_ARTICLES]

        # G8: den publika demons egen, isolerade tenant + KB.
        self.tenants[PUBLIC_DEMO_TENANT_ID] = {
            "id": PUBLIC_DEMO_TENANT_ID,
            "slug": PUBLIC_DEMO_TENANT_SLUG,
            "name": PUBLIC_DEMO_TENANT_NAME,
            "active": True,
            "created_at": _now(),
        }
        self.kb[PUBLIC_DEMO_TENANT_ID] = [
            _kb_row(PUBLIC_DEMO_TENANT_ID, a) for a in DEMO_KB_ARTICLES
        ]

    # -- Tenants ------------------------------------------------------------

    async def create_tenant(
        self, *, slug: str, name: str, kraver_avtal: bool | None = None
    ) -> dict[str, Any]:
        for tenant in self.tenants.values():
            # `.get`: tester sår kunder direkt i `tenants` utan slug.
            if tenant.get("slug") == slug:
                # Som Postgres-upserten: ett omtag skriver namnet, utom när
                # kunden själv sparat sitt företagsnamn (migration 187).
                if not tenant.get("namn_fran_kund"):
                    tenant["name"] = name
                return tenant
        tenant = {
            "id": str(uuid.uuid4()),
            "slug": slug,
            "name": name,
            "namn_fran_kund": False,
            "active": True,
            # Speglar kolumnens standard sedan migration 118 (INV-AVTAL-001).
            "kraver_avtal": True if kraver_avtal is None else kraver_avtal,
            "created_at": _now(),
        }
        self.tenants[tenant["id"]] = tenant
        self.kb.setdefault(tenant["id"], [])
        return tenant

    async def get_tenant(self, tenant_id: str) -> dict[str, Any] | None:
        tenant = self.tenants.get(tenant_id)
        if tenant is None:
            return None
        # Samma överlagring som Postgres-joinen mot ss_customer_details:
        # registrets avsändaruppgifter syns i tenant-dicten. Värden som redan
        # står på tenantposten vinner — testerna sätter dem ofta direkt där.
        detaljer = self.customer_details.get(tenant_id, {})
        overlagd = dict(tenant)
        for nyckel, falt in (
            ("orgnr", "orgnr"),
            ("postal_address", "foretagsadress"),
            ("policy_url", "policy_url"),
            ("policy_url_kalla", "policy_url_kalla"),
            ("juridiskt_namn", "juridiskt_namn"),
        ):
            if overlagd.get(nyckel) is None:
                overlagd[nyckel] = detaljer.get(falt)
        return overlagd

    async def set_tenant_kraver_avtal(
        self, tenant_id: str, *, kraver_avtal: bool
    ) -> dict[str, Any] | None:
        tenant = self.tenants.get(tenant_id)
        if tenant is None:
            return None
        tenant["kraver_avtal"] = kraver_avtal
        return dict(tenant)

    async def set_tenant_active(self, tenant_id: str, *, active: bool) -> dict[str, Any] | None:
        tenant = self.tenants.get(tenant_id)
        if tenant is None:
            return None
        tenant["active"] = active
        # Speglar Postgres (080): spärren och etiketten skrivs tillsammans.
        tenant["status"] = "aktiv" if active else "avstangd"
        return dict(tenant)

    async def set_tenant_status(self, tenant_id: str, *, status: str) -> dict[str, Any] | None:
        tenant = self.tenants.get(tenant_id)
        if tenant is None:
            return None
        tenant["status"] = status
        tenant["active"] = status == "aktiv"
        return dict(tenant)

    async def get_tenant_products(self, tenant_id: str) -> list[str] | None:
        # Minnet har inga arbetsytor — tester sätter `products` direkt på
        # tenantposten, samma nyckel som list_tenants_with_stats speglar.
        return (self.tenants.get(tenant_id) or {}).get("products")

    async def list_tenants(self) -> list[dict[str, Any]]:
        return [t for t in self.tenants.values() if t.get("active", True)]

    async def list_alla_tenant_ids(self) -> list[str]:
        return [str(t["id"]) for t in self.tenants.values()]

    # -- Inkorgar -----------------------------------------------------------

    async def har_prospektkolumn(self, namn: str) -> bool:
        return True  # minneslagret har varje fält

    async def spegel_info(self) -> dict[str, Any] | None:
        return None  # minneslagret speglas aldrig

    async def schema_versioner(self) -> list[str]:
        return []  # minneslagret har ingen migrationsliggare

    async def logga_flytt(self, tenant_id: str, *, typ: str, ref_id: str, resultat: str) -> None:
        if typ not in ("mejl", "korning"):
            raise ValueError(f"typ={typ!r} bryter mot dev_flytt_ko-checken (085).")
        self.flytt_ko.append({
            "id": str(uuid.uuid4()), "tenant_id": tenant_id, "typ": typ, "ref_id": ref_id,
            "skapad_at": _now(), "flyttad_at": _now() if resultat == "ok" else None, "resultat": resultat,
        })

    async def list_flytt(self, tenant_id: str, *, limit: int = 50) -> list[dict[str, Any]]:
        rader = [r for r in self.flytt_ko if r["tenant_id"] == tenant_id]
        rader.sort(key=lambda r: r["skapad_at"], reverse=True)
        return [dict(r) for r in rader[:limit]]

    async def list_mailboxes(self, tenant_id: str) -> list[dict[str, Any]]:
        return [m for m in self.mailboxes.values() if m["tenant_id"] == tenant_id]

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
        adress = address.strip().lower()
        if syfte not in ("support", "leads", "bada"):
            raise ValueError(f"syfte={syfte!r} bryter mot ss_mailboxes-checken (084).")
        for rad in self.mailboxes.values():
            if rad["tenant_id"] == tenant_id and rad["address"] == adress:
                rad.update(
                    provider=provider,
                    imap_host=imap_host,
                    secret_enc=secret_enc,
                    status="active",
                    last_error=None,
                    syfte=syfte,
                )
                return rad
        rad = {
            "id": str(uuid.uuid4()),
            "tenant_id": tenant_id,
            "provider": provider,
            "address": adress,
            "status": "active",
            "imap_host": imap_host,
            "secret_enc": secret_enc,
            "syfte": syfte,
            "last_sync_at": None,
            "last_error": None,
            "created_at": _now(),
        }
        self.mailboxes[rad["id"]] = rad
        return rad

    async def delete_mailbox(self, tenant_id: str, mailbox_id: str) -> bool:
        rad = self.mailboxes.get(mailbox_id)
        if rad and rad["tenant_id"] == tenant_id:
            del self.mailboxes[mailbox_id]
            return True
        return False

    async def touch_mailbox_sync(
        self, tenant_id: str, mailbox_id: str, *, last_error: str | None
    ) -> None:
        rad = self.mailboxes.get(mailbox_id)
        if rad and rad["tenant_id"] == tenant_id:
            rad["last_sync_at"] = _now()
            rad["last_error"] = last_error

    async def satt_imap_marke(
        self, tenant_id: str, mailbox_id: str, *, last_uid: int, uidvalidity: int | None
    ) -> None:
        rad = self.mailboxes.get(mailbox_id)
        if rad and rad["tenant_id"] == tenant_id:
            rad["imap_last_uid"] = int(last_uid)
            rad["imap_uidvalidity"] = uidvalidity

    # -- Kunddata -----------------------------------------------------------

    async def find_or_create_customer(
        self, tenant_id: str, *, email: str | None, phone: str | None, name: str | None
    ) -> dict[str, Any]:
        for id_type, value in (("email", email), ("phone", phone)):
            if value and (tenant_id, id_type, value.lower()) in self.identifiers:
                customer = self.customers[self.identifiers[(tenant_id, id_type, value.lower())]]
                if name and not customer.get("name"):
                    customer["name"] = name
                return customer
        customer = {"id": str(uuid.uuid4()), "tenant_id": tenant_id, "name": name, "created_at": _now()}
        self.customers[customer["id"]] = customer
        for id_type, value in (("email", email), ("phone", phone)):
            if value:
                self.identifiers[(tenant_id, id_type, value.lower())] = customer["id"]
        return customer

    async def get_customer_history(
        self, tenant_id: str, customer_id: str
    ) -> list[dict[str, Any]]:
        # Tiebreakern är INSÄTTNINGSORDNINGEN, inte id:t. Skillnaden är hela
        # poängen: `created_at` kommer från `datetime.now()`, vars upplösning
        # inte räcker när sex ärenden skapas i en snabb loop — på Windows kan
        # flera hamna på samma mikrosekund. Ordningen mellan dem blev då
        # godtycklig, och `history[:MAX_HISTORY_TICKETS]` i support_agent
        # plockade FEL tre ärenden. Agenten läste samtalet i skakad ordning
        # och trodde att kunden frågat något innan de gjort det.
        #
        # Ett första försök bröt likheter på `id`. Det var fel och värt att
        # skriva ut: id är ett slumpat uuid4, så ordningen blev deterministisk
        # inom en körning men fortfarande godtycklig mellan körningar — ett
        # flakigt test i stället för ett trasigt, vilket är sämre eftersom det
        # ser fixat ut.
        return sorted(
            (
                t for t in self.tickets.values()
                if t["customer_id"] == customer_id and t["tenant_id"] == tenant_id
            ),
            key=lambda t: (t["created_at"], self._ticket_order.get(t["id"], 0)),
            reverse=True,
        )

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
        ticket = {
            "id": str(uuid.uuid4()),
            "tenant_id": tenant_id,
            "customer_id": customer_id,
            "subject": subject,
            "category": category,
            "status": "open",
            "priority": priority,
            "escalation_reason": None,
            "channel": channel,
            "is_test": is_test,
            "created_at": _now(),
            "updated_at": _now(),
        }
        self.tickets[ticket["id"]] = ticket
        self._ticket_order[ticket["id"]] = len(self._ticket_order)
        conversation = {
            "id": str(uuid.uuid4()),
            "tenant_id": tenant_id,
            "ticket_id": ticket["id"],
            "channel": channel,
        }
        self.conversations[conversation["id"]] = conversation
        ticket["conversation_id"] = conversation["id"]
        return ticket

    async def get_ticket(self, tenant_id: str, ticket_id: str) -> dict[str, Any] | None:
        ticket = self.tickets.get(ticket_id)
        if ticket and ticket["tenant_id"] == tenant_id:
            return {**ticket, "messages": self.messages.get(ticket["conversation_id"], [])}
        return None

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
        ticket = self.tickets.get(ticket_id)
        if not ticket or ticket["tenant_id"] != tenant_id:
            return None
        if status and status_transition_allowed(ticket["status"], status):
            ticket["status"] = status
        if category:
            ticket["category"] = category
        if priority:
            ticket["priority"] = priority
        if escalation_reason:
            ticket["escalation_reason"] = escalation_reason
        if is_test is not None:
            ticket["is_test"] = is_test
        ticket["updated_at"] = _now()
        return ticket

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
        conversation = self.conversations.get(conversation_id)
        if not conversation or conversation["tenant_id"] != tenant_id:
            raise ValueError("Konversationen tillhör inte denna tenant.")
        if author is not None and author not in MEDDELANDE_AVSANDARE:
            # Samma villkor som ss_messages_author_check i migration 066.
            raise ValueError(f"Okänd avsändare: {author!r}")
        message = {
            "id": str(uuid.uuid4()),
            "tenant_id": tenant_id,
            "conversation_id": conversation_id,
            "direction": direction,
            "content": content,
            "sentiment": sentiment,
            "has_image": has_image,
            "author": author,
            "created_at": _now(),
        }
        self.messages.setdefault(conversation_id, []).append(message)
        return message

    async def get_messages(
        self, tenant_id: str, conversation_id: str
    ) -> list[dict[str, Any]]:
        conversation = self.conversations.get(conversation_id)
        if not conversation or conversation["tenant_id"] != tenant_id:
            return []
        return self.messages.get(conversation_id, [])

    async def get_messages_for_conversations(
        self, tenant_id: str, conversation_ids: list[str]
    ) -> dict[str, list[dict[str, Any]]]:
        svar: dict[str, list[dict[str, Any]]] = {}
        for conversation_id in conversation_ids:
            rader = await self.get_messages(tenant_id, conversation_id)
            if rader:
                svar[conversation_id] = rader
        return svar

    async def find_customer(self, tenant_id: str, *, email: str) -> dict[str, Any] | None:
        if not email:
            return None
        customer_id = self.identifiers.get((tenant_id, "email", email.lower()))
        return self.customers.get(customer_id) if customer_id else None

    async def list_trial_paminnelse_kandidater(self, *, idag: date) -> list[dict[str, Any]]:
        # Minnet har inga arbetsytor — tester fyller `self.trial_kandidater`
        # med färdiga rader (samma fält som Postgres-frågan returnerar) och
        # den här metoden filtrerar bara bort redan loggade påminnelser,
        # så att svepar-logiken kan mätas utan databas.
        rader = []
        for rad in getattr(self, "trial_kandidater", []):
            typ = "7_dagar" if rad.get("dagar_kvar") == 7 else "1_dag"
            if (rad["workspace_id"], typ) not in self.trial_paminnelser:
                rader.append(dict(rad))
        return rader

    async def ar_medlem(self, tenant_id: str, anvandare: str) -> bool:
        return str(anvandare) in self.medlemmar.get(tenant_id, set())

    async def list_notismottagare(self, tenant_id: str) -> list[dict[str, Any]]:
        return [copy.deepcopy(r) for r in self.notismottagare.get(tenant_id, []) if r.get("email")]

    async def spara_signaturfil(
        self, tenant_id: str, *, filnamn: str, mime: str, data: bytes
    ) -> dict[str, Any]:
        if not 1 <= len(filnamn) <= 200 or not 3 <= len(mime) <= 100 or not 1 <= len(data) <= 5242880:
            raise ValueError("signaturfiler-checken (210)")
        rad = {
            "id": str(uuid.uuid4()), "tenant_id": tenant_id, "filnamn": filnamn, "mime": mime,
            "storlek": len(data), "data": bytes(data), "created_at": datetime.now(timezone.utc),
        }
        self.signaturfiler.append(rad)
        return {k: rad[k] for k in ("id", "filnamn", "mime", "storlek")}

    async def hamta_signaturfil(self, fil_id: str) -> dict[str, Any] | None:
        for rad in self.signaturfiler:
            if rad["id"] == str(fil_id):
                return {"mime": rad["mime"], "filnamn": rad["filnamn"], "data": rad["data"]}
        return None

    async def rakna_signaturfiler(self, tenant_id: str) -> tuple[int, int]:
        rader = [r for r in self.signaturfiler if r["tenant_id"] == tenant_id]
        return len(rader), sum(r["storlek"] for r in rader)

    async def reservera_notis(
        self, tenant_id: str, *, user_id: str, handelse: str, objekt: str
    ) -> str | None:
        if handelse not in ("lead", "escalation", "meeting", "account_mail", "kalender"):
            raise ValueError(f"handelse={handelse!r} bryter mot notis_utskick-checken (176, 181).")
        if not 1 <= len(objekt) <= 200:
            raise ValueError("objekt ska vara 1 till 200 tecken (176).")
        nyckel = (tenant_id, user_id, handelse, objekt)
        if any((r["tenant_id"], r["user_id"], r["handelse"], r["objekt"]) == nyckel for r in self.notis_utskick):
            return None
        rad = {
            "id": str(uuid.uuid4()), "tenant_id": tenant_id, "user_id": user_id, "handelse": handelse,
            "objekt": objekt, "utfall": "reserverad", "created_at": datetime.now(timezone.utc),
        }
        self.notis_utskick.append(rad)
        return rad["id"]

    async def rakna_notiser(self, tenant_id: str, *, user_id: str, sedan: datetime) -> int:
        return sum(
            1 for r in self.notis_utskick
            if r["user_id"] == user_id and r["created_at"] >= sedan and r["utfall"] in ("skickad", "samlad")
        )

    async def satt_notis_utfall(self, tenant_id: str, notis_id: str, utfall: str) -> None:
        if utfall not in ("reserverad", "skickad", "samlad", "tyst"):
            raise ValueError(f"utfall={utfall!r} bryter mot notis_utskick-checken (176).")
        for r in self.notis_utskick:
            if r["id"] == notis_id and r["tenant_id"] == tenant_id:
                r["utfall"] = utfall

    async def slapp_notis(self, tenant_id: str, notis_id: str) -> None:
        self.notis_utskick = [
            r for r in self.notis_utskick if not (r["id"] == notis_id and r["tenant_id"] == tenant_id)
        ]

    async def spara_trial_paminnelse(
        self, *, workspace_id: str, typ: str, skickad_till: str
    ) -> bool:
        if (workspace_id, typ) in self.trial_paminnelser:
            return False
        self.trial_paminnelser[(workspace_id, typ)] = {
            "workspace_id": workspace_id,
            "typ": typ,
            "skickad_till": skickad_till,
            "created_at": _now(),
        }
        return True

    async def list_customer_emails(self, tenant_id: str) -> list[str]:
        return sorted(
            varde
            for (tid, typ, varde) in self.identifiers
            if tid == tenant_id and typ == "email"
        )

    async def anvandare_for_adress(self, adress: str) -> dict[str, Any] | None:
        # Samma rader som list_notismottagare (tester sätter `workspace_id` i
        # raden). En träff per (kund, användare); fler än en ger None.
        from .base import anvandaradress

        text = anvandaradress(adress)
        if text is None:
            return None
        traffar: dict[tuple[str, str], dict[str, Any]] = {}
        for tenant_id, rader in self.notismottagare.items():
            for r in rader:
                if str(r.get("email") or "").strip().lower() == text:
                    traffar[(tenant_id, str(r.get("user_id")))] = {
                        "user_id": str(r.get("user_id")),
                        "workspace_id": r.get("workspace_id"),
                        "tenant_id": tenant_id,
                        "email": r.get("email"),
                        "roll": r.get("roll"),
                        "locale": r.get("locale"),
                    }
        if len(traffar) != 1:
            return None
        return copy.deepcopy(next(iter(traffar.values())))

    # -- Samtalsläge (migration 066) ----------------------------------------

    async def get_chat_state(self, tenant_id: str, customer_id: str) -> dict[str, Any]:
        rad = self.chat_states.get((tenant_id, customer_id))
        return dict(rad) if rad else standard_samtalslage(tenant_id, customer_id)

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
        tidigare = self.chat_states.get((tenant_id, customer_id))
        nu = _now()
        if lage == "overlamnad":
            overlamnad_at = (
                tidigare["overlamnad_at"]
                if tidigare and tidigare["lage"] == "overlamnad" and tidigare["overlamnad_at"]
                else nu
            )
        else:
            overlamnad_at = None
        rad = {
            "tenant_id": tenant_id,
            "customer_id": customer_id,
            "lage": lage,
            "misslyckade_i_rad": misslyckade_i_rad,
            "erbjod_manniska": erbjod_manniska,
            "overlamnad_orsak": overlamnad_orsak,
            "overlamnad_ticket_id": overlamnad_ticket_id,
            "overlamnad_at": overlamnad_at,
            "sprak": sprak,
            "updated_at": nu,
        }
        self.chat_states[(tenant_id, customer_id)] = rad
        return dict(rad)

    async def list_chat_handovers(
        self, tenant_id: str, *, limit: int = 50
    ) -> list[dict[str, Any]]:
        rader = []
        for (tid, customer_id), rad in self.chat_states.items():
            if tid != tenant_id or rad["lage"] != "overlamnad":
                continue
            kund = self.customers.get(customer_id) or {}
            arende = self.tickets.get(rad.get("overlamnad_ticket_id") or "") or {}
            rader.append(
                {
                    **rad,
                    "customer_name": kund.get("name"),
                    "subject": arende.get("subject"),
                    "category": arende.get("category"),
                    # Kanalerna (bd snipe-36u): Chattar-vyn visar var kunden
                    # sitter, och att ett svar måste SKICKAS dit.
                    "channel": arende.get("channel"),
                    "is_test": bool(arende.get("is_test")),
                }
            )
        rader.sort(key=lambda r: r["updated_at"], reverse=True)
        return rader[:limit]

    # -- Kunskapsbas --------------------------------------------------------

    async def search_kb(
        self,
        tenant_id: str,
        query: str,
        embedding: list[float] | None = None,
        # 3, inte 5. Protokollet och PostgresStorage sa 3; bara minnet sa 5,
        # och alla åtta anropare använder default-värdet. Följden var att varje
        # test matade agenten med FEM artiklar där produktionen ger TRE — en
        # skillnad i vad modellen faktiskt läser, osynlig i båda filerna var
        # för sig. Hittad av tests/invariants/test_inv_store_001.py.
        limit: int = 3,
    ) -> list[dict[str, Any]]:
        # OBS: `embedding` ignoreras helt här — ren tokenöverlappning, aldrig
        # semantisk. Missar synonymer/ordformer ("betalsätt" mot
        # "Betalningsmetoder" delar inga tokens). Upptäckt 2026-08-07 när en
        # Gemini-embeddingnyckel sattes och en KB-sökbugg INTE försvann — den
        # gick att spåra hit, inte till PostgresStorage (som faktiskt kör
        # pgvector-cosine-likhet, se postgres.py). Kvalitetstester av
        # KB-sökning mot MemoryStorage bevisar därför ingenting om
        # embeddings-kvalitet — de måste köras mot PostgresStorage.
        query_tokens = _expand_query(_tokenize(query))
        if not query_tokens:
            return []
        # Migration 117: en utgången artikel är inte underlag längre. Svensk
        # dag, samma som Postgres-vägen; artikeln gäller hela sin sista dag.
        from zoneinfo import ZoneInfo

        idag = datetime.now(ZoneInfo("Europe/Stockholm")).date()
        scored = []
        for article in self.kb.get(tenant_id, []):
            giltig_till = article.get("giltig_till")
            if giltig_till and date.fromisoformat(str(giltig_till)) < idag:
                continue
            # P7 (beslut 3.2, 2026-12-05): säljfakta som lagts till direkt ur
            # webbplatsen har ingen människa granskat. De är till för Iris,
            # som får dem inramade, och når aldrig supportagentens sökning.
            if article.get("category") == "salj" and article.get("ursprung") == "webbplats":
                continue
            overlap = len(query_tokens & article["tokens"])
            title_overlap = len(query_tokens & article["title_tokens"])
            if overlap:
                # Titelträffar väger dubbelt så att rätt artikel vinner vid likvärdigt innehåll.
                scored.append(((overlap + 2 * title_overlap) / len(query_tokens), article))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [
            {"id": a["id"], "title": a["title"], "content": a["content"],
             "category": a["category"], "source_url": a.get("source_url"),
             "similarity": round(score, 2)}
            for score, a in scored[:limit]
            # Tröskeln var 0.2. Sedan svaret måste komma ur ärendets fack
            # (article_in_category) kostar en svag träff inget: den kan bara
            # användas om den ändå hör till rätt fack. Lägre tröskel ger därför
            # fler chanser att hitta RÄTT artikel utan att öppna för fel svar —
            # frågor som "hur snabbt kommer varan" föll tidigare mellan stolarna.
            if score >= 0.12
        ]

    async def kb_cachestatus(self, tenant_id: str) -> tuple[str, date | None]:
        from zoneinfo import ZoneInfo

        artiklar = self.kb.get(tenant_id, [])
        # Postgres har en räknare som en trigger höjer (migration 137). Här
        # räcker ett fingeravtryck av själva artiklarna: det byter värde vid
        # varje ändring, oavsett vilken metod som gjorde den.
        version = hashlib.sha256(
            json.dumps(artiklar, sort_keys=True, default=str).encode("utf-8")
        ).hexdigest()[:16]
        idag = datetime.now(ZoneInfo("Europe/Stockholm")).date()
        datum = [
            date.fromisoformat(str(a["giltig_till"]))
            for a in artiklar
            if a.get("giltig_till")
        ]
        kvar = [d for d in datum if d >= idag]
        return version, (min(kvar) if kvar else None)

    async def list_kb(self, tenant_id: str) -> list[dict[str, Any]]:
        return [
            {"id": a["id"], "title": a["title"], "content": a["content"],
             "category": a["category"], "source_url": a.get("source_url"),
             "giltig_till": a.get("giltig_till"), "is_placeholder": bool(a.get("is_placeholder")),
             "created_at": a["created_at"],
             # Säljfakta (migration 191). En kopia av beläggen: läsaren får
             # aldrig lagrets egen lista i handen.
             "slag": a.get("slag"), "produkt": a.get("produkt"),
             "belagg": [dict(b) for b in a["belagg"]] if a.get("belagg") is not None else None,
             "ursprung": a.get("ursprung"), "uppdaterad_at": a.get("uppdaterad_at")}
            for a in self.kb.get(tenant_id, [])
        ]

    @staticmethod
    def _krav_saljfalt(slag: str | None, ursprung: str | None) -> None:
        """Samma gränser som ss_knowledge_base_slag_check och
        ss_knowledge_base_ursprung_check (migration 191)."""
        from ..config import KB_URSPRUNG, SALJSLAG

        if slag is not None and slag not in SALJSLAG:
            raise ValueError(f"okänt slag för ett säljfaktum: {slag!r}")
        if ursprung is not None and ursprung not in KB_URSPRUNG:
            raise ValueError(f"okänt ursprung för en artikel: {ursprung!r}")

    def _rensa_exempel(self, tenant_id: str) -> None:
        """Eget innehåll kom in: tenantens exempelrader går (Storage.add_kb_article)."""
        self.kb[tenant_id] = [a for a in self.kb.get(tenant_id, []) if not a.get("is_placeholder")]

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
        # Samma gräns som databasens ss_knowledge_base_category_check, så att
        # ett test mot minneslagret faller där Postgres hade fallit.
        from ..config import KB_CATEGORIES

        if category not in KB_CATEGORIES:
            raise ValueError(f"okänd kategori för kunskapsbasen: {category!r}")
        self._krav_saljfalt(slag, ursprung)
        # Samma gräns som databasens unika index (migration 192): högst en
        # artikel ur webbplatsen per produkt och slag. Ingen await före
        # tillägget nedan, så prövningen och skrivningen är ett steg.
        if ursprung == "webbplats" and slag is not None and any(
            a.get("ursprung") == "webbplats" and a.get("slag") == slag
            and _produktindex(a.get("produkt")) == _produktindex(produkt)
            for a in self.kb.get(tenant_id, [])
        ):
            return None
        row = _kb_row(tenant_id, {"title": title, "content": content, "category": category})
        row["embedding"] = embedding
        row["source_url"] = source_url
        row["slag"] = slag
        row["produkt"] = produkt
        row["belagg"] = [dict(b) for b in belagg] if belagg is not None else None
        row["ursprung"] = ursprung
        row["uppdaterad_at"] = None
        # ISO-sträng, samma form som Postgres-vägens _row ger för en date-kolumn.
        row["giltig_till"] = str(giltig_till) if giltig_till else None
        row["is_placeholder"] = is_placeholder
        # Ingen await mellan rensningen och tillägget: atomiskt, som
        # transaktionen i Postgres-vägen.
        if not is_placeholder:
            self._rensa_exempel(tenant_id)
        self.kb.setdefault(tenant_id, []).append(row)
        return {
            "id": row["id"], "title": title, "category": category,
            "source_url": source_url, "giltig_till": row["giltig_till"],
            "is_placeholder": is_placeholder,
            "slag": slag, "produkt": produkt, "ursprung": ursprung,
        }

    async def delete_kb_article(self, tenant_id: str, artikel_id: str) -> bool:
        artiklar = self.kb.get(tenant_id, [])
        kvar = [a for a in artiklar if str(a["id"]) != str(artikel_id)]
        self.kb[tenant_id] = kvar
        return len(kvar) < len(artiklar)

    async def kb_utan_vektor(self, tenant_id: str, *, limit: int = 50) -> list[dict[str, Any]]:
        return [
            {"id": a["id"], "title": a["title"], "content": a["content"]}
            for a in self.kb.get(tenant_id, []) if a.get("embedding") is None
        ][:limit]

    async def satt_kb_produkt(
        self, tenant_id: str, artikel_id: str, *, produkt: str | None, title: str
    ) -> bool:
        artiklar = self.kb.get(tenant_id, [])
        for rad in artiklar:
            if str(rad["id"]) != str(artikel_id) or rad.get("category") != "salj" or not rad.get("slag"):
                continue
            # Samma gräns som databasens unika index (migration 192): högst en
            # artikel ur webbplatsen per produkt och slag.
            if rad.get("ursprung") == "webbplats" and any(
                a is not rad and a.get("ursprung") == "webbplats" and a.get("slag") == rad["slag"]
                and _produktindex(a.get("produkt")) == _produktindex(produkt)
                for a in artiklar
            ):
                return False
            rad.update(
                produkt=produkt, title=title,
                tokens=_tokenize(title + " " + rad["content"]), title_tokens=_tokenize(title),
            )
            return True
        return False

    async def satt_kb_forslag_produkt(
        self, tenant_id: str, forslag_id: str, *, produkt: str | None, title: str
    ) -> bool:
        for f in self.kb_forslag.get(tenant_id, []):
            if f["id"] == str(forslag_id) and f["status"] == "vantar" and f.get("slag"):
                f.update(produkt=produkt, title=title)
                return True
        return False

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
        # Samma gräns som databasens unika index (migration 192): högst en
        # pågående per kund. Ingen await mellan prövningen och tillägget.
        if status == "pagar" and any(r["status"] == "pagar" for r in self.kb_skanningar.get(tenant_id, [])):
            return None
        nu = datetime.now(timezone.utc).isoformat()
        rad = {
            "id": str(uuid.uuid4()), "tenant_id": tenant_id, "webbplats": webbplats,
            "status": status, "startad_av": startad_av, "sidor": None, "lasbara_sidor": None,
            "forslag": 0, "redan_fanns": 0, "fel": fel, "fel_kod": fel_kod, "startad_at": nu,
            "klar_at": nu if status != "pagar" else None,
            "profiler": list(profiler) if profiler is not None else None,
            "adresser": list(adresser) if adresser is not None else None,
            "forlopp": None, "utfall": None,
        }
        self.kb_skanningar.setdefault(tenant_id, []).append(rad)
        return copy.deepcopy(rad)

    async def satt_kb_skanning_forlopp(self, tenant_id: str, skanning_id: str, forlopp: dict[str, Any]) -> None:
        for rad in self.kb_skanningar.get(tenant_id, []):
            if rad["id"] == str(skanning_id) and rad["status"] == "pagar":
                rad["forlopp"] = copy.deepcopy(forlopp)

    async def avbryt_pagaende_kb_skanningar(self, tenant_id: str, *, fel: str, fel_kod: str) -> int:
        antal = 0
        for rad in self.kb_skanningar.get(tenant_id, []):
            if rad["status"] == "pagar":
                rad.update(status="fel", fel=fel, fel_kod=fel_kod, klar_at=datetime.now(timezone.utc).isoformat())
                antal += 1
        return antal

    async def list_kb_skanningar(self, tenant_id: str, *, limit: int = 20) -> list[dict[str, Any]]:
        rader = self.kb_skanningar.get(tenant_id, [])
        # Rader från före migration 192 saknar koden: null, som i Postgres.
        return [{"fel_kod": None, **copy.deepcopy(r)} for r in reversed(rader)][: max(0, limit)]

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
        for rad in self.kb_skanningar.get(tenant_id, []):
            if rad["id"] == str(skanning_id):
                rad.update(
                    status=status, sidor=sidor, lasbara_sidor=lasbara_sidor, forslag=forslag,
                    redan_fanns=redan_fanns, fel=fel, fel_kod=fel_kod,
                    klar_at=datetime.now(timezone.utc).isoformat(),
                    utfall=copy.deepcopy(utfall) if utfall is not None else None,
                )

    async def senaste_kb_skanning(self, tenant_id: str) -> dict[str, Any] | None:
        rader = self.kb_skanningar.get(tenant_id, [])
        return {"fel_kod": None, **copy.deepcopy(rader[-1])} if rader else None

    async def list_kb_forslag(self, tenant_id: str, *, status: str | None = None) -> list[dict[str, Any]]:
        rader = [f for f in self.kb_forslag.get(tenant_id, []) if status is None or f["status"] == status]
        # Rader från före migration 191 saknar säljfälten: null, som i Postgres.
        return [
            {"slag": None, "produkt": None, "belagg": None, "ersatter_artikel_id": None, **copy.deepcopy(f)}
            for f in rader
        ]

    async def add_kb_forslag(
        self, tenant_id: str, skanning_id: str, forslag: list[dict[str, Any]]
    ) -> int:
        nu = datetime.now(timezone.utc).isoformat()
        for f in forslag:
            self.kb_forslag.setdefault(tenant_id, []).append({
                "id": str(uuid.uuid4()), "tenant_id": tenant_id, "skanning_id": str(skanning_id),
                "title": f["title"], "content": f["content"], "category": f["category"],
                "source_url": f.get("source_url"), "confidence": f.get("confidence"),
                "varningar": list(f.get("varningar") or []), "status": "vantar",
                "artikel_id": None, "created_at": nu, "beslutad_at": None,
                "slag": f.get("slag"), "produkt": f.get("produkt"),
                "belagg": [dict(b) for b in f["belagg"]] if f.get("belagg") is not None else None,
                "ersatter_artikel_id": str(f["ersatter_artikel_id"]) if f.get("ersatter_artikel_id") else None,
            })
        return len(forslag)

    async def besluta_kb_forslag(
        self, tenant_id: str, forslag_id: str, *, status: str, artikel_id: str | None = None
    ) -> dict[str, Any] | None:
        for f in self.kb_forslag.get(tenant_id, []):
            if f["id"] == str(forslag_id) and f["status"] == "vantar":
                f.update(status=status, artikel_id=artikel_id, beslutad_at=datetime.now(timezone.utc).isoformat())
                return dict(f)
        return None

    async def hamta_vantande_kb_forslag(self, tenant_id: str, forslag_id: str) -> dict[str, Any] | None:
        for f in self.kb_forslag.get(tenant_id, []):
            if f["id"] == str(forslag_id) and f["status"] == "vantar":
                return dict(f)
        return None

    async def lagg_till_kb_forslag(
        self, tenant_id: str, forslag_id: str, *, embedding: list[float] | None
    ) -> dict[str, Any] | None:
        # Ingen await mellan kontrollen och skrivningarna: atomiskt i en
        # händelseloop, som transaktionen i Postgres-vägen.
        for f in self.kb_forslag.get(tenant_id, []):
            if f["id"] == str(forslag_id) and f["status"] == "vantar":
                from ..config import KB_CATEGORIES

                # Databasens gräns gäller artikeln, inte förslaget (se add_kb_article).
                if f["category"] not in KB_CATEGORIES:
                    raise ValueError(f"okänd kategori för kunskapsbasen: {f['category']!r}")
                self._krav_saljfalt(f.get("slag"), None)
                nu = datetime.now(timezone.utc).isoformat()
                ursprung = "forslag" if f.get("slag") else None
                belagg = [dict(b) for b in f["belagg"]] if f.get("belagg") is not None else None
                # P7: förslaget ersätter en artikel som själv kom från
                # webbplatsen. Bara kundens egen rad (self.kb[tenant_id]), och
                # aldrig en artikel kunden skrivit själv (ursprung None).
                gammal = next(
                    (
                        a for a in self.kb.get(tenant_id, [])
                        if f.get("ersatter_artikel_id")
                        and str(a["id"]) == str(f["ersatter_artikel_id"])
                        and a.get("ursprung")
                    ),
                    None,
                )
                if gammal is not None:
                    gammal.update(
                        title=f["title"], content=f["content"], category=f["category"],
                        tokens=_tokenize(f["title"] + " " + f["content"]), title_tokens=_tokenize(f["title"]),
                        embedding=embedding, source_url=f.get("source_url"), slag=f.get("slag"),
                        produkt=f.get("produkt"), belagg=belagg, ursprung=ursprung or gammal.get("ursprung"),
                        uppdaterad_at=nu,
                    )
                    row = gammal
                else:
                    row = _kb_row(tenant_id, {"title": f["title"], "content": f["content"], "category": f["category"]})
                    row["embedding"] = embedding
                    row["source_url"] = f.get("source_url")
                    row["giltig_till"] = None
                    row["is_placeholder"] = False
                    row["slag"] = f.get("slag")
                    row["produkt"] = f.get("produkt")
                    row["belagg"] = belagg
                    row["ursprung"] = ursprung
                    row["uppdaterad_at"] = None
                    self._rensa_exempel(tenant_id)
                    self.kb.setdefault(tenant_id, []).append(row)
                f.update(status="tillagd", artikel_id=str(row["id"]), beslutad_at=nu)
                return {"id": row["id"], "title": f["title"], "category": f["category"],
                        "source_url": f.get("source_url"), "giltig_till": row.get("giltig_till"),
                        "is_placeholder": False, "slag": row.get("slag"), "produkt": row.get("produkt"),
                        "ursprung": row.get("ursprung")}
        return None

    async def satt_kb_vektor(self, tenant_id: str, artikel_id: str, embedding: list[float]) -> None:
        for a in self.kb.get(tenant_id, []):
            if str(a["id"]) == str(artikel_id):
                a["embedding"] = embedding

    # -- Kanaler & metrics --------------------------------------------------

    async def get_channel_config(self, tenant_id: str, channel: str) -> dict[str, Any]:
        override = self.channel_overrides.get((tenant_id, channel))
        if override:
            return override
        return _GLOBAL_CHANNEL_CONFIGS.get(channel, _GLOBAL_CHANNEL_CONFIGS["web"])

    async def save_context_doc(
        self, tenant_id: str, *, kind: str, content: str, source: str = ""
    ) -> dict[str, Any]:
        existing = [d for d in self.context_docs.get(tenant_id, []) if d["kind"] == kind]
        version = max((d["version"] for d in existing), default=0) + 1
        doc = {
            "id": str(uuid.uuid4()),
            "tenant_id": tenant_id,
            "kind": kind,
            "content": content,
            "source": source,
            "version": version,
            "created_at": _now(),
        }
        self.context_docs.setdefault(tenant_id, []).append(doc)
        return doc

    async def list_context_docs(
        self, tenant_id: str, *, kind: str | None = None
    ) -> list[dict[str, Any]]:
        docs = self.context_docs.get(tenant_id, [])
        if kind:
            docs = [d for d in docs if d["kind"] == kind]
        # Versionen bryter lika tidsstämplar: två sparningar inom samma
        # klockslag (Windows upplösning ~15 ms) ska ändå ge nyast först.
        return sorted(docs, key=lambda d: (d["created_at"], d.get("version") or 0), reverse=True)

    async def get_latest_context_doc(self, tenant_id: str, *, kind: str) -> dict[str, Any] | None:
        docs = [d for d in self.context_docs.get(tenant_id, []) if d["kind"] == kind]
        if not docs:
            return None
        return max(docs, key=lambda d: d["version"])

    async def list_due_send_queue(self, tenant_id: str, now) -> list[dict[str, Any]]:
        # trad_svarad_at speglar Postgres-joinen mot outreach_threads.
        tradar = self.outreach_threads.get(tenant_id, {})
        return sorted(
            (
                {**item, "trad_svarad_at": (tradar.get(item.get("thread_id")) or {}).get("last_inbound_at")}
                for item in self.send_queue.get(tenant_id, [])
                if item["status"] == "queued" and item["scheduled_at"] <= now
            ),
            key=lambda item: item["scheduled_at"],
        )

    async def godkand_ko_ordning(self, tenant_id: str) -> list[dict[str, Any]]:
        def godkand(item: dict[str, Any]) -> bool:
            gc = item.get("gate_checks") or {}
            if isinstance(gc, str):
                gc = json.loads(gc)
            return gc.get("approved_by") == "human"

        poster = [i for i in self.send_queue.get(tenant_id, []) if i["status"] == "queued" and godkand(i)]
        poster.sort(key=lambda i: (str(i.get("scheduled_at") or ""), str(i.get("created_at") or "")))
        return [{"id": i["id"], "scheduled_at": i.get("scheduled_at")} for i in poster]

    async def utskickskons_lage(self, tenant_id: str, *, nu: Any) -> dict[str, Any]:
        def tid(varde: Any) -> datetime | None:
            if isinstance(varde, str):
                try:
                    varde = datetime.fromisoformat(varde)
                except ValueError:
                    return None
            if not isinstance(varde, datetime):
                return None
            return varde if varde.tzinfo else varde.replace(tzinfo=timezone.utc)

        per_status: dict[str, int] = {}
        sparrar: dict[tuple[Any, Any], int] = {}
        koade: dict[tuple[Any, Any], int] = {}
        forsenade = 0
        senast: datetime | None = None
        for item in self.send_queue.get(tenant_id, []):
            status = str(item.get("status") or "")
            per_status[status] = per_status.get(status, 0) + 1
            gc = item.get("gate_checks") or {}
            if isinstance(gc, str):
                gc = json.loads(gc)
            if status in ("queued", "blocked"):
                nyckel = (gc.get("send_guard_regel"), gc.get("send_guard_orsak"))
                sparrar[nyckel] = sparrar.get(nyckel, 0) + 1
                koade[nyckel] = koade.get(nyckel, 0) + (status == "queued")
            planerad = tid(item.get("scheduled_at"))
            if status == "queued" and planerad is not None and planerad < nu - timedelta(hours=1):
                forsenade += 1
            if status == "sent":
                skickad = tid(item.get("behandlad_at")) or planerad
                if skickad is not None and (senast is None or skickad > senast):
                    senast = skickad
        return {
            "per_status": per_status,
            "sparrar": [{"regel": r, "orsak": o, "antal": n, "koade": koade[(r, o)]} for (r, o), n in sparrar.items()],
            "forsenade": forsenade,
            "senast_skickad": senast,
        }

    async def update_send_queue_status(
        self, tenant_id: str, item_id: str, *, status: str, gate_checks: dict[str, Any]
    ) -> None:
        for item in self.send_queue.get(tenant_id, []):
            if item["id"] == item_id:
                if item.get("status") != status:
                    # Som triggern gallring_behandlad (migration 141): en ny status stämplar
                    # behandlad_at, som köns läge läser som tiden posten skickades.
                    item["behandlad_at"] = _now()
                item["status"] = status
                item["gate_checks"] = gate_checks
                return

    # -- Omfånget (planen P11 steg 3) -------------------------------------

    def _syns_pid(self, tenant_id: str, prospect_id: Any) -> bool:
        if omfang.aktivt() is None:
            return True
        rad = next((p for p in self.prospects.get(tenant_id, []) if str(p["id"]) == str(prospect_id)), None)
        return omfang.syns_prospekt(rad)

    def _syns_trad(self, tenant_id: str, thread_id: Any) -> bool:
        if omfang.aktivt() is None:
            return True
        trad = self.outreach_threads.get(tenant_id, {}).get(str(thread_id)) or {}
        return self._syns_pid(tenant_id, trad.get("prospect_id"))

    def _syns_jobb(self, tenant_id: str, job_id: str) -> bool:
        rad = self.leads_job_ledger.get(job_id) or {}
        return omfang.syns_korning(rad.get("korning") if isinstance(rad.get("korning"), dict) else None)

    def _syns_rad(self, tenant_id: str, rad: Any, slag: str) -> bool:
        if not isinstance(rad, dict):
            return False
        if slag == "prospekt":
            return omfang.syns_prospekt(rad)
        if slag == "prospect_id":
            return self._syns_pid(tenant_id, rad.get("prospect_id"))
        if slag == "valfritt_prospect_id":
            # En rad utan lead (supportens agentkörning) bär ingen insyn.
            return rad.get("prospect_id") is None or self._syns_pid(tenant_id, rad.get("prospect_id"))
        if slag == "thread_id":
            return self._syns_trad(tenant_id, rad.get("thread_id"))
        if slag == "korning":
            return omfang.syns_korning(rad.get("korning") if isinstance(rad.get("korning"), dict) else None)
        raise ValueError(slag)

    def _omfang_filtrera(self, tenant_id: str, resultat: Any, slag: str) -> Any:
        if slag == "nyckel_prospekt":
            return {k: v for k, v in resultat.items() if self._syns_pid(tenant_id, k)}
        if slag == "mangd_prospekt":
            return {p for p in resultat if self._syns_pid(tenant_id, p)}
        if isinstance(resultat, list):
            return [r for r in resultat if self._syns_rad(tenant_id, r, slag)]
        return resultat if self._syns_rad(tenant_id, resultat, slag) else None

    @_omfangsfilter("prospect_id")
    async def get_outreach_thread(self, tenant_id: str, thread_id: str) -> dict[str, Any] | None:
        thread = self.outreach_threads.get(tenant_id, {}).get(thread_id)
        if thread is None:
            return None
        # Speglar SQL-joinens prospect_email/company_name. Utan dem var
        # minnesvarianten en lögn om vad produktionen returnerar — och
        # svarshanteringens suppressions-väg blev tyst tom i test medan den
        # fungerade mot Postgres (upptäckt 2026-08-26, exakt den divergens
        # kommentaren nedan varnar för).
        prospekt = next(
            (p for p in self.prospects.get(tenant_id, []) if p["id"] == thread.get("prospect_id")),
            None,
        )
        # Prospektets värden när prospektet finns (joinens semantik); annars
        # behålls det tråden själv bär — fixturer seedar fälten direkt på
        # tråddicten, och en LEFT JOIN skriver inte över med NULL.
        berikad = dict(thread)
        if prospekt:
            berikad["prospect_email"] = prospekt.get("contact_email")
            berikad["company_name"] = prospekt.get("company_name")
        else:
            berikad.setdefault("prospect_email", None)
            berikad.setdefault("company_name", None)
        # Speglar SQL:s coalesce(nullif(t.svarsadress, ''), p.contact_email).
        berikad["mottagare"] = berikad.get("svarsadress") or berikad.get("prospect_email")
        return berikad

    # -- Underlaget send_guard dömer på (DEL 2.3) ---------------------------
    # Samma signaturer och samma normalisering som PostgresStorage. Skiljer de
    # sig åt är minnesvägen en lögn om vad produktionen gör.

    async def list_suppressions(self, tenant_id: str) -> set[str]:
        return {
            str(rad["email"]).strip().casefold()
            for rad in self.suppressions.get(tenant_id, [])
        }

    async def list_begransade(self, tenant_id: str) -> set[str]:
        # Global, som behandlingsbegransningar (migration 124): tenant_id
        # påverkar inte svaret.
        return {
            str(rad["email"]).strip().casefold()
            for rad in self.behandlingsbegransningar
            if rad.get("havd_at") is None
        }

    async def avregistreringstoken(self, tenant_id: str, *, email: str) -> str:
        adress = str(email or "").strip().casefold()
        if not adress:
            raise ValueError("avregistreringstoken kräver en e-postadress.")
        from ..leads.utskicksfot import ny_token

        lankar = self.avregistreringslankar.setdefault(tenant_id, {})
        if adress not in lankar:
            lankar[adress] = ny_token()
        return lankar[adress]

    async def add_suppression(self, tenant_id: str, *, email: str, reason: str) -> None:
        adress = str(email or "").strip().casefold()
        if not adress:
            raise ValueError("add_suppression kräver en e-postadress.")
        rader = self.suppressions.setdefault(tenant_id, [])
        if any(str(r["email"]).strip().casefold() == adress for r in rader):
            return  # Idempotent: en andra avregistrering är inte ett fel.
        rader.append(
            {
                "id": str(uuid.uuid4()),
                "tenant_id": tenant_id,
                "email": adress,
                "reason": reason,
                "created_at": datetime.now(timezone.utc),
            }
        )

    async def count_sent_outreach(self, tenant_id: str, *, since=None) -> int:
        return sum(
            1
            for m in self.outreach_messages.get(tenant_id, [])
            if m.get("direction") == "outbound"
            and m.get("sent_at") is not None
            and (since is None or m["sent_at"] >= since)
        )

    async def storsta_dagsvolym(self, tenant_id: str, *, dagar: int = 7) -> int:
        from zoneinfo import ZoneInfo

        stockholm = ZoneInfo("Europe/Stockholm")
        nu = datetime.now(timezone.utc)
        grans = nu - timedelta(days=dagar)
        # Innevarande svensk dag räknas INTE, samma som Postgres-varianten:
        # taket jagar annars sin egen svans och binder aldrig.
        idag = nu.astimezone(stockholm).date()
        per_dag: dict[date, int] = {}
        for m in self.outreach_messages.get(tenant_id, []):
            if m.get("direction") != "outbound" or not m.get("sent_at"):
                continue
            t = m["sent_at"]
            if isinstance(t, str):
                try:
                    t = datetime.fromisoformat(t)
                except ValueError:
                    continue
            if t.tzinfo is None:
                t = t.replace(tzinfo=timezone.utc)
            if t < grans:
                continue
            dag = t.astimezone(stockholm).date()
            if dag >= idag:
                continue
            per_dag[dag] = per_dag.get(dag, 0) + 1
        return max(per_dag.values(), default=0)

    async def leveransutfall(self, tenant_id: str, *, dagar: int = 14) -> dict[str, int]:
        grans = datetime.now(timezone.utc) - timedelta(days=dagar)
        ut = {"skickade": 0, "studsade": 0, "klagomal": 0}
        for m in self.outreach_messages.get(tenant_id, []):
            t = m.get("sent_at")
            if m.get("direction") != "outbound" or not t:
                continue
            if isinstance(t, str):
                t = datetime.fromisoformat(t)
            if t.tzinfo is None:
                t = t.replace(tzinfo=timezone.utc)
            if t < grans:
                continue
            ut["skickade"] += 1
            if m.get("leverans") == "studs":
                ut["studsade"] += 1
            elif m.get("leverans") == "klagomal":
                ut["klagomal"] += 1
        return ut

    async def utskick_for_studs(
        self, tenant_id: str, *, fran_adress: str, mottagare: str, original_id: str | None, dagar: int = 30
    ) -> str | None:
        grans = datetime.now(timezone.utc) - timedelta(days=dagar)
        fran, till = fran_adress.strip().lower(), mottagare.strip().lower()
        kandidater: list[tuple[bool, datetime, str]] = []
        for m in self.outreach_messages.get(tenant_id, []):
            t = m.get("sent_at")
            if m.get("direction") != "outbound" or not t:
                continue
            if isinstance(t, str):
                t = datetime.fromisoformat(t)
            if t.tzinfo is None:
                t = t.replace(tzinfo=timezone.utc)
            if t < grans or str(m.get("fran_adress") or "").lower() != fran:
                continue
            trad = await self.get_outreach_thread(tenant_id, m.get("thread_id")) or {}
            if str(trad.get("mottagare") or "").strip().lower() != till:
                continue
            kandidater.append((bool(original_id) and m.get("leverantor_id") == original_id, t, m["id"]))
        return max(kandidater)[2] if kandidater else None

    async def markera_leverans(self, tenant_id: str, message_id: str, *, utfall: str, at) -> dict[str, Any] | None:
        for m in self.outreach_messages.get(tenant_id, []):
            if m["id"] == message_id and m.get("direction") == "outbound":
                # Ett klagomål väger tyngre än en studs och skrivs aldrig över.
                if m.get("leverans") != "klagomal":
                    m["leverans"], m["leverans_at"] = utfall, at
                return m
        return None

    async def last_contact_with_company(
        self, tenant_id: str, foretagsnyckel: str, *, utom_trad: str | None = None
    ):
        if not foretagsnyckel:
            return None
        tidpunkter = [
            m["sent_at"]
            for m in self.outreach_messages.get(tenant_id, [])
            if m.get("direction") == "outbound"
            and m.get("sent_at") is not None
            and m.get("foretagsnyckel") == foretagsnyckel
            and (utom_trad is None or m.get("thread_id") != utom_trad)
        ]
        return max(tidpunkter) if tidpunkter else None

    @_omfangsfilter("thread_id")
    async def get_send_queue_item(self, tenant_id: str, item_id: str) -> dict[str, Any] | None:
        for item in self.send_queue.get(tenant_id, []):
            if item["id"] == item_id:
                return item
        return None

    @_omfangsfilter("thread_id")
    async def senaste_ko_for_trad(self, tenant_id: str, thread_id: str) -> dict[str, Any] | None:
        poster = [i for i in self.send_queue.get(tenant_id, []) if i["thread_id"] == thread_id]
        return poster[-1] if poster else None

    async def update_outreach_message_text(
        self, tenant_id: str, message_id: str, *, subject: str, body: str
    ) -> None:
        for message in self.outreach_messages.get(tenant_id, []):
            if message["id"] == message_id and message["sent_at"] is None:
                message["subject"] = subject
                message["body"] = body
                return

    @_omfangsfilter("thread_id")
    async def get_pending_outreach_message(
        self, tenant_id: str, thread_id: str
    ) -> dict[str, Any] | None:
        candidates = [
            m
            for m in self.outreach_messages.get(tenant_id, [])
            if m["thread_id"] == thread_id and m["direction"] == "outbound"
            and m["sent_at"] is None and m.get("kasserad_at") is None
        ]
        return candidates[-1] if candidates else None

    async def mark_outreach_message_sent(
        self, tenant_id: str, message_id: str, sent_at, *, avsandare: dict[str, Any] | None = None
    ) -> None:
        for message in self.outreach_messages.get(tenant_id, []):
            if message["id"] == message_id:
                message["sent_at"] = sent_at
                if avsandare is not None:
                    message.update(utgaende_avsandare(avsandare))
                return

    # -- Avsändare, mejlval och svarskod (migration 186) ---------------------

    def _avsandarrader(self, tenant_id: str) -> list[dict[str, Any]]:
        if not hasattr(self, "avsandare"):
            self.avsandare: dict[str, list[dict[str, Any]]] = {}
        return self.avsandare.setdefault(tenant_id, [])

    async def list_avsandare(self, tenant_id: str) -> list[dict[str, Any]]:
        rader = self._avsandarrader(tenant_id)
        return [dict(r) for r in sorted(rader, key=lambda r: (not r["standard"], r["created_at"]))]

    async def spara_avsandare(self, tenant_id: str, falt: dict[str, Any]) -> dict[str, Any]:
        adress = _avsandaradress(falt)
        rader = self._avsandarrader(tenant_id)
        rad = next((r for r in rader if r["adress"] == adress), None)
        if rad is None:
            f = kontrollera_avsandare(falt, ny=True)
            if f["slag"] == "snajp" and any(
                r["adress"] == f["adress"] and r["slag"] == "snajp"
                for kund, andra in self.avsandare.items() if kund != tenant_id for r in andra
            ):
                # Det unika indexet på Snajp-adresser över alla kunder (186).
                raise ValueError("Snajp-adressen är upptagen av en annan kund.")
            nu = _now()
            rad = {
                "id": str(uuid.uuid4()), "tenant_id": tenant_id, "namn": f.get("namn", ""),
                "adress": f["adress"], "slag": f["slag"], "signatur": f.get("signatur"),
                "svarslage": f.get("svarslage", "direkt"), "vidare_till": f.get("vidare_till"),
                "anvandare_id": f.get("anvandare_id"), "standard": False,
                "created_at": nu, "updated_at": nu,
            }
            rader.append(rad)
            return dict(rad)
        f = kontrollera_avsandare(falt, ny=False)
        f.pop("adress", None)
        rad.update(f)
        rad["updated_at"] = _now()
        return dict(rad)

    async def andra_avsandare(
        self, tenant_id: str, avsandare_id: str, falt: dict[str, Any]
    ) -> dict[str, Any] | None:
        f = kontrollera_avsandare(falt, ny=False)
        f.pop("adress", None)
        rad = next((r for r in self._avsandarrader(tenant_id) if r["id"] == avsandare_id), None)
        if rad is None:
            return None
        rad.update(f)
        rad["updated_at"] = _now()
        return dict(rad)

    async def satt_standardavsandare(self, tenant_id: str, avsandare_id: str) -> bool:
        rader = self._avsandarrader(tenant_id)
        if not any(r["id"] == avsandare_id for r in rader):
            return False
        for r in rader:
            r["standard"] = r["id"] == avsandare_id
        return True

    async def ta_bort_avsandare(self, tenant_id: str, avsandare_id: str) -> bool:
        rader = self._avsandarrader(tenant_id)
        kvar = [r for r in rader if r["id"] != avsandare_id]
        self.avsandare[tenant_id] = kvar
        # Som nyckeln i Postgres (migration 205, on delete set null): produkten
        # pekar inte på en avsändare som inte finns.
        for produkt in self.leads_produkter:
            if produkt["tenant_id"] == tenant_id and produkt.get("avsandare_id") == avsandare_id:
                produkt["avsandare_id"] = None
        return len(kvar) != len(rader)

    async def satt_mejlval(self, tenant_id: str, mejlval: str | None) -> None:
        val = kontrollera_mejlval(mejlval)
        if tenant_id in self.tenants:
            self.tenants[tenant_id]["mejlval"] = val

    async def sakra_svarskod(self, tenant_id: str, thread_id: str) -> str | None:
        trad = self.outreach_threads.get(tenant_id, {}).get(thread_id)
        if trad is None:
            return None
        if not trad.get("svarskod"):
            trad["svarskod"] = ny_svarskod()
        return trad["svarskod"]

    async def trad_for_svarskod(self, kod: str) -> dict[str, Any] | None:
        if not ar_svarskod(kod):
            return None
        for tenant_id, tradar in self.outreach_threads.items():
            for trad in tradar.values():
                if trad.get("svarskod") == kod:
                    return {"tenant_id": tenant_id, "thread_id": trad["id"]}
        return None

    async def kund_for_snajpadress(self, adress: str) -> dict[str, Any] | None:
        text = str(adress or "").strip().lower()
        for tenant_id, rader in getattr(self, "avsandare", {}).items():
            for r in rader:
                if r["slag"] == "snajp" and r["adress"] == text:
                    return {"tenant_id": tenant_id, "avsandare_id": r["id"]}
        return None

    async def kund_har_mejlat(self, tenant_id: str, adress: str) -> bool:
        text = str(adress or "").strip().lower()
        if not text:
            return False
        prospekt = {p["id"]: p for p in self.prospects.get(tenant_id, [])}
        for trad in self.outreach_threads.get(tenant_id, {}).values():
            p = prospekt.get(trad.get("prospect_id")) or {}
            if text in {str(trad.get("svarsadress") or "").strip().lower(), str(p.get("contact_email") or "").strip().lower()}:
                return True
        return False

    async def vidarebefordringar_sedan(self, tenant_id: str, sedan) -> int:
        def tid(v):
            return datetime.fromisoformat(v) if isinstance(v, str) else v

        return sum(
            1 for e in self.platform_events
            if e.get("tenant_id") == tenant_id and e.get("source") == "svarsmottagning_vidare"
            and tid(e.get("created_at")) >= sedan
        )

    async def snajpadress_skickade(self, doman: str, fran) -> int:
        text = str(doman or "").strip().lower()
        if not text:
            return 0
        antal = 0
        for meddelanden in self.outreach_messages.values():
            for m in meddelanden:
                skickat = m.get("sent_at")
                if isinstance(skickat, str):
                    skickat = datetime.fromisoformat(skickat)
                if skickat and skickat >= fran and str(m.get("fran_adress") or "").endswith("@" + text):
                    antal += 1
        return antal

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
        message = {
            "id": str(uuid.uuid4()),
            "tenant_id": tenant_id,
            "thread_id": thread_id,
            "direction": "outbound",
            "body": body,
            "subject": subject,
            "humanizer_variant": humanizer_variant,
            "sent_at": None,
            "created_at": _meddelandetid(),
            "kasserad_at": None,
            "kampanj_id": kampanj_id,
        }
        queue_item = {
            "id": str(uuid.uuid4()),
            "tenant_id": tenant_id,
            "thread_id": thread_id,
            "scheduled_at": scheduled_at,
            "status": status,
            "gate_checks": dict(gate_checks or {}),
            "created_at": _now(),
        }
        self.outreach_messages.setdefault(tenant_id, []).append(message)
        self.send_queue.setdefault(tenant_id, []).append(queue_item)
        return {"message": message, "queue_item": queue_item}

    @_omfangsfilter("prospect_id")
    async def kampanjens_poster(self, tenant_id: str, kampanj_id: str) -> list[dict[str, Any]]:
        meddelanden = self.outreach_messages.get(tenant_id, [])
        ut = []
        for m in meddelanden:
            if m.get("kampanj_id") != kampanj_id:
                continue
            trad = self.outreach_threads.get(tenant_id, {}).get(m["thread_id"]) or {}
            prospekt = next((p for p in self.prospects.get(tenant_id, []) if p["id"] == trad.get("prospect_id")), {})
            post = next(
                (q for q in reversed(self.send_queue.get(tenant_id, [])) if q["thread_id"] == m["thread_id"]), {}
            )
            ut.append({
                "queue_item_id": post.get("id"),
                "status": post.get("status"),
                "prospect_id": trad.get("prospect_id"),
                "company_name": prospekt.get("company_name"),
                "email": trad.get("prospect_email") or prospekt.get("contact_email"),
                "sent_at": m.get("sent_at"),
                "svar": bool(m.get("sent_at")) and any(
                    i["thread_id"] == m["thread_id"] and i.get("direction") == "inbound"
                    and str(i.get("created_at")) > str(m["sent_at"])
                    for i in meddelanden
                ),
            })
        return ut

    @_omfangsfilter("prospect_id")
    async def find_outreach_thread(
        self, tenant_id: str, *, prospect_id: str
    ) -> dict[str, Any] | None:
        # Läsdelen av ensure_outreach_thread — se base.py: en GET får inte
        # lämna en tom tråd efter sig.
        for thread in self.outreach_threads.get(tenant_id, {}).values():
            if thread.get("prospect_id") == prospect_id:
                return thread
        return None

    async def ensure_outreach_thread(
        self, tenant_id: str, *, prospect_id: str
    ) -> dict[str, Any]:
        trådar = self.outreach_threads.setdefault(tenant_id, {})
        for thread in trådar.values():
            if thread.get("prospect_id") == prospect_id:
                return thread
        thread = {
            "id": str(uuid.uuid4()),
            "tenant_id": tenant_id,
            "prospect_id": prospect_id,
            "offer_id": None,
            "language_state": "sv",
            "last_inbound_at": None,
            # Migration 175: tom betyder prospektets kontaktadress.
            "svarsadress": None,
            "svarsnamn": None,
            "created_at": _now(),
        }
        trådar[thread["id"]] = thread
        return thread

    async def tilldela_erbjudande(self, tenant_id: str, thread_id: str, *, nyckel: str) -> str:
        thread = self.outreach_threads.get(tenant_id, {}).get(thread_id)
        if thread is None:
            raise ValueError(f"Tråden {thread_id} finns inte hos tenanten.")
        offer = next(
            (o for o in self.offers if o["tenant_id"] == tenant_id and o["name"] == nyckel), None
        )
        if offer is None:
            offer = {"id": str(uuid.uuid4()), "tenant_id": tenant_id, "name": nyckel, "created_at": _now()}
            self.offers.append(offer)
        thread["offer_id"] = offer["id"]
        return offer["id"]

    #: Klassen ur statusloggen för svar från före svarsklass-kolumnen (speglar
    #: postgres._TRADUTFALL och svar.py).
    _KLASS_UR_STATUS = {"meeting": "positivt", "lost": "negativt", "suppressed": "avregistrering", "replied": "fraga"}
    _UTFALLSFALT = (
        "utkast", "skickade", "svar", "positiva", "moten", "ja", "nej", "kanske", "fragor", "klick", "besok",
    )

    def _tradutfall(self, tenant_id: str, grupp, *, med_motesregistret: bool = False) -> list[dict[str, Any]]:
        meddelanden = self.outreach_messages.get(tenant_id, [])
        logg = [r for r in self.prospect_status_logg if r["tenant_id"] == tenant_id]
        moten = {
            r["prospect_id"] for r in self.lead_samtal if r["tenant_id"] == tenant_id and r["utfall"] == "mote"
        }
        # Ett bokat möte i mötesregistret (granskningen av P6, S2): bara i
        # produkttestets mätning, bara trådens eget och bara efter trådens
        # första utskick. Erbjudandenas och A/B:s mätning är den den var.
        registret = [
            m for m in self.lead_moten
            if med_motesregistret and m["tenant_id"] == tenant_id and m["lage"] in BOKADE_MOTESLAGEN
        ]
        lankar = {
            d["thread_id"]: d
            for d in self.demolankar.values()
            if d["tenant_id"] == tenant_id and d.get("slag", "demo") == "demo"
        }
        rader: dict[str, dict[str, int]] = {}
        for thread in self.outreach_threads.get(tenant_id, {}).values():
            nyckel = grupp(thread)
            if nyckel is None:
                continue
            rad = rader.setdefault(nyckel, dict.fromkeys(self._UTFALLSFALT, 0))
            ut = [m for m in meddelanden if m["thread_id"] == thread["id"] and m["direction"] == "outbound"]
            rad["utkast"] += bool(ut)
            if not any(m.get("sent_at") for m in ut):
                continue
            rad["skickade"] += 1
            egna = sorted(
                (
                    r for r in logg
                    if r["prospect_id"] == thread["prospect_id"] and str(r["created_at"]) >= str(thread["created_at"])
                ),
                key=lambda r: str(r["created_at"]),
            )
            ur_status = [r["till"] for r in egna if r["kalla"] == "kod" and r["till"] in SVARSSTATUS]
            klass = thread.get("svarsklass") or (self._KLASS_UR_STATUS[ur_status[-1]] if ur_status else None)
            rad["svar"] += klass is not None
            rad["positiva"] += any(r["kalla"] == "kod" and r["till"] == "meeting" for r in egna)
            forsta = min(_tidpunkt(m["sent_at"]) for m in ut if m.get("sent_at"))
            rad["moten"] += thread["prospect_id"] in moten or any(
                r["till"] == "won" or (r["till"] == "meeting" and r["kalla"] == "manuell") for r in egna
            ) or any(
                m.get("thread_id") == thread["id"] and _tidpunkt(m["created_at"]) >= forsta for m in registret
            )
            rad["ja"] += klass == "positivt"
            rad["nej"] += klass in ("negativt", "avregistrering")
            rad["kanske"] += klass == "aterkom"
            rad["fragor"] += klass in ("fraga", "invandning")
            handelser = (lankar.get(thread["id"]) or {}).get("handelser") or []
            rad["klick"] += any(not h["skanner"] for h in handelser)
            rad["besok"] += any(h["typ"] == "besok" and not h["skanner"] for h in handelser)
        return [{"nyckel": k, **v} for k, v in rader.items()]

    async def erbjudande_utfall(self, tenant_id: str) -> list[dict[str, Any]]:
        namn = {o["id"]: o["name"] for o in self.offers if o["tenant_id"] == tenant_id}
        return self._tradutfall(tenant_id, lambda t: namn.get(t.get("offer_id")))

    async def struktur_utfall(self, tenant_id: str) -> list[dict[str, Any]]:
        return self._tradutfall(tenant_id, lambda t: t.get("struktur"))

    async def markera_uppfoljningsstopp(
        self, tenant_id: str, thread_id: str, sekvens: int, *, nar: Any = None
    ) -> int:
        thread = self.outreach_threads.get(tenant_id, {}).get(thread_id)
        if thread is None:
            return 0
        samma = thread.get("uppfoljning_stopp_sekvens") == sekvens
        thread["uppfoljning_stopp_antal"] = (int(thread.get("uppfoljning_stopp_antal") or 0) + 1) if samma else 1
        thread["uppfoljning_stopp_sekvens"] = sekvens
        thread["uppfoljning_stoppad_at"] = nar or _now()
        return thread["uppfoljning_stopp_antal"]

    async def nollstall_uppfoljningsstopp(self, tenant_id: str, thread_id: str) -> None:
        thread = self.outreach_threads.get(tenant_id, {}).get(thread_id)
        if thread is not None:
            thread.update(uppfoljning_stopp_sekvens=None, uppfoljning_stopp_antal=0, uppfoljning_stoppad_at=None)

    async def satt_svarsklass(self, tenant_id: str, thread_id: str, klass: str) -> None:
        thread = self.outreach_threads.get(tenant_id, {}).get(thread_id)
        if thread is not None:
            thread["svarsklass"] = klass
            thread["svarsklass_at"] = _now()

    async def satt_trad_struktur(self, tenant_id: str, thread_id: str, struktur: str) -> None:
        thread = self.outreach_threads.get(tenant_id, {}).get(thread_id)
        if thread is not None and not thread.get("struktur"):
            thread["struktur"] = struktur

    async def satt_trad_upplagg(
        self,
        tenant_id: str,
        thread_id: str,
        *,
        upplagg_id: str,
        test_id: str | None = None,
        test_arm: str | None = None,
    ) -> None:
        thread = self.outreach_threads.get(tenant_id, {}).get(thread_id)
        if thread is not None and not thread.get("upplagg_id"):
            thread.update(upplagg_id=upplagg_id, test_id=test_id, test_arm=test_arm)

    async def byt_trad_upplagg(
        self, tenant_id: str, thread_id: str, *, upplagg_id: str, struktur: str
    ) -> None:
        thread = self.outreach_threads.get(tenant_id, {}).get(thread_id)
        if thread is not None:
            thread.update(upplagg_id=upplagg_id, struktur=struktur, test_id=None, test_arm=None)

    async def satt_prospekt_produkt(
        self, tenant_id: str, prospect_id: str, produkt_id: str | None, *, bara_tom: bool = False
    ) -> None:
        prospekt = next((p for p in self.prospects.get(tenant_id, []) if p["id"] == prospect_id), None)
        if prospekt is not None and not (bara_tom and prospekt.get("produkt_id")):
            prospekt["produkt_id"] = produkt_id

    async def satt_ansvarig(
        self, tenant_id: str, prospect_id: str, anvandare: str | None
    ) -> dict[str, Any] | None:
        prospekt = next((p for p in self.prospects.get(tenant_id, []) if p["id"] == prospect_id), None)
        if prospekt is None:
            return None
        prospekt["ansvarig_anvandare"] = anvandare
        return prospekt

    async def testarm_utfall(self, tenant_id: str, test_id: str) -> list[dict[str, Any]]:
        return self._tradutfall(
            tenant_id, lambda t: t.get("test_arm") if t.get("test_id") == test_id else None,
            med_motesregistret=True,
        )

    # -- Produkter, upplägg och test (migration 195) -------------------------

    def _produkt(self, tenant_id: str, produkt_id: str) -> dict[str, Any] | None:
        return next(
            (p for p in self.leads_produkter if p["tenant_id"] == tenant_id and p["id"] == produkt_id), None
        )

    def _namn_upptaget(self, tenant_id: str, namn: str, *, utom: str | None = None) -> bool:
        return any(
            p["tenant_id"] == tenant_id and not p["arkiverad"] and p["id"] != utom
            and p["namn"].lower() == namn.lower()
            for p in self.leads_produkter
        )

    async def lista_produkter(
        self, tenant_id: str, *, med_arkiverade: bool = False
    ) -> list[dict[str, Any]]:
        rader = [
            p for p in self.leads_produkter
            if p["tenant_id"] == tenant_id and (med_arkiverade or not p["arkiverad"])
        ]
        return copy.deepcopy(sorted(rader, key=lambda p: p["ordning"]))

    async def hamta_produkt(self, tenant_id: str, produkt_id: str) -> dict[str, Any] | None:
        return copy.deepcopy(self._produkt(tenant_id, produkt_id))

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
        namn = namn.strip()
        if self._namn_upptaget(tenant_id, namn):
            raise ValueError("namn_upptaget")
        if ordning is None:
            egna = [p["ordning"] for p in self.leads_produkter if p["tenant_id"] == tenant_id]
            ordning = max(egna) + 1 if egna else 0
        rad = {
            "id": str(uuid.uuid4()),
            "tenant_id": tenant_id,
            "namn": namn,
            "nytta": nytta,
            "instruktion": instruktion,
            "lankar": copy.deepcopy(lankar or []),
            "malgrupp": copy.deepcopy(malgrupp or {}),
            "avsandare_id": None,
            "ordning": ordning,
            "arkiverad": False,
            "created_at": _now(),
            "updated_at": _now(),
        }
        self.leads_produkter.append(rad)
        return copy.deepcopy(rad)

    async def uppdatera_produkt(
        self, tenant_id: str, produkt_id: str, **falt: Any
    ) -> dict[str, Any] | None:
        okanda = set(falt) - set(PRODUKTFALT)
        if okanda:
            raise ValueError(f"Okända produktfält: {sorted(okanda)}")
        rad = self._produkt(tenant_id, produkt_id)
        if rad is None:
            return None
        ny = {**rad, **copy.deepcopy(falt)}
        if "namn" in falt:
            ny["namn"] = str(falt["namn"]).strip()
        if not ny["arkiverad"] and self._namn_upptaget(tenant_id, ny["namn"], utom=produkt_id):
            raise ValueError("namn_upptaget")
        rad.update(ny, updated_at=_now())
        return copy.deepcopy(rad)

    async def ordna_produkter(self, tenant_id: str, ids: list[str]) -> None:
        for plats, produkt_id in enumerate(ids):
            rad = self._produkt(tenant_id, str(produkt_id))
            if rad is not None:
                rad["ordning"] = plats

    def _upplagg(self, tenant_id: str, upplagg_id: str) -> dict[str, Any] | None:
        return next(
            (u for u in self.leads_upplagg if u["tenant_id"] == tenant_id and u["id"] == upplagg_id), None
        )

    async def lista_upplagg(
        self, tenant_id: str, produkt_id: str, *, med_arkiverade: bool = False
    ) -> list[dict[str, Any]]:
        return copy.deepcopy([
            u for u in self.leads_upplagg
            if u["tenant_id"] == tenant_id and u["produkt_id"] == produkt_id
            and (med_arkiverade or not u["arkiverad"])
        ])

    async def hamta_upplagg(self, tenant_id: str, upplagg_id: str) -> dict[str, Any] | None:
        return copy.deepcopy(self._upplagg(tenant_id, upplagg_id))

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
        if self._produkt(tenant_id, produkt_id) is None:
            raise ValueError("produkt_saknas")
        if last and any(u["produkt_id"] == produkt_id and u["bas"] == bas and u["last"] for u in self.leads_upplagg):
            raise ValueError("last_finns")
        if standard:
            for u in self.leads_upplagg:
                if u["produkt_id"] == produkt_id:
                    u["standard"] = False
        rad = {
            "id": str(uuid.uuid4()),
            "tenant_id": tenant_id,
            "produkt_id": produkt_id,
            "namn": namn.strip(),
            "bas": bas,
            "falt": copy.deepcopy(falt or {}),
            "last": last,
            "standard": standard,
            "arkiverad": False,
            "exempel": None,
            "created_at": _now(),
            "updated_at": _now(),
        }
        self.leads_upplagg.append(rad)
        return copy.deepcopy(rad)

    async def uppdatera_upplagg(
        self, tenant_id: str, upplagg_id: str, **falt: Any
    ) -> dict[str, Any] | None:
        okanda = set(falt) - set(UPPLAGGSFALT)
        if okanda:
            raise ValueError(f"Okända uppläggsfält: {sorted(okanda)}")
        rad = self._upplagg(tenant_id, upplagg_id)
        if rad is None:
            return None
        rad.update(copy.deepcopy(falt), updated_at=_now())
        if "namn" in falt:
            rad["namn"] = str(falt["namn"]).strip()
        return copy.deepcopy(rad)

    async def borja_upplaggsexempel(
        self, tenant_id: str, upplagg_id: str, exempel: dict[str, Any], *, pagar_sedan: datetime
    ) -> bool:
        # Ingen await mellan kollen och skrivningen: atomärt i händelseloopen.
        rad = self._upplagg(tenant_id, upplagg_id)
        if rad is None or rad["arkiverad"]:
            return False
        nu = rad.get("exempel") if isinstance(rad.get("exempel"), dict) else {}
        if nu.get("status") == "pagar":
            try:
                startad = _tidpunkt(nu.get("startad_at"))
            except (TypeError, ValueError):
                startad = None
            if startad is not None and startad >= pagar_sedan:
                return False
        rad.update(exempel=copy.deepcopy(exempel), updated_at=_now())
        return True

    async def satt_standardupplagg(
        self, tenant_id: str, produkt_id: str, upplagg_id: str
    ) -> dict[str, Any] | None:
        rad = self._upplagg(tenant_id, upplagg_id)
        if rad is None or rad["produkt_id"] != produkt_id or rad["arkiverad"]:
            return None
        for u in self.leads_upplagg:
            if u["produkt_id"] == produkt_id:
                u["standard"] = u["id"] == upplagg_id
        return copy.deepcopy(rad)

    def _tester(self, tenant_id: str, produkt_id: str) -> list[dict[str, Any]]:
        # Nyast först; listan fylls på i skapelseordning.
        return [
            t for t in reversed(self.leads_tester)
            if t["tenant_id"] == tenant_id and t["produkt_id"] == produkt_id
        ]

    async def lista_tester(self, tenant_id: str, produkt_id: str) -> list[dict[str, Any]]:
        return copy.deepcopy(self._tester(tenant_id, produkt_id))

    async def hamta_test(self, tenant_id: str, test_id: str) -> dict[str, Any] | None:
        return copy.deepcopy(next(
            (t for t in self.leads_tester if t["tenant_id"] == tenant_id and t["id"] == test_id), None
        ))

    async def aktivt_test(self, tenant_id: str, produkt_id: str) -> dict[str, Any] | None:
        return copy.deepcopy(next(
            (t for t in self._tester(tenant_id, produkt_id) if t["status"] == "aktivt"), None
        ))

    async def oavslutat_test(self, tenant_id: str, produkt_id: str) -> dict[str, Any] | None:
        return copy.deepcopy(next(
            (t for t in self._tester(tenant_id, produkt_id) if t["status"] != "avslutat"), None
        ))

    async def skapa_test(
        self, tenant_id: str, *, produkt_id: str, armar: list[dict[str, Any]]
    ) -> dict[str, Any]:
        if self._produkt(tenant_id, produkt_id) is None:
            raise ValueError("produkt_saknas")
        if any(t["status"] != "avslutat" for t in self._tester(tenant_id, produkt_id)):
            raise ValueError("test_finns")
        rad = {
            "id": str(uuid.uuid4()),
            "tenant_id": tenant_id,
            "produkt_id": produkt_id,
            "armar": copy.deepcopy(armar),
            "status": "aktivt",
            "created_at": _now(),
            "updated_at": _now(),
            "avslutat_at": None,
        }
        self.leads_tester.append(rad)
        return copy.deepcopy(rad)

    async def satt_teststatus(
        self, tenant_id: str, test_id: str, status: str
    ) -> dict[str, Any] | None:
        if status not in TESTSTATUS:
            raise ValueError(f"Okänd teststatus: {status}")
        rad = next(
            (t for t in self.leads_tester if t["tenant_id"] == tenant_id and t["id"] == test_id), None
        )
        # Ett avslutat test väcks inte: armarna ska inte fyllas på i efterhand.
        if rad is None or rad["status"] == "avslutat":
            return None
        rad.update(status=status, updated_at=_now())
        if status == "avslutat":
            rad["avslutat_at"] = _now()
        return copy.deepcopy(rad)

    async def demolanktoken(
        self, tenant_id: str, *, thread_id: str, mal_url: str, slag: str = "demo"
    ) -> str:
        from ..leads.demolank import ny_token

        befintlig = next(
            (
                d for d in self.demolankar.values()
                if d["tenant_id"] == tenant_id and d["thread_id"] == thread_id and d.get("slag", "demo") == slag
            ),
            None,
        )
        if befintlig:
            # Behåller sitt mål, som i Postgres (fynd 9).
            return befintlig["token"]
        token = ny_token()
        self.demolankar[token] = {
            "token": token, "tenant_id": tenant_id, "thread_id": thread_id, "mal_url": mal_url,
            "slag": slag, "created_at": _now(), "handelser": [],
        }
        return token

    async def webblank_provtoken(self, tenant_id: str, *, mal_url: str) -> str:
        from ..leads.demolank import ny_token

        befintlig = next(
            (d for d in self.demolankar.values() if d["tenant_id"] == tenant_id and d.get("slag") == "prov"), None
        )
        if befintlig:
            befintlig["mal_url"] = mal_url
            return befintlig["token"]
        token = ny_token()
        self.demolankar[token] = {
            "token": token, "tenant_id": tenant_id, "thread_id": None, "mal_url": mal_url,
            "slag": "prov", "created_at": _now(), "handelser": [],
        }
        return token

    async def webblank_skript_hort(self, tenant_id: str) -> Any:
        tider = [
            h["created_at"]
            for d in self.demolankar.values()
            if d["tenant_id"] == tenant_id and d.get("slag") in ("webbplats", "prov")
            for h in d["handelser"]
        ]
        return max(tider, default=None)

    #: Samma tal som SQL-funktionerna i migration 173.
    _LANK_TAK_PER_DYGN = 50

    def _nyss_skickat(self, lank: dict[str, Any]) -> bool:
        """Gick ett utskick i tråden för under två minuter sedan? (skannerregeln)"""
        if not lank.get("thread_id"):
            return False
        grans = datetime.now(timezone.utc) - timedelta(minutes=2)
        for m in self.outreach_messages.get(lank["tenant_id"], []):
            if m.get("thread_id") != lank["thread_id"] or m.get("direction") != "outbound" or not m.get("sent_at"):
                continue
            skickat = datetime.fromisoformat(str(m["sent_at"]))
            if (skickat if skickat.tzinfo else skickat.replace(tzinfo=timezone.utc)) > grans:
                return True
        return False

    async def registrera_demolank(
        self, token: str, *, typ: str, user_agent: str | None = None, origin: str | None = None
    ) -> str | None:
        """Speglar SQL-funktionerna i migration 173. `typ="klick"` utan `origin`
        är GET /prova/<token> (demolank_klick); allt annat är POST /prova/<token>
        (lank_handelse), där slaget avgörs av tokenen: en demotoken tar bara
        emot besök (demolank_besok), en webbplats- eller provtoken prövas mot
        tillägget och sidans origin (webblank_handelse). Minneslagret har inga
        väntepunkter mellan räkning och insättning, så transaktionslåset per
        token behöver ingen motsvarighet här."""
        from ..leads.demolank import ser_ut_som_skanner
        from ..leads.webblank import TILLAGG, samma_webbplats

        if typ not in ("klick", "besok"):
            return None
        lank = self.demolankar.get(token)
        if lank is None:
            return None
        slag = lank.get("slag", "demo")
        get = typ == "klick" and origin is None
        if get and slag != "demo":
            return None  # en webbplats- eller provtoken leds aldrig vidare genom Snajp
        if not get and slag == "demo" and typ != "besok":
            return None
        webb = slag in ("webbplats", "prov")
        if webb:
            grund = getattr(self, "_crm_tillgang", {}).get(str(lank["tenant_id"])) or {}
            if TILLAGG not in (grund.get("addons") or []):
                return None
            if not samma_webbplats(lank["mal_url"], origin):
                return None
        nu = datetime.now(timezone.utc)

        def _inom(h: dict[str, Any], **delta: float) -> bool:
            t = datetime.fromisoformat(str(h["created_at"]))
            return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)) > nu - timedelta(**delta)

        svar = lank["mal_url"] if get else "ok"
        if sum(_inom(h, days=1) for h in lank["handelser"]) >= self._LANK_TAK_PER_DYGN:
            return None if webb else svar
        if typ == "besok":
            if not any(h["typ"] == "klick" and _inom(h, hours=12) for h in lank["handelser"]):
                return None
            # Ett besök märkt skanner spärrar aldrig mottagarens eget.
            if any(h["typ"] == "besok" and not h["skanner"] and _inom(h, minutes=30) for h in lank["handelser"]):
                return None if webb else "ok"
        elif webb and any(h["typ"] == "klick" and _inom(h, minutes=1) for h in lank["handelser"]):
            return None
        ua = (user_agent or "")[:300]
        # User agent (tom är skanner) för alla; tvåminutersregeln bara för klick.
        skanner = ser_ut_som_skanner(ua) or (typ == "klick" and self._nyss_skickat(lank))
        lank["handelser"].append({"typ": typ, "skanner": skanner, "user_agent": ua or None, "created_at": _now()})
        return svar

    @_omfangsfilter("prospect_id")
    async def demobesok(
        self, tenant_id: str, *, limit: int = 200, slag: str = "demo"
    ) -> list[dict[str, Any]]:
        namn = {o["id"]: o["name"] for o in self.offers if o["tenant_id"] == tenant_id}
        prospekt = {p["id"]: p for p in self.prospects.get(tenant_id, [])}
        ut = []
        for d in self.demolankar.values():
            if d["tenant_id"] != tenant_id or not d["handelser"] or d.get("slag", "demo") != slag:
                continue
            thread = self.outreach_threads.get(tenant_id, {}).get(d["thread_id"]) or {}
            p = prospekt.get(thread.get("prospect_id")) or {}
            klick = [h for h in d["handelser"] if h["typ"] == "klick" and not h["skanner"]]
            besok = [h for h in d["handelser"] if h["typ"] == "besok" and not h["skanner"]]
            ut.append({
                "prospect_id": thread.get("prospect_id"),
                "foretag": p.get("company_name"),
                "kontakt": p.get("contact_name"),
                "epost": p.get("contact_email"),
                "erbjudande": namn.get(thread.get("offer_id")),
                "struktur": thread.get("struktur"),
                "klick": len(klick),
                "skanner_klick": sum(h["skanner"] for h in d["handelser"]),
                "forsta_klick": min((h["created_at"] for h in klick), default=None),
                "senaste_klick": max((h["created_at"] for h in klick), default=None),
                "besok": len(besok),
                "forsta_besok": min((h["created_at"] for h in besok), default=None),
                "senaste_besok": max((h["created_at"] for h in besok), default=None),
                "_senast": max(h["created_at"] for h in d["handelser"]),
            })
        ut.sort(key=lambda r: r["_senast"], reverse=True)
        for r in ut:
            r.pop("_senast")
        return ut[:limit]

    async def demolank_totalt(self, tenant_id: str, *, slag: str = "demo") -> dict[str, int]:
        egna = [d for d in self.demolankar.values() if d["tenant_id"] == tenant_id and d.get("slag", "demo") == slag]
        return {
            "lankar": len(egna),
            "klickade": sum(any(not h["skanner"] for h in d["handelser"]) for d in egna),
            "besokta": sum(any(h["typ"] == "besok" and not h["skanner"] for h in d["handelser"]) for d in egna),
        }

    async def demolank_konton(self, tenant_id: str) -> set[str]:
        prospekt = {p["id"]: p for p in self.prospects.get(tenant_id, [])}
        ut: set[str] = set()
        for d in self.demolankar.values():
            if d["tenant_id"] != tenant_id or d.get("slag", "demo") != "demo":
                continue
            thread = self.outreach_threads.get(tenant_id, {}).get(d["thread_id"]) or {}
            if not self._syns_pid(tenant_id, thread.get("prospect_id")):
                continue
            epost = str((prospekt.get(thread.get("prospect_id")) or {}).get("contact_email") or "").strip().lower()
            skapat = self.konton.get(epost)
            if epost and skapat is not None and str(skapat) >= str(d.get("created_at") or ""):
                ut.add(epost)
        return ut

    async def lankhandelser(
        self, tenant_id: str, *, thread_id: str, slag: str
    ) -> list[dict[str, Any]]:
        if not self._syns_trad(tenant_id, thread_id):
            return []
        ut = []
        for d in self.demolankar.values():
            if d["tenant_id"] == tenant_id and d["thread_id"] == thread_id and d.get("slag", "demo") == slag:
                ut.extend({"id": f"{d['token']}-{i}", **h} for i, h in enumerate(d["handelser"]))
        return sorted(ut, key=lambda h: str(h["created_at"]))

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
        thread = self.outreach_threads.get(tenant_id, {}).get(thread_id)
        if thread is None:
            raise ValueError(f"Tråden {thread_id} finns inte hos tenanten.")
        message = {
            "id": str(uuid.uuid4()),
            "tenant_id": tenant_id,
            "thread_id": thread_id,
            "direction": "inbound",
            "body": body,
            "subject": None,
            "humanizer_variant": None,
            # Migration 175: avsändaren, gemen som i SQL-varianten.
            "avsandare_epost": (avsandare_epost or "").strip().casefold() or None,
            "avsandare_namn": (avsandare_namn or "").strip()[:200] or None,
            # Migration 178: mejlets Message-ID, bara i giltig form.
            "rfc_message_id": giltigt_message_id(rfc_message_id),
            # Speglar SQL-varianten: inbound-radens sent_at är mottagandetiden.
            # list_replies sorterar på den, och en NULL hade sorterat svaret sist.
            "sent_at": _meddelandetid(),
        }
        self.outreach_messages.setdefault(tenant_id, []).append(message)
        thread["last_inbound_at"] = message["sent_at"]
        return message

    async def satt_svarsadress(
        self, tenant_id: str, thread_id: str, *, epost: str | None, namn: str | None
    ) -> None:
        thread = self.outreach_threads.get(tenant_id, {}).get(thread_id)
        if thread is None:
            return
        adress = (epost or "").strip().casefold() or None
        thread["svarsadress"] = adress
        thread["svarsnamn"] = ((namn or "").strip()[:200] or None) if adress else None

    async def satt_tradsprak(self, tenant_id: str, thread_id: str, *, language_state: str) -> None:
        thread = self.outreach_threads.get(tenant_id, {}).get(thread_id)
        if thread is not None:
            thread["language_state"] = language_state

    async def utskick_for_prospekt(self, tenant_id: str, prospect_ids: list[str]) -> dict[str, int]:
        valda = {str(p) for p in prospect_ids if self._syns_pid(tenant_id, p)}
        tradar = {
            t["id"]: t for t in self.outreach_threads.get(tenant_id, {}).values()
            if str(t.get("prospect_id")) in valda
        }
        skickade: dict[str, int] = {}
        svarat: set[str] = set()
        for m in self.outreach_messages.get(tenant_id, []):
            if m["thread_id"] not in tradar:
                continue
            if m["direction"] == "outbound" and m.get("sent_at"):
                skickade[m["thread_id"]] = skickade.get(m["thread_id"], 0) + 1
            elif m["direction"] == "inbound" and not m.get("autosvar"):
                svarat.add(m["thread_id"])
        moten = {
            str(m["prospect_id"]) for m in self.lead_moten
            if m["tenant_id"] == tenant_id and str(m["prospect_id"]) in valda
            and m["lage"] in BOKADE_MOTESLAGEN
        }
        return {
            "kontaktade": sum(1 for n in skickade.values() if n > 0),
            "uppfoljningar": sum(max(n - 1, 0) for n in skickade.values()),
            "svar": len(svarat),
            "moten": len(moten),
        }

    async def markera_autosvar(self, tenant_id: str, *, thread_id: str, message_id: str) -> None:
        thread = self.outreach_threads.get(tenant_id, {}).get(thread_id)
        if thread is None:
            return
        riktiga = []
        for m in self.outreach_messages.get(tenant_id, []):
            if m["thread_id"] != thread_id or m["direction"] != "inbound":
                continue
            if str(m["id"]) == str(message_id):
                m["autosvar"] = True
            if not m.get("autosvar"):
                riktiga.append(m["sent_at"])
        thread["last_inbound_at"] = max(riktiga, default=None)

    @_omfangsfilter("prospect_id")
    async def list_outreach_threads(self, tenant_id: str) -> list[dict[str, Any]]:
        prospekt = {p["id"]: p for p in self.prospects.get(tenant_id, [])}
        meddelanden = self.outreach_messages.get(tenant_id, [])
        kö = self.send_queue.get(tenant_id, [])

        resultat = []
        for thread in self.outreach_threads.get(tenant_id, {}).values():
            tid = thread["id"]
            utgående = [
                m for m in meddelanden if m["thread_id"] == tid and m["direction"] == "outbound"
            ]
            skickade = [m for m in utgående if m.get("sent_at")]
            p = prospekt.get(thread.get("prospect_id")) or {}
            resultat.append(
                {
                    **thread,
                    "company_name": p.get("company_name"),
                    "contact_email": p.get("contact_email"),
                    "origin": p.get("origin"),
                    "prospect_status": p.get("status"),
                    "arkiverad_at": p.get("arkiverad_at"),
                    "outbound_sent_count": len(skickade),
                    "first_outbound_sent_at": min((m["sent_at"] for m in skickade), default=None),
                    "last_outbound_sent_at": max((m["sent_at"] for m in skickade), default=None),
                    # Osänt utkast ELLER aktiv köpost räknas — båda betyder att
                    # tråden redan har ett nästa steg och inte ska få ett till.
                    # Ett kasserat utkast (107) är inget nästa steg.
                    "has_pending_item": bool(
                        [m for m in utgående if not m.get("sent_at") and not m.get("kasserad_at")]
                        or [
                            q
                            for q in kö
                            if q["thread_id"] == tid
                            and q["status"] in ("queued", "awaiting_review")
                        ]
                    ),
                }
            )
        return resultat

    async def cancel_pending_sends(self, tenant_id: str, thread_id: str) -> int:
        antal = 0
        for item in self.send_queue.get(tenant_id, []):
            if item["thread_id"] == thread_id and item["status"] in ("queued", "awaiting_review"):
                item["status"] = "cancelled"
                antal += 1
        for m in self.outreach_messages.get(tenant_id, []):
            if m["thread_id"] == thread_id and m["direction"] == "outbound" and m["sent_at"] is None:
                m["kasserad_at"] = m.get("kasserad_at") or _now()
        return antal

    @_omfangsfilter("thread_id")
    async def list_pending_sends(self, tenant_id: str, thread_id: str) -> list[dict[str, Any]]:
        return [
            dict(item)
            for item in self.send_queue.get(tenant_id, [])
            if item["thread_id"] == thread_id and item["status"] in ("queued", "awaiting_review")
        ]

    async def reschedule_pending_sends(
        self, tenant_id: str, thread_id: str, *, until: Any
    ) -> int:
        antal = 0
        for item in self.send_queue.get(tenant_id, []):
            if item["thread_id"] == thread_id and item["status"] == "queued":
                item["scheduled_at"] = until
                antal += 1
        return antal

    # -- Mötet som post (migration 179) ------------------------------------

    def _mote_sorteringsnyckel(self, m: dict[str, Any]) -> tuple:
        start = m.get("start_at")
        return (start is None, start or datetime.min.replace(tzinfo=timezone.utc), str(m.get("created_at")))

    async def skapa_mote(
        self,
        tenant_id: str,
        *,
        prospect_id: str,
        thread_id: str | None,
        lage: str = "forhandlas",
        falt: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        self._ager_prospekt(tenant_id, prospect_id)
        if thread_id:
            befintligt = await self.aktivt_mote(tenant_id, thread_id)
            if befintligt is not None:
                return befintligt
        varden = kontrollera_mote({**(falt or {}), "lage": lage})
        nu = _now()
        rad = {
            "id": str(uuid.uuid4()), "tenant_id": tenant_id, "prospect_id": prospect_id,
            "thread_id": thread_id, "start_at": None, "slut_at": None, "tidszon": "Europe/Stockholm",
            "form": "oklar", "plats": None, "inbjuden_av": None, "deltagare_epost": None,
            "deltagare_namn": None, "vard_user_id": None, "bekraftat_genom": None,
            "bekraftande_meddelande_id": None, "extern_leverantor": None, "extern_id": None,
            "ical_uid": None, "ical_sekvens": 0, "crm_bolag_id": None, "crm_affar_id": None,
            "created_at": nu, "updated_at": nu,
        }
        rad.update({k: v for k, v in varden.items() if k != "tidszon" or v})
        kontrollera_mote_rad(rad)
        self.lead_moten.append(rad)
        return dict(rad)

    async def uppdatera_mote(
        self, tenant_id: str, mote_id: str, *, falt: dict[str, Any]
    ) -> dict[str, Any] | None:
        rad = next((m for m in self.lead_moten if m["tenant_id"] == tenant_id and m["id"] == mote_id), None)
        if rad is None:
            return None
        varden = kontrollera_mote(dict(falt))
        ny = {**rad, **varden, "updated_at": _now()}
        kontrollera_mote_rad(ny)
        if ny.get("thread_id") and ny["lage"] in AKTIVA_MOTESLAGEN and any(
            m["id"] != mote_id and m["tenant_id"] == tenant_id and m.get("thread_id") == ny["thread_id"]
            and m["lage"] in AKTIVA_MOTESLAGEN
            for m in self.lead_moten
        ):
            raise ValueError("Tråden har redan ett aktivt möte (179).")
        rad.update(ny)
        return dict(rad)

    @_omfangsfilter("prospect_id")
    async def get_mote(self, tenant_id: str, mote_id: str) -> dict[str, Any] | None:
        rad = next((m for m in self.lead_moten if m["tenant_id"] == tenant_id and m["id"] == mote_id), None)
        return dict(rad) if rad else None

    @_omfangsfilter("prospect_id")
    async def aktivt_mote(self, tenant_id: str, thread_id: str) -> dict[str, Any] | None:
        rad = next(
            (m for m in self.lead_moten
             if m["tenant_id"] == tenant_id and m.get("thread_id") == thread_id and m["lage"] in AKTIVA_MOTESLAGEN),
            None,
        )
        return dict(rad) if rad else None

    @_omfangsfilter("prospect_id")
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
        rader = [
            m for m in self.lead_moten
            if m["tenant_id"] == tenant_id
            and (prospect_id is None or m["prospect_id"] == prospect_id)
            and (thread_ids is None or m.get("thread_id") in thread_ids)
            and (lagen is None or m["lage"] in lagen)
            and (fran is None or (m.get("start_at") is not None and m["start_at"] >= fran))
            and (till is None or (m.get("start_at") is not None and m["start_at"] < till))
        ]
        return [dict(m) for m in sorted(rader, key=self._mote_sorteringsnyckel)]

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
        if await self.get_mote(tenant_id, mote_id) is None:
            raise ValueError(f"Mötet {mote_id} finns inte hos tenanten.")
        kontrollera_motestid(riktning=riktning, slag=slag, start_at=start_at, slut_at=slut_at)
        rad = {
            "id": str(uuid.uuid4()), "tenant_id": tenant_id, "mote_id": mote_id, "riktning": riktning,
            "start_at": start_at, "slut_at": slut_at, "slag": slag,
            "uttryck": (uttryck or "").strip()[:300] or None, "meddelande_id": meddelande_id,
            "lage": "oppen", "created_at": _now(),
        }
        self.lead_mote_tider.append(rad)
        return dict(rad)

    async def list_motestider(self, tenant_id: str, mote_id: str) -> list[dict[str, Any]]:
        return [dict(r) for r in self.lead_mote_tider if r["tenant_id"] == tenant_id and r["mote_id"] == mote_id]

    async def satt_motestid_lage(self, tenant_id: str, tid_id: str, *, lage: str) -> None:
        if lage not in MOTESTID_LAGEN:
            raise ValueError(f"lage={lage!r} bryter mot checken (179).")
        for r in self.lead_mote_tider:
            if r["tenant_id"] == tenant_id and r["id"] == tid_id:
                r["lage"] = lage

    async def satt_mote_data(self, tenant_id: str, message_id: str, *, data: dict[str, Any] | None) -> None:
        for m in self.outreach_messages.get(tenant_id, []):
            if m["id"] == message_id:
                m["mote_data"] = dict(data) if data else None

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
        if not 16 <= len(nonce) <= 128:
            raise ValueError("nonce ska vara 16 till 128 tecken (181).")
        if nonce in self.kalender_tillstand:
            raise ValueError("Tillståndet finns redan (181, primärnyckeln).")
        self.kalender_tillstand[nonce] = {
            "nonce": nonce, "tenant_id": tenant_id, "user_id": user_id, "leverantor": leverantor,
            "verifierare": verifierare, "giltig_till": giltig_till, "created_at": _now(),
        }

    async def ta_kalendertillstand(self, tenant_id: str, nonce: str) -> dict[str, Any] | None:
        rad = self.kalender_tillstand.get(nonce)
        if rad is None or rad["tenant_id"] != tenant_id:
            return None
        return dict(self.kalender_tillstand.pop(nonce))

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
        nu = _now()
        befintlig = next(
            (k for k in self.kalenderkopplingar if k["user_id"] == user_id and k["leverantor"] == leverantor), None
        )
        if befintlig is not None:
            if befintlig["tenant_id"] != tenant_id:
                raise ValueError("Användaren har kopplingen hos en annan kund (181, unik per användare).")
            befintlig.update({**varden, "lage": "aktiv", "senaste_fel": None, "fornyas_till": None, "updated_at": nu})
            return dict(befintlig)
        rad = {
            "id": str(uuid.uuid4()), "tenant_id": tenant_id, "user_id": user_id, **varden,
            "lage": "aktiv", "senaste_fel": None, "fornyas_till": None, "created_at": nu, "updated_at": nu,
        }
        self.kalenderkopplingar.append(rad)
        return dict(rad)

    async def get_kalenderkoppling(self, tenant_id: str, koppling_id: str) -> dict[str, Any] | None:
        rad = next(
            (k for k in self.kalenderkopplingar if k["tenant_id"] == tenant_id and k["id"] == koppling_id), None
        )
        return dict(rad) if rad else None

    async def list_kalenderkopplingar(
        self, tenant_id: str, *, user_id: str | None = None, lage: str | None = None
    ) -> list[dict[str, Any]]:
        return [
            dict(k) for k in sorted(self.kalenderkopplingar, key=lambda k: k["created_at"])
            if k["tenant_id"] == tenant_id
            and (user_id is None or k["user_id"] == user_id)
            and (lage is None or k["lage"] == lage)
        ]

    async def uppdatera_kalenderkoppling(
        self, tenant_id: str, koppling_id: str, *, falt: dict[str, Any]
    ) -> dict[str, Any] | None:
        varden = kontrollera_kalenderkoppling(dict(falt))
        varden.pop("leverantor", None)
        rad = next(
            (k for k in self.kalenderkopplingar if k["tenant_id"] == tenant_id and k["id"] == koppling_id), None
        )
        if rad is None:
            return None
        rad.update({**varden, "updated_at": _now()})
        return dict(rad)

    async def las_kalenderkoppling_for_fornyelse(
        self, tenant_id: str, koppling_id: str, *, nu: Any, till: Any
    ) -> dict[str, Any] | None:
        rad = next(
            (k for k in self.kalenderkopplingar if k["tenant_id"] == tenant_id and k["id"] == koppling_id), None
        )
        if rad is None or (rad.get("fornyas_till") is not None and rad["fornyas_till"] > nu):
            return None
        rad["fornyas_till"] = till
        return dict(rad)

    async def radera_kalenderkoppling(self, tenant_id: str, koppling_id: str) -> bool:
        fore = len(self.kalenderkopplingar)
        self.kalenderkopplingar = [
            k for k in self.kalenderkopplingar if not (k["tenant_id"] == tenant_id and k["id"] == koppling_id)
        ]
        return len(self.kalenderkopplingar) < fore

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
        if await self.get_mote(tenant_id, mote_id) is None:
            raise ValueError(f"Mötet {mote_id} finns inte hos tenanten (182, främmande nyckel).")
        if start_at is not None and slut_at is not None and slut_at <= start_at:
            raise ValueError("Slutet ligger före starten (182).")
        befintlig = next(
            (p for p in self.kalender_utskick
             if p["tenant_id"] == tenant_id and p["mote_id"] == mote_id and p["atgard"] == atgard
             and p["status"] == "koad"),
            None,
        )
        if befintlig is not None:
            return dict(befintlig)
        nu = _now()
        rad = {
            "id": str(uuid.uuid4()), "tenant_id": tenant_id, "mote_id": mote_id, "atgard": atgard, "status": "koad",
            "start_at": start_at, "slut_at": slut_at, "meddelande_id": meddelande_id, "leverantor": None,
            "extern_id": None, "lank": None, "regel": None, "skal": None, "forsok": 0, "nasta_forsok": None,
            "created_at": nu, "updated_at": nu,
        }
        self.kalender_utskick.append(rad)
        return dict(rad)

    async def list_kalenderutskick(
        self, tenant_id: str, *, mote_id: str | None = None, status: str | None = None
    ) -> list[dict[str, Any]]:
        return [
            dict(p) for p in sorted(self.kalender_utskick, key=lambda p: p["created_at"])
            if p["tenant_id"] == tenant_id
            and (mote_id is None or p["mote_id"] == mote_id)
            and (status is None or p["status"] == status)
        ]

    async def satt_kalenderutskick(self, tenant_id: str, utskick_id: str, *, falt: dict[str, Any]) -> None:
        varden = kontrollera_kalenderutskick(dict(falt))
        varden.pop("atgard", None)
        for p in self.kalender_utskick:
            if p["tenant_id"] == tenant_id and p["id"] == utskick_id:
                p.update({**varden, "updated_at": _now()})

    # -- Iris-konversationer (migration 149) --------------------------------

    #: Speglar check-villkoret på lead_handelser.typ.
    HANDELSETYPER = frozenset({
        "svar", "klassad", "utkast", "utkast_ersatt", "utkast_kasserat", "utkast_aterstallt",
        "utkast_redigerat", "generering_startad", "generering_fel", "skickat", "steg", "mote",
        "overlamnat", "extern", "mote_forslag", "mote_andrat",
    })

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
        self._ager_prospekt(tenant_id, prospect_id)
        if typ not in self.HANDELSETYPER or kalla not in ("kod", "manuell"):
            raise ValueError(f"typ={typ!r}/kalla={kalla!r} bryter mot checken (149).")
        nu = _now()
        rad = {
            "id": str(uuid.uuid4()), "tenant_id": tenant_id, "prospect_id": prospect_id,
            "thread_id": thread_id, "typ": typ, "kalla": kalla, "detalj": dict(detalj or {}),
            "notis": notis, "last_at": nu if (notis and last) else None, "created_at": nu,
        }
        self.lead_handelser.append(rad)
        return dict(rad)

    @_omfangsfilter("thread_id")
    async def list_handelser(self, tenant_id: str, *, thread_id: str) -> list[dict[str, Any]]:
        return [
            dict(r) for r in self.lead_handelser
            if r["tenant_id"] == tenant_id and r["thread_id"] == thread_id
        ]

    @_omfangsfilter("prospect_id")
    async def list_notiser(self, tenant_id: str, *, limit: int = 30) -> list[dict[str, Any]]:
        namn = {p["id"]: p.get("company_name") for p in self.prospects.get(tenant_id, [])}
        rader = [r for r in self.lead_handelser if r["tenant_id"] == tenant_id and r["notis"]]
        return [{**r, "company_name": namn.get(r["prospect_id"])} for r in self._nyast_forst(rader)[:limit]]

    async def antal_olasta_notiser(self, tenant_id: str) -> int:
        # Räkningen följer insynen som list_notiser (granskningen S6).
        return sum(
            1 for r in self.lead_handelser
            if r["tenant_id"] == tenant_id and r["notis"] and r["last_at"] is None
            and self._syns_pid(tenant_id, r.get("prospect_id"))
        )

    async def markera_notiser_lasta(
        self, tenant_id: str, *, ids: list[str] | None = None, thread_id: str | None = None
    ) -> int:
        nu, antal = _now(), 0
        for r in self.lead_handelser:
            if r["tenant_id"] != tenant_id or not r["notis"] or r["last_at"] is not None:
                continue
            if ids is not None and r["id"] not in ids:
                continue
            if thread_id is not None and r["thread_id"] != thread_id:
                continue
            if not self._syns_pid(tenant_id, r.get("prospect_id")):
                continue
            r["last_at"] = nu
            antal += 1
        return antal

    @_omfangsfilter("prospect_id")
    async def konversationstradar(self, tenant_id: str) -> list[dict[str, Any]]:
        prospekt = {p["id"]: p for p in self.prospects.get(tenant_id, [])}
        meddelanden = self.outreach_messages.get(tenant_id, [])
        handelser = [r for r in self.lead_handelser if r["tenant_id"] == tenant_id]
        ut = []
        for t in self.outreach_threads.get(tenant_id, {}).values():
            p = prospekt.get(t.get("prospect_id"))
            if p is None or p.get("arkiverad_at") or p.get("origin") == "example":
                continue
            egna = [r for r in handelser if r["thread_id"] == t["id"]]
            if not (
                t.get("last_inbound_at")
                or any(r["typ"] in ("extern", "steg", "mote") for r in egna)
                or p.get("status") in ("meeting", "won")
            ):
                continue
            tradens = [m for m in meddelanden if m["thread_id"] == t["id"]]
            svar = [m for m in tradens if m["direction"] == "inbound" and not m.get("autosvar")]
            utkast = [
                m for m in tradens
                if m["direction"] == "outbound" and not m.get("sent_at") and not m.get("kasserad_at")
            ]
            skickade = [m["sent_at"] for m in tradens if m["direction"] == "outbound" and m.get("sent_at")]
            senaste_svar = svar[-1] if svar else {}
            senaste_utkast = utkast[-1] if utkast else {}
            ut.append({
                "thread_id": t["id"], "prospect_id": p["id"],
                "svarsklass": t.get("svarsklass"), "steg": t.get("steg"),
                "aterkom_datum": t.get("aterkom_datum"),
                "last_inbound_at": t.get("last_inbound_at"),
                "company_name": p.get("company_name"), "contact_name": p.get("contact_name"),
                "contact_email": p.get("contact_email"), "status": p.get("status"),
                "svar_id": senaste_svar.get("id"), "svar_body": senaste_svar.get("body"),
                "svar_at": senaste_svar.get("sent_at"),
                "utkast_id": senaste_utkast.get("id"), "utkast_subject": senaste_utkast.get("subject"),
                "utkast_body": senaste_utkast.get("body"), "utkast_at": senaste_utkast.get("created_at"),
                "senast_skickat_at": max(skickade, default=None),
                "antal_meddelanden": sum(
                    1 for m in tradens if m["direction"] == "inbound" or m.get("sent_at")
                ),
                "olasta": sum(1 for r in egna if r["notis"] and r["last_at"] is None),
                "senaste_handelse_at": max((r["created_at"] for r in egna), default=None),
            })
        return ut

    async def satt_trad_steg(self, tenant_id: str, thread_id: str, *, steg: str | None, aterkom_datum: Any) -> None:
        thread = self.outreach_threads.get(tenant_id, {}).get(thread_id)
        if thread is not None:
            thread["steg"] = steg
            thread["aterkom_datum"] = (
                aterkom_datum.isoformat() if hasattr(aterkom_datum, "isoformat") else aterkom_datum
            )

    async def nolla_trad_steg(self, tenant_id: str, thread_id: str) -> None:
        thread = self.outreach_threads.get(tenant_id, {}).get(thread_id)
        if thread is not None:
            thread["steg"] = None

    @_omfangsfilter("nyckel_prospekt")
    async def aterkom_datum(self, tenant_id: str) -> dict[str, Any]:
        return {
            t["prospect_id"]: t["aterkom_datum"]
            for t in self.outreach_threads.get(tenant_id, {}).values()
            if t.get("aterkom_datum")
        }

    async def aterstall_utkast(self, tenant_id: str, thread_id: str, message_id: str) -> bool:
        for m in self.outreach_messages.get(tenant_id, []):
            if (
                m["id"] == message_id and m["thread_id"] == thread_id and m["direction"] == "outbound"
                and not m.get("sent_at") and m.get("kasserad_at")
            ):
                m["kasserad_at"] = None
                return True
        return False

    async def ny_granskningspost(self, tenant_id: str, thread_id: str, *, scheduled_at: Any) -> dict[str, Any]:
        item = {
            "id": str(uuid.uuid4()), "tenant_id": tenant_id, "thread_id": thread_id,
            "scheduled_at": scheduled_at, "status": "awaiting_review", "gate_checks": {},
            "created_at": _now(),
        }
        self.send_queue.setdefault(tenant_id, []).append(item)
        return dict(item)

    @_omfangsfilter("nyckel_prospekt")
    async def utkast_lagen(
        self, tenant_id: str, *, med_text: bool = False, prospect_id: str | None = None,
        bara: list[str] | None = None,
    ) -> dict[str, dict[str, Any]]:
        # Speglar Postgres-frågan: listornas ordning är skapelseordningen, så
        # "senaste" är sist i listan (samma som created_at desc i SQL).
        meddelanden = self.outreach_messages.get(tenant_id, [])
        ko = self.send_queue.get(tenant_id, [])
        ut: dict[str, dict[str, Any]] = {}
        for thread in self.outreach_threads.get(tenant_id, {}).values():
            pid = thread.get("prospect_id")
            if not pid or pid in ut or (prospect_id is not None and pid != prospect_id):
                continue
            if bara is not None and pid not in bara:
                continue
            utgaende = [m for m in meddelanden if m["thread_id"] == thread["id"] and m["direction"] == "outbound"]
            skickade = [m["sent_at"] for m in utgaende if m.get("sent_at")]
            poster = [q for q in ko if q["thread_id"] == thread["id"]]
            senaste = poster[-1] if poster else {}
            rad: dict[str, Any] = {
                "prospect_id": pid,
                "thread_id": thread["id"],
                "skickat_at": max(skickade, default=None),
                "antal_skickade": len(skickade),
                "antal_osanda": sum(1 for m in utgaende if not m.get("sent_at") and not m.get("kasserad_at")),
                "queue_item_id": senaste.get("id"),
                "ko_status": senaste.get("status"),
                "gate_checks": senaste.get("gate_checks") if senaste else None,
                "scheduled_at": senaste.get("scheduled_at"),
            }
            if med_text:
                vantande = [m for m in utgaende if not m.get("sent_at") and not m.get("kasserad_at")]
                aktuellt = (vantande or utgaende or [{}])[-1]
                rad.update(message_id=aktuellt.get("id"), subject=aktuellt.get("subject"), body=aktuellt.get("body"))
            ut[pid] = rad
        return ut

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
        rader = self.agent_suggestions.setdefault(tenant_id, [])
        if any(r["dedupe_key"] == dedupe_key and r["status"] == "ny" for r in rader):
            return None
        rad = {
            "id": str(uuid.uuid4()),
            "tenant_id": tenant_id,
            "agent_type": agent_type,
            "kind": kind,
            "title": title,
            "content": content,
            "dedupe_key": dedupe_key,
            "status": "ny",
            "created_at": _now(),
        }
        rader.append(rad)
        return rad

    async def list_agent_suggestions(
        self, tenant_id: str, *, status: str | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 200))
        rader = [
            r
            for r in self.agent_suggestions.get(tenant_id, [])
            if status is None or r["status"] == status
        ]
        rader.sort(key=lambda r: r["created_at"], reverse=True)
        return rader[:limit]

    async def rakna_agent_suggestion(
        self, tenant_id: str, suggestion_id: str, *, nyckel: str = ""
    ) -> dict[str, Any] | None:
        for rad in self.agent_suggestions.get(tenant_id, []):
            if rad["id"] == suggestion_id and rad["status"] == "ny":
                rad["content"] = kunskapsluckor.rakna_upp(rad["content"], nyckel)
                return rad
        return None

    async def update_agent_suggestion_status(
        self, tenant_id: str, suggestion_id: str, *, status: str, fran: str | None = None
    ) -> dict[str, Any] | None:
        for rad in self.agent_suggestions.get(tenant_id, []):
            if rad["id"] == suggestion_id and (fran is None or rad["status"] == fran):
                rad["status"] = status
                return rad
        return None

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
        if verdict not in FEEDBACK_VERDICTS:
            raise ValueError(
                f"verdict={verdict!r} finns inte i agent_feedback-checken "
                f"{FEEDBACK_VERDICTS}. Mot Postgres hade det kastat check-violation."
            )
        # Speglar FK:n mot agent_runs. Utan raden tar minnet emot ett run_id
        # som inte finns medan Postgres kastar — dagens läxa, igen.
        if not any(r["id"] == run_id for r in self.agent_runs.get(tenant_id, [])):
            raise ValueError(f"run_id={run_id!r} finns inte i agent_runs hos tenanten.")
        rad = {
            "id": str(uuid.uuid4()),
            "tenant_id": tenant_id,
            "run_id": run_id,
            "verdict": verdict,
            "comment": comment,
            "corrected_output": corrected_output,
            "created_at": _now(),
        }
        self.agent_feedback.setdefault(tenant_id, []).append(rad)
        return rad

    async def list_agent_feedback(
        self, tenant_id: str, *, verdict: str | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 200))
        # Baklänges FÖRE sorteringen: två domar inom samma klocktick får
        # identisk created_at (Windows-klockan tickar grovt), och en stabil
        # sort behåller då ordningen den fick — alltså äldst först. Med listan
        # reverserad blir det bevarade läget i stället senast insatt först,
        # vilket är vad "senast först" faktiskt lovar.
        rader = [
            r
            for r in reversed(self.agent_feedback.get(tenant_id, []))
            if verdict is None or r["verdict"] == verdict
        ]
        rader.sort(key=lambda r: r["created_at"], reverse=True)
        return rader[:limit]

    # -- Kundminne (migration 052) ------------------------------------------

    async def add_customer_facts(
        self, tenant_id: str, customer_id: str, *, fakta: list[str]
    ) -> int:
        rader = self.customer_memory.setdefault((tenant_id, customer_id), [])
        kanda = {r["fakta"].strip().casefold() for r in rader}
        antal = 0
        for rad in fakta:
            text = str(rad or "").strip()
            if not text or text.casefold() in kanda:
                continue
            rader.append({"fakta": text, "created_at": _now()})
            kanda.add(text.casefold())
            antal += 1
        return antal

    async def get_customer_facts(
        self, tenant_id: str, customer_id: str, *, limit: int = 12
    ) -> list[str]:
        rader = self.customer_memory.get((tenant_id, customer_id), [])
        # Senaste `limit`, men i kronologisk läsordning för prompten.
        return [r["fakta"] for r in rader[-max(1, limit):]]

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
        if agent_type not in ("support", "leads"):
            raise ValueError(
                f"agent_type={agent_type!r} finns inte i agent_evals-checken. "
                "Mot Postgres hade det kastat check-violation."
            )
        rad = {
            "id": str(uuid.uuid4()),
            "tenant_id": tenant_id,
            "agent_type": agent_type,
            "input": input_text,
            # Kolumnen är text (migration 010) — JSON serialiseras vid
            # skrivning i BÅDA lagringarna så läsaren alltid får en dict.
            "expected_traits": json.dumps(expected_traits, ensure_ascii=False),
            "approved_output": approved_output,
            "created_at": _now(),
        }
        self.eval_cases.setdefault(tenant_id, []).append(rad)
        return {**rad, "expected_traits": expected_traits}

    async def list_eval_cases(
        self, tenant_id: str, *, agent_type: str | None = None, limit: int = 100
    ) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 500))
        rader = [
            {**r, "expected_traits": json.loads(r["expected_traits"])}
            for r in self.eval_cases.get(tenant_id, [])
            if agent_type is None or r["agent_type"] == agent_type
        ]
        return rader[:limit]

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
        if origin not in ("example", "test"):
            # Speglar grinden i Postgres: ett bolag, ett prospekt.
            from ..leads import upptagna

            for befintlig in self.prospects.get(tenant_id, []):
                if befintlig.get("origin") not in ("example", "test") and upptagna.samma_bolag(
                    befintlig, company_name, (profil or {}).get("orgnr")
                ):
                    return omfang.dubblett_utanfor(befintlig, company_name) or {**befintlig, "fanns_redan": True}
        prospect = {
            "id": str(uuid.uuid4()),
            "tenant_id": tenant_id,
            "company_name": company_name,
            "contact_name": contact_name,
            "contact_email": contact_email,
            "language_state": "sv",
            "status": "new",
            "origin": origin,
            # Den som startade körningen eller lade till bolaget (196, P11).
            "ansvarig_anvandare": omfang.som_uuid(ansvarig_anvandare) or omfang.skapare(),
            # Samma allowlist som Postgres-lagringen. Att spegla den här är inte
            # dubbelarbete: sviten kör mot minnet, och ett fält som tyst faller
            # bort i den ena lagringen hade gett gröna tester mot en vy som är
            # tom i drift.
            **{
                namn: värde
                for namn, värde in (profil or {}).items()
                if namn
                in (
                    "orgnr",
                    "ort",
                    "postnr",
                    "sni",
                    "website",
                    "anstallda",
                    "omsattning",
                    "contact_role",
                    "contact_level",
                    "contact_form_url",
                    "contact_phone",
                    "lan",
                )
                and värde is not None
            },
            "created_at": _now(),
        }
        self.prospects.setdefault(tenant_id, []).append(prospect)
        return prospect

    @_omfangsfilter("prospekt")
    async def get_prospect(self, tenant_id: str, prospect_id: str) -> dict[str, Any] | None:
        return next(
            (p for p in self.prospects.get(tenant_id, []) if p["id"] == prospect_id), None
        )

    @_omfangsfilter("prospekt")
    async def get_prospects(self, tenant_id: str, prospect_ids: list[str]) -> list[dict[str, Any]]:
        valda = {str(i) for i in prospect_ids}
        return [p for p in self.prospects.get(tenant_id, []) if str(p["id"]) in valda]

    async def list_prospects(
        self,
        tenant_id: str,
        *,
        limit: int = 500,
        offset: int = 0,
        kolumner: Sequence[str] | None = None,
    ) -> list[dict[str, Any]]:
        sida = sorted(
            (p for p in self.prospects.get(tenant_id, []) if omfang.syns_prospekt(p)),
            key=lambda p: p["created_at"],
            reverse=True,
        )[offset : offset + limit]
        if kolumner is None:
            return sida
        # Som Postgres: bara de begärda kolumnerna (och id), så att en vy som
        # läser ett fält projektionen saknar fäller i sviten, inte i drift.
        falt = dict.fromkeys(("id", *kolumner))
        return [{k: p.get(k) for k in falt} for p in sida]

    async def arkivera_prospekt(
        self, tenant_id: str, prospect_ids: list[str], *, arkivera: bool
    ) -> list[str]:
        valda = set(prospect_ids)
        traffar: list[str] = []
        for p in self.prospects.get(tenant_id, []):
            # Omfånget i själva uppdateringen (granskningen M3).
            if p["id"] in valda and omfang.syns_prospekt(p):
                p["arkiverad_at"] = (p.get("arkiverad_at") or _now()) if arkivera else None
                traffar.append(p["id"])
        return traffar

    async def radera_prospekt(self, tenant_id: str, prospect_ids: list[str]) -> dict[str, list[str]]:
        valda = set(prospect_ids)
        tradar = {
            t["id"]: t.get("prospect_id")
            for t in self.outreach_threads.get(tenant_id, {}).values()
            if t.get("prospect_id") in valda
        }
        kontaktade = {
            tradar[m["thread_id"]]
            for m in self.outreach_messages.get(tenant_id, [])
            if m["thread_id"] in tradar and m.get("direction") == "outbound" and m.get("sent_at")
        }
        raderade = [p["id"] for p in self.prospects.get(tenant_id, []) if p["id"] in valda and p["id"] not in kontaktade]
        bort = set(raderade)
        # Speglar on delete cascade (010, 086, 107): tråden, dess meddelanden
        # och köposter, och Suite-raderna försvinner med prospektet.
        bort_tradar = {tid for tid, pid in tradar.items() if pid in bort}
        self.prospects[tenant_id] = [p for p in self.prospects.get(tenant_id, []) if p["id"] not in bort]
        for tid in bort_tradar:
            self.outreach_threads.get(tenant_id, {}).pop(tid, None)
        self.outreach_messages[tenant_id] = [
            m for m in self.outreach_messages.get(tenant_id, []) if m["thread_id"] not in bort_tradar
        ]
        self.send_queue[tenant_id] = [q for q in self.send_queue.get(tenant_id, []) if q["thread_id"] not in bort_tradar]
        for tabell in ("lead_anteckningar", "lead_uppgifter", "prospect_status_logg", "lead_samtal", "lead_handelser"):
            if hasattr(self, tabell):
                setattr(self, tabell, [r for r in getattr(self, tabell) if r.get("prospect_id") not in bort])
        # Mötet och dess tider (179) kaskaderar från prospektet.
        bort_moten = {m["id"] for m in self.lead_moten if m.get("prospect_id") in bort}
        self.lead_moten = [m for m in self.lead_moten if m["id"] not in bort_moten]
        self.lead_mote_tider = [r for r in self.lead_mote_tider if r["mote_id"] not in bort_moten]
        self.kalender_utskick = [p for p in self.kalender_utskick if p["mote_id"] not in bort_moten]
        return {"raderade": raderade, "kontaktade": sorted(kontaktade & valda)}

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
        prospect = await self.get_prospect(tenant_id, prospect_id)
        if not prospect:
            return None
        if status is not None and status != prospect.get("status"):
            if status_kalla not in ("kod", "manuell", "import"):
                raise ValueError(f"status_kalla={status_kalla!r} bryter mot checken (086).")
            self.prospect_status_logg.append(
                {
                    "id": str(uuid.uuid4()),
                    "tenant_id": tenant_id,
                    "prospect_id": prospect_id,
                    "fran": prospect.get("status"),
                    "till": status,
                    "kalla": status_kalla,
                    "created_at": _now(),
                }
            )
        for field, value in (
            ("status", status),
            ("icp_fit", icp_fit),
            ("qualified", qualified),
            ("disqualifiers", disqualifiers),
            ("origin", origin),
            ("orgnr", orgnr),
            ("website", website),
            ("contact_email", contact_email),
            ("contact_name", contact_name),
            ("contact_role", contact_role),
            ("contact_level", contact_level),
            ("contact_form_url", contact_form_url),
            ("kontakt_kalla", kontakt_kalla),
            ("kontakt_hamtad_at", kontakt_hamtad_at),
            ("kontakt_profil_url", kontakt_profil_url),
        ):
            if value is not None:
                if field == "contact_email" and kontakt_kalla is None and value != prospect.get("contact_email"):
                    # En ny adress utan ny källa är inte källans (granskningen K5),
                    # samma som Postgres-satsen.
                    for kallfalt in ("kontakt_kalla", "kontakt_hamtad_at", "kontakt_profil_url"):
                        prospect[kallfalt] = None
                prospect[field] = value
        return prospect

    # -- Leads Suite (migration 086) -----------------------------------------

    def _ager_prospekt(self, tenant_id: str, prospect_id: str) -> None:
        # Speglar FK + RLS: Postgres fäller en rad mot ett prospekt som inte
        # finns hos tenanten, så minnet ska också göra det.
        if not any(p["id"] == prospect_id for p in self.prospects.get(tenant_id, [])):
            raise ValueError(f"Prospektet {prospect_id} finns inte hos tenanten.")

    @staticmethod
    def _nyast_forst(rader: list[dict[str, Any]]) -> list[dict[str, Any]]:
        # reversed först: lika tidsstämplar ska också ge den senast skrivna först.
        return [dict(r) for r in sorted(reversed(rader), key=lambda r: r["created_at"], reverse=True)]

    async def add_lead_note(self, tenant_id: str, *, prospect_id: str, text: str) -> dict[str, Any]:
        self._ager_prospekt(tenant_id, prospect_id)
        rad = {
            "id": str(uuid.uuid4()),
            "tenant_id": tenant_id,
            "prospect_id": prospect_id,
            "text": text,
            "created_at": _now(),
        }
        self.lead_anteckningar.append(rad)
        return dict(rad)

    async def add_lead_samtal(
        self,
        tenant_id: str,
        *,
        prospect_id: str,
        utfall: str,
        aterkom_datum: str | None,
        anteckning: str | None,
    ) -> dict[str, Any]:
        self._ager_prospekt(tenant_id, prospect_id)
        if utfall not in ("ej_svar", "aterkom", "ej_intresserad", "kontakta_inte", "mote"):
            raise ValueError(f"okänt utfall {utfall!r}")  # speglar check-villkoret i 107
        rad = {
            "id": str(uuid.uuid4()),
            "tenant_id": tenant_id,
            "prospect_id": prospect_id,
            "utfall": utfall,
            "aterkom_datum": aterkom_datum,
            "anteckning": anteckning,
            "created_at": _now(),
        }
        self.lead_samtal.append(rad)
        return dict(rad)

    @_omfangsfilter("prospect_id")
    async def list_lead_samtal(
        self, tenant_id: str, *, prospect_id: str | None = None
    ) -> list[dict[str, Any]]:
        return [
            dict(r)
            for r in self.lead_samtal
            if r["tenant_id"] == tenant_id and (prospect_id is None or r["prospect_id"] == prospect_id)
        ]

    @_omfangsfilter("prospect_id")
    async def list_lead_notes(self, tenant_id: str, prospect_id: str) -> list[dict[str, Any]]:
        return [
            dict(r)
            for r in self.lead_anteckningar
            if r["tenant_id"] == tenant_id and r["prospect_id"] == prospect_id
        ]

    async def add_lead_task(
        self, tenant_id: str, *, prospect_id: str, titel: str, forfaller: str | None
    ) -> dict[str, Any]:
        self._ager_prospekt(tenant_id, prospect_id)
        rad = {
            "id": str(uuid.uuid4()),
            "tenant_id": tenant_id,
            "prospect_id": prospect_id,
            "titel": titel,
            # Samma form som Postgres-vägen: date → ISO-sträng.
            "forfaller": date.fromisoformat(forfaller).isoformat() if forfaller else None,
            "klar": False,
            "klar_at": None,
            "created_at": _now(),
        }
        self.lead_uppgifter.append(rad)
        return dict(rad)

    async def update_lead_task(
        self, tenant_id: str, task_id: str, *, klar: bool | None = None
    ) -> dict[str, Any] | None:
        for rad in self.lead_uppgifter:
            if rad["id"] == task_id and rad["tenant_id"] == tenant_id:
                if not self._syns_pid(tenant_id, rad["prospect_id"]):
                    # Utanför insynen: samma svar som en uppgift som inte finns (M2).
                    return None
                if klar is not None and klar != rad["klar"]:
                    rad["klar"] = klar
                    rad["klar_at"] = _now() if klar else None
                return dict(rad)
        return None

    @_omfangsfilter("prospect_id")
    async def list_lead_tasks(
        self, tenant_id: str, *, prospect_id: str | None = None, bara_oppna: bool = False
    ) -> list[dict[str, Any]]:
        rader = [
            r
            for r in self.lead_uppgifter
            if r["tenant_id"] == tenant_id
            and (prospect_id is None or r["prospect_id"] == prospect_id)
            and not (bara_oppna and r["klar"])
        ]
        rader.sort(key=lambda r: (r["forfaller"] is None, r["forfaller"] or "", r["created_at"]))
        return [dict(r) for r in rader]

    @_omfangsfilter("prospect_id")
    async def list_status_logg(
        self, tenant_id: str, *, prospect_id: str | None = None
    ) -> list[dict[str, Any]]:
        return self._nyast_forst(
            [
                r
                for r in self.prospect_status_logg
                if r["tenant_id"] == tenant_id and (prospect_id is None or r["prospect_id"] == prospect_id)
            ]
        )

    async def list_lead_views(self, tenant_id: str) -> list[dict[str, Any]]:
        return [dict(r) for r in self.lead_vyer if r["tenant_id"] == tenant_id]

    async def create_lead_view(
        self, tenant_id: str, *, namn: str, filter: dict[str, Any]
    ) -> dict[str, Any]:
        rad = {
            "id": str(uuid.uuid4()),
            "tenant_id": tenant_id,
            "namn": namn,
            "filter": json.loads(json.dumps(filter)),
            "created_at": _now(),
        }
        self.lead_vyer.append(rad)
        return dict(rad)

    async def delete_lead_view(self, tenant_id: str, view_id: str) -> bool:
        fore = len(self.lead_vyer)
        self.lead_vyer = [
            r for r in self.lead_vyer if not (r["id"] == view_id and r["tenant_id"] == tenant_id)
        ]
        return len(self.lead_vyer) < fore

    async def spara_bedomning(
        self, tenant_id: str, prospect_id: str, *, bedomning: dict[str, Any]
    ) -> dict[str, Any] | None:
        prospect = await self.get_prospect(tenant_id, prospect_id)
        if not prospect:
            return None
        # Påfyllnadens märkning (migration 158) står i BEDOMNINGSFALT, som i postgres.py.
        for falt in BEDOMNINGSFALT:
            if bedomning.get(falt) is not None:
                prospect[falt] = bedomning[falt]
        return prospect

    async def create_prospect_source(
        self,
        tenant_id: str,
        *,
        prospect_id: str,
        source_url: str,
        source_type: str,
        lawful_basis: str,
    ) -> dict[str, Any]:
        source = {
            "id": str(uuid.uuid4()),
            "tenant_id": tenant_id,
            "prospect_id": prospect_id,
            "source_url": source_url,
            "source_type": source_type,
            "lawful_basis": lawful_basis,
            "retrieved_at": _now(),
        }
        self.prospect_sources.setdefault(tenant_id, []).append(source)
        return source

    async def list_prospect_source_urls(self, tenant_id: str, prospect_id: str) -> set[str]:
        return {
            s["source_url"]
            for s in self.prospect_sources.get(tenant_id, [])
            if s["prospect_id"] == prospect_id
        }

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
        is_test: bool = False,
        # Migration 055. Se base.py:s docstring för värdemängden.
        model: str | None = None,
        prompt_lager: dict[str, str] | None = None,
        prospect_id: str | None = None,
    ) -> dict[str, Any]:
        # Samma värdemängd som check-villkoret i migration 025. Utan den här
        # raden tar minnet emot vad som helst medan Postgres kastar — och det
        # är exakt hur "ingen leads-körning har någonsin sparats" kunde vara
        # sant i ett halvår med grön testsvit.
        if agent_type not in AGENT_RUN_TYPES:
            raise ValueError(
                f"agent_type={agent_type!r} finns inte i agent_runs check-villkoret "
                f"{AGENT_RUN_TYPES}. Mot Postgres hade det här kastat check-violation."
            )
        run = {
            "id": str(uuid.uuid4()),
            "tenant_id": tenant_id,
            "agent_type": agent_type,
            "is_test": is_test,
            "model": model,
            "pack_version": pack_version,
            "skills_used": skills_used,
            "input": input_text,
            "output": output_text,
            "step_log": step_log,
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "latency_ms": latency_ms,
            "prospect_id": prospect_id,
            "created_at": _now(),
        }
        self.agent_runs.setdefault(tenant_id, []).append(run)
        # on conflict do nothing: första texten per hash står kvar.
        for hash_, text in (prompt_lager or {}).items():
            self.prompt_lager.setdefault(hash_, text)
        return run

    async def get_prompt_lager(self, hashar: list[str]) -> dict[str, str]:
        return {h: self.prompt_lager[h] for h in hashar if h in self.prompt_lager}

    async def list_agent_runs(
        self, tenant_id: str, *, agent_type: str | None = None, limit: int = 50,
        sammandrag: bool = False, prospect_id: str | None = None,
    ) -> list[dict[str, Any]]:
        runs = self.agent_runs.get(tenant_id, [])
        if agent_type:
            runs = [r for r in runs if r["agent_type"] == agent_type]
        if prospect_id:
            runs = [r for r in runs if str(r.get("prospect_id") or "") == str(prospect_id)]
        if omfang.aktivt() is not None:
            # Före taket, som Postgres-frågan (granskningen M2).
            runs = [r for r in runs if self._syns_rad(tenant_id, r, "valfritt_prospect_id")]
        runs = sorted(runs, key=lambda r: r["created_at"], reverse=True)[:limit]
        if sammandrag:
            return [{k: r.get(k) for k in AGENT_RUN_SAMMANDRAG} for r in runs]
        return runs

    @_omfangsfilter("valfritt_prospect_id")
    async def hamta_agent_run(self, tenant_id: str, run_id: str) -> dict[str, Any] | None:
        return next((r for r in self.agent_runs.get(tenant_id, []) if r["id"] == run_id), None)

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
        # Samma värdemängd som check-villkoret i migration 059 — minnet ska
        # kasta där Postgres kastar (samma regel som AGENT_RUN_TYPES ovan).
        if status not in ("queued", "processing", "completed", "failed"):
            raise ValueError(f"status={status!r} bryter mot leads_job_ledger-checken.")
        rad = self.leads_job_ledger.setdefault(
            job_id,
            {
                "job_id": job_id,
                "tenant_id": tenant_id,
                "prospect_id": prospect_id,
                "scope": scope,
                "created_at": _now(),
                "completed_at": None,
                "korning": None,
                "error": None,
                "is_test": False,
            },
        )
        rad["status"] = status
        rad["updated_at"] = _now()
        if status in ("completed", "failed"):
            rad["completed_at"] = _now()
        # Djupkopia: motorn muterar sitt dict efter skrivningen, och
        # liggaren ska visa det som skrevs — samma semantik som jsonb.
        if korning is not None:
            ny = {k: v for k, v in json.loads(json.dumps(korning)).items() if k != "styrning"}
            if "styrning" in (rad["korning"] or {}):
                ny["styrning"] = rad["korning"]["styrning"]
            rad["korning"] = ny
        if error is not None:
            rad["error"] = error
        if is_test is not None:
            rad["is_test"] = is_test

    def _iris_bestallt(self, tenant_id: str, sedan: datetime) -> int:
        summa = 0
        for r in self.leads_job_ledger.values():
            if (
                r["tenant_id"] != tenant_id
                or r["scope"] not in ("batch", "uppfoljning")
                or r.get("is_test")
                or r["status"] == "failed"
                or r.get("bestallt") is None
            ):
                continue
            skapad = r["created_at"]
            if isinstance(skapad, str):
                skapad = datetime.fromisoformat(skapad)
            if skapad >= sedan:
                summa += int(r["bestallt"])
        return summa

    async def summa_iris_bestallt(self, tenant_id: str, *, sedan: datetime) -> int:
        return self._iris_bestallt(tenant_id, sedan)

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
        # Ingen await mellan räkningen och skrivningen: i en händelseloop är
        # det samma lås som Postgres advisory lock ger.
        forbrukat = self._iris_bestallt(tenant_id, sedan)
        if tak is not None and not is_test and forbrukat + bestallt > tak:
            return {"bokad": False, "forbrukat": forbrukat}
        rad = self.leads_job_ledger.setdefault(
            job_id,
            {
                "job_id": job_id,
                "tenant_id": tenant_id,
                "prospect_id": None,
                "scope": "batch",
                "created_at": _now(),
                "completed_at": None,
                "korning": None,
                "error": None,
                "is_test": False,
            },
        )
        rad.update(status="queued", updated_at=_now(), is_test=bool(is_test), bestallt=int(bestallt))
        return {"bokad": True, "forbrukat": forbrukat}

    async def ledger_reservera(
        self,
        tenant_id: str,
        *,
        job_id: str,
        scope: str,
        prospect_id: str | None = None,
        bestallt: int | None = None,
    ) -> bool:
        rad = self.leads_job_ledger.get(job_id)
        if rad and (rad["tenant_id"] != tenant_id or rad["status"] != "failed"):
            return False
        nu = _now()
        self.leads_job_ledger[job_id] = {
            "job_id": job_id,
            "tenant_id": tenant_id,
            "prospect_id": prospect_id,
            "scope": scope,
            "status": "completed",
            "created_at": nu,
            "updated_at": nu,
            "completed_at": nu,
            "korning": None,
            "error": None,
            "is_test": False,
            "bestallt": bestallt,
        }
        return True

    async def ledger_slapp(self, tenant_id: str, job_id: str) -> None:
        rad = self.leads_job_ledger.get(job_id)
        if rad and rad["tenant_id"] == tenant_id:
            rad.update(status="failed", updated_at=_now())

    def _autopilot_idag(self, tenant_id: str, sedan: datetime) -> dict[str, Any]:
        korning: int | None = None
        uppfoljningar = 0
        for r in self.leads_job_ledger.values():
            if r["tenant_id"] != tenant_id or r["status"] == "failed":
                continue
            skapad = r["created_at"]
            if isinstance(skapad, str):
                skapad = datetime.fromisoformat(skapad)
            if skapad < sedan:
                continue
            if r["scope"] == "autopilot":
                korning = int(r.get("bestallt") or 0)
            elif r["scope"] == "uppfoljning":
                uppfoljningar += int(r.get("bestallt") or 0)
        return {"korning": korning, "uppfoljningar": uppfoljningar}

    async def autopilot_idag(self, tenant_id: str, *, sedan: datetime) -> dict[str, Any]:
        return self._autopilot_idag(tenant_id, sedan)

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
        # Ingen await mellan räkningen och skrivningen (se boka_iris_korning).
        rad = self.leads_job_ledger.get(job_id)
        if rad and rad["tenant_id"] == tenant_id and rad["status"] != "failed":
            return {"bokad": True, "skal": None}
        if tak is not None and self._iris_bestallt(tenant_id, sedan) + 1 > tak:
            return {"bokad": False, "skal": "dagstak"}
        if dagsmal is not None:
            idag = self._autopilot_idag(tenant_id, dagsmal_sedan or sedan)
            if int(idag["korning"] or 0) + idag["uppfoljningar"] + 1 > dagsmal:
                return {"bokad": False, "skal": "dagsmal"}
        if rad:
            del self.leads_job_ledger[job_id]
        await self.ledger_reservera(tenant_id, job_id=job_id, scope="uppfoljning", prospect_id=prospect_id, bestallt=1)
        return {"bokad": True, "skal": None}

    async def autopilot_period(self, tenant_id: str, *, sedan: datetime) -> dict[str, Any]:
        summor = {"korningar": 0, "uppfoljningar": 0}
        for r in self.leads_job_ledger.values():
            if r["tenant_id"] != tenant_id or r["status"] == "failed" or r["scope"] not in ("autopilot", "uppfoljning"):
                continue
            skapad = r["created_at"]
            if isinstance(skapad, str):
                skapad = datetime.fromisoformat(skapad)
            if skapad >= sedan:
                summor["korningar" if r["scope"] == "autopilot" else "uppfoljningar"] += int(r.get("bestallt") or 0)
        return summor

    async def manuellt_uppfoljda(self, tenant_id: str) -> set[str]:
        return {
            r["job_id"].split(":", 1)[1]
            for r in self.leads_job_ledger.values()
            if r["tenant_id"] == tenant_id and r["scope"] == "uppfoljning_manuell" and r["status"] != "failed"
        }

    async def antal_godkanda_utkast(self, tenant_id: str) -> int:
        antal = 0
        for q in self.send_queue.get(tenant_id, []):
            grindar = q.get("gate_checks") or {}
            if q.get("status") == "sent" or (isinstance(grindar, dict) and grindar.get("approved_by") == "human"):
                antal += 1
        return antal

    async def get_leads_job_status(self, tenant_id: str, job_id: str) -> str | None:
        rad = self.leads_job_ledger.get(job_id)
        if not rad or rad["tenant_id"] != tenant_id or not self._syns_jobb(tenant_id, job_id):
            return None
        return rad["status"]

    _KORNINGSFALT = ("job_id", "status", "scope", "is_test", "created_at", "updated_at",
                     "completed_at", "error", "korning")

    def _korningsrad(self, rad: dict[str, Any]) -> dict[str, Any]:
        return {f: rad.get(f) for f in self._KORNINGSFALT}

    @_omfangsfilter("mangd_prospekt")
    async def list_prospekt_i_research(self, tenant_id: str) -> set[str]:
        return {
            str(r["prospect_id"])
            for r in self.leads_job_ledger.values()
            if r["tenant_id"] == tenant_id
            and r.get("prospect_id")
            and r["status"] in ("queued", "processing")
            and r["scope"] in ("research", "research_and_draft")
        }

    @_omfangsfilter("nyckel_prospekt")
    async def utkastjobb_lage(self, tenant_id: str) -> dict[str, dict[str, Any]]:
        ut: dict[str, dict[str, Any]] = {}
        # Insättningsordning = skapandeordning: det senare jobbet skriver över.
        for r in self.leads_job_ledger.values():
            if r["tenant_id"] == tenant_id and r.get("prospect_id") and r["scope"] == "utkast":
                ut[str(r["prospect_id"])] = {"status": r["status"], "error": r.get("error")}
        return ut

    #: Som PostgresStorage._KORNING_SQL_LATT: arbetsminnet skärs bort om det inte begärs.
    _ARBETSMINNE = ("kandidater", "webbpool", "listspar", "utslag", "rapporterade")

    def _latt(self, rad: dict[str, Any]) -> dict[str, Any]:
        k = rad.get("korning")
        if isinstance(k, dict):
            rad = {**rad, "korning": {f: v for f, v in k.items() if f not in self._ARBETSMINNE}}
        return rad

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
        from ..leads.listvy import korning_sammandrag

        rader = [
            r for r in self.leads_job_ledger.values()
            if r["tenant_id"] == tenant_id and r["scope"] in ("batch", "lista")
            and (status is None or r["status"] == status)
            and (utom is None or r["job_id"] != utom)
            and (
                produkt_id is None
                or (isinstance(r.get("korning"), dict) and str(r["korning"].get("produkt_id") or "") == produkt_id)
            )
            and omfang.syns_korning(r.get("korning") if isinstance(r.get("korning"), dict) else None)
        ]
        # Senast insatta först INNAN sorteringen: sort() är stabil, så två
        # jobb med samma created_at (snabb maskin, samma millisekund) behåller
        # annars äldst-först-ordningen och bryter "nyast först"-kontraktet.
        rader.reverse()
        rader.sort(key=lambda r: r["created_at"], reverse=True)
        ut = [self._korningsrad(r) for r in rader[:limit]]
        if arbetsminne:
            return ut
        latta = [self._latt(r) for r in ut]
        if sammandrag:
            return [{**r, "korning": korning_sammandrag(r.get("korning"))} for r in latta]
        return latta

    async def list_andra_korningars_bolag(
        self, tenant_id: str, *, utom: str, limit: int = 20
    ) -> list[dict[str, Any]]:
        def _bolag(rader: Any) -> list[dict[str, Any]]:
            return [
                {"company_name": r.get("company_name"), "orgnr": r.get("orgnr")}
                for r in (rader if isinstance(rader, list) else []) if isinstance(r, dict)
            ]

        rader = [
            r for r in self.leads_job_ledger.values()
            if r["tenant_id"] == tenant_id and r["scope"] in ("batch", "lista")
            and r["status"] == "processing" and r["job_id"] != utom
        ]
        rader.reverse()
        rader.sort(key=lambda r: r["created_at"], reverse=True)
        ut: list[dict[str, Any]] = []
        for r in rader[:limit]:
            k = r.get("korning")
            if not isinstance(k, dict) or not k or k.get("klar"):
                continue
            vilande = bool(k.get("vilande"))
            tratt = k.get("tratt") if not vilande and isinstance(k.get("tratt"), list) else []
            ut.append({
                "job_id": r["job_id"],
                "vilande": vilande,
                "kandidater": _bolag(k.get("kandidater")),
                "listspar": [] if vilande else _bolag(k.get("listspar")),
                "tratt": [t.get("namn") for t in tratt if isinstance(t, dict)],
            })
        return ut

    async def get_sidcache(self, tenant_id: str, url: str) -> dict[str, Any] | None:
        rad = self.__dict__.setdefault("sidcache", {}).get((tenant_id, url))
        return dict(rad) if rad else None

    async def put_sidcache(self, tenant_id: str, url: str, *, innehall: str | None, fel: str | None) -> None:
        self.__dict__.setdefault("sidcache", {})[(tenant_id, url)] = {
            "innehall": innehall, "fel": fel, "hamtad_at": datetime.now(timezone.utc),
        }

    def _sidcacheraknare(self, tenant_id: str, url: str) -> int:
        rad = self.__dict__.setdefault("sidcache", {}).get((tenant_id, url)) or {}
        text = str(rad.get("innehall") or "")
        return int(text) if text.isdigit() else 0

    async def ta_sidcacheplats(self, tenant_id: str, url: str, *, tak: int) -> bool:
        # Ingen await mellan läsningen och skrivningen: atomiskt i händelseloopen.
        n = self._sidcacheraknare(tenant_id, url)
        if n >= tak:
            return False
        self.__dict__.setdefault("sidcache", {})[(tenant_id, url)] = {
            "innehall": str(n + 1), "fel": None, "hamtad_at": datetime.now(timezone.utc),
        }
        return True

    async def slapp_sidcacheplats(self, tenant_id: str, url: str) -> None:
        rad = self.__dict__.setdefault("sidcache", {}).get((tenant_id, url))
        if rad is not None:
            rad["innehall"] = str(max(0, self._sidcacheraknare(tenant_id, url) - 1))

    async def set_korning_styrning(self, tenant_id: str, job_id: str, styrning: str | None) -> bool:
        rad = self.leads_job_ledger.get(job_id)
        if (not rad or rad["tenant_id"] != tenant_id or rad["scope"] != "batch"
                or rad["status"] != "processing" or not rad["korning"] or rad["korning"].get("klar")):
            return False
        rad["korning"]["styrning"] = styrning
        rad["updated_at"] = _now()
        return True

    @_omfangsfilter("korning")
    async def get_leads_korning(
        self, tenant_id: str, job_id: str, *, arbetsminne: bool = True
    ) -> dict[str, Any] | None:
        rad = self.leads_job_ledger.get(job_id)
        if not rad or rad["tenant_id"] != tenant_id or rad["scope"] not in ("batch", "lista"):
            return None
        ut = self._korningsrad(rad)
        return ut if arbetsminne else self._latt(ut)

    async def get_korning_styrning(self, tenant_id: str, job_id: str) -> str | None:
        if not self._syns_jobb(tenant_id, job_id):
            return None
        rad = await self.get_leads_korning(tenant_id, job_id)
        return ((rad or {}).get("korning") or {}).get("styrning")

    # -- Leadslistor (tillägget 'leadlists', migration 060) -----------------

    _LEAD_LIST_STATUSAR = ("bestalld", "byggs", "klar", "fel")
    _LEAD_ITEM_TYPER = ("bolag", "privatperson")

    _LEAD_LIST_KALLOR = ("sok", "kombinerad", "import", "crm", "saljlista", "webbpool")  # 108
    _KONTAKTFILTER = ("alla", "telefon", "mejl", "bada")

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
        if not 1 <= antal <= 200:
            raise ValueError(f"antal={antal} bryter mot lead_lists-checken (1–200).")
        if kalla not in self._LEAD_LIST_KALLOR:
            raise ValueError(f"kalla={kalla!r} bryter mot lead_lists-checken (082).")
        if kontaktfilter is not None and kontaktfilter not in self._KONTAKTFILTER:
            raise ValueError(f"kontaktfilter={kontaktfilter!r} bryter mot lead_lists-checken (082).")
        rad = {
            "id": str(uuid.uuid4()),
            "tenant_id": tenant_id,
            "titel": titel,
            "icp": icp,
            "antal": antal,
            "status": "bestalld",
            "felorsak": None,
            "is_test": is_test,
            "kalla": kalla,
            # Skyddad uteslutningslista (migration 200): kolumnens standardvärde.
            "skyddad": False,
            "kallistor": list(kallistor) if kallistor else None,
            "kontaktfilter": kontaktfilter,
            # jsonb (152): en kopia, som Postgres, så att anroparens dict inte delas.
            "importinfo": json.loads(json.dumps(importinfo, default=str)) if importinfo is not None else None,
            "created_at": _now(),
            "completed_at": None,
        }
        self.lead_lists.setdefault(tenant_id, []).append(rad)
        return dict(rad)

    async def satt_importinfo(self, tenant_id: str, list_id: str, importinfo: dict[str, Any] | None) -> None:
        for rad in self.lead_lists.get(tenant_id, []):
            if rad["id"] == list_id:
                rad["importinfo"] = json.loads(json.dumps(importinfo, default=str)) if importinfo is not None else None


    async def saljlista_fyll_pa(self, tenant_id: str, rader: list[dict[str, Any]]) -> int:
        """Minnesformen av 105:ans SQL-funktion: samma dedupnycklar
        (orgnr-siffror eller gement bolagsnamn), samma fält."""
        lista = self._saljlista.setdefault(tenant_id, [])

        def _siffror(v: Any) -> str:
            return "".join(c for c in str(v or "") if c.isdigit())

        n = 0
        for rad in rader:
            namn = str(rad.get("foretagsnamn") or "").strip()
            if not namn:
                continue
            orgnr = _siffror(rad.get("orgnr"))
            if any(
                (orgnr and _siffror(r.get("orgnr")) == orgnr)
                or r.get("foretagsnamn", "").casefold() == namn.casefold()
                for r in lista
            ):
                continue
            lista.append(
                {
                    "foretagsnamn": namn,
                    "orgnr": str(rad.get("orgnr") or ""),
                    "kontaktperson": str(rad.get("kontaktperson") or ""),
                    "kontaktnummer": str(rad.get("kontaktnummer") or ""),
                    "kontaktmail": str(rad.get("kontaktmail") or ""),
                    "anteckningar": str(rad.get("anteckningar") or ""),
                }
            )
            n += 1
        return n

    async def set_lead_list_status(
        self, tenant_id: str, list_id: str, *, status: str, felorsak: str | None = None
    ) -> None:
        if status not in self._LEAD_LIST_STATUSAR:
            raise ValueError(f"status={status!r} bryter mot lead_lists-checken.")
        for rad in self.lead_lists.get(tenant_id, []):
            if rad["id"] == list_id:
                rad["status"] = status
                rad["felorsak"] = felorsak
                if status in ("klar", "fel"):
                    rad["completed_at"] = _now()
                return

    async def list_lead_lists(self, tenant_id: str, *, limit: int = 50) -> list[dict[str, Any]]:
        rader = sorted(
            self.lead_lists.get(tenant_id, []), key=lambda r: r["created_at"], reverse=True
        )[:limit]
        return [
            {**r, "item_count": sum(1 for i in self.lead_list_items if i["list_id"] == r["id"] and i.get("signal") != "flyttad")}
            for r in rader
        ]

    async def get_lead_list(self, tenant_id: str, list_id: str) -> dict[str, Any] | None:
        for rad in self.lead_lists.get(tenant_id, []):
            if rad["id"] == list_id:
                return dict(rad)
        return None

    async def add_lead_list_item(
        self, tenant_id: str, *, list_id: str, **falt: Any
    ) -> dict[str, Any]:
        item_typ = falt.get("item_typ") or "bolag"
        if item_typ not in self._LEAD_ITEM_TYPER:
            raise ValueError(f"item_typ={item_typ!r} bryter mot lead_list_items-checken.")
        rad = {
            "id": str(uuid.uuid4()),
            "list_id": list_id,
            "tenant_id": tenant_id,
            "item_typ": item_typ,
            "company_name": falt.get("company_name") or "",
            "website": falt.get("website"),
            "ort": falt.get("ort"),
            "contact_name": falt.get("contact_name"),
            "contact_role": falt.get("contact_role"),
            "contact_email": falt.get("contact_email"),
            "contact_level": falt.get("contact_level"),
            "source_name": falt.get("source_name"),
            "source_url": falt.get("source_url"),
            "signal": falt.get("signal"),
            "signal_detalj": falt.get("signal_detalj"),
            "contact_phone": falt.get("contact_phone"),
            "orgnr": falt.get("orgnr"),
            "lan": falt.get("lan"),
            "postnr": falt.get("postnr"),
            "webbniva": falt.get("webbniva"),
            "webbrevision": falt.get("webbrevision"),
            # Migration 152: date-kolumnen kommer ur Postgres som ISO-sträng.
            "avtalsslut": str(falt["avtalsslut"])[:10] if falt.get("avtalsslut") else None,
            "extra": json.loads(json.dumps(falt["extra"])) if falt.get("extra") is not None else None,
            "prospect_id": None,
            "kallor": [],
            "processad_at": None,
            # Migration 190: efterkontrollens spår, när raden bär ett.
            "kontaktspar": json.loads(json.dumps(falt["kontaktspar"], default=str))
            if falt.get("kontaktspar") is not None else None,
            "efterkontroll_at": _now() if falt.get("kontaktspar") is not None else None,
            "created_at": _now(),
        }
        self.lead_list_items.append(rad)
        return dict(rad)

    @_omfangsfilter("valfritt_prospect_id")
    async def list_lead_list_items(
        self, tenant_id: str, list_id: str, *, med_flyttade: bool = False
    ) -> list[dict[str, Any]]:
        return [
            dict(i)
            for i in self.lead_list_items
            if i["list_id"] == list_id and i["tenant_id"] == tenant_id
            and (med_flyttade or i.get("signal") != "flyttad")
        ]

    async def uppdatera_listrad(self, tenant_id: str, item_id: str, falt: dict[str, Any]) -> None:
        from .base import LISTRAD_UPPDATERBARA

        for i in self.lead_list_items:
            if str(i["id"]) == str(item_id) and i["tenant_id"] == tenant_id:
                i.update({k: v for k, v in falt.items() if k in LISTRAD_UPPDATERBARA})

    # -- Efterkontrollen (P8, migration 190) ----------------------------------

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
        if prospect_id is not None:
            rader = [p for p in self.prospects.get(tenant_id, []) if str(p["id"]) == str(prospect_id)]
        else:
            rader = [i for i in self.lead_list_items if str(i["id"]) == str(item_id) and i["tenant_id"] == tenant_id]
        for rad in rader:
            # JSON-rundan som Postgres: spåret lagras, inte anroparens objekt.
            rad["kontaktspar"] = json.loads(json.dumps(spar, default=str))
            rad["efterkontroll_at"] = kontrollerad.isoformat() if kontrollerad else _now()
            for f, v in (falt or {}).items():
                if f in ("website", "contact_email", "contact_phone") and v not in (None, "") and str(v).strip():
                    if f != "website" and str(rad.get(f) or "").strip():
                        continue  # fyller bara ett tomt fält
                    rad[f] = str(v).strip()

    async def efterkontroll_urval(
        self, tenant_id: str, *, aldre_an: datetime, skapad_efter: datetime, limit: int,
        max_dagliga: int = 2,
    ) -> list[dict[str, Any]]:
        if limit <= 0:
            return []
        from ..leads.forfilter import ar_enskild_firma

        def tid_ur(varde: Any) -> datetime | None:
            if isinstance(varde, str):
                return datetime.fromisoformat(varde.replace("Z", "+00:00"))
            return varde

        def due(rad: dict[str, Any]) -> bool:
            tid = tid_ur(rad.get("efterkontroll_at"))
            skapad = tid_ur(rad.get("created_at"))
            if skapad is None or skapad < skapad_efter:
                return False
            if ar_enskild_firma(rad.get("orgnr")) or "enskild" in str(rad.get("signal_detalj") or "").casefold():
                return False
            spar = rad.get("kontaktspar")
            if isinstance(spar, dict) and not (
                spar.get("omprova") and int(spar.get("dagliga") or 0) < max_dagliga
            ):
                return False
            return tid is None or tid < aldre_an

        falt = ("company_name", "orgnr", "ort", "postnr", "website", "contact_email", "contact_phone",
                "contact_name", "contact_role", "kontaktspar", "efterkontroll_at", "created_at")
        rader: list[dict[str, Any]] = []
        for p in self.prospects.get(tenant_id, []):
            if (
                p.get("origin") == "ring" and not p.get("arkiverad_at") and due(p)
                and (p.get("status") or "new") not in ("lost", "suppressed", "meeting", "won")
            ):
                rader.append({"typ": "prospekt", "id": str(p["id"]), **{f: p.get(f) for f in falt}})
        provlistor = {str(lst["id"]) for lst in self.lead_lists.get(tenant_id, []) if lst.get("is_test")}
        for i in self.lead_list_items:
            if (
                i["tenant_id"] == tenant_id and i.get("signal") in ("listspar", "ring")
                and str(i["list_id"]) not in provlistor and due(i)
            ):
                rader.append({"typ": "listrad", "id": str(i["id"]), **{f: i.get(f) for f in falt}})

        def ordning(r: dict[str, Any]) -> tuple:
            tid = r.get("efterkontroll_at")
            return (tid is not None, str(tid or ""), str(r.get("created_at") or ""), r["id"])

        return sorted(rader, key=ordning)[:limit]

    async def byt_prospekt_ursprung(
        self, tenant_id: str, prospect_id: str, *, fran: str, till: str
    ) -> dict[str, Any] | None:
        # Kontroll och byte utan await emellan: atomärt i händelseloopen,
        # som den villkorade satsen i Postgres.
        for p in self.prospects.get(tenant_id, []):
            if str(p["id"]) == str(prospect_id):
                if p.get("origin") != fran:
                    return None
                p["origin"] = till
                return p
        return None

    async def efterkontroll_antal_sedan(self, tenant_id: str, sedan: datetime) -> int:
        def raknas(rad: dict[str, Any]) -> bool:
            tid = rad.get("efterkontroll_at")
            if isinstance(tid, str):
                tid = datetime.fromisoformat(tid.replace("Z", "+00:00"))
            return tid is not None and tid >= sedan and (rad.get("kontaktspar") or {}).get("nar") == "dagligt"

        return sum(1 for p in self.prospects.get(tenant_id, []) if raknas(p)) + sum(
            1 for i in self.lead_list_items if i["tenant_id"] == tenant_id and raknas(i)
        )

    async def satt_listprocessering(self, tenant_id: str, list_id: str, processering: dict[str, Any] | None) -> None:
        for rad in self.lead_lists.get(tenant_id, []):
            if rad["id"] == list_id:
                rad["processering"] = json.loads(json.dumps(processering, default=str)) if processering else None

    @_omfangsfilter("mangd_prospekt")
    async def listkopplade_prospekt(self, tenant_id: str) -> set[str]:
        return {
            str(i["prospect_id"]) for i in self.lead_list_items
            if i["tenant_id"] == tenant_id and i.get("prospect_id")
        }

    async def markera_listrad_flyttad(self, tenant_id: str, item_id: str, *, signal_detalj: str) -> None:
        for i in self.lead_list_items:
            if str(i["id"]) == str(item_id) and i["tenant_id"] == tenant_id:
                i["signal"], i["signal_detalj"] = "flyttad", signal_detalj

    async def spara_listutkast(
        self, tenant_id: str, item_id: str, utkast: dict[str, Any] | None
    ) -> None:
        for i in self.lead_list_items:
            if str(i["id"]) == str(item_id) and i["tenant_id"] == tenant_id:
                i["utkast"] = json.loads(json.dumps(utkast)) if utkast is not None else None

    # -- Skyddad uteslutningslista (migration 200), som i PostgresStorage ----

    def _uteslutning(self) -> dict[str, Any]:
        return self.__dict__.setdefault("_uteslutningsdata", {"salt": {}, "summor": []})

    async def uteslutningssalt(self, tenant_id: str, *, skapa: bool = False) -> str | None:
        salter = self._uteslutning()["salt"]
        if tenant_id not in salter and skapa:
            salter[tenant_id] = secrets.token_hex(32)
        return salter.get(tenant_id)

    async def skapa_skyddad_lista(self, tenant_id: str, *, titel: str) -> dict[str, Any]:
        lista = await self.create_lead_list(tenant_id, titel=titel, icp={}, antal=1, kalla="crm")
        for rad in self.lead_lists.get(tenant_id, []):
            if rad["id"] == lista["id"]:
                rad.update(skyddad=True, status="klar", completed_at=_now())
                return dict(rad)
        return lista

    async def lagg_uteslutningssummor(self, tenant_id: str, list_id: str, rader: list[list[str]]) -> int:
        for summor in rader:
            # Postgres-villkoren (migration 200): 1–4 summor, 64 hextecken var.
            if not 1 <= len(summor) <= 4 or any(not re.fullmatch(r"[0-9a-f]{64}", s) for s in summor):
                raise ValueError("uteslutning_summor: en rad bär 1–4 summor på 64 hextecken.")
        lagrade = self._uteslutning()["summor"]
        lagda = 0
        for summor in rader:
            # Samma bolag två gånger i SAMMA lista blir en rad: en befintlig rad
            # som redan bär varje summa. Mellan listor dedupliceras inget, så att
            # en ny version av listan bär hela kundbasen när den gamla raderas.
            if any(
                r["tenant_id"] == tenant_id and r["list_id"] == list_id and set(summor) <= set(r["summor"])
                for r in lagrade
            ):
                continue
            lagrade.append({"tenant_id": tenant_id, "list_id": list_id, "summor": list(summor)})
            lagda += 1
        return lagda

    async def lista_uteslutningssummor(self, tenant_id: str) -> list[str]:
        return [s for r in self._uteslutning()["summor"] if r["tenant_id"] == tenant_id for s in r["summor"]]

    async def rakna_uteslutningssummor(self, tenant_id: str) -> dict[str, int]:
        ut: dict[str, int] = {}
        for r in self._uteslutning()["summor"]:
            if r["tenant_id"] == tenant_id:
                ut[r["list_id"]] = ut.get(r["list_id"], 0) + 1
        return ut

    async def finns_uteslutningssumma(self, tenant_id: str, summor: list[str]) -> bool:
        return any(r["tenant_id"] == tenant_id and set(r["summor"]) & set(summor) for r in self._uteslutning()["summor"])

    async def lista_kundlistans_bolag(self, tenant_id: str) -> list[dict[str, Any]]:
        return [r for r in await self.lista_upptagna_bolag(tenant_id) if r["kalla"] == "crm" and r["list_id"]]

    async def lista_upptagna_bolag(self, tenant_id: str) -> list[dict[str, Any]]:
        from ..crm.lagring import upptagen_rad as _crm_upptagen_rad

        crm = {r["id"] for r in self.lead_lists.get(tenant_id, []) if r.get("kalla") == "crm"}
        return [
            *(
                {"company_name": p.get("company_name"), "orgnr": p.get("orgnr"), "kalla": "lead", "list_id": None,
                 "website": None, "contact_email": None}
                for p in self.prospects.get(tenant_id, [])
            ),
            *(
                {
                    "company_name": i.get("company_name"),
                    "orgnr": i.get("orgnr"),
                    "kalla": "crm" if i["list_id"] in crm else "lead",
                    "list_id": i["list_id"],
                    # Bara för kundlistans rader, som i PostgresStorage.
                    "website": i.get("website") if i["list_id"] in crm else None,
                    "contact_email": i.get("contact_email") if i["list_id"] in crm else None,
                }
                for i in self.lead_list_items
                if i["tenant_id"] == tenant_id
            ),
            # Kundens CRM (migration 160), som i PostgresStorage.
            *(
                rad
                for b in getattr(self, "_crm", {}).get("crm_bolag", {}).values()
                if b["tenant_id"] == tenant_id and (rad := _crm_upptagen_rad(b))
            ),
        ]

    async def rensa_lead_list_items(self, tenant_id: str, list_id: str) -> int:
        fore = len(self.lead_list_items)
        self.lead_list_items = [
            i
            for i in self.lead_list_items
            if not (i["list_id"] == list_id and i["tenant_id"] == tenant_id)
        ]
        return fore - len(self.lead_list_items)

    async def delete_lead_list(self, tenant_id: str, list_id: str) -> bool:
        listor = self.lead_lists.get(tenant_id, [])
        if not any(r["id"] == list_id for r in listor):
            return False
        self.lead_lists[tenant_id] = [r for r in listor if r["id"] != list_id]
        # on delete cascade (060): raderna följer med, och summorna (200).
        await self.rensa_lead_list_items(tenant_id, list_id)
        data = self._uteslutning()
        data["summor"] = [r for r in data["summor"] if not (r["tenant_id"] == tenant_id and r["list_id"] == list_id)]
        return True

    async def stada_hangande_leadsjobb(
        self, tenant_id: str, *, aldre_an_minuter: int, utom: list[str] | None = None
    ) -> list[str]:
        # Speglar UPDATE ... RETURNING i postgres.py: samma statusar, samma
        # klocka (updated_at), pausade körningar orörda, completed_at sätts.
        from ..jobs.stadare import HANGFEL_JOBB, VACKNING_RESERV_MINUTER

        grans = datetime.now(timezone.utc) - timedelta(minutes=aldre_an_minuter)
        reserv = datetime.now(timezone.utc) - timedelta(minutes=VACKNING_RESERV_MINUTER)
        undantag = set(utom or ())
        stadade: list[str] = []
        for rad in self.leads_job_ledger.values():
            k = rad.get("korning")
            senast = datetime.fromisoformat(rad.get("updated_at") or rad["created_at"])
            # Väcks i stället (se postgres.py): processing, inom reservgränsen,
            # ej klar, inget listjobb, inget i research.
            vackbar = (
                rad["status"] == "processing"
                # En vilande körning (korning.vila) fälls aldrig.
                and (senast >= reserv or (isinstance(k, dict) and isinstance(k.get("vilande"), dict)))
                and rad.get("scope") == "batch"
                and isinstance(k, dict)
                and k.get("klar") is not True
                and k.get("kalla") != "lista"
                and not k.get("pagaende")
            )
            if (
                rad["tenant_id"] == tenant_id
                and rad["status"] in ("queued", "processing")
                and rad["job_id"] not in undantag
                and (k or {}).get("styrning") != "paus"
                and not vackbar
                and senast < grans
            ):
                rad["status"] = "failed"
                rad["error"] = rad.get("error") or HANGFEL_JOBB
                rad["completed_at"] = _now()
                stadade.append(rad["job_id"])
        return stadade

    async def stada_hangande_leadslistor(
        self,
        tenant_id: str,
        *,
        aldre_an_minuter: int,
        felorsak: str,
        utom: list[str] | None = None,
    ) -> list[str]:
        grans = datetime.now(timezone.utc) - timedelta(minutes=aldre_an_minuter)
        undantag = set(utom or ())
        stadade: list[str] = []
        for rad in self.lead_lists.get(tenant_id, []):
            if (
                rad["status"] in ("bestalld", "byggs")
                and rad["id"] not in undantag
                and datetime.fromisoformat(rad["created_at"]) < grans
            ):
                rad["status"] = "fel"
                rad["felorsak"] = felorsak
                rad["completed_at"] = _now()
                stadade.append(rad["id"])
        for list_id in stadade:
            await self.rensa_lead_list_items(tenant_id, list_id)
        return stadade

    async def sum_leads_tokens(self, tenant_id: str, *, hours: int = 24) -> int:
        # Speglar SQL-frågan i postgres.py: leads-typerna, tidsfönster,
        # tokens_in + tokens_out, testkörningar MEDräknade.
        return self._sum_tokens(tenant_id, LEADS_BUDGET_AGENT_TYPES, hours)

    async def sum_support_tokens(self, tenant_id: str, *, hours: int = 24) -> int:
        return self._sum_tokens(tenant_id, SUPPORT_BUDGET_AGENT_TYPES, hours)

    async def daily_support_usage(
        self, tenant_id: str, *, days: int = 30
    ) -> list[dict[str, Any]]:
        # Speglar SQL-frågan i postgres.py: gruppera per dag, nyaste först,
        # dagar utan körningar utelämnas.
        granser = datetime.now(timezone.utc) - timedelta(days=days)
        per_dag: dict[str, dict[str, int]] = {}
        for r in self.agent_runs.get(tenant_id, []):
            if r["agent_type"] not in SUPPORT_BUDGET_AGENT_TYPES:
                continue
            skapad = datetime.fromisoformat(r["created_at"])
            if skapad < granser:
                continue
            dag = per_dag.setdefault(
                skapad.date().isoformat(),
                {"korningar": 0, "korningar_test": 0, "tokens_in": 0, "tokens_out": 0},
            )
            dag["korningar_test" if r.get("is_test") else "korningar"] += 1
            dag["tokens_in"] += int(r.get("tokens_in") or 0)
            dag["tokens_out"] += int(r.get("tokens_out") or 0)
        return [
            {"datum": datum, **varden}
            for datum, varden in sorted(per_dag.items(), reverse=True)
        ]

    def _sum_tokens(self, tenant_id: str, agent_types: tuple[str, ...], hours: int) -> int:
        granser = datetime.now(timezone.utc) - timedelta(hours=hours)
        total = 0
        for r in self.agent_runs.get(tenant_id, []):
            if r["agent_type"] not in agent_types:
                continue
            if datetime.fromisoformat(r["created_at"]) < granser:
                continue
            total += int(r.get("tokens_in") or 0) + int(r.get("tokens_out") or 0)
        return total

    async def support_oversikt_underlag(
        self, tenant_id: str, *, sedan: str, is_test: bool | None
    ) -> dict[str, Any]:
        # Speglar SQL-varianten i postgres.py: samma urval, samma fält.
        def _tid(iso: str | None) -> datetime | None:
            if not iso:
                return None
            t = datetime.fromisoformat(iso)
            return t if t.tzinfo else t.replace(tzinfo=timezone.utc)

        fran = _tid(sedan)
        svar: dict[str, datetime] = {}
        for d in self.decisions:
            if d["tenant_id"] != tenant_id or d["event"] not in ("auto_sent", "approved_and_sent"):
                continue
            eid = d.get("email_id")
            tid = _tid(d["created_at"])
            if eid and tid and (eid not in svar or tid < svar[eid]):
                svar[eid] = tid

        mejl = []
        for e in self.emails.values():
            if e["tenant_id"] != tenant_id:
                continue
            if e["status"] in ("att_hantera", "lead", "ej_relaterat"):
                continue
            if (e.get("klass") or "support") != "support":
                continue
            if is_test is not None and bool(e.get("is_test")) != is_test:
                continue
            mottaget = _tid(e["received_at"])
            if fran and mottaget and mottaget < fran:
                continue
            c = self.classifications.get(e["id"]) or {}
            kallor = c.get("kb_sources")
            forsta = svar.get(e["id"])
            mejl.append(
                {
                    "id": e["id"],
                    "received_at": mottaget.isoformat() if mottaget else e["received_at"],
                    "status": e["status"],
                    "category": c.get("category"),
                    "escalate": c.get("escalate"),
                    "kb_traffar": len(kallor) if isinstance(kallor, list) else None,
                    "forsta_svar": forsta.isoformat() if forsta else None,
                }
            )

        korningar = [
            r
            for r in self.agent_runs.get(tenant_id, [])
            if r["agent_type"] == "support"
            and not r.get("is_test")
            and (not fran or (_tid(r["created_at"]) or fran) >= fran)
        ]
        modeller: dict[str, int] = {}
        for r in korningar:
            m = r.get("model")
            if m and m != "svarscache":
                modeller[m] = modeller.get(m, 0) + 1
        return {
            "mejl": mejl,
            "korningar": {
                "antal": len(korningar),
                "tokens_in": sum(int(r.get("tokens_in") or 0) for r in korningar),
                "tokens_out": sum(int(r.get("tokens_out") or 0) for r in korningar),
                "cache": sum(1 for r in korningar if r.get("model") == "svarscache"),
                "modell": max(modeller, key=lambda k: modeller[k]) if modeller else None,
            },
            "kb_artiklar": len(self.kb.get(tenant_id, [])),
        }

    async def weekly_analytics(self, tenant_id: str, *, weeks: int = 8) -> dict[str, Any]:
        # Speglar SQL-varianten i postgres.py, inklusive de tomma veckorna:
        # serien byggs ur kalendern, inte ur raderna. Skulle den här räkna på
        # ett annat sätt vore testsviten grön mot en aggregering produktionen
        # aldrig kör — samma klass av fel som AGENT_RUN_TYPES finns för.
        weeks = max(1, min(weeks, 52))

        nu = datetime.now(timezone.utc)
        start_denna = (nu - timedelta(days=nu.weekday())).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        veckostarter = [start_denna - timedelta(weeks=i) for i in range(weeks - 1, -1, -1)]

        def vecka_for(iso: str | datetime | None) -> datetime | None:
            if not iso:
                return None
            try:
                # Sändaren (scheduler.py) skriver sent_at som datetime, som Postgres.
                stämpel = iso if isinstance(iso, datetime) else datetime.fromisoformat(iso)
            except ValueError:
                return None
            if stämpel.tzinfo is None:
                stämpel = stämpel.replace(tzinfo=timezone.utc)
            return (stämpel - timedelta(days=stämpel.weekday())).replace(
                hour=0, minute=0, second=0, microsecond=0
            )

        meddelanden = self.outreach_messages.get(tenant_id, [])
        körningar = self.agent_runs.get(tenant_id, [])
        ärenden = [t for t in self.tickets.values() if t["tenant_id"] == tenant_id]

        rader = []
        for start in veckostarter:
            i_veckan = lambda rows, nyckel: [  # noqa: E731
                r for r in rows if vecka_for(r.get(nyckel)) == start
            ]
            skickade = i_veckan(meddelanden, "sent_at")
            veckans_körningar = [
                r for r in i_veckan(körningar, "created_at") if not r.get("is_test")
            ]
            veckans_ärenden = i_veckan(ärenden, "created_at")

            rader.append(
                {
                    "week": f"v{start.isocalendar().week}",
                    "start": start.isoformat(),
                    "sent": sum(1 for m in skickade if m["direction"] == "outbound"),
                    "replies": sum(1 for m in skickade if m["direction"] == "inbound"),
                    "leads_runs": sum(
                        1 for r in veckans_körningar if r["agent_type"].startswith("leads")
                    ),
                    "support_runs": sum(
                        1 for r in veckans_körningar if r["agent_type"] == "support"
                    ),
                    "tickets": len(veckans_ärenden),
                    "escalated": sum(1 for t in veckans_ärenden if t["status"] == "escalated"),
                    "resolved": sum(
                        1 for t in veckans_ärenden if t["status"] in ("resolved", "closed")
                    ),
                    "new_leads": len(
                        [p for p in i_veckan(self.prospects.get(tenant_id, []), "created_at")
                         if p.get("origin") not in ("example", "test", "ring")]
                    ),
                }
            )

        return {"weeks": rader, "coverage": ANALYTICS_COVERAGE}

    async def list_skill_files(self, *, manifest_hash: str) -> list[dict[str, Any]]:
        return list(self.skill_files.get(manifest_hash, []))

    async def publish_skill_files(
        self, *, manifest_hash: str, rows: list[dict[str, Any]], published_by: str = ""
    ) -> int:
        existing = self.skill_files.setdefault(manifest_hash, [])
        seen = {(r["namespace"], r["relative_path"]) for r in existing}
        added = 0
        for row in rows:
            key = (row["namespace"], row["relative_path"])
            if key in seen:
                continue  # samma idempotens som unique-villkoret i migration 016
            existing.append({**row, "published_by": published_by})
            seen.add(key)
            added += 1
        return added

    async def webbpool_hamta(self, domaner: list[str]) -> dict[str, dict[str, Any]]:
        return {d: dict(self.webbpool[d]) for d in domaner if d in self.webbpool}

    async def webbpool_spara(self, rad: dict[str, Any]) -> None:
        gammal = self.webbpool.get(rad["doman"], {"created_at": _now()})
        ny = {k: v for k, v in rad.items() if v is not None}
        self.webbpool[rad["doman"]] = {**gammal, **ny, "sedd_at": _now()}

    async def webbpool_ofordelade(
        self, mottagare: str, *, lan: list[str], nivaer: list[str], limit: int = 200
    ) -> list[dict[str, Any]]:
        rader = [
            dict(r) for d, r in self.webbpool.items()
            if r.get("lan") in lan and r.get("webbniva") in nivaer and (d, mottagare) not in self.webbpool_fordelad
        ]
        return sorted(rader, key=lambda r: str(r.get("bedomd_at") or ""))[:limit]

    async def webbpool_markera_fordelad(self, mottagare: str, domaner: list[str], list_id: str | None) -> None:
        self.webbpool_fordelad |= {(d, mottagare) for d in domaner}

    async def get_segment_ab_aggregate(self) -> list[dict[str, Any]]:
        from ..leads.segment_aggregate import AbResultRow, compute_segment_aggregate

        rows = [
            AbResultRow(
                tenant_id=r["tenant_id"],
                segment=r["segment"],
                lever=r["lever"],
                sent=r["sent"],
                replies=r["replies"],
                positive=r["positive"],
            )
            for r in self.ab_results
        ]
        aggregated = compute_segment_aggregate(rows)
        return [
            {
                "segment": a.segment,
                "lever": a.lever,
                "tenant_count": a.tenant_count,
                "sent": a.sent,
                "replies": a.replies,
                "positive": a.positive,
            }
            for a in aggregated
        ]

    async def get_agent_taxonomy(self, tenant_id: str) -> tuple[str, ...]:
        # A4: taxonomy_overrides finns för test/simuleringsläge. Postgres-läget
        # läser den riktiga agent_configs-tabellen (se PostgresStorage).
        from ..config import CATEGORIES

        override = self.taxonomy_overrides.get(tenant_id)
        return tuple(override) if override else CATEGORIES

    async def log_metric(
        self, tenant_id: str, *, ticket_id: str | None, metric_name: str, value: float | None
    ) -> None:
        self.metrics.append(
            {"tenant_id": tenant_id, "ticket_id": ticket_id, "metric_name": metric_name,
             "value": value, "created_at": _now()}
        )

    # -- Email-pipeline -------------------------------------------------------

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
        dedupe_key = (tenant_id, provider_message_id)
        if dedupe_key in self.email_dedupe:
            return None
        self.email_dedupe.add(dedupe_key)
        email = {
            "id": str(uuid.uuid4()),
            "tenant_id": tenant_id,
            "provider": provider,
            "provider_message_id": provider_message_id,
            "from_email": from_email,
            "from_name": from_name,
            "subject": subject,
            "body_text": body_text,
            "received_at": received_at or _now(),
            "status": "new",
            "ticket_id": None,
            "is_test": is_test,
            "automatutskick": automatutskick,
            "mailbox_id": mailbox_id,
            "last_i_brevladan": bool(last_i_brevladan),
            "besvarat_i_brevladan": bool(besvarat_i_brevladan),
            "autentisering": autentisering,
            "fran_styrkt": fran_styrkt,
            "hanterad_at": None,
            "created_at": _now(),
            "updated_at": _now(),
        }
        self.emails[email["id"]] = email
        return email

    async def delete_emails_by_provider(self, tenant_id: str, provider: str) -> int:
        """Se Storage.delete_emails_by_provider.

        Dedupe-nyckeln tas bort med mailet. Utan det hade samma
        provider_message_id räknats som dublett i all framtid, och ett nytt
        urval testmail hade tyst blivit noll mail.
        """
        träffar = [
            email
            for email in self.emails.values()
            if email["tenant_id"] == tenant_id and email["provider"] == provider
        ]
        for email in träffar:
            self.emails.pop(email["id"], None)
            self.email_dedupe.discard((tenant_id, email["provider_message_id"]))
            self.classifications.pop(email["id"], None)
            draft_id = self.drafts_by_email.pop(email["id"], None)
            if draft_id:
                self.drafts.pop(draft_id, None)
        return len(träffar)

    async def delete_mock_emails(self, tenant_id: str, *, category: str | None = None) -> int:
        """Se Storage.delete_mock_emails."""
        träffar = [
            email
            for email in self.emails.values()
            if email["tenant_id"] == tenant_id
            and email["provider"] == "mock"
            and (
                category is None
                or (self.classifications.get(email["id"]) or {}).get("category") == category
            )
        ]
        for email in träffar:
            self.emails.pop(email["id"], None)
            self.email_dedupe.discard((tenant_id, email["provider_message_id"]))
            self.classifications.pop(email["id"], None)
            draft_id = self.drafts_by_email.pop(email["id"], None)
            if draft_id:
                self.drafts.pop(draft_id, None)
        return len(träffar)

    def _email_summary(self, email: dict[str, Any]) -> dict[str, Any]:
        classification = self.classifications.get(email["id"])
        draft_id = self.drafts_by_email.get(email["id"])
        draft = self.drafts.get(draft_id) if draft_id else None
        return {
            **email,
            "classification": classification,
            "draft": draft,
            "attachment_count": len(self.attachments.get(email["id"], [])),
            "has_image": any(a["is_image"] for a in self.attachments.get(email["id"], [])),
        }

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
        rows = [e for e in self.emails.values() if e["tenant_id"] == tenant_id]
        rows.sort(key=lambda e: e["received_at"], reverse=True)
        result = []
        needle = (search or "").lower()
        for email in rows:
            if is_test is not None and bool(email.get("is_test")) != is_test:
                continue
            summary = self._email_summary(email)
            if status and summary["status"] != status:
                continue
            # Samma som postgres: utan statusfilter syns inte larmen (078),
            # och utan klassfilter inte leads eller dolda (084).
            if not status and not inkludera_larm and summary["status"] == "att_hantera":
                continue
            if klass is not None and summary.get("klass") != klass:
                continue
            if klass is None and not status and not inkludera_larm and summary["status"] in ("lead", "ej_relaterat"):
                continue
            if category and (
                not summary["classification"]
                or summary["classification"]["category"] != category
            ):
                continue
            if needle and needle not in (
                email["subject"] + " " + email["body_text"] + " " + email["from_email"]
                + " " + (email["from_name"] or "")
            ).lower():
                continue
            result.append(summary)
            if len(result) >= limit:
                break
        return result

    async def get_email(self, tenant_id: str, email_id: str) -> dict[str, Any] | None:
        email = self.emails.get(email_id)
        if not email or email["tenant_id"] != tenant_id:
            return None
        summary = self._email_summary(email)
        summary["attachments"] = self.attachments.get(email_id, [])
        summary["decisions"] = await self.list_decisions(tenant_id, email_id)
        return summary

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
        email = self.emails.get(email_id)
        if not email or email["tenant_id"] != tenant_id:
            return None
        if status:
            email["status"] = status
        if klass is not None:
            if klass not in ("support", "lead", "ej_relaterat", "kontomejl"):
                raise ValueError(f"klass={klass!r} bryter mot ss_emails-checken (084, 177).")
            email["klass"] = klass
        if klass_kalla is not None:
            email["klass_kalla"] = klass_kalla
        if ticket_id:
            email["ticket_id"] = ticket_id
        if is_test is not None:
            email["is_test"] = is_test
        if hanterad is not None:
            # Speglar SQL:en: True stämplar bara en ostämplad rad, False nollar.
            if hanterad:
                email["hanterad_at"] = email.get("hanterad_at") or _now()
            else:
                email["hanterad_at"] = None
        email["updated_at"] = _now()
        return email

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
        attachment = {
            "id": str(uuid.uuid4()),
            "tenant_id": tenant_id,
            "email_id": email_id,
            "filename": filename,
            "content_type": content_type,
            "size_bytes": size_bytes,
            "data_url": data_url,
            "is_image": is_image,
            "created_at": _now(),
        }
        self.attachments.setdefault(email_id, []).append(attachment)
        return attachment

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
        classification = {
            "id": str(uuid.uuid4()),
            "tenant_id": tenant_id,
            "email_id": email_id,
            "category": category,
            "priority": priority,
            "sentiment": sentiment,
            "confidence": confidence,
            "escalate": escalate,
            "escalation_reason": escalation_reason,
            "reasoning": reasoning,
            "kb_sources": kb_sources,
            "model": model,
            "offertforfragan": offertforfragan,
            "utbildningsintresse": utbildningsintresse,
            "created_at": _now(),
        }
        self.classifications[email_id] = classification
        return classification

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
        draft = {
            "id": str(uuid.uuid4()),
            "tenant_id": tenant_id,
            "email_id": email_id,
            "ticket_id": ticket_id,
            "content": content,
            "status": status,
            "auto": auto,
            "confidence": confidence,
            "created_at": _now(),
            "updated_at": _now(),
        }
        self.drafts[draft["id"]] = draft
        self.drafts_by_email[email_id] = draft["id"]
        return draft

    async def get_draft(self, tenant_id: str, draft_id: str) -> dict[str, Any] | None:
        draft = self.drafts.get(draft_id)
        if draft and draft["tenant_id"] == tenant_id:
            return draft
        return None

    async def update_draft(
        self,
        tenant_id: str,
        draft_id: str,
        *,
        status: str | None = None,
        content: str | None = None,
    ) -> dict[str, Any] | None:
        draft = self.drafts.get(draft_id)
        if not draft or draft["tenant_id"] != tenant_id:
            return None
        if status:
            draft["status"] = status
        if content is not None:
            draft["content"] = content
        draft["updated_at"] = _now()
        return draft

    async def add_review(
        self,
        tenant_id: str,
        *,
        draft_id: str,
        action: str,
        edited_content: str | None = None,
        note: str | None = None,
    ) -> dict[str, Any]:
        review = {
            "id": str(uuid.uuid4()),
            "tenant_id": tenant_id,
            "draft_id": draft_id,
            "action": action,
            "edited_content": edited_content,
            "note": note,
            "created_at": _now(),
        }
        self.reviews.append(review)
        return review

    async def get_category_rules(self, tenant_id: str) -> dict[str, str]:
        from ..config import DEFAULT_CATEGORY_RULES

        rules = dict(DEFAULT_CATEGORY_RULES)
        for (rule_tenant, category), mode in self.category_rules.items():
            if rule_tenant == tenant_id:
                rules[category] = mode
        return rules

    async def set_category_rule(self, tenant_id: str, category: str, mode: str) -> None:
        self.category_rules[(tenant_id, category)] = mode

    async def log_decision(
        self, tenant_id: str, *, email_id: str | None, event: str, detail: dict[str, Any]
    ) -> None:
        self.decisions.append(
            {
                "id": str(uuid.uuid4()),
                "tenant_id": tenant_id,
                "email_id": email_id,
                "event": event,
                "detail": detail,
                "created_at": _now(),
            }
        )

    async def list_decisions(
        self, tenant_id: str, email_id: str
    ) -> list[dict[str, Any]]:
        return [
            d for d in self.decisions
            if d["tenant_id"] == tenant_id and d["email_id"] == email_id
        ]

    @staticmethod
    def _beslutstid(d: dict[str, Any]) -> datetime:
        t = d["created_at"]
        t = t if isinstance(t, datetime) else datetime.fromisoformat(str(t))
        return t if t.tzinfo else t.replace(tzinfo=timezone.utc)

    async def senaste_beslut(self, tenant_id: str, event: str) -> datetime | None:
        tider = [self._beslutstid(d) for d in self.decisions if d["tenant_id"] == tenant_id and d["event"] == event]
        return max(tider) if tider else None

    async def boka_beslut(
        self, tenant_id: str, *, event: str, sedan: datetime, detail: dict[str, Any]
    ) -> bool:
        if any(
            d["tenant_id"] == tenant_id and d["event"] == event and self._beslutstid(d) >= sedan
            for d in self.decisions
        ):
            return False
        await self.log_decision(tenant_id, email_id=None, event=event, detail=detail)
        return True

    async def antal_oppna_kontomejl(self, tenant_id: str) -> int:
        kontomejl = {
            d["email_id"] for d in self.decisions
            if d["tenant_id"] == tenant_id and d["event"] == "kontomejl" and d["email_id"]
        }
        return sum(
            1 for eid in kontomejl
            if (e := self.emails.get(eid)) and e.get("tenant_id") == tenant_id
            and e.get("status") == "att_hantera" and not e.get("is_test")
        )

    # -- API-nycklar --------------------------------------------------------

    async def validate_api_key(self, raw_key: str) -> dict[str, Any] | None:
        key_hash = hashlib.sha256(raw_key.encode()).hexdigest()
        record = self.api_keys.get(key_hash)
        if record and record["active"]:
            tenant = self.tenants.get(record["tenant_id"])
            if not tenant or not tenant["active"]:
                return None
            record["last_used_at"] = _now()
            # Kundens slug följer med, som i Postgres (`tenant_slug`): testläget
            # (app/testlage.py) avgör en vanlig kund på den utan uppslag.
            return {**record, "tenant_slug": tenant.get("slug")}
        return None

    async def create_api_key(
        self, tenant_id: str, *, tenant_name: str, raw_key: str
    ) -> dict[str, Any]:
        key_hash = hashlib.sha256(raw_key.encode()).hexdigest()
        record = {
            "id": str(uuid.uuid4()),
            "tenant_id": tenant_id,
            "tenant_name": tenant_name,
            "key_prefix": raw_key[:12],
            "active": True,
            "created_at": _now(),
            "last_used_at": None,
        }
        self.api_keys[key_hash] = record
        return record

    @_omfangsfilter("thread_id")
    async def list_skickade(self, tenant_id: str, *, limit: int = 200) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 500))
        trådar = self.outreach_threads.get(tenant_id, {})
        prospekt = {p["id"]: p for p in self.prospects.get(tenant_id, [])}
        rader = []
        for m in self.outreach_messages.get(tenant_id, []):
            if m["direction"] != "outbound" or not m.get("sent_at"):
                continue
            tråd = trådar.get(m["thread_id"]) or {}
            p = prospekt.get(tråd.get("prospect_id")) or {}
            rader.append(
                {
                    "id": m["id"],
                    "subject": m.get("subject"),
                    "body": m["body"],
                    "sent_at": m["sent_at"],
                    "thread_id": m["thread_id"],
                    "last_inbound_at": tråd.get("last_inbound_at"),
                    "prospect_id": p.get("id"),
                    "company_name": p.get("company_name"),
                    "contact_name": p.get("contact_name"),
                    "prospect_email": p.get("contact_email"),
                    "status": p.get("status"),
                }
            )
        rader.sort(key=lambda r: str(r["sent_at"]), reverse=True)
        return rader[:limit]

    async def antal_skickade(self, tenant_id: str, *, sedan: Any) -> dict[str, int]:
        def tid(v: Any) -> datetime | None:
            if v is None:
                return None
            t = v if isinstance(v, datetime) else datetime.fromisoformat(str(v))
            return t if t.tzinfo else t.replace(tzinfo=timezone.utc)

        grans = tid(sedan)
        trådar = self.outreach_threads.get(tenant_id, {})
        skickat = svarat = 0
        for m in self.outreach_messages.get(tenant_id, []):
            ut = tid(m.get("sent_at")) if m["direction"] == "outbound" else None
            if ut is None or (grans is not None and ut < grans):
                continue
            skickat += 1
            inn = tid((trådar.get(m["thread_id"]) or {}).get("last_inbound_at"))
            if inn is not None and inn >= ut:
                svarat += 1
        return {"skickat": skickat, "svarat": svarat}

    @_omfangsfilter("thread_id")
    async def list_konversationer(self, tenant_id: str, thread_ids: list[str]) -> list[dict[str, Any]]:
        trådar = set(thread_ids)

        def tid(m: dict[str, Any]) -> datetime:
            # sent_at är ISO-text (_now) eller datetime (mark_outreach_message_sent
            # i testerna); str() på en datetime sorterar fel mot ISO-texten.
            t = m["sent_at"] if isinstance(m["sent_at"], datetime) else datetime.fromisoformat(str(m["sent_at"]))
            return t if t.tzinfo else t.replace(tzinfo=timezone.utc)

        rader = [
            {k: m.get(k) for k in ("id", "thread_id", "direction", "subject", "body", "sent_at")}
            for m in self.outreach_messages.get(tenant_id, [])
            if m["thread_id"] in trådar and m.get("sent_at") and not m.get("kasserad_at")
        ]
        rader.sort(key=lambda r: (r["thread_id"], tid(r)))
        return rader

    @_omfangsfilter("thread_id")
    async def list_replies(self, tenant_id: str, *, limit: int = 50) -> list[dict[str, Any]]:
        # Speglar SQL-varianten: inbound över alla trådar, senast först, med
        # prospektets namn hopslaget. En avvikelse här hade gett en grön svit
        # mot en aggregering produktionen aldrig kör.
        limit = max(1, min(limit, 200))

        trådar = self.outreach_threads.get(tenant_id, {})
        prospekt = {p["id"]: p for p in self.prospects.get(tenant_id, [])}

        svar = []
        for m in self.outreach_messages.get(tenant_id, []):
            if m["direction"] != "inbound":
                continue
            tråd = trådar.get(m["thread_id"]) or {}
            p = prospekt.get(tråd.get("prospect_id")) or {}
            svar.append(
                {
                    "id": m["id"],
                    "body": m["body"],
                    "sent_at": m.get("sent_at"),
                    "thread_id": m["thread_id"],
                    "company_name": p.get("company_name"),
                    "contact_name": p.get("contact_name"),
                    "contact_email": p.get("contact_email"),
                    "status": p.get("status"),
                }
            )

        # `order by sent_at desc nulls last`. Med reverse=True hamnar rader SOM
        # HAR sent_at först (True > False), och inom dem den senaste först.
        svar.sort(key=lambda r: (r["sent_at"] is not None, r["sent_at"] or ""), reverse=True)
        return svar[:limit]

    @_omfangsfilter("thread_id")
    async def list_outreach_messages(
        self, tenant_id: str, thread_id: str
    ) -> list[dict[str, Any]]:
        return [
            m for m in self.outreach_messages.get(tenant_id, []) if m["thread_id"] == thread_id
        ]

    # -- Agentkonfiguration (autonomi + ICP) --------------------------------

    async def alla_agent_settings(self, tenant_ids: list[str], *, agent_type: str) -> dict[str, dict[str, Any]]:
        onskade = {str(t) for t in tenant_ids}
        return {
            str(tid): dict(v) for (tid, typ), v in self.agent_settings.items()
            if typ == agent_type and str(tid) in onskade
        }

    async def get_agent_settings(self, tenant_id: str, *, agent_type: str) -> dict[str, Any]:
        return dict(self.agent_settings.get((tenant_id, agent_type), {}))

    async def set_agent_settings(
        self, tenant_id: str, *, agent_type: str, settings: dict[str, Any]
    ) -> dict[str, Any]:
        # Riktade nycklar (testläget) skrivs aldrig härifrån, samma som Postgres.
        sparat = self.agent_settings.get((tenant_id, agent_type), {})
        nytt = {k: v for k, v in settings.items() if k not in RIKTADE_INSTALLNINGAR}
        nytt.update({k: sparat[k] for k in RIKTADE_INSTALLNINGAR if k in sparat})
        self.agent_settings[(tenant_id, agent_type)] = nytt
        return dict(nytt)

    async def las_agent_installning(self, tenant_id: str, *, agent_type: str, nyckel: str) -> Any:
        varde = self.agent_settings.get((tenant_id, agent_type), {}).get(nyckel)
        return copy.deepcopy(varde)

    async def satt_agent_installning(self, tenant_id: str, *, agent_type: str, nyckel: str, varde: Any) -> None:
        self.agent_settings.setdefault((tenant_id, agent_type), {})[nyckel] = copy.deepcopy(varde)

    # -- Instruktionslagret (migration 049) ---------------------------------

    async def get_global_instructions(self, agent_type: str = "alla") -> dict[str, Any] | None:
        return next(
            (dict(rad) for rad in self.global_instructions if rad["aktiv"] and rad["agent_type"] == agent_type),
            None,
        )

    async def get_global_instruction(self, instruktion_id: str) -> dict[str, Any] | None:
        return next((dict(rad) for rad in self.global_instructions if rad["id"] == instruktion_id), None)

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
        for rad in self.global_instructions:
            if rad["agent_type"] == agent_type:
                rad["aktiv"] = False
        rad = {
            "id": str(uuid.uuid4()),
            "agent_type": agent_type,
            "feedback": feedback,
            "ravtext": ravtext,
            "strukturerad_md": strukturerad_md,
            "kalla": kalla,
            "aktiv": True,
            "uppdaterad_av": uppdaterad_av,
            "created_at": datetime.now(timezone.utc),
        }
        self.global_instructions.insert(0, rad)
        return dict(rad)

    async def list_global_instructions(
        self, *, limit: int = 20, agent_type: str = "alla", med_text: bool = False
    ) -> list[dict[str, Any]]:
        return [
            {
                "id": rad["id"],
                "agent_type": rad["agent_type"],
                "kalla": rad["kalla"],
                "aktiv": rad["aktiv"],
                "uppdaterad_av": rad["uppdaterad_av"],
                "created_at": rad["created_at"],
                "ravtext_tecken": len(rad["ravtext"]),
                "strukturerad_tecken": len(rad["strukturerad_md"]),
                **({"strukturerad_md": rad["strukturerad_md"], "feedback": rad["feedback"]} if med_text else {}),
            }
            for rad in [r for r in self.global_instructions if r["agent_type"] == agent_type][:limit]
        ]

    async def get_agent_config(self, tenant_id: str, *, agent_type: str) -> dict[str, Any]:
        rad = self.agent_instructions.get((tenant_id, agent_type))
        return dict(rad) if rad else {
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
        rad = await self.get_agent_config(tenant_id, agent_type=agent_type)
        rad["instructions_md"] = instructions_md
        rad["instructions_rav"] = instructions_rav
        # None = rör inte tonen, "" = nollställ den. Samma semantik som
        # PostgresStorage — MemoryStorage får aldrig sacka efter protokollet.
        if tone is not None:
            rad["tone"] = tone
        self.agent_instructions[(tenant_id, agent_type)] = rad
        return dict(rad)

    @_omfangsfilter("thread_id")
    async def list_review_queue(self, tenant_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
        # Speglar Postgres-joinen: väntande meddelandets text plus prospektets
        # mottagar- och lägesfält.
        trader = self.outreach_threads.get(tenant_id, {})
        prospekt = {p["id"]: p for p in self.prospects.get(tenant_id, [])}
        svar: list[dict[str, Any]] = []
        for item in self.send_queue.get(tenant_id, []):
            if item["status"] != "awaiting_review":
                continue
            m = await self.get_pending_outreach_message(tenant_id, item["thread_id"]) or {}
            trad = trader.get(item["thread_id"]) or {}
            p = prospekt.get(trad.get("prospect_id"), {})
            svar.append({
                **item,
                "language_state": trad.get("language_state"),
                "last_inbound_at": trad.get("last_inbound_at"),
                "outbound_sent_count": sum(
                    1 for x in self.outreach_messages.get(tenant_id, [])
                    if x.get("thread_id") == item["thread_id"] and x.get("direction") == "outbound" and x.get("sent_at")
                ),
                "subject": m.get("subject"),
                "body": m.get("body"),
                "message_id": m.get("id"),
                "_utkast_at": str(m.get("created_at") or item.get("created_at") or ""),
                "prospect_id": p.get("id"),
                "prospect_email": p.get("contact_email"),
                "company_name": p.get("company_name"),
                "contact_name": p.get("contact_name"),
                "contact_role": p.get("contact_role"),
                "website": p.get("website"),
                "lagesbeskrivning": p.get("lagesbeskrivning"),
                "signaler": p.get("signaler"),
            })
        # Nyaste utkastet först, som Postgres (Sebbe 2026-10-29).
        svar.sort(key=lambda r: r.pop("_utkast_at"), reverse=True)
        return svar[:limit]

    async def osanda_utkast(self, tenant_id: str) -> list[dict[str, Any]]:
        trader = self.outreach_threads.get(tenant_id, {})
        prospekt = {p["id"]: p for p in self.prospects.get(tenant_id, [])}
        sett: set[str] = set()
        svar: list[dict[str, Any]] = []
        for item in self.send_queue.get(tenant_id, []):
            if item["status"] not in ("awaiting_review", "queued"):
                continue
            m = await self.get_pending_outreach_message(tenant_id, item["thread_id"])
            if not m or m["id"] in sett:
                continue
            sett.add(m["id"])
            trad = trader.get(item["thread_id"]) or {}
            skickade = sum(
                1
                for x in self.outreach_messages.get(tenant_id, [])
                if x.get("thread_id") == item["thread_id"] and x.get("direction") == "outbound" and x.get("sent_at")
            )
            svar.append({
                "message_id": m["id"],
                "body": m.get("body"),
                "thread_id": item["thread_id"],
                "language_state": trad.get("language_state"),
                "outbound_sent_count": skickade,
                "ansvarig_anvandare": prospekt.get(trad.get("prospect_id"), {}).get("ansvarig_anvandare"),
                "mottagare": trad.get("svarsadress")
                or prospekt.get(trad.get("prospect_id"), {}).get("contact_email")
                or trad.get("prospect_email"),
                "kontakt_kalla": prospekt.get(trad.get("prospect_id"), {}).get("kontakt_kalla"),
            })
        return svar

    async def skriv_utkasttexter(self, tenant_id: str, texter: list[tuple[str, str]]) -> None:
        nya = dict(texter)
        for message in self.outreach_messages.get(tenant_id, []):
            if message["id"] in nya and message["sent_at"] is None:
                message["body"] = nya[message["id"]]

    # -- Rate limiting ------------------------------------------------------
    #
    # Speglar Postgres-beteendet, inklusive att räknaren INTE är tenant-skopad.
    # MemoryStorage får aldrig sacka efter protokollet — det var precis så
    # agent_runs.agent_type-buggen kunde gömma sig i ett halvår: villkoret
    # fanns bara i Postgres, och testerna körde mot minnet.

    async def count_rate_events(
        self, *, scope_kind: str, scope_id: str, kind: str, since: Any
    ) -> int:
        events = self.rate_events.get((scope_kind, scope_id, kind), [])
        return sum(1 for at in events if at >= since)

    async def record_rate_events(
        self, *, scope_kind: str, scope_id: str, kind: str, count: int
    ) -> None:
        if count <= 0:
            return
        now = datetime.now(timezone.utc)
        self.rate_events.setdefault((scope_kind, scope_id, kind), []).extend([now] * count)

    async def reservera_rate_events(
        self, *, scope_kind: str, scope_id: str, kind: str, count: int, cap: int, since: Any, hela: bool = False
    ) -> int:
        # Ingen await mellan räkningen och bokföringen: ett steg, som
        # transaktionen med lås i Postgres-vägen.
        if count <= 0:
            return 0
        handelser = self.rate_events.setdefault((scope_kind, scope_id, kind), [])
        ledigt = max(0, cap - sum(1 for at in handelser if at >= since))
        antal = count if ledigt >= count else (0 if hela else ledigt)
        handelser.extend([datetime.now(timezone.utc)] * antal)
        return antal

    async def aterlamna_rate_events(
        self, *, scope_kind: str, scope_id: str, kind: str, count: int
    ) -> None:
        handelser = self.rate_events.get((scope_kind, scope_id, kind), [])
        if count > 0 and handelser:
            del handelser[max(0, len(handelser) - count):]

    # -- Admin: cross-tenant-läsning (Fas 6) --------------------------------

    async def list_tenants_with_stats(self) -> list[dict[str, Any]]:
        rows = []
        for tenant in self.tenants.values():
            tid = tenant["id"]
            runs = self.agent_runs.get(tid, [])
            detaljer = self.customer_details.get(tid, {})
            rows.append(
                {
                    **tenant,
                    # Samma coalesce som Postgres-frågan: registrets datum
                    # vinner, annars tenantens skapelsedatum. Avtalet är null
                    # tills någon registrerat ett — null ÄR "inget avtal".
                    "kund_sedan": detaljer.get("kund_sedan")
                    or (
                        tenant["created_at"].date()
                        if isinstance(tenant.get("created_at"), datetime)
                        else tenant.get("created_at")
                    ),
                    "avtal_signerat": detaljer.get("avtal_signerat"),
                    # Speglar Postgres-frågans workspaces.products. Minnet har
                    # inga arbetsytor, så nyckeln finns men är None om inte ett
                    # test satt produkter på tenanten — samma "ingen kopplad
                    # arbetsyta" som SQL:en ger.
                    "active": tenant.get("active", True),
                    # Speglar Postgres t.status (080): etiketten följer spärren
                    # när inget test satt den uttryckligen.
                    "status": tenant.get(
                        "status", "aktiv" if tenant.get("active", True) else "avstangd"
                    ),
                    "products": tenant.get("products"),
                    # Speglar Postgres-frågans workspaces.trial_slut (074).
                    "trial_slut": tenant.get("trial_slut"),
                    "tickets": sum(1 for t in self.tickets.values() if t["tenant_id"] == tid),
                    "escalated": sum(
                        1
                        for t in self.tickets.values()
                        if t["tenant_id"] == tid and t.get("status") == "escalated"
                    ),
                    # Speglar Postgres exakt. Att räkna alla här och filtrera
                    # där hade gett en grön svit mot en vy som visar fel tal i
                    # drift — se doktrinen i storage/base.py.
                    "runs": sum(1 for r in runs if not r.get("is_test")),
                    "test_runs": sum(1 for r in runs if r.get("is_test")),
                    "tokens_in": sum(r.get("tokens_in") or 0 for r in runs),
                    "tokens_out": sum(r.get("tokens_out") or 0 for r in runs),
                    "errors": sum(
                        1
                        for e in self.platform_events
                        if e["tenant_id"] == tid and e["level"] == "error"
                    ),
                    "last_activity": max((r["created_at"] for r in runs), default=None),
                }
            )
        return rows

    async def list_agent_runs_all(
        self,
        *,
        tenant_id: str | None = None,
        agent_type: str | None = None,
        limit: int = 50,
        prospect_id: str | None = None,
        sammandrag: bool = False,
    ) -> list[dict[str, Any]]:
        runs = [
            run
            for tid, tenant_runs in self.agent_runs.items()
            if tenant_id is None or tid == tenant_id
            for run in tenant_runs
        ]
        if agent_type:
            runs = [r for r in runs if r["agent_type"] == agent_type]
        if prospect_id:
            runs = [r for r in runs if str(r.get("prospect_id") or "") == str(prospect_id)]
        runs.sort(key=lambda r: r["created_at"], reverse=True)
        if sammandrag:
            # Samma form som Postgres-grenen: de tunga fälten utelämnas.
            return [
                {
                    **{k: v for k, v in run.items() if k not in ("input", "output", "step_log", "grounding", "skills_used")},
                    "bokforingschatt": "bokforing-chatt" in json.dumps(run.get("step_log") or "", default=str),
                }
                for run in runs[:limit]
            ]
        return runs[:limit]

    async def get_agent_run(self, run_id: str) -> dict[str, Any] | None:
        for tenant_runs in self.agent_runs.values():
            for run in tenant_runs:
                if run["id"] == run_id:
                    return run
        return None

    async def list_platform_events(
        self,
        *,
        level: str | None = None,
        tenant_id: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        events = list(self.platform_events)
        if level:
            events = [e for e in events if e["level"] == level]
        if tenant_id:
            events = [e for e in events if e["tenant_id"] == tenant_id]
        events.sort(key=lambda e: e["created_at"], reverse=True)
        return events[:limit]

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
        self.platform_events.append(
            {
                "id": str(uuid.uuid4()),
                "tenant_id": tenant_id,
                "level": level,
                "source": source,
                "message": message,
                "detail": detail or {},
                "run_id": run_id,
                "created_at": _now(),
            }
        )

    # -- Supportåtkomsten (migration 201) -----------------------------------

    async def supportatkomst(self, tenant_id: str) -> dict[str, Any] | None:
        rad = self.supportatkomster.get(tenant_id)
        return dict(rad) if rad else None

    async def satt_supportatkomst(
        self, tenant_id: str, *, tillaten_till: datetime | None, satt_av: str = "kund"
    ) -> dict[str, Any]:
        rad = {"tillaten_till": tillaten_till, "satt_av": satt_av, "updated_at": _now()}
        self.supportatkomster[tenant_id] = rad
        return dict(rad)

    async def kundens_atkomstlogg(self, tenant_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
        # Samma regler som databasfunktionerna (201, 216): åtgärden ur kanal och
        # metod, aktören utan id. Minneslagret känner inga plattformsadmins,
        # så en rad med admin-id räknas som en person hos Snajp. Granskarens
        # besök (216) står som en rad per ärende, den senaste.
        ut = []
        sedda: set[str] = set()
        for rad in reversed(self.adminlogg):
            if rad.get("tenant_id") != tenant_id:
                continue
            if rad["kanal"] == "granskare":
                nyckel = str(rad.get("entity_id") or rad["resurs"])
                if nyckel in sedda:
                    continue
                sedda.add(nyckel)
            metod = (rad.get("metod") or "").upper()
            atgard = (
                "fraga" if rad["kanal"] == "kund"
                else "granska" if rad["kanal"] == "granskare"
                else "oppna" if rad["kanal"] == "kundbesok" and not metod
                else "las" if metod in ("GET", "HEAD", "OPTIONS") else "andra"
            )
            ut.append({
                "nar": rad["created_at"], "kanal": rad["kanal"], "atgard": atgard, "resurs": rad["resurs"],
                "aktor": "kund" if rad["kanal"] == "kund" else "agent" if rad["kanal"] == "granskare"
                else "support" if rad.get("admin_user_id") else "system",
            })
            if len(ut) >= max(1, min(limit, 500)):
                break
        return ut

    # -- Åtkomstloggen (migration 123) --------------------------------------
    #
    # Samma fält som funktionen skriver; gallringen och kontrollen mot
    # platform_admins prövas mot Postgres (tests/db/test_adminlogg.py).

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
        if kanal not in ("master", "kundbesok", "kund", "granskare"):
            raise ValueError(f"okänd kanal {kanal!r}")
        self.adminlogg.append(
            {
                "kanal": kanal,
                "admin_user_id": admin_user_id,
                "tenant_id": tenant_id,
                "metod": metod,
                "resurs": resurs,
                "entity_id": entity_id,
                "request_id": request_id,
                "created_at": _now(),
            }
        )

    async def ar_plattformsadmin(self, user_id: str) -> bool:
        return str(user_id) in self.plattformsadmins

    # -- Gallring (migration 119) -------------------------------------------
    #
    # Minneslagret gallrar inte: gallringen ÄR databasfunktionen gallra_alla,
    # och en efterbildning här hade testat en annan implementation än den som
    # raderar i drift. Den riktiga prövas mot Postgres i tests/db/test_gallring.py.

    async def gallra_dygnet(self, *, tak: int) -> dict[str, Any]:
        return {"status": "ingen_databas"}

    async def list_gallringslogg(
        self, *, tenant_id: str | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        return []

    async def list_gallringspolicyer(self) -> list[dict[str, Any]]:
        return []

    async def list_gallringskorningar(self, *, limit: int = 14) -> list[dict[str, Any]]:
        return []

    # -- Kundregister (migration 053) ---------------------------------------
    #
    # Samma normalisering som Postgres-sidan, via normalisera_kunddata i
    # base.py. En lagring som tar emot mer än den andra är hur
    # agent_type-buggen levde ett halvår med grön svit.

    async def get_customer_details(self, tenant_id: str) -> dict[str, Any] | None:
        rad = self.customer_details.get(tenant_id)
        return dict(rad) if rad else None

    async def upsert_customer_details(
        self, tenant_id: str, falt: dict[str, Any]
    ) -> dict[str, Any]:
        andringar = normalisera_kunddata(falt)
        rad = self.customer_details.setdefault(
            tenant_id, {"tenant_id": tenant_id}
        )
        rad.update(andringar)
        if "policy_url" in andringar:
            # Sparad för hand: inte längre sökningens träff (migration 187).
            rad["policy_url_kalla"] = None
        rad["updated_at"] = _now()
        return dict(rad)

    async def fyll_policylank_om_tom(self, tenant_id: str, policy_url: str) -> bool:
        lank = str(policy_url or "").strip()
        if not lank or (await self.get_tenant(tenant_id) or {}).get("policy_url"):
            return False
        rad = self.customer_details.setdefault(tenant_id, {"tenant_id": tenant_id})
        rad.update(policy_url=lank, policy_url_kalla=POLICY_FRAN_WEBBPLATS, updated_at=_now())
        return True

    async def spara_kunduppgifter(
        self,
        tenant_id: str,
        *,
        foretagsnamn: str | None = None,
        orgnr: str | None = None,
        foretagsadress: str | None = None,
        policy_url: str | None = None,
    ) -> dict[str, Any]:
        # Samma validering och samma fält som Postgres-sidan (base._kundnamn,
        # base._kundfalt), och nycklarnas namnkopia följer med.
        namn = _kundnamn(foretagsnamn)
        andringar = _kundfalt(orgnr=orgnr, foretagsadress=foretagsadress, policy_url=policy_url)
        tenant = self.tenants.get(tenant_id)
        if namn is not None and tenant is not None:
            tenant["name"] = namn
            # Kundens eget namn: create_tenant skriver inte över det (187).
            tenant["namn_fran_kund"] = True
            for nyckel in self.api_keys.values():
                if nyckel["tenant_id"] == tenant_id:
                    nyckel["tenant_name"] = namn
        if andringar:
            rad = self.customer_details.setdefault(tenant_id, {"tenant_id": tenant_id})
            rad.update(andringar)
            if "policy_url" in andringar:
                rad["policy_url_kalla"] = None
            rad["updated_at"] = _now()
        return _kunduppgifter(await self.get_tenant(tenant_id))

    async def list_customer_contacts(self, tenant_id: str) -> list[dict[str, Any]]:
        kontakter = [
            dict(k) for k in self.customer_contacts if k["tenant_id"] == tenant_id
        ]
        kontakter.sort(key=lambda k: k["created_at"])
        return kontakter

    async def create_customer_contact(
        self,
        tenant_id: str,
        *,
        namn: str,
        roll: str | None = None,
        mejl: str | None = None,
        telefon: str | None = None,
    ) -> dict[str, Any]:
        kontakt = {
            "id": str(uuid.uuid4()),
            "tenant_id": tenant_id,
            "namn": namn.strip(),
            "roll": (roll or "").strip() or None,
            "mejl": (mejl or "").strip() or None,
            "telefon": (telefon or "").strip() or None,
            "created_at": _now(),
            "updated_at": _now(),
        }
        self.customer_contacts.append(kontakt)
        return dict(kontakt)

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
        for kontakt in self.customer_contacts:
            # Båda villkoren: ett kontakt-id ur en annan kunds lista ska ge
            # None (404), inte en uppdatering över tenant-gränsen.
            if kontakt["id"] == contact_id and kontakt["tenant_id"] == tenant_id:
                if namn is not None and namn.strip():
                    kontakt["namn"] = namn.strip()
                for falt, varde in (("roll", roll), ("mejl", mejl), ("telefon", telefon)):
                    if varde is not None:
                        kontakt[falt] = varde.strip() or None
                kontakt["updated_at"] = _now()
                return dict(kontakt)
        return None

    async def delete_customer_contact(self, tenant_id: str, contact_id: str) -> bool:
        fore = len(self.customer_contacts)
        self.customer_contacts = [
            k
            for k in self.customer_contacts
            if not (k["id"] == contact_id and k["tenant_id"] == tenant_id)
        ]
        return len(self.customer_contacts) < fore

    # -- Bokföring (migration 045) ------------------------------------------
    #
    # Samma validering som Postgres-sidan, inte bara samma signatur. En lagring
    # som TAR EMOT mer än den andra är hur agent_type-buggen kunde leva i ett
    # halvår med grön testsvit — se log_agent_run ovan.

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
        rad = {
            "id": str(uuid.uuid4()),
            "tenant_id": tenant_id,
            "sha256": sha256,
            "filnamn": filnamn,
            "mimetyp": mimetyp,
            "status": status,
            # ISO-sträng, inte date: _row i postgres.py isoformatar allt med
            # .isoformat(), så ett date-objekt här hade gjort minnet och
            # produktionen olika för samma anrop. Se base.bk_datum.
            "datum": _iso(bk_datum(datum)),
            "motpart": motpart,
            "brutto": bk_belopp(brutto, "brutto"),
            "momssats": bk_belopp(momssats, "momssats"),
            "riktning": riktning,
            "kategori": kategori,
            "betalstatus": betalstatus,
            "anmarkning": anmarkning,
            "kalla": kalla,
            "mejl_id": mejl_id,
            "mejl_amne": mejl_amne,
            "mejl_avsandare": mejl_avsandare,
            "valuta": valuta,
            "belopp_original": belopp_original,
            # Rundtur genom JSON: Postgres lagrar jsonb, och en dict med
            # Decimal i hade sett rätt ut här men fallit vid första riktiga
            # skrivningen.
            "granskning": None if granskning is None else json.loads(json.dumps(granskning)),
            "granskningsstatus": granskningsstatus,
            "created_at": _now(),
        }
        self.bk_underlag.setdefault(tenant_id, []).append(rad)
        return dict(rad)

    async def markera_kvittomejl_last(
        self, tenant_id: str, fingeravtryck: str, *, klass: str
    ) -> None:
        self.kvittomejl_lasta.setdefault(tenant_id, {}).setdefault(fingeravtryck, klass)

    async def ar_kvittomejl_last(self, tenant_id: str, fingeravtryck: str) -> bool:
        return fingeravtryck in self.kvittomejl_lasta.get(tenant_id, {})

    async def get_bk_underlag(self, tenant_id: str, underlag_id: str) -> dict[str, Any] | None:
        for rad in self.bk_underlag.get(tenant_id, []):
            if rad["id"] == underlag_id:
                return dict(rad)
        return None

    async def get_bk_underlag_by_sha256(
        self, tenant_id: str, sha256: str
    ) -> dict[str, Any] | None:
        # Listan är append-ordnad, så första träffen ÄR den äldsta — samma
        # rad Postgres-sidan väljer med `order by created_at`.
        for rad in self.bk_underlag.get(tenant_id, []):
            if rad["sha256"] == sha256:
                return dict(rad)
        return None

    async def list_bk_underlag(
        self,
        tenant_id: str,
        *,
        fran: date | None = None,
        till: date | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        träffar = []
        for rad in self.bk_underlag.get(tenant_id, []):
            datum = rad.get("datum")
            # Ett underlag UTAN datum tas med: det är just ett sådant grinden
            # fällt, och en granskningskö som gömmer dem är ingen kö.
            #
            # Jämförelsen sker på ISO-strängar. Det är korrekt och inte en
            # genväg: ÅÅÅÅ-MM-DD sorterar lexikografiskt i samma ordning som
            # kronologiskt, vilket är hela skälet till att formatet ser ut så.
            if datum is not None:
                if fran and datum < _iso(bk_datum(fran)):
                    continue
                if till and datum > _iso(bk_datum(till)):
                    continue
            träffar.append(dict(rad))
        träffar.sort(key=lambda r: (r["datum"] is None, r["datum"] or "", r["created_at"]))
        return träffar[:limit]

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
        for rad in self.bk_underlag.get(tenant_id, []):
            if rad["id"] != underlag_id:
                continue
            for nyckel, värde in (
                ("status", status),
                ("datum", _iso(bk_datum(datum))),
                ("motpart", motpart),
                ("brutto", bk_belopp(brutto, "brutto")),
                ("momssats", bk_belopp(momssats, "momssats")),
                ("riktning", riktning),
                ("kategori", kategori),
                ("betalstatus", betalstatus),
                ("anmarkning", anmarkning),
            ):
                if värde is not None:
                    rad[nyckel] = värde
            return dict(rad)
        return None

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
        if nummer is None:
            # Nästa lediga i serien — högsta befintliga plus ett, inte
            # listlängden plus ett: ett explicit satt nummer (SIE-import)
            # skulle annars kollidera med nästa automatiska.
            befintliga = [
                int(p["nummer"])
                for p in self.bk_verifikat.get(tenant_id, [])
                if p["serie"] == serie and str(p["nummer"]).isdigit()
            ]
            nummer = str(max(befintliga, default=0) + 1)
        post = {
            "id": str(uuid.uuid4()),
            "tenant_id": tenant_id,
            "underlag_id": underlag_id,
            "serie": serie,
            "nummer": nummer,
            "datum": _iso(bk_datum(datum)),
            "text": text,
            "rader": [
                {
                    "konto": str(r["konto"]),
                    "debet": bk_belopp(r.get("debet"), "debet") or Decimal(0),
                    "kredit": bk_belopp(r.get("kredit"), "kredit") or Decimal(0),
                    "text": r.get("text", ""),
                }
                for r in rader
            ],
            "created_at": _now(),
        }
        self.bk_verifikat.setdefault(tenant_id, []).append(post)
        return dict(post)

    async def list_bk_verifikat(
        self,
        tenant_id: str,
        *,
        fran: date | None = None,
        till: date | None = None,
    ) -> list[dict[str, Any]]:
        träffar = []
        for post in self.bk_verifikat.get(tenant_id, []):
            if fran and post["datum"] < _iso(bk_datum(fran)):
                continue
            if till and post["datum"] > _iso(bk_datum(till)):
                continue
            träffar.append(dict(post))
        träffar.sort(key=lambda p: (p["datum"], p["nummer"]))
        return träffar

    async def rensa_bk_period(
        self,
        tenant_id: str,
        *,
        fran: date | None = None,
        till: date | None = None,
    ) -> int:
        # Urvalet läses ur `list_bk_underlag` i stället för att skrivas om här.
        # En andra filtrering som ser likadan ut hade glidit isär från listans
        # första gången någon rörde datumlogiken — och då raderar knappen ett
        # annat urval än det vyn visade. `limit` sätts högt av samma skäl:
        # listan visar 200 åt gången, medan rensningen gäller hela perioden.
        att_radera = await self.list_bk_underlag(
            tenant_id, fran=fran, till=till, limit=1_000_000
        )
        ider = {rad["id"] for rad in att_radera}
        if not ider:
            return 0

        self.bk_underlag[tenant_id] = [
            rad for rad in self.bk_underlag.get(tenant_id, []) if rad["id"] not in ider
        ]
        # Postgres gör det här med `on delete cascade`. Minnet har ingen
        # främmande nyckel, så kaskaden skrivs för hand — utan den blir
        # verifikaten kvar, och perioden fortsätter räknas ur poster vars
        # underlag inte längre finns.
        self.bk_verifikat[tenant_id] = [
            post
            for post in self.bk_verifikat.get(tenant_id, [])
            if post["underlag_id"] not in ider
        ]
        return len(ider)

    async def close(self) -> None:
        return None

    # -- Hjälprutan: plattformsärenden och förslag ur chatten (migration 156, 157)
    #
    # Lagren skapas vid första användningen i stället för i __init__, så att
    # sektionen står samlad här. Tabellerna saknar tenant_id i Postgres; här
    # ligger de därför utanför varje tenants nyckel, precis som där.

    def _plattformsarenden(self) -> dict[str, dict[str, Any]]:
        return self.__dict__.setdefault("plattformsarenden_lager", {})

    def _plattformsarende_ut(self, rad: dict[str, Any]) -> dict[str, Any]:
        # Bilden lämnar aldrig lagringen i listor och uppslag, som i Postgres:
        # den kan väga flera MB. `har_bild` räcker; adminen hämtar bilden för
        # ett ärende i taget genom `hamta_plattformsarende_bild`.
        ut = {k: v for k, v in rad.items() if k not in ("_ordning", "bild")}
        ut["har_bild"] = rad.get("bild") is not None
        ut["handelser"] = [dict(h) for h in rad["handelser"]]
        return ut

    async def skapa_plattformsarende(
        self, falt: dict[str, Any], *, aktor: str = "kund", synlig_for_kund: bool = True,
        ingang: str | None = None,
    ) -> dict[str, Any]:
        from .base import nytt_arendenummer, plattformsarendets_ingang

        # Ingången prövas först (migration 221): en som inte stämmer sparar ingenting.
        ingang = plattformsarendets_ingang(aktor, ingang)
        lager = self._plattformsarenden()
        tagna = {rad["nummer"] for rad in lager.values()}
        nummer = nytt_arendenummer()
        for _ in range(20):
            if nummer not in tagna:
                break
            nummer = nytt_arendenummer()
        else:  # samma utfall som Postgres efter sina försök
            raise RuntimeError("Inget ledigt ärendenummer.")
        nu = _now()
        arende_id = str(uuid.uuid4())
        rad = {
            "id": arende_id,
            "nummer": nummer,
            "status": "mottagen",
            "rapportor_user_id": str(falt["rapportor_user_id"]),
            "rapportor_namn": falt.get("rapportor_namn"),
            "kund_workspace_id": str(falt["kund_workspace_id"]),
            "kund_tenant_slug": falt["kund_tenant_slug"],
            "vy": falt["vy"],
            "roll": falt["roll"],
            "besok_av_admin": bool(falt.get("besok_av_admin")),
            "sida": falt["sida"],
            "gjorde": falt["gjorde"],
            "hande": falt["hande"],
            "vantade": falt.get("vantade") or "",
            "bild": falt.get("bild"),
            "testversion_url": None,
            # Lägesbilden (migration 180): ett objekt med bara uppräkningar, eller None.
            "lage": dict(falt["lage"]) if falt.get("lage") else None,
            # Källan (migration 183): bara kundens egna ärenden tas av dirigenten.
            "kalla": "kund" if aktor == "kund" else "system",
            # Ingången (migration 221, uppgift 4.6): hjälpruta, mejl, chatt eller system.
            "ingang": ingang,
            "created_at": nu,
            "updated_at": nu,
            "_ordning": len(lager),
            "handelser": [{
                "id": str(uuid.uuid4()), "arende_id": arende_id, "tid": nu, "typ": "skapad",
                "status": "mottagen", "meddelande": None, "synlig_for_kund": bool(synlig_for_kund), "aktor": aktor,
            }],
        }
        lager[arende_id] = rad
        return self._plattformsarende_ut(rad)

    async def hitta_oppet_plattformsarende(
        self, *, rapportor_user_id: str, kund_workspace_id: str, kund_tenant_slug: str, gjorde: str
    ) -> dict[str, Any] | None:
        rader = [
            rad for rad in self._plattformsarenden().values()
            if rad["rapportor_user_id"] == str(rapportor_user_id) and rad["status"] != "stangd"
            and rad["kund_workspace_id"] == str(kund_workspace_id) and rad["kund_tenant_slug"] == kund_tenant_slug
            and rad["gjorde"] == gjorde
        ]
        if not rader:
            return None
        rad = max(rader, key=lambda r: (r["created_at"], r["_ordning"]))
        return {"id": rad["id"], "nummer": rad["nummer"], "status": rad["status"]}

    async def hamta_plattformsarende(self, arende_id: str) -> dict[str, Any] | None:
        rad = self._plattformsarenden().get(str(arende_id))
        return self._plattformsarende_ut(rad) if rad else None

    async def hamta_plattformsarende_bild(self, arende_id: str) -> str | None:
        rad = self._plattformsarenden().get(str(arende_id))
        return rad.get("bild") if rad else None

    async def rakna_upp_stopp(self, arende_id: str, *, dag: str) -> dict[str, Any] | None:
        # Ingen await mellan läsningen och skrivningen: atomiskt i en händelseloop,
        # som den enda update-satsen i Postgres.
        rad = self._plattformsarenden().get(str(arende_id))
        if rad is None or rad["status"] == "stangd":
            return None
        fore = dict(rad.get("lage") or {})
        samma = fore.get("stopp_senast") == dag
        rad["lage"] = {
            "stopp_antal": int(fore.get("stopp_antal") or 0) + 1,
            "stopp_dygn": int(fore.get("stopp_dygn") or 0) + (0 if samma else 1),
            "stopp_idag": (int(fore.get("stopp_idag") or 0) + 1) if samma else 1,
            "stopp_forst": fore.get("stopp_forst") or dag,
            "stopp_senast": dag,
        }
        rad["updated_at"] = _now()
        return dict(rad["lage"])

    async def list_plattformsarenden(
        self, *, rapportor_user_id: str | None = None, status: str | None = None, limit: int = 200,
        kalla: str | None = None, oppna: bool = False,
    ) -> list[dict[str, Any]]:
        rader = [
            rad for rad in self._plattformsarenden().values()
            if (rapportor_user_id is None or rad["rapportor_user_id"] == str(rapportor_user_id))
            and (status is None or rad["status"] == status)
            and (kalla is None or rad.get("kalla") == kalla)
            and (not oppna or rad["status"] != "stangd")
        ]
        rader.sort(key=lambda r: (r["created_at"], r["_ordning"]), reverse=True)
        return [self._plattformsarende_ut(r) for r in rader[:limit]]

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
        # Ingen await mellan kontrollen och skrivningen: atomiskt i en
        # händelseloop, som villkoret i Postgres-vägens update.
        rad = self._plattformsarenden().get(str(arende_id))
        if rad is None:
            return None
        if kraver_status is not None and rad["status"] not in kraver_status:
            return None
        if rapportor_user_id is not None and rad["rapportor_user_id"] != str(rapportor_user_id):
            return None
        nu = _now()
        rad["status"] = status
        rad["updated_at"] = nu
        if satt_testversion:
            rad["testversion_url"] = testversion_url
        rad["handelser"].append({
            "id": str(uuid.uuid4()), "arende_id": rad["id"], "tid": nu,
            "typ": handelse["typ"], "status": status, "meddelande": handelse.get("meddelande"),
            "synlig_for_kund": bool(handelse.get("synlig_for_kund")), "aktor": handelse["aktor"],
        })
        return self._plattformsarende_ut(rad)

    # -- Den kodande agentens varv (migration 183) -----------------------------

    def _ka_varv(self) -> dict[str, dict[str, Any]]:
        return self.__dict__.setdefault("ka_varv_lager", {})

    async def skapa_ka_varv(
        self, arende_id: str, *, varv: int, slag: str = "rattning", lage: str = "underlag", skugga: bool = False,
        bedomning: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        from .base import kontrollera_ka_varv_falt

        kontrollera_ka_varv_falt({"lage": lage, "bedomning": bedomning})
        if slag not in ("rattning", "aterstallning"):
            raise ValueError(f"Okänt slag för ett varv: {slag!r}")
        if str(arende_id) not in self._plattformsarenden():
            return None
        if any(v["arende_id"] == str(arende_id) and v["varv"] == int(varv) for v in self._ka_varv().values()):
            return None
        nu = _now()
        rad = {
            "id": str(uuid.uuid4()), "arende_id": str(arende_id), "varv": int(varv), "slag": slag, "lage": lage,
            "granskarvarv": 0, "gren": None, "andringsbegaran": None, "version": None, "underlag": None,
            "grind_utslag": None, "granskare_utslag": None, "bilder": [], "forhandsvisning_url": None,
            "kostnad_ore": 0, "eskalering": None, "bas": None, "kodkorning": None, "granskorning": None,
            "andring_sha256": None, "forsok": 0, "main_andringsbegaran": None,
            # Som jsonb i Postgres (uppgift 6.2): en kopia, så att anroparens objekt aldrig rör varvet.
            "bedomning": json.loads(json.dumps(bedomning, default=str)) if bedomning is not None else None,
            "ihopslagen_version": None, "ihopslagen_at": None, "kunskap": None,
            "skugga": skugga is True, "skuggans_utfall": None, "main_kontroll": None, "slutkontroll": None,
            "created_at": nu, "updated_at": nu,
        }
        self._ka_varv()[rad["id"]] = rad
        self._lardom_efter_skrivning(rad)
        return copy.deepcopy(rad)

    async def andra_ka_varv(
        self, varv_id: str, *, falt: dict[str, Any], kraver_lage: tuple[str, ...] | None = None
    ) -> dict[str, Any] | None:
        from .base import BedomningenArLast, kontrollera_ka_varv_falt

        kontrollera_ka_varv_falt(falt)
        rad = self._ka_varv().get(str(varv_id))
        if rad is None or (kraver_lage is not None and rad["lage"] not in kraver_lage):
            return None
        if "bedomning" in falt and rad.get("bedomning") is not None:
            # Den låsta bedömningen (uppgift 6.2), som utlösaren i migration 224: hela skrivningen nekas.
            raise BedomningenArLast("Varvet bär redan agentens första bedömning, och den skrivs aldrig om.")
        rad.update(copy.deepcopy(falt))
        rad["updated_at"] = _now()
        self._lardom_efter_skrivning(rad)
        return copy.deepcopy(rad)

    async def list_ka_varv(self, *, arende_ids: list[str]) -> list[dict[str, Any]]:
        ider = {str(a) for a in arende_ids}
        rader = [copy.deepcopy(v) for v in self._ka_varv().values() if v["arende_id"] in ider]
        return sorted(rader, key=lambda v: (v["arende_id"], v["varv"]))

    async def list_ka_varv_sedan(self, *, sedan: datetime) -> list[dict[str, Any]]:
        from ..ka.tillstand import _tid

        grans = _tid(sedan)
        rader = [copy.deepcopy(v) for v in self._ka_varv().values()
                 if grans is None or (_tid(v["updated_at"]) or grans) >= grans]
        forst = datetime.min.replace(tzinfo=timezone.utc)
        return sorted(rader, key=lambda v: _tid(v["updated_at"]) or forst)

    async def andra_ka_kunskap(
        self, varv_id: str, *, kunskap: dict[str, Any] | None, kraver: tuple[str | None, ...] | None = None
    ) -> dict[str, Any] | None:
        from .base import kontrollera_ka_kunskap

        kontrollera_ka_kunskap(kunskap)
        rad = self._ka_varv().get(str(varv_id))
        if rad is None:
            return None
        if kraver is not None and (rad.get("kunskap") or {}).get("lage") not in kraver:
            return None
        # Som jsonb i Postgres: tider blir text.
        rad["kunskap"] = json.loads(json.dumps(kunskap, default=str)) if kunskap is not None else None
        return copy.deepcopy(rad)

    async def list_ka_varv_med_kunskap(self, *, lagen: tuple[str, ...]) -> list[dict[str, Any]]:
        from ..ka.tillstand import _tid

        rader = [copy.deepcopy(v) for v in self._ka_varv().values() if (v.get("kunskap") or {}).get("lage") in lagen]
        forst = datetime.min.replace(tzinfo=timezone.utc)
        return sorted(rader, key=lambda v: _tid(v["updated_at"]) or forst)

    # -- Protokollet (migration 225, uppgift 6.3) -------------------------------

    def _ka_lardomar(self) -> dict[str, dict[str, Any]]:
        return self.__dict__.setdefault("ka_lardomar_lager", {})

    def _lardom_efter_skrivning(self, varv: dict[str, Any]) -> None:
        """Som utlösaren `ka_lardom_av_varvet` i migration 225: ett varv i ett av lärdomslägena får
        sitt protokoll, och agentens del följer varvet. Människans del och updated_at rörs inte."""
        from ..ka.lardomar import LARDOMSLAGEN, agentens_del

        if varv.get("lage") not in LARDOMSLAGEN:
            return
        arende = self._plattformsarenden().get(varv["arende_id"])
        if arende is None:
            return
        # Som jsonb i Postgres: en kopia utan Pythons egna typer.
        agentens = json.loads(json.dumps(agentens_del(varv, arende["nummer"]), default=str))
        befintlig = next((p for p in self._ka_lardomar().values() if p["varv_id"] == varv["id"]), None)
        if befintlig is not None:
            befintlig.update(agentens)
            return
        nu = _now()
        rad = {"id": str(uuid.uuid4()), "arende_id": varv["arende_id"], "varv_id": varv["id"], **agentens,
               "manniskans_vag": None, "skillnad": None, "atgard": None, "created_at": nu, "updated_at": nu}
        self._ka_lardomar()[rad["id"]] = rad

    async def list_ka_lardomar(
        self, *, arende_ids: list[str] | None = None, sedan: datetime | None = None,
    ) -> list[dict[str, Any]]:
        from ..ka.tillstand import _tid

        ider = {str(a) for a in arende_ids} if arende_ids is not None else None
        grans = _tid(sedan)
        rader = [copy.deepcopy(p) for p in self._ka_lardomar().values()
                 if (ider is None or p["arende_id"] in ider)
                 and (grans is None or (_tid(p["created_at"]) or grans) >= grans)]
        return sorted(rader, key=lambda p: (p["arende_id"], p["varv"]))

    async def andra_ka_lardom(self, lardom_id: str, *, falt: dict[str, Any]) -> dict[str, Any] | None:
        from ..ka.lardomar import kontrollera_falt

        kontrollera_falt(falt)
        rad = self._ka_lardomar().get(str(lardom_id))
        if rad is None:
            return None
        rad.update(json.loads(json.dumps(falt)))
        rad["updated_at"] = _now()
        return copy.deepcopy(rad)

    # -- Dirigentens inställningar (migration 212) -----------------------------

    async def hamta_ka_installningar(self) -> dict[str, Any]:
        from .base import KA_INSTALLNINGAR_STANDARD

        return copy.deepcopy(self.__dict__.get("ka_installningar_rad") or KA_INSTALLNINGAR_STANDARD)

    async def andra_ka_installningar(self, *, falt: dict[str, Any]) -> dict[str, Any]:
        from .base import KA_INSTALLNINGAR_STANDARD, kontrollera_ka_installningar

        kontrollera_ka_installningar(falt)
        rad = self.__dict__.setdefault("ka_installningar_rad", copy.deepcopy(KA_INSTALLNINGAR_STANDARD))
        rad.update(copy.deepcopy(falt))
        rad["updated_at"] = _now()
        return copy.deepcopy(rad)

    # -- Granskarens biljetter (migration 213) -----------------------------------

    def _granskarbiljetter(self) -> dict[str, dict[str, Any]]:
        return self.__dict__.setdefault("granskarbiljetter_lager", {})

    @staticmethod
    def _granskarbiljett_ut(rad: dict[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in rad.items() if k not in ("biljett_hash", "session_hash")}

    def _granskarbiljett_galler(self, rad: dict[str, Any], nu: datetime) -> bool:
        """Tiden, och (K1) att ärendet är öppet och kunden aktiv: en session dör direkt när
        ärendet stängs eller kunden stängs av, som i Postgres."""
        if datetime.fromisoformat(str(rad["giltig_till"])) <= nu:
            return False
        arende = self._plattformsarenden().get(str(rad["arende_id"]))
        kund = self.tenants.get(str(rad["tenant_id"]))
        return bool(arende and arende.get("status") != "stangd" and kund and kund.get("active", True))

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
        if len(biljett_hash) != 64 or any(r["biljett_hash"] == biljett_hash for r in self._granskarbiljetter().values()):
            raise ValueError("Biljettens summa är felformad eller finns redan.")
        if str(arende_id) not in self._plattformsarenden():
            raise ValueError("Ärendet finns inte.")
        rad = {
            "id": str(uuid.uuid4()), "arende_id": str(arende_id), "tenant_id": str(tenant_id),
            "kund_workspace_id": str(kund_workspace_id), "kund_tenant_slug": str(kund_tenant_slug),
            "biljett_hash": biljett_hash, "session_hash": None, "giltig_till": giltig_till.isoformat(),
            "inlost_at": None, "created_at": _now(),
        }
        self._granskarbiljetter()[rad["id"]] = rad
        return self._granskarbiljett_ut(copy.deepcopy(rad))

    async def losa_in_granskarbiljett(
        self, *, biljett_hash: str, session_hash: str, nu: datetime
    ) -> dict[str, Any] | None:
        # Ingen await mellan villkoren och skrivningen: två samtidiga inlösningar i samma
        # händelseslinga kan inte båda se biljetten som oinlöst.
        for rad in self._granskarbiljetter().values():
            if rad["biljett_hash"] != biljett_hash:
                continue
            if rad["inlost_at"] is not None or not self._granskarbiljett_galler(rad, nu):
                return None
            rad["session_hash"] = session_hash
            rad["inlost_at"] = _now()
            return self._granskarbiljett_ut(copy.deepcopy(rad))
        return None

    async def hamta_granskarsession(self, *, session_hash: str, nu: datetime) -> dict[str, Any] | None:
        for rad in self._granskarbiljetter().values():
            if rad["session_hash"] == session_hash and rad["inlost_at"] is not None:
                return self._granskarbiljett_ut(copy.deepcopy(rad)) if self._granskarbiljett_galler(rad, nu) else None
        return None

    def _arbetsytor(self) -> dict[str, dict[str, Any]]:
        """Webbens arbetsytor (`workspaces`), som minnet annars inte har. Prov lägger in
        rader med `id`, `ss_tenant_id`, `name`, `products` och `addons`."""
        return self.__dict__.setdefault("arbetsytor_lager", {})

    async def hamta_granskarens_arbetsyta(self, *, tenant_id: str, kund_workspace_id: str) -> dict[str, Any] | None:
        try:
            nyckel = str(uuid.UUID(str(kund_workspace_id)))
        except ValueError:
            return None
        rad = self._arbetsytor().get(nyckel)
        if not rad or str(rad.get("ss_tenant_id") or "") != str(tenant_id):
            return None
        return {
            "name": rad.get("name"),
            "products": list(rad.get("products") or []),
            "addons": list(rad.get("addons") or []),
        }

    def _profiler(self) -> dict[str, dict[str, Any]]:
        """Webbens `profiles`, som minnet annars bara har som medlemmar per kund. Prov lägger
        in rader nycklade på användarens id med `workspace_id` och `role`."""
        return self.__dict__.setdefault("profiler_lager", {})

    def _medlemsinsyn(self) -> dict[tuple[str, str], dict[str, Any]]:
        """Webbens `medlemsinsyn` (migration 196), nycklad på (arbetsyta, användare), med
        `produkter`, `bara_tilldelade` och `far_kora_iris`."""
        return self.__dict__.setdefault("medlemsinsyn_lager", {})

    async def hamta_granskarens_rapportor(self, *, arende_id: str, tenant_id: str) -> dict[str, Any] | None:
        try:
            arende_nyckel, kund = str(uuid.UUID(str(arende_id))), str(uuid.UUID(str(tenant_id)))
        except ValueError:
            return None
        arende = self._plattformsarenden().get(arende_nyckel)
        if arende is None:
            return None
        anvandare, yta = str(arende["rapportor_user_id"]), str(arende["kund_workspace_id"])
        ut: dict[str, Any] = {
            "anvandare": anvandare, "besok_av_admin": bool(arende.get("besok_av_admin")), "roll": None, "insyn": None,
        }
        arbetsyta = self._arbetsytor().get(yta)
        profil = self._profiler().get(anvandare)
        if not arbetsyta or str(arbetsyta.get("ss_tenant_id") or "") != kund:
            return ut
        if not profil or str(profil.get("workspace_id") or "") != yta:
            return ut
        ut["roll"] = profil.get("role")
        insyn = self._medlemsinsyn().get((yta, anvandare))
        if insyn is not None:
            produkter = insyn.get("produkter")
            ut["insyn"] = {
                "produkter": None if produkter is None else [str(p) for p in produkter],
                "bara_tilldelade": bool(insyn.get("bara_tilldelade")),
                "far_kora_iris": bool(insyn.get("far_kora_iris")),
            }
        return ut

    # -- Granskarens rapporter och bilder (migration 214) -------------------------

    def _granskningar(self) -> list[dict[str, Any]]:
        return self.__dict__.setdefault("granskningar_lager", [])

    @staticmethod
    def _granskning_ut(rad: dict[str, Any]) -> dict[str, Any]:
        """Raden utan bilderna och svarspaketet, med `har_bilder` som i Postgres."""
        ut = {k: copy.deepcopy(v) for k, v in rad.items() if k not in ("bild_bred", "bild_telefon", "svarspaket")}
        ut["har_bilder"] = bool(rad["bild_bred"] or rad["bild_telefon"])
        return ut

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
        if str(arende_id) not in self._plattformsarenden():
            raise ValueError("Ärendet finns inte.")
        rad = {
            "id": str(uuid.uuid4()), "arende_id": str(arende_id), "varv": varv, "utfall": utfall, "skal": skal,
            "rapport": copy.deepcopy(rapport), "modell": modell, "bild_bred": bild_bred,
            "bild_telefon": bild_telefon, "bilder_gallras_at": bilder_gallras_at.isoformat(),
            "bilder_gallrade_at": None, "created_at": _now(), "svarspaket": copy.deepcopy(svarspaket),
        }
        self._granskningar().append(rad)
        return self._granskning_ut(rad)

    async def hamta_svarspaket(self, arende_id: str) -> dict[str, Any] | None:
        # Listan växer i skrivordning: den sista raden för ärendet är den senaste.
        rad = next((r for r in reversed(self._granskningar()) if r["arende_id"] == str(arende_id)), None)
        return copy.deepcopy(rad.get("svarspaket")) if rad is not None else None

    async def list_granskningar(self, arende_id: str) -> list[dict[str, Any]]:
        # Nyaste först: listan växer i skrivordning, så den vänds.
        return [self._granskning_ut(r) for r in reversed(self._granskningar()) if r["arende_id"] == str(arende_id)]

    async def senaste_granskningar(self, arende_ids: list[str]) -> dict[str, dict[str, Any]]:
        onskade = {str(a) for a in arende_ids}
        ut: dict[str, dict[str, Any]] = {}
        # Listan växer i skrivordning: den sista raden per ärende är den senaste.
        for rad in self._granskningar():
            if rad["arende_id"] in onskade:
                ut[rad["arende_id"]] = self._granskning_ut(rad)
        return ut

    async def hamta_granskningsbilder(self, granskning_id: str) -> dict[str, Any] | None:
        rad = next((r for r in self._granskningar() if r["id"] == str(granskning_id)), None)
        return None if rad is None else {"bred": rad["bild_bred"], "telefon": rad["bild_telefon"]}

    async def gallra_granskningsbilder(self, *, nu: datetime) -> dict[str, int]:
        gallrade = 0
        for rad in self._granskningar():
            if rad["bilder_gallrade_at"] is None and datetime.fromisoformat(rad["bilder_gallras_at"]) <= nu:
                if rad["bild_bred"] or rad["bild_telefon"]:
                    gallrade += 1
                rad["bild_bred"] = rad["bild_telefon"] = None
                rad["bilder_gallrade_at"] = nu.isoformat()
        kvar = sum(1 for r in self._granskningar() if r["bild_bred"] or r["bild_telefon"])
        return {"gallrade": gallrade, "kvar": kvar}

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
        rad = {
            "id": str(uuid.uuid4()), "tenant_id": tenant_id, "skanning_id": None,
            "title": title, "content": content, "category": category,
            "source_url": None, "confidence": None, "varningar": [], "status": "vantar",
            "artikel_id": None, "created_at": _now(), "beslutad_at": None,
            "kalla": kalla, "kalla_ref": kalla_ref, "skapad_av": skapad_av,
        }
        self.kb_forslag.setdefault(tenant_id, []).append(rad)
        return dict(rad)
