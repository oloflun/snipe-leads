"""Ärendets ingång (planen för den autonoma supportagenten, uppgift 4.6, migration 221).

Ett ärende bär var det kom in: hjälprutan i appen, chatten på startsidan, mejlbron i
Snajps inkorg eller systemet. Kundens tre ingångar har källan 'kund', systemets ärenden
källan 'system', och lagringen vägrar en ingång som inte stämmer med den som skapade
ärendet. Dirigenten tar ärenden från alla tre kundingångarna och aldrig systemets.

Postgres har samma kontrakt (tests/db/test_arendets_ingang_db.py, kräver en databas).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from app.ka import dirigent as d
from app.ka.pahittade import pahittade
from app.storage.base import PLATTFORMSARENDE_INGANGAR, plattformsarendets_ingang
from app.storage.memory import MemoryStorage

from .test_dirigent import FALT, PA, modell, NU

MIGRATION = Path(__file__).resolve().parents[3] / "db" / "migrations" / "20261214210000_221_mejlets_akthet.sql"


@pytest.fixture
def anyio_backend():
    return "asyncio"


def test_ingangarna_ar_fyra_och_dirigentens_ar_kundens_tre():
    assert PLATTFORMSARENDE_INGANGAR == ("hjalpruta", "mejl", "chatt", "system")
    assert d.KUNDINGANGAR == frozenset({"hjalpruta", "mejl", "chatt"})


def test_ingangen_ur_den_som_skapade_arendet():
    assert plattformsarendets_ingang("kund", None) == "hjalpruta"
    assert plattformsarendets_ingang("system", None) == "system"
    assert plattformsarendets_ingang("kund", "mejl") == "mejl"
    assert plattformsarendets_ingang("kund", "chatt") == "chatt"
    for aktor, ingang in (("kund", "system"), ("system", "hjalpruta"), ("system", "mejl"),
                          ("kund", "telefon"), ("kund", "")):
        with pytest.raises(ValueError):
            plattformsarendets_ingang(aktor, ingang)


@pytest.mark.anyio
async def test_minneslagret_sparar_ingangen_och_vagrar_en_som_inte_stammer():
    s = MemoryStorage()
    hjalp = await s.skapa_plattformsarende(FALT)
    mejl = await s.skapa_plattformsarende(FALT, ingang="mejl")
    chatt = await s.skapa_plattformsarende(FALT, ingang="chatt")
    system = await s.skapa_plattformsarende(FALT, aktor="system", synlig_for_kund=False)
    assert [a["ingang"] for a in (hjalp, mejl, chatt, system)] == ["hjalpruta", "mejl", "chatt", "system"]
    assert [a["kalla"] for a in (hjalp, mejl, chatt, system)] == ["kund", "kund", "kund", "system"]
    # Uppslag och listor bär samma ingång som skapandet gav.
    assert (await s.hamta_plattformsarende(chatt["id"]))["ingang"] == "chatt"
    assert {a["id"]: a["ingang"] for a in await s.list_plattformsarenden()} == {
        hjalp["id"]: "hjalpruta", mejl["id"]: "mejl", chatt["id"]: "chatt", system["id"]: "system"}

    fore = len(await s.list_plattformsarenden())
    with pytest.raises(ValueError):
        await s.skapa_plattformsarende(FALT, ingang="system")
    with pytest.raises(ValueError):
        await s.skapa_plattformsarende(FALT, aktor="system", synlig_for_kund=False, ingang="chatt")
    assert len(await s.list_plattformsarenden()) == fore  # inget sparades


@pytest.mark.anyio
async def test_dirigenten_tar_arenden_fran_alla_tre_kundingangarna_och_aldrig_systemets():
    s = MemoryStorage()
    # Tre olika kunder, så att taket per kund och dygn inte avgör något.
    tagna = []
    for nr, ingang in enumerate(("hjalpruta", "mejl", "chatt")):
        falt = {**FALT, "kund_workspace_id": f"00000000-0000-4000-8000-0000000000b{nr}"}
        tagna.append(await s.skapa_plattformsarende(falt, ingang=ingang))
    system = await s.skapa_plattformsarende(FALT, aktor="system", synlig_for_kund=False)

    await d.kor(s, pahittade(), settings=PA, nu=NU, grind=d.las_grind(), modell=modell,
                avisera=_avisera)

    varv = await s.list_ka_varv(arende_ids=[a["id"] for a in (*tagna, system)])
    assert {v["arende_id"] for v in varv} == {a["id"] for a in tagna}


@pytest.mark.anyio
async def test_dirigenten_tar_inte_ett_kundarende_utan_kundingang():
    """Villkoret läser ingången, inte bara källan: ett kundärende vars ingång inte är en av
    kundens tre (en rad som skrivits förbi lagringens kontroll) tas aldrig."""
    s = MemoryStorage()
    a = await s.skapa_plattformsarende(FALT)
    s._plattformsarenden()[a["id"]]["ingang"] = "system"
    await d.kor(s, pahittade(), settings=PA, nu=NU, grind=d.las_grind(), modell=modell,
                avisera=_avisera)
    assert await s.list_ka_varv(arende_ids=[a["id"]]) == []


async def _avisera(*_):
    return None


def _sql() -> str:
    text = MIGRATION.read_text(encoding="utf-8")
    return "\n".join(r for r in text.splitlines() if not r.lstrip().startswith("--")).lower()


def test_migrationen_lagger_till_ingangen_additivt_och_idempotent():
    sql = _sql()
    assert "alter table public.plattformsarenden add column if not exists ingang text;" in sql
    assert "create table" not in sql
    assert not re.search(r"\bdrop\s+(table|column)\b", sql)
    assert re.findall(r"drop constraint if exists (\w+)", sql) == re.findall(r"add constraint (\w+)", sql)
    assert "plattformsarenden_ingang_check" in sql
    # Villkoret räknar upp exakt lagringens fyra ingångar, och knyter kundens tre till källan 'kund'.
    villkor = sql[sql.index("add constraint plattformsarenden_ingang_check"):]
    villkor = villkor[: villkor.index(";")]
    assert set(re.findall(r"'(\w+)'", villkor)) == set(PLATTFORMSARENDE_INGANGAR) | {"kund"}
    assert "kalla = 'kund'" in villkor and "kalla = 'system'" in villkor
    # Befintliga rader får ingången ur källan, bara där den saknas, så att en andra körning inte ändrar något.
    assert re.search(r"update public\.plattformsarenden\s+set ingang = case when kalla = 'kund' then 'hjalpruta'"
                     r" else 'system' end\s+where ingang is null;", sql)
