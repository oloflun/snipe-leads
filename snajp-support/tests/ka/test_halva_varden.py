"""Ett halvt värde i miljön ger en avstängd funktion, aldrig en tjänst som inte startar.

Brytarna läses som i webben: bara `1` och `true` är på, allt annat av. Heltalen som hör
till den kodande agenten, granskaren och de proaktiva kontrollerna läser ett tomt eller
otolkbart värde som förvalet och skriver en varning med variabelns namn, aldrig värdet.
"""

from __future__ import annotations

import logging

import pytest

from app.config import Settings

BRYTARE = ("KA_PA", "KA_MANNISKANS_VAG_PA")

HELTAL = {
    "KA_POLL_SEKUNDER": ("ka_poll_sekunder", 0),
    "KA_TAK_ORE_KORNING": ("ka_tak_ore_korning", 15000),
    "KA_TAK_ORE_MANAD": ("ka_tak_ore_manad", 150000),
    "KA_SAKRING_FEL_I_RAD": ("ka_sakring_fel_i_rad", 3),
    "GRANSKARE_PER_RUNDA": ("granskare_per_runda", 3),
    "PROAKTIVA_SEKUNDER": ("proaktiva_sekunder", 3600),
}


@pytest.mark.parametrize("namn", BRYTARE)
@pytest.mark.parametrize("varde", ["", "ja", "på", "yes", "on", " "])
def test_en_halv_brytare_ar_av(monkeypatch, namn, varde):
    monkeypatch.setenv(namn, varde)
    assert getattr(Settings(_env_file=None), namn.lower()) is False


@pytest.mark.parametrize("namn", BRYTARE)
@pytest.mark.parametrize("varde", ["1", "true", "TRUE", " True "])
def test_bara_ett_och_true_slar_pa_brytaren(monkeypatch, namn, varde):
    monkeypatch.setenv(namn, varde)
    assert getattr(Settings(_env_file=None), namn.lower()) is True


@pytest.mark.parametrize("namn", sorted(HELTAL))
@pytest.mark.parametrize("varde", ["", " ", "15 000", "tre", "1.5"])
def test_ett_otolkbart_heltal_ger_forvalet_och_en_varning_utan_vardet(monkeypatch, caplog, namn, varde):
    falt, forval = HELTAL[namn]
    monkeypatch.setenv(namn, varde)
    # Månadstaket: ett värde som står där men inte går att läsa blir 0 (inga nya ärenden),
    # aldrig ett högre tak än den som skrev värdet menade. Ett tomt värde är förvalet.
    vantat = 0 if namn == "KA_TAK_ORE_MANAD" and varde.strip() else forval
    with caplog.at_level(logging.WARNING, logger="snajp-support.config"):
        assert getattr(Settings(_env_file=None), falt) == vantat
    rader = [r.getMessage() for r in caplog.records if r.name == "snajp-support.config"]
    assert rader and all(namn in rad for rad in rader)
    if varde.strip():
        assert not any(varde.strip() in rad for rad in rader), "värdet får aldrig stå i loggen"


@pytest.mark.parametrize("namn", sorted(HELTAL))
def test_ett_riktigt_heltal_lases_som_det_star(monkeypatch, caplog, namn):
    falt, _ = HELTAL[namn]
    monkeypatch.setenv(namn, " 42 ")
    with caplog.at_level(logging.WARNING, logger="snajp-support.config"):
        assert getattr(Settings(_env_file=None), falt) == 42
    assert not [r for r in caplog.records if r.name == "snajp-support.config"]


def test_ett_heltal_som_skickas_i_koden_godtas_som_forut():
    assert Settings(_env_file=None, ka_poll_sekunder=60, granskare_per_runda=1).ka_poll_sekunder == 60


# -- Halva påslagningar lämnar en rad i loggen ------------------------------------------------

ALLA = dict(
    ka_pa=True, ka_poll_sekunder=60, ka_korar_repo="exempel/korare", ka_korar_nyckel="k",
    ka_github_repo="exempel/snajp", ka_railway_projekt="p", ka_railway_nyckel="r",
    ka_appens_ursprung="https://app.snajp.example", ka_tak_ore_korning=15000,
)


def _rader(caplog, logger: str) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == logger and r.levelno >= logging.WARNING]


@pytest.mark.parametrize("poll", [0, -5])
def test_ka_pa_utan_poll_startar_inget_och_sager_varfor(caplog, poll):
    from types import SimpleNamespace

    from app.jobs.ka_dirigent import starta_ka_dirigent

    with caplog.at_level(logging.WARNING, logger="snajp-support.ka-dirigent"):
        assert starta_ka_dirigent(SimpleNamespace(), SimpleNamespace(**{**ALLA, "ka_poll_sekunder": poll})) is None
    assert any("KA_POLL_SEKUNDER" in r for r in _rader(caplog, "snajp-support.ka-dirigent"))


@pytest.mark.parametrize("falt", ["ka_korar_repo", "ka_korar_nyckel", "ka_github_repo", "ka_railway_projekt",
                                  "ka_railway_nyckel", "ka_appens_ursprung"])
def test_en_saknad_motpart_namnges_i_loggen_utan_varden(caplog, falt):
    from types import SimpleNamespace

    from app.jobs.ka_dirigent import starta_ka_dirigent

    with caplog.at_level(logging.WARNING, logger="snajp-support.ka-dirigent"):
        assert starta_ka_dirigent(SimpleNamespace(), SimpleNamespace(**{**ALLA, falt: ""})) is None
    rader = _rader(caplog, "snajp-support.ka-dirigent")
    assert any(falt.upper() in r for r in rader), rader
    andra = [f for f in ("KA_KORAR_REPO", "KA_KORAR_NYCKEL", "KA_GITHUB_REPO", "KA_RAILWAY_PROJEKT",
                         "KA_RAILWAY_NYCKEL", "KA_APPENS_URSPRUNG") if f != falt.upper()]
    assert not any(f in r for r in rader for f in andra), "bara den saknade namnges"
    assert not any(v in r for r in rader for v in ("exempel/korare", "exempel/snajp", "app.snajp.example"))


def test_ka_av_ar_tyst(caplog):
    from types import SimpleNamespace

    from app.jobs.ka_dirigent import starta_ka_dirigent

    with caplog.at_level(logging.WARNING, logger="snajp-support.ka-dirigent"):
        assert starta_ka_dirigent(SimpleNamespace(), Settings(_env_file=None)) is None
    assert _rader(caplog, "snajp-support.ka-dirigent") == []


@pytest.mark.anyio
@pytest.mark.parametrize("fangst", [{}, {"granskare_url": "https://fangst.example"},
                                    {"granskare_url": "inte en adress", "granskare_nyckel": "n"}])
async def test_granskare_pa_utan_fangstens_adress_eller_nyckel_sags_i_uppstarten(caplog, fangst):
    import asyncio
    from types import SimpleNamespace

    from app.jobs.ka_dirigent import starta_ka_dirigent
    from app.storage.memory import MemoryStorage

    installning = SimpleNamespace(**{**ALLA, "granskare_pa": True, "granskare_url": "", "granskare_nyckel": "",
                                     **fangst})
    with caplog.at_level(logging.WARNING, logger="snajp-support.ka-dirigent"):
        uppgift = starta_ka_dirigent(SimpleNamespace(storage=MemoryStorage()), installning)
    try:
        assert uppgift is not None
        assert any("GRANSKARE_URL" in r and "GRANSKARE_NYCKEL" in r for r in _rader(caplog, "snajp-support.ka-dirigent"))
        await asyncio.sleep(0)
    finally:
        uppgift.cancel()
        await asyncio.gather(uppgift, return_exceptions=True)


@pytest.mark.anyio
async def test_granskare_pa_med_fangsten_ar_tyst(caplog):
    import asyncio
    from types import SimpleNamespace

    from app.jobs.ka_dirigent import starta_ka_dirigent
    from app.storage.memory import MemoryStorage

    installning = SimpleNamespace(**{**ALLA, "granskare_pa": True, "granskare_url": "https://fangst.example",
                                     "granskare_nyckel": "n"})
    with caplog.at_level(logging.WARNING, logger="snajp-support.ka-dirigent"):
        uppgift = starta_ka_dirigent(SimpleNamespace(storage=MemoryStorage()), installning)
    try:
        assert uppgift is not None and _rader(caplog, "snajp-support.ka-dirigent") == []
        await asyncio.sleep(0)
    finally:
        uppgift.cancel()
        await asyncio.gather(uppgift, return_exceptions=True)


@pytest.mark.parametrize("installning, namn", [
    ({"proaktiva_pa": True, "granskare_pa": False, "proaktiva_sekunder": 3600}, "GRANSKARE_PA"),
    ({"proaktiva_pa": True, "granskare_pa": True, "proaktiva_sekunder": 0}, "PROAKTIVA_SEKUNDER"),
])
def test_proaktiva_pa_utan_granskaren_eller_intervallet_sager_varfor(caplog, installning, namn):
    from types import SimpleNamespace

    from app.jobs.proaktiva import starta_proaktiva

    with caplog.at_level(logging.WARNING, logger="snajp-support.proaktiva"):
        assert starta_proaktiva(SimpleNamespace(), SimpleNamespace(**installning)) is None
    assert any(namn in r for r in _rader(caplog, "snajp-support.proaktiva"))


def test_proaktiva_av_ar_tyst(caplog):
    from types import SimpleNamespace

    from app.jobs.proaktiva import starta_proaktiva

    with caplog.at_level(logging.WARNING, logger="snajp-support.proaktiva"):
        assert starta_proaktiva(SimpleNamespace(), Settings(_env_file=None)) is None
    assert _rader(caplog, "snajp-support.proaktiva") == []


@pytest.fixture
def anyio_backend():
    return "asyncio"
