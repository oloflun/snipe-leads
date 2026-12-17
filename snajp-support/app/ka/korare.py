"""Köraren mot GitHub Actions (planen 2026-12-13, uppgift 1.5): uppfyller `motparter.Claude`.

Dokumentationen lästes 2026-12-14 innan modulen byggdes:

  * https://docs.github.com/en/rest/actions/workflows?apiVersion=2022-11-28#create-a-workflow-dispatch-event
    (``POST /repos/{ägare}/{repo}/actions/workflows/{fil}/dispatches`` med ``ref`` och ``inputs``;
    högst 25 indata), och GitHubs ändringslogg 2026-02-19
    (https://github.blog/changelog/2026-02-19-workflow-dispatch-api-now-returns-run-ids): med
    ``return_run_details`` svarar API:t 200 med ``workflow_run_id``, utan den 204 utan kropp
    (``motparter.skicka_start``)
  * https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#workflow_dispatch
    (indata högst 25 egenskaper och högst 65 535 tecken)
  * https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#run-name
    (``run-name`` är körningens namn; i API:t står det i ``display_title``)
  * https://docs.github.com/en/rest/actions/workflow-runs?apiVersion=2022-11-28
    (``GET .../actions/workflows/{fil}/runs`` med ``event``, ``branch``, ``per_page`` upp till 100 och
    ``page``; ``GET .../actions/runs/{id}``; körningens ``display_title``, ``status``, ``conclusion``,
    ``event``, ``head_branch``)
  * https://docs.github.com/en/rest/actions/artifacts?apiVersion=2022-11-28
    (``GET .../actions/artifacts?name=`` med ``expired``, ``size_in_bytes`` och ``workflow_run.id``;
    ``GET .../actions/artifacts/{id}/zip`` svarar 302 med ``Location``, som gäller en minut)

Kontraktet med arbetsflödena står i körar-repots kontraktsfil, och en kopia ligger i
tests/ka/fixtures/korar_kontrakt.json. Proven i tests/ka/test_korar_kontrakt.py fäller varje indata,
körningsnamn, artefaktnamn eller fil här som inte står i den. Arbetsflödenas namn gäller.

  * ``koda.yml`` tar indata ``korning`` och ``uppdrag`` (uppdraget som JSON-text, formen i
    planens kontrakt). ``granska.yml`` tar ``korning``, ``bas``, ``kodkorning`` och
    ``andring_sha256``. Båda startas från körar-repots huvudgren.
  * ``run-name`` är ``korning``, så att en körning vars startsvar gått förlorat hittas på sitt
    namn. Samtidighetsgruppen är ``korning``, och arbetsflödet avslutar direkt om en artefakt
    för id:t redan finns: en omstart ger aldrig två ändringar.
  * Kodningens artefakt heter ``kodning-<korning>`` och bär ``resultat.json`` och ``andring.patch``
    och, med kontraktets version 3, ``kunskap.patch`` när resultatet uppger ``kunskap_sha256``
    (uppgift 5.5; uppdraget och bilderna läses inte här). Granskningens heter ``granskning-<korning>``
    och bär ``utslag.json``. Artefakterna sparas i 90 dagar.

Körningen letas på sitt namn i listan över arbetsflödets körningar, högst `STORSTA_SIDOR` sidor.
En äldre kodning (en återställning veckor senare) hittas på sin artefakts namn och körningen som
artefakten pekar på. Har artefakten löpt ut kastas `ArtefaktenHarLoptUt`: filen finns inte längre,
och dirigenten lämnar återställningen till en människa.

Dirigenten läser bara de fasta fälten. Varje fält utanför kontraktet, en okänd kod eller en
kontrollsumma som inte stämmer med filen ger ``Kodning("fel")``, och ett utslag utanför den fasta
formen ger ``Granskning("fel")``: ingenting släpps på en tvetydighet, och dirigenten eskalerar i
stället för att vänta ut lägets gräns. Ett tillfälligt fel när artefakten hämtas (ett annat svar än
adressen till filen, en hämtning som föll) kastas, så att nästa runda försöker igen. En ändring där något prov
har ett annat utfall än ok, eller noll körda, är en fallen kodning (planens kontrakt för
``resultat.json``): en testkörning som aldrig startade får aldrig se grön ut.

SKRIVEN MOT DOKUMENTATIONEN, INTE PRÖVAD MOT GITHUB. Proven (tests/ka/test_korare.py) ersätter
http-anropen.
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import re
import tempfile
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import IO, Any, Callable

import httpx

from .motparter import (
    KODNINGENS_KODER,
    STORSTA_ANTAL_INDATA,
    STORSTA_INDATA_TECKEN,
    SYNLIGHETSFRIST,
    Andringspaket,
    ArtefaktenHarLoptUt,
    Granskning,
    Kodning,
    KorningSaknas,
    StartenAvvisad,
    ar_korningen,
    filer_i_diff,
    korningarnas_lage,
    las_utslag,
    skicka_start,
    sok_korningar,
    vyer_for_filer,
)

__all__ = ["ActionsKorare", "SYNLIGHETSFRIST", "STORSTA_ANTAL_INDATA", "STORSTA_INDATA_TECKEN"]

#: Hur länge ett anrop till GitHub får ta.
_TIDSTAK = httpx.Timeout(30.0, connect=10.0)
KODA = "koda.yml"
GRANSKA = "granska.yml"
#: Artefakternas namn och filerna som läses ur dem (kontraktet). Allt annat i artefakten lämnas
#: oläst, även en fil som råkar ligga där.
KODNINGENS_ARTEFAKT = "kodning-{korning}"
GRANSKNINGENS_ARTEFAKT = "granskning-{korning}"
KODNINGENS_FILER: tuple[str, ...] = ("resultat.json", "andring.patch", "kunskap.patch")
GRANSKNINGENS_FILER: tuple[str, ...] = ("utslag.json",)
#: Så länge artefakterna sparas (kontraktets `artefakternas_dagar`, arbetsflödenas retention-days).
ARTEFAKTERNAS_DAGAR = 90
#: Uppdragets största storlek i byte (utf-8). Köraren bär uppdraget i miljövariabeln UPPDRAG
#: (koda.yml), och Linux tar högst 131 072 byte per sträng i miljön, namnet medräknat. GitHubs tak
#: räknas i tecken, och ett tecken som å är två byte: taket lämnar god marginal under Linux.
UPPDRAGETS_TAK_BYTE = 100_000
#: Största mängd som packas upp ur en artefakt: filerna som läses (`KODNINGENS_FILER`,
#: `GRANSKNINGENS_FILER`). Bilderna läses inte.
STORSTA_ARTEFAKT = 20 * 1024 * 1024
#: Största packade artefakt som hämtas. Kodningens artefakt bär också bilderna (koda.yml laddar upp
#: ka/bilder/ i samma artefakt), som köraren aldrig läser men som räknas i storleken. Hämtningen
#: skrivs till en tillfällig fil, inte i minnet.
STORSTA_PACKADE_ARTEFAKT = 1024 * 1024 * 1024
#: Hämtningen hålls i minnet upp till så här mycket, sedan i en tillfällig fil.
_I_MINNET = 8 * 1024 * 1024
#: Fälten i `resultat.json` (planens kontrakt). Varken fler eller färre.
RESULTATETS_FALT = frozenset({
    "korning", "utfall", "kod", "rubrik", "text", "commitrad", "andring_sha256", "kunskap_sha256", "prov",
    "kostnad_usd", "steg",
})
RESULTATETS_UTFALL: tuple[str, ...] = ("andring", "ingen_andring", "fel")
#: Proven i resultatet och fälten var och en bär (kontraktet). Varken fler eller färre.
PROVETS_FALT: dict[str, tuple[str, ...]] = {
    "npm_test": ("utfall", "korda"),
    "typkontroll": ("utfall",),
    "invarianter": ("utfall", "korda"),
}
PROVUTFALL: tuple[str, ...] = ("ok", "fel", "ej_kort")

_KORNINGS_ID = re.compile(r"[0-9a-f]{32}")
_COMMIT = re.compile(r"[0-9a-f]{40}")
_SHA256 = re.compile(r"[0-9a-f]{64}")


def _med_svarspaket(uppdrag: dict[str, Any], svarspaket: dict[str, Any], *, tak: int,
                    tak_byte: int = UPPDRAGETS_TAK_BYTE) -> str:
    """Uppdraget som text, med så mycket av svarspaketet som ryms i arbetsflödets indata.

    GitHub tar högst 65 535 tecken indata (`tak`, i tecken), och köraren bär uppdraget i en
    miljövariabel som räknas i byte (`tak_byte`, utf-8). Ryms inte hela paketet i båda tas svar
    bort bakifrån, så att sidans första anrop följer med. Ryms inte ens paketet utan svar blir
    fältet `null`: ett för stort paket hindrar aldrig starten."""
    svar = svarspaket.get("svar") if isinstance(svarspaket.get("svar"), list) else []

    def text(antal: int) -> str:
        return json.dumps({**uppdrag, "svarspaket": {**svarspaket, "svar": svar[:antal]}}, ensure_ascii=False)

    def ryms(t: str) -> bool:
        return len(t) <= tak and len(t.encode("utf-8")) <= tak_byte

    if ryms(text(len(svar))):
        return text(len(svar))
    if not ryms(text(0)):
        return json.dumps(uppdrag, ensure_ascii=False)
    ryms_ja, ryms_inte = 0, len(svar)
    while ryms_inte - ryms_ja > 1:
        mitt = (ryms_ja + ryms_inte) // 2
        if ryms(text(mitt)):
            ryms_ja = mitt
        else:
            ryms_inte = mitt
    return text(ryms_ja)


def _nu() -> datetime:
    return datetime.now(timezone.utc)


def _summa(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _ar_tal(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _ar_heltal(x: Any) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def _giltigt_prov(prov: Any) -> bool:
    """`prov` har exakt kontraktets prov, vart och ett med exakt sina fält, ett av kontraktets
    utfall och ett antal körda som är ett heltal, noll eller mer."""
    if not isinstance(prov, dict) or set(prov) != set(PROVETS_FALT):
        return False
    for namn, falt in PROVETS_FALT.items():
        utfall = prov[namn]
        if not isinstance(utfall, dict) or set(utfall) != set(falt) or utfall["utfall"] not in PROVUTFALL:
            return False
        if "korda" in falt and not (_ar_heltal(utfall["korda"]) and utfall["korda"] >= 0):
            return False
    return True


def _proven_gick(prov: dict[str, Any]) -> bool:
    """Gick varje prov? Utfallet ok, och för ett prov som räknar körda minst ett kört: ett prov
    med noll körda räknas som fallet (planens kontrakt för `resultat.json`)."""
    return all(p["utfall"] == "ok" and ("korda" not in p or p["korda"] > 0) for p in prov.values())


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
    if utfall not in RESULTATETS_UTFALL or (kod is not None and kod not in KODNINGENS_KODER):
        return fel
    if not _ar_tal(data["kostnad_usd"]) or not 0 <= data["kostnad_usd"] <= 10_000:
        return fel
    if not _ar_heltal(data["steg"]) or data["steg"] < 0:
        return fel
    if not _giltigt_prov(data["prov"]):
        return fel
    for namn in ("andring_sha256", "kunskap_sha256"):
        if data[namn] is not None and not (isinstance(data[namn], str) and _SHA256.fullmatch(data[namn])):
            return fel
    andring = utfall == "andring"
    # Kunskapsfilen (kontraktets version 3, uppgift 5.5): bara bredvid en ändring, och bara när
    # resultatet uppger dess kontrollsumma. Filen ska då finnas, vara utf-8, inte vara tom och stämma
    # med summan. Utan summa läses ingen kunskapsfil, också om en fil ligger i artefakten.
    if data["kunskap_sha256"] is not None:
        kunskap = filer.get("kunskap.patch")
        if not andring or not kunskap or _summa(kunskap) != data["kunskap_sha256"]:
            return fel
        try:
            kunskap.decode("utf-8")
        except UnicodeDecodeError:
            return fel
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
    if not _proven_gick(data["prov"]):
        # En ändring vars prov inte gick, eller aldrig kördes, är ingen ändring: en fallen
        # kodning utan kod, som får ett nytt försök och sedan går till en människa. Kostnaden
        # är känd ur resultatet och räknas som den är.
        return Kodning("fel", kostnad_ore=kostnad_ore), None
    return Kodning("klar", andring_sha256=data["andring_sha256"], kostnad_ore=kostnad_ore), data


def packa_upp(innehall: bytes | IO[bytes], filer: tuple[str, ...]) -> dict[str, bytes] | None:
    """Artefaktens filer ur zip-arkivet (som byte eller en öppen fil), bara de som står i `filer`,
    eller None för ett trasigt arkiv eller för stora filer."""
    try:
        with zipfile.ZipFile(io.BytesIO(innehall) if isinstance(innehall, bytes) else innehall) as z:
            ut: dict[str, bytes] = {}
            totalt = 0
            for info in z.infolist():
                if info.filename not in filer:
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


def _kasta_tillfalligt(svar: httpx.Response, vad: str) -> None:
    """Kastar `httpx.HTTPStatusError` för ett svar som inte var det väntade: rundan avbryts för
    ärendet, och nästa runda försöker igen."""
    raise httpx.HTTPStatusError(f"Oväntat svar {svar.status_code} när {vad} hämtades.", request=svar.request,
                                response=svar)


@dataclass
class ActionsKorare:
    """Startar `koda.yml` och `granska.yml` i det privata körar-repot med körningens id som
    indata, läser körningens läge och slutsats, och hämtar artefakten med kontraktets namn.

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
        """Körningarna av `fil` med namnet `korning`, startade genom API:t från huvudgrenen.
        Högst `STORSTA_SIDOR` sidor läses."""

        async def las_sida(sida: int) -> Any:
            return await self._las(f"/actions/workflows/{fil}/runs",
                                   params={"event": "workflow_dispatch", "branch": self.gren, "per_page": 100,
                                           "page": sida, "exclude_pull_requests": "true"})

        korningar = await sok_korningar(las_sida, korning, self.gren)
        if not korningar and korning in self._korningsid:
            # Listan kan ligga efter: fråga efter körningen som startsvaret namngav.
            korningar = [k for k in [await self._korningen(self._korningsid[korning])] if self._ar_var(k, korning)]
        return korningar

    async def _korningen(self, korningsid: int) -> dict[str, Any] | None:
        svar = await self._anrop("GET", f"/actions/runs/{int(korningsid)}")
        if svar.status_code == 404:
            return None
        svar.raise_for_status()
        return svar.json()

    def _ar_var(self, k: Any, korning: str) -> bool:
        return ar_korningen(k, korning, self.gren)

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

        async def post(kropp: dict[str, Any]) -> httpx.Response:
            return await self._anrop("POST", f"/actions/workflows/{fil}/dispatches", json=kropp)

        try:
            korningsid = await skicka_start(post, self.gren, indata)
        except StartenAvvisad:
            # Ingen körning startades: inget att vänta på i synlighetsfristen.
            self._startade.pop(korning, None)
            raise
        if korningsid is not None:
            self._korningsid[korning] = korningsid

    async def _artefakt(self, korning: str, namn: str, filer: tuple[str, ...],
                        lyckade: set[int] | None) -> dict[str, bytes] | None:
        """Artefakten `namn` (kontraktets namn, med körningens id), bara dess `filer`.

        Med `lyckade` gäller bara en artefakt från en av de körningarna. Utan (körningen syns
        inte bland listans sidor) prövas körningen artefakten pekar på: den ska vara vår och ha
        lyckats. Kastar `ArtefaktenHarLoptUt` när artefakten finns men har löpt ut."""
        if korning in self._artefakter:
            return self._artefakter[korning]
        data = await self._las("/actions/artifacts", params={"name": namn, "per_page": 100})
        artefakter = [a for a in (data.get("artifacts") or []) if isinstance(a, dict) and a.get("name") == namn
                      and isinstance(a.get("id"), int) and isinstance((a.get("workflow_run") or {}).get("id"), int)]
        if lyckade is not None:
            artefakter = [a for a in artefakter if a["workflow_run"]["id"] in lyckade]
        else:
            artefakter = [a for a in artefakter if (a["workflow_run"].get("head_branch") or self.gren) == self.gren]
        giltig = None
        for a in artefakter:
            if a.get("expired") is not False:
                continue
            if lyckade is None:
                k = await self._korningen(a["workflow_run"]["id"])
                if not self._ar_var(k, korning) or k.get("status") != "completed" or k.get("conclusion") != "success":
                    continue
            giltig = a
            break
        if giltig is None:
            if any(a.get("expired") is True for a in artefakter):
                raise ArtefaktenHarLoptUt(korning)
            return None
        storlek = giltig.get("size_in_bytes")
        if not isinstance(storlek, int) or storlek > STORSTA_PACKADE_ARTEFAKT:
            return None
        # Ett svar som inte är adressen till filen, eller en hämtning som föll, är ett tillfälligt
        # fel: det kastas, och nästa runda försöker igen. Bara ett arkiv som inte går att tolka ger
        # None (en körning utan giltig artefakt).
        svar = await self._anrop("GET", f"/actions/artifacts/{giltig['id']}/zip")
        if svar.status_code == 410:
            raise ArtefaktenHarLoptUt(korning)
        adress = svar.headers.get("location", "")
        if svar.status_code != 302:
            _kasta_tillfalligt(svar, "artefaktens adress")
        if not adress.startswith("https://"):
            return None
        # Lagringsadressen är förhandssignerad och gäller en minut: den hämtas utan dirigentens
        # nyckel, till en tillfällig fil.
        with tempfile.SpooledTemporaryFile(max_size=_I_MINNET) as fil:
            async with httpx.AsyncClient(timeout=_TIDSTAK, transport=self.transport,
                                         follow_redirects=True) as klient:
                async with klient.stream("GET", adress) as hamtad:
                    if hamtad.status_code != 200:
                        _kasta_tillfalligt(hamtad, "artefakten")
                    hamtat = 0
                    async for bit in hamtad.aiter_bytes():
                        hamtat += len(bit)
                        if hamtat > STORSTA_PACKADE_ARTEFAKT:
                            return None
                        fil.write(bit)
            fil.seek(0)
            uppackade = packa_upp(fil, filer)
        if uppackade is not None:
            self._artefakter[korning] = uppackade
        return uppackade

    async def _lage(self, fil: str, korning: str, namn: str,
                    filer: tuple[str, ...]) -> tuple[str, dict[str, bytes] | None]:
        """("pagar" | "fel" | "klar", filerna). Kastar `KorningSaknas` när ingen körning och
        ingen artefakt syns och synlighetsfristen har gått ut (eller körningen aldrig startats
        härifrån), och `ArtefaktenHarLoptUt` när körningens artefakt har löpt ut."""
        if korning in self._artefakter:
            return "klar", self._artefakter[korning]
        korningar = await self._korningar(fil, korning)
        if not korningar:
            startad = self._startade.get(korning)
            if startad is not None and self.nu() - startad <= SYNLIGHETSFRIST:
                return "pagar", None
            # Bortom listans sidor: en äldre körning hittas på sin artefakt.
            hittade = await self._artefakt(korning, namn, filer, None)
            if hittade is None:
                raise KorningSaknas(korning)
            return "klar", hittade
        lage = korningarnas_lage(korningar)
        if lage != "klar":
            return lage, None
        lyckade = {k["id"] for k in korningar if k.get("conclusion") == "success" and isinstance(k.get("id"), int)}
        hittade = await self._artefakt(korning, namn, filer, lyckade)
        return ("klar", hittade) if hittade is not None else ("fel", None)

    async def _kodningens_filer(self, korning: str) -> tuple[str, dict[str, bytes] | None]:
        return await self._lage(KODA, korning, KODNINGENS_ARTEFAKT.format(korning=korning), KODNINGENS_FILER)

    # -- Claude ---------------------------------------------------------------------------

    async def starta_kodning(self, *, korning: str, arendenummer: str, varv: int, bas: str,
                             underlag: dict, granskarens_skal: tuple[str, ...] = (),
                             svarspaket: dict | None = None, profil: str = "granssnitt") -> None:
        if not _COMMIT.fullmatch(bas or ""):
            raise ValueError("Basen ska vara en commits hash, 40 tecken.")
        if profil not in ("granssnitt", "backend"):
            raise ValueError("Profilen är granssnitt eller backend.")
        # Planens kontrakt för `uppdrag.json`: bara id:n, basen, det tvättade underlaget och
        # svarspaketet med påhittade värden (uppgift 3.4, null utan paket).
        uppdrag: dict[str, Any] = {
            "korning": korning, "arende": arendenummer, "varv": int(varv), "bas": bas, "underlag": underlag,
            "svarspaket": None, "granskarens_skal": list(granskarens_skal),
            "tak": {"steg": self.tak_steg, "kostnad_usd": self.tak_kostnad_usd},
        }
        # Profilen (kontraktets version 3, uppgift 5.1): bara backend skrivs ut. Ett uppdrag utan
        # profil är gränssnitt hos köraren, så att dagens uppdrag är oförändrade.
        if profil == "backend":
            uppdrag["profil"] = "backend"
        text = json.dumps(uppdrag, ensure_ascii=False)
        if svarspaket is not None:
            text = _med_svarspaket(uppdrag, svarspaket, tak=STORSTA_INDATA_TECKEN - len("korning") - len(korning)
                                   - len("uppdrag"))
        await self._starta(KODA, korning, {"korning": korning, "uppdrag": text})

    async def kodningens_lage(self, *, korning: str) -> Kodning:
        try:
            lage, filer = await self._kodningens_filer(korning)
        except ArtefaktenHarLoptUt:
            return Kodning("fel")
        if lage == "pagar":
            return Kodning("pagar")
        if filer is None:
            return Kodning("fel")
        return tolka_resultat(filer, korning=korning, ore_per_usd=self.ore_per_usd)[0]

    async def andringen(self, *, korning: str) -> Andringspaket:
        """Ändringsfilen och de tre fria texterna. Kastar `KorningSaknas` så länge ingen giltig
        ändring finns (grindens tidsgräns tar över om den aldrig kommer), och
        `ArtefaktenHarLoptUt` när filen inte längre går att hämta."""
        lage, filer = await self._kodningens_filer(korning)
        resultat = tolka_resultat(filer, korning=korning, ore_per_usd=self.ore_per_usd)[1] if filer else None
        if lage != "klar" or filer is None or resultat is None:
            raise KorningSaknas(korning)
        diff = filer["andring.patch"].decode("utf-8")
        kunskap_sha256 = resultat["kunskap_sha256"]
        return Andringspaket(
            diff=diff, commitrad=resultat["commitrad"], rubrik=resultat["rubrik"], text=resultat["text"],
            vyer=vyer_for_filer(filer_i_diff(diff)), sha256=resultat["andring_sha256"],
            kunskap=filer["kunskap.patch"].decode("utf-8") if kunskap_sha256 else None,
            kunskap_sha256=kunskap_sha256,
        )

    async def starta_granskning(self, *, korning: str, bas: str, kodkorning: str, andring_sha256: str) -> None:
        if not _COMMIT.fullmatch(bas or "") or not _KORNINGS_ID.fullmatch(kodkorning or "") \
                or not _SHA256.fullmatch(andring_sha256 or ""):
            raise ValueError("Granskningen tar bara basens hash, kodningens id och kontrollsumman.")
        await self._starta(GRANSKA, korning, {"korning": korning, "bas": bas, "kodkorning": kodkorning,
                                              "andring_sha256": andring_sha256})

    async def granskningens_utslag(self, *, korning: str) -> Granskning:
        """Granskningens utslag. "vantar" bara medan körningen pågår. En körning som slutat utan
        att lyckas, en lyckad körning utan artefakt eller utan ett utslag i fast form, och en
        artefakt som löpt ut ger "fel": ingenting släpps, och dirigenten väntar inte ut lägets gräns."""
        try:
            lage, filer = await self._lage(GRANSKA, korning, GRANSKNINGENS_ARTEFAKT.format(korning=korning),
                                           GRANSKNINGENS_FILER)
        except ArtefaktenHarLoptUt:
            return Granskning("fel")
        if lage == "pagar":
            return Granskning("vantar")
        if lage != "klar" or filer is None or "utslag.json" not in filer:
            return Granskning("fel")
        try:
            data = json.loads(filer["utslag.json"].decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return Granskning("fel")
        utslag = las_utslag(data)
        return Granskning("fel") if utslag.beslut == "vantar" else utslag
