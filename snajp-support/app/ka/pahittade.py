"""Påhittade motparter för dirigenten (planen 2026-12-04, del L9).

Ingenting här talar med GitHub, Claude eller Railway. Motparterna håller sitt läge i
minnet och skriptas av testet (eller av ett skuggprov för hand), så att varje väg
genom tillståndsmaskinen går att köra utan konton och utan nät. Varje anrop
loggas i ``anrop``, så att ett test kan se exakt vad dirigenten bad om.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .motparter import Andring, Granskning, Kodning, Motparter


@dataclass
class PahittadClaude:
    anrop: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    kodningar: dict[str, Kodning] = field(default_factory=dict)
    granskningar: dict[int, Granskning] = field(default_factory=dict)

    async def starta_kodning(self, **kw: Any) -> None:
        self.anrop.append(("starta_kodning", kw))
        self.kodningar[kw["gren"]] = Kodning("pagar")

    async def kodningens_lage(self, *, gren: str) -> Kodning:
        return self.kodningar.get(gren, Kodning("pagar"))

    async def starta_granskning(self, **kw: Any) -> None:
        self.anrop.append(("starta_granskning", kw))
        self.granskningar[kw["andringsbegaran"]] = Granskning("vantar")

    async def granskningens_utslag(self, *, andringsbegaran: int) -> Granskning:
        return self.granskningar.get(andringsbegaran, Granskning("vantar"))


@dataclass
class PahittadGitHub:
    anrop: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    andringar: dict[int, Andring] = field(default_factory=dict)
    diffar: dict[int, str] = field(default_factory=dict)
    commits: dict[int, str] = field(default_factory=dict)
    texter: dict[int, str] = field(default_factory=dict)

    async def andring(self, nummer: int) -> Andring:
        return self.andringar[nummer]

    async def diff(self, nummer: int) -> str:
        return self.diffar.get(nummer, "")

    async def commitrader(self, nummer: int) -> str:
        return self.commits.get(nummer, "")

    async def text(self, nummer: int) -> str:
        return self.texter.get(nummer, "")

    async def automatisk_merge(self, nummer: int, *, version: str) -> bool:
        self.anrop.append(("automatisk_merge", {"nummer": nummer, "version": version}))
        andring = self.andringar.get(nummer)
        return bool(andring and andring.version == version and andring.oppen)


@dataclass
class PahittadRailway:
    anrop: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    adresser: dict[str, str] = field(default_factory=dict)

    async def bygg_forhandsmiljo(self, **kw: Any) -> None:
        self.anrop.append(("bygg_forhandsmiljo", kw))

    async def forhandsmiljons_adress(self, *, arende_id: str) -> str | None:
        return self.adresser.get(arende_id)

    async def riv_forhandsmiljo(self, **kw: Any) -> None:
        self.anrop.append(("riv_forhandsmiljo", kw))
        self.adresser.pop(kw["arende_id"], None)


def pahittade() -> Motparter:
    return Motparter(claude=PahittadClaude(), github=PahittadGitHub(), railway=PahittadRailway())
