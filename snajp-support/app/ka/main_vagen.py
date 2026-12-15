"""Vägen till produktion (planen 2026-12-13, uppgift 8.2, förvalet i fråga 1 under Att bolla). Ren
kod, ingen I/O.

## Varför

I dag slutar flödet i development, och kunden får rättningen vid nästa release. Förvalet: varje
rättning som kunden godkänt blir en egen liten ändringsbegäran mot main, som en människa slår ihop
med ett tryck. Dirigenten öppnar den genom körar-repots publicering i main-läget
(`publicera.yml` med `main`, kontraktets version 5) och slår aldrig ihop något mot main. Varvet
står i `vantar_main` tills en människa gjort det, och kontrollen i main (uppgift 8.2b) tar vid.

## Vad som aldrig går den här vägen

`hinder` säger varför en rättning går dagens väg (`lost`, kundens status `i_development`, och
main med nästa release) i stället: en ändring i backenden (den väntade redan på en människas merge,
uppgift 5.3), en ändring med en migration, en ändring som rör något utanför gränssnittets filer,
en återställning, en ändring vars fil inte går att läsa eller inte stämmer med kontrollsumman, och
en ändring vars lås inte är på i main (miljöns läge, uppgift 2.5). Hellre dagens väg än en
ändringsbegäran mot main som inte borde finnas.

## Kundens ja är information

Kundens ja (status `kund_godkand`) väljer bara mellan dirigentens fasta händelser. Allt som skickas
till publiceringen bygger `indata` ur varvets egna fält, som dirigenten själv skrev: basen,
körningens id, kontrollsumman, den publicerade versionen och ändringsbegärans nummer i
development. Inget av kundens svar, och ingen fri text: main-läget tar ingen rubrik, text eller
commitrad (kontraktets `tomma`), och arbetsflödet bygger dem själv av ärendenumret. Allt prövas mot
kontraktets mönster här, och arbetsflödet prövar det igen mot git.
"""

from __future__ import annotations

import re
from typing import Any, Iterable, Mapping

from . import kontroll_main

#: Hindren, som fasta koder i dirigentens logg. Aldrig kundens text.
HINDER: tuple[str, ...] = (
    "aterstallning", "backend", "migration", "utanfor_granssnittet", "andringen_saknas", "las_av",
)

#: Gränssnittets filer: samma rötter som grindens profil `granssnitt` (`grind.TILLATNA_PREFIX`).
GRANSSNITTETS_ROTTER: tuple[str, ...] = ("components/", "app/", "lib/crm/")
#: Backenden och migrationerna, som aldrig går den här vägen även om en rot ovan skulle omfatta dem.
_BACKENDEN = "snajp-support/"
_MIGRATION = re.compile(r"(?:^|/)migrations?/", re.IGNORECASE)

#: Kontraktets mönster för main-lägets indata (`kor/kontrakt.json`, `publicera.indata`).
_ARENDE = re.compile(r"^F-[A-Z0-9]{4,8}$")
_SHA40 = re.compile(r"^[0-9a-f]{40}$")
_SHA64 = re.compile(r"^[0-9a-f]{64}$")
_KORNING = re.compile(r"^[0-9A-Za-z-]{1,64}$")
#: Ändringsbegärans nummer i development: kontraktets `^[1-9][0-9]{0,6}$`.
_STORSTA_NUMMER = 9_999_999
_STORSTA_VARV = 9_999


def _ar_heltal(x: Any, *, storst: int) -> bool:
    return isinstance(x, int) and not isinstance(x, bool) and 0 < x <= storst


def hinder(*, slag: Any, backend: bool, filer: Iterable[str] | None, lage: Mapping[str, Any] | None) -> str | None:
    """Varför rättningen inte går till main som en egen ändringsbegäran, eller None när den får
    det. `filer` är filerna i den granskade ändringsfilen (None när filen inte gick att läsa eller
    inte stämde med kontrollsumman). `lage` är ärendets läge i den här miljön, med låsen."""
    if slag != "rattning":
        return "aterstallning"
    if backend:
        return "backend"
    if filer is None:
        return "andringen_saknas"
    filer = list(filer)
    if not filer:
        return "andringen_saknas"
    if any(_MIGRATION.search(f) for f in filer):
        return "migration"
    if any(f.startswith(_BACKENDEN) for f in filer):
        return "backend"
    if any(not f.startswith(GRANSSNITTETS_ROTTER) or ".." in f.split("/") for f in filer):
        return "utanfor_granssnittet"
    if not kontroll_main.las(lage):
        return "las_av"
    return None


def indata(arende: Mapping[str, Any], v: Mapping[str, Any]) -> dict[str, Any] | None:
    """Publiceringens indata i main-läget, ur ärendets nummer och varvets egna fält och inget
    annat, eller None när något saknas eller har fel form. Versionen som slogs ihop i development
    ska vara den publicerade (ingen människa ändrade den), och varvet en rättning utanför skuggläget."""
    nummer = arende.get("nummer")
    varv = v.get("varv")
    version = v.get("version")
    if v.get("slag") != "rattning" or v.get("skugga") is True:
        return None
    if not (isinstance(nummer, str) and _ARENDE.fullmatch(nummer)):
        return None
    if not _ar_heltal(varv, storst=_STORSTA_VARV):
        return None
    if not (isinstance(version, str) and _SHA40.fullmatch(version)) or v.get("ihopslagen_version") != version:
        return None
    bas, korning, summa = v.get("bas"), v.get("kodkorning"), v.get("andring_sha256")
    if not (isinstance(bas, str) and _SHA40.fullmatch(bas)) or bas == version:
        return None
    if not (isinstance(korning, str) and _KORNING.fullmatch(korning)):
        return None
    if not (isinstance(summa, str) and _SHA64.fullmatch(summa)):
        return None
    andringsbegaran = v.get("andringsbegaran")
    if not _ar_heltal(andringsbegaran, storst=_STORSTA_NUMMER):
        return None
    return {"arendenummer": nummer, "varv": int(varv), "bas": bas, "kodkorning": korning,
            "andring_sha256": summa, "commit": version, "nummer": int(andringsbegaran)}
