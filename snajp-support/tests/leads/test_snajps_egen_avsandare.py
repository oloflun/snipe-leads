"""Snajps eget konto skickar från en fast adress, kunderna aldrig (Anton 2026-12-10).

"Vi själva på Snajp ska kunna skicka mail från vår egen adress, kunder ska inte
kunna det. Sätt ALLA utgående mail från Snajp-kontot från sebastian@snajp.se MED
hans signatur intakt, ÄVEN de jag skapar och godkänner från mitt eget konto."

* Med `SNAJP_EGEN_AVSANDARE` går varje utskick för `SNAJP_TENANT_ID` från den
  adressen, vilket mejlval och vilka inkorgar kontot än har, och svaren går dit.
* En kund får aldrig adressen eller dess domän: inte genom valet, inte som egen
  domän och inte genom en kopplad inkorg.
* Snajps konto bär företagets signatur på varje mejl, också när en annan
  användare med egen signatur är ansvarig för leadet.
* Utan variabeln väljer Snajps konto som en kund.
"""

from __future__ import annotations

import pytest

from app.config import SNAJP_TENANT_ID, get_settings
from app.leads import avsandare, scheduler, signatur
from app.storage.memory import MemoryStorage
from tests.leads import test_scheduler as ts

PLATTFORMEN = "kontakt@plattform.test"
EGEN = "Sebastian Bergman <sebastian@plattform.test>"
SEBASTIANS = {"namn": "Sebastian Bergman", "titel": "Grundare & VD", "epost": "sebastian@plattform.test", "aktiv": True}
ANTONS = {"namn": "Anton Lundin", "titel": "Medgrundare", "aktiv": True}
ANTON_ID = "11111111-1111-4111-8111-111111111111"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def miljo(monkeypatch):
    monkeypatch.setenv("SMTP_FROM", PLATTFORMEN)
    monkeypatch.setenv("SNAJP_EGEN_AVSANDARE", EGEN)
    monkeypatch.setenv("SNAJP_AVSANDARDOMAN", "")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


class _Sandare:
    levererar = False

    def __init__(self) -> None:
        self.skickat: list[dict] = []

    async def send(self, *, to, subject, body, html=None, from_email=None, from_name=None, reply_to=None, **mer):
        self.skickat.append({"to": to, "from_email": from_email, "from_name": from_name, "reply_to": reply_to, "body": body, "html": html or ""})
        return "lev_1"


def _konto(storage: MemoryStorage, monkeypatch, tenant_id: str, *, mejlval):
    monkeypatch.setattr(ts, "TENANT", tenant_id)
    # Snajps första mejl går bara ut i Snajps egen form (Sebbe 2026-12-18,
    # tests/leads/test_snajpform.py); en kunds mejl i vilken form som helst.
    from app.leads.utkaststruktur import SNAJP_FOREBILDER

    body = "Hej,\n\n" + SNAJP_FOREBILDER["leads"][1] + "\n\n" + ts.GODKAND_BRODTEXT.split("\n\n", 1)[1] if tenant_id == SNAJP_TENANT_ID else ts.GODKAND_BRODTEXT
    item_id, thread_id, message_id = ts._seed(storage, scheduled_at=ts.WITHIN_WINDOW_UTC, body=body)
    storage.tenants[tenant_id].update({"slug": "snajp" if tenant_id == SNAJP_TENANT_ID else "kund-ab12cd34", "mejlval": mejlval})
    return {"id": item_id, "thread_id": thread_id}, message_id


@pytest.mark.anyio
@pytest.mark.parametrize("mejlval", [None, "inkorg", "snajp_adress", "egen_doman"])
async def test_snajps_konto_skickar_alltid_fran_den_egna_adressen(miljo, monkeypatch, mejlval):
    storage, sandare = MemoryStorage(), _Sandare()
    post, message_id = _konto(storage, monkeypatch, SNAJP_TENANT_ID, mejlval=mejlval)
    # Som i main: supportinkorgen med app-lösenord, som inte kan skicka.
    await storage.upsert_mailbox(SNAJP_TENANT_ID, provider="gmail", address="support@gmail.test", syfte="support")
    assert await scheduler.process_due_item(storage, SNAJP_TENANT_ID, post, sandare, now=ts.WITHIN_WINDOW_UTC) == "sent"
    (mejl,) = sandare.skickat
    assert mejl["from_email"] == "sebastian@plattform.test" and mejl["from_name"] == "Sebastian Bergman"
    # Svaren går till Sebastian själv, inte till supportinkorgen.
    assert mejl["reply_to"] is None
    sparat = next(m for m in storage.outreach_messages[SNAJP_TENANT_ID] if m["id"] == message_id)
    assert sparat["fran_adress"] == "sebastian@plattform.test"


@pytest.mark.anyio
async def test_en_kund_far_aldrig_adressen_eller_dess_doman(miljo, monkeypatch):
    storage, sandare = MemoryStorage(), _Sandare()
    kund = "tenant-kund"
    post, _ = _konto(storage, monkeypatch, kund, mejlval="inkorg")
    assert avsandare.plattformens_egen(kund) is None
    assert "plattform.test" in avsandare.reserverade_domaner()
    # En inkorg på den egna adressen, inloggad hos Google, skickar ändå inte för kunden.
    await storage.upsert_mailbox(kund, provider="gmail", address="sebastian@plattform.test", syfte="leads")
    val = await avsandare.valj(storage, kund)
    assert val.fran_adress != "sebastian@plattform.test" and val.hinder == avsandare.HINDER_SAKNAS
    assert await scheduler.process_due_item(storage, kund, post, sandare, now=ts.WITHIN_WINDOW_UTC) != "sent"
    assert sandare.skickat == []


@pytest.mark.anyio
async def test_utan_variabeln_valjer_snajps_konto_som_en_kund(monkeypatch):
    monkeypatch.setenv("SMTP_FROM", PLATTFORMEN)
    monkeypatch.setenv("SNAJP_EGEN_AVSANDARE", "")
    monkeypatch.setenv("SNAJP_AVSANDARDOMAN", "")
    get_settings.cache_clear()
    try:
        storage = MemoryStorage()
        _konto(storage, monkeypatch, SNAJP_TENANT_ID, mejlval="inkorg")
        assert avsandare.plattformens_egen(SNAJP_TENANT_ID) is None
        assert (await avsandare.valj(storage, SNAJP_TENANT_ID)).hinder == avsandare.HINDER_SAKNAS
    finally:
        get_settings.cache_clear()


def test_snajps_konto_bar_foretagets_signatur_aven_nar_anton_ar_ansvarig(miljo):
    installningar = {"signatur": SEBASTIANS, "signaturer": {ANTON_ID: ANTONS}}
    prospekt = {"ansvarig_anvandare": ANTON_ID}
    for uppfoljning in (False, True):
        sig = signatur.for_trad(installningar, prospekt=prospekt, uppfoljning=uppfoljning, tenant_id=SNAJP_TENANT_ID)
        assert sig and sig["namn"] == "Sebastian Bergman"
    # En kund behåller valet per användare.
    assert signatur.for_trad(installningar, prospekt=prospekt, tenant_id="tenant-kund")["namn"] == "Anton Lundin"


@pytest.mark.anyio
async def test_signaturen_per_trad_ar_foretagets_for_snajps_konto(miljo):
    storage = MemoryStorage()
    storage.outreach_threads.setdefault(SNAJP_TENANT_ID, {})["t1"] = {"id": "t1", "prospect_id": "p1"}
    storage.prospects.setdefault(SNAJP_TENANT_ID, []).append({"id": "p1", "ansvarig_anvandare": ANTON_ID})
    installningar = {"signatur": SEBASTIANS, "signaturer": {ANTON_ID: ANTONS}}
    sig = await signatur.for_trad_id(storage, SNAJP_TENANT_ID, "t1", installningar)
    assert sig and sig["namn"] == "Sebastian Bergman"


@pytest.mark.anyio
async def test_utskicket_bar_sebastians_signatur_nar_anton_ar_ansvarig(miljo, monkeypatch):
    storage, sandare = MemoryStorage(), _Sandare()
    post, _ = _konto(storage, monkeypatch, SNAJP_TENANT_ID, mejlval="inkorg")
    storage.agent_settings[(SNAJP_TENANT_ID, "leads")].update({"signatur": SEBASTIANS, "signaturer": {ANTON_ID: ANTONS}})
    trad = storage.outreach_threads[SNAJP_TENANT_ID][post["thread_id"]]
    trad["prospect_id"] = "p1"
    storage.prospects.setdefault(SNAJP_TENANT_ID, []).append({"id": "p1", "ansvarig_anvandare": ANTON_ID})
    # Godkännandet lägger på signaturen (Anton godkänner, Anton är ansvarig).
    await scheduler._fot_vid_godkannande(storage, SNAJP_TENANT_ID, post)
    assert await scheduler.process_due_item(storage, SNAJP_TENANT_ID, post, sandare, now=ts.WITHIN_WINDOW_UTC) == "sent"
    (mejl,) = sandare.skickat
    assert "Sebastian Bergman" in mejl["body"] and "Sebastian Bergman" in mejl["html"]
    assert "Anton Lundin" not in mejl["html"] + mejl["body"]
