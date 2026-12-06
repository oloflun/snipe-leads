"""Kundens säkerhetsinställningar (planen P10, migration 201): supportåtkomsten
och kundens egen vy av åtkomstloggen.

## Supportåtkomsten

Kunden avgör om Snajps personal får öppna arbetsytan, och hur länge: 1, 7 eller
30 dagar, eller stängt. Bara kunden själv kan ändra den. Demonyckeln nekas, och
den som tittar som kunden (kundbesöket: proxyn lägger `is_test=true` i
frågesträngen på varje skrivning, och i kroppen när den är ett JSON-objekt;
`deps.neka_kundbesok`) nekas också: annars hade Snajp kunnat ge sig själv åtkomst.

Om åtkomsten KRÄVS avgörs av flaggan `SUPPORTATKOMST_KRAVS` (av som standard).
Svaret säger alltid `kravs`, så att gränssnittet kan säga rakt ut om valet
styr något i dag eller bara är förberett (INV-SEC-018).

## Åtkomstloggen

Varje gång Snajps personal läser eller ändrar något hos kunden: när, på vilken
väg, läsning eller ändring, och ruttens mall. Aldrig vem hos Snajp (aktören är
`support` eller `system`), aldrig innehåll, frågesträngar eller id:n.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict

from .. import supportatkomst
from ..config import DEFAULT_TENANT_ID, get_settings
from .deps import neka_kundbesok, require_tenant

router = APIRouter()


class SupportatkomstRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    #: 0 stänger. Inga andra perioder: en åtkomst utan slut är ingen åtkomst kunden styr.
    dagar: Literal[0, 1, 7, 30]
    #: Proxyn lägger fältet på varje skrivning under ett kundbesök. Det läses
    #: bara för att neka.
    is_test: bool = False


def _iso(varde: Any) -> str | None:
    t = supportatkomst.tid(varde)
    return t.isoformat() if isinstance(t, datetime) else None


def _ut(rad: dict[str, Any] | None) -> dict[str, Any]:
    galler = supportatkomst.aktiv(rad)
    return {
        "kravs": bool(get_settings().supportatkomst_kravs),
        "aktiv": galler,
        # En passerad tid lämnas kvar: gränssnittet säger då att åtkomsten gick ut.
        "tillaten_till": _iso((rad or {}).get("tillaten_till")),
        "satt_at": _iso((rad or {}).get("updated_at")),
    }


def _neka_demo(tenant: dict) -> None:
    if tenant["tenant_id"] == DEFAULT_TENANT_ID:
        raise HTTPException(
            status_code=403,
            detail={"code": "demo", "meddelande": "Demokontot har ingen supportåtkomst att ställa in.",
                    "message": "The demo account has no support access to set."},
        )


@router.get("/api/sakerhet/supportatkomst")
async def las_supportatkomst(request: Request, tenant: dict = Depends(require_tenant)) -> dict:
    return _ut(await request.app.state.storage.supportatkomst(tenant["tenant_id"]))


_KUNDBESOK_SV = "Du tittar som kunden. Supportåtkomsten ändras bara av kunden själv."
_KUNDBESOK_EN = "You are viewing as the customer. Only the customer changes the support access."


@router.put("/api/sakerhet/supportatkomst", dependencies=[Depends(neka_kundbesok(_KUNDBESOK_SV, _KUNDBESOK_EN))])
async def satt_supportatkomst(
    request: Request, payload: SupportatkomstRequest, tenant: dict = Depends(require_tenant)
) -> dict:
    _neka_demo(tenant)
    if payload.is_test:
        raise HTTPException(
            status_code=403,
            detail={"code": "kundbesok", "meddelande": _KUNDBESOK_SV, "message": _KUNDBESOK_EN},
        )
    rad = await request.app.state.storage.satt_supportatkomst(
        tenant["tenant_id"], tillaten_till=supportatkomst.till_for(payload.dagar), satt_av="kund"
    )
    return _ut(rad)


@router.get("/api/sakerhet/atkomstlogg")
async def las_atkomstlogg(request: Request, limit: int = 100, tenant: dict = Depends(require_tenant)) -> dict:
    rader = await request.app.state.storage.kundens_atkomstlogg(tenant["tenant_id"], limit=max(1, min(limit, 500)))
    return {
        "rader": [
            {"nar": _iso(r.get("nar")), "kanal": r.get("kanal"), "atgard": r.get("atgard"),
             "resurs": r.get("resurs"), "aktor": r.get("aktor")}
            for r in rader
        ]
    }
