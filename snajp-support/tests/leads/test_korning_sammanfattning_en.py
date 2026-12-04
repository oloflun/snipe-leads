"""Körningens utfall på engelska.

Sett i kundbesöket hos testkunden i main 2026-12-01: i den engelska vyn stod
"Done. 79 undersökta, 63 bortvalda: …". Meningen byggs av backenden, så
backenden lämnar nu också en engelsk (`sammanfatta_en`). Testerna låser att
ramen är engelsk, att talen är desamma som i den svenska, och att ett skäl
som inte går att översätta (kundens eget kriterium) står kvar som det är.
"""

from __future__ import annotations

import re

import pytest

from app.leads import korning

#: Ord ur den svenska ramen. Inget av dem får stå i den engelska meningen.
SVENSKA_RAMORD = (
    "undersökta", "bortvalda", "ringlistan", "kvalificerade", "sajter", "hittad kontakt",
    "prövas om", "strypte", "sidtaket", "hämtningar", "cachen", "tjänsten", "sökningen",
    "målgruppen", "branscher", "breddades",
)


def _korning(**andring) -> dict:
    k = {
        "mal": 3,
        "levererade": 2,
        "undersokta": 79,
        "is_test": False,
        "klar": True,
        "slut_orsak": "slut_pa_kandidater",
        "tratt": (
            [{"steg": "research", "skal": "Ingen belagd koppling till det kunden säljer: inget behov syns."}] * 63
            + [{"steg": "register", "skal": "För stort: 152 anställda (högst 49)."}] * 29
            + [{"steg": "register", "skal": "För litet: 0 anställda (minst 1)."}] * 13
        ),
        "fordelning": {"ring": 23, "ej_kvalificerade": 4, "prova_om": 10, "tak": 0},
        "flaskhals": "Ingen belagd koppling till det kunden säljer",
        "bred": True,
        "skrap": {"betald": 1, "cache": 170, "tjanstefel": 27},
    }
    return {**k, **andring}


def _tal(text: str) -> list[int]:
    return [int(t) for t in re.findall(r"\d+", text)]


def test_ramen_ar_engelsk_och_talen_desamma():
    k = _korning()
    sv, en = korning.sammanfatta(k), korning.sammanfatta_en(k)

    assert _tal(en) == _tal(sv)
    for ord_ in SVENSKA_RAMORD:
        assert ord_ not in en.lower(), f"{ord_!r} står kvar i den engelska meningen: {en}"
    assert en.startswith("79 examined, 63 rejected: no documented link to what the customer sells")
    assert "29 rejected: too large" in en and "13 rejected: too small" in en
    assert "2 Iris leads, 23 to the call list, 4 not qualified, 10 sites with no contact found (retried)" in en
    assert "What held it back most: no documented link to what the customer sells." in en
    assert "1 paid page fetch, 170 from the cache." in en
    assert "27 fetches failed at the service (credit, quota or timeout)." in en


def test_provkorningens_ringlista_star_under_lists():
    en = korning.sammanfatta_en(_korning(is_test=True))
    assert "23 in the call list under Lists" in en


def test_sidtaket_och_flaskhalsen_taket():
    k = _korning(fordelning={"ring": 1, "ej_kvalificerade": 0, "prova_om": 2, "tak": 5}, flaskhals="Sidtaket", bred=False, skrap={})
    en = korning.sammanfatta_en(k)
    assert "5 stopped by the page limit (retried)" in en
    assert "What held it back most: the page limit." in en
    assert _tal(en) == _tal(korning.sammanfatta(k))


def test_ett_skal_som_inte_gar_att_oversatta_star_kvar():
    """Kundens egna kriterier är kundens ord. De översätts inte, och meningen håller ändå."""
    k = _korning(tratt=[{"steg": "bedomning", "skal": "Har egen verkstad: ingen verkstad nämns."}] * 4, flaskhals="Har egen verkstad")
    en = korning.sammanfatta_en(k)
    assert "4 rejected: har egen verkstad" in en
    assert "What held it back most: har egen verkstad." in en


@pytest.mark.parametrize(
    ("andring", "borjan"),
    [
        ({"slut_orsak": "inga_traffar", "undersokta": 0}, "The search found no companies in the target group."),
        ({"slut_orsak": "sokningen_foll", "undersokta": 0}, "The search could not be carried out"),
    ],
)
def test_slut_utan_bolag_har_egna_meningar(andring, borjan):
    en = korning.sammanfatta_en(_korning(**andring))
    assert en.startswith(borjan)
    for ord_ in SVENSKA_RAMORD:
        assert ord_ not in en.lower()


def test_ort_och_storlek_far_sina_rubriker():
    k = _korning(
        tratt=[{"steg": "bedomning", "skal": "Ligger i Umeå: postnummer 112 51 ligger inte i målområdet."}] * 2
        + [{"steg": "bedomning", "skal": "Storlek 1–49 anställda: 152 anställda."}],
        flaskhals="Utanför målområdet",
    )
    en = korning.sammanfatta_en(k)
    assert "2 rejected: outside the target area" in en and "1 rejected: wrong size" in en
    assert "What held it back most: outside the target area." in en
