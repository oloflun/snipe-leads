"""En testkund som får ett möte bekräftat: inget lämnar Snajp (INV-TESTLAGE-001, planen 2026-12-04 del I).

När ett möte bekräftas (leads/moten.py:_bekrafta) händer tre saker som kan nå utåt:
synken till kundens HubSpot eller Pipedrive (leads/crm_synk.py), webhookhändelsen
`meeting.booked` (crm/webhooks.py) och bolaget i CRM:et (crm/fran_lead.py). För en
testkund får bolaget skapas i Snajps eget CRM, men inget anrop går ut. Samma flöde för
en vanlig kund visar att testet faktiskt skulle se anropen.

Det här testet bär att moten.py inte behöver något undantag i
tests/invariants/test_inv_testlage_001.py: synken anropas genom
crm_synk.synka_i_bakgrunden, och spärren sitter i crm_synk.synka_prospekt.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from app import testlage
from app.crm import lagring, webhooks
from app.integrationer import natvakt
from app.leads import crm_synk, moten

from .conftest import ORGNR_A, _kund

pytestmark = pytest.mark.anyio


@pytest.fixture(autouse=True)
def _rent():
    webhooks.nollstall()
    testlage.nollstall()
    yield
    webhooks.nollstall()
    testlage.nollstall()


class Mottagare:
    """Allt som skulle lämna Snajp: kundens webhookserver."""

    def __init__(self) -> None:
        self.anrop: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.anrop.append(request)
        return httpx.Response(200, json={"ok": True})


@pytest.fixture
def mottagare(monkeypatch) -> Mottagare:
    m = Mottagare()

    async def dns(vard: str, port: int) -> list[str]:
        return ["93.184.216.34"]

    monkeypatch.setattr(natvakt, "upplos", dns)
    monkeypatch.setattr(natvakt, "inre_transport", lambda: httpx.MockTransport(m))
    return m


async def _bekrafta_mote(storage, tenant_id: str) -> dict:
    """Kunden har en CRM-synk mot HubSpot och en webhook för meeting.booked; ett lead får ett möte bekräftat."""
    await storage.set_agent_settings(tenant_id, agent_type="leads",
                                     settings={"crm_synk": {"leverantor": "hubspot", "integration_id": "i1"}})
    await webhooks.skapa(storage, tenant_id, url="https://mottagare.test/h", handelser=["meeting.booked"])
    p = await storage.create_prospect(tenant_id, company_name="Byggarna AB", contact_email="vd@byggarna.se", contact_name="Bo Ek")
    await storage.update_prospect(tenant_id, p["id"], orgnr=ORGNR_A)
    trad = await storage.ensure_outreach_thread(tenant_id, prospect_id=p["id"])
    trad = await storage.get_outreach_thread(tenant_id, trad["id"])
    start = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=2)
    with patch("app.notifications.kundnotis.skicka_kundnotis", new=AsyncMock(return_value=1)):
        mote = await moten.bekrafta_manuellt(storage, tenant_id, thread=trad, start=start)
        # Synken går i bakgrunden: låt den köra klart.
        for _ in range(5):
            await asyncio.sleep(0)
    await webhooks.kor_varv(storage, alla=True)
    return mote


@pytest.mark.parametrize("testkund", [True, False], ids=["testkund", "vanlig_kund"])
async def test_ett_bekraftat_mote_hos_en_testkund_lamnar_aldrig_snajp(app, storage, mottagare, testkund):
    kund = await _kund(app, "testkund-mote" if testkund else "vanlig-mote", "Prov AB")
    hubspot = AsyncMock()
    with patch.object(crm_synk, "_hubspot", hubspot), patch.object(crm_synk, "_pipedrive", AsyncMock()) as pipedrive, \
         patch.object(crm_synk.integrationer, "hamta", AsyncMock(return_value={"id": "i1"})), \
         patch.object(crm_synk.integrationer, "dekryptera_hemligheter", lambda rad: {"api_key": "nyckel"}):
        mote = await _bekrafta_mote(storage, kund.id)

    # Bolaget och affären i Snajps eget CRM skapas i båda fallen.
    assert mote["lage"] == "bekraftad" and mote["crm_bolag_id"] and mote["crm_affar_id"]
    leveranser = [r for r in lagring._minne(storage, "crm_webhook_leveranser").values() if r["tenant_id"] == kund.id]
    assert [r["handelsetyp"] for r in leveranser] == ["meeting.booked"]
    pipedrive.assert_not_awaited()
    if testkund:
        # Inget anrop till HubSpot, inget till webhookens adress: leveransen står som stoppad i loggen.
        hubspot.assert_not_awaited()
        assert mottagare.anrop == []
        assert leveranser[0]["status"] == "misslyckad" and leveranser[0]["fel"] == testlage.WEBHOOK_SKAL
    else:
        # Kontrollen: hos en vanlig kund går båda ut, så testet ovan skulle ha sett dem.
        hubspot.assert_awaited_once()
        assert len(mottagare.anrop) == 1 and leveranser[0]["status"] == "levererad"
