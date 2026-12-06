"""INV-SVAR-001: en avregistrering spärrar alltid avsändarens adress.

Fel 4 i Antons genomgång 2026-12-03: när någon annan än kontakten svarade
"sluta mejla oss" spärrades kontaktens adress, inte den som bad om det. Sedan
migration 175 bär svaret sin avsändare, och spärren gäller avsändaren och
trådens ursprungliga adress. Prövningen av om avsändaren får bli trådens
svarsadress (app/leads/svarsadress.py) avgör bara vart Iris svar går: den som
ber om att slippa spärras alltid, vilken adress det än är (kollega på samma
domän, gratisadress, funktionsadress). Samma sak vid ett andra nej.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest

from app.crm import lagring
from app.leads.svar import hantera_prospektsvar
from app.storage.memory import MemoryStorage

TENANT = "00000000-0000-4000-a000-0000000051a1"
KONTAKT = "vd@nordiskaverktyg.se"


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _trad(storage) -> str:
    prospekt = await storage.create_prospect(TENANT, company_name="Nordiska Verktyg AB", contact_email=KONTAKT)
    trad = await storage.ensure_outreach_thread(TENANT, prospect_id=prospekt["id"])
    koat = await storage.queue_outreach_message(
        TENANT, thread_id=trad["id"], body="Hej! Första mejlet.", subject="Snabb fråga",
        humanizer_variant="snajp:humanizer-svenska", scheduled_at=datetime.now(timezone.utc) - timedelta(days=5),
    )
    await storage.mark_outreach_message_sent(TENANT, koat["message"]["id"], datetime.now(timezone.utc) - timedelta(days=5))
    return trad["id"]


async def _svar(storage, thread_id: str, klass: str, avsandare: str) -> dict:
    async def _run_step(step, ledger, trace, **_):
        ledger.mark_skill_injected(step.skill)
        return {"klass": klass} if step.skill == "sa:call-summary" else {}

    with patch("app.leads.svar.run_step", new=_run_step), patch(
        "app.leads.svar.skicka_prioriterat", new=AsyncMock(return_value=True)
    ):
        return await hantera_prospektsvar(
            storage, TENANT, thread_id=thread_id, body="Sluta mejla oss.", tenant_name="Snajp",
            context_pack="## Kontextpaket", avsandare_epost=avsandare,
        )


@pytest.mark.anyio
@pytest.mark.parametrize(
    "avsandare",
    [
        "Sara.Lind@nordiskaverktyg.se",  # kollega på bolagets domän: blir också svarsadress
        "per.privat@gmail.com",          # gratisadress: blir aldrig svarsadress
        "ekonomi@nordiskaverktyg.se",    # funktionsadress: blir aldrig svarsadress
        "kund@annat-bolag.se",           # främmande domän
        KONTAKT,                         # kontakten själv
    ],
)
async def test_avregistreringen_sparrar_avsandaren_och_den_ursprungliga_adressen(avsandare):
    storage = MemoryStorage()
    thread_id = await _trad(storage)
    utfall = await _svar(storage, thread_id, "avregistrering", avsandare)
    sparrade = await storage.list_suppressions(TENANT)
    assert avsandare.casefold() in sparrade, "Den som bad om att slippa ska alltid spärras."
    assert KONTAKT in sparrade
    assert utfall["suppressed"] is True


@pytest.mark.anyio
async def test_ett_andra_nej_sparrar_ocksa_avsandaren():
    storage = MemoryStorage()
    thread_id = await _trad(storage)
    await _svar(storage, thread_id, "negativt", "sara.lind@nordiskaverktyg.se")
    assert "sara.lind@nordiskaverktyg.se" not in await storage.list_suppressions(TENANT), "Ett första nej spärrar inte."
    koat = await storage.queue_outreach_message(
        TENANT, thread_id=thread_id, body="Återkontakt.", subject="Hej igen",
        humanizer_variant="snajp:humanizer-svenska", scheduled_at=datetime.now(timezone.utc),
    )
    # Återkontakten går ut EFTER det första nejet. Klockans egen stämpel
    # (lagring.nu): datetime.now() ger på Windows samma tid som svaret nyss
    # fick, och då hade vi inte "hört av oss emellan" (strikt jämförelse).
    await storage.mark_outreach_message_sent(TENANT, koat["message"]["id"], lagring.nu())
    utfall = await _svar(storage, thread_id, "negativt", "sara.lind@nordiskaverktyg.se")
    assert utfall["andra_nej"] is True
    assert {"sara.lind@nordiskaverktyg.se", KONTAKT} <= await storage.list_suppressions(TENANT)
