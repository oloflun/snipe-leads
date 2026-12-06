"""scripts/snajpadress.py: en kunds Snajp-adress satt uttryckligen (Buddy
2026-12-07). Den rena delen; databasen nås bara av skriptet."""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

import pytest

ROT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROT / "scripts"))

import snajpadress  # noqa: E402

DOMAN = "avsandare.test"


def test_giltig_adress_blir_hel():
    assert snajpadress.kontrollera("Buddy", DOMAN) == f"buddy@{DOMAN}"
    assert snajpadress.kontrollera(f"buddy@{DOMAN}", DOMAN + ".") == f"buddy@{DOMAN}"


@pytest.mark.parametrize("lokal", ["postmaster", "abuse", "info", "b--y", "-buddy", "bud dy", "åke", "a" * 41, "x@annan.test"])
def test_ogiltig_eller_reserverad_adress_nekas(lokal):
    with pytest.raises(ValueError):
        snajpadress.kontrollera(lokal, DOMAN)


def test_planen():
    ny = f"buddy@{DOMAN}"
    assert snajpadress.planera(ny=ny, doman=DOMAN, egen=None, upptagen_av=None, skickade=0)[0] == "skapa"
    assert snajpadress.planera(ny=ny, doman=DOMAN, egen={"adress": ny}, upptagen_av=None, skickade=0)[0] == "inget"
    gammal = {"adress": f"telecom-buddy@{DOMAN}"}
    assert snajpadress.planera(ny=ny, doman=DOMAN, egen=gammal, upptagen_av=None, skickade=0)[0] == "byt"
    # En adress som skickat byts aldrig: svar kan vara på väg till den.
    assert snajpadress.planera(ny=ny, doman=DOMAN, egen=gammal, upptagen_av=None, skickade=3)[0] == "vagra"
    # En annan kunds adress tas aldrig.
    assert snajpadress.planera(ny=ny, doman=DOMAN, egen=None, upptagen_av="annan", skickade=0)[0] == "vagra"


def test_reserverade_som_i_tjansten():
    """Skriptet och tjänsten nekar samma adresser."""
    kalla = (ROT / "snajp-support" / "app" / "leads" / "avsandare.py").read_text(encoding="utf-8")
    m = re.search(r"_RESERVERADE_LOKALDELAR = (\{.*?\})", kalla, re.S)
    assert m and ast.literal_eval(m.group(1)) == snajpadress.RESERVERADE
