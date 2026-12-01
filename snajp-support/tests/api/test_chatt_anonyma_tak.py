"""Den anonyma chattens egna skydd (2026-12-01): tak per chattsession och per
adress, förbokningen som gör att en skur räknas, och dubbelsändningsskyddet.

Före det här gällde bara tenant-taket på widgeten och kundernas chattlänkar:
en enda besökare eller ett skript kunde bränna hela kundens timkvot, och ett
omförsök efter ett nätverksfel fick agenten att svara två gånger.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

import fakeredis.aioredis as fakeredis_aio
import pytest
from httpx import ASGITransport, AsyncClient

from app.api import rate_limit_db
from app.config import get_settings
from app.jobs.store import MemoryJobStore, RedisJobStore
from app.main import app
from app.storage.memory import MemoryStorage

pytestmark = pytest.mark.anyio

DEMO_KEY = get_settings().snajp_demo_api_key
SESSION_A = "11111111-1111-4111-8111-111111111111@session.snajp.se"
SESSION_B = "22222222-2222-4222-8222-222222222222@session.snajp.se"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def storage():
    return MemoryStorage()


# -- Adressens avtryck -------------------------------------------------------


def test_adressen_lagras_aldrig_som_den_ar():
    ip_id = rate_limit_db.chatt_ip_id("tenant-a", "203.0.113.7")
    assert ip_id and ip_id.startswith("chatt:")
    assert "203.0.113.7" not in ip_id
    # Samma adress ger samma räknare, en annan adress en annan.
    assert rate_limit_db.chatt_ip_id("tenant-a", " 203.0.113.7 ") == ip_id
    assert rate_limit_db.chatt_ip_id("tenant-a", "203.0.113.8") != ip_id


def test_tva_kunder_delar_aldrig_raknare_for_samma_adress():
    assert rate_limit_db.chatt_ip_id("tenant-a", "203.0.113.7") != rate_limit_db.chatt_ip_id(
        "tenant-b", "203.0.113.7"
    )


def test_skrap_i_adressfaltet_ger_inget_ip_tak():
    """Hellre inget IP-tak än en räknare på skräp som alla besökare delar."""
    for varde in (None, "", "unknown", "inte en adress", "203.0.113.7, 10.0.0.1", "999.1.1.1"):
        assert rate_limit_db.chatt_ip_id("tenant-a", varde) is None


def test_ipv6_raknas_per_natverk():
    """En besökare byter annars adress inom sitt eget /64 för varje fråga."""
    a = rate_limit_db.chatt_ip_id("t", "2001:db8:1:2:aaaa:bbbb:cccc:dddd")
    b = rate_limit_db.chatt_ip_id("t", "2001:db8:1:2::1")
    annat_nat = rate_limit_db.chatt_ip_id("t", "2001:db8:1:3::1")
    assert a == b
    assert a != annat_nat
    # En IPv4-adress i IPv6-form är samma besökare som i IPv4-form.
    assert rate_limit_db.chatt_ip_id("t", "::ffff:203.0.113.7") == rate_limit_db.chatt_ip_id("t", "203.0.113.7")


# -- Taken -------------------------------------------------------------------


def test_utan_session_och_adress_finns_inga_anonyma_tak():
    assert rate_limit_db.anonyma_chattscopes("t", session=None, ip_id=None) == []
    assert rate_limit_db.anonyma_chattscopes("t", session="  ", ip_id=None) == []


def test_sessionens_raknare_bar_inte_sessionsidentiteten():
    """Identiteten är nyckeln som läser tillbaka samtalet. Den ska inte ligga
    i klartext i en räknartabell."""
    scopes = rate_limit_db.anonyma_chattscopes("t", session=SESSION_A, ip_id=None)
    assert scopes and all(SESSION_A.split("@")[0] not in s.id for s in scopes)
    assert all(s.id.startswith("chatt:") for s in scopes)


async def test_en_skur_raknas_innan_forsta_korningen_ar_klar(storage):
    """Kontrollera-först, bokför-efter släppte igenom hur många samtidiga
    anrop som helst. Med förbokningen tar varje mottagen fråga en plats."""
    scopes = rate_limit_db.anonyma_chattscopes(
        "t", session=SESSION_A, ip_id=rate_limit_db.chatt_ip_id("t", "203.0.113.7")
    )
    mottagna = 0
    with pytest.raises(rate_limit_db.RateLimitDbExceededError) as fel:
        for _ in range(rate_limit_db.CHATT_SESSION_HOURLY_LLM_CALLS + 5):
            await rate_limit_db.enforce(storage, scopes)
            await rate_limit_db.forboka(storage, scopes)
            mottagna += 1
    assert mottagna == rate_limit_db.CHATT_SESSION_HOURLY_LLM_CALLS
    assert fel.value.scope_kind == "user"
    assert "många frågor" in str(fel.value)


async def test_en_korning_bokfors_en_gang_inte_tva(storage):
    """Det förbokade anropet dras av när körningen bokförs, och dygnstaket
    läser samma händelser som timtaket utan att skriva egna."""
    scopes = rate_limit_db.anonyma_chattscopes(
        "t", session=SESSION_A, ip_id=rate_limit_db.chatt_ip_id("t", "203.0.113.7")
    )
    await rate_limit_db.forboka(storage, scopes)
    await rate_limit_db.record(storage, scopes, 5)

    since = datetime.now(timezone.utc) - timedelta(hours=1)
    session_scope = scopes[0]
    ip_scope = scopes[-1]
    for scope in (session_scope, ip_scope):
        anvant = await storage.count_rate_events(
            scope_kind=scope.scope_kind, scope_id=scope.id, kind=scope.event_kind, since=since
        )
        assert anvant == 5, f"{scope.scope_kind}: {anvant} bokförda för en körning på fem anrop"


async def test_en_korning_utan_modellanrop_kostar_bara_forbokningen(storage):
    """Ett svar ur cachen eller ett jobb som föll tidigt: det förbokade
    anropet står kvar (frågan togs emot), men inget mer läggs på."""
    scopes = rate_limit_db.anonyma_chattscopes("t", session=SESSION_A, ip_id=None)
    await rate_limit_db.forboka(storage, scopes)
    await rate_limit_db.record(storage, scopes, 0)
    await rate_limit_db.record(storage, scopes, 1)
    anvant = await storage.count_rate_events(
        scope_kind="user",
        scope_id=scopes[0].id,
        kind=rate_limit_db.LLM_CALL,
        since=datetime.now(timezone.utc) - timedelta(hours=1),
    )
    assert anvant == 1


async def test_dygnstaket_stoppar_den_som_sprider_ut_sina_fragor(storage):
    """Under timtaket varje timme, men över dygnstaket: beskedet ska då inte
    vara "vänta en stund", för taket släpper inte förrän i morgon."""
    scopes = rate_limit_db.anonyma_chattscopes("t", session=SESSION_A, ip_id=None)
    for_tre_timmar_sedan = datetime.now(timezone.utc) - timedelta(hours=3)
    storage.rate_events[("user", scopes[0].id, rate_limit_db.LLM_CALL)] = [
        for_tre_timmar_sedan
    ] * rate_limit_db.CHATT_SESSION_DAILY_LLM_CALLS

    with pytest.raises(rate_limit_db.RateLimitDbExceededError) as fel:
        await rate_limit_db.enforce(storage, scopes)
    assert "i morgon" in str(fel.value)


async def test_adresstaket_stoppar_den_som_byter_session_for_varje_fraga(storage):
    ip_id = rate_limit_db.chatt_ip_id("t", "203.0.113.7")
    with pytest.raises(rate_limit_db.RateLimitDbExceededError) as fel:
        for n in range(rate_limit_db.CHATT_IP_HOURLY_LLM_CALLS + 1):
            scopes = rate_limit_db.anonyma_chattscopes(
                "t", session=f"{n:08d}-0000-4000-8000-000000000000@session.snajp.se", ip_id=ip_id
            )
            await rate_limit_db.enforce(storage, scopes)
            await rate_limit_db.forboka(storage, scopes)
    assert fel.value.scope_kind == "ip"

    # En besökare på en annan adress påverkas inte.
    andra = rate_limit_db.anonyma_chattscopes(
        "t", session=SESSION_B, ip_id=rate_limit_db.chatt_ip_id("t", "198.51.100.9")
    )
    await rate_limit_db.enforce(storage, andra)


async def test_en_trasig_raknare_stoppar_inte_chatten():
    """Fail-open, som de andra taken: förbokningen får inte bli ett avbrott."""

    class Trasig:
        async def record_rate_events(self, **_):
            raise RuntimeError("databasen svarar inte")

    scopes = rate_limit_db.anonyma_chattscopes("t", session=SESSION_A, ip_id=None)
    await rate_limit_db.forboka(Trasig(), scopes)  # ska inte kasta


# -- Dubbelsändningsskyddet i jobblagret -------------------------------------


async def test_samma_nyckel_ger_samma_jobb_i_minnet():
    jobs = MemoryJobStore()
    forsta, nytt = await jobs.reservera("nyckel-1", tenant_id="t")
    andra, nytt_igen = await jobs.reservera("nyckel-1", tenant_id="t")
    annan, _ = await jobs.reservera("nyckel-2", tenant_id="t")
    assert nytt is True and nytt_igen is False
    assert andra == forsta
    assert annan != forsta
    assert await jobs.hitta_reserverat("nyckel-1") == forsta
    assert await jobs.hitta_reserverat("finns-inte") is None
    assert len(jobs.jobs) == 2


async def test_samtidiga_anrop_mot_redis_ger_ett_enda_jobb():
    """Två processer som tar emot samma meddelande i samma ögonblick: exakt en
    vinner nyckeln, de andra får dess jobb och lämnar ingen föräldralös post."""
    klient = fakeredis_aio.FakeRedis(decode_responses=True)
    jobs = RedisJobStore(klient)

    svar = await asyncio.gather(*(jobs.reservera("nyckel-1", tenant_id="t") for _ in range(8)))

    assert len({job_id for job_id, _ in svar}) == 1
    assert sum(1 for _, nytt in svar if nytt) == 1
    job_id = svar[0][0]
    assert (await jobs.get(job_id))["tenant_id"] == "t"
    jobbposter = [k async for k in klient.scan_iter(match="*crm:job:*")]
    assert len(jobbposter) == 1, f"föräldralösa jobbposter: {jobbposter}"
    assert await jobs.hitta_reserverat("nyckel-1") == job_id


# -- Hela vägen genom POST /api/chat -----------------------------------------


async def _klient():
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def _fraga(session: str, klient_id: str | None = None, **extra) -> dict:
    kropp = {"message": "Vad ingår i en Säkerhetsdag?", "customer_email": session, **extra}
    if klient_id:
        kropp["klient_id"] = klient_id
    return kropp


async def test_ett_omskickat_meddelande_ger_samma_jobb():
    async with app.router.lifespan_context(app):
        async with await _klient() as client:
            huvud = {"X-API-Key": DEMO_KEY}
            klient_id = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
            forsta = await client.post("/api/chat", headers=huvud, json=_fraga(SESSION_A, klient_id))
            omforsok = await client.post("/api/chat", headers=huvud, json=_fraga(SESSION_A, klient_id))
            assert forsta.status_code == 202 and omforsok.status_code == 202
            assert omforsok.json()["job_id"] == forsta.json()["job_id"]
            assert omforsok.json().get("dubblett") is True
            assert "dubblett" not in forsta.json()

            # Nästa meddelande i samma session är ett nytt jobb.
            nasta = await client.post(
                "/api/chat", headers=huvud, json=_fraga(SESSION_A, "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
            )
            assert nasta.json()["job_id"] != forsta.json()["job_id"]


async def test_samma_klient_id_fran_en_annan_session_ger_inte_nagon_annans_jobb():
    """Ett jobb-id är nyckeln till svaret. Två sessioner som skickar samma
    klient_id, av en slump eller med flit, får aldrig samma jobb."""
    async with app.router.lifespan_context(app):
        async with await _klient() as client:
            huvud = {"X-API-Key": DEMO_KEY}
            klient_id = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"
            a = await client.post("/api/chat", headers=huvud, json=_fraga(SESSION_A, klient_id))
            b = await client.post("/api/chat", headers=huvud, json=_fraga(SESSION_B, klient_id))
            assert a.status_code == 202 and b.status_code == 202
            assert a.json()["job_id"] != b.json()["job_id"]
            assert "dubblett" not in b.json()


async def test_utan_klient_id_ar_varje_anrop_ett_nytt_jobb_som_forut():
    async with app.router.lifespan_context(app):
        async with await _klient() as client:
            huvud = {"X-API-Key": DEMO_KEY}
            a = await client.post("/api/chat", headers=huvud, json=_fraga(SESSION_A))
            b = await client.post("/api/chat", headers=huvud, json=_fraga(SESSION_A))
            assert a.json()["job_id"] != b.json()["job_id"]


async def test_adresstaket_galler_genom_api_et(monkeypatch):
    monkeypatch.setattr(rate_limit_db, "CHATT_IP_HOURLY_LLM_CALLS", 2)
    async with app.router.lifespan_context(app):
        async with await _klient() as client:
            huvud = {"X-API-Key": DEMO_KEY, "X-Snajp-Klient-Ip": "203.0.113.7"}
            koder = []
            for n in range(4):
                svar = await client.post(
                    "/api/chat",
                    headers=huvud,
                    json=_fraga(f"{n:08d}-0000-4000-8000-000000000000@session.snajp.se"),
                )
                koder.append(svar.status_code)
            assert koder[:2] == [202, 202]
            assert koder[2:] == [429, 429]
            assert "många frågor" in svar.json()["detail"]

            # En annan adress är inte stoppad.
            annan = await client.post(
                "/api/chat",
                headers={"X-API-Key": DEMO_KEY, "X-Snajp-Klient-Ip": "198.51.100.9"},
                json=_fraga(SESSION_B),
            )
            assert annan.status_code == 202


async def test_ett_omforsok_far_sitt_jobb_aven_nar_taket_ar_natt(monkeypatch):
    """Meddelandet som nådde taket togs emot. Dess omförsök ska inte få 429."""
    monkeypatch.setattr(rate_limit_db, "CHATT_SESSION_HOURLY_LLM_CALLS", 1)
    async with app.router.lifespan_context(app):
        async with await _klient() as client:
            huvud = {"X-API-Key": DEMO_KEY}
            klient_id = "dddddddd-dddd-4ddd-8ddd-dddddddddddd"
            forsta = await client.post("/api/chat", headers=huvud, json=_fraga(SESSION_A, klient_id))
            omforsok = await client.post("/api/chat", headers=huvud, json=_fraga(SESSION_A, klient_id))
            nytt = await client.post(
                "/api/chat", headers=huvud, json=_fraga(SESSION_A, "eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee")
            )
            assert forsta.status_code == 202
            assert omforsok.status_code == 202 and omforsok.json()["job_id"] == forsta.json()["job_id"]
            assert nytt.status_code == 429


async def test_en_inloggad_anvandare_far_inte_de_anonyma_taken(monkeypatch):
    """Testchatten och arbetsytan går med X-Snajp-User och har sitt eget tak.
    Sessionstaket (satt till noll här) ska inte röra dem."""
    monkeypatch.setattr(rate_limit_db, "CHATT_SESSION_HOURLY_LLM_CALLS", 0)
    async with app.router.lifespan_context(app):
        async with await _klient() as client:
            inloggad = await client.post(
                "/api/chat",
                headers={"X-API-Key": DEMO_KEY, "X-Snajp-User": "user-1"},
                json=_fraga(SESSION_A),
            )
            anonym = await client.post("/api/chat", headers={"X-API-Key": DEMO_KEY}, json=_fraga(SESSION_A))
            assert inloggad.status_code == 202
            assert anonym.status_code == 429


@pytest.mark.parametrize(
    "kropp",
    [
        {"message": "hej", "klient_id": "kort"},
        {"message": "hej", "klient_id": "har mellanslag och är därför fel"},
        {"message": "hej", "klient_id": "a" * 65},
        {"message": "hej", "subject": "x" * 501},
        {"message": "hej", "customer_name": "x" * 201},
        {"message": "hej", "channel": "x" * 41},
    ],
)
async def test_falt_utan_rimlig_form_avvisas(kropp):
    async with app.router.lifespan_context(app):
        async with await _klient() as client:
            svar = await client.post("/api/chat", headers={"X-API-Key": DEMO_KEY}, json=kropp)
            assert svar.status_code == 422
