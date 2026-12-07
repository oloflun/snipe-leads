"""P3 steg 3: List-Unsubscribe och List-Unsubscribe-Post (RFC 8058).

Varje utskick till ett lead bär fotens avregistreringslänk. Mejlprogrammens
egen "Avregistrera"-knapp kräver dessutom huvudena, och klicket går då som
POST till `/api/avregistrera/<kod>` utan bekräftelse.

Granskningen 2026-12-06 (M1): huvudena byggdes förut ur länken i textdelen,
av varje sändare. Provmejlet och kopian av leadets svar går till KUNDEN men
bär leadets fot, så kunden fick "Avregistrera" med leadets kod och kunde
avregistrera leadet med ett klick. Nu sätts huvudena bara av sändvägen till
leadet (scheduler._behandla_post), ur `publik_bas_url` och koden för samma
mottagare. Sändarna läser aldrig texten. I provmejlet och kopian byts fotens
länk mot provlänken (`/a/prov`), som aldrig avregistrerar någon.

Ingen rad här öppnar en socket: smtplib och httpx är fejkade.
"""

from __future__ import annotations

import smtplib
import uuid

import pytest

from app.leads.send_provider import DryRunMailer, ResendMailer, SmtpMailer, avregistreringshuvuden
from app.leads import utskicksfot

KOD = "abcdefghijklmnop"
FOT = (
    "Hej Anna,\n\nEtt kort erbjudande.\n\n--\nSnajp AB, org.nr 559000-0000\n"
    f"Vill du inte få fler mejl från oss? Klicka här: https://snajp.se/a/{KOD}"
)
HUVUDEN = {
    "List-Unsubscribe": f"<https://snajp.se/api/avregistrera/{KOD}>",
    "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
}


@pytest.fixture
def anyio_backend():
    return "asyncio"


# -- Huvudena ur inställningen och koden ------------------------------------


def test_huvudena_ur_den_publika_adressen_och_koden():
    assert avregistreringshuvuden("https://snajp.se", KOD) == HUVUDEN
    assert avregistreringshuvuden("https://snajp.se/", KOD) == HUVUDEN


def test_en_gammal_kod_ger_samma_form():
    gammal = "0123456789abcdef" * 2
    assert avregistreringshuvuden("https://web.example", gammal)["List-Unsubscribe"] == (
        f"<https://web.example/api/avregistrera/{gammal}>"
    )


@pytest.mark.parametrize(
    ("bas", "kod"),
    [
        ("http://snajp.se", KOD),  # RFC 8058 kräver https
        ("", KOD),
        ("https://snajp.se", ""),
        ("https://snajp.se", "inte-en-kod"),
        ("snajp.se", KOD),
    ],
)
def test_inga_huvuden_utan_https_eller_giltig_kod(bas, kod):
    assert avregistreringshuvuden(bas, kod) == {}


def test_huvudet_tar_aldrig_vardens_form_ur_texten():
    """Förut styrde en länk av rätt form på en främmande värd sist i texten
    huvudet (granskningens småsak). Nu finns ingen text att läsa."""
    assert avregistreringshuvuden("https://snajp.se", KOD)["List-Unsubscribe"].startswith("<https://snajp.se/")


# -- Sändarna läser aldrig texten --------------------------------------------


@pytest.mark.anyio
async def test_torrkorningen_lagger_inga_huvuden_ur_texten(tmp_path):
    await DryRunMailer(tmp_path).send(to="anna@exempel.se", subject="Hej", body=FOT, from_email="hej@kund.se")
    assert "List-Unsubscribe" not in next(tmp_path.glob("*.eml")).read_text(encoding="utf-8")


@pytest.mark.anyio
async def test_torrkorningen_skriver_anroparens_huvuden(tmp_path):
    await DryRunMailer(tmp_path).send(
        to="anna@exempel.se", subject="Hej", body=FOT, from_email="hej@kund.se", headers=dict(HUVUDEN)
    )
    innehall = next(tmp_path.glob("*.eml")).read_text(encoding="utf-8")
    assert f"List-Unsubscribe: {HUVUDEN['List-Unsubscribe']}" in innehall
    assert "List-Unsubscribe-Post: List-Unsubscribe=One-Click" in innehall


class _FejkServer:
    skickade: list = []

    def __init__(self, *a, **k):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def starttls(self):
        pass

    def login(self, *a):
        pass

    def send_message(self, meddelande):
        _FejkServer.skickade.append(meddelande)


@pytest.mark.anyio
async def test_smtp_skickar_anroparens_huvuden_men_laser_inte_texten(monkeypatch):
    _FejkServer.skickade = []
    monkeypatch.setattr(smtplib, "SMTP", _FejkServer)
    monkeypatch.setattr(smtplib, "SMTP_SSL", _FejkServer)
    mailer = SmtpMailer(host="smtp.example.com", port=587, user="u", password="p", avsandare="hej@snajp.se")
    await mailer.send(to="kund@kund.se", subject="Prov", body=FOT, from_email="hej@kund.se")
    assert _FejkServer.skickade[0]["List-Unsubscribe"] is None
    await mailer.send(
        to="anna@exempel.se", subject="Hej", body=FOT, from_email="hej@kund.se",
        headers={"In-Reply-To": "<a@b>", **HUVUDEN},
    )
    meddelande = _FejkServer.skickade[1]
    assert meddelande["List-Unsubscribe"] == HUVUDEN["List-Unsubscribe"]
    assert meddelande["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    assert meddelande["In-Reply-To"] == "<a@b>"


@pytest.mark.anyio
async def test_resend_laser_inte_texten(monkeypatch):
    anrop: list[dict] = []

    class _Svar:
        status_code, text = 200, "{}"

        def json(self):
            return {"id": "resend-1"}

    class _Klient:
        def __init__(self, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, headers=None, json=None):
            anrop.append(json)
            return _Svar()

    import httpx

    monkeypatch.setattr(httpx, "AsyncClient", _Klient)
    mailer = ResendMailer(api_key="test", avsandare="hej@snajp.se")
    await mailer.send(to="kund@kund.se", subject="Prov", body=FOT, from_email="hej@kund.se")
    assert "List-Unsubscribe" not in (anrop[0].get("headers") or {})
    await mailer.send(to="anna@exempel.se", subject="Hej", body=FOT, from_email="hej@kund.se", headers=dict(HUVUDEN))
    assert anrop[1]["headers"] == HUVUDEN


# -- Utskicket till leadet bär huvudena ---------------------------------------


class _Huvudsamlare:
    def __init__(self):
        self.sent: list[dict] = []

    async def send(self, *, to: str, subject: str, body: str, headers: dict | None = None) -> None:
        self.sent.append({"to": to, "headers": headers, "body": body})


@pytest.mark.anyio
async def test_utskicket_till_leadet_bar_huvudena_med_mottagarens_kod(monkeypatch):
    from app.config import get_settings
    from app.leads.scheduler import process_due_item
    from app.storage.memory import MemoryStorage
    from tests.leads.test_scheduler import TENANT, WITHIN_WINDOW_UTC, _seed

    monkeypatch.setattr(get_settings(), "publik_bas_url", "https://snajp.test")
    storage = MemoryStorage()
    item_id, thread_id, _ = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC)
    provider = _Huvudsamlare()

    utfall = await process_due_item(storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider, now=WITHIN_WINDOW_UTC)

    assert utfall == "sent"
    kod = await storage.avregistreringstoken(TENANT, email="info@example.se")
    assert provider.sent[0]["to"] == "info@example.se"
    assert provider.sent[0]["headers"] == {
        "List-Unsubscribe": f"<https://snajp.test/api/avregistrera/{kod}>",
        "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
    }


@pytest.mark.anyio
async def test_utskicket_utan_publik_https_adress_bar_inga_huvuden(monkeypatch):
    from app.config import get_settings
    from app.leads.scheduler import process_due_item
    from app.storage.memory import MemoryStorage
    from tests.leads.test_scheduler import TENANT, WITHIN_WINDOW_UTC, _seed

    monkeypatch.setattr(get_settings(), "publik_bas_url", "")
    storage = MemoryStorage()
    item_id, thread_id, _ = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC)
    provider = _Huvudsamlare()
    assert await process_due_item(storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider, now=WITHIN_WINDOW_UTC) == "sent"
    assert provider.sent[0]["headers"] is None


# -- Mejl till kunden bär aldrig huvudena eller leadets kod ----------------------


class _LevererandeTorrkorning:
    """DryRunMailer som levererar, så att vägarna som kräver en riktig sändare går igenom."""

    levererar = True

    def __init__(self, tmp):
        self.inner = DryRunMailer(tmp)

    async def send(self, *, to, subject, body, html=None, from_email=None, from_name=None,
                   reply_to=None, tags=None, headers=None, idempotensnyckel=None):
        await self.inner.send(to=to, subject=subject, body=body, html=html, from_email=from_email,
                              from_name=from_name, reply_to=reply_to, headers=headers)


def _eml(tmp_path) -> str:
    return next(tmp_path.glob("*.eml")).read_text(encoding="utf-8")


def _utan_leadets_kod(eml: str) -> None:
    assert "List-Unsubscribe" not in eml
    assert KOD not in eml


@pytest.mark.anyio
async def test_provmejlet_till_kunden_bar_provlanken_och_inga_huvuden(tmp_path, monkeypatch):
    from app.config import get_settings
    from app.leads import provmejl
    import app.leads.scheduler as sch
    from app.storage.memory import MemoryStorage

    monkeypatch.setattr(get_settings(), "publik_bas_url", "https://snajp.se")
    storage = MemoryStorage()
    tenant = "tenant-prov"
    thread_id, message_id, item_id = (str(uuid.uuid4()) for _ in range(3))
    storage.outreach_threads.setdefault(tenant, {})[thread_id] = {
        "id": thread_id, "language_state": "sv", "prospect_email": "anna@lead.se"}
    storage.outreach_messages.setdefault(tenant, []).append(
        {"id": message_id, "thread_id": thread_id, "direction": "outbound", "sent_at": None,
         "body": FOT, "subject": "Hej"})
    storage.send_queue.setdefault(tenant, []).append(
        {"id": item_id, "thread_id": thread_id, "status": "queued", "gate_checks": {}})

    async def _tillatna(*a, **k):
        return {"kund@kund.se"}

    async def _identitet(*a, **k):
        return {"from_email": "hej@kund.se"}

    monkeypatch.setattr(provmejl, "tillatna_mottagare", _tillatna)
    monkeypatch.setattr(sch, "_avsandaridentitet", _identitet)

    svar = await provmejl.skicka_provmejl(
        storage, tenant, _LevererandeTorrkorning(tmp_path), till="kund@kund.se", queue_item_id=item_id
    )
    eml = _eml(tmp_path)
    assert "To: kund@kund.se" in eml
    _utan_leadets_kod(eml)
    assert "https://snajp.se/a/prov" in eml
    assert svar["saknar_fot"] is False


@pytest.mark.anyio
async def test_kopian_av_leadets_svar_bar_provlanken_och_inga_huvuden(tmp_path, monkeypatch):
    from app.config import get_settings
    from app.email_pipeline import svarsmottagning
    from app.email_pipeline.models import InboundEmail
    from app.storage.memory import MemoryStorage

    monkeypatch.setattr(get_settings(), "publik_bas_url", "https://snajp.se")
    mejl = InboundEmail(
        provider="imap", provider_message_id="x", from_email="anna@lead.se", from_name="Anna",
        subject="Re: Hej", body_text="Intressant, ring mig.\n\n> " + FOT.replace("\n", "\n> "),
    )
    assert await svarsmottagning._skicka_vidare(MemoryStorage(), "t1", mejl, DryRunMailer(tmp_path), till="saljare@kund.se")
    eml = _eml(tmp_path)
    assert "To: saljare@kund.se" in eml
    _utan_leadets_kod(eml)
    assert "https://snajp.se/a/prov" in eml


@pytest.mark.anyio
async def test_kundnotisen_far_inga_huvuden_aven_med_en_lank_i_texten(tmp_path):
    from app.notifications import kundnotis

    notis = kundnotis.Kundnotis(amne="[Snajp] Nytt svar", text=FOT)
    await kundnotis._skicka(DryRunMailer(tmp_path), "kund@kund.se", notis, "svar")
    assert "List-Unsubscribe" not in _eml(tmp_path)


@pytest.mark.anyio
async def test_supportsvaret_far_inga_huvuden_aven_med_en_lank_i_texten(tmp_path):
    from app.email_pipeline.sender import skicka_supportsvar

    await skicka_supportsvar(
        {"from_email": "kund@kund.se", "subject": "Fråga", "provider": "imap"},
        content=FOT, provider=_LevererandeTorrkorning(tmp_path),
    )
    assert "List-Unsubscribe" not in _eml(tmp_path)


# -- Provlänken ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "vantat"),
    [
        (f"Klicka här: https://snajp.se/a/{KOD}", "Klicka här: https://snajp.se/a/prov"),
        (f"Click here: https://snajp.se/a/{KOD}?l=en", "Click here: https://snajp.se/a/prov?l=en"),
        ("Avregistrera: https://web.example/avregistrera/" + "0123456789abcdef" * 2, "Avregistrera: https://snajp.se/a/prov"),
        (f"> > https://annan.example/a/{KOD}.", "> > https://snajp.se/a/prov."),
        ("Läs https://snajp.se/a/kort och https://snajp.se/prova/abcdefghijklmnop", None),
    ],
)
def test_provlanken_ersatter_varje_avregistreringslank(text, vantat):
    assert utskicksfot.med_provlank(text, "https://snajp.se") == (vantat if vantat is not None else text)


def test_provlanken_utan_publik_adress_behaller_lankens_vard():
    assert utskicksfot.med_provlank(f"x https://snajp.se/a/{KOD}", "") == "x https://snajp.se/a/prov"
