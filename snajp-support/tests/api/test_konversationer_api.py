"""Leads › Konversationer genom HTTP-lagret, mot MemoryStorage (migration 149).

Fallet är Telecom Buddy hos kunden snajp (main 2026-11-22): två skickade
mejl, svar från prospektet, ett svarsutkast som påstår att en inbjudan är
skickad och som ligger kvar utan aktiv köpost, och ett möte som bokades från
Sebastians Gmail och bara syns i prospektets citat."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import DEFAULT_TENANT_ID, get_settings
from app.main import app

from ..leads.test_konversation import HENRIKS_SVAR, VART_MEJL

DEMO = {"X-API-Key": get_settings().snajp_demo_api_key}
T = DEFAULT_TENANT_ID

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _klient() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _buddy(storage) -> tuple[str, str, str]:
    prospekt = await storage.create_prospect(T, company_name="Telecom Buddy AB", contact_email="tomas@buddy.se")
    trad = await storage.ensure_outreach_thread(T, prospect_id=prospekt["id"])
    for dagar in (31, 10):
        koat = await storage.queue_outreach_message(
            T, thread_id=trad["id"], subject="En tanke", body=VART_MEJL, humanizer_variant="v",
            scheduled_at=datetime.now(timezone.utc) - timedelta(days=dagar),
        )
        await storage.mark_outreach_message_sent(
            T, koat["message"]["id"], (datetime.now(timezone.utc) - timedelta(days=dagar)).isoformat()
        )
        await storage.update_send_queue_status(T, koat["queue_item"]["id"], status="sent", gate_checks={})
    await storage.record_inbound_reply(T, thread_id=trad["id"], body=HENRIKS_SVAR)
    await storage.update_prospect(T, prospekt["id"], status="replied")
    utkast = await storage.queue_outreach_message(
        T, thread_id=trad["id"], subject="Re: demo",
        body="Hej Tomas,\n\nTack! Jag har skickat en inbjudan till måndag kl 10.",
        humanizer_variant="v", scheduled_at=datetime.now(timezone.utc), status="awaiting_review",
    )
    # Köposten är inställd men utkastet ligger kvar: det syntes ingenstans.
    await storage.update_send_queue_status(T, utkast["queue_item"]["id"], status="cancelled", gate_checks={})
    await storage.logga_handelse(T, prospect_id=prospekt["id"], thread_id=trad["id"], typ="svar", notis=True)
    return prospekt["id"], trad["id"], utkast["message"]["id"]


async def test_buddy_syns_som_trad_med_redigerbart_utkast():
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        pid, tid, mid = await _buddy(storage)
        async with _klient() as klient:
            lista = (await klient.get("/api/leads/konversationer", headers=DEMO)).json()
            rad = next(r for r in lista["konversationer"] if r["thread_id"] == tid)
            assert rad["steg"] == "svarat" and rad["att_gora"] and rad["olasta"] == 1
            assert rad["utkast"]["message_id"] == mid and rad["utkast"]["flaggat"]
            assert rad["senaste_svar"]["utdrag"].startswith("Toppen!")
            assert lista["sammanfattning"]["utkast_vantar"] >= 1

            trad = (await klient.get(f"/api/leads/konversationer/{tid}", headers=DEMO)).json()
            assert trad["utkast"]["handlingar"] == ["Jag har skickat en inbjudan till måndag kl 10"]
            assert [e["avsandare"] for e in trad["externa"]] == ["sebastian@snajp.se"]
            assert trad["forslag_mote"] is True
            assert [m["typ"] for m in trad["meddelanden"]].count("skickat") == 2
            # Webbplatsbedömningen finns inte i konversationen.
            assert "webbrevision" not in str(trad) and "webbniva" not in str(trad)

            sparat = await klient.put(
                f"/api/leads/konversationer/{tid}/utkast", headers=DEMO,
                json={"subject": "Re: demo", "brodtext": "Hej Tomas,\n\nPassar måndag kl 10? Då skickar jag en inbjudan."},
            )
            assert sparat.status_code == 200 and sparat.json()["handlingar"] == []

            lasta = (await klient.post(f"/api/leads/konversationer/{tid}/last", headers=DEMO)).json()
            assert lasta["lasta"] == 1


async def test_skicka_kraver_bekraftelse_och_skapar_kopost():
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        pid, tid, mid = await _buddy(storage)
        skicka = AsyncMock(return_value=("sent", None))
        with patch("app.leads.scheduler.skicka_godkant", new=skicka):
            async with _klient() as klient:
                nej = await klient.post(f"/api/leads/konversationer/{tid}/utkast/skicka", headers=DEMO, json={})
                assert nej.status_code == 409
                skicka.assert_not_called()
                ja = await klient.post(
                    f"/api/leads/konversationer/{tid}/utkast/skicka", headers=DEMO,
                    json={"bekraftat_handlingar": True},
                )
        assert ja.status_code == 200 and ja.json()["utfall"] == "sent"
        item_id = skicka.call_args.args[2]
        post = await storage.get_send_queue_item(T, item_id)
        assert post["thread_id"] == tid and post["status"] == "awaiting_review"
        typer = [h["typ"] for h in await storage.list_handelser(T, thread_id=tid)]
        assert "skickat" in typer


async def test_mote_bokat_rakns_som_mote_i_skickat():
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        pid, tid, mid = await _buddy(storage)
        async with _klient() as klient:
            svar = await klient.post(f"/api/leads/konversationer/{tid}/steg", headers=DEMO, json={"steg": "mote"})
            assert svar.status_code == 200 and svar.json()["kasserat"] == mid
            skickat = (await klient.get("/api/leads/skickat", headers=DEMO)).json()["skickat"]
            assert {r["status"] for r in skickat if r.get("prospect_id") == pid} == {"meeting"}
            trad = (await klient.get(f"/api/leads/konversationer/{tid}", headers=DEMO)).json()
            assert trad["trad"]["steg"] == "mote" and trad["forslag_mote"] is False
            # Det kasserade utkastet syns och går att återställa.
            kasserat = next(m for m in trad["meddelanden"] if m["id"] == mid)
            assert kasserat["typ"] == "kasserat"
            ater = await klient.post(f"/api/leads/konversationer/{tid}/utkast/{mid}/aterstall", headers=DEMO)
            assert ater.status_code == 200
            assert (await storage.get_pending_outreach_message(T, tid))["id"] == mid
            assert any(p["status"] == "awaiting_review" for p in await storage.list_pending_sends(T, tid))

            aterkom = await klient.post(f"/api/leads/konversationer/{tid}/steg", headers=DEMO, json={"steg": "aterkom"})
            assert aterkom.status_code == 422


async def test_notiserna_och_extern_mejl():
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        pid, tid, mid = await _buddy(storage)
        async with _klient() as klient:
            antal = (await klient.get("/api/leads/notiser/antal", headers=DEMO)).json()["olasta"]
            assert antal >= 1
            notiser = (await klient.get("/api/leads/notiser", headers=DEMO)).json()
            egen = next(n for n in notiser["notiser"] if n["thread_id"] == tid)
            assert egen["company_name"] == "Telecom Buddy AB" and egen["last"] is False
            alla = (await klient.post("/api/leads/notiser/last", headers=DEMO, json={})).json()
            assert alla["olasta"] == 0

            ny = await klient.post(
                f"/api/leads/konversationer/{tid}/extern", headers=DEMO,
                json={"riktning": "outbound", "text": "Ringde Tomas, mötet står.", "tid": "2026-11-19T09:00:00+01:00"},
            )
            assert ny.status_code == 201
            trad = (await klient.get(f"/api/leads/konversationer/{tid}", headers=DEMO)).json()
            assert [e["kalla"] for e in trad["externa"]] == ["citat", "manuell"]


async def test_kassera_och_okand_trad():
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        pid, tid, mid = await _buddy(storage)
        async with _klient() as klient:
            assert (await klient.post(f"/api/leads/konversationer/{tid}/utkast/kassera", headers=DEMO)).status_code == 200
            assert await storage.get_pending_outreach_message(T, tid) is None
            assert (await klient.post(f"/api/leads/konversationer/{tid}/utkast/kassera", headers=DEMO)).status_code == 409
            okand = "00000000-0000-4000-a000-0000000000ff"
            assert (await klient.get(f"/api/leads/konversationer/{okand}", headers=DEMO)).status_code == 404


async def test_tradden_och_leadet_visar_den_som_svarade():
    """Fel 4: Henrik svarade i stället för Tomas. Tråden bär hans adress som
    svarsadress, svaret hans namn, och leadets panel raden Svarade senast;
    kontakten står kvar."""
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        prospekt = await storage.create_prospect(T, company_name="Buddy Två AB", contact_email="tomas@buddytva.se")
        trad = await storage.ensure_outreach_thread(T, prospect_id=prospekt["id"])
        await storage.record_inbound_reply(
            T, thread_id=trad["id"], body=HENRIKS_SVAR, avsandare_epost="Henrik@buddytva.se", avsandare_namn="Henrik",
        )
        await storage.satt_svarsadress(T, trad["id"], epost="henrik@buddytva.se", namn="Henrik")
        async with _klient() as klient:
            svar = (await klient.get(f"/api/leads/konversationer/{trad['id']}", headers=DEMO)).json()
            assert svar["trad"]["contact_email"] == "tomas@buddytva.se"
            assert svar["trad"]["svarsadress"] == "henrik@buddytva.se" and svar["trad"]["svarsnamn"] == "Henrik"
            inkommet = next(m for m in svar["meddelanden"] if m["typ"] == "svar")
            assert inkommet["avsandare_epost"] == "henrik@buddytva.se" and inkommet["avsandare_namn"] == "Henrik"
            lead = (await klient.get(f"/api/leads/prospects/{prospekt['id']}", headers=DEMO)).json()
            assert lead["prospect"]["svarade_senast"] == {"namn": "Henrik", "epost": "henrik@buddytva.se"}
            assert lead["prospect"]["contact_email"] == "tomas@buddytva.se"


async def test_mote_bokat_for_hand_med_och_utan_tid_och_talet_med_delsiffran():
    """Planen 2026-12-04, del E steg 12 och 13: Möte bokat med en frivillig
    tid (svensk tid utan zon) blir bekräftat av en människa; utan tid får
    mötet läget utan_tid och räknas som delsiffran i Möten bokade. Tråden
    och listan visar mötet, och bannern om ett bokat möte försvinner."""
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        pid, tid, _ = await _buddy(storage)
        andra = await storage.create_prospect(T, company_name="Äldre AB", contact_email="info@aldre.se")
        trad2 = await storage.ensure_outreach_thread(T, prospect_id=andra["id"])
        await storage.record_inbound_reply(T, thread_id=trad2["id"], body="Ja, vi ses.")
        async with _klient() as klient:
            with patch("app.notifications.kundnotis.skicka_kundnotis", new=AsyncMock(return_value=1)):
                svar = await klient.post(
                    f"/api/leads/konversationer/{tid}/steg", headers=DEMO,
                    json={"steg": "mote", "mote_start": "2026-12-09T14:00"},
                )
                assert svar.status_code == 200, svar.text
                assert svar.json()["mote"]["lage"] == "bekraftad"
                assert svar.json()["mote"]["start"].startswith("2026-12-09T13:00") or "+01:00" in svar.json()["mote"]["start"]
                utan = await klient.post(f"/api/leads/konversationer/{trad2['id']}/steg", headers=DEMO, json={"steg": "mote"})
                assert utan.json()["mote"]["lage"] == "utan_tid"
            fel = await klient.post(
                f"/api/leads/konversationer/{tid}/steg", headers=DEMO, json={"steg": "svarat", "mote_start": "2026-12-09T14:00"}
            )
            assert fel.status_code == 422
            trad = (await klient.get(f"/api/leads/konversationer/{tid}", headers=DEMO)).json()
            assert trad["mote"]["lage"] == "bekraftad" and trad["mote"]["tid_forhandlas"] is False
            assert trad["forslag_mote"] is False
            lista = (await klient.get("/api/leads/konversationer", headers=DEMO)).json()
            assert lista["sammanfattning"]["moten"] >= 2
            assert lista["sammanfattning"]["moten_utan_tid"] >= 1
            rad = next(r for r in lista["konversationer"] if r["thread_id"] == tid)
            assert rad["mote"]["lage"] == "bekraftad"
            lead = (await klient.get(f"/api/leads/prospects/{pid}", headers=DEMO)).json()
            assert lead["prospect"]["mote"]["lage"] == "bekraftad"
            assert "deltagare_epost" not in lead["prospect"]["mote"]


async def test_en_vald_tid_ersatter_fragan_och_inget_skickas():
    """Genvägen Lägg till en tid: tiden blir utkastets enda fråga, i
    arbetsytans zon, och en passerad tid tas inte emot."""
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        pid, tid, mid = await _buddy(storage)
        await storage.update_outreach_message_text(
            T, mid, subject="Re: Hej", body="Hej Tomas,\n\nKul att höra! Hur ser det ut för dig på tisdag?"
        )
        async with _klient() as klient:
            vag = f"/api/leads/konversationer/{tid}"
            passerad = await klient.post(f"{vag}/utkast/tid", headers=DEMO, json={"start": "2020-01-07T10:00"})
            assert passerad.status_code == 422
            for start, klocka in (("2035-01-09T10:00", "10.00"), ("2035-01-10T14:30", "14.30")):
                svar = await klient.post(f"{vag}/utkast/tid", headers=DEMO, json={"start": start})
                assert svar.status_code == 200, svar.text
                text = svar.json()["brodtext"]
                assert text.startswith("Hej Tomas,\n\nKul att höra! Passar ") and klocka in text
                assert text.count("?") == 1 and "svensk tid" not in text and "på tisdag?" not in text
            efter = (await klient.get(vag, headers=DEMO)).json()
            assert efter["utkast"]["brodtext"] == text
            assert any(h["typ"] == "utkast_redigerat" and h["detalj"].get("tid") for h in efter["handelser"])
            assert not (await storage.get_pending_outreach_message(T, tid)).get("sent_at")
            okand = await klient.post(
                "/api/leads/konversationer/00000000-0000-4000-8000-00000000dead/utkast/tid",
                headers=DEMO, json={"start": "2035-01-09T10:00"},
            )
            assert okand.status_code == 404


async def test_valj_byter_text_och_motesdata_och_bara_i_egen_trad():
    """Iris andra förslag väljs i vyn: texten och mötesdatan byts, inget
    skickas, och loggen bär inte förslagen en gång till."""
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        pid, tid, mid = await _buddy(storage)
        oppet = "Hej Tomas,\n\nVad roligt! Vad passar dig bäst nästa vecka?"
        dag = "Hej Tomas,\n\nKul att höra! Hur ser det ut för dig på tisdag?"
        await storage.logga_handelse(
            T, prospect_id=pid, thread_id=tid, typ="utkast", kalla="kod",
            detalj={"message_id": mid, "mejltyp": "pris", "behover_manniska": True, "skal": "Frågar om pris",
                    "anmarkningar": [], "forslag": [
                        {"vinkel": "oppen", "text": oppet, "mote_data": None},
                        {"vinkel": "dag", "text": dag, "mote_data": {"dagar": ["2026-12-15"], "skrivet": "2026-12-11"}},
                    ]},
        )
        async with _klient() as klient:
            vag = f"/api/leads/konversationer/{tid}"
            fore = (await klient.get(vag, headers=DEMO)).json()
            assert [f["vinkel"] for f in fore["utkast"]["forslag"]] == ["oppen", "dag"]
            assert fore["utkast"]["behover_manniska"] is True and fore["utkast"]["skal"] == "Frågar om pris"
            assert all("forslag" not in h["detalj"] for h in fore["handelser"])

            assert (await klient.post(f"{vag}/utkast/valj", headers=DEMO, json={"vinkel": "finns_inte"})).status_code == 404
            valt = await klient.post(f"{vag}/utkast/valj", headers=DEMO, json={"vinkel": "dag"})
            assert valt.status_code == 200, valt.text
            efter = (await klient.get(vag, headers=DEMO)).json()
            assert efter["utkast"]["brodtext"].startswith(dag)
            assert [f["valt"] for f in efter["utkast"]["forslag"]] == [False, True]
            utkast = await storage.get_pending_outreach_message(T, tid)
            assert utkast["mote_data"]["dagar"] == ["2026-12-15"] and not utkast.get("sent_at")

            okand = await klient.post(
                "/api/leads/konversationer/00000000-0000-4000-8000-00000000dead/utkast/valj",
                headers=DEMO, json={"vinkel": "dag"},
            )
            assert okand.status_code == 404
