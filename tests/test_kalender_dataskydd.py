"""Kalenderkopplingens dataskydd (planen 2026-12-04, del F och F0).

- Nycklarna till en riktig kalender lämnar aldrig main: ingen av tabellerna
  synkas till development (scripts/railway_synk.py, SYNK).
- Kopplingen raderas med användaren (kaskad från auth.users) och står i
  raderingsskriptets förteckning, så att ett registerutdrag nämner den.
- Inbjudningskön kaskaderar med mötet.
"""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

ROT = Path(__file__).resolve().parents[1]
MIGRATIONER = ROT / "db" / "migrations"


def _modul(namn: str, fil: Path):
    sys.path.insert(0, str(fil.parent))
    spec = importlib.util.spec_from_file_location(namn, fil)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def _migration(nummer: str) -> str:
    traffar = [p for p in MIGRATIONER.glob(f"*_{nummer}_*.sql")]
    assert len(traffar) == 1, traffar
    return traffar[0].read_text(encoding="utf-8")


def test_kalenderns_tabeller_synkas_aldrig_till_development():
    synk = _modul("railway_synk", ROT / "scripts" / "railway_synk.py").SYNK
    for tabell in ("kalenderkopplingar", "kalender_tillstand", "kalender_utskick"):
        assert tabell not in synk, f"{tabell} får inte synkas: nycklar och kalenderdata lämnar aldrig main"


def test_kopplingen_raderas_med_anvandaren():
    sql = _migration("181")
    tabell = re.search(r"create table if not exists public\.kalenderkopplingar \((.*?)\n\);", sql, re.S).group(1)
    assert re.search(r"user_id\s+uuid not null references auth\.users\(id\) on delete cascade", tabell)
    assert re.search(r"tenant_id\s+uuid not null references public\.ss_tenants\(id\) on delete cascade", tabell)
    assert "unique (user_id, leverantor)" in tabell
    tillstand = re.search(r"create table if not exists public\.kalender_tillstand \((.*?)\n\);", sql, re.S).group(1)
    assert re.search(r"user_id\s+uuid not null references auth\.users\(id\) on delete cascade", tillstand)


def test_kontots_adress_star_i_raderingens_forteckning():
    gdpr = _modul("gdpr_radera", ROT / "scripts" / "gdpr_radera.py")
    assert ("kalenderkopplingar", "konto_epost") in {(t, k) for t, k, *_ in gdpr.MANUELLT}


# --- Integritetspolicyn och leverantörerna (del F0 steg 7) ----------------------

POLICY = ROT / "app" / "integritetspolicy" / "IntegritetspolicySida.tsx"


def _policyns_kalendertexter() -> dict[str, tuple[str, str]]:
    kalla = POLICY.read_text(encoding="utf-8")
    ut = {}
    starter = [(m.group(1), m.end()) for m in re.finditer(r"\n  (\w+): \{", kalla)]
    for i, (nyckel, borjan) in enumerate(starter):
        if not nyckel.startswith("kalender"):
            continue
        kropp = kalla[borjan: starter[i + 1][1] if i + 1 < len(starter) else len(kalla)]
        sv = re.search(r'sv: "((?:[^"\\]|\\.)*)"', kropp)
        en = re.search(r'en: "((?:[^"\\]|\\.)*)"', kropp)
        ut[nyckel] = (sv.group(1) if sv else "", en.group(1) if en else "")
    return ut


def test_policyn_har_ett_avsnitt_om_kalendern_pa_bada_spraken():
    kalla = POLICY.read_text(encoding="utf-8")
    assert '<h2 id="kalender">' in kalla and 'href="#kalender"' in kalla
    texter = _policyns_kalendertexter()
    for nyckel in ("kalender", "kalenderIntro", "kalenderLaserText", "kalenderSkaparText", "kalenderLagrasText",
                   "kalenderDelasText", "kalenderGoogle", "kalenderTidText"):
        assert nyckel in texter, f"{nyckel} saknas i policyns kalenderavsnitt"
        sv, en = texter[nyckel]
        assert sv and en and sv != en, f"{nyckel} saknar ett av språken"
        assert f"T.{nyckel}" in kalla, f"{nyckel} visas inte på sidan"
    # Löftena som koden håller (app/kalender/), på båda språken.
    sv = " ".join(t[0] for t in texter.values())
    en = " ".join(t[1] for t in texter.values())
    for sv_ord, en_ord in (("aldrig ämnen", "never reads subjects"), ("språkmodell", "language model"),
                           ("träna modeller", "train models"), ("krypterade", "encrypted"),
                           ("Koppla från", "Disconnect"), ("Limited Use", "Limited Use")):
        assert sv_ord in sv and en_ord in en, (sv_ord, en_ord)


def test_kalenderns_leverantorer_star_pa_de_fem_stallena():
    bolag = (ROT / "lib" / "bolag.ts").read_text(encoding="utf-8")
    assert '"Microsoft (Microsoft Graph, kalender)"' in bolag and '"Google (Google Calendar API)"' in bolag
    for fil in ("docs/pub-avtal.md", "docs/pilotavtal.md", "docs/registerforteckning.md"):
        text = (ROT / fil).read_text(encoding="utf-8")
        assert "Microsoft Graph" in text and "Google Calendar API" in text, fil
    import json

    namn = {p["namn"] for p in json.loads((ROT / "docs" / "compliance" / "leverantorer.json").read_text(encoding="utf-8"))}
    assert {"Microsoft Graph (kalenderkopplingen)", "Google Calendar API (kalenderkopplingen)"} <= namn


def test_sidan_for_it_administratoren_klarar_hjalpens_sparr():
    """INV-HJALP-003 gäller också sidan för IT-administratören (planen del F0, Tester)."""
    import json

    sys.path.insert(0, str(ROT / "snajp-support"))
    sparr = _modul("inv_hjalp_003", ROT / "snajp-support" / "tests" / "invariants" / "test_inv_hjalp_003.py")
    data = json.loads((ROT / "lib" / "crm" / "kalender-for-it.json").read_text(encoding="utf-8"))

    def texter(v):
        if isinstance(v, str):
            yield v
        elif isinstance(v, dict):
            for x in v.values():
                yield from texter(x)
        elif isinstance(v, list):
            for x in v:
                yield from texter(x)

    svenska, engelska = list(texter(data["sv"])), list(texter(data["en"]))
    assert len(svenska) > 10 and len(engelska) == len(svenska)
    traffar = [t for text in svenska for t in sparr.traffar(text)]
    # Den engelska texten prövas mot allt utom tabellnamnen: spärren är skriven för svenska
    # artiklar, och tabellnamn som "meetings" är vanliga engelska ord.
    traffar += [t for text in engelska for t in sparr.traffar(text) if t[0] != "tabellnamn"]
    assert not traffar, traffar
    assert set(data["sv"]) == set(data["en"]) and len(data["sv"]["avsnitt"]) == len(data["en"]["avsnitt"])
