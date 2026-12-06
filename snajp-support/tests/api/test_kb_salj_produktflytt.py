"""En omdöpt produkt tappar inte sina säljfakta tyst (P7, rättning 2.11).

Fakta bär produktens NAMN som det hette när sidan hämtades: kundens produkter
har inget id förrän P6 är byggt. Döper kunden om produkten matchar artiklarna
ingen produkt längre och når aldrig Iris. Luckorna visar det nu uttryckligen,
och kunden flyttar faktan till rätt produkt med POST /api/kb/salj/produkt.

Sedan P6 har produkten ett id, och ett namnbyte på produkten (PUT
/api/leads/produkter/{id}) är samma produkt: faktan följer med, under flyttens
regler (granskningen av samlat, S6). Ett namn som byts någon annanstans än på
produkten (testerna nedan skriver inställningarna direkt) flyttas fortfarande
av kunden.
"""

from __future__ import annotations

import pytest

from app.config import SALJSLAG
from app.leads.context_pack import build_context_pack, for_produkt
from app.main import app
from tests.api.test_kb_saljfakta_api import _client, _kund, _salj, _skanna, sajt  # noqa: F401 — fixturen används av pytest


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _dop_om(tenant_id: str, *namn: str) -> None:
    await app.state.storage.set_agent_settings(
        tenant_id, agent_type="leads", settings={"produkter": [{"namn": n, "nytta": ""} for n in namn]}
    )


@pytest.mark.anyio
async def test_en_omdopt_produkt_syns_i_luckorna_och_faktan_gar_att_flytta(sajt):  # noqa: F811
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, tid = await _kund(c, produkter=["Mobil växel"])
            await _skanna(c, nyckel, startad_av="onboarding", profiler=["salj"])
            storage = app.state.storage
            await storage.save_context_doc(
                tid, kind="product_marketing", source="test",
                content="Vi säljer telefoni till företag i Norrland sedan länge, och vi svarar själva på plats i Umeå.",
            )
            await _dop_om(tid, "Växeln i fickan")

            luckor = (await c.get("/api/kb/salj/luckor", headers=nyckel)).json()
            per = {p["produkt"]: p for p in luckor["produkter"]}
            assert per["Växeln i fickan"]["saknas"] == list(SALJSLAG)
            assert per["Mobil växel"]["kand"] is False
            # Uttryckligt: fakta som står under ett namn som inte är en av kundens produkter.
            utan = {p["produkt"]: p for p in luckor["fakta_utan_produkt"]}
            assert utan["Mobil växel"]["artiklar"] == 4
            paket, _ = await build_context_pack(storage, tid)
            assert "149 kr" not in await for_produkt(storage, tid, paket, "Växeln i fickan")

            # Målet måste vara en av kundens produkter, och källan får inte vara det.
            okand = await c.post("/api/kb/salj/produkt", json={"fran": "Mobil växel", "till": "Bredband"}, headers=nyckel)
            assert okand.status_code == 422 and okand.json()["detail"]["kod"] == "okand_produkt"
            egen = await c.post("/api/kb/salj/produkt", json={"fran": "Växeln i fickan", "till": None}, headers=nyckel)
            assert egen.status_code == 422 and egen.json()["detail"]["kod"] == "produkten_finns"

            r = await c.post("/api/kb/salj/produkt", json={"fran": "mobil växel", "till": "Växeln i fickan"}, headers=nyckel)
            assert r.status_code == 200, r.text
            assert r.json()["flyttade"] == 4 and r.json()["till"] == "Växeln i fickan" and r.json()["krockar"] == []

            flyttade = [a for a in await _salj(c, nyckel) if a["produkt"] == "Växeln i fickan"]
            assert len(flyttade) == 4 and all(a["title"].startswith("Växeln i fickan: ") for a in flyttade)
            assert all(a["ursprung"] == "webbplats" and a["belagg"] for a in flyttade), "belägg och ursprung följer med"
            efter = (await c.get("/api/kb/salj/luckor", headers=nyckel)).json()
            assert {p["produkt"]: p for p in efter["produkter"]}["Växeln i fickan"]["saknas"] == ["problem", "skillnad"]
            assert "Mobil växel" not in [p["produkt"] for p in efter["fakta_utan_produkt"]]
            paket, _ = await build_context_pack(storage, tid)
            assert "149 kr" in await for_produkt(storage, tid, paket, "Växeln i fickan")


@pytest.mark.anyio
async def test_flytten_skriver_aldrig_over_en_artikel_som_redan_finns_hos_malet(sajt):  # noqa: F811
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, tid = await _kund(c, produkter=["Mobil växel"])
            await _skanna(c, nyckel, startad_av="onboarding", profiler=["salj"])
            # "Fast telefoni" står på webbplatsen men inte bland kundens produkter.
            # Kunden lägger till en produkt och flyttar dit: en erbjudande-artikel
            # finns redan hos Mobil växel, så den flytten krockar och hoppas över.
            r = await c.post("/api/kb/salj/produkt", json={"fran": "Fast telefoni", "till": "Mobil växel"}, headers=nyckel)
            assert r.status_code == 200, r.text
            assert r.json()["flyttade"] == 0
            assert [k["slag"] for k in r.json()["krockar"]] == ["erbjudande"]
            assert len([a for a in await _salj(c, nyckel) if a["produkt"] == "Fast telefoni"]) == 1


@pytest.mark.anyio
async def test_flytten_ror_bara_den_egna_kunden_och_nekas_under_ett_kundbesok(sajt):  # noqa: F811
    async with app.router.lifespan_context(app):
        async with _client() as c:
            a, a_id = await _kund(c, produkter=["Mobil växel"])
            b, b_id = await _kund(c, produkter=["Växeln i fickan"])
            await _skanna(c, a, startad_av="onboarding", profiler=["salj"])
            fore = await _salj(c, a)
            # B har inga artiklar under namnet: ingenting flyttas, och A:s rörs inte.
            r = await c.post("/api/kb/salj/produkt", json={"fran": "Mobil växel", "till": "Växeln i fickan"}, headers=b)
            assert r.status_code == 200 and r.json()["flyttade"] == 0
            assert await _salj(c, a) == fore
            # Plattformsadmin på kundbesök ändrar inte kundens kunskapsbas.
            await _dop_om(a_id, "Växeln i fickan")
            besok = await c.post(
                "/api/kb/salj/produkt", json={"fran": "Mobil växel", "till": "Växeln i fickan", "is_test": True}, headers=a
            )
            assert besok.status_code == 403 and besok.json()["detail"]["kod"] == "kundbesok"
            assert await _salj(c, a) == fore


@pytest.mark.anyio
async def test_namnbytet_pa_produkten_tar_med_saljfakta_till_utkastet(sajt):  # noqa: F811
    """Granskningen av samlat, S6: "Mobil växel" döps om till "Växeln i
    fickan" på produkten. Faktan följer med, och utkastets kontextpaket för
    produkten bär priset."""
    async with app.router.lifespan_context(app):
        async with _client() as c:
            nyckel, tid = await _kund(c, produkter=["Mobil växel"])
            # Inställningarnas lista blir produktrader vid första läsningen (P6); id:t kommer därifrån.
            lista = (await c.get("/api/leads/produkter", headers=nyckel)).json()["produkter"]
            produkt_id = next(p["id"] for p in lista if p["namn"] == "Mobil växel")
            await _skanna(c, nyckel, startad_av="onboarding", profiler=["salj"])
            storage = app.state.storage
            await storage.save_context_doc(
                tid, kind="product_marketing", source="test",
                content="Vi säljer telefoni till företag i Norrland sedan länge, och vi svarar själva på plats i Umeå.",
            )
            paket, _ = await build_context_pack(storage, tid)
            assert "149 kr" in await for_produkt(storage, tid, paket, "Mobil växel")

            fore = [a["id"] for a in await _salj(c, nyckel) if a["produkt"] == "Mobil växel"]
            assert len(fore) == 4
            r = await c.put(f"/api/leads/produkter/{produkt_id}", json={"namn": "Växeln i fickan"}, headers=nyckel)
            assert r.status_code == 200, r.text

            artiklar = {a["id"]: a for a in await _salj(c, nyckel)}
            assert "Mobil växel" not in {a["produkt"] for a in artiklar.values()}
            assert all(artiklar[i]["produkt"] == "Växeln i fickan" for i in fore)
            assert all(artiklar[i]["title"].startswith("Växeln i fickan: ") for i in fore)
            luckor = (await c.get("/api/kb/salj/luckor", headers=nyckel)).json()
            assert "Mobil växel" not in [p["produkt"] for p in luckor["fakta_utan_produkt"]]
            paket, _ = await build_context_pack(storage, tid)
            assert "149 kr" in await for_produkt(storage, tid, paket, "Växeln i fickan")

            # Bara versalerna byts: faktan träffar redan, och inget flyttas.
            r = await c.put(f"/api/leads/produkter/{produkt_id}", json={"namn": "växeln i fickan"}, headers=nyckel)
            assert r.status_code == 200, r.text
            assert "149 kr" in await for_produkt(storage, tid, paket, "växeln i fickan")
