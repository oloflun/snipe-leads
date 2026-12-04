"""INV-MOTE-001 — bara kalender/utskick.py skapar, flyttar eller ställer in en
händelse med deltagare (planen 2026-12-04, del F steg 7).

Tre lås:
1. Ingen modul utanför `app/kalender/utskick.py` anropar leverantörens
   `skapa_handelse`, `flytta_handelse` eller `stall_in_handelse` (genomförandena själva
   definierar dem och räknas inte).
2. Hos Google står `sendUpdates` (det som når deltagaren) bara i de tre
   metoderna, och hos Microsoft står `attendees` bara där mötet skapas och läses.
3. utskick.py prövar testläget, spegelmarkören och mottagarens spärrar.
   Beteendet (en avregistrerad, Kontakta inte- eller begränsad mottagare får
   ingen inbjudan) prövas i tests/kalender/test_utskick.py.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "app"
UTSKICK = APP / "kalender" / "utskick.py"
GENOMFORANDEN = {APP / "kalender" / n for n in ("microsoft.py", "google.py", "pahittad.py", "leverantor.py")}
ANROP = re.compile(r"\.\s*(?:skapa_handelse|flytta_handelse|stall_in_handelse)\s*\(")


def test_bara_utskick_anropar_leverantorens_motesmetoder():
    traffar = []
    for fil in APP.rglob("*.py"):
        if fil == UTSKICK or fil in GENOMFORANDEN:
            continue
        if ANROP.search(fil.read_text(encoding="utf-8")):
            traffar.append(str(fil.relative_to(APP)))
    assert not traffar, f"skapar, flyttar eller ställer in en händelse utanför kalender/utskick.py: {traffar}"
    assert ANROP.search(UTSKICK.read_text(encoding="utf-8")), "utskick.py ska vara den som anropar"


def _funktioner_som_namner(fil: Path, ord_: str) -> set[str]:
    trad = ast.parse(fil.read_text(encoding="utf-8"))
    ut = set()
    for klass in ast.walk(trad):
        if isinstance(klass, (ast.FunctionDef, ast.AsyncFunctionDef)) and ord_ in ast.unparse(klass):
            ut.add(klass.name)
    return ut


def test_google_meddelar_deltagaren_bara_i_de_tre_anropen():
    fil = APP / "kalender" / "google.py"
    assert _funktioner_som_namner(fil, "sendUpdates") == {"skapa_handelse", "flytta_handelse", "stall_in_handelse"}
    # Utanför genomförandena nämns den inte alls.
    for annan in APP.rglob("*.py"):
        if annan != fil:
            assert "sendUpdates" not in annan.read_text(encoding="utf-8").replace("`sendUpdates`", ""), annan


def test_microsoft_satter_deltagare_bara_nar_motet_skapas():
    fil = APP / "kalender" / "microsoft.py"
    trad = ast.parse(fil.read_text(encoding="utf-8"))
    skriver = set()
    for f in ast.walk(trad):
        if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for n in ast.walk(f):
                if isinstance(n, ast.Dict) and any(isinstance(k, ast.Constant) and k.value == "attendees" for k in n.keys):
                    skriver.add(f.name)
    assert skriver == {"skapa_handelse"}


def test_utskick_fragar_testlaget_och_mottagarens_sparrar():
    kalla = UTSKICK.read_text(encoding="utf-8")
    assert "testlage.ar_testlage" in kalla
    assert "mottagarens_sparrar" in kalla and "list_suppressions" in kalla and "kontakta_inte_adresser" in kalla
    assert "spegel_info" in kalla
