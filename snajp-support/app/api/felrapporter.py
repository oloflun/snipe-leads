"""Webbens felrapporter: `POST /api/felrapporter` (se app/felrapport.py).

Next-servern anropar med master-nyckeln, efter att själv ha läst sessionen:
webbläsaren når aldrig den här vägen direkt. Kroppen bär bara felets yttre
form (källa, kod, metod, sökväg, referens) och kundens slug. Ingen
frågesträng, ingen kropp, inget felmeddelande och ingen användare: en
felrapport ska inte kunna bli en väg för kunddata in i adminytan.

Svaret säger om ett ärende finns, aldrig mer: webben visar samma besked för
användaren vare sig rapporten gick fram eller inte.
"""

from __future__ import annotations

import logging
from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, field_validator

from .. import felrapport
from .deps import require_master_key

router = APIRouter()
logger = logging.getLogger("snajp-support.felrapporter")


class FelrapportRequest(BaseModel):
    #: Var felet syntes: i webbläsaren (felgräns, oväntat svar) eller när
    #: Next-servern ritade sidan.
    kalla: Literal["webb", "webbserver"]
    kod: int | None = Field(default=None, ge=400, le=599)
    metod: str | None = Field(default=None, max_length=10)
    #: Bara sökvägen. En frågesträng kan bära ett lead-id, en sökterm eller en
    #: mejladress, och avvisas därför i stället för att klippas tyst.
    vag: str = Field(..., min_length=1, max_length=300)
    referens: str | None = Field(default=None, max_length=64)
    feltyp: str | None = Field(default=None, max_length=60)
    kund: str | None = Field(default=None, max_length=100)
    #: Kraschens spår (uppgift 2.7): en rad per ram, `fil:rad[:kolumn] funktion`.
    #: Tvättas rad för rad i `felrapport.ren_spar`, och används bara med
    #: GRANSKARE_PA på. En rad som inte håller stryks, rapporten avvisas inte.
    spar: str | None = Field(default=None, max_length=2000)

    @field_validator("vag")
    @classmethod
    def _bara_sokvag(cls, varde: str) -> str:
        varde = varde.strip()
        if (
            not varde.startswith("/")
            or varde.startswith("//")
            or any(tecken in varde for tecken in "?#")
            or any(tecken.isspace() for tecken in varde)
        ):
            raise ValueError("vag ska vara en sökväg som börjar med /, utan frågesträng")
        return varde


@router.post("/api/felrapporter")
async def ta_emot_felrapport(
    request: Request, payload: FelrapportRequest, _: dict = Depends(require_master_key)
) -> dict:
    """Gör rapporten till ett ärende (eller en händelse på det öppna). Väntar
    in skrivningen, så att svaret kan säga om ett ärende finns."""
    nummer = await felrapport.rapportera(
        request.app.state.storage,
        kalla=payload.kalla,
        kod=payload.kod,
        vag=payload.vag,
        metod=payload.metod,
        referens=payload.referens,
        feltyp=payload.feltyp,
        kund=payload.kund,
        spar=payload.spar,
    )
    return {"mottagen": True, "arende": nummer is not None}
