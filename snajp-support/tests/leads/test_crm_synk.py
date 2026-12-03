"""Envägssynken till kundens HubSpot eller Pipedrive (app/leads/crm_synk.py).

Saknade test före verifieringen 2026-12-03 (docs/crm/KOPPLINGAR-VERIFIERING-2026-12-03.md).
Inga riktiga anrop: varje förfrågan besvaras av en httpx.MockTransport, och
testerna prövar det som går att pröva utan leverantören: adresserna, rubrikerna,
kropparnas form och att nyckeln aldrig hamnar i loggen.

Felet som hittades: Pipedrive tar nyckeln som `api_token` i adressen, och httpx
loggar varje förfrågans adress på INFO-nivå ("HTTP Request: GET https://…?api_token=…").
Rotloggaren står på INFO i drift (app/sparning.py), så nyckeln skrevs i
Railways logg vid varje synk.
"""

from __future__ import annotations

import json
import logging

import httpx
import pytest

from app.leads import crm_synk
from app.sparning import installera_loggning

NYCKEL = "pd-hemlig-nyckel-0123456789"
PROSPEKT = {"id": "p1", "company_name": "Exempel AB", "website": "https://www.exempel.test/om", "contact_phone": "08-123"}


def _klient(hanterare) -> tuple[httpx.AsyncClient, list[httpx.Request]]:
    mottagna: list[httpx.Request] = []

    def inre(request: httpx.Request) -> httpx.Response:
        mottagna.append(request)
        return hanterare(request)

    return httpx.AsyncClient(transport=httpx.MockTransport(inre)), mottagna


def _pipedrive(request: httpx.Request) -> httpx.Response:
    if request.url.path.endswith("/organizations/search"):
        return httpx.Response(200, json={"data": {"items": [{"item": {"id": 42}}]}})
    return httpx.Response(200, json={"data": {"id": 42}})


@pytest.mark.anyio
async def test_pipedrive_nyckeln_hamnar_aldrig_i_loggen(caplog):
    installera_loggning(logging.INFO)
    caplog.set_level(logging.INFO, logger="httpx")
    klient, mottagna = _klient(_pipedrive)
    async with klient:
        await crm_synk._pipedrive(klient, NYCKEL, PROSPEKT, "Snipra: status")
    assert mottagna, "inga anrop gjordes"
    assert "HTTP Request" in caplog.text, "httpx loggade inte förfrågan; testet prövar då ingenting"
    assert NYCKEL not in caplog.text


@pytest.mark.anyio
async def test_pipedrive_anropen_har_pipedrives_form():
    klient, mottagna = _klient(_pipedrive)
    async with klient:
        await crm_synk._pipedrive(klient, NYCKEL, PROSPEKT, "Snipra: status")
    sok, uppdatera, notis = mottagna
    assert (sok.method, sok.url.path) == ("GET", "/v1/organizations/search")
    assert sok.url.params["term"] == "Exempel AB" and sok.url.params["exact_match"] == "true"
    assert (uppdatera.method, uppdatera.url.path) == ("PUT", "/v1/organizations/42")
    assert (notis.method, notis.url.path) == ("POST", "/v1/notes")
    assert json.loads(notis.content) == {"content": "Snipra: status", "org_id": 42}
    assert all(r.url.host == "api.pipedrive.com" for r in mottagna)


@pytest.mark.anyio
async def test_hubspot_anropen_har_hubspots_form():
    def hubspot(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/search"):
            return httpx.Response(200, json={"results": []})
        return httpx.Response(201, json={"id": "7"})

    klient, mottagna = _klient(hubspot)
    async with klient:
        await crm_synk._hubspot(klient, "pat-na1-hemlig", PROSPEKT, "Snipra: status")
    sok, skapa, notis = mottagna
    assert all(r.headers["authorization"] == "Bearer pat-na1-hemlig" for r in mottagna)
    assert all("pat-na1-hemlig" not in str(r.url) for r in mottagna)
    assert (sok.method, sok.url.path) == ("POST", "/crm/v3/objects/companies/search")
    assert (skapa.method, skapa.url.path) == ("POST", "/crm/v3/objects/companies")
    assert json.loads(skapa.content)["properties"] == {"name": "Exempel AB", "domain": "exempel.test", "phone": "08-123"}
    kropp = json.loads(notis.content)
    assert notis.url.path == "/crm/v3/objects/notes"
    # Anteckning till bolag är HubSpots fördefinierade association 190.
    assert kropp["associations"][0]["to"] == {"id": "7"}
    assert kropp["associations"][0]["types"][0] == {"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": 190}


@pytest.mark.anyio
async def test_leverantorens_fel_faller_aldrig_kundens_klick_och_loggar_inte_nyckeln(caplog, monkeypatch):
    """synka_prospekt kastar aldrig, och felraden bär bara feltypen."""

    class Lager:
        async def get_agent_settings(self, tenant_id, agent_type):
            return {"crm_synk": {"leverantor": "pipedrive", "integration_id": "i1"}}

    async def ej_testlage(storage, tenant_id):
        return False

    async def hamta(storage, tenant_id, integration_id):
        return {"id": integration_id}

    from app import testlage

    monkeypatch.setattr(testlage, "ar_testlage", ej_testlage)
    monkeypatch.setattr(crm_synk.integrationer, "hamta", hamta)
    monkeypatch.setattr(crm_synk.integrationer, "dekryptera_hemligheter", lambda rad: {"api_key": NYCKEL})
    monkeypatch.setattr(
        crm_synk.httpx,
        "AsyncClient",
        lambda **kw: httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(401, json={"success": False}))),
    )
    installera_loggning(logging.INFO)
    caplog.set_level(logging.INFO)
    await crm_synk.synka_prospekt(Lager(), "t1", PROSPEKT, handelse="status")
    assert "CRM-synk till pipedrive misslyckades" in caplog.text
    assert NYCKEL not in caplog.text
