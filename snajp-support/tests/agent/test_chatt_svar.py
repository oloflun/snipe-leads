"""Del 2 av chattwidgeten (docs/PLAN-CHATT-SVAR-2026-12-03.md): fylligare svar
närmare frågan.

- Längden följer frågan: grundprompten och överlagret säger samma sak.
- Triagen ger 2–4 sökord och delfrågor; varje delfråga söks för sig och får
  sina egna artiklar i underlaget.
- Svarssteget ombeds besvara varje delfråga.
- Chatten hämtar fem träffar per sökfråga och högst åtta artiklar; mejlflödet
  har kvar sitt tak.

Mockar bara nätverksgränsen, som tests/agent/test_support_grundprompt.py.
"""

from pathlib import Path
from unittest.mock import patch

import pytest

from app.agent import support_agent
from app.agent.support_agent import _normalisera_triage, _rattvis_ihopslagning
from app.storage.memory import MemoryStorage
from evals import bedomning
from tests.agent.test_support_grundprompt import TENANT, _LLM, _tur, _fake_key  # noqa: F401

ROT = Path(__file__).resolve().parents[3]


@pytest.fixture
def anyio_backend():
    return "asyncio"


# -- Längden ------------------------------------------------------------------


def test_grundprompten_later_langden_folja_fragan():
    text = (ROT / "agent-core/prompts/support-systemprompt.md").read_text(encoding="utf-8")
    assert "40–120 ord" not in text
    assert "**Längd efter frågan.**" in text
    assert "en till tre meningar" in text
    assert "200 ord" in text
    assert "1 400 tecken" in text


def test_overlagret_sager_samma_sak_som_grundprompten():
    text = (ROT / "agent-core/overlays/support-conversation.md").read_text(encoding="utf-8")
    assert "## Längd och förklaring" in text
    assert "en till tre meningar" in text
    assert "200 ord" in text
    assert "1 400 tecken" in text
    assert "aldrig ur dig" in text


@pytest.mark.anyio
async def test_langdregeln_nar_svarssteget_och_humaniseraren():
    llm = _LLM()
    await _tur(MemoryStorage(), llm, "Hur gör jag en retur?")
    for skill in ("cs:draft-response", "snajp:humanizer-svenska"):
        assert "## Längd och förklaring" in llm.system_by_skill[skill], skill


def test_evalsvitens_formattak_rymmer_ett_forklarande_svar():
    assert bedomning.SUPPORT_MAX_TECKEN == 1450
    svar = ("Så här gör du en retur. " * 58)[:1400]
    kriterier = bedomning.bedom_support({"utfall": "svar"}, {"reply": svar})
    assert kriterier["format"] is True


# -- Triagen ------------------------------------------------------------------


@pytest.mark.anyio
async def test_triagen_ber_om_flera_sokord_och_delfragor():
    llm = _LLM()
    await _tur(MemoryStorage(), llm, "Hur gör jag en retur?")
    uppgift = llm.user_by_skill["cs:ticket-triage"]
    assert "2–4 sökord" in uppgift
    assert "delfragor" in uppgift


@pytest.mark.parametrize(
    ("ratt", "vantat"),
    [
        (["Hur gör jag en retur?", "Vad kostar frakten?"], ["Hur gör jag en retur?", "Vad kostar frakten?"]),
        (["retur", "frakt", "betalning", "presentkort"], ["retur", "frakt", "betalning"]),
        (["  retur   villkor ", "Retur villkor", "frakt"], ["retur villkor", "frakt"]),
        (["bara en fråga"], []),
        ("retur", []),
        (None, []),
        ([1, True, "retur", {"x": 1}, "frakt"], ["retur", "frakt"]),
    ],
)
def test_delfragorna_normaliseras(ratt, vantat):
    assert _normalisera_triage({"delfragor": ratt})["delfragor"] == vantat


def test_delfragorna_finns_aven_nar_triagen_saknar_dem():
    assert _normalisera_triage({})["delfragor"] == []
    assert _normalisera_triage("inte ett objekt")["delfragor"] == []


# -- Sökningen ----------------------------------------------------------------


async def _artiklar(storage):
    for titel, text in (
        ("Kalibrering av zylofon", "Zylofonen kalibreras varje år av en tekniker."),
        ("Garanti på kvartsur", "Kvartsuret har fem års garanti från leveransdagen."),
        ("Leverans till ö", "Till en ö utan bro levereras med båt inom tio dagar."),
    ):
        await storage.add_kb_article(TENANT, title=titel, content=text, category="ovrigt")


@pytest.mark.anyio
async def test_varje_delfraga_far_sina_artiklar():
    storage = MemoryStorage()
    await _artiklar(storage)
    llm = _LLM(overrides={"cs:ticket-triage": {
        "sokfraga_sv": "retur",
        "delfragor": ["zylofon kalibrering", "kvartsur garanti", "leverans ö båt"],
    }})
    svar = await _tur(storage, llm, "Hej! Tre saker: om zylofonen, om kvartsuret och om leveransen.")
    rubriker = {k["title"] for k in svar["kb_sources"]}
    assert {"Kalibrering av zylofon", "Garanti på kvartsur", "Leverans till ö"} <= rubriker
    assert len(svar["kb_sources"]) <= support_agent.KB_TAK


@pytest.mark.anyio
async def test_delfragorna_soks_utan_embedding():
    storage = MemoryStorage()
    sokningar: list[tuple[str, bool, int]] = []
    original = storage.search_kb

    async def spion(tenant_id, query, embedding=None, limit=3):
        sokningar.append((query, embedding is not None, limit))
        return await original(tenant_id, query, embedding=embedding, limit=limit)

    llm = _LLM(overrides={"cs:ticket-triage": {"delfragor": ["zylofon", "kvartsur"]}})
    with patch.object(storage, "search_kb", new=spion), patch(
        "app.agent.embeddings.embed_text", return_value=[0.1, 0.2]
    ):
        await _tur(storage, llm, "Om zylofonen och om kvartsuret?")
    delar = [s for s in sokningar if s[0] in ("zylofon", "kvartsur")]
    assert len(delar) == 2
    assert all(not med_embedding for _, med_embedding, _ in delar)
    assert all(limit == support_agent.KB_TRAFFAR_PER_FRAGA == 5 for _, _, limit in sokningar)


@pytest.mark.anyio
async def test_en_delfragas_trasiga_sokning_faller_inte_svaret():
    storage = MemoryStorage()
    await _artiklar(storage)
    original = storage.search_kb

    async def trasig(tenant_id, query, embedding=None, limit=3):
        if query == "kvartsur garanti":
            raise RuntimeError("databasen svarade inte")
        return await original(tenant_id, query, embedding=embedding, limit=limit)

    llm = _LLM(overrides={"cs:ticket-triage": {"delfragor": ["zylofon kalibrering", "kvartsur garanti"]}})
    with patch.object(storage, "search_kb", new=trasig):
        svar = await _tur(storage, llm, "Om zylofonen och om kvartsuret?")
    assert "Kalibrering av zylofon" in {k["title"] for k in svar["kb_sources"]}
    assert svar["reply"]


def test_hopslagningen_ger_varje_fraga_en_plats_innan_taket():
    hela = [{"id": f"h{i}", "title": f"Allmän {i}"} for i in range(8)]
    per_fraga = [[{"id": "a", "title": "A"}], [{"id": "b", "title": "B"}], [{"id": "c", "title": "C"}]]
    ut = _rattvis_ihopslagning(hela, per_fraga, 8)
    titlar = [a["title"] for a in ut]
    assert titlar[:4] == ["Allmän 0", "A", "B", "C"]
    assert len(ut) == 8


def test_taken():
    from app.email_pipeline.processor import KB_TAK_MEJL

    assert support_agent.KB_TAK == 8
    assert support_agent.MAX_DELFRAGOR == 3
    assert KB_TAK_MEJL == 7


# -- Svarssteget --------------------------------------------------------------


@pytest.mark.anyio
async def test_svarssteget_ombeds_besvara_varje_delfraga():
    llm = _LLM(overrides={"cs:ticket-triage": {"delfragor": ["Hur gör jag en retur?", "Vad kostar frakten?"]}})
    await _tur(MemoryStorage(), llm, "Hur gör jag en retur, och vad kostar frakten?")
    uppgift = llm.user_by_skill["cs:draft-response"]
    assert "Kunden ställer flera frågor: 1) Hur gör jag en retur?; 2) Vad kostar frakten?" in uppgift
    assert "ett kort stycke per fråga" in uppgift


@pytest.mark.anyio
async def test_en_enda_fraga_ger_ingen_uppdelning():
    llm = _LLM(overrides={"cs:ticket-triage": {"delfragor": ["Hur gör jag en retur?"]}})
    await _tur(MemoryStorage(), llm, "Hur gör jag en retur?")
    assert "flera frågor" not in llm.user_by_skill["cs:draft-response"]


@pytest.mark.anyio
async def test_overlamning_far_ingen_uppdelning():
    llm = _LLM(overrides={"cs:ticket-triage": {
        "ber_om_manniska": True, "delfragor": ["retur", "frakt"],
    }})
    await _tur(MemoryStorage(), llm, "Jag vill prata med en människa om retur och frakt.")
    assert "flera frågor" not in llm.user_by_skill["cs:draft-response"]
