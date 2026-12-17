"""Den låsta bedömningen (planen 2026-12-13, uppgift 6.2).

Agentens första bedömning (sorteringens utslag och lägets koder, `overlamning.bedomning`)
sparas på varvet när den görs och går inte att ändra. Lärslingan (6.3) jämför den med vad
människan sedan gjorde, så den får aldrig skrivas om i efterhand.

* Lagringen nekar varje skrivning av `bedomning` på ett varv som redan bär en, också null
  och samma värde igen (`BedomningenArLast`). Varvets övriga fält skrivs som förut, och ett
  villkor på läget som inte håller ger None som förut, inte ett nekande.
* Bedömningen kan sparas när varvet skapas (`skapa_ka_varv(bedomning=...)`).
* Dirigenten sparar bedömningen också när sorteringen ger ärendet till den kodande agenten,
  i samma skrivning som skapar varvet, i skarpt läge och i skuggläget.
* Migration 224 lägger låset i databasen: en utlösare som nekar en skrivning av kolumnen när
  den redan är satt. Additiv och idempotent. Databasens prov: `tests/db/test_ka_bedomning_last_db.py`.

Påhittade ärenden och minneslagringen. Alla namn är påhittade.
"""

from __future__ import annotations

import re
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.storage.base import BedomningenArLast
from app.storage.memory import MemoryStorage
from tests.ka.test_overlamning import FALT, NU, rapport

BEDOMNING = {"spar": ["rattning"], "skal": None, "manniska": False, "delas_av": 1, "lage": {}}


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _varv(s: MemoryStorage, **kw) -> dict:
    a = await s.skapa_plattformsarende(dict(FALT))
    return await s.skapa_ka_varv(a["id"], varv=1, **kw)


# -- Lagringen ----------------------------------------------------------------------------


@pytest.mark.anyio
async def test_forsta_bedomningen_skrivs_och_ett_forsok_att_skriva_over_nekas():
    s = MemoryStorage()
    v = await _varv(s)
    skrivet = await s.andra_ka_varv(v["id"], falt={"bedomning": BEDOMNING, "lage": "eskalerad"},
                                    kraver_lage=("underlag",))
    assert skrivet["bedomning"] == BEDOMNING
    for annan in ({**BEDOMNING, "skal": "spar_miljo"}, None, dict(BEDOMNING)):
        with pytest.raises(BedomningenArLast):
            await s.andra_ka_varv(v["id"], falt={"bedomning": annan, "forsok": 5})
    [kvar] = await s.list_ka_varv(arende_ids=[v["arende_id"]])
    # Ingenting i den nekade skrivningen nådde varvet, inte heller fälten bredvid.
    assert kvar["bedomning"] == BEDOMNING and kvar["forsok"] == 0


@pytest.mark.anyio
async def test_ovriga_falt_skrivs_som_forut_och_villkoret_pa_laget_gar_fore():
    s = MemoryStorage()
    v = await _varv(s)
    await s.andra_ka_varv(v["id"], falt={"bedomning": BEDOMNING})
    assert (await s.andra_ka_varv(v["id"], falt={"forsok": 2, "lage": "kodar"}))["forsok"] == 2
    # Villkoret på läget håller inte: None som förut, utan att låset prövas.
    assert await s.andra_ka_varv(v["id"], falt={"bedomning": None}, kraver_lage=("grind",)) is None
    # Ett varv utan bedömning tar emot en, och null skrivs utan att något låses.
    w = await _varv(s)
    assert (await s.andra_ka_varv(w["id"], falt={"bedomning": None}))["bedomning"] is None
    assert (await s.andra_ka_varv(w["id"], falt={"bedomning": BEDOMNING}))["bedomning"] == BEDOMNING


@pytest.mark.anyio
async def test_bedomningen_kan_sparas_nar_varvet_skapas_och_ar_last_darefter():
    s = MemoryStorage()
    v = await _varv(s, bedomning=BEDOMNING)
    assert v["bedomning"] == BEDOMNING
    with pytest.raises(BedomningenArLast):
        await s.andra_ka_varv(v["id"], falt={"bedomning": {**BEDOMNING, "delas_av": 2}})
    # En bedömning som inte är ett objekt vägras redan när varvet skapas.
    with pytest.raises(ValueError):
        await _varv(s, bedomning=["inte", "ett", "objekt"])


@pytest.mark.anyio
async def test_laset_ar_ett_valueerror_och_anroparens_objekt_ror_inte_varvet():
    assert issubclass(BedomningenArLast, ValueError)
    s = MemoryStorage()
    egen = {"spar": ["rattning"], "lage": {"las": {"LEADS_AUTOPILOT": "av"}}}
    v = await _varv(s, bedomning=egen)
    egen["lage"]["las"]["LEADS_AUTOPILOT"] = "pa"
    egen["spar"].append("miljo")
    [kvar] = await s.list_ka_varv(arende_ids=[v["arende_id"]])
    assert kvar["bedomning"] == {"spar": ["rattning"], "lage": {"las": {"LEADS_AUTOPILOT": "av"}}}


# -- Dirigenten ---------------------------------------------------------------------------


async def _kor_en_runda(s: MemoryStorage, *, skugga: bool) -> dict:
    from app.ka import dirigent as d
    from app.ka.pahittade import pahittade

    a = await s.skapa_plattformsarende(dict(FALT))
    await s.spara_granskning(arende_id=a["id"], varv=None, utfall="rapport", skal=None,
                             rapport=rapport("granssnitt"), modell="prov", bild_bred=None, bild_telefon=None,
                             bilder_gallras_at=NU + timedelta(days=30))

    async def avisera(_a, _k):
        return None

    await d.kor(s, pahittade(), settings=SimpleNamespace(ka_pa=True, granskare_pa=True, ka_skugga=skugga),
                nu=NU, avisera=avisera, grind=d.las_grind(), modell=None)
    [v] = await s.list_ka_varv(arende_ids=[a["id"]])
    return v


@pytest.mark.anyio
@pytest.mark.parametrize("skugga", [False, True])
async def test_dirigenten_sparar_bedomningen_nar_agenten_tar_arendet(skugga):
    """Sorteringen ger ärendet till den kodande agenten: varvet bär bedömningen från början."""
    s = MemoryStorage()
    v = await _kor_en_runda(s, skugga=skugga)
    assert v["skugga"] is skugga and v["lage"] == "underlag"
    assert v["bedomning"]["spar"] == ["rattning"] and v["bedomning"]["manniska"] is False
    assert v["bedomning"]["skal"] is None and v["bedomning"]["delas_av"] == 1
    with pytest.raises(BedomningenArLast):
        await s.andra_ka_varv(v["id"], falt={"bedomning": None})


# -- Migrationen --------------------------------------------------------------------------


def _migration() -> str:
    mappen = Path(__file__).resolve().parents[3] / "db" / "migrations"
    [fil] = list(mappen.glob("*_224_ka_varv_bedomning_last.sql"))
    return fil.read_text(encoding="utf-8")


def test_migration_224_lagger_laset_i_databasen_additivt_och_idempotent():
    sql = _migration()
    lagt = sql.lower()
    assert "create or replace function public.ka_varv_bedomning_last()" in lagt
    assert "returns trigger" in lagt
    assert "before update of bedomning on public.ka_varv" in lagt
    assert "old.bedomning is not null" in lagt
    assert "constraint = 'ka_varv_bedomning_last'" in lagt
    namn = re.findall(r"create trigger (\w+)", lagt)
    assert namn == ["ka_varv_bedomning_last"]
    assert lagt.find("drop trigger if exists ka_varv_bedomning_last on public.ka_varv;") < lagt.find("create trigger")
    for farligt in ("create table", "drop column", "drop table", "delete from", "truncate"):
        assert farligt not in lagt, farligt
    # Numret är ledigt: ingen annan migration bär 224.
    mappen = Path(__file__).resolve().parents[3] / "db" / "migrations"
    assert len(list(mappen.glob("*_224_ka_varv_bedomning_last.sql"))) == 1
