"""Löftestabellen och lagrummen (planen för den autonoma supportagenten, fas 7).

Hjälpagenten svarar på frågor om kundens data med det Snajp lovar, och förklarar fotens stycke
till namngivna personer med lagrummen. Två artiklar i hjälpens kunskapsbas:

  * Löftena (app/tenants/hjalp_loften.py: LOFTEN). Varje rad bär sina belägg: filer och ord som
    ska finnas i koden, och provet som håller dem. Ett löfte står där först när det är påslaget i
    main och provat, så en rad bär aldrig en brytare. Provet fäller en rad vars belägg försvunnit,
    och ett löfte artikeln inte får ge (det som inte är påslaget, eller mer än koden håller).
  * Lagrummen (snajp_hjalp_crm.py). De är läst i källorna när fotkortet skrevs, och artikeln säger
    samma lagrum som kortets Varför behövs det här?. Provet fäller när kortet och artikeln går isär.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from app.tenants import hjalp_loften, hjalp_samtal, snajp_hjalp
from app.tenants.snajp_kb import KB_ARTICLES as SNAJP_KB

ROT = Path(__file__).resolve().parents[2]
FOTKORT = ROT / "components/crm/app/installningar/Fotkort.tsx"
LAGRUMMEN = "Snajp CRM: lagrummen bakom stycket om personuppgifter i foten"
GAMLA_DATASKYDDET = "Dataskydd och var uppgifterna finns"


def _artikel(rubrik: str) -> dict:
    return next(a for a in snajp_hjalp.KB_ARTICLES if a["title"] == rubrik)


# --- Löftena ----------------------------------------------------------------------
def test_loftesartikeln_star_i_hjalpen_for_bada_granssnitten():
    artikel = _artikel(hjalp_loften.RUBRIK)
    assert artikel.get("yta") is None and not artikel.get("bara_plattformsadmin")
    for lage in ({"roll": "agare"}, {"roll": "lasare"}, None):
        for yta in (snajp_hjalp.CRM, snajp_hjalp.KLASSISK):
            assert artikel in snajp_hjalp.urval(snajp_hjalp.KB_ARTICLES, yta, lage)


@pytest.mark.parametrize("rad", hjalp_loften.LOFTEN, ids=lambda r: r["id"])
def test_varje_lofte_star_i_artikeln_och_ar_belagt_i_koden(rad):
    """Löftet står ordagrant i artikeln, och varje belägg finns i sin fil i dag. Försvinner ett
    belägg ur koden faller raden: läs om löftet innan provet rättas."""
    assert rad["text"] in _artikel(hjalp_loften.RUBRIK)["content"]
    assert rad["brytare"] is None, "ett löfte som hänger på en brytare står inte i tabellen"
    assert rad["prov"], "ett löfte utan prov står inte i tabellen"
    for fil, ord_ in (*rad["belagg"], *((p, "def test") for p in rad["prov"])):
        vag = ROT / fil
        assert vag.is_file(), f"{rad['id']}: belägget {fil} finns inte"
        assert ord_ in vag.read_text(encoding="utf-8"), f"{rad['id']}: {ord_!r} står inte längre i {fil}"


#: Det artikeln inte får lova: det som inte är påslaget i main, inte provat, eller mer än koden håller.
FORBJUDNA = (
    r"lagras (bara |enbart )?(inom|i) EU",
    r"all (er )?data",
    # Listor och leads har undantag (admin kan kopiera en lista, webbpoolen), så skyddet mot andra
    # kunder säger vad det gäller.
    r"läsa era uppgifter(?! i kontakter)",
    r"(bara|endast) med (ert|kundens) tillstånd",
    r"tillstånd (krävs|behövs)",
    r"kundlista\w* (är )?skyddad",
    r"styr aldrig agenten",
    r"varje (besök|gång)",
    # Supportens besök i arbetsytan står inte i tabellen förrän Snajp bekräftat det mot koden.
    r"besök\w*.{0,80}\b(inga|inte|aldrig)\b.{0,40}\b(mejl|svar|utskick)",
    r"\b(garanterar|lovar)\b",
)


def test_artikeln_lovar_inte_mer_an_tabellen():
    text = _artikel(hjalp_loften.RUBRIK)["content"]
    for monster in FORBJUDNA:
        assert not re.search(monster, text, re.I), monster


def test_artikeln_lamnar_det_tabellen_inte_bar_till_en_manniska():
    text = _artikel(hjalp_loften.RUBRIK)["content"]
    assert "en människa hos Snajp" in text
    for amne in ("avtal", "radering", "registerutdrag"):
        assert amne in text


def test_hjalpen_bar_inte_den_gamla_dataskyddsartikeln():
    """Den lovade mer än koden håller. Hjälpens kund får den raderad vid nästa synk; chatten på
    snajp.se rörs inte."""
    assert GAMLA_DATASKYDDET in {a["title"] for a in SNAJP_KB}
    assert GAMLA_DATASKYDDET not in {a["title"] for a in snajp_hjalp.KB_ARTICLES}
    assert GAMLA_DATASKYDDET in snajp_hjalp.UTESLUTNA_SNAJP_RUBRIKER
    assert GAMLA_DATASKYDDET in snajp_hjalp.forlegade()


def test_samtalsreglerna_svarar_pa_sakerhet_med_tabellen_och_lamnar_resten_vidare():
    block = hjalp_samtal.samtalsblock()
    assert hjalp_loften.RUBRIK in block
    assert "kontrollerar det med en människa hos Snajp" in block


# --- Lagrummen --------------------------------------------------------------------
_LAGRUM = re.compile(
    r"artikel \d+(?:\.\d+)?(?: [a-z]\b)?|skäl \d+|\d+ §|WP260 rev\.01|punkt \d+ och \d+|\(EU\) 2016/679"
)


def _fotkortets_lagrum() -> set[str]:
    """Lagrummen i kortets svenska texter (sv: "..."), inte i kommentarerna."""
    kalla = FOTKORT.read_text(encoding="utf-8")
    svenska = " ".join(re.findall(r'sv: "([^"]*)"', kalla))
    return set(_LAGRUM.findall(svenska))


def test_lagrummen_ar_fotkortets():
    """Samma lagrum i artikeln som i Varför behövs det här?, varken fler eller färre."""
    kortet = _fotkortets_lagrum()
    artikeln = set(_LAGRUM.findall(_artikel(LAGRUMMEN)["content"]))
    assert {"artikel 4.1", "skäl 14", "artikel 14.3 b", "artikel 21.4", "artikel 83.5 b", "9 §", "20 §",
            "WP260 rev.01"} <= kortet, "lagrummen lästes inte ur kortet"
    assert artikeln == kortet, (sorted(kortet - artikeln), sorted(artikeln - kortet))


def test_lagrumsartikeln_bar_fotkortet_och_visar_valet_utan_att_avgora_det():
    artikel = _artikel(LAGRUMMEN)
    assert "components/crm/app/installningar/Fotkort.tsx" in artikel["kallor"]
    assert artikel["noder"] == ("installning:mejl/signatur",)
    text = artikel["content"]
    for ord_ in ("Valet är ert", "personuppgiftsansvariga", "Skriv en egen fot", "Varför behövs det här?",
                 "ingen juridisk rådgivning"):
        assert ord_ in text, ord_
    assert not re.search(r"avråder|bör ni inte|rekommenderar", text, re.I)
