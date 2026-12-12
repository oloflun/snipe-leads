"""Kundens egen fot med många slags inmatning (Anton 2026-12-11: "se till att
det verkligen fungerar med olika inmatningar och format").

Varje kombination går hela kedjan, så som ett utkast gör:

    det kunden skrev → egen_fot.normalisera → utskicksfot.bygg_fot (textdelen)
      → sändspärrens regel 1, 2 och 4 → signatur.bygg_html (det mottagaren ser)
      → egen_fot.ny_text (fotbytet i osända utkast) → provmejlets provlänk

Det som prövas är att foten ALLTID bär de två länkarna en gång var, med
kundens text, att ingenting kunden skrev tolkas som kod eller som en länk till
avregistreringen, och att bytet i utkasten är stabilt (samma fot igen ger samma
text, och utkastets egen avregistreringslänk står kvar).
"""

from __future__ import annotations

import html as _html
import itertools
from datetime import datetime, timezone

import pytest

from app.leads import egen_fot, utskicksfot
from app.leads.send_guard import Avsandare, Utskick, _regel_1_avsandaridentifikation, _regel_2_avregistrering, _regel_4_personuppgiftsflagga
from app.leads.signatur import bygg_html, dela_utkast, med_aktuell_signatur

NAMN = "Buddy AB"
LANK = "https://snajp.se/a/abcdefghijklmnop"

#: Tecken som inte går att skriva läsbart i en källfil.
RADSEP, STYCKESEP, NASTA_RAD = chr(0x2028), chr(0x2029), chr(0x85)
NOLLBREDD, HART_BLANK = chr(0x200B), chr(0xA0)

#: Fotens rader, så som de kan komma ur ett formulär, ett Word-dokument eller en inklistring.
TEXTER = {
    "vanlig": "Buddy AB, org.nr 556679-8848",
    "windows_och_tabbar": "BUDDY   AB\r\n\r\nStigbergstorget 1,\t41463 Göteborg\r\n",
    "html_och_citat": "Buddy AB <b>fet</b> & \"citat\" 'apostrof' <script>alert(1)</script>",
    "tecken": "Buddy AB 🙂 – tankstreck, é, ü, 日本語",
    "rad_med_adress_sist": "Buddy AB\nLäs mer: https://www.buddy.se/om-oss",
    "rad_som_ar_en_adress": "https://www.buddy.se\nBuddy AB",
    "avgransare_i_texten": "Buddy AB\n--\n -- \n---\nTel: 031-30 00 400",
    "word_radbrytningar": f"Buddy AB{RADSEP}Rad två{NASTA_RAD}Rad tre{STYCKESEP}Rad fyra",
    "osynliga_tecken": f"Buddy{HART_BLANK}AB{NOLLBREDD}, org.nr 556679-8848",
    "kolon_och_mejl": "Buddy AB\nKontakt: info@buddy.se, tel. 031-30 00 400",
    "adress_med_a_i_sokvagen": "Buddy AB\nhttps://buddy.se/a/b",
    "sex_rader": "Buddy AB\nRad 2\nRad 3\nRad 4\nRad 5\nRad 6",
    "tom_med_namnet_i_lanken": "",
}
POLICYTEXTER = [
    "Så behandlar Buddy AB personuppgifter",
    "Buddy AB:s integritetspolicy:",
    "Personuppgifter & GDPR <läs mer> hos Buddy AB",
    "  Policy\tför  personuppgifter\r\n(Buddy AB)  ",
]
AVREGISTRERINGSTEXTER = [
    "Vill du inte få fler mejl från mig",
    "Avregistrera",
    "Slipp fler mejl?",
    "Avsluta: klicka här",
    "Vill du inte ha fler mejl? Klicka här",
    "Nej tack 🙅 <inga> fler & mejl",
]
POLICYADRESSER = [
    "https://www.buddy.se/personuppgiftspolicy/",
    "https://buddy.se/gdpr?lang=sv&x=1#rubrik",
    # Adressen säger inte att det är en policy: då bär länktexten ordet (alla ovan gör det).
    "https://exempel.se/om-oss",
]

KOMBINATIONER = [
    pytest.param(text, p, a, url, id=f"{namn}-{pi}-{ai}-{ui}")
    for (namn, text), (pi, p), (ai, a), (ui, url) in itertools.product(
        TEXTER.items(), enumerate(POLICYTEXTER), enumerate(AVREGISTRERINGSTEXTER), enumerate(POLICYADRESSER)
    )
    # Hela produkten är 936 fall; var tredje räcker för att varje värde ska möta varje annat flera gånger.
    if (pi + ai + ui + len(namn)) % 3 == 0
]


def _underlag(egen: dict | None, policy_url: str) -> dict:
    return {
        "foretagsnamn": NAMN, "orgnr": "556679-8848", "postadress": "Stigbergstorget 1, 41463 Göteborg",
        "kontakt_epost": "", "policy_url": policy_url, "jag": True, "minimal": False, "egen": egen,
    }


def _guard(text: str) -> list:
    kw = {
        "avsandare": Avsandare(foretagsnamn=NAMN, orgnr="556679-8848", postadress="", minimal_fot=True),
        "utskick": Utskick(mottagare="anna.andersson@bolaget.se", amne="Hej", brodtext=text, foretagsnyckel="x", personlig_adress=True),
        "historik": None, "nu": datetime(2026, 12, 11, 9, tzinfo=timezone.utc),
    }
    return [r(**kw) for r in (_regel_1_avsandaridentifikation, _regel_2_avregistrering, _regel_4_personuppgiftsflagga)]


@pytest.mark.parametrize(("text", "policytext", "avregistreringstext", "policy_url"), KOMBINATIONER)
def test_hela_kedjan_haller_for_varje_inmatning(text, policytext, avregistreringstext, policy_url):
    delar = egen_fot.normalisera(
        {"text": text, "policytext": policytext, "avregistreringstext": avregistreringstext},
        foretagsnamn=NAMN, policy_url=policy_url,
    )
    # Det sparade är rent: inga styrtecken, inga tomma rader, aldrig fotens avgränsare som egen rad.
    for varde in delar.values():
        assert all(ord(c) >= 32 or c == "\n" for c in varde), repr(varde)
    assert all(rad.strip() and rad.replace(" ", "").strip("-") for rad in delar["text"].split("\n") if delar["text"])
    assert "\n" not in delar["policytext"] and "\n" not in delar["avregistreringstext"]
    # Att spara det sparade igen ändrar ingenting.
    assert egen_fot.normalisera(delar, foretagsnamn=NAMN, policy_url=policy_url) == delar

    for sprak in ("sv", "en"):
        fot = utskicksfot.bygg_fot(**_underlag(delar, policy_url), lank=LANK, sprak=sprak)
        rader = fot.split("\n")
        lank = LANK + ("?l=en" if sprak == "en" else "")
        # Textdelen: avgränsaren först och bara där, och de två länkarna sist, i den ordningen.
        assert rader[0] == "--" and "--" not in rader[1:]
        assert rader[-2] == f"{delar['policytext']}: {policy_url}"
        assert rader[-1] == f"{delar['avregistreringstext']}: {lank}"
        assert fot.count(LANK) == 1 and fot.count(policy_url) == 1

        body = f"Hej Anna!\n\nVänliga hälsningar,\n\n{fot}"
        # Sändspärren släpper mejlet: avsändaren syns, båda länkarna känns igen.
        assert _guard(body) == [None, None, None]
        assert utskicksfot.har_fot(body)
        assert utskicksfot.byt_fot(body, fot=fot) == body

        # Det mottagaren ser: varje länk en gång, med kundens text, och ingenting kunden skrev är kod.
        html = bygg_html(body, None)
        fotblock = html[html.index("font-size:11px"):]
        assert fotblock.count(f'href="{_html.escape(lank, quote=True)}"') == 1
        assert fotblock.count(f'href="{_html.escape(policy_url, quote=True)}"') == 1
        assert f'>{_html.escape(delar["policytext"])}</a>' in fotblock
        # Ordagrant, också "…? Klicka här": bara Snajps egna rader förkortas till frågan.
        assert f'>{_html.escape(delar["avregistreringstext"])}</a>' in fotblock
        assert "<script>" not in html and "<b>fet</b>" not in html
        for rad in delar["text"].split("\n") if delar["text"] else []:
            if not rad.startswith("http") and "http" not in rad:
                assert _html.escape(rad).replace("org.nr", "org.&#8203;nr") in fotblock, rad

        # Fotbytet i osända utkast: samma val ger samma text, utkastets egen länk står kvar.
        underlag = _underlag(delar, policy_url)
        assert egen_fot.ny_text(body, underlag, mottagare="anna.andersson@bolaget.se", kontakt_kalla=None) == body
        # Till standardfoten och tillbaka: länken och språket överlever båda bytena.
        standard = egen_fot.ny_text(body, _underlag(None, policy_url), mottagare="anna.andersson@bolaget.se", kontakt_kalla=None)
        assert standard != body and standard.rstrip().endswith(lank) and "personuppgiftsansvarig" in standard
        assert egen_fot.ny_text(standard, underlag, mottagare="anna.andersson@bolaget.se", kontakt_kalla=None) == body

        # Provmejlet: bara avregistreringslänken byts mot provlänken.
        prov = utskicksfot.med_provlank(body, "https://snajp.se")
        assert LANK not in prov and "https://snajp.se/a/prov" in prov and policy_url in prov

        # Signaturbytet rör inte foten.
        sig = {"namn": "Henrik Jalvin", "titel": "co-founder Buddy AB"}
        med_sig = med_aktuell_signatur(body, sig, halsning="Vänliga hälsningar,")
        assert med_sig.endswith(fot) and dela_utkast(med_sig, sig)[1].endswith(fot)


@pytest.mark.parametrize(
    ("over", "kod"),
    [
        ({"text": "Rad\n" * 7 + "Buddy AB"}, "text_lang"),
        ({"text": "Buddy AB " + "x" * 200}, "text_lang"),
        ({"policytext": NOLLBREDD + " \t"}, "lanktext_tom"),
        ({"policytext": "Se HTTPS://buddy.se/policy"}, "lanktext_adress"),
        ({"avregistreringstext": "a" * 121}, "lanktext_lang"),
        ({"text": f"Buddy AB\nSluta: {LANK}"}, "text_lank"),
        ({"text": "Buddy AB\nhttps://exempel.se/unsubscribe/123"}, "text_lank"),
        # Namnet skrivet isär eller förkortat är inte företagsnamnet.
        ({"text": "Buddy", "policytext": "Policy för personuppgifter"}, "foretagsnamn_saknas"),
        ({"text": "B u d d y AB", "policytext": "Policy för personuppgifter"}, "foretagsnamn_saknas"),
    ],
)
def test_det_som_inte_gar_sagas_tydligt(over, kod):
    grund = {"text": "Buddy AB", "policytext": "Så behandlar Buddy AB personuppgifter", "avregistreringstext": "Avregistrera"}
    with pytest.raises(egen_fot.EgenFotFel) as fel:
        egen_fot.normalisera({**grund, **over}, foretagsnamn=NAMN, policy_url=POLICYADRESSER[0])
    assert fel.value.kod == kod
    # Beskedet går att läsa på båda språken och bär ingen kod eller mall som inte fyllts i.
    for besked in (fel.value.sv, fel.value.en):
        assert len(besked) > 20 and "{" not in besked and besked.strip().endswith((".", '".'))


@pytest.mark.parametrize("publik_adress", ["", "https://snajp.se", "https://web-development.example"])
def test_en_egen_avregistreringslank_nekas_i_varje_miljo(monkeypatch, publik_adress):
    """Provet mot development 2026-12-11: raden släpptes igenom där, eftersom spärrens kontroll
    bara godtar den publika adressens värd och development har en annan än länken. Regeln får
    inte bero på miljön."""
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "publik_bas_url", publik_adress)
    grund = {"policytext": "Integritetspolicy", "avregistreringstext": "Avregistrera"}
    for rad in (f"Sluta: {LANK}", "https://annan.example/a/abcdefghijklmnop", "Sluta här https://exempel.se/avregistrera/abc", "https://exempel.se/unsubscribe"):
        with pytest.raises(egen_fot.EgenFotFel) as fel:
            egen_fot.normalisera({**grund, "text": f"Buddy AB\n{rad}"}, foretagsnamn=NAMN, policy_url=POLICYADRESSER[0])
        assert fel.value.kod == "text_lank", rad
    # En vanlig adress med /a/ i sökvägen är ingen avregistreringslänk och får stå.
    ok = egen_fot.normalisera({**grund, "text": "Buddy AB\nhttps://buddy.se/a/erbjudande"}, foretagsnamn=NAMN, policy_url=POLICYADRESSER[0])
    assert "https://buddy.se/a/erbjudande" in ok["text"]


@pytest.mark.parametrize("skrivet", ["buddy ab", "BUDDY AB", "Buddy  AB", f"Buddy{HART_BLANK}AB", "Hälsningar från Buddy AB!"])
def test_foretagsnamnet_kanns_igen_hur_det_an_ar_skrivet(skrivet):
    delar = egen_fot.normalisera(
        {"text": skrivet, "policytext": "Policy för personuppgifter", "avregistreringstext": "Avregistrera"},
        foretagsnamn=NAMN, policy_url=POLICYADRESSER[0],
    )
    fot = utskicksfot.bygg_fot(**_underlag(delar, POLICYADRESSER[0]), lank=LANK)
    assert _guard(f"Hej!\n\n{fot}") == [None, None, None]


def test_en_adress_i_kundens_rader_tas_aldrig_for_avregistreringslanken():
    """Fotbytet läser utkastets länk ur fotens SISTA rad. En adress med /a/ i
    sökvägen i kundens egna rader hade annars blivit avregistreringslänk i
    varje utkast vid nästa byte."""
    delar = egen_fot.normalisera(
        {"text": "Buddy AB\nhttps://buddy.se/a/erbjudande\nLäs mer: https://buddy.se/a/abcdefgh", "policytext": "Policy för personuppgifter", "avregistreringstext": "Avregistrera"},
        foretagsnamn=NAMN, policy_url=POLICYADRESSER[0],
    )
    underlag = _underlag(delar, POLICYADRESSER[0])
    body = "Hej!\n\n" + utskicksfot.bygg_fot(**underlag, lank=LANK, sprak="en")
    standard = egen_fot.ny_text(body, _underlag(None, POLICYADRESSER[0]), mottagare="info@bolaget.se", kontakt_kalla=None)
    assert standard.rstrip().endswith(f"{LANK}?l=en") and "buddy.se/a/" not in standard
    assert egen_fot.ny_text(standard, underlag, mottagare="info@bolaget.se", kontakt_kalla=None) == body


def test_ett_utkast_utan_fot_eller_utan_avregistreringslank_rors_inte():
    underlag = _underlag(None, POLICYADRESSER[0])
    for body in ("Hej!", "Hej!\n\n--\nBuddy AB", "Hej!\n\n--\nBuddy AB\nLäs mer: https://buddy.se/om-oss"):
        assert egen_fot.ny_text(body, underlag, mottagare="info@bolaget.se", kontakt_kalla=None) is None
