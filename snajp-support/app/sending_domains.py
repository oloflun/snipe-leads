"""Tenant-skopad Resend-domän och DNS-onboarding."""
from __future__ import annotations
import base64, hashlib, hmac, json, time
from typing import Any
import httpx
from .config import get_settings

RESEND = "https://api.resend.com"

class DomanFel(RuntimeError):
    """Leverantörens nej eller ett nätfel vid ett domänanrop. `status` är
    leverantörens HTTP-status (None vid nätfel), `ratext` dess svar. Råtexten
    loggas men når aldrig kunden: API:t svarar med kod och båda språken
    (granskningen av P2 2026-12-05, fynd 13)."""

    def __init__(self, status: int | None, ratext: str = ""):
        super().__init__(f"Resend avvisade domänanropet ({status}): {ratext[:300]}")
        self.status = status
        self.ratext = ratext

def _headers():
    return {"Authorization": f"Bearer {get_settings().resend_api_key}", "Content-Type": "application/json"}

async def _request(method: str, path: str, **kwargs) -> dict[str, Any]:
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.request(method, RESEND + path, headers=_headers(), **kwargs)
    except httpx.HTTPError as e:
        raise DomanFel(None, type(e).__name__) from e
    if r.status_code >= 400:
        raise DomanFel(r.status_code, r.text[:300])
    return r.json()

async def get_config(storage, tenant_id: str) -> dict[str, Any] | None:
    if hasattr(storage, "pool"):
        try:
            async with storage._scoped(tenant_id) as conn:
                row = await conn.fetchrow("select * from ss_sending_domains where tenant_id=$1", tenant_id)
        except Exception as error:
            if getattr(error, "sqlstate", None) == "42P01":
                return None
            raise
        return dict(row) if row else None
    return getattr(storage, "_sending_domains", {}).get(tenant_id)

async def save_config(storage, tenant_id: str, data: dict[str, Any]) -> dict[str, Any]:
    if hasattr(storage, "pool"):
        async with storage._scoped(tenant_id) as conn:
            row = await conn.fetchrow("""insert into ss_sending_domains
              (tenant_id,resend_domain_id,sending_domain,from_local_part,from_name,reply_to,status,dns_records)
              values($1,$2,$3,$4,$5,$6,$7,$8::jsonb)
              on conflict(tenant_id) do update set resend_domain_id=excluded.resend_domain_id,
              sending_domain=excluded.sending_domain,from_local_part=excluded.from_local_part,
              from_name=excluded.from_name,reply_to=excluded.reply_to,status=excluded.status,
              dns_records=excluded.dns_records,updated_at=now() returning *""",
              tenant_id,data["resend_domain_id"],data["sending_domain"],data["from_local_part"],
              data["from_name"],data["reply_to"],data["status"],json.dumps(data["dns_records"]))
        return dict(row)
    if not hasattr(storage,"_sending_domains"): storage._sending_domains={}
    storage._sending_domains[tenant_id]={"tenant_id":tenant_id,**data}
    return storage._sending_domains[tenant_id]

async def create_domain(storage, tenant_id: str, *, domain: str, from_local_part: str, from_name: str, reply_to: str) -> dict:
    result=await _request("POST","/domains",json={"name":domain,"region":"eu-west-1","custom_return_path":"outbound"})
    return await save_config(storage,tenant_id,{"resend_domain_id":result["id"],"sending_domain":domain,
      "from_local_part":from_local_part,"from_name":from_name,"reply_to":reply_to,"status":result.get("status","not_started"),
      "dns_records":result.get("records",[])})

#: Leverantörens besked att en domän inte längre gäller. Bara de tar en
#: verifierad domän ur bruk.
_GALLER_INTE = frozenset({"failed", "temporary_failure", "partially_failed", "deleted"})
#: De statusar leverantören sätter på en domän. Annat (till exempel "updated"
#: ur händelsetypen när data saknar status) skrivs aldrig.
_KANDA = frozenset({"not_started", "pending", "verified", "partially_verified"}) | _GALLER_INTE


def ny_domanstatus(nuvarande: object, rapporterad: object) -> str | None:
    """Domänens status efter leverantörens besked, samma regel för Kontrollera
    och webhooken (andra rättningsrundan av P2 2026-12-06): en verifierad
    domän behåller sin status, och därmed kundens avsändare, tills leverantören
    uttryckligen säger att den inte längre gäller (`_GALLER_INTE`); då syns
    det för kunden som ett fel under Inställningar › Mejl. None när beskedet
    inte är en status."""
    rapporterad = str(rapporterad or "").strip()
    if rapporterad not in _KANDA:
        return None
    if nuvarande == "verified" and rapporterad not in _GALLER_INTE:
        return "verified"
    return rapporterad


async def verify_domain(storage, tenant_id: str) -> dict:
    """Ber leverantören kontrollera domänen igen och läser sedan domänen hos den.

    En verifierad domän behåller sin status, och därmed kundens avsändare, tills
    leverantören säger att den inte längre gäller (`failed`, `temporary_failure`).
    Förut blev den alltid `pending`, och utskicken bytte från kundens domän till
    Snajp-adressen vid varje Kontrollera (granskningen av P2 2026-12-05, fynd 8).
    `pending` gäller bara en domän som aldrig varit verifierad. DNS-posterna
    uppdateras ur svaret, så att ytan visar läget efter kontrollen."""
    cfg=await get_config(storage,tenant_id)
    if not cfg: raise ValueError("Ingen sänddomän är skapad.")
    domain_id=cfg['resend_domain_id']
    await _request("POST",f"/domains/{domain_id}/verify")
    cfg=dict(cfg)
    try:
        las=await _request("GET",f"/domains/{domain_id}")
    except Exception:  # noqa: BLE001 — kontrollen är begärd; läget kommer med webhooken
        las={}
    status=str((las or {}).get("status") or "").strip()
    if isinstance((las or {}).get("records"),list):
        cfg["dns_records"]=las["records"]
    if cfg.get("status")=="verified":
        cfg["status"]=ny_domanstatus("verified",status) or "verified"
    else:
        cfg["status"]=status if status and status!="not_started" else "pending"
    return await save_config(storage,tenant_id,cfg)

async def apply_domain_event(storage, payload: dict) -> bool:
    data=payload.get("data") or {}; domain_id=data.get("id") or data.get("domain_id")
    if not domain_id:return False
    status=data.get("status") or payload.get("type","").removeprefix("domain.")
    # Samma regel som Kontrollera (ny_domanstatus): pending och not_started
    # sänker aldrig en verifierad domän, bara ett uttryckligt fel gör det.
    if ny_domanstatus(None,status) is None:return False
    if hasattr(storage,"pool"):
      async with storage.pool.acquire() as conn:
       # Regeln i själva uppdateringen: en samtidig Kontrollera hinner inte emellan.
       done=await conn.execute(
        "update ss_sending_domains set status=case when status = 'verified' and not ($1 = any($3::text[])) "
        "then status else $1 end,updated_at=now() where resend_domain_id=$2",
        status,domain_id,sorted(_GALLER_INTE))
      return not done.endswith(" 0")
    for cfg in getattr(storage,"_sending_domains",{}).values():
      if cfg.get("resend_domain_id")==domain_id: cfg["status"]=ny_domanstatus(cfg.get("status"),status);return True
    return False

def verify_webhook(raw: bytes, headers: dict[str,str]) -> bool:
    secret=get_settings().resend_webhook_secret.strip()
    if not secret:return False
    try:
      if abs(time.time()-int(headers["svix-timestamp"])) > 300: return False
      msg=f"{headers['svix-id']}.{headers['svix-timestamp']}.".encode()+raw
      key=base64.b64decode(secret.removeprefix("whsec_"))
      expected=base64.b64encode(hmac.new(key,msg,hashlib.sha256).digest()).decode()
      return any(hmac.compare_digest(expected,x.split(",",1)[-1]) for x in headers['svix-signature'].split())
    # ValueError: en tidsstämpel som inte är ett tal, en hemlighet som inte är
    # base64 (binascii.Error) eller en signatur utanför ASCII. Avvisas som en
    # felaktig signatur (401), aldrig som ett 500 (verifieringen 2026-12-03).
    except (KeyError, ValueError, TypeError):return False


#: Resends händelser för ett skickat mejl som leveransstoppet räknar
#: (send_guard regel 5e, Sebbe 2026-10-24).
_LEVERANSHANDELSER = {"email.bounced": "studs", "email.complained": "klagomal"}


def _taggar(data: dict) -> dict[str, str]:
    """Resend skickar taggarna som objekt; listformen (som i sändanropet)
    tas också emot."""
    tags = data.get("tags") or {}
    if isinstance(tags, list):
        return {str(t.get("name")): str(t.get("value")) for t in tags if isinstance(t, dict)}
    return {str(k): str(v) for k, v in tags.items()} if isinstance(tags, dict) else {}


async def apply_email_event(storage, payload: dict) -> bool:
    """Studs eller klagomål på ett leadsutskick: utfallet på meddelandet och
    adressen i tenantens suppressions, så att den aldrig kontaktas igen.

    Taggarna (tenant, meddelande) sätts av scheduler._process_due_item; utan
    dem är händelsen inte ett leadsutskick och ignoreras. En tillfällig studs
    (full brevlåda) räknas inte: adressen finns, och nästa mejl kan gå fram."""
    import uuid
    from datetime import datetime, timezone

    utfall = _LEVERANSHANDELSER.get(str(payload.get("type") or ""))
    data = payload.get("data") or {}
    if not utfall:
        return False
    if utfall == "studs" and str((data.get("bounce") or {}).get("type") or "").lower() == "transient":
        return False
    taggar = _taggar(data)
    tenant_id, meddelande = taggar.get("tenant", ""), taggar.get("meddelande", "")
    try:
        uuid.UUID(meddelande)
    except ValueError:
        return False
    if not tenant_id:
        return False
    try:
        rad = await storage.markera_leverans(
            tenant_id, meddelande, utfall=utfall, at=datetime.now(timezone.utc)
        )
    except Exception as fel:  # noqa: BLE001 — en främmande tagg (ogiltigt tenant-id) ska inte ge 500 och omförsök
        # Utom en saknad kolumn (migration 113 inte körd): då ska Resend få ett
        # fel och skicka händelsen igen, annars går studsen förlorad.
        if getattr(fel, "sqlstate", None) == "42703":
            raise
        return False
    if not rad:
        return False
    mottagare = data.get("to") or []
    for adress in [mottagare] if isinstance(mottagare, str) else mottagare:
        if adress and "@" in str(adress):
            await storage.add_suppression(tenant_id, email=str(adress), reason=utfall)
    return True
