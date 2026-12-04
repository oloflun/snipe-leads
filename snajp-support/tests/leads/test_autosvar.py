"""Autosvar är inga konversationer (Anton 2026-12-04, app/leads/autosvar.py).

Exemplen är omskrivna efter Antons bild: helpdeskkvittenser som stod som
Svarat i Konversationer. Inga riktiga bolag eller adresser.
"""

from __future__ import annotations

import pytest

from app.leads.autosvar import ar_autosvar, skal_for_autosvar
from app.storage.memory import MemoryStorage
from tests.leads.test_svar import TENANT, _kor, _tradd_med_skickat


@pytest.fixture
def anyio_backend():
    return "asyncio"


AUTOSVAR = [
    # Zendesk på engelska, rå HTML i textdelen.
    '##- Please type your reply above this line -##\n<p style="font-weight: 300;">Hello,</p>'
    "<p>Thank you for contacting Exempelbolaget.</p><p>We have received your inquiry and will "
    "respond to you as soon as possible.</p>",
    # Zendesk på svenska.
    "##- Skriv ditt svar ovanför denna rad -## Hej, Tack för ditt mail! Vi gör vårt bästa för att "
    "svara på ditt mejl så snart som möjligt.",
    # Utan svarsrad.
    "Hi Snajp , Thank you for reaching out! We will get back to you within 1 working day. Best regards,",
    "Tack för ditt mail! Vi gör vårt bästa för att svara inom två arbetsdagar.",
    "Vi har tagit emot ditt meddelande och återkommer så snart vi kan.",
    "Ditt ärende har registrerats med nummer 48213.",
    "Automatic reply: I am currently out of the office until Monday.",
    "Jag är på semester till v.36 och läser inte mejl.",
    "Detta är ett automatiskt svar.",
    "Your request has been received and a ticket created.",
]

RIKTIGA = [
    "Hej, Tack för detta, jag ska kika på det tillsammans med min försäljningsansvarig och min chef.",
    "Hello Sebastian, Thank you for your email and for considering us. However, we are not interested.",
    "Tack för ditt mejl! Låter intressant, kan ni ringa mig på torsdag?",
    "Imorgon förmiddag funkar mellan 09:30 - 12:00",
    "Nej tack, vi har redan en lösning.",
    "Vi återkommer efter sommaren, hör av er i augusti.",
    # En människa som citerar en kvittens räknas som människa.
    "Hej, absolut, boka gärna en tid nästa vecka.\n\nFrån: support\nWe have received your inquiry",
    "Sure, let's talk.\n\nOn Mon, 1 Dec 2026 someone wrote:\n> Thank you for reaching out! We will get back to you within 1 working day.",
]


@pytest.mark.parametrize("text", AUTOSVAR)
def test_kvittenser_och_franvaro_ar_autosvar(text):
    assert ar_autosvar(text), text


@pytest.mark.parametrize("text", RIKTIGA)
def test_manniskors_svar_ar_inte_autosvar(text):
    assert skal_for_autosvar(text) is None, text


def test_headergrinden_racker_ensam():
    assert skal_for_autosvar("Hej", automatutskick=True)


@pytest.mark.anyio
async def test_autosvar_blir_ingen_konversation_och_stoppar_inte_uppfoljningen():
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    resultat, anrop, mejl = await _kor(storage, thread_id, AUTOSVAR[0], {})

    assert resultat["klass"] == "autosvar"
    assert anrop == [], "Kodens autosvar ska inte kosta ett modellanrop."
    assert not mejl.called
    trad = await storage.get_outreach_thread(TENANT, thread_id)
    assert trad["last_inbound_at"] is None, "Tråden ska inte räknas som besvarad."
    assert trad.get("svarsklass") is None
    assert await storage.konversationstradar(TENANT) == []
    assert resultat["rescheduled_sends"] == 1 and resultat["cancelled_sends"] == 0
    inkomna = [m for m in storage.outreach_messages[TENANT] if m["direction"] == "inbound"]
    assert len(inkomna) == 1 and inkomna[0]["autosvar"] is True, "Mejlet sparas, märkt."
    assert not [h for h in storage.lead_handelser if h["notis"] and h["last_at"] is None]


@pytest.mark.anyio
async def test_modellens_autosvar_marks_ocksa():
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    resultat, anrop, _ = await _kor(storage, thread_id, "Hälsningar från kontoret, åter den 12.", {
        "sa:call-summary": {"klass": "autosvar"},
    })
    assert resultat["klass"] == "autosvar" and anrop == ["sa:call-summary"]
    trad = await storage.get_outreach_thread(TENANT, thread_id)
    assert trad["last_inbound_at"] is None
    assert await storage.konversationstradar(TENANT) == []


@pytest.mark.anyio
async def test_ett_riktigt_svar_fore_autosvaret_star_kvar():
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    await _kor(storage, thread_id, "Låter intressant, berätta mer.", {"sa:call-summary": {"klass": "positivt"}})
    fore = (await storage.get_outreach_thread(TENANT, thread_id))["last_inbound_at"]
    await _kor(storage, thread_id, AUTOSVAR[6], {})
    trad = await storage.get_outreach_thread(TENANT, thread_id)
    assert trad["last_inbound_at"] == fore
    rader = await storage.konversationstradar(TENANT)
    assert len(rader) == 1 and rader[0]["svar_body"] == "Låter intressant, berätta mer."
