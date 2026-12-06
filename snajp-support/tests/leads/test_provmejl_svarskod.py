"""Provmejlet bär aldrig trådens svarskod (granskningen av P2 2026-12-05,
fynd 5, prov test_02).

Före rättningen fick provet trådens kod i Reply-To. När kunden svarade på sitt
eget prov togs svaret emot som prospektets svar i leadets tråd: tråden fick ett
inkommet svar och utkastet kunden just provat stod kvar som "skrivet före
svaret". Nu bär provet ingen kod: ett svar på provet går till kundens
vidare-adress, eller till inkorgen när en sådan är kopplad, som vanligt.
"""

from __future__ import annotations

import pytest

from app.config import get_settings
from app.leads import avsandare
from app.leads.provmejl import skicka_provmejl
from app.storage.memory import MemoryStorage

TENANT = "00000000-0000-4000-a000-0000000000a1"
DOMAN = "utskick.test"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def _mottagningen_pa(monkeypatch):
    for namn, varde in (
        ("SNAJP_AVSANDARDOMAN", DOMAN), ("SNAJP_SVAR_IMAP_HOST", "imap.svar.test"),
        ("SNAJP_SVAR_IMAP_USER", "svar"), ("SNAJP_SVAR_IMAP_PASSWORD", "x"), ("INBOX_POLL_SECONDS", "60"),
    ):
        monkeypatch.setenv(namn, varde)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


class _Levererande:
    levererar = True

    def __init__(self):
        self.skickat: list[dict] = []

    async def send(self, *, to, subject, body, html=None, from_email=None, from_name=None, reply_to=None, tags=None, headers=None):
        self.skickat.append({"to": to, "from_email": from_email, "reply_to": reply_to})


async def _kund(storage: MemoryStorage, *, vidare: str | None) -> tuple[str, str]:
    storage.tenants[TENANT] = {"id": TENANT, "slug": "exempelbolaget", "name": "Exempelbolaget AB", "active": True, "mejlval": "snajp_adress"}
    storage.agent_settings[(TENANT, "leads")] = {"signatur": {"aktiv": True, "namn": "Ägare", "epost": "agare@exempel.test", "bolag": "Exempelbolaget"}}
    rad = await avsandare.sakra_snajp_adress(storage, TENANT)
    await storage.andra_avsandare(TENANT, rad["id"], {"svarslage": "via_snajp", "vidare_till": vidare})
    prospekt = await storage.create_prospect(TENANT, company_name="Verkstaden AB", contact_email="vd@verkstaden.test")
    trad = await storage.ensure_outreach_thread(TENANT, prospect_id=prospekt["id"])
    await storage.queue_outreach_message(
        TENANT, thread_id=trad["id"], body="Hej! En idé.", subject="En idé till er",
        humanizer_variant="snajp:humanizer-svenska", scheduled_at=None, status="awaiting_review",
    )
    return trad["id"], storage.send_queue[TENANT][-1]["id"]


@pytest.mark.anyio
async def test_provet_bar_ingen_svarskod_och_svaret_gar_till_vidareadressen():
    storage, sandare = MemoryStorage(), _Levererande()
    trad_id, ko_id = await _kund(storage, vidare="agare@exempel.test")

    await skicka_provmejl(storage, TENANT, sandare, till="agare@exempel.test", queue_item_id=ko_id)

    (prov,) = sandare.skickat
    assert prov["from_email"] == f"exempelbolaget@{DOMAN}"
    assert prov["reply_to"] == "agare@exempel.test"
    # Provet gav tråden ingen kod, och ingen kod står i svarsadressen.
    assert not (await storage.get_outreach_thread(TENANT, trad_id)).get("svarskod")
    assert avsandare.svarsdoman() not in str(prov["reply_to"])


@pytest.mark.anyio
async def test_utan_vidareadress_bar_provet_ingen_svarsadress_alls():
    storage, sandare = MemoryStorage(), _Levererande()
    trad_id, ko_id = await _kund(storage, vidare=None)

    await skicka_provmejl(storage, TENANT, sandare, till="agare@exempel.test", queue_item_id=ko_id)

    (prov,) = sandare.skickat
    assert prov["reply_to"] is None
    assert not (await storage.get_outreach_thread(TENANT, trad_id)).get("svarskod")
