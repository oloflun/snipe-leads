"""GET /api/leads/korningar — körningslistan ur liggaren (migration 080).

Routen läser bara; det som prövas är tenantgränsen, 404 för okänd rad, och
att tillstånd och felorsak når klienten oförvanskade.
"""
from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import DEFAULT_TENANT_ID, get_settings
from app.main import app

DEMO = {"X-API-Key": get_settings().snajp_demo_api_key}
ANNAN_TENANT = "00000000-0000-0000-0000-00000000d4d4"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_korningslistan_och_en_korning():
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        await storage.set_leads_job_status(
            DEFAULT_TENANT_ID, job_id="k-1", status="processing", scope="batch",
            korning={"mal": 3, "levererade": 1, "undersokta": 2, "pagaende": 1, "klar": False, "tratt": [], "jobs": []},
            is_test=True,
        )
        await storage.set_leads_job_status(
            DEFAULT_TENANT_ID, job_id="k-2", status="failed", scope="lista", error="Budgeten är slut."
        )
        # En annan tenants körning får aldrig synas (RLS i Postgres, filtret i minnet).
        await storage.set_leads_job_status(ANNAN_TENANT, job_id="k-9", status="completed", scope="batch")

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            svar = await client.get("/api/leads/korningar", headers=DEMO)
            assert svar.status_code == 200
            ids = [r["job_id"] for r in svar.json()["korningar"]]
            assert "k-1" in ids and "k-2" in ids and "k-9" not in ids

            en = await client.get("/api/leads/korningar/k-1", headers=DEMO)
            assert en.status_code == 200
            assert en.json()["korning"]["levererade"] == 1
            assert en.json()["is_test"] is True
            assert en.json()["status"] == "processing"

            fel = await client.get("/api/leads/korningar/k-2", headers=DEMO)
            assert fel.json()["error"] == "Budgeten är slut." and fel.json()["korning"] is None

            assert (await client.get("/api/leads/korningar/k-9", headers=DEMO)).status_code == 404
            assert (await client.get("/api/leads/korningar/finns-inte", headers=DEMO)).status_code == 404
            assert (await client.get("/api/leads/korningar")).status_code in (401, 403)


@pytest.mark.anyio
async def test_motorns_arbetsminne_och_webbpoolen_lamnar_aldrig_api_t():
    """`webbpool` bär länfördelningen till webbyråerna — hemlig för alla utom
    plattformsadmin och webbyråkunderna (CLAUDE.md, 2026-10-08). Den, listspåret
    och utslagen är motorns arbetsminne; ingen vy läser dem, och de var 80 % av
    körningslistans 640 KB (uppmätt 2026-10-10)."""
    async with app.router.lifespan_context(app):
        await app.state.storage.set_leads_job_status(
            DEFAULT_TENANT_ID, job_id="k-wp", status="processing", scope="batch",
            korning={
                "mal": 2, "levererade": 0, "undersokta": 0, "pagaende": 0, "klar": False,
                "tratt": [], "jobs": [], "kandidater": [{"company_name": "A"}],
                "webbpool": {"a.se": {"doman": "a.se", "lan": "hallands-lan"}},
                "listspar": [{"company_name": "B", "contact_phone": "070"}],
                "utslag": [{"namn": "C", "utslag": "miss"}],
                "rapporterade": ["x"],
                # SEC-04: flaggan avslöjar att poolen finns.
                "webbpool_startad": True,
            },
        )
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            lista = (await client.get("/api/leads/korningar", headers=DEMO)).json()["korningar"]
            en = (await client.get("/api/leads/korningar/k-wp", headers=DEMO)).json()

        # Jobbets resultat bär samma tillstånd (leads.py: jobs.complete med korning=k).
        job_id = await app.state.jobs.create(tenant_id=DEFAULT_TENANT_ID)
        await app.state.jobs.complete(job_id, {"korning": {
            "mal": 2, "webbpool": {"a.se": {"lan": "hallands-lan"}}, "webbpool_startad": True,
            "kandidater": [{"company_name": "A"}],
        }, "count": 0})
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            jobb = (await client.get(f"/api/jobs/{job_id}", headers=DEMO)).json()
    assert jobb["result"]["korning"] == {"mal": 2} and jobb["result"]["count"] == 0

    rad = next(r for r in lista if r["job_id"] == "k-wp")
    for korning in (rad["korning"], en["korning"]):
        for falt in ("kandidater", "webbpool", "listspar", "utslag", "rapporterade", "webbpool_startad"):
            assert falt not in korning, falt
        assert korning["mal"] == 2
    # Listan är ett sammandrag (2026-11-15): antal i stället för listorna,
    # som bara detaljen bär (tests/leads/test_listvy.py).
    assert rad["korning"]["tratt_antal"] == 0 and rad["korning"]["jobs_antal"] == 0
    assert en["korning"]["tratt"] == [] and en["korning"]["jobs"] == []


@pytest.mark.anyio
async def test_produktens_korningar_bar_inte_heller_motorns_arbetsminne():
    """Granskningen av P6 (M1): GET /api/leads/produkter/{id}/korningar läste
    lagringens rader utan `_utan_kandidater`. Lagringen skär det mesta av
    arbetsminnet men inte `webbpool_startad` (SEC-04 skär den bara i API:t),
    och flaggan avslöjar för kunden att bolagen bedöms för någon annan."""
    from app.leads import produkter

    async with app.router.lifespan_context(app):
        storage = app.state.storage
        golv = await produkter.skapa(storage, DEFAULT_TENANT_ID, namn=f"Golv {id(storage) % 9973}")
        await storage.set_leads_job_status(
            DEFAULT_TENANT_ID, job_id="k-prod-wp", status="processing", scope="batch",
            korning={
                "mal": 2, "levererade": 0, "undersokta": 0, "pagaende": 0, "klar": False,
                "tratt": [], "jobs": [], "produkt_id": golv["id"],
                "kandidater": [{"company_name": "A"}],
                "webbpool": {"a.se": {"doman": "a.se", "lan": "hallands-lan"}},
                "webbpool_startad": True,
            },
        )
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            svar = await client.get(f"/api/leads/produkter/{golv['id']}/korningar", headers=DEMO)
    assert svar.status_code == 200, svar.text
    rad = next(r for r in svar.json()["korningar"] if r["job_id"] == "k-prod-wp")
    for falt in ("kandidater", "webbpool", "listspar", "utslag", "rapporterade", "webbpool_startad"):
        assert falt not in rad["korning"], falt


@pytest.mark.anyio
async def test_produktens_korningar_hittar_aldre_korningar_an_de_hundra_senaste():
    """Granskningen av P6 (småfynd 7): vägen sökte bara bland de 100 senaste
    körningarna. Filtret på produkten sitter nu i lagringens fråga."""
    from app.leads import produkter
    from app.storage.memory import MemoryStorage

    s = MemoryStorage()
    tid = "00000000-0000-4000-e600-000000000001"
    s.tenants[tid] = {"id": tid, "name": "Prov AB", "slug": "prov-e6"}
    golv = await produkter.skapa(s, tid, namn="Golv")
    await s.set_leads_job_status(
        tid, job_id="gammal", status="completed", scope="batch",
        korning={"mal": 1, "produkt_id": golv["id"], "tratt": [], "jobs": []},
    )
    for i in range(120):
        await s.set_leads_job_status(
            tid, job_id=f"annan-{i}", status="completed", scope="batch",
            korning={"mal": 1, "tratt": [], "jobs": []},
        )
    rader = await s.list_leads_korningar(tid, limit=20, sammandrag=True, produkt_id=golv["id"])
    assert [r["job_id"] for r in rader] == ["gammal"]


def test_sammanfattningens_driftsiffror_syns_bara_for_plattformsadmin():
    """Sebbe 2026-12-15: "64 betalda sidhämtningar, 20 ur cachen" är kostnad, inte
    kundens utfall. Den skärs ur för kunden, också ur körningar som redan är
    sparade med meningen, men står kvar för plattformsadmin."""
    from app.api.leads import _utan_kandidater

    sv = "24 undersökta → 5 Iris-leads. 64 betalda sidhämtningar, 20 ur cachen. 3 hämtningar föll hos tjänsten (kredit, kvot eller tidsgräns)."
    en = "24 examined → 5 Iris leads. 1 paid page fetch, 20 from the cache."
    rad = {"job_id": "k", "korning": {"klar": True, "sammanfattning": sv, "sammanfattning_en": en}}

    kund = _utan_kandidater(rad)["korning"]
    assert kund["sammanfattning"] == "24 undersökta → 5 Iris-leads. 3 hämtningar föll hos tjänsten (kredit, kvot eller tidsgräns)."
    assert kund["sammanfattning_en"] == "24 examined → 5 Iris leads."
    assert _utan_kandidater(rad, drift=True)["korning"]["sammanfattning"] == sv
    assert rad["korning"]["sammanfattning"] == sv, "den sparade raden ska inte ändras"
