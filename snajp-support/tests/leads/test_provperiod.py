"""app/leads/provperiod.py — omskrivningen byter bara provperiodens längd.

Antons beslut 2026-11-30 (handoffen § 2.4): två månaders provperiod också i
utkast som redan är skrivna. Spärrens fråga prövas i test_scheduler.py; här
prövas att omskrivningen inte rör något annat än talet, och att den hellre
lämnar ett utkast till en människa än ändrar en uppgift om något annat.
"""

from __future__ import annotations

import pytest

from app.leads.provperiod import med_tva_manader, namner_tre_manaders_provperiod

PILOT = (
    "Just nu tar vi in 20 företag i en kostnadsfri pilot av Iris i tre månader. "
    "Den som stannar efteråt får upp till 50 % rabatt. Handling: titta gärna på demon på snajp.se/demo, "
    "eller svara på mejlet för en kostnadsfri genomgång."
)


@pytest.mark.parametrize(
    ("fore", "efter"),
    [
        ("en kostnadsfri pilot av Iris i tre månader", "en kostnadsfri pilot av Iris i två månader"),
        ("Tre månaders kostnadsfri pilot", "Två månaders kostnadsfri pilot"),
        ("Prova gratis i 3 månader.", "Prova gratis i 2 månader."),
        ("3-månaders provperiod", "2-månaders provperiod"),
        ("en tremånaders kostnadsfri pilot", "en tvåmånaders kostnadsfri pilot"),
        ("TRE MÅNADER GRATIS", "TVÅ MÅNADER GRATIS"),
        ("De första tre månaderna är kostnadsfria.", "De första två månaderna är kostnadsfria."),
        ("a free three-month trial", "a free two-month trial"),
        ("Try it free for 3 months", "Try it free for 2 months"),
        ("Three months free of charge, then 50% off.", "Two months free of charge, then 50% off."),
    ],
)
def test_bara_talet_byts(fore, efter):
    resultat = med_tva_manader(fore)
    assert resultat.text == efter
    assert resultat.klar
    assert not namner_tre_manaders_provperiod(resultat.text)


def test_resten_av_mejlet_star_tecken_for_tecken():
    mejl = f"Hej Anna,\n\nNi säljer till 3 000 villaägare i Umeå, och 33 % av dem …\r\n\r\n{PILOT}\n\nVänliga hälsningar\nSara"
    resultat = med_tva_manader(mejl)
    assert resultat.text == mejl.replace("i tre månader", "i två månader")
    assert len(resultat.text) == len(mejl)
    assert resultat.bytta == (
        (
            "Just nu tar vi in 20 företag i en kostnadsfri pilot av Iris i tre månader.",
            "Just nu tar vi in 20 företag i en kostnadsfri pilot av Iris i två månader.",
        ),
    )


def test_tva_stallen_i_samma_mejl_byts_bada():
    mejl = "Kostnadsfri pilot i tre månader.\n\nPS. Piloten är gratis i 3 månader, utan bindningstid."
    resultat = med_tva_manader(mejl)
    assert resultat.text == "Kostnadsfri pilot i två månader.\n\nPS. Piloten är gratis i 2 månader, utan bindningstid."
    assert len(resultat.bytta) == 2 and resultat.klar


@pytest.mark.parametrize(
    "text",
    [
        "en kostnadsfri pilot av Iris i två månader",
        "Leveranstiden är tre månader.",
        "Ni lanserade butiken för tre månader sedan.",
        "23 månader in i avtalet, 3,5 månader kvar",
        "",
        None,
    ],
)
def test_text_utan_tre_manaders_prov_ar_orord(text):
    resultat = med_tva_manader(text)
    assert resultat.text == (text or "")
    assert not resultat.bytta and not resultat.oklara and not resultat.klar


@pytest.mark.parametrize(
    "text",
    [
        # Provordet i en annan mening: spärren håller, omskrivningen vet inte.
        "Vi har en kostnadsfri pilot. Ni öppnade butiken i Umeå för tre månader sedan.",
        "Piloten är kostnadsfri. Den pågår i tre månader.",
        # Samma mening, men tre månader bakåt i tiden.
        "Sedan ni lanserade för tre månader sedan har vi en kostnadsfri pilot som passar er.",
        "De senaste tre månaderna har ni anställt fyra säljare, och vår pilot är gratis.",
        "Three months ago you opened in Umeå, and our pilot is free.",
    ],
)
def test_oklart_stalle_lamnas_till_en_manniska(text):
    assert namner_tre_manaders_provperiod(text)
    resultat = med_tva_manader(text)
    assert resultat.text == text
    assert resultat.oklara and not resultat.klar


def test_ett_sakert_och_ett_oklart_stalle_ar_inte_klart():
    """Skriptet rör inte ett sådant utkast: det säkra stället byts i resultatet,
    men `klar` är falskt och det oklara står med."""
    text = "Kostnadsfri pilot i tre månader. Ni öppnade för tre månader sedan."
    resultat = med_tva_manader(text)
    assert resultat.text == "Kostnadsfri pilot i två månader. Ni öppnade för tre månader sedan."
    assert resultat.oklara == ("Ni öppnade för tre månader sedan.",)
    assert not resultat.klar


def test_snajps_pilot_i_bada_strukturerna():
    """Erbjudandets text som den stått i utkasten (scripts/snajp_malgrupp.py
    före 2026-11-30), och första meningen som struktur B bär."""
    for text in (PILOT, PILOT.split(". ")[0] + "."):
        resultat = med_tva_manader(text)
        assert resultat.klar
        assert "i två månader" in resultat.text and "tre" not in resultat.text
