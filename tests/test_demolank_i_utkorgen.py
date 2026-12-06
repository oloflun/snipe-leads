"""scripts/demolank_i_utkorgen.py: den publika adressen ur kön (P3-följden, 2026-12-06).

Säger Railway nej till variabelfrågan läser skriptet den publika adressen ur
avregistreringslänken i det senast köade utkastet. Sedan P3 bär nya utkast den
korta länken `/a/<kod>`; den gamla `/avregistrera/<kod>` finns kvar i äldre.
Skriptet ska känna igen båda, och bara värden (origin) blir adressen.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROT = Path(__file__).resolve().parents[1]
SKRIPT = ROT / "scripts"


def _ladda(namn: str):
    sys.path.insert(0, str(SKRIPT))
    spec = importlib.util.spec_from_file_location(namn, SKRIPT / f"{namn}.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


skript = _ladda("demolank_i_utkorgen")

KORT = "abcdefgh234567ab"  # 16 tecken base32, gemener
LANG = "0123456789abcdef0123456789abcdef"  # den äldre koden, 32 hex


def test_den_korta_lanken_ger_adressen():
    kropp = f"Hej!\n\nVill du inte få fler mejl från oss? Klicka här https://web.example.test/a/{KORT}"
    assert skript.bas_url_ur_kropp(kropp) == "https://web.example.test"


def test_den_gamla_lanken_ger_fortfarande_adressen():
    kropp = f"Avregistrera dig: https://web.example.test/avregistrera/{LANG}\n"
    assert skript.bas_url_ur_kropp(kropp) == "https://web.example.test"


def test_ingen_lank_ger_tomt():
    assert skript.bas_url_ur_kropp("Hej, ingen fot här. Läs mer på https://web.example.test/a/b") == ""
    assert skript.bas_url_ur_kropp("") == ""
    assert skript.bas_url_ur_kropp(None) == ""


def test_en_kod_i_versaler_eller_med_mer_i_sokvagen_ar_ingen_avregistreringslank():
    assert skript.bas_url_ur_kropp(f"https://web.example.test/a/{KORT.upper()}") == ""
    assert skript.bas_url_ur_kropp(f"https://web.example.test/a/{KORT}/mer") == ""


def test_fotens_lank_sist_i_texten_vinner():
    kropp = f"https://annan.example.test/a/{KORT} ... foten: https://web.example.test/a/{KORT}"
    assert skript.bas_url_ur_kropp(kropp) == "https://web.example.test"


class _Markor:
    def __init__(self, rader):
        self.rader = rader
        self.sql = ""

    def execute(self, sql, *_a):
        self.sql = sql

    def fetchall(self):
        return self.rader


def test_kon_soker_bada_formerna_och_tar_forsta_utkastet_med_en_lank():
    cur = _Markor([("ingen länk här",), (f"Klicka här https://web.example.test/a/{KORT}",), (f"https://gammal.example.test/avregistrera/{LANG}",)])
    assert skript.bas_url_ur_kon(cur) == "https://web.example.test"
    assert "/(a|avregistrera)/" in cur.sql
    assert "outbound" in cur.sql and "order by created_at desc" in cur.sql


def test_tom_ko_ger_tomt():
    assert skript.bas_url_ur_kon(_Markor([])) == ""
