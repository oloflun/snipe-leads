"""Iris får leadets produkts säljfakta och företagets, inte hela kunskapsbasen.

P7 (planen 2026-12-04, instruktionens bilaga B punkt 9). Kontextpaketet byggs
en gång per körning och bär alla kundens säljfakta. Där leadets produkt är
känd (utkastet och uppföljningen) byts avsnittet mot det som gäller den
produkten plus hela företaget, och grundningsgrinden får samma avgränsade
paket: en siffra som bara står under en annan produkt är inte belagd för det
här mejlet.
"""

import json
from unittest.mock import patch

import pytest

from app.agent.leads_research_v2 import run_outreach_draft_v2
from app.leads import context_pack as cp
from app.leads.context_pack import KB_SALJ_RUBRIK, build_context_pack, for_produkt, galler_produkt
from app.leads.grounding_gate import build_permitted_facts
from app.storage.memory import MemoryStorage
from tests.agent.test_leads_v2_wiring import _FakeLLM, _fake_deepseek_key  # noqa: F401 — fixturen används av pytest

TENANT = "tenant-kb-produkt"
PRODUKTER = [
    {"namn": "Mobil växel", "nytta": "ett nummer till hela företaget"},
    {"namn": "Upphandling, för bolag med fler än 20 abonnemang", "nytta": "lägre telefonkostnad"},
]

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _ingen_korrektur(text, **_k):
    """Korrekturpasset har en egen klient (app/textkvalitet.py). Det hör inte
    till det som prövas här och ska inte nå nätet."""
    return text, True


async def _storage(produkter=PRODUKTER) -> MemoryStorage:
    storage = MemoryStorage()
    await storage.set_agent_settings(TENANT, agent_type="leads", settings={"produkter": list(produkter)})
    await storage.save_context_doc(
        TENANT,
        kind="product_marketing",
        content=(
            "Vi säljer telefoni till företag i Norrland. Mobil växel ger ett nummer till hela "
            "företaget, och upphandlingen pressar telefonkostnaden för bolag med många abonnemang. "
            "Det som skiljer oss från andra är att vi svarar själva, på plats i Umeå."
        ),
        source="test",
    )
    rader = [
        # (titel, text, slag, produkt)
        ("Mobil växel: Pris och villkor", "- Mobil växel kostar 149 kr per användare och månad.", "pris", "Mobil växel"),
        ("Upphandling: Bevis", "- Norrbygg sänkte sin telefonkostnad med 31 procent.", "bevis", "Upphandling"),
        ("Nordväxel: För vem", "- Vi arbetar med företag som har 5 till 200 anställda.", "malgrupp", None),
        # En tjänst som inte finns bland kundens produkter: föreslagen produkt.
        ("Kontaktcenter: Pris och villkor", "- Kontaktcenter kostar 495 kr per agent.", "pris", "Kontaktcenter"),
    ]
    for titel, text, slag, produkt in rader:
        await storage.add_kb_article(
            TENANT, title=titel, content=text, category="salj", slag=slag, produkt=produkt, ursprung="webbplats"
        )
    # Kundens egen säljartikel från före P7: utan slag och produkt.
    await storage.add_kb_article(TENANT, title="Avtalstid", content="Ingen bindningstid på något avtal.", category="salj")
    # Supporten hör inte hit alls.
    await storage.add_kb_article(TENANT, title="Leverans", content="Vi skickar inom 3 arbetsdagar.", category="leverans")
    return storage


async def test_paketet_bar_alla_saljfakta_innan_produkten_ar_kand():
    """Researchen väljer produkten och behöver därför se alla."""
    pack, _ = await build_context_pack(await _storage(), TENANT)
    for text in ("149 kr", "31 procent", "5 till 200", "495 kr", "Ingen bindningstid"):
        assert text in pack


async def test_leadets_produkt_och_foretaget_blir_kvar():
    storage = await _storage()
    pack, _ = await build_context_pack(storage, TENANT)
    smalt = await for_produkt(storage, TENANT, pack, "Mobil växel")
    assert f"### {KB_SALJ_RUBRIK}" in smalt
    assert "149 kr" in smalt
    assert "5 till 200" in smalt
    # Artikeln från före P7 saknar produkt och gäller därför hela företaget.
    assert "Ingen bindningstid" in smalt


async def test_andra_produkters_fakta_gar_bort():
    storage = await _storage()
    pack, _ = await build_context_pack(storage, TENANT)
    smalt = await for_produkt(storage, TENANT, pack, "Mobil växel")
    assert "31 procent" not in smalt
    assert "Norrbygg" not in smalt
    # En föreslagen produkt som kunden inte har är inte leadets produkt.
    assert "495 kr" not in smalt
    assert "Kontaktcenter" not in smalt


async def test_resten_av_paketet_ar_orort():
    storage = await _storage()
    pack, _ = await build_context_pack(storage, TENANT)
    smalt = await for_produkt(storage, TENANT, pack, "Mobil växel")
    fore = pack.split(f"### {KB_SALJ_RUBRIK}")[0]
    assert smalt.startswith(fore)
    assert "Vi säljer telefoni till företag i Norrland." in smalt
    assert "Vi skickar inom 3 arbetsdagar" not in smalt


async def test_produktnamnet_knyts_som_i_uttaget():
    """Artikeln bär kortformen ("Upphandling"), leadet kundens fulla namn."""
    storage = await _storage()
    pack, _ = await build_context_pack(storage, TENANT)
    smalt = await for_produkt(storage, TENANT, pack, PRODUKTER[1]["namn"])
    assert "31 procent" in smalt
    assert "149 kr" not in smalt
    assert "5 till 200" in smalt


async def test_utan_kand_produkt_ar_paketet_oforandrat():
    storage = await _storage()
    pack, _ = await build_context_pack(storage, TENANT)
    assert await for_produkt(storage, TENANT, pack, None) == pack
    assert await for_produkt(storage, TENANT, pack, "  ") == pack


async def test_avsnittet_forsvinner_nar_inget_galler_leadet():
    storage = MemoryStorage()
    await storage.set_agent_settings(TENANT, agent_type="leads", settings={"produkter": PRODUKTER})
    await storage.add_kb_article(
        TENANT, title="Upphandling: Bevis", content="- Norrbygg sänkte kostnaden med 31 procent.",
        category="salj", slag="bevis", produkt="Upphandling", ursprung="webbplats",
    )
    pack, _ = await build_context_pack(storage, TENANT)
    assert KB_SALJ_RUBRIK in pack
    smalt = await for_produkt(storage, TENANT, pack, "Mobil växel")
    assert KB_SALJ_RUBRIK not in smalt
    assert "31 procent" not in smalt
    assert not smalt.endswith("\n")


async def test_ett_paket_utan_saljavsnitt_ar_oforandrat():
    storage = await _storage()
    eget = "## Kontextpaket\nICP: svensk e-handel."
    assert await for_produkt(storage, TENANT, eget, "Mobil växel") == eget


async def test_artiklar_som_andrats_sedan_paketet_byggdes():
    """Avsnittet står sist i paketet. Har en artikel kommit till eller ändrats
    sedan paketet byggdes byts avsnittet ändå, från rubriken och ut: en annan
    produkts fakta ska inte följa med för att en artikel hann ändras."""
    storage = await _storage()
    pack, _ = await build_context_pack(storage, TENANT)
    await storage.add_kb_article(
        TENANT, title="Upphandling: Pris och villkor", content="- Upphandlingen kostar 9 900 kr.",
        category="salj", slag="pris", produkt="Upphandling", ursprung="forslag",
    )
    smalt = await for_produkt(storage, TENANT, pack, "Mobil växel")
    assert "149 kr" in smalt
    assert "31 procent" not in smalt
    assert "9 900" not in smalt


async def test_grundningsgrinden_far_bara_leadets_produkts_siffror():
    storage = await _storage()
    pack, _ = await build_context_pack(storage, TENANT)
    smalt = await for_produkt(storage, TENANT, pack, "Mobil växel")
    facts = build_permitted_facts(
        context_pack=smalt, research_evidence=[], offer_summary="", brief="",
        tenant_name="Nordväxel", company_name="Prospekt AB",
    )
    assert "149SEK" in facts.numbers
    assert not any("495" in n for n in facts.numbers)
    assert not any(n.startswith("31") for n in facts.numbers)


async def test_ett_lagringsfel_tar_bort_avsnittet():
    """Går artiklarna inte att läsa är det okänt vilka som gäller leadet. Då
    utelämnas avsnittet: hellre mindre underlag än en annan produkts pris."""
    storage = await _storage()
    pack, _ = await build_context_pack(storage, TENANT)

    async def faller(*_a, **_k):
        raise RuntimeError("databasen svarar inte")

    with patch.object(storage, "list_kb", faller):
        smalt = await for_produkt(storage, TENANT, pack, "Mobil växel")
    assert KB_SALJ_RUBRIK not in smalt
    assert "495 kr" not in smalt
    assert smalt == pack.split(f"### {KB_SALJ_RUBRIK}")[0].rstrip()
    assert "Vi säljer telefoni till företag i Norrland." in smalt


def test_galler_produkt_regeln():
    produkter = PRODUKTER
    assert galler_produkt({"produkt": None}, "Mobil växel", produkter)
    assert galler_produkt({"produkt": ""}, "Mobil växel", produkter)
    assert galler_produkt({"produkt": "mobil-växel"}, "Mobil växel", produkter)
    assert galler_produkt({"produkt": "Upphandling"}, PRODUKTER[1]["namn"], produkter)
    assert not galler_produkt({"produkt": "Upphandling"}, "Mobil växel", produkter)
    assert not galler_produkt({"produkt": "Kontaktcenter"}, "Mobil växel", produkter)
    # Två produkter där den ena är början på den andra: var och en får sina egna.
    tva = [{"namn": "Mobil växel", "nytta": ""}, {"namn": "Mobil växel Pro", "nytta": ""}]
    assert not galler_produkt({"produkt": "Mobil växel Pro"}, "Mobil växel", tva)
    assert not galler_produkt({"produkt": "Mobil växel"}, "Mobil växel Pro", tva)
    assert galler_produkt({"produkt": "Mobil växel Pro"}, "Mobil växel Pro", tva)


async def test_isoleringen_mellan_kunder():
    """En annan kunds artiklar läses aldrig, inte ens med samma produktnamn."""
    storage = await _storage()
    await storage.add_kb_article(
        "tenant-annan", title="Mobil växel: Pris och villkor", content="- Mobil växel kostar 77 kr.",
        category="salj", slag="pris", produkt="Mobil växel", ursprung="webbplats",
    )
    pack, _ = await build_context_pack(storage, TENANT)
    smalt = await for_produkt(storage, TENANT, pack, "Mobil växel")
    assert "77 kr" not in smalt


async def test_utkastet_far_bara_leadets_produkts_fakta():
    """Hela vägen genom utkaststeget: modellen ser leadets produkts fakta och
    företagets, aldrig en annan produkts."""
    storage = await _storage()
    prospect = await storage.create_prospect(TENANT, company_name="Exempelbolaget")
    thread = await storage.ensure_outreach_thread(TENANT, prospect_id=prospect["id"])
    pack, _ = await build_context_pack(storage, TENANT)
    llm = _FakeLLM()
    with (
        patch("app.agent.step_runner.get_llm_client", return_value=llm),
        patch("app.textkvalitet.korrekturlas_llm", new=_ingen_korrektur),
    ):
        await run_outreach_draft_v2(
            storage, TENANT, thread_id=thread["id"], prospect_email="kundservice@exempelbolaget.se",
            tenant_name="Nordväxel", company_name="Exempelbolaget",
            offer_summary="Mobil växel · ett nummer till hela företaget",
            context_pack=pack, brief="",
            research_summary=json.dumps(
                {"company_summary": "Svensk e-handel.", "vald_produkt": {"namn": "Mobil växel", "nytta": "ett nummer"}}
            ),
            research_evidence=("Fri retur inom 30 dagar",),
            is_test=True,
        )
    assert llm.user_messages, "utkaststeget anropade aldrig modellen"
    sett = "\n".join(llm.user_messages)
    assert "149 kr" in sett
    assert "5 till 200" in sett
    assert "31 procent" not in sett
    assert "495 kr" not in sett


async def test_kb_salj_utan_produkt_ar_som_forut():
    """`_kb_salj` utan produkt ger alla säljartiklar, som före P7."""
    storage = await _storage()
    alla = await cp._kb_salj(storage, TENANT)
    for text in ("149 kr", "31 procent", "495 kr", "Ingen bindningstid"):
        assert text in alla
    assert "3 arbetsdagar" not in alla


async def test_uppfoljningen_far_bara_leadets_produkts_fakta():
    """Uppföljningen läser produkten ur trådens skickade mejl och får samma
    avgränsning som första mejlet."""
    from datetime import datetime, timedelta, timezone

    from app.agent.step_runner import StepResult
    from app.leads.follow_up_generator import generate_due_follow_ups

    nu = datetime(2026, 8, 26, 12, 0, tzinfo=timezone.utc)
    storage = await _storage()
    prospect = await storage.create_prospect(
        TENANT, company_name="Nordiska Verktyg AB", contact_email="vd@nordiskaverktyg.se"
    )
    thread = await storage.ensure_outreach_thread(TENANT, prospect_id=prospect["id"])
    forsta = await storage.queue_outreach_message(
        TENANT, thread_id=thread["id"], body="Hej, vår Mobil växel ger er ett nummer till hela företaget.",
        subject="Ett nummer", humanizer_variant="snajp:humanizer-svenska", scheduled_at=nu - timedelta(days=6),
    )
    await storage.mark_outreach_message_sent(TENANT, forsta["message"]["id"], (nu - timedelta(days=6)).isoformat())
    await storage.update_send_queue_status(TENANT, forsta["queue_item"]["id"], status="sent", gate_checks={})
    pack, _ = await build_context_pack(storage, TENANT)
    sett: list[str] = []

    async def _run_step(step, ledger, trace, *, task, case_context, **kwargs):
        sett.append(case_context)
        output = {
            "sa:draft-outreach": {"subject": "Kort uppföljning", "body": "Hej igen! Hann du fundera på växeln?"},
            "snajp:humanizer-svenska": {
                "final_subject": "Kort uppföljning", "final_body": "Hej igen! Hann du fundera på växeln?",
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

    with (
        patch("app.leads.follow_up_generator.run_step", new=_run_step),
        patch("app.textkvalitet.korrekturlas_llm", new=_ingen_korrektur),
    ):
        rader = await generate_due_follow_ups(storage, TENANT, now=nu, tenant_name="Nordväxel", context_pack=pack)
    assert len(rader) == 1, rader
    assert sett, "uppföljningen anropade aldrig modellen"
    underlag = sett[0]
    assert "149 kr" in underlag
    assert "5 till 200" in underlag
    assert "31 procent" not in underlag
    assert "495 kr" not in underlag


async def test_den_gamla_kedjan_far_samma_avgransning():
    """V1-kedjan är kodens standard där `LEADS_PIPELINE` inte är satt (lokalt).
    Den ska inte vara en väg runt regeln."""
    from app.agent.leads_agent import run_outreach_draft
    from tests.agent.test_leads_agent_wiring import _FakeLLM as _FakeLLMV1

    class Ser(_FakeLLMV1):
        sett: list[str] = []

        async def create(self, *, messages, **kwargs):
            Ser.sett.append(next((m["content"] for m in messages if m["role"] == "user"), ""))
            return await super().create(messages=messages, **kwargs)

    storage = await _storage()
    prospect = await storage.create_prospect(TENANT, company_name="Exempelbolaget")
    thread = await storage.ensure_outreach_thread(TENANT, prospect_id=prospect["id"])
    pack, _ = await build_context_pack(storage, TENANT)
    with (
        patch("app.agent.step_runner.get_llm_client", return_value=Ser()),
        patch("app.textkvalitet.korrekturlas_llm", new=_ingen_korrektur),
    ):
        await run_outreach_draft(
            storage, TENANT, thread_id=thread["id"], prospect_email="kundservice@exempelbolaget.se",
            tenant_name="Nordväxel", company_name="Exempelbolaget", offer_summary="Mobil växel",
            context_pack=pack, brief="Skriv ett kort första mejl.",
            research_summary=json.dumps({"vald_produkt": {"namn": "Mobil växel", "nytta": "ett nummer"}}),
            research_evidence=("Fri retur inom 30 dagar",),
            is_test=True,
        )
    assert Ser.sett, "utkaststeget anropade aldrig modellen"
    underlag = "\n".join(Ser.sett)
    assert "149 kr" in underlag
    assert "31 procent" not in underlag
    assert "495 kr" not in underlag
