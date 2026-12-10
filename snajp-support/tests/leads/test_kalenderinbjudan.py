"""Prospektets kalenderinbjudan (planen 2026-12-04, del E steg 11).

Testfilerna efterliknar Outlook (en del `text/calendar` utan filnamn, base64,
tiden med Windows-zonen "W. Europe Standard Time") och Gmail (samma händelse
både som del och som bifogad `invite.ics`, tiden i UTC). Gmails händelse ligger
dagen efter sommartidsbytet 2027-03-28 och en av tolkens tider dagen efter
bytet 2026-10-25, så att zonen räknas rätt åt båda hållen.

Kedjan mäts som i test_moten.py: klassningen är ersatt, allt annat är riktiga
kodvägar mot MemoryStorage, från inkorgens läsning av mejlet till utskicket av
vårt ja med svaret på inbjudan (regel c).
"""

from __future__ import annotations

import email
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from app.email_pipeline.connectors.imap import _extract_attachments
from app.email_pipeline.ingest import ingest_email
from app.email_pipeline.models import InboundEmail
from app.leads import kalenderinbjudan, moten
from app.storage.memory import MemoryStorage
from tests.leads.test_moten import (
    MOTTAGET,
    TENANT,
    UTSKICK,
    _handelser,
    _klass,
    _Provider,
    _seed_tenant,
    _skicka_utkastet,
    _svar,
    _tradd_med_skickat,
    bakdatera_svaret,
)

FIXTURER = Path(__file__).parent / "fixtures"
STHLM = ZoneInfo("Europe/Stockholm")
OUTLOOK_UID = "040000008200E00074C5B7101A82E00800000000A1B2C3D4E5F6A701000000000000000010000000F1E2D3C4B5A69788"


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _bilagor(fil: str) -> list[dict]:
    meddelande = email.message_from_bytes((FIXTURER / fil).read_bytes())
    return [a.__dict__ for a in _extract_attachments(meddelande)]


def _ics(*vevent: str, metod: str = "REQUEST") -> str:
    return "\r\n".join(
        ["BEGIN:VCALENDAR", "VERSION:2.0", f"METHOD:{metod}", "BEGIN:VEVENT", *vevent, "END:VEVENT", "END:VCALENDAR"]
    )


# -- Tolken ------------------------------------------------------------------------


def test_outlook_kalenderdelen_utan_filnamn_behalls_och_tolkas_med_windowszonen():
    bilagor = _bilagor("inbjudan_outlook.eml")
    assert [(b["filename"], b["content_type"]) for b in bilagor] == [("inbjudan.ics", "text/calendar")]
    [inbjudan] = kalenderinbjudan.ur_bilagor(bilagor)
    assert inbjudan.metod == "REQUEST" and inbjudan.fel is None
    assert inbjudan.uid == OUTLOOK_UID, "Det vikta UID:t ska vikas upp."
    # 10.00 i W. Europe Standard Time i december är 09.00 UTC (vintertid).
    assert inbjudan.start == datetime(2026, 12, 10, 9, 0, tzinfo=timezone.utc)
    assert inbjudan.slut == datetime(2026, 12, 10, 9, 45, tzinfo=timezone.utc)
    assert inbjudan.arrangor == "info@nordiskaverktyg.se"
    assert not inbjudan.aterkommande, "Tidszonens RRULE gör inte händelsen återkommande."


def test_gmail_samma_handelse_som_del_och_bifogad_fil_raknas_en_gang_over_sommartidsbytet():
    bilagor = _bilagor("inbjudan_gmail.eml")
    assert {b["filename"] for b in bilagor} == {"inbjudan.ics", "invite.ics"}
    [inbjudan] = kalenderinbjudan.ur_bilagor(bilagor)
    assert inbjudan.uid == "3k9v0q1m2n3b4v5c6x7z8a9s0d@google.com"
    # 08.00 UTC dagen efter sommartidsbytet 2027-03-28 är 10.00 svensk tid.
    assert inbjudan.start.astimezone(STHLM) == datetime(2027, 3, 29, 10, 0, tzinfo=STHLM)
    assert inbjudan.slut.astimezone(STHLM) == datetime(2027, 3, 29, 10, 30, tzinfo=STHLM)


def test_windowszonen_efter_hostens_byte_och_aldre_outlooks_visningsnamn():
    [efter_bytet] = kalenderinbjudan.tolka(_ics(
        "UID:a", "DTSTART;TZID=W. Europe Standard Time:20261026T100000",
        "DTEND;TZID=W. Europe Standard Time:20261026T103000", "ORGANIZER:mailto:info@nordiskaverktyg.se",
    ))
    assert efter_bytet.start == datetime(2026, 10, 26, 9, 0, tzinfo=timezone.utc), "CET, UTC+1"
    [fore_bytet] = kalenderinbjudan.tolka(_ics(
        "UID:b", 'DTSTART;TZID="(UTC+01:00) Amsterdam, Berlin, Bern, Rome, Stockholm, Vienna":20261023T100000',
        "DURATION:PT45M",
    ))
    assert fore_bytet.start == datetime(2026, 10, 23, 8, 0, tzinfo=timezone.utc), "CEST, UTC+2"
    assert fore_bytet.slut - fore_bytet.start == timedelta(minutes=45)
    [iana] = kalenderinbjudan.tolka(_ics("UID:c", "DTSTART;TZID=Europe/Stockholm:20261210T140000", "DTEND;TZID=Europe/Stockholm:20261210T150000"))
    assert iana.start == datetime(2026, 12, 10, 13, 0, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    "rader, fel",
    [
        (("UID:x", "DTSTART;TZID=Mars Standard Time:20261210T100000", "DTEND;TZID=Mars Standard Time:20261210T110000"),
         "okand_tidszon"),
        (("UID:x", "DTSTART:20261210T100000", "DTEND:20261210T110000"), "flytande_tid"),
        (("UID:x", "DTSTART;VALUE=DATE:20261210", "DTEND;VALUE=DATE:20261211"), "heldag"),
        (("UID:x", "DTSTART:20261210T100000Z"), "slut_saknas"),
        (("UID:x", "DTSTART:20261210T100000Z", "DTEND:20261210T090000Z"), "ogiltig_tid"),
        (("UID:x", "DTSTART:20261310T100000Z", "DTEND:20261310T110000Z"), "ogiltig_tid"),
        (("DTSTART:20261210T100000Z", "DTEND:20261210T110000Z"), "uid_saknas"),
    ],
)
def test_en_tid_som_inte_gar_att_tolka_sakert_bar_skalet(rader, fel):
    [inbjudan] = kalenderinbjudan.tolka(_ics(*rader))
    assert inbjudan.fel == fel and inbjudan.start is None


def test_en_fil_som_inte_ar_en_kalender_eller_ar_for_stor_ger_ingenting():
    assert kalenderinbjudan.tolka("Hej, ses vi på torsdag?") == []
    assert kalenderinbjudan.tolka("BEGIN:VCALENDAR\r\n" + "X:" + "a" * 70_000) == []
    assert kalenderinbjudan.tolka(None) == []


# -- Kodens prövning -----------------------------------------------------------------


def _inbjudan(**falt) -> kalenderinbjudan.Inbjudan:
    bas = dict(
        metod="REQUEST", uid="u1", start=datetime(2026, 12, 10, 9, 0, tzinfo=timezone.utc),
        slut=datetime(2026, 12, 10, 9, 45, tzinfo=timezone.utc), arrangor="info@nordiskaverktyg.se",
    )
    return kalenderinbjudan.Inbjudan(**{**bas, **falt})


@pytest.mark.parametrize(
    "falt, avsandare, skal",
    [
        ({}, "annan@nagonannan.se", "annan_arrangor"),
        ({"metod": "PUBLISH"}, "info@nordiskaverktyg.se", "inte_en_inbjudan"),
        ({"aterkommande": True}, "info@nordiskaverktyg.se", "aterkommande"),
        ({"start": datetime(2026, 12, 10, 2, 0, tzinfo=timezone.utc),
          "slut": datetime(2026, 12, 10, 2, 30, tzinfo=timezone.utc)}, "info@nordiskaverktyg.se", "utanfor_dagen"),
        ({"start": datetime(2026, 12, 6, 9, 0, tzinfo=timezone.utc),
          "slut": datetime(2026, 12, 6, 9, 30, tzinfo=timezone.utc)}, "info@nordiskaverktyg.se", "utanfor_tidsramen"),
        ({"start": datetime(2027, 3, 1, 9, 0, tzinfo=timezone.utc),
          "slut": datetime(2027, 3, 1, 9, 30, tzinfo=timezone.utc)}, "info@nordiskaverktyg.se", "utanfor_tidsramen"),
        ({"slut": datetime(2026, 12, 10, 14, 0, tzinfo=timezone.utc)}, "info@nordiskaverktyg.se", "for_langt"),
        ({"fel": "okand_tidszon", "start": None, "slut": None}, "info@nordiskaverktyg.se", "okand_tidszon"),
    ],
)
def test_koden_godtar_inbjudan_bara_nar_allt_stammer(falt, avsandare, skal):
    tolkning, fel = moten.prova_inbjudan(
        _inbjudan(**falt), avsandare=avsandare, mottaget=MOTTAGET, installningar=moten.STANDARD_INSTALLNINGAR
    )
    assert tolkning is None and fel == skal


def test_koden_godtar_inbjudan_och_uttrycket_bar_uid_och_sekvens():
    tolkning, fel = moten.prova_inbjudan(
        _inbjudan(sekvens=2), avsandare="Info@NordiskaVerktyg.se", mottaget=MOTTAGET,
        installningar=moten.STANDARD_INSTALLNINGAR,
    )
    assert fel is None and tolkning.slag == "exakt"
    assert tolkning.start == datetime(2026, 12, 10, 10, 0, tzinfo=STHLM)
    assert moten.ur_inbjudans_uttryck(tolkning.uttryck) == ("u1", 2)


def test_flera_olika_handelser_i_samma_mejl_tolkas_inte():
    assert moten.valj_inbjudan([_inbjudan(), _inbjudan(uid="u2")]) == (None, "flera_handelser")
    assert moten.valj_inbjudan([]) == (None, None)


# -- Kedjan: inkorgen, svaret, vårt ja och regel c ------------------------------------


async def _inkorgens_inbjudningar(storage, fil: str) -> list:
    """Mejlet går genom inkorgens läsning och lagring som i drift: kalenderdelen
    sparas som en bilaga och läses tillbaka ur den sparade raden."""
    meddelande = email.message_from_bytes((FIXTURER / fil).read_bytes())
    rad = await ingest_email(storage, TENANT, InboundEmail(
        provider="imap", provider_message_id=meddelande["Message-ID"], from_email="info@nordiskaverktyg.se",
        from_name=None, subject="Inbjudan", body_text="Hej! Vi skickar en inbjudan, välkomna.",
        attachments=_extract_attachments(meddelande),
    ))
    return kalenderinbjudan.ur_bilagor((await storage.get_email(TENANT, rad["id"]))["attachments"])


async def _svar_med_inbjudan(storage, thread_id, inbjudningar, *, klass="positivt", mottaget=MOTTAGET):
    from unittest.mock import AsyncMock, patch

    from app.leads.svar import hantera_prospektsvar
    from tests.leads.test_svar import _stegsvar

    korare, _ = _stegsvar(_klass({"tider": []}, klass=klass))
    with patch("app.leads.svar.run_step", new=korare), patch(
        "app.leads.svar.skicka_prioriterat", new=AsyncMock(return_value=True)
    ), patch("app.notifications.kundnotis.skicka_kundnotis", new=AsyncMock(return_value=1)):
        resultat = await hantera_prospektsvar(
            storage, TENANT, thread_id=thread_id, body="Hej! Vi skickar en inbjudan, välkomna.",
            tenant_name="Snajp", context_pack="## Kontextpaket\nSnajp säljer AI-support.", mottaget=mottaget,
            inbjudningar=inbjudningar,
        )
    bakdatera_svaret(storage, thread_id, mottaget)
    return resultat


@pytest.mark.anyio
async def test_outlooks_inbjudan_blir_prospektets_tid_och_vart_ja_bekraftar_motet_med_svaret_pa_inbjudan():
    storage = MemoryStorage()
    _seed_tenant(storage)
    thread_id = await _tradd_med_skickat(storage)
    inbjudningar = await _inkorgens_inbjudningar(storage, "inbjudan_outlook.eml")

    resultat = await _svar_med_inbjudan(storage, thread_id, inbjudningar)

    mote = await storage.aktivt_mote(TENANT, thread_id)
    assert mote["lage"] == "forhandlas", "Inbjudan ensam bekräftar inget: vi har inte tackat ja."
    assert mote["inbjuden_av"] == "prospektet"
    [tid] = await storage.list_motestider(TENANT, str(mote["id"]))
    assert tid["riktning"] == "prospektet" and tid["slag"] == "exakt"
    assert moten.ur_inbjudans_uttryck(tid["uttryck"]) == (OUTLOOK_UID, 0)
    assert moten._som_tid(tid["start_at"]) == datetime(2026, 12, 10, 10, 0, tzinfo=STHLM)
    assert resultat["mote"]["inbjudan"] is True
    assert "mote_forslag" in _handelser(storage, thread_id)

    utkast = await storage.get_pending_outreach_message(TENANT, thread_id)
    assert "torsdag 10 december kl. 10.00–10.45 (svensk tid)" in utkast["body"]
    assert "tackat ja till er kalenderinbjudan" in utkast["body"]
    assert utkast["mote_data"]["svar_pa_inbjudan"] is True
    assert "inbjudan" not in utkast["mote_data"], "Ingen ny inbjudan från värdens kalender ovanpå prospektets."

    provider = _Provider()
    utfall, _ = await _skicka_utkastet(storage, thread_id, provider, nu=UTSKICK)
    assert utfall == "sent", [q["gate_checks"] for q in storage.send_queue[TENANT]]
    [ics] = provider.sent[0]["bilagor"]
    text = ics.innehall.decode("utf-8")
    assert ics.metod == "REPLY" and "METHOD:REPLY" in text
    assert "PARTSTAT=ACCEPTED" in text and "ORGANIZER:mailto:info@nordiskaverktyg.se" in text
    assert "DTSTART:20261210T090000Z" in text
    assert "".join(text.split("\r\n ")).count(OUTLOOK_UID) == 1

    mote = await storage.aktivt_mote(TENANT, thread_id)
    assert mote["lage"] == "bekraftad" and mote["bekraftat_genom"] == "prospektets_inbjudan"
    assert mote["ical_uid"] == OUTLOOK_UID
    assert (await storage.list_prospects(TENANT))[0]["status"] == "meeting"


@pytest.mark.anyio
async def test_gmails_inbjudan_over_sommartidsbytet_och_samma_inbjudan_igen_ger_en_rad():
    storage = MemoryStorage()
    _seed_tenant(storage)
    thread_id = await _tradd_med_skickat(storage)
    inbjudningar = await _inkorgens_inbjudningar(storage, "inbjudan_gmail.eml")
    mottaget = datetime(2027, 3, 20, 11, 15, tzinfo=STHLM)

    await _svar_med_inbjudan(storage, thread_id, inbjudningar, mottaget=mottaget)
    await _svar_med_inbjudan(storage, thread_id, inbjudningar, mottaget=mottaget + timedelta(minutes=5))

    mote = await storage.aktivt_mote(TENANT, thread_id)
    tider = await storage.list_motestider(TENANT, str(mote["id"]))
    assert len(tider) == 1, "Samma inbjudan två gånger är en tid."
    assert moten._som_tid(tider[0]["start_at"]) == datetime(2027, 3, 29, 10, 0, tzinfo=STHLM)
    utkast = await storage.get_pending_outreach_message(TENANT, thread_id)
    assert "måndag 29 mars kl. 10.00–10.30 (svensk tid)" in utkast["body"]


@pytest.mark.anyio
async def test_en_inbjudan_fran_en_annan_arrangor_gar_till_en_manniska_utan_utkast():
    storage = MemoryStorage()
    _seed_tenant(storage)
    thread_id = await _tradd_med_skickat(storage)
    inbjudan = _inbjudan(arrangor="okand@nagonannan.se")

    resultat = await _svar_med_inbjudan(storage, thread_id, [inbjudan])

    assert resultat["mote"]["skal"] == "inbjudan_annan_arrangor"
    assert "kalenderinbjudan" in resultat["eskalerat"] and resultat["handoff"] is True
    mote = await storage.aktivt_mote(TENANT, thread_id)
    assert await storage.list_motestider(TENANT, str(mote["id"])) == []
    vantande = await storage.get_pending_outreach_message(TENANT, thread_id)
    assert not (vantande or {}).get("mote_data"), "Inga egna förslag ovanpå en inbjudan koden inte godtar."


@pytest.mark.anyio
async def test_ett_ja_med_annan_tid_an_inbjudans_bekraftar_inte():
    storage = MemoryStorage()
    _seed_tenant(storage)
    thread_id = await _tradd_med_skickat(storage)
    await _svar_med_inbjudan(storage, thread_id, [_inbjudan()])
    mote = await storage.aktivt_mote(TENANT, thread_id)
    [tid] = await storage.list_motestider(TENANT, str(mote["id"]))
    start = moten._som_tid(tid["start_at"])
    data = {"mote_id": str(mote["id"]), "bekrafta": {
        "tid_id": str(tid["id"]), "start": start.isoformat(), "slut": (start + timedelta(minutes=30)).isoformat(),
    }}
    assert await moten.prova_bekraftelse(storage, TENANT, data, nu=UTSKICK) is None
    data["bekrafta"]["slut"] = moten._som_tid(tid["slut_at"]).isoformat()
    assert (await moten.prova_bekraftelse(storage, TENANT, data, nu=UTSKICK))[4] == "prospektets_inbjudan"


@pytest.mark.anyio
async def test_prospektet_staller_in_sin_inbjudan_och_motet_avbokas():
    storage = MemoryStorage()
    _seed_tenant(storage)
    thread_id = await _tradd_med_skickat(storage)
    await _svar_med_inbjudan(storage, thread_id, [_inbjudan()])
    await _skicka_utkastet(storage, thread_id, _Provider(), nu=UTSKICK)
    assert (await storage.aktivt_mote(TENANT, thread_id))["lage"] == "bekraftad"

    installd = _inbjudan(metod="CANCEL", sekvens=1)
    fel_arrangor = _inbjudan(metod="CANCEL", arrangor="annan@nagonannan.se")
    assert not await moten.ar_installd_inbjudan(storage, TENANT, thread_id, fel_arrangor, "info@nordiskaverktyg.se")
    await _svar_med_inbjudan(storage, thread_id, [installd], klass="negativt")

    assert await storage.aktivt_mote(TENANT, thread_id) is None or (
        (await storage.aktivt_mote(TENANT, thread_id))["lage"] == "avbokad"
    )
    assert "mote_andrat" in _handelser(storage, thread_id)
