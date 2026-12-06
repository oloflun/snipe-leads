"""Ett utskick i outbox-läge (SNAJP_OUTBOX_DIR) med rätt From och svarsadress
(planens test för P2), taket för Snajp-adresser och provmejlet.
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from app.config import get_settings
from app.leads import avsandare, scheduler
from app.leads.send_provider import DryRunMailer
from app.storage.memory import MemoryStorage
from tests.leads.test_scheduler import TENANT, WITHIN_WINDOW_UTC, _seed

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _kund(storage: MemoryStorage, *, vidare="vd@testbolaget.test"):
    item_id, thread_id, message_id = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC)
    storage.tenants[TENANT].update({"slug": "kund-ab12cd34", "mejlval": "snajp_adress"})
    rad = await avsandare.sakra_snajp_adress(storage, TENANT)
    if vidare:
        await storage.andra_avsandare(TENANT, rad["id"], {"vidare_till": vidare})
    return {"id": item_id, "thread_id": thread_id}, message_id


async def test_outbox_bar_kundens_from_och_svarsadress(tmp_path):
    storage = MemoryStorage()
    post, message_id = await _kund(storage)
    assert await scheduler.process_due_item(storage, TENANT, post, DryRunMailer(tmp_path), now=WITHIN_WINDOW_UTC) == "sent"
    (fil,) = list(tmp_path.glob("*.eml"))
    rader = fil.read_text(encoding="utf-8").splitlines()
    assert "From: Testbolaget AB <kund-ab12cd34@utskick.test>" in rader
    assert "Reply-To: vd@testbolaget.test" in rader
    assert "To: info@example.se" in rader
    sparat = next(m for m in storage.outreach_messages[TENANT] if m["id"] == message_id)
    assert sparat["fran_adress"] == "kund-ab12cd34@utskick.test" and sparat["leverantor_id"] is None


async def test_outbox_med_mottagningen_pa_bar_tradens_kod_i_svarsadressen(tmp_path, monkeypatch):
    for namn, varde in (("SNAJP_SVAR_IMAP_HOST", "imap.svar.test"), ("SNAJP_SVAR_IMAP_USER", "svar"),
                        ("SNAJP_SVAR_IMAP_PASSWORD", "x"), ("INBOX_POLL_SECONDS", "60")):
        monkeypatch.setenv(namn, varde)
    get_settings.cache_clear()
    storage = MemoryStorage()
    post, message_id = await _kund(storage, vidare=None)
    assert await scheduler.process_due_item(storage, TENANT, post, DryRunMailer(tmp_path), now=WITHIN_WINDOW_UTC) == "sent"
    kod = storage.outreach_threads[TENANT][post["thread_id"]]["svarskod"]
    text = next(tmp_path.glob("*.eml")).read_text(encoding="utf-8")
    assert f"Reply-To: {kod}@svar.utskick.test" in text
    sparat = next(m for m in storage.outreach_messages[TENANT] if m["id"] == message_id)
    assert sparat["svar_till"] == f"{kod}@svar.utskick.test"


async def test_det_gemensamma_taket_for_snajp_adresser_koar_om(monkeypatch, tmp_path):
    monkeypatch.setenv("SNAJP_ADRESS_DAGSTAK", "1")
    get_settings.cache_clear()
    storage = MemoryStorage()
    post, _ = await _kund(storage)
    # En ANNAN kund har redan skickat ett mejl från avsändardomänen i dag: taket är gemensamt.
    storage.outreach_messages.setdefault("annan-kund", []).append({
        "id": "m1", "thread_id": "t1", "direction": "outbound", "body": "", "subject": "",
        "sent_at": WITHIN_WINDOW_UTC - timedelta(minutes=5), "fran_adress": "annan@utskick.test",
    })
    utfall = await scheduler.process_due_item(storage, TENANT, post, DryRunMailer(tmp_path), now=WITHIN_WINDOW_UTC)
    rad = storage.send_queue[TENANT][-1]
    assert utfall == "requeued" and rad["status"] == "queued" and list(tmp_path.glob("*.eml")) == []
    assert rad["gate_checks"]["send_guard_regel"] == "snajpadress_dagstak"
    # Gårdagens utskick räknas inte.
    storage.outreach_messages["annan-kund"][0]["sent_at"] = WITHIN_WINDOW_UTC - timedelta(days=1)
    assert await scheduler.process_due_item(storage, TENANT, post, DryRunMailer(tmp_path), now=WITHIN_WINDOW_UTC) == "sent"


async def test_taket_galler_inte_kundens_egen_doman(monkeypatch, tmp_path):
    monkeypatch.setenv("SNAJP_ADRESS_DAGSTAK", "0")
    get_settings.cache_clear()
    storage = MemoryStorage()
    post, _ = await _kund(storage)
    storage.tenants[TENANT]["mejlval"] = "egen_doman"
    storage._sending_domains = {TENANT: {
        "status": "verified", "from_local_part": "hej", "sending_domain": "testbolaget.test",
        "from_name": "Testbolaget", "reply_to": "svar@testbolaget.test",
    }}
    assert await scheduler.process_due_item(storage, TENANT, post, DryRunMailer(tmp_path), now=WITHIN_WINDOW_UTC) == "sent"
    assert "From: Testbolaget <hej@testbolaget.test>" in next(tmp_path.glob("*.eml")).read_text(encoding="utf-8")


async def test_avsandare_som_inte_gar_att_lasa_koar_om_och_skickar_inget(monkeypatch, tmp_path):
    storage = MemoryStorage()
    post, _ = await _kund(storage)

    async def _trasig(*_a, **_k):
        raise RuntimeError("databasen svarar inte")

    monkeypatch.setattr(avsandare, "valj", _trasig)
    utfall = await scheduler.process_due_item(storage, TENANT, post, DryRunMailer(tmp_path), now=WITHIN_WINDOW_UTC)
    assert utfall == "requeued" and list(tmp_path.glob("*.eml")) == []
    assert storage.send_queue[TENANT][-1]["gate_checks"]["send_guard_regel"] == "avsandare_okand"


async def test_avsandaridentiteten_kastar_utan_avsandare():
    storage = MemoryStorage()
    storage.tenants[TENANT] = {"id": TENANT, "slug": "kund-ab12cd34", "name": "Testbolaget AB", "mejlval": None}
    with pytest.raises(scheduler.AvsandareSaknas) as fel:
        await scheduler._avsandaridentitet(storage, TENANT)
    assert fel.value.sparr.regel == "mejlval" and "Inställningar › Mejl" in str(fel.value)
