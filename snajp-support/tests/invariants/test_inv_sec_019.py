"""INV-SEC-019: varje läsning av prospekt, trådar, meddelanden, kö och
körningar filtrerar på användarens omfång, eller står i registret med skäl
(planen P11 steg 3, app/storage/omfangsregister.py).

Testet läser storage/postgres.py som syntaxträd. En metod LÄSER en av
tabellerna när dess SQL (strängarna i metoden och klassens SQL-konstanter den
använder) har `select` och `from`/`join` mot tabellen. En sådan metod ska
anropa ett av omfångsvillkoren (`_omfang_...`) eller stå i
`OSKOPADE_LASNINGAR`. Minneslagrets tvilling till en filtrerande metod ska
filtrera likadant: dekoreras med `_omfangsfilter` eller pröva omfånget själv
(`omfang.` eller `self._syns_...`).

Det fångar en ny väg till kunddata som glömmer omfånget, oavsett vilken
API-väg som anropar den, eftersom filtret sitter i lagringen."""

from __future__ import annotations

import ast
import re
from pathlib import Path

from app.storage.omfangsregister import OSKOPADE_LASNINGAR, TABELLER

STORAGE = Path(__file__).resolve().parents[2] / "app" / "storage"


def _metoder(fil: Path) -> tuple[str, dict[str, ast.AST], dict[str, str]]:
    src = fil.read_text(encoding="utf-8")
    trad = ast.parse(src)
    metoder: dict[str, ast.AST] = {}
    konst: dict[str, str] = {}
    for cls in (n for n in trad.body if isinstance(n, ast.ClassDef)):
        for n in cls.body:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                metoder[n.name] = n
            elif isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
                konst[n.targets[0].id] = ast.get_source_segment(src, n.value) or ""
    return src, metoder, konst


def _lasare() -> tuple[set[str], set[str]]:
    """(metoder som läser tabellerna, av dem de som filtrerar)."""
    src, metoder, konst = _metoder(STORAGE / "postgres.py")
    lasare, filtrerar = set(), set()
    for namn, f in metoder.items():
        kropp = ast.get_source_segment(src, f) or ""
        sql = " ".join(n.value for n in ast.walk(f) if isinstance(n, ast.Constant) and isinstance(n.value, str))
        sql += " " + " ".join(ast.get_source_segment(src, n) or "" for n in ast.walk(f) if isinstance(n, ast.JoinedStr))
        sql += " " + " ".join(konst[k] for k in re.findall(r"self\.(_[A-Z][A-Z_]+)", kropp) if k in konst)
        if not re.search(r"\bselect\b", sql, re.I):
            continue
        if not any(re.search(rf"\b(from|join)\s+(public\.)?{t}\b", sql, re.I) for t in TABELLER):
            continue
        lasare.add(namn)
        if re.search(r"\b_omfang_(prospekt|via_prospekt|via_trad|korning)\(", kropp):
            filtrerar.add(namn)
    return lasare, filtrerar


def test_varje_lasning_filtrerar_eller_star_i_registret():
    lasare, filtrerar = _lasare()
    assert len(lasare) > 30, "detekteringen hittar inte läsningarna längre"
    glomda = sorted(lasare - filtrerar - set(OSKOPADE_LASNINGAR))
    assert not glomda, (
        f"Läser prospekt, trådar, kö eller körningar utan omfång: {glomda}. Lägg till "
        "_omfang_prospekt/_omfang_via_prospekt/_omfang_via_trad/_omfang_korning i frågan och "
        "filtrera minneslagrets tvilling, eller skriv metoden i storage/omfangsregister.py med skälet."
    )


def test_registret_har_bara_levande_oskopade_lasningar():
    lasare, filtrerar = _lasare()
    for namn, skal in OSKOPADE_LASNINGAR.items():
        assert namn in lasare, f"{namn} läser inte längre tabellerna: stryk raden i omfangsregister.py"
        assert namn not in filtrerar, f"{namn} filtrerar nu: stryk raden i omfangsregister.py"
        assert len(skal) > 15, namn


def test_minneslagret_filtrerar_samma_lasningar():
    _, filtrerar = _lasare()
    src, metoder, _ = _metoder(STORAGE / "memory.py")
    saknas = []
    for namn in sorted(filtrerar):
        f = metoder.get(namn)
        assert f is not None, f"MemoryStorage saknar {namn}"
        dekorerad = any(
            isinstance(d, ast.Call) and getattr(d.func, "id", "") == "_omfangsfilter" for d in f.decorator_list
        )
        kropp = ast.get_source_segment(src, f) or ""
        if not (dekorerad or re.search(r"\bomfang\.|self\._syns_", kropp)):
            saknas.append(namn)
    assert not saknas, f"Minneslagret filtrerar inte: {saknas} (dekorera med _omfangsfilter)"
