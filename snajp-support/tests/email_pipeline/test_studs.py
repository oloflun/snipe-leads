"""Studsar på utskick genom kundens egen inkorg räknas i leveransstoppet
(email_pipeline/studs.py, handoffen 2026-12-12 "Öppet för agenten").

Förut nådde bara Resends webhook `outreach_messages.leverans`. Ett utskick
genom kundens Gmail studsade tillbaka till inkorgen som ett mejl från
mailer-daemon, lästes som nyhetsbrev, och adressen kontaktades igen."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.email_pipeline import poller
from app.email_pipeline.connectors import imap
from app.email_pipeline.studs import Studs, las_studs, registrera_studs
from app.leads.send_guard import STUDS_MIN_UNDERLAG, Leveransutfall, _leveransstopp
from app.storage.memory import MemoryStorage

pytestmark = pytest.mark.anyio

INKORG = "anna@kundbolaget.se"
LEAD = "info@prospektet.se"


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _rapport(
    *,
    mottagare: str = "Lead <Info@Prospektet.se>",
    action: str = "failed",
    status: str = "5.1.1",
    original: str = "<utskick-1@kundbolaget.se>",
    kopia: str = "text/rfc822-headers",
    report_type: str = "delivery-status",
) -> bytes:
    if kopia == "message/rfc822":
        bifogat = (
            "Content-Type: message/rfc822\r\n\r\n"
            f"Message-ID: {original}\r\nFrom: {INKORG}\r\nSubject: Hej\r\n\r\nText.\r\n"
        )
    else:
        bifogat = f"Content-Type: text/rfc822-headers\r\n\r\nMessage-ID: {original}\r\nSubject: Hej\r\n"
    return (
        "From: Mail Delivery Subsystem <mailer-daemon@googlemail.com>\r\n"
        f"To: {INKORG}\r\n"
        "Subject: Delivery Status Notification (Failure)\r\n"
        "Message-ID: <dsn-1@mx.google.com>\r\n"
        "MIME-Version: 1.0\r\n"
        f'Content-Type: multipart/report; boundary="GRANS"; report-type={report_type}\r\n\r\n'
        "--GRANS\r\nContent-Type: text/plain\r\n\r\nAdressen hittades inte.\r\n"
        "--GRANS\r\nContent-Type: message/delivery-status\r\n\r\n"
        "Reporting-MTA: dns; googlemail.com\r\n\r\n"
        f"Final-Recipient: rfc822; {mottagare}\r\nAction: {action}\r\nStatus: {status}\r\n\r\n"
        f"--GRANS\r\n{bifogat}"
        "--GRANS--\r\n"
    ).encode()


def _las(ra: bytes):
    return imap._las_meddelande([(b"1 (FLAGS () BODY[] {1}", ra)], b"1")


# -- Tolkningen ----------------------------------------------------------------


def test_permanent_studs_ger_mottagaren_och_originalets_id():
    mejl = _las(_rapport())
    assert mejl.studs == Studs(mottagare=(LEAD,), original_id="<utskick-1@kundbolaget.se>")


def test_originalets_id_ur_bifogad_kopia():
    assert _las(_rapport(kopia="message/rfc822")).studs.original_id == "<utskick-1@kundbolaget.se>"


@pytest.mark.parametrize(
    ("action", "status"),
    [("delayed", "4.2.2"), ("failed", "4.4.7"), ("delivered", "2.0.0")],
)
def test_tillfallig_eller_levererad_ar_ingen_studs(action, status):
    assert _las(_rapport(action=action, status=status)).studs is None


def test_vanligt_mejl_och_annan_rapport_ar_ingen_studs():
    vanligt = f"From: {LEAD}\r\nTo: {INKORG}\r\nSubject: Svar\r\n\r\nTack!\r\n".encode()
    assert _las(vanligt).studs is None
    # Läskvitton (MDN) är också multipart/report, men inte en studs.
    assert _las(_rapport(report_type="disposition-notification")).studs is None


def test_vidarebefordrad_rapport_ar_ingen_studs():
    """En kollega som vidarebefordrar en studs har inte fått en studs själv."""
    inre = _rapport().decode()
    ra = (
        f"From: kollega@kundbolaget.se\r\nTo: {INKORG}\r\nSubject: Fwd: studs\r\nMIME-Version: 1.0\r\n"
        'Content-Type: multipart/mixed; boundary="YTTRE"\r\n\r\n'
        "--YTTRE\r\nContent-Type: text/plain\r\n\r\nKolla den här.\r\n"
        f"--YTTRE\r\nContent-Type: message/rfc822\r\n\r\n{inre}\r\n--YTTRE--\r\n"
    ).encode()
    assert _las(ra).studs is None


def test_trasig_rapport_faller_inte_lasningen():
    ra = (
        f"From: mailer-daemon@x.se\r\nTo: {INKORG}\r\nMIME-Version: 1.0\r\n"
        "Content-Type: multipart/report; report-type=delivery-status\r\n\r\ningen grans\r\n"
    ).encode()
    assert _las(ra).studs is None


# -- Knytningen till utskicket -------------------------------------------------


def _trad(storage: MemoryStorage, tenant: str, *, mottagare: str = LEAD) -> str:
    tid = str(uuid.uuid4())
    storage.outreach_threads.setdefault(tenant, {})[tid] = {"id": tid, "prospect_email": mottagare}
    return tid


def _utskick(
    storage: MemoryStorage, tenant: str, trad: str, *, fran: str = INKORG,
    leverantor_id: str | None = None, dagar_sedan: float = 1,
) -> str:
    mid = str(uuid.uuid4())
    storage.outreach_messages.setdefault(tenant, []).append({
        "id": mid, "tenant_id": tenant, "thread_id": trad, "direction": "outbound",
        "body": "x", "subject": "y", "fran_adress": fran, "leverantor_id": leverantor_id,
        "sent_at": datetime.now(timezone.utc) - timedelta(days=dagar_sedan),
    })
    return mid


def _leverans(storage: MemoryStorage, tenant: str, mid: str):
    return next(m for m in storage.outreach_messages[tenant] if m["id"] == mid).get("leverans")


async def test_studs_markerar_utskicket_och_sparrar_adressen():
    storage, tenant = MemoryStorage(), "t-1"
    mid = _utskick(storage, tenant, _trad(storage, tenant))

    antal = await registrera_studs(storage, tenant, inkorgsadress="Anna@Kundbolaget.se", studs=Studs((LEAD,)))

    assert antal == 1
    assert _leverans(storage, tenant, mid) == "studs"
    assert LEAD in await storage.list_suppressions(tenant)
    assert await storage.leveransutfall(tenant) == {"skickade": 1, "studsade": 1, "klagomal": 0}


async def test_kundens_eget_mejl_som_studsar_rors_inte():
    """Ingen tråd till adressen: det var kundens eget mejl, inte Iris."""
    storage, tenant = MemoryStorage(), "t-1"
    mid = _utskick(storage, tenant, _trad(storage, tenant))

    assert await registrera_studs(storage, tenant, inkorgsadress=INKORG, studs=Studs(("vem@annan.se",))) == 0

    assert _leverans(storage, tenant, mid) is None
    assert not await storage.list_suppressions(tenant)


async def test_utskick_fran_en_annan_adress_rors_inte():
    """Ett utskick från Snajp-adressen studsar till Resend, inte till inkorgen:
    där räknar webhooken det redan, och det ska inte räknas två gånger."""
    storage, tenant = MemoryStorage(), "t-1"
    mid = _utskick(storage, tenant, _trad(storage, tenant), fran="kundbolaget@viasnajp.se")

    assert await registrera_studs(storage, tenant, inkorgsadress=INKORG, studs=Studs((LEAD,))) == 0
    assert _leverans(storage, tenant, mid) is None


async def test_gammalt_utskick_rors_inte():
    storage, tenant = MemoryStorage(), "t-1"
    mid = _utskick(storage, tenant, _trad(storage, tenant), dagar_sedan=45)

    assert await registrera_studs(storage, tenant, inkorgsadress=INKORG, studs=Studs((LEAD,))) == 0
    assert _leverans(storage, tenant, mid) is None


async def test_originalets_id_valjer_utskicket_framfor_det_senaste():
    storage, tenant = MemoryStorage(), "t-1"
    trad = _trad(storage, tenant)
    forsta = _utskick(storage, tenant, trad, leverantor_id="<utskick-1@kundbolaget.se>", dagar_sedan=5)
    senaste = _utskick(storage, tenant, trad, leverantor_id="<utskick-2@kundbolaget.se>", dagar_sedan=1)

    await registrera_studs(
        storage, tenant, inkorgsadress=INKORG, studs=Studs((LEAD,), original_id="<utskick-1@kundbolaget.se>")
    )

    assert _leverans(storage, tenant, forsta) == "studs"
    assert _leverans(storage, tenant, senaste) is None


async def test_utan_traffat_id_tas_det_senaste():
    """Gmail API byter Message-ID, och `leverantor_id` är Gmails eget id."""
    storage, tenant = MemoryStorage(), "t-1"
    trad = _trad(storage, tenant)
    aldre = _utskick(storage, tenant, trad, leverantor_id="18c1f0a", dagar_sedan=5)
    senaste = _utskick(storage, tenant, trad, leverantor_id="18c1f0b", dagar_sedan=1)

    await registrera_studs(
        storage, tenant, inkorgsadress=INKORG, studs=Studs((LEAD,), original_id="<CAx@mail.gmail.com>")
    )

    assert _leverans(storage, tenant, senaste) == "studs"
    assert _leverans(storage, tenant, aldre) is None


async def test_klagomal_skrivs_inte_over():
    storage, tenant = MemoryStorage(), "t-1"
    mid = _utskick(storage, tenant, _trad(storage, tenant))
    await storage.markera_leverans(tenant, mid, utfall="klagomal", at=datetime.now(timezone.utc))

    await registrera_studs(storage, tenant, inkorgsadress=INKORG, studs=Studs((LEAD,)))

    assert _leverans(storage, tenant, mid) == "klagomal"


async def test_studsarna_ur_inkorgen_pausar_utskicken():
    """Hela vägen till regel 5e: nog många studsar genom inkorgen ger stopp."""
    storage, tenant = MemoryStorage(), "t-1"
    for i in range(STUDS_MIN_UNDERLAG):
        _utskick(storage, tenant, _trad(storage, tenant, mottagare=f"info@bolag{i}.se"))
    for i in range(3):
        await registrera_studs(storage, tenant, inkorgsadress=INKORG, studs=Studs((f"info@bolag{i}.se",)))

    stopp = _leveransstopp(Leveransutfall(**await storage.leveransutfall(tenant)))

    assert stopp is not None and "studsade" in stopp[0]


# -- Synken --------------------------------------------------------------------


async def test_synken_registrerar_studsen(monkeypatch):
    storage = MemoryStorage()
    tenant = (await storage.create_tenant(slug="nordlys-handel", name="Nordlys"))["id"]
    monkeypatch.setenv("IMAP_PASSWORD_NORDLYS_HANDEL", "pw")
    mid = _utskick(storage, tenant, _trad(storage, tenant))
    rapport = _las(_rapport())
    rapport.imap_uid = "7"

    async def hamta(*args, **kwargs):
        return [rapport], None

    async def markera(*args, **kwargs):
        return None

    monkeypatch.setattr(poller.imap, "fetch_new", hamta)
    monkeypatch.setattr(poller.imap, "mark_seen", markera)

    resultat = await poller.sync_mailbox(
        storage, tenant, "nordlys-handel",
        {"id": "mb-1", "address": INKORG, "provider": "gmail", "imap_host": "imap.gmail.com",
         "status": "active", "secret_enc": None},
        bearbeta=False,
    )

    assert resultat["error"] is None
    assert _leverans(storage, tenant, mid) == "studs"
    assert LEAD in await storage.list_suppressions(tenant)


async def test_ett_fel_i_knytningen_faller_inte_synken(monkeypatch):
    storage = MemoryStorage()
    tenant = (await storage.create_tenant(slug="nordlys-handel", name="Nordlys"))["id"]
    monkeypatch.setenv("IMAP_PASSWORD_NORDLYS_HANDEL", "pw")
    rapport = _las(_rapport())
    rapport.imap_uid = "7"

    async def hamta(*args, **kwargs):
        return [rapport], None

    async def markera(*args, **kwargs):
        return None

    async def trasig(*args, **kwargs):
        raise RuntimeError("databasen borta")

    monkeypatch.setattr(poller.imap, "fetch_new", hamta)
    monkeypatch.setattr(poller.imap, "mark_seen", markera)
    monkeypatch.setattr(storage, "utskick_for_studs", trasig)

    resultat = await poller.sync_mailbox(
        storage, tenant, "nordlys-handel",
        {"id": "mb-1", "address": INKORG, "provider": "gmail", "imap_host": "imap.gmail.com",
         "status": "active", "secret_enc": None},
        bearbeta=False,
    )

    assert resultat["fetched"] == 1
    assert resultat["error"] is None
