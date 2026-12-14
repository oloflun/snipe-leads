"""Skyddad uteslutningslista (planen P10, migration 200).

Kundens befintliga kunder som kontrollsummor. Webbläsaren räknar summorna med
kundens salt (lib/leads/uteslutning.ts) och skickar bara dem: varken
bolagsnamn, organisationsnummer eller webbadress når servern, och därmed inte
heller loggarna. Iris och listbygget hoppar över bolagen genom
app/leads/upptagna.py, som räknar samma summor för varje kandidat.

## Vad som aldrig tas emot

Varje modell här har `extra="forbid"`, och en summa är exakt 64 hextecken. Ett
anrop som bär `company_name`, `orgnr`, `website` eller ett värde som inte är
en summa får 422, och ingenting sparas (INV-SEC-017).

## Vad skyddet är

Listan går inte att läsa ut ur databasen, ur en säkerhetskopia eller ur
testmiljön (tabellerna speglas inte). Den som har både saltet och summorna kan
pröva om ett visst bolag står på listan: det är så körningen hoppar över
bolagen, och det sägs rakt ut till kunden i gränssnittet. Se
docs/plan-buddy/p10.md, Agentens val 4.

## Vad som loggas

Ingenting ur kroppen. Vägarna loggar inte summor, salt eller antal per bolag.
Varje fråga till `/finns` blir en rad i kundens åtkomstlogg (kanalen `kund`):
när och vägen, aldrig summorna eller svaret. Frågorna har ett tak per kund och
timme (FRAGOR_PER_TIMME).
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from ..config import DEFAULT_TENANT_ID
from ..granskare import session as granskarsession
from ..leads import upptagna
from .deps import kraev_uuid, neka_kundbesok, require_tenant

router = APIRouter()

#: Högst så här många bolag i en skyddad lista, som en läsbar lista (leads_suite.MAX_IMPORTRADER).
MAX_RADER = 5000
#: Rader per anrop: webbläsaren skickar en stor lista i delar.
MAX_PER_ANROP = 500
#: En fråga gäller ETT bolag: dess nummer, namn och adressens domän med upp till
#: fem domäner över den (shop.kund.se prövas också som kund.se, granskningen
#: 2026-12-06, 2e). Fler summor per fråga hade gjort vägen till ett uppslagsverk.
MAX_SUMMOR_PER_FRAGA = 8
#: Frågor per kund och timme (granskningen 2026-12-06, 2b). En människa som
#: prövar bolag i rutan kommer inte dit; den som prövar nummer efter nummer gör
#: det efter trettio. Räknas i lagringen (platform_rate_events), så att taket
#: överlever en omstart och gäller över alla repliker.
FRAGOR_PER_TIMME = 30
_TAKSLAG = "uteslutning_finns"

Summa = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class Summarad(BaseModel):
    """Ett bolag: summan av numret, namnet och domänerna. Inget annat fält."""

    model_config = ConfigDict(extra="forbid")

    summor: list[Summa] = Field(..., min_length=1, max_length=4)


class UppladdningRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    #: Krävs när anropet skapar listan; en fortsättning (`list_id`) har redan en.
    titel: str | None = Field(default=None, min_length=1, max_length=200)
    list_id: str | None = None
    rader: list[Summarad] = Field(..., min_length=1, max_length=MAX_PER_ANROP)
    #: Proxyn lägger fältet på varje skrivning under ett kundbesök. Det läses
    #: bara för att neka: Snajp laddar inte upp en lista i kundens namn.
    is_test: bool = False


class FragaRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summor: list[Summa] = Field(..., min_length=1, max_length=MAX_SUMMOR_PER_FRAGA)
    is_test: bool = False


def _neka_demo(tenant: dict) -> None:
    """Demonyckeln står i källkoden och är känd: ett salt eller en lista under
    den hade varit läsbar för vem som helst."""
    if tenant["tenant_id"] == DEFAULT_TENANT_ID:
        raise HTTPException(
            status_code=403,
            detail={"code": "demo", "meddelande": "Demokontot har ingen uteslutningslista.",
                    "message": "The demo account has no exclusion list."},
        )


def _lista_ut(lista: dict[str, Any], antal: int) -> dict[str, Any]:
    return {**lista, "item_count": antal}


@router.get("/api/leads/uteslutning")
async def las(request: Request, tenant: dict = Depends(require_tenant)) -> dict:
    """Kundens salt och dess skyddade listor (id, titel, antal, skapad).
    Saltet skapas vid första läsningen."""
    _neka_demo(tenant)
    storage = request.app.state.storage
    tenant_id = tenant["tenant_id"]
    # Granskarens session (uppgift 2.1) skapar inget salt: utan salt finns inga skyddade listor.
    las = granskarsession.endast_lasning()
    salt = await storage.uteslutningssalt(tenant_id, skapa=not las)
    if not salt and las:
        return {"salt": None, "listor": []}
    if not salt:
        # Tabellen saknas: migration 200 är inte körd i den här miljön.
        raise HTTPException(
            status_code=503,
            detail={"code": "ej_tillganglig", "meddelande": "Skyddade listor är inte påslagna i den här miljön än.",
                    "message": "Protected lists are not enabled in this environment yet."},
        )
    # Bara de skyddade listorna, en i taget på sitt id: listhuvudena läses
    # inte i klump här (INV-SEC-008 vaktar den läsningen, tests/leads/test_webbpool.py).
    listor = []
    for list_id, antal in (await storage.rakna_uteslutningssummor(tenant_id)).items():
        lista = await storage.get_lead_list(tenant_id, list_id)
        if lista and lista.get("skyddad"):
            listor.append({"id": str(lista["id"]), "titel": lista["titel"], "antal": antal,
                           "created_at": lista.get("created_at")})
    listor.sort(key=lambda l: str(l["created_at"] or ""), reverse=True)
    return {"salt": salt, "listor": listor}


_UPPLADDNING_SV = "Du tittar som kunden. En kundlista laddas bara upp av kunden själv."
_UPPLADDNING_EN = "You are viewing as the customer. Only the customer uploads a customer list."
_FRAGA_SV = "Du tittar som kunden. Bara kunden själv kan fråga om ett bolag står på en skyddad lista."
_FRAGA_EN = "You are viewing as the customer. Only the customer can ask whether a company is on a protected list."


@router.post("/api/leads/uteslutning", status_code=201,
             dependencies=[Depends(neka_kundbesok(_UPPLADDNING_SV, _UPPLADDNING_EN))])
async def ladda_upp(request: Request, payload: UppladdningRequest, tenant: dict = Depends(require_tenant)) -> dict:
    """Skapar en skyddad lista, eller fyller på en (`list_id`). Samma bolag två
    gånger blir en rad. Svaret: listan, och hur många bolag som lades."""
    _neka_demo(tenant)
    if payload.is_test:
        raise HTTPException(
            status_code=403,
            detail={"code": "kundbesok", "meddelande": _UPPLADDNING_SV, "message": _UPPLADDNING_EN},
        )
    storage = request.app.state.storage
    tenant_id = tenant["tenant_id"]
    antal = await storage.rakna_uteslutningssummor(tenant_id)

    if payload.list_id:
        kraev_uuid(payload.list_id, "Listan")
        lista = await storage.get_lead_list(tenant_id, payload.list_id)
        if not lista:
            raise HTTPException(status_code=404, detail="Listan finns inte.")
        if not lista.get("skyddad"):
            raise HTTPException(status_code=409, detail="Listan är ingen skyddad lista och kan inte fyllas på med summor.")
    elif not (payload.titel or "").strip():
        raise HTTPException(status_code=422, detail="Listan saknar titel.")
    else:
        lista = None

    redan = antal.get(str(lista["id"]), 0) if lista else 0
    if redan + len(payload.rader) > MAX_RADER:
        raise HTTPException(status_code=422, detail="Högst 5 000 bolag per lista.")
    # Summorna av allmänna domäner (gmail, kataloger) stryks: de pekar inte ut ett
    # bolag (upptagna.allmanna_summor). En rad som bara bar en sådan sparas inte.
    salt = await storage.uteslutningssalt(tenant_id)
    if not salt:
        raise HTTPException(status_code=409, detail="Läs listans nyckel först (GET /api/leads/uteslutning).")
    allmanna = upptagna.allmanna_summor(salt)
    rader = [s for s in ([x for x in r.summor if x not in allmanna] for r in payload.rader) if s]
    if lista is None:
        lista = await storage.skapa_skyddad_lista(tenant_id, titel=(payload.titel or "").strip())
    lagda = await storage.lagg_uteslutningssummor(tenant_id, str(lista["id"]), rader) if rader else 0
    # Kvittot skiljer på varför en rad inte sparades (granskningen 2026-12-06):
    # en dubblett av ett bolag som redan står i listan, eller en rad som bara bar
    # en allmän domän. `hoppade_over` är summan, som förut.
    return {"list": _lista_ut(lista, redan + lagda), "antal": lagda, "hoppade_over": len(payload.rader) - lagda,
            "dubbletter": len(rader) - lagda, "allman_doman": len(payload.rader) - len(rader)}


def _neka_kundbesok(is_test: bool, meddelande: str, message: str) -> None:
    if is_test:
        raise HTTPException(status_code=403, detail={"code": "kundbesok", "meddelande": meddelande, "message": message})


@router.post("/api/leads/uteslutning/finns", dependencies=[Depends(neka_kundbesok(_FRAGA_SV, _FRAGA_EN))])
async def finns(request: Request, payload: FragaRequest, tenant: dict = Depends(require_tenant)) -> dict:
    """Står bolaget på någon av kundens skyddade listor? Ja eller nej, inget
    mer. Under ett kundbesök nekas frågan: annars hade den som tittar som
    kunden kunnat pröva bolag efter bolag, och då vore listan läsbar för Snajp."""
    _neka_demo(tenant)
    _neka_kundbesok(payload.is_test, _FRAGA_SV, _FRAGA_EN)
    storage = request.app.state.storage
    tenant_id = tenant["tenant_id"]
    await _inom_taket(storage, tenant_id)
    # En rad i kundens åtkomstlogg per fråga: vägen, aldrig summorna eller svaret.
    await _logga_fragan(request, tenant_id)
    salt = await storage.uteslutningssalt(tenant_id)
    if not salt:
        return {"finns": False}
    allmanna = upptagna.allmanna_summor(salt)
    summor = [s for s in payload.summor if s not in allmanna]
    return {"finns": bool(summor) and await storage.finns_uteslutningssumma(tenant_id, summor)}


async def _inom_taket(storage: Any, tenant_id: str) -> None:
    """429 `for_manga_fragor` efter FRAGOR_PER_TIMME frågor den senaste timmen.
    Går räkningen inte att göra nekas frågan (503): ett tak som släpper igenom när
    det inte kan läsas hade gjort listan till ett uppslagsverk just då."""
    from datetime import datetime, timedelta, timezone

    try:
        sedan = datetime.now(timezone.utc) - timedelta(hours=1)
        antal = await storage.count_rate_events(scope_kind="tenant", scope_id=tenant_id, kind=_TAKSLAG, since=sedan)
    except Exception as fel:  # noqa: BLE001
        raise HTTPException(
            status_code=503,
            detail={"code": "tak_okant", "meddelande": "Frågan går inte att ställa just nu. Försök igen om en stund.",
                    "message": "The question cannot be asked right now. Try again shortly."},
        ) from fel
    if antal >= FRAGOR_PER_TIMME:
        raise HTTPException(
            status_code=429,
            detail={"code": "for_manga_fragor",
                    "meddelande": f"Högst {FRAGOR_PER_TIMME} frågor i timmen. Försök igen om en stund.",
                    "message": f"At most {FRAGOR_PER_TIMME} questions an hour. Try again shortly."},
        )
    await storage.record_rate_events(scope_kind="tenant", scope_id=tenant_id, kind=_TAKSLAG, count=1)


async def _logga_fragan(request: Request, tenant_id: str) -> None:
    """Kanalen `kund` (migration 201): kundens egen nyckel, inte Snajps personal.
    Kastar aldrig: loggen ska inte fälla frågan."""
    import logging

    from ..sparning import anrops_id

    try:
        await request.app.state.storage.logga_adminatkomst(
            kanal="kund", admin_user_id=None, tenant_id=tenant_id, metod="POST",
            resurs="/api/leads/uteslutning/finns", request_id=anrops_id(),
        )
    except Exception:  # noqa: BLE001
        logging.getLogger("snajp-support.uteslutning").warning("Frågan kunde inte loggas (anrop %s).", anrops_id())
