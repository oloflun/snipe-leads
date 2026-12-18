"""Grinden läser ordtak och avslut ur upplägget (planen P6 steg 3).

Två saker: ett eget uppläggs regler prövas, och A och B prövas exakt som
förut. Det senare är det viktiga: `for_struktur` ska ge samma fynd som
`struktur` och `tak` gav, på facit och på B-mejlen."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.leads import stilkontroll, utkaststruktur
from app.leads.stilkontroll import Grindregler, kontrollera, mot_andra

FACIT = Path(__file__).parent / "fixtures"


def _koder(resultat) -> list[str]:
    return [a.kod for a in resultat.anmarkningar]


def _mejl(antal_ord: int, slut: str) -> str:
    fyllnad = " ".join(["Vi lägger golv i kontor."] * ((antal_ord - len(slut.split())) // 5))
    return f"Hej Anna,\n\n{fyllnad} {slut}"


def test_ordtaket_kommer_ur_reglerna():
    text = _mejl(120, "Hör av dig om det låter rätt.")
    assert "for_langt" in _koder(kontrollera(text, regler=Grindregler(90, 25, None)))
    assert "for_langt" not in _koder(kontrollera(text, regler=Grindregler(130, 25, None)))
    # Reglerna går före struktur och tak.
    assert "for_langt" not in _koder(kontrollera(text, struktur="b", tak=20, regler=Grindregler(130, 25, None)))


def test_avslutet_kommer_ur_reglerna():
    fraga = "Hej Anna,\n\nNi sköter tolv fastigheter i Umeå. Vore det till nytta för er?"
    handling = "Hej Anna,\n\nNi sköter tolv fastigheter i Umeå. Hör av dig så visar jag."
    ska = Grindregler(90, 25, True)
    assert "slutar_utan_fraga" in _koder(kontrollera(handling, regler=ska))
    assert not {"slutar_utan_fraga", "slutar_med_fraga", "b_utan_fraga"} & set(_koder(kontrollera(fraga, regler=ska)))
    far_inte = Grindregler(90, 25, False)
    assert "slutar_med_fraga" in _koder(kontrollera(fraga, regler=far_inte))
    fritt = Grindregler(90, 25, None)
    for text in (fraga, handling):
        assert not {"slutar_utan_fraga", "slutar_med_fraga"} & set(_koder(kontrollera(text, regler=fritt)))


def test_ett_eget_upplagg_far_inte_a_s_krav_pa_ingangen():
    text = "Hej Anna,\n\nNordbygg AB är ett byggföretag i Umeå. Vår golvläggning byter golv på en vecka."
    assert "bolagsbeskrivning" in _koder(kontrollera(text, bolag="Nordbygg AB"))
    assert "bolagsbeskrivning" not in _koder(kontrollera(text, bolag="Nordbygg AB", regler=Grindregler(90, 25, None)))


def test_markorerna_galler_ocksa_ett_eget_upplagg():
    text = "Hej Anna,\n\nHoppas allt är bra! Vi är marknadsledande. Vänliga hälsningar,\nPer"
    egna = set(_koder(kontrollera(text, regler=Grindregler(90, 25, None))))
    assert {"superlativ", "utropstecken"} <= egna and egna >= set(_koder(kontrollera(text))) - {"slutar_med_fraga"}


def test_for_struktur_ger_dagens_tal():
    assert Grindregler.for_struktur("a") == Grindregler(
        stilkontroll.MAX_ORD_MEJL, stilkontroll.MAX_ORD, False, b_regler=False, ingangskrav=True
    )
    assert Grindregler.for_struktur("a", 80).ordtak == 80
    assert Grindregler.for_struktur("b") == Grindregler(
        stilkontroll.MAX_ORD_B, stilkontroll.MAX_ORD_MENING_B, True, b_regler=True, ingangskrav=False
    )
    assert Grindregler.for_struktur("b", 45).ordtak == 45
    # Ett okänt värde är A, som i utkaststruktur.normalisera.
    assert Grindregler.for_struktur("okänd") == Grindregler.for_struktur("a")


def _facitmejl() -> list[str]:
    """Brödtexterna i båda facitfilerna (INV-LEADS-UTKAST-002 och den äldre)."""
    ut = []
    for fil in ("utkastfacit_2026-10-16.json", "utkastfacit_2026-10-12.json"):
        data = json.loads((FACIT / fil).read_text(encoding="utf-8"))
        ut += [u["brodtext"] for u in data["utkast"] if u.get("brodtext")]
    assert len(ut) >= 7
    return ut


_B_MEJL = [
    "Hej Anna,\n\n" + utkaststruktur.FOREBILDER["leads"][0],
    "Hej Anna,\n\n" + utkaststruktur.FOREBILDER["leads"][1],
    "Hej Anna,\n\n" + utkaststruktur.FOREBILDER["support"][2],
    "Hej Anna,\n\nNi kräver att era kunder svarar snabbt. Vi finns här.",
    # 18 meningar à 7 ord: över B:s tak, 90 ord sedan 2026-12-18.
    "Hej Anna,\n\n" + " ".join(["Vi gör mycket för er varje dag."] * 18) + " Vore det till nytta?",
]
_A_MEJL = [
    "Hej Anna,\n\nNi sköter tolv fastigheter i Umeå. Vår golvläggning byter golv på en vecka. Hör av dig så visar jag.",
    "Hej Anna,\n\nNordbygg AB är ett byggföretag. Vill ni veta mer?",
    "Hej Anna,\n\n" + " ".join(["Vi lägger golv i kontor."] * 30),
]


@pytest.mark.parametrize("text", _A_MEJL + _B_MEJL + _facitmejl())
@pytest.mark.parametrize(("struktur", "tak"), [("a", None), ("a", 80), ("a", 90), ("b", None)])
def test_a_och_b_provas_exakt_som_forut(text, struktur, tak):
    """Samma fynd, i samma ordning och med samma text, med och utan reglerna."""
    forut = kontrollera(text, struktur=struktur, tak=tak, bolag="Nordbygg AB")
    med = kontrollera(text, bolag="Nordbygg AB", regler=Grindregler.for_struktur(struktur, tak))
    assert [(a.kod, a.beskrivning) for a in med.anmarkningar] == [(a.kod, a.beskrivning) for a in forut.anmarkningar]


def test_b_mejlen_ger_b_fynden():
    """Säkrar att jämförelsen ovan faktiskt prövar B:s särregler."""
    assert "b_utan_fraga" in _koder(kontrollera(_B_MEJL[3], struktur="b"))
    assert "for_langt" in _koder(kontrollera(_B_MEJL[4], struktur="b"))
    assert "slutar_med_fraga" in _koder(kontrollera(_A_MEJL[1], struktur="a"))


def test_batchkontrollen_later_ett_eget_uppläggs_avslut_sta():
    en = "Hej Anna,\n\nNi sköter tolv fastigheter i Umeå. Vore det till nytta för er?"
    tva = "Hej Per,\n\nEra kunder ringer mest om bokningar på kvällen. Vore det till nytta för er?"
    assert "samma_uppmaning" in [a.kod for a in mot_andra(en, [tva], struktur="a")]
    assert "samma_uppmaning" not in [a.kod for a in mot_andra(en, [tva], struktur="eget")]
    # Samma ingång fälls fortfarande.
    assert "samma_ingang" in [a.kod for a in mot_andra(en, [en], struktur="eget")]
