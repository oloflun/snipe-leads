"""INV-SEC-016: varje läsning utan kundens omfång av migration 029:s tabeller är registrerad.

Migration 029 öppnade åtta tabeller för läsning över alla kunder när ingen kund
är satt i anslutningen. En metod i `PostgresStorage` som tar en anslutning
direkt ur poolen (`self.pool.acquire()`, inte `self._scoped(tenant_id)`) och
läser någon av dem ser alltså alla kunders rader. Undantaget stängs inte (planen
P10, Agentens val 5); i stället står varje sådan metod i
`app/storage/oskopat.py:OSKOPADE_LASNINGAR` med skäl och anropare.

Testet läser källan med `ast`: bara SQL inne i ett oskopat block räknas, så en
metod som läser tabellerna i kundens omfång och något annat utan (som
`demolank_konton`) fäller inget.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from app.storage.oskopat import OSKOPADE_LASNINGAR, TABELLER_029

APP = Path(__file__).resolve().parents[2] / "app"
POSTGRES = APP / "storage" / "postgres.py"


def _ar_pool(uttryck: ast.expr, alias: set[str]) -> bool:
    """Poolen: `x.pool`, eller ett namn som pekar på den (`pool = self.pool`,
    `pool = getattr(storage, "pool", None)`, eller bara `pool`)."""
    if isinstance(uttryck, ast.Attribute):
        return uttryck.attr == "pool"
    return isinstance(uttryck, ast.Name) and (uttryck.id in alias or uttryck.id == "pool")


def _poolalias(funk: ast.AST) -> set[str]:
    alias: set[str] = set()
    for n in ast.walk(funk):
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            v = n.value
            if (isinstance(v, ast.Attribute) and v.attr == "pool") or (
                isinstance(v, ast.Call) and isinstance(v.func, ast.Name) and v.func.id == "getattr"
                and len(v.args) >= 2 and isinstance(v.args[1], ast.Constant) and v.args[1].value == "pool"
            ):
                alias.add(n.targets[0].id)
    return alias


def _ar_oskopad_anslutning(uttryck: ast.expr, alias: set[str] = frozenset()) -> bool:
    """`<pool>.acquire()`, med eller utan `await`."""
    if isinstance(uttryck, ast.Await):
        uttryck = uttryck.value
    return (
        isinstance(uttryck, ast.Call)
        and isinstance(uttryck.func, ast.Attribute)
        and uttryck.func.attr == "acquire"
        and _ar_pool(uttryck.func.value, alias)
    )


def _ar_direkt_poolfraga(nod: ast.AST, alias: set[str] = frozenset()) -> bool:
    """`<pool>.fetch(...)` och syskon, utan anslutning emellan."""
    return (
        isinstance(nod, ast.Call)
        and isinstance(nod.func, ast.Attribute)
        and nod.func.attr in {"fetch", "fetchrow", "fetchval", "execute", "executemany"}
        and _ar_pool(nod.func.value, alias)
    )


def _ar_text(uttryck: ast.expr) -> bool:
    """En sträng, en f-sträng eller en sammanfogning av sådana: en fråga, inte ett frågesvar."""
    if isinstance(uttryck, ast.Constant):
        return isinstance(uttryck.value, str)
    if isinstance(uttryck, ast.JoinedStr):
        return True
    if isinstance(uttryck, ast.BinOp):
        return _ar_text(uttryck.left) or _ar_text(uttryck.right)
    if isinstance(uttryck, ast.IfExp):
        return _ar_text(uttryck.body) or _ar_text(uttryck.orelse)
    return False


def _text(noder: list[ast.AST]) -> str:
    delar: list[str] = []
    for nod in noder:
        for n in ast.walk(nod):
            if isinstance(n, ast.Constant) and isinstance(n.value, str):
                delar.append(n.value)
    return "\n".join(delar)


#: En from- eller join-lista: allt fram till nästa nyckelord, parentes eller slut.
_FRANLISTA = re.compile(
    r"\b(?:from|join)\s+(?P<lista>.+?)(?=\b(?:where|group|order|limit|having|on|using|union|returning|for|join|inner|left|"
    r"right|full|cross|natural|select|set|values)\b|[();]|$)",
    re.IGNORECASE | re.DOTALL,
)


def _lasta_tabeller(sql: str) -> set[str]:
    """Tabellerna ur 029 som SQL-texten läser: efter `from` och `join`, med eller
    utan `public.`, med eller utan citattecken, och varje tabell i en kommalista
    (`from ss_tenants t, ss_emails e`)."""
    ut: set[str] = set()
    for traff in _FRANLISTA.finditer(sql):
        for del_ in traff.group("lista").split(","):
            ord_ = del_.strip().split()
            if not ord_:
                continue
            namn = ord_[0].strip('"').lower()
            namn = namn.removeprefix("public.").strip('"')
            if namn in TABELLER_029:
                ut.add(namn)
    return ut


def _funktionens_tabeller(funk: ast.AST) -> set[str]:
    """Tabellerna ur 029 som funktionen läser utan kund: i ett `async with
    <pool>.acquire()`-block, i en direkt poolfråga, eller (när anslutningen tas
    med `conn = await <pool>.acquire()` utan with) i hela funktionen."""
    alias = _poolalias(funk)
    block: list[ast.AST] = []
    i_with: set[int] = set()
    for n in ast.walk(funk):
        if isinstance(n, (ast.AsyncWith, ast.With)):
            for i in n.items:
                if _ar_oskopad_anslutning(i.context_expr, alias):
                    block.extend(n.body)
                    i_with.add(id(i.context_expr))
    for n in ast.walk(funk):
        if _ar_direkt_poolfraga(n, alias):
            block.append(n)
        elif isinstance(n, (ast.Call, ast.Await)) and id(n) not in i_with and _ar_oskopad_anslutning(n, alias):
            block.append(funk)
    if not block:
        return set()
    # Frågetexten kan stå i en variabel före blocket (`sql = """..."""`): ta med
    # funktionens tilldelningar av TEXT (inte av frågesvar) som läses inne i blocket.
    namn_i_block = {n.id for b in block for n in ast.walk(b) if isinstance(n, ast.Name)}
    for n in ast.walk(funk):
        if (
            isinstance(n, ast.Assign)
            and _ar_text(n.value)
            and any(isinstance(m, ast.Name) and m.id in namn_i_block for m in n.targets)
        ):
            block.append(n.value)
    return _lasta_tabeller(_text(block))


def oskopade_lasningar(kalla: str) -> dict[str, set[str]]:
    """Metodnamn i `PostgresStorage` → tabellerna ur 029 som metoden läser utan kund."""
    trad = ast.parse(kalla)
    klass = next(n for n in trad.body if isinstance(n, ast.ClassDef) and n.name == "PostgresStorage")
    ut: dict[str, set[str]] = {}
    for metod in klass.body:
        if isinstance(metod, (ast.AsyncFunctionDef, ast.FunctionDef)):
            tabeller = _funktionens_tabeller(metod)
            if tabeller:
                ut[metod.name] = tabeller
    return ut


def oskopade_lasningar_i_fil(kalla: str) -> dict[str, set[str]]:
    """Varje funktion i en fil (på modulnivå eller i en klass) → tabellerna ur 029
    den läser utan kund. För filer utanför postgres.py, som tar poolen ur
    lagringen (`storage.pool`)."""
    ut: dict[str, set[str]] = {}
    for n in ast.walk(ast.parse(kalla)):
        if isinstance(n, (ast.AsyncFunctionDef, ast.FunctionDef)):
            tabeller = _funktionens_tabeller(n)
            if tabeller:
                ut[n.name] = tabeller
    return ut


def _kalla() -> str:
    return POSTGRES.read_text(encoding="utf-8")


def _utanfor_postgres() -> dict[str, set[str]]:
    """`fil:funktion` → tabellerna, för varje fil under app/ utom postgres.py."""
    ut: dict[str, set[str]] = {}
    for fil in sorted(APP.rglob("*.py")):
        if fil == POSTGRES:
            continue
        for funk, tabeller in oskopade_lasningar_i_fil(fil.read_text(encoding="utf-8")).items():
            ut[f"{fil.relative_to(APP).as_posix()}:{funk}"] = tabeller
    return ut


def _alla() -> dict[str, set[str]]:
    return {**oskopade_lasningar(_kalla()), **_utanfor_postgres()}


def test_varje_oskopad_lasning_av_029s_tabeller_ar_registrerad():
    """I postgres.py och i varje annan fil under app/ som tar poolen ur lagringen
    (granskningen 2026-12-06: tenants/konvertera.py läste prospects utan kund och
    stod inte i registret)."""
    hittade = _alla()
    saknas = sorted(set(hittade) - set(OSKOPADE_LASNINGAR))
    assert not saknas, (
        f"Oskopade läsningar av migration 029:s tabeller utan rad i app/storage/oskopat.py: {saknas}. "
        "Läs i kundens omfång (`self._scoped(tenant_id)`), eller skriv in metoden med skäl och anropare."
    )


def test_registret_bar_inga_gamla_rader():
    hittade = _alla()
    for metod, rad in OSKOPADE_LASNINGAR.items():
        assert metod in hittade, f"{metod} läser inte längre 029:s tabeller utan kund: stryk raden."
        assert set(rad["tabeller"]) == hittade[metod], (
            f"{metod} läser {sorted(hittade[metod])} utan kund, registret säger {sorted(rad['tabeller'])}."
        )
        assert str(rad["skal"]).strip(), f"{metod} saknar skäl."


def test_varje_anropare_star_i_registret():
    """En ny väg till en adminläsning, kanske från en kundvänd route, ska skrivas in och granskas."""
    filer = [p for p in APP.rglob("*.py") if p != POSTGRES]
    for metod, rad in OSKOPADE_LASNINGAR.items():
        if ":" in metod:
            # En funktion utanför postgres.py: varje fil som anropar den, också den egna.
            namn = metod.split(":", 1)[1]
            monster = re.compile(rf"(?<!def )\b{namn}\(")
            anropare = {p.relative_to(APP).as_posix() for p in filer if monster.search(p.read_text(encoding="utf-8"))}
            assert anropare == set(rad["anropare"]), (
                f"{metod} anropas från {sorted(anropare)}, registret säger {sorted(rad['anropare'])}."
            )
            continue
        monster = re.compile(rf"\.{metod}\(")
        anropare = {p.relative_to(APP).as_posix() for p in filer if monster.search(p.read_text(encoding="utf-8"))}
        assert anropare == set(rad["anropare"]), (
            f"{metod} anropas från {sorted(anropare)}, registret säger {sorted(rad['anropare'])}."
        )


def test_ingen_kundvag_laser_korningar_utan_kund():
    """Granskningen 2026-12-06 (3e): `list_agent_runs_all` läser utan kundens omfång
    och nåddes från två kundvägar (utkastets underlag och V2-utkastets struktur), med
    bara frågans filter som skydd. De läser nu i kundens omfång
    (`list_agent_runs(tenant_id, prospect_id=…)`), och läsningen utan kund nås bara
    från adminytan."""
    assert set(OSKOPADE_LASNINGAR["list_agent_runs_all"]["anropare"]) <= {"api/admin.py", "agentcore/insyn.py"}
    for fil in ("leads/sparad_research.py", "leads/utkaststruktur.py"):
        assert ".list_agent_runs_all(" not in (APP / fil).read_text(encoding="utf-8"), fil


def test_testet_hittar_en_ny_oskopad_lasning():
    """Testet självt: en påhittad metod som läser prospects ur poolen fångas, en skopad gör det inte."""
    kalla = '''
class PostgresStorage:
    async def ny_las(self):
        async with self.pool.acquire() as conn:
            return await conn.fetch("select * from prospects where id = $1", 1)

    async def skopad(self, tenant_id):
        async with self._scoped(tenant_id) as conn:
            return await conn.fetch("select * from prospects")

    async def blandad(self, tenant_id):
        async with self._scoped(tenant_id) as conn:
            await conn.fetch("select * from outreach_threads")
        async with self.pool.acquire() as conn:
            return await conn.fetch("select 1 from auth.users")

    async def i_variabel(self):
        sql = """select * from public.send_queue"""
        async with self.pool.acquire() as conn:
            return await conn.fetch(sql)
'''
    assert oskopade_lasningar(kalla) == {"ny_las": {"prospects"}, "i_variabel": {"send_queue"}}


#: Granskarens varianter (granskningen 2026-12-06, prov_inv_sec_016.py): fyra som
#: testet förut släppte och nu ser, och två det fortfarande inte ser.
VARIANTER = '''
class PostgresStorage:
    async def kontroll_fangas(self):
        async with self.pool.acquire() as conn:
            return await conn.fetch("select * from prospects")

    async def alias_for_poolen(self):
        pool = self.pool
        async with pool.acquire() as conn:
            return await conn.fetch("select * from prospects")

    async def acquire_utan_with(self):
        conn = await self.pool.acquire()
        try:
            return await conn.fetch("select * from outreach_threads")
        finally:
            await self.pool.release(conn)

    async def citerad_tabell(self):
        async with self.pool.acquire() as conn:
            return await conn.fetch('select * from "prospects"')

    async def kommajoin(self):
        async with self.pool.acquire() as conn:
            return await conn.fetch("select * from ss_tenants t, ss_emails e where e.tenant_id = t.id")

    async def underfraga(self):
        async with self.pool.acquire() as conn:
            return await conn.fetch("select count(*) from (select id from public.send_queue) q")

    async def dynamiskt_namn(self, tabell="send_queue"):
        async with self.pool.acquire() as conn:
            return await conn.fetch(f"select * from {tabell}")

    async def hjalpare(self):
        async with self._oskopad() as conn:
            return await conn.fetch("select * from agent_runs")
'''


def test_testet_ser_alias_acquire_utan_with_citat_kommajoin_och_underfraga():
    hittade = oskopade_lasningar(VARIANTER)
    assert hittade == {
        "kontroll_fangas": {"prospects"},
        "alias_for_poolen": {"prospects"},
        "acquire_utan_with": {"outreach_threads"},
        "citerad_tabell": {"prospects"},
        "kommajoin": {"ss_emails"},
        "underfraga": {"send_queue"},
    }


def test_testets_blinda_flackar_star_skrivna():
    """Det testet INTE ser, sagt rakt ut (docs/SA-SKYDDAR-VI-ER-DATA.md och
    INV-SEC-016): ett tabellnamn som byggs i koden och en hjälpfunktion som lämnar
    en anslutning ur poolen. Ändras det här, ändra texterna."""
    hittade = oskopade_lasningar(VARIANTER)
    assert "dynamiskt_namn" not in hittade and "hjalpare" not in hittade
    for fil in (APP.parents[1] / "docs" / "SA-SKYDDAR-VI-ER-DATA.md", APP.parents[1] / "ARCHITECTURE_INVARIANTS.md"):
        text = fil.read_text(encoding="utf-8")
        assert "tabellnamn som byggs i koden" in text and "hjälpfunktion" in text, fil
