"""INV-SPARR-001: varje stoppande sändspärr har ett par i beredskapen.

Varje `GuardBeslut(BLOCKERA, "<regel>", …, orsak=…)` i sändspärren
(app/leads/send_guard.py) och i sändaren (app/leads/scheduler.py) står antingen
i `beredskap.SPARR_KRAV`, parad med kravet och fältet som åtgärdar den, eller i
`beredskap.UTAN_KRAV` med skälet till att den inte beror på kundens uppgifter.
En ny spärr utan par fälls här: annars stoppas kundens utskick av något som
varken Kom igång, Godkänn-knappen eller felraden kan peka på (Buddy
2026-12-04), och P4 vet inte om stoppet ska bli ett plattformsärende.

Testet läser källan med `ast`, så att en spärr i en gren som inga tester når
ändå räknas. Ett planterat par visar att kontrollen fäller.
"""

from __future__ import annotations

import ast
from pathlib import Path

from app.leads import beredskap

APP = Path(__file__).resolve().parents[2] / "app" / "leads"
KALLOR = (APP / "send_guard.py", APP / "scheduler.py")
BLOCKERANDE = {"BLOCKERA", "SG_BLOCKERA"}


def _namn(nod: ast.AST) -> str | None:
    if isinstance(nod, ast.Name):
        return nod.id
    if isinstance(nod, ast.Attribute):
        return nod.attr
    return None


def _strangar(nod: ast.AST) -> list[str]:
    """Regelns literal, eller båda grenarna i ett villkorsuttryck."""
    if isinstance(nod, ast.Constant) and isinstance(nod.value, str):
        return [nod.value]
    if isinstance(nod, ast.IfExp):
        return _strangar(nod.body) + _strangar(nod.orelse)
    raise AssertionError(f"Spärrens regel på rad {getattr(nod, 'lineno', '?')} är inte en literal: skriv den som text.")


def stoppande_par(kalla: str) -> set[tuple[str, str | None]]:
    """(regel, orsak) för varje blockerande GuardBeslut i källan."""
    par: set[tuple[str, str | None]] = set()
    for nod in ast.walk(ast.parse(kalla)):
        if not (isinstance(nod, ast.Call) and _namn(nod.func) == "GuardBeslut"):
            continue
        if not nod.args or _namn(nod.args[0]) not in BLOCKERANDE:
            continue
        assert len(nod.args) >= 2, f"GuardBeslut på rad {nod.lineno} saknar regel"
        orsak = None
        for kw in nod.keywords:
            if kw.arg == "orsak":
                assert isinstance(kw.value, ast.Constant), f"orsak på rad {nod.lineno} är inte en literal"
                orsak = kw.value.value
        if len(nod.args) >= 4:
            assert isinstance(nod.args[3], ast.Constant), f"orsak på rad {nod.lineno} är inte en literal"
            orsak = nod.args[3].value
        for regel in _strangar(nod.args[1]):
            par.add((regel, orsak))
    return par


def oparade(par: set[tuple[str, str | None]]) -> set[tuple[str, str | None]]:
    kanda = {(k.regel, k.orsak) for k in beredskap.SPARR_KRAV} | set(beredskap.UTAN_KRAV)
    return par - kanda


def _alla_par() -> set[tuple[str, str | None]]:
    return set().union(*(stoppande_par(f.read_text(encoding="utf-8")) for f in KALLOR))


def test_varje_stoppande_sparr_har_ett_par():
    saknas = oparade(_alla_par())
    assert not saknas, (
        f"Stoppande spärrar utan par i beredskap.SPARR_KRAV eller UTAN_KRAV: {sorted(saknas, key=str)}. "
        "Beror spärren på kundens uppgifter: lägg ett Sparrkrav med kravet och fältet. Annars: lägg den i "
        "UTAN_KRAV med skälet."
    )


def test_varje_par_i_registret_finns_i_koden():
    par = _alla_par()
    doda = [k for k in beredskap.SPARR_KRAV if (k.regel, k.orsak) not in par]
    assert not doda, f"SPARR_KRAV pekar på spärrar som inte finns i koden: {doda}"
    doda_utan = [n for n in beredskap.UTAN_KRAV if n not in par]
    assert not doda_utan, f"UTAN_KRAV pekar på spärrar som inte finns i koden: {doda_utan}"


def test_varje_krav_i_registret_finns_bland_kraven():
    for k in beredskap.SPARR_KRAV:
        assert k.krav in beredskap.KRAV, f"{k} pekar på ett krav som inte finns i beredskap.KRAV"
        if k.falt is not None:
            assert beredskap.KRAV[k.krav].falt == k.falt, f"{k}: fältet skiljer sig från kravets"


def test_regel_1_och_2_bar_sin_orsak():
    """Regel 1 och 2 kan stoppa av flera skäl: varje stopp bär sin orsak."""
    for regel, orsak in _alla_par():
        if regel in ("1_avsandaridentifikation", "2_avregistrering"):
            assert orsak, f"{regel} stoppar utan orsak: kravet går inte att peka ut"


def test_en_planterad_sparr_utan_par_falls():
    planterad = 'GuardBeslut(BLOCKERA, "9_ny_sparr", "Något saknas.", orsak="nytt_falt")\n'
    assert oparade(stoppande_par(planterad)) == {("9_ny_sparr", "nytt_falt")}
    villkor = 'GuardBeslut(SG_BLOCKERA, "a" if x else "exempelbolag", "skäl")\n'
    assert oparade(stoppande_par(villkor)) == {("a", None)}
    # En spärr som bara köar om eller granskar räknas inte.
    assert stoppande_par('GuardBeslut(KOLA_OM, "5_volymtak", "vänta")\n') == set()
