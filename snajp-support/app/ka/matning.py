"""Mätningen (planen 2026-12-13, uppgift 8.5). Ren kod, ingen I/O.

Fyra tal som säger om påslagningen (uppgift 8.4) håller, och som veckorapporten (uppgift 6.6,
`veckorapport.bygg`) bär under nyckeln `matning`:

* **andel lösta utan människa**: av de avgjorda ärendena (lösta, till en människa och utan svar
  från kunden), de vars sista varv slutade i `lost` utan att en människa slog ihop rättningen. En
  ändring i backendens profil slås alltid ihop av en människa (uppgift 5.3) och räknas därför inte.
  Ihopslagningen mot main efter kundens ja (uppgift 8.2) är releasen, samma tryck som för varje
  ändring, och räknas inte som en människas hand;
* **tid från anmälan till löst**: från ärendets skapande (`created_at` på ärendet, inte första
  varvets start) till sista varvets slut, i minuter, median och längst, för de lösta. Ett ärende som
  inte gick att läsa får ingen tid;
* **kostnad per ärende**: summan av ärendets varv i öre, median och medel (avrundat till helt öre),
  över veckans ärenden;
* **läckor**, som ska vara noll: varv vars underlag nådde den kodande agenten (en kodning startades,
  `kodkorning`) och bär en mejladress, ett telefon-, person- eller organisationsnummer, eller kundens
  eget namn. Kontrollen är underlagets egen (`underlag.kontrollera`, strikt, så att platshållare och
  appens datum inte räknas), med bara de träffar som är kunddata. Kundens namn är rapportörens och
  sluggens (`underlag._kundnamn`); för en kraschrapport kunden kraschen först drabbade
  (`kraschrapporter.kund_ur`). Skuggläget räknas här: underlaget gick ut även när inget publicerades.

Talen står för kundens ärenden (`kund`), appens kraschrapporter (`krasch`, uppgift 8.4) och
`totalt`. Urvalet är veckorapportens: ett ärende är med när något av dess varv var igång under
veckan, och utfallet är det ärendet hade vid veckans slut. Skuggläget (uppgift 6.1) löser inget och
står utanför andelen, tiden och kostnaden. Läckorna bär ärendenumret, aldrig vad som läckte.
"""

from __future__ import annotations

import re
import statistics
from collections import defaultdict
from datetime import datetime
from typing import Any, Iterable, Mapping

from ..storage.base import ARENDENUMMER_ALFABET
from . import kraschrapporter, underlag
from . import lardomar as protokollet
from .tillstand import _tid, ar_skugga

#: Grupperna, i den ordning rapporten visar dem.
GRUPPER: tuple[str, ...] = ("kund", "krasch", "totalt")
#: Kontrollens träffar som är kunddata. De andra (okända ord, tal, namnliknande ordpar) stoppar ett
#: underlag innan det går ut, men är inte i sig en uppgift om kunden.
LACKANS_TRAFFAR: frozenset[str] = frozenset(
    {"mejladress", "telefonnummer", "personnummer", "organisationsnummer", "kundens_namn"})

_NUMMER = re.compile(rf"F-[{re.escape(ARENDENUMMER_ALFABET)}]{{4}}")
_TILL_MANNISKA: frozenset[str] = frozenset(protokollet.LARDOMSLAGEN) - {"skuggad"}


def _var_igang(v: Mapping[str, Any], sedan: datetime, till: datetime) -> bool:
    start, slut = _tid(v.get("created_at")), _tid(v.get("updated_at"))
    return (start is None or start < till) and (slut is None or slut >= sedan)


def _utfall(lista: list[Mapping[str, Any]], till: datetime) -> str:
    """Ärendets utfall vid veckans slut, som i veckorapporten."""
    sista = lista[-1]
    slut = _tid(sista.get("updated_at"))
    if slut is None or slut >= till:
        return "pagar"
    lage = str(sista.get("lage"))
    if lage == "lost":
        return "losta"
    if lage == "utgangen":
        return "utgangna"
    return "till_manniska" if lage in _TILL_MANNISKA else "pagar"


def _manniskan_slog_ihop(lista: list[Mapping[str, Any]]) -> bool:
    """Slog en människa ihop någon av ärendets rättningar (backendens profil, uppgift 5.3)?"""
    return any(isinstance(v.get("grind_utslag"), Mapping) and v["grind_utslag"].get("profil") == "backend"
               for v in lista)


def _heltal(varde: Any) -> int:
    return varde if isinstance(varde, int) and not isinstance(varde, bool) and varde >= 0 else 0


def _kundnamn(arende: Mapping[str, Any] | None) -> list[str]:
    if not arende:
        return []
    if kraschrapporter.ar_kraschrapport(arende):
        kund = kraschrapporter.kund_ur(arende)
        return [kund, *[d for d in kund.split("-") if len(d) >= 4]] if kund else []
    return underlag._kundnamn(dict(arende))


def lacka(v: Mapping[str, Any], arende: Mapping[str, Any] | None) -> bool:
    """Bär varvets underlag kunddata, och nådde det den kodande agenten? Se modulens beskrivning."""
    u = v.get("underlag")
    if not v.get("kodkorning") or not isinstance(u, Mapping):
        return False
    traffar = underlag.kontrollera({**u, "kategori": "granssnitt"}, kundnamn=_kundnamn(arende), strikt=True)
    return bool(LACKANS_TRAFFAR & set(traffar))


def _tomt() -> dict[str, Any]:
    return {"arenden": 0, "avgjorda": 0, "utan_manniska": 0, "andel_utan_manniska": None,
            "tid_till_lost_min": None, "kostnad_per_arende_ore": None}


def _avsluta(rad: dict[str, Any], tider: list[int], kostnader: list[int]) -> dict[str, Any]:
    if rad["avgjorda"]:
        rad["andel_utan_manniska"] = round(100 * rad["utan_manniska"] / rad["avgjorda"])
    if tider:
        rad["tid_till_lost_min"] = {"median": statistics.median_low(tider), "max": max(tider)}
    if kostnader:
        rad["kostnad_per_arende_ore"] = {"median": statistics.median_low(kostnader),
                                         "medel": round(sum(kostnader) / len(kostnader))}
    return rad


def mat(
    varv: Iterable[Mapping[str, Any]], *, arenden: Mapping[str, Mapping[str, Any]], sedan: datetime, till: datetime,
) -> dict[str, Any]:
    """Veckans mätning ur varven och deras ärenden (id till ärende). Bara koder, tal och
    ärendenummer: inget ur ärendet eller underlaget följer med."""
    sedan_, till_ = _tid(sedan), _tid(till)
    if sedan_ is None or till_ is None or till_ <= sedan_:
        raise ValueError("Veckans gränser saknas eller står i fel ordning.")
    per_arende: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for v in varv:
        per_arende[str(v.get("arende_id"))].append(v)

    rader = {g: _tomt() for g in GRUPPER}
    tider: dict[str, list[int]] = defaultdict(list)
    kostnader: dict[str, list[int]] = defaultdict(list)
    lackande: set[str] = set()
    lackor: list[str] = []
    for arende_id, alla in per_arende.items():
        lista = sorted((v for v in alla if (_tid(v.get("created_at")) or sedan_) < till_),
                       key=lambda v: int(v.get("varv") or 0))
        if not lista or not any(_var_igang(v, sedan_, till_) for v in lista):
            continue
        arende = arenden.get(arende_id)
        if any(lacka(v, arende) for v in lista):
            # Räknas också utan ett läsbart nummer: en läcka får aldrig försvinna ur talet.
            lackande.add(arende_id)
            nummer = str((arende or {}).get("nummer") or "")
            if _NUMMER.fullmatch(nummer) and nummer not in lackor:
                lackor.append(nummer)
        if any(ar_skugga(dict(v)) for v in lista):
            continue
        grupp = "krasch" if arende and kraschrapporter.ar_kraschrapport(arende) else "kund"
        utfall = _utfall(lista, till_)
        kostnad = sum(_heltal(v.get("kostnad_ore")) for v in lista)
        anmalt, slut = _tid((arende or {}).get("created_at")), _tid(lista[-1].get("updated_at"))
        for g in (grupp, "totalt"):
            rad = rader[g]
            rad["arenden"] += 1
            kostnader[g].append(kostnad)
            if utfall != "pagar":
                rad["avgjorda"] += 1
            if utfall == "losta":
                if not _manniskan_slog_ihop(lista):
                    rad["utan_manniska"] += 1
                if anmalt is not None and slut is not None and slut >= anmalt:
                    tider[g].append(int((slut - anmalt).total_seconds() // 60))
    ut: dict[str, Any] = {g: _avsluta(rader[g], tider[g], kostnader[g]) for g in GRUPPER}
    ut["lackor"] = {"antal": len(lackande), "arenden": sorted(lackor)}
    return ut
