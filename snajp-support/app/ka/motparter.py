"""Dirigentens tre motparter som gränssnitt (planen 2026-12-04, del L9).

Allt som talar med en tjänst utanför Snajp går genom de här gränssnitten:

  * ``Claude``: startar en kodande session och en granskande session, och läser deras
    utfall i fast form (L6, L7). Den kodande sessionen får bara underlaget och
    ärendenumret, granskaren bara ändringsbegäran: aldrig kundens text eller data.
  * ``GitHub``: läser en ändringsbegärans läge, diff och text, och slår på den
    automatiska mergen för en bestämd version (L1 till L3).
  * ``Railway``: bygger och river förhandsmiljön för ett ärende (L8).

Inga riktiga genomföranden är skrivna. De påhittade i ``pahittade.py`` används i
testerna. Den som skriver ett riktigt genomförande ska hålla sig till formen här:
dirigenten litar bara på det som står i fälten, och ingen agents fria text räcker
för att släppa något.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Protocol


@dataclass(frozen=True)
class Kodning:
    """Den kodande sessionens läge."""

    lage: Literal["pagar", "klar", "fel"]
    andringsbegaran: int | None = None


@dataclass(frozen=True)
class Granskning:
    """Granskarens utslag i fast form. Gäller bara `version` (commitens hash)."""

    beslut: Literal["vantar", "ja", "nej"]
    version: str | None = None
    #: Nycklar till bilderna i Snajps lagring, aldrig bilderna själva och aldrig på GitHub.
    bilder: tuple[str, ...] = ()
    #: Vyerna bilderna täcker (vyregistrets nycklar).
    vyer: tuple[str, ...] = ()
    #: Fasta koder för vad som fällde, aldrig fri text.
    skal: tuple[str, ...] = ()


@dataclass(frozen=True)
class Andring:
    """En ändringsbegärans läge hos GitHub."""

    version: str
    kontroller: Literal["vantar", "grona", "roda"]
    oppen: bool = True
    ihopslagen: bool = False
    #: Vyerna som filerna i ändringen rör (fast tabell från komponent till vy).
    vyer: tuple[str, ...] = field(default=())


class Claude(Protocol):
    async def starta_kodning(
        self, *, arendenummer: str, varv: int, gren: str, slag: str, underlag: dict | None,
        granskarens_skal: tuple[str, ...] = (), aterstall: int | None = None,
    ) -> None: ...

    async def kodningens_lage(self, *, gren: str) -> Kodning: ...

    async def starta_granskning(self, *, andringsbegaran: int, version: str) -> None: ...

    async def granskningens_utslag(self, *, andringsbegaran: int) -> Granskning: ...


class GitHub(Protocol):
    async def andring(self, nummer: int) -> Andring: ...

    async def diff(self, nummer: int) -> str: ...

    async def commitrader(self, nummer: int) -> str: ...

    async def text(self, nummer: int) -> str: ...

    async def automatisk_merge(self, nummer: int, *, version: str) -> bool: ...


class Railway(Protocol):
    async def bygg_forhandsmiljo(self, *, arende_id: str, gren: str, version: str) -> None: ...

    async def forhandsmiljons_adress(self, *, arende_id: str) -> str | Literal["fel"] | None: ...

    async def riv_forhandsmiljo(self, *, arende_id: str) -> None: ...


@dataclass(frozen=True)
class Motparter:
    claude: Claude
    github: GitHub
    railway: Railway
