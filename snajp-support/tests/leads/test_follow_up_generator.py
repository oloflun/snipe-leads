"""Uppföljningsgeneratorn: due-policyn som ren funktion, och svepet mot
MemoryStorage med run_step fejkad vid nätverksgränsen."""

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest

from app.leads.follow_up_generator import (
    FOLLOW_UP_DELAYS,
    MAX_OUTBOUND,
    generate_due_follow_ups,
    trad_som_ar_forfallna,
)
from app.storage.memory import MemoryStorage

TENANT = "00000000-0000-4000-a000-000000000001"
NU = datetime(2026, 8, 26, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _trad(**over):
    grund = {
        "id": "t-1",
        "outbound_sent_count": 1,
        "last_outbound_sent_at": (NU - timedelta(days=5)).isoformat(),
        "last_inbound_at": None,
        "has_pending_item": False,
        "language_state": "sv",
        "company_name": "Nordiska Verktyg AB",
        "contact_email": "vd@nordiskaverktyg.se",
    }
    grund.update(over)
    return grund


# -- Policyn, ren --------------------------------------------------------


def test_tyst_trad_efter_fyra_dagar_ar_forfallen():
    traffar = trad_som_ar_forfallna([_trad()], now=NU)
    assert [(t["id"], seq) for t, seq in traffar] == [("t-1", 1)]


def test_for_tidigt_ar_inte_forfallet():
    trad = _trad(last_outbound_sent_at=(NU - timedelta(days=2)).isoformat())
    assert trad_som_ar_forfallna([trad], now=NU) == []


def test_svarad_trad_lamnas_at_svarshanteringen():
    trad = _trad(last_inbound_at=(NU - timedelta(days=1)).isoformat())
    assert trad_som_ar_forfallna([trad], now=NU) == []


def test_pending_utkast_sparrar_nasta_steg():
    """Självbegränsningen: ett genererat men ogodkänt utkast gör tråden
    icke-förfallen — generatorn kan inte spamma samma tråd."""
    trad = _trad(has_pending_item=True)
    assert trad_som_ar_forfallna([trad], now=NU) == []


def test_ingen_uppfoljning_utan_skickat_initialmejl():
    trad = _trad(outbound_sent_count=0, last_outbound_sent_at=None)
    assert trad_som_ar_forfallna([trad], now=NU) == []


def test_sekvensen_tar_slut_vid_max():
    trad = _trad(
        outbound_sent_count=MAX_OUTBOUND,
        last_outbound_sent_at=(NU - timedelta(days=30)).isoformat(),
    )
    assert trad_som_ar_forfallna([trad], now=NU) == []


def test_senare_steg_kraver_langre_tystnad():
    """Steg 2 förfaller efter 6 dagar, inte 4 — stigande avstånd."""
    for dagar, forvantat in ((5, []), (7, [("t-1", 2)])):
        trad = _trad(
            outbound_sent_count=2,
            last_outbound_sent_at=(NU - timedelta(days=dagar)).isoformat(),
        )
        assert [
            (t["id"], seq) for t, seq in trad_som_ar_forfallna([trad], now=NU)
        ] == forvantat, f"dagar={dagar}"


def test_delayerna_tacker_hela_sekvensen():
    assert set(FOLLOW_UP_DELAYS) == set(range(1, MAX_OUTBOUND))


# -- Svepet, mot lagring --------------------------------------------------


def _stegsvar(halsning: str = "Hej igen!"):
    from app.agent.step_runner import StepResult

    async def _run_step(step, ledger, trace, *, task, case_context, **kwargs):
        output = {
            "sa:draft-outreach": {
                "subject": "Kort uppföljning",
                "body": f"{halsning} Ville bara höra om du hann fundera.",
            },
            "snajp:humanizer-svenska": {
                "final_subject": "Kort uppföljning",
                "final_body": f"{halsning} Ville bara höra om du hunnit fundera.",
            },
        }.get(step.skill, {})
        ledger.mark_skill_injected(step.skill)
        trace.steps.append(
            StepResult(
                skill=step.skill, output=output, attempts=1, escalated=False,
                escalation_reason=None, latency_ms=1, tokens_in=10, tokens_out=5,
            )
        )
        return output

    return _run_step


async def _skickad_trad(storage) -> str:
    prospect = await storage.create_prospect(
        TENANT, company_name="Nordiska Verktyg AB", contact_email="vd@nordiskaverktyg.se"
    )
    thread = await storage.ensure_outreach_thread(TENANT, prospect_id=prospect["id"])
    resultat = await storage.queue_outreach_message(
        TENANT,
        thread_id=thread["id"],
        body="Första mejlet.",
        subject="Snabb fråga",
        humanizer_variant="snajp:humanizer-svenska",
        scheduled_at=NU - timedelta(days=6),
    )
    await storage.mark_outreach_message_sent(
        TENANT, resultat["message"]["id"], (NU - timedelta(days=6)).isoformat()
    )
    await storage.update_send_queue_status(
        TENANT, resultat["queue_item"]["id"], status="sent", gate_checks={}
    )
    return thread["id"]


async def _svep(storage):
    with patch("app.leads.follow_up_generator.run_step", new=_stegsvar()):
        return await generate_due_follow_ups(
            storage,
            TENANT,
            now=NU,
            tenant_name="Snajp",
            context_pack="## Kontextpaket\nSnajp säljer AI-support.",
        )


@pytest.mark.anyio
async def test_forfallen_trad_far_ett_koat_granskningsutkast():
    storage = MemoryStorage()
    thread_id = await _skickad_trad(storage)
    rader = await _svep(storage)

    assert len(rader) == 1
    assert rader[0]["queued"] is True
    assert rader[0]["sekvens"] == 1
    # Autonomi default är 'draft' -> uppföljningen går till granskning.
    koade = [q for q in storage.send_queue[TENANT] if q["thread_id"] == thread_id]
    assert [q["status"] for q in koade if q["status"] == "awaiting_review"], koade

    runs = await storage.list_agent_runs(TENANT, agent_type="leads_followup")
    assert len(runs) == 1
    assert ":leads/followup-v1" in runs[0]["pack_version"]


@pytest.mark.anyio
async def test_andra_svepet_genererar_ingenting_sjalvbegransningen():
    storage = MemoryStorage()
    await _skickad_trad(storage)
    forsta = await _svep(storage)
    andra = await _svep(storage)

    assert len(forsta) == 1
    assert andra == [], "Det ogodkända utkastet ska spärra nästa varv."


@pytest.mark.anyio
async def test_svarad_trad_far_ingen_uppfoljning():
    storage = MemoryStorage()
    thread_id = await _skickad_trad(storage)
    await storage.record_inbound_reply(TENANT, thread_id=thread_id, body="Hej, интересант!")

    assert await _svep(storage) == []


@pytest.mark.anyio
async def test_grundlost_pastaende_i_uppfoljningen_koas_inte():
    from app.agent.step_runner import StepResult

    async def _pahittad_siffra(step, ledger, trace, *, task, case_context, **kwargs):
        output = {
            "sa:draft-outreach": {"subject": "Uppföljning", "body": "Våra kunder växer 300 %."},
            "snajp:humanizer-svenska": {
                "final_subject": "Uppföljning",
                "final_body": "Våra kunder växer 300 %.",
            },
        }.get(step.skill, {})
        ledger.mark_skill_injected(step.skill)
        trace.steps.append(
            StepResult(
                skill=step.skill, output=output, attempts=1, escalated=False,
                escalation_reason=None, latency_ms=1, tokens_in=1, tokens_out=1,
            )
        )
        return output

    storage = MemoryStorage()
    thread_id = await _skickad_trad(storage)
    with patch("app.leads.follow_up_generator.run_step", new=_pahittad_siffra):
        rader = await generate_due_follow_ups(
            storage, TENANT, now=NU, tenant_name="Snajp",
            context_pack="## Kontextpaket\nSnajp säljer AI-support.",
        )

    assert rader[0]["queued"] is False
    assert rader[0]["stoppad"]["grounding"], "Grindens rapport ska följa med."
    koade = [
        q for q in storage.send_queue[TENANT]
        if q["thread_id"] == thread_id and q["status"] in ("queued", "awaiting_review")
    ]
    assert koade == [], "Ingenting får ligga i kön efter en fälld grindning."


def _pahittad_kedja(anrop: list[str]):
    from app.agent.step_runner import StepResult

    async def _run_step(step, ledger, trace, *, task, case_context, **kwargs):
        anrop.append(step.skill)
        output = {
            "sa:draft-outreach": {"subject": "Uppföljning", "body": "Våra kunder växer 300 %."},
            "snajp:humanizer-svenska": {"final_subject": "Uppföljning", "final_body": "Våra kunder växer 300 %."},
        }.get(step.skill, {})
        ledger.mark_skill_injected(step.skill)
        trace.steps.append(
            StepResult(
                skill=step.skill, output=output, attempts=1, escalated=False,
                escalation_reason=None, latency_ms=1, tokens_in=1, tokens_out=1,
            )
        )
        return output

    return _run_step


async def _svep_vid(storage, nu, kedja):
    with patch("app.leads.follow_up_generator.run_step", new=kedja):
        return await generate_due_follow_ups(
            storage, TENANT, now=nu, tenant_name="Snajp",
            context_pack="## Kontextpaket\nSnajp säljer AI-support.",
        )


@pytest.mark.anyio
async def test_stoppad_uppfoljning_provas_inte_om_i_nasta_svep():
    """Kostnadsläckan 2026-11-29: en stoppad uppföljning köas inte, så tråden
    stod kvar som förfallen och skrevs om i varje svep (var tionde minut).
    Nu väntar nästa försök STOPP_PAUS."""
    from app.leads.follow_up_generator import STOPP_PAUS

    storage = MemoryStorage()
    thread_id = await _skickad_trad(storage)
    anrop: list[str] = []
    forsta = await _svep_vid(storage, NU, _pahittad_kedja(anrop))
    assert forsta[0]["queued"] is False and forsta[0]["stopp_antal"] == 1
    efter_forsta = len(anrop)
    assert efter_forsta > 0

    # Tio minuter senare, och strax före pausens slut: inga modellanrop.
    assert await _svep_vid(storage, NU + timedelta(minutes=10), _pahittad_kedja(anrop)) == []
    assert await _svep_vid(storage, NU + STOPP_PAUS - timedelta(minutes=1), _pahittad_kedja(anrop)) == []
    assert len(anrop) == efter_forsta

    # Efter pausen prövas den en gång till.
    andra = await _svep_vid(storage, NU + STOPP_PAUS, _pahittad_kedja(anrop))
    assert [r["thread_id"] for r in andra] == [thread_id]
    assert andra[0]["stopp_antal"] == 2


@pytest.mark.anyio
async def test_efter_max_stopp_ger_svepet_upp():
    from app.leads.follow_up_generator import MAX_STOPP, STOPP_PAUS

    storage = MemoryStorage()
    await _skickad_trad(storage)
    anrop: list[str] = []
    nu = NU
    for _ in range(MAX_STOPP):
        rader = await _svep_vid(storage, nu, _pahittad_kedja(anrop))
        assert len(rader) == 1 and rader[0]["queued"] is False
        nu += STOPP_PAUS
    fore = len(anrop)
    assert await _svep_vid(storage, nu + timedelta(days=30), _pahittad_kedja(anrop)) == []
    assert len(anrop) == fore, "Efter sista stoppet ska inga modellanrop göras."


def test_stopp_i_ett_steg_paverkar_inte_nasta_steg():
    trad = _trad(
        outbound_sent_count=2,
        last_outbound_sent_at=(NU - timedelta(days=7)).isoformat(),
        uppfoljning_stopp_sekvens=1,
        uppfoljning_stopp_antal=3,
        uppfoljning_stoppad_at=(NU - timedelta(hours=1)).isoformat(),
    )
    assert [seq for _, seq in trad_som_ar_forfallna([trad], now=NU)] == [2]


@pytest.mark.anyio
async def test_koad_uppfoljning_nollstaller_stoppen():
    from app.leads.follow_up_generator import STOPP_PAUS

    storage = MemoryStorage()
    thread_id = await _skickad_trad(storage)
    await _svep_vid(storage, NU, _pahittad_kedja([]))
    assert storage.outreach_threads[TENANT][thread_id]["uppfoljning_stopp_antal"] == 1

    rader = await _svep_vid(storage, NU + STOPP_PAUS, _stegsvar())
    assert rader[0]["queued"] is True
    assert storage.outreach_threads[TENANT][thread_id]["uppfoljning_stopp_antal"] == 0


@pytest.mark.anyio
async def test_trad_som_salde_vilande_produkt_foljs_inte_upp():
    """Sebbe 2026-10-17: Kvittohanteraren säljs inte. Main köade ändå nya
    kvittouppföljningar, eftersom svepet följer upp tråden och modellen läser
    det tidigare mejlet. Tråden hoppas över före modellanropen."""
    storage = MemoryStorage()
    prospect = await storage.create_prospect(
        TENANT, company_name="Jojos Bygg AB", contact_email="info@jojosbygg.se"
    )
    thread = await storage.ensure_outreach_thread(TENANT, prospect_id=prospect["id"])
    resultat = await storage.queue_outreach_message(
        TENANT,
        thread_id=thread["id"],
        body="Vår Kvittohanterare hämtar kvittona ur er e-post.",
        subject="Kvittona från byggena",
        humanizer_variant="snajp:humanizer-svenska",
        scheduled_at=NU - timedelta(days=6),
    )
    await storage.mark_outreach_message_sent(
        TENANT, resultat["message"]["id"], (NU - timedelta(days=6)).isoformat()
    )
    await storage.update_send_queue_status(
        TENANT, resultat["queue_item"]["id"], status="sent", gate_checks={}
    )

    anrop = []
    stegsvar = _stegsvar()

    async def _raknande(*args, **kwargs):
        anrop.append(1)
        return await stegsvar(*args, **kwargs)

    with patch("app.leads.follow_up_generator.run_step", new=_raknande):
        rader = await generate_due_follow_ups(
            storage, TENANT, now=NU, tenant_name="Snajp", context_pack="## Kontextpaket"
        )

    assert rader == [{"thread_id": thread["id"], "sekvens": 1, "queued": False, "hoppad": "vilande_produkt"}]
    assert anrop == []
    assert not [q for q in storage.send_queue[TENANT] if q["status"] == "awaiting_review"]


def test_vilande_traffar_produktnamnet_inte_amnet():
    from app.leads.vilande import namner_vilande_produkt

    assert namner_vilande_produkt("Vår Kvittohanterare hämtar dem.")
    assert namner_vilande_produkt("om Kvittohanteraren")
    assert not namner_vilande_produkt("Vi hjälper er med kvitton och bokföring.")
