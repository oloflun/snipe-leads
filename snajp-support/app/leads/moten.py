"""Mötet som post (planen 2026-12-04, del E): inställningarna, regeln för
bekräftat och vad som händer när ett möte bekräftas.

Antons ord: "systemet ska automatiskt identifiera och registrera ett bekräftat
bokat möte från konversationen ... utan något ytterligare steg från
användaren".

## Modellen läser, koden avgör

Klassningen i `svar.py` läser ut vad prospektets meddelande säger om tid.
Koden tolkar samma uttryck själv (`tidsuttryck.py`), håller reda på vem som
föreslagit vad (`lead_mote_tider`) och kallar mötet bekräftat bara när dess
egna prövningar går igenom. Modellens egen uppskattning av hur säker den är
används aldrig som grind.

Läget `bekraftad` sätts bara här, av koden eller av en människa
(INV-MOTE-002, tests/invariants/test_inv_mote_002.py). Ingen annan modul
skriver mötet direkt i lagringen.
"""

from __future__ import annotations

import re
from datetime import time
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

#: Arbetsytans mötesinställningar under nyckeln `moten` i leads-inställningarna
#: (agent_configs.settings). Europe/Stockholm, 30 minuter och vardagar 9 till 16
#: (planen, del E: datamodellen).
STANDARD_INSTALLNINGAR: dict[str, Any] = {
    "tidszon": "Europe/Stockholm",
    "langd_minuter": 30,
    # Veckodagar som Python räknar dem: måndag 0 till söndag 6.
    "dagar": [0, 1, 2, 3, 4],
    "fran": "09:00",
    "till": "16:00",
    "form": "teams",
}

LANGDER = (15, 20, 30, 45, 60, 90)
FORMER_ATT_VALJA = ("teams", "meet", "telefon", "besok", "lank")

_KLOCKSLAG = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def _klockslag(varde: Any, standard: str) -> str:
    text = str(varde or "").strip()
    return text if _KLOCKSLAG.match(text) else standard


def _tidszon(varde: Any) -> str:
    namn = str(varde or "").strip()
    if not namn:
        return STANDARD_INSTALLNINGAR["tidszon"]
    try:
        ZoneInfo(namn)
    except (ZoneInfoNotFoundError, ValueError):
        return STANDARD_INSTALLNINGAR["tidszon"]
    return namn


def normalisera(varde: Any) -> dict[str, Any]:
    """Kundens mötesinställningar med standardvärdena för det som saknas eller
    inte går att tolka. Ett ogiltigt värde ersätts, det fäller aldrig något."""
    val = varde if isinstance(varde, dict) else {}
    ut = dict(STANDARD_INSTALLNINGAR)
    ut["tidszon"] = _tidszon(val.get("tidszon"))
    try:
        langd = int(val.get("langd_minuter", ut["langd_minuter"]))
    except (TypeError, ValueError):
        langd = ut["langd_minuter"]
    ut["langd_minuter"] = langd if langd in LANGDER else STANDARD_INSTALLNINGAR["langd_minuter"]
    dagar = val.get("dagar")
    if isinstance(dagar, list):
        rena = sorted({int(d) for d in dagar if isinstance(d, int) and 0 <= d <= 6})
        ut["dagar"] = rena or list(STANDARD_INSTALLNINGAR["dagar"])
    ut["fran"] = _klockslag(val.get("fran"), STANDARD_INSTALLNINGAR["fran"])
    ut["till"] = _klockslag(val.get("till"), STANDARD_INSTALLNINGAR["till"])
    if ut["till"] <= ut["fran"]:
        ut["fran"], ut["till"] = STANDARD_INSTALLNINGAR["fran"], STANDARD_INSTALLNINGAR["till"]
    form = str(val.get("form") or "").strip()
    ut["form"] = form if form in FORMER_ATT_VALJA else STANDARD_INSTALLNINGAR["form"]
    return ut


def installningar_ur(leadsinstallningar: dict[str, Any] | None) -> dict[str, Any]:
    """Mötesinställningarna ur hela leads-inställningarna."""
    return normalisera((leadsinstallningar or {}).get("moten"))


def zon(installningar: dict[str, Any]) -> ZoneInfo:
    return ZoneInfo(installningar.get("tidszon") or STANDARD_INSTALLNINGAR["tidszon"])


def klockslag(text: str) -> time:
    timme, minut = text.split(":")
    return time(int(timme), int(minut))
