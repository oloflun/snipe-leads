"""Inkorgs-API: seedning/synk/ingest, lista, detalj och ta över — tenant-skopat."""

import logging
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Request

from ..email_pipeline.connectors import imap as imap_connector
from ..email_pipeline.connectors.mock import build_mock_emails
from ..email_pipeline.ingest import ingest_email
from ..email_pipeline.models import InboundAttachment, InboundEmail
from ..email_pipeline.poller import (
    host_for_mailbox,
    har_inloggning,
    losenord_for,
    sync_mailbox,
    upptack_imap,
)
from ..email_pipeline.klassning import jev_lage, klassa
from ..email_pipeline.processor import process_email
from pydantic import BaseModel, Field

from ..config import (
    CATEGORIES,
    DEFAULT_TENANT_ID,
    PUBLIC_DEMO_TENANT_ID,
    get_settings,
)
from ..integrationer.hemligheter import IngenNyckelError, kryptera
from ..email_pipeline import inkorg_oauth
from ..leads import avsandare as avsandarval
from ..leads import inkorg_sandning
from ..scripts.seed_kb import ensure_tenant_kb
from .. import testlage
from .deps import kraev_uuid, require_tenant
from .schemas import HanteradRequest, IngestEmailRequest, KlassaRequest, KopplaInkorgRequest, SeedMockRequest, SorteraRequest

logger = logging.getLogger("snajp-support.inbox")

router = APIRouter()


@router.post("/api/inbox/mock", status_code=201)
async def seed_mock_inbox(
    request: Request,
    bakgrund: BackgroundTasks,
    payload: SeedMockRequest | None = None,
    tenant: dict = Depends(require_tenant),
    x_snajp_demo: str | None = Header(default=None),
) -> dict:
    """Lägger nya testmail i inkorgen och svarar DIREKT.

    ## Varför den inte längre väntar på agenten

    Endpointen processade förut alla sex mailen genom hela pipelinen innan den
    svarade. Uppmätt mot dev-deployen 2026-08-22: **60,3 sekunder**. Proxyn i
    webbappen har `maxDuration = 60`, så anropet hann dödas innan svaret kom —
    knappen "Hämta testmail" snurrade för alltid, och kunden såg en produkt som
    hängt sig. Det var felrapporten.

    Nu: mailen skrivs in och svaret går tillbaka på en gång. Klassificering och
    utkast görs i en bakgrundsuppgift, och inkorgen visar ärendena med en gång
    medan de fylls på. Att se agenten arbeta är dessutom en bättre demo än att
    se en spinner i en minut.

    ## Vad `category` gör

    Utan fack byts HELA testinkorgen ut. Med fack byts bara det facket —
    det är vad "Uppdatera" gör när kunden står i ett filtrerat läge. Utan den
    möjligheten fyllde varje klick hela inkorgen igen och det fack man tittade
    på råkade få noll nya mail.

    ## Kunskapsbasen säkerställs först — men BARA för en testarbetsyta

    Utan artiklar tvingar grundningsregeln eskalering av VARJE ärende
    (`processor.py` steg 2), och skärmen blir sex röda rader.

    Seedningen var först ogrindad, och det var ett fel av samma slag som delade
    tenants: `KB_ARTICLES` är Nordlys Handels e-handelsartiklar. En RIKTIG kund
    som tryckte på knappen fick alltså ett annat bolags returpolicy inlagd i sin
    egen grundningskälla, och grundningsgrinden ser en träff — den kan inte se
    att artikeln kom från fel företag.

    Grinden är `X-Snajp-Demo`, som proxyn sätter ur `workspaces.is_demo` (se
    `proxyWithApiKey` i app/api/snajp-support/_lib.ts) och som en klient inte kan
    sätta själv.

    Ärendena (`ss_tickets`) och beslutsloggen rensas INTE. Inkorgen är en vy,
    loggen är spåret — ett ärende som fanns har funnits, och att radera spåret
    för att städa en demo är att göra granskningskedjan opålitlig.
    """
    storage = request.app.state.storage
    tenant_id = tenant["tenant_id"]

    kategori = (payload.category if payload else None) or None
    if kategori and kategori not in CATEGORIES:
        raise HTTPException(status_code=400, detail=f"Okänt fack: {kategori}")
    # Testläget (app/testlage.py): varje testmejl är ett supportärende ur dygnets
    # tak. Platserna bokas FÖRE något i inkorgen rörs: högst det som begärs
    # (TESTMEJL_PER_TRYCK om inget anges) och högst det som är kvar. Inget kvar
    # ger 429 `testlage_dagstak` (`tak` = 'arenden') och de befintliga
    # testmejlen står kvar. En plats som inte blev ett mejl släpps.
    i_testlage = await testlage.ar_testlage(storage, tenant_id, slug=testlage.slug_ur(tenant))
    onskat = (payload.antal if payload else None) or (testlage.TESTMEJL_PER_TRYCK if i_testlage else 8)
    antal = max(1, min(onskat, 10))
    platser: list[str] = []
    if i_testlage:
        for _ in range(antal):
            plats = await testlage.boka_plats(storage, tenant_id, tak="arenden")
            if plats is None:
                break
            platser.append(plats)
        if not platser:
            raise testlage.dagstak_fel("arenden")
        antal = len(platser)
    try:
        return await _las_in_testmejl(
            storage, tenant_id, bakgrund, kategori=kategori, antal=antal, platser=platser,
            ar_testarbetsyta=(x_snajp_demo or "").lower() == "true",
        )
    except BaseException:
        # Inget mejl blev inläst klart: platser som inte hann bli mejl släpps
        # av _las_in_testmejl; här släpps alla som återstår.
        for plats in platser:
            await testlage.slapp_korning(storage, tenant_id, plats)
        raise


async def _las_in_testmejl(
    storage, tenant_id: str, bakgrund: BackgroundTasks, *, kategori: str | None, antal: int,
    platser: list[str], ar_testarbetsyta: bool,
) -> dict:
    """Byter testinkorgen och läser in `antal` nya testmejl. `platser` är
    testlägets bokade ärendeplatser (en per mejl, tom utanför testläge). En
    plats som blir ett mejl tas ur listan; resten släpper anroparen vid fel."""
    borttagna = await storage.delete_mock_emails(tenant_id, category=kategori)

    # Bara en helt tom bas utan webbplatsskanning (kunddemon 2026-11-24).
    # ensure_tenant_kb jämför per rubrik, så varje klick lade förut tillbaka de
    # Nordlys-artiklar kunden raderat; och en skannad testarbetsyta väntar på
    # förslag ur sin egen webbplats, inte på ett annat bolags artiklar.
    # En bas som tömts efter att kunden lagt till eget innehåll fylls inte
    # heller på: ensure_tenant_kb vägrar då (har_haft_eget_innehall).
    seedade_artiklar = (
        await ensure_tenant_kb(storage, tenant_id)
        if ar_testarbetsyta
        and not await storage.list_kb(tenant_id)
        and not await storage.senaste_kb_skanning(tenant_id)
        else 0
    )
    kb_tom = not await storage.list_kb(tenant_id)

    kb = await storage.list_kb(tenant_id)
    inlasta = []
    for inbound in build_mock_emails(antal=antal, kategori=kategori, kb=kb):
        email = await ingest_email(storage, tenant_id, inbound, is_test=True)
        if email:
            inlasta.append(email)
            if platser:
                # Platsen blev ett mejl: markören och ärendets första meddelande.
                platser.pop()
                await testlage.registrera_ny_mejlarende(storage, tenant_id, email_id=str(email["id"]))
    # Platser som inte blev ett mejl (en dubblett) släpps.
    while platser:
        await testlage.slapp_korning(storage, tenant_id, platser.pop())

    # Processningen sker EFTER svaret. Se docstringen: det är hela skillnaden
    # mellan en knapp som svarar och en som ser ut att ha hängt sig.
    bakgrund.add_task(_processa_i_bakgrunden, storage, tenant_id, inlasta)

    return {
        "ingested": len(inlasta),
        "removed": borttagna,
        "kb_seeded": seedade_artiklar,
        "kb_tom": kb_tom,
        "category": kategori,
        # Ärendena finns i inkorgen redan nu, men utan klassificering och
        # utkast. UI:t använder flaggan för att fortsätta läsa om listan tills
        # agenten är klar i stället för att visa en tom kolumn som ett fel.
        "processing": bool(inlasta),
        "email_ids": [e["id"] for e in inlasta],
    }


async def _processa_i_bakgrunden(storage, tenant_id: str, mail: list[dict]) -> None:
    """Klassificerar och skriver utkast för nyss inlästa mail.

    Fångar per mail: ett fel på ett ärende (LLM-timeout, en bild som inte går
    att läsa) ska inte lämna de fem andra oprocessade. Ingen returväg finns —
    resultatet syns i inkorgen, och det som misslyckades ligger kvar som `new`.
    """
    for email in mail:
        try:
            await process_email(storage, tenant_id, email)
        except Exception:  # noqa: BLE001 — ett trasigt ärende stoppar inte de andra
            logger.exception("Bakgrundsprocessning misslyckades för mail %s", email.get("id"))


async def _tenant_slug(storage, tenant_id: str) -> str:
    """Slugen för lösenordsnyckeln IMAP_PASSWORD_<SLUG>.

    Står inte i `require_tenant`, som bara bär id och namn. Att härleda slugen
    ur namnet vore en gissning ("Livrustnings AB" -> ?), och fel gissning ger
    fel miljövariabel och en synk som tyst hittar noll mail.
    """
    tenant = await storage.get_tenant(tenant_id)
    return (tenant or {}).get("slug") or ""


@router.get("/api/inbox/mailboxes")
async def list_inbox_mailboxes(request: Request, tenant: dict = Depends(require_tenant)) -> dict:
    """Vilka inkorgar den här kunden har kopplade, och om de går att synka.

    Finns för att UI:t inte ska behöva GISSA. "Synka inkorg" satt förut som en
    alltid synlig knapp som för varje kund utan kopplad inkorg svarade "IMAP är
    inte konfigurerat (IMAP_HOST/USER/PASSWORD)" — en felutskrift som namnger
    miljövariabler kunden varken kan se eller sätta. En knapp som alltid
    misslyckas är värre än ingen knapp: den lär kunden att produkten är trasig.

    Svaret bär ALDRIG ett lösenord. Adressen och värden räcker för att svara på
    frågan "är något kopplat", och lösenordet bor i env under
    IMAP_PASSWORD_<SLUG> just för att en läsbehörighet på ss_mailboxes inte ska
    räcka för att läsa kundens mail (se poller.py).
    """
    storage = request.app.state.storage

    inkorgar = [
        m
        for m in await storage.list_mailboxes(tenant["tenant_id"])
        if m.get("provider") != "mock"
    ]

    slug = await _tenant_slug(storage, tenant["tenant_id"])

    # Den globala envvägen (IMAP_HOST/USER/PASSWORD) räknas INTE: den tillhör
    # ingen kund. Att den räknades gav kan_synka=true för varje nytt konto,
    # och synken hämtade då adminbrevlådan in i kundens ärenden (incident
    # 2026-09-29, se sync_inbox).

    rader = [
        {
            "id": m.get("id"),
            "address": m.get("address"),
            "provider": m.get("provider"),
            "status": m.get("status"),
            "host": host_for_mailbox(m),
            "last_sync_at": m.get("last_sync_at"),
            "last_error": m.get("last_error"),
            # Utan lösenord kan raden inte synkas. Det sägs rakt ut, så att
            # UI:t kan skilja "ingen inkorg" från "inkorg utan nyckel".
            # Sedan migration 077 räcker radens egen krypterade hemlighet —
            # env-vägen är kvar och vinner (se poller.losenord_for).
            "kan_synka": bool(host_for_mailbox(m)) and har_inloggning(m, slug),
            # Kopplad med inloggningen hos Google eller Microsoft (inkorg_oauth),
            # och om utskicken går från inkorgens egen adress.
            "inloggning": inkorg_oauth.leverantor_for(m),
            "skickar_fran": bool(inkorg_sandning.sandsatt(m, slug)),
            # Kan inte skicka men kan loggas in hos Google eller Microsoft: då är
            # det steget som saknas, och raden erbjuder det (Buddy 2026-12-10).
            "kan_logga_in": None if inkorg_sandning.sandsatt(m, slug) else inkorg_oauth.inloggning_for_inkorg(m),
            "syfte": m.get("syfte"),
            # Mejlservern nekade den senaste hämtningen: inkorgen behöver kopplas
            # om. Förut stod den som "Kopplad" bredvid felet (bildfynd B8).
            "behover_kopplas_om": imap_connector.ar_nekad(m.get("last_error")),
        }
        for m in inkorgar
    ]

    return {"mailboxes": rader, "kan_synka": any(r["kan_synka"] for r in rader)}


@router.get("/api/inbox/mailboxes/upptack")
async def upptack_inkorg(
    adress: str = Query(..., min_length=3, max_length=254),
    tenant: dict = Depends(require_tenant),
) -> dict:
    """Vem driver den här adressens mejl? Guiden i Inställningar → Inkorgar
    visar rätt steg för app-lösenordet utifrån svaret, och frågar efter en
    IMAP-server bara när varken domänen eller MX-posten känns igen."""
    svar = await upptack_imap(adress.strip().lower()) or {
        "provider": None, "host": None, "leverantor": None, "guide": "annan"
    }
    # Inloggningen hos Google eller Microsoft när adressens leverantör har en
    # och den är uppsatt i miljön (inkorg_oauth). Microsoft har inga
    # app-lösenord längre: utan inloggningen går en sådan adress inte att koppla.
    lev = {"gmail": "google", "outlook": "microsoft"}.get(str(svar.get("provider") or ""))
    svar["inloggning"] = lev if lev in inkorg_oauth.tillgangliga() else None
    svar["app_losenord"] = svar.get("provider") != "outlook"
    return svar


_OAUTH_FEL = {
    "ej_tillganglig": (404, "Inloggningen går inte att använda här ännu.", "Sign-in is not available here yet."),
    "ogiltigt_tillstand": (400, "Kopplingen gick inte att slutföra. Börja om.", "The connection could not be completed. Start again."),
    "fel_anvandare": (
        403, "Kopplingen startades av någon annan. Börja om från era egna inställningar.",
        "The connection was started by someone else. Start again from your own settings.",
    ),
    "tillstandet_har_gatt_ut": (400, "Det tog för lång tid. Börja om.", "It took too long. Start again."),
    "nekad_av_leverantoren": (
        400, "Inloggningen godkändes inte. Försök igen och godkänn åtkomsten till mejlen.",
        "The sign-in was not approved. Try again and allow access to the mailbox.",
    ),
    "ingen_fornyelsenyckel": (
        400, "Leverantören lämnade ingen bestående åtkomst. Försök igen.",
        "The provider did not grant lasting access. Try again.",
    ),
    "ingen_adress": (
        400, "Kontots mejladress gick inte att läsa. Försök igen, eller koppla med app-lösenord.",
        "The account's email address could not be read. Try again, or connect with an app password.",
    ),
    "reserverad_doman": (
        422, "Adressen ligger på en domän som Snajp skickar från och kan inte kopplas som inkorg.",
        "The address is on a domain Snajp sends from and cannot be connected as a mailbox.",
    ),
    "imap_nekad": (
        422, "Inloggningen lyckades men mejlservern släppte inte in oss. Kontrollera att IMAP är påslaget för kontot.",
        "The sign-in worked but the mail server did not let us in. Check that IMAP is enabled for the account.",
    ),
    "kundbesok": (
        403, "Under ett kundbesök kopplas ingen inkorg: det hade varit din egen.",
        "No mailbox is connected during a customer visit: it would have been your own.",
    ),
    "nyckel_saknas": (
        503, "Hemligheter kan inte sparas i den här miljön ännu. Hör av er till oss.",
        "Secrets cannot be stored in this environment yet. Contact us.",
    ),
}


def _oauthfel(kod: str) -> HTTPException:
    status, sv, en = _OAUTH_FEL.get(kod, (400, "Det gick inte.", "It did not work."))
    return HTTPException(status_code=status, detail={"kod": kod, "code": kod, "message": sv, "message_en": en, "meddelande": sv})


def _anvandare(request: Request) -> str | None:
    varde = (request.headers.get("x-snajp-user") or "").strip()
    try:
        return str(uuid.UUID(varde))
    except ValueError:
        return None


@router.get("/api/inbox/oauth")
async def inloggningar(tenant: dict = Depends(require_tenant)) -> dict:
    """Leverantörerna som går att logga in hos i den här miljön, och om en
    inkorg med app-lösenord kan skicka från sin egen adress."""
    return {
        "leverantorer": inkorg_oauth.tillgangliga(),
        "smtp": bool(get_settings().inkorg_smtp_sandning),
    }


class OauthStartRequest(BaseModel):
    model_config = {"extra": "forbid"}

    syfte: str = Field(default="leads", pattern=r"^(support|leads|bada)$")
    adress: str | None = Field(default=None, max_length=254)


@router.post("/api/inbox/oauth/{lev}/start", dependencies=[Depends(testlage.sparr)])
async def starta_inloggning(
    lev: str, payload: OauthStartRequest, request: Request, is_test: bool = Query(default=False),
    tenant: dict = Depends(require_tenant),
) -> dict:
    """Adressen hos Google eller Microsoft. Webben skickar användaren dit."""
    if is_test:
        raise _oauthfel("kundbesok")
    try:
        adress = inkorg_oauth.starta(
            tenant_id=tenant["tenant_id"], user_id=_anvandare(request), lev=lev,
            syfte=payload.syfte, adress=payload.adress,
        )
    except inkorg_oauth.Oauthfel as fel:
        raise _oauthfel(fel.kod) from None
    except IngenNyckelError:
        raise _oauthfel("nyckel_saknas") from None
    return {"adress": adress}


class OauthAterkomstRequest(BaseModel):
    model_config = {"extra": "forbid"}

    leverantor: str = Field(pattern=r"^(google|microsoft)$")
    kod: str = Field(min_length=1, max_length=4096)
    tillstand: str = Field(min_length=1, max_length=1000)


@router.post("/api/inbox/oauth/aterkomst", dependencies=[Depends(testlage.sparr)])
async def inloggningens_aterkomst(
    payload: OauthAterkomstRequest, request: Request, is_test: bool = Query(default=False),
    tenant: dict = Depends(require_tenant),
) -> dict:
    """Byter koden mot nycklar, provar IMAP-inloggningen och sparar inkorgen
    med förnyelsenyckeln krypterad. Adressen är kontots egen, ur leverantörens
    svar: den går inte att ange."""
    if is_test:
        raise _oauthfel("kundbesok")
    storage = request.app.state.storage
    lev = payload.leverantor
    try:
        tillstand = inkorg_oauth.las_tillstand(
            payload.tillstand, tenant_id=tenant["tenant_id"], user_id=_anvandare(request), lev=lev
        )
        nycklar = await inkorg_oauth.byt_kod(lev=lev, kod=payload.kod, tillstand=tillstand)
    except inkorg_oauth.Oauthfel as fel:
        raise _oauthfel(fel.kod) from None
    except IngenNyckelError:
        raise _oauthfel("nyckel_saknas") from None
    except inkorg_oauth.Leverantorsfel:
        logger.warning("Inloggningen hos %s gick inte att slutföra för %s.", lev, tenant["tenant_id"])
        raise _oauthfel("ogiltigt_tillstand") from None
    if not nycklar.fornyelse:
        raise _oauthfel("ingen_fornyelsenyckel")
    adress = nycklar.konto_epost
    if not adress:
        raise _oauthfel("ingen_adress")
    if avsandarval.ar_reserverad(adress):
        raise _oauthfel("reserverad_doman")
    # Provas innan något sparas, som app-lösenordet: ett konto utan IMAP
    # påslaget (Microsoft 365 där IT stängt det) ska sägas nu, inte vid synken.
    # Microsofts nyckel från bytet gäller IMAP-resursen (inkorg_oauth._MS_RESURS).
    fel = await imap_connector.prova_inloggning(
        inkorg_oauth.IMAP_VARD[lev], adress, imap_connector.xoauth2_losen(nycklar.atkomst)
    )
    if fel and not fel.startswith("Gick inte att nå"):
        raise _oauthfel("imap_nekad")
    try:
        hemlighet = kryptera({"oauth": lev, "fornyelse": nycklar.fornyelse})
    except IngenNyckelError:
        raise _oauthfel("nyckel_saknas") from None
    syfte = str(tillstand.get("s") or "leads")
    rad = await storage.upsert_mailbox(
        tenant["tenant_id"], provider=inkorg_oauth.PROVIDER[lev], address=adress, imap_host=None,
        secret_enc=hemlighet, syfte=syfte if syfte in ("support", "leads", "bada") else "leads",
    )
    logger.info("Inkorgen kopplad med inloggningen hos %s för %s.", lev, tenant["tenant_id"])
    return {
        "connected": True,
        "mailbox": {"id": rad.get("id"), "address": rad.get("address"), "provider": rad.get("provider"),
                    "inloggning": lev, "kan_synka": True, "skickar_fran": True},
    }


@router.post("/api/inbox/mailboxes", dependencies=[Depends(testlage.sparr)])
async def koppla_inkorg(
    request: Request,
    payload: KopplaInkorgRequest,
    tenant: dict = Depends(require_tenant),
) -> dict:
    """Kopplar kundens egen inkorg — självbetjäning (migration 077).

    Ordningen är kontraktet:

    1. Värden slås upp ur adressens domän (gmail/hotmail/outlook/icloud …),
       för en egen domän ur MX-posten (Google Workspace, Microsoft 365,
       Loopia …); först när ingen av dem känns igen krävs `imap_host`.
    2. Inloggningen PROVAS mot servern innan något sparas. Ett fel
       app-lösenord ska fångas här, med ett besked kunden kan agera på —
       inte vid första synken.
    3. Lösenordet Fernet-krypteras (samma nyckel som integrations-
       hemligheterna) och läggs på raden. Klartexten lever bara i det här
       anropet och loggas aldrig.

    Adressen får vara vilken som helst som kunden har lösenordet till —
    förifyllningen i UI:t är kontots e-post, men det är LÖSENORDET som är
    behörighetsbeviset, inte adressfältet.
    """
    storage = request.app.state.storage
    adress = payload.address.strip().lower()

    # En inkorgsadress bevisar inte att adressen är kundens: inloggningen provas
    # mot den värd anropet anger. En adress på avsändardomänen, svarsdomänen
    # eller plattformens domän är aldrig en kunds, och hade annars kunnat bli
    # svarsadress (eller From) på kundens utskick (granskningen av P2 2026-12-05).
    # Nekas före inloggningen: ingenting provas och ingenting sparas.
    if avsandarval.ar_reserverad(adress):
        raise HTTPException(
            status_code=422,
            detail={
                "kod": "reserverad_doman",
                "code": "reserverad_doman",
                "message": "The address is on a domain Snajp sends from and cannot be connected as a mailbox. "
                "Connect an address on your own domain or at your email provider.",
                "message_en": "The address is on a domain Snajp sends from and cannot be connected as a mailbox. "
                "Connect an address on your own domain or at your email provider.",
                "meddelande": "Adressen ligger på en domän som Snajp skickar från och kan inte kopplas som inkorg. "
                "Koppla en adress på er egen domän eller hos er mejlleverantör.",
            },
        )

    uppslag = None if payload.imap_host else await upptack_imap(adress)
    if uppslag:
        provider, host = uppslag["provider"], uppslag["host"]
    elif payload.imap_host:
        provider, host = "imap", payload.imap_host.strip().lower()
    else:
        raise HTTPException(
            status_code=400,
            detail=(
                "Vi känner inte igen mejlleverantören. Ange IMAP-värden "
                "(står i din mejlleverantörs inställningar), eller hör av dig så hjälper vi till."
            ),
        )

    # Google visar app-lösenordet som "abcd efgh ijkl mnop" och kopieringen
    # tar med mellanslagen — som Gmails IMAP nekar. Rått först (ett riktigt
    # lösenord kan innehålla mellanslag), sedan rensat; varianten som loggade
    # in är den som sparas.
    rensat = "".join(payload.app_losenord.split())
    kandidater = [payload.app_losenord]
    if rensat and rensat != payload.app_losenord:
        kandidater.append(rensat)

    losenord = payload.app_losenord
    fel: str | None = None
    for kandidat in kandidater:
        fel = await imap_connector.prova_inloggning(host, adress, kandidat)
        if fel is None:
            losenord = kandidat
            break
    if fel:
        if provider == "gmail" and len(rensat) != 16:
            # Det vanligaste felet är ett halvt inklistrat lösenord — säg det,
            # i stället för ett generiskt "nekades".
            fel = (
                "Ett app-lösenord från Google är exakt 16 tecken — det ni "
                f"klistrade in är {len(rensat)} tecken. Gå tillbaka till Google-kontot "
                "och kopiera hela koden."
            )
        raise HTTPException(status_code=422, detail=fel)

    try:
        hemlighet = kryptera({"losenord": losenord})
    except IngenNyckelError as orsak:
        # Miljö med riktig kunddata utan INTEGRATION_NYCKEL: vägra spara i
        # stället för att lagra klartext. Samma gräns som integrationerna.
        raise HTTPException(
            status_code=503,
            detail="Hemligheter kan inte sparas i den här miljön ännu. Hör av dig till oss.",
        ) from orsak

    rad = await storage.upsert_mailbox(
        tenant["tenant_id"],
        provider=provider,
        address=adress,
        # Kända providers härleder sin värd (host_for_mailbox); bara okända
        # behöver den utskriven — utom icloud, vars provider är 'imap'.
        imap_host=None if provider in ("gmail", "outlook") else host,
        secret_enc=hemlighet,
        syfte=payload.syfte,
    )
    return {
        "connected": True,
        "mailbox": {
            "id": rad.get("id"),
            "address": rad.get("address"),
            "provider": rad.get("provider"),
            "host": host,
            "kan_synka": True,
        },
    }


@router.delete("/api/inbox/mailboxes/{mailbox_id}")
async def koppla_ur_inkorg(
    request: Request, mailbox_id: str, tenant: dict = Depends(require_tenant)
) -> dict:
    """Kopplar ur en inkorg. Hemligheten dör med raden; mailen som redan
    hämtats ligger kvar som ärenden — de är kundens historik, inte kopplingens."""
    # Ett felformat id är "finns inte" (404), aldrig ett serverfel: Postgres
    # kastar på en ogiltig uuid (deps.kraev_uuid).
    kraev_uuid(mailbox_id, "Inkorgen")
    borttagen = await request.app.state.storage.delete_mailbox(tenant["tenant_id"], mailbox_id)
    if not borttagen:
        raise HTTPException(status_code=404, detail="Inkorgen finns inte.")
    return {"deleted": True}


@router.post("/api/inbox/sync", dependencies=[Depends(testlage.sparr)])
async def sync_inbox(
    request: Request, bakgrund: BackgroundTasks, tenant: dict = Depends(require_tenant)
) -> dict:
    """Hämtar nya mail från KUNDENS egna inkorgar nu.

    Routen synkade förut alltid mot de GLOBALA IMAP-inställningarna
    (IMAP_HOST/USER/PASSWORD) oavsett vilken tenant som frågade. Två fel i ett:

    1. **Fel inkorg.** I en flerkundsinstallation pekar de globala värdena på
       en enda brevlåda. Var den satt hade varje kunds synk hämtat samma mail —
       alltså en annan kunds post in i den här kundens ärenden. Att den inte var
       satt är hela skälet till att det aldrig hände.
    2. **Fel besked.** Var den inte satt svarade routen med namnen på tre
       miljövariabler. Kunden läser ett konfigurationsfel i sitt eget UI, för
       något bara vi kan åtgärda.

    Nu: kundens rader i `ss_mailboxes` synkas, en i taget, med samma väg som
    den periodiska pollern använder.

    ## Ingen global fallback (incident 2026-09-29)

    Den globala envvägen fanns kvar "för enkelinstallationer" och användes när
    kunden saknade egen inkorgsrad. Precis det fel punkt 1 varnar för hände
    sedan: värdena SATTES i main och development, och ett nytt testkonto som
    tryckte på knappen fick adminbrevlådans olästa mail inskrivna som sina
    egna ärenden (och markerade lästa i adminbrevlådan). En kund utan egen
    rad har ingen inkorg — punkt.

    ## Hämta snabbt, klassificera i bakgrunden (2026-09-21)

    Routen hämtade och LLM-processade förut ALLT innan den svarade. Proxyn
    ger en POST en enda tidsbudget, och några mail à ett triageanrop sprängde
    den varje gång: kunden fick "Assistenten har svårt att nå sin motor" fast
    synken arbetade — exakt samma fel som testmailsknappen hade (60,3 s
    uppmätt där, samma lösning här). Nu skrivs mailen in och svaret går
    direkt; klassificeringen körs i en bakgrundsuppgift och UI:t läser om
    listan medan facken och utkasten fylls i (`processing`-flaggan).
    """
    storage = request.app.state.storage
    tenant_id = tenant["tenant_id"]

    inkorgar = [
        m
        for m in await storage.list_mailboxes(tenant_id)
        if m.get("status") == "active" and m.get("provider") != "mock"
    ]

    if not inkorgar:
        return {
            "fetched": 0,
            "processed": 0,
            "connected": False,
            "processing": False,
            "error": "Ingen inkorg är kopplad ännu. Koppla er Gmail, Outlook eller iCloud under Inställningar → Mejl.",
        }

    slug = await _tenant_slug(storage, tenant_id)
    hamtade = 0
    oprocessade: list[str] = []
    fel: list[str] = []
    for mailbox in inkorgar:
        summering = await sync_mailbox(storage, tenant_id, slug, mailbox, bearbeta=False)
        hamtade += summering.get("fetched", 0)
        oprocessade += summering.get("email_ids", [])
        if summering.get("error"):
            fel.append(str(summering["error"]))

    if oprocessade:
        # Samma bakgrundsväg som testmailen: raderna finns redan i inkorgen,
        # klassificering och utkast fylls i medan UI:t pollar.
        mail = [m for m in [await storage.get_email(tenant_id, eid) for eid in oprocessade] if m]
        bakgrund.add_task(_processa_i_bakgrunden, storage, tenant_id, mail)

    return {
        "fetched": hamtade,
        "processed": 0,
        "connected": True,
        "processing": bool(oprocessade),
        "error": " ".join(fel) or None,
    }


@router.post("/api/inbox/ingest", status_code=201, dependencies=[Depends(testlage.sparr)])
async def ingest_external(
    request: Request, payload: IngestEmailRequest, tenant: dict = Depends(require_tenant)
) -> dict:
    """API-first-ingest: externa system postar inkommande mail hit."""
    storage = request.app.state.storage
    inbound = InboundEmail(
        provider="api",
        provider_message_id=payload.provider_message_id or f"api-{uuid.uuid4().hex}",
        from_email=payload.from_email,
        from_name=payload.from_name,
        subject=payload.subject,
        body_text=payload.body,
        automatutskick=payload.automatutskick,
        attachments=[
            InboundAttachment(
                filename=a.filename,
                content_type=a.content_type,
                data_url=a.data_url,
                is_image=a.content_type.startswith("image/")
                or bool(a.data_url and a.data_url.startswith("data:image/")),
                size_bytes=len(a.data_url or ""),
            )
            for a in payload.attachments[:5]
        ],
    )
    email = await ingest_email(storage, tenant["tenant_id"], inbound)
    if email is None:
        raise HTTPException(status_code=409, detail="Mejlet har redan tagits emot (dubblett).")
    outcome = await process_email(storage, tenant["tenant_id"], email)
    return {"email_id": email["id"], **outcome}


async def _visar_test_i_arenden(storage, tenant: dict) -> bool:
    """Test-/demokonton visar testmail under Ärenden, inte i en dold flik."""
    if tenant["tenant_id"] in (DEFAULT_TENANT_ID, PUBLIC_DEMO_TENANT_ID):
        return True
    rad = await storage.get_tenant(tenant["tenant_id"])
    slug = (rad or {}).get("slug") or ""
    # Samma regel som testläget (app/testlage.py): också den delade `testkund`.
    return testlage.ar_testkund_slug(slug)


@router.get("/api/inbox")
async def list_inbox(
    request: Request,
    tenant: dict = Depends(require_tenant),
    status: str | None = Query(default=None),
    category: str | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    is_test: bool | None = Query(default=None),
    klass: str | None = Query(default=None),
) -> dict:
    if klass is not None and klass not in ("support", "lead", "ej_relaterat", "kontomejl"):
        raise HTTPException(status_code=422, detail="klass är support, lead, ej_relaterat eller kontomejl.")
    storage = request.app.state.storage
    visar = await _visar_test_i_arenden(storage, tenant)
    lager = is_test
    if lager is None and not visar:
        lager = False
    emails = await storage.list_emails(
        tenant["tenant_id"],
        status=status,
        category=category,
        search=q,
        limit=limit,
        is_test=lager,
        klass=klass,
    )
    counts: dict[str, int] = {}
    status_counts: dict[str, int] = {}
    for email in emails:
        if email.get("classification"):
            key = email["classification"]["category"]
            counts[key] = counts.get(key, 0) + 1
        status_counts[email["status"]] = status_counts.get(email["status"], 0) + 1
    return {
        "emails": emails,
        "category_counts": counts,
        "status_counts": status_counts,
        "visar_test_i_arenden": visar,
    }


async def _lamna_supportkedjan(storage, tid: str, rad: dict) -> None:
    """Ett mejl som omklassas bort från support tar med sig sitt ärende och
    sitt utkast: annars står ärendet kvar som eskalerat (FelOchEskaleringar
    räknar ss_tickets) och utkastet väntar på godkännande för evigt."""
    utkast = rad.get("draft") or {}
    if utkast.get("status") == "pending":
        await storage.update_draft(tid, utkast["id"], status="rejected")
        await storage.add_review(tid, draft_id=utkast["id"], action="reject", edited_content=None)
    if rad.get("ticket_id"):
        await storage.update_ticket(tid, rad["ticket_id"], status="closed")


@router.post("/api/inbox/sortera")
async def sortera(request: Request, payload: SorteraRequest, tenant: dict = Depends(require_tenant)) -> dict:
    """Provsortera (Anton 2026-10-04: "testa i realtid innan vi automatiserar").

    Kör samma klassning som inkorgen (regler → Jev → standard) på de valda
    mejlen och svarar med förslaget. Utan `tillampa` skrivs ingenting. Med
    `tillampa` skrivs klassen med sin riktiga källa (regel/jev/syfte, inte
    'manuell': det var maskinen som avgjorde) och mejlet flyttar som vid en
    omklassning. Ett lead blir här inget prospekt; det gör bara den
    automatiska vägen (processor._hantera_lead).
    """
    storage = request.app.state.storage
    tid = tenant["tenant_id"]
    lage = jev_lage()
    syften = {str(m.get("id")): str(m.get("syfte") or "support") for m in await storage.list_mailboxes(tid)}
    ids = list(dict.fromkeys(payload.email_ids))
    if payload.status:
        # Bulkläget kör bara kodreglerna: Jev på 200 mejl i ett anrop är
        # minuter, och utskicken som ska bort fångas av reglerna.
        lage = "off"
        ids += [e["id"] for e in await storage.list_emails(tid, status=payload.status, limit=200, is_test=None)]
    forslag = []
    for email_id in dict.fromkeys(ids):
        kraev_uuid(email_id, "mejlet")
        rad = await storage.get_email(tid, email_id)
        if not rad:
            continue
        utfall = await klassa(
            storage, tid, rad, syfte=syften.get(str(rad.get("mailbox_id")), "support"), med_jev=lage != "off"
        )
        # Ett mejl som pipelinen ännu inte släppt (new/processing) klassas av
        # den strax och skriver då över; tillämpning där vore en kapplöpning
        # (lokalt prov 2026-10-04: klassen skrevs över sex sekunder senare).
        hoppad = rad.get("status") in ("new", "processing")
        if payload.tillampa and not hoppad:
            andring = {"klass": utfall["klass"], "klass_kalla": utfall["kalla"]}
            if utfall["klass"] != "support":
                andring["status"] = utfall["klass"]
                await _lamna_supportkedjan(storage, tid, rad)
            await storage.update_email(tid, email_id, **andring)
            await storage.log_decision(
                tid, email_id=email_id, event="klassning",
                detail={"klass": utfall["klass"], "kalla": utfall["kalla"], "stodrad": utfall.get("stodrad"), "av": "provsortera"},
            )
        forslag.append({
            "email_id": email_id,
            "nuvarande": rad.get("klass"),
            "klass": utfall["klass"],
            "kalla": utfall["kalla"],
            "jev": utfall.get("jev"),
            "hoppad": payload.tillampa and hoppad,
        })
    return {"jev": lage, "tillampat": payload.tillampa, "forslag": forslag}


@router.post("/api/inbox/{email_id}/klassa")
async def klassa_om(
    request: Request, email_id: str, payload: KlassaRequest, tenant: dict = Depends(require_tenant)
) -> dict:
    """Manuell omklassning (migration 084): människan rättar Jev eller regeln.
    Beslutet loggas med källa 'manuell' så det går att mäta Jev mot
    människan. Ett mejl som blir 'lead' flyttar till leads-inkorgen, ett
    som blir 'ej_relaterat' döljs; ett som blir 'support' går tillbaka till
    'new' så nästa processa-om tar det."""
    kraev_uuid(email_id, "mejlet")
    storage = request.app.state.storage
    rad = await storage.get_email(tenant["tenant_id"], email_id)
    if not rad:
        raise HTTPException(status_code=404, detail="Mejlet finns inte.")
    if payload.klass != "support":
        await _lamna_supportkedjan(storage, tenant["tenant_id"], rad)
    ny_status = {"lead": "lead", "ej_relaterat": "ej_relaterat", "support": "new"}[payload.klass]
    uppdaterad = await storage.update_email(
        tenant["tenant_id"], email_id, klass=payload.klass, klass_kalla="manuell", status=ny_status
    )
    await storage.log_decision(
        tenant["tenant_id"], email_id=email_id, event="omklassning",
        detail={"fran": rad.get("klass"), "till": payload.klass, "av": "manuell"},
    )
    return {"email": uppdaterad}


@router.get("/api/inbox/{email_id}")
async def get_email(
    request: Request, email_id: str, tenant: dict = Depends(require_tenant)
) -> dict:
    email = await request.app.state.storage.get_email(tenant["tenant_id"], email_id)
    if not email:
        raise HTTPException(status_code=404, detail="Mejlet finns inte.")
    return email


@router.post("/api/inbox/{email_id}/takeover")
async def takeover(
    request: Request, email_id: str, tenant: dict = Depends(require_tenant)
) -> dict:
    """Mänsklig handläggare tar över ärendet manuellt."""
    storage = request.app.state.storage
    email = await storage.get_email(tenant["tenant_id"], email_id)
    if not email:
        raise HTTPException(status_code=404, detail="Mejlet finns inte.")
    if email.get("draft") and email["draft"]["status"] == "pending":
        await storage.update_draft(tenant["tenant_id"], email["draft"]["id"], status="rejected")
        await storage.add_review(
            tenant["tenant_id"], draft_id=email["draft"]["id"], action="takeover"
        )
    await storage.update_email(tenant["tenant_id"], email_id, status="taken_over")
    await storage.log_decision(
        tenant["tenant_id"], email_id=email_id, event="taken_over",
        detail={"by": "human", "note": "Manuellt övertaget i dashboarden."},
    )
    return {"status": "taken_over"}


@router.post("/api/inbox/{email_id}/hanterad")
async def markera_hanterad(
    request: Request,
    email_id: str,
    payload: HanteradRequest | None = None,
    tenant: dict = Depends(require_tenant),
) -> dict:
    """Bocka av (eller ångra avbockningen av) ett mail i inkorgen.

    Skild från `status` med flit (migration 071): status bär pipelinens
    tillstånd, hanterad_at bär människans. En medarbetare ska kunna bocka av
    ett eskalerat mail som lösts i telefon utan att röra pipelinespåret.
    """
    storage = request.app.state.storage
    hanterad = payload.hanterad if payload else True
    updated = await storage.update_email(
        tenant["tenant_id"], email_id, hanterad=hanterad
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Mejlet finns inte.")
    await storage.log_decision(
        tenant["tenant_id"], email_id=email_id,
        event="hanterad" if hanterad else "ohanterad",
        detail={"by": "human"},
    )
    return {"email_id": email_id, "hanterad_at": updated.get("hanterad_at")}


@router.post("/api/inbox/{email_id}/processa-om")
async def processa_om_mail(
    request: Request, email_id: str, tenant: dict = Depends(require_tenant)
) -> dict:
    """Kör om processeringen för ett mail som fastnat i `failed`.

    ## Varför den finns

    Ett mail som failar i processeringen är annars förlorat på riktigt:
    IMAP-hämtningen markerade det läst i källinkorgen, så det kommer aldrig
    igen den vägen, och ingen annan kodväg rör en failed-rad. Uppmätt
    2026-09-05: Geminis kredit tog slut, tre riktiga mail fick status failed,
    och den enda återvägen hade varit handskriven SQL. Leads-körningar har
    haft sin `processa_om` sedan tidigare — det här är inkorgens motsvarighet.

    ## Bara failed

    Ett mail som redan processats klart har kund, ärende, konversation och
    eventuellt utkast. En omkörning där hade skapat ett ANDRA ärende för
    samma mail. Failed-raderna föll däremot i triagen — före CRM-stegen — så
    en omkörning från det läget dubblerar ingenting. Därav 409 för allt som
    inte är failed: begränsningen är vad som gör endpointen ofarlig.
    """
    storage = request.app.state.storage
    email = await storage.get_email(tenant["tenant_id"], email_id)
    if not email:
        raise HTTPException(status_code=404, detail="Mejlet finns inte.")
    # 'new' hör hit sedan avtalsgrinden och supportbudgeten (070/071-arbetet):
    # ett mail som stoppades FÖRE triagen ligger kvar som new utan CRM-rader,
    # så en omkörning därifrån dubblerar lika lite som från failed.
    if email.get("status") not in ("failed", "new"):
        raise HTTPException(
            status_code=409,
            detail=f"Mejlet har status {email.get('status')!r} — bara misslyckade eller nya mejl kan köras om.",
        )

    # Testläget (app/testlage.py): en körning av supportagenten på ett mejl är
    # ett meddelande i mejlets ärende (högst MAX_MEDDELANDEN, 429
    # `testlage_meddelanden`) och, första gången i dag, ett ärende ur dygnets
    # tak (429 `testlage_dagstak`, `tak` = 'arenden'). Ett testmejl som räknades
    # när det lästes in kostar ingen ny ärendeplats samma dygn. Platserna
    # släpps om körningen faller.
    arende = (
        await testlage.boka_supportmeddelande(storage, tenant["tenant_id"], nyckel=testlage.mejlnyckel(email_id))
        if await testlage.ar_testlage(storage, tenant["tenant_id"], slug=testlage.slug_ur(tenant))
        else None
    )
    try:
        await storage.log_decision(
            tenant["tenant_id"],
            email_id=email_id,
            event="reprocessed",
            detail={"note": "Manuell omkörning efter fel."},
        )
        resultat = await process_email(storage, tenant["tenant_id"], email)
    except BaseException:
        await testlage.slapp_arende(storage, tenant["tenant_id"], arende)
        raise
    return {"email_id": email_id, **resultat}


@router.post("/api/inbox/{email_id}/befordra")
async def befordra_testmail(
    request: Request, email_id: str, tenant: dict = Depends(require_tenant)
) -> dict:
    """Flyttar ett testmail till skarpa ärenden.

    Sätter is_test=false på mailet och det länkade ärendet. Ingen kopia —
    samma rad byter lager.
    """
    storage = request.app.state.storage
    email = await storage.get_email(tenant["tenant_id"], email_id)
    if not email:
        raise HTTPException(status_code=404, detail="Mejlet finns inte.")
    updated = await storage.update_email(tenant["tenant_id"], email_id, is_test=False)
    ticket_id = (updated or email).get("ticket_id")
    if ticket_id:
        await storage.update_ticket(tenant["tenant_id"], ticket_id, is_test=False)
    await storage.log_decision(
        tenant["tenant_id"],
        email_id=email_id,
        event="befordrad",
        detail={"from": "test", "to": "skarpt"},
    )
    return {"email": updated or email, "andrad": True}
