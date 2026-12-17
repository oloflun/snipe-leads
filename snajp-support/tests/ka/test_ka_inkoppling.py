"""Inkopplingen, taken och säkringen (planen 2026-12-13, uppgift 1.9).

Dirigenten startas i backendens uppstart bara bakom brytaren, med en poll över noll och
alla riktiga motparter. Den tar inga nya ärenden när säkringen gått (tre varv i rad som
slutat i `kodningen_foll` eller `tidsgransen`) eller månadens kostnad nått taket, och
aviserar en gång. Med pausen på (sparad i databasen, läst varje runda) tar den inga nya
ärenden och startar inga nya körningar, men läser färdigt dem som pågår. En körning som
dog utan `resultat.json` räknas med körningens hela tak.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.config import Settings
from app.ka import dirigent as d
from app.ka.motparter import Kodning
from app.storage.memory import MemoryStorage
from tests.ka.test_dirigent import FALT, NU, Prov

ROT = Path(__file__).resolve().parents[3]

#: Inställningarna i en påslagen miljö, med standardtaken.
TAK = SimpleNamespace(ka_pa=True, ka_tak_ore_korning=15000, ka_tak_ore_manad=150000, ka_sakring_fel_i_rad=3)


@pytest.fixture
def anyio_backend():
    return "asyncio"


class Sparrprov(Prov):
    def __init__(self):
        super().__init__()
        self.sparrar: list[str] = []

    async def avisera_sparr(self, kod):
        self.sparrar.append(kod)

    async def kor(self, nu=NU, settings=TAK):
        return await d.kor(self.s, self.m, settings=settings, nu=nu, avisera=self.avisera, grind=d.las_grind(),
                           modell=_modell, avisera_sparr=self.avisera_sparr)


async def _modell(meddelanden):
    from tests.ka.test_dirigent import modell

    return await modell(meddelanden)


async def _slutat_varv(p: Prov, *, lage="eskalerad", eskalering="kodningen_foll", kostnad=0, tid=NU) -> dict:
    """Ett ärende vars första varv slutat i läget, med tiden satt som om det hänt `tid`. Varje
    ärende hos en egen kund, så att kundens tak för dygnet aldrig är det som stoppar."""
    kund = f"00000000-0000-4000-8000-{len(p.s._ka_varv()) + 1:012d}"
    a = await p.s.skapa_plattformsarende({**FALT, "kund_workspace_id": kund})
    v = await p.s.skapa_ka_varv(a["id"], varv=1)
    await p.s.andra_ka_varv(v["id"], falt={"lage": lage, "eskalering": eskalering, "kostnad_ore": kostnad})
    rad = p.s._ka_varv()[v["id"]]
    rad["created_at"] = rad["updated_at"] = tid.isoformat()
    return a


# -- Inställningarna och starten ------------------------------------------------------------


def test_standardvardena():
    s = Settings()
    assert (s.ka_poll_sekunder, s.ka_tak_ore_korning, s.ka_tak_ore_manad, s.ka_sakring_fel_i_rad) == (0, 15000, 150000, 3)


ALLA = dict(
    ka_pa=True, ka_poll_sekunder=60, ka_korar_repo="exempel/korare", ka_korar_nyckel="k",
    ka_github_repo="exempel/snajp", ka_railway_projekt="p", ka_railway_nyckel="r",
    ka_appens_ursprung="https://app.snajp.example", ka_tak_ore_korning=15000,
)


@pytest.mark.anyio
async def test_med_standardvardena_startas_inget_jobb():
    from app.jobs.ka_dirigent import starta_ka_dirigent

    state = SimpleNamespace(storage=MemoryStorage())
    assert starta_ka_dirigent(state, Settings()) is None
    # Varje grind för sig: brytaren, pollen och motparterna.
    assert starta_ka_dirigent(state, SimpleNamespace(**{**ALLA, "ka_pa": False})) is None
    assert starta_ka_dirigent(state, SimpleNamespace(**{**ALLA, "ka_poll_sekunder": 0})) is None
    assert starta_ka_dirigent(state, SimpleNamespace(**{**ALLA, "ka_railway_nyckel": ""})) is None
    assert not hasattr(state, "ka_motparter")


@pytest.mark.anyio
async def test_med_brytaren_pollen_och_motparterna_startas_jobbet():
    from app.jobs.ka_dirigent import starta_ka_dirigent

    state = SimpleNamespace(storage=MemoryStorage())
    uppgift = starta_ka_dirigent(state, SimpleNamespace(**ALLA))
    try:
        assert isinstance(uppgift, asyncio.Task) and state.ka_motparter is not None
        # Körningens tak i uppdraget följer inställningen, så att agentens eget tak och
        # dirigentens räkning aldrig skiljer sig åt uppåt.
        korare = state.ka_motparter.claude
        assert korare.tak_kostnad_usd * korare.ore_per_usd <= 15000
        await asyncio.sleep(0)  # jobbet hinner börja, så att avbrottet inte lämnar en ostartad coroutine
    finally:
        uppgift.cancel()
        await asyncio.gather(uppgift, return_exceptions=True)


def test_uppstarten_startar_jobbet_bara_genom_grinden():
    main = (ROT / "snajp-support" / "app" / "main.py").read_text(encoding="utf-8")
    assert "starta_ka_dirigent(app.state, settings)" in main
    assert "ka_task" in main.split("uppgifter = [", 1)[1].split("]", 1)[0], "jobbet ska vänta in nedstängningen"


@pytest.mark.anyio
async def test_jobbet_kor_en_runda_med_tillstandets_motparter(monkeypatch):
    from app.jobs import ka_dirigent as jobb

    rundor: list[object] = []

    async def kor(storage, motparter, **kw):
        rundor.append(motparter)
        raise asyncio.CancelledError

    monkeypatch.setattr(jobb.dirigent, "kor", kor)
    state = SimpleNamespace(storage=MemoryStorage(), ka_motparter="motparterna")
    with pytest.raises(asyncio.CancelledError):
        await jobb.run_ka_dirigent(state)
    assert rundor == ["motparterna"]


# -- Säkringen och månadstaket --------------------------------------------------------------


@pytest.mark.anyio
@pytest.mark.parametrize("skal", ["kodningen_foll", "tidsgransen"])
async def test_tre_fallna_varv_i_rad_stoppar_nya_arenden_och_aviserar_en_gang(skal):
    p = Sparrprov()
    for i in range(3):
        await _slutat_varv(p, eskalering=skal, tid=NU - timedelta(hours=3 - i))
    nytt = await p.s.skapa_plattformsarende(FALT)
    await p.kor()
    await p.kor()
    assert await p.varv(nytt["id"]) == []
    assert p.sparrar == ["sakringen"]
    assert (await p.s.hamta_ka_installningar())["sparr"] == "sakringen"


@pytest.mark.anyio
async def test_ett_lyckat_varv_bryter_raden():
    p = Sparrprov()
    await _slutat_varv(p, tid=NU - timedelta(hours=4))
    await _slutat_varv(p, tid=NU - timedelta(hours=3))
    await _slutat_varv(p, lage="lost", eskalering=None, tid=NU - timedelta(hours=2))
    await _slutat_varv(p, tid=NU - timedelta(hours=1))
    nytt = await p.s.skapa_plattformsarende(FALT)
    await p.kor()
    assert [v["lage"] for v in await p.varv(nytt["id"])] == ["underlag"]
    assert p.sparrar == []


@pytest.mark.anyio
async def test_ateruppta_nollstaller_sakringen():
    p = Sparrprov()
    for i in range(3):
        await _slutat_varv(p, tid=NU - timedelta(hours=3 - i))
    await p.s.andra_ka_installningar(falt={"pausad": False, "aterupptagen_at": NU - timedelta(minutes=5)})
    nytt = await p.s.skapa_plattformsarende(FALT)
    await p.kor()
    assert [v["lage"] for v in await p.varv(nytt["id"])] == ["underlag"]
    assert p.sparrar == []


@pytest.mark.anyio
async def test_manadens_kostnad_over_taket_stoppar_nya_arenden_och_aviserar_en_gang():
    p = Sparrprov()
    await _slutat_varv(p, lage="lost", eskalering=None, kostnad=90000, tid=NU - timedelta(days=2))
    await _slutat_varv(p, lage="nytt_varv", eskalering=None, kostnad=70000, tid=NU - timedelta(days=1))
    # Förra månadens kostnad räknas inte.
    await _slutat_varv(p, lage="lost", eskalering=None, kostnad=900000, tid=NU - timedelta(days=40))
    assert d.manadens_kostnad(await p.s.list_ka_varv_sedan(sedan=NU - timedelta(days=60)), nu=NU) == 160000
    nytt = await p.s.skapa_plattformsarende(FALT)
    await p.kor()
    await p.kor()
    assert await p.varv(nytt["id"]) == []
    assert p.sparrar == ["manadstaket"]


@pytest.mark.anyio
async def test_ett_varv_fran_forra_manaden_som_far_sin_kostnad_efter_skiftet_raknas():
    """Varvet skapades sista dagen i förra månaden och fick sin kostnad efter månadsskiftet.
    Taket får aldrig räkna för lågt: varv som skapats eller ändrats i månaden räknas."""
    p = Sparrprov()
    a = await _slutat_varv(p, lage="lost", eskalering=None, kostnad=160000, tid=NU)
    rad = next(v for v in p.s._ka_varv().values() if v["arende_id"] == a["id"])
    rad["created_at"] = (d.manadens_start(NU) - timedelta(hours=2)).isoformat()
    rad["updated_at"] = (d.manadens_start(NU) + timedelta(days=1)).isoformat()
    assert d.manadens_kostnad(await p.s.list_ka_varv_sedan(sedan=d.manadens_start(NU)), nu=NU) == 160000
    nytt = await p.s.skapa_plattformsarende(FALT)
    await p.kor()
    assert await p.varv(nytt["id"]) == []
    assert p.sparrar == ["manadstaket"]


def test_manadens_kostnad_raknar_varv_skapade_eller_andrade_i_manaden():
    start = d.manadens_start(NU)
    fore, efter = (start - timedelta(hours=1)).isoformat(), (start + timedelta(hours=1)).isoformat()
    varv = [
        {"kostnad_ore": 1, "created_at": efter, "updated_at": efter},
        {"kostnad_ore": 10, "created_at": fore, "updated_at": efter},
        {"kostnad_ore": 100, "created_at": fore, "updated_at": fore},  # helt i förra månaden
        {"kostnad_ore": 1000},  # utan tider: hellre för högt än för lågt
    ]
    assert d.manadens_kostnad(varv, nu=NU) == 1011


@pytest.mark.anyio
async def test_under_taket_tas_arendet():
    p = Sparrprov()
    await _slutat_varv(p, lage="lost", eskalering=None, kostnad=149999, tid=NU - timedelta(days=1))
    nytt = await p.s.skapa_plattformsarende(FALT)
    await p.kor()
    assert [v["lage"] for v in await p.varv(nytt["id"])] == ["underlag"]
    assert p.sparrar == []


@pytest.mark.anyio
async def test_kan_varven_for_taken_inte_lasas_tas_inga_nya_arenden():
    p = Sparrprov()
    nytt = await p.s.skapa_plattformsarende(FALT)

    async def fel(**_):
        raise ConnectionError("databasen svarar inte")

    p.s.list_ka_varv_sedan = fel
    await p.kor()
    # Taken kan inte prövas: inget nytt ärende tas, ingen spärr skrivs och ingen avisering går.
    assert await p.varv(nytt["id"]) == []
    assert p.sparrar == [] and (await p.s.hamta_ka_installningar())["sparr"] is None


@pytest.mark.anyio
async def test_sparren_slapper_nar_den_inte_galler_langre():
    p = Sparrprov()
    await _slutat_varv(p, lage="lost", eskalering=None, kostnad=200000, tid=NU - timedelta(days=1))
    await p.kor()
    assert (await p.s.hamta_ka_installningar())["sparr"] == "manadstaket"
    # Nästa månad: taket gäller inte, spärren tas bort och nya ärenden tas igen.
    nasta = NU + timedelta(days=30)
    nytt = await p.s.skapa_plattformsarende(FALT)
    await p.kor(nu=nasta)
    assert (await p.s.hamta_ka_installningar())["sparr"] is None
    assert [v["lage"] for v in await p.varv(nytt["id"])] == ["underlag"]
    assert p.sparrar == ["manadstaket"]


# -- Körningens hela tak när den dog -----------------------------------------------------------


@pytest.mark.anyio
async def test_en_korning_som_dog_utan_resultat_raknas_med_hela_taket():
    p = Sparrprov()
    a = await p.s.skapa_plattformsarende(FALT)
    await p.kor()
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    p.m.claude.kodningar[v["kodkorning"]] = Kodning("fel")  # maskinen dog, inget resultat.json
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["forsok"], v["kostnad_ore"]) == ("kodar", 1, 15000)
    p.m.claude.kodningar[v["kodkorning"]] = Kodning("fel")
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["kostnad_ore"]) == ("eskalerad", 30000)


@pytest.mark.anyio
async def test_en_korning_med_resultat_raknas_med_sin_egen_kostnad():
    p = Sparrprov()
    a = await p.s.skapa_plattformsarende(FALT)
    await p.kor()
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    p.m.claude.kodningar[v["kodkorning"]] = Kodning("fel", kostnad_ore=2200, kod="avbojde")
    await p.kor()
    assert (await p.varv(a["id"]))[-1]["kostnad_ore"] == 2200


@pytest.mark.anyio
async def test_en_kodning_som_aldrig_svarar_raknas_med_hela_taket_vid_tidsgransen():
    p = Sparrprov()
    a = await p.s.skapa_plattformsarende(FALT)
    await p.kor()
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    sen = datetime.fromisoformat(v["updated_at"]) + timedelta(minutes=91)
    await p.kor(nu=sen)
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["eskalering"], v["kostnad_ore"]) == ("eskalerad", "tidsgransen", 15000)


# -- Pausen ---------------------------------------------------------------------------------


@pytest.mark.anyio
async def test_med_pausen_pa_tas_inga_nya_arenden_och_inga_nya_korningar_startas():
    p = Sparrprov()
    a = await p.s.skapa_plattformsarende(FALT)
    await p.kor()  # tas före pausen: varvet står i underlag
    await p.s.andra_ka_installningar(falt={"pausad": True, "pausad_av": "admin:x", "pausad_at": NU})
    nytt = await p.s.skapa_plattformsarende(FALT)
    await p.kor()
    await p.kor()
    assert await p.varv(nytt["id"]) == []
    assert [v["lage"] for v in await p.varv(a["id"])] == ["underlag"]
    assert not [n for n, _ in p.m.claude.anrop if n in ("starta_kodning", "starta_granskning")]


@pytest.mark.anyio
async def test_med_pausen_pa_lases_en_pagaende_korning_fardigt_men_granskningen_startas_inte():
    p = Sparrprov()
    a = await p.s.skapa_plattformsarende(FALT)
    await p.kor()
    await p.kor()  # kodningen startad
    await p.s.andra_ka_installningar(falt={"pausad": True, "pausad_at": NU})
    v = (await p.varv(a["id"]))[-1]
    p.koda_klart(a["nummer"], v)
    await p.kor()  # kodningen läses färdigt, grinden prövar
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "granskas" and v["granskorning"]
    assert not [n for n, _ in p.m.claude.anrop if n == "starta_granskning"]
    # Pausen håller varvet: tidsgränsen eskalerar det inte medan pausen gäller.
    sen = datetime.fromisoformat(v["updated_at"]) + timedelta(hours=5)
    await p.kor(nu=sen)
    assert (await p.varv(a["id"]))[-1]["lage"] == "granskas"
    # Efter återupptagandet startas granskningen med samma id, och tidsgränsen räknas från då.
    await p.s.andra_ka_installningar(falt={"pausad": False, "aterupptagen_at": sen})
    await p.kor(nu=sen + timedelta(minutes=1))
    startade = [k for n, k in p.m.claude.anrop if n == "starta_granskning"]
    assert [k["korning"] for k in startade] == [v["granskorning"]]
    assert (await p.varv(a["id"]))[-1]["lage"] == "granskas"


async def _kodning_startad(p: Prov) -> tuple[dict, dict, datetime]:
    """Ett ärende vars kodning startats före pausen: ärendet, varvet och när varvet hamnade i kodar."""
    a = await p.s.skapa_plattformsarende(FALT)
    await p.kor()
    await p.kor()  # kodningen startad
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "kodar" and [k["korning"] for n, k in p.m.claude.anrop if n == "starta_kodning"]
    return a, v, datetime.fromisoformat(v["updated_at"])


@pytest.mark.anyio
async def test_en_kodning_som_startat_fore_pausen_eskaleras_av_tidsgransen_under_pausen():
    """Review Focus 1: en körning som faktiskt startat står aldrig kvar längre än lägets
    tidsgräns, inte heller medan pausen gäller."""
    p = Sparrprov()
    a, v, start = await _kodning_startad(p)
    await p.s.andra_ka_installningar(falt={"pausad": True, "pausad_at": start + timedelta(minutes=5)})
    await p.kor(nu=start + timedelta(minutes=91))
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["eskalering"], v["kostnad_ore"]) == ("eskalerad", "tidsgransen", 15000)


@pytest.mark.anyio
async def test_en_granskning_som_startat_fore_pausen_eskaleras_av_tidsgransen_under_pausen():
    p = Sparrprov()
    a, v, _ = await _kodning_startad(p)
    p.koda_klart(a["nummer"], v)
    await p.kor()  # ändringen klar -> grind
    await p.kor()  # grinden godkänner -> granskas, granskningen startas
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "granskas" and [n for n, _ in p.m.claude.anrop if n == "starta_granskning"]
    start = datetime.fromisoformat(v["updated_at"])
    await p.s.andra_ka_installningar(falt={"pausad": True, "pausad_at": start + timedelta(minutes=1)})
    await p.kor(nu=start + timedelta(minutes=61))
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["eskalering"]) == ("eskalerad", "tidsgransen")


@pytest.mark.anyio
async def test_ateruppta_ger_inte_en_korning_som_startat_fore_pausen_mer_tid():
    p = Sparrprov()
    a, v, start = await _kodning_startad(p)
    await p.s.andra_ka_installningar(falt={"pausad": True, "pausad_at": start + timedelta(minutes=10)})
    await p.kor(nu=start + timedelta(minutes=30))
    assert (await p.varv(a["id"]))[-1]["lage"] == "kodar"  # inom gränsen: står kvar
    await p.s.andra_ka_installningar(falt={"pausad": False, "aterupptagen_at": start + timedelta(minutes=60)})
    await p.kor(nu=start + timedelta(minutes=91))
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["eskalering"]) == ("eskalerad", "tidsgransen")


@pytest.mark.anyio
async def test_en_ny_kodning_vars_start_pausen_hoppade_over_halls():
    p = Sparrprov()
    a, v, start = await _kodning_startad(p)
    await p.s.andra_ka_installningar(falt={"pausad": True, "pausad_at": start + timedelta(minutes=1)})
    forsta = v["kodkorning"]
    p.m.claude.kodningar[forsta] = Kodning("fel")  # dog utan kod: ett nytt försök, men pausen startar det inte
    await p.kor(nu=start + timedelta(minutes=2))
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "kodar" and v["kodkorning"] != forsta
    # Lagringen stämplar med klockan; varvet ändrades i rundan ovan, efter pausen.
    andra = start + timedelta(minutes=2)
    p.s._ka_varv()[v["id"]]["updated_at"] = andra.isoformat()
    await p.kor(nu=andra + timedelta(hours=5))
    assert (await p.varv(a["id"]))[-1]["lage"] == "kodar"
    assert [k["korning"] for n, k in p.m.claude.anrop if n == "starta_kodning"] == [forsta]
    # Efter återupptagandet startas den med samma id, och gränsen räknas därifrån.
    ater = andra + timedelta(hours=5)
    await p.s.andra_ka_installningar(falt={"pausad": False, "aterupptagen_at": ater})
    await p.kor(nu=ater + timedelta(minutes=1))
    assert [k["korning"] for n, k in p.m.claude.anrop if n == "starta_kodning"] == [forsta, v["kodkorning"]]
    assert (await p.varv(a["id"]))[-1]["lage"] == "kodar"


@pytest.mark.anyio
async def test_ett_varv_i_underlag_halls_av_pausen_forbi_tidsgransen():
    p = Sparrprov()
    a = await p.s.skapa_plattformsarende(FALT)
    await p.kor()  # tas före pausen: varvet står i underlag
    v = (await p.varv(a["id"]))[-1]
    tagen = datetime.fromisoformat(v["updated_at"])
    # Pausen slås på efter att varvet hamnat i underlag: underlaget skrivs aldrig under pausen,
    # så varvet hålls även när det stämplades före pausen.
    await p.s.andra_ka_installningar(falt={"pausad": True, "pausad_at": tagen + timedelta(minutes=1)})
    await p.kor(nu=tagen + timedelta(hours=5))
    assert [x["lage"] for x in await p.varv(a["id"])] == ["underlag"]


@pytest.mark.anyio
async def test_pausen_lases_varje_runda():
    p = Sparrprov()
    await p.s.andra_ka_installningar(falt={"pausad": True, "pausad_at": NU})
    a = await p.s.skapa_plattformsarende(FALT)
    await p.kor()
    assert await p.varv(a["id"]) == []
    await p.s.andra_ka_installningar(falt={"pausad": False, "aterupptagen_at": NU})
    await p.kor()
    assert [v["lage"] for v in await p.varv(a["id"])] == ["underlag"]


@pytest.mark.anyio
async def test_kan_pausen_inte_lasas_gors_ingenting():
    p = Sparrprov()
    a = await p.s.skapa_plattformsarende(FALT)

    async def fel():
        raise ConnectionError("databasen svarar inte")

    p.s.hamta_ka_installningar = fel
    assert await p.kor() == []
    assert await p.varv(a["id"]) == []


# -- Lagringen och migrationen ----------------------------------------------------------------


@pytest.mark.anyio
async def test_installningarna_har_standardvarden_och_skrivs():
    s = MemoryStorage()
    forst = await s.hamta_ka_installningar()
    assert (forst["pausad"], forst["sparr"], forst["aterupptagen_at"]) == (False, None, None)
    await s.andra_ka_installningar(falt={"pausad": True, "pausad_av": "admin:a", "pausad_at": NU})
    sedan = await s.hamta_ka_installningar()
    assert (sedan["pausad"], sedan["pausad_av"]) == (True, "admin:a")
    with pytest.raises(ValueError):
        await s.andra_ka_installningar(falt={"okant": 1})
    with pytest.raises(ValueError):
        await s.andra_ka_installningar(falt={"sparr": "annat"})


@pytest.mark.anyio
async def test_varv_sedan_tar_alla_arendens_varv():
    p = Prov()
    gammal = await _slutat_varv(p, tid=NU - timedelta(days=50))
    ny = await _slutat_varv(p, tid=NU - timedelta(days=1))
    ider = {v["arende_id"] for v in await p.s.list_ka_varv_sedan(sedan=NU - timedelta(days=30))}
    assert ny["id"] in ider and gammal["id"] not in ider


def test_migration_212_ar_additiv_och_postgres_laser_installningarna():
    sql = next((ROT / "db" / "migrations").glob("*_212_ka_installningar.sql")).read_text(encoding="utf-8").lower()
    assert "create table if not exists public.ka_installningar" in sql
    assert "enable row level security" in sql and "drop table" not in sql
    for kolumn in ("pausad", "pausad_av", "pausad_at", "aterupptagen_at", "sparr", "sparr_at"):
        assert kolumn in sql
    pg = (ROT / "snajp-support" / "app" / "storage" / "postgres.py").read_text(encoding="utf-8")
    assert "ka_installningar" in pg and "async def list_ka_varv_sedan" in pg


# -- Adminens väg --------------------------------------------------------------------------------


@pytest.mark.anyio
async def test_admin_pausar_och_aterupptar_och_ser_laget_efter_omladdning():
    from tests.api.test_plattformsarenden import MASTER, _klient

    from app.main import app

    async with app.router.lifespan_context(app):
        async with _klient() as c:
            forst = (await c.get("/api/admin/ka/lage", headers=MASTER)).json()
            assert forst["pausad"] is False and forst["tak_ore_manad"] == 150000
            assert (await c.post("/api/admin/ka/paus", headers=MASTER, json={"pausad": True})).json()["pausad"] is True
            # Omladdningen: läget läses ur databasen.
            lage = (await c.get("/api/admin/ka/lage", headers=MASTER)).json()
            assert lage["pausad"] is True and lage["pausad_at"]
            assert (await app.state.storage.hamta_ka_installningar())["pausad"] is True
            ater = (await c.post("/api/admin/ka/paus", headers=MASTER, json={"pausad": False})).json()
            assert ater["pausad"] is False and ater["aterupptagen_at"]
            assert (await c.post("/api/admin/ka/paus", headers=MASTER, json={"pausad": "kanske"})).status_code == 422
            assert (await c.post("/api/admin/ka/paus", headers=MASTER, json={"pausad": True, "x": 1})).status_code == 422


@pytest.mark.anyio
async def test_ateruppta_tar_bort_sakringens_sparr_direkt_men_inte_manadstaket():
    from tests.api.test_plattformsarenden import MASTER, _klient

    from app.main import app

    async with app.router.lifespan_context(app):
        async with _klient() as c:
            s = app.state.storage
            await s.andra_ka_installningar(falt={"sparr": "sakringen", "sparr_at": NU})
            assert (await c.post("/api/admin/ka/paus", headers=MASTER, json={"pausad": False})).json()["sparr"] is None
            await s.andra_ka_installningar(falt={"sparr": "manadstaket", "sparr_at": NU})
            ater = (await c.post("/api/admin/ka/paus", headers=MASTER, json={"pausad": False})).json()
            assert ater["sparr"] == "manadstaket"


@pytest.mark.anyio
async def test_ett_nytt_tryck_pa_pausa_flyttar_inte_pausens_borjan():
    from tests.api.test_plattformsarenden import MASTER, _klient

    from app.main import app

    async with app.router.lifespan_context(app):
        async with _klient() as c:
            forsta = (await c.post("/api/admin/ka/paus", headers=MASTER, json={"pausad": True})).json()["pausad_at"]
            await app.state.storage.andra_ka_installningar(falt={"pausad_at": NU})
            andra = (await c.post("/api/admin/ka/paus", headers=MASTER, json={"pausad": True})).json()
            assert forsta and andra["pausad"] is True
            assert (await app.state.storage.hamta_ka_installningar())["pausad_at"] == NU


@pytest.mark.anyio
async def test_ateruppta_utan_paus_avslutar_ingen_paus():
    """Agenten stod på säkringen, inte på pausen: en tidigare paus början får inte stå kvar,
    annars räknas en körning som startat efter den som hållen och får ny tid."""
    from tests.api.test_plattformsarenden import MASTER, _klient

    from app.main import app

    async with app.router.lifespan_context(app):
        async with _klient() as c:
            s = app.state.storage
            await c.post("/api/admin/ka/paus", headers=MASTER, json={"pausad": True})
            ater = (await c.post("/api/admin/ka/paus", headers=MASTER, json={"pausad": False})).json()
            # En riktig paus som tar slut behåller sin början: varven den höll räknar därifrån.
            assert ater["pausad"] is False and (await s.hamta_ka_installningar())["pausad_at"] is not None
            await s.andra_ka_installningar(falt={"sparr": "sakringen", "sparr_at": NU})
            igen = (await c.post("/api/admin/ka/paus", headers=MASTER, json={"pausad": False})).json()
            assert igen["sparr"] is None and igen["aterupptagen_at"]
            assert (await s.hamta_ka_installningar())["pausad_at"] is None


@pytest.mark.anyio
async def test_pausen_kraver_master_nyckeln():
    from tests.api.test_plattformsarenden import _klient

    from app.main import app

    async with app.router.lifespan_context(app):
        async with _klient() as c:
            assert (await c.get("/api/admin/ka/lage")).status_code in (401, 403)
            assert (await c.post("/api/admin/ka/paus", json={"pausad": True})).status_code in (401, 403)


def test_agentens_adminvagar_ar_bara_lage_och_paus_och_kraver_master_nyckeln():
    """Vägarna ligger utanför /api/admin/plattformsarenden, som INV-HJALP-002 räknar upp. En ny
    väg under /api/admin/ka ska därför läggas till här med flit, så att den inte tillkommer
    obemärkt."""
    from fastapi.routing import APIRoute

    from app.api.deps import require_master_key
    from app.main import app

    def beroenden(dependant) -> list:
        ut = []
        for dep in dependant.dependencies:
            ut.append(dep.call)
            ut.extend(beroenden(dep))
        return ut

    alla = []
    for r in app.routes:
        if isinstance(r, APIRoute):
            alla.append(r)
        elif hasattr(r, "effective_route_contexts"):
            alla.extend(c for c in r.effective_route_contexts() if hasattr(c, "dependant"))
    vagar = [r for r in alla if r.path.startswith("/api/admin/ka")]
    assert sorted((r.path, tuple(sorted(r.methods))) for r in vagar) == [
        ("/api/admin/ka/lage", ("GET",)),
        # Människans väg (uppgift 6.4): skillen sessionsgenomgang lämnar sessionens sammanfattning.
        ("/api/admin/ka/manniskans-vag", ("POST",)),
        ("/api/admin/ka/paus", ("POST",)),
    ]
    assert all(require_master_key in beroenden(r.dependant) for r in vagar)


def test_adminens_spar_bar_varje_korings_kostnad_och_forsok():
    from app.api.plattformsarenden import kavy_admin

    rad = kavy_admin([{"varv": 1, "lage": "kodar", "kostnad_ore": 15000, "forsok": 1}])[0]
    assert (rad["kostnad_ore"], rad["forsok"]) == (15000, 1)
