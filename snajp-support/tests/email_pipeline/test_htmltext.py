"""Ett svar som bara har en HTML-del läses in som text, aldrig som kod.

Fallet (Snajp 2026-12-11): ett svar från Outlook i mobilen saknade textdel,
och konversationen visade `<div dir="auto" style="font-family: Aptos …">` i
stället för svaret.
"""

from __future__ import annotations

import email

from app.email_pipeline.connectors import imap
from app.email_pipeline.htmltext import html_till_text, ser_ut_som_html, som_text

_STIL = "font-family: Aptos, Aptos_MSFontService, -apple-system, Roboto, Arial, Helvetica, sans-serif; font-size: 12pt; color: rgb(33, 33, 33);"
OUTLOOK_MOBIL = (
    "<html><head><style>p{margin:0}</style></head><body>"
    f'<div dir="auto" style="{_STIL}">Hej!</div>'
    f'<div dir="auto" style="{_STIL}">Det h&auml;r passar inte oss just nu.</div>'
    f'<div dir="auto" style="{_STIL}"><br></div>'
    f'<div dir="auto" style="{_STIL}">Tack men nej tack :)</div>'
    '<div id="ms-outlook-mobile-body-separator-line" dir="auto"><br></div>'
    '<div dir="auto">Mvh<br>Anna, Exempelbolaget<br><a href="https://www.exempelbolaget.test">www.exempelbolaget.test</a></div>'
    "</body></html>"
)


def test_outlook_i_mobilen_blir_text_med_styckena_kvar():
    text = html_till_text(OUTLOOK_MOBIL)
    assert text == (
        "Hej!\nDet här passar inte oss just nu.\n\nTack men nej tack :)\n\n"
        "Mvh\nAnna, Exempelbolaget\nwww.exempelbolaget.test"
    )
    assert "<" not in text and "font-family" not in text and "margin" not in text


def test_stycken_far_en_tom_rad_emellan_och_aldrig_fler():
    assert html_till_text("<p>Ett</p><p></p><p><br></p><p>Två</p>") == "Ett\n\nTvå"


def test_lankens_adress_foljer_med_nar_texten_inte_sager_den():
    assert html_till_text('<p>Boka <a href="https://boka.exempel.test/tid">här</a>.</p>') == (
        "Boka här (https://boka.exempel.test/tid)."
    )
    # Säger länktexten redan adressen står den en gång.
    assert html_till_text('<a href="https://www.exempel.test/">www.exempel.test</a>') == "www.exempel.test"
    # En bildlänk utan text lämnar ingenting.
    assert html_till_text('<a href="https://x.test"><img src="https://x.test/a.png"></a>') == ""


def test_skript_stilar_och_huvud_syns_aldrig():
    html = "<html><head><title>Rubrik</title><style>a{color:red}</style></head><body><script>x()</script><p>Kvar</p></body></html>"
    assert html_till_text(html) == "Kvar"


def test_vanlig_text_ror_ingen():
    text = "Hej,\n\nSkriv till Anna <anna@exempel.test> om 3 < 5.\n\nMvh"
    assert not ser_ut_som_html(text)
    assert som_text(text) == text


def test_textdel_som_bar_html_lases_ut():
    # Ärendesystem lägger HTML i en del som säger sig vara vanlig text.
    text = '##- Skriv ditt svar ovanför denna rad -##\r\n\r\n<html><body>\r\n<p style="color:black;">Hej,\r\n<br>\r\nTack för ditt mejl.</p></body></html>'
    assert ser_ut_som_html(text)
    assert som_text(text) == "##- Skriv ditt svar ovanför denna rad -##\n\nHej,\nTack för ditt mejl."


def test_imap_laser_ett_mejl_med_bara_html_som_text():
    mejl = email.message_from_bytes(
        b"Content-Type: text/html; charset=utf-8\r\nContent-Transfer-Encoding: 8bit\r\n\r\n" + OUTLOOK_MOBIL.encode("utf-8")
    )
    text = imap._extract_body_text(mejl)
    assert text.startswith("Hej!\nDet här passar inte oss just nu.")
    assert "<div" not in text


def test_imap_laser_html_delen_nar_textdelen_saknas():
    mejl = email.message_from_bytes(
        b'Content-Type: multipart/mixed; boundary="g"\r\n\r\n'
        b"--g\r\nContent-Type: text/html; charset=utf-8\r\n\r\n<div>Rad ett</div><div>Rad tv&aring;</div>\r\n--g--\r\n"
    )
    assert imap._extract_body_text(mejl).strip() == "Rad ett\nRad två"


def test_imap_tar_textdelen_forst():
    mejl = email.message_from_bytes(
        b'Content-Type: multipart/alternative; boundary="g"\r\n\r\n'
        b"--g\r\nContent-Type: text/plain; charset=utf-8\r\n\r\nTextdelen\r\n"
        b"--g\r\nContent-Type: text/html; charset=utf-8\r\n\r\n<p>HTML-delen</p>\r\n--g--\r\n"
    )
    assert imap._extract_body_text(mejl).strip() == "Textdelen"
