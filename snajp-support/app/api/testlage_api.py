"""Testlägets vägar (app/testlage.py, kontraktet i docs/crm/TESTLAGE.md § 2).

  * GET  /api/testlage                                   kundens läge (kundens nyckel)
  * GET  /api/admin/tenants/{tenant_id}/testlage         samma läge, för adminens kundsida
  * PUT  /api/admin/tenants/{tenant_id}/testlage         undantaget: {"undantag": bool}
  * POST /api/admin/tenants/{tenant_id}/testlage/provperiod
                                                         provperioden startar, testläget lyfts;
                                                         kropp {"user_id": "<uuid>"} (frivillig)

Provperiodens start ligger bakom master-nyckeln och inte bakom kundens: det
är webbens serveråtgärd (lib/actions/testlage.ts) som prövar att den inloggade
är ägare och att organisationsnummer och faktureringsadress är giltiga. En
kundväg hade gått att nå direkt genom webbens allmänna proxy av vem som helst
i arbetsytan, utan de prövningarna. Serveråtgärden skickar den inloggades
användar-id (aldrig namn eller adress), som hamnar i plattformsloggen och
plattformsärendet.

Adminvägarna går genom `require_master_key`, som skriver åtkomstloggen
(INV-SEC-013) med adminens id och kunden ur sökvägen. Varje fel bär kod och
text på svenska och engelska (`kund_saknas`, `inte_testkund`).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from .. import testlage
from .adminlogg import ADMIN_RUBRIK, _uuid
from .deps import require_master_key, require_tenant

router = APIRouter()
admin = APIRouter(prefix="/api/admin", dependencies=[Depends(require_master_key)])


class UndantagRequest(BaseModel):
    undantag: bool


class ProvperiodRequest(BaseModel):
    #: Den inloggades användar-id. Bara ett giltigt uuid behålls.
    user_id: str | None = None


@router.get("/api/testlage")
async def hamta_testlage(request: Request, tenant: dict = Depends(require_tenant)) -> dict:
    return await testlage.som_svar(request.app.state.storage, tenant["tenant_id"], slug=testlage.slug_ur(tenant))


@admin.get("/tenants/{tenant_id}/testlage")
async def admin_hamta_testlage(request: Request, tenant_id: str) -> dict:
    kund = await testlage._tenant(request.app.state.storage, tenant_id)
    return await testlage.som_svar(request.app.state.storage, tenant_id, slug=kund.get("slug"))


@admin.put("/tenants/{tenant_id}/testlage")
async def admin_satt_undantag(request: Request, tenant_id: str, payload: UndantagRequest) -> dict:
    return await testlage.satt_undantag(
        request.app.state.storage, tenant_id, undantag=payload.undantag,
        av=_uuid(request.headers.get(ADMIN_RUBRIK)),
    )


@admin.post("/tenants/{tenant_id}/testlage/provperiod")
async def admin_starta_provperiod(request: Request, tenant_id: str, payload: ProvperiodRequest | None = None) -> dict:
    storage = request.app.state.storage
    utfall = await testlage.starta_provperiod(storage, tenant_id, av=_uuid((payload.user_id if payload else None)))
    return {**utfall, **await testlage.som_svar(storage, tenant_id)}
