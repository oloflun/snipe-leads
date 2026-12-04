"""Den spårade länken: demolänken hela vägen och kundens egen webbplats (tillägget webblank).

Antons beställning 2026-12-03 (docs/crm/SPARAD-LANK.md): demolänken ska
fungera och matcha mottagaren så att vi pålitligt ser vem som besökt sidan, och
kunderna ska kunna länka sin egen webbplats på samma sätt och se det precis som
vi. Allt i minne (MemoryStorage speglar SQL-funktionerna i migration 173).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import DEFAULT_TENANT_ID, get_settings
from app.leads import demolank, stilkontroll, webblank
from app.storage.memory import MemoryStorage

pytestmark = pytest.mark.anyio

TENANT = "tenant-a"
ANDRA = "tenant-b"
CHROME = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130.0 Safari/537.36"
SAJT = "https://acme.test/tjanster"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def bas(monkeypatch):
    monkeypatch.setattr(get_settings(), "publik_bas_url", "https://snajp.test")


def _tillagg(storage, tenant: str, *nycklar: str) -> None:
    storage.__dict__.setdefault("_crm_tillgang", {})[tenant] = {"addons": list(nycklar), "trial_slut": None}


async def _trad(storage, tenant: str = TENANT, namn: str = "Mottagarbolaget AB", epost: str = "anna@mottagarbolaget.test"):
    prospekt = await storage.create_prospect(tenant, company_name=namn, contact_name="Anna", contact_email=epost)
    trad = await storage.ensure_outreach_thread(tenant, prospect_id=prospekt["id"])
    return prospekt, trad


TEXT = "Hej Anna,\n\nNi bygger hus åt föreningar.\n\nVill du veta mer bokar vi en genomgång.\n\nVänliga hälsningar,\nAnton"
INST_WEBB = {"erbjudanden": {"webbplats": SAJT}}
INST_BADA = {"erbjudanden": {"webbplats": SAJT, "demo": "/demo/leads"}}


# -- Formen -------------------------------------------------------------------


def test_lanken_gar_direkt_till_kundens_sajt_med_token_sist():
    assert webblank.lank(SAJT, "abcDEF12345") == "https://acme.test/tjanster?snajp_besok=abcDEF12345"
    # Befintlig fråga behålls, token sist och före fragmentet.
    assert webblank.lank("https://acme.test/?utm=x#kontakt", "abcDEF12345") == "https://acme.test/?utm=x&snajp_besok=abcDEF12345#kontakt"
    assert webblank.har_webblank("text https://acme.test/?snajp_besok=abcDEF12345")
    assert not webblank.har_webblank("https://acme.test/?snajp_besok=kort")


def test_raden_har_demolankens_form_och_tilltal():
    url = "https://acme.test/?snajp_besok=abcDEF12345"
    assert webblank.rad(url, sprak="sv", du=True) == f"Länk till vår webbplats, där du kan läsa mer om oss: {url}"
    assert webblank.rad(url, sprak="sv", du=False).startswith("Länk till vår webbplats, där ni kan")
    assert webblank.rad(url, sprak="en", du=True).startswith("Here is a link to our website")


def test_adressen_ar_en_absolut_adress_till_kundens_sajt():
    assert webblank.giltig_url("acme.test") == "https://acme.test"
    assert webblank.giltig_url("/demo") is None  # ingen väg på Snajps sajt här
    assert webblank.giltig_url("https://acme.test/?snajp_besok=x") is None  # hade gett två token
    assert webblank.giltig_url("inte en adress") is None
    assert webblank.normalisera({"Iris": "acme.test", "X": "fel adress"}) == {"Iris": "https://acme.test"}
    with pytest.raises(ValueError, match="inte finns bland era produkter"):
        webblank.validera({"Okänd": "https://acme.test"}, ["Iris"])
    assert webblank.validera("", []) is None


def test_samma_webbplats_utan_www_och_med_underdoman():
    assert webblank.samma_webbplats(SAJT, "https://www.acme.test")
    assert webblank.samma_webbplats(SAJT, "https://shop.acme.test")
    assert not webblank.samma_webbplats(SAJT, "https://acme.test.evil.example")
    assert not webblank.samma_webbplats(SAJT, "https://annan.test")
    assert not webblank.samma_webbplats(SAJT, None)


def test_stilgrinden_raknar_webbplatsraden_som_kodens_tillagg():
    rad = webblank.rad("https://acme.test/?snajp_besok=abcDEF12345", sprak="sv", du=True)
    med = demolank.med_demolank(TEXT, rad)
    assert rad in med
    utan = TEXT.split("\n\nVänliga")[0]
    assert stilkontroll.uppmaning(med) == stilkontroll.uppmaning(utan) != ""


# -- Utkastet -------------------------------------------------------------------


async def test_utan_tillagget_andras_ingenting_och_demolanken_galler(bas):
    storage = MemoryStorage()
    _, trad = await _trad(storage)
    # Adress men inget tillägg: exakt dagens väg (demolänken, eller ingenting).
    assert await demolank.lagg_till(storage, TENANT, trad["id"], TEXT, sprak="sv", installningar=INST_WEBB) == TEXT
    med_demo = await demolank.lagg_till(storage, TENANT, trad["id"], TEXT, sprak="sv", installningar=INST_BADA)
    assert "/prova/" in med_demo and "besok=" not in med_demo
    assert {d["slag"] for d in storage.demolankar.values()} == {"demo"}


async def test_med_tillagget_star_webbplatsraden_i_demoradens_stalle(bas):
    storage = MemoryStorage()
    _tillagg(storage, TENANT, "webblank")
    _, trad = await _trad(storage)
    ny = await demolank.lagg_till(storage, TENANT, trad["id"], TEXT, sprak="sv", installningar=INST_BADA)
    (lank,) = storage.demolankar.values()
    assert lank["slag"] == "webbplats" and lank["mal_url"] == SAJT and lank["thread_id"] == trad["id"]
    rad = f"Länk till vår webbplats, där du kan läsa mer om oss: {SAJT}?snajp_besok={lank['token']}"
    assert f"genomgång.\n\n{rad}\n\nVänliga hälsningar," in ny
    assert "/prova/" not in ny  # ett mejl bär en länk
    # Idempotent: en omskrivning eller ett godkännande lägger inte till en rad till.
    assert await demolank.lagg_till(storage, TENANT, trad["id"], ny, sprak="sv", installningar=INST_BADA) == ny


async def test_en_token_per_trad_och_en_per_mottagare(bas):
    storage = MemoryStorage()
    _tillagg(storage, TENANT, "webblank")
    _, trad = await _trad(storage)
    forsta = await demolank.lagg_till(storage, TENANT, trad["id"], TEXT, sprak="sv", installningar=INST_WEBB)
    # Uppföljningen i samma tråd (en ny text) får samma token.
    uppfoljning = await demolank.lagg_till(storage, TENANT, trad["id"], TEXT.replace("hus", "tak"), sprak="sv", installningar=INST_WEBB)
    token = next(iter(storage.demolankar))
    assert token in forsta and token in uppfoljning
    # Två mottagare i samma bolag: ett bolag är ett prospekt (grinden i create_prospect), så
    # bolaget har en tråd och en mottagare, och därmed en token.
    samma, samma_trad = await _trad(storage, namn="Mottagarbolaget AB", epost="per@mottagarbolaget.test")
    assert samma.get("fanns_redan") and samma_trad["id"] == trad["id"]
    # Ett annat bolag är en annan tråd och en annan token.
    _, annan = await _trad(storage, namn="Annat bolag AB", epost="per@annat.test")
    await demolank.lagg_till(storage, TENANT, annan["id"], TEXT, sprak="sv", installningar=INST_WEBB)
    assert len({d["thread_id"] for d in storage.demolankar.values()}) == 2 == len(storage.demolankar)


async def test_demo_och_webbplats_far_var_sin_token_i_samma_trad(bas):
    storage = MemoryStorage()
    _, trad = await _trad(storage)
    demo = await storage.demolanktoken(TENANT, thread_id=trad["id"], mal_url="/demo")
    webb = await storage.demolanktoken(TENANT, thread_id=trad["id"], mal_url=SAJT, slag="webbplats")
    assert demo != webb
    assert await storage.demolanktoken(TENANT, thread_id=trad["id"], mal_url="/demo/leads") == demo


# -- Pålitligheten: klick och besök ---------------------------------------------------


async def test_demobesok_kraver_ett_klick_forst_och_raknas_en_gang():
    storage = MemoryStorage()
    _, trad = await _trad(storage)
    token = await storage.demolanktoken(TENANT, thread_id=trad["id"], mal_url="/demo")
    # Ett besök som postas utan att länken öppnats tas inte emot.
    assert await storage.registrera_demolank(token, typ="besok", user_agent=CHROME) is None
    assert await storage.registrera_demolank(token, typ="klick", user_agent=CHROME) == "/demo"
    assert await storage.registrera_demolank(token, typ="besok", user_agent=CHROME) == "ok"
    # Dubbla flikar och omladdningar: ett besök per halvtimme.
    assert await storage.registrera_demolank(token, typ="besok", user_agent=CHROME) == "ok"
    rader = await storage.demobesok(TENANT)
    assert (rader[0]["klick"], rader[0]["besok"]) == (1, 1)


async def test_eposskyddets_klick_ar_aldrig_ett_besok():
    storage = MemoryStorage()
    _, trad = await _trad(storage)
    token = await storage.demolanktoken(TENANT, thread_id=trad["id"], mal_url="/demo")
    await storage.registrera_demolank(token, typ="klick", user_agent="Mozilla/5.0 (compatible; Proofpoint URL Defense)")
    await storage.registrera_demolank(token, typ="klick", user_agent="")
    (rad,) = await storage.demobesok(TENANT)
    assert (rad["klick"], rad["besok"], rad["skanner_klick"]) == (0, 0, 2)
    assert await storage.demolank_totalt(TENANT) == {"lankar": 1, "klickade": 0, "besokta": 0}


async def test_klick_inom_tva_minuter_ar_en_skanner_men_ett_besok_ar_mottagaren():
    """Granskningen 2026-12-03, fynd 1: tvåminutersregeln gäller bara klick. Den
    som öppnar mejlet direkt och klickar på sidan är den mest intresserade."""
    storage = MemoryStorage()
    _, trad = await _trad(storage)
    koat = await storage.queue_outreach_message(
        TENANT, thread_id=trad["id"], body="Hej", subject="Ä", humanizer_variant="snajp:humanizer-svenska",
        scheduled_at=None, status="awaiting_review",
    )
    await storage.mark_outreach_message_sent(TENANT, koat["message"]["id"], datetime.now(timezone.utc).isoformat())
    token = await storage.demolanktoken(TENANT, thread_id=trad["id"], mal_url="/demo")
    await storage.registrera_demolank(token, typ="klick", user_agent=CHROME)
    await storage.registrera_demolank(token, typ="besok", user_agent=CHROME)
    (rad,) = await storage.demobesok(TENANT)
    assert rad["besok"] == 1 and rad["klick"] == 0


async def test_taket_hindrar_en_loop_fran_att_fylla_tabellen():
    storage = MemoryStorage()
    _, trad = await _trad(storage)
    token = await storage.demolanktoken(TENANT, thread_id=trad["id"], mal_url="/demo")
    for _ in range(60):
        # Mottagaren kommer alltid fram, också efter taket.
        assert await storage.registrera_demolank(token, typ="klick", user_agent=CHROME) == "/demo"
    assert len(storage.demolankar[token]["handelser"]) == 50


async def test_okand_och_felformad_token_ger_ingenting():
    storage = MemoryStorage()
    assert await storage.registrera_demolank("finnsinte123", typ="klick", user_agent=CHROME) is None
    assert await storage.registrera_demolank("finnsinte123", typ="besok", origin="https://acme.test") is None


def test_token_ar_lang_och_slumpad_nog():
    tokens = {demolank.ny_token() for _ in range(2000)}
    assert len(tokens) == 2000
    assert all(len(t) == 11 and set(t) <= set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_") for t in tokens)


async def test_skriptet_maste_posta_fran_kundens_egen_sajt():
    storage = MemoryStorage()
    _tillagg(storage, TENANT, "webblank")
    _, trad = await _trad(storage)
    token = await storage.demolanktoken(TENANT, thread_id=trad["id"], mal_url=SAJT, slag="webbplats")
    # En annan sida (eller en annan kunds sajt) kan inte posta i mottagarens namn.
    assert await storage.registrera_demolank(token, typ="klick", user_agent=CHROME, origin="https://annan.test") is None
    assert await storage.registrera_demolank(token, typ="klick", user_agent=CHROME, origin="https://www.acme.test") == "ok"
    assert await storage.registrera_demolank(token, typ="besok", user_agent=CHROME, origin="https://acme.test") == "ok"
    (rad,) = await storage.demobesok(TENANT, slag="webbplats")
    assert (rad["klick"], rad["besok"], rad["epost"]) == (1, 1, "anna@mottagarbolaget.test")
    # Webbplatsens besök räknas aldrig som demobesök, och tvärtom.
    assert await storage.demobesok(TENANT) == []


async def test_webbplatsens_besok_kraver_skriptets_klick_forst():
    storage = MemoryStorage()
    _tillagg(storage, TENANT, "webblank")
    _, trad = await _trad(storage)
    token = await storage.demolanktoken(TENANT, thread_id=trad["id"], mal_url=SAJT, slag="webbplats")
    assert await storage.registrera_demolank(token, typ="besok", user_agent=CHROME, origin="https://acme.test") is None
    # En demotoken går inte att använda från en kunds sajt, och en webbplatstoken inte i demon.
    demo = await storage.demolanktoken(TENANT, thread_id=trad["id"], mal_url="/demo")
    assert await storage.registrera_demolank(demo, typ="klick", user_agent=CHROME, origin="https://acme.test") is None
    await storage.registrera_demolank(token, typ="klick", user_agent=CHROME, origin="https://acme.test")
    assert await storage.registrera_demolank(token, typ="besok", user_agent=CHROME) is None


async def test_provlanken_visar_att_skriptet_hors_men_raknas_aldrig_som_mottagare():
    storage = MemoryStorage()
    _tillagg(storage, TENANT, "webblank")
    assert await storage.webblank_skript_hort(TENANT) is None
    prov = await storage.webblank_provtoken(TENANT, mal_url=SAJT)
    assert await storage.webblank_provtoken(TENANT, mal_url=SAJT) == prov
    await storage.registrera_demolank(prov, typ="klick", user_agent=CHROME, origin="https://acme.test")
    assert await storage.webblank_skript_hort(TENANT) is not None
    assert await storage.demobesok(TENANT, slag="webbplats") == []
    assert (await storage.demolank_totalt(TENANT, slag="webbplats"))["lankar"] == 0


async def test_en_kund_ser_aldrig_en_annan_kunds_besok():
    storage = MemoryStorage()
    _tillagg(storage, TENANT, "webblank")
    _, trad = await _trad(storage)
    token = await storage.demolanktoken(TENANT, thread_id=trad["id"], mal_url=SAJT, slag="webbplats")
    await storage.registrera_demolank(token, typ="klick", user_agent=CHROME, origin="https://acme.test")
    assert await storage.demobesok(ANDRA, slag="webbplats") == []
    assert await storage.webblank_skript_hort(ANDRA) is None


# -- API:t ------------------------------------------------------------------------


def _klient(app) -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


KUND = {"X-API-Key": get_settings().snajp_demo_api_key}


async def test_utan_tillagget_svarar_api_t_ingenting_och_adressen_gar_inte_att_spara():
    from app.main import app

    async with app.router.lifespan_context(app):
        _tillagg(app.state.storage, DEFAULT_TENANT_ID)
        async with _klient(app) as klient:
            lage = await klient.get("/api/leads/webblank", headers=KUND)
            spara = await klient.put("/api/leads/erbjudanden", headers=KUND, json={"webbplats": SAJT})
            prov = await klient.post("/api/leads/webblank/prov", headers=KUND)
    assert lage.status_code == 200 and lage.json() == {"tillagg": False}
    assert spara.status_code == 403 and spara.json()["detail"]["code"] == "addon_missing"
    assert prov.status_code == 403


async def test_med_tillagget_ser_kunden_sina_besok_och_leadets_historik(monkeypatch):
    from app.main import app

    monkeypatch.setattr(get_settings(), "publik_bas_url", "https://snajp.test")
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        _tillagg(storage, DEFAULT_TENANT_ID, "webblank")
        prospekt, trad = await _trad(storage, DEFAULT_TENANT_ID, namn="Besökarbolaget AB")
        async with _klient(app) as klient:
            spara = await klient.put("/api/leads/erbjudanden", headers=KUND, json={"webbplats": SAJT})
            assert spara.status_code == 200, spara.text
            assert spara.json()["webbplats"] == SAJT
            token = await storage.demolanktoken(DEFAULT_TENANT_ID, thread_id=trad["id"], mal_url=SAJT, slag="webbplats")
            await storage.registrera_demolank(token, typ="klick", user_agent=CHROME, origin="https://acme.test")
            await storage.registrera_demolank(token, typ="besok", user_agent=CHROME, origin="https://acme.test")
            # Ett demoklick i samma tråd står inte i kundens historik (SEC-08).
            demo = await storage.demolanktoken(DEFAULT_TENANT_ID, thread_id=trad["id"], mal_url="/demo")
            await storage.registrera_demolank(demo, typ="klick", user_agent=CHROME)
            lage = await klient.get("/api/leads/webblank", headers=KUND)
            prov = await klient.post("/api/leads/webblank/prov", headers=KUND)
            historik = await klient.get(f"/api/leads/prospects/{prospekt['id']}/tidslinje", headers=KUND)
    svar = lage.json()
    assert svar["tillagg"] is True and svar["webbplats"] == SAJT
    assert svar["skriptrad"] == '<script src="https://snajp.test/besok.js" async></script>'
    assert svar["totalt"] == {"lankar": 1, "klickade": 1, "besokta": 1}
    (rad,) = svar["besokare"]
    assert (rad["foretag"], rad["epost"], rad["besok"]) == ("Besökarbolaget AB", "anna@mottagarbolaget.test", 1)
    assert prov.status_code == 200 and prov.json()["lank"].startswith(f"{SAJT}?snajp_besok=")
    webbesok = [h["rubrik"] for h in historik.json()["handelser"] if h["typ"] == "webbesok"]
    assert sorted(webbesok) == ["besok", "klick"]


async def test_i_testlage_gar_adressen_inte_att_andra(monkeypatch):
    from app import testlage
    from app.main import app

    async def i_testlage(*_a, **_k):
        return True

    monkeypatch.setattr(testlage, "ar_testlage", i_testlage)
    async with app.router.lifespan_context(app):
        _tillagg(app.state.storage, DEFAULT_TENANT_ID, "webblank")
        async with _klient(app) as klient:
            spara = await klient.put("/api/leads/erbjudanden", headers=KUND, json={"webbplats": SAJT})
            prov = await klient.post("/api/leads/webblank/prov", headers=KUND)
    assert spara.status_code == 403 and spara.json()["detail"]["kod"] == "testlage"
    assert prov.status_code == 403


async def test_adminens_demolista_bar_mottagarens_adress_men_inga_webbplatsbesok():
    from app.api.leads import demolankslage

    storage = MemoryStorage()
    _tillagg(storage, TENANT, "webblank")
    _, trad = await _trad(storage)
    demo = await storage.demolanktoken(TENANT, thread_id=trad["id"], mal_url="/demo")
    await storage.registrera_demolank(demo, typ="klick", user_agent=CHROME)
    webb = await storage.demolanktoken(TENANT, thread_id=trad["id"], mal_url=SAJT, slag="webbplats")
    await storage.registrera_demolank(webb, typ="klick", user_agent=CHROME, origin="https://acme.test")
    svar = await demolankslage(storage, TENANT)
    (rad,) = svar["besokare"]
    assert rad["epost"] == "anna@mottagarbolaget.test"
    assert svar["totalt"] == {"lankar": 1, "klickade": 1, "besokta": 0, "konton": 0}


def test_gamla_tider_raknas_inte_in_i_fonstren():
    # Klockan i minnet följer SQL: en händelse äldre än tolv timmar öppnar inget besök.
    gammal = (datetime.now(timezone.utc) - timedelta(hours=13)).isoformat()
    storage = MemoryStorage()
    storage.demolankar["abcDEF12345"] = {
        "token": "abcDEF12345", "tenant_id": TENANT, "thread_id": "t", "mal_url": "/demo", "slag": "demo",
        "created_at": gammal, "handelser": [{"typ": "klick", "skanner": False, "user_agent": CHROME, "created_at": gammal}],
    }
    import asyncio

    assert asyncio.run(storage.registrera_demolank("abcDEF12345", typ="besok", user_agent=CHROME)) is None


# -- Granskningen 2026-12-03: ett test per fynd, vart och ett föll mot den gamla koden -------------

MIGRATION = (
    __import__("pathlib").Path(__file__).resolve().parents[3]
    / "db" / "migrations" / "20261203150000_173_sparad_webbplatslank.sql"
).read_text(encoding="utf-8")


def _funktion(namn: str, signatur: str) -> str:
    start = MIGRATION.index(f"create or replace function public.{namn}({signatur}")
    return MIGRATION[start: MIGRATION.index("$$;", start)]


async def test_fynd1_ett_skannerbesok_spar_inte_mottagarens_eget_besok():
    storage = MemoryStorage()
    _tillagg(storage, TENANT, "webblank")
    _, trad = await _trad(storage)
    demo = await storage.demolanktoken(TENANT, thread_id=trad["id"], mal_url="/demo")
    await storage.registrera_demolank(demo, typ="klick", user_agent=CHROME)
    await storage.registrera_demolank(demo, typ="besok", user_agent="Mozilla/5.0 (compatible; Proofpoint URL Defense)")
    await storage.registrera_demolank(demo, typ="besok", user_agent=CHROME)
    assert (await storage.demobesok(TENANT))[0]["besok"] == 1
    webb = await storage.demolanktoken(TENANT, thread_id=trad["id"], mal_url=SAJT, slag="webbplats")
    await storage.registrera_demolank(webb, typ="klick", user_agent=CHROME, origin="https://acme.test")
    await storage.registrera_demolank(webb, typ="besok", user_agent="HeadlessChrome", origin="https://acme.test")
    assert await storage.registrera_demolank(webb, typ="besok", user_agent=CHROME, origin="https://acme.test") == "ok"
    assert (await storage.demobesok(TENANT, slag="webbplats"))[0]["besok"] == 1
    # I SQL:en: dubblettspärren räknar bara besök som inte är skanner, och besöket har ingen tvåminutersregel.
    for kropp in (_funktion("demolank_besok", "p_token text, p_ua text"), _funktion("webblank_handelse", "p_token")):
        assert "h.typ = 'besok' and not h.skanner" in kropp
    assert "interval '2 minutes'" not in _funktion("demolank_besok", "p_token text, p_ua text")
    assert "p_typ = 'klick' and l.thread_id is not null" in _funktion("webblank_handelse", "p_token")


def test_fynd2_parametern_pa_kundens_sajt_ar_snajps_egen():
    assert webblank.PARAM == "snajp_besok"
    # En adress där kunden själv använder `besok` är giltig och rörs inte.
    assert webblank.giltig_url("https://acme.test/?besok=nybesok") == "https://acme.test/?besok=nybesok"
    # Resten av frågan lämnas tecken för tecken.
    assert webblank.lank("https://acme.test/p?ref&x=a%2Fb", "abcDEF12345") == "https://acme.test/p?ref&x=a%2Fb&snajp_besok=abcDEF12345"
    assert not webblank.har_webblank("https://acme.test/?besok=abcDEF12345")


async def test_fynd3_utan_tillagget_tas_inga_besok_emot_och_raden_tas_bort_fore_godkannandet(bas):
    storage = MemoryStorage()
    _tillagg(storage, TENANT, "webblank")
    _, trad = await _trad(storage)
    med = await demolank.lagg_till(storage, TENANT, trad["id"], TEXT, sprak="sv", installningar=INST_BADA)
    token = next(t for t, d in storage.demolankar.items() if d["slag"] == "webbplats")
    assert f"snajp_besok={token}" in med
    _tillagg(storage, TENANT)  # tillägget stängs
    assert await storage.registrera_demolank(token, typ="klick", user_agent=CHROME, origin="https://acme.test") is None
    # Vid godkännandet: webbplatsraden bort, demolänken i dess ställe.
    efter = await demolank.lagg_till(storage, TENANT, trad["id"], med, sprak="sv", installningar=INST_BADA)
    assert "snajp_besok=" not in efter and "/prova/" in efter
    assert efter.count("\n\n\n") == 0
    # Adressen borttagen men tillägget kvar: samma sak.
    _tillagg(storage, TENANT, "webblank")
    utan_adress = await demolank.lagg_till(storage, TENANT, trad["id"], med, sprak="sv", installningar={"erbjudanden": {}})
    assert utan_adress == TEXT
    assert "'webblank' = any(w.addons)" in _funktion("webblank_handelse", "p_token")


async def test_fynd4_get_leder_aldrig_en_webbplats_eller_provtoken_vidare():
    storage = MemoryStorage()
    _tillagg(storage, TENANT, "webblank")
    _, trad = await _trad(storage)
    webb = await storage.demolanktoken(TENANT, thread_id=trad["id"], mal_url="https://var-som-helst.example", slag="webbplats")
    prov = await storage.webblank_provtoken(TENANT, mal_url="https://var-som-helst.example")
    assert await storage.registrera_demolank(webb, typ="klick", user_agent=CHROME) is None
    assert await storage.registrera_demolank(prov, typ="klick", user_agent=CHROME) is None
    assert storage.demolankar[webb]["handelser"] == []
    assert "where token = p_token and slag = 'demo'" in _funktion("demolank_klick", "p_token")


async def test_fynd6_ett_besok_utan_user_agent_ar_en_skanner():
    storage = MemoryStorage()
    _, trad = await _trad(storage)
    demo = await storage.demolanktoken(TENANT, thread_id=trad["id"], mal_url="/demo")
    await storage.registrera_demolank(demo, typ="klick", user_agent=CHROME)
    await storage.registrera_demolank(demo, typ="besok", user_agent="")
    assert (await storage.demobesok(TENANT))[0]["besok"] == 0
    assert "v_skanner := v_ua = ''" in _funktion("demolank_besok", "p_token text, p_ua text")


async def test_fynd7_klickens_tider_raknar_inte_skannrar():
    storage = MemoryStorage()
    _, trad = await _trad(storage)
    demo = await storage.demolanktoken(TENANT, thread_id=trad["id"], mal_url="/demo")
    await storage.registrera_demolank(demo, typ="klick", user_agent="")
    (rad,) = await storage.demobesok(TENANT)
    assert (rad["klick"], rad["senaste_klick"], rad["forsta_klick"]) == (0, None, None)
    postgres = (__import__("pathlib").Path(__file__).resolve().parents[2] / "app" / "storage" / "postgres.py").read_text(encoding="utf-8")
    assert "max(h.created_at) filter (where h.typ = 'klick' and not h.skanner) as senaste_klick" in postgres


async def test_fynd8_slaget_avgors_av_tokenen_inte_av_origin():
    storage = MemoryStorage()
    _, trad = await _trad(storage)
    demo = await storage.demolanktoken(TENANT, thread_id=trad["id"], mal_url="/demo")
    await storage.registrera_demolank(demo, typ="klick", user_agent=CHROME)
    # Demons besök tas emot oavsett vilken origin webbläsaren skickar (null, främmande).
    assert await storage.registrera_demolank(demo, typ="besok", user_agent=CHROME, origin="null") == "ok"
    assert "public.lank_handelse(p_token text, p_typ text, p_origin text, p_ua text)" in MIGRATION
    assert "if v_slag = 'demo' then" in _funktion("lank_handelse", "p_token")


async def test_fynd9_en_befintlig_token_behaller_sitt_mal():
    storage = MemoryStorage()
    _, trad = await _trad(storage)
    token = await storage.demolanktoken(TENANT, thread_id=trad["id"], mal_url=SAJT, slag="webbplats")
    assert await storage.demolanktoken(TENANT, thread_id=trad["id"], mal_url="https://ny.test", slag="webbplats") == token
    assert storage.demolankar[token]["mal_url"] == SAJT
    postgres = (__import__("pathlib").Path(__file__).resolve().parents[2] / "app" / "storage" / "postgres.py").read_text(encoding="utf-8")
    assert "do update set token = ss_demolankar.token" in postgres


def test_fynd10_taket_och_dubblettsparren_tar_ett_las_per_token():
    for namn, signatur in (("demolank_klick", "p_token"), ("demolank_besok", "p_token text, p_ua text"), ("webblank_handelse", "p_token")):
        kropp = _funktion(namn, signatur)
        las = kropp.index("pg_advisory_xact_lock(hashtextextended(l.token, 173))")
        assert las < kropp.index("interval '1 day') >= 50"), namn
