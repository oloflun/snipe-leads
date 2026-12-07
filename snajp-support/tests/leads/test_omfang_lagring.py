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


async def mer_per_lead(storage, tid: str, ids: dict, dag: str = "2026-12-20") -> None:
    """Det som hänger på ett lead utöver tråd och kö (granskningen M2):
    uppgift, samtal, anteckning och möte på varje lead i `_bygg`. Id:n läggs i
    `ids[n]`, så att svepet räknar dem som spår."""
    for n in ("a_kim", "a_annan", "b", "utan"):
        pid = ids[n]["prospekt"]
        ids[n]["uppgift"] = (await storage.add_lead_task(tid, prospect_id=pid, titel=f"Uppgift {pid}", forfaller=dag))["id"]
        await storage.add_lead_samtal(tid, prospect_id=pid, utfall="aterkom", aterkom_datum=dag, anteckning=f"Samtal {pid}")
        await storage.add_lead_note(tid, prospect_id=pid, text=f"Anteckning {pid}")
        ids[n]["mote"] = (await storage.skapa_mote(tid, prospect_id=pid, thread_id=ids[n]["trad"], lage="forhandlas"))["id"]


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


async def leadtabellscenario(storage, tid: str) -> None:
    """Granskningen M2: varje tabell som bär ett lead filtreras, inte bara de
    fem första. Uppgift, samtal, anteckning, möte, statuslogg, händelse och
    agentkörning på A och B; säljaren med insyn i A ser bara A:s."""
    ids = await _bygg(storage, tid)
    omfang.satt(None)
    uppgifter, moten = {}, {}
    for n in ("a_kim", "b"):
        pid, trad = ids[n]["prospekt"], ids[n]["trad"]
        uppgifter[n] = (await storage.add_lead_task(tid, prospect_id=pid, titel=f"Uppgift {n}", forfaller="2026-12-20"))["id"]
        await storage.add_lead_samtal(tid, prospect_id=pid, utfall="aterkom", aterkom_datum="2026-12-21", anteckning=f"Samtal {n}")
        await storage.add_lead_note(tid, prospect_id=pid, text=f"Anteckning {n}")
        moten[n] = (await storage.skapa_mote(tid, prospect_id=pid, thread_id=trad, lage="forhandlas"))["id"]
        await storage.update_prospect(tid, pid, status="contacted", status_kalla="manuell")
        await storage.log_agent_run(
            tid, agent_type="leads", pack_version="t", skills_used=[], input_text=f"in {n}", output_text=f"ut {n}",
            step_log=[], tokens_in=1, tokens_out=1, latency_ms=1, prospect_id=pid,
        )
    await storage.log_agent_run(
        tid, agent_type="support", pack_version="t", skills_used=[], input_text="utan lead", output_text="ut",
        step_log=[], tokens_in=1, tokens_out=1, latency_ms=1,
    )
    lista = await storage.create_lead_list(tid, titel="Ringlistan", icp={}, antal=3)
    listrader = {}
    for n in ("a_kim", "b", None):
        rad = await storage.add_lead_list_item(tid, list_id=lista["id"], company_name=f"Listbolag {n}")
        if n:
            await storage.uppdatera_listrad(tid, rad["id"], {"prospect_id": ids[n]["prospekt"]})
        listrader[n] = rad["id"]
    alla_olasta = await storage.antal_olasta_notiser(tid)
    try:
        omfang.satt(_som("saljare", {"produkter": [ids["produkt_a"]]}))
        pa, pb = ids["a_kim"]["prospekt"], ids["b"]["prospekt"]
        lasningar = {
            "list_lead_tasks": await storage.list_lead_tasks(tid),
            "list_lead_tasks:b": await storage.list_lead_tasks(tid, prospect_id=pb),
            "list_lead_samtal": await storage.list_lead_samtal(tid),
            "list_lead_notes:b": await storage.list_lead_notes(tid, pb),
            "list_moten": await storage.list_moten(tid),
            "list_moten:trad_b": await storage.list_moten(tid, thread_ids=[ids["b"]["trad"]]),
            "get_mote:b": await storage.get_mote(tid, moten["b"]),
            "list_status_logg": await storage.list_status_logg(tid),
            "list_handelser:b": await storage.list_handelser(tid, thread_id=ids["b"]["trad"]),
            "list_agent_runs": await storage.list_agent_runs(tid),
            "list_agent_runs:sammandrag": await storage.list_agent_runs(tid, sammandrag=True),
            "listkopplade_prospekt": sorted(await storage.listkopplade_prospekt(tid)),
            "list_lead_list_items": await storage.list_lead_list_items(tid, lista["id"]),
            "aktivt_mote:b": await storage.aktivt_mote(tid, ids["b"]["trad"]),
            "lankhandelser:b": await storage.lankhandelser(tid, thread_id=ids["b"]["trad"], slag="demo"),
        }
        text = json.dumps(lasningar, default=str)
        for spar in (str(pb), uppgifter["b"], moten["b"], "Samtal b", "Anteckning b", "Uppgift b", "in b", B_NAMN[0]):
            assert spar not in text, spar
        assert [u["id"] for u in lasningar["list_lead_tasks"]] == [uppgifter["a_kim"]]
        assert [m["id"] for m in lasningar["list_moten"]] == [moten["a_kim"]]
        assert {str(s["prospect_id"]) for s in lasningar["list_lead_samtal"]} == {str(pa)}
        assert {str(s["prospect_id"]) for s in lasningar["list_status_logg"]} == {str(pa)}
        assert (await storage.get_mote(tid, moten["a_kim"]))["id"] == moten["a_kim"]
        # Körningar utan lead (supportens) bär ingen insyn och syns som förut.
        assert {r.get("agent_type") for r in lasningar["list_agent_runs"]} == {"leads", "support"}
        assert len(lasningar["list_agent_runs:sammandrag"]) == 2
        # Listans rader: leadets rad följer insynen, raden utan lead är listans egen.
        assert lasningar["listkopplade_prospekt"] == [str(pa)]
        assert {r["id"] for r in lasningar["list_lead_list_items"]} == {listrader["a_kim"], listrader[None]}
        assert (await storage.aktivt_mote(tid, ids["a_kim"]["trad"]))["id"] == moten["a_kim"]
        # Notisräkningen följer insynen (granskningen S6).
        assert await storage.antal_olasta_notiser(tid) < alla_olasta
        # En uppgift utanför insynen går inte att bocka av och ser ut att inte finnas.
        assert await storage.update_lead_task(tid, uppgifter["b"], klar=True) is None
        assert await storage.update_lead_task(tid, uppgifter["b"]) is None
        assert (await storage.update_lead_task(tid, uppgifter["a_kim"], klar=True))["klar"] is True
        # Massåtgärder med id i kroppen (granskningen M3): villkoret sitter i
        # själva uppdateringen, och ett id utanför insynen ser ut att inte finnas.
        assert await storage.arkivera_prospekt(tid, [str(pa), str(pb)], arkivera=True) == [str(pa)]
        assert await storage.markera_notiser_lasta(tid) == 2
        omfang.satt(None)
        b_uppgift = next(u for u in await storage.list_lead_tasks(tid) if u["id"] == uppgifter["b"])
        assert b_uppgift["klar"] is False
        assert not (await storage.get_prospect(tid, pb)).get("arkiverad_at")
        assert (await storage.get_prospect(tid, pa)).get("arkiverad_at")
        assert await storage.antal_olasta_notiser(tid) == alla_olasta - 2
    finally:
        omfang.satt(None)


@pytest.mark.anyio
async def test_minneslagret_filtrerar_varje_tabell_som_bar_ett_lead():
    storage = MemoryStorage()
    await leadtabellscenario(storage, str(uuid.uuid4()))


@pytest.mark.anyio
async def test_kampanjens_poster_foljer_insynen():
    """Fråga 3 är struken: Kampanjernas poster visar inga bolag ur B."""
    storage = MemoryStorage()
    tid = str(uuid.uuid4())
    ids = await _bygg(storage, tid)
    kampanj = str(uuid.uuid4())
    for n in ("a_kim", "b"):
        await storage.queue_outreach_message(
            tid, thread_id=ids[n]["trad"], body="Kampanj", subject="Kampanj", humanizer_variant="a",
            scheduled_at=datetime.now(timezone.utc), status="awaiting_review", kampanj_id=kampanj,
        )
    try:
        omfang.satt(_som("saljare", {"produkter": [ids["produkt_a"]]}))
        poster = await storage.kampanjens_poster(tid, kampanj)
        assert [str(p["prospect_id"]) for p in poster] == [str(ids["a_kim"]["prospekt"])]
        assert B_NAMN[0] not in json.dumps(poster, default=str)
    finally:
        omfang.satt(None)
    assert len(await storage.kampanjens_poster(tid, kampanj)) == 2
