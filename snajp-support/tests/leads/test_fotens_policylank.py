"""Länken till kundens integritetspolicy går att ändra i fotkortet (Anton
2026-12-11): "i ett eget fält i samma meny, så att kunden enkelt kan se att
det är rätt länk även om de döper den till något annat i signaturen."

Samma fält i kundregistret och samma regler som under Inställningar ›
Företaget. Allt prövas innan något skrivs: en fot som inte går att spara
lämnar också länken orörd.
"""

from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.agent.leads_tools import lagstadgad_fot
from app.config import get_settings
from app.main import app

MASTER = {"X-API-Key": get_settings().snajp_master_api_key}
GAMMAL = "https://exempelbolaget.se/integritet"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_policylanken_sparas_provas_och_byts_i_utkasten(monkeypatch):
    monkeypatch.setattr(get_settings(), "publik_bas_url", "https://snajp.se")
    kim = str(uuid.uuid4())

    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            svar = await client.post("/api/keys", headers=MASTER, json={"tenant_name": f"Policy {uuid.uuid4().hex[:6]}"})
            assert svar.status_code == 201, svar.text
            kund, tenant_id = {"X-API-Key": svar.json()["api_key"]}, svar.json()["tenant_id"]
            storage = app.state.storage
            storage.medlemmar[tenant_id] = {kim}
            # Genom kundregistret, som i drift (ett värde direkt på tenantposten hade vunnit i minneslagret).
            await storage.spara_kunduppgifter(tenant_id, policy_url=GAMMAL)
            namn = storage.tenants[tenant_id]["name"]

            async def lanken() -> str:
                return str((await storage.get_tenant(tenant_id)).get("policy_url") or "")

            # Ett utkast som väntar på granskning, med den gamla länken i foten.
            body = await lagstadgad_fot(storage, tenant_id, "anna.andersson@verkstaden.test", "Hej Anna!\n\nVänliga hälsningar,")
            assert GAMMAL in body
            trad_id, meddelande_id = str(uuid.uuid4()), str(uuid.uuid4())
            storage.outreach_threads.setdefault(tenant_id, {})[trad_id] = {
                "id": trad_id, "language_state": "sv", "prospect_email": "anna.andersson@verkstaden.test",
            }
            storage.outreach_messages.setdefault(tenant_id, []).append({
                "id": meddelande_id, "thread_id": trad_id, "direction": "outbound", "sent_at": None, "body": body, "subject": "Hej",
            })
            storage.send_queue.setdefault(tenant_id, []).append({
                "id": str(uuid.uuid4()), "thread_id": trad_id, "scheduled_at": None, "status": "awaiting_review", "gate_checks": {},
            })

            def utkastet() -> str:
                return next(m for m in storage.outreach_messages[tenant_id] if m["id"] == meddelande_id)["body"]

            ingen_egen = {"egen": False}

            # En säljare får inte ändra länken.
            saljare = {**kund, "X-Snajp-User": kim, "X-Snajp-Roll": "saljare"}
            nekad = await client.put("/api/leads/signaturer/fot", headers=saljare, json={**ingen_egen, "policy_url": "https://annan.se/policy"})
            assert nekad.status_code == 403 and await lanken() == GAMMAL

            # Det som inte är en webbadress sparas inte, och felet säger varför på båda språken.
            for ogiltig in ("javascript:alert(1)", "mailto:gdpr@exempelbolaget.se", "inte en adress", "http://192.168.0.1/policy", "ftp://exempelbolaget.se/policy"):
                fel = await client.put("/api/leads/signaturer/fot", headers=kund, json={**ingen_egen, "policy_url": ogiltig})
                assert fel.status_code == 422, ogiltig
                detalj = fel.json()["detail"]
                assert detalj["code"] == "fot_policy_url" and detalj["meddelande"] and detalj["message"]
                assert await lanken() == GAMMAL and utkastet() == body

            # Utan schema läggs https:// till, som under Företaget. Länken byts i foten och i utkastet.
            sparad = await client.put("/api/leads/signaturer/fot", headers=kund, json={**ingen_egen, "policy_url": "  exempelbolaget.se/om-oss/policy  "})
            assert sparad.status_code == 200, sparad.text
            ny = "https://exempelbolaget.se/om-oss/policy"
            data = sparad.json()
            assert await lanken() == ny and data["policy_url_andrad"] is True and data["utkast_uppdaterade"] == 1
            assert data["fotredigering"]["policy_url"] == ny and data["fotredigering"]["egen"] is None
            assert ny in data["fot"]["sv"] and ny in data["fot_standard"]["sv"] and GAMMAL not in data["fot"]["sv"]
            assert ny in utkastet() and GAMMAL not in utkastet()

            # Samma länk igen är ingen ändring.
            igen = await client.put("/api/leads/signaturer/fot", headers=kund, json={**ingen_egen, "policy_url": ny})
            assert igen.status_code == 200 and igen.json()["policy_url_andrad"] is False and igen.json()["utkast_uppdaterade"] == 0

            # En egen fot som inte går att spara lämnar också länken orörd.
            egen = {"egen": True, "text": "Hej från oss", "policytext": "Vår integritetspolicy", "avregistreringstext": "Avregistrera"}
            fel = await client.put("/api/leads/signaturer/fot", headers=kund, json={**egen, "policy_url": "https://exempelbolaget.se/nytt"})
            assert fel.status_code == 422 and fel.json()["detail"]["code"] == "fot_foretagsnamn_saknas"
            assert await lanken() == ny

            # Den egna foten och en ny länk i samma sparning. Länktexten "integritetspolicy" räcker
            # för spärren fast adressen inte säger att det är en policy.
            egen["text"] = f"{namn}\nVi skriver bara till företag."
            bada = await client.put("/api/leads/signaturer/fot", headers=kund, json={**egen, "policy_url": "https://exempelbolaget.se/om-oss"})
            assert bada.status_code == 200, bada.text
            assert await lanken() == "https://exempelbolaget.se/om-oss"
            assert bada.json()["fot"]["sv"].split("\n")[-2] == "Vår integritetspolicy: https://exempelbolaget.se/om-oss"
            assert "Vår integritetspolicy: https://exempelbolaget.se/om-oss" in utkastet()

            # En egen fot kan inte stå utan länk: tömd länk sparas inte så länge den egna foten gäller.
            tom = await client.put("/api/leads/signaturer/fot", headers=kund, json={**egen, "policy_url": ""})
            assert tom.status_code == 422 and tom.json()["detail"]["code"] == "fot_policylank_saknas"
            assert await lanken() == "https://exempelbolaget.se/om-oss"

            # Utan egen fot går länken att ta bort: Snajps fot går då ut utan policyrad.
            borta = await client.put("/api/leads/signaturer/fot", headers=kund, json={**ingen_egen, "policy_url": ""})
            assert borta.status_code == 200, borta.text
            assert await lanken() == "" and borta.json()["fotredigering"]["policy_url"] == ""
            assert "personuppgifter:" not in borta.json()["fot_standard"]["sv"]

            # Utan fältet i anropet rörs länken inte.
            await client.put("/api/leads/signaturer/fot", headers=kund, json={**ingen_egen, "policy_url": ny})
            utan = await client.put("/api/leads/signaturer/fot", headers=kund, json=ingen_egen)
            assert utan.status_code == 200 and await lanken() == ny and utan.json()["policy_url_andrad"] is False
