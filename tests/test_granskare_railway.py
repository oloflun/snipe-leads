"""Granskarens fångsttjänst hos Railway (scripts/railway_granskare.py).

Proven låser det som annars blir gissningar i påslagningen: bygget pekar på
fångstens Dockerfile och hälsoväg, en push som inte rör fångsten bygger inte om
den, den interna adressen har en fast port, nyckeln är samma på båda tjänsterna
och skrivs aldrig ut, och brytaren sätts aldrig av skriptet.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROT = Path(__file__).resolve().parents[1]
SKRIPT = ROT / "scripts"


def _ladda(namn: str):
    sys.path.insert(0, str(SKRIPT))
    spec = importlib.util.spec_from_file_location(namn, SKRIPT / f"{namn}.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


granskare = _ladda("railway_granskare")

API = {"PUBLIK_BAS_URL": "https://web-exempel.up.railway.app/"}
DOMAN = "granskare.railway.internal"


def _ny(värde: str = "ny-nyckel-som-aldrig-visas"):
    return lambda: värde


def test_bygget_pekar_pa_fangstens_avbild_och_halsovag():
    vill = granskare.onskat()
    assert vill["rootDirectory"] == "/"
    assert vill["dockerfilePath"] == "railway/Dockerfile.granskare"
    assert (ROT / vill["dockerfilePath"]).is_file()
    assert vill["healthcheckPath"] == "/halsa"
    assert "'/halsa'" in (ROT / "granskare" / "src" / "server.js").read_text(encoding="utf-8")


def test_bara_fangstens_filer_bygger_om_tjansten():
    monster = granskare.onskat()["watchPatterns"]
    assert "granskare/**" in monster and "railway/Dockerfile.granskare*" in monster
    assert not any(m.startswith(("snajp-support", "app/", "**")) for m in monster)


def test_porten_ar_fast_och_samma_som_fangstens_forval():
    assert granskare.PORT == "8080"
    assert "8080" in (ROT / "granskare" / "src" / "installningar.js").read_text(encoding="utf-8")
    assert granskare.intern_adress(DOMAN) == "http://granskare.railway.internal:8080"
    assert granskare.intern_adress("") is None


def test_tjansterna_per_miljo_och_gren():
    assert granskare.TJANSTER == {
        "development": {"tjanst": "granskare", "gren": "development"},
        "main": {"tjanst": "granskare-main", "gren": "main"},
    }


def test_utan_nycklar_skapas_en_och_laggs_pa_bada_utan_att_visas():
    till_g, till_api, rader = granskare.variabelplan(API, {}, DOMAN, _ny())
    assert till_g == {
        "PORT": "8080",
        "GRANSKARE_VARD": "https://web-exempel.up.railway.app",
        "GRANSKARE_NYCKEL": "ny-nyckel-som-aldrig-visas",
    }
    assert till_api == {
        "GRANSKARE_NYCKEL": "ny-nyckel-som-aldrig-visas",
        "GRANSKARE_URL": "http://granskare.railway.internal:8080",
    }
    assert not any("ny-nyckel-som-aldrig-visas" in r for r in rader)
    assert not any(r.startswith("STOPP") for r in rader)


def test_brytaren_satts_aldrig_av_skriptet():
    till_g, till_api, _ = granskare.variabelplan(API, {}, DOMAN, _ny())
    assert "GRANSKARE_PA" not in till_g and "GRANSKARE_PA" not in till_api
    assert '"GRANSKARE_PA"' not in (SKRIPT / "railway_granskare.py").read_text(encoding="utf-8")


def test_en_befintlig_nyckel_kopieras_till_den_andra_tjansten():
    till_g, till_api, rader = granskare.variabelplan({**API, "GRANSKARE_NYCKEL": "a"}, {}, DOMAN, _ny())
    assert till_g["GRANSKARE_NYCKEL"] == "a" and "GRANSKARE_NYCKEL" not in till_api
    till_g, till_api, _ = granskare.variabelplan(API, {"GRANSKARE_NYCKEL": "g"}, DOMAN, _ny())
    assert till_api["GRANSKARE_NYCKEL"] == "g" and "GRANSKARE_NYCKEL" not in till_g


def test_olika_nycklar_andras_inte_och_stoppar():
    till_g, till_api, rader = granskare.variabelplan(
        {**API, "GRANSKARE_NYCKEL": "a"}, {"GRANSKARE_NYCKEL": "b"}, DOMAN, _ny()
    )
    assert "GRANSKARE_NYCKEL" not in till_g and "GRANSKARE_NYCKEL" not in till_api
    assert any(r.startswith("STOPP") and "skiljer sig" in r for r in rader)


def test_vard_ar_ursprunget_i_publik_bas_url_och_dess_alias():
    till_g, _, _ = granskare.variabelplan({"PUBLIC_BASE_URL": "https://exempel.se:8443/a/b?c"}, {}, DOMAN, _ny())
    assert till_g["GRANSKARE_VARD"] == "https://exempel.se:8443"
    _, _, rader = granskare.variabelplan({}, {}, DOMAN, _ny())
    assert any(r.startswith("STOPP") and "PUBLIK_BAS_URL" in r for r in rader)
    for trasig in ("ftp://exempel.se", "https://anv:los@exempel.se", "exempel.se"):
        assert granskare.ursprung(trasig) is None, trasig


def test_utan_internt_namn_vantar_adressen_och_inget_ar_klart_fore_det():
    _, till_api, rader = granskare.variabelplan(API, {}, None, _ny())
    assert "GRANSKARE_URL" not in till_api
    assert any("GRANSKARE_URL väntar" in r for r in rader)


def test_ett_redan_installt_lage_ger_ingen_skrivning():
    api = {**API, "GRANSKARE_NYCKEL": "n", "GRANSKARE_URL": "http://granskare.railway.internal:8080"}
    g = {"PORT": "8080", "GRANSKARE_VARD": "https://web-exempel.up.railway.app", "GRANSKARE_NYCKEL": "n"}
    till_g, till_api, rader = granskare.variabelplan(api, g, DOMAN, _ny())
    assert (till_g, till_api, rader) == ({}, {}, [])
