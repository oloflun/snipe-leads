"""Kopplingen mellan granskarens delar (K3): dirigenten startar granskningen, och vyns antal
når jämförelsen databasen mot appen (planen 2026-12-13, uppgift 2.2 till 2.5).

Med `GRANSKARE_PA` på utfärdar dirigenten en biljett för ett ärende i `mottagen` utan
granskning, anropar fångsten för ärendets sida, skriver rapporten och sparar granskningen.
Faller något blir det en sparad överlämning med sitt skäl, så att dirigenten aldrig väntar
för evigt. En granskning per ärende, och pausen och spärren gäller som för allt annat
dirigenten startar.

Påhittade motparter, påhittad fångst, påhittad modell och minneslagringen: inget når nätet,
GitHub, Claude eller Vertex. Alla namn och värden är påhittade.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from types import SimpleNamespace

import httpx
import pytest

from app.granskare import miljolage
from app.granskare import rapport as r
from app.granskare.granskning import granska, sidans_adress
from app.ka import dirigent as d
from app.ka.motparter import FangstHttp, FangstenFoll, riktig_fangst, riktiga_motparter
from app.ka.pahittade import PahittadFangst, pahittad_fangst, pahittade
from app.storage.memory import MemoryStorage

pytestmark = pytest.mark.anyio

NU = datetime.now(timezone.utc)
BAS_URL = "http://localhost:3000"
SLUG = "provbolag-ab"
ARBETSYTA = "00000000-0000-4000-8000-0000000000bb"
FALT = {
    "rapportor_user_id": "00000000-0000-4000-8000-000000000002", "rapportor_namn": "Test Person",
    "kund_workspace_id": ARBETSYTA, "kund_tenant_slug": SLUG,
    "vy": "egen", "roll": "owner", "sida": "/dashboard/leads/kampanjer",
    "gjorde": "Tryckte på Spara.", "hande": "Knappen blev grå.", "vantade": "Att det sparas.",
}
INKORGARNAS_SIDA = "/dashboard/installningar/inkorgar"


def instaellningar(**extra) -> SimpleNamespace:
    """Tjänstens inställningar som dirigenten, sessionen, miljöns läge och rapporten läser.
    Lokalt: ingen riktig kunddata, så rapportens modellsteg får köras med den påhittade."""
    varden = {"ka_pa": True, "granskare_pa": True, "publik_bas_url": BAS_URL, "riktig": False,
              "vision_model": "prov-modell", "google_service_account_json": "", "google_cloud_region": "europe-north1",
              "vertex_bild_region": "", "hjalp_tenant_slug": "snajp-hjalp"}
    varden.update(extra)
    ns = SimpleNamespace(**varden)
    ns.har_riktig_kunddata = lambda: ns.riktig
    ns.bildregion = lambda: (ns.vertex_bild_region or "").strip() or ns.google_cloud_region
    return ns


PA = instaellningar()


def modellens_svar(kategori: str = "granssnitt", **andra) -> str:
    falt = {"kategori": kategori, "slag": "fel", "kunden_sager": "Knappen blir grå.",
            "granskaren_sag": "Knappen Spara är grå i båda bilderna.", "stammer_med_kunden": "ja",
            "kontrollfraga": "", "besked_utan_nasta_steg": False, "ror": [], "visshet": "hog"}
    falt.update(andra)
    return json.dumps(falt)


class Modell:
    """Påhittad modell för rapporten. Räknar anropen och minns vad den fick."""

    def __init__(self, svar: str | None = None):
        self.svar = svar or modellens_svar()
        self.anrop: list[list[dict]] = []

    async def __call__(self, meddelanden):
        self.anrop.append(meddelanden)
        return self.svar


async def underlagsmodell(_):
    return json.dumps({"steg": "1. Öppna Leads › Kampanjer. 2. Tryck Spara.", "vantat": "Att det sparas.",
                       "faktiskt": "Knappen blir grå.", "kategori": "granssnitt"})


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def utan_paus(monkeypatch):
    monkeypatch.setattr(miljolage, "PAUS_SEKUNDER", 0)


class Prov:
    def __init__(self, *, fangst: PahittadFangst | None = None, modell: Modell | None = None):
        self.s = MemoryStorage()
        self.fangst = fangst if fangst is not None else PahittadFangst()
        self.m = pahittade(fangst=self.fangst)
        self.modell = modell or Modell()
        self.aviseringar: list[tuple[str, str]] = []

    async def avisera(self, arende, kod):
        self.aviseringar.append((arende["nummer"], kod))

    async def kor(self, settings=PA):
        return await d.kor(self.s, self.m, settings=settings, nu=NU, avisera=self.avisera, grind=d.las_grind(),
                           modell=underlagsmodell, granskningsmodell=self.modell)

    async def kund(self) -> dict:
        return await self.s.create_tenant(slug=SLUG, name="Provbolag AB")

    async def arende(self, **falt) -> dict:
        return await self.s.skapa_plattformsarende({**FALT, **falt})

    async def varv(self, arende_id):
        return await self.s.list_ka_varv(arende_ids=[arende_id])

    def kodningar(self):
        return [k for namn, k in self.m.claude.anrop if namn == "starta_kodning"]


# -- 1. Fångsten som motpart ---------------------------------------------------------


class Natet:
    def __init__(self, svar: httpx.Response | Exception):
        self.svar = svar
        self.anrop: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.anrop.append(request)
        if isinstance(self.svar, Exception):
            raise self.svar
        return self.svar


BILJETT = "snajp_gbilj_" + "A" * 43


async def test_fangsten_anropas_med_nyckeln_biljetten_och_adressen():
    natet = Natet(httpx.Response(200, json=pahittad_fangst()))
    fangst = FangstHttp(url="http://granskare.prov:8080/", nyckel="delad-nyckel",
                        transport=httpx.MockTransport(natet))
    svar = await fangst.fanga(adress=f"{BAS_URL}/dashboard/leads", biljett=BILJETT)
    assert set(svar["bilder"]) == {"bred", "telefon"}
    [anrop] = natet.anrop
    assert anrop.method == "POST" and str(anrop.url) == "http://granskare.prov:8080/fanga"
    assert anrop.headers["authorization"] == "Bearer delad-nyckel"
    assert anrop.headers["x-granskare-biljett"] == BILJETT
    assert json.loads(anrop.content) == {"adress": f"{BAS_URL}/dashboard/leads"}
    # Biljetten följer aldrig med i adressen eller kroppen.
    assert BILJETT not in str(anrop.url) and BILJETT not in anrop.content.decode()


def test_fangsten_har_en_tidsgrans_over_tjanstens_egen():
    fangst = FangstHttp(url="http://granskare.prov:8080", nyckel="k")
    # Tjänsten ger upp efter 90 sekunder (granskare/src/fangst.js); anropet väntar lite längre, aldrig för evigt.
    assert 90 < fangst.tidsgrans.read <= 300 and fangst.tidsgrans.connect <= 15


@pytest.mark.parametrize("status,kropp,kod", [
    (503, {"fel": "avstangd"}, "avstangd"),
    (422, {"fel": "biljett_nekad"}, "biljett_nekad"),
    (504, {"fel": "tidsgrans"}, "tidsgrans"),
    (500, {"fel": "Något med en mejladress anna@exempel.se"}, "okant"),
    (502, "inte json", "okant"),
    (200, {"fel": "internt"}, "internt"),
    (200, ["inte", "ett", "objekt"], "fel_form"),
])
async def test_ett_fel_fran_fangsten_blir_en_kod(status, kropp, kod):
    svar = httpx.Response(status, json=kropp) if not isinstance(kropp, str) else httpx.Response(status, text=kropp)
    fangst = FangstHttp(url="http://granskare.prov", nyckel="delad-nyckel", transport=httpx.MockTransport(Natet(svar)))
    with pytest.raises(FangstenFoll) as fel:
        await fangst.fanga(adress=f"{BAS_URL}/x", biljett=BILJETT)
    assert fel.value.kod == kod
    assert "delad-nyckel" not in str(fel.value) and BILJETT not in str(fel.value)


async def test_ett_natfel_blir_en_kod_utan_hemligheter():
    natet = Natet(httpx.ConnectError("ingen väg"))
    fangst = FangstHttp(url="http://granskare.prov", nyckel="delad-nyckel", transport=httpx.MockTransport(natet))
    with pytest.raises(FangstenFoll) as fel:
        await fangst.fanga(adress=f"{BAS_URL}/x", biljett=BILJETT)
    assert fel.value.kod == "natfel" and "delad-nyckel" not in str(fel.value)


def test_riktig_fangst_kraver_brytaren_adressen_och_nyckeln():
    alla = {"granskare_pa": True, "granskare_url": "http://granskare.railway.internal:8080",
            "granskare_nyckel": "delad-nyckel"}
    byggd = riktig_fangst(SimpleNamespace(**alla))
    assert isinstance(byggd, FangstHttp) and byggd.url == alla["granskare_url"]
    for falt, varde in (("granskare_pa", False), ("granskare_url", ""), ("granskare_nyckel", ""),
                        ("granskare_url", "ftp://granskare"), ("granskare_url", "http://anv:los@granskare")):
        assert riktig_fangst(SimpleNamespace(**{**alla, falt: varde})) is None


def test_riktiga_motparter_bar_fangsten_och_klarar_sig_utan_den():
    alla = {"ka_pa": True, "ka_korar_repo": "exempel/korare", "ka_korar_nyckel": "n", "ka_github_repo": "exempel/snajp",
            "ka_railway_projekt": "p", "ka_railway_nyckel": "r", "ka_appens_ursprung": "https://app.exempel",
            "granskare_pa": True, "granskare_url": "http://granskare.prov", "granskare_nyckel": "k"}
    assert isinstance(riktiga_motparter(SimpleNamespace(**alla)).fangst, FangstHttp)
    utan = riktiga_motparter(SimpleNamespace(**{**alla, "granskare_url": ""}))
    assert utan is not None and utan.fangst is None


def test_installningarna_ar_tomma_som_standard():
    from app.config import Settings

    s = Settings()
    assert s.granskare_url == "" and s.granskare_nyckel == "" and s.granskare_pa is False
    assert riktig_fangst(s) is None


def test_namnen_star_i_deploy_utan_varden():
    from pathlib import Path

    text = (Path(__file__).resolve().parents[3] / "DEPLOY.md").read_text(encoding="utf-8")
    for namn in ("GRANSKARE_PA", "GRANSKARE_URL", "GRANSKARE_NYCKEL"):
        assert f"`{namn}`" in text


# -- 2. Sidans adress ---------------------------------------------------------------


@pytest.mark.parametrize("bas,sida,ut", [
    ("http://localhost:3000", "/dashboard/leads", "http://localhost:3000/dashboard/leads"),
    ("https://app.exempel.se/", "/dashboard", "https://app.exempel.se/dashboard"),
    ("https://app.exempel.se/stig", "/dashboard", "https://app.exempel.se/dashboard"),
    ("", "/dashboard", None),
    ("ftp://app.exempel.se", "/dashboard", None),
    ("https://app.exempel.se", "//annan.exempel/x", None),
    ("https://app.exempel.se", "/x?id=7", None),
    ("https://app.exempel.se", "dashboard", None),
    ("https://app.exempel.se", "", None),
])
def test_sidans_adress_ar_appens_ursprung_och_arendets_sokvag(bas, sida, ut):
    assert sidans_adress(SimpleNamespace(publik_bas_url=bas), sida) == ut


# -- 3. Dirigenten startar granskningen --------------------------------------------


async def test_dirigenten_utfardar_biljetten_anropar_fangsten_och_sparar_rapporten():
    p = Prov()
    await p.kund()
    a = await p.arende()
    await p.kor()
    [anrop] = p.fangst.anrop
    assert anrop["adress"] == BAS_URL + FALT["sida"]
    # Biljetten är utfärdad för ärendet, och bara dess summa är sparad.
    [rad] = p.s._granskarbiljetter().values()
    assert rad["arende_id"] == a["id"] and rad["biljett_hash"] == hashlib.sha256(anrop["biljett"].encode()).hexdigest()
    [g] = await p.s.list_granskningar(a["id"])
    assert g["utfall"] == "rapport" and g["rapport"]["kategori"] == "granssnitt"
    assert g["rapport"]["bilder"] == ["bred", "telefon"]
    assert len(p.modell.anrop) == 1


async def test_en_granskning_per_arende():
    p = Prov()
    await p.kund()
    a = await p.arende()
    for _ in range(3):
        await p.kor()
    assert len(p.fangst.anrop) == 1 and len(await p.s.list_granskningar(a["id"])) == 1


async def test_ett_arende_med_en_granskning_granskas_inte_igen():
    p = Prov()
    await p.kund()
    a = await p.arende()
    await p.s.spara_granskning(arende_id=a["id"], varv=None, utfall="overlamning", skal="fangsten_foll",
                               rapport={}, modell=None, bild_bred=None, bild_telefon=None, bilder_gallras_at=NU)
    await p.kor()
    assert p.fangst.anrop == []


async def test_sorteringen_tar_rapporten_i_samma_runda_och_en_rattning_nar_agenten():
    p = Prov()
    await p.kund()
    a = await p.arende()
    await p.kor()
    await p.kor()
    [v] = await p.varv(a["id"])
    assert v["lage"] == "kodar" and len(p.kodningar()) == 1


async def test_ett_miljoarende_ur_rapporten_nar_aldrig_agenten():
    p = Prov(modell=Modell(modellens_svar("miljo")))
    await p.kund()
    a = await p.arende()
    await p.kor()
    await p.kor()
    [v] = await p.varv(a["id"])
    assert v["lage"] == "eskalerad" and v["eskalering"] == "spar_miljo" and p.kodningar() == []


@pytest.mark.parametrize("fall", ["fangsten_faller", "fangsten_saknas", "adressen_saknas", "kunden_saknas",
                                  "modellen_faller", "fel_form"])
async def test_nar_nagot_faller_blir_det_en_overlamning_och_en_manniska(fall):
    fangst = PahittadFangst(svar=FangstenFoll("tidsgrans") if fall == "fangsten_faller" else None)

    async def fallande(_):
        raise RuntimeError("modellen svarar inte")

    modell = Modell("inte json") if fall == "fel_form" else None
    p = Prov(fangst=fangst, modell=modell)
    if fall == "fangsten_saknas":
        p.m = pahittade()
    if fall == "modellen_faller":
        p.modell = fallande
    if fall != "kunden_saknas":
        await p.kund()
    settings = instaellningar(publik_bas_url="") if fall == "adressen_saknas" else PA
    a = await p.arende()
    await p.kor(settings=settings)
    [g] = await p.s.list_granskningar(a["id"])
    vantat = {"modellen_faller": "modellen_foll", "fel_form": "fel_form"}.get(fall, "fangsten_foll")
    assert g["utfall"] == "overlamning" and g["skal"] == vantat
    # Ingen biljett och inget anrop när adressen, kunden eller fångsten saknas.
    if fall in ("adressen_saknas", "kunden_saknas", "fangsten_saknas"):
        assert p.fangst.anrop == []
    if fall in ("adressen_saknas", "fangsten_saknas"):
        assert p.s._granskarbiljetter() == {}
    # Dirigenten väntar inte: ärendet går till en människa och aldrig till agenten.
    [v] = await p.varv(a["id"])
    assert v["lage"] == "eskalerad" and v["eskalering"] == "spar_oklart" and p.kodningar() == []
    await p.kor(settings=settings)
    assert len(await p.s.list_granskningar(a["id"])) == 1


async def test_ett_fel_i_rapportsteget_blir_anda_en_sparad_overlamning(monkeypatch):
    p = Prov()
    await p.kund()
    a = await p.arende()

    async def trasig(*_a, **_k):
        raise RuntimeError("oväntat")

    monkeypatch.setattr(r, "skriv_rapport", trasig)
    await p.kor()
    [g] = await p.s.list_granskningar(a["id"])
    assert g["utfall"] == "overlamning" and g["skal"] == "modellen_foll" and g["har_bilder"] is False


async def test_pausen_och_sparren_startar_ingen_granskning():
    sparrar: list[str] = []

    async def avisera_sparr(kod):
        sparrar.append(kod)

    # Pausen ur inställningarna, och månadstaket som spärr (taket noll är redan nått).
    for falt, settings in (({"pausad": True}, PA), ({}, instaellningar(ka_tak_ore_manad=0))):
        p = Prov()
        await p.kund()
        a = await p.arende()
        if falt:
            await p.s.andra_ka_installningar(falt=falt)
        logg = await d.kor(p.s, p.m, settings=settings, nu=NU, avisera=p.avisera, grind=d.las_grind(),
                           modell=underlagsmodell, granskningsmodell=p.modell, avisera_sparr=avisera_sparr)
        assert any("tas inte" in rad for rad in logg)
        assert p.fangst.anrop == [] and p.s._granskarbiljetter() == {}
        assert await p.s.list_granskningar(a["id"]) == []
    assert sparrar == ["manadstaket"]


async def test_brytaren_av_startar_ingen_granskning():
    p = Prov()
    await p.kund()
    a = await p.arende()
    await p.kor(settings=instaellningar(granskare_pa=False))
    assert p.fangst.anrop == [] and await p.s.list_granskningar(a["id"]) == []
    assert len(await p.varv(a["id"])) == 1


async def test_bara_ett_arende_i_mottagen_granskas():
    p = Prov()
    await p.kund()
    a = await p.arende()
    await p.s.andra_plattformsarende(a["id"], status="behover_mer", handelse={"typ": "status", "aktor": "admin"})
    await p.kor()
    assert p.fangst.anrop == []


async def test_fangstens_svar_sparas_inte_och_nar_bara_modellen_genom_rapporten():
    hemlig = "Kundens kund: Bertil Exempelsson, bertil@exempel.se"
    fangst = PahittadFangst(svar=pahittad_fangst(svar=[{
        "vy": "bred", "metod": "GET", "url": f"{BAS_URL}/api/snajp-support/crm/x", "typ": "fetch", "status": 200,
        "innehallstyp": "application/json", "kropp": json.dumps({"rader": [hemlig]})}]))
    p = Prov(fangst=fangst)
    await p.kund()
    a = await p.arende()
    await p.kor()
    [g] = await p.s.list_granskningar(a["id"])
    assert hemlig not in json.dumps(g["rapport"], ensure_ascii=False)
    assert all(hemlig not in json.dumps(v, ensure_ascii=False, default=str) for v in await p.varv(a["id"]))


async def test_granska_faller_aldrig_pa_fangsten():
    s = MemoryStorage()
    await s.create_tenant(slug=SLUG, name="Provbolag AB")
    a = await s.skapa_plattformsarende(dict(FALT))
    fangst = PahittadFangst(svar=ConnectionError("påhittat nätfel"))
    rad = await granska(s, a, fangst, settings=PA, nu=NU, modell=Modell())
    assert rad["utfall"] == "overlamning" and rad["skal"] == "fangsten_foll"


# -- 4. Vyns antal ------------------------------------------------------------------


def _listsvar(vag: str, kropp, *, status: int = 200, vy: str = "bred") -> dict:
    return {"vy": vy, "metod": "GET", "url": f"{BAS_URL}{vag}?t=1", "typ": "fetch", "status": status,
            "innehallstyp": "application/json", **({"kropp": json.dumps(kropp)} if kropp is not None else {})}


INKORGAR = "/api/snajp-support/inbox/mailboxes"
AVSANDARE = "/api/snajp-support/mejl"


@pytest.mark.parametrize("sida,svar,ut", [
    (INKORGARNAS_SIDA, [_listsvar(INKORGAR, {"mailboxes": []})], 0),
    (INKORGARNAS_SIDA, [_listsvar(INKORGAR, {"mailboxes": [{}, {}]}),
                        _listsvar(INKORGAR, {"mailboxes": [{}, {}]}, vy="telefon")], 2),
    (INKORGARNAS_SIDA, [_listsvar(INKORGAR, {"detail": "nekad"}, status=403)], 0),
    (INKORGARNAS_SIDA, [_listsvar(INKORGAR, {"detail": "fel"}, status=500)], None),
    (INKORGARNAS_SIDA, [_listsvar(INKORGAR, None)], None),
    (INKORGARNAS_SIDA, [_listsvar(INKORGAR, {"mailboxes": "inte en lista"})], None),
    (INKORGARNAS_SIDA, [_listsvar(INKORGAR, {"mailboxes": []}),
                        _listsvar(INKORGAR, {"mailboxes": [{}]}, vy="telefon")], None),
    (INKORGARNAS_SIDA, [], None),
    ("/dashboard/mejl/avsandare", [_listsvar(AVSANDARE, {"avsandare": [{}, {}, {}]})], 3),
    ("/dashboard/leads/kampanjer", [_listsvar(INKORGAR, {"mailboxes": []})], None),
])
def test_vyns_antal_lases_ur_svaren_sidan_fick(sida, svar, ut):
    assert miljolage.vyns_antal(sida, svar) == ut


def test_vyns_antal_raknar_bara_las_ur_fangstens_egna_svar():
    # En skrivning eller ett svar på en annan väg räknas aldrig.
    post = {**_listsvar(INKORGAR, {"mailboxes": []}), "metod": "POST"}
    annan = _listsvar("/api/snajp-support/inbox/mailboxes/upptack", {"mailboxes": []})
    assert miljolage.vyns_antal(INKORGARNAS_SIDA, [post, annan]) is None
    assert miljolage.vyns_antal(INKORGARNAS_SIDA, "inte en lista") is None


async def _med_inkorgar(p: Prov, antal: int) -> None:
    async def list_mailboxes(_tid):
        return [{"provider": "imap", "status": "active", "imap_host": "imap.exempel.se"} for _ in range(antal)]

    p.s.list_mailboxes = list_mailboxes  # type: ignore[method-assign]


async def test_en_tom_lista_i_vyn_dar_raderna_finns_ar_en_behorighet_till_en_manniska():
    fangst = PahittadFangst(svar=pahittad_fangst(svar=[_listsvar(INKORGAR, {"mailboxes": []})]))
    p = Prov(fangst=fangst)
    await p.kund()
    await _med_inkorgar(p, 2)
    a = await p.arende(sida=INKORGARNAS_SIDA)
    await p.kor()
    [g] = await p.s.list_granskningar(a["id"])
    assert g["rapport"]["vyns_antal"] == 0
    [v] = await p.varv(a["id"])
    assert v["lage"] == "eskalerad" and v["eskalering"] == "spar_sakerhet" and p.kodningar() == []
    assert v["bedomning"]["lage"]["behorighet"] == "skiljer"


async def test_vyns_antal_nar_jamforelsen_aven_nar_ett_annat_arende_last_laget_forst():
    # Två kunder på samma sida, båda utan granskning. Klassen läser det andra ärendets läge
    # medan det första sorteras, innan det andra granskats: det andra ärendets egen
    # granskning ska ändå nå jämförelsen när det sorteras.
    fangst = PahittadFangst(svar=pahittad_fangst(svar=[_listsvar(INKORGAR, {"mailboxes": []})]))
    p = Prov(fangst=fangst)
    await p.kund()
    await p.s.create_tenant(slug="provbolag-tva", name="Provbolag Två AB")
    await _med_inkorgar(p, 2)
    forsta = await p.arende(sida=INKORGARNAS_SIDA)
    andra = await p.arende(sida=INKORGARNAS_SIDA, kund_tenant_slug="provbolag-tva",
                           kund_workspace_id="00000000-0000-4000-8000-0000000000cc")
    await p.kor()
    for a in (forsta, andra):
        [v] = await p.varv(a["id"])
        assert v["bedomning"]["lage"]["behorighet"] == "skiljer", a["nummer"]


async def test_samma_rader_i_vyn_och_databasen_ar_ingen_behorighet():
    fangst = PahittadFangst(svar=pahittad_fangst(svar=[_listsvar(INKORGAR, {"mailboxes": [{}, {}]})]))
    p = Prov(fangst=fangst)
    await p.kund()
    await _med_inkorgar(p, 2)
    a = await p.arende(sida=INKORGARNAS_SIDA)
    await p.kor()
    [v] = await p.varv(a["id"])
    # Inkorgarna är kopplade med app-lösenord och SMTP-låset är av här, så ärendet går till en
    # människa som miljöärende. Behörigheten påstås inte: vyn och databasen har samma rader.
    assert v["bedomning"]["lage"]["behorighet"] == "lika" and v["eskalering"] != "spar_sakerhet"


# -- 5. Fasens slutprov: från anmälan till sorteringen ------------------------------


async def test_fasens_slutprov_fran_anmalan_till_rapport_med_tva_bilder_och_sorteringen(monkeypatch):
    """Ett påhittat ärende anmäls genom hjälprutans väg, dirigenten utfärdar biljetten,
    den påhittade fångsten tar två bilder, den påhittade modellen skriver rapporten, och
    sorteringen skickar rättningen vidare till den kodande agenten."""
    from httpx import ASGITransport, AsyncClient

    from app.api import plattformsarenden
    from app.main import app
    from tests.api.test_plattformsarenden import MASTER, hjalpnyckel
    from tests.api.test_plattformsarenden import rapport as felrapport

    async def falsk(**_kw):
        return True

    monkeypatch.setattr(plattformsarenden, "skicka_felrapport", falsk)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            kunden = felrapport()
            svar = await c.post("/api/keys", headers=MASTER, json={
                "tenant_name": "Provkund", "slug": kunden["kund_tenant_slug"], "kraver_avtal": False})
            assert svar.status_code == 201, svar.text
            hjalp = await hjalpnyckel(c)
            skapad = await c.post("/api/plattformsarenden", headers=hjalp, json=kunden)
            assert skapad.status_code in (200, 201), skapad.text
            arende_id = skapad.json()["id"]
            s = app.state.storage
            fangst = PahittadFangst()
            modell = Modell()
            m = pahittade(fangst=fangst)
            for _ in range(2):
                await d.kor(s, m, settings=PA, nu=NU, avisera=_tyst, grind=d.las_grind(), modell=underlagsmodell,
                            granskningsmodell=modell)
            [anrop] = fangst.anrop
            assert anrop["adress"] == BAS_URL + kunden["sida"]
            [g] = await s.list_granskningar(arende_id)
            assert g["utfall"] == "rapport" and g["rapport"]["bilder"] == ["bred", "telefon"]
            # Två bilder sparade på ärendet, med gallringen satt.
            [rad] = [x for x in s._granskningar() if x["arende_id"] == arende_id]
            assert rad["bild_bred"].startswith("data:image/png;base64,")
            assert rad["bild_telefon"].startswith("data:image/png;base64,")
            assert rad["bilder_gallras_at"]
            # Modellen fick bilderna som bilder, och kundens anmälan som opålitlig text.
            [meddelanden] = modell.anrop
            delar = meddelanden[1]["content"]
            assert sum(1 for x in delar if x.get("type") == "image_url") == 2
            # Sorteringen: en rättning i gränssnittet går vidare till den kodande agenten.
            [v] = await s.list_ka_varv(arende_ids=[arende_id])
            assert v["lage"] == "kodar"
            assert [n for n, _ in m.claude.anrop] == ["starta_kodning"]


async def _tyst(_a, _k):
    return None
