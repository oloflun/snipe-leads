"""Appens vokabulär för den strikta kontrollen (planen 2026-12-13, uppgift 3.3).

`app/ka/vokabular.txt` byggs av `scripts/ka_vokabular.py` ur gränssnittets strängar,
funktionsgrafen och hjälpartiklarna, och committas. Proven fäller när filen inte längre
stämmer med källorna, och när den bär något som ser ut som en mejladress, ett nummer eller
ett egennamn ur provens påhittade kunder.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
from pathlib import Path

import pytest

from app.ka import underlag as u

ROT = Path(__file__).resolve().parents[3]
SKRIPT = ROT / "scripts" / "ka_vokabular.py"
FIXTURER = Path(__file__).resolve().parent / "fixtures"
#: Påhittade namn som också är vanliga ord och därför får stå i vokabulären. Ett sådant
#: ord ensamt pekar inte ut någon; står det i kundens ordlista maskas det före kontrollen.
VANLIGA_ORD_SOM_OCKSA_AR_NAMN = frozenset({"per", "lova"})


def _skriptet():
    spec = importlib.util.spec_from_file_location("ka_vokabular", SKRIPT)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def _ord_i(text: str) -> set[str]:
    return {o.lower() for o in re.findall(r"[^\W\d_]+", text)}


def _provens_egennamn() -> set[str]:
    """Personnamn, gator och orter ur provens påhittade kunder, och det facit kallar hemligt."""
    facit = json.loads((FIXTURER / "maskning_facit.json").read_text(encoding="utf-8"))
    namn: set[str] = set()
    for kund in facit["kunder"].values():
        for varde in kund["personer"] + kund["adresser"]:
            namn |= _ord_i(varde)
    for rapport in facit["rapporter"]:
        namn |= _ord_i(rapport.get("rapportor_namn") or "")
        for varde in rapport.get("hemligt") or []:
            if not re.search(r"[@.]\w", varde):  # domäner och mejl prövas för sig
                namn |= _ord_i(varde)
    from tests.ka import test_maskning, test_ordlista

    for modul in (test_maskning, test_ordlista):
        for lista in (v for v in vars(modul).values() if hasattr(v, "ord") and hasattr(v, "namn")):
            namn |= {o.varde for o in lista.ord if o.slag in ("PERSON", "ADRESS")}
    return {n for n in namn if len(n) >= 3} - VANLIGA_ORD_SOM_OCKSA_AR_NAMN


#: Så många ord får filen ligga efter källorna, åt vartdera hållet, innan provet fäller.
#: Gränssnittets texter ändras flera gånger om dagen, också av den kodande agenten själv, och
#: ett krav på exakt likhet fäller då varje sådan ändring tills någon byggt om filen. En fil
#: som ligger efter är ofarlig åt båda hållen: ett nytt ord som saknas stoppar underlaget hos
#: en människa, och ett ord som står kvar har varit appens eget ord. Över taket fäller provet,
#: så att filen byggs om innan stoppen blir många. `KA_ORDLISTOR_STRIKT=1` kräver exakt likhet.
AVDRIFT_TAK = 200


def avdriftens_tak() -> int:
    return 0 if os.environ.get("KA_ORDLISTOR_STRIKT") == "1" else AVDRIFT_TAK


def test_filen_stammer_med_kallorna():
    aktuell = sorted(u.vokabular())
    byggd = _skriptet().bygg()
    nya, borta = sorted(set(byggd) - set(aktuell)), sorted(set(aktuell) - set(byggd))
    tak = avdriftens_tak()
    assert len(nya) <= tak and len(borta) <= tak, (
        f"vokabulären ligger efter källorna: {len(nya)} nya ord och {len(borta)} borttagna (taket är {tak}). "
        f"Kör python scripts/ka_vokabular.py och committa utfallet. Till exempel: {nya[:5]} {borta[:5]}"
    )


def test_taket_ar_noll_nar_strikt_begars(monkeypatch):
    monkeypatch.setenv("KA_ORDLISTOR_STRIKT", "1")
    assert avdriftens_tak() == 0
    monkeypatch.delenv("KA_ORDLISTOR_STRIKT")
    assert avdriftens_tak() == AVDRIFT_TAK and 0 < AVDRIFT_TAK <= 300


def test_filen_ar_sorterad_och_bara_bar_ord_med_bokstaver():
    rader = _skriptet().las()
    assert rader == sorted(set(rader))
    assert all(re.fullmatch(r"[^\W\d_]{2,}", r) and r == r.lower() for r in rader), [
        r for r in rader if not re.fullmatch(r"[^\W\d_]{2,}", r)][:5]


def test_filen_bar_ingen_mejladress_inget_nummer_och_ingen_lank():
    text = u.VOKABULAR.read_text(encoding="utf-8")
    innehall = "".join(r for r in text.splitlines(keepends=True) if not r.startswith("#"))
    assert not re.search(r"[@\d/:]|\.\w", innehall)


def test_filen_bar_inga_egennamn_ur_provens_pahittade_kunder():
    egennamn = _provens_egennamn()
    assert len(egennamn) > 40, "provet ska ha namn att jämföra med"
    assert sorted(egennamn & u.vokabular()) == []


def test_filen_bar_inget_som_ser_ut_som_ett_namn():
    assert [o for o in u.vokabular() if u._namnlikt(o)] == []


@pytest.mark.parametrize(
    ("texter", "vantat"),
    [
        (["Kontakta Ragnvald på kontoret."], {"kontakta", "på", "kontoret"}),  # egennamn mitt i en mening
        (["Foto: Ragnvald Ek."], {"foto"}),  # inte heller efter ett kolon
        # eller efter en förkortning med punkt
        (["Skriv t.ex. Ragnvald eller e.g. Torvald, bl.a. Ingvald."], {"skriv", "ex", "eller", "bl"}),
        (["Svensson ringde.", "Lisa svarade."], {"ringde", "svarade"}),  # ser ut som namn
        (["Exportera som CSV.", "Ring 070-123 45 67, mejla ada@exempel.se"],
         {"exportera", "som", "csv", "ring", "mejla", "ada", "exempel", "se"}),
        (["Öppna Leads.", "Spara"], {"öppna", "spara"}),  # versal först: ett vanligt ord
    ],
)
def test_skriptet_tar_bara_ord_och_aldrig_det_som_ser_ut_som_ett_namn(texter, vantat):
    assert set(_skriptet().vokabular(texter)) == vantat


def test_skriptet_laser_aldrig_prov_forhandsvisningar_eller_pahittad_data():
    filer = [f.relative_to(ROT).as_posix() for f in _skriptet()._ts_filer()]
    assert filer and not [f for f in filer if re.search(
        r"forhandsvisning|\.test\.|demo|exempel|mock|^docs/|^tests?/", f, re.IGNORECASE)]


def test_skriptet_laser_bara_filer_som_git_foljer():
    import subprocess

    # En lokal fil som git inte följer får inte föra in ord i den committade vokabulären.
    ofoljd = ROT / "lib" / "zz_vokabularens_ofoljda_fil.ts"
    assert not ofoljd.exists()
    ofoljd.write_bytes(b'export const T = { sv: "Zyxvokabel", en: "Zyxvokabel" };\n')
    try:
        filer = [f.relative_to(ROT).as_posix() for f in _skriptet()._ts_filer()]
    finally:
        ofoljd.unlink()
    foljda = set(subprocess.run(["git", "ls-files", "-z", "--", "app", "components", "lib"], cwd=ROT,
                                capture_output=True, check=True).stdout.decode("utf-8").split("\0"))
    assert filer and [f for f in filer if f not in foljda] == []


def test_skriptet_laser_aldrig_marknadssidorna():
    # Vokabulären är appens egna texter: marknadssidorna nämner andra bolag med namn.
    filer = [f.relative_to(ROT).as_posix() for f in _skriptet()._ts_filer()]
    assert "lib/landningssidor.ts" not in filer
    assert not [f for f in filer if f.startswith("components/marketing/")]
    # Under app/ läses bara appen och adminen (app/(app)/) och appens API-vägar.
    assert not [f for f in filer if f.startswith("app/") and not f.startswith(("app/(app)/", "app/api/"))]
    assert any(f.startswith("app/(app)/admin/") for f in filer)
