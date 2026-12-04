"""Redo att skicka (planen 2026-12-04, P1, docs/plan-buddy/p1.md).

* `GET /api/leads/beredskap`: vad som saknas innan kundens leadsmejl kan gå ut
  (app/leads/beredskap.py). Kom igång, Godkänn-knappen och felraden läser den.
* `GET`/`PUT /api/kunduppgifter`: kundens egna uppgifter i utskicken
  (företagsnamn, org.nr, företagsadress, policylänk), Inställningar › Företaget.

Kundens nyckel (`require_tenant`). Läsrollen stoppas i Next-proxyn; ett
kundbesök (`is_test`, som proxyn lägger på) får läsa men aldrig skriva: det
hade varit plattformsadminens egna ord i kundens utskick.
"""

from __future__ import annotations

from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from .. import testlage
from ..leads import orgnr as orgnr_mod
from ..leads.beredskap import utskicksberedskap
from .deps import require_tenant
from .schemas import KunduppgifterRequest

router = APIRouter()

#: Felkoderna i `detail.code`, med text på båda språken (irisAnrop läser
#: `code`, `meddelande` och `message`).
_FEL: dict[str, tuple[int, str, str]] = {
    "kundbesok": (
        403,
        "Under ett kundbesök ändras inte kundens uppgifter.",
        "The customer's details are not changed during a customer visit.",
    ),
    "foretagsnamn": (
        422,
        "Fyll i företagsnamnet. Mottagaren ska se vem som skriver.",
        "Enter the company name. The recipient must see who is writing.",
    ),
    "orgnr": (
        422,
        "Organisationsnumret ska ha tio siffror, till exempel 556677-8899.",
        "The organisation number has ten digits, for example 556677-8899.",
    ),
    "policy_url": (
        422,
        "Policylänken ska vara en webbadress, till exempel https://bolaget.se/integritetspolicy.",
        "The policy link must be a web address, for example https://company.com/privacy.",
    ),
}


def _fel(kod: str) -> HTTPException:
    status, sv, en = _FEL[kod]
    return HTTPException(
        status_code=status,
        detail={"kod": kod, "code": kod, "message": en, "message_en": en, "meddelande": sv},
    )


def policy_url_ur(text: str) -> str:
    """En webbadress med schema och en värd med punkt, eller ValueError.
    Utan schema läggs https:// till: kunden klistrar ofta in "bolaget.se/policy"."""
    rå = text.strip()
    if not rå:
        return ""
    if not rå.lower().startswith(("http://", "https://")):
        rå = "https://" + rå
    delar = urlsplit(rå)
    vard = delar.hostname or ""
    if delar.scheme not in ("http", "https") or "." not in vard or " " in rå:
        raise ValueError(rå)
    return rå


@router.get("/api/leads/beredskap")
async def beredskap(
    request: Request,
    mottagare: str | None = Query(default=None, max_length=320),
    tenant: dict = Depends(require_tenant),
) -> dict:
    """Kraven för kundens utskick. Med `mottagare` säger varje krav i `galler`
    om det stoppar just den adressen."""
    adress = (mottagare or "").strip() or None
    return await utskicksberedskap(
        request.app.state.storage,
        tenant["tenant_id"],
        slug=testlage.slug_ur(tenant),
        mottagare=adress,
    )


@router.get("/api/kunduppgifter")
async def hamta_kunduppgifter(request: Request, tenant: dict = Depends(require_tenant)) -> dict:
    rad = await request.app.state.storage.get_tenant(tenant["tenant_id"]) or {}
    return {
        "foretagsnamn": rad.get("name") or "",
        "orgnr": rad.get("orgnr"),
        "foretagsadress": rad.get("postal_address"),
        "policy_url": rad.get("policy_url"),
    }


@router.put("/api/kunduppgifter")
async def spara_kunduppgifter(
    request: Request,
    payload: KunduppgifterRequest,
    is_test: bool = Query(default=False),
    tenant: dict = Depends(require_tenant),
) -> dict:
    """Sparar de fält som skickats med. None rör inte, tom sträng nollställer
    (utom namnet). Svarar med alla fyra fälten och vilka som sparades."""
    if is_test or payload.is_test:
        raise _fel("kundbesok")
    falt = payload.model_dump(exclude={"is_test"})

    if falt["foretagsnamn"] is not None and not falt["foretagsnamn"].strip():
        raise _fel("foretagsnamn")
    if falt["orgnr"] is not None and falt["orgnr"].strip():
        try:
            falt["orgnr"] = orgnr_mod.formatera(orgnr_mod.validera_format(falt["orgnr"]))
        except (orgnr_mod.OgiltigtOrgnrError, ValueError):
            raise _fel("orgnr") from None
    if falt["policy_url"] is not None:
        try:
            falt["policy_url"] = policy_url_ur(falt["policy_url"])
        except ValueError:
            raise _fel("policy_url") from None

    sparat = sorted(namn for namn, varde in falt.items() if varde is not None)
    storage = request.app.state.storage
    tid = tenant["tenant_id"]
    if not sparat:
        return {**await hamta_kunduppgifter(request, tenant), "sparat": []}
    try:
        svar = await storage.spara_kunduppgifter(tid, **falt)
    except ValueError:
        raise _fel("foretagsnamn") from None
    await storage.log_platform_event(
        level="info",
        source="kunduppgifter",
        message=f"Kunden ändrade sina uppgifter i utskicken: {', '.join(sparat)}.",
        tenant_id=tid,
    )
    return {**svar, "sparat": sparat}
