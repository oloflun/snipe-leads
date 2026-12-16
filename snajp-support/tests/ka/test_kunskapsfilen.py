"""Kunskapsfilen, dirigentens sida (planen 2026-12-13, uppgift 5.5, byggloggens K9).

Kunskapsfilen prövas i sin egen grind bredvid rättningen, publiceras efter granskarens ja som en
egen ändringsbegäran som väntar på en människa, och räknas som backendens ändringar (uppgift 5.4).
Rättningen går vidare även när kunskapsfilen väntar eller fälls.

Inget här når nätet eller en modell: motparterna är påhittade (`app/ka/pahittade.py`), och
grinden är skriptet scripts/ka_grind.py mot artiklarna som de står i trädet.
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.ka import dirigent as d
from app.ka import kunskap as kunskapen
from app.ka import raknaren
from app.ka.motparter import Andring, Andringspaket, Granskning, Kodning, kunskapens_namn
from app.ka.pahittade import PR_AVSNITT
from tests.ka.test_dirigent import FALT, NU, PA, VY, Prov, andring_for, sha

ROT = Path(__file__).resolve().parents[3]
CRM = "snajp-support/app/tenants/snajp_hjalp_crm.py"
CRM_BAS = (ROT / CRM).read_bytes().decode("utf-8")
K_PA = SimpleNamespace(ka_pa=True, ka_kunskap_pa=True)
SISTA = '"Snajp support eller Snajps system."'


def kunskapsfil(gammal: str = SISTA, ny: str = '"Snajp support eller Snajps egna system."') -> str:
    """En kunskapsfil som byter en text i Snajp CRM:s sista artikel, som git skriver den."""
    import difflib

    assert CRM_BAS.count(gammal) == 1
    rader = difflib.unified_diff(CRM_BAS.splitlines(keepends=True),
                                 CRM_BAS.replace(gammal, ny).splitlines(keepends=True), f"a/{CRM}", f"b/{CRM}")
    return f"diff --git a/{CRM} b/{CRM}\n" + "".join(rader)


def _summa(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def koda_med_kunskap(p: Prov, nummer: str, v: dict, kunskap: str | None, *, kunskap_sha256: str | None = None) -> None:
    """Varvets kodning är klar med ändringen v1 och kunskapsfilen bredvid."""
    diff = andring_for("v1")
    p.m.claude.kodningar[v["kodkorning"]] = Kodning("klar", andring_sha256=sha("v1"))
    p.m.claude.paket[v["kodkorning"]] = Andringspaket(
        diff=diff, commitrad=f"fix(crm): knappen Spara ({nummer})", rubrik=f"{nummer}: villkoret för knappen Spara",
        text=f"Ärende {nummer}. Rättar villkoret för knappen.{PR_AVSNITT}", vyer=(VY,), sha256=sha("v1"),
        kunskap=kunskap, kunskap_sha256=kunskap_sha256 or (_summa(kunskap) if kunskap is not None else None))


async def _kor(p: Prov, settings=K_PA, nu=NU):
    return await d.kor(p.s, p.m, settings=settings, nu=nu, avisera=p.avisera, grind=d.las_grind(),
                       kunskapens_grind=d.las_kunskapens_grind(), modell=_modell)


async def _modell(_):
    import json

    return json.dumps({"steg": "1. Öppna Leads › Kampanjer. 2. Tryck Spara.", "vantat": "Att det sparas.",
                       "faktiskt": "Knappen blir grå.", "kategori": "granssnitt"})


async def _till_granskningen(p: Prov, kunskap: str | None = None, settings=K_PA, **kw) -> tuple[dict, dict]:
    """Ett nytt ärende genom kodningen (med kunskapsfilen) och grinden: varvet står i `granskas`."""
    p.m.github.filer[CRM] = CRM_BAS
    a = await p.s.skapa_plattformsarende(FALT)
    await _kor(p, settings)  # tar ärendet
    await _kor(p, settings)  # underlaget, startar kodningen
    koda_med_kunskap(p, a["nummer"], (await p.varv(a["id"]))[-1], kunskapsfil() if kunskap is None else kunskap, **kw)
    await _kor(p, settings)  # ändringen klar -> grind
    await _kor(p, settings)  # grinden: rättningen och kunskapsfilen
    return a, (await p.varv(a["id"]))[-1]


async def _granskad(p: Prov, a: dict, settings=K_PA) -> dict:
    p.granska((await p.varv(a["id"]))[-1], bilder=("bild/1440.png", "bild/390.png"))
    await _kor(p, settings)  # granskarens ja -> publiceras; rättningen och kunskapsfilen startas
    return (await p.varv(a["id"]))[-1]


def _kunskapens_publiceringar(p: Prov) -> list[dict]:
    return [k for k in p.publiceringar() if k.get("kunskap")]


def _rattningens_publiceringar(p: Prov) -> list[dict]:
    return [k for k in p.publiceringar() if not k.get("kunskap")]


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_av_som_standard_provas_och_publiceras_ingen_kunskapsfil():
    p = Prov()
    a, v = await _till_granskningen(p, settings=PA)
    assert v["lage"] == "granskas" and v["kunskap"] is None
    v = await _granskad(p, a, settings=PA)
    assert v["lage"] == "publiceras" and v["kunskap"] is None
    assert len(_rattningens_publiceringar(p)) == 1 and _kunskapens_publiceringar(p) == []
    assert p.m.github.lasta_filer == []


@pytest.mark.anyio
async def test_kunskapsfilen_publiceras_for_sig_och_vantar_pa_en_manniska_medan_rattningen_gar_vidare():
    p = Prov()
    a, v = await _till_granskningen(p)
    k = v["kunskap"]
    assert v["lage"] == "granskas" and k["lage"] == "godkand" and k["brister"] == []
    assert k["sha256"] == _summa(kunskapsfil()) and k["gren"] == kunskapens_namn(a["nummer"], 1)
    # Filen lästes hel på varvets bas, och ingenting publiceras före granskarens ja.
    assert p.m.github.lasta_filer == [(CRM, v["bas"])] and p.publiceringar() == []

    v = await _granskad(p, a)
    [rattning] = _rattningens_publiceringar(p)
    [kunskap] = _kunskapens_publiceringar(p)
    assert v["lage"] == "publiceras" and v["kunskap"]["lage"] == "publiceras"
    # Samma indata som rättningen, och kunskapsfilens två. Aldrig baklänges.
    assert rattning.pop("omvand") is False and "omvand" not in kunskap
    assert kunskap == {**rattning, "kunskap": True, "kunskap_sha256": _summa(kunskapsfil())}

    # Kunskapsfilens ändringsbegäran öppnas: den väntar på en människa, och adminen aviseras en gång.
    p.m.github.grenar[kunskapens_namn(a["nummer"], 1)] = 31
    p.m.github.andringar[31] = Andring(version="k1", kontroller="grona")
    await _kor(p)
    v = (await p.varv(a["id"]))[-1]
    assert v["kunskap"]["lage"] == "vantar_manniska" and v["kunskap"]["andringsbegaran"] == 31
    assert v["kunskap"]["version"] == "k1" and p.aviseringar == [(a["nummer"], kunskapen.VANTAR)]

    # Rättningen går hela vägen till kunden medan kunskapsfilen väntar, och dirigenten slår aldrig
    # ihop kunskapsfilens ändringsbegäran.
    p.publicerad(v["gren"], pr=17, version="c-v1")
    await _kor(p)
    p.m.railway.adresser[a["id"]] = "https://forhand-exempel.invalid"
    await _kor(p)
    p.m.github.andringar[17] = Andring(version="c-v1", kontroller="grona", oppen=False, ihopslagen=True, vyer=(VY,))
    await _kor(p)
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "hos_kunden" and v["kunskap"]["lage"] == "vantar_manniska"
    assert [k["nummer"] for namn, k in p.m.github.anrop if namn == "sla_ihop"] == [17]
    assert p.aviseringar == [(a["nummer"], kunskapen.VANTAR)]

    # En människa slår ihop den som den är. Varvets tider rörs inte av kunskapsfilen, så att
    # tidsgränsen hos kunden räknas som förut.
    fore = v["updated_at"]
    p.m.github.andringar[31] = Andring(version="k1", kontroller="grona", oppen=False, ihopslagen=True)
    await _kor(p, nu=NU + timedelta(hours=2))
    v = (await p.varv(a["id"]))[-1]
    assert v["kunskap"]["lage"] == "ihopslagen" and v["kunskap"]["ihopslagen_version"] == "k1"
    assert v["updated_at"] == fore and v["lage"] == "hos_kunden"
    # Samma räknare som uppgift 5.4: ihopslagen och orörd.
    assert raknaren.kunskapens_ihopslagningar(await p.varv(a["id"]), sedan=NU) == {"ihopslagna": 1, "utan_andring": 1}


@pytest.mark.anyio
async def test_en_kunskapsfil_som_en_manniska_andrat_eller_stangt_raknas_inte_som_orord():
    nu = datetime(2026, 12, 14, tzinfo=timezone.utc)
    varv = [
        {"kunskap": {"lage": "ihopslagen", "version": "k1", "ihopslagen_version": "k2", "ihopslagen_at": nu.isoformat()}},
        {"kunskap": {"lage": "ihopslagen", "version": "k1", "ihopslagen_version": "k1", "ihopslagen_at": nu.isoformat()}},
        {"kunskap": {"lage": "stangd", "version": "k1"}},
        {"kunskap": {"lage": "ihopslagen", "version": None, "ihopslagen_version": "k1", "ihopslagen_at": nu.isoformat()}},
        {"kunskap": None},
        {"kunskap": {"lage": "ihopslagen", "version": "k1", "ihopslagen_version": "k1",
                     "ihopslagen_at": (nu - timedelta(days=40)).isoformat()}},
    ]
    assert raknaren.kunskapens_ihopslagningar(varv, sedan=nu - timedelta(days=7)) == {"ihopslagna": 3, "utan_andring": 1}


@pytest.mark.anyio
async def test_en_kunskapsfil_med_kod_falls_och_rattningen_gar_vidare():
    p = Prov()
    elak = kunskapsfil('_APP = "components/crm/app"\n', '_APP = "components/crm/app"\nimport os\n')
    a, v = await _till_granskningen(p, kunskap=elak)
    assert v["lage"] == "granskas" and v["kunskap"]["lage"] == "falld"
    assert {b["regel"] for b in v["kunskap"]["brister"]} == {"ändrar kod"}
    v = await _granskad(p, a)
    assert v["lage"] == "publiceras" and v["kunskap"]["lage"] == "falld"
    assert len(_rattningens_publiceringar(p)) == 1 and _kunskapens_publiceringar(p) == []


@pytest.mark.anyio
async def test_en_artikel_med_fyra_ord_ur_underlaget_falls():
    """Underlagets ord, inte bara ärendets råa text: 'Leads › Kampanjer. 2. Tryck' står i stegen."""
    p = Prov()
    a, v = await _till_granskningen(p, kunskap=kunskapsfil(ny='"Under Leads, Kampanjer 2 tryck Spara."'))
    assert v["kunskap"]["lage"] == "falld" and {b["regel"] for b in v["kunskap"]["brister"]} == {"kundens ord"}
    # Samma ord utan underlaget i prövningen hade gått igenom: det är underlaget som fäller.
    assert d.las_kunskapens_grind()(kunskapsfil(ny='"Under Leads, Kampanjer 2 tryck Spara."'), "",
                                    bas_filer={CRM: CRM_BAS}) == []


@pytest.mark.anyio
async def test_en_kunskapsfil_vars_summa_inte_stammer_falls():
    p = Prov()
    a, v = await _till_granskningen(p, kunskap_sha256="f" * 64)
    assert v["kunskap"]["lage"] == "falld" and v["kunskap"]["brister"] == [{"regel": "kontrollsumman", "var": "-"}]
    assert v["lage"] == "granskas"


@pytest.mark.anyio
async def test_en_fil_som_inte_gar_att_lasa_pa_bas_faller_kunskapsfilen():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    await _kor(p)
    await _kor(p)
    koda_med_kunskap(p, a["nummer"], (await p.varv(a["id"]))[-1], kunskapsfil())
    await _kor(p)
    await _kor(p)
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "granskas" and v["kunskap"]["lage"] == "falld"
    assert {b["regel"] for b in v["kunskap"]["brister"]} == {"hela filen saknas"}


@pytest.mark.anyio
async def test_granskarens_kunskap_saknas_tas_emot_och_gar_till_nasta_kodning():
    p = Prov()
    a, v = await _till_granskningen(p, kunskap=kunskapsfil())
    p.m.claude.granskningar[v["granskorning"]] = Granskning(
        "nej", andring_sha256=sha("v1"), bilder=("b",), vyer=(VY,), skal=("kunskap_saknas",))
    await _kor(p)
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "kodar" and v["granskare_utslag"]["skal"] == ["kunskap_saknas"]
    sista = [k for namn, k in p.m.claude.anrop if namn == "starta_kodning"][-1]
    assert sista["korning"] == v["kodkorning"] and sista["granskarens_skal"] == ("kunskap_saknas",)
    # Ingenting publiceras på ett nej, och nästa kodning utan kunskapsfil tar bort den förra.
    assert p.publiceringar() == []
    koda_med_kunskap(p, a["nummer"], v, None)
    await _kor(p)
    await _kor(p)
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "granskas" and v["kunskap"] is None


@pytest.mark.anyio
async def test_kunskapsfilens_publicering_som_faller_eller_stangs_gar_till_en_manniska():
    p = Prov()
    a, _ = await _till_granskningen(p)
    await _granskad(p, a)
    p.m.github.publiceringar[kunskapens_namn(a["nummer"], 1)] = "fel"
    await _kor(p)
    v = (await p.varv(a["id"]))[-1]
    assert v["kunskap"]["lage"] == "publicering_fel" and v["lage"] == "publiceras"

    p = Prov()
    a, _ = await _till_granskningen(p)
    await _granskad(p, a)
    p.m.github.grenar[kunskapens_namn(a["nummer"], 1)] = 31
    p.m.github.andringar[31] = Andring(version="k1", kontroller="grona")
    await _kor(p)
    p.m.github.andringar[31] = Andring(version="k1", kontroller="grona", oppen=False)
    await _kor(p)
    assert (await p.varv(a["id"]))[-1]["kunskap"]["lage"] == "stangd"


@pytest.mark.anyio
async def test_kunskapsfilen_provas_igen_innan_den_publiceras():
    """Som rättningen: grinden prövar kunskapsfilen en gång till när publiceringen startas. Går en
    fil inte längre att läsa på bas publiceras ingenting, och en människa tar den."""
    p = Prov()
    a, v = await _till_granskningen(p)
    assert v["kunskap"]["lage"] == "godkand"
    del p.m.github.filer[CRM]
    v = await _granskad(p, a)
    assert v["kunskap"]["lage"] == "publicering_fel" and _kunskapens_publiceringar(p) == []
    assert len(_rattningens_publiceringar(p)) == 1 and v["lage"] == "publiceras"


@pytest.mark.anyio
async def test_en_kunskapsfil_som_vantar_last_aven_nar_arendet_stangts():
    p = Prov()
    a, _ = await _till_granskningen(p)
    await _granskad(p, a)
    p.m.github.grenar[kunskapens_namn(a["nummer"], 1)] = 31
    p.m.github.andringar[31] = Andring(version="k1", kontroller="grona")
    await _kor(p)
    await p.s.andra_plattformsarende(a["id"], status="stangd", handelse={
        "typ": "status", "meddelande": None, "synlig_for_kund": False, "aktor": "plattformsadmin"})
    p.m.github.andringar[31] = Andring(version="k1", kontroller="grona", oppen=False, ihopslagen=True)
    await _kor(p)
    assert (await p.varv(a["id"]))[-1]["kunskap"]["lage"] == "ihopslagen"


@pytest.mark.anyio
async def test_med_pausen_startas_ingen_publicering_av_kunskapsfilen():
    p = Prov()
    a, v = await _till_granskningen(p)
    p.granska(v, bilder=("bild/1440.png", "bild/390.png"))
    await p.s.andra_ka_installningar(falt={"pausad": True, "pausad_av": "plattformsadmin", "pausad_at": NU})
    await _kor(p)  # granskarens ja läses färdigt, men ingen publicering startas
    assert _kunskapens_publiceringar(p) == []
    assert (await p.varv(a["id"]))[-1]["kunskap"]["lage"] == "godkand"
    await p.s.andra_ka_installningar(falt={"pausad": False, "aterupptagen_at": NU})
    await _kor(p)
    assert len(_kunskapens_publiceringar(p)) == 1


@pytest.mark.anyio
async def test_ett_varv_som_slutar_fore_granskarens_ja_avbryter_kunskapsfilen():
    p = Prov()
    a, v = await _till_granskningen(p)
    await d.stoppa(p.s, a["id"], av="plattformsadmin")
    await _kor(p)
    assert (await p.varv(a["id"]))[-1]["kunskap"]["lage"] == "avbruten"
    assert _kunskapens_publiceringar(p) == []


FACIT = "snajp-support/tests/sokfragor.py"
FACIT_BAS = (ROT / FACIT).read_bytes().decode("utf-8")
SISTA_FRAGAN = '    ("/settings", "Hur ändrar jag mitt lösenord?", _LOSEN),\n'


def facitfil(ny: str) -> str:
    """En kunskapsfil som byter facits sista fråga mot `ny`, som git skriver den."""
    import difflib

    assert FACIT_BAS.count(SISTA_FRAGAN) == 1
    rader = difflib.unified_diff(FACIT_BAS.splitlines(keepends=True),
                                 FACIT_BAS.replace(SISTA_FRAGAN, ny).splitlines(keepends=True),
                                 f"a/{FACIT}", f"b/{FACIT}")
    return f"diff --git a/{FACIT} b/{FACIT}\n" + "".join(rader)


@pytest.mark.anyio
async def test_facit_far_en_ny_fraga_men_ingen_andrad():
    """Kontraktets version 4: facit är frågorna i sokfragor.py. Dirigenten läser filen hel på bas,
    och grinden släpper bara en ny fråga sist i HJALPFRAGOR."""
    ny = SISTA_FRAGAN + '    ("/dashboard/leads/kampanjer", "Hur kopierar jag en kampanj?", _KAMP),\n'
    p = Prov()
    p.m.github.filer[FACIT] = FACIT_BAS
    a, v = await _till_granskningen(p, kunskapsfil() + facitfil(ny))
    assert v["kunskap"]["lage"] == "godkand" and v["kunskap"]["brister"] == []
    assert sorted(p.m.github.lasta_filer) == sorted([(CRM, v["bas"]), (FACIT, v["bas"])])
    andrad = SISTA_FRAGAN.replace("_LOSEN", "_MENY")
    p = Prov()
    p.m.github.filer[FACIT] = FACIT_BAS
    a, v = await _till_granskningen(p, facitfil(andrad))
    assert v["kunskap"]["lage"] == "falld" and {b["regel"] for b in v["kunskap"]["brister"]} == {"ändrar kod"}
