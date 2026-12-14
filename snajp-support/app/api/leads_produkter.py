"""Leads › Produkter: kundens produkter, deras upplägg för mejlen och test
(planen docs/PLAN-BUDDY-2026-12-04.md, P6; migration 195).

Logiken bor i `app/leads/produkter.py`, `upplagg.py` och `upplaggstest.py`.
Här står vägarna, formerna och vem som får skriva.

**Vem som får skriva.** Varje skrivning kräver `require_skrivande_tenant`:
kundens egen nyckel, aldrig demonyckeln (den står i källkoden) och aldrig ett
kundbesök (proxyn märker en skrivning under besöket med `is_test`,
app/api/snajp-support/_auth.ts). Läsrollen stoppas i proxyn som för alla
andra skrivningar. Rollerna Ägare, Admin, Säljare och Läsare (P11) lägger sin
kontroll i samma beroende.

Varje rad läses och skrivs med kundens id ur nyckeln. Ett id som inte är
kundens ger 404, som ett som inte finns.
"""

from __future__ import annotations

import logging
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from ..config import get_settings
from ..leads import produkter, upplagg, upplaggsexempel, upplaggstest
from .deps import kraev_uuid, require_tenant
from .schemas import SegmentRequest

logger = logging.getLogger("snajp-support.api.produkter")
router = APIRouter()


def _fel(status: int, kod: str, sv: str, en: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": kod, "message": en, "meddelande": sv})


def _produktfel(fel: produkter.Produktfel) -> HTTPException:
    return _fel(fel.status, fel.kod, fel.sv, fel.en)


_FINNS_INTE = (404, "finns_inte", "Produkten finns inte.", "The product does not exist.")


async def require_skrivande_tenant(request: Request, tenant: dict = Depends(require_tenant)) -> dict:
    """Kundens nyckel, för en skrivning som ändrar kundens riktiga inställningar."""
    if request.headers.get("x-api-key") == get_settings().snajp_demo_api_key:
        raise _fel(
            403, "demo",
            "Demokontot går inte att ändra här.",
            "The demo account cannot be changed here.",
        )
    if request.query_params.get("is_test", "").lower() in ("true", "1"):
        raise _fel(
            403, "kundbesok",
            "Du tittar som kunden. I det läget ändras inte kundens produkter och upplägg.",
            "You are viewing as the customer. The customer's products and email formats are not changed in that mode.",
        )
    return tenant


class LankRequest(BaseModel):
    model_config = {"extra": "forbid"}

    etikett: str = Field(default="", max_length=produkter.ETIKETT_MAX)
    url: str = Field(min_length=1, max_length=produkter.URL_MAX)


class MalgruppRequest(BaseModel):
    """Produktens målgrupp: rangordnade segment och om den säljs till offentlig sektor."""

    model_config = {"extra": "forbid"}

    segment: list[SegmentRequest] = Field(default_factory=list, max_length=6)
    offentlig_sektor: bool = False


class ProduktSkapaRequest(BaseModel):
    """Kundskriven text: når modellen bara i användarposition (INV-SEC-009)."""

    model_config = {"extra": "forbid"}

    namn: str = Field(min_length=1, max_length=produkter.NAMN_MAX)
    nytta: str = Field(default="", max_length=produkter.NYTTA_MAX)
    instruktion: str = Field(default="", max_length=produkter.INSTRUKTION_MAX)
    lankar: list[LankRequest] = Field(default_factory=list, max_length=produkter.MAX_LANKAR)
    malgrupp: MalgruppRequest | None = None


class ProduktAndraRequest(BaseModel):
    """Bara fälten som skickas ändras. `arkiverad: false` tar tillbaka en arkiverad produkt."""

    model_config = {"extra": "forbid"}

    namn: str | None = Field(default=None, min_length=1, max_length=produkter.NAMN_MAX)
    nytta: str | None = Field(default=None, max_length=produkter.NYTTA_MAX)
    instruktion: str | None = Field(default=None, max_length=produkter.INSTRUKTION_MAX)
    lankar: list[LankRequest] | None = Field(default=None, max_length=produkter.MAX_LANKAR)
    malgrupp: MalgruppRequest | None = None
    arkiverad: bool | None = None


class OrdningRequest(BaseModel):
    model_config = {"extra": "forbid"}

    ids: list[str] = Field(min_length=1, max_length=40)


async def _med_lage(storage, tenant_id: str, produkt: dict[str, Any]) -> dict[str, Any]:
    """Produkten med det listan visar: uppläggen i bruk och läget i testet."""
    if not produkt.get("id"):
        return {**produkt, "upplagg": [], "test": None}
    upplagg = await storage.lista_upplagg(tenant_id, produkt["id"])
    test = await storage.oavslutat_test(tenant_id, produkt["id"])
    return {
        **produkt,
        "upplagg": [
            {"id": u["id"], "namn": u["namn"], "bas": u["bas"], "standard": bool(u["standard"])} for u in upplagg
        ],
        "test": {"id": test["id"], "status": test["status"], "armar": len(test["armar"])} if test else None,
    }


async def _kundens_produkt(storage, tenant_id: str, produkt_id: str) -> dict[str, Any]:
    kraev_uuid(produkt_id, "Produkten")
    produkt = await produkter.hamta(storage, tenant_id, produkt_id)
    if produkt is None:
        raise _fel(*_FINNS_INTE)
    return produkt


@router.get("/api/leads/produkter")
async def lista_produkter(
    request: Request, arkiverade: bool = False, tenant: dict = Depends(require_tenant)
) -> dict:
    """Kundens produkter i ordning. Har kunden bara den gamla listan flyttas
    den till tabellen här, så att varje produkt har ett id att öppna. Demokontot
    flyttas aldrig: det läses ur listan. Inte heller under kundbesök (`is_test`):
    en läsning som kunden inte gör själv skriver inget (granskningen av P6)."""
    storage = request.app.state.storage
    demo = request.headers.get("x-api-key") == get_settings().snajp_demo_api_key
    # Granskarens session (uppgift 2.1) skriver aldrig, också utan märket i adressen.
    besok = request.query_params.get("is_test", "").lower() in ("true", "1") or getattr(
        request.state, "granskare", False
    )
    rader = await produkter.lista(
        storage, tenant["tenant_id"], flytta=not demo and not besok, med_arkiverade=arkiverade
    )
    return {
        "produkter": [await _med_lage(storage, tenant["tenant_id"], p) for p in rader],
        "max": produkter.MAX_PRODUKTER,
    }


@router.post("/api/leads/produkter", status_code=201)
async def skapa_produkt(
    request: Request, payload: ProduktSkapaRequest, tenant: dict = Depends(require_skrivande_tenant)
) -> dict:
    storage = request.app.state.storage
    try:
        produkt = await produkter.skapa(
            storage,
            tenant["tenant_id"],
            namn=payload.namn,
            nytta=payload.nytta,
            instruktion=payload.instruktion,
            lankar=[lank.model_dump() for lank in payload.lankar],
            malgrupp=payload.malgrupp.model_dump() if payload.malgrupp else None,
        )
    except produkter.Produktfel as fel:
        raise _produktfel(fel) from None
    return await _med_lage(storage, tenant["tenant_id"], produkt)


# Före /{produkt_id}: annars läses "ordning" som ett id.
@router.put("/api/leads/produkter/ordning")
async def ordna_produkter(
    request: Request, payload: OrdningRequest, tenant: dict = Depends(require_skrivande_tenant)
) -> dict:
    for produkt_id in payload.ids:
        kraev_uuid(produkt_id, "Produkten")
    rader = await produkter.ordna(request.app.state.storage, tenant["tenant_id"], payload.ids)
    return {"produkter": rader}


@router.get("/api/leads/produkter/{produkt_id}")
async def hamta_produkt(request: Request, produkt_id: str, tenant: dict = Depends(require_tenant)) -> dict:
    storage = request.app.state.storage
    produkt = await _kundens_produkt(storage, tenant["tenant_id"], produkt_id)
    return await _med_lage(storage, tenant["tenant_id"], produkt)


@router.get("/api/leads/produkter/{produkt_id}/korningar")
async def produktens_korningar(
    request: Request, produkt_id: str, tenant: dict = Depends(require_tenant), limit: int = 20
) -> dict:
    """Körningarna som beställts för produkten (planen P6), nyast först. Samma
    sammandrag som GET /api/leads/korningar: förloppet följs i körningens vy.
    Körningar från före produkterna, och de där Iris valde produkt per bolag,
    hör inte till någon produkt och står inte här.

    Raderna går genom `_utan_kandidater` som i GET /api/leads/korningar:
    lagringen skär inte `webbpool_startad` (SEC-04), och flaggan lämnar
    aldrig API:t (granskningen av P6, M1)."""
    from .leads import _utan_kandidater

    storage = request.app.state.storage
    await _kundens_produkt(storage, tenant["tenant_id"], produkt_id)
    rader = await storage.list_leads_korningar(
        tenant["tenant_id"], limit=max(1, min(limit, 100)), sammandrag=True, produkt_id=produkt_id
    )
    return {"korningar": [_utan_kandidater(r) for r in rader]}


@router.put("/api/leads/produkter/{produkt_id}")
async def andra_produkt(
    request: Request,
    produkt_id: str,
    payload: ProduktAndraRequest,
    tenant: dict = Depends(require_skrivande_tenant),
) -> dict:
    storage = request.app.state.storage
    kraev_uuid(produkt_id, "Produkten")
    try:
        produkt = await produkter.andra(
            storage, tenant["tenant_id"], produkt_id, **payload.model_dump(exclude_none=True)
        )
    except produkter.Produktfel as fel:
        raise _produktfel(fel) from None
    if produkt is None:
        raise _fel(*_FINNS_INTE)
    return await _med_lage(storage, tenant["tenant_id"], produkt)


@router.delete("/api/leads/produkter/{produkt_id}")
async def arkivera_produkt(
    request: Request, produkt_id: str, tenant: dict = Depends(require_skrivande_tenant)
) -> dict:
    """Arkiverar: raden står kvar för leads och trådar som hör till den."""
    kraev_uuid(produkt_id, "Produkten")
    produkt = await produkter.arkivera(request.app.state.storage, tenant["tenant_id"], produkt_id)
    if produkt is None:
        raise _fel(*_FINNS_INTE)
    return produkt


# -- Uppläggen ----------------------------------------------------------------


class UpplaggSkapaRequest(BaseModel):
    """Ett eget upplägg. Basen och låset väljs aldrig här: A och B föds med produkten."""

    model_config = {"extra": "forbid"}

    namn: str = Field(min_length=1, max_length=upplagg.NAMN_MAX)
    falt: dict[str, Any] | None = None


class UpplaggAndraRequest(BaseModel):
    model_config = {"extra": "forbid"}

    namn: str | None = Field(default=None, min_length=1, max_length=upplagg.NAMN_MAX)
    falt: dict[str, Any] | None = None


_UPPLAGG_FINNS_INTE = (404, "finns_inte", "Upplägget finns inte.", "The format does not exist.")
_LAST = (
    409, "last",
    "A och B är låsta upplägg. Lägg till ett eget för att ändra något.",
    "A and B are locked formats. Add your own to change something.",
)
_I_TEST = (
    409, "i_test",
    "Upplägget ingår i ett test som inte är avslutat. Avsluta testet först, så att mätningen håller.",
    "The format is part of a test that has not ended. End the test first, so the measurement holds.",
)

#: Valen som finns, så att gränssnittet inte bär en egen kopia av listorna.
_VAL = {
    "langd": [{"varde": langd, "ordtak": tak} for langd, tak in upplagg.LANGDER.items()],
    "oppning": list(upplagg.OPPNINGAR),
    "delar": list(upplagg.DELAR),
    "avslut": list(upplagg.AVSLUT),
    "amnesrad": list(upplagg.AMNESRADER),
    "instruktion_max": upplagg.INSTRUKTION_MAX,
    "forebild_max": upplagg.FOREBILD_MAX,
    "namn_max": upplagg.NAMN_MAX,
}


def _upplagget(rad: dict[str, Any]) -> dict[str, Any]:
    """Upplägget som vägarna lämnar det, med provutkastet i kundens form
    (ett prov som stått som pågående i över fem minuter är avbrutet)."""
    return {**upplagg.for_kunden(rad), "exempel": upplaggsexempel.for_kunden(rad.get("exempel"))}


async def _kundens_upplagg(storage, tenant_id: str, upplagg_id: str) -> dict[str, Any]:
    kraev_uuid(upplagg_id, "Upplägget")
    rad = await storage.hamta_upplagg(tenant_id, upplagg_id)
    if rad is None:
        raise _fel(*_UPPLAGG_FINNS_INTE)
    return rad


async def _kraev_andringsbart(storage, tenant_id: str, rad: dict[str, Any]) -> None:
    """Ett låst upplägg ändras aldrig, och en arm i ett oavslutat test inte förrän testet är slut."""
    if rad["last"]:
        raise _fel(*_LAST)
    test = await storage.oavslutat_test(tenant_id, rad["produkt_id"])
    if test and any(arm.get("upplagg_id") == rad["id"] for arm in test["armar"]):
        raise _fel(*_I_TEST)


@router.get("/api/leads/produkter/{produkt_id}/upplagg")
async def lista_upplagg(request: Request, produkt_id: str, tenant: dict = Depends(require_tenant)) -> dict:
    storage = request.app.state.storage
    await _kundens_produkt(storage, tenant["tenant_id"], produkt_id)
    rader = await storage.lista_upplagg(tenant["tenant_id"], produkt_id)
    return {
        "upplagg": [_upplagget(r) for r in rader],
        "max_egna": upplagg.MAX_EGNA,
        "val": _VAL,
    }


@router.post("/api/leads/produkter/{produkt_id}/upplagg", status_code=201)
async def skapa_upplagg(
    request: Request,
    produkt_id: str,
    payload: UpplaggSkapaRequest,
    tenant: dict = Depends(require_skrivande_tenant),
) -> dict:
    storage = request.app.state.storage
    await _kundens_produkt(storage, tenant["tenant_id"], produkt_id)
    try:
        namn = upplagg.validera_namn(payload.namn)
        falt = upplagg.validera_falt(payload.falt or {})
    except produkter.Produktfel as fel:
        raise _produktfel(fel) from None
    egna = [u for u in await storage.lista_upplagg(tenant["tenant_id"], produkt_id) if not u["last"]]
    if len(egna) >= upplagg.MAX_EGNA:
        raise _fel(
            409, "for_manga",
            f"En produkt har högst {upplagg.MAX_EGNA} egna upplägg. Arkivera ett för att lägga till ett nytt.",
            f"A product has at most {upplagg.MAX_EGNA} formats of its own. Archive one to add a new one.",
        )
    rad = await storage.skapa_upplagg(tenant["tenant_id"], produkt_id=produkt_id, namn=namn, falt=falt)
    return _upplagget(rad)


@router.get("/api/leads/upplagg/{upplagg_id}")
async def hamta_upplagg(request: Request, upplagg_id: str, tenant: dict = Depends(require_tenant)) -> dict:
    rad = await _kundens_upplagg(request.app.state.storage, tenant["tenant_id"], upplagg_id)
    return _upplagget(rad)


@router.put("/api/leads/upplagg/{upplagg_id}")
async def andra_upplagg(
    request: Request,
    upplagg_id: str,
    payload: UpplaggAndraRequest,
    tenant: dict = Depends(require_skrivande_tenant),
) -> dict:
    storage = request.app.state.storage
    rad = await _kundens_upplagg(storage, tenant["tenant_id"], upplagg_id)
    await _kraev_andringsbart(storage, tenant["tenant_id"], rad)
    nytt: dict[str, Any] = {}
    try:
        if payload.namn is not None:
            nytt["namn"] = upplagg.validera_namn(payload.namn)
        if payload.falt is not None:
            nytt["falt"] = upplagg.validera_falt(payload.falt)
            # Provutkastet visade de gamla fälten. Ett prov som pågår sparar
            # inte sitt utfall över det här (upplaggsexempel.kor).
            if nytt["falt"] != upplagg.normalisera_falt(rad.get("falt")):
                nytt["exempel"] = None
    except produkter.Produktfel as fel:
        raise _produktfel(fel) from None
    sparad = await storage.uppdatera_upplagg(tenant["tenant_id"], upplagg_id, **nytt)
    return _upplagget(sparad or rad)


@router.delete("/api/leads/upplagg/{upplagg_id}")
async def arkivera_upplagg(
    request: Request, upplagg_id: str, tenant: dict = Depends(require_skrivande_tenant)
) -> dict:
    """Arkiverar: raden står kvar för trådarna som skrevs i upplägget."""
    storage = request.app.state.storage
    rad = await _kundens_upplagg(storage, tenant["tenant_id"], upplagg_id)
    await _kraev_andringsbart(storage, tenant["tenant_id"], rad)
    if rad["standard"]:
        raise _fel(
            409, "standard",
            "Det här är produktens standardupplägg. Välj ett annat som standard först.",
            "This is the product's default format. Choose another one as default first.",
        )
    sparad = await storage.uppdatera_upplagg(tenant["tenant_id"], upplagg_id, arkiverad=True)
    return _upplagget(sparad or rad)


@router.put("/api/leads/upplagg/{upplagg_id}/standard")
async def valj_standardupplagg(
    request: Request, upplagg_id: str, tenant: dict = Depends(require_skrivande_tenant)
) -> dict:
    """Upplägget nya utkast för produkten skrivs i när inget test pågår. A och B går att välja."""
    storage = request.app.state.storage
    rad = await _kundens_upplagg(storage, tenant["tenant_id"], upplagg_id)
    sparad = await storage.satt_standardupplagg(tenant["tenant_id"], rad["produkt_id"], upplagg_id)
    if sparad is None:
        raise _fel(*_UPPLAGG_FINNS_INTE)
    return _upplagget(sparad)


# -- Visa exempel (planen P6 steg 6) ------------------------------------------


async def _skriv_provutkast(storage, tenant_id: str, **kw: Any) -> dict[str, Any]:
    """Utkastkedjan i provläge. En egen funktion så att testerna kan byta den."""
    from ..agent.leads_research_v2 import run_outreach_draft_v2

    return await run_outreach_draft_v2(storage, tenant_id, **kw)


_PROV_PAGAR = (
    409, "pagar",
    "Ett provutkast skrivs redan för upplägget. Det tar oftast under en minut.",
    "A sample draft is already being written for this format. It usually takes less than a minute.",
)
_INGEN_KORNING = (
    409, "ingen_korning",
    "Det finns inget bolag att skriva provet mot än. Kör Iris en gång, så skrivs provet mot ett av bolagen.",
    "There is no company to write the sample for yet. Run Iris once, and the sample is written for one of the companies.",
)


@router.post("/api/leads/upplagg/{upplagg_id}/exempel", status_code=202)
async def visa_exempel(
    request: Request, upplagg_id: str, tenant: dict = Depends(require_skrivande_tenant)
) -> dict:
    """Startar ett provutkast i det SPARADE upplägget mot ett bolag ur kundens
    senaste körningar. Samma kedja som ett riktigt utkast, men inget köas,
    ingen tråd skapas och inget skickas. Förlopp och utfall står på upplägget
    (GET /api/leads/upplagg/{id}, fältet `exempel`) och finns kvar efter en
    omladdning. Kostar två till sex modellanrop."""
    from .leads import _kraev_leads_budget, _require_live_llm

    storage = request.app.state.storage
    tid = tenant["tenant_id"]
    rad = await _kundens_upplagg(storage, tid, upplagg_id)
    if rad["arkiverad"]:
        raise _fel(*_UPPLAGG_FINNS_INTE)
    if upplaggsexempel.pagar(rad.get("exempel")):
        raise _fel(*_PROV_PAGAR)
    funnet = await upplaggsexempel.valj_bolag(storage, tid, rad["produkt_id"])
    if funnet is None:
        raise _fel(*_INGEN_KORNING)
    _require_live_llm()
    await _kraev_leads_budget(storage, tid)
    prospekt, sparad = funnet
    exempel = await upplaggsexempel.markera_start(storage, tid, upplagg_id, prospekt.get("company_name") or "")
    if exempel is None:  # ett annat klick hann före
        raise _fel(*_PROV_PAGAR)
    upplaggsexempel.starta_i_bakgrunden(
        upplaggsexempel.kor(
            storage, tenant, rad, prospekt, sparad,
            startad_at=exempel["startad_at"], skriv_utkast=_skriv_provutkast,
        )
    )
    return {**_upplagget({**rad, "exempel": exempel})}


# -- Testet: två till fyra armar (planen P6 steg 5) -------------------------


class ArmRequest(BaseModel):
    model_config = {"extra": "forbid"}

    upplagg_id: str = Field(min_length=1, max_length=64)
    erbjudande: str | None = Field(default=None, max_length=80)
    vikt: int = Field(default=1, ge=upplaggstest.MIN_VIKT, le=upplaggstest.MAX_VIKT)


class TestSkapaRequest(BaseModel):
    model_config = {"extra": "forbid"}

    armar: list[ArmRequest] = Field(min_length=upplaggstest.MIN_ARMAR, max_length=upplaggstest.MAX_ARMAR)


class TestStatusRequest(BaseModel):
    model_config = {"extra": "forbid"}

    status: Literal["aktivt", "pausat", "avslutat"]


_TEST_FINNS_INTE = (404, "finns_inte", "Testet finns inte.", "The test does not exist.")
_TEST_FINNS = (
    409, "test_finns",
    "Produkten har redan ett test som inte är avslutat. Avsluta det innan du startar ett nytt.",
    "The product already has a test that has not ended. End it before starting a new one.",
)
_TEST_AVSLUTAT = (
    409, "avslutat",
    "Testet är avslutat och startas inte om. Starta ett nytt test i stället.",
    "The test has ended and is not restarted. Start a new test instead.",
)

#: Så många avslutade test visas under det pågående.
_TIDIGARE_TEST = 5


def _testfel(fel: upplaggstest.Testfel) -> HTTPException:
    return _fel(fel.status, fel.kod, fel.sv, fel.en)


@router.get("/api/leads/produkter/{produkt_id}/test")
async def produktens_test(request: Request, produkt_id: str, tenant: dict = Depends(require_tenant)) -> dict:
    """Produktens pågående eller pausade test med räkningen per arm, de senast
    avslutade, och det som går att välja till en arm."""
    storage = request.app.state.storage
    tid = tenant["tenant_id"]
    produkt = await _kundens_produkt(storage, tid, produkt_id)
    alla = await storage.lista_tester(tid, produkt_id)
    oavslutat = next((t for t in alla if t["status"] != "avslutat"), None)
    return {
        "test": await upplaggstest.for_kunden(storage, tid, oavslutat) if oavslutat else None,
        "tidigare": [
            await upplaggstest.for_kunden(storage, tid, t)
            for t in [t for t in alla if t["status"] == "avslutat"][:_TIDIGARE_TEST]
        ],
        "erbjudanden": await upplaggstest.valbara_erbjudanden(storage, tid, produkt["namn"]),
        "min_armar": upplaggstest.MIN_ARMAR,
        "max_armar": upplaggstest.MAX_ARMAR,
        "min_skickade": upplaggstest.erbjudanden.MIN_SKICKADE,
    }


@router.post("/api/leads/produkter/{produkt_id}/test", status_code=201)
async def starta_test(
    request: Request, produkt_id: str, payload: TestSkapaRequest,
    tenant: dict = Depends(require_skrivande_tenant),
) -> dict:
    """Startar ett test. Nya leads för produkten lottas mellan armarna från nu."""
    storage = request.app.state.storage
    tid = tenant["tenant_id"]
    produkt = await _kundens_produkt(storage, tid, produkt_id)
    if produkt["arkiverad"]:
        raise _fel(*_FINNS_INTE)
    try:
        armar = await upplaggstest.validera_armar(
            storage, tid, produkt, [arm.model_dump() for arm in payload.armar]
        )
    except upplaggstest.Testfel as fel:
        raise _testfel(fel) from fel
    try:
        test = await storage.skapa_test(tid, produkt_id=produkt_id, armar=armar)
    except ValueError as fel:
        if str(fel) == "test_finns":
            raise _fel(*_TEST_FINNS) from fel
        raise _fel(*_FINNS_INTE) from fel
    return await upplaggstest.for_kunden(storage, tid, test)


@router.put("/api/leads/tester/{test_id}")
async def andra_teststatus(
    request: Request, test_id: str, payload: TestStatusRequest,
    tenant: dict = Depends(require_skrivande_tenant),
) -> dict:
    """Pausar, återupptar eller avslutar testet. Ett avslutat test väcks inte."""
    storage = request.app.state.storage
    tid = tenant["tenant_id"]
    kraev_uuid(test_id, "Testet")
    test = await storage.hamta_test(tid, test_id)
    if test is None:
        raise _fel(*_TEST_FINNS_INTE)
    if test["status"] == "avslutat":
        raise _fel(*_TEST_AVSLUTAT)
    andrat = await storage.satt_teststatus(tid, test_id, payload.status)
    if andrat is None:
        raise _fel(*_TEST_AVSLUTAT)
    return await upplaggstest.for_kunden(storage, tid, andrat)
