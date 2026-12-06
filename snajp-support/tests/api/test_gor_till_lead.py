"""Gör till lead (P8, regel 24): ett ringbolag blir ett Iris-lead bara på
kundens klick, med ett Iris-prospekts krav (app/api/efterkontroll.py).

Ringlistans rader bär spåret och om knappen ska visas
(samtal.samtalslista: kontaktspar, kan_bli_lead, lead_hinder)."""

from __future__ import annotations

from datetime import date

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import DEFAULT_TENANT_ID, get_settings
from app.main import app

pytestmark = pytest.mark.anyio

DEMO = {"X-API-Key": get_settings().snajp_demo_api_key}
SPAR = {"v": 1, "nar": "efter_korning", "utfall": "mejl", "webbplats": "https://elresurser.se", "steg": [],
        "kostnad": {"sokningar": 0, "js_sidor": 0}, "stangt": [], "ofullstandig": False}


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _client():
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


@pytest.fixture
def live(monkeypatch):
    """Modell finns, och researchen körs inte på riktigt."""
    monkeypatch.setattr("app.api.leads._require_live_llm", lambda: None)
    kordes: list[str] = []

    async def _noop(*_a, **_k):
        kordes.append("research")

    monkeypatch.setattr("app.api.leads._run_batch_prospect", _noop)
    return kordes


async def _ringbolag(storage, namn: str = "Svea Elresurser AB", **profil) -> dict:
    standard = {"website": "https://elresurser.se", "ort": "Sundsvall", "contact_phone": "060-12 34 56"}
    epost = profil.pop("contact_email", "info@sveahus.se")
    p = await storage.create_prospect(
        DEFAULT_TENANT_ID, company_name=namn, contact_email=epost, origin="ring",
        profil={**standard, **profil},
    )
    await storage.spara_kontaktspar(DEFAULT_TENANT_ID, prospect_id=p["id"], spar=SPAR)
    return p


async def test_ringbolaget_blir_lead_pa_klicket_och_ett_andra_klick_koar_inget(live):
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        p = await _ringbolag(storage)
        async with _client() as client:
            svar = await client.post(f"/api/leads/prospects/{p['id']}/gor-till-lead", headers=DEMO, json={})
            assert svar.status_code == 202, svar.text
            data = svar.json()
            assert data["andrad"] is True and data["fase"] == "research"
            assert data["prospect"]["origin"] == "iris"
            assert [j["prospect_id"] for j in data["jobs"]] == [p["id"]]
            igen = await client.post(f"/api/leads/prospects/{p['id']}/gor-till-lead", headers=DEMO)
            assert igen.status_code == 200
            assert igen.json()["andrad"] is False and igen.json()["jobs"] == []
        rad = await storage.get_prospect(DEFAULT_TENANT_ID, p["id"])
        assert rad["origin"] == "iris" and rad["contact_email"] == "info@sveahus.se"
        # Researchen läser bolagets registrerade källor: sajten står där.
        assert "https://elresurser.se" in await storage.list_prospect_source_urls(DEFAULT_TENANT_ID, p["id"])


@pytest.mark.parametrize(
    ("profil", "status", "kod"),
    [
        ({"contact_email": None}, 422, "saknar_mejl"),
        ({"contact_email": "jobb@sveahus.se"}, 422, "ogiltig_adress"),
        ({"website": None}, 422, "saknar_webbplats"),
    ],
)
async def test_kraven_som_ett_iris_prospekt(live, profil, status, kod):
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        p = await _ringbolag(storage, **profil)
        async with _client() as client:
            svar = await client.post(f"/api/leads/prospects/{p['id']}/gor-till-lead", headers=DEMO)
        assert svar.status_code == status
        detalj = svar.json()["detail"]
        assert detalj["code"] == kod and detalj["message"] and detalj["meddelande"]
        assert (await storage.get_prospect(DEFAULT_TENANT_ID, p["id"]))["origin"] == "ring"
        assert live == []


async def test_utan_webbplatskrav_racker_adressen(live):
    """Regel 22: kunden som valt bort webbplatskravet (Snajp) får leadet
    utan sajt."""
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        installningar = await storage.get_agent_settings(DEFAULT_TENANT_ID, agent_type="leads")
        await storage.set_agent_settings(
            DEFAULT_TENANT_ID, agent_type="leads", settings={**installningar, "webbplats_kravs": False}
        )
        p = await _ringbolag(storage, website=None)
        async with _client() as client:
            svar = await client.post(f"/api/leads/prospects/{p['id']}/gor-till-lead", headers=DEMO)
        assert svar.status_code == 202, svar.text


async def test_inte_ringbolag_avslutat_och_kundbesok(live):
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        manuell = await storage.create_prospect(
            DEFAULT_TENANT_ID, company_name="Manuell AB", contact_email="info@manuell.se", origin="manual"
        )
        avslutad = await _ringbolag(storage, namn="Avslutad AB")
        await storage.update_prospect(DEFAULT_TENANT_ID, avslutad["id"], status="lost", status_kalla="manuell")
        ring = await _ringbolag(storage, namn="Besökt AB")
        async with _client() as client:
            a = await client.post(f"/api/leads/prospects/{manuell['id']}/gor-till-lead", headers=DEMO)
            b = await client.post(f"/api/leads/prospects/{avslutad['id']}/gor-till-lead", headers=DEMO)
            c = await client.post(f"/api/leads/prospects/{ring['id']}/gor-till-lead?is_test=true", headers=DEMO)
            d = await client.post("/api/leads/prospects/inte-ett-id/gor-till-lead", headers=DEMO)
            e = await client.post(
                "/api/leads/prospects/00000000-0000-4000-a000-00000000dead/gor-till-lead", headers=DEMO
            )
        assert (a.status_code, a.json()["detail"]["code"]) == (409, "inte_ringbolag")
        assert (b.status_code, b.json()["detail"]["code"]) == (409, "avslutat")
        assert (c.status_code, c.json()["detail"]["code"]) == (403, "kundbesok")
        assert d.status_code == 404 and e.status_code == 404
        assert (await storage.get_prospect(DEFAULT_TENANT_ID, ring["id"]))["origin"] == "ring"
        assert live == []


async def test_utan_modell_andras_ingenting():
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        p = await _ringbolag(storage)
        async with _client() as client:
            svar = await client.post(f"/api/leads/prospects/{p['id']}/gor-till-lead", headers=DEMO)
        assert svar.status_code == 503
        assert (await storage.get_prospect(DEFAULT_TENANT_ID, p["id"]))["origin"] == "ring"


def test_ringlistans_rader_bar_sparet_och_knappens_lage():
    from app.leads import samtal

    bas = {"origin": "ring", "status": "new", "company_name": "Svea Elresurser AB", "created_at": "2026-12-05"}
    prospekter = [
        {**bas, "id": "a", "contact_email": "info@sveahus.se", "website": "https://elresurser.se", "kontaktspar": SPAR},
        {**bas, "id": "b", "contact_email": None, "website": "https://b.se"},
        {**bas, "id": "c", "contact_email": "info@c.se", "website": None},
    ]
    rader = {r["prospect_id"]: r for r in samtal.samtalslista(prospekter, [], {}, lista="ring", idag=date(2026, 12, 5))}
    assert (rader["a"]["kan_bli_lead"], rader["a"]["lead_hinder"], rader["a"]["kontaktspar"]) == (True, None, SPAR)
    assert (rader["b"]["kan_bli_lead"], rader["b"]["lead_hinder"]) == (False, "saknar_mejl")
    assert rader["b"]["kontaktspar"] is None
    assert rader["c"]["lead_hinder"] == "saknar_webbplats"
    utan_krav = samtal.samtalslista(prospekter, [], {}, lista="ring", idag=date(2026, 12, 5), webbplats_kravs=False)
    assert {r["prospect_id"]: r["lead_hinder"] for r in utan_krav}["c"] is None
    # Återkopplingslistan rörs inte.
    aterkoppling = samtal.samtalslista(
        [{**bas, "id": "d", "origin": "iris", "status": "contacted", "contact_phone": "060-1"}], [], {},
        lista="aterkoppling", idag=date(2026, 12, 5),
    )
    assert all("kan_bli_lead" not in r for r in aterkoppling)


# -- Granskningen av P8 2026-12-05 (fall F, G och H) ------------------------------


async def test_en_annan_kunds_prospekt_ger_404(live):
    """Kundisoleringen: kontot kan inte göra en annan kunds ringbolag till
    lead, och raden står orörd (fall G)."""
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        annan = (await storage.create_tenant(slug="ek-annan", name="Annan"))["id"]
        p = await storage.create_prospect(
            annan, company_name="Annans AB", contact_email="info@annans.se", origin="ring",
            profil={"website": "https://annans.se"},
        )
        async with _client() as client:
            svar = await client.post(f"/api/leads/prospects/{p['id']}/gor-till-lead", headers=DEMO, json={})
        assert svar.status_code == 404
        assert (await storage.get_prospect(annan, p["id"]))["origin"] == "ring"
        assert live == []


async def test_svaret_bar_aldrig_webbplatsbedomningen(live, monkeypatch):
    """Webbplatsbedömningen är hemlig (CLAUDE.md 2026-10-08). Båda svaren,
    klicket som gör leadet (202) och klicket på ett redan gjort lead (200),
    går genom samma grind som api/leads.py:s skrivsvar (fall H)."""
    monkeypatch.delenv("WEBBBEDOMNING_SYNLIG", raising=False)
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        svar = {}
        for origin in ("iris", "ring"):
            p = await storage.create_prospect(
                DEFAULT_TENANT_ID, company_name=f"Tyst {origin} AB", contact_email=f"info@tyst{origin}.se",
                origin=origin, profil={"website": f"https://tyst{origin}.se"},
            )
            await storage.spara_bedomning(
                DEFAULT_TENANT_ID, p["id"],
                bedomning={"webbrevision": {"modernitet": 2, "webbniva": "akut", "brister": ["Liten text"]}},
            )
            async with _client() as client:
                svar[origin] = await client.post(
                    f"/api/leads/prospects/{p['id']}/gor-till-lead", headers=DEMO, json={}
                )
        assert (svar["iris"].status_code, svar["ring"].status_code) == (200, 202)
        for s in svar.values():
            assert not {"webbrevision", "webbniva", "lan"} & set(s.json()["prospect"]), s.json()["prospect"]


async def test_dubbelklick_ger_ett_enda_researchjobb(live, monkeypatch):
    """Två samtidiga klick (fall F): bytet ring -> iris är villkorat, så bara
    det ena klicket köar research; det andra svarar som ett andra klick.
    Lagringen får vänta mellan läsningen och skrivningen, som Postgres."""
    import asyncio

    async with app.router.lifespan_context(app):
        storage = app.state.storage
        riktig_get = storage.get_prospect

        async def trog_get(*a, **k):
            await asyncio.sleep(0.01)
            return await riktig_get(*a, **k)

        monkeypatch.setattr(storage, "get_prospect", trog_get)
        p = await _ringbolag(storage, namn="Dubbel AB", contact_email="info@dubbel.se", website="https://dubbel.se")
        async with _client() as client:
            a, b = await asyncio.gather(
                client.post(f"/api/leads/prospects/{p['id']}/gor-till-lead", headers=DEMO, json={}),
                client.post(f"/api/leads/prospects/{p['id']}/gor-till-lead", headers=DEMO, json={}),
            )
        assert sorted((a.status_code, b.status_code)) == [200, 202]
        assert sum(len(x.json()["jobs"]) for x in (a, b)) == 1


async def test_fallen_koning_lamnar_bolaget_pa_ringlistan(live, monkeypatch):
    """Faller köningen av researchen backas bytet: inget Iris-prospekt utan
    research står kvar, och kunden kan klicka igen."""

    async def _faller(*_a, **_k):
        raise RuntimeError("kön svarar inte")

    monkeypatch.setattr("app.api.leads._lagg_prospektjobb", _faller)
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        p = await _ringbolag(storage, namn="Kofel AB", contact_email="info@kofel.se", website="https://kofel.se")
        async with AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test"
        ) as client:
            svar = await client.post(f"/api/leads/prospects/{p['id']}/gor-till-lead", headers=DEMO, json={})
        assert svar.status_code == 500
        assert (await storage.get_prospect(DEFAULT_TENANT_ID, p["id"]))["origin"] == "ring"


@pytest.mark.parametrize("skickat, vantat", [({}, None), ({"struktur": "b"}, "b"), ({"struktur": "a"}, "a")])
async def test_utan_kundens_struktur_valjer_vagen_inget_upplagg(live, monkeypatch, skickat, vantat):
    """P6 (granskningen S1): ett automatiskt utkast följer produktens upplägg
    och kundens val. Gör till lead tvingade A när klienten inte skickade någon
    struktur (granskningen av buddy/samlat, S1)."""
    fangat: dict = {}

    async def _fanga(app_state, tenant, prospekt, **kw):
        fangat.update(kw)
        return []

    monkeypatch.setattr("app.api.leads._lagg_prospektjobb", _fanga)
    async with app.router.lifespan_context(app):
        p = await _ringbolag(app.state.storage)
        async with _client() as client:
            svar = await client.post(f"/api/leads/prospects/{p['id']}/gor-till-lead", headers=DEMO, json=skickat)
        assert svar.status_code == 202, svar.text
    assert "struktur" in fangat
    assert fangat["struktur"] == vantat
