"""Varje rubrik i ett utgående mejl är en rad (granskningen av P2 2026-12-05,
fynd 6, prov test_04).

Kopian till kunden bar svarets ämne oförändrat. Ett långt ämne som mejlklienten
vikt över två rader läses med radbrytningen kvar; SMTP-sändaren vägrade bygga
mejlet, `_skicka_vidare` svalde felet och kopian gick aldrig ut. Ett ämne med
kodad radbrytning följd av "Bcc: ..." lämnades ordagrant till sändaren, och
Resend-vägen fick det i JSON utan prövning.

Försvaret sitter på båda ställena: kopian viker allt blanktecken till ett
mellanslag före klippningen, och sändarnas lager vägrar CR/LF (och NUL) i
varje rubrik innan något når nätet. Inget nät rörs: smtplib och httpx byts ut.
"""

from __future__ import annotations

import smtplib

import pytest

from app.email_pipeline import svarsmottagning
from app.email_pipeline.models import InboundEmail
from app.leads.send_provider import DryRunMailer, ResendMailer, SmtpMailer


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _inkommet(amne: str, namn: str = "Vera") -> InboundEmail:
    return InboundEmail(
        provider="imap", provider_message_id="<1@verkstaden.test>", from_email="vd@verkstaden.test", from_name=namn,
        subject=amne, body_text="Hej.", till=["abcdefghijklmnop@svar.utskick.test"],
    )


@pytest.mark.parametrize("amne", [
    "Sv: En ganska lang amnesrad om vad vi kan gora\r\n under varen 2027",
    "Sv: Hej\r\nBcc: offer@annan.test",
    "Sv: Hej\nBcc: offer@annan.test",
    "Sv:\tHej där\x0bigen",
])
def test_kopians_amne_ar_en_rad(amne):
    rubrik, text = svarsmottagning.bygg_kopia(_inkommet(amne, namn="Vera\r\nBcc: x@annan.test"))
    for tecken in ("\r", "\n", "\t", " ", "\x0b"):
        assert tecken not in rubrik, repr(rubrik)
    assert "  " not in rubrik
    # Raden "Ämne / Subject" i texten är också en rad.
    amnesrad = next(r for r in text.split("\n") if r.startswith("Ämne / Subject:"))
    assert "\r" not in amnesrad and amnesrad == " ".join(amnesrad.split())


def test_klippningen_sker_efter_vikningen():
    rubrik, _ = svarsmottagning.bygg_kopia(_inkommet("Sv:" + "\r\n " * 100 + "x" * 200))
    # Hundra vikta rader blir ett mellanslag var, inte hundra tecken av ämnets 150.
    assert "x" * 140 in rubrik


class _Smtp:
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
        type(self).skickade.append(meddelande)


class _Lagring:
    async def spegel_info(self):
        return None


@pytest.mark.anyio
async def test_kopian_gar_ut_over_smtp_fast_amnet_ar_vikt(monkeypatch):
    _Smtp.skickade = []
    monkeypatch.setattr(smtplib, "SMTP", _Smtp)
    sandare = SmtpMailer(host="smtp.test", port=587, user="u", password="p", avsandare="plattformen@plattform.test")
    gick = await svarsmottagning._skicka_vidare(
        _Lagring(), "kund", _inkommet("Sv: En lang rad\r\n om varen"), sandare, till="agare@exempel.test"
    )
    assert gick and _Smtp.skickade


_RUBRIKER = [
    {"subject": "Hej\r\nBcc: offer@annan.test"},
    {"subject": "Hej\nBcc: offer@annan.test"},
    {"subject": "Hej\x00"},
    {"from_name": "Vera\r\nBcc: offer@annan.test"},
    {"reply_to": "svar@exempel.test\r\nBcc: offer@annan.test"},
    {"from_email": "a@exempel.test\nBcc: offer@annan.test"},
    {"headers": {"In-Reply-To": "<1@x>\r\nBcc: offer@annan.test"}},
    {"headers": {"X-Rad\r\nBcc": "x"}},
]


@pytest.mark.anyio
@pytest.mark.parametrize("rubrik", _RUBRIKER)
async def test_resend_vagrar_radbrytning_i_varje_rubrik(monkeypatch, rubrik):
    import httpx

    def inget_nat(*a, **k):
        raise AssertionError("nätet nåddes")

    monkeypatch.setattr(httpx, "AsyncClient", inget_nat)
    sandare = ResendMailer(api_key="re_prov", avsandare="plattformen@plattform.test")
    argument = {"to": "mottagare@exempel.test", "subject": "Hej", "body": "Hej.", **rubrik}
    with pytest.raises(ValueError, match="radbrytning"):
        await sandare.send(**argument)


@pytest.mark.anyio
@pytest.mark.parametrize("rubrik", _RUBRIKER)
async def test_smtp_vagrar_radbrytning_i_varje_rubrik(monkeypatch, rubrik):
    _Smtp.skickade = []
    monkeypatch.setattr(smtplib, "SMTP", _Smtp)
    sandare = SmtpMailer(host="smtp.test", port=587, user="u", password="p", avsandare="plattformen@plattform.test")
    argument = {"to": "mottagare@exempel.test", "subject": "Hej", "body": "Hej.", **rubrik}
    with pytest.raises(ValueError, match="radbrytning"):
        await sandare.send(**argument)
    assert not _Smtp.skickade


@pytest.mark.anyio
@pytest.mark.parametrize("rubrik", _RUBRIKER)
async def test_provfilen_vagrar_radbrytning_i_varje_rubrik(tmp_path, rubrik):
    argument = {"to": "mottagare@exempel.test", "subject": "Hej", "body": "Hej.", **rubrik}
    with pytest.raises(ValueError, match="radbrytning"):
        await DryRunMailer(tmp_path).send(**argument)
    assert not list(tmp_path.iterdir())


@pytest.mark.anyio
async def test_en_vanlig_rubrik_gar_igenom(monkeypatch):
    _Smtp.skickade = []
    monkeypatch.setattr(smtplib, "SMTP", _Smtp)
    sandare = SmtpMailer(host="smtp.test", port=587, user="u", password="p", avsandare="plattformen@plattform.test")
    await sandare.send(
        to="mottagare@exempel.test", subject="Sv: Hej – åäö", body="Hej.\r\nRad två.", from_name="Åsa Öberg",
        reply_to="svar@exempel.test", headers={"In-Reply-To": "<1@x>"},
    )
    assert len(_Smtp.skickade) == 1
