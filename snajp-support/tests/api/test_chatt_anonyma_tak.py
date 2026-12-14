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
#
# Taken för den anonyma chatten räknas i FRÅGOR sedan 2026-12-01: en händelse
# per mottaget meddelande, bokförd när frågan tas emot. Ett svar är mellan
# fyra och sexton modellanrop, så ett tak i modellanrop stoppade en besökare
# efter ungefär tjugo frågor, och olika tidigt beroende på hur svaren råkade gå.

TENANT = "tenant-a"


async def _antal(storage, scope_kind: str, scope_id: str, *, timmar: int = 1) -> int:
    return await storage.count_rate_events(
        scope_kind=scope_kind,
        scope_id=scope_id,
        kind=rate_limit_db.LLM_CALL,
        since=datetime.now(timezone.utc) - timedelta(hours=timmar),
    )


def _scopes(session: str | None = SESSION_A, adress: str | None = "203.0.113.7", **extra):
    return rate_limit_db.anonyma_chattscopes(
        TENANT,
        session=session,
        ip_id=rate_limit_db.chatt_ip_id(TENANT, adress),
        **extra,
    )


async def _ta_emot(storage, scopes) -> None:
    await rate_limit_db.enforce(storage, scopes)
    await rate_limit_db.forboka(storage, scopes)


def test_utan_session_och_adress_galler_bara_kundens_tak():
    for session in (None, "  "):
        scopes = rate_limit_db.anonyma_chattscopes(TENANT, session=session, ip_id=None)
        assert [(s.scope_kind, s.id) for s in scopes] == [("tenant", "chatt:" + TENANT)]


def test_sessionens_raknare_bar_inte_sessionsidentiteten():
    """Identiteten är nyckeln som läser tillbaka samtalet. Den ska inte ligga
    i klartext i en räknartabell."""
    scopes = _scopes()
    assert scopes and all(SESSION_A.split("@")[0] not in s.id for s in scopes)
    assert all(s.id.startswith("chatt:") for s in scopes)


async def test_en_fraga_bokfors_en_gang_oavsett_antal_steg(storage):
    """En fråga är en händelse på varje räknare, hur många modellanrop svaret
    än tog. Dygnstaket läser sessionens räknare utan att skriva en egen."""
    scopes = _scopes()
    await rate_limit_db.forboka(storage, scopes)
    await rate_limit_db.record(storage, scopes, 7)

    sid = scopes[0].id
    assert await _antal(storage, "user", sid) == 1
    assert await _antal(storage, "ip", rate_limit_db.chatt_ip_id(TENANT, "203.0.113.7")) == 1
    assert await _antal(storage, "tenant", "chatt:" + TENANT) == 1


async def test_hundra_fragor_i_en_session_nekas_inte(storage):
    """Sebbes krav 2026-12-01: chatten får inte stoppa efter 100 frågor."""
    scopes = _scopes()
    for _ in range(100):
        await _ta_emot(storage, scopes)
    await rate_limit_db.enforce(storage, scopes)  # den 101:a passerar


async def test_sessionens_timtak_stoppar_vid_150(storage):
    scopes = _scopes(adress=None)
    mottagna = 0
    with pytest.raises(rate_limit_db.RateLimitDbExceededError) as fel:
        for _ in range(200):
            await _ta_emot(storage, scopes)
            mottagna += 1
    assert mottagna == 150
    assert fel.value.kod == "tak_timme"
    assert "många frågor" in str(fel.value)


async def test_sessionens_dygnstak_stoppar_vid_500(storage):
    """Under timtaket varje timme, men över dygnstaket: beskedet ska då inte
    vara "vänta en stund", för taket släpper inte förrän i morgon."""
    scopes = _scopes(adress=None)
    for_tre_timmar_sedan = datetime.now(timezone.utc) - timedelta(hours=3)
    storage.rate_events[("user", scopes[0].id, rate_limit_db.LLM_CALL)] = [for_tre_timmar_sedan] * 499
    await _ta_emot(storage, scopes)  # den 500:e tas emot

    with pytest.raises(rate_limit_db.RateLimitDbExceededError) as fel:
        await rate_limit_db.enforce(storage, scopes)
    assert fel.value.kod == "tak_dygn"
    assert "i morgon" in str(fel.value)


async def test_adressens_tak_stoppar_vid_600(storage, monkeypatch):
    """Den som byter session för varje fråga stoppas av adressens tak. Kundens
    tak höjs här, så att det är adressens som prövas."""
    monkeypatch.setattr(rate_limit_db, "CHATT_KUND_TIMME", 10_000)
    mottagna = 0
    with pytest.raises(rate_limit_db.RateLimitDbExceededError) as fel:
        for n in range(700):
            await _ta_emot(storage, _scopes(session=f"{n:08d}-0000-4000-8000-000000000000@session.snajp.se"))
            mottagna += 1
    assert mottagna == 600
    assert fel.value.scope_kind == "ip"
    assert fel.value.kod == "tak_timme"

    # En besökare på en annan adress påverkas inte.
    await rate_limit_db.enforce(storage, _scopes(session=SESSION_B, adress="198.51.100.9"))


async def test_kundens_chattak_stoppar_vid_400_och_ror_inte_testchattens_rakning(storage):
    """Kundens alla besökare delar på 400 frågor i timmen, på en EGEN räknare.
    Testchatten, skanningen och kanalerna räknar på kundens vanliga."""
    mottagna = 0
    with pytest.raises(rate_limit_db.RateLimitDbExceededError) as fel:
        for n in range(500):
            await _ta_emot(
                storage,
                _scopes(session=f"{n:08d}-0000-4000-8000-000000000000@session.snajp.se", adress=f"198.51.{n // 250}.{n % 250}"),
            )
            mottagna += 1
    assert mottagna == 400
    assert fel.value.scope_kind == "tenant"
    assert fel.value.kod == "tak_kund"
    assert await _antal(storage, "tenant", "chatt:" + TENANT) == 400
    assert await _antal(storage, "tenant", TENANT) == 0
    # Den inloggade vägens tak är oförändrat och opåverkat.
    await rate_limit_db.enforce(storage, rate_limit_db.scopes_for(TENANT, "user-1"))


def test_kundens_chattak_gar_att_satta_per_kund(monkeypatch):
    assert rate_limit_db.chatt_kundtak("livrustning") == 400
    assert rate_limit_db.chatt_kundtak(None) == 400
    monkeypatch.setenv("SUPPORT_CHATT_TIMTAK_LIVRUSTNING", "900")
    assert rate_limit_db.chatt_kundtak("livrustning") == 900
    assert rate_limit_db.chatt_kundtak("annan-kund") == 400
    monkeypatch.setenv("SUPPORT_CHATT_TIMTAK_ANNAN_KUND", "abc")
    assert rate_limit_db.chatt_kundtak("annan-kund") == 400
    kundens = _scopes(slug="livrustning")[-1]
    assert (kundens.scope_kind, kundens.cap) == ("tenant", 900)


def test_demon_behaller_sina_tak():
    """Den publika demon är den mest utsatta ytan. Den får inte de höjda talen,
    och den har inget tak per kund: demons kund är alla besökare."""
    scopes = _scopes(demo=True)
    assert [(s.scope_kind, s.cap) for s in scopes] == [("user", 20), ("user", 60), ("ip", 40)]


async def test_ett_fallande_uppslag_slapper_bara_det_taket(storage):
    """Fail-open gäller taket vars uppslag föll, inte de andra. Förut släppte
    ett enda fallet uppslag igenom frågan förbi alla tak."""
    scopes = _scopes()
    storage.rate_events[("ip", scopes[2].id, rate_limit_db.LLM_CALL)] = [datetime.now(timezone.utc)] * 600
    riktig = storage.count_rate_events

    async def faller_for_sessionen(**kw):
        if kw["scope_kind"] == "user":
            raise RuntimeError("databasen svarar inte")
        return await riktig(**kw)

    storage.count_rate_events = faller_for_sessionen
    with pytest.raises(rate_limit_db.RateLimitDbExceededError) as fel:
        await rate_limit_db.enforce(storage, scopes)
    assert fel.value.scope_kind == "ip"


async def test_en_trasig_raknare_stoppar_inte_chatten():
    """Fail-open, som de andra taken: förbokningen får inte bli ett avbrott."""

    class Trasig:
        async def record_rate_events(self, **_):
            raise RuntimeError("databasen svarar inte")

    await rate_limit_db.forboka(Trasig(), _scopes())  # ska inte kasta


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
    monkeypatch.setattr(rate_limit_db, "CHATT_ADRESS_TIMME", 2)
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
            assert svar.json()["detail"]["kod"] == "tak_timme"
            assert "många frågor" in svar.json()["detail"]["message"]

            # En annan adress är inte stoppad.
            annan = await client.post(
                "/api/chat",
                headers={"X-API-Key": DEMO_KEY, "X-Snajp-Klient-Ip": "198.51.100.9"},
                json=_fraga(SESSION_B),
            )
            assert annan.status_code == 202


async def test_ett_omforsok_far_sitt_jobb_aven_nar_taket_ar_natt(monkeypatch):
    """Meddelandet som nådde taket togs emot. Dess omförsök ska inte få 429."""
    monkeypatch.setattr(rate_limit_db, "CHATT_SESSION_TIMME", 1)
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
    monkeypatch.setattr(rate_limit_db, "CHATT_SESSION_TIMME", 0)
    async with app.router.lifespan_context(app):
        async with await _klient() as client:
            inloggad = await client.post(
                "/api/chat",
                headers={"X-API-Key": DEMO_KEY, "X-Snajp-User": "user-1", "X-Snajp-Roll": "agare"},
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


async def test_demochatten_far_demons_tak_genom_api_et(monkeypatch):
    """Next-proxyn märker chatten utan kund med X-Snajp-Demochatt. Den går då
    på demons lägre tak, medan en kunds chatt har sina egna."""
    monkeypatch.setattr(rate_limit_db, "DEMOCHATT_SESSION_TIMME", 1)
    async with app.router.lifespan_context(app):
        async with await _klient() as client:
            demo = {"X-API-Key": DEMO_KEY, "X-Snajp-Demochatt": "1"}
            forsta = await client.post("/api/chat", headers=demo, json=_fraga(SESSION_A))
            andra = await client.post("/api/chat", headers=demo, json=_fraga(SESSION_A))
            assert forsta.status_code == 202
            assert andra.status_code == 429
            assert andra.json()["detail"]["kod"] == "tak_timme"

            # Utan huvudet (en kunds chatt) gäller kundens tal: samma session får fråga igen.
            kund = await client.post("/api/chat", headers={"X-API-Key": DEMO_KEY}, json=_fraga(SESSION_B))
            kund_igen = await client.post("/api/chat", headers={"X-API-Key": DEMO_KEY}, json=_fraga(SESSION_B))
            assert kund.status_code == 202 and kund_igen.status_code == 202


async def test_demochatten_behaller_kundens_tak_i_llm_anrop(monkeypatch):
    """Designen: den publika demon behåller de tak den hade. Dit hör kundens tak
    i LLM-anrop, som är demons enda tak över alla besökare tillsammans. Den
    första versionen tog bort det för hela den anonyma vägen
    (slutgranskningen 2026-12-02)."""
    monkeypatch.setattr(rate_limit_db, "TENANT_HOURLY_LLM_CALLS", 0)
    async with app.router.lifespan_context(app):
        async with await _klient() as client:
            demo = await client.post(
                "/api/chat", headers={"X-API-Key": DEMO_KEY, "X-Snajp-Demochatt": "1"}, json=_fraga(SESSION_A)
            )
            assert demo.status_code == 429
            assert demo.json()["detail"]["kod"] == "tak_kund"

            # En kunds chatt räknas på sina egna tak i frågor och rörs inte av det.
            kund = await client.post("/api/chat", headers={"X-API-Key": DEMO_KEY}, json=_fraga(SESSION_B))
            assert kund.status_code == 202


async def test_anonyma_vagens_marke_utan_klientadress_ger_de_anonyma_taken(monkeypatch):
    """Next-vägen märker varje fråga med X-Snajp-Anonym, också när kantproxyn inte gav
    någon adress och frågan saknar chattsession. Den räknas då som anonym: på kundens
    chattak i frågor, inte på kundens vanliga tak i LLM-anrop (som här är noll)."""
    monkeypatch.setattr(rate_limit_db, "TENANT_HOURLY_LLM_CALLS", 0)
    async with app.router.lifespan_context(app):
        async with await _klient() as client:
            svar = await client.post(
                "/api/chat", headers={"X-API-Key": DEMO_KEY, "X-Snajp-Anonym": "1"}, json={"message": "hej"}
            )
            assert svar.status_code == 202


async def test_anonyma_vagens_marke_utan_klientadress_stoppas_av_kundens_chattak(monkeypatch):
    monkeypatch.setattr(rate_limit_db, "CHATT_KUND_TIMME", 0)
    async with app.router.lifespan_context(app):
        async with await _klient() as client:
            svar = await client.post(
                "/api/chat", headers={"X-API-Key": DEMO_KEY, "X-Snajp-Anonym": "1"}, json={"message": "hej"}
            )
            assert svar.status_code == 429
            assert svar.json()["detail"]["kod"] == "tak_kund"

            # En inloggad fråga med samma nyckel går på sina egna tak, som förut.
            inloggad = await client.post(
                "/api/chat",
                headers={"X-API-Key": DEMO_KEY, "X-Snajp-User": "user-1", "X-Snajp-Roll": "agare"},
                json={"message": "hej"},
            )
            assert inloggad.status_code == 202
