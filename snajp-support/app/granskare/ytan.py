"""Ytan: granskarens rapport och bilder i adminens Felrapporter (uppgift 2.6).

## Vad som lämnas till adminens lista

Ärendets senaste granskning, i samma vy som överlämningskortet visar den
(`ka.overlamning.rapportvy`): kodens fält, modellens fasta fält och granskarens egen bild.
Aldrig `kunden_sager` eller `kontrollfraga`, och aldrig bilderna: listan säger bara vilka
bilder som finns kvar och om de gallrats. Bilderna hämtas en i taget på adminens begäran
(`api/admin_plattformsarenden.py`), som kundens egen bild.

Granskningarna läses i en enda fråga för hela listan (`senaste_granskningar`). Går de inte
att läsa står det på varje ärende (`granskning_kunde_inte_lasas`), och listan står kvar.

## Brytaren

`GRANSKARE_PA` är av som standard. Av: ingenting läses, och varje ärende har ingen
granskning. Panelen ser då ut som i dag.
"""

from __future__ import annotations

from typing import Any, Mapping

from ..ka.overlamning import rapportvy
from .session import granskare_pa

#: Bildernas vyer, i den ordning panelen visar dem.
VYER: tuple[str, ...] = ("bred", "telefon")


def granskningsvy(granskning: Mapping[str, Any]) -> dict[str, Any]:
    """Granskningen för adminens lista. `bilder` är de vyer vars bild finns kvar att hämta."""
    vy = rapportvy(granskning)
    gallrade = granskning.get("bilder_gallrade_at") is not None
    kvar = bool(granskning.get("har_bilder")) and not gallrade
    return {
        "id": str(granskning.get("id") or ""),
        **vy,
        "bilder": list(vy["bilder"]) if kvar else [],
        "bilder_gallrade": gallrade,
    }


async def granskningar_for(storage: Any, arenden: list[Mapping[str, Any]], *, settings: Any = None) -> dict[str, Any]:
    """Den senaste granskningen per ärende i granskningsvyn, och om läsningen föll.

    Svarar `{"granskningar": {arende_id: vy}, "kunde_inte_lasas": bool}`. Med brytaren av
    läses ingenting."""
    if not granskare_pa(settings) or not arenden:
        return {"granskningar": {}, "kunde_inte_lasas": False}
    try:
        rader = await storage.senaste_granskningar([str(a["id"]) for a in arenden])
    except Exception:  # noqa: BLE001 - listan står kvar, och ärendet säger att granskningen inte gick att läsa
        return {"granskningar": {}, "kunde_inte_lasas": True}
    return {
        "granskningar": {str(arende_id): granskningsvy(rad) for arende_id, rad in (rader or {}).items()},
        "kunde_inte_lasas": False,
    }
