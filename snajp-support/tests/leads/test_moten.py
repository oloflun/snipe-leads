"""Mötet som post, läst ur konversationen (planen 2026-12-04, del E steg 5–10).

Modellen läser, koden avgör: klassningen (run_step) är ersatt som i
test_svar.py, allt annat är riktiga kodvägar mot MemoryStorage: kodens
prövning av en utläst tid, regeln för bekräftat i leads/moten.py, utkastets
kodstycke och mötesdata, och schemaläggarens utskick med kalenderfilen.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

import pytest

from app.leads import moten
from app.leads.scheduler import godkannande, process_due_item
from app.leads.svar import hantera_prospektsvar
from app.storage.memory import MemoryStorage
from tests.leads.test_svar import TENANT, _stegsvar
from tests.leads.test_svar import _tradd_med_skickat as _svarstrad

STHLM = ZoneInfo("Europe/Stockholm")
#: Måndag 7 december 2026 kl 10.15 svensk tid.
MOTTAGET = datetime(2026, 12, 7, 10, 15, tzinfo=STHLM)
#: När utskicket går, samma dag kl 11.30: efter sändvägens 60 minuters
#: minsta väntan sedan prospektets svar (`timing_gate.MIN_REPLY_DELAY`).
UTSKICK = MOTTAGET + timedelta(minutes=75)


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _klass(mote: dict | None = None, klass: str = "positivt") -> dict:
    return {
        "sa:call-summary": {"klass": klass, "motivering": "Vill ses.", **({"mote": mote} if mote is not None else {})},
        "sa:call-prep": {"prep_notes": "Ring och boka.", "suggested_questions": [], "risks": []},
        "snajp:humanizer-svenska": {"forslag": [{"text": "Tack, vad roligt att höra."}]},
    }


#: Värdens kopplade kalender: bara då vet Iris vilka tider som är lediga och
#: skriver ut dem. Utan kalender föreslås en dag (2026-12-13).
VARDENS = ("00000000-0000-4000-8000-0000000000f1", {"id": "k1", "leverantor": "pahittad", "lage": "aktiv"})


async def _svar_med_kalender(storage, thread_id, body, steg, **kw):
    with patch("app.kalender.utskick.vardens_koppling", new=AsyncMock(return_value=VARDENS)), patch(
        "app.kalender.utskick.vardens_upptagna", new=AsyncMock(return_value=[])
    ):
        return await _svar(storage, thread_id, body, steg, **kw)


async def _svar(storage, thread_id, body, steg, *, mottaget=MOTTAGET):
    korare, _ = _stegsvar(steg)
    with patch("app.leads.svar.run_step", new=korare), patch(
        "app.leads.svar.skicka_prioriterat", new=AsyncMock(return_value=True)
    ), patch("app.leads.moten.konversation.logga", wraps=moten.konversation.logga), patch(
        "app.notifications.kundnotis.skicka_kundnotis", new=AsyncMock(return_value=1)
    ) as notis:
        resultat = await hantera_prospektsvar(
            storage, TENANT, thread_id=thread_id, body=body, tenant_name="Snajp",
            context_pack="## Kontextpaket\nSnajp säljer AI-support till e-handlare.", mottaget=mottaget,
        )
    bakdatera_svaret(storage, thread_id, mottaget)
    return resultat, notis


def bakdatera_svaret(storage: MemoryStorage, thread_id: str, mottaget: datetime) -> None:
    """Svaret kom in `mottaget`, inte när testet kördes.

    Minneslagret stämplar ett inkommet svar med väggklockan (`app.klocka`),
    men testerna skickar på ett fast datum (`UTSKICK`). Så länge väggklockan
    stod före 7 december 2026 låg svaret långt före utskicket. Från den
    morgonen låg det efter, sändvägens 60-minutersspärr
    (`timing_gate.check_thread_reply_gate`) köade om varje svar, och fyra
    testfiler blev röda utan att koden ändrats. Här får svaret den tid testet
    säger att det kom."""
    tid = mottaget.astimezone(timezone.utc).isoformat()
    inkomna = [
        m for m in storage.outreach_messages.get(TENANT, [])
        if m["thread_id"] == thread_id and m["direction"] == "inbound"
    ]
    if inkomna:
        inkomna[-1]["sent_at"] = tid
        storage.outreach_threads[TENANT][thread_id]["last_inbound_at"] = tid


def _seed_tenant(storage: MemoryStorage) -> None:
    storage.tenants[TENANT] = {
        "id": TENANT, "name": "Snajp", "company_name": "Snajp AB", "orgnr": "556000-0000",
        "postal_address": "Testgatan 1, 111 22 Stockholm", "created_at": MOTTAGET - timedelta(days=365),
    }


class _Provider:
    levererar = False

    def __init__(self):
        self.sent: list[dict] = []

    async def send(self, *, to, subject, body, headers=None, bilagor=None):
        self.sent.append({"to": to, "subject": subject, "body": body, "bilagor": bilagor or []})


async def _skicka_utkastet(storage, thread_id, provider, *, nu=UTSKICK):
    """En människa har godkänt utkastet; schemaläggaren skickar det."""
    post = next(
        p for p in storage.send_queue[TENANT] if p["thread_id"] == thread_id and p["status"] == "awaiting_review"
    )
    post["gate_checks"] = {
        "approved_by": "human", "via": "granskningskön", "godkand_i": "main",
        "godkand_at": (nu - timedelta(minutes=1)).isoformat(),
    }
    post["status"] = "queued"
    # Avsändarens identitet i foten (send_guard regel 1 och 2) mäts i
    # test_send_guard.py; här mäts mötet, så foten läggs till som i
    # test_scheduler.py.
    utkast = await storage.get_pending_outreach_message(TENANT, thread_id)
    for m in storage.outreach_messages[TENANT]:
        if m["id"] == utkast["id"]:
            m["body"] = m["body"] + "\n\n" + _FOT
    with patch("app.notifications.kundnotis.skicka_kundnotis", new=AsyncMock(return_value=1)) as notis:
        utfall = await process_due_item(
            storage, TENANT, {"id": post["id"], "thread_id": thread_id}, provider, now=nu,
            godkant=godkannande(post),
        )
    return utfall, notis


_FOT = """Snajp AB · Org.nr 556000-0000 · Testgatan 1, 111 22 Stockholm
Hur vi behandlar personuppgifter: https://snajp.example/integritetspolicy
Avregistrera dig: https://snajp.example/avregistrera?t=abc"""


async def _tradd_med_skickat(storage) -> str:
    """Som test_svar.py, men med bolagets funktionsadress: send_guard regel 4
    (art. 14-foten för en personlig adress) mäts i test_send_guard.py."""
    thread_id = await _svarstrad(storage)
    prospekt = (await storage.list_prospects(TENANT))[0]
    await storage.update_prospect(TENANT, prospekt["id"], contact_email="info@nordiskaverktyg.se")
    return thread_id


def _handelser(storage, thread_id) -> list[str]:
    return [h["typ"] for h in storage.lead_handelser if h["thread_id"] == thread_id]


# -- Steg 9: grenen positivt -------------------------------------------------------


@pytest.mark.anyio
async def test_fonster_ger_svarat_tid_forhandlas_och_utkast_med_tid_i_fonstret():
    """Klart när-kriteriet i planen: "Imorgon förmiddag funkar mellan 09:30 -
    12:00" ger steget Svarat, Tid förhandlas och ett utkast med en tid i
    fönstret."""
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    body = "Hej! Imorgon förmiddag funkar mellan 09:30 - 12:00."
    resultat, _ = await _svar(storage, thread_id, body, _klass({
        "tider": [{"uttryck": "Imorgon förmiddag funkar mellan 09:30 - 12:00", "start": "2026-12-08T09:30",
                   "slut": "2026-12-08T12:00", "slag": "fonster"}],
    }))

    prospekt = (await storage.list_prospects(TENANT))[0]
    assert prospekt["status"] == "replied", "Ett positivt svar utan bekräftad tid är inte Möte bokat."
    mote = await storage.aktivt_mote(TENANT, thread_id)
    assert mote["lage"] == "forhandlas"
    assert mote["deltagare_epost"] == "info@nordiskaverktyg.se", "Deltagaren är trådens mottagare (del A)."
    assert resultat["mote"]["godkand"] is True and resultat["mote"]["slag"] == "fonster"
    assert "mote_forslag" in _handelser(storage, thread_id)
    assert "mote" not in _handelser(storage, thread_id), "Händelsen mote betyder en bekräftad tid."

    assert resultat["queued"] is True
    utkast = await storage.get_pending_outreach_message(TENANT, thread_id)
    assert "tisdag 8 december kl. 09.30." in utkast["body"]
    assert "svensk tid" not in utkast["body"]
    assert utkast["mote_data"]["bekrafta"]["start"] == datetime(2026, 12, 8, 9, 30, tzinfo=STHLM).isoformat()
    # Utkastet granskas alltid.
    assert any(q["status"] == "awaiting_review" for q in storage.send_queue[TENANT] if q["thread_id"] == thread_id)


@pytest.mark.anyio
async def test_bekraftelsen_gor_motet_bekraftat_forst_nar_den_gatt_ut_och_bar_kalenderfilen():
    storage = MemoryStorage()
    _seed_tenant(storage)
    thread_id = await _tradd_med_skickat(storage)
    body = "Hej! Imorgon förmiddag funkar mellan 09:30 - 12:00."
    await _svar(storage, thread_id, body, _klass({
        "tider": [{"uttryck": "Imorgon förmiddag funkar mellan 09:30 - 12:00", "start": "2026-12-08T09:30",
                   "slut": "2026-12-08T12:00", "slag": "fonster"}],
    }))
    # Ett utkast som inte skickats räknas inte.
    assert (await storage.aktivt_mote(TENANT, thread_id))["lage"] == "forhandlas"

    provider = _Provider()
    utfall, notis = await _skicka_utkastet(storage, thread_id, provider)

    assert utfall == "sent", [q["gate_checks"] for q in storage.send_queue[TENANT]]
    [ics] = provider.sent[0]["bilagor"]
    text = ics.innehall.decode("utf-8")
    assert ics.mimetyp == "text/calendar" and ics.metod == "REQUEST"
    assert "DTSTART;TZID=Europe/Stockholm:20261208T093000" in text
    assert "DTEND;TZID=Europe/Stockholm:20261208T100000" in text
    assert "BEGIN:VTIMEZONE" in text and "mailto:info@nordiskaverktyg.se" in text
    assert "\r\n" in text

    mote = await storage.aktivt_mote(TENANT, thread_id)
    assert mote["lage"] == "bekraftad" and mote["bekraftat_genom"] == "fonster"
    assert moten._som_tid(mote["start_at"]) == datetime(2026, 12, 8, 9, 30, tzinfo=STHLM)
    prospekt = (await storage.list_prospects(TENANT))[0]
    assert prospekt["status"] == "meeting"
    assert (await storage.get_outreach_thread(TENANT, thread_id))["steg"] == "mote"
    assert "mote" in _handelser(storage, thread_id)
    notis.assert_awaited()
    assert notis.await_args.kwargs["handelse"] == "meeting"


@pytest.mark.anyio
async def test_med_kalender_foreslar_iris_tva_lediga_tider_i_lopande_text_och_ett_ja_bekraftar():
    storage = MemoryStorage()
    _seed_tenant(storage)
    thread_id = await _tradd_med_skickat(storage)
    resultat, _ = await _svar_med_kalender(storage, thread_id, "Ja, det låter intressant.", _klass({"tider": []}))
    utkast = await storage.get_pending_outreach_message(TENANT, thread_id)
    forslag = utkast["mote_data"]["forslag"]
    assert len(forslag) == 2
    assert "\nPassar tisdag 8 december kl. " in utkast["body"] and " eller " in utkast["body"]
    assert "\n- " not in utkast["body"], "Tiderna står i en mening, aldrig i en lista."
    mote = await storage.aktivt_mote(TENANT, thread_id)
    # Våra förslag sparas när de skickas, inte när de skrivs.
    assert await storage.list_motestider(TENANT, mote["id"]) == []

    provider = _Provider()
    assert (await _skicka_utkastet(storage, thread_id, provider))[0] == "sent"
    assert provider.sent[0]["bilagor"] == [], "Ett förslag bär ingen kalenderfil."
    vara = await storage.list_motestider(TENANT, mote["id"])
    assert [t["riktning"] for t in vara] == ["vi"] * len(forslag)

    # Prospektet tackar ja till det andra förslaget: regel a.
    andra = moten._som_tid(forslag[1]["start"]).astimezone(STHLM)
    dag = moten._VECKODAG["sv"][andra.weekday()].capitalize()
    resultat, _ = await _svar(
        storage, thread_id, f"{dag} passar bra!",
        _klass({"tider": [], "accepterar_forslag": 1}), mottaget=UTSKICK + timedelta(hours=1),
    )
    mote = await storage.aktivt_mote(TENANT, thread_id)
    assert mote["lage"] == "bekraftad" and mote["bekraftat_genom"] == "exakt_tid"
    assert moten._som_tid(mote["start_at"]) == moten._som_tid(forslag[1]["start"])
    assert (await storage.list_prospects(TENANT))[0]["status"] == "meeting"
    # Bekräftelsen till prospektet bär kalenderfilen med mötets tid.
    utkast = await storage.get_pending_outreach_message(TENANT, thread_id)
    assert utkast["mote_data"] == {"mote_id": mote["id"], "kalender": True}
    provider2 = _Provider()
    assert (await _skicka_utkastet(storage, thread_id, provider2, nu=UTSKICK + timedelta(hours=2)))[0] == "sent"
    [ics] = provider2.sent[0]["bilagor"]
    assert "SEQUENCE:0" in ics.innehall.decode("utf-8")


@pytest.mark.anyio
async def test_modellens_och_kodens_tolkning_gar_isar_ger_ingen_tid():
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    resultat, _ = await _svar(storage, thread_id, "Onsdag kl 14 passar.", _klass({
        "tider": [{"uttryck": "Onsdag kl 14", "start": "2026-12-09T15:00", "slag": "exakt"}],
    }))
    assert resultat["mote"]["godkand"] is False
    assert resultat["mote"]["skal"] == "tolkningarna_gar_isar"
    utkast = await storage.get_pending_outreach_message(TENANT, thread_id)
    assert "forslag" not in utkast["mote_data"] and "bekrafta" not in utkast["mote_data"]
    assert resultat["behover_manniska"] is True, "En tid koden inte kan bekräfta ska en människa läsa."


@pytest.mark.anyio
async def test_ett_ogiltigt_motesblock_ger_ingen_tid_och_skalet():
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    resultat, _ = await _svar(storage, thread_id, "Onsdag kl 14 passar.", _klass({"tider": [], "hemligt": 1}))
    assert resultat["mote"]["godkand"] is False and resultat["mote"]["skal"] == "ogiltigt_block"


@pytest.mark.anyio
async def test_modellens_egen_tid_i_texten_stoppar_utkastet():
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    steg = _klass({"tider": []})
    steg["snajp:humanizer-svenska"] = {"forslag": [{"text": "Tack! Vi ses på onsdag kl 14."}]}
    resultat, _ = await _svar(storage, thread_id, "Ja gärna.", steg)
    assert resultat["queued"] is False
    assert any("klockslag" in f for f in resultat["grounding"]["unsupported"])


@pytest.mark.anyio
async def test_utan_kalender_foreslas_en_dag_och_aldrig_ett_klockslag():
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    steg = _klass({"tider": []})
    steg["snajp:humanizer-svenska"] = {"forslag": [
        {"vinkel": "dag", "text": "Kul att höra! Vi bokar gärna in ett möte. Hur ser det ut för dig på tisdag nästa vecka?"},
        {"vinkel": "oppen", "text": "Vad roligt! När passar ett möte dig bäst, i början eller slutet av nästa vecka?"},
        {"vinkel": "demo", "text": "Kul! Enklast är att jag visar det live, 30 minuter räcker. Passar tisdag eller onsdag nästa vecka?"},
    ]}
    resultat, _ = await _svar(storage, thread_id, "Vi är intresserade. Hör gärna av er.", steg)
    utkast = await storage.get_pending_outreach_message(TENANT, thread_id)
    assert resultat["anmarkningar"] == [], resultat
    assert [f["vinkel"] for f in resultat["forslag"]] == ["dag", "oppen", "demo"]
    assert "Hur ser det ut för dig på tisdag nästa vecka?" in utkast["body"]
    assert "kl." not in utkast["body"] and "svensk tid" not in utkast["body"]
    assert utkast["mote_data"]["dagar"] == ["2026-12-15"]


@pytest.mark.anyio
async def test_sager_prospektet_en_dag_fragar_iris_om_tiden_den_dagen():
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    steg = _klass({"tider": [{"uttryck": "torsdag", "start": "2026-12-10T00:00", "slag": "dag"}]})
    steg["snajp:humanizer-svenska"] = {"forslag": [{"vinkel": "dag", "text": "Torsdag blir bra! Vilken tid passar er bäst?"}]}
    resultat, _ = await _svar(storage, thread_id, "Ja, på torsdag går bra.", steg)
    assert resultat["queued"] is True and resultat["anmarkningar"] == [], resultat
    assert (await storage.get_pending_outreach_message(TENANT, thread_id))["mote_data"]["dagar"] == ["2026-12-10"]


def test_dagarna_hoppar_over_roda_dagar_och_helger():
    from datetime import date

    # Veckan före jul: juldagen och annandagen är fredag och lördag, och
    # tisdag och onsdag i den veckan är vanliga dagar.
    assert moten.foresla_dagar(INST, fran=datetime(2026, 12, 17, 9, 0, tzinfo=STHLM)) == [
        date(2026, 12, 22), date(2026, 12, 23)
    ]
    # Midsommarveckan 2027: fredagen är midsommarafton och väljs aldrig.
    bara_fredag = {**INST, "dagar": [4]}
    assert moten.foresla_dagar(bara_fredag, fran=datetime(2027, 6, 16, 9, 0, tzinfo=STHLM)) == [date(2027, 7, 2)]


def test_en_dag_som_hunnit_bli_fel_stoppas():
    meddelande = {"body": "Hej,\n\nHur ser det ut på tisdag nästa vecka?",
                  "mote_data": {"dagar": ["2026-12-15"], "skrivet": "2026-12-07"}}
    assert not moten.inaktuell_dag(meddelande, nu=datetime(2026, 12, 11, 9, 0, tzinfo=STHLM))
    # Måndagen efter pekar "nästa vecka" på fel vecka, och på tisdagen är dagen här.
    assert moten.inaktuell_dag(meddelande, nu=datetime(2026, 12, 14, 9, 0, tzinfo=STHLM))
    assert moten.inaktuell_dag(
        {**meddelande, "body": "Hur ser det ut på tisdag?"}, nu=datetime(2026, 12, 15, 9, 0, tzinfo=STHLM)
    )
    # Har en människa tagit bort dagen finns inget att stoppa.
    assert not moten.inaktuell_dag({**meddelande, "body": "När passar det?"}, nu=datetime(2026, 12, 16, 9, 0, tzinfo=STHLM))


@pytest.mark.anyio
async def test_extra_deltagare_gar_till_en_manniska_och_mottagaren_ar_tradens():
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    resultat, _ = await _svar(storage, thread_id, "Ja, ta med min kollega kalle@annan.se.", _klass({
        "tider": [], "extra_deltagare": ["kalle@annan.se"],
    }))
    assert "extra_deltagare" in resultat["eskalerat"]
    mote = await storage.aktivt_mote(TENANT, thread_id)
    assert mote["deltagare_epost"] == "info@nordiskaverktyg.se"


@pytest.mark.anyio
async def test_avbokning_av_bekraftat_mote():
    storage = MemoryStorage()
    _seed_tenant(storage)
    thread_id = await _tradd_med_skickat(storage)
    thread = await storage.get_outreach_thread(TENANT, thread_id)
    with patch("app.notifications.kundnotis.skicka_kundnotis", new=AsyncMock(return_value=1)):
        await moten.bekrafta_manuellt(storage, TENANT, thread=thread, start=MOTTAGET + timedelta(days=2))
    resultat, _ = await _svar(storage, thread_id, "Vi måste tyvärr ställa in mötet.", _klass(
        {"tider": [], "avbokning": True}, klass="aterkom",
    ))
    assert resultat["mote"]["lage"] == "avbokad"
    assert await storage.aktivt_mote(TENANT, thread_id) is None
    assert "mote_andrat" in _handelser(storage, thread_id)


# -- Steg 6: kodens godkännande ---------------------------------------------------

INST = moten.normalisera(None)


@pytest.mark.parametrize("body,tid,skal", [
    ("Onsdag kl 14 passar.", {"uttryck": "torsdag kl 14", "start": "2026-12-10T14:00"}, "uttrycket_star_inte_i_svaret"),
    ("Onsdag kl 14 passar.", {"uttryck": "Onsdag kl 14", "start": "2026-12-09T14:30"}, "tolkningarna_gar_isar"),
    ("Onsdag kl 14 passar inte.", {"uttryck": "Onsdag kl 14", "start": "2026-12-09T14:00"}, "nekande_i_meningen"),
    ("Onsdag kl 21 passar.", {"uttryck": "Onsdag kl 21", "start": "2026-12-09T21:00"}, "utanfor_dagen"),
    ("Den 10 mars kl 10 passar.", {"uttryck": "10 mars kl 10", "start": "2027-03-10T10:00"}, "utanfor_tidsramen"),
    ("Kl 9 idag.", {"uttryck": "Kl 9 idag", "start": "2026-12-07T09:00"}, "utanfor_tidsramen"),
    ("Onsdag passar.", {"uttryck": "Onsdag", "start": "2026-12-09T00:00", "slag": "dag"}, "bara_en_dag"),
])
def test_koden_godtar_bara_nar_allt_stammer(body, tid, skal):
    tolkning, fel = moten.prova_utlast_tid(moten.UtlastTid(**tid), body=body, mottaget=MOTTAGET, installningar=INST)
    assert tolkning is None and fel == skal


def test_koden_godtar_nar_allt_stammer():
    tolkning, fel = moten.prova_utlast_tid(
        moten.UtlastTid(uttryck="onsdag kl 14", start="2026-12-09T14:00"),
        body="Absolut, onsdag kl 14 passar!", mottaget=MOTTAGET, installningar=INST,
    )
    assert fel is None and tolkning.start == datetime(2026, 12, 9, 14, 0, tzinfo=STHLM)


def test_utlasningen_ar_ett_strangt_objekt():
    assert moten.las_utlasning({"tider": [], "okant": True})[1] == "ogiltigt_block"
    assert moten.las_utlasning({"tider": [{"uttryck": "x", "start": "imorgon"}]})[1] == "ogiltigt_block"
    assert moten.las_utlasning(None) == (moten.MotesUtlasning(), None)


# -- Steg 8: regeln för bekräftat som rena enhetstester ---------------------------


async def _mote_med_tid(storage, *, slag="exakt", start=None, slut=None, riktning="prospektet"):
    thread_id = await _tradd_med_skickat(storage)
    thread = await storage.get_outreach_thread(TENANT, thread_id)
    mote = await moten.mote_for_trad(storage, TENANT, thread)
    start = start or MOTTAGET + timedelta(days=1, hours=4)
    slut = slut or start + timedelta(minutes=30)
    tid = await storage.skapa_motestid(
        TENANT, mote_id=mote["id"], riktning=riktning, start_at=start, slut_at=slut, slag=slag
    )
    return mote, tid, start, slut


@pytest.mark.anyio
async def test_regel_a_vi_bekraftar_prospektets_exakta_tid():
    storage = MemoryStorage()
    mote, tid, start, slut = await _mote_med_tid(storage)
    data = {"mote_id": mote["id"], "bekrafta": {"tid_id": tid["id"], "start": start.isoformat(), "slut": slut.isoformat()}}
    assert (await moten.prova_bekraftelse(storage, TENANT, data, nu=MOTTAGET))[4] == "exakt_tid"
    annan = {**data, "bekrafta": {**data["bekrafta"], "start": (start + timedelta(hours=1)).isoformat()}}
    assert await moten.prova_bekraftelse(storage, TENANT, annan, nu=MOTTAGET) is None


@pytest.mark.anyio
async def test_regel_b_var_tid_inom_fonstret_och_inte_utanfor():
    storage = MemoryStorage()
    start = MOTTAGET + timedelta(days=1)
    mote, tid, start, slut = await _mote_med_tid(storage, slag="fonster", start=start, slut=start + timedelta(hours=2))
    inom = {"mote_id": mote["id"], "bekrafta": {"tid_id": tid["id"], "start": (start + timedelta(minutes=30)).isoformat(),
                                               "slut": (start + timedelta(minutes=60)).isoformat()}}
    assert (await moten.prova_bekraftelse(storage, TENANT, inom, nu=MOTTAGET))[4] == "fonster"
    utanfor = {**inom, "bekrafta": {**inom["bekrafta"], "slut": (slut + timedelta(minutes=30)).isoformat()}}
    assert await moten.prova_bekraftelse(storage, TENANT, utanfor, nu=MOTTAGET) is None


@pytest.mark.anyio
async def test_var_egen_tid_kan_inte_bekraftas_som_prospektets_och_en_passerad_tid_inte_alls():
    storage = MemoryStorage()
    mote, tid, start, slut = await _mote_med_tid(storage, riktning="vi")
    data = {"mote_id": mote["id"], "bekrafta": {"tid_id": tid["id"], "start": start.isoformat(), "slut": slut.isoformat()}}
    assert await moten.prova_bekraftelse(storage, TENANT, data, nu=MOTTAGET) is None
    storage2 = MemoryStorage()
    mote, tid, start, slut = await _mote_med_tid(storage2)
    data = {"mote_id": mote["id"], "bekrafta": {"tid_id": tid["id"], "start": start.isoformat(), "slut": slut.isoformat()}}
    assert await moten.prova_bekraftelse(storage2, TENANT, data, nu=start + timedelta(minutes=1)) is None


def test_accept_kraver_att_svaret_pekar_ut_forslaget():
    vara = [
        {"id": "a", "start_at": datetime(2026, 12, 8, 10, 0, tzinfo=STHLM), "slut_at": datetime(2026, 12, 8, 10, 30, tzinfo=STHLM)},
        {"id": "b", "start_at": datetime(2026, 12, 9, 14, 0, tzinfo=STHLM), "slut_at": datetime(2026, 12, 9, 14, 30, tzinfo=STHLM)},
    ]
    def accept(body, index):
        return moten._prova_accept(vara, index, body=body, mottaget=MOTTAGET, installningar=INST)

    assert accept("Onsdag passar bra!", 1)["id"] == "b"
    assert accept("Onsdag passar bra!", 0) is None, "Modellens nummer och svarets dag går isär."
    assert accept("Det andra alternativet passar.", 1)["id"] == "b"
    assert accept("Det passar bra.", 1) is None, "Två förslag och inget som pekar ut ett."
    assert accept("Onsdag passar inte.", 1) is None
    assert accept("Tisdag eller onsdag går bra.", 1) is None


@pytest.mark.anyio
async def test_kalenderfilen_haller_inte_nar_motet_ar_avbokat_och_mejlet_gar_till_granskning():
    storage = MemoryStorage()
    _seed_tenant(storage)
    thread_id = await _tradd_med_skickat(storage)
    await _svar(storage, thread_id, "Onsdag kl 14 passar.", _klass({
        "tider": [{"uttryck": "Onsdag kl 14", "start": "2026-12-09T14:00"}],
    }))
    mote = await storage.aktivt_mote(TENANT, thread_id)
    await storage.uppdatera_mote(TENANT, mote["id"], falt={"lage": "avbokad"})
    provider = _Provider()
    utfall, _ = await _skicka_utkastet(storage, thread_id, provider)
    assert utfall == "awaiting_review" and provider.sent == []


@pytest.mark.anyio
async def test_avregistrerad_mottagare_stoppar_ocksa_motets_bekraftelse():
    storage = MemoryStorage()
    _seed_tenant(storage)
    thread_id = await _tradd_med_skickat(storage)
    await _svar(storage, thread_id, "Onsdag kl 14 passar.", _klass({
        "tider": [{"uttryck": "Onsdag kl 14", "start": "2026-12-09T14:00"}],
    }))
    await storage.add_suppression(TENANT, email="info@nordiskaverktyg.se", reason="test")
    provider = _Provider()
    utfall, _ = await _skicka_utkastet(storage, thread_id, provider)
    assert provider.sent == [] and utfall in ("blocked", "awaiting_review")
    assert (await storage.aktivt_mote(TENANT, thread_id))["lage"] == "forhandlas"


@pytest.mark.anyio
async def test_mote_bokat_staller_in_saljutskick_men_inte_motets_logistik():
    from app.leads import konversation

    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    await _svar(storage, thread_id, "Onsdag kl 14 passar.", _klass({
        "tider": [{"uttryck": "Onsdag kl 14", "start": "2026-12-09T14:00"}],
    }))
    thread = await storage.get_outreach_thread(TENANT, thread_id)
    prospekt = (await storage.list_prospects(TENANT))[0]
    await konversation.satt_steg(storage, TENANT, thread=thread, prospect=prospekt, nytt="mote")
    vantande = await storage.get_pending_outreach_message(TENANT, thread_id)
    assert vantande is not None and vantande.get("mote_data"), "Bekräftelsen står kvar i kön."

    # Ett säljutskick ställs in som förut.
    storage2 = MemoryStorage()
    thread_id2 = await _tradd_med_skickat(storage2)
    thread2 = await storage2.get_outreach_thread(TENANT, thread_id2)
    prospekt2 = (await storage2.list_prospects(TENANT))[0]
    await konversation.satt_steg(storage2, TENANT, thread=thread2, prospect=prospekt2, nytt="mote")
    assert await storage2.get_pending_outreach_message(TENANT, thread_id2) is None


@pytest.mark.anyio
async def test_manuellt_utan_tid_ger_utan_tid_och_med_tid_bekraftad():
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    thread = await storage.get_outreach_thread(TENANT, thread_id)
    utan = await moten.bekrafta_manuellt(storage, TENANT, thread=thread, start=None)
    assert utan["lage"] == "utan_tid" and utan["bekraftat_genom"] == "manuell"
    with patch("app.notifications.kundnotis.skicka_kundnotis", new=AsyncMock(return_value=1)):
        med = await moten.bekrafta_manuellt(storage, TENANT, thread=thread, start=MOTTAGET + timedelta(days=1))
    assert med["lage"] == "bekraftad" and med["bekraftat_genom"] == "manuell" and med["id"] == utan["id"]


def test_kalenderfilen_viker_langa_rader_och_bar_utc_for_andra_zoner():
    ics = moten.bygg_ics(
        uid=f"mote-{uuid.uuid4()}@snajp.se", start=MOTTAGET, slut=MOTTAGET + timedelta(minutes=30),
        tidszon="Europe/London", sammanfattning="Ett mycket långt mötesnamn " * 5,
        arrangor_epost="hej@snajp.se", arrangor_namn="Snajp", deltagare_epost="a@b.se", deltagare_namn="Å Ö",
    ).decode("utf-8")
    assert "DTSTART:20261207T091500Z" in ics and "VTIMEZONE" not in ics
    assert all(len(rad.encode("utf-8")) <= 75 for rad in ics.split("\r\n"))


def test_tidszonen_skrivs_bara_nar_den_behovs():
    a = datetime(2026, 12, 9, 14, 0, tzinfo=STHLM)
    b = a + timedelta(minutes=30)
    assert moten.formatera_tid(a, b, sprak="sv", tidszon="Europe/Stockholm") == "onsdag 9 december kl. 14.00"
    assert moten.formatera_tid(a, b, sprak="en", tidszon="Europe/Stockholm") == "Wednesday 9 December at 14:00 (Swedish time)"
    assert moten.formatera_tid(a, b, sprak="sv", tidszon="Europe/Helsinki") == "onsdag 9 december kl. 15.00 (Europe/Helsinki)"


def test_forslagen_foljer_motestiderna():
    tider = moten.foresla_tider(INST, fran=MOTTAGET)
    assert len(tider) == 3
    for a, b in tider:
        lokal = a.astimezone(STHLM)
        assert lokal.weekday() < 5 and 9 <= lokal.hour and b.astimezone(STHLM).hour <= 16
        assert (b - a) == timedelta(minutes=30)
    # Fredag kväll: nästa förslag är på måndag.
    fredag = datetime(2026, 12, 11, 18, 0, tzinfo=STHLM)
    assert moten.foresla_tider(INST, fran=fredag)[0][0].astimezone(STHLM).weekday() == 0


# -- Rättelsen efter mätningen 2026-12-04 (svarsklass: fönster 2 av 5, ombokning 0 av 2) --
#
# Svaren står ordagrant ur evals/svarsklass.json. Ankaret är mätningens: fredag
# 4 december 2026 kl 15.16 svensk tid. Modellens utläsning är de former den
# kan ge; koden ska ge samma tid utan modell.

MATNING = datetime(2026, 12, 4, 15, 16, tzinfo=STHLM)
FONSTER_IMORGON = "Hej! Imorgon förmiddag funkar mellan 09:30 - 12:00. Ring gärna då."
FONSTER_TORSDAG = "Låter intressant. Torsdag eftermiddag passar mig bra."
FONSTER_FREDAG = "Happy to talk. Friday afternoon is best for me."
NASTA_VECKA = "Nästa vecka passar bättre, tisdag kl 10 till exempel."
OMBOKNING_SV = "Vi behöver tyvärr flytta mötet. Går det på fredag kl 13 i stället?"
OMBOKNING_EN = "Something came up. Can we move it to Thursday at 3pm instead?"


@pytest.mark.parametrize("body,vantat", [
    (FONSTER_IMORGON, ("2026-12-05T09:30", "2026-12-05T12:00", "fonster")),
    (FONSTER_TORSDAG, ("2026-12-10T13:00", "2026-12-10T17:00", "fonster")),
    (FONSTER_FREDAG, ("2026-12-11T13:00", "2026-12-11T17:00", "fonster")),
    (NASTA_VECKA, ("2026-12-08T10:00", "2026-12-08T10:30", "exakt")),
    (OMBOKNING_SV, ("2026-12-11T13:00", "2026-12-11T13:30", "exakt")),
    (OMBOKNING_EN, ("2026-12-10T15:00", "2026-12-10T15:30", "exakt")),
])
def test_tolken_klarar_svitens_svar(body, vantat):
    from app.leads.tidsuttryck import tolka

    [t] = [x for x in tolka(body, mottaget=MATNING) if x.slag != "dag"]
    lokal = lambda d: d.astimezone(STHLM).strftime("%Y-%m-%dT%H:%M")  # noqa: E731
    assert (lokal(t.start), lokal(t.slut), t.slag) == vantat


@pytest.mark.parametrize("uttryck,start,slut", [
    # Hela meningen, som facit.
    ("Imorgon förmiddag funkar mellan 09:30 - 12:00", "2026-12-05T09:30", "2026-12-05T12:00"),
    # Intervallet utan dag: dagen står tidigare i samma mening (felet i mätningen).
    ("mellan 09:30 - 12:00", "2026-12-05T09:30", "2026-12-05T12:00"),
    # Dagdelen med intervallets tider: det uttryckliga intervallet går före förmiddagens 9–12.
    ("Imorgon förmiddag", "2026-12-05T09:30", "2026-12-05T12:00"),
    # Dagdelens standard från modellen: snittet med textens intervall, det snävare.
    ("Imorgon förmiddag", "2026-12-05T09:00", "2026-12-05T12:00"),
])
def test_fonstret_i_antons_exempel_godtas_i_alla_modellens_former(uttryck, start, slut):
    tolkning, fel = moten.prova_utlast_tid(
        moten.UtlastTid(uttryck=uttryck, start=start, slut=slut, slag="fonster"),
        body=FONSTER_IMORGON, mottaget=MATNING, installningar=INST,
    )
    assert fel is None
    assert (tolkning.start, tolkning.slut) == (
        datetime(2026, 12, 5, 9, 30, tzinfo=STHLM), datetime(2026, 12, 5, 12, 0, tzinfo=STHLM)
    )


@pytest.mark.parametrize("body,uttryck,start,slut", [
    (FONSTER_TORSDAG, "Torsdag eftermiddag", "2026-12-10T13:00", "2026-12-10T17:00"),
    (FONSTER_FREDAG, "Friday afternoon", "2026-12-11T13:00", "2026-12-11T17:00"),
    # Modellen ger ett snävare fönster inom eftermiddagen: snittet gäller.
    (FONSTER_FREDAG, "Friday afternoon", "2026-12-11T14:00", "2026-12-11T16:00"),
])
def test_dagdelens_fonster_godtas(body, uttryck, start, slut):
    tolkning, fel = moten.prova_utlast_tid(
        moten.UtlastTid(uttryck=uttryck, start=start, slut=slut, slag="fonster"),
        body=body, mottaget=MATNING, installningar=INST,
    )
    assert fel is None
    assert tolkning.start == datetime.fromisoformat(start).replace(tzinfo=STHLM)
    assert tolkning.slut == datetime.fromisoformat(slut).replace(tzinfo=STHLM)


@pytest.mark.parametrize("body,tid,skal", [
    # Fel dag: fönstren överlappar inte, ingen tid.
    (FONSTER_IMORGON, {"uttryck": "mellan 09:30 - 12:00", "start": "2026-12-07T09:30", "slut": "2026-12-07T12:00", "slag": "fonster"}, "koden_tolkar_inte_uttrycket"),
    # Rätt dag, men fönstret ligger utanför textens: ingen tid.
    (FONSTER_IMORGON, {"uttryck": "Imorgon förmiddag", "start": "2026-12-05T13:00", "slut": "2026-12-05T15:00", "slag": "fonster"}, "tolkningarna_gar_isar"),
    # En exakt tid får aldrig ett snitt: starten ska vara densamma.
    (NASTA_VECKA, {"uttryck": "tisdag kl 10", "start": "2026-12-08T10:30", "slag": "exakt"}, "tolkningarna_gar_isar"),
    # Nekande ord i meningen står kvar.
    ("Imorgon förmiddag funkar inte, mellan 09:30 - 12:00 är fullt.",
     {"uttryck": "mellan 09:30 - 12:00", "start": "2026-12-05T09:30", "slut": "2026-12-05T12:00", "slag": "fonster"}, "nekande_i_meningen"),
])
def test_fonsterregeln_godtar_inte_mer_an_texten_medger(body, tid, skal):
    tolkning, fel = moten.prova_utlast_tid(moten.UtlastTid(**tid), body=body, mottaget=MATNING, installningar=INST)
    assert tolkning is None and fel == skal


def test_nasta_vecka_tisdag_ar_ingen_ombokning_men_tiden_godtas():
    utlasning = moten.MotesUtlasning(
        tider=[moten.UtlastTid(uttryck="Nästa vecka passar bättre, tisdag kl 10", start="2026-12-08T10:00")],
        ombokning=True,
    )
    assert moten.ar_ombokning(utlasning, NASTA_VECKA, aktivt=None) is False
    assert moten.godtagen_tid(utlasning, body=NASTA_VECKA, mottaget=MATNING, installningar=INST) is not None


def test_ombokningen_avgors_av_texten_och_motet():
    flagga = moten.MotesUtlasning(ombokning=True)
    assert moten.ar_ombokning(flagga, OMBOKNING_SV, aktivt=None)
    assert moten.ar_ombokning(flagga, OMBOKNING_EN, aktivt=None)
    # Utan modellens flagga: en ny tid och ett bokat möte i tråden räcker.
    ny_tid = moten.MotesUtlasning(tider=[moten.UtlastTid(uttryck="Thursday at 3pm", start="2026-12-10T15:00")])
    assert moten.ar_ombokning(ny_tid, OMBOKNING_EN, aktivt={"lage": "bekraftad"})
    assert not moten.ar_ombokning(ny_tid, OMBOKNING_EN, aktivt=None)
    assert not moten.ar_ombokning(ny_tid, OMBOKNING_EN, aktivt={"lage": "avbokad"})


@pytest.mark.anyio
@pytest.mark.parametrize("body,uttryck,start", [
    (OMBOKNING_EN, "Thursday at 3pm", "2026-12-10T15:00"),
    (OMBOKNING_SV, "fredag kl 13", "2026-12-11T13:00"),
])
async def test_ombokning_som_modellen_kallade_aterkom_blir_ett_mote_som_forhandlas(body, uttryck, start):
    """en-reschedule föll i båda körningarna: klassen aterkom, och tiden
    lästes aldrig. Koden avgör nu: en ombokning med en tid koden godtar går
    grenen positivt, där mötet förhandlas. Det blir aldrig bekräftat av det."""
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    resultat, _ = await _svar(storage, thread_id, body, _klass(
        {"tider": [{"uttryck": uttryck, "start": start}], "ombokning": True}, klass="aterkom",
    ), mottaget=MATNING)
    assert resultat["klass"] == "positivt" and resultat["klass_av_kod"] == "ombokning"
    assert resultat["mote"]["godkand"] is True and resultat["mote"]["ombokning"] is True
    assert resultat["mote"]["lage"] == "forhandlas"
    assert all(m["lage"] != "bekraftad" for m in storage.lead_moten)


@pytest.mark.anyio
async def test_aterkom_utan_ord_om_flytt_star_kvar_som_aterkom():
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    resultat, _ = await _svar(storage, thread_id, "Vi har inte tid just nu, hör av er i vår. Kanske torsdag kl 15.", _klass(
        {"tider": [{"uttryck": "torsdag kl 15", "start": "2026-12-10T15:00"}], "ombokning": True}, klass="aterkom",
    ), mottaget=MATNING)
    assert resultat["klass"] == "aterkom" and "klass_av_kod" not in resultat


# -- Rättelsen efter ommätningen 2026-12-04 (grinden föll: 13 av 14 godtagna tider rätt) --
#
# Hellre ingen tid än fel tid: varje väg som kan godta en tid har ett motfall.

TVA_DAGAR = "Tisdag eller onsdag kl 10, vad passar er?"  # ordagrant ur svarsklass.json


@pytest.mark.parametrize("body,tid", [
    # Regressionen: tisdag godtogs ur ett svar som nämner två dagar.
    (TVA_DAGAR, {"uttryck": "Tisdag eller onsdag kl 10", "start": "2026-12-08T10:00"}),
    (TVA_DAGAR, {"uttryck": "Tisdag", "start": "2026-12-08T10:00"}),
    (TVA_DAGAR, {"uttryck": "onsdag kl 10", "start": "2026-12-09T10:00"}),
    ("Tuesday or Wednesday at 10", {"uttryck": "Tuesday", "start": "2026-12-08T10:00"}),
    ("Tuesday or Wednesday at 10", {"uttryck": "Wednesday at 10", "start": "2026-12-09T10:00"}),
    ("kl 10 eller kl 14 på tisdag", {"uttryck": "kl 10", "start": "2026-12-08T10:00"}),
    ("kl 10 eller kl 14 på tisdag", {"uttryck": "kl 14 på tisdag", "start": "2026-12-08T14:00"}),
    # Två fönster samma dag är också två alternativ.
    ("Tisdag förmiddag eller eftermiddag", {"uttryck": "Tisdag förmiddag", "start": "2026-12-08T09:00",
                                            "slut": "2026-12-08T12:00", "slag": "fonster"}),
    # Ett tidigare möte nämnt i samma svar gör tiden tvetydig: ingen tid.
    ("Tack för samtalet i måndags. Onsdag kl 10 passar.", {"uttryck": "Onsdag kl 10", "start": "2026-12-09T10:00"}),
])
def test_flera_alternativ_i_svaret_ger_ingen_tid(body, tid):
    tolkning, fel = moten.prova_utlast_tid(moten.UtlastTid(**tid), body=body, mottaget=MATNING, installningar=INST)
    assert tolkning is None and fel == "flera_tider"


def test_ett_klockslag_inom_ett_fonster_samma_dag_ar_en_tid():
    body = "Tisdag förmiddag funkar, gärna kl 10."
    tolkning, fel = moten.prova_utlast_tid(
        moten.UtlastTid(uttryck="gärna kl 10", start="2026-12-08T10:00"),
        body=body, mottaget=MATNING, installningar=INST,
    )
    assert fel is None and tolkning.start == datetime(2026, 12, 8, 10, 0, tzinfo=STHLM)


def test_fredag_eftermiddag_en_fredag_kl_15_16_ar_nasta_fredag():
    """en-window-friday-afternoon: fönstret i dag har till största delen
    passerat, så en läsare menar nästa fredag. Modellens "i dag" godtas inte,
    nästa fredag godtas."""
    from app.leads.tidsuttryck import tolka

    [t] = tolka(FONSTER_FREDAG, mottaget=MATNING)
    assert (t.start, t.slut) == (datetime(2026, 12, 11, 13, 0, tzinfo=STHLM), datetime(2026, 12, 11, 17, 0, tzinfo=STHLM))
    i_dag = moten.UtlastTid(uttryck="Friday afternoon", start="2026-12-04T15:16", slut="2026-12-04T17:00", slag="fonster")
    assert moten.prova_utlast_tid(i_dag, body=FONSTER_FREDAG, mottaget=MATNING, installningar=INST)[0] is None
    i_dag_hela = moten.UtlastTid(uttryck="Friday afternoon", start="2026-12-04T13:00", slut="2026-12-04T17:00", slag="fonster")
    assert moten.prova_utlast_tid(i_dag_hela, body=FONSTER_FREDAG, mottaget=MATNING, installningar=INST)[0] is None
    nasta = moten.UtlastTid(uttryck="Friday afternoon", start="2026-12-11T13:00", slut="2026-12-11T17:00", slag="fonster")
    assert moten.prova_utlast_tid(nasta, body=FONSTER_FREDAG, mottaget=MATNING, installningar=INST)[1] is None


@pytest.mark.parametrize("mottaget,text,vantat", [
    # Fredag kl 10: eftermiddagen ligger kvar, och kl 16 har inte börjat: i dag.
    (datetime(2026, 12, 4, 10, 0, tzinfo=STHLM), "fredag eftermiddag", datetime(2026, 12, 4, 13, 0, tzinfo=STHLM)),
    (datetime(2026, 12, 4, 10, 0, tzinfo=STHLM), "fredag kl 16", datetime(2026, 12, 4, 16, 0, tzinfo=STHLM)),
    # Fredag kl 10: kl 9 har passerat: nästa fredag.
    (datetime(2026, 12, 4, 10, 0, tzinfo=STHLM), "fredag kl 9", datetime(2026, 12, 11, 9, 0, tzinfo=STHLM)),
    # Fredag kl 15.16: mer än halva eftermiddagen har gått: nästa fredag.
    (MATNING, "fredag eftermiddag", datetime(2026, 12, 11, 13, 0, tzinfo=STHLM)),
    # "Nästa fredag" är alltid nästa vecka, och en fredag utan tid förblir nästa fredag.
    (datetime(2026, 12, 4, 10, 0, tzinfo=STHLM), "nästa fredag kl 16", datetime(2026, 12, 11, 16, 0, tzinfo=STHLM)),
    (datetime(2026, 12, 4, 10, 0, tzinfo=STHLM), "fredag", datetime(2026, 12, 11, 0, 0, tzinfo=STHLM)),
])
def test_dagens_veckodag_ar_i_dag_bara_nar_tiden_ligger_kvar(mottaget, text, vantat):
    from app.leads.tidsuttryck import tolka

    assert tolka(text, mottaget=mottaget)[0].start == vantat


@pytest.mark.parametrize("uttryck,start,slut", [
    # Snittet: modellens fönster spänner över två av kodens fönster samma dag: ingen tid.
    ("Tisdag förmiddag", "2026-12-08T09:00", "2026-12-08T17:00"),
])
def test_snittet_godtar_inte_ett_fonster_som_tacker_flera(uttryck, start, slut):
    body = "Tisdag mellan 09:30 och 10:30 fungerar."
    tolkning, fel = moten.prova_utlast_tid(
        moten.UtlastTid(uttryck=uttryck, start=start, slut=slut, slag="fonster"),
        body=body, mottaget=MATNING, installningar=INST,
    )
    # Ett snitt är aldrig bredare än textens fönster.
    if tolkning is not None:
        assert tolkning.start >= datetime(2026, 12, 8, 9, 30, tzinfo=STHLM)
        assert tolkning.slut <= datetime(2026, 12, 8, 10, 30, tzinfo=STHLM)


def test_uttryck_utan_dag_far_inte_lana_en_annan_dag():
    """Dagen ur svaret gäller bara när modellen säger samma dag."""
    tolkning, fel = moten.prova_utlast_tid(
        moten.UtlastTid(uttryck="mellan 09:30 - 12:00", start="2026-12-06T09:30", slut="2026-12-06T12:00", slag="fonster"),
        body=FONSTER_IMORGON, mottaget=MATNING, installningar=INST,
    )
    assert tolkning is None


@pytest.mark.anyio
async def test_ombokning_med_tva_tider_star_kvar_som_aterkom():
    """Kodens ombokningsregel godtar aldrig en tid ur ett tvetydigt svar."""
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    body = "Vi behöver flytta mötet. Går tisdag eller onsdag kl 10 i stället?"
    resultat, _ = await _svar(storage, thread_id, body, _klass(
        {"tider": [{"uttryck": "tisdag eller onsdag kl 10", "start": "2026-12-08T10:00"}], "ombokning": True},
        klass="aterkom",
    ), mottaget=MATNING)
    assert resultat["klass"] == "aterkom" and "klass_av_kod" not in resultat
    assert all(m["lage"] != "bekraftad" for m in storage.lead_moten)


@pytest.mark.anyio
async def test_ombokning_utan_tid_star_kvar_som_aterkom():
    storage = MemoryStorage()
    thread_id = await _tradd_med_skickat(storage)
    resultat, _ = await _svar(storage, thread_id, OMBOKNING_EN, _klass(
        {"tider": [], "ombokning": True}, klass="aterkom",
    ), mottaget=MATNING)
    assert resultat["klass"] == "aterkom" and "klass_av_kod" not in resultat
