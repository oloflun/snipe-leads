"""Grinden för den kodande agentens ändringar (planen 2026-12-04, del L steg L3).

Reglerna bor här, i appen, så att api-tjänstens avbild bär dem: dirigenten läser modulen direkt
(`dirigent.las_grind`), och `scripts/ka_grind.py` är ett tunt omslag med samma kommandorad. Modulen
läser bara standardbiblioteket. Den är spärrad för den kodande agenten som resten av `app/ka/`.

Vanlig kod utan modell, utan nät och utan hemligheter. Den prövar en ändring som
den kodande agenten föreslår, innan granskaren ser den och innan något slås ihop:

  1. **Tillåtna filer.** Första versionen tar bara ändringar i gränssnittet:
     `components/`, `app/` utom `app/api/`, och `lib/crm/` utom serverdelarna.
  2. **Alltid spärrade filer.** `.github/`, `CODEOWNERS`, `db/`, `lib/auth*`,
     `proxy.ts`, `scripts/`, `snajp-support/`, beroendefilerna, `next.config*`,
     invarianterna, `waivers.yml`, projektreglerna, miljöfiler och allt som rör
     inloggningen. En spärrad fil fäller även om den ligger under ett tillåtet prefix.
  3. **Förbjudna konstruktioner** i de tillagda raderna: läsning av miljövariabler,
     serveråtgärder, import av databas-, inloggnings- eller servermoduler,
     absoluta adresser och nya värdar, `eval`, `new Function`, dynamisk import,
     och ett beroende som inte redan står i `package.json`.
  4. **Tak** på antal filer och ändrade rader. Bilder och binärer tas aldrig.
  5. **Kundens ord.** Inget av ärendets råa text får stå i ändringen, i
     commitraderna eller i ändringsbegärans text: repot är publikt. Prövas på
     fyra ord i följd och på varje adress, nummer och länk i ärendet.

Grindens regler ligger i samma publika repo som allt annat. Skyddet vilar därför
inte på att reglerna är hemliga, utan på att de håller.

## Två profiler (planen 2026-12-13, uppgift 5.1)

`granssnitt` är reglerna ovan, och förvalet. `backend` släpper dessutom Python under
`snajp-support/app/` och ändringens egna prov under `snajp-support/tests/` (bara
`test_*.py`, aldrig `tests/db`, invarianterna, provramen eller proven för den kodande
agenten och granskaren). Inloggningen och behörigheten, inställningarna, lagringen,
den kodande agenten, granskaren, uppstarten och hjälpens nyckel och artiklar är
spärrade (`BACKENDENS_SPARRADE`).

I backendprofilen läser grinden varje Python-fils **syntaxträd**, inte raderna: en
ändrad fil byggs ihop med sin version på `bas` (`bas_filer`, eller `--rot` med en
utcheckning av bas), en ny fil är hela sin text. Går filen inte att bygga ihop eller
läsa fälls ändringen. Bara noder som ändringen lagt till prövas, men namnen löses mot
hela filen, så att ett alias på en orörd rad inte döljer något. Fälls gör: nätanrop
och nätmoduler, läsning av miljön och inställningarna, dynamisk import och körning av
kod, processer och skrivna filer, lagringen och SQL som skriver, en ändrad importerad
modul eller klass, privata fält utanför sin klass, absoluta adresser (också hopfogade
av delar) och nya beroenden. Ett befintligt prov får bara läggas till, aldrig ändras
eller hoppas över. Kundens ord prövas som i gränssnittet.

## Kunskapsfilen (planen 2026-12-13, uppgift 5.5)

`prova_kunskap` prövar kunskapsfilen (`kunskap.patch`) för sig: bara filerna i
`KUNSKAPENS_FILER`, och i dem bara ändrad text och nya poster i hjälpartiklarna och deras
källistor, och nya frågor sist i facit (`HJALPFRAGOR` i snajp-support/tests/sokfragor.py).
Filernas syntaxträd före och efter jämförs: ingen ny sats, inget anrop, ingen import och inget
uttryck släpps. Kundens ord prövas som i rättningen.

## En ny spärr fylls i bakåt (planen 2026-12-13, uppgift 5.6)

I båda profilerna: en ändring som lägger ett nytt krav i utskickens grind (`SPARR_KRAV` i
beredskapens modul), eller ger ett befintligt krav ett annat krav eller fält, fälls om den inte i
samma ändring bär en ny migration som fyller i kravet bakåt för kunderna som redan finns. Registret
läses i sitt syntaxträd före och efter; går det inte att läsa, eller skapas ett krav utanför det,
fälls ändringen.

Användning (CI eller lokalt):

    python scripts/ka_grind.py --diff andring.diff --arende arende.txt \
        [--commits commitrader.txt] [--text pr.txt] [--profil backend --rot bas/] [--json]

`--arende` är ärendets råa text som dirigenten läst ur databasen; den skrivs
aldrig ut. Utfallet säger bara vilken regel som föll och var, aldrig vilken text
ur ärendet som träffade. Slutkod 0 = godkänd, 1 = fälld, 2 = fel i anropet.
"""

from __future__ import annotations

import argparse
import ast
import copy
import json
import re
import sys
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from pathlib import Path

#: Repots rot (i avbilden /srv, som speglar repot): package.json och snajp-support/requirements.txt
#: läses härifrån.
ROT = Path(__file__).resolve().parents[3]

#: Tak i första versionen. En ändring som behöver mer är inte en liten rättning.
MAX_FILER = 15
MAX_RADER = 400
#: Antal ord i följd ur ärendet som räknas som en träff.
ORD_I_FOLJD = 4

TILLATNA_PREFIX: tuple[str, ...] = ("components/", "app/", "lib/crm/")

#: (beskrivning, mönster mot sökvägen). Prövas före de tillåtna prefixen.
SPARRADE: list[tuple[str, re.Pattern[str]]] = [
    ("arbetsflödena och repots inställningar", re.compile(r"^\.github/")),
    ("ägarfilen", re.compile(r"(^|/)CODEOWNERS$")),
    ("databasen och migrationerna", re.compile(r"^db/")),
    ("inloggningen", re.compile(r"^lib/auth|(^|/)(auth|login|logga-in|inloggning|losenord|aterstall)(/|\.|$)|^lib/actions/auth")),
    ("proxyn och mellanlagret", re.compile(r"^(proxy|middleware)\.(ts|js)$")),
    ("skripten", re.compile(r"^scripts/")),
    ("backenden", re.compile(r"^snajp-support/")),
    ("serverns API-vägar", re.compile(r"^app/api/")),
    ("serverdelar i lib/crm", re.compile(r"^lib/crm/.*-server\.(ts|tsx)$")),
    (
        "beroendefilerna",
        re.compile(
            r"(^|/)(package\.json|package-lock\.json|pnpm-lock\.yaml|yarn\.lock|requirements[^/]*\.txt|"
            r"pyproject\.toml|poetry\.lock|\.npmrc)$"
        ),
    ),
    ("Next-inställningen", re.compile(r"^next\.config")),
    ("invarianterna", re.compile(r"(^|/)tests/invariants/|^ARCHITECTURE_INVARIANTS\.md$")),
    ("undantagen", re.compile(r"^waivers\.yml$")),
    (
        "projektreglerna",
        re.compile(r"^(CLAUDE|AGENTS?|GEMINI|DESIGN|SECURITY|DEPLOY)\.md$|^\.claude/|^\.agent-context/|/CLAUDE\.md$"),
    ),
    ("miljöfilerna", re.compile(r"(^|/)\.env")),
    ("bilder och binärer", re.compile(r"\.(png|jpe?g|gif|webp|avif|ico|svg|pdf|zip|woff2?|ttf|mp4|mov)$", re.IGNORECASE)),
]

#: (beskrivning, mönster mot en tillagd rad).
FORBJUDNA: list[tuple[str, re.Pattern[str]]] = [
    ("läser en miljövariabel", re.compile(r"\bprocess\s*\.\s*env\b|\bimport\.meta\.env\b")),
    ("serveråtgärd", re.compile(r"""^\s*["']use server["']""")),
    (
        "importerar en databas-, inloggnings- eller servermodul",
        re.compile(
            r"""(from|import|require\()\s*\(?\s*["'](@/lib/(db|auth|workspace|actions|data/|felrapport-server|vy)\b"""
            r"""|@/app/api/|server-only|next/headers|next-auth|pg|postgres|node:|fs|child_process|net|http|https)"""
        ),
    ),
    ("absolut adress eller ny värd", re.compile(r"""\b(?:https?|wss?|ftp)://|["'`]//[a-z0-9.-]+\.[a-z]{2,}""", re.IGNORECASE)),
    ("eval eller new Function", re.compile(r"\beval\s*\(|\bnew\s+Function\s*\(")),
    ("dynamisk import", re.compile(r"(?<![\w.])import\s*\(")),
    ("skriver rå HTML", re.compile(r"dangerouslySetInnerHTML")),
    ("läser kakor", re.compile(r"document\s*\.\s*cookie")),
]

#: Profilerna. `granssnitt` är förvalet och dagens regler.
PROFILER: tuple[str, ...] = ("granssnitt", "backend")

#: Backendprofilens tillåtna filer: Python under appen, och prov (`test_*.py`) under backendens
#: prov. Ett namn bär bara ord och bindestreck, så att ingen del av sökvägen kan vara "..".
_BACKENDENS_APP = re.compile(r"^snajp-support/app/(?:[\w-]+/)*[\w-]+\.py$")
_BACKENDENS_PROV = re.compile(r"^snajp-support/tests/(?:[\w-]+/)*test_\w+\.py$")

#: Spärrat i backendprofilen, utöver de gemensamma spärrarna (allt i `SPARRADE` utom backenden).
BACKENDENS_SPARRADE: list[tuple[str, re.Pattern[str]]] = [
    (
        "inloggningen och behörigheten",
        re.compile(r"^snajp-support/app/(api/(deps|keys|sakerhet|adminbevis|rate_limit|rate_limit_db)\.py|"
                   r"roller\.py|supportatkomst\.py|omfang\.py|tls\.py)$"),
    ),
    ("inställningarna", re.compile(r"^snajp-support/app/config\.py$")),
    ("lagringen", re.compile(r"^snajp-support/app/(storage/|redisnycklar\.py$)")),
    (
        "den kodande agenten",
        re.compile(r"^snajp-support/app/(ka/|jobs/ka_|felrapport\.py$|"
                   r"api/(felrapporter|plattformsarenden|admin_plattformsarenden)\.py$)"),
    ),
    ("granskaren", re.compile(r"^snajp-support/app/(granskare/|api/granskare\.py$|jobs/(granskare_gallring|proaktiva)\.py$)")),
    ("uppstarten och vägregistret", re.compile(r"^snajp-support/app/(main|vagregister)\.py$")),
    (
        "hjälpens nyckel och artiklar (artiklarna går i kunskapsfilen)",
        re.compile(r"^snajp-support/app/(api/hjalp\.py|hjalp_lagesbild\.py|tenants/snajp_hjalp(_crm)?\.py)$"),
    ),
    ("backendens skript", re.compile(r"^snajp-support/app/scripts/")),
    (
        "provramen och de skyddade proven",
        re.compile(r"^snajp-support/tests/(db|invariants|ka|granskare|fixtures)/|(^|/)conftest\.py$"),
    ),
]
_GEMENSAMMA_SPARRADE = [(vad, m) for vad, m in SPARRADE if vad != "backenden"]

#: Lägen git skriver för en symbolisk länk och en undermodul: aldrig en vanlig fil.
_LANKLAGEN = ("120000", "160000")

# -- Backendprofilens förbjudna konstruktioner i syntaxträdet ------------------------------------

NAT = "nätanrop"
MILJO = "läser en miljövariabel eller inställningarna"
DYNAMISKT = "dynamisk import, körning av kod eller kodens inre"
PROCESS = "kör en process eller skriver filer"
LAGRING = "ändrar eller når lagringen förbi dess metoder"
ADRESS = "absolut adress eller ny värd"
SQL = "skriver SQL utanför lagringen"
IMPORTERAD = "ändrar en importerad modul eller klass"
STJARNA = "importerar allt ur en modul"
PRIVAT = "läser ett privat fält utanför sin klass"
HOPPAR = "hoppar över ett prov"
PROVRAM = "ändrar provramen"
AVSLUTAR = "avslutar processen eller provkörningen"
UTBYTT = "byter ut något för resten av provkörningen"
MODULNIVA = "kör något på modulnivå när provfilen läses in: bara importer, definitioner och konstanter"
RADBRYTNING = "en radbrytning som läsarna av koden tolkar olika"
KODNING = "en kodning för källkoden som inte är utf-8"

#: Moduler som inte får importeras eller användas, per skäl. En modul räknas med sina undermoduler.
_MODULREGLER: tuple[tuple[str, tuple[str, ...]], ...] = (
    (NAT, ("socket", "ssl", "urllib.request", "urllib.error", "urllib.robotparser", "urllib3", "requests", "httpx",
           "httpcore", "aiohttp", "websockets", "websocket", "smtplib", "aiosmtplib", "imaplib", "aioimaplib",
           "poplib", "ftplib", "telnetlib", "xmlrpc", "http.client", "http.server", "http.cookiejar", "socketserver",
           "wsgiref", "uvicorn", "grpc", "paramiko", "dns", "asyncssh", "boto3", "botocore", "pycurl", "openai",
           "anthropic", "google", "mcp", "scrapegraph_py", "agents", "webbrowser", "logging.handlers")),
    (MILJO, ("dotenv", "pydantic_settings")),
    (DYNAMISKT, ("importlib", "imp", "runpy", "pkgutil", "zipimport", "builtins", "ctypes", "cffi", "pickle",
                 "_pickle", "marshal", "shelve", "dill", "code", "codeop", "inspect", "gc", "operator.attrgetter",
                 "operator.methodcaller", "logging.config", "pydoc", "typing.get_type_hints", "typing.ForwardRef",
                 "annotationlib")),
    (PROCESS, ("subprocess", "multiprocessing", "pty", "shutil", "signal", "resource", "tempfile", "dbm", "mmap",
               "io.open", "io.FileIO", "codecs.open", "logging.FileHandler", "logging.basicConfig", "posix", "nt")),
    (LAGRING, ("asyncpg", "psycopg", "psycopg2", "sqlalchemy", "sqlite3", "redis", "app.storage.postgres",
               "app.storage.lasskydd", "app.storage.oskopat", "app.storage.omfangsregister")),
)
#: Får importeras i ett prov men inte i appen: provet bygger inställningar, använder minnet och byter ut.
_BARA_I_PROVEN: tuple[tuple[str, str], ...] = (("app.config", MILJO), ("app.storage.memory", LAGRING),
                                               ("unittest.mock", DYNAMISKT))
#: Det ett prov får ta ur httpx: anropen går till appen i processen, aldrig ut på nätet.
_HTTPX_I_PROVEN = frozenset({"ASGITransport", "AsyncClient", "Client", "MockTransport", "Response", "Request",
                             "HTTPStatusError", "RequestError", "codes", "Headers", "URL", "Timeout"})
#: Moduler som får importeras men bara användas genom de här namnen.
_BEGRANSADE: dict[str, tuple[str, frozenset[str]]] = {
    "os": (PROCESS, frozenset({"path", "sep", "linesep", "pathsep", "curdir", "pardir", "extsep", "altsep",
                               "devnull", "name", "fspath", "fsencode", "fsdecode", "PathLike", "cpu_count",
                               "getpid", "stat", "listdir", "scandir", "walk", "SEEK_SET", "SEEK_CUR", "SEEK_END"})),
    "sys": (DYNAMISKT, frozenset({"version_info", "version", "hexversion", "platform", "maxsize", "byteorder",
                                  "float_info", "int_info", "exc_info", "getsizeof", "getrecursionlimit", "stdout",
                                  "stderr", "implementation"})),
}
#: Inbyggda namn som aldrig får användas.
_FARLIGA_NAMN = frozenset({"__import__", "exec", "eval", "compile", "globals", "locals", "vars", "breakpoint",
                           "__builtins__", "setattr", "delattr"})
#: Attribut som pekar in i koden själv, oavsett vad de läses på.
_INRE_ATTR = frozenset({"__dict__", "__globals__", "__builtins__", "__subclasses__", "__code__", "__bases__",
                        "__base__", "__mro__", "__getattribute__", "__closure__", "__func__", "__self__",
                        "__loader__", "__spec__", "__import__", "__reduce__", "__reduce_ex__", "__setattr__",
                        "__delattr__", "f_globals", "f_locals", "f_back", "f_builtins", "f_code", "gi_frame",
                        "cr_frame", "ag_frame", "tb_frame", "_getframe", "meta_path", "path_hooks"})
_MILJO_ATTR = frozenset({"environ", "environb", "getenv", "getenvb", "putenv", "unsetenv"})
_NAT_ATTR = frozenset({"open_connection", "open_unix_connection", "start_server", "start_unix_server",
                       "create_connection", "create_datagram_endpoint", "create_server", "create_unix_connection",
                       "sock_connect", "create_subprocess_exec", "create_subprocess_shell", "subprocess_exec",
                       "subprocess_shell"})
_FIL_ATTR = frozenset({"write_text", "write_bytes", "unlink", "rmdir", "chmod", "lchmod", "symlink_to",
                       "hardlink_to", "touch", "rmtree", "mkdir", "rename", "truncate", "extractall", "writestr"})
#: Lagringens anslutningar: förbi lagringens metoder.
_LAGRING_ATTR = frozenset({"pool"})
#: Inställningarna i appen, också genom en annan modul eller ett objekt som bär dem.
_INSTALLNINGAR_ATTR = frozenset({"settings", "get_settings", "Settings"})
#: Ett fält som bär en hemlighet, var det än läses.
_HEMLIGT_ATTR = re.compile(r"(?:^|_)(?:api_key|secret|password|passwd|refresh_token|access_token|private_key|"
                           r"unlock_key|database_url|redis_url|dsn)$", re.IGNORECASE)
#: Filer som bär processens miljö eller hemligheter.
_HEMLIG_SOKVAG = re.compile(r"/proc/|/run/secrets|(?:^|/)\.env\b")
#: Avslutar processen eller provkörningen (`pytest.exit` gör den grön).
_AVSLUT_ATTR = frozenset({"exit"})
_AVSLUTANDE_NAMN = frozenset({"exit", "quit", "SystemExit", "KeyboardInterrupt"})
#: Metoder som ändrar det de anropas på: på en importerad modul eller ett importerat värde ändrar de det.
_MUTERANDE = frozenset({"append", "extend", "insert", "remove", "pop", "popitem", "clear", "update", "add",
                        "discard", "setdefault", "sort", "reverse", "difference_update", "intersection_update",
                        "symmetric_difference_update"})
#: Nätets och processernas klienter under sina vanliga namn, när de nås genom en annan modul.
_KLIENTNAMN = frozenset({"AsyncClient", "Client", "ClientSession", "urlopen", "SMTP", "SMTP_SSL", "IMAP4",
                         "IMAP4_SSL", "Popen", "check_output", "check_call", "getoutput", "OpenAI", "AsyncOpenAI",
                         "Anthropic", "AsyncAnthropic"})
#: Klasser och funktioner som öppnar en fil med ett läge (ett läge som skriver skriver filen).
_OPPNARE = frozenset({"open", "ZipFile", "TarFile"})
#: Namn i ett prov som ändrar hur pytest läser och kör proven.
_PROVRAMENS_NAMN = frozenset({"pytest_plugins"})
#: Toppnamn som gäller hela provfilen: får inte läggas till i ett befintligt prov.
_HELA_FILENS_NAMN = frozenset({"pytestmark", "setup_module", "teardown_module", "setup_function",
                               "teardown_function", "setUpModule", "tearDownModule", "pytest_plugins"})
#: En kodning i källkodens två första rader (PEP 263).
_KODNINGSRAD = re.compile(r"^[ \t\f]*#.*?coding[:=][ \t]*([-\w.]+)")
#: Tecken som bryter en rad för någon läsare (Python läser ensamt \r, JavaScript också   och  ),
#: men inte för git och inte för grinden. I Python prövas bara \r.
_DOLDA_RADBRYTNINGAR = ("\r", " ", " ")
#: Namn på förbjudna eller begränsade moduler: läst som attribut på vad som helst är det en
#: modul som nås genom en annan (`pathlib.os`, en appmodul som importerat httpx).
_MODULATTR = frozenset({"os", "sys", "subprocess", "socket", "ssl", "builtins", "importlib", "shutil", "ctypes",
                        "httpx", "httpcore", "urllib", "urllib3", "aiohttp", "smtplib", "pickle",
                        "marshal", "runpy", "multiprocessing", "tempfile", "pty"})
#: Ett fält i en formatsträng ("{0.os.environ}"): namnen efter punkten läses som attribut.
_FORMATFALT = re.compile(r"\{([^{}]*)\}")
#: Ett läge för open som skriver.
_SKRIVLAGE = re.compile(r"^[rwxabtU+]*[wax+][rwxabtU+]*$")
_HOPPA_ATTR = frozenset({"skip", "skipif", "xfail", "importorskip"})
#: Det ett nytt prov får anropa på modulnivå (uppgift 5.2), och bara med konstanta argument: pytests
#: märken, fixturer och parametrar, och unittest.mocks ersättningar (som dekoratorer gäller de först
#: när provet körs). unittest.mock bara med namn: modulen har också anrop som verkar direkt
#: (`patch.stopall`, `seal`) och moduler den själv importerat (`mock.sys`).
_PROVETS_BYGGSTENAR = ("pytest.mark.",)
_PROVETS_BYGGSTENAR_EXAKT = frozenset({
    "pytest.fixture", "pytest.param", "pytest.approx",
    *(f"unittest.mock.{n}" for n in (
        "patch", "patch.object", "patch.dict", "patch.multiple", "Mock", "MagicMock", "AsyncMock",
        "NonCallableMock", "NonCallableMagicMock", "PropertyMock", "create_autospec", "call",
    )),
})
#: Inbyggda dekoratorer som bara bygger definitionen.
_INBYGGDA_DEKORATORER = frozenset({"staticmethod", "classmethod", "property"})
#: Uttryck som är konstanter: värden, namn och deras delar, och sammansättningar av dem. Ett anrop
#: är bara en konstant när det är en av provets byggstenar (`_PROVETS_BYGGSTENAR`).
_KONSTANTA_NODER = (ast.Constant, ast.Name, ast.Attribute, ast.Subscript, ast.Slice, ast.Tuple, ast.List, ast.Set,
                    ast.Dict, ast.UnaryOp, ast.BinOp, ast.JoinedStr, ast.FormattedValue, ast.Starred,
                    ast.expr_context, ast.operator, ast.unaryop)
#: Prov får tala med appen genom de här adresserna, som inte är någon värd.
_PROVENS_ADRESS = re.compile(r"^https?://(test|testserver)(/|$)")
_SQL_SOM_SKRIVER = re.compile(
    r"\b(insert\s+into|update\s+[\w.\"]+\s+set|delete\s+from|drop\s+(table|schema|index|function|policy|role|view|"
    r"trigger|extension)|alter\s+(table|role|policy|function|default|schema)|truncate\s|grant\s|revoke\s|"
    r"create\s+(table|policy|role|function|trigger|or\s+replace|extension))",
    re.IGNORECASE,
)
#: Namnen på backendens beroenden som de importeras, när paketets namn är ett annat.
_PAKETETS_MODUL = {"python_dotenv": "dotenv", "pyjwt": "jwt", "pyyaml": "yaml", "openai_agents": "agents",
                   "google_auth": "google", "python_multipart": "multipart", "scrapegraph_py": "scrapegraph_py",
                   "pydantic_settings": "pydantic_settings", "opentelemetry_api": "opentelemetry"}
#: Moduler som följer med ett beroende utan att stå i requirements.txt.
_MEDFOLJANDE = frozenset({"starlette", "multipart", "anyio", "sniffio", "typing_extensions"})

_IMPORT = re.compile(r"""(?:\bfrom\s+|^\s*import\s+|\brequire\s*\(\s*)["']([^"']+)["']""")
_ADRESS = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_LANK = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_NUMMER = re.compile(r"\d[\d \-]{4,}\d")
_ORD = re.compile(r"[0-9a-zåäöéü]+", re.IGNORECASE)


@dataclass
class Hunk:
    """Ett stycke av diffen: var det börjar i den gamla filen, och raderna med sin sort
    (" " sammanhang, "-" borttagen, "+" tillagd)."""

    gammal_start: int
    rader: list[tuple[str, str]] = field(default_factory=list)


@dataclass
class Fil:
    sokvag: str
    gammal_sokvag: str | None = None
    tillagda: list[tuple[int, str]] = field(default_factory=list)
    borttagna: int = 0
    binar: bool = False
    hunkar: list[Hunk] = field(default_factory=list)
    ny: bool = False
    borttagen: bool = False
    #: Ett läge git skriver för filen (t.ex. "120000", en symbolisk länk).
    lagen: list[str] = field(default_factory=list)


@dataclass
class Brist:
    regel: str
    var: str
    vad: str


def tolka_diff(text: str) -> list[Fil]:
    """En enhetlig diff (git diff) som filer med sina tillagda rader och stycken.

    Ett filhuvud (`--- `, `+++ `) läses bara före filens första stycke. Inne i ett stycke är
    en rad som börjar med `+++ ` en tillagd rad som börjar med `++ `: git lägger på den, så
    grinden läser den."""
    filer: list[Fil] = []
    aktuell: Fil | None = None
    hunk: Hunk | None = None
    radnr = 0
    # Bara \n skiljer rader, som för git: splitlines() bryter också vid \r, \x0c,   och fler,
    # och då läser grinden en annan fil än den git lägger på.
    alla = text.split("\n")
    if alla and alla[-1] == "":
        alla.pop()
    for rad in alla:
        if rad.endswith("\r"):
            rad = rad[:-1]
        if rad.startswith("diff --git "):
            m = re.match(r"diff --git a/(.+?) b/(.+)$", rad)
            aktuell = Fil(sokvag=m.group(2) if m else rad[11:])
            if m and m.group(1) != m.group(2):
                aktuell.gammal_sokvag = m.group(1)
            filer.append(aktuell)
            hunk = None
            continue
        if aktuell is None:
            continue
        if rad.startswith("@@"):
            m = re.match(r"@@ -(\d+)(?:,\d+)? \+(\d+)", rad)
            radnr = int(m.group(2)) if m else 0
            hunk = Hunk(gammal_start=int(m.group(1)) if m else 0)
            aktuell.hunkar.append(hunk)
            continue
        if hunk is None:
            # Filens huvud.
            if rad.startswith("Binary files") or rad.startswith("GIT binary patch"):
                aktuell.binar = True
            elif rad.startswith("rename from "):
                aktuell.gammal_sokvag = rad[len("rename from "):]
            elif rad.startswith(("new file mode ", "deleted file mode ", "new mode ", "old mode ")):
                aktuell.lagen.append(rad.rsplit(" ", 1)[-1])
                aktuell.ny = aktuell.ny or rad.startswith("new file mode ")
                aktuell.borttagen = aktuell.borttagen or rad.startswith("deleted file mode ")
            elif rad == "--- /dev/null":
                aktuell.ny = True
            elif rad == "+++ /dev/null":
                aktuell.borttagen = True
            continue
        if rad.startswith("Binary files") or rad.startswith("GIT binary patch"):
            aktuell.binar = True
        elif rad.startswith("\\"):
            continue  # "\ No newline at end of file"
        elif rad.startswith("+"):
            aktuell.tillagda.append((radnr, rad[1:]))
            hunk.rader.append(("+", rad[1:]))
            radnr += 1
        elif rad.startswith("-"):
            aktuell.borttagna += 1
            hunk.rader.append(("-", rad[1:]))
        else:
            # Sammanhang. En tom rad räknas som sammanhang med tomt innehåll.
            hunk.rader.append((" ", rad[1:]))
            radnr += 1
    return filer


def _sparr(sokvag: str, profil: str = "granssnitt") -> str | None:
    regler = SPARRADE if profil == "granssnitt" else _GEMENSAMMA_SPARRADE + BACKENDENS_SPARRADE
    for vad, monster in regler:
        if monster.search(sokvag):
            return vad
    return None


def _tillaten(sokvag: str, profil: str) -> str | None:
    """None när filen ligger där profilen tillåter ändringar, annars skälet."""
    if sokvag.startswith("snajp-support/"):
        if profil == "backend" and (_BACKENDENS_APP.match(sokvag) or _BACKENDENS_PROV.match(sokvag)):
            return None
        if profil == "backend":
            return "bara Python under snajp-support/app/ och prov (test_*.py) under snajp-support/tests/"
        return "utanför de tillåtna mapparna"
    return None if sokvag.startswith(TILLATNA_PREFIX) else "utanför de tillåtna mapparna"


def _sokvagens_brist(sokvag: str) -> str | None:
    """En sökväg som kan ta sig ut ur sin mapp: ".." eller "." som del, en absolut sökväg,
    bakstreck, tomma delar, citerade namn (git citerar ovanliga tecken) och styrtecken."""
    if not sokvag or sokvag.startswith(("/", '"')) or "\\" in sokvag or any(ord(t) < 32 for t in sokvag):
        return "sökvägen är absolut, citerad eller bär styrtecken"
    if any(del_ in ("", ".", "..") for del_ in sokvag.split("/")):
        return "sökvägen bär en tom del, '.' eller '..'"
    return None


def _beroenden(rot: Path = ROT) -> set[str]:
    try:
        paket = json.loads((rot / "package.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    return {*paket.get("dependencies", {}), *paket.get("devDependencies", {})}


def _paketnamn(specifierare: str) -> str | None:
    """Paketets namn för en import, eller None för en lokal import."""
    if specifierare.startswith((".", "/", "@/", "#")):
        return None
    delar = specifierare.split("/")
    return "/".join(delar[:2]) if specifierare.startswith("@") else delar[0]


def _py_beroenden(rot: Path = ROT) -> set[str]:
    """Modulnamnen för backendens beroenden i `snajp-support/requirements.txt`."""
    try:
        rader = (rot / "snajp-support" / "requirements.txt").read_text(encoding="utf-8").splitlines()
    except OSError:
        return set(_MEDFOLJANDE)
    namn: set[str] = set(_MEDFOLJANDE)
    for rad in rader:
        rad = rad.split("#", 1)[0].strip()
        m = re.match(r"[A-Za-z0-9_.-]+", rad)
        if m:
            paket = m.group(0).lower().replace("-", "_").replace(".", "_")
            namn.add(_PAKETETS_MODUL.get(paket, paket))
    return namn


# -- Backendprofilen: hela filen och dess syntaxträd ---------------------------------------------


def _lagg_pa(bas: str, hunkar: list[Hunk]) -> tuple[str, set[int]] | None:
    """Filen efter ändringen, och radnumren för det som lagts till. None när ett stycke inte
    stämmer mot bas: då är det inte den filen ändringen gäller."""
    gamla = [r[:-1] if r.endswith("\r") else r for r in bas.split("\n")]
    if gamla and gamla[-1] == "":
        gamla.pop()
    ut: list[str] = []
    tillagda: set[int] = set()
    pos = 0
    for hunk in hunkar:
        start = max(hunk.gammal_start - 1, 0) if any(t != "+" for t, _ in hunk.rader) else hunk.gammal_start
        if start < pos or start > len(gamla):
            return None
        ut.extend(gamla[pos:start])
        pos = start
        for typ, innehall in hunk.rader:
            innehall = innehall.rstrip("\r")
            if typ == "+":
                ut.append(innehall)
                tillagda.add(len(ut))
                continue
            if pos >= len(gamla) or gamla[pos] != innehall:
                return None
            pos += 1
            if typ == " ":
                ut.append(innehall)
    ut.extend(gamla[pos:])
    return "\n".join(ut) + "\n", tillagda


def _hela_filen(fil: Fil, bas_filer: Mapping[str, str] | None) -> tuple[str, set[int]] | Brist:
    """Python-filens text efter ändringen, och vilka rader som lagts till."""
    if fil.ny:
        rader = [r.rstrip("\r") for _, r in fil.tillagda]
        return "\n".join(rader) + "\n", set(range(1, len(rader) + 1))
    bas = (bas_filer or {}).get(fil.gammal_sokvag or fil.sokvag)
    if bas is None:
        return Brist("hela filen saknas", fil.sokvag, "filen på bas finns inte att läsa, så koden kan inte läsas hel")
    hel = _lagg_pa(bas, fil.hunkar)
    if hel is None:
        return Brist("passar inte bas", fil.sokvag, "ändringen stämmer inte mot filen på bas")
    return hel


def _paketet(sokvag: str) -> list[str]:
    """Modulens paket ur sökvägen: snajp-support/app/api/x.py ger ["app", "api"]."""
    return sokvag.removeprefix("snajp-support/").split("/")[:-1]


def _under(namn: str, modul: str) -> bool:
    return namn == modul or namn.startswith(modul + ".")


def _strang(nod: ast.AST, varden: Mapping[str, str] | None = None, djup: int = 0) -> str | None:
    """Texten ett uttryck bildar av sina kända delar: konstanter (också bytes och chr av ett tal),
    hopfogning med + och %, f-strängar, "".join av en lista, .format, .decode, [::-1] och namn
    som tilldelats en känd text i filen (`varden`). Okända delar räknas som tomma, så att
    "https:/" + x + "/värd" ändå läses som en adress."""
    if djup > 20:
        return None

    def s(barn: ast.AST) -> str | None:
        return _strang(barn, varden, djup + 1)

    if isinstance(nod, ast.Constant):
        if isinstance(nod.value, bytes):
            return nod.value.decode("latin-1")
        return nod.value if isinstance(nod.value, str) else None
    if isinstance(nod, ast.Name):
        return (varden or {}).get(nod.id)
    if isinstance(nod, ast.BinOp) and isinstance(nod.op, (ast.Add, ast.Mod)):
        vanster, hoger = s(nod.left), s(nod.right)
        if vanster is None and hoger is None:
            return None
        if isinstance(nod.op, ast.Mod) and vanster is not None and hoger is not None and "%s" in vanster:
            return vanster.replace("%s", hoger, 1)
        return (vanster or "") + (hoger or "")
    if isinstance(nod, ast.JoinedStr):
        return "".join(s(v.value if isinstance(v, ast.FormattedValue) else v) or "" for v in nod.values)
    if (isinstance(nod, ast.Subscript) and isinstance(nod.slice, ast.Slice) and nod.slice.lower is None
            and nod.slice.upper is None and isinstance(nod.slice.step, ast.UnaryOp)):
        text = s(nod.value)
        return text[::-1] if text is not None else None
    if isinstance(nod, ast.Call):
        func = nod.func
        if isinstance(func, ast.Name) and func.id == "chr" and len(nod.args) == 1 \
                and isinstance(nod.args[0], ast.Constant) and isinstance(nod.args[0].value, int):
            try:
                return chr(nod.args[0].value)
            except (ValueError, OverflowError):
                return None
        if not isinstance(func, ast.Attribute):
            return None
        if func.attr == "join" and nod.args and isinstance(nod.args[0], (ast.List, ast.Tuple)):
            sep = s(func.value)
            delar = [s(e) for e in nod.args[0].elts]
            if sep is not None and any(d is not None for d in delar):
                return sep.join(d or "" for d in delar)
        if func.attr in ("decode", "encode", "strip", "lower", "upper", "casefold"):
            return s(func.value)
        if func.attr == "format":
            mall = s(func.value)
            if mall is None:
                return None
            argument = iter([s(a) or "" for a in nod.args])
            return _FORMATFALT.sub(lambda m: next(argument, ""), mall)
    return None


_STRANGNODER = (ast.Constant, ast.BinOp, ast.JoinedStr, ast.Call, ast.Subscript)


def _varden(trad: ast.Module) -> dict[str, str]:
    """Namn som tilldelas en känd text någonstans i filen (`a = "x"`, `a += "y"`). Ett namn som
    tilldelas flera gånger bär alla sina texter, åtskilda av en radbrytning. Två varv, så att ett
    namn byggt av ett annat namn också blir känt."""
    varden: dict[str, str] = {}
    for _ in range(2):
        nya: dict[str, list[str]] = {}
        for nod in ast.walk(trad):
            if isinstance(nod, (ast.Assign, ast.AnnAssign)) and nod.value is not None:
                mal = nod.targets if isinstance(nod, ast.Assign) else [nod.target]
                text = _strang(nod.value, varden)
                if text is not None:
                    for m in mal:
                        if isinstance(m, ast.Name):
                            nya.setdefault(m.id, []).append(text)
            elif isinstance(nod, ast.AugAssign) and isinstance(nod.op, ast.Add) and isinstance(nod.target, ast.Name):
                text = _strang(nod.value, varden)
                if text is not None:
                    tidigare = nya.setdefault(nod.target.id, [varden.get(nod.target.id, "")])
                    tidigare[-1] += text
        varden = {namn: "\n".join(texter) for namn, texter in nya.items()}
    return varden


class _Pygranskning:
    """Prövar det en ändring lagt till i en Python-fil, med namnen lösta mot hela filen."""

    def __init__(self, sokvag: str, trad: ast.Module, tillagda: set[int], *, prov: bool,
                 py_beroenden: set[str], ny: bool = True) -> None:
        self.sokvag, self.trad, self.tillagda, self.prov = sokvag, trad, tillagda, prov
        self.py_beroenden, self.ny = py_beroenden, ny
        self.varden = _varden(trad)
        self.brister: list[Brist] = []
        self.namn: dict[str, str] = {}
        self.foralder: dict[int, ast.AST] = {}
        self.godkanda: set[int] = set()  # namnnoder i ett anrop som prövats och godkänts
        for nod in ast.walk(trad):
            for barn in ast.iter_child_nodes(nod):
                self.foralder[id(barn)] = nod
            if isinstance(nod, ast.Import):
                for a in nod.names:
                    self.namn[a.asname or a.name.split(".")[0]] = a.name if a.asname else a.name.split(".")[0]
            elif isinstance(nod, ast.ImportFrom):
                modul = self._modul(nod)
                for a in nod.names:
                    if a.name != "*" and modul:
                        self.namn[a.asname or a.name] = f"{modul}.{a.name}"

    # -- hjälp ----------------------------------------------------------------------------

    def _rord(self, nod: ast.AST) -> bool:
        forsta = getattr(nod, "lineno", None)
        if forsta is None:
            return False
        sista = getattr(nod, "end_lineno", None) or forsta
        return any(r in self.tillagda for r in range(forsta, sista + 1))

    def _brist(self, nod: ast.AST, vad: str, regel: str = "förbjuden konstruktion") -> None:
        self.brister.append(Brist(regel, f"{self.sokvag}:{getattr(nod, 'lineno', 0)}", vad))

    def _modul(self, nod: ast.ImportFrom) -> str | None:
        if not nod.level:
            return nod.module
        paket = _paketet(self.sokvag)
        if nod.level - 1 > len(paket):
            return None
        bas = paket[: len(paket) - (nod.level - 1)]
        return ".".join([*bas, *([nod.module] if nod.module else [])]) or None

    def _kval(self, nod: ast.AST) -> str | None:
        """Det fullständiga namnet ett uttryck pekar på, när det går att lösa ur importerna."""
        if isinstance(nod, ast.Name):
            return self.namn.get(nod.id)
        if isinstance(nod, ast.Attribute):
            bas = self._kval(nod.value)
            return f"{bas}.{nod.attr}" if bas else None
        return None

    def _modulens_skal(self, namn: str) -> str | None:
        topp = namn.split(".")[0]
        if topp.startswith("_") and topp != "__future__":
            return DYNAMISKT  # standardbibliotekets inre moduler (_io, _socket, _posixsubprocess …)
        if self.prov and _under(namn, "httpx"):
            rest = namn[len("httpx"):].lstrip(".")
            return None if not rest or rest.split(".")[0] in _HTTPX_I_PROVEN else NAT
        for vad, moduler in _MODULREGLER:
            if any(_under(namn, m) for m in moduler):
                return vad
        if not self.prov:
            for modul, vad in _BARA_I_PROVEN:
                if _under(namn, modul):
                    return vad
        return None

    @staticmethod
    def _sakert_attribut(namn: str) -> bool:
        return not (namn.startswith("__") or namn in _INRE_ATTR or namn in _MILJO_ATTR or namn in _NAT_ATTR
                    or namn in _FIL_ATTR or namn in _MODULATTR or namn in _LAGRING_ATTR
                    or namn in _INSTALLNINGAR_ATTR or namn in _AVSLUT_ATTR or bool(_HEMLIGT_ATTR.search(namn)))

    # -- prövningen -----------------------------------------------------------------------

    def kor(self) -> list[Brist]:
        for nod in ast.walk(self.trad):
            if isinstance(nod, ast.Call):
                self._anrop(nod)
        for nod in ast.walk(self.trad):
            if not self._rord(nod):
                continue
            if isinstance(nod, (ast.Import, ast.ImportFrom)):
                self._import(nod)
            elif isinstance(nod, ast.Name):
                self._namn_(nod)
            elif isinstance(nod, ast.Attribute):
                self._attribut(nod)
            elif isinstance(nod, (ast.Assign, ast.AugAssign, ast.AnnAssign, ast.Delete)):
                self._tilldelning(nod)
                if isinstance(nod, ast.AugAssign) and isinstance(nod.target, ast.Name):
                    self._text(nod.target)  # `a += "…"`: hela texten namnet bär efteråt
            elif isinstance(nod, (ast.FunctionDef, ast.AsyncFunctionDef)) and nod.name.startswith("pytest_"):
                self._brist(nod, PROVRAM)  # en krok som en provfil kan ladda in ur appen
            if isinstance(nod, _STRANGNODER):
                # Varje text för sig och varje hopfogning hel: samma fynd på samma rad räknas en gång.
                self._text(nod)
        if self.prov:
            self._provets_toppniva()
        return self.brister

    def _import(self, nod: ast.Import | ast.ImportFrom) -> None:
        if isinstance(nod, ast.Import):
            fulla = [(a.name, a.name.split(".")[0], True) for a in nod.names]
        else:
            modul = self._modul(nod)
            if modul is None:
                self._brist(nod, DYNAMISKT)
                return
            if any(a.name == "*" for a in nod.names):
                self._brist(nod, STJARNA)
            fulla = [(f"{modul}.{a.name}", modul.split(".")[0], not nod.level) for a in nod.names if a.name != "*"]
            fulla.append((modul, modul.split(".")[0], not nod.level))
            for a in nod.names:
                # Ett namn som en annan modul själv importerat (`from app.leads.listvy import os`):
                # samma regler som när namnet läses som attribut.
                skal = self._attributets_skal(a.name, ur_modul=modul)
                if a.name != "*" and skal:
                    self._brist(nod, skal)
            if modul in _BEGRANSADE:
                vad, tillatna = _BEGRANSADE[modul]
                if any(a.name == "*" or a.name not in tillatna for a in nod.names):
                    self._brist(nod, vad)
        for namn, topp, absolut in fulla:
            skal = self._modulens_skal(namn)
            if skal:
                self._brist(nod, skal)
            if absolut and topp not in sys.stdlib_module_names and topp not in ("app", "tests", "__future__") \
                    and topp not in self.py_beroenden:
                self.brister.append(Brist("nytt beroende", f"{self.sokvag}:{nod.lineno}",
                                          f"{topp} står inte i snajp-support/requirements.txt"))

    def _namn_(self, nod: ast.Name) -> None:
        if nod.id in _FARLIGA_NAMN:
            self._brist(nod, DYNAMISKT)
        elif nod.id in _AVSLUTANDE_NAMN:
            self._brist(nod, AVSLUTAR)
        elif nod.id in _PROVRAMENS_NAMN:
            self._brist(nod, PROVRAM)
        elif nod.id in ("getattr", "hasattr") and id(nod) not in self.godkanda:
            self._brist(nod, DYNAMISKT)
        elif nod.id == "open" and id(nod) not in self.godkanda:
            self._brist(nod, PROCESS)
        kval = self.namn.get(nod.id)
        if kval is None:
            return
        skal = self._modulens_skal(kval)
        if skal:
            self._brist(nod, skal)
        begransad = _BEGRANSADE.get(kval)
        if begransad:
            foralder = self.foralder.get(id(nod))
            if not (isinstance(foralder, ast.Attribute) and foralder.value is nod and foralder.attr in begransad[1]):
                self._brist(nod, begransad[0])
        elif kval.split(".")[0] in _BEGRANSADE and "." in kval:
            # Ett namn som importerats ur os eller sys: samma lista gäller.
            modul, attr = kval.split(".", 1)
            if attr.split(".")[0] not in _BEGRANSADE[modul][1]:
                self._brist(nod, _BEGRANSADE[modul][0])

    def _attributets_skal(self, namn: str, *, ur_modul: str | None) -> str | None:
        """Skälet att ett namn inte får tas ur en modul eller ett värde, eller None."""
        if namn in _MILJO_ATTR or _HEMLIGT_ATTR.search(namn) or (not self.prov and namn in _INSTALLNINGAR_ATTR):
            return MILJO
        if namn in _NAT_ATTR or (namn in _KLIENTNAMN and not (self.prov and ur_modul == "httpx")):
            return NAT
        if namn in _FIL_ATTR:
            return PROCESS
        if namn in _LAGRING_ATTR:
            return LAGRING
        if namn in _AVSLUT_ATTR:
            return AVSLUTAR
        if namn in _MODULATTR or namn in _INRE_ATTR or namn.startswith("__"):
            return DYNAMISKT
        return None

    def _attribut(self, nod: ast.Attribute) -> None:
        attr = nod.attr
        if attr in _KLIENTNAMN and not (self.prov and self._kval(nod.value) == "httpx"):
            self._brist(nod, NAT)
        if attr in _INRE_ATTR:
            self._brist(nod, DYNAMISKT)
        if attr in _MILJO_ATTR:
            self._brist(nod, MILJO)
        if attr in _NAT_ATTR:
            self._brist(nod, NAT)
        if attr in _FIL_ATTR:
            self._brist(nod, PROCESS)
        if attr in _LAGRING_ATTR:
            self._brist(nod, LAGRING)
        if _HEMLIGT_ATTR.search(attr) or (not self.prov and attr in _INSTALLNINGAR_ATTR):
            self._brist(nod, MILJO)
        if attr in _AVSLUT_ATTR:
            self._brist(nod, AVSLUTAR)
        if self.prov and attr in _HOPPA_ATTR:
            self._brist(nod, HOPPAR)
        if self.prov and attr == "start":
            # mock.patch(...).start() utan stop gäller alla prov som körs efter.
            self._brist(nod, UTBYTT)
        if (not self.prov and attr.startswith("_") and not (attr.startswith("__") and attr.endswith("__"))
                and not (isinstance(nod.value, ast.Name) and nod.value.id in ("self", "cls"))):
            self._brist(nod, PRIVAT)
        if attr in _MODULATTR and not self._byts_ut_i_provet(nod):
            self._brist(nod, DYNAMISKT)
        bas = self._kval(nod.value)
        if bas in _BEGRANSADE and attr not in _BEGRANSADE[bas][1]:
            self._brist(nod, _BEGRANSADE[bas][0])
        if self.prov and bas == "httpx" and attr not in _HTTPX_I_PROVEN:
            self._brist(nod, NAT)
        # Hela kedjan: `import urllib` och sedan `urllib.request.urlopen`, eller `operator.attrgetter`.
        if bas:
            skal = self._modulens_skal(f"{bas}.{attr}")
            if skal:
                self._brist(nod, skal)

    def _byts_ut_i_provet(self, nod: ast.Attribute) -> bool:
        """Ett prov som byter ut en moduls nätklient (`monkeypatch.setattr(modul.httpx, ...)`,
        `patch.object(modul.smtplib, ...)`): modulen är bara första argumentet, inget anropas på den."""
        foralder = self.foralder.get(id(nod))
        return (self.prov and isinstance(foralder, ast.Call) and bool(foralder.args) and foralder.args[0] is nod
                and isinstance(foralder.func, ast.Attribute) and foralder.func.attr in ("setattr", "object"))

    def _anrop(self, nod: ast.Call) -> None:
        """Anrop vars namn prövas här och godkänns, så att namnet inte fälls ensamt."""
        func = nod.func
        if isinstance(func, ast.Name) and func.id == "open":
            lage = nod.args[1] if len(nod.args) > 1 else next((k.value for k in nod.keywords if k.arg == "mode"), None)
            if lage is None or (isinstance(lage, ast.Constant) and isinstance(lage.value, str)
                                and not set(lage.value) & set("wax+")):
                self.godkanda.add(id(func))
        elif isinstance(func, ast.Name) and func.id in ("getattr", "hasattr"):
            if (len(nod.args) >= 2 and isinstance(nod.args[1], ast.Constant) and isinstance(nod.args[1].value, str)
                    and self._sakert_attribut(nod.args[1].value)
                    and self._kval(nod.args[0]) not in _BEGRANSADE):
                self.godkanda.add(id(func))
        elif self._rord(nod) and (
                (isinstance(func, ast.Attribute) and func.attr in _OPPNARE)
                or (isinstance(func, ast.Name) and func.id != "open"
                    and (self._kval(func) or "").rsplit(".", 1)[-1] in _OPPNARE)):
            # Path(...).open("w"), ZipFile(sökväg, "w") och liknande: ett läge som skriver, eller ett
            # läge som inte går att läsa.
            nyckellagen = [k.value for k in nod.keywords if k.arg == "mode"]
            if any(k.arg is None for k in nod.keywords) or any(
                    not (isinstance(lage, ast.Constant) and isinstance(lage.value, str)) for lage in nyckellagen):
                self._brist(nod, PROCESS)
            for lage in [*nod.args[:2], *nyckellagen]:
                if isinstance(lage, ast.Constant) and isinstance(lage.value, str) and _SKRIVLAGE.fullmatch(lage.value):
                    self._brist(nod, PROCESS)
        kval = self._kval(func)
        if self.prov and kval in ("httpx.AsyncClient", "httpx.Client") and self._rord(nod) \
                and not any(k.arg == "transport" for k in nod.keywords):
            self._brist(nod, NAT)
        if isinstance(func, ast.Attribute) and func.attr in _MUTERANDE and self._rord(nod):
            # listvy.REGLER.update(...), en importerad mängd som får .add(...): samma som en tilldelning.
            rot = func.value
            while isinstance(rot, (ast.Attribute, ast.Subscript)):
                rot = rot.value
            if isinstance(rot, ast.Name) and rot.id in self.namn:
                self._brist(nod, IMPORTERAD)

    def _tilldelning(self, nod: ast.AST) -> None:
        mal: list[ast.AST] = []
        if isinstance(nod, ast.Assign):
            mal = list(nod.targets)
        elif isinstance(nod, (ast.AugAssign, ast.AnnAssign)):
            mal = [nod.target]
        elif isinstance(nod, ast.Delete):
            mal = list(nod.targets)
        while mal:
            m = mal.pop()
            if isinstance(m, (ast.Tuple, ast.List)):
                mal.extend(m.elts)
                continue
            if isinstance(m, ast.Starred):
                mal.append(m.value)
                continue
            if not isinstance(m, (ast.Attribute, ast.Subscript)):
                continue
            rot = m
            while isinstance(rot, (ast.Attribute, ast.Subscript)):
                rot = rot.value
            if isinstance(rot, ast.Name) and rot.id in self.namn:
                self._brist(nod, IMPORTERAD)

    def _text(self, nod: ast.AST) -> None:
        text = _strang(nod, self.varden)
        if not text:
            return
        if self._kod_i_texten(text):
            self._brist(nod, DYNAMISKT)
        if _HEMLIG_SOKVAG.search(text):
            self._brist(nod, MILJO)
        if "://" in text and not (self.prov and _PROVENS_ADRESS.match(text)):
            self._brist(nod, ADRESS)
        if _SQL_SOM_SKRIVER.search(text):
            self._brist(nod, SQL)
        # En formatsträng läser attribut ur sina fält: "{0.os.environ}".format(modul).
        for falt in _FORMATFALT.findall(text):
            namn = re.split(r"[!:]", falt, maxsplit=1)[0]
            if any(not self._sakert_attribut(a) for a in re.findall(r"\.\s*([A-Za-z_]\w*)", namn)):
                self._brist(nod, DYNAMISKT)
                break

    def _kod_i_texten(self, text: str, djup: int = 0) -> bool:
        """En text som är ett anrop med något förbjudet i (`"os.system('x')"`): en annotering
        som text, och annat som typkontrollen, pydantic eller FastAPI läser, körs med eval."""
        if djup > 3 or "(" not in text or len(text) > 2000:
            return False
        try:
            trad = ast.parse(text.strip(), mode="eval")
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            return False
        noder = list(ast.walk(trad))
        if not any(isinstance(n, ast.Call) for n in noder):
            return False
        for n in noder:
            if isinstance(n, ast.Name):
                kval = self.namn.get(n.id)
                if n.id in _FARLIGA_NAMN or n.id in ("getattr", "open", "chr") or n.id in _AVSLUTANDE_NAMN or (
                        kval and (kval in _BEGRANSADE or self._modulens_skal(kval))):
                    return True
            elif isinstance(n, ast.Attribute) and not self._sakert_attribut(n.attr):
                return True
            elif isinstance(n, ast.Constant) and isinstance(n.value, str) and self._kod_i_texten(n.value, djup + 1):
                return True
        return False

    def _provets_toppniva(self) -> None:
        """Ett befintligt prov får bara läggas till: en ny toppnod ska vara tillagd hel, och den
        får inte ta namnet från ett befintligt prov (det senare skriver över det förra)."""
        orörda: set[str] = set()
        orörda_importer: dict[str, str] = {}
        nya: list[tuple[ast.stmt, set[str]]] = []
        for nod in self.trad.body:
            forsta = min([nod.lineno, *[d.lineno for d in getattr(nod, "decorator_list", [])]])
            rader = set(range(forsta, (nod.end_lineno or nod.lineno) + 1))
            namn = _toppnamn(nod)
            if any(n.startswith("pytest_") for n in namn) and rader & self.tillagda:
                self._brist(nod, PROVRAM)
            if not rader & self.tillagda:
                orörda |= namn
                orörda_importer.update(self._importens_namn(nod))
            elif rader <= self.tillagda:
                nya.append((nod, namn))
                if not self._laddas_stilla(nod):
                    # Det som står på modulnivå körs när pytest läser in filen, före och mellan alla
                    # prov, och kan ändra hur de går (uppgift 5.2).
                    self._brist(nod, MODULNIVA)
                if not self.ny and (namn & _HELA_FILENS_NAMN or any(
                        "fixture" in ast.unparse(d) for d in getattr(nod, "decorator_list", []))):
                    # En fixtur eller ett märke för hela filen ändrar de prov som redan står där.
                    self._brist(nod, "ett befintligt prov ändras: ett prov får bara läggas till",
                                regel="ändrat prov")
            else:
                self._brist(nod, "ett befintligt prov ändras: ett prov får bara läggas till", regel="ändrat prov")
        for nod, namn in nya:
            # Samma import en gång till binder namnet till samma sak och ändrar inget.
            samma = {n for n, kalla in self._importens_namn(nod).items() if orörda_importer.get(n) == kalla}
            if (namn - samma) & orörda:
                self._brist(nod, "ett nytt prov tar ett namn från det befintliga", regel="ändrat prov")

    def _laddas_stilla(self, nod: ast.stmt) -> bool:
        """Kör satsen ingenting när filen läses in? Bara importer, definitioner, konstanter och
        en dokumentsträng. En definitions dekoratorer, standardvärden, annoteringar och basklasser
        körs vid inläsningen och ska också vara konstanter; kroppen körs först när provet körs.
        En klasskropp körs vid inläsningen och prövas sats för sats."""
        if isinstance(nod, (ast.Import, ast.ImportFrom, ast.Pass)):
            return True
        if isinstance(nod, ast.Expr):
            return isinstance(nod.value, ast.Constant)
        if isinstance(nod, ast.Assign):
            return all(self._namnmal(m) for m in nod.targets) and self._konstant(nod.value)
        if isinstance(nod, ast.AnnAssign):
            return isinstance(nod.target, ast.Name) and self._konstant(nod.annotation) and self._konstant(nod.value)
        if isinstance(nod, (ast.FunctionDef, ast.AsyncFunctionDef)):
            a = nod.args
            argument = [*a.posonlyargs, *a.args, *a.kwonlyargs, *(x for x in (a.vararg, a.kwarg) if x)]
            return (all(self._dekorator(d) for d in nod.decorator_list)
                    and all(self._konstant(x) for x in [*a.defaults, *a.kw_defaults])
                    and all(self._konstant(x.annotation) for x in argument) and self._konstant(nod.returns))
        if isinstance(nod, ast.ClassDef):
            return (not nod.keywords and all(self._dekorator(d) for d in nod.decorator_list)
                    and all(self._konstant(b) for b in nod.bases) and all(self._laddas_stilla(s) for s in nod.body))
        return False

    @staticmethod
    def _namnmal(mal: ast.AST) -> bool:
        if isinstance(mal, (ast.Tuple, ast.List)):
            return all(_Pygranskning._namnmal(m) for m in mal.elts)
        return isinstance(mal, ast.Name)

    def _byggsten(self, nod: ast.AST) -> bool:
        kval = self._kval(nod) or ""
        return kval.startswith(_PROVETS_BYGGSTENAR) or kval in _PROVETS_BYGGSTENAR_EXAKT

    def _konstant(self, nod: ast.AST | None) -> bool:
        """Är uttrycket en konstant (se `_KONSTANTA_NODER`)? Ett anrop bara till en av provets
        byggstenar, med konstanta argument. En lambda körs inte förrän den anropas."""
        if nod is None:
            return True
        if isinstance(nod, ast.Lambda):
            return all(self._konstant(x) for x in [*nod.args.defaults, *nod.args.kw_defaults])
        if isinstance(nod, ast.Call):
            argument = [*nod.args, *(k.value for k in nod.keywords)]
            return self._byggsten(nod.func) and all(self._konstant(x) for x in argument)
        return isinstance(nod, _KONSTANTA_NODER) and all(self._konstant(b) for b in ast.iter_child_nodes(nod))

    def _dekorator(self, nod: ast.expr) -> bool:
        """En dekorator anropas när filen läses in: bara provets byggstenar och de inbyggda."""
        if isinstance(nod, ast.Call):
            return self._konstant(nod)
        if isinstance(nod, ast.Name) and nod.id in _INBYGGDA_DEKORATORER and nod.id not in self.namn:
            return True
        return self._byggsten(nod)

    def _importens_namn(self, nod: ast.stmt) -> dict[str, str]:
        """Namnen en import på toppnivå binder, och vad de pekar på."""
        if isinstance(nod, ast.Import):
            return {(a.asname or a.name.split(".")[0]): (a.name if a.asname else a.name.split(".")[0])
                    for a in nod.names}
        if isinstance(nod, ast.ImportFrom):
            modul = self._modul(nod) or ""
            return {(a.asname or a.name): f"{modul}.{a.name}" for a in nod.names if a.name != "*"}
        return {}


def _toppnamn(nod: ast.stmt) -> set[str]:
    """Varje namn en toppnod binder i modulen: definitioner, tilldelningar, importer och mål för
    for, with, except och :=, också inne i if och try, och namn som tas bort med del. Inte namnen
    inne i en funktions eller klass kropp (de är lokala), men väl namn som en funktion gör
    globala."""
    namn: set[str] = set()
    att_ga: list[ast.AST] = [nod]
    while att_ga:
        n = att_ga.pop()
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            namn.add(n.name)
            att_ga.extend(getattr(n, "decorator_list", []))
            namn |= {g for d in ast.walk(n) if isinstance(d, ast.Global) for g in d.names}
            continue
        if isinstance(n, ast.Lambda):
            continue
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            namn |= {(a.asname or a.name).split(".")[0] for a in n.names if a.name != "*"}
        elif isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
            namn.add(n.id)
        elif isinstance(n, ast.ExceptHandler) and n.name:
            namn.add(n.name)
        elif isinstance(n, (ast.MatchAs, ast.MatchStar)) and n.name:
            namn.add(n.name)
        att_ga.extend(ast.iter_child_nodes(n))
    return namn


def _prova_python(fil: Fil, bas_filer: Mapping[str, str] | None, py_beroenden: set[str]) -> list[Brist]:
    """Backendprofilens prövning av en Python-fil, ur hela filens syntaxträd."""
    prov = fil.sokvag.startswith("snajp-support/tests/")
    brister: list[Brist] = []
    if prov and not fil.ny and fil.borttagna:
        brister.append(Brist("ändrat prov", fil.sokvag, "ett befintligt prov ändras: ett prov får bara läggas till"))
    if fil.borttagen:
        return brister
    hel = _hela_filen(fil, bas_filer)
    if isinstance(hel, Brist):
        return [*brister, hel]
    text, tillagda = hel
    for radnr, rad in enumerate(text.split("\n")[:2], start=1):
        # Python läser filen i den kodning raden anger, grinden läser texten som den står: en annan
        # kodning (utf-7) kan dölja kod i en kommentar.
        m = _KODNINGSRAD.match(rad)
        if m and m.group(1).lower().replace("_", "-") not in ("utf-8", "utf8"):
            brister.append(Brist("förbjuden konstruktion", f"{fil.sokvag}:{radnr}", KODNING))
    if "\r" in text:
        # Python läser ett ensamt \r som en ny rad, git och grinden inte.
        return [*brister, Brist("förbjuden konstruktion", fil.sokvag, RADBRYTNING)]
    try:
        trad = ast.parse(text, filename=fil.sokvag)
    except (SyntaxError, ValueError) as fel:
        rad = getattr(fel, "lineno", None) or 0
        return [*brister, Brist("trasig kod", f"{fil.sokvag}:{rad}", "koden går inte att läsa som Python")]
    granskning = _Pygranskning(fil.sokvag, trad, tillagda, prov=prov, py_beroenden=py_beroenden, ny=fil.ny)
    return [*brister, *granskning.kor()]


def _normalisera(text: str) -> list[str]:
    return [o.lower() for o in _ORD.findall(text or "")]


def _foljder(ord: list[str], n: int = ORD_I_FOLJD) -> set[tuple[str, ...]]:
    return {tuple(ord[i : i + n]) for i in range(0, max(0, len(ord) - n + 1))}


def _arendets_spar(arende: str) -> tuple[set[tuple[str, ...]], set[str]]:
    """Ärendets ordföljder, och de enskilda uppgifter som aldrig får stå någonstans."""
    enskilda: set[str] = set()
    for m in _ADRESS.findall(arende or ""):
        enskilda.add(m.lower())
    for m in _LANK.findall(arende or ""):
        enskilda.add(m.lower().rstrip(".,)"))
    for m in _NUMMER.findall(arende or ""):
        siffror = re.sub(r"\D", "", m)
        if len(siffror) >= 6:
            enskilda.add(siffror)
    return _foljder(_normalisera(arende)), enskilda


def _bar_arendet(text: str, foljder: set[tuple[str, ...]], enskilda: set[str]) -> bool:
    if not text:
        return False
    lag = text.lower()
    if any(e in lag or (e.isdigit() and e in re.sub(r"\D", "", lag)) for e in enskilda):
        return True
    return bool(foljder & _foljder(_normalisera(text)))


# -- En ny spärr fylls i bakåt (planen 2026-12-13, uppgift 5.6) -----------------------------------
#
# En spärr på utskicken som införs efter att kunder kommit igång stoppar dem som redan finns, tills
# någon fyllt i det spärren kräver (som policylänken, när den blev ett krav). Varje spärr som beror på
# kundens uppgifter står i registret `SPARR_KRAV` i beredskapens modul, parad med kravet och fältet
# som åtgärdar den (INV-SPARR-001 fäller en spärr som saknar rad). En ändring som lägger till ett
# par där, eller ger ett befintligt par ett annat krav eller fält, ska i samma ändring bära sin
# ifyllnad bakåt: en ny migration som skriver (UPDATE eller INSERT) och nämner kravet eller fältet.
# Kontrollen är grindens egen och hänger inte på granskaren, som prövar samma sak med koden
# `sparr_utan_ifyllnad`. Grinden spärrar migrationerna för den kodande agenten, så en ny spärr når
# alltid en människa; regeln säger då vad som saknas.

#: Registret över spärrarna, dess namn och kravets klass med fälten i positionernas ordning.
SPARRENS_REGISTER = "snajp-support/app/leads/beredskap.py"
SPARRENS_NAMN = "SPARR_KRAV"
SPARRENS_KLASS = "Sparrkrav"
_SPARRENS_FALT: tuple[str, ...] = ("regel", "orsak", "krav", "falt")
SPARR_UTAN_IFYLLNAD = "spärr utan ifyllnad"
#: En ifyllnad är en ny migration. En som redan finns har redan körts.
_IFYLLNADENS_FIL = re.compile(r"^db/migrations/[\w.-]+\.sql$")
_SQL_FYLLER_I = re.compile(r"\b(?:update\s+(?:only\s+)?[\w.\"]+(?:\s+(?:as\s+)?\w+)?\s+set|insert\s+into)\b", re.IGNORECASE)
_SQL_KOMMENTAR = re.compile(r"/\*.*?\*/|--[^\n]*", re.DOTALL)


def _textkonstant(nod: ast.AST | None) -> tuple[bool, str | None]:
    """(sant, värdet) för en textkonstant eller None, annars (falskt, None)."""
    if isinstance(nod, ast.Constant) and (nod.value is None or isinstance(nod.value, str)):
        return True, nod.value
    return False, None


def _sparrkravet(nod: ast.AST) -> tuple[str | None, ...] | None:
    """Ett `Sparrkrav(...)` med text eller None i varje fält, som (regel, orsak, krav, falt).
    None när något fält inte går att läsa ut ur texten."""
    if not (isinstance(nod, ast.Call) and isinstance(nod.func, ast.Name) and nod.func.id == SPARRENS_KLASS):
        return None
    if len(nod.args) > len(_SPARRENS_FALT) or any(isinstance(a, ast.Starred) for a in nod.args):
        return None
    varden: dict[str, str | None] = {}
    for namn, arg in zip(_SPARRENS_FALT, nod.args):
        ok, varde = _textkonstant(arg)
        if not ok:
            return None
        varden[namn] = varde
    for nyckel in nod.keywords:
        ok, varde = _textkonstant(nyckel.value)
        if nyckel.arg not in _SPARRENS_FALT or nyckel.arg in varden or not ok:
            return None
        varden[nyckel.arg] = varde
    if set(varden) != set(_SPARRENS_FALT):
        return None
    return tuple(varden[f] for f in _SPARRENS_FALT)


def _binder_registret(nod: ast.AST) -> bool:
    """Binder eller tar noden bort registrets namn (tilldelning, import, global, definition)?"""
    if isinstance(nod, ast.Name):
        return nod.id == SPARRENS_NAMN and isinstance(nod.ctx, (ast.Store, ast.Del))
    if isinstance(nod, ast.Attribute):
        return nod.attr == SPARRENS_NAMN and isinstance(nod.ctx, (ast.Store, ast.Del))
    if isinstance(nod, (ast.Global, ast.Nonlocal)):
        return SPARRENS_NAMN in nod.names
    if isinstance(nod, ast.alias):
        return SPARRENS_NAMN in (nod.asname, nod.name.split(".")[-1])
    if isinstance(nod, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return nod.name == SPARRENS_NAMN
    if isinstance(nod, ast.arg):
        return nod.arg == SPARRENS_NAMN
    return False


def sparrkraven(text: str) -> dict[tuple[str | None, ...], int] | str:
    """Registrets par som (regel, orsak, krav, falt) och raden de står på, eller skälet till att
    registret inte går att läsa. Registret ska bindas en enda gång, på modulnivå, till en uppräkning
    av `Sparrkrav(...)` med text i varje fält, och inget krav får skapas någon annanstans i modulen."""
    try:
        trad = ast.parse(text)
    except (SyntaxError, ValueError):
        return "beredskapens modul går inte att läsa som Python"
    klasser = [n for n in ast.walk(trad) if isinstance(n, ast.ClassDef) and n.name == SPARRENS_KLASS]
    if len(klasser) != 1:
        return "kravets klass finns inte, eller finns mer än en gång"
    falt = tuple(s.target.id for s in klasser[0].body if isinstance(s, ast.AnnAssign) and isinstance(s.target, ast.Name))
    if falt != _SPARRENS_FALT:
        return "kravets fält är andra än registret läses med"
    bindningar = [n for n in ast.walk(trad) if _binder_registret(n)]
    satser = [
        s for s in trad.body
        if (isinstance(s, ast.Assign) and len(s.targets) == 1 and s.targets[0] in bindningar)
        or (isinstance(s, ast.AnnAssign) and s.value is not None and s.target in bindningar)
    ]
    if len(bindningar) != 1 or len(satser) != 1:
        return "registret binds mer än en gång eller utanför modulens översta nivå"
    varde = satser[0].value
    if not isinstance(varde, (ast.Tuple, ast.List)):
        return "registret är inte en uppräkning av krav"
    par: dict[tuple[str | None, ...], int] = {}
    for element in varde.elts:
        krav = _sparrkravet(element)
        if krav is None:
            return f"ett krav på rad {getattr(element, 'lineno', '?')} går inte att läsa ut ur texten"
        par.setdefault(krav, element.lineno)
    anrop = [n for n in ast.walk(trad) if isinstance(n, ast.Call)
             and ((isinstance(n.func, ast.Name) and n.func.id == SPARRENS_KLASS)
                  or (isinstance(n.func, ast.Attribute) and n.func.attr == SPARRENS_KLASS))]
    if len(anrop) != len(varde.elts):
        return "ett krav skapas utanför registret"
    return par


def _fyller_i(migration: str, namn: list[str]) -> bool:
    """Skriver migrationen (utanför kommentarerna), och nämner den kravet eller fältet?"""
    if not _SQL_FYLLER_I.search(_SQL_KOMMENTAR.sub(" ", migration)):
        return False
    return any(re.search(rf"(?<!\w){re.escape(n)}(?!\w)", migration, re.IGNORECASE) for n in namn)


def _krav_utanfor_registret(fil: Fil, bas_filer: Mapping[str, str] | None) -> list[Brist]:
    """En Python-fil i appen, utanför registret, som skapar ett krav eller binder om registret på
    en tillagd rad. En fil som inte går att läsa hel prövas inte här: profilernas regler fäller den."""
    hel = _hela_filen(fil, bas_filer)
    if isinstance(hel, Brist):
        return []
    text, tillagda = hel
    try:
        trad = ast.parse(text)
    except (SyntaxError, ValueError):
        return []
    # Att importera registret ur beredskapens modul är en läsning, som appen gör på flera ställen:
    # det lägger inget krav. Registret ändras bara genom en bindning eller ett nytt krav.
    lasningar = {id(a) for n in ast.walk(trad) if isinstance(n, ast.ImportFrom)
                 and (n.module or "").split(".")[-1] == "beredskap" for a in n.names}
    ut: list[Brist] = []
    for nod in ast.walk(trad):
        start = getattr(nod, "lineno", None)
        if id(nod) in lasningar or start is None or not tillagda.intersection(
                range(start, (getattr(nod, "end_lineno", None) or start) + 1)):
            continue
        skapar = isinstance(nod, ast.Call) and (
            (isinstance(nod.func, ast.Name) and nod.func.id == SPARRENS_KLASS)
            or (isinstance(nod.func, ast.Attribute) and nod.func.attr == SPARRENS_KLASS))
        namnger = isinstance(nod, ast.Constant) and nod.value == SPARRENS_NAMN
        if skapar or namnger or _binder_registret(nod):
            ut.append(Brist(SPARR_UTAN_IFYLLNAD, f"{fil.sokvag}:{start}",
                            "ett krav på utskicken skapas, eller registret ändras, utanför registret"))
    return ut


def _sparrar_utan_ifyllnad(filer: list[Fil], bas_filer: Mapping[str, str] | None) -> list[Brist]:
    """Nya krav i utskickens grind utan en ifyllnad bakåt i samma ändring (uppgift 5.6)."""
    brister: list[Brist] = []
    for fil in filer:
        if (fil.sokvag.startswith("snajp-support/app/") and fil.sokvag.endswith(".py")
                and SPARRENS_REGISTER not in (fil.sokvag, fil.gammal_sokvag) and not fil.borttagen):
            brister.extend(_krav_utanfor_registret(fil, bas_filer))
    ifyllnader = ["\n".join(r for _, r in f.tillagda) for f in filer
                  if f.ny and not f.gammal_sokvag and _IFYLLNADENS_FIL.fullmatch(f.sokvag)]
    for fil in filer:
        if SPARRENS_REGISTER not in (fil.sokvag, fil.gammal_sokvag):
            continue
        if fil.borttagen or fil.sokvag != SPARRENS_REGISTER or fil.gammal_sokvag not in (None, SPARRENS_REGISTER):
            brister.append(Brist(SPARR_UTAN_IFYLLNAD, SPARRENS_REGISTER, "registret över spärrarna flyttas eller tas bort"))
            continue
        fore: dict[tuple[str | None, ...], int] | str = {}
        if not fil.ny:
            bas = (bas_filer or {}).get(SPARRENS_REGISTER)
            fore = "registret på bas finns inte att läsa" if bas is None else sparrkraven(bas)
            if isinstance(fore, str):
                brister.append(Brist(SPARR_UTAN_IFYLLNAD, SPARRENS_REGISTER, f"{fore}, så det går inte att se vad som är nytt"))
                continue
        hel = _hela_filen(fil, bas_filer)
        efter = sparrkraven(hel[0]) if not isinstance(hel, Brist) else hel.vad
        if isinstance(efter, str):
            brister.append(Brist(SPARR_UTAN_IFYLLNAD, SPARRENS_REGISTER, f"registret efter ändringen: {efter}"))
            continue
        for krav, rad in sorted(efter.items(), key=lambda x: x[1]):
            if krav in fore:
                continue
            namn = [n for n in (krav[2], krav[3]) if n]
            if not any(_fyller_i(m, namn) for m in ifyllnader):
                brister.append(Brist(
                    SPARR_UTAN_IFYLLNAD, f"{SPARRENS_REGISTER}:{rad}",
                    f"nytt krav i utskickens grind ({krav[2]}) utan ifyllnad bakåt: en ny migration i samma "
                    "ändring ska fylla i kravet för kunderna som redan finns",
                ))
    return brister


def prova(
    diff: str,
    arende: str,
    *,
    commits: str = "",
    text: str = "",
    beroenden: set[str] | None = None,
    profil: str = "granssnitt",
    bas_filer: Mapping[str, str] | None = None,
    py_beroenden: set[str] | None = None,
) -> list[Brist]:
    """Alla brister i ändringen. Tom lista = godkänd av grinden.

    `profil` är `granssnitt` (förvalet) eller `backend`. I backendprofilen är `bas_filer` de
    ändrade Python-filernas text på bas, per sökväg: utan den kan en ändrad fil inte läsas hel,
    och ändringen fälls. `py_beroenden` är backendens beroenden som moduler (förval: ur
    `snajp-support/requirements.txt`)."""
    if profil not in PROFILER:
        raise ValueError(f"Okänd profil: {profil!r}")
    brister: list[Brist] = []
    filer = tolka_diff(diff)
    if not filer:
        return [Brist("tom", "-", "ändringen innehåller inga filer")]
    # Bara git diffs egen form: varje fil börjar med `diff --git` och varje stycke är exakt så
    # långt som sitt huvud, så att grinden prövar samma filer och rader som git lägger på.
    form = _diffens_form(diff)
    if form is not None:
        brister.append(Brist("trasig diff", "-", form))
    beroenden = _beroenden() if beroenden is None else beroenden
    if profil == "backend" and py_beroenden is None:
        py_beroenden = _py_beroenden()

    if len(filer) > MAX_FILER:
        brister.append(Brist("storlek", "-", f"{len(filer)} filer, taket är {MAX_FILER}"))
    rader = sum(len(f.tillagda) + f.borttagna for f in filer)
    if rader > MAX_RADER:
        brister.append(Brist("storlek", "-", f"{rader} ändrade rader, taket är {MAX_RADER}"))

    # Samma fil två gånger: git lägger på den andra ovanpå den första, grinden läser var för sig.
    sedda: dict[str, int] = {}
    for fil in filer:
        for sokvag in {fil.sokvag, fil.gammal_sokvag} - {None}:
            sedda[sokvag] = sedda.get(sokvag, 0) + 1
    for sokvag, antal in sedda.items():
        if antal > 1:
            brister.append(Brist("otillåten sökväg", "-", "samma fil står mer än en gång i ändringen"))
            break

    for fil in filer:
        dolda = ("\r",) if fil.sokvag.endswith(".py") else _DOLDA_RADBRYTNINGAR
        for radnr, rad in fil.tillagda:
            if any(t in rad for t in dolda):
                brister.append(Brist("förbjuden konstruktion", f"{fil.sokvag}:{radnr}", RADBRYTNING))
        sokvagarna_haller = True
        for sokvag in filter(None, (fil.sokvag, fil.gammal_sokvag)):
            fel = _sokvagens_brist(sokvag)
            if fel:
                brister.append(Brist("otillåten sökväg", "-", fel))
                sokvagarna_haller = False
                continue
            sparr = _sparr(sokvag, profil)
            otillaten = None if sparr else _tillaten(sokvag, profil)
            if sparr:
                brister.append(Brist("spärrad fil", sokvag, sparr))
            elif otillaten:
                brister.append(Brist("otillåten fil", sokvag, otillaten))
            if sparr or otillaten:
                sokvagarna_haller = False
        if fil.binar:
            brister.append(Brist("binär", fil.sokvag, "bilder och binärer tas aldrig"))
        if any(lage in _LANKLAGEN for lage in fil.lagen):
            brister.append(Brist("spärrad fil", fil.sokvag, "symbolisk länk eller undermodul"))
        if profil == "backend" and fil.sokvag.startswith("snajp-support/") and fil.sokvag.endswith(".py"):
            # Python i backenden prövas i sitt syntaxträd i stället för radvis. Filen läses hel
            # bara när sökvägen redan godtagits.
            if sokvagarna_haller:
                brister.extend(_prova_python(fil, bas_filer, py_beroenden or set()))
            continue
        for radnr, rad in fil.tillagda:
            for vad, monster in FORBJUDNA:
                if monster.search(rad):
                    brister.append(Brist("förbjuden konstruktion", f"{fil.sokvag}:{radnr}", vad))
            for spec in _IMPORT.findall(rad):
                paket = _paketnamn(spec)
                if paket and paket not in beroenden:
                    brister.append(Brist("nytt beroende", f"{fil.sokvag}:{radnr}", f"{paket} står inte i package.json"))

    # En ny spärr på utskicken fylls i bakåt i samma ändring (uppgift 5.6), i båda profilerna.
    brister.extend(_sparrar_utan_ifyllnad(filer, bas_filer))

    foljder, enskilda = _arendets_spar(arende)
    for fil in filer:
        for radnr, rad in fil.tillagda:
            if _bar_arendet(rad, foljder, enskilda):
                brister.append(Brist("kundens ord", f"{fil.sokvag}:{radnr}", "raden bär text ur ärendet"))
        if _bar_arendet(fil.sokvag, foljder, enskilda):
            brister.append(Brist("kundens ord", fil.sokvag, "sökvägen bär text ur ärendet"))
    # Fönstret över radgränser: en mening ur ärendet uppdelad på två rader.
    hela = "\n".join(r for f in filer for _, r in f.tillagda)
    if foljder & _foljder(_normalisera(hela)) and not any(b.regel == "kundens ord" for b in brister):
        brister.append(Brist("kundens ord", "-", "ändringen bär text ur ärendet över flera rader"))
    if _bar_arendet(commits, foljder, enskilda):
        brister.append(Brist("kundens ord", "commitraderna", "en commitrad bär text ur ärendet"))
    if _bar_arendet(text, foljder, enskilda):
        brister.append(Brist("kundens ord", "ändringsbegäran", "texten bär text ur ärendet"))
    # Samma fynd på samma ställe räknas en gång.
    return list({(b.regel, b.var, b.vad): b for b in brister}.values())


# -- Ändringsbegärans avsnitt (INV-PROC-001) ------------------------------------------------------
#
# Huvudrepots kontroll `säkerhets- och AI-frågan besvarad` (scripts/pr_granskning.py) körs på varje
# ändringsbegäran från agentens grenar och undantar dem aldrig. Dirigenten prövar därför texten med
# samma regel innan något publiceras: en text utan avsnitten fälls här, med ett skäl, i stället för
# att ändringsbegäran blir röd efter publiceringen. Regeln är en kopia av `brister` där (skripten
# ligger utanför appens avbild); tests/ka/test_pr_textens_avsnitt.py prövar att de två är lika.

#: Avsnitten ur .github/pull_request_template.md som ändringsbegäran ska bära, med en ikryssad rad.
PR_AVSNITT: tuple[str, ...] = ("Säkerhet och dataskydd", "AI-påverkan")
_PR_RUBRIK = re.compile(r"^#{2,3}\s+(.+?)\s*$", re.MULTILINE)
_PR_IKRYSSAD = re.compile(r"^\s*[-*]\s+\[[xX]\]\s+\S", re.MULTILINE)


def _pr_avsnitt(text: str, rubrik: str) -> str | None:
    traffar = list(_PR_RUBRIK.finditer(text or ""))
    for i, m in enumerate(traffar):
        if m.group(1).strip().lower() == rubrik.lower():
            slut = traffar[i + 1].start() if i + 1 < len(traffar) else len(text)
            return text[m.end() : slut]
    return None


def pr_textens_brister(text: str) -> list[Brist]:
    """Brister i ändringsbegärans text mot säkerhets- och AI-frågan. Tom lista = besvarad."""
    ut: list[Brist] = []
    for rubrik in PR_AVSNITT:
        avsnitt = _pr_avsnitt(text, rubrik)
        if avsnitt is None:
            ut.append(Brist("ändringsbegärans avsnitt", "ändringsbegäran", f"avsnittet '## {rubrik}' saknas"))
        elif not _PR_IKRYSSAD.search(avsnitt):
            ut.append(Brist("ändringsbegärans avsnitt", "ändringsbegäran",
                            f"avsnittet '## {rubrik}' har ingen ikryssad rad"))
    return ut


# -- Kunskapsfilen (planen 2026-12-13, uppgift 5.5) -----------------------------------------------
#
# Kunskapsfilen (`kunskap.patch`) är den kodande agentens ändring i hjälpartiklarna, deras
# källistor och facit, bredvid rättningen. Den prövas och publiceras för sig och slås ihop av en
# människa. Grinden läser varje fils syntaxträd före och efter ändringen: bara ändrad text och
# nya poster i de namngivna listorna släpps. Allt annat i filen ska vara samma syntaxträd som på
# bas: ingen ny sats, inget anrop, ingen import, inget uttryck. Kundens ord prövas som i
# rättningen, mot ärendet och underlaget.

#: Kunskapsfilens filer (körar-repots kontrakt, `kunskap.filer`, version 4) och, per fil, namnen på
#: modulnivå vars värde kunskapsfilen får ändra. Facit, hjälpagentens frågor, står i
#: snajp-support/tests/sokfragor.py (`HJALPFRAGOR`). `scripts/hjalp_sokprov.py` läser dem därifrån
#: och bär inga frågor själv: där finns inget som får ändras, och varje ändring i filens kod fälls.
KUNSKAPENS_FILER: dict[str, tuple[str, ...]] = {
    "scripts/hjalp_sokprov.py": (),
    "snajp-support/app/tenants/snajp_hjalp.py": ("PRODUKTHJALP",),
    "snajp-support/app/tenants/snajp_hjalp_crm.py": ("PRODUKTHJALP_CRM",),
    "snajp-support/tests/sokfragor.py": ("HJALPFRAGOR",),
}
#: Listor där kunskapsfilen bara får lägga nya poster sist, och hur många texter varje post bär:
#: facit (sidan, frågan, artikeln). En ändrad, flyttad eller struken fråga skulle låta en ändring
#: göra facit lättare, så den fälls.
_BARA_NYA_POSTER: dict[tuple[str, str], int] = {("snajp-support/tests/sokfragor.py", "HJALPFRAGOR"): 3}
#: En källista pekar bara på gränssnittets filer: testet för etiketterna läser filerna.
_KALLANS_PREFIX: tuple[str, ...] = ("components/", "lib/", "app/")
_KALLANS_NYCKEL = "kallor"

KOD_UTANFOR = "ändrar något utanför artiklarna, källistorna och facit: en sats, ett anrop eller en import"
KOD_I_POST = "en artikel eller post bär annat än text: ett anrop, ett namn eller ett uttryck"
TAR_BORT = "tar bort eller flyttar en artikel eller post: bara ändrad text och nya poster släpps"
NY_NYCKEL = "en nyckel som ingen artikel bär"
KALLA_UTANFOR = "källistan pekar utanför gränssnittets filer"
FACIT_BARA_NYA = "facit: bara nya frågor sist i listan släpps, ingen ändrad, flyttad eller struken fråga"
FACIT_FORM = "facit: en ny fråga är inte en post av texter (sidan, frågan och artikeln)"


def _textvarde(nod: ast.AST, namn: Mapping[str, str]) -> str | None:
    """Texten noden står för när den bara är text: en strängkonstant, ett namn på modulnivå som är
    en text, eller en f-sträng av sådana namn utan omvandling och format. Annars None."""
    if isinstance(nod, ast.Constant):
        return nod.value if isinstance(nod.value, str) else None
    if isinstance(nod, ast.Name):
        return namn.get(nod.id)
    if isinstance(nod, ast.JoinedStr):
        delar: list[str] = []
        for d in nod.values:
            if isinstance(d, ast.Constant) and isinstance(d.value, str):
                delar.append(d.value)
            elif (isinstance(d, ast.FormattedValue) and d.conversion == -1 and d.format_spec is None
                  and isinstance(d.value, ast.Name) and d.value.id in namn):
                delar.append(namn[d.value.id])
            else:
                return None
        return "".join(delar)
    return None


def _modulens_texter(trad: ast.Module) -> dict[str, str]:
    """Namnen på modulnivå som binds en enda gång, till en text (`_textvarde`)."""
    bindningar: dict[str, int] = {}
    for sats in trad.body:
        for n in _toppnamn(sats):
            bindningar[n] = bindningar.get(n, 0) + 1
    ut: dict[str, str] = {}
    for sats in trad.body:
        if isinstance(sats, ast.Assign) and len(sats.targets) == 1 and isinstance(sats.targets[0], ast.Name):
            mal, varde = sats.targets[0].id, sats.value
        elif isinstance(sats, ast.AnnAssign) and isinstance(sats.target, ast.Name) and sats.value is not None:
            mal, varde = sats.target.id, sats.value
        else:
            continue
        text = _textvarde(varde, ut)
        if text is not None and bindningar.get(mal) == 1:
            ut[mal] = text
    return ut


def _kallan_haller(text: str) -> bool:
    return (_sokvagens_brist(text) is None and text.startswith(_KALLANS_PREFIX)
            and not re.search(r"(^|/)\.env", text))


class _Kunskapsjamforelse:
    """Jämför en av de namngivna listorna före och efter ändringen. `fel` får (rad, skäl)."""

    def __init__(self, namn: Mapping[str, str], nycklar: set[str]) -> None:
        self.namn = namn
        self.nycklar = nycklar
        self.fel: list[tuple[int, str]] = []
        #: (texten på bas, texten efter) för varje ändrad eller ny text, som den läses när filen
        #: körs: kundens ord prövas mot värdet, inte bara mot raderna.
        self.texter: list[tuple[str, str]] = []

    def _fall(self, nod: ast.AST, vad: str) -> None:
        self.fel.append((getattr(nod, "lineno", 0), vad))

    def _text(self, nod: ast.AST, nyckel: str | None, fore: str = "") -> bool:
        text = _textvarde(nod, self.namn)
        if text is None:
            return False
        if nyckel == _KALLANS_NYCKEL and not _kallan_haller(text):
            self._fall(nod, KALLA_UTANFOR)
        self.texter.append((fore, text))
        return True

    def ny_post(self, nod: ast.AST, nyckel: str | None = None) -> None:
        """En ny post: text, sant eller falskt, eller en tupel, lista eller ordbok av sådana."""
        if self._text(nod, nyckel) or (isinstance(nod, ast.Constant) and isinstance(nod.value, bool)):
            return
        if isinstance(nod, (ast.Tuple, ast.List)):
            for e in nod.elts:
                self.ny_post(e, nyckel)
            return
        if isinstance(nod, ast.Dict):
            nycklar = self._ordbokens_nycklar(nod)
            if nycklar is None:
                return
            for k, v in zip(nycklar, nod.values):
                if k not in self.nycklar:
                    self._fall(nod, NY_NYCKEL)
                self.ny_post(v, k)
            return
        self._fall(nod, KOD_I_POST)

    def _ordbokens_nycklar(self, nod: ast.Dict) -> list[str] | None:
        """Nycklarna som text, en gång var. None (och ett fel) för en uppackning (`**`), en nyckel
        som inte är text eller samma nyckel två gånger."""
        nycklar = [k.value if isinstance(k, ast.Constant) and isinstance(k.value, str) else None for k in nod.keys]
        if any(k is None for k in nycklar) or len(set(nycklar)) != len(nycklar):
            self._fall(nod, KOD_I_POST)
            return None
        return nycklar  # type: ignore[return-value]

    def jamfor(self, bas: ast.AST, ny: ast.AST, nyckel: str | None = None) -> None:
        if ast.dump(bas) == ast.dump(ny):
            return
        fore = _textvarde(bas, self.namn)
        if fore is not None and self._text(ny, nyckel, fore):
            return  # ändrad text
        if isinstance(bas, (ast.Tuple, ast.List)) and type(ny) is type(bas):
            if len(ny.elts) < len(bas.elts):  # type: ignore[attr-defined]
                self._fall(ny, TAR_BORT)
                return
            for b, n in zip(bas.elts, ny.elts):  # type: ignore[attr-defined]
                self.jamfor(b, n, nyckel)
            for n in ny.elts[len(bas.elts):]:  # type: ignore[attr-defined]
                self.ny_post(n, nyckel)
            return
        if isinstance(bas, ast.Dict) and isinstance(ny, ast.Dict):
            fore = self._ordbokens_nycklar(bas)
            efter = self._ordbokens_nycklar(ny)
            if fore is None or efter is None:
                return
            if not set(fore) <= set(efter):
                self._fall(ny, TAR_BORT)
                return
            varden = dict(zip(efter, ny.values))
            for k, v in zip(fore, bas.values):
                self.jamfor(v, varden[k], k)
            for k in efter:
                if k not in fore:
                    if k not in self.nycklar:
                        self._fall(ny, NY_NYCKEL)
                    self.ny_post(varden[k], k)
            return
        self._fall(ny, KOD_I_POST)


def _satsens_namn(sats: ast.stmt) -> str | None:
    if isinstance(sats, ast.Assign) and len(sats.targets) == 1 and isinstance(sats.targets[0], ast.Name):
        return sats.targets[0].id
    if isinstance(sats, ast.AnnAssign) and isinstance(sats.target, ast.Name):
        return sats.target.id
    return None


def _utan_varde(sats: ast.stmt) -> str:
    """Satsen utan sitt värde: målet, typen och formen, som ska vara desamma före och efter."""
    kopia = copy.copy(sats)
    kopia.value = ast.Constant(None)  # type: ignore[attr-defined]
    return ast.dump(kopia)


def _nya_poster(bas: ast.AST, ny: ast.AST, delar: int, namn: Mapping[str, str],
                texter: list[tuple[str, str]] | None) -> list[tuple[int, str]]:
    """En lista där bara nya poster sist släpps (`_BARA_NYA_POSTER`): (rad, skäl) för varje fel.
    Varje ny post är en tupel av exakt `delar` texter. Texterna läggs i `texter` för kundens ord;
    ett namn på en text som redan stod på bas (en artikels titel) räknas inte som ny text."""
    if not (isinstance(bas, ast.List) and isinstance(ny, ast.List)):
        return [(getattr(ny, "lineno", 0), KOD_I_POST)]
    if len(ny.elts) < len(bas.elts) or any(ast.dump(b) != ast.dump(n) for b, n in zip(bas.elts, ny.elts)):
        return [(ny.lineno, FACIT_BARA_NYA)]
    fel: list[tuple[int, str]] = []
    for post in ny.elts[len(bas.elts):]:
        varden = [_textvarde(e, namn) for e in post.elts] if isinstance(post, ast.Tuple) else []
        if len(varden) != delar or any(v is None for v in varden):
            fel.append((getattr(post, "lineno", 0), FACIT_FORM))
            continue
        if texter is not None:
            texter.extend((v if isinstance(e, ast.Name) else "", v)  # type: ignore[misc]
                          for e, v in zip(post.elts, varden))  # type: ignore[attr-defined]
    return fel


def _prova_kunskapsfil(fil: Fil, bas_filer: Mapping[str, str] | None,
                       texter: list[tuple[str, str]] | None = None) -> list[Brist]:
    """En kunskapsfils syntaxträd före och efter: bara de namngivna listorna får skilja sig, och
    där bara med ändrad text och nya poster. `texter` får (bas, efter) för varje ändrad text."""
    if fil.ny or fil.borttagen or fil.gammal_sokvag or fil.lagen:
        return [Brist("ändrar kod", fil.sokvag, "kunskapsfilen får bara ändra en befintlig fil, inte skapa, "
                      "flytta eller ta bort den")]
    hel = _hela_filen(fil, bas_filer)
    if isinstance(hel, Brist):
        return [hel]
    text, _tillagda = hel
    bas = (bas_filer or {})[fil.sokvag]
    brister: list[Brist] = []
    for radnr, rad in enumerate(text.split("\n")[:2], start=1):
        m = _KODNINGSRAD.match(rad)
        if m and m.group(1).lower().replace("_", "-") not in ("utf-8", "utf8"):
            brister.append(Brist("förbjuden konstruktion", f"{fil.sokvag}:{radnr}", KODNING))
    if "\r" in text or "\x00" in text:
        return [*brister, Brist("förbjuden konstruktion", fil.sokvag, RADBRYTNING)]
    try:
        fore = ast.parse(bas, filename=fil.sokvag)
        efter = ast.parse(text, filename=fil.sokvag)
    except (SyntaxError, ValueError) as fel:
        return [*brister, Brist("trasig kod", f"{fil.sokvag}:{getattr(fel, 'lineno', None) or 0}",
                                "koden går inte att läsa som Python")]
    if len(fore.body) != len(efter.body):
        return [*brister, Brist("ändrar kod", fil.sokvag, KOD_UTANFOR)]
    tillatna = KUNSKAPENS_FILER.get(fil.sokvag, ())
    namn = _modulens_texter(fore)
    for b, n in zip(fore.body, efter.body):
        if ast.dump(b) == ast.dump(n):
            continue
        satsnamn = _satsens_namn(b)
        if (satsnamn not in tillatna or _satsens_namn(n) != satsnamn or type(b) is not type(n)
                or getattr(b, "value", None) is None or getattr(n, "value", None) is None
                or _utan_varde(b) != _utan_varde(n)):
            brister.append(Brist("ändrar kod", f"{fil.sokvag}:{n.lineno}", KOD_UTANFOR))
            continue
        delar = _BARA_NYA_POSTER.get((fil.sokvag, satsnamn))
        if delar is not None:
            fel = _nya_poster(b.value, n.value, delar, namn, texter)  # type: ignore[attr-defined]
            brister += [Brist("ändrar kod", f"{fil.sokvag}:{rad}", vad) for rad, vad in fel]
            continue
        nycklar = {k.value for d in ast.walk(b.value) if isinstance(d, ast.Dict)  # type: ignore[attr-defined]
                   for k in d.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)}
        jamforelse = _Kunskapsjamforelse(namn, nycklar)
        jamforelse.jamfor(b.value, n.value)  # type: ignore[attr-defined]
        brister += [Brist("ändrar kod", f"{fil.sokvag}:{rad}", vad) for rad, vad in jamforelse.fel]
        if texter is not None:
            texter.extend(jamforelse.texter)
    return brister


#: Rader som får stå i ett filhuvud i git diffs egen form, före filens första stycke.
_HUVUDETS_RADER: tuple[str, ...] = (
    "index ", "--- ", "+++ ", "new file mode ", "deleted file mode ", "old mode ", "new mode ",
    "similarity index ", "dissimilarity index ", "rename from ", "rename to ", "copy from ", "copy to ",
)
_STYCKETS_HUVUD = re.compile(r"@@ -\d+(?:,(\d+))? \+\d+(?:,(\d+))? @@")
#: Filhuvudets rader som namnger filen, och vilken sida (a eller b på raden diff --git) de namnger.
_NAMNRADER: tuple[tuple[str, str], ...] = (
    ("rename from ", "a"), ("copy from ", "a"), ("rename to ", "b"), ("copy to ", "b"),
)


def _namnets_brist(rad: str, a: str, b: str) -> bool:
    """Sant när en rad i filhuvudet namnger en annan fil än raden `diff --git`. Git tar filens
    namn ur flyttens och kopians rader och ur `---`/`+++` (fram till en tabb), och grinden prövar
    namnen på raden `diff --git`: de ska vara samma."""
    for borjan, sida in _NAMNRADER:
        if rad.startswith(borjan):
            return rad[len(borjan):] != (a if sida == "a" else b)
    for borjan, prefix, namn in (("--- ", "a/", a), ("+++ ", "b/", b)):
        if rad.startswith(borjan):
            varde = rad[len(borjan):].split("\t", 1)[0]
            return varde not in ("/dev/null", prefix + namn)
    return False


def _diffens_form(text: str) -> str | None:
    """None när diffen har git diffs egen form: varje fil börjar med `diff --git`, filhuvudet bär
    bara kända rader som namnger samma fil som den raden, varje stycke är exakt så långt som dess
    huvud säger, och en rad utan radslut (`\\ No newline at end of file`) står bara efter filens
    sista rad, gamla eller nya. Då läser grinden samma filer och rader som `git apply` lägger på.
    Annars skälet."""
    rader = text.split("\n")
    if rader and rader[-1] == "":
        rader.pop()
    i, n = 0, len(rader)
    while i < n:
        if not rader[i].startswith("diff --git "):
            return f"rad {i + 1} står utanför filernas huvuden och stycken"
        namnen = re.match(r"diff --git a/(.+?) b/(.+)$", rader[i].removesuffix("\r"))
        if namnen is None:
            return f"rad {i + 1} namnger inte filen som git gör"
        i += 1
        binar = False
        while i < n and not rader[i].startswith(("diff --git ", "@@")):
            if rader[i].startswith(("GIT binary patch", "Binary files ")):
                binar = True
            elif not binar and not rader[i].startswith(_HUVUDETS_RADER):
                return f"rad {i + 1} hör inte till ett filhuvud"
            elif not binar and _namnets_brist(rader[i].removesuffix("\r"), namnen.group(1), namnen.group(2)):
                return f"rad {i + 1} namnger en annan fil än filhuvudet"
            i += 1
        # Filens sista rad, gamla och nya: efter den står inget mer på samma sida.
        slut_gammal = slut_ny = False
        while i < n and rader[i].startswith("@@"):
            m = _STYCKETS_HUVUD.match(rader[i])
            if m is None:
                return f"rad {i + 1} är inte ett styckes huvud"
            if slut_gammal or slut_ny:
                return f"rad {i + 1}: ett stycke efter filens sista rad"
            gamla = int(m.group(1)) if m.group(1) is not None else 1
            nya = int(m.group(2)) if m.group(2) is not None else 1
            i += 1
            forra: str | None = None
            while gamla > 0 or nya > 0 or (i < n and rader[i].startswith("\\")):
                if i >= n:
                    return "ett stycke är kortare än sitt huvud"
                rad = rader[i].removesuffix("\r")
                i += 1
                if rad.startswith("\\"):
                    # Tar bort radslutet efter raden före: bara efter filens sista rad.
                    if forra is None or forra == "\\":
                        return f"rad {i}: en rad utan radslut som inte följer en rad i stycket"
                    slut_gammal = slut_gammal or forra in " -"
                    slut_ny = slut_ny or forra in " +"
                    forra = "\\"
                    continue
                sort = " " if rad == "" else rad[0]
                if sort not in " -+":
                    return f"rad {i} hör inte till något stycke"
                if (sort in " -" and slut_gammal) or (sort in " +" and slut_ny):
                    return f"rad {i}: en rad efter filens sista rad"
                forra = sort
                if sort == " ":
                    gamla, nya = gamla - 1, nya - 1
                elif sort == "-":
                    gamla -= 1
                else:
                    nya -= 1
                if gamla < 0 or nya < 0:
                    return "ett stycke är längre än sitt huvud"
    return None


def prova_kunskap(
    diff: str,
    arende: str,
    *,
    bas_filer: Mapping[str, str] | None,
    commits: str = "",
    text: str = "",
) -> list[Brist]:
    """Alla brister i kunskapsfilen. Tom lista = godkänd av grinden.

    `bas_filer` är filernas text på bas, per sökväg: utan den kan en fil inte läsas hel, och
    kunskapsfilen fälls. `arende` är ärendets råa text och underlagets: fyra ord i följd ur dem
    fäller filen, i raderna, i commitraden och i ändringsbegärans text."""
    filer = tolka_diff(diff)
    if not filer:
        return [Brist("tom", "-", "kunskapsfilen innehåller inga filer")]
    brister: list[Brist] = []
    form = _diffens_form(diff)
    if form is not None:
        brister.append(Brist("trasig diff", "-", form))
    texter: list[tuple[str, str]] = []
    rader = sum(len(f.tillagda) + f.borttagna for f in filer)
    if rader > MAX_RADER:
        brister.append(Brist("storlek", "-", f"{rader} ändrade rader, taket är {MAX_RADER}"))
    sedda: set[str] = set()
    for fil in filer:
        sokvagar = [s for s in (fil.sokvag, fil.gammal_sokvag) if s]
        if any(s in sedda for s in sokvagar):
            brister.append(Brist("otillåten sökväg", "-", "samma fil står mer än en gång i kunskapsfilen"))
        sedda.update(sokvagar)
        fel = next((f for f in map(_sokvagens_brist, sokvagar) if f), None)
        if fel:
            brister.append(Brist("otillåten sökväg", "-", fel))
            continue
        if any(s not in KUNSKAPENS_FILER for s in sokvagar):
            brister.append(Brist("otillåten fil", fil.sokvag, "kunskapsfilen får bara röra hjälpartiklarna, deras "
                                                              "källistor och facit"))
            continue
        if fil.binar:
            brister.append(Brist("binär", fil.sokvag, "bilder och binärer tas aldrig"))
            continue
        for radnr, rad in fil.tillagda:
            if "\r" in rad:
                brister.append(Brist("förbjuden konstruktion", f"{fil.sokvag}:{radnr}", RADBRYTNING))
        brister.extend(_prova_kunskapsfil(fil, bas_filer, texter))

    foljder, enskilda = _arendets_spar(arende)
    # Texterna som de läses när filen körs, utom det som redan stod på bas: escapesekvenser och
    # text i flera delar prövas då som den text de blir.
    fore_alla = " ".join(f for f, _ in texter)
    for fore, efter in [*texter, (fore_alla, " ".join(e for _, e in texter))]:
        nya_foljder = _foljder(_normalisera(efter)) - _foljder(_normalisera(fore))
        nya_enskilda = {e for e in enskilda if not _bar_arendet(fore, set(), {e})}
        if _bar_arendet(efter, foljder & nya_foljder, nya_enskilda):
            brister.append(Brist("kundens ord", "-", "en artikels text bär text ur ärendet"))
            break
    for fil in filer:
        for radnr, rad in fil.tillagda:
            if _bar_arendet(rad, foljder, enskilda):
                brister.append(Brist("kundens ord", f"{fil.sokvag}:{radnr}", "raden bär text ur ärendet"))
    hela = "\n".join(r for f in filer for _, r in f.tillagda)
    if foljder & _foljder(_normalisera(hela)) and not any(b.regel == "kundens ord" for b in brister):
        brister.append(Brist("kundens ord", "-", "kunskapsfilen bär text ur ärendet över flera rader"))
    if _bar_arendet(commits, foljder, enskilda):
        brister.append(Brist("kundens ord", "commitraderna", "en commitrad bär text ur ärendet"))
    if _bar_arendet(text, foljder, enskilda):
        brister.append(Brist("kundens ord", "ändringsbegäran", "texten bär text ur ärendet"))
    return list({(b.regel, b.var, b.vad): b for b in brister}.values())


def bas_filer_att_lasa(diff: str) -> list[str]:
    """De Python-filer i backenden som ändringen ändrar (inte skapar eller tar bort), i den
    sökväg de har på bas. Det backendprofilen behöver läsa hela. Bara sökvägar som håller."""
    ut: list[str] = []
    for fil in tolka_diff(diff):
        sokvag = fil.gammal_sokvag or fil.sokvag
        if fil.ny or fil.borttagen or _sokvagens_brist(sokvag) or not sokvag.endswith(".py"):
            continue
        if sokvag.startswith("snajp-support/") and sokvag not in ut:
            ut.append(sokvag)
    return ut


def bas_ur_utcheckning(diff: str, rot: Path) -> dict[str, str]:
    """De ändrade filernas text i en utcheckning av bas. En fil som saknas lämnas ute."""
    rot = rot.resolve()
    ut: dict[str, str] = {}
    for sokvag in bas_filer_att_lasa(diff):
        fil = (rot / sokvag).resolve()
        if fil.is_relative_to(rot) and fil.is_file():
            ut[sokvag] = fil.read_bytes().decode("utf-8", errors="replace")
    return ut


def kunskapen_ur_utcheckning(rot: Path) -> dict[str, str]:
    """Kunskapsfilens filer (`KUNSKAPENS_FILER`) i en utcheckning av bas. En fil som saknas lämnas ute."""
    rot = rot.resolve()
    ut: dict[str, str] = {}
    for sokvag in KUNSKAPENS_FILER:
        fil = (rot / sokvag).resolve()
        if fil.is_relative_to(rot) and fil.is_file():
            ut[sokvag] = fil.read_bytes().decode("utf-8", errors="replace")
    return ut


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--diff", type=Path, required=True)
    parser.add_argument("--arende", type=Path, required=True)
    parser.add_argument("--commits", type=Path)
    parser.add_argument("--text", type=Path)
    parser.add_argument("--profil", choices=PROFILER, default="granssnitt")
    parser.add_argument("--rot", type=Path, help="en utcheckning av bas: backendprofilen läser de ändrade filerna där")
    parser.add_argument("--kunskap", action="store_true",
                        help="pröva diffen som kunskapsfilen (uppgift 5.5); filerna läses på bas i --rot")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    for strom in (sys.stdout, sys.stderr):
        if hasattr(strom, "reconfigure"):
            strom.reconfigure(encoding="utf-8")

    def las(p: Path | None) -> str:
        return p.read_text(encoding="utf-8") if p else ""

    try:
        diff = las(args.diff)
        if args.kunskap:
            brister = prova_kunskap(diff, las(args.arende), commits=las(args.commits), text=las(args.text),
                                    bas_filer=kunskapen_ur_utcheckning(args.rot) if args.rot else None)
        else:
            brister = prova(diff, las(args.arende), commits=las(args.commits), text=las(args.text),
                            profil=args.profil, bas_filer=bas_ur_utcheckning(diff, args.rot) if args.rot else None)
    except OSError as fel:
        print(f"Kunde inte läsa indata: {fel.__class__.__name__}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({"godkand": not brister, "brister": [asdict(b) for b in brister]}, ensure_ascii=False))
    else:
        for b in brister:
            print(f"::error::{b.regel}: {b.var}: {b.vad}")
        if not brister:
            print("Grinden godkänner ändringen.")
    return 1 if brister else 0


if __name__ == "__main__":  # pragma: no cover - kommandoraden går genom scripts/ka_grind.py
    sys.exit(main())
