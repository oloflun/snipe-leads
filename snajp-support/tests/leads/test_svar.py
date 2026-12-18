"""Prospektsvarshanteringen (app/leads/svar.py) — klassificera -> agera.

Mockar bara run_step (nätverksgränsen). Lagring, kö, suppressions och
prospektstatus är riktiga kodvägar mot MemoryStorage.
"""

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest

from app.leads.svar import KLASSER, hantera_prospektsvar
from app.storage.memory import MemoryStorage

TENANT = "00000000-0000-4000-a000-000000000001"


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _stegsvar(svar_per_skill: dict):
    """En run_step-ersättare som svarar per skill och loggar anropen.

    Speglar den riktiga run_steps kontrakt: varje anrop appendar en StepResult
    till trace — språkgrinden läser humanizer-varianten ur trace.skills_used,
    så en fejk som inte appendar ger ett annat flöde än produktionen."""
    from app.agent.step_runner import StepResult

    anrop: list[str] = []

    async def _run_step(step, ledger, trace, *, task, case_context, **kwargs):
        anrop.append(step.skill)
        output = dict(svar_per_skill.get(step.skill) or {})
        ledger.mark_skill_injected(step.skill)
        ledger.executed_order.append(step.skill)
        trace.steps.append(
            StepResult(
                skill=step.skill,
                output=output,
                attempts=1,
                escalated=False,
                escalation_reason=None,
                latency_ms=1,
                tokens_in=10,
                tokens_out=5,
            )
        )
        return output

    return _run_step, anrop


async def _tradd_med_skickat(storage) -> str:
    """Ett prospekt med en tråd och ETT skickat mejl + EN köad uppföljning."""
    prospect = await storage.create_prospect(
        TENANT, company_name="Nordiska Verktyg AB", contact_email="vd@nordiskaverktyg.se"
    )
    thread = await storage.ensure_outreach_thread(TENANT, prospect_id=prospect["id"])
    resultat = await storage.queue_outreach_message(
        TENANT,
        thread_id=thread["id"],
        body="Hej! Första mejlet.",
        subject="Snabb fråga",
        humanizer_variant="snajp:humanizer-svenska",
        scheduled_at=datetime.now(timezone.utc) - timedelta(days=5),
    )
    await storage.mark_outreach_message_sent(
        TENANT, resultat["message"]["id"], datetime.now(timezone.utc) - timedelta(days=5)
    )
    await storage.update_send_queue_status(
        TENANT, resultat["queue_item"]["id"], status="sent", gate_checks={}
    )
    # En framtida uppföljning ligger i kön — den ska påverkas av svaret.
    await storage.queue_outreach_message(
        TENANT,
        thread_id=thread["id"],
        body="Uppföljning.",
        subject="Re: Snabb fråga",
        humanizer_variant="snajp:humanizer-svenska",
        scheduled_at=datetime.now(timezone.utc) + timedelta(days=2),
    )
    return thread["id"]


async def _kor(storage, thread_id, body, svar_per_skill):
    steg, anrop = _stegsvar(svar_per_skill)
    with patch("app.leads.svar.run_step", new=steg), patch(
        "app.leads.svar.skicka_prioriterat", new=AsyncMock(return_value=True)
    ) as mejl:
        resultat = await hantera_prospektsvar(
            storage,
            TENANT,
            thread_id=thread_id,
            body=body,
            tenant_name="Snajp",
            context_pack="## Kontextpaket\nSnajp säljer AI-support till e-handlare.",
        )
    return resultat, anrop, mejl


@pytest.mark.anyio
async def test_svaret_sparas_alltid_som_inbound_rad():
    """Raden är det som gör Svar-fliken levande OCH det som stoppar
    uppföljningsgeneratorn — den skrivs före all klassificering."""
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    await _kor(storage, thread_id, "Interessant, berätta mer!", {
        "sa:call-summary": {"klass": "positivt"},
        "sa:call-prep": {"prep_notes": "Ring innan lunch."},
    })

    svar = await storage.list_replies(TENANT)
    assert len(svar) == 1
    assert svar[0]["body"] == "Interessant, berätta mer!"
    thread = await storage.get_outreach_thread(TENANT, thread_id)
    assert thread["last_inbound_at"] is not None


@pytest.mark.anyio
async def test_positivt_svar_ger_handoff_avbruten_ko_och_notis():
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    resultat, anrop, mejl = await _kor(storage, thread_id, "Ja, boka gärna ett möte.", {
        "sa:call-summary": {"klass": "positivt"},
        "sa:call-prep": {"prep_notes": "Vill se demo. Fråga om volym.", "suggested_questions": [], "risks": []},
    })

    assert resultat["klass"] == "positivt"
    assert resultat["handoff"] is True
    assert resultat["cancelled_sends"] == 1, "Den köade uppföljningen skulle ställas in."
    assert "sa:call-prep" in anrop, "Människan som tar över ska få ett underlag."
    # Utkastsstegen svarade tomt här: inget utkast köas, och en människa har svaret.
    assert resultat["queued"] is False
    mejl.assert_awaited()
    prospekt = (await storage.list_prospects(TENANT))[0]
    # Planen 2026-12-04, del E: ett ja utan bekräftad tid står i Svarat, med
    # ett möte i läget förhandlas ("Tid förhandlas"). Möte bokat kräver en tid.
    assert prospekt["status"] == "replied"
    assert resultat["mote"]["lage"] == "forhandlas"


@pytest.mark.anyio
async def test_invandning_ger_granskningsutkast_aldrig_autosand():
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    # Autonominivån är maximal — utkastet ska ÄNDÅ till granskning.
    await storage.set_agent_settings(TENANT, agent_type="leads", settings={"autonomy": "auto_send"})
    resultat, anrop, _ = await _kor(storage, thread_id, "Vi har redan en leverantör.", {
        "sa:call-summary": {"klass": "invandning", "invandning_karna": "Har redan leverantör."},
        "snajp:humanizer-svenska": {"forslag": [{"text": "Förstår dig — de flesta vi pratar med hade redan en leverantör."}]},
    })

    assert resultat["klass"] == "invandning"
    assert resultat["queued"] is True
    koade = [q for q in storage.send_queue[TENANT] if q["status"] == "awaiting_review"]
    assert len(koade) == 1, "Svarsutkastet ska ligga i granskningskön, oavsett autonominivå."
    assert "snajp:humanizer-svenska" in anrop, "Humaniseraren är sista handen även på svar."


@pytest.mark.anyio
async def test_negativt_svar_staller_in_kon_och_stanger_prospektet():
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    resultat, _, _ = await _kor(storage, thread_id, "Nej tack, inte aktuellt.", {
        "sa:call-summary": {"klass": "negativt"},
    })

    assert resultat["cancelled_sends"] == 1
    assert resultat["queued"] is False
    assert resultat["suppressed"] is False, "Ett nej suppressar inte — bara en uttrycklig begäran."
    prospekt = (await storage.list_prospects(TENANT))[0]
    assert prospekt["status"] == "lost"


@pytest.mark.anyio
async def test_avregistrering_suppressar_adressen():
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    resultat, _, _ = await _kor(storage, thread_id, "Sluta mejla mig.", {
        "sa:call-summary": {"klass": "avregistrering"},
    })

    assert resultat["suppressed"] is True
    assert "vd@nordiskaverktyg.se" in await storage.list_suppressions(TENANT)
    prospekt = (await storage.list_prospects(TENANT))[0]
    assert prospekt["status"] == "suppressed"


@pytest.mark.anyio
async def test_autosvar_skjuter_kon_i_stallet_for_att_stalla_in():
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    fore = [q["scheduled_at"] for q in storage.send_queue[TENANT] if q["status"] == "queued"]
    resultat, _, _ = await _kor(storage, thread_id, "Jag är på semester till v.36.", {
        "sa:call-summary": {"klass": "autosvar"},
    })

    assert resultat["rescheduled_sends"] == 1
    efter = [q["scheduled_at"] for q in storage.send_queue[TENANT] if q["status"] == "queued"]
    assert efter != fore, "Köposten skulle ha flyttats framåt."
    assert resultat["cancelled_sends"] == 0


@pytest.mark.anyio
async def test_okand_klass_faller_till_fraga_inte_till_krasch():
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    # Inte "??": ett ensamt frågetecken är sedan 2026-12-18 ett förtydligande
    # (Sebbe), som besvaras med vad vi erbjuder (test_iris_utskick_2026_12_18).
    resultat, _, _ = await _kor(storage, thread_id, "Hmm, kanske det.", {
        "sa:call-summary": {"klass": "nagot_pahittat"},
        "snajp:humanizer-svenska": {"forslag": [{"text": "Tack för svaret — berätta gärna vad du menar."}]},
    })
    assert resultat["klass"] == "fraga"
    assert resultat["mejltyp"] == "oklart" and resultat["handoff"] is True, "Ett svar ingen förstått läses av en människa."


@pytest.mark.anyio
async def test_grundlost_pastaende_i_svarsutkastet_gar_till_manniska():
    """INV-GROUND-001 gäller svar: en påhittad siffra köas inte."""
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    # Inte en prisfråga: den hade lämnats över av eskaleringsregeln innan
    # något utkast fanns att grunda (se testerna längst ner).
    resultat, _, mejl = await _kor(storage, thread_id, "Hur snabbt svarar ni kunderna?", {
        "sa:call-summary": {"klass": "fraga", "fraga_karna": "Svarstid."},
        "snajp:humanizer-svenska": {"forslag": [{"text": "Våra kunder sparar 40 % på supporten."}]},
    })

    assert resultat["queued"] is False
    assert resultat["handoff"] is True
    assert resultat["grounding"]["ok"] is False
    mejl.assert_awaited()


@pytest.mark.anyio
async def test_hotfullt_svar_avbryts_i_kod_utan_klassificeringssteg():
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    resultat, anrop, mejl = await _kor(storage, thread_id, "jag ska döda dig", {})

    assert resultat["klass"] == "avbrutet"
    assert anrop == [], "Inget LLM-anrop på ett avbrutet samtal."
    assert resultat["cancelled_sends"] == 1
    mejl.assert_awaited()


@pytest.mark.anyio
async def test_agent_run_loggas_med_steglogg():
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    await _kor(storage, thread_id, "Nej tack.", {"sa:call-summary": {"klass": "negativt"}})

    runs = await storage.list_agent_runs(TENANT, agent_type="leads_svar")
    assert len(runs) == 1
    assert ":leads/reply-v1" in runs[0]["pack_version"]


def test_klasserna_ar_de_koden_agerar_pa():
    assert KLASSER == ("positivt", "aterkom", "invandning", "fraga", "negativt", "avregistrering", "autosvar")


# -- Eskaleringsreglerna (app/leads/eskalering.py) ---------------------------


async def _med_regler(storage, **regler):
    await storage.set_agent_settings(TENANT, agent_type="leads", settings={"eskalering": regler})


@pytest.mark.anyio
async def test_prisfraga_far_ett_utkast_som_en_manniska_laser_forst():
    """Standardregeln (Sebbe 2026-12-13): Iris skriver ett utkast, men
    lämnar över. Kön ställs in och kunden aviseras."""
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    resultat, anrop, mejl = await _kor(storage, thread_id, "Låter bra, men vad kostar det per månad?", {
        "sa:call-summary": {"klass": "fraga", "fraga_karna": "Pris."},
        "snajp:humanizer-svenska": {"forslag": [
            {"vinkel": "fraga", "text": "Det beror lite på hur många mejl ni får. Ungefär hur många är det i veckan?"},
        ]},
    })

    assert resultat["mejltyp"] == "pris"
    assert resultat["eskalerat"] == ["pris"]
    assert resultat["handoff"] is True and resultat["behover_manniska"] is True
    assert resultat["queued"] is True
    assert resultat["cancelled_sends"] == 1
    mejl.assert_awaited()
    assert len(await storage.list_review_queue(TENANT)) == 1


@pytest.mark.anyio
async def test_prisforhandling_och_klagomal_far_aldrig_ett_utkast():
    for body, typ in (
        ("Kan ni gå ner i pris? Vi vill ha rabatt.", "forhandling"),
        ("Sluta spamma, annars anmäler jag er till IMY.", "klagomal"),
    ):
        storage = MemoryStorage()
        await _med_regler(storage, prisfragor=False, juridik=False)
        thread_id = await _tradd_med_skickat(storage)
        resultat, anrop, mejl = await _kor(storage, thread_id, body, {"sa:call-summary": {"klass": "fraga"}})
        assert resultat["eskalerat"] == [typ], "Gäller även med kundens överlämningsregler avstängda."
        assert resultat["queued"] is False and resultat["handoff"] is True
        assert "snajp:humanizer-svenska" not in anrop
        mejl.assert_awaited()


@pytest.mark.anyio
async def test_ett_klagomal_som_ocksa_ar_en_avregistrering_sparrar_och_syns():
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    resultat, anrop, mejl = await _kor(storage, thread_id, "Ta bort oss NU. Nästa gång anmäler jag er.", {
        "sa:call-summary": {"klass": "avregistrering"},
    })
    assert resultat["suppressed"] is True and resultat["eskalerat"] == ["klagomal"]
    assert resultat["handoff"] is True and resultat["queued"] is False
    assert anrop == ["sa:call-summary"]
    mejl.assert_awaited()


@pytest.mark.anyio
async def test_nej_och_inte_nu_far_ett_kort_tack_till_granskning():
    for klassning, text in (
        ({"klass": "negativt"}, "Uppfattat, tack för svaret! Lycka till framöver."),
        ({"klass": "aterkom"}, "Helt ok, tack för att du sa till! Jag hör av mig längre fram."),
    ):
        storage = MemoryStorage()
        thread_id = await _tradd_med_skickat(storage)
        resultat, _, _ = await _kor(storage, thread_id, "Nej tack, inte just nu.", {
            "sa:call-summary": klassning, "snajp:humanizer-svenska": {"forslag": [{"text": text}]},
        })
        assert resultat["queued"] is True, resultat
        assert resultat["anmarkningar"] == []
        assert _statusar(storage) == ["awaiting_review"]
        assert text in (await storage.get_pending_outreach_message(TENANT, thread_id))["body"]


def _statusar(storage) -> list[str]:
    return [q["status"] for q in storage.send_queue[TENANT] if q["status"] in ("queued", "awaiting_review")]


@pytest.mark.anyio
async def test_flera_forslag_sparas_i_handelsen_och_det_forsta_rena_koas():
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    resultat, anrop, _ = await _kor(storage, thread_id, "Hur funkar det?", {
        "sa:call-summary": {"klass": "fraga"},
        "snajp:humanizer-svenska": {"forslag": [
            {"vinkel": "svar", "text": "Snajp svarar på mejlen åt er. Hur gör ni i dag?"},
            {"vinkel": "samtal", "text": "Snajp svarar på mejlen åt er. Vill du att jag visar det live?"},
        ]},
    })
    assert anrop.count("snajp:humanizer-svenska") == 1, "Rena förslag skrivs inte om."
    assert [f["vinkel"] for f in resultat["forslag"]] == ["svar", "samtal"]
    handelse = next(h for h in await storage.list_handelser(TENANT, thread_id=thread_id) if h["typ"] == "utkast")
    assert [f["vinkel"] for f in handelse["detalj"]["forslag"]] == ["svar", "samtal"]
    utkast = await storage.get_pending_outreach_message(TENANT, thread_id)
    assert utkast["subject"] == "Re: Snabb fråga", "Svaret står kvar i trådens ämne."


@pytest.mark.anyio
async def test_ett_underkant_utkast_skrivs_om_en_gang_och_sedan_tar_en_manniska_over():
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    resultat, anrop, _ = await _kor(storage, thread_id, "Hur funkar det?", {
        "sa:call-summary": {"klass": "fraga"},
        "snajp:humanizer-svenska": {"forslag": [{"text": "Hej [namn], passar torsdag kl. 14 (svensk tid)?"}]},
    })
    assert anrop.count("snajp:humanizer-svenska") == 2
    assert resultat["queued"] is False and resultat["handoff"] is True
    assert "utkast_stoppat" in resultat["eskalerat"]


@pytest.mark.anyio
async def test_ett_trasigt_skrivsteg_faller_inte_svarshanteringen():
    from app.agent.step_runner import StepResult

    async def steg(step, ledger, trace, **_):
        if step.skill != "sa:call-summary":
            raise RuntimeError("modellen svarade inte")
        ledger.mark_skill_injected(step.skill)
        trace.steps.append(StepResult(
            skill=step.skill, output={}, attempts=1, escalated=False, escalation_reason=None,
            latency_ms=1, tokens_in=1, tokens_out=1,
        ))
        return {"klass": "positivt"}

    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    with patch("app.leads.svar.run_step", new=steg), patch("app.leads.svar.skicka_prioriterat", new=AsyncMock()):
        resultat = await hantera_prospektsvar(
            storage, TENANT, thread_id=thread_id, body="Kul, berätta mer!", tenant_name="Snajp", context_pack="Snajp.",
        )
    assert resultat["queued"] is False and resultat["handoff"] is True
    assert resultat["klass"] == "positivt" and resultat["cancelled_sends"] == 1


@pytest.mark.anyio
async def test_ett_engelskt_svar_byter_tradens_sprak_och_far_den_engelska_varianten():
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    resultat, anrop, _ = await _kor(storage, thread_id, "Hi, this sounds interesting. How does it work for us?", {
        "sa:call-summary": {"klass": "fraga"},
        "snajp:humanizer": {"forslag": [{"text": "It answers the emails for you. How do you handle them today?"}]},
    })
    assert "snajp:humanizer" in anrop and "snajp:humanizer-svenska" not in anrop
    assert resultat["queued"] is True, resultat
    assert (await storage.get_outreach_thread(TENANT, thread_id))["language_state"] == "en_confirmed"


@pytest.mark.anyio
async def test_modellens_flagga_racker_nar_ordfiltret_missar():
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    resultat, anrop, _ = await _kor(storage, thread_id, "Vad landar det på för en firma som vår?", {
        "sa:call-summary": {"klass": "fraga", "tar_upp_pris": True},
    })
    assert resultat["mejltyp"] == "pris" and "pris" in resultat["eskalerat"]


@pytest.mark.anyio
async def test_juridikfraga_lamnas_over():
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    resultat, anrop, _ = await _kor(storage, thread_id, "Har ni ett personuppgiftsbiträdesavtal?", {
        "sa:call-summary": {"klass": "fraga"},
    })
    assert resultat["eskalerat"] == ["juridik"]
    assert "snajp:humanizer-svenska" not in anrop


@pytest.mark.anyio
async def test_avstangd_prisregel_ger_utkast_till_granskning_som_forut():
    storage = MemoryStorage()
    await _med_regler(storage, prisfragor=False)
    thread_id = await _tradd_med_skickat(storage)
    resultat, anrop, _ = await _kor(storage, thread_id, "Vad kostar det?", {
        "sa:call-summary": {"klass": "fraga", "fraga_karna": "Pris."},
        "snajp:humanizer-svenska": {"forslag": [{"text": "Snajp säljer AI-support till e-handlare."}]},
    })
    assert resultat["eskalerat"] == []
    assert resultat["handoff"] is False and resultat["queued"] is True
    assert "snajp:humanizer-svenska" in anrop


@pytest.mark.anyio
async def test_negativt_svar_aviserar_bara_nar_regeln_ar_pa():
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    pa, _, mejl_pa = await _kor(storage, thread_id, "Nej tack, inte intresserade.", {
        "sa:call-summary": {"klass": "negativt"},
    })
    assert pa["eskalerat"] == ["negativt_svar"]
    assert pa["cancelled_sends"] == 1
    mejl_pa.assert_awaited()

    storage_av = MemoryStorage()
    await _med_regler(storage_av, negativt_svar=False)
    thread_av = await _tradd_med_skickat(storage_av)
    av, _, mejl_av = await _kor(storage_av, thread_av, "Nej tack, inte intresserade.", {
        "sa:call-summary": {"klass": "negativt"},
    })
    assert av["eskalerat"] == []
    assert av["cancelled_sends"] == 1, "Kön ställs in oavsett regeln: ett nej är ett nej."
    mejl_av.assert_not_awaited()


# -- Antons regel 2026-11-29: inga fler automatiska utskick efter ett svar ----
#
# Fixturen har en GODKÄND uppföljning i kön (en människa sa ja i går). Förut
# vägrade köningen svarsutkastet ("ett godkänt utkast väntar redan") och
# uppföljningen gick ut i stället för svaret (granskningen 2026-11-29, lucka A).


async def _godkann_uppfoljningen(storage, thread_id) -> dict:
    post = next(q for q in storage.send_queue[TENANT] if q["thread_id"] == thread_id and q["status"] == "queued")
    post["gate_checks"] = {
        "approved_by": "human", "via": "granskningskön", "godkand_i": "main",
        "godkand_at": (datetime.now(timezone.utc) - timedelta(hours=20)).isoformat(),
    }
    return post


def _godkanda_kvar(storage, thread_id) -> list[dict]:
    from app.leads.scheduler import godkannande

    return [
        q for q in storage.send_queue[TENANT]
        if q["thread_id"] == thread_id and q["status"] in ("queued", "awaiting_review") and godkannande(q)
    ]


@pytest.mark.anyio
@pytest.mark.parametrize("klass", ["fraga", "invandning"])
async def test_fraga_och_invandning_staller_in_godkand_uppfoljning_och_koar_svaret(klass):
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    uppfoljning = await _godkann_uppfoljningen(storage, thread_id)

    resultat, _, _ = await _kor(storage, thread_id, "Hur snabbt svarar ni?", {
        "sa:call-summary": {"klass": klass, "fraga_karna": "Svarstid.", "invandning_karna": "Svarstid."},
        "snajp:humanizer-svenska": {"forslag": [{"text": "Bra fråga. Hur ser det ut hos er i dag?"}]},
    })

    assert uppfoljning["status"] == "cancelled", "Uppföljningen skriven före svaret ska inte gå ut."
    assert resultat["queued"] is True, resultat.get("fel")
    assert resultat["cancelled_sends"] == 1
    assert _godkanda_kvar(storage, thread_id) == []
    pending = await storage.get_pending_outreach_message(TENANT, thread_id)
    assert "Bra fråga" in pending["body"], "Det väntande utkastet ska vara svaret, inte uppföljningen."


@pytest.mark.anyio
async def test_stoppat_svarsutkast_staller_ocksa_in_godkand_uppfoljning():
    """Grundningsgrinden stoppar svaret: en människa svarar, och uppföljningen
    får inte gå ut medan hon gör det."""
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    uppfoljning = await _godkann_uppfoljningen(storage, thread_id)

    resultat, _, _ = await _kor(storage, thread_id, "Hur snabbt svarar ni?", {
        "sa:call-summary": {"klass": "fraga", "fraga_karna": "Svarstid."},
        "snajp:humanizer-svenska": {"forslag": [{"text": "Vi svarar alltid inom 30 sekunder, garanterat."}]},
    })

    assert resultat["grounding"]["ok"] is False
    assert resultat["handoff"] is True
    assert uppfoljning["status"] == "cancelled"
    assert _godkanda_kvar(storage, thread_id) == []


@pytest.mark.anyio
async def test_fallerad_klassning_staller_in_kon_och_lamnar_over():
    """Lucka B: klassningen kastade, svaret var sparat men kön stod kvar, och
    den godkända uppföljningen gick ut 60 minuter senare. Svaret finns, så
    regeln gäller oavsett klass."""
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    uppfoljning = await _godkann_uppfoljningen(storage, thread_id)

    async def _kastar(step, ledger, trace, **kwargs):
        raise RuntimeError("modellen svarade inte")

    with patch("app.leads.svar.run_step", new=_kastar), patch(
        "app.leads.svar.skicka_prioriterat", new=AsyncMock(return_value=True)
    ) as mejl:
        resultat = await hantera_prospektsvar(
            storage, TENANT, thread_id=thread_id, body="Hur snabbt svarar ni?",
            tenant_name="Snajp", context_pack="## Kontextpaket",
        )

    assert resultat["klass"] == "ej_klassad"
    assert resultat["handoff"] is True
    assert resultat["cancelled_sends"] == 1
    assert uppfoljning["status"] == "cancelled"
    assert (await storage.get_outreach_thread(TENANT, thread_id))["last_inbound_at"] is not None
    assert (await storage.list_prospects(TENANT))[0]["status"] == "replied"
    mejl.assert_awaited()


@pytest.mark.anyio
async def test_svar_som_inte_hann_sparas_sparas_och_kon_stalls_in(monkeypatch):
    """Lucka B i inkorgen: föll hanteringen innan svaret sparats (kontextpaketet,
    tenanten) syntes svaret aldrig för sändspärren. Inkorgen sparar det då
    själv och ställer in kön."""
    from types import SimpleNamespace

    from app.api import leads as leads_api
    from app.email_pipeline import processor

    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    uppfoljning = await _godkann_uppfoljningen(storage, thread_id)
    prospect_id = (await storage.get_outreach_thread(TENANT, thread_id))["prospect_id"]

    async def _kastar(*args, **kwargs):
        raise RuntimeError("kontextpaketet gick inte att läsa")

    monkeypatch.setattr(leads_api, "build_context_pack", _kastar)
    monkeypatch.setattr(processor, "get_settings", lambda: SimpleNamespace(is_simulation=lambda: False))
    mejl = {"id": "m-1", "from_email": "vd@nordiskaverktyg.se", "body_text": "Hur snabbt svarar ni?"}
    with patch("app.leads.svar.skicka_prioriterat", new=AsyncMock(return_value=True)):
        await processor._hantera_lead(
            storage, TENANT, mejl, {"klass": "lead", "prospect_id": prospect_id, "thread_id": thread_id}
        )

    assert uppfoljning["status"] == "cancelled"
    assert [r["body"] for r in await storage.list_replies(TENANT)] == ["Hur snabbt svarar ni?"]
    assert (await storage.get_outreach_thread(TENANT, thread_id))["last_inbound_at"] is not None
    assert (await storage.list_prospects(TENANT))[0]["status"] == "replied"


# --- Den som svarar (fel 4, migration 175, app/leads/svarsadress.py) ----------


async def _kor_fran(storage, thread_id, body, svar_per_skill, *, avsandare, namn=None):
    """Som _kor, med mejlets avsändare, och med adressen utkastet köades till."""
    from app.leads import svar as svarsmodul

    steg, anrop = _stegsvar(svar_per_skill)
    adresser: list[str] = []
    original = svarsmodul._queue_outreach_draft_impl

    async def _spion(context, **kwargs):
        adresser.append(context.prospect_email)
        return await original(context, **kwargs)

    with patch("app.leads.svar.run_step", new=steg), patch(
        "app.leads.svar.skicka_prioriterat", new=AsyncMock(return_value=True)
    ), patch("app.leads.svar._queue_outreach_draft_impl", new=_spion):
        resultat = await hantera_prospektsvar(
            storage,
            TENANT,
            thread_id=thread_id,
            body=body,
            tenant_name="Snajp",
            context_pack="## Kontextpaket\nSnajp säljer AI-support till e-handlare.",
            avsandare_epost=avsandare,
            avsandare_namn=namn,
        )
    return resultat, adresser


_FRAGA = {
    "sa:call-summary": {"klass": "fraga", "fraga_karna": "Vad kostar det?"},
    "snajp:humanizer-svenska": {"forslag": [{"text": "Bra fråga, det beror på volymen."}]},
}


@pytest.mark.anyio
async def test_svar_fran_kollega_pa_samma_doman_sparas_och_far_utkastet():
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    resultat, adresser = await _kor_fran(
        storage, thread_id, "Hej, jag tar det här åt Per. Hur fungerar det?", _FRAGA,
        avsandare="Sara.Lind@NordiskaVerktyg.se", namn="Sara Lind",
    )

    inkommet = [m for m in await storage.list_outreach_messages(TENANT, thread_id) if m["direction"] == "inbound"]
    assert inkommet[-1]["avsandare_epost"] == "sara.lind@nordiskaverktyg.se"
    assert inkommet[-1]["avsandare_namn"] == "Sara Lind"
    trad = await storage.get_outreach_thread(TENANT, thread_id)
    assert trad["svarsadress"] == "sara.lind@nordiskaverktyg.se" and trad["svarsnamn"] == "Sara Lind"
    assert trad["mottagare"] == "sara.lind@nordiskaverktyg.se"
    assert trad["prospect_email"] == "vd@nordiskaverktyg.se", "Leadets kontakt ändras aldrig automatiskt."
    prospekt = (await storage.list_prospects(TENANT))[0]
    assert prospekt["contact_email"] == "vd@nordiskaverktyg.se"
    assert resultat["queued"] is True and adresser == ["sara.lind@nordiskaverktyg.se"]
    assert resultat["mottagare"] == "sara.lind@nordiskaverktyg.se" and resultat["annan_avsandare"] is None
    handelse = next(h for h in await storage.list_handelser(TENANT, thread_id=thread_id) if h["typ"] == "svar")
    assert handelse["detalj"]["svarsadress"] is True


@pytest.mark.anyio
async def test_svar_fran_ekonomiadress_behaller_tradens_adress_och_flaggas():
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    resultat, adresser = await _kor_fran(
        storage, thread_id, "Vi har en fråga om fakturan.", _FRAGA, avsandare="ekonomi@nordiskaverktyg.se",
    )

    inkommet = [m for m in await storage.list_outreach_messages(TENANT, thread_id) if m["direction"] == "inbound"]
    assert inkommet[-1]["avsandare_epost"] == "ekonomi@nordiskaverktyg.se", "Avsändaren sparas ändå."
    trad = await storage.get_outreach_thread(TENANT, thread_id)
    assert not trad.get("svarsadress") and trad["mottagare"] == "vd@nordiskaverktyg.se"
    assert resultat["annan_avsandare"] == "funktionsadress"
    assert adresser == ["vd@nordiskaverktyg.se"]


@pytest.mark.anyio
async def test_svar_fran_annan_doman_blir_aldrig_svarsadress():
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    resultat, _ = await _kor_fran(
        storage, thread_id, "Hur fungerar det?", _FRAGA, avsandare="per@gmail.com", namn="Per",
    )
    trad = await storage.get_outreach_thread(TENANT, thread_id)
    assert not trad.get("svarsadress") and resultat["annan_avsandare"] == "gratisdoman"


@pytest.mark.anyio
async def test_avregistrering_fran_kollega_sparrar_avsandaren_och_ursprungliga_adressen():
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    resultat, _ = await _kor_fran(
        storage, thread_id, "Sluta mejla oss.", {"sa:call-summary": {"klass": "avregistrering"}},
        avsandare="sara.lind@nordiskaverktyg.se", namn="Sara Lind",
    )
    sparrade = await storage.list_suppressions(TENANT)
    assert {"sara.lind@nordiskaverktyg.se", "vd@nordiskaverktyg.se"} <= sparrade
    assert resultat["suppressed"] is True


@pytest.mark.anyio
async def test_avregistrering_sparrar_avsandaren_aven_nar_den_inte_blir_svarsadress():
    """INV-SVAR-001: prövningen avgör bara vart Iris svar går. Den som ber
    om att slippa spärras alltid, också från en gratisadress."""
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    await _kor_fran(
        storage, thread_id, "Ta bort mig.", {"sa:call-summary": {"klass": "avregistrering"}},
        avsandare="per.privat@gmail.com",
    )
    sparrade = await storage.list_suppressions(TENANT)
    assert {"per.privat@gmail.com", "vd@nordiskaverktyg.se"} <= sparrade


def test_provningen_av_svarsadressen():
    from app.leads.svarsadress import mottagare, prova

    kontakt, webb = "vd@alfabygg.se", "https://www.alfabygg.se"
    assert prova("sara@alfabygg.se", kontaktadress=kontakt, webbplats=webb) is None
    assert prova("sara@mail.alfabygg.se", kontaktadress=kontakt, webbplats=webb) is None
    assert prova("VD@alfabygg.se", kontaktadress=kontakt, webbplats=webb) == "samma"
    assert prova("faktura@alfabygg.se", kontaktadress=kontakt, webbplats=webb) == "funktionsadress"
    assert prova("noreply@alfabygg.se", kontaktadress=kontakt, webbplats=webb) == "robot"
    assert prova("sara@alfabygg.se", kontaktadress=kontakt, webbplats=webb, sparrade={"sara@alfabygg.se"}) == "sparrad"
    assert prova("sara@gmail.com", kontaktadress="per@gmail.com", webbplats=None) == "gratisdoman"
    assert prova("sara@betabygg.se", kontaktadress=kontakt, webbplats=webb) == "annan_doman"
    assert prova("", kontaktadress=kontakt, webbplats=webb) == "saknas"
    assert mottagare({"mottagare": "a@b.se", "prospect_email": "c@b.se"}) == "a@b.se"
    assert mottagare({"svarsadress": None, "prospect_email": "c@b.se"}) == "c@b.se"
    assert mottagare(None) == ""


@pytest.mark.anyio
async def test_autosvar_fran_kollega_byter_aldrig_svarsadress():
    """En frånvaroavisering eller en kvittens är ingen som svarat: tråden
    behåller sin adress, vad koden eller modellen än säger."""
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    resultat, _ = await _kor_fran(
        storage, thread_id, "Vi har tagit emot ditt meddelande och återkommer så snart vi kan.", {},
        avsandare="sara.lind@nordiskaverktyg.se", namn="Sara Lind",
    )
    assert resultat["klass"] == "autosvar" and resultat["annan_avsandare"] == "autosvar"
    assert not (await storage.get_outreach_thread(TENANT, thread_id)).get("svarsadress")
    # Modellens autosvar (koden missade) byter tillbaka adressen.
    resultat, _ = await _kor_fran(
        storage, thread_id, "Hej.", {"sa:call-summary": {"klass": "autosvar"}},
        avsandare="per.berg@nordiskaverktyg.se", namn="Per Berg",
    )
    assert resultat["annan_avsandare"] is None, "Koden såg inget autosvar: adressen sattes först."
    trad = await storage.get_outreach_thread(TENANT, thread_id)
    assert not trad.get("svarsadress") and trad["mottagare"] == "vd@nordiskaverktyg.se"
    assert resultat["mottagare"] == "vd@nordiskaverktyg.se"
