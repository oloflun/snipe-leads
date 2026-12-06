"""Beviset att ett anrop med kundens nyckel kommer från plattformsadmin.

## Varför (orkestratörens beslut 2026-12-06, granskningen S9)

Driftens uppgifter (efterkontrollens kostnad och felets klassnamn, spårets
kostnad) lämnar aldrig kundens API. Plattformsadmin ska ändå se dem i
körningsvyn och spåret när hen besöker en kund, och det besöket går med
kundens nyckel. `X-Snajp-Admin` duger inte som signal: den sätts bara på
anrop med master-nyckeln, och en rubrik som kunden kan skriva själv är
ingen signal alls.

Next-proxyn (app/api/snajp-support/_lib.ts, lib/snajp/adminbevis.ts) sätter
därför, när sessionens användare är plattformsadmin, rubriken

    X-Snajp-Admin-Bevis: <userId>.<unix-ts>.<hmac>

där hmac = HMAC-SHA256(master-nyckeln, "<sha256(kundens nyckel) hex>|<userId>|<ts>")
i hex. "Nyckelns kund" i underlaget är hashen av nyckeln, eftersom proxyn
inte känner kundens id men båda sidor känner nyckeln: ett bevis för en kund
gäller inte för en annan. Kunden kan inte förfalska beviset utan
master-nyckeln, och den finns bara på servrarna.

## Vad som godtas

Bara om HMAC:en stämmer (konstant tid), tidsstämpeln ligger inom fem minuter
och användar-id:t står i `platform_admins`. Allt annat, också en trasig
rubrik eller ett uppslag som faller, är "inget bevis": fälten strippas som
förut. Ett master-anrop behåller dem utan bevis.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import time

from fastapi import Request

from ..config import get_settings

logger = logging.getLogger("snajp-support.adminbevis")

#: Rubriken Next-appen sätter (bara på servern, aldrig ur klientens rubriker).
BEVIS_RUBRIK = "x-snajp-admin-bevis"

#: Hur gammalt (eller hur långt fram) ett bevis får vara, i sekunder.
GILTIGHET_S = 5 * 60


def underlag(api_nyckel: str, user_id: str, ts: int | str) -> str:
    """Det som signeras: nyckelns kund, admin och tidpunkten."""
    kund = hashlib.sha256(api_nyckel.encode()).hexdigest()
    return f"{kund}|{user_id}|{ts}"


def signera(master: str, api_nyckel: str, user_id: str, ts: int | str) -> str:
    """HMAC-SHA256 i hex, samma som lib/snajp/adminbevis.ts."""
    return hmac.new(master.encode(), underlag(api_nyckel, user_id, ts).encode(), hashlib.sha256).hexdigest()


def las_bevis(rubrik: str | None, *, api_nyckel: str | None, master: str | None, nu: float | None = None) -> str | None:
    """Användar-id:t ur ett giltigt bevis (HMAC och tid), annars None.
    Prövar inte platform_admins; det gör `har_adminbevis`."""
    if not rubrik or not api_nyckel or not master:
        return None
    delar = rubrik.strip().split(".")
    if len(delar) != 3:
        return None
    user_id, ts_text, given = delar
    if not user_id or not ts_text.isdigit() or len(given) != 64:
        return None
    ts = int(ts_text)
    if abs((time.time() if nu is None else nu) - ts) > GILTIGHET_S:
        return None
    vantad = signera(master, api_nyckel, user_id, ts_text)
    if not hmac.compare_digest(vantad.encode(), given.lower().encode()):
        return None
    return user_id


async def har_adminbevis(request: Request, tenant: dict) -> bool:
    """Om anropet får se driftens uppgifter: ett master-anrop, eller ett
    giltigt bevis från en plattformsadmin. Kastar aldrig."""
    if tenant.get("master"):
        return True
    # Ett anrop utan rubriker (en route som anropas direkt, utan HTTP) bär inget bevis.
    huvud = getattr(request, "headers", None)
    rubrik = huvud.get(BEVIS_RUBRIK) if huvud is not None else None
    if not rubrik:
        return False
    user_id = las_bevis(
        rubrik,
        api_nyckel=huvud.get("x-api-key"),
        master=get_settings().snajp_master_api_key,
    )
    if user_id is None:
        return False
    try:
        return bool(await request.app.state.storage.ar_plattformsadmin(user_id))
    except Exception:  # noqa: BLE001 — ett uppslag som faller är inget bevis
        logger.warning("Kunde inte pröva adminbeviset mot platform_admins.", exc_info=True)
        return False
