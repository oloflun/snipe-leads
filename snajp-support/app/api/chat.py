"""Chat-endpointen: 202 + job_id, bakgrundskörning, polling — som i referensrepot.

Multi-tenant: nyckeln avgör tenant; agentkörningen och jobbresultatet är
skopade till den tenanten.
"""

import asyncio
import hashlib
import logging
import time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from .. import chattlarm
from ..avtalsgrind import KUNDTEXT_AVTAL, avtal_saknas
from ..budget import SupportBudgetExceededError, kontrollera_support_budget
from ..config import get_settings
from ..kvotfel import (
    KUNDTEXT_KREDITSLUT,
    KUNDTEXT_KVOT,
    ar_kreditslut,
    ar_kvotfel,
    larma_kreditslut,
    oversatt_felstext,
)
from ..jobs.store import TIDSGRANS_FEL
from ..leads.business_context import (
    BESKRIVNING_INLEDNING,
    EGEN_PRODUKT_SAKNAS,
    SAKNAR_BESKRIVNING,
    SAKNAR_PRODUKT,
)
from . import rate_limit_db
from .deps import require_tenant
from .schemas import ChatRequest, SamtalRequest
from .stegtexter import utan_stegtexter
from .. import omfang

logger = logging.getLogger("snajp-support")

router = APIRouter()

MAX_ATTACHMENT_BYTES = 6_000_000  # ~4,5 MB bild efter base64-påslag


def _validate_attachments(request: ChatRequest) -> list[str]:
    urls: list[str] = []
    for attachment in request.attachments[:3]:
        data_url = attachment.data_url
        if not data_url.startswith("data:image/"):
            raise HTTPException(status_code=422, detail="Endast bilder (data:image/...) stöds.")
        if len(data_url) > MAX_ATTACHMENT_BYTES:
            raise HTTPException(status_code=422, detail="Bilden är för stor (max ~4 MB).")
        urls.append(data_url)
    return urls


#: Så många frågor får vänta på en arbetare innan chatten slutar ta emot nya.
#: Med tolv arbetare och svar på 12–15 sekunder töms 150 väntande på ungefär
#: tre minuter, vilket är så länge chattfönstret väntar på ett svar
#: (lib/snajp/chattfas.ts). En längre kö vore frågor ingen hinner få svar på.
MAX_VANTANDE = 150
#: Efter så här många sekunder i kö får besökaren veta att frågan står på tur.
KO_BESKED_EFTER_S = 5
KO_FULL_TEXT = "Det är många som frågar just nu. Försök igen om en liten stund."
#: Beskedet när ett svar inte gick att ta fram och inget särskilt finns att
#: säga. En fast mening, aldrig undantagets text (se _process).
ALLMANT_FEL = "Svaret gick inte att ta fram den här gången. Prova gärna igen om en liten stund."
#: Ett jobb som stått köat så här länge har ingen arbetare tagit, och ingen
#: lär ta det. Samma fråga får då ett nytt försök i stället för det döda
#: jobbet. Regeln ligger här och inte i jobblagret: ett köat LEADS-jobb får
#: aldrig falla för att det väntar (INV-JOB-002).
KOTID_GRANS_S = 300


async def _process(
    app_state,
    job_id: str,
    tenant_id: str,
    request: ChatRequest,
    attachments: list[str],
    scopes: list[rate_limit_db.Scope] | None = None,
    *,
    # Trådas vidare till run_support_agent för återupptagningsvägen
    # (INV-JOB-001, se app/agent/support_agent.py och app/jobs/stream.py).
    # Båda None som default: paritetsvägen (create_task, ingen ChattStrom)
    # kallar _process utan dem och beteendet är OFÖRÄNDRAT.
    aterta: dict[str, str] | None = None,
    vid_arende: Any = None,
    # Sant när jobbet redan står som ett fel i felprocentlarmet (det väntade
    # för länge i kö, se hantera_strom_jobb). Körningens eget utfall loggas
    # då men räknas inte en gång till: annars späddes varje sådant fel ut av
    # jobbets eget lyckade svar, och en kö där nästan alla väntade över en
    # minut gav inget larm.
    redan_bokford: bool = False,
) -> None:
    settings = get_settings()
    storage = app_state.storage
    # Tiden från att körningen börjar tills svaret är klart: det besökaren
    # väntar, utan kötiden. Går till chattens utfallslogg (app/chattlarm.py).
    borjade = time.monotonic()
    try:
        # Jobbet skapades som "queued". Härifrån är det arbete: läget blir
        # "processing" och jobbets tio minuter börjar räknas (INV-JOB-002).
        await app_state.jobs.start(job_id)
        if settings.is_simulation():
            from ..simulation.sim_agent import run_sim_agent

            result = await run_sim_agent(
                storage,
                tenant_id,
                message=request.message,
                subject=request.subject,
                channel=request.channel,
                customer_email=request.customer_email,
                customer_name=request.customer_name,
                has_image=bool(attachments),
            )
        else:
            from ..agent.support_agent import run_support_agent

            result = await run_support_agent(
                storage,
                tenant_id,
                message=request.message,
                subject=request.subject,
                channel=request.channel,
                customer_email=request.customer_email,
                customer_name=request.customer_name,
                attachments=attachments,
                aterta=aterta,
                vid_arende=vid_arende,
                is_test=request.is_test,
                arbetsyta=request.arbetsyta,
                sida=request.sida,
                lage=request.lage.model_dump() if request.lage else None,
                lagesbild=request.lagesbild,
                forlopp=lambda steg: app_state.jobs.annotate(job_id, steg=steg),
            )
        # Bokför de LLM-anrop körningen FAKTISKT gjorde — ett steg är ett
        # anrop, och antalet varierar med eskalering och omkörning. Ett tak
        # räknat i meddelanden hade mätt fel storhet (migration 019).
        #
        # Fas R2: en cacheträff (SEMANTIC_CACHE=on) lägger ett PSEUDO-steg i
        # step_log för spårbarhet (nyckeln "step", se
        # app/cache/svarscache.svara_fran_cache) men gjorde noll LLM-anrop.
        # Räkna bara posterna som FAKTISKT är ett LLM-steg (nyckeln "skill",
        # satt av app/agent/step_runner.RunTrace.as_log) — annars hade en
        # cachad replik bokförts som om den kostat lika mycket kvot som en
        # full körning, trots att den inte gjorde ett enda anrop.
        llm_steg = [steg for steg in (result.get("step_log") or []) if "skill" in steg]
        await rate_limit_db.record(storage, scopes or [], len(llm_steg))
        await app_state.jobs.complete(job_id, result)
        await chattlarm.bokfor(
            storage,
            tenant_id=tenant_id,
            job_id=job_id,
            lyckades=True,
            ms=(time.monotonic() - borjade) * 1000,
            is_test=request.is_test,
            raknas=not redan_bokford,
        )
    except Exception as fel:  # noqa: BLE001 — jobbet får aldrig fastna i processing
        # Loggen får HELA stacken, jobbet får en mening.
        #
        # Utan raden nedan blev varje agentfel en enrads-gåta: en skarp körning
        # föll på "'ascii' codec can't encode character 'à' in position 7"
        # och ingenting i loggen sa VAR. Att felsöka en produktionsincident på
        # ett stringifierat undantag är att gissa. Jobbet ska däremot inte bära
        # en stack — den går till kunden.
        logger.exception("Agentkörningen misslyckades (job %s, tenant %s)", job_id, tenant_id)
        # Till platform_events OCKSÅ, inte bara stdout. Felsökningen 2026-09-01
        # tog en omväg via Railways deploylogg för att /api/admin/events inte
        # hade ett spår av chattkraschen — stdout roterar bort, events består.
        try:
            await storage.log_platform_event(
                level="error",
                source="chat",
                message=f"{type(fel).__name__}: {str(fel)[:300]}",
                tenant_id=tenant_id,
                detail={"job_id": job_id},
            )
        except Exception:  # noqa: BLE001 — eventloggning får inte skugga grundfelet
            logger.warning("kunde inte skriva chattfelet till platform_events")
        # En FAST mening, inte str(error): undantagstexten visades tidigare
        # ordagrant i den publika chattbubblan ("'ascii' codec can't encode
        # character 'à' in position 7"). Diagnosen finns redan i loggen ovan.
        # Kvotfel får en ÄRLIG mening. Den generiska ("prova igen om en liten
        # stund") är direkt vilseledande vid slut kvot/kredit — att prova igen
        # hjälper inte, och den som testar agenten drar slutsatsen att den är
        # trasig på måfå. Uppmätt 2026-09-01: Geminis förbetalda krediter tog
        # slut och varje chatt svarade med den generiska raden. Ingen
        # leverantörstext läcker — meningen är vår egen; diagnosen står i
        # loggen och i platform_events ovan.
        # Felets SLAG till utfallsloggen och felprocentlarmet, aldrig dess
        # text. Kreditslut räknas inte in i larmet: det har sitt eget nedan.
        kreditslut = ar_kreditslut(fel)
        await chattlarm.bokfor(
            storage,
            tenant_id=tenant_id,
            job_id=job_id,
            lyckades=False,
            ms=(time.monotonic() - borjade) * 1000,
            klass="kreditslut" if kreditslut else "kvot" if ar_kvotfel(fel) else type(fel).__name__,
            is_test=request.is_test,
            raknas=not kreditslut and not redan_bokford,
        )
        if kreditslut:
            # Permanent tills en människa fyllt på — "försök igen om en
            # stund" vore vilseledande, och rätt mottagare av beskedet är
            # vi. Larmet dedupliceras per dygn. Klassningen täcker sedan
            # 2026-09-13 även Vertex 403 BILLING_DISABLED/avstängt projekt,
            # som tidigare föll hela vägen ned till den generiska meningen.
            kundtext = KUNDTEXT_KREDITSLUT
            await larma_kreditslut(app_state.storage, tenant_id=tenant_id, kalla="chat", fel=fel)
        elif ar_kvotfel(fel):
            # Samma klassare som resten av kodbasen, inte en egen strängsniff:
            # den gamla ("429" bland de första 80 tecknen) missade ett
            # omslaget kvotfel och kunde slå till på "429 kr" i en feltext.
            kundtext = KUNDTEXT_KVOT
        else:
            kundtext = ALLMANT_FEL
        await app_state.jobs.fail(job_id, kundtext)


async def uppgivet_strom_jobb(app_state, payload: dict[str, Any]) -> None:
    """Strömmen har gett upp om en post (för många leveranser). Jobbet märks
    misslyckat direkt, så att besökaren får sitt besked nu och kan fråga igen.
    Utan det stod jobbet som pågående tills tidsgränsen löpte ut efter tio
    minuter. Kopplas in i app/main.py som strömmens `vid_uppgivet`."""
    job_id = payload.get("job_id")
    if not job_id:
        return
    jobb = await app_state.jobs.get(job_id)
    if not jobb or jobb.get("status") in ("completed", "failed"):
        return
    await app_state.jobs.fail(job_id, ALLMANT_FEL)
    await chattlarm.bokfor(
        app_state.storage,
        tenant_id=payload.get("tenant_id"),
        job_id=job_id,
        lyckades=False,
        ms=0,
        klass="uppgivet",
        is_test=bool(payload.get("is_test")),
    )


async def hantera_strom_jobb(app_state, payload: dict[str, Any]) -> None:
    """Kör ETT jobb ur chattströmmen.

    Det här är hanteraren som skickas till ChattStrom.worker_loop/atertag
    (app/jobs/stream.py) — samma funktion oavsett om posten läses för första
    gången eller är en ÅTERTAGEN post efter att en tidigare process dött.

    Jobbposten läses FÖRST. Bär den redan ett ticket_id/conversation_id (satt
    av vid_arende nedan i ett tidigare, avbrutet försök) är det här en
    återupptagning — run_support_agent får då `aterta` och hoppar över
    create_ticket/save_message för det inkommande meddelandet i stället för
    att skapa ett andra ärende av samma chattmeddelande (INV-JOB-001).
    Klockan för tidsgränsen (app/jobs/store.py JOB_TIMEOUT_SECONDS)
    flyttas BARA i det fallet — annars hade tid som redan gått åt i det
    avbrutna första försöket ätit upp återupptagningens egen tidsbudget.
    """
    job_id = payload["job_id"]
    tenant_id = payload["tenant_id"]
    jobs = app_state.jobs

    befintligt = await jobs.get(job_id) or {}
    # Dör processen i fönstret mellan jobs.complete() och XACK ligger posten
    # kvar okvitterad fast svaret redan är levererat. Utan den här vakten
    # hade återtaget kört HELA agentkedjan en gång till — sex-sju LLM-anrop,
    # ett dubblerat utgående svar och en andra agent_runs-rad för samma
    # chattmeddelande. Ett redan färdigt jobb kvitteras bara. ("failed" tas
    # däremot om med flit: en körning som hann märkas failed av ett hanterat
    # fel och SEDAN kraschade får en andra chans, och aterta-vägen gör
    # omtaget dubblettsäkert.)
    if befintligt.get("status") == "completed":
        return
    # Chatten har gett upp om jobbet (det stod för länge i kö, eller
    # köläggningen föll) och besökaren har fått ett nytt jobb eller ett besked
    # om att försöka igen. Posten ligger kvar i strömmen och levereras när
    # arbetarna är tillbaka. Körs den då blir det två ärenden och två svar på
    # ett meddelande. Ett jobb som bara är "failed" tas däremot om, se ovan.
    if befintligt.get("overgivet"):
        return
    # Frågan har stått länge i kö innan en arbetare tog den. För besökaren är
    # det ett fel, också om svaret sedan blir bra, och felprocentlarmet ska se
    # det: annars ser en full kö ut som en frisk chatt.
    kotid_s = float(befintligt.get("kotid_s") or 0)
    stod_lange_i_ko = kotid_s > chattlarm.KOTID_LARM_S
    if stod_lange_i_ko:
        await chattlarm.bokfor(
            app_state.storage,
            tenant_id=tenant_id,
            job_id=job_id,
            lyckades=False,
            ms=kotid_s * 1000,
            klass="kotid",
            is_test=bool(payload.get("is_test")),
        )
    aterta = None
    if befintligt.get("ticket_id") and befintligt.get("conversation_id"):
        aterta = {
            "ticket_id": befintligt["ticket_id"],
            "conversation_id": befintligt["conversation_id"],
        }
        await jobs.annotate(job_id, created=time.time())

    async def vid_arende(ticket_id: str, conversation_id: str) -> None:
        await jobs.annotate(job_id, ticket_id=ticket_id, conversation_id=conversation_id)

    request = ChatRequest(
        message=payload["message"],
        subject=payload.get("subject") or "",
        channel=payload.get("channel") or "web",
        customer_email=payload.get("customer_email"),
        customer_name=payload.get("customer_name"),
        is_test=bool(payload.get("is_test")),
        arbetsyta=bool(payload.get("arbetsyta")),
        sida=str(payload.get("sida") or "")[:300],
        # Hjälpens lägesbild (2026-12-04): valideras igen här, och en som inte
        # håller blir ingen (schemas.HjalpLage).
        lage=payload.get("lage"),
        # Kundens signerade tal (2026-12-04, del K): orört, prövas i agenten.
        lagesbild=payload.get("lagesbild"),
    )
    # x-snajp-user/is_demo gick igenom strömmen som RÅA primitiver (aldrig
    # ett Scope-objekt, se chat() nedan) — scopes byggs om här, exakt som de
    # byggdes vid enqueue.
    scopes = rate_limit_db.scopes_for(
        tenant_id,
        payload.get("rate_limit_user"),
        is_demo=bool(payload.get("rate_limit_is_demo")),
    )
    if payload.get("rate_limit_anonym"):
        # Samma primitiver som vid enqueue (se chat() nedan): sessionen står
        # redan i posten som customer_email, och adressen bara som det avtryck
        # taket räknar på. Den anonyma chatten har bara sina egna tak.
        demochatt = bool(payload.get("rate_limit_demochatt"))
        anonyma = rate_limit_db.anonyma_chattscopes(
            tenant_id,
            session=_sessionsidentitet(payload.get("customer_email")),
            ip_id=payload.get("rate_limit_ip_id"),
            slug=payload.get("rate_limit_slug"),
            demo=demochatt,
        )
        # Demon behåller kundens tak i LLM-anrop ovanpå sina egna (se chat()).
        scopes = scopes + anonyma if demochatt else anonyma
    await _process(
        app_state,
        job_id,
        tenant_id,
        request,
        payload.get("attachments") or [],
        scopes,
        aterta=aterta,
        vid_arende=vid_arende,
        redan_bokford=stod_lange_i_ko,
    )


def _sessionsidentitet(customer_email: str | None) -> str | None:
    """Chattsessionens identitet (`<uuid>@session.snajp.se`), eller None för en
    riktig adress eller ingen alls. Se _SESSIONSDOMAN längre ned."""
    varde = (customer_email or "").strip().lower()
    return varde if varde.endswith("@session.snajp.se") and len(varde) > len("@session.snajp.se") else None


#: Huvudena bara den anonyma Next-vägen sätter (app/api/snajp-support/chat/route.ts).
#: X-Snajp-Anonym sätts på varje fråga därifrån, också när kantproxyn inte gav någon adress.
_ANONYMA_VAGENS_HUVUDEN = ("x-snajp-anonym", "x-snajp-klient-ip", "x-snajp-demochatt")


def _fran_anonyma_vagen(headers, x_snajp_user: str | None) -> bool:
    """Bär frågan den anonyma Next-vägens märken (X-Snajp-Anonym, X-Snajp-Klient-Ip
    eller X-Snajp-Demochatt) utan en inloggad användare (X-Snajp-User)?"""
    if x_snajp_user:
        return False
    return any(headers.get(namn) is not None for namn in _ANONYMA_VAGENS_HUVUDEN)


def _bara_inloggades_falt(payload: ChatRequest) -> list[str]:
    """Fälten som bara en inloggad väg får sätta och som den anonyma Next-vägen tar
    bort (lib/snajp/anonymChatt.ts:BARA_INLOGGADE_FALT), när de ändå har ett värde."""
    falt = {
        "arbetsyta": payload.arbetsyta,
        "is_test": payload.is_test,
        "sida": payload.sida,
        "lage": payload.lage,
        "lagesbild": payload.lagesbild,
    }
    return [namn for namn, varde in falt.items() if varde]


async def _dott_i_kon(jobs, job_id: str) -> bool:
    """Sant för ett jobb som stått köat längre än KOTID_GRANS_S."""
    jobb = await jobs.get(job_id)
    return bool(jobb) and jobb.get("status") == "queued" and float(jobb.get("kotid_s") or 0) > KOTID_GRANS_S


async def _stang_dott_jobb(jobs, job_id: str, idem: str | None) -> None:
    """Märker jobbet övergivet och misslyckat, och släpper dess reservation.
    Kastar aldrig: det anropas när jobblagret redan kan krångla, och det
    ursprungliga felet är det besökaren ska få besked om.

    "overgivet" är det som hindrar att jobbet körs om dess post ändå ligger i
    strömmen (se hantera_strom_jobb): en köläggning kan ha gått fram fast
    klienten såg ett fel."""
    try:
        await jobs.annotate(job_id, overgivet=True)
        await jobs.fail(job_id, ALLMANT_FEL)
    except Exception:  # noqa: BLE001
        logger.warning("chatt: jobbet %s gick inte att märka misslyckat", job_id)
    if not idem:
        return
    try:
        await jobs.slapp_reservation(idem)
    except Exception:  # noqa: BLE001
        logger.warning("chatt: reservationen för jobbet %s gick inte att släppa", job_id)


async def _slug_for_chattak(storage, tenant_id: str) -> str | None:
    """Kundens slug, när den behövs för ett eget chattak (SUPPORT_CHATT_TIMTAK_<SLUG>).

    Slås bara upp när någon sådan variabel finns: annars gäller standardvärdet
    för alla, och uppslaget vore en databasfråga per mottagen fråga i onödan."""
    if not rate_limit_db.har_egna_chattak():
        return None
    try:
        kund = await storage.get_tenant(tenant_id)
    except Exception:  # noqa: BLE001 — ett fallet uppslag ger standardtaket, inte ett avbrott
        return None
    return (kund or {}).get("slug") or None


def _idem_nyckel(tenant_id: str, session: str | None, klient_id: str | None) -> str | None:
    """Nyckeln som gör ett omskickat meddelande till samma jobb.

    Bara för en chattsession som skickat ett klient_id. Sessionen ingår, så
    att två besökare som råkar (eller försöker) använda samma klient_id aldrig
    får varandras jobb, och tenanten av samma skäl."""
    if not session or not klient_id:
        return None
    return hashlib.sha256(f"{tenant_id}:{session}:{klient_id}".encode("utf-8")).hexdigest()


@router.post("/api/chat", status_code=202)
async def chat(
    request: Request, payload: ChatRequest, tenant: dict = Depends(require_tenant)
) -> dict:
    attachments = _validate_attachments(payload)

    # Avtalsgrinden (migration 070): en pilottenant utan registrerat avtal
    # får ingen kundtext skickad till modelleverantören. 403 och inte 429 —
    # det här är inte ett tak som rullar vidare, det är en stängd dörr.
    if await avtal_saknas(request.app.state.storage, tenant["tenant_id"]):
        raise HTTPException(status_code=403, detail={"message": KUNDTEXT_AVTAL, "kod": "avtal"})

    # X-Snajp-User sätts av Next-proxyn efter sessionen. Den är frivillig:
    # saknas den gäller bara tenant-taket, och en förfalskad rubrik kan bara
    # ge en snävare kvot åt den som förfalskar den.
    x_snajp_user = request.headers.get("x-snajp-user")
    is_demo = request.headers.get("x-snajp-demo") == "true"
    if is_demo:
        # Testläget har egna tak (ärenden per dygn, meddelanden per ärende).
        # Demoarbetsytans sänkta timtak (DEMO_USER_HOURLY_LLM_CALLS) slog till
        # efter ungefär fyra svar och gjorde löftet om fem meddelanden per
        # ärende omöjligt att hålla (genomgången 2026-12-03). En testkund får
        # därför användarens vanliga timtak. En vanlig kund och en vanlig
        # demoarbetsyta rörs inte: sluggen ur nyckeln avgör utan läsning.
        from .. import testlage as _testlage

        if await _testlage.ar_testlage(
            request.app.state.storage, tenant["tenant_id"], slug=_testlage.slug_ur(tenant)
        ):
            is_demo = False
    scopes = rate_limit_db.scopes_for(tenant["tenant_id"], x_snajp_user, is_demo=is_demo)

    # Den anonyma chatten (widgeten, kundernas chattlänkar): ingen inloggad
    # användare, alltså inget användartak. Taken per chattsession och per
    # adress gäller i stället (rate_limit_db.anonyma_chattscopes).
    # X-Snajp-Klient-Ip sätts av Next-proxyn ur kantproxyns huvuden. Som
    # X-Snajp-User kräver den tenantens nyckel för att nå hit, så den som kan
    # förfalska den kan redan anropa oss direkt.
    # X-Snajp-Anonym sätts av samma Next-väg på varje fråga, också när kantproxyn
    # inte gav någon adress och frågan saknar chattsession: en sådan fråga till en
    # registrerad kund räknas då på kundens anonyma chattak, inte på dess vanliga tak.
    session = _sessionsidentitet(payload.customer_email)
    anonym = not x_snajp_user and (
        session is not None
        or request.headers.get("x-snajp-klient-ip") is not None
        or request.headers.get("x-snajp-anonym") is not None
    )
    # Testläget (app/testlage.py): chattwidgeten på kundens egen sajt och
    # kundens chattlänkar (den anonyma chatten) svarar inte. Testchatten inne i
    # appen bär den inloggades X-Snajp-User och svarar som vanligt, mot
    # kundens egen kunskapsbas. Prövat på den inloggades rubrik och inte på
    # `anonym`, så att ett anrop utan både användare och adress (som `anonym`
    # släpper förbi) inte heller svarar (fail closed).
    if not x_snajp_user:
        from .. import testlage

        await testlage.kraev_ej_testlage(
            request.app.state.storage, tenant["tenant_id"], slug=testlage.slug_ur(tenant)
        )
    # En fråga från den anonyma vägen bär bara en chattsession eller ingen adress,
    # samma regel som Next-vägen (app/api/snajp-support/chat/route.ts) och läsvägen
    # /api/chat/samtal. Agentens kontext laddas utifrån adressen, så att webbens väg
    # inte får vara den enda grinden. Den anonyma vägen känns igen på huvudena bara
    # den sätter; kundens egen integration och de inloggade vägarna rörs inte.
    # Samma sak för fälten som bara en inloggad väg sätter: Next-vägen tar bort dem.
    if _fran_anonyma_vagen(request.headers, x_snajp_user) and (
        (payload.customer_email and session is None) or _bara_inloggades_falt(payload)
    ):
        raise HTTPException(status_code=422, detail="Bara chattsessioner kan fråga här.")
    ip_id = (
        rate_limit_db.chatt_ip_id(tenant["tenant_id"], request.headers.get("x-snajp-klient-ip"))
        if anonym
        else None
    )
    # Den publika demon (chatten utan kund) märks av Next-proxyn, som är den
    # som vet att ingen kund angavs. Demon behåller de tak den hade: sina
    # lägre tal per besökare, och kundens tak i LLM-anrop, som är demons enda
    # tak över alla besökare tillsammans. Huvudet kräver kundens nyckel för
    # att nå hit, och det ger alltid snävare tak än en kunds chatt har.
    demochatt = request.headers.get("x-snajp-demochatt") == "1"
    slug = await _slug_for_chattak(request.app.state.storage, tenant["tenant_id"]) if anonym else None
    anonyma = (
        rate_limit_db.anonyma_chattscopes(
            tenant["tenant_id"], session=session, ip_id=ip_id, slug=slug, demo=demochatt
        )
        if anonym
        else []
    )
    if anonym:
        # En kunds anonyma chatt räknas i frågor på sina egna tak, kundens
        # inräknat. Kundens vanliga tak i LLM-anrop gäller de inloggade
        # vägarna (testchatten, skanningen, kanalerna) och rörs inte härifrån.
        # Demon har inget eget tak per kund i frågor och behåller därför
        # kundens tak i LLM-anrop ovanpå sina egna.
        scopes = scopes + anonyma if demochatt else anonyma

    # Dubbelsändningsskyddet prövas FÖRE taken: ett omförsök av ett meddelande
    # som redan tagits emot ska få sitt jobb tillbaka, också om just det
    # meddelandet var det som nådde taket.
    jobs = request.app.state.jobs
    idem = _idem_nyckel(tenant["tenant_id"], session, payload.klient_id)
    if idem:
        befintligt = await jobs.hitta_reserverat(idem)
        if befintligt and await _dott_i_kon(jobs, befintligt):
            # Ingen arbetare har tagit jobbet, och ingen lär göra det. Frågan
            # får ett nytt försök i stället för att vänta på det döda. Jobbet
            # märks övergivet, så att dess post i strömmen inte körs om
            # arbetarna kommer tillbaka (hantera_strom_jobb), och bokförs som
            # ett fel: en kö som ingen läser syntes annars inte i något larm.
            await _stang_dott_jobb(jobs, befintligt, idem)
            await chattlarm.bokfor(
                request.app.state.storage,
                tenant_id=tenant["tenant_id"],
                job_id=befintligt,
                lyckades=False,
                ms=KOTID_GRANS_S * 1000,
                klass="kotid",
            )
            befintligt = None
        if befintligt:
            return {"job_id": befintligt, "status": "processing", "dubblett": True}

    try:
        await rate_limit_db.enforce(request.app.state.storage, scopes)
    except rate_limit_db.RateLimitDbExceededError as error:
        # 429 med svenskt besked och en kod. En slut kvot är inte ett fel i
        # koden, och meddelandet ska gå att förstå utan att läsa loggen.
        # Chatten översätter koden (lib/snajp/chattbesked.ts); texten är det
        # en äldre klient visar.
        await chattlarm.bokfor_stopp(request.app.state.storage, tenant_id=tenant["tenant_id"], slag=error.kod)
        raise HTTPException(status_code=429, detail={"message": str(error), "kod": error.kod}) from error

    # Supportbudgeten (app/budget.py): dygnstaket i tokens, med 80 %-larm.
    # Prövas EFTER timtaket — timtaket är billigare att räkna och den som
    # slår i båda ska få dygnsbeskedet sist, inte först.
    try:
        await kontrollera_support_budget(request.app.state.storage, tenant["tenant_id"])
    except SupportBudgetExceededError as error:
        await chattlarm.bokfor_stopp(request.app.state.storage, tenant_id=tenant["tenant_id"], slag="budget")
        raise HTTPException(status_code=429, detail={"message": str(error), "kod": "budget"}) from error

    # Kön prövas sist av avvisningarna: den är gemensam för alla kunder, och
    # den som redan nått sitt eget tak ska få det beskedet. Är kön längre än
    # någon hinner vänta tas frågan inte emot, och ingenting bokförs.
    chattstrom = getattr(request.app.state, "chattstrom", None)
    if chattstrom is not None:
        try:
            vantande = await chattstrom.kolangd()
        except Exception:  # noqa: BLE001 — en kölängd som inte går att läsa stänger inte chatten
            vantande = None
        if vantande is not None and vantande > MAX_VANTANDE:
            await chattlarm.bokfor_stopp(request.app.state.storage, tenant_id=tenant["tenant_id"], slag="ko_full")
            raise HTTPException(
                status_code=429,
                detail={"message": KO_FULL_TEXT, "kod": "ko_full"},
                headers={"Retry-After": "30"},
            )

    # Testläget (app/testlage.py, Anton 2026-12-03): högst DAGSTAK supportärenden
    # per dygn, ett eget tak bredvid körningarnas. Ett nytt samtal (chattens
    # sessionsadress, `customer_email`) bokar en plats; följdmeddelanden i
    # samma samtal samma dygn kostar ingen. Efter alla avvisningar ovan, så att
    # ett stoppat anrop aldrig äter en plats. En vanlig kund rörs inte: sluggen
    # ur nyckeln avgör utan läsning.
    from .. import testlage

    # Högst MAX_MEDDELANDEN kundmeddelanden per samtal (Anton 2026-12-03), också
    # dem: det sjätte svarar 429 `testlage_meddelanden`.
    arende = (
        await testlage.boka_supportmeddelande(
            request.app.state.storage, tenant["tenant_id"], nyckel=payload.customer_email
        )
        if await testlage.ar_testlage(request.app.state.storage, tenant["tenant_id"], slug=testlage.slug_ur(tenant))
        else None
    )
    try:
        return await _ta_emot(
            request, payload, tenant, attachments, scopes, anonyma, jobs, idem, chattstrom,
            x_snajp_user=x_snajp_user, is_demo=is_demo, anonym=anonym, ip_id=ip_id, slug=slug,
            demochatt=demochatt,
        )
    except _Dubblett as dubblett:
        # Samma meddelande togs redan emot: det har redan bokat sin plats.
        await testlage.slapp_arende(request.app.state.storage, tenant["tenant_id"], arende)
        return {"job_id": dubblett.job_id, "status": "processing", "dubblett": True}
    except BaseException:
        # Frågan togs inte emot: platserna släpps.
        await testlage.slapp_arende(request.app.state.storage, tenant["tenant_id"], arende)
        raise


class _Dubblett(Exception):
    """Samma meddelande hann tas emot av ett annat anrop (`jobs.reservera`)."""

    def __init__(self, job_id: str) -> None:
        super().__init__(job_id)
        self.job_id = job_id


async def _ta_emot(
    request: Request, payload: ChatRequest, tenant: dict, attachments, scopes, anonyma, jobs, idem, chattstrom,
    *, x_snajp_user, is_demo, anonym, ip_id, slug, demochatt,
) -> dict:
    """Jobbet skapas och köas (delat ur `chat` för testlägets platssläpp)."""
    # Jobbet skapas som "queued": det väntar på en arbetare. _process märker
    # det "processing" när arbetet börjar.
    if idem:
        job_id, nytt = await jobs.reservera(idem, tenant_id=tenant["tenant_id"], status="queued")
        if not nytt:
            # Samma meddelande hann tas emot av ett annat anrop under tiden.
            # Kastas för testläget (platsen släpps), fångas i `chat`.
            raise _Dubblett(job_id)
    else:
        job_id = await jobs.create(tenant_id=tenant["tenant_id"], status="queued")

    # Ett anrop bokförs redan nu på de anonyma taken, så att en skur av
    # samtidiga frågor räknas innan den första körningen är klar.
    await rate_limit_db.forboka(request.app.state.storage, anonyma)

    if chattstrom is not None:
        # Strömvägen (Fas R1): jobbet körs av en worker-process — kanske en
        # annan än den som svarar på det här anropet — och överlever en
        # deploy av DEN HÄR processen. Se app/jobs/stream.py och INV-JOB-001.
        #
        # x-snajp-user och is_demo skickas som RÅA primitiver, ALDRIG som
        # Scope-objekt: ett Scope är inte JSON-serialiserbart som sig
        # självt, och att pickla/serialisera dataklassen hade bakat in ett
        # internt datakontrakt i Redis-nyttolasten. hantera_strom_jobb
        # rekonstruerar scopes med samma rate_limit_db.scopes_for.
        post = (
            {
                "job_id": job_id,
                "tenant_id": tenant["tenant_id"],
                "message": payload.message,
                "subject": payload.subject,
                "channel": payload.channel,
                "customer_email": payload.customer_email,
                "customer_name": payload.customer_name,
                "attachments": attachments,
                "rate_limit_user": x_snajp_user,
                "rate_limit_is_demo": is_demo,
                # De anonyma taken byggs om av hantera_strom_jobb ur de här
                # två och customer_email. Adressen följer bara med som avtryck.
                "rate_limit_anonym": anonym,
                "rate_limit_ip_id": ip_id,
                "rate_limit_slug": slug,
                "rate_limit_demochatt": demochatt,
                "is_test": payload.is_test,
                # Tappades först (2026-10-05): rekonstruktionen i
                # hantera_strom_jobb byggde ChatRequest utan fältet, så
                # sifferblocket försvann EXAKT i drift (Redis-vägen) men
                # aldrig lokalt (paritetsvägen). Varje nytt ChatRequest-fält
                # måste med både här och i rekonstruktionen.
                "arbetsyta": payload.arbetsyta,
                # Samma regel: fältet måste med här OCH i rekonstruktionen.
                "sida": payload.sida,
                # Hjälpens lägesbild (2026-12-04), samma regel. Bara uppräkningar.
                "lage": payload.lage.model_dump() if payload.lage else None,
                # Kundens signerade tal (2026-12-04, del K), samma regel. Orört:
                # signaturen gäller exakt det som skickades.
                "lagesbild": payload.lagesbild,
            }
        )
        try:
            await chattstrom.enqueue(post)
        except Exception as fel:  # noqa: BLE001 — frågan får inte bli kvar som ett dött jobb
            # Jobbet finns men kom aldrig in i kön. Det märks misslyckat och
            # reservationen släpps, så att besökarens nästa försök med samma
            # fråga får ett nytt jobb. Förut svarade samma fråga med det döda
            # jobbet i upp till en timme.
            logger.warning("chatt: köläggningen föll för jobb %s (%s)", job_id, type(fel).__name__)
            await _stang_dott_jobb(jobs, job_id, idem)
            await chattlarm.bokfor_stopp(
                request.app.state.storage, tenant_id=tenant["tenant_id"], slag="kunde_inte_ta_emot"
            )
            raise HTTPException(
                status_code=503, detail={"message": ALLMANT_FEL, "kod": "kunde_inte_ta_emot"}
            ) from fel
    else:
        # Paritetsvägen — OFÖRÄNDRAD i minsta detalj, det är den hela
        # testsviten redan bevisar (t.ex. tests/test_api.py).
        asyncio.create_task(
            omfang.bakgrund(_process(request.app.state, job_id, tenant["tenant_id"], payload, attachments, scopes))
        )
    return {"job_id": job_id, "status": "processing"}


#: Chattfönstrets besökare identifieras av en slumpad sessionsnyckel
#: (components/snajp/SupportChat.tsx: `<uuid>@session.snajp.se`). Bara SÅDANA
#: identiteter kan läsas tillbaka anonymt. En riktig e-postadress (en tenant
#: som integrerar /api/chat med kundens mejl) går att gissa — en sessionsnyckel
#: är en 122-bitars hemlighet som bara besökarens egen flik känner till.
_SESSIONSDOMAN = "@session.snajp.se"


@router.post("/api/chat/samtal")
async def hamta_samtal(
    request: Request, payload: SamtalRequest, tenant: dict = Depends(require_tenant)
) -> dict:
    """Samtalet för en chattsession: läget och meddelandena (bd snipe-1fl).

    Chattfönstret pollar den här efter en överlämning för att visa
    medarbetarens svar i SAMMA fönster, och läser hela samtalet när en
    besökare öppnar sin sessionslänk igen. En okänd session är inte ett fel —
    det är en besökare som inte skrivit något ännu — och skapar ingen kundrad.
    """
    from ..agent import overlamning
    from ..agent.support_agent import ar_overlamnat

    email = payload.customer_email.strip().lower()
    if not email.endswith(_SESSIONSDOMAN):
        raise HTTPException(
            status_code=422, detail="Bara chattsessioner kan läsas tillbaka här."
        )
    storage = request.app.state.storage
    kund = await storage.find_customer(tenant["tenant_id"], email=email)
    if not kund:
        return {"overlamnad": False, "meddelanden": []}
    samtal = await storage.get_chat_state(tenant["tenant_id"], kund["id"])
    rader = await overlamning.samtalsutskrift(storage, tenant["tenant_id"], kund["id"])
    return {
        "overlamnad": ar_overlamnat(samtal),
        "meddelanden": [
            # Bara det chattfönstret visar — inget ärende-id, ingen orsakskod.
            {"id": r["id"], "author": r["author"], "content": r["content"], "created_at": r["created_at"]}
            for r in overlamning.efter(rader, payload.efter)
        ],
    }


#: Vad chattfönstret får veta medan jobbet går: ett av fyra skeden, inte
#: stegens interna namn. Texterna står i webben (lib/snajp/chattfas.ts).
_FASER = {
    "cs:ticket-triage": "laser",
    "cs:customer-research": "soker",
    "cs:draft-response": "skriver",
    "snajp:humanizer-svenska": "skriver",
    "snajp:retention-conversation": "skriver",
    "cs:customer-escalation": "kontrollerar",
    "cs:kb-article": "kontrollerar",
}


#: Jobbfelets text (efter `oversatt_felstext`) → stabil kod som ytan
#: översätter (lib/leads/felkoder.ts:KUNDFELKODER). Jobbposten lagrar bara
#: texten, så koden härleds här vid läsning, gamla lagrade fel inräknade.
#: Tidsgränstexten skrivs av app/jobs/store.py.
_FELKODER = {
    EGEN_PRODUKT_SAKNAS: SAKNAR_PRODUKT,
    KUNDTEXT_KREDITSLUT: "kreditslut",
    KUNDTEXT_KVOT: "kvot",
    TIDSGRANS_FEL: "tidsgrans",
    # Chattens allmänna besked. Koden gör att chatten kan visa sin egen text
    # på besökarens språk i stället för den svenska härifrån.
    ALLMANT_FEL: "allmant",
}


def _felkod(fel: str | None) -> str | None:
    """Kodens väg ur texten. Beskrivningsfelet bär ett tal som varierar och
    känns därför igen på sin inledning, de övriga på hela texten."""
    if not fel:
        return None
    if fel.startswith(BESKRIVNING_INLEDNING):
        return SAKNAR_BESKRIVNING
    return _FELKODER.get(fel)


async def _jobbet_syns(state: Any, tenant_id: str, job: dict) -> bool:
    """Ligger jobbet inom användarens omfång (app/omfang.py)? En Iris-körning
    bär sin produkt och den som startade den; ett jobb för ett prospekt syns
    när prospektet syns. Utan aktivt omfång syns allt, som förut, och lagringen
    läses då inte alls (appens tillstånd behöver inte ens ha en)."""
    from .. import omfang
    from ..jobs import bakgrund

    if omfang.aktivt() is None:
        return True
    # Arbete ur jobs/bakgrund.starta syns för den som startade det (granskningen RM1).
    if not bakgrund.syns(job):
        return False
    resultat = job.get("result") if isinstance(job.get("result"), dict) else {}
    if isinstance(resultat.get("korning"), dict) and not omfang.syns_korning(resultat["korning"]):
        return False
    prospekt = resultat.get("prospect_id") or job.get("prospect_id")
    if prospekt and await state.storage.get_prospect(tenant_id, str(prospekt)) is None:
        return False
    return True


@router.get("/api/jobs/{job_id}")
async def get_job(
    request: Request, job_id: str, tenant: dict = Depends(require_tenant)
) -> dict:
    job = await request.app.state.jobs.get(job_id)
    if not job or job.get("tenant_id") != tenant["tenant_id"]:
        raise HTTPException(status_code=404, detail="Jobbet finns inte eller har städats bort.")
    if not await _jobbet_syns(request.app.state, tenant["tenant_id"], job):
        # Utanför användarens insyn (planen P11): samma svar som ett jobb som inte finns.
        raise HTTPException(status_code=404, detail="Jobbet finns inte eller har städats bort.")
    # Läsvägens skyddsnät: jobbfel skrivs på många ställen, och råtext från
    # leverantören ("Error code: 429 - [{'error': ...}]") har nått kundytan
    # den här vägen. Översättningen här täcker varje pollande yta på en
    # gång — gamla redan-lagrade fel inräknade. Icke-kvotfel passerar orörda.
    fel = oversatt_felstext(job.get("error"))
    resultat = utan_stegtexter(job.get("result"))
    if isinstance(resultat, dict):
        # En Iris-körnings resultat bär hela tillståndet: samma skärning av
        # motorns arbetsminne som /api/leads/korningar (SEC-04 2026-11-29).
        from .adminbevis import har_adminbevis
        from .leads import _utan_kandidater

        resultat = _utan_kandidater(resultat, drift=await har_adminbevis(request, tenant))
    svar = {
        "status": job["status"],
        "result": resultat,
        "error": fel,
    }
    # Ett känt fel bär sin kod bredvid den svenska texten; ytan översätter
    # koden (lib/leads/felkoder.ts). Additivt: `error` är oförändrat.
    kod = _felkod(fel)
    if kod:
        svar["error_kod"] = kod
    if job["status"] == "queued":
        # Frågan väntar på en arbetare. Efter några sekunder får besökaren
        # veta det, i stället för en fasrad som står stilla.
        if float(job.get("kotid_s") or 0) > KO_BESKED_EFTER_S:
            svar["fas"] = "ko"
    elif job.get("steg") and job["status"] not in ("completed", "failed"):
        svar["fas"] = _FASER.get(str(job["steg"]), "arbetar")
    # Arbete som räknar sig fram (massutskick: `klara` av `totalt`), se
    # app/jobs/bakgrund.py.
    if job.get("forlopp"):
        svar["forlopp"] = job["forlopp"]
    return svar
