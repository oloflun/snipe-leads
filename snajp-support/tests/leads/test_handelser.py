"""P9: händelser per bolag (app/leads/sources/handelser.py, migration 204).

Nätet är stubbat i varje test: platsannonserna och pressmeddelandena via
`handelser._get_json`/`_get_text`, nyhetssökningen via
`discovery.sok_bolagsnyheter` och adressprovet via `handelser._svarar`.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest

from app.leads import sidhamtning
from app.leads.sources import handelser
from app.storage.memory import MemoryStorage

IDAG = date.today()


def _dag(dagar_sedan: int) -> str:
    return (IDAG - timedelta(days=dagar_sedan)).isoformat()


BOLAG = {"company_name": "Exempelbolaget AB", "orgnr": "556000-0000", "ort": "Umeå", "website": "https://exempelbolaget.test"}


@pytest.fixture
def pa(monkeypatch):
    """Modulen på (conftest stänger av den med LEADS_HANDELSER="")."""
    monkeypatch.setenv("LEADS_HANDELSER", "1")


@pytest.fixture
def natet(monkeypatch):
    """Registrerar varje nätanrop och svarar med det testet lagt i `svar`."""
    logg: list[tuple[str, object]] = []
    svar: dict[str, object] = {"json": {"hits": []}, "text": "<rss><channel></channel></rss>", "sok": [], "svarar": True}

    async def get_json(url, params):
        logg.append(("json", (url, dict(params))))
        if isinstance(svar["json"], Exception):
            raise svar["json"]
        return svar["json"]

    async def get_text(url):
        logg.append(("text", url))
        return svar["text"]

    async def sok(company_name, geografi=None):
        logg.append(("sok", (company_name, geografi)))
        return svar["sok"]

    async def svarar(url):
        logg.append(("svarar", url))
        return svar["svarar"]

    monkeypatch.setattr(handelser, "_get_json", get_json)
    monkeypatch.setattr(handelser, "_get_text", get_text)
    monkeypatch.setattr("app.leads.discovery.sok_bolagsnyheter", sok)
    monkeypatch.setattr(handelser, "_svarar", svarar)
    return logg, svar


def _annons(rubrik="Säljare till Umeå", dagar=3, url="https://arbetsformedlingen.se/platsbanken/annonser/1"):
    return {"headline": rubrik, "publication_date": f"{_dag(dagar)}T08:00:00", "webpage_url": url,
            "employer": {"name": "Exempelbolaget AB", "organization_number": "5560000000"}}


def _rss(*poster):
    items = "".join(
        f"<item><title>{t}</title><link>{l}</link><pubDate>{d}</pubDate><dc:creator>{c}</dc:creator></item>"
        for t, l, d, c in poster
    )
    return f'<rss xmlns:dc="http://purl.org/dc/elements/1.1/"><channel>{items}</channel></rss>'


def _rfc(dagar_sedan: int) -> str:
    from email.utils import format_datetime

    return format_datetime(datetime.now(timezone.utc) - timedelta(days=dagar_sedan))


# -- Källorna ---------------------------------------------------------------


@pytest.mark.anyio
async def test_platsannonserna_frågas_på_arbetsgivarens_orgnr(natet):
    logg, svar = natet
    svar["json"] = {"hits": [_annons(), _annons(rubrik="Utan adress", url=None)]}
    ut = await handelser.Platsannonser().hamta(BOLAG)
    (_, (url, params)), = [r for r in logg if r[0] == "json"]
    assert url == "https://jobsearch.api.jobtechdev.se/search"
    assert params["employer"] == "5560000000" and "q" not in params
    assert [(h.typ, h.rubrik, h.datum, h.kalla) for h in ut] == [("platsannons", "Säljare till Umeå", _dag(3), "jobtech")]


@pytest.mark.anyio
async def test_utan_orgnr_frågas_inga_platsannonser(natet):
    logg, _ = natet
    assert await handelser.Platsannonser().hamta({**BOLAG, "orgnr": None}) == []
    assert logg == []


@pytest.mark.anyio
async def test_pressmeddelanden_bara_ur_bolagets_eget_pressrum(natet):
    logg, svar = natet
    svar["text"] = _rss(
        ("Exempelbolaget öppnar kontor i Luleå", "https://www.mynewsdesk.com/se/exempelbolaget/pressreleases/1", _rfc(5), "Exempelbolaget"),
        ("Annat bolag växer", "https://www.mynewsdesk.com/se/annat/pressreleases/2", _rfc(2), "Annat Bolag AB"),
        ("Gammalt", "https://www.mynewsdesk.com/se/exempelbolaget/pressreleases/0", _rfc(400), "Exempelbolaget AB"),
    )
    ut = await handelser.Pressmeddelanden().hamta(BOLAG)
    assert [(h.typ, h.rubrik, h.kalla) for h in ut] == [("pressmeddelande", "Exempelbolaget öppnar kontor i Luleå", "mynewsdesk")]
    assert ut[0].datum == _dag(5)
    assert "Exempelbolaget" in logg[0][1]


@pytest.mark.anyio
async def test_nyhetssökningen_godtar_bara_svarande_adresser_om_bolaget(natet):
    logg, svar = natet
    svar["sok"] = [
        {"rubrik": "Exempelbolaget tar order värd miljoner", "datum": _dag(10), "url": "https://www.vk.se/artikel/1"},
        {"rubrik": "Något helt annat", "datum": _dag(10), "url": "https://www.vk.se/artikel/2"},
        {"rubrik": "Exempelbolaget på LinkedIn", "datum": _dag(1), "url": "https://www.linkedin.com/company/exempelbolaget"},
        {"rubrik": "Exempelbolaget utan adress", "datum": _dag(1), "url": ""},
    ]
    ut = await handelser.Nyhetssokning().hamta(BOLAG)
    assert [(h.typ, h.adress, h.kalla) for h in ut] == [("nyhet", "https://www.vk.se/artikel/1", "nyhetssokning")]
    assert ("sok", ("Exempelbolaget AB", "Umeå")) in logg
    svar["svarar"] = False
    assert await handelser.Nyhetssokning().hamta(BOLAG) == []


def test_en_händelse_utan_adress_eller_på_linkedin_är_ogiltig():
    h = handelser.Handelse
    assert handelser.giltig(h("nyhet", "Rubrik", _dag(1), "https://exempel.test/a", "nyhetssokning"))
    assert not handelser.giltig(h("nyhet", "Rubrik", _dag(1), "", "nyhetssokning"))
    assert not handelser.giltig(h("nyhet", "Rubrik", _dag(1), "javascript:alert(1)", "nyhetssokning"))
    assert not handelser.giltig(h("nyhet", "", _dag(1), "https://exempel.test/a", "nyhetssokning"))
    assert not handelser.giltig(h("nyhet", "Rubrik", _dag(1), "https://se.linkedin.com/posts/x", "nyhetssokning"))
    assert not handelser.giltig(h("okand", "Rubrik", _dag(1), "https://exempel.test/a", "nyhetssokning"))


# -- Hela hämtningen ---------------------------------------------------------


async def _prospekt(storage):
    tid = (await storage.list_tenants())[0]["id"]
    p = await storage.create_prospect(tid, company_name=BOLAG["company_name"])
    await storage.update_prospect(tid, p["id"], orgnr=BOLAG["orgnr"], website=BOLAG["website"])
    return tid, await storage.get_prospect(tid, p["id"])


@pytest.mark.anyio
async def test_av_som_i_testsviten_frågas_ingenting(natet):
    logg, _ = natet
    storage = MemoryStorage()
    tid, p = await _prospekt(storage)
    assert await handelser.hamta_for_prospekt(storage, tid, p) == []
    assert logg == []


@pytest.mark.anyio
async def test_de_fria_källorna_först_och_sökningen_bara_när_de_inte_gav_något(pa, natet):
    logg, svar = natet
    svar["json"] = {"hits": [_annons()]}
    svar["sok"] = [{"rubrik": "Exempelbolaget växer", "datum": _dag(2), "url": "https://www.vk.se/artikel/1"}]
    storage = MemoryStorage()
    tid, p = await _prospekt(storage)
    ut = await handelser.hamta_for_prospekt(storage, tid, p)
    assert [h["typ"] for h in ut] == ["platsannons"]
    assert not [r for r in logg if r[0] == "sok"]
    sparad = await storage.get_prospect(tid, p["id"])
    assert sparad["handelser"] == ut
    assert set(ut[0]) == {"typ", "rubrik", "datum", "adress", "kalla"}


@pytest.mark.anyio
async def test_sökningen_körs_när_de_fria_källorna_var_tomma(pa, natet):
    logg, svar = natet
    svar["sok"] = [{"rubrik": "Exempelbolaget växer", "datum": _dag(2), "url": "https://www.vk.se/artikel/1"}]
    storage = MemoryStorage()
    tid, p = await _prospekt(storage)
    ut = await handelser.hamta_for_prospekt(storage, tid, p)
    assert [h["kalla"] for h in ut] == ["nyhetssokning"]


@pytest.mark.anyio
async def test_högst_fem_nyast_först_utan_dubbletter(pa, natet):
    _, svar = natet
    svar["json"] = {"hits": [_annons(rubrik=f"Annons {i}", dagar=i, url=f"https://af.test/{i % 6}") for i in range(8)]}
    storage = MemoryStorage()
    tid, p = await _prospekt(storage)
    ut = await handelser.hamta_for_prospekt(storage, tid, p)
    assert len(ut) == handelser.MAX_PER_BOLAG == 5
    assert [h["datum"] for h in ut] == sorted((h["datum"] for h in ut), reverse=True)
    assert len({h["adress"] for h in ut}) == 5


@pytest.mark.anyio
async def test_svaret_cachas_per_kund_och_källa(pa, natet):
    logg, svar = natet
    svar["json"] = {"hits": [_annons()]}
    storage = MemoryStorage()
    tid, p = await _prospekt(storage)
    kontext = sidhamtning.starta(storage, tid, tak=sidhamtning.RESEARCH_TAK)
    await handelser.hamta_for_prospekt(storage, tid, p)
    fore = len(logg)
    ut = await handelser.hamta_for_prospekt(storage, tid, p)
    assert len(logg) == fore and [h["typ"] for h in ut] == ["platsannons"]
    assert kontext.cachetraffar >= 1


@pytest.mark.anyio
async def test_ett_fel_hos_källan_fäller_inte_researchen(pa, natet):
    _, svar = natet
    svar["json"] = RuntimeError("JobTech svarade inte")
    storage = MemoryStorage()
    tid, p = await _prospekt(storage)
    sidhamtning.starta(storage, tid)
    assert await handelser.hamta_for_prospekt(storage, tid, p) == []


@pytest.mark.anyio
async def test_sökningen_räknas_mot_körningens_tak_och_vägras_när_det_är_nått(pa, natet):
    logg, svar = natet
    svar["sok"] = [{"rubrik": "Exempelbolaget växer", "datum": _dag(2), "url": "https://www.vk.se/artikel/1"}]
    storage = MemoryStorage()
    tid, p = await _prospekt(storage)
    kontext = sidhamtning.starta(storage, tid, tak=1)
    await handelser.hamta_for_prospekt(storage, tid, p)
    assert kontext.anrop.get("handelser") == 1
    tid2 = tid
    p2 = await storage.create_prospect(tid2, company_name="Annat Exempel AB")
    kontext.anrop["research"] = 1  # taket nått
    fore = len([r for r in logg if r[0] == "sok"])
    await handelser.hamta_for_prospekt(storage, tid2, await storage.get_prospect(tid2, p2["id"]))
    assert len([r for r in logg if r[0] == "sok"]) == fore


# -- Lagringen och migrationen ------------------------------------------------


def test_handelser_skrivs_som_bedömningens_övriga_fynd():
    import inspect

    from app.storage import base, postgres

    assert "handelser" in base.BEDOMNINGSFALT
    kod = inspect.getsource(postgres)
    assert '"score_breakdown", "jev", "signaler", "webbrevision", "handelser"' in kod
    assert kod.count('"webbrevision", "handelser"') >= 3  # avkodningen och båda listorna i spara_bedomning


def test_migration_204_lägger_listan_på_prospekten():
    from pathlib import Path

    rot = Path(__file__).resolve().parents[3]
    fil = rot / "db" / "migrations" / "20261206201000_204_handelser.sql"
    sql = "\n".join(r for r in fil.read_text(encoding="utf-8").splitlines() if not r.lstrip().startswith("--")).lower()
    assert "alter table public.prospects add column if not exists handelser jsonb;" in sql
    assert "jsonb_typeof(handelser) = 'array'" in sql
    assert "create table" not in sql


# -- Researchen (steg 3) ------------------------------------------------------


@pytest.fixture
def _llm_nyckel(monkeypatch):
    from app.config import get_settings

    monkeypatch.setenv("LLM_PROVIDER", "deepseek")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key-not-a-real-credential-000000")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


async def _kor_research(storage, prospect_id):
    from unittest.mock import patch

    from app.agent.leads_research_v2 import run_research_step_v2
    from tests.agent.test_leads_v2_wiring import TENANT, _fake_scrape, _FakeLLM

    llm = _FakeLLM()
    with (
        patch("app.agent.step_runner.get_llm_client", return_value=llm),
        patch("app.agent.leads_agent._scrape_registered_source_impl", new=_fake_scrape()),
    ):
        await run_research_step_v2(
            storage, TENANT, prospect_id=prospect_id, tenant_name="Snajp",
            context_pack="## Kontextpaket\nICP: svensk e-handel.", brief="", is_test=True,
        )
    return llm


@pytest.mark.anyio
async def test_researchen_far_handelserna_under_egen_rubrik(pa, natet, _llm_nyckel):
    from tests.agent.test_leads_v2_wiring import TENANT, _prepare_prospect

    _logg, svar = natet
    svar["json"] = {"hits": [_annons("Lagerarbetare till Umeå", dagar=2)]}
    storage = MemoryStorage()
    pid = await _prepare_prospect(storage)
    await storage.update_prospect(TENANT, pid, orgnr="556000-0000")
    llm = await _kor_research(storage, pid)

    vy = llm.user_messages[0]
    assert "## Händelser hos bolaget (källa per rad)" in vy
    rad = next(r for r in vy.splitlines() if "Lagerarbetare till Umeå" in r)
    assert "källa: https://arbetsformedlingen.se/platsbanken/annonser/1" in rad
    # Rubriken står inom källmaterialet, efter sajtens text.
    assert vy.index("## Källmaterial") < vy.index("## Händelser hos bolaget")
    sparat = (await storage.get_prospect(TENANT, pid))["handelser"]
    assert [h["rubrik"] for h in sparat] == ["Lagerarbetare till Umeå"]


@pytest.mark.anyio
async def test_av_i_researchen_ger_ingen_rubrik_och_inget_anrop(natet, _llm_nyckel):
    from tests.agent.test_leads_v2_wiring import _prepare_prospect

    logg, _svar = natet
    storage = MemoryStorage()
    pid = await _prepare_prospect(storage)
    llm = await _kor_research(storage, pid)
    assert "## Händelser hos bolaget" not in llm.user_messages[0]
    assert logg == []


@pytest.mark.anyio
async def test_utan_kallmaterial_hamtas_inga_handelser(pa, natet, _llm_nyckel):
    """Researchen stannar på "Inget källmaterial" (2026-10-05); ett bolag som inte blir
    lead ska inte kosta någon fråga."""
    from tests.agent.test_leads_v2_wiring import TENANT

    logg, _svar = natet
    storage = MemoryStorage()
    p = await storage.create_prospect(TENANT, company_name="Tomma Bolaget AB")
    await _kor_research(storage, p["id"])
    assert logg == []


def test_utkastens_promptblock_ar_orrorda():
    """A och B behåller sina promptblock: händelserna går bara in i researchen."""
    from pathlib import Path

    app = Path(__file__).resolve().parents[2] / "app"
    for fil in app.rglob("*.py"):
        text = fil.read_text(encoding="utf-8")
        if "Händelser hos bolaget" in text:
            assert fil.name in ("handelser.py", "leads_research_v2.py"), fil


@pytest.mark.anyio
async def test_ett_lager_utan_migration_204_faller_inte_researchen(pa, natet, monkeypatch):
    """Koden kan nå en miljö före migrationen: händelserna lämnas ändå till researchen,
    bara sparandet uteblir."""
    _logg, svar = natet
    svar["json"] = {"hits": [_annons()]}
    storage = MemoryStorage()
    tid, p = await _prospekt(storage)

    async def saknar_kolumnen(*_a, **_k):
        raise RuntimeError('column "handelser" of relation "prospects" does not exist')

    monkeypatch.setattr(storage, "spara_bedomning", saknar_kolumnen)
    ut = await handelser.hamta_for_prospekt(storage, tid, p)
    assert [h["typ"] for h in ut] == ["platsannons"]


@pytest.mark.anyio
async def test_handelserna_foljer_med_flytten_till_main(pa, natet):
    from app.api import admin_flytt

    _logg, svar = natet
    svar["json"] = {"hits": [_annons()]}
    dev = MemoryStorage()
    tid, p = await _prospekt(dev)
    await handelser.hamta_for_prospekt(dev, tid, p)
    paket = await admin_flytt._bygg_paket(dev, {"id": tid, "slug": "x"}, "prospekt", [str(p["id"])])
    post = paket["poster"][0]
    post["prospekt"][0]["company_name"] = "Exempelbolaget Main AB"
    main = MemoryStorage()
    mtid = (await main.list_tenants())[0]["id"]
    ut = await admin_flytt._importera_prospekt(main, mtid, post, "development")
    assert (await main.get_prospect(mtid, str(ut["id"])))["handelser"][0]["typ"] == "platsannons"


@pytest.mark.anyio
async def test_main_utan_migration_204_tar_leadet_utan_handelserna(pa, natet, monkeypatch):
    from app.api import admin_flytt

    _logg, svar = natet
    svar["json"] = {"hits": [_annons()]}
    dev = MemoryStorage()
    tid, p = await _prospekt(dev)
    await handelser.hamta_for_prospekt(dev, tid, p)
    post = (await admin_flytt._bygg_paket(dev, {"id": tid, "slug": "x"}, "prospekt", [str(p["id"])]))["poster"][0]
    main = MemoryStorage()

    async def utan_204(namn):
        return namn != "handelser"

    monkeypatch.setattr(main, "har_prospektkolumn", utan_204)
    mtid = (await main.list_tenants())[0]["id"]
    ut = await admin_flytt._importera_prospekt(main, mtid, post, "development")
    assert ut["resultat"] == "importerad"
    assert not (await main.get_prospect(mtid, str(ut["id"]))).get("handelser")
