"""Testkundens läge (Antons beställning 2026-12-03, docs/crm/TESTLAGE.md).

Antons ord: "Om en kund väljer Testkund och inte riktig kund under
provperioden, så kan den endast testa utfallen av körningar med sina data, men
inget skickas och inga riktiga kopplingar av mejl och egna CRM görs, det dagliga
taket är på 10 körningar."

## Vem som är i testläge

En kund vars slug börjar med `testkund-` (onboardingens kryssruta, migration
040), tills läget lyfts. Det lyfts på två sätt:

  * kunden startar provperioden (`starta_provperiod`, POST
    /api/admin/tenants/{id}/testlage/provperiod, anropad av webbens
    serveråtgärd lib/actions/testlage.ts), eller
  * en plattformsadmin undantar kunden (`satt_undantag`, PUT
    /api/admin/tenants/{id}/testlage).

Sluggen står kvar efter ett lyft. Därför frågar varje spärr HÄR och aldrig
sluggen själv: en kund som startat provperioden har fortfarande `testkund-`
i sluggen men är inte i testläge.

## Fail closed

Går läget inte att läsa för en `testkund-`-kund (inställningarna svarar inte)
gäller testläget. Går kundraden själv inte att läsa kastar `lage` vidare: då
vet vi inte ens om det är en testkund, och anroparen ska falla (ett utskick
står kvar i kön, ett anrop svarar 500) hellre än att en vanlig kund märks som
test eller en testkund släpps igenom.

## Lagringen

Utan migration: nyckeln `testlage` i kundens leads-inställningar
(`agent_configs.settings`, agent_type 'leads'). Ingen kundväg skriver nyckeln:
PUT /api/leads/config tar bara namngivna fält och slår ihop med det som finns.
Form:

    {"provperiod_start": ISO-tid, "provperiod_slut": "ÅÅÅÅ-MM-DD",
     "undantag": {"satt_at": ISO-tid, "av": admin-id eller null} | null}

## Taket

Högst DAGSTAK Iris-körningar och listbyggen per kund och svensk kalenderdag.
Varje start bokar en plats i liggaren (`leads_job_ledger`, scope 'testlage',
id `testlage:<kund>:<datum>:<n>` för n = 1..DAGSTAK) med samma atomära
`ledger_reservera` som autopilotens markör: platsens id är primärnyckeln, så
två samtidiga starter kan aldrig få samma plats och aldrig fler än DAGSTAK.
En start som sedan avvisas av något annat (dagstaket, budgeten) släpper sin
plats.
"""

from __future__ import annotations

import calendar
import hashlib
import logging
import uuid
import weakref
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Any

from fastapi import Depends, HTTPException, Request

from .api.deps import require_tenant
from .leads.timing_gate import STOCKHOLM

logger = logging.getLogger("snajp-support.testlage")

PREFIX = "testkund-"
#: Nyckeln i leads-inställningarna.
NYCKEL = "testlage"

#: Felkoderna. Ytan översätter dem (docs/crm/TESTLAGE.md § 2).
KOD = "testlage"
KOD_DAGSTAK = "testlage_dagstak"
KOD_MAX = "testlage_max"

#: Körningar (Iris och listbyggen) per svensk kalenderdag.
DAGSTAK = 10
#: Högst så många leads i en Iris-körning och rader i ett listbygge.
MAX_LEADS = 5
MAX_RADER = 25
#: Testmejl per tryck på Hämta testmail i testläge när inget antal anges: ett
#: tryck ska inte äta nästan hela dygnets tak på supportärenden.
TESTMEJL_PER_TRYCK = 3

#: Liggarens scope för en bokad plats.
SCOPE = "testlage"

#: Provperiodens längd i kalendermånader (Anton 2026-11-30: två månader).
PROVPERIOD_MANADER = 2

#: Regeln och skälet på en köpost som hålls (scheduler._process_due_item).
REGEL = "testlage"
SKAL = (
    "Arbetsytan är i testläge: utkasten skapas och visas, men inget skickas. "
    "Starta provperioden för att skicka."
)
SKAL_EN = (
    "The workspace is in test mode: drafts are created and shown, but nothing is sent. "
    "Start the trial to send."
)
REGEL_FORE_LYFT = "testlage_fore_lyft"
SKAL_FORE_LYFT = (
    "Utkastet skrevs medan arbetsytan var i testläge och skickas inte av sig självt. "
    "Läs det och välj Godkänn och skicka om det ska gå ut."
)
SKAL_FORE_LYFT_EN = (
    "The draft was written while the workspace was in test mode and is not sent automatically. "
    "Read it and choose Approve and send if it should go out."
)

_TEXT = {
    KOD: (
        "Arbetsytan är i testläge. Där skickas inget och inga riktiga kopplingar görs. "
        "Starta provperioden för att testa alla funktioner i två månader.",
        "The workspace is in test mode. Nothing is sent and no real connections are made. "
        "Start the trial to try every feature for two months.",
    ),
}


#: Den gamla DELADE testkunden (migration 038). Onboardingen kopplar en ny
#: testarbetsyta hit när den egna kunden inte gick att skapa
#: (lib/actions/onboarding.ts, reserven). Den är alltid i testläge och kan
#: aldrig lyftas: inkorg och kunskapsbas delas med alla andra på reserven.
DELAD = "testkund"


def ar_delad_testkund(slug: object) -> bool:
    return slug == DELAD


def ar_testkund_slug(slug: object) -> bool:
    """`testkund-<…>` eller den delade `testkund`. Allt annat är en vanlig kund."""
    return isinstance(slug, str) and (slug == DELAD or slug.startswith(PREFIX))


@dataclass(frozen=True)
class Lage:
    """Kundens läge. `aktiv` är det enda en spärr läser."""

    testkund: bool
    aktiv: bool
    provperiod_start: str | None = None
    provperiod_slut: str | None = None
    undantag: dict[str, Any] | None = None
    #: Läget gick inte att läsa och testläget gäller därför (fail closed).
    okant: bool = False

    @property
    def lyft(self) -> str | None:
        """Varför läget är lyft: 'provperiod', 'undantag' eller None."""
        if not self.testkund or self.aktiv:
            return None
        return "provperiod" if self.provperiod_start else "undantag"

    @property
    def lyft_at(self) -> datetime | None:
        """När det nuvarande lyftet gjordes: det tidigaste av provperiodens
        start och undantaget, för de lyft som gäller nu."""
        tider = [_tid(self.provperiod_start)]
        if self.undantag:
            tider.append(_tid(self.undantag.get("satt_at")))
        giltiga = [t for t in tider if t is not None]
        return min(giltiga) if giltiga else None


VANLIG = Lage(testkund=False, aktiv=False)


def _tid(varde: Any) -> datetime | None:
    if isinstance(varde, datetime):
        return varde if varde.tzinfo else varde.replace(tzinfo=timezone.utc)
    if not varde:
        return None
    try:
        t = datetime.fromisoformat(str(varde))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def avgor(slug: object, installning: Any) -> Lage:
    """Regeln utan databas: sluggen och det sparade under NYCKEL."""
    if not ar_testkund_slug(slug):
        return VANLIG
    if ar_delad_testkund(slug) or not isinstance(installning, dict):
        # Den delade testkunden lyfts aldrig, vad som än står sparat.
        return Lage(testkund=True, aktiv=True)
    start = installning.get("provperiod_start") or None
    undantag = installning.get("undantag") if isinstance(installning.get("undantag"), dict) else None
    return Lage(
        testkund=True,
        aktiv=not (start or undantag),
        provperiod_start=str(start) if start else None,
        provperiod_slut=str(installning.get("provperiod_slut") or "") or None,
        undantag=dict(undantag) if undantag else None,
    )


#: Sluggar för kunder som INTE är testkunder, per lager och kund-id. En kunds
#: slug ändras aldrig (konverteringen flyttar data till en annan kund), så en
#: vanlig kund slås upp högst en gång per process och lager. Testkundernas
#: sluggar sparas inte här: deras läge läses varje gång.
_vanliga: "weakref.WeakKeyDictionary[Any, set[str]]" = weakref.WeakKeyDictionary()


def _ar_kand_vanlig(storage: Any, tenant_id: str) -> bool:
    try:
        return tenant_id in _vanliga.get(storage, ())
    except TypeError:  # lagret går inte att hålla en svag referens till
        return False


def _kom_ihag_vanlig(storage: Any, tenant_id: str) -> None:
    try:
        _vanliga.setdefault(storage, set()).add(tenant_id)
    except TypeError:
        pass


def nollstall() -> None:
    """Glömmer sparade sluggar. För tester."""
    _vanliga.clear()


async def lage(storage: Any, tenant_id: str | None, *, slug: str | None = None) -> Lage:
    """Kundens läge.

    `slug`: kundens slug när anroparen redan har den (nyckelns uppslag,
    `require_api_key` → `tenant_slug`, eller en rad ur `list_tenants`). Med en
    känd slug som inte börjar på `testkund-` rör funktionen aldrig databasen.
    Utan slug slås kunden upp en gång per process (`_vanliga`). Kastar när
    kundraden behövs och inte går att läsa (se modulen)."""
    if not tenant_id:
        return VANLIG
    tid = str(tenant_id)
    if slug is None:
        if _ar_kand_vanlig(storage, tid):
            return VANLIG
        # Varje riktigt lager (Storage-protokollet: Postgres, minnet) har
        # get_tenant. Ett lager utan metoden är en testdubblett för en del av
        # lagret och bär inga kunder: ingen testkund finns där att spärra.
        hamta = getattr(storage, "get_tenant", None)
        if hamta is None:
            return VANLIG
        tenant = await hamta(tid)
        slug = (tenant or {}).get("slug")
        if tenant is None:
            return VANLIG
    if not ar_testkund_slug(slug):
        _kom_ihag_vanlig(storage, tid)
        return VANLIG
    try:
        installning = await storage.las_agent_installning(tid, agent_type="leads", nyckel=NYCKEL)
    except Exception:  # noqa: BLE001 — fail closed: testläget gäller
        logger.warning("Testläget för %s gick inte att läsa; testläget gäller.", tid, exc_info=True)
        return Lage(testkund=True, aktiv=True, okant=True)
    return avgor(slug, installning or {})


async def ar_testlage(storage: Any, tenant_id: str | None, *, slug: str | None = None) -> bool:
    return (await lage(storage, tenant_id, slug=slug)).aktiv


def slug_ur(tenant: dict | None) -> str | None:
    """Sluggen ur `require_api_key`-dicten, när nyckelns uppslag bar den."""
    varde = (tenant or {}).get("tenant_slug")
    return str(varde) if isinstance(varde, str) and varde else None


def detalj(kod: str = KOD, **mer: Any) -> dict[str, Any]:
    """Felets `detail`: stabil kod och text på svenska och engelska, i både
    leads-API:ts form (`kod`, `message` svenska, `message_en`) och CRM-API:ts
    (`code`, `meddelande` svenska)."""
    sv, en = _TEXT.get(kod, _TEXT[KOD])
    return {"kod": kod, "code": kod, "message": sv, "message_en": en, "meddelande": sv, **mer}


def fel(kod: str = KOD) -> HTTPException:
    return HTTPException(status_code=403, detail=detalj(kod))


async def kraev_ej_testlage(storage: Any, tenant_id: str | None, *, slug: str | None = None) -> None:
    """403 `testlage` för en kund i testläge. Gör ingenting för andra."""
    if await ar_testlage(storage, tenant_id, slug=slug):
        raise fel()


async def sparr(request: Request, tenant: dict = Depends(require_tenant)) -> None:
    """Beroende för en kundväg som inte får användas i testläge. FastAPI
    återanvänder `require_tenant` inom samma anrop, så nyckeln prövas en gång,
    och nyckelns slug gör att en vanlig kund inte kostar någon läsning."""
    await kraev_ej_testlage(request.app.state.storage, tenant["tenant_id"], slug=slug_ur(tenant))


async def sparr_utskick(request: Request, tenant: dict = Depends(require_tenant)) -> None:
    """`sparr` för vägarna som skickar till ett lead (Godkänn och skicka, i mängd,
    kampanjen, konversationen). Ett nekat utskick når också Snajp som ett
    plattformsärende (P4, BESLUT.md: alla krav i SPARR_KRAV, också testläget;
    granskningen 2026-12-06 S1). Anmälan kastar aldrig; svaret är samma 403."""
    try:
        await sparr(request, tenant)
    except HTTPException as fel:
        if fel.status_code == 403:
            from .leads import stoppat_utskick

            await stoppat_utskick.anmal(
                request.app.state.storage, tenant["tenant_id"], REGEL, None, now=datetime.now(timezone.utc)
            )
        raise


async def crm_sparr_for(storage: Any, tenant: dict) -> None:
    """Samma spärr för CRM-API:t (/api/crm/v1), med dess felform. Anropas
    sist i `crm_v1.kraev(..., testlage=True)`."""
    if await ar_testlage(storage, tenant["tenant_id"], slug=slug_ur(tenant)):
        sv, en = _TEXT[KOD]
        raise HTTPException(status_code=403, detail={"code": KOD, "kod": KOD, "message": en, "meddelande": sv})


# -- Utskick ------------------------------------------------------------------


def skrivet_under_testlage(lage_: Lage, message: dict | None, godkant: dict | None) -> bool:
    """Skrevs det väntande utkastet medan kunden var i testläge, utan att en
    människa godkänt det efter lyftet? Bara för en kund vars läge lyfts.
    Utan skapandetid är det inte visat att utkastet skrevs efter lyftet: då
    hålls det (fail closed)."""
    lyft_at = lage_.lyft_at
    if not lage_.testkund or lage_.aktiv or lyft_at is None:
        return False
    skapat = _tid((message or {}).get("created_at"))
    if skapat is not None and skapat > lyft_at:
        return False
    godkant_at = _tid((godkant or {}).get("godkand_at"))
    return not (godkant_at is not None and godkant_at > lyft_at)


#: Skälet i CRM-webhookens leveranslogg när testläget stoppat en leverans.
WEBHOOK_SKAL = (
    "Stoppad av testläget: inget skickas till kundens system under testläget, och det som skapades "
    "då går inte ut av sig självt. Välj Skicka om för att skicka. / Stopped by test mode: choose "
    "Send again to send it."
)


def leverans_halls(lage_: Lage, leverans: dict[str, Any]) -> bool:
    """Ska en CRM-webhookleverans stoppas? I testläge alltid. Det som väntade
    när läget lyftes stoppas i lyftet (`_stoppa_webhookleveranser`), så efter
    lyftet går bara det ut som köats efteråt, eller som en människa valt
    Skicka om för."""
    return lage_.aktiv


async def _stoppa_webhookleveranser(storage: Any, tenant_id: str) -> None:
    """Lyftet: väntande CRM-webhookleveranser från testläget stoppas, så att
    de inte går ut av sig själva. Körs FÖRE lyftet sparas och kastar vidare:
    går det inte att stoppa dem lyfts inte läget (ett nytt försök gör om
    båda)."""
    from .crm import webhooks

    await webhooks.stoppa_vantande(storage, str(tenant_id), fel=WEBHOOK_SKAL)


async def halls_vid_sandning(
    storage: Any, tenant_id: str, *, message: dict | None, godkant: dict | None
) -> tuple[str, str, str] | None:
    """(regel, skäl, skäl på engelska) när utskicket ska hållas, annars None."""
    lage_ = await lage(storage, tenant_id)
    if lage_.aktiv:
        return REGEL, SKAL, SKAL_EN
    if skrivet_under_testlage(lage_, message, godkant):
        return REGEL_FORE_LYFT, SKAL_FORE_LYFT, SKAL_FORE_LYFT_EN
    return None


# -- Taket --------------------------------------------------------------------


def _lokalt_datum(nu: datetime | None) -> date:
    return (nu or datetime.now(timezone.utc)).astimezone(STOCKHOLM).date()


def nollstalls(nu: datetime | None = None) -> datetime:
    """Nästa midnatt svensk tid efter `nu`, i UTC: när taket börjar om."""
    imorgon = _lokalt_datum(nu) + timedelta(days=1)
    return datetime.combine(imorgon, time(0), tzinfo=STOCKHOLM).astimezone(timezone.utc)


#: De två taken, räknade var för sig: körningar (Iris och listbyggen) och
#: supportärenden (nya testchattar, testmejl, en körning av supportagenten).
#: Taknamnet står i 429-svarets `tak`. (prefix i liggarens id, scope)
_TAK = {
    "korningar": ("testlage", SCOPE),
    "arenden": ("testlage-arende", "testlage_arende"),
}
#: Markören för ett räknat supportsamtal eller mejl (ett per dygn): ett
#: följdmeddelande i samma samtal kostar ingen plats.
SCOPE_SAMTAL = "testlage_samtal"


def plats_id(tenant_id: str, dag: date, n: int, *, tak: str = "korningar") -> str:
    return f"{_TAK[tak][0]}:{tenant_id}:{dag.isoformat()}:{n}"


async def anvanda_idag(storage: Any, tenant_id: str, *, nu: datetime | None = None, tak: str = "korningar") -> int:
    dag = _lokalt_datum(nu)
    antal = 0
    for n in range(1, DAGSTAK + 1):
        status = await storage.get_leads_job_status(str(tenant_id), plats_id(str(tenant_id), dag, n, tak=tak))
        if status is not None and status != "failed":
            antal += 1
    return antal


def kraev_inom_gransen(*, slag: str, antal: int) -> None:
    """422 `testlage_max` när en beställning är större än testlägets gräns.
    `slag` är 'iris' (leads per körning) eller 'lista' (rader per listbygge)."""
    grans = MAX_LEADS if slag == "iris" else MAX_RADER
    if int(antal) <= grans:
        return
    if slag == "iris":
        sv = f"I testläge kan en körning ge högst {grans} leads. Beställ {grans} eller färre, eller starta provperioden."
        en = f"In test mode a run can give at most {grans} leads. Order {grans} or fewer, or start the trial."
    else:
        sv = f"I testläge kan en lista ha högst {grans} rader. Beställ {grans} eller färre, eller starta provperioden."
        en = f"In test mode a list can have at most {grans} rows. Order {grans} or fewer, or start the trial."
    raise HTTPException(
        status_code=422,
        detail={"kod": KOD_MAX, "code": KOD_MAX, "message": sv, "message_en": en, "meddelande": sv,
                "grans": grans, "slag": slag, "bestallt": int(antal)},
    )


_TAKTEXT = {
    "korningar": (
        f"I testläge går det att göra {DAGSTAK} körningar per dygn, och dagens är gjorda. Taket nollställs vid midnatt.",
        f"In test mode you can make {DAGSTAK} runs per day, and today's are used. The limit resets at midnight.",
    ),
    "arenden": (
        f"I testläge går det att pröva {DAGSTAK} supportärenden per dygn, och dagens är gjorda. "
        "Taket nollställs vid midnatt.",
        f"In test mode you can try {DAGSTAK} support cases per day, and today's are used. "
        "The limit resets at midnight.",
    ),
}


def dagstak_fel(tak: str, *, nu: datetime | None = None) -> HTTPException:
    """429 `testlage_dagstak`. `tak` är 'korningar' eller 'arenden'."""
    when = nollstalls(nu)
    sv, en = _TAKTEXT[tak]
    return HTTPException(
        status_code=429,
        detail={"kod": KOD_DAGSTAK, "code": KOD_DAGSTAK, "message": sv, "message_en": en, "meddelande": sv,
                "tak": tak, "per_dygn": DAGSTAK, "kvar": 0, "nollstalls": when.isoformat()},
        headers={"Retry-After": str(max(1, int((when - (nu or datetime.now(timezone.utc))).total_seconds())))},
    )


async def boka_plats(storage: Any, tenant_id: str, *, tak: str, nu: datetime | None = None) -> str | None:
    """Bokar en av dagens platser i taket `tak` och ger dess id, eller None
    när dagens platser är slut. Atomärt: platsens id är liggarens primärnyckel."""
    dag = _lokalt_datum(nu)
    for n in range(1, DAGSTAK + 1):
        plats = plats_id(str(tenant_id), dag, n, tak=tak)
        if await storage.ledger_reservera(str(tenant_id), job_id=plats, scope=_TAK[tak][1]):
            return plats
    return None


async def boka_korning(storage: Any, tenant_id: str, *, nu: datetime | None = None) -> str:
    """Bokar en av dagens körningsplatser och ger dess id. 429
    `testlage_dagstak` (`tak` = 'korningar') när dagens platser är slut."""
    plats = await boka_plats(storage, tenant_id, tak="korningar", nu=nu)
    if plats is None:
        raise dagstak_fel("korningar", nu=nu)
    return plats


def samtal_id(tenant_id: str, nyckel: str) -> str:
    """Markören för ett räknat ärende. Utan datum: ett samtal som räknats som
    ett ärende kostar aldrig en ny plats, vilket dygn det än fortsätter (gränsen
    på MAX_MEDDELANDEN begränsar samtalet ändå)."""
    avtryck = hashlib.sha256(str(nyckel).strip().lower().encode("utf-8")).hexdigest()[:24]
    return f"testlage-samtal:{tenant_id}:{avtryck}"


async def boka_arende(
    storage: Any, tenant_id: str, *, nyckel: str | None, nu: datetime | None = None
) -> list[str]:
    """Bokar ett supportärende för en kund i testläge.

    `nyckel` identifierar samtalet eller mejlet (chattens sessionsadress, ett
    mejls id). Ordningen (granskningen 2026-12-03) gör att inget meddelande kan
    gå igenom utan att ett ärende har en plats:

      1. Står markören redan som klar har samtalet räknats som ett ärende,
         något dygn: ett följdmeddelande, ingen plats. Svaret är [].
      2. Annars bokas en ärendeplats ur dygnets tak först: 429
         `testlage_dagstak` (`tak` = 'arenden') när platserna är slut.
      3. Sist markören. Hann ett samtidigt anrop med samma nyckel ta den släpps
         platsen och meddelandet är ett följdmeddelande (det andra anropet har
         platsen). Svaret är annars [markör, plats] för `slapp_arende`.

    En markör skrivs bara efter att en plats bokats, så ett samtals-id som
    aldrig bokade en plats räknas aldrig som en fortsättning. Utan nyckel är
    anropet ett nytt ärende."""
    markor = samtal_id(str(tenant_id), nyckel) if nyckel else None
    if markor and await storage.get_leads_job_status(str(tenant_id), markor) == "completed":
        return []
    plats = await boka_plats(storage, tenant_id, tak="arenden", nu=nu)
    if plats is None:
        raise dagstak_fel("arenden", nu=nu)
    if markor and not await storage.ledger_reservera(str(tenant_id), job_id=markor, scope=SCOPE_SAMTAL):
        await slapp_korning(storage, tenant_id, plats)
        return []
    return [p for p in (markor, plats) if p]


#: Högst så många meddelanden från kunden i ett supportärende (Anton 2026-12-03:
#: "begränsa varje ärende till 5 meddelanden också för att kunder inte ska kunna
#: utnyttja en enda lång konversation"). Agentens svar räknas inte.
MAX_MEDDELANDEN = 5
KOD_MEDDELANDEN = "testlage_meddelanden"
SCOPE_MEDDELANDE = "testlage_meddelande"


def meddelande_id(tenant_id: str, nyckel: str, n: int) -> str:
    """Ett av samtalets meddelanden. Utan datum: gränsen gäller samtalet, så
    ett samtal som fortsätter ett senare dygn har inte fått nya meddelanden."""
    avtryck = hashlib.sha256(str(nyckel).strip().lower().encode("utf-8")).hexdigest()[:24]
    return f"testlage-medd:{tenant_id}:{avtryck}:{n}"


def meddelanden_fel() -> HTTPException:
    sv = (f"I testläge kan ett supportärende ha högst {MAX_MEDDELANDEN} meddelanden. Starta ett nytt ärende, "
          "eller starta provperioden för att fortsätta utan gräns.")
    en = (f"In test mode a support case can have at most {MAX_MEDDELANDEN} messages. Start a new case, "
          "or start the trial to continue without a limit.")
    return HTTPException(
        status_code=429,
        detail={"kod": KOD_MEDDELANDEN, "code": KOD_MEDDELANDEN, "message": sv, "message_en": en,
                "meddelande": sv, "max_meddelanden": MAX_MEDDELANDEN},
    )


async def boka_supportmeddelande(
    storage: Any, tenant_id: str, *, nyckel: str | None, nu: datetime | None = None
) -> list[str]:
    """Ett meddelande från kunden i ett supportärende, för en kund i testläge.

    Först en av samtalets MAX_MEDDELANDEN meddelandeplatser (429
    `testlage_meddelanden` när de är slut), sedan ärendet (`boka_arende`: en
    plats ur dygnets tak för ett nytt samtal, ingen för ett följdmeddelande).
    Varje plats är en rad i liggaren med ett id som är dess primärnyckel, så
    samtidiga meddelanden kan inte gå över gränsen. Svaret är de bokade id:na
    (för `slapp_arende`). Utan nyckel är varje meddelande ett nytt ärende."""
    bokat: list[str] = []
    if nyckel:
        for n in range(1, MAX_MEDDELANDEN + 1):
            plats = meddelande_id(str(tenant_id), nyckel, n)
            if await storage.ledger_reservera(str(tenant_id), job_id=plats, scope=SCOPE_MEDDELANDE):
                bokat.append(plats)
                break
        else:
            raise meddelanden_fel()
    try:
        bokat += await boka_arende(storage, tenant_id, nyckel=nyckel, nu=nu)
    except BaseException:
        await slapp_arende(storage, tenant_id, bokat)
        raise
    return bokat


def mejlnyckel(email_id: str) -> str:
    """Ett mejls ärende i taken: samma nyckel när det läses in och när
    supportagenten körs om på det."""
    return f"mejl:{email_id}"


async def registrera_ny_mejlarende(storage: Any, tenant_id: str, *, email_id: str, nu: datetime | None = None) -> None:
    """Ett nyss inläst testmejl, vars ärendeplats redan bokats: markören (så
    att en omkörning samma dygn inte kostar en ny plats) och ärendets första
    meddelande. Mejlets id är nytt, så båda raderna är lediga."""
    nyckel = mejlnyckel(email_id)
    await storage.ledger_reservera(str(tenant_id), job_id=samtal_id(str(tenant_id), nyckel),
                                   scope=SCOPE_SAMTAL)
    await storage.ledger_reservera(str(tenant_id), job_id=meddelande_id(str(tenant_id), nyckel, 1),
                                   scope=SCOPE_MEDDELANDE)


async def slapp_arende(storage: Any, tenant_id: str, bokning: list[str] | None) -> None:
    """Släpper ett bokat supportärende (skapandet föll efter bokningen)."""
    for plats in bokning or []:
        await slapp_korning(storage, tenant_id, plats)


async def slapp_korning(storage: Any, tenant_id: str, plats: str | None) -> None:
    """Släpper en bokad plats (starten avvisades av något annat). Kastar aldrig."""
    if not plats:
        return
    try:
        await storage.ledger_slapp(str(tenant_id), plats)
    except Exception:  # noqa: BLE001
        logger.warning("Testlägets plats %s kunde inte släppas.", plats, exc_info=True)


async def forbered_start(
    storage: Any, tenant_id: str, *, slag: str, antal: int, nu: datetime | None = None, slug: str | None = None
) -> str | None:
    """Det en start gör i testläge: gränsen (422) och sedan en plats (429).
    None för en kund som inte är i testläge, som då inte påverkas alls."""
    if not await ar_testlage(storage, tenant_id, slug=slug):
        return None
    kraev_inom_gransen(slag=slag, antal=antal)
    return await boka_korning(storage, tenant_id, nu=nu)


# -- Läget som svar -----------------------------------------------------------


async def som_svar(storage: Any, tenant_id: str, *, nu: datetime | None = None, slug: str | None = None) -> dict[str, Any]:
    """GET /api/testlage och adminens läsning. Bär aldrig webbplatsbedömningen."""
    lage_ = await lage(storage, tenant_id, slug=slug)
    ut: dict[str, Any] = {
        "testlage": lage_.aktiv,
        "testkund": lage_.testkund,
        "lyft": lage_.lyft,
        "provperiod_start": lage_.provperiod_start,
        "provperiod_slut": lage_.provperiod_slut,
        "undantag": bool(lage_.undantag),
        "korningar_per_dygn": DAGSTAK,
        "korningar_kvar_idag": None,
        "arenden_per_dygn": DAGSTAK,
        "arenden_kvar_idag": None,
        "max_meddelanden_per_arende": MAX_MEDDELANDEN,
        "nollstalls": None,
        "max_leads_per_korning": MAX_LEADS,
        "max_rader_per_lista": MAX_RADER,
    }
    if lage_.aktiv:
        ut["korningar_kvar_idag"] = max(0, DAGSTAK - await anvanda_idag(storage, tenant_id, nu=nu))
        ut["arenden_kvar_idag"] = max(0, DAGSTAK - await anvanda_idag(storage, tenant_id, nu=nu, tak="arenden"))
        ut["nollstalls"] = nollstalls(nu).isoformat()
    return ut


# -- Lyften -------------------------------------------------------------------


def provperiodens_slut(start: date) -> date:
    """Två kalendermånader efter start, samma regel som workspaces.trial_slut
    (migration 074: `(created_at + interval '2 months')::date`)."""
    manad = start.month - 1 + PROVPERIOD_MANADER
    ar, manad = start.year + manad // 12, manad % 12 + 1
    dag = min(start.day, calendar.monthrange(ar, manad)[1])
    return date(ar, manad, dag)


async def _las(storage: Any, tenant_id: str) -> dict[str, Any]:
    varde = await storage.las_agent_installning(str(tenant_id), agent_type="leads", nyckel=NYCKEL)
    return dict(varde) if isinstance(varde, dict) else {}


async def _spara(storage: Any, tenant_id: str, varde: dict[str, Any]) -> None:
    # En riktad skrivning av bara den här nyckeln (storage.satt_agent_installning).
    # `set_agent_settings` skriver den aldrig, så en kunds sparning av leads-
    # inställningarna kan inte återinföra ett gammalt värde.
    await storage.satt_agent_installning(str(tenant_id), agent_type="leads", nyckel=NYCKEL, varde=varde)


def _adminfel(status: int, kod: str, sv: str, en: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"kod": kod, "code": kod, "message": sv, "message_en": en,
                                                     "meddelande": sv})


def kund_saknas() -> HTTPException:
    return _adminfel(404, "kund_saknas", "Kunden finns inte.", "The customer does not exist.")


def inte_testkund() -> HTTPException:
    return _adminfel(409, "inte_testkund", "Kunden är inte en testkund.", "The customer is not a test customer.")


def delad_testkund() -> HTTPException:
    return _adminfel(
        409, "delad_testkund",
        "Arbetsytan använder den delade testkunden och kan inte lyftas ur testläget. Den behöver först "
        "en egen kund: kontakta Snajp, så flyttar vi den.",
        "The workspace uses the shared test customer and cannot leave test mode. It first needs its own "
        "customer: contact Snajp and we will move it.",
    )


def kraev_lyftbar(slug: object) -> None:
    """409 när kundens testläge inte går att lyfta: en vanlig kund
    (`inte_testkund`) eller den delade testkunden (`delad_testkund`)."""
    if not ar_testkund_slug(slug):
        raise inte_testkund()
    if ar_delad_testkund(slug):
        raise delad_testkund()


async def _tenant(storage: Any, tenant_id: str) -> dict[str, Any]:
    try:
        uuid.UUID(str(tenant_id))
    except ValueError:
        raise kund_saknas() from None
    tenant = await storage.get_tenant(str(tenant_id))
    if not tenant:
        raise kund_saknas()
    return tenant


async def starta_provperiod(storage: Any, tenant_id: str, *, av: str | None = None,
                            nu: datetime | None = None) -> dict[str, Any]:
    """Lyfter testläget i samma arbetsyta. Idempotent: en provperiod som redan
    startat startas inte om, och svaret bär den sparade starten och slutet.
    `av`: den inloggades användar-id (aldrig namn eller adress), sparat i läget
    och i plattformsärendet. {"startad": bool (nu, i det här anropet),
    "provperiod_start", "provperiod_slut"}."""
    tenant = await _tenant(storage, tenant_id)
    kraev_lyftbar(tenant.get("slug"))
    nu = nu or datetime.now(timezone.utc)
    sparat = await _las(storage, tenant_id)
    if sparat.get("provperiod_start"):
        return {"startad": False, "provperiod_start": sparat["provperiod_start"],
                "provperiod_slut": sparat.get("provperiod_slut")}
    slut = provperiodens_slut(_lokalt_datum(nu))
    nytt = {**sparat, "provperiod_start": nu.isoformat(), "provperiod_slut": slut.isoformat(), "provperiod_av": av}
    if (await lage(storage, tenant_id)).aktiv:
        # Provperioden lyfter läget: det som väntade från testläget stoppas.
        await _stoppa_webhookleveranser(storage, tenant_id)
    await _spara(storage, tenant_id, nytt)
    try:
        await storage.log_platform_event(
            level="info",
            source="testlage.provperiod",
            message=f"Provperioden startad för {tenant.get('slug')}.",
            tenant_id=str(tenant_id),
            detail={"user_id": av, "provperiod_slut": slut.isoformat()},
        )
    except Exception:  # noqa: BLE001 — åtkomstloggen har redan master-anropet
        logger.warning("Händelsen om provperioden kunde inte skrivas.", exc_info=True)
    await _meddela_snajp(storage, tenant, slut, av=av)
    return {"startad": True, "provperiod_start": nytt["provperiod_start"], "provperiod_slut": nytt["provperiod_slut"]}


async def satt_undantag(storage: Any, tenant_id: str, *, undantag: bool, av: str | None,
                        nu: datetime | None = None) -> dict[str, Any]:
    """Plattformsadminens undantag, eller att det tas tillbaka."""
    tenant = await _tenant(storage, tenant_id)
    kraev_lyftbar(tenant.get("slug"))
    nu = nu or datetime.now(timezone.utc)
    sparat = await _las(storage, tenant_id)
    fore = bool(sparat.get("undantag"))
    if undantag and not fore:
        sparat = {**sparat, "undantag": {"satt_at": nu.isoformat(), "av": av}}
    elif not undantag and fore:
        sparat = {**sparat, "undantag": None}
    if fore != undantag:
        if undantag and not (await lage(storage, tenant_id)).lyft:
            # Undantaget lyfter läget: det som väntade från testläget stoppas.
            await _stoppa_webhookleveranser(storage, tenant_id)
        await _spara(storage, tenant_id, sparat)
        try:
            await storage.log_platform_event(
                level="info",
                source="admin.testlage",
                message=f"Testlägets undantag {'satt' if undantag else 'borttaget'} för {tenant.get('slug')}.",
                tenant_id=str(tenant_id),
                detail={"undantag": undantag, "admin_user_id": av},
            )
        except Exception:  # noqa: BLE001 — åtkomstloggen har redan raden
            logger.warning("Händelsen om testlägets undantag kunde inte skrivas.", exc_info=True)
    return {"andrat": fore != undantag, **await som_svar(storage, tenant_id, nu=nu)}


# -- Notisen till Snajp -------------------------------------------------------

#: Provperiodsnotisernas identitet som rapportör, som felrapportens och demoförfrågans.
PROVPERIODSRAPPORTOR = str(uuid.uuid5(uuid.NAMESPACE_URL, "https://snajp.se/plattform/provperiod"))
PROVPERIODSRAPPORTOR_NAMN = "Snajp, provperioderna"
RUBRIK = "En testkund har startat provperioden"


async def _meddela_snajp(storage: Any, tenant: dict[str, Any], slut: date, *, av: str | None = None) -> None:
    """Plattformsärende och mejl till Snajp, som demoförfrågan. Ärendet bär
    kundens slug och id och den inloggades användar-id (ett id, inte namn
    eller adress); mejlet bär bara numret och länken. Kastar aldrig: lyftet
    är redan sparat."""
    from . import felrapport
    from .config import get_settings
    from .notifications.prioriterat_mejl import felrapportlank, skicka_prioriterat

    try:
        from .api.schemas import PlattformsarendeRequest

        falt = PlattformsarendeRequest(
            rapportor_user_id=PROVPERIODSRAPPORTOR, rapportor_namn=PROVPERIODSRAPPORTOR_NAMN,
            kund_workspace_id=felrapport.PLATTFORMENS_ARBETSYTA, kund_tenant_slug=felrapport.PLATTFORMENS_SLUG,
            vy="system", roll="system", besok_av_admin=False, sida="/admin/kunder",
            gjorde=RUBRIK,
            hande=(
                f"Kund: {tenant.get('slug')} ({tenant.get('id')})\n"
                f"Startad av användare: {av or '(okänd)'}\n"
                f"Provperioden löper till och med {slut.isoformat()}.\n"
                "Testläget är lyft i samma arbetsyta. Utkast från testläget kräver ett nytt godkännande."
            ),
            vantade="Att någon på Snajp ser att kunden startat provperioden.",
        ).model_dump()
        arende = await storage.skapa_plattformsarende(falt, aktor="system", synlig_for_kund=False)
    except Exception:  # noqa: BLE001
        logger.warning("Provperiodens ärende kunde inte skrivas för %s.", tenant.get("id"), exc_info=True)
        arende = None
    try:
        await skicka_prioriterat(
            "Ny provperiod",
            tenant_id=felrapport.PLATTFORMENS_SLUG,
            vad=(f"Ärende {arende['nummer']}: en testkund har startat provperioden." if arende
                 else "En testkund har startat provperioden. Ärendet kunde inte skrivas."),
            varfor="Testläget är lyft och kunden kan nu skicka och koppla sina konton.",
            lank=felrapportlank(get_settings().publik_bas_url, arende["id"]) if arende else "",
            nyckel=f"provperiod:{tenant.get('id')}",
        )
    except Exception:  # noqa: BLE001
        logger.warning("Mejlet om provperioden kunde inte skickas.", exc_info=True)
