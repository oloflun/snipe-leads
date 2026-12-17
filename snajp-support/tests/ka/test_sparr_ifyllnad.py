"""En ny spärr fylls i bakåt, dirigentens sida (planen 2026-12-13, uppgift 5.6).

En ändring som lägger ett nytt krav i utskickens grind (`SPARR_KRAV` i beredskapens modul) utan en
ifyllnad bakåt i samma ändring fälls av grindens egen kontroll (`scripts/ka_grind.py`), inte bara av
granskaren. Här prövas att dirigentens grind gör det med registret läst på varvets bas, och att
granskarens kod `sparr_utan_ifyllnad` tas emot och går till nästa kodning.

Inget här når nätet eller en modell: motparterna är påhittade (`app/ka/pahittade.py`).
"""

from __future__ import annotations

import difflib
from pathlib import Path

import pytest

from app.ka import dirigent as d
from app.ka.motparter import Granskning
from tests.ka.test_dirigent import (
    APPENS_BAS, APPFIL, BACKEND_PA, FALT, NU, Prov, _backend_till_grinden, backenddiff, backendmodell,
)

REGISTRET = "snajp-support/app/leads/beredskap.py"
REGISTRETS_BAS = (Path(__file__).resolve().parents[2] / "app" / "leads" / "beredskap.py").read_bytes().decode("utf-8")
SISTA = '    Sparrkrav("testlage", None, "testlage", None),\n'
NY_SPARR = '    Sparrkrav("orgnr", "saknas", "orgnummer", "org_nummer"),\n'
SPARR = "spärr utan ifyllnad"


@pytest.fixture
def anyio_backend():
    return "asyncio"


def ny_sparr() -> str:
    """Ett nytt krav sist i registret, som git skriver ändringen."""
    efter = REGISTRETS_BAS.replace(SISTA, SISTA + NY_SPARR, 1)
    assert efter != REGISTRETS_BAS
    rader = difflib.unified_diff(REGISTRETS_BAS.splitlines(), efter.splitlines(), f"a/{REGISTRET}", f"b/{REGISTRET}",
                                 lineterm="", n=3)
    return f"diff --git a/{REGISTRET} b/{REGISTRET}\nindex 1111111..2222222 100644\n" + "\n".join(rader) + "\n"


@pytest.mark.anyio
async def test_grinden_faller_en_ny_sparr_utan_ifyllnad_med_registret_last_pa_bas():
    p = Prov()
    p.m.github.filer[REGISTRET] = REGISTRETS_BAS
    a = await p.s.skapa_plattformsarende(FALT)
    v = await _backend_till_grinden(p, a, BACKEND_PA, ny_sparr())
    assert v["lage"] == "eskalerad" and v["eskalering"] == "grinden_fallde", v["grind_utslag"]
    fynd = [b for b in v["grind_utslag"]["brister"] if b["regel"] == SPARR]
    assert len(fynd) == 1 and fynd[0]["var"].startswith(f"{REGISTRET}:"), v["grind_utslag"]
    # Spärren är det enda som fällde: resten av backendens regler släpper ändringen.
    assert {b["regel"] for b in v["grind_utslag"]["brister"]} == {SPARR}
    assert any(sokvag == REGISTRET for sokvag, _ in p.m.github.lasta_filer)


@pytest.mark.anyio
async def test_en_andring_utan_nytt_krav_gar_forbi_sparrens_kontroll():
    p = Prov()
    p.m.github.filer[APPFIL] = APPENS_BAS
    a = await p.s.skapa_plattformsarende(FALT)
    v = await _backend_till_grinden(p, a, BACKEND_PA, backenddiff())
    assert v["lage"] == "granskas" and v["grind_utslag"]["godkand"] is True, v["grind_utslag"]


@pytest.mark.anyio
async def test_granskarens_sparr_utan_ifyllnad_tas_emot_och_gar_till_nasta_kodning():
    p = Prov()
    p.m.github.filer[APPFIL] = APPENS_BAS
    a = await p.s.skapa_plattformsarende(FALT)
    v = await _backend_till_grinden(p, a, BACKEND_PA, backenddiff())
    assert v["lage"] == "granskas"
    p.m.claude.granskningar[v["granskorning"]] = Granskning(
        "nej", andring_sha256=v["andring_sha256"], skal=("sparr_utan_ifyllnad",), prov_forst="faller_forst")
    await d.kor(p.s, p.m, settings=BACKEND_PA, nu=NU, avisera=p.avisera, grind=d.las_grind(), modell=backendmodell)
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "kodar" and v["granskare_utslag"]["skal"] == ["sparr_utan_ifyllnad"], v
    sista = [k for namn, k in p.m.claude.anrop if namn == "starta_kodning"][-1]
    assert sista["korning"] == v["kodkorning"] and sista["granskarens_skal"] == ("sparr_utan_ifyllnad",)
    assert p.publiceringar() == []
