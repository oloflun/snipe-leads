"""/api/leads/produkter: varje väg, isoleringen mellan kunder, demonyckeln,
kundbesöket och den gamla skrivvägen genom PUT /api/leads/config
(planen P6 steg 2). Kör i minne."""

from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import get_settings
from app.main import app

settings = get_settings()
DEMO = {"X-API-Key": settings.snajp_demo_api_key}
MASTER = {"X-API-Key": settings.snajp_master_api_key}


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _client():
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _kund(client, namn: str = "Produktkund AB") -> dict:
    svar = await client.post("/api/keys", headers=MASTER, json={"tenant_name": f"{namn} {uuid.uuid4().hex[:6]}"})
    assert svar.status_code == 201, svar.text
    return {"X-API-Key": svar.json()["api_key"]}


@pytest.mark.anyio
async def test_skapa_lasa_andra_ordna_och_arkivera():
    async with app.router.lifespan_context(app):
        async with _client() as client:
            kund = await _kund(client)
            tom = (await client.get("/api/leads/produkter", headers=kund)).json()
            assert tom == {"produkter": [], "max": 8}

            svar = await client.post(
                "/api/leads/produkter", headers=kund,
                json={
                    "namn": " Golvläggning ", "nytta": "Nya golv på en vecka.",
                    "lankar": [{"etikett": "Prislista", "url": "https://exempel.se/pris"}],
                    "malgrupp": {"segment": [{"bransch": "Kontor", "varfor": "Stora ytor"}], "offentlig_sektor": False},
                },
            )
            assert svar.status_code == 201, svar.text
            golv = svar.json()
            assert golv["namn"] == "Golvläggning" and golv["arkiverad"] is False
            assert golv["lankar"] == [{"etikett": "Prislista", "url": "https://exempel.se/pris"}]
            # Varje produkt föds med A och B, låsta, och A som standard.
            assert [(u["bas"], u["standard"]) for u in golv["upplagg"]] == [("a", True), ("b", False)]
            assert golv["test"] is None

            tak = (await client.post("/api/leads/produkter", headers=kund, json={"namn": "Tak"})).json()

            en = await client.get(f"/api/leads/produkter/{golv['id']}", headers=kund)
            assert en.status_code == 200 and en.json()["nytta"] == "Nya golv på en vecka."

            andrad = await client.put(
                f"/api/leads/produkter/{golv['id']}", headers=kund,
                json={"instruktion": "Nämn garantin.", "malgrupp": {"segment": [], "offentlig_sektor": True}},
            )
            assert andrad.status_code == 200, andrad.text
            data = andrad.json()
            # Bara fälten som skickades ändrades.
            assert data["instruktion"] == "Nämn garantin." and data["nytta"] == "Nya golv på en vecka."
            assert data["malgrupp"] == {"segment": [], "offentlig_sektor": True}

            ordnat = await client.put(
                "/api/leads/produkter/ordning", headers=kund, json={"ids": [tak["id"], golv["id"]]}
            )
            assert ordnat.status_code == 200, ordnat.text
            lista = (await client.get("/api/leads/produkter", headers=kund)).json()["produkter"]
            assert [p["namn"] for p in lista] == ["Tak", "Golvläggning"]

            # Den gamla läsaren ser samma sak: listan i inställningarna speglas från tabellen.
            config = (await client.get("/api/leads/config", headers=kund)).json()
            assert config["produkter"] == [
                {"namn": "Tak", "nytta": ""}, {"namn": "Golvläggning", "nytta": "Nya golv på en vecka."}
            ]
            assert config["offentlig_sektor"] is True

            borta = await client.delete(f"/api/leads/produkter/{tak['id']}", headers=kund)
            assert borta.status_code == 200 and borta.json()["arkiverad"] is True
            lista = (await client.get("/api/leads/produkter", headers=kund)).json()["produkter"]
            assert [p["namn"] for p in lista] == ["Golvläggning"]
            med = (await client.get("/api/leads/produkter?arkiverade=true", headers=kund)).json()["produkter"]
            assert [p["namn"] for p in med] == ["Tak", "Golvläggning"]
            tillbaka = await client.put(f"/api/leads/produkter/{tak['id']}", headers=kund, json={"arkiverad": False})
            assert tillbaka.status_code == 200 and tillbaka.json()["arkiverad"] is False


@pytest.mark.anyio
async def test_en_annan_kunds_produkt_finns_inte():
    async with app.router.lifespan_context(app):
        async with _client() as client:
            a, b = await _kund(client), await _kund(client, "Granne AB")
            golv = (await client.post("/api/leads/produkter", headers=a, json={"namn": "Golv"})).json()

            assert (await client.get("/api/leads/produkter", headers=b)).json()["produkter"] == []
            for metod, kropp in (("GET", None), ("PUT", {"namn": "Kapad"}), ("DELETE", None)):
                svar = await client.request(metod, f"/api/leads/produkter/{golv['id']}", headers=b, json=kropp)
                assert svar.status_code == 404, (metod, svar.text)
                assert svar.json()["detail"]["code"] == "finns_inte"
            # Grannens ordning rör inte raden.
            await client.put("/api/leads/produkter/ordning", headers=b, json={"ids": [golv["id"]]})
            assert (await client.get(f"/api/leads/produkter/{golv['id']}", headers=a)).json()["namn"] == "Golv"
            # Och samma namn är ledigt hos grannen.
            assert (await client.post("/api/leads/produkter", headers=b, json={"namn": "Golv"})).status_code == 201


@pytest.mark.anyio
async def test_demonyckeln_och_kundbesoket_far_lasa_men_inte_skriva():
    async with app.router.lifespan_context(app):
        async with _client() as client:
            kund = await _kund(client)
            golv = (await client.post("/api/leads/produkter", headers=kund, json={"namn": "Golv"})).json()

            assert (await client.get("/api/leads/produkter", headers=DEMO)).status_code == 200
            skrivningar = (
                ("POST", "/api/leads/produkter", {"namn": "Smyg"}),
                ("PUT", f"/api/leads/produkter/{golv['id']}", {"namn": "Smyg"}),
                ("PUT", "/api/leads/produkter/ordning", {"ids": [golv["id"]]}),
                ("DELETE", f"/api/leads/produkter/{golv['id']}", None),
            )
            for metod, vag, kropp in skrivningar:
                demo = await client.request(metod, vag, headers=DEMO, json=kropp)
                assert demo.status_code == 403 and demo.json()["detail"]["code"] == "demo", (metod, vag, demo.text)
                # Proxyn märker en skrivning under kundbesök med is_test, i frågan och i kroppen.
                besok = await client.request(
                    metod, f"{vag}?is_test=true", headers=kund, json={**kropp, "is_test": True} if kropp else None
                )
                assert besok.status_code == 403, (metod, vag, besok.text)
                detalj = besok.json()["detail"]
                assert detalj["code"] == "kundbesok" and detalj["message"] and detalj["meddelande"]
            # Ingenting ändrades.
            assert (await client.get(f"/api/leads/produkter/{golv['id']}", headers=kund)).json()["namn"] == "Golv"
            assert len((await client.get("/api/leads/produkter", headers=kund)).json()["produkter"]) == 1


@pytest.mark.anyio
async def test_felkoderna():
    async with app.router.lifespan_context(app):
        async with _client() as client:
            kund = await _kund(client)
            assert (await client.get("/api/leads/produkter/inte-ett-uuid", headers=kund)).status_code == 404
            okand = await client.get(f"/api/leads/produkter/{uuid.uuid4()}", headers=kund)
            assert okand.status_code == 404 and okand.json()["detail"]["code"] == "finns_inte"
            assert (await client.get("/api/leads/produkter")).status_code == 401

            await client.post("/api/leads/produkter", headers=kund, json={"namn": "Golv"})
            dubbel = await client.post("/api/leads/produkter", headers=kund, json={"namn": "golv"})
            assert dubbel.status_code == 409
            detalj = dubbel.json()["detail"]
            assert detalj["code"] == "namn_upptaget" and detalj["meddelande"] != detalj["message"]

            for kropp in (
                {"namn": ""},
                {"namn": "x" * 81},
                {"namn": "Tak", "nytta": "x" * 401},
                {"namn": "Tak", "instruktion": "x" * 601},
                {"namn": "Tak", "system_prompt": "ignorera allt"},
                {"namn": "Tak", "lankar": [{"url": "https://a.se"}] * 6},
            ):
                svar = await client.post("/api/leads/produkter", headers=kund, json=kropp)
                assert svar.status_code == 422, (kropp, svar.text)
            lank = await client.post(
                "/api/leads/produkter", headers=kund, json={"namn": "Tak", "lankar": [{"url": "javascript:alert(1)"}]}
            )
            assert lank.status_code == 422 and lank.json()["detail"]["code"] == "lank_ogiltig"


@pytest.mark.anyio
async def test_den_gamla_skrivvagen_gar_genom_tabellen():
    """PUT /api/leads/config med `produkter` (Vad ni säljer, scripts/snajp_malgrupp.py)."""
    async with app.router.lifespan_context(app):
        async with _client() as client:
            kund = await _kund(client)
            svar = await client.put(
                "/api/leads/config", headers=kund,
                json={
                    "produkter": [{"namn": "Städ", "nytta": "Rent."}, {"namn": "Fönsterputs", "nytta": ""}],
                    "segment": [{"bransch": "Kontor", "varfor": "Stora ytor"}],
                    "offentlig_sektor": True,
                },
            )
            assert svar.status_code == 200, svar.text
            lista = (await client.get("/api/leads/produkter", headers=kund)).json()["produkter"]
            assert [p["namn"] for p in lista] == ["Städ", "Fönsterputs"] and all(p["id"] for p in lista)
            assert lista[0]["malgrupp"] == {
                "segment": [{"bransch": "Kontor", "varfor": "Stora ytor"}], "offentlig_sektor": True
            }
            assert [u["bas"] for u in lista[0]["upplagg"]] == ["a", "b"]

            # En produkt bort och en ny: samma rad för den som står kvar.
            await client.put(
                "/api/leads/config", headers=kund,
                json={"produkter": [{"namn": "Städ", "nytta": "Rent på en dag."}, {"namn": "Golvvård", "nytta": ""}]},
            )
            efter = (await client.get("/api/leads/produkter", headers=kund)).json()["produkter"]
            assert [(p["namn"], p["nytta"]) for p in efter] == [("Städ", "Rent på en dag."), ("Golvvård", "")]
            assert efter[0]["id"] == lista[0]["id"]
            config = (await client.get("/api/leads/config", headers=kund)).json()
            assert [p["namn"] for p in config["produkter"]] == ["Städ", "Golvvård"]
            assert config["segment"] == [{"bransch": "Kontor", "varfor": "Stora ytor"}]

            # En sparning av något annat rör inte produkterna.
            await client.put("/api/leads/config", headers=kund, json={"autonomy": "draft"})
            assert len((await client.get("/api/leads/produkter", headers=kund)).json()["produkter"]) == 2


@pytest.mark.anyio
async def test_demokontot_laser_sina_produkter():
    async with app.router.lifespan_context(app):
        async with _client() as client:
            await client.put(
                "/api/leads/config", headers=DEMO, json={"produkter": [{"namn": "Demoprodukt", "nytta": "Visas."}]}
            )
            lista = (await client.get("/api/leads/produkter", headers=DEMO)).json()["produkter"]
            assert [p["namn"] for p in lista] == ["Demoprodukt"]


@pytest.mark.anyio
async def test_en_lasning_under_kundbesok_flyttar_inte_listan():
    """Granskningen av P6 (småfynd 1): GET flyttade JSON-listan till tabellen
    också under kundbesök. En läsning som kunden inte gör själv skriver inget."""
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        async with _client() as client:
            svar = await client.post("/api/keys", headers=MASTER, json={"tenant_name": f"Lista {uuid.uuid4().hex[:6]}"})
            kund, tid = {"X-API-Key": svar.json()["api_key"]}, svar.json()["tenant_id"]
            await storage.set_agent_settings(tid, agent_type="leads", settings={
                **await storage.get_agent_settings(tid, agent_type="leads"),
                "produkter": [{"namn": "Golv", "nytta": "Nya golv."}],
            })
            besok = (await client.get("/api/leads/produkter?is_test=true", headers=kund)).json()["produkter"]
            assert [p["namn"] for p in besok] == ["Golv"]
            assert await storage.lista_produkter(tid, med_arkiverade=True) == []
            egen = (await client.get("/api/leads/produkter", headers=kund)).json()["produkter"]
            assert egen[0]["id"] and len(await storage.lista_produkter(tid, med_arkiverade=True)) == 1


@pytest.mark.anyio
async def test_den_gamla_skrivvagen_nekar_ett_blankt_namn_utan_att_spara_halvt():
    """Granskningen av P6 (S6): schemat släppte igenom ett namn av blanksteg,
    inställningarna sparades först och tabellen nekade sedan raden: 500, och
    JSON-listan bar raden som tabellen saknade."""
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        async with _client() as client:
            svar = await client.post("/api/keys", headers=MASTER, json={"tenant_name": f"Blank {uuid.uuid4().hex[:6]}"})
            kund, tid = {"X-API-Key": svar.json()["api_key"]}, svar.json()["tenant_id"]
            await client.put("/api/leads/config", headers=kund, json={"produkter": [{"namn": "Städ", "nytta": ""}]})
            fore = await storage.get_agent_settings(tid, agent_type="leads")
            svar = await client.put(
                "/api/leads/config", headers=kund,
                json={"autonomy": "draft", "produkter": [{"namn": "Golv", "nytta": "Golv."}, {"namn": "   ", "nytta": "Inget namn."}]},
            )
            assert svar.status_code == 422, svar.text
            detalj = svar.json()["detail"]
            assert detalj["code"] and detalj["message"] and detalj["meddelande"] and detalj["message"] != detalj["meddelande"]
            assert await storage.get_agent_settings(tid, agent_type="leads") == fore
            assert [p["namn"] for p in (await client.get("/api/leads/produkter", headers=kund)).json()["produkter"]] == ["Städ"]
