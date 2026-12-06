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


def _ar_oskopad_anslutning(uttryck: ast.expr) -> bool:
    """`self.pool.acquire()` som kontext."""
    return (
        isinstance(uttryck, ast.Call)
        and isinstance(uttryck.func, ast.Attribute)
        and uttryck.func.attr == "acquire"
        and isinstance(uttryck.func.value, ast.Attribute)
        and uttryck.func.value.attr == "pool"
    )


def _ar_direkt_poolfraga(nod: ast.AST) -> bool:
    """`self.pool.fetch(...)` och syskon, utan anslutning emellan."""
    return (
        isinstance(nod, ast.Call)
        and isinstance(nod.func, ast.Attribute)
        and nod.func.attr in {"fetch", "fetchrow", "fetchval", "execute", "executemany"}
        and isinstance(nod.func.value, ast.Attribute)
        and nod.func.value.attr == "pool"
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


def _lasta_tabeller(sql: str) -> set[str]:
    return {
        t for t in TABELLER_029
        if re.search(rf"\b(from|join)\s+(public\.)?{t}\b", sql, re.IGNORECASE)
    }


def oskopade_lasningar(kalla: str) -> dict[str, set[str]]:
    """Metodnamn → tabellerna ur 029 som metoden läser i ett oskopat block."""
    trad = ast.parse(kalla)
    klass = next(n for n in trad.body if isinstance(n, ast.ClassDef) and n.name == "PostgresStorage")
    ut: dict[str, set[str]] = {}
    for metod in klass.body:
        if not isinstance(metod, (ast.AsyncFunctionDef, ast.FunctionDef)):
            continue
        block: list[ast.AST] = []
        for n in ast.walk(metod):
            if isinstance(n, (ast.AsyncWith, ast.With)) and any(_ar_oskopad_anslutning(i.context_expr) for i in n.items):
                block.extend(n.body)
            elif _ar_direkt_poolfraga(n):
                block.append(n)
        if not block:
            continue
        # Frågetexten kan stå i en variabel före blocket (`sql = """..."""`): ta med
        # metodens tilldelningar av TEXT (inte av frågesvar) som läses inne i blocket.
        namn_i_block = {n.id for b in block for n in ast.walk(b) if isinstance(n, ast.Name)}
        for n in ast.walk(metod):
            if (
                isinstance(n, ast.Assign)
                and _ar_text(n.value)
                and any(isinstance(m, ast.Name) and m.id in namn_i_block for m in n.targets)
            ):
                block.append(n.value)
        tabeller = _lasta_tabeller(_text(block))
        if tabeller:
            ut[metod.name] = tabeller
    return ut


def _kalla() -> str:
    return POSTGRES.read_text(encoding="utf-8")


def test_varje_oskopad_lasning_av_029s_tabeller_ar_registrerad():
    hittade = oskopade_lasningar(_kalla())
    saknas = sorted(set(hittade) - set(OSKOPADE_LASNINGAR))
    assert not saknas, (
        f"Oskopade läsningar av migration 029:s tabeller utan rad i app/storage/oskopat.py: {saknas}. "
        "Läs i kundens omfång (`self._scoped(tenant_id)`), eller skriv in metoden med skäl och anropare."
    )


def test_registret_bar_inga_gamla_rader():
    hittade = oskopade_lasningar(_kalla())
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
