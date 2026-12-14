"""Dirigentens tre motparter som gränssnitt (planen 2026-12-04, del L9).

Allt som talar med en tjänst utanför Snajp går genom de här gränssnitten:

  * ``Claude``: köraren, som startar en kodande och en granskande körning och läser deras
    utfall i fast form (planen 2026-12-13, uppgift 1.3). Varje körning har ett id som
    dirigenten skapar och skriver på varvet före startanropet, så att en start som föll
    (nätfel, svaret gick förlorat) görs om med samma id och aldrig blir två körningar.
    Den kodande körningen får bara underlaget och ärendenumret, granskaren bara id:n och
    ändringens kontrollsumma: aldrig kundens text eller data.
  * ``GitHub``: läser en grens topp och en ändringsbegärans läge, och startar publiceringen
    och ihopslagningen (planen 2026-12-13, uppgift 1.4). Båda är arbetsflöden i körar-repot,
    så att nyckeln med skrivrätt i det publika repot aldrig ligger hos Railway.
  * ``Railway``: bygger och river förhandsmiljön för ett ärende (L8).

De påhittade i ``pahittade.py`` används i testerna av dirigenten. De riktiga
(``ClaudeRutiner``, ``GitHubHttp``, ``RailwayHttp`` längre ned) är skrivna mot
leverantörernas dokumentation och INTE prövade mot tjänsterna; de prövas bara med
ersatta http-anrop. Dirigenten litar bara på det som står i fälten, och ingen agents
fria text räcker för att släppa något.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Protocol


#: Koderna den kodande agenten får ange när den inte lämnar en ändring (kontraktet för
#: `resultat.json`, planen 2026-12-13). Dirigenten läser bara koden, aldrig agentens text.
KODNINGENS_KODER: tuple[str, ...] = (
    "utanfor_uppdraget", "kraver_backenden", "kunde_inte_aterskapa", "tak_steg", "tak_kostnad",
    "avbojde", "styrforsok",
)


class KorningSaknas(LookupError):
    """Köraren känner inte körningen: startanropet nådde aldrig fram (eller dess svar gick
    förlorat och körningen syns inte). Dirigenten gör då om starten med samma id."""


@dataclass(frozen=True)
class Kodning:
    """Den kodande körningens läge."""

    lage: Literal["pagar", "klar", "fel"]
    #: Kontrollsumman över ändringsfilen, när körningen är klar.
    andring_sha256: str | None = None
    kostnad_ore: int = 0
    #: En av `KODNINGENS_KODER`, när agenten själv avstod. None vid "fel" betyder att
    #: körningen dog (maskinen avbröts, nätfel): då får varvet ett försök till.
    kod: str | None = None


@dataclass(frozen=True)
class Andringspaket:
    """Den kodande körningens ändring som fil, med de tre fria texterna som grinden prövar."""

    #: En enhetlig diff mot varvets bas.
    diff: str
    commitrad: str
    rubrik: str
    text: str
    #: Räknas av köraren ur diffens filer med `vyer_for_filer`, aldrig av agenten.
    vyer: tuple[str, ...]
    sha256: str


@dataclass(frozen=True)
class Granskning:
    """Granskarens utslag i fast form. Gäller bara ändringen med `andring_sha256`."""

    beslut: Literal["vantar", "ja", "nej"]
    andring_sha256: str | None = None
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
    #: GitHub har räknat ut att ändringsbegäran inte går att slå ihop med development
    #: (`mergeable` falskt). Okänt (null, inte uträknat ännu) räknas inte som en konflikt.
    konflikt: bool = False
    #: Vyerna som filerna i ändringen rör (fast tabell från komponent till vy).
    vyer: tuple[str, ...] = field(default=())


class Claude(Protocol):
    """Köraren. Varje start med ett id köraren redan känner är samma körning (ingen ny), och
    `kodningens_lage`, `andringen` och `granskningens_utslag` kastar `KorningSaknas` för ett
    id den inte känner."""

    async def starta_kodning(self, *, korning: str, arendenummer: str, varv: int, bas: str,
                             underlag: dict, granskarens_skal: tuple[str, ...] = ()) -> None: ...

    async def kodningens_lage(self, *, korning: str) -> Kodning: ...

    async def andringen(self, *, korning: str) -> Andringspaket: ...

    async def starta_granskning(self, *, korning: str, bas: str, kodkorning: str, andring_sha256: str) -> None: ...

    async def granskningens_utslag(self, *, korning: str) -> Granskning: ...


class GitHub(Protocol):
    """Det publika repot, läst med dirigentens nyckel, och de två arbetsflödena som skriver i det.

    `publicera` lägger ändringsfilen från körningen `kodkorning` på `bas` (med `omvand` baklänges,
    på toppen av development), pushar grenen `ka/<ärende>-v<varv>` och öppnar en ändringsbegäran
    mot development. Arbetsflödet prövar kontrollsumman själv och kör ingen kod ur ändringen.
    Samma anrop två gånger ger en gren och en ändringsbegäran: dirigenten gör om anropet tills
    ändringsbegäran syns (`oppen_andring_for_gren`). `sla_ihop` slår ihop ändringsbegäran bara om
    grenens senaste commit är `version` och varje kontroll är grön, och ger falskt när
    ändringsbegäran inte längre är den publicerade."""

    async def grenens_topp(self, gren: str) -> str: ...

    async def oppen_andring_for_gren(self, gren: str) -> int | None: ...

    async def andring(self, nummer: int) -> Andring: ...

    async def publicera(self, *, arendenummer: str, varv: int, bas: str, kodkorning: str, andring_sha256: str,
                        rubrik: str, text: str, commitrad: str, omvand: bool = False) -> None: ...

    async def sla_ihop(self, nummer: int, *, version: str) -> bool: ...


class Railway(Protocol):
    async def bygg_forhandsmiljo(self, *, arende_id: str, gren: str, version: str) -> None: ...

    async def forhandsmiljons_adress(self, *, arende_id: str) -> str | Literal["fel"] | None: ...

    async def riv_forhandsmiljo(self, *, arende_id: str) -> None: ...


@dataclass(frozen=True)
class Motparter:
    claude: Claude
    github: GitHub
    railway: Railway


# ===========================================================================================
# De riktiga motparterna (planen 2026-12-04, del L steg L6, L7 och L9).
#
# SKRIVNA MOT DOKUMENTATIONEN, INTE PRÖVADE MOT TJÄNSTERNA. Inget här anropas i testerna mot
# nätet (tests/ka/test_motparter_riktiga.py ersätter http-anropen), och dirigenten är inte
# inkopplad i backendens uppstart: `riktiga_motparter` byggs bara av den som kopplar in den,
# och den ger None tills varje inställning är satt. KA_PA är av i varje miljö.
#
# Inställningarna (app/config.py, DEPLOY.md § Den kodande agenten):
#   KA_CLAUDE_KODARE_URL, KA_CLAUDE_KODARE_NYCKEL        rutinen som kodar (anropet som startar den)
#   KA_CLAUDE_GRANSKARE_URL, KA_CLAUDE_GRANSKARE_NYCKEL  rutinen som granskar
#   KA_CLAUDE_BETA                                       rutinanropets beta-rubrik
#   KA_GITHUB_REPO, KA_GITHUB_NYCKEL                     repot (ägare/namn) och dirigentens app-nyckel
#   KA_KORAR_REPO                                        körar-repot, där publiceringen startas (uppgift
#                                                        1.4; inställningen läggs i config.py i uppgift 1.5)
#   KA_GRANSKARE_GITHUB_LOGIN                            granskarens inloggning, den enda vars utslag läses
#   KA_RAILWAY_PROJEKT, KA_RAILWAY_NYCKEL                projektet och en projektnyckel hos Railway
#   KA_APPENS_URSPRUNG                                   appens ursprung, som förhandsmiljön får ramas in av
# ===========================================================================================

import hashlib  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
from typing import Any  # noqa: E402

import httpx  # noqa: E402

#: Hur länge ett anrop till en motpart får ta.
_TIDSTAK = httpx.Timeout(30.0, connect=10.0)
#: Rutinanropets beta-rubrik enligt dokumentationen 2026-12-04 (funktionen är i förhandsläge).
CLAUDE_BETA = "experimental-cc-routine-2026-04-01"
#: Markören granskarens utslag börjar med i dess kommentar på ändringsbegäran.
GRANSKNINGSMARKOR = "<!-- snajp-ka-granskning -->"
#: Fasta koder granskaren får ange som skäl. Fri text läses aldrig.
#: `text_ovanpa_felvag` och `fel_lage` underkänner på supportskillens arbetssätt (planen 2026-12-13,
#: uppgift 1.8): en text som förklarar bort felet i stället för att rätta vägen, och en rättning
#: ritad i fel läge (kontots sort eller läget underlaget anger).
GRANSKARENS_SKAL = frozenset({
    "test_rott", "bild_visar_fel", "konsolfel", "spill_i_sidled", "fel_vy", "oklar_andring", "tillganglighet",
    "text_saknar_oversattning", "utanfor_uppdraget", "text_ovanpa_felvag", "fel_lage",
})
#: Fast tabell från fil till vy (vyregistrets nycklar). En fil utanför tabellen ger vyn "okand",
#: som ingen granskning kan täcka: då eskaleras ärendet i stället för att släppas.
FIL_TILL_VY: tuple[tuple[str, str], ...] = (
    ("components/crm/app/KalenderVy.tsx", "kalender"),
    ("lib/crm/kalender.ts", "kalender"),
    ("components/crm/app/OversiktVy.tsx", "oversikt"),
    ("components/crm/app/BolagVy.tsx", "bolag"),
    ("components/crm/app/BolagPanel.tsx", "bolag"),
    ("components/crm/app/BolagSida.tsx", "bolag"),
    ("components/crm/app/PersonerVy.tsx", "personer"),
    ("components/crm/app/PersonPanel.tsx", "personer"),
    ("components/crm/app/AffarerVy.tsx", "affarer"),
    ("components/crm/app/AffarPanel.tsx", "affarer"),
    ("components/crm/app/UppgifterVy.tsx", "uppgifter"),
    ("components/crm/app/UppgiftPanel.tsx", "uppgifter"),
    ("components/crm/app/SynkVy.tsx", "synk"),
    ("components/crm/app/iris/KorningVy.tsx", "leads/korningar"),
    ("components/crm/app/iris/KorningarVy.tsx", "leads/korningar"),
    ("components/crm/app/kundtjanst/ArendenVy.tsx", "support/arenden"),
    ("components/crm/app/SupportOversiktVy.tsx", "support"),
)
#: Filer som inte syns i någon vy (förhandsvisningens svar och översättningar räknas till vyn de visar,
#: men de bär ingen yta själva).
_UTAN_VY = re.compile(r"^(?:app/forhandsvisning/crm/svar/|lib/i18n)")


def vyer_for_filer(filer: list[str]) -> tuple[str, ...]:
    """Vyerna ändringens filer rör, i tabellens ordning. Okända filer ger "okand"."""
    ut: list[str] = []
    for fil in filer:
        vy = next((v for f, v in FIL_TILL_VY if f == fil), None)
        if vy is None and _UTAN_VY.match(fil):
            continue
        vy = vy or "okand"
        if vy not in ut:
            ut.append(vy)
    return tuple(ut)


_DIFFHUVUD = re.compile(r"^diff --git a/(.+?) b/(.+)$")


def filer_i_diff(diff: str) -> list[str]:
    """Filerna en enhetlig diff rör, i diffens ordning: den nya sökvägen och, vid en flytt, den
    gamla. Samma tolkning som grindens (`scripts/ka_grind.py:tolka_diff`), så att dirigenten
    räknar vyerna själv ur ändringsfilen och aldrig tar dem ur agentens eller körarens uppgift."""
    ut: list[str] = []
    for rad in diff.splitlines():
        m = _DIFFHUVUD.match(rad)
        sokvagar = (m.group(2), m.group(1)) if m else ()
        if rad.startswith("rename from "):
            sokvagar = (rad[len("rename from "):],)
        for sokvag in sokvagar:
            if sokvag not in ut:
                ut.append(sokvag)
    return ut


def kontrollsumma(diff: str) -> str:
    """Kontrollsumman över ändringsfilen (`andring_sha256` i kontraktet): sha256 över filens
    byte, som UTF-8."""
    return hashlib.sha256(diff.encode("utf-8")).hexdigest()


def las_utslag(data: Any) -> Granskning:
    """Granskarens utslag i fast form (`utslag.json`, planen 2026-12-13):
    `{"beslut", "andring_sha256", "bilder", "vyer", "skal"}`. Varje fält utanför formen, en
    kontrollsumma som inte är 64 hexadecimala tecken, ett okänt skäl eller vyn "okand" ger
    "vantar": ingenting släpps på en tvetydighet."""
    if not isinstance(data, dict) or set(data) - {"beslut", "andring_sha256", "bilder", "vyer", "skal"}:
        return Granskning("vantar")
    beslut, summa = data.get("beslut"), data.get("andring_sha256")
    listor = [data.get(n, []) for n in ("bilder", "vyer", "skal")]
    if beslut not in ("ja", "nej") or not isinstance(summa, str) or not re.fullmatch(r"[0-9a-f]{64}", summa):
        return Granskning("vantar")
    if not all(isinstance(x, list) and all(isinstance(y, str) and len(y) <= 200 for y in x) for x in listor):
        return Granskning("vantar")
    bilder, vyer, skal = (tuple(x[:50]) for x in listor)
    if "okand" in vyer or any(s not in GRANSKARENS_SKAL for s in skal):
        return Granskning("vantar")
    return Granskning(beslut, andring_sha256=summa, bilder=bilder, vyer=vyer, skal=skal)


def las_granskning(kommentarer: list[dict[str, Any]], *, granskare: str) -> Granskning:
    """Granskarens senaste utslag ur ändringsbegärans kommentarer. Bara kommentarer från
    `granskare` som börjar med markören och bär ett utslag i fast form (`las_utslag`) räknas;
    allt annat ger "vantar"."""
    for k in reversed(kommentarer):
        if str((k.get("user") or {}).get("login") or "").casefold() != granskare.casefold():
            continue
        kropp = str(k.get("body") or "").strip()
        if not kropp.startswith(GRANSKNINGSMARKOR):
            continue
        try:
            data = json.loads(kropp[len(GRANSKNINGSMARKOR):].strip())
        except ValueError:
            return Granskning("vantar")
        return las_utslag(data)
    return Granskning("vantar")


@dataclass
class ClaudeRutiner:
    """De två rutinerna i Claude Code i molnet. Varje start är ett anrop med en text; rutinens
    fasta uppdrag står i rutinen själv (app/ka/uppdrag/). Sessionens läge läses inte hos Claude:
    den kodande sessionens resultat är en ändringsbegäran på dess gren, och granskarens är en
    kommentar i fast form, båda hos GitHub.

    UPPFYLLER INTE `Claude` sedan uppgift 1.3 (planen 2026-12-13): rutinerna känner inga
    körningar med id. Den ersätts av köraren mot GitHub Actions i uppgift 1.5 och tas bort
    då, tillsammans med inställningarna `ka_claude_*`. Den är inte inkopplad någonstans."""

    kodare_url: str
    kodare_nyckel: str
    granskare_url: str
    granskare_nyckel: str
    github: "GitHubHttp"
    granskare_login: str
    beta: str = CLAUDE_BETA
    transport: httpx.AsyncBaseTransport | None = None

    async def _starta(self, url: str, nyckel: str, text: str) -> None:
        async with httpx.AsyncClient(timeout=_TIDSTAK, transport=self.transport) as klient:
            svar = await klient.post(
                url,
                headers={
                    "Authorization": f"Bearer {nyckel}",
                    "anthropic-beta": self.beta,
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json",
                },
                json={"text": text},
            )
        svar.raise_for_status()

    async def starta_kodning(
        self, *, arendenummer: str, varv: int, gren: str, slag: str, underlag: dict | None,
        granskarens_skal: tuple[str, ...] = (), aterstall: int | None = None,
    ) -> None:
        # Bara ärendenumret, grenen och det tvättade underlaget: aldrig kundens text eller data.
        uppdrag = {
            "arende": arendenummer, "varv": varv, "gren": gren, "slag": slag,
            "underlag": underlag, "granskarens_skal": list(granskarens_skal), "aterstall": aterstall,
        }
        await self._starta(self.kodare_url, self.kodare_nyckel, json.dumps(uppdrag, ensure_ascii=False))

    async def kodningens_lage(self, *, gren: str) -> Kodning:
        nummer = await self.github.oppen_andring_for_gren(gren)
        return Kodning("klar") if nummer else Kodning("pagar")

    async def starta_granskning(self, *, andringsbegaran: int, version: str) -> None:
        # Granskaren får bara ändringsbegärans nummer och versionen.
        await self._starta(
            self.granskare_url, self.granskare_nyckel,
            json.dumps({"andringsbegaran": andringsbegaran, "version": version}),
        )

    async def granskningens_utslag(self, *, andringsbegaran: int) -> Granskning:
        return las_granskning(await self.github.kommentarer(andringsbegaran), granskare=self.granskare_login)


@dataclass
class GitHubHttp:
    """GitHubs REST-API med dirigentens nyckel. `repo` är det publika repot ("ägare/namn"), som
    bara läses. `korar_repo` är det privata körar-repot, där nyckeln får starta arbetsflöden:
    publiceringen och ihopslagningen görs där, aldrig med en skrivnyckel till det publika repot."""

    repo: str
    nyckel: str
    korar_repo: str = ""
    #: Körar-repots huvudgren, den enda arbetsflödena startas från.
    korar_gren: str = "main"
    transport: httpx.AsyncBaseTransport | None = None
    bas: str = "https://api.github.com"

    async def _anrop(self, metod: str, vag: str, *, accept: str = "application/vnd.github+json", **kw: Any) -> httpx.Response:
        async with httpx.AsyncClient(timeout=_TIDSTAK, transport=self.transport) as klient:
            svar = await klient.request(
                metod, f"{self.bas}{vag}",
                headers={"Authorization": f"Bearer {self.nyckel}", "Accept": accept,
                         "X-GitHub-Api-Version": "2022-11-28"},
                **kw,
            )
        svar.raise_for_status()
        return svar

    async def _pr(self, nummer: int) -> dict[str, Any]:
        return (await self._anrop("GET", f"/repos/{self.repo}/pulls/{int(nummer)}")).json()

    async def grenens_topp(self, gren: str) -> str:
        """Commitens hash i grenens topp ("Get a branch"). Kastar ValueError för allt annat än
        40 hexadecimala tecken: kodningens bas får aldrig vara något annat."""
        sha = str(((await self._anrop("GET", f"/repos/{self.repo}/branches/{gren}")).json().get("commit") or {})
                  .get("sha") or "")
        if not re.fullmatch(r"[0-9a-f]{40}", sha):
            raise ValueError(f"Grenen {gren} har ingen giltig topp.")
        return sha

    async def andring(self, nummer: int) -> Andring:
        pr = await self._pr(nummer)
        version = pr["head"]["sha"]
        korningar = (await self._anrop("GET", f"/repos/{self.repo}/commits/{version}/check-runs",
                                       params={"per_page": 100})).json().get("check_runs", [])
        if not korningar or any(k.get("status") != "completed" for k in korningar):
            kontroller = "vantar"
        elif all(k.get("conclusion") in ("success", "neutral", "skipped") for k in korningar):
            kontroller = "grona"
        else:
            kontroller = "roda"
        filer = [f["filename"] for f in (await self._anrop(
            "GET", f"/repos/{self.repo}/pulls/{int(nummer)}/files", params={"per_page": 100})).json()]
        return Andring(version=version, kontroller=kontroller, oppen=pr.get("state") == "open",
                       ihopslagen=bool(pr.get("merged")), konflikt=pr.get("mergeable") is False,
                       vyer=vyer_for_filer(filer))

    async def diff(self, nummer: int) -> str:
        return (await self._anrop("GET", f"/repos/{self.repo}/pulls/{int(nummer)}",
                                  accept="application/vnd.github.diff")).text

    async def commitrader(self, nummer: int) -> str:
        commits = (await self._anrop("GET", f"/repos/{self.repo}/pulls/{int(nummer)}/commits",
                                     params={"per_page": 100})).json()
        return "\n".join(str((c.get("commit") or {}).get("message") or "") for c in commits)

    async def text(self, nummer: int) -> str:
        pr = await self._pr(nummer)
        return f"{pr.get('title') or ''}\n\n{pr.get('body') or ''}"

    async def kommentarer(self, nummer: int) -> list[dict[str, Any]]:
        return (await self._anrop("GET", f"/repos/{self.repo}/issues/{int(nummer)}/comments",
                                  params={"per_page": 100})).json()

    async def oppen_andring_for_gren(self, gren: str) -> int | None:
        agare = self.repo.split("/", 1)[0]
        prs = (await self._anrop("GET", f"/repos/{self.repo}/pulls",
                                 params={"head": f"{agare}:{gren}", "state": "open", "base": "development"})).json()
        return int(prs[0]["number"]) if prs else None

    async def _starta_arbetsflode(self, fil: str, indata: dict[str, str]) -> None:
        """Startar ett arbetsflöde i körar-repot ("Create a workflow dispatch event", dokumentationen
        läst 2026-12-14: högst 25 indata, svaret bär körningens id och adress). Indata skickas som
        text. Utan körar-repo startas ingenting."""
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", self.korar_repo or ""):
            raise ValueError("Körar-repot saknas: publiceringen och ihopslagningen startas bara där.")
        if len(indata) > 25:
            raise ValueError("Ett arbetsflöde tar högst 25 indata.")
        await self._anrop("POST", f"/repos/{self.korar_repo}/actions/workflows/{fil}/dispatches",
                          json={"ref": self.korar_gren, "inputs": indata})

    async def publicera(self, *, arendenummer: str, varv: int, bas: str, kodkorning: str, andring_sha256: str,
                        rubrik: str, text: str, commitrad: str, omvand: bool = False) -> None:
        """Startar `publicera.yml`. Bara ärendenumret, id:n, kontrollsumman och de tre texterna som
        grinden prövat följer med: aldrig kundens text."""
        await self._starta_arbetsflode("publicera.yml", {
            "arendenummer": arendenummer, "varv": str(int(varv)), "bas": bas, "kodkorning": kodkorning,
            "andring_sha256": andring_sha256, "rubrik": rubrik, "text": text, "commitrad": commitrad,
            "omvand": "true" if omvand else "false",
        })

    async def sla_ihop(self, nummer: int, *, version: str) -> bool:
        """Startar `slaihop.yml` för exakt `version`, bara när ändringsbegäran är öppen mot
        development och grenens senaste commit är `version`. Arbetsflödet prövar samma sak igen
        och kontrollerna innan det slår ihop. Falskt när ändringen inte längre är den publicerade."""
        pr = await self._pr(nummer)
        if pr.get("state") != "open" or pr["head"]["sha"] != version or pr.get("base", {}).get("ref") != "development":
            return False
        await self._starta_arbetsflode("slaihop.yml", {"nummer": str(int(nummer)), "version": version})
        return True


#: Variablerna en förhandsmiljö får ha. Inget annat skrivs, och en miljö som bär något annat rivs.
FORHANDSMILJONS_VARIABLER = ("NODE_ENV", "NEXT_TELEMETRY_DISABLED", "NEXT_PUBLIC_KA_PA",
                             "NEXT_PUBLIC_KA_APPENS_URSPRUNG", "KA_APPENS_URSPRUNG")


def miljonamn(arende_id: str) -> str:
    """Förhandsmiljöns namn hos Railway: `ka-` och ärendets id utan bindestreck, kortat."""
    return "ka-" + re.sub(r"[^0-9a-f]", "", str(arende_id).lower())[:12]


@dataclass
class RailwayHttp:
    """Förhandsmiljön per ärende hos Railway, efter mönstret i scripts/railway_crm_miljo.py: en
    TOM miljö (ingen kopia av development, som bär spegeln av produktionen), en webbtjänst ur
    grenen, en adress och bara variablerna i `FORHANDSMILJONS_VARIABLER`. Projektnyckeln går i
    rubriken Project-Access-Token."""

    projekt: str
    nyckel: str
    repo: str
    appens_ursprung: str
    transport: httpx.AsyncBaseTransport | None = None
    adress: str = "https://backboard.railway.com/graphql/v2"

    async def _gql(self, query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=_TIDSTAK, transport=self.transport) as klient:
            svar = await klient.post(self.adress, headers={"Project-Access-Token": self.nyckel},
                                     json={"query": query, "variables": variables or {}})
        svar.raise_for_status()
        data = svar.json()
        if data.get("errors"):
            raise RuntimeError(f"Railway svarade med fel: {[e.get('message') for e in data['errors']][:3]}")
        return data["data"]

    async def _miljo_och_tjanst(self, arende_id: str) -> tuple[str | None, str | None]:
        data = await self._gql(
            "query($p:String!){ project(id:$p){ environments{ edges{ node{ id name } } } "
            "services{ edges{ node{ id name } } } } }", {"p": self.projekt})
        namn = miljonamn(arende_id)
        miljo = next((e["node"]["id"] for e in data["project"]["environments"]["edges"] if e["node"]["name"] == namn), None)
        tjanst = next((s["node"]["id"] for s in data["project"]["services"]["edges"] if s["node"]["name"] == f"{namn}-web"), None)
        return miljo, tjanst

    async def bygg_forhandsmiljo(self, *, arende_id: str, gren: str, version: str) -> None:
        if gren in ("main", "development") or not gren.startswith("ka/"):
            raise ValueError("Förhandsmiljön byggs bara ur den kodande agentens grenar (ka/...).")
        namn = miljonamn(arende_id)
        miljo, tjanst = await self._miljo_och_tjanst(arende_id)
        if miljo is None:
            # Ingen sourceEnvironmentId: miljön blir tom och ärver inga variabler.
            miljo = (await self._gql(
                "mutation($in: EnvironmentCreateInput!){ environmentCreate(input:$in){ id } }",
                {"in": {"projectId": self.projekt, "name": namn, "skipInitialDeploys": True}}))["environmentCreate"]["id"]
        if tjanst is None:
            tjanst = (await self._gql(
                "mutation($in: ServiceCreateInput!){ serviceCreate(input:$in){ id } }",
                {"in": {"projectId": self.projekt, "name": f"{namn}-web", "environmentId": miljo}}))["serviceCreate"]["id"]
        await self._gql(
            "mutation($in: VariableCollectionUpsertInput!){ variableCollectionUpsert(input:$in) }",
            {"in": {"projectId": self.projekt, "environmentId": miljo, "serviceId": tjanst, "replace": True,
                    "variables": {"NODE_ENV": "production", "NEXT_TELEMETRY_DISABLED": "1", "NEXT_PUBLIC_KA_PA": "1",
                                  "NEXT_PUBLIC_KA_APPENS_URSPRUNG": self.appens_ursprung,
                                  "KA_APPENS_URSPRUNG": self.appens_ursprung}}})
        await self._gql(
            "mutation($sid:String!,$eid:String!){ serviceDomainCreate(input:{serviceId:$sid, environmentId:$eid}){ domain } }",
            {"sid": tjanst, "eid": miljo})
        await self._gql(
            "mutation($id:String!,$in:ServiceConnectInput!){ serviceConnect(id:$id, input:$in){ id } }",
            {"id": tjanst, "in": {"repo": self.repo, "branch": gren}})

    async def forhandsmiljons_adress(self, *, arende_id: str) -> str | Literal["fel"] | None:
        miljo, tjanst = await self._miljo_och_tjanst(arende_id)
        if miljo is None or tjanst is None:
            return None
        data = await self._gql(
            "query($p:String!,$s:String!,$e:String!){ "
            "serviceInstance(serviceId:$s, environmentId:$e){ latestDeployment{ status } } "
            "domains(projectId:$p, environmentId:$e, serviceId:$s){ serviceDomains{ domain } } "
            "variables(projectId:$p, environmentId:$e, serviceId:$s) }",
            {"p": self.projekt, "s": tjanst, "e": miljo})
        # Miljön får bara bära vitlistans variabler (och Railways egna): annars visas den aldrig.
        okanda = {n for n in (data.get("variables") or {})
                  if n not in FORHANDSMILJONS_VARIABLER and n != "PORT" and not n.startswith("RAILWAY_")}
        if okanda:
            return "fel"
        status = ((data.get("serviceInstance") or {}).get("latestDeployment") or {}).get("status")
        if status in ("FAILED", "CRASHED", "REMOVED"):
            return "fel"
        domaner = ((data.get("domains") or {}).get("serviceDomains") or [])
        if status == "SUCCESS" and domaner:
            return f"https://{domaner[0]['domain']}/forhandsvisning/crm/oversikt"
        return None

    async def riv_forhandsmiljo(self, *, arende_id: str) -> None:
        miljo, _tjanst = await self._miljo_och_tjanst(arende_id)
        if miljo is not None:
            await self._gql("mutation($id:String!){ environmentDelete(id:$id) }", {"id": miljo})


def riktiga_motparter(settings: Any, *, transport: httpx.AsyncBaseTransport | None = None) -> Motparter | None:
    """De riktiga motparterna, eller None när en inställning saknas eller KA_PA är av. Kopplas
    inte in i uppstarten härifrån: den som slår på flödet gör det, efter stegen L0 till L2."""
    falt = ("ka_claude_kodare_url", "ka_claude_kodare_nyckel", "ka_claude_granskare_url", "ka_claude_granskare_nyckel",
            "ka_github_repo", "ka_github_nyckel", "ka_granskare_github_login", "ka_railway_projekt",
            "ka_railway_nyckel", "ka_appens_ursprung", "ka_korar_repo")
    if not getattr(settings, "ka_pa", False) or not all(str(getattr(settings, f, "") or "").strip() for f in falt):
        return None
    github = GitHubHttp(repo=settings.ka_github_repo, nyckel=settings.ka_github_nyckel,
                        korar_repo=settings.ka_korar_repo, transport=transport)
    return Motparter(
        claude=ClaudeRutiner(
            kodare_url=settings.ka_claude_kodare_url, kodare_nyckel=settings.ka_claude_kodare_nyckel,
            granskare_url=settings.ka_claude_granskare_url, granskare_nyckel=settings.ka_claude_granskare_nyckel,
            github=github, granskare_login=settings.ka_granskare_github_login,
            beta=getattr(settings, "ka_claude_beta", "") or CLAUDE_BETA, transport=transport,
        ),
        github=github,
        railway=RailwayHttp(projekt=settings.ka_railway_projekt, nyckel=settings.ka_railway_nyckel,
                            repo=settings.ka_github_repo, appens_ursprung=settings.ka_appens_ursprung,
                            transport=transport),
    )
