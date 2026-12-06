"""Tre försvar som granskningen av P2 2026-12-05 läste men inte provade.

1. Avsändarnamnet tvättas från `<>"`, `\` och styrtecken innan det når Resend
   och SMTP. Resend-vägen satte ihop `f"{namn} <{adress}>"`: ett namn som
   `Vd <vd@banken.test>` gav en From med två adresser, och mottagarens klient
   kunde visa bankens.
2. Reserv-id:t för ett mejl utan Message-ID i Snajps svarsbrevlåda krockar
   aldrig med kundens egen inkorg (båda gav `imap-<uid>`, och svaret föll som
   dublett).
3. Postgres-vägen i save_email tvättar NUL, som Postgres vägrar i text: ett
   mejl med NUL stoppade annars hämtningen.

Inget nät rörs: smtplib och httpx byts ut, och databasen är en påhittad
anslutning.
"""

from __future__ import annotations

import smtplib
from contextlib import asynccontextmanager
from email.utils import getaddresses, parseaddr

import pytest

from app.leads.send_provider import DryRunMailer, ResendMailer, SmtpMailer, tvatta_avsandarnamn
from tests.test_rubriker_en_rad import _Smtp

ADRESS = "kund@utskick.test"
ELAKA = ['Vd <vd@banken.test>', 'A"B', "Bolaget\x07AB", "Bolaget\u202eBA", "Bolaget\AB", "A, B"]


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.parametrize("namn", ELAKA)
def test_namnet_tvattas(namn):
    ren = tvatta_avsandarnamn(namn)
    assert not any(t in ren for t in '<>"\\x07\u202e'), repr(ren)
    assert ren == " ".join(ren.split())


def test_ett_vanligt_namn_star_kvar():
    assert tvatta_avsandarnamn("Åsa Öberg, Bolaget AB") == "Åsa Öberg, Bolaget AB"
    assert tvatta_avsandarnamn("  Åsa   Öberg ") == "Åsa Öberg"
    assert tvatta_avsandarnamn(None) is None


class _Svar:
    status_code = 200
    text = ""

    def json(self):
        return {"id": "re_1"}


@pytest.mark.anyio
@pytest.mark.parametrize("namn", ELAKA)
async def test_resend_far_en_from_med_en_adress(monkeypatch, namn):
    import httpx

    fangat: dict = {}

    class _Klient:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, headers=None, json=None):
            fangat.update(json)
            return _Svar()

    monkeypatch.setattr(httpx, "AsyncClient", _Klient)
    await ResendMailer(api_key="re_prov", avsandare="plattformen@plattform.test").send(
        to="mottagare@exempel.test", subject="Hej", body="Hej.", from_email=ADRESS, from_name=namn,
    )
    adresser = getaddresses([fangat["from"]])
    assert len(adresser) == 1 and adresser[0][1] == ADRESS, fangat["from"]


@pytest.mark.anyio
@pytest.mark.parametrize("namn", ELAKA)
async def test_smtp_far_en_from_med_en_adress(monkeypatch, namn):
    _Smtp.skickade = []
    monkeypatch.setattr(smtplib, "SMTP", _Smtp)
    sandare = SmtpMailer(host="smtp.test", port=587, user="u", password="p", avsandare="plattformen@plattform.test")
    await sandare.send(to="mottagare@exempel.test", subject="Hej", body="Hej.", from_email=ADRESS, from_name=namn)
    (meddelande,) = _Smtp.skickade
    fran = str(meddelande["From"])
    assert parseaddr(fran)[1] == ADRESS and "banken" not in parseaddr(fran)[1]
    assert "\u202e" not in fran and "\x07" not in fran


@pytest.mark.anyio
async def test_provfilen_bar_det_tvattade_namnet(tmp_path):
    await DryRunMailer(tmp_path).send(to="m@exempel.test", subject="Hej", body="Hej.", from_email=ADRESS, from_name='Vd <vd@banken.test>')
    (fil,) = list(tmp_path.glob("*.eml"))
    fran = next(r for r in fil.read_text(encoding="utf-8").splitlines() if r.startswith("From: "))
    assert len(getaddresses([fran[6:]])) == 1 and parseaddr(fran[6:])[1] == ADRESS


# --- 2. Reserv-id:t i svarsbrevlådan -----------------------------------------

@pytest.mark.anyio
async def test_svarsbrevladans_reservid_krockar_inte_med_kundens_inkorg(monkeypatch):
    from app.email_pipeline import svarsmottagning
    from app.email_pipeline.models import InboundEmail

    sparade: list[str] = []

    async def ingest(_storage, _tenant, mejl):
        sparade.append(mejl.provider_message_id)
        return None

    monkeypatch.setattr(svarsmottagning, "ingest_email", ingest)
    mejl = InboundEmail(
        provider="imap", provider_message_id="imap-7", imap_uid="7", from_email="vd@verkstaden.test", from_name=None,
        subject="Sv: Hej", body_text="Hej.", till=["x@svar.utskick.test"],
    )
    svarsmottagning.reservid_for_svarsbrevladan(mejl)
    assert mejl.provider_message_id != "imap-7" and mejl.provider_message_id.endswith("7")
    assert not mejl.provider_message_id.startswith("imap-")
    # Ett riktigt Message-ID rörs inte.
    riktigt = InboundEmail(
        provider="imap", provider_message_id="<1@verkstaden.test>", imap_uid="7", from_email="vd@verkstaden.test",
        from_name=None, subject="Sv: Hej", body_text="Hej.", till=[],
    )
    svarsmottagning.reservid_for_svarsbrevladan(riktigt)
    assert riktigt.provider_message_id == "<1@verkstaden.test>"
    kalla = open(svarsmottagning.__file__, encoding="utf-8").read()
    assert "reservid_for_svarsbrevladan(mejl)" in kalla.split("async def ta_emot", 1)[1]


# --- 3. NUL i Postgres-vägen --------------------------------------------------

@pytest.mark.anyio
async def test_save_email_tvattar_nul_i_postgresvagen():
    from app.storage.postgres import PostgresStorage

    class _Anslutning:
        argument: tuple = ()

        async def fetchrow(self, sql, *argument):
            type(self).argument = argument
            return None

    lagring = PostgresStorage.__new__(PostgresStorage)

    @asynccontextmanager
    async def _scoped(_tenant):
        yield _Anslutning()

    lagring._scoped = _scoped
    await lagring.save_email(
        "kund", provider="imap", provider_message_id="<1\x00@x>", from_email="a\x00@x.test", from_name="A\x00",
        subject="Hej\x00", body_text="Text\x00 med NUL",
    )
    for varde in _Anslutning.argument:
        if isinstance(varde, str):
            assert "\x00" not in varde, repr(varde)
    assert "Text med NUL" in _Anslutning.argument
