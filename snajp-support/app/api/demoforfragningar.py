"""Demoförfrågningarna från `/boka-demo`: `POST /api/demoforfragningar` (se app/demoforfragan.py).

Next-servern anropar med master-nyckeln, EFTER att den sparat förfrågan i
`demo_requests` (lib/actions/demo.ts). Webbläsaren når aldrig vägen direkt.
Svaret säger om ett ärende skapades; besökaren får samma besked oavsett, för
förfrågan är redan sparad. En väg som faller här rapporterar sig själv till
felrapporten.

## Åtkomstloggen efter taket

Varje publikt formulär blir ett master-anrop. `require_master_key` skriver en
rad i `audit_logs` (migration 123) innan något annat prövas, så en flod mot
formuläret hade blivit en flod i åtkomstloggen. Den här vägen prövar därför
nyckeln utan att logga (`_master_nyckel`), låter förfrågans tak och
adressfönster gå först, och skriver loggraden (`logga_masteranrop`, samma
funktion) bara när något faktiskt skrevs. Vägen ligger utanför `/api/admin`
och `/api/keys`, som INV-SEC-013 kräver loggar för varje anrop.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field

from .. import demoforfragan
from .deps import require_api_key

router = APIRouter()


async def _master_nyckel(request: Request, x_api_key: str | None = Header(default=None)) -> dict:
    """Master-nyckeln, prövad som i `require_master_key` men utan loggraden (se ovan)."""
    tenant = await require_api_key(request, x_api_key)
    if not tenant["master"]:
        raise HTTPException(status_code=403, detail="Kräver master-nyckel.")
    return tenant


class DemoforfraganRequest(BaseModel):
    namn: str = Field(..., min_length=1, max_length=120)
    foretag: str | None = Field(default=None, max_length=160)
    epost: str = Field(..., min_length=3, max_length=254)
    onskad_tid: str | None = Field(default=None, max_length=200)
    meddelande: str | None = Field(default=None, max_length=2000)
    #: Sidan formuläret stod på. Bara kända sökvägar behålls (demoforfragan.KANDA_KALLOR).
    kalla: str | None = Field(default=None, max_length=120)


@router.post("/api/demoforfragningar")
async def ta_emot_demoforfragan(
    request: Request, payload: DemoforfraganRequest, _: dict = Depends(_master_nyckel)
) -> dict:
    utfall = await demoforfragan.meddela(request.app.state.storage, payload.model_dump())
    if utfall["arende"]:
        from .adminlogg import logga_masteranrop

        await logga_masteranrop(request)
    return {"mottagen": True, "arende": utfall["arende"], "skal": utfall["skal"]}
