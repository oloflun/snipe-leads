"""P9, tillägg D: inlägg på bolagets LinkedIn-sida via Apify, byggt men avslaget.

Inget test anropar Apify eller LinkedIn: `apify._natet` ersätts i varje test av en
funktion som fäller testet, och de tester som behöver ett svar får en stubbklient.
"""

from __future__ import annotations

import ast
import re
from datetime import date, timedelta
from pathlib import Path

import pytest

from app.leads import sidhamtning
from app.leads.sources import apify, handelser
from app.storage.memory import MemoryStorage

APP = Path(__file__).resolve().parents[2] / "app"
_RIKTIGT_NAT = apify._natet
IDAG = date(2026, 12, 7)
SIDA = "https://www.linkedin.com/company/exempelbolaget/"
BOLAG = {"company_name": "Exempelbolaget AB", "orgnr": "556000-0000", "ort": "Umeå", "website": "https://exempelbolaget.test"}
MATERIAL = (
    "# Exempelbolaget\nVi bygger hus i Umeå.\n"
    "Följ oss: https://www.linkedin.com/company/exempelbolaget och https://www.facebook.com/exempelbolaget\n"
)


def _dag(dagar_sedan: int) -> str:
    return (IDAG - timedelta(days=dagar_sedan)).isoformat()


#: Förvalets format (curly/linkedin-company-posts-scraper), med påhittade värden.
SVAR = [
    {"text": "Vi har öppnat ett nytt kontor i Luleå. Välkommen in!", "published_at": f"{_dag(5)}T10:00:00Z",
     "post_url": "https://www.linkedin.com/posts/exempelbolaget_nytt-kontor-1", "is_repost": False,
     "company_name": "Exempelbolaget AB", "company_url": SIDA},
    {"text": "En delning av någon annans inlägg.", "published_at": f"{_dag(2)}T10:00:00Z",
     "post_url": "https://www.linkedin.com/posts/annan_inlagg-2", "is_repost": True,
     "original_author": {"name": "Någon Annan"}},
    {"text": "Ett gammalt inlägg.", "published_at": f"{_dag(120)}T10:00:00Z",
     "post_url": "https://www.linkedin.com/posts/exempelbolaget_gammalt-3", "is_repost": False},
]


@pytest.fixture(autouse=True)
def inget_nat(monkeypatch):
    async def fall(*_a, **_k):
        raise AssertionError("ett riktigt Apify-anrop i testet")

    monkeypatch.setattr(apify, "_natet", fall)


@pytest.fixture
def anyio_backend():
    return "asyncio"


class Klient:
    def __init__(self, status: int = 200, svar=SVAR):
        self.anrop: list[tuple] = []
        self.status, self.svar = status, svar

    async def __call__(self, url, huvuden, kropp):
        self.anrop.append((url, huvuden, kropp))
        return self.status, self.svar


async def _kund(storage, *, pa: bool = True) -> str:
    tid = (await storage.list_tenants())[0]["id"]
    if pa:
        await storage.satt_agent_installning(tid, agent_type="leads", nyckel=apify.BRYTARE, varde=True)
    return tid


# -- Sidan, anropet och svaret ----------------------------------------------


def test_bolagssidan_hittas_i_sajtens_material_och_bara_en():
    assert apify.linkedin_sida(MATERIAL, BOLAG) == SIDA
    assert apify.linkedin_sida("se https://se.linkedin.com/company/Exempelbolaget/about", BOLAG) == SIDA
    assert apify.linkedin_sida("Följ oss på https://www.linkedin.com/company/exempelbolaget.", BOLAG) == SIDA
    # En personprofil, en skola eller en visningssida är ingen bolagssida.
    for annat in ("https://www.linkedin.com/in/kim-exempel", "https://www.linkedin.com/school/exempelbolaget",
                  "https://www.linkedin.com/showcase/exempelbolaget", "ingen länk alls", ""):
        assert apify.linkedin_sida(annat, BOLAG) is None
    # En koncern som länkar till två bolagssidor som båda liknar bolaget: ingen väljs.
    assert apify.linkedin_sida(MATERIAL + " https://www.linkedin.com/company/exempelbolaget-norr", BOLAG) is None


def test_bolagssidans_namn_utan_kodning_eller_punkter():
    """Småsak 2: en %-kodad väg (till /in/) följer aldrig med till skraparen."""
    for kodad in ("https://www.linkedin.com/company/exempelbolaget%2F..%2F..%2Fin%2Fanna-svensson",
                  "https://www.linkedin.com/company/exempelbolaget.x/in/anna"):
        assert apify.linkedin_sida(f"Följ oss {kodad}", BOLAG) is None


def test_en_webbyras_sida_i_foten_valjs_inte():
    """Småsak 3: sidan ska likna bolagets namn eller domän."""
    material = "# Exempelbolaget\nVi bygger hus.\n\nWebbplats av Byrån – https://www.linkedin.com/company/byran-webbdesign"
    assert apify.linkedin_sida(material, BOLAG) is None
    assert apify.linkedin_sida(material + " https://www.linkedin.com/company/exempelbolaget-ab", BOLAG) == (
        "https://www.linkedin.com/company/exempelbolaget-ab/"
    )
    # Domänen räcker när namnet skiljer sig: "Exempelbolaget AB" på bygg-exempel.test.
    assert apify.linkedin_sida("https://www.linkedin.com/company/bygg-exempel",
                               {**BOLAG, "website": "https://www.bygg-exempel.test"}) == "https://www.linkedin.com/company/bygg-exempel/"


def test_anropet_har_tak_och_ber_bara_om_bolagssidans_inlagg():
    url, huvuden, kropp = apify.anrop(SIDA, aktor_namn=apify.STANDARDAKTOR, nyckel="hemlig")
    assert url.startswith("https://api.apify.com/v2/actors/curly~linkedin-company-posts-scraper/run-sync-get-dataset-items?")
    assert f"maxItems={apify.MAX_INLAGG}" in url and "maxTotalChargeUsd=0.01" in url
    # Researchjobbet väntar högst en minut (småsak 4), skraparen stannar före.
    assert "timeout=50" in url and apify.APIFY_TIDSGRANS_S < apify.TIDSGRANS_S <= 60
    assert huvuden["Authorization"] == "Bearer hemlig" and "hemlig" not in url
    assert kropp == {"companies": [SIDA], "maxResultsPerUrl": 10}
    _, _, reserv = apify.anrop(SIDA, aktor_namn="harvestapi/linkedin-company-posts", nyckel="hemlig")
    assert reserv["targetUrls"] == [SIDA]
    assert reserv["includeReposts"] is False and reserv["scrapeComments"] is False and reserv["scrapeReactions"] is False


def test_bara_bolagets_egna_farska_inlagg_med_forsta_meningen():
    ut = apify.tolka(SVAR, idag=IDAG)
    assert [h.som_dict() for h in ut] == [{
        "typ": "linkedin", "rubrik": "Vi har öppnat ett nytt kontor i Luleå.", "datum": _dag(5),
        "adress": "https://www.linkedin.com/posts/exempelbolaget_nytt-kontor-1", "kalla": "apify",
    }]
    assert all(handelser.giltig(h) for h in ut)


def test_reservens_format_lases_och_forfattaren_sparas_inte():
    svar = [{"content": "Vi söker en projektledare " + "x" * 300, "postedAt": {"date": f"{_dag(1)}T08:00:00Z"},
             "linkedinUrl": "https://www.linkedin.com/feed/update/urn:li:activity:1",
             "author": {"name": "Kim Exempel", "linkedinUrl": "https://www.linkedin.com/in/kim-exempel"}}]
    [h] = apify.tolka(svar, idag=IDAG)
    assert len(h.rubrik) <= apify.RUBRIK_TECKEN and h.rubrik.endswith("…")
    assert "Kim" not in str(h.som_dict()) and "/in/" not in str(h.som_dict())


@pytest.mark.parametrize("svar", [None, {}, "text", [{"text": "Utan länk", "published_at": "2026-12-01"}],
                                  [{"text": "Fel värd", "published_at": "2026-12-01", "post_url": "https://example.test/x"}]])
def test_ett_svar_i_okand_form_ger_inga_handelser(svar):
    assert apify.tolka(svar, idag=IDAG) == []


# -- Brytaren ----------------------------------------------------------------


@pytest.mark.anyio
async def test_brytaren_ar_av_och_kraver_nyckeln(monkeypatch):
    storage = MemoryStorage()
    tid = await _kund(storage, pa=False)
    monkeypatch.delenv(apify.NYCKEL_ENV, raising=False)
    assert await apify.saknas(storage, tid) == ["brytare", "nyckel"]
    await storage.satt_agent_installning(tid, agent_type="leads", nyckel=apify.BRYTARE, varde=True)
    assert await apify.saknas(storage, tid) == ["nyckel"]
    monkeypatch.setenv(apify.NYCKEL_ENV, "hemlig")
    assert await apify.saknas(storage, tid) == []


@pytest.mark.anyio
async def test_kunden_kan_inte_sla_pa_brytaren():
    storage = MemoryStorage()
    tid = await _kund(storage, pa=False)
    await storage.set_agent_settings(tid, agent_type="leads", settings={apify.BRYTARE: True, "automation": {}})
    assert apify.BRYTARE not in await storage.get_agent_settings(tid, agent_type="leads")


def _modulkonstanter(trad: ast.Module) -> dict[str, str]:
    return {
        mal.id: nod.value.value
        for nod in trad.body
        if isinstance(nod, ast.Assign) and isinstance(nod.value, ast.Constant) and isinstance(nod.value.value, str)
        for mal in nod.targets
        if isinstance(mal, ast.Name)
    }


#: Nycklarna spår C:s produkter (P6) skriver en i taget: spegla och erbjudandenas
#: namnbyte i app/leads/produkter.py. Inte riktade: kundens sparning får skriva dem; de
#: står här för att testet ska veta att de är kända.
PRODUKTSPEGELN = ("produkter", "segment", "offentlig_sektor", "erbjudanden")

#: Signaturen (Inställningar › Mejl › Signatur, app/api/leads_signatur.py) skriver arbetsytans
#: och användarnas signaturer en nyckel i taget, och kundens egen fot (fot_egen, 2026-12-11).
#: Inte riktade: kunden äger dem.
SIGNATURNYCKLARNA = ("signatur", "signaturer", "fot_egen")


def test_ingen_kod_slar_pa_brytaren_och_den_ar_riktad():
    """Varje anrop som sätter en riktad inställning har en KONSTANT nyckel som inte är
    brytaren; en generell väg (nyckel=kropp.nyckel) fäller testet (granskningen P9, småsak 9).
    Spår C:s produkter (P6) skriver fyra vanliga nycklar på samma sätt, också de konstanta
    (sammanslagningen buddy/samlat)."""
    from app.storage.base import RIKTADE_INSTALLNINGAR

    assert apify.BRYTARE in RIKTADE_INSTALLNINGAR
    hittade = 0
    for fil in APP.rglob("*.py"):
        trad = ast.parse(fil.read_text(encoding="utf-8"))
        konstanter = _modulkonstanter(trad)
        for nod in ast.walk(trad):
            if not (isinstance(nod, ast.Call) and getattr(nod.func, "attr", getattr(nod.func, "id", "")) == "satt_agent_installning"):
                continue
            hittade += 1
            [nyckel] = [k.value for k in nod.keywords if k.arg == "nyckel"]
            if isinstance(nyckel, ast.Constant):
                varde = nyckel.value
            else:
                assert isinstance(nyckel, ast.Name) and nyckel.id in konstanter, f"{fil}: nyckeln är inte en konstant"
                varde = konstanter[nyckel.id]
            assert varde in (*RIKTADE_INSTALLNINGAR, *PRODUKTSPEGELN, *SIGNATURNYCKLARNA) and varde != apify.BRYTARE, (fil, varde)
    assert hittade >= 1  # testläget
    # Inget i gränssnittet heller.
    rot = APP.parents[1]
    for mapp in ("components", "lib", "app"):
        for fil in (rot / mapp).rglob("*.ts*"):
            assert "linkedin_inlagg" not in fil.read_text(encoding="utf-8", errors="ignore"), fil


@pytest.mark.anyio
async def test_natet_vagrar_allt_utom_apify():
    # Den riktiga funktionen, fångad innan fixturen ersatte den; adressen prövas före
    # varje nätanrop, så inget lämnar testet.
    with pytest.raises(ValueError):
        await _RIKTIGT_NAT(SIDA, {}, {})


def test_modulen_anropar_bara_apify_och_aldrig_linkedin_eller_scrapegraph():
    trad = ast.parse((APP / "leads" / "sources" / "apify.py").read_text(encoding="utf-8"))
    strangar = [n.value for n in ast.walk(trad) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    # Apifys API är det enda som anropas; bolagssidans adress är bara ett värde i
    # skraparens indata (linkedin_sida), aldrig ett anrop.
    assert {s for s in strangar if re.match(r"https?://", s)} == {
        "https://api.apify.com/v2/actors", "https://www.linkedin.com/company/"
    }
    moduler = [a.name for n in ast.walk(trad) if isinstance(n, ast.Import) for a in n.names]
    moduler += [n.module or "" for n in ast.walk(trad) if isinstance(n, ast.ImportFrom)]
    assert not [m for m in moduler if "scrapegraph" in m.lower() or m.split(".")[-1] in ("discovery_scrape", "scrape", "playwright", "discovery")]


# -- I händelsekedjan --------------------------------------------------------


@pytest.fixture
def fria_tomma(monkeypatch):
    """De fria källorna och nyhetssökningen svarar tomt (stubbat)."""
    monkeypatch.setenv("LEADS_HANDELSER", "1")

    async def tom_json(url, params):
        return {"hits": []}

    async def tom_text(url):
        return "<rss><channel></channel></rss>"

    async def tom_sok(company_name, geografi=None):
        return []

    monkeypatch.setattr(handelser, "_get_json", tom_json)
    monkeypatch.setattr(handelser, "_get_text", tom_text)
    monkeypatch.setattr("app.leads.discovery.sok_bolagsnyheter", tom_sok)


@pytest.fixture
def klient(monkeypatch):
    k = Klient()

    monkeypatch.setattr(apify, "_natet", k)
    monkeypatch.setenv(apify.NYCKEL_ENV, "hemlig")
    monkeypatch.setattr(apify, "date", type("D", (date,), {"today": staticmethod(lambda: IDAG)}))
    return k


async def _prospekt(storage, tid):
    p = await storage.create_prospect(tid, company_name=BOLAG["company_name"])
    await storage.update_prospect(tid, p["id"], orgnr=BOLAG["orgnr"], website=BOLAG["website"])
    return await storage.get_prospect(tid, p["id"])


@pytest.mark.anyio
async def test_inlaggen_hamtas_bara_nar_de_fria_kallorna_var_tomma(fria_tomma, klient):
    storage = MemoryStorage()
    tid = await _kund(storage)
    p = await _prospekt(storage, tid)
    kontext = sidhamtning.starta(storage, tid, tak=6)
    ut = await handelser.hamta_for_prospekt(storage, tid, p, material=MATERIAL)
    # Apify räknas i sin egen fas, utanför ScrapeGraphs tak; nyhetssökningen är av.
    assert kontext.anrop == {apify.FAS: 1} and kontext.totalt == 0
    assert [h["kalla"] for h in ut] == ["apify"] and len(klient.anrop) == 1
    assert klient.anrop[0][2]["companies"] == [SIDA]
    assert (await storage.get_prospect(tid, p["id"]))["handelser"] == ut


@pytest.mark.anyio
async def test_med_brytaren_av_eller_utan_sida_fragas_inget(fria_tomma, klient):
    storage = MemoryStorage()
    tid = await _kund(storage, pa=False)
    p = await _prospekt(storage, tid)
    sidhamtning.starta(storage, tid, tak=6)
    assert await handelser.hamta_for_prospekt(storage, tid, p, material=MATERIAL) == []
    await storage.satt_agent_installning(tid, agent_type="leads", nyckel=apify.BRYTARE, varde=True)
    sidhamtning.starta(storage, tid, tak=6)
    assert await handelser.hamta_for_prospekt(storage, tid, p, material="Ingen LinkedIn-länk här.") == []
    assert klient.anrop == []


@pytest.mark.anyio
async def test_svaret_cachas_i_30_dagar(fria_tomma, klient):
    storage = MemoryStorage()
    tid = await _kund(storage)
    p = await _prospekt(storage, tid)
    for _ in range(2):
        sidhamtning.starta(storage, tid, tak=6)
        await handelser.hamta_for_prospekt(storage, tid, p, material=MATERIAL)
    assert len(klient.anrop) == 1
    assert handelser.LIVSLANGD["apify"] == timedelta(days=30)


async def _bolagen(storage, tid, n, prefix="Bolag"):
    ut = []
    for i in range(n):
        q = await storage.create_prospect(tid, company_name=f"{prefix} {i} AB")
        ut.append(await storage.get_prospect(tid, q["id"]))
    return ut


@pytest.mark.anyio
async def test_taket_per_korning_och_per_dygn(fria_tomma, klient, monkeypatch):
    """Som i driften: en kontext per bolag (researchjobbet), med körningens id."""
    storage = MemoryStorage()
    tid = await _kund(storage)
    monkeypatch.setattr(apify.LinkedinInlagg, "tak_per_korning", 2)
    monkeypatch.setattr(apify.LinkedinInlagg, "tak_per_dygn", 3)
    for korning in ("k1", "k2"):
        for p in await _bolagen(storage, tid, 3, prefix=korning):
            sidhamtning.starta(storage, tid, tak=6, korning=korning)
            await handelser.hamta_for_prospekt(
                storage, tid, p, material=f"https://www.linkedin.com/company/{p['company_name'].split()[0]}-{p['company_name'].split()[1]}"
            )
        if korning == "k1":
            assert len(klient.anrop) == 2  # körningens tak
    assert len(klient.anrop) == 3  # dygnets tak, över körningarna
    # Ett bolag som hoppades över på taket cachas inte som tomt: det frågas nästa dygn.
    rad = await storage.get_sidcache(tid, handelser._cachenyckel("apify", {"company_name": "k1 2 AB"}))
    assert rad is None


@pytest.mark.anyio
async def test_dygnstaket_haller_med_30_samtidiga(fria_tomma, klient):
    import asyncio

    from tests.leads.test_handelser import _SomPostgres

    inre = MemoryStorage()
    storage = _SomPostgres(inre)
    tid = await _kund(inre)
    prospekt = await _bolagen(inre, tid, 30)

    async def jobb(i, p):
        sidhamtning.starta(storage, tid, tak=6, korning=f"k{i}")
        await handelser.hamta_for_prospekt(storage, tid, p, material=f"https://www.linkedin.com/company/bolag-{i}")

    await asyncio.gather(*(jobb(i, p) for i, p in enumerate(prospekt)))
    assert len(klient.anrop) == apify.TAK_PER_DYGN == 25


@pytest.mark.anyio
async def test_cachade_inlagg_anvands_inte_nar_brytaren_ar_av(fria_tomma, klient):
    """S4: brytaren prövas före cachen."""
    storage = MemoryStorage()
    tid = await _kund(storage)
    p = await _prospekt(storage, tid)
    sidhamtning.starta(storage, tid, tak=6)
    assert [h["kalla"] for h in await handelser.hamta_for_prospekt(storage, tid, p, material=MATERIAL)] == ["apify"]
    await storage.satt_agent_installning(tid, agent_type="leads", nyckel=apify.BRYTARE, varde=False)
    sidhamtning.starta(storage, tid, tak=6)
    assert await handelser.hamta_for_prospekt(storage, tid, p, material=MATERIAL) == []
    assert len(klient.anrop) == 1


@pytest.mark.anyio
async def test_ett_fel_hos_apify_faller_inte_kedjan(fria_tomma, klient):
    klient.status, klient.svar = 402, {"error": {"type": "platform-feature-disabled"}}
    storage = MemoryStorage()
    tid = await _kund(storage)
    p = await _prospekt(storage, tid)
    sidhamtning.starta(storage, tid, tak=6)
    assert await handelser.hamta_for_prospekt(storage, tid, p, material=MATERIAL) == []
    # Utfallet bär koden, aldrig felets klass eller svarets text (S5).
    utfall = (await storage.get_prospect(tid, p["id"]))["handelser_utfall"]
    assert utfall["kallor"][-1] == {"kalla": "apify", "utfall": "kredit_slut"}
    assert "RuntimeError" not in str(utfall) and "platform" not in str(utfall)
