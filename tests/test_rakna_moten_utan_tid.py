"""scripts/rakna_moten_utan_tid.py: äldre leads i Möte utan mötespost räknas, inget skrivs (del E steg 15)."""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROT = Path(__file__).resolve().parents[1]


def _skript():
    spec = importlib.util.spec_from_file_location("rakna_moten_utan_tid", ROT / "scripts" / "rakna_moten_utan_tid.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def test_bara_leads_utan_post_och_inte_arkiverade_raknas():
    rakna = _skript().rakna
    prospekt = [
        ("p1", "t", "meeting", None, "tr1"),      # ingen post: ska få en
        ("p2", "t", "meeting", None, None),       # ingen tråd: ska få en, tråden skapas
        ("p3", "t", "meeting", None, "tr3"),      # har redan en post
        ("p4", "t", "won", "2026-11-01", "tr4"),  # arkiverad: räknas inte
        ("p5", "u", "meeting", None, "tr5"),      # annan kund
    ]
    moten = [("t", "p3", "bekraftad"), ("u", "p1", "utan_tid"), ("t", "p5", "avbokad")]
    ut = rakna(prospekt, moten)
    assert ut["prospekt"] == ["p1", "p2", "p5"]
    assert ut["att_skapa"] == 3 and ut["redan_med_post"] == 1 and ut["arkiverade"] == 1 and ut["utan_trad"] == 1
    assert ut["per_kund"] == {"t": 2, "u": 1}


def test_skriptet_skriver_aldrig():
    kalla = (ROT / "scripts" / "rakna_moten_utan_tid.py").read_text(encoding="utf-8").lower()
    for ord_ in ("update ", "insert ", "delete ", "commit()"):
        assert ord_ not in kalla, ord_
