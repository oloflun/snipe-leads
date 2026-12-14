"""API-nyckel-autentisering (X-API-Key) — multi-tenant.

Varje nyckel mappar till exakt en tenant:
- Demo-nyckeln (config) → default-tenanten Nordlys Handel.
- snajp_live_-nycklar → sha256-uppslag i lagringen → nyckelns tenant.
- Master-nyckeln är administrativ (skapa tenants/nycklar) och har INGEN tenant —
  den kan därför inte användas mot kunddata-endpoints.
- Granskarens sessionsnycklar (`snajp_gsess_`, uppgift 2.1) → sessionens kund, bara
  läsningar (`_granskartenant`).
"""

import hmac
from uuid import UUID

from fastapi import Header, HTTPException, Request

from .. import omfang as omfang_modul
from .. import roller
from ..granskare import session as granskarsession
from ..config import DEFAULT_TENANT_ID, DEFAULT_TENANT_NAME, DEFAULT_TENANT_SLUG, get_settings


def kraev_uuid(varde: str, vad: str) -> str:
    """Ett id ur sökvägen som GÅR att slå upp — annars 404, aldrig 500.

    Postgres kastar på `'inte-ett-uuid'::uuid`, och utan den här kontrollen
    bubblar det upp som ett ohanterat undantag. Uppmätt mot dev-deployen:
    /api/tickets/inte-ett-uuid och /api/customers/inte-ett-uuid/history svarade
    båda 500, liksom /api/leads/prospects/{id}.

    Ett 500 är fel svar på ett felformat id av två skäl. Det säger att VI
    gick sönder när det var anroparen som skrev fel. Och i webbappen faller
    felet ur "finns inte"-grenen och landar i den allmänna felrutan, så
    användaren får "Kunde inte hämta bolaget (status 500)" i stället för
    "Bolaget finns inte".

    404 och inte 422, av samma skäl som endpointsen redan svarar 404 på ett
    okänt id: ett felformat id och ett id som inte finns ska inte gå att
    skilja åt utifrån. Annars blir svaret en uppräkningskanal.
    """
    try:
        UUID(varde)
    except (ValueError, AttributeError, TypeError):
        raise HTTPException(status_code=404, detail=f"{vad} finns inte.") from None
    return varde


async def require_api_key(
    request: Request, x_api_key: str | None = Header(default=None)
) -> dict:
    if not x_api_key:
        raise HTTPException(status_code=401, detail="X-API-Key saknas.")
    if x_api_key.startswith(granskarsession.SESSION_PREFIX):
        return await _granskartenant(request, x_api_key)
    granskarsession.satt_endast_lasning(False)
    settings = get_settings()
    if x_api_key == settings.snajp_demo_api_key:
        return {"tenant_id": DEFAULT_TENANT_ID, "tenant_name": DEFAULT_TENANT_NAME, "master": False,
                "tenant_slug": DEFAULT_TENANT_SLUG}
    # Konstant tid: en jämförelse med `==` avslöjar genom svarstiden hur långt en gissning stämmer.
    if settings.snajp_master_api_key and hmac.compare_digest(x_api_key.encode(), settings.snajp_master_api_key.encode()):
        return {"tenant_id": None, "tenant_name": "master", "master": True}
    record = await request.app.state.storage.validate_api_key(x_api_key)
    if record:
        return {
            "tenant_id": record["tenant_id"],
            "tenant_name": record["tenant_name"],
            "master": False,
            # Nycklar från före migration 160 saknar kolumnen och når allt.
            "omfang": list(record.get("omfang") or ["*"]),
            "nyckel_id": str(record.get("id") or ""),
            # Kundens slug ur samma uppslag (validate_api_key). Testläget
            # (app/testlage.py) avgör en vanlig kund på den utan ny läsning.
            # None när lagret inte bär den: då slås kunden upp.
            "tenant_slug": record.get("tenant_slug"),
        }
    raise HTTPException(status_code=401, detail="Ogiltig API-nyckel.")


async def _granskartenant(request: Request, nyckel: str) -> dict:
    """Granskarens sessionsnyckel (uppgift 2.1, app/granskare/session.py), i stället för
    kundens nyckel. Grinden sitter HÄR, där varje nyckel prövas, så att ingen väg kan
    glömma den (INV-GRANSK-001):

    - Kunden kommer ur sessionens rad, aldrig ur anropet: bara ärendets kund nås.
    - Bara läsningar. Varje annan metod nekas med 403 `granskare_las`, före vägen.
    - Ingen master-rätt och ingen hjälprätt: `master` är falsk och kunden är ärendets,
      så adminvägarna (`require_master_key`) svarar 403 och hjälpens vägar 404.
    - Med brytaren av, eller en session som inte gäller: samma 401 som en okänd nyckel.

    Nyckeln skrivs aldrig i ett fel eller en logg (INV-GRANSK-003)."""
    rad = await granskarsession.las_session(request.app.state.storage, nyckel)
    if rad is None:
        raise HTTPException(status_code=401, detail="Ogiltig API-nyckel.")
    if not granskarsession.far_anvandas(request.method):
        raise HTTPException(status_code=403, detail=dict(granskarsession.NEKAD_SKRIVNING))
    # Rapportörens roll och insyn (resten av K2), ur ärendet och registret. Ett ärende
    # från en plattformsadmins kundbesök har ingen kundanvändares vy: samma 401.
    rapportor = await granskarsession.rapportoren(request.app.state.storage, rad)
    if rapportor is None:
        raise HTTPException(status_code=401, detail="Ogiltig API-nyckel.")
    # Märket för läsningar som annars skriver: `ar_kundbesok` (och därmed
    # `neka_kundbesok`) och GET /api/leads/produkter, som då inte flyttar kundens lista.
    request.state.granskare = True
    # Samma märke för koden som läser utan `request` (`granskarsession.endast_lasning`).
    granskarsession.satt_endast_lasning(True)
    _satt_granskarens_anvandare(request, str(rad["biljett_id"]))
    return {
        "tenant_id": rad["tenant_id"],
        "tenant_name": rad["kund_tenant_slug"],
        "master": False,
        "omfang": ["*"],
        "nyckel_id": "",
        "tenant_slug": rad["kund_tenant_slug"],
        "granskare": {
            "biljett_id": rad["biljett_id"],
            "arende_id": rad["arende_id"],
            "kund_workspace_id": rad["kund_workspace_id"],
            "kund_tenant_slug": rad["kund_tenant_slug"],
            "giltig_till": rad["giltig_till"],
            "rapportor": rapportor.ut(),
        },
        # Omfånget `_satt_anvandaromfang` sätter i stället för rubrikernas.
        "granskarens_omfang": rapportor.omfang,
    }


def _satt_granskarens_anvandare(request: Request, biljett_id: str) -> None:
    """Användaren i anropet är biljettens id, vilket `X-Snajp-User` anropet än bär (K2b).

    Vägar som läser huvudet direkt (kalenderkopplingen, inkorgens inloggning, lägesbilden,
    triagen, CRM-API:ts aktör) ser då granskarens egen användare och aldrig en annan, också
    när huvudet förs med, upprepas eller fattas. Webben skickar samma id
    (`lib/snajp/tenant.ts`). Huvudet byts i anropets scope, och requestens sparade huvuden
    släpps, så att varje läsning efter nyckelns prövning ser det nya värdet."""
    namn = omfang_modul.RUBRIK_ANVANDARE.encode("latin-1")
    huvuden = [(n, v) for n, v in request.scope.get("headers") or [] if n.lower() != namn]
    huvuden.append((namn, biljett_id.encode("latin-1")))
    request.scope["headers"] = huvuden
    request.__dict__.pop("_headers", None)


async def require_tenant(
    request: Request, x_api_key: str | None = Header(default=None)
) -> dict:
    """Nyckel med tenant-koppling — krävs för alla kunddata-endpoints.

    En nyckel med omfång (app/crm/nycklar.py) når bara CRM-API:t. Den avvisas
    HÄR, i den dependency varje kunddata-endpoint redan har, så att en ny
    endpoint inte kan glömma kontrollen: nyckeln Buddy lägger i sitt CRM ska
    inte kunna läsa inkorgen eller skicka utkast.
    """
    tenant = await require_api_key(request, x_api_key)
    if not tenant["tenant_id"]:
        raise HTTPException(
            status_code=403,
            detail="Master-nyckeln är administrativ och kan inte användas mot kunddata.",
        )
    if "*" not in tenant.get("omfang", ["*"]):
        raise HTTPException(
            status_code=403,
            detail="Nyckeln gäller bara CRM-API:t under /api/crm/v1.",
        )
    # Roller och insyn (planen P11, app/omfang.py). Här och i
    # require_crm_nyckel, så att ingen kundväg kan glömma dem.
    await _satt_anvandaromfang(request, tenant)
    return tenant


async def _satt_anvandaromfang(request: Request, tenant: dict) -> None:
    """Användarens roll och insyn ur rubrikerna, för en nyckel med fullt
    omfång. Nyckeln finns bara på servern (webbens proxy): rubrikerna kan bara
    begränsa det den ger. Utan rubriker (schemaläggaren, en integration med
    egen nyckel) gäller hela kunden, som före P11.

    Granskarens session (resten av K2) får rapportörens omfång ur registret
    (`_granskartenant`), och rubrikerna läses inte alls: webben bygger dem åt en
    webbläsare utan inloggning, och granskaren ska se exakt det rapportören ser."""
    if tenant.get("granskare"):
        anvandaromfang = tenant["granskarens_omfang"]
    else:
        anvandaromfang = omfang_modul.ur_rubriker(request.headers)
    omfang_modul.satt(anvandaromfang)
    if anvandaromfang is not None:
        tenant["anvandaromfang"] = anvandaromfang
        _prova_skrivratt(request, anvandaromfang)
        await _prova_adressens_id(request, tenant["tenant_id"])


def _nekad(status: int, code: str, message: str, meddelande: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, "message": message, "meddelande": meddelande})


def _vagens_mall(request: Request) -> str:
    rutt = request.scope.get("route")
    return str(getattr(rutt, "path", None) or request.url.path)


def _prova_skrivratt(request: Request, o: "omfang_modul.Omfang") -> None:
    """En läsare skriver aldrig, och en skrivning kräver sin handling i
    rolltabellen (app/roller.py:SKRIVHANDLINGAR). En väg utan handling
    släpps bara för ägare och admin; INV-SEC-020 kräver att varje väg har en."""
    metod = request.method.upper()
    if metod in ("GET", "HEAD", "OPTIONS"):
        return
    if o.roll == "lasare":
        raise _nekad(403, "lasroll",
                     "Your account can read but not change anything.",
                     "Ditt konto har läsbehörighet: du kan följa allt men inte ändra något.")
    handling = roller.skrivhandling(metod, _vagens_mall(request))
    tillats = o.roll in ("agare", "admin") if handling is None else o.far(handling)
    if not tillats:
        raise _nekad(403, "roll_saknar_ratt",
                     "Your role does not allow this. Ask an owner or admin.",
                     "Din roll får inte göra det här. Be en ägare eller admin.")


#: Adressens id som prövas mot insynen före vägen: (parameter, vägprefix eller
#: None för alla vägar, vad som slås upp). Ett id utanför insynen och ett id som
#: inte finns ger samma 404, så att svaret inte säger att raden finns.
_ADRESSENS_ID: tuple[tuple[str, str | None, str], ...] = (
    ("prospect_id", None, "prospekt"),
    ("thread_id", None, "trad"),
    ("item_id", "/api/leads/queue/", "ko"),
    ("job_id", "/api/leads/korningar/", "korning"),
    ("task_id", "/api/leads/uppgifter/", "uppgift"),
)


async def _prova_adressens_id(request: Request, tenant_id: str) -> None:
    if omfang_modul.aktivt() is None:
        return
    storage = request.app.state.storage
    mall = _vagens_mall(request)
    for parameter, prefix, slag in _ADRESSENS_ID:
        varde = request.path_params.get(parameter)
        if varde is None or (prefix and not mall.startswith(prefix)):
            continue
        try:
            UUID(str(varde))
        except (ValueError, TypeError):
            raise _finns_inte() from None
        if slag == "prospekt":
            rad = await storage.get_prospect(tenant_id, str(varde))
        elif slag == "trad":
            rad = await storage.get_outreach_thread(tenant_id, str(varde))
        elif slag == "ko":
            rad = await storage.get_send_queue_item(tenant_id, str(varde))
        elif slag == "uppgift":
            # Utan `klar` läser metoden bara uppgiften, filtrerad på insynen.
            rad = await storage.update_lead_task(tenant_id, str(varde))
        else:
            rad = await storage.get_leads_korning(tenant_id, str(varde), arbetsminne=False)
        if rad is None:
            raise _finns_inte()


def _finns_inte() -> HTTPException:
    return _nekad(404, "finns_inte", "Not found.", "Finns inte.")


def finns_inte() -> HTTPException:
    """Samma 404 som adressens id utanför insynen, för vägar som slår upp
    själva (en rad utanför insynen ska inte gå att skilja från en som saknas)."""
    return _finns_inte()


async def require_crm_nyckel(
    request: Request, x_api_key: str | None = Header(default=None)
) -> dict:
    """Nyckel med tenant-koppling, med eller utan omfång. Bara för CRM-API:t,
    där varje endpoint själv kräver sitt omfång (app/api/crm_v1.py).

    Demonyckeln avvisas: den står som standardvärde i källkoden och är därmed
    känd, och demokunden har ingen arbetsyta som kan bära tillägget (2026-11-30,
    handoffen § 5; se app/crm/tillgang.py)."""
    if x_api_key and x_api_key == get_settings().snajp_demo_api_key:
        raise HTTPException(
            status_code=403,
            detail={"code": "addon_missing",
                    "message": "The demo key cannot be used with Snajp CRM.",
                    "meddelande": "Demonyckeln går inte att använda mot Snajp CRM."},
        )
    tenant = await require_api_key(request, x_api_key)
    if not tenant["tenant_id"]:
        raise HTTPException(
            status_code=403,
            detail="Master-nyckeln är administrativ och kan inte användas mot kunddata.",
        )
    # Webbens proxy når CRM-API:t med kundens nyckel med fullt omfång och den
    # inloggades rubriker: samma roller och insyn som kundvägarna (granskningen
    # M1). En nyckel med begränsat omfång är en integration och bär inga.
    if "*" in tenant.get("omfang", ["*"]):
        await _satt_anvandaromfang(request, tenant)
    return tenant


async def require_master_key(
    request: Request, x_api_key: str | None = Header(default=None)
) -> dict:
    tenant = await require_api_key(request, x_api_key)
    if not tenant["master"]:
        raise HTTPException(status_code=403, detail="Kräver master-nyckel.")
    # Åtkomstloggen (migration 123): varje godkänt master-anrop ger en rad i
    # audit_logs. Här och bara här, så att ingen admin-endpoint kan glömmas
    # (INV-SEC-013). Kastar aldrig.
    from .adminlogg import logga_masteranrop

    await logga_masteranrop(request)
    return tenant


async def kraev_supportatkomst(request: Request) -> None:
    """Adminvägarna som läser en kunds INNEHÅLL (inkorgen, utkasten,
    leadsunderlaget, bolagets kedja, kunskapsbasprovet): med flaggan
    SUPPORTATKOMST_KRAVS på nekas de tills kunden själv har tillåtit åtkomst
    (app/api/sakerhet.py, migration 201). Av som standard: då gör beroendet
    ingenting.

    Läggs på vägen EFTER routerns `require_master_key`, så att också ett
    nekat försök står i åtkomstloggen (INV-SEC-013)."""
    if not get_settings().supportatkomst_kravs:
        return
    from .. import supportatkomst
    from .adminlogg import _uuid

    tenant_id = _uuid((request.path_params or {}).get("tenant_id")) or _uuid(request.query_params.get("tenant_id"))
    if tenant_id and await supportatkomst.galler(request.app.state.storage, tenant_id):
        return
    raise HTTPException(status_code=403, detail=supportatkomst.SAKNAS)


#: Det FastAPI läser som falskt i en bool-parameter. Allt annat som står i
#: `is_test` räknas som kundbesök (andra rättningsrundan av P2 2026-12-06):
#: FastAPI läser yes, on, t och y som sant, och ägarkontrollen godtog förut
#: bara true och 1, så en annan stavning nådde ägarkontrollen.
_FALSKT = frozenset({"0", "off", "f", "false", "n", "no"})


def ar_kundbesok(request: Request) -> bool:
    """Bär anropet kundbesökets märke i frågesträngen? Proxyn
    (app/api/snajp-support/_auth.ts) lägger `is_test=true` på varje skrivning
    under ett kundbesök, och ersätter då ett `is_test` som klienten själv skrivit.
    Varje värde prövas: `?is_test=false&is_test=true` är ett kundbesök, och
    varje värde som inte är uttryckligen falskt (`_FALSKT`) räknas.

    En definition: spår D och spår A hade var sin, och den senare skuggade den
    förra (granskningen av samlat, småsak 1). Den som gällde, A:s strängare,
    står kvar.

    Granskarens session (uppgift 2.1) räknas alltid som ett kundbesök: den skriver aldrig,
    och en läsning som annars flyttar kundens data ska inte göra det åt den."""
    if getattr(request.state, "granskare", False):
        return True
    return any(str(v).strip().lower() not in _FALSKT for v in request.query_params.getlist("is_test"))


def neka_kundbesok(meddelande: str, message: str):
    """Beroende för en väg som bara kunden själv får använda (P10): nekar med 403
    `kundbesok` när frågesträngen bär kundbesökets märke.

    Kroppens `is_test` räcker inte ensam. Proxyn kan bara lägga fältet i en kropp
    som är ett JSON-objekt, och Pythons json.loads läser också UTF-16: en sådan
    kropp gick förbi proxyn orörd och togs här emot som kundens egen skrivning
    (granskningen 2026-12-06, fynd 1a). Frågesträngen sätts av proxyn på varje
    skrivning, oavsett kropp. Vägarna prövar kroppens fält också."""

    async def _neka(request: Request) -> None:
        if ar_kundbesok(request):
            raise HTTPException(status_code=403, detail={"code": "kundbesok", "meddelande": meddelande, "message": message})

    return _neka


async def require_bookkeeping_tenant(
    request: Request, x_api_key: str | None = Header(default=None)
) -> dict:
    """Tenant MED bookkeeping-paketet — grinden för /api/kvitton och /api/bookkeeping.

    Produktgrinden satt tidigare enbart i webbens och portalens proxyer
    (granskningsfynd snipe-h12): en tenant utan bookkeeping-paketet men med
    sin giltiga nyckel nådde motorn direkt mot backenden. Nu speglas webbens
    beteende här:

    - 404 och inte 403 — en yta man inte betalar för ska inte gå att skilja
      från en som inte finns (samma resonemang som kraev_uuid ovan).
    - `products is None` betyder "ingen kopplad arbetsyta" (configfil-kunder,
      demo-tenanten) och släpps igenom — där är webbens entitlement-grind
      fortfarande enda vakten, precis som före den här grinden. Att stänga
      på okänt hade fällt varje kund som lades upp före migration 061.
    """
    tenant = await require_tenant(request, x_api_key)
    products = await request.app.state.storage.get_tenant_products(tenant["tenant_id"])
    if products is not None and "bookkeeping" not in products:
        raise HTTPException(status_code=404, detail="Sidan finns inte.")
    return tenant


#: Felkoderna från `require_mejlratt`, med text på båda språken i samma form som
#: vägarnas egna fel (`detail.code`, `meddelande`, `message`, `message_en`).
_AGARFEL: dict[str, tuple[str, str]] = {
    "demo": ("I demon ändras ingenting.", "Nothing is changed in the demo."),
    "kundbesok": (
        "Under ett kundbesök ändras inte kundens mejlinställningar.",
        "The customer's email settings are not changed during a customer visit.",
    ),
    # Koden heter som förut (gränssnittet och förhandsvisningen läser den), men
    # sedan beslutet 2026-12-06 släpper den igenom ägare och admin.
    "bara_agare": (
        "Bara arbetsytans ägare och admin kan ändra hur ni skickar mejl.",
        "Only the workspace owner and admins can change how you send email.",
    ),
}


def _agarfel(kod: str) -> HTTPException:
    sv, en = _AGARFEL[kod]
    return HTTPException(
        status_code=403, detail={"kod": kod, "code": kod, "message": en, "message_en": en, "meddelande": sv}
    )


async def _ar_testkund(request: Request, tenant: dict) -> bool:
    """Bär kunden en testkunds slug (`testlage.ar_testkund_slug`)? Sluggen ur nyckelns
    uppslag, annars ur kundraden. Ett läsfel ger nej: demospärren står då kvar."""
    from .. import testlage

    slug = testlage.slug_ur(tenant)
    if slug is None:
        try:
            rad = await request.app.state.storage.get_tenant(tenant["tenant_id"])
        except Exception:  # noqa: BLE001 - spärren står kvar
            return False
        slug = (rad or {}).get("slug")
    return testlage.ar_testkund_slug(slug)


async def require_mejlratt(
    request: Request,
    x_api_key: str | None = Header(default=None),
    x_snajp_user: str | None = Header(default=None),
    x_snajp_demo: str | None = Header(default=None),
) -> dict:
    """Kundens nyckel, och den inloggade får handlingen `mejl` i rolltabellen:
    ägare och admin (P2, tillägg A punkt 2; P11; orkestratörens beslut
    2026-12-06, docs/BESLUT.md). För vägarna som ändrar hur kunden skickar:
    mejlvalet, avsändarna och egen domän. Säljare och läsare nekas.

    Rollen läses som de nyare vägarna läser den inloggade: Next-proxyn sätter
    X-Snajp-User ur sessionen (aldrig från klienten), och huvudet når hit bara
    med kundens egen nyckel, som bara webbservern har. Rollen slås upp i
    arbetsytan (`list_notismottagare`, samma uppslag som kalenderns värdar).
    Rollen räknas ur det lagrade värdet med `roller.roll_ur` (`member` är admin),
    så att rubriken från proxyn aldrig höjer den. Utan huvud, med ett okänt id
    eller en roll utan `mejl`: 403.

    Aldrig med demonyckeln (den står som standardvärde i källkoden), aldrig i
    en demoarbetsyta (X-Snajp-Demo) och aldrig under ett kundbesök (proxyn
    lägger `is_test=true` på varje skrivning då)."""
    if x_api_key and hmac.compare_digest(x_api_key, get_settings().snajp_demo_api_key):
        raise _agarfel("demo")
    tenant = await require_tenant(request, x_api_key)
    if (x_snajp_demo or "").strip().lower() == "true" and not await _ar_testkund(request, tenant):
        # En testkund bär X-Snajp-Demo tills provperioden startar (migration 040 och 172) men
        # är en riktig kund som väljer hur den skickar (Antons fynd 2026-12-06). I testläget
        # skickas ändå ingenting (docs/crm/TESTLAGE.md § 1.2). Demokontot nekas som förut.
        raise _agarfel("demo")
    if ar_kundbesok(request):
        raise _agarfel("kundbesok")
    try:
        anvandare = str(UUID((x_snajp_user or "").strip()))
    except ValueError:
        raise _agarfel("bara_agare") from None
    medlemmar = await request.app.state.storage.list_notismottagare(tenant["tenant_id"])
    if not any(
        str(m.get("user_id")) == anvandare and roller.far(roller.roll_ur(m.get("roll")), "mejl") for m in medlemmar
    ):
        raise _agarfel("bara_agare")
    return tenant
