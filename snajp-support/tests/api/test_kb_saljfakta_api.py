"""Säljfakta ur webbplatsen genom API:t (P7, tillägg B punkt 1, 7 och 8).

POST /api/kb/skanna med `profiler` och `adresser`, lagringen (direkt i
onboardingens första hämtning, annars förslag med gammalt bredvid nytt),
GET /api/kb/salj/luckor, GET /api/kb/kallor, förloppet på hämtningens rad,
takten, spärren mot adresser utanför kundens webbplats och kundisoleringen.

Inget nät och ingen modell: hämtaren läser den sparade sajten i
tests/fixtures/kb_saljsajt, och modellen är stubben ur tests/test_kb_saljfakta_sajt.
Varje test har en egen kund, eftersom minneslagret delas av testerna.
"""

from __future__ import annotations

import asyncio
import itertools

import pytest
from httpx import ASGITransport, AsyncClient

from app import kb_skanning as ks
from app.api import kb as kb_api
from app.config import SALJSLAG, get_settings
from app.main import app
from tests.test_kb_saljfakta_sajt import BELAGDA, FIXTURER, PAHITTADE, SAJT, _modell, _u

MASTER = {"X-API-Key": get_settings().snajp_master_api_key}
_lopnummer = itertools.count(1)


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _client():
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


class Sajt(ks.SimuleradHamtare):
    """Den sparade sajten, med möjlighet att byta text på en sida."""

    byten: dict[str, tuple[str, str]] = {}

    def __init__(self, **_) -> None:
        # Hämtningens klocka (max_sekunder) gäller den riktiga hämtaren.
        super().__init__(FIXTURER, SAJT)

    def hamta(self, url: str) -> ks.Svar:
        svar = super().hamta(url)
        if url in self.byten:
            svar.text = svar.text.replace(*self.byten[url])
        return svar


@pytest.fixture
def sajt(monkeypatch):
    """Nätet, modellen och pausen mellan sidorna byts mot stubbar."""
    Sajt.byten = {}
    mottagna: list[tuple[str, str]] = []
    monkeypatch.setattr(ks, "PublikHamtare", Sajt)
    monkeypatch.setattr(ks, "bygg_anropare", lambda: _modell(mottagna))
    monkeypatch.setattr(ks, "STANDARD_FORDROJNING", 0.0)
    monkeypatch.setattr(ks, "ar_publik_vard", lambda url: "exempel.se" in url)
    return mottagna


async def _kund(c: AsyncClient, produkter: list[str] | None = ("Mobil växel",)) -> tuple[dict, str]:
    n = next(_lopnummer)
    svar = await c.post("/api/keys", headers=MASTER, json={"tenant_name": "Nordväxel", "slug": f"kund-p7api{n:04d}", "kraver_avtal": False})
    assert svar.status_code in (200, 201), svar.text
    kropp = svar.json()
    if produkter:
        await app.state.storage.set_agent_settings(
            kropp["tenant_id"], agent_type="leads", settings={"produkter": [{"namn": p, "nytta": ""} for p in produkter]}
        )
    return {"X-API-Key": kropp["api_key"]}, kropp["tenant_id"]


async def _skanna(c: AsyncClient, nyckel: dict, **kropp) -> dict:
    r = await c.post("/api/kb/skanna", json={"webbplats": SAJT, "spara": True, **kropp}, headers=nyckel)
    assert r.status_code == 202, r.text
    for _ in range(400):
        svar = (await c.get("/api/kb/forslag", headers=nyckel)).json()
        if svar["skanning"] and svar["skanning"]["status"] != "pagar":
            assert svar["skanning"]["status"] == "klar", svar["skanning"]
            return svar
        await asyncio.sleep(0.01)
    raise AssertionError("hämtningen blev aldrig klar")


async def _ledigt() -> None:
    """Väntar tills ingen hämtning är igång i processen."""
    for _ in range(800):
        if not kb_api._pagaende:
            return
        await asyncio.sleep(0.01)
    raise AssertionError("hämtningen blev aldrig klar")


async def _salj(c: AsyncClient, nyckel: dict) -> list[dict]:
    return [a for a in (await c.get("/api/kb", headers=nyckel)).json()["articles"] if a["category"] == "salj"]


# --- Lagringen ----------------------------------------------------------------


@pytest.mark.anyio
async def test_onboardingens_forsta_hamtning_lagger_till_direkt_markt_fran_webbplatsen(sajt):
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, _ = await _kund(c)
            svar = await _skanna(c, nyckel, startad_av="onboarding", profiler=["salj"])
            artiklar = await _salj(c, nyckel)
            assert len(artiklar) == 11 and svar["forslag"] == []
            assert {a["ursprung"] for a in artiklar} == {"webbplats"}
            assert {a["slag"] for a in artiklar} == set(SALJSLAG)
            bevis = next(a for a in artiklar if a["title"] == "Mobil växel: Bevis")
            assert bevis["produkt"] == "Mobil växel" and bevis["source_url"] == _u("/kundcase/norrbygg")
            assert [b["citat"] for b in bevis["belagg"]] == [
                "Telefonikostnaden sjönk med 30 procent första året",
                "Vi slapp tre växlar och fick en. Nu svarar den som är ledig",
            ]
            # Utfallet står på hämtningens rad och finns kvar efter en omladdning.
            skanning = svar["skanning"]
            assert skanning["profiler"] == ["salj"] and skanning["sidor"] == 8
            utfall = skanning["utfall"]
            assert utfall["salj"]["tillagda"] == 11 and utfall["salj"]["forslag"] == 0
            assert utfall["salj"]["fakta"] == len(BELAGDA) and utfall["salj"]["kasserade_antal"] == len(PAHITTADE)
            assert {k["skal"] for k in utfall["salj"]["kasserade"]} >= {
                "siffror som inte står i citatet", "citatet står inte på sidan",
                "länk eller adress som inte står i citatet",
            }
            assert [p["namn"] for p in utfall["salj"]["foreslagna_produkter"]] == ["Fast telefoni", "Upphandling"]
            assert utfall["js"]["lage"] == "oppet" and utfall["js"]["anrop"] == 0
            assert _u("/tjanster") in [s["url"] for s in utfall["sidor"]["lasta"]]
            # Förloppet skrevs under hämtningen.
            assert skanning["forlopp"]["steg"] in ("hamtar", "javascript", "tar_ut") and skanning["forlopp"]["sidtak"] == 40


@pytest.mark.anyio
async def test_en_senare_hamtning_ger_forslag_och_ett_andrat_faktum_star_bredvid_det_gamla(sajt):
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, _ = await _kund(c)
            await _skanna(c, nyckel, startad_av="onboarding", profiler=["salj"])
            fore = {a["title"]: a for a in await _salj(c, nyckel)}

            # Samma sajt en gång till: ingenting nytt, ingenting ändrat.
            samma = await _skanna(c, nyckel, profiler=["salj"])
            assert samma["forslag"] == [] and samma["skanning"]["utfall"]["salj"]["oforandrade"] == 11

            # Kunden byter siffran i kundcaset. Stubben lämnar ett nytt faktum med det nya citatet.
            Sajt.byten = {_u("/kundcase/norrbygg"): ("sjönk med 30 procent", "sjönk med 35 procent")}
            BELAGDA.append({
                "slag": "bevis", "produkt": "Mobil växel", "source_url": _u("/kundcase/norrbygg"),
                "text": "Norrbyggs telefonikostnad sjönk med 35 procent första året.",
                "citat": "Telefonikostnaden sjönk med 35 procent första året",
            })
            try:
                andrad = await _skanna(c, nyckel, profiler=["salj"])
            finally:
                BELAGDA.pop()
            [forslag] = andrad["forslag"]
            gammal = fore["Mobil växel: Bevis"]
            assert forslag["slag"] == "bevis" and forslag["produkt"] == "Mobil växel"
            assert forslag["ersatter_artikel_id"] == gammal["id"]
            # Det gamla bredvid det nya.
            assert forslag["ersatter"]["id"] == gammal["id"]
            assert "30 procent" in forslag["ersatter"]["content"] and "35 procent" in forslag["content"]
            assert "30 procent" not in forslag["content"]
            utfall = andrad["skanning"]["utfall"]["salj"]
            assert utfall["andrade"] == 1 and utfall["tillagda"] == 0 and utfall["forslag"] == 0
            assert [f["citat"] for f in utfall["foraldrade"]] == ["Telefonikostnaden sjönk med 30 procent första året"]
            # Artikeln är orörd tills kunden lägger till.
            assert "30 procent" in next(a for a in await _salj(c, nyckel) if a["id"] == gammal["id"])["content"]

            # Lägg till: artikelns text byts på samma id, och inget blir dubbelt.
            b = await c.post("/api/kb/forslag/beslut", json={"ids": [forslag["id"]], "beslut": "lagg_till"}, headers=nyckel)
            assert b.json() == {"tillagda": [forslag["id"]], "avvisade": [], "fanns_redan": []}
            efter = await _salj(c, nyckel)
            assert len(efter) == 11
            ny = next(a for a in efter if a["id"] == gammal["id"])
            assert "35 procent" in ny["content"] and ny["ursprung"] == "forslag" and ny["uppdaterad_at"]


@pytest.mark.anyio
async def test_kundens_egen_forsta_hamtning_ger_forslag_inte_artiklar(sajt):
    """En befintlig kund (Buddy) som aldrig fått en hämtning startar sin
    första själv: då läggs inget till utan kundens godkännande."""
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, _ = await _kund(c)
            svar = await _skanna(c, nyckel, profiler=["salj"])
            assert await _salj(c, nyckel) == []
            assert len(svar["forslag"]) == 11 and svar["skanning"]["utfall"]["salj"]["forslag"] == 11
            assert all(f["ersatter"] is None and f["belagg"] for f in svar["forslag"])

            # Avvisat kommer inte tillbaka; samma väntande förslag dubbleras inte.
            avvisa = svar["forslag"][0]["id"]
            await c.post("/api/kb/forslag/beslut", json={"ids": [avvisa], "beslut": "avvisa"}, headers=nyckel)
            igen = await _skanna(c, nyckel, profiler=["salj"])
            assert len(igen["forslag"]) == 10 and avvisa not in [f["id"] for f in igen["forslag"]]
            assert igen["skanning"]["utfall"]["salj"]["redan_fanns"] == 11

            # En senare hämtning från onboardingen (skickad om) lägger inte heller till direkt.
            om = await _skanna(c, nyckel, startad_av="onboarding", profiler=["salj"])
            assert await _salj(c, nyckel) == [] and len(om["forslag"]) == 10


@pytest.mark.anyio
async def test_bada_profilerna_ger_supportforslag_och_saljfakta_i_samma_hamtning(sajt, monkeypatch):
    async def modell_med_support(system: str, meddelande: str) -> str:
        import json

        fakta = [f for f in BELAGDA if f"source={f['source_url']!r}" in meddelande]
        artiklar = [
            {"title": "Uppsägning", "content": "Uppsägningstiden är en månad och uppsägningen ska vara skriftlig.",
             "category": "betalning", "source_url": _u("/villkor"), "confidence": 0.9},
        ]
        return json.dumps({"fakta": fakta, "artiklar": artiklar if "/villkor'" in meddelande else []}, ensure_ascii=False)

    monkeypatch.setattr(ks, "bygg_anropare", lambda: modell_med_support)
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, _ = await _kund(c)
            svar = await _skanna(c, nyckel, startad_av="onboarding", profiler=["support", "salj"])
            # Säljfakta direkt, supportartikeln som förslag (som förut).
            assert len(await _salj(c, nyckel)) == 11
            assert [(f["title"], f["slag"]) for f in svar["forslag"]] == [("Uppsägning", None)]
            assert svar["skanning"]["profiler"] == ["support", "salj"]
            assert svar["skanning"]["utfall"]["support"] == {"forslag": 1, "redan_fanns": 0}


@pytest.mark.anyio
async def test_utan_profil_ar_hamtningen_dagens_supporthamtning(sajt):
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, _ = await _kund(c)
            svar = await _skanna(c, nyckel, startad_av="onboarding")
            assert svar["skanning"]["profiler"] == ["support"] and svar["skanning"]["utfall"]["salj"] is None
            assert await _salj(c, nyckel) == []
            assert sajt and sajt[0][0].startswith("Du skriver UTKAST till kunskapsbasartiklar")


# --- Lägg till sida och hämta om ------------------------------------------------


@pytest.mark.anyio
async def test_lagg_till_sida_hamtar_bara_den_sidan_och_den_foljer_med_i_nasta_hela_hamtning(sajt):
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, _ = await _kund(c)
            r = await c.post(
                "/api/kb/skanna",
                json={"webbplats": SAJT, "spara": True, "profiler": ["salj"], "adresser": [_u("/kundcase/norrbygg") + "#resultat"]},
                headers=nyckel,
            )
            assert r.status_code == 202, r.text
            assert r.json()["adresser"] == [_u("/kundcase/norrbygg")]
            svar = await _skanna_klar(c, nyckel)
            assert svar["skanning"]["adresser"] == [_u("/kundcase/norrbygg")] and svar["skanning"]["sidor"] == 1
            assert [f["title"] for f in svar["forslag"]] == ["Mobil växel: Bevis"]
            assert [s["url"] for s in svar["skanning"]["utfall"]["sidor"]["lasta"]] == [_u("/kundcase/norrbygg")]

            kallor = (await c.get("/api/kb/kallor", headers=nyckel)).json()
            assert kallor["webbplats"] == SAJT and kallor["tillagda"] == 1 and kallor["tillagda_tak"] == 10
            [kalla] = kallor["kallor"]
            assert kalla["url"] == _u("/kundcase/norrbygg") and kalla["tillagd_av_kund"] is True
            assert kalla["forslag"] == 1 and kalla["artiklar"] == 0 and kalla["via"] == "direkt" and kalla["senast_hamtad"]

            # Utan webbplats i anropet gäller den senaste hämtningens, och "hämta om" lägger inte till källan.
            om = await c.post(
                "/api/kb/skanna",
                json={"spara": True, "profiler": ["salj"], "adresser": [_u("/priser")], "hamta_om": True},
                headers=nyckel,
            )
            assert om.status_code == 202 and om.json()["webbplats"] == SAJT, om.text
            await _skanna_klar(c, nyckel)
            kallor = (await c.get("/api/kb/kallor", headers=nyckel)).json()
            per_url = {k["url"]: k for k in kallor["kallor"]}
            assert per_url[_u("/priser")]["tillagd_av_kund"] is False and kallor["tillagda"] == 1

            # En hel hämtning tar med den tillagda sidan, först.
            hel = await _skanna(c, nyckel, profiler=["salj"])
            assert hel["skanning"]["utfall"]["sidor"]["lasta"][0]["url"] == _u("/kundcase/norrbygg")
            assert hel["skanning"]["sidor"] == 8, "den tillagda sidan räknas en gång"


async def _skanna_klar(c: AsyncClient, nyckel: dict) -> dict:
    for _ in range(400):
        svar = (await c.get("/api/kb/forslag", headers=nyckel)).json()
        if svar["skanning"] and svar["skanning"]["status"] != "pagar":
            assert svar["skanning"]["status"] == "klar", svar["skanning"]
            return svar
        await asyncio.sleep(0.01)
    raise AssertionError("hämtningen blev aldrig klar")


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("adresser", "del_av_skalet"),
    [
        (["https://www.annan-exempel.se/tjanster"], "er egen webbplats"),
        (["http://169.254.169.254/latest/meta-data"], "er egen webbplats"),
        (["https://intern.nordvaxel-exempel.se.internal/x"], "er egen webbplats"),
        (["ftp://www.nordvaxel-exempel.se/fil"], "går inte att läsa"),
        (["https://anv:losen@www.nordvaxel-exempel.se/tjanster"], "går inte att läsa"),
        (["https://www.nordvaxel-exempel.se:8443/tjanster"], "går inte att läsa"),
        (["javascript:alert(1)"], "går inte att läsa"),
    ],
)
async def test_adresser_utanfor_webbplatsen_och_konstiga_adresser_nekas(sajt, adresser, del_av_skalet):
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, _ = await _kund(c)
            r = await c.post("/api/kb/skanna", json={"webbplats": SAJT, "spara": True, "adresser": adresser}, headers=nyckel)
            assert r.status_code == 422, r.text
            assert del_av_skalet in r.json()["detail"]["message"]
            assert r.json()["detail"]["kod"] in ("sida_annan_webbplats", "sida_olaslig")
            assert (await c.get("/api/kb/forslag", headers=nyckel)).json()["skanning"] is None, "ingen hämtning startade"


@pytest.mark.anyio
async def test_en_underdoman_som_inte_ar_publik_nekas_och_fler_an_tio_adresser_nekas(sajt, monkeypatch):
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, _ = await _kund(c)
            # Underdomänen ligger på kundens webbplats men pekar på en intern adress.
            monkeypatch.setattr(ks, "ar_publik_vard", lambda url: "intern." not in url)
            r = await c.post(
                "/api/kb/skanna",
                json={"webbplats": SAJT, "adresser": ["https://intern.nordvaxel-exempel.se/admin"]}, headers=nyckel,
            )
            assert r.status_code == 422 and r.json()["detail"]["kod"] == "sida_hittades_inte"
            elva = [_u(f"/tjanster/t{i}") for i in range(11)]
            r = await c.post("/api/kb/skanna", json={"webbplats": SAJT, "adresser": elva}, headers=nyckel)
            assert r.status_code == 422
            # Varken webbplats eller en tidigare hämtning: det finns ingen webbplats att pröva adressen mot.
            r = await c.post("/api/kb/skanna", json={"adresser": [_u("/tjanster")]}, headers=nyckel)
            assert r.status_code == 422 and r.json()["detail"]["kod"] == "webbplats_saknas"
            r = await c.post("/api/kb/skanna", json={}, headers=nyckel)
            assert r.status_code == 422 and r.json()["detail"]["kod"] == "webbplats_saknas"


@pytest.mark.anyio
async def test_takten_for_enskilda_sidor_ar_trettio_per_timme(sajt):
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, tenant_id = await _kund(c)
            await app.state.storage.record_rate_events(
                scope_kind="tenant", scope_id=tenant_id, kind=kb_api.SIDA, count=kb_api.SIDOR_PER_TIMME - 1
            )
            tva = {"webbplats": SAJT, "adresser": [_u("/priser"), _u("/om-oss")]}
            r = await c.post("/api/kb/skanna", json=tva, headers=nyckel)
            assert r.status_code == 429, "två sidor ryms inte när en är kvar"
            assert r.json()["detail"]["kod"] == "for_manga_sidor"
            en = await c.post("/api/kb/skanna", json={"webbplats": SAJT, "adresser": [_u("/priser")]}, headers=nyckel)
            assert en.status_code == 202 and en.json()["job_id"], en.text
            await _ledigt()  # en hämtning i taget, också utan spara
            igen = await c.post("/api/kb/skanna", json={"webbplats": SAJT, "adresser": [_u("/om-oss")]}, headers=nyckel)
            assert igen.status_code == 429
            # Hela hämtningar har sitt eget tak och stoppas inte av sidtaket.
            hel = await c.post("/api/kb/skanna", json={"webbplats": SAJT}, headers=nyckel)
            assert hel.status_code == 202 and hel.json()["job_id"], hel.text
            await _ledigt()


@pytest.mark.anyio
async def test_javascript_reservens_dygnstak_raknas_per_kund(sajt, monkeypatch):
    """Dygnstaket är slut: läsaren är öppen men får noll sidor, och läget säger tak."""
    mall = '<html><body><div id="root"></div><script src="/app.js"></script></body></html>'

    class TomPrissida(Sajt):
        def hamta(self, url: str) -> ks.Svar:
            svar = super().hamta(url)
            if url == _u("/priser"):
                svar.text = mall
            return svar

    anrop: list[str] = []

    class Lasare:
        def stangt(self):
            return None

        async def las(self, url):
            anrop.append(url)
            return "# Priser\n\nMobil växel kostar 149 kr per användare och månad, och startavgiften är 495 kr.", None

    monkeypatch.setattr(ks, "PublikHamtare", TomPrissida)
    monkeypatch.setattr(ks, "SidhamtningJs", Lasare)
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, tenant_id = await _kund(c)
            forsta = await _skanna(c, nyckel, profiler=["salj"])
            js = forsta["skanning"]["utfall"]["js"]
            assert anrop == [_u("/priser")] and js["lage"] == "oppet" and js["hamtade"] == [_u("/priser")]
            assert {"url": _u("/priser"), "via": "js", "lasbar": True} in forsta["skanning"]["utfall"]["sidor"]["lasta"]
            # Resten av dygnets tak används upp på annat håll.
            await app.state.storage.record_rate_events(
                scope_kind="tenant", scope_id=tenant_id, kind=kb_api.KB_JS, count=ks.KB_JS_PER_DYGN - 1
            )
            andra = await _skanna(c, nyckel, profiler=["salj"])
            js = andra["skanning"]["utfall"]["js"]
            assert len(anrop) == 1, "inget anrop gick ut"
            assert js["lage"] == "tak" and js["ej_hamtade"] == [_u("/priser")] and js["anrop"] == 0


# --- Luckorna, Skriv själv och isoleringen ----------------------------------------


@pytest.mark.anyio
async def test_luckorna_per_produkt_och_skriv_sjalv_fyller_en_lucka(sajt):
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, _ = await _kund(c, produkter=["Mobil växel", "Bredband"])
            tom = (await c.get("/api/kb/salj/luckor", headers=nyckel)).json()
            assert [s["slag"] for s in tom["slag"]] == list(SALJSLAG)
            assert tom["foretaget"]["saknas"] == list(SALJSLAG)
            assert [(p["produkt"], p["kand"], p["saknas"]) for p in tom["produkter"]] == [
                ("Mobil växel", True, list(SALJSLAG)), ("Bredband", True, list(SALJSLAG)),
            ]

            await _skanna(c, nyckel, startad_av="onboarding", profiler=["salj"])
            luckor = (await c.get("/api/kb/salj/luckor", headers=nyckel)).json()
            assert luckor["foretaget"]["saknas"] == ["pris"]
            per_produkt = {p["produkt"]: p for p in luckor["produkter"]}
            assert per_produkt["Mobil växel"]["saknas"] == ["problem", "skillnad"]
            assert per_produkt["Mobil växel"]["finns"] == {"erbjudande": 1, "malgrupp": 1, "bevis": 1, "pris": 1}
            assert per_produkt["Bredband"]["saknas"] == list(SALJSLAG)
            # Tjänster på webbplatsen som inte finns bland kundens produkter.
            assert per_produkt["Fast telefoni"]["kand"] is False and per_produkt["Fast telefoni"]["finns"] == {"erbjudande": 1}
            assert [p["produkt"] for p in luckor["produkter"]] == ["Mobil växel", "Bredband", "Fast telefoni", "Upphandling"]

            # Skriv själv: kundens egen artikel med slag och produkt fyller luckan.
            egen = await c.post(
                "/api/kb",
                json={"articles": [{"title": "Varför mobil växel", "content": "Kunden slipper missade samtal.",
                                    "category": "salj", "slag": "problem", "produkt": "Mobil växel"}]},
                headers=nyckel,
            )
            assert egen.status_code == 201, egen.text
            efter = (await c.get("/api/kb/salj/luckor", headers=nyckel)).json()
            assert {p["produkt"]: p for p in efter["produkter"]}["Mobil växel"]["saknas"] == ["skillnad"]
            skriven = next(a for a in await _salj(c, nyckel) if a["title"] == "Varför mobil växel")
            assert skriven["slag"] == "problem" and skriven["ursprung"] is None

            # Ett slag kräver kategorin salj, och ett okänt slag nekas.
            fel = await c.post(
                "/api/kb",
                json={"articles": [{"title": "Fel kategori", "content": "Text som är lång nog.", "category": "ovrigt",
                                    "slag": "pris"}]},
                headers=nyckel,
            )
            assert fel.status_code == 422
            okant = await c.post(
                "/api/kb",
                json={"articles": [{"title": "Okänt slag", "content": "Text som är lång nog.", "category": "salj",
                                    "slag": "rykte"}]},
                headers=nyckel,
            )
            assert okant.status_code == 422


@pytest.mark.anyio
async def test_tva_kunder_ser_aldrig_varandras_fakta_forslag_kallor_eller_luckor(sajt):
    async with app.router.lifespan_context(app):
        async with _client() as c:
            a, _ = await _kund(c)
            b, b_id = await _kund(c, produkter=None)
            await _skanna(c, a, startad_av="onboarding", profiler=["salj"])
            # A har artiklar; B har ingenting, och ser ingenting av A:s.
            assert len(await _salj(c, a)) == 11 and await _salj(c, b) == []
            assert (await c.get("/api/kb/forslag", headers=b)).json() == {"skanning": None, "forslag": []}
            assert (await c.get("/api/kb/kallor", headers=b)).json()["kallor"] == []
            luckor_b = (await c.get("/api/kb/salj/luckor", headers=b)).json()
            assert luckor_b["produkter"] == [] and luckor_b["foretaget"]["finns"] == {}

            # B gör en egen hämtning och får förslag. A:s artiklar är orörda och B:s förslag syns inte hos A.
            svar_b = await _skanna(c, b, profiler=["salj"])
            assert len(svar_b["forslag"]) == 11 and (await c.get("/api/kb/forslag", headers=a)).json()["forslag"] == []
            # B kan inte lägga till eller avvisa A:s... och inte ersätta A:s artikel med ett eget förslag.
            a_artikel = (await _salj(c, a))[0]
            storage = app.state.storage
            await storage.add_kb_forslag(b_id, svar_b["skanning"]["id"], [{
                "title": "Kapning", "content": "- B:s text över A:s artikel.", "category": "salj", "slag": "bevis",
                "produkt": None, "belagg": [], "ersatter_artikel_id": a_artikel["id"],
            }])
            kapning = next(f for f in (await c.get("/api/kb/forslag", headers=b)).json()["forslag"] if f["title"] == "Kapning")
            assert kapning["ersatter"] is None, "A:s artikel visas aldrig för B"
            await c.post("/api/kb/forslag/beslut", json={"ids": [kapning["id"]], "beslut": "lagg_till"}, headers=b)
            assert next(x for x in await _salj(c, a) if x["id"] == a_artikel["id"])["content"] == a_artikel["content"]
            assert len(await _salj(c, a)) == 11


@pytest.mark.anyio
async def test_under_ett_kundbesok_laggs_inget_till_direkt(sajt):
    """Kundproxyn lägger `is_test: true` i kroppen när plattformsadmin tittar
    som kund. Hämtningen körs, men också onboardingens första hämtning ger då
    bara förslag: inget skrivs i kundens kunskapsbas utan kundens godkännande."""
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, _ = await _kund(c)
            svar = await _skanna(c, nyckel, startad_av="onboarding", profiler=["salj"], is_test=True)
            assert await _salj(c, nyckel) == []
            assert len(svar["forslag"]) == 11 and svar["skanning"]["utfall"]["salj"]["tillagda"] == 0
