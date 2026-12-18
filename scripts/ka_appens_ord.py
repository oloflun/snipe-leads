#!/usr/bin/env python
"""Appens egna ord för svarspaketet (planen 2026-12-13, uppgift 3.4).

Svarspaketet (`snajp-support/app/granskare/svarspaket.py`) går till Claude-sidan, och inget
värde ur granskarens inspelning får finnas kvar i det. Det som står kvar är appens eget
ordförråd, och det ska gå att belägga i repot, inte gissas ur formen:

- **fältnamn**: en nyckel i ett svar står bara kvar om den är ett av appens egna fältnamn.
- **koder**: ett värde i ett lägesfält står bara kvar om det är en av appens egna koder för
  just det fältet.
- **vägdelar**: en del av en adress står bara kvar om den är en del av appens egna vägar.

Källorna, och bara de (aldrig `docs/`, prov, förhandsvisningar eller demo- och exempeldata):

- webbens typer: egenskaperna i `type X = {...}` och `interface X {...}` i `app/`,
  `components/` och `lib/`, och strängarna i egenskapens typ (`relation: Relation` med
  `type Relation = "customer" | ...`, också genom `typeof X[number]` på en lista `as const`),
- backendens svarsmodeller: fälten i pydantic-modellerna i `snajp-support/app` (med alias),
  `Literal[...]` och uppräkningar som koder, ruttfunktionernas parametrar, och nycklarna i de
  ordböcker API-modulerna svarar med (`snajp-support/app/api` och `snajp-support/app/crm`),
- lagringens kolumner: kolumnerna i `create table` och `add column` i `db/migrations/`, och
  villkoren `kolumn in ('a', 'b')` som koder,
- vägarna: mapparna i `app/` (utan grupper och dynamiska delar), rutternas fasta delar i
  backenden (`APIRouter(prefix=...)` och `@router.get("/...")`) och vyernas nycklar i
  `lib/crm/vyregister.ts`.

Körs för hand när en källa ändrats, och utfallet committas:

    python scripts/ka_appens_ord.py                # skriver om filen
    python scripts/ka_appens_ord.py --kontrollera  # slutkod 1 om filen inte stämmer

`snajp-support/tests/granskare/test_appens_ord.py` fäller när filen ligger för långt efter
källorna (taken står i provet). En fil som ligger lite efter är ofarlig: ett fält som saknas
maskas i svarspaketet. Bygg ändå om filen inför varje släpp till main.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path
from typing import Iterable, Iterator

ROT = Path(__file__).resolve().parents[1]
FIL = ROT / "snajp-support" / "app" / "granskare" / "appens_ord.json"

#: Webbens mappar. Bara TypeScript och TSX.
WEBBMAPPAR: tuple[str, ...] = ("app", "components", "lib")
#: Backendens modeller läses i hela appen, svarens ordböcker bara i API:t och CRM:et.
BACKEND = Path("snajp-support") / "app"
SVARSMAPPAR: tuple[Path, ...] = (BACKEND / "api", BACKEND / "crm")
MIGRATIONER = Path("db") / "migrations"
VYREGISTER = Path("lib") / "crm" / "vyregister.ts"

#: Sökvägar som aldrig läses: prov, förhandsvisningar och påhittad data (samma som vokabulären),
#: och svarspaketets egna moduler: paketets form är inte appens ordförråd.
_UTESLUTNA = re.compile(
    r"(^|/)(__tests__|tests?|fixtures?)(/|$)"
    r"|(^|/)app/a/prov(/|$)"
    r"|\.(test|spec)\.(tsx?|py)$"
    r"|(forhandsvisning|demo|exempel|mock|fixture|provdata|testdata|pahittad|svarspaket)",
    re.IGNORECASE,
)
#: Ett namn som kan vara ett fältnamn, en kod eller en vägdel. Bara ASCII: ett ord med å, ä
#: eller ö är text för en människa, inte ett namn i koden.
_NAMN = re.compile(r"^[A-Za-z_$][A-Za-z0-9_$-]{0,63}$")
_KOD = re.compile(r"^[A-Za-z0-9_.:/+-]{1,48}$")
_VAGDEL = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,63}$")


def _relativ(sokvag: Path) -> str:
    return sokvag.relative_to(ROT).as_posix()


def _filer(mappar: Iterable[Path], monster: tuple[str, ...]) -> Iterator[Path]:
    for mapp in mappar:
        bas = ROT / mapp
        if not bas.is_dir():
            continue
        hittade = [f for m in monster for f in bas.rglob(m)]
        for fil in sorted(hittade, key=_relativ):
            rel = _relativ(fil)
            if "node_modules" in rel.split("/") or _UTESLUTNA.search(rel):
                continue
            yield fil


def _las(fil: Path) -> str:
    return fil.read_text(encoding="utf-8", errors="replace")


# -- Webbens typer ---------------------------------------------------------------------------

#: Strängar och kommentarer i ett stycke TypeScript: kommentarerna tas bort, strängarna står kvar.
_TS_TOKEN = re.compile(r"\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*'|`(?:[^`\\]|\\.)*`|//[^\n]*|/\*.*?\*/", re.DOTALL)
_TYPALIAS = re.compile(r"\btype\s+([A-Za-z_$][\w$]*)\s*(?:<[^=;{]*>)?\s*=")
_GRANSSNITT = re.compile(r"\binterface\s+([A-Za-z_$][\w$]*)[^{;]*\{")
_KONSTLISTA = re.compile(r"\bconst\s+([A-Za-z_$][\w$]*)\s*(?::[^=]*)?=\s*\[")
_EGENSKAP = re.compile(
    r"(?:^|[{;,(\n])\s*(?:readonly\s+)?(?:\"([^\"\n]+)\"|'([^'\n]+)'|([A-Za-z_$][\w$]*))\s*\??\s*:(?!:)"
)
_STRANG = re.compile(r"\"((?:[^\"\\\n]|\\.)*)\"|'((?:[^'\\\n]|\\.)*)'")
_IDENT = re.compile(r"[A-Za-z_$][\w$]*")


def _utan_kommentarer(text: str) -> str:
    return _TS_TOKEN.sub(lambda m: "" if m.group(0)[:2] in ("//", "/*") else m.group(0), text)


def _till_slut(text: str, start: int, *, stopp: str, oppnar: str = "{[(<", stanger: str = "}])>") -> int:
    """Index där ett uttryck som börjar vid `start` slutar: vid ett av `stopp` på djup noll,
    eller där en öppnad parentes stängs. Strängar hoppas över."""
    djup = 0
    i = start
    while i < len(text):
        c = text[i]
        if c in "\"'`":
            slut = text.find(c, i + 1)
            while slut != -1 and text[slut - 1] == "\\":
                slut = text.find(c, slut + 1)
            i = len(text) if slut == -1 else slut + 1
            continue
        if c in oppnar:
            djup += 1
        elif c in stanger:
            if c == ">" and i > 0 and text[i - 1] == "=":
                i += 1
                continue  # pilen i en funktionstyp
            djup -= 1
            if djup < 0:
                return i
        elif djup == 0 and c in stopp:
            return i
        i += 1
    return i


def _strangar(text: str) -> list[str]:
    return [m.group(1) if m.group(1) is not None else m.group(2) for m in _STRANG.finditer(text)]


def _typer_i_fil(text: str) -> tuple[list[tuple[str, str]], dict[str, list[str]]]:
    """Egenskaperna (namn och typens text) och typernas alias i en fil."""
    text = _utan_kommentarer(text)
    egenskaper: list[tuple[str, str]] = []
    alias: dict[str, list[str]] = {}
    kroppar: list[str] = []
    for m in _TYPALIAS.finditer(text):
        slut = _till_slut(text, m.end(), stopp=";")
        kropp = text[m.end():slut]
        alias.setdefault(m.group(1), []).append(kropp)
        kroppar.append(kropp)
    for m in _GRANSSNITT.finditer(text):
        slut = _till_slut(text, m.end(), stopp="")
        kroppar.append("{" + text[m.end():slut])
    for m in _KONSTLISTA.finditer(text):
        slut = _till_slut(text, m.end(), stopp="")
        efter = text[slut + 1:slut + 20]
        if re.match(r"\s*as\s+const\b", efter):
            alias.setdefault(m.group(1), []).append(text[m.end() - 1:slut + 1])
    for kropp in kroppar:
        if "{" not in kropp:
            continue
        for e in _EGENSKAP.finditer(kropp):
            namn = e.group(1) or e.group(2) or e.group(3)
            slut = _till_slut(kropp, e.end(), stopp=";,\n")
            egenskaper.append((namn, kropp[e.end():slut]))
    return egenskaper, alias


def _koder_ur_typ(typ: str, alias: dict[str, list[str]], djup: int = 0) -> set[str]:
    """Strängarna i en typ, också genom alias (`Relation`, `typeof RELATIONER[number]`)."""
    ut = set(_strangar(typ))
    if djup < 6:
        for namn in set(_IDENT.findall(re.sub(r"\"[^\"]*\"|'[^']*'", "", typ))):
            for kropp in alias.get(namn, ()):
                ut |= _koder_ur_typ(kropp, alias, djup + 1)
    return ut


def webbens_typer() -> tuple[set[str], dict[str, set[str]]]:
    egenskaper: list[tuple[str, str]] = []
    alias: dict[str, list[str]] = {}
    for fil in _filer([Path(m) for m in WEBBMAPPAR], ("*.ts", "*.tsx")):
        e, a = _typer_i_fil(_las(fil))
        egenskaper.extend(e)
        for namn, kroppar in a.items():
            alias.setdefault(namn, []).extend(kroppar)
    falt: set[str] = set()
    koder: dict[str, set[str]] = {}
    for namn, typ in egenskaper:
        falt.add(namn)
        funna = _koder_ur_typ(typ, alias)
        if funna:
            koder.setdefault(namn, set()).update(funna)
    return falt, koder


# -- Backendens svarsmodeller ----------------------------------------------------------------

_MODELLBASER = frozenset({"BaseModel", "BaseSettings", "RootModel"})
_UPPRAKNINGSBASER = frozenset({"Enum", "StrEnum", "IntEnum"})
_RUTTMETODER = frozenset({"get", "post", "put", "patch", "delete", "head", "options", "api_route", "websocket"})


def _basnamn(bas: ast.expr) -> str:
    if isinstance(bas, ast.Name):
        return bas.id
    if isinstance(bas, ast.Attribute):
        return bas.attr
    if isinstance(bas, ast.Subscript):
        return _basnamn(bas.value)
    return ""


def _konstanter(nod: ast.AST) -> list[str]:
    return [n.value for n in ast.walk(nod) if isinstance(n, ast.Constant) and isinstance(n.value, str)]


def _monster_till_koder(monster: str) -> set[str]:
    """`^(-?updated|name)$` ger updated, -updated och name. Bara enkla alternativ."""
    m = re.fullmatch(r"\^\(([^()]*)\)\$", monster)
    if not m:
        return set()
    ut: set[str] = set()
    for alt in m.group(1).split("|"):
        valfritt = alt.startswith("-?")
        ord_ = alt[2:] if valfritt else alt
        if not re.fullmatch(r"[A-Za-z0-9_]+", ord_):
            return set()
        ut.add(ord_)
        if valfritt:
            ut.add("-" + ord_)
    return ut


class _Backend:
    def __init__(self) -> None:
        self.falt: set[str] = set()
        self.koder: dict[str, set[str]] = {}
        self.vagdelar: set[str] = set()
        self._literal_alias: dict[str, set[str]] = {}
        self._modeller: set[str] = set()
        self._hjalpare: dict[str, list[tuple[int, str, str]]] = {}

    def _kod(self, namn: str, koder: Iterable[str]) -> None:
        koder = set(koder)
        if koder:
            self.koder.setdefault(namn, set()).update(koder)

    def _annotationens_koder(self, annotation: ast.expr | None) -> set[str]:
        if annotation is None:
            return set()
        ut: set[str] = set()
        for nod in ast.walk(annotation):
            if isinstance(nod, ast.Subscript) and _basnamn(nod.value) == "Literal":
                ut |= set(_konstanter(nod.slice))
            elif isinstance(nod, ast.Name) and nod.id in self._literal_alias:
                ut |= self._literal_alias[nod.id]
        return ut

    def forsta_varvet(self, trad: ast.Module) -> None:
        """Alias och uppräkningar i modulen, och vilka klasser som är modeller."""
        for nod in trad.body:
            if isinstance(nod, ast.Assign) and len(nod.targets) == 1 and isinstance(nod.targets[0], ast.Name):
                varde = nod.value
                if isinstance(varde, ast.Subscript) and _basnamn(varde.value) == "Literal":
                    self._literal_alias.setdefault(nod.targets[0].id, set()).update(_konstanter(varde.slice))
            elif isinstance(nod, ast.AnnAssign) and isinstance(nod.target, ast.Name) and nod.value is not None:
                varde = nod.value
                if isinstance(varde, ast.Subscript) and _basnamn(varde.value) == "Literal":
                    self._literal_alias.setdefault(nod.target.id, set()).update(_konstanter(varde.slice))
        for nod in ast.walk(trad):
            if not isinstance(nod, ast.ClassDef):
                continue
            baser = {_basnamn(b) for b in nod.bases}
            if baser & _UPPRAKNINGSBASER:
                koder = set()
                for rad in nod.body:
                    if isinstance(rad, ast.Assign) and isinstance(rad.value, ast.Constant) and isinstance(rad.value.value, str):
                        koder.add(rad.value.value)
                self._literal_alias.setdefault(nod.name, set()).update(koder)
            if baser & (_MODELLBASER | self._modeller):
                self._modeller.add(nod.name)

    def andra_varvet(self, trad: ast.Module, *, svarsmodul: bool) -> None:
        for nod in ast.walk(trad):
            if isinstance(nod, ast.ClassDef) and nod.name in self._modeller:
                for rad in nod.body:
                    if not (isinstance(rad, ast.AnnAssign) and isinstance(rad.target, ast.Name)):
                        continue
                    namn = rad.target.id
                    if namn.startswith("_") or namn == "model_config":
                        continue
                    namnen = [namn]
                    if isinstance(rad.value, ast.Call) and _basnamn(rad.value.func) == "Field":
                        for kw in rad.value.keywords:
                            if kw.arg in ("alias", "validation_alias", "serialization_alias") and \
                                    isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                                namnen.append(kw.value.value)
                    koder = self._annotationens_koder(rad.annotation)
                    for n in namnen:
                        self.falt.add(n)
                        self._kod(n, koder)
            elif isinstance(nod, ast.Call) and _basnamn(nod.func) == "APIRouter":
                for kw in nod.keywords:
                    if kw.arg == "prefix" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                        self._vag(kw.value.value)
            elif isinstance(nod, (ast.FunctionDef, ast.AsyncFunctionDef)):
                rutt = False
                for dek in nod.decorator_list:
                    if isinstance(dek, ast.Call) and isinstance(dek.func, ast.Attribute) and dek.func.attr in _RUTTMETODER:
                        if dek.args and isinstance(dek.args[0], ast.Constant) and isinstance(dek.args[0].value, str):
                            self._vag(dek.args[0].value)
                            rutt = True
                if rutt:
                    args = [*nod.args.posonlyargs, *nod.args.args, *nod.args.kwonlyargs]
                    standard = [None] * (len(nod.args.posonlyargs) + len(nod.args.args) - len(nod.args.defaults)) \
                        + list(nod.args.defaults) + list(nod.args.kw_defaults)
                    for arg, std in zip(args, standard):
                        if arg.arg in ("self", "request", "response"):
                            continue
                        self.falt.add(arg.arg)
                        self._kod(arg.arg, self._annotationens_koder(arg.annotation))
                        if isinstance(std, ast.Call):
                            self._query(arg.arg, std)
            if svarsmodul:
                if isinstance(nod, ast.Dict):
                    for nyckel, varde in zip(nod.keys, nod.values):
                        if isinstance(nyckel, ast.Constant) and isinstance(nyckel.value, str):
                            self.falt.add(nyckel.value)
                            # Ett fast ord som svaret bär under nyckeln är en av appens koder för den.
                            if isinstance(varde, ast.Constant) and isinstance(varde.value, str):
                                self._kod(nyckel.value, [varde.value])
                elif isinstance(nod, ast.Call) and _basnamn(nod.func) == "dict":
                    for kw in nod.keywords:
                        if kw.arg:
                            self.falt.add(kw.arg)
                            if isinstance(kw.value, ast.Call):
                                self._query(kw.arg, kw.value)
                            elif isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                                self._kod(kw.arg, [kw.value.value])
                if isinstance(nod, ast.Call):
                    self._hjalparens_koder(nod)

    def hjalpare(self, trad: ast.Module) -> None:
        """Funktioner i en svarsmodul som lägger en parameter under en nyckel i svaret
        (`fel(status, kod, ...)` ger `{"code": kod}`). Ett fast ord i anropet blir en kod för
        nyckeln."""
        for nod in trad.body:
            if not isinstance(nod, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            parametrar = [a.arg for a in (*nod.args.posonlyargs, *nod.args.args)]
            for inre in ast.walk(nod):
                if not isinstance(inre, ast.Dict):
                    continue
                for nyckel, varde in zip(inre.keys, inre.values):
                    if isinstance(nyckel, ast.Constant) and isinstance(nyckel.value, str) and                             isinstance(varde, ast.Name) and varde.id in parametrar:
                        self._hjalpare.setdefault(nod.name, []).append(
                            (parametrar.index(varde.id), varde.id, nyckel.value))

    def _hjalparens_koder(self, anrop: ast.Call) -> None:
        for index, parameter, nyckel in self._hjalpare.get(_basnamn(anrop.func), ()):
            varden = [anrop.args[index]] if index < len(anrop.args) else []
            varden += [kw.value for kw in anrop.keywords if kw.arg == parameter]
            for v in varden:
                if isinstance(v, ast.Constant) and isinstance(v.value, str):
                    self._kod(nyckel, [v.value])

    def _query(self, namn: str, anrop: ast.Call) -> None:
        """`Query(..., pattern="^(a|b)$")`: koderna i mönstret hör till parametern."""
        for kw in anrop.keywords:
            if kw.arg in ("pattern", "regex") and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                self._kod(namn, _monster_till_koder(kw.value.value))

    def _vag(self, vag: str) -> None:
        for del_ in vag.split("/"):
            if del_ and "{" not in del_:
                self.vagdelar.add(del_)


def backendens_modeller() -> tuple[set[str], dict[str, set[str]], set[str]]:
    b = _Backend()
    trad: list[tuple[Path, ast.Module]] = []
    for fil in _filer([BACKEND], ("*.py",)):
        try:
            trad.append((fil, ast.parse(_las(fil))))
        except SyntaxError:
            continue
    # Två varv över modulerna: en modell som ärver en modell i en annan modul räknas också.
    for _ in range(2):
        for _fil, t in trad:
            b.forsta_varvet(t)
    svarsmappar = [(ROT / m) for m in SVARSMAPPAR]
    for fil, t in trad:
        if any(m in fil.parents for m in svarsmappar):
            b.hjalpare(t)
    for fil, t in trad:
        b.andra_varvet(t, svarsmodul=any(m in fil.parents for m in svarsmappar))
    return b.falt, b.koder, b.vagdelar


# -- Lagringens kolumner ---------------------------------------------------------------------

_SQL_KOMMENTAR = re.compile(r"--[^\n]*")
_SKAPA_TABELL = re.compile(r"create\s+table\s+(?:if\s+not\s+exists\s+)?[\w.\"]+\s*\(", re.IGNORECASE)
_KOLUMNRAD = re.compile(
    r"^\s*\"?([a-z_][a-z0-9_]*)\"?\s+(?:uuid|text|varchar|character|char|citext|integer|int|int2|int4|int8|bigint|"
    r"smallint|serial|bigserial|boolean|bool|jsonb|json|timestamptz|timestamp|date|time|interval|numeric|decimal|"
    r"real|double|float|bytea|inet|tsvector|money)\b",
    re.IGNORECASE,
)
_LAGG_TILL_KOLUMN = re.compile(r"add\s+column\s+(?:if\s+not\s+exists\s+)?\"?([a-z_][a-z0-9_]*)\"?", re.IGNORECASE)
_VILLKOR_IN = re.compile(r"\b([a-z_][a-z0-9_]*)\s+in\s*\(\s*('(?:[^']|'')*'(?:\s*,\s*'(?:[^']|'')*')*)\s*\)", re.IGNORECASE)
_VILLKOR_ARRAY = re.compile(
    r"\b([a-z_][a-z0-9_]*)\s*=\s*any\s*\(\s*array\s*\[\s*('(?:[^']|'')*'(?:\s*,\s*'(?:[^']|'')*')*)\s*\]", re.IGNORECASE
)
_SQL_STRANG = re.compile(r"'((?:[^']|'')*)'")
_SQL_ORD = frozenset({"constraint", "primary", "unique", "check", "foreign", "references", "exclude", "like"})


def lagringens_kolumner() -> tuple[set[str], dict[str, set[str]]]:
    falt: set[str] = set()
    koder: dict[str, set[str]] = {}
    for fil in _filer([MIGRATIONER], ("*.sql",)):
        text = _SQL_KOMMENTAR.sub("", _las(fil))
        for m in _SKAPA_TABELL.finditer(text):
            slut = _till_slut(text, m.end(), stopp="", oppnar="(", stanger=")")
            for rad in re.split(r",\s*\n|\n", text[m.end():slut]):
                k = _KOLUMNRAD.match(rad)
                if k and k.group(1).lower() not in _SQL_ORD:
                    falt.add(k.group(1))
        falt.update(m.group(1) for m in _LAGG_TILL_KOLUMN.finditer(text))
        for monster in (_VILLKOR_IN, _VILLKOR_ARRAY):
            for m in monster.finditer(text):
                varden = [s.replace("''", "'") for s in _SQL_STRANG.findall(m.group(2))]
                koder.setdefault(m.group(1), set()).update(varden)
    return falt, koder


# -- Vägarna ---------------------------------------------------------------------------------


def webbens_vagar() -> set[str]:
    ut: set[str] = set()
    bas = ROT / "app"
    for mapp in bas.rglob("*"):
        if not mapp.is_dir() or "node_modules" in mapp.parts:
            continue
        for del_ in mapp.relative_to(bas).parts:
            if del_.startswith(("(", "[", "_", "@", ".")):
                continue
            ut.add(del_)
    register = ROT / VYREGISTER
    if register.is_file():
        text = _utan_kommentarer(_las(register))
        for m in _TYPALIAS.finditer(text):
            slut = _till_slut(text, m.end(), stopp=";")
            kropp = text[m.end():slut]
            if "{" not in kropp:
                ut.update(_strangar(kropp))
        for m in re.finditer(r"\bnyckel\s*:\s*\"([^\"]+)\"", text):
            ut.update(m.group(1).split("/"))
        for m in re.finditer(r"\bfran\(\s*\"([^\"]+)\"\s*,\s*\"([^\"]+)\"", text):
            ut.update((m.group(1), m.group(2)))
    return ut


# -- Hela filen ------------------------------------------------------------------------------


def bygg() -> dict[str, object]:
    w_falt, w_koder = webbens_typer()
    b_falt, b_koder, b_vagar = backendens_modeller()
    l_falt, l_koder = lagringens_kolumner()
    falt = {f for f in (w_falt | b_falt | l_falt) if _NAMN.match(f)}
    koder: dict[str, set[str]] = {}
    for kalla in (w_koder, b_koder, l_koder):
        for namn, varden in kalla.items():
            if not _NAMN.match(namn):
                continue
            rena = {v for v in varden if _KOD.match(v)}
            if rena:
                koder.setdefault(namn, set()).update(rena)
    vagdelar = {v for v in (webbens_vagar() | b_vagar) if _VAGDEL.match(v)}
    return {
        "faltnamn": sorted(falt),
        "koder": {namn: sorted(koder[namn]) for namn in sorted(koder)},
        "vagdelar": sorted(vagdelar),
    }


def text(data: dict[str, object]) -> str:
    return json.dumps(data, ensure_ascii=False, indent=1, sort_keys=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    tolk = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    tolk.add_argument("--kontrollera", action="store_true", help="slutkod 1 om filen inte stämmer med källorna")
    args = tolk.parse_args(argv)
    ny = text(bygg())
    if args.kontrollera:
        gammal = FIL.read_bytes().decode("utf-8") if FIL.exists() else ""
        if gammal.replace("\r\n", "\n") != ny:
            print("appens_ord.json stämmer inte med källorna: kör python scripts/ka_appens_ord.py", file=sys.stderr)
            return 1
        return 0
    FIL.write_bytes(ny.encode("utf-8"))
    data = json.loads(ny)
    print(f"{len(data['faltnamn'])} fältnamn, {len(data['koder'])} fält med koder, {len(data['vagdelar'])} vägdelar")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
