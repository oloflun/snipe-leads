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
    with caplog.at_level(logging.WARNING, logger="snajp-support.config"):
        assert getattr(Settings(_env_file=None), falt) == forval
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
