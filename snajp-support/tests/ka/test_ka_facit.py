"""Kedjans facit (`scripts/ka_facit.py`, planen 2026-12-13, uppgift 6.5).

Facit för veckans 28 ärenden och en rad per slags ärende i tabellen Första kontrollen: ett
maskat ärende in, rätt spår, rätt första kontroll och kontrollfråga, och rätt slags åtgärd ut.
Proven här visar att facit går igenom på dagens regler, att en ändrad regel som gör facit
sämre fäller det, och att raderna inte bär något som liknar kunddata.

Inget här anropar en modell, en databas eller nätet.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

from app.granskare import spar
from app.ka import underlag

ROT = Path(__file__).resolve().parents[3]
SKRIPT = ROT / "scripts" / "ka_facit.py"


@pytest.fixture(scope="module")
def facit():
    spec = importlib.util.spec_from_file_location("ka_facit", SKRIPT)
    assert spec and spec.loader
    modul = importlib.util.module_from_spec(spec)
    sys.modules["ka_facit"] = modul
    spec.loader.exec_module(modul)
    return modul


def _rad(facit, id_: str) -> dict:
    return next(r for r in facit.FACIT if r["id"] == id_)


# --- Facit går igenom, och täcker det planen kräver ----------------------------------------


def test_facit_gar_igenom_pa_dagens_regler(facit, capsys):
    assert facit.main([]) == 0
    ut = capsys.readouterr().out
    assert f"{len(facit.FACIT)} av {len(facit.FACIT)}" in ut


def test_veckans_28_arenden_finns_i_ordning(facit):
    veckans = [r["id"] for r in facit.FACIT if r["id"].startswith("V")]
    assert veckans == [f"V{n:02d}" for n in range(1, 29)]


def test_en_rad_per_slag_i_forsta_kontrollen(facit):
    slagen = [r["slag"] for r in facit.FACIT if r["id"].startswith("K")]
    assert sorted(slagen) == sorted(spar.FORSTA_KONTROLLEN)
    assert len(slagen) == len(set(slagen))


def test_facits_form_ar_hel(facit):
    assert facit.formfel(facit.FACIT) == []


def test_alla_spar_och_alla_atgarder_provas(facit):
    spar_i_facit = {s for r in facit.FACIT for s in r["vantat"]["spar"]}
    assert spar_i_facit == set(spar.SPAR)
    assert {r["vantat"]["atgard"] for r in facit.FACIT} == set(spar.ATGARDER)
    # Både med backendspåret av (förvalet) och på.
    assert {bool(r.get("backend_pa")) for r in facit.FACIT} == {False, True}


def test_en_ny_rad_i_forsta_kontrollen_utan_facit_faller(facit, monkeypatch):
    monkeypatch.setitem(spar.FORSTA_KONTROLLEN, "ny_rad", ("nagot",))
    assert any("ny_rad" in fel for fel in facit.formfel(facit.FACIT))
    assert facit.main([]) == 1


def test_en_struken_veckorad_faller(facit, monkeypatch):
    monkeypatch.setattr(facit, "FACIT", tuple(r for r in facit.FACIT if r["id"] != "V13"))
    assert facit.main([]) == 1


# --- En ändrad regel som gör facit sämre fäller -------------------------------------------


@pytest.mark.parametrize("andring", [
    # En fråga om miljön blir bara spåret svar och når aldrig en människa med miljöns skäl.
    lambda m: m.setattr(spar, "KANSLIGA_FRAGOR", frozenset()),
    # Behörighet räknas inte längre som säkerhet.
    lambda m: m.setitem(spar._KATEGORINS_SPAR, "behorighet", "rattning"),
    # Spåren som alltid går till en människa tappar miljön.
    lambda m: m.setattr(spar, "TILL_MANNISKA", ("sakerhet", "data", "beslut")),
    # Första kontrollen läser något annat först.
    lambda m: m.setitem(spar.FORSTA_KONTROLLEN, "gmail_nekar", ("inkorg_koppling", "inkorg")),
    # Ett lås som är på räknas som ett hinder i miljön.
    lambda m: m.setattr(spar, "_miljon_hindrar", lambda lage: bool(spar._ordbok(lage.get("las")))),
    # Ett fel som rör data får inte längre spåret data.
    lambda m: m.setitem(spar._RORS_SPAR, "data", "rattning"),
    # Backend når den kodande agenten fast brytaren är av, i sorteringen och i underlaget.
    # (Ändras bara sorteringen stoppar underlaget ärendet ändå, och facit står sig.)
    lambda m: (m.setattr(spar, "underlag_eskaleras_alltid", lambda backend_pa=False: underlag.ESKALERAS_ALLTID),
               m.setattr(underlag, "eskaleras_alltid", lambda backend_pa=False: underlag.ESKALERAS_ALLTID)),
], ids=["kansliga_fragor", "behorighet", "till_manniska", "forsta_kontrollen", "las_pa", "ror_data",
        "backend_utan_brytare"])
def test_en_regel_som_gor_facit_samre_faller(facit, monkeypatch, andring):
    andring(monkeypatch)
    assert facit.main([]) == 1


def test_kontrollfragan_som_hoppas_over_faller(facit, monkeypatch):
    original = spar.atgard

    def utan_fraga(s, delas_av=0, *, har_fragat=False):
        return original(s, delas_av, har_fragat=True)

    monkeypatch.setattr(spar, "atgard", utan_fraga)
    assert facit.main([]) == 1


def test_systemarendet_som_tappas_faller(facit, monkeypatch):
    original = spar.atgard
    monkeypatch.setattr(spar, "atgard", lambda s, delas_av=0, **k: original(s, 0, **k))
    assert facit.main([]) == 1


def test_utskriften_vid_fel_bar_bara_id_och_koder(facit, monkeypatch, capsys):
    monkeypatch.setattr(spar, "KANSLIGA_FRAGOR", frozenset())
    assert facit.main([]) == 1
    ut = capsys.readouterr().out
    assert "K02" in ut
    for rad in facit.FACIT:
        for falt in facit.TEXTFALT:
            text = facit.radens_text(rad, falt)
            if text:
                assert text not in ut


# --- Raderna bär inga kundord -------------------------------------------------------------


def test_varje_rad_klarar_sekretessen(facit):
    for rad in facit.FACIT:
        assert facit.sekretess(rad) == [], rad["id"]


@pytest.mark.parametrize("falt,text,kod", [
    ("hande", "Mejlet kom från ola@exempel.se och fastnade.", "underlaget"),
    ("hande", "Lena Holm sa att listan är tom.", "versalord"),
    ("gjorde", "Ringde 0701234567 och frågade.", "underlaget"),
    ("vantade", "Att ordern 4455 skulle gå.", "siffror"),
    ("hande", "Kunden skrev ”det funkar inte” i rutan.", "citat"),
    ("gjorde", "Öppnade " + "en mycket lång beskrivning " * 8, "langd"),
    ("kontrollfraga", "Såg du det hos Bergström?", "versalord"),
])
def test_sekretessen_faller_pa_kunddata(facit, falt, text, kod):
    rad = dict(_rad(facit, "V09"))
    if falt == "kontrollfraga":
        rad["rapport"] = {**rad["rapport"], "kontrollfraga": text}
    else:
        rad[falt] = text
    assert any(fel.startswith(kod) for fel in facit.sekretess(rad))


@pytest.mark.parametrize("text", [
    "Kalle kopplade inkorgen och fick ett fel.",
    "Det gick fel. Lindqvist sa att listan var tom.",
    "Fick beskedet: Bergström saknas som avsändare.",
    "Kontakten henrik fick inget mejl.",
    "Godkände utkasten klockan 16:49 och de låg kvar.",
])
def test_sekretessen_faller_pa_namn_och_tider_var_som_helst_i_meningen(facit, text):
    rad = dict(_rad(facit, "V09"))
    rad["hande"] = text
    assert facit.sekretess(rad), text


@pytest.mark.parametrize("andra", [
    lambda r: r.update(sida="/dashboard/kunder/exempelbolaget.se"),
    lambda r: r.update(rapport={**r["rapport"], "granskaren_sag": "Kalle Lindqvist skrev in det"}),
    lambda r: r.update(lage={"anteckning": "ola@exempel.se"}),
    lambda r: r.update(lage={"Kalle Lindqvist": "av"}),
    lambda r: r.update(vantat={**r["vantat"], "skal": "kalle skrev det"}),
    lambda r: r.update(slag="henrik"),
], ids=["sida", "rapport", "lage_varde", "lage_nyckel", "vantat", "slag"])
def test_faltens_koder_bar_inga_ord(facit, andra):
    """Allt utom radens fyra texter är koder: inga mellanslag, inga adresser och inga namn."""
    rad = dict(_rad(facit, "V09"))
    andra(rad)
    assert any(fel.startswith("kod:") for fel in facit.sekretess(rad))
    ut = " ".join(facit.sekretess(rad))
    assert "Kalle" not in ut and "exempel" not in ut and "henrik" not in ut


def test_ett_id_utanfor_facits_form_skrivs_aldrig_ut(facit, monkeypatch, capsys):
    rad = {**_rad(facit, "V09"), "id": "Kalle"}
    monkeypatch.setattr(facit, "FACIT", (*facit.FACIT, rad))
    assert "id_form" in facit.formfel(facit.FACIT)
    assert facit.main([]) == 1
    assert "Kalle" not in capsys.readouterr().out


def test_platshallare_och_appens_ord_ar_tillatna(facit):
    rad = dict(_rad(facit, "V09"))
    rad["hande"] = "Utskicket till [BOLAG_1] från [PERSON_2] fastnade i Gmail."
    assert facit.sekretess(rad) == []


# --- Åtgärden: samma regel i dirigenten och i facit ---------------------------------------


def _sortering(**k) -> spar.Sortering:
    grund = dict(spar=("rattning",), manniska=False, skal=None, kodande_agent=True, intern_agent=False,
                 arende_till_snajp=False, kontrollfraga=None, arendeslag=None, las_forst=())
    grund.update(k)
    return spar.Sortering(**grund)


def test_atgard_foljer_dirigentens_ordning():
    assert spar.atgard(_sortering()) == ("kodande_agent", None)
    fraga = _sortering(kontrollfraga="En fråga?")
    assert spar.atgard(fraga) == ("kontrollfraga", None)
    assert spar.atgard(fraga, har_fragat=True) == ("kodande_agent", None)
    assert spar.atgard(fraga, 2) == ("systemarende", "samma_lage")
    manniska = _sortering(manniska=True, skal="spar_miljo", kodande_agent=False, kontrollfraga="En fråga?")
    assert spar.atgard(manniska) == ("manniska", "spar_miljo")
    assert spar.atgard(manniska, 3) == ("systemarende", "spar_miljo")
    svar = _sortering(spar=("svar",), kodande_agent=False, intern_agent=True)
    assert spar.atgard(svar) == ("manniska", spar.SPAR_SVAR)


def test_dirigenten_anvander_atgard():
    """Facit prövar dirigentens regel, inte en egen kopia: `_sortera` och skuggläget läser
    båda `spar.atgard`."""
    import inspect

    from app.ka import dirigent

    assert "spar.atgard(" in inspect.getsource(dirigent.Dirigent._sortera)
    assert "spar.atgard(" in inspect.getsource(dirigent.Dirigent._sortera_i_skuggan)


def test_underlaget_stoppar_en_rattning_i_en_kategori_som_alltid_eskaleras(facit):
    """Sorteringen ger den kodande agenten, men underlagets kategori går alltid till en
    människa: kedjan lämnar då över i underlagssteget, som dirigenten gör."""
    rad = {**_rad(facit, "V20"), "kategori": "data"}
    utfall = facit.kor_rad(rad)
    assert (utfall["atgard"], utfall["skal"]) == ("manniska", "alltid_eskaleras")
