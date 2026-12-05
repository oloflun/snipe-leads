"""Skickat från (P2 steg 10): leadets historik säger vilken avsändare varje
utgående mejl gick med, och vart svaret går.

Avsändaren sparas på meddelandet när det skickas (migration 186:
`fran_adress`, `fran_namn`, `svar_till`). Historiken visar den som den
sparades, inte som inställningarna står i dag: ett mejl som gick från
Snajp-adressen förra veckan ska inte se ut att ha gått från den egna domänen
för att kunden bytt sedan dess. Ett mejl från före migrationen har ingen
avsändare sparad och visar ingen.
"""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import get_settings
from app.leads import avsandare
from app.main import app

DEMO = {"X-API-Key": get_settings().snajp_demo_api_key}
TENANT = "00000000-0000-4000-a000-000000000001"

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def _doman(monkeypatch):
    monkeypatch.setenv("SNAJP_AVSANDARDOMAN", "utskick.exempel.test")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


async def _skickat(storage, prospect_id: str, amne: str, nar: str, avs: dict | None) -> None:
    trad = await storage.ensure_outreach_thread(TENANT, prospect_id=prospect_id)
    ut = await storage.queue_outreach_message(
        TENANT, thread_id=trad["id"], subject=amne, body="Hej", humanizer_variant="a", scheduled_at=None
    )
    await storage.mark_outreach_message_sent(TENANT, ut["message"]["id"], nar, avsandare=avs)


def test_skickat_fran_ur_meddelandet():
    assert avsandare.skickat_fran({"fran_adress": None}) is None
    assert avsandare.skickat_fran({}) is None
    direkt = avsandare.skickat_fran(
        {"fran_adress": "hej@exempelbolaget.test", "fran_namn": "Exempelbolaget AB", "svar_till": "kim@exempelbolaget.test"}
    )
    assert direkt == {
        "adress": "hej@exempelbolaget.test", "namn": "Exempelbolaget AB",
        "svar_till": "kim@exempelbolaget.test", "svar_via_snajp": False,
    }
    # Svarsadressen med kod ligger på Snajps svarsdomän: ytan säger att Snajp tar emot svaret, inte koden.
    via = avsandare.skickat_fran(
        {"fran_adress": "exempelbolaget@utskick.exempel.test", "fran_namn": "", "svar_till": "r-abc123@svar.utskick.exempel.test"}
    )
    assert via == {"adress": "exempelbolaget@utskick.exempel.test", "namn": None, "svar_till": None, "svar_via_snajp": True}
    # Samma adress som avsändaren är ingen egen svarsadress.
    samma = avsandare.skickat_fran({"fran_adress": "hej@exempelbolaget.test", "svar_till": "Hej@Exempelbolaget.test"})
    assert samma["svar_till"] is None and samma["svar_via_snajp"] is False


async def test_historiken_visar_avsandaren_pa_varje_utgaende_mejl():
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        p = await storage.create_prospect(TENANT, company_name="Exempelbolaget AB", origin="manual")
        await _skickat(storage, p["id"], "Före migrationen", "2026-11-01T09:00:00+00:00", None)
        await _skickat(
            storage, p["id"], "Från Snajp-adressen", "2026-12-01T09:00:00+00:00",
            {"fran_adress": "exempelbolaget@utskick.exempel.test", "fran_namn": "Exempelbolaget AB",
             "svar_till": "kim@exempelbolaget.test", "leverantor_id": "prov-1"},
        )
        await storage.record_inbound_reply(TENANT, thread_id=(await storage.find_outreach_thread(TENANT, prospect_id=p["id"]))["id"], body="Gärna.")

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            svar = await client.get(f"/api/leads/prospects/{p['id']}/tidslinje", headers=DEMO)
        assert svar.status_code == 200, svar.text
        ut = {h["rubrik"]: h for h in svar.json()["handelser"] if h["typ"] == "mejl_ut"}
        assert ut["Från Snajp-adressen"]["fran"] == {
            "adress": "exempelbolaget@utskick.exempel.test", "namn": "Exempelbolaget AB",
            "svar_till": "kim@exempelbolaget.test", "svar_via_snajp": False,
        }
        # Ingen avsändare sparad: ingenting visas, hellre än dagens inställning.
        assert ut["Före migrationen"]["fran"] is None
        # Leverantörens id är för felsökning hos Snajp och lämnar aldrig API:t.
        assert "prov-1" not in svar.text
        # Bara utgående mejl bär avsändaren.
        assert all("fran" not in h or h["fran"] is None for h in svar.json()["handelser"] if h["typ"] != "mejl_ut")
