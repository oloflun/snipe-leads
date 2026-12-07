"""Provskriptet för kundlistan (scripts/prova_kundlista.py, P10): urvalet är
stabilt mellan körningarna, jämförelsen räknar rätt, och ingenting om ett
bolag skrivs ut."""

from __future__ import annotations

import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "snajp-support"))

_spec = importlib.util.spec_from_file_location("prova_kundlista", ROOT / "scripts" / "prova_kundlista.py")
prov = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(prov)

BOLAG = [
    {"company_name": "Alfa AB", "orgnr": "556036-0793"},
    {"company_name": "Beta AB", "orgnr": None},
    {"company_name": "Gamma AB", "orgnr": "556016-0680"},
    {"company_name": "Delta AB", "orgnr": None},
    {"company_name": "alfa", "orgnr": "5560360793"},  # samma bolag som Alfa AB
]


def test_urvalet_ar_stabilt_och_delar_bolagen_i_tva_halvor():
    listade, fria = prov.halften(BOLAG)
    assert len(listade) == 2 and len(fria) == 2
    assert prov.halften(list(reversed(BOLAG)))[0] == listade or {
        prov.bolagsnyckel(r) for r in prov.halften(list(reversed(BOLAG)))[0]
    } == {prov.bolagsnyckel(r) for r in listade}
    assert not {prov.bolagsnyckel(r) for r in listade} & {prov.bolagsnyckel(r) for r in fria}


def test_jamforelsen_godkanner_nar_inget_listat_bolag_kom_ut_och_de_fria_finns():
    listade, fria = prov.halften(BOLAG)
    ut = prov.jamfor(listade, fria, {"leads": fria[:1], "listor": fria[1:]})
    assert ut == {"listade": 2, "fria": 2, "lackor": {"leads": 0, "listor": 0}, "fria_som_saknas": 0, "godkant": True}


def test_jamforelsen_underkanner_en_lacka_och_ett_saknat_fritt_bolag():
    listade, fria = prov.halften(BOLAG)
    lacka = prov.jamfor(listade, fria, {"leads": [*fria, listade[0]], "listor": []})
    assert lacka["lackor"] == {"leads": 1, "listor": 0} and lacka["godkant"] is False
    saknas = prov.jamfor(listade, fria, {"leads": fria[:1], "listor": []})
    assert saknas["fria_som_saknas"] == 1 and saknas["godkant"] is False


def test_skriptet_skriver_aldrig_ut_ett_bolag():
    """Varje print i skriptet bär bara antal och fasta ord: ingen rad läser ett
    bolagsfält in i en utskrift."""
    kalla = (ROOT / "scripts" / "prova_kundlista.py").read_text(encoding="utf-8")
    for rad in kalla.splitlines():
        if "print(" in rad or "sys.exit(" in rad:
            for falt in ("company_name", "orgnr", "website", "contact_", "nyckel}", "rad[", "r["):
                assert falt not in rad, f"utskriften kan bära kunddata: {rad.strip()}"
