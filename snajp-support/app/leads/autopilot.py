"""Iris autopilot: en schemalagd leadskörning per vardag och kund (Anton
2026-10-10, docs/BESLUT.md).

Före 2026-10-10 startade ingenting en körning av sig själv; varje körning var
ett klick. Autopiloten startar EN Iris-körning (research och utkast) per vardag
från klockan KORTIMME, med kundens `automation.autopilot.leads_per_dag` leads
(standard 10, tak 50). Allt därefter går som en vanlig körning: utkasten,
uppföljningssvepet och svarshanteringen finns redan.

Vad som SKICKAS styrs av kontots spärr (`autonomy`, leads/autonomy.py) och av
utskicksloopen (`SEND_QUEUE_POLL_SECONDS`). Är den av, vilket den är i båda
miljöerna 2026-10-10, väntar varje utkast på en människas ja oavsett spärr.

Två lås, båda måste vara på:
  * miljöns `LEADS_AUTOPILOT=1` (av som standard, så att development, som
    speglar produktionen, aldrig startar körningar åt riktiga kunder av sig
    själv),
  * kundens `automation.autopilot.pa`.

Körs varje minut från leads-städaren (jobs/stadare.py). Kastar aldrig."""
from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime, timezone
from typing import Any

from . import automation, dagstak
from .timing_gate import STOCKHOLM, is_blocked_day

logger = logging.getLogger("snajp-support.leads.autopilot")

#: Körningen startar tidigast så här dags (svensk tid), så att utkasten är
#: klara när sändfönstret öppnar 08:00.
KORTIMME = 6


def aktiv() -> bool:
    return os.environ.get("LEADS_AUTOPILOT", "").strip() == "1"


def ska_kora(regler: dict[str, Any], korningar: list[dict[str, Any]], nu: datetime) -> bool:
    """Ren funktion: ska kunden få dagens autopilotkörning nu?"""
    if not regler["autopilot"]["pa"]:
        return False
    lokal = nu.astimezone(STOCKHOLM)
    if is_blocked_day(lokal) or lokal.hour < KORTIMME:
        return False
    idag = lokal.date()
    for rad in korningar:
        k = rad.get("korning") or {}
        skapad = rad.get("created_at")
        if isinstance(skapad, str):
            try:
                skapad = datetime.fromisoformat(skapad)
            except ValueError:
                continue
        if k.get("autopilot") and isinstance(skapad, datetime) and skapad.astimezone(STOCKHOLM).date() == idag:
            return False
        # En vilande körning (korning.vila) står kvar i processing tills den
        # når målet, och väcks en gång per dygn: den ÄR kundens dagliga försök.
        # Autopiloten startar därför ingen ny bredvid den. Annars samlas en
        # vilande körning per dag på hög i en målgrupp som inte räcker, och var
        # och en kostar en väckning om dygnet (beslut 2026-11-25, BESLUT.md).
        if rad.get("status") in ("queued", "processing") and k.get("autopilot"):
            return False
    return True


async def svep(app_state: Any, *, nu: datetime | None = None) -> list[str]:
    """Startar dagens körning hos varje kund där autopiloten är på.
    Returnerar de startade körningarnas job_id."""
    if not aktiv():
        return []
    nu = nu or datetime.now(timezone.utc)
    storage = app_state.storage
    if await storage.spegel_info():
        # Bara main kör autopiloten; en spegel får körningarna via synken.
        return []
    startade: list[str] = []
    for tenant in await storage.list_tenants():
        tid = tenant["id"]
        try:
            regler = automation.normalisera(
                (await storage.get_agent_settings(tid, agent_type="leads")).get("automation")
            )
            if not ska_kora(regler, await storage.list_leads_korningar(tid, limit=20), nu):
                continue
            antal = regler["autopilot"]["leads_per_dag"]
            # Dagstaket (leads/dagstak.py, Anton 2026-11-29) räknar kundens egna
            # körningar och autopilotens tillsammans. Ryms inte dagens körning
            # startas den inte, och sänks aldrig (regel 23): ett nytt försök
            # varje minut, till midnatt eller tills en körning fallit.
            kvar = await dagstak.kvar_idag(storage, tid, nu=nu)
            if kvar is not None and antal > kvar:
                _logga_dagstak_en_gang(tid, nu, antal, kvar)
                continue
            startade.append(await _starta(app_state, tenant, antal, struktur=regler["struktur"], nu=nu))
        except Exception:  # noqa: BLE001 — en kund stoppar inte de andra
            logger.exception("Autopiloten kunde inte starta en körning för %s.", tid)
    return startade


#: (kund, svensk dag) som redan loggat att dagstaket stoppade autopiloten, så
#: att minutsvepet inte skriver samma rad hela dagen.
_DAGSTAK_LOGGAT: set[tuple[str, str]] = set()


def _logga_dagstak_en_gang(tid: str, nu: datetime, antal: int, kvar: int) -> None:
    dag = nu.astimezone(STOCKHOLM).date().isoformat()
    if (tid, dag) in _DAGSTAK_LOGGAT:
        return
    if len(_DAGSTAK_LOGGAT) > 10_000:
        _DAGSTAK_LOGGAT.clear()
    _DAGSTAK_LOGGAT.add((tid, dag))
    logger.info(
        "Dagstaket: autopilotens körning för %s (%s leads) startas inte i dag, %s kvar under taket.",
        tid, antal, kvar,
    )


async def _starta(
    app_state: Any, tenant: dict[str, Any], antal: int, *, struktur: str = "a", nu: datetime | None = None
) -> str:
    """Samma väg som POST /api/leads/runs/batch, märkt `autopilot`."""
    from ..api.leads import _run_batch
    from .budget import kontrollera_leads_budget

    tid = tenant["id"]
    await kontrollera_leads_budget(app_state.storage, tid)
    job_id = await app_state.jobs.create(tenant_id=tid, status="queued")
    # Köad liggarrad med det beställda antalet, under dagstaket (samma som
    # kundens start). Avvisas den (422) fångar svep() felet.
    await dagstak.boka(app_state, tid, job_id=job_id, scope="research_and_draft", limit=antal, is_test=False, nu=nu)
    post = {
        "kind": "batch", "job_id": job_id, "tenant_id": tid, "tenant_name": tenant.get("name") or "",
        "scope": "research_and_draft", "overrides": None, "is_test": False, "limit": antal,
        "company_names": [], "autopilot": True,
        # Kundens val för automatiska körningar (automation.struktur, A/B).
        "struktur": struktur,
    }
    strom = getattr(app_state, "leadsstrom", None)
    if strom is not None:
        await strom.enqueue(post)
    else:
        asyncio.create_task(_run_batch(app_state, post))
    logger.info("Autopiloten startade körning %s för %s (%s leads).", job_id, tid, antal)
    return job_id
