"""Kundens egen sändningsdomän hos mejlleverantören (Inställningar › Mejl, Egen domän).

Att lägga till, ersätta och kontrollera domänen ändrar vilken adress kundens
utskick går från. Därför samma regel som mejlvalet, i backenden
(`deps.require_agare`, granskningen av P2 2026-12-05): bara arbetsytans ägare,
aldrig demonyckeln, en demoarbetsyta eller ett kundbesök. Läsningen är öppen
för kundens nyckel."""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from ..sending_domains import apply_domain_event, apply_email_event, create_domain, get_config, verify_domain, verify_webhook
from .. import testlage
from .deps import require_agare, require_tenant
router=APIRouter()
class DomainCreate(BaseModel):
    # Okända fält nekas (422): kroppen ska aldrig kunna bära status eller kund.
    model_config = ConfigDict(extra="forbid")
    domain:str=Field(pattern=r"^[a-z0-9][a-z0-9.-]+\.[a-z]{2,}$")
    from_local_part:str=Field(default="support",pattern=r"^[a-z0-9._+-]+$")
    # Samma tak som ss_avsandare.namn (migration 186): ett längre namn fällde
    # synken, sidan och kön (granskningen av P2 2026-12-05, fynd 9).
    from_name:str=Field(default="",max_length=120)
    reply_to:str
    # Proxyn lägger på det under ett kundbesök; då skrivs ingenting.
    is_test:bool=False
@router.post('/api/sending-domain', dependencies=[Depends(testlage.sparr)])
async def create(payload:DomainCreate,request:Request,tenant:dict=Depends(require_agare)):
    if payload.is_test:
        raise HTTPException(403, {"kod": "kundbesok", "code": "kundbesok",
            "message": "The customer's email settings are not changed during a customer visit.",
            "message_en": "The customer's email settings are not changed during a customer visit.",
            "meddelande": "Under ett kundbesök ändras inte kundens mejlinställningar."})
    try:return await create_domain(request.app.state.storage,tenant['tenant_id'],**payload.model_dump(exclude={"is_test"}))
    except RuntimeError as e:raise HTTPException(502,str(e)) from e
@router.get('/api/sending-domain')
async def get(request:Request,tenant:dict=Depends(require_tenant)):
    return {'domain':await get_config(request.app.state.storage,tenant['tenant_id'])}
@router.post('/api/sending-domain/verify', dependencies=[Depends(testlage.sparr)])
async def verify(request:Request,tenant:dict=Depends(require_agare)):
    try:return await verify_domain(request.app.state.storage,tenant['tenant_id'])
    except ValueError as e:raise HTTPException(404,str(e)) from e
@router.post('/api/webhooks/resend/domains')
async def webhook(request:Request):
    raw=await request.body(); headers={k.lower():v for k,v in request.headers.items()}
    if not verify_webhook(raw,headers):raise HTTPException(401,'Ogiltig webhook-signatur.')
    return {'applied':await apply_domain_event(request.app.state.storage,await request.json())}
@router.post('/api/webhooks/resend/emails')
async def webhook_emails(request:Request):
    """Studs och klagomål på leadsutskick (send_guard regel 5e). Registreras
    hos Resend för email.bounced och email.complained, samma signering som
    domänwebhooken."""
    raw=await request.body(); headers={k.lower():v for k,v in request.headers.items()}
    if not verify_webhook(raw,headers):raise HTTPException(401,'Ogiltig webhook-signatur.')
    return {'applied':await apply_email_event(request.app.state.storage,await request.json())}
