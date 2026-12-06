"""Det gemensamma dagstaket för Snajp-adresser (granskningen av P2 2026-12-05,
fynd 11, prov test_06).

a) När taket var nått sa Godkänn bara "Godkänt. Mejlet skickas i tur och
   ordning", och listans läge bar varken skälet eller en sann tid. Nu bär både
   beskedet och listan skälet, på båda språken.
b) Sändaren för godkända utkast prövade taket per köpost, upp till 25 poster
   per kund och varv. Nu stannar kundens varv vid första posten som taket håller.
c) Kontrollen och sändningen görs atomiskt i processen: en plats reserveras
   före sändningen och lämnas tillbaka efteråt, så att två samtidiga utskick
   inte båda tar dagens sista plats.
"""
import uuid
from datetime import timedelta

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.api import leads as leads_api
from app.config import get_settings
from app.leads import avsandare, scheduler, utkaststatus
from app.storage.memory import MemoryStorage
from tests.leads.test_scheduler import GODKAND_BRODTEXT, TENANT, WITHIN_WINDOW_UTC, _FakeSendProvider, _seed

pytestmark = pytest.mark.anyio


async def _kund_vid_taket(monkeypatch, antal=1):
    monkeypatch.setenv("SNAJP_ADRESS_DAGSTAK", "1")
    get_settings.cache_clear()
    monkeypatch.setattr(get_settings(), "publik_bas_url", "https://snajp.test")
    storage = MemoryStorage()
    item_id, thread_id, _ = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC, autonomy="draft")
    storage.send_queue[TENANT][-1]["status"] = "awaiting_review"
    storage.tenants[TENANT].update({"slug": "kund-a", "active": True, "kraver_avtal": False, "mejlval": "snajp_adress"})
    rad = await avsandare.sakra_snajp_adress(storage, TENANT)
    await storage.andra_avsandare(TENANT, rad["id"], {"vidare_till": "vd@testbolaget.test"})
    # En ANNAN kund har redan använt dagens enda utskick från avsändardomänen.
    storage.outreach_messages.setdefault("tenant-b", []).append({
        "id": str(uuid.uuid4()), "thread_id": "t", "direction": "outbound", "sent_at": WITHIN_WINDOW_UTC - timedelta(minutes=5),
        "fran_adress": "kund-b@utskick.test", "body": "", "subject": "",
    })
    return storage, item_id, thread_id


async def test_kunden_far_veta_att_dagens_tak_ar_natt(monkeypatch):
    storage, item_id, thread_id = await _kund_vid_taket(monkeypatch)
    provider = _FakeSendProvider()
    riktig = scheduler.skicka_godkant
    monkeypatch.setattr(scheduler, "skicka_godkant", lambda *a, now, **k: riktig(*a, now=WITHIN_WINDOW_UTC, **k))
    monkeypatch.setattr("app.leads.send_provider.get_send_provider", lambda: provider)
    nyckel = f"snajp_live_{uuid.uuid4().hex}"
    await storage.create_api_key(TENANT, tenant_name="Testbolaget AB", raw_key=nyckel)
    app = FastAPI()
    app.include_router(leads_api.router)
    app.state.storage = storage
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", headers={"X-API-Key": nyckel}) as k:
        svar = (await k.post(f"/api/leads/queue/{item_id}/approve")).json()
    post = storage.send_queue[TENANT][-1]
    lage = utkaststatus.harled(
        {"ko_status": post["status"], "gate_checks": post["gate_checks"], "queue_item_id": post["id"], "scheduled_at": post["scheduled_at"]},
        now=WITHIN_WINDOW_UTC,
    )
    assert provider.sent == [] and post["gate_checks"]["send_guard_regel"] == "snajpadress_dagstak"
    fel = []
    if "tak" not in svar["besked"].lower():
        fel.append(f"Godkänn svarar bara: {svar['besked']!r}")
    if not lage.get("utkast_skal"):
        fel.append(f"listans läge: status={lage['utkast_status']}, skäl={lage.get('utkast_skal')}, skickas_tidigast={lage.get('skickas_tidigast')}")
    assert not fel, "; ".join(fel)


async def test_taket_provas_en_gang_per_varv_inte_per_kopost(monkeypatch):
    storage, item_id, thread_id = await _kund_vid_taket(monkeypatch)
    godkant = {"approved_by": "human", "via": "granskningskön", "godkand_at": WITHIN_WINDOW_UTC.isoformat(), "godkand_i": "main"}
    storage.send_queue[TENANT][-1].update({"status": "queued", "gate_checks": dict(godkant)})
    # 39 godkända utkast till i kundens kö.
    for i in range(39):
        tid, mid = str(uuid.uuid4()), str(uuid.uuid4())
        storage.outreach_threads[TENANT][tid] = {"id": tid, "language_state": "sv", "last_inbound_at": None, "prospect_email": f"info@bolag{i}.se"}
        storage.outreach_messages[TENANT].append({"id": mid, "thread_id": tid, "direction": "outbound", "sent_at": None,
                                                  "body": GODKAND_BRODTEXT, "subject": "En idé", "humanizer_variant": "snajp:humanizer-svenska"})
        storage.send_queue[TENANT].append({"id": str(uuid.uuid4()), "thread_id": tid, "scheduled_at": WITHIN_WINDOW_UTC,
                                           "status": "queued", "gate_checks": dict(godkant)})
    skrivningar, takfragor = [], []
    riktig_skriv, riktig_tak = storage.update_send_queue_status, storage.snajpadress_skickade

    async def skriv(*a, **k):
        skrivningar.append(1)
        return await riktig_skriv(*a, **k)

    async def tak(*a, **k):
        takfragor.append(1)
        return await riktig_tak(*a, **k)

    monkeypatch.setattr(storage, "update_send_queue_status", skriv)
    monkeypatch.setattr(storage, "snajpadress_skickade", tak)

    class _Nu(scheduler.datetime):
        @classmethod
        def now(cls, tz=None):
            return WITHIN_WINDOW_UTC

    monkeypatch.setattr(scheduler, "datetime", _Nu)
    utfall = await scheduler.process_godkanda(storage, _FakeSendProvider())
    assert len(takfragor) <= 1 and len(skrivningar) <= 1, (
        f"ett varv med taket nått: {len(utfall)} poster prövade, {len(takfragor)} frågor om taket, "
        f"{len(skrivningar)} omskrivna köposter"
    )


async def test_listan_bar_skalet_pa_bada_spraken():
    lage = utkaststatus.harled(
        {"ko_status": "queued", "queue_item_id": "k1", "scheduled_at": None, "gate_checks": {
            "approved_by": "human", "send_guard_regel": "snajpadress_dagstak",
            "send_guard_skal": scheduler.SNAJPADRESS_TAK_SKAL, "send_guard_skal_en": scheduler.SNAJPADRESS_TAK_SKAL_EN,
        }},
        now=WITHIN_WINDOW_UTC,
    )
    assert lage["utkast_status"] == "godkant"
    assert lage["utkast_skal"] == scheduler.SNAJPADRESS_TAK_SKAL
    assert lage["utkast_skal_en"] == scheduler.SNAJPADRESS_TAK_SKAL_EN
    assert lage["utkast_regel"] == "snajpadress_dagstak"


async def test_tva_samtidiga_utskick_tar_inte_samma_sista_plats(monkeypatch):
    import asyncio

    monkeypatch.setenv("SNAJP_ADRESS_DAGSTAK", "1")
    get_settings.cache_clear()
    storage = MemoryStorage()
    riktig = storage.snajpadress_skickade

    async def langsam(*a, **k):
        # Båda läser taket innan något hunnit skickas.
        await asyncio.sleep(0.01)
        return await riktig(*a, **k)

    monkeypatch.setattr(storage, "snajpadress_skickade", langsam)
    svar = await asyncio.gather(*(scheduler._reservera_snajputskick(storage, WITHIN_WINDOW_UTC) for _ in range(2)))
    assert sorted(svar) == [False, True]
    scheduler._slapp_snajputskick()
    assert await scheduler._reservera_snajputskick(storage, WITHIN_WINDOW_UTC) is True
    scheduler._slapp_snajputskick()


def test_listans_och_sandarens_hallande_sparrar_ar_samma():
    assert utkaststatus.HALLER_KON == scheduler.AVSANDARE_HALLER


async def test_ett_direkt_anrop_utan_sandarens_ram_lacker_aldrig_en_plats(monkeypatch):
    """_process_due_item utan process_due_item runt sig (testerna, agentens
    verktyg) har ingen som lämnar tillbaka en plats. Den tar därför ingen: förut
    låg platsen kvar i processen, och nästa utskick med tak 1 såg taket nått
    (test_avsandare_utskick föll beroende på ordningen)."""
    storage, item_id, _ = await _kund_vid_taket(monkeypatch)
    storage.outreach_messages["tenant-b"].clear()  # taket är inte nått
    post = storage.send_queue[TENANT][-1]
    post["status"] = "queued"
    utfall = await scheduler._process_due_item(storage, TENANT, post, _FakeSendProvider(), now=WITHIN_WINDOW_UTC, godkant={"approved_by": "human"})
    assert utfall == "sent"
    assert scheduler._snajp_reserverade == 0


# -- Andra rättningsrundan (2026-12-06): varje sändväg tar en plats -----------------------------------
#
# Reservationen satt bara i process_due_item. Godkänn och skicka, Skicka nu,
# körningens och kampanjens utskick och konversationens svar går genom
# skicka_godkant, som anropade _process_due_item direkt och prövade taket utan
# att räkna platser som tagits men inte skickats (granskarens prov2 test_06).


class _LangsamSandare:
    levererar = False

    def __init__(self):
        self.sent = []

    async def send(self, *, to, subject, body, from_email=None, from_name=None, reply_to=None, **mer):
        import asyncio

        await asyncio.sleep(0.05)  # nätet: den andra hinner pröva taket under tiden
        self.sent.append({"to": to, "from_email": from_email})
        return "lev"


async def _tva_poster_under_taket(monkeypatch):
    storage, item_id, _ = await _kund_vid_taket(monkeypatch)
    storage.outreach_messages["tenant-b"].clear()  # i dag: 0 av 1 använda
    tid, mid, kid = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
    storage.outreach_threads[TENANT][tid] = {"id": tid, "language_state": "sv", "last_inbound_at": None, "prospect_email": "info@bolag2.se"}
    storage.outreach_messages[TENANT].append({"id": mid, "thread_id": tid, "direction": "outbound", "sent_at": None,
                                              "body": GODKAND_BRODTEXT, "subject": "En idé", "humanizer_variant": "snajp:humanizer-svenska"})
    storage.send_queue[TENANT].append({"id": kid, "thread_id": tid, "scheduled_at": WITHIN_WINDOW_UTC,
                                       "status": "awaiting_review", "gate_checks": {}})
    return storage, item_id, kid


async def test_tva_samtidiga_godkann_och_skicka_tar_inte_samma_sista_plats(monkeypatch):
    import asyncio

    storage, a, b = await _tva_poster_under_taket(monkeypatch)
    sandare = _LangsamSandare()
    utfall = await asyncio.gather(*(
        scheduler.skicka_godkant(storage, TENANT, k, sandare, now=WITHIN_WINDOW_UTC, direkt=True) for k in (a, b)
    ))
    assert len(sandare.sent) == 1, f"tak 1, men {len(sandare.sent)} skickade: {[u[0] for u in utfall]}"
    assert sorted(u[0] for u in utfall) == ["requeued", "sent"]
    assert scheduler._snajp_reserverade == 0


async def test_sandaren_och_godkann_och_skicka_samtidigt_tar_inte_samma_sista_plats(monkeypatch):
    import asyncio

    storage, a, b = await _tva_poster_under_taket(monkeypatch)
    godkant = {"approved_by": "human", "via": "granskningskön", "godkand_at": WITHIN_WINDOW_UTC.isoformat(), "godkand_i": "main"}
    post_a = next(p for p in storage.send_queue[TENANT] if p["id"] == a)
    post_a.update({"status": "queued", "gate_checks": dict(godkant)})
    sandare = _LangsamSandare()
    await asyncio.gather(
        scheduler.process_due_item(storage, TENANT, dict(post_a), sandare, now=WITHIN_WINDOW_UTC, godkant=godkant),
        scheduler.skicka_godkant(storage, TENANT, b, sandare, now=WITHIN_WINDOW_UTC, direkt=True),
    )
    assert len(sandare.sent) == 1, f"tak 1, men {len(sandare.sent)} skickade"
    assert scheduler._snajp_reserverade == 0


async def test_en_plats_lamnas_tillbaka_nar_godkann_och_skicka_faller(monkeypatch):
    storage, a, _ = await _tva_poster_under_taket(monkeypatch)

    class _Trasig:
        levererar = False

        async def send(self, **k):
            raise RuntimeError("nätet")

    await scheduler.skicka_godkant(storage, TENANT, a, _Trasig(), now=WITHIN_WINDOW_UTC, direkt=True)
    assert scheduler._snajp_reserverade == 0
