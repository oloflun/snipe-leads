"""Backenden prövar själv att en anonym chattfråga bara bär en chattsession.

Next-vägen för den anonyma chatten (app/api/snajp-support/chat/route.ts) släpper
bara igenom `<uuid>@session.snajp.se` eller ingen adress alls, eftersom backenden
läser in en kunds tidigare samtal utifrån adressen. Här prövas att backenden håller
samma regel själv, så att webbens väg inte är den enda grinden: en begäran som bär
den anonyma vägens märken (X-Snajp-Klient-Ip eller X-Snajp-Demochatt) utan en
inloggad användare (X-Snajp-User) och med en riktig adress nekas med 422.

Dagens anropare påverkas inte: den anonyma vägen skickar redan bara sessioner,
hjälprutan bär X-Snajp-User, och en kund som integrerar /api/chat med sin egen
nyckel och riktiga adresser skickar inget av märkena. Alla adresser är påhittade.
"""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import get_settings
from app.main import app

pytestmark = pytest.mark.anyio

DEMO_KEY = get_settings().snajp_demo_api_key
SESSION = "33333333-3333-4333-8333-333333333333@session.snajp.se"
RIKTIG = "kim@exempelbolaget.test"
ANVANDARE = "00000000-0000-4000-a000-0000000000ab"


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _fraga(huvud: dict, adress: str | None) -> int:
    kropp: dict = {"message": "Vad kostar tjänsten?"}
    if adress is not None:
        kropp["customer_email"] = adress
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as klient:
            svar = await klient.post("/api/chat", headers={"X-API-Key": DEMO_KEY, **huvud}, json=kropp)
    return svar.status_code


@pytest.mark.parametrize("huvud", [
    {"X-Snajp-Klient-Ip": "203.0.113.7"},
    {"X-Snajp-Demochatt": "1"},
    {"X-Snajp-Klient-Ip": "203.0.113.7", "X-Snajp-Demochatt": "1"},
], ids=["adress", "demochatt", "bada"])
@pytest.mark.parametrize("adress", [
    RIKTIG,
    "  Kim@ExempelBolaget.test ",
    "kim@session.snajp.se.exempel.test",
    "@session.snajp.se",
])
async def test_anonym_fraga_med_riktig_adress_nekas(huvud, adress):
    assert await _fraga(huvud, adress) == 422


@pytest.mark.parametrize("huvud", [
    {"X-Snajp-Klient-Ip": "203.0.113.7"},
    {"X-Snajp-Demochatt": "1"},
], ids=["adress", "demochatt"])
@pytest.mark.parametrize("adress", [SESSION, SESSION.upper(), None, ""])
async def test_anonym_fraga_med_session_eller_utan_adress_tas_emot(huvud, adress):
    assert await _fraga(huvud, adress) == 202


async def test_integrationen_med_egen_nyckel_och_riktig_adress_paverkas_inte():
    """Utan den anonyma vägens märken är det kundens egen integration, som förut."""
    assert await _fraga({}, RIKTIG) == 202


async def test_inloggad_fraga_paverkas_inte():
    assert await _fraga({"X-Snajp-User": ANVANDARE, "X-Snajp-Roll": "agare", "X-Snajp-Klient-Ip": "203.0.113.7"}, RIKTIG) == 202


@pytest.mark.parametrize("adress", ["   ", "\t", " \n "])
async def test_anonym_fraga_med_adress_av_bara_blanksteg_nekas(adress):
    """Next-vägen godtar bara en session eller ingen adress; blanksteg är ingen av dem."""
    assert await _fraga({"X-Snajp-Klient-Ip": "203.0.113.7"}, adress) == 422


async def test_anonyma_vagens_eget_marke_racker_utan_klientadress():
    """Next-vägen märker varje fråga med X-Snajp-Anonym, också när kantproxyn inte gav någon adress."""
    assert await _fraga({"X-Snajp-Anonym": "1"}, RIKTIG) == 422
    assert await _fraga({"X-Snajp-Anonym": "1"}, SESSION) == 202
    assert await _fraga({"X-Snajp-Anonym": "1"}, None) == 202


async def _fraga_med(huvud: dict, falt: dict) -> int:
    kropp: dict = {"message": "Vad kostar tjänsten?", "customer_email": SESSION, **falt}
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as klient:
            svar = await klient.post("/api/chat", headers={"X-API-Key": DEMO_KEY, **huvud}, json=kropp)
    return svar.status_code


@pytest.mark.parametrize("falt", [
    {"arbetsyta": True},
    {"is_test": True},
    {"sida": "/dashboard/leads"},
    {"lagesbild": {"v": 1}},
], ids=["arbetsyta", "is_test", "sida", "lagesbild"])
async def test_anonym_fraga_med_falt_bara_inloggade_satter_nekas(falt):
    """Samma lista som lib/snajp/anonymChatt.ts:BARA_INLOGGADE_FALT, som Next-vägen tar bort."""
    assert await _fraga_med({"X-Snajp-Klient-Ip": "203.0.113.7"}, falt) == 422
    assert await _fraga_med({"X-Snajp-Anonym": "1"}, falt) == 422


@pytest.mark.parametrize("falt", [{"arbetsyta": True}, {"is_test": True}, {"sida": "/dashboard/leads"}])
async def test_inloggad_fraga_med_inloggade_falt_paverkas_inte(falt):
    huvud = {"X-Snajp-User": ANVANDARE, "X-Snajp-Roll": "agare", "X-Snajp-Klient-Ip": "203.0.113.7"}
    assert await _fraga_med(huvud, falt) == 202
    assert await _fraga_med({}, falt) == 202
