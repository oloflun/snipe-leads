"""Kalendern (planen 2026-12-04, del H): `GET /api/kalender`.

Vyn Kalender syns för den som har Leads eller tillägget Snajp CRM (antagande
10, agentens förslag). Grinden sitter här också: källorna läses bara när
arbetsytan har det de kommer ifrån, och en arbetsyta med inget av dem får 404,
som en yta man inte har (deps.require_bookkeeping_tenant).

Logiken står i app/kalender/vy.py. Ingenting lagras.
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from ..kalender import vy as kalender
from ..crm import tillgang
from .deps import require_tenant

router = APIRouter()


async def kallor(storage, tenant_id: str) -> tuple[bool, bool]:
    """(Leads, Snajp CRM) för arbetsytan. `products is None` är en kund utan
    kopplad arbetsyta: där är webbens grind den enda, som för de andra
    produktgrindarna, och Leads räknas som på."""
    products = await storage.get_tenant_products(tenant_id)
    leads = products is None or "leads" in products
    crm = await tillgang.har_tillgang(storage, tenant_id)
    return leads, crm


@router.get("/api/kalender")
async def kalenderposter(
    request: Request,
    fran: date = Query(..., description="Första dagen, ÅÅÅÅ-MM-DD."),
    till: date = Query(..., description="Sista dagen, inräknad."),
    tenant: dict = Depends(require_tenant),
) -> dict:
    storage = request.app.state.storage
    leads, crm = await kallor(storage, tenant["tenant_id"])
    if not leads and not crm:
        raise HTTPException(status_code=404, detail="Sidan finns inte.")
    try:
        return await kalender.poster(storage, tenant["tenant_id"], fran, till, leads=leads, crm=crm)
    except kalender.Intervallfel as fel:
        raise HTTPException(status_code=422, detail=str(fel)) from None
