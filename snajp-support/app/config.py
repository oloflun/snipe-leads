"""Central konfiguration för Snajp-Support-tjänsten."""

import json
import logging
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field, ValidationInfo, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_logger = logging.getLogger("snajp-support.config")

# Default-tenanten (Nordlys Handel) — samma fasta UUID som i 003_snajp_multitenant.sql.
DEFAULT_TENANT_ID = "00000000-0000-4000-a000-000000000001"
DEFAULT_TENANT_SLUG = "nordlys-handel"
DEFAULT_TENANT_NAME = "Nordlys Handel"

# A2b/Del F steg 12: Snajp som sin egen tenant — mk:churn-prevention är
# direkt tillämplig på Snajp självt (Snajp ÄR SaaS med prenumerationer),
# vilket gör den till ett testfall innan den blir policygenerator åt andra.
# Onboarding (product-marketing.md, customer-research, retentionsplaybook)
# är ett live-steg, inte något som körs vid migrationstillfället.
SNAJP_TENANT_ID = "00000000-0000-4000-a000-000000000002"
SNAJP_TENANT_SLUG = "snajp"
SNAJP_TENANT_NAME = "Snajp"

# G8: den publika, oautentiserade demon. Egen tenant, egen (tom/generisk) KB
# — delar ingenting med Nordlys Handel eller någon betalande kund. Skiljer
# sig från SNAJP_DEMO_API_KEY (som kräver en nyckel och pekar på Nordlys
# Handels fulla, seedade KB) — G8-demon kräver ingen nyckel alls.
PUBLIC_DEMO_TENANT_ID = "00000000-0000-4000-a000-000000000099"
PUBLIC_DEMO_TENANT_SLUG = "public-demo"
PUBLIC_DEMO_TENANT_NAME = "Snajp — offentlig demo"

# G8 rate-tak: "en publik LLM-endpoint utan tak är en räkning som skriver
# sig själv." Två oberoende tak — vilket som helst som slår i stoppar anropet.
PUBLIC_DEMO_MAX_PER_SESSION = 15
PUBLIC_DEMO_SESSION_WINDOW_SECONDS = 30 * 60
PUBLIC_DEMO_MAX_PER_IP = 30
PUBLIC_DEMO_IP_WINDOW_SECONDS = 60 * 60

# MÅSTE matcha check-villkoret ss_knowledge_base_category_check i databasen.
# Låg de isär klassificerade agenten ärenden som databasen sedan vägrade spara.
# Live-uppsättningen innehåller garanti och utbildning men inte konto.
CATEGORIES = (
    "teknisk_support",
    "garanti",
    "leverans",
    "utbildning",
    "retur_reklamation",
    "betalning",
    "orderstatus",
    "ovrigt",
)

CATEGORY_LABELS = {
    "teknisk_support": "Teknisk support",
    "garanti": "Garanti",
    "leverans": "Leverans",
    "utbildning": "Utbildning",
    "retur_reklamation": "Retur & reklamation",
    "betalning": "Betalning",
    "orderstatus": "Orderstatus",
    "ovrigt": "Övrigt",
}

# Kunskapsbasens kategorier: supportens fack plus "salj" (sv "Erbjudande och
# säljfakta", en "Offer and sales facts"), kundens tjänster, målgrupp, bevis
# och pris för leadsagenten Iris (kunddemon 2026-11-24). "salj" är INGET
# ärendefack: triage, ärenden, regler och agentens verktyg läser CATEGORIES
# ovan och får aldrig välja det. Därför står det inte heller i
# CATEGORY_LABELS (api/leads.py väljer ärendefack ur den). MÅSTE matcha
# ss_knowledge_base_category_check (migration 153).
KB_SALJ = "salj"
KB_CATEGORIES = (*CATEGORIES, KB_SALJ)

# Säljfaktans sex fasta slag (planen 2026-12-04, P7, och instruktionens tillägg
# B punkt 4): vad ni säljer, för vem, vilket problem det löser, bevis (kunder,
# case, siffror), pris och villkor, skillnad mot alternativen. Nyckeln sparas
# på artikeln (ss_knowledge_base.slag) och MÅSTE matcha
# ss_knowledge_base_slag_check (migration 191).
SALJSLAG: tuple[str, ...] = ("erbjudande", "malgrupp", "problem", "bevis", "pris", "skillnad")
SALJSLAG_RUBRIK: dict[str, str] = {
    "erbjudande": "Vad ni säljer",
    "malgrupp": "För vem",
    "problem": "Problemet det löser",
    "bevis": "Bevis",
    "pris": "Pris och villkor",
    "skillnad": "Skillnad mot alternativen",
}
#: Var en artikel från webbplatsen kom in: direkt ur onboardingens första
#: hämtning (utan kundens granskning) eller som ett förslag kunden lagt till.
KB_URSPRUNG: tuple[str, ...] = ("webbplats", "forslag")

# Miljöer som bär eller speglar riktig kunddata. `development` står med MED
# FLIT: Railway-miljön development är en spegel av produktionen (se CLAUDE.md),
# alltså riktiga kunders mejladresser och ärenden. En "det är bara dev"-
# invändning gäller inte här.
#
# Modulnivå och inte klassattribut: pydantic-settings tolkar varje oannoterat
# klassattribut som ett fält och vägrar bygga modellen.
MILJOER_MED_KUNDDATA = ("main", "production", "prod", "development", "dev")

# De providernamn koden faktiskt kan hantera. Varje post här MÅSTE ha en
# nyckel i `active_llm_key` och en bas-URL i `agent/llm._resolve_base_url` —
# annars är den inte stödd, den ser bara stödd ut.
KANDA_PROVIDERS = ("openai", "deepseek", "gemini")

#: INV-DATA-006. Vertex-regioner i EU:s medlemsstater. Där data är riktig
#: vägrar tjänsten starta, och klienten vägrar byggas, med en region som inte
#: står här. Listan är kort med flit; varje post är en region i ett EU-land som
#: Google anger för generativ AI på Vertex:
#:
#:   europe-west1       Belgien. Standardregionen (google_cloud_region).
#:   europe-west4       Nederländerna. Reservregion vid 429.
#:   europe-north1      Finland. Reservregion vid 429.
#:   europe-west3       Tyskland (Frankfurt).
#:   europe-west8       Italien (Milano).
#:   europe-west9       Frankrike (Paris).
#:   europe-southwest1  Spanien (Madrid).
#:   eu                 EU-multiregionen. Google: "multi-region endpoints let you
#:                      ensure that machine learning processing of Customer Data
#:                      by the service stays within a specific jurisdictional
#:                      boundary" (Vertex, Deployment and endpoint locations,
#:                      hämtad 2026-11-18). Värden är aiplatform.eu.rep.googleapis.com
#:                      (`vertex_vard`). Gemini 3.x finns i EU bara här och,
#:                      för gemini-3.5-flash, i europe-west3 (uppmätt 2026-11-18,
#:                      docs/compliance/modellbyte-underlag.md). Ingen miljö
#:                      använder den förrän ägaren sätter GOOGLE_CLOUD_REGION=eu.
#:
#: Står ALDRIG med: `global` och multiregionen `us` (behandling var som helst),
#: europe-west2 (London) och europe-west6 (Zürich), som inte ligger i EU.
VERTEX_EU_REGIONER = (
    "europe-west1",
    "europe-west4",
    "europe-north1",
    "europe-west3",
    "europe-west8",
    "europe-west9",
    "europe-southwest1",
    "eu",
)

#: Multiregionerna har en egen värd ({multiregion}.rep), regionerna
#: `{region}-aiplatform`. Bara EU-multiregionen används här.
_VERTEX_MULTIREGIONER = ("eu",)


def vertex_vard(region: str) -> str:
    """Vertex-värden för en region: `aiplatform.eu.rep.googleapis.com` för
    EU-multiregionen, annars `{region}-aiplatform.googleapis.com`. Sökvägen är
    densamma (`.../locations/{region}/...`). Varje anropsställe bygger sin URL
    härifrån, så att en ny region inte kräver fyra ändringar."""
    region = (region or "").strip()
    if region in _VERTEX_MULTIREGIONER:
        return f"aiplatform.{region}.rep.googleapis.com"
    return f"{region}-aiplatform.googleapis.com"


#: Värdarna som LLM_BASE_URL får peka på där data är riktig: Vertex värdar för
#: EU-regionerna ovan, och inget annat.
VERTEX_EU_VARDAR = tuple(vertex_vard(r) for r in VERTEX_EU_REGIONER)


def ar_eu_region(region: str) -> bool:
    """Om regionen står på `VERTEX_EU_REGIONER`."""
    return (region or "").strip() in VERTEX_EU_REGIONER


def bas_url_tillaten(url: str) -> bool:
    """Om en bas-URL går till en Vertex-värd i EU, över https. Värdnamnet
    jämförs exakt: en delsträngskontroll hade godkänt
    `europe-west1-aiplatform.googleapis.com.exempel.se`."""
    delar = urlsplit((url or "").strip())
    return delar.scheme == "https" and (delar.hostname or "") in VERTEX_EU_VARDAR


#: Värdnamn som betyder "databasen kör på den här maskinen". Bara de här räknas
#: som syntetisk data — se `Settings.har_riktig_kunddata`. Listan är kort med
#: flit: varje post är en adress som per definition inte kan vara en delad
#: produktionsdatabas.
_LOOPBACK = ("localhost", "127.0.0.1", "::1", "[::1]", "host.docker.internal")


def _vard_ur_dsn(database_url: str) -> str:
    """Värddelen ur en DSN, för felmeddelanden.

    ALDRIG hela DSN:en. Ett felmeddelande hamnar i en deploy-logg, och en
    logg är inte en hemlig plats — se läckagespärren i CLAUDE.md.
    """
    utan_schema = str(database_url or "").split("://", 1)[-1]
    myndighet = utan_schema.split("/", 1)[0]
    return myndighet.rsplit("@", 1)[-1].rsplit(":", 1)[0].strip() or "okänd värd"


def _ar_loopback(database_url: str) -> bool:
    """Om DSN:en pekar på den egna maskinen.

    Läser värddelen och inget annat. En DSN kan bära lösenord med `@` i, så
    värden tas efter SISTA `@` — annars hade ett lösenord med snabel-a kunnat
    få en produktionsdatabas att se ut som localhost, vilket är exakt fel
    riktning för en dataskyddsspärr att gissa åt.
    """
    utan_schema = str(database_url or "").split("://", 1)[-1]
    myndighet = utan_schema.split("/", 1)[0]
    vard = myndighet.rsplit("@", 1)[-1].rsplit(":", 1)[0].strip().lower()
    return vard in _LOOPBACK

# Modellnamn -> vilken provider namnet HÖR TILL. Bara entydiga prefix står här;
# ett namn som inte matchar något av dem släpps igenom, eftersom leverantörerna
# döper nya modeller utan att fråga oss och en för snäv lista hade blockerat
# giltig konfiguration.
#
# VARFÖR KONTROLLEN FINNS: `MODEL` stod kvar på "deepseek-v4-flash" när
# LLM_PROVIDER byttes till "gemini" 2026-08-24. Tjänsten startade, rapporterade
# `mode: live`, och svarade 404 på VARJE anrop — "models/deepseek-v4-flash is
# not found". Hälsokontrollen mäter att en nyckel finns, inte att modellen
# existerar hos den provider nyckeln pekar på, och den skillnaden kostade en
# hel eftermiddag första gången.
MODELLFAMILJER = {
    "gpt-": "openai",
    "o1-": "openai",
    "o3-": "openai",
    "o4-": "openai",
    "deepseek": "deepseek",
    "gemini": "gemini",
}


def provider_for_model(model: str) -> str | None:
    """Vilken provider ett modellnamn hör till, eller None om det inte går att säga."""
    namn = (model or "").strip().lower()
    for prefix, provider in MODELLFAMILJER.items():
        if namn.startswith(prefix):
            return provider
    return None

# Regler per fack: auto = skicka direkt, draft = kräver godkännande, escalate = alltid människa.
DEFAULT_CATEGORY_RULES = {category: "draft" for category in CATEGORIES}


class Settings(BaseSettings):
    # ABSOLUT sökväg, inte ".env" — en relativ sökväg löses mot cwd, vilket
    # gjorde att nycklarna tyst försvann så fort tjänsten/ett skript kördes
    # från någon annan katalog än snajp-support/ (upptäckt när
    # scripts/run_live_tests.py kördes från repo-roten och ALLA live-anrop
    # föll på "Missing credentials").
    model_config = SettingsConfigDict(
        env_file=str(Path(__file__).resolve().parent.parent / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Vilken driftmiljö processen kör i. Sätts av Railway (RAILWAY_ENVIRONMENT_NAME
    # sätts automatiskt av plattformen); ENVIRONMENT finns för lokal körning och
    # för den dag vi inte kör på Railway. Tom = okänd miljö, vilket behandlas som
    # UTVECKLING — se `har_riktig_kunddata` för varför det är rätt håll att falla.
    environment: str = ""
    railway_environment_name: str = ""

    # LLM-provider: "openai" eller "deepseek" (OpenAI-kompatibel endpoint).
    #
    # SE `llm_provider_fault` NEDAN INNAN DU ÄNDRAR DEFAULTEN. DeepSeek är
    # tillåten bara mot syntetisk data; i main och development vägrar tjänsten
    # starta med den. Beslutet är dokumenterat i CLAUDE.md. Detsamma gäller
    # OpenAI sedan 2026-11-18 (INV-DATA-006): defaulten står kvar för lokal
    # körning och testsviten, men en riktig miljö måste sätta gemini.
    llm_provider: str = "openai"
    llm_base_url: str = ""  # tom => härleds från provider (se agent/llm.py)
    openai_api_key: str = ""
    deepseek_api_key: str = ""
    # Gemini (Google AI Studio, OpenAI-kompatibel endpoint) driver vision-
    # sidovagnen och embeddings — vald för gratisnivån, se scripts/keys.py.
    gemini_api_key: str = ""
    embedding_api_key: str = ""  # tom => faller tillbaka på gemini_api_key
    # Vertex AI: service account JSON ersätter GEMINI_API_KEY när Google
    # Cloud-krediter inte längre fungerar via AI Studio. JSON-strängen
    # innehåller private_key, project_id m.fl. — se DEPLOY_KEYS.md.
    # När denna är satt används Vertex AI-endpointen med OAuth2-tokens
    # i stället för AI Studio med en enkel API-nyckel.
    google_service_account_json: str = ""
    google_cloud_region: str = "europe-west1"
    #: EU-regioner som bakgrundsjobben byter till vid 429 (2026-10-09):
    #: "Resource exhausted" på Vertex är regionens delade kapacitet, och en
    #: körning med stora researchprompter fick 429 på varje anrop i
    #: europe-west1 i flera minuter medan ett litet anrop gick igenom i alla
    #: tre. Bara EU-regioner: data lämnar aldrig EU. Komma emellan.
    vertex_reservregioner: str = "europe-west4,europe-north1"
    #: Regionen för inbäddningarna (`embeddings._vertex_predict`). Tom = samma
    #: som GOOGLE_CLOUD_REGION, beteendet före 2026-11-18. Finns för
    #: modellbytet: gemini-3.x ligger i multiregionen `eu`, men
    #: gemini-embedding-001 svarar 404 där och 200 i europe-west1 och
    #: europe-west3 (uppmätt 2026-11-18). Kunskapsbasens vektorer ska komma ur
    #: samma modell före och efter bytet. Bara EU-regioner, som ovan.
    vertex_inbaddning_region: str = ""
    #: Regionen för bildanropen (`agent.llm.get_vision_client`: bildbeskrivning,
    #: kvitton, bokföringsunderlag och webbrevisionens bildbedömning). Tom =
    #: samma som GOOGLE_CLOUD_REGION, beteendet före 2026-11-18. Finns för
    #: modellbytet: textmodellerna kan gå till `eu` medan bildmodellen ligger
    #: kvar på gemini-2.5-flash i europe-west1, eftersom ingen 3.x-modell
    #: klarade webbkalibreringens grind (modellbyte-underlag.md avsnitt 3.6).
    #: Bara EU-regioner, som ovan.
    vertex_bild_region: str = ""
    #: Regionen för Iris utkast och humanizer (stegen med `model_setting`
    #: leads_draft_model / leads_humanizer_model i step_runner). Tom = samma
    #: som GOOGLE_CLOUD_REGION. Finns för modellbytet (2026-11-18): i
    #: development föll fem av elva utkast på gemini-3.8-flash i `eu` (503,
    #: 429 och svar på över 120 s), och utkasten ska då kunna gå tillbaka till
    #: gemini-2.5-flash i europe-west1 medan resten av texten stannar i `eu`.
    #: Bara EU-regioner, som ovan.
    vertex_utkast_region: str = ""
    #: Regionen för kvittohanterarens modellanrop (KVITTO_MODEL ovan; agenten
    #: och kontrolläsningen i kvitton/hanterare.py). Tom = samma som
    #: GOOGLE_CLOUD_REGION. Finns av samma skäl som VERTEX_UTKAST_REGION:
    #: kvittostegen ska kunna ligga kvar på gemini-2.5-flash i europe-west1
    #: medan MODEL går till `eu`. Bara EU-regioner, som ovan (INV-DATA-006).
    vertex_kvitto_region: str = ""
    model: str = "gpt-4o-mini"
    embedding_model: str = "gemini-embedding-001"
    #: MÅSTE stämma med kolumnen `ss_knowledge_base.embedding`, som är
    #: `vector(1536)` sedan migration 002.
    #:
    #: `gemini-embedding-001` returnerar 3072 värden om man inte ber om något
    #: annat, och en 3072-vektor går inte att skriva i en 1536-kolumn. Det hade
    #: inte upptäckts förrän nu: embeddings har ALDRIG lyckats i den här
    #: kodbasen (Gemini-API:t var inte aktiverat på Google-projektet), så noll
    #: av 159 artiklar bär en vektor och krocken har aldrig prövats.
    #:
    #: Följden om värdet tas bort: `POST /api/kb` börjar svara 500 i stället
    #: för att spara artikeln utan vektor. Alltså byts en fungerande
    #: försämring mot ett avbrott — precis det `embed_text` finns för att
    #: undvika.
    embedding_dimensions: int = 1536
    # G9: vision-sidovagn. deepseek-v4-flash saknar dokumenterat bildstöd, så
    # bilder beskrivs separat (Gemini, gratisnivå) och matas in som text i
    # DeepSeek-loopen. Bilden lagras aldrig efter beskrivningen.
    vision_model: str = "gemini-2.5-flash"

    # DeepSeek v4 kör "thinking mode" som DEFAULT — modellen producerar
    # reasoning_content före sitt svar, vilket kostar output-tokens och latens.
    #
    # GLOBAL DEFAULT: "disabled". Beslut 2026-08-07 efter skarp jämförelse
    # (docs/THINKING_MODE_COMPARISON.md, 66 anrop): identiska klassificerings-
    # och eskaleringsbeslut i båda lägena, 11x fler tokens och 6x längre
    # latens med thinking PÅ (130-209s/ärende — odugligt i livechatt).
    # Enskilda playbook-steg kan override:a detta (PlaybookStep.thinking) —
    # se app/agent/support_playbook.py, där cs:customer-escalation medvetet
    # kör med thinking PÅ trots den här defaulten.
    #
    # Leads-flödet HAR INGET BESLUT ÄNNU. Mailbaserat => ingen tidspress,
    # kvalitet är prioritet över kostnad. Playbook-stegen i
    # app/leads/*_playbook.py lämnas därför utan override tills en fullständig
    # jämförelse av VARJE delmoment i research+outreach är klar. Ändra inte
    # den globala defaulten för att "lösa" leads — testa och besluta separat.
    thinking_mode: str = "disabled"

    # Geminis tänkande: AV som standard sedan 2026-09-19. `thinking_mode` ovan
    # når bara DeepSeek — gemini-2.5-flash tänker annars på varje anrop, och
    # tänktokens debiteras som utdata utan att synas i completion_tokens.
    #
    # Beslutsunderlag (Vertex, gemini-2.5-flash, 2026-09-19):
    # - I drift (development, 3 veckor) tänkte stegen 5–13× sin synliga
    #   utdata: triage 986, research 748, utkast 1 459, humaniserare 1 876.
    # - Supportens golden-evals, 2×7 fall: MED 12/14 godkända, 107 351
    #   tänktokens, 51 s/chatt, ~0,54 kr/chatt. UTAN 14/14, 10 723 (bara
    #   eskaleringssteget), 15 s/chatt, ~0,31 kr/chatt.
    # - Iris V2 på de 5 benchmarkfixturerna: samma kvalificering, kontakt och
    #   faktagrind; blind parvis dom i båda ordningarna 1–1, två oavgjorda;
    #   ~0,53 -> ~0,26 kr/lead, 292 -> 66 s.
    #
    # "none" = tankebudget 0 på gemini-2.5 (se llm.gemini_tank_kwargs — Vertex
    # avvisar reasoning_effort="none"). På gemini-3.x, där tankebudgeten är
    # avvecklad, blir "none" den lägsta tankenivå modellen tar (MINIMAL, LOW för
    # gemini-3.8-flash), uppmätt 2026-11-18. Steg med thinking="enabled" behåller sitt
    # tänkande: eskaleringsbedömningen och kvittoavläsningen. Tom sträng ger
    # leverantörens default; "minimal"/"low"/"medium"/"high" går som
    # reasoning_effort.
    gemini_reasoning_effort: str = "none"

    # Fas B research (G4). Tomt => research-verktyget vägrar med ett tydligt
    # fel i stället för att krascha eller tyst hoppa över skrapningen.
    scrapegraphai_api_key: str = ""
    # Google PageSpeed Insights (app/leads/webbrevision.py). Valfri: utan nyckel
    # fungerar API:t med lägre dygnsgräns. Ingen kunddata går dit, bara en publik URL.
    pagespeed_api_key: str = ""
    database_url: str = ""
    redis_url: str = ""
    # Fas R1 (bd snipe-lr7): antal worker-tasks som läser crm:jobb:chatt
    # (app/jobs/stream.py) PER PROCESS. Bara relevant när redis_url är satt
    # — utan Redis finns ingen ström att läsa, och app.state.chattstrom är
    # None (se app/main.py). Fler än 1 så en enskild långsam agentkörning
    # inte blockerar nästa chattmeddelande i kön. 2 -> 4 (Sebbes krav
    # 2026-10-06): varje arbetsyta har flera användare som kör agenter
    # samtidigt, och med 2 workers stod tredje samtidiga chatten bakom en
    # agentkörning på uppåt en minut.
    chat_workers: int = 12
    # Fas R4 (bd snipe-2xj): antal worker-tasks som läser crm:jobb:leads
    # (samma ChattStrom-klass som chatten, andra stream_key/group — se
    # app/jobs/stream.py) PER PROCESS. 1 -> 3 (Sebbes krav 2026-10-06:
    # flera användare på samma konto — och flera konton — ska kunna köra
    # körningar samtidigt; med 1 worker stod Antons körning i kö bakom
    # Sebbes). Säkert sedan körningslåset i app/api/leads.py
    # (_korningslas): två barn i samma körning som rapporterar parallellt
    # serialiseras per körning, olika körningar går parallellt.
    # Kostnadsvakterna som motiverade 1:an finns kvar och gäller per tenant
    # oavsett workers: dygnsbudgeten (leads_daily_token_budget, 429 vid
    # taket) och sidhämtningstaket per körning. Ursprungsskälet — ett
    # leads-jobb är ÅTTA LLM-anrop och en batch upp till 50 prospekt, så
    # fler workers bränner timkvoten snabbare — är sedan Vertex-flytten
    # (betald kvot, 2026-09-14) en svagare invändning än väntande kunder.
    # 10 sedan 2026-10-09 (Sebbe: "körningarna kan inte ta 10–15 minuter"):
    # med 3 researchades två–tre bolag åt gången, ~75 s styck, och en körning
    # på 40 tog en kvart efter sökningen. Databaspoolen höjdes samtidigt
    # (postgres.py, DB_POOL_MAX). Vertex-kvoten är betald; ScrapeGraph har
    # sin egen semafor (sidhamtning) och påverkas inte av antalet workers.
    leads_workers: int = 10
    # Loopvakten (app/loopvakt.py): loggar stacken när händelseloopen står
    # still längre än så här många ms. 0 = av.
    loopvakt_ms: int = 250
    # Dödsvakten (app/loopvakt.py:starta_dodsvakt): står loopen still så här
    # många sekunder skrivs alla trådars stack ut och processen avslutas, så
    # att Railway startar om den. 0 = av. Skäl: www.snajp.se låg nere
    # 2026-11-05 för att api hängde, och Railway startar bara om det som dör.
    loopvakt_dod_s: int = 120
    # Samtidiga LLM-anrop från bakgrundsjobben (step_runner._bakgrundstak).
    # 4 sedan 2026-10-09: tio samtidiga researchanrop gav Vertex 429 i en
    # minut i sträck och föll. Höj försiktigt; mät 429 i loggen.
    leads_llm_samtidiga: int = 4
    # Tidsgränser för LLM-anrop (2026-11-09, Fas 0-fyndet K6). Före dem gällde
    # SDK:ns 600 s. llm_timeout_s är HTTP-klientens gräns för ett helt svar och
    # gäller allt; llm_timeout_chatt_s är den kortare gränsen per steg när en
    # människa väntar i chatten. 20 s sedan 2026-11-10 (45 förut): stegen
    # tar 1–3 s i median och under 10 s i p95 (uppmätt i development, 91
    # körningar), och gränsen följs av ETT omförsök. Ett steg som tänker får
    # dubbla gränsen (step_runner).
    llm_timeout_s: float = 120.0
    llm_timeout_chatt_s: float = 20.0
    # Uppstarten försöker nå Postgres så här många gånger innan den vägrar
    # starta (main.py:_anslut_postgres). Före 2026-11-09 föll den tyst tillbaka
    # på minneslagring med grön hälsokontroll.
    db_start_forsok: int = 5
    # V2-kostnadsarbetet (2026-09-02): vilken leads-kedja som körs.
    # "v1" = niostegsresearchen + fyrstegsutkastet (dagens beteende).
    # "v2" = 1 research-anrop + 2 utkastanrop (RESEARCH_V2/OUTREACH_V2,
    # app/agent/leads_research_v2.py) — ~10x billigare per lead.
    # Default v1 tills scripts/benchmark_leads_kedja.py + 1–2 riktiga
    # Gemini-körningar godkänt kvaliteten; flippas då per miljö via env
    # LEADS_PIPELINE=v2, aldrig som kodändring före benchmarken.
    leads_pipeline: str = "v1"
    # Per-steg-modellval för V2-utkastet (beslut Sebbe 2026-09-02, vägen
    # till 0,10 kr/lead): utkast- och humanizerstegen i OUTREACH_V2 kör den
    # här modellen medan research behåller huvudmodellen. Uppmätt varför:
    # utkastfasens INPUT (skilltexterna) är 55 % av leadkostnaden och
    # okänslig för modellstyrka på ett annat sätt än research — texten som
    # ska skrivas är fem rader, regelverket står i prompten. Tom sträng =
    # ärv MODEL (ingen skillnad mot innan). Sätts per miljö via env
    # LEADS_DRAFT_MODEL, flippas ALDRIG i kod före domarbenchmark
    # (scripts/benchmark_leads_kedja.py, jämför utkastkvalitet V1 mot V2).
    leads_draft_model: str = ""
    # Humanizerns EGEN modell — skild från utkastets efter domarbenchmarken
    # 2026-09-02: lite-modellen på humanizersteget tappade å/ä/ö och
    # förlorade 3/4 blinda domar. Tom = ärv MODEL (huvudmodellen), vilket är
    # rätt läge tills en NY domarkörning bevisar annat. Se outreach_playbook.
    leads_humanizer_model: str = ""
    # Iris-profilens kompilering (app/leads/profil.py) — ett anrop per
    # ändrad affärskontext, så en starkare modell kostar nästan inget. Tom =
    # ärv MODEL.
    iris_profil_model: str = ""
    # Kvittohanterarens EGEN modell (app/kvitton/hanterare.py: agenten och den
    # andra, oberoende kontrolläsningen). Tom = ärv MODEL, beteendet före
    # 2026-11-18. Finns för modellbytet: kvittosviten mot development gav
    # 30/40 på 3.5-flash-lite mot 37/40 på 2.5-flash, med en obetald
    # kundfaktura bokförd som klar (modellbyte-underlag.md avsnitt 6.4), så
    # kvittostegen ska kunna ligga kvar på en annan modell än MODEL. Sätts
    # inte i någon miljö utan ägarens beslut.
    kvitto_model: str = ""
    # Jev-kaskaden (app/leads/jev.py): "off" | "skugga" (loggar Jevs beslut
    # bredvid LLM-bedömningen, fäller inget) | "pa" (fäller uppenbara missar
    # före researchanropet). Nyckeln bor i Railways variabellager.
    iris_jev: str = "off"
    # Jev i inkorgen (app/email_pipeline/klassning.py): "off" | "prov"
    # (bara knappen Provsortera) | "auto" (varje nytt mejl). Egen brytare:
    # kundmejl är kunddata, IRIS_JEV gäller publika bolagsuppgifter.
    inkorg_jev: str = "off"
    typesafe_api_key: str = ""
    # Vem som svarar på Jevs frågor (2026-11-22, Antons beställning):
    # "gemini" = Flash-Lite på Vertex i EU (app/leads/jev_gemini.py), samma
    # biträde som resten av Snajp; "typesafe" = jev-1.13.0, som inte är
    # godkänt underbiträde (BESLUT 2026-11-17). JEV_MODELL tom = MODEL.
    jev_motor: str = "gemini"
    jev_modell: str = ""
    # Leads-budgeten (INV-JOB-002-arbetet, app/leads/budget.py): max summa
    # tokens_in+tokens_out per tenant och rullande 24 timmar över leads-
    # agenttyperna. Vid taket svarar körningsstarterna 429 i stället för att
    # köa fler LLM-jobb. 2M tokens ≈ ~20 kr med Gemini flash-prissättningen
    # (lib/admin/halsa.ts). 0 = grinden avstängd (test/dev utan databas har
    # inget att skydda). Sätts per miljö via LEADS_DAILY_TOKEN_BUDGET.
    leads_daily_token_budget: int = 2_000_000
    # Dagstaket för Iris-leads (app/leads/dagstak.py, Antons beslut
    # 2026-11-29: "Cappa leads för kunder (ej Admin) till 50 per dag"): högst
    # så många beställda Iris-leads per kund och svensk kalenderdag, kundens
    # egna körningar och autopilotens tillsammans. Testkörningar räknas inte.
    # 0 = inget tak. Via LEADS_DAGSTAK.
    leads_dagstak: int = 50
    # Arbetsytor som aldrig stoppas av dagstaket (plattformens egna): komma-
    # separerade tenant-id eller slugs. Tom som standard. Via LEADS_DAGSTAK_UNDANTAG.
    leads_dagstak_undantag: str = ""
    # Supportens dygnstak (app/budget.py, Livrustning-piloten): max summa
    # tokens_in+tokens_out per tenant och rullande 24 timmar för agent_type
    # 'support'. 0 = avstängd (default — taket sätts per miljö via
    # SUPPORT_DAILY_TOKEN_BUDGET, aldrig som en kodändring, så befintliga
    # kunder inte får ett tak de aldrig haft). Per-tenant-override via env
    # SUPPORT_BUDGET_<SLUG>. Förvarning vid 80 %, se app/budget.py.
    support_daily_token_budget: int = 0
    # Städaren (app/jobs/stadare.py): leads-jobb i queued/processing och
    # leadslistor i bestalld/byggs som är äldre än så här markeras som
    # misslyckade med ett ärligt besked. Räknat från KÖANDET (liggaren har
    # ingen livssignal), därför generöst: en batch med leads_workers=1 kan
    # legitimt stå i kö en god stund. 0 = städa aldrig.
    leads_hangtid_minuter: int = 60
    # Hur ofta bakgrundssvepet körs. 0 = ingen bakgrundsloop (den lata
    # städningen vid listläsning gäller ändå).
    leads_stadning_sekunder: int = 300

    # Trial-påminnaren (app/jobs/trial_paminnare.py): hur ofta svepet körs.
    # 0 stänger av den. Svepet är idempotent (unik logg per arbetsyta och
    # typ), så intervallet styr bara hur snabbt en ny kandidat upptäcks.
    trial_paminnelse_sekunder: int = 6 * 3600

    # Påminnelsen om kontomejl som ligger kvar i Att hantera
    # (app/jobs/kontomejl_paminnare.py). 0 stänger av svepet; larmet när
    # mejlet kommer går ändå. Spärren står i beslutsloggen.
    kontomejl_paminnelse_sekunder: int = 1800

    # Gallringen (app/jobs/gallring.py, migration 119). AV som standard: en
    # körning raderar kunddata, och den slås på av ägaren i main när varje
    # kund har en beslutad policy (scripts/gallra.py --policyns-period).
    # Kunder utan policy gallras aldrig. I en spegel (development) gallras
    # bara tabellerna synken inte för över (migration 133); de synkade får
    # main:s raderingar genom synken.
    gallring_aktiv: bool = False
    # Supportåtkomsten (planen P10, migration 201, app/api/sakerhet.py). AV som
    # standard: med flaggan på nekas adminvägarna som läser en kunds innehåll
    # tills kunden själv har tillåtit åtkomst, och Snajps personal kan då inte
    # felsöka hos en kund som inte slagit på den. Slås på av ägaren, samtidigt
    # i `api` och `web` (samma namn), när kunderna har fått veta. Se DEPLOY.md,
    # avsnittet Isoleringens flaggor.
    supportatkomst_kravs: bool = False

    @field_validator("supportatkomst_kravs", mode="before")
    @classmethod
    def _supportatkomst_som_webben(cls, varde: object) -> bool:
        """Bara `1` och `true` (oavsett versaler) är på, som i webben
        (lib/snajp/supportatkomst.ts:supportatkomstKravs). Pydantic läser annars
        också `yes`, `on` och `t` som på, och då hade api krävt åtkomst där
        webben inte gjorde det (granskningen 2026-12-06, 2g)."""
        if isinstance(varde, bool):
            return varde
        return str(varde or "").strip().lower() in ("1", "true")

    # Autopilotens lås (`LEADS_AUTOPILOT`) som tjänsten läste det när den startade.
    # Svepet läser variabeln själv (app/leads/autopilot.py: aktiv); fältet här är
    # granskarens bild av låset (app/granskare/miljolage.py, planen 2026-12-13,
    # uppgift 2.5): ett värde som satts i miljön efter driftsättningen syns inte här.
    leads_autopilot: bool = False

    @field_validator("leads_autopilot", mode="before")
    @classmethod
    def _autopiloten_som_svepet(cls, varde: object) -> bool:
        """Bara `1` är på, som i svepet (`autopilot.aktiv`)."""
        if isinstance(varde, bool):
            return varde
        return str(varde or "").strip() == "1"

    # Högst så här många rader ändras hos EN kund per körning. Är urvalet
    # större görs ingenting hos kunden och plattformsadmin larmas; ett
    # felaktigt policyvärde ska ge ett larm, inte en tom kund.
    gallring_tak: int = 5000
    # Körningen görs högst en gång per svenskt dygn (dygnsspärren i
    # databasen), tidigast den här timmen. Loopen tittar en gång i timmen.
    gallring_timme: int = 3
    gallring_kontroll_sekunder: int = 3600
    # CRM:ets städjobb (app/crm/stadning.py): tömmer papperskorgarna efter 30
    # dagar, en gång per dygn, också hos en kund som inte skriver något. PÅ
    # som standard; CRM_STADJOBB=0 stänger av det.
    crm_stadjobb: bool = True
    # En synkkörning med fel blir ett plattformsärende (app/crm/supportrapport.py,
    # `skapa_arende`), med numret på körningen. PÅ som standard;
    # CRM_SUPPORTARENDEN=0 stänger av det, och rapporten väntar då på ett nummer
    # för hand (POST /api/admin/crm/supportrapporter/.../arende).
    crm_supportarenden: bool = True
    # Provperioden ger tillgång till CRM:et (app/crm/tillgang.py). PÅ som
    # standard sedan Antons besked 2026-12-04: CRM:et "ska ingå under
    # provperiod". Förut av (SEC-15/REL-23 2026-11-29) tills CRM:et lanserats.
    # CRM_OPPEN=0 stänger provperiodens väg igen; tillägget `crm` öppnar alltid.
    crm_oppen: bool = True
    # Kunder (id eller slug, kommaseparerat) som når CRM:et utan en kopplad
    # arbetsyta. Tom som standard: utan arbetsyta finns inget tillägg, och då
    # är CRM:et stängt (app/crm/tillgang.py, 2026-11-30). Demokunden går
    # aldrig att undanta.
    crm_utan_arbetsyta: str = ""
    # SCB:s företagsregister (app/crm/scb.py), bara bolagsnivå. Nyckeln är
    # personlig, hämtas i SCB:s Registreringsportal och skickas i X-API-Key
    # (det nya API:t, apiafr.scb.se; de gamla certifikaten gäller inte).
    # Tom nyckel = uppslaget är inte konfigurerat (503 enrichment_not_configured).
    scb_api_nyckel: str = ""
    scb_bas_url: str = "https://apiafr.scb.se"
    # Fas R2 (bd snipe-cku): semantisk svarscache. "off" (default): cachen
    # rörs aldrig — varken lookup eller store, inte ens ett embedding-anrop.
    # "shadow": lookup+store körs, men en TRÄFF ändrar inget i svaret, bara
    # en platform_events-rad för att mäta träffkvalitet innan man litar på
    # den. "on": en TRÄFF returneras till kunden och kostar noll LLM-anrop.
    # Se app/cache/svarscache.py och INV-CACHE-001. DEFAULT off i KOD med
    # flit — shadow/on slås på per miljö via env-variabeln SEMANTIC_CACHE,
    # aldrig som en kodändring. scripts/kor_evals.py sätter den explicit
    # till "off" — evals mäter modellen, inte cachen.
    semantic_cache: str = "off"
    snajp_master_api_key: str = "snajp_master_dev_key_change_me"
    snajp_demo_api_key: str = "snajp_demo_2f8c1a9e4b7d"
    # Hjälprutan (docs/PLAN-HJALPRUTAN-2026-11-25.md): hjälpens egen kund i
    # systemet, skild från "snajp" som marknadssidans anonyma demo använder.
    # Hjälpsamtalet och plattformsärendena svarar 404 för varje nyckel vars
    # tenant inte har den här sluggen (app/api/hjalp.py).
    hjalp_tenant_slug: str = "snajp-hjalp"
    # Hjälpens tal ur kundens egna data (planen 2026-12-04 del K, app/hjalp_lagesbild.py):
    # nyckeln som signerar och prövar lägesbilden. Tom = ingen lägesbild skickas och
    # ingen godtas; hjälpen svarar då som förut, utan tal. Env: HJALP_LAGESBILD_NYCKEL.
    hjalp_lagesbild_nyckel: str = ""
    # Den utökade lägesbilden (planen 2026-12-13, fas 7, app/hjalp_lagesbild.py): mejlvalet och
    # avsändarens hinder, inkorgarnas kopplingssätt, kön per stoppskäl, autopiloten, foten, den
    # frågandes öppna felrapporter och kontots sort, allt som koder, heltal och tider. AV som
    # standard i varje miljö. Av: lägesbilden är densamma som före fas 7. Verkar bara när
    # HJALP_LAGESBILD_NYCKEL också är satt. Env: HJALP_LAGESBILD_UTOKAD.
    hjalp_lagesbild_utokad: bool = False
    # Den kodande agentens dirigent (planen 2026-12-04 del L9, app/ka/dirigent.py). AV som
    # standard i varje miljö. Påslagen gör den ändå ingenting förrän riktiga motparter mot
    # GitHub och Railway är inställda och KA_POLL_SEKUNDER är över noll. Env: KA_PA.
    ka_pa: bool = False
    # De riktiga motparterna (app/ka/motparter.py, riktiga_motparter): tomma i varje miljö.
    # Skrivna mot dokumentationen, inte prövade. Utan alla värden byggs inga motparter.
    # Körar-repot (planen 2026-12-13, uppgift 1.5, app/ka/korare.py): det privata repot där
    # kodningen och granskningen körs i GitHub Actions, och dirigentens enda nyckel: den startar
    # och läser arbetsflöden där och läser det publika repot (KA_GITHUB_REPO, som bara läses).
    # Env: KA_KORAR_REPO, KA_KORAR_NYCKEL, KA_GITHUB_REPO, KA_RAILWAY_PROJEKT, KA_RAILWAY_NYCKEL,
    # KA_APPENS_URSPRUNG.
    ka_korar_repo: str = ""
    ka_korar_nyckel: str = ""
    ka_github_repo: str = ""
    ka_railway_projekt: str = ""
    ka_railway_nyckel: str = ""
    ka_appens_ursprung: str = ""
    # Inkopplingen, taken och säkringen (planen 2026-12-13, uppgift 1.9, app/jobs/ka_dirigent.py).
    # Dirigenten startas i uppstarten bara när KA_PA är sann, KA_POLL_SEKUNDER är över noll och
    # alla riktiga motparter finns: 0 = inget jobb. Taken räknas i öre: en körnings tak (också
    # agentens eget tak i uppdraget, och det en körning som dog utan resultat räknas med) och
    # månadens tak över alla varv. Säkringen: så många varv i rad som slutat i kodningen_foll
    # eller tidsgransen gör att inga nya ärenden tas. Env: KA_POLL_SEKUNDER, KA_TAK_ORE_KORNING,
    # KA_TAK_ORE_MANAD, KA_SAKRING_FEL_I_RAD.
    ka_poll_sekunder: int = 0
    ka_tak_ore_korning: int = 15000
    ka_tak_ore_manad: int = 150000
    ka_sakring_fel_i_rad: int = 3
    # Maskningen i två nivåer (den autonoma supportagenten, uppgift 3.1 till 3.3,
    # app/ka/ordlista.py och app/ka/underlag.py). AV som standard i varje miljö. På: dirigenten
    # läser kundens ordlista, det kända i underlaget byts mot platshållare och kontrollen efter
    # maskningen är strikt. Av: underlaget skrivs och kontrolleras som förut. Env: KA_MASKNING_PA.
    ka_maskning_pa: bool = False
    # Backendspåret (den autonoma supportagenten, uppgift 5.1, app/ka/underlag.py:backend_pa).
    # AV som standard i varje miljö. Av: ett ärende i kategorin backend går till en människa
    # (`kraver_backenden`), som förut. På: backend stryks ur det som alltid eskaleras, ärendet
    # når den kodande agenten med profilen `backend`, och grinden prövar ändringen med
    # backendprofilen (app/ka/grind.py). Env: KA_BACKEND_PA.
    ka_backend_pa: bool = False
    # Kunskapsfilen (den autonoma supportagenten, uppgift 5.5, app/ka/kunskap.py). AV som standard
    # i varje miljö. Av: en kunskapsfil bredvid rättningen prövas inte och publiceras aldrig;
    # rättningen går som förut. På: dirigenten prövar den i kunskapsfilens grind
    # (app/ka/grind.py:prova_kunskap) och publicerar den efter granskarens ja som en egen
    # ändringsbegäran som alltid väntar på en människa. Env: KA_KUNSKAP_PA.
    ka_kunskap_pa: bool = False
    # Skuggläget (den autonoma supportagenten, uppgift 6.1, app/ka/dirigent.py). AV som standard i
    # varje miljö. På: varje nytt varv skapas i skuggläget och går till och med granskarens utslag.
    # Ingenting publiceras, kundens status rörs inte, kunden får ingen händelse och ingen människa
    # aviseras; det som skulle ha publicerats sparas på varvet som koder och tal
    # (`ka_varv.skuggans_utfall`, migration 223). Läget står på varvet från starten, så att en
    # brytare som slås om mitt i ett varv inte ändrar det. Env: KA_SKUGGA.
    ka_skugga: bool = False
    # Människans väg utan skrivarbete (den autonoma supportagenten, uppgift 6.4,
    # app/ka/manniskans_vag.py). AV som standard i varje miljö. På: dirigentens runda läser commits
    # som bär ärendenumret genom GitHub-motparten när ärendet en människa tagit över är klart, och
    # adminens väg POST /api/admin/ka/manniskans-vag tar emot sessionens sammanfattning i koder och
    # filnamn. Båda skriver bara protokollets fält manniskans_vag (migration 225). Av: ingen läsning,
    # och vägen svarar 404. Env: KA_MANNISKANS_VAG_PA.
    ka_manniskans_vag_pa: bool = False
    # Kontrollen i main (den autonoma supportagenten, uppgift 8.2b, app/ka/kontroll_main.py). AV som
    # standard i varje miljö. Av: kundens ja slutar i varvläget lost med kundens status
    # i_development, som förut. På: kundens ja ger varvläget vantar_main (sju dagar på en människas
    # merge mot main), sedan kontroll_main (45 minuter), där granskaren ser kundens sida i main och
    # fem villkor prövas av kod. Bara då sätts kundens status i_main ("Ute i Snajp"); annars tar en
    # människa ärendet med kortet. Hör hemma i miljön där kunderna är. Env: KA_MAIN_PA.
    ka_main_pa: bool = False
    # Systemets kraschrapporter hos dirigenten (den autonoma supportagenten, uppgift 8.4,
    # app/ka/kraschrapporter.py). AV som standard i varje miljö. Av: dirigenten tar bara kundens
    # ärenden, som förut. På: den tar också appens egna kraschrapporter som bär kraschens spår,
    # efter kundens ärenden och den som kommit flest gånger först, högst samma tak per dygn som en
    # kund. Demoförfrågningar, stoppade utskick och övriga systemärenden tas aldrig. Slås på före
    # kundernas ärenden, miljö för miljö (checklistan i DEPLOY.md). Env: KA_KRASCHRAPPORTER_PA.
    ka_kraschrapporter_pa: bool = False
    # Bara kraschrapporterna (uppgift 8.4, planens ordning: först appens egna kraschrapporter, sedan
    # kundernas ärenden). AV som standard i varje miljö. Av: kundens ärenden tas som förut. På:
    # dirigenten tar inga nya kundärenden, bara kraschrapporter (med KA_KRASCHRAPPORTER_PA på); ett
    # kundärende som redan har ett varv drivs vidare till slutet. Env: KA_BARA_KRASCHRAPPORTER.
    ka_bara_kraschrapporter: bool = False
    # Grenen och versionen den här tjänsten är driftsatt ur. Railway sätter dem själv för en tjänst
    # som driftsätts ur GitHub; kontrollen i main läser dem (kontroll_main.miljons_version). Sätts
    # aldrig för hand. Env: RAILWAY_GIT_BRANCH, RAILWAY_GIT_COMMIT_SHA.
    railway_git_branch: str = ""
    railway_git_commit_sha: str = ""
    # Granskarsessionen (den autonoma supportagenten, uppgift 2.1, app/granskare/session.py).
    # AV som standard i varje miljö. Av: ingen biljett utfärdas, ingen löses in och ingen
    # sessionsnyckel godtas, också en som redan utfärdats. Slås på samtidigt i `api` och
    # `web` (samma namn, lib/snajp/granskare.ts). Env: GRANSKARE_PA.
    granskare_pa: bool = False
    # Fångsttjänsten som dirigenten anropar för ett ärendes sida (K3, app/ka/motparter.py:
    # riktig_fangst, tjänsten i granskare/). Adressen (http eller https, t.ex. Railways interna
    # adress) och den delade nyckeln, samma värde som tjänstens GRANSKARE_NYCKEL. Tomma i varje
    # miljö: utan dem, eller med GRANSKARE_PA av, anropas ingen fångst. Env: GRANSKARE_URL,
    # GRANSKARE_NYCKEL.
    granskare_url: str = ""
    granskare_nyckel: str = ""
    # Slutkontrollen i kundens vy (den autonoma supportagenten, uppgift 8.1b,
    # app/granskare/slutkontroll.py): förhandsmiljöns ursprung (http eller https), som granskaren
    # öppnar ärendets sida i innan kunden får "Redo att testa". Gäller bara med GRANSKARE_PA på.
    # Förhandsmiljön med kundens data (uppgift 8.1) finns inte än: tom i varje miljö, och tom går
    # varje slutkontroll till en människa i stället för till kunden. Env: KA_SLUTKONTROLL_URSPRUNG.
    ka_slutkontroll_ursprung: str = ""
    # Granskningar en runda av dirigenten högst startar (K3, app/ka/dirigent.py:
    # GRANSKNINGAR_PER_RUNDA). Resten tas nästa runda, äldst först. Under ett räknas som ett.
    # Env: GRANSKARE_PER_RUNDA.
    granskare_per_runda: int = 3
    # De proaktiva kontrollerna (den autonoma supportagenten, uppgift 2.8, app/jobs/proaktiva.py):
    # det som stod i systemet innan någon sa till blir systemärenden genom sorteringen. Egen
    # brytare, AV som standard i varje miljö, och jobbet startas bara när också GRANSKARE_PA är
    # på. Intervallet i sekunder mellan två rundor. Env: PROAKTIVA_PA, PROAKTIVA_SEKUNDER.
    proaktiva_pa: bool = False
    proaktiva_sekunder: int = 3600
    # Ingångarna (den autonoma supportagenten, fas 4). AV som standard i varje miljö. På:
    # avsändarens äkthet sparas med varje mottaget mejl (uppgift 4.1, app/email_pipeline/
    # akthet.py, migration 221). Av: mejlraden sparas som förut. Env: MEJLINGANG_PA.
    mejlingang_pa: bool = False
    # De servrar (authserv-id, t.ex. mx.google.com) vars översta rad Authentication-Results
    # får styrka en avsändare, kommaseparerade (fas 4, email_pipeline/akthet.py:styrkt_av).
    # Läses i ingest och i brons omprövning (email_pipeline/kundmejl.py). Tom som standard:
    # då räknas inget mejl som styrkt, och inget går genom bron; allt går den vanliga vägen.
    # Env: MEJLINGANG_BETRODDA.
    mejlingang_betrodda: str = ""
    # Snajps supportadress (uppgift 4.4, email_pipeline/sender.py:skicka_kundsvar): avsändaren
    # och svarsadressen på hjälpens svar till en kund som mejlat Snajp, t.ex.
    # "Snajp support <support@...>" eller bara adressen. Adressen står aldrig i koden. Tom eller
    # ogiltig = inget svar skickas och mejlet går till en människa i Att hantera; inget faller
    # tillbaka på en annan avsändare. Env: SNAJP_SUPPORTADRESS.
    snajp_supportadress: str = ""

    @field_validator("granskare_pa", "proaktiva_pa", "mejlingang_pa", "ka_maskning_pa", "ka_backend_pa", "ka_kunskap_pa",
                     "ka_skugga", "ka_main_pa", "ka_kraschrapporter_pa", "ka_bara_kraschrapporter",
                     "hjalp_lagesbild_utokad", "ka_pa", "ka_manniskans_vag_pa", mode="before")
    @classmethod
    def _granskare_som_webben(cls, varde: object) -> bool:
        """Bara `1` och `true` (oavsett versaler) är på, som i webben
        (lib/snajp/granskare.ts:granskarePa) och som SUPPORTATKOMST_KRAVS."""
        if isinstance(varde, bool):
            return varde
        return str(varde or "").strip().lower() in ("1", "true")

    @field_validator("ka_poll_sekunder", "ka_tak_ore_korning", "ka_tak_ore_manad", "ka_sakring_fel_i_rad",
                     "granskare_per_runda", "proaktiva_sekunder", mode="before")
    @classmethod
    def _heltal_eller_forvalet(cls, varde: object, info: ValidationInfo) -> object:
        """Ett tomt eller otolkbart värde blir förvalet och en varning med variabelns namn,
        aldrig värdet. Ett halvt värde ska stänga av eller lämna förvalet, inte fälla
        uppstarten. Undantaget är månadstaket: ett värde som står där men inte går att läsa
        räknas som 0, så att inga nya ärenden tas, i stället för att bli ett högre tak än den
        som skrev värdet menade."""
        if isinstance(varde, int) and not isinstance(varde, bool):
            return varde
        text = str(varde if varde is not None else "").strip()
        try:
            return int(text)
        except ValueError:
            namn = (info.field_name or "").upper()
            if text and info.field_name == "ka_tak_ore_manad":
                _logger.warning("%s är inget heltal: taket räknas som 0 och inga nya ärenden tas "
                                "förrän värdet är rättat.", namn)
                return 0
            forval = cls.model_fields[info.field_name].default
            _logger.warning("%s är tom eller inget heltal: förvalet %s används.", namn, forval)
            return forval

    # Email-pipeline
    inbox_poll_seconds: int = 0  # 0 = ingen bakgrundspolling (mock triggas manuellt)

    # Leads send_queue-schemaläggare (Del J). Samma mönster som
    # inbox_poll_seconds: 0 = av (ingen bakgrundstask), sätts explicit i
    # produktion. Håller test/dev-uppstart fri från överraskande bakgrundsjobb.
    send_queue_poll_seconds: int = 0
    # Sändaren för GODKÄNDA utkast (2026-10-07, app/leads/scheduler.
    # run_godkand_sandare): skickar bara det en människa godkänt i
    # granskningskön och som väntat på sändfönstret. Startar bara när den
    # fulla schemaläggaren ovan är avstängd (den hanterar godkända själv).
    # 0 stänger av.
    godkanda_utskick_sekunder: int = 60
    auto_send_min_confidence: float = 0.75
    imap_host: str = ""  # t.ex. imap.gmail.com eller outlook.office365.com
    imap_user: str = ""
    imap_password: str = ""  # Gmail: app-lösenord; Outlook: app-lösenord/IMAP-auth
    imap_folder: str = "INBOX"
    # En brevlåda utan UID-märke (första synken efter migration 150, eller när
    # servern bytt UIDVALIDITY) hämtar olästa plus allt från så här många dagar
    # bakåt. Redan sparade mejl faller som dubletter; de som en människa öppnat
    # utan att Snajp fått dem kommer in märkta och utan utkast. 0 = bara olästa.
    imap_tillbakablick_dagar: int = 7
    # XOAUTH2 är förstahandsvalet för Gmail. Refresh-token ger nya kortlivade
    # access-tokens; inga access-tokens sparas i env eller databas.
    imap_oauth_client_id: str = ""
    imap_oauth_client_secret: str = ""
    imap_oauth_refresh_token: str = ""
    imap_oauth_token_url: str = "https://oauth2.googleapis.com/token"

    # Kvittohanteraren: mejlkontot agenten läser kvitton ur. Samma mönster som
    # IMAP-kopplingen ovan — refresh-token i miljön, aldrig i databasen, och
    # samtycket fångas med scripts/kvitto_oauth.py. "mock" är demoinkorgen
    # (kvitton/mejl.py) och är läget för demo, lokal stack och testresor.
    kvitto_mejl_leverantor: str = ""  # "" = ingen koppling | mock | gmail | microsoft
    kvitto_mejl_adress: str = ""
    # VEMS inkorg det är: tenant-id (uuid). Kopplingen är per deployment, men
    # inkorgen tillhör EN kund — utan det här fältet hade varje tenant i
    # miljön kunnat skanna samma inkorg. Riktiga leverantörer (gmail,
    # microsoft) kräver fältet och svarar annars "ingen koppling"; mocken
    # gäller alla tenants när fältet är tomt (den bär bara påhittade mejl).
    kvitto_mejl_tenant: str = ""
    kvitto_oauth_client_id: str = ""
    kvitto_oauth_client_secret: str = ""
    kvitto_oauth_refresh_token: str = ""
    # "auto" = modellen när nyckel finns; "deterministisk" tvingar regexläsaren
    # (kvitton/tolkning.py) — testsvitens och den lokala stackens läge.
    kvitto_tolkning: str = "auto"
    # Kvittohanterarens grundprompt (agent-core/prompts/kvittohanterare-
    # systemprompt.md): {{BOKFÖRINGSPROGRAM}} och {{DAGAR_FÖRFALLO_VARNING}}.
    # Tomt program => "sitt eget bokföringsprogram".
    kvitto_bokforingsprogram: str = ""
    kvitto_dagar_forfallo_varning: int = 7

    # Publik bas-URL för länkar som hamnar i utgående mejl (idag bara
    # avregistreringslänken). MÅSTE peka på Next-appen, inte på det här API:t —
    # det är Next som renderar /avregistrera/<token>.
    #
    # Tom => `app/leads/utskicksfot.py` kan inte bygga en fungerande länk, och
    # då blockerar send_guard regel 2 utskicket. Det är rätt utfall: ett
    # kallmejl med en trasig avregistreringslänk är värre än inget kallmejl.
    #
    # BÅDA namnen läses (granskningsfynd 2026-09-20): Railway, DEPLOY.md och
    # handoffs har hela tiden sagt PUBLIC_BASE_URL, men fältnamnet mappar till
    # PUBLIK_BAS_URL — så den satta variabeln lästes aldrig, foten kunde inte
    # byggas och varje utskick hade blockerats med ett fel som pekade på
    # bolagsuppgifterna i stället för på URL:en. Aliaset gör den deployade
    # verkligheten giltig; ta inte bort någon av formerna utan att också byta
    # namnet i Railway och i DEPLOY.md.
    publik_bas_url: str = Field(
        "", validation_alias=AliasChoices("PUBLIK_BAS_URL", "publik_bas_url", "PUBLIC_BASE_URL")
    )

    # Flytta till main (plan del E, app/api/admin_flytt.py): HMAC-nyckeln delas
    # av main och development (sätts med scripts/keys.py, aldrig i koden);
    # målet (mains api-URL) sätts bara i development. Tomt = vägen stängd.
    flytt_nyckel: str = Field("", validation_alias=AliasChoices("FLYTT_NYCKEL", "flytt_nyckel"))
    flytt_mal_url: str = Field("", validation_alias=AliasChoices("FLYTT_MAL_URL", "flytt_mal_url"))

    # Synkflytten steg 9 (app/api/drift.py): PR-kontrollen läser liggarens
    # versioner över HTTPS med den här smala nyckeln i stället för att ansluta
    # till databasen. Tomt = endpointen svarar 404.
    schema_lasnyckel: str = Field("", validation_alias=AliasChoices("SCHEMA_LASNYCKEL", "schema_lasnyckel"))

    # SMTP-uppgifterna för snajpsupport@gmail.com. ETT konto för HELA
    # plattformen — det här är prioriterade mejl till OSS, inte kundutskick,
    # och har ingenting med per-tenant-avsändare att göra (se
    # app/notifications/prioriterat_mejl.py).
    #
    # Variabelnamnen behålls trots att modulen bytt namn: de sitter i Railway
    # och i DEPLOY.md, och att döpa om dem är en driftändring — inte en
    # omdöpning i koden.
    #
    # Lösenordet är INTE kontolösenordet. Ett Gmail med tvåstegsverifiering kan
    # inte logga in på SMTP med det; det kräver ett app-specifikt lösenord.
    # Sätts i Railway av en människa, samma sorts post som OPENAI_API_KEY i
    # docs/JURIDIK_ATGARDER.md.
    #
    # Ligger HÄR och inte i en `os.getenv` inne i modulen, och det är inte
    # kosmetika: pydantic-settings läser snajp-support/.env utan att exportera
    # något till os.environ, så en direktläsning hade sett värdena i Railway
    # men aldrig lokalt. Tomt => inga mejl skickas, och modulen loggar i stället.
    internlarm_smtp_anvandare: str = ""
    internlarm_smtp_losenord: str = ""

    # KUNDVÄND utgående SMTP — sändvägen för leads-utskick och godkända
    # supportsvar (app/leads/send_provider.py, app/email_pipeline/sender.py).
    # Skild från internlarmet ovan av samma skäl som prioriterat_mejl.py
    # skriver ut: de två vägarna får aldrig dela konto eller egenskaper.
    #
    # ETT konto för hela plattformen i v1 ("utskick från kundens egen domän"
    # är Del F och kräver per-tenant-credentials som inte är modellerade).
    # Alla tre första måste vara satta för att SmtpMailer ska väljas —
    # halvsatt räknas som osatt, precis som för internlarmet.
    #
    # Port 465 betyder implicit TLS (SMTP_SSL), allt annat STARTTLS.
    # Lösenordet är ett app-lösenord, inte kontolösenordet. Sätts i Railway
    # av en människa (CLAUDE.md-undantaget), aldrig i en fil som deployas.
    smtp_host: str = ""  # t.ex. smtp.gmail.com
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    # Avsändaradress i From:. Tom => smtp_user. Visningsnamnet är valfritt.
    smtp_from: str = ""
    smtp_from_name: str = ""

    # Vilken KANAL utskicken går genom: "smtp" eller "resend".
    #
    # VARFÖR VALET FINNS: hostingplattformarna blockerar utgående SMTP på sina
    # billiga planer. Render gjorde det 2026-07-30 (commit 0d3ac1d, felet syntes
    # som "[Errno 101] Network is unreachable" först i det skarpa testet), och
    # Railway blockerar portarna 25/465/587/2525 på Free, Trial och Hobby —
    # bara Pro och uppåt släpper igenom. Projektet ligger på trial.
    #
    # Resend skickar över vanlig HTTPS och berörs därför inte alls. Det är inte
    # ett kringgående av en spärr: spärren finns för att skydda plattformens
    # IP-rykte mot skräppost, och en avsändare med verifierad domän och DKIM är
    # precis vad den vill se i stället.
    #
    # Tomt värde => härleds: finns RESEND_API_KEY väljs resend, annars smtp.
    # Att inte tvinga fram en explicit inställning gör att en satt nyckel
    # räcker för att sändvägen ska börja fungera.
    email_provider: str = ""
    resend_api_key: str = ""

    # Kundernas avsändare (planen 2026-12-04 P2, app/leads/avsandare.py).
    # Domänens namn står ALDRIG i koden: det läses härifrån.
    #
    # SNAJP_AVSANDARDOMAN: domänen för kundernas Snajp-adresser
    # (<kund>@<domänen>), verifierad hos mejlleverantören. Tom = valet
    # Snajp-adress är inte tillgängligt, inga Snajp-adresser skapas och ett
    # utskick som skulle gått därifrån stoppas med kravet Avsändare saknas.
    # Inget faller tillbaka på plattformens adress (INV-AVS-001).
    snajp_avsandardoman: str = ""
    # SNAJP_SVARSDOMAN: domänen i svarsadresserna (<kod>@<domänen>). Tom =
    # svar.<avsändardomänen>.
    snajp_svarsdoman: str = ""
    # Brevlådan hos Snajp som tar emot allt på svarsdomänen
    # (email_pipeline/svarsmottagning.py). Saknas någon av värd, användare och
    # lösenord är mottagningen AV: då sätts aldrig en svarsadress med kod,
    # eftersom svaren hade försvunnit.
    snajp_svar_imap_host: str = ""
    snajp_svar_imap_user: str = ""
    snajp_svar_imap_password: str = ""
    # SNAJP_ADRESS_DAGSTAK: gemensamt tak per svensk kalenderdag för alla
    # kunders utskick från Snajp-adresser (tillägg A punkt 8: en ny domän har
    # inget rykte). Lågt de första veckorna. 0 = inga utskick från
    # Snajp-adresser.
    snajp_adress_dagstak: int = 50
    # SNAJP_EGEN_AVSANDARE: avsändaren för Snajps eget konto (SNAJP_TENANT_ID)
    # och bara det, t.ex. "Sebastian Bergman <sebastian@snajp.se>". Alla Snajps
    # utskick går därifrån, via Resend på plattformens verifierade domän, vem
    # som än skrev eller godkände dem (Anton 2026-12-10). Ingen kund kan få den
    # (avsandare.plattformens_egen). Tom = Snajps konto väljer som en kund.
    snajp_egen_avsandare: str = ""
    resend_webhook_secret: str = ""

    # Integrationer och kanaler (bd snipe-36u): kundernas API-nycklar, MCP-
    # tokens och kanalhemligheter krypteras med den här nyckeln innan de
    # sparas. Fernet-nyckel (urlsafe base64, 32 byte). Kommaseparerad lista
    # för rotation: den FÖRSTA krypterar, alla dekrypterar. Tom i en miljö med
    # riktig kunddata = hemligheter går inte att spara (se
    # app/integrationer/hemligheter.py) — hellre ett tydligt fel vid
    # konfigureringen än en klartextnyckel i databasen.
    integration_nyckel: str = ""
    # Kalenderkopplingen (planen 2026-12-04, del F, app/kalender/). Klienterna
    # hos Microsoft (Entra) och Google (Cloud) för BACKENDENS del av flödet:
    # bytet av kod mot nycklar och förnyelsen. Hemligheterna finns bara här,
    # aldrig i webben (DEPLOY.md § Kalenderkopplingen). Tomt id = leverantören
    # erbjuds inte. Återanropet är PUBLIK_BAS_URL + /api/kalender/aterkomst/<leverantör>.
    kalender_microsoft_klient_id: str = ""
    kalender_microsoft_klienthemlighet: str = ""
    kalender_google_klient_id: str = ""
    kalender_google_klienthemlighet: str = ""
    # Inkorgen med inloggning hos Google eller Microsoft (Buddy 2026-12-08,
    # app/email_pipeline/inkorg_oauth.py): kunden loggar in i stället för att
    # skapa ett app-lösenord, och utskicken går FRÅN inkorgens adress genom
    # Gmail API eller Microsoft Graph (HTTPS; Railway släpper inte ut SMTP).
    # Tomt id och hemlighet = samma klient som kalendern (KALENDER_*), så att
    # en registrering hos leverantören räcker. Återanropet är
    # PUBLIK_BAS_URL + /api/inkorg/aterkomst/<google|microsoft>.
    inkorg_google_klient_id: str = ""
    inkorg_google_klienthemlighet: str = ""
    inkorg_microsoft_klient_id: str = ""
    inkorg_microsoft_klienthemlighet: str = ""
    # En inkorg kopplad med app-lösenord (Gmail, iCloud, Loopia …) skickar
    # från sin egen adress över SMTP bara när den här är satt. Railway
    # blockerar utgående SMTP på allt under Pro (uppmätt 2026-12-08 med
    # /api/admin/sandvag i båda miljöerna): sätt den först när
    # sandvag svarar smtp_mojligt=true.
    inkorg_smtp_sandning: bool = False
    # Den påhittade leverantören (app/kalender/pahittad.py): lokalt och i
    # testsviten ("1" eller "true"). Gäller aldrig i en miljö med riktig
    # kunddata, vad som än står här. Text och inte bool, så att ett tomt värde
    # (testsvitens conftest) betyder av i stället för ett startfel.
    kalender_pahittad: str = ""
    # Den här tjänstens EGEN publika adress — dit Meta, Slack och Microsoft
    # skickar kanalernas webhooks (app/api/kanaler.py). Railway sätter
    # RAILWAY_PUBLIC_DOMAIN själv; API_PUBLIK_URL vinner om den är satt.
    # Används bara för att VISA webhookadressen i portalen — inget anrop
    # beror på den.
    api_publik_url: str = ""
    railway_public_domain: str = ""

    # CORS: kommaseparerade origins som får anropa API:t direkt från en
    # webbläsare. Tom = av, vilket räcker för vår egen frontend — Next-proxyn
    # anropar backenden server-side, så webbläsaren träffar aldrig den här
    # tjänsten. Behövs den dag en kund vill anropa API:t från sin egen webbapp.
    allowed_origins: str = ""

    # AVSIKTLIGHETSGRIND — inte en säkerhetsmekanism. Se scripts/unlock_skills.py.
    #
    # Nyckeln hindrar ingen angripare: vem som helst med repo-write kan redigera
    # agent-core/skills/ direkt. Vad den hindrar är att ett MISSTAG eller en
    # AUTONOM AGENTKÖRNING regenererar manifestet eller publicerar skills till
    # databasen, eftersom värdet bara finns i snajp-support/.env på en enda
    # maskin och aldrig i Render/Vercel. Skriv aldrig om den här kommentaren
    # till något som låter som access control.
    snajp_skill_unlock_key: str = ""

    # "filesystem" | "db" — varifrån agent-core/skills/ läses (se agentcore/registry.py).
    # DEFAULT filesystem i ALL miljö. DB-spegeln är en granskningspost över vilken
    # text en agent_runs-rad producerades ur, inte en uppdateringskanal: kan DB:n
    # leverera text containern inte har på disk är git bara källa till sanning i
    # intentionen. Ingen driftkonfiguration ska sätta SKILL_SOURCE (INV-DEPLOY-001).
    skill_source: str = "filesystem"

    @model_validator(mode="after")
    def _default_model_for_provider(self) -> "Settings":
        """Undvik footgun: ett gpt-modellnamn mot en icke-OpenAI-endpoint.

        DeepSeek och Gemini svarar båda 404 på "gpt-4o-mini" — ett fel som
        syns först vid första riktiga anropet, alltså hos en kund. `MODEL`
        får fortfarande sätta något annat; det här gäller bara när defaulten
        lämnats orörd.
        """
        if self.model.startswith("gpt-"):
            # 1M kontext, 384K output, $0.14/$0.28 per 1M token — se plan-dokumentet.
            if self.llm_provider == "deepseek":
                self.model = "deepseek-v4-flash"
            # Samma modellnamn som vision-sidovagnen redan använder mot samma
            # endpoint (se vision_model ovan) — alltså ett namn som är prövat
            # i den här kodbasen, inte ett gissat.
            elif self.llm_provider == "gemini":
                self.model = self.vision_model
        return self

    def active_llm_key(self) -> str:
        """Nyckeln som hör till den valda providern.

        VARFÖR EN KARTA OCH INTE EN IF-KEDJA MED FALLBACK: den tidigare
        versionen slutade med `return self.openai_api_key`, alltså returnerade
        den OpenAI-nyckeln för VARJE värde som inte var "deepseek". Ett
        felstavat eller okänt providernamn gav då en tom nyckel, och en tom
        nyckel är simuleringsläge — tjänsten startade, rapporterade sig frisk
        och slutade tyst använda AI.

        Det hände skarpt 2026-08-24: LLM_PROVIDER sattes till "gemini", ett
        värde koden inte kände till, och development svarade
        `mode: simulation` med regelmotorn i stället för agenten. Ingen
        deploy föll, ingenting larmade.

        Nu är okända värden ett FEL (se llm_provider_fault), och den här
        funktionen svarar tomt bara för en provider som saknar sin nyckel.
        """
        return {
            "openai": self.openai_api_key,
            "deepseek": self.deepseek_api_key,
            "gemini": self.gemini_api_key,
        }.get(self.llm_provider, "")

    def aktiv_miljo(self) -> str:
        """Miljönamnet, normaliserat. Tom sträng = okänd."""
        return (self.environment or self.railway_environment_name or "").strip().lower()

    def har_riktig_kunddata(self) -> bool:
        """Om den här processen kan nå riktiga personuppgifter.

        ## Varför den inte längre bara läser miljönamnet

        Den gjorde det fram till 2026-08-24, och motiveringen var att "Railway
        sätter ALLTID RAILWAY_ENVIRONMENT_NAME, så miljönamnet är aldrig okänt
        där". Det var sant och ändå fel, för det antog att Railway är den enda
        värden.

        Det är den inte. Två Render-tjänster från den gamla stacken låg kvar
        levande, deployade automatiskt vid varje push till `main` och
        `development`, och startade med `provider=deepseek` mot en riktig
        Postgres. På Render finns ingen RAILWAY_ENVIRONMENT_NAME, så
        miljönamnet var tomt, så spärren tolkade det som utveckling och släppte
        igenom. Den gren av villkoret som var tänkt att skydda en lokal körning
        skyddade i stället en bortglömd produktionsyta från att bli upptäckt.

        ## Regeln nu: databasen avgör, inte värdnamnet

        En riktig databas är det som gör data riktig. En process som kan öppna
        en REMOTE databas kan nå riktiga personuppgifter, oavsett vem som kör
        den och vad miljön råkar heta.

        Undantaget är en databas på loopback — `scripts/lokal_stack.py` kör mot
        127.0.0.1, och den stacken är tom och syntetisk. Det undantaget är
        smalt med flit: det gäller adressen, inte en flagga någon kan sätta.

        Tre utfall:

          * Känt miljönamn ur MILJOER_MED_KUNDDATA  -> riktig data
          * Databas som INTE är loopback            -> riktig data
          * Ingen databas, eller loopback           -> syntetisk

        Testsviten sätter tom DATABASE_URL (tests/conftest.py) och faller
        därför i tredje fallet, som förut.
        """
        if self.aktiv_miljo() in MILJOER_MED_KUNDDATA:
            return True
        return bool(self.database_url) and not _ar_loopback(self.database_url)

    def llm_provider_fault(self) -> str | None:
        """Varför den valda LLM-providern inte får användas här, eller None.

        VARFÖR SPÄRREN FINNS: DeepSeek behandlar det som skickas till modellen
        i Kina. Allt som går genom agenten är kundens kundmejl — namn,
        adresser, ärendetext — och en tredjelandsöverföring dit kräver SCC,
        en överföringskonsekvensbedömning och ett uttryckligt villkor i
        PUB-avtalet. Inget av det finns 2026-08-24.

        VARFÖR DEN KRASCHAR I STÄLLET FÖR ATT VARNA: en varning i en logg som
        ingen läser är ingen spärr. Det fel den här spärren finns för att
        fånga — en felaktig `LLM_PROVIDER` i en Railway-miljö — ger annars en
        tjänst som ser fullt frisk ut medan varje ärende skickas utomlands.
        Ett dött bygge upptäcks inom minuter; en tyst överföring upptäcks vid
        en tillsyn.

        DeepSeek får fortfarande köras lokalt och i testsviten, mot
        MemoryStorage och syntetiska fixtures. Det är där den hör hemma.

        Vill vi ta tillbaka DeepSeek i drift är det ett AVTALSBESLUT, inte ett
        kodbeslut: SCC, TIA, PUB-villkor och information till kunden. Ändra
        inte den här funktionen för att komma runt det.
        """
        if self.llm_provider not in KANDA_PROVIDERS:
            return (
                f"LLM_PROVIDER={self.llm_provider!r} är inte ett providernamn "
                f"koden känner till. Välj ett av: {', '.join(KANDA_PROVIDERS)}. "
                f"Utan den här kontrollen hade tjänsten startat med en tom "
                f"nyckel och tyst gått ner i simuleringsläge — den hade svarat "
                f"kunder med regelmotorn i stället för med agenten, och "
                f"ingenting hade larmat."
            )

        modellens_provider = provider_for_model(self.model)
        if modellens_provider is not None and modellens_provider != self.llm_provider:
            return (
                f"MODEL={self.model!r} är en {modellens_provider}-modell, men "
                f"LLM_PROVIDER={self.llm_provider!r}. Anropet går till "
                f"{self.llm_provider}s endpoint med ett modellnamn som inte finns "
                f"där, och svaret blir 404 på VARJE förfrågan — medan "
                f"hälsokontrollen rapporterar 'live', eftersom en nyckel finns. "
                f"Sätt MODEL till en {self.llm_provider}-modell, eller ta bort "
                f"variabeln och låt koden välja default."
            )

        # Stegmodellerna går genom samma klient som MODEL, och bildmodellen
        # alltid till Gemini (get_vision_client). Ett namn från fel leverantör
        # ger 404 först i det steget, alltså hos en kund, så det fälls här av
        # samma skäl som MODEL (2026-11-18, inför bytet från gemini-2.5).
        for falt, vantad in (
            ("leads_draft_model", self.llm_provider),
            ("leads_humanizer_model", self.llm_provider),
            ("iris_profil_model", self.llm_provider),
            ("kvitto_model", self.llm_provider),
            ("vision_model", "gemini"),
        ):
            varde = getattr(self, falt)
            faltets_provider = provider_for_model(varde)
            if faltets_provider is not None and faltets_provider != vantad:
                return (
                    f"{falt.upper()}={varde!r} är en {faltets_provider}-modell, men "
                    f"anropet går till {vantad}. Svaret blir 404 i varje sådant "
                    f"steg. Sätt en {vantad}-modell, eller ta bort variabeln."
                )

        if self.llm_provider == "deepseek" and self.har_riktig_kunddata():
            return (
                f"LLM_PROVIDER=deepseek är inte tillåtet här. {self._varfor_riktig_data()} DeepSeek "
                f"behandlar prompten i Kina, och vi har varken SCC, "
                f"överföringsbedömning eller PUB-villkor på plats. "
                f"Sätt LLM_PROVIDER=gemini med GOOGLE_SERVICE_ACCOUNT_JSON (Vertex AI i EU), "
                f"eller stäng av tjänsten om den inte ska köra alls."
            )

        # INV-DATA-006: OpenAI står inte i underbiträdesförteckningen och är
        # inte godkänt för kunddata (leverantörsgranskningen 2026-11-17).
        # `openai` är också standardvärdet, så en riktig miljö som glömt
        # LLM_PROVIDER fångas här i stället för att tyst skicka till USA.
        if self.llm_provider == "openai" and self.har_riktig_kunddata():
            return (
                f"LLM_PROVIDER=openai är inte tillåtet här (det är också "
                f"standardvärdet när variabeln saknas). {self._varfor_riktig_data()} "
                f"OpenAI behandlar prompten i USA, står inte i "
                f"underbiträdesförteckningen och har varken PUB-villkor eller "
                f"överföringsbedömning. Att släppa in OpenAI i drift är ett "
                f"avtalsbeslut, inte ett kodbeslut. Sätt LLM_PROVIDER=gemini med "
                f"GOOGLE_SERVICE_ACCOUNT_JSON (Vertex AI i EU) och deploya om."
            )

        # INV-DATA-006: behandlingen stannar i EU. En region eller bas-URL som
        # pekar ut ur EU hade annars flyttat varje kundmejl utan att något
        # larmade. Läser värdena som de står, och ett osatt värde betyder
        # kodens standardvärde, som står på listan.
        if self.har_riktig_kunddata():
            utanfor = [
                r
                for r in dict.fromkeys(
                    [
                        *self.vertex_regioner(),
                        self.inbaddningsregion(),
                        self.bildregion(),
                        self.utkastregion(),
                        self.kvittoregion(),
                    ]
                )
                if not ar_eu_region(r)
            ]
            if utanfor:
                return (
                    f"Vertex-regionen {', '.join(utanfor)} ligger inte i EU "
                    f"(GOOGLE_CLOUD_REGION={self.google_cloud_region!r}, "
                    f"VERTEX_RESERVREGIONER={self.vertex_reservregioner!r}, "
                    f"VERTEX_INBADDNING_REGION={self.vertex_inbaddning_region!r}, "
                    f"VERTEX_BILD_REGION={self.vertex_bild_region!r}, "
                    f"VERTEX_UTKAST_REGION={self.vertex_utkast_region!r}, "
                    f"VERTEX_KVITTO_REGION={self.vertex_kvitto_region!r}). "
                    f"{self._varfor_riktig_data()} Kunddata får bara behandlas i EU. "
                    f"Tillåtna regioner: {', '.join(VERTEX_EU_REGIONER)}. Rätta "
                    f"variabeln, eller ta bort den så gäller standardvärdet, och "
                    f"deploya om."
                )
            if self.llm_base_url and not bas_url_tillaten(self.llm_base_url):
                return (
                    f"LLM_BASE_URL pekar på {urlsplit(self.llm_base_url).hostname or 'en okänd värd'}, "
                    f"som inte är en Vertex-värd i EU. {self._varfor_riktig_data()} "
                    f"LLM_BASE_URL går före all regionlogik, så chatten hade gått "
                    f"dit. Ta bort variabeln (koden härleder adressen ur "
                    f"GOOGLE_CLOUD_REGION) och deploya om."
                )

        # INV-DATA-004: utan läsbart servicekonto faller Gemini tillbaka på
        # Google AI Studio (GEMINI_API_KEY) — ingen EU-bunden behandling, och
        # på gratisnivån får Google använda innehållet. Samma gräns och samma
        # skäl att krascha som DeepSeek-spärren ovan.
        if self.llm_provider == "gemini" and self.har_riktig_kunddata() and not self.servicekonto_lasbart():
            if self.google_service_account_json:
                vad = (
                    "GOOGLE_SERVICE_ACCOUNT_JSON är satt men går inte att läsa "
                    "(JSON, project_id, client_email eller private_key saknas)."
                )
            else:
                vad = "GOOGLE_SERVICE_ACCOUNT_JSON saknas."
            return (
                f"LLM_PROVIDER=gemini utan servicekonto är inte tillåtet här. {vad} "
                f"{self._varfor_riktig_data()} Utan servicekontot går chatt, "
                f"bildbeskrivning, embeddings och sökning till Google AI Studio "
                f"med GEMINI_API_KEY, och AI Studio får inte bära kunddata: "
                f"behandlingen är inte bunden till EU, och på gratisnivån får "
                f"Google använda innehållet. Sätt GOOGLE_SERVICE_ACCOUNT_JSON till "
                f"servicekontots hela JSON-fil (python scripts/keys.py --key "
                f"GOOGLE_SERVICE_ACCOUNT_JSON) och deploya om."
            )
        return None

    def _varfor_riktig_data(self) -> str:
        """Skälet formuleras efter VAD som gjorde datan riktig, inte som en
        generisk rad. Meddelandet är det enda någon läser när en deploy dör
        23:01, och "miljön ''" besvarar inte frågan varför."""
        if self.aktiv_miljo() in MILJOER_MED_KUNDDATA:
            return f"Miljön '{self.aktiv_miljo()}' bär eller speglar riktig kunddata."
        return (
            f"Miljönamnet är okänt, men DATABASE_URL pekar på en databas "
            f"som inte kör på den här maskinen ({_vard_ur_dsn(self.database_url)}). "
            f"En process som kan öppna en fjärrdatabas kan nå riktiga "
            f"personuppgifter, oavsett vilken värd den kör på — det var "
            f"precis så den bortglömda Render-stacken kunde köra DeepSeek "
            f"mot skarp data utan att någon spärr sa ifrån."
        )

    def mejlingang_betrodda_servrar(self) -> frozenset[str]:
        """MEJLINGANG_BETRODDA som en mängd authserv-id, utan blanksteg och i gemener.
        Tom mängd = ingen server är betrodd (akthet.styrkt_av godtar då ingen rad)."""
        return frozenset(
            s.strip().lower() for s in (self.mejlingang_betrodda or "").split(",") if s.strip()
        )

    def vertex_regioner(self) -> list[str]:
        """Huvudregionen följd av reservregionerna, utan dubbletter."""
        reserv = [r.strip() for r in (self.vertex_reservregioner or "").split(",") if r.strip()]
        return list(dict.fromkeys([self.google_cloud_region, *reserv]))

    def inbaddningsregion(self) -> str:
        """Regionen för inbäddningarna: VERTEX_INBADDNING_REGION, annars
        huvudregionen (se fältet)."""
        return (self.vertex_inbaddning_region or "").strip() or self.google_cloud_region

    def bildregion(self) -> str:
        """Regionen för bildanropen: VERTEX_BILD_REGION, annars huvudregionen
        (se fältet)."""
        return (self.vertex_bild_region or "").strip() or self.google_cloud_region

    def utkastregion(self) -> str:
        """Regionen för Iris utkast och humanizer: VERTEX_UTKAST_REGION,
        annars huvudregionen (se fältet)."""
        return (self.vertex_utkast_region or "").strip() or self.google_cloud_region

    def kvittoregion(self) -> str:
        """Regionen för kvittohanterarens modellanrop: VERTEX_KVITTO_REGION,
        annars huvudregionen (se fältet)."""
        return (self.vertex_kvitto_region or "").strip() or self.google_cloud_region

    def kvittomodell(self) -> str:
        """Kvittohanterarens modell: KVITTO_MODEL, annars MODEL (se fältet)."""
        return (self.kvitto_model or "").strip() or self.model

    def servicekonto_lasbart(self) -> bool:
        """Om GOOGLE_SERVICE_ACCOUNT_JSON går att använda mot Vertex: JSON med
        de fält som `agent/llm.py` och google-auth läser. Ringer aldrig Google."""
        try:
            info = json.loads(self.google_service_account_json or "")
        except ValueError:
            return False
        return isinstance(info, dict) and all(
            isinstance(info.get(falt), str) and info.get(falt)
            for falt in ("project_id", "client_email", "private_key")
        )

    def master_key_fault(self) -> str | None:
        """Varför masternyckeln inte duger här, eller None.

        Fältets default (`snajp_master_dev_key_change_me`) är incheckad i
        repot och accepteras rakt av i `deps.require_master_key` — och bakom
        just den nyckeln ligger HELA `/api/admin/*`, alltså cross-tenant-
        läsning av varje kunds data. En miljö som glömt sätta
        `SNAJP_MASTER_API_KEY` hade alltså stått med en publikt nåbar
        admin-yta vars lösenord står på GitHub.

        Samma gräns som `har_riktig_kunddata`: en process utan databas kan
        inte läcka kunddata och får behålla dev-defaulten (lokal körning,
        testsviten, MemoryStorage). En process MED databas vägrar starta —
        av samma skäl som dataskyddsspärren kraschar i stället för att varna.
        """
        if self.database_url and self.snajp_master_api_key == "snajp_master_dev_key_change_me":
            return (
                "SNAJP_MASTER_API_KEY är inte satt — masternyckeln står kvar på "
                "den incheckade dev-defaulten, och den låser upp hela "
                "/api/admin/* mot en databas med riktig kunddata. Sätt en egen "
                "nyckel i miljön (python scripts/keys.py) och deploya om."
            )
        return None

    def llm_key_fault(self) -> str | None:
        """Varför nyckeln inte går att använda, eller None.

        Ett API-nyckelvärde går i HTTP-huvudet `Authorization: Bearer <nyckel>`,
        och huvudvärden är per definition ASCII. En nyckel med ett tecken över
        127 kraschar därför inte hos leverantören utan INNE i http-klienten,
        långt efter att tjänsten rapporterat sig frisk.

        Det hände skarpt: /health/ready svarade "LLM-nyckel hittad — riktig
        agent aktiv", och första riktiga körningen föll på
        `'ascii' codec can't encode character 'à' in position 7` — position 7
        är första tecknet efter "Bearer ". Trovärdigt men fel, alltså samma
        klass av fel som migration 029 fick städa upp.
        """
        # Vertex AI använder OAuth2-tokens som genereras vid runtime — ingen
        # statisk nyckel att kontrollera.
        if self.llm_provider == "gemini" and self.google_service_account_json:
            return None
        key = self.active_llm_key() or ""
        if not key:
            return None  # ingen nyckel alls är simuleringsläge, inte ett fel
        bad = next((i for i, ch in enumerate(key) if ord(ch) > 127), None)
        if bad is not None:
            return (
                f"LLM-nyckeln innehåller ett tecken utanför ASCII (position {bad}). "
                f"Den kan inte skickas i ett Authorization-huvud och varje "
                f"agentanrop kommer att falla. Sätt om nyckeln."
            )
        return None

    def embedding_faults(self) -> list[str]:
        """Vad som gör embeddings oanvändbara just nu. Tom lista = inget känt fel.

        Embeddings är en EGEN kedja: annan leverantör, annan nyckel, annan
        modell. `mode: live` mäter LLM-nyckeln och säger ingenting om den här —
        och två gånger nu har kedjan varit helt trasig medan hälsokontrollen
        rapporterat allt grönt:

          * Gemini-API:t var inte aktiverat på Google-projektet → 403, och noll
            av 159 KB-artiklar fick en vektor.
          * `EMBEDDING_MODEL` stod på `text-embedding-3-small` — ett OpenAI-namn
            — mot Geminis endpoint → 404.

        Kontrollen läser NAMN och nyckel, den ringer aldrig leverantören. En
        hälsokontroll som kostar pengar per pollning blir avstängd, och då mäter
        den ingenting alls.

        Att sakna nyckel är INTE ett fel här: fulltext-fallbacken är en giltig
        driftform. Det som rapporteras är konfiguration som ser rätt ut men inte
        kan fungera.
        """
        fel: list[str] = []
        key = self.embedding_api_key or self.gemini_api_key
        if not key:
            return fel  # medveten fulltext-drift, inte ett fel

        # Modellnamnet måste höra till leverantören nyckeln pekar på. Gemini
        # svarar 404 på ett OpenAI-namn, och felet syns först när någon skriver
        # en KB-artikel.
        if self.embedding_model.startswith("text-embedding-"):
            fel.append(
                f"EMBEDDING_MODEL={self.embedding_model} är ett OpenAI-namn, men "
                "embeddings går mot Gemini. Varje anrop svarar 404 och "
                "kunskapsbasen sparas utan vektorer."
            )

        bad = next((i for i, ch in enumerate(key) if ord(ch) > 127), None)
        if bad is not None:
            fel.append(
                f"Embeddings-nyckeln innehåller ett tecken utanför ASCII "
                f"(position {bad}) och kan inte skickas i ett huvud."
            )
        return fel

    def is_simulation(self) -> bool:
        # Vertex AI: service account JSON räcker — ingen separat API-nyckel krävs.
        if self.llm_provider == "gemini" and self.google_service_account_json:
            return False
        # Samma platshållar-heuristik som app/api/email-studio/route.ts i Next-appen.
        key = self.active_llm_key() or ""
        # En trasig nyckel räknas som ingen nyckel. Alternativet är att tjänsten
        # påstår sig vara live och faller på första riktiga anropet — ett läge
        # som ser friskt ut i varje kontroll utom den som kostar en kund.
        if self.llm_key_fault():
            return True
        return len(key) < 20 or "..." in key or "din-" in key


@lru_cache
def get_settings() -> Settings:
    return Settings()
