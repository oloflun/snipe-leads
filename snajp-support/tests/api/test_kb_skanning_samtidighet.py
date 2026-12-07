"""En hämtning i taget, tak som håller och hämtningar som alltid får ett slut
(P7, rättning 2.1, 2.2 och 2.7 efter granskningen 2026-12-05).

Före rättningen var "en i taget" en läsning följd av en skrivning, utan lås och
utan unikt index: två samtidiga starter gav två hämtningar och dubbla artiklar.
JavaScript-reservens dygnstak lästes när hämtningen startade och bokfördes när
den var klar, så samtidiga hämtningar läste samma saldo. Och en hämtning som
dog med processen stod som pågående och spärrade nya i en halvtimme.

Inget nät och ingen modell: hämtaren läser den sparade sajten i
tests/fixtures/kb_saljsajt, och modellen och JavaScript-läsaren är stubbar.
Databasens del (det unika indexet, migration 192) prövas i
tests/db/test_kb_samtidighet_db.py.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from app import kb_skanning as ks
from app.api import kb as kb_api
from app.main import app
from app.storage.memory import MemoryStorage
from tests.api.test_kb_saljfakta_api import Sajt, _client, _kund, _salj, _skanna, sajt  # noqa: F401 — fixturen används av pytest
from tests.test_kb_saljfakta_sajt import SAJT, _u

T = "11111111-1111-4111-8111-111111111111"
ANNAN = "22222222-2222-4222-8222-222222222222"
MALL = '<html><body><div id="root"></div><script src="/app.js"></script></body></html>'
JS_TEXT = "# Priser\n\nMobil växel kostar 149 kr per användare och månad, och startavgiften är 495 kr per företag."


@pytest.fixture
def anyio_backend():
    return "asyncio"


class Tom(Sajt):
    """Prissidan bygger sitt innehåll i webbläsaren: en tom mall utan JavaScript."""

    def hamta(self, url: str) -> ks.Svar:
        svar = super().hamta(url)
        if url.endswith("/priser"):
            svar.text = MALL
        return svar


class Lasare:
    """Stubben för den betalda läsaren. Räknar anropen."""

    anrop: list[str] = []
    text: str | None = JS_TEXT
    vid_anrop = None

    def stangt(self):
        return None

    async def las(self, url):
        type(self).anrop.append(url)
        if type(self).vid_anrop is not None:
            await type(self).vid_anrop()
        return type(self).text, None


@pytest.fixture
def js(sajt, monkeypatch):  # noqa: F811
    Lasare.anrop = []
    Lasare.text = JS_TEXT
    Lasare.vid_anrop = None
    monkeypatch.setattr(ks, "PublikHamtare", Tom)
    monkeypatch.setattr(ks, "SidhamtningJs", Lasare)
    return Lasare


async def _klart() -> None:
    for _ in range(800):
        if not kb_api._pagaende:
            return
        await asyncio.sleep(0.01)
    raise AssertionError("hämtningen blev aldrig klar")


async def _js_bokfort(storage, tenant_id: str) -> int:
    return await storage.count_rate_events(
        scope_kind="tenant", scope_id=tenant_id, kind=kb_api.KB_JS, since=datetime.now(timezone.utc) - timedelta(hours=24)
    )


def _artikel(**kw) -> dict:
    rad = {
        "title": "Mobil växel: Vad ni säljer", "content": "- Mobil växel för företag.", "category": "salj",
        "source_url": _u("/tjanster"), "slag": "erbjudande", "produkt": "Mobil växel", "ursprung": "webbplats",
        "belagg": [{"text": "Mobil växel för företag.", "citat": "Vi levererar mobil växel till företag."}],
    }
    rad.update(kw)
    return rad


# --- 2.1: en hämtning i taget, och aldrig samma artikel två gånger -------------


@pytest.mark.anyio
async def test_lagret_har_hogst_en_pagaende_hamtning_per_kund():
    s = MemoryStorage()
    forsta = await s.skapa_kb_skanning(T, webbplats=SAJT, startad_av="kund")
    assert forsta["status"] == "pagar"
    # Samma gräns som databasens unika index (migration 192).
    assert await s.skapa_kb_skanning(T, webbplats=SAJT, startad_av="onboarding") is None
    # En annan kund, och en rad som sparas som misslyckad, berörs inte.
    assert (await s.skapa_kb_skanning(ANNAN, webbplats=SAJT, startad_av="kund"))["status"] == "pagar"
    nekad = await s.skapa_kb_skanning(T, webbplats="x", startad_av="kund", status="fel", fel="Nej.", fel_kod="adress_olaslig")
    assert nekad["status"] == "fel" and nekad["fel_kod"] == "adress_olaslig"
    await s.avsluta_kb_skanning(T, forsta["id"], status="fel", fel="Avbröts.", fel_kod="avbruten")
    assert (await s.senaste_kb_skanning(T))["status"] == "fel"
    rad = next(r for r in await s.list_kb_skanningar(T) if r["id"] == forsta["id"])
    assert rad["fel_kod"] == "avbruten"
    assert (await s.skapa_kb_skanning(T, webbplats=SAJT, startad_av="kund"))["status"] == "pagar"


@pytest.mark.anyio
async def test_lagret_lagger_inte_till_samma_artikel_ur_webbplatsen_tva_ganger():
    s = MemoryStorage()
    assert (await s.add_kb_article(T, **_artikel()))["slag"] == "erbjudande"
    # Samma produkt och slag: ingen ny artikel, vad rubriken än är.
    assert await s.add_kb_article(T, **_artikel(title="Mobil växel: Erbjudande")) is None
    assert await s.add_kb_article(T, **_artikel(produkt="  mobil VÄXEL ")) is None
    assert len(await s.list_kb(T)) == 1
    # Ett annat slag, en annan produkt, hela företaget och en annan kund går in.
    assert await s.add_kb_article(T, **_artikel(slag="pris", title="Mobil växel: Pris"))
    assert await s.add_kb_article(T, **_artikel(produkt="Fast telefoni", title="Fast telefoni: Vad ni säljer"))
    assert await s.add_kb_article(T, **_artikel(produkt=None, title="Nordväxel: Vad ni säljer"))
    assert await s.add_kb_article(T, **_artikel(produkt="", title="Nordväxel: Erbjudande")) is None
    assert await s.add_kb_article(ANNAN, **_artikel())
    # Kundens egna artiklar och godkända förslag har ingen sådan gräns.
    assert await s.add_kb_article(T, **_artikel(ursprung=None, title="Egen"))
    assert await s.add_kb_article(T, **_artikel(ursprung="forslag", title="Godkänd"))


@pytest.mark.anyio
async def test_tva_samtidiga_starter_ger_en_hamtning_och_inga_dubbla_artiklar(sajt, monkeypatch):  # noqa: F811
    """Granskarens prov (test_g2b_kapplopning.py): läsningarna får en väntan,
    som en riktig databasfråga har."""
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        riktig_senaste, riktig_lista = storage.senaste_kb_skanning, storage.list_kb

        async def senaste(tenant_id):
            rad = await riktig_senaste(tenant_id)
            await asyncio.sleep(0.2)
            return rad

        async def lista(tenant_id):
            rader = await riktig_lista(tenant_id)
            await asyncio.sleep(0.03)
            return rader

        monkeypatch.setattr(storage, "senaste_kb_skanning", senaste)
        monkeypatch.setattr(storage, "list_kb", lista)
        async with _client() as c:
            nyckel, tenant_id = await _kund(c)
            kropp = {"webbplats": SAJT, "spara": True, "startad_av": "onboarding", "profiler": ["salj"]}
            a, b = await asyncio.gather(
                c.post("/api/kb/skanna", json=kropp, headers=nyckel), c.post("/api/kb/skanna", json=kropp, headers=nyckel)
            )
            assert a.status_code == b.status_code == 202
            startade = [r.json() for r in (a, b) if r.json()["job_id"]]
            vantar = [r.json() for r in (a, b) if not r.json()["job_id"]]
            assert len(startade) == 1 and len(vantar) == 1, (a.json(), b.json())
            assert vantar[0]["status"] == "pagar"
            await _klart()
            rader = await storage.list_kb_skanningar(tenant_id, limit=10)
            assert [r["status"] for r in rader] == ["klar"]
            titlar = [x["title"] for x in await riktig_lista(tenant_id) if x["category"] == "salj"]
            assert len(titlar) == 11 and len(set(titlar)) == 11


@pytest.mark.anyio
async def test_krocken_i_lagret_svaras_som_en_pagaende_hamtning(sajt, monkeypatch):  # noqa: F811
    """Två processer läser båda "ingen pågår" och skriver sedan: den andra
    skrivningen nekas av lagret, och svaret är detsamma som när läsningen såg
    den pågående hämtningen."""
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, tenant_id = await _kund(c)
            storage = app.state.storage
            annan = await storage.skapa_kb_skanning(tenant_id, webbplats=SAJT, startad_av="kund", profiler=["salj"])

            async def ingen(storage, tenant_id):
                return None

            monkeypatch.setattr(kb_api, "_pagaende_skanning", ingen)
            r = await c.post("/api/kb/skanna", json={"webbplats": SAJT, "spara": True, "profiler": ["salj"]}, headers=nyckel)
            assert r.status_code == 202, r.text
            assert r.json()["job_id"] is None and r.json()["status"] == "pagar"
            assert r.json()["skanning"]["id"] == annan["id"]
            await _klart()
            assert len(await storage.list_kb_skanningar(tenant_id)) == 1
            assert await _salj(c, nyckel) == []
            # Försöket som inte startade förbrukar ingenting av timtaket.
            assert await storage.count_rate_events(
                scope_kind="tenant", scope_id=tenant_id, kind=kb_api.SKANNING, since=datetime.now(timezone.utc) - timedelta(hours=1)
            ) == 0


@pytest.mark.anyio
async def test_tillagget_tal_en_lasning_som_hunnit_bli_inaktuell(sajt):  # noqa: F811
    """Tillägget läser kundens artiklar och lägger sedan till. Har en annan
    hämtning hunnit lägga till samma produkt och slag däremellan nekar lagret,
    och artikeln räknas som att den redan fanns."""
    async with app.router.lifespan_context(app):
        async with _client() as c:
            _, tenant_id = await _kund(c)
            storage = app.state.storage
            await storage.add_kb_article(tenant_id, **_artikel(title="Mobil växel: Erbjudande"))
            riktig = storage.list_kb

            async def inaktuell(tid):
                return [] if tid == tenant_id else await riktig(tid)

            storage.list_kb = inaktuell
            try:
                skanning = await storage.skapa_kb_skanning(tenant_id, webbplats=SAJT, startad_av="onboarding")
                utfall = await kb_api._spara_saljfakta(
                    storage, tenant_id, skanning["id"],
                    {"artiklar": [{k: v for k, v in _artikel().items() if k != "ursprung"}]}, direkt=True,
                )
            finally:
                storage.list_kb = riktig
            assert utfall["tillagda"] == 0 and utfall["redan_fanns"] == 1
            assert len([a for a in await storage.list_kb(tenant_id) if a["category"] == "salj"]) == 1


@pytest.mark.anyio
async def test_en_i_taget_galler_ocksa_utan_spara(sajt, monkeypatch):  # noqa: F811
    slapp = asyncio.Event()

    def modell():
        async def anropa(system: str, meddelande: str) -> str:
            await slapp.wait()
            return '{"fakta": []}'

        return anropa

    monkeypatch.setattr(ks, "bygg_anropare", modell)
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, tenant_id = await _kund(c)
            kropp = {"webbplats": SAJT, "profiler": ["salj"]}
            forsta = await c.post("/api/kb/skanna", json=kropp, headers=nyckel)
            assert forsta.status_code == 202 and forsta.json()["job_id"]
            andra = await c.post("/api/kb/skanna", json=kropp, headers=nyckel)
            assert andra.status_code == 202, andra.text
            assert andra.json()["job_id"] is None and andra.json()["status"] == "pagar"
            # En annan kund hindras inte.
            annan, _ = await _kund(c)
            assert (await c.post("/api/kb/skanna", json=kropp, headers=annan)).json()["job_id"]
            slapp.set()
            await _klart()
            # När den första är klar går en ny att starta.
            tredje = await c.post("/api/kb/skanna", json=kropp, headers=nyckel)
            assert tredje.json()["job_id"]
            await _klart()
            assert await app.state.storage.list_kb_skanningar(tenant_id) == []


# --- 2.2: JavaScript-reservens dygnstak ----------------------------------------


@pytest.mark.anyio
async def test_reserven_reserveras_innan_nagot_anrop_gar_ut(js):
    """En sida kvar i dag och två hämtningar som frågar samtidigt: en får
    sidan, den andra ingenting. Före rättningen läste båda samma saldo."""
    async with app.router.lifespan_context(app):
        async with _client() as c:
            _, tenant_id = await _kund(c)
            storage = app.state.storage
            await storage.record_rate_events(scope_kind="tenant", scope_id=tenant_id, kind=kb_api.KB_JS, count=ks.KB_JS_PER_DYGN - 1)
            a, b = await asyncio.gather(kb_api._reservera_js(storage, tenant_id), kb_api._reservera_js(storage, tenant_id))
            assert sorted([a, b]) == [(0, "tak"), (1, None)]
            assert await _js_bokfort(storage, tenant_id) == ks.KB_JS_PER_DYGN


@pytest.mark.anyio
async def test_det_som_inte_anvandes_lamnas_tillbaka(js):
    under: list[int] = []
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, tenant_id = await _kund(c)
            storage = app.state.storage

            async def las_av():
                under.append(await _js_bokfort(storage, tenant_id))

            js.vid_anrop = las_av
            svar = await _skanna(c, nyckel, profiler=["salj"])
            await _klart()
            utfall = svar["skanning"]["utfall"]["js"]
            assert js.anrop == [_u("/priser")] and utfall["anrop"] == 1 and utfall["lage"] == "oppet"
            # Hela hämtningens andel stod reserverad medan anropet gick ut ...
            assert under == [ks.KB_JS_PER_SKANNING]
            # ... och efteråt står bara det anrop som faktiskt gick.
            assert await _js_bokfort(storage, tenant_id) == 1


@pytest.mark.anyio
async def test_dygnstaket_halls_over_flera_hamtningar(js):
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, tenant_id = await _kund(c)
            storage = app.state.storage
            await storage.record_rate_events(scope_kind="tenant", scope_id=tenant_id, kind=kb_api.KB_JS, count=ks.KB_JS_PER_DYGN - 1)
            lagen = []
            for _ in range(3):
                r = await c.post("/api/kb/skanna", json={"webbplats": SAJT, "profiler": ["salj"], "adresser": [_u("/priser")]}, headers=nyckel)
                assert r.status_code == 202 and r.json()["job_id"], r.text
                await _klart()
                jobb = (await c.get(f"/api/jobs/{r.json()['job_id']}", headers=nyckel)).json()
                lagen.append(jobb["result"]["js"]["lage"])
            assert len(js.anrop) == 1 and lagen == ["oppet", "tak", "tak"]
            assert await _js_bokfort(storage, tenant_id) == ks.KB_JS_PER_DYGN


@pytest.mark.anyio
@pytest.mark.parametrize("trasig", ["reservera_rate_events", "count_rate_events"])
async def test_gar_bokforingen_inte_att_fora_gar_inget_anrop_ut_och_laget_sager_det(js, monkeypatch, trasig):
    """Före rättningen: en räknare som inte gick att skriva gav reserv utan
    tak, och en som inte gick att läsa visades som att taket var nått."""
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, tenant_id = await _kund(c)
            storage = app.state.storage
            riktig = getattr(storage, trasig)

            async def faller(**kw):
                if kw.get("kind") == kb_api.KB_JS:
                    raise RuntimeError("databasen svarar inte")
                return await riktig(**kw)

            monkeypatch.setattr(storage, trasig, faller)
            if trasig == "count_rate_events":
                # Minneslagrets reservation räknar utan count_rate_events: låt den göra det.
                async def reservera(**kw):
                    await storage.count_rate_events(scope_kind=kw["scope_kind"], scope_id=kw["scope_id"], kind=kw["kind"], since=kw["since"])
                    return kw["count"]

                monkeypatch.setattr(storage, "reservera_rate_events", reservera)
            svar = await _skanna(c, nyckel, profiler=["salj"])
            await _klart()
            utfall = svar["skanning"]["utfall"]["js"]
            assert js.anrop == [] and utfall["anrop"] == 0
            assert utfall["lage"] == "raknare_fel" and utfall["ej_hamtade"] == [_u("/priser")]


@pytest.mark.anyio
async def test_sidtaket_raknas_i_samma_sats_som_skrivningen(sajt):  # noqa: F811
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, tenant_id = await _kund(c)
            storage = app.state.storage
            await _skanna(c, nyckel, profiler=["salj"])
            await _klart()

            async def sidor() -> int:
                return await storage.count_rate_events(
                    scope_kind="tenant", scope_id=tenant_id, kind=kb_api.SIDA, since=datetime.now(timezone.utc) - timedelta(hours=1)
                )

            await storage.record_rate_events(scope_kind="tenant", scope_id=tenant_id, kind=kb_api.SIDA, count=kb_api.SIDOR_PER_TIMME - 2)
            tre = await c.post(
                "/api/kb/skanna", json={"spara": True, "adresser": [_u("/priser"), _u("/om-oss"), _u("/tjanster")]}, headers=nyckel
            )
            assert tre.status_code == 429, tre.text
            assert tre.json()["detail"]["kod"] == "for_manga_sidor" and tre.json()["detail"]["tak"] == kb_api.SIDOR_PER_TIMME
            assert await sidor() == kb_api.SIDOR_PER_TIMME - 2, "ett nekat försök bokförs inte"
            # Det är storage.reservera_rate_events som avgör: läsning och skrivning i en sats.
            anrop: list[dict] = []
            riktig = storage.reservera_rate_events

            async def reservera(**kw):
                anrop.append(kw)
                return await riktig(**kw)

            storage.reservera_rate_events = reservera
            try:
                tva = await c.post("/api/kb/skanna", json={"spara": True, "adresser": [_u("/priser"), _u("/om-oss")]}, headers=nyckel)
            finally:
                storage.reservera_rate_events = riktig
            assert tva.status_code == 202 and tva.json()["job_id"], tva.text
            await _klart()
            assert await sidor() == kb_api.SIDOR_PER_TIMME
            sidanrop = [a for a in anrop if a["kind"] == kb_api.SIDA]
            assert len(sidanrop) == 1 and sidanrop[0]["count"] == 2 and sidanrop[0]["hela"] is True
            assert sidanrop[0]["cap"] == kb_api.SIDOR_PER_TIMME


@pytest.mark.anyio
async def test_hogst_fem_hela_hamtningar_i_timmen(sajt):  # noqa: F811
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, _ = await _kund(c)
            for _ in range(kb_api.SKANNINGAR_PER_TIMME):
                await _skanna(c, nyckel, profiler=["salj"])
                await _klart()
            r = await c.post("/api/kb/skanna", json={"webbplats": SAJT, "spara": True, "profiler": ["salj"]}, headers=nyckel)
            assert r.status_code == 429, r.text
            assert r.json()["detail"]["kod"] == "for_manga_hamtningar"
            assert r.json()["detail"]["tak"] == kb_api.SKANNINGAR_PER_TIMME
            assert r.json()["detail"]["message"] == "För många skanningar den senaste timmen. Försök igen senare."
            # Enskilda sidor har ett eget tak och stoppas inte av det.
            sida = await c.post("/api/kb/skanna", json={"spara": True, "adresser": [_u("/priser")]}, headers=nyckel)
            assert sida.status_code == 202 and sida.json()["job_id"], sida.text
            await _klart()


# --- 2.7: en hämtning får alltid ett slut ---------------------------------------


@pytest.mark.anyio
async def test_pagaende_rader_avslutas_med_skal_vid_uppstart():
    s = MemoryStorage()
    await s.create_tenant(slug="kund-p7uppstart1", name="A")
    kunder = [t["id"] for t in await s.list_tenants()]
    assert kunder
    dod = await s.skapa_kb_skanning(kunder[0], webbplats=SAJT, startad_av="onboarding", profiler=["salj"])
    klar = await s.skapa_kb_skanning(kunder[0], webbplats=SAJT, startad_av="kund", status="fel", fel="x")
    assert await kb_api.avbryt_vid_uppstart(s) == 1
    rader = {r["id"]: r for r in await s.list_kb_skanningar(kunder[0])}
    assert rader[dod["id"]]["status"] == "fel" and rader[dod["id"]]["fel_kod"] == "omstart"
    assert rader[dod["id"]]["fel"] and rader[dod["id"]]["klar_at"]
    assert rader[klar["id"]]["fel"] == "x"
    assert await kb_api.avbryt_vid_uppstart(s) == 0


@pytest.mark.anyio
async def test_tjansten_stadar_pagaende_hamtningar_nar_den_startar(monkeypatch):
    sedda: list[object] = []

    async def stada(storage):
        sedda.append(storage)
        return 0

    monkeypatch.setattr(kb_api, "avbryt_vid_uppstart", stada)
    async with app.router.lifespan_context(app):
        assert sedda == [app.state.storage]


@pytest.mark.anyio
async def test_jobbet_har_en_klocka_och_slutar_som_fel_med_kod(sajt, monkeypatch):  # noqa: F811
    def modell():
        async def anropa(system: str, meddelande: str) -> str:
            await asyncio.sleep(30)
            return '{"fakta": []}'

        return anropa

    monkeypatch.setattr(ks, "bygg_anropare", modell)
    monkeypatch.setattr(kb_api, "JOBB_MAX_SEKUNDER", 0.2)
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, _ = await _kund(c)
            r = await c.post("/api/kb/skanna", json={"webbplats": SAJT, "spara": True, "profiler": ["salj"]}, headers=nyckel)
            assert r.status_code == 202 and r.json()["job_id"]
            await _klart()
            skanning = (await c.get("/api/kb/forslag", headers=nyckel)).json()["skanning"]
            assert skanning["status"] == "fel" and skanning["fel_kod"] == "tiden_ute" and skanning["fel"]
            jobb = (await c.get(f"/api/jobs/{r.json()['job_id']}", headers=nyckel)).json()
            assert jobb["status"] == "failed"
            # Kunden kan försöka igen direkt.
            monkeypatch.setattr(kb_api, "JOBB_MAX_SEKUNDER", 600.0)
            monkeypatch.setattr(ks, "bygg_anropare", lambda: (lambda system, meddelande: _tomt()))
            igen = await c.post("/api/kb/skanna", json={"webbplats": SAJT, "spara": True, "profiler": ["salj"]}, headers=nyckel)
            assert igen.status_code == 202 and igen.json()["job_id"], igen.text
            await _klart()


async def _tomt() -> str:
    return '{"fakta": []}'


@pytest.mark.anyio
async def test_en_dod_rad_sparrar_inte_langre_an_jobbets_klocka(sajt):  # noqa: F811
    """Före rättningen: 30 minuter. En rad som är äldre än jobbets klocka plus
    marginal kan ingen process hålla i längre."""
    assert kb_api.SKANNING_HANGER_MINUTER * 60 > kb_api.JOBB_MAX_SEKUNDER
    assert kb_api.SKANNING_HANGER_MINUTER <= 15
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, tenant_id = await _kund(c)
            storage = app.state.storage
            dod = await storage.skapa_kb_skanning(tenant_id, webbplats=SAJT, startad_av="onboarding", profiler=["salj"])
            rad = next(r for r in storage.kb_skanningar[tenant_id] if r["id"] == dod["id"])
            rad["startad_at"] = (datetime.now(timezone.utc) - timedelta(minutes=kb_api.SKANNING_HANGER_MINUTER + 1)).isoformat()
            r = await c.post("/api/kb/skanna", json={"webbplats": SAJT, "spara": True, "profiler": ["salj"]}, headers=nyckel)
            assert r.status_code == 202 and r.json()["job_id"], r.text
            await _klart()
            rader = {x["id"]: x for x in await storage.list_kb_skanningar(tenant_id)}
            assert rader[dod["id"]]["status"] == "fel" and rader[dod["id"]]["fel_kod"] == "avbruten"
