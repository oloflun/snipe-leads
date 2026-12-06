"""Testkundens läge (app/testlage.py, docs/crm/TESTLAGE.md).

Antons beställning 2026-12-03: en testkund kan testa utfallen av körningar med
sina data, men inget skickas, inga riktiga kopplingar görs och taket är tio
körningar per dygn. Läget lyfts när kunden startar provperioden eller när en
plattformsadmin undantar kunden.

Varje spärr prövas två gånger: en kund i testläge stoppas, och en vanlig kund
går igenom oförändrad. Det andra är den viktigaste egenskapen.
"""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient

import app.api.leads as leads_api
from app import testlage
from app.api import dubbelstart
from app.config import DEFAULT_TENANT_ID, get_settings
from app.leads import scheduler
from app.leads.scheduler import process_due_item, skicka_godkant
from app.main import app
from app.storage.memory import MemoryStorage
from tests.leads.test_scheduler import TENANT, WITHIN_WINDOW_UTC, _FakeSendProvider, _seed

pytestmark = pytest.mark.anyio

settings = get_settings()
DEMO = {"X-API-Key": settings.snajp_demo_api_key}
MASTER = {"X-API-Key": settings.snajp_master_api_key}
TESTNYCKEL = "snajp_live_" + "t" * 32
TESTSLUG = "testkund-ab12cd34"


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _klient() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _testkund(storage, slug: str = TESTSLUG, nyckel: str = TESTNYCKEL) -> dict:
    kund = await storage.create_tenant(slug=slug, name="Testbolaget AB", kraver_avtal=False)
    await storage.create_api_key(kund["id"], tenant_name=kund["name"], raw_key=nyckel)
    return kund


def _ar_testlagesfel(svar, kod: str = "testlage") -> bool:
    try:
        detalj = svar.json().get("detail")
    except Exception:  # noqa: BLE001
        return False
    return isinstance(detalj, dict) and (detalj.get("kod") == kod or detalj.get("code") == kod)


# -- Den centrala funktionen ---------------------------------------------------


async def test_vanlig_kund_ar_aldrig_i_testlage():
    storage = MemoryStorage()
    kund = await storage.create_tenant(slug="kund-ab12cd34", name="Riktig AB")
    assert (await testlage.lage(storage, kund["id"])) == testlage.VANLIG
    assert not await testlage.ar_testlage(storage, DEFAULT_TENANT_ID)
    assert not await testlage.ar_testlage(storage, None)


async def test_testkund_ar_i_testlage_tills_det_lyfts():
    storage = MemoryStorage()
    kund = await _testkund(storage)
    lage = await testlage.lage(storage, kund["id"])
    assert lage.testkund and lage.aktiv and lage.lyft is None


async def test_lyft_med_provperiod_eller_undantag():
    assert not testlage.avgor(TESTSLUG, {"provperiod_start": "2026-12-03T10:00:00+00:00"}).aktiv
    assert testlage.avgor(TESTSLUG, {"provperiod_start": "2026-12-03T10:00:00+00:00"}).lyft == "provperiod"
    undantagen = testlage.avgor(TESTSLUG, {"undantag": {"satt_at": "2026-12-03T10:00:00+00:00", "av": None}})
    assert not undantagen.aktiv and undantagen.lyft == "undantag"
    assert testlage.avgor(TESTSLUG, {"undantag": None}).aktiv
    # Prefixet `testkund-` eller den delade `testkund` gör en kund till testkund, inget annat.
    # Den delade testkunden (slug exakt `testkund`) är alltid i testläge.
    assert testlage.avgor("testkund", {}).aktiv
    assert not testlage.avgor("testkunden", {}).aktiv
    assert not testlage.avgor("kund-testkund-x", {}).aktiv


async def test_fail_closed_nar_installningarna_inte_gar_att_lasa(monkeypatch):
    storage = MemoryStorage()
    kund = await _testkund(storage)
    await testlage.satt_undantag(storage, kund["id"], undantag=True, av=None)

    async def faller(*_a, **_k):
        raise RuntimeError("databasen svarar inte")

    monkeypatch.setattr(storage, "las_agent_installning", faller)
    lage = await testlage.lage(storage, kund["id"])
    assert lage.aktiv and lage.okant


async def test_kundraden_som_inte_gar_att_lasa_kastar_vidare(monkeypatch):
    """Okänt om det ens är en testkund: anroparen faller (inget skickas),
    hellre än att en vanlig kund märks som test."""
    storage = MemoryStorage()

    async def faller(*_a, **_k):
        raise RuntimeError("databasen svarar inte")

    monkeypatch.setattr(storage, "get_tenant", faller)
    with pytest.raises(RuntimeError):
        await testlage.lage(storage, "vem-som-helst")


# -- Ändpunkternas spärrar -----------------------------------------------------

#: (metod, väg, kropp). Varje väg som skickar, godkänner, kopplar, tar emot
#: eller exporterar. Kroppen är giltig nog att nå spärren, inte mer.
SPARRADE = [
    ("POST", "/api/leads/queue/00000000-0000-4000-a000-000000000001/approve", None),
    ("POST", "/api/leads/queue/00000000-0000-4000-a000-000000000001/skicka-nu", None),
    ("POST", "/api/leads/korningar/jobb-1/utkast/skicka", None),
    ("POST", "/api/leads/korningar/jobb-1/utkast/skicka-jobb", None),
    ("POST", "/api/leads/kampanjer/k-1/skicka", None),
    ("POST", "/api/leads/kampanjer/k-1/skicka-jobb", None),
    ("POST", "/api/leads/konversationer/00000000-0000-4000-a000-000000000001/utkast/skicka", {}),
    ("POST", "/api/drafts/00000000-0000-4000-a000-000000000001/approve", {}),
    ("POST", "/api/leads/provmejl", {"till": "kund@exempel.se", "queue_item_id": "00000000-0000-4000-a000-000000000001"}),
    ("POST", "/api/inbox/mailboxes", {"address": "kund@exempel.se", "password": "x" * 16}),
    ("POST", "/api/inbox/sync", None),
    ("POST", "/api/inbox/ingest", {"from_email": "a@exempel.se", "subject": "Hej", "body": "Hej"}),
    ("POST", "/api/kanaler", {"kanal": "slack", "namn": "x"}),
    ("PATCH", "/api/kanaler/00000000-0000-4000-a000-000000000001", {}),
    ("POST", "/api/kanaler/00000000-0000-4000-a000-000000000001/prova", None),
    ("POST", "/api/integrationer", {"namn": "x", "typ": "http"}),
    ("PATCH", "/api/integrationer/00000000-0000-4000-a000-000000000001", {}),
    ("POST", "/api/integrationer/00000000-0000-4000-a000-000000000001/prova", None),
    ("POST", "/api/sending-domain", {"domain": "exempel.se", "reply_to": "a@exempel.se"}),
    ("POST", "/api/sending-domain/verify", None),
    ("GET", "/api/kvitton/export.csv", None),
]

#: CRM:ets datavyer är öppna i testläget (Anton 2026-12-04): de gäller kundens egna
#: system och inget går till prospekt. Webhookleveranser som går av sig själva hålls ändå.
OPPNA_I_TESTLAGET = [
    ("POST", "/api/crm/nycklar", {"namn": "Mitt CRM", "omfang": ["crm:las"]}),
    ("POST", "/api/crm/v1/webhooks", {"url": "https://exempel.se/hook", "events": ["company.created"]}),
    ("PATCH", "/api/crm/v1/webhooks/00000000-0000-4000-a000-000000000001", {}),
    ("POST", "/api/crm/v1/webhooks/00000000-0000-4000-a000-000000000001/test", None),
    ("POST", "/api/crm/v1/webhooks/00000000-0000-4000-a000-000000000001/deliveries/00000000-0000-4000-a000-000000000002/retry", None),
    ("POST", "/api/crm/v1/connections", {"name": "x", "system": "hubspot"}),
    ("PATCH", "/api/crm/v1/connections/x", {}),
    ("POST", "/api/crm/v1/sync/runs", {"connection": "x"}),
    ("POST", "/api/crm/v1/sync/runs/r-1/companies", []),
    ("POST", "/api/crm/v1/sync/runs/r-1/people", []),
    ("POST", "/api/crm/v1/sync/runs/r-1/complete", {}),
    ("POST", "/api/crm/v1/sync/companies", []),
    ("POST", "/api/crm/v1/sync/people", []),
]


async def _anropa(klient: AsyncClient, metod: str, vag: str, kropp, nyckel: str):
    rubriker = {"X-API-Key": nyckel}
    if kropp is None:
        return await klient.request(metod, vag, headers=rubriker)
    return await klient.request(metod, vag, headers=rubriker, json=kropp)


@pytest.mark.parametrize(("metod", "vag", "kropp"), SPARRADE)
async def test_testkunden_stoppas_och_vanlig_kund_gar_forbi_sparren(metod, vag, kropp, monkeypatch):
    # Den vanliga kundens anrop når vägens arbete. Inget av det får gå ut på
    # nätet härifrån: sändningsdomänens Resend-anrop ersätts.
    from app.api import sending_domains_api

    async def ingen_resend(*_a, **_k):
        return {"fejk": True}

    monkeypatch.setattr(sending_domains_api, "create_domain", ingen_resend)
    monkeypatch.setattr(sending_domains_api, "verify_domain", ingen_resend)
    # CRM-API:t prövar tillägget före testläget (fynd 2: samma ordning som
    # förut för en vanlig kund). Båda kunderna har tillägget här.
    from app.crm import tillgang

    async def har(*_a, **_k):
        return True

    monkeypatch.setattr(tillgang, "har_tillgang", har)
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        await _testkund(storage)
        vanlig = await storage.create_tenant(slug="kund-77aa88bb", name="Riktig AB", kraver_avtal=False)
        vanlig_nyckel = "snajp_live_" + "v" * 32
        await storage.create_api_key(vanlig["id"], tenant_name=vanlig["name"], raw_key=vanlig_nyckel)
        async with _klient() as klient:
            stoppad = await _anropa(klient, metod, vag, kropp, TESTNYCKEL)
            forbi = await _anropa(klient, metod, vag, kropp, vanlig_nyckel)
    assert stoppad.status_code == 403, stoppad.text
    assert _ar_testlagesfel(stoppad), stoppad.text
    detalj = stoppad.json()["detail"]
    assert detalj.get("meddelande") and (detalj.get("message_en") or detalj.get("message"))
    # Den vanliga kunden får vad vägen än svarar (404, 422 …), aldrig testläget.
    assert not _ar_testlagesfel(forbi), forbi.text


@pytest.mark.parametrize(("metod", "vag", "kropp"), OPPNA_I_TESTLAGET)
async def test_crm_datavyerna_ar_oppna_i_testlaget(metod, vag, kropp, monkeypatch):
    from app.crm import tillgang

    async def har(*_a, **_k):
        return True

    monkeypatch.setattr(tillgang, "har_tillgang", har)
    async with app.router.lifespan_context(app):
        await _testkund(app.state.storage)
        async with _klient() as klient:
            svar = await _anropa(klient, metod, vag, kropp, TESTNYCKEL)
    # Vad vägen än svarar (201, 404, 422 …), aldrig testläget.
    assert not _ar_testlagesfel(svar), svar.text


async def test_lyft_testkund_gar_forbi_sparren():
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        kund = await _testkund(storage)
        await testlage.satt_undantag(storage, kund["id"], undantag=True, av=None)
        async with _klient() as klient:
            svar = await klient.post("/api/inbox/sync", headers={"X-API-Key": TESTNYCKEL})
    assert svar.status_code == 200 and not _ar_testlagesfel(svar), svar.text


async def test_chattwidgeten_svarar_inte_men_testchatten_gor_det():
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        await _testkund(storage)
        async with _klient() as klient:
            widget = await klient.post(
                "/api/chat", headers={"X-API-Key": TESTNYCKEL, "X-Snajp-Klient-Ip": "1.2.3.4"},
                json={"message": "Hej", "customer_email": "besok@exempel.se"},
            )
            utan_allt = await klient.post("/api/chat", headers={"X-API-Key": TESTNYCKEL}, json={"message": "Hej"})
            testchatt = await klient.post(
                "/api/chat", headers={"X-API-Key": TESTNYCKEL, "X-Snajp-User": "00000000-0000-4000-a000-0000000000aa", "X-Snajp-Roll": "agare"},
                json={"message": "Hej"},
            )
            vanlig_widget = await klient.post(
                "/api/chat", headers={**DEMO, "X-Snajp-Klient-Ip": "1.2.3.4"},
                json={"message": "Hej", "customer_email": "besok@exempel.se"},
            )
    assert widget.status_code == 403 and _ar_testlagesfel(widget), widget.text
    assert utan_allt.status_code == 403 and _ar_testlagesfel(utan_allt), utan_allt.text
    assert not _ar_testlagesfel(testchatt), testchatt.text
    assert not _ar_testlagesfel(vanlig_widget), vanlig_widget.text


async def test_kanalens_inkommande_webhook_tas_inte_emot(monkeypatch):
    from app.api import kanaler as kanaler_api

    async def anslutning(_request, _kanal, _tenant, _id):
        return object(), {}, {}

    monkeypatch.setattr(kanaler_api, "_webhookens_anslutning", anslutning)
    async with app.router.lifespan_context(app):
        kund = await _testkund(app.state.storage)
        async with _klient() as klient:
            svar = await klient.post(f"/api/kanaler/slack/{kund['id']}/x/webhook", content=b"{}")
            verifiera = await klient.get(f"/api/kanaler/slack/{kund['id']}/x/webhook")
    assert svar.status_code == 403 and _ar_testlagesfel(svar)
    assert verifiera.status_code == 403 and _ar_testlagesfel(verifiera)


async def test_adminens_listkopiering_fran_en_testkund_ar_last():
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        kund = await _testkund(storage)
        vanlig = await storage.create_tenant(slug="kund-77aa88bb", name="Riktig AB")
        async with _klient() as klient:
            fran_test = await klient.post(
                "/api/admin/listor/00000000-0000-4000-a000-000000000001/till-kund", headers=MASTER,
                json={"fran_tenant": kund["id"], "till_tenant": vanlig["id"]},
            )
            fran_vanlig = await klient.post(
                "/api/admin/listor/00000000-0000-4000-a000-000000000001/till-kund", headers=MASTER,
                json={"fran_tenant": vanlig["id"], "till_tenant": kund["id"]},
            )
    assert fran_test.status_code == 403 and _ar_testlagesfel(fran_test), fran_test.text
    assert fran_vanlig.status_code == 404, fran_vanlig.text  # listan finns inte: spärren släppte förbi


# -- Sändvägens lägsta lager ---------------------------------------------------


def _som_testkund(storage: MemoryStorage) -> None:
    storage.tenants[TENANT]["slug"] = TESTSLUG


async def test_kon_skickar_inget_i_testlage_och_posten_gar_till_granskning():
    storage, provider = MemoryStorage(), _FakeSendProvider()
    item_id, thread_id, _ = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC)
    _som_testkund(storage)
    utfall = await process_due_item(storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider,
                                    now=WITHIN_WINDOW_UTC)
    assert utfall == "awaiting_review" and provider.sent == []
    post = next(i for i in storage.send_queue[TENANT] if i["id"] == item_id)
    assert post["status"] == "awaiting_review"
    assert post["gate_checks"]["send_guard_regel"] == "testlage"
    assert post["gate_checks"]["send_guard_skal_en"]


async def test_kon_hos_en_vanlig_kund_skickar_som_forut():
    storage, provider = MemoryStorage(), _FakeSendProvider()
    item_id, thread_id, _ = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC)
    utfall = await process_due_item(storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider,
                                    now=WITHIN_WINDOW_UTC)
    assert utfall == "sent" and len(provider.sent) == 1


async def test_godkann_och_skicka_svarar_403_i_testlage_och_skickar_inget():
    storage, provider = MemoryStorage(), _FakeSendProvider()
    item_id, _, _ = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC)
    _som_testkund(storage)
    with pytest.raises(HTTPException) as fel:
        await skicka_godkant(storage, TENANT, item_id, provider, now=WITHIN_WINDOW_UTC)
    assert fel.value.status_code == 403 and fel.value.detail["kod"] == "testlage"
    assert provider.sent == []
    assert next(i for i in storage.send_queue[TENANT] if i["id"] == item_id)["status"] == "queued"


async def test_godkann_och_skicka_hos_en_vanlig_kund_skickar():
    storage, provider = MemoryStorage(), _FakeSendProvider()
    item_id, _, _ = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC)
    utfall, _ = await skicka_godkant(storage, TENANT, item_id, provider, now=WITHIN_WINDOW_UTC)
    assert utfall == "sent" and len(provider.sent) == 1


async def test_supportsvaret_skickas_inte_i_testlage():
    from app.email_pipeline.sender import TestlageSparr, skicka_supportsvar

    class Levererar:
        levererar = True

        def __init__(self):
            self.sent = []

        async def send(self, *, to, subject, body, **_):
            self.sent.append(to)
            return "id"

    storage = MemoryStorage()
    kund = await _testkund(storage)
    vanlig = await storage.create_tenant(slug="kund-77aa88bb", name="Riktig AB")
    provider = Levererar()
    mejl = {"id": "m1", "from_email": "kund@exempel.se", "subject": "Fråga", "provider": "imap"}
    with pytest.raises(TestlageSparr):
        await skicka_supportsvar(mejl, content="Svar", tenant_id=kund["id"], storage=storage, provider=provider)
    assert provider.sent == []
    await skicka_supportsvar(mejl, content="Svar", tenant_id=vanlig["id"], storage=storage, provider=provider)
    assert provider.sent == ["kund@exempel.se"]


# -- Utkast från testläget efter lyftet ----------------------------------------


async def test_utkast_fran_testlaget_kraver_nytt_godkannande_efter_lyftet():
    storage, provider = MemoryStorage(), _FakeSendProvider()
    item_id, thread_id, message_id = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC)
    _som_testkund(storage)
    meddelande = next(m for m in storage.outreach_messages[TENANT] if m["id"] == message_id)
    meddelande["created_at"] = (WITHIN_WINDOW_UTC - timedelta(days=2)).isoformat()
    # Kunden startar provperioden i går; utkastet skrevs i förrgår, under testläget.
    storage.tenants[TENANT]["id"] = TENANT
    await testlage._spara(storage, TENANT, {"provperiod_start": (WITHIN_WINDOW_UTC - timedelta(days=1)).isoformat(),
                                            "provperiod_slut": "2026-10-11"})
    # Ett godkännande gjort under testläget följer inte med.
    gammalt = {"approved_by": "human", "godkand_at": (WITHIN_WINDOW_UTC - timedelta(days=2)).isoformat()}
    utfall = await process_due_item(storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider,
                                    now=WITHIN_WINDOW_UTC, godkant=gammalt)
    assert utfall == "awaiting_review" and provider.sent == []
    post = next(i for i in storage.send_queue[TENANT] if i["id"] == item_id)
    assert post["gate_checks"]["send_guard_regel"] == "testlage_fore_lyft"
    assert "approved_by" not in post["gate_checks"]
    # Ett nytt Godkänn och skicka efter lyftet går ut.
    utfall, _ = await skicka_godkant(storage, TENANT, item_id, provider, now=WITHIN_WINDOW_UTC)
    assert utfall == "sent" and len(provider.sent) == 1


async def test_utkast_skrivet_efter_lyftet_gar_som_vanligt():
    storage, provider = MemoryStorage(), _FakeSendProvider()
    item_id, thread_id, message_id = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC)
    _som_testkund(storage)
    await testlage._spara(storage, TENANT, {"provperiod_start": (WITHIN_WINDOW_UTC - timedelta(days=1)).isoformat()})
    next(m for m in storage.outreach_messages[TENANT] if m["id"] == message_id)["created_at"] = (
        WITHIN_WINDOW_UTC - timedelta(hours=1)
    ).isoformat()
    utfall = await process_due_item(storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider,
                                    now=WITHIN_WINDOW_UTC)
    assert utfall == "sent"


# -- Övriga utgående vägar -----------------------------------------------------


async def test_kanalleveransen_kopplingar_och_webhooks_gar_inte_ut_i_testlage(monkeypatch):
    from app.crm import webhooks
    from app.integrationer import handelser
    from app.kanaler import leverans
    from app.kanaler.bas import KanalFel
    from app.leads import crm_synk

    storage = MemoryStorage()
    kund = await _testkund(storage)
    vanlig = await storage.create_tenant(slug="kund-77aa88bb", name="Riktig AB")

    with pytest.raises(KanalFel):
        await leverans.leverera(storage, kund["id"], customer_id="c", kanal="slack", text="Hej")
    # Den vanliga kunden når kanalens uppslag (och får dess fel: ingen anslutning).
    with pytest.raises(KanalFel) as vanligt_fel:
        await leverans.leverera(storage, vanlig["id"], customer_id="c", kanal="slack", text="Hej")
    assert "testläge" not in str(vanligt_fel.value)

    tagna: list[str] = []

    async def ta(_s, tenant_id, _max):
        tagna.append(tenant_id)
        return []

    monkeypatch.setattr(webhooks, "_ta", ta)
    assert await webhooks.leverera_for_kund(storage, kund["id"]) == {"levererade": 0, "omforsok": 0, "misslyckade": 0}
    await webhooks.leverera_for_kund(storage, vanlig["id"])
    # Båda kundernas kö tas; testkundens leveranser stoppas (se testet av
    # webhookleveranserna nedan), inget går ut.
    assert tagna == [kund["id"], vanlig["id"]]

    listade: list[str] = []

    async def lista(_s, tenant_id, **_k):
        listade.append(tenant_id)
        return []

    monkeypatch.setattr(handelser.lagring, "lista", lista)
    for tid in (kund["id"], vanlig["id"]):
        await handelser.skicka(storage, tid, next(iter(handelser.HANDELSER)), kontext={}, data={})
    assert listade == [vanlig["id"]]

    lasta: list[str] = []
    original = storage.get_agent_settings

    async def las(tenant_id, **k):
        lasta.append(tenant_id)
        return await original(tenant_id, **k)

    monkeypatch.setattr(storage, "get_agent_settings", las)
    await crm_synk.synka_prospekt(storage, kund["id"], {"company_name": "X"}, handelse="status")
    await crm_synk.synka_prospekt(storage, vanlig["id"], {"company_name": "X"}, handelse="status")
    # Testkunden läses bara för testläget (las_agent_installning), aldrig för
    # synkens val; den vanliga kunden läses för synkens val som förut.
    assert lasta.count(kund["id"]) == 0 and lasta.count(vanlig["id"]) == 1



async def test_pollern_hamtar_inte_testkundens_inkorg(monkeypatch):
    from app.email_pipeline import poller

    storage = MemoryStorage()
    kund = await _testkund(storage)
    vanlig = await storage.create_tenant(slug="kund-77aa88bb", name="Riktig AB")
    lyft = await _testkund(storage, slug="testkund-ee11ff22", nyckel="snajp_live_" + "u" * 32)
    await testlage.satt_undantag(storage, lyft["id"], undantag=True, av=None)
    for tid in (kund["id"], vanlig["id"], lyft["id"]):
        await storage.upsert_mailbox(tid, provider="imap", address=f"{tid}@exempel.se", imap_host="imap.exempel.se")
    synkade: list[str] = []

    async def synka(_s, tenant_id, _slug, _m, **_k):
        synkade.append(tenant_id)
        return {"fetched": 0, "processed": 0}

    monkeypatch.setattr(poller, "sync_mailbox", synka)
    await poller.sync_all_mailboxes(storage)
    assert kund["id"] not in synkade
    assert vanlig["id"] in synkade and lyft["id"] in synkade


# -- Taket ---------------------------------------------------------------------


async def test_tio_samtidiga_bokningar_och_inte_en_till():
    storage = MemoryStorage()
    kund = await _testkund(storage)
    nu = datetime(2026, 12, 3, 9, 0, tzinfo=timezone.utc)
    utfall = await asyncio.gather(
        *[testlage.boka_korning(storage, kund["id"], nu=nu) for _ in range(15)], return_exceptions=True
    )
    platser = [u for u in utfall if isinstance(u, str)]
    avvisade = [u for u in utfall if isinstance(u, HTTPException)]
    assert len(platser) == 10 and len(set(platser)) == 10
    assert len(avvisade) == 5 and all(a.status_code == 429 for a in avvisade)
    assert avvisade[0].detail["kod"] == "testlage_dagstak"
    assert avvisade[0].detail["nollstalls"] == "2026-12-03T23:00:00+00:00"
    assert await testlage.anvanda_idag(storage, kund["id"], nu=nu) == 10


async def test_en_slappt_plats_gar_att_boka_igen():
    storage = MemoryStorage()
    kund = await _testkund(storage)
    nu = datetime(2026, 12, 3, 9, 0, tzinfo=timezone.utc)
    platser = [await testlage.boka_korning(storage, kund["id"], nu=nu) for _ in range(10)]
    await testlage.slapp_korning(storage, kund["id"], platser[3])
    assert await testlage.anvanda_idag(storage, kund["id"], nu=nu) == 9
    assert await testlage.boka_korning(storage, kund["id"], nu=nu) == platser[3]


async def test_dygnsskiftet_ar_svensk_midnatt():
    storage = MemoryStorage()
    kund = await _testkund(storage)
    # 22:59 UTC den 3 december är 23:59 svensk tid; 23:00 UTC är midnatt.
    sent = datetime(2026, 12, 3, 22, 59, tzinfo=timezone.utc)
    for _ in range(10):
        await testlage.boka_korning(storage, kund["id"], nu=sent)
    with pytest.raises(HTTPException):
        await testlage.boka_korning(storage, kund["id"], nu=sent)
    midnatt = datetime(2026, 12, 3, 23, 0, tzinfo=timezone.utc)
    assert await testlage.anvanda_idag(storage, kund["id"], nu=midnatt) == 0
    assert await testlage.boka_korning(storage, kund["id"], nu=midnatt)
    # Sommartid: midnatt är 22:00 UTC.
    assert testlage.nollstalls(datetime(2026, 7, 1, 12, 0, tzinfo=timezone.utc)).isoformat() == "2026-07-01T22:00:00+00:00"


@pytest.fixture
def startbar(monkeypatch):
    korda: list[dict] = []

    async def _inget(*_a, **_k):
        return None

    async def _korning(_state, post):
        korda.append(post)

    monkeypatch.setattr(leads_api, "_require_live_llm", lambda: None)
    monkeypatch.setattr(leads_api, "_kraev_leads_budget", _inget)
    monkeypatch.setattr(leads_api, "_validera_batch_kan_starta", _inget)
    monkeypatch.setattr(leads_api, "_run_batch", _korning)
    monkeypatch.setattr(leads_api, "_run_list_job", _korning)
    monkeypatch.setattr(leads_api, "_har_sokbar_malgrupp", lambda _icp: True)
    dubbelstart.nollstall()
    yield korda
    dubbelstart.nollstall()


async def _kor(klient, nyckel: str, limit: int, **extra):
    dubbelstart.nollstall()
    return await klient.post("/api/leads/runs/batch", headers={"X-API-Key": nyckel},
                             json={"limit": limit, "scope": "research", **extra})


async def test_elfte_korningen_svarar_429_och_listbyggen_raknas(startbar):
    async with app.router.lifespan_context(app):
        await _testkund(app.state.storage)
        async with _klient() as klient:
            svar = [await _kor(klient, TESTNYCKEL, 5, is_test=(i % 2 == 0)) for i in range(8)]
            listor = [
                await klient.post("/api/leads/listor", headers={"X-API-Key": TESTNYCKEL},
                                  json={"titel": f"Lista {i}", "antal": 25})
                for i in range(2)
            ]
            elfte = await _kor(klient, TESTNYCKEL, 1)
            elfte_lista = await klient.post("/api/leads/listor", headers={"X-API-Key": TESTNYCKEL},
                                            json={"titel": "En till", "antal": 5})
            lage = await klient.get("/api/testlage", headers={"X-API-Key": TESTNYCKEL})
    assert [s.status_code for s in svar] == [202] * 8, [s.text for s in svar]
    assert [s.status_code for s in listor] == [202, 202], [s.text for s in listor]
    assert elfte.status_code == 429 and _ar_testlagesfel(elfte, "testlage_dagstak"), elfte.text
    assert elfte.headers.get("retry-after")
    assert elfte_lista.status_code == 429 and _ar_testlagesfel(elfte_lista, "testlage_dagstak")
    assert len(startbar) == 10
    kropp = lage.json()
    assert kropp["testlage"] is True and kropp["korningar_kvar_idag"] == 0 and kropp["nollstalls"]


async def test_for_stor_bestallning_svarar_422_utan_att_ata_en_plats(startbar):
    async with app.router.lifespan_context(app):
        kund = await _testkund(app.state.storage)
        async with _klient() as klient:
            iris = await _kor(klient, TESTNYCKEL, 6)
            lista = await klient.post("/api/leads/listor", headers={"X-API-Key": TESTNYCKEL},
                                      json={"titel": "Stor", "antal": 26})
        assert await testlage.anvanda_idag(app.state.storage, kund["id"]) == 0
    assert iris.status_code == 422 and _ar_testlagesfel(iris, "testlage_max"), iris.text
    assert iris.json()["detail"]["grans"] == 5
    assert lista.status_code == 422 and lista.json()["detail"]["grans"] == 25
    assert startbar == []


async def test_vanlig_kund_har_inget_testlagestak(startbar):
    async with app.router.lifespan_context(app):
        async with _klient() as klient:
            svar = [await _kor(klient, settings.snajp_demo_api_key, 3) for _ in range(12)]
            stor = await _kor(klient, settings.snajp_demo_api_key, 14)
            lage = await klient.get("/api/testlage", headers=DEMO)
    assert all(s.status_code == 202 for s in svar), [s.text for s in svar]
    assert stor.status_code == 202, stor.text
    assert lage.json()["testlage"] is False and lage.json()["korningar_kvar_idag"] is None


async def test_en_start_som_dagstaket_avvisar_slapper_sin_plats(startbar, monkeypatch):
    from app.leads import dagstak

    async def avvisa(*_a, **_k):
        raise HTTPException(status_code=422, detail={"kod": "dagstak_natt"})

    monkeypatch.setattr(dagstak, "boka", avvisa)
    async with app.router.lifespan_context(app):
        kund = await _testkund(app.state.storage)
        async with _klient() as klient:
            svar = await _kor(klient, TESTNYCKEL, 5)
        assert await testlage.anvanda_idag(app.state.storage, kund["id"]) == 0
    assert svar.status_code == 422


async def test_autopiloten_startar_inget_i_testlage():
    from app.leads import autopilot

    storage = MemoryStorage()
    kund = await _testkund(storage)
    await storage.set_agent_settings(kund["id"], agent_type="leads",
                                     settings={"automation": {"autopilot": {"pa": True, "leads_per_dag": 5}}})
    nu = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
    assert (await autopilot.lage(storage, kund["id"], nu=nu))["utfall"] == "testlage"
    await testlage.satt_undantag(storage, kund["id"], undantag=True, av=None)
    assert (await autopilot.lage(storage, kund["id"], nu=nu))["utfall"] != "testlage"


# -- Uppgraderingen ------------------------------------------------------------


async def test_provperioden_lyfter_laget_i_samma_arbetsyta(monkeypatch):
    import app.notifications.prioriterat_mejl as mejl

    skickade: list[dict] = []

    async def skicka(rubrik, **k):
        skickade.append({"rubrik": rubrik, **k})
        return True

    monkeypatch.setattr(mejl, "skicka_prioriterat", skicka)
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        kund = await _testkund(storage)
        await storage.set_agent_settings(kund["id"], agent_type="leads", settings={"autonomy": "draft", "icp": {"x": 1}})
        async with _klient() as klient:
            som_kund = await klient.post(f"/api/admin/tenants/{kund['id']}/testlage/provperiod",
                                         headers={"X-API-Key": TESTNYCKEL})
            forsta = await klient.post(f"/api/admin/tenants/{kund['id']}/testlage/provperiod", headers=MASTER)
            andra = await klient.post(f"/api/admin/tenants/{kund['id']}/testlage/provperiod", headers=MASTER)
            lage = await klient.get("/api/testlage", headers={"X-API-Key": TESTNYCKEL})
        installningar = await storage.get_agent_settings(kund["id"], agent_type="leads")
        arenden = list(storage._plattformsarenden().values())
    assert som_kund.status_code == 403
    assert forsta.status_code == 200 and forsta.json()["startad"] is True, forsta.text
    assert andra.json()["startad"] is False
    assert andra.json()["provperiod_slut"] == forsta.json()["provperiod_slut"]
    start = datetime.fromisoformat(forsta.json()["provperiod_start"]).astimezone(testlage.STOCKHOLM).date()
    assert forsta.json()["provperiod_slut"] == testlage.provperiodens_slut(start).isoformat()
    assert lage.json()["testlage"] is False and lage.json()["lyft"] == "provperiod"
    # Allt annat står kvar.
    assert installningar["autonomy"] == "draft" and installningar["icp"] == {"x": 1}
    # Notisen: ett ärende utan personuppgifter, och ett mejl med numret.
    assert len(arenden) == 1 and TESTSLUG in arenden[0]["hande"]
    assert len(skickade) == 1 and skickade[0]["rubrik"] == "Ny provperiod"


async def test_provperiodens_slut_ar_tva_kalendermanader():
    assert testlage.provperiodens_slut(date(2026, 12, 3)) == date(2027, 2, 3)
    assert testlage.provperiodens_slut(date(2026, 12, 31)) == date(2027, 2, 28)
    assert testlage.provperiodens_slut(date(2027, 11, 30)) == date(2028, 1, 30)


async def test_en_vanlig_kund_kan_inte_starta_provperioden_har():
    async with app.router.lifespan_context(app):
        vanlig = await app.state.storage.create_tenant(slug="kund-77aa88bb", name="Riktig AB")
        async with _klient() as klient:
            svar = await klient.post(f"/api/admin/tenants/{vanlig['id']}/testlage/provperiod", headers=MASTER)
    assert svar.status_code == 409


# -- Undantaget ----------------------------------------------------------------


async def test_undantaget_satts_tas_bort_loggas_och_kraver_master(monkeypatch):
    from app.api import adminlogg

    loggade: list[str] = []

    async def logga(request):
        loggade.append(request.url.path)

    monkeypatch.setattr(adminlogg, "logga_masteranrop", logga)
    admin_id = "00000000-0000-4000-a000-0000000000ad"
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        kund = await _testkund(storage)
        vag = f"/api/admin/tenants/{kund['id']}/testlage"
        async with _klient() as klient:
            som_kund = await klient.put(vag, headers={"X-API-Key": TESTNYCKEL}, json={"undantag": True})
            satt = await klient.put(vag, headers={**MASTER, "X-Snajp-Admin": admin_id}, json={"undantag": True})
            last = await klient.get(vag, headers=MASTER)
            bort = await klient.put(vag, headers=MASTER, json={"undantag": False})
            lista = await klient.get("/api/admin/tenants", headers=MASTER)
        handelser = [e for e in storage.platform_events if e.get("source") == "admin.testlage"]
    assert som_kund.status_code == 403
    assert satt.status_code == 200 and satt.json()["testlage"] is False and satt.json()["lyft"] == "undantag"
    assert last.json()["undantag"] is True
    assert bort.json()["testlage"] is True and bort.json()["andrat"] is True
    # Tre master-anrop (sätt, läs, ta bort); kundnyckelns försök når aldrig loggen.
    assert loggade.count(vag) == 3, loggade
    assert [e["detail"]["undantag"] for e in handelser] == [True, False]
    assert handelser[0]["detail"]["admin_user_id"] == admin_id
    rad = next(t for t in lista.json()["tenants"] if t["id"] == kund["id"])
    assert rad["testlage"] is True
    assert all(t["testlage"] is False for t in lista.json()["tenants"] if not str(t.get("slug") or "").startswith("testkund-"))


async def test_lagets_svar_bar_inte_webbplatsbedomningen():
    storage = MemoryStorage()
    kund = await _testkund(storage)
    svar = await testlage.som_svar(storage, kund["id"])
    assert not {"webbrevision", "webbniva", "lan"} & set(svar)
    assert set(svar) == {
        "testlage", "testkund", "lyft", "provperiod_start", "provperiod_slut", "undantag",
        "korningar_per_dygn", "korningar_kvar_idag", "nollstalls", "max_leads_per_korning", "max_rader_per_lista",
        "arenden_per_dygn", "arenden_kvar_idag", "max_meddelanden_per_arende",
    }


# -- Granskningens fynd 2026-12-03 ---------------------------------------------


class _Raknare:
    """Räknar lagrets läsningar som testläget (app/testlage.py) gör. Andra
    moduler som läser samma metoder räknas inte."""

    def __init__(self, monkeypatch, storage):
        import sys

        self.anrop: list[str] = []
        for namn in ("get_tenant", "las_agent_installning"):
            original = getattr(storage, namn)

            async def raknad(*a, _namn=namn, _original=original, **k):
                if sys._getframe(1).f_globals.get("__name__") == "app.testlage":
                    self.anrop.append(_namn)
                return await _original(*a, **k)

            monkeypatch.setattr(storage, namn, raknad)


async def test_kand_slug_for_en_vanlig_kund_ror_aldrig_databasen(monkeypatch):
    storage = MemoryStorage()
    raknare = _Raknare(monkeypatch, storage)
    assert not await testlage.ar_testlage(storage, "vilken-som-helst", slug="kund-77aa88bb")
    assert raknare.anrop == []
    # Utan slug: ett uppslag första gången, sedan inga.
    vanlig = await storage.create_tenant(slug="kund-11aa22bb", name="Riktig AB")
    testlage.nollstall()
    for _ in range(3):
        assert not await testlage.ar_testlage(storage, vanlig["id"])
    assert raknare.anrop == ["get_tenant"]
    # En testkund med känd slug: bara läget läses, aldrig kundraden.
    kund = await _testkund(storage)
    raknare.anrop.clear()
    assert await testlage.ar_testlage(storage, kund["id"], slug=TESTSLUG)
    assert raknare.anrop == ["las_agent_installning"]


async def test_en_vanlig_kunds_chattfraga_gor_ingen_lasning_for_testlaget(monkeypatch):
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        testlage.nollstall()
        raknare = _Raknare(monkeypatch, storage)
        async with _klient() as klient:
            svar = await klient.post(
                "/api/chat", headers={**DEMO, "X-Snajp-Klient-Ip": "1.2.3.4"},
                json={"message": "Hej", "customer_email": "besok@exempel.se"},
            )
            vanlig = await storage.create_tenant(slug="kund-77aa88bb", name="Riktig AB", kraver_avtal=False)
            await storage.create_api_key(vanlig["id"], tenant_name=vanlig["name"], raw_key="snajp_live_" + "v" * 32)
            raknare.anrop.clear()
            svar2 = await klient.post(
                "/api/chat", headers={"X-API-Key": "snajp_live_" + "v" * 32, "X-Snajp-Klient-Ip": "1.2.3.4"},
                json={"message": "Hej", "customer_email": "besok@exempel.se"},
            )
    assert not _ar_testlagesfel(svar) and not _ar_testlagesfel(svar2), (svar.text, svar2.text)
    assert "las_agent_installning" not in raknare.anrop
    assert "get_tenant" not in raknare.anrop, raknare.anrop


async def test_en_vanlig_kunds_kopplande_vagar_lases_inte_for_testlaget(monkeypatch):
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        testlage.nollstall()
        vanlig = await storage.create_tenant(slug="kund-77aa88bb", name="Riktig AB", kraver_avtal=False)
        nyckel = "snajp_live_" + "v" * 32
        await storage.create_api_key(vanlig["id"], tenant_name=vanlig["name"], raw_key=nyckel)
        raknare = _Raknare(monkeypatch, storage)
        async with _klient() as klient:
            await klient.post("/api/inbox/sync", headers={"X-API-Key": nyckel})
            await klient.get("/api/testlage", headers={"X-API-Key": nyckel})
            await klient.get("/api/leads/korningar", headers={"X-API-Key": nyckel})
    assert "las_agent_installning" not in raknare.anrop
    # Kundraden kan läsas av vägarna själva; testläget gör det inte (slug ur nyckeln).
    assert raknare.anrop == [], raknare.anrop


async def test_crm_apit_provar_omfang_och_tillagg_fore_testlaget():
    async with app.router.lifespan_context(app):
        await _testkund(app.state.storage)
        async with _klient() as klient:
            svar = await klient.post("/api/crm/v1/webhooks", headers={"X-API-Key": TESTNYCKEL},
                                     json={"url": "https://exempel.se/hook", "events": ["company.created"]})
    # Testkunden saknar tillägget: samma svar som en vanlig kund utan tillägget.
    assert svar.status_code == 403 and svar.json()["detail"]["code"] == "addon_missing", svar.text


async def test_kunds_sparning_kan_inte_aterinfora_ett_borttaget_undantag():
    storage = MemoryStorage()
    kund = await _testkund(storage)
    await testlage.satt_undantag(storage, kund["id"], undantag=True, av=None)
    gammal_kopia = await storage.get_agent_settings(kund["id"], agent_type="leads")
    assert gammal_kopia["testlage"]["undantag"]
    await testlage.satt_undantag(storage, kund["id"], undantag=False, av=None)
    # Kundens PUT /api/leads/config skriver tillbaka det den läste innan.
    await storage.set_agent_settings(kund["id"], agent_type="leads", settings={**gammal_kopia, "autonomy": "draft"})
    sparat = await storage.get_agent_settings(kund["id"], agent_type="leads")
    assert sparat["autonomy"] == "draft"
    assert not sparat["testlage"]["undantag"]
    assert await testlage.ar_testlage(storage, kund["id"])
    # Och en skrivning som saknar nyckeln tar inte bort den.
    await storage.set_agent_settings(kund["id"], agent_type="leads", settings={"autonomy": "send"})
    assert "testlage" in await storage.get_agent_settings(kund["id"], agent_type="leads")


async def test_put_leads_config_ror_inte_testlaget():
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        kund = await _testkund(storage)
        await testlage.satt_undantag(storage, kund["id"], undantag=True, av=None)
        async with _klient() as klient:
            svar = await klient.put("/api/leads/config", headers={"X-API-Key": TESTNYCKEL}, json={"autonomy": "draft"})
        assert svar.status_code == 200, svar.text
        assert not await testlage.ar_testlage(storage, kund["id"])


async def test_webhookleveranser_fran_testlaget_gar_inte_ut_efter_lyftet(monkeypatch):
    from app.crm import lagring as crm_lagring
    from app.crm import webhooks

    storage = MemoryStorage()
    kund = await _testkund(storage)
    skickade: list[str] = []

    async def skicka(_webhook, leverans):
        skickade.append(leverans["id"])
        return 200, None

    async def hakar(_s, _t):
        return [{"id": "w1", "aktiv": True}]

    monkeypatch.setattr(webhooks, "_skicka", skicka)
    monkeypatch.setattr(webhooks, "lista", hakar)

    async def ny(namn):
        return await crm_lagring._in(storage, kund["id"], "crm_webhook_leveranser", {
            "webhook_id": "w1", "handelsetyp": "company.created", "kropp": {"namn": namn},
            "status": "vantar", "forsok": 0, "nasta_forsok_at": crm_lagring.nu()})

    i_testlaget = await ny("under testläget, tagen")
    utfall = await webhooks.leverera_for_kund(storage, kund["id"])
    assert utfall["misslyckade"] == 1 and skickade == []
    rad = await crm_lagring._hamta(storage, kund["id"], "crm_webhook_leveranser", i_testlaget["id"])
    assert rad["status"] == "misslyckad" and "testläget" in rad["fel"]

    vantande = await ny("väntade när läget lyftes")
    await testlage.starta_provperiod(storage, kund["id"])
    rad = await crm_lagring._hamta(storage, kund["id"], "crm_webhook_leveranser", vantande["id"])
    assert rad["status"] == "misslyckad"
    await webhooks.leverera_for_kund(storage, kund["id"])
    assert skickade == []

    # Skicka om (en människas nya ja) och det som skapas efter lyftet går ut.
    await webhooks.skicka_om(storage, kund["id"], "w1", vantande["id"])
    efter = await ny("efter lyftet")
    await webhooks.leverera_for_kund(storage, kund["id"])
    assert sorted(skickade) == sorted([vantande["id"], efter["id"]])


async def test_listbygget_slapper_platsen_nar_kon_faller(startbar, monkeypatch):
    async def faller(*_a, **_k):
        raise RuntimeError("kön svarar inte")

    async with app.router.lifespan_context(app):
        kund = await _testkund(app.state.storage)
        monkeypatch.setattr(app.state.storage, "create_lead_list", faller)
        async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False),
                               base_url="http://test") as klient:
            svar = await klient.post("/api/leads/listor", headers={"X-API-Key": TESTNYCKEL},
                                     json={"titel": "Lista", "antal": 5})
        assert svar.status_code == 500
        assert await testlage.anvanda_idag(app.state.storage, kund["id"]) == 0


async def test_iris_slapper_platsen_nar_koandet_faller(startbar, monkeypatch):
    class Strom:
        async def enqueue(self, _post):
            raise RuntimeError("strömmen svarar inte")

    async with app.router.lifespan_context(app):
        kund = await _testkund(app.state.storage)
        monkeypatch.setattr(app.state, "leadsstrom", Strom(), raising=False)
        async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False),
                               base_url="http://test") as klient:
            svar = await _kor(klient, TESTNYCKEL, 5)
        assert svar.status_code == 500
        assert await testlage.anvanda_idag(app.state.storage, kund["id"]) == 0


async def test_agentens_skrivande_verktyg_simuleras_i_testlage(monkeypatch):
    from app.integrationer import http_verktyg, katalog

    sedda: list[bool] = []

    async def kor(_forfragan, *, simulera=False, **_k):
        sedda.append(simulera)
        return http_verktyg.Verktygsresultat(verktyg="x", ok=True)

    monkeypatch.setattr(http_verktyg, "kor", kor)
    storage = MemoryStorage()
    kund = await _testkund(storage)
    vanlig = await storage.create_tenant(slug="kund-77aa88bb", name="Riktig AB")
    for tid in (kund["id"], vanlig["id"]):
        korare = katalog._http_korare(object(), {}, "x", tvinga=await testlage.ar_testlage(storage, tid))
        await korare({}, {}, False)
    assert sedda == [True, False]
    # bygg_katalog sätter tvånget ur testläget.
    kallor = []

    async def lista(_s, tenant_id, **_k):
        kallor.append(tenant_id)
        return []

    monkeypatch.setattr(katalog.lagring, "lista", lista)
    assert not (await katalog.bygg_katalog(storage, kund["id"])).verktyg


async def test_provperiodens_start_bar_anvandarens_id_men_mejlet_gor_det_inte(monkeypatch):
    import app.notifications.prioriterat_mejl as mejl

    skickade: list[dict] = []

    async def skicka(rubrik, **k):
        skickade.append({"rubrik": rubrik, **k})
        return True

    monkeypatch.setattr(mejl, "skicka_prioriterat", skicka)
    anvandare = "00000000-0000-4000-a000-0000000000ee"
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        kund = await _testkund(storage)
        async with _klient() as klient:
            svar = await klient.post(f"/api/admin/tenants/{kund['id']}/testlage/provperiod", headers=MASTER,
                                     json={"user_id": anvandare})
        handelser = [e for e in storage.platform_events if e.get("source") == "testlage.provperiod"]
        arenden = list(storage._plattformsarenden().values())
    assert svar.status_code == 200, svar.text
    assert handelser and handelser[0]["detail"]["user_id"] == anvandare
    assert anvandare in arenden[0]["hande"]
    assert len(skickade) == 1 and anvandare not in repr(skickade[0])


async def test_adminens_fel_bar_text_pa_bada_spraken():
    async with app.router.lifespan_context(app):
        vanlig = await app.state.storage.create_tenant(slug="kund-77aa88bb", name="Riktig AB")
        async with _klient() as klient:
            saknas = await klient.put("/api/admin/tenants/00000000-0000-4000-a000-00000000dead/testlage",
                                      headers=MASTER, json={"undantag": True})
            felformad = await klient.get("/api/admin/tenants/inte-ett-id/testlage", headers=MASTER)
            inte_test = await klient.put(f"/api/admin/tenants/{vanlig['id']}/testlage",
                                         headers=MASTER, json={"undantag": True})
    for svar, status, kod in ((saknas, 404, "kund_saknas"), (felformad, 404, "kund_saknas"),
                              (inte_test, 409, "inte_testkund")):
        detalj = svar.json()["detail"]
        assert svar.status_code == status and detalj["kod"] == kod, svar.text
        assert detalj["message"] and detalj["message_en"] and detalj["message"] != detalj["message_en"]


async def test_adminens_kundlista_laser_testkunden_en_gang_och_vanliga_aldrig(monkeypatch):
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        testlage.nollstall()
        await _testkund(storage)
        await storage.create_tenant(slug="kund-77aa88bb", name="Riktig AB")
        raknare = _Raknare(monkeypatch, storage)
        async with _klient() as klient:
            svar = await klient.get("/api/admin/tenants", headers=MASTER)
    assert svar.status_code == 200
    assert raknare.anrop == ["las_agent_installning"], raknare.anrop


# -- Supportärenden: eget tak och högst fem meddelanden (Anton 2026-12-03) -------

ANVANDARE = {"X-Snajp-User": "00000000-0000-4000-a000-0000000000aa", "X-Snajp-Roll": "agare"}


def _session(n: int) -> str:
    return f"{n:08d}-0000-4000-a000-000000000000@session.snajp.se"


async def _chatta(klient, nyckel: str, session: str | None, text: str = "Hej"):
    kropp = {"message": text}
    if session:
        kropp["customer_email"] = session
    return await klient.post("/api/chat", headers={"X-API-Key": nyckel, **ANVANDARE}, json=kropp)


async def test_tio_samtidiga_arenden_och_inte_ett_till_och_taken_ar_skilda():
    storage = MemoryStorage()
    kund = await _testkund(storage)
    nu = datetime(2026, 12, 3, 9, 0, tzinfo=timezone.utc)
    utfall = await asyncio.gather(
        *[testlage.boka_supportmeddelande(storage, kund["id"], nyckel=_session(i), nu=nu) for i in range(15)],
        return_exceptions=True,
    )
    bokade = [u for u in utfall if isinstance(u, list)]
    avvisade = [u for u in utfall if isinstance(u, HTTPException)]
    assert len(bokade) == 10 and len(avvisade) == 5
    assert all(a.status_code == 429 and a.detail["kod"] == "testlage_dagstak" and a.detail["tak"] == "arenden"
               for a in avvisade)
    assert avvisade[0].detail["message_en"].startswith("In test mode you can try 10 support cases per day")
    assert await testlage.anvanda_idag(storage, kund["id"], nu=nu, tak="arenden") == 10
    # Körningarnas tak är orört: tio körningar går fortfarande samma dygn.
    for _ in range(10):
        await testlage.boka_korning(storage, kund["id"], nu=nu)
    with pytest.raises(HTTPException) as fel:
        await testlage.boka_korning(storage, kund["id"], nu=nu)
    assert fel.value.detail["tak"] == "korningar"


async def test_foljdmeddelanden_kostar_ingen_plats_och_det_sjatte_stoppas():
    storage = MemoryStorage()
    kund = await _testkund(storage)
    nu = datetime(2026, 12, 3, 9, 0, tzinfo=timezone.utc)
    for _ in range(5):
        await testlage.boka_supportmeddelande(storage, kund["id"], nyckel=_session(1), nu=nu)
    assert await testlage.anvanda_idag(storage, kund["id"], nu=nu, tak="arenden") == 1
    with pytest.raises(HTTPException) as fel:
        await testlage.boka_supportmeddelande(storage, kund["id"], nyckel=_session(1), nu=nu)
    assert fel.value.status_code == 429 and fel.value.detail["kod"] == "testlage_meddelanden"
    assert fel.value.detail["max_meddelanden"] == 5 and fel.value.detail["message_en"]
    # Det sjätte åt ingen ärendeplats. Ett nytt ärende börjar om på noll.
    assert await testlage.anvanda_idag(storage, kund["id"], nu=nu, tak="arenden") == 1
    for _ in range(5):
        await testlage.boka_supportmeddelande(storage, kund["id"], nyckel=_session(2), nu=nu)
    assert await testlage.anvanda_idag(storage, kund["id"], nu=nu, tak="arenden") == 2


async def test_ett_samtal_som_fortsatter_nasta_dygn_far_inga_nya_meddelanden():
    storage = MemoryStorage()
    kund = await _testkund(storage)
    sent = datetime(2026, 12, 3, 22, 59, tzinfo=timezone.utc)
    midnatt = datetime(2026, 12, 3, 23, 0, tzinfo=timezone.utc)
    for _ in range(3):
        await testlage.boka_supportmeddelande(storage, kund["id"], nyckel=_session(1), nu=sent)
    # Nytt dygn: samtalet har redan räknats som ett ärende och kostar ingen ny
    # plats (granskningen 2026-12-03), men har bara två meddelanden kvar. Det
    # gäller också när det nya dygnets platser är slut.
    for i in range(10):
        await testlage.boka_supportmeddelande(storage, kund["id"], nyckel=_session(100 + i), nu=midnatt)
    for _ in range(2):
        await testlage.boka_supportmeddelande(storage, kund["id"], nyckel=_session(1), nu=midnatt)
    assert await testlage.anvanda_idag(storage, kund["id"], nu=midnatt, tak="arenden") == 10
    # Ett samtals-id från förra dygnet som aldrig bokade en plats är ett nytt
    # ärende, inte en fortsättning: dagens platser är slut.
    with pytest.raises(HTTPException) as nytt:
        await testlage.boka_supportmeddelande(storage, kund["id"], nyckel=_session(2), nu=midnatt)
    assert nytt.value.detail["kod"] == "testlage_dagstak"
    with pytest.raises(HTTPException) as fel:
        await testlage.boka_supportmeddelande(storage, kund["id"], nyckel=_session(1), nu=midnatt)
    assert fel.value.detail["kod"] == "testlage_meddelanden"


async def test_testchatten_raknar_samtal_och_meddelanden_vanlig_kund_obegransad():
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        kund = await _testkund(storage)
        vanlig = await storage.create_tenant(slug="kund-77aa88bb", name="Riktig AB", kraver_avtal=False)
        vanlig_nyckel = "snajp_live_" + "v" * 32
        await storage.create_api_key(vanlig["id"], tenant_name=vanlig["name"], raw_key=vanlig_nyckel)
        async with _klient() as klient:
            fem = [await _chatta(klient, TESTNYCKEL, _session(1), f"Fråga {i}") for i in range(5)]
            sjatte = await _chatta(klient, TESTNYCKEL, _session(1), "Fråga 6")
            nytt = await _chatta(klient, TESTNYCKEL, _session(2))
            vanliga = [await _chatta(klient, vanlig_nyckel, _session(9), f"Fråga {i}") for i in range(7)]
            lage = await klient.get("/api/testlage", headers={"X-API-Key": TESTNYCKEL})
        anvanda = await testlage.anvanda_idag(storage, kund["id"], tak="arenden")
    assert [s.status_code for s in fem] == [202] * 5, [s.text for s in fem]
    assert sjatte.status_code == 429 and _ar_testlagesfel(sjatte, "testlage_meddelanden"), sjatte.text
    assert nytt.status_code == 202, nytt.text
    assert anvanda == 2
    assert all(s.status_code == 202 for s in vanliga), [s.text for s in vanliga]
    kropp = lage.json()
    assert kropp["arenden_per_dygn"] == 10 and kropp["arenden_kvar_idag"] == 8
    assert kropp["max_meddelanden_per_arende"] == 5


async def test_chattens_platser_slapps_nar_mottagningen_faller(monkeypatch):
    from app.api import chat as chat_api

    async def faller(*_a, **_k):
        raise RuntimeError("jobbet gick inte att skapa")

    async with app.router.lifespan_context(app):
        storage = app.state.storage
        kund = await _testkund(storage)
        monkeypatch.setattr(chat_api, "_ta_emot", faller)
        async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False),
                               base_url="http://test") as klient:
            svar = await _chatta(klient, TESTNYCKEL, _session(1))
        assert svar.status_code == 500
        assert await testlage.anvanda_idag(storage, kund["id"], tak="arenden") == 0
        assert await storage.get_leads_job_status(kund["id"], testlage.meddelande_id(kund["id"], _session(1), 1)) == "failed"


async def test_testmejlen_raknas_som_arenden_och_omkorning_som_meddelanden(monkeypatch):
    from app.api import inbox as inbox_api

    async def ingen_processning(*_a, **_k):
        return None

    monkeypatch.setattr(inbox_api, "_processa_i_bakgrunden", ingen_processning)

    async def process(*_a, **_k):
        return {"action": "draft"}

    monkeypatch.setattr(inbox_api, "process_email", process)
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        kund = await _testkund(storage)
        async with _klient() as klient:
            forsta = await klient.post("/api/inbox/mock", headers={"X-API-Key": TESTNYCKEL}, json={"antal": 8})
            andra = await klient.post("/api/inbox/mock", headers={"X-API-Key": TESTNYCKEL},
                                      json={"antal": 5, "category": "garanti"})
            tredje = await klient.post("/api/inbox/mock", headers={"X-API-Key": TESTNYCKEL}, json={"antal": 2})
            mejl_id = forsta.json()["email_ids"][0]
            omkorningar = [await klient.post(f"/api/inbox/{mejl_id}/processa-om", headers={"X-API-Key": TESTNYCKEL})
                           for _ in range(5)]
            vanlig = await klient.post("/api/inbox/mock", headers=DEMO, json={"antal": 8})
        anvanda = await testlage.anvanda_idag(storage, kund["id"], tak="arenden")
    assert forsta.status_code == 201 and forsta.json()["ingested"] == 8, forsta.text
    # Bara två platser kvar: två av fem läses in.
    assert andra.status_code == 201 and andra.json()["ingested"] == 2, andra.text
    assert tredje.status_code == 429 and tredje.json()["detail"]["tak"] == "arenden", tredje.text
    assert anvanda == 10
    # Mejlet räknades när det lästes in (meddelande 1); fyra omkörningar till ryms.
    koder = [s.status_code for s in omkorningar]
    assert 429 not in koder[:4], koder
    assert koder[4] == 429 and omkorningar[4].json()["detail"]["kod"] == "testlage_meddelanden"
    assert vanlig.status_code == 201 and vanlig.json()["ingested"] == 8


# -- Granskningen av supportärendena 2026-12-03 ----------------------------------

DELAD_NYCKEL = "snajp_live_" + "d" * 32


async def _delad(storage) -> dict:
    return await _testkund(storage, slug="testkund", nyckel=DELAD_NYCKEL)


async def test_den_delade_testkunden_ar_alltid_i_testlage_och_kan_inte_lyftas():
    storage = MemoryStorage()
    kund = await _delad(storage)
    lage = await testlage.lage(storage, kund["id"])
    assert lage.aktiv and lage.testkund
    assert await testlage.ar_testlage(storage, kund["id"], slug="testkund")
    # Inte ens ett sparat lyft lyfter den.
    await testlage._spara(storage, kund["id"], {"provperiod_start": "2026-12-01T10:00:00+00:00",
                                                 "undantag": {"satt_at": "2026-12-01T10:00:00+00:00"}})
    assert await testlage.ar_testlage(storage, kund["id"])
    for anrop in (testlage.starta_provperiod(storage, kund["id"]),
                  testlage.satt_undantag(storage, kund["id"], undantag=True, av=None)):
        with pytest.raises(HTTPException) as fel:
            await anrop
        assert fel.value.status_code == 409 and fel.value.detail["kod"] == "delad_testkund"
        assert fel.value.detail["message"] != fel.value.detail["message_en"]
    # Den minns aldrig som en vanlig kund.
    testlage.nollstall()
    for _ in range(2):
        assert await testlage.ar_testlage(storage, kund["id"])


@pytest.mark.parametrize(("metod", "vag", "kropp"), SPARRADE)
async def test_den_delade_testkunden_stoppas_pa_varje_sparrad_vag(metod, vag, kropp, monkeypatch):
    from app.crm import tillgang

    async def har(*_a, **_k):
        return True

    monkeypatch.setattr(tillgang, "har_tillgang", har)
    async with app.router.lifespan_context(app):
        await _delad(app.state.storage)
        async with _klient() as klient:
            svar = await _anropa(klient, metod, vag, kropp, DELAD_NYCKEL)
            lage = await klient.get("/api/testlage", headers={"X-API-Key": DELAD_NYCKEL})
    assert svar.status_code == 403 and _ar_testlagesfel(svar), svar.text
    assert lage.json()["testlage"] is True and lage.json()["testkund"] is True


async def test_den_delade_testkundens_widget_svarar_inte_och_adminen_ser_testlaget():
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        kund = await _delad(storage)
        async with _klient() as klient:
            widget = await klient.post("/api/chat", headers={"X-API-Key": DELAD_NYCKEL, "X-Snajp-Klient-Ip": "1.2.3.4"},
                                       json={"message": "Hej", "customer_email": _session(1)})
            undantag = await klient.put(f"/api/admin/tenants/{kund['id']}/testlage", headers=MASTER,
                                        json={"undantag": True})
            lista = await klient.get("/api/admin/tenants", headers=MASTER)
    assert widget.status_code == 403 and _ar_testlagesfel(widget)
    assert undantag.status_code == 409 and undantag.json()["detail"]["kod"] == "delad_testkund"
    assert next(t for t in lista.json()["tenants"] if t["id"] == kund["id"])["testlage"] is True


async def test_samtidiga_forsta_meddelanden_nar_platserna_ar_slut_gar_inte_igenom():
    storage = MemoryStorage()
    kund = await _testkund(storage)
    nu = datetime(2026, 12, 3, 9, 0, tzinfo=timezone.utc)
    for i in range(10):
        await testlage.boka_supportmeddelande(storage, kund["id"], nyckel=_session(100 + i), nu=nu)
    # Samma påhittade adress, tjugo gånger samtidigt: inget går igenom som följdmeddelande.
    utfall = await asyncio.gather(
        *[testlage.boka_arende(storage, kund["id"], nyckel=_session(1), nu=nu) for _ in range(20)],
        return_exceptions=True,
    )
    assert all(isinstance(u, HTTPException) and u.detail["kod"] == "testlage_dagstak" for u in utfall), utfall
    assert await storage.get_leads_job_status(kund["id"], testlage.samtal_id(kund["id"], _session(1))) is None


async def test_samtidiga_forsta_meddelanden_med_en_plats_kvar_tar_exakt_en_plats():
    storage = MemoryStorage()
    kund = await _testkund(storage)
    nu = datetime(2026, 12, 3, 9, 0, tzinfo=timezone.utc)
    for i in range(9):
        await testlage.boka_supportmeddelande(storage, kund["id"], nyckel=_session(100 + i), nu=nu)
    utfall = await asyncio.gather(
        *[testlage.boka_arende(storage, kund["id"], nyckel=_session(1), nu=nu) for _ in range(20)],
        return_exceptions=True,
    )
    bokade = [u for u in utfall if isinstance(u, list) and u]
    assert len(bokade) == 1
    # Övriga är följdmeddelanden i samma ärende ([]) eller fick 429 innan markören fanns.
    assert all(u == [] or isinstance(u, HTTPException) for u in utfall if u not in bokade)
    assert await testlage.anvanda_idag(storage, kund["id"], nu=nu, tak="arenden") == 10


async def test_hamta_testmail_bokar_fore_raderingen_och_tar_tre_som_standard(monkeypatch):
    from app.api import inbox as inbox_api

    async def ingen_processning(*_a, **_k):
        return None

    monkeypatch.setattr(inbox_api, "_processa_i_bakgrunden", ingen_processning)
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        kund = await _testkund(storage)
        async with _klient() as klient:
            forsta = await klient.post("/api/inbox/mock", headers={"X-API-Key": TESTNYCKEL})
            assert forsta.json()["ingested"] == 3, forsta.text
            await klient.post("/api/inbox/mock", headers={"X-API-Key": TESTNYCKEL}, json={"antal": 6})
            # En plats kvar och två samtidiga tryck: ett läser in ett mejl, det
            # andra får 429 och har inte rört inkorgen.
            raderade: list[int] = []
            original = storage.delete_mock_emails

            async def radera(*a, **k):
                antal = await original(*a, **k)
                raderade.append(antal)
                return antal

            monkeypatch.setattr(storage, "delete_mock_emails", radera)
            a, b = await asyncio.gather(
                klient.post("/api/inbox/mock", headers={"X-API-Key": TESTNYCKEL}, json={"antal": 3}),
                klient.post("/api/inbox/mock", headers={"X-API-Key": TESTNYCKEL}, json={"antal": 3}),
            )
            fore_vanlig = list(raderade)
            vanlig = await klient.post("/api/inbox/mock", headers=DEMO)
        anvanda = await testlage.anvanda_idag(storage, kund["id"], tak="arenden")
    koder = sorted([a.status_code, b.status_code])
    assert koder == [201, 429], (a.text, b.text)
    ok = a if a.status_code == 201 else b
    assert ok.json()["ingested"] == 1
    assert len(fore_vanlig) == 1, "bara det tryck som fick en plats rör inkorgen"
    assert anvanda == 10
    assert vanlig.json()["ingested"] == 8, "en vanlig kund får standardantalet som förut"


async def test_koppla_ur_inkorg_med_felformat_id_ar_404(monkeypatch):
    async with app.router.lifespan_context(app):
        storage = app.state.storage

        async def faller(*_a, **_k):
            raise RuntimeError("Postgres: invalid input syntax for type uuid")

        monkeypatch.setattr(storage, "delete_mailbox", faller)
        async with _klient() as klient:
            svar = await klient.delete("/api/inbox/mailboxes/inte-ett-id", headers=DEMO)
    assert svar.status_code == 404 and "finns inte" in svar.json()["detail"], svar.text


async def test_testkunden_far_inte_demoarbetsytans_sankta_timtak():
    """Genomgången 2026-12-03: det femte meddelandet i testchatten stoppades av
    demoarbetsytans timtak (20 LLM-anrop), långt före testlägets egna tak. En
    testkund får användarens vanliga timtak; en vanlig demoarbetsyta behåller
    det sänkta."""
    from app.api import rate_limit_db

    over_demotaket = rate_limit_db.DEMO_USER_HOURLY_LLM_CALLS + 5
    assert over_demotaket < rate_limit_db.USER_HOURLY_LLM_CALLS
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        testlage.nollstall()
        await _testkund(storage)
        for anvandare in ("testare-1", "demo-1"):
            await storage.record_rate_events(
                scope_kind="user", scope_id=anvandare, kind=rate_limit_db.LLM_CALL, count=over_demotaket
            )
        async with _klient() as klient:
            testkund = await klient.post(
                "/api/chat",
                headers={"X-API-Key": TESTNYCKEL, "X-Snajp-User": "testare-1", "X-Snajp-Roll": "agare", "X-Snajp-Demo": "true"},
                json={"message": "Hej", "customer_email": "samtal-1@session.snajp.se"},
            )
            demo = await klient.post(
                "/api/chat",
                headers={**DEMO, "X-Snajp-User": "demo-1", "X-Snajp-Roll": "agare", "X-Snajp-Demo": "true"},
                json={"message": "Hej", "customer_email": "samtal-2@session.snajp.se"},
            )
    assert testkund.status_code != 429, testkund.text
    assert demo.status_code == 429 and demo.json()["detail"]["kod"] == "tak_timme", demo.text
