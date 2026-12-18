"""Varven och ärendets källa i minneslagret (migration 183). Postgres har samma kontrakt
(paritetstestet tests/invariants/test_inv_store_001.py)."""

from __future__ import annotations

import pytest

from app.storage.memory import MemoryStorage

FALT = {
    "rapportor_user_id": "00000000-0000-4000-8000-000000000001", "rapportor_namn": "Kim",
    "kund_workspace_id": "00000000-0000-4000-8000-0000000000aa", "kund_tenant_slug": "kunden",
    "vy": "egen", "roll": "owner", "sida": "/dashboard/leads", "gjorde": "x", "hande": "y",
}


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_kallan_satts_ur_den_som_skapade_arendet():
    s = MemoryStorage()
    assert (await s.skapa_plattformsarende(FALT))["kalla"] == "kund"
    assert (await s.skapa_plattformsarende(FALT, aktor="system", synlig_for_kund=False))["kalla"] == "system"


@pytest.mark.anyio
async def test_varv_skapas_en_gang_andras_med_villkor_och_listas_i_ordning():
    s = MemoryStorage()
    arende = await s.skapa_plattformsarende(FALT)
    forsta = await s.skapa_ka_varv(arende["id"], varv=1)
    assert forsta["lage"] == "underlag" and forsta["bilder"] == [] and forsta["granskarvarv"] == 0
    assert await s.skapa_ka_varv(arende["id"], varv=1) is None  # samma nummer två gånger
    assert await s.skapa_ka_varv("00000000-0000-4000-8000-00000000ffff", varv=1) is None
    andra = await s.skapa_ka_varv(arende["id"], varv=2, slag="aterstallning", lage="kodar")

    andrad = await s.andra_ka_varv(forsta["id"], falt={"lage": "kodar", "underlag": {"steg": "1. Öppna"}},
                                   kraver_lage=("underlag",))
    assert andrad["lage"] == "kodar" and andrad["underlag"] == {"steg": "1. Öppna"}
    # Villkoret håller inte längre: ingenting skrivs.
    assert await s.andra_ka_varv(forsta["id"], falt={"lage": "grind"}, kraver_lage=("underlag",)) is None

    with pytest.raises(ValueError):
        await s.andra_ka_varv(forsta["id"], falt={"okant_falt": 1})
    with pytest.raises(ValueError):
        await s.andra_ka_varv(forsta["id"], falt={"lage": "hittepa"})

    varven = await s.list_ka_varv(arende_ids=[arende["id"]])
    assert [v["varv"] for v in varven] == [1, 2] and varven[1]["slag"] == "aterstallning" and varven[1]["id"] == andra["id"]
    assert await s.list_ka_varv(arende_ids=[]) == []


@pytest.mark.anyio
async def test_varvets_nya_falt_skrivs_och_lases():
    s = MemoryStorage()
    a = await s.skapa_plattformsarende(FALT)
    v = await s.skapa_ka_varv(a["id"], varv=1)
    nytt = await s.andra_ka_varv(v["id"], falt={"bas": "a" * 40, "kodkorning": "k-1", "forsok": 1,
                                                 "andring_sha256": "b" * 64, "lage": "publiceras"})
    assert (nytt["bas"], nytt["kodkorning"], nytt["forsok"], nytt["lage"]) == ("a" * 40, "k-1", 1, "publiceras")


@pytest.mark.anyio
async def test_ett_nytt_varv_har_de_nya_falten_tomma():
    s = MemoryStorage()
    a = await s.skapa_plattformsarende(FALT)
    v = await s.skapa_ka_varv(a["id"], varv=1)
    assert (v["bas"], v["kodkorning"], v["granskorning"], v["andring_sha256"], v["main_andringsbegaran"]) == (
        None, None, None, None, None)
    assert v["forsok"] == 0


def test_migration_211_lagger_till_falten_additivt_och_postgres_laser_dem():
    """Migrationen är additiv och idempotent, och Postgres läser och skriver samma fält som minnet."""
    from pathlib import Path

    from app.storage.base import KA_VARV_FALT
    from app.storage.postgres import PostgresStorage

    sql = next((Path(__file__).resolve().parents[3] / "db" / "migrations").glob("*_211_ka_korningar.sql")).read_text(encoding="utf-8")
    nya = ("bas", "kodkorning", "granskorning", "andring_sha256", "forsok", "main_andringsbegaran")
    for namn in nya:
        assert f"add column if not exists {namn} " in sql, namn
        assert namn in KA_VARV_FALT, namn
        assert namn in PostgresStorage._KA_VARV_KOLUMNER, namn
    assert "drop constraint if exists ka_varv_lage_check" in sql
    # Idempotent: varje villkor som läggs till tas först bort, så att en andra körning inte faller.
    import re

    tillagda = re.findall(r"add constraint (\w+)", sql)
    assert tillagda, "migrationen lägger inte till något villkor"
    for namn in tillagda:
        assert sql.find(f"drop constraint if exists {namn};") != -1, namn
        assert sql.find(f"drop constraint if exists {namn};") < sql.find(f"add constraint {namn}"), namn
    assert "create table" not in sql.lower() and "drop column" not in sql.lower()
