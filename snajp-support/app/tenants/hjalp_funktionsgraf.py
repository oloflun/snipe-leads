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

Sedan fas 7 i planen för den autonoma supportagenten (underlagets Ä17 och Ä21) också:

  * `okanda_vagar`: vägarna i ett svar (`Leads › Konversationer`) som inte står i grafen.
    Agenten beskriver aldrig en väg den inte kan belägga, och hjälpagentens facit
    (tests/sokfragor.py: VAGFACIT) fäller ett svar med en väg utanför grafen.
  * `artikeltext`: artiklar som skrivs ur grafen i stället för för hand: talen på varje
    översikt och i menyn (vad de räknar och var raderna står), och lägena (kunden vid en
    dator och på en telefon, plattformsadminen och kundbesöket) med vad som står överst.

Ren läsning av en fil, utan backendens beroenden, så att skript och test läser den.
"""

from __future__ import annotations

import hashlib
import json
import re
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
    # En post som står fast överst under ett annat ord på skärmen än registrets (Admin-översikten
    # heter Översikt i adminens meny): vägen säger var den står, inte menyns namn.
    vagar = n.get("vagar") or {}
    vag = vagar.get("kund") or vagar.get("admin")
    if vag and len(vag) == 1 and vag[0]["sv"] != namn:
        return f"{namn} står överst i menyn, som {vag[0]['sv']}"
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


#: Fälten kontrolltalet inte räknar: vägarna och orden på skärmen. En artikels vägar prövas
#: direkt mot grafen (okanda_vagar), så en flytt i menyn fäller artikeln där den nämner vägen.
UTANFOR_KONTROLLTALET = frozenset({"vagar", "grupprubrik", "sammaOrd"})


def kontrolltal(nod_ider: tuple[str, ...] | list[str]) -> str:
    """Ett tal över noderna så som grafen beskriver dem. Ändras en nod ändras talet."""

    def utan_vagar(n: dict[str, Any] | None) -> dict[str, Any] | None:
        return {k: v for k, v in n.items() if k not in UTANFOR_KONTROLLTALET} if n else n

    delar = [
        json.dumps(utan_vagar(nod(i)), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        for i in sorted(nod_ider)
    ]
    return hashlib.sha256("\n".join(delar).encode("utf-8")).hexdigest()[:12]


# --- Vägarna ----------------------------------------------------------------------

#: Lägena i grafen, i grafens ordning (lib/crm/funktionsgraf.ts: LAGEN).
LAGEN = ("kund", "admin", "kundbesok", "mobil")
#: Mellan stegen i en väg, som i menyns namn och i artiklarna.
PIL = " › "


@cache
def kanda_vagar() -> frozenset[tuple[str, ...]]:
    """Varje väg grafen kan belägga, på svenska och engelska, i gemener: vägarna i varje
    läge, och en sektions väg med rubriken ovanför den i inställningarnas meny
    (Inställningar › Företaget › Mejl), som artiklarna skriver den. Menyns namn (`meny`)
    räknas bara för inställningarnas sektioner, där det är rubriken och sektionen så som de
    står i menyn, också för en sektion som står där som Kommer snart. För en vy är det
    registrets namn, inte orden på skärmen: Plattform › Admin-översikt står överst som
    Översikt, och Data › Utvecklare nås bara med sökningen."""
    ut: set[tuple[str, ...]] = set()
    for n in noder():
        for sprak in ("sv", "en"):
            if n.get("meny") and n.get("slag") == "installning":
                ut.add(tuple(d.casefold() for d in n["meny"][sprak].split(PIL)))
            for vag in (n.get("vagar") or {}).values():
                ut.add(tuple(d.casefold() for steg in vag for d in steg[sprak].split(PIL)))
            rubrik = n.get("grupprubrik")
            kund = (n.get("vagar") or {}).get("admin") or (n.get("vagar") or {}).get("kund")
            if rubrik and kund:
                steg = [d.casefold() for s in kund for d in s[sprak].split(PIL)]
                ut.add((steg[0], rubrik[sprak].casefold(), *steg[1:]))
    return frozenset(ut)


@cache
def _orden() -> frozenset[str]:
    return frozenset(d for vag in kanda_vagar() for d in vag)


_SKILJE = re.compile(r"[.,;:!?()\n\"]")
#: Pilen mellan stegen. En väg skriven med > eller → prövas likadant, så att en annan pil
#: inte smiter förbi provet.
_PILEN = re.compile(r"\s*(?:›|→|-+>|=>|>)\s*")


def _star_i_grafen(steg: tuple[str, ...]) -> bool:
    """Står stegen i följd i någon väg grafen känner: hela vägen, början av den eller en del av den."""
    n = len(steg)
    return any(vag[i:i + n] == steg for vag in kanda_vagar() for i in range(len(vag) - n + 1))


def _ordet_fore(text: str) -> str | None:
    """Det längsta ord i grafen som texten före en pil slutar på (högst åtta ord bakåt), som det står."""
    ord_ = text.split()
    for n in range(min(8, len(ord_)), 0, -1):
        kandidat = " ".join(ord_[-n:])
        if kandidat.casefold() in _orden():
            return kandidat
    return None


def _ordet_efter(text: str) -> str | None:
    """Det längsta ord i grafen som texten efter en pil börjar med (högst åtta ord framåt), som det står."""
    ord_ = text.split()
    for n in range(min(8, len(ord_)), 0, -1):
        kandidat = " ".join(ord_[:n])
        if kandidat.casefold() in _orden():
            return kandidat
    return None


def okanda_vagar(text: str) -> list[str]:
    """Vägarna i en text som grafen inte kan belägga, som de står i texten.

    En väg är ord med pilar emellan: `Leads › Konversationer`. Varje steg ska vara ett ord
    på skärmen som grafen bär, och stegen ska stå i samma följd i en väg grafen känner.
    Texten före den första pilen och efter den sista läses så långt den är ett ord i grafen
    ("Under Leads › Konversationer, fliken Inkorg" ger Leads och Konversationer). Ett steg
    som inte är ett ord i grafen gör vägen okänd: "Admin › Kunder" finns inte. Står två
    vägar i samma mening ("Leads › Översikt eller Leads › Körningar") prövas de var för sig."""
    okanda: list[str] = []
    for stycke in _SKILJE.split(text):
        delar = _PILEN.split(stycke)
        if len(delar) < 2:
            continue
        steg: list[tuple[str, bool]] = []  # (ordet som det står, är det ett ord i grafen)

        def avsluta() -> None:
            if len(steg) >= 2 and not (all(k for _, k in steg) and _star_i_grafen(tuple(o.casefold() for o, _ in steg))):
                okanda.append(PIL.join(o for o, _ in steg))
            steg.clear()

        for i, del_ in enumerate(delar):
            ord_ = del_.split()
            hel = " ".join(ord_)
            if i == 0:
                fore = _ordet_fore(del_)
                steg.append((fore, True) if fore is not None else (" ".join(ord_[-2:]), False))
                continue
            if i == len(delar) - 1:
                efter = _ordet_efter(del_)
                steg.append((efter, True) if efter is not None else (" ".join(ord_[:2]), False))
                break
            if hel.casefold() in _orden():
                steg.append((hel, True))
                continue
            efter, fore = _ordet_efter(del_), _ordet_fore(del_)
            if efter is not None and fore is not None and len(efter.split()) < len(ord_):
                # Texten mellan två pilar är slutet på en väg och början på nästa.
                steg.append((efter, True))
                avsluta()
                steg.append((fore, True))
            else:
                steg.append((hel, False))
        avsluta()
    return okanda


def vagtext(nod_id: str, lage: str = "kund", sprak: str = "sv") -> str | None:
    """Vägen till en plats i ett läge, med pilar: `Leads › Konversationer › Samtal`."""
    n = nod(nod_id)
    vag = ((n or {}).get("vagar") or {}).get(lage)
    return PIL.join(s[sprak] for s in vag) if vag else None


# --- Artiklarna ur grafen ---------------------------------------------------------


def lagen() -> list[dict[str, Any]]:
    return graf().get("lagen", [])


def tal() -> list[dict[str, Any]]:
    return graf().get("tal", [])


def _radtext(rad: dict[str, Any], lage: str) -> str:
    vag = vagtext(rad["nod"], lage) or vagtext(rad["nod"], "admin") or ""
    return f"{vag}, {rad['ord']['sv']}" if rad.get("ord") else vag


def talrader(plats: str | None = None, slag: str = "nyckeltal") -> list[str]:
    """Ett stycke per tal: vad det räknar, raden under, när kortet står där och var raderna står."""
    rader = []
    for t in tal():
        if t["slag"] != slag or (plats and t["plats"] != plats):
            continue
        platsnod = nod(t["plats"]) or {}
        lage = "kund" if (platsnod.get("vagar") or {}).get("kund") else "admin"
        delar = [f"{t['etikett']['sv']}: {t['raknar']['sv']}"]
        if t.get("rad"):
            delar.append(t["rad"]["sv"])
        if t.get("nar"):
            nar = t["nar"]["sv"]
            delar.append(f"Kortet syns {nar[0].lower()}{nar[1:]}" if slag == "nyckeltal" else nar)
        vagar = [_radtext(r, lage) for r in t["rader"]]
        delar.append("Raderna står under " + ", och under ".join(vagar) + ".")
        rader.append("• " + " ".join(delar))
    return rader


def _lagesstycke(lage: dict[str, Any]) -> str:
    rader = [f"{lage['namn']['sv']}. Så känner du igen det: {lage['kannetecken']['sv']}", lage["text"]["sv"]]
    # Vägen in och ut är tryck i följd utanför menyn (arbetsytemenyn, raden överst), inga menyvägar.
    if lage.get("in"):
        rader.append("Dit: tryck på " + ", sedan ".join(s["sv"] for s in lage["in"]) + ".")
    if lage.get("ut"):
        rader.append("Ut: tryck på " + ", sedan ".join(s["sv"] for s in lage["ut"]) + ".")
    return "\n".join(rader)


def artikeltext(ur_grafen: tuple) -> str:
    """Texten för en artikel som skrivs ur grafen (snajp_hjalp_crm.py: `ur_grafen`).

    `("tal", plats)`: talen på en översikt. `("menytal",)`: talen på menyposterna.
    `("lagen", (läge, ...))`: lägena med vad som står överst, hur man kommer dit och vad som skiljer."""
    slag = ur_grafen[0]
    if slag == "tal":
        plats = nod(ur_grafen[1]) or {}
        vag = vagtext(ur_grafen[1], "kund") or vagtext(ur_grafen[1], "admin") or plats.get("namn", {}).get("sv", "")
        var = "" if vag == plats["namn"]["sv"] else f" ({vag})"
        hit = f"Talen på {plats['namn']['sv']}{var}, vad varje tal räknar och var raderna bakom det står."
        if any(t.get("nar") for t in tal() if t["plats"] == ur_grafen[1]):
            hit += " Vilka kort som står där beror på vad arbetsytan har."
        return "\n".join([hit, *talrader(ur_grafen[1])])
    if slag == "menytal":
        hit = ("Talen på posterna i sidofältet och på flikarna, vad de räknar och var raderna bakom dem står. "
               "Ett tal över 99 står som 99+.")
        return "\n".join([hit, *talrader(None, "meny")])
    if slag == "lagen":
        per_id = {l["id"]: l for l in lagen()}
        hit = ("Vägen till en sida beror på var du står. Fråga först vad som står överst i sidofältet, "
               "eller överst på sidan, och beskriv sedan vägen från första klicket med orden på skärmen.")
        return "\n\n".join([hit, *(_lagesstycke(per_id[i]) for i in ur_grafen[1])])
    raise ValueError(f"okänt slag av artikel ur grafen: {slag}")


if __name__ == "__main__":
    # `python -m app.tenants.hjalp_funktionsgraf` skriver varje artikels kontrolltal, för den
    # som läst om en artikel efter att grafen ändrats och ska föra in det nya talet.
    from .snajp_hjalp_crm import PRODUKTHJALP_CRM

    for artikel in PRODUKTHJALP_CRM:
        if artikel.get("noder"):
            print(f"{kontrolltal(artikel['noder'])}  {artikel['title']}")
