"""Senast hos kunderna (planen 2026-12-04, del I steg 5).

Översiktens panel Senast ändrade visade bara när bolagens poster ändrats. Det
som händer hos kunderna, ett svar till Iris, ett bokat möte, ett supportärende,
ändrar sällan själva posten. Den här modulen tar fram det senaste som hänt hos
varje bolag ur samma källa som bolagets tidslinje (`tidslinje.for_bolag`), så
att panelen säger vad som hänt och när, med samma ord som historiken.

Kandidaterna är begränsade, så att översikten inte läser hela registret:

- de senast ändrade bolagen (`URVAL_ANDRADE`);
- bolagen bakom de trådar hos Iris där något senast gått ut eller kommit in
  (`URVAL_TRADAR`), knutna genom bolagets `prospect_id` (del I steg 1).

Inget lagras. Webbplatsbedömningen följer aldrig med: tidslinjen läser
prospektet med en uttrycklig kolumnlista (`tidslinje.PROSPEKTFALT`).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from . import lagring, tidslinje

URVAL_ANDRADE = 12
URVAL_TRADAR = 12
#: Högst så många bolag läses det senaste för, per anrop.
MAX_BOLAG = 20


def _tid(varde: Any) -> datetime:
    if isinstance(varde, datetime):
        return varde if varde.tzinfo else varde.replace(tzinfo=timezone.utc)
    try:
        t = datetime.fromisoformat(str(varde).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return datetime.min.replace(tzinfo=timezone.utc)
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


async def _bolag_bakom_tradar(storage: Any, tenant_id: str) -> list[dict[str, Any]]:
    try:
        tradar = await storage.list_outreach_threads(tenant_id)
    except Exception:  # noqa: BLE001 — utan Iris finns inga trådar, och panelen står ändå
        return []
    def senast(t: dict[str, Any]) -> datetime:
        return max(_tid(t.get("last_inbound_at")), _tid(t.get("last_outbound_sent_at")))

    aktiva = sorted(
        (t for t in tradar if t.get("prospect_id") and (t.get("last_inbound_at") or t.get("last_outbound_sent_at"))),
        key=senast, reverse=True,
    )[:URVAL_TRADAR]
    ut: list[dict[str, Any]] = []
    for t in aktiva:
        ut += await lagring._valj(
            storage, tenant_id, "crm_bolag", lika={"prospect_id": str(t["prospect_id"])}, levande=True, limit=1
        )
    return ut


async def hos_kunderna(storage: Any, tenant_id: str, *, limit: int = 5) -> list[dict[str, Any]]:
    """Bolagen där något senast hänt, nyast först: bolaget och tidslinjens
    senaste post (tidslinjens form, med utdrag: det här är kundens egen yta)."""
    andrade, _ = await lagring.lista_poster(storage, tenant_id, "bolag", limit=URVAL_ANDRADE, ordning="andrad_fallande")
    kandidater: dict[str, dict[str, Any]] = {}
    for bolag in [*andrade, *await _bolag_bakom_tradar(storage, tenant_id)]:
        kandidater.setdefault(str(bolag["id"]), bolag)
    rader: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for bolag in list(kandidater.values())[:MAX_BOLAG]:
        poster = await tidslinje.for_bolag(storage, tenant_id, bolag, limit=1)
        if poster:
            rader.append((bolag, poster[0]))
    rader.sort(key=lambda r: (_tid(r[1]["tid"]), r[1]["nyckel"]), reverse=True)
    return [{"bolag": bolag, "post": post} for bolag, post in rader[: max(1, limit)]]
