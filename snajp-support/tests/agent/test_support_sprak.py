"""Svar på kundens språk (bd snipe-xtr).

Språkvalet är kundens (tenantens) inställning; språket i ett samtal är
triagens bedömning, med förra turens språk som reserv och svenska som
standard i varje tveksamhet. De fasta texterna finns på svenska och engelska.
"""

import pytest

from app.agent import support_regler, support_texter
from app.storage.memory import MemoryStorage

TENANT = "00000000-0000-4000-a000-000000000001"


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _inst(sprak="kundens"):
    return support_regler.normalisera({"sprak": sprak})


def test_kundens_sprak_foljer_triagens_signal_bland_svenska_och_engelska():
    assert support_regler.svarsprak(_inst(), "en") == "en"
    assert support_regler.svarsprak(_inst(), "EN-gb") == "en"


def test_andra_sprak_an_svenska_och_engelska_far_svenska():
    """Sebbe 2026-10-06: Snajp erbjuder svenska och engelska, inget annat."""
    assert support_regler.svarsprak(_inst(), "DE") == "sv"
    assert support_regler.svarsprak(_inst(), "ar-SA") == "sv"
    assert support_regler.utanfor_sprakstodet("de") is True
    assert support_regler.utanfor_sprakstodet("en") is False
    assert support_regler.utanfor_sprakstodet(None) is False


def test_svenska_vinner_varje_tveksamhet():
    assert support_regler.svarsprak(_inst(), None) == "sv"
    assert support_regler.svarsprak(_inst(), "") == "sv"
    assert support_regler.svarsprak(_inst(), "123") == "sv"
    assert support_regler.svarsprak(_inst(), {"en": 1}) == "sv"


def test_forra_turens_sprak_bar_ett_samtal_utan_signal():
    """Ett "ok" mitt i ett engelskt samtal ska inte slå om till svenska."""
    assert support_regler.svarsprak(_inst(), None, tidigare="en") == "en"
    # Ett byte till ett språk utanför stödet ger svenska, inte förra turens.
    assert support_regler.svarsprak(_inst(), "fr", tidigare="en") == "sv"


def test_alltid_svenska_ar_alltid_svenska():
    assert support_regler.svarsprak(_inst("svenska"), "en", tidigare="en") == "sv"


def test_standard_ar_kundens_sprak_och_okant_val_faller_tillbaka():
    assert support_regler.STANDARD["sprak"] == "kundens"
    assert support_regler.normalisera({"sprak": "klingon"})["sprak"] == "kundens"
    assert support_regler.spraknamn("en") == "engelska"
    assert support_regler.spraknamn("xx") == "xx"


def test_fasta_texter_finns_pa_bada_spraken_och_faller_pa_engelska():
    for nyckel in support_texter.NYCKLAR:
        svensk = support_texter.text(nyckel, "sv")
        engelsk = support_texter.text(nyckel, "en")
        assert svensk and engelsk and svensk != engelsk, nyckel
        # Ett tredje språk får den engelska texten, inte den svenska.
        assert support_texter.text(nyckel, "de") in support_texter._TEXTER["en"][nyckel]
    assert support_texter.text("kvittens", None) in support_texter._TEXTER["sv"]["kvittens"]


@pytest.mark.anyio
async def test_samtalslaget_bar_spraket():
    storage = MemoryStorage()
    kund = await storage.find_or_create_customer(TENANT, email="a@session.snajp.se", phone=None, name=None)
    assert (await storage.get_chat_state(TENANT, kund["id"]))["sprak"] is None
    await storage.save_chat_state(
        TENANT, kund["id"], lage="agent", misslyckade_i_rad=0, erbjod_manniska=False, sprak="en"
    )
    assert (await storage.get_chat_state(TENANT, kund["id"]))["sprak"] == "en"


# -- Agenten svarar på kundens språk ---------------------------------------

import json  # noqa: E402
import re  # noqa: E402
from unittest.mock import AsyncMock, patch  # noqa: E402

from app.agent.support_agent import run_support_agent  # noqa: E402
from app.config import get_settings  # noqa: E402


@pytest.fixture(autouse=True)
def _fake_key(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "deepseek")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key-not-a-real-credential-000000")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


class _LLM:
    def __init__(self, triage: dict | None = None, draft: str = "You can pay by card or Swish."):
        self.calls: list[str] = []
        self.user_by_skill: dict[str, str] = {}
        self.triage = triage or {}
        self.draft = draft
        self.chat = self
        self.completions = self

    async def create(self, *, messages, **_):
        skill = re.search(r"styrs av skillen (\S+?),", messages[0]["content"]).group(1)
        self.calls.append(skill)
        self.user_by_skill[skill] = messages[1]["content"]
        payload = {"sources_used": ["kb"], "context_refs": ["context_pack"]}
        payload.update({
            "cs:ticket-triage": {
                "category": "betalning", "priority": "P3", "sentiment": 0.6, "escalate": False,
                "inom_amnesomradet": True, **self.triage,
            },
            "cs:customer-research": {"findings": "ok", "confidence": 0.8, "kb_supports_answer": True,
                                     "behover_fortydligande": False},
            "cs:draft-response": {"draft": self.draft},
            "snajp:humanizer-svenska": {"final_reply": "Du kan betala med kort eller Swish."},
        }.get(skill, {}))
        message = type("M", (), {"content": json.dumps(payload, ensure_ascii=False)})()
        usage = type("U", (), {"prompt_tokens": 1, "completion_tokens": 1})()
        return type("R", (), {"choices": [type("C", (), {"message": message})()], "usage": usage})()


async def _tur(storage, llm, message, *, kund="k@session.snajp.se"):
    with patch("app.agent.step_runner.get_llm_client", return_value=llm), patch(
        "app.agent.support_agent.classify_cancellation_risk", new=AsyncMock(return_value=(0.0, 0.0))
    ):
        return await run_support_agent(
            storage, TENANT, message=message, subject="", channel="web",
            customer_email=kund, customer_name="Visitor", attachments=[],
        )


@pytest.mark.anyio
async def test_engelsk_kund_far_engelskt_svar_utan_svensk_humanisering():
    storage = MemoryStorage()
    llm = _LLM(triage={"sprak": "en", "sokfraga_sv": "betalsätt"})
    svar = await _tur(storage, llm, "How can I pay?")

    assert svar["sprak"] == "en"
    assert svar["reply"] == "You can pay by card or Swish."
    # Den svenska humaniseraren hade översatt tillbaka — den körs inte.
    assert "snajp:humanizer-svenska" not in llm.calls
    assert "engelska" in llm.user_by_skill["cs:draft-response"]
    samtal = await storage.get_chat_state(TENANT, svar["customer_id"])
    assert samtal["sprak"] == "en"


@pytest.mark.anyio
async def test_kunskapsbasen_soks_pa_svenska_nar_kunden_skriver_engelska():
    storage = MemoryStorage()
    fragor: list[str] = []

    async def spion(storage_, tenant_, fraga):
        fragor.append(fraga)
        return [{"title": "Betalsätt", "content": "Kort eller Swish.", "similarity": 0.9}]

    with patch("app.agent.support_agent._sok_kb", new=spion):
        await _tur(storage, _LLM(triage={"sprak": "en", "sokfraga_sv": "betalsätt"}), "How can I pay?")
    assert fragor[0] == "betalsätt"


@pytest.mark.anyio
async def test_alltid_svenska_ger_svenskt_svar_aven_till_engelsk_kund():
    storage = MemoryStorage()
    await storage.set_agent_settings(TENANT, agent_type="support", settings={"sprak": "svenska"})
    llm = _LLM(triage={"sprak": "en"})
    svar = await _tur(storage, llm, "How can I pay?")
    assert svar["sprak"] == "sv"
    assert "snajp:humanizer-svenska" in llm.calls
    assert "Returnera JSON: draft (svenska)." in llm.user_by_skill["cs:draft-response"]


@pytest.mark.anyio
async def test_kvittensen_under_overlamning_foljer_samtalets_sprak():
    storage = MemoryStorage()
    llm = _LLM(triage={"sprak": "en", "ber_om_manniska": True},
               draft="I'm bringing in a colleague who will take over here in the chat.")
    forsta = await _tur(storage, llm, "Can I talk to a human?")
    assert forsta["escalated"] is True

    # "Hello?" är sedan 2026-10-05 en FRÅGA (besvaras i gästläge) — en ren
    # bekräftelse är det som kvitteras, och kvittensen ska följa språket.
    andra = await _tur(storage, _LLM(), "ok thanks")
    assert andra["reply"] in support_texter._TEXTER["en"]["kvittens"]


@pytest.mark.anyio
async def test_icke_svenskt_utkast_ber_om_ett_strangfalt_och_tal_mallformatet():
    """Kundtest på dev 2026-09-19: på engelska följde utkaststeget skillens
    mejlmall ({"To", "Re", "Draft response text", "Notes for You"}) i stället
    för JSON-fältet draft, och ett korrekt svar byttes mot reservtexten. Två
    lager: instruktionen ber uttryckligen om ETT strängfält (här), och
    avläsningen tål mallformatet ändå (_textfalt, 7da19bb)."""
    storage = MemoryStorage()
    llm = _LLM(triage={"sprak": "en", "sokfraga_sv": "leverans"})
    mall = {
        "To": "Customer",
        "Re": "Delivery",
        "Draft response text": "Your order is delivered by PostNord.",
        "Notes for You": {"tone": "friendly"},
    }
    llm.draft = mall  # type: ignore[assignment]
    svar = await _tur(storage, llm, "Which carrier is delivering it?")

    prompt = llm.user_by_skill["cs:draft-response"]
    assert "Returnera JSON med fältet draft: EN sträng" in prompt
    assert "Inte skillens mallformat" in prompt
    assert svar["reply"] == "Your order is delivered by PostNord."


@pytest.mark.anyio
async def test_tysk_kund_far_svenskt_svar_som_namner_sprakstodet():
    storage = MemoryStorage()
    llm = _LLM(triage={"sprak": "de", "sokfraga_sv": "betalsätt"})
    svar = await _tur(storage, llm, "Wie kann ich bezahlen?")

    assert svar["sprak"] == "sv"
    uppgift = llm.user_by_skill["cs:draft-response"]
    assert "Kunden skriver på tyska" in uppgift
    assert "svenska eller engelska" in uppgift


# -- Ordkontrollen: tydlig engelska vinner över triagens "sv" ------------------
#
# Provfrågorna till hjälpens agent i main 2026-11-30: "How do I add a product
# for Iris?" fick svar på svenska. Triagen ska svara "sv" när den är osäker, och
# bedömde en kort fråga som osäker. Ordkontrollen är avgjord i kod: den slår bara
# om från svenska, och bara när texten bär engelska ord och inga svenska.


@pytest.mark.parametrize(
    "text",
    [
        "How do I add a product for Iris?",
        "What is the price?",
        "Where can I see my invoices",
        "Can you help me with the settings please",
        "I would like to change my password",
    ],
)
def test_tydlig_engelska_kanns_igen(text):
    assert support_regler.tydlig_engelska(text) is True


@pytest.mark.parametrize(
    "text",
    [
        "Hur lägger jag till en produkt för Iris?",
        "Vad kostar det?",
        "ok",
        "Thanks",                       # ett ord räcker inte: förra turens språk får avgöra
        "Hi",
        "Hej, how are you?",            # svenskt ord i texten: svenska vinner tveksamheten
        "Kan ni skicka the report?",
        "Hur funkar Snajp Leads?",      # produktnamn på engelska gör inte frågan engelsk
        "Wie kann ich bezahlen?",       # tyska är inte engelska
        "",
        "   ",
        "12345 !!!",
    ],
)
def test_annat_an_tydlig_engelska_lamnas_at_triagen(text):
    assert support_regler.tydlig_engelska(text) is False


def test_ordkontrollen_slar_bara_om_fran_svenska():
    eng = "How do I add a product for Iris?"
    assert support_regler.signal_med_ordkontroll("sv", eng) == "en"
    assert support_regler.signal_med_ordkontroll(None, eng) == "en"
    assert support_regler.signal_med_ordkontroll("", eng) == "en"
    # Triagen sa något annat än svenska: det står kvar (tyska ger svenska i svarsprak, som förut).
    assert support_regler.signal_med_ordkontroll("de", eng) == "de"
    assert support_regler.signal_med_ordkontroll("en", "Hur gör jag?") == "en"
    # Svensk text rörs aldrig.
    assert support_regler.signal_med_ordkontroll("sv", "Hur gör jag?") == "sv"
    assert support_regler.signal_med_ordkontroll(None, "ok") is None


@pytest.mark.anyio
async def test_kort_engelsk_fraga_far_engelskt_svar_fast_triagen_sa_svenska():
    storage = MemoryStorage()
    llm = _LLM(triage={"sprak": "sv", "sokfraga_sv": "lägga till produkt"})
    svar = await _tur(storage, llm, "How do I add a product for Iris?")

    assert svar["sprak"] == "en"
    assert "snajp:humanizer-svenska" not in llm.calls
    assert "engelska" in llm.user_by_skill["cs:draft-response"]


@pytest.mark.anyio
async def test_svensk_fraga_far_svenskt_svar_som_forut():
    storage = MemoryStorage()
    llm = _LLM(triage={"sprak": "sv", "sokfraga_sv": "betalsätt"})
    svar = await _tur(storage, llm, "Hur betalar jag?")
    assert svar["sprak"] == "sv"


@pytest.mark.anyio
async def test_alltid_svenska_galler_ocksa_tydlig_engelska():
    storage = MemoryStorage()
    await storage.set_agent_settings(TENANT, agent_type="support", settings={"sprak": "svenska"})
    llm = _LLM(triage={"sprak": "sv", "sokfraga_sv": "lägga till produkt"})
    svar = await _tur(storage, llm, "How do I add a product for Iris?")
    assert svar["sprak"] == "sv"


# -- Mejlvägen (planen 2026-12-04, del D) --------------------------------------


@pytest.mark.parametrize("text", [
    "I'd rather talk to a real person, can you connect me to someone?",
    "Can I speak to a human please?",
    "Please let me talk with a member of your team.",
    "I want a real human, not a bot.",
    "Could you call me back tomorrow?",
])
def test_engelsk_begaran_om_en_manniska_kanns_igen(text):
    assert support_regler.ber_om_manniska(text) is True


@pytest.mark.parametrize("text", [
    "I don't need to talk to anyone, just tell me the delivery time.",
    "Are you a real person?",
    "How do I contact customer service about my order?",
    "Thanks for the help!",
])
def test_engelska_som_inte_ar_en_begaran_eskalerar_inte(text):
    assert support_regler.ber_om_manniska(text) is False


def test_svenska_begaran_kanns_igen_som_forut():
    assert support_regler.ber_om_manniska("Jag vill prata med en människa.") is True
    assert support_regler.ber_om_manniska("Jag behöver inte prata med någon.") is False


@pytest.mark.anyio
async def test_mejlets_svarsprak_foljer_chattens_regel():
    from app.email_pipeline.processor import AI_UPPLYSNING, _svarsprak

    storage = MemoryStorage()
    engelskt = {"subject": "Delivery", "body_text": "How long does delivery take? I need it this week."}
    assert await _svarsprak(storage, TENANT, engelskt) == "en"
    blandat = {"subject": "Leverans", "body_text": "Hej! How long tar leveransen, thanks?"}
    assert await _svarsprak(storage, TENANT, blandat) == "sv"
    # Ett svenskt svar som citerar vår engelska upplysning är fortfarande svenskt,
    # och ett engelskt svar som citerar den svenska är fortfarande engelskt.
    citerat = {"subject": "Re: Leverans", "body_text": f"Tack, det löste sig.\n\n> {AI_UPPLYSNING['en']}"}
    assert await _svarsprak(storage, TENANT, citerat) == "sv"
    citerat_en = {"subject": "Re: Delivery", "body_text": f"Thanks, how do I track it?\n\n> {AI_UPPLYSNING['sv']}"}
    assert await _svarsprak(storage, TENANT, citerat_en) == "en"
    await storage.set_agent_settings(TENANT, agent_type="support", settings={"sprak": "svenska"})
    assert await _svarsprak(storage, TENANT, engelskt) == "sv"


@pytest.mark.anyio
async def test_mejlvagen_soker_kunskapsbasen_pa_svenska_nar_mejlet_ar_engelskt():
    """Samma steg som chatten (testet ovan om kunskapsbasen): ett engelskt mejl
    söks med en svensk sökfråga, och utkastet får svarsspråket och kundens
    inställningar."""
    from app.email_pipeline import processor

    storage = MemoryStorage()
    sokningar: list[str] = []
    riktig = storage.search_kb

    async def spion(tenant_id, query, embedding=None, **kw):
        sokningar.append(query)
        return await riktig(tenant_id, query, embedding=embedding, **kw)

    storage.search_kb = spion  # type: ignore[method-assign]
    fangat: dict = {}

    async def fake_llm(**kwargs):
        fangat.update(kwargs)
        return {"draft_reply": "x", "escalate": False}

    svenska = AsyncMock(return_value={"sokfraga_sv": "betalsätt betalningsmetoder", "delfragor": ["faktura"]})
    with patch("app.agent.embeddings.embed_text", new=AsyncMock(return_value=None)), patch(
        "app.agent.triage.triage_email_llm", new=fake_llm
    ), patch("app.agent.triage.svenska_sokfragor", new=svenska):
        await processor._triage_email(
            storage, TENANT,
            {"subject": "Payment", "body_text": "How can I pay? Can I pay by invoice?", "from_email": "a@example.invalid"},
            [], sprak="en",
        )
    assert sokningar[0] == "betalsätt betalningsmetoder"
    assert "faktura" in sokningar
    assert not any("How can I pay" in s for s in sokningar)
    assert fangat["sprak"] == "en"
    assert fangat["installningar"]["sprak"] == "kundens"


@pytest.mark.anyio
async def test_svenskt_mejl_far_ingen_extra_sokfraga():
    from app.email_pipeline import processor

    svenska = AsyncMock(side_effect=AssertionError("ett svenskt mejl ska inte översättas"))

    async def fake_llm(**kwargs):
        return {"draft_reply": "x", "escalate": False}

    with patch("app.agent.embeddings.embed_text", new=AsyncMock(return_value=None)), patch(
        "app.agent.triage.triage_email_llm", new=fake_llm
    ), patch("app.agent.triage.svenska_sokfragor", new=svenska):
        await processor._triage_email(
            MemoryStorage(), TENANT,
            {"subject": "Betalning", "body_text": "Hur betalar jag?", "from_email": "a@example.invalid"}, [],
        )
    svenska.assert_not_awaited()


class _TriageLLM:
    def __init__(self):
        self.messages: list = []
        self.chat = self
        self.completions = self

    async def create(self, *, messages, **_):
        self.messages = messages
        payload = {"beslut": "SVARA", "kategori": "ovrigt", "svarsutkast": "x", "confidence": 0.5}
        message = type("M", (), {"content": json.dumps(payload)})()
        return type("R", (), {"choices": [type("C", (), {"message": message})()]})()


@pytest.mark.anyio
@pytest.mark.parametrize("sprak,installning,uppgift,signatur,tillatna", [
    ("en", "kundens", "SVARSSPRÅK: engelska", "\"Kind regards,\"", "om det finns i `svenska och engelska"),
    ("sv", "kundens", "SVARSSPRÅK: svenska", "\"Vänliga hälsningar,\"", "om det finns i `svenska och engelska"),
    ("sv", "svenska", "SVARSSPRÅK: svenska", "\"Vänliga hälsningar,\"", "om det finns i `svenska`"),
])
async def test_triagen_sager_svarsspraket_och_far_kundens_installningar(sprak, installning, uppgift, signatur, tillatna):
    from app import textkvalitet
    from app.agent import triage

    llm = _TriageLLM()
    with patch("app.agent.triage.get_llm_client", return_value=llm):
        await triage.triage_email_llm(
            sender="a@example.invalid", subject="Payment", body="How can I pay? 19121212-1212",
            kb_articles=[], sprak=sprak, installningar=_inst(installning),
        )
    system, anvandare = llm.messages[0]["content"], llm.messages[1]["content"]
    assert uppgift in anvandare
    assert textkvalitet.sprakregler(sprak) in anvandare
    assert signatur in system
    assert tillatna in system
    assert "19121212-1212" not in anvandare  # maskeringen håller
