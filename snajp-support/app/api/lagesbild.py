"""GET /api/lagesbild: kundens signerade lägesbild för hjälprutan (planen 2026-12-04, del K).

Vägen ligger med flit UTANFÖR hjälpens vägar (/api/hjalp/...): den nås under
kundens egen nyckel genom webbens allmänna proxy (app/api/snajp-support/[...path]),
som alla andra kundvägar, med den inloggades id i X-Snajp-User. Den lämnar bara
tal, lägen och koder (app/hjalp_lagesbild.Lagesbild, INV-HJALP-004), signerade
med tid och användare. Hjälpens nyckel når aldrig hit, och kundens nyckel når
aldrig hjälpens vägar: det som korsar gränsen är det signerade sammandraget.

Svaret är alltid 200 med `{"lagesbild": <kuvert> | null}`. Null när
HJALP_LAGESBILD_NYCKEL saknas i miljön, när användaren saknas eller inte är ett
uuid, och för hjälpens egen kund. Rutan frågar då som förut, utan tal.

Med brytaren HJALP_LAGESBILD_UTOKAD på (fas 7, av som standard) bär bilden också
underlagets åtta delar och kontots sort (se app/hjalp_lagesbild.py). Kunden kommer
alltid ur nyckeln, aldrig ur anropet, och felrapporterna är bara den inloggades egna
hos just den kunden.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from .. import hjalp_lagesbild, testlage
from ..config import get_settings
from .deps import require_tenant

router = APIRouter()


@router.get("/api/lagesbild")
async def hamta_lagesbild(request: Request, tenant: dict = Depends(require_tenant)) -> dict:
    settings = get_settings()
    nyckel = settings.hjalp_lagesbild_nyckel
    anvandare = request.headers.get("x-snajp-user")
    if not anvandare or not hjalp_lagesbild.nyckel_duger(nyckel):
        return {"lagesbild": None}
    slug = testlage.slug_ur(tenant)
    if slug == settings.hjalp_tenant_slug:
        return {"lagesbild": None}
    # Användaren är den inloggade (eller granskarens biljett, deps._satt_granskarens_anvandare):
    # bara dennes egna felrapporter hos just den här kunden räknas i den utökade bilden.
    bild = await hjalp_lagesbild.bygg(
        request.app.state.storage, tenant["tenant_id"], slug=slug, anvandare=anvandare, settings=settings
    )
    return {"lagesbild": hjalp_lagesbild.signera(bild, anvandare=anvandare, nyckel=nyckel)}
