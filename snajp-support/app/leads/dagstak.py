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

## Autopilotens uppföljningar räknas (Antons beslut 2026-11-30)

Antons ord: "Det ska gå att generera uppföljningar själv, och då görs de inte
automatiskt av autopiloten. Men autopiloten måste kunna följa upp själv, och då
dras uppföljningarna av kvoten."

En uppföljning som svepet skriver (follow_up_generator.generate_due_follow_ups)
bokas därför som EN mot dagens tak, i samma liggare och under samma lås som
körningarna (`boka_uppfoljning`, scope 'uppfoljning'). Ryms den inte skrivs den
inte nu: tråden står kvar som förfallen och prövas i nästa svep, tidigast
nästa dag. En uppföljning som kunden själv skapar (Skapa uppföljning, Skapa om
utkast) bokas aldrig, och den tråden lämnar autopiloten sedan i fred
(`markera_manuell`).

Är kundens autopilot på gäller dessutom dagsmålet: dagens autopilotkörning och
uppföljningarna får tillsammans inte gå över `automation.autopilot.
leads_per_dag`. Uppföljningarna går först, och resten blir nya leads
(app/leads/autopilot.py).

## Potten (Antons specifikation 2026-11-30, av som standard)

Antons ord: "alla leads som inte används av autopiloten samlas i en pott som
kunden själv kan använda till skräddarsydda körningar eller körningar mot egna
listor. Potten nollställs varje vecka."

Med miljöns lås `LEADS_POTT=1` räknas taket per vecka i stället för per dag:
varje dag från måndag till och med i dag lägger dagstaket (50) i potten, och
allt som bokats sedan måndag 00:00 svensk tid dras av. Det som inte användes i
går finns alltså kvar i dag, och på måndag börjar potten om. Autopilotens antal
per dag är som förut högst 50, så det är kundens egna körningar som kan ta det
sparade. Samma liggare, samma lås och samma bokning som dagstaket; bara
gränsen och fönstret byts (`ram`).

Låset är av som standard, eftersom potten låter en kund beställa mer än 50 på
en dag (högst sju dagars tak på en söndag). Utan låset är allt som förut.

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
import os
from datetime import datetime, time, timedelta, timezone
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


def pott_pa() -> bool:
    """Miljöns lås för potten (se modulens docstring). Av som standard."""
    return os.environ.get("LEADS_POTT", "").strip() == "1"


def veckans_start(nu: datetime | None = None) -> datetime:
    """Måndag 00:00 svensk tid för veckan `nu` ligger i, i UTC."""
    lokal = (nu or datetime.now(timezone.utc)).astimezone(STOCKHOLM)
    mandag = lokal.date() - timedelta(days=lokal.weekday())
    return datetime.combine(mandag, time(0), tzinfo=STOCKHOLM).astimezone(timezone.utc)


def ram(tak: int, nu: datetime | None = None) -> tuple[int, datetime]:
    """Gränsen och tidpunkten den räknas från: dagens tak sedan midnatt, eller
    med potten på veckans tak hittills sedan måndag."""
    if not pott_pa():
        return tak, dagens_start(nu)
    lokal = (nu or datetime.now(timezone.utc)).astimezone(STOCKHOLM)
    return tak * (lokal.weekday() + 1), veckans_start(nu)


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
    grans, sedan = ram(tak, nu)
    forbrukat = await storage.summa_iris_bestallt(tenant_id, sedan=sedan)
    return max(0, grans - forbrukat)


#: Liggarens scope för en bokad uppföljning, och för markören på en tråd som
#: kunden följer upp själv.
UPPFOLJNING = "uppfoljning"
MANUELL = "uppfoljning_manuell"


def uppfoljnings_id(thread_id: str, sekvens: int) -> str:
    """Liggarens id för trådens uppföljning nummer `sekvens`: samma steg
    räknas en gång, hur många gånger svepet än prövar det."""
    return f"uppf:{thread_id}:{sekvens}"


async def boka_uppfoljning(
    storage: Any,
    tenant_id: str,
    *,
    thread_id: str,
    sekvens: int,
    prospect_id: str | None,
    dagsmal: int | None,
    nu: datetime | None = None,
) -> dict[str, Any]:
    """Reserverar en av autopilotens uppföljningar mot dagens tak och, när
    autopiloten är på (`dagsmal`), mot kundens antal per dag.
    {"bokad": bool, "skal": None | "dagstak" | "dagsmal"}."""
    tak = await tak_for(storage, tenant_id)
    grans, sedan = ram(tak, nu) if tak is not None else (None, dagens_start(nu))
    return await storage.boka_uppfoljning(
        tenant_id,
        job_id=uppfoljnings_id(thread_id, sekvens),
        prospect_id=prospect_id,
        tak=grans,
        dagsmal=dagsmal,
        sedan=sedan,
        # Dagsmålet är alltid dagens, också när taket räknas per vecka.
        dagsmal_sedan=dagens_start(nu),
    )


async def slapp_uppfoljning(storage: Any, tenant_id: str, *, thread_id: str, sekvens: int) -> None:
    """Uppföljningen blev aldrig ett utkast (stoppad av en grind, eller ett
    fel): reservationen släpps, så att den inte äter av dagens tak."""
    await storage.ledger_slapp(tenant_id, uppfoljnings_id(thread_id, sekvens))


async def markera_manuell(storage: Any, tenant_id: str, *, thread_id: str, prospect_id: str | None) -> None:
    """Kunden har själv skapat en uppföljning i tråden: autopiloten följer
    inte upp den mer."""
    await storage.ledger_reservera(
        tenant_id, job_id=f"uppf-manuell:{thread_id}", scope=MANUELL, prospect_id=prospect_id
    )


def feldetalj(*, tak: int, kvar: int, bestallt: int, pott: bool = False) -> dict[str, Any]:
    """422-svarets `detail`: stabil kod, svensk `message` (som resten av
    leads-API:t) och engelsk `message_en`, plus talen ytan behöver. Med potten
    på (`pott`) talar beskedet om veckans pott i stället för dagens tak."""
    if pott:
        if kvar > 0:
            sv = f"Det finns {kvar} leads kvar i veckans pott. Den fylls på med {tak} per dag och börjar om på måndag."
            en = f"There are {kvar} leads left in this week's pot. It is topped up with {tak} per day and starts over on Monday."
        else:
            sv = f"Veckans pott är slut. Den fylls på med {tak} leads i morgon och börjar om på måndag."
            en = f"This week's pot is empty. It is topped up with {tak} leads tomorrow and starts over on Monday."
        return {"message": sv, "message_en": en, "kod": KOD, "tak": tak, "kvar": kvar, "bestallt": bestallt, "pott": True}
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
    grans, sedan = ram(tak, nu) if tak is not None else (None, dagens_start(nu))
    utfall = await app_state.storage.boka_iris_korning(
        tenant_id, job_id=job_id, bestallt=bestallt, is_test=is_test, tak=grans, sedan=sedan
    )
    if utfall["bokad"] or tak is None or grans is None:  # bara en kund med tak kan avvisas
        return
    kvar = max(0, grans - int(utfall["forbrukat"]))
    detalj = feldetalj(tak=tak, kvar=kvar, bestallt=bestallt, pott=pott_pa())
    logger.info(
        "Dagstaket stoppade en körning för %s: %s beställda, %s redan i dag, tak %s.",
        tenant_id, bestallt, utfall["forbrukat"], tak,
    )
    await app_state.jobs.fail(job_id, detalj["message"])
    raise HTTPException(status_code=422, detail=detalj)
