"""Kalenderkopplingens dataskydd (planen 2026-12-04, del F och F0).

- Nycklarna till en riktig kalender lämnar aldrig main: ingen av tabellerna
  synkas till development (scripts/railway_synk.py, SYNK).
- Kopplingen raderas med användaren (kaskad från auth.users) och står i
  raderingsskriptets förteckning, så att ett registerutdrag nämner den.
- Inbjudningskön kaskaderar med mötet.
"""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

ROT = Path(__file__).resolve().parents[1]
MIGRATIONER = ROT / "db" / "migrations"


def _modul(namn: str, fil: Path):
    sys.path.insert(0, str(fil.parent))
    spec = importlib.util.spec_from_file_location(namn, fil)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def _migration(nummer: str) -> str:
    traffar = [p for p in MIGRATIONER.glob(f"*_{nummer}_*.sql")]
    assert len(traffar) == 1, traffar
    return traffar[0].read_text(encoding="utf-8")


def test_kalenderns_tabeller_synkas_aldrig_till_development():
    synk = _modul("railway_synk", ROT / "scripts" / "railway_synk.py").SYNK
    for tabell in ("kalenderkopplingar", "kalender_tillstand", "kalender_utskick"):
        assert tabell not in synk, f"{tabell} får inte synkas: nycklar och kalenderdata lämnar aldrig main"


def test_kopplingen_raderas_med_anvandaren():
    sql = _migration("181")
    tabell = re.search(r"create table if not exists public\.kalenderkopplingar \((.*?)\n\);", sql, re.S).group(1)
    assert re.search(r"user_id\s+uuid not null references auth\.users\(id\) on delete cascade", tabell)
    assert re.search(r"tenant_id\s+uuid not null references public\.ss_tenants\(id\) on delete cascade", tabell)
    assert "unique (user_id, leverantor)" in tabell
    tillstand = re.search(r"create table if not exists public\.kalender_tillstand \((.*?)\n\);", sql, re.S).group(1)
    assert re.search(r"user_id\s+uuid not null references auth\.users\(id\) on delete cascade", tillstand)


def test_kontots_adress_star_i_raderingens_forteckning():
    gdpr = _modul("gdpr_radera", ROT / "scripts" / "gdpr_radera.py")
    assert ("kalenderkopplingar", "konto_epost") in {(t, k) for t, k, *_ in gdpr.MANUELLT}
