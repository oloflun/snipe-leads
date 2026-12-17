"""Provet som fäller först, dirigentens sida (planen 2026-12-13, uppgift 5.2).

Körar-repots granskning kör ändringens nya prov mot `bas` (ska falla) och mot ändringen (ska gå),
och lägger utfallet i utslagets `prov_forst` (kontraktets version 3). Dirigenten litar inte på
att granskningen sagt nej: en ändring i backendens profil går vidare bara när `prov_forst` är
`faller_forst`. Bildkravet följer kontraktets `bildkrav.utan_bilder`: en ändring i backendens
profil som bara rör `snajp-support/` kräver inga bilder, allt annat kräver bilder som förut.

Inget här når nätet eller en modell: motparterna är påhittade (`app/ka/pahittade.py`).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.ka import motparter
from app.ka.motparter import Granskning, las_utslag, utan_bilder
from tests.ka.test_dirigent import (
    APPENS_BAS, APPFIL, BACKEND_PA, FALT, PA, VY, VYFIL, Prov, _backend_till_grinden, backenddiff, diff_for,
)

K = json.loads((Path(__file__).resolve().parent / "fixtures" / "korar_kontrakt.json").read_text(encoding="utf-8"))
JA = {"beslut": "ja", "andring_sha256": "c" * 64, "bilder": ["b1"], "vyer": ["kalender"], "skal": []}
NYA_SKAL = ("prov_faller_inte_forst", "kunskap_saknas", "sparr_utan_ifyllnad")


@pytest.fixture
def anyio_backend():
    return "asyncio"


# -- Utslaget ----------------------------------------------------------------------------------


@pytest.mark.parametrize("prov_forst", K["utslag"]["prov_forst"])
def test_utslagets_prov_forst_las(prov_forst):
    assert las_utslag({**JA, "prov_forst": prov_forst}).prov_forst == prov_forst


@pytest.mark.parametrize("prov_forst", ["fallde_forst", "", None, 1, ["faller_forst"]])
def test_ett_prov_forst_utanfor_kontraktet_ger_vantar(prov_forst):
    assert las_utslag({**JA, "prov_forst": prov_forst}).beslut == "vantar"


def test_ett_utslag_utan_prov_forst_las_utan_utfall():
    # Ett utslag i den äldre formen: inget utfall, och backendens profil släpper då ingenting.
    assert las_utslag(JA).prov_forst is None and las_utslag(JA).beslut == "ja"


@pytest.mark.parametrize("skal", NYA_SKAL)
def test_granskarens_nya_skal_tas_emot(skal):
    g = las_utslag({**JA, "beslut": "nej", "skal": [skal], "prov_forst": "faller_forst"})
    assert (g.beslut, g.skal) == ("nej", (skal,))


def test_granskarens_skal_ar_kontraktets():
    assert motparter.GRANSKARENS_SKAL == frozenset(K["utslag"]["skal"])
    assert set(NYA_SKAL) <= motparter.GRANSKARENS_SKAL


def test_vyn_okand_i_utslaget_ger_inte_vantar():
    """En backendändring har vyn okand. Utslaget läses ändå; dirigenten avgör bildkravet själv,
    och vyn okand täcker aldrig någon vy grinden räknat."""
    g = las_utslag({**JA, "vyer": ["okand"], "prov_forst": "faller_forst"})
    assert (g.beslut, g.vyer) == ("ja", ("okand",))


# -- Bildkravet ----------------------------------------------------------------------------------


@pytest.mark.parametrize(("filer", "profil", "vantat"), [
    (["snajp-support/app/leads/rakna.py", "snajp-support/tests/leads/test_rakna.py"], "backend", True),
    (["snajp-support/app/leads/rakna.py"], "granssnitt", False),
    (["snajp-support/app/leads/rakna.py", "lib/crm/kalender.ts"], "backend", False),
    (["snajp-support/app/leads/rakna.py", "db/migrations/20261214_219_x.sql"], "backend", False),
    (["snajp-support/app/leads/rakna.py", "scripts/x.py"], "backend", False),
    ([], "backend", False),
    (["snajp-support/../lib/crm/kalender.ts"], "backend", False),
    (["snajp-support/./app/x.py"], "backend", False),
    (["snajp-support\\app\\x.py"], "backend", False),
    (["/snajp-support/app/x.py"], "backend", False),
    (["snajp-supportx/app.py"], "backend", False),
    (["snajp-support/"], "backend", False),
])
def test_bildkravet_foljer_kontraktet(filer, profil, vantat):
    assert utan_bilder(filer, profil=profil) is vantat


# -- Dirigenten ----------------------------------------------------------------------------------


async def _backend_i_granskningen(p: Prov, diff: str) -> tuple[dict, dict]:
    p.m.github.filer[APPFIL] = APPENS_BAS
    a = await p.s.skapa_plattformsarende(FALT)
    v = await _backend_till_grinden(p, a, BACKEND_PA, diff)
    assert v["lage"] == "granskas", v.get("grind_utslag")
    return a, v


async def _utslag(p: Prov, a: dict, v: dict, *, settings=BACKEND_PA, **falt) -> dict:
    p.m.claude.granskningar[v["granskorning"]] = Granskning(andring_sha256=v["andring_sha256"], **falt)
    await p.kor(settings=settings)
    return (await p.varv(a["id"]))[-1]


@pytest.mark.anyio
async def test_backend_ett_prov_som_fallde_forst_gar_vidare_utan_bilder():
    p = Prov()
    a, v = await _backend_i_granskningen(p, backenddiff())
    assert v["grind_utslag"]["utan_bilder"] is True
    v = await _utslag(p, a, v, beslut="ja", vyer=("okand",), prov_forst="faller_forst")
    assert v["granskare_utslag"]["beslut"] == "ja" and v["granskare_utslag"]["prov_forst"] == "faller_forst"
    assert "bilder_saknas" not in v["granskare_utslag"]["skal"]
    assert v["lage"] not in ("granskas", "kodar", "eskalerad") and p.publiceringar()


@pytest.mark.anyio
@pytest.mark.parametrize("prov_forst", [None, "faller_inte_forst", "gar_inte_efter", "inga_nya_prov", "ej_kort"])
async def test_backend_utan_ett_prov_som_fallde_forst_gar_aldrig_vidare(prov_forst):
    """Också när granskningen sagt ja och bilderna finns: dirigenten läser utfallet själv."""
    p = Prov()
    a, v = await _backend_i_granskningen(p, backenddiff())
    v = await _utslag(p, a, v, beslut="ja", bilder=("b",), vyer=("okand",), prov_forst=prov_forst)
    assert v["lage"] == "kodar" and v["granskare_utslag"]["skal"] == ["prov_faller_inte_forst"]
    assert p.publiceringar() == []
    assert p.m.claude.anrop[-1][1]["granskarens_skal"] == ("prov_faller_inte_forst",)


@pytest.mark.anyio
async def test_backend_granskningens_nej_for_provet_far_skalet_en_gang():
    p = Prov()
    a, v = await _backend_i_granskningen(p, backenddiff())
    v = await _utslag(p, a, v, beslut="nej", skal=("prov_faller_inte_forst",), prov_forst="faller_inte_forst")
    assert v["lage"] == "kodar" and v["granskare_utslag"]["skal"] == ["prov_faller_inte_forst"]
    assert p.publiceringar() == []


@pytest.mark.anyio
async def test_backend_som_ocksa_ror_webben_kraver_bilder_som_forut():
    p = Prov()
    a, v = await _backend_i_granskningen(p, backenddiff() + diff_for(VYFIL, "const b = 2;"))
    assert v["grind_utslag"]["utan_bilder"] is False and VY in v["grind_utslag"]["vyer"]
    v = await _utslag(p, a, v, beslut="ja", vyer=(VY,), prov_forst="faller_forst")
    assert v["lage"] == "kodar" and v["granskare_utslag"]["skal"] == ["bilder_saknas"]
    assert p.publiceringar() == []


@pytest.mark.anyio
async def test_backend_slagen_av_fore_granskningen_kraver_bilder():
    """Brytaren av när utslaget läses: gränssnittets profil, och då krävs bilder som förut."""
    p = Prov()
    a, v = await _backend_i_granskningen(p, backenddiff())
    v = await _utslag(p, a, v, settings=PA, beslut="ja", vyer=("okand",), prov_forst="faller_forst")
    assert v["lage"] == "kodar" and "bilder_saknas" in v["granskare_utslag"]["skal"]
    assert p.publiceringar() == []


@pytest.mark.anyio
async def test_granssnittet_kraver_inget_prov_som_fallde_forst():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    for _ in range(2):
        await p.kor()
    p.koda_klart(a["nummer"], (await p.varv(a["id"]))[-1])
    for _ in range(2):
        await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "granskas" and v["grind_utslag"]["utan_bilder"] is False
    v = await _utslag(p, a, v, settings=PA, beslut="ja", bilder=("b",), vyer=(VY,), prov_forst="inga_nya_prov")
    assert v["granskare_utslag"]["beslut"] == "ja" and p.publiceringar()
