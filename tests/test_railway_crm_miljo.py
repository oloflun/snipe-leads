"""Spärrarna i scripts/railway_crm_miljo.py, utan nätanrop.

Skriptet bygger tomma Railway-miljöer för CRM-grenar. Det får aldrig röra de
riktiga miljöerna, och en egen miljö får aldrig lägga om Antons miljö `crm`:
granskningen 2026-11-29 visade att `--gren crm-sebbe --apply` med de andra
flaggorna glömda pekade om hans miljö till en annan gren.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import railway_crm_miljo as m  # noqa: E402


def test_standardanropet_ar_antons_miljo_och_slapps_igenom():
    assert (m.MILJO_ANTON, m.TJANST_ANTON, m.GREN_ANTON) == ("crm", "crm-web", "crm-arbete")
    assert m.sparr("crm", "crm-web", "crm-arbete") is None


def test_en_egen_miljo_med_tre_egna_namn_slapps_igenom():
    assert m.sparr("crm-sebbe", "crm-sebbe-web", "crm-sebbe") is None


@pytest.mark.parametrize(
    "miljo, tjanst, gren",
    [
        # Bara grenen bytt: det som lade om Antons miljö.
        ("crm", "crm-web", "crm-sebbe"),
        # Bara miljön eller bara tjänsten bytt.
        ("crm-sebbe", "crm-web", "crm-arbete"),
        ("crm", "crm-sebbe-web", "crm-arbete"),
        # Två av tre egna: ett av Antons namn hänger kvar.
        ("crm-sebbe", "crm-sebbe-web", "crm-arbete"),
        ("crm-sebbe", "crm-web", "crm-sebbe"),
        ("crm", "crm-sebbe-web", "crm-sebbe"),
    ],
)
def test_antons_tre_namn_far_bara_forekomma_tillsammans(miljo, tjanst, gren):
    skal = m.sparr(miljo, tjanst, gren)
    assert skal is not None and "hör ihop" in skal


@pytest.mark.parametrize("namn", sorted(m.SKYDDADE))
def test_skyddade_miljoer_och_grenar_gar_inte_att_valja(namn):
    assert m.sparr(namn, "crm-sebbe-web", "crm-sebbe") is not None
    assert m.sparr("crm-sebbe", "crm-sebbe-web", namn) is not None


def test_de_riktiga_miljoerna_ar_skyddade():
    assert {"main", "development"} <= m.SKYDDADE


def test_planen_visar_grenen_triggern_bar_och_ett_forestaende_byte():
    # Samma gren: ingenting ska ändras, och det står så.
    assert m.kallrad(True, "crm-sebbe", "crm-sebbe", gor=False) == "källa: kopplad till crm-sebbe"
    # Annan gren: torrkörningen säger att den skulle läggas om, och från vad.
    torr = m.kallrad(True, "crm-sebbe", "crm-k2", gor=False)
    assert "crm-sebbe" in torr and "skulle läggas om" in torr and "crm-k2" in torr
    skarp = m.kallrad(True, "crm-sebbe", "crm-k2", gor=True)
    assert "läggs om" in skarp and "skulle" not in skarp


def test_planen_for_en_ny_tjanst_och_en_kopplad_utan_trigger():
    assert m.kallrad(False, None, "crm-sebbe", gor=False) == "källa: (skulle kopplas) till crm-sebbe"
    assert m.kallrad(False, None, "crm-sebbe", gor=True) == "källa: kopplas till crm-sebbe"
    assert "skulle skapas" in m.kallrad(True, None, "crm-sebbe", gor=False)


def test_ett_upptaget_tjanstnamn_stoppar_innan_miljon_skapas(monkeypatch, capsys):
    """Tjänsten finns i en annan miljö och den egna miljön saknas: stopp, och ingen mutation."""
    projekt = {"sentinel": True}
    anrop = []
    monkeypatch.setattr(m, "state", lambda: projekt)
    monkeypatch.setattr(m, "envs_by_name", lambda p: {"crm": "e-crm", "crm-sebbe": "e-sebbe"})
    monkeypatch.setattr(m, "services_by_name", lambda p: {"crm-web": {"id": "s1"}, "crm-sebbe-web": {"id": "s2"}})
    monkeypatch.setattr(m, "gql", lambda *a, **k: anrop.append(a) or {})
    for flaggor in (["--apply"], []):
        monkeypatch.setattr(sys, "argv", ["x", "--miljo", "crm-k2", "--tjanst", "crm-sebbe-web", "--gren", "crm-k2", *flaggor])
        assert m.main() == 1
        assert "finns redan i projektet" in capsys.readouterr().out
    assert anrop == []
    # main() skriver över modulens namn; ställ tillbaka dem för testerna som följer.
    m.MILJO, m.TJANST, m.GREN = m.MILJO_ANTON, m.TJANST_ANTON, m.GREN_ANTON


def test_sparren_gar_fore_forsta_natanropet(monkeypatch, capsys):
    """--gren ensam (det som lade om Antons miljö) når aldrig Railway."""
    def forbjudet(*a, **k):
        raise AssertionError("nätanrop före spärren")

    monkeypatch.setattr(m, "state", forbjudet)
    monkeypatch.setattr(m, "gql", forbjudet)
    monkeypatch.setattr(sys, "argv", ["x", "--gren", "crm-sebbe", "--apply"])
    assert m.main() == 1
    assert "STOPP" in capsys.readouterr().out
    m.MILJO, m.TJANST, m.GREN = m.MILJO_ANTON, m.TJANST_ANTON, m.GREN_ANTON
