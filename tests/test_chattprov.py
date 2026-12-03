"""scripts/chattprov.py: provet av chatten genom Next-proxyn (2026-12-01).

Skriptet ställer frågor som widgeten gör och räknar utfallet. Det som prövas
här är den rena delen: hur mätningarna räknas ihop och när provet är godkänt.
Ett prov som räknar fel säger "allt gick bra" om en chatt som nekade var tionde
besökare (docs/PLAN-CHATT-STABILITET-2026-12-01.md, avsnitt 5.6).
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

SKRIPT = Path(__file__).resolve().parents[1] / "scripts"


def _ladda(namn: str):
    sys.path.insert(0, str(SKRIPT))
    spec = importlib.util.spec_from_file_location(namn, SKRIPT / f"{namn}.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


chattprov = _ladda("chattprov")


def _svar(nr: int, sekunder: float, besokare: int = 0, **extra) -> dict:
    return {"besokare": besokare, "nr": nr, "utfall": "svar", "sekunder": sekunder, **extra}


def test_ett_samtal_med_hundra_svar_jamfor_de_tio_sista_med_de_tio_forsta():
    matningar = [_svar(nr, 10.0 if nr <= 10 else 11.0 if nr <= 90 else 12.0) for nr in range(1, 101)]
    s = chattprov.sammanfatta(matningar)
    assert (s["antal"], s["svar"], s["fel"], s["nekade"]) == (100, 100, 0, [])
    assert s["median_forsta_10_s"] == 10.0
    assert s["median_sista_10_s"] == 12.0
    assert s["kvot_sista_mot_forsta"] == 1.2
    assert s["median_s"] == 11.0
    assert s["langsta_s"] == 12.0
    assert s["godkant"] is True


def test_nekade_fragor_raknas_per_kod_och_faller_provet():
    matningar = [
        _svar(1, 9.0),
        {"besokare": 0, "nr": 2, "utfall": "nekad", "kod": "tak_timme", "sekunder": 0.1},
        {"besokare": 1, "nr": 1, "utfall": "nekad", "kod": "ko_full", "sekunder": 0.1},
        {"besokare": 1, "nr": 2, "utfall": "nekad", "kod": "tak_timme", "sekunder": 0.1},
    ]
    s = chattprov.sammanfatta(matningar)
    assert s["svar"] == 1
    assert s["nekade"] == ["ko_full", "tak_timme", "tak_timme"]
    assert s["godkant"] is False


def test_ett_fallet_jobb_och_ett_svar_som_aldrig_kom_ar_fel():
    matningar = [
        _svar(1, 9.0),
        {"besokare": 0, "nr": 2, "utfall": "fel", "kod": "allmant", "sekunder": 4.0},
        {"besokare": 0, "nr": 3, "utfall": "tidsgrans", "sekunder": 215.0},
    ]
    s = chattprov.sammanfatta(matningar)
    assert (s["svar"], s["fel"]) == (1, 2)
    # Tiderna räknas bara på frågor som fick svar.
    assert s["median_s"] == 9.0 and s["langsta_s"] == 9.0
    assert s["godkant"] is False


def test_utan_tio_forsta_och_tio_sista_finns_ingen_kvot():
    """Trettio besökare med tre frågor var: ingen har ställt tjugo frågor."""
    matningar = [_svar(nr, 10.0, besokare=b) for b in range(30) for nr in (1, 2, 3)]
    s = chattprov.sammanfatta(matningar)
    assert s["svar"] == 90
    assert s["kvot_sista_mot_forsta"] is None
    assert s["godkant"] is True


def test_kvoten_raknas_per_besokare_inte_over_alla():
    """Två långa samtal: det som blev långsammare ska synas, inte medlas bort."""
    lugnt = [_svar(nr, 10.0, besokare=0) for nr in range(1, 21)]
    tyngre = [_svar(nr, 10.0 if nr <= 10 else 20.0, besokare=1) for nr in range(1, 21)]
    assert chattprov.sammanfatta(lugnt + tyngre)["kvot_sista_mot_forsta"] == 2.0


def test_den_som_sag_kobeskedet_raknas():
    matningar = [_svar(1, 30.0, sag_ko=True), _svar(2, 9.0, sag_ko=False), _svar(3, 9.0)]
    assert chattprov.sammanfatta(matningar)["sag_ko"] == 1


def test_tomt_prov_ar_inte_godkant():
    s = chattprov.sammanfatta([])
    assert (s["antal"], s["svar"], s["godkant"]) == (0, 0, False)


def test_koden_las_ur_proxyns_och_backendens_svar():
    assert chattprov.kod_ur_svar(429, {"kod": "tak_timme"}) == "tak_timme"
    assert chattprov.kod_ur_svar(429, {"detail": {"message": "x", "kod": "ko_full"}}) == "ko_full"
    assert chattprov.kod_ur_svar(503, {"offline": True}) == "offline"
    assert chattprov.kod_ur_svar(500, None) == "http_500"


def test_varje_besokare_far_en_egen_adress_om_inte_samma_begars():
    egna = {chattprov.adress_for(b, samma=False) for b in range(30)}
    assert len(egna) == 30
    assert {chattprov.adress_for(b, samma=True) for b in range(30)} == {chattprov.adress_for(0, samma=True)}
