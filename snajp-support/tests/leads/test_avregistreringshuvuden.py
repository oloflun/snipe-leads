"""P3 steg 3: List-Unsubscribe och List-Unsubscribe-Post (RFC 8058).

Varje kundutskick bär fotens avregistreringslänk. Mejlprogrammens egen
"Avregistrera"-knapp kräver dessutom huvudena, och klicket går då som POST
till `/api/avregistrera/<kod>` utan bekräftelse. Huvudena byggs ur länken i
textdelen, så att ett mejl utan fot (supportsvar, notiser) aldrig får dem.
Ingen rad här öppnar en socket: smtplib och httpx är fejkade.
"""

from __future__ import annotations

import smtplib

import pytest

from app.leads.send_provider import DryRunMailer, ResendMailer, SmtpMailer, avregistreringshuvuden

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


def test_huvudena_ur_den_nya_lanken():
    assert avregistreringshuvuden(FOT) == HUVUDEN


def test_huvudena_ur_en_gammal_lank_i_ett_mejl_som_redan_gatt_ut():
    gammal = "0123456789abcdef" * 2
    text = f"Hej\n\n--\nAvregistrera dig: https://web.example/avregistrera/{gammal}"
    assert avregistreringshuvuden(text) == {
        "List-Unsubscribe": f"<https://web.example/api/avregistrera/{gammal}>",
        "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
    }


def test_engelska_raden_ger_samma_huvuden():
    text = f"Hi,\n\n--\nDon't want more emails from us? Click here: https://snajp.se/a/{KOD}"
    assert avregistreringshuvuden(text) == HUVUDEN


@pytest.mark.parametrize(
    "text",
    [
        "Tack för ditt mejl, vi återkommer i morgon.",
        "Läs mer på https://snajp.se/a/kort",
        "Läs mer på https://snajp.se/artiklar/abcdefghijklmnop",
        "Prova här: https://snajp.se/prova/abcdefghijklmnop",
        "",
    ],
)
def test_inga_huvuden_utan_avregistreringslank(text):
    assert avregistreringshuvuden(text) == {}


@pytest.mark.anyio
async def test_torrkorningen_skriver_huvudena(tmp_path):
    await DryRunMailer(tmp_path).send(to="anna@exempel.se", subject="Hej", body=FOT, from_email="hej@kund.se")
    innehall = next(tmp_path.glob("*.eml")).read_text(encoding="utf-8")
    assert f"List-Unsubscribe: {HUVUDEN['List-Unsubscribe']}" in innehall
    assert "List-Unsubscribe-Post: List-Unsubscribe=One-Click" in innehall


@pytest.mark.anyio
async def test_torrkorningen_utan_fot_har_inga_huvuden(tmp_path):
    await DryRunMailer(tmp_path).send(to="anna@exempel.se", subject="Re: fråga", body="Tack, vi återkommer.")
    assert "List-Unsubscribe" not in next(tmp_path.glob("*.eml")).read_text(encoding="utf-8")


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
async def test_smtp_skickar_huvudena_och_behaller_tradningen(monkeypatch):
    _FejkServer.skickade = []
    monkeypatch.setattr(smtplib, "SMTP", _FejkServer)
    monkeypatch.setattr(smtplib, "SMTP_SSL", _FejkServer)
    mailer = SmtpMailer(host="smtp.example.com", port=587, user="u", password="p", avsandare="hej@snajp.se")
    await mailer.send(
        to="anna@exempel.se", subject="Hej", body=FOT, from_email="hej@kund.se",
        headers={"In-Reply-To": "<a@b>"},
    )
    meddelande = _FejkServer.skickade[0]
    assert meddelande["List-Unsubscribe"] == HUVUDEN["List-Unsubscribe"]
    assert meddelande["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    assert meddelande["In-Reply-To"] == "<a@b>"


@pytest.mark.anyio
async def test_resend_skickar_huvudena(monkeypatch):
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
    await ResendMailer(api_key="test", avsandare="hej@snajp.se").send(
        to="anna@exempel.se", subject="Hej", body=FOT, from_email="hej@kund.se"
    )
    assert anrop[0]["headers"] == HUVUDEN


@pytest.mark.anyio
async def test_anroparens_eget_huvud_skrivs_inte_over(tmp_path):
    egen = {"List-Unsubscribe": "<mailto:sluta@kund.se>"}
    await DryRunMailer(tmp_path).send(to="anna@exempel.se", subject="Hej", body=FOT, headers=egen)
    innehall = next(tmp_path.glob("*.eml")).read_text(encoding="utf-8")
    assert "List-Unsubscribe: <mailto:sluta@kund.se>" in innehall
    assert innehall.count("List-Unsubscribe:") == 1
    assert egen == {"List-Unsubscribe": "<mailto:sluta@kund.se>"}
