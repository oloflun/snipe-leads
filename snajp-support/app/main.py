"""Snajp-Support — headless AI-kundtjänstbackend.

Arkitekturen följer jawwad-ali/ai-customer-support-agent: FastAPI som tunt
HTTP-lager, agentloop via OpenAI Agents SDK, Postgres/pgvector som CRM +
semantisk kunskapsbas, async jobb med 202 + polling. Utan databas/Redis/nyckel
degraderar tjänsten gracefully till in-memory + simuleringsläge.
"""

import logging
import os
from contextlib import asynccontextmanager
from functools import partial

from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware

import asyncio

from .api import (
    admin,
    admin_flytt,
    admin_gallring,
    admin_konvertera,
    admin_ombedom,
    admin_utkastsvep,
    admin_webbpool,
    admin_kunddata,
    admin_crm,
    admin_listor,
    admin_plattformsarenden,
    admin_profil,
    analytics,
    beredskap,
    mejl,
    bookkeeping,
    chat,
    chattar,
    crm,
    crm_v1,
    demo,
    demoforfragningar,
    drafts,
    drift,
    efterkontroll,
    felrapporter,
    granskare,
    hjalp,
    inbox,
    integrationer,
    kalender,
    kalenderkoppling,
    kanaler,
    kb,
    kunskap_v1,
    keys,
    kvitton,
    lagesbild,
    leads,
    leads_autopilot,
    leads_kampanjer,
    leads_produkter,
    leads_konversationer,
    leads_signatur,
    leads_massatgard,
    leads_suite,
    leads_uppfoljningar,
    plattformsarenden,
    rules,
    sakerhet,
    sending_domains_api,
    support_config,
    support_oversikt,
    testlage_api,
    tickets,
    triage,
    usage,
    uteslutning,
)
from .api.events import install_exception_handler
from .config import DEFAULT_TENANT_ID, get_settings
from .jobs.store import MemoryJobStore, RedisJobStore
from .sparning import Sparning, installera_loggning
from .storage.memory import MemoryStorage

logger = logging.getLogger("snajp-support")
# Formatet bär anropets id på varje rad (app/sparning.py).
installera_loggning(logging.INFO)


async def _anslut_postgres(settings, *, paus_s: float = 3.0):
    """Ansluter till Postgres, eller vägrar starta.

    Före 2026-11-09 föll uppstarten tillbaka på MemoryStorage när databasen
    inte svarade (Fas 0-fyndet K4). Processen gick då upp med TOM lagring och
    grön hälsokontroll: varje kundnyckel gav 401, det som skrevs hamnade i
    minnet, och läget låg kvar tills någon startade om för hand. Det har hänt
    (RAILWAY.md). En satt DATABASE_URL är ett löfte om en databas; kan det
    inte hållas ska deployen dö, så att Railway behåller den föregående
    versionen. Samma princip som dataskyddsspärren och masternyckeln ovan.

    Minnesläget finns kvar för den som startar UTAN DATABASE_URL (testsviten,
    den lokala demon). Det är ett val, inte ett fel.

    Flera försök, för att en databas som startar om samtidigt med api:t inte
    ska fälla en frisk deploy. Felet loggas med värdnamn och feltyp, aldrig
    med anslutningssträngen: den bär lösenordet.
    """
    from .config import _vard_ur_dsn
    from .storage.postgres import PostgresStorage

    forsok = max(int(settings.db_start_forsok), 1)
    senaste: Exception | None = None
    for n in range(1, forsok + 1):
        try:
            return await PostgresStorage.connect(settings.database_url)
        except Exception as error:  # noqa: BLE001 — varje anslutningsfel räknas
            senaste = error
            logger.warning(
                "Postgres svarar inte (försök %d av %d, %s: %s).",
                n, forsok, _vard_ur_dsn(settings.database_url), type(error).__name__,
            )
            if n < forsok:
                await asyncio.sleep(paus_s * n)
    besked = (
        f"DATABASE_URL är satt men Postgres ({_vard_ur_dsn(settings.database_url)}) "
        f"gick inte att nå efter {forsok} försök ({type(senaste).__name__}). "
        "Tjänsten startar inte i minnesläge mot en databas som ska finnas."
    )
    logger.critical("Startvägran: %s", besked)
    raise RuntimeError(besked)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()

    # DATASKYDDSSPÄRR — körs FÖRST, före databas, Redis och allt annat.
    #
    # Den fäller uppstarten om LLM_PROVIDER pekar på en leverantör som inte
    # får ta emot personuppgifter i den här miljön (idag: DeepSeek i main och
    # development). Se Settings.llm_provider_fault för hela motiveringen.
    #
    # ATT DEN LIGGER I lifespan OCH INTE VID FÖRSTA ANROPET är hela poängen:
    # ett fel som slår vid första kundmejlet har redan hunnit skicka ett
    # kundmejl. Railway markerar en deploy som misslyckad när processen dör
    # här, och den föregående versionen ligger kvar — alltså rätt utfall också
    # driftmässigt.
    provider_fel = settings.llm_provider_fault()
    if provider_fel:
        logger.critical("Startvägran: %s", provider_fel)
        raise RuntimeError(provider_fel)

    # Samma princip för masternyckeln: en databas-miljö som kör med den
    # incheckade dev-defaulten har en öppen adminyta, och det ska synas som
    # en död deploy inom minuter — inte som en tyst yta tills någon provar.
    master_fel = settings.master_key_fault()
    if master_fel:
        logger.critical("Startvägran: %s", master_fel)
        raise RuntimeError(master_fel)

    from .loopvakt import starta as starta_loopvakt
    from .loopvakt import starta_dodsvakt

    starta_loopvakt(settings.loopvakt_ms)
    # Startas tidigt, så att också en uppstart som låser loopen fångas.
    stoppa_dodsvakt = starta_dodsvakt(settings.loopvakt_dod_s)

    storage = None
    if settings.database_url:
        storage = await _anslut_postgres(settings)
        logger.info("Lagring: Postgres")
        # En färsk databas har tom KB. Utan artiklar tvingar grundningsregeln
        # eskalering av varje ärende — seeda text direkt (embeddings via
        # `python -m app.scripts.seed_kb` när en EMBEDDING_API_KEY finns).
        try:
            from .scripts.seed_kb import ensure_default_kb, ensure_public_demo_kb

            added = await ensure_default_kb(storage)
            if added:
                logger.info("Kunskapsbasen var tom — seedade %s artiklar.", added)
            demo_added = await ensure_public_demo_kb(storage)
            if demo_added:
                logger.info("G8-demons kunskapsbas var tom — seedade %s artiklar.", demo_added)
            # Snajps EGNA kunder (snajp och hjälpens): basen följer filen, så att
            # en ändrad artikel går ut med samma deploy som koden. Kunden skapas
            # aldrig här. Se app/tenants/egen_kb.py.
            from .tenants.egen_kb import synka_vid_uppstart

            for slug, utfall in (await synka_vid_uppstart(storage)).items():
                if any(utfall.values()):
                    logger.info(
                        "Kunskapsbasen för %s följer filen: %s nya, %s bytta, %s borttagna.",
                        slug, utfall["tillagda"], utfall["bytta"], utfall["borttagna"],
                    )
        except Exception as error:  # noqa: BLE001 — seedning får aldrig fälla uppstarten
            logger.warning("Kunde inte seeda kunskapsbasen (%s).", error)
    if storage is None:
        storage = MemoryStorage()
        logger.info("Lagring: in-memory (demo-läge)")
    app.state.storage = storage

    # Webbplatshämtningar (app/api/kb.py) körs som uppgifter i den här
    # processen och överlever ingen omstart. En rad som står som pågående nu
    # hålls inte av någon: den avslutas som fel med skälet, så att kunden ser
    # vad som hände och kan starta om direkt (P7, rättning 2.7). Före det stod
    # raden kvar och spärrade nya hämtningar i en halvtimme.
    try:
        from .api import kb as kb_api

        avbrutna = await kb_api.avbryt_vid_uppstart(storage)
        if avbrutna:
            logger.info("Webbplatshämtningar som avbröts av omstarten: %s avslutade med skäl.", avbrutna)
    except Exception as error:  # noqa: BLE001 — städningen får aldrig fälla uppstarten
        logger.warning("Kunde inte avsluta avbrutna webbplatshämtningar (%s).", error)

    jobs = None
    if settings.redis_url:
        try:
            jobs = await RedisJobStore.connect(settings.redis_url)
            logger.info("Jobbkö: Redis")
        except Exception as error:
            logger.warning("Redis otillgänglig (%s) — faller tillbaka till in-memory.", error)
    if jobs is None:
        jobs = MemoryJobStore()
        logger.info("Jobbkö: in-memory")
    app.state.jobs = jobs

    # Granskningen av gränssnitten 2026-12-06 (S3): ett svep efter en körning som stod som
    # pågående när processen startade hålls inte av någon; det avslutas med skälet.
    try:
        from .leads import efterkontroll as _efterkontroll

        avbrutna_svep = await _efterkontroll.avbryt_vid_uppstart(app.state)
        if avbrutna_svep:
            logger.info("Svep efter körning som avbröts av omstarten: %s avslutade med skäl.", avbrutna_svep)
    except Exception as error:  # noqa: BLE001 — städningen får aldrig fälla uppstarten
        logger.warning("Kunde inte avsluta avbrutna svep efter körning (%s).", error)

    # Fas R2 (bd snipe-cku): embeddingcache + semantisk svarscache mot
    # Redis. EGEN klient, INTE jobs.client: den senare har
    # decode_responses=True (jobbposter är JSON-text), medan cachen lagrar
    # binärpackade float32-vektorer (struct, se app/cache/embeddingcache.py)
    # och FT.*-kommandon som vill ha råa bytes — att dela klienten hade gjort
    # den binära vägen tyst trasig varje gång jobbkön också var aktiv.
    # Samma gracefulla nedgradering som jobbkön ovan: går anslutningen inte
    # kör processen ändå vidare med MinnesEmbeddingCache/MinnesSvarscache,
    # som redan är den väg hela testsviten kör.
    if settings.redis_url:
        try:
            import redis.asyncio as redis_asyncio

            from .redisnycklar import anslutningsval

            cache_redis = redis_asyncio.from_url(
                settings.redis_url, decode_responses=False, **anslutningsval()
            )
            await cache_redis.ping()
            from .cache import embeddingcache, svarscache
            from .cache import versioner as cache_versioner
            from .minne import arbetsminne

            embeddingcache.konfigurera(cache_redis)
            svarscache.konfigurera(cache_redis)
            cache_versioner.konfigurera(cache_redis)
            # Fas R3 (bd snipe-7mk): SAMMA klient som svarscachen ovan — en
            # tredje HASH-yta i samma Redis, inget nytt anslutningsbehov.
            arbetsminne.konfigurera(cache_redis)
            logger.info(
                "Semantisk svarscache: Redis (embeddingcache + svarscache + "
                "versioner + arbetsminne)."
            )
        except Exception as error:  # noqa: BLE001 — samma gracefulla nedgradering som Redis-anslutningen ovan
            logger.warning(
                "Cache-Redis otillgänglig (%s) — embeddingcache/svarscache/versioner kör in-memory.",
                error,
            )

    # Fas R1 (bd snipe-lr7): chattkörningar ska ÖVERLEVA en deploy. Utan det
    # här körde POST /api/chat agentkedjan som asyncio.create_task i SAMMA
    # process — en deploy dödar den processen mitt i körningen, jobbposten
    # blir kvar som "processing" och auto-failas efter 300 s (JOB_TIMEOUT_
    # SECONDS i app/jobs/store.py). Kunden fick fel i stället för sitt svar.
    #
    # Bara meningsfullt med en RIKTIG Redis (jobs är RedisJobStore) — utan
    # Redis finns ingen ström att dela mellan processer, och paritetsvägen
    # (create_task i chat.py) är redan den befintliga, testade vägen.
    chattstrom = None
    chat_worker_tasks: list[asyncio.Task] = []
    if isinstance(jobs, RedisJobStore):
        try:
            from .api.chat import hantera_strom_jobb, uppgivet_strom_jobb
            from .jobs.stream import ChattStrom, consumer_name

            # SAMMA klient som RedisJobStore redan öppnat — en anslutning
            # mindre att hantera i drift, se app/jobs/stream.py.
            # vid_uppgivet: ett jobb som strömmen ger upp om märks misslyckat
            # direkt. Utan kroken stod det som pågående i tio minuter.
            chattstrom = ChattStrom(jobs.client, vid_uppgivet=partial(uppgivet_strom_jobb, app.state))
            hanterare = partial(hantera_strom_jobb, app.state)
            # Engångssvep INNAN några worker-tasks startar: poster som en
            # process som dog FÖRE den här deployen lämnade okvitterade ska
            # plockas upp direkt, inte vänta på att en worker råkar hinna dit.
            atertagna = await chattstrom.atertag(hanterare)
            logger.info(
                "Chattström: Redis-baserad jobbkö aktiv (%d poster återtagna vid "
                "uppstart, %d workers).",
                atertagna,
                settings.chat_workers,
            )
            # En läsare och en pool (stream.worker_pool): en blockerande
            # Redis-anslutning i stället för en per worker (2026-10-09).
            chat_worker_tasks.append(
                asyncio.create_task(
                    chattstrom.worker_pool(consumer_name("chatt"), hanterare, max(settings.chat_workers, 1))
                )
            )
        except Exception as error:  # noqa: BLE001 — samma gracefulla nedgradering som Redis-anslutningen ovan
            logger.warning(
                "Chattström kunde inte startas (%s) — /api/chat faller tillbaka på "
                "create_task i den här processen (samma beteende som utan Redis).",
                error,
            )
            for task in chat_worker_tasks:
                task.cancel()
            chattstrom = None
            chat_worker_tasks = []
    app.state.chattstrom = chattstrom

    # Fas R4 (bd snipe-2xj): leads-batchens per-prospekt-jobb ska ÖVERLEVA en
    # deploy på SAMMA strömmönster som chatten ovan — en batch på upp till 50
    # prospekt (LeadsBatchRequest.limit) tar minuter, och en deploy mitt i
    # lämnade tidigare resten av köade prospekt permanent okörda (asyncio.
    # create_task dör med processen). Egen ström (crm:jobb:leads) och egen
    # consumer-grupp, SAMMA ChattStrom-klass (app/jobs/stream.py generaliserad
    # minimalt för Fas R4) och SAMMA Redis-klient som RedisJobStore — ingen ny
    # anslutning. Bara meningsfullt när jobs faktiskt är RedisJobStore, av
    # samma skäl som chattströmmen.
    leadsstrom = None
    leads_worker_tasks: list[asyncio.Task] = []
    if isinstance(jobs, RedisJobStore):
        try:
            from .api.leads import ge_upp_leadsjobb, hantera_leads_jobb
            from .jobs.stream import ChattStrom, consumer_name

            leadsstrom = ChattStrom(
                jobs.client,
                stream_key="crm:jobb:leads",
                group="agenter",
                # En post som strömmen ger upp ska faila liggaren och listan,
                # inte kvitteras tyst — se ge_upp_leadsjobb.
                vid_uppgivet=partial(ge_upp_leadsjobb, app.state),
            )
            leads_hanterare = partial(hantera_leads_jobb, app.state)
            # Inget engångssvep för leads (2026-10-09): det körde VARJE övergivet
            # jobb i följd, i uppstarten, innan någon worker fanns — en körning
            # som avbröts av en deploy fick 25 researchjobb körda ett i taget.
            # Poolens läsare tar i stället ett övergivet jobb i taget när en
            # plats är ledig (stream.worker_pool → _nasta_post).
            leads_atertagna = 0
            logger.info(
                "Leadsström: Redis-baserad jobbkö aktiv (%d poster återtagna vid "
                "uppstart, %d workers).",
                leads_atertagna,
                settings.leads_workers,
            )
            # En läsare och en pool med leads_workers platser (stream.worker_pool):
            # tio blockerande anslutningar slog i Redis anslutningstak
            # ("max number of clients reached", 2026-10-09).
            leads_worker_tasks.append(
                asyncio.create_task(
                    leadsstrom.worker_pool(consumer_name("leads"), leads_hanterare, max(settings.leads_workers, 1))
                )
            )
        except Exception as error:  # noqa: BLE001 — samma gracefulla nedgradering som chattströmmen
            logger.warning(
                "Leadsström kunde inte startas (%s) — /api/leads/runs/batch faller "
                "tillbaka på create_task i den här processen (samma beteende som "
                "utan Redis).",
                error,
            )
            for task in leads_worker_tasks:
                task.cancel()
            leadsstrom = None
            leads_worker_tasks = []
    app.state.leadsstrom = leadsstrom

    if settings.is_simulation():
        logger.info("LLM-nyckel saknas/platshållare — SIMULERINGSLÄGE aktivt.")
    else:
        from .agent.llm import configure_agents_sdk

        configure_agents_sdk()
        logger.info(
            "LLM-nyckel hittad — riktig agent aktiv (provider=%s, modell=%s).",
            settings.llm_provider,
            settings.model,
        )

    poller_task = None
    if settings.inbox_poll_seconds > 0:
        from .email_pipeline.poller import run_poller

        poller_task = asyncio.create_task(run_poller(app.state))

    send_scheduler_task = None
    if settings.send_queue_poll_seconds > 0:
        from .leads.scheduler import run_send_scheduler

        send_scheduler_task = asyncio.create_task(run_send_scheduler(app.state))
    elif settings.godkanda_utskick_sekunder > 0:
        # Bara godkända utkast: autonomt köade rörs inte (se config).
        from .leads.scheduler import run_godkand_sandare

        send_scheduler_task = asyncio.create_task(run_godkand_sandare(app.state))

    # Leads-städaren: hängande leads-jobb och leadslistor (en krasch, en
    # uppgiven strömpost, en process som dog i en 429-sömn) får ett ärligt
    # slut i stället för att stå i processing/byggs för evigt. Första varvet
    # körs direkt = uppstartsstädningen. Se app/jobs/stadare.py.
    stadare_task = None
    if settings.leads_stadning_sekunder > 0:
        from .jobs.stadare import run_leads_stadare

        stadare_task = asyncio.create_task(run_leads_stadare(app.state))

    # Trial-påminnaren: mejlar kunden 7 dagar och 1 dag före provperiodens
    # slut — "ingen tyst övergång". Se app/jobs/trial_paminnare.py.
    trial_task = None
    if settings.trial_paminnelse_sekunder > 0:
        from .jobs.trial_paminnare import run_trial_paminnare

        trial_task = asyncio.create_task(run_trial_paminnare(app.state))

    # Påminnelsen om kontomejl som ligger kvar: en gång, dagen efter larmet
    # (Anton 2026-12-09). Se app/notifications/kontomejl_larm.py.
    kontomejl_task = None
    if settings.kontomejl_paminnelse_sekunder > 0:
        from .jobs.kontomejl_paminnare import run_kontomejl_paminnare

        kontomejl_task = asyncio.create_task(run_kontomejl_paminnare(app.state))

    # CRM:ets webhooks ut (migration 162): skickar köade leveranser med
    # omförsök. Se app/crm/webhooks.py. Körs alltid: utan webhooks är varvet
    # en läsning ur minnet.
    from .crm.webhooks import run_webhookjobb

    webhook_task = asyncio.create_task(run_webhookjobb(app.state))

    # CRM:ets papperskorgar töms efter 30 dagar av ett jobb, en gång per dygn,
    # också hos en kund som aldrig skriver igen. Se app/crm/stadning.py.
    stadjobb_task = None
    if settings.crm_stadjobb:
        from .crm.stadning import run_stadjobb

        stadjobb_task = asyncio.create_task(run_stadjobb(app.state))

    # Gallringen: raderar kunddata äldre än kundens beslutade period, högst en
    # gång per dygn; i en spegel bara det synken inte för över. AV som
    # standard (GALLRING_AKTIV). Se app/jobs/gallring.py och migration 119, 133.
    gallring_task = None
    if settings.gallring_aktiv:
        from .jobs.gallring import run_gallring

        gallring_task = asyncio.create_task(run_gallring(app.state))

    # Den kodande agentens dirigent (planen 2026-12-13, uppgift 1.9): bara när KA_PA är
    # sann, KA_POLL_SEKUNDER är över noll och alla riktiga motparter är inställda. Pausen
    # och taken läses av dirigenten varje runda. Se app/jobs/ka_dirigent.py.
    from .jobs.ka_dirigent import starta_ka_dirigent

    ka_task = starta_ka_dirigent(app.state, settings)

    # Gallringen av granskarens bilder (uppgift 2.3, migration 214). Går så länge
    # GRANSKARE_PA är på eller bilder finns kvar, och slutar annars efter första varvet.
    # Se app/jobs/granskare_gallring.py.
    from .jobs.granskare_gallring import run_bildgallring

    bildgallring_task = asyncio.create_task(run_bildgallring(app.state))

    # De proaktiva kontrollerna (uppgift 2.8): det som står i systemet innan någon säger
    # till blir systemärenden genom sorteringen. Startas bara när PROAKTIVA_PA och
    # GRANSKARE_PA båda är på. Se app/jobs/proaktiva.py.
    from .jobs.proaktiva import starta_proaktiva

    proaktiva_task = starta_proaktiva(app.state, settings)

    # Vertex-tokenen hämtas och hålls färsk utanför händelseloopen (H7): utan
    # det blockerade det första kundanropet efter varje deploy, och sedan ett
    # i timmen, hela api:t medan tokenen förnyades. Se agent/llm.py.
    from .agent.llm import varm_vertex_token

    vertex_task = asyncio.create_task(varm_vertex_token(settings))

    yield

    stoppa_dodsvakt()
    # Avbryt och VÄNTA IN (2026-11-09). Förut avbröts uppgifterna utan att
    # någon väntade på dem, och databaspoolen stängdes medan sändloopen eller
    # en arbetare kunde stå mitt i en skrivning. Tio sekunder räcker för att
    # ett pågående steg ska hinna ta emot avbrottet; Railway ger processen 30.
    uppgifter = [
        t
        for t in (poller_task, send_scheduler_task, stadare_task, trial_task, kontomejl_task, gallring_task, vertex_task,
                  webhook_task, stadjobb_task, ka_task, bildgallring_task, proaktiva_task, *chat_worker_tasks,
                  *leads_worker_tasks)
        if t is not None
    ]
    for task in uppgifter:
        task.cancel()
    if uppgifter:
        _, kvar = await asyncio.wait(uppgifter, timeout=10)
        if kvar:
            logger.warning("%d bakgrundsuppgifter hann inte avslutas före nedstängning.", len(kvar))
    await storage.close()


app = FastAPI(title="Snajp-Support", version="0.1.0", lifespan=lifespan)

# Frågor och databastid per anrop i Server-Timing (app/matning.py).
from .matning import Matning  # noqa: E402

app.add_middleware(Matning)
# Roller och insyn (planen P11): omfånget nollas runt varje begäran, så att en
# testklient som kör appen i testets egen uppgift inte bär det vidare.
from .omfang import OmfangsMiddleware  # noqa: E402

app.add_middleware(OmfangsMiddleware)
# Ytterst (läggs till sist): id:t ska finnas innan något annat loggar, och
# sättas på svaret även när ett inre lager svarar. Se app/sparning.py.
app.add_middleware(Sparning)

# CORS är AV som default och behövs inte för vår egen frontend — Next-proxyn
# anropar backenden server-side, så webbläsaren träffar aldrig den här
# tjänsten direkt. Den finns för den dag en kund anropar API:t från sin egen
# webbapp. `allow_credentials=False` med flit: auth sker med X-API-Key, inte
# med cookies, och att slå på credentials tillsammans med en bred origin-lista
# är precis hur en CORS-konfiguration blir en läcka.
_origins = [o.strip() for o in get_settings().allowed_origins.split(",") if o.strip()]
if _origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "OPTIONS"],
        allow_headers=["Content-Type", "X-API-Key"],
    )

app.include_router(chat.router)
# bd snipe-1fl: medarbetarens sida av överlämningen och kundens supportregler.
app.include_router(chattar.router)
app.include_router(support_config.router)
# bd snipe-36u: kundens egna system (HTTP-verktyg, MCP) och kanalerna
# (WhatsApp, Messenger, Slack, Teams). Kanalwebhooks autentiseras av
# kanalens signatur, inte av X-API-Key — se api/kanaler.py.
app.include_router(integrationer.router)
app.include_router(kanaler.router)
app.include_router(triage.router)
app.include_router(tickets.router)
app.include_router(keys.router)
app.include_router(kb.router)
# Det versionerade API:t ovanpå kunskapsbasen (docs/PLAN-KUNSKAPS-API-2026-12-01.md).
app.include_router(kunskap_v1.router)
# Före leads.router: Redo att skicka (P1), GET /api/leads/beredskap och
# kundens egna uppgifter i utskicken (/api/kunduppgifter).
app.include_router(beredskap.router)
# Inställningar › Mejl och rutan Välj hur ni skickar (P2): /api/mejl.
app.include_router(mejl.router)
# Produkter, upplägg och test (planen P6, migration 195). Före leads.router.
app.include_router(leads_produkter.router)
app.include_router(leads.router)
app.include_router(leads_suite.router)
# Gör till lead: ett ringbolag blir ett Iris-lead på kundens klick (P8, regel 24).
app.include_router(efterkontroll.router)
# Skyddad uteslutningslista (P10, migration 200): bara kontrollsummor tas emot.
app.include_router(uteslutning.router)
# Supportåtkomsten och kundens åtkomstlogg (P10, migration 201).
app.include_router(sakerhet.router)
# Iris-konversationerna och notiserna (migration 149); se api/leads_konversationer.py.
app.include_router(leads_konversationer.router)
# Inställningar › Mejl › Signatur (2026-12-10); se api/leads_signatur.py.
app.include_router(leads_signatur.router)
# Kalendern: möten, uppgifter och återkomdatum på en tidslinje (planen 2026-12-04, del H).
app.include_router(kalender.router)
# Kalenderkopplingen mot Microsoft 365 och Google (planen 2026-12-04, del F).
app.include_router(kalenderkoppling.router)
# Uppföljningarna för sig och bolagssökningen; se api/leads_uppfoljningar.py.
app.include_router(leads_uppfoljningar.router)
# Frågan om autopiloten efter tre godkända utkast; se api/leads_autopilot.py.
app.include_router(leads_autopilot.router)
# Massåtgärder i Iris-listan och Ta bort lista; se api/leads_massatgard.py.
app.include_router(leads_massatgard.router)
app.include_router(leads_kampanjer.router)
app.include_router(demo.router)
app.include_router(inbox.router)
app.include_router(drafts.router)
app.include_router(rules.router)
app.include_router(sending_domains_api.router)
app.include_router(admin.router)
app.include_router(admin_flytt.router)
app.include_router(admin_flytt.mottag)
# Synkflytten steg 9: liggarens versioner för PR-kontrollen, egen smal nyckel.
app.include_router(drift.router)
# Skrivytan mot agentprofilen. Egen modul, samma prefix och samma master-nyckel —
# se docstringen i api/admin_profil.py för varför läsning och skrivning är skilda åt.
app.include_router(admin_profil.router)
# Kundregistret — fliken Kunder & Data. Egen modul av samma skäl som profilen,
# se docstringen i api/admin_kunddata.py.
app.include_router(admin_kunddata.router)
# Testkundens läge (app/testlage.py, docs/crm/TESTLAGE.md): kundens läsning
# och adminens undantag och provperiodsstart.
app.include_router(testlage_api.router)
app.include_router(testlage_api.admin)
# Hjälpens tal ur kundens egna data (planen 2026-12-04 del K): den signerade
# lägesbilden, under kundens nyckel och utanför hjälpens vägar.
app.include_router(lagesbild.router)
# Gallringens insyn (läsning, master-grindad) — se docstringen i admin_gallring.py.
app.include_router(admin_gallring.router)
app.include_router(admin_konvertera.router)
# Ombedömning av sparade Iris-leads efter regelskärpningen 2026-10-06; se
# docstringen i api/admin_ombedom.py.
app.include_router(admin_ombedom.router)
# Webbpoolens bakåtfyllnad, bara för hand (2026-11-22) — se admin_webbpool.py.
app.include_router(admin_webbpool.router)
# Utkastsvepet (skrivande, master-grindat) — se docstringen i admin_utkastsvep.py.
app.include_router(admin_utkastsvep.router)
# Kopiera eller flytta en leadslista till en annan kund; se api/admin_listor.py.
app.include_router(admin_listor.router)
# Hjälprutan (docs/PLAN-HJALPRUTAN-2026-11-25.md): hjälpsamtalet och
# felrapporterna under hjälpens egen nyckel, adminlistan under master-nyckeln.
app.include_router(hjalp.router)
app.include_router(plattformsarenden.router)
app.include_router(felrapporter.router)
# Demoförfrågningarna från /boka-demo: en notis (plattformsärende) och ett mejl
# till Snajp (Antons beslut 2026-12-03); se app/demoforfragan.py.
app.include_router(demoforfragningar.router)
app.include_router(admin_plattformsarenden.router)
# Granskarsessionen (den autonoma supportagenten, uppgift 2.1): inlösningen under
# master-nyckeln och sessionens uppslag. Båda svarar 404 med GRANSKARE_PA av.
app.include_router(granskare.router)
app.include_router(analytics.router)
app.include_router(support_oversikt.router)
# Journalens tenant-scopade förbrukning (Livrustning-piloten) — samma fråga
# som /api/admin/usage men med kundens egen nyckel. Se api/usage.py.
app.include_router(usage.router)
app.include_router(bookkeeping.router)
# Kvittohanteraren — produktytan som ersatte bokföringsagenten (2026-09-16).
# Bokföringsroutern ovan står kvar som maskineri (SIE-exporten m.m.).
app.include_router(kvitton.router)
# Snajp CRM (migration 160): det publika, versionerade API:t och appens
# egen yta för nycklar och översikt. Se api/crm_v1.py och api/crm.py.
app.include_router(crm_v1.router)
app.include_router(crm.router)
# Supportens sida av synkens felrapporter (migration 163); se api/admin_crm.py.
app.include_router(admin_crm.router)

# Ohanterade fel hamnar i platform_events i stället för att rulla förbi i
# Renders stdout och försvinna vid nästa spin-down (migration 026).
install_exception_handler(app)


def _cachefel() -> tuple[type[BaseException], ...]:
    try:
        from asyncpg.exceptions import InvalidCachedStatementError, OutdatedSchemaCacheError
    except ImportError:  # asyncpg saknas (minneslagringen i testsviten)
        return ()
    return (InvalidCachedStatementError, OutdatedSchemaCacheError)


async def _inaktuell_cachad_fraga(request, error):  # noqa: ANN001, ANN202
    """En migrering ändrade en tabell som en cachad fråga läser (statement-
    cachen, storage/postgres.py). Transaktionen hann inte köra något. Poolens
    anslutningar byts ut — nästa anrop förbereder frågan på nytt — och svaret
    är 503 utan kropp, som webbens proxy gör om för GET."""
    logger.warning("Inaktuell cachad fråga efter schemaändring (%s); poolen byts ut.", type(error).__name__)
    pool = getattr(request.app.state.storage, "pool", None)
    if pool is not None:
        await pool.expire_connections()
    return Response(status_code=503)


for _fel in _cachefel():
    app.add_exception_handler(_fel, _inaktuell_cachad_fraga)


@app.get("/health")
async def health() -> dict:
    settings = get_settings()
    return {
        "status": "ok",
        "mode": "simulation" if settings.is_simulation() else "live",
        "model": settings.model,
        "storage": app.state.storage.name,
        "jobs": app.state.jobs.name,
        # Vilken commit som körs (Railway sätter variabeln vid varje deploy):
        # deploystatus utan Railway-token (2026-10-25, tokenen nekades).
        "commit": os.environ.get("RAILWAY_GIT_COMMIT_SHA", "")[:7],
    }


@app.get("/health/live")
async def health_live() -> dict:
    """Liveness: processen svarar. Det är den Renders health check pollar."""
    return {"status": "ok"}


@app.get("/health/ready")
async def health_ready(response: Response) -> dict:
    """Readiness: kan tjänsten faktiskt göra sitt jobb?

    Svarade tidigare alltid `{"status": "ok"}` oavsett läge, vilket gjorde den
    oanvändbar — en tjänst utan LLM-nyckel och utan databas rapporterade sig
    som frisk. Nu listas det som saknas i klartext.

    **200 även vid degraderat läge.** En 503 hade fått Render att ta ner en
    tjänst som fungerar, bara med simulerade svar eller utan persistens.
    `degraded` + `warnings` bär informationen; 503 ges bara när lagringen
    faktiskt är otillgänglig, vilket är det enda tillstånd där tjänsten inte
    kan svara på något alls.
    """
    settings = get_settings()
    warnings: list[str] = []

    # En TRASIG nyckel får sitt eget besked. "Ingen giltig LLM-nyckel" är sant
    # men oanvändbart när nyckeln är satt: den som läser det letar efter en
    # saknad variabel, inte efter ett felaktigt tecken i den som redan finns.
    key_fault = settings.llm_key_fault()
    if key_fault:
        warnings.append(key_fault)
    elif settings.is_simulation():
        warnings.append(
            "Ingen giltig LLM-nyckel — svaren genereras av den deterministiska "
            "regelmotorn, inte av AI."
        )
    if app.state.storage.name == "memory":
        warnings.append(
            "Ingen DATABASE_URL — data ligger i minnet och försvinner vid omstart."
        )
    # Ingen varning om globala IMAP_HOST/USER/PASSWORD: sedan 2026-09-29 läser
    # ingen kodväg dem (det var läckan) — varje kund kopplar sin egen inkorg.

    # Embeddings har sin egen hälsa, och den var OSYNLIG här.
    #
    # `mode: live` mäter LLM-nyckeln. Embeddings går mot en ANNAN leverantör
    # med en annan nyckel och en annan modell, och den kedjan kan vara helt
    # trasig medan raden ovan säger att allt är bra. Två gånger nu:
    #
    #  1. Gemini-API:t var aldrig aktiverat på Google-projektet → 403 på varje
    #     anrop. Noll av 159 artiklar fick en vektor, och sökningen föll tyst
    #     tillbaka på fulltext.
    #  2. EMBEDDING_MODEL stod på `text-embedding-3-small` — ett OPENAI-namn —
    #     mot Geminis endpoint → 404. Samma klass av fel som produktionens
    #     MODEL-krock, och lika osynlig.
    #
    # Kontrollen är på NAMN och nyckel, inte ett riktigt anrop: en hälsokontroll
    # som kostar pengar per pollning blir avstängd, och då mäter den ingenting.
    for embedding_fel in settings.embedding_faults():
        warnings.append(embedding_fel)

    # Sändvägen rapporteras från providern i stället för från en SMTP-config,
    # eftersom det är LoggingSendProvider som är sanningen i dag: den loggar
    # och skickar ingenting. Att läsa av typen är ärligare än att gissa på
    # frånvaron av env-variabler som inte finns modellerade än.
    from .leads.send_provider import (
        DryRunMailer,
        LoggingSendProvider,
        ResendMailer,
        get_send_provider,
    )

    sandvag = get_send_provider()
    if isinstance(sandvag, ResendMailer):
        logger.info("Sändväg: Resend (HTTPS) — SMTP-blockeringen berör oss inte.")
        # En Resend-nyckel UTAN avsändaradress är en sändväg som ser
        # konfigurerad ut och 400:ar på varje utskick: ResendMailer faller
        # tillbaka på tom sträng när varken SMTP_FROM eller SMTP_USER är
        # satt (se get_send_provider). Uppmätt 2026-09-01: main/api hade
        # ingen av dem, så att bara kopiera nyckeln dit hade gjort
        # varningen tyst utan att göra sändvägen verklig.
        if not sandvag.avsandare:
            warnings.append(
                "Resend-nyckel satt men ingen avsändaradress (SMTP_FROM) — "
                "varje utskick avvisas. Sätt SMTP_FROM till en adress på en "
                "domän som är verifierad hos Resend."
            )
    if isinstance(sandvag, DryRunMailer):
        warnings.append(
            "Torrkörningsläge (SNAJP_OUTBOX_DIR) — mejl skrivs till fil, "
            "ingenting skickas. Ska aldrig vara satt i en deployad miljö."
        )
    elif isinstance(sandvag, LoggingSendProvider):
        warnings.append(
            "Ingen riktig sändväg — godkända svar loggas men skickas aldrig till kund. "
            "Railway blockerar SMTP på Free/Trial/Hobby; sätt RESEND_API_KEY för "
            "utskick över HTTPS (DEPLOY.md)."
        )

    storage_ok = True
    try:
        await app.state.storage.get_channel_config(DEFAULT_TENANT_ID, "web")
    except Exception as error:  # noqa: BLE001 — readiness får aldrig kasta
        storage_ok = False
        # Feltexten kan bära värdnamn och användarnamn, och den här vägen är
        # öppen utan nyckel: texten till loggen, bara typen i svaret.
        logger.warning("/health/ready: lagringen svarar inte: %s", error)
        warnings.append(f"Lagringen svarar inte ({type(error).__name__}).")
        response.status_code = 503

    svar = {
        "status": "ok" if storage_ok else "unavailable",
        "degraded": bool(warnings),
        "storage": app.state.storage.name,
        "mode": "simulation" if settings.is_simulation() else "live",
        "warnings": warnings,
    }
    # Chattens kö: hur många frågor som väntar på en arbetare just nu. None
    # när det inte går att läsa. Finns bara med när strömmen körs (Redis).
    chattstrom = getattr(app.state, "chattstrom", None)
    if chattstrom is not None:
        try:
            svar["chattko"] = {"vantande": await chattstrom.kolangd()}
        except Exception:  # noqa: BLE001 — readiness får aldrig kasta
            svar["chattko"] = {"vantande": None}
    return svar
