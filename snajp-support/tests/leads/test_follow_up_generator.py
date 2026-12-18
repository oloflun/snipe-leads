"""Uppföljningsgeneratorn: due-policyn som ren funktion, och svepet mot
MemoryStorage med run_step fejkad vid nätverksgränsen."""

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest

from app.leads.follow_up_generator import (
    FOLLOW_UP_DELAYS,
    MAX_OUTBOUND,
    forfaller,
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


def test_tyst_trad_efter_fyra_vardagar_ar_forfallen():
    """NU är en onsdag: ett mejl från torsdagen innan har fyra vardagar på sig,
    ett från fredagen bara tre (helgen räknas inte, 2026-12-13)."""
    torsdag = _trad(last_outbound_sent_at=(NU - timedelta(days=6)).isoformat())
    assert [(t["id"], seq) for t, seq in trad_som_ar_forfallna([torsdag], now=NU)] == [("t-1", 1)]
    assert trad_som_ar_forfallna([_trad()], now=NU) == []


def test_roda_dagar_raknas_inte_som_vantan():
    # Onsdag 23 december: julafton, juldagen, helgen och nyårsafton hoppas över.
    assert forfaller(datetime(2026, 12, 23, 10, 0, tzinfo=timezone.utc), 1) == datetime(
        2027, 1, 4, 10, 0, tzinfo=timezone.utc
    )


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


def test_sekvensen_tar_slut_vid_kundens_max():
    """Standard är två uppföljningar (Sebbe 2026-12-13); kunden kan välja 0–4."""
    def nummer(skickade, automation=None):
        trad = _trad(outbound_sent_count=skickade, last_outbound_sent_at=(NU - timedelta(days=60)).isoformat())
        return [seq for _, seq in trad_som_ar_forfallna([trad], now=NU, automation=automation)]

    assert [nummer(n) for n in (1, 2, 3, 4)] == [[1], [2], [], []]
    assert nummer(3, {"max_uppfoljningar": 4}) == [3]
    assert nummer(MAX_OUTBOUND, {"max_uppfoljningar": 4}) == []
    assert nummer(1, {"max_uppfoljningar": 0}) == []


def test_senare_steg_kraver_langre_tystnad():
    """Steg 2 förfaller efter 6 vardagar, inte 4 — stigande avstånd."""
    for dagar, forvantat in ((7, []), (8, [("t-1", 2)])):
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
                "body": f"{halsning} Du godkänner varje svar själv. Vill du se hur det ser ut?",
            },
            "snajp:humanizer-svenska": {
                "final_subject": "Kort uppföljning",
                "final_body": f"{halsning} Du godkänner varje svar själv. Vill du se hur det ser ut?",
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
        last_outbound_sent_at=(NU - timedelta(days=9)).isoformat(),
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


# -- Tonen och längden (Sebbe 2026-12-13) ---------------------------------


def _fynd(text, sekvens=1, max_uppfoljningar=2):
    from app.leads.follow_up_generator import _stilfynd

    return _stilfynd({"subject": "X", "body": text}, villkor=None, produkt=None, bolag="Alfa AB", amne_i_kod=True,
                     andra=[], sekvens=sekvens, max_uppfoljningar=max_uppfoljningar)


def test_malets_ton_passerar_och_paminnelsen_falls():
    bra = (
        "Hej Anna,\n\nJag såg att ni rekryterar tre säljare just nu. Där brukar tiden gå åt till att hitta rätt bolag "
        "att ringa. Vill du att jag tar fram tio förslag att titta på, så ser du hur det funkar?"
    )
    assert _fynd(bra) == []
    daligt = (
        "Hej Anna,\n\nJag ville bara höra om du hann läsa mitt förra mejl. Som tidigare nämnts kan vi hjälpa er. "
        "Vi ser fram emot ett fortsatt samarbete."
    )
    fynd = " ".join(_fynd(daligt))
    for del_ in ("påminnelse", "Som tidigare nämnts", "samarbete", "inget nästa steg"):
        assert del_.lower() in fynd.lower(), (del_, fynd)


def test_den_andra_uppfoljningen_ar_kortare_och_avskedet_saknar_fraga():
    lang = "Hej Anna,\n\n" + "Supportagenten svarar på mejlen åt er. " * 4 + "Vill du se den?"
    assert any("meningar" in f for f in _fynd(lang, sekvens=2))
    avsked = "Hej Anna,\n\nJag slutar höra av mig om det här nu. Blir det aktuellt är det bara att svara."
    assert _fynd(avsked, sekvens=4, max_uppfoljningar=4) == []
    assert any("nästa steg" in f for f in _fynd(avsked, sekvens=2))


@pytest.mark.anyio
async def test_ett_fallt_utkast_skrivs_om_en_gang_och_granskas_sedan():
    storage = MemoryStorage()
    await _skickad_trad(storage)
    storage.agent_settings[(TENANT, "leads")] = {"autonomy": "auto_send"}
    anrop = []
    grund = _stegsvar("Hej igen.")

    async def _utan_fraga(step, ledger, trace, **kwargs):
        anrop.append(step.skill)
        ut = await grund(step, ledger, trace, **kwargs)
        return {k: v.replace(" Vill du se hur det ser ut?", "") for k, v in ut.items()}

    rader = await _svep_vid(storage, NU, _utan_fraga)
    assert len(anrop) == 4, "Utkast och korrektur, och sedan högst ett varv till."
    assert rader[0]["queued"] is True and rader[0]["status"] == "awaiting_review"


@pytest.mark.anyio
async def test_en_platshallare_nar_aldrig_kon():
    storage = MemoryStorage()
    await _skickad_trad(storage)
    grund = _stegsvar()

    async def _med_hal(step, ledger, trace, **kwargs):
        ut = await grund(step, ledger, trace, **kwargs)
        return {k: v.replace("hur det ser ut", "hur [produkten] ser ut") for k, v in ut.items()}

    rader = await _svep_vid(storage, NU, _med_hal)
    assert rader[0]["queued"] is False and rader[0]["stoppad"]["ton"]


@pytest.mark.anyio
async def test_uppfoljningen_far_kundens_avslutning_och_aldrig_webbsignalerna():
    storage = MemoryStorage()
    thread_id = await _skickad_trad(storage)
    storage.agent_settings[(TENANT, "leads")] = {
        "svarston": {"ton": "avslappnad", "avslutning": "ha_det_fint"},
        "signatur": {"namn": "Sebastian", "foretag": "Snajp"},
    }
    sedda = []
    grund = _stegsvar()

    async def _lyssna(step, ledger, trace, *, task, case_context, **kwargs):
        sedda.append(case_context)
        return await grund(step, ledger, trace, task=task, case_context=case_context, **kwargs)

    underlag = {"citat": ["Vi söker tre säljare."], "webbsignaler": ["Sajten saknar mobilanpassning"],
                "research_evidence": ["Vi söker tre säljare.", "Sajten saknar mobilanpassning"]}

    async def _las(*_a, **_k):
        return dict(underlag)

    with patch("app.leads.follow_up_generator.sparad_research.las", new=_las):
        rader = await _svep_vid(storage, NU, _lyssna)
    assert rader[0]["queued"] is True, rader
    assert "Vi söker tre säljare." in sedda[0] and "mobilanpassning" not in sedda[0]
    utkast = await storage.get_pending_outreach_message(TENANT, thread_id)
    assert "Vänliga hälsningar" not in utkast["body"]


def test_ingangen_borjar_rakt_pa():
    """Provet 2026-12-14: "Med nio anställda i Göteborg kan Iris …" och "Hej Johan,\\n\\nni har jour"."""
    from app.leads import follow_up_generator as fug

    med = fug._tonfynd("Hej,\n\nMed er jour kan Iris hitta kunder. Vill ni se hur?", 2, 2, None)
    assert [f.hart for f in med if "Med …" in f.text] == [False]
    gissat = fug._tonfynd("Hej,\n\nI Göteborg är det fullt upp. Vill ni se hur?", 2, 2, None)
    assert any(f.hart and "gissning" in f.text for f in gissat)
    rakt = fug._tonfynd("Hej,\n\nNi har jour. Vill ni se hur Iris hittar kunder?", 2, 2, None)
    assert not [f for f in rakt if "Med …" in f.text]
    assert fug._GEMEN_FORST.sub(lambda m: m.group(1) + m.group(2).upper(), "Hej Johan,\n\nni har jour.") == "Hej Johan,\n\nNi har jour."


def test_bara_nyheter_om_bolaget_nar_prompten():
    """Omskrivningen i development 2026-12-14: "Postadressen i Göteborg är 417 07, och därifrån kan Iris …"."""
    from app.leads.follow_up_generator import _om_bolaget

    utan = _om_bolaget("Färghandel i Göteborg med fyra anställda. Grundat 1949.", ["Postadress: 417 07 Göteborg"])
    assert "Göteborg" not in utan and "Vi vet inget nytt" in utan
    med = _om_bolaget("Golvläggare i Umeå med 14 anställda. Har nyligen öppnat en butik i Skellefteå.", [])
    assert "Skellefteå" in med and "14 anställda" not in med
    assert "Vi vet inget nytt" in _om_bolaget("Servicebyrå med flyttstädning.", [])


def test_utan_nyhet_far_uppfoljningen_saga_vad_bolaget_gor_men_aldrig_registret():
    """Sebbe 2026-12-18: de omskrivna uppföljningarna var allmänna ("Iris tar
    fram nya företagskunder åt er …" i alla fem). Verksamheten får stå, inte
    siffrorna eller researchens omdöme."""
    from app.leads.follow_up_generator import _om_bolaget

    lage = ("Pelagia AB är ett konsultföretag i Umeå som specialiserar sig på naturmiljöfrågor och erbjuder "
            "biologiska analyser. Enligt allabolag.se har bolaget 12 anställda. Bolaget matchar Snajps kriterier.")
    text = _om_bolaget(lage, [])
    assert "naturmiljöfrågor" in text and "vad de gör" in text
    assert "12 anställda" not in text and "kriterier." not in text and "allabolag" not in text
