"""Ingen modul definierar samma funktion, klass eller konstant två gånger.

Två spår lade var sin `ar_kundbesok` i app/api/deps.py och var sin `_MANADER`
i imap-kopplingen (granskningen av samlat, småsak 1 och 2). Den senare
definitionen skuggar den förra utan ett ljud, så två ställen att hålla lika
blev ett ställe som gäller och ett som ser ut att gälla. En sammanslagning
som lägger till en andra definition fälls här."""

from __future__ import annotations

import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"


def _dubletter(body: list[ast.stmt], fil: str, ram: str = "") -> list[str]:
    sedda: dict[str, int] = {}
    fynd: list[str] = []
    for nod in body:
        namn: str | None = None
        if isinstance(nod, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            egenskap = any(
                (isinstance(d, ast.Attribute) and d.attr in ("setter", "getter", "deleter"))
                or (isinstance(d, ast.Name) and d.id == "overload")
                for d in nod.decorator_list
            )
            namn = None if egenskap else nod.name
            if isinstance(nod, ast.ClassDef):
                fynd += _dubletter(nod.body, fil, f"{nod.name}.")
        elif isinstance(nod, ast.Assign) and len(nod.targets) == 1 and isinstance(nod.targets[0], ast.Name):
            namn = nod.targets[0].id if nod.targets[0].id.isupper() else None
        if namn is None:
            continue
        if namn in sedda:
            fynd.append(f"{fil}:{sedda[namn]} och :{nod.lineno} {ram}{namn}")
        sedda[namn] = nod.lineno
    return fynd


def test_ingen_modul_definierar_samma_namn_tva_ganger():
    fynd: list[str] = []
    for fil in sorted(APP.rglob("*.py")):
        fynd += _dubletter(ast.parse(fil.read_text(encoding="utf-8")).body, str(fil.relative_to(APP.parent)))
    assert not fynd, "Dubbla definitioner (den senare skuggar den förra):\n" + "\n".join(fynd)
