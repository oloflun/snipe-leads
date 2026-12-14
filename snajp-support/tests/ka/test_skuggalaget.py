"""Skuggläget (planen 2026-12-13, uppgift 6.1, `KA_SKUGGA`).

Med skuggläget på går flödet till och med granskarens utslag: underlaget, kodningen, grinden och
granskningen körs som vanligt. Ingenting publiceras, kundens status rörs inte och kunden får
ingen händelse. Det som skulle ha publicerats sparas på varvet som koder och tal
(`skuggans_utfall`). Ett varv i skuggläget räknas inte mot kundens tak för dygnet och aldrig av
räknaren i uppgift 5.4.

Läget avgörs när varvet skapas och står på varvet (`skugga`): en brytare som slås om mitt i ett
varv ändrar inte vad det varvet får göra.

Inget här når nätet eller en modell: motparterna är påhittade (`app/ka/pahittade.py`).
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.api.plattformsarenden import kavy_admin, kavy_kund, kundvy
from app.ka import dirigent as d
from app.ka import overlamning, raknaren, tillstand
from app.ka.motparter import Andringspaket, Granskning
from tests.ka.test_dirigent import (
    APPENS_BAS, APPFIL, FALT, NU, PA, VY, Prov, _backend_till_grinden, _ett_varv_till_kunden, andring_for, backenddiff,
    diff_for, sha,
)

SKUGGA = SimpleNamespace(ka_pa=True, ka_skugga=True)
SKUGGA_BACKEND = SimpleNamespace(ka_pa=True, ka_skugga=True, ka_backend_pa=True)
SKUGGA_KUNSKAP = SimpleNamespace(ka_pa=True, ka_skugga=True, ka_kunskap_pa=True)
#: Koder och tal: inget av kundens ord kan stå i ett värde av den här formen.
KOD = re.compile(r"^[a-z0-9_]{1,64}$")


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _bara_koder_och_tal(varde) -> bool:
    if isinstance(varde, bool) or varde is None:
        return True
    if isinstance(varde, int):
        return varde >= 0
    if isinstance(varde, str):
        return bool(KOD.fullmatch(varde))
    if isinstance(varde, list):
        return all(_bara_koder_och_tal(x) for x in varde)
    if isinstance(varde, dict):
        return all(KOD.fullmatch(k) and _bara_koder_och_tal(x) for k, x in varde.items())
    return False


async def _till_granskningen(p: Prov, a: dict, settings, version: str = "v1") -> dict:
    """Ett nytt ärende genom underlaget, kodningen och grinden: varvet står i `granskas`."""
    await p.kor(settings=settings)  # tar ärendet
    await p.kor(settings=settings)  # underlaget, startar kodningen
    p.koda_klart(a["nummer"], (await p.varv(a["id"]))[-1], version=version)
    await p.kor(settings=settings)  # ändringen klar -> grind
    await p.kor(settings=settings)  # grindens utslag -> granskas
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "granskas", v.get("grind_utslag")
    return v


async def _kundens_bild(p: Prov, a: dict) -> dict:
    """Allt kunden ser av ärendet: hjälprutans vy med den kodande agentens block."""
    return kundvy(await p.arende(a["id"]), await p.varv(a["id"]))


# -- Brytaren ---------------------------------------------------------------------------------


def test_skugglaget_ar_av_som_standard_och_lases_som_de_andra_brytarna():
    from app.config import Settings

    assert Settings().ka_skugga is False
    assert Settings(ka_skugga="1").ka_skugga is True and Settings(ka_skugga="TRUE").ka_skugga is True
    assert Settings(ka_skugga="ja").ka_skugga is False and Settings(ka_skugga="").ka_skugga is False
    assert d.skugga_pa(SKUGGA) is True and d.skugga_pa(PA) is False
    # Bara ett uttryckligt ja: en sträng i en attrapp är inte på.
    assert d.skugga_pa(SimpleNamespace(ka_skugga="true")) is False


def test_skuggat_ar_ett_slutlage_utan_kundstatus_och_bara_efter_granskarens_ja():
    assert "skuggad" in tillstand.SLUTLAGEN and tillstand.KUNDSTATUS["skuggad"] is None
    skuggat = {"lage": "granskas", "varv": 1, "granskarvarv": 0, "slag": "rattning", "skugga": True}
    assert tillstand.overgang(skuggat, "granskare_ja").lage == "skuggad"
    assert tillstand.overgang({**skuggat, "skugga": False}, "granskare_ja").lage == "publiceras"
    # Granskarens nej går samma väg som utan skuggläget: ett nytt försök, sedan en människa.
    assert tillstand.overgang(skuggat, "granskare_nej").lage == "kodar"
    with pytest.raises(tillstand.OgiltigOvergang):
        tillstand.overgang({**skuggat, "lage": "skuggad"}, "publicerad")


# -- Det kunden ser ---------------------------------------------------------------------------


@pytest.mark.anyio
async def test_ett_arende_i_skugglaget_andrar_ingenting_kunden_ser():
    """Planens prov för 6.1: hela flödet till granskarens ja, och kundens bild är densamma som
    före. Inget publiceras, ingen förhandsmiljö byggs och ingen avisering skickas."""
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    fore = await _kundens_bild(p, a)
    handelser_fore = (await p.arende(a["id"]))["handelser"]

    v = await _till_granskningen(p, a, SKUGGA)
    assert v["skugga"] is True
    # Flödet går som vanligt fram till granskaren: kodningen och granskningen startades.
    assert [n for n, _ in p.m.claude.anrop] == ["starta_kodning", "starta_granskning"]
    p.granska(v, bilder=("bild/1440.png", "bild/390.png"))
    await p.kor(settings=SKUGGA)  # granskarens ja -> skuggad
    for timmar in (1, 24, 24 * 8):  # rundorna efter gör ingenting, också efter sju dagar
        await p.kor(settings=SKUGGA, nu=NU + timedelta(hours=timmar))

    [v] = await p.varv(a["id"])
    assert v["lage"] == "skuggad" and v["eskalering"] is None
    assert v["granskare_utslag"]["beslut"] == "ja" and v["andring_sha256"] == sha("v1")
    # Kunden ser exakt det hon såg före: samma status, inga nya händelser (inte ens interna),
    # ingen testversion och inget block från den kodande agenten.
    assert await _kundens_bild(p, a) == fore
    arende = await p.arende(a["id"])
    assert arende["status"] == "mottagen" and arende["handelser"] == handelser_fore
    assert arende.get("testversion_url") is None and kavy_kund(await p.varv(a["id"])) is None
    # Ingenting nådde det publika repot eller Railway, och ingen människa aviserades.
    assert p.m.github.anrop == [] and p.m.railway.anrop == [] and p.aviseringar == []


@pytest.mark.anyio
async def test_det_som_skulle_ha_publicerats_sparas_som_koder_och_tal():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    diff = diff_for("components/crm/app/OversiktVy.tsx", "const a = 2;", "const b = 3;")
    await p.kor(settings=SKUGGA)
    await p.kor(settings=SKUGGA)
    p.koda_klart(a["nummer"], (await p.varv(a["id"]))[-1], diff=diff)
    await p.kor(settings=SKUGGA)
    await p.kor(settings=SKUGGA)
    v = (await p.varv(a["id"]))[-1]
    p.m.claude.granskningar[v["granskorning"]] = Granskning(
        "ja", andring_sha256=v["andring_sha256"], bilder=("b/1", "b/2", "b/3"), vyer=(VY,))
    await p.kor(settings=SKUGGA)
    [v] = await p.varv(a["id"])
    utfall = v["skuggans_utfall"]
    assert utfall == {
        "utfall": "hade_publicerats", "profil": "granssnitt", "filer": 1, "tillagda": 2, "borttagna": 0,
        "vyer": [VY], "bilder": 3, "granskarvarv": 0, "kostnad_ore": 0, "forsok": 0,
        "kunskapsfil": False, "kraver_manniskans_merge": False, "brister": 0,
    }
    assert _bara_koder_och_tal(utfall)
    # Inget av ärendets eller ändringens fria texter står i utfallet.
    text = json.dumps(utfall, ensure_ascii=False)
    for ord in ("Vårutskick", "Kim Berg", "exempel-ab", "Spara", a["nummer"], "const"):
        assert ord not in text
    # Plattformsadmin ser varvet som skuggat, med utfallet.
    [rad] = kavy_admin(await p.varv(a["id"]), repo="")
    assert rad["skugga"] is True and rad["skuggans_utfall"] == utfall and rad["lage"] == "skuggad"


@pytest.mark.anyio
async def test_en_eskalering_i_skugglaget_ror_inte_kundens_status_och_aviserar_ingen():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    await p.kor(settings=SKUGGA)
    await p.kor(settings=SKUGGA)
    # Ändringen bär kundens ord: grinden fäller den.
    p.koda_klart(a["nummer"], (await p.varv(a["id"]))[-1],
                 diff=diff_for("components/crm/app/OversiktVy.tsx", "// Kunden: Tryckte på Spara i kampanjen Vårutskick"))
    await p.kor(settings=SKUGGA)
    await p.kor(settings=SKUGGA)
    [v] = await p.varv(a["id"])
    assert (v["lage"], v["eskalering"]) == ("eskalerad", "grinden_fallde")
    assert v["skuggans_utfall"] == {"utfall": "eskalerad", "skal": "grinden_fallde", "granskarvarv": 0,
                                    "kostnad_ore": 0, "forsok": 0}
    arende = await p.arende(a["id"])
    assert arende["status"] == "mottagen" and len(arende["handelser"]) == 1
    assert p.aviseringar == [] and p.m.github.anrop == []
    # Ett skuggat varv lämnar aldrig över något: en människa har ärendet som förut, utan kort.
    kort = overlamning.kort(arende, await p.varv(a["id"]), [], settings=SimpleNamespace(granskare_pa=True))
    assert kort is None


@pytest.mark.anyio
async def test_granskarens_nej_i_skugglaget_gar_samma_vag_och_slutar_utan_kunden():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    v = await _till_granskningen(p, a, SKUGGA)
    p.granska(v, beslut="nej")
    await p.kor(settings=SKUGGA)
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["granskarvarv"]) == ("kodar", 1)
    p.koda_klart(a["nummer"], v, version="v2")
    await p.kor(settings=SKUGGA)
    await p.kor(settings=SKUGGA)
    p.granska((await p.varv(a["id"]))[-1], beslut="nej", version="v2")
    await p.kor(settings=SKUGGA)
    [v] = await p.varv(a["id"])
    assert (v["lage"], v["eskalering"]) == ("eskalerad", "granskartaket")
    assert v["skuggans_utfall"]["utfall"] == "eskalerad" and v["skuggans_utfall"]["granskarvarv"] == 2
    arende = await p.arende(a["id"])
    assert arende["status"] == "mottagen" and len(arende["handelser"]) == 1 and p.aviseringar == []


# -- Brytaren gäller varvet, inte rundan -------------------------------------------------------


@pytest.mark.anyio
async def test_ett_skuggat_varv_publiceras_aldrig_aven_om_brytaren_slas_av():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    v = await _till_granskningen(p, a, SKUGGA)
    p.granska(v)
    await p.kor(settings=PA)  # brytaren av: varvet är ändå skuggat
    [v] = await p.varv(a["id"])
    assert v["lage"] == "skuggad" and p.publiceringar() == [] and p.m.github.anrop == []
    assert (await p.arende(a["id"]))["status"] == "mottagen"


@pytest.mark.anyio
async def test_ett_varv_som_borjat_utan_skugglaget_gar_hela_vagen_till_kunden():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    await p.kor(settings=PA)  # tas utan skuggläget
    await p.kor(settings=SKUGGA)  # brytaren slås på mitt i varvet
    v = (await p.varv(a["id"]))[-1]
    assert v["skugga"] is False
    p.koda_klart(a["nummer"], v)
    await p.kor(settings=SKUGGA)
    await p.kor(settings=SKUGGA)
    p.granska((await p.varv(a["id"]))[-1], bilder=("b/1",))
    await p.kor(settings=SKUGGA)
    assert (await p.varv(a["id"]))[-1]["lage"] == "publiceras" and len(p.publiceringar()) == 1


@pytest.mark.anyio
async def test_publiceringen_vagrar_ett_skuggat_varv():
    """Försvar på djupet: också om ett skuggat varv hamnade i publiceras startas ingen publicering."""
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    v = await p.s.skapa_ka_varv(a["id"], varv=1, lage="publiceras", skugga=True)
    # Varvet bär allt en publicering behöver: utan spärren hade den startats.
    v = await p.s.andra_ka_varv(v["id"], falt={"kodkorning": "k-1", "bas": "b" * 40, "andring_sha256": sha("v1")})
    p.koda_klart(a["nummer"], v)
    p.m.claude.startade["k-1"] = {"korning": "k-1"}  # kodningen har körts hos köraren
    dirigent = d.Dirigent(p.s, p.m, nu=NU, avisera=p.avisera, grind=d.las_grind(), modell=None, settings=SKUGGA)
    await dirigent._publicera(await p.arende(a["id"]), v, [v])
    assert p.publiceringar() == [] and p.m.github.anrop == []
    assert (await p.varv(a["id"]))[-1]["lage"] == "publiceras"
    # Samma varv utan skuggläget publiceras: provet prövar spärren, inte en annan väg.
    vanligt = {**v, "skugga": False}
    await dirigent._publicera(await p.arende(a["id"]), vanligt, [vanligt])
    assert len(p.publiceringar()) == 1


# -- Taket och räknaren -----------------------------------------------------------------------


@pytest.mark.anyio
async def test_skugglaget_raknas_inte_mot_kundens_tak():
    # Minneslagringen stämplar varven med klockan: rundorna körs nu, så att dygnet är samma.
    nu = datetime.now(timezone.utc)
    p = Prov()
    for _ in range(d.TAK_PER_KUND_DYGN + 1):
        await p.s.skapa_plattformsarende(FALT)
    logg = await p.kor(settings=SKUGGA, nu=nu)
    varven = list(p.s.__dict__["ka_varv_lager"].values())
    assert len(varven) == d.TAK_PER_KUND_DYGN + 1 and all(v["skugga"] is True for v in varven)
    assert not any("tak" in rad for rad in logg)
    # Samma dygn, utan skuggläget: kundens tak är orört, och ett nytt ärende tas på riktigt.
    ny = await p.s.skapa_plattformsarende(FALT)
    await p.kor(settings=PA, nu=nu)
    [v] = await p.varv(ny["id"])
    assert v["skugga"] is False


@pytest.mark.anyio
async def test_kundens_nadda_tak_stoppar_inte_skugglaget():
    """Taket gäller rättningar kunden får. Har kunden nått det i dag tas nya ärenden ändå i
    skuggläget, och kundens tak står kvar som det var."""
    nu = datetime.now(timezone.utc)
    p = Prov()
    for _ in range(d.TAK_PER_KUND_DYGN):
        await p.s.skapa_plattformsarende(FALT)
    await p.kor(settings=PA, nu=nu)
    assert len(p.s.__dict__["ka_varv_lager"]) == d.TAK_PER_KUND_DYGN
    skuggat = await p.s.skapa_plattformsarende(FALT)
    await p.kor(settings=SKUGGA, nu=nu)
    [v] = await p.varv(skuggat["id"])
    assert v["skugga"] is True
    # Utan skuggläget är taket fortfarande nått för ett nytt ärende.
    ny = await p.s.skapa_plattformsarende(FALT)
    logg = await p.kor(settings=PA, nu=nu)
    assert await p.varv(ny["id"]) == [] and any("tak" in rad for rad in logg)


@pytest.mark.anyio
async def test_skuggade_varv_raknas_inte_av_raknaren():
    """Ett skuggat varv slås aldrig ihop. Bär det ändå en ihopslagen version räknas det inte."""
    p = Prov()
    p.m.github.filer[APPFIL] = APPENS_BAS
    a = await p.s.skapa_plattformsarende(FALT)
    v = await _backend_till_grinden(p, a, SKUGGA_BACKEND, backenddiff())
    assert v["lage"] == "granskas" and v["skugga"] is True and v["grind_utslag"]["profil"] == "backend"
    p.m.claude.granskningar[v["granskorning"]] = Granskning(
        "ja", andring_sha256=v["andring_sha256"], vyer=("okand",), prov_forst="faller_forst")
    await d.kor(p.s, p.m, settings=SKUGGA_BACKEND, nu=NU, avisera=p.avisera, grind=d.las_grind())
    [v] = await p.varv(a["id"])
    assert v["lage"] == "skuggad" and v["skuggans_utfall"]["kraver_manniskans_merge"] is True
    assert v["skuggans_utfall"]["profil"] == "backend" and p.m.github.anrop == []
    # Samma varv som om det slagits ihop orört: räknaren tar det bara utan skuggläget.
    ihop = {**v, "ihopslagen_version": "c-1", "version": "c-1", "ihopslagen_at": NU}
    assert raknaren.backendens_ihopslagningar([ihop], sedan=NU - timedelta(days=1)) == \
        {"ihopslagna": 0, "utan_andring": 0}
    assert raknaren.backendens_ihopslagningar([{**ihop, "skugga": False}], sedan=NU - timedelta(days=1)) == \
        {"ihopslagna": 1, "utan_andring": 1}
    kunskap = {**v, "kunskap": {"lage": "ihopslagen", "ihopslagen_version": "k1", "version": "k1",
                                "ihopslagen_at": NU.isoformat()}}
    assert raknaren.kunskapens_ihopslagningar([kunskap], sedan=NU - timedelta(days=1)) == \
        {"ihopslagna": 0, "utan_andring": 0}


# -- Kunskapsfilen och sorteringen --------------------------------------------------------------


@pytest.mark.anyio
async def test_kunskapsfilen_provas_inte_och_publiceras_aldrig_i_skugglaget():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    await p.kor(settings=SKUGGA_KUNSKAP)
    await p.kor(settings=SKUGGA_KUNSKAP)
    v = (await p.varv(a["id"]))[-1]
    p.koda_klart(a["nummer"], v)
    paket = p.m.claude.paket[v["kodkorning"]]
    kunskap = diff_for("snajp-support/app/snajp_hjalp.py", "# ny rad")
    import hashlib

    p.m.claude.paket[v["kodkorning"]] = Andringspaket(
        diff=paket.diff, commitrad=paket.commitrad, rubrik=paket.rubrik, text=paket.text, vyer=paket.vyer,
        sha256=paket.sha256, kunskap=kunskap, kunskap_sha256=hashlib.sha256(kunskap.encode()).hexdigest())
    await p.kor(settings=SKUGGA_KUNSKAP)
    await p.kor(settings=SKUGGA_KUNSKAP)
    p.granska((await p.varv(a["id"]))[-1], bilder=("b/1",))
    await p.kor(settings=SKUGGA_KUNSKAP)
    await p.kor(settings=SKUGGA_KUNSKAP)
    [v] = await p.varv(a["id"])
    assert v["lage"] == "skuggad" and v["kunskap"] is None
    assert v["skuggans_utfall"]["kunskapsfil"] is True
    assert p.m.github.anrop == [] and p.aviseringar == []


@pytest.mark.anyio
async def test_kunskapsfilen_drivs_aldrig_pa_ett_skuggat_varv():
    """Försvar på djupet: bär ett skuggat varv ändå en väntande kunskapsfil drivs den inte vidare."""
    from app.ka.motparter import Andring

    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    v = await p.s.skapa_ka_varv(a["id"], varv=1, lage="skuggad", skugga=True)
    v = await p.s.andra_ka_kunskap(v["id"], kunskap={"lage": "vantar_manniska", "andringsbegaran": 31})
    p.m.github.andringar[31] = Andring(version="k1", kontroller="grona", oppen=False, ihopslagen=True)
    dirigent = d.Dirigent(p.s, p.m, nu=NU, avisera=p.avisera, grind=d.las_grind(), modell=None,
                          settings=SKUGGA_KUNSKAP)
    await dirigent._kunskapen(await p.arende(a["id"]), v, far_starta=True)
    assert (await p.varv(a["id"]))[-1]["kunskap"]["lage"] == "vantar_manniska"
    # Samma varv utan skuggläget drivs vidare: provet prövar spärren, inte en annan väg.
    await dirigent._kunskapen(await p.arende(a["id"]), {**v, "skugga": False}, far_starta=True)
    assert (await p.varv(a["id"]))[-1]["kunskap"]["lage"] == "ihopslagen"


@pytest.mark.anyio
async def test_overlamningskortet_ur_lagret_visar_inget_for_ett_skuggat_varv():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    v = await p.s.skapa_ka_varv(a["id"], varv=1, skugga=True)
    await p.s.andra_ka_varv(v["id"], falt={"lage": "eskalerad", "eskalering": "grinden_fallde"})
    pa = SimpleNamespace(granskare_pa=True)
    arende = await p.arende(a["id"])
    assert await overlamning.kort_for(p.s, arende, await p.varv(a["id"]), settings=pa) is None
    # Samma varv utan skuggläget ger ett kort.
    vanligt = [{**x, "skugga": False} for x in await p.varv(a["id"])]
    assert await overlamning.kort_for(p.s, arende, vanligt, settings=pa) is not None


@pytest.mark.anyio
async def test_sorteringen_i_skugglaget_ror_inte_kundens_status():
    """Med granskaren på: ett ärende till en människa och en kontrollfråga ändrar inget kunden
    ser. Inget systemärende skapas, och kontrollfrågan ställs aldrig."""
    from tests.granskare.test_spar import rapport
    from tests.granskare.test_spar_dirigent import Prov as Sortering

    pa = SimpleNamespace(ka_pa=True, granskare_pa=True, ka_skugga=True)
    p = Sortering()
    miljo = await p.arende(rapport("miljo", besked_utan_nasta_steg=True), lage={"las": {"LEADS_AUTOPILOT": "av"}})
    fraga = await p.arende(rapport("granssnitt", stammer_med_kunden="nej", kontrollfraga="Var såg du det?"))
    alla_fore = await p.s.list_plattformsarenden(limit=50)
    await p.kor(settings=pa)
    await p.kor(settings=pa)

    [v] = await p.varv(miljo["id"])
    assert (v["lage"], v["eskalering"], v["skugga"]) == ("eskalerad", "spar_miljo", True)
    assert v["skuggans_utfall"]["utfall"] == "eskalerad" and v["skuggans_utfall"]["besked_utan_nasta_steg"] is True
    [v] = await p.varv(fraga["id"])
    assert (v["lage"], v["skugga"]) == ("skuggad", True)
    assert v["skuggans_utfall"] == {"utfall": "kontrollfraga"}
    for a in (miljo, fraga):
        arende = await p.s.hamta_plattformsarende(a["id"])
        assert arende["status"] == "mottagen" and len(arende["handelser"]) == 1
        assert kavy_kund(await p.varv(a["id"])) is None
    # Inget nytt ärende (systemärende) och ingen avisering.
    assert len(await p.s.list_plattformsarenden(limit=50)) == len(alla_fore)
    assert p.aviseringar == [] and p.kodningar() == []


# -- Lagret ------------------------------------------------------------------------------------


@pytest.mark.anyio
async def test_skuggans_markering_satts_bara_nar_varvet_skapas_och_utfallet_bar_bara_koder():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    v = await p.s.skapa_ka_varv(a["id"], varv=1)
    assert v["skugga"] is False and v["skuggans_utfall"] is None
    with pytest.raises(ValueError):
        await p.s.andra_ka_varv(v["id"], falt={"skugga": True})
    for fel in ({"utfall": "Kim Berg"}, {"okant_falt": 1}, {"utfall": "hade_publicerats", "filer": -1},
                {"vyer": ["en vy"]}, "hade_publicerats", {"utfall": 1.5}):
        with pytest.raises(ValueError):
            await p.s.andra_ka_varv(v["id"], falt={"skuggans_utfall": fel})
    nytt = await p.s.andra_ka_varv(v["id"], falt={"skuggans_utfall": {"utfall": "eskalerad", "skal": "tidsgransen"}})
    assert nytt["skuggans_utfall"] == {"utfall": "eskalerad", "skal": "tidsgransen"}


@pytest.mark.anyio
async def test_utan_skugglaget_ar_flodet_som_forut():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    await _ett_varv_till_kunden(p, a)
    [v] = await p.varv(a["id"])
    assert v["lage"] == "hos_kunden" and v["skugga"] is False and v["skuggans_utfall"] is None
    assert kavy_kund([v])["i_forhandsvisning"] is True
    assert andring_for("v1") in p.m.claude.paket[v["kodkorning"]].diff
