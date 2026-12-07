"""Dolda flikar och utfällbara block läses ur HTML:en (P7, tillägg B punkt 3).

Texten i en flik som inte är vald och i ett block som inte är utfällt finns i
sidan fast den inte syns. Förut ströks allt med `hidden` eller
`aria-hidden="true"`, och alla knappar, så en tjänstesida med flikar gav bara
den första fliken och en FAQ med utfällbara block gav svar utan frågor (eller
ingenting). Bara igenkännbara flikar och block läses: dolda menyer, kakrutor,
modaler och fällor för robotar stryks som förut.
"""

from __future__ import annotations

import pytest

from app import kb_skanning as ks

URL = "https://www.nordvaxel-exempel.se/tjanster"


def _text(kropp: str) -> str:
    return ks.html_till_text(f"<html><body><main>{kropp}</main></body></html>", URL).text


def test_en_dold_flikpanel_lases():
    text = _text(
        """
        <div role="tablist">
          <button role="tab" aria-selected="true" aria-controls="p1" id="t1">Mobil växel</button>
          <button role="tab" aria-selected="false" aria-controls="p2" id="t2">Fast telefoni</button>
        </div>
        <div role="tabpanel" id="p1" aria-labelledby="t1"><p>Växeln ligger i mobilen.</p></div>
        <div role="tabpanel" id="p2" aria-labelledby="t2" hidden><p>Bordstelefoner för receptionen.</p></div>
        """
    )
    assert "Växeln ligger i mobilen." in text
    assert "Bordstelefoner för receptionen." in text
    # Flikarnas namn står kvar som rubriker.
    assert "# Mobil växel" in text and "# Fast telefoni" in text


def test_en_dold_flik_lases_pa_flikens_egna_kannetecken_inte_pa_klassnamnet():
    """Bootstrap och Elementor som de skriver sina flikar: panelen pekar på
    sin flik (aria-labelledby), eller fliken pekar på panelen."""
    text = _text(
        '<button class="nav-link" id="upph-tab" data-bs-toggle="tab" data-bs-target="#upph" role="tab">Upphandling</button>'
        '<div class="tab-pane fade" id="upph" aria-labelledby="upph-tab" aria-hidden="true">'
        "<p>Upphandling: vi jämför operatörerna åt er.</p></div>"
        '<div class="elementor-tab-title" id="elementor-tab-title-1" role="tab" aria-controls="elementor-tab-content-1">Support</div>'
        '<div class="elementor-tab-content" id="elementor-tab-content-1" role="tabpanel" '
        'aria-labelledby="elementor-tab-title-1" hidden="hidden"><p>Support på svenska alla vardagar.</p></div>'
        '<div role="tabpanel" style="display: none"><p>Bordstelefoner för receptionen.</p></div>'
        '<div class="d-none" id="svar-3"><p>Ingen startavgift.</p></div><button aria-controls="svar-3">Startavgift?</button>'
    )
    for last in ("Upphandling: vi jämför operatörerna åt er.", "Support på svenska alla vardagar.",
                 "Bordstelefoner för receptionen.", "Ingen startavgift."):
        assert last in text, last


@pytest.mark.parametrize(
    "dolt",
    [
        '<div style="display:none">Vi har över 9000 kunder och är störst i hela Norden.</div>',
        '<div style="color:red; DISPLAY : none ;">Vi har över 9000 kunder och är störst i hela Norden.</div>',
        '<div style="visibility:hidden">Vi har över 9000 kunder och är störst i hela Norden.</div>',
        '<p class="d-none">Vi har över 9000 kunder och är störst i hela Norden.</p>',
        '<span class="sr-only">Vi har över 9000 kunder och är störst i hela Norden.</span>',
        '<span class="visually-hidden">Vi har över 9000 kunder och är störst i hela Norden.</span>',
        '<span class="screen-reader-text">Vi har över 9000 kunder och är störst i hela Norden.</span>',
        '<div class="hidden">Vi har över 9000 kunder och är störst i hela Norden.</div>',
        '<div class="invisible">Vi har över 9000 kunder och är störst i hela Norden.</div>',
        # Ett klassnamn med panel, tab eller toggle gör ingen flik (granskningen 2.3).
        '<div hidden class="admin-panel">Vi har över 9000 kunder och är störst i hela Norden.</div>',
        '<div hidden class="tab-wrapper">Vi har över 9000 kunder och är störst i hela Norden.</div>',
        '<div aria-hidden="true" class="toggle-box faq">Vi har över 9000 kunder och är störst i hela Norden.</div>',
        '<div class="tab-pane" style="display:none">Vi har över 9000 kunder och är störst i hela Norden.</div>',
        '<section hidden role="region">Vi har över 9000 kunder och är störst i hela Norden.</section>',
        # aria-labelledby mot något som inte är en flik.
        '<h2 id="rubrik">Internt</h2><div hidden aria-labelledby="rubrik">Vi har över 9000 kunder och är störst i hela Norden.</div>',
    ],
)
def test_dold_text_som_inte_ar_en_flik_eller_ett_utfallbart_block_stryks(dolt):
    text = _text(f"<p>Vi är ett litet bolag i Umeå.</p>{dolt}")
    assert "9000" not in text, text
    assert "Vi är ett litet bolag i Umeå." in text


def test_en_klass_som_bara_doljer_pa_sma_skarmar_stryks_inte():
    """`hidden md:block` (Tailwind) och `d-none d-lg-block` (Bootstrap) syns på
    en vanlig skärm. De är inte dold text."""
    text = _text(
        '<div class="hidden md:block">Vi finns i Umeå och Skellefteå.</div>'
        '<div class="d-none d-lg-block">Öppet alla vardagar.</div>'
        '<p class="hidden-xs">Ring oss gärna.</p>'
    )
    for synlig in ("Vi finns i Umeå och Skellefteå.", "Öppet alla vardagar.", "Ring oss gärna."):
        assert synlig in text, synlig


def test_dold_text_gar_inte_att_citera():
    sida = ks.html_till_text(
        "<html><body><main><h1>Om oss</h1><p>Vi är ett litet bolag i Umeå som hjälper företag med telefoni.</p>"
        '<p class="d-none">Intern notering: marginalen på mobil växel är 70 procent hos oss.</p>'
        "</main></body></html>",
        URL,
    )
    citat = "Intern notering: marginalen på mobil växel är 70 procent hos oss."
    faktum, skal = ks._sanera_faktum(
        {"source_url": sida.url, "produkt": "", "slag": "bevis", "text": citat, "citat": citat}, {sida.url: sida}
    )
    assert faktum is None and skal == "citatet står inte på sidan"


def test_ett_dolt_block_som_en_knapp_pekar_pa_lases():
    text = _text(
        '<button aria-expanded="false" aria-controls="svar-1">Vad kostar det?</button>'
        '<div id="svar-1" hidden><p>Från 149 kr per användare och månad.</p></div>'
        '<a data-bs-toggle="collapse" data-bs-target="#svar-2">Hur lång är bindningstiden?</a>'
        '<div id="svar-2" aria-hidden="true"><p>Ingen bindningstid.</p></div>'
    )
    rader = text.splitlines()
    assert rader.index("# Vad kostar det?") + 1 == rader.index("Från 149 kr per användare och månad.")
    assert "Ingen bindningstid." in text


def test_details_och_summary_ger_fragan_som_rubrik_over_svaret():
    text = _text(
        "<details><summary>Kan vi behålla våra nummer?</summary><p>Ja, vi flyttar numren åt er.</p></details>"
    )
    rader = text.splitlines()
    assert rader == ["# Kan vi behålla våra nummer?", "Ja, vi flyttar numren åt er."]


def test_dolda_menyer_kakrutor_modaler_och_fallor_stryks_som_forut():
    text = _text(
        """
        <p>Synlig text om företaget.</p>
        <div class="cookie-consent" hidden><p>Vi använder kakor.</p></div>
        <div class="mobile-menu" aria-hidden="true"><a href="/priser">Priser i menyn</a></div>
        <div class="modal tab-pane" aria-hidden="true"><p>Nyhetsbrev i en ruta.</p></div>
        <div hidden><p>Fälla för robotar.</p></div>
        <span aria-hidden="true">Dekoration</span>
        <div id="svar-9" hidden class="newsletter"><p>Prenumerera.</p></div>
        <button aria-controls="svar-9">Öppna</button>
        <button type="submit">Skicka formuläret</button>
        """
    )
    assert text.splitlines()[0] == "Synlig text om företaget."
    for struket in ("kakor", "Priser i menyn", "Nyhetsbrev", "Fälla", "Dekoration", "Prenumerera", "Skicka formuläret"):
        assert struket not in text, struket


def test_en_menyknapp_i_sidhuvudet_blir_ingen_rubrik():
    sida = ks.html_till_text(
        '<html><body><header><button aria-expanded="false" aria-controls="meny">Meny</button>'
        '<div id="meny" hidden><a href="/tjanster">Tjänster</a></div></header>'
        "<main><h1>Tjänster</h1><p>Vi levererar telefoni till företag.</p></main></body></html>",
        URL,
    )
    assert "Meny" not in sida.text
    assert sida.text.splitlines() == ["# Tjänster", "Vi levererar telefoni till företag."]
    # Länkarna samlas ändå in, som förut.
    assert (URL, "Tjänster") in sida.lankar


def test_synlig_text_lases_som_forut():
    text = _text("<h2>Om oss</h2><p>Vi finns i Umeå.</p><ul><li>Snabb leverans</li></ul>")
    assert text.splitlines() == ["# Om oss", "Vi finns i Umeå.", "- Snabb leverans"]
