"""Funktionsgrafen i hjälpen (planen docs/crm/plan-2026-12-04/PLAN-STORA-DELAR.md, del J2).

Grafen skrivs ur webbens register av scripts/funktionsgraf.mjs till
`funktionsgraf.json` bredvid den här filen (lib/crm/funktionsgraf.ts bygger den, och
lib/crm/funktionsgraf.test.ts fäller när filen avviker). Den bär Snajp CRM:s vyer,
kategorier, inställningar, tillägg, paket och koder med namnen kunden ser, var de
står, vad de kräver och vem som ser dem. Inga filnamn, inga ändpunkter, inga belopp.

Härifrån får hjälpen tre saker:

  * `crm_sidor`: sidtabellen (snajp_hjalp.CRM_SIDOR) som sidans namn slås upp i,
    i stället för en handskriven kopia av menyn.
  * `skelett`: det i en artikel som grafen redan vet (var saken står, vad den
    kräver, vem som ser den), skrivet på användarens språk.
  * `kontrolltal`: ett tal över en artikels noder. Artikeln sparar talet, och
    tests/test_hjalp_funktionsgraf.py fäller när noden ändrats men artikeln inte
    lästs om. Det fångar ett ändrat villkor som inte bytt namn.

Ren läsning av en fil, utan backendens beroenden, så att skript och test läser den.
"""

from __future__ import annotations

import hashlib
import json
from functools import cache
from pathlib import Path
from typing import Any

FIL = Path(__file__).with_name("funktionsgraf.json")

#: Noderna som beskriver en plats i appen. Tillägg, paket och koder är uppslag, inga platser.
PLATSSLAG = ("kategori", "vy", "installning")

#: Agenterna med namnen i menyn.
PRODUKTNAMN = {"leads": "Leads", "support": "Support", "bookkeeping": "Kvitton"}

#: Grupperna i inställningarna vars sektioner har egna sidnamn i hjälpen. Kontots och
#: plattformens sektioner heter Inställningar, som innan sidtabellen genererades
#: (tests/test_snajp_hjalp_kb.py: /dashboard/installningar/plan).
SIDNAMNSGRUPPER = ("foretaget", "iris", "support")


@cache
def graf() -> dict[str, Any]:
    return json.loads(FIL.read_text(encoding="utf-8"))


def noder() -> list[dict[str, Any]]:
    return graf()["noder"]


@cache
def _per_id() -> dict[str, dict[str, Any]]:
    return {n["id"]: n for n in noder()}


def nod(nod_id: str) -> dict[str, Any] | None:
    return _per_id().get(nod_id)


def _platser() -> list[dict[str, Any]]:
    return [n for n in noder() if n["slag"] in PLATSSLAG and n.get("byggd", True)]


def kundnoder() -> list[dict[str, Any]]:
    """Platserna en kund kan stå på eller läsa om: byggda, och inte bara för plattformsadmin."""
    return [n for n in _platser() if n["vem"] != "plattformsadmin"]


def adminnoder() -> list[dict[str, Any]]:
    """Plattformsadminens platser. Deras artiklar lämnas bara ut när lägesbilden säger plattformsadmin."""
    return [n for n in _platser() if n["vem"] == "plattformsadmin"]


# --- Sidtabellen ----------------------------------------------------------------


def _nyckel(adress: str) -> str:
    """Vyns nyckel ur adressen, som snajp_hjalp.plats slår upp den: `leads/utkast`, `admin/kunder`."""
    if adress == "/admin" or adress.startswith("/admin/"):
        return adress.lstrip("/")
    return adress.removeprefix("/dashboard").strip("/")


def crm_sidor() -> dict[str, str]:
    """Sidtabellen ur grafen: vyns nyckel och namnet som står i menyn.

    Roten och `oversikt` är Översikt, och `installningar` är Inställningar. Inställningarnas
    sektioner i SIDNAMNSGRUPPER får sitt namn med gruppen; de andra faller på
    Inställningar genom tabellens längsta nyckel."""
    sidor: dict[str, str] = {}
    for n in noder():
        if n["slag"] == "vy" and n.get("byggd", True):
            sidor[_nyckel(n["adress"])] = n["meny"]["sv"]
    sidor[""] = sidor["oversikt"]
    sidor["installningar"] = "Inställningar"
    for n in noder():
        if n["slag"] == "installning" and n.get("byggd", True) and n.get("grupp") in SIDNAMNSGRUPPER:
            sidor[_nyckel(n["adress"])] = n["meny"]["sv"]
    return sidor


# --- Skelettet ------------------------------------------------------------------


def _tillaggsnamn(nyckel: str) -> str:
    t = nod(f"tillagg:{nyckel}")
    return t["namn"]["sv"] if t else nyckel


def _kravrad(namn: str, krav: dict[str, Any] | None) -> str | None:
    if not krav:
        return None
    if "produktEllerTillagg" in krav:
        p, t = krav["produktEllerTillagg"]["produkt"], krav["produktEllerTillagg"]["tillagg"]
        return f"{namn} syns för den som har {PRODUKTNAMN.get(p, p)} eller tillägget {_tillaggsnamn(t)}."
    if "produkter" in krav:
        # Någon av produkterna räcker (Mejl: Leads eller Support).
        namnen = [PRODUKTNAMN.get(p, p) for p in krav["produkter"]]
        return f"{namn} syns för den som har {' eller '.join(namnen)}."
    delar = []
    if "produkt" in krav:
        delar.append(f"har {PRODUKTNAMN.get(krav['produkt'], krav['produkt'])}")
    if "tillagg" in krav:
        delar.append(f"har tillägget {_tillaggsnamn(krav['tillagg'])}")
    return f"{namn} syns för den som {' och '.join(delar)}."


def _kodrad(namn: str, koder: list[str] | None) -> str | None:
    # Bara kundens koder: adminens (`inte_testkund`) beskrivs inte här.
    grupper = {
        n.get("grupp") for n in (nod(f"kod:{k}") for k in koder or []) if n and n["vem"] != "plattformsadmin"
    }
    rader = []
    if "testlage" in grupper:
        rader.append(f"I testläge stoppar {namn} det som skulle skickas eller kopplas, och testlägets tak gäller.")
    if "synk" in grupper:
        rader.append(f"{namn} visar synkens fel i klartext, en rad per post som behöver rättas.")
    return " ".join(rader) or None


def _platsrad(n: dict[str, Any]) -> str:
    namn = n["namn"]["sv"]
    meny = n.get("meny", {}).get("sv", namn)
    if n["slag"] == "kategori":
        return f"{namn} är en del i menyn"
    if n["slag"] == "installning":
        return f"{namn} finns under {meny.rsplit(' › ', 1)[0]}"
    if n.get("iMenyn") is False:
        return f"{namn} står inte i menyn, men nås genom att skriva namnet i Sök eller hoppa till"
    if meny == namn:
        return f"{namn} står överst i menyn"
    return f"{namn} står i menyn under {meny.rsplit(' › ', 1)[0]}"


def skelett_rader(n: dict[str, Any]) -> list[str]:
    """Det grafen vet om en nod, som meningar på användarens språk. Inga adresser, inga koder."""
    namn = n["namn"]["sv"]
    plats = _platsrad(n)
    if n["vem"] == "plattformsadmin":
        # Vad adminen har för agenter avgör inte om sidan syns för en kund: den gör det aldrig.
        return [f"{plats}, och syns bara för Snajps plattformsadmin."]
    rader = [f"{plats}."]
    if n["vem"] == "testkonto":
        rader.append(f"{namn} står i menyn bara för ett konto som skapades som testkonto.")
    for rad in (_kravrad(namn, n.get("kraver")), _kodrad(namn, n.get("koder"))):
        if rad:
            rader.append(rad)
    return rader


def skelett(nod_ider: tuple[str, ...] | list[str]) -> str:
    """Skelettet för en artikels noder, i artikelns ordning. En okänd nod ger inget."""
    rader: list[str] = []
    for nod_id in nod_ider:
        n = nod(nod_id)
        if n:
            rader += [r for r in skelett_rader(n) if r not in rader]
    return "\n".join(rader)


# --- Kontrolltalet --------------------------------------------------------------


def kontrolltal(nod_ider: tuple[str, ...] | list[str]) -> str:
    """Ett tal över noderna så som grafen beskriver dem. Ändras en nod ändras talet."""
    delar = [json.dumps(nod(i), ensure_ascii=False, sort_keys=True, separators=(",", ":")) for i in sorted(nod_ider)]
    return hashlib.sha256("\n".join(delar).encode("utf-8")).hexdigest()[:12]


if __name__ == "__main__":
    # `python -m app.tenants.hjalp_funktionsgraf` skriver varje artikels kontrolltal, för den
    # som läst om en artikel efter att grafen ändrats och ska föra in det nya talet.
    from .snajp_hjalp_crm import PRODUKTHJALP_CRM

    for artikel in PRODUKTHJALP_CRM:
        if artikel.get("noder"):
            print(f"{kontrolltal(artikel['noder'])}  {artikel['title']}")
