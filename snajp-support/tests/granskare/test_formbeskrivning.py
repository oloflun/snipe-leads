"""Formbeskrivningen (den autonoma supportagenten, uppgift 3.5).

Planens prov: ett mejl med bara en HTML-del beskrivs som det, utan en rad av texten.

Och det runt omkring: brytaren, ett objekt med nästlade listor, ett med binärt innehåll och
ett med en nyckel som själv är data (en mejladress, ett id, ett namn som nyckel): formen står
kvar, men nyckeln följer inte med. Beskrivningen går till Claude-sidan, så varje prov letar
också efter originalets värden i hela den utskrivna beskrivningen.

Alla namn och värden är påhittade och valda för att inte kunna uppstå av en slump i
beskrivningens egna ord.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from email.message import EmailMessage
from email.parser import BytesParser
from email import policy
from types import SimpleNamespace

import pytest

from app.granskare import formbeskrivning as fb
from app.granskare.session import GranskareAv

HTML_RADER = [
    "<html><body>",
    "<p>Hej Lena Grönkvist, fakturan från Kvarnbäcksvägen är betald.</p>",
    "<p>Ring mig på 070-555 12 34 efter lunch.</p>",
    "<a href=\"https://gronkvist-rormokeri.se/kontakt\">Grönkvist Rörmokeri</a>",
    "</body></html>",
]
ORD_I_MEJLET = ("Lena", "Grönkvist", "Kvarnbäcksvägen", "fakturan", "lunch", "555", "gronkvist",
                "Rörmokeri", "betald")


def _pa(**extra) -> SimpleNamespace:
    return SimpleNamespace(**{"granskare_pa": True, **extra})


def _text(beskrivning) -> str:
    return json.dumps(beskrivning, ensure_ascii=False)


def _bara_html() -> EmailMessage:
    mejl = EmailMessage()
    mejl["From"] = "Lena Grönkvist <lena.gronkvist@gronkvist-rormokeri.se>"
    mejl["To"] = "support@prov-mottagare.example"
    mejl["Subject"] = "Fakturan från Kvarnbäcksvägen"
    mejl["X-Kund-Lena"] = "Grönkvist"
    mejl.set_content("\n".join(HTML_RADER), subtype="html")
    return mejl


def _leta(text: str, ord_) -> list[str]:
    return [o for o in ord_ if o.lower() in text.lower()]


# -- brytaren ---------------------------------------------------------------------------------


def test_brytaren_av_ger_ingen_beskrivning():
    with pytest.raises(GranskareAv):
        fb.beskriv({"a": 1}, settings=SimpleNamespace(granskare_pa=False))


# -- planens prov: ett mejl med bara en HTML-del ---------------------------------------------


@pytest.mark.parametrize("som", ["objekt", "rader"])
def test_mejl_med_bara_html_beskrivs_som_det_utan_en_rad_av_texten(som):
    mejl = _bara_html()
    if som == "rader":
        mejl = BytesParser(policy=policy.default).parsebytes(bytes(mejl))
    beskrivning = fb.beskriv(mejl, settings=_pa())
    text = _text(beskrivning)

    assert beskrivning["typ"] == "mejl"
    assert beskrivning["innehallstyp"] == "text/html"
    assert beskrivning["flerdelat"] is False
    assert beskrivning["delar_per_typ"] == {"text/html": 1}
    assert "text/plain" not in text
    innehall = beskrivning["innehall"]
    assert innehall["typ"] == "text"
    assert innehall["form"] == "html"
    assert innehall["rader"] == len(HTML_RADER)
    assert innehall["langd"] >= sum(len(r) for r in HTML_RADER)

    # Ingen rad av texten, inget ord ur den, ur ämnesraden eller ur adresserna.
    for rad in HTML_RADER:
        assert rad not in text
    assert _leta(text, ORD_I_MEJLET) == []
    assert "prov-mottagare" not in text
    # Rubrikernas namn är formen och står kvar. Deras värden gör det inte.
    namn = [r["namn"] for r in beskrivning["rubriker"]]
    assert {"From", "To", "Subject", "Content-Type"} <= set(namn)
    # En rubrik vars namn bär data följer inte med med sitt namn, bara som en räknad rubrik.
    assert "X-Kund-Lena" not in namn
    assert beskrivning["rubriker_utan_namn"] == 1


def test_flerdelat_mejl_skiljer_sig_fran_bara_html():
    mejl = EmailMessage()
    mejl["Subject"] = "Fakturan från Kvarnbäcksvägen"
    mejl.set_content("Hej Lena Grönkvist, fakturan är betald.")
    mejl.add_alternative("\n".join(HTML_RADER), subtype="html")
    mejl.add_attachment(b"%PDF-1.7 Gr\xc3\xb6nkvist faktura", maintype="application", subtype="pdf",
                        filename="faktura-gronkvist.pdf")
    beskrivning = fb.beskriv(mejl, settings=_pa())
    text = _text(beskrivning)

    assert beskrivning["flerdelat"] is True
    assert beskrivning["delar_per_typ"] == {"text/plain": 1, "text/html": 1, "application/pdf": 1}
    bilaga = [d for d in beskrivning["delar"] if d["innehallstyp"] == "application/pdf"][0]
    assert bilaga["bilaga"] is True and bilaga["har_filnamn"] is True
    assert bilaga["innehall"]["typ"] == "binar" and bilaga["innehall"]["format"] == "pdf"
    assert bilaga["innehall"]["langd"] == len(b"%PDF-1.7 Gr\xc3\xb6nkvist faktura")
    assert _leta(text, ORD_I_MEJLET + ("faktura-",)) == []


def test_pahittad_innehallstyp_och_teckenkodning_folj_inte_med():
    """Avsändaren skriver innehållstypen och teckenkodningen själv: bara en känd stavning står kvar."""
    mejl = EmailMessage()
    mejl["Content-Type"] = 'application/x-lena.gronkvist; charset="kvarnback-5566778899"'
    mejl.set_payload(b"%PDF-1.7")
    beskrivning = fb.beskriv(mejl, settings=_pa())
    assert beskrivning["innehallstyp"] == "application/annan"
    assert beskrivning["teckenkodning"] == "okand"
    assert beskrivning["delar_per_typ"] == {"application/annan": 1}
    assert _leta(_text(beskrivning), ("lena", "gronkvist", "kvarnback", "5566778899")) == []

    kand = EmailMessage()
    kand["Content-Type"] = 'text/plain; charset="ISO-8859-1"'
    kand.set_payload("Hej".encode("latin-1"))
    beskrivning = fb.beskriv(kand, settings=_pa())
    assert beskrivning["innehallstyp"] == "text/plain"
    assert beskrivning["teckenkodning"] == "iso8859-1"

    okand_huvudtyp = EmailMessage()
    okand_huvudtyp["Content-Type"] = "gronkvist/faktura"
    okand_huvudtyp.set_payload(b"x")
    assert fb.beskriv(okand_huvudtyp, settings=_pa())["innehallstyp"] == "okand"


def test_mejl_lagrat_som_rad_med_bara_html():
    """Samma mejl som backenden sparat det, i en rad: formen syns i fälten."""
    rad = {"id": "3f2b8c1e-9d4a-4e6b-8a1f-2c3d4e5f6a7b", "body_text": None, "body_html": "\n".join(HTML_RADER),
           "subject": "Fakturan från Kvarnbäcksvägen", "received_at": datetime(2026, 11, 29, tzinfo=timezone.utc)}
    beskrivning = fb.beskriv(rad, settings=_pa())
    falt = beskrivning["falt"]
    assert falt["body_text"] == {"typ": "null"}
    assert falt["body_html"]["form"] == "html" and falt["body_html"]["rader"] == len(HTML_RADER)
    assert falt["id"]["form"] == "uuid"
    assert falt["received_at"] == {"typ": "tidpunkt"}
    text = _text(beskrivning)
    assert _leta(text, ORD_I_MEJLET + ("3f2b8c1e",)) == []


# -- nästlade listor --------------------------------------------------------------------------


def test_nastlade_listor_behaller_antal_och_djup_utan_varden():
    objekt = {"rader": [[1, 2, [3.5, "Grönkvist"]], [], [[["lena.gronkvist@gronkvist.se"]]]],
              "taggar": ["stamkund"] * 120}
    beskrivning = fb.beskriv(objekt, settings=_pa())
    rader = beskrivning["falt"]["rader"]
    assert rader["typ"] == "lista" and rader["antal"] == 3
    forsta, andra, tredje = rader["delar"]
    assert forsta["antal"] == 3
    assert [d["typ"] for d in forsta["delar"]] == ["heltal", "heltal", "lista"]
    assert forsta["delar"][2]["delar"] == [{"typ": "flyttal"}, {"typ": "text", "langd": 9, "rader": 1,
                                                                "form": "text"}]
    assert andra == {"typ": "lista", "antal": 0, "delar": []}
    djupast = tredje["delar"][0]["delar"][0]["delar"][0]
    assert djupast["form"] == "epost" and djupast["langd"] == len("lena.gronkvist@gronkvist.se")

    taggar = beskrivning["falt"]["taggar"]
    assert taggar["antal"] == 120 and len(taggar["delar"]) == fb.TAK_DELAR and taggar["kapad"] is True

    text = _text(beskrivning)
    assert _leta(text, ("Grönkvist", "lena", "gronkvist", "stamkund", "3.5")) == []


def test_djupet_har_ett_tak():
    objekt: list = []
    nu = objekt
    for _ in range(fb.MAX_DJUP + 10):
        ny: list = []
        nu.append(ny)
        nu = ny
    beskrivning = fb.beskriv(objekt, settings=_pa())
    assert '"for_djupt"' in _text(beskrivning)


# -- binärt innehåll --------------------------------------------------------------------------


@pytest.mark.parametrize("varde,format_", [
    (b"\x89PNG\r\n\x1a\n" + b"Gronkvist" * 10, "png"),
    (bytearray(b"%PDF-1.4 Gronkvist"), "pdf"),
    (memoryview(b"\x1f\x8bGronkvist"), "gzip"),
    (b"PK\x03\x04Gronkvist", "zip"),
    (b"\xff\xd8\xffGronkvist", "jpeg"),
    (b"Lena Gronkvist ringer", "text"),
    (b"\xc3\x28Gronkvist\xff", "okant"),
])
def test_binart_innehall_ger_langd_och_format_aldrig_bytes(varde, format_):
    beskrivning = fb.beskriv({"bilaga": varde}, settings=_pa())
    falt = beskrivning["falt"]["bilaga"]
    assert falt == {"typ": "binar", "langd": len(bytes(varde)), "format": format_}
    text = _text(beskrivning)
    assert _leta(text, ("Gronkvist", "Lena", "ringer")) == []


# -- en nyckel som själv är data --------------------------------------------------------------


def test_nyckel_som_ar_data_folj_inte_med():
    objekt = {
        "kund_id": 48113,
        "lena.gronkvist@gronkvist-rormokeri.se": {"oppnade": 3, "senast": "2026-11-29"},
        "3f2b8c1e-9d4a-4e6b-8a1f-2c3d4e5f6a7b": True,
        "a3f2b8c1-9d4a-4e6b-8a1f-2c3d4e5f6a7b": False,
        "Lena Grönkvist": "VD",
        "+46705551234": None,
        "2026-11-29": [1],
        "kund5566778899": "x",
        "f3a9c2e7b1d4a6e8c0": 1,
    }
    beskrivning = fb.beskriv(objekt, settings=_pa())
    text = _text(beskrivning)

    assert list(beskrivning["falt"]) == ["kund_id"]
    assert beskrivning["antal"] == len(objekt)
    datanycklar = beskrivning["datanycklar"]
    assert len(datanycklar) == len(objekt) - 1
    forsta = datanycklar[0]
    assert forsta["nyckel"] == {"typ": "text", "langd": len("lena.gronkvist@gronkvist-rormokeri.se"), "rader": 1,
                                "form": "epost"}
    assert forsta["varde"]["falt"]["senast"]["form"] == "datum"
    assert [d["nyckel"]["form"] for d in datanycklar][1:4] == ["uuid", "uuid", "text"]

    assert _leta(text, ("lena", "gronkvist", "Grönkvist", "3f2b8c1e", "a3f2b8c1", "46705551234",
                        "2026-11-29", "5566778899", "f3a9c2e7", "VD")) == []


def test_lista_av_objekt_med_samma_datanyckel_ger_samma_form():
    rader = [{"lena@gronkvist.se": 1}, {"per@gronkvist.se": 2}]
    beskrivning = fb.beskriv(rader, settings=_pa())
    a, b = beskrivning["delar"]
    assert a["datanycklar"][0]["nyckel"]["form"] == b["datanycklar"][0]["nyckel"]["form"] == "epost"
    assert "gronkvist" not in _text(beskrivning)


# -- typerna ----------------------------------------------------------------------------------


def test_varje_typ_ger_bara_sin_form():
    from decimal import Decimal
    from uuid import UUID

    objekt = {"a": None, "b": True, "c": 0, "d": -4737, "e": 1.5, "f": Decimal("4812.35"),
              "g": UUID("3f2b8c1e-9d4a-4e6b-8a1f-2c3d4e5f6a7b"), "h": {"x", "y"}, "i": ("p", 2),
              "j": "", "k": "https://gronkvist.se/a", "l": "2026-11-29T14:22:51+00:00", "m": "556677",
              "n": '{"lena": 1}', "o": object()}
    falt = fb.beskriv(objekt, settings=_pa())["falt"]
    assert falt["a"] == {"typ": "null"}
    assert falt["b"] == {"typ": "bool"}
    assert falt["c"] == {"typ": "heltal"} and falt["d"] == {"typ": "heltal"}
    assert falt["e"] == {"typ": "flyttal"}
    assert falt["f"] == {"typ": "decimaltal"}
    assert falt["g"] == {"typ": "uuid"}
    assert falt["h"]["typ"] == "mangd" and falt["h"]["antal"] == 2
    assert falt["i"]["typ"] == "lista" and falt["i"]["antal"] == 2
    assert falt["j"] == {"typ": "text", "langd": 0, "rader": 0, "form": "tom"}
    assert falt["k"]["form"] == "url"
    assert falt["l"]["form"] == "tidpunkt"
    assert falt["m"]["form"] == "siffror"
    assert falt["n"]["form"] == "json"
    assert falt["o"] == {"typ": "okand", "klass": "object"}
    text = json.dumps(falt)
    assert "gronkvist" not in text and "4737" not in text and "556677" not in text and "4812" not in text
