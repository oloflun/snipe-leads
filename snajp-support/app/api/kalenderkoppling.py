"""Kalenderkopplingen (planen 2026-12-04, del F): användarens egen kalender.

Vägarna gäller den inloggade användaren, som webben skickar i X-Snajp-User
efter sessionen (app/api/snajp-support/_lib.ts). Utan den svarar vägarna 401:
en kalenderkoppling utan användare finns inte. Koden prövar att användaren
hör till kunden (kalender/koppling.py:kraev_medlem).

- `GET  /api/kalender/kopplingar`: användarens kopplingar, leverantörerna som
  är påslagna i miljön och om arbetsytan är i testläge. Aldrig nycklarna.
- `POST /api/kalender/kopplingar/{leverantör}/start`: adressen hos
  leverantören (kalender/flode.py:starta).
- `POST /api/kalender/kopplingar/aterkomst`: koden och tillståndet från
  webbens återanrop (kalender/flode.py:aterkomst).
- `DELETE /api/kalender/kopplingar/{id}`: koppla från.

Start och återkomst kopplar: de har testlägets spärr (INV-TESTLAGE-001,
docs/crm/TESTLAGE.md) och nekas under ett kundbesök (`is_test` som proxyn
sätter på varje skrivning då), eftersom användaren då är plattformsadminen
och inte kundens. Frånkopplingen minskar alltid åtkomsten och har ingen spärr.
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from .. import testlage
from ..integrationer import hemligheter
from ..kalender import flode, koppling, leverantor
from .deps import kraev_uuid, require_tenant

router = APIRouter()

_FEL = {
    "inte_medlem": (403, "Användaren hör inte till arbetsytan.", "The user does not belong to the workspace."),
    "annan_kalender_kopplad": (
        409, "Du har redan en annan kalender kopplad. Koppla från den först.",
        "You already have another calendar connected. Disconnect it first.",
    ),
    "ej_tillganglig": (
        404, "Den kalendern går inte att koppla här ännu.", "That calendar cannot be connected here yet.",
    ),
    "ogiltigt_tillstand": (400, "Kopplingen gick inte att slutföra. Börja om.", "The connection could not be completed. Start again."),
    "fel_anvandare": (
        403, "Kopplingen startades av någon annan. Börja om från dina egna inställningar.",
        "The connection was started by someone else. Start again from your own settings.",
    ),
    "tillstandet_ar_anvant": (400, "Länken har redan använts. Börja om.", "The link has already been used. Start again."),
    "tillstandet_har_gatt_ut": (400, "Det tog för lång tid. Börja om.", "It took too long. Start again."),
    "nekad_av_leverantoren": (
        400, "Kalendern godkände inte kopplingen. Försök igen.", "The calendar did not approve the connection. Try again.",
    ),
    "ingen_fornyelsenyckel": (
        400, "Kalendern lämnade ingen bestående åtkomst. Försök igen.",
        "The calendar did not grant lasting access. Try again.",
    ),
    "finns_inte": (404, "Kopplingen finns inte.", "The connection does not exist."),
    "kundbesok": (
        403, "Under ett kundbesök kopplas ingen kalender: det hade varit din egen.",
        "No calendar is connected during a customer visit: it would have been your own.",
    ),
    "nyckel_saknas": (
        503, "Kalenderkopplingen är inte uppsatt i den här miljön ännu.",
        "The calendar connection is not set up in this environment yet.",
    ),
}


def _fel(kod: str) -> HTTPException:
    status, sv, en = _FEL.get(kod, (400, "Det gick inte.", "It did not work."))
    return HTTPException(status_code=status, detail={"kod": kod, "code": kod, "message": sv, "message_en": en, "meddelande": sv})


def _anvandare(request: Request) -> str:
    varde = (request.headers.get("x-snajp-user") or "").strip()
    try:
        return str(UUID(varde))
    except ValueError:
        raise HTTPException(status_code=401, detail={"kod": "ingen_anvandare", "message": "Ingen inloggad användare."}) from None


@router.get("/api/kalender/kopplingar")
async def kopplingar(request: Request, tenant: dict = Depends(require_tenant)) -> dict:
    storage = request.app.state.storage
    user_id = _anvandare(request)
    return {
        "kopplingar": await koppling.anvandarens(storage, tenant["tenant_id"], user_id),
        "leverantorer": [
            {"namn": n, "visningsnamn": leverantor.VISNINGSNAMN[n]} for n in leverantor.tillgangliga()
        ],
        "testlage": await testlage.ar_testlage(storage, tenant["tenant_id"], slug=testlage.slug_ur(tenant)),
    }


@router.post("/api/kalender/kopplingar/{namn}/start", dependencies=[Depends(testlage.sparr)])
async def starta(
    namn: str, request: Request, is_test: bool = Query(default=False), tenant: dict = Depends(require_tenant)
) -> dict:
    if is_test:
        raise _fel("kundbesok")
    user_id = _anvandare(request)
    try:
        adress = await flode.starta(request.app.state.storage, tenant["tenant_id"], user_id=user_id, namn=namn)
    except leverantor.EjTillganglig:
        raise _fel("ej_tillganglig") from None
    except koppling.Kopplingsfel as fel:
        raise _fel(fel.kod) from None
    except hemligheter.IngenNyckelError:
        raise _fel("nyckel_saknas") from None
    return {"adress": adress}


class AterkomstRequest(BaseModel):
    model_config = {"extra": "forbid"}

    leverantor: str = Field(pattern=r"^(microsoft|google|pahittad)$")
    kod: str = Field(min_length=1, max_length=4096)
    tillstand: str = Field(min_length=1, max_length=400)
    is_test: bool = False


@router.post("/api/kalender/kopplingar/aterkomst", dependencies=[Depends(testlage.sparr)])
async def aterkomst(
    payload: AterkomstRequest, request: Request, is_test: bool = Query(default=False),
    tenant: dict = Depends(require_tenant),
) -> dict:
    if is_test or payload.is_test:
        raise _fel("kundbesok")
    user_id = _anvandare(request)
    try:
        sparad = await flode.aterkomst(
            request.app.state.storage, tenant["tenant_id"], user_id=user_id, namn=payload.leverantor,
            kod=payload.kod, tillstand=payload.tillstand,
        )
    except flode.Tillstandsfel as fel:
        raise _fel(fel.kod) from None
    except koppling.Kopplingsfel as fel:
        raise _fel(fel.kod) from None
    except leverantor.EjTillganglig:
        raise _fel("ej_tillganglig") from None
    except leverantor.AvvisadNyckel:
        raise _fel("nekad_av_leverantoren") from None
    except hemligheter.IngenNyckelError:
        raise _fel("nyckel_saknas") from None
    return {"koppling": sparad}


@router.get("/api/kalender/vardar")
async def vardar(request: Request, tenant: dict = Depends(require_tenant)) -> dict:
    """Vem som kan hålla mötena (Iris inställningar › Överlämning): arbetsytans
    medlemmar, vem som har en kopplad kalender, och vem som håller dem nu
    (den valda, annars ägaren). Aldrig nycklarna."""
    from ..kalender import utskick

    storage = request.app.state.storage
    try:
        medlemmar = await storage.list_notismottagare(tenant["tenant_id"])
    except Exception:  # noqa: BLE001
        medlemmar = []
    kopplade = {
        str(k["user_id"]): k["leverantor"]
        for k in await storage.list_kalenderkopplingar(tenant["tenant_id"], lage="aktiv")
    }
    return {
        "vardar": [
            {"user_id": str(m["user_id"]), "email": m.get("email"), "roll": m.get("roll"),
             "kalender": kopplade.get(str(m["user_id"]))}
            for m in medlemmar if m.get("user_id")
        ],
        "vard_user_id": await utskick.vard_for(storage, tenant["tenant_id"]),
    }


@router.delete("/api/kalender/kopplingar/{koppling_id}")
async def koppla_fran(koppling_id: str, request: Request, tenant: dict = Depends(require_tenant)) -> dict:
    kraev_uuid(koppling_id, "Kopplingen")
    user_id = _anvandare(request)
    try:
        return await koppling.koppla_fran(
            request.app.state.storage, tenant["tenant_id"], user_id=user_id, koppling_id=koppling_id
        )
    except koppling.Kopplingsfel as fel:
        raise _fel(fel.kod) from None
