"""Ändringsbegärans text och huvudrepots kontroll av säkerhets- och AI-frågan (INV-PROC-001).

Kontrollen `säkerhets- och AI-frågan besvarad` (scripts/pr_granskning.py) körs på varje
ändringsbegäran från agentens grenar och undantar dem aldrig. Varje text flödet öppnar en
ändringsbegäran med ska därför klara den: kodningens (prövad av dirigentens grind med
`grind.pr_textens_brister`), återställningens fasta text, kunskapsfilens (kontraktets tillägg före
kodningens text) och main-lägets fasta text ur kontraktet. Grindens regel är en kopia av skriptets,
och proven här håller dem lika.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from app.ka import grind
from app.ka.dirigent import aterstallningens_text
from app.ka.pahittade import PR_AVSNITT

ROT = Path(__file__).resolve().parents[3]
KONTRAKT = json.loads((Path(__file__).resolve().parent / "fixtures" / "korar_kontrakt.json").read_text(encoding="utf-8"))
PUBLICERA = KONTRAKT["arbetsfloden"]["publicera"]


def _skriptet():
    spec = importlib.util.spec_from_file_location("pr_granskning_for_ka", ROT / "scripts" / "pr_granskning.py")
    modul = importlib.util.module_from_spec(spec)
    sys.modules["pr_granskning_for_ka"] = modul
    spec.loader.exec_module(modul)
    return modul


pr = _skriptet()

KODNINGENS = "Villkoret för knappen Spara läste fel fält. Rättat och provat med npm_test." + PR_AVSNITT

TEXTER = [
    "",
    "Bara en teknisk sammanfattning.",
    KODNINGENS,
    PR_AVSNITT.replace("[x]", "[ ]"),
    PR_AVSNITT.replace("## AI-påverkan", "## Annat"),
    PR_AVSNITT.replace("## Säkerhet och dataskydd", "### Säkerhet och dataskydd"),
    "## Säkerhet och dataskydd\n- [X] Ja\n## AI-påverkan\n* [x] Nej\n",
    "## Säkerhet och dataskydd\n- [x]\n## AI-påverkan\n- [x] Nej\n",
    "## säkerhet och dataskydd\n- [x] a\n\n## ai-påverkan\n- [x] b\n",
]


@pytest.mark.parametrize("text", TEXTER)
def test_grindens_regel_ar_skriptets(text):
    assert len(grind.pr_textens_brister(text)) == len(pr.brister(text))


def test_grindens_avsnitt_ar_mallens():
    mall = (ROT / ".github" / "pull_request_template.md").read_text(encoding="utf-8")
    assert grind.PR_AVSNITT == pr.AVSNITT
    for rubrik in grind.PR_AVSNITT:
        assert f"## {rubrik}" in mall


def test_en_text_utan_avsnitt_falls_och_en_med_avsnitt_gar():
    assert {b.regel for b in grind.pr_textens_brister("Bara en sammanfattning.")} == {"ändringsbegärans avsnitt"}
    assert grind.pr_textens_brister(KODNINGENS) == []


def test_aterstallningens_text_klarar_kontrollen():
    text = aterstallningens_text("F-0046", 1)
    assert pr.brister(text) == []
    assert grind.pr_textens_brister(text) == []
    assert text.startswith("Återställer ändringen från varv 1 i ärende F-0046. Ingen ny kod.")


def test_kunskapsfilens_text_klarar_kontrollen():
    # publicera.yml: text="$KUNSKAP_TEXT"$'\n\n'"$TEXT", där TEXT är kodningens text som grinden släppt.
    text = PUBLICERA["kunskapens_tillagg"]["text"] + "\n\n" + KODNINGENS
    assert pr.brister(text) == []


def test_main_lagets_text_klarar_kontrollen():
    # publicera.yml fyller i ärendet, numret och commiten i kontraktets text och öppnar ändringsbegäran
    # mot main på grenen ka/<ärende>-v<varv>-main, som kontrollen inte undantar.
    text = PUBLICERA["main_lage"]["text"].replace("{arende}", "F-0046").replace("{nummer}", "17") \
        .replace("{commit}", "a" * 40)
    assert pr.brister(text) == []
    handelse = {"pull_request": {"head": {"ref": "ka/F-0046-v1-main"}, "base": {"ref": "main"}, "user": {"login": "x"}}}
    assert pr.undantag(handelse) is None
