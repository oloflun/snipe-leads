"""Supportåtkomsten (planen P10, migration 201): har kunden tillåtit att
Snajps personal läser kundens innehåll just nu?

Ren logik, utan vägar. Vägarna står i app/api/sakerhet.py (kundens egna) och
grinden för adminvägarna i app/api/deps.py (`kraev_supportatkomst`).

## Flaggan

`SUPPORTATKOMST_KRAVS` (Settings.supportatkomst_kravs) är av som standard. Av:
kunden kan redan tillåta och stänga, och ser åtkomstloggen, men ingenting
nekas. På: adminvägarna som läser en kunds innehåll nekas utan gällande
åtkomst, och webben nekar kundbesöket (lib/snajp/tenant.ts). Se DEPLOY.md,
avsnittet Isoleringens flaggor, för vad som måste vara gjort innan den slås på.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

#: De perioder kunden kan välja. 0 stänger.
DAGAR = (0, 1, 7, 30)

#: Felbeskedet till adminen när kunden inte har tillåtit åtkomst (403).
SAKNAS = {
    "code": "supportatkomst_saknas",
    "meddelande": "Kunden har inte tillåtit supportåtkomst. Be kunden slå på den under Inställningar, Säkerhet.",
    "message": "The customer has not allowed support access. Ask the customer to turn it on under Settings, Security.",
}


def tid(varde: Any) -> datetime | None:
    """Tidpunkten ur lagret: Postgres ger en datetime, minneslagret ibland text."""
    if isinstance(varde, datetime):
        return varde if varde.tzinfo else varde.replace(tzinfo=timezone.utc)
    if isinstance(varde, str) and varde:
        try:
            ut = datetime.fromisoformat(varde.replace("Z", "+00:00"))
        except ValueError:
            return None
        return ut if ut.tzinfo else ut.replace(tzinfo=timezone.utc)
    return None


def aktiv(rad: dict[str, Any] | None, *, nu: datetime | None = None) -> bool:
    """Gäller åtkomsten nu? Ingen rad, ingen tid eller en passerad tid: nej."""
    till = tid((rad or {}).get("tillaten_till"))
    return till is not None and till > (nu or datetime.now(timezone.utc))


def till_for(dagar: int, *, nu: datetime | None = None) -> datetime | None:
    """Tidpunkten åtkomsten gäller till. 0 dagar stänger (None)."""
    if dagar not in DAGAR:
        raise ValueError(f"ogiltig period {dagar!r}")
    return None if dagar == 0 else (nu or datetime.now(timezone.utc)) + timedelta(days=dagar)


async def galler(storage: Any, tenant_id: str) -> bool:
    return aktiv(await storage.supportatkomst(tenant_id))
