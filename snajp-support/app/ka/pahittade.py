"""Påhittade motparter för dirigenten (planen 2026-12-04, del L9).

Ingenting här talar med GitHub, Claude eller Railway. Motparterna håller sitt läge i
minnet och skriptas av testet (eller av ett skuggprov för hand), så att varje väg
genom tillståndsmaskinen går att köra utan konton och utan nät. Varje anrop
loggas i ``anrop``, så att ett test kan se exakt vad dirigenten bad om.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from .motparter import (
    Andring,
    Andringspaket,
    ArtefaktenHarLoptUt,
    Arbetsflodets,
    Commit,
    Granskning,
    Kodning,
    KorningSaknas,
    Motparter,
    StartenAvvisad,
    bar_numret,
    ihopslagningens_namn,
    kunskapens_namn,
    mains_namn,
    publiceringens_namn,
)

#: Den påhittade toppen på `main`, som varje kodning utgår från.
BAS = "0123456789abcdef" * 2 + "01234567"
#: Avsnitten som en påhittad kodnings text bär efter sin sammanfattning: säkerhets- och AI-frågan ur
#: huvudrepots mall, med en rad ikryssad i var (INV-PROC-001, `grind.pr_textens_brister`).
PR_AVSNITT = (
    "\n\n## Säkerhet och dataskydd\n\n"
    "- [x] Ändringen rör inte persondata, åtkomst och behörighet, hemligheter, nätverk, loggning eller beroenden.\n\n"
    "## AI-påverkan\n\n"
    "- [x] Ingen prompt, modell, modellvariabel, region, autonominivå eller AI-grind ändras.\n"
)


@dataclass
class PahittadClaude:
    """Köraren. Håller reda på startade körningar per id: en start med ett id som redan
    startats är samma körning, och ett id som aldrig startats ger `KorningSaknas`."""

    anrop: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    startade: dict[str, dict[str, Any]] = field(default_factory=dict)
    kodningar: dict[str, Kodning] = field(default_factory=dict)
    paket: dict[str, Andringspaket] = field(default_factory=dict)
    granskningar: dict[str, Granskning] = field(default_factory=dict)
    #: Nästa start (kodning eller granskning) faller med ett nätfel innan den når köraren.
    fall_nasta_start: bool = False
    #: Kodningar vars artefakt har löpt ut (90 dagar): ändringsfilen går inte att hämta.
    utgangna: set[str] = field(default_factory=set)
    #: GitHub avvisar varje start med den här statuskoden (401, 403, 404, 422): ingen körning startas.
    avvisa_starter: int | None = None

    def _starta(self, namn: str, kw: dict[str, Any]) -> bool:
        if self.avvisa_starter is not None:
            raise StartenAvvisad(self.avvisa_starter)
        if self.fall_nasta_start:
            self.fall_nasta_start = False
            raise ConnectionError("påhittat nätfel: starten nådde aldrig köraren")
        self.anrop.append((namn, kw))
        if kw["korning"] in self.startade:
            return False  # samma id: samma körning, ingen ny
        self.startade[kw["korning"]] = kw
        return True

    def _kand(self, korning: str) -> None:
        if korning not in self.startade:
            raise KorningSaknas(korning)

    async def starta_kodning(self, **kw: Any) -> None:
        if self._starta("starta_kodning", kw):
            self.kodningar.setdefault(kw["korning"], Kodning("pagar"))

    async def kodningens_lage(self, *, korning: str) -> Kodning:
        self._kand(korning)
        return self.kodningar.get(korning, Kodning("pagar"))

    async def andringen(self, *, korning: str) -> Andringspaket:
        self._kand(korning)
        if korning in self.utgangna:
            raise ArtefaktenHarLoptUt(korning)
        if korning not in self.paket:
            raise KorningSaknas(korning)
        return self.paket[korning]

    async def starta_granskning(self, **kw: Any) -> None:
        if self._starta("starta_granskning", kw):
            self.granskningar.setdefault(kw["korning"], Granskning("vantar"))

    async def granskningens_utslag(self, *, korning: str) -> Granskning:
        self._kand(korning)
        return self.granskningar.get(korning, Granskning("vantar"))


@dataclass
class PahittadGitHub:
    """Det publika repot och arbetsflödena som skriver i det. Ingen diff eller text läses här:
    grinden prövar ändringsfilen hos köraren (uppgift 1.4). Publiceringen öppnar ingen
    ändringsbegäran av sig själv; testet lägger den i `grenar` och `andringar`.

    Arbetsflödenas körningar står i `publiceringar` och `ihopslagningar`, på körningens namn: en
    start lägger in den som pågående, och testet kan låta den sluta med fel eller lyckas."""

    anrop: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    toppar: dict[str, str] = field(default_factory=lambda: {"main": BAS})
    #: Grenens öppna ändringsbegäran, som publiceringens arbetsflöde öppnat.
    grenar: dict[str, int] = field(default_factory=dict)
    #: Main-lägets gren och dess ändringsbegäran mot main, öppen eller inte (uppgift 8.2), som
    #: publiceringens arbetsflöde öppnat. Testet lägger in den.
    mot_main: dict[str, int] = field(default_factory=dict)
    andringar: dict[int, Andring] = field(default_factory=dict)
    #: Körningarna av publicera.yml och slaihop.yml, på namnet: "pagar", "klar" eller "fel".
    publiceringar: dict[str, Arbetsflodets] = field(default_factory=dict)
    ihopslagningar: dict[str, Arbetsflodets] = field(default_factory=dict)
    #: Nästa publicering faller med ett nätfel innan arbetsflödet startats.
    fall_nasta_publicering: bool = False
    #: Nästa ihopslagning faller med ett nätfel innan arbetsflödet startats.
    fall_nasta_ihopslagning: bool = False
    #: GitHub avvisar varje start av publiceringen och ihopslagningen med den här statuskoden.
    avvisa_starter: int | None = None
    #: Filerna på bas, per sökväg (grindens backendprofil läser dem hela, uppgift 5.1), och
    #: varje läsning som (sökväg, ref). Läsningarna står inte i `anrop`.
    filer: dict[str, str] = field(default_factory=dict)
    lasta_filer: list[tuple[str, str]] = field(default_factory=list)
    #: Commits på development, nyast först (människans väg, uppgift 6.4), och varje läsning som
    #: (ärendenummer, sedan). Läsningarna står inte i `anrop`.
    commits: list[Commit] = field(default_factory=list)
    lasta_commits: list[tuple[str, datetime]] = field(default_factory=list)
    #: Par (topp, version) där toppen innehåller versionen (kontrollen i main, uppgift 8.2b), och
    #: varje fråga som (topp, version). Frågorna står inte i `anrop`.
    innehall: set[tuple[str, str]] = field(default_factory=set)
    fragor_om_innehall: list[tuple[str, str]] = field(default_factory=list)

    async def innehaller(self, *, topp: str, version: str) -> bool:
        self.fragor_om_innehall.append((topp, version))
        return topp == version or (topp, version) in self.innehall

    async def commits_med_numret(self, arendenummer: str, *, sedan: datetime) -> list[Commit]:
        self.lasta_commits.append((arendenummer, sedan))
        return [c for c in self.commits if bar_numret(c.meddelande, arendenummer)]

    async def grenens_topp(self, gren: str) -> str:
        return self.toppar[gren]

    async def filens_innehall(self, sokvag: str, *, ref: str) -> str | None:
        self.lasta_filer.append((sokvag, ref))
        return self.filer.get(sokvag)

    async def oppen_andring_for_gren(self, gren: str) -> int | None:
        return self.grenar.get(gren)

    async def andring(self, nummer: int) -> Andring:
        return self.andringar[nummer]

    async def publicera(self, **kw: Any) -> None:
        if self.avvisa_starter is not None:
            raise StartenAvvisad(self.avvisa_starter)
        if self.fall_nasta_publicering:
            self.fall_nasta_publicering = False
            raise ConnectionError("påhittat nätfel: publiceringen startades aldrig")
        self.anrop.append(("publicera", kw))
        namn = (kunskapens_namn if kw.get("kunskap") else publiceringens_namn)(kw["arendenummer"], kw["varv"])
        self.publiceringar.setdefault(namn, "pagar")

    async def publiceringens_lage(self, *, arendenummer: str, varv: int, kunskap: bool = False,
                                  main: bool = False) -> Arbetsflodets:
        namn = (kunskapens_namn if kunskap else mains_namn if main else publiceringens_namn)(arendenummer, varv)
        return self.publiceringar.get(namn, "saknas")

    async def publicera_main(self, **kw: Any) -> None:
        if self.avvisa_starter is not None:
            raise StartenAvvisad(self.avvisa_starter)
        if self.fall_nasta_publicering:
            self.fall_nasta_publicering = False
            raise ConnectionError("påhittat nätfel: publiceringen startades aldrig")
        self.anrop.append(("publicera_main", kw))
        self.publiceringar.setdefault(mains_namn(kw["arendenummer"], kw["varv"]), "pagar")

    async def andring_mot_main(self, gren: str) -> int | None:
        return self.mot_main.get(gren)

    async def sla_ihop(self, nummer: int, *, version: str) -> bool:
        if self.avvisa_starter is not None:
            raise StartenAvvisad(self.avvisa_starter)
        if self.fall_nasta_ihopslagning:
            self.fall_nasta_ihopslagning = False
            raise ConnectionError("påhittat nätfel: ihopslagningen startades aldrig")
        self.anrop.append(("sla_ihop", {"nummer": nummer, "version": version}))
        andring = self.andringar.get(nummer)
        startad = bool(andring and andring.version == version and andring.oppen)
        if startad:
            self.ihopslagningar.setdefault(ihopslagningens_namn(nummer, version), "pagar")
        return startad

    async def ihopslagningens_lage(self, nummer: int, *, version: str) -> Arbetsflodets:
        return self.ihopslagningar.get(ihopslagningens_namn(nummer, version), "saknas")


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


#: En liten giltig PNG (en vit punkt), som base64: fångstens bilder i proven.
_PNG = ("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4//8/AAX+Av4N70a4AAAAAElFTkSuQmCC")


def pahittad_fangst(*, adress: str = "http://localhost:3000/dashboard", text: str = "Översikt\nSpara",
                    svar: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """En påhittad fångst i fångsttjänstens form (granskare/src/fangst.js): två bilder, sidans
    text, status per vy, inga konsolfel och de svar sidan fick."""
    return {
        "adress": adress,
        "bilder": {"bred": {"bredd": 1440, "hojd": 900, "kapad": False, "png": _PNG},
                   "telefon": {"bredd": 390, "hojd": 844, "kapad": False, "png": _PNG}},
        "text": text,
        "status": {"bred": 200, "telefon": 200},
        "konsolfel": [],
        "svar": list(svar or []),
        "nekade": [],
    }


@dataclass
class PahittadFangst:
    """Fångsttjänsten. `svar` är det varje anrop svarar: en fångst, eller ett undantag som kastas
    (`FangstenFoll` för tjänstens egna fel). None ger en påhittad fångst av den adress som bads om.
    Varje anrop loggas med adressen och biljetten, så att ett prov kan se vad dirigenten bad om."""

    svar: dict[str, Any] | BaseException | None = None
    anrop: list[dict[str, str]] = field(default_factory=list)

    async def fanga(self, *, adress: str, biljett: str) -> dict[str, Any]:
        self.anrop.append({"adress": adress, "biljett": biljett})
        if isinstance(self.svar, BaseException):
            raise self.svar
        return dict(self.svar) if self.svar is not None else pahittad_fangst(adress=adress)


def pahittade(*, fangst: PahittadFangst | None = None) -> Motparter:
    """De påhittade motparterna. Utan `fangst` finns ingen fångst, som när GRANSKARE_URL saknas."""
    return Motparter(claude=PahittadClaude(), github=PahittadGitHub(), railway=PahittadRailway(), fangst=fangst)
