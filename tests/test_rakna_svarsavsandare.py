"""scripts/rakna_svarsavsandare.py: bara entydiga parningar räknas (fel 4, del A steg 10)."""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROT = Path(__file__).resolve().parents[1]


def _skript():
    spec = importlib.util.spec_from_file_location("rakna_svarsavsandare", ROT / "scripts" / "rakna_svarsavsandare.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def test_bara_entydiga_par_i_samma_trad_och_med_samma_text_raknas():
    para = _skript().para
    meddelanden = [
        ("m1", "t", "trad1", "Låter bra, ring mig."),   # ett mejl, samma text: parat
        ("m2", "t", "trad2", "Ja tack."),               # två mejl med samma text: tvetydigt
        ("m3", "t", "trad3", "Nej tack."),              # inget mejl: oparat (t.ex. via API:t)
        ("m4", "t", "trad4", "Hej!"),                   # mejlet hör till en annan tråd: oparat
        ("m5", "annan", "trad1", "Låter bra, ring mig."),  # annan kund: aldrig parat med m1:s mejl
    ]
    mejl = [
        ("e1", "t", "trad1", "Låter bra, ring mig.\n", "sara@bolag.se", "vd@bolag.se"),
        ("e2", "t", "trad2", "Ja tack.", "vd@b.se", "vd@b.se"),
        ("e3", "t", "trad2", "Ja tack.", "vd@b.se", "vd@b.se"),
        ("e4", "t", "trad9", "Hej!", "x@c.se", "x@c.se"),
    ]
    ut = para(meddelanden, mejl)
    assert ut["par"] == {"m1": "e1"}
    assert ut["utan_avsandare"] == 5 and ut["parade"] == 1 and ut["tvetydiga"] == 1 and ut["oparade"] == 3
    assert ut["annan_avsandare"] == 1


def test_skriptet_skriver_aldrig():
    kalla = (ROT / "scripts" / "rakna_svarsavsandare.py").read_text(encoding="utf-8").lower()
    for ord_ in ("update ", "insert ", "delete ", "commit()"):
        assert ord_ not in kalla, ord_
