"""Leads-API: kontextdokument (Fas A), prospekt, research (Fas B),
outreach-utkast (Fas C), samt körningsloggen som gör hela research-processen
granskningsbar från dashboarden.

Onboarding är ALDRIG ett hårt hinder: /api/leads/onboarding/status visar vad
som saknas, och kontextpaketet byggs alltid (med explicita luckmarkeringar)
så att Fas B/C kan köra på det som finns i stället för att dödlåsa sig.
"""

import asyncio
import json
import logging
import re
import time
import uuid
import weakref
from datetime import date, datetime, timedelta, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ValidationError

from .. import kunskapsluckor, omfang
from ..config import CATEGORY_LABELS, DEFAULT_TENANT_ID, get_settings
from ..granskare import session as granskarsession
from ..jobs.stadare import (
    UPPGIVET_JOBB,
    UPPGIVET_LISTA,
    avregistrera_aktiv,
    faila_jobb_om_oppet,
    registrera_aktiv,
    stada_tenant,
)
from ..kvotfel import ar_kreditslut, kundtext_for, larma_kreditslut
from ..leads import existens, sidhamtning, sparad_research, upptagna
from ..leads import produkter as produkter_modul
from ..leads import upplagg as upplagg_modul
from ..leads.sources import merinfo
from ..leads.webbsignal import mat_webbplats
from ..leads.moten import installningar_ur as moten_installningar
from ..leads.moten import for_kunden as moten_for_kunden
from ..leads.moten import normalisera as moten_normalisera
from ..leads.autonomy import LEVELS as AUTONOMY_LEVELS
from ..leads.autonomy import describe as describe_autonomy
from ..leads.autonomy import kan_aktivera_auto_send
from ..leads.autonomy import normalize as normalize_autonomy
from ..leads.befordran import saknade_falt
from ..leads.rollkoppling import med_rollflagga
from ..leads import automation, crm_synk, erbjudanden, eskalering, svarston, utkaststruktur, webblank
from ..leads.business_context import (
    MissingBusinessContextError,
    ar_ifyllt as business_context_ar_ifyllt,
)
from ..leads.budget import LeadsBudgetExceededError, kontrollera_leads_budget
from ..leads.exempelbolag import bygg_exempelbolag
from ..leads.context_pack import (
    _med_overrides,
    build_context_pack,
    materialize_product_marketing,
)
from ..agentcore.insyn import samla_anrop
from ..leads.discovery import (
    DiscoveryError,
    LAGLIG_GRUND_EGEN_WEBB,
    hitta_bolag,
    sla_upp_webbplats,
    webbplats_ar_bolagets,
)
from ..leads.geo import beskriv_region, kanda_regioner
from ..leads.icp import (
    MAX_PROSPECTS_TAK,
    SMAFORETAG_ANSTALLDA,
    IcpValidationError,
    normalize_icp,
    validate_icp,
)
from ..leads.icp import is_empty as icp_ar_tomt
from ..leads.halsning import normalisera_utkast
from ..leads.signatur import bygg_signaturtext, dela_utkast, halsning_i, med_signatur_fore_fot, sla_ihop
from ..leads.signatur import for_trad_id
from ..leads.signatur import normalisera as normalisera_signatur
from ..leads.sni import SNI_NAMN, beskriv_kod
from ..leads.onboarding_state import REQUIRED_KINDS, get_onboarding_state
from ..leads import korning as iris_korning
from ..leads import listvy, omprova, sandplan, utkaststatus
from ..leads.profil import las_kundtext, sakerstall_profil, slå_ihop, som_icp
from ..jobs import bakgrund
from . import dubbelstart
from .stegtexter import utan_stegtexter
from .. import testlage
from .adminbevis import har_adminbevis
from .deps import kraev_uuid, require_tenant
from .leads_produkter import require_skrivande_tenant
from ..agent.leads_research_v2 import las_produkter
from ..agentcore.baka_in import baka_in
from ..leads import onskemal
from ..leads.malgruppsgrind import normalisera as malgruppsgrind_normalisera
from ..leads.profil import validera_segment
from ..leads.soul import SOUL_KIND, SOUL_MAX_CHARS
from .schemas import (
    AgentFeedbackRequest,
    GodkannForslagRequest,
    BefordraRequest,
    ContextDocRequest,
    ExempelbolagRequest,
    LeadsBatchRequest,
    ErbjudandenRequest,
    LeadsConfigRequest,
    KombineraListorRequest,
    LeadsListaRequest,
    SchemalaggRequest,
    TillbakaTillIrisRequest,
    TillIrisRequest,
    LeadsRunOverrides,
    ProspectPatchRequest,
    OnboardingChatRequest,
    OutreachDraftRequest,
    ProcessaOmRequest,
    ProspectRequest,
    ProspectSourceRequest,
    ProspektsvarRequest,
    ProvmejlRequest,
    ResearchStepRequest,
    OnskemalRequest,
    SoulRequest,
)

router = APIRouter()
logger = logging.getLogger("snajp-support.leads")

_FEL_INGEN_MALGRUPP = (
    "Iris vet inte vad ni säljer än. Fyll i Affärskontext under Inställningar "
    "(vad ni säljer och till vem), eller fyll i bolag ni själva vill träffa."
)
_FEL_INGA_TRAFFAR = (
    "Inga bolag hittades som matchar målgruppen. Prova en bredare "
    "bransch eller region, eller fyll i bolag ni själva vill träffa."
)
_FEL_SOKNING = (
    "Kunde inte söka efter bolag just nu. Försök igen, eller fyll i Egna bolag."
)


def _har_sokbar_malgrupp(icp: dict) -> bool:
    return bool(
        icp.get("industries") or icp.get("geography") or icp.get("must_have") or icp.get("sni_codes")
    )


async def _larma_vid_kreditslut(app_state, tenant_id: str, fel: Exception) -> None:
    """Kreditslut i ett bakgrundsjobb: larma oss (dygnsdeduplicerat).

    Kundtexten skrivs av felvägen själv (_jobbfeltext nedan); det här är den
    andra halvan av samma beslut: kunden ska aldrig vara den som upptäcker
    att krediterna är slut."""
    if ar_kreditslut(fel):
        await larma_kreditslut(app_state.storage, tenant_id=tenant_id, kalla="leads", fel=fel)


#: Jobbfel som kommer från AI-leverantören eller transporten men inte är
#: kvotklassen. Råtexten ("Error code: 403 - [{'error': ...}]") hör hemma i
#: loggen, inte i kundens jobbruta.
_FEL_INTERNT = (
    "Körningen kunde inte slutföras på grund av ett fel hos oss. Felet är "
    "loggat — kör om den, och hör av dig om det upprepas."
)
_FEL_EJ_KORBAR = (
    "Iris kan inte köras just nu. Felet ligger hos oss och är loggat. "
    "Försök igen om en stund, och hör av dig om det upprepas."
)
_FEL_UTKAST = (
    "ett fel hos oss stoppade det. Felet är loggat — kör Processa om för ett "
    "nytt försök."
)
_FEL_LISTBYGGE = (
    "Listan kunde inte byggas på grund av ett fel hos oss. Felet är loggat och "
    "inga halvfärdiga rader sparades — beställ listan igen."
)
_FEL_INGEN_MALGRUPP_LISTA = (
    "Listan behöver något att söka efter. Ange en titel eller roll, en bransch "
    "eller en region — eller spara en målgrupp i leadsinställningarna — och "
    "beställ igen."
)

#: Moduler vars undantag bär leverantörens eller transportens råtext.
# redis/asyncpg sedan 2026-10-09: "max number of clients reached" nådde kunden
# ordagrant på engelska i körningslistan. Infrastrukturens fel är våra, inte
# kundens att tolka; de loggas och kunden får _FEL_INTERNT.
_LEVERANTORSMODULER = ("openai", "httpx", "httpcore", "google", "agents", "redis", "asyncpg", "psycopg2")


def _ar_leverantorsfel(fel: BaseException) -> bool:
    led: BaseException | None = fel
    for _ in range(5):
        if led is None:
            return False
        if getattr(led, "status_code", None) is not None:
            return True
        if type(led).__module__.split(".", 1)[0] in _LEVERANTORSMODULER:
            return True
        led = led.__cause__ or led.__context__
    return False


#: Fel som bara en utvecklare kan läsa. "'NoneType' object has no attribute
#: 'get'" och pydantics engelska fältlista är inte våra domänfel, men de ärver
#: eller liknar dem (JSONDecodeError och ValidationError är ValueError), och
#: gick därför rakt ut i kundens körningsruta som "egen" feltext. De loggas av
#: anroparen och kunden får reservmeningen.
_PROGRAMFEL: tuple[type[BaseException], ...] = (
    LookupError,
    TypeError,
    AttributeError,
    NameError,
    AssertionError,
    ArithmeticError,
    UnicodeError,
    NotImplementedError,
    RecursionError,
    OSError,
    json.JSONDecodeError,
    ValidationError,
)


def _ar_programfel(fel: BaseException) -> bool:
    return isinstance(fel, _PROGRAMFEL)


def _jobbfeltext(fel: BaseException, *, reserv: str = _FEL_INTERNT) -> str:
    """Den mening ett misslyckat leads-jobb bär ut till kunden.

    Kvotklassen får sin ärliga text (KUNDTEXT_KREDITSLUT utan "försök igen",
    eller KUNDTEXT_KVOT). Övriga leverantörsfel får en fast mening — aldrig
    råtexten. Våra EGNA domänfel (ValueError("Prospektet saknar …") och
    liknande) passerar som förut: de är skrivna för att läsas, och att gömma
    dem bakom en generisk mening vore att gömma diagnosen. Programfel
    (_PROGRAMFEL) är inte skrivna för att läsas och får reservmeningen. Fram till
    2026-09-13 bar jobbet str(fel) för allt, och kreditslutet nådde kunden
    bara tack vare läsvägens översättning — som inte ser draft_note eller
    lead_lists.felorsak.
    """
    kundtext = kundtext_for(fel)
    if kundtext:
        return kundtext
    if _ar_leverantorsfel(fel) or _ar_programfel(fel):
        return reserv
    return str(fel) or reserv


#: Lat städning högst så här ofta per tenant. Se _stada_lat.
_STADA_LAT_S = 60.0


async def _stada_lat(app_state, tenant_id: str) -> None:
    """Lat städning vid läsning (app/jobs/stadare.py). Får aldrig fälla läsningen.

    Högst en gång per minut och tenant: den letar jobb och listor som hängt i
    MINUTER, men kördes vid varje läsning — två skrivande transaktioner per
    hämtning, och listvyn pollar var femte sekund (2026-10-10)."""
    if granskarsession.endast_lasning():
        # Granskarens session (uppgift 2.1) städar inte: kundens nästa läsning gör det.
        return
    # Tidpunkterna bor på app_state: de hör till appinstansen, inte modulen.
    senast = getattr(app_state, "senast_stadad_lat", None)
    if senast is None:
        senast = {}
        app_state.senast_stadad_lat = senast
    nu = time.monotonic()
    if nu - senast.get(str(tenant_id), -_STADA_LAT_S) < _STADA_LAT_S:
        return
    senast[str(tenant_id)] = nu
    try:
        await stada_tenant(app_state, tenant_id)
    except Exception:  # noqa: BLE001 — kunden ska se sina listor även om städningen hickar
        logger.exception("Lat städning misslyckades för %s", tenant_id)


def _http_feltext(fel: HTTPException) -> str:
    detalj = fel.detail
    return detalj if isinstance(detalj, str) else _FEL_INGA_TRAFFAR


#: Etiketter affärskontexten är skriven med. Onboardingen bygger `product` som
#: en fältlista ("Organisationsnummer: … / Webbplats: … / Vad vi säljer: …"),
#: och den formen är gjord för att LÄSAS av agenten, inte för att stoppas in i
#: en mening.
_KONTEXTETIKETTER = (
    "vad vi säljer",
    "vi säljer",
    "produkt",
    "produkten",
    "erbjudande",
    "erbjudandet",
)

#: Rader som aldrig hör hemma i en pitch, hur tidigt de än står i dokumentet.
_HOPPA_OVER = ("organisationsnummer", "webbplats", "hemsida", "org.nr", "särskilt fokus")


def _produktrad(text: str, *, max_tecken: int = 180) -> str:
    """Vad kunden säljer, formulerat så att det kan följa efter "Vi säljer ".

    ## Vad som gick fel utan den här

    Uppmätt mot dev-deployen: pitchen sa

        "Vi säljer Vad vi säljer: Inredning och utemiljö för företag …"

    Affärskontexten är en FÄLTLISTA — onboardingen skriver den så — och att ta
    dess första mening rakt av tar med etiketten. Läsaren ser inte ett mejl med
    ett skarvfel; hen ser ett bolag som inte läst sitt eget utskick.

    ## Ordningen

    1. Leta efter fältet som faktiskt beskriver produkten och ta det som står
       EFTER kolonet.
    2. Annars första meningen som inte är org.nr, webbplats eller fokus.
    3. Första bokstaven gemeniseras: raden fortsätter en mening som redan
       börjat, och versalen mitt i den läser som ett citat.

    Tom sträng returneras oförändrad — anroparen har en tydlig platshållare, och
    en tom plats är bättre än en halv rubrik mitt i ett mejl.
    """
    rader = [rad.strip(" -•\t") for rad in (text or "").splitlines() if rad.strip()]
    if not rader:
        return ""

    kandidat = ""
    for rad in rader:
        etikett, _, resten = rad.partition(":")
        nyckel = etikett.strip().lower()
        if resten.strip() and nyckel in _KONTEXTETIKETTER:
            kandidat = resten.strip()
            break
        if resten.strip() and nyckel in _HOPPA_OVER:
            continue
        if not kandidat:
            # Ingen etikett vi känner igen — men raden kan ändå vara texten.
            kandidat = rad if not resten.strip() else resten.strip()

    rent = " ".join(kandidat.split())
    if not rent:
        return ""

    punkt = rent.find(". ")
    if 0 < punkt <= max_tecken:
        rent = rent[:punkt]
    else:
        rent = rent[:max_tecken]
    rent = rent.rstrip(" .,;:-–—")

    # "Inredning och utemiljö" -> "inredning och utemiljö". Bara första
    # tecknet: ett egennamn längre in i raden ska behålla sin versal.
    return rent[:1].lower() + rent[1:] if rent else rent


def _require_live_llm() -> None:
    if get_settings().is_simulation():
        # Orsaken är vår (ingen modellnyckel i miljön, se DEPLOY_KEYS.md) och
        # hör hemma i loggen. Kunden fick förut variabelnamnet och filnamnet.
        logger.error(
            "Leads-ytan anropades utan riktig LLM-nyckel (simuleringsläge). "
            "Sätt modellnyckeln för miljön, se DEPLOY_KEYS.md."
        )
        raise HTTPException(status_code=503, detail=_FEL_EJ_KORBAR)


def _valj_leads_kedja():
    """(research_fn, draft_fn) enligt settings.leads_pipeline.

    V2 (1 research-anrop + 2 utkastanrop, app/agent/leads_research_v2.py)
    är opt-in via env LEADS_PIPELINE=v2 tills benchmarken godkänt den —
    se research_playbook.RESEARCH_V2 för hela resonemanget. Importerna är
    uppskjutna av samma skäl som övriga agentimporter i den här filen."""
    from ..agent.leads_agent import run_outreach_draft, run_research_step

    if get_settings().leads_pipeline == "v2":
        from ..agent.leads_research_v2 import run_outreach_draft_v2, run_research_step_v2

        return run_research_step_v2, run_outreach_draft_v2
    return run_research_step, run_outreach_draft


async def _kraev_leads_budget(storage, tenant_id: str) -> None:
    """Budgetgrinden (app/leads/budget.py) som HTTP-svar: 429 med det
    svenska beskedet när dygnstaket är nått. Anropas av varje endpoint som
    STARTAR nya LLM-jobb — batch, processa-om och direktutkastet — innan
    något köas. En slut budget är inte ett fel i koden (samma resonemang
    som chattens 429 i app/api/chat.py)."""
    try:
        await kontrollera_leads_budget(storage, tenant_id)
    except LeadsBudgetExceededError as error:
        raise HTTPException(status_code=429, detail=str(error)) from error


# -- Fas A: kontextdokument och onboarding-status -------------------------


@router.post("/api/leads/context-docs", status_code=201)
async def add_context_doc(
    request: Request, payload: ContextDocRequest, tenant: dict = Depends(require_tenant)
) -> dict:
    storage = request.app.state.storage
    doc = await storage.save_context_doc(
        tenant["tenant_id"], kind=payload.kind, content=payload.content, source=payload.source
    )
    if payload.kind == "product_marketing":
        materialize_product_marketing(tenant["tenant_id"], payload.content)
    return {"doc": doc}


@router.get("/api/leads/context-docs")
async def list_context_docs(
    request: Request, tenant: dict = Depends(require_tenant), kind: str | None = None
) -> dict:
    docs = await request.app.state.storage.list_context_docs(tenant["tenant_id"], kind=kind)
    return {"docs": docs}


@router.get("/api/leads/onboarding/status")
async def onboarding_status(request: Request, tenant: dict = Depends(require_tenant)) -> dict:
    """Vad som saknas — underlaget för att trigga onboarding i efterhand."""
    state = await get_onboarding_state(request.app.state.storage, tenant["tenant_id"])
    return {
        "complete": state.complete,
        "started": state.started,
        "present": list(state.present),
        "missing": list(state.missing),
        "required": list(REQUIRED_KINDS),
    }


@router.get("/api/leads/context-pack")
async def get_context_pack(request: Request, tenant: dict = Depends(require_tenant)) -> dict:
    rendered, missing = await build_context_pack(request.app.state.storage, tenant["tenant_id"])
    return {"context_pack": rendered, "onboarding_missing": list(missing)}


@router.post("/api/leads/onboarding/chat")
async def onboarding_chat(
    request: Request, payload: OnboardingChatRequest, tenant: dict = Depends(require_tenant)
) -> dict:
    """Fas A: en tur i onboarding-samtalet. Kan köras när som helst, även i
    efterhand för att fylla luckor som upptäckts under research."""
    _require_live_llm()
    from ..agent.leads_agent import run_onboarding_turn

    result = await run_onboarding_turn(
        request.app.state.storage,
        tenant["tenant_id"],
        message=payload.message,
    )
    state = await get_onboarding_state(request.app.state.storage, tenant["tenant_id"])
    result["onboarding_missing"] = list(state.missing)
    return result


# -- Prospekt (ingången till hela pipelinen) ------------------------------


@router.post("/api/leads/prospects", status_code=201)
async def create_prospect(
    request: Request,
    payload: ProspectRequest,
    tenant: dict = Depends(require_tenant),
    # Query-parameter, inte ett fält i ProspectRequest: kroppen som skickas i
    # dag är EXAKT ProspectRequest-fälten (LeadsRunForm.tsx postar bara
    # {company_name}), och ett andra body-objekt i signaturen hade fått
    # FastAPI att kräva en nästlad kropp i stället — och tyst brutit varje
    # befintlig anropare.
    #
    # "Egna bolag" i en testkörning (LeadsRunForm.tsx, samma isTest-flagga som
    # skickas till /leads/runs/batch) skapar sina prospekt HÄR, samma väg som
    # en riktig kund. Utan flaggan landade de som origin='manual' — omöjliga
    # att skilja från kundens riktiga lista och oskyddade av send-guardens
    # spärr noll (migration 054). is_test=false (default) är oförändrat.
    is_test: bool = False,
) -> dict:
    prospect = await request.app.state.storage.create_prospect(
        tenant["tenant_id"],
        company_name=payload.company_name,
        contact_name=payload.contact_name,
        contact_email=payload.contact_email,
        origin="test" if is_test else "manual",
    )
    return {"prospect": await _utan_dold_bedomning(request, tenant, prospect)}


@router.post("/api/leads/prospects/exempel", status_code=201)
async def create_example_prospects(
    request: Request, payload: ExempelbolagRequest, tenant: dict = Depends(require_tenant)
) -> dict:
    """Exempelbolag som ligger inom ICP:t — vägen in för en tom arbetsyta.

    KRÄVER INTE en riktig LLM-nyckel, till skillnad från körningen den leder
    till. Generatorn är deterministisk (`leads/exempelbolag.py`), och en
    demonstrationsfunktion som bara fungerar när allt annat redan fungerar
    demonstrerar ingenting.

    Bolagen märks `origin='example'` och kan aldrig mejlas: scheduler-
    guarden slår upp kolumnen innan `provider.send()`.

    Bara demotenanten (Nordlys Handel) får skapa dem. Kundprofiler och
    Snajp Admin ska köra på riktiga bolag — exempelvägen där visade
    färdigskrivna pitchar och såg ut som en körning.
    """
    if tenant["tenant_id"] != DEFAULT_TENANT_ID:
        raise HTTPException(
            status_code=403,
            detail="Exempelbolag finns bara i demon. Lägg till bolag ni vill träffa, eller starta en körning mot befintliga prospekt.",
        )
    storage = request.app.state.storage
    settings_rad = await storage.get_agent_settings(tenant["tenant_id"], agent_type="leads")
    icp = dict(normalize_icp(settings_rad.get("icp")))

    # Överskrivningarna gäller den här genereringen, precis som de gäller
    # körningen de leder till — annars beskriver formulärets fält en målgrupp
    # och de skapade bolagen en annan.
    if payload.overrides is not None and payload.overrides.har_nagot():
        over = payload.overrides.model_dump(exclude_none=True)
        for nyckel in ("industries", "exclude_industries", "geography", "roles",
                       "must_have", "deal_breakers"):
            if nyckel in over:
                icp[nyckel] = over[nyckel]
        if "anstallda_min" in over or "anstallda_max" in over:
            storlek = dict(icp.get("company_size") or {})
            if "anstallda_min" in over:
                storlek["min"] = over["anstallda_min"]
            if "anstallda_max" in over:
                storlek["max"] = over["anstallda_max"]
            icp["company_size"] = storlek

    # Pitchen ska handla om KUNDENS produkt, inte om en påhittad.
    #
    # Texten hämtas ur affärskontexten (`product_marketing`), som kunden själv
    # skrivit. Saknas den lämnas en tydlig plats att fylla i stället för en
    # uppfunnen produkt: en påhittad produkt i ett exempelmejl är en text kunden
    # måste skriva OM, och den läser dessutom som att vi gissat vad de säljer.
    produktdoc = await storage.get_latest_context_doc(
        tenant["tenant_id"], kind="product_marketing"
    )
    produkt = _produktrad((produktdoc or {}).get("content", ""))

    skapade = []
    for bolag in bygg_exempelbolag(
        icp,
        antal=payload.limit,
        produkt=produkt,
        avsandare=tenant.get("tenant_name") or None,
        # Ett nytt frö per anrop. Knappen "Uppdatera" ska ge NYA bolag och nya
        # utkast — samma tre varje gång hade sett trasigt ut, och poängen med
        # att uppdatera är att se agenten formulera sig om ett annat läge.
        fro=payload.fro or uuid.uuid4().hex[:8],
    ):
        prospect = await storage.create_prospect(
            tenant["tenant_id"],
            company_name=bolag["company_name"],
            contact_name=bolag["contact_name"],
            origin="example",
            # Org.nr, ort, webbplats och storlek SPARAS, de skickas inte bara
            # tillbaka. Vyn som listar exempelbolagen är samma vy som listar
            # riktiga prospekt, och ett bolag som bara har ett namn ser ut som
            # ett prospekt vars research misslyckats.
            profil={
                "orgnr": bolag["orgnr"],
                "ort": bolag["ort"],
                "website": bolag["website"],
                "anstallda": bolag["anstallda"],
            },
        )
        skapade.append(
            {
                **prospect,
                # Beskrivningen och motiveringen härleds ur ICP:t och hör inte
                # hemma i en kolumn — de beror på vilket ICP som gällde vid
                # genereringen, och sparade hade de blivit osanna nästa gång
                # kunden ändrar sin målgrupp.
                "beskrivning": bolag["beskrivning"],
                "signal": bolag["signal"],
                "bransch": bolag["bransch"],
                "motivering": bolag["motivering"],
                # Utkastet som öppnas i Email Studio. Sparas INTE som ett
                # outreach_message: ingenting här har passerat send_guard, och
                # ett utkast i kön är ett utkast som kan godkännas av misstag.
                "pitch_subject": bolag["pitch_subject"],
                "pitch_body": bolag["pitch_body"],
                "pitch_varfor_nu": bolag["pitch_varfor_nu"],
            }
        )

    return {"created": skapade, "count": len(skapade)}


#: Listlägets sidstorlek: raderna är smala, så en kund med några tusen leads
#: får hela listan i ETT anrop i stället för sex i följd (2026-11-15).
LISTLAGE_SIDA = 5000


@router.get("/api/leads/prospects")
async def list_prospects(
    request: Request,
    limit: int = 500,
    offset: int = 0,
    lista: bool = False,
    tenant: dict = Depends(require_tenant),
) -> dict:
    """En sida leads, nyaste först. Sidan räknas på databasraderna (filtren
    nedan gör den kortare): `fler` säger om det finns en sida till och `nasta`
    var den börjar. Klienten hämtar tills `fler` är falskt (lib/leads/suite.ts:
    allaProspekt) — förut visades bara de 500 nyaste (main 2026-10-21: 1331).

    `lista=1` är Iris-listans läge (app/leads/listvy.py): bara det tabellen
    visar per rad, upp till LISTLAGE_SIDA rader per sida. Utan det: hela
    raden, som förut (bolagsregistret och kontaktvyn läser den)."""
    storage = request.app.state.storage
    sida = max(1, min(limit, LISTLAGE_SIDA if lista else 1000))
    offset = max(0, offset)
    tenant_id = tenant["tenant_id"]
    from ..leads import webbpool

    async def _i_research() -> set:
        # "Research pågår" (Sebbe 2026-10-07): ett Ny-bolag vars researchjobb
        # är köat eller körs visas med status researching. Härlett ur
        # liggaren, aldrig lagrat — se storage.list_prospekt_i_research.
        try:
            return await storage.list_prospekt_i_research(tenant_id)
        except Exception:  # noqa: BLE001 — en visningsdetalj får inte fälla listan
            logger.exception("Kunde inte läsa pågående research för %s.", tenant_id)
            return set()

    # Sju oberoende läsningar PARALLELLT, var och en på sin anslutning. I följd
    # var de 33 frågor och ~95 ms databastid per hämtning av Leads-fliken
    # (Server-Timing, 2026-10-10); nu är väntan den längsta, inte summan.
    async def _utkastjobb() -> dict:
        try:
            return await storage.utkastjobb_lage(tenant_id)
        except Exception:  # noqa: BLE001 — en visningsdetalj får inte fälla listan
            logger.exception("Kunde inte läsa utkastjobben för %s.", tenant_id)
            return {}

    # Sändtiden ur köns plan (leads/sandplan.py, 2026-11-16): "skickas 08:00"
    # om vart och ett av tusentals godkända utkast var inte sant med ett
    # dagstak. for_kund fäller aldrig listan (tom plan vid fel).
    nu = datetime.now(timezone.utc)
    prospects, kopplade, lagen, statuslogg, i_research, far_se_webb, utkastjobb, plan = await asyncio.gather(
        storage.list_prospects(
            tenant_id, limit=sida, offset=offset, kolumner=listvy.LISTKOLUMNER if lista else None
        ),
        storage.listkopplade_prospekt(tenant_id),
        storage.utkast_lagen(tenant_id),
        storage.list_status_logg(tenant_id),
        _i_research(),
        webbpool.far_se(storage, tenant_id),
        _utkastjobb(),
        sandplan.for_kund(storage, tenant_id, now=nu),
    )
    fler, nasta = len(prospects) == sida, offset + len(prospects)
    # Arkiverade (107) är dolda; `?arkiverade=1` listar just dem, så att de
    # går att återställa. Inget får se ut som raderat.
    arkiverade = request.query_params.get("arkiverade") == "1"
    # Bara leads som uppfyller kraven visas (Antons krav 2026-10-06): ett
    # bortvalt bolag med motiveringen "uppfyller inte ..." är brus för kunden.
    # Raden står kvar i databasen så att nästa sökning utesluter bolaget.
    # `?bortvalda=1` listar i stället just de bortvalda (Sebbe 2026-10-06:
    # inget får SE UT som raderat — ett dolt bolag måste gå att hitta igen;
    # raderas görs bara med uttrycklig handling).
    # Exempelbolag bara hos demotenanten, aldrig ringlistans bolag (regel 15)
    # eller en listas bakgrundsprospekt (110) — se listvy.synliga.
    prospects = listvy.synliga(
        prospects,
        tenant_id=tenant_id,
        kopplade=kopplade,
        arkiverade=arkiverade,
        bortvalda=request.query_params.get("bortvalda") == "1",
    )
    # Utkaststatusen per lead (app/leads/utkaststatus.py): EN fråga för hela
    # tenanten, samma härledning som körningsvyn och lådan läser.
    utkast = utkaststatus.per_prospekt(lagen, [p["id"] for p in prospects], now=nu, plan=plan)
    # Senaste händelse (Leads Suite): EN läsning av statusloggen, grupperad
    # här, i stället för en fråga per prospekt.
    senast: dict[str, str] = {}
    for rad in statuslogg:
        pid = str(rad["prospect_id"])
        if rad["created_at"] > senast.get(pid, ""):
            senast[pid] = rad["created_at"]
    # Webbplatsbedömningen är hemlig (Anton 2026-10-08): bara webbyråerna ser den.
    drift = await har_adminbevis(request, tenant)
    prospects = [webbpool.for_kund(p, far_se_webb, drift) for p in prospects]
    # rollkoppling_oklar: underlag för intresseavvägningen, härlett vid
    # läsning — se app/leads/rollkoppling.py för varför den inte lagras.
    # Listläget läser den inte, och projektionen saknar fälten den vilar på.
    rader = [
        {
            **(p if lista else med_rollflagga(p)),
            **utkaststatus.med_utkastjobb(utkast[str(p["id"])], utkastjobb.get(str(p["id"]))),
            "senaste_handelse_at": senast.get(str(p["id"])) or p.get("created_at"),
            **(
                {"status": "researching"}
                if (p.get("status") or "new") == "new" and str(p["id"]) in i_research
                else {}
            ),
        }
        for p in prospects
    ]
    return {
        "prospects": [listvy.listrad(r) for r in rader] if lista else rader,
        "fler": fler,
        "nasta": nasta,
    }


@router.get("/api/leads/prospects/fordelning")
async def prospekt_fordelning(request: Request, tenant: dict = Depends(require_tenant)) -> dict:
    """Antal leads per status och per kontaktväg — Översiktens munkdiagram
    (components/leads/LeadsDiagram.tsx). Samma leads som Iris-listan visar
    (listvy.synliga), räknade här i stället för i webbläsaren: diagrammet
    hämtade förut hela listan, 9,6 MB i sex anrop, för att räkna dem
    (development 2026-11-15). Står före /prospects/{id}, annars tas
    "fordelning" för ett id."""
    storage = request.app.state.storage
    tenant_id = tenant["tenant_id"]
    kopplade, i_research, lagen = await asyncio.gather(
        storage.listkopplade_prospekt(tenant_id),
        storage.list_prospekt_i_research(tenant_id),
        # Utkastens lägen, EN fråga som i listan: det nya gränssnittets översikt
        # räknar Att bearbeta utan leads vars utkast är godkänt (2026-12-01).
        storage.utkast_lagen(tenant_id),
    )
    rader: list[dict] = []
    offset = 0
    while True:
        sida = await storage.list_prospects(
            tenant_id, limit=LISTLAGE_SIDA, offset=offset, kolumner=listvy.FORDELNINGSKOLUMNER
        )
        rader += sida
        if len(sida) < LISTLAGE_SIDA:
            break
        offset += len(sida)
    synliga = listvy.synliga(rader, tenant_id=tenant_id, kopplade=kopplade)
    nu = datetime.now(timezone.utc)
    godkanda = [
        p["id"] for p in synliga
        if utkaststatus.harled(lagen.get(str(p["id"])), now=nu)["utkast_status"] == "godkant"
    ]
    return listvy.fordelning(synliga, i_research, godkanda)


@router.get("/api/leads/prospects/{prospect_id}")
async def get_prospect(
    request: Request, prospect_id: str, tenant: dict = Depends(require_tenant)
) -> dict:
    """Ett prospekt plus dess källor — underlaget till bolagssidan i arbetsytan.

    Fanns inte förut, och det syntes: `/dashboard/companies/<id>` renderade
    `findCompany()` ur Next-appens mock-data, som faller tillbaka på FÖRSTA
    exempelbolaget när id:t inte hittas. Varje klick på ett riktigt prospekt
    visade alltså Byggkompaniet Syds påhittade researchpromemoria under det
    riktiga bolagets namn — värre än en 404, eftersom sidan såg komplett ut.

    404 här är med flit ett riktigt 404: ett prospekt som inte finns i den här
    tenanten ska inte kunna skiljas från ett som aldrig funnits.
    """
    kraev_uuid(prospect_id, "Prospektet")
    prospect = await request.app.state.storage.get_prospect(tenant["tenant_id"], prospect_id)
    if not prospect:
        raise HTTPException(status_code=404, detail="Prospektet finns inte.")

    urls = await request.app.state.storage.list_prospect_source_urls(
        tenant["tenant_id"], prospect_id
    )
    # Sorterad lista och inte set: JSON har ingen mängdtyp, och en ordning som
    # varierar mellan anrop ger en sida som hoppar utan att något ändrats.
    from ..leads import webbpool

    prospect = webbpool.for_kund(
        prospect, await webbpool.far_se(request.app.state.storage, tenant["tenant_id"]),
        await har_adminbevis(request, tenant),
    )
    # Den som svarade senast när det inte är kontakten (fel 4, migration 175):
    # panelens rad "Svarade senast". Bara namn och adress, ur tråden.
    trad = await request.app.state.storage.find_outreach_thread(tenant["tenant_id"], prospect_id=prospect_id)
    svarade_senast = (
        {"namn": trad.get("svarsnamn"), "epost": trad["svarsadress"]} if trad and trad.get("svarsadress") else None
    )
    # Mötet under status i leadets panel (planen 2026-12-04, del E steg 13):
    # det aktiva, annars det senaste. Tid, form och läge, ingen adress.
    from ..leads import moten as motesmodul
    from .leads_konversationer import mote_ut

    leadets_moten = await request.app.state.storage.list_moten(tenant["tenant_id"], prospect_id=prospect_id)
    mote = next(
        (m for m in leadets_moten if m.get("lage") in motesmodul.BOKADE + ("forhandlas", "ombokas", "utan_tid")),
        leadets_moten[-1] if leadets_moten else None,
    )
    return {
        "prospect": {**med_rollflagga(prospect), "svarade_senast": svarade_senast, "mote": mote_ut(mote)},
        "sources": sorted(urls),
    }


async def _utan_dold_bedomning(request: Request, tenant: dict, prospect: Any) -> Any:
    """Prospektraden så som kunden får se den i ett SKRIVSVAR.

    Webbplatsbedömningen är hemlig för alla utom plattformsadmin, Umeå
    Webdesign och Alunix (Antons beslut 2026-10-08). Läsvägarna grindade den,
    men svaren från skapa, ändra, befordra, degradera och "lista → prospekt"
    bar hela raden ogrindad (Fas 0-fyndet H9, 2026-11-09). Varje väg som
    svarar med en prospektrad ska gå genom den här eller `webbpool.dolj`;
    tests/api/test_webbbedomning_skrivsvar.py håller räkningen.
    """
    if not isinstance(prospect, dict):
        return prospect
    from ..leads import webbpool

    return webbpool.for_kund(
        prospect, await webbpool.far_se(request.app.state.storage, tenant["tenant_id"]),
        await har_adminbevis(request, tenant),
    )


@router.post("/api/leads/prospects/{prospect_id}/sources", status_code=201)
async def add_prospect_source(
    request: Request,
    prospect_id: str,
    payload: ProspectSourceRequest,
    tenant: dict = Depends(require_tenant),
) -> dict:
    """Registrerar en källa. INV-DATA-002 verkställs här: LinkedIn får inte
    vara prospektets FÖRSTA källa."""
    storage = request.app.state.storage
    if not await storage.get_prospect(tenant["tenant_id"], prospect_id):
        raise HTTPException(status_code=404, detail="Prospektet finns inte.")

    existing = await storage.list_prospect_source_urls(tenant["tenant_id"], prospect_id)
    if payload.source_type == "linkedin" and not existing:
        raise HTTPException(
            status_code=422,
            detail="INV-DATA-002: LinkedIn får aldrig vara ett prospekts första källa — "
            "registrera en annan källa (företagswebb, register, nyhet) först.",
        )

    source = await storage.create_prospect_source(
        tenant["tenant_id"],
        prospect_id=prospect_id,
        source_url=payload.source_url,
        source_type=payload.source_type,
        lawful_basis=payload.lawful_basis,
    )
    return {"source": source}


@router.get("/api/leads/prospects/{prospect_id}/utkast")
async def senaste_utkast(
    request: Request, prospect_id: str, tenant: dict = Depends(require_tenant)
) -> dict:
    """Senaste mejlutkastet för ETT prospekt (Fas 5.5).

    Bolagssidan renderar Email-studion inline och ska kunna återfinna ett
    redan skapat utkast efter en omladdning. Kön (GET /api/leads/queue)
    duger inte som läsväg: den listar bara status='awaiting_review' och bär
    inget prospect_id — ett godkänt eller avvisat utkast försvann ur den och
    gick inte att hitta alls. Läsningen är strikt läsande:
    find_outreach_thread skapar ALDRIG en tråd (se storage/base.py).

    Kö-id:t (send_queue-raden, det POST /api/leads/queue/{id}/approve tar)
    är INTE meddelande-id:t — de är två tabeller länkade via thread_id.

    Sedan 2026-10-08 bär svaret utkastets RIKTIGA status (samma härledning
    som listan, app/leads/utkaststatus.py): förut visades trådens senaste
    meddelande oavsett status, märkt som utkast — ett skickat eller avvisat
    mejl såg ut som ett som väntade. Texten är det väntande utkastet, annars
    det senaste. `queue_item_id` finns när utkastet går att redigera och
    godkänna (väntar, godkänt eller köat); `brodtext`/`svans` delar mejlet
    som granskningskön gör, så att lådans editor bara skriver om brödtexten.
    """
    kraev_uuid(prospect_id, "Prospektet")
    storage = request.app.state.storage
    tenant_id = tenant["tenant_id"]
    prospect = await storage.get_prospect(tenant_id, prospect_id)
    if not prospect:
        raise HTTPException(status_code=404, detail="Prospektet finns inte.")
    lage = (await storage.utkast_lagen(tenant_id, med_text=True, prospect_id=prospect_id)).get(prospect_id)
    nu = datetime.now(timezone.utc)
    status = utkaststatus.harled(lage, now=nu, plan=await sandplan.for_kund(storage, tenant_id, now=nu))
    # Står tråden i ett test? Panelen vid Skriv om säger då att ett uttryckligt
    # A eller B tar tråden ur testet (granskningen av P6, M2; upplagg.spara_val).
    from ..leads import upplagg as upplagg_modul

    trad_id = (lage or {}).get("thread_id")
    i_test = bool(trad_id) and await upplagg_modul.i_test(
        storage, tenant_id, await storage.get_outreach_thread(tenant_id, str(trad_id))
    )
    if not lage or not lage.get("body"):
        return {"utkast": None, "thread_id": trad_id, "i_test": i_test, **status}
    settings = await storage.get_agent_settings(tenant_id, agent_type="leads")
    sig = await for_trad_id(storage, tenant_id, trad_id, settings, prospekt=prospect)
    brodtext, svans = dela_utkast(lage["body"], sig)
    svar: dict = {
        "utkast": {
            "id": lage.get("message_id"),
            "subject": lage.get("subject"),
            "body": lage["body"],
            "brodtext": brodtext,
            "svans": svans,
        },
        "thread_id": lage.get("thread_id"),
        "i_test": i_test,
        **status,
    }
    if sig:
        svar["signatur"] = {**sig, "text": bygg_signaturtext(sig)}
    return svar


@router.post("/api/leads/prospects/{prospect_id}/befordra")
async def befordra_prospekt(
    request: Request, prospect_id: str, tenant: dict = Depends(require_tenant)
) -> dict:
    """Flyttar ett prospekt från testkörning/exempel till kundens riktiga lista.

    `origin='manual'` är precis det send-guarden (scheduler.py, spärr noll)
    kollar innan `provider.send()`: 'test' och 'example' blockeras, 'manual'
    och 'import' gör det inte. Befordran är alltså den enda vägen ett prospekt
    som skapades under en provkörning kan bli skickbart — och därför krävs det
    att bolaget faktiskt ÄR riktigt (Fas 3): ett exempelbolags Luhn-ogiltiga
    org.nr och `.example`-domän får inte glida igenom bara för att en människa
    klickade en knapp.

    Motsatt riktning: `degradera` nedan.
    """
    kraev_uuid(prospect_id, "Prospektet")
    storage = request.app.state.storage
    prospect = await storage.get_prospect(tenant["tenant_id"], prospect_id)
    if not prospect:
        raise HTTPException(status_code=404, detail="Prospektet finns inte.")

    origin = prospect.get("origin") or "manual"
    if origin not in ("test", "example"):
        # Redan i kundens riktiga lista (eller en import) — inget att göra.
        # 200 och inte 409: knappen "Flytta över valda" ska kunna köras om över
        # en blandad markering utan att fråga vilka rader som redan gått igenom.
        return {"prospect": await _utan_dold_bedomning(request, tenant, prospect), "andrad": False}

    # Ifyllnad i samma anrop: PATCH sedan validera. Tom kropp är tillåten —
    # befintliga tester POSTar utan JSON och ska fortsätta göra det.
    raw = await request.body()
    if raw:
        try:
            extra = BefordraRequest.model_validate_json(raw)
        except Exception as fel:  # noqa: BLE001 — 422 med svensk text, inte pydantic-rått
            raise HTTPException(
                status_code=422,
                detail="Ifyllnaden kunde inte läsas. Ange organisationsnummer, webbplats och e-post.",
            ) from fel
        fält = extra.model_dump(exclude_none=True)
        if fält:
            uppdaterad = await storage.update_prospect(
                tenant["tenant_id"], prospect_id, **fält
            )
            if uppdaterad:
                prospect = uppdaterad

    # Saknas org.nr slås det upp på bolagets egen sajt och sedan i registret
    # (Sebbe 2026-10-09): leads från den gamla sökkedjan har inget, och flytten
    # föll då med 422.
    from ..leads.orgnr import OgiltigtOrgnrError, validera_format

    try:
        validera_format(prospect.get("orgnr"))
        orgnr_saknas = False
    except OgiltigtOrgnrError:
        orgnr_saknas = True
    orgnr_hamtat = False
    from ..leads.befordran import _webbplats_ar_exempel

    if orgnr_saknas and prospect.get("website") and not _webbplats_ar_exempel(str(prospect["website"])):
        from ..leads import sidhamtning
        from ..leads.orgnr_uppslag import hitta_orgnr

        sidhamtning.starta(storage, tenant["tenant_id"])
        hittat = await hitta_orgnr(prospect.get("website"), prospect.get("company_name"), prospect.get("ort"))
        if hittat:
            prospect = await storage.update_prospect(tenant["tenant_id"], prospect_id, orgnr=hittat) or {
                **prospect, "orgnr": hittat
            }
            orgnr_hamtat = True

    brister = saknade_falt(
        orgnr=prospect.get("orgnr"),
        website=prospect.get("website"),
        contact_email=prospect.get("contact_email"),
    )
    if brister:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "Prospektet saknar det som krävs för att flyttas över."
                + (" Org.nr hittades varken på bolagets webbplats eller i registret." if orgnr_saknas and not orgnr_hamtat else ""),
                "saknas": brister,
            },
        )

    updated = await storage.update_prospect(tenant["tenant_id"], prospect_id, origin="manual")
    return {
        "prospect": await _utan_dold_bedomning(request, tenant, updated),
        "andrad": True,
        "orgnr_hamtat": orgnr_hamtat,
    }


@router.post("/api/leads/prospects/{prospect_id}/degradera")
async def degradera_prospekt(
    request: Request, prospect_id: str, tenant: dict = Depends(require_tenant)
) -> dict:
    """Flyttar ett prospekt från kundens riktiga lista till en egen provkörning.

    Motsatsen till `befordra` ovan, och lika viktig av samma skäl: send-guarden
    (scheduler.py, `_kor_send_guard`, "spärr noll") blockerar VARJE utskick där
    prospektets `origin` är 'test' eller 'example' — okontrollerat, innan något
    av de sex reglerna ens hinner köras (se scheduler.py rad ~69). Att sätta
    `origin='test'` här är alltså inte bara en etikett, det är knappen som gör
    prospektet OSKICKBART. Det är hela poängen med "Flytta till testytan" i
    Bolagsregistret: ett prospekt som hamnat fel — eller som en människa
    medvetet vill experimentera vidare på utan risk — ska aldrig kunna mejlas
    av misstag.

    Ingen ifyllnad krävs, till skillnad från `befordra`: att bli oskickbar har
    inga förutsättningar att uppfylla, bara att bli skickbar har det.
    """
    kraev_uuid(prospect_id, "Prospektet")
    storage = request.app.state.storage
    prospect = await storage.get_prospect(tenant["tenant_id"], prospect_id)
    if not prospect:
        raise HTTPException(status_code=404, detail="Prospektet finns inte.")

    origin = prospect.get("origin") or "manual"
    if origin in ("test", "example"):
        # Redan oskickbar — inget att göra. 200 och inte 409, av samma skäl
        # som befordra ovan: knappen ska kunna köras om över en blandad
        # markering utan att fråga vilka rader som redan gått igenom.
        return {"prospect": await _utan_dold_bedomning(request, tenant, prospect), "andrad": False}

    updated = await storage.update_prospect(tenant["tenant_id"], prospect_id, origin="test")
    return {"prospect": await _utan_dold_bedomning(request, tenant, updated), "andrad": True}


# -- SOUL: kundens röstdokument -------------------------------------------


@router.get("/api/leads/soul")
async def get_soul(request: Request, tenant: dict = Depends(require_tenant)) -> dict:
    doc = await request.app.state.storage.get_latest_context_doc(
        tenant["tenant_id"], kind=SOUL_KIND
    )
    return {
        "content": (doc or {}).get("content", ""),
        "version": (doc or {}).get("version"),
        "max_chars": SOUL_MAX_CHARS,
    }


@router.put("/api/leads/soul")
async def put_soul(
    request: Request, payload: SoulRequest, tenant: dict = Depends(require_tenant)
) -> dict:
    """Enda vägen SOUL skrivs.

    MEDVETET INTE exponerad som ett agentverktyg: kind-allowlisten i
    leads_tools._save_context_doc_impl utesluter 'soul' och ska fortsätta
    göra det. Onboarding-agenten ska inte kunna skriva kundens röstdokument
    — det är kundens egen text, och en agent som kan skriva den kan också
    skriva instruktioner till sig själv i den.
    """
    doc = await request.app.state.storage.save_context_doc(
        tenant["tenant_id"], kind=SOUL_KIND, content=payload.content, source="tenant-edit"
    )
    return {"saved": True, "version": doc["version"], "chars": len(payload.content)}


# -- Fas 8: kundens egna önskemål till sin agent ------------------------------


def _onskemal_agent(agent: str) -> str:
    if agent not in onskemal.AGENTER:
        raise HTTPException(status_code=404, detail="Agenten finns inte.")
    return agent


@router.get("/api/agent/onskemal/{agent}")
async def hamta_onskemal(agent: str, request: Request, tenant: dict = Depends(require_tenant)) -> dict:
    """Kundens dokument som agenten läser det, plus historiken (nyast först)."""
    docs = await request.app.state.storage.list_context_docs(
        tenant["tenant_id"], kind=onskemal.kind(_onskemal_agent(agent))
    )
    return {
        "dokument": (docs[0]["content"] if docs else ""),
        "max_tecken": onskemal.MAX_TECKEN,
        "historik": [
            {"id": d["id"], "created_at": d.get("created_at"), "content": d.get("content") or "",
             "feedback": d.get("source") or ""}
            for d in docs[:20]
        ],
    }


async def _kraev_under_dygnstak(storage, tenant_id: str, agent: str) -> None:
    if await onskemal.sparade_idag(storage, tenant_id, agent) >= onskemal.MAX_PER_DYGN:
        raise HTTPException(
            status_code=429,
            detail=f"Högst {onskemal.MAX_PER_DYGN} ändringar per dygn och agent. Försök igen i morgon.",
        )


@router.post("/api/agent/onskemal/{agent}/forhandsgranska")
async def forhandsgranska_onskemal(
    agent: str, payload: OnskemalRequest, request: Request, tenant: dict = Depends(require_tenant)
) -> dict:
    """Bakar in feedbacken UTAN att spara och visar varje ändring med skäl."""
    storage = request.app.state.storage
    _onskemal_agent(agent)
    await _kraev_under_dygnstak(storage, tenant["tenant_id"], agent)
    doc = await storage.get_latest_context_doc(tenant["tenant_id"], kind=onskemal.kind(agent))
    bakning = await baka_in((doc or {}).get("content") or "", payload.feedback, tak=onskemal.MAX_TECKEN)
    return bakning.som_dict()


@router.put("/api/agent/onskemal/{agent}")
async def spara_onskemal(
    agent: str, payload: OnskemalRequest, request: Request, tenant: dict = Depends(require_tenant)
) -> dict:
    """Sparar en ny version. Kunden har sett förhandsgranskningen och skickar
    det godkända dokumentet; utan dokument bakas feedbacken in här."""
    storage = request.app.state.storage
    _onskemal_agent(agent)
    await _kraev_under_dygnstak(storage, tenant["tenant_id"], agent)
    dokument = payload.dokument
    if dokument is None:
        doc = await storage.get_latest_context_doc(tenant["tenant_id"], kind=onskemal.kind(agent))
        dokument = (await baka_in((doc or {}).get("content") or "", payload.feedback,
                                  tak=onskemal.MAX_TECKEN)).dokument
    rad = await storage.save_context_doc(
        tenant["tenant_id"], kind=onskemal.kind(agent), content=dokument.strip()[: onskemal.MAX_TECKEN],
        source=payload.feedback.strip()[:4000],
    )
    return {"id": rad["id"], "dokument": rad.get("content") or dokument}


@router.post("/api/agent/onskemal/{agent}/aterstall/{doc_id}")
async def aterstall_onskemal(
    agent: str, doc_id: str, request: Request, tenant: dict = Depends(require_tenant)
) -> dict:
    """En tidigare version blir aktiv igen, som en ny rad: historiken ska visa
    att en återställning skett."""
    storage = request.app.state.storage
    docs = await storage.list_context_docs(tenant["tenant_id"], kind=onskemal.kind(_onskemal_agent(agent)))
    gammal = next((d for d in docs if str(d["id"]) == doc_id), None)
    if gammal is None:
        raise HTTPException(status_code=404, detail="Versionen finns inte.")
    rad = await storage.save_context_doc(
        tenant["tenant_id"], kind=onskemal.kind(agent), content=gammal.get("content") or "",
        source=f"Återställd version från {gammal.get('created_at')}",
    )
    return {"id": rad["id"], "dokument": rad.get("content") or ""}


# -- Fas B/C: research och outreach ---------------------------------------


@router.post("/api/leads/research/step")
async def research_step(
    request: Request, payload: ResearchStepRequest, tenant: dict = Depends(require_tenant)
) -> dict:
    _require_live_llm()
    run_research_step, _ = _valj_leads_kedja()

    storage = request.app.state.storage
    if not await storage.get_prospect(tenant["tenant_id"], payload.prospect_id):
        raise HTTPException(status_code=404, detail="Prospektet finns inte.")

    # Ingen overrides-parameter: ResearchStepRequest har bara prospect_id och
    # brief. Raden stod tidigare med `overrides=overrides` — en variabel som
    # aldrig bands i funktionen, alltså NameError och 500 på VARJE anrop med
    # skarp nyckel. Ingen test nådde routen, och simuleringsläget svarar 503
    # innan den raden, så sviten var grön.
    context_pack, missing = await build_context_pack(storage, tenant["tenant_id"])
    result = await run_research_step(
        storage,
        tenant["tenant_id"],
        prospect_id=payload.prospect_id,
        tenant_name=tenant["tenant_name"],
        context_pack=context_pack,
        brief=payload.brief,
    )
    result["onboarding_missing"] = list(missing)
    # Stegloggens texter (promptar, modellens råa utdata) stannar i agent_runs.
    return utan_stegtexter(result)


@router.post("/api/leads/outreach/draft", status_code=202)
async def outreach_draft(
    request: Request, payload: OutreachDraftRequest, tenant: dict = Depends(require_tenant)
) -> dict:
    """Köar utkastet. LLM-körningen får inte ligga i POST-svaret — Next-proxyn
    avbryter efter 9 s och UI:t visade 'Kunde inte skapa utkast (status 503)'.
    """
    _require_live_llm()
    storage = request.app.state.storage
    await _kraev_leads_budget(storage, tenant["tenant_id"])
    thread_id = await _los_trad(storage, tenant["tenant_id"], payload.thread_id, payload.prospect_id)
    job_id = await request.app.state.jobs.create(tenant_id=tenant["tenant_id"], status="queued")
    await storage.set_leads_job_status(
        tenant["tenant_id"], job_id=job_id, status="queued", scope="draft"
    )
    post = {
        "kind": "draft",
        "job_id": job_id,
        "tenant_id": tenant["tenant_id"],
        "tenant_name": tenant["tenant_name"],
        "thread_id": thread_id,
        "prospect_email": payload.prospect_email,
        "company_name": payload.company_name,
        "offer_summary": payload.offer_summary,
        "brief": payload.brief,
        "research_summary": payload.research_summary,
        "research_evidence": list(payload.research_evidence),
        # A/B (utkaststruktur.py); None = leadets förra utkasts struktur.
        "struktur": payload.struktur,
    }
    leadsstrom = getattr(request.app.state, "leadsstrom", None)
    if leadsstrom is not None:
        await leadsstrom.enqueue(post)
    else:
        asyncio.create_task(omfang.bakgrund(_run_draft_job(request.app.state, post)))
    return {"job_id": job_id, "status": "processing", "fase": "skriver"}


async def _run_draft_job(app_state, payload: dict) -> None:
    _, _run_outreach_draft = _valj_leads_kedja()

    job_id = payload["job_id"]
    storage = app_state.storage
    await app_state.jobs.start(job_id)
    await storage.set_leads_job_status(
        payload["tenant_id"], job_id=job_id, status="processing", scope="draft"
    )
    registrera_aktiv(job_id)
    try:
        context_pack, missing = await build_context_pack(storage, payload["tenant_id"])
        # Uttryckligt val, annars leadets förra utkasts upplägg, annars
        # produktens (planen P6): None lämnar valet till upplagg.for_trad.
        struktur = upplagg_modul.onskat(payload.get("struktur"))
        if not struktur:
            trad = await storage.get_outreach_thread(payload["tenant_id"], payload["thread_id"]) or {}
            struktur = await _forra_strukturen(storage, payload["tenant_id"], trad.get("prospect_id"))
        result = await _run_outreach_draft(
            storage,
            payload["tenant_id"],
            thread_id=payload["thread_id"],
            prospect_email=payload["prospect_email"],
            tenant_name=payload["tenant_name"],
            company_name=payload["company_name"],
            offer_summary=payload["offer_summary"],
            context_pack=context_pack,
            brief=payload["brief"],
            research_summary=payload.get("research_summary") or "",
            research_evidence=tuple(payload.get("research_evidence") or ()),
            struktur=struktur,
        )
        result["onboarding_missing"] = list(missing)
        await app_state.jobs.complete(job_id, result)
        await storage.set_leads_job_status(
            payload["tenant_id"], job_id=job_id, status="completed", scope="draft"
        )
    except HTTPException as fel:
        await app_state.jobs.fail(job_id, _http_feltext(fel))
        await storage.set_leads_job_status(
            payload["tenant_id"], job_id=job_id, status="failed", scope="draft"
        )
    except MissingBusinessContextError as fel:
        await app_state.jobs.fail(job_id, str(fel))
        await storage.set_leads_job_status(
            payload["tenant_id"], job_id=job_id, status="failed", scope="draft"
        )
    except Exception as fel:  # noqa: BLE001 — jobbet ska bli failed, inte tyst dö
        logger.exception("Utkastjobb misslyckades (%s)", job_id)
        await _larma_vid_kreditslut(app_state, payload["tenant_id"], fel)
        await app_state.jobs.fail(job_id, _jobbfeltext(fel))
        await storage.set_leads_job_status(
            payload["tenant_id"], job_id=job_id, status="failed", scope="draft"
        )
    finally:
        avregistrera_aktiv(job_id)


# -- Granskning: hela processen synlig från dashboarden -------------------


@router.get("/api/leads/runs")
async def list_runs(
    request: Request,
    tenant: dict = Depends(require_tenant),
    agent_type: str | None = None,
    limit: int = 50,
) -> dict:
    """G10-revisionsloggen som sammandrag: vilken agent, vilka steg, tokens
    och latens per körning.

    Texterna (indata, utdata och stegloggen med varje stegs prompt) lämnas
    inte ut här sedan 2026-11-10. De var 8,5 MB per anrop som ingen vy läste,
    och de bär Snajps interna promptar. Plattformsadmin läser hela raden via
    /api/admin/runs."""
    runs = await request.app.state.storage.list_agent_runs(
        tenant["tenant_id"], agent_type=agent_type, limit=min(limit, 200), sammandrag=True
    )
    return {"runs": runs}


# -- Fas 4: kundens kontroller över agenten -------------------------------
#
# Autonominivå, målgrupp (ICP) och granskningskö. Det är kunden som bestämmer
# hur långt agenten får gå, och det beslutet ska gå att ändra utan att vi
# deployar något.


async def _los_trad(
    storage, tenant_id: str, thread_id: str | None, prospect_id: str | None
) -> str:
    """Tråden ett anrop gäller: befintlig via id, annars skapad/återanvänd via
    prospektet. 404/422 med namnet på det som saknas — inte en död FK längre
    ned."""
    if thread_id:
        if not await storage.get_outreach_thread(tenant_id, thread_id):
            raise HTTPException(status_code=404, detail="Tråden finns inte.")
        return thread_id
    if prospect_id:
        if not await storage.get_prospect(tenant_id, prospect_id):
            raise HTTPException(status_code=404, detail="Prospektet finns inte.")
        thread = await storage.ensure_outreach_thread(tenant_id, prospect_id=prospect_id)
        return str(thread["id"])
    raise HTTPException(status_code=422, detail="Ange thread_id eller prospect_id.")


@router.post("/api/leads/svar")
async def ta_emot_prospektsvar(
    request: Request, payload: ProspektsvarRequest, tenant: dict = Depends(require_tenant)
) -> dict:
    """Ett inkommande prospektsvar: klassificera och agera.

    Det här är produktionsanroparen som saknades — svaret sparas i
    outreach_messages (fliken Svar slutar vara tom), köade utskick ställs in
    eller skjuts, positiva svar blir handoff med sa:call-prep-underlag, och
    invändningar/frågor får ett svarsutkast som ALLTID hamnar i
    granskningskön. Se app/leads/svar.py.
    """
    _require_live_llm()
    from ..leads.svar import hantera_prospektsvar

    storage = request.app.state.storage
    thread_id = await _los_trad(storage, tenant["tenant_id"], payload.thread_id, payload.prospect_id)
    context_pack, _missing = await build_context_pack(storage, tenant["tenant_id"])
    return utan_stegtexter(await hantera_prospektsvar(
        storage,
        tenant["tenant_id"],
        thread_id=thread_id,
        body=payload.body,
        tenant_name=tenant["tenant_name"],
        context_pack=context_pack,
        publik_bas_url=get_settings().publik_bas_url,
        avsandare_epost=payload.avsandare_epost,
        avsandare_namn=payload.avsandare_namn,
    ))


@router.post("/api/leads/uppfoljning/svep")
async def kor_uppfoljningssvep(
    request: Request, tenant: dict = Depends(require_tenant)
) -> dict:
    """Kör uppföljningssvepet för DEN HÄR tenanten, nu.

    Schemaläggaren kör samma svep varje timme (scheduler.sweep_follow_ups);
    endpointen finns för dashboarden och för verifiering — "generera det som
    är förfallet, visa vad som hände" utan att vänta på nästa tick.
    """
    _require_live_llm()
    from datetime import datetime, timezone

    from ..leads.follow_up_generator import generate_due_follow_ups

    storage = request.app.state.storage
    context_pack, missing = await build_context_pack(storage, tenant["tenant_id"])
    if "product_marketing" in missing:
        raise HTTPException(
            status_code=422,
            detail="Affärskontexten saknas — uppföljningar kan inte grundas.",
        )
    rader = await generate_due_follow_ups(
        storage,
        tenant["tenant_id"],
        now=datetime.now(timezone.utc),
        tenant_name=tenant["tenant_name"],
        context_pack=context_pack,
    )
    return {"generated": rader, "count": len(rader)}


# -- Agentens föreslagna lärdomar (självlärning, migration 051) ------------


@router.get("/api/agent/forslag")
async def list_forslag(
    request: Request,
    status: str | None = None,
    limit: int = 50,
    tenant: dict = Depends(require_tenant),
) -> dict:
    """Förslagen agenterna samlat: KB-artiklar ur supportärenden,
    marknadsinsikter ur researchvarv. Agenten skriver aldrig själv in dem —
    listan finns för att en människa ska godkänna eller avfärda
    (INV-LEARN-001)."""
    rader = await request.app.state.storage.list_agent_suggestions(
        tenant["tenant_id"], status=status, limit=limit
    )
    return {"suggestions": rader}


@router.post("/api/agent/forslag/{suggestion_id}/godkann")
async def godkann_forslag(
    request: Request,
    suggestion_id: str,
    payload: GodkannForslagRequest | None = None,
    tenant: dict = Depends(require_tenant),
) -> dict:
    """Godkänn ett förslag. kb_article: artikeln SKAPAS här, i kod, av
    endpointen — det är människans klick som skriver, aldrig agenten. Med
    `content` blir artikeln människans text i stället för agentens.
    marknadsinsikt: markeras godkänd; själva ICP-/kontextändringen görs av
    människan i sina egna ytor, med insiktens text som underlag."""
    kraev_uuid(suggestion_id, "suggestion_id")
    storage = request.app.state.storage
    tenant_id = tenant["tenant_id"]
    # Beslutet tas först och bara ur 'ny': två klick ger en artikel.
    rad = await storage.update_agent_suggestion_status(
        tenant_id, suggestion_id, status="godkand", fran="ny"
    )
    if rad is None:
        raise HTTPException(status_code=404, detail="Förslaget finns inte eller är redan avgjort.")
    if rad.get("kind") != "kb_article":
        return {"suggestion": rad, "created_article": None}

    try:
        innehall = kunskapsluckor.innehall(rad)
        titel = str(innehall.get("title") or rad["title"])
        egen = payload.content if payload else None
        text = str(innehall.get("content") or "" if egen is None else egen).strip()
        if not text:
            raise HTTPException(status_code=422, detail="Artikeln saknar text.")
        if kunskapsluckor.FYLL_I in text.casefold():
            raise HTTPException(
                status_code=422,
                detail="Förslaget har uppgifter kvar att fylla i. Öppna det i Lärande och skriv in dem först.",
            )
        embedding = None
        if not get_settings().is_simulation():
            from ..agent.embeddings import embed_text

            embedding = await embed_text(f"{titel}\n{text}")
        created = await storage.add_kb_article(
            tenant_id,
            title=titel,
            content=text,
            category=str(innehall.get("category") or "ovrigt"),
            embedding=embedding,
        )
    except BaseException:
        # Ingen artikel: förslaget väntar igen, i stället för att stå godkänt utan artikel.
        await storage.update_agent_suggestion_status(tenant_id, suggestion_id, status="ny", fran="godkand")
        raise
    # Nästa svar ska använda artikeln, inte ett sparat svar från före (INV-CACHE-001).
    from ..cache import versioner

    await versioner.bumpa_kb(tenant_id)
    return {"suggestion": rad, "created_article": created}


@router.post("/api/agent/forslag/{suggestion_id}/arende", status_code=201)
async def oppna_forslag_som_arende(
    request: Request, suggestion_id: str, tenant: dict = Depends(require_tenant)
) -> dict:
    """Öppnar förslaget som ett undersökningsärende, utan att skriva i KB.

    Testchatten ska kunna säga 'vi undersöker och återkommer' — inte
    'vi lade till det i kunskapsbasen'. Artikeln kan fortfarande sparas
    via /godkann om medarbetaren vill det.
    """
    kraev_uuid(suggestion_id, "suggestion_id")
    storage = request.app.state.storage
    forslag = next(
        (
            r
            for r in await storage.list_agent_suggestions(tenant["tenant_id"], limit=100)
            if str(r.get("id")) == suggestion_id
        ),
        None,
    )
    if forslag is None:
        raise HTTPException(status_code=404, detail="Förslaget finns inte.")
    innehall = forslag.get("content") or {}
    if isinstance(innehall, str):
        import json as _json

        innehall = _json.loads(innehall)
    titel = str(innehall.get("title") or forslag.get("title") or "Undersökning")
    brod = str(innehall.get("content") or "")
    kategori = str(innehall.get("category") or "ovrigt")
    kund = await storage.find_or_create_customer(
        tenant["tenant_id"],
        email="undersokning@test.snajp.se",
        phone=None,
        name="Intern undersökning",
    )
    ticket = await storage.create_ticket(
        tenant["tenant_id"],
        customer_id=kund["id"],
        subject=f"Undersökning: {titel[:180]}",
        category=kategori if kategori in CATEGORY_LABELS else "ovrigt",
        channel="web",
        priority="high",
        is_test=True,
    )
    await storage.save_message(
        tenant["tenant_id"],
        conversation_id=ticket["conversation_id"],
        direction="inbound",
        content=brod or titel,
    )
    await storage.update_ticket(
        tenant["tenant_id"],
        ticket["id"],
        status="open",
        escalation_reason="Väntar på underlag — öppnat från testchatten.",
    )
    return {"ticket": ticket, "suggestion": forslag}


@router.post("/api/agent/feedback", status_code=201)
async def lamna_agent_feedback(
    request: Request, payload: AgentFeedbackRequest, tenant: dict = Depends(require_tenant)
) -> dict:
    """Kundens dom över en körning — första kodvägen till agent_feedback,
    som funnits i schemat sedan migration 010 utan att någon skrev till den.
    Samma felklass som instructions_md: tabellen sa att signalen samlades in,
    och ingenting gjorde det. En nedtummad körning med corrected_output är
    det starkaste underlaget lärandeflödet kan få."""
    kraev_uuid(payload.run_id, "run_id")
    storage = request.app.state.storage
    # En rad, inte de 200 senaste i sin helhet (två gånger): uppslaget läste
    # tiotals megabyte för att hitta ett id, och en äldre körning fanns "inte".
    korning = await storage.hamta_agent_run(tenant["tenant_id"], payload.run_id)
    if korning is None:
        raise HTTPException(status_code=404, detail="Körningen finns inte.")
    if not korning.get("is_test"):
        raise HTTPException(
            status_code=403,
            detail="Feedback kan bara lämnas på testkörningar, inte på riktiga kundsamtal.",
        )
    try:
        rad = await storage.save_agent_feedback(
            tenant["tenant_id"],
            run_id=payload.run_id,
            verdict=payload.verdict,
            comment=payload.comment,
            corrected_output=payload.corrected_output,
        )
    except ValueError as fel:
        raise HTTPException(status_code=404, detail=str(fel)) from fel

    # Langfuse/promptfoo-mönstret: golden-setet växer ur VERKLIGA fel. En
    # nedtummad körning med rättad text är per definition ett produktionsfel
    # med facit — den blir automatiskt ett eval-case (agent_evals), så nästa
    # eval-körning mäter att just det felet inte kommer tillbaka. Mekaniskt,
    # ingen modell: input är körningens input, facit är människans text.
    eval_case = None
    if payload.verdict == "bad" and payload.corrected_output:
        run = korning
        if run and str(run.get("input") or "").strip():
            eval_case = await storage.save_eval_case(
                tenant["tenant_id"],
                agent_type="support" if run.get("agent_type") == "support" else "leads",
                input_text=str(run["input"]),
                expected_traits={"kalla": "feedback", "kommentar": payload.comment or ""},
                approved_output=payload.corrected_output,
            )
    return {"feedback": rad, "eval_case": eval_case}


@router.get("/api/agent/feedback")
async def list_agent_feedback(
    request: Request,
    verdict: str | None = None,
    limit: int = 50,
    tenant: dict = Depends(require_tenant),
) -> dict:
    rader = await request.app.state.storage.list_agent_feedback(
        tenant["tenant_id"], verdict=verdict, limit=limit
    )
    return {"feedback": rader}


@router.post("/api/agent/forslag/{suggestion_id}/avfard")
async def avfard_forslag(
    request: Request, suggestion_id: str, tenant: dict = Depends(require_tenant)
) -> dict:
    kraev_uuid(suggestion_id, "suggestion_id")
    rad = await request.app.state.storage.update_agent_suggestion_status(
        tenant["tenant_id"], suggestion_id, status="avfard"
    )
    if rad is None:
        raise HTTPException(status_code=404, detail="Förslaget finns inte.")
    return {"suggestion": rad}


@router.get("/api/leads/svar")
async def list_replies(
    request: Request, limit: int = 50, tenant: dict = Depends(require_tenant)
) -> dict:
    """Inkomna svar — arbetsytans Svar-flik.

    Fanns inte förut, och fliken visade därför sju PÅHITTADE svar ur Next-appens
    mock-data ("Låter relevant. Skicka gärna exempel...") för varje inloggad
    kund. Samma fel som bolagslistan och analysvyn hade.
    """
    svar = await request.app.state.storage.list_replies(tenant["tenant_id"], limit=limit)
    return {"replies": svar}


@router.get("/api/leads/skickat")
async def list_skickat(
    request: Request, limit: int = 200, tenant: dict = Depends(require_tenant)
) -> dict:
    """Alla skickade leadsmejl, senast först — fliken Skickat i Iris-leads
    (Sebbe 2026-10-07): mejlet, vad som skrevs och vilket bolag det gick till.
    `svarat` är sant när bolaget svarat efter utskicket.

    Överst står de godkända som väntar på sändfönstret (`schemalagt`, Sebbe
    2026-10-08): ett utkast som godkänts 17:55 lämnade Iris-listan men syntes
    ingenstans förrän 08:00 nästa vardag. Nu flyttar Godkänn och skicka det
    hit direkt, med tiden det går ut (`skickas_tidigast`).

    En rad vars tråd fått svar bär `konversation` (Sebbe 2026-11-02: "man ska
    se hela konversationen"): trådens skickade och inkomna mejl, äldst först,
    så att Svarat visar svaret och inte bara utskicket."""
    storage = request.app.state.storage
    tenant_id = tenant["tenant_id"]
    # De tre läsningarna är oberoende: parallellt i stället för i följd
    # (23 frågor, ~63 ms databastid per hämtning, uppmätt 2026-10-10).
    rader, schemalagda, leadsinst = await asyncio.gather(
        storage.list_skickade(tenant_id, limit=limit),
        _schemalagda_utskick(storage, tenant_id),
        storage.get_agent_settings(tenant_id, agent_type="leads"),
    )
    for r in rader:
        inn, ut = r.get("last_inbound_at"), r.get("sent_at")
        try:
            r["svarat"] = bool(inn and ut and inn >= ut)
        except TypeError:  # datetime mot sträng (MemoryStorage): jämför ISO-texten
            r["svarat"] = bool(inn and ut and str(inn) >= str(ut))
        r["schemalagt"] = False
    # Bara trådar med ett inkommet svar: de andra har inget samtal att visa,
    # och deras utskick står redan på raden.
    besvarade = sorted({str(r["thread_id"]) for r in rader if r.get("thread_id") and r.get("last_inbound_at")})
    if besvarade:
        tradar: dict[str, list[dict]] = {}
        for m in await storage.list_konversationer(tenant_id, besvarade):
            tradar.setdefault(str(m["thread_id"]), []).append(
                {k: m.get(k) for k in ("id", "direction", "subject", "body", "sent_at")}
            )
        for r in rader:
            if any(m["direction"] == "inbound" for m in tradar.get(str(r.get("thread_id")), [])):
                r["konversation"] = tradar[str(r["thread_id"])]
    svar: dict = {"skickat": schemalagda + rader}
    return await _med_signatur(storage, tenant_id, svar, settings=leadsinst)


@router.get("/api/leads/skickat/antal")
async def antal_skickat(request: Request, dagar: int = 28, tenant: dict = Depends(require_tenant)) -> dict:
    """Skickade leadsmejl och svar de senaste `dagar` dagarna — Leads-
    översiktens nyckeltal. Samma regel som Skickat (`svarat` = tråden fick
    svar efter utskicket), räknad i databasen: översikten hämtade förut hela
    Skickat-listan, 3,2 MB med varje mejls text, för de två talen
    (development 2026-11-15). Listan hämtas nu först när Skickat öppnas."""
    dagar = max(1, min(dagar, 366))
    sedan = datetime.now(timezone.utc) - timedelta(days=dagar)
    return {"dagar": dagar, **await request.app.state.storage.antal_skickade(tenant["tenant_id"], sedan=sedan)}


async def _med_signatur(storage, tenant_id: str, svar: dict, *, settings: dict | None = None) -> dict:
    """Signaturen (med logotyp-URL och textblocket) i ett svar med mejltexter,
    så att vyn visar mejlet med loggan så som mottagaren ser det (Sebbe
    2026-10-09). Samma form som granskningskön (list_review_queue).
    `settings` = redan lästa leadsinställningar (sparar en läsning)."""
    if settings is None:
        settings = await storage.get_agent_settings(tenant_id, agent_type="leads")
    sig = normalisera_signatur(settings.get("signatur"))
    if sig:
        svar["signatur"] = {**sig, "text": bygg_signaturtext(sig)}
    return svar


async def _schemalagda_utskick(storage, tenant_id: str) -> list[dict]:
    """Människogodkända utkast som väntar på sändfönstret, först ut överst.
    Samma härledning som listan och lådan (utkaststatus.harled == godkant);
    texten är köpostens väntande meddelande. Arkiverade leads har fått sina
    utskick inställda och står aldrig här."""
    # Först vilka som är godkända, utan text; sedan texten för just dem
    # (2026-11-10). Förut lästes texten för varje tråd hos kunden och nästan
    # alla kastades: 3 184 uppslag per hämtning av fliken hos den största.
    try:
        lagen = await storage.utkast_lagen(tenant_id)
        nu = datetime.now(timezone.utc)
        plan = await sandplan.for_kund(storage, tenant_id, now=nu)
        godkanda = {
            pid: (lage, harlett)
            for pid, lage in lagen.items()
            if (harlett := utkaststatus.harled(lage, now=nu, plan=plan))["utkast_status"] == "godkant"
        }
        if not godkanda:
            return []
        texter = await storage.utkast_lagen(tenant_id, med_text=True, bara=list(godkanda))
    except Exception:  # noqa: BLE001 — de skickade ska visas även om detta faller
        logger.exception("Kunde inte läsa schemalagda utskick för %s.", tenant_id)
        return []
    godkanda = {pid: ({**lage, **texter.get(pid, {})}, harlett) for pid, (lage, harlett) in godkanda.items()}
    # Med id, inte de 1000 nyaste: en flytt på 492 leads gömde 85 av 234
    # godkända mejl i main 2026-10-20 (de gick ut ändå, men syntes inte).
    prospekt = {str(p["id"]): p for p in await storage.get_prospects(tenant_id, list(godkanda))}
    rader = []
    for pid, (lage, harlett) in godkanda.items():
        p = prospekt.get(pid)
        if p is None or p.get("arkiverad_at"):
            continue
        rader.append(
            {
                "id": f"ko-{harlett['queue_item_id']}",
                "queue_item_id": harlett["queue_item_id"],
                "subject": lage.get("subject"),
                "body": lage.get("body") or "",
                "sent_at": None,
                "skickas_tidigast": harlett["skickas_tidigast"],
                "schemalagt": True,
                "svarat": False,
                "thread_id": lage.get("thread_id"),
                "prospect_id": pid,
                "company_name": p.get("company_name"),
                "contact_name": p.get("contact_name"),
                "prospect_email": p.get("contact_email"),
                "status": p.get("status"),
            }
        )
    rader.sort(key=lambda r: (r["skickas_tidigast"] or "", r["company_name"] or ""))
    return rader


async def _nivatextens_lage(storage, tenant_id: str, settings: dict) -> dict:
    """Vad nivåtexten för Till bokat möte ska säga (del G1 punkt 7): brytaren
    och, bara när den är på, om mötesvärdens kalender är kopplad."""
    from ..kalender import utskick as kalenderutskick

    brytare = moten_installningar(settings).get("iris_bokar_sjalv") is True
    kopplad = brytare and await kalenderutskick.vardens_koppling(storage, tenant_id) is not None
    return {"motesbrytare": brytare, "kalender_kopplad": bool(kopplad)}


@router.get("/api/leads/config")
async def get_leads_config(request: Request, tenant: dict = Depends(require_tenant)) -> dict:
    settings = await request.app.state.storage.get_agent_settings(
        tenant["tenant_id"], agent_type="leads"
    )
    autonomy = normalize_autonomy(settings.get("autonomy"))
    nivatext = await _nivatextens_lage(request.app.state.storage, tenant["tenant_id"], settings)
    return {
        "autonomy": autonomy,
        "autonomy_description": describe_autonomy(autonomy, **nivatext),
        "autonomy_levels": [
            {"value": level, "description": describe_autonomy(level, **nivatext)} for level in AUTONOMY_LEVELS
        ],
        "icp": normalize_icp(settings.get("icp")),
        "eskalering": eskalering.normalisera(settings.get("eskalering")),
        "automation": automation.normalisera(settings.get("automation")),
        "crm_synk": _crm_synk_val(settings),
        # Normaliserad — UI:t ska se samma värde som köningen använder.
        "signatur": normalisera_signatur(settings.get("signatur")),
        # Fas 8: kundens egna produkter och segment, som researchen läser dem.
        "produkter": las_produkter(settings),
        "segment": validera_segment(settings.get("segment")),
        "offentlig_sektor": bool(settings.get("offentlig_sektor")),
        "webbplats_kravs": settings.get("webbplats_kravs") is not False,
        "behov": str(settings.get("behov") or ""),
        "malgruppsgrind": malgruppsgrind_normalisera(settings.get("malgruppsgrind")),
        "nyckeltalssignaler": settings.get("nyckeltalssignaler") is True,
        # Mötesinställningarna (planen 2026-12-04, del E), normaliserade.
        "moten": moten_for_kunden(moten_installningar(settings)),
        "svarston": svarston.normalisera(settings.get("svarston")),
        # Valen som finns att välja MELLAN, inte kundens val. UI:t ska kunna
        # rendera en lista utan att ha en egen kopia av geo.py och sni.py —
        # en andra kopia hade drivit isär, och symptomet blivit att ett
        # regionval som ser giltigt ut i webbläsaren ger 422 vid sparning.
        "options": {
            "geo": [
                {"value": nyckel, "label": beskriv_region(nyckel)}
                for nyckel in kanda_regioner()
            ],
            "sni": [
                {"value": kod, "label": beskriv_kod(kod)} for kod in sorted(SNI_NAMN)
            ],
            "max_prospects_per_run_tak": MAX_PROSPECTS_TAK,
            "smaforetag_anstallda": list(SMAFORETAG_ANSTALLDA),
        },
    }


@router.put("/api/leads/config")
async def put_leads_config(
    request: Request, payload: LeadsConfigRequest, tenant: dict = Depends(require_tenant)
) -> dict:
    storage = request.app.state.storage
    current = await storage.get_agent_settings(tenant["tenant_id"], agent_type="leads")

    # Slår ihop i stället för att ersätta: UI:t har två separata formulär
    # (autonomi och ICP), och en PUT från det ena får inte nolla det andra.
    merged = dict(current)
    if payload.autonomy is not None:
        merged["autonomy"] = normalize_autonomy(payload.autonomy)
    if payload.icp is not None:
        # Skrivvägen är STRIKT (DEL 1.1). Ett ICP som inte går att tolka ska ge
        # 422 med ett begripligt svenskt fel — aldrig tyst falla tillbaka på
        # "alla företag i Sverige", vilket är vad ett bortfiltrerat geo-fält
        # hade betytt i praktiken.
        #
        # validate_icp returnerar det normaliserade värdet, så den tysta
        # borttagningen av okända nycklar (skyddet mot insmugglade
        # `system_prompt`) ligger kvar oförändrad. Se app/leads/icp.py.
        try:
            merged["icp"] = validate_icp(payload.icp)
        except IcpValidationError as error:
            raise HTTPException(status_code=422, detail=str(error)) from None
    if payload.eskalering is not None:
        # Fältvis sammanslagning: en växel skickar bara sitt eget fält.
        merged["eskalering"] = eskalering.normalisera(
            {
                **eskalering.normalisera(current.get("eskalering")),
                **payload.eskalering.model_dump(exclude_none=True),
            }
        )
    if payload.automation is not None:
        # Fältvis per typ, samma princip som eskaleringen.
        regler = automation.normalisera(current.get("automation"))
        andrat = payload.automation.model_dump(exclude_none=True, by_alias=True)
        for typ, falt in (andrat.get("per_typ") or {}).items():
            regler["per_typ"][typ].update(falt)
        if "jev_bortval" in andrat:
            regler["jev_bortval"] = andrat["jev_bortval"]
        if "struktur" in andrat:
            regler["struktur"] = andrat["struktur"]
        if "max_uppfoljningar" in andrat:
            regler["max_uppfoljningar"] = andrat["max_uppfoljningar"]
        if andrat.get("autopilot"):
            regler["autopilot"].update(andrat["autopilot"])
        merged["automation"] = automation.normalisera(regler)
    if payload.crm_synk is not None:
        val = payload.crm_synk.model_dump()
        if val["integration_id"]:
            kraev_uuid(val["integration_id"], "Integrationen")
            from ..integrationer import lagring as integrationer

            if not await integrationer.hamta(storage, tenant["tenant_id"], val["integration_id"]):
                raise HTTPException(status_code=422, detail="Integrationen finns inte.")
        merged["crm_synk"] = val
    if payload.signatur is not None:
        # Sparas som den skickades (minus None-fält); läsarna normaliserar.
        # `aktiv: false` är avstängningen — fältet nollas aldrig tyst av en
        # PUT från ett annat formulär, samma princip som autonomi/ICP.
        merged["signatur"] = payload.signatur.model_dump(exclude_none=True)
    # Produkter, målsegment och offentlig sektor (2026-10-06). Kundens
    # uttryckliga val: produktvalet i researchen läser `produkter`, och
    # profilkompilatorn läser `segment` och `offentlig_sektor` före sin egen
    # tolkning (leads/profil.kundval). En ändring här kompilerar om profilen
    # vid nästa körning, eftersom de ingår i profilens indatahash.
    if payload.produkter is not None:
        merged["produkter"] = [p.model_dump() for p in payload.produkter]
        # Före sparningen: ett namn som tabellen nekar ska inte halvsparas.
        try:
            produkter_modul.validera_lista(merged["produkter"])
        except produkter_modul.Produktfel as fel:
            raise HTTPException(
                status_code=fel.status, detail={"code": fel.kod, "message": fel.en, "meddelande": fel.sv}
            ) from None
    if payload.segment is not None:
        merged["segment"] = [s.model_dump() for s in payload.segment]
    if payload.offentlig_sektor is not None:
        merged["offentlig_sektor"] = payload.offentlig_sektor
    # Webbplatskravet och behovskravet (Sebbe 2026-10-30): också profilindata.
    if payload.webbplats_kravs is not None:
        merged["webbplats_kravs"] = payload.webbplats_kravs
    if payload.behov is not None:
        merged["behov"] = payload.behov.strip()
    # Målgruppsgrinden och nyckeltalen (Sebbe 2026-12-15): också profilindata.
    if payload.malgruppsgrind is not None:
        merged["malgruppsgrind"] = payload.malgruppsgrind.model_dump(exclude_none=True)
    if payload.nyckeltalssignaler is not None:
        merged["nyckeltalssignaler"] = payload.nyckeltalssignaler
    if payload.moten is not None:
        # Fältvis, som eskaleringen: ett formulär skickar bara sina fält.
        merged["moten"] = moten_normalisera(
            {**moten_installningar(current), **payload.moten.model_dump(exclude_none=True)}
        )

    if payload.svarston is not None:
        merged["svarston"] = svarston.normalisera(
            {**svarston.normalisera(current.get("svarston")), **payload.svarston.model_dump(exclude_none=True)}
        )

    # auto_send-grinden körs EFTER sammanslagningen, mot det ICP som faktiskt
    # kommer att gälla. Hade den körts mot `current` kunde en och samma PUT
    # både fylla i målgruppen och slå på automatiskt utskick, och grinden
    # hade bedömt ett läge som var sant en millisekund tidigare.
    if merged.get("autonomy") == "auto_send":
        produkt = await storage.get_latest_context_doc(
            tenant["tenant_id"], kind="product_marketing"
        )
        from ..leads import avsandare as avsandarval

        # Avsändaren som utskicken faktiskt går med (ss_avsandare, P2). Ett
        # hinder (inget mejlval, ingen avsändare, ingen svarsväg) ger ingen.
        avsandaren = await avsandarval.valj(storage, tenant["tenant_id"])
        beslut = kan_aktivera_auto_send(
            icp_ar_ifyllt=not icp_ar_tomt(normalize_icp(merged.get("icp"))),
            business_context_ar_ifyllt=business_context_ar_ifyllt(
                (produkt or {}).get("content")
            ),
            avsandare=None if avsandaren.hinder else avsandaren.fran_adress,
        )
        if not beslut.tillaten:
            raise HTTPException(
                status_code=422,
                detail=(
                    "Automatiskt utskick går inte att aktivera än. "
                    + " ".join(beslut.hinder)
                ),
            )

    saved = await storage.set_agent_settings(
        tenant["tenant_id"], agent_type="leads", settings=merged
    )
    if payload.signatur is not None:
        # Den nya signaturen i alla osända utkast, också de köade (Anton
        # 2026-12-10). Ett fel fäller inte sparningen: sändvägen byter igen.
        from ..leads.signatur import byt_i_utkast

        try:
            await byt_i_utkast(storage, tenant["tenant_id"])
        except Exception:  # noqa: BLE001
            logger.exception("Signaturen kunde inte bytas i utkasten för %s.", tenant["tenant_id"])
    # Produkterna är rader sedan migration 195 (planen P6): listan här är den
    # gamla skrivvägen, och tabellen följer den. Segmenten och offentlig sektor
    # hamnar på den första produkten när kunden har produkter.
    if payload.produkter is not None:
        await produkter_modul.fran_lista(storage, tenant["tenant_id"], merged["produkter"])
    if payload.segment is not None or payload.offentlig_sektor is not None:
        await produkter_modul.satt_kundniva(
            storage, tenant["tenant_id"],
            segment=merged["segment"] if payload.segment is not None else None,
            offentlig_sektor=payload.offentlig_sektor,
        )
    autonomy = normalize_autonomy(saved.get("autonomy"))
    return {
        "autonomy": autonomy,
        "autonomy_description": describe_autonomy(
            autonomy, **await _nivatextens_lage(storage, tenant["tenant_id"], saved)
        ),
        "icp": normalize_icp(saved.get("icp")),
        "eskalering": eskalering.normalisera(saved.get("eskalering")),
        "automation": automation.normalisera(saved.get("automation")),
        "crm_synk": _crm_synk_val(saved),
        "signatur": normalisera_signatur(saved.get("signatur")),
        "moten": moten_for_kunden(moten_installningar(saved)),
        "svarston": svarston.normalisera(saved.get("svarston")),
    }


async def _erbjudandelage(storage, tenant_id: str, settings: dict) -> dict:
    """Katalogen, kundens val och utfallet per erbjudande. Bara kundens egna
    trådar och statusar räknas; inget härlett ur webbedömningen ingår."""
    val = erbjudanden.normalisera(settings.get("erbjudanden"))
    return {
        "katalog": [
            {"nyckel": e.nyckel, "namn": e.namn, "form": e.form, "egen": e.nyckel in val["egna"]}
            for e in erbjudanden.armar(val).values()
        ],
        "former": [{"nyckel": k, "namn": namn} for k, (namn, _) in erbjudanden.FORMER.items()],
        # Kundens produkter: villkoren kan skrivas per produkt.
        "produkter": [p["namn"] for p in las_produkter(settings)],
        **val,
        # Demolänkens klick och besök bara i Admin-översikten (SEC-08,
        # api/admin.py:tenant_demolank).
        "resultat": erbjudanden.utan_demolank(
            erbjudanden.sammanstall(
                await storage.erbjudande_utfall(tenant_id), val, await storage.struktur_utfall(tenant_id)
            )
        ),
    }


@router.get("/api/leads/erbjudanden")
async def get_leads_erbjudanden(request: Request, tenant: dict = Depends(require_tenant)) -> dict:
    """Erbjudandena Iris A/B-testar i kalla mejl (app/leads/erbjudanden.py)."""
    storage = request.app.state.storage
    settings = await storage.get_agent_settings(tenant["tenant_id"], agent_type="leads")
    return await _erbjudandelage(storage, tenant["tenant_id"], settings)


@router.put("/api/leads/erbjudanden")
async def put_leads_erbjudanden(
    request: Request, payload: ErbjudandenRequest, tenant: dict = Depends(require_tenant)
) -> dict:
    """Aktiva erbjudanden, vikter och villkor. Ett utelämnat fält behåller det
    sparade. Ett byte påverkar bara utkast som skrivs efteråt."""
    storage = request.app.state.storage
    current = await storage.get_agent_settings(tenant["tenant_id"], agent_type="leads")
    sparat = erbjudanden.normalisera(current.get("erbjudanden"))
    aktiva = [a.model_dump() for a in payload.aktiva] if payload.aktiva is not None else sparat["aktiva"]
    villkor = payload.villkor if payload.villkor is not None else sparat["villkor"]
    egna = (
        {k: e.model_dump() for k, e in payload.egna.items()} if payload.egna is not None else sparat["egna"]
    )
    amnen = payload.amnen if payload.amnen is not None else sparat.get("amnen")
    kort_utfall = payload.kort_utfall if payload.kort_utfall is not None else sparat.get("kort_utfall")
    demo = payload.demo if payload.demo is not None else sparat.get("demo")
    webbplats = sparat.get("webbplats")
    if payload.webbplats is not None and webblank.normalisera(payload.webbplats) != webbplats:
        # Webbplatslänken är tillägget webblank: grinden sitter här, inte bara i
        # gränssnittet, och i testläge går den inte att ändra (som kopplingarna).
        # Att ta bort adressen kräver varken tillägget eller ett lyft testläge.
        if webblank.normalisera(payload.webbplats):
            await webblank_grind(storage, tenant)
        webbplats = payload.webbplats
    try:
        nytt = erbjudanden.validera(
            aktiva, villkor, [p["namn"] for p in las_produkter(current)], egna, amnen, kort_utfall, demo, webbplats
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None
    saved = await storage.set_agent_settings(
        tenant["tenant_id"], agent_type="leads", settings={**current, "erbjudanden": nytt}
    )
    return await _erbjudandelage(storage, tenant["tenant_id"], saved)


async def demolankslage(storage, tenant_id: str, limit: int = 200) -> dict:
    """Vilka som klickat på demolänken i utkasten och vilka som faktiskt
    besökt demon (app/leads/demolank.py, migration 116). Ett klick utan besök
    kan vara mottagarens e-postskydd; ett besök är en människa på sidan.

    Antons beslut 2026-11-29: ENDAST i Admin-översikten. Kundens väg
    GET /api/leads/demobesok är borttagen; datan lämnar bara master-vägen
    GET /api/admin/tenants/{id}/demolank (api/admin.py, SEC-08)."""
    rader = await storage.demobesok(tenant_id, limit=max(1, min(limit, 500)))
    # Skapat konto (Sebbes beställning 2026-12-04): mottagare vars adress har ett
    # konto skapat efter länken. Går frågan inte att ställa ska klicken och
    # besöken ändå visas: talet blir då None och rutan visar ett streck.
    try:
        konton: set[str] | None = await storage.demolank_konton(tenant_id)
    except Exception:  # noqa: BLE001
        logger.warning("demolank_konton föll för %s", tenant_id, exc_info=True)
        konton = None
    settings = await storage.get_agent_settings(tenant_id, agent_type="leads")
    val = erbjudanden.normalisera(settings.get("erbjudanden"))
    namn = {k: e.namn for k, e in erbjudanden.armar(val).items()}
    return {
        "besokare": [
            {
                # Mottagaren: prospektets adress, som tråden (och därmed tokenen) går till.
                **{k: r.get(k) for k in ("foretag", "kontakt", "epost", "struktur")},
                "prospect_id": str(r["prospect_id"]) if r.get("prospect_id") else None,
                "erbjudande": namn.get(r.get("erbjudande"), r.get("erbjudande")),
                "klick": int(r.get("klick") or 0),
                "besok": int(r.get("besok") or 0),
                **{
                    k: (r[k].isoformat() if hasattr(r.get(k), "isoformat") else r.get(k))
                    for k in ("forsta_klick", "senaste_klick", "forsta_besok", "senaste_besok")
                },
                # Bara skannerklick, inget mänskligt klick och inget besök.
                "skanner_misstankt": bool(r.get("skanner_klick")) and not r.get("klick") and not r.get("besok"),
                "konto": None if konton is None else str(r.get("epost") or "").strip().lower() in konton,
            }
            for r in rader
        ],
        "totalt": {
            **await storage.demolank_totalt(tenant_id),
            "konton": None if konton is None else len(konton),
        },
        # Klick och besök per erbjudande och struktur, som kundens
        # /api/leads/erbjudanden inte längre bär.
        "resultat": erbjudanden.bara_demolank(
            erbjudanden.sammanstall(
                await storage.erbjudande_utfall(tenant_id), val, await storage.struktur_utfall(tenant_id)
            )
        ),
    }


# -- Den spårade länken till kundens egen webbplats (tillägget webblank) -------
#
# Antons beställning 2026-12-03: kunderna ska kunna länka sin egen webbplats i
# utskicken "på samma sätt och se det precis som vi". app/leads/webblank.py,
# migration 173, docs/crm/SPARAD-LANK.md. Till skillnad från demolänken (bara
# Admin-översikten, SEC-08) är det här kundens egen data om kundens egna
# utskick, och den lämnar bara kundens egen väg, grindad på tillägget.

WEBBLANK_SAKNAS = {
    "code": "addon_missing",
    "kod": "addon_missing",
    "meddelande": "Spårad webbplatslänk är ett tillägg. Hör av er till oss så slår vi på det.",
    "message": "Tracked website link is an add-on. Get in touch and we will switch it on.",
}


async def webblank_grind(storage, tenant: dict) -> None:
    """403 utan tillägget, 403 `testlage` i testläge. För skrivvägarna."""
    if not await webblank.har_tillagg(storage, tenant["tenant_id"]):
        raise HTTPException(status_code=403, detail=WEBBLANK_SAKNAS)
    await testlage.kraev_ej_testlage(storage, tenant["tenant_id"], slug=testlage.slug_ur(tenant))


def _iso(varde):
    return varde.isoformat() if hasattr(varde, "isoformat") else varde


async def webblankslage(storage, tenant_id: str, limit: int = 200) -> dict:
    """Inställningen, skriptets läge och vilka som besökt kundens webbplats.
    Utan tillägget: bara `tillagg: false`, ingen data."""
    if not await webblank.har_tillagg(storage, tenant_id):
        return {"tillagg": False}
    settings = await storage.get_agent_settings(tenant_id, agent_type="leads")
    val = erbjudanden.normalisera(settings.get("erbjudanden"))
    namn = {k: e.namn for k, e in erbjudanden.armar(val).items()}
    bas = get_settings().publik_bas_url
    rader = await storage.demobesok(tenant_id, limit=max(1, min(limit, 500)), slag="webbplats")
    return {
        "tillagg": True,
        "webbplats": val.get("webbplats"),
        "produkter": [p["namn"] for p in las_produkter(settings)],
        "skriptrad": webblank.skriptrad(bas) if bas else None,
        # När skriptet senast hördes av från kundens sajt (provlänken eller en mottagare).
        "skript_hort": _iso(await storage.webblank_skript_hort(tenant_id)),
        "besokare": [
            {
                **{k: r.get(k) for k in ("foretag", "kontakt", "epost")},
                "prospect_id": str(r["prospect_id"]) if r.get("prospect_id") else None,
                "erbjudande": namn.get(r.get("erbjudande"), r.get("erbjudande")),
                "klick": int(r.get("klick") or 0),
                "besok": int(r.get("besok") or 0),
                **{k: _iso(r.get(k)) for k in ("forsta_klick", "senaste_klick", "forsta_besok", "senaste_besok")},
                "skanner_misstankt": bool(r.get("skanner_klick")) and not r.get("klick") and not r.get("besok"),
            }
            for r in rader
        ],
        "totalt": await storage.demolank_totalt(tenant_id, slag="webbplats"),
    }


@router.get("/api/leads/webblank")
async def get_leads_webblank(request: Request, limit: int = 200, tenant: dict = Depends(require_tenant)) -> dict:
    return await webblankslage(request.app.state.storage, tenant["tenant_id"], limit)


@router.post("/api/leads/webblank/prov")
async def post_leads_webblank_prov(request: Request, tenant: dict = Depends(require_tenant)) -> dict:
    """Provlänken: kundens sparade adress med en provtoken, för att se att
    skriptet hörs av. Räknas aldrig som ett besök av en mottagare."""
    storage = request.app.state.storage
    await webblank_grind(storage, tenant)
    settings = await storage.get_agent_settings(tenant["tenant_id"], agent_type="leads")
    adress = webblank.normalisera((settings.get("erbjudanden") or {}).get("webbplats"))
    mal = webblank.demo_for(adress, None)
    if not mal:
        raise HTTPException(status_code=422, detail="Spara adressen till er webbplats först.")
    token = await storage.webblank_provtoken(tenant["tenant_id"], mal_url=mal)
    return {"lank": webblank.lank(mal, token)}


def _crm_synk_val(settings: dict) -> dict:
    val = settings.get("crm_synk") if isinstance(settings.get("crm_synk"), dict) else {}
    leverantor = val.get("leverantor")
    return {
        "leverantor": leverantor if leverantor in ("hubspot", "pipedrive") else None,
        "integration_id": val.get("integration_id") or None,
    }


@router.get("/api/leads/profil")
async def get_iris_profil(request: Request, tenant: dict = Depends(require_tenant)) -> dict:
    """Iris-profilen — hur Iris tolkat kundens affärskontext och filter.

    Kompileras om när indata ändrats (hashen i app/leads/profil.py), så
    kunden ser alltid tolkningen av det som faktiskt gäller i nästa körning.
    Utan LLM-nyckel blir profilen regelbaserad och säger det själv."""
    if granskarsession.endast_lasning():
        # Granskarens session (uppgift 2.1) läser den sparade profilen: en ny tolkning är ett
        # modellanrop och en skrivning, och görs först när kunden själv läser.
        sparad = (await request.app.state.storage.get_agent_settings(tenant["tenant_id"], agent_type="leads")).get(
            "profil"
        )
        return {"profil": sparad if isinstance(sparad, dict) else None}
    return {"profil": await sakerstall_profil(request.app.state.storage, tenant["tenant_id"])}


@router.post("/api/leads/profil/tolka-om")
async def tolka_om_iris_profil(request: Request, tenant: dict = Depends(require_tenant)) -> dict:
    """Tvingar en ny tolkning — samma indata kan ge en bättre tolkning när
    modellen eller prompten förbättrats."""
    await _kraev_leads_budget(request.app.state.storage, tenant["tenant_id"])
    return {"profil": await sakerstall_profil(request.app.state.storage, tenant["tenant_id"], tvinga=True)}


@router.get("/api/leads/jev/statistik")
async def get_jev_statistik(request: Request, tenant: dict = Depends(require_tenant)) -> dict:
    """Jevs triage och klassning mot kodens nivå — underlaget för att slå på
    läge "pa" (app/leads/jev.py). Läser bara redan sparade bedömningar."""
    from ..leads import jev

    rader = await request.app.state.storage.list_prospects(tenant["tenant_id"], limit=500)
    return jev.statistik(rader)


@router.get("/api/leads/korningar")
async def lista_korningar(
    request: Request, tenant: dict = Depends(require_tenant), limit: int = 20, detalj: bool = False
) -> dict:
    """Kundens körningar ur liggaren (migration 080, INV-JOB-003): det som
    går att följa, lämna och återvända till. `korning` är motorns tillstånd
    (app/leads/korning.py) för Iris-körningar; listjobb (scope 'lista') har
    inget tillstånd men syns med status och felorsak. Nyast först.

    Listan är ett sammandrag (2026-11-15): trattens bortvalda bolag och
    barnjobben står som `tratt_antal` och `jobs_antal`, och den utfällda raden
    hämtar körningen själv (GET /leads/korningar/{id}). `detalj=1` ger de
    hela listorna, som förut.

    `autopilot` är autopilotens läge i dag (leads/autopilot.py:lage): vad den
    startat, eller varför den inte startat något. Körningarna är platsen där
    kunden följer vad Iris gör, så utfallet står här (projektregeln om
    förlopp och utfall). None om läget inte gick att läsa."""
    storage = request.app.state.storage
    rader = await storage.list_leads_korningar(
        tenant["tenant_id"], limit=max(1, min(limit, 100)), sammandrag=not detalj
    )
    try:
        from ..leads import autopilot

        autopilotens = await autopilot.lage(storage, tenant["tenant_id"], slug=testlage.slug_ur(tenant))
    except Exception:  # noqa: BLE001 — läget får aldrig fälla körningslistan
        logger.exception("Kunde inte läsa autopilotens läge för %s.", tenant["tenant_id"])
        autopilotens = None
    drift = await har_adminbevis(request, tenant)
    return {"korningar": [_utan_kandidater(r, drift=drift) for r in rader], "autopilot": autopilotens}


#: Motorns arbetsminne i körningens tillstånd — inget av det är kundens vy.
#:  - kandidater: registrets namn, roller och telefon
#:  - webbpool: bolag med län på väg till webbyråernas pool; länfördelningen
#:    är hemlig för alla utom plattformsadmin och webbyråkunderna (CLAUDE.md
#:    2026-10-08) och läckte här till varje kund fram till 2026-10-10
#:  - listspar, utslag, rapporterade: underlag som sparas på annat håll
#:    (listspåret, prospekten). Ingen vy läser dem, och de var ~80 % av
#:    körningslistans 640 KB per hämtning.
#:  - webbpool_startad: motorns flagga att poolen startats; avslöjar för kunden
#:    att bolagen bedöms för någon annan (SEC-04 2026-11-29). Skärs bara här,
#:    inte i lagringens lätta läsning, så att flaggan överlever återtag.
_ARBETSMINNE = frozenset({"kandidater", "webbpool", "listspar", "utslag", "rapporterade", "webbpool_startad"})


def _utan_kandidater(rad: dict, *, drift: bool = False) -> dict:
    """Körningen utan motorns arbetsminne (_ARBETSMINNE): det lämnar aldrig API:t.

    Inte heller driftens uppgifter (granskningen S9 2026-12-06): efterkontrollens
    kostnad och felklass, och listspårets felklass, som blir bara att det föll.
    Sammanfattningens mening om betalda sidhämtningar och cachen skärs också
    (Sebbe 2026-12-15). Med `drift` (master eller ett giltigt adminbevis från plattformsadmin,
    app/api/adminbevis.py) står de kvar; arbetsminnet skärs ändå."""
    k = rad.get("korning")
    if not isinstance(k, dict):
        return rad
    from ..leads.korning import utan_driftsiffror

    sammanfattning = {f: utan_driftsiffror(k.get(f)) for f in ("sammanfattning", "sammanfattning_en") if f in k}
    bar_drift = not drift and (
        "efterkontroll" in k
        or isinstance(k.get("listspar_fel"), str)
        or any(v != k.get(f) for f, v in sammanfattning.items())
    )
    if not (_ARBETSMINNE & k.keys()) and not bar_drift:
        return rad
    from ..leads.efterkontroll import efterkontroll_for_kund

    ut = {f: v for f, v in k.items() if f not in _ARBETSMINNE}
    if "efterkontroll" in ut:
        ut["efterkontroll"] = efterkontroll_for_kund(ut["efterkontroll"], drift=drift)
    if ut.get("listspar_fel") and not drift:
        ut["listspar_fel"] = True
    if not drift:
        ut.update(sammanfattning)
    return {**rad, "korning": ut}


@router.get("/api/leads/korningar/{job_id}")
async def hamta_korning(
    request: Request, job_id: str, tenant: dict = Depends(require_tenant)
) -> dict:
    """EN körning. 404 när raden inte finns — inte ett tomt svar, så UI:t
    kan skilja "borta" från "inte startad än"."""
    storage = request.app.state.storage
    rad = await storage.get_leads_korning(tenant["tenant_id"], job_id, arbetsminne=False)
    if rad is None:
        raise HTTPException(status_code=404, detail="Körningen finns inte.")
    svar = _utan_kandidater(rad, drift=await har_adminbevis(request, tenant))
    # Översikten per körning (Anton 2026-12-04): hur många av körningens leads
    # som kontaktats, följts upp och svarat. Ett fel här får inte fälla vyn.
    korning = svar.get("korning") if isinstance(svar.get("korning"), dict) else None
    if korning is not None:
        prospekt = sorted({str(j["prospect_id"]) for j in (korning.get("jobs") or []) if j.get("prospect_id")})
        try:
            utskick = await storage.utskick_for_prospekt(tenant["tenant_id"], prospekt)
            # En kopia: raden kan vara lagringens eget objekt (MemoryStorage).
            svar = {**svar, "korning": {**korning, "utskick": utskick}}
        except Exception:  # noqa: BLE001
            logger.warning("Körningens utskick kunde inte räknas (%s)", job_id, exc_info=True)
    return svar


# -- En körnings utkast: se, skriv och skicka för alla leads på en gång -----
#
# Sebbe 2026-10-07: "Det ska inte vara svårt" att skicka ut till alla leads
# Iris hittar. Före de här tre endpointsen fanns körningens leads bara som
# namn i körningsvyn; utkasten låg i granskningskön utan koppling till
# körningen, och "Godkänn och skicka" gick en post i taget.


async def _korningens_leads(request: Request, tenant: dict, job_id: str) -> tuple[dict, list[dict]]:
    """(körningsraden, en post per lead med utkaststatus).

    status: samma härledning som listan och lådan (app/leads/utkaststatus.py)
    — 'vantar', 'godkant', 'koad', 'skickat', 'avvisat', 'stoppat' eller
    'saknas'. `notis` är skälet när utkast saknas — ur barnjobbets resultat,
    annars härlett ur prospektet.
    """
    from ..leads.discovery import mottagare

    storage = request.app.state.storage
    tenant_id = tenant["tenant_id"]
    rad = await storage.get_leads_korning(tenant_id, job_id)
    if rad is None:
        raise HTTPException(status_code=404, detail="Körningen finns inte.")
    jobb = [j for j in ((rad.get("korning") or {}).get("jobs") or []) if j.get("prospect_id")]
    # EN fråga för alla körningens leads, med texten (utkastet visas vid klick).
    lagen = await storage.utkast_lagen(tenant_id, med_text=True)
    nu = datetime.now(timezone.utc)
    plan = await sandplan.for_kund(storage, tenant_id, now=nu)
    leads: list[dict] = []
    sedda: set[str] = set()
    for j in jobb:
        pid = j["prospect_id"]
        if pid in sedda:
            continue
        sedda.add(pid)
        prospect = await storage.get_prospect(tenant_id, pid)
        if not prospect:
            continue
        lage = lagen.get(str(pid)) or {}
        if prospect.get("niva") == "C" and not lage:
            # Bortvalt i researchen (Anton 2026-10-25): det står under
            # Bortvalda med skälet och är inget lead. I listan såg det ut som
            # ett klart lead vars utkast aldrig skrevs, och "Skriv utkast"
            # researchade om det bara för att fälla det igen.
            continue
        harlett = utkaststatus.harled(lage, now=nu, plan=plan)
        post = {
            "prospect_id": pid,
            "company_name": prospect.get("company_name") or j.get("company_name"),
            "contact_email": prospect.get("contact_email"),
            "kan_mejlas": bool(mottagare(prospect)),
            "status": harlett["utkast_status"],
            # Bara ett väntande utkast godkänns härifrån ("Godkänn och skicka alla").
            "queue_item_id": harlett["queue_item_id"] if harlett["utkast_status"] == "vantar" else None,
            "skal": harlett["utkast_skal"],
            "skickas_tidigast": harlett["skickas_tidigast"],
            # Utkastets text (Sebbe 2026-10-07: klicka på ett lead i listan och
            # se dess utkast). Det väntande utkastet, annars senaste meddelandet.
            "subject": lage.get("subject"),
            "body": lage.get("body"),
            "notis": None,
        }
        if post["status"] == "saknas":
            barn = await request.app.state.jobs.get(j["job_id"]) or {}
            notis = ((barn.get("result") or {}) if isinstance(barn.get("result"), dict) else {}).get("draft_note")
            if not notis:
                notis = (
                    "Inget arbetsmejl hittades på bolagets sajt."
                    if not post["kan_mejlas"]
                    else "Inget utkast skrevs i körningen."
                )
            post["notis"] = notis
        leads.append(post)
    return rad, leads


def _antal_per_status(leads: list[dict]) -> dict[str, int]:
    antal: dict[str, int] = {}
    for lead in leads:
        antal[lead["status"]] = antal.get(lead["status"], 0) + 1
    antal["kan_skrivas"] = sum(1 for l in leads if l["status"] == "saknas" and l["kan_mejlas"])
    return antal


@router.get("/api/leads/korningar/{job_id}/utkast")
async def korningens_utkast(
    request: Request, job_id: str, tenant: dict = Depends(require_tenant)
) -> dict:
    """Körningens leads med utkaststatus per lead och antal per status."""
    _, leads = await _korningens_leads(request, tenant, job_id)
    svar: dict = {"leads": leads, "antal": _antal_per_status(leads)}
    return await _med_signatur(request.app.state.storage, tenant["tenant_id"], svar)


@router.post("/api/leads/korningar/{job_id}/utkast/skriv", status_code=202)
async def skriv_korningens_utkast(
    request: Request, job_id: str, tenant: dict = Depends(require_tenant)
) -> dict:
    """Skriver utkast till körningens leads som saknar ett men har en
    kontaktmejl (regel 10). Samma kedja som "Processa om" med utkast — ingen
    egen utkastväg — så faktagrinden, underlagsgolvet och mottagarregeln
    gäller precis som i körningen. Leads utan kontaktmejl hoppas över."""
    return await dubbelstart.en_gang(
        dubbelstart.nyckel(tenant["tenant_id"], "korningens-utkast", job_id),
        lambda: _skriv_korningens_utkast(request, job_id, tenant),
    )


async def _skriv_korningens_utkast(request: Request, job_id: str, tenant: dict) -> dict:
    _require_live_llm()
    storage = request.app.state.storage
    rad, leads = await _korningens_leads(request, tenant, job_id)
    att_skriva = [l for l in leads if l["status"] == "saknas" and l["kan_mejlas"]][:50]
    if not att_skriva:
        return {"count": 0, "jobs": []}
    await _kraev_leads_budget(storage, tenant["tenant_id"])
    prospekt = [p for l in att_skriva if (p := await storage.get_prospect(tenant["tenant_id"], l["prospect_id"]))]
    jobs = await _lagg_prospektjobb(
        request.app.state,
        tenant,
        prospekt,
        scope="research_and_draft",
        overrides=None,
        is_test=bool(rad.get("is_test")),
        limit=len(prospekt),
        # Körningens struktur (A/B): utkasten den saknade skrivs som resten.
        struktur=upplagg_modul.onskat((rad.get("korning") or {}).get("struktur")),
        produkt_id=(rad.get("korning") or {}).get("produkt_id"),
    )
    return {"count": len(jobs), "jobs": jobs}


@router.post("/api/leads/korningar/{job_id}/utkast/skicka", dependencies=[Depends(testlage.sparr_utskick)])
async def skicka_korningens_utkast(
    request: Request, job_id: str, tenant: dict = Depends(require_tenant)
) -> dict:
    """Godkänn och skicka ALLA körningens väntande utkast. Varje utkast går
    genom samma väg som ett enskilt klick (scheduler.skicka_godkant): tids-
    grinden, språkgrinden och de sex sändspärrarna — ett ja här går aldrig
    förbi dem. I tur och ordning, inte parallellt.

    Ett andra klick medan det första pågår väntar in det och får samma utfall
    (api/dubbelstart.py): två varv över samma utkast samtidigt var vägen till
    dubbla utskick."""
    await kraev_redo_att_skicka(request.app.state.storage, tenant)
    return await dubbelstart.en_gang(
        dubbelstart.nyckel(tenant["tenant_id"], "korningens-utskick", job_id),
        lambda: _skicka_korningens_utkast(request, job_id, tenant),
    )


@router.post("/api/leads/korningar/{job_id}/utkast/skicka-jobb", status_code=202, dependencies=[Depends(testlage.sparr_utskick)])
async def starta_korningens_utskick(
    request: Request, job_id: str, tenant: dict = Depends(require_tenant)
) -> dict:
    """Samma utskick som `/utkast/skicka`, som ett jobb (2026-11-10).

    Utskicket går igenom utkasten i tur och ordning och tar med fler än en
    handfull längre än de nio sekunder webbens proxy ger en POST: vyn visade
    ett fel medan utskicket gick vidare. Här får vyn ett jobb-id, hämtar
    förloppet (`klara` av `totalt`) med `GET /api/jobs/{id}` och till sist
    samma utfall. Går ett utskick redan för körningen svarar starten med det.
    """
    if await request.app.state.storage.get_leads_korning(tenant["tenant_id"], job_id) is None:
        raise HTTPException(status_code=404, detail="Körningen finns inte.")
    await kraev_redo_att_skicka(request.app.state.storage, tenant)
    # Urvalet görs HÄR, med anroparens omfång, och jobbet skickar bara det
    # (granskningen av samlingsgrenen, M1): en säljare skickar aldrig utkasten
    # till leads hon inte ser, hur jobbet än körs.
    _, leads = await _korningens_leads(request, tenant, job_id)
    urval = frozenset(str(lead["queue_item_id"]) for lead in leads if lead["status"] == "vantar" and lead["queue_item_id"])
    jobb, pagar = await bakgrund.starta(
        request.app.state, tenant["tenant_id"], f"korningens-utskick:{job_id}",
        lambda forlopp: _skicka_korningens_utkast(request, job_id, tenant, forlopp=forlopp, urval=urval),
    )
    return {"job_id": jobb, "pagar": pagar}


async def _skicka_korningens_utkast(
    request: Request, job_id: str, tenant: dict, *, forlopp: bakgrund.Forlopp | None = None,
    urval: frozenset[str] | None = None,
) -> dict:
    """`urval` är köposterna begäran valde med anroparens omfång (jobbets väg);
    utan det gäller begärans eget omfång (den synkrona vägen)."""
    from datetime import datetime, timezone

    from ..leads.scheduler import skicka_godkant
    from ..leads.send_provider import get_send_provider

    _, leads = await _korningens_leads(request, tenant, job_id)
    provider = get_send_provider()
    utfall: list[dict] = []
    vantande = [
        lead for lead in leads
        if lead["status"] == "vantar" and lead["queue_item_id"]
        and (urval is None or str(lead["queue_item_id"]) in urval)
    ]
    if forlopp is not None:
        await forlopp.satt(klara=0, totalt=len(vantande))
    for lead in vantande:
        godkannande = await skicka_godkant(
            request.app.state.storage, tenant["tenant_id"], lead["queue_item_id"], provider,
            now=datetime.now(timezone.utc),
        )
        res, skal = godkannande
        utfall.append({
            "company_name": lead["company_name"], "utfall": res, "skal": skal,
            "skal_en": _skal_en_ur(godkannande), "krav": _krav_ur(godkannande),
        })
        if forlopp is not None:
            await forlopp.satt(klara=len(utfall), totalt=len(vantande))
    return {
        "skickade": sum(1 for u in utfall if u["utfall"] == "sent"),
        "vantar_pa_fonstret": sum(1 for u in utfall if u["utfall"] == "requeued"),
        "stoppade": [u for u in utfall if u["utfall"] not in ("sent", "requeued")],
    }


@router.get("/api/leads/queue")
async def list_review_queue(
    request: Request, tenant: dict = Depends(require_tenant), limit: int = 1000
) -> dict:
    """Utkast som väntar på granskning. Tom lista är ett giltigt svar och
    betyder att agenten inte har något att visa — inte att något är fel.

    `signatur` följer med så att arbetsytan kan rendera signaturblocket med
    logotypen i utkastvyn — brödtexten bär bara textversionen (signatur.py),
    och utan logotyp-URL:en hade granskaren inte sett det mottagaren ser."""
    storage = request.app.state.storage
    items = await storage.list_review_queue(tenant["tenant_id"], limit=min(limit, 200))
    settings = await storage.get_agent_settings(tenant["tenant_id"], agent_type="leads")
    sig = svar_sig = normalisera_signatur(settings.get("signatur"))
    # Brödtexten är det granskaren och AI-knapparna arbetar på; svansen
    # (signatur + lagstadgad fot) är kodens text och visas, men redigeras
    # aldrig — se signatur.dela_utkast.
    for item in items:
        # Utkast köade innan hälsningspasset och signaturen fanns rättas HÄR,
        # i det lagrade utkastet (Sebbe 2026-10-11: alla befintliga utkast,
        # inte bara nya): hälsningsraden (app/leads/halsning.py) och
        # signaturen före foten. Idempotent — efter första läsningen ändras
        # ingenting, och granskningstexten förblir utskickstexten.
        sprak = "en" if item.get("language_state") == "en_confirmed" else "sv"
        # Utkastets egen signatur: den ansvarigas, och valet av nya eller
        # uppföljningar. Utan användarsignaturer är den arbetsytans (ingen läsning).
        sig = await for_trad_id(storage, tenant["tenant_id"], item.get("thread_id"), settings)
        if sig and sig.get("text") != (svar_sig or {}).get("text"):
            item["signatur"] = {**sig, "text": bygg_signaturtext(sig)}
        brodtext, svans = dela_utkast(item.get("body") or "", sig)
        if not brodtext.strip():
            # Inget utkast att rätta — en post utan text ska synas som en
            # sådan, inte få en hälsningsrad och en signatur av fixen.
            item["brodtext"], item["svans"] = brodtext, svans
            continue
        ny_brodtext = normalisera_utkast(
            brodtext, kontakt=item.get("contact_name"), bolag=item.get("company_name"), sprak=sprak,
            epost=item.get("prospect_email"), svar=bool(item.get("last_inbound_at")),
        )
        halsning = halsning_i(settings, item)
        ny = sla_ihop(ny_brodtext, svans, sig, halsning=halsning)
        if sig:
            ny = med_signatur_fore_fot(ny, sig, halsning=halsning)
        if ny != (item.get("body") or "") and item.get("message_id"):
            # Granskarens session (uppgift 2.1) skriver aldrig: den ser det rättade
            # utkastet, men lagret rättas först när kunden själv läser.
            if not getattr(request.state, "granskare", False):
                await storage.update_outreach_message_text(
                    tenant["tenant_id"], item["message_id"], subject=item.get("subject") or "", body=ny
                )
            item["body"] = ny
        item["brodtext"], item["svans"] = dela_utkast(item.get("body") or "", sig)
    svar: dict = {"items": items}
    if svar_sig:
        svar["signatur"] = {**svar_sig, "text": bygg_signaturtext(svar_sig)}
    return svar


@router.put("/api/leads/queue/{item_id}")
async def update_queue_item_text(
    request: Request, item_id: str, payload: dict, tenant: dict = Depends(require_tenant)
) -> dict:
    """Granskarens redigering (Skriv om, Förbättra, egen text) sparas i
    utkastet före godkännandet, så att det är den texten som skickas. Bara
    ett utkast som väntar; ett skickat mejl går inte att skriva om."""
    storage = request.app.state.storage
    tenant_id = tenant["tenant_id"]
    item = await storage.get_send_queue_item(tenant_id, item_id)
    if item is None:
        raise _utkastet_finns_inte()
    if item.get("status") not in ("awaiting_review", "queued"):
        raise _redan_hanterat(
            "Utkastet är redan hanterat och kan inte ändras.", "The draft has already been handled and cannot be changed."
        )
    amne = str(payload.get("subject") or "").strip()
    brodtext = payload.get("brodtext")
    text = str((brodtext if brodtext is not None else payload.get("body")) or "").strip()
    await spara_utkasttext(
        storage, tenant_id, str(item["thread_id"]), amne=amne, text=text, ar_brodtext=brodtext is not None
    )
    return {"id": item_id, "subject": amne}


async def spara_utkasttext(
    storage, tenant_id: str, thread_id: str, *, amne: str, text: str, ar_brodtext: bool = True
) -> dict:
    """Sparar en människas redigering i trådens väntande utkast och
    returnerar meddelandet. Delas av granskningskön och konversationens
    utkaststudio (app/api/leads_konversationer.py)."""
    if not amne or not text:
        raise HTTPException(status_code=422, detail="Ämnesrad och text får inte vara tomma.")
    if len(amne) > 200 or len(text) > 8000:
        raise HTTPException(status_code=422, detail="Ämnesraden får vara högst 200 tecken och texten 8 000.")
    meddelande = await storage.get_pending_outreach_message(tenant_id, thread_id)
    if meddelande is None:
        raise HTTPException(status_code=409, detail="Utkastet har ingen text att ändra.")
    # Signaturen och den lagstadgade foten är kodens text: de följer med från
    # det köade utkastet oavsett vad redigeringen gjorde. Utan dem gick mejlet
    # ut utan logga (bygg_html hittar inte blocket) eller stoppades av
    # send_guard (foten saknas). Skickas hela mejlet (`body`, äldre klient)
    # skalas en eventuell svans av först, så att den inte hamnar dubbelt.
    settings = await storage.get_agent_settings(tenant_id, agent_type="leads")
    sig = await for_trad_id(storage, tenant_id, thread_id, settings)
    _, svans = dela_utkast(meddelande.get("body") or "", sig)
    if not ar_brodtext:
        text, _ = dela_utkast(text, sig)
    trad = await storage.get_outreach_thread(tenant_id, thread_id) or {}
    halsning = halsning_i(settings, trad)
    text = sla_ihop(text, svans, sig, halsning=halsning)
    # Signaturen ska alltid med (Sebbe 2026-10-11) — också när det lagrade
    # utkastet saknade den (köat innan signaturen fanns, eller signaturen
    # bytt sedan dess): svansen bar då ingen signatur att sätta tillbaka,
    # och en omskrivning via Förbättra/Personalisera sparades utan block.
    if sig:
        text = med_signatur_fore_fot(text, sig, halsning=halsning)
    await storage.update_outreach_message_text(tenant_id, meddelande["id"], subject=amne, body=text)
    return {**meddelande, "subject": amne, "body": text}


async def kraev_redo_att_skicka(storage: Any, tenant: dict) -> None:
    """409 `krav` när ett av kundens krav stoppar ALLA utskick (mejlvalet,
    avsändaren, svarsvägen, företagsnamnet). Körs före ett utskick i mängd
    (körningens och kampanjens), så att kunden får ETT svar med kravet och
    vägen till fältet i stället för ett stopp per utkast. Testläget har sin
    egen spärr (testlage.sparr) och sitt eget svar."""
    from ..leads.beredskap import ALLA, utskicksberedskap

    svar = await utskicksberedskap(storage, tenant["tenant_id"], slug=testlage.slug_ur(tenant))
    stopp = next((k for k in svar["krav"] if k["stoppar"] == ALLA and k["nyckel"] != "testlage"), None)
    if stopp is None:
        return
    # Utskicket i mängd når aldrig sändaren, så stoppet når Snajp härifrån
    # (P4, granskningen 2026-12-06 S2). Kastar aldrig.
    from ..leads import stoppat_utskick
    from ..leads.beredskap import SPARR_KRAV

    par = next((p for p in SPARR_KRAV if p.krav == stopp["nyckel"]), None)
    if par is not None:
        await stoppat_utskick.anmal(storage, tenant["tenant_id"], par.regel, par.orsak, now=datetime.now(timezone.utc))
    raise HTTPException(
        status_code=409,
        detail={
            "kod": "krav", "code": "krav",
            "message": stopp["lage"]["sv"], "meddelande": stopp["lage"]["sv"], "message_en": stopp["lage"]["en"],
            "krav": {n: stopp[n] for n in ("nyckel", "rubrik", "atgard", "atgardas_av", "falt")},
        },
    )


def _krav_ur(godkannande: Any) -> dict | None:
    """Kravet bakom stoppet i ett svar från Godkänn och skicka, i ytans form
    (nyckel, rubrik, vägen till fältet). Varje väg som godkänner och skickar
    lämnar det: enskilt, Skicka nu, körningens och kampanjens utskick och
    konversationens svar (granskningen av P1, 2026-12-05)."""
    from ..leads.beredskap import kravsvar

    return kravsvar(getattr(godkannande, "krav", None))


def _skal_en_ur(godkannande: Any) -> str | None:
    """Stoppets skäl på engelska (`send_guard_skal_en`), eller None när spärren
    bara har svenska: ytan visar då `skal` (rättning 14, 2026-12-05)."""
    return getattr(godkannande, "skal_en", None)


#: Granskarens besked per utfall (Godkänn och skicka).
_UTFALL_TEXT = {
    "sent": "Skickat.",
    "requeued": "Godkänt. Mejlet skickas i tur och ordning från kön, vardagar från 08:00.",
    "blocked": "Stoppat av en sändspärr",
    "awaiting_review": "Inte skickat, behöver granskas",
    "redan_hanterad": "Utkastet är redan hanterat.",
    "sandfel": "Inte skickat",
}

#: Samma besked på engelska (granskningen av P2 2026-12-05, fynd 13).
_UTFALL_TEXT_EN = {
    "sent": "Sent.",
    "requeued": "Approved. The email goes out in turn from the queue, weekdays from 08:00.",
    "blocked": "Stopped by a send guard",
    "awaiting_review": "Not sent, needs review",
    "redan_hanterad": "The draft has already been handled.",
    "sandfel": "Not sent",
}


def _utkastet_finns_inte() -> HTTPException:
    """404 med kod och båda språken, i leadsvägarnas form (lib/crm/felkoder.ts:
    detaljpar). Förut en svensk sträng som ytan visade även på engelska."""
    return HTTPException(status_code=404, detail={
        "kod": "finns_inte", "code": "finns_inte",
        "message": "The draft does not exist.", "meddelande": "Utkastet finns inte.",
        "message_en": "The draft does not exist.",
    })


def _redan_hanterat(sv: str, en: str) -> HTTPException:
    """409 för ett utkast som inte längre väntar, med kod och båda språken
    (andra rättningsrundan av P2 2026-12-06: förut en svensk sträng)."""
    return HTTPException(status_code=409, detail={
        "kod": "redan_hanterad", "code": "redan_hanterad", "message": en, "message_en": en, "meddelande": sv,
    })


def _skal_en_for(skal: str | None, skal_en: str | None) -> str | None:
    """Skälet på engelska: spärrens eget, ett känt skäl ur `_KANDA_SKAL_EN`,
    annars None. Aldrig det svenska skälet i det engelska beskedet (andra
    rättningsrundan av P2 2026-12-06)."""
    if skal_en:
        return skal_en
    from ..leads.scheduler import SANDFEL_TILLFALLIGT, SANDFEL_TILLFALLIGT_EN

    return {SANDFEL_TILLFALLIGT: SANDFEL_TILLFALLIGT_EN}.get(skal or "")


def _besked(utfall: str, skal: str | None, skal_en: str | None, med_skal: tuple[str, ...]) -> tuple[str, str]:
    """Beskedet på svenska och engelska. Skälet på engelska när det finns
    (`_skal_en_for`); annars står det engelska beskedet utan skäl, och skälet
    syns på svenska i den svenska ytan. Ett svenskt skäl hamnar aldrig i det
    engelska beskedet (andra rättningsrundan av P2 2026-12-06)."""
    sv = _UTFALL_TEXT.get(utfall, utfall)
    en = _UTFALL_TEXT_EN.get(utfall, utfall)
    if skal and utfall in med_skal:
        sv = f"{sv}: {skal}"
        engelskt = _skal_en_for(skal, skal_en)
        en = f"{en}: {engelskt}" if engelskt else f"{en.rstrip('.')}."
    return sv, en


@router.post("/api/leads/queue/{item_id}/approve", dependencies=[Depends(testlage.sparr_utskick)])
async def approve_queue_item(
    request: Request, item_id: str, tenant: dict = Depends(require_tenant)
) -> dict:
    """Godkänn och skicka (2026-10-07): skickar just det här utkastet direkt,
    genom samma grindar som schemaläggaren — tidsgrinden (INV-TIME-001),
    språkgrinden och de sex sändspärrarna. Utanför sändfönstret står det
    kvar som godkänt och skickas när fönstret öppnar (run_godkand_sandare).
    Före 2026-10-07 satte knappen bara status 'queued', och eftersom ingen
    schemaläggare körde skickades ingenting."""
    from datetime import datetime, timezone

    from ..leads.scheduler import AVSANDARE_HALLER, skicka_godkant
    from ..leads.send_provider import get_send_provider

    godkannande = await skicka_godkant(
        request.app.state.storage, tenant["tenant_id"], item_id, get_send_provider(),
        now=datetime.now(timezone.utc),
    )
    utfall, skal = godkannande
    if utfall == "saknas":
        raise _utkastet_finns_inte()
    besked, besked_en = _besked(utfall, skal, _skal_en_ur(godkannande), ("blocked", "awaiting_review", "sandfel"))
    if skal and utfall == "requeued" and getattr(godkannande, "regel", None) in AVSANDARE_HALLER:
        # Godkänt men hållet av dagstaket, mejlvalet eller avsändaren: kunden ska
        # se varför det inte går nu (granskningen av P2 2026-12-05, fynd 11).
        besked = f"Godkänt, men inte skickat än: {skal}"
        engelskt = _skal_en_for(skal, _skal_en_ur(godkannande))
        besked_en = f"Approved, but not sent yet: {engelskt}" if engelskt else "Approved, but not sent yet."
    status = {"sent": "sent", "requeued": "queued", "sandfel": "queued"}.get(utfall, utfall)
    # `skal` för sig: listans massutskick grupperar stoppen per orsak. `krav`:
    # kravet bakom ett stopp som beror på kundens uppgifter, ur beslutet som
    # fattades i anropet (app/leads/beredskap.py). Felraden länkar dit.
    return {
        "id": item_id, "status": status, "utfall": utfall, "besked": besked, "besked_en": besked_en, "skal": skal,
        "skal_en": _skal_en_ur(godkannande), "krav": _krav_ur(godkannande),
    }


@router.post("/api/leads/queue/schemalagg")
async def schemalagg_utskick(
    request: Request, payload: SchemalaggRequest, tenant: dict = Depends(require_tenant)
) -> dict:
    """Ändrar utskickstiden för markerade godkända utkast, utan att röra
    standardtiden för resten (Anton 2026-10-10). Tidsgrinden och spärrarna
    gäller fortfarande vid utskicket: en tid utanför sändfönstret (vardagar
    08–16) går ut när fönstret öppnar. Tidigare än planerat: välj Skicka nu
    (samma väg som Godkänn och skicka)."""
    from ..leads.utkaststatus import nasta_sandtid

    tid = payload.tid if payload.tid.tzinfo else payload.tid.replace(tzinfo=timezone.utc)
    nu = datetime.now(timezone.utc)
    if tid <= nu or tid > nu + timedelta(days=60):
        raise HTTPException(status_code=422, detail="Välj en tid från nu och högst 60 dagar fram.")
    storage = request.app.state.storage
    tenant_id = tenant["tenant_id"]
    andrade = 0
    for item_id in dict.fromkeys(payload.ids):
        kraev_uuid(item_id, "utkastet")
        item = await storage.get_send_queue_item(tenant_id, item_id)
        if item and item.get("status") == "queued":
            andrade += await storage.reschedule_pending_sends(tenant_id, str(item["thread_id"]), until=tid)
    return {"andrade": andrade, "skickas_tidigast": nasta_sandtid(tid, now=nu)}


@router.post("/api/leads/queue/tillbaka-till-iris", status_code=202)
async def tillbaka_till_iris(
    request: Request, payload: TillbakaTillIrisRequest, tenant: dict = Depends(require_tenant)
) -> dict:
    """Markerade utkast ur sändlistan tillbaka till Iris (Anton 2026-10-10).
    Utkasten avbryts som vid Avvisa, och leadet står igen som nytt hos Iris.

    Ingen automatisk omskrivning (Anton 2026-10-12): vad som händer med
    leadet sedan, Skapa utkast, Skapa om eller inget alls, väljer
    användaren i Iris-listan. Den första versionen köade research och utkast
    för varje flyttat lead, och 100 leads skrevs om utan att någon bett om
    det. Inget tak på antalet: det som är markerat flyttas.
    Ett redan skickat eller stoppat utkast rörs inte."""
    storage = request.app.state.storage
    tenant_id = tenant["tenant_id"]
    prospekt: set[str] = set()
    for item_id in dict.fromkeys(payload.ids):
        kraev_uuid(item_id, "utkastet")
        item = await storage.get_send_queue_item(tenant_id, item_id)
        if not item or item.get("status") not in ("awaiting_review", "queued"):
            continue
        trad = await storage.get_outreach_thread(tenant_id, str(item["thread_id"])) or {}
        await storage.update_send_queue_status(
            tenant_id, item_id, status="cancelled", gate_checks={"rejected_by": "human", "via": "tillbaka till Iris"}
        )
        await storage.cancel_pending_sends(tenant_id, str(item["thread_id"]))
        if trad.get("prospect_id"):
            prospekt.add(str(trad["prospect_id"]))
    return {"count": len(prospekt), "jobs": []}


@router.post("/api/leads/queue/{item_id}/skicka-nu", dependencies=[Depends(testlage.sparr_utskick)])
async def skicka_nu(request: Request, item_id: str, tenant: dict = Depends(require_tenant)) -> dict:
    """Skicka nu ur kön (Anton 2026-10-10): det vanliga flödet går via kön och
    sändfönstret, men ur kön kan en människa välja att skicka direkt, även
    utanför vardagar 08–16. Språkgrinden, suppression, karens, volymtak och
    avsändaruppgifterna (regel 1) gäller som vanligt."""
    from ..leads.scheduler import skicka_godkant
    from ..leads.send_provider import get_send_provider

    kraev_uuid(item_id, "utkastet")
    godkannande = await skicka_godkant(
        request.app.state.storage, tenant["tenant_id"], item_id, get_send_provider(),
        now=datetime.now(timezone.utc), direkt=True,
    )
    utfall, skal = godkannande
    if utfall == "saknas":
        raise _utkastet_finns_inte()
    besked, besked_en = _besked(utfall, skal, _skal_en_ur(godkannande), ("blocked", "awaiting_review", "requeued", "sandfel"))
    status = {"sent": "sent", "requeued": "queued", "sandfel": "queued"}.get(utfall, utfall)
    return {
        "id": item_id, "status": status, "utfall": utfall, "besked": besked, "besked_en": besked_en, "skal": skal,
        "skal_en": _skal_en_ur(godkannande), "krav": _krav_ur(godkannande),
    }


@router.get("/api/leads/provmejl/mottagare")
async def provmejl_mottagare(request: Request, tenant: dict = Depends(require_tenant)) -> dict:
    """Kundens egna adresser som ett provmejl får gå till (app/leads/provmejl.py)."""
    from ..leads.provmejl import tillatna_mottagare

    return {"mottagare": await tillatna_mottagare(request.app.state.storage, tenant["tenant_id"])}


@router.post("/api/leads/provmejl", dependencies=[Depends(testlage.sparr)])
async def skicka_provmejl_endpoint(
    request: Request, payload: ProvmejlRequest, tenant: dict = Depends(require_tenant)
) -> dict:
    """Skickar ett utkast eller ett skickat leadsmejl till kunden själv, så
    som mottagaren ser det (signatur med logga, avsändare, svarsadress).
    Rör varken kön, leadet eller Skickat — se app/leads/provmejl.py."""
    from ..leads.provmejl import ProvmejlFel, skicka_provmejl
    from ..leads.send_provider import get_send_provider

    if payload.queue_item_id:
        kraev_uuid(payload.queue_item_id, "Utkastet")
    if payload.message_id:
        kraev_uuid(payload.message_id, "Mejlet")
    try:
        return await skicka_provmejl(
            request.app.state.storage,
            tenant["tenant_id"],
            get_send_provider(),
            till=payload.till,
            queue_item_id=payload.queue_item_id,
            message_id=payload.message_id,
        )
    except ProvmejlFel as fel:
        raise HTTPException(status_code=fel.status, detail=fel.text) from fel


@router.post("/api/leads/queue/{item_id}/reject")
async def reject_queue_item(
    request: Request, item_id: str, tenant: dict = Depends(require_tenant)
) -> dict:
    """Avbryter ett utkast. 'cancelled' fanns i check-villkoret sedan 010 men
    hade ingen kodväg som någonsin skrev det.

    Sedan 2026-10-08 kasseras även utkastets text (migration 107): förut stod
    det kvar som osänt, spärrade uppföljningar (has_pending_item) och kunde
    väljas som "väntande" text igen. Ett redan skickat eller stoppat utkast
    går inte att avvisa."""
    kraev_uuid(item_id, "Utkastet")
    storage = request.app.state.storage
    tenant_id = tenant["tenant_id"]
    item = await storage.get_send_queue_item(tenant_id, item_id)
    if item is None:
        raise _utkastet_finns_inte()
    if item.get("status") not in ("awaiting_review", "queued"):
        raise _redan_hanterat("Utkastet är redan hanterat.", "The draft has already been handled.")
    await storage.update_send_queue_status(
        tenant_id,
        item_id,
        status="cancelled",
        gate_checks={"rejected_by": "human", "via": "granskningskön"},
    )
    # Trådens övriga väntande poster och osända utkast följer med: en tråd har
    # ett nästa steg i taget, och det är det steget som avvisades.
    await storage.cancel_pending_sends(tenant_id, item["thread_id"])
    return {"id": item_id, "status": "cancelled"}


@router.patch("/api/leads/prospects/{prospect_id}")
async def patch_prospect(
    request: Request,
    prospect_id: str,
    payload: ProspectPatchRequest,
    tenant: dict = Depends(require_tenant),
) -> dict:
    """Exponerar storage.update_prospect, som funnits men varit onåbar över
    HTTP. Granskningskön behöver kunna skriva tillbaka en bedömning."""
    fields = payload.model_dump(exclude_none=True)
    if not fields:
        raise HTTPException(status_code=422, detail="Inga fält att uppdatera.")

    # Statusbyte härifrån är alltid en människas val (statusloggen, 086).
    if "status" in fields:
        fields["status_kalla"] = "manuell"
    updated = await request.app.state.storage.update_prospect(
        tenant["tenant_id"], prospect_id, **fields
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Prospektet finns inte.")
    if "status" in fields:
        asyncio.create_task(
            omfang.bakgrund(crm_synk.synka_prospekt(
                request.app.state.storage,
                tenant["tenant_id"],
                updated,
                handelse="status",
                text=fields["status"],
            ))
        )
    return {"prospect": await _utan_dold_bedomning(request, tenant, updated)}


class AnsvarigRequest(BaseModel):
    """Leadets ansvariga användare (auth.users.id), eller null för ingen."""

    model_config = {"extra": "forbid"}

    ansvarig_anvandare: str | None = None


@router.put("/api/leads/prospects/{prospect_id}/ansvarig")
async def satt_ansvarig(
    request: Request,
    prospect_id: str,
    payload: AnsvarigRequest,
    tenant: dict = Depends(require_skrivande_tenant),
) -> dict:
    """Byter leadets ansvariga (planen P11). Handlingen `ansvarig` (ägare och
    admin) prövas i `require_tenant` genom roller.SKRIVHANDLINGAR. Demonyckeln
    och kundbesöket nekas av `require_skrivande_tenant`. Användaren ska vara
    medlem i kundens arbetsyta (granskningen S11): annars 422 `inte_medlem`,
    och leadet står orört."""
    kraev_uuid(prospect_id, "Prospektet")
    anvandare = None
    if payload.ansvarig_anvandare:
        anvandare = omfang.som_uuid(payload.ansvarig_anvandare)
        if anvandare is None:
            raise HTTPException(
                status_code=422,
                detail={"code": "ogiltig_anvandare", "message": "The user id is not valid.",
                        "meddelande": "Användarens id är inte giltigt."},
            )
        if not await request.app.state.storage.ar_medlem(tenant["tenant_id"], anvandare):
            raise HTTPException(
                status_code=422,
                detail={"code": "inte_medlem", "message": "The user is not a member of the workspace.",
                        "meddelande": "Användaren är inte medlem i arbetsytan."},
            )
    updated = await request.app.state.storage.satt_ansvarig(tenant["tenant_id"], prospect_id, anvandare)
    if not updated:
        raise HTTPException(
            status_code=404,
            detail={"code": "finns_inte", "message": "Not found.", "meddelande": "Finns inte."},
        )
    return {"prospect": await _utan_dold_bedomning(request, tenant, updated)}


async def _registrera_webb(storage, tenant_id: str, prospect_id: str, website: str) -> None:
    if not webbplats_ar_bolagets(website):
        return
    try:
        await storage.create_prospect_source(
            tenant_id,
            prospect_id=prospect_id,
            source_url=website,
            source_type="company_website",
            lawful_basis=LAGLIG_GRUND_EGEN_WEBB,
        )
    except Exception:  # noqa: BLE001 — dublett eller grind får inte fälla körningen
        logger.exception("Kunde inte registrera källa för %s", prospect_id)


async def _korningens_profil(storage, tenant_id: str, overrides: dict | None) -> tuple[dict, dict]:
    """Iris-profilen och den effektiva ICP:n för EN körning.

    Profilen (app/leads/profil.py) är kundens instruktionsfil: onboarding +
    affärskontext + fritext, tolkad en gång. Filtrera-panelens värden läggs
    ovanpå för just den här körningen — det sparade rörs aldrig."""
    settings = await storage.get_agent_settings(tenant_id, agent_type="leads")
    profil = await sakerstall_profil(storage, tenant_id)
    icp = normalize_icp(_med_overrides(settings.get("icp"), overrides) or {})
    korningens = {
        **slå_ihop(profil, icp),
        "version": profil.get("version"),
        # Läses av jev.triage: False = Jev bedömer men väljer aldrig bort.
        "jev_bortval": automation.normalisera(settings.get("automation"))["jev_bortval"],
    }
    return korningens, som_icp(korningens, icp)


async def _skapa_prospekt_ur_kandidat(
    storage, tenant_id: str, bolag: dict, origin: str, *, ansvarig: str | None = None
) -> dict:
    from ..leads.discovery import ar_arbetsmejl
    from ..leads import webbpool
    from ..leads.webbpool import lan_for

    if bolag.get("kalla") == "gemini":
        # En sökträff bär modellens PÅSTÅENDEN om kontakt, ort och storlek.
        # Provkörningen 2026-10-05: en gissad info@-adress på en påhittad
        # domän räknades som kontaktväg och gav ett utkast, och gissad ort och
        # storlek gav poäng 100. Researchen hämtar kontakten ur bolagets egna
        # sidor (leads_agent._uppgradera_kontakt) och orten ur källmaterialet.
        bolag = {
            k: v for k, v in bolag.items()
            if k not in ("contact_name", "contact_email", "contact_role", "contact_level",
                         "contact_form_url", "ort", "postnr", "anstallda")
        }
    elif (
        bolag.get("contact_email")
        and bolag.get("kontakt_kalla") not in ("webbplats", "register")
        and not ar_arbetsmejl(bolag["contact_email"], webb=bolag.get("website"))
    ):
        # Regel 13 (Anton 2026-10-07) släpper igenom en adress utanför
        # bolagets domän för Iris egna prospekt (discovery.mottagare), men
        # bara en som kontaktsökningen hittat på bolagets sajt eller i
        # registret. En annons- eller nyhetsträffs adress (en rekryterare,
        # en byrå) stannar här.
        bolag = {**bolag, "contact_email": None}
    prospect = await storage.create_prospect(
        tenant_id,
        ansvarig_anvandare=ansvarig,
        company_name=bolag["company_name"],
        # `contact_name` glömdes tidigare helt här — hitta_bolag()
        # kunde hitta en namngiven person men prospektraden fick
        # ändå bara e-postadressen, aldrig namnet.
        contact_name=bolag.get("contact_name"),
        contact_email=bolag.get("contact_email"),
        origin=origin,
        profil={
            k: bolag[k]
            for k in (
                "orgnr",
                "website",
                "ort",
                "postnr",
                "anstallda",
                # Fallback-trappans nivå (migration 058) — se
                # app/leads/discovery.py:KONTAKTNIVAER.
                "contact_role",
                "contact_level",
                "contact_form_url",
                # Registerkällan (merinfo, migration 081).
                "contact_phone",
                "sni",
                "omsattning",
            )
            if bolag.get(k) is not None
        } | ({"lan": lan} if (lan := lan_for(bolag)) else {}),
    )
    if prospect.get("fanns_redan"):
        # Bolaget finns redan (dubblettgrinden i create_prospect): det
        # befintliga prospektet rörs inte.
        return prospect
    if bolag.get("jev_triage"):
        await storage.spara_bedomning(
            tenant_id, prospect["id"], bedomning={"jev": {"triage": bolag["jev_triage"]}}
        )
    if isinstance(bolag.get("kontaktspar"), dict):
        # Efterkontrollens spår (P8, migration 190) följer bolaget till
        # prospektet. Ett fel här får inte fälla körningen.
        try:
            await storage.spara_kontaktspar(tenant_id, prospect_id=prospect["id"], spar=bolag["kontaktspar"])
        except Exception:  # noqa: BLE001
            logger.exception("Kontaktspåret kunde inte sparas för %s", prospect["id"])
    if isinstance(bolag.get("webbrevision"), dict) and await webbpool.far_se(storage, tenant_id):
        # Bara hos en kund som får se bedömningen (CLAUDE.md 2026-10-08).
        # Sidbedömningen från en webbpoollista (plan 2026-10-08) följer med,
        # så att researchen använder samma kritik i stället för att betala igen.
        await storage.spara_bedomning(tenant_id, prospect["id"], bedomning={"webbrevision": bolag["webbrevision"]})
    if bolag.get("website"):
        await _registrera_webb(storage, tenant_id, prospect["id"], bolag["website"])
    # Registersidan (merinfo) är det enda källmaterialet för ett bolag utan
    # webbplats. Utan den här raden fick researchen inget att läsa och skrev
    # "ingen information kunde hittas" i lägesbeskrivningen (provkörningen på
    # Alunix 2026-10-04: fem av fem leads).
    if bolag.get("source_name") in ("merinfo", "allabolag") and bolag.get("source_url"):
        try:
            await storage.create_prospect_source(
                tenant_id,
                prospect_id=prospect["id"],
                source_url=bolag["source_url"],
                source_type="business_register",
                lawful_basis=_LAGLIG_GRUND_LISTKALLA,
            )
        except Exception:  # noqa: BLE001 — proveniens får inte fälla körningen
            logger.exception("Kunde inte registrera registerkällan för %s", prospect["id"])
    return prospect


async def _samla_korningens_prospekt(
    storage,
    tenant: dict,
    payload: LeadsBatchRequest,
    insyn: omfang.Omfang | None = None,
) -> tuple[list[dict], int]:
    """Prospekten DEN HÄR körningen ska researcha — inte registret i stort,
    och hur många egna namn som lämnades för att de redan är ett lead utanför
    startarens insyn.

    Egna namn är opt-in. Resten hittas mot ICP:t. Gamla rader (E2E-fixturer,
    förra testet) blandas inte in.

    `insyn` är startarens omfång ur körningens post (`omfang.till_post`).
    Körningen går utan begärans filter (dubblettskyddet ser hela kunden), så
    ett eget namn som redan är ett lead utanför insynen prövas här: det tas
    inte med, rörs inte och nämns inte, bara räknas (andra granskningen av
    P11, punkt 8).
    """
    tenant_id = tenant["tenant_id"]
    origin_namn = "test" if payload.is_test else "manual"
    # 'iris' (migration 086): skiljer Iris egna fynd från en CSV-import, så
    # automationsreglerna per typ träffar rätt (app/leads/automation.py).
    origin_fynd = "test" if payload.is_test else "iris"
    overrides = (
        payload.overrides.model_dump(exclude_none=True)
        if payload.overrides and payload.overrides.har_nagot()
        else None
    )
    settings = await storage.get_agent_settings(tenant_id, agent_type="leads")
    icp = normalize_icp(_med_overrides(settings.get("icp"), overrides) or {})

    namn = [n.strip() for n in payload.company_names if n and n.strip()]
    skapade: list[dict] = []
    utanfor_insyn = 0
    geo = (icp.get("geography") or [None])[0]

    for bolagsnamn in namn[: payload.limit]:
        prospect = await storage.create_prospect(
            tenant_id,
            company_name=bolagsnamn,
            origin=origin_namn,
        )
        if prospect.get("fanns_redan") and not omfang.syns_prospekt_for(prospect, insyn):
            utanfor_insyn += 1
            continue
        webb = await sla_upp_webbplats(bolagsnamn, geografi=geo)
        # Uppslaget är modellens svar. Bär sajten inte bolagets namn hör den
        # till någon annan, och researchen hade då läst fel bolags sidor.
        if webb and existens.styrk(
            {"company_name": bolagsnamn, "website": webb, "kalla": "gemini"}, await mat_webbplats(webb)
        ):
            logger.info("Uppslagen webbplats för %s gick inte att styrka och används inte.", bolagsnamn)
            webb = None
        if webb:
            uppdaterad = await storage.update_prospect(
                tenant_id, prospect["id"], website=webb
            )
            if uppdaterad:
                prospect = uppdaterad
            await _registrera_webb(storage, tenant_id, prospect["id"], webb)
        skapade.append(prospect)

    # Ett namn utanför insynen räknas som taget: körningen fyller inte på med
    # en sökning i dess ställe, som den inte gjorde när bolaget togs med.
    saknas = payload.limit - len(skapade) - utanfor_insyn
    if saknas > 0 and tenant_id == DEFAULT_TENANT_ID:
        # /demo: exempelbolag som redan laddats. Inte en sökväg för riktiga konton.
        befintliga = await storage.list_prospects(tenant_id, limit=payload.limit * 2)
        exempel = [p for p in befintliga if p.get("origin") == "example"][:saknas]
        skapade.extend(exempel)
        saknas = payload.limit - len(skapade) - utanfor_insyn

    if saknas > 0:
        # Profilen ersätter kravet på en ifylld målgrupp (Alunix 2026-09-29:
        # körningen vägrade starta utan stad). Den finns alltid efter
        # onboarding; kompileras vid behov.
        profil, sok_icp = await _korningens_profil(storage, tenant_id, overrides)
        try:
            # Prospekt, listrader och CRM-kunder (app/leads/upptagna.py): Iris
            # hämtar aldrig ett bolag som redan ligger i en lista.
            uteslut_namn = {p["company_name"] for p in skapade} | await upptagna.hamta(storage, tenant_id, kanal="mejl")
            async with samla_anrop(storage, tenant_id, is_test=bool(payload.is_test), input_text="bolagssökning"):
                fynd = await hitta_bolag(sok_icp, saknas, uteslut_namn=uteslut_namn, profil=profil)
        except DiscoveryError as fel:
            if not skapade:
                raise HTTPException(status_code=503, detail=_FEL_SOKNING) from fel
            fynd = []
        from ..leads.forfilter import forfiltrera

        for bolag in fynd:
            if forfiltrera(profil, bolag, exclude_domains=sok_icp.get("exclude_domains")):
                continue
            # Sista kontrollen före skrivningen, se _fyll_pa.
            if upptagna.upptagen_rad(await upptagna.hamta(storage, tenant_id, kanal="mejl"), bolag):
                continue
            skapade.append(await _skapa_prospekt_ur_kandidat(storage, tenant_id, bolag, origin_fynd))

    if not skapade and not utanfor_insyn:
        raise HTTPException(status_code=422, detail=_FEL_INGA_TRAFFAR)
    return skapade, utanfor_insyn


async def _validera_batch_kan_starta(storage, tenant: dict, payload: LeadsBatchRequest) -> None:
    """Snabba avvisningar — inget LLM. Det som tar tid hör hemma i jobbet.

    Sedan 2026-09-30 stoppar INTE en tom målgrupp (Alunix: "den ska inte
    kunna stoppas på det sättet"). Iris-profilen tolkas ur affärskontexten,
    så det enda som stoppar är att Iris inte vet vad kunden säljer alls."""
    namn = [n.strip() for n in payload.company_names if n and n.strip()]
    if namn:
        return
    if tenant["tenant_id"] == DEFAULT_TENANT_ID:
        befintliga = await storage.list_prospects(tenant["tenant_id"], limit=payload.limit * 2)
        if any(p.get("origin") == "example" for p in befintliga):
            return
    if await las_kundtext(storage, tenant["tenant_id"]):
        return
    settings = await storage.get_agent_settings(tenant["tenant_id"], agent_type="leads")
    overrides = (
        payload.overrides.model_dump(exclude_none=True)
        if payload.overrides and payload.overrides.har_nagot()
        else None
    )
    if not icp_ar_tomt(normalize_icp(_med_overrides(settings.get("icp"), overrides) or {})):
        return
    raise HTTPException(status_code=422, detail=_FEL_INGEN_MALGRUPP)


def _payload_till_request(payload: dict) -> LeadsBatchRequest:
    ov = payload.get("overrides")
    return LeadsBatchRequest(
        scope=payload.get("scope") or "research",
        limit=int(payload.get("limit") or 10),
        is_test=bool(payload.get("is_test")),
        company_names=list(payload.get("company_names") or []),
        overrides=LeadsRunOverrides(**ov) if ov else None,
        struktur=upplagg_modul.onskat(payload.get("struktur")),
        produkt_id=payload.get("produkt_id"),
    )


async def _forra_strukturen(storage, tenant_id: str, prospect_id: Any) -> str | None:
    """Skapa om utkast utan val: ett B-mejl skrivs om som B. Allt annat är
    None, som lämnar valet till `upplagg.for_trad`: trådens tidigare upplägg,
    produktens test eller produktens standard (planen P6)."""
    if not prospect_id:
        return None
    return "b" if await utkaststruktur.tidigare(storage, tenant_id, str(prospect_id)) == "b" else None


async def _lagg_prospektjobb(
    app_state,
    tenant: dict,
    prospects: list[dict],
    *,
    scope: str,
    overrides: dict | None,
    is_test: bool,
    limit: int,
    batch_id: str | None = None,
    #: "a"/"b" eller ett uppläggs id; None = leadets förra utkasts upplägg
    #: (Skapa om utkast), annars produktens.
    struktur: str | None = None,
    #: Produkten körningen beställts för (planen P6): sätts på leadet, så att
    #: researchen och utkastet håller sig till den.
    produkt_id: str | None = None,
    #: Se ProcessaOmRequest.behall_autopilot; gäller bara uppföljningar.
    behall_autopilot: bool = False,
) -> list[dict]:
    """En research-rad per prospekt. Sökningen är redan klar här.

    Jobben skapas som "queued", inte "processing": med leads_workers=1 står
    de sekventiellt i kö, och 300-sekundersklockan (app/jobs/store.py) ska
    inte börja ticka förrän arbetet faktiskt börjar (INV-JOB-002). Liggaren
    (leads_job_ledger) får sin queued-rad HÄR — den är vaktens sanning vid
    ett återtag, oavsett vad Redis-posten hunnit flippa till.
    """
    leadsstrom = getattr(app_state, "leadsstrom", None)
    jobs: list[dict] = []
    for prospect in prospects[:limit]:
        job_id = await app_state.jobs.create(tenant_id=tenant["tenant_id"], status="queued")
        await app_state.storage.set_leads_job_status(
            tenant["tenant_id"],
            job_id=job_id,
            status="queued",
            scope=scope,
            prospect_id=prospect["id"],
        )
        if produkt_id:
            try:
                await app_state.storage.satt_prospekt_produkt(tenant["tenant_id"], str(prospect["id"]), produkt_id)
            except Exception:  # noqa: BLE001 - jobbet ska köas också när märkningen faller
                logger.exception("Kunde inte sätta produkten på prospekt %s", prospect["id"])
        if leadsstrom is not None:
            await leadsstrom.enqueue(
                {
                    "job_id": job_id,
                    "tenant_id": tenant["tenant_id"],
                    "tenant_name": tenant["tenant_name"],
                    "prospect_id": prospect["id"],
                    "scope": scope,
                    "overrides": overrides,
                    "is_test": is_test,
                    "batch_id": batch_id,
                    "struktur": struktur,
                    "behall_autopilot": behall_autopilot,
                }
            )
        else:
            asyncio.create_task(
                omfang.bakgrund(_run_batch_prospect(
                    app_state,
                    job_id,
                    tenant,
                    prospect_id=prospect["id"],
                    scope=scope,
                    overrides=overrides,
                    is_test=is_test,
                    batch_id=batch_id,
                    struktur=struktur,
                    behall_autopilot=behall_autopilot,
                ))
            )
        jobs.append({"job_id": job_id, "prospect_id": prospect["id"]})
    return jobs


#: Ett lås per körning (Sebbes krav 2026-10-06: flera användare på samma
#: konto kör agenter samtidigt, och leads_workers > 1 låter två barn i SAMMA
#: körning rapportera parallellt). Motorns tillstånd uppdateras med
#: läs-ändra-skriv (_las_korning → mutera → _spara_korning), och utan låset
#: skriver den sist sparande över den andras rapport: `pagaende` når aldrig
#: noll och körningen står i 'processing' för evigt (INV-JOB-003-slutet).
#: Låsen är per PROCESS — workers är asyncio-tasks i samma process
#: (app/main.py) — och rensas aldrig per körning: ett Lock per körning under
#: processens livstid är några hundra byte, och en rensning som poppar ett
#: lås någon fortfarande väntar på hade släppt in två skrivare igen. Yttre
#: nyckeln är event-loopen (weakref: en död testloop städar sina lås själv) —
#: ett asyncio.Lock är bundet till sin loop, och i driften finns bara en.
#: Fler REPLIKER av api-processen kräver ett Redis-lås i stället — höj inte
#: replikantalet utan att bygga det.
_KORNINGSLAS: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, dict[str, asyncio.Lock]]" = (
    weakref.WeakKeyDictionary()
)


def _korningslas(batch_id: str) -> asyncio.Lock:
    # setdefault är atomärt nog här: ingen await mellan uppslag och insättning.
    tabell = _KORNINGSLAS.setdefault(asyncio.get_running_loop(), {})
    return tabell.setdefault(batch_id, asyncio.Lock())


async def _spara_korning(app_state, tenant_id: str, batch_id: str, k: dict) -> None:
    """Liggaren får motorns tillstånd efter varje steg (migration 080,
    INV-JOB-003). Redis-posten är snabbvägen; den här raden är det kunden
    kan återvända till efter en omladdning, en timme eller en deploy.
    Batchraden står i 'processing' tills motorn säger `klar`."""
    await app_state.storage.set_leads_job_status(
        tenant_id,
        job_id=batch_id,
        status="completed" if k.get("klar") else "processing",
        scope="batch",
        korning=k,
        is_test=bool(k.get("is_test")),
        # En körning som sparar sitt tillstånd lever: ett gammalt felbesked
        # (en uppgiven körningspost efter deployer) rensas. Tom sträng, inte
        # None: kolumnen skrivs med coalesce och None rör den inte.
        error="",
    )


async def _las_korning(app_state, tenant_id: str, batch_id: str) -> tuple[dict, dict | None]:
    """Körningens tillstånd: Redis-posten först (snabbvägen), annars liggaren
    (INV-JOB-003). Efter en deploy eller TTL är Redis tom medan raden i
    Postgres står i 'processing' med tillståndet; utan den här reservvägen
    låg en sådan körning kvar där för evigt."""
    post = await app_state.jobs.get(batch_id) or {}
    resultat = dict(post.get("result") or {})
    k = resultat.get("korning")
    if not k:
        rad = await app_state.storage.get_leads_korning(tenant_id, batch_id)
        k = (rad or {}).get("korning")
        if k:
            resultat.update(korning=k, jobs=k.get("jobs") or [], count=len(k.get("jobs") or []))
    return resultat, k


async def _andra_korningars_bolag(storage, tenant_id: str, batch_id: str) -> set[str]:
    """Bolag som kundens ANDRA pågående körningar redan håller: kandidater i
    poolen, prövade i tratten och listspårets rader (Anton 2026-10-10: två
    större körningar parallellt, den ena stannade efter fem rundor).

    upptagna.hamta ser bara det som sparats (prospekt, listrader). Två
    körningar som sökte samtidigt fick därför samma cachade registersidor och
    samma åtta bolag; den som köade sist kastade hela rundan som "Finns redan"
    men förbrukade ändå en av sina rundor. Nycklar som upptagna.nyckel."""
    ut: set[str] = set()
    try:
        # Bara bolagens namn och org.nr ur de ANDRA pågående körningarna, inte
        # deras arbetsminne: en vilande körning (regel 23) bär varje prövat bolag
        # och lästes förut i sin helhet i varje runda. Ingen cache mellan rundor:
        # en aktiv körning som tar ett bolag nu ska synas i nästa läsning.
        rader = await storage.list_andra_korningars_bolag(tenant_id, utom=batch_id, limit=20)
    except Exception:  # noqa: BLE001 — utan läsningen gäller bara det sparade
        logger.exception("Kunde inte läsa de andra körningarna för %s.", tenant_id)
        return ut
    for rad in rader:
        if rad.get("job_id") == batch_id:
            continue
        ut |= upptagna.bolagsnycklar(rad.get("kandidater") or [])
        if rad.get("vilande"):
            # En vilande körning (påfyllnaden, 2026-11-24) söker inte: dess
            # tratt och listspår håller inga bolag åt den (lagringen skickar
            # dem inte heller).
            continue
        ut |= upptagna.bolagsnycklar(rad.get("listspar") or [])
        ut |= upptagna.nycklar(str(n or "") for n in rad.get("tratt") or [])
    return ut


#: Så länge ett bortval ur en avslutad körning står sig. Därefter blandas
#: bolaget in igen och prövas mot ny information (Anton 2026-10-15: bortvalda
#: "ska sorteras bort … och periodiskt blandas in i listorna och försöka
#: processas efter ny information").
BORTVAL_DAGAR = 30


def _bortval_som_star_sig(post: dict) -> bool:
    """Ett bortval som gäller bolaget, inte den här körningens filter: Jev,
    existensgrinden, researchen och förfiltrets storlek/bransch. "Utanför
    målområdet" gällde bara den körningens geografi (en Göteborgskörning
    fällde Mölndalsbolag som en Göteborg + Mölndal-körning ska pröva)."""
    steg = str(post.get("steg") or "")
    if steg in ("jev", "existens", "research"):
        return True
    return steg == "förfilter" and not str(post.get("skal") or "").startswith("Utanför målområdet")


async def _nyligen_bortvalda(storage, tenant_id: str, batch_id: str) -> set[str]:
    """Bolag som en AVSLUTAD körning hos kunden valt bort de senaste
    BORTVAL_DAGAR dagarna. Förut prövade varje ny körning samma bolag igen
    (samma Jev-fråga, samma sidor) eftersom bara pågående körningar och
    sparade prospekt räknades som upptagna. Nycklar som upptagna.nyckel."""
    ut: set[str] = set()
    try:
        rader = await storage.list_leads_korningar(tenant_id, limit=100)
    except Exception:  # noqa: BLE001 — utan läsningen prövas de bara igen
        logger.exception("Kunde inte läsa tidigare körningars bortval för %s.", tenant_id)
        return ut
    grans = datetime.now(timezone.utc) - timedelta(days=BORTVAL_DAGAR)
    for rad in rader:
        k = rad.get("korning") or {}
        skapad = rad.get("created_at")
        if isinstance(skapad, str):
            try:
                skapad = datetime.fromisoformat(skapad.replace("Z", "+00:00"))
            except ValueError:
                skapad = None
        if rad.get("job_id") == batch_id or not k.get("klar") or (isinstance(skapad, datetime) and skapad < grans):
            continue
        ut |= upptagna.nycklar(str(t.get("namn") or "") for t in k.get("tratt") or [] if _bortval_som_star_sig(t))
    return ut


async def _markera_korning_fallen(app_state, tenant_id: str, batch_id: str, fel: BaseException) -> None:
    """En motor som kastar lämnar annars raden i 'processing' utan felorsak:
    exakt det spårlösa slutet 080 finns för att ta bort. Kastar aldrig."""
    try:
        await app_state.storage.set_leads_job_status(
            tenant_id, job_id=batch_id, status="failed", scope="batch", error=_jobbfeltext(fel)
        )
    except Exception:  # noqa: BLE001
        logger.exception("Kunde inte skriva felorsaken för körning %s", batch_id)


async def _ateruppta_korning(app_state, payload: dict) -> bool:
    """Återtag av ett batchjobb vars liggarrad står i 'processing' med
    tillstånd (deploy eller krasch mitt i motorn): fortsätt där liggaren
    står i stället för att söka om från början med dubbel researchkostnad.
    False = inget att återuppta, kör vägen som vanligt."""
    tenant = {"tenant_id": payload["tenant_id"], "tenant_name": payload.get("tenant_name")}
    try:
        rad = await app_state.storage.get_leads_korning(tenant["tenant_id"], payload["job_id"])
    except Exception:  # noqa: BLE001 — en trasig liggarläsning får inte stoppa kön
        logger.exception("Kunde inte läsa körningen %s för återupptagning.", payload["job_id"])
        return False
    k = (rad or {}).get("korning")
    if not k or k.get("klar"):
        return False
    try:
        await _fyll_pa(app_state, tenant, payload["job_id"])
    except Exception as fel:  # noqa: BLE001
        logger.exception("Återupptagningen av körning %s föll", payload["job_id"])
        await _markera_korning_fallen(app_state, tenant["tenant_id"], payload["job_id"], fel)
    return True


async def _styrning(app_state, tenant_id: str, batch_id: str) -> str | None:
    """'paus' | 'avbruten' | None, ur liggaren (inte Redis-posten, som bär
    motorns egen kopia av tillståndet och kan vara äldre än kundens knapptryck)."""
    return await app_state.storage.get_korning_styrning(tenant_id, batch_id)


_STYRNING = {"pausa": "paus", "aterupta": None, "avbryt": "avbruten"}
AVBRUTEN_KORNING = "Körningen avbröts innan researchen startade."

#: Slutets fält som nollas när en körning fortsätter (styr_korning "fortsatt").
#: "rundor", "rundor_tak" och "sokfel" sedan 2026-11-24: en körning som
#: stannade på max_rundor stannade annars igen direkt efter Fortsätt.
_SLUTFALT = ("slut_orsak", "flaskhals", "sammanfattning", "stopp", "tomma_rundor",
             "dubblettrundor", "rundor", "rundor_tak", "sokfel",
             "listspar_sparad", "listspar_lista", "listspar_ringlista", "fordelning")


def _kan_fortsatta(rad: dict) -> bool:
    """En avslutad Iris-körning som levererade under det beställda och inte
    avbröts av kunden. Sebbes regel 2026-11-08: beställt antal ska levereras."""
    k = rad.get("korning") or {}
    return (
        rad.get("scope") == "batch"
        and rad.get("status") in ("completed", "failed")
        and bool(k.get("mal"))
        and int(k.get("levererade") or 0) < int(k["mal"])
        and k.get("slut_orsak") != "avbruten"
        and k.get("kalla") != "lista"
    )


@router.post("/api/leads/korningar/{job_id}/{atgard}")
async def styr_korning(
    request: Request,
    job_id: str,
    atgard: Literal["pausa", "aterupta", "avbryt", "fortsatt"],
    tenant: dict = Depends(require_tenant),
) -> dict:
    """Pausar, återupptar eller avbryter en pågående Iris-körning — eller
    fortsätter en avslutad som levererade under målet ("fortsatt").

    Fortsätt (Sebbe 2026-11-08: "om man söker 200 ska 200 hittas"):
    körningen öppnas igen med allt den redan gjort (tratt, prövade bolag,
    levererade) och motorn fyller på till målet. Ingen budgetdörr här:
    beställningen är redan tagen. 409 när körningen nådde målet, avbröts
    eller fortfarande pågår.

    Paus: inga nya prospekt köas; de som redan forskas blir klara och räknas
    in. Avbryt: dessutom hoppar köade men ej startade prospekt över sin
    research (ingen kostnad), och körningen avslutas med slutorsak
    'avbruten' när det sista barnet rapporterat. 409 när körningen inte är
    en pågående Iris-körning (klar, föll, eller ett listjobb)."""
    storage = request.app.state.storage
    tenant_id = tenant["tenant_id"]
    if atgard == "fortsatt":
        return await _fortsatt_korning(request.app.state, tenant, job_id)
    if await storage.get_leads_korning(tenant_id, job_id) is None:
        raise HTTPException(status_code=404, detail="Körningen finns inte.")
    if not await storage.set_korning_styrning(tenant_id, job_id, _STYRNING[atgard]):
        raise HTTPException(status_code=409, detail="Körningen pågår inte och kan inte styras.")
    if atgard != "pausa":
        # Väck motorn: återupptagningsvägen fyller på igen, eller avslutar
        # direkt när inget barn är kvar i flykten.
        post = {"kind": "batch", "job_id": job_id, "tenant_id": tenant_id,
                "tenant_name": tenant["tenant_name"]}
        leadsstrom = getattr(request.app.state, "leadsstrom", None)
        if leadsstrom is not None:
            await leadsstrom.enqueue(post)
        else:
            asyncio.create_task(omfang.bakgrund(_ateruppta_korning(request.app.state, post)))
    return {"job_id": job_id, "styrning": _STYRNING[atgard]}


async def _fortsatt_korning(app_state, tenant: dict, job_id: str) -> dict:
    """Öppnar en avslutad körning under målet igen och väcker motorn."""
    tenant_id = tenant["tenant_id"]
    async with _korningslas(job_id):
        rad = await app_state.storage.get_leads_korning(tenant_id, job_id)
        if rad is None:
            raise HTTPException(status_code=404, detail="Körningen finns inte.")
        if not _kan_fortsatta(rad):
            raise HTTPException(
                status_code=409,
                detail="Körningen kan inte fortsätta: den pågår, nådde målet eller avbröts.",
            )
        k = dict(rad["korning"])
        for falt in _SLUTFALT:
            k.pop(falt, None)
        # Samma form som en ny körning (korning.ny_korning).
        k.update(slut_orsak=None, flaskhals=None, rundor=0)
        k["klar"] = False
        k["pagaende"] = 0
        k["styrning"] = None
        k["fortsatt"] = int(k.get("fortsatt") or 0) + 1
        # Taket följer målet: en körning som stannade på taket får nya
        # TAK_FAKTOR per lead som återstår, annars stannar den direkt igen.
        if int(k.get("undersokta") or 0) >= int(k.get("tak") or 0):
            k["tak"] = int(k.get("undersokta") or 0) + (
                (int(k["mal"]) - int(k.get("levererade") or 0)) * iris_korning.TAK_FAKTOR
            )
        await app_state.storage.set_leads_job_status(
            tenant_id, job_id=job_id, status="processing", scope="batch", korning=k
        )
        post = await app_state.jobs.get(job_id) or {}
        resultat = dict(post.get("result") or {})
        resultat.update(korning=k, jobs=k.get("jobs") or [], count=len(k.get("jobs") or []))
        await app_state.jobs.complete(job_id, resultat)
    post = {"kind": "batch", "job_id": job_id, "tenant_id": tenant_id,
            "tenant_name": tenant.get("tenant_name")}
    leadsstrom = getattr(app_state, "leadsstrom", None)
    if leadsstrom is not None:
        await leadsstrom.enqueue(post)
    else:
        asyncio.create_task(omfang.bakgrund(_ateruppta_korning(app_state, post)))
    logger.info("Körning %s fortsätter mot %s (levererade %s).", job_id, k["mal"], k.get("levererade"))
    return {"job_id": job_id, "fortsatt": True, "mal": k["mal"], "levererade": k.get("levererade")}


async def _fyll_pa(app_state, tenant: dict, batch_id: str) -> None:
    """Köar research tills körningen har N leverbara leads (INV-LEADS-N-001).

    Läser körningens tillstånd ur batchjobbets resultat, köar så många
    kandidater som behövs, kör en ny sökrunda i nästa geo-ring när poolen är
    tom, och avslutar ärligt när målet är nått eller det inte går längre.
    Se app/leads/korning.py.

    Köandet håller körningens lås: en väckning som kommer medan en annan
    worker redan fyller på ska läsa det tillstånd den påfyllningen skrev, inte
    en kopia från före den — annars köas samma kandidat två gånger.

    SÖKRUNDAN körs UTANFÖR låset (2026-10-09). Förut höll den låset i 3–5
    minuter, och varje bolag som blev klart under tiden fastnade när det
    skulle rapportera: dess worker stod still, inga nya jobb togs, och en
    körning på 40 tog en kvart oavsett antalet workers. Nu märks körningen
    "söker" under låset, rundan körs mot en egen kopia, och fynden slås in
    under låset igen. En väckning medan någon annan söker köar bara det som
    finns och går vidare."""
    for _varv in range(16):
        async with _korningslas(batch_id):
            uppdrag = await _fyll_pa_last(app_state, tenant, batch_id)
        if uppdrag is None:
            return
        rond = await _kor_sokrunda(app_state, tenant, batch_id, uppdrag)
        async with _korningslas(batch_id):
            await _sla_in_sokrunda(app_state, tenant, batch_id, rond)


#: En sökrunda som inte slagits in efter så här lång tid räknas som död
#: (processen startades om mitt i den): nästa väckning får söka igen.
SOKRUNDA_MAX_S = 15 * 60


def _soker(k: dict) -> bool:
    """Kör en annan worker körningens sökrunda just nu?

    Märket bär processen som söker. api-tjänsten kör EN process (fler
    repliker kräver ett Redis-lås, se _korningslas), så ett märke från en
    annan process är en rest från en process som dött mitt i rundan, och
    gäller inte: annars stod körningen still tills märket löpt ut."""
    from ..jobs.stream import consumer_name

    sedan = k.get("soker_sedan")
    if not sedan:
        return False
    if k.get("soker_process") and k["soker_process"] != consumer_name():
        return False
    try:
        start = datetime.fromisoformat(str(sedan))
    except ValueError:
        return False
    return (datetime.now(timezone.utc) - start).total_seconds() < SOKRUNDA_MAX_S


async def _kor_sokrunda(app_state, tenant: dict, batch_id: str, u: dict) -> dict:
    """En sökrunda UTAN körningens lås, mot en egen kopia av det rundan rör.
    Kastar aldrig: ett fel blir `fel` i svaret och slås in som vilket utfall
    som helst."""
    storage = app_state.storage
    tmp: dict = {
        "mal": u["mal"], "levererade": u["levererade"], "rundor": u["rundor"], "bred": u.get("bred"),
        "kandidater": [], "tratt": [], "listspar": [], "webbpool": {}, "utslag": [],
    }
    skrap = sidhamtning.starta(storage, tenant["tenant_id"], tak=u["tak"], webb_tak=u["webb_tak"])
    # Efterkontrollens betalda steg (P8) delar ett tak per körning, inte per runda.
    from ..leads import efterkontroll

    skrap.efterkontroll_budget = efterkontroll.budget_for_korning(batch_id)
    fel = None
    try:
        # Sökningen och Jev-triagen loggas som en egen post (Fas 7).
        async with samla_anrop(storage, tenant["tenant_id"], is_test=u["is_test"], input_text=f"sökrunda {u['rundor'] + 1}"):
            if u.get("omprova"):
                await _omprova_listspar(u, tmp)
            else:
                await iris_korning.sokrunda(u["profil"], u["sok_icp"], tmp, uteslut=u["uteslut"])
    except DiscoveryError:
        logger.warning("Sökrundan i körning %s misslyckades.", batch_id)
        fel = "discovery"
    except Exception:  # noqa: BLE001 — en trasig runda får inte lämna körningen i "söker"
        logger.exception("Sökrundan i körning %s föll.", batch_id)
        fel = "discovery"
    # Påfyllnadens omprövning (steg 2) är ingen sökrunda och räknas inte.
    tmp["rundor"] = int(u["rundor"]) if u.get("omprova") else max(int(tmp["rundor"]), int(u["rundor"]) + 1)
    return {"tmp": tmp, "skrap": skrap, "slut": bool(skrap.slut or skrap.webb_slut), "fel": fel,
            "omprova": bool(u.get("omprova"))}


async def _omprova_listspar(u: dict, tmp: dict) -> None:
    """Påfyllnadens steg 2 (Antons regel 2026-11-24): sajterna utan hittad
    kontakt (listspårets "prova_om") prövas om i samma körning, med samma
    sökning och fördelning som Processa om (leads/omprova.py). En hittad
    mejladress gör bolaget till en Iris-kandidat; resten står kvar."""
    from ..leads import omprova

    par = [(rad, await omprova.hamta_bolag(rad)) for rad in u["omprova"]]
    for (rad, _), (kandidat, kontakt) in zip(par, await omprova.sok_alla(par)):
        spar, _skal, ny = omprova.planera(rad, kandidat, kontakt)
        if spar == "iris" and ny and not iris_korning.far_fyllas_pa(
            ny, profil=u["profil"], kontaktade=u.get("kontaktade") or set(), sparrade=u.get("sparrade") or set()
        ):
            tmp["kandidater"].append(ny)
            tmp.setdefault("flyttade", []).append(rad.get("company_name"))


async def _sla_in_sokrunda(app_state, tenant: dict, batch_id: str, rond: dict) -> None:
    """Rundans fynd in i körningen, under låset. Sätter `stopp` när ingen
    ny runda ska köras (sökningen föll i sista rundan, kredittaket nått)."""
    resultat, k = await _las_korning(app_state, tenant["tenant_id"], batch_id)
    if not k:
        return
    tmp = rond["tmp"]
    # En annan körning hos kunden kan ha sökt samtidigt och tagit samma
    # bolag (se _andra_korningars_bolag). De går till tratten som dubbletter,
    # så att nästa runda hoppar över dem, och en runda där ALLT var taget
    # räknas inte: annars brände den som förlorade sina rundor på ingenting.
    andra = await _andra_korningars_bolag(app_state.storage, tenant["tenant_id"], batch_id)
    tagna = [c for c in tmp["kandidater"] if upptagna.upptagen(andra, c.get("company_name"), c.get("orgnr"))]
    if tagna:
        tmp["kandidater"] = [c for c in tmp["kandidater"] if c not in tagna]
        tmp["tratt"].extend(
            {"namn": c.get("company_name"), "steg": "dubblett",
             "skal": "Finns redan: en annan pågående körning har bolaget"}
            for c in tagna
        )
        # Tak på tre ogiltiga rundor: utan det kunde väckaren driva en
        # körning vars alla träffar tas av en annan i all evighet.
        if not tmp["kandidater"] and int(k.get("dubblettrundor") or 0) < 3:
            k["dubblettrundor"] = int(k.get("dubblettrundor") or 0) + 1
            tmp["rundor"] = int(k.get("rundor") or 0)
    k["rundor"] = max(int(k.get("rundor") or 0), int(tmp["rundor"]))
    # Efterkontrollen före placeringen räknas här, medan rundans kandidater
    # finns: motorn tar dem till researchen innan svepet läser körningen.
    from ..leads import efterkontroll

    efterkontroll.rakna_fore(k, tmp["kandidater"], [*tagna, *tmp["listspar"]])
    # Rundor i rad utan en ny kandidat (korning.TOMMA_RUNDOR): det verkliga
    # slutet på målgruppen, i stället för ett fast antal rundor.
    # En runda där en parallell körning tog alla bolag säger inget om
    # målgruppen och räknas inte som tom (fyra körningar samtidigt 2026-10-15).
    if rond.get("omprova"):
        # Steg 2 räknas inte som en sökrunda. De som blev Iris-kandidater
        # lämnar listspåret, så att de inte också räknas som "prövas om".
        flyttade = set(tmp.get("flyttade") or [])
        k["listspar"] = [
            r for r in k.get("listspar") or []
            if not (r.get("spar") == "prova_om" and r.get("company_name") in flyttade)
        ]
    elif tmp["kandidater"]:
        k["tomma_rundor"] = 0
    elif not tagna and not rond["fel"] and not k.get("bred") and merinfo.aktiv():
        # Kundens egna branscher är genomsökta i området: nästa runda söker
        # brett i samma område i stället för att räkna mot slutet
        # (korning.TOMMA_RUNDOR, Antons beställning 2026-10-23).
        k["bred"] = True
        k["tomma_rundor"] = 0
    elif not tagna:
        k["tomma_rundor"] = int(k.get("tomma_rundor") or 0) + 1
    k["kandidater"] = list(k.get("kandidater") or []) + tmp["kandidater"]
    k["tratt"] = list(k.get("tratt") or []) + tmp["tratt"]
    k.setdefault("listspar", []).extend(tmp["listspar"])
    if tmp["webbpool"]:
        k.setdefault("webbpool", {}).update(tmp["webbpool"])
    if tmp["utslag"]:
        k.setdefault("utslag", []).extend(tmp["utslag"])
    k["skrap"] = sidhamtning.summera(k.get("skrap"), rond["skrap"])
    k.pop("soker_sedan", None)
    k.pop("soker_process", None)
    if rond["fel"] and not rond.get("omprova"):
        # Räknas för slutorsaken: fyra "tomma" rundor som i själva verket
        # var fyra fallna sökningar ska heta "sökningen föll", inte "inga
        # träffar — kontrollera stavningen" (main 2026-10-21: tre körningar
        # à 70 leads skyllde på kundens ortnamn när Gemini-vägen var död).
        k["sokfel"] = int(k.get("sokfel") or 0) + 1
    if rond.get("omprova"):
        pass
    elif rond["fel"] and k["rundor"] >= _rundtak(k):
        k["stopp"] = "sokningen_foll"
    elif rond["slut"] and not tmp["kandidater"]:
        # Även webbsidornas tak: utan dem blir en ny runda bara betalda
        # bolagssidor för bolag som ändå prövas om nästa körning.
        k["stopp"] = "kredittak"
    resultat.update(korning=k, jobs=k["jobs"], count=len(k["jobs"]))
    await app_state.jobs.complete(batch_id, resultat)
    await _spara_korning(app_state, tenant["tenant_id"], batch_id, k)


def _rundtak(k: dict) -> int:
    """Sökrundornas skyddsnät: max_rundor(mal), eller det förlängda taket."""
    return int(k.get("rundor_tak") or iris_korning.max_rundor(k["mal"]))


async def _forlang_tak(storage, tenant_id: str, batch_id: str, k: dict, vilket: str) -> None:
    """Förlänger taket ("tak") eller rundtaket ("rundor") med det återstående
    behovet × TAK_FAKTOR, samma formel som _fortsatt_korning, och loggar det
    som platform_event. Kastar aldrig."""
    behov = max(1, int(k["mal"]) - int(k.get("levererade") or 0))
    if vilket == "tak":
        fore = int(k.get("tak") or 0)
        k["tak"] = int(k.get("undersokta") or 0) + int(k.get("pagaende") or 0) + behov * iris_korning.TAK_FAKTOR
        efter = k["tak"]
    else:
        fore = _rundtak(k)
        k["rundor_tak"] = int(k.get("rundor") or 0) + iris_korning.max_rundor(behov)
        efter = k["rundor_tak"]
    k["forlangningar"] = int(k.get("forlangningar") or 0) + 1
    try:
        await storage.log_platform_event(
            level="info",
            source="leads",
            message=f"Körningens {'tak' if vilket == 'tak' else 'rundtak'} förlängdes under målet",
            tenant_id=tenant_id,
            detail={"job_id": batch_id, "vilket": vilket, "fore": fore, "efter": efter,
                    "mal": k["mal"], "levererade": k.get("levererade"), "undersokta": k.get("undersokta")},
        )
    except Exception:  # noqa: BLE001 — händelseloggen får inte stoppa körningen
        logger.warning("Kunde inte logga takförlängningen för körning %s.", batch_id)


async def _fyll_pa_last(app_state, tenant: dict, batch_id: str) -> dict | None:
    jobs = app_state.jobs
    storage = app_state.storage
    tenant_id = tenant["tenant_id"]
    resultat, k = await _las_korning(app_state, tenant_id, batch_id)
    if not k or k.get("klar"):
        return
    if k.get("kalla") == "lista":
        # Körning ur en lista (Flytta till Iris): kandidaterna är givna, ingen
        # sökrunda och ingen påfyllning. Klar när sista barnet rapporterat.
        if k["pagaende"] == 0:
            # Avbruten: barnen har hoppat över sin research själva (_run_batch_prospect).
            iris_korning.avsluta(
                k, "avbruten" if await _styrning(app_state, tenant_id, batch_id) == "avbruten" else "klar"
            )
            k["sammanfattning"] = iris_korning.sammanfatta(k)
            k["sammanfattning_en"] = iris_korning.sammanfatta_en(k)
        resultat.update(korning=k, jobs=k["jobs"], count=len(k["jobs"]))
        await jobs.complete(batch_id, resultat)
        await _spara_korning(app_state, tenant_id, batch_id, k)
        return
    if k.get("vilande"):
        # En vilande körning (korning.vila) prövas igen en gång per dygn av
        # väckaren. Däremellan rör ingen väckning den, utom kundens Avbryt.
        if iris_korning.ska_vackas(k):
            iris_korning.vakna(k)
            # Ett nytt dygn får ett nytt sidtak, annars vilar en körning som
            # stannade på kredittaket för alltid.
            k["sidtak_extra"] = int(k.get("sidtak_extra") or 0) + iris_korning.korningstak(k["mal"])
            for falt in ("listspar_sparad", "listspar_lista", "listspar_ringlista", "fordelning"):
                k.pop(falt, None)
        elif await _styrning(app_state, tenant_id, batch_id) == "avbruten":
            k.pop("vilande", None)
        else:
            return None
    profil, sok_icp = await _korningens_profil(storage, tenant_id, k.get("overrides"))
    # Påfyllnadens storleksvidgning (steg 4) gäller sökningens filter; antalet
    # anställda bär också körningens overrides till researchen.
    profil.update((k.get("pafyllnad") or {}).get("vidgad") or {})
    orsak = None
    styr = None
    # En annan worker kör sökrundan: köa det som finns, avsluta aldrig.
    vantar_pa_sokning = False
    while k["levererade"] + k["pagaende"] < k["mal"]:
        # Läses varje varv, inte en gång: en sökrunda kan ta minuter och
        # kunden ska kunna stoppa mellan två köade prospekt.
        styr = await _styrning(app_state, tenant_id, batch_id)
        if styr:
            break
        if k["undersokta"] + k["pagaende"] >= k["tak"]:
            # Taket är ett kostnadslarm, inte ett slut (demon 2026-11-24: 8 av
            # 10 med 118 undersökta, fast registret hade 1 169 bolag kvar).
            # Loopen körs bara under målet, så taket förlängs alltid här.
            await _forlang_tak(storage, tenant_id, batch_id, k, "tak")
        if not k["kandidater"]:
            if k.get("stopp"):
                orsak = k["stopp"]
                break
            if _soker(k):
                vantar_pa_sokning = True
                break
            if (
                k["rundor"] >= _rundtak(k)
                and int(k.get("tomma_rundor") or 0) < iris_korning.TOMMA_RUNDOR
            ):
                # Samma sak för rundtaket: det enda målgruppsslutet är
                # TOMMA_RUNDOR (efter breddningen).
                await _forlang_tak(storage, tenant_id, batch_id, k, "rundor")
            if int(k.get("tomma_rundor") or 0) >= iris_korning.TOMMA_RUNDOR:
                # "Slut på kandidater" förutsätter att sökningen gick att
                # genomföra. Föll hämtningarna hos tjänsten (kredit, kvot,
                # 429) eller själva sökrundorna (DiscoveryError, k["sokfel"])
                # och inget levererades är det sökningen som föll — kunden
                # ska se rött, inte ett råd om att stava orterna rätt
                # (Sebbe 2026-10-06 och 2026-10-21).
                tjanstefel = int((k.get("skrap") or {}).get("tjanstefel") or 0)
                sokfel = int(k.get("sokfel") or 0)
                orsak = (
                    "sokningen_foll"
                    if (tjanstefel or sokfel) and k["levererade"] == 0
                    else "slut_pa_kandidater"
                )
                break
            if not iris_korning.har_malgrupp(profil, sok_icp):
                # Ingenting att sikta på: varken bransch, segment, kriterium
                # eller målgruppstext. En sådan sökning är "hitta vilket bolag
                # som helst", och det var den som gav påhittade bolag och en
                # slagsida mot bygg i provkörningen 2026-10-05.
                orsak = "ingen_malgrupp"
                break
            # Prospekt, listrader och CRM-kunder (app/leads/upptagna.py) plus
            # det körningen redan prövat. Listspårets bolag (även ringlistan
            # och de som prövas om, som inte står i tratten) prövas inte igen
            # i samma körning; de som prövas om är fria i nästa.
            uteslut = await upptagna.hamta(storage, tenant_id, kanal="mejl") | {
                str(t.get("namn") or "") for t in k["tratt"]
            } | {str(r.get("company_name") or "") for r in k.get("listspar") or []} | (
                await _andra_korningars_bolag(storage, tenant_id, batch_id)
            ) | await _nyligen_bortvalda(storage, tenant_id, batch_id)
            # Storleksvidgningen (påfyllnadens steg 4) släpper de bortval som
            # ligger inom den vidgade gränsen.
            fria = set((k.get("pafyllnad") or {}).get("fria") or [])
            if fria:
                fria |= upptagna.nycklar(fria)
                uteslut = {n for n in uteslut if n not in fria}
            # Kredittaket gäller hela körningen (plan 2026-10-05): varje runda
            # får det som återstår, och summan står i liggaren (Körningar).
            # Taket skalar med beställningen (Sebbe 2026-10-07: Iris måste
            # kunna hitta leads igen): 40 sidor räckte till ~29 granskade
            # bolag och svalt varje liten körning; en beställning på 50 var
            # omöjlig per konstruktion. 20 sidor per beställt lead, golv 40,
            # tak 160 — kostnadsvakten finns kvar, men i proportion.
            # 40 räckte till ~29 granskade bolag i en målgrupp där tre av
            # fyra saknar webbplats — en 2-beställning svalt ändå. 30 per
            # beställt lead med golvet 60 ger småbeställningar en ärlig chans.
            korningstak = iris_korning.korningstak(k["mal"]) + int(k.get("sidtak_extra") or 0)
            # Bolagens webbsidor har ett eget tak (Antons regel 12,
            # 2026-10-07): förut delade de taket med merinfo-sidorna, och när
            # det tog slut blev resten "Ingen kontaktmejl" i listspåret.
            webb_betalda = int((k.get("skrap") or {}).get("webb") or 0)
            # Sökrundan körs av _fyll_pa utanför låset (se dess docstring).
            from ..jobs.stream import consumer_name

            k["soker_sedan"] = datetime.now(timezone.utc).isoformat()
            k["soker_process"] = consumer_name()
            resultat.update(korning=k, jobs=k["jobs"], count=len(k["jobs"]))
            await jobs.complete(batch_id, resultat)
            await _spara_korning(app_state, tenant_id, batch_id, k)
            return {
                "profil": profil,
                "sok_icp": sok_icp,
                "uteslut": uteslut,
                "tak": korningstak - (sidhamtning.betalda(k.get("skrap")) - webb_betalda),
                "webb_tak": korningstak - webb_betalda,
                "mal": k["mal"],
                "levererade": k["levererade"],
                "rundor": k["rundor"],
                "bred": bool(k.get("bred")),
                "is_test": bool(k.get("is_test")),
            }
        # Ingen budgetkoll här (Sebbe 2026-11-08): dygnsbudgeten är en dörr
        # vid starten (_kraev_leads_budget), aldrig en vakt inne i en
        # beställd körning. Två körningar på 200 i main stannade 18:43 på 33
        # och 68 leverade med slutorsak "budget" fast målgruppen hade
        # tusentals bolag kvar. En körnings kostnad är redan begränsad av
        # taket (TAK_FAKTOR per beställt lead) och kredittaket.
        kandidat = k["kandidater"].pop(0)
        # Sista kontrollen mot listorna (Antons krav 2026-10-06): mängden
        # lästes när sökrundan började, och ett listbygge som körts sedan dess
        # kan ha tagit samma bolag. Läses om precis före skrivningen.
        if upptagna.upptagen_rad(await upptagna.hamta(storage, tenant_id, kanal="mejl"), kandidat):
            k["tratt"].append({"namn": kandidat.get("company_name"), "steg": "dubblett",
                               "skal": "Finns redan: bolaget står redan i en lista eller som lead"})
            continue
        prospect = await _skapa_prospekt_ur_kandidat(
            storage, tenant_id, kandidat, "test" if k.get("is_test") else "iris",
            # Den som startade körningen blir ansvarig (planen P11), också när
            # motorn fyller på efter ett återtag utan begäran.
            ansvarig=k.get("startad_av"),
        )
        if prospect.get("fanns_redan"):
            # Två körningar passerade kontrollen ovan samtidigt: den andra
            # äger prospektet och dess research. Utan stoppet köades samma
            # bolag två gånger och räknades i båda körningarna.
            k["tratt"].append({"namn": kandidat.get("company_name"), "steg": "dubblett",
                               "skal": "Finns redan: bolaget står redan i en lista eller som lead"})
            continue
        # Ett bolag som bara kom med för att storleken vidgades (steg 4) märks
        # som påfyllt när det levereras (_rapportera_till_korning).
        vidgat = iris_korning.utanfor_ursprung(k.get("pafyllnad") or {}, kandidat)
        if vidgat:
            k["pafyllnad"].setdefault("vantande", {})[str(prospect["id"])] = vidgat
        barn = await _lagg_prospektjobb(
            app_state,
            tenant,
            [prospect],
            scope=k["scope"],
            overrides=k.get("overrides"),
            is_test=bool(k.get("is_test")),
            limit=1,
            batch_id=batch_id,
            struktur=upplagg_modul.onskat(k.get("struktur")),
            produkt_id=k.get("produkt_id"),
        )
        k["jobs"].extend({**b, "company_name": prospect.get("company_name")} for b in barn)
        k["pagaende"] += len(barn)
        # Spara INNAN nästa await: utan Redis startar jobbet som create_task
        # och kan rapportera tillbaka innan loopen är klar — då hade det läst
        # ett tillstånd utan sig själv.
        resultat.update(korning=k, jobs=k["jobs"], count=len(k["jobs"]))
        await jobs.complete(batch_id, resultat)
        await _spara_korning(app_state, tenant_id, batch_id, k)
    if k["pagaende"] == 0 and styr != "paus" and not vantar_pa_sokning:
        if styr == "avbruten":
            iris_korning.avsluta(k, "avbruten")
        else:
            if not orsak and k["levererade"] < k["mal"]:
                # Samma sanningsregel som i loopen: tjänstefel eller fallna
                # sökrundor utan leverans är "sökningen föll", inte "slut på
                # kandidater".
                tjanstefel = int((k.get("skrap") or {}).get("tjanstefel") or 0)
                sokfel = int(k.get("sokfel") or 0)
                orsak = (
                    "sokningen_foll"
                    if (tjanstefel or sokfel) and k["levererade"] == 0
                    else "slut_pa_kandidater"
                )
            if k["levererade"] < k["mal"]:
                # Antons regel 2026-11-24: aldrig under beställt antal. Nästa
                # påfyllnadssteg, och är alla tömda vilar körningen i stället
                # för att bli klar under målet (korning.py § Påfyllnaden).
                steg = iris_korning.nasta_pafyllnad(k, orsak)
                if steg:
                    uppdrag = await _starta_pafyllnad(
                        app_state, tenant, batch_id, k, steg, profil=profil, sok_icp=sok_icp
                    )
                    resultat.update(korning=k, jobs=k["jobs"], count=len(k["jobs"]))
                    await jobs.complete(batch_id, resultat)
                    await _spara_korning(app_state, tenant_id, batch_id, k)
                    return uppdrag or await _fyll_pa_last(app_state, tenant, batch_id)
                iris_korning.vila(k, iris_korning.vilans_skal(k, orsak))
                logger.info("Körning %s vilar på %s av %s (%s).", batch_id, k["levererade"], k["mal"],
                            k["vilande"]["skal"])
                await _spara_listspar(storage, tenant_id, k)
                _starta_webbpool(storage, tenant_id, k)
                _starta_efterkontroll(app_state, tenant_id, k, batch_id)
                k["sammanfattning"] = iris_korning.sammanfatta(k)
                k["sammanfattning_en"] = iris_korning.sammanfatta_en(k)
                resultat.update(korning=k, jobs=k["jobs"], count=len(k["jobs"]))
                await jobs.complete(batch_id, resultat)
                await _spara_korning(app_state, tenant_id, batch_id, k)
                return None
            iris_korning.avsluta(k, "klar")
        # Före sammanfattningen: den läser fördelningen listspåret sparade.
        await _spara_listspar(storage, tenant_id, k)
        _starta_webbpool(storage, tenant_id, k)
        _starta_efterkontroll(app_state, tenant_id, k, batch_id)
        k["sammanfattning"] = iris_korning.sammanfatta(k)
        k["sammanfattning_en"] = iris_korning.sammanfatta_en(k)
    resultat.update(korning=k, jobs=k["jobs"], count=len(k["jobs"]))
    await jobs.complete(batch_id, resultat)
    await _spara_korning(app_state, tenant_id, batch_id, k)
    return None


def _starta_webbpool(storage, tenant_id: str, k: dict) -> None:
    """Webbpoolen (plan 2026-10-08): körningens bolag bedöms och fördelas
    till webbyråerna i en egen uppgift som aldrig kastar. Startas när
    körningen är klar eller lägger sig att vila (2026-11-24). Flaggan följer
    tillståndet till liggaren, så att en väckning efter deploy inte startar
    den två gånger."""
    if k.get("webbpool") and not k.get("webbpool_startad"):
        from ..leads import webbpool

        k["webbpool_startad"] = True
        asyncio.create_task(omfang.bakgrund(webbpool.efter_korning(storage, dict(k), tenant_id)))


def _starta_efterkontroll(app_state, tenant_id: str, k: dict, batch_id: str) -> None:
    """Efterkontrollens svep efter körningen (P8): körningens ring- och ej
    kvalificerade rader som kontrollen före placeringen inte hann med, med
    förloppet i `korning.efterkontroll`. En gång per körning; kastar aldrig."""
    try:
        from ..leads import efterkontroll

        efterkontroll.starta_efter_korning(app_state, tenant_id, k, batch_id)
    except Exception:  # noqa: BLE001 — svepet får inte fälla en körning som levererat
        logger.exception("Efterkontrollens svep kunde inte startas för %s.", batch_id)


async def _pafyllnadens_sparrar(storage, tenant_id: str) -> tuple[set[str], set[str]]:
    """(kontaktade, sparrade) till korning.far_fyllas_pa, hämtade en gång per
    steg: bolag kunden redan mejlat (Skickat) eller fått Kontakta inte om i
    ett samtal, och adresserna på suppressionslistan. Prospektets egen status
    (contacted, suppressed …) läser spärren ur raden."""
    sparrade = {str(s).strip().casefold() for s in await storage.list_suppressions(tenant_id) if s}
    kontaktade = upptagna.bolagsnycklar(await storage.list_skickade(tenant_id, limit=500))
    for samtal in await storage.list_lead_samtal(tenant_id):
        if samtal.get("utfall") != "kontakta_inte" or not samtal.get("prospect_id"):
            continue
        rad = await storage.get_prospect(tenant_id, str(samtal["prospect_id"]))
        if rad:
            kontaktade |= upptagna.bolagsnycklar([rad])
            if rad.get("contact_email"):
                sparrade.add(str(rad["contact_email"]).strip().casefold())
    return kontaktade, sparrade


async def _starta_pafyllnad(
    app_state, tenant: dict, batch_id: str, k: dict, steg: str, *, profil: dict, sok_icp: dict
) -> dict | None:
    """Kör påfyllnadssteget `steg` (korning.PAFYLLNADSSTEG) på körningen, under
    dess lås. Köar prospektjobb direkt (steg 1, 3, 5), vidgar storleken och
    öppnar sökningen igen (steg 4), eller returnerar ett sökuppdrag som
    _fyll_pa kör utanför låset (steg 2). Ett steg står som klart först när
    det inte har något kvar att pröva; varje bolag går genom
    korning.far_fyllas_pa."""
    storage = app_state.storage
    tenant_id = tenant["tenant_id"]
    p = k.setdefault("pafyllnad", {})
    klara = p.setdefault("klara", [])
    behov = max(0, int(k["mal"]) - int(k["levererade"]) - int(k["pagaende"]))
    logger.info("Körning %s fyller på: steg %s, %s kvar till målet.", batch_id, steg, behov)

    async def koa(rad: dict) -> None:
        barn = await _lagg_prospektjobb(
            app_state, tenant, [rad], scope=k["scope"], overrides=k.get("overrides"),
            is_test=bool(k.get("is_test")), limit=1, batch_id=batch_id,
            struktur=upplagg_modul.onskat(k.get("struktur")),
            produkt_id=k.get("produkt_id"),
        )
        k["jobs"].extend({**b, "company_name": rad.get("company_name")} for b in barn)
        k["pagaende"] += len(barn)

    async def egna_prospekt(hoppa_over: list[str]) -> list[dict]:
        """Körningens egna researchade bolag (k["jobs"]): researchens bortval
        står sig i 30 dagar och är upptagna, så en ny sökning hittar dem aldrig."""
        kontaktade, sparrade = await _pafyllnadens_sparrar(storage, tenant_id)
        ut: list[dict] = []
        sedda = set(hoppa_over)
        for j in k.get("jobs") or []:
            pid = str(j.get("prospect_id") or "")
            if not pid or pid in sedda:
                continue
            sedda.add(pid)
            rad = await storage.get_prospect(tenant_id, pid)
            if rad and not iris_korning.far_fyllas_pa(rad, profil=profil, kontaktade=kontaktade, sparrade=sparrade):
                ut.append(rad)
        return ut

    if steg == "omforsok":
        fallna = {
            str(t.get("namn")) for t in k.get("tratt") or []
            if t.get("steg") == "research" and str(t.get("skal") or "").startswith(iris_korning.TJANSTEFEL)
        }
        forsokta = p.setdefault("omforsokta", [])
        kvar = [
            r for r in await egna_prospekt(forsokta)
            if r.get("company_name") in fallna and r.get("niva") not in ("A", "B")
        ]
        for rad in kvar[:behov]:
            forsokta.append(str(rad["id"]))
            await koa(rad)
        if int(k.get("sokfel") or 0) and not p.get("sokrundor_omkorda"):
            # Fallna sökrundor körs om en gång.
            p["sokrundor_omkorda"] = True
            if k.get("stopp") == "sokningen_foll":
                k.pop("stopp", None)
            k["tomma_rundor"] = 0
        if len(kvar) <= behov:
            klara.append(steg)
        return None
    if steg == "prova_om":
        klara.append(steg)
        provade = p.setdefault("omprovade", [])
        rader = [
            r for r in k.get("listspar") or []
            if r.get("spar") == "prova_om" and r.get("company_name") not in provade
        ]
        if not rader:
            return None
        provade.extend(str(r.get("company_name")) for r in rader)
        from ..jobs.stream import consumer_name

        k["soker_sedan"] = datetime.now(timezone.utc).isoformat()
        k["soker_process"] = consumer_name()
        korningstak = iris_korning.korningstak(k["mal"]) + int(k.get("sidtak_extra") or 0)
        webb_betalda = int((k.get("skrap") or {}).get("webb") or 0)
        kontaktade, sparrade = await _pafyllnadens_sparrar(storage, tenant_id)
        return {
            "omprova": rader, "kontaktade": kontaktade, "sparrade": sparrade,
            "profil": profil, "sok_icp": sok_icp, "uteslut": set(),
            "tak": korningstak - (sidhamtning.betalda(k.get("skrap")) - webb_betalda),
            "webb_tak": korningstak - webb_betalda,
            "mal": k["mal"], "levererade": k["levererade"], "rundor": k["rundor"],
            "bred": bool(k.get("bred")), "is_test": bool(k.get("is_test")),
        }
    if steg in ("bortval", "belagt_nej"):
        grupper = iris_korning.BORTVALSGRUPPER if steg == "bortval" else ("nej",)
        anvanda = p.setdefault("anvanda", [])
        rangordnade = iris_korning.rangordna_bortval(await egna_prospekt(anvanda), grupper=grupper)
        for rad in rangordnade[:behov]:
            # Bedömningen står kvar som den är (nivå, poäng, skäl); flaggan
            # släpper leadet förbi grindarna som annars döljer eller spärrar
            # ett bortval (_leverbarhet, listvy.synliga, scheduler).
            skal = iris_korning.pafyllnadsskal(rad, iris_korning.bortvalsgrupp(rad))
            await storage.spara_bedomning(tenant_id, str(rad["id"]), bedomning={"pafylld": True, "pafylld_skal": skal})
            anvanda.append(str(rad["id"]))
            await koa(rad)
        if len(rangordnade) <= behov:
            klara.append(steg)
        return None
    # Steg 4: storleken vidgas närmast gränsen. Sökningen öppnas igen med den
    # vidgade gränsen, och bortvalen inom den släpps ur uteslutningen.
    klara.append(steg)
    andel = iris_korning.VIDGNING[steg]
    ursprung = p.setdefault(
        "ursprung", {f: profil.get(f) for f in ("anstallda_min", "anstallda_max", "omsattning_min", "omsattning_max")}
    )
    inom: list[tuple[str, str]] = []
    for t in k.get("tratt") or []:
        tolkat = iris_korning.tolka_storleksskal(t.get("skal")) if t.get("steg") in ("register", "förfilter") else None
        if not tolkat or ursprung.get(tolkat[0]) is None:
            continue
        tolkat = (tolkat[0], tolkat[1], int(ursprung[tolkat[0]]))
        if iris_korning.inom_vidgning(tolkat, andel):
            inom.append((str(t.get("namn")), tolkat[0]))
    if not inom:
        return None
    vidgad = dict(p.get("vidgad") or {})
    for falt in {f for _, f in inom}:
        vidgad[falt] = iris_korning.vidgad_grans(falt, int(ursprung[falt]), andel)
    p["vidgad"] = vidgad
    p["fria"] = sorted(set(p.get("fria") or []) | {n for n, _ in inom})
    # Researchens storleksrad läser körningens overrides: utan samma vidgning
    # där fälls bolagen igen (bedomning._storlek_rad).
    anstallda = {f: v for f, v in vidgad.items() if f.startswith("anstallda")}
    if anstallda:
        k["overrides"] = {**(k.get("overrides") or {}), **anstallda}
    k["tomma_rundor"] = 0
    k.pop("stopp", None)
    return None


#: En ringlisterad i en lista (provkörning, 2026-11-24): bara det
#: lead_list_items har kolumner för. Antal anställda och omsättning står i
#: `extra` (migration 152), så att regel 15 ("antal anställda visas alltid")
#: gäller också i listan.
_RINGLISTFALT = (
    "company_name", "website", "ort", "postnr", "orgnr", "contact_name", "contact_role",
    "contact_phone", "contact_level", "signal_detalj", "source_name", "source_url",
    # Registrets bolags-e-post (P8, merinfo.ringrad): synlig, aldrig ett utskick.
    "contact_email",
    # Efterkontrollens spår (P8, migration 190).
    "kontaktspar",
)


def _ringlistrad(rad: dict) -> dict:
    return {
        **{f: rad.get(f) for f in _RINGLISTFALT},
        "signal": "ring",
        "extra": {"anstallda": rad.get("anstallda"), "omsattning": rad.get("omsattning")},
    }


async def _utan_telefonsparr(storage, tenant_id: str, rader: list[dict]) -> list[dict]:
    """Ringlisteraderna utan de som telefonspärren stoppar (spärrlistan för
    telefon och alla, NIX-tvätten och poster märkta kontakta inte)."""
    from ..crm import sparr as crm_sparr
    from ..leads import samtal as leads_samtal

    nummer = await crm_sparr.sparrade_nummer(storage, tenant_id)
    orgnr = await crm_sparr.sparrade_orgnr(storage, tenant_id)
    if not (nummer or orgnr):
        return rader
    return [r for r in rader if not leads_samtal._sparrad_for_telefon(r, nummer, orgnr)]


async def _skriv_sparlista(storage, tenant_id: str, *, titel: str, rader: list[dict], is_test: bool) -> str:
    """En lista per spår och körning under Listor. Returnerar list-id."""
    lista = await storage.create_lead_list(
        tenant_id,
        titel=f"{titel}, Iris {datetime.now(timezone.utc):%Y-%m-%d}",
        icp={},
        antal=min(len(rader), 200),
        is_test=is_test,
    )
    for rad in rader:
        await storage.add_lead_list_item(tenant_id, list_id=lista["id"], **rad)
    await storage.set_lead_list_status(tenant_id, lista["id"], status="klar")
    return lista["id"]


async def _spara_listspar(storage, tenant_id: str, k: dict) -> None:
    """Fördelningen efter kontaktsökningen (Antons regler 12–16, 2026-10-07;
    spåren sätts av sources/merinfo.fordela):

    * ringlistan, provkörning (k["is_test"]): en lista per körning,
      "Ringlista, Iris <datum>", aldrig prospekt. Antons regel 2026-11-24:
      inga oprocessade leads i leadslistan och aldrig fler än beställt (demons
      provkörning lade 36 ringbolag som origin 'test' i leadslistan);
    * ringlistan, skarp körning: ett prospekt med origin 'ring' per bolag (VD,
      telefon, antal anställda), ingen research och inget utkast, för
      Samtal › Ringlista. Om även de ska bli en lista väntar på Anton;
    * ej kvalificerade: en lista per körning, "Ej kvalificerade, Iris <datum>",
      med skälet i signal_detalj;
    * prövas om (sajt utan hittad kontakt, eller stoppad av sidtaket):
      skrivs ingenstans och står därför inte i uteslutningen nästa körning.

    Antalen sparas i k["fordelning"] till körningens sammanfattning. Körs en
    gång; kastar aldrig — fördelningen får inte fälla en körning som redan
    levererat."""
    if k.get("listspar_sparad") or k.get("listspar_lista"):
        return
    fordelning = {"ring": 0, "ej_kvalificerade": 0, "prova_om": 0, "tak": 0}
    is_test = bool(k.get("is_test"))
    try:
        # Ett bolag som redan står i en lista, är ett prospekt eller kundens
        # CRM-kund ska inte komma tillbaka.
        sedda = await upptagna.hamta(storage, tenant_id)
        rader: list[dict] = []
        ringrader: list[dict] = []
        for rad in k.get("listspar") or []:
            spar = rad.get("spar") or "ej_kvalificerad"
            if spar == "prova_om":
                fordelning["tak" if rad.get("tak") else "prova_om"] += 1
                continue
            if upptagna.upptagen_rad(sedda, rad):
                continue
            sedda |= upptagna.bolagsnycklar([rad])
            if spar == "ring":
                if is_test:
                    ringrader.append(_ringlistrad(rad))
                else:
                    await _skapa_prospekt_ur_kandidat(storage, tenant_id, rad, "ring")
                fordelning["ring"] += 1
            else:
                rader.append(rad)
        fordelning["ej_kvalificerade"] = len(rader)
        if ringrader:
            # Den gemensamma spärren för telefon (app/crm/sparr.py, migration
            # 166) gäller också provkörningens ringlista under Listor: ett
            # nummer eller organisationsnummer som är spärrat, där NIX-tvättens
            # nummer hör hemma, skrivs inte dit. Den skarpa ringlistan läser
            # spärren när Samtal › Ringlista byggs (samtal.samtalslista).
            fore = len(ringrader)
            ringrader = await _utan_telefonsparr(storage, tenant_id, ringrader)
            fordelning["ring"] -= fore - len(ringrader)
        if ringrader:
            k["listspar_ringlista"] = await _skriv_sparlista(
                storage, tenant_id, titel="Ringlista", rader=ringrader, is_test=is_test
            )
        if rader:
            k["listspar_lista"] = await _skriv_sparlista(
                storage, tenant_id, titel="Ej kvalificerade", rader=rader, is_test=is_test
            )
        k["listspar_sparad"] = True
        k.pop("listspar_fel", None)
    except Exception as fel:  # noqa: BLE001
        # Hörs (granskningen av P8, 2026-12-05): loggat som fel och i
        # körningens rapport (korning.sammanfatta), inte bara i loggen. Ett
        # fel i add_lead_list_item hamnar här, också en kolumn som saknas
        # när koden deployats före sin migration.
        logger.exception("Listspåret för körningen gick inte att spara.")
        k["listspar_fel"] = type(fel).__name__
    k["fordelning"] = fordelning


#: Pauserna mellan rapportens försök. Ett fel i Redis eller databasen medan
#: ett klart prospektjobb rapporterar är oftast över på en sekund (en bruten
#: anslutning, en tidsgräns); körningen fälldes förut på första felet och
#: rapporten gick förlorad (Fas 0-fyndet H6, 2026-11-09).
_RAPPORT_PAUSER_S = (0.5, 2.0)


async def _rapportera_till_korning(
    app_state, tenant: dict, batch_id: str, *, job_id: str, namn: str, leverbar: bool,
    skal: str | None, skrap: dict | None = None, undersokt: bool = True, fyll: bool = True,
) -> None:
    """Ett prospektjobb är klart: räkna in det och fyll på. Kastar aldrig —
    en trasig motor får inte fälla ett researchjobb som redan är sparat.

    Idempotent per `job_id` (`korning.rapporterade`): ett barn som körts två
    gånger (återtag efter deploy) räknas en gång. `fyll=False` sparar bara
    utfallet; anroparen väcker motorn själv (_vacka_korning). Läs-ändra-skriv
    under körningens lås: med leads_workers > 1 rapporterar två barn annars
    över varandra och den enas utfall försvinner.

    Ett fel försöks om (_RAPPORT_PAUSER_S) innan körningen fälls. Varje
    försök läser tillståndet på nytt, och ett barn som redan står i
    `rapporterade` räknas inte igen; liggaren sparas ändå, för det kan vara
    just den skrivningen som föll förra gången."""
    forsok = 0
    while True:
        forsok += 1
        try:
            async with _korningslas(batch_id):
                resultat, k = await _las_korning(app_state, tenant["tenant_id"], batch_id)
                if not k:
                    return
                rapporterade = k.setdefault("rapporterade", [])
                ny = job_id not in rapporterade
                if ny:
                    rapporterade.append(job_id)
                    iris_korning.registrera_utfall(k, namn=namn, leverbar=leverbar, skal=skal, undersokt=undersokt)
                    # Levererat tack vare den vidgade storleken (påfyllnadens
                    # steg 4): märks som påfyllt, med skälet.
                    vantande = (k.get("pafyllnad") or {}).get("vantande") or {}
                    pid = next((str(j.get("prospect_id")) for j in k.get("jobs") or []
                                if j.get("job_id") == job_id), None)
                    vidgat = vantande.pop(pid, None) if pid else None
                    if vidgat and leverbar:
                        await app_state.storage.spara_bedomning(
                            tenant["tenant_id"], pid, bedomning={"pafylld": True, "pafylld_skal": vidgat}
                        )
                    if skrap:
                        k["skrap"] = sidhamtning.summera(k.get("skrap"), skrap)
                    resultat["korning"] = k
                    await app_state.jobs.complete(batch_id, resultat)
                if ny or forsok > 1:
                    await _spara_korning(app_state, tenant["tenant_id"], batch_id, k)
            break
        except Exception as fel:  # noqa: BLE001 — se docstringen
            if forsok <= len(_RAPPORT_PAUSER_S):
                logger.warning(
                    "Rapporten till körning %s föll (försök %s, %s); försöker igen.",
                    batch_id, forsok, type(fel).__name__,
                )
                await asyncio.sleep(_RAPPORT_PAUSER_S[forsok - 1])
                continue
            logger.exception("Kunde inte rapportera till körning %s", batch_id)
            await _markera_korning_fallen(app_state, tenant["tenant_id"], batch_id, fel)
            return
    if fyll:
        await _vacka_korning(app_state, tenant, batch_id)


async def vack_stillastaende_korningar(app_state) -> int:
    """Puttar på körningar som står still (2026-10-09): `processing`, inget
    bolag i research, ingen levande sökrunda och inte pausade. En körning
    vars sökrunda dog med processen (en deploy mitt i en återupptagning
    eller en väckning från ett barn) hade annars ingen som drev den vidare,
    och stod i "Pågår" tills städaren fällde den efter en timme. Körs av
    leads-städarens slinga varje minut. Returnerar antalet väckta."""
    from ..jobs.stadare import aktiva

    storage = app_state.storage
    antal = 0
    for tenant in await storage.list_tenants():
        try:
            # Bara pågående rader, inte de tio senaste (2026-11-24): kundens
            # avslutade körningar och listbyggen trängde annars undan en
            # stillastående körning, som städaren sedan fällde. Scope filtreras
            # nedan; protokollets list_leads_korningar har inget scope-filter.
            rader = await storage.list_leads_korningar(tenant["id"], status="processing", limit=500)
        except Exception:  # noqa: BLE001 — en tenant stoppar inte de andra
            logger.exception("Kunde inte läsa körningarna för %s.", tenant.get("id"))
            continue
        for rad in rader:
            k = rad.get("korning") or {}
            if rad.get("status") != "processing" or rad.get("scope") != "batch" or not k or k.get("klar"):
                continue
            if k.get("pagaende") or k.get("styrning") == "paus" or _soker(k) or rad["job_id"] in aktiva():
                continue
            # En vilande körning (korning.vila) väcks en gång per dygn, inte varje minut.
            if k.get("vilande") and not iris_korning.ska_vackas(k):
                continue
            logger.info("Körning %s stod still; väcks.", rad["job_id"])
            asyncio.create_task(
                omfang.bakgrund(_vacka_korning(app_state, {"tenant_id": tenant["id"], "tenant_name": tenant.get("name") or ""}, rad["job_id"]))
            )
            antal += 1
    return antal


async def _vacka_korning(app_state, tenant: dict, batch_id: str) -> None:
    """Låt motorn fylla på (eller avsluta). Kastar aldrig."""
    try:
        await _fyll_pa(app_state, tenant, batch_id)
    except Exception as fel:  # noqa: BLE001
        logger.exception("Påfyllningen av körning %s föll", batch_id)
        await _markera_korning_fallen(app_state, tenant["tenant_id"], batch_id, fel)


async def _produktnamn(storage, tenant_id: str, produkt_id: str | None) -> str | None:
    """Produktens namn när körningen startar, eller None. Kastar aldrig: namnet
    är en etikett i listan, inte ett villkor för körningen."""
    if not produkt_id:
        return None
    try:
        produkt = await storage.hamta_produkt(tenant_id, str(produkt_id))
    except Exception:  # noqa: BLE001
        logger.exception("Kunde inte läsa produkten %s för körningen", produkt_id)
        return None
    return str(produkt["namn"]) if produkt and produkt.get("namn") else None


async def _run_batch(app_state, payload: dict) -> None:
    """Körningen med den som startade den som skapare (planen P11): prospekten
    den skapar får användaren som ansvarig, också genom kön."""
    with omfang.som_skapare(payload.get("startad_av")):
        await _run_batch_inre(app_state, payload)


async def _run_batch_inre(app_state, payload: dict) -> None:
    """Sök bolag + köa research. Körs som jobb, inte i POST-svaret.

    POST /leads/runs/batch hade Gemini+Google-sökningen i samma request som
    knappen väntar på. Next-proxyn avbryter efter 9 s (kallstarts-budget),
    Safari ser det som TypeError och visar 'Kunde inte nå servern'. Sökningen
    fortsatte på servern och skapade spökprospekt utan job_id i UI:t.
    """
    job_id = payload["job_id"]
    tenant = {"tenant_id": payload["tenant_id"], "tenant_name": payload["tenant_name"]}
    # Arbetet börjar HÄR: flytta 300-sekundersklockan från köandet till
    # starten, och skriv liggaren (INV-JOB-002) så ett återtag efter deploy
    # ser sanningen även när Redis-posten hunnit auto-failas eller TTL:at.
    await app_state.jobs.start(job_id)
    await app_state.storage.set_leads_job_status(
        tenant["tenant_id"], job_id=job_id, status="processing", scope="batch"
    )
    registrera_aktiv(job_id)
    try:
        req = _payload_till_request(payload)
        demo = tenant["tenant_id"] == DEFAULT_TENANT_ID
        if req.scope != "sok" and not req.company_names and not demo:
            # Iris-motorn: N = leverbara leads, inte kandidater.
            k = iris_korning.ny_korning(
                mal=req.limit, scope=req.scope, overrides=payload.get("overrides"), is_test=req.is_test
            )
            if payload.get("autopilot"):
                # Startad av autopiloten (leads/autopilot.py): en per vardag.
                k["autopilot"] = True
            # Utkastens struktur (A/B, utkaststruktur.py) följer körningen till
            # varje barn som motorn lägger, också efter ett återtag.
            k["struktur"] = req.struktur
            # Produkten körningen gäller (planen P6): följer varje barn. Namnet
            # följer med, så att körningslistan visar produkten också i Pågår
            # och efter en omladdning (granskningen av P6, S5).
            k["produkt_id"] = req.produkt_id
            k["produkt_namn"] = await _produktnamn(app_state.storage, tenant["tenant_id"], req.produkt_id)
            # Den som startade körningen (planen P11): en säljare med bara
            # tilldelade ser körningen, och prospekten blir dennes.
            k["startad_av"] = omfang.som_uuid(payload.get("startad_av"))
            await app_state.jobs.complete(job_id, {"fase": "research", "jobs": [], "count": 0, "korning": k})
            # 'processing' med tillståndet, inte 'completed': sökjobbet är
            # klart men KÖRNINGEN har just börjat (migration 080). Raden
            # blir completed först när motorn säger `klar`.
            await _spara_korning(app_state, tenant["tenant_id"], job_id, k)
            await _fyll_pa(app_state, tenant, job_id)
            return
        prospects, fanns_redan = await _samla_korningens_prospekt(
            app_state.storage, tenant, req, insyn=omfang.ur_post(payload.get("insyn"))
        )
        if req.scope == "sok":
            # Snabbsökningen stannar EFTER sökningen: bolagen är hittade och
            # sparade i registret, men inga researchjobb köas. Kundkravet
            # "kontaktperson vid funnet lead" avgör vad som listas — rader
            # utan någon kontaktväg räknas separat i stället för att visas
            # som färdiga leads.
            #
            # Kontaktväg = nivå ELLER konkret kontaktfält, samma breddning
            # som grinden i run_research_step och av samma skäl: rader som
            # inte kommer ur discovery (exempelbolag, egna namn) bär aldrig
            # contact_level ens när de har en fullt användbar e-postadress.
            # Uppmätt live 2026-09-02: demo-tenantens sok gav count=0 med
            # tre exempelbolag gömda i utan_kontakt.
            med_kontakt = [
                p
                for p in prospects
                if p.get("contact_level")
                or p.get("contact_email")
                or p.get("contact_name")
                or p.get("contact_form_url")
            ]
            await app_state.jobs.complete(
                job_id,
                {
                    "fase": "klar",
                    "prospects": [
                        {
                            "prospect_id": p["id"],
                            "company_name": p.get("company_name"),
                            "website": p.get("website"),
                            "ort": p.get("ort"),
                            "contact_name": p.get("contact_name"),
                            "contact_role": p.get("contact_role"),
                            "contact_email": p.get("contact_email"),
                            "contact_level": p.get("contact_level"),
                            "contact_form_url": p.get("contact_form_url"),
                        }
                        for p in med_kontakt
                    ],
                    "count": len(med_kontakt),
                    "utan_kontakt": len(prospects) - len(med_kontakt),
                    # Egna namn som redan är ett lead utanför insynen: bara antalet.
                    "fanns_redan": fanns_redan,
                },
            )
            await app_state.storage.set_leads_job_status(
                tenant["tenant_id"], job_id=job_id, status="completed", scope="batch"
            )
            return
        barn = await _lagg_prospektjobb(
            app_state,
            tenant,
            prospects,
            scope=req.scope,
            overrides=payload.get("overrides"),
            is_test=req.is_test,
            limit=req.limit,
            struktur=req.struktur,
            produkt_id=req.produkt_id,
        )
        await app_state.jobs.complete(
            job_id,
            {"fase": "research", "jobs": barn, "count": len(barn), "fanns_redan": fanns_redan},
        )
        await app_state.storage.set_leads_job_status(
            tenant["tenant_id"], job_id=job_id, status="completed", scope="batch"
        )
    except HTTPException as fel:
        await app_state.jobs.fail(job_id, _http_feltext(fel))
        await app_state.storage.set_leads_job_status(
            tenant["tenant_id"], job_id=job_id, status="failed", scope="batch", error=_http_feltext(fel)
        )
    except DiscoveryError as fel:
        # En sökning som avvisades för att krediten är slut ska inte be kunden
        # "försöka igen" — samma klassning som resten av jobbvägarna. (Bär
        # DiscoveryError leverantörens svarstext, se app/leads/discovery.py.)
        await _larma_vid_kreditslut(app_state, tenant["tenant_id"], fel)
        feltext = kundtext_for(fel) or _FEL_SOKNING
        await app_state.jobs.fail(job_id, feltext)
        await app_state.storage.set_leads_job_status(
            tenant["tenant_id"], job_id=job_id, status="failed", scope="batch", error=feltext
        )
    except Exception as fel:  # noqa: BLE001 — jobbet ska bli failed, inte tyst dö
        logger.exception("Batchsökning misslyckades (%s)", job_id)
        await _larma_vid_kreditslut(app_state, tenant["tenant_id"], fel)
        # Felorsaken i liggaren (080): det var exakt den här raden som
        # saknades när Antons körning 2026-09-30 dog utan spår.
        await app_state.jobs.fail(job_id, _jobbfeltext(fel))
        await app_state.storage.set_leads_job_status(
            tenant["tenant_id"], job_id=job_id, status="failed", scope="batch", error=_jobbfeltext(fel)
        )
    finally:
        avregistrera_aktiv(job_id)


@router.post("/api/leads/runs/batch", status_code=202)
async def start_batch_run(
    request: Request, payload: LeadsBatchRequest, tenant: dict = Depends(require_tenant)
) -> dict:
    """Startar en körning: hitta bolag (om inga namn gavs), researcha, ev. utkast.

    Svaret kommer INNAN sökningen. `fase=soker` och ett jobb; när det är
    completed ligger research-jobben i `result.jobs`. En jobbrad PER PROSPEKT
    därefter, så ett dött prospekt inte fäller de andra.

    En likadan beställning från samma kund inom en halv minut är samma klick
    och får samma körning tillbaka (api/dubbelstart.py).
    """
    return await dubbelstart.en_gang(
        dubbelstart.nyckel(tenant["tenant_id"], "korning", payload.model_dump(mode="json")),
        lambda: _starta_batch(request, payload, tenant),
    )


async def _starta_batch(request: Request, payload: LeadsBatchRequest, tenant: dict) -> dict:
    _require_live_llm()
    await _kraev_leads_budget(request.app.state.storage, tenant["tenant_id"])
    # Produkten körningen gäller (planen P6). Dess egna segment blir
    # körningens branscher när den som startar inte angett några, och före
    # valideringen: produktens målgrupp är en målgrupp.
    try:
        produkt = await produkter_modul.for_korning(
            request.app.state.storage, tenant["tenant_id"], payload.produkt_id
        )
    except produkter_modul.Produktfel as fel:
        raise HTTPException(
            status_code=fel.status, detail={"code": fel.kod, "message": fel.en, "meddelande": fel.sv}
        ) from fel
    branscher = produkter_modul.segment_som_branscher(produkt)
    if branscher and not (payload.overrides and payload.overrides.industries):
        payload = payload.model_copy(
            update={
                "overrides": LeadsRunOverrides(
                    **{**(payload.overrides.model_dump(exclude_none=True) if payload.overrides else {}),
                       "industries": branscher}
                )
            }
        )
    await _validera_batch_kan_starta(request.app.state.storage, tenant, payload)
    if payload.scope == "research_and_draft":  # ingen egen produkt, inget utkast (2026-11-24)
        from ..leads.business_context import require_egen_produkt
        try:
            await require_egen_produkt(request.app.state.storage, tenant["tenant_id"])
        except MissingBusinessContextError as fel:
            # En stabil kod bredvid den svenska texten: ytan översätter koden.
            raise HTTPException(status_code=422, detail={"message": str(fel), "kod": fel.kod}) from fel

    overrides = (
        payload.overrides.model_dump(exclude_none=True)
        if payload.overrides and payload.overrides.har_nagot()
        else None
    )
    # Testläget (app/testlage.py): högst MAX_LEADS per körning (422
    # testlage_max) och DAGSTAK körningar per dygn (429 testlage_dagstak),
    # provkörningar inräknade. Gör ingenting för en kund som inte är i testläge.
    plats = await testlage.forbered_start(
        request.app.state.storage, tenant["tenant_id"], slag="iris", antal=payload.limit,
        slug=testlage.slug_ur(tenant),
    )
    # Allt fram till att körningen ligger i kön: faller något släpps platsen.
    try:
        job_id = await request.app.state.jobs.create(
            tenant_id=tenant["tenant_id"], status="queued"
        )
        from ..leads import dagstak  # köad liggarrad + dagstaket (Anton 2026-11-29), 422 dagstak_natt
        await dagstak.boka(request.app.state, tenant["tenant_id"], job_id=job_id, scope=payload.scope,
                           limit=payload.limit, is_test=payload.is_test, company_names=payload.company_names)
        post = {
            "kind": "batch",
            "job_id": job_id,
            "tenant_id": tenant["tenant_id"],
            "tenant_name": tenant["tenant_name"],
            "scope": payload.scope,
            "overrides": overrides,
            "is_test": payload.is_test,
            "limit": payload.limit,
            "company_names": [n.strip() for n in payload.company_names if n and n.strip()],
            "struktur": payload.struktur,
            "produkt_id": payload.produkt_id,
            "startad_av": omfang.skapare(),
            # Startarens insyn (None för ägare, admin och en nyckel utan
            # användare): körningen går utan filter men prövar egna namn mot den.
            "insyn": omfang.till_post(omfang.begaran()),
        }
        leadsstrom = getattr(request.app.state, "leadsstrom", None)
        if leadsstrom is not None:
            await leadsstrom.enqueue(post)
        else:
            asyncio.create_task(omfang.bakgrund(_run_batch(request.app.state, post)))
    except BaseException:
        await testlage.slapp_korning(request.app.state.storage, tenant["tenant_id"], plats)
        raise
    return {
        "jobs": [{"job_id": job_id}],
        "scope": payload.scope,
        "count": 0,
        "overrides": overrides,
        "is_test": payload.is_test,
        "struktur": payload.struktur,
        "produkt_id": payload.produkt_id,
        "fase": "soker",
    }


async def _komplettera_orgnr(storage, tenant_id: str, rad: dict) -> None:
    """Slår upp leadets org.nr (bolagets sajt, sedan registret; se
    app/leads/orgnr_uppslag.py) och sparar det. Kastar aldrig: ett saknat
    org.nr får inte fälla researchen."""
    from ..leads.orgnr_uppslag import hitta_orgnr

    try:
        nr = await hitta_orgnr(rad.get("website"), rad.get("company_name"), rad.get("ort"))
        if nr:
            await storage.update_prospect(tenant_id, str(rad["id"]), orgnr=nr)
    except Exception:  # noqa: BLE001
        logger.exception("Org.nr kunde inte kompletteras för %s", rad.get("company_name"))


def _leverbarhet(rad: dict, result: dict, regler: dict) -> str | None:
    """None = leverbart, annars skälet (tratten). Antons krav 2026-10-01,
    kodat 2026-10-02 (plan del C): kvalificerat, över kundens tröskel, en
    NAMNGIVEN kontaktperson (Sebbes revidering 2026-10-07: rollen föredras
    men krävs inte — en namngiven anställd duger i sista hand), en
    kontaktväg (telefon eller arbetsmejl) och en lägesbeskrivning. Det är
    vad en körnings N räknar (INV-LEADS-N-001).

    Sebbes beslut 2026-10-07 (ersätter namn- och telefonkravet): kontakten
    som krävs är en kontaktmejl till bolaget som utkastet kan nå fram till
    (discovery.mottagare) — en namngiven person föredras, info@ duger, en
    telefon ensam räcker inte.

    Ett påfyllt lead (`pafylld`, Antons regel 2026-11-24, korning.py §
    Påfyllnaden) släpps förbi kvalificeringen och tröskeln men behåller sin
    riktiga bedömning, och mottagaren och lägesbeskrivningen gäller som för
    alla andra."""
    from ..leads.discovery import mottagare

    pafylld = bool(rad.get("pafylld"))
    if not pafylld and not result.get("qualified"):
        return (result.get("disqualifiers") or ["Uppfyllde inte kriterierna"])[0]
    if not pafylld and eskalering.under_troskel(regler, qualified=True, icp_fit=result.get("icp_fit")):
        # Tröskeln jämför träffsäkerheten (icp_fit), inte rangpoängen i
        # score_total (app/leads/rangpoang.py) — skälet ska citera samma tal.
        try:
            traff = round(float(result.get("icp_fit")) * 100)
        except (TypeError, ValueError):
            traff = result.get("score_total")
        return f"Under tröskeln: träffsäkerhet {traff} av {regler['kvalificeringstroskel']} krävda"
    if not mottagare(rad):
        return "Ingen kontaktmejl till bolaget"
    if not str(result.get("lagesbeskrivning") or rad.get("lagesbeskrivning") or "").strip():
        return "Ingen lägesbeskrivning"
    return None


#: Hur många gånger ett researchjobb som föll på modellens kvot (429) körs
#: om, och grundpausen före varje omkörning (se _ar_tillfallig_kvot).
KVOT_OMFORSOK = 3
KVOT_PAUS_S = 60.0


def _ar_tillfallig_kvot(fel: BaseException) -> bool:
    """429 från modellen som inte är kreditslut: kapaciteten är tillfälligt
    full och går över (2026-10-09: Vertex svarade 429 på nästan allt i
    flera minuter, och åtta researchjobb föll med 'Researchen misslyckades')."""
    led: BaseException | None = fel
    for _ in range(5):
        if led is None:
            return False
        if getattr(led, "status_code", None) == 429:
            return not ar_kreditslut(led)
        led = led.__cause__ or led.__context__
    return False


async def _run_batch_prospect(
    app_state, job_id: str, tenant: dict, *, prospect_id: str, scope: str,
    overrides: dict | None = None,
    is_test: bool = False,
    batch_id: str | None = None,
    kvotforsok: int = 0,
    #: "a"/"b" eller ett uppläggs id (körningens val); None = leadets förra
    #: utkasts upplägg, annars produktens.
    struktur: str | None = None,
    behall_autopilot: bool = False,
) -> None:
    run_research_step, run_outreach_draft = _valj_leads_kedja()
    omkor_efter_kvot = False
    utfall: dict = {"namn": "", "leverbar": False, "skal": "Researchen misslyckades."}

    storage = app_state.storage
    if scope == "utkast" and not batch_id:
        # Ett lead som redan fått ett mejl har en uppföljning, inte ett första
        # mejl, att skriva om (Sebbe 2026-10-31).
        from ..leads.follow_up_generator import uppfoljningstrad

        trad = await uppfoljningstrad(storage, tenant["tenant_id"], prospect_id)
        if trad is not None:
            await _run_uppfoljningsjobb(
                app_state, job_id, tenant, prospect_id=prospect_id, trad=trad, kvotforsok=kvotforsok,
                behall_autopilot=behall_autopilot,
            )
            return
    if batch_id and await _styrning(app_state, tenant["tenant_id"], batch_id) == "avbruten":
        await app_state.jobs.fail(job_id, AVBRUTEN_KORNING)
        await storage.set_leads_job_status(
            tenant["tenant_id"], job_id=job_id, status="failed", scope=scope,
            prospect_id=prospect_id, error=AVBRUTEN_KORNING,
        )
        await _rapportera_till_korning(
            app_state, tenant, batch_id, job_id=job_id, namn="", leverbar=False, skal=None,
            undersokt=False,
        )
        return
    # Ordningen i finally (INV-JOB-003): körningen räknar in barnet FÖRST,
    # sedan blir barnets liggarrad completed/failed, sist fyller motorn på.
    # Dör processen mellan stegen tar återtaget vid: rapporten är idempotent
    # per job_id, och ett återtaget barn som redan står completed väcker bara
    # körningen (se hantera_leads_jobb).
    slutstatus: str | None = None
    utkast_fel: str | None = None
    await app_state.jobs.start(job_id)
    await storage.set_leads_job_status(
        tenant["tenant_id"], job_id=job_id, status="processing", scope=scope, prospect_id=prospect_id
    )
    registrera_aktiv(job_id)
    skrap = sidhamtning.starta(storage, tenant["tenant_id"], tak=sidhamtning.RESEARCH_TAK, korning=batch_id or None)
    try:
        # `overrides` togs emot av funktionen men skickades aldrig vidare, så
        # varje jobb i batchen kördes mot den SPARADE ICP:n oavsett vad
        # formuläret angav — och svaret ekade ändå tillbaka överskrivningarna
        # som om de gällt. Ett tyst fel: utfallet såg rimligt ut, det svarade
        # bara på fel fråga.
        context_pack, missing = await build_context_pack(
            storage, tenant["tenant_id"], overrides=overrides
        )
        # Samma sammanslagna målgrupp som kontextpaketet, till kodgrinden för
        # storlek och bemanning (leads/kvalificeringsgrind.py). Utan den mätte
        # grinden mot den sparade ICP:n medan modellen läste formulärets.
        installningar = await storage.get_agent_settings(tenant["tenant_id"], agent_type="leads")
        korningens_icp = normalize_icp(_med_overrides(installningar.get("icp"), overrides) or {})
        # Skapa om bara utkastet (scope 'utkast', 2026-10-17): underlaget ur
        # leadets sparade research, ingen ny research och ingen ny bedömning
        # (app/leads/sparad_research.py). Ett bolag som aldrig researchats har
        # inget att skriva ur och får den vanliga kedjan; det har ingen
        # bedömning som kan gå förlorad.
        skriv = scope in ("research_and_draft", "utkast")
        # Ett påfyllt lead i en körning (korning.py § Påfyllnaden) är redan
        # researchat: utkastet skrivs ur den sparade researchen, och
        # bedömningen står kvar som den är.
        pafylld = bool(batch_id) and bool(
            (await storage.get_prospect(tenant["tenant_id"], prospect_id) or {}).get("pafylld")
        )
        sparad = (
            await sparad_research.las(storage, tenant["tenant_id"], prospect_id)
            if scope == "utkast" or pafylld
            else None
        )
        bara_utkast = sparad is not None
        if sparad is not None:
            result = dict(sparad)
        else:
            result = await run_research_step(
                storage,
                tenant["tenant_id"],
                prospect_id=prospect_id,
                tenant_name=tenant["tenant_name"],
                context_pack=context_pack,
                brief="",
                is_test=is_test,
                icp=korningens_icp,
            )
        result["onboarding_missing"] = list(missing)
        result["prospect_id"] = prospect_id

        # Leverbart (INV-LEADS-N-001, skärpt 2026-10-02): se _leverbarhet.
        _rad = await storage.get_prospect(tenant["tenant_id"], prospect_id) or {}
        _regler = eskalering.normalisera(installningar.get("eskalering"))
        utfall["namn"] = str(_rad.get("company_name") or "")
        _skal = _leverbarhet(_rad, result, _regler)
        if pafylld:
            # Grinden är redan passerad med flaggan; utkastet ska inte stoppas
            # av samma bortval igen.
            result.pop("stopped_early", None)
            if _skal:
                # Påfyllningen gick inte (ingen lägesbeskrivning, ingen
                # mottagare): märkningen tas bort, bolaget är ett bortval igen.
                await storage.spara_bedomning(
                    tenant["tenant_id"], prospect_id, bedomning={"pafylld": False, "pafylld_skal": ""}
                )
        if _skal:
            utfall["skal"] = _skal
        if _skal and not bara_utkast:
            # Ett bolag som inte är leverbart är inget lead: nivå C döljer det
            # för kunden (list_prospects), oavsett om skälet är kriterierna,
            # tröskeln eller kontakten. Ett rent utkastjobb bedömer inte om.
            await storage.spara_bedomning(
                tenant["tenant_id"], prospect_id,
                bedomning={"niva": "C", "qualified": False, "disqualifiers": [_skal]},
            )
        elif not _skal:
            utfall.update(leverbar=True, skal=None)
            # Org.nr till varje leverbart lead (Sebbe 2026-10-09: "all info
            # från bolagen som behövs hämtas vid körning"). Bolag ur den gamla
            # sökkedjan saknade det, och utan org.nr kunde ett lead från en
            # provkörning inte flyttas över och skickas.
            if not _rad.get("orgnr") and not bara_utkast:
                await _komplettera_orgnr(storage, tenant["tenant_id"], _rad)

        # Kundens eskaleringsregel (leads/eskalering.py). Här och inte i
        # researchstegen: då gäller den både V1 och V2, och ett utkast som
        # kunden själv begär för ett enskilt bolag stoppas inte — den som
        # klickar ÄR människan regeln lämnar över till.
        regler = eskalering.normalisera(installningar.get("eskalering"))
        if (
            scope == "research_and_draft"
            and not pafylld
            and not result.get("stopped_early")
            and eskalering.under_troskel(
                regler, qualified=bool(result.get("qualified")), icp_fit=result.get("icp_fit")
            )
        ):
            result["stopped_early"] = "under_troskel"

        if skriv and result.get("stopped_early"):
            # Grinden föll — bolaget kvalificerar inte, ligger under kundens
            # tröskel, eller saknar kontaktväg. Ett utkast är 4–7 LLM-anrop
            # till, för ett mejl som inte ska skickas automatiskt.
            if result["stopped_early"] == "inget_underlag":
                result["draft_note"] = (
                    "Hoppar över utkastet: bolagets sidor gick inte att hämta, så det finns "
                    "inget att bedöma eller skriva om."
                )
            elif result["stopped_early"] == "ej_kvalificerad":
                result["draft_note"] = "Hoppar över utkastet: bolaget uppfyller inte målgruppens kriterier."
            elif result["stopped_early"] == "under_troskel":
                result["draft_note"] = (
                    "Hoppar över utkastet: träffsäkerheten ligger under din tröskel på "
                    f"{regler['kvalificeringstroskel']} procent, så bolaget blir inget lead."
                )
            else:
                result["draft_note"] = (
                    "Hoppar över utkastet: ingen kontaktperson eller kontaktväg "
                    "hittades. Komplettera kontakten i registret och kör Processa om."
                )
        elif skriv and _skal:
            # Utkast skrivs bara för ett LEVERBART lead (_leverbarhet): en
            # kontaktmejl till bolaget (Sebbe 2026-10-07) och en
            # lägesbeskrivning. Kontrollen räknade förut bara in körningens
            # utfall, och ett bolag som stod som "bortvalt: ingen
            # kontaktperson med roll" fick ändå status Redo och ett utkast
            # till en funktionsadress (provkörningen 2026-10-05).
            result["draft_note"] = f"Research klar. Inget utkast: {_skal[:1].lower()}{_skal[1:].rstrip('.')}."
        elif skriv:
            prospect = await storage.get_prospect(tenant["tenant_id"], prospect_id) or {}
            email = prospect.get("contact_email")
            # Kontaktnivån (fallback-trappan, app/leads/discovery.py) följer
            # med i svaret oavsett utfall — UI:t och draft_note nedan ska
            # kunna säga ÄRLIGT vad kontakten faktiskt bygger på, inte bara
            # om ett utkast blev av eller inte.
            result["contact_name"] = prospect.get("contact_name")
            result["contact_role"] = prospect.get("contact_role")
            result["contact_level"] = prospect.get("contact_level")
            result["contact_form_url"] = prospect.get("contact_form_url")
            from ..leads.discovery import ar_saljadress, mottagare

            # Bolagets kontaktmejl: personens adress eller bolagets (Sebbes
            # beslut 2026-10-07), även på en annan domän när bolaget självt
            # publicerat den (Antons regel 13) — discovery.mottagare avgör.
            # En HR-, ekonomi- eller robotadress ger inget utkast.
            vd_epost = mottagare(prospect) if email else None
            if email and not vd_epost and ar_saljadress(email):
                email = None
            if email and not vd_epost:
                result["draft_note"] = (
                    "Research klar. Inget utkast: e-postadressen är ingen säljingång (HR, ekonomi eller automatisk)"
                    + (", ring i stället." if prospect.get("contact_phone") else ".")
                )
            elif email and not result.get("citat"):
                # Underlagsgolvet: utan ett enda ordagrant citat ur bolagets
                # egna sidor finns inget att öppna mejlet med, och utkastet blir
                # "Jag såg att ni ligger i Göteborg" (provkörningen 2026-10-05).
                result["draft_note"] = (
                    "Research klar. Inget utkast: för tunt underlag för ett personligt mejl. "
                    "Bolagets sidor sa för lite om verksamheten."
                )
            elif not email:
                # Kontaktformulär är inte en mottagare. Hoppa till nästa bolag.
                result["draft_note"] = (
                    "Research klar. Ingen arbetsadress hittades: leadet levereras "
                    "med telefon, ring kontaktpersonen."
                    if prospect.get("contact_phone")
                    else "Research klar. Hoppar över utkastet: inget arbetsmejl "
                    "hittades på bolagets sajt. Går vidare till nästa bolag."
                )
            else:
                try:
                    from ..leads.business_context import require_business_context

                    offer = await require_business_context(storage, tenant["tenant_id"])
                    thread = await storage.ensure_outreach_thread(
                        tenant["tenant_id"], prospect_id=prospect_id
                    )
                    # V1:s returdict bär inte company_summary/likely_pains på
                    # toppnivå — bara inbakade i final_output-JSON:en. Raden
                    # nedan serialiserade därför {null, null, null} i ett
                    # halvår utan att någon såg det (utkastet blev bara lite
                    # sämre, aldrig trasigt). final_output är fallbacken; V2
                    # lägger fälten på toppnivå och träffar dem direkt.
                    try:
                        ur_final = json.loads(result.get("final_output") or "{}")
                    except (TypeError, ValueError):
                        ur_final = {}
                    sammanfattning = json.dumps(
                        {
                            "company_summary": result.get("company_summary")
                            or ur_final.get("company_summary"),
                            "qualified": result.get("qualified"),
                            "likely_pains": result.get("likely_pains")
                            or ur_final.get("likely_pains"),
                            # Kallmejlets starkaste krok — vad som ändrats hos
                            # dem just nu. Saknades här (och i researchvyn) till
                            # 2026-09-04; se _utkastens_researchvy i
                            # leads_research_v2.py för mätningen som visade vad
                            # det kostade.
                            "trigger_events": result.get("trigger_events")
                            or ur_final.get("trigger_events"),
                            # Iris-profilen: VARFÖR bolaget valdes och vilken
                            # ingång kunden vill ha — plus mätta fakta om
                            # webbplatsen som utkastet får citera.
                            "motivering": result.get("motivering"),
                            "vinklar": result.get("vinklar"),
                            "uppfyllda_kriterier": result.get("uppfyllda_kriterier"),
                            "webbsignaler": result.get("webbsignaler"),
                            # Underlaget som gör mejlet personligt (2026-10-06).
                            "citat": (result.get("citat") or [])[:6],
                            "lagesbeskrivning": result.get("lagesbeskrivning"),
                            "mottagare": {
                                "namn": prospect.get("contact_name"),
                                "roll": prospect.get("contact_role"),
                            },
                            "vald_produkt": result.get("produkt"),
                            # Skälet till produktvalet (Anton 2026-11-07).
                            "tar_mest_tid": result.get("tar_mest_tid"),
                        },
                        ensure_ascii=False,
                    )
                    # Den valda produkten i stället för hela produktbeskrivningen:
                    # Snajps utkast räknade upp alla tre agenterna och erbjöd ingen.
                    vald = result.get("produkt")
                    erbjudande = (
                        f"{vald['namn']}: {vald['nytta']}\n{result.get('offer_summary') or ''}".strip()
                        if vald
                        else offer[:2000]
                    )
                    # Utkastets struktur (A/B, utkaststruktur.py): körningens val
                    # eller det uttryckliga valet i Processa om; utan val (Skapa om
                    # utkast) den struktur leadets förra utkast skrevs i, så att
                    # ett B-mejl inte tyst blir ett A-mejl.
                    struktur_nu = upplagg_modul.onskat(struktur) or await _forra_strukturen(
                        storage, tenant["tenant_id"], prospect_id
                    )
                    draft = await run_outreach_draft(
                        storage,
                        tenant["tenant_id"],
                        thread_id=thread["id"],
                        prospect_email=vd_epost,
                        tenant_name=tenant["tenant_name"],
                        company_name=prospect.get("company_name") or "",
                        offer_summary=erbjudande,
                        context_pack=context_pack,
                        brief="",
                        research_summary=sammanfattning,
                        # Grundningsgrindens belägg (INV-GROUND-001). Skickades
                        # aldrig i batch-vägen — direktvägen gjorde det — så
                        # build_permitted_facts saknade researchcitaten här.
                        research_evidence=tuple(result.get("research_evidence") or ()),
                        is_test=is_test,
                        struktur=struktur_nu,
                    )
                    # `queued` är utkaststegets eget besked, inte en konstant:
                    # ett utkast som faktagrinden eller utdatakontraktet stoppade
                    # stod här som köat (verifieringen 2026-10-07 läste "3 köade"
                    # ur jobbresultaten medan granskningskön var tom).
                    koad = bool(draft.get("queued"))
                    result["draft"] = {
                        "subject": draft.get("subject"),
                        "queued": koad,
                    }
                    if not koad:
                        result["draft_note"] = (
                            "Research klar, men utkastet stoppades före kön: "
                            + (draft.get("escalation_reason") or _FEL_UTKAST)
                        )
                except MissingBusinessContextError as fel:
                    result["draft_note"] = str(fel)
                    if fel.kod:  # ytan översätter koden (lib/leads/suite.ts)
                        result["draft_note_kod"] = fel.kod
                except Exception as fel:  # noqa: BLE001 — researchen är klar, utkastet är bonus
                    # Researchen är sparad, så jobbet blir completed — men
                    # anteckningen bar tidigare f"...: {fel}", alltså
                    # leverantörens råa engelska JSON rakt in i kundens
                    # jobbruta, och ett kreditslut i utkaststeget larmade
                    # ingen. Nu: ärlig kvottext + larm, annars en fast mening.
                    logger.exception("Utkastet i leads-jobb %s kunde inte skrivas", job_id)
                    await _larma_vid_kreditslut(app_state, tenant["tenant_id"], fel)
                    result["draft_note"] = (
                        "Research klar, men utkastet kunde inte skrivas: "
                        + (kundtext_for(fel) or _FEL_UTKAST)
                    )

        # Utfallet följer med jobbposten: dör processen mellan complete() och
        # rapporten nedan (rapporten väntar på körningens lås, som en sökrunda
        # kan hålla i minuter) slutför återtaget bokföringen ur posten i
        # stället för att lämna körningen väntande på ett barn som aldrig
        # rapporterar (1fdbcf8e, 2026-10-06: 2 av 3 leads, stod still).
        if scope == "research_and_draft" and utfall.get("leverbar") and not (result.get("draft") or {}).get("queued"):
            # Levererat = komplett underlag OCH ett utkast i kön (Anton
            # 2026-10-15: "vi slutar inte förrän vi levererat det beställda
            # antalet PROCESSADE leads MED komplett underlag och utkast").
            # Förut räknades ett lead när researchen passerat, och 11 av 200
            # stod utan utkast i körningarna samma natt; körningen letar nu
            # vidare i stället.
            utfall.update(leverbar=False, skal=str(result.get("draft_note") or "Utkastet blev inte av.")[:240])
        result["_korningsutfall"] = {**utfall, "skrap": skrap.som_dict()}
        if scope == "utkast" and not (result.get("draft") or {}).get("queued"):
            # Skälet står kvar i liggaren och visas på raden efter en omladdning
            # (storage.utkastjobb_lage).
            utkast_fel = str(result.get("draft_note") or _FEL_UTKAST)[:500]
        await app_state.jobs.complete(job_id, result)
        slutstatus = "completed"
    except Exception as error:  # noqa: BLE001 — ett trasigt prospekt fäller inte batchen
        if _ar_tillfallig_kvot(error) and kvotforsok < KVOT_OMFORSOK:
            # Inget utfall än: bolaget står kvar i research och körningen
            # väntar på det. Jobbet behåller sin plats och sitt hjärtslag i
            # kön, så en deploy under pausen tar upp det som vanligt.
            logger.warning(
                "Leads-jobb %s föll på modellens kvot (429); körs om (försök %d av %d).",
                job_id, kvotforsok + 1, KVOT_OMFORSOK,
            )
            omkor_efter_kvot = True
        else:
            logger.exception("Leads-jobb %s (prospekt %s) misslyckades", job_id, prospect_id)
            await _larma_vid_kreditslut(app_state, tenant["tenant_id"], error)
            # Kvotklassens text står ensam: prospekt-id:t framför en mening om
            # att AI-kapaciteten är slut säger kunden ingenting, och
            # kreditslutet gäller alla prospekt lika.
            kundtext = kundtext_for(error)
            await app_state.jobs.fail(
                job_id, kundtext or f"Prospekt {prospect_id}: {_jobbfeltext(error)}"
            )
            slutstatus = "failed"
    finally:
        avregistrera_aktiv(job_id)
    if omkor_efter_kvot:
        import random

        await asyncio.sleep(KVOT_PAUS_S * (kvotforsok + 1) + random.uniform(0, 30))
        await _run_batch_prospect(
            app_state, job_id, tenant, prospect_id=prospect_id, scope=scope, overrides=overrides,
            is_test=is_test, batch_id=batch_id, kvotforsok=kvotforsok + 1, struktur=struktur,
            behall_autopilot=behall_autopilot,
        )
        return
    # Här och inte i finally: avbröts tasken (deploy, SIGTERM) finns inget
    # utfall att rapportera. Förr rapporterades då "Researchen misslyckades"
    # och återtaget rapporterade en gång till, så `pagaende` räknades ned två
    # gånger för samma barn.
    if slutstatus is not None:
        if batch_id:
            await _rapportera_till_korning(
                app_state,
                tenant,
                batch_id,
                job_id=job_id,
                fyll=False,
                namn=utfall["namn"],
                leverbar=utfall["leverbar"],
                skal=utfall["skal"],
                skrap=skrap.som_dict(),
            )
        await storage.set_leads_job_status(
            tenant["tenant_id"], job_id=job_id, status=slutstatus, scope=scope, prospect_id=prospect_id,
            error=utkast_fel,
        )
        if batch_id:
            await _vacka_korning(app_state, tenant, batch_id)


#: Utfallet när en uppföljning inte blev omskriven, per skäl ur generatorn.
_UPPFOLJNING_EJ = {
    "avslutad": "Ingen ny uppföljning: leadet har svarat, är avslutat eller arkiverat.",
    "sekvensen_klar": "Ingen ny uppföljning: tråden har fått alla sina uppföljningar.",
    "vilande_produkt": "Ingen ny uppföljning: tråden sålde en produkt som inte säljs nu.",
}


async def _run_uppfoljningsjobb(
    app_state, job_id: str, tenant: dict, *, prospect_id: str, trad: dict, kvotforsok: int = 0,
    behall_autopilot: bool = False,
) -> None:
    """Skapa om utkast för ett lead som redan fått ett mejl: den väntande
    uppföljningen skrivs om med kundens erbjudande (follow_up_generator.
    skriv_om_uppfoljning). Samma liggare och jobbpost som ett utkastjobb, så
    förloppet och utfallet syns på leadets rad även efter en omladdning."""
    from ..leads.follow_up_generator import skriv_om_uppfoljning

    storage = app_state.storage
    tenant_id = tenant["tenant_id"]
    slutstatus: str | None = None
    utkast_fel: str | None = None
    omkor_efter_kvot = False
    await app_state.jobs.start(job_id)
    await storage.set_leads_job_status(
        tenant_id, job_id=job_id, status="processing", scope="utkast", prospect_id=prospect_id
    )
    registrera_aktiv(job_id)
    try:
        context_pack, _missing = await build_context_pack(storage, tenant_id)
        rad = await skriv_om_uppfoljning(
            storage, tenant_id, trad, tenant_name=tenant["tenant_name"], context_pack=context_pack
        )
        result: dict = {
            "prospect_id": prospect_id,
            "uppfoljning": True,
            "produkt": rad.get("produkt"),
            "draft": {"subject": rad.get("subject"), "queued": bool(rad.get("queued"))},
        }
        if rad.get("queued") and not behall_autopilot:
            # Kunden följer upp det här leadet själv: autopiloten skriver inga
            # fler uppföljningar i tråden (Antons beslut 2026-11-30, dagstak.py).
            # Undantaget är en omskrivning av kön, som bara byter texten.
            from ..leads import dagstak

            try:
                await dagstak.markera_manuell(storage, tenant_id, thread_id=str(trad["id"]), prospect_id=prospect_id)
            except Exception:  # noqa: BLE001 — markören får aldrig fälla ett skrivet utkast
                logger.exception("Kunde inte markera tråd %s som följd upp av kunden.", trad.get("id"))
        if not rad.get("queued"):
            stoppad = rad.get("stoppad") or {}
            # Påståendena faktagrinden fällde står i beskedet, som i första
            # mejlets kedja, så att skälet syns på leadets rad.
            ostodda = ", ".join(str(p) for p in [*(stoppad.get("grounding") or []), *(stoppad.get("gissningar") or [])])
            result["draft_note"] = _UPPFOLJNING_EJ.get(str(rad.get("hoppad"))) or (
                "Uppföljningen stoppades före kön av faktagrinden"
                + (f" ({ostodda[:300]})" if ostodda else "")
                + "; den tidigare står kvar."
                if stoppad
                else _FEL_UTKAST
            )
            result["stoppad"] = stoppad or None
            utkast_fel = result["draft_note"][:500]
        await app_state.jobs.complete(job_id, result)
        slutstatus = "completed"
    except Exception as error:  # noqa: BLE001 — ett trasigt lead fäller inte de andra
        if _ar_tillfallig_kvot(error) and kvotforsok < KVOT_OMFORSOK:
            logger.warning("Uppföljningsjobb %s föll på modellens kvot (429); körs om.", job_id)
            omkor_efter_kvot = True
        else:
            logger.exception("Uppföljningsjobb %s (prospekt %s) misslyckades", job_id, prospect_id)
            await _larma_vid_kreditslut(app_state, tenant_id, error)
            await app_state.jobs.fail(job_id, kundtext_for(error) or _FEL_UTKAST)
            slutstatus = "failed"
    finally:
        avregistrera_aktiv(job_id)
    if omkor_efter_kvot:
        import random

        await asyncio.sleep(KVOT_PAUS_S * (kvotforsok + 1) + random.uniform(0, 30))
        await _run_batch_prospect(
            app_state, job_id, tenant, prospect_id=prospect_id, scope="utkast", kvotforsok=kvotforsok + 1,
            behall_autopilot=behall_autopilot,
        )
        return
    if slutstatus is not None:
        await storage.set_leads_job_status(
            tenant_id, job_id=job_id, status=slutstatus, scope="utkast", prospect_id=prospect_id,
            error=utkast_fel,
        )


def _fas(scope: str) -> str:
    return "skriver" if scope == "utkast" else "research"


@router.post("/api/leads/prospects/processa-om", status_code=202)
async def processa_om(
    request: Request, payload: ProcessaOmRequest, tenant: dict = Depends(require_tenant)
) -> dict:
    """Kör om research (och ev. utkast) för valda, REDAN SPARADE prospekt.

    Skapar inga nya rader. Samma jobbkö som batch-research, så proxyns
    9-sekundersgräns inte träffar LLM-körningen.

    `ersatt` (Skapa om utkast, 2026-10-08): leadets väntande utkast ställs in
    och kasseras innan jobbet köas. Ett lead som redan fått ett mejl hoppas
    över — ett nytt första mejl i ett pågående samtal är fel mejl — utom med
    `scope="utkast"` när en uppföljning väntar på granskning: den skrivs om
    (2026-10-31).

    `scope="utkast"` (2026-10-17): bara utkastet skrivs om, ur leadets
    sparade research. Researchen körs inte om, så bedömningen står kvar: när
    Snajps utkast skrevs om med full research 2026-10-16 föll 23 av 104 leads
    till nivå C. Ersätter alltid det väntande utkastet.
    """
    from ..leads.scheduler import avbryt_utskick_for_prospekt

    _require_live_llm()
    storage = request.app.state.storage
    tenant_id = tenant["tenant_id"]
    await _kraev_leads_budget(storage, tenant_id)
    hittade: list[dict] = []
    for pid in dict.fromkeys(payload.prospect_ids):
        # Ett felformat id är ett id som inte finns (deps.kraev_uuid): hoppas
        # över i stället för att Postgres kastar och hela anropet blir 500
        # (ett id med radslut i 2026-10-12:s omkörning).
        try:
            uuid.UUID(str(pid))
        except (ValueError, AttributeError, TypeError):
            continue
        rad = await storage.get_prospect(tenant_id, pid)
        if rad:
            hittade.append(rad)
    if not hittade:
        raise HTTPException(status_code=404, detail="Inga av de valda prospekten finns.")
    # Redan i research (köat eller körs) köas inte igen: ett andra klick, eller
    # ett nytt urval som överlappade det förra, gav samma lead två jobb och två
    # utkast i samma tråd (development 2026-10-08, anropen 15:39:58 och 15:40:25).
    pagar = await storage.list_prospekt_i_research(tenant_id)
    # Ett utkast som redan skrivs räknas också: två jobb hade gett två utkast.
    pagar |= {pid for pid, j in (await storage.utkastjobb_lage(tenant_id)).items()
              if j.get("status") in ("queued", "processing")}
    pagar_redan = [str(p["id"]) for p in hittade if str(p["id"]) in pagar]
    hittade = [p for p in hittade if str(p["id"]) not in pagar]
    if not hittade:
        return {
            "jobs": [], "scope": payload.scope, "count": 0, "fase": _fas(payload.scope),
            "hoppade_over": [], "pagar_redan": pagar_redan,
        }
    hoppade: list[str] = []
    # Ett rent utkastjobb ersätter alltid leadets väntande utkast.
    if payload.ersatt or payload.scope == "utkast":
        lagen = await storage.utkast_lagen(tenant_id)
        skickade = {str(p["id"]) for p in hittade if (lagen.get(str(p["id"])) or {}).get("antal_skickade")}
        # Sebbe 2026-10-31: ett lead som redan fått ett mejl och har en
        # uppföljning som väntar på granskning får den omskriven av jobbet
        # (_run_uppfoljningsjobb). Den gamla ställs in först när den nya är
        # klar, inte här. Övriga leads med ett skickat mejl hoppas över.
        uppfoljningar = {
            pid for pid in skickade
            if payload.scope == "utkast" and (lagen.get(pid) or {}).get("ko_status") == "awaiting_review"
        }
        hoppade = [pid for pid in (str(p["id"]) for p in hittade) if pid in skickade - uppfoljningar]
        hittade = [p for p in hittade if str(p["id"]) not in hoppade]
        for p in hittade:
            if str(p["id"]) not in uppfoljningar:
                await avbryt_utskick_for_prospekt(storage, tenant_id, str(p["id"]))
        if not hittade:
            return {
                "jobs": [], "scope": payload.scope, "count": 0, "fase": _fas(payload.scope),
                "hoppade_over": hoppade, "pagar_redan": pagar_redan,
            }
    jobs = await _lagg_prospektjobb(
        request.app.state,
        tenant,
        hittade,
        scope=payload.scope,
        overrides=None,
        is_test=payload.is_test,
        limit=len(hittade),
        struktur=payload.struktur,
        behall_autopilot=payload.behall_autopilot,
    )
    return {
        "jobs": jobs,
        "scope": payload.scope,
        "count": len(jobs),
        "fase": _fas(payload.scope),
        "hoppade_over": hoppade,
        "pagar_redan": pagar_redan,
    }


# -- Leadslistor (tillägget 'leadlists', migration 060) ---------------------


@router.post("/api/leads/listor", status_code=202)
async def bestall_leadslista(
    request: Request, payload: LeadsListaRequest, tenant: dict = Depends(require_tenant)
) -> dict:
    """Beställer en leadslista: volymkörning via discovery-federationen,
    ingen research-kedja, inga utkast, ingen sändning (INV-SEC-004 — jobbet
    har inget sändverktyg alls).

    Addon-grinden ('leadlists' på workspace-raden) ligger i Next-appen som
    för övriga tillägg; här grindar budgeten (samma som batch) och
    require_tenant. ICP:t fryses på listraden vid beställningen så
    resultatet alltid kan granskas mot det som faktiskt beställdes.
    """
    _require_live_llm()
    storage = request.app.state.storage

    settings_rad = await storage.get_agent_settings(tenant["tenant_id"], agent_type="leads")
    overrides = (
        payload.overrides.model_dump(exclude_none=True)
        if payload.overrides and payload.overrides.har_nagot()
        else None
    )
    icp = normalize_icp(_med_overrides(settings_rad.get("icp"), overrides) or {})
    # Grinden står EFTER sammanslagningen: formulärets överskrivningar (t.ex.
    # must_have=[titeln]) räknas, inte bara den sparade ICP:n. Utan den
    # beställdes en lista på en tom målgrupp, discovery sökte på ingenting
    # och kunden fick en "fel"-lista minuter senare i stället för ett tydligt
    # nej direkt — och en budget-dragning för en körning som inte kunde lyckas.
    if not _har_sokbar_malgrupp(icp):
        raise HTTPException(status_code=422, detail=_FEL_INGEN_MALGRUPP_LISTA)
    # Testläget (app/testlage.py): högst MAX_RADER rader (422 testlage_max)
    # och en av dagens DAGSTAK platser (429 testlage_dagstak). Budgeten först,
    # så att en avvisning där inte äter en plats.
    slug = testlage.slug_ur(tenant)
    if await testlage.ar_testlage(storage, tenant["tenant_id"], slug=slug):
        testlage.kraev_inom_gransen(slag="lista", antal=payload.antal)
    await _kraev_leads_budget(storage, tenant["tenant_id"])
    plats = await testlage.forbered_start(storage, tenant["tenant_id"], slag="lista", antal=payload.antal, slug=slug)

    # Allt fram till att listjobbet ligger i kön: faller något släpps platsen.
    try:
        lista = await storage.create_lead_list(
            tenant["tenant_id"],
            titel=payload.titel,
            icp=icp,
            antal=payload.antal,
            is_test=payload.is_test,
            # "Beställ leads-lista" (migration 105): raderna landar i säljlistan,
            # inte under "Dina listor".
            kalla="saljlista" if payload.mal == "saljlista" else "sok",
        )
        job_id = await request.app.state.jobs.create(tenant_id=tenant["tenant_id"], status="queued")
        await storage.set_leads_job_status(
            tenant["tenant_id"], job_id=job_id, status="queued", scope="lista", is_test=payload.is_test
        )
        post = {
            "kind": "lista",
            "job_id": job_id,
            "tenant_id": tenant["tenant_id"],
            "tenant_name": tenant["tenant_name"],
            "list_id": lista["id"],
            "is_test": payload.is_test,
        }
        leadsstrom = getattr(request.app.state, "leadsstrom", None)
        if leadsstrom is not None:
            await leadsstrom.enqueue(post)
        else:
            asyncio.create_task(omfang.bakgrund(_run_list_job(request.app.state, post)))
    except BaseException:
        await testlage.slapp_korning(storage, tenant["tenant_id"], plats)
        raise
    return {"list_id": lista["id"], "job_id": job_id, "status": "bestalld"}


#: Kolumner som följer med när en rad kopieras in i en kombinerad lista.
#: Importens avtalsslut och extra (152) följer med: samma kund, egna listor.
_LISTRADSFALT = (
    "item_typ", "company_name", "website", "ort", "contact_name", "contact_role",
    "contact_email", "contact_level", "contact_phone", "orgnr", "source_name",
    "source_url", "signal", "signal_detalj", "avtalsslut", "extra",
)


def _har_kontaktvag(rad: dict, filter: str) -> bool:
    tel, mejl = bool(rad.get("contact_phone")), bool(rad.get("contact_email"))
    return {"alla": True, "telefon": tel, "mejl": mejl, "bada": tel and mejl}[filter]


def _dedupnyckel(rad: dict) -> str:
    """orgnr när det finns (migration 081), annars bolagsnamnet casefold:
    samma bolag i två listor ska bli EN rad i den kombinerade."""
    orgnr = "".join(ch for ch in str(rad.get("orgnr") or "") if ch.isdigit())
    return f"orgnr:{orgnr}" if orgnr else f"namn:{str(rad.get('company_name') or '').casefold().strip()}"


_FEL_CRM_LISTA = "En CRM-kundlista är kundens befintliga kunder. Den prospekteras inte och kombineras inte."
_FEL_SALJLISTA_LISTA = "Den här körningens rader ligger i säljlistan. Listan lyfts inte till Iris och kombineras inte."


def saljlista_kvalificerade(rader: list[dict], *, titel: str) -> list[dict]:
    """Raderna som får ligga i säljlistan: ALLA kolumner kalkylarket kräver
    (Sebbe 2026-10-06 — orgnr, kontaktperson, kontaktnummer, kontaktmail;
    namn förstås). En rad som saknar något är inte relevant nog och blir
    kvar i den dolda listan i stället. Ren funktion, testad för sig."""
    ut: list[dict] = []
    for rad in rader:
        falt = {
            "foretagsnamn": str(rad.get("company_name") or "").strip(),
            "orgnr": str(rad.get("orgnr") or "").strip(),
            "kontaktperson": str(rad.get("contact_name") or "").strip(),
            "kontaktnummer": str(rad.get("contact_phone") or "").strip(),
            "kontaktmail": str(rad.get("contact_email") or "").strip(),
        }
        if not all(falt.values()):
            continue
        detalj = str(rad.get("signal_detalj") or "").strip()
        falt["anteckningar"] = f"Ur beställningen ”{titel}”." + (f" {detalj}" if detalj else "")
        ut.append(falt)
    return ut


def _kraev_ej_crm(lista: dict) -> None:
    """CRM-kundlistan (migration 098) finns för att UTESLUTA bolag, inte för
    att bearbeta dem: den lyfts aldrig till Iris eller in i en annan lista.
    Samma sak gäller en säljlistebeställning (105): raderna bor i säljlistan."""
    if lista.get("kalla") == "crm":
        raise HTTPException(status_code=409, detail=_FEL_CRM_LISTA)
    if lista.get("kalla") == "saljlista":
        raise HTTPException(status_code=409, detail=_FEL_SALJLISTA_LISTA)


@router.post("/api/leads/listor/kombinera", status_code=201)
async def kombinera_leadslistor(
    request: Request, payload: KombineraListorRequest, tenant: dict = Depends(require_tenant)
) -> dict:
    """Bygger en skräddarsydd lista ur flera färdiga (migration 082). Ingen
    sökning, ingen LLM, ingen budgetdragning: bara kopiering med dedup och
    filter. Källistorna står orörda. 404 om någon källa saknas, 409 om någon
    inte är klar, 422 om filtret inte lämnar en enda rad."""
    storage = request.app.state.storage
    tenant_id = tenant["tenant_id"]
    kallor: list[dict] = []
    for lid in payload.list_ids:
        kraev_uuid(lid, "listan")
        lista = await storage.get_lead_list(tenant_id, lid)
        if not lista:
            raise HTTPException(status_code=404, detail="En av källistorna finns inte.")
        if lista.get("status") != "klar":
            raise HTTPException(status_code=409, detail=f"Listan {lista['titel']!r} är inte klar än.")
        _kraev_ej_crm(lista)
        kallor.append(lista)

    rader: list[dict] = []
    sedda: set[str] = set()
    dubbletter = 0
    for kalla in kallor:
        for rad in await storage.list_lead_list_items(tenant_id, kalla["id"]):
            if not _har_kontaktvag(rad, payload.kontaktfilter):
                continue
            nyckel = _dedupnyckel(rad)
            if nyckel in sedda:
                dubbletter += 1
                continue
            sedda.add(nyckel)
            rader.append(rad)
    if not rader:
        raise HTTPException(status_code=422, detail="Inga rader matchade filtret i de valda listorna.")

    # ICP:n på den kombinerade listan är unionen av källornas, så vyn kan visa
    # branscher och orter utan att läsa källistorna.
    icp: dict = {}
    for kalla in kallor:
        for f, v in (kalla.get("icp") or {}).items():
            if isinstance(v, list):
                icp.setdefault(f, [])
                icp[f] += [x for x in v if x not in icp[f]]
            elif f not in icp:
                icp[f] = v
    ny = await storage.create_lead_list(
        tenant_id,
        titel=payload.titel,
        icp=icp,
        # ponytail: antal är check-begränsat 1–200; en kombinerad lista kan
        # bära fler rader än så, kolumnen säger då taket, item_count sanningen.
        antal=min(len(rader), 200),
        is_test=any(bool(k.get("is_test")) for k in kallor),
        kalla="kombinerad",
        kallistor=[k["id"] for k in kallor],
        kontaktfilter=payload.kontaktfilter,
    )
    nya: list[dict] = []
    for rad in rader:
        nya.append(
            await storage.add_lead_list_item(
                tenant_id, list_id=ny["id"], **{f: rad.get(f) for f in _LISTRADSFALT}
            )
        )
    await storage.set_lead_list_status(tenant_id, ny["id"], status="klar")
    ny["status"] = "klar"
    from ..leads import webbpool

    # Raderna bär källans source_name, så att GET /listor/{id} känner igen
    # en webbpoolsrad även i den kombinerade listan (SEC-03).
    far_se_nya = await webbpool.far_se(storage, tenant_id)
    drift = await har_adminbevis(request, tenant)
    nya = [webbpool.listrad_for_kund(r, None, far_se_nya, drift) for r in nya]
    return {"list": ny, "items": nya, "dubbletter_bort": dubbletter}


@router.get("/api/leads/listor")
async def lista_leadslistor(request: Request, tenant: dict = Depends(require_tenant)) -> dict:
    # Lat städning FÖRE läsningen: en lista som hängt sedan en krasch ska
    # visas med sitt ärliga fel, inte som "byggs" med skräprader.
    await _stada_lat(request.app.state, tenant["tenant_id"])
    from ..leads import webbpool

    storage = request.app.state.storage
    listor = await storage.list_lead_lists(tenant["tenant_id"])
    # En skyddad uteslutningslista (migration 200) har inga rader i
    # lead_list_items: antalet bolag räknas ur summorna.
    if any(l.get("skyddad") for l in listor):
        antal = await storage.rakna_uteslutningssummor(tenant["tenant_id"])
        listor = [{**l, "item_count": antal.get(str(l["id"]), 0)} if l.get("skyddad") else l for l in listor]
    # En webbpoolslistas källa röjer poolen (CLAUDE.md, webbplatsbedömningen är hemlig).
    if not await webbpool.far_se(storage, tenant["tenant_id"]):
        listor = [webbpool.dolj_lista(l) for l in listor]
    return {"lists": listor}


@router.get("/api/leads/listor/{list_id}")
async def hamta_leadslista(
    request: Request, list_id: str, tenant: dict = Depends(require_tenant)
) -> dict:
    kraev_uuid(list_id, "listan")
    storage = request.app.state.storage
    await _stada_lat(request.app.state, tenant["tenant_id"])
    lista = await storage.get_lead_list(tenant["tenant_id"], list_id)
    if not lista:
        raise HTTPException(status_code=404, detail="Listan finns inte.")
    from ..leads import webbpool

    items = await storage.list_lead_list_items(tenant["tenant_id"], list_id)
    far_se_webb = await webbpool.far_se(storage, tenant["tenant_id"])
    drift = await har_adminbevis(request, tenant)
    items = [webbpool.listrad_for_kund(i, lista, far_se_webb, drift) for i in items]
    # Radens lead (migration 110): utkaststatusen ur samma härledning som
    # Iris-tabellen, så att listan visar samma läge som ett Iris-lead.
    kopplade = [str(i["prospect_id"]) for i in items if i.get("prospect_id")]
    if kopplade:
        nu = datetime.now(timezone.utc)
        lagen = utkaststatus.per_prospekt(
            await storage.utkast_lagen(tenant["tenant_id"]), kopplade, now=nu,
            # Listornas bolag står först i kön (de äldsta utkasten): samma
            # sändtid som Iris-listan och Skickat visar (leads/sandplan.py).
            plan=await sandplan.for_kund(storage, tenant["tenant_id"], now=nu),
        )
        items = [
            {**i, "utkast_status": lagen.get(str(i["prospect_id"]))} if i.get("prospect_id") else i
            for i in items
        ]
    lista = await _uppdatera_utkastforlopp(storage, tenant["tenant_id"], lista)
    return {"list": lista if far_se_webb else webbpool.dolj_lista(lista), "items": items}


async def _uppdatera_utkastforlopp(storage, tenant_id: str, lista: dict) -> dict:
    """Skapa utkast-förloppet läses ur körningen (liggaren) varje gång listan
    hämtas, och skrivs tillbaka när körningen är klar. Kastar aldrig."""
    p = lista.get("processering") or {}
    if p.get("typ") != "utkast" or p.get("status") != "pagar" or not p.get("job_id"):
        return lista
    try:
        rad = await storage.get_leads_korning(tenant_id, p["job_id"])
    except Exception:  # noqa: BLE001
        logger.exception("Kunde inte läsa listans utkastkörning %s", p.get("job_id"))
        return lista
    k = (rad or {}).get("korning") or {}
    ny = {**p, "klara": int(k.get("undersokta") or 0), "levererade": int(k.get("levererade") or 0)}
    if k.get("klar") or (rad or {}).get("status") in ("completed", "failed"):
        ny.update(status="klar" if (rad or {}).get("status") != "failed" else "fallen",
                  klar_at=datetime.now(timezone.utc).isoformat(), sammanfattning=k.get("sammanfattning"))
    if ny != p and not granskarsession.endast_lasning():
        # Granskarens session (uppgift 2.1) ser förloppet men skriver inte tillbaka det.
        await storage.satt_listprocessering(tenant_id, lista["id"], ny)
    return {**lista, "processering": ny}


#: Art. 14-grunden för en listträff som blir prospekt: raden kom ur publika
#: källor (platsannons, nyhet, bolagets egen sajt) och bär källänken vidare.
_LAGLIG_GRUND_LISTKALLA = (
    "Berättigat intresse för B2B-prospektering; uppgiften hämtad ur en "
    "publik källa (GDPR art. 6.1 f), källänk bevarad."
)

#: source_name (discovery-federationens ursprung) → prospect_sources
#: check-villkor (migration 010). Okänt ursprung faller till 'other' —
#: aldrig till en mer specifik typ än belägget bär.
_LISTKALLA_TILL_SOURCE_TYPE = {
    "merinfo": "business_register",
    "allabolag": "business_register",
    "jobtech": "job_signal",
    "nyheter": "public_news",
    "rss": "public_news",
}


@router.post("/api/leads/listor/{list_id}/items/{item_id}/prospekt")
async def listrad_till_prospekt(
    request: Request,
    list_id: str,
    item_id: str,
    tenant: dict = Depends(require_tenant),
) -> dict:
    """Lyfter EN listrad in i prospektregistret — vägen från leadslista till
    Email studio.

    Hela poängen är återbruk: ett prospekt har redan utkastkedjan
    (`POST /leads/outreach/draft`), granskningskön, godkännandet och
    sändvägen. Listan behöver därför ingen egen mejlpipeline — bara den här
    bron. INV-SEC-004 består: list-JOBBET har fortfarande inget sändverktyg;
    det som kan mejlas är prospektet, efter människans godkännande, precis
    som alla andra prospekt.

    LLM-fri med flit: befordran kostar ingenting och kan köras på hela
    listan. Utkastet (som kostar) skapas först när kunden öppnar bolaget.

    Dedupe mot registret på bolagsnamn (casefold) — samma jämförelse som
    batchens uteslutningsmängd i `_samla_korningens_prospekt`. En rad som
    redan finns återanvänds i stället för att dubbleras; svaret säger vilket
    via `skapad`, så knappen kan köras om utan att fråga.

    Origin följer listan: en testlistas rader blir `origin='test'` (skyddade
    av send-guardens spärr noll), en riktig listas blir `'import'` — samma
    värde som migration 039 reserverade för exakt den här klassen av inflöde.
    """
    kraev_uuid(list_id, "listan")
    kraev_uuid(item_id, "raden")
    tenant_id = tenant["tenant_id"]
    storage = request.app.state.storage

    lista = await storage.get_lead_list(tenant_id, list_id)
    if not lista:
        raise HTTPException(status_code=404, detail="Listan finns inte.")
    rad = next(
        (
            r
            for r in await storage.list_lead_list_items(tenant_id, list_id, med_flyttade=True)
            if str(r.get("id")) == item_id
        ),
        None,
    )
    if rad is None:
        raise HTTPException(status_code=404, detail="Raden finns inte i listan.")
    _kraev_ej_crm(lista)

    prospect, skapad = await _befordra_listrad(storage, tenant_id, lista, rad)
    return {"prospect": await _utan_dold_bedomning(request, tenant, prospect), "skapad": skapad}


def _listans_origin(lista: dict) -> str:
    """Härkomsten för en listas rader: 'test' skyddas av spärr noll, en
    CSV-import blir 'import', allt annat 'lista' (migration 086)."""
    if lista.get("is_test"):
        return "test"
    return "import" if lista.get("kalla") == "import" else "lista"


class UtanforInsyn(HTTPException):
    """Listradens bolag är redan ett lead utanför den inloggades insyn."""

    def __init__(self) -> None:
        super().__init__(status_code=409, detail={
            "code": "utanfor_insyn",
            "message": "The company is already a lead outside your access. Ask an owner or admin.",
            "meddelande": "Bolaget är redan ett lead utanför din insyn. Be en ägare eller admin.",
        })


async def _befordra_listrad(storage, tenant_id: str, lista: dict, rad: dict) -> tuple[dict, bool]:
    """Listrad → prospekt. Telefon och orgnr (migration 081) följer med via
    profil-allowlisten. Returnerar (prospekt, skapad). 422 om raden saknar
    bolagsnamn.

    Ett bolag, ett ställe (Antons krav 2026-10-08): create_prospect
    returnerar ett befintligt prospekt för samma bolag (org.nr, annars namnet
    utan bolagsform), och raden märks flyttad så att listan inte visar
    bolaget en gång till."""
    from ..leads import webbpool

    namn = (rad.get("company_name") or "").strip()
    if not namn:
        raise HTTPException(status_code=422, detail="Raden saknar bolagsnamn.")

    prospect = await storage.create_prospect(
        tenant_id,
        company_name=namn,
        contact_name=rad.get("contact_name"),
        contact_email=rad.get("contact_email"),
        origin=_listans_origin(lista),
        profil={
            k: rad[k]
            for k in ("website", "ort", "contact_role", "contact_level", "contact_phone", "orgnr", "postnr", "lan")
            if rad.get(k) is not None
        },
    )
    if prospect.get("utanfor_omfang"):
        # Bolaget är redan ett lead utanför den inloggades insyn (granskningen
        # S2): dubblettkontrollen ser hela kunden, men säljaren får inte veta
        # vilket lead det är.
        raise UtanforInsyn()
    if (
        isinstance(rad.get("webbrevision"), dict)
        and not prospect.get("fanns_redan")
        # Bara hos en kund som får se bedömningen (CLAUDE.md 2026-10-08).
        and await webbpool.far_se(storage, tenant_id)
    ):
        # Webbpoolens sidkritik följer med till Iris (plan 2026-10-08), så att
        # researchen och utkastet bygger på samma bedömning som listan visade.
        await storage.spara_bedomning(tenant_id, prospect["id"], bedomning={"webbrevision": rad["webbrevision"]})
    if rad.get("id") and (not prospect.get("fanns_redan") or prospect.get("origin") in ("lista", "import", "test")):
        # Raden stannar i listan (Anton 2026-10-10, docs/BESLUT.md): prospektet
        # är dess bakgrundspost för detaljvyn, researchen och utkastet, och
        # Iris-tabellen visar det inte. Ett befintligt Iris-lead kopplas inte:
        # det hade försvunnit ur Iris.
        await storage.uppdatera_listrad(tenant_id, str(rad["id"]), {"prospect_id": prospect["id"]})
    if prospect.get("fanns_redan"):
        return prospect, False

    website = rad.get("website")
    if website:
        await _registrera_webb(storage, tenant_id, prospect["id"], website)
    source_url = rad.get("source_url")
    if source_url:
        källnamn = str(rad.get("source_name") or "").casefold()
        source_type = next(
            (typ for nyckel, typ in _LISTKALLA_TILL_SOURCE_TYPE.items() if nyckel in källnamn),
            "other",
        )
        try:
            await storage.create_prospect_source(
                tenant_id,
                prospect_id=prospect["id"],
                source_url=source_url,
                source_type=source_type,
                lawful_basis=_LAGLIG_GRUND_LISTKALLA,
            )
        except Exception:  # noqa: BLE001 — proveniens får inte fälla befordran
            logger.exception("Kunde inte registrera listkälla för %s", prospect["id"])

    return prospect, True


# -- Listans utkast -----------------------------------------------------------
#
# Sebbe 2026-10-07 byggde generella listutkast (app/leads/listutkast.py, ingen
# research). Anton 2026-10-10 ersatte dem: listans bolag får samma research
# och utkast som Iris-leads. De gamla utkasten på raderna (kolumnen `utkast`)
# kan fortfarande köas med /koa nedan.

_EPOST = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", re.IGNORECASE)


@router.post("/api/leads/listor/{list_id}/utkast", status_code=202)
async def skriv_listutkast_for_listan(
    request: Request, list_id: str, payload: TillIrisRequest | None = None, tenant: dict = Depends(require_tenant)
) -> dict:
    """Skapa utkast för listans bolag (eller de markerade), med EXAKT samma
    research och utkast som ett Iris-lead (Anton 2026-10-10, docs/BESLUT.md:
    "även om listformatet ger möjlighet att generera utkast för flera hundra
    leads på en gång ska alla anpassas på exakt samma sätt").

    Varje rad får ett bakgrundsprospekt (migration 110) och stannar i listan;
    en körning med `kalla='lista'` köar research och utkast per bolag och syns
    i Körningar. Förloppet står också i `lead_lists.processering`, så listan
    visar det. Rader vars lead redan har ett aktivt eller skickat utkast hoppas
    över."""
    _require_live_llm()
    kraev_uuid(list_id, "listan")
    storage = request.app.state.storage
    tenant_id = tenant["tenant_id"]
    lista = await storage.get_lead_list(tenant_id, list_id)
    if not lista:
        raise HTTPException(status_code=404, detail="Listan finns inte.")
    _kraev_ej_crm(lista)
    if _processering_pagar(lista):
        raise HTTPException(status_code=409, detail="Listan processas redan. Vänta tills det är klart.")
    rader = [r for r in await storage.list_lead_list_items(tenant_id, list_id) if (r.get("company_name") or "").strip()]
    if payload and payload.item_ids:
        valda = {str(x) for x in payload.item_ids}
        rader = [r for r in rader if str(r.get("id")) in valda]
    await _kraev_leads_budget(storage, tenant_id)
    lagen = utkaststatus.per_prospekt(
        await storage.utkast_lagen(tenant_id), [r["prospect_id"] for r in rader if r.get("prospect_id")]
    )
    from ..leads.svar import HOPPSKAL_SVARAT, har_svarat

    prospekt: list[dict] = []
    sedda: set[str] = set()
    rad_ids: list[str] = []
    svarade = 0
    utanfor = 0
    for rad in rader:
        status = (lagen.get(str(rad.get("prospect_id"))) or {}).get("utkast_status")
        if status in ("vantar", "godkant", "koad", "skickat"):
            continue
        try:
            p, _skapad = await _befordra_listrad(storage, tenant_id, lista, rad)
        except UtanforInsyn:
            utanfor += 1
            continue
        # Antons regel 2026-11-29: ett bolag som svarat och är i en
        # konversation får inget nytt utkast ur listan (ett autosvar räknas inte).
        if har_svarat(p, await storage.find_outreach_thread(tenant_id, prospect_id=p["id"])):
            svarade += 1
            continue
        rad_ids.append(str(rad["id"]))
        if p["id"] not in sedda:
            sedda.add(p["id"])
            prospekt.append(p)
    if not prospekt:
        raise HTTPException(
            status_code=422,
            detail=(
                "De valda bolagen har redan ett utkast eller har svarat och är i en konversation."
                if svarade
                else "De valda bolagen är redan leads utanför din insyn eller har redan ett utkast."
                if utanfor
                else "Alla valda bolag har redan ett utkast."
            ),
        )
    is_test = (payload.is_test if payload else False) or bool(lista.get("is_test"))
    batch_id, _scope = await _starta_listkorning(
        request.app.state, tenant, lista, prospekt, scope="research_and_draft", is_test=is_test
    )
    forlopp = {
        "typ": "utkast", "status": "pagar", "startad": datetime.now(timezone.utc).isoformat(),
        "totalt": len(prospekt), "klara": 0, "job_id": batch_id,
        "rader": rad_ids,
    }
    await storage.satt_listprocessering(tenant_id, list_id, forlopp)
    return {
        "count": len(prospekt), "batch_id": batch_id, "processering": forlopp,
        # Hur många som hoppades över och varför (Antons regel 2026-11-29).
        "hoppade": {**({HOPPSKAL_SVARAT: svarade} if svarade else {}),
                    **({"utanfor_insyn": utanfor} if utanfor else {})},
        **({"hoppade_besked": {
            "meddelande": f"{svarade} bolag hoppades över: de har svarat och är i en konversation.",
            "message": f"{svarade} companies were skipped: they have replied and are in a conversation.",
        }} if svarade else {}),
    }


@router.post("/api/leads/listor/{list_id}/items/{item_id}/koa")
async def koa_listutkast(
    request: Request, list_id: str, item_id: str, payload: dict, tenant: dict = Depends(require_tenant)
) -> dict:
    """Köar listradens utkast till en mejladress kunden angett (VD:s, regel 5).

    Raden lyfts in i prospektregistret (_befordra_listrad), adressen sparas på
    prospektet, och utkastet köas via samma väg som Iris utkast
    (_queue_outreach_draft_impl): textkvalitet, signatur med logga, lagstadgad
    fot och språkgrind. Alltid till granskning, aldrig direkt till utskick.
    `subject`/`body` i anropet ersätter det sparade utkastet (granskarens
    redigering i rutan)."""
    from ..agent.leads_context import OutreachContext
    from ..agent.leads_tools import _queue_outreach_draft_impl
    from ..leads.discovery import ar_saljadress
    from ..leads.listutkast import HUMANIZER

    kraev_uuid(list_id, "listan")
    kraev_uuid(item_id, "raden")
    storage = request.app.state.storage
    tenant_id = tenant["tenant_id"]
    epost = str(payload.get("email") or "").strip().lower()
    if not _EPOST.match(epost):
        raise HTTPException(status_code=422, detail="Ange en giltig mejladress.")
    if not ar_saljadress(epost):
        raise HTTPException(
            status_code=422, detail="Adressen är en HR-, ekonomi- eller robotadress och tar inte emot säljmejl."
        )
    lista = await storage.get_lead_list(tenant_id, list_id)
    if not lista:
        raise HTTPException(status_code=404, detail="Listan finns inte.")
    _kraev_ej_crm(lista)
    rad = next(
        (r for r in await storage.list_lead_list_items(tenant_id, list_id, med_flyttade=True) if str(r.get("id")) == item_id),
        None,
    )
    if rad is None:
        raise HTTPException(status_code=404, detail="Raden finns inte i listan.")
    utkast = rad.get("utkast") if isinstance(rad.get("utkast"), dict) else {}
    amne = str(payload.get("subject") or utkast.get("subject") or "").strip()
    brod = str(payload.get("body") or utkast.get("body") or "").strip()
    if not amne or not brod:
        raise HTTPException(status_code=409, detail="Raden har inget utkast än. Skriv utkasten först.")
    if utkast.get("queue_item_id"):
        return {"queue_item_id": utkast["queue_item_id"], "prospect_id": utkast.get("prospect_id"), "fanns": True}

    prospect, _ = await _befordra_listrad(storage, tenant_id, lista, rad)
    # Antons regel 2026-11-29: ett bolag som svarat och är i en konversation
    # får inget listutkast. Köningen hade annars ersatt svarsutkastet.
    from ..leads.svar import har_svarat

    if har_svarat(prospect, await storage.find_outreach_thread(tenant_id, prospect_id=prospect["id"])):
        raise HTTPException(
            status_code=409,
            detail="Bolaget har svarat och är i en konversation. Svara i konversationen i stället för att köa listans utkast.",
        )
    if (prospect.get("contact_email") or "").lower() != epost:
        await storage.update_prospect(tenant_id, prospect["id"], contact_email=epost)
    trad = await storage.ensure_outreach_thread(tenant_id, prospect_id=prospect["id"])
    ctx = OutreachContext(
        storage=storage,
        tenant_id=tenant_id,
        thread_id=trad["id"],
        prospect_email=epost,
        is_test=bool(lista.get("is_test")),
    )
    svar = json.loads(
        await _queue_outreach_draft_impl(
            ctx, subject=amne, body=brod, language_state="sv", humanizer_variant=HUMANIZER, force_review=True
        )
    )
    if not svar.get("queued"):
        raise HTTPException(status_code=422, detail=svar.get("error") or "Utkastet kunde inte köas.")
    await storage.spara_listutkast(
        tenant_id,
        item_id,
        {**utkast, "subject": amne, "body": brod, "queue_item_id": svar["queue_item_id"], "prospect_id": prospect["id"]},
    )
    koat = await storage.get_pending_outreach_message(tenant_id, trad["id"]) or {}
    return {
        "queue_item_id": svar["queue_item_id"],
        "prospect_id": prospect["id"],
        "subject": koat.get("subject") or amne,
        "body": koat.get("body") or brod,
        "fanns": False,
    }


async def _starta_listkorning(
    app_state, tenant: dict, lista: dict, prospekt: list[dict], *, scope: str | None, is_test: bool
) -> tuple[str, str]:
    """En riktig körning med research per bolag för prospekt ur en lista
    (Flytta till Iris och Pröva mot Iris igen). Returnerar (batch_id, scope)."""
    tenant_id = tenant["tenant_id"]
    storage = app_state.storage
    list_id = lista["id"]
    if scope is None:
        regler = automation.normalisera(
            (await storage.get_agent_settings(tenant_id, agent_type="leads")).get("automation")
        )
        typ = "import" if lista.get("kalla") == "import" else "lista"
        scope = "research_and_draft" if regler["per_typ"][typ]["utkast_auto"] else "research"
    batch_id = await app_state.jobs.create(tenant_id=tenant_id, status="processing")
    k = iris_korning.ny_korning(mal=len(prospekt), scope=scope, overrides=None, is_test=is_test)
    k.update(kalla="lista", list_id=list_id, list_titel=lista.get("titel"))
    # Utkastens struktur i en körning ingen startade med Kör Iris: kundens val
    # för automatiska körningar (automation.struktur).
    # "produkt" (standard sedan planen P6) blir None: produkten avgör.
    k["struktur"] = upplagg_modul.onskat(
        automation.normalisera(
            (await storage.get_agent_settings(tenant_id, agent_type="leads")).get("automation")
        )["struktur"]
    )
    # Barnen är kända innan de köas: jobs och pagaende skrivs FÖRE kön, så
    # ett barn som rapporterar direkt (create_task-vägen) inte läser ett
    # tillstånd utan sig själv. job_id:t är kosmetiskt i vyn (React-nyckel).
    k["jobs"] = [
        {"job_id": f"prospekt:{p['id']}", "prospect_id": p["id"], "company_name": p.get("company_name")}
        for p in prospekt
    ]
    k["pagaende"] = len(prospekt)
    await app_state.jobs.complete(batch_id, {"korning": k, "jobs": k["jobs"], "count": len(k["jobs"]), "fase": "research"})
    await _spara_korning(app_state, tenant_id, batch_id, k)
    await _lagg_prospektjobb(
        app_state, tenant, prospekt,
        scope=scope, overrides=None, is_test=is_test, limit=len(prospekt), batch_id=batch_id,
        struktur=k["struktur"],
    )
    return batch_id, scope


@router.post("/api/leads/listor/{list_id}/omprova", status_code=202)
async def omprova_listan(
    request: Request, list_id: str, payload: TillIrisRequest | None = None, tenant: dict = Depends(require_tenant)
) -> dict:
    """Processa om (Anton 2026-10-08, skärpt 2026-10-10, docs/BESLUT.md).

    Hämtar informationen på nytt för listans bolag (eller de markerade) i en
    noggrannare sökning: registret, företagskatalogen (hitta.se), sajten och
    vid behov det betalda webbuppslaget, och bara källor raden inte redan
    prövats mot (omprova.sok, kolumnen `kallor`). Hos webbyråkunderna och
    plattformsadmin bedöms dessutom webbplatsen på nytt (webbpool.bedom_en),
    som underlag för utkast med erbjudande om hemsida.

    Raderna stannar i listan; fynden skrivs på dem. Förloppet står i
    `lead_lists.processering` och visas i listan medan det pågår och efteråt
    (Antons regel 2026-10-10: varje funktion har ett sätt att följa flödet)."""
    kraev_uuid(list_id, "listan")
    storage = request.app.state.storage
    tenant_id = tenant["tenant_id"]
    lista = await storage.get_lead_list(tenant_id, list_id)
    if not lista:
        raise HTTPException(status_code=404, detail="Listan finns inte.")
    _kraev_ej_crm(lista)
    if lista.get("status") in ("bestalld", "byggs"):
        raise HTTPException(status_code=409, detail="Listan byggs fortfarande.")
    if _processering_pagar(lista):
        raise HTTPException(status_code=409, detail="Listan processas redan. Vänta tills det är klart.")
    rader = [r for r in await storage.list_lead_list_items(tenant_id, list_id) if r.get("company_name")]
    if payload and payload.item_ids:
        valda = {str(x) for x in payload.item_ids}
        rader = [r for r in rader if str(r.get("id")) in valda]
    if not rader:
        raise HTTPException(status_code=422, detail="Listan har inga bolag att processa.")
    from ..leads import webbpool

    webbyra = await webbpool.far_se(storage, tenant_id)
    forlopp = {
        "typ": "processa", "status": "pagar", "startad": datetime.now(timezone.utc).isoformat(),
        "totalt": len(rader), "klara": 0, "utfall": {}, "rader": [str(r["id"]) for r in rader],
    }
    await storage.satt_listprocessering(tenant_id, list_id, forlopp)
    asyncio.create_task(omfang.bakgrund(_omprova_bakgrund(request.app.state, tenant_id, list_id, rader, forlopp, webbyra=webbyra)))
    return {"rader": len(rader), "processering": forlopp}


#: En processering som stått i "pagar" längre än så här dog med processen
#: (en deploy mitt i): listan får processas igen.
_PROCESSERING_MAX_S = 45 * 60


def _processering_pagar(lista: dict) -> bool:
    p = lista.get("processering") or {}
    if p.get("status") != "pagar":
        return False
    try:
        start = datetime.fromisoformat(str(p.get("senast") or p.get("startad")))
    except ValueError:
        return False
    return (datetime.now(timezone.utc) - start).total_seconds() < _PROCESSERING_MAX_S


#: Utfallet per rad efter Processa om: nyckeln i processeringens `utfall` och
#: skälet på raden.
def _omprova_utfall(spar: str, kandidat: dict, kontakt: dict | None, skal: str | None) -> tuple[str, str]:
    if kandidat.get("avvecklas"):
        return "avvecklade", "Bolaget avvecklas"
    if spar == "iris":
        return "mejl", "Mejladress hittad"
    if spar == "ring":
        return "telefon", "Bara telefon"
    return "utan", skal or "Inget kontaktsätt i någon källa"


async def _omprova_bakgrund(
    app_state, tenant_id: str, list_id: str, rader: list[dict], forlopp: dict, *, webbyra: bool
) -> dict[str, int]:
    from ..leads import webbpool

    storage = app_state.storage
    utfall: dict[str, int] = {}
    klara = 0
    lasare = asyncio.Lock()

    async def spara_forlopp(**extra) -> None:
        forlopp.update(klara=klara, utfall=dict(utfall), senast=datetime.now(timezone.utc).isoformat(), **extra)
        await storage.satt_listprocessering(tenant_id, list_id, forlopp)

    async def en(rad: dict, sparr: asyncio.Semaphore) -> None:
        nonlocal klara
        async with sparr:
            try:
                bolag = await omprova.hamta_bolag(rad)
                kandidat, kontakt = await omprova.sok(rad, bolag, betald=True)
            except Exception:  # noqa: BLE001 — en sajt får inte fälla resten
                logger.exception("Processa om föll för %s", rad.get("company_name"))
                kandidat, kontakt = omprova.kandidat_ur_rad(rad, None), None
            spar, skal, k = omprova.planera({**rad, "signal": None, "signal_detalj": None}, kandidat, kontakt)
            nyckel, text = _omprova_utfall(spar, kandidat, kontakt, skal)
            falt: dict = {
                **{f: v for f, v in (k or {}).items() if f.startswith("contact_") and v},
                "website": kandidat.get("website") or rad.get("website"),
                "orgnr": kandidat.get("orgnr") or rad.get("orgnr"),
                "signal_detalj": text,
                "kallor": kandidat.get("kallor") or rad.get("kallor") or [],
                "processad_at": datetime.now(timezone.utc),
            }
            if webbyra and (kandidat.get("website") or (kandidat.get("webbrevision") or {}).get("platshallare")):
                # Webbyråns underlag: sajten bedöms på nytt om bedömningen är
                # gammal (webbpool._farsk), annars återanvänds den.
                try:
                    befintlig = rad.get("webbrevision") if webbpool._farsk(rad.get("webbrevision")) else None
                    rev = await webbpool.bedom_en(
                        {"website": kandidat.get("website") or rad.get("website")}, befintlig=befintlig
                    )
                    falt.update(webbrevision=rev, webbniva=rev.get("webbniva"))
                except Exception:  # noqa: BLE001
                    logger.exception("Webbedömningen föll för %s", rad.get("company_name"))
            await storage.uppdatera_listrad(tenant_id, str(rad["id"]), {f: v for f, v in falt.items() if v is not None})
            if rad.get("prospect_id"):
                # Radens bakgrundsprospekt (migration 110) får samma kontakt,
                # så att detaljvyn och utkastet använder fynden.
                await storage.update_prospect(
                    tenant_id, str(rad["prospect_id"]),
                    **{f: falt[f] for f in ("website", "contact_email", "contact_name", "contact_role", "contact_level")
                       if falt.get(f)},
                )
            async with lasare:
                klara += 1
                utfall[nyckel] = utfall.get(nyckel, 0) + 1
                await spara_forlopp()

    try:
        sidhamtning.starta(storage, tenant_id)
        sparr = asyncio.Semaphore(6)
        await asyncio.gather(*(en(r, sparr) for r in rader))
        await spara_forlopp(status="klar", klar_at=datetime.now(timezone.utc).isoformat())
        logger.info("Processa om (%s, %s rader): %s", tenant_id, len(rader), utfall)
    except Exception as fel:  # noqa: BLE001 — bakgrundsjobbet får inte dö tyst
        logger.exception("Processa om föll för %s", tenant_id)
        await spara_forlopp(status="fallen", fel=_jobbfeltext(fel))
    return utfall


async def _run_list_job(app_state, payload: dict) -> None:
    """Bygger EN leadslista: discovery-federationen (JobTech + nyhets-RSS
    först, max ett grounded Gemini-anrop som utfyllnad — se
    discovery.hitta_bolag) skriver granskningsbara rader till
    lead_list_items. Inga research-anrop per rad i MVP:n — kontaktvägen
    kommer ur samma fallback-trappa som discoveryn redan verifierar, och en
    per-rad-berikning (V2:s list-läge) är nästa iteration, inte den här.
    """
    job_id = payload["job_id"]
    tenant_id = payload["tenant_id"]
    storage = app_state.storage
    await app_state.jobs.start(job_id)
    await storage.set_leads_job_status(tenant_id, job_id=job_id, status="processing", scope="lista")

    lista = await storage.get_lead_list(tenant_id, payload["list_id"])
    if not lista:
        await app_state.jobs.fail(job_id, "Listan finns inte längre.")
        await storage.set_leads_job_status(tenant_id, job_id=job_id, status="failed", scope="lista")
        return
    if lista.get("status") == "klar":
        # Idempotens utöver liggarvakten: ett återtag av ett redan byggt
        # listjobb ska inte dubblera raderna.
        await app_state.jobs.complete(job_id, {"list_id": lista["id"], "status": "klar"})
        await storage.set_leads_job_status(tenant_id, job_id=job_id, status="completed", scope="lista")
        return

    registrera_aktiv(job_id, lista["id"])
    await storage.set_lead_list_status(tenant_id, lista["id"], status="byggs")
    sidhamtning.starta(storage, tenant_id)
    try:
        from ..leads.discovery import hamta_kontaktvag, sla_upp_webbplats

        icp = lista.get("icp") or {}
        from ..leads.sources import merinfo

        # Listorna är Iris kalla motsvarighet, inte en kopia (Sebbe
        # 2026-10-06): inget bolag som redan är ett Iris-prospekt, står i en
        # annan lista eller är kundens egen CRM-kund.
        uteslut = await upptagna.hamta(storage, tenant_id)
        traffar = None
        if merinfo.aktiv():
            # Registerkällan med kundens profil, så Jev kan rangordna mot
            # kundens målgrupp och kriterier. Profilen skickas inte till den
            # gamla kedjan: där ändrar den vilka källor som körs.
            try:
                from ..leads.profil import sakerstall_profil, slå_ihop

                profil = slå_ihop(await sakerstall_profil(storage, tenant_id), icp)
            except Exception:  # noqa: BLE001 — utan profil rangordnar koden ensam
                logger.warning("Profilen gick inte att läsa för listan %s.", lista["id"])
                profil = None
            # Pulsen flyttar 300-sekundersklockan (app/jobs/store.py) vid
            # varje hämtad sida: en lista på 40 listsidor + 90 bolagssidor
            # tar längre än så, och utan puls visade UI:t "Tidsgräns
            # överskriden" medan jobbet fortfarande byggde listan.
            async with samla_anrop(storage, tenant_id, input_text="listsökning (register)"):
                traffar = await merinfo.sok(
                    icp, int(lista["antal"]), uteslut=uteslut, profil=profil,
                    puls=lambda: app_state.jobs.start(job_id), lage="lista",
                )
        if traffar is None:
            async with samla_anrop(storage, tenant_id, input_text="listsökning"):
                traffar = await hitta_bolag(icp, int(lista["antal"]), uteslut_namn=uteslut)
        traffar = [t for t in traffar if not upptagna.upptagen_rad(uteslut, t)]
        rader: list[dict] = []
        geografi = (icp.get("geography") or [None])[0] if isinstance(icp.get("geography"), list) else icp.get("geography")
        for traff in traffar:
            # Kontaktskörden (LLM-fri, openleads ground-truth-mönster):
            # källträffar från annonser/nyheter bär sällan kontaktväg, men
            # ingressen lovar en per rad — hämta info@/kontakt@ ur bolagets
            # egen sajt med regex, aldrig gissad, aldrig privat. Första
            # skarpa listan (pixelgranskningen 2026-09-02) hade fem rader
            # med "—" i kontaktkolumnen; det är det här strecket som stängs.
            #
            # Saknas SAJTEN slås den upp först (grounded Gemini, EN fråga per
            # rad utan adress) — kundkravet är en kontaktväg per rad, och en
            # rad utan sajt hade annars aldrig ens nått regex-skörden. Bara
            # för rader utan adress: raderna som redan bär en kostar inget.
            # Registerraden (merinfo) bär redan namn, roll och telefon; ett
            # webbplatsuppslag per rad vore ett Gemini-anrop för en kontaktväg
            # som redan finns.
            if not traff.get("contact_email") and not traff.get("website") and not traff.get("contact_phone"):
                try:
                    webb = await sla_upp_webbplats(
                        traff.get("company_name") or "", geografi=geografi
                    )
                except Exception as fel:  # noqa: BLE001 — uppslag får inte fälla listan
                    # ...utom när AI-leverantören säger nej för hela kontot:
                    # då fäller varje återstående rad på samma sätt, och att
                    # svälja det ger en lista som ser klar ut men saknar det
                    # kunden betalade för. Fall fort, ärligt, med larm.
                    if kundtext_for(fel):
                        raise
                    webb = None
                if webb:
                    traff = {**traff, "website": webb}
            if not traff.get("contact_email") and traff.get("website"):
                kontakt = await hamta_kontaktvag(traff["website"])
                if kontakt["contact_email"]:
                    traff = {**traff, **kontakt}
            rader.append(traff)

        # Raderna skrivs FÖRST när hela bygget lyckats. Tidigare skrevs varje
        # rad direkt i loopen, och ett fel på rad fyra lämnade tre skräprader
        # under en lista som aldrig blev klar (testaren 2026-09-13). Nu når
        # ett fel i sökningen eller skörden aldrig tabellen, och städaren
        # (app/jobs/stadare.py) hittar inga rader att ta bort under ett
        # pågående bygge.
        #
        # Sista kontrollen mot Iris (Antons krav 2026-10-06): mängden lästes
        # före sökningen, och en Iris-körning under bygget kan ha tagit samma
        # bolag. Läses om här, och samma bolag två gånger i listan stryks.
        sista = await upptagna.hamta(storage, tenant_id)
        unika: list[dict] = []
        for traff in rader:
            if upptagna.upptagen_rad(sista, traff):
                continue
            sista |= upptagna.bolagsnycklar([traff])
            unika.append(traff)
        rader = traffar = unika
        for traff in rader:
            await storage.add_lead_list_item(
                tenant_id,
                list_id=lista["id"],
                company_name=traff.get("company_name"),
                website=traff.get("website"),
                ort=traff.get("ort"),
                contact_name=traff.get("contact_name"),
                contact_role=traff.get("contact_role"),
                contact_email=traff.get("contact_email"),
                contact_level=traff.get("contact_level"),
                contact_phone=traff.get("contact_phone"),
                orgnr=traff.get("orgnr"),
                source_name=traff.get("source_name") or "gemini_sok",
                source_url=traff.get("source_url"),
                signal=traff.get("signal"),
                signal_detalj=traff.get("signal_detalj"),
            )
        # Säljlistebeställningen (migration 105): raderna som bär ALLT
        # säljlistan kräver läggs direkt där. Resten står kvar i den dolda
        # listan — de är inte relevanta nog (Sebbes krav 2026-10-06).
        # FÖRE 'klar': säljlistevyn slutar polla och hämtar om när den ser
        # 'klar', och hade annars kunnat hämta innan raderna fanns.
        saljlista_inlagda = None
        if lista.get("kalla") == "saljlista":
            saljlista_inlagda = await storage.saljlista_fyll_pa(
                tenant_id, saljlista_kvalificerade(rader, titel=str(lista.get("titel") or ""))
            )
            logger.info(
                "Säljlistebeställning %s: %d av %d rader kvalificerade in i säljlistan.",
                lista["id"], saljlista_inlagda, len(rader),
            )
        await storage.set_lead_list_status(tenant_id, lista["id"], status="klar")
        await app_state.jobs.complete(
            job_id,
            {"list_id": lista["id"], "count": len(traffar), "status": "klar",
             **({"saljlista_inlagda": saljlista_inlagda} if saljlista_inlagda is not None else {})},
        )
        await storage.set_leads_job_status(tenant_id, job_id=job_id, status="completed", scope="lista")
        # Webbpoolen även för listbyggen (Anton 2026-10-08: varje körning ska
        # bildbedömas, så att inga webbleads missas). Bara rader vars webbplats
        # kommer ur registret: listbygget har ingen existensgrind, och en gissad
        # domän som inte svarar hade blivit ett "akut" lead hos en webbyrå.
        from ..leads import webbpool

        pool = {
            r["doman"]: r
            for traff in rader
            if traff.get("source_name") in ("merinfo", "allabolag") and (r := webbpool.bolagsrad(traff, "lista"))
        }
        if pool and webbpool.aktiv():
            asyncio.create_task(omfang.bakgrund(webbpool.efter_korning(storage, {"webbpool": pool}, tenant_id)))
    except Exception as fel:  # noqa: BLE001 — listan ska bli 'fel', inte tyst dö
        if not isinstance(fel, DiscoveryError):
            logger.exception("Listbygget misslyckades (%s)", job_id)
        await _larma_vid_kreditslut(app_state, tenant_id, fel)
        # felorsak läses direkt ur lead_lists av listvyn — jobbläsvägens
        # översättning når den aldrig, så den skrivs kundfärdig här. Aldrig
        # str(fel): en Python-stack eller leverantörens JSON i listvyn är
        # varken ärligt eller begripligt.
        felorsak = kundtext_for(fel) or (
            _FEL_SOKNING if isinstance(fel, DiscoveryError) else _FEL_LISTBYGGE
        )
        # Rader från ett tidigare, avbrutet försök (före 2026-09-13 skrevs de
        # en och en) tas bort — en misslyckad lista visar ingen halv tabell.
        try:
            await storage.rensa_lead_list_items(tenant_id, lista["id"])
        except Exception:  # noqa: BLE001 — statusen ska skrivas även om rensningen hickar
            logger.exception("Kunde inte rensa raderna för den misslyckade listan %s", lista["id"])
        await storage.set_lead_list_status(tenant_id, lista["id"], status="fel", felorsak=felorsak)
        await app_state.jobs.fail(job_id, felorsak)
        await storage.set_leads_job_status(
            tenant_id, job_id=job_id, status="failed", scope="lista", error=felorsak
        )
    finally:
        avregistrera_aktiv(job_id, lista["id"])


async def hantera_leads_jobb(app_state, payload: dict) -> None:
    """Kör ETT jobb ur leads-strömmen (Fas R4, bd snipe-2xj, `crm:jobb:leads`).

    Speglar app.api.chat.hantera_strom_jobb: det här är hanteraren som
    skickas till ChattStrom.worker_loop/atertag (app/jobs/stream.py), samma
    funktion oavsett om posten läses för första gången eller är en ÅTERTAGEN
    post efter att en tidigare process dött mitt i batchen.

    Jobbposten läses FÖRST. Dör processen i fönstret mellan
    app_state.jobs.complete() och XACK ligger posten kvar okvitterad fast
    resultatet redan är levererat — utan den här vakten hade ett återtag
    kört HELA research-steget en gång till (åtta LLM-anrop). Ett redan
    färdigt jobb kvitteras bara, precis som chattens vakt (se
    app/api/chat.py:hantera_strom_jobb för samma fönsterresonemang).

    Leads-jobbet har ingen aterta-motsvarighet — research skapar inget
    ärende (till skillnad från chatten), så det finns inget ticket_id/
    conversation_id att återanvända vid en omtagning. Missar vakten någon
    gång ändå (t.ex. en process som dör EFTER complete() men FÖRE XACK, det
    fönster vakten normalt stänger) kan en omkörning i värsta fall dubblera
    en agent_runs-rad och några prospect_sources-rader för samma prospekt.
    Det är acceptabelt: slutläget på PROSPEKTRADEN är konvergent (samma
    ICP-bedömning skrivs över, den adderas inte, och research läser om
    samma källor snarare än att skapa nya), och alternativet — en halvkörd
    batch som tyst försvinner vid nästa deploy och lämnar tio-tjugo prospekt
    utan research — är sämre.
    """
    job_id = payload["job_id"]
    jobs = app_state.jobs

    # LIGGAREN FÖRST (INV-JOB-002, migration 059): Redis-posten auto-failar
    # efter 300 s och TTL:ar efter 3 600 s — för köade batchjobb såg vakten
    # nedan därför aldrig "completed" vid ett återtag efter deploy, och körde
    # om hela research+utkast-kedjan (uppmätt 2026-09-01: ~18 kr utan
    # användarhandling). Postgres-raden överlever bådadera och är sanningen;
    # Redis-vakten behålls som snabbväg för jobb från före migrationen.
    tenant_id = payload.get("tenant_id")
    if tenant_id:
        try:
            liggarstatus = await app_state.storage.get_leads_job_status(tenant_id, job_id)
        except Exception:  # noqa: BLE001 — en trasig liggarläsning får inte stoppa kön
            logger.exception("Kunde inte läsa leads_job_ledger för %s — kör på Redis-vakten.", job_id)
            liggarstatus = None
        if liggarstatus == "completed":
            # Ett barn som hann bli completed men dog innan motorn fyllt på:
            # utan väckningen stod körningen still tills städaren fällde den.
            if payload.get("batch_id"):
                await _vacka_korning(
                    app_state,
                    {"tenant_id": tenant_id, "tenant_name": payload.get("tenant_name")},
                    payload["batch_id"],
                )
            return
        if liggarstatus == "processing" and payload.get("kind") == "batch":
            if await _ateruppta_korning(app_state, payload):
                return

    befintligt = await jobs.get(job_id) or {}
    if befintligt.get("status") == "completed":
        if tenant_id and payload.get("batch_id") and liggarstatus in ("queued", "processing"):
            await _slutfor_aterupptaget_barn(app_state, payload, befintligt.get("result") or {})
        return

    if payload.get("kind") == "batch":
        await _run_batch(app_state, payload)
        return

    if payload.get("kind") == "draft":
        await _run_draft_job(app_state, payload)
        return

    if payload.get("kind") == "lista":
        await _run_list_job(app_state, payload)
        return

    # tenant byggs om ur de RÅA primitiverna i nyttolasten — exakt samma
    # nycklar som _run_batch_prospect faktiskt läser (tenant_id, tenant_name;
    # "master" används aldrig i den funktionen och skickas därför inte med).
    await _run_batch_prospect(
        app_state,
        job_id,
        {"tenant_id": payload["tenant_id"], "tenant_name": payload["tenant_name"]},
        prospect_id=payload["prospect_id"],
        scope=payload["scope"],
        overrides=payload.get("overrides"),
        is_test=bool(payload.get("is_test")),
        batch_id=payload.get("batch_id"),
        # Rått värde: None (äldre jobb, Skapa om utan val) = förra strukturen.
        struktur=payload.get("struktur"),
        behall_autopilot=bool(payload.get("behall_autopilot")),
    )


async def _slutfor_aterupptaget_barn(app_state, payload: dict, resultat: dict) -> None:
    """Ett barn vars research blev klar (Redis-posten completed) men vars
    process dog innan körningen fick rapporten och liggaren sin slutstatus.

    Vakten kvitterade förut bara posten: körningen väntade sedan för evigt på
    ett barn som aldrig rapporterade, och städaren fällde den efter en timme
    som "avbruten", med leads som redan var klara. Här görs resten av
    _run_batch_prospects slut i samma ordning (INV-JOB-003): rapport,
    liggare, väckning. Rapporten är idempotent per job_id."""
    tenant = {"tenant_id": payload["tenant_id"], "tenant_name": payload.get("tenant_name")}
    utfall = resultat.get("_korningsutfall") or {}
    if not utfall:
        # Posten skrevs av kod från före utfallsfältet: räkna barnet som
        # bortvalt hellre än att låta körningen stå still.
        prospekt = await app_state.storage.get_prospect(tenant["tenant_id"], payload["prospect_id"]) or {}
        utfall = {"namn": prospekt.get("company_name") or "", "leverbar": False,
                  "skal": "Researchen avbröts av en omstart."}
    await _rapportera_till_korning(
        app_state, tenant, payload["batch_id"], job_id=payload["job_id"], fyll=False,
        namn=str(utfall.get("namn") or ""), leverbar=bool(utfall.get("leverbar")),
        skal=utfall.get("skal"), skrap=utfall.get("skrap"),
    )
    await app_state.storage.set_leads_job_status(
        tenant["tenant_id"], job_id=payload["job_id"], status="completed",
        scope=payload.get("scope") or "research", prospect_id=payload.get("prospect_id"),
    )
    await _vacka_korning(app_state, tenant, payload["batch_id"])


#: nyttolastens `kind` -> liggarens scope (prospektjobb bär sitt eget `scope`).
_KIND_TILL_SCOPE = {"batch": "batch", "draft": "draft", "lista": "lista"}


async def ge_upp_leadsjobb(app_state, payload: dict) -> None:
    """Strömmen har gett upp en post (MAX_LEVERANSER, app/jobs/stream.py).

    Tidigare kvitterades posten tyst: Redis-jobbet, liggaren och listraden
    stod kvar i processing/byggs för evigt, och kunden såg en snurra som
    aldrig tog slut. En post som kraschat sin hanterare tre gånger ska i
    stället sluta ÄRLIGT — failed överallt, med en mening som säger vad som
    hänt, och en lista utan halvfärdiga rader.

    Kastar aldrig: anroparen kvitterar posten efteråt oavsett.
    """
    job_id = payload.get("job_id")
    tenant_id = payload.get("tenant_id")
    if not job_id or not tenant_id:
        return
    storage = app_state.storage
    try:
        if await storage.get_leads_job_status(tenant_id, job_id) == "completed":
            return
        if payload.get("kind") == "batch":
            # En körning som redan är igång fälls inte (2026-10-09): tre
            # deployer under en lång sökrunda gav körningsposten tre
            # leveranser, och hela körningen märktes misslyckad medan 20 av
            # dess bolag fortfarande researchades. Bolagens rapporter driver
            # körningen vidare; posten kvitteras och körningen väcks.
            rad = await storage.get_leads_korning(tenant_id, job_id)
            k = (rad or {}).get("korning") or {}
            if k.get("jobs") or k.get("pagaende") or k.get("levererade"):
                logger.warning("Körningsposten %s gavs upp; körningen är igång och fortsätter.", job_id)
                tenant = {"tenant_id": tenant_id, "tenant_name": payload.get("tenant_name")}
                asyncio.create_task(omfang.bakgrund(_vacka_korning(app_state, tenant, job_id)))
                return
        await faila_jobb_om_oppet(app_state.jobs, job_id, UPPGIVET_JOBB)
        await storage.set_leads_job_status(
            tenant_id,
            job_id=job_id,
            status="failed",
            scope=payload.get("scope") or _KIND_TILL_SCOPE.get(payload.get("kind"), "research"),
            prospect_id=payload.get("prospect_id"),
            error=UPPGIVET_JOBB,
        )
        batch_id = payload.get("batch_id")
        if batch_id and payload.get("prospect_id"):
            # Barn i en Iris-körning: räknas in som bortvalt, annars går
            # `pagaende` aldrig till noll och körningen står i 'processing'
            # för evigt (INV-JOB-003).
            prospekt = await storage.get_prospect(tenant_id, payload["prospect_id"]) or {}
            await _rapportera_till_korning(
                app_state,
                {"tenant_id": tenant_id, "tenant_name": payload.get("tenant_name")},
                batch_id,
                job_id=job_id,
                namn=prospekt.get("company_name") or payload["prospect_id"],
                leverbar=False,
                skal="Researchen gavs upp efter upprepade försök.",
            )
        list_id = payload.get("list_id")
        if payload.get("kind") == "lista" and list_id:
            lista = await storage.get_lead_list(tenant_id, list_id)
            if lista and lista.get("status") != "klar":
                await storage.rensa_lead_list_items(tenant_id, list_id)
                await storage.set_lead_list_status(
                    tenant_id, list_id, status="fel", felorsak=UPPGIVET_LISTA
                )
        await storage.log_platform_event(
            level="error",
            source="leads",
            message=f"Leadsströmmen gav upp jobbet {job_id} efter upprepade leveranser",
            tenant_id=tenant_id,
            detail={"job_id": job_id, "kind": payload.get("kind"), "list_id": list_id},
        )
    except Exception:  # noqa: BLE001 — se docstringen
        logger.exception("Kunde inte markera det uppgivna leads-jobbet %s som misslyckat", job_id)
