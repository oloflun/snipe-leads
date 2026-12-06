"""Gör till lead (P8, planen 2026-12-04; regel 24).

`POST /api/leads/prospects/{prospect_id}/gor-till-lead`: ett ringbolag vars
adress efterkontrollen (eller registret) gett blir ett Iris-lead, men bara på
kundens klick. En adress som hittas efter körningen lägger aldrig till något
av sig själv; klicket är beställningen.

Kraven är ett Iris-prospekts (efterkontroll.lead_hinder): en adress som duger
som mottagare (regel 13) och en webbplats när kunden kräver det (regel 22).
Prospektet byter `origin` från ring till iris och får research och utkast i
samma jobbkö som Processa om, efter budgetgrinden. Utkastet granskas av en
människa som alla utkast; vägen skickar ingenting och hör därför inte till
utskicksvägarna (INV-SEC-015).

Nekas under ett kundbesök (`is_test`, som proxyn lägger på varje skrivning då):
klicket ändrar kundens riktiga leads och startar betald research.
"""

from __future__ import annotations

import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel

from .deps import kraev_uuid, require_tenant

logger = logging.getLogger("snajp-support.api.efterkontroll")

router = APIRouter()

_FEL: dict[str, tuple[int, str, str]] = {
    "finns_inte": (404, "Bolaget finns inte.", "The company does not exist."),
    "inte_ringbolag": (409, "Bolaget står inte på ringlistan.", "The company is not on the call list."),
    "avslutat": (409, "Bolaget är redan avslutat.", "The company is already closed."),
    "saknar_mejl": (422, "Bolaget saknar en mejladress.", "The company has no email address."),
    "ogiltig_adress": (
        422, "Adressen går inte att skicka till (HR, ekonomi eller en robotadress).",
        "The address cannot be emailed (HR, finance or a robot address).",
    ),
    "saknar_webbplats": (
        422, "Bolaget saknar webbplats, och den krävs i era inställningar.",
        "The company has no website, and your settings require one.",
    ),
    "kundbesok": (
        403, "Under ett kundbesök görs inga leads: klicket hade ändrat kundens riktiga leads.",
        "No leads are created during a customer visit: the click would change the customer's real leads.",
    ),
}


def _fel(kod: str) -> HTTPException:
    status, sv, en = _FEL[kod]
    return HTTPException(status_code=status, detail={"code": kod, "message": en, "meddelande": sv})


class GorTillLeadRequest(BaseModel):
    model_config = {"extra": "forbid"}

    #: Utkastets struktur (A/B, app/leads/utkaststruktur.py). Utelämnad: produktens
    #: upplägg och kundens val avgör, som för varje automatiskt utkast (P6, granskningen S1).
    struktur: Literal["a", "b"] | None = None
    is_test: bool = False


@router.post("/api/leads/prospects/{prospect_id}/gor-till-lead", status_code=202)
async def gor_till_lead(
    prospect_id: str,
    request: Request,
    response: Response,
    payload: GorTillLeadRequest | None = None,
    is_test: bool = Query(default=False),
    tenant: dict = Depends(require_tenant),
) -> dict:
    from ..leads import efterkontroll
    from . import leads as leads_api

    payload = payload or GorTillLeadRequest()
    if is_test or payload.is_test:
        raise _fel("kundbesok")
    kraev_uuid(prospect_id, "Bolaget")
    storage = request.app.state.storage
    tenant_id = tenant["tenant_id"]
    prospekt = await storage.get_prospect(tenant_id, prospect_id)
    if not prospekt:
        raise _fel("finns_inte")
    if prospekt.get("origin") == "iris":
        # Ett andra klick: redan ett lead, inget nytt köas.
        return await _redan_lead(request, response, tenant, prospekt)
    installningar = await storage.get_agent_settings(tenant_id, agent_type="leads")
    hinder = efterkontroll.lead_hinder(
        prospekt, webbplats_kravs=(installningar or {}).get("webbplats_kravs") is not False
    )
    if hinder:
        raise _fel(hinder)
    # Samma grindar som Processa om, före varje skrivning: ingen modell (503)
    # eller slut budget (429) ändrar ingenting.
    leads_api._require_live_llm()
    await leads_api._kraev_leads_budget(storage, tenant_id)

    # Villkorat byte i en sats: av två samtidiga klick byter bara det ena,
    # och bara det köar research (granskningen 2026-12-05, fall F).
    andrat = await storage.byt_prospekt_ursprung(tenant_id, prospect_id, fran="ring", till="iris")
    if andrat is None:
        nu = await storage.get_prospect(tenant_id, prospect_id)
        if nu and nu.get("origin") == "iris":
            return await _redan_lead(request, response, tenant, nu)
        raise _fel("finns_inte" if not nu else "inte_ringbolag")
    try:
        jobs = await _registrera_och_koa(request, tenant, prospekt, andrat, payload.struktur)
    except Exception:
        # Ett Iris-prospekt utan research får inte bli kvar: bytet backas, och
        # kunden kan klicka igen.
        await storage.byt_prospekt_ursprung(tenant_id, prospect_id, fran="iris", till="ring")
        logger.exception("Gör till lead föll för %s; bolaget står kvar på ringlistan.", prospect_id)
        raise
    logger.info("Ringbolaget %s blev ett lead på kundens klick (%s).", prospect_id, tenant_id)
    return {
        "andrad": True,
        "prospect": await leads_api._utan_dold_bedomning(request, tenant, andrat),
        "jobs": jobs,
        "fase": "research",
    }


async def _redan_lead(request: Request, response: Response, tenant: dict, prospekt: dict) -> dict:
    from . import leads as leads_api

    response.status_code = 200
    return {
        "andrad": False,
        "prospect": await leads_api._utan_dold_bedomning(request, tenant, prospekt),
        "jobs": [],
        "fase": "research",
    }


async def _registrera_och_koa(
    request: Request, tenant: dict, prospekt: dict, andrat: dict, struktur: str | None
) -> list[dict]:
    from . import leads as leads_api

    storage = request.app.state.storage
    tenant_id = tenant["tenant_id"]
    prospect_id = str(andrat["id"])
    if prospekt.get("website") and prospekt["website"] not in await storage.list_prospect_source_urls(
        tenant_id, prospect_id
    ):
        # Researchen läser bolagets registrerade källor; en sajt som
        # efterkontrollen hittat efter körningen var inte registrerad.
        try:
            await storage.create_prospect_source(
                tenant_id,
                prospect_id=prospect_id,
                source_url=prospekt["website"],
                source_type="company_website",
                lawful_basis=leads_api.LAGLIG_GRUND_EGEN_WEBB,
            )
        except Exception:  # noqa: BLE001 — redan registrerad, eller en grind; researchen avgör
            logger.info("Webbplatsen var redan registrerad för %s", prospect_id)
    return await leads_api._lagg_prospektjobb(
        request.app.state,
        tenant,
        [andrat],
        scope="research_and_draft",
        overrides=None,
        is_test=False,
        limit=1,
        struktur=struktur,
    )
