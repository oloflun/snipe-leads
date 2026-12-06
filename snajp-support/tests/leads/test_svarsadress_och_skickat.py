"""Svaren ska nå Leads › Inkorg, och det som skickats ska synas i Skickat
(Sebbe 2026-10-07).

Utskicken gick från plattformens adress utan Reply-To, så prospektets svar
hamnade aldrig i kundens synkade brevlåda — den Leads › Inkorg läser. Nu bär
utskicket kundens brevlåda (leads-brevlådan först) som Reply-To, bolaget blir
Kontaktat när mejlet gått ut, och GET /api/leads/skickat listar mejlen."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import DEFAULT_TENANT_ID, get_settings
from app.leads.scheduler import skicka_godkant
from app.main import app
from app.storage.memory import MemoryStorage
from tests.leads.test_scheduler import TENANT, WITHIN_WINDOW_UTC, _seed

pytestmark = pytest.mark.anyio
DEMO = {"X-API-Key": get_settings().snajp_demo_api_key}


@pytest.fixture
def anyio_backend():
    return "asyncio"


class _ResendLik:
    """Tar emot avsändarparametrarna, som ResendMailer."""

    def __init__(self) -> None:
        self.sent: list[dict] = []

    async def send(self, *, to, subject, body, html=None, from_email=None, from_name=None, reply_to=None, **_):
        self.sent.append({"to": to, "reply_to": reply_to, "from_email": from_email})


async def _godkant_utkast(storage: MemoryStorage) -> tuple[str, str]:
    item_id, thread_id, _ = _seed(storage, autonomy="draft", scheduled_at=WITHIN_WINDOW_UTC)
    storage.outreach_messages[TENANT] = [m for m in storage.outreach_messages[TENANT] if m["thread_id"] != "historik"]
    storage.send_queue[TENANT][-1]["status"] = "awaiting_review"
    prospekt = await storage.create_prospect(TENANT, company_name="Svarsbolaget AB", contact_email="info@example.se")
    storage.outreach_threads[TENANT][thread_id]["prospect_id"] = prospekt["id"]
    return item_id, prospekt["id"]


async def test_reply_to_ar_leadsbrevladan_och_bolaget_blir_kontaktat():
    storage, provider = MemoryStorage(), _ResendLik()
    await storage.upsert_mailbox(TENANT, provider="imap", address="support@kund.se", syfte="support")
    await storage.upsert_mailbox(TENANT, provider="imap", address="leads@kund.se", syfte="leads")
    item_id, prospect_id = await _godkant_utkast(storage)

    utfall, _ = await skicka_godkant(storage, TENANT, item_id, provider, now=WITHIN_WINDOW_UTC)

    assert utfall == "sent"
    assert provider.sent[0]["reply_to"] == "leads@kund.se"
    assert (await storage.get_prospect(TENANT, prospect_id))["status"] == "contacted"


async def test_utan_brevlada_gar_svaret_till_vidareadressen():
    """Sedan P2 har varje utskick en svarsväg: utan kopplad inkorg går svaret
    till adressen kunden angett (här testsvitens, se conftest). Utan både
    inkorg och adress stoppas utskicket (tests/leads/test_avsandare_utskick.py)."""
    storage, provider = MemoryStorage(), _ResendLik()
    item_id, _ = await _godkant_utkast(storage)
    await skicka_godkant(storage, TENANT, item_id, provider, now=WITHIN_WINDOW_UTC)
    assert provider.sent[0]["reply_to"] == "svar@utskick.test"


async def test_svarat_bolag_flyttas_inte_tillbaka_till_kontaktad():
    storage, provider = MemoryStorage(), _ResendLik()
    item_id, prospect_id = await _godkant_utkast(storage)
    await storage.update_prospect(TENANT, prospect_id, status="replied")
    await skicka_godkant(storage, TENANT, item_id, provider, now=WITHIN_WINDOW_UTC)
    assert (await storage.get_prospect(TENANT, prospect_id))["status"] == "replied"


async def test_skickat_listar_skickade_mejl_med_bolag():
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        prospekt = await storage.create_prospect(
            DEFAULT_TENANT_ID, company_name="Skickatbolaget AB", contact_email="info@skickat.se"
        )
        trad = await storage.ensure_outreach_thread(DEFAULT_TENANT_ID, prospect_id=prospekt["id"])
        koat = await storage.queue_outreach_message(
            DEFAULT_TENANT_ID, thread_id=trad["id"], subject="Nya kontoret", body="Hej!\n\nText.",
            humanizer_variant="x", scheduled_at=WITHIN_WINDOW_UTC, status="awaiting_review",
        )
        # Ett utkast som inte skickats än ska inte synas.
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            fore = (await client.get("/api/leads/skickat", headers=DEMO)).json()["skickat"]
            assert all(r["company_name"] != "Skickatbolaget AB" for r in fore)

            await storage.mark_outreach_message_sent(DEFAULT_TENANT_ID, koat["message"]["id"], WITHIN_WINDOW_UTC)
            rader = (await client.get("/api/leads/skickat", headers=DEMO)).json()["skickat"]
            rad = next(r for r in rader if r["company_name"] == "Skickatbolaget AB")
            assert rad["subject"] == "Nya kontoret" and rad["body"].startswith("Hej!")
            assert rad["prospect_email"] == "info@skickat.se" and rad["prospect_id"] == prospekt["id"]
            assert rad["svarat"] is False


async def test_svarat_utskick_bar_hela_konversationen():
    """Svarat visade bara utskicket (Sebbe 2026-11-02): "man ska se hela
    konversationen". En rad vars tråd fått svar bär trådens skickade och
    inkomna mejl, äldst först; ett osänt utkast i tråden hör inte till samtalet."""
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        prospekt = await storage.create_prospect(
            DEFAULT_TENANT_ID, company_name="Svarade AB", contact_email="info@svarade.se"
        )
        trad = await storage.ensure_outreach_thread(DEFAULT_TENANT_ID, prospect_id=prospekt["id"])
        koat = await storage.queue_outreach_message(
            DEFAULT_TENANT_ID, thread_id=trad["id"], subject="Kundfrågorna", body="Hej!\n\nVårt erbjudande.",
            humanizer_variant="x", scheduled_at=WITHIN_WINDOW_UTC, status="awaiting_review",
        )
        await storage.mark_outreach_message_sent(DEFAULT_TENANT_ID, koat["message"]["id"], WITHIN_WINDOW_UTC)
        await storage.record_inbound_reply(DEFAULT_TENANT_ID, thread_id=trad["id"], body="Låter intressant, ring mig.")
        await storage.queue_outreach_message(
            DEFAULT_TENANT_ID, thread_id=trad["id"], subject="Svar", body="Ett svarsutkast som väntar.",
            humanizer_variant="x", scheduled_at=WITHIN_WINDOW_UTC, status="awaiting_review",
        )
        tyst = await storage.create_prospect(DEFAULT_TENANT_ID, company_name="Tysta AB", contact_email="info@tysta.se")
        tyst_trad = await storage.ensure_outreach_thread(DEFAULT_TENANT_ID, prospect_id=tyst["id"])
        tyst_koat = await storage.queue_outreach_message(
            DEFAULT_TENANT_ID, thread_id=tyst_trad["id"], subject="Hej", body="Hej!",
            humanizer_variant="x", scheduled_at=WITHIN_WINDOW_UTC, status="awaiting_review",
        )
        await storage.mark_outreach_message_sent(DEFAULT_TENANT_ID, tyst_koat["message"]["id"], WITHIN_WINDOW_UTC)

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            rader = (await client.get("/api/leads/skickat", headers=DEMO)).json()["skickat"]

        rad = next(r for r in rader if r["company_name"] == "Svarade AB")
        assert rad["svarat"] is True
        assert [(m["direction"], m["body"]) for m in rad["konversation"]] == [
            ("outbound", "Hej!\n\nVårt erbjudande."),
            ("inbound", "Låter intressant, ring mig."),
        ]
        assert rad["konversation"][0]["subject"] == "Kundfrågorna" and rad["konversation"][1]["sent_at"]
        assert "konversation" not in next(r for r in rader if r["company_name"] == "Tysta AB")


async def test_godkant_som_vantar_pa_sandfonstret_star_overst_i_skickat():
    """Godkänn och skicka efter 16:00 ger ett godkänt utkast som går ut nästa
    vardag 08:00. Det ska synas i Skickat direkt, märkt schemalagt med tiden
    (Sebbe 2026-10-08) — inte försvinna ur Iris-listan till ingenstans."""
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        prospekt = await storage.create_prospect(
            DEFAULT_TENANT_ID, company_name="Kvällsgodkänt AB", contact_email="info@kvall.se"
        )
        trad = await storage.ensure_outreach_thread(DEFAULT_TENANT_ID, prospect_id=prospekt["id"])
        koat = await storage.queue_outreach_message(
            DEFAULT_TENANT_ID, thread_id=trad["id"], subject="Er nya hall", body="Hej!\n\nText.",
            humanizer_variant="x", scheduled_at=WITHIN_WINDOW_UTC, status="awaiting_review",
        )
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            fore = (await client.get("/api/leads/skickat", headers=DEMO)).json()["skickat"]
            assert all(r["company_name"] != "Kvällsgodkänt AB" for r in fore), "ett väntande utkast är inte skickat"

            post = next(q for q in storage.send_queue[DEFAULT_TENANT_ID] if q["id"] == koat["queue_item"]["id"])
            post["status"] = "queued"
            post["gate_checks"] = {"approved_by": "human"}
            rader = (await client.get("/api/leads/skickat", headers=DEMO)).json()["skickat"]
            rad = next(r for r in rader if r["company_name"] == "Kvällsgodkänt AB")
            assert rad["schemalagt"] is True and rad["sent_at"] is None and rad["skickas_tidigast"]
            assert rad["subject"] == "Er nya hall" and rad["prospect_id"] == prospekt["id"]
            assert rader[0]["schemalagt"] is True, "de schemalagda står överst"

            await storage.mark_outreach_message_sent(DEFAULT_TENANT_ID, koat["message"]["id"], WITHIN_WINDOW_UTC)
            post["status"] = "sent"
            rader = (await client.get("/api/leads/skickat", headers=DEMO)).json()["skickat"]
            egna = [r for r in rader if r["company_name"] == "Kvällsgodkänt AB"]
            assert len(egna) == 1 and egna[0]["schemalagt"] is False and egna[0]["sent_at"]


async def test_schemalagt_syns_aven_bakom_tusen_nyare_prospekt():
    """Skickas snart slog bara upp de 1000 nyaste prospekten (main 2026-10-20:
    en flytt på 492 leads gömde 85 av 234 godkända mejl). Ett schemalagt
    utskick ska synas oavsett hur många leads som kommit in efter det.

    Sändtiden ligger i FRAMTIDEN med flit: appens lifespan startar
    run_godkand_sandare, och med WITHIN_WINDOW_UTC (förfluten tid) hann dess
    uppstartstick processa posten — send_guard sa blocked — medan de tusen
    prospekten skapades. Testet föll då på kapplöpning, inte på uppslaget
    (rött i CI för c413250 och 6f7b135, grönt däremellan). En icke förfallen
    post rör sändaren aldrig (list_due_send_queue), och det är precis
    "schemalagt, inte skickat än" som testet handlar om."""
    from datetime import datetime, timedelta, timezone

    om_en_vecka = datetime.now(timezone.utc) + timedelta(days=7)
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        gammal = await storage.create_prospect(DEFAULT_TENANT_ID, company_name="Äldst AB", contact_email="info@aldst.se")
        trad = await storage.ensure_outreach_thread(DEFAULT_TENANT_ID, prospect_id=gammal["id"])
        koat = await storage.queue_outreach_message(
            DEFAULT_TENANT_ID, thread_id=trad["id"], subject="Ämne", body="Hej!\n\nText.",
            humanizer_variant="x", scheduled_at=om_en_vecka, status="queued",
        )
        post = next(q for q in storage.send_queue[DEFAULT_TENANT_ID] if q["id"] == koat["queue_item"]["id"])
        post["gate_checks"] = {"approved_by": "human"}
        for i in range(1000):
            await storage.create_prospect(DEFAULT_TENANT_ID, company_name=f"Nyare {i} AB")
        # Äldst på riktigt, inte bara först inlagd (samma mikrosekund ger lika tider).
        next(p for p in storage.prospects[DEFAULT_TENANT_ID] if p["id"] == gammal["id"])["created_at"] = "2020-01-01T00:00:00+00:00"
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            rader = (await client.get("/api/leads/skickat", headers=DEMO)).json()["skickat"]
        assert any(r["company_name"] == "Äldst AB" and r["schemalagt"] for r in rader)
