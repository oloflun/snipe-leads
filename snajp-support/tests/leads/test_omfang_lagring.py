"""Lagringen filtrerar på omfånget (planen P11 steg 3, app/omfang.py,
storage/memory.py:_omfangsfilter, storage/postgres.py:_omfang_prospekt).

`omfangsscenario` är följden båda lagringarna ska klara; tests/db/test_omfang_db.py
kör samma följd mot Postgres genom radnivåskyddet. Den bygger två produkter, A
och B, med leads, trådar, meddelanden, köposter, notiser och körningar i båda,
och prövar varje läsning som filtrerar som en säljare med insyn i A: ingen rad,
inget id och inget bolagsnamn ur B kommer tillbaka. Sedan samma sak med bara
tilldelade, och till sist att ägaren och ett jobb ser allt.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app import omfang
from app.storage.memory import MemoryStorage

KIM = str(uuid.uuid4())
ANNAN = str(uuid.uuid4())
B_NAMN = ("Bolaget Beta AB", "Bolaget Utan Produkt AB")


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _som(roll: str, insyn: dict | None = None, anvandare: str = KIM) -> omfang.Omfang | None:
    h = {"x-snajp-user": anvandare, "x-snajp-roll": roll}
    if insyn is not None:
        h["x-snajp-insyn"] = json.dumps(insyn)
    return omfang.ur_rubriker(h)


async def _bygg(storage, tid: str) -> dict:
    pa = await storage.skapa_produkt(tid, namn="Produkt A")
    pb = await storage.skapa_produkt(tid, namn="Produkt B")
    nu = datetime.now(timezone.utc)
    ids: dict = {"produkt_a": pa["id"], "produkt_b": pb["id"]}
    for nyckel, namn, produkt, ansvarig in (
        ("a_kim", "Bolaget Alfa AB", pa["id"], KIM),
        ("a_annan", "Bolaget Alfa Två AB", pa["id"], ANNAN),
        ("b", B_NAMN[0], pb["id"], KIM),
        ("utan", B_NAMN[1], None, KIM),
    ):
        p = await storage.create_prospect(
            tid, company_name=namn, contact_email=f"info@{nyckel.replace('_', '')}.test", ansvarig_anvandare=ansvarig,
        )
        if produkt:
            await storage.satt_prospekt_produkt(tid, p["id"], produkt)
        t = await storage.ensure_outreach_thread(tid, prospect_id=p["id"])
        q = await storage.queue_outreach_message(
            tid, thread_id=t["id"], body=f"Hej {namn}", subject=f"Till {namn}", humanizer_variant="a",
            scheduled_at=nu + timedelta(days=1), status="awaiting_review",
        )
        skickat = await storage.queue_outreach_message(
            tid, thread_id=t["id"], body=f"Första mejlet till {namn}", subject=f"Första till {namn}",
            humanizer_variant="a", scheduled_at=nu - timedelta(days=2),
        )
        await storage.mark_outreach_message_sent(tid, skickat["message"]["id"], nu - timedelta(days=2))
        token = await storage.demolanktoken(tid, thread_id=t["id"], mal_url="https://exempelbolaget.test/demo")
        await storage.registrera_demolank(token, typ="klick")
        await storage.record_inbound_reply(tid, thread_id=t["id"], body=f"Svar från {namn}")
        await storage.logga_handelse(
            tid, prospect_id=p["id"], thread_id=t["id"], typ="svar", detalj={"bolag": namn}, notis=True
        )
        await storage.satt_trad_steg(tid, t["id"], steg="aterkom", aterkom_datum=(nu + timedelta(days=3)).date())
        jobb = str(uuid.uuid4())
        await storage.set_leads_job_status(
            tid, job_id=jobb, status="processing", scope="batch",
            korning={"produkt_id": produkt, "startad_av": ansvarig, "mal": 1, "tratt": [{"namn": namn}]},
        )
        for scope in ("research", "utkast"):
            await storage.set_leads_job_status(
                tid, job_id=str(uuid.uuid4()), status="queued", scope=scope, prospect_id=p["id"]
            )
        ids[nyckel] = {"prospekt": p["id"], "trad": t["id"], "ko": q["queue_item"]["id"], "jobb": jobb}
    return ids


def _inga_b(svar, ids: dict, *nycklar: str) -> None:
    text = json.dumps(svar, default=str)
    for n in nycklar:
        for varde in ids[n].values():
            assert str(varde) not in text, (n, varde)
    for namn in B_NAMN:
        if "b" in nycklar or "utan" in nycklar:
            assert namn not in text, namn


async def _las_allt(storage, tid: str, ids: dict) -> dict:
    """Varje läsning som filtrerar, med A:s och B:s id."""
    ut: dict = {
        "list_prospects": await storage.list_prospects(tid),
        "get_prospects": await storage.get_prospects(tid, [ids[n]["prospekt"] for n in ("a_kim", "a_annan", "b", "utan")]),
        "list_outreach_threads": await storage.list_outreach_threads(tid),
        "konversationstradar": await storage.konversationstradar(tid),
        "list_replies": await storage.list_replies(tid),
        "list_review_queue": await storage.list_review_queue(tid),
        "list_notiser": await storage.list_notiser(tid),
        "aterkom_datum": await storage.aterkom_datum(tid),
        "utkast_lagen": await storage.utkast_lagen(tid, med_text=True),
        "utkastjobb_lage": await storage.utkastjobb_lage(tid),
        "list_prospekt_i_research": sorted(await storage.list_prospekt_i_research(tid)),
        "list_leads_korningar": await storage.list_leads_korningar(tid, limit=50, arbetsminne=True),
        "list_skickade": await storage.list_skickade(tid),
        "demobesok": await storage.demobesok(tid),
        "demolank_konton": sorted(await storage.demolank_konton(tid)),
        "list_konversationer": await storage.list_konversationer(tid, [ids[n]["trad"] for n in ids if n.startswith(("a", "b", "u"))]),
        "utskick_for_prospekt": await storage.utskick_for_prospekt(tid, [ids[n]["prospekt"] for n in ("b", "utan")]),
    }
    for n in ("a_kim", "a_annan", "b", "utan"):
        rad = ids[n]
        ut[f"get_prospect:{n}"] = await storage.get_prospect(tid, rad["prospekt"])
        ut[f"get_outreach_thread:{n}"] = await storage.get_outreach_thread(tid, rad["trad"])
        ut[f"find_outreach_thread:{n}"] = await storage.find_outreach_thread(tid, prospect_id=rad["prospekt"])
        ut[f"list_outreach_messages:{n}"] = await storage.list_outreach_messages(tid, rad["trad"])
        ut[f"get_pending_outreach_message:{n}"] = await storage.get_pending_outreach_message(tid, rad["trad"])
        ut[f"list_pending_sends:{n}"] = await storage.list_pending_sends(tid, rad["trad"])
        ut[f"senaste_ko_for_trad:{n}"] = await storage.senaste_ko_for_trad(tid, rad["trad"])
        ut[f"get_send_queue_item:{n}"] = await storage.get_send_queue_item(tid, rad["ko"])
        ut[f"get_leads_korning:{n}"] = await storage.get_leads_korning(tid, rad["jobb"])
        ut[f"get_leads_job_status:{n}"] = await storage.get_leads_job_status(tid, rad["jobb"])
    return ut


async def omfangsscenario(storage, tid: str) -> None:
    ids = await _bygg(storage, tid)
    try:
        # Utan omfång (ägaren, schemaläggaren): allt syns, som förut.
        omfang.satt(None)
        allt = await _las_allt(storage, tid, ids)
        assert {p["company_name"] for p in allt["list_prospects"]} >= set(B_NAMN)
        assert allt["get_prospect:b"] and allt["get_leads_korning:b"] and allt["get_send_queue_item:b"]
        assert allt["utskick_for_prospekt"]["svar"] == 2

        # Ägaren ser allt vad insynen än säger.
        omfang.satt(_som("agare", {"produkter": [ids["produkt_a"]], "tilldelade": True}))
        assert len(await storage.list_prospects(tid)) == len(allt["list_prospects"])

        # Säljare med insyn i A: inget ur B och inget lead utan produkt.
        omfang.satt(_som("saljare", {"produkter": [ids["produkt_a"]]}))
        a = await _las_allt(storage, tid, ids)
        _inga_b(a, ids, "b", "utan")
        assert {p["company_name"] for p in a["list_prospects"]} == {"Bolaget Alfa AB", "Bolaget Alfa Två AB"}
        assert a["get_prospect:a_annan"]["id"] == ids["a_annan"]["prospekt"]
        assert a["get_outreach_thread:a_kim"]["id"] == ids["a_kim"]["trad"]
        assert len(a["list_review_queue"]) == 2 and len(a["list_replies"]) == 2
        assert [k["job_id"] for k in a["list_leads_korningar"]].count(ids["a_annan"]["jobb"]) == 1
        assert a["utskick_for_prospekt"]["svar"] == 0
        for n in ("b", "utan"):
            for las in ("get_prospect", "get_outreach_thread", "find_outreach_thread", "get_pending_outreach_message",
                        "senaste_ko_for_trad", "get_send_queue_item", "get_leads_korning", "get_leads_job_status"):
                assert a[f"{las}:{n}"] is None, (las, n)
            assert a[f"list_outreach_messages:{n}"] == [] and a[f"list_pending_sends:{n}"] == []

        # Bara tilldelade: bara Kims egna leads och körningar i A.
        omfang.satt(_som("saljare", {"produkter": [ids["produkt_a"]], "tilldelade": True}))
        t = await _las_allt(storage, tid, ids)
        _inga_b(t, ids, "b", "utan", "a_annan")
        assert [p["company_name"] for p in t["list_prospects"]] == ["Bolaget Alfa AB"]
        assert [k["job_id"] for k in t["list_leads_korningar"]] == [ids["a_kim"]["jobb"]]

        # Alla produkter men bara tilldelade: Kims leads i alla produkter.
        omfang.satt(_som("saljare", {"produkter": None, "tilldelade": True}))
        egna = {p["company_name"] for p in await storage.list_prospects(tid)}
        assert egna == {"Bolaget Alfa AB", B_NAMN[0], B_NAMN[1]}

        # En användare utan roll (en glömd webbväg) ser ingenting.
        omfang.satt(omfang.ur_rubriker({"x-snajp-user": KIM}))
        tomt = await _las_allt(storage, tid, ids)
        assert tomt["list_prospects"] == [] and tomt["list_leads_korningar"] == [] and tomt["list_review_queue"] == []

        # Ett jobb som en säljare startar ser allt (dubblettskyddet) men behåller skaparen.
        omfang.satt(_som("saljare", {"produkter": [ids["produkt_a"]]}))

        async def jobb():
            return await storage.get_prospect(tid, ids["b"]["prospekt"]), omfang.skapare()

        import asyncio

        sett, skapare = await asyncio.create_task(omfang.bakgrund(jobb()))
        assert sett["id"] == ids["b"]["prospekt"] and skapare == KIM

        # Ett bolag som redan finns utanför omfånget: anroparen får veta att det
        # finns, inte vilket prospekt det är.
        dubblett = await storage.create_prospect(tid, company_name=B_NAMN[0])
        assert dubblett == {"id": None, "company_name": B_NAMN[0], "fanns_redan": True, "utanfor_omfang": True}
        synlig = await storage.create_prospect(tid, company_name="Bolaget Alfa AB")
        assert synlig["fanns_redan"] and synlig["id"] == ids["a_kim"]["prospekt"]

        # Ett nytt prospekt får den som lade till det som ansvarig.
        omfang.satt(_som("admin", anvandare=ANNAN))
        nytt = await storage.create_prospect(tid, company_name="Bolaget Gamma AB")
        assert str((await storage.get_prospect(tid, nytt["id"]))["ansvarig_anvandare"]) == ANNAN
        omfang.satt(None)
        utan_skapare = await storage.create_prospect(tid, company_name="Bolaget Delta AB")
        assert (await storage.get_prospect(tid, utan_skapare["id"])).get("ansvarig_anvandare") is None
    finally:
        omfang.satt(None)


@pytest.mark.anyio
async def test_minneslagret_filtrerar_varje_lasning():
    storage = MemoryStorage()
    await omfangsscenario(storage, str(uuid.uuid4()))
