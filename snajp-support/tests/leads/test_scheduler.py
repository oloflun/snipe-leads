"""Bakgrundskön (Del J): process_due_item är den ENDA kodvägen som får
sätta status='sent' — grindarna körs igen här, inte bara vid köning."""

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.leads.scheduler import process_all_due, process_due_item
from app.storage.memory import MemoryStorage

TENANT = "tenant-a"


@pytest.fixture
def anyio_backend():
    return "asyncio"


class _FakeSendProvider:
    def __init__(self):
        self.sent: list[dict] = []

    async def send(self, *, to: str, subject: str, body: str) -> None:
        self.sent.append({"to": to, "subject": subject, "body": body})


#: En brödtext som passerar send_guard regel 1 och 2 (avsändaridentifikation
#: och avregistreringslänk). Testerna i den här filen mäter SCHEMALÄGGAREN, så
#: de behöver ett mejl som spärrarna släpper igenom — annars hade de mätt
#: send_guard i stället, och den har sina egna tester i test_send_guard.py.
GODKAND_BRODTEXT = """Hej, jag såg en signal som gör tajmingen relevant.

Testbolaget AB · Org.nr 556000-0000 · Testgatan 1, 111 22 Stockholm
Hur vi behandlar personuppgifter: https://testbolaget.example/integritetspolicy
Avregistrera dig: https://testbolaget.example/avregistrera?t=abc
"""


def _seed(storage: MemoryStorage, *, scheduled_at, language_state="sv", humanizer_variant="snajp:humanizer-svenska", last_inbound_at=None, autonomy="first_contact", body=GODKAND_BRODTEXT):
    # autonomy default 'first_contact' här, inte 'draft': testerna nedan mäter
    # SÄNDNINGSVÄGEN, och med produktionsdefaulten 'draft' hade de mätt
    # autonomigrinden i stället. Draft-beteendet har egna tester längst ned.
    storage.agent_settings[(TENANT, "leads")] = {"autonomy": autonomy}
    # send_guard regel 1 läser avsändaridentiteten ur tenanten, och regel 6
    # kräver att de tre första utskicken redan är gjorda för att inte tvinga
    # allt till granskning.
    storage.tenants[TENANT] = {
        "id": TENANT,
        "name": "Testbolaget AB",
        "company_name": "Testbolaget AB",
        "orgnr": "556000-0000",
        "postal_address": "Testgatan 1, 111 22 Stockholm",
        "created_at": scheduled_at - timedelta(days=365),
    }
    for _ in range(3):
        storage.outreach_messages.setdefault(TENANT, []).append(
            {
                "id": str(uuid.uuid4()),
                "thread_id": "historik",
                "direction": "outbound",
                "sent_at": scheduled_at - timedelta(days=200),
                "body": "",
                "subject": "",
                "humanizer_variant": humanizer_variant,
            }
        )
    thread_id = str(uuid.uuid4())
    message_id = str(uuid.uuid4())
    item_id = str(uuid.uuid4())

    storage.outreach_threads.setdefault(TENANT, {})[thread_id] = {
        "id": thread_id,
        "language_state": language_state,
        "last_inbound_at": last_inbound_at,
        # En funktionsadress: GODKAND_BRODTEXT har den korta foten, och
        # sedan 2026-11-17 är varje lokaldel utanför funktionslistan personlig
        # (prospect@ hade krävt art. 14-foten i regel 4).
        "prospect_email": "info@example.se",
    }
    storage.outreach_messages.setdefault(TENANT, []).append(
        {
            "id": message_id,
            "thread_id": thread_id,
            "direction": "outbound",
            "sent_at": None,
            "body": body,
            "subject": "En idé till er",
            "humanizer_variant": humanizer_variant,
        }
    )
    storage.send_queue.setdefault(TENANT, []).append(
        {
            "id": item_id,
            "thread_id": thread_id,
            "scheduled_at": scheduled_at,
            "status": "queued",
            "gate_checks": {},
        }
    )
    return item_id, thread_id, message_id


# En onsdag inom kallt-utskick-fönstret respektive utanför det, i UTC (för
# att matcha datetime.now(timezone.utc) i scheduler.py).
WITHIN_WINDOW_UTC = datetime(2026, 8, 12, 8, 0, tzinfo=timezone.utc)  # 10:00 CEST
OUTSIDE_WINDOW_UTC = datetime(2026, 8, 12, 20, 0, tzinfo=timezone.utc)  # 22:00 CEST


@pytest.mark.anyio
async def test_sends_and_marks_message_and_queue_item_when_gates_pass(monkeypatch):
    storage = MemoryStorage()
    item_id, thread_id, message_id = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC)
    provider = _FakeSendProvider()

    outcome = await process_due_item(storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider, now=WITHIN_WINDOW_UTC)

    assert outcome == "sent"
    assert provider.sent == [
        {
            "to": "info@example.se",
            "subject": "En idé till er",
            "body": GODKAND_BRODTEXT,
        }
    ]
    message = next(m for m in storage.outreach_messages[TENANT] if m["id"] == message_id)
    assert message["sent_at"] == WITHIN_WINDOW_UTC
    queue_item = next(i for i in storage.send_queue[TENANT] if i["id"] == item_id)
    assert queue_item["status"] == "sent"


@pytest.mark.anyio
async def test_levererande_provider_lagger_kopia_i_skickat(monkeypatch):
    """Efter en RIKTIG sändning läggs en kopia i tenantens Skickat-mapp
    (IMAP APPEND). _FakeSendProvider saknar levererar-attributet och räknas
    som icke-levererande — testet ovan verifierar därmed samtidigt att en
    simulerad sändning inte lämnar någon kopia."""
    from app.email_pipeline import skickatkopia

    storage = MemoryStorage()
    item_id, thread_id, _ = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC)

    anrop: list[dict] = []

    async def fejk_kopia(storage_, tenant_id, *, till, amne, brodtext, fran="", syfte="support", **_):
        assert syfte == "leads"  # leadsutskick hör hemma i leadsinkorgen (084)
        anrop.append({"tenant_id": tenant_id, "till": till, "amne": amne, "fran": fran})
        return None

    monkeypatch.setattr(skickatkopia, "kopiera_till_skickat", fejk_kopia)

    class _Levererande:
        """En sändare som levererar på riktigt tar avsändaren (INV-AVS-001):
        sedan P2 går kopian med kundens avsändare, inte med plattformens."""

        levererar = True
        avsandare = "plattform@snajp.test"

        def __init__(self):
            self.sent: list[dict] = []

        async def send(self, *, to, subject, body, from_email=None, from_name=None, reply_to=None):
            self.sent.append({"to": to, "from_email": from_email})

    provider = _Levererande()

    outcome = await process_due_item(storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider, now=WITHIN_WINDOW_UTC)

    assert outcome == "sent"
    kundens = provider.sent[0]["from_email"]
    assert kundens and kundens.endswith("@utskick.test") and kundens != provider.avsandare
    assert anrop == [
        {"tenant_id": TENANT, "till": "info@example.se", "amne": "En idé till er", "fran": kundens}
    ]


@pytest.mark.anyio
async def test_levererande_provider_utan_avsandare_far_aldrig_ett_kundutskick():
    """INV-AVS-001: en sändare som levererar men inte kan ta `from_email`
    skulle skicka från sin egen adress (plattformens). Den får inget mejl."""
    storage = MemoryStorage()
    item_id, thread_id, message_id = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC)
    provider = _FakeSendProvider()
    provider.levererar = True

    with pytest.raises(RuntimeError, match="avsändare"):
        await process_due_item(storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider, now=WITHIN_WINDOW_UTC)

    assert provider.sent == []
    message = next(m for m in storage.outreach_messages[TENANT] if m["id"] == message_id)
    assert not message.get("sent_at")


@pytest.mark.anyio
async def test_skickatkopian_bar_samma_html_och_namn_som_utskicket(monkeypatch):
    """Anton 2026-11-23: mottagaren fick signaturen med logotypen, men kopian
    i Skickat var ren text från adressen utan namn, så det såg ut som att
    loggan saknades i utskicket. Kopian får nu samma HTML-del och samma
    avsändarnamn som gick till mottagaren."""
    from app.email_pipeline import skickatkopia

    storage = MemoryStorage()
    item_id, thread_id, _ = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC)
    storage.agent_settings[(TENANT, "leads")]["signatur"] = {
        "namn": "Sebastian Bergman", "titel": "Grundare & VD",
        "logotyp_url": "https://www.snajp.se/epost/snajp-logga.png",
    }

    kopior: list[dict] = []

    async def fejk_kopia(storage_, tenant_id, **kwargs):
        kopior.append(kwargs)
        return None

    monkeypatch.setattr(skickatkopia, "kopiera_till_skickat", fejk_kopia)

    class _HtmlProvider:
        levererar = True
        avsandare = "kontakt@snajp.se"
        avsandarnamn = "Snajp"

        def __init__(self):
            self.sent: list[dict] = []

        async def send(self, *, to, subject, body, html=None, from_email=None, from_name=None, reply_to=None):
            self.sent.append({"to": to, "html": html, "from_name": from_name})

    provider = _HtmlProvider()
    outcome = await process_due_item(storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider, now=WITHIN_WINDOW_UTC)

    assert outcome == "sent"
    utskickets_html = provider.sent[0]["html"]
    assert utskickets_html and "snajp-logga.png" in utskickets_html
    assert kopior[0]["html"] == utskickets_html
    # Namnet är kundens avsändarnamn, samma som gick till mottagaren (P2).
    assert kopior[0]["fran_namn"] == (provider.sent[0]["from_name"] or "")


@pytest.mark.anyio
async def test_requeues_without_sending_when_outside_window():
    storage = MemoryStorage()
    item_id, thread_id, _ = _seed(storage, scheduled_at=OUTSIDE_WINDOW_UTC)
    provider = _FakeSendProvider()

    outcome = await process_due_item(storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider, now=OUTSIDE_WINDOW_UTC)

    assert outcome == "requeued"
    assert provider.sent == []
    queue_item = next(i for i in storage.send_queue[TENANT] if i["id"] == item_id)
    assert queue_item["status"] == "queued"  # inte 'blocked' — bara utanför fönstret just nu


@pytest.mark.anyio
async def test_blocks_on_language_mismatch_without_sending():
    storage = MemoryStorage()
    item_id, thread_id, _ = _seed(
        storage,
        scheduled_at=WITHIN_WINDOW_UTC,
        language_state="en_confirmed",
        humanizer_variant="snajp:humanizer-svenska",  # fel variant
    )
    provider = _FakeSendProvider()

    outcome = await process_due_item(storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider, now=WITHIN_WINDOW_UTC)

    assert outcome == "blocked"
    assert provider.sent == []
    queue_item = next(i for i in storage.send_queue[TENANT] if i["id"] == item_id)
    assert queue_item["status"] == "blocked"


@pytest.mark.anyio
async def test_process_all_due_skips_items_not_yet_due():
    storage = MemoryStorage()
    await storage.create_tenant(slug="tenant-a", name="Tenant A")
    # create_tenant genererar ett nytt id — vi seedar med tenant["id"] i stället för TENANT-strängen.
    tenants = await storage.list_tenants()
    tenant_id = tenants[0]["id"]

    # Relativt till verklig väggklocka (inte de fasta 2026-08-12-tiderna ovan)
    # så testet förblir korrekt oavsett vilket år det faktiskt körs.
    future = datetime.now(timezone.utc) + timedelta(days=1)
    thread_id = str(uuid.uuid4())
    storage.outreach_threads.setdefault(tenant_id, {})[thread_id] = {
        "id": thread_id, "language_state": "sv", "last_inbound_at": None, "prospect_email": "x@example.se"
    }
    storage.send_queue.setdefault(tenant_id, []).append(
        {"id": "item-1", "thread_id": thread_id, "scheduled_at": future, "status": "queued", "gate_checks": {}}
    )

    provider = _FakeSendProvider()
    results = await process_all_due(storage, provider)
    assert results == []  # inget är due än


# -- Autonominivån (Fas 4.1) -------------------------------------------------
#
# Grinden sitter på BÅDA ställena: vid köningen och här. Ett item kan ha köats
# innan kunden sänkte sin nivå, och då ska det stoppas — inte skickas för att
# det hann godkännas av en regel som gällde igår.


@pytest.mark.anyio
async def test_draft_haller_kvar_aven_ett_koat_item():
    storage = MemoryStorage()
    item_id, thread_id, _ = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC, autonomy="draft")
    provider = _FakeSendProvider()

    outcome = await process_due_item(
        storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider, now=WITHIN_WINDOW_UTC
    )

    assert outcome == "awaiting_review"
    assert provider.sent == []
    assert storage.send_queue[TENANT][0]["status"] == "awaiting_review"


@pytest.mark.anyio
async def test_first_contact_skickar_forsta_men_haller_uppfoljningen():
    storage = MemoryStorage()
    item_id, thread_id, _ = _seed(
        storage, scheduled_at=WITHIN_WINDOW_UTC, autonomy="first_contact"
    )
    provider = _FakeSendProvider()

    first = await process_due_item(
        storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider, now=WITHIN_WINDOW_UTC
    )
    assert first == "sent"

    # Uppföljning i samma tråd: ett skickat meddelande finns nu, alltså
    # sequence_index 1, som first_contact inte tillåter.
    follow_up_id = str(uuid.uuid4())
    storage.outreach_messages[TENANT].append(
        {
            "id": follow_up_id,
            "thread_id": thread_id,
            "direction": "outbound",
            "sent_at": None,
            "body": "Hör bara av mig igen.",
            "subject": "Uppföljning",
            "humanizer_variant": "snajp:humanizer-svenska",
        }
    )
    second_item_id = str(uuid.uuid4())
    storage.send_queue[TENANT].append(
        {
            "id": second_item_id,
            "thread_id": thread_id,
            "scheduled_at": WITHIN_WINDOW_UTC,
            "status": "queued",
            "gate_checks": {},
        }
    )

    second = await process_due_item(
        storage,
        TENANT,
        {"id": second_item_id, "thread_id": thread_id},
        provider,
        now=WITHIN_WINDOW_UTC,
    )
    assert second == "awaiting_review"
    assert len(provider.sent) == 1


# -- send_guard sitter i sändvägen (DEL 2.3) -------------------------------
#
# De sex reglerna har sina egna tester i test_send_guard.py. Testerna nedan
# bevisar något annat och lika viktigt: att schemaläggaren faktiskt ANROPAR
# dem. En spärr som ingen anropar är dekoration.


@pytest.mark.anyio
async def test_send_guard_blockerar_mejl_utan_avregistreringslank():
    storage = MemoryStorage()
    item_id, thread_id, _ = _seed(
        storage,
        scheduled_at=WITHIN_WINDOW_UTC,
        body="Hej! Köp något.\n\nTestbolaget AB · Org.nr 556000-0000 · Testgatan 1, 111 22 Stockholm",
    )
    provider = _FakeSendProvider()

    outcome = await process_due_item(
        storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider, now=WITHIN_WINDOW_UTC
    )

    assert outcome == "blocked"
    assert provider.sent == []
    item = storage.send_queue[TENANT][0]
    assert item["gate_checks"]["send_guard_regel"] == "2_avregistrering"


@pytest.mark.anyio
async def test_send_guard_blockerar_avregistrerad_mottagare():
    """Avregistreringen kan ha skett MEDAN utkastet låg i kön. Det är hela
    skälet till att kontrollen sker i sändningsögonblicket."""
    storage = MemoryStorage()
    item_id, thread_id, _ = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC)
    await storage.add_suppression(TENANT, email="Info@Example.se", reason="klickade avregistrera")
    provider = _FakeSendProvider()

    outcome = await process_due_item(
        storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider, now=WITHIN_WINDOW_UTC
    )

    assert outcome == "blocked"
    assert provider.sent == []
    assert storage.send_queue[TENANT][0]["gate_checks"]["send_guard_regel"] == "3_suppression"


@pytest.mark.anyio
async def test_send_guard_blockerar_kundens_egen_kund():
    """Supportens kundregister är kundens kundlista: den som redan har ett
    ärende hos tenantens support ska inte få ett kallmejl om det den köpt.
    Underlaget var en tom mängd fram till 2026-09-20 — spärren fanns i guarden
    men fick aldrig data (granskningsfynd)."""
    storage = MemoryStorage()
    item_id, thread_id, _ = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC)
    await storage.find_or_create_customer(
        TENANT, email="info@example.se", phone=None, name=None
    )
    provider = _FakeSendProvider()

    outcome = await process_due_item(
        storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider, now=WITHIN_WINDOW_UTC
    )

    assert outcome == "blocked"
    assert provider.sent == []
    assert storage.send_queue[TENANT][0]["gate_checks"]["send_guard_regel"] == "3_suppression"


@pytest.mark.anyio
async def test_send_guard_lagger_de_tre_forsta_i_granskning():
    """Regel 6 gäller oavsett autonominivå — här är den first_contact."""
    storage = MemoryStorage()
    item_id, thread_id, _ = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC)
    storage.outreach_messages[TENANT] = [
        m for m in storage.outreach_messages[TENANT] if m["thread_id"] != "historik"
    ]
    provider = _FakeSendProvider()

    outcome = await process_due_item(
        storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider, now=WITHIN_WINDOW_UTC
    )

    assert outcome == "awaiting_review"
    assert provider.sent == []
    assert storage.send_queue[TENANT][0]["gate_checks"]["send_guard_regel"] == "6_granskningsko"


@pytest.mark.anyio
async def test_avregistrering_ar_idempotent():
    storage = MemoryStorage()
    await storage.add_suppression(TENANT, email="a@b.se", reason="första")
    await storage.add_suppression(TENANT, email="A@B.se", reason="andra")
    assert await storage.list_suppressions(TENANT) == {"a@b.se"}


@pytest.mark.anyio
async def test_exempelbolag_kan_aldrig_mejlas_sparr_noll():
    """Spärr noll: ett påhittat bolag lämnar aldrig huset.

    Kontrollen sitter i sändningsvägen och inte i UI:t, av samma skäl som de
    sex reglerna gör det — det här är den enda punkt varje utskick måste
    passera. Ett påhittat bolagsnamn kan råka vara ett RIKTIGT bolag; då är
    mejlet inte ofarligt, det är fel mottagare.

    Allt annat i den här körningen är godkänt: rätt fönster, godkänd brödtext,
    autonominivå som tillåter utskick. Det är avsiktligt — faller det ändå är
    det ursprungsmarkeringen som fällde det, ingenting annat.
    """
    storage = MemoryStorage()
    item_id, thread_id, message_id = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC)
    provider = _FakeSendProvider()

    exempel = await storage.create_prospect(
        TENANT, company_name="Nordvik Bygg AB", origin="example"
    )
    storage.outreach_threads[TENANT][thread_id]["prospect_id"] = exempel["id"]

    outcome = await process_due_item(
        storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider, now=WITHIN_WINDOW_UTC
    )

    assert outcome == "blocked"
    assert provider.sent == []
    queue_item = next(i for i in storage.send_queue[TENANT] if i["id"] == item_id)
    assert queue_item["status"] == "blocked"
    assert "exempelbolag" in str(queue_item["gate_checks"]).lower()
    # Meddelandet får inte heller märkas som skickat — en 'sent_at' på ett
    # blockerat utskick hade fått historiken att räkna det som levererat.
    message = next(m for m in storage.outreach_messages[TENANT] if m["id"] == message_id)
    assert message["sent_at"] is None


@pytest.mark.anyio
async def test_test_ursprung_kan_aldrig_mejlas_sparr_noll():
    """Samma spärr noll som exempelbolag, för migration 054:s 'test'-origin.

    Ett prospekt skapat av en egen provkörning (t.ex. "Egna bolag" i
    LeadsRunForm.tsx med testkörningsflaggan på) ska aldrig kunna leda till
    ett utskick — även om någon glömmer växla tillbaka testläget innan
    körningen når sändvägen.
    """
    storage = MemoryStorage()
    item_id, thread_id, message_id = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC)
    provider = _FakeSendProvider()

    provkorning = await storage.create_prospect(
        TENANT, company_name="Nordvik Bygg AB", origin="test"
    )
    storage.outreach_threads[TENANT][thread_id]["prospect_id"] = provkorning["id"]

    outcome = await process_due_item(
        storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider, now=WITHIN_WINDOW_UTC
    )

    assert outcome == "blocked"
    assert provider.sent == []
    queue_item = next(i for i in storage.send_queue[TENANT] if i["id"] == item_id)
    assert queue_item["status"] == "blocked"
    assert queue_item["gate_checks"]["send_guard_regel"] == "testkorning"
    message = next(m for m in storage.outreach_messages[TENANT] if m["id"] == message_id)
    assert message["sent_at"] is None


@pytest.mark.anyio
async def test_riktigt_prospekt_pa_samma_trad_skickas():
    """Kontrollen ovan får inte vara en spärr som stoppar allt.

    Samma tråd, samma text, samma klocka — enda skillnaden är att prospektet
    är `origin='manual'`. Utan det här testet hade en spärr som blockerar
    varenda utskick sett lika grön ut som en som blockerar rätt.
    """
    storage = MemoryStorage()
    item_id, thread_id, _ = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC)
    provider = _FakeSendProvider()

    riktigt = await storage.create_prospect(TENANT, company_name="Riktiga Bolaget AB")
    storage.outreach_threads[TENANT][thread_id]["prospect_id"] = riktigt["id"]

    outcome = await process_due_item(
        storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider, now=WITHIN_WINDOW_UTC
    )

    assert outcome == "sent"
    assert len(provider.sent) == 1


@pytest.mark.anyio
async def test_iris_lead_utan_bedomning_mot_kallmaterial_kan_inte_mejlas():
    """Provkörningen 2026-10-05: tre påhittade bolag hade origin='iris' och ett
    färdigt utkast, och ingenting hindrade ett godkännande från att bli ett
    utskick. Ett bolag Iris hittat får bara kontaktas när det bedömts mot
    hämtat källmaterial och klarat bedömningen (nivå A eller B)."""
    storage = MemoryStorage()
    provider = _FakeSendProvider()

    item_id, thread_id, _ = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC)
    obedomt = await storage.create_prospect(TENANT, company_name="Detaljhandel Design AB", origin="iris")
    storage.outreach_threads[TENANT][thread_id]["prospect_id"] = obedomt["id"]

    outcome = await process_due_item(
        storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider, now=WITHIN_WINDOW_UTC
    )
    assert outcome == "blocked"
    assert provider.sent == []
    queue_item = next(i for i in storage.send_queue[TENANT] if i["id"] == item_id)
    assert "ej_styrkt" in str(queue_item["gate_checks"])

    # Motprovet: samma lead med en godkänd bedömning stoppas inte av den här spärren.
    await storage.spara_bedomning(TENANT, obedomt["id"], bedomning={"niva": "B", "score_total": 70})
    storage.send_queue[TENANT] = [i for i in storage.send_queue[TENANT] if i["id"] != item_id]
    item2, thread2, _ = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC)
    storage.outreach_threads[TENANT][thread2]["prospect_id"] = obedomt["id"]
    await process_due_item(
        storage, TENANT, {"id": item2, "thread_id": thread2}, provider, now=WITHIN_WINDOW_UTC
    )
    queue_item2 = next(i for i in storage.send_queue[TENANT] if i["id"] == item2)
    assert "ej_styrkt" not in str(queue_item2["gate_checks"])


def test_alder_i_dagar_parsar_iso_strangen_fran_postgres():
    """Postgres-lagret (_row) gör created_at till en ISO-STRÄNG. Före
    2026-10-20 blev subtraktionen TypeError och åldern 0 — tenanten var evigt
    'ny', uppvärmningstaket (regel 5c, 20/dag) släppte aldrig, och main
    skickade exakt 20 mejl om dagen med 200 godkända i kö."""
    from app.leads.scheduler import _alder_i_dagar

    nu = datetime(2026, 10, 20, 8, 0, tzinfo=timezone.utc)
    assert _alder_i_dagar("2026-08-16T00:59:33.812548+00:00", nu) == 65
    assert _alder_i_dagar(datetime(2026, 8, 16, tzinfo=timezone.utc), nu) == 65
    # Fail-closed som förut: oläsbart eller saknat datum är en NY tenant.
    assert _alder_i_dagar("inte-ett-datum", nu) == 0
    assert _alder_i_dagar(None, nu) == 0
    # Naiv tidsstämpel mot medveten "nu" går inte att jämföra → ny tenant.
    assert _alder_i_dagar("2026-08-16T00:59:33", nu) == 0


@pytest.mark.anyio
async def test_storsta_dagsvolym_raknar_per_svensk_dag_utan_idag():
    """Underlaget för upptrappningstaket (regel 5d): största antal skickade på
    EN tidigare dag i fönstret. Dagens egna skickade räknas inte (taket hade
    annars jagat sin egen svans och aldrig bundit), och ett mejl utanför
    fönstret räknas inte."""
    storage = MemoryStorage()
    nu = datetime.now(timezone.utc)
    igar = nu - timedelta(days=1)
    storage.outreach_messages[TENANT] = [
        # Dagens: räknas inte.
        {"id": "a", "thread_id": "t1", "direction": "outbound", "sent_at": nu},
        # Gårdagens två: största dagsvolymen.
        {"id": "b", "thread_id": "t2", "direction": "outbound", "sent_at": igar},
        {"id": "c", "thread_id": "t3", "direction": "outbound", "sent_at": igar - timedelta(minutes=5)},
        # En äldre dag med ett: inte störst.
        {"id": "d", "thread_id": "t4", "direction": "outbound", "sent_at": nu - timedelta(days=3)},
        # Utanför fönstret, inkommande och osänt: räknas aldrig.
        {"id": "e", "thread_id": "t5", "direction": "outbound", "sent_at": nu - timedelta(days=30)},
        {"id": "f", "thread_id": "t6", "direction": "inbound", "sent_at": igar},
        {"id": "g", "thread_id": "t7", "direction": "outbound", "sent_at": None},
    ]
    assert await storage.storsta_dagsvolym(TENANT, dagar=7) == 2
    assert await storage.storsta_dagsvolym(TENANT, dagar=60) == 2
    assert await storage.storsta_dagsvolym("tom-tenant", dagar=7) == 0


# -- Spärren före svaret (Antons regel 2026-11-29) ----------------------------
#
# "Om man fått ett positivt svar och en påbörjad konversation gör vi inga
# ytterligare utskick eller uppföljningar." Den sista spärren sitter i
# sändvägen: ett utkast skrivet före leadets senaste svar går inte ut
# automatiskt, hur det än hann bli godkänt. Fixturerna har en GODKÄND köpost,
# precis som uppföljningen som gick ut i stället för svaret (granskningen
# 2026-11-29, lucka A, B och D).

SVARET = WITHIN_WINDOW_UTC - timedelta(hours=3)


def _godkand_post(storage: MemoryStorage, item_id: str, *, godkand_at) -> dict:
    post = next(p for p in storage.send_queue[TENANT] if p["id"] == item_id)
    post["gate_checks"] = {
        "approved_by": "human", "via": "granskningskön", "godkand_i": "main",
        "godkand_at": godkand_at.isoformat(),
    }
    return post


def _meddelande(storage: MemoryStorage, message_id: str) -> dict:
    return next(m for m in storage.outreach_messages[TENANT] if m["id"] == message_id)


@pytest.mark.anyio
async def test_godkand_uppfoljning_skriven_fore_svaret_gar_inte_ut():
    """Lucka A/B: uppföljningen godkändes dagen före, leadet svarade (frågan
    fick inget svarsutkast, eller klassningen föll) och sändaren hade skickat
    uppföljningen i stället för ett svar. Nu: till granskning med skälet."""
    from app.leads.scheduler import FORE_SVARET_SKAL, godkannande

    storage = MemoryStorage()
    item_id, thread_id, message_id = _seed(
        storage, scheduled_at=WITHIN_WINDOW_UTC, last_inbound_at=SVARET.isoformat()
    )
    _meddelande(storage, message_id)["created_at"] = (SVARET - timedelta(days=1)).isoformat()
    post = _godkand_post(storage, item_id, godkand_at=SVARET - timedelta(hours=20))
    provider = _FakeSendProvider()

    utfall = await process_due_item(
        storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider,
        now=WITHIN_WINDOW_UTC, godkant=godkannande(post),
    )

    assert utfall == "awaiting_review"
    assert provider.sent == []
    assert post["status"] == "awaiting_review"
    assert post["gate_checks"]["send_guard_regel"] == "fore_svaret"
    assert post["gate_checks"]["send_guard_skal"] == FORE_SVARET_SKAL
    assert post["gate_checks"]["send_guard_skal_en"]
    # Godkännandet från före svaret följer inte med: ett nytt ja krävs.
    assert godkannande(post) is None


@pytest.mark.anyio
async def test_autonomt_koad_post_fore_svaret_gar_inte_ut():
    """Samma spärr utan godkännande (autonominivån): ett svar är ett svar."""
    storage = MemoryStorage()
    item_id, thread_id, message_id = _seed(
        storage, scheduled_at=WITHIN_WINDOW_UTC, last_inbound_at=SVARET.isoformat(), autonomy="auto_send"
    )
    _meddelande(storage, message_id)["created_at"] = (SVARET - timedelta(days=2)).isoformat()
    provider = _FakeSendProvider()

    utfall = await process_due_item(
        storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider, now=WITHIN_WINDOW_UTC
    )

    assert utfall == "awaiting_review"
    assert provider.sent == []
    post = next(p for p in storage.send_queue[TENANT] if p["id"] == item_id)
    assert post["gate_checks"]["send_guard_regel"] == "fore_svaret"


@pytest.mark.anyio
async def test_utkast_utan_skapandetid_i_besvarad_trad_haller_sparren():
    """Fail-closed: går det inte att se när utkastet skrevs är det inte visat
    att det skrevs efter svaret."""
    from app.leads.scheduler import godkannande

    storage = MemoryStorage()
    item_id, thread_id, _ = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC, last_inbound_at=SVARET)
    post = _godkand_post(storage, item_id, godkand_at=SVARET - timedelta(hours=1))
    provider = _FakeSendProvider()

    utfall = await process_due_item(
        storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider,
        now=WITHIN_WINDOW_UTC, godkant=godkannande(post),
    )

    assert utfall == "awaiting_review"
    assert provider.sent == []


@pytest.mark.anyio
async def test_godkant_svarsutkast_skrivet_efter_svaret_gar_ut():
    """Spärren får inte stoppa svaret självt: utkastet skrevs efter leadets
    svar och en människa har godkänt det."""
    from app.leads.scheduler import godkannande

    storage = MemoryStorage()
    item_id, thread_id, message_id = _seed(
        storage, scheduled_at=WITHIN_WINDOW_UTC, last_inbound_at=SVARET.isoformat()
    )
    _meddelande(storage, message_id)["created_at"] = (SVARET + timedelta(minutes=5)).isoformat()
    post = _godkand_post(storage, item_id, godkand_at=SVARET + timedelta(minutes=30))
    provider = _FakeSendProvider()

    utfall = await process_due_item(
        storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider,
        now=WITHIN_WINDOW_UTC, godkant=godkannande(post),
    )

    assert utfall == "sent"
    assert len(provider.sent) == 1


@pytest.mark.anyio
async def test_nytt_godkannande_efter_svaret_slapper_det_stoppade_utkastet():
    """Efter ett autosvar (frånvaro) får uppföljningen gå, men bara genom ett
    nytt ja från en människa som sett svaret: Godkänn och skicka."""
    from app.leads.scheduler import godkannande, skicka_godkant

    storage = MemoryStorage()
    item_id, thread_id, message_id = _seed(
        storage, scheduled_at=WITHIN_WINDOW_UTC, last_inbound_at=SVARET.isoformat()
    )
    _meddelande(storage, message_id)["created_at"] = (SVARET - timedelta(days=1)).isoformat()
    post = _godkand_post(storage, item_id, godkand_at=SVARET - timedelta(hours=20))
    provider = _FakeSendProvider()
    assert await process_due_item(
        storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider,
        now=WITHIN_WINDOW_UTC, godkant=godkannande(post),
    ) == "awaiting_review"

    utfall, skal = await skicka_godkant(storage, TENANT, item_id, provider, now=WITHIN_WINDOW_UTC)

    assert (utfall, skal) == ("sent", None)
    assert len(provider.sent) == 1


@pytest.mark.anyio
async def test_sandaren_for_godkanda_skickar_inte_uppfoljningen_efter_svaret(monkeypatch):
    """Hela sändarvarvet (process_godkanda), som i main: den godkända
    uppföljningen står kvar som väntande, med skälet, och inget gick ut."""
    from app.leads import scheduler
    from app.leads.scheduler import process_godkanda

    class _Klocka:
        @staticmethod
        def now(tz=None):
            return WITHIN_WINDOW_UTC

    storage = MemoryStorage()
    item_id, thread_id, message_id = _seed(
        storage, scheduled_at=WITHIN_WINDOW_UTC - timedelta(days=1), last_inbound_at=SVARET.isoformat()
    )
    _meddelande(storage, message_id)["created_at"] = (SVARET - timedelta(days=1)).isoformat()
    post = _godkand_post(storage, item_id, godkand_at=SVARET - timedelta(hours=20))
    monkeypatch.setattr(scheduler, "datetime", _Klocka)
    provider = _FakeSendProvider()

    resultat = await process_godkanda(storage, provider)

    assert [r["outcome"] for r in resultat] == ["awaiting_review"]
    assert provider.sent == []
    assert post["status"] == "awaiting_review"


# -- Provperioden är två månader (Anton 2026-11-30, handoffen § 2.4) ------------

TRE_MANADER = (
    "Hej Anna,\n\nJust nu tar vi in 20 företag i en kostnadsfri pilot av Iris i tre månader. "
    "Den som stannar efteråt får upp till 50 % rabatt.\n\n" + GODKAND_BRODTEXT
)


def _snajps(storage: MemoryStorage) -> None:
    storage.tenants[TENANT]["slug"] = "snajp"


@pytest.mark.parametrize(
    "text",
    [
        "en kostnadsfri pilot av Iris i tre månader",
        "tre månaders kostnadsfri pilot",
        "Prova gratis i 3 månader.",
        "3-månaders provperiod",
        "Testa Supportagenten. De första tre månaderna är kostnadsfria.",
        "a free three-month trial",
        "Try it free for 3 months",
    ],
)
def test_varje_formulering_av_tre_manaders_prov_kanns_igen(text):
    from app.leads.scheduler import namner_tre_manaders_provperiod

    assert namner_tre_manaders_provperiod(text)
    assert namner_tre_manaders_provperiod(None, "", text)


@pytest.mark.parametrize(
    "text",
    [
        "en kostnadsfri pilot av Iris i två månader",
        "Ni lanserade butiken för tre månader sedan.",
        "Leveranstiden är tre månader.",
        "23 månader in i avtalet",
        "",
    ],
)
def test_tva_manader_och_tre_manader_utan_prov_halls_inte(text):
    from app.leads.scheduler import namner_tre_manaders_provperiod

    assert not namner_tre_manaders_provperiod(text)


@pytest.mark.anyio
async def test_godkant_utkast_med_tre_manaders_provperiod_gar_inte_ut():
    """Inga utkast i kön får skickas utan att ha ändrats: också ett godkänt
    utkast hålls, med skälet, och godkännandet följer inte med."""
    from app.leads.scheduler import PROVPERIOD_SKAL, godkannande

    storage = MemoryStorage()
    item_id, thread_id, _ = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC, body=TRE_MANADER)
    _snajps(storage)
    post = _godkand_post(storage, item_id, godkand_at=WITHIN_WINDOW_UTC - timedelta(hours=1))
    provider = _FakeSendProvider()

    for _ in range(2):  # ett nytt ja utan ändrad text ger samma besked
        utfall = await process_due_item(
            storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider,
            now=WITHIN_WINDOW_UTC, godkant=godkannande(_godkand_post(storage, item_id, godkand_at=WITHIN_WINDOW_UTC)),
        )
        assert utfall == "awaiting_review"
    assert provider.sent == []
    assert post["status"] == "awaiting_review"
    assert post["gate_checks"]["send_guard_regel"] == "provperiod_tre_manader"
    assert post["gate_checks"]["send_guard_skal"] == PROVPERIOD_SKAL
    assert "two months" in post["gate_checks"]["send_guard_skal_en"]
    assert godkannande(post) is None


@pytest.mark.anyio
async def test_autonomt_koat_utkast_med_tre_manader_gar_inte_ut_utanfor_fonstret_heller():
    storage = MemoryStorage()
    item_id, thread_id, _ = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC, autonomy="auto_send", body=TRE_MANADER)
    _snajps(storage)
    provider = _FakeSendProvider()
    for nu in (WITHIN_WINDOW_UTC, WITHIN_WINDOW_UTC.replace(hour=1)):
        utfall = await process_due_item(storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider, now=nu)
        assert utfall == "awaiting_review"
    assert provider.sent == []


@pytest.mark.anyio
async def test_andrat_till_tva_manader_gar_utkastet_ut():
    from app.leads.scheduler import godkannande

    storage = MemoryStorage()
    item_id, thread_id, message_id = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC, body=TRE_MANADER)
    _snajps(storage)
    # Ett B-mejl: Snajps första mejl i A hålls sedan 2026-12-18 tills det är i
    # Snajps egen form (tests/leads/test_snajpform.py), och här prövas provperioden.
    await storage.satt_trad_struktur(TENANT, thread_id, "b")
    provider = _FakeSendProvider()
    post = _godkand_post(storage, item_id, godkand_at=WITHIN_WINDOW_UTC)
    assert await process_due_item(
        storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider, now=WITHIN_WINDOW_UTC, godkant=godkannande(post)
    ) == "awaiting_review"

    _meddelande(storage, message_id)["body"] = TRE_MANADER.replace("tre månader", "två månader")
    post = _godkand_post(storage, item_id, godkand_at=WITHIN_WINDOW_UTC)
    assert await process_due_item(
        storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider, now=WITHIN_WINDOW_UTC, godkant=godkannande(post)
    ) == "sent"
    assert len(provider.sent) == 1


@pytest.mark.anyio
async def test_en_annan_kunds_egen_provperiod_halls_inte(monkeypatch):
    """Spärren gäller Snajps erbjudande. En kund som själv ger tre månaders
    prov av sin egen produkt ska inte hållas, om inte spärren slås på för alla."""
    from app.leads.scheduler import godkannande

    storage = MemoryStorage()
    item_id, thread_id, _ = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC, body=TRE_MANADER)
    storage.tenants[TENANT]["slug"] = "kund-annan"
    provider = _FakeSendProvider()
    post = _godkand_post(storage, item_id, godkand_at=WITHIN_WINDOW_UTC)
    assert await process_due_item(
        storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider, now=WITHIN_WINDOW_UTC, godkant=godkannande(post)
    ) == "sent"

    monkeypatch.setenv("PROVPERIOD_SPARR_KUNDER", "*")
    storage2 = MemoryStorage()
    item2, trad2, _ = _seed(storage2, scheduled_at=WITHIN_WINDOW_UTC, body=TRE_MANADER)
    storage2.tenants[TENANT]["slug"] = "kund-annan"
    post2 = _godkand_post(storage2, item2, godkand_at=WITHIN_WINDOW_UTC)
    assert await process_due_item(
        storage2, TENANT, {"id": item2, "thread_id": trad2}, _FakeSendProvider(), now=WITHIN_WINDOW_UTC, godkant=godkannande(post2)
    ) == "awaiting_review"



class _TradandeProvider:
    """En provider som tar headers, som Resend och SMTP."""

    def __init__(self):
        self.sent: list[dict] = []

    async def send(self, *, to: str, subject: str, body: str, headers: dict | None = None) -> None:
        self.sent.append({"to": to, "headers": headers})


@pytest.mark.anyio
async def test_svar_i_traden_bar_in_reply_to_och_references():
    """Planen 2026-12-04, del E steg 1: Iris svar på prospektets mejl trådas
    mot svarets Message-ID ur inkorgen, så att det hamnar i samma tråd hos
    mottagaren. Ett svar utan giltigt id hoppas över."""
    from app.leads.scheduler import godkannande

    storage = MemoryStorage()
    item_id, thread_id, message_id = _seed(
        storage, scheduled_at=WITHIN_WINDOW_UTC, last_inbound_at=SVARET.isoformat()
    )
    for mid in ("<forsta@prospekt.se>", "imap-7", "<andra@prospekt.se>"):
        storage.outreach_messages[TENANT].append(
            {"id": str(uuid.uuid4()), "thread_id": thread_id, "direction": "inbound", "body": "Svar",
             "sent_at": SVARET, "rfc_message_id": mid}
        )
    _meddelande(storage, message_id)["created_at"] = (SVARET + timedelta(minutes=5)).isoformat()
    post = _godkand_post(storage, item_id, godkand_at=SVARET + timedelta(minutes=30))
    provider = _TradandeProvider()

    utfall = await process_due_item(
        storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider,
        now=WITHIN_WINDOW_UTC, godkant=godkannande(post),
    )

    assert utfall == "sent"
    assert provider.sent[0]["headers"] == {
        "In-Reply-To": "<andra@prospekt.se>",
        "References": "<forsta@prospekt.se> <andra@prospekt.se>",
    }


@pytest.mark.anyio
async def test_forsta_mejlet_bar_ingen_tradning():
    storage = MemoryStorage()
    item_id, thread_id, _ = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC)
    provider = _TradandeProvider()

    assert await process_due_item(
        storage, TENANT, {"id": item_id, "thread_id": thread_id}, provider, now=WITHIN_WINDOW_UTC
    ) == "sent"
    assert provider.sent[0]["headers"] is None


def test_tradningsheaders_hoppar_over_autosvar_och_tar_de_senaste():
    from app.leads.scheduler import TRADNING_MAX_REFERENSER, tradningsheaders

    meddelanden = [
        {"direction": "inbound", "rfc_message_id": f"<{i}@p.se>"} for i in range(TRADNING_MAX_REFERENSER + 3)
    ] + [{"direction": "inbound", "rfc_message_id": "<franvaro@p.se>", "autosvar": "franvaro"},
         {"direction": "outbound", "rfc_message_id": "<vart@snajp.se>"}]
    ut = tradningsheaders(meddelanden)
    assert ut["In-Reply-To"] == f"<{TRADNING_MAX_REFERENSER + 2}@p.se>"
    assert len(ut["References"].split()) == TRADNING_MAX_REFERENSER
    assert "<franvaro@p.se>" not in ut["References"]
    assert tradningsheaders([{"direction": "inbound", "rfc_message_id": "mock-1"}]) is None


@pytest.mark.anyio
async def test_lagringen_sparar_bara_giltigt_message_id():
    storage = MemoryStorage()
    _, thread_id, _ = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC)
    giltigt = await storage.record_inbound_reply(TENANT, thread_id=thread_id, body="a", rfc_message_id=" <x@p.se> ")
    syntetiskt = await storage.record_inbound_reply(TENANT, thread_id=thread_id, body="b", rfc_message_id="imap-3")
    assert giltigt["rfc_message_id"] == "<x@p.se>"
    assert syntetiskt["rfc_message_id"] is None
