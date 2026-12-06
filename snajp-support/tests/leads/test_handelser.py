"""P9: händelser per bolag (app/leads/sources/handelser.py, migration 204).

Nätet är stubbat i varje test: platsannonserna och pressmeddelandena via
`handelser._get_json`/`_get_text`, nyhetssökningen via
`discovery.sok_bolagsnyheter` och slutadressen via `handelser._slutadress`.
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
def sok_pa(monkeypatch):
    """Nyhetssökningen på (av som standard, granskningen M2)."""
    monkeypatch.setenv("LEADS_HANDELSER_NYHETSSOK", "1")


@pytest.fixture
def natet(monkeypatch):
    """Registrerar varje nätanrop och svarar med det testet lagt i `svar`."""
    logg: list[tuple[str, object]] = []
    # "sok": modellens träffar; "kallor": sökningens egna källor (standard: träffarnas
    # adresser); "slut": omdirigeringar (adress -> slutadress); "svarar": False = inget 2xx.
    svar: dict[str, object] = {"json": {"hits": []}, "text": "<rss><channel></channel></rss>", "sok": [],
                               "kallor": None, "slut": {}, "svarar": True}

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
        kallor = svar["kallor"] if svar["kallor"] is not None else [t.get("url") for t in svar["sok"]]
        return {"traffar": svar["sok"], "kallor": kallor}

    async def slutadress(url):
        logg.append(("slut", url))
        return svar["slut"].get(url, url) if svar["svarar"] else None

    monkeypatch.setattr(handelser, "_get_json", get_json)
    monkeypatch.setattr(handelser, "_get_text", get_text)
    monkeypatch.setattr("app.leads.discovery.sok_bolagsnyheter", sok)
    monkeypatch.setattr(handelser, "_slutadress", slutadress)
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


@pytest.mark.anyio
async def test_namnet_måste_stå_som_helt_ord(natet):
    """M3: "Nord AB" får aldrig Nordeas nyheter; genitiv och versaler går bra."""
    _logg, svar = natet
    nord = {**BOLAG, "company_name": "Nord AB"}
    svar["sok"] = [
        {"rubrik": "Nordea varslar 300 i Stockholm", "datum": _dag(3), "url": "https://www.di.se/a/1"},
        {"rubrik": "NORDS nya lager invigt", "datum": _dag(3), "url": "https://www.vk.se/a/2"},
        {"rubrik": "Nord AB tar order", "datum": _dag(4), "url": "https://www.vk.se/a/3"},
    ]
    ut = await handelser.Nyhetssokning().hamta(nord)
    assert [h.adress for h in ut] == ["https://www.vk.se/a/2", "https://www.vk.se/a/3"]
    for namn, rubrik, ja in (("Bra Bygg AB", "Sverigebra byggare växer", False), ("Bra Bygg AB", "Bra Bygg i Umeå anställer", True),
                             ("Ek HB", "Ekonomin vänder", False), ("Elit KB", "Elitserien", False), ("Elit KB", "Elit kb öppnar", True)):
        assert handelser._nämner(rubrik, {"company_name": namn}) is ja, (namn, rubrik)


@pytest.mark.anyio
async def test_nyheten_måste_vara_en_av_sökningens_källor(natet):
    """M3: adressen ska finnas bland groundingChunks; omdirigeringen löses upp och
    slutadressen sparas; utan källor eller utan 2xx godtas ingenting."""
    logg, svar = natet
    omdir = "https://vertexaisearch.cloud.google.com/grounding-api-redirect/abc"
    svar["sok"] = [
        {"rubrik": "Exempelbolaget växer", "datum": _dag(3), "url": "https://www.vk.se/a/1"},
        {"rubrik": "Exempelbolaget påhittat", "datum": _dag(3), "url": "https://paditt.example/a/2"},
        {"rubrik": "Exempelbolaget via omdirigering", "datum": _dag(2), "url": omdir},
    ]
    svar["kallor"] = [omdir, "https://www.vk.se/a/1"]
    svar["slut"] = {omdir: "https://www.nt.se/artikel/9"}
    ut = await handelser.Nyhetssokning().hamta(BOLAG)
    assert sorted(h.adress for h in ut) == ["https://www.nt.se/artikel/9", "https://www.vk.se/a/1"]
    svar["kallor"] = []
    assert await handelser.Nyhetssokning().hamta(BOLAG) == []
    svar["kallor"], svar["svarar"] = None, False
    assert await handelser.Nyhetssokning().hamta(BOLAG) == []


@pytest.mark.anyio
async def test_en_nyhet_utan_datum_kastas(natet):
    """S1: nyhetssökningens datum är modellens påstående och krävs."""
    _logg, svar = natet
    svar["sok"] = [{"rubrik": "Exempelbolaget går i konkurs", "url": "https://www.vk.se/2014/konkurs"},
                   {"rubrik": "Exempelbolaget växer", "datum": "okänt", "url": "https://www.vk.se/a/1"}]
    assert await handelser.Nyhetssokning().hamta(BOLAG) == []


@pytest.mark.anyio
async def test_platsannonsens_arbetsgivare_ska_vara_leadet(natet):
    """S2: svarets employer.organization_number jämförs med leadets org.nr."""
    _logg, svar = natet
    annan = _annons("Lagerarbetare via bemanning")
    annan["employer"] = {"name": "Annat Bemanning AB", "organization_number": "556999-9999"}
    utan = _annons("Säljare utan org.nr i svaret")
    utan["employer"] = {"name": "Exempelbolaget AB"}
    svar["json"] = {"hits": [annan, _annons(), utan]}
    ut = await handelser.Platsannonser().hamta(BOLAG)
    assert [h.rubrik for h in ut] == ["Säljare till Umeå", "Säljare utan org.nr i svaret"]


def test_pressflödets_källa_heter_efter_flödet(monkeypatch):
    assert handelser.Pressmeddelanden().namn == "mynewsdesk"
    monkeypatch.setenv("LEADS_NYHETS_RSS", "https://press.exempel.test/rss?q=%s")
    assert handelser.Pressmeddelanden().namn == "pressflode"


class _HttpSvar:
    def __init__(self, status, plats=None):
        self.status_code = status
        self.headers = {"location": plats} if plats else {}

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


def _falsk_http(monkeypatch, svar_for):
    """httpx.AsyncClient som svarar ur `svar_for[(metod, url)]` utan nät."""
    import httpx

    anrop = []

    class _Klient:
        def __init__(self, *a, **k):
            assert k.get("follow_redirects") is False and k.get("event_hooks")

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def head(self, url):
            anrop.append(("HEAD", url))
            return svar_for[("HEAD", url)]

        def stream(self, metod, url):
            anrop.append((metod, url))
            return svar_for[(metod, url)]

    monkeypatch.setattr(httpx, "AsyncClient", _Klient)
    return anrop


@pytest.mark.anyio
async def test_slutadressen_följer_högst_tre_omdirigeringar(monkeypatch):
    a, b, c, d, e = (f"https://h{i}.example/x" for i in range(5))
    _falsk_http(monkeypatch, {("HEAD", a): _HttpSvar(302, b), ("HEAD", b): _HttpSvar(301, c),
                              ("HEAD", c): _HttpSvar(307, d), ("HEAD", d): _HttpSvar(200), ("HEAD", e): _HttpSvar(302, a)})
    assert await handelser._slutadress(a) == d
    assert await handelser._slutadress(e) is None  # fyra hopp


@pytest.mark.anyio
async def test_slutadressen_kräver_2xx_och_frågar_med_get_när_head_vägras(monkeypatch):
    a, b, c = "https://a.example/1", "https://b.example/1", "https://c.example/1"
    anrop = _falsk_http(monkeypatch, {("HEAD", a): _HttpSvar(403), ("GET", a): _HttpSvar(200),
                                      ("HEAD", b): _HttpSvar(404), ("HEAD", c): _HttpSvar(403), ("GET", c): _HttpSvar(403)})
    assert await handelser._slutadress(a) == a and ("GET", a) in anrop
    assert await handelser._slutadress(b) is None
    assert await handelser._slutadress(c) is None
    assert await handelser._slutadress("javascript:alert(1)") is None


@pytest.mark.anyio
async def test_sökningen_lämnar_sina_källor(monkeypatch):
    from app.leads import discovery

    async def grundad(prompt, *, med_kallor=False):
        assert med_kallor
        return '[{"rubrik": "Exempelbolaget växer", "datum": "2026-12-01", "url": "https://www.vk.se/a/1"}]', ["https://v.test/r/1"]

    monkeypatch.setattr(discovery, "_gemini_med_sokning", grundad)
    svar = await discovery.sok_bolagsnyheter("Exempelbolaget AB", "Umeå")
    assert svar == {"traffar": [{"rubrik": "Exempelbolaget växer", "datum": "2026-12-01", "url": "https://www.vk.se/a/1"}],
                    "kallor": ["https://v.test/r/1"]}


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
async def test_nyhetssökningen_är_av_som_standard(pa, natet):
    logg, svar = natet
    svar["sok"] = [{"rubrik": "Exempelbolaget växer", "datum": _dag(2), "url": "https://www.vk.se/artikel/1"}]
    storage = MemoryStorage()
    tid, p = await _prospekt(storage)
    assert await handelser.hamta_for_prospekt(storage, tid, p) == []
    assert not [r for r in logg if r[0] == "sok"]
    assert [r[0] for r in logg] == ["json", "text"]  # de fria källorna frågades


@pytest.mark.anyio
async def test_sökningen_körs_när_de_fria_källorna_var_tomma(pa, sok_pa, natet):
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


class _SomPostgres:
    """MemoryStorage som lämnar händelseloopen i varje sidcacheanrop, som asyncpg gör."""

    def __init__(self, inre):
        self._inre = inre

    def __getattr__(self, namn):
        return getattr(self._inre, namn)

    async def get_sidcache(self, *a, **k):
        import asyncio

        await asyncio.sleep(0)
        return await self._inre.get_sidcache(*a, **k)

    async def put_sidcache(self, *a, **k):
        import asyncio

        await asyncio.sleep(0)
        return await self._inre.put_sidcache(*a, **k)

    async def ta_sidcacheplats(self, *a, **k):
        import asyncio

        await asyncio.sleep(0)
        return await self._inre.ta_sidcacheplats(*a, **k)


async def _bolag(storage, tid, n, prefix="Bolag"):
    ut = []
    for i in range(n):
        q = await storage.create_prospect(tid, company_name=f"{prefix} {i} AB")
        # Eget org.nr per prefix och bolag (cachen nycklas på org.nr).
        await storage.update_prospect(tid, q["id"], orgnr=f"5{sum(map(ord, prefix)) % 100000:05d}{i:04d}")
        ut.append(await storage.get_prospect(tid, q["id"]))
    return ut


@pytest.mark.anyio
async def test_sökningen_tar_aldrig_scrapegraphs_krediter(pa, sok_pa, natet):
    """M1: med fyra hämtade sidor får skärmbilden plats före händelserna och efter."""
    from app.leads import webbrevision

    logg, _svar = natet
    storage = MemoryStorage()
    tid, p = await _prospekt(storage)
    kontext = sidhamtning.starta(storage, tid, tak=sidhamtning.RESEARCH_TAK)
    kontext.anrop["research"] = 4
    assert await handelser.hamta_for_prospekt(storage, tid, p) == []
    assert [r for r in logg if r[0] == "sok"] and kontext.anrop["handelser"] == 1
    assert kontext.tak - kontext.totalt >= webbrevision.SKARMBILD_KREDITER
    # Och en körning där ScrapeGraphs tak är nått frågar ändå (egna tak).
    kontext.anrop["research"] = sidhamtning.RESEARCH_TAK
    p2 = (await _bolag(storage, tid, 1, prefix="Annat"))[0]
    fore = len([r for r in logg if r[0] == "sok"])
    await handelser.hamta_for_prospekt(storage, tid, p2)
    assert len([r for r in logg if r[0] == "sok"]) == fore + 1


def test_körningens_scrapegraph_tak_räknar_inte_händelserna():
    skrap = sidhamtning.summera({"lista": 10, "research": 3, "cache": 4}, {"handelser": 1, "apify": 1, "research": 2})
    assert skrap["handelser"] == 1 and skrap["apify"] == 1  # syns i liggaren
    assert sidhamtning.betalda(skrap) == 15


@pytest.mark.anyio
async def test_sökningens_tak_per_körning_med_ett_researchjobb_per_bolag(pa, sok_pa, natet, monkeypatch):
    """Som i driften: varje bolag har en egen kontext (api/leads.py:_run_batch_prospect),
    med körningens id. Taket per körning gäller över jobben; en ny körning samma dygn
    fortsätter till dygnets tak."""
    monkeypatch.setattr(handelser, "NYHETSSOK_TAK_PER_KORNING", 4)
    monkeypatch.setattr(handelser.Nyhetssokning, "tak_per_korning", 4)
    monkeypatch.setattr(handelser.Nyhetssokning, "tak_per_dygn", 6)
    logg, _svar = natet
    storage = MemoryStorage()
    tid = (await storage.list_tenants())[0]["id"]
    for korning, antal in (("korning-1", 10), ("korning-2", 10)):
        for p in await _bolag(storage, tid, antal, prefix=korning):
            sidhamtning.starta(storage, tid, tak=sidhamtning.RESEARCH_TAK, korning=korning)
            await handelser.hamta_for_prospekt(storage, tid, p)
        if korning == "korning-1":
            assert len([r for r in logg if r[0] == "sok"]) == 4
    assert len([r for r in logg if r[0] == "sok"]) == 6  # dygnets tak


@pytest.mark.anyio
async def test_sökningens_dygnstak_håller_under_samtidighet(pa, sok_pa, natet, monkeypatch):
    import asyncio

    monkeypatch.setattr(handelser.Nyhetssokning, "tak_per_dygn", 25)
    logg, _svar = natet
    inre = MemoryStorage()
    storage = _SomPostgres(inre)
    tid = (await inre.list_tenants())[0]["id"]
    prospekt = await _bolag(inre, tid, 30)

    async def jobb(p, i):
        sidhamtning.starta(storage, tid, tak=sidhamtning.RESEARCH_TAK, korning=f"k{i % 3}")
        await handelser.hamta_for_prospekt(storage, tid, p)

    await asyncio.gather(*(jobb(p, i) for i, p in enumerate(prospekt)))
    assert len([r for r in logg if r[0] == "sok"]) == 25


@pytest.mark.anyio
async def test_platserna_tas_atomiskt_i_lagret():
    storage = MemoryStorage()
    tid = (await storage.list_tenants())[0]["id"]
    assert [await storage.ta_sidcacheplats(tid, "x", tak=2) for _ in range(3)] == [True, True, False]
    await storage.slapp_sidcacheplats(tid, "x")
    assert await storage.ta_sidcacheplats(tid, "x", tak=2) is True
    assert await storage.ta_sidcacheplats(tid, "y", tak=0) is False


def test_postgres_tar_platsen_i_ett_uttryck():
    import inspect

    from app.storage.postgres import PostgresStorage

    kod = inspect.getsource(PostgresStorage.ta_sidcacheplats)
    assert "on conflict (tenant_id, url) do update" in kod and "returning innehall" in kod
    assert kod.count("< $3") == 1 and "get_sidcache" not in kod


@pytest.mark.anyio
async def test_avslagen_sökning_ger_aldrig_cachade_träffar(pa, natet):
    """S4: grinden prövas före cachen."""
    import json

    storage = MemoryStorage()
    tid, p = await _prospekt(storage)
    post = {"typ": "nyhet", "rubrik": "Exempelbolaget växer", "datum": _dag(2),
            "adress": "https://www.vk.se/artikel/1", "kalla": "nyhetssokning"}
    await storage.put_sidcache(tid, handelser._cachenyckel("nyhetssokning", BOLAG), innehall=json.dumps([post]), fel=None)
    sidhamtning.starta(storage, tid)
    assert await handelser.hamta_for_prospekt(storage, tid, p) == []


@pytest.mark.anyio
async def test_sökningens_tokens_når_researchkörningens_post(monkeypatch):
    """M2: tokens i den grundade sökningen loggas med anropet och läggs till researchens
    agent_runs-post, som leadsbudgeten summerar."""
    from app.agentcore import insyn
    from app.leads import discovery
    from tests.leads.test_discovery_vertex_roll import _Settings

    class _Svar:
        status_code = 200
        text = ""

        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": "[]"}]}}],
                    "usageMetadata": {"promptTokenCount": 812, "candidatesTokenCount": 41}}

    class _Klient:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, **k):
            return _Svar()

    monkeypatch.setattr(discovery, "get_settings", lambda: _Settings(vertex=True))
    monkeypatch.setattr(discovery.httpx, "AsyncClient", _Klient)
    monkeypatch.setattr("app.agent.llm._vertex_token", lambda settings: "fejktoken")
    async with insyn.samla_anrop() as poster:
        await discovery._gemini_med_sokning("nyheter om Exempelbolaget AB")
    assert (poster[0]["tokens_in"], poster[0]["tokens_out"]) == (812, 41)


@pytest.mark.anyio
async def test_researchens_post_bär_sidoanropens_tokens(pa, sok_pa, natet, _llm_nyckel, monkeypatch):
    from app.agentcore import insyn
    from tests.agent.test_leads_v2_wiring import TENANT, _prepare_prospect

    _logg, svar = natet

    async def sok_med_tokens(company_name, geografi=None):
        insyn.logga_anrop("sokning", prompt="p", svar="[]", tokens_in=700, tokens_out=30)
        return []

    monkeypatch.setattr("app.leads.discovery.sok_bolagsnyheter", sok_med_tokens)
    storage = MemoryStorage()
    pid = await _prepare_prospect(storage)
    await _kor_research(storage, pid)
    korningar = [r for r in await storage.list_agent_runs(TENANT, limit=20) if r["agent_type"] == "leads_research"]
    utan = MemoryStorage()
    pid2 = await _prepare_prospect(utan)
    monkeypatch.setenv("LEADS_HANDELSER_NYHETSSOK", "")
    await _kor_research(utan, pid2)
    [bas] = [r for r in await utan.list_agent_runs(TENANT, limit=20) if r["agent_type"] == "leads_research"]
    assert korningar[0]["tokens_in"] - bas["tokens_in"] == 700
    assert korningar[0]["tokens_out"] - bas["tokens_out"] == 30


# -- Följa flödet: utfallet sparas (S5) ---------------------------------------


def _koder(utfall):
    return [(k["kalla"], k["utfall"]) for k in utfall["kallor"]]


@pytest.mark.anyio
async def test_en_hämtning_utan_träff_sparas_med_utfall_per_källa(pa, natet):
    storage = MemoryStorage()
    tid, p = await _prospekt(storage)
    assert (await storage.get_prospect(tid, p["id"])).get("handelser_utfall") is None  # aldrig hämtat
    sidhamtning.starta(storage, tid)
    assert await handelser.hamta_for_prospekt(storage, tid, p, material="x") == []
    sparad = await storage.get_prospect(tid, p["id"])
    assert sparad["handelser"] == []
    assert _koder(sparad["handelser_utfall"]) == [
        ("jobtech", "inga"), ("mynewsdesk", "inga"), ("nyhetssokning", "avstangt"), ("apify", "ingen_sida"),
    ]
    hamtad = datetime.fromisoformat(sparad["handelser_utfall"]["hamtad_at"])
    assert datetime.now(timezone.utc) - hamtad < timedelta(minutes=1)


@pytest.mark.anyio
async def test_träff_hoppar_över_de_dyrare_källorna_och_räknas(pa, sok_pa, natet):
    _logg, svar = natet
    svar["json"] = {"hits": [_annons(), _annons("Lagerarbetare", url="https://arbetsformedlingen.se/platsbanken/annonser/2")]}
    storage = MemoryStorage()
    tid, p = await _prospekt(storage)
    await handelser.hamta_for_prospekt(storage, tid, p)
    utfall = (await storage.get_prospect(tid, p["id"]))["handelser_utfall"]
    assert utfall["kallor"][0] == {"kalla": "jobtech", "utfall": "traff", "antal": 2}
    assert _koder(utfall)[2:] == [("nyhetssokning", "hoppad"), ("apify", "hoppad")]


@pytest.mark.anyio
async def test_en_ny_hämtning_skriver_över_de_gamla_händelserna(pa, natet):
    _logg, svar = natet
    svar["json"] = {"hits": [_annons("Säljare", dagar=170)]}
    storage = MemoryStorage()
    tid, p = await _prospekt(storage)
    await handelser.hamta_for_prospekt(storage, tid, p)
    assert [h["rubrik"] for h in (await storage.get_prospect(tid, p["id"]))["handelser"]] == ["Säljare"]
    svar["json"] = {"hits": []}
    assert await handelser.hamta_for_prospekt(storage, tid, p) == []
    assert (await storage.get_prospect(tid, p["id"]))["handelser"] == []


@pytest.mark.anyio
async def test_en_källa_som_faller_ger_en_kod_och_cachas_som_fel(pa, natet):
    logg, svar = natet
    svar["json"] = RuntimeError("JobTech svarade inte: hemlig detalj")
    storage = MemoryStorage()
    tid, p = await _prospekt(storage)
    sidhamtning.starta(storage, tid)
    await handelser.hamta_for_prospekt(storage, tid, p)
    utfall = (await storage.get_prospect(tid, p["id"]))["handelser_utfall"]
    assert utfall["kallor"][0] == {"kalla": "jobtech", "utfall": "fel"}
    assert "RuntimeError" not in str(utfall) and "hemlig" not in str(utfall)
    fore = len(logg)
    sidhamtning.starta(storage, tid)
    await handelser.hamta_for_prospekt(storage, tid, p)
    assert len([r for r in logg[fore:] if r[0] == "json"]) == 0  # felet cachat ett dygn
    assert (await storage.get_prospect(tid, p["id"]))["handelser_utfall"]["kallor"][0] == {
        "kalla": "jobtech", "utfall": "fel", "cache": True,
    }


@pytest.mark.anyio
async def test_taket_syns_i_utfallet(pa, sok_pa, natet, monkeypatch):
    monkeypatch.setattr(handelser.Nyhetssokning, "tak_per_dygn", 0)
    storage = MemoryStorage()
    tid, p = await _prospekt(storage)
    await handelser.hamta_for_prospekt(storage, tid, p)
    assert ("nyhetssokning", "tak") in _koder((await storage.get_prospect(tid, p["id"]))["handelser_utfall"])


@pytest.mark.anyio
async def test_sökningen_som_inte_kunde_köra_är_ett_fel_inte_inga_träffar(pa, sok_pa, natet, monkeypatch):
    async def faller(company_name, geografi=None):
        return {"traffar": [], "kallor": [], "fel": True}

    monkeypatch.setattr("app.leads.discovery.sok_bolagsnyheter", faller)
    storage = MemoryStorage()
    tid, p = await _prospekt(storage)
    await handelser.hamta_for_prospekt(storage, tid, p)
    assert ("nyhetssokning", "fel") in _koder((await storage.get_prospect(tid, p["id"]))["handelser_utfall"])


# -- Lagringen och migrationen ------------------------------------------------


def test_handelser_skrivs_som_bedömningens_övriga_fynd():
    import inspect

    from app.storage import base, postgres

    assert "handelser" in base.BEDOMNINGSFALT
    kod = inspect.getsource(postgres)
    # Avkodningen bär också spår B:s kontaktspår (sammanslagningen buddy/samlat).
    assert '"score_breakdown", "jev", "signaler", "webbrevision", "kontaktspar", "handelser", "handelser_utfall"' in kod
    assert '"score_breakdown", "jev", "signaler", "webbrevision", "handelser"' in kod
    assert kod.count('"webbrevision", "handelser"') >= 2  # båda listorna i spara_bedomning


def test_migration_204_lägger_listan_på_prospekten():
    from pathlib import Path

    rot = Path(__file__).resolve().parents[3]
    fil = rot / "db" / "migrations" / "20261206201000_204_handelser.sql"
    sql = "\n".join(r for r in fil.read_text(encoding="utf-8").splitlines() if not r.lstrip().startswith("--")).lower()
    assert "alter table public.prospects add column if not exists handelser jsonb;" in sql
    assert "jsonb_typeof(handelser) = 'array'" in sql
    assert "alter table public.prospects add column if not exists handelser_utfall jsonb;" in sql
    assert "jsonb_typeof(handelser_utfall) = 'object'" in sql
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
    flyttad = await main.get_prospect(mtid, str(ut["id"]))
    assert flyttad["handelser"][0]["typ"] == "platsannons"
    assert flyttad["handelser_utfall"]["kallor"][0]["kalla"] == "jobtech"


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
        return namn not in ("handelser", "handelser_utfall")

    monkeypatch.setattr(main, "har_prospektkolumn", utan_204)
    mtid = (await main.list_tenants())[0]["id"]
    ut = await admin_flytt._importera_prospekt(main, mtid, post, "development")
    assert ut["resultat"] == "importerad"
    flyttad = await main.get_prospect(mtid, str(ut["id"]))
    assert not flyttad.get("handelser") and not flyttad.get("handelser_utfall")
