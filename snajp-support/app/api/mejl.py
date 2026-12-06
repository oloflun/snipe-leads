"""Inställningar › Mejl och rutan Välj hur ni skickar (planen 2026-12-04, P2
och tillägg A, docs/plan-buddy/p2.md steg 7).

* `GET /api/mejl`: valet, hur mejlen går i dag, kundens avsändare och de tre
  sätten med läge och skäl (app/leads/avsandare.py:oversikt).
* `PUT /api/mejl/val`: kunden väljer hur den skickar. Utan valet stoppas varje
  godkännande och köläggning (kravet `mejlval` i beredskapen).
* `PUT /api/mejl/avsandare/{id}`: namn, svarsläge, adressen dit svaren går och
  vilken adress som är standard.

Domänens DNS-poster och kontrollen ligger kvar i `/api/sending-domain`
(sending_domains_api.py), och inkorgarna i inkorgsvägarna: sidan läser dem
därifrån.

Kundens nyckel (`require_tenant`) för läsningen. Skrivningarna kräver
handlingen `mejl`, ägare eller admin, i backenden (`deps.require_mejlratt`), inte bara i Next-proxyn
(app/api/snajp-support/mejl/[[...path]]/route.ts): demonyckeln, en
demoarbetsyta och ett kundbesök (`is_test`, som proxyn lägger på) skriver
aldrig. Ett kundbesök hade varit plattformsadminens val i kundens utskick.
"""

from __future__ import annotations

import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from ..leads import avsandare as avsandarval
from .deps import require_mejlratt, require_tenant

router = APIRouter()

#: Felkoderna i `detail.code`, med text på båda språken (webben läser `code`,
#: `meddelande` och `message`). Samma form som api/beredskap.py.
_FEL: dict[str, tuple[int, str, str]] = {
    "kundbesok": (
        403,
        "Under ett kundbesök ändras inte kundens mejlinställningar.",
        "The customer's email settings are not changed during a customer visit.",
    ),
    "vidare_till": (
        422,
        "Ange en mejladress dit svaren ska gå, till exempel namn@bolaget.se.",
        "Enter an email address for the replies, for example name@company.com.",
    ),
    "vidare_reserverad": (
        422,
        "Adressen ligger på en domän som Snajp skickar från och kan inte ta emot svaren. "
        "Ange en adress på er egen domän eller hos er mejlleverantör.",
        "The address is on a domain Snajp sends from and cannot receive the replies. "
        "Enter an address on your own domain or at your email provider.",
    ),
    "snajp_adress_saknas": (
        409,
        "Snajp-adressen går inte att välja än. Välj egen domän eller koppla inkorgen.",
        "The Snajp address cannot be chosen yet. Choose your own domain or connect your inbox.",
    ),
    "standard_slag": (
        409,
        "Adressen hör till ett annat sätt att skicka. Byt sätt för att göra den till standard.",
        "The address belongs to another way of sending. Change the way to make it the default.",
    ),
    "finns_inte": (
        404,
        "Avsändaren finns inte.",
        "The sender does not exist.",
    ),
    "namn": (
        422,
        "Namnet får vara högst 120 tecken.",
        "The name can be at most 120 characters.",
    ),
}


def _fel(kod: str) -> HTTPException:
    status, sv, en = _FEL[kod]
    return HTTPException(
        status_code=status,
        detail={"kod": kod, "code": kod, "message": en, "message_en": en, "meddelande": sv},
    )


class MejlvalRequest(BaseModel):
    """Kundens val. `vidare_till` är adressen dit svaren går när kunden inte
    har en kopplad inkorg. `is_test` lägger proxyn på under ett kundbesök."""

    model_config = ConfigDict(extra="forbid")

    mejlval: Literal["egen_doman", "inkorg", "snajp_adress"]
    vidare_till: str | None = Field(default=None, max_length=320)
    is_test: bool = False


class AvsandareRequest(BaseModel):
    """Bara de fält som skickas ändras. Tom `vidare_till` tar bort adressen."""

    model_config = ConfigDict(extra="forbid")

    namn: str | None = Field(default=None, max_length=200)
    svarslage: Literal["via_snajp", "direkt"] | None = None
    vidare_till: str | None = Field(default=None, max_length=320)
    standard: Literal[True] | None = None
    is_test: bool = False


#: En mejladress som lagringen och sändarna tar: lokaldelen utan blanktecken,
#: styrtecken och <>, och en domän av etiketter utan tom del, utan punkt sist
#: och utan bindestreck i kanten. Bokstäver utanför a–z (åkeri.se) godtas i
#: domänen. Förut släpptes NUL, punkt sist och tom domändel igenom till
#: lagringen, som svarade med ett ValueError och kunden fick 500 (granskningen
#: av P2 2026-12-05, fynd 10).
_ETIKETT = r"[^\W_](?:[\w-]*[^\W_])?"
_ADRESS = re.compile(rf"[a-z0-9.!#$%&'*+/=?^_`{{|}}~-]+@{_ETIKETT}(?:\.{_ETIKETT})+")


def _svarsadress(varde: str) -> str:
    """En mejladress dit svar kan gå, eller felet `vidare_till`. Aldrig en
    adress på Snajps egna domäner (`vidare_reserverad`): avsändar- och
    svarsdomänen hade gett en ring, och plattformens adress hade skickat
    kopiorna av prospektens svar till Snajps egen brevlåda (andra
    rättningsrundan av P2 2026-12-06)."""
    text = str(varde or "").strip().lower()
    if len(text) > 320 or not _ADRESS.fullmatch(text) or "_" in text.rsplit("@", 1)[-1]:
        raise _fel("vidare_till")
    adress = avsandarval._adress_eller_inget(text)
    if not adress:
        raise _fel("vidare_till")
    if avsandarval.ar_reserverad(adress):
        raise _fel("vidare_reserverad")
    return adress


@router.get("/api/mejl")
async def hamta(request: Request, tenant: dict = Depends(require_tenant)) -> dict:
    return await avsandarval.oversikt(request.app.state.storage, tenant["tenant_id"])


@router.put("/api/mejl/val")
async def valj(
    request: Request,
    payload: MejlvalRequest,
    is_test: bool = Query(default=False),
    tenant: dict = Depends(require_mejlratt),
) -> dict:
    """Sparar valet. Tills egen domän eller inkorg är klar går mejlen från
    kundens Snajp-adress (tillägg A punkt 4). Den har ingen brevlåda, så utan
    kopplad inkorg krävs adressen dit svaren ska gå, vilket val det än är."""
    if is_test or payload.is_test:
        raise _fel("kundbesok")
    storage = request.app.state.storage
    tid = tenant["tenant_id"]
    kund = await storage.get_tenant(tid) or {}
    snajp = await avsandarval.sakra_snajp_adress(storage, tid, tenant=kund)
    if payload.mejlval == "snajp_adress" and snajp is None:
        raise _fel("snajp_adress_saknas")
    vidare = _svarsadress(payload.vidare_till) if (payload.vidare_till or "").strip() else None
    if snajp is not None:
        inkorgar = await avsandarval.aktiva_inkorgar(storage, tid)
        if not inkorgar and not (vidare or snajp.get("vidare_till")):
            raise _fel("vidare_till")
        if vidare:
            try:
                await storage.andra_avsandare(tid, snajp["id"], {"vidare_till": vidare})
            except ValueError:
                # Lagringens nej blir felkoden, aldrig 500.
                raise _fel("vidare_till") from None
    await storage.satt_mejlval(tid, payload.mejlval)
    await storage.log_platform_event(
        level="info", source="mejlval", message=f"Kunden valde hur den skickar: {payload.mejlval}.", tenant_id=tid,
    )
    return await avsandarval.oversikt(storage, tid)


@router.put("/api/mejl/avsandare/{avsandare_id}")
async def andra_avsandare(
    request: Request,
    avsandare_id: str,
    payload: AvsandareRequest,
    is_test: bool = Query(default=False),
    tenant: dict = Depends(require_mejlratt),
) -> dict:
    if is_test or payload.is_test:
        raise _fel("kundbesok")
    storage = request.app.state.storage
    tid = tenant["tenant_id"]
    rader = await storage.list_avsandare(tid)
    rad = next((r for r in rader if str(r["id"]) == avsandare_id), None)
    if rad is None:
        raise _fel("finns_inte")

    falt: dict = {}
    if payload.namn is not None:
        namn = " ".join(payload.namn.split())
        if len(namn) > 120:
            raise _fel("namn")
        falt["namn"] = namn
    if payload.svarslage is not None:
        falt["svarslage"] = payload.svarslage
    if payload.vidare_till is not None:
        falt["vidare_till"] = _svarsadress(payload.vidare_till) if payload.vidare_till.strip() else None
        # Snajp-adressens enda svarsväg går inte att ta bort: svaren hade
        # försvunnit och utskicken stoppats.
        if (
            falt["vidare_till"] is None
            and rad["slag"] == "snajp"
            and not await avsandarval.aktiva_inkorgar(storage, tid)
        ):
            raise _fel("vidare_till")
    if payload.standard:
        kund = await storage.get_tenant(tid) or {}
        if avsandarval._SLAG_FOR_VAL.get(str(kund.get("mejlval") or "")) != rad["slag"]:
            raise _fel("standard_slag")

    if falt:
        try:
            await storage.andra_avsandare(tid, rad["id"], falt)
        except ValueError:
            raise _fel("vidare_till" if "vidare_till" in falt else "namn") from None
    if payload.standard:
        await storage.satt_standardavsandare(tid, rad["id"])
    if falt or payload.standard:
        await storage.log_platform_event(
            level="info", source="mejlval",
            message=f"Kunden ändrade en avsändare: {', '.join(sorted([*falt, *(['standard'] if payload.standard else [])]))}.",
            tenant_id=tid,
        )
    return await avsandarval.oversikt(storage, tid)
