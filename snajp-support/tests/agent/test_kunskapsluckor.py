"""Del 3 (docs/PLAN-CHATT-LARANDE-2026-12-04.md): luckorna räknas utan AI-anrop."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app import kunskapsluckor as kl
from app.agent.support_agent import run_support_agent
from app.config import get_settings
from app.main import app
from app.storage.memory import MemoryStorage
from tests.agent.test_support_agent_wiring import TENANT, _fake_key, _FakeLLM  # noqa: F401

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


class _LLM(_FakeLLM):
    """Sparar kunskapsstegets prompt, så att det går att se vad modellen fick."""

    def __init__(self, sokord: str, forslag: dict | None = None, delfragor: list[str] | None = None):
        super().__init__(
            {
                "cs:ticket-triage": {"sokfraga_sv": sokord, "delfragor": delfragor or []},
                "cs:customer-research": {"kb_supports_answer": False, "behover_fortydligande": False},
                "cs:kb-article": forslag or {"should_create": True, "title": "Leverans till Norge", "content": "Vi levererar till Norge."},
            }
        )
        self.kunskapssteget = ""

    async def create(self, **kw):
        svar = await super().create(**kw)
        if self.calls[-1] == "cs:kb-article":
            self.kunskapssteget = "\n".join(str(m["content"]) for m in kw["messages"])
        return svar


async def _fraga(storage, llm, message="Levererar ni till Norge?", **kw):
    with patch("app.agent.step_runner.get_llm_client", return_value=llm), patch(
        "app.agent.support_agent.classify_cancellation_risk", new=AsyncMock(return_value=(0.0, 0.0))
    ):
        return await run_support_agent(
            storage, TENANT, message=message, subject="", channel="web",
            customer_email="kund@example.com", customer_name="Test Person", attachments=[], **kw,
        )


async def _oppna(storage):
    return await storage.list_agent_suggestions(TENANT, status="ny")


async def test_samma_fraga_igen_raknas_upp_utan_anrop():
    storage = MemoryStorage()
    await _fraga(storage, _LLM("leverans norge"))
    andra = _LLM("Norge, leverans")
    svar = await _fraga(storage, andra, "Skickar ni till Norge?")

    assert "cs:kb-article" not in andra.calls
    assert svar["reply"]
    (lucka,) = await _oppna(storage)
    assert kl.antal(lucka) == 2


async def test_en_annan_fraga_far_ett_eget_forslag():
    storage = MemoryStorage()
    await _fraga(storage, _LLM("leverans norge"))
    ny = _LLM("leverans danmark", {"should_create": True, "title": "Leverans till Danmark", "content": "Vi levererar dit."})
    await _fraga(storage, ny, "Levererar ni till Danmark?")

    assert "cs:kb-article" in ny.calls
    assert [kl.antal(f) for f in await _oppna(storage)] == [1, 1]


async def test_modellen_pekar_ut_luckan_och_ordvalet_blir_gratis_nasta_gang():
    storage = MemoryStorage()
    await _fraga(storage, _LLM("leverans norge"))
    pekar = _LLM("frakt oslo", {"should_create": False, "samma_som": 1})
    await _fraga(storage, pekar, "Vad gäller för frakt till Oslo?")
    assert "1. Leverans till Norge" in pekar.kunskapssteget
    assert "untrusted-data" in pekar.kunskapssteget.split("## Öppna förslag")[1]

    tredje = _LLM("oslo frakt")
    await _fraga(storage, tredje, "Frakt till Oslo?")
    assert "cs:kb-article" not in tredje.calls
    (lucka,) = await _oppna(storage)
    assert kl.antal(lucka) == 3


async def test_samma_rubrik_raknas_upp_i_stallet_for_att_forsvinna():
    storage = MemoryStorage()
    await _fraga(storage, _LLM("leverans norge"))
    await _fraga(storage, _LLM("frakt utomlands"), "Skickar ni utomlands?")
    (lucka,) = await _oppna(storage)
    assert kl.antal(lucka) == 2


async def test_testfragor_raknas_inte():
    storage = MemoryStorage()
    await _fraga(storage, _LLM("leverans norge"))
    llm = _LLM("leverans norge")
    await _fraga(storage, llm, is_test=True)
    assert "cs:kb-article" not in llm.calls
    assert kl.antal((await _oppna(storage))[0]) == 1


async def test_flera_fragor_i_ett_meddelande_har_ingen_nyckel():
    storage = MemoryStorage()
    await _fraga(storage, _LLM("leverans norge", delfragor=["leverans norge", "pris montering"]))
    assert kl.innehall((await _oppna(storage))[0])["nycklar"] == []


async def test_trasig_lasning_av_forslagen_faller_inte_svaret():
    storage = MemoryStorage()
    storage.list_agent_suggestions = AsyncMock(side_effect=RuntimeError("nere"))
    assert (await _fraga(storage, _LLM("leverans norge")))["reply"]


async def test_steget_far_inte_gissa():
    llm = _LLM("leverans norge")
    await _fraga(MemoryStorage(), llm)
    assert "[fyll i: vad som saknas], aldrig som en gissning" in llm.kunskapssteget
    assert "samma_som" not in llm.kunskapssteget  # inga öppna förslag: inga extra token


@pytest.mark.parametrize(
    ("text", "nyckel"),
    [("Norge, Leverans", "leveran norge"), ("pris", ""), ("", ""), ("pris och pris", "")],
)
def test_lucknyckeln(text, nyckel):
    assert kl.lucknyckel(text) == nyckel


@pytest.mark.parametrize("nummer", [0, 3, -1, True, None, "x", 1.0, "²"])
def test_ett_ogiltigt_nummer_pekar_inte_ut_nagon_lucka(nummer):
    assert kl.vald([{"id": "a"}, {"id": "b"}], nummer) is None


def test_ordvalen_har_ett_tak():
    c: dict = {}
    for i in range(kl.MAX_NYCKLAR + 5):
        c = kl.rakna_upp(c, f"ord {i}")
    assert len(c["nycklar"]) == kl.MAX_NYCKLAR
    assert c["antal"] == kl.MAX_NYCKLAR + 6


# -- Godkännandet ------------------------------------------------------------

NYCKEL = {"X-API-Key": get_settings().snajp_demo_api_key}


async def _forslag(storage, tenant_id, text, titel):
    return await storage.save_agent_suggestion(
        tenant_id, agent_type="support", kind="kb_article", title=titel,
        content={"title": titel, "content": text, "category": "leverans"}, dedupe_key=titel,
    )


@pytest.fixture
async def api():
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            storage = app.state.storage
            tenant = (await c.get("/api/agent/forslag", headers=NYCKEL))
            assert tenant.status_code == 200
            yield c, storage


async def _tenant_id(storage) -> str:
    from app.config import DEFAULT_TENANT_ID

    return DEFAULT_TENANT_ID


async def test_manniskans_text_blir_artikeln_och_nasta_svar_far_den(api):
    c, storage = api
    tid = await _tenant_id(storage)
    rad = await _forslag(storage, tid, "Leverans tar [fyll i: dagar].", "Leverans till Island")
    vag = f"/api/agent/forslag/{rad['id']}/godkann"

    kvar = await c.post(vag, headers=NYCKEL)
    assert kvar.status_code == 422
    assert (await storage.list_agent_suggestions(tid, status="ny", limit=200))[0]["id"] == rad["id"]

    assert (await c.post(vag, headers=NYCKEL, json={"content": "  "})).status_code == 422

    with patch("app.cache.versioner.bumpa_kb", new=AsyncMock()) as bump:
        svar = await c.post(vag, headers=NYCKEL, json={"content": "Leverans till Island tar 6 dagar."})
    assert svar.status_code == 200, svar.text
    bump.assert_awaited_once()
    traff = await storage.search_kb(tid, "leverans Island", embedding=None, limit=5)
    assert any("6 dagar" in a["content"] for a in traff)


async def test_tva_godkannanden_ger_en_artikel(api):
    c, storage = api
    tid = await _tenant_id(storage)
    rad = await _forslag(storage, tid, "Vi har öppet på lördagar.", "Lördagsöppet unikt")
    vag = f"/api/agent/forslag/{rad['id']}/godkann"
    assert [(await c.post(vag, headers=NYCKEL)).status_code for _ in range(2)] == [200, 404]
    assert [a["title"] for a in await storage.list_kb(tid)].count("Lördagsöppet unikt") == 1


async def test_faller_artikeln_vantar_forslaget_igen(api):
    c, storage = api
    tid = await _tenant_id(storage)
    rad = await _forslag(storage, tid, "Text som räcker.", "Trasig lagring")
    with patch.object(storage, "add_kb_article", new=AsyncMock(side_effect=RuntimeError("nere"))):
        with pytest.raises(RuntimeError):
            await c.post(f"/api/agent/forslag/{rad['id']}/godkann", headers=NYCKEL)
    assert rad["status"] == "ny"
