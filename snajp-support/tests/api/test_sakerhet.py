"""Supportåtkomsten och kundens åtkomstlogg (P10, migration 201).

Kunden slår på och av, tiden går ut, och bara kunden själv kan ändra den. Med
flaggan SUPPORTATKOMST_KRAVS på nekas adminvägarna som läser kundens innehåll
tills åtkomsten gäller; med flaggan av går allt som förut."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient

from app import supportatkomst
from app.config import get_settings
from app.main import app

MASTER = {"X-API-Key": get_settings().snajp_master_api_key}
DEMO = {"X-API-Key": get_settings().snajp_demo_api_key}
ADMIN = "11111111-1111-4111-8111-111111111111"

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def flaggan(monkeypatch):
    """Slår på SUPPORTATKOMST_KRAVS för ett test, och av igen efteråt."""
    monkeypatch.setenv("SUPPORTATKOMST_KRAVS", "1")
    get_settings.cache_clear()
    yield
    monkeypatch.delenv("SUPPORTATKOMST_KRAVS")
    get_settings.cache_clear()


def _klient() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _kund(c, slug: str) -> tuple[dict, str]:
    svar = await c.post("/api/keys", headers=MASTER, json={"tenant_name": slug, "slug": slug, "kraver_avtal": False})
    assert svar.status_code in (200, 201), svar.text
    return {"X-API-Key": svar.json()["api_key"]}, svar.json()["tenant_id"]


# -- Reglerna ----------------------------------------------------------------


def test_aktiv_bara_fram_till_tiden():
    nu = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)
    assert supportatkomst.aktiv(None, nu=nu) is False
    assert supportatkomst.aktiv({"tillaten_till": None}, nu=nu) is False
    assert supportatkomst.aktiv({"tillaten_till": nu + timedelta(seconds=1)}, nu=nu) is True
    assert supportatkomst.aktiv({"tillaten_till": nu}, nu=nu) is False
    assert supportatkomst.aktiv({"tillaten_till": (nu - timedelta(days=1)).isoformat()}, nu=nu) is False
    assert supportatkomst.aktiv({"tillaten_till": (nu + timedelta(days=1)).isoformat()}, nu=nu) is True
    assert supportatkomst.aktiv({"tillaten_till": "skräp"}, nu=nu) is False


def test_perioderna_ar_en_sju_och_trettio_dagar():
    nu = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)
    assert supportatkomst.till_for(0, nu=nu) is None
    assert supportatkomst.till_for(1, nu=nu) == nu + timedelta(days=1)
    assert supportatkomst.till_for(30, nu=nu) == nu + timedelta(days=30)
    with pytest.raises(ValueError):
        supportatkomst.till_for(365, nu=nu)


def test_flaggan_ar_av_som_standard():
    assert get_settings().supportatkomst_kravs is False


# -- Kundens vägar -----------------------------------------------------------


async def test_kunden_slar_pa_och_av():
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            kund, _ = await _kund(c, "kund-sak0001")
            fore = (await c.get("/api/sakerhet/supportatkomst", headers=kund)).json()
            assert fore == {"kravs": False, "aktiv": False, "tillaten_till": None, "satt_at": None}

            pa = await c.put("/api/sakerhet/supportatkomst", headers=kund, json={"dagar": 7})
            assert pa.status_code == 200, pa.text
            ut = pa.json()
            assert ut["aktiv"] is True and ut["satt_at"]
            till = datetime.fromisoformat(ut["tillaten_till"])
            assert timedelta(days=6, hours=23) < till - datetime.now(timezone.utc) <= timedelta(days=7)
            assert (await c.get("/api/sakerhet/supportatkomst", headers=kund)).json()["aktiv"] is True

            av = await c.put("/api/sakerhet/supportatkomst", headers=kund, json={"dagar": 0})
            assert av.json()["aktiv"] is False and av.json()["tillaten_till"] is None


async def test_tiden_gar_ut():
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            kund, tenant_id = await _kund(c, "kund-sak0002")
            await app.state.storage.satt_supportatkomst(
                tenant_id, tillaten_till=datetime.now(timezone.utc) - timedelta(minutes=1)
            )
            ut = (await c.get("/api/sakerhet/supportatkomst", headers=kund)).json()
            # Tiden står kvar, så att gränssnittet kan säga att åtkomsten gick ut.
            assert ut["aktiv"] is False and ut["tillaten_till"]


async def test_bara_kunden_sjalv_andrar():
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            kund, tenant_id = await _kund(c, "kund-sak0003")
            # Kundbesöket: proxyn lägger is_test i kroppen på varje skrivning.
            besok = await c.put("/api/sakerhet/supportatkomst", headers=kund, json={"dagar": 30, "is_test": True})
            assert besok.status_code == 403 and besok.json()["detail"]["code"] == "kundbesok"
            assert await app.state.storage.supportatkomst(tenant_id) is None
            # Demonyckeln står i källkoden.
            assert (await c.put("/api/sakerhet/supportatkomst", headers=DEMO, json={"dagar": 1})).status_code == 403
            # Master-nyckeln är ingen kund.
            assert (await c.put("/api/sakerhet/supportatkomst", headers=MASTER, json={"dagar": 1})).status_code == 403
            # Utan nyckel.
            assert (await c.put("/api/sakerhet/supportatkomst", json={"dagar": 1})).status_code in (401, 403)
            # Bara de perioder som finns, och inga andra fält.
            assert (await c.put("/api/sakerhet/supportatkomst", headers=kund, json={"dagar": 365})).status_code == 422
            assert (await c.put("/api/sakerhet/supportatkomst", headers=kund,
                                json={"dagar": 1, "tenant_id": tenant_id})).status_code == 422


async def test_en_kund_styr_inte_en_annans():
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            a, a_id = await _kund(c, "kund-sak0004")
            b, b_id = await _kund(c, "kund-sak0005")
            await c.put("/api/sakerhet/supportatkomst", headers=a, json={"dagar": 1})
            assert (await c.get("/api/sakerhet/supportatkomst", headers=b)).json()["aktiv"] is False
            assert await supportatkomst.galler(app.state.storage, a_id) is True
            assert await supportatkomst.galler(app.state.storage, b_id) is False


# -- Åtkomstloggen -----------------------------------------------------------


async def test_kunden_ser_sina_rader_utan_adminens_id():
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            a, a_id = await _kund(c, "kund-sak0006")
            b, b_id = await _kund(c, "kund-sak0007")
            assert (await c.get("/api/sakerhet/atkomstlogg", headers=a)).json() == {"rader": []}

            # Ett adminanrop med styrkt person, ett utan, ett kundbesök och ett anrop hos den andra kunden.
            await c.get(f"/api/admin/tenants/{a_id}/inbox", headers={**MASTER, "X-Snajp-Admin": ADMIN})
            await c.get(f"/api/admin/tenants/{a_id}/drafts", headers=MASTER)
            await app.state.storage.logga_adminatkomst(
                kanal="kundbesok", admin_user_id=ADMIN, tenant_id=a_id, metod="GET", resurs="/api/leads/prospects/{id}"
            )
            await app.state.storage.logga_adminatkomst(
                kanal="kundbesok", admin_user_id=ADMIN, tenant_id=a_id, metod=None, resurs="arbetsyta:kund-sak0006"
            )
            await c.get(f"/api/admin/tenants/{b_id}/inbox", headers={**MASTER, "X-Snajp-Admin": ADMIN})

            svar = await c.get("/api/sakerhet/atkomstlogg", headers=a)
            assert svar.status_code == 200
            rader = svar.json()["rader"]
            assert [(r["kanal"], r["atgard"], r["resurs"], r["aktor"]) for r in rader] == [
                ("kundbesok", "oppna", "arbetsyta:kund-sak0006", "support"),
                ("kundbesok", "las", "/api/leads/prospects/{id}", "support"),
                ("master", "las", "/api/admin/tenants/{tenant_id}/drafts", "system"),
                ("master", "las", "/api/admin/tenants/{tenant_id}/inbox", "support"),
            ]
            # Aldrig adminens id, och bara de fem fälten.
            assert ADMIN not in svar.text
            assert all(set(r) == {"nar", "kanal", "atgard", "resurs", "aktor"} for r in rader)
            # Den andra kunden ser bara sitt.
            andra = (await c.get("/api/sakerhet/atkomstlogg", headers=b)).json()["rader"]
            assert len(andra) == 1 and a_id not in str(andra)


# -- Flaggan mot adminvägarna --------------------------------------------------

INNEHALL = [
    ("get", "/api/admin/tenants/{t}/inbox", None),
    ("get", "/api/admin/tenants/{t}/drafts", None),
    ("get", "/api/admin/tenants/{t}/leads-underlag", None),
    ("post", "/api/admin/tenants/{t}/insyn/kb-prov", {"fraga": "Vad kostar frakten?"}),
    ("get", "/api/admin/prospects/00000000-0000-4000-8000-000000000001/kedja?tenant_id={t}", None),
    # Granskningen 2026-12-06 (fynd 1d): agentens flöde för kunden, med instruktioner och kunskapsbas.
    ("get", "/api/admin/tenants/{t}/insyn?agent=support", None),
]


async def _anropa(c, metod: str, vag: str, kropp):
    return await (c.post(vag, headers=MASTER, json=kropp) if metod == "post" else c.get(vag, headers=MASTER))


async def test_flaggan_av_adminvagarna_gar_som_forut():
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            _, tenant_id = await _kund(c, "kund-sak0008")
            for metod, vag, kropp in INNEHALL:
                svar = await _anropa(c, metod, vag.format(t=tenant_id), kropp)
                assert svar.status_code != 403, (vag, svar.text)


async def test_flaggan_pa_adminvagarna_nekas_tills_kunden_tillater(flaggan):
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            kund, tenant_id = await _kund(c, "kund-sak0009")
            assert (await c.get("/api/sakerhet/supportatkomst", headers=kund)).json()["kravs"] is True
            for metod, vag, kropp in INNEHALL:
                svar = await _anropa(c, metod, vag.format(t=tenant_id), kropp)
                assert svar.status_code == 403, (vag, svar.text)
                assert svar.json()["detail"]["code"] == "supportatkomst_saknas"
            # Också det nekade försöket står i kundens logg.
            logg = (await c.get("/api/sakerhet/atkomstlogg", headers=kund)).json()["rader"]
            assert len(logg) == len(INNEHALL)

            await c.put("/api/sakerhet/supportatkomst", headers=kund, json={"dagar": 1})
            for metod, vag, kropp in INNEHALL:
                svar = await _anropa(c, metod, vag.format(t=tenant_id), kropp)
                assert svar.status_code != 403, (vag, svar.text)

            # Kunden stänger: nekat igen, direkt.
            await c.put("/api/sakerhet/supportatkomst", headers=kund, json={"dagar": 0})
            assert (await c.get(f"/api/admin/tenants/{tenant_id}/inbox", headers=MASTER)).status_code == 403


async def test_flaggan_pa_driftvagarna_berors_inte(flaggan):
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            _, tenant_id = await _kund(c, "kund-sak0010")
            assert (await c.get("/api/admin/tenants", headers=MASTER)).status_code == 200
            assert (await c.get("/api/admin/events", headers=MASTER)).status_code == 200
            assert (await c.get("/api/admin/usage", headers=MASTER)).status_code == 200


async def test_flaggan_pa_utan_kund_i_anropet_nekas(flaggan):
    """En väg med kundinnehåll utan en kund att fråga om åtkomst för släpps aldrig."""
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            svar = await c.get("/api/admin/tenants/inte-ett-id/inbox", headers=MASTER)
            assert svar.status_code == 403 and svar.json()["detail"]["code"] == "supportatkomst_saknas"


async def test_kundbesoket_nekas_pa_fragestrangen_aven_med_en_kropp_som_inte_ar_json():
    """Granskningen 2026-12-06 (fynd 1a): proxyn lägger `?is_test=true` på varje
    skrivning under ett kundbesök, men `is_test` i kroppen bara när kroppen är ett
    JSON-objekt. En kropp i UTF-16 gick förbi proxyn orörd, och Pythons json.loads
    läste den: kundbesöket gav sig själv supportåtkomst. Frågesträngen räcker nu."""
    utf16 = json.dumps({"dagar": 30}).encode("utf-16-le")
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            kund, tenant_id = await _kund(c, "kund-sak0011")
            for vag in ("/api/sakerhet/supportatkomst?is_test=true", "/api/sakerhet/supportatkomst?is_test=TRUE",
                        "/api/sakerhet/supportatkomst?is_test=1", "/api/sakerhet/supportatkomst?is_test=false&is_test=true"):
                svar = await c.put(vag, headers={**kund, "Content-Type": "application/json"}, content=utf16)
                assert svar.status_code == 403, (vag, svar.text)
                assert svar.json()["detail"]["code"] == "kundbesok"
            # Också med en vanlig JSON-kropp utan is_test.
            svar = await c.put("/api/sakerhet/supportatkomst?is_test=true", headers=kund, json={"dagar": 30})
            assert svar.status_code == 403
            assert await app.state.storage.supportatkomst(tenant_id) is None
            # Kontroll: kunden själv, utan is_test, ändrar.
            assert (await c.put("/api/sakerhet/supportatkomst?is_test=false", headers=kund, json={"dagar": 1})).status_code == 200



TEXT = "Hej, Anna Andersson här (anna@slutkund.se), jag vill säga upp avtalet."


async def test_flaggan_pa_korningarna_lamnar_inget_kundinnehall_utan_atkomst(flaggan):
    """Granskningen 2026-12-06 (fynd 1d): /runs, /runs/{id} och /tenants/{id}/runs
    lämnade agentens in- och utdata, där kundens mejl står ordagrant, fast kunden
    inte tillåtit supportåtkomst. Listorna behövs för driften (tokens, kostnad): de
    svarar utan innehåll. Spåret för en körning är bara innehåll: det nekas. Med
    åtkomst syns allt, och spåret ger en rad i KUNDENS åtkomstlogg."""
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            kund, tenant_id = await _kund(c, "kund-sak0012")
            run = await app.state.storage.log_agent_run(
                tenant_id, agent_type="support", pack_version="x", skills_used=[], input_text=TEXT,
                output_text="Utkast: Hej Anna, vi har tagit emot din uppsägning.", step_log=[{"step": "x", "text": TEXT}],
                tokens_in=1, tokens_out=1, latency_ms=1,
            )
            for vag in (f"/api/admin/runs?tenant_id={tenant_id}", "/api/admin/runs", f"/api/admin/tenants/{tenant_id}/runs"):
                svar = await c.get(vag, headers=MASTER)
                assert svar.status_code == 200, (vag, svar.text)
                assert "anna@slutkund.se" not in svar.text, vag
                rad = next(r for r in svar.json()["runs"] if r["id"] == run["id"])
                assert rad["innehall_dolt"] is True and rad["tokens_in"] == 1
            spar = await c.get(f"/api/admin/runs/{run['id']}", headers=MASTER)
            assert spar.status_code == 403 and spar.json()["detail"]["code"] == "supportatkomst_saknas"
            assert "anna@slutkund.se" not in spar.text

            await c.put("/api/sakerhet/supportatkomst", headers=kund, json={"dagar": 1})
            fore = len((await c.get("/api/sakerhet/atkomstlogg", headers=kund)).json()["rader"])
            spar = await c.get(f"/api/admin/runs/{run['id']}", headers=MASTER)
            assert spar.status_code == 200 and "anna@slutkund.se" in spar.text
            rader = (await c.get("/api/sakerhet/atkomstlogg", headers=kund)).json()["rader"]
            assert len(rader) == fore + 1 and rader[0]["resurs"] == "/api/admin/runs/{run_id}"
            lista = await c.get(f"/api/admin/runs?tenant_id={tenant_id}", headers=MASTER)
            assert "anna@slutkund.se" in lista.text


async def test_flaggan_av_korningarna_som_forut_och_spaaret_syns_i_kundens_logg():
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            kund, tenant_id = await _kund(c, "kund-sak0013")
            run = await app.state.storage.log_agent_run(
                tenant_id, agent_type="support", pack_version="x", skills_used=[], input_text=TEXT,
                output_text="Svar", step_log=[], tokens_in=1, tokens_out=1, latency_ms=1,
            )
            assert "anna@slutkund.se" in (await c.get("/api/admin/runs", headers=MASTER)).text
            assert (await c.get(f"/api/admin/runs/{run['id']}", headers=MASTER)).status_code == 200
            rader = (await c.get("/api/sakerhet/atkomstlogg", headers=kund)).json()["rader"]
            # Den globala listan läste kundens innehåll, och spåret: båda syns hos kunden.
            assert {r["resurs"] for r in rader} == {"/api/admin/runs", "/api/admin/runs/{run_id}"}


async def test_flaggan_pa_kunddata_harleder_inte_ur_affarskontexten_utan_atkomst(flaggan):
    """Kundregistret (fakturering, kontaktpersoner) är Snajps eget register och
    behövs för driften. Organisationsnumret som härleds ur kundens affärskontext är
    kundens innehåll: utan åtkomst härleds det inte."""
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            kund, tenant_id = await _kund(c, "kund-sak0014")
            await app.state.storage.save_context_doc(
                tenant_id, kind="product_marketing", content="Organisationsnummer: 556677-8899. Vi säljer kaffe."
            )
            svar = await c.get(f"/api/admin/tenants/{tenant_id}/kunddata", headers=MASTER)
            assert svar.status_code == 200
            assert svar.json()["kunddata"]["falt"]["orgnr"]["varde"] is None
            await c.put("/api/sakerhet/supportatkomst", headers=kund, json={"dagar": 1})
            svar = await c.get(f"/api/admin/tenants/{tenant_id}/kunddata", headers=MASTER)
            assert svar.json()["kunddata"]["falt"]["orgnr"] == {"varde": "556677-8899", "kalla": "onboarding"}
