"""Förhandsvisningens exempelpaket hålls i takt med Python-sidan (uppgift 3.4).

`app/forhandsvisning/crm/svar/svarspaket-exempel.ts` byggs av `scripts/ka_svarspaket_exempel.py`
genom `app/granskare/svarspaket.py`. Ändras paketets regler eller exemplens inspelningar
fäller provet här tills filen byggts om. `lib/crm/svarspaket.test.ts` kör sedan sidans
verkliga anrop mot paketen i filen.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROT = Path(__file__).resolve().parents[3]


@pytest.fixture(scope="module")
def skript():
    spec = importlib.util.spec_from_file_location("ka_svarspaket_exempel", ROT / "scripts" / "ka_svarspaket_exempel.py")
    modul = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(modul)
    return modul


def _filens_paket(skript) -> dict:
    text = skript.FIL.read_bytes().decode("utf-8").replace("\r\n", "\n")
    return json.loads(text[text.index("= {") + 2:].rstrip().rstrip(";"))


def test_filen_ar_byggd_av_python_sidan(skript):
    assert skript.FIL.read_bytes().decode("utf-8").replace("\r\n", "\n") == skript.text(), \
        "kör python scripts/ka_svarspaket_exempel.py"


def test_exemplen_bar_sidans_anrop_och_inget_ur_inspelningen(skript):
    paketen = _filens_paket(skript)
    assert set(paketen) == {"exempel", "exempel-tom", "exempel-fel"}
    text = json.dumps(paketen, ensure_ascii=False)
    for rest in ("inspelning.example", "Inspelat", "Inspelgatan", "Inspelstad", "Inspelad", "77000", "55123456"):
        assert rest not in text, rest
    for paket in paketen.values():
        vagar = {p["url"] for p in paket["svar"]}
        assert vagar == {"/api/snajp-support/crm/v1/companies?limit=&sort=-updated", "/api/snajp-support/crm/oversikt"}
        assert {p["vy"] for p in paket["svar"]} == {"bred", "telefon"}


def test_exemplens_rader_och_raknare_stammer(skript):
    paketen = _filens_paket(skript)

    def kropp(namn: str, vag: str) -> dict:
        post = next(p for p in paketen[namn]["svar"] if p["url"].startswith(vag) and p["vy"] == "bred")
        return json.loads(post["kropp"])

    rader = kropp("exempel", "/api/snajp-support/crm/v1/companies")["data"]
    antal = kropp("exempel", "/api/snajp-support/crm/oversikt")["bolag"]
    assert len(rader) == antal["alla"] == 4
    relationer = [r["relation"] for r in rader]
    assert (antal["kund"], antal["prospekt"], antal["partner"]) == (
        relationer.count("customer"), relationer.count("prospect"), relationer.count("partner"))
    assert kropp("exempel-tom", "/api/snajp-support/crm/v1/companies")["data"] == []
    assert kropp("exempel-tom", "/api/snajp-support/crm/oversikt")["bolag"] == {"alla": 0}
    fel = next(p for p in paketen["exempel-fel"]["svar"] if "companies" in p["url"])
    assert fel["status"] == 500
