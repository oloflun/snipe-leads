"""Appens egna ord för svarspaketet (den autonoma supportagenten, uppgift 3.4).

`app/granskare/appens_ord.json` byggs av `scripts/ka_appens_ord.py` ur repots egna källor:
webbens typer, backendens svarsmodeller, lagringens kolumner och appens vägar. Svarspaketet
låter bara de orden stå kvar: en nyckel som är ett fältnamn, en kod som hör till sitt fält
och en vägdel som är en del av appens vägar. Proven här fäller när filen inte längre stämmer
med källorna, och visar att varje slags källa faktiskt läses.
"""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path

import pytest

ROT = Path(__file__).resolve().parents[3]
SKRIPT = ROT / "scripts" / "ka_appens_ord.py"
FIL = ROT / "snajp-support" / "app" / "granskare" / "appens_ord.json"


@pytest.fixture(scope="module")
def skript():
    spec = importlib.util.spec_from_file_location("ka_appens_ord", SKRIPT)
    modul = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(modul)
    return modul


@pytest.fixture(scope="module")
def filen() -> dict:
    return json.loads(FIL.read_bytes().decode("utf-8"))


#: Så mycket får filen ligga efter källorna innan provet fäller: fältnamn, vägdelar och fält
#: vars koder skiljer sig. Skälet är detsamma som för vokabulären (tests/ka/test_vokabular.py):
#: typerna och vägarna ändras ofta, också av den kodande agenten, och en fil som ligger efter
#: är ofarlig. Ett fält som saknas maskas i svarspaketet, och ett som står kvar har varit
#: appens eget. `KA_ORDLISTOR_STRIKT=1` kräver exakt likhet.
AVDRIFT_TAK = {"faltnamn": 100, "vagdelar": 30, "koder": 40}


def avdriftens_tak(del_: str) -> int:
    return 0 if os.environ.get("KA_ORDLISTOR_STRIKT") == "1" else AVDRIFT_TAK[del_]


def test_filen_stammer_med_kallorna(skript, filen):
    nytt = skript.bygg()
    for del_ in ("faltnamn", "vagdelar"):
        tillkomna = sorted(set(nytt[del_]) - set(filen[del_]))
        borta = sorted(set(filen[del_]) - set(nytt[del_]))
        tak = avdriftens_tak(del_)
        assert len(tillkomna) <= tak and len(borta) <= tak, (
            f"{del_} ligger efter källorna: {len(tillkomna)} nya och {len(borta)} borttagna (taket är {tak}). "
            f"Kör python scripts/ka_appens_ord.py och committa utfallet. Till exempel: {tillkomna[:5]} {borta[:5]}"
        )
    skilda = sorted(f for f in set(nytt["koder"]) | set(filen["koder"]) if nytt["koder"].get(f) != filen["koder"].get(f))
    tak = avdriftens_tak("koder")
    assert len(skilda) <= tak, (
        f"koderna skiljer sig för {len(skilda)} fält (taket är {tak}). "
        f"Kör python scripts/ka_appens_ord.py och committa utfallet. Till exempel: {skilda[:5]}"
    )


def test_taket_ar_noll_nar_strikt_begars(monkeypatch):
    monkeypatch.setenv("KA_ORDLISTOR_STRIKT", "1")
    assert {d: avdriftens_tak(d) for d in AVDRIFT_TAK} == {"faltnamn": 0, "vagdelar": 0, "koder": 0}
    monkeypatch.delenv("KA_ORDLISTOR_STRIKT")
    assert all(avdriftens_tak(d) > 0 for d in AVDRIFT_TAK)


def test_filen_bar_appens_egna_ord_ur_varje_slags_kalla(filen):
    falt, koder, vagar = set(filen["faltnamn"]), filen["koder"], set(filen["vagdelar"])
    # Webbens typer (lib/crm/api.ts): Bolag, Oversikt, Sida och Relation.
    assert {"org_number", "next_cursor", "senast_hos_kunderna", "alla"} <= falt
    assert {"customer", "prospect", "former_customer"} <= set(koder["relation"])
    assert {"source_wins", "snajp_wins"} <= set(koder["conflict_rule"])
    # Backendens svarsmodeller: Query-mönstret för sorteringen och felhjälparens koder.
    assert {"updated", "-updated", "name"} <= set(koder["sort"])
    assert "addon_missing" in koder["code"]
    assert {"limit", "cursor", "q"} <= falt
    # Lagringens kolumner och villkor (migration 160 och 165).
    assert {"kund", "tidigare_kund", "prospekt", "ej_aktuell"} <= set(koder["relation"])
    assert {"bilder_gallras_at", "arende_id"} <= falt
    # Vägarna: webbens mappar, backendens rutter och vyregistret.
    assert {"api", "snajp-support", "crm", "v1", "companies", "oversikt", "dashboard", "bolag"} <= vagar


def test_filen_ar_sorterad(filen):
    assert filen["faltnamn"] == sorted(set(filen["faltnamn"]))
    assert filen["vagdelar"] == sorted(set(filen["vagdelar"]))
    assert list(filen["koder"]) == sorted(filen["koder"])
    assert all(v == sorted(set(v)) and v for v in filen["koder"].values())


def test_filen_bar_inga_namn_ur_provens_pahittade_inspelningar(filen):
    alla = set(filen["faltnamn"]) | set(filen["vagdelar"]) | {k for v in filen["koder"].values() for k in v}
    for ord_ in ("gronkvist", "Grönkvist", "andersson", "Sommarkampanj", "lena", "erik", "SOMMAR2026", "restaurang",
                 "nyhetsbrev", "notering", "taggar", "Kvarnbäcken"):
        assert ord_ not in alla, ord_


def test_skriptet_laser_typer_alias_och_listor_som_const(skript):
    egenskaper, alias = skript._typer_i_fil(
        'type Lage = "a" | "b";\n'
        'const SLAG = ["x", "y"] as const;\n'
        "// type Dold = { hemlig: string };\n"
        "export type Post = {\n  id: string;\n  lage?: Lage;\n  slag: (typeof SLAG)[number];\n"
        '  "med-streck": number;\n  inre: { djup: "z" | null };\n};\n'
        "interface Annan extends Bas { namn: string | null }\n"
    )
    namn = [n for n, _ in egenskaper]
    assert {"id", "lage", "slag", "med-streck", "inre", "djup", "namn"} <= set(namn)
    assert "hemlig" not in namn
    typer = dict(egenskaper)
    assert skript._koder_ur_typ(typer["lage"], alias) == {"a", "b"}
    assert skript._koder_ur_typ(typer["slag"], alias) == {"x", "y"}


def test_skriptet_laser_aldrig_prov_forhandsvisningar_eller_pahittad_data(skript):
    for vag in ("lib/crm/svarspaket.test.ts", "app/forhandsvisning/crm/svar/bolag.ts", "lib/demo/produkt.ts",
                "lib/mock-data.ts", "snajp-support/app/api/demo.py", "snajp-support/tests/x.py",
                "components/crm/app/exempel/x.tsx"):
        assert skript._UTESLUTNA.search(vag), vag
    assert not skript._UTESLUTNA.search("lib/crm/api.ts")


@pytest.mark.parametrize(("monster", "vantat"), [
    ("^(-?updated|name)$", {"updated", "-updated", "name"}),
    ("^(a|b)$", {"a", "b"}),
    ("^[a-z]+$", set()),
    ("^(a.*|b)$", set()),
])
def test_monstrets_koder(skript, monster, vantat):
    assert skript._monster_till_koder(monster) == vantat
