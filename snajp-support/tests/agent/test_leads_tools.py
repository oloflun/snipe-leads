"""app/agent/leads_tools.py:s testbara kärnlogik (_impl-funktionerna), inte
via SDK:ns ToolContext-protokoll (omständligt att konstruera i ett test —
se modulens docstring)."""

import pytest

from app.agent.leads_context import OnboardingContext, OutreachContext
from app.agent.leads_tools import (
    _mark_onboarding_done_impl,
    _queue_outreach_draft_impl,
    _request_human_handoff_impl,
    _save_context_doc_impl,
)
from app.storage.memory import MemoryStorage

TENANT = "tenant-a"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_save_context_doc_persists_and_materializes_product_marketing(tmp_path, monkeypatch):
    monkeypatch.setattr("app.leads.context_pack.VAR_ROOT", tmp_path)
    storage = MemoryStorage()
    ctx = OnboardingContext(storage=storage, tenant_id=TENANT)

    await _save_context_doc_impl(ctx, "product_marketing", "# Exempelbolaget\nSäljer widgets.")

    doc = await storage.get_latest_context_doc(TENANT, kind="product_marketing")
    assert doc["content"] == "# Exempelbolaget\nSäljer widgets."
    assert len(ctx.saved_docs) == 1
    materialized = tmp_path / TENANT / ".agents" / "product-marketing.md"
    assert materialized.read_text(encoding="utf-8") == "# Exempelbolaget\nSäljer widgets."


@pytest.mark.anyio
async def test_save_context_doc_rejects_unknown_kind():
    storage = MemoryStorage()
    ctx = OnboardingContext(storage=storage, tenant_id=TENANT)
    result = await _save_context_doc_impl(ctx, "not_a_real_kind", "x")
    assert "error" in result
    assert ctx.saved_docs == []


@pytest.mark.anyio
async def test_mark_onboarding_done_sets_flag():
    ctx = OnboardingContext(storage=MemoryStorage(), tenant_id=TENANT)
    assert ctx.done is False
    await _mark_onboarding_done_impl(ctx)
    assert ctx.done is True


@pytest.mark.anyio
async def test_queue_outreach_draft_writes_to_storage_never_marks_sent():
    storage = MemoryStorage()
    ctx = OutreachContext(
        storage=storage, tenant_id=TENANT, thread_id="thread-1", prospect_email="p@example.se"
    )

    await _queue_outreach_draft_impl(
        ctx,
        subject="En idé till er",
        body="Hej! **Vi** hjälper er spara tid.",
        language_state="sv",
        humanizer_variant="snajp:humanizer-svenska",
    )

    assert ctx.queued is True
    queued = storage.send_queue[TENANT][0]
    # awaiting_review, inte queued: autonominivån är 'draft' som default
    # (migration 023), och draft betyder att ingenting lämnar huset utan att
    # en människa tryckt skicka. ALDRIG 'sent' — bara schemaläggaren gör det.
    assert queued["status"] == "awaiting_review"
    message = storage.outreach_messages[TENANT][0]
    assert "**" not in message["body"]  # markdown-grinden kördes


@pytest.mark.anyio
async def test_queue_outreach_draft_refuses_on_language_mismatch_and_escalates():
    storage = MemoryStorage()
    ctx = OutreachContext(
        storage=storage, tenant_id=TENANT, thread_id="thread-1", prospect_email="p@example.se"
    )

    await _queue_outreach_draft_impl(
        ctx,
        subject="Subject",
        body="Body",
        language_state="en_confirmed",
        humanizer_variant="snajp:humanizer-svenska",  # fel variant
    )

    assert ctx.queued is False
    assert ctx.escalated is True
    assert storage.send_queue.get(TENANT, []) == []  # inget köades alls


@pytest.mark.anyio
async def test_request_human_handoff_sets_escalation_fields():
    ctx = OutreachContext(
        storage=MemoryStorage(), tenant_id=TENANT, thread_id="thread-1", prospect_email="p@example.se"
    )
    await _request_human_handoff_impl(ctx, "Prospektet svarade positivt")
    assert ctx.escalated is True
    assert ctx.escalation_reason == "Prospektet svarade positivt"


@pytest.mark.anyio
async def test_queue_outreach_draft_textkvalitet_putsar_brodtexten():
    storage = MemoryStorage()
    ctx = OutreachContext(
        storage=storage, tenant_id=TENANT, thread_id="thread-tk1", prospect_email="p@example.se"
    )

    await _queue_outreach_draft_impl(
        ctx,
        subject="En idé till er",
        body="Hej ,\n\nVi vill gärna sammarbeta kring er epost .",
        language_state="sv",
        humanizer_variant="snajp:humanizer-svenska",
    )

    message = storage.outreach_messages[TENANT][0]
    assert message["body"].startswith("Hej,")
    assert "samarbeta" in message["body"]
    assert "e-post." in message["body"]


@pytest.mark.anyio
async def test_queue_outreach_draft_flaggad_text_tvingar_granskning():
    """Textkvalitetslagret: en kvarlämnad platshållare får aldrig skickas
    automatiskt — även med autonominivån first_contact ska utkastet landa i
    awaiting_review (i simulering finns ingen LLM-korrektur som kan rädda det)."""
    storage = MemoryStorage()
    await storage.set_agent_settings(
        TENANT, agent_type="leads", settings={"autonomy": "first_contact"}
    )
    ctx = OutreachContext(
        storage=storage, tenant_id=TENANT, thread_id="thread-tk2",
        prospect_email="p@example.se", sequence_index=0,
    )

    result = await _queue_outreach_draft_impl(
        ctx,
        subject="En idé till er",
        body="Hej [förnamn]!\n\nVi hjälpte [Similar Company] att spara tid.",
        language_state="sv",
        humanizer_variant="snajp:humanizer-svenska",
    )

    queued = storage.send_queue[TENANT][0]
    assert queued["status"] == "awaiting_review"
    assert "textkvalitet" in result


async def _koa(ctx, text: str) -> str:
    return await _queue_outreach_draft_impl(
        ctx, subject="Ämne", body=f"Hej! {text}", language_state="sv",
        humanizer_variant="snajp:humanizer-svenska",
    )


@pytest.mark.anyio
async def test_ett_nytt_utkast_ersatter_ett_ogranskat_i_samma_trad():
    """Två jobb för samma lead gav två väntande utkast i en tråd
    (development 2026-10-08). Det nya ersätter det ogranskade."""
    storage = MemoryStorage()
    ctx = OutreachContext(storage=storage, tenant_id=TENANT, thread_id="thread-1", prospect_email="p@example.se")
    await _koa(ctx, "Första.")
    await _koa(ctx, "Andra.")
    poster = storage.send_queue[TENANT]
    assert [p["status"] for p in poster] == ["cancelled", "awaiting_review"]
    pending = await storage.get_pending_outreach_message(TENANT, "thread-1")
    assert "Andra." in pending["body"]


@pytest.mark.anyio
async def test_ett_godkant_utkast_ersatts_aldrig_av_ett_nytt():
    """Sändaren tar trådens senaste osända text: ett nytt utkast efter ett
    godkännande hade gått ut i stället för det granskaren sa ja till."""
    storage = MemoryStorage()
    ctx = OutreachContext(storage=storage, tenant_id=TENANT, thread_id="thread-1", prospect_email="p@example.se")
    await _koa(ctx, "Godkänd text.")
    post = storage.send_queue[TENANT][0]
    post["status"] = "queued"
    post["gate_checks"] = {"approved_by": "human"}
    svar = await _koa(ctx, "Ny text.")
    assert '"queued": false' in svar
    assert len(storage.send_queue[TENANT]) == 1 and post["status"] == "queued"
    pending = await storage.get_pending_outreach_message(TENANT, "thread-1")
    assert "Godkänd text." in pending["body"]


@pytest.mark.anyio
async def test_flaggat_lead_tvingas_till_granskning():
    """Målgruppsgrinden (INV-LEADS-ICP-001): okänd storlek eller okänt ägande
    går aldrig ut utan att en människa sett leadet, och skälet står på posten."""
    storage = MemoryStorage()
    await storage.set_agent_settings(TENANT, agent_type="leads", settings={"autonomy": "first_contact"})
    flaggad = {"id": "p-1", "company_name": "Exempelbolaget",
               "score_breakdown": [{"nyckel": "malgrupp", "flagga": "okand_storlek_agande"}]}

    async def trad(_t, _id):
        return {"id": "thread-fl", "prospect_id": "p-1"}

    async def prospekt(_t, _id):
        return flaggad

    storage.get_outreach_thread = trad
    storage.get_prospect = prospekt
    ctx = OutreachContext(storage=storage, tenant_id=TENANT, thread_id="thread-fl",
                          prospect_email="info@exempelbolaget.se", sequence_index=0)

    result = await _koa(ctx, "Vi hjälper er hitta nya kunder.")

    assert storage.send_queue[TENANT][0]["status"] == "awaiting_review"
    assert "Okänd storlek/okänt ägande" in result
