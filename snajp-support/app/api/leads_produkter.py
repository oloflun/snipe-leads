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
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from ..config import get_settings
from ..leads import produkter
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
    flyttas aldrig: det läses ur listan."""
    storage = request.app.state.storage
    demo = request.headers.get("x-api-key") == get_settings().snajp_demo_api_key
    rader = await produkter.lista(
        storage, tenant["tenant_id"], flytta=not demo, med_arkiverade=arkiverade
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
