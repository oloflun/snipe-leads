"""Kundens egen fot gäller bara så länge den håller mot sändspärren.

Foten prövas när den sparas. Men namnet och policylänken går också att ändra
under Inställningar › Företaget, förbi fotkortet. En egen fot som spärren då
skulle stoppa går inte ut: Snajps fot gör det, och fotkortet säger varför, med
kundens sparade text kvar i fälten så att den går att rätta.
"""

from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.agent.leads_tools import lagstadgad_fot
from app.config import get_settings
from app.leads import egen_fot
from app.main import app

MASTER = {"X-API-Key": get_settings().snajp_master_api_key}
EGEN = {"text": "Exempelbolaget AB", "policytext": "Läs mer här", "avregistreringstext": "Avregistrera"}
INST = {"fot_egen": EGEN}


@pytest.fixture
def anyio_backend():
    return "asyncio"


def test_skalen_var_for_sig():
    galler = dict(foretagsnamn="Exempelbolaget AB", policy_url="https://exempelbolaget.se/privacy")
    assert egen_fot.gallande(INST, **galler) == (EGEN, None)
    # Ingen egen fot alls är inget skäl: Snajps fot är då bara det som gäller.
    assert egen_fot.gallande({}, **galler) == (None, None)
    assert egen_fot.gallande({"fot_egen": {"text": "x"}}, **galler) == (None, None)
    assert egen_fot.gallande(INST, foretagsnamn="Exempelbolaget AB", policy_url=" ") == (None, "policylank")
    assert egen_fot.gallande(INST, foretagsnamn="Nya Namnet AB", policy_url="https://exempelbolaget.se/privacy") == (None, "foretagsnamn")
    # "Läs mer här" bars av adressen. Byts adressen till en som inte säger att det är en policy håller raden inte.
    assert egen_fot.gallande(INST, foretagsnamn="Exempelbolaget AB", policy_url="https://exempelbolaget.se/om-oss") == (None, "policytext")


@pytest.mark.anyio
async def test_en_lank_som_byts_under_foretaget_tar_den_egna_foten_ur_bruk_och_kortet_sager_varfor(monkeypatch):
    monkeypatch.setattr(get_settings(), "publik_bas_url", "https://snajp.se")

    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            svar = await client.post("/api/keys", headers=MASTER, json={"tenant_name": f"Gallande {uuid.uuid4().hex[:6]}"})
            assert svar.status_code == 201, svar.text
            kund, tenant_id = {"X-API-Key": svar.json()["api_key"]}, svar.json()["tenant_id"]
            storage = app.state.storage
            await storage.spara_kunduppgifter(tenant_id, policy_url="https://exempelbolaget.se/privacy")
            namn = storage.tenants[tenant_id]["name"]

            egen = {"egen": True, "text": namn, "policytext": "Läs mer här", "avregistreringstext": "Avregistrera"}
            sparad = await client.put("/api/leads/signaturer/fot", headers=kund, json=egen)
            assert sparad.status_code == 200, sparad.text
            assert sparad.json()["fotredigering"]["egen_ur_bruk"] is None and sparad.json()["fot_minimal"] is True
            text = await lagstadgad_fot(storage, tenant_id, "anna.andersson@bolaget.se", "Hej!")
            assert "Läs mer här: https://exempelbolaget.se/privacy" in text

            # Länken byts under Företaget, förbi fotkortet, till en adress som inte säger att det är en policy.
            bytt = await client.put("/api/kunduppgifter", headers=kund, json={"policy_url": "https://exempelbolaget.se/om-oss"})
            assert bytt.status_code == 200, bytt.text

            # Snajps fot går ut (den bär ordet personuppgifter, som spärren känner igen) ...
            text = await lagstadgad_fot(storage, tenant_id, "anna.andersson@bolaget.se", "Hej!")
            assert "Läs mer här" not in text and "personuppgifter: https://exempelbolaget.se/om-oss" in text
            # ... och kortet säger varför, med kundens text kvar i fälten.
            vy = (await client.get("/api/leads/signaturer", headers=kund)).json()
            red = vy["fotredigering"]
            assert red["egen_ur_bruk"] == "policytext" and red["egen"]["policytext"] == "Läs mer här"
            assert vy["fot_minimal"] is False and "personuppgiftsansvarig" in vy["fot"]["sv"]
            assert vy["fot"] == vy["fot_standard"]

            # Kunden rättar länktexten i kortet: foten gäller igen.
            rattad = await client.put("/api/leads/signaturer/fot", headers=kund, json={**egen, "policytext": "Vår integritetspolicy"})
            assert rattad.status_code == 200, rattad.text
            assert rattad.json()["fotredigering"]["egen_ur_bruk"] is None
            assert rattad.json()["fot"]["sv"].split("\n")[-2] == "Vår integritetspolicy: https://exempelbolaget.se/om-oss"

            # Länken tas bort under Företaget: den egna foten kan inte gälla utan den.
            await client.put("/api/kunduppgifter", headers=kund, json={"policy_url": ""})
            vy = (await client.get("/api/leads/signaturer", headers=kund)).json()
            assert vy["fotredigering"]["egen_ur_bruk"] == "policylank" and vy["fotredigering"]["policy_url"] == ""
