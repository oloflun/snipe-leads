"""Email-pipelinen: ingest, triage, regler, granskningsflöde och isolation."""

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import CATEGORIES, get_settings
from app.main import app

settings = get_settings()
DEMO = {"X-API-Key": settings.snajp_demo_api_key}
MASTER = {"X-API-Key": settings.snajp_master_api_key}


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _client():
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


@pytest.mark.anyio
async def test_mock_seed_triages_and_creates_drafts():
    """Urvalet roterar, så testet prövar EGENSKAPER och inte enskilda ämnen.

    Det gamla testet läste ut tre bestämda ämnesrader ur inkorgen. Det gick
    bara att skriva så länge "Hämta testmail" gav exakt samma sex mail varje
    gång — vilket var precis felet: kunden fick ingen ny lista när de tryckte
    igen. Kontraktet är numera blandningen, och det är den som testas.

    Antalet är inte heller en siffra i testet längre. Seedningen ger ETT ärende
    per fack, för att en kund som klickar sig runt bland facken annars hittar
    tomma flikar och drar slutsatsen att sorteringen inte fungerar. Ändras
    antalet fack ändras antalet mail, och ett test som pinnat 6 hade fallit av
    fel skäl.
    """
    async with app.router.lifespan_context(app):
        async with _client() as client:
            seeded = await client.post("/api/inbox/mock", headers=DEMO)
            assert seeded.status_code == 201
            assert seeded.json()["ingested"] == len(CATEGORIES)

            emails = (await client.get("/api/inbox", headers=DEMO)).json()["emails"]
            assert len(emails) == len(CATEGORIES)

            # Blandat utfall: minst ett ärende som når en människa, och minst
            # ett där agenten faktiskt skrivit ett svar. En inkorg där allt är
            # eskalerat visar inte en agent som vägrar gissa — den visar en
            # produkt som inte fungerar.
            statusar = {e["status"] for e in emails}
            assert "escalated" in statusar
            assert statusar & {"awaiting_approval", "auto_sent"}

            besvarade = [e for e in emails if e["status"] == "awaiting_approval"]
            assert all(e["draft"]["content"] for e in besvarade)

            # Alla klassificeringar har konfidens + motivering (beslutslogg).
            assert all(e["classification"]["confidence"] > 0 for e in emails)
            assert all(e["classification"]["reasoning"] for e in emails)


@pytest.mark.anyio
async def test_mock_seed_replaces_previous_batch():
    """Andra klicket BYTER UT inkorgen, det fyller inte på den.

    Endpointen lade förut till sex nya mail med nya id:n varje gång. Uppmätt
    följd: listan växte, innehållet var detsamma, och den enda vägen till en
    ren demo var att skapa en ny arbetsyta.
    """
    async with app.router.lifespan_context(app):
        async with _client() as client:
            await client.post("/api/inbox/mock", headers=DEMO)
            forsta = (await client.get("/api/inbox", headers=DEMO)).json()["emails"]

            andra_svar = await client.post("/api/inbox/mock", headers=DEMO)
            assert andra_svar.json()["removed"] == len(forsta)

            andra = (await client.get("/api/inbox", headers=DEMO)).json()["emails"]
            assert len(andra) == len(CATEGORIES)
            assert {e["id"] for e in forsta}.isdisjoint({e["id"] for e in andra})


@pytest.mark.anyio
async def test_email_detail_has_attachments_and_decision_log():
    """Bilagan ingestas explicit i stället för att letas upp i testmailen.

    Ett av mailen i poolen har en skärmdump, men urvalet roterar — att leta
    efter just det mailet hade gett ett test som faller ungefär varannan
    körning. Ingest-vägen ger samma pipeline med känd indata.
    """
    async with app.router.lifespan_context(app):
        async with _client() as client:
            skapad = await client.post(
                "/api/inbox/ingest",
                headers=DEMO,
                json={
                    "from": "anna@example.com",
                    "from_name": "Anna Lindqvist",
                    "subject": "Kan inte logga in på mitt konto",
                    "body": "Får ett felmeddelande vid inloggning. Bifogar skärmdump.",
                    "attachments": [
                        {
                            "filename": "skarmdump-fel.png",
                            "content_type": "image/png",
                            "data_url": (
                                "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAAB"
                                "CAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
                            ),
                        }
                    ],
                },
            )
            assert skapad.status_code == 201

            detail = (
                await client.get(f"/api/inbox/{skapad.json()['email_id']}", headers=DEMO)
            ).json()
            assert detail["attachments"][0]["is_image"] is True
            events = [d["event"] for d in detail["decisions"]]
            assert events[0] == "received"
            assert "classified" in events
            assert "draft_created" in events


@pytest.mark.anyio
async def test_approve_with_edit_sends_and_logs_review():
    async with app.router.lifespan_context(app):
        async with _client() as client:
            await client.post("/api/inbox/mock", headers=DEMO)
            emails = (await client.get("/api/inbox", headers=DEMO)).json()["emails"]
            pending = next(e for e in emails if e["status"] == "awaiting_approval")
            draft_id = pending["draft"]["id"]

            approved = await client.post(
                f"/api/drafts/{draft_id}/approve",
                headers=DEMO,
                json={"edited_content": "Hej! Redigerat svar från människa."},
            )
            assert approved.status_code == 200
            assert approved.json()["edited"] is True

            detail = (await client.get(f"/api/inbox/{pending['id']}", headers=DEMO)).json()
            assert detail["status"] == "sent"
            assert detail["draft"]["status"] == "approved"
            assert "approved_and_sent" in [d["event"] for d in detail["decisions"]]

            # Dubbelgodkännande blockeras.
            again = await client.post(
                f"/api/drafts/{draft_id}/approve", headers=DEMO, json={}
            )
            assert again.status_code == 409


@pytest.mark.anyio
async def test_auto_rule_sends_without_approval():
    """Leveransärendet ingestas explicit — se testet ovan om varför."""
    async with app.router.lifespan_context(app):
        async with _client() as client:
            rule = await client.put(
                "/api/rules", headers=DEMO, json={"category": "leverans", "mode": "auto"}
            )
            assert rule.status_code == 200

            skapad = await client.post(
                "/api/inbox/ingest",
                headers=DEMO,
                json={
                    "from": "johan@example.com",
                    "from_name": "Johan Berg",
                    "subject": "Var är mitt paket?",
                    "body": (
                        "Beställde för en vecka sedan och spårningen har inte "
                        "uppdaterats på fyra dagar. När kommer paketet?"
                    ),
                },
            )
            assert skapad.status_code == 201
            email_id = skapad.json()["email_id"]

            paket = (await client.get(f"/api/inbox/{email_id}", headers=DEMO)).json()
            assert paket["status"] == "auto_sent"
            assert paket["draft"]["auto"] is True
            assert "auto_sent" in [d["event"] for d in paket["decisions"]]


@pytest.mark.anyio
async def test_takeover_and_dedupe():
    async with app.router.lifespan_context(app):
        async with _client() as client:
            first = await client.post(
                "/api/inbox/ingest",
                headers=DEMO,
                json={
                    "from": "kund@example.com",
                    "subject": "Var är paketet",
                    "body": "Min leverans är försenad.",
                    "provider_message_id": "ext-123",
                },
            )
            assert first.status_code == 201
            email_id = first.json()["email_id"]

            duplicate = await client.post(
                "/api/inbox/ingest",
                headers=DEMO,
                json={
                    "from": "kund@example.com",
                    "subject": "Var är paketet",
                    "body": "Min leverans är försenad.",
                    "provider_message_id": "ext-123",
                },
            )
            assert duplicate.status_code == 409

            taken = await client.post(f"/api/inbox/{email_id}/takeover", headers=DEMO)
            assert taken.status_code == 200
            detail = (await client.get(f"/api/inbox/{email_id}", headers=DEMO)).json()
            assert detail["status"] == "taken_over"
            assert detail["draft"]["status"] == "rejected"


@pytest.mark.anyio
async def test_inbox_is_tenant_isolated():
    async with app.router.lifespan_context(app):
        async with _client() as client:
            created = await client.post(
                "/api/keys", headers=MASTER, json={"tenant_name": "Annan Butik AB"}
            )
            key_b = {"X-API-Key": created.json()["api_key"]}

            await client.post("/api/inbox/mock", headers=DEMO)
            inbox_a = (await client.get("/api/inbox", headers=DEMO)).json()["emails"]
            inbox_b = (await client.get("/api/inbox", headers=key_b)).json()["emails"]
            assert len(inbox_a) == len(CATEGORIES)
            assert inbox_b == []

            # Tenant B kan inte läsa eller ta över A:s mail.
            stolen = await client.get(f"/api/inbox/{inbox_a[0]['id']}", headers=key_b)
            assert stolen.status_code == 404
            takeover = await client.post(
                f"/api/inbox/{inbox_a[0]['id']}/takeover", headers=key_b
            )
            assert takeover.status_code == 404


@pytest.mark.anyio
async def test_faktagrinden_stoppar_autosvar_med_ostodd_uppgift():
    """2026-10-06: mejlvägen saknade chattens faktagrind. Ett utkast med en
    uppgift som inte står i underlaget (här ett påhittat telefonnummer) får
    aldrig skickas automatiskt — det går till granskningskön."""
    from unittest.mock import patch

    async def fake_triage(storage, tenant_id, email, image_urls, profil="", foretagsnamn="", **_):
        artiklar = [{"title": "Frakt", "content": "Standardfrakt tar 2-4 vardagar.", "similarity": 0.9}]
        return (
            {
                "category": "leverans", "category_label": "Leverans", "priority": "normal",
                "sentiment": 0.6, "confidence": 0.99, "escalate": False,
                "escalation_reason": None, "reasoning": "test",
                "draft_body": "Standardfrakt tar 2-4 vardagar. Ring oss på 08-123 45 67.",
                "model": "test", "beslut": "SVARA",
            },
            artiklar,
        )

    async with app.router.lifespan_context(app):
        async with _client() as client:
            await client.put("/api/rules", headers=DEMO, json={"category": "leverans", "mode": "auto"})
            with patch("app.email_pipeline.processor._triage_email", new=fake_triage):
                skapad = await client.post(
                    "/api/inbox/ingest",
                    headers=DEMO,
                    json={"from": "lena@example.com", "subject": "Frakt", "body": "Hur lång är frakten?"},
                )
            assert skapad.status_code == 201
            mejl = (await client.get(f"/api/inbox/{skapad.json()['email_id']}", headers=DEMO)).json()
            assert mejl["status"] != "auto_sent"
            assert mejl["draft"]["auto"] is False
            handelser = [d["event"] for d in mejl["decisions"]]
            assert "faktagrind" in handelser


@pytest.mark.anyio
async def test_eskalerat_mejl_ger_notis_till_kunden_och_snajp():
    """Planen 2026-12-04, del B steg 6: mejlvägens eskalering gör som chatten
    (Snajps prioriterade mejl) och ger kundens användare sin notis."""
    from unittest.mock import AsyncMock, patch

    async def fake_triage(storage, tenant_id, email, image_urls, profil="", foretagsnamn="", **_):
        return (
            {
                "category": "garanti", "category_label": "Garanti", "priority": "high",
                "sentiment": 0.2, "confidence": 0.4, "escalate": True,
                "escalation_reason": "Kunden kräver ersättning.", "reasoning": "test",
                "draft_body": None, "model": "test", "beslut": "ESKALERA",
            },
            [],
        )

    kundnotis = AsyncMock(return_value=1)
    snajp = AsyncMock(return_value=True)
    async with app.router.lifespan_context(app):
        async with _client() as client:
            with (
                patch("app.email_pipeline.processor._triage_email", new=fake_triage),
                patch("app.notifications.kundnotis.skicka_kundnotis", new=kundnotis),
                patch("app.notifications.prioriterat_mejl.skicka_prioriterat", new=snajp),
            ):
                skapad = await client.post(
                    "/api/inbox/ingest",
                    headers=DEMO,
                    json={"from": "olle@example.com", "subject": "Trasig", "body": "Jag vill ha pengarna tillbaka."},
                )
    assert skapad.status_code == 201 and skapad.json()["action"] == "escalated"
    email_id = skapad.json()["email_id"]
    kundnotis.assert_awaited_once()
    assert kundnotis.await_args.kwargs["handelse"] == "escalation"
    assert kundnotis.await_args.kwargs["objekt"] == email_id
    assert email_id in kundnotis.await_args.kwargs["vag"]
    snajp.assert_awaited_once()
    # Snajps mejl bär aldrig kundens text.
    assert "pengarna" not in str(snajp.await_args)


@pytest.mark.anyio
async def test_kontomejl_hamnar_i_att_hantera_utan_utkast_och_ger_notis():
    """Planen 2026-12-04, del C: påminnelsen om provperioden fick ett utkast
    med paketpriser. Nu går den till Att hantera, utan utkast och utan modell,
    och kundens användare (account_mail) och Snajp får notis."""
    from unittest.mock import AsyncMock, patch

    triage = AsyncMock(side_effect=AssertionError("kontomejlet ska aldrig nå triagen"))
    kundnotis = AsyncMock(return_value=1)
    snajp = AsyncMock(return_value=True)
    async with app.router.lifespan_context(app):
        async with _client() as client:
            with (
                patch("app.email_pipeline.processor._triage_email", new=triage),
                patch("app.notifications.kundnotis.skicka_kundnotis", new=kundnotis),
                patch("app.notifications.prioriterat_mejl.skicka_prioriterat", new=snajp),
            ):
                skapad = await client.post(
                    "/api/inbox/ingest",
                    headers=DEMO,
                    json={
                        "from": "support@leverantor.example", "subject": "Er provperiod hos Snajp går ut imorgon",
                        "body": "Hej! Er provperiod går ut imorgon. Paketen kostar 990 kr i månaden.",
                        "automatutskick": True,
                    },
                )
            assert skapad.status_code == 201 and skapad.json()["action"] == "att_hantera"
            mejl = (await client.get(f"/api/inbox/{skapad.json()['email_id']}", headers=DEMO)).json()
    assert mejl["status"] == "att_hantera" and mejl["klass"] == "kontomejl"
    assert mejl["draft"] is None
    assert mejl["classification"]["priority"] == "high"
    assert "kontomejl" in [d["event"] for d in mejl["decisions"]]
    triage.assert_not_awaited()
    assert kundnotis.await_args.kwargs["handelse"] == "account_mail"
    snajp.assert_awaited_once()
    assert "990" not in str(snajp.await_args) and "provperiod går ut" not in str(snajp.await_args)


# -- Svarsspråket (planen 2026-12-04, del D) ---------------------------------


def _sprakfake(fangat: dict, *, utkast: str, artiklar=True, eskalera=False):
    """Triagen utan modell: fångar svarsspråket processorn skickar, och ger
    ett utkast med en hälsning och en avslutning som koden ska byta ut."""

    async def fake_triage(storage, tenant_id, email, image_urls, profil="", foretagsnamn="", *, sprak="sv"):
        fangat["sprak"] = sprak
        underlag = [{"title": "Frakt", "content": "Standard delivery takes 2-4 working days. "
                     "Standardfrakt tar 2-4 vardagar.", "similarity": 0.9}] if artiklar else []
        return (
            {
                "category": "leverans", "category_label": "Leverans", "priority": "normal",
                "sentiment": 0.7, "confidence": 0.99, "escalate": eskalera,
                "escalation_reason": "test" if eskalera else None, "reasoning": "test",
                "draft_body": utkast, "model": "test", "beslut": "ESKALERA" if eskalera else "SVARA",
            },
            underlag,
        )

    return fake_triage


async def _ingest_med_sprak(client, fake, mejl: dict, *, sprakval: str | None = None, regel: str = "draft"):
    from unittest.mock import patch

    from app.config import DEFAULT_TENANT_ID

    storage = app.state.storage
    await client.put("/api/rules", headers=DEMO, json={"category": "leverans", "mode": regel})
    if sprakval:
        await storage.set_agent_settings(DEFAULT_TENANT_ID, agent_type="support", settings={"sprak": sprakval})
    try:
        with patch("app.email_pipeline.processor._triage_email", new=fake):
            skapad = await client.post("/api/inbox/ingest", headers=DEMO, json=mejl)
    finally:
        if sprakval:
            await storage.set_agent_settings(DEFAULT_TENANT_ID, agent_type="support", settings={})
        await client.put("/api/rules", headers=DEMO, json={"category": "leverans", "mode": "draft"})
    assert skapad.status_code == 201
    return (await client.get(f"/api/inbox/{skapad.json()['email_id']}", headers=DEMO)).json()


_ENGELSKT_MEJL = {
    "from": "john@customer.example", "from_name": "John Smith", "subject": "Delivery time",
    "body": "Hi, how long does delivery take? I would like to know when my order will arrive.",
}


@pytest.mark.anyio
async def test_engelskt_mejl_ger_engelskt_utkast_med_engelsk_halsning_och_avslutning():
    fangat: dict = {}
    fake = _sprakfake(fangat, utkast="Hello John,\n\nStandard delivery takes 2-4 working days.\n\nKind regards,\nSnajp Support")
    async with app.router.lifespan_context(app):
        async with _client() as client:
            mejl = await _ingest_med_sprak(client, fake, _ENGELSKT_MEJL)
    assert fangat["sprak"] == "en"
    utkast = mejl["draft"]["content"]
    assert utkast.startswith("Hi John,\n\n")
    assert "\n\nKind regards,\n" in utkast
    assert "Hej" not in utkast and "Vänliga hälsningar" not in utkast
    # Exakt en hälsning och en avslutning: modellens egna är bortplockade.
    assert utkast.count("Kind regards,") == 1 and "Hello John" not in utkast
    klassad = next(d for d in mejl["decisions"] if d["event"] == "classified")
    assert klassad["detail"]["svarsprak"] == "en"


@pytest.mark.anyio
async def test_alltid_svenska_ger_svenskt_utkast_aven_pa_engelskt_mejl():
    fangat: dict = {}
    fake = _sprakfake(fangat, utkast="Standardfrakt tar 2-4 vardagar.")
    async with app.router.lifespan_context(app):
        async with _client() as client:
            mejl = await _ingest_med_sprak(client, fake, _ENGELSKT_MEJL, sprakval="svenska")
    assert fangat["sprak"] == "sv"
    utkast = mejl["draft"]["content"]
    assert utkast.startswith("Hej John!") and "Vänliga hälsningar," in utkast


@pytest.mark.anyio
async def test_svenskt_mejl_med_nagra_engelska_ord_ger_svenskt_utkast():
    fangat: dict = {}
    fake = _sprakfake(fangat, utkast="Standardfrakt tar 2-4 vardagar.")
    mejl_in = {
        "from": "eva@kund.example", "from_name": "Eva Ek", "subject": "Leveranstid",
        "body": "Hej! How long tar leveransen? Jag vill ha min order before helgen, thanks.",
    }
    async with app.router.lifespan_context(app):
        async with _client() as client:
            mejl = await _ingest_med_sprak(client, fake, mejl_in)
    assert fangat["sprak"] == "sv"
    assert mejl["draft"]["content"].startswith("Hej Eva!")


@pytest.mark.anyio
async def test_engelsk_begaran_om_en_manniska_eskalerar_pa_mejlvagen():
    """Punkt 10: den engelska AI-upplysningen lovar en människa på begäran.
    Regeln är 'auto' och triagen ser ingen eskalering: koden ska ändå ta det."""
    fangat: dict = {}
    fake = _sprakfake(fangat, utkast="Standard delivery takes 2-4 working days.")
    mejl_in = {
        "from": "kate@customer.example", "from_name": "Kate Brown", "subject": "Delivery",
        "body": "I'd rather talk to a real person about my delivery. Can you connect me to someone?",
    }
    async with app.router.lifespan_context(app):
        async with _client() as client:
            mejl = await _ingest_med_sprak(client, fake, mejl_in, regel="auto")
    assert mejl["status"] == "escalated"
    assert mejl["draft"]["auto"] is False
    eskalerad = next(d for d in mejl["decisions"] if d["event"] == "escalated")
    assert "människa" in eskalerad["detail"]["reason"]
    utkast = mejl["draft"]["content"]
    assert utkast.startswith("Hi Kate,") and "Kind regards," in utkast
    assert "one of our staff" in utkast


@pytest.mark.anyio
async def test_engelskt_autosvar_bar_engelsk_ai_upplysning():
    """INV-AI-001 håller på engelska: autosvaret bär upplysningen på svarets språk."""
    from app.email_pipeline.processor import AI_UPPLYSNING

    fangat: dict = {}
    fake = _sprakfake(fangat, utkast="Standard delivery takes 2-4 working days.")
    async with app.router.lifespan_context(app):
        async with _client() as client:
            mejl = await _ingest_med_sprak(client, fake, _ENGELSKT_MEJL, regel="auto")
    assert mejl["status"] == "auto_sent"
    utkast = mejl["draft"]["content"]
    assert utkast.rstrip().endswith(AI_UPPLYSNING["en"])
    assert AI_UPPLYSNING["sv"] not in utkast


@pytest.mark.anyio
async def test_engelskt_mejl_utan_traff_far_den_fasta_texten_pa_engelska():
    fangat: dict = {}
    fake = _sprakfake(fangat, utkast="", artiklar=False)
    async with app.router.lifespan_context(app):
        async with _client() as client:
            mejl = await _ingest_med_sprak(client, fake, _ENGELSKT_MEJL)
    assert mejl["status"] == "escalated"
    assert "I never guess" in mejl["draft"]["content"]
    assert "Tack" not in mejl["draft"]["content"]


def test_reservamnet_foljer_svarets_sprak():
    from app.email_pipeline.sender import _svarsamne

    assert _svarsamne("", "en") == "Re: your enquiry"
    assert _svarsamne(None, "sv") == "Re: ert ärende"
    assert _svarsamne("Delivery", "en") == "Re: Delivery"
