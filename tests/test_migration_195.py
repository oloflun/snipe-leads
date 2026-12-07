"""Migration 195 (planen P6 steg 1, granskningen av P6 småfynd 6): produkterna,
uppläggen och testet.

Filen är additiv: inga tabeller eller kolumner tas bort, inga rader raderas, och
varje ny tabell och kolumn skapas med `if not exists`, så att en omkörning inte
rör en befintlig rad. Villkor som byts (`drop constraint if exists` följt av
`add constraint`) är tillåtna: de tar inga data.

Synken main → development (scripts/railway_synk.py:SYNK): stegspecen sa att de
nya tabellerna skulle stå i synkens lista. Migrationen behandlar dem i stället
som kundens inställningar, som agent_configs och offers, och synkar dem inte.
Det är fråga T5 till Anton (docs/plan-buddy/p6.md). Testet låser dagens läge:
ändras beslutet ska tabellerna in i SYNK och det här testet vändas."""

import importlib.util
import re
from pathlib import Path

ROT = Path(__file__).resolve().parents[1]
FIL = ROT / "db" / "migrations" / "20261205140000_195_produkter_upplagg_tester.sql"
NYA_TABELLER = ("leads_produkter", "leads_upplagg", "leads_tester")


def _sql() -> str:
    # Kommentarerna bort: de får tala om att radera.
    return re.sub(r"--[^\n]*", "", FIL.read_text(encoding="utf-8")).lower()


def test_filen_ar_additiv():
    sql = _sql()
    assert not re.search(r"\bdrop\s+(table|column|schema|index)\b", sql)
    assert not re.search(r"\bdelete\s+from\b|\btruncate\b", sql)
    # Varje drop gäller ett villkor eller en policy som skapas igen i samma fil.
    for slag, namn in re.findall(r"\bdrop\s+(constraint|policy)\s+if\s+exists\s+(\w+)", sql):
        assert re.search(rf"\b(add\s+constraint|create\s+policy)\s+{namn}\b", sql), (slag, namn)


def test_tabeller_och_kolumner_skapas_bara_om_de_saknas():
    sql = _sql()
    for tabell in NYA_TABELLER:
        assert re.search(rf"create\s+table\s+if\s+not\s+exists\s+public\.{tabell}\b", sql), tabell
    assert not re.search(r"create\s+table\s+(?!if\s+not\s+exists)", sql)
    assert not re.search(r"add\s+column\s+(?!if\s+not\s+exists)", sql)


def test_tabellerna_synkas_inte_forran_anton_beslutat_t5():
    spec = importlib.util.spec_from_file_location("railway_synk", ROT / "scripts" / "railway_synk.py")
    synk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(synk)
    for tabell in NYA_TABELLER:
        assert tabell not in synk.SYNK, f"{tabell} synkas: vänd testet och stryk T5 i docs/plan-buddy/p6.md"
    assert "synkas" in FIL.read_text(encoding="utf-8"), "migrationen ska säga varför tabellerna inte synkas"
