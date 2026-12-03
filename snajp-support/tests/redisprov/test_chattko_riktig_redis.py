"""Chattens kö mot en RIKTIG Redis (2026-12-02).

Resten av sviten använder fakeredis. Tre saker i chattens stabilitetsarbete
(docs/PLAN-CHATT-STABILITET-2026-12-01.md) hänger på hur en riktig Redis beter
sig, och fakeredis svarar annorlunda på alla tre:

  * Kölängden läses ur gruppens `lag` (XINFO GROUPS). fakeredis visade en för
    lite i det lokala provet, och gränsen på 150 väntande var därför aldrig
    visad.
  * En läsare som står i en blockerande XREADGROUP när datat försvinner.
    fakeredis 2.37 blockerar inte alls, 2.41 väcks inte av att strömmen
    försvinner.
  * Anslutningar som bryts. fakeredis TCP-server stänger anslutningen efter
    varje felsvar, så återhämtningen efter ett avbrott gick inte att visa.

Körs bara när REDIS_TEST_URL pekar på en lokal Redis som får tömmas (CI:s
tjänstcontainer, eller `docker run -p 6379:6379 redis:7`). Testerna tömmer den
databas adressen pekar på, och vägrar därför allt annat än en lokal adress.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import time
from urllib.parse import urlsplit

import pytest
from httpx import ASGITransport, AsyncClient

from app.api import chat as chat_api
from app.config import get_settings
from app.jobs.stream import ChattStrom
from app.main import app
from app.redisnycklar import anslutningsval

URL = os.environ.get("REDIS_TEST_URL", "")
_LOKALA = {"127.0.0.1", "localhost", "::1"}

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.skipif(not URL, reason="Kräver REDIS_TEST_URL mot en lokal Redis som får tömmas."),
]

HUVUD = {"X-API-Key": get_settings().snajp_demo_api_key}
SESSION = "77777777-7777-4777-8777-777777777777@session.snajp.se"


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _ny_klient():
    import redis.asyncio as redis_asyncio

    # Samma val som driften (app/jobs/store.py): tidsgränser och livstecken.
    return redis_asyncio.from_url(URL, decode_responses=True, **anslutningsval())


@pytest.fixture
async def redis_client():
    assert urlsplit(URL).hostname in _LOKALA, "Testet tömmer databasen och körs bara mot en lokal Redis."
    client = _ny_klient()
    await client.flushdb()
    yield client
    with contextlib.suppress(Exception):
        await client.flushdb()
    await client.aclose()


async def _vanta_pa(villkor, sekunder: float) -> float | None:
    """Sekunderna tills villkoret blev sant, eller None om det aldrig blev det."""
    borjade = time.monotonic()
    while time.monotonic() - borjade < sekunder:
        if villkor():
            return time.monotonic() - borjade
        await asyncio.sleep(0.05)
    return None


async def _lagg_i_ko(strom: ChattStrom, job_id: str, forsok: int = 5) -> None:
    """En besökare som försöker igen: den första frågan efter ett avbrott kan
    falla på en bruten anslutning (chatten svarar då "försök igen")."""
    for n in range(forsok):
        try:
            await strom.enqueue({"job_id": job_id})
            return
        except Exception:  # noqa: BLE001
            if n == forsok - 1:
                raise
            await asyncio.sleep(0.5)


# -- Kölängden ----------------------------------------------------------------


async def test_kolangden_ar_antalet_poster_som_ingen_arbetare_fatt(redis_client):
    strom = ChattStrom(redis_client)
    assert await strom.kolangd() is None, "utan ström finns ingen kö att mäta"

    for n in range(5):
        await strom.enqueue({"job_id": f"jobb-{n}"})
    assert await strom.kolangd() == 5

    # Två poster lämnas till en arbetare: de väntar inte längre, kvitterade eller ej.
    lasta = await redis_client.xreadgroup(strom.group, "arbetare", {strom.stream_key: ">"}, count=2)
    assert len(lasta[0][1]) == 2
    assert await strom.kolangd() == 3

    await redis_client.xack(strom.stream_key, strom.group, *[msg_id for msg_id, _ in lasta[0][1]])
    assert await strom.kolangd() == 3


async def test_gransen_for_kolangden_galler_mot_en_riktig_redis(redis_client):
    """Hela vägen: 151 väntande i en riktig ström ger beskedet "kö full", och
    när en arbetare tagit en post tas nästa fråga emot."""
    strom = ChattStrom(redis_client)
    for n in range(chat_api.MAX_VANTANDE + 1):
        await strom.enqueue({"job_id": f"fyllnad-{n}"})
    assert await strom.kolangd() == chat_api.MAX_VANTANDE + 1

    async with app.router.lifespan_context(app):
        app.state.chattstrom = strom
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            fraga = {"message": "Vad ingår i en Säkerhetsdag?", "customer_email": SESSION}
            full = await client.post("/api/chat", headers=HUVUD, json=fraga)
            assert full.status_code == 429
            assert full.json()["detail"]["kod"] == "ko_full"
            assert await redis_client.xlen(strom.stream_key) == chat_api.MAX_VANTANDE + 1

            await redis_client.xreadgroup(strom.group, "arbetare", {strom.stream_key: ">"}, count=1)
            assert await strom.kolangd() == chat_api.MAX_VANTANDE
            mottagen = await client.post("/api/chat", headers=HUVUD, json=fraga)
            assert mottagen.status_code == 202
            assert await redis_client.xlen(strom.stream_key) == chat_api.MAX_VANTANDE + 2


async def test_kolangden_gar_att_lasa_efter_att_gruppen_skapats_om(redis_client):
    """Efter en dataförlust skapas gruppen om från strömmens början. Kölängden
    ska då fortfarande gå att läsa, annars gäller gränsen aldrig efter ett avbrott."""
    strom = ChattStrom(redis_client)
    await strom.enqueue({"job_id": "fore"})
    await redis_client.flushdb()
    await redis_client.xadd(strom.stream_key, {"payload": '{"job_id": "efter"}'})
    assert await strom.kolangd() is None, "gruppen är borta: längden går inte att läsa"

    assert await strom._aterskapa_grupp(RuntimeError("NOGROUP No such key or consumer group"))
    assert await strom.kolangd() == 1


# -- Återhämtningen -----------------------------------------------------------


async def _med_arbetare(strom: ChattStrom):
    korda: list[str] = []

    async def hanterare(post: dict) -> None:
        korda.append(post["job_id"])

    return korda, asyncio.create_task(strom.worker_pool("prov", hanterare, 2))


async def _stang(pool: asyncio.Task) -> None:
    pool.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await pool


async def test_lasaren_aterhamtar_sig_nar_redis_tappat_sina_data(redis_client):
    """Samma fall som tests/test_chatt_strom.py prövar mot fakeredis, här med
    en riktig blockerande läsning och utan att några pauser kortats."""
    strom = ChattStrom(redis_client)
    korda, pool = await _med_arbetare(strom)
    try:
        await strom.enqueue({"job_id": "fore"})
        assert await _vanta_pa(lambda: "fore" in korda, 10) is not None

        # Läsaren står nu i en blockerande XREADGROUP. Datat försvinner.
        await asyncio.sleep(0.5)
        await redis_client.flushdb()

        await strom.enqueue({"job_id": "efter"})
        tog = await _vanta_pa(lambda: "efter" in korda, 20)
        assert tog is not None, "jobbet efter dataförlusten kördes aldrig: läsaren har fastnat"
        print(f"\nåterhämtning efter dataförlust: {tog:.2f} s")
    finally:
        await _stang(pool)


async def test_lasaren_aterhamtar_sig_efter_ett_avbrott_dar_datat_forsvann(redis_client):
    """En omstart av Redis utan sparade data, så nära det går utan att starta
    om tjänsten: varje anslutning bryts och databasen töms. Läsaren ska komma
    tillbaka av sig själv, utan att api:t startas om."""
    strom = ChattStrom(redis_client)
    korda, pool = await _med_arbetare(strom)
    admin = _ny_klient()
    try:
        await strom.enqueue({"job_id": "fore"})
        assert await _vanta_pa(lambda: "fore" in korda, 10) is not None
        await asyncio.sleep(0.5)

        await admin.flushdb()
        brutna = await admin.client_kill_filter(_type="normal", skipme=True)
        assert brutna >= 1, "ingen anslutning bröts: provet visar inget"

        await _lagg_i_ko(strom, "efter")
        tog = await _vanta_pa(lambda: "efter" in korda, 30)
        assert tog is not None, "jobbet efter avbrottet kördes aldrig: läsaren har fastnat"
        print(f"\nåterhämtning efter avbrott med dataförlust: {tog:.2f} s")

        # Och kön fungerar som vanligt efteråt.
        await strom.enqueue({"job_id": "senare"})
        assert await _vanta_pa(lambda: "senare" in korda, 10) is not None
        assert korda.count("efter") == 1 and korda.count("senare") == 1
    finally:
        await _stang(pool)
        await admin.aclose()
