"""INV-SEC-019: varje läsning av en tabell som bär ett lead filtrerar på
användarens omfång, eller står i registret med skäl (planen P11 steg 3,
granskningen M2, app/storage/omfangsregister.py).

Tabellistan tas fram mekaniskt ur migrationerna (db/migrations/*.sql), inte ur
en handskriven lista: `prospects`, varje tabell med en kolumn `prospect_id`,
och varje tabell som med en obligatorisk referens pekar på en sådan tabell
(meddelandet på tråden, mötestiden på mötet), om och om igen. En ny tabell som
bär ett lead fångas därmed utan att någon kommer ihåg att skriva upp den.
Tabeller som med flit inte bär insynen står i `TABELLER_UTAN_INSYN` med skäl.

Testet läser storage/postgres.py som syntaxträd. En metod LÄSER en av
tabellerna när dess SQL (strängarna i metoden och klassens SQL-konstanter den
använder) har `select` och `from`/`join` mot tabellen. En sådan metod ska
anropa ett av omfångsvillkoren (`_omfang_...`) eller stå i
`OSKOPADE_LASNINGAR`. Minneslagrets tvilling till en filtrerande metod ska
filtrera likadant: dekoreras med `_omfangsfilter` eller pröva omfånget själv
(`omfang.` eller `self._syns_...`).

Samma krav gäller skrivningarna (`update`, `delete from`, granskningen M3):
en massåtgärd med id i kroppen bär villkoret i själva uppdateringen, och det
som inte gör det står i `OSKOPADE_SKRIVNINGAR` med skäl.

Egna SQL-frågor utanför lagringen (CRM:ets tidslinje och kundlista,
granskningen M1) prövas likadant per funktion: den filtrerar (`_omfang_...`
eller `omfang.`) eller står i `EGEN_SQL_UTAN_INSYN`.

Det fångar en ny väg till kunddata som glömmer omfånget, oavsett vilken
API-väg som anropar den, eftersom filtret sitter i lagringen."""

from __future__ import annotations

import ast
import re
from functools import cache
from pathlib import Path

from app.storage.omfangsregister import (
    EGEN_SQL_UTAN_INSYN,
    OSKOPADE_LASNINGAR,
    OSKOPADE_SKRIVNINGAR,
    TABELLER_UTAN_INSYN,
)

STORAGE = Path(__file__).resolve().parents[2] / "app" / "storage"
MIGRATIONER = Path(__file__).resolve().parents[3] / "db" / "migrations"


def _kolumner() -> dict[str, list[tuple[str, str | None, bool]]]:
    """tabell -> [(kolumn, refererad tabell eller None, obligatorisk)] ur
    `create table` och `alter table ... add column` i migrationerna."""
    ut: dict[str, list[tuple[str, str | None, bool]]] = {}
    ref_re = re.compile(r"references\s+(?:public\.)?(\w+)", re.I)
    for fil in sorted(MIGRATIONER.glob("*.sql")):
        s = re.sub(r"--[^\n]*", "", fil.read_text(encoding="utf-8", errors="replace"))
        for m in re.finditer(r"create table (?:if not exists )?(?:public\.)?(\w+)\s*\(", s, re.I):
            i, djup = m.end(), 1
            while djup and i < len(s):
                djup += {"(": 1, ")": -1}.get(s[i], 0)
                i += 1
            for rad in re.split(r",\s*\n", s[m.end():i - 1]):
                k = re.match(r"\s*(\w+)\s+\w+", rad)
                if not k:
                    continue
                ref = ref_re.search(rad)
                ut.setdefault(m.group(1).lower(), []).append(
                    (k.group(1).lower(), ref.group(1).lower() if ref else None,
                     bool(re.search(r"not null|primary key", rad, re.I)))
                )
        for m in re.finditer(
            r"alter table (?:if exists )?(?:only )?(?:public\.)?(\w+)\s+add column (?:if not exists )?(\w+)([^;,]*)", s, re.I
        ):
            ref = ref_re.search(m.group(3))
            ut.setdefault(m.group(1).lower(), []).append(
                (m.group(2).lower(), ref.group(1).lower() if ref else None, bool(re.search(r"not null", m.group(3), re.I)))
            )
    return ut


@cache
def leadtabeller() -> frozenset[str]:
    """Tabellerna som bär ett lead, ur migrationerna."""
    kolumner = _kolumner()
    bar = {"prospects"}
    while True:
        nya = {
            t for t, cols in kolumner.items()
            if t not in bar and any(c == "prospect_id" or (r in bar and obl and c != "tenant_id") for c, r, obl in cols)
        }
        if not nya:
            return frozenset(bar)
        bar |= nya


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


def _lasare(monster: str = r"\bselect\b", fore: str = r"(from|join)") -> tuple[set[str], set[str]]:
    """(metoder som läser tabellerna, av dem de som filtrerar). Med `monster`
    och `fore` för skrivningarna i stället: `update t` och `delete from t`."""
    tabeller = sorted(leadtabeller() - set(TABELLER_UTAN_INSYN))
    src, metoder, konst = _metoder(STORAGE / "postgres.py")
    lasare, filtrerar = set(), set()
    for namn, f in metoder.items():
        kropp = ast.get_source_segment(src, f) or ""
        sql = " ".join(n.value for n in ast.walk(f) if isinstance(n, ast.Constant) and isinstance(n.value, str))
        sql += " " + " ".join(ast.get_source_segment(src, n) or "" for n in ast.walk(f) if isinstance(n, ast.JoinedStr))
        sql += " " + " ".join(konst[k] for k in re.findall(r"self\.(_[A-Z][A-Z_]+)", kropp) if k in konst)
        if not re.search(monster, sql, re.I):
            continue
        traff = any(re.search(rf"\b{fore}\s+(public\.)?{t}\b", sql, re.I) for t in tabeller)
        if not traff and re.search(rf"\b{fore}\s+\{{\w+\}}", sql, re.I):
            # Tabellen ur en variabel (`update {tabell}`, spara_kontaktspar): en
            # tabell som bär ett lead och står som sträng i funktionen räknas
            # (granskningen av samlat, småsak 3).
            strangar = {n.value for n in ast.walk(f) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
            traff = bool(strangar & set(tabeller))
        if not traff:
            continue
        lasare.add(namn)
        if re.search(r"\b_omfang_(prospekt|via_prospekt|via_trad|korning)\(", kropp):
            filtrerar.add(namn)
    return lasare, filtrerar


def test_tabellistan_tas_ur_migrationerna():
    tabeller = leadtabeller()
    # De fem första och de granskningen M2 pekade ut ska alltid hittas; gör de
    # inte det har tolkningen av migrationerna gått sönder.
    for t in ("prospects", "outreach_threads", "outreach_messages", "send_queue", "leads_job_ledger",
              "lead_uppgifter", "lead_moten", "lead_samtal", "lead_anteckningar", "lead_handelser",
              "prospect_status_logg", "lead_mote_tider"):
        assert t in tabeller, t
    for t, skal in TABELLER_UTAN_INSYN.items():
        assert t in tabeller, f"{t} bär inte längre ett lead: stryk raden i omfangsregister.py"
        assert len(skal) > 15, t


def test_varje_lasning_filtrerar_eller_star_i_registret():
    lasare, filtrerar = _lasare()
    assert len(lasare) > 50, "detekteringen hittar inte läsningarna längre"
    glomda = sorted(lasare - filtrerar - set(OSKOPADE_LASNINGAR))
    assert not glomda, (
        f"Läser en tabell som bär ett lead utan omfång: {glomda}. Lägg till "
        "_omfang_prospekt/_omfang_via_prospekt/_omfang_via_trad/_omfang_korning i frågan och "
        "filtrera minneslagrets tvilling, eller skriv metoden i storage/omfangsregister.py med skälet."
    )


def test_registret_har_bara_levande_oskopade_lasningar():
    lasare, filtrerar = _lasare()
    for namn, skal in OSKOPADE_LASNINGAR.items():
        assert namn in lasare, f"{namn} läser inte längre tabellerna: stryk raden i omfangsregister.py"
        assert namn not in filtrerar, f"{namn} filtrerar nu: stryk raden i omfangsregister.py"
        assert len(skal) > 15, namn


def _skrivare() -> tuple[set[str], set[str]]:
    return _lasare(r"\b(update|delete)\b", r"(update|delete\s+from)")


def test_varje_skrivning_filtrerar_eller_star_i_registret():
    skrivare, filtrerar = _skrivare()
    assert len(skrivare) > 20, "detekteringen hittar inte skrivningarna längre"
    assert {"arkivera_prospekt", "markera_notiser_lasta", "update_lead_task"} <= filtrerar
    assert "spara_kontaktspar" in skrivare, "detekteringen ser inte `update {tabell}` längre"
    glomda = sorted(skrivare - filtrerar - set(OSKOPADE_SKRIVNINGAR))
    assert not glomda, (
        f"Skriver i en tabell som bär ett lead utan omfång: {glomda}. Lägg omfångets villkor i "
        "uppdateringen (som arkivera_prospekt) och i minneslagrets tvilling, eller skriv metoden i "
        "OSKOPADE_SKRIVNINGAR med skälet."
    )
    for namn, skal in OSKOPADE_SKRIVNINGAR.items():
        assert namn in skrivare, f"{namn} skriver inte längre tabellerna: stryk raden i omfangsregister.py"
        assert namn not in filtrerar, f"{namn} filtrerar nu: stryk raden i omfangsregister.py"
        assert len(skal) > 15, namn


def _egen_sql() -> dict[str, bool]:
    """fil:funktion utanför lagringen med SQL mot tabellerna -> filtrerar den?"""
    tabeller = sorted(leadtabeller() - set(TABELLER_UTAN_INSYN))
    ut: dict[str, bool] = {}
    app_dir = STORAGE.parent
    for fil in sorted(app_dir.rglob("*.py")):
        if STORAGE in fil.parents:
            continue
        src = fil.read_text(encoding="utf-8")
        for f in ast.walk(ast.parse(src)):
            if not isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            sql = " ".join(n.value for n in ast.walk(f) if isinstance(n, ast.Constant) and isinstance(n.value, str))
            sql += " " + " ".join(ast.get_source_segment(src, n) or "" for n in ast.walk(f) if isinstance(n, ast.JoinedStr))
            if not re.search(r"\b(select|update|delete)\b", sql, re.I):
                continue
            if any(re.search(rf"\b(from|join|update|delete\s+from)\s+(public\.)?{t}\b", sql, re.I) for t in tabeller):
                kropp = ast.get_source_segment(src, f) or ""
                namn = f"app/{fil.relative_to(app_dir).as_posix()}:{f.name}"
                ut[namn] = bool(re.search(r"\b_omfang_(prospekt|via_prospekt|via_trad|korning)\(|\bomfang\.", kropp))
    return ut


def test_egen_sql_utanfor_lagringen_filtrerar_eller_star_i_registret():
    funna = _egen_sql()
    assert "app/crm/tidslinje.py:_prospekt" in funna, "detekteringen hittar inte tidslinjens fråga längre"
    glomda = sorted(n for n, filtrerar in funna.items() if not filtrerar and n not in EGEN_SQL_UTAN_INSYN)
    assert not glomda, (
        f"Egen SQL mot en tabell som bär ett lead utan omfång: {glomda}. Lägg _omfang_prospekt i frågan "
        "(och omfang.syns_prospekt i minnets gren), eller skriv funktionen i EGEN_SQL_UTAN_INSYN med skälet."
    )
    for namn, skal in EGEN_SQL_UTAN_INSYN.items():
        assert namn in funna and not funna[namn], f"{namn}: stryk raden i omfangsregister.py"
        assert len(skal) > 15, namn


def test_minneslagret_filtrerar_samma_lasningar():
    _, filtrerar = _lasare()
    filtrerar |= _skrivare()[1]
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
