"""Köraren mot GitHub Actions (planen 2026-12-13, uppgift 1.5): uppfyller `motparter.Claude`.

Dokumentationen lästes 2026-12-14 innan modulen byggdes:

  * https://docs.github.com/en/rest/actions/workflows?apiVersion=2022-11-28#create-a-workflow-dispatch-event
    (``POST /repos/{ägare}/{repo}/actions/workflows/{fil}/dispatches`` med ``ref`` och ``inputs``;
    högst 25 indata; svaret 200 bär ``workflow_run_id``, ``run_url`` och ``html_url``)
  * https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#workflow_dispatch
    (indata högst 25 egenskaper och högst 65 535 tecken)
  * https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#run-name
    (``run-name`` är körningens namn; i API:t står det i ``display_title``)
  * https://docs.github.com/en/rest/actions/workflow-runs?apiVersion=2022-11-28
    (``GET .../actions/workflows/{fil}/runs`` med ``event``, ``branch`` och ``per_page`` upp till 100;
    ``GET .../actions/runs/{id}``; körningens ``display_title``, ``status``, ``conclusion``,
    ``event``, ``head_branch``)
  * https://docs.github.com/en/rest/actions/artifacts?apiVersion=2022-11-28
    (``GET .../actions/artifacts?name=`` med ``expired``, ``size_in_bytes`` och ``workflow_run.id``;
    ``GET .../actions/artifacts/{id}/zip`` svarar 302 med ``Location``, som gäller en minut)

Kontraktet med arbetsflödena i körar-repot (uppgift 1.7 bygger dem efter det här):

  * ``koda.yml`` tar indata ``korning`` och ``uppdrag`` (uppdraget som JSON-text, formen i
    planens kontrakt). ``granska.yml`` tar ``korning``, ``bas``, ``kodkorning`` och
    ``andring_sha256``. Båda startas från körar-repots huvudgren.
  * ``run-name`` är ``korning``, så att en körning vars startsvar gått förlorat hittas på sitt
    namn. Samtidighetsgruppen är ``korning``, och arbetsflödet avslutar direkt om en artefakt
    för id:t redan finns: en omstart ger aldrig två ändringar.
  * Resultatet laddas upp som en artefakt med körningens id som namn: ``resultat.json`` och
    ``andring.patch`` (och ``kunskap.patch`` när ``kunskap_sha256`` är satt) från kodningen,
    ``utslag.json`` från granskningen. Bilderna hör inte till den artefakten.

Dirigenten läser bara de fasta fälten. Varje fält utanför kontraktet, en okänd kod eller en
kontrollsumma som inte stämmer med filen ger ``Kodning("fel")``, och ett utslag utanför den fasta
formen ger ``Granskning("vantar")``: ingenting släpps på en tvetydighet.

SKRIVEN MOT DOKUMENTATIONEN, INTE PRÖVAD MOT GITHUB. Proven (tests/ka/test_korare.py) ersätter
http-anropen.
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import re
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

import httpx

from .motparter import (
    KODNINGENS_KODER,
    Andringspaket,
    Granskning,
    Kodning,
    KorningSaknas,
    filer_i_diff,
    las_utslag,
    vyer_for_filer,
)

#: Hur länge ett anrop till GitHub får ta.
_TIDSTAK = httpx.Timeout(30.0, connect=10.0)
KODA = "koda.yml"
GRANSKA = "granska.yml"
#: En startad körning som ännu inte syns hos GitHub räknas som pågående så här länge efter
#: starten. Först därefter räknas den som aldrig startad, och dirigenten gör om starten.
SYNLIGHETSFRIST = timedelta(minutes=3)
#: Dokumentationens tak för ett arbetsflödes indata.
STORSTA_ANTAL_INDATA = 25
STORSTA_INDATA_TECKEN = 65_535
#: Största artefakt som hämtas, packad och uppackad. Bilderna ligger i en egen artefakt.
STORSTA_ARTEFAKT = 20 * 1024 * 1024
#: Filerna som läses ur artefakten. Allt annat i den lämnas olästa.
_ARTEFAKTENS_FILER = ("resultat.json", "andring.patch", "kunskap.patch", "utslag.json")
#: Fälten i `resultat.json` (planens kontrakt). Varken fler eller färre.
RESULTATETS_FALT = frozenset({
    "korning", "utfall", "kod", "rubrik", "text", "commitrad", "andring_sha256", "kunskap_sha256", "prov",
    "kostnad_usd", "steg",
})
#: Statusar där körningen ännu inte är avslutad. Allt annat än `completed` räknas som pågående.
_AVSLUTAD = "completed"

_KORNINGS_ID = re.compile(r"[0-9a-f]{32}")
_COMMIT = re.compile(r"[0-9a-f]{40}")
_SHA256 = re.compile(r"[0-9a-f]{64}")


def _nu() -> datetime:
    return datetime.now(timezone.utc)


def _summa(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _ar_tal(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _giltigt_prov(prov: Any) -> bool:
    """`prov` är ett objekt från provets namn till `{"utfall", "korda"}`. Utfallet bedöms inte
    här: granskningens första maskin kör proven själv (uppgift 1.7)."""
    if prov is None:
        return True
    if not isinstance(prov, dict) or len(prov) > 20:
        return False
    for namn, utfall in prov.items():
        if not isinstance(namn, str) or len(namn) > 64 or not isinstance(utfall, dict):
            return False
        if set(utfall) - {"utfall", "korda"} or utfall.get("utfall") not in ("ok", "fel"):
            return False
        korda = utfall.get("korda", 0)
        if not isinstance(korda, int) or isinstance(korda, bool) or korda < 0:
            return False
    return True


def _text(x: Any, tak: int, *, kravs: bool) -> bool:
    if x is None:
        return not kravs
    return isinstance(x, str) and len(x) <= tak and (bool(x.strip()) or not kravs)


def tolka_resultat(filer: dict[str, bytes], *, korning: str, ore_per_usd: int) -> tuple[Kodning, dict[str, Any] | None]:
    """Kodningens utfall ur artefaktens filer. Ger `(Kodning, resultatet)`, där resultatet bara
    finns när en giltig ändring lämnats. Allt utanför kontraktet ger `Kodning("fel")` utan kod
    och utan kostnad: körningen räknas då som död (uppgift 1.9 räknar den med hela taket)."""
    fel = (Kodning("fel"), None)
    try:
        data = json.loads(filer["resultat.json"].decode("utf-8"))
    except (KeyError, UnicodeDecodeError, ValueError):
        return fel
    if not isinstance(data, dict) or set(data) != RESULTATETS_FALT or data["korning"] != korning:
        return fel
    utfall, kod = data["utfall"], data["kod"]
    if utfall not in ("andring", "ingen_andring", "fel") or (kod is not None and kod not in KODNINGENS_KODER):
        return fel
    if not _ar_tal(data["kostnad_usd"]) or not 0 <= data["kostnad_usd"] <= 10_000:
        return fel
    if not isinstance(data["steg"], int) or isinstance(data["steg"], bool) or data["steg"] < 0:
        return fel
    if not _giltigt_prov(data["prov"]):
        return fel
    for namn in ("andring_sha256", "kunskap_sha256"):
        if data[namn] is not None and not (isinstance(data[namn], str) and _SHA256.fullmatch(data[namn])):
            return fel
    andring = utfall == "andring"
    if not (_text(data["rubrik"], 200, kravs=andring) and _text(data["commitrad"], 200, kravs=andring)
            and _text(data["text"], 20_000, kravs=andring)):
        return fel
    # Kostnaden avrundas uppåt, så att taken aldrig räknar för lågt.
    kostnad_ore = math.ceil(data["kostnad_usd"] * ore_per_usd)
    if not andring:
        # Agenten avstod (med en av kontraktets koder) eller föll utan kod. Ingen ändringsfil räknas.
        if data["andring_sha256"] is not None:
            return fel
        return Kodning("fel", kostnad_ore=kostnad_ore, kod=kod), None
    patch = filer.get("andring.patch")
    if kod is not None or not patch or data["andring_sha256"] is None or _summa(patch) != data["andring_sha256"]:
        return fel
    try:
        patch.decode("utf-8")
    except UnicodeDecodeError:
        return fel
    if data["kunskap_sha256"] is not None:
        kunskap = filer.get("kunskap.patch")
        if not kunskap or _summa(kunskap) != data["kunskap_sha256"]:
            return fel
    return Kodning("klar", andring_sha256=data["andring_sha256"], kostnad_ore=kostnad_ore), data


def packa_upp(innehall: bytes) -> dict[str, bytes] | None:
    """Artefaktens kända filer ur zip-arkivet, eller None för ett trasigt eller för stort arkiv."""
    try:
        with zipfile.ZipFile(io.BytesIO(innehall)) as z:
            ut: dict[str, bytes] = {}
            totalt = 0
            for info in z.infolist():
                if info.filename not in _ARTEFAKTENS_FILER:
                    continue
                totalt += info.file_size
                if totalt > STORSTA_ARTEFAKT:
                    return None
                data = z.read(info)
                if len(data) != info.file_size:
                    return None
                ut[info.filename] = data
            return ut
    except (zipfile.BadZipFile, OSError, ValueError, RuntimeError):
        return None


@dataclass
class ActionsKorare:
    """Startar `koda.yml` och `granska.yml` i det privata körar-repot med körningens id som
    indata, läser körningens läge och slutsats, och hämtar artefakten med id:t som namn.

    `repo` är körar-repot ("ägare/namn") och `nyckel` dirigentens nyckel, som får starta och
    läsa arbetsflöden där. Nyckeln skickas bara till GitHubs API, aldrig till lagringsadressen
    som en artefakt hämtas från."""

    repo: str
    nyckel: str
    transport: httpx.AsyncBaseTransport | None = None
    #: Körar-repots huvudgren, den enda arbetsflödena startas från och körningar läses ur.
    gren: str = "main"
    bas: str = "https://api.github.com"
    #: Uppdragets tak (planens kontrakt: 150 steg och 14 dollar, ungefär 150 kronor).
    tak_steg: int = 150
    tak_kostnad_usd: float = 14
    #: Omräkningen från agentens kostnad i dollar till öre. Satt högt, så att taken räknar för
    #: mycket hellre än för lite.
    ore_per_usd: int = 1100
    nu: Callable[[], datetime] = _nu
    #: När varje körning startades härifrån (för synlighetsfristen) och körningens id hos GitHub
    #: när startsvaret bar det. Bara i minnet: efter en omstart hittas körningen på sitt namn.
    _startade: dict[str, datetime] = field(default_factory=dict, repr=False)
    _korningsid: dict[str, int] = field(default_factory=dict, repr=False)
    #: Artefakter från lyckade körningar ändras aldrig, och hämtas därför en gång.
    _artefakter: dict[str, dict[str, bytes]] = field(default_factory=dict, repr=False)

    # -- Anropen --------------------------------------------------------------------------

    async def _anrop(self, metod: str, vag: str, **kw: Any) -> httpx.Response:
        async with httpx.AsyncClient(timeout=_TIDSTAK, transport=self.transport) as klient:
            return await klient.request(
                metod, f"{self.bas}/repos/{self.repo}{vag}",
                headers={"Authorization": f"Bearer {self.nyckel}", "Accept": "application/vnd.github+json",
                         "X-GitHub-Api-Version": "2022-11-28"},
                **kw,
            )

    async def _las(self, vag: str, **kw: Any) -> Any:
        svar = await self._anrop("GET", vag, **kw)
        svar.raise_for_status()
        return svar.json()

    def _kontrollera_repo(self) -> None:
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", self.repo or ""):
            raise ValueError("Körar-repot saknas eller är inte ägare/namn.")

    # -- Körningarna ----------------------------------------------------------------------

    async def _korningar(self, fil: str, korning: str) -> list[dict[str, Any]]:
        """Körningarna av `fil` med namnet `korning`, startade genom API:t från huvudgrenen."""
        data = await self._las(f"/actions/workflows/{fil}/runs",
                               params={"event": "workflow_dispatch", "branch": self.gren, "per_page": 100,
                                       "exclude_pull_requests": "true"})
        korningar = [k for k in (data.get("workflow_runs") or []) if self._ar_var(k, korning)]
        if not korningar and korning in self._korningsid:
            # Listan kan ligga efter: fråga efter körningen som startsvaret namngav.
            svar = await self._anrop("GET", f"/actions/runs/{self._korningsid[korning]}")
            if svar.status_code != 404:
                svar.raise_for_status()
                if self._ar_var(svar.json(), korning):
                    korningar = [svar.json()]
        return korningar

    def _ar_var(self, k: Any, korning: str) -> bool:
        return (isinstance(k, dict) and k.get("display_title") == korning and k.get("head_branch") == self.gren
                and k.get("event") == "workflow_dispatch")

    async def _starta(self, fil: str, korning: str, indata: dict[str, str]) -> None:
        self._kontrollera_repo()
        if not _KORNINGS_ID.fullmatch(korning or ""):
            raise ValueError("Körningens id ska vara 32 hexadecimala tecken.")
        if len(indata) > STORSTA_ANTAL_INDATA or sum(len(k) + len(v) for k, v in indata.items()) > STORSTA_INDATA_TECKEN:
            raise ValueError("Arbetsflödets indata är för stora.")
        if await self._korningar(fil, korning):
            return  # samma id: samma körning, ingen ny
        # Tiden skrivs före anropet: går svaret förlorat räknas körningen ändå som pågående i
        # synlighetsfristen, i stället för att startas en gång till direkt. Varje start får sin
        # egen frist: en omstart efter fristen räknas från omstarten, inte från första starten.
        self._startade[korning] = self.nu()
        svar = await self._anrop("POST", f"/actions/workflows/{fil}/dispatches",
                                 json={"ref": self.gren, "inputs": indata})
        svar.raise_for_status()
        try:
            korningsid = svar.json().get("workflow_run_id")
        except ValueError:
            korningsid = None
        if isinstance(korningsid, int) and not isinstance(korningsid, bool):
            self._korningsid[korning] = korningsid

    async def _artefakt(self, korning: str, lyckade: set[int]) -> dict[str, bytes] | None:
        """Artefakten med körningens id som namn, från en av de lyckade körningarna."""
        if korning in self._artefakter:
            return self._artefakter[korning]
        data = await self._las("/actions/artifacts", params={"name": korning, "per_page": 100})
        artefakt = next((a for a in (data.get("artifacts") or []) if isinstance(a, dict)
                         and a.get("name") == korning and a.get("expired") is False
                         and (a.get("workflow_run") or {}).get("id") in lyckade), None)
        if artefakt is None or not isinstance(artefakt.get("id"), int):
            return None
        storlek = artefakt.get("size_in_bytes")
        if not isinstance(storlek, int) or storlek > STORSTA_ARTEFAKT:
            return None
        svar = await self._anrop("GET", f"/actions/artifacts/{artefakt['id']}/zip")
        adress = svar.headers.get("location", "")
        if svar.status_code != 302 or not adress.startswith("https://"):
            return None
        # Lagringsadressen är förhandssignerad: den hämtas utan dirigentens nyckel.
        async with httpx.AsyncClient(timeout=_TIDSTAK, transport=self.transport, follow_redirects=True) as klient:
            hamtad = await klient.get(adress)
        if hamtad.status_code != 200 or len(hamtad.content) > STORSTA_ARTEFAKT:
            return None
        filer = packa_upp(hamtad.content)
        if filer is not None:
            self._artefakter[korning] = filer
        return filer

    async def _lage(self, fil: str, korning: str) -> tuple[str, dict[str, bytes] | None]:
        """("pagar" | "fel" | "klar", filerna). Kastar `KorningSaknas` när ingen körning syns
        och synlighetsfristen har gått ut (eller körningen aldrig startats härifrån)."""
        if korning in self._artefakter:
            return "klar", self._artefakter[korning]
        korningar = await self._korningar(fil, korning)
        if not korningar:
            startad = self._startade.get(korning)
            if startad is not None and self.nu() - startad <= SYNLIGHETSFRIST:
                return "pagar", None
            raise KorningSaknas(korning)
        if any(k.get("status") != _AVSLUTAD for k in korningar):
            return "pagar", None
        lyckade = {k["id"] for k in korningar if k.get("conclusion") == "success" and isinstance(k.get("id"), int)}
        if not lyckade:
            return "fel", None
        filer = await self._artefakt(korning, lyckade)
        return ("klar", filer) if filer is not None else ("fel", None)

    # -- Claude ---------------------------------------------------------------------------

    async def starta_kodning(self, *, korning: str, arendenummer: str, varv: int, bas: str,
                             underlag: dict, granskarens_skal: tuple[str, ...] = ()) -> None:
        if not _COMMIT.fullmatch(bas or ""):
            raise ValueError("Basen ska vara en commits hash, 40 tecken.")
        # Planens kontrakt för `uppdrag.json`: bara id:n, basen och det tvättade underlaget.
        uppdrag = {
            "korning": korning, "arende": arendenummer, "varv": int(varv), "bas": bas, "underlag": underlag,
            "svarspaket": None, "granskarens_skal": list(granskarens_skal),
            "tak": {"steg": self.tak_steg, "kostnad_usd": self.tak_kostnad_usd},
        }
        await self._starta(KODA, korning, {"korning": korning,
                                           "uppdrag": json.dumps(uppdrag, ensure_ascii=False)})

    async def kodningens_lage(self, *, korning: str) -> Kodning:
        lage, filer = await self._lage(KODA, korning)
        if lage == "pagar":
            return Kodning("pagar")
        if filer is None:
            return Kodning("fel")
        return tolka_resultat(filer, korning=korning, ore_per_usd=self.ore_per_usd)[0]

    async def andringen(self, *, korning: str) -> Andringspaket:
        """Ändringsfilen och de tre fria texterna. Kastar `KorningSaknas` så länge ingen giltig
        ändring finns: grindens tidsgräns tar över om den aldrig kommer."""
        lage, filer = await self._lage(KODA, korning)
        resultat = tolka_resultat(filer, korning=korning, ore_per_usd=self.ore_per_usd)[1] if filer else None
        if lage != "klar" or filer is None or resultat is None:
            raise KorningSaknas(korning)
        diff = filer["andring.patch"].decode("utf-8")
        return Andringspaket(
            diff=diff, commitrad=resultat["commitrad"], rubrik=resultat["rubrik"], text=resultat["text"],
            vyer=vyer_for_filer(filer_i_diff(diff)), sha256=resultat["andring_sha256"],
        )

    async def starta_granskning(self, *, korning: str, bas: str, kodkorning: str, andring_sha256: str) -> None:
        if not _COMMIT.fullmatch(bas or "") or not _KORNINGS_ID.fullmatch(kodkorning or "") \
                or not _SHA256.fullmatch(andring_sha256 or ""):
            raise ValueError("Granskningen tar bara basens hash, kodningens id och kontrollsumman.")
        await self._starta(GRANSKA, korning, {"korning": korning, "bas": bas, "kodkorning": kodkorning,
                                              "andring_sha256": andring_sha256})

    async def granskningens_utslag(self, *, korning: str) -> Granskning:
        lage, filer = await self._lage(GRANSKA, korning)
        if lage != "klar" or filer is None or "utslag.json" not in filer:
            return Granskning("vantar")
        try:
            data = json.loads(filer["utslag.json"].decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return Granskning("vantar")
        return las_utslag(data)
