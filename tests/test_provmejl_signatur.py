"""scripts/provmejl_signatur.py känner igen foten efter P3 (granskningen 2026-12-06, S6).

Kontrollen "ren avregistreringsadress" letade efter `https://www.snajp.se/avregistrera/`.
Sedan P3 skriver foten den korta länken `/a/<kod>`, så kontrollen blev alltid FEL och
skriptet avbröt med "kedjan gav inte det väntade mejlet". Den gamla formen godtas
fortfarande; en Railway-adress gör det aldrig.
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


skript = _ladda("provmejl_signatur")


def test_den_nya_foten_ar_en_ren_avregistreringsadress():
    text = "Hej\n\n--\nSnajp\nVill du inte få fler mejl från oss? Klicka här: https://www.snajp.se/a/abcdefgh234567ab"
    assert skript.ren_avregistreringsadress(text)


def test_den_engelska_raden_och_den_gamla_formen_godtas():
    assert skript.ren_avregistreringsadress("Click here: https://www.snajp.se/a/abcdefgh234567ab?l=en")
    assert skript.ren_avregistreringsadress("Avregistrera: https://www.snajp.se/avregistrera/" + "0" * 32)


def test_railway_adressen_och_en_lank_utan_kod_godtas_inte():
    assert not skript.ren_avregistreringsadress(
        "Klicka här: https://web-production-1fe2c.up.railway.app/a/abcdefgh234567ab"
    )
    assert not skript.ren_avregistreringsadress("Läs mer: https://www.snajp.se/a/kort")
