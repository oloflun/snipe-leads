"""Migration 205 (granskningen av buddy/samlat, S5): produktens avsändare pekar
på en avsändare som finns. Statiska kontroller; ingen databas öppnas.

Minneslagrets tvilling (ta_bort_avsandare nollar produktens pekare) prövas i
tests/leads/test_avsandare.py."""

from __future__ import annotations

import re
from pathlib import Path

ROT = Path(__file__).resolve().parents[2]
MIGRATIONER = ROT / "db" / "migrations"
FIL = MIGRATIONER / "20261206210000_205_produktens_avsandare.sql"


def _sql() -> str:
    text = FIL.read_text(encoding="utf-8")
    return "\n".join(r for r in text.splitlines() if not r.lstrip().startswith("--")).lower()


def test_nyckeln_nollar_produktens_pekare_och_laggs_not_valid():
    sql = re.sub(r"\s+", " ", _sql())
    assert (
        "add constraint leads_produkter_avsandare_id_fkey foreign key (avsandare_id) "
        "references public.ss_avsandare(id) on delete set null not valid;"
    ) in sql
    assert "alter table public.leads_produkter validate constraint leads_produkter_avsandare_id_fkey;" in sql


def test_filen_ar_idempotent_och_additiv():
    sql = _sql()
    assert "if not exists (select 1 from pg_constraint where conname = 'leads_produkter_avsandare_id_fkey')" in sql
    assert not re.search(r"\bdrop\s+(table|column|constraint)\b|\bdelete\s+from\b|\btruncate\b", sql)
    # En pekare på en avsändare som redan saknas nollas före valideringen.
    assert sql.index("set avsandare_id = null") < sql.index("validate constraint")


def test_tabellerna_finns_fore_och_prefixet_ar_ensamt():
    avsandare = next(MIGRATIONER.glob("*_186_avsandare.sql"))
    produkter = next(MIGRATIONER.glob("*_195_produkter_upplagg_tester.sql"))
    assert avsandare.name < FIL.name and produkter.name < FIL.name
    prefix = [f.name.split("_", 1)[0] for f in MIGRATIONER.glob("*.sql")]
    assert prefix.count(FIL.name.split("_", 1)[0]) == 1
