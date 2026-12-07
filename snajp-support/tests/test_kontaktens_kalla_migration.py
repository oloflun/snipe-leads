"""Migration 203 (kontaktens källa, P12): statiska kontroller.

Ingen databas öppnas. Testet håller sant det migrationens huvud lovar: kolumnerna
står på public.prospects och gallras med raden, ingen ny tabell skapas, och källan
är låst till de värden som foten kan säga (app/leads/utskicksfot.py:KALLOR).
"""

from __future__ import annotations

import re
from pathlib import Path

ROT = Path(__file__).resolve().parents[2]
MIGRATIONER = ROT / "db" / "migrations"
FIL = MIGRATIONER / "20261206200000_203_kontaktens_kalla.sql"


def _sql() -> str:
    text = FIL.read_text(encoding="utf-8")
    return "\n".join(r for r in text.splitlines() if not r.lstrip().startswith("--"))


def test_kolumnerna_star_pa_prospekten_och_ingen_ny_tabell_skapas():
    sql = _sql().lower()
    for kolumn, typ in (("kontakt_kalla", "text"), ("kontakt_hamtad_at", "timestamptz"), ("kontakt_profil_url", "text")):
        assert f"alter table public.prospects add column if not exists {kolumn} {typ};" in sql
    assert "create table" not in sql
    # Additiv: inget tas bort utom checkarna som läggs tillbaka (idempotens).
    assert not re.search(r"\bdrop\s+(table|column)\b", sql)
    assert re.findall(r"drop constraint if exists (\w+)", sql) == re.findall(r"add constraint (\w+)", sql)


def test_kallan_ar_last_till_det_foten_kan_saga():
    from app.leads.utskicksfot import KALLOR

    sql = _sql()
    check = re.search(r"kontakt_kalla is null or kontakt_kalla in \(([^)]*)\)", sql)
    assert check, "checken på kontakt_kalla saknas"
    tillatna = set(re.findall(r"'([^']+)'", check.group(1)))
    assert tillatna == {k for k in KALLOR if k}
    # En Kaspr-kontakt bär datum och profil.
    assert "kontakt_kalla is distinct from 'kaspr' or (kontakt_hamtad_at is not null and kontakt_profil_url is not null)" in sql


def test_kaspr_modulens_kalla_ar_den_checken_slapper_in():
    from app.leads.sources import kaspr

    assert kaspr.KALLA in re.findall(r"'([^']+)'", re.search(r"in \(([^)]*)\)", _sql()).group(1))


def test_gallringen_raderar_prospektet_hela_raden():
    """Den senaste definitionen av gallra_tenant raderar prospekten, så att kolumnerna
    (profiladressen är en personuppgift) gallras med raden."""
    definitioner = sorted(
        f for f in MIGRATIONER.glob("*.sql")
        if "create or replace function public.gallra_tenant" in f.read_text(encoding="utf-8").lower()
    )
    assert definitioner, "gallra_tenant saknas"
    senaste = definitioner[-1]
    assert senaste.name < FIL.name, "en senare gallring måste prövas mot de nya kolumnerna"
    assert "delete from public.prospects where id = any(v_prospekt);" in senaste.read_text(encoding="utf-8")


def test_checkarna_laggs_utan_langt_las_och_valideras_sedan():
    """Granskningen 2026-12-06: `add constraint … check` validerar hela prospects under
    ACCESS EXCLUSIVE. `not valid` följt av `validate constraint` delar upp det, men i en
    transaktion (railway_migrate.py kör filen i en) hålls tabellåset till commit ändå;
    kommentaren i migrationen säger det (granskningen av samlat, småsak 7)."""
    sql = _sql().lower()
    for namn in re.findall(r"add constraint (\w+)", sql):
        lagg = re.search(rf"add constraint {namn}\s+check\s*\((.*?)\)\s*not valid;", sql, re.S)
        assert lagg, f"{namn} läggs utan not valid"
        assert f"alter table public.prospects validate constraint {namn};" in sql


def test_migrationens_tidsstampel_ar_ensam():
    """Prefixet krockade med p7:s 191 (20261206100000). Railway läser hela filnamnet,
    men ett verktyg som läser bara prefixet ser en dubblett."""
    prefix = [f.name.split("_", 1)[0] for f in MIGRATIONER.glob("*.sql")]
    assert prefix.count(FIL.name.split("_", 1)[0]) == 1
