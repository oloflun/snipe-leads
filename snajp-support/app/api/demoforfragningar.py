"""Demoförfrågningarna från `/boka-demo`: `POST /api/demoforfragningar` (se app/demoforfragan.py).

Next-servern anropar med master-nyckeln, EFTER att den sparat förfrågan i
`demo_requests` (lib/actions/demo.ts). Webbläsaren når aldrig vägen direkt.
Svaret säger om ett ärende skapades; besökaren får samma besked oavsett, för
förfrågan är redan sparad. En väg som faller här rapporterar sig själv till
felrapporten.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from .. import demoforfragan
from .deps import require_master_key

router = APIRouter()


class DemoforfraganRequest(BaseModel):
    namn: str = Field(..., min_length=1, max_length=120)
    foretag: str | None = Field(default=None, max_length=160)
    epost: str = Field(..., min_length=3, max_length=254)
    onskad_tid: str | None = Field(default=None, max_length=200)
    meddelande: str | None = Field(default=None, max_length=2000)
    #: Sidan formuläret stod på. Tvättas till en sökväg utan frågesträng.
    kalla: str | None = Field(default=None, max_length=120)


@router.post("/api/demoforfragningar")
async def ta_emot_demoforfragan(
    request: Request, payload: DemoforfraganRequest, _: dict = Depends(require_master_key)
) -> dict:
    utfall = await demoforfragan.meddela(request.app.state.storage, payload.model_dump())
    return {"mottagen": True, "arende": utfall["arende"], "skal": utfall["skal"]}
