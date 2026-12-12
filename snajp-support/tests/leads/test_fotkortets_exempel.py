"""Exemplet med stycket till namngivna personer syns också hos en kund med den korta foten.

Antons fråga 2026-12-12: hos Buddy i development, som har den korta foten, visade
fotkortet ett enda exempel utan stycket, och förklaringen "Varför behövs det här?"
stod under det. Signaturvyn lämnar därför alltid Snajps hela fot (`fot_fullstandig`),
vad kunden än har valt.
"""

from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import get_settings
from app.main import app

MASTER = {"X-API-Key": get_settings().snajp_master_api_key}
POLICY = "https://exempelbolaget.se/integritetspolicy"
STYCKET = "personuppgiftsansvarig"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_den_hela_foten_lamnas_vad_kunden_an_har_valt(monkeypatch):
    monkeypatch.setattr(get_settings(), "publik_bas_url", "https://snajp.se")

    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            svar = await client.post("/api/keys", headers=MASTER, json={"tenant_name": f"Exempel {uuid.uuid4().hex[:6]}"})
            assert svar.status_code == 201, svar.text
            kund, tenant_id = {"X-API-Key": svar.json()["api_key"]}, svar.json()["tenant_id"]
            storage = app.state.storage
            await storage.spara_kunduppgifter(tenant_id, policy_url=POLICY)
            namn = storage.tenants[tenant_id]["name"]

            # Snajps fot: den hela är samma som den till en namngiven person.
            vy = (await client.get("/api/leads/signaturer", headers=kund)).json()
            hel = vy["fot_fullstandig"]
            assert hel == vy["fot_standard"] and STYCKET in hel["sv"] and hel["en"].endswith("?l=en")
            assert STYCKET not in vy["fot_standard_funktion"]["sv"]

            # Den korta foten: samma rader till alla adresser, och den hela står kvar som exempel.
            storage.agent_settings[(tenant_id, "leads")] = {"fot_form": "minimal"}
            kort = (await client.get("/api/leads/signaturer", headers=kund)).json()
            assert kort["fot_minimal"] is True
            assert kort["fot"] == kort["fot_standard"] == kort["fot_standard_funktion"]
            assert STYCKET not in kort["fot"]["sv"] and len(kort["fot"]["sv"].split("\n")) == 4
            assert kort["fot_fullstandig"] == hel

            # En egen fot: den hela är fortfarande Snajps, inte kundens.
            egen = {"egen": True, "text": namn, "policytext": "Integritetspolicy", "avregistreringstext": "Avregistrera"}
            sparad = await client.put("/api/leads/signaturer/fot", headers=kund, json=egen)
            assert sparad.status_code == 200, sparad.text
            assert sparad.json()["fot"]["sv"].split("\n")[-2] == f"Integritetspolicy: {POLICY}"
            assert sparad.json()["fot_fullstandig"] == hel
