"""Frågan om autopiloten efter de tre första godkända utkasten (Antons
specifikation 2026-11-30, handoffen § 4.2).

`GET  /api/leads/autopilot/forslag` ger dialogen allt den visar: om frågan ska
ställas nu, kundens nivå och antal, dagens tak, hur stor andel av antalet som
gått till uppföljningar, potten när den är påslagen, och påminnelsens läge.

`POST /api/leads/autopilot/forslag` tar kundens svar:

  * `spara`   nivån och antalet per dag sparas, och autopiloten slås på
  * `senare`  "Påminn mig senare": om 1 dag, sedan 2 dagar, sedan varje vecka
  * `av`      stänger av påminnelsen (den lite gömda inställningen)
  * `pa`      slår på den igen

Reglerna är leads/autopilotforslag.py. Autopiloten själv är leads/autopilot.py;
den startar bara körningar när miljöns lås (`LEADS_AUTOPILOT`) också är på, och
svaret säger det (`autopilot.aktiv`), så att dialogen aldrig lovar en körning
som inte kommer.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from ..leads import automation, autopilot, autopilotforslag, dagstak
from ..leads.autonomy import normalize as normalize_autonomy
from .deps import require_tenant

router = APIRouter()


class ForslagRequest(BaseModel):
    model_config = {"extra": "forbid"}

    val: Literal["spara", "senare", "av", "pa"]
    #: Bara med `spara`. `auto_send` går inte att välja här (kräver sin egen grind).
    niva: Literal["draft", "first_contact", "meeting"] | None = None
    leads_per_dag: int | None = Field(default=None, ge=1, le=automation.MAX_LEADS_PER_DAG)


async def _lage(storage: Any, tenant_id: str, *, nu: datetime) -> dict[str, Any]:
    settings = await storage.get_agent_settings(tenant_id, agent_type="leads")
    regler = automation.normalisera(settings.get("automation"))
    niva = normalize_autonomy(settings.get("autonomy"))
    tillstand = autopilotforslag.normalisera(settings.get(autopilotforslag.NYCKEL))
    godkanda = await storage.antal_godkanda_utkast(tenant_id)
    tak = await dagstak.tak_for(storage, tenant_id)
    period = await storage.autopilot_period(tenant_id, sedan=nu - timedelta(days=autopilotforslag.ANDELSDAGAR))
    return {
        "visa": autopilotforslag.ska_visas(tillstand, godkanda=godkanda, autonomy=niva, nu=nu),
        "godkanda": godkanda,
        "grans": autopilotforslag.GRANS,
        "niva": niva,
        "nivaer": list(autopilotforslag.NIVAER),
        "autopilot": {
            "pa": bool(regler["autopilot"]["pa"]),
            "leads_per_dag": regler["autopilot"]["leads_per_dag"],
            "max": automation.MAX_LEADS_PER_DAG,
            # Miljöns lås: utan det startar ingen körning, vad kunden än väljer.
            "aktiv": autopilot.aktiv(),
            "starttimme": autopilot.KORTIMME,
        },
        # Dagens tak för kunden. None = inget tak (undantagen, eller taket av).
        "dagstak": tak,
        "uppfoljningar": {
            # Andelen av autopilotens antal som gått till uppföljningar de senaste
            # dagarna, uppmätt. None = för litet underlag för ett tal.
            "andel": autopilotforslag.uppfoljningsandel(period),
            "dagar": autopilotforslag.ANDELSDAGAR,
        },
        # Potten finns bara när miljöns lås är på (leads/dagstak.py).
        "pott": (
            {"kvar": await dagstak.kvar_idag(storage, tenant_id, nu=nu), "per_dag": tak}
            if dagstak.pott_pa() and tak is not None
            else None
        ),
        "paminnelse": {"av": tillstand["av"], "nasta": tillstand["nasta"], "senare": tillstand["senare"]},
    }


@router.get("/api/leads/autopilot/forslag")
async def hamta(request: Request, tenant: dict = Depends(require_tenant)) -> dict:
    return await _lage(request.app.state.storage, tenant["tenant_id"], nu=datetime.now(timezone.utc))


@router.post("/api/leads/autopilot/forslag")
async def svara(request: Request, payload: ForslagRequest, tenant: dict = Depends(require_tenant)) -> dict:
    storage = request.app.state.storage
    tenant_id = tenant["tenant_id"]
    nu = datetime.now(timezone.utc)
    current = await storage.get_agent_settings(tenant_id, agent_type="leads")
    # Slår ihop i stället för att ersätta, som PUT /api/leads/config: bara de
    # nycklar svaret rör skrivs.
    merged = dict(current)
    tillstand = autopilotforslag.normalisera(current.get(autopilotforslag.NYCKEL))

    if payload.val == "spara":
        if payload.niva is None or payload.leads_per_dag is None:
            raise HTTPException(status_code=422, detail="Välj hur långt Iris får gå och hur många leads per dag.")
        regler = automation.normalisera(current.get("automation"))
        regler["autopilot"].update({"pa": True, "leads_per_dag": payload.leads_per_dag})
        merged["automation"] = automation.normalisera(regler)
        merged["autonomy"] = normalize_autonomy(payload.niva)
        tillstand = autopilotforslag.efter_svar(tillstand, autonomy=payload.niva, nu=nu)
    elif payload.val == "senare":
        tillstand = autopilotforslag.efter_senare(tillstand, nu)
    elif payload.val == "av":
        tillstand = {**tillstand, "av": True}
    else:
        tillstand = {**tillstand, "av": False}

    merged[autopilotforslag.NYCKEL] = tillstand
    await storage.set_agent_settings(tenant_id, agent_type="leads", settings=merged)
    return await _lage(storage, tenant_id, nu=nu)
