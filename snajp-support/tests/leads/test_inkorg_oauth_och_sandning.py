"""Inkorgen med inloggning hos Google eller Microsoft, och utskick FRÅN den
(Buddy 2026-12-08, app/email_pipeline/inkorg_oauth.py och
app/leads/inkorg_sandning.py).

Buddy kunde inte skicka från sin Gmail: valet Kopplad inkorg skickade alltid
från Snajp-adressen, och Railway släpper inte ut SMTP. Nu loggar kunden in hos
Google eller Microsoft, inkorgen läses med XOAUTH2 och utskicket går genom
Gmail API eller Microsoft Graph, från inkorgens egen adress.
"""

from __future__ import annotations

import base64
import json
import time
from email import message_from_bytes

import httpx
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.api import inbox as inbox_api
from app.api.deps import require_tenant
from app.config import get_settings
from app.email_pipeline import inkorg_oauth, poller
from app.email_pipeline.connectors import imap
from app.integrationer import hemligheter
from app.leads import avsandare, inkorg_sandning, scheduler
from app.leads.send_provider import ResendMailer
from app.storage.memory import MemoryStorage
from tests.leads.test_scheduler import TENANT, WITHIN_WINDOW_UTC, _seed

pytestmark = pytest.mark.anyio

GMAIL = "buddy.ab@gmail.com"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def _klienter(monkeypatch):
    monkeypatch.setenv("PUBLIK_BAS_URL", "https://app.snajp.test")
    for lev in ("GOOGLE", "MICROSOFT"):
        monkeypatch.setenv(f"INKORG_{lev}_KLIENT_ID", f"{lev.lower()}-id")
        monkeypatch.setenv(f"INKORG_{lev}_KLIENTHEMLIGHET", f"{lev.lower()}-hemlis")
    get_settings.cache_clear()
    inkorg_oauth.glom_cache()
    yield
    inkorg_oauth.transport = None
    inkorg_oauth.glom_cache()
    get_settings.cache_clear()


def _id_token(epost: str) -> str:
    kropp = base64.urlsafe_b64encode(json.dumps({"email": epost}).encode()).rstrip(b"=").decode()
    return f"eyJhbGciOiJub25lIn0.{kropp}.x"


class _Leverantor:
    """Google och Microsoft i en MockTransport: tokenadressen och sändningen."""

    def __init__(self, *, epost: str = GMAIL, ny_fornyelse: str | None = None) -> None:
        self.epost = epost
        self.ny_fornyelse = ny_fornyelse
        self.anrop: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.anrop.append(request)
        url = str(request.url)
        if url in (inkorg_oauth.TOKEN["google"], inkorg_oauth.TOKEN["microsoft"]):
            svar = {"access_token": "atkomst-1", "expires_in": 3600, "id_token": _id_token(self.epost)}
            data = dict(httpx.QueryParams(request.content.decode()))
            if data.get("grant_type") == "authorization_code":
                svar["refresh_token"] = "fornyelse-1"
            elif self.ny_fornyelse:
                svar["refresh_token"] = self.ny_fornyelse
            return httpx.Response(200, json=svar)
        if url == inkorg_sandning.GMAIL_SKICKA:
            return httpx.Response(200, json={"id": "gmail-123"})
        if url == inkorg_sandning.GRAPH_SKICKA:
            return httpx.Response(202)
        return httpx.Response(404)

    def sant(self, url: str) -> list[httpx.Request]:
        return [a for a in self.anrop if str(a.url) == url]


# -- Tillståndet och adressen hos leverantören ------------------------------------


def test_adressen_bar_pkce_inloggningstips_och_behorigheterna():
    adress = inkorg_oauth.starta(tenant_id=TENANT, user_id=None, lev="google", syfte="leads", adress=GMAIL)
    fraga = dict(httpx.URL(adress).params)
    assert adress.startswith(inkorg_oauth.AUKTORISERING["google"])
    assert fraga["redirect_uri"] == "https://app.snajp.test/api/inkorg/aterkomst/google"
    assert "https://mail.google.com/" in fraga["scope"].split()
    assert fraga["code_challenge_method"] == "S256" and fraga["login_hint"] == GMAIL
    assert fraga["access_type"] == "offline"
    data = inkorg_oauth.las_tillstand(fraga["state"], tenant_id=TENANT, user_id=None, lev="google")
    # Verifieraren härleds ur nonce och lämnar aldrig backenden: utmaningen stämmer mot den.
    assert inkorg_oauth.kodutmaning(inkorg_oauth.verifierare(data["n"])) == fraga["code_challenge"]


def test_tillstandet_galler_bara_kunden_anvandaren_och_tiden():
    adress = inkorg_oauth.starta(tenant_id=TENANT, user_id="u-1", lev="microsoft", syfte="leads")
    tillstand = dict(httpx.URL(adress).params)["state"]
    with pytest.raises(inkorg_oauth.Oauthfel, match="fel_anvandare"):
        inkorg_oauth.las_tillstand(tillstand, tenant_id="annan-kund", user_id="u-1", lev="microsoft")
    with pytest.raises(inkorg_oauth.Oauthfel, match="fel_anvandare"):
        inkorg_oauth.las_tillstand(tillstand, tenant_id=TENANT, user_id="u-2", lev="microsoft")
    with pytest.raises(inkorg_oauth.Oauthfel, match="fel_anvandare"):
        inkorg_oauth.las_tillstand(tillstand, tenant_id=TENANT, user_id="u-1", lev="google")
    with pytest.raises(inkorg_oauth.Oauthfel, match="gatt_ut"):
        inkorg_oauth.las_tillstand(tillstand, tenant_id=TENANT, user_id="u-1", lev="microsoft", nu=time.time() + 3600)
    kropp, signatur = tillstand.split(".")
    with pytest.raises(inkorg_oauth.Oauthfel, match="ogiltigt"):
        inkorg_oauth.las_tillstand(kropp + "A." + signatur, tenant_id=TENANT, user_id="u-1", lev="microsoft")


def test_utan_klient_finns_ingen_inloggning(monkeypatch):
    monkeypatch.setenv("INKORG_MICROSOFT_KLIENT_ID", "")
    get_settings.cache_clear()
    assert inkorg_oauth.tillgangliga() == ["google"]
    with pytest.raises(inkorg_oauth.Oauthfel, match="ej_tillganglig"):
        inkorg_oauth.starta(tenant_id=TENANT, user_id=None, lev="microsoft", syfte="leads")


def test_kalenderns_klient_racker_nar_inkorgens_saknas(monkeypatch):
    monkeypatch.setenv("INKORG_GOOGLE_KLIENT_ID", "")
    monkeypatch.setenv("KALENDER_GOOGLE_KLIENT_ID", "kal-id")
    monkeypatch.setenv("KALENDER_GOOGLE_KLIENTHEMLIGHET", "kal-hemlis")
    get_settings.cache_clear()
    assert inkorg_oauth.klient("google") == ("kal-id", "kal-hemlis")


# -- Microsofts förnyelse ---------------------------------------------------------


async def test_microsoft_loses_in_per_resurs_och_den_nya_fornyelsenyckeln_sparas():
    storage = MemoryStorage()
    lev = _Leverantor(epost="anna@bolaget.se", ny_fornyelse="fornyelse-2")
    inkorg_oauth.transport = httpx.MockTransport(lev)
    rad = await storage.upsert_mailbox(
        TENANT, provider="outlook", address="anna@bolaget.se", syfte="leads",
        secret_enc=hemligheter.kryptera({"oauth": "microsoft", "fornyelse": "fornyelse-1"}),
    )
    assert await inkorg_oauth.atkomst(rad, "skicka", storage=storage, tenant_id=TENANT) == "atkomst-1"
    data = dict(httpx.QueryParams(lev.anrop[0].content.decode()))
    assert data["scope"].startswith("https://graph.microsoft.com/Mail.Send")
    sparad = (await storage.list_mailboxes(TENANT))[0]
    assert hemligheter.dekryptera(sparad["secret_enc"])["fornyelse"] == "fornyelse-2"
    # Andra gången kommer nyckeln ur cachen, utan anrop.
    await inkorg_oauth.atkomst(rad, "skicka")
    assert len(lev.anrop) == 1


# -- Läsningen ---------------------------------------------------------------------


async def test_pollern_loggar_in_med_xoauth2(monkeypatch):
    lev = _Leverantor()
    inkorg_oauth.transport = httpx.MockTransport(lev)
    rad = {"address": GMAIL, "provider": "gmail",
           "secret_enc": hemligheter.kryptera({"oauth": "google", "fornyelse": "f"})}
    losen, fel = await poller.inloggning_for(rad, "kund-a")
    assert fel is None and losen == imap.xoauth2_losen("atkomst-1")
    assert poller.har_inloggning(rad, "kund-a")

    class _Klient:
        def __init__(self):
            self.metod = None

        def authenticate(self, metod, svar):
            self.metod = (metod, svar(b""))

        def login(self, *a):  # pragma: no cover — får inte anropas
            raise AssertionError("LOGIN med en åtkomstnyckel")

    klient = _Klient()
    imap._inloggning(klient, GMAIL, losen)
    assert klient.metod == ("XOAUTH2", f"user={GMAIL}\x01auth=Bearer atkomst-1\x01\x01".encode())


async def test_en_avvisad_nyckel_sags_som_koppla_om():
    def avvisa(request):
        return httpx.Response(400, json={"error": "invalid_grant"})

    inkorg_oauth.transport = httpx.MockTransport(avvisa)
    rad = {"address": GMAIL, "provider": "gmail",
           "secret_enc": hemligheter.kryptera({"oauth": "google", "fornyelse": "f"})}
    losen, fel = await poller.inloggning_for(rad, "kund-a")
    assert losen == "" and imap.ar_nekad(fel)


# -- Avsändaren och utskicket -------------------------------------------------------


async def _buddy_med_gmail(mejlval: str = "inkorg", lev: str = "google"):
    storage = MemoryStorage()
    item_id, thread_id, _ = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC)
    storage.tenants[TENANT].update({"slug": "kund-62efc34e", "active": True, "kraver_avtal": False, "mejlval": mejlval})
    await storage.upsert_mailbox(
        TENANT, provider=inkorg_oauth.PROVIDER[lev], address=GMAIL, syfte="leads",
        secret_enc=hemligheter.kryptera({"oauth": lev, "fornyelse": "f"}),
    )
    return storage, {"id": item_id, "thread_id": thread_id}


async def test_valet_kopplad_inkorg_skickar_fran_gmail_adressen():
    storage, post = await _buddy_med_gmail()
    val = await avsandare.valj(storage, TENANT, trad_id=post["thread_id"])
    assert val.hinder is None
    assert val.fran_adress == GMAIL and val.slag == "inkorg" and val.inkorg_id
    assert val.svarsvag == "inkorg" and val.svar_syns and not val.fran_snajpdoman
    # Ingen Reply-To när svaren ändå går till avsändaren.
    assert "reply_to" not in val.identitet()


async def test_utan_snajpdoman_racker_inkorgen(monkeypatch):
    """Snajp-adresserna är inte påslagna i main ännu: en inkorg som kan skicka
    räcker ändå."""
    monkeypatch.setenv("SNAJP_AVSANDARDOMAN", "")
    get_settings.cache_clear()
    storage, post = await _buddy_med_gmail()
    val = await avsandare.valj(storage, TENANT, trad_id=post["thread_id"])
    assert val.hinder is None and val.fran_adress == GMAIL


async def test_utan_klienten_gar_mejlet_fran_snajpadressen_som_forut(monkeypatch):
    monkeypatch.setenv("INKORG_GOOGLE_KLIENT_ID", "")
    get_settings.cache_clear()
    storage, post = await _buddy_med_gmail()
    val = await avsandare.valj(storage, TENANT, trad_id=post["thread_id"])
    assert val.fran_adress != GMAIL and val.inkorg_id is None
    assert val.svar_till == GMAIL


async def test_app_losenord_skickar_fran_inkorgen_bara_med_smtp_pa(monkeypatch):
    storage, post = await _buddy_med_gmail()
    rad = (await storage.list_mailboxes(TENANT))[0]
    rad["secret_enc"] = hemligheter.kryptera({"losenord": "abcdefghijklmnop"})
    assert inkorg_sandning.sandsatt(rad, "kund-62efc34e") is None
    monkeypatch.setenv("INKORG_SMTP_SANDNING", "true")
    get_settings.cache_clear()
    assert inkorg_sandning.sandsatt(rad, "kund-62efc34e") == "smtp"
    assert inkorg_sandning.smtp_vard("imap.gmail.com") == ("smtp.gmail.com", 587)


@pytest.mark.parametrize("lev", ["google", "microsoft"])
async def test_utskicket_gar_genom_inkorgen_och_aldrig_genom_resend(lev):
    storage, post = await _buddy_med_gmail(lev=lev)
    leverantor = _Leverantor()
    inkorg_oauth.transport = httpx.MockTransport(leverantor)

    class _Resend(ResendMailer):
        def __init__(self):
            super().__init__(api_key="x", avsandare="hej@plattform.test")
            self.anrop = 0

        async def send(self, **kw):  # pragma: no cover — får inte anropas
            self.anrop += 1
            raise AssertionError("Resend användes för ett utskick från inkorgen")

    resend = _Resend()
    utfall = await scheduler.process_due_item(storage, TENANT, post, resend, now=WITHIN_WINDOW_UTC)
    assert utfall == "sent" and resend.anrop == 0
    if lev == "google":
        (anrop,) = leverantor.sant(inkorg_sandning.GMAIL_SKICKA)
        ra = base64.urlsafe_b64decode(json.loads(anrop.content)["raw"])
    else:
        (anrop,) = leverantor.sant(inkorg_sandning.GRAPH_SKICKA)
        ra = base64.b64decode(anrop.content)
    assert anrop.headers["authorization"] == "Bearer atkomst-1"
    mejl = message_from_bytes(ra)
    assert GMAIL in mejl["From"] and mejl["To"] == "info@example.se"
    assert mejl["Reply-To"] is None and mejl["Message-ID"]
    skickat = [m for m in storage.outreach_messages[TENANT] if m.get("thread_id") == post["thread_id"]]
    assert any(m.get("fran_adress") == GMAIL for m in skickat)


# -- Återanropet i API:t ---------------------------------------------------------------


def _app(storage) -> FastAPI:
    app = FastAPI()
    app.state.storage = storage
    app.include_router(inbox_api.router)
    app.dependency_overrides[require_tenant] = lambda: {"tenant_id": TENANT, "tenant_slug": "kund-62efc34e"}
    return app


async def test_aterkomsten_sparar_kontots_adress_med_fornyelsenyckeln(monkeypatch):
    storage = MemoryStorage()
    storage.tenants[TENANT] = {"id": TENANT, "slug": "kund-62efc34e", "name": "Buddy AB"}
    inkorg_oauth.transport = httpx.MockTransport(_Leverantor())
    provade: list[tuple] = []

    async def prova(host, user, password):
        provade.append((host, user, password))
        return None

    monkeypatch.setattr(imap, "prova_inloggning", prova)
    async with AsyncClient(transport=ASGITransport(app=_app(storage)), base_url="http://t") as klient:
        start = await klient.post("/api/inbox/oauth/google/start", json={"syfte": "leads", "adress": GMAIL})
        assert start.status_code == 200, start.text
        tillstand = dict(httpx.URL(start.json()["adress"]).params)["state"]
        svar = await klient.post(
            "/api/inbox/oauth/aterkomst", json={"leverantor": "google", "kod": "kod-1", "tillstand": tillstand}
        )
        assert svar.status_code == 200, svar.text
        assert svar.json()["mailbox"]["address"] == GMAIL
        lista = await klient.get("/api/inbox/mailboxes")
    (rad,) = await storage.list_mailboxes(TENANT)
    assert rad["provider"] == "gmail" and rad["syfte"] == "leads"
    assert hemligheter.dekryptera(rad["secret_enc"]) == {"oauth": "google", "fornyelse": "fornyelse-1"}
    assert provade == [("imap.gmail.com", GMAIL, imap.xoauth2_losen("atkomst-1"))]
    (listrad,) = lista.json()["mailboxes"]
    assert listrad["kan_synka"] and listrad["inloggning"] == "google" and listrad["skickar_fran"]
    # Lösenord och nycklar lämnar aldrig API:t.
    assert "fornyelse" not in lista.text and "atkomst" not in lista.text


async def test_aterkomsten_med_ett_annat_kunds_tillstand_nekas():
    storage = MemoryStorage()
    storage.tenants[TENANT] = {"id": TENANT, "slug": "kund-62efc34e"}
    tillstand = dict(httpx.URL(
        inkorg_oauth.starta(tenant_id="annan", user_id=None, lev="google", syfte="leads")
    ).params)["state"]
    async with AsyncClient(transport=ASGITransport(app=_app(storage)), base_url="http://t") as klient:
        svar = await klient.post(
            "/api/inbox/oauth/aterkomst", json={"leverantor": "google", "kod": "k", "tillstand": tillstand}
        )
    assert svar.status_code == 403 and svar.json()["detail"]["kod"] == "fel_anvandare"
    assert await storage.list_mailboxes(TENANT) == []


async def test_upptackten_erbjuder_inloggningen_och_outlook_utan_app_losenord():
    storage = MemoryStorage()
    async with AsyncClient(transport=ASGITransport(app=_app(storage)), base_url="http://t") as klient:
        gmail = (await klient.get("/api/inbox/mailboxes/upptack", params={"adress": GMAIL})).json()
        outlook = (await klient.get("/api/inbox/mailboxes/upptack", params={"adress": "anna@hotmail.com"})).json()
    assert gmail["inloggning"] == "google" and gmail["app_losenord"] is True
    assert outlook["inloggning"] == "microsoft" and outlook["app_losenord"] is False


# -- Hela kedjan, som Buddy går den ---------------------------------------------------


async def test_buddy_kopplar_gmail_och_utskicket_gar_fran_gmail_hela_vagen(monkeypatch):
    """Sebbe 2026-12-08: "Se till att det verkligen fungerar att koppla." Från en kund
    utan avsändare, som main i dag (ingen Snajp-domän): inloggningen startas, Google
    svarar, inkorgen sparas, kunden väljer Kopplad inkorg och nästa utskick går från
    Gmail-adressen genom Gmail API. Varje steg genom samma API som webben anropar."""
    from app.api import mejl as mejl_api
    from app.api.deps import require_mejlratt

    monkeypatch.setenv("SNAJP_AVSANDARDOMAN", "")
    get_settings.cache_clear()
    storage = MemoryStorage()
    item_id, thread_id, _ = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC)
    storage.tenants[TENANT].update(
        {"slug": "kund-62efc34e", "name": "Buddy AB", "active": True, "kraver_avtal": False, "mejlval": None}
    )
    leverantor = _Leverantor()
    inkorg_oauth.transport = httpx.MockTransport(leverantor)

    async def prova(host, user, password):
        return None

    monkeypatch.setattr(imap, "prova_inloggning", prova)
    app = _app(storage)
    app.include_router(mejl_api.router)
    app.dependency_overrides[require_mejlratt] = lambda: {"tenant_id": TENANT, "tenant_slug": "kund-62efc34e"}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as klient:
        fore = (await klient.get("/api/mejl")).json()
        # Före: ingen avsändare, men inloggningen erbjuds hos båda.
        assert fore["idag"]["fran_adress"] is None and fore["idag"]["hinder"]
        assert sorted(fore["satt"]["inkorg"]["inloggning"]) == ["google", "microsoft"]

        start = await klient.post("/api/inbox/oauth/google/start", json={"syfte": "leads", "adress": GMAIL})
        assert start.status_code == 200, start.text
        tillstand = dict(httpx.URL(start.json()["adress"]).params)["state"]
        aterkomst = await klient.post(
            "/api/inbox/oauth/aterkomst", json={"leverantor": "google", "kod": "kod-1", "tillstand": tillstand}
        )
        assert aterkomst.status_code == 200, aterkomst.text

        val = await klient.put("/api/mejl/val", json={"mejlval": "inkorg"})
        assert val.status_code == 200, val.text
        efter = val.json()
    # Efter: mejlen går från Gmail-adressen, och svaren kommer till inkorgen.
    assert efter["idag"]["fran_adress"] == GMAIL and not efter["idag"]["hinder"]
    assert efter["satt"]["inkorg"]["klar"] and efter["satt"]["inkorg"]["fran_inkorgen"]
    assert efter["satt"]["inkorg"]["inkorgar"] == [GMAIL]

    class _Resend(ResendMailer):
        def __init__(self):
            super().__init__(api_key="x", avsandare="hej@plattform.test")

        async def send(self, **kw):  # pragma: no cover — får inte anropas
            raise AssertionError("Resend användes för ett utskick från inkorgen")

    utfall = await scheduler.process_due_item(
        storage, TENANT, {"id": item_id, "thread_id": thread_id}, _Resend(), now=WITHIN_WINDOW_UTC
    )
    assert utfall == "sent"
    (anrop,) = leverantor.sant(inkorg_sandning.GMAIL_SKICKA)
    mejl = message_from_bytes(base64.urlsafe_b64decode(json.loads(anrop.content)["raw"]))
    assert GMAIL in mejl["From"] and mejl["To"] == "info@example.se"


async def test_buddy_i_main_app_losenord_sager_vilket_steg_som_saknas(monkeypatch):
    """Buddy 2026-12-10, main: Gmail kopplad med app-lösenord, SMTP spärrat hos
    Railway och inga Snajp-adresser. Inkorgen tar emot svaren men kan inte
    skicka. Beskedet ska säga att det är Google-inloggningen som saknas, och
    inkorgsraden ska erbjuda den. Inloggningen på samma adress ersätter
    sedan app-lösenordet, och mejlen går från adressen."""
    from app.leads import beredskap

    monkeypatch.setenv("SNAJP_AVSANDARDOMAN", "")
    get_settings.cache_clear()
    storage, post = await _buddy_med_gmail()
    rad = (await storage.list_mailboxes(TENANT))[0]
    rad.update({"provider": "gmail", "imap_host": "imap.gmail.com",
                "secret_enc": hemligheter.kryptera({"losenord": "abcdefghijklmnop"})})

    val = await avsandare.valj(storage, TENANT, trad_id=post["thread_id"])
    assert val.hinder == avsandare.HINDER_SAKNAS
    svar = await beredskap.utskicksberedskap(storage, TENANT)
    avs = next(k for k in svar["krav"] if k["nyckel"] == "avsandare")
    assert avs["uppfyllt"] is False
    assert GMAIL in avs["lage"]["sv"] and "Logga in med Google" in avs["lage"]["sv"]
    assert "Sign in with Google" in avs["lage"]["en"]

    async with AsyncClient(transport=ASGITransport(app=_app(storage)), base_url="http://t") as klient:
        lista = (await klient.get("/api/inbox/mailboxes")).json()["mailboxes"]
    assert lista[0]["skickar_fran"] is False and lista[0]["kan_logga_in"] == "google"
    assert lista[0]["syfte"] == "leads"

    # Efter inloggningen: samma rad, nu med Google-nyckeln, och mejlen går från adressen.
    await storage.upsert_mailbox(
        TENANT, provider="gmail", address=GMAIL, syfte="leads",
        secret_enc=hemligheter.kryptera({"oauth": "google", "fornyelse": "f"}),
    )
    assert len(await storage.list_mailboxes(TENANT)) == 1
    val = await avsandare.valj(storage, TENANT, trad_id=post["thread_id"])
    assert val.hinder is None and val.fran_adress == GMAIL
    async with AsyncClient(transport=ASGITransport(app=_app(storage)), base_url="http://t") as klient:
        lista = (await klient.get("/api/inbox/mailboxes")).json()["mailboxes"]
    assert lista[0]["skickar_fran"] is True and lista[0]["kan_logga_in"] is None


async def test_utan_google_klienten_sager_beskedet_inte_logga_in(monkeypatch):
    from app.leads import beredskap

    monkeypatch.setenv("SNAJP_AVSANDARDOMAN", "")
    monkeypatch.setenv("INKORG_GOOGLE_KLIENT_ID", "")
    get_settings.cache_clear()
    storage, _ = await _buddy_med_gmail()
    rad = (await storage.list_mailboxes(TENANT))[0]
    rad["secret_enc"] = hemligheter.kryptera({"losenord": "abcdefghijklmnop"})
    svar = await beredskap.utskicksberedskap(storage, TENANT)
    avs = next(k for k in svar["krav"] if k["nyckel"] == "avsandare")
    assert "Logga in med" not in avs["lage"]["sv"] and "kan inte skicka" in avs["lage"]["sv"]
