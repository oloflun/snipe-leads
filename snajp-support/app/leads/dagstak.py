"""Dagstaket för Iris-leads (Antons beslut 2026-11-29).

Antons ord: "Cappa leads för kunder (ej Admin) till 50 per dag." Förtydligat:
taket gäller Iris-leads, det som räknas mot kundens beställning. Listor som
blir en biprodukt (ej kvalificerade, ringlistan) räknas inte, och listbyggen
(tillägget Leadslistor, liggarens scope 'lista') räknas inte.

## Vad som räknas

Per kund och svensk kalenderdag (Europe/Stockholm): summan av det beställda
antalet i kundens körningar med scope 'batch' som inte är testkörningar och
inte har misslyckats. Det beställda antalet skrivs i liggaren (`bestallt`,
migration 171) i samma steg som körningens köade rad, så att en körning som
står i kö, där motorns tillstånd (`korning`) ännu är null, räknas från första
stund. Räkningen och skrivningen sker under ett lås per kund (Postgres
advisory lock i lagringen), så att två klick i följd inte båda ryms.

Både kundens egna starter (POST /api/leads/runs/batch) och autopilotens
(app/leads/autopilot.py) går genom `boka`.

## En körning som skulle passera taket avvisas

Den sänks inte. Regel 23 i CLAUDE.md: en körning levererar aldrig under
beställt antal. Att sänka beställningen till det som återstår vore att leverera
under det kunden bad om; att göra det öppet kräver att ytan visar det nya
antalet, och dagens ytor (LeadsRunForm, KorIris) visar inget sådant besked på
ett lyckat svar. Ett avvisande med det som återstår låter kunden själv beställa
om, och ändrar aldrig en beställning bakom kundens rygg.

## Undantag ("ej Admin")

Backenden kan inte känna igen plattformsadmin i ett kundanrop (SEC-09). Därför:
  * testkörningar (`is_test`: adminens testkörningar och kundbesök, som proxyn
    märker) räknas inte och stoppas inte,
  * `LEADS_DAGSTAK_UNDANTAG`: kommaseparerade tenant-id eller slugs som aldrig
    stoppas (tom som standard),
  * `LEADS_DAGSTAK` (standard 50); 0 stänger av taket.
"""
from __future__ import annotations

import logging
from datetime import datetime, time, timezone
from typing import Any, Iterable

from fastapi import HTTPException

from ..config import get_settings
from .timing_gate import STOCKHOLM

logger = logging.getLogger("snajp-support.leads.dagstak")

#: Stabil felkod i 422-svaret. Ytan översätter koden (lib/leads/felkoder.ts).
KOD = "dagstak_natt"


def iris_antal(*, scope: str, limit: int, company_names: Iterable[str] | None = None) -> int:
    """Hur många Iris-leads en start beställer.

    Snabbsökningen (`sok`) researchar inget och skapar inga Iris-leads: 0.
    Egna bolagsnamn researchas upp till `limit` (api/leads.py:_samla_korningens_prospekt)."""
    if scope == "sok":
        return 0
    namn = [n for n in (company_names or []) if n and str(n).strip()]
    if namn:
        return min(len(namn), int(limit))
    return int(limit)


def dagens_start(nu: datetime | None = None) -> datetime:
    """Midnatt svensk tid för dagen `nu` ligger i, i UTC."""
    lokal = (nu or datetime.now(timezone.utc)).astimezone(STOCKHOLM)
    return datetime.combine(lokal.date(), time(0), tzinfo=STOCKHOLM).astimezone(timezone.utc)


def _undantag() -> set[str]:
    ratt = get_settings().leads_dagstak_undantag or ""
    return {d.strip().lower() for d in ratt.split(",") if d.strip()}


async def tak_for(storage: Any, tenant_id: str) -> int | None:
    """Kundens dagstak, eller None när kunden inte har något (undantagen,
    eller taket avstängt med LEADS_DAGSTAK=0)."""
    tak = int(get_settings().leads_dagstak or 0)
    if tak <= 0:
        return None
    undantag = _undantag()
    if not undantag:
        return tak
    if str(tenant_id).lower() in undantag:
        return None
    tenant = await storage.get_tenant(tenant_id)
    slug = str((tenant or {}).get("slug") or "").strip().lower()
    if slug and slug in undantag:
        return None
    return tak


async def kvar_idag(storage: Any, tenant_id: str, *, nu: datetime | None = None) -> int | None:
    """Hur många Iris-leads kunden kan beställa till i dag. None = inget tak."""
    tak = await tak_for(storage, tenant_id)
    if tak is None:
        return None
    forbrukat = await storage.summa_iris_bestallt(tenant_id, sedan=dagens_start(nu))
    return max(0, tak - forbrukat)


def feldetalj(*, tak: int, kvar: int, bestallt: int) -> dict[str, Any]:
    """422-svarets `detail`: stabil kod, svensk `message` (som resten av
    leads-API:t) och engelsk `message_en`, plus talen ytan behöver."""
    if kvar > 0:
        sv = (
            f"Dagens tak är {tak} leads, och {tak - kvar} är redan beställda i dag. "
            f"Du kan beställa högst {kvar} till i dag."
        )
        en = (
            f"Today's limit is {tak} leads, and {tak - kvar} have already been ordered today. "
            f"You can order at most {kvar} more today."
        )
    else:
        sv = f"Dagens tak på {tak} leads är nått. Du kan beställa fler i morgon."
        en = f"Today's limit of {tak} leads has been reached. You can order more tomorrow."
    return {"message": sv, "message_en": en, "kod": KOD, "tak": tak, "kvar": kvar, "bestallt": bestallt}


async def boka(
    app_state: Any,
    tenant_id: str,
    *,
    job_id: str,
    scope: str,
    limit: int,
    is_test: bool,
    company_names: Iterable[str] | None = None,
    nu: datetime | None = None,
) -> None:
    """Skriver körningens köade liggarrad med det beställda antalet, eller
    avvisar med 422 (`dagstak_natt`) när beställningen inte ryms i dag.

    Ersätter den köade `set_leads_job_status`-raden i starterna: raden och
    räkningen är ett steg, under kundens lås. Vid avvisning markeras det redan
    skapade jobbet som misslyckat och ingen liggarrad skrivs."""
    bestallt = iris_antal(scope=scope, limit=limit, company_names=company_names)
    tak = None if is_test or bestallt <= 0 else await tak_for(app_state.storage, tenant_id)
    utfall = await app_state.storage.boka_iris_korning(
        tenant_id, job_id=job_id, bestallt=bestallt, is_test=is_test, tak=tak, sedan=dagens_start(nu)
    )
    if utfall["bokad"] or tak is None:  # bara en kund med tak kan avvisas
        return
    kvar = max(0, tak - int(utfall["forbrukat"]))
    detalj = feldetalj(tak=tak, kvar=kvar, bestallt=bestallt)
    logger.info(
        "Dagstaket stoppade en körning för %s: %s beställda, %s redan i dag, tak %s.",
        tenant_id, bestallt, utfall["forbrukat"], tak,
    )
    await app_state.jobs.fail(job_id, detalj["message"])
    raise HTTPException(status_code=422, detail=detalj)
