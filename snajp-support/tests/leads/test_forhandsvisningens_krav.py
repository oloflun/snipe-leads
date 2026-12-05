"""Förhandsvisningens krav säger samma sak som backendens (granskningen av P1
2026-12-05, rättning 16).

Bilderna och klicken i förhandsvisningen (app/forhandsvisning/crm/svar/beredskap.ts)
är det granskaren ser. Stubben hade egna etiketter ("Lägg till en signatur" där
backenden säger "Lägg in signaturen") och ett ankare backenden inte har
(`iris-autopilot`), så det som godkändes i bild var inte det kunden får.

Testet läser stubben som text och jämför varje kravs rubrik, åtgärdens etikett,
sektion, flik och ankare med `beredskap.KRAV`. Ingen webbläsare, inget nätverk.
"""

from __future__ import annotations

import re
from pathlib import Path

from app.leads import beredskap

STUBB = Path(__file__).resolve().parents[3] / "app" / "forhandsvisning" / "crm" / "svar" / "beredskap.ts"

_L = r'L\("([^"]*)",\s*"([^"]*)"\)'
#: En åtgärd i stubben: etiketten och antingen vägen utskriven eller `...TILL_SATT`.
_ATGARD = re.compile(
    r"\{\s*etikett:\s*" + _L + r",\s*"
    r'(?:(\.\.\.TILL_SATT)|sektion:\s*"([^"]*)",\s*flik:\s*(null|"[^"]*")(?:,\s*ankare:\s*(null|"[^"]*"))?)'
    r"\s*\}"
)
_TILL_SATT = re.compile(r'const TILL_SATT = \{\s*sektion:\s*"([^"]*)",\s*flik:\s*(null|"[^"]*"),\s*ankare:\s*(null|"[^"]*")\s*\}')
#: Rubriken som följer närmast efter ett kravs nyckel.
_RUBRIK = re.compile(r'nyckel:\s*"(\w+)",(?:(?!nyckel:)[\s\S])*?rubrik:\s*' + _L)
#: Mejlkravens rubriker står i en egen karta, nyckel för nyckel.
_KARTRUBRIK = re.compile(r"^\s*(mejlval|avsandare|svarsvag):\s*" + _L + r",?\s*$", re.MULTILINE)


def _varde(text: str | None) -> str | None:
    return None if text in (None, "null") else text.strip('"')


def _stubbens_atgarder(kod: str) -> set[tuple]:
    till_satt = _TILL_SATT.search(kod)
    assert till_satt, "TILL_SATT ska stå som en konstant i stubben"
    ut = set()
    for sv, en, spridd, sektion, flik, ankare in _ATGARD.findall(kod):
        if spridd:
            sektion, flik, ankare = till_satt.groups()
        ut.add((sv, en, sektion, _varde(flik), _varde(ankare)))
    return ut


def _backendens_atgarder() -> set[tuple]:
    return {(k.atgard[0], k.atgard[1], k.sektion, k.flik, k.ankare) for k in beredskap.KRAV.values() if k.atgard and k.sektion}


def test_stubbens_atgarder_ar_backendens():
    kod = STUBB.read_text(encoding="utf-8")
    stubben = _stubbens_atgarder(kod)
    # Regexen ska ha hittat åtgärderna: annars jämförs ingenting.
    assert len(stubben) >= 7, stubben
    okanda = stubben - _backendens_atgarder()
    assert not okanda, f"Åtgärder i förhandsvisningen som backenden inte har: {sorted(okanda, key=str)}"


def test_stubbens_rubriker_ar_backendens():
    kod = STUBB.read_text(encoding="utf-8")
    rubriker = {nyckel: (sv, en) for nyckel, sv, en in _RUBRIK.findall(kod)}
    rubriker.update({nyckel: (sv, en) for nyckel, sv, en in _KARTRUBRIK.findall(kod)})
    assert {"foretagsnamn", "policylank", "mejlval", "avsandare", "svarsvag", "signatur", "autopilot"} <= set(rubriker), rubriker
    for nyckel, rubrik in rubriker.items():
        assert nyckel in beredskap.KRAV, f"Förhandsvisningen har kravet {nyckel}, som backenden saknar"
        assert rubrik == beredskap.KRAV[nyckel].rubrik, nyckel


def test_varje_ankare_finns_i_en_komponent():
    """Ett ankare som ingen komponent bär leder till sidans topp i stället för fältet."""
    rot = STUBB.parents[4]
    kallor = [p.read_text(encoding="utf-8") for p in (rot / "components" / "crm").rglob("*.tsx")]
    for k in beredskap.KRAV.values():
        if k.ankare:
            assert any(k.ankare in kod for kod in kallor), f"Ankaret {k.ankare} ({k.nyckel}) finns inte i components/crm"
