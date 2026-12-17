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
    så att nyckeln med skrivrätt i det publika repot aldrig ligger hos Railway. Dirigenten
    läser arbetsflödets körning innan den startar något: en körning som pågår får vänta, en
    som slutat med fel eskaleras direkt, och bara när ingen körning finns startas en.
  * ``Railway``: bygger och river förhandsmiljön för ett ärende (L8).

De påhittade i ``pahittade.py`` används i testerna av dirigenten. De riktiga
(``ActionsKorare`` i ``korare.py``, ``GitHubHttp`` och ``RailwayHttp`` längre ned) är skrivna mot
leverantörernas dokumentation och INTE prövade mot tjänsterna; de prövas bara med
ersatta http-anrop. Dirigenten litar bara på det som står i fälten, och ingen agents
fria text räcker för att släppa något.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Literal, Protocol


#: Koderna den kodande agenten får ange när den inte lämnar en ändring (kontraktet för
#: `resultat.json`, planen 2026-12-13). Dirigenten läser bara koden, aldrig agentens text.
KODNINGENS_KODER: tuple[str, ...] = (
    "utanfor_uppdraget", "kraver_backenden", "kunde_inte_aterskapa", "tak_steg", "tak_kostnad",
    "avbojde", "styrforsok",
)

#: Arbetsflödena i körar-repot som skriver i det publika repot. Namnen, indata och körningarnas
#: namn (`run-name`) står i körar-repots kontraktsfil; en kopia ligger i
#: tests/ka/fixtures/korar_kontrakt.json, och proven där fäller varje avvikelse.
PUBLICERA = "publicera.yml"
SLAIHOP = "slaihop.yml"

#: Ett arbetsflödes körning, som dirigenten läser innan den startar något: ingen körning finns
#: ("saknas"), den pågår, den lyckades ("klar") eller den slutade med fel.
Arbetsflodets = Literal["saknas", "pagar", "klar", "fel"]


def publiceringens_namn(arendenummer: str, varv: int) -> str:
    """Publiceringens körning heter som grenen den pushar (`ka/<ärende>-v<varv>`, kontraktet)."""
    return f"ka/{arendenummer}-v{int(varv)}"


#: Kunskapsfilens tillägg till publiceringens namn och gren (kontraktets `namntillagg`, uppgift 5.5).
KUNSKAPENS_TILLAGG = "-kunskap"
#: Kunskapsfilens filer (kontraktets `kunskap.filer`, version 4): hjälpartiklarna, deras källistor
#: och facit (frågorna i snajp-support/tests/sokfragor.py, som scripts/hjalp_sokprov.py läser).
#: Grinden (`app/ka/grind.py:KUNSKAPENS_FILER`) och publiceringen godtar inga andra.
KUNSKAPENS_FILER: tuple[str, ...] = (
    "scripts/hjalp_sokprov.py", "snajp-support/app/tenants/snajp_hjalp.py",
    "snajp-support/app/tenants/snajp_hjalp_crm.py", "snajp-support/tests/sokfragor.py",
)


def kunskapens_namn(arendenummer: str, varv: int) -> str:
    """Kunskapsfilens publicering heter som dess gren, `ka/<ärende>-v<varv>-kunskap` (kontraktet)."""
    return publiceringens_namn(arendenummer, varv) + KUNSKAPENS_TILLAGG


#: Main-lägets tillägg till publiceringens namn och gren (kontraktets `main_lage.namntillagg`,
#: version 5, uppgift 8.2): `ka/<ärende>-v<varv>-main`.
MAINS_TILLAGG = "-main"
#: Main-lägets gren, som dirigenten letar ändringsbegäran mot main på. Bara den formen godtas.
_MAINS_GREN = re.compile(r"^ka/F-[A-Z0-9]{4,8}-v[1-9][0-9]{0,3}-main$")


def mains_namn(arendenummer: str, varv: int) -> str:
    """Main-lägets publicering heter som dess gren, `ka/<ärende>-v<varv>-main` (kontraktet)."""
    return publiceringens_namn(arendenummer, varv) + MAINS_TILLAGG


def ihopslagningens_namn(nummer: int, version: str) -> str:
    """Ihopslagningens körning heter `slaihop-<nummer>-<version>` (kontraktet)."""
    return f"slaihop-{int(nummer)}-{version}"


class KorningSaknas(LookupError):
    """Köraren känner inte körningen: startanropet nådde aldrig fram (eller dess svar gick
    förlorat och körningen syns inte). Dirigenten gör då om starten med samma id."""


class ArtefaktenHarLoptUt(LookupError):
    """Körningen lyckades, men dess artefakt har löpt ut (kontraktets `artefakternas_dagar`,
    90 dagar). Filen går inte att hämta igen: en återställning så sent görs av en människa."""


class StartenAvvisad(RuntimeError):
    """GitHub avvisade ett startanrop med ett svar som inte går över av sig självt: fel nyckel
    (401), ingen rätt (403 utan tecken på hastighetsgräns), arbetsflödet saknas på körar-repots
    huvudgren (404) eller indata som arbetsflödet inte tar (422). Ingen körning startades.
    Dirigenten eskalerar varvet direkt (`starten_avvisad`) i stället för att vänta ut lägets gräns."""

    def __init__(self, status: int) -> None:
        self.status = int(status)
        super().__init__(f"Startanropet avvisades med {self.status}.")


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
    #: Kunskapsfilen (`kunskap.patch`, uppgift 5.5) och dess kontrollsumma, när agenten lämnade en:
    #: hjälpartiklarna, deras källistor och facit. Prövas och publiceras för sig.
    kunskap: str | None = None
    kunskap_sha256: str | None = None


@dataclass(frozen=True)
class Granskning:
    """Granskarens utslag i fast form. Gäller bara ändringen med `andring_sha256`."""

    #: "fel": granskningens körning föll, eller den lyckades utan ett utslag i fast form. Dirigenten
    #: eskalerar då direkt (`granskningen_foll`) i stället för att vänta ut lägets gräns.
    beslut: Literal["vantar", "ja", "nej", "fel"]
    andring_sha256: str | None = None
    #: Namnen på bilderna, aldrig bilderna själva. Bilderna tas i körar-repots körning mot påhittade
    #: data och ligger i körningens artefakt i det privata körar-repot, där de gallras med artefakten.
    #: Bilderna av kundens egen sida är granskarens (tabellen `granskningar`), inte de här.
    bilder: tuple[str, ...] = ()
    #: Vyerna bilderna täcker (vyregistrets nycklar).
    vyer: tuple[str, ...] = ()
    #: Fasta koder för vad som fällde, aldrig fri text.
    skal: tuple[str, ...] = ()
    #: Om ändringens nya prov föll mot basen och gick mot ändringen (uppgift 5.2), ett av
    #: `PROV_FORST`. None när utslaget inte bär fältet: då släpps ingen backendändring.
    prov_forst: str | None = None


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
    #: Commiten ihopslagningen gav på målgrenen (GitHubs `merge_commit_sha`), när ändringsbegäran
    #: är ihopslagen. Kontrollen i main (uppgift 8.2b) prövar att den versionen är driftsatt.
    ihopslagen_som: str | None = None


@dataclass(frozen=True)
class Commit:
    """En commit på development i det publika repot vars meddelande bär ett ärendenummer
    (uppgift 6.4, `GitHub.commits_med_numret`). `meddelande` lämnar aldrig minnet: människans väg
    tar bara commitens slag och område ur första raden (`manniskans_vag.vag_ur_commits`)."""

    sha: str
    meddelande: str
    #: Filerna commiten rör, som GitHub räknar upp dem.
    filer: tuple[str, ...] = ()
    #: Commiten finns i main (main innehåller den, eller är samma commit).
    i_main: bool = False


def bar_numret(meddelande: str, nummer: str) -> bool:
    """Bär commitmeddelandet ärendenumret som ett eget ord? `F-AC3D` i "(F-AC3D)" eller "F-AC3D:",
    aldrig som en del av ett längre ord som `F-AC3DX` eller `XF-AC3D`."""
    if not nummer:
        return False
    monster = rf"(?<![A-Za-z0-9_-]){re.escape(nummer)}(?![A-Za-z0-9_])"
    return re.search(monster, meddelande or "") is not None


class Claude(Protocol):
    """Köraren. Varje start med ett id köraren redan känner är samma körning (ingen ny), och
    `kodningens_lage`, `andringen` och `granskningens_utslag` kastar `KorningSaknas` för ett
    id den inte känner."""

    async def starta_kodning(self, *, korning: str, arendenummer: str, varv: int, bas: str,
                             underlag: dict, granskarens_skal: tuple[str, ...] = (),
                             svarspaket: dict | None = None, profil: str = "granssnitt") -> None: ...

    async def kodningens_lage(self, *, korning: str) -> Kodning: ...

    async def andringen(self, *, korning: str) -> Andringspaket: ...

    async def starta_granskning(self, *, korning: str, bas: str, kodkorning: str, andring_sha256: str) -> None: ...

    async def granskningens_utslag(self, *, korning: str) -> Granskning: ...


class GitHub(Protocol):
    """Det publika repot, läst med dirigentens nyckel, och de två arbetsflödena som skriver i det.

    `publicera` lägger ändringsfilen från körningen `kodkorning` på `bas` (med `omvand` baklänges,
    på toppen av development), pushar grenen `ka/<ärende>-v<varv>` och öppnar en ändringsbegäran
    mot development. Med `kunskap` publiceras i stället samma kodnings kunskapsfil (uppgift 5.5) på
    grenen `ka/<ärende>-v<varv>-kunskap`, som en egen ändringsbegäran som ingen slår ihop åt en
    människa; `publiceringens_lage` med `kunskap` läser den körningen. Arbetsflödet prövar kontrollsumman själv och kör ingen kod ur ändringen.
    Samma anrop två gånger ger en gren och en ändringsbegäran. `sla_ihop` slår ihop
    ändringsbegäran bara om grenens senaste commit är `version` och varje kontroll är grön, och ger
    falskt när ändringsbegäran inte längre är den publicerade.

    `publiceringens_lage` och `ihopslagningens_lage` läser arbetsflödets körning med varvets namn
    (`publiceringens_namn`, `ihopslagningens_namn`). Dirigenten läser den innan den startar
    något, så att en körning startas en gång och inte varje runda. En körning som just startats
    härifrån men ännu inte syns hos GitHub räknas som pågående i `SYNLIGHETSFRIST`."""

    async def grenens_topp(self, gren: str) -> str: ...

    async def filens_innehall(self, sokvag: str, *, ref: str) -> str | None:
        """En Python-fils text i backenden (eller en av kunskapsfilens filer) på commiten `ref`,
        None när filen inte finns där. Grindens backendprofil läser den ändrade filen hel (uppgift
        5.1), och kunskapsfilens prövning läser artiklarna hela (5.5)."""
        ...

    async def oppen_andring_for_gren(self, gren: str) -> int | None: ...

    async def andring(self, nummer: int) -> Andring: ...

    async def publicera(self, *, arendenummer: str, varv: int, bas: str, kodkorning: str, andring_sha256: str,
                        rubrik: str, text: str, commitrad: str, omvand: bool = False, kunskap: bool = False,
                        kunskap_sha256: str | None = None) -> None: ...

    async def publiceringens_lage(self, *, arendenummer: str, varv: int, kunskap: bool = False,
                                  main: bool = False) -> Arbetsflodets: ...

    async def publicera_main(self, *, arendenummer: str, varv: int, bas: str, kodkorning: str, andring_sha256: str,
                             commit: str, nummer: int) -> None:
        """Startar publiceringen i main-läget (uppgift 8.2, kontraktets `main_lage`): en egen
        ändringsbegäran mot main med exakt `commit`, som slogs ihop i development genom
        ändringsbegäran `nummer`. Ingen rubrik, text eller commitrad: arbetsflödet bygger dem av
        ärendenumret. Arbetsflödet slår aldrig ihop den, och dirigenten gör det inte heller."""
        ...

    async def andring_mot_main(self, gren: str) -> int | None:
        """Ändringsbegäran mot main från grenen `gren` (main-lägets `ka/<ärende>-v<varv>-main`) i det
        publika repot, öppen, stängd eller ihopslagen, eller None när ingen finns. Bara en läsning."""
        ...

    async def sla_ihop(self, nummer: int, *, version: str) -> bool: ...

    async def ihopslagningens_lage(self, nummer: int, *, version: str) -> Arbetsflodets: ...

    async def commits_med_numret(self, arendenummer: str, *, sedan: datetime) -> list[Commit]:
        """Commits på development sedan `sedan` vars meddelande bär ärendenumret (`bar_numret`),
        nyast först, med filerna och om commiten nått main (uppgift 6.4). Bara läsningar."""
        ...

    async def innehaller(self, *, topp: str, version: str) -> bool:
        """Innehåller commiten `topp` commiten `version` (samma commit, eller en senare med den i
        sin historia)? Kontrollen i main (uppgift 8.2b) frågar om versionen som körs i miljön
        innehåller ihopslagningen. Bara en läsning."""
        ...


class Railway(Protocol):
    async def bygg_forhandsmiljo(self, *, arende_id: str, gren: str, version: str) -> None: ...

    async def forhandsmiljons_adress(self, *, arende_id: str) -> str | Literal["fel"] | None: ...

    async def riv_forhandsmiljo(self, *, arende_id: str) -> None: ...


class FangstenFoll(RuntimeError):
    """Fångsten lämnade ingen fångst. `kod` är fångstens egen felkod (granskare/README.md) eller
    en av `natfel`, `okant` och `fel_form`, aldrig något ur sidan, biljetten eller nyckeln."""

    def __init__(self, kod: str) -> None:
        super().__init__(kod)
        self.kod = kod


class Fangsten(Protocol):
    """Fångsttjänsten (planen 2026-12-13, uppgift 2.2, `granskare/`): öppnar adressen med biljetten
    och svarar med två bilder, sidans text, konsolfelen och de svar sidan fick. Svaret är kundens
    data: dirigenten lämnar det bara till rapporten (`granskare/rapport.py`), som är den enda väg
    det når en modell, och sparar inget av det utöver rapportens fält och bilderna. Kastar
    `FangstenFoll` när ingen fångst kom."""

    async def fanga(self, *, adress: str, biljett: str) -> dict[str, Any]: ...


@dataclass(frozen=True)
class Motparter:
    claude: Claude
    github: GitHub
    railway: Railway
    #: Granskarens ögon (K3). None när fångsten inte är inställd: med `GRANSKARE_PA` på blir varje
    #: granskning då en överlämning, så att dirigenten aldrig väntar på en granskning som inte kommer.
    fangst: Fangsten | None = None


# ===========================================================================================
# De riktiga motparterna (planen 2026-12-04, del L steg L6, L7 och L9).
#
# SKRIVNA MOT DOKUMENTATIONEN, INTE PRÖVADE MOT TJÄNSTERNA. Inget här anropas i testerna mot
# nätet (tests/ka/test_motparter_riktiga.py ersätter http-anropen), och dirigenten är inte
# inkopplad i backendens uppstart: `riktiga_motparter` byggs bara av den som kopplar in den,
# och den ger None tills varje inställning är satt. KA_PA är av i varje miljö.
#
# Inställningarna (app/config.py, DEPLOY.md § Den kodande agenten):
#   KA_KORAR_REPO, KA_KORAR_NYCKEL                       körar-repot (ägare/namn), där kodningen, granskningen
#                                                        och publiceringen körs, och dirigentens enda nyckel:
#                                                        den startar och läser arbetsflöden där och läser det
#                                                        publika repot (uppgift 1.5, `korare.ActionsKorare`)
#   KA_GITHUB_REPO                                       det publika repot (ägare/namn), som bara läses
#   KA_RAILWAY_PROJEKT, KA_RAILWAY_NYCKEL                projektet och en nyckel för arbetsytan hos Railway
#   KA_APPENS_URSPRUNG                                   appens ursprung, som förhandsmiljön får ramas in av
#   GRANSKARE_URL, GRANSKARE_NYCKEL                      fångsttjänsten och dess delade nyckel (K3, valfria:
#                                                        utan dem blir varje granskning en överlämning)
# ===========================================================================================

import hashlib  # noqa: E402
import math  # noqa: E402
from datetime import timezone  # noqa: E402
from typing import Any, Awaitable, Callable  # noqa: E402
from urllib.parse import urlsplit  # noqa: E402

import httpx  # noqa: E402

#: Hur länge ett anrop till en motpart får ta.
_TIDSTAK = httpx.Timeout(30.0, connect=10.0)
#: En körning som startats härifrån men ännu inte syns hos GitHub räknas som pågående så här länge.
SYNLIGHETSFRIST = timedelta(minutes=3)
#: Sidor om 100 körningar som läses när en körning letas på sitt namn. Ett begränsat antal, så att
#: en runda aldrig läser hela historiken. En äldre kodning hittas på sin artefakt (`korare.py`).
STORSTA_SIDOR = 10
_PER_SIDA = 100
#: Dokumentationens tak för ett arbetsflödes indata (Create a workflow dispatch event).
STORSTA_ANTAL_INDATA = 25
STORSTA_INDATA_TECKEN = 65_535
#: Fälten i `utslag.json` (kontraktet).
UTSLAGETS_FALT = frozenset({"beslut", "andring_sha256", "bilder", "vyer", "skal", "prov_forst"})
#: Utfallen för ändringens nya prov (`utslag.prov_forst` i kontraktet, uppgift 5.2): bara
#: `faller_forst` betyder att ett nytt prov föll mot basen och att alla gick mot ändringen.
PROV_FORST: tuple[str, ...] = ("faller_forst", "faller_inte_forst", "gar_inte_efter", "inga_nya_prov", "ej_kort")
#: Människans väg ur git (uppgift 6.4, `GitHubHttp.commits_med_numret`): grenen commits läses på,
#: hur många sidor om 100 som högst läses, och hur många commits med numret som läses hela.
COMMITGREN = "development"
COMMITSIDOR = 5
STORSTA_COMMITS = 20
_ARENDENUMRET = re.compile(r"[A-Z]{1,3}-[0-9A-Z]{1,12}")
#: Ärendenumret som publiceringens arbetsflöde godtar det (kontraktets `publicera.indata.arende`).
_ARENDENUMRET_KONTRAKT = re.compile(r"F-[A-Z0-9]{4,8}")
#: Kontraktets bildkrav (`bildkrav.utan_bilder`, version 3): en ändring i den här profilen som bara
#: rör filer under de här mapparna kräver inga bilder. Allt annat kräver bilder som förut.
UTAN_BILDER_PROFIL = "backend"
UTAN_BILDER_UNDER: tuple[str, ...] = ("snajp-support/",)


def _nu() -> datetime:
    return datetime.now(timezone.utc)


def ar_korningen(k: Any, namn: str, gren: str) -> bool:
    """Är körningen arbetsflödets körning med namnet, startad genom API:t från körar-repots
    huvudgren? Körningens namn (`run-name`) står i API:t som `display_title`."""
    return (isinstance(k, dict) and k.get("display_title") == namn and k.get("head_branch") == gren
            and k.get("event") == "workflow_dispatch")


async def sok_korningar(las_sida: Callable[[int], Awaitable[Any]], namn: str, gren: str,
                        *, sidor: int = STORSTA_SIDOR) -> list[dict[str, Any]]:
    """Körningarna med namnet, ur listan över arbetsflödets körningar (nyast först). Läser högst
    `sidor` sidor. Efter sidan med en träff läses en sida till, så att en dubblerad start som
    hamnat på nästa sida också kommer med; sedan slutar sökningen."""
    hittade: list[dict[str, Any]] = []
    for sida in range(1, sidor + 1):
        data = await las_sida(sida)
        korningar = (data.get("workflow_runs") or []) if isinstance(data, dict) else []
        traffar = [k for k in korningar if ar_korningen(k, namn, gren)]
        if hittade and not traffar:
            break
        hittade += traffar
        if len(korningar) < _PER_SIDA:
            break
    return hittade


def senaste_kontrollerna(korningar: Any) -> list[dict[str, Any]]:
    """Den senaste körningen per kontroll (appen och namnet). Listan för en commit behåller
    en kontroll som kördes om, till exempel när en ändringsbegärans text redigerats (`edited`) eller
    en människa kört om den: bara den senaste avgör om kontrollen är grön."""
    senaste: dict[tuple[Any, Any], dict[str, Any]] = {}
    for k in korningar if isinstance(korningar, list) else []:
        if not isinstance(k, dict):
            continue
        nyckel = ((k.get("app") or {}).get("id") if isinstance(k.get("app"), dict) else None, k.get("name"))
        tidigare = senaste.get(nyckel)
        if tidigare is None or _kontrollens_ordning(k) >= _kontrollens_ordning(tidigare):
            senaste[nyckel] = k
    return list(senaste.values())


def _kontrollens_ordning(k: dict[str, Any]) -> tuple[int, str]:
    """En senare körning har högre id hos GitHub; starttiden avgör bara när id saknas (en körning
    som köar har ännu ingen starttid)."""
    return (k["id"] if isinstance(k.get("id"), int) and not isinstance(k.get("id"), bool) else -1,
            str(k.get("started_at") or ""))


def _tillfalligt_avslag(svar: httpx.Response) -> bool:
    """Ett avslag som går över av sig självt: hastighetsgränsen (429, eller 403 med
    `x-ratelimit-remaining: 0` eller `retry-after`) och GitHubs egna fel (5xx)."""
    if svar.status_code == 429 or svar.status_code >= 500:
        return True
    return svar.status_code == 403 and (svar.headers.get("x-ratelimit-remaining") == "0"
                                        or "retry-after" in svar.headers)


async def skicka_start(post: Callable[[dict[str, Any]], Awaitable[httpx.Response]], ref: str,
                       inputs: dict[str, Any]) -> int | None:
    """Skickar "Create a workflow dispatch event" och ger körningens id när svaret bär det.

    `return_run_details` ber om körningens id (GitHubs ändringslogg 2026-02-19: med parametern svarar
    API:t 200 med `workflow_run_id`, utan den 204 utan kropp). Avvisar API:t anropet med 422 görs
    samma start en gång utan parametern: 422 betyder att ingen körning startades. Ett tillfälligt
    avslag kastar `httpx.HTTPStatusError` (rundan försöker igen), ett beständigt `StartenAvvisad`."""
    svar = await post({"ref": ref, "inputs": inputs, "return_run_details": True})
    if svar.status_code == 422:
        svar = await post({"ref": ref, "inputs": inputs})
    if svar.is_success:
        try:
            korningsid = svar.json().get("workflow_run_id")
        except (ValueError, AttributeError):
            return None
        return korningsid if isinstance(korningsid, int) and not isinstance(korningsid, bool) else None
    if _tillfalligt_avslag(svar) or svar.status_code < 400:
        svar.raise_for_status()
        raise httpx.HTTPStatusError(f"Oväntat svar {svar.status_code} på startanropet.", request=svar.request,
                                    response=svar)
    raise StartenAvvisad(svar.status_code)


def korningarnas_lage(korningar: list[dict[str, Any]]) -> Literal["pagar", "klar", "fel"]:
    """En körning som inte är avslutad gör läget pågående. Annars räcker en som lyckades (en
    dubblerad start som samtidighetsgruppen avbröt fäller inte den som gick). Annars fel."""
    if any(k.get("status") != "completed" for k in korningar):
        return "pagar"
    if any(k.get("conclusion") == "success" for k in korningar):
        return "klar"
    return "fel"
#: Fasta koder granskaren får ange som skäl. Fri text läses aldrig.
#: `text_ovanpa_felvag` och `fel_lage` underkänner på supportskillens arbetssätt (planen 2026-12-13,
#: uppgift 1.8): en text som förklarar bort felet i stället för att rätta vägen, och en rättning
#: ritad i fel läge (kontots sort eller läget underlaget anger). Fas 5 (kontraktets version 2):
#: `prov_faller_inte_forst` (uppgift 5.2), `kunskap_saknas` (5.5) och `sparr_utan_ifyllnad` (5.6).
GRANSKARENS_SKAL = frozenset({
    "test_rott", "bild_visar_fel", "konsolfel", "spill_i_sidled", "fel_vy", "oklar_andring", "tillganglighet",
    "text_saknar_oversattning", "utanfor_uppdraget", "text_ovanpa_felvag", "fel_lage",
    "prov_faller_inte_forst", "kunskap_saknas", "sparr_utan_ifyllnad",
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


def utan_bilder(filer: list[str], *, profil: str) -> bool:
    """Kräver ändringen inga bilder (kontraktets `bildkrav.utan_bilder`)? Bara i den profilen, och
    bara när varje fil ligger under en av mapparna. En ändring utan filer, eller en sökväg som är
    absolut, bär bakstreck eller en tom del, "." eller "..", kräver bilder."""
    if profil != UTAN_BILDER_PROFIL or not filer:
        return False
    for fil in filer:
        if not isinstance(fil, str) or fil.startswith("/") or "\\" in fil \
                or any(d in ("", ".", "..") for d in fil.split("/")):
            return False
        if not any(fil.startswith(mapp) for mapp in UTAN_BILDER_UNDER):
            return False
    return True


_DIFFHUVUD = re.compile(r"^diff --git a/(.+?) b/(.+)$")
#: En Python-fil i backenden, i den form grindens backendprofil godtar (inga "..", inga
#: ovanliga tecken). Bara sådana filer läses på bas (`GitHub.filens_innehall`).
BACKENDENS_PYTHON = re.compile(r"^snajp-support/(?:[\w-]+/)*[\w-]+\.py$")


def filer_i_diff(diff: str) -> list[str]:
    """Filerna en enhetlig diff rör, i diffens ordning: den nya sökvägen och, vid en flytt, den
    gamla. Samma tolkning som grindens (`app/ka/grind.py:tolka_diff`), så att dirigenten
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
    `{"beslut", "andring_sha256", "bilder", "vyer", "skal", "prov_forst"}`. Varje fält utanför
    formen, en kontrollsumma som inte är 64 hexadecimala tecken, ett okänt skäl eller ett
    `prov_forst` utanför `PROV_FORST` ger "vantar": ingenting släpps på en tvetydighet. Ett utslag
    utan `prov_forst` (den äldre formen) läses utan utfall, och då släpper dirigenten ingen
    backendändring. Vyn "okand" läses som den står (uppgift 5.2, en backendändring har den):
    dirigenten räknar bildkravet själv, och vyn "okand" täcker aldrig någon vy grinden räknat."""
    if not isinstance(data, dict) or set(data) - UTSLAGETS_FALT:
        return Granskning("vantar")
    beslut, summa = data.get("beslut"), data.get("andring_sha256")
    listor = [data.get(n, []) for n in ("bilder", "vyer", "skal")]
    if beslut not in ("ja", "nej") or not isinstance(summa, str) or not re.fullmatch(r"[0-9a-f]{64}", summa):
        return Granskning("vantar")
    if not all(isinstance(x, list) and all(isinstance(y, str) and len(y) <= 200 for y in x) for x in listor):
        return Granskning("vantar")
    prov_forst = data.get("prov_forst")
    if "prov_forst" in data and prov_forst not in PROV_FORST:
        return Granskning("vantar")
    bilder, vyer, skal = (tuple(x[:50]) for x in listor)
    if any(s not in GRANSKARENS_SKAL for s in skal):
        return Granskning("vantar")
    return Granskning(beslut, andring_sha256=summa, bilder=bilder, vyer=vyer, skal=skal, prov_forst=prov_forst)


@dataclass
class GitHubHttp:
    """GitHubs REST-API med dirigentens nyckel (`KA_KORAR_NYCKEL`, planens enda dirigentnyckel).
    `repo` är det publika repot ("ägare/namn"), som bara läses. `korar_repo` är det privata
    körar-repot, där nyckeln får starta och läsa arbetsflöden: publiceringen och ihopslagningen
    görs där, aldrig med en skrivnyckel till det publika repot."""

    repo: str
    nyckel: str
    korar_repo: str = ""
    #: Körar-repots huvudgren, den enda arbetsflödena startas från och körningar läses ur.
    korar_gren: str = "main"
    transport: httpx.AsyncBaseTransport | None = None
    bas: str = "https://api.github.com"
    nu: Callable[[], datetime] = _nu
    #: När varje körning (på sitt namn) startades härifrån, för synlighetsfristen. Bara i minnet:
    #: efter en omstart av tjänsten startas en körning som inte syns ännu en gång, och
    #: arbetsflödena gör ingenting nytt av en omstart med samma indata.
    _startade: dict[str, datetime] = field(default_factory=dict, repr=False)

    async def _anrop(self, metod: str, vag: str, *, accept: str = "application/vnd.github+json",
                     kasta: bool = True, **kw: Any) -> httpx.Response:
        async with httpx.AsyncClient(timeout=_TIDSTAK, transport=self.transport) as klient:
            svar = await klient.request(
                metod, f"{self.bas}{vag}",
                headers={"Authorization": f"Bearer {self.nyckel}", "Accept": accept,
                         "X-GitHub-Api-Version": "2022-11-28"},
                **kw,
            )
        if kasta:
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

    async def filens_innehall(self, sokvag: str, *, ref: str) -> str | None:
        """Filens text på en commit ("Get repository content" i rå form, `ref` i frågan). Bara en
        Python-fil i backenden och en commits hash godtas: inget annat behöver läsas här. 404
        ger None (filen finns inte på den commiten)."""
        if not re.fullmatch(r"[0-9a-f]{40}", ref or "") or not (
                BACKENDENS_PYTHON.fullmatch(sokvag or "") or sokvag in KUNSKAPENS_FILER):
            raise ValueError("Bara en Python-fil i backenden eller en av kunskapsfilens filer, på en commits hash.")
        try:
            svar = await self._anrop("GET", f"/repos/{self.repo}/contents/{sokvag}",
                                     accept="application/vnd.github.raw+json", params={"ref": ref})
        except httpx.HTTPStatusError as fel:
            if fel.response.status_code == 404:
                return None
            raise
        return svar.content.decode("utf-8", errors="replace")

    async def andring(self, nummer: int) -> Andring:
        pr = await self._pr(nummer)
        version = pr["head"]["sha"]
        korningar = senaste_kontrollerna((await self._anrop(
            "GET", f"/repos/{self.repo}/commits/{version}/check-runs", params={"per_page": 100})).json()
            .get("check_runs", []))
        if not korningar or any(k.get("status") != "completed" for k in korningar):
            kontroller = "vantar"
        elif all(k.get("conclusion") in ("success", "neutral", "skipped") for k in korningar):
            kontroller = "grona"
        else:
            kontroller = "roda"
        filer = [f["filename"] for f in (await self._anrop(
            "GET", f"/repos/{self.repo}/pulls/{int(nummer)}/files", params={"per_page": 100})).json()]
        ihopslagen = bool(pr.get("merged"))
        som = str(pr.get("merge_commit_sha") or "")
        return Andring(version=version, kontroller=kontroller, oppen=pr.get("state") == "open",
                       ihopslagen=ihopslagen, konflikt=pr.get("mergeable") is False,
                       vyer=vyer_for_filer(filer),
                       ihopslagen_som=som if ihopslagen and re.fullmatch(r"[0-9a-f]{40}", som) else None)

    async def innehaller(self, *, topp: str, version: str) -> bool:
        """"Compare two commits" (`version...topp`): status `ahead` eller `identical` betyder att
        `topp` innehåller `version`. Bara två commits hash godtas. Bara en läsning."""
        if not (re.fullmatch(r"[0-9a-f]{40}", topp or "") and re.fullmatch(r"[0-9a-f]{40}", version or "")):
            raise ValueError("Bara två commits hash jämförs.")
        jamfor = (await self._anrop("GET", f"/repos/{self.repo}/compare/{version}...{topp}",
                                    params={"per_page": 1})).json()
        return jamfor.get("status") in ("ahead", "identical")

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

    async def oppen_andring_for_gren(self, gren: str) -> int | None:
        agare = self.repo.split("/", 1)[0]
        prs = (await self._anrop("GET", f"/repos/{self.repo}/pulls",
                                 params={"head": f"{agare}:{gren}", "state": "open", "base": "development"})).json()
        return int(prs[0]["number"]) if prs else None

    async def commits_med_numret(self, arendenummer: str, *, sedan: datetime) -> list[Commit]:
        """Människans väg ur git (uppgift 6.4). "List commits" på development från `sedan`, högst
        `COMMITSIDOR` sidor, och för varje commit vars meddelande bär numret: "Get a commit" för
        filerna och "Compare two commits" (main...commiten) för om den nått main. Status `behind`
        eller `identical` betyder att main innehåller commiten. Bara läsningar i det publika repot."""
        if not _ARENDENUMRET.fullmatch(arendenummer or ""):
            raise ValueError("Ärendenumret har fel form.")
        if sedan.tzinfo is None:
            sedan = sedan.replace(tzinfo=timezone.utc)
        sedan_text = sedan.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        traffar: list[tuple[str, str]] = []
        for sida in range(1, COMMITSIDOR + 1):
            rader = (await self._anrop("GET", f"/repos/{self.repo}/commits", params={
                "sha": COMMITGREN, "since": sedan_text, "per_page": _PER_SIDA, "page": sida})).json()
            for c in rader if isinstance(rader, list) else []:
                sha = str((c or {}).get("sha") or "")
                meddelande = str(((c or {}).get("commit") or {}).get("message") or "")
                if re.fullmatch(r"[0-9a-f]{40}", sha) and bar_numret(meddelande, arendenummer):
                    traffar.append((sha, meddelande))
            if not isinstance(rader, list) or len(rader) < _PER_SIDA or len(traffar) >= STORSTA_COMMITS:
                break
        ut: list[Commit] = []
        for sha, meddelande in traffar[:STORSTA_COMMITS]:
            detalj = (await self._anrop("GET", f"/repos/{self.repo}/commits/{sha}")).json()
            filer = tuple(str(f.get("filename") or "") for f in (detalj.get("files") or []) if isinstance(f, dict))
            jamfor = (await self._anrop("GET", f"/repos/{self.repo}/compare/main...{sha}",
                                        params={"per_page": 1})).json()
            ut.append(Commit(sha=sha, meddelande=meddelande, filer=filer,
                             i_main=jamfor.get("status") in ("behind", "identical")))
        return ut

    def _kontrollera_korar_repo(self) -> None:
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", self.korar_repo or ""):
            raise ValueError("Körar-repot saknas: publiceringen och ihopslagningen startas och läses bara där.")

    async def _starta_arbetsflode(self, fil: str, namn: str, indata: dict[str, str | bool]) -> None:
        """Startar ett arbetsflöde i körar-repot ("Create a workflow dispatch event", dokumentationen
        läst 2026-12-14: högst 25 indata och 65 535 tecken; `skicka_start`). Körningen letas sedan på
        sitt namn, så körningens id i svaret används inte här.
        Indata har kontraktets typer: text, och sant eller falskt för en indata av typen boolean.
        Utan körar-repo startas ingenting. Tiden skrivs före anropet: går svaret förlorat räknas
        körningen ändå som pågående i synlighetsfristen. Avvisas starten (`StartenAvvisad`) tas
        tiden bort: ingen körning finns att vänta på."""
        self._kontrollera_korar_repo()
        if len(indata) > STORSTA_ANTAL_INDATA \
                or sum(len(k) + len(str(v)) for k, v in indata.items()) > STORSTA_INDATA_TECKEN:
            raise ValueError("Arbetsflödets indata är för stora.")
        self._startade[namn] = self.nu()

        async def post(kropp: dict[str, Any]) -> httpx.Response:
            return await self._anrop("POST", f"/repos/{self.korar_repo}/actions/workflows/{fil}/dispatches",
                                     json=kropp, kasta=False)

        try:
            await skicka_start(post, self.korar_gren, indata)
        except StartenAvvisad:
            self._startade.pop(namn, None)
            raise

    async def _korningens_lage(self, fil: str, namn: str) -> Arbetsflodets:
        """Arbetsflödets körning med namnet, ur körar-repots lista över körningar (högst
        `STORSTA_SIDOR` sidor). Ingen körning: pågående i synlighetsfristen efter en start
        härifrån, annars "saknas"."""
        self._kontrollera_korar_repo()

        async def las_sida(sida: int) -> Any:
            return (await self._anrop(
                "GET", f"/repos/{self.korar_repo}/actions/workflows/{fil}/runs",
                params={"event": "workflow_dispatch", "branch": self.korar_gren, "per_page": _PER_SIDA,
                        "page": sida, "exclude_pull_requests": "true"})).json()

        korningar = await sok_korningar(las_sida, namn, self.korar_gren)
        if korningar:
            return korningarnas_lage(korningar)
        startad = self._startade.get(namn)
        if startad is not None and self.nu() - startad <= SYNLIGHETSFRIST:
            return "pagar"
        return "saknas"

    async def publicera(self, *, arendenummer: str, varv: int, bas: str, kodkorning: str, andring_sha256: str,
                        rubrik: str, text: str, commitrad: str, omvand: bool = False, kunskap: bool = False,
                        kunskap_sha256: str | None = None) -> None:
        """Startar `publicera.yml` med kontraktets indata. Bara ärendenumret, id:n,
        kontrollsumman och de tre texterna som grinden prövat följer med: aldrig kundens text.
        Med `kunskap` (uppgift 5.5) också `kunskap` och kunskapsfilens kontrollsumma: körningen heter
        då `kunskapens_namn`, och den läggs aldrig på baklänges."""
        indata: dict[str, str | bool] = {
            "arende": arendenummer, "varv": str(int(varv)), "bas": bas, "kodkorning": kodkorning,
            "andring_sha256": andring_sha256, "rubrik": rubrik, "text": text, "commitrad": commitrad,
            "omvand": bool(omvand),
        }
        namn = publiceringens_namn(arendenummer, varv)
        if kunskap:
            if omvand or not re.fullmatch(r"[0-9a-f]{64}", kunskap_sha256 or ""):
                raise ValueError("Kunskapsfilen publiceras bara framlänges och med sin kontrollsumma.")
            indata.update({"kunskap": True, "kunskap_sha256": str(kunskap_sha256)})
            namn = kunskapens_namn(arendenummer, varv)
        await self._starta_arbetsflode(PUBLICERA, namn, indata)

    async def publiceringens_lage(self, *, arendenummer: str, varv: int, kunskap: bool = False,
                                  main: bool = False) -> Arbetsflodets:
        if kunskap and main:
            raise ValueError("Main-läget publicerar aldrig kunskapsfilen.")
        namn = (kunskapens_namn if kunskap else mains_namn if main else publiceringens_namn)(arendenummer, varv)
        return await self._korningens_lage(PUBLICERA, namn)

    async def publicera_main(self, *, arendenummer: str, varv: int, bas: str, kodkorning: str, andring_sha256: str,
                             commit: str, nummer: int) -> None:
        """Startar `publicera.yml` i main-läget (uppgift 8.2, kontraktets version 5). Bara
        ärendenumret, varvet, id:n, kontrollsumman, commiten och ändringsbegärans nummer i
        development följer med: ingen rubrik, text eller commitrad (kontraktets `tomma`), och aldrig
        `omvand` eller `kunskap` (`uteslutar`). Allt prövas mot kontraktets mönster före starten."""
        if not (_ARENDENUMRET_KONTRAKT.fullmatch(arendenummer or "")
                and isinstance(varv, int) and not isinstance(varv, bool) and 0 < varv <= 9999
                and re.fullmatch(r"[0-9a-f]{40}", bas or "") and re.fullmatch(r"[0-9a-f]{40}", commit or "")
                and bas != commit and re.fullmatch(r"[0-9A-Za-z-]{1,64}", kodkorning or "")
                and re.fullmatch(r"[0-9a-f]{64}", andring_sha256 or "")
                and isinstance(nummer, int) and not isinstance(nummer, bool) and 0 < nummer <= 9_999_999):
            raise ValueError("Main-lägets indata har fel form.")
        indata: dict[str, str | bool] = {
            "arende": arendenummer, "varv": str(varv), "bas": bas, "kodkorning": kodkorning,
            "andring_sha256": andring_sha256, "main": True, "commit": commit, "nummer": str(nummer),
        }
        await self._starta_arbetsflode(PUBLICERA, mains_namn(arendenummer, varv), indata)

    async def andring_mot_main(self, gren: str) -> int | None:
        """"List pull requests" med `head` (ägaren och grenen, så att en gren i ett annat repo aldrig
        räknas), `base` main och `state` all. Bara en ändringsbegäran vars mål är main, vars gren är
        `gren` och som kommer ur det publika repot självt räknas. Flera: den med högst nummer."""
        if not _MAINS_GREN.fullmatch(gren or ""):
            raise ValueError("Bara main-lägets gren ka/<ärende>-v<varv>-main.")
        agare = self.repo.split("/", 1)[0]
        prs = (await self._anrop("GET", f"/repos/{self.repo}/pulls",
                                 params={"head": f"{agare}:{gren}", "state": "all", "base": "main",
                                         "per_page": 10})).json()
        nummer = [
            int(pr["number"]) for pr in prs if isinstance(pr, dict) and isinstance(pr.get("number"), int)
            and (pr.get("base") or {}).get("ref") == "main" and (pr.get("head") or {}).get("ref") == gren
            and ((pr.get("head") or {}).get("repo") or {}).get("full_name") == self.repo
        ] if isinstance(prs, list) else []
        return max(nummer) if nummer else None

    async def sla_ihop(self, nummer: int, *, version: str) -> bool:
        """Startar `slaihop.yml` för exakt `version`, bara när ändringsbegäran är öppen mot
        development och grenens senaste commit är `version`. Arbetsflödet prövar samma sak igen
        och kontrollerna innan det slår ihop. Falskt när ändringen inte längre är den publicerade."""
        pr = await self._pr(nummer)
        if pr.get("state") != "open" or pr["head"]["sha"] != version or pr.get("base", {}).get("ref") != "development":
            return False
        await self._starta_arbetsflode(SLAIHOP, ihopslagningens_namn(nummer, version),
                                       {"nummer": str(int(nummer)), "version": version})
        return True

    async def ihopslagningens_lage(self, nummer: int, *, version: str) -> Arbetsflodets:
        return await self._korningens_lage(SLAIHOP, ihopslagningens_namn(nummer, version))


#: Variablerna en förhandsmiljö får ha. Inget annat skrivs, och en miljö som bär något annat rivs.
FORHANDSMILJONS_VARIABLER = ("NODE_ENV", "NEXT_TELEMETRY_DISABLED", "NEXT_PUBLIC_KA_PA",
                             "NEXT_PUBLIC_KA_APPENS_URSPRUNG", "KA_APPENS_URSPRUNG")


def miljonamn(arende_id: str) -> str:
    """Förhandsmiljöns namn hos Railway: `ka-` och ärendets id utan bindestreck, kortat."""
    return "ka-" + re.sub(r"[^0-9a-f]", "", str(arende_id).lower())[:12]


#: Railway sitter bakom Cloudflare, som svarar 403 (error 1010) på en klients förvalda
#: User-Agent (uppmätt för Python-urllib, scripts/railway.py:USER_AGENT). Samma namn som
#: driftskripten, så att anropen härifrån inte faller före nyckeln ens prövats.
RAILWAYS_USER_AGENT = "snajp-railway-client/1.0"
RAILWAYS_ADRESS = "https://backboard.railway.com/graphql/v2"
#: Frågan som bara en projektnyckel svarar på: vilken miljö nyckeln är bunden till.
_PROJEKTNYCKELNS_FRAGA = "query{ projectToken{ projectId environmentId } }"


async def railways_rubriker(
    nyckel: str, *, transport: httpx.AsyncBaseTransport | None = None, adress: str = RAILWAYS_ADRESS,
) -> dict[str, str]:
    """Rubrikerna som bär `KA_RAILWAY_NYCKEL`, efter nyckelns sort (som scripts/railway.py:auktorisering).

    En nyckel för kontot eller arbetsytan går som `Authorization: Bearer`. En projektnyckel går i
    `Project-Access-Token` och avvisas som Bearer. Sorten avgörs med frågan som bara en projektnyckel
    svarar på. Förhandsmiljöerna kräver en nyckel för arbetsytan: enligt Railways dokumentation är en
    projektnyckel bunden till EN miljö och når bara den, så den kan inte skapa en ny miljö per ärende
    (inte prövat här). Ett tillfälligt fel (429, 5xx) kastas, så att sorten avgörs vid nästa anrop."""
    async with httpx.AsyncClient(timeout=_TIDSTAK, transport=transport) as klient:
        svar = await klient.post(adress, headers={"Project-Access-Token": nyckel, "User-Agent": RAILWAYS_USER_AGENT},
                                 json={"query": _PROJEKTNYCKELNS_FRAGA, "variables": {}})
    if svar.status_code == 429 or svar.status_code >= 500:
        svar.raise_for_status()
    projektnyckel = False
    if svar.status_code == 200:
        try:
            data = svar.json()
        except ValueError:
            data = None
        if isinstance(data, dict):
            projektnyckel = bool((((data.get("data") or {}).get("projectToken")) or {}).get("projectId"))
    bar = {"Project-Access-Token": nyckel} if projektnyckel else {"Authorization": f"Bearer {nyckel}"}
    return {**bar, "User-Agent": RAILWAYS_USER_AGENT}


@dataclass
class RailwayHttp:
    """Förhandsmiljön per ärende hos Railway, efter mönstret i scripts/railway_crm_miljo.py: en
    TOM miljö (ingen kopia av development, som bär spegeln av produktionen), en webbtjänst ur
    grenen, en adress och bara variablerna i `FORHANDSMILJONS_VARIABLER`. Nyckeln ska vara en nyckel
    för arbetsytan: en projektnyckel är bunden till en miljö och kan inte skapa en ny per ärende.
    Rubriken väljs efter nyckelns sort (`railways_rubriker`), en gång per process."""

    projekt: str
    nyckel: str
    repo: str
    appens_ursprung: str
    transport: httpx.AsyncBaseTransport | None = None
    adress: str = RAILWAYS_ADRESS
    _rubriker: dict[str, str] | None = field(default=None, init=False, repr=False, compare=False)

    async def _gql(self, query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
        if self._rubriker is None:
            self._rubriker = await railways_rubriker(self.nyckel, transport=self.transport, adress=self.adress)
        async with httpx.AsyncClient(timeout=_TIDSTAK, transport=self.transport) as klient:
            svar = await klient.post(self.adress, headers=self._rubriker,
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


#: Fångsttjänsten ger själv upp efter 90 sekunder (granskare/src/fangst.js, TIDSGRANS_TOTAL). Anropet
#: väntar lite längre än så, så att tjänstens eget fel hinner fram, men aldrig för evigt.
FANGSTENS_TIDSGRANS = httpx.Timeout(120.0, connect=10.0)
#: Fångstens felkoder ser ut så här (granskare/README.md). En annan text i `fel` blir `okant`.
_FANGSTENS_KOD = re.compile(r"^[a-z_]{1,40}$")
#: Rubriken som bär biljetten till fångsten (granskare/src/grans.js, BILJETTRUBRIK).
BILJETTRUBRIK = "x-granskare-biljett"


def _fangstens_adress(url: Any) -> str | None:
    """GRANSKARE_URL som bas: http eller https, med värd och utan inloggning i adressen."""
    text = str(url or "").strip()
    try:
        delar = urlsplit(text)
    except ValueError:
        return None
    if delar.scheme not in ("http", "https") or not delar.hostname or delar.username or delar.password:
        return None
    return text


@dataclass
class FangstHttp:
    """Fångsttjänsten över HTTP (`POST /fanga`, granskare/README.md): nyckeln som Bearer och
    biljetten i sin egen rubrik, aldrig i adressen eller kroppen. Varken nyckeln, biljetten eller
    något ur svaret står i ett fel eller en logg härifrån."""

    url: str
    nyckel: str
    transport: httpx.AsyncBaseTransport | None = None
    tidsgrans: httpx.Timeout = field(default_factory=lambda: FANGSTENS_TIDSGRANS)

    async def fanga(self, *, adress: str, biljett: str) -> dict[str, Any]:
        bas = _fangstens_adress(self.url)
        if bas is None:
            raise FangstenFoll("vard_saknas")
        try:
            async with httpx.AsyncClient(timeout=self.tidsgrans, transport=self.transport,
                                         follow_redirects=False) as klient:
                svar = await klient.post(
                    f"{bas.rstrip('/')}/fanga",
                    headers={"Authorization": f"Bearer {self.nyckel}", BILJETTRUBRIK: biljett},
                    json={"adress": adress},
                )
        except httpx.HTTPError:
            raise FangstenFoll("natfel") from None
        try:
            data = svar.json()
        except ValueError:
            data = None
        fel = data.get("fel") if isinstance(data, dict) else None
        if svar.status_code != 200 or fel is not None:
            kod = fel if isinstance(fel, str) and _FANGSTENS_KOD.match(fel) else "okant"
            raise FangstenFoll(kod)
        if not isinstance(data, dict):
            raise FangstenFoll("fel_form")
        return data


def riktig_fangst(settings: Any, *, transport: httpx.AsyncBaseTransport | None = None) -> FangstHttp | None:
    """Fångsten, eller None när `GRANSKARE_PA` är av eller `GRANSKARE_URL` eller
    `GRANSKARE_NYCKEL` saknas eller är felformad."""
    if getattr(settings, "granskare_pa", False) is not True:
        return None
    url = _fangstens_adress(getattr(settings, "granskare_url", ""))
    nyckel = str(getattr(settings, "granskare_nyckel", "") or "")
    if url is None or not nyckel.strip():
        return None
    return FangstHttp(url=url, nyckel=nyckel, transport=transport)


#: Inställningarna de riktiga motparterna kräver, alla sex, också i skuggläget.
MOTPARTERNAS_FALT = ("ka_korar_repo", "ka_korar_nyckel", "ka_github_repo", "ka_railway_projekt",
                     "ka_railway_nyckel", "ka_appens_ursprung")


def saknade_motparter(settings: Any) -> list[str]:
    """Variablernas namn (`KA_KORAR_REPO` ...) för de motpartsinställningar som är tomma. Bara namn,
    aldrig värden, så att listan går att skriva i loggen."""
    return [f.upper() for f in MOTPARTERNAS_FALT if not str(getattr(settings, f, "") or "").strip()]


def riktiga_motparter(settings: Any, *, transport: httpx.AsyncBaseTransport | None = None) -> Motparter | None:
    """De riktiga motparterna, eller None när en inställning saknas eller KA_PA är av. Uppstarten
    anropar den genom `app.jobs.ka_dirigent.starta_ka_dirigent`."""
    from .korare import ActionsKorare  # korare.py läser formerna härifrån

    if not getattr(settings, "ka_pa", False) or saknade_motparter(settings):
        return None
    # En enda dirigentnyckel (planen 2026-12-13, uppgift 1.5): den startar och läser arbetsflöden
    # i körar-repot och läser det publika repot.
    github = GitHubHttp(repo=settings.ka_github_repo, nyckel=settings.ka_korar_nyckel,
                        korar_repo=settings.ka_korar_repo, transport=transport)
    korare = ActionsKorare(settings.ka_korar_repo, settings.ka_korar_nyckel, transport)
    # Agentens eget kostnadstak i uppdraget följer körningens tak i öre (uppgift 1.9), avrundat
    # nedåt, så att en körning aldrig får kosta mer än dirigenten räknar en död körning med.
    tak_ore = int(getattr(settings, "ka_tak_ore_korning", 0) or 0)
    if tak_ore > 0:
        korare.tak_kostnad_usd = math.floor(tak_ore * 100 / korare.ore_per_usd) / 100
    return Motparter(
        claude=korare,
        github=github,
        railway=RailwayHttp(projekt=settings.ka_railway_projekt, nyckel=settings.ka_railway_nyckel,
                            repo=settings.ka_github_repo, appens_ursprung=settings.ka_appens_ursprung,
                            transport=transport),
        # Granskarens fångst är valfri här: utan den blir granskningen en överlämning (K3).
        fangst=riktig_fangst(settings, transport=transport),
    )
