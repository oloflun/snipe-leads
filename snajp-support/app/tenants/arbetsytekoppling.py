"""Vilken arbetsyta en kund i adminlistan hör till (Anton 2026-12-04).

Antons ord: "Admin måste kunna ändra dessa inställningar för sig själv."
Han öppnade kunden "Snajp Admin workspace" (`kund-d2ae900d`) under Paket och
fick "Tilläggen går inte att ändra". Den kunden är en föräldralös kopia:
läkningen i lib/snajp/provisionering.ts skapade den 2026-09-14 åt
arbetsytan `d2ae900d…`, men arbetsytan var redan kopplad till kunden `snajp`,
så kopplingen nekades och kopian blev kvar med arbetsytans namn. Admins
arbetsyta, med paketet och tilläggen, ligger under raden "Snajp".

Två fält på varje rad i adminlistan, utan att någon data ändras:

* `arbetsyta`: namnet på arbetsytan som är kopplad till kunden, så att raden
  "Snajp" också säger "Snajp Admin workspace".
* `arbetsytans_kund`: för en kund utan arbetsyta vars slug är
  `kund-<8>`/`testkund-<8>` (lib/snajp/testtenant.ts) och vars arbetsyta är
  kopplad till en ANNAN kund: den kundens id och namn, så att vyn kan peka dit.
"""

from __future__ import annotations

import re
from typing import Any

_SLUG = re.compile(r"^(?:kund|testkund)-([0-9a-f]{8})$")


def _prefix(arbetsytans_id: Any) -> str:
    return re.sub(r"[^0-9a-f]", "", str(arbetsytans_id).lower())[:8]


def satt_arbetsytor(rader: list[dict[str, Any]], arbetsytor: list[dict[str, Any]]) -> None:
    """Sätter `arbetsyta` och `arbetsytans_kund` på raderna, på plats.

    `arbetsytor` är {id, name, ss_tenant_id}, äldst först (den äldsta vinner
    när flera delar kund, som i paketfrågan)."""
    namn_per_kund = {str(r["id"]): r.get("name") for r in rader}
    per_kund: dict[str, dict[str, Any]] = {}
    per_prefix: dict[str, dict[str, Any]] = {}
    for yta in arbetsytor:
        if yta.get("ss_tenant_id") is None:
            continue
        per_kund.setdefault(str(yta["ss_tenant_id"]), yta)
        per_prefix.setdefault(_prefix(yta["id"]), yta)
    for rad in rader:
        egen = per_kund.get(str(rad["id"]))
        rad["arbetsyta"] = egen.get("name") if egen else None
        rad["arbetsytans_kund"] = None
        if egen:
            continue
        traff = _SLUG.match(str(rad.get("slug") or ""))
        yta = per_prefix.get(traff.group(1)) if traff else None
        if yta and str(yta["ss_tenant_id"]) != str(rad["id"]):
            kund_id = str(yta["ss_tenant_id"])
            rad["arbetsytans_kund"] = {
                "id": kund_id,
                "namn": namn_per_kund.get(kund_id) or "",
                "arbetsyta": yta.get("name") or "",
            }
