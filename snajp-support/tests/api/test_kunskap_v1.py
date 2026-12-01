"""Kunskaps-API:t, version 1 (app/api/kunskap_v1.py, /api/knowledge/v1).

API:t är en yta ovanpå den befintliga kunskapsbasen. Testerna låser det som
ytan själv lovar: nyckeln avgör kunden, inläsningen ger utkast och aldrig
artiklar, en annan kunds id svarar 404, och felen har CRM-API:ts form.
Inga nätanrop och ingen modell.
"""

from __future__ import annotations

import asyncio

import pytest
from httpx import ASGITransport, AsyncClient

from app import kb_skanning as ks
from app.api import kunskap_v1
from app.config import get_settings
from app.main import app

pytestmark = pytest.mark.anyio

settings = get_settings()
DEMO = {"X-API-Key": settings.snajp_demo_api_key}
MASTER = {"X-API-Key": settings.snajp_master_api_key}
BAS = "/api/knowledge/v1"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def _rent_tak():
    kunskap_v1.nollstall_tak()
    yield
    kunskap_v1.nollstall_tak()


def _client():
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _granne(c: AsyncClient) -> dict:
    svar = await c.post("/api/keys", headers=MASTER, json={"tenant_name": "Granne Bygghandel AB"})
    assert svar.status_code in (200, 201), svar.text
    return {"X-API-Key": svar.json()["api_key"]}


def _falsk_skanning(artiklar: list[dict]):
    async def skanna(webbplats, bolagsnamn, anropa, **_):
        return {
            "webbplats": webbplats, "robots": "hittad", "sidor": 6, "lasbara_sidor": 5, "blockerade": 1,
            "sitemap_adresser": 14, "artiklar": artiklar, "saknas": ["öppettider"], "anrop": 1, "fel": [],
        }

    return skanna


def _utkast(titel: str, text: str = "Fyra timmar hos er, med fyra stationer.") -> dict:
    return {"title": titel, "content": text, "category": "ovrigt",
            "source_url": "https://exempelkund.se/sakerhetsdag", "confidence": 0.9, "varningar": []}


async def _vanta_pa_jobb(c: AsyncClient, job_id: str, huvud: dict = DEMO) -> dict:
    for _ in range(100):
        jobb = (await c.get(f"{BAS}/jobs/{job_id}", headers=huvud)).json()
        if jobb["status"] in ("completed", "failed"):
            return jobb
        await asyncio.sleep(0.02)
    raise AssertionError(f"jobbet blev aldrig klart: {jobb}")


# -- Åtkomst -----------------------------------------------------------------


async def test_utan_nyckel_nas_ingenting():
    async with app.router.lifespan_context(app):
        async with _client() as c:
            for metod, vag in (("GET", "/status"), ("GET", "/articles"), ("POST", "/ingest"), ("GET", "/openapi.json")):
                svar = await c.request(metod, BAS + vag, json={"url": "exempelkund.se"})
                assert svar.status_code == 401, (metod, vag, svar.status_code)


async def test_masternyckeln_nar_inte_kunddata():
    async with app.router.lifespan_context(app):
        async with _client() as c:
            assert (await c.get(f"{BAS}/articles", headers=MASTER)).status_code == 403


async def test_en_annan_kunds_artikel_gar_varken_att_se_eller_ta_bort():
    """Nyckeln avgör kunden. Ett id som tillhör någon annan svarar som ett som
    inte finns, och artikeln står kvar hos sin ägare."""
    async with app.router.lifespan_context(app):
        async with _client() as c:
            granne = await _granne(c)
            skapad = await c.post(
                f"{BAS}/articles", headers=DEMO,
                json={"articles": [{"title": "Hemlig prislista", "content": "Säkerhetsdag kostar 9 900 kronor."}]},
            )
            assert skapad.status_code == 201, skapad.text
            artikel_id = skapad.json()["created"][0]["id"]

            hos_grannen = (await c.get(f"{BAS}/articles", headers=granne)).json()["articles"]
            assert artikel_id not in [a["id"] for a in hos_grannen]
            assert "Hemlig prislista" not in [a["title"] for a in hos_grannen]

            forsok = await c.delete(f"{BAS}/articles/{artikel_id}", headers=granne)
            assert forsok.status_code == 404
            assert forsok.json()["detail"]["code"] == "article_not_found"

            kvar = (await c.get(f"{BAS}/articles", headers=DEMO)).json()["articles"]
            assert artikel_id in [a["id"] for a in kvar]


async def test_en_annan_kunds_jobb_svarar_som_ett_som_inte_finns(monkeypatch):
    monkeypatch.setattr(ks, "ar_publik_vard", lambda url: True)
    monkeypatch.setattr(ks, "skanna", _falsk_skanning([_utkast("Säkerhetsdag")]))
    monkeypatch.setattr(ks, "bygg_anropare", lambda: None)
    async with app.router.lifespan_context(app):
        async with _client() as c:
            granne = await _granne(c)
            start = await c.post(f"{BAS}/ingest", headers=DEMO, json={"url": "exempelkund.se"})
            job_id = start.json()["job_id"]
            annan = await c.get(f"{BAS}/jobs/{job_id}", headers=granne)
            assert annan.status_code == 404
            assert annan.json()["detail"]["code"] == "job_not_found"
            await _vanta_pa_jobb(c, job_id)


# -- Inläsningen -------------------------------------------------------------


async def test_inlasningen_ger_utkast_och_aldrig_artiklar(monkeypatch):
    """INV-LEARN-001 genom den nya ytan: det inläsningen hittar väntar på en
    människa, och når agenten först efter ett beslut."""
    monkeypatch.setattr(ks, "ar_publik_vard", lambda url: True)
    monkeypatch.setattr(ks, "skanna", _falsk_skanning([_utkast("Säkerhetsdag"), _utkast("Intyg efter kursen")]))
    monkeypatch.setattr(ks, "bygg_anropare", lambda: None)

    async with app.router.lifespan_context(app):
        async with _client() as c:
            fore = len((await c.get(f"{BAS}/articles", headers=DEMO)).json()["articles"])

            start = await c.post(f"{BAS}/ingest", headers=DEMO, json={"url": "exempelkund.se"})
            assert start.status_code == 202, start.text
            assert start.json()["status"] == "queued" and start.json()["url"] == "https://exempelkund.se"
            assert start.json()["already_running"] is False

            jobb = await _vanta_pa_jobb(c, start.json()["job_id"])
            assert jobb["status"] == "completed", jobb
            assert (jobb["pages_read"], jobb["pages_readable"], jobb["pages_blocked_by_robots"]) == (6, 5, 1)
            assert jobb["sitemap_urls"] == 14 and jobb["drafts"] == 2
            assert jobb["missing_topics"] == ["öppettider"]

            assert len((await c.get(f"{BAS}/articles", headers=DEMO)).json()["articles"]) == fore

            utkast = (await c.get(f"{BAS}/suggestions", headers=DEMO)).json()["suggestions"]
            titlar = {u["title"]: u for u in utkast}
            assert {"Säkerhetsdag", "Intyg efter kursen"} <= set(titlar)
            assert titlar["Säkerhetsdag"]["origin"] == "website"
            assert titlar["Säkerhetsdag"]["source_url"] == "https://exempelkund.se/sakerhetsdag"

            lage = (await c.get(f"{BAS}/status", headers=DEMO)).json()
            assert lage["suggestions_waiting"] >= 2
            assert lage["latest_ingest"]["status"] == "completed"
            assert lage["latest_ingest"]["suggestions_created"] == 2

            beslut = await c.post(
                f"{BAS}/suggestions/decision", headers=DEMO,
                json={"ids": [titlar["Säkerhetsdag"]["id"]], "decision": "add"},
            )
            assert beslut.status_code == 200, beslut.text
            assert beslut.json()["added"] == [titlar["Säkerhetsdag"]["id"]]

            avvisat = await c.post(
                f"{BAS}/suggestions/decision", headers=DEMO,
                json={"ids": [titlar["Intyg efter kursen"]["id"]], "decision": "reject"},
            )
            assert avvisat.json()["rejected"] == [titlar["Intyg efter kursen"]["id"]]

            efter = (await c.get(f"{BAS}/articles", headers=DEMO)).json()["articles"]
            assert "Säkerhetsdag" in [a["title"] for a in efter]
            assert "Intyg efter kursen" not in [a["title"] for a in efter]


async def test_samma_idempotensnyckel_startar_inte_en_inlasning_till(monkeypatch):
    startade: list[str] = []

    async def raknande(webbplats, bolagsnamn, anropa, **kw):
        startade.append(webbplats)
        return await _falsk_skanning([_utkast("Säkerhetsdag")])(webbplats, bolagsnamn, anropa, **kw)

    monkeypatch.setattr(ks, "ar_publik_vard", lambda url: True)
    monkeypatch.setattr(ks, "skanna", raknande)
    monkeypatch.setattr(ks, "bygg_anropare", lambda: None)

    async with app.router.lifespan_context(app):
        async with _client() as c:
            huvud = {**DEMO, "Idempotency-Key": "inlasning-2026-12-01"}
            forsta = await c.post(f"{BAS}/ingest", headers=huvud, json={"url": "exempelkund.se"})
            await _vanta_pa_jobb(c, forsta.json()["job_id"])
            andra = await c.post(f"{BAS}/ingest", headers=huvud, json={"url": "exempelkund.se"})

            assert andra.status_code == 202
            assert andra.json() == forsta.json()
            assert andra.headers.get("Idempotent-Replayed") == "true"
            assert len(startade) == 1

            annan_kropp = await c.post(f"{BAS}/ingest", headers=huvud, json={"url": "annan-exempelkund.se"})
            assert annan_kropp.status_code == 422
            assert annan_kropp.json()["detail"]["code"] == "idempotency_key_reused"


@pytest.mark.parametrize("adress", ["http://169.254.169.254", "https://www.allabolag.se/x", "http://localhost:8000"])
async def test_inlasningen_vagrar_det_som_inte_ar_kundens_egen_publika_sajt(adress):
    async with app.router.lifespan_context(app):
        async with _client() as c:
            svar = await c.post(f"{BAS}/ingest", headers=DEMO, json={"url": adress})
    assert svar.status_code == 422, svar.text
    detalj = svar.json()["detail"]
    assert detalj["code"] == "invalid_url" and detalj["message"] and detalj["meddelande"]


# -- Artiklarna --------------------------------------------------------------


async def test_artikel_skapas_listas_och_tas_bort():
    async with app.router.lifespan_context(app):
        async with _client() as c:
            skapad = await c.post(
                f"{BAS}/articles", headers=DEMO,
                json={"articles": [{
                    "title": "  Avbokning  ", "content": "Avboka senast sju dagar före kursen.",
                    "source_url": "https://exempelkund.se/villkor", "valid_until": "2030-01-01",
                }]},
            )
            assert skapad.status_code == 201, skapad.text
            artikel = skapad.json()["created"][0]
            assert artikel["title"] == "Avbokning" and artikel["category"] == "ovrigt"
            assert skapad.json()["with_embedding"] + skapad.json()["without_embedding"] == 1

            listad = next(a for a in (await c.get(f"{BAS}/articles", headers=DEMO)).json()["articles"]
                          if a["id"] == artikel["id"])
            assert listad["source_url"] == "https://exempelkund.se/villkor"
            assert listad["valid_until"].startswith("2030-01-01")

            assert (await c.delete(f"{BAS}/articles/{artikel['id']}", headers=DEMO)).status_code == 204
            assert (await c.delete(f"{BAS}/articles/{artikel['id']}", headers=DEMO)).status_code == 404
            assert (await c.delete(f"{BAS}/articles/inte-ett-id", headers=DEMO)).status_code == 404


async def test_fel_har_kod_och_text_pa_bada_spraken():
    async with app.router.lifespan_context(app):
        async with _client() as c:
            okand = await c.post(
                f"{BAS}/articles", headers=DEMO,
                json={"articles": [{"title": "Rubrik", "content": "Tillräckligt lång text.", "category": "pahittad"}]},
            )
            assert okand.status_code == 422
            detalj = okand.json()["detail"]
            assert detalj["code"] == "unknown_category"
            assert detalj["message"] == "Unknown category." and "Okänd kategori" in detalj["meddelande"]
            assert "ovrigt" in detalj["categories"]

            # Okända fält avvisas, så att ett felstavat fält inte tyst ignoreras.
            felstavat = await c.post(
                f"{BAS}/articles", headers=DEMO,
                json={"articles": [{"title": "Rubrik", "content": "Tillräckligt lång text.", "kategori": "ovrigt"}]},
            )
            assert felstavat.status_code == 422


# -- Profilen ----------------------------------------------------------------


async def test_profilen_sparas_och_sager_hur_mycket_som_nar_agenten():
    async with app.router.lifespan_context(app):
        async with _client() as c:
            granne = await _granne(c)
            assert (await c.get(f"{BAS}/profile", headers=granne)).json() == {"profile": None}

            kort = await c.put(f"{BAS}/profile", headers=granne,
                               json={"content": "Vi utbildar företag i HLR och brand. Ton: rak och varm."})
            assert kort.status_code == 200, kort.text
            assert kort.json()["profile"]["truncated_for_agent"] is False
            assert kort.json()["profile"]["source"] == "api"

            lang = await c.put(f"{BAS}/profile", headers=granne, json={"content": "x" * 6000})
            profil = lang.json()["profile"]
            assert profil["reaches_agent"] == 4000 and profil["truncated_for_agent"] is True

            last = (await c.get(f"{BAS}/profile", headers=granne)).json()["profile"]
            assert len(last["content"]) == 6000
            assert (await c.get(f"{BAS}/status", headers=granne)).json()["profile"] is True
            # Grannens profil är inte demokundens.
            demo = (await c.get(f"{BAS}/profile", headers=DEMO)).json()["profile"]
            assert demo is None or demo["content"] != last["content"]


# -- Luckorna ----------------------------------------------------------------


async def _lagg_lucka(tenant_id: str, titel: str, svar: str, nyckel: str) -> str:
    rad = await app.state.storage.save_agent_suggestion(
        tenant_id, agent_type="support", kind="kb_article", title=titel,
        content={"title": titel, "content": svar, "category": "ovrigt"}, dedupe_key=nyckel,
    )
    return rad["id"]


async def test_en_lucka_besvaras_med_agentens_forslag_eller_ett_eget_svar():
    from app.config import DEFAULT_TENANT_ID

    async with app.router.lifespan_context(app):
        async with _client() as c:
            forsta = await _lagg_lucka(DEFAULT_TENANT_ID, "Parkering vid kurslokalen",
                                       "Det finns gästparkering framför entrén.", "lucka-1")
            andra = await _lagg_lucka(DEFAULT_TENANT_ID, "Kan vi betala med faktura?",
                                      "Ja, företag betalar mot faktura.", "lucka-2")
            # En marknadsinsikt är inte en kunskapslucka och ska inte synas här.
            await app.state.storage.save_agent_suggestion(
                DEFAULT_TENANT_ID, agent_type="leads", kind="marknadsinsikt", title="Insikt",
                content={"text": "x"}, dedupe_key="insikt-1",
            )

            luckor = (await c.get(f"{BAS}/gaps", headers=DEMO)).json()["gaps"]
            assert {forsta, andra} <= {lucka["id"] for lucka in luckor}
            assert "Insikt" not in [lucka["title"] for lucka in luckor]
            assert next(l for l in luckor if l["id"] == forsta)["suggested_answer"].startswith("Det finns gästparkering")

            godtaget = await c.post(f"{BAS}/answers", headers=DEMO, json={"gap_id": forsta})
            assert godtaget.status_code == 201, godtaget.text
            assert godtaget.json()["used_suggested_answer"] is True
            assert godtaget.json()["article"]["content"] == "Det finns gästparkering framför entrén."

            eget = await c.post(f"{BAS}/answers", headers=DEMO,
                                json={"gap_id": andra, "content": "Ja. Fakturan har 30 dagars betalningstid."})
            assert eget.json()["used_suggested_answer"] is False
            assert eget.json()["article"]["content"] == "Ja. Fakturan har 30 dagars betalningstid."
            assert eget.json()["article"]["title"] == "Kan vi betala med faktura?"

            kvar = {lucka["id"] for lucka in (await c.get(f"{BAS}/gaps", headers=DEMO)).json()["gaps"]}
            assert not ({forsta, andra} & kvar)

            # En besvarad lucka går inte att besvara en gång till (ingen dubblett).
            igen = await c.post(f"{BAS}/answers", headers=DEMO, json={"gap_id": forsta})
            assert igen.status_code == 404 and igen.json()["detail"]["code"] == "gap_not_found"


async def test_en_annan_kunds_lucka_gar_inte_att_besvara():
    from app.config import DEFAULT_TENANT_ID

    async with app.router.lifespan_context(app):
        async with _client() as c:
            granne = await _granne(c)
            lucka = await _lagg_lucka(DEFAULT_TENANT_ID, "Öppettider i jul", "Stängt 24 till 26 december.", "lucka-3")
            forsok = await c.post(f"{BAS}/answers", headers=granne, json={"gap_id": lucka})
            assert forsok.status_code == 404
            assert lucka in {l["id"] for l in (await c.get(f"{BAS}/gaps", headers=DEMO)).json()["gaps"]}
            assert "Öppettider i jul" not in [
                a["title"] for a in (await c.get(f"{BAS}/articles", headers=granne)).json()["articles"]
            ]


# -- Taket och specifikationen ------------------------------------------------


async def test_taket_svarar_429_med_retry_after(monkeypatch):
    from app.api.rate_limit import RateLimitRule

    monkeypatch.setattr(kunskap_v1, "_TAK", RateLimitRule(max_requests=3, window_seconds=60))
    async with app.router.lifespan_context(app):
        async with _client() as c:
            koder = [(await c.get(f"{BAS}/status", headers=DEMO)).status_code for _ in range(5)]
            sista = await c.get(f"{BAS}/status", headers=DEMO)
    assert koder == [200, 200, 200, 429, 429]
    assert sista.headers["Retry-After"] == "60"
    assert sista.json()["detail"]["code"] == "rate_limited"


async def test_specifikationen_beskriver_varje_vag_och_nyckeln():
    async with app.router.lifespan_context(app):
        async with _client() as c:
            spec = (await c.get(f"{BAS}/openapi.json", headers=DEMO)).json()
    assert spec["info"]["title"] == "Snajp Knowledge API" and spec["info"]["version"] == kunskap_v1.VERSION
    assert spec["components"]["securitySchemes"]["ApiKey"]["name"] == "X-API-Key"
    vagar = set(spec["paths"])
    for vag in ("/status", "/ingest", "/jobs/{job_id}", "/suggestions", "/suggestions/decision",
                "/articles", "/articles/{article_id}", "/profile", "/gaps", "/answers"):
        assert BAS + vag in vagar, vag
    # Ingen kund-id i någon sökväg: nyckeln avgör kunden.
    assert not [v for v in vagar if "tenant" in v.lower()]
