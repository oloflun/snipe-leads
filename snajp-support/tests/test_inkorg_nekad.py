"""Bildfynd B8 (granskningen av P2 2026-12-05): en inkorg vars senaste hämtning
nekades stod som "Kopplad" med grön prick, bredvid det röda felet. Läget kom
bara ur `kan_synka` (det finns en nyckel), inte ur hur hämtningen gick.

Backenden säger nu själv om inkorgen behöver kopplas om: när mejlservern nekade
inloggningen (IMAP4.error, fel lösenord eller utgången token). Ett nätfel eller
en server som inte svarar är inget omkopplingsfall.
"""
import imaplib

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import get_settings
from app.email_pipeline import poller
from app.email_pipeline.connectors import imap as imap_connector
from app.main import app

settings = get_settings()
DEMO = {"X-API-Key": settings.snajp_demo_api_key}


@pytest.fixture
def anyio_backend():
    return "asyncio"


def test_nekad_inloggning_kanns_igen_men_inte_ett_natfel():
    assert imap_connector.ar_nekad(f"{imap_connector.NEKAD}: [AUTHENTICATIONFAILED] Invalid credentials")
    assert not imap_connector.ar_nekad("IMAP-hämtning misslyckades: timed out")
    assert not imap_connector.ar_nekad(None)
    assert not imap_connector.ar_nekad("")


@pytest.mark.anyio
async def test_hamtningens_fel_bar_markeringen_nar_servern_nekar(monkeypatch):
    def nekar(*_a, **_k):
        raise imaplib.IMAP4.error("[AUTHENTICATIONFAILED] Invalid credentials")

    def tyst(*_a, **_k):
        raise TimeoutError("timed out")

    monkeypatch.setattr(imap_connector, "_fetch_sync", nekar)
    _, fel = await imap_connector.fetch_new("imap.test", "a@b.test", "x")
    assert imap_connector.ar_nekad(fel)

    monkeypatch.setattr(imap_connector, "_fetch_sync", tyst)
    _, fel = await imap_connector.fetch_new("imap.test", "a@b.test", "x")
    assert fel and not imap_connector.ar_nekad(fel)


@pytest.mark.anyio
async def test_listan_sager_att_en_nekad_inkorg_behover_kopplas_om(monkeypatch):
    async def ok_inloggning(host, user, password):
        return None

    monkeypatch.setattr(imap_connector, "prova_inloggning", ok_inloggning)
    monkeypatch.setattr(poller, "_mx_hostar", lambda doman: [])

    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            svar = await client.post(
                "/api/inbox/mailboxes",
                headers=DEMO,
                json={"address": "order.nekad@gmail.com", "app_losenord": "abcd efgh ijkl mnop"},
            )
            assert svar.status_code == 200, svar.text
            inkorg = svar.json()["mailbox"]
            storage = app.state.storage
            tenant = None
            for t in await storage.list_tenants():
                if any(m["id"] == inkorg["id"] for m in await storage.list_mailboxes(t["id"])):
                    tenant = t["id"]
            assert tenant

            async def rad():
                lista = (await client.get("/api/inbox/mailboxes", headers=DEMO)).json()["mailboxes"]
                return next(m for m in lista if m["id"] == inkorg["id"])

            assert (await rad())["behover_kopplas_om"] is False

            await storage.touch_mailbox_sync(tenant, inkorg["id"], last_error=f"{imap_connector.NEKAD}: [AUTHENTICATIONFAILED]")
            r = await rad()
            assert r["kan_synka"] is True
            assert r["behover_kopplas_om"] is True

            # Ett nätfel är inget omkopplingsfall.
            await storage.touch_mailbox_sync(tenant, inkorg["id"], last_error="IMAP-hämtning misslyckades: timed out")
            assert (await rad())["behover_kopplas_om"] is False

            # En lyckad hämtning nollar felet och läget.
            await storage.touch_mailbox_sync(tenant, inkorg["id"], last_error=None)
            assert (await rad())["behover_kopplas_om"] is False

            await client.delete(f"/api/inbox/mailboxes/{inkorg['id']}", headers=DEMO)
