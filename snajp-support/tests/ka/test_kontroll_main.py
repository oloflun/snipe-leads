"""Kontrollen i main: varvlägena `vantar_main` och `kontroll_main` (planen 2026-12-13, uppgift 8.2b).

Med `KA_MAIN_PA` av slutar kundens ja i `lost` med kundens status `i_development`, som förut. Med
den på väntar varvet i sju dagar på en människas merge mot main, och sedan ser granskaren kundens
sida i main när versionen är driftsatt där. Kundens status blir `i_main` ("Ute i Snajp") bara ur
`kontroll_main`, och bara när de fem villkoren håller. Annars tar en människa ärendet med kortet.

Inget här når nätet, GitHub, Railway eller en modell: motparterna, fångsten och modellen är
påhittade, och lagret är minneslagringen. Alla namn och värden är påhittade.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from app.api.plattformsarenden import kavy_kund
from app.granskare import miljolage
from app.ka import dirigent as d
from app.ka import kontroll_main as km
from app.ka import overlamning
from app.ka import tillstand as t
from app.ka.motparter import Andring
from app.ka.pahittade import PahittadFangst, pahittade
from app.storage.base import kontrollera_ka_varv_falt
from tests.granskare.test_granskningens_start import Modell, instaellningar, modellens_svar
from tests.ka.test_dirigent import FALT, NU, PA, Prov, _ett_varv_till_kunden
from tests.ka.test_dirigent import modell as underlagsmodell

SLUG = FALT["kund_tenant_slug"]
MAIN_PR = 512
#: Commiten ihopslagningen mot main gav, och versionen som körs i miljön (en senare commit).
IHOP = "1" * 40
MILJON = "2" * 40
#: Rättningens commit, som slogs ihop i development: main-lägets publicering (uppgift 8.2) tar bara
#: en commits hash.
UTV = "3" * 40


def varv(lage: str, **kw):
    return {"lage": lage, "varv": 1, "granskarvarv": 0, "slag": "rattning", **kw}


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def utan_paus(monkeypatch):
    monkeypatch.setattr(miljolage, "PAUS_SEKUNDER", 0)


# -- Tillståndsmaskinen -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("lage", "handelse", "nytt", "eskalera"),
    [
        ("hos_kunden", "kund_lost_main", "vantar_main", None),
        ("vantar_main", "main_ihopslagen", "kontroll_main", None),
        ("vantar_main", "main_stangd", "eskalerad", "main_stangd"),
        ("kontroll_main", "main_kontroll_ja", "lost", None),
        ("kontroll_main", "main_kontroll_nej", "eskalerad", "kontroll_main_foll"),
    ],
)
def test_varje_overgang_i_kontrollen(lage, handelse, nytt, eskalera):
    o = t.overgang(varv(lage), handelse)
    assert (o.lage, o.eskalera, o.nytt_varv) == (nytt, eskalera, None)
    assert eskalera is None or eskalera in t.ESKALERINGSSKAL


def test_i_main_satts_bara_ur_kontroll_main():
    """Den enda övergången som ger kundens status `i_main` är kontrollens ja."""
    for lage in t.AKTIVA:
        for handelse in t.HANDELSER:
            try:
                o = t.overgang(varv(lage), handelse)
            except t.OgiltigOvergang:
                continue
            if t.kundstatus(lage, o.lage) == "i_main":
                assert (lage, handelse) == ("kontroll_main", "main_kontroll_ja"), (lage, handelse)
            if o.lage == "kontroll_main":
                assert (lage, handelse) == ("vantar_main", "main_ihopslagen"), (lage, handelse)
            if o.lage == "vantar_main":
                assert (lage, handelse) == ("hos_kunden", "kund_lost_main"), (lage, handelse)
    assert "i_main" not in t.KUNDSTATUS.values()


def test_kundens_status_i_lagena_och_efter_en_overlamning():
    # Brytaren av: lost är klart i development, som förut.
    assert t.kundstatus("hos_kunden", "lost") == "i_development"
    assert t.kundstatus("hos_kunden", "vantar_main") == "i_development"
    assert t.kundstatus("vantar_main", "kontroll_main") is None
    assert t.kundstatus("kontroll_main", "lost") == "i_main"
    # En överlämning efter kundens ja lämnar kunden i i_development, aldrig tillbaka i undersoks.
    assert t.kundstatus("vantar_main", "eskalerad") == "i_development"
    assert t.kundstatus("kontroll_main", "eskalerad") == "i_development"
    assert t.kundstatus("kodar", "eskalerad") == "undersoks"


def test_lagenas_tidsgranser_och_egna_skal_utanfor_sakringen():
    assert t.TIDSGRANSER["vantar_main"] == timedelta(days=7)
    assert t.TIDSGRANSER["kontroll_main"] == timedelta(minutes=45)
    nu = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)
    for lage, skal in (("vantar_main", "main_vantade_for_lange"), ("kontroll_main", "kontroll_main_foll")):
        v = varv(lage, updated_at=nu - t.TIDSGRANSER[lage])
        assert t.har_passerat_tidsgrans(v, nu)
        assert not t.har_passerat_tidsgrans({**v, "updated_at": nu - t.TIDSGRANSER[lage] + timedelta(seconds=1)}, nu)
        o = t.overgang(v, "lagets_tidsgrans")
        assert (o.lage, o.eskalera) == ("eskalerad", skal)
        assert skal not in d.SAKRINGENS_SKAL


def test_lagena_tar_bara_sina_egna_handelser():
    for handelse in ("ihopslagen", "kund_lost", "forhandsvisning_klar", "main_kontroll_ja", "publicerad"):
        with pytest.raises(t.OgiltigOvergang):
            t.overgang(varv("vantar_main"), handelse)
    for handelse in ("ihopslagen", "kund_lost", "main_ihopslagen", "main_stangd", "kund_lost_main"):
        with pytest.raises(t.OgiltigOvergang):
            t.overgang(varv("kontroll_main"), handelse)
    for lage in ("merge", "forhandsvisning", "vantar_manniska", "kodar"):
        with pytest.raises(t.OgiltigOvergang):
            t.overgang(varv(lage), "kund_lost_main")


# -- Villkoren ----------------------------------------------------------------------------


def granskningen(**rapport):
    rad = {"bilder": ["bred", "telefon"], "stammer_med_kunden": "nej", "sidfel": 0,
           "besked_utan_nasta_steg": False, **rapport}
    return {"utfall": "rapport", "rapport": rad}


ARENDET = {"status": "i_development", "sida": "/dashboard/leads/kampanjer"}
VARVET = {"granskare_utslag": {"beslut": "ja", "skal": []}, "kunskap": None}
LAGET = {"las": {"LEADS_AUTOPILOT": "pa"}, "kunde_inte_lasas": []}


def alla(**andra):
    falt = {"driftsatt": True, "granskning": granskningen(), "lage": LAGET, "delas_av": 1, "arende": ARENDET,
            "varv": VARVET}
    falt.update(andra)
    return km.villkor(**falt)


def test_alla_villkor_haller_och_utfallet_ar_ja():
    ut = alla()
    assert ut == {"driftsatt": True, "sett": True, "las": True, "andra_kunder": True, "svaret": True,
                  "kunskapen": True, "delas_av": 1, "utfall": "ja"}
    assert km.haller(ut)
    kontrollera_ka_varv_falt({"main_kontroll": ut})


@pytest.mark.parametrize(
    ("andra", "villkoret"),
    [
        ({"driftsatt": False}, "driftsatt"),
        ({"granskning": granskningen(stammer_med_kunden="ja")}, "sett"),
        ({"granskning": granskningen(stammer_med_kunden="oklart")}, "sett"),
        ({"granskning": granskningen(bilder=["bred"])}, "sett"),
        ({"granskning": granskningen(sidfel=2)}, "sett"),
        ({"granskning": granskningen(svarsfel=[{"metod": "POST", "vag": "/api/x", "status": 500}])}, "sett"),
        ({"granskning": granskningen(svarsfel="ett")}, "sett"),
        ({"granskning": {"utfall": "overlamning", "skal": "fangsten_foll"}}, "sett"),
        ({"granskning": None}, "sett"),
        ({"lage": {"las": {"LEADS_AUTOPILOT": "av"}, "kunde_inte_lasas": []}}, "las"),
        ({"lage": {"kunde_inte_lasas": ["las"]}}, "las"),
        ({"lage": {"las": {"LEADS_AUTOPILOT": "pa"}, "kunde_inte_lasas": ["las"]}}, "las"),
        ({"lage": {}}, "las"),
        ({"delas_av": 2}, "andra_kunder"),
        ({"delas_av": None}, "andra_kunder"),
        ({"delas_av": True}, "andra_kunder"),
        ({"arende": {**ARENDET, "status": "behover_mer"}}, "svaret"),
        ({"arende": {**ARENDET, "sida": "https://annan.invalid/x"}}, "svaret"),
        ({"granskning": granskningen(besked_utan_nasta_steg=True)}, "kunskapen"),
        ({"granskning": granskningen(besked_utan_nasta_steg=None)}, "kunskapen"),
        ({"varv": {**VARVET, "kunskap": {"lage": "vantar_manniska"}}}, "kunskapen"),
        ({"varv": {**VARVET, "kunskap": {"lage": "stangd"}}}, "kunskapen"),
        ({"varv": {"granskare_utslag": {"beslut": "ja", "skal": ["kunskap_saknas"]}}}, "kunskapen"),
        ({"varv": {}}, "kunskapen"),
    ],
)
def test_ett_villkor_som_inte_haller_ger_nej(andra, villkoret):
    ut = alla(**andra)
    assert ut[villkoret] is False and ut["utfall"] == "nej" and not km.haller(ut)
    # Villkoren är oberoende, utom att sett kräver driftsatt, och att beskedet i kunskapen bara går
    # att läsa ur en rapport: utan rapport håller ingen av dem.
    rapport = isinstance(andra.get("granskning", {"utfall": "rapport"}), dict) and         (andra.get("granskning") or {"utfall": "rapport"}).get("utfall") == "rapport"
    for namn in km.VILLKOR:
        if namn == villkoret or (villkoret == "driftsatt" and namn == "sett") or (not rapport and namn == "kunskapen"):
            continue
        assert ut[namn] is True, (villkoret, namn)


def test_en_ihopslagen_kunskapsfil_haller_och_utan_driftsattning_ses_ingenting():
    assert alla(varv={**VARVET, "kunskap": {"lage": "ihopslagen"}})["kunskapen"] is True
    assert alla(driftsatt=False)["sett"] is False


def test_miljons_version_bara_ur_main():
    from types import SimpleNamespace as N

    assert km.miljons_version(N(railway_git_branch="main", railway_git_commit_sha=MILJON)) == MILJON
    assert km.miljons_version(N(railway_git_branch="development", railway_git_commit_sha=MILJON)) is None
    assert km.miljons_version(N(railway_git_branch="main", railway_git_commit_sha="abc")) is None
    assert km.miljons_version(N()) is None
    assert km.main_pa(N(ka_main_pa=True)) and not km.main_pa(N(ka_main_pa="1")) and not km.main_pa(None)


def test_utfallet_pa_varvet_bar_bara_koder_sant_och_tal():
    for fel in ({"utfall": "kanske"}, {"utfall": "ja", "sett": "ja"}, {"utfall": "ja", "text": "x"},
                {"utfall": "ja", "delas_av": -1}, ["ja"]):
        with pytest.raises(ValueError):
            kontrollera_ka_varv_falt({"main_kontroll": fel})
    kontrollera_ka_varv_falt({"main_kontroll": None})


# -- Dirigenten ---------------------------------------------------------------------------


def installningar(**extra):
    return instaellningar(**{"ka_main_pa": True, "railway_git_branch": "main", "railway_git_commit_sha": MILJON,
                             **extra})


MAIN = installningar()


class MainProv(Prov):
    """Provet ur test_dirigent, med fångsten och granskarens modell för kontrollen i main."""

    def __init__(self, svar: str | None = None):
        super().__init__()
        self.fangst = PahittadFangst()
        self.m = pahittade(fangst=self.fangst)
        self.modell = Modell(svar or modellens_svar(stammer_med_kunden="nej",
                                                    granskaren_sag="Knappen Spara fungerar i båda bilderna."))

    async def kor(self, nu=NU, settings=PA):
        return await d.kor(self.s, self.m, settings=settings, nu=nu, avisera=self.avisera, grind=d.las_grind(),
                           modell=underlagsmodell, granskningsmodell=self.modell)


async def _kundens_ja(p: MainProv, settings=MAIN) -> dict:
    """Ett ärende genom första varvet till kunden (utan KA_MAIN_PA), och kundens ja i en runda med
    `settings`."""
    await p.s.create_tenant(slug=SLUG, name="Exempel AB")
    a = await p.s.skapa_plattformsarende(FALT)
    await _ett_varv_till_kunden(p, a)
    v = (await p.varv(a["id"]))[-1]
    await p.s.andra_ka_varv(v["id"], falt={"version": UTV, "ihopslagen_version": UTV}, kraver_lage=("hos_kunden",))
    p.m.github.andringar[v["andringsbegaran"]] = Andring(version=UTV, kontroller="grona", oppen=False, ihopslagen=True)
    await p.s.andra_plattformsarende(a["id"], status="kund_godkand", kraver_status=("redo_att_testa",),
                                     handelse={"typ": "utslag", "meddelande": None, "synlig_for_kund": True,
                                               "aktor": "kund"})
    await p.kor(settings=settings)
    return a


async def _till_kontrollen(p: MainProv, settings=MAIN) -> tuple[dict, dict]:
    a = await _kundens_ja(p, settings=settings)
    v = (await p.varv(a["id"]))[-1]
    await p.s.andra_ka_varv(v["id"], falt={"main_andringsbegaran": MAIN_PR}, kraver_lage=("vantar_main",))
    p.m.github.andringar[MAIN_PR] = Andring(version="m-v1", kontroller="grona", oppen=False, ihopslagen=True,
                                            ihopslagen_som=IHOP)
    await p.kor(settings=settings)  # ihopslagen mot main -> kontroll_main
    return a, (await p.varv(a["id"]))[-1]


def _granskningar_i_main(p: MainProv) -> int:
    return len(p.fangst.anrop)


@pytest.mark.anyio
async def test_brytaren_av_ger_dagens_vag_lost_och_i_development():
    p = MainProv()
    a = await _kundens_ja(p, settings=instaellningar())
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "lost" and v.get("main_kontroll") is None
    assert (await p.arende(a["id"]))["status"] == "i_development"
    assert _granskningar_i_main(p) == 0 and p.m.github.fragor_om_innehall == []


@pytest.mark.anyio
async def test_kundens_ja_vantar_pa_main_och_kunden_ser_i_development():
    p = MainProv()
    a = await _kundens_ja(p)
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "vantar_main"
    arende = await p.arende(a["id"])
    assert arende["status"] == "i_development" and not arende.get("testversion_url")
    assert ("riv_forhandsmiljo", {"arende_id": a["id"]}) in p.m.railway.anrop
    assert kavy_kund(await p.varv(a["id"])) == {"forsok": 1, "av": 3, "i_forhandsvisning": False,
                                                "aterstalls": False, "main": "vantar"}
    # Utan ändringsbegäran mot main (uppgift 8.2 öppnar den) väntar varvet, i upp till sju dagar.
    sedan = datetime.fromisoformat(v["updated_at"])
    for dagar in (1, 6):
        await p.kor(nu=sedan + timedelta(days=dagar), settings=MAIN)
    assert (await p.varv(a["id"]))[-1]["lage"] == "vantar_main"
    # Publiceringen i main-läget startades en gång, och pågår utan ändringsbegäran.
    assert [x[0] for x in p.m.github.anrop].count("publicera_main") == 1
    # Ingen merge mot main görs av dirigenten.
    assert [x for x in p.m.github.anrop if x[0] == "sla_ihop" and x[1]["nummer"] == MAIN_PR] == []
    await p.kor(nu=sedan + timedelta(days=7, minutes=1), settings=MAIN)
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["eskalering"]) == ("eskalerad", "main_vantade_for_lange")
    assert (await p.arende(a["id"]))["status"] == "i_development"
    assert p.aviseringar == [(a["nummer"], "main_vantade_for_lange")]


@pytest.mark.anyio
async def test_en_stangd_andringsbegaran_mot_main_gar_till_en_manniska_med_kortet():
    p = MainProv()
    a = await _kundens_ja(p)
    v = (await p.varv(a["id"]))[-1]
    await p.s.andra_ka_varv(v["id"], falt={"main_andringsbegaran": MAIN_PR}, kraver_lage=("vantar_main",))
    p.m.github.andringar[MAIN_PR] = Andring(version="m-v1", kontroller="grona", oppen=True)
    await p.kor(settings=MAIN)
    assert (await p.varv(a["id"]))[-1]["lage"] == "vantar_main"  # öppen: hennes att slå ihop
    p.m.github.andringar[MAIN_PR] = Andring(version="m-v1", kontroller="grona", oppen=False)
    await p.kor(settings=MAIN)
    varven = await p.varv(a["id"])
    assert (varven[-1]["lage"], varven[-1]["eskalering"]) == ("eskalerad", "main_stangd")
    arende = await p.arende(a["id"])
    assert arende["status"] == "i_development"
    kort = overlamning.kort(arende, varven, [], settings=MAIN)
    assert kort["skal"] == "main_stangd" and kort["steg"] == "ta_rattningen" and kort["kontroll_main"] is None
    assert kort["lagen"] == {"byggt_i_development": True, "slappt_i_main": False, "sett_i_kundens_vy": False}


@pytest.mark.anyio
async def test_kontrollen_vantar_pa_driftsattningen_och_sager_sedan_ute_i_snajp():
    p = MainProv()
    a, v = await _till_kontrollen(p)
    assert v["lage"] == "kontroll_main" and v.get("main_kontroll") is None
    assert kavy_kund(await p.varv(a["id"]))["main"] == "kontroll"
    # Versionen som körs innehåller inte ihopslagningen än: ingen granskning, varvet väntar.
    await p.kor(settings=MAIN)
    assert p.m.github.fragor_om_innehall == [(MILJON, IHOP)]
    assert (await p.varv(a["id"]))[-1]["lage"] == "kontroll_main"
    assert _granskningar_i_main(p) == 0
    assert (await p.arende(a["id"]))["status"] == "i_development"
    # Driftsatt: granskaren ser kundens sida i main, villkoren håller, kunden ser "Ute i Snajp".
    p.m.github.innehall.add((MILJON, IHOP))
    await p.kor(settings=MAIN)
    v = (await p.varv(a["id"]))[-1]
    assert _granskningar_i_main(p) == 1
    assert p.fangst.anrop[0]["adress"] == "http://localhost:3000" + FALT["sida"]
    assert v["lage"] == "lost", v.get("main_kontroll")
    assert v["main_kontroll"] == {"driftsatt": True, "sett": True, "las": True, "andra_kunder": True,
                                  "svaret": True, "kunskapen": True, "delas_av": 1, "utfall": "ja"}
    arende = await p.arende(a["id"])
    assert arende["status"] == "i_main" and not arende.get("testversion_url")
    synliga = [h for h in arende["handelser"] if h.get("status") == "i_main"]
    assert synliga and synliga[-1]["synlig_for_kund"] is True and synliga[-1]["meddelande"] is None
    assert p.aviseringar == []
    # Ingenting av kundens ord i anropen till GitHub.
    anrop = json.dumps(p.m.github.anrop + p.m.github.fragor_om_innehall, ensure_ascii=False, default=str)
    for ord in ("Vårutskick", "Kim Berg", "Knappen blev grå"):
        assert ord not in anrop


@pytest.mark.anyio
async def test_granskaren_ser_fortfarande_felet_i_main_och_ett_manniska_far_kortet():
    p = MainProv(svar=modellens_svar(stammer_med_kunden="ja"))
    p.m.github.innehall.add((MILJON, IHOP))
    a, v = await _till_kontrollen(p)
    await p.kor(settings=MAIN)
    varven = await p.varv(a["id"])
    v = varven[-1]
    assert (v["lage"], v["eskalering"]) == ("eskalerad", "kontroll_main_foll")
    assert v["main_kontroll"]["utfall"] == "nej" and v["main_kontroll"]["sett"] is False
    assert v["main_kontroll"]["driftsatt"] is True
    arende = await p.arende(a["id"])
    assert arende["status"] == "i_development"
    assert p.aviseringar == [(a["nummer"], "kontroll_main_foll")]
    kort = overlamning.kort(arende, varven, await p.s.list_granskningar(a["id"]), settings=MAIN)
    assert kort["skal"] == "kontroll_main_foll" and kort["steg"] == "ta_rattningen"
    assert kort["kontroll_main"]["sett"] is False and kort["kontroll_main"]["driftsatt"] is True
    assert kort["lagen"] == {"byggt_i_development": True, "slappt_i_main": True, "sett_i_kundens_vy": False}


@pytest.mark.anyio
async def test_en_miljo_som_inte_ar_byggd_ur_main_sager_aldrig_ute_i_snajp():
    p = MainProv()
    utv = installningar(railway_git_branch="development")
    # Fram till kontrollen i main-miljön: i en annan miljö öppnas ingenting mot main (uppgift 8.2).
    a, v = await _till_kontrollen(p)
    p.m.github.innehall.add((MILJON, IHOP))
    await p.kor(settings=utv)
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["eskalering"]) == ("eskalerad", "kontroll_main_foll")
    assert v["main_kontroll"]["driftsatt"] is False and v["main_kontroll"]["sett"] is False
    assert _granskningar_i_main(p) == 0
    assert (await p.arende(a["id"]))["status"] == "i_development"


@pytest.mark.anyio
async def test_en_fraga_till_kunden_under_tiden_haller_tillbaka_ute_i_snajp():
    p = MainProv()
    p.m.github.innehall.add((MILJON, IHOP))
    a = await _kundens_ja(p)
    v = (await p.varv(a["id"]))[-1]
    await p.s.andra_ka_varv(v["id"], falt={"main_andringsbegaran": MAIN_PR}, kraver_lage=("vantar_main",))
    p.m.github.andringar[MAIN_PR] = Andring(version="m-v1", kontroller="grona", oppen=False, ihopslagen=True,
                                            ihopslagen_som=IHOP)
    await p.kor(settings=MAIN)  # -> kontroll_main
    # En människa ställde en fråga till kunden innan kontrollen: svaret går inte att ge i ordning.
    await p.s.andra_plattformsarende(a["id"], status="behover_mer",
                                     handelse={"typ": "status", "meddelande": "Fråga", "synlig_for_kund": True,
                                               "aktor": "plattformsadmin"})
    await p.kor(settings=MAIN)
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["main_kontroll"]["svaret"]) == ("eskalerad", False)
    assert v["main_kontroll"]["sett"] is True
    # Kortet: granskaren såg kundens sida i main, så det läget står som sett.
    varven = await p.varv(a["id"])
    kort = overlamning.kort(await p.arende(a["id"]), varven, await p.s.list_granskningar(a["id"]), settings=MAIN)
    assert kort["lagen"] == {"byggt_i_development": True, "slappt_i_main": True, "sett_i_kundens_vy": True}


@pytest.mark.anyio
async def test_pausen_haller_kontrollen_och_tidsgransen_galler_utan_paus():
    p = MainProv()
    p.m.github.innehall.add((MILJON, IHOP))
    a = await _kundens_ja(p)
    v = (await p.varv(a["id"]))[-1]
    await p.s.andra_ka_varv(v["id"], falt={"main_andringsbegaran": MAIN_PR}, kraver_lage=("vantar_main",))
    p.m.github.andringar[MAIN_PR] = Andring(version="m-v1", kontroller="grona", oppen=False, ihopslagen=True,
                                            ihopslagen_som=IHOP)
    await p.s.andra_ka_installningar(falt={"pausad": True, "pausad_at": NU})
    await p.kor(settings=MAIN)  # vantar_main läser ändringsbegäran även i pausen -> kontroll_main
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "kontroll_main"
    sedan = datetime.fromisoformat(v["updated_at"])
    await p.kor(nu=sedan + timedelta(hours=2), settings=MAIN)
    assert (await p.varv(a["id"]))[-1]["lage"] == "kontroll_main" and _granskningar_i_main(p) == 0
    # Utan paus, och driftsättningen kom aldrig: efter 45 minuter tar en människa ärendet.
    await p.s.andra_ka_installningar(falt={"pausad": False, "aterupptagen_at": sedan + timedelta(hours=2)})
    p.m.github.innehall.clear()
    await p.kor(nu=sedan + timedelta(hours=2, minutes=46), settings=MAIN)
    v = (await p.varv(a["id"]))[-1]
    assert (v["lage"], v["eskalering"]) == ("eskalerad", "kontroll_main_foll")
    assert not d.sakringen_har_gatt([v, v, v], fel_i_rad=3)


def test_varje_nytt_skal_har_ett_steg_pa_kortet():
    assert {"main_stangd", "main_vantade_for_lange", "kontroll_main_foll"} <= set(overlamning.NASTA_STEG)
