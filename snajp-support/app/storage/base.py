"""Lagringsgränssnitt (multi-tenant).

Tabellstrukturen speglar referensarkitekturen (jawwad-ali/ai-customer-support-agent)
utökad med tenants: varje kunddatarad bär tenant_id och alla metoder tar tenant_id
som första parameter, så att varje kundföretag är helt isolerat. Två implementationer:

- PostgresStorage: Postgres (Railway) + pgvector; sätter dessutom app.tenant_id per
  transaktion så RLS-policyerna i 003_snajp_multitenant.sql verkställs.
- MemoryStorage: in-memory med samma gränssnitt (graceful degradation utan databas).

Bokföringsdelen (`bk_*`) följer i stället dubbel bokföring som referens­arkitektur
— se lambdadevelopment/lambda-erp. Läst och härmad, inte vendorad.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Protocol, Sequence

#: Kundregistrets skrivbara fält (migration 053). Listan bor HÄR och läses av
#: båda lagringarna och av API-schemat — tre kopior av en fältlista blir förr
#: eller senare tre olika listor, och det är exakt så agent_type-buggen
#: överlevde ett halvår.
KUNDDATA_FALT = (
    "orgnr",
    "faktureringsadress",
    "faktureringsmejl",
    "telefon",
    "foretagsadress",
    "policy_url",
    "kund_sedan",
    "avtal_signerat",
)

_KUNDDATA_DATUMFALT = ("kund_sedan", "avtal_signerat")


def normalisera_kunddata(falt: dict[str, Any]) -> dict[str, Any]:
    """Delad validering för kundregistret, körd av BÅDA lagringarna.

    Semantiken speglar agentprofilen: ett utelämnat fält rörs inte, en tom
    sträng nollställer. Datumfält parsas till `date` — en sträng som inte är
    ett ISO-datum ska falla HÄR, med fältnamnet i felet, inte som ett
    asyncpg-undantag halvvägs ner i en upsert.
    """
    resultat: dict[str, Any] = {}
    for namn, varde in falt.items():
        if namn not in KUNDDATA_FALT:
            raise ValueError(f"Okänt kunddatafält: {namn}")
        if varde is None:
            continue
        if namn in _KUNDDATA_DATUMFALT:
            text = str(varde).strip()
            if not text:
                resultat[namn] = None
                continue
            try:
                resultat[namn] = date.fromisoformat(text)
            except ValueError as fel:
                raise ValueError(
                    f"{namn} måste vara ett datum på formen ÅÅÅÅ-MM-DD."
                ) from fel
        else:
            text = str(varde).strip()
            resultat[namn] = text or None
    return resultat


#: Fälten kunden själv når i kundregistret (P1 Redo att skicka). Resten av
#: registret (fakturering, telefon, avtal) är adminens.
KUNDENS_FALT = ("orgnr", "foretagsadress", "policy_url")


def _kundnamn(foretagsnamn: str | None) -> str | None:
    """None rör inte. Ett tomt namn nekas: regel 1 stoppar då varje mejl."""
    if foretagsnamn is None:
        return None
    namn = " ".join(str(foretagsnamn).split())
    if not namn:
        raise ValueError("Företagsnamnet får inte vara tomt.")
    return namn


def _kundfalt(**falt: str | None) -> dict[str, Any]:
    okanda = set(falt) - set(KUNDENS_FALT)
    if okanda:
        raise ValueError(f"Okänt fält för kunden: {sorted(okanda)}")
    return normalisera_kunddata({n: v for n, v in falt.items() if v is not None})


#: Märkningen av en policylänk som sökningen hittade på kundens webbplats
#: (ss_customer_details.policy_url_kalla, migration 187). Tomt när kunden
#: eller plattformsadmin sparat länken.
POLICY_FRAN_WEBBPLATS = "webbplats"


def _kunduppgifter(tenant: dict[str, Any] | None) -> dict[str, Any]:
    """Svaret från spara_kunduppgifter, ur get_tenant (joinen mot registret)."""
    tenant = tenant or {}
    policy = tenant.get("policy_url")
    return {
        "foretagsnamn": tenant.get("name") or "",
        "orgnr": tenant.get("orgnr"),
        "foretagsadress": tenant.get("postal_address"),
        "policy_url": policy,
        # Bara när länken finns: en nollställd länk har inget ursprung.
        "policy_url_kalla": (tenant.get("policy_url_kalla") or None) if policy else None,
    }



#: Fälten `spara_bedomning` får skriva på prospektraden (Iris-bedömningen,
#: migration 024/031/079). En lista, delad av båda lagringarna, så att de
#: aldrig kan glida isär.
#: Kolumnerna i körningsloggens sammandrag (list_agent_runs). Inga texter.
AGENT_RUN_SAMMANDRAG = (
    "id", "tenant_id", "agent_type", "pack_version", "skills_used", "tokens_in", "tokens_out",
    "latency_ms", "is_test", "model", "prospect_id", "created_at",
)

BEDOMNINGSFALT = (
    # Migration 083 (plan del C): lägesbeskrivning, signaler, och telefonen
    # ur källmaterialet när registret (081) saknade den.
    "lagesbeskrivning",
    "signaler",
    # Migration 204 (P9): bolagets händelser med källa (app/leads/sources/handelser.py),
    # och hämtningens utfall: när, och vad varje källa gav (granskningen S5).
    "handelser",
    "handelser_utfall",
    "contact_phone",
    "niva",
    "score_total",
    "score_breakdown",
    "motivering",
    "profil_version",
    "jev",
    "icp_fit",
    "qualified",
    "disqualifiers",
    "status",
    "ort",
    "postnr",
    "anstallda",
    # Migration 094 (plan 2026-10-05, fas 3): PageSpeed och bildbedömningen.
    "webbrevision",
    # Migration 158 (Antons regel 2026-11-24): ett påfyllt lead behåller sin
    # bedömning och bär flaggan och skälets kod (korning.pafyllnadsskal).
    "pafylld",
    "pafylld_skal",
)

#: Fälten Processa om får skriva på en listrad (app/leads/omprova.py).
LISTRAD_UPPDATERBARA = (
    "website", "contact_name", "contact_role", "contact_email", "contact_phone", "contact_level", "signal_detalj",
    # Migration 108 och 110: Processa om (leads/omprova.py) och kopplingen
    # till radens prospekt.
    "orgnr", "webbniva", "webbrevision", "kallor", "processad_at", "prospect_id",
    # Migration 190: efterkontrollens spår (P8, app/leads/efterkontroll.py).
    "kontaktspar", "efterkontroll_at",
)
#: Kolumnerna ovan som är jsonb och skrivs som JSON.
LISTRAD_JSONB = ("webbrevision", "kallor", "kontaktspar")

#: Inställningsnycklar som bara skrivs med `satt_agent_installning`, aldrig av
#: `set_agent_settings` (testläget, app/testlage.py: lyftet och undantaget).
RIKTADE_INSTALLNINGAR = ("testlage", "kaspr", "kaspr_policy_bekraftad", "linkedin_inlagg")


class Storage(Protocol):
    name: str

    # -- Tenants (administrativa; kräver master-nyckel i API-lagret) --------

    async def create_tenant(
        self, *, slug: str, name: str, kraver_avtal: bool | None = None
    ) -> dict[str, Any]:
        """Upsert på slug. `kraver_avtal` gäller bara en NY tenant: None ger
        databasens standard (true sedan migration 118, INV-AVTAL-001), false
        anges bara för test-, demo- och interna tenants. En befintlig tenants
        flagga rörs aldrig härifrån."""
        ...

    async def set_tenant_kraver_avtal(
        self, tenant_id: str, *, kraver_avtal: bool
    ) -> dict[str, Any] | None:
        """Plattformsadmins avtalsgrind per kund (Kunder & Data). None när
        tenanten inte finns."""
        ...

    async def get_tenant(self, tenant_id: str) -> dict[str, Any] | None: ...

    async def list_tenants(self) -> list[dict[str, Any]]: ...

    async def list_alla_tenant_ids(self) -> list[str]:
        """Varje kunds id, även pausade och avstängda, och inget annat ur
        kundraden. Systemläsningen för jobb som ska hålla ett löfte oavsett
        kundens status, som CRM:ets städjobb (papperskorgen töms efter 30
        dagar även hos en pausad kund)."""
        ...

    async def set_tenant_active(self, tenant_id: str, *, active: bool) -> dict[str, Any] | None:
        """Slår på eller av kundens konto. None när tenanten inte finns.

        Avstängning är trial-konverteringens manuella väg (beslut 2026-09-20):
        `validate_api_key` avvisar nycklar för en inaktiv tenant, så alla tre
        agenterna, webben och den publika chatten låses ute i samma ögonblick.
        Ingenting raderas — en återaktivering öppnar allt igen.
        """
        ...

    async def set_tenant_status(self, tenant_id: str, *, status: str) -> dict[str, Any] | None:
        """Sätter kontots läge: 'aktiv', 'pausad' eller 'avstangd' (migration 080).

        `active` hålls i synk i SAMMA skrivning (active = status == 'aktiv') —
        spärren och etiketten får aldrig säga olika saker. 'pausad' och
        'avstangd' låser ute lika hårt; skillnaden är avsikten, och den läses
        av adminytan och händelseloggen, inte av någon grind.
        """
        ...

    async def get_tenant_products(self, tenant_id: str) -> list[str] | None:
        """Paketet ur den kopplade arbetsytans `workspaces.products`.

        `None` betyder "ingen kopplad arbetsyta" (configfil-kunder), inte
        "inga produkter" — anropare ska behandla None som okänt och inte
        stänga något på det. Se produktgrinden i app/api/deps.py.
        """
        ...

    # -- Inkorgar -----------------------------------------------------------

    async def list_mailboxes(self, tenant_id: str) -> list[dict[str, Any]]: ...

    # -- Spegel och flytt (migration 085, plan del E) ------------------------

    async def har_prospektkolumn(self, namn: str) -> bool:
        """Finns kolumnen på public.prospects i den här miljön? För flytten, som
        vägrar ett lead vars fält inte går att spara i main (K1, migration 203)."""
        ...

    async def spegel_info(self) -> dict[str, Any] | None:
        """Markören spegelskriptet sätter (scripts/railway_seed_dev.py,
        tabellen public.mirror_meta): {environment, seeded_at} i en spegel,
        None i main och i minneslagret. admin_flytt.importera vägrar i en
        spegel; panelen Flytta till main renderas bara i en.

        När synken (scripts/railway_synk.py) har skapat kolumnerna följer
        också lage, synkad_at (senaste lyckade synk), senaste_forsok_at,
        senaste_utfall ('ok', 'hoppade:<n>', 'avbruten: <skäl>', 'fel: <typ>')
        och senaste_antal (dict tabell → åtgärd → antal) med. Saknas en
        kolumn saknas nyckeln. Tider är ISO-strängar."""
        ...

    async def schema_versioner(self) -> list[str]:
        """Migrationsliggarens versioner (supabase_migrations.schema_migrations),
        för GET /api/drift/schema. Bara filnamn; tom lista utan liggare."""
        ...

    async def logga_flytt(self, tenant_id: str, *, typ: str, ref_id: str, resultat: str) -> None:
        """Kvitto per flyttad rad (dev_flytt_ko). resultat: 'ok' | 'fel'."""
        ...

    async def list_flytt(self, tenant_id: str, *, limit: int = 50) -> list[dict[str, Any]]:
        """Senaste flyttarna, nyast först."""
        ...

    async def upsert_mailbox(
        self,
        tenant_id: str,
        *,
        provider: str,
        address: str,
        imap_host: str | None = None,
        secret_enc: str | None = None,
        syfte: str = "support",
    ) -> dict[str, Any]:
        """Kopplar (eller kopplar OM) en inkorg — självbetjäningsvägen.
        `syfte` (migration 084): support | leads | bada — styr klassningen.

        Upsert på (tenant_id, address): en kund som skriver in ett nytt
        app-lösenord för samma adress ska uppdatera raden, inte samla
        dubbletter. `secret_enc` är Fernet-krypterat i API-lagret INNAN det
        når hit (migration 077) — den här metoden får aldrig se klartext."""
        ...

    async def delete_mailbox(self, tenant_id: str, mailbox_id: str) -> bool:
        """Kopplar ur en inkorg. True när en rad faktiskt togs bort."""
        ...

    async def touch_mailbox_sync(
        self, tenant_id: str, mailbox_id: str, *, last_error: str | None
    ) -> None:
        """Stämplar ett synkförsök: last_sync_at = nu, last_error = utfallet.

        Kolumnerna fanns i fyra månader utan att någon kodväg skrev dem —
        kundens 'senaste synk' stod tom för evigt och ett fel lösenord var
        helt tyst (upptäckt 2026-09-07 när en bevakning läste null och drog
        slutsatsen att pollern var död, fast den hade hämtat mail)."""
        ...

    async def satt_imap_marke(
        self, tenant_id: str, mailbox_id: str, *, last_uid: int, uidvalidity: int | None
    ) -> None:
        """Brevlådans märke (migration 150): högsta UID som står i databasen
        och mappens UIDVALIDITY när det sattes. Nästa synk hämtar allt med
        högre UID, läst eller inte. Märket sätts bara förbi mejl som faktiskt
        sparats (eller var dubletter), aldrig förbi ett som inte gick in."""
        ...

    # -- Kunddata (alltid tenant-skopade) -----------------------------------

    async def find_or_create_customer(
        self, tenant_id: str, *, email: str | None, phone: str | None, name: str | None
    ) -> dict[str, Any]: ...

    async def get_customer_history(
        self, tenant_id: str, customer_id: str
    ) -> list[dict[str, Any]]:
        """Kundens ärenden, nyast först.

        VARJE post bär `conversation_id` — samtalet som hör till ärendet, eller
        None för ett ärende utan samtal. Fältet finns INTE i ss_tickets; det
        kommer ur en join i PostgresStorage och sätts explicit i MemoryStorage.

        Kravet står här för att det en gång bara stod i den ena lagringen:
        MemoryStorage satte fältet, Postgres gjorde det inte, och
        arbetsminne.alla_samtalsrader kastade KeyError i drift medan sviten var
        grön. INV-STORE-001 jämför signaturer, inte returformer — den fångar
        alltså inte den här sortens glidning. Läsare måste tåla None.
        """
        ...

    async def create_ticket(
        self,
        tenant_id: str,
        *,
        customer_id: str,
        subject: str,
        category: str,
        channel: str,
        priority: str = "normal",
        is_test: bool = False,
    ) -> dict[str, Any]: ...

    async def get_ticket(self, tenant_id: str, ticket_id: str) -> dict[str, Any] | None: ...

    async def update_ticket(
        self,
        tenant_id: str,
        ticket_id: str,
        *,
        status: str | None = None,
        category: str | None = None,
        priority: str | None = None,
        escalation_reason: str | None = None,
        is_test: bool | None = None,
    ) -> dict[str, Any] | None: ...

    async def save_message(
        self,
        tenant_id: str,
        *,
        conversation_id: str,
        direction: str,
        content: str,
        sentiment: float | None = None,
        has_image: bool = False,
        author: str | None = None,
    ) -> dict[str, Any]:
        """`author` (migration 066): 'customer', 'agent' eller 'human'. None
        lämnar kolumnen tom, vilket läses som inbound = kunden, outbound =
        agenten — beteendet för varje rad före migrationen."""
        ...

    async def get_messages(
        self, tenant_id: str, conversation_id: str
    ) -> list[dict[str, Any]]: ...

    async def get_messages_for_conversations(
        self, tenant_id: str, conversation_ids: list[str]
    ) -> dict[str, list[dict[str, Any]]]:
        """Meddelandena för flera samtal med EN fråga, per samtal och i samma
        ordning som get_messages. Ett samtal utan meddelanden, ett okänt
        samtal och en annan kunds samtal saknas i svaret. Tom lista in ger {}
        utan databasanrop."""
        ...

    # -- Trial (migration 074) ----------------------------------------------

    async def list_trial_paminnelse_kandidater(self, *, idag: date) -> list[dict[str, Any]]:
        """Arbetsytor vars trial går ut om exakt 7 eller exakt 1 dagar.

        En kandidat är en riktig arbetsyta (inte demo) utan signerat avtal
        vars påminnelse av den typen inte redan är loggad. Raden bär
        `workspace_id`, `name`, `trial_slut`, `email` (ägarens) och
        `dagar_kvar` (7 eller 1). Läses OSKOPAT — plattformssvep, inte
        kunddata; se app/jobs/trial_paminnare.py.
        """
        ...

    async def spara_trial_paminnelse(
        self, *, workspace_id: str, typ: str, skickad_till: str
    ) -> bool:
        """Loggar en skickad påminnelse. False när typen redan var loggad.

        Skickning sker FÖRE loggning (hellre en dubblett efter en krasch än
        en tyst utebliven påminnelse); unikheten per (workspace, typ) är det
        som gör sveparen omkörningsbar.
        """
        ...

    # -- Kundnotiser (migration 176, planen 2026-12-04 del B) ----------------

    async def list_notismottagare(self, tenant_id: str) -> list[dict[str, Any]]:
        """Arbetsytans användare (alla medlemmar, inte bara ägaren) med sin
        notisinställning: `user_id`, `email`, `roll` (profiles.role: owner,
        member eller viewer; kalenderns mötesvärd faller tillbaka på ägaren),
        `locale` (arbetsytans), `email_enabled` och `events`. De två sista är None när användaren
        aldrig svarat på frågan; då gäller standarden i
        notifications/kundnotis.py. Läses OSKOPAT, som provperiodens svepare:
        profiles och auth.users går bara att läsa utan tenant-kontext."""
        ...

    async def spara_signaturfil(
        self, tenant_id: str, *, filnamn: str, mime: str, data: bytes
    ) -> dict[str, Any]:
        """Lagrar en bild eller fil till mejlsignaturen (migration 210).
        Returnerar {id, filnamn, mime, storlek}."""
        ...

    async def hamta_signaturfil(self, fil_id: str) -> dict[str, Any] | None:
        """EN fil till den publika vägen, utan tenant: {mime, filnamn, data}, eller None."""
        ...

    async def rakna_signaturfiler(self, tenant_id: str) -> tuple[int, int]:
        """(antal, byte) som kunden lagrat, för taket per kund."""
        ...

    async def reservera_notis(
        self, tenant_id: str, *, user_id: str, handelse: str, objekt: str
    ) -> str | None:
        """Bokar ett notismejl i notis_utskick. Id:t, eller None när samma
        användare redan fått (eller håller på att få) mejlet om samma händelse
        och objekt. Unikheten är dubblettspärren och överlever en omstart."""
        ...

    async def rakna_notiser(self, tenant_id: str, *, user_id: str, sedan: datetime) -> int:
        """Hur många notismejl användaren fått sedan `sedan` (utfallen
        'skickad' och 'samlad'). Underlaget till taket per timme."""
        ...

    async def satt_notis_utfall(self, tenant_id: str, notis_id: str, utfall: str) -> None:
        """'skickad', 'samlad' (mejlet som samlar resten när taket nåtts)
        eller 'tyst' (under taket, täckt av det samlade mejlet)."""
        ...

    async def slapp_notis(self, tenant_id: str, notis_id: str) -> None:
        """Tar bort en bokning vars mejl inte gick iväg, så att nästa försök
        får gå fram. Annars gör spärren ett tillfälligt fel permanent."""
        ...

    async def list_customer_emails(self, tenant_id: str) -> list[str]:
        """Tenantens egna slutkunders mejladresser (ss_customer_identifiers).

        Underlaget till send_guard regel 3:s `egna_kunder`: en befintlig kund
        ska inte få ett kallmejl om det den redan köpt. Fram till 2026-09-20
        skickade schemaläggaren en tom mängd hit — spärren fanns i guarden men
        hade aldrig data att döma mot.
        """
        ...

    async def find_customer(self, tenant_id: str, *, email: str) -> dict[str, Any] | None:
        """Kunden med den här e-postidentifieraren, eller None. Skapar ALDRIG.

        Skild från find_or_create_customer av ett skäl: chattfönstrets
        pollning är anonym, och en läsväg som skapar en kundrad per okänt
        sessions-id vore en skrivväg för vem som helst med en slumpgenerator.
        """
        ...

    async def anvandare_for_adress(self, adress: str) -> dict[str, Any] | None:
        """Den registrerade användaren bakom en mejladress (planen, uppgift
        4.2): `user_id`, `workspace_id`, `tenant_id`, `email` (som den står i
        registret, inte som mejlet skrev den), `roll` och `locale`. Eller None.

        Jämförelsen är exakt, utan skillnad på stora och små bokstäver och på
        mellanslag runt adressen (`anvandaradress`). En adress som bara liknar
        en registrerad ger None, och så gör en adress som hör till mer än en
        användare eller kund, eller till en arbetsyta utan kund: hellre inget
        än fel kund. Läses OSKOPAT, som list_notismottagare: frågan ställs
        innan kunden är känd. Svaret säger bara vem adressen tillhör, inte att
        mejlet kommer från den personen; det avgör äktheten (4.1)."""
        ...

    # -- Samtalsläge (migration 066) ----------------------------------------
    #
    # En rad per (tenant, kund). Saknas raden gäller standardläget — läsaren
    # får alltid en fullständig dict, aldrig None, så att agenten inte
    # behöver särskilja "ny kund" från "kund utan läge".

    async def get_chat_state(self, tenant_id: str, customer_id: str) -> dict[str, Any]: ...

    async def save_chat_state(
        self,
        tenant_id: str,
        customer_id: str,
        *,
        lage: str,
        misslyckade_i_rad: int,
        erbjod_manniska: bool,
        overlamnad_orsak: str | None = None,
        overlamnad_ticket_id: str | None = None,
        sprak: str | None = None,
    ) -> dict[str, Any]:
        """Upsert av hela läget. `overlamnad_at` sätts av lagringen när
        `lage` går från 'agent' till 'overlamnad' (och står kvar vid en
        uppdatering av ett redan överlämnat samtal); den nollas när läget går
        tillbaka till 'agent'. `updated_at` sätts vid varje anrop — det är
        klockan överlämningens giltighetstid räknas från."""
        ...

    async def list_chat_handovers(
        self, tenant_id: str, *, limit: int = 50
    ) -> list[dict[str, Any]]:
        """Överlämnade samtal, senast uppdaterade först, med kundens namn och
        det överlämnade ärendets ämne/kategori/is_test. Portalens Chattar-vy."""
        ...

    async def search_kb(
        self,
        tenant_id: str,
        query: str,
        embedding: list[float] | None = None,
        limit: int = 3,
    ) -> list[dict[str, Any]]:
        """Agentens sökning. Lämnar aldrig tillbaka en artikel vars
        `giltig_till` har passerat (svensk dag); utan giltig_till gäller den
        tills vidare. Träffarna bär `source_url` (migration 117)."""
        ...

    async def kb_cachestatus(self, tenant_id: str) -> tuple[str, date | None]:
        """(basens version, närmaste utgång) för svarscachens KB-version.

        Versionen byter värde i samma transaktion som varje ändring av kundens
        artiklar (Postgres: räknaren ss_kb_version, migration 137), så att ett
        Redis-fel eller ett avbrott efter commit aldrig lämnar gamla svar
        giltiga (Codex-granskningen runda 6). Utgången är den tidigaste
        `giltig_till` som ännu inte passerat (svensk dag), eller None när ingen
        artikel har ett slutdatum framför sig; med den i versionen slutar ett
        cachat svar matcha när en artikel går ut (Codex-granskningen
        2026-11-19)."""
        ...

    async def list_kb(self, tenant_id: str) -> list[dict[str, Any]]:
        """Portalens lista: ALLA artiklar, även utgångna, med `source_url`,
        `giltig_till` och `is_placeholder`, så att kunden ser vad som gått ut
        och vad som bara är exempel."""
        ...

    async def add_kb_article(
        self,
        tenant_id: str,
        *,
        title: str,
        content: str,
        category: str,
        embedding: list[float] | None = None,
        source_url: str | None = None,
        giltig_till: date | None = None,
        is_placeholder: bool = False,
        slag: str | None = None,
        produkt: str | None = None,
        belagg: list[dict[str, Any]] | None = None,
        ursprung: str | None = None,
    ) -> dict[str, Any] | None:
        """Lägger in en artikel. `is_placeholder` sätts BARA av seedningen av
        exempelbasen (`seed_kb.ensure_tenant_kb`). En artikel utan den är eget
        innehåll, och då raderas tenantens exempelrader i samma transaktion
        (Anton 2026-11-25: exemplen ska försvinna när basen fylls på).

        Säljfakta (P7, migration 191): `slag` är ett av config.SALJSLAG,
        `produkt` produktens namn (None = hela företaget), `belagg` varje
        faktum med sitt citat ([{text, citat}]) och `ursprung` ett av
        config.KB_URSPRUNG (None = kundens egen artikel). Ett okänt slag eller
        ursprung är ett ValueError, i båda lagren.

        None när artikeln inte lades till: kunden har redan en artikel ur
        webbplatsen (`ursprung="webbplats"`) för samma produkt och slag
        (migration 192, rättning 2.1). Det gäller bara artiklar med det
        ursprunget; kundens egna och godkända förslag läggs alltid till."""
        ...

    async def delete_kb_article(self, tenant_id: str, artikel_id: str) -> bool:
        """Tar bort EN artikel i tenantens egen bas. False om den inte finns
        (eller tillhör någon annan — RLS gör de två fallen omöjliga att skilja
        åt, och det ska de vara). Kräver migration 069 (delete-grant)."""
        ...

    async def kb_utan_vektor(self, tenant_id: str, *, limit: int = 50) -> list[dict[str, Any]]:
        """Artiklar som sparades medan inbäddningarna var trasiga (2026-09-12
        till 2026-10-06), äldst först. Omindexeringen fyller på dem."""
        ...

    async def satt_kb_vektor(self, tenant_id: str, artikel_id: str, embedding: list[float]) -> None: ...

    async def satt_kb_produkt(
        self, tenant_id: str, artikel_id: str, *, produkt: str | None, title: str
    ) -> bool:
        """Flyttar en säljartikel (kategori salj, med slag) till en annan
        produkt, med ny rubrik (P7, rättning 2.11: en omdöpt produkt). Allt
        annat på artikeln står kvar. False när artikeln inte finns hos kunden,
        inte är en säljartikel med slag, eller när målet redan har en artikel
        ur webbplatsen för samma slag (migration 192)."""
        ...

    async def satt_kb_forslag_produkt(
        self, tenant_id: str, forslag_id: str, *, produkt: str | None, title: str
    ) -> bool:
        """Som satt_kb_produkt, för ett förslag som väntar på kundens beslut."""
        ...

    # -- Webbplatsskanningens utfall (migration 121) --------------------------
    #
    # Skanningen (app/kb_skanning.py) skriver aldrig i kunskapsbasen. Den sparar
    # utkast här, och ett utkast blir en artikel först när kunden lägger till
    # det, genom add_kb_article. Kundens egna artiklar rörs alltså aldrig.

    async def skapa_kb_skanning(
        self,
        tenant_id: str,
        *,
        webbplats: str,
        startad_av: str,
        status: str = "pagar",
        fel: str | None = None,
        profiler: list[str] | None = None,
        adresser: list[str] | None = None,
        fel_kod: str | None = None,
    ) -> dict[str, Any] | None:
        """En ny skanning. `status="fel"` med `fel` för en som inte kunde starta.
        `profiler` är urvalets profiler (support, salj) och `adresser` de
        enskilda sidor kunden lagt till (P7, migration 191). `fel_kod` är den
        stabila koden bredvid meningen i `fel` (migration 192).

        None när kunden redan har en pågående skanning: högst en rad med
        status "pagar" per kund (det unika indexet i migration 192). En rad
        som skapas med `status="fel"` berörs inte."""
        ...

    async def avbryt_pagaende_kb_skanningar(self, tenant_id: str, *, fel: str, fel_kod: str) -> int:
        """Avslutar kundens pågående skanningar som `fel` med skälet, och
        lämnar antalet. Körs när tjänsten startar: hämtningen körs i
        api-processen och överlever ingen omstart (rättning 2.7)."""
        ...

    async def satt_kb_skanning_forlopp(self, tenant_id: str, skanning_id: str, forlopp: dict[str, Any]) -> None:
        """Skriver förloppet ({steg, sidor, sidtak}) på en PÅGÅENDE skanning.
        En avslutad rad rörs inte: ett sent förlopp får aldrig skriva över
        utfallet."""
        ...

    async def list_kb_skanningar(self, tenant_id: str, *, limit: int = 20) -> list[dict[str, Any]]:
        """Kundens senaste skanningar, nyast först."""
        ...

    async def avsluta_kb_skanning(
        self,
        tenant_id: str,
        skanning_id: str,
        *,
        status: str,
        sidor: int | None = None,
        lasbara_sidor: int | None = None,
        forslag: int = 0,
        redan_fanns: int = 0,
        fel: str | None = None,
        utfall: dict[str, Any] | None = None,
        fel_kod: str | None = None,
    ) -> None:
        """`utfall` (migration 191) är vad hämtningen gav: lästa sidor,
        JavaScript-läget, godkända och kasserade fakta, tillagda och förslag.
        `fel_kod` (migration 192) är den stabila koden för skälet i `fel`."""
        ...

    async def senaste_kb_skanning(self, tenant_id: str) -> dict[str, Any] | None:
        """Den senast startade skanningen, eller None om ingen finns."""
        ...

    async def list_kb_forslag(self, tenant_id: str, *, status: str | None = None) -> list[dict[str, Any]]:
        """Utkasten, äldst först. Utan `status` alla, oavsett beslut."""
        ...

    async def add_kb_forslag(
        self, tenant_id: str, skanning_id: str, forslag: list[dict[str, Any]]
    ) -> int:
        """Sparar utkasten (title, content, category, source_url, confidence,
        varningar) som väntande. Returnerar antalet sparade. Säljfakta bär
        också slag, produkt, belagg och ersatter_artikel_id (migration 191)."""
        ...

    async def besluta_kb_forslag(
        self, tenant_id: str, forslag_id: str, *, status: str, artikel_id: str | None = None
    ) -> dict[str, Any] | None:
        """Flyttar ett VÄNTANDE utkast till `tillagd` eller `avvisad` och
        returnerar det. None om det inte finns eller redan är beslutat, så att
        två klick aldrig blir två artiklar."""
        ...

    async def hamta_vantande_kb_forslag(self, tenant_id: str, forslag_id: str) -> dict[str, Any] | None:
        """Ett VÄNTANDE utkast, utan att ta det i anspråk. None annars."""
        ...

    async def lagg_till_kb_forslag(
        self, tenant_id: str, forslag_id: str, *, embedding: list[float] | None
    ) -> dict[str, Any] | None:
        """Gör ett väntande utkast till en ny artikel: artikeln, `tillagd` och
        artikel_id skrivs i EN transaktion, och i samma transaktion raderas
        tenantens exempelrader (`is_placeholder`), som i add_kb_article.
        Returnerar artikeln, eller None om utkastet inte (längre) väntar. Ett
        avbrott lämnar utkastet väntande, ingen artikel och exemplen kvar, så
        att kunden kan försöka igen.

        Ett utkast med `ersatter_artikel_id` (P7) skriver i stället över den
        artikeln på plats, med samma id, när artikeln finns kvar hos kunden
        och själv kom från webbplatsen (`ursprung` satt). Kundens egna
        artiklar skrivs aldrig över: då blir utkastet en ny artikel. En
        artikel ur ett utkast med slag får `ursprung = 'forslag'`."""
        ...

    # -- Agentens föreslagna lärdomar (självlärning, 2026-08-26) -------------
    #
    # Supportens cs:kb-article och leads _fanga_kunskap RÄKNADE UT lärdomar på
    # varje körning och kastade dem — utdatan fanns i step_log och ingenstans
    # annars. Förslagen persisteras nu, men skrivs ALDRIG in i kundens
    # underlag av agenten själv: en människa godkänner (INV-LEARN-001). Det är
    # samma beslut som _fanga_kunskaps docstring pekar på — riskprofilen i att
    # agenten uppdaterar sitt eget facit är en annan, och den är inte tagen.

    async def save_agent_suggestion(
        self,
        tenant_id: str,
        *,
        agent_type: str,
        kind: str,
        title: str,
        content: dict[str, Any],
        dedupe_key: str,
    ) -> dict[str, Any] | None:
        """Sparar ett förslag. Returnerar None vid dubblett (samma dedupe_key
        med status 'ny' hos tenanten) — agenten som ser samma lucka i tio
        ärenden ska ge EN rad att granska, inte tio."""
        ...

    async def list_agent_suggestions(
        self, tenant_id: str, *, status: str | None = None, limit: int = 50
    ) -> list[dict[str, Any]]: ...

    async def rakna_agent_suggestion(
        self, tenant_id: str, suggestion_id: str, *, nyckel: str = ""
    ) -> dict[str, Any] | None:
        """En fråga till på en öppen kunskapslucka (app/kunskapsluckor.py).
        Nyckeln läggs till bland luckans ordval. None när förslaget inte
        längre är öppet."""
        ...

    async def update_agent_suggestion_status(
        self, tenant_id: str, suggestion_id: str, *, status: str, fran: str | None = None
    ) -> dict[str, Any] | None:
        """Sätter 'godkand'/'avfard'. Returnerar raden, eller None om den inte
        finns — anroparen ska kunna svara 404 i stället för att låtsas. Med
        `fran` bara när raden har den statusen, så att två klick ger ett beslut."""
        ...

    async def save_agent_feedback(
        self,
        tenant_id: str,
        *,
        run_id: str,
        verdict: str,
        comment: str | None = None,
        corrected_output: str | None = None,
    ) -> dict[str, Any]:
        """Kundens dom över en körning (agent_feedback, migration 010).

        Tabellen har funnits sedan migration 010 utan en enda kodväg — samma
        felklass som instructions_md: schemat sa att signalen fanns, och
        ingenting samlade in den. Ett run_id som inte finns hos tenanten ska
        kasta (Postgres FK gör det; minnet speglar det uttryckligen), och
        verdict valideras mot check-villkoret i BÅDA lagringarna."""
        ...

    async def list_agent_feedback(
        self, tenant_id: str, *, verdict: str | None = None, limit: int = 50
    ) -> list[dict[str, Any]]: ...

    # -- Kundminne (customer_memory, migration 052) -------------------------
    #
    # mem0:s ADD-only-mönster: fakta läggs till, skrivs aldrig om av
    # pipelinen. Bär ENBART vad kunden själv uppgett (kontamineringsspärren —
    # se migrationens rubrik); injiceras alltid opålitligt-wrappad i
    # user-position.

    async def add_customer_facts(
        self, tenant_id: str, customer_id: str, *, fakta: list[str]
    ) -> int:
        """Sparar en lista korta faktarader. Returnerar antalet sparade.
        Tomma/blanka rader hoppas; dubbletter (exakt samma fakta för samma
        kund) hoppas — tio ärenden om samma telefon ska ge EN rad."""
        ...

    async def get_customer_facts(
        self, tenant_id: str, customer_id: str, *, limit: int = 12
    ) -> list[str]:
        """De senaste faktaraderna, äldst först i returen (läsordning för
        prompten). Limit är injektionstaket, inte lagringstaket."""
        ...

    # -- Golden eval-cases (agent_evals, migration 010 — första kodvägen
    #    2026-08-27). Langfuse/promptfoo-mönstret: golden-setet byggs ur
    #    VERKLIGA produktionsfel, och nedtummad feedback med rättad text blir
    #    automatiskt ett case (se api/leads.lamna_agent_feedback).

    async def save_eval_case(
        self,
        tenant_id: str,
        *,
        agent_type: str,
        input_text: str,
        expected_traits: dict[str, Any],
        approved_output: str | None = None,
    ) -> dict[str, Any]: ...

    async def list_eval_cases(
        self, tenant_id: str, *, agent_type: str | None = None, limit: int = 100
    ) -> list[dict[str, Any]]: ...

    async def get_channel_config(self, tenant_id: str, channel: str) -> dict[str, Any]: ...

    async def get_agent_taxonomy(self, tenant_id: str) -> tuple[str, ...]:
        """A4: kundkonfigurerbar ärendetaxonomi. Tomt/saknat agent_configs-rad
        -> global default (config.CATEGORIES)."""
        ...

    # -- Leads: kontextdokument (Fas A, Del C punkt 1) -----------------------

    async def save_context_doc(
        self, tenant_id: str, *, kind: str, content: str, source: str = ""
    ) -> dict[str, Any]: ...

    async def list_context_docs(
        self, tenant_id: str, *, kind: str | None = None
    ) -> list[dict[str, Any]]: ...

    async def get_latest_context_doc(self, tenant_id: str, *, kind: str) -> dict[str, Any] | None:
        """Senaste versionen av en given kind — det kontextpaketet faktiskt läser."""
        ...

    # -- Leads: send_queue-schemaläggaren (Del J, Fas C-E) -------------------

    async def list_due_send_queue(self, tenant_id: str, now: Any) -> list[dict[str, Any]]:
        """status='queued' och scheduled_at <= now, äldst först. Varje post bär
        `trad_svarad_at` (trådens last_inbound_at)."""
        ...

    async def godkand_ko_ordning(self, tenant_id: str) -> list[dict[str, Any]]:
        """De köade utkast en människa godkänt (`id`, `scheduled_at`), i den
        ordning sändaren tar dem: äldst först (leads/sandplan.py)."""
        ...

    async def utskickskons_lage(self, tenant_id: str, *, nu: Any) -> dict[str, Any]:
        """Kundens utskickskö i tal, för granskarens läge (planen 2026-12-13,
        uppgift 2.5, app/granskare/miljolage.py). Bara antal, koder och tider,
        aldrig en mottagare, ett ämne eller ett spärrskäl i text:
        `per_status` (status -> antal), `sparrar` (lista med `regel`, `orsak`
        och `antal` för köade och stoppade poster, ur `send_guard_regel` och
        `send_guard_orsak`, och `koade`: hur många av dem som är köade och inte
        stoppade utkast som väntar på en människa), `forsenade` (köade vars planerade tid passerat `nu`
        med mer än en timme) och `senast_skickad` (tiden för senaste skickade,
        eller None). Läser i kundens omfång."""
        ...

    async def update_send_queue_status(
        self, tenant_id: str, item_id: str, *, status: str, gate_checks: dict[str, Any]
    ) -> None: ...

    async def get_outreach_thread(self, tenant_id: str, thread_id: str) -> dict[str, Any] | None:
        """Tråden med prospektets `prospect_email` och `company_name`, och
        `mottagare` (migration 175): trådens svarsadress om en finns, annars
        prospektets kontaktadress. Svarsutkastet, utskicket, send_guard och
        avregistreringslänken läser mottagaren härifrån."""
        ...

    async def get_send_queue_item(self, tenant_id: str, item_id: str) -> dict[str, Any] | None:
        """En send_queue-post, eller None om den inte finns hos tenanten."""
        ...

    async def senaste_ko_for_trad(self, tenant_id: str, thread_id: str) -> dict[str, Any] | None:
        """Trådens senaste send_queue-post (vilken status som helst), eller None.
        Körningens utkastvy läser status per lead härifrån."""
        ...

    async def update_outreach_message_text(
        self, tenant_id: str, message_id: str, *, subject: str, body: str
    ) -> None:
        """Skriver om ett EJ skickat utkasts ämne och text (granskarens
        redigering). Ett skickat meddelande rörs aldrig."""
        ...

    async def get_pending_outreach_message(
        self, tenant_id: str, thread_id: str
    ) -> dict[str, Any] | None:
        """Det äldsta outbound-meddelandet i tråden utan sent_at."""
        ...

    async def mark_outreach_message_sent(
        self, tenant_id: str, message_id: str, sent_at: Any, *, avsandare: dict[str, Any] | None = None
    ) -> None:
        """Stämplar meddelandet som skickat. `avsandare` (migration 186) är
        det mejlet faktiskt gick med: `fran_adress`, `fran_namn`, `svar_till`
        och `leverantor_id`. Leadpanelen visar det som "Skickat från"."""
        ...

    # -- Avsändare, mejlval och svarskod (migration 186) ---------------------

    async def list_avsandare(self, tenant_id: str) -> list[dict[str, Any]]:
        """Kundens avsändare, standarden först, sedan äldst först."""
        ...

    async def spara_avsandare(self, tenant_id: str, falt: dict[str, Any]) -> dict[str, Any]:
        """Lägger till avsändaren eller ändrar den som har samma adress.
        Fälten prövas av `kontrollera_avsandare`. Bara fälten som skickas med
        skrivs över på en rad som finns."""
        ...

    async def andra_avsandare(
        self, tenant_id: str, avsandare_id: str, falt: dict[str, Any]
    ) -> dict[str, Any] | None:
        """Ändrar namn, svarsläge eller vidare-adress. None när raden saknas."""
        ...

    async def satt_standardavsandare(self, tenant_id: str, avsandare_id: str) -> bool:
        """Gör raden till kundens standard och ingen annan. Falskt när raden saknas."""
        ...

    async def ta_bort_avsandare(self, tenant_id: str, avsandare_id: str) -> bool: ...

    async def satt_mejlval(self, tenant_id: str, mejlval: str | None) -> None:
        """Kundens val av mejlväg (MEJLVAL), eller None för inget val."""
        ...

    async def sakra_svarskod(self, tenant_id: str, thread_id: str) -> str | None:
        """Trådens kod i svarsadressen. Skapas första gången, sedan densamma.
        None när tråden saknas."""
        ...

    async def trad_for_svarskod(self, kod: str) -> dict[str, Any] | None:
        """`{tenant_id, thread_id}` för koden, över kundgränsen: mottagningen
        vet inte kunden förrän koden slagits upp. Okänd kod ger None."""
        ...

    async def kund_for_snajpadress(self, adress: str) -> dict[str, Any] | None:
        """`{tenant_id, avsandare_id}` för en Snajp-adress, eller None."""
        ...

    async def snajpadress_skickade(self, doman: str, fran: Any) -> int:
        """Antalet utskick från avsändardomänen sedan `fran`, över alla
        kunder: det gemensamma taket för Snajp-adresser."""
        ...

    async def kund_har_mejlat(self, tenant_id: str, adress: str) -> bool:
        """Har kunden en tråd till just den adressen (trådens svarsadress eller
        prospektets kontaktadress)? Svarsmottagningen skickar bara vidare mejl
        från sådana adresser (orkestratörens beslut 2026-12-05)."""
        ...

    async def vidarebefordringar_sedan(self, tenant_id: str, sedan: Any) -> int:
        """Antalet mejl svarsmottagningen skickat vidare till kunden sedan
        `sedan` (händelser med källan `svarsmottagning_vidare`): dygnstaket."""
        ...

    async def list_skickade(self, tenant_id: str, *, limit: int = 200) -> list[dict[str, Any]]:
        """Skickade leadsmejl (outbound, sent_at satt) över alla trådar, senast
        först, med bolag och mottagare — fliken Skickat i Iris-leads
        (Sebbe 2026-10-07). `last_inbound_at` säger om bolaget svarat."""
        ...

    async def antal_skickade(self, tenant_id: str, *, sedan: Any) -> dict[str, int]:
        """{skickat, svarat}: skickade leadsmejl sedan `sedan`, och hur många
        av dem vars tråd fått svar efter utskicket — samma regel som `svarat`
        i Skickat (list_skickade), men räknat i databasen och utan tak.
        Översiktens nyckeltal läste förut hela Skickat-listan (3 MB) för två tal."""
        ...

    async def list_konversationer(self, tenant_id: str, thread_ids: list[str]) -> list[dict[str, Any]]:
        """Trådarnas skickade och inkomna meddelanden (id, thread_id,
        direction, subject, body, sent_at), äldst först per tråd — Skickat
        visar hela konversationen för ett utskick som fått svar (Sebbe
        2026-11-02). Osända och kasserade utkast är inte en del av samtalet."""
        ...

    async def list_replies(self, tenant_id: str, *, limit: int = 50) -> list[dict[str, Any]]:
        """Inkomna svar över ALLA trådar, senast först — arbetsytans Svar-flik.

        `list_outreach_messages` kräver ett thread_id och svarar därför på en
        annan fråga: "vad har sagts i den här tråden". Den här svarar på "vad
        har kommit in", vilket är det en människa öppnar fliken för att se.

        Prospektets namn följer med. Utan det blir listan en rad brödtexter utan
        avsändare, och den som läser måste slå upp varje tråd för hand för att
        veta vem som svarat.
        """
        ...

    async def list_outreach_messages(
        self, tenant_id: str, thread_id: str
    ) -> list[dict[str, Any]]:
        """Alla meddelanden i en tråd, äldst först. Schemaläggaren räknar
        sekvensindex ur den här i stället för ur en räknarkolumn — en räknare
        kan glida isär med verkligheten, och det här avgör om ett mejl går ut
        utan mänsklig granskning."""
        ...

    async def find_outreach_thread(
        self, tenant_id: str, *, prospect_id: str
    ) -> dict[str, Any] | None:
        """LÄSDELEN av ensure_outreach_thread — för GET-vägar som inte får
        skapa. En sidladdning som letar efter ett befintligt utkast (Fas 5.5,
        GET /api/leads/prospects/{id}/utkast) ska inte lämna en tom tråd
        efter sig bara för att den tittade."""
        ...

    async def ensure_outreach_thread(
        self, tenant_id: str, *, prospect_id: str
    ) -> dict[str, Any]:
        """Tråden för ett prospekt — befintlig om en finns, annars skapad.

        Get-or-create och inte create: en tråd per prospekt är modellen
        (uppföljningar och svar hör till SAMMA samtal), och en andra tråd för
        samma prospekt hade delat historiken i två så att sekvensräkningen —
        den som avgör om ett mejl går ut utan granskning — börjar om från noll.

        Metoden fanns inte förrän 2026-08-26: `queue_outreach_message` skrev
        mot ett thread_id som INGEN kodväg någonsin skapade. MemoryStorage
        saknar FK-kontroll och släppte igenom det, så sviten var grön medan
        Postgres hade fällt första riktiga köningen på foreign key-villkoret.
        """
        ...

    async def record_inbound_reply(
        self,
        tenant_id: str,
        *,
        thread_id: str,
        body: str,
        avsandare_epost: str | None = None,
        avsandare_namn: str | None = None,
        rfc_message_id: str | None = None,
    ) -> dict[str, Any]:
        """Ett inkommande prospektsvar: raden i outreach_messages plus
        last_inbound_at på tråden. De två skrivs ihop — ett svar som syns i
        listan men inte stoppar uppföljningsgeneratorn (som läser
        last_inbound_at) hade gett en uppföljning till någon som redan svarat.

        `avsandare_epost` och `avsandare_namn` (migration 175) är mejlets
        avsändarrad: den som faktiskt svarade, som inte alltid är kontakten.
        Adressen sparas gemen.

        `rfc_message_id` (migration 178) är mejlets Message-ID ur inkorgen.
        Sparas bara i formen <...@...> (`giltigt_message_id`); ett syntetiskt id
        ("imap-3", "mock-1") sparas aldrig. Iris svar i tråden får
        In-Reply-To och References ur det."""
        ...

    async def satt_svarsadress(
        self, tenant_id: str, thread_id: str, *, epost: str | None, namn: str | None
    ) -> None:
        """Adressen Iris svar i tråden går till (migration 175). None tömmer
        den, och då gäller prospektets kontaktadress igen. Prövningen av om en
        avsändare får bli svarsadress görs före anropet
        (app/leads/svarsadress.py), aldrig här."""
        ...

    async def satt_tradsprak(self, tenant_id: str, thread_id: str, *, language_state: str) -> None:
        """Trådens språk ('sv' eller 'en_confirmed'). Övergången avgörs av
        `language_gate.confirm_language_state`, aldrig här (INV-LANG-001)."""
        ...

    async def utskick_for_prospekt(self, tenant_id: str, prospect_ids: list[str]) -> dict[str, int]:
        """Körningens översikt (Anton 2026-12-04): för de här leadsen, hur många
        som fått ett första mejl (`kontaktade`), hur många uppföljningar som
        gått ut (`uppfoljningar`, skickade utgående efter det första), hur
        många som svarat på riktigt (`svar`, autosvar räknas inte) och hur
        många som har ett bokat möte (`moten`: ett möte i läget bekräftat,
        inbjudet, accepterat eller genomfört, planen 2026-12-04 del G punkt 8;
        ett lead räknas en gång)."""
        ...

    async def markera_autosvar(self, tenant_id: str, *, thread_id: str, message_id: str) -> None:
        """Ett inkommet meddelande är ett autosvar (app/leads/autosvar.py, Anton
        2026-12-04): märk det och räkna om trådens last_inbound_at ur de
        inkomna meddelanden som inte är autosvar (null om inga finns). Ett
        autosvar gör då inte tråden till en konversation och stoppar inte
        uppföljningarna."""
        ...

    async def list_outreach_threads(self, tenant_id: str) -> list[dict[str, Any]]:
        """Alla trådar med de aggregat uppföljningssvepet dömer på:
        outbound_sent_count, first_outbound_sent_at, last_outbound_sent_at,
        last_inbound_at och has_pending_item (köad/väntande post eller osänt,
        icke-kasserat utkast), plus prospektets `origin` för automationsreglerna
        per typ och `prospect_status`/`arkiverad_at` (ett avslutat eller
        arkiverat lead följs inte upp). Aggregaten räknas i lagringen, varje
        rad en gång (count distinct: två joinade tabeller multiplicerade annars
        varandra) — policyn (NÄR en uppföljning är förfallen) bor i
        app/leads/follow_up_generator.py och är testbar utan databas."""
        ...

    async def utkast_lagen(
        self, tenant_id: str, *, med_text: bool = False, prospect_id: str | None = None,
        bara: list[str] | None = None,
    ) -> dict[str, dict[str, Any]]:
        """Underlaget för utkaststatusen per lead (app/leads/utkaststatus.py),
        nycklat på prospect_id, i EN fråga för hela tenanten (eller ett lead).
        `bara` begränsar svaret till de prospekt-id:n som anges: texten
        (`med_text`) slås då upp för just dem och inte för varje tråd.

        Per lead: thread_id, skickat_at (senaste skickade utgående),
        antal_skickade, och trådens SENASTE köpost (queue_item_id, ko_status,
        gate_checks, scheduled_at; ordnad på created_at). `med_text` lägger
        till det aktuella meddelandet (message_id, subject, body): det väntande
        (osänt, icke-kasserat, senast skapade) i första hand, annars det
        senaste. Ett lead utan tråd saknas i svaret."""
        ...

    async def cancel_pending_sends(self, tenant_id: str, thread_id: str) -> int:
        """Ställer in trådens köade/väntande send_queue-poster. Körs när ett
        svar kommit in: det som låg i kön skrevs till någon som inte hade
        svarat, och den premissen gäller inte längre. Trådens osända utkast
        kasseras samtidigt (migration 107), så att inget av dem väljs som
        väntande text igen. Returnerar antalet inställda poster."""
        ...

    async def list_pending_sends(self, tenant_id: str, thread_id: str) -> list[dict[str, Any]]:
        """Trådens köade/väntande send_queue-poster (queued, awaiting_review),
        äldst först. Köningen läser dem så att en tråd aldrig bär två väntande
        utkast (2026-10-08)."""
        ...

    async def reschedule_pending_sends(
        self, tenant_id: str, thread_id: str, *, until: Any
    ) -> int:
        """Skjuter trådens köade poster till `until` (autosvar/semester).
        Returnerar antalet flyttade."""
        ...

    # -- Mötet som post (migration 179, planen 2026-12-04 del E) -----------
    #
    # Läget 'bekraftad' sätts bara genom app/leads/moten.py, av koden eller av
    # en människa (INV-MOTE-002). Lagringen prövar värdemängderna
    # (kontrollera_mote) men avgör aldrig om ett möte är bekräftat.

    async def skapa_mote(
        self,
        tenant_id: str,
        *,
        prospect_id: str,
        thread_id: str | None,
        lage: str = "forhandlas",
        falt: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Ett nytt möte. `falt` är de övriga kolumnerna i MOTESFALT. Finns
        redan ett aktivt möte i tråden (det delvis unika indexet) returneras
        det i stället, oförändrat."""
        ...

    async def uppdatera_mote(
        self, tenant_id: str, mote_id: str, *, falt: dict[str, Any]
    ) -> dict[str, Any] | None:
        """Skriver fälten i MOTESFALT (och `lage`) och updated_at. Returnerar
        mötet, eller None om det inte finns hos kunden."""
        ...

    async def get_mote(self, tenant_id: str, mote_id: str) -> dict[str, Any] | None: ...

    async def aktivt_mote(self, tenant_id: str, thread_id: str) -> dict[str, Any] | None:
        """Trådens aktiva möte (ett läge i AKTIVA_MOTESLAGEN), eller None."""
        ...

    async def list_moten(
        self,
        tenant_id: str,
        *,
        prospect_id: str | None = None,
        thread_ids: list[str] | None = None,
        lagen: list[str] | None = None,
        fran: Any = None,
        till: Any = None,
    ) -> list[dict[str, Any]]:
        """Kundens möten, efter tid (möten utan tid sist, nyast först bland
        dem). `fran`/`till` gäller start_at och utesluter möten utan tid."""
        ...

    async def skapa_motestid(
        self,
        tenant_id: str,
        *,
        mote_id: str,
        riktning: str,
        start_at: Any,
        slut_at: Any,
        slag: str,
        uttryck: str | None = None,
        meddelande_id: str | None = None,
    ) -> dict[str, Any]:
        """En tid i förhandlingen (lead_mote_tider), läget öppen."""
        ...

    async def list_motestider(self, tenant_id: str, mote_id: str) -> list[dict[str, Any]]:
        """Mötets tider, äldst först."""
        ...

    async def satt_motestid_lage(self, tenant_id: str, tid_id: str, *, lage: str) -> None:
        """Byter en tids läge (öppen, vald, avböjd, utgången)."""
        ...

    async def satt_mote_data(self, tenant_id: str, message_id: str, *, data: dict[str, Any] | None) -> None:
        """Tiderna ett utkast föreslår eller bekräftar (outreach_messages.mote_data,
        migration 179), som data bredvid texten. Läses när mejlet skickas."""
        ...

    # -- Kalenderkopplingen (migration 181, planen 2026-12-04 del F) --------
    #
    # Bara app/kalender/ läser och skriver de här. Nycklarna lagras krypterade
    # (`nycklar`, Fernet med INTEGRATION_NYCKEL) och lagringen ser dem aldrig i
    # klartext.

    async def spara_kalendertillstand(
        self,
        tenant_id: str,
        *,
        nonce: str,
        user_id: str,
        leverantor: str,
        verifierare: str,
        giltig_till: Any,
    ) -> None:
        """Ett påbörjat inloggningsflöde. `verifierare` är krypterad."""
        ...

    async def ta_kalendertillstand(self, tenant_id: str, nonce: str) -> dict[str, Any] | None:
        """Läser OCH tar bort tillståndet i ett steg, så att det aldrig går att
        använda två gånger. None när det inte finns (redan använt)."""
        ...

    async def spara_kalenderkoppling(
        self,
        tenant_id: str,
        *,
        user_id: str,
        leverantor: str,
        konto_epost: str | None,
        behorigheter: list[str],
        nycklar: str,
        atkomst_giltig_till: Any,
    ) -> dict[str, Any]:
        """Kopplar (eller kopplar om) användarens kalender hos leverantören.
        En befintlig rad för samma användare och leverantör får nya nycklar,
        läget aktiv och inget fel; dess id står kvar."""
        ...

    async def get_kalenderkoppling(self, tenant_id: str, koppling_id: str) -> dict[str, Any] | None: ...

    async def list_kalenderkopplingar(
        self, tenant_id: str, *, user_id: str | None = None, lage: str | None = None
    ) -> list[dict[str, Any]]:
        """Kundens kopplingar, äldst först."""
        ...

    async def uppdatera_kalenderkoppling(
        self, tenant_id: str, koppling_id: str, *, falt: dict[str, Any]
    ) -> dict[str, Any] | None:
        """Skriver fälten i KALENDERKOPPLINGSFALT och updated_at i ETT steg:
        en förnyelse sparar den nya förnyelsenyckeln, åtkomstnyckeln och
        släppt lås tillsammans."""
        ...

    async def las_kalenderkoppling_for_fornyelse(
        self, tenant_id: str, koppling_id: str, *, nu: Any, till: Any
    ) -> dict[str, Any] | None:
        """Tar förnyelselåset (`fornyas_till`) om det är fritt eller har gått
        ut, och returnerar raden. None när någon annan håller det."""
        ...

    async def radera_kalenderkoppling(self, tenant_id: str, koppling_id: str) -> bool: ...

    # Sändkön för kalenderinbjudningar (migration 182). Bara app/kalender/utskick.py.

    async def koa_kalenderutskick(
        self,
        tenant_id: str,
        *,
        mote_id: str,
        atgard: str,
        start_at: Any = None,
        slut_at: Any = None,
        meddelande_id: str | None = None,
    ) -> dict[str, Any]:
        """En post i kön, läget koad. Finns redan en koad post för samma möte
        och åtgärd returneras den (det delvis unika indexet)."""
        ...

    async def list_kalenderutskick(
        self, tenant_id: str, *, mote_id: str | None = None, status: str | None = None
    ) -> list[dict[str, Any]]:
        """Kundens poster, äldst först."""
        ...

    async def satt_kalenderutskick(self, tenant_id: str, utskick_id: str, *, falt: dict[str, Any]) -> None:
        """Skriver fälten i KALENDERUTSKICKSFALT och updated_at."""
        ...

    # -- Iris-konversationer (migration 149) --------------------------------

    async def logga_handelse(
        self,
        tenant_id: str,
        *,
        prospect_id: str,
        thread_id: str | None,
        typ: str,
        kalla: str = "kod",
        detalj: dict[str, Any] | None = None,
        notis: bool = False,
        last: bool = False,
    ) -> dict[str, Any]:
        """En rad i konversationens händelselogg (lead_handelser). `notis`
        gör den till en notis i Snajp; `last` markerar den som läst direkt
        (en människas egen åtgärd är ingen nyhet för henne)."""
        ...

    async def list_handelser(self, tenant_id: str, *, thread_id: str) -> list[dict[str, Any]]:
        """Trådens händelser, äldst först."""
        ...

    async def list_notiser(self, tenant_id: str, *, limit: int = 30) -> list[dict[str, Any]]:
        """Notiserna, nyast först, med bolagets namn (company_name)."""
        ...

    async def antal_olasta_notiser(self, tenant_id: str) -> int: ...

    async def markera_notiser_lasta(
        self, tenant_id: str, *, ids: list[str] | None = None, thread_id: str | None = None
    ) -> int:
        """Markerar olästa notiser som lästa: de angivna, trådens, eller alla
        (inget av dem angivet). Returnerar antalet."""
        ...

    async def konversationstradar(self, tenant_id: str) -> list[dict[str, Any]]:
        """En rad per konversation: en tråd med ett inkommet svar, ett
        stegbyte eller ett mejl utanför Snajp, eller vars lead har ett möte.
        Arkiverade leads och exempelbolag står utanför. Per rad: trådens och
        prospektets fält (thread_id, prospect_id, svarsklass, steg, aterkom_datum,
        last_inbound_at, company_name, contact_name, contact_email, status),
        senaste svaret (svar_id, svar_body, svar_at), det väntande utkastet
        (utkast_id, utkast_subject, utkast_body, utkast_at), senast_skickat_at,
        antal_meddelanden, olasta (olästa notiser) och senaste_handelse_at."""
        ...

    async def satt_trad_steg(self, tenant_id: str, thread_id: str, *, steg: str | None, aterkom_datum: Any) -> None:
        """Det steg en människa valt (outreach_threads.steg) och återkomdatumet
        (None tar bort det)."""
        ...

    async def nolla_trad_steg(self, tenant_id: str, thread_id: str) -> None:
        """Ett nytt svar: det manuella steget gäller inte längre (datumet står kvar)."""
        ...

    async def aterkom_datum(self, tenant_id: str) -> dict[str, Any]:
        """prospect_id → återkomdatum, för trådar som har ett."""
        ...

    async def aterstall_utkast(self, tenant_id: str, thread_id: str, message_id: str) -> bool:
        """Tar tillbaka ett kasserat, osänt utkast. False om det inte finns,
        redan är skickat eller inte är kasserat."""
        ...

    async def ny_granskningspost(self, tenant_id: str, thread_id: str, *, scheduled_at: Any) -> dict[str, Any]:
        """En köpost som väntar på granskning, för ett utkast som saknar en
        aktiv post (det återställda, eller ett vars post ställts in)."""
        ...

    # -- Leads: underlaget send_guard dömer på (DEL 2.3) --------------------
    #
    # VARJE metod här har en motsvarighet i BÅDE MemoryStorage och
    # PostgresStorage, med samma validering. Det var precis den luckan som
    # dolde agent_type-buggen i månader: en väg som fungerade i minnet och
    # tyst gjorde något annat mot Postgres.

    async def list_suppressions(self, tenant_id: str) -> set[str]:
        """Adresser som avregistrerat sig. Gäller HELA tenanten, inte en
        enskild kampanj — en avregistrering som bara gällde kampanjen hade
        gjort löftet i mejlet till ett brutet löfte."""
        ...

    async def add_suppression(self, tenant_id: str, *, email: str, reason: str) -> None:
        """Skrivs av avregistreringslänken. Ska gälla omedelbart."""
        ...

    async def list_begransade(self, tenant_id: str) -> set[str]:
        """Adresser med en aktiv begränsning av behandlingen (GDPR art. 18,
        migration 124). Gäller ALLA kunder: begäran gäller personen.
        `tenant_id` skopar bara anslutningen. Skrivs aldrig härifrån, bara av
        scripts/gdpr_radera.py --begransa."""
        ...

    async def avregistreringstoken(self, tenant_id: str, *, email: str) -> str:
        """Den ogenomskinliga token som gör avregistreringslänken klickbar.

        Idempotent per (tenant, adress): samma mottagare ska ha SAMMA länk i
        alla utskick. En ny token per mejl hade gjort den gamla länken i ett
        tidigare mejl till en död länk, och det är precis den länk någon
        letar upp när hen tröttnat.
        """
        ...

    async def count_sent_outreach(self, tenant_id: str, *, since: Any = None) -> int:
        """Antal FAKTISKT skickade utgående meddelanden. Räknas ur sent_at och
        inte ur send_queue-status, eftersom det är sent_at som betyder att ett
        mejl lämnat huset."""
        ...

    async def storsta_dagsvolym(self, tenant_id: str, *, dagar: int = 7) -> int:
        """Största antal skickade utgående på EN svensk kalenderdag de senaste
        `dagar` dagarna, INNEVARANDE dag oräknad. Underlaget för
        upptrappningstaket (send_guard regel 5d): dagens tak är den här
        volymen gånger UPPTRAPPNING_FAKTOR. Dagens egna skickade räknas inte —
        taket hade annars jagat sin egen svans (varje skickat mejl höjer
        taket) och aldrig bundit. Svensk dag och inte UTC, eftersom
        sändfönstret (08–17 svensk tid) definierar en sänddag. 0 när inget
        skickats i fönstret."""
        ...

    async def leveransutfall(self, tenant_id: str, *, dagar: int = 14) -> dict[str, int]:
        """`{skickade, studsade, klagomal}` bland utgående mejl skickade de
        senaste `dagar` dagarna. Underlaget för leveransstoppet (send_guard
        regel 5e); utfallen skrivs av Resends webhook (markera_leverans)."""
        ...

    async def markera_leverans(
        self, tenant_id: str, message_id: str, *, utfall: str, at: Any
    ) -> dict[str, Any] | None:
        """Sätter `leverans` ('studs' eller 'klagomal') på ett skickat
        meddelande. Ett klagomål skrivs aldrig över av en studs. Returnerar
        meddelandet (med thread_id) eller None om det inte finns hos tenanten."""
        ...

    async def utskick_for_studs(
        self, tenant_id: str, *, fran_adress: str, mottagare: str, original_id: str | None, dagar: int = 30
    ) -> str | None:
        """Id på det skickade utskick en leveransrapport i kundens inkorg
        gäller (email_pipeline/studs.py), eller None. Utskicket ska ha gått de
        senaste `dagar` dagarna från `fran_adress` (inkorgens egen adress) till
        `mottagare` (trådens mottagare: svarsadressen, annars prospektets
        adress). Ett utskick vars `leverantor_id` är `original_id` går först,
        sedan det senaste."""
        ...

    async def last_contact_with_company(
        self, tenant_id: str, foretagsnyckel: str, *, utom_trad: str | None = None
    ) -> Any | None:
        """När bolaget senast kontaktades, oavsett kontaktperson. Nyckeln är
        FÖRETAGET — ett bolag som byter kontaktperson ska inte kunna få ett
        nytt kallmejl dagen efter.

        `utom_trad`: leadets egen tråd räknas inte. 90-dagarsspärren gäller ett
        NYTT kallmejl; en uppföljning eller ett svarsutkast i samma samtal
        stoppades annars av samtalets eget första mejl (2026-10-08)."""
        ...

    # -- G11: segmentaggregatet (den enda avsiktliga tenantgränsöverskridningen) --

    # -- Webbpoolen (migration 108, INV-SEC-008): plattformstabell utan tenant --

    async def webbpool_hamta(self, domaner: list[str]) -> dict[str, dict[str, Any]]:
        """Poolens rader för domänerna, nycklade på domän."""
        ...

    async def webbpool_spara(self, rad: dict[str, Any]) -> None:
        """Upsert på domän. Bara bolagsnivå (webbpool.POOLFALT); ett befintligt
        värde skrivs aldrig över med None."""
        ...

    async def webbpool_ofordelade(
        self, mottagare: str, *, lan: list[str], nivaer: list[str], limit: int = 200
    ) -> list[dict[str, Any]]:
        """Bedömda rader i länen och nivåerna som mottagaren inte fått."""
        ...

    async def webbpool_markera_fordelad(self, mottagare: str, domaner: list[str], list_id: str | None) -> None: ...

    async def get_segment_ab_aggregate(self) -> list[dict[str, Any]]:
        """Inget tenant_id-argument — se app/leads/segment_aggregate.py och
        migration 013 för varför det är avsiktligt."""
        ...

    # -- G10: revisionslogg per agentkörning --------------------------------

    async def log_agent_run(
        self,
        tenant_id: str,
        *,
        agent_type: str,
        pack_version: str,
        skills_used: list[str],
        input_text: str,
        output_text: str,
        step_log: list[dict[str, Any]],
        tokens_in: int,
        tokens_out: int,
        latency_ms: int,
        is_test: bool = False,
        # Migration 055. "<provider>:<modell>" (settings.llm_provider +
        # settings.model), eller "svarscache" för en cacheträff som inte
        # körde någon modell alls. None för anropare som (ännu) inte skickar
        # det — kolumnen är nullable av samma skäl.
        model: str | None = None,
        # Fas 7 (migration 101): systemlagrens text, {hash: text}, ur
        # RunTrace.lagertexter(). Läggs EN gång per unik hash i prompt_lager
        # (insert … on conflict do nothing); step_log bär bara hashen. Ett fel
        # där fäller aldrig loggningen av körningen.
        prompt_lager: dict[str, str] | None = None,
        # Kolumnen finns sedan migration 025 men skrevs aldrig. Insynens kedja
        # per bolag (GET /api/admin/prospects/{id}/kedja) hittar körningarna
        # genom den.
        prospect_id: str | None = None,
    ) -> dict[str, Any]:
        """Skrivs för VARJE körning. Krävs för DSAR och för att kunna felsöka
        ett dåligt svar i efterhand (plan G10).

        `is_test` märker körningar startade från adminytans testyta. De skrivs
        som alla andra men får aldrig räknas som kundvolym — se migration 036.
        Parametern står i PROTOKOLLET och inte bara i Postgres-implementationen,
        eftersom en signatur som skiljer sig mellan lagren är exakt hur
        agent_runs kunde avvisa varje leads-körning i ett halvår med grön
        testsvit."""
        ...

    async def list_agent_runs(
        self, tenant_id: str, *, agent_type: str | None = None, limit: int = 50,
        sammandrag: bool = False, prospect_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Kundens körningar, nyast först. `sammandrag` ger bara mätvärdena
        (AGENT_RUN_SAMMANDRAG): indata, utdata och stegloggen väger i snitt
        54 kB per rad och bär agentens promptar. `prospect_id`: bara ett bolags
        körningar (utkastets underlag, V2-utkastets struktur). Läser i kundens
        omfång; kundvägar använder den här och aldrig `list_agent_runs_all`
        (INV-SEC-016)."""
        ...

    async def hamta_agent_run(self, tenant_id: str, run_id: str) -> dict[str, Any] | None:
        """EN körning hos kunden, hela raden. None om den inte finns hos just
        den kunden."""
        ...

    async def get_prompt_lager(self, hashar: list[str]) -> dict[str, str]:
        """Lagertexterna för de givna hasharna (prompt_lager, migration 101).
        Saknade hashar saknas i svaret — en äldre körning, eller en text vars
        skrivning föll."""
        ...

    # -- Leads-jobbens liggare (INV-JOB-002) --------------------------------

    async def set_leads_job_status(
        self,
        tenant_id: str,
        *,
        job_id: str,
        status: str,
        scope: str = "research",
        prospect_id: str | None = None,
        korning: dict[str, Any] | None = None,
        error: str | None = None,
        is_test: bool | None = None,
    ) -> None:
        """Skriver/uppdaterar EN rad i leads_job_ledger (migration 059, 080).

        `korning`, `error` och `is_test` (080, INV-JOB-003) skrivs bara när de
        ges — None lämnar kolumnen orörd, så ett statusbyte aldrig raderar
        ett tillstånd som skrevs steget innan.

        Liggaren är sanningen om huruvida ett leads-jobb redan är färdigt.
        Redis-jobbposten (app/jobs/store.py) auto-failar efter 300 s och
        TTL:ar efter 3 600 s — vid ett XAUTOCLAIM-återtag efter en deploy
        såg vakten därför aldrig "completed" för köade batchjobb och körde
        om hela research+utkast-kedjan (uppmätt 2026-09-01: ~18 kr utan
        användarhandling). Vakten läser liggaren FÖRST; Postgres gäller vid
        konflikt med Redis. Metoden står i PROTOKOLLET av samma skäl som
        log_agent_run: en signatur som bara finns i ett lager är så
        halvårsbuggar föds."""
        ...

    async def summa_iris_bestallt(self, tenant_id: str, *, sedan: datetime) -> int:
        """Dagstakets förbrukning (app/leads/dagstak.py, migration 171): summan
        av `bestallt` i kundens körningar (scope 'batch') och autopilotens
        uppföljningar (scope 'uppfoljning', en per rad, Anton 2026-11-30), inte
        test, inte 'failed', skapade från och med `sedan`. Rader utan
        `bestallt` räknas inte."""
        ...

    async def ledger_reservera(
        self,
        tenant_id: str,
        *,
        job_id: str,
        scope: str,
        prospect_id: str | None = None,
        bestallt: int | None = None,
    ) -> bool:
        """Skriver EN färdig liggarrad om ingen finns med det `job_id`, i ett
        steg (insert … on conflict), så att två som försöker samtidigt inte
        båda får den. En rad som står som 'failed' (släppt med `ledger_slapp`)
        tas över och får ny tidpunkt. Sant = anroparen fick raden.

        Bär markörer som inte är jobb men ska överleva en omstart och gälla
        över flera processer: dagens autopilotkörning (scope 'autopilot',
        app/leads/autopilot.py) och leads som kunden följer upp själv (scope
        'uppfoljning_manuell'). Raderna syns inte bland körningarna (som läser
        scope 'batch' och 'lista') och räknas inte mot dagstaket."""
        ...

    async def ledger_slapp(self, tenant_id: str, job_id: str) -> None:
        """Släpper en reserverad rad (status 'failed'): den räknas inte längre,
        och nästa `ledger_reservera` med samma id får den."""
        ...

    async def boka_uppfoljning(
        self,
        tenant_id: str,
        *,
        job_id: str,
        prospect_id: str | None,
        tak: int | None,
        dagsmal: int | None,
        sedan: datetime,
        dagsmal_sedan: datetime | None = None,
    ) -> dict[str, Any]:
        """Reserverar EN av autopilotens uppföljningar (scope 'uppfoljning',
        `bestallt` 1) under samma lås per kund som `boka_iris_korning`.

        Två gränser. Taket räknas från `sedan` och dagsmålet från
        `dagsmal_sedan` (svensk midnatt; samma som `sedan` om den inte ges, och
        skild från den när taket räknas per vecka, dagstak.ram):
          * `tak`: dagstaket. Körningarnas beställda leads och uppföljningarna
            får tillsammans inte gå över det. None = kunden har inget tak.
          * `dagsmal`: autopilotens antal per dag när den är på. Dagens
            autopilotkörning (markörens `bestallt`) och uppföljningarna får
            tillsammans inte gå över det. None = autopiloten är av.

        Returnerar {"bokad": bool, "skal": None | "dagstak" | "dagsmal"}. En
        uppföljning som redan är bokad (samma `job_id`, inte släppt) räknas
        inte en gång till och svarar bokad."""
        ...

    async def autopilot_idag(self, tenant_id: str, *, sedan: datetime) -> dict[str, Any]:
        """Autopilotens förbrukning från `sedan`: {"korning": det beställda
        antalet i dagens autopilotkörning eller None om ingen startats,
        "uppfoljningar": antalet bokade uppföljningar}."""
        ...

    async def autopilot_period(self, tenant_id: str, *, sedan: datetime) -> dict[str, Any]:
        """Autopilotens bokningar från `sedan`, summerade: {"korningar": beställda
        leads i autopilotens körningar, "uppfoljningar": bokade uppföljningar}.
        Underlaget för hur stor andel av antalet som går till uppföljningar."""
        ...

    async def manuellt_uppfoljda(self, tenant_id: str) -> set[str]:
        """Trådarna (thread_id) där kunden själv skapat en uppföljning (scope
        'uppfoljning_manuell'). Autopiloten följer inte upp dem."""
        ...

    async def antal_godkanda_utkast(self, tenant_id: str) -> int:
        """Hur många utkast en människa hos kunden har godkänt: köposter som
        bär ett mänskligt godkännande eller redan har gått ut. Underlaget för
        frågan om autopiloten efter de tre första (Anton 2026-11-30)."""
        ...

    async def boka_iris_korning(
        self,
        tenant_id: str,
        *,
        job_id: str,
        bestallt: int,
        is_test: bool,
        tak: int | None,
        sedan: datetime,
    ) -> dict[str, Any]:
        """Skriver körningens köade liggarrad (scope 'batch', status 'queued',
        `bestallt`) om beställningen ryms under `tak`, i ETT steg under ett lås
        per kund, så att två starter i följd inte båda ryms. `tak=None` eller
        `is_test` bokar alltid. Returnerar {"bokad": bool, "forbrukat": int},
        där förbrukat är summan före den här bokningen (summa_iris_bestallt).
        En avvisad bokning skriver ingenting."""
        ...

    async def get_leads_job_status(self, tenant_id: str, job_id: str) -> str | None:
        """Läser liggarens status för ETT jobb: 'queued' | 'processing' |
        'completed' | 'failed' — eller None om raden saknas (jobb från före
        migration 059, eller en annan miljös jobb)."""
        ...

    async def list_prospekt_i_research(self, tenant_id: str) -> set[str]:
        """Prospekten vars researchjobb står i queued eller processing i
        liggaren (scope research/research_and_draft; ett rent utkastjobb är
        ingen research). Underlaget för den härledda statusen "Research
        pågår" i GET /api/leads/prospects (Sebbe 2026-10-07): härledd i
        stället för lagrad, så att en process som dör aldrig lämnar ett bolag
        fast i den — städaren failar jobbet och bolaget står som Ny igen."""
        ...

    async def utkastjobb_lage(self, tenant_id: str) -> dict[str, dict[str, Any]]:
        """Det senaste rena utkastjobbet (scope 'utkast', Skapa om utkast utan
        ny research) per prospekt: {prospect_id: {status, error}}. Visar
        "Skriver utkast" medan jobbet står i queued/processing, och skälet när
        det slutade utan ett utkast i kön — också efter en omladdning."""
        ...

    async def list_leads_korningar(
        self,
        tenant_id: str,
        *,
        limit: int = 20,
        arbetsminne: bool = False,
        status: str | None = None,
        utom: str | None = None,
        sammandrag: bool = False,
        produkt_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Tenantens körningar (liggarens batch- och listrader), nyast
        först: job_id, status, scope, is_test, created_at, updated_at,
        completed_at, error, korning (INV-JOB-003). Prospektjobben (scope
        research/research_and_draft/draft) är inte körningar och tas inte
        med — de är körningens barn och står i `korning.jobs`.

        `korning` är UTAN motorns arbetsminne (kandidater, webbpool, listspar,
        utslag, rapporterade) om inte `arbetsminne=True`: i en körning på 200
        var det flera MB per rad, och att läsa det för varje lista låste API:t
        (main 2026-11-07). `status` och `utom` (ett job_id) filtrerar i frågan.

        `sammandrag=True` (körningslistan i vyerna): dessutom utan `tratt` och
        `jobs`, med `tratt_antal` och `jobs_antal` i stället
        (app/leads/listvy.py:korning_sammandrag).

        `produkt_id` (planen P6): bara körningarna som beställts för den
        produkten (`korning.produkt_id`), filtrerat i frågan så att en äldre
        körning hittas också när de senaste hundra gäller annat."""
        ...

    async def list_andra_korningars_bolag(
        self, tenant_id: str, *, utom: str, limit: int = 20
    ) -> list[dict[str, Any]]:
        """Bara bolagsidentiteterna i kundens ANDRA pågående körningar (status
        'processing', inte klara, med tillstånd), nyast först, för dubblettskyddet
        i api/leads.py:_andra_korningars_bolag. Per rad: job_id, vilande (bool),
        kandidater och listspar som [{company_name, orgnr}], tratt som [namn].
        En vilande körnings tratt och listspår skickas inte (tomma listor): den
        söker inte, och dess tratt är varje bolag den någonsin prövat. Ersätter
        list_leads_korningar(arbetsminne=True), som avkodade hela arbetsminnet
        för varje annan körning i varje sökrunda."""
        ...

    async def get_sidcache(self, tenant_id: str, url: str) -> dict[str, Any] | None:
        """Sidcachen (migration 093, app/leads/sidhamtning.py): {innehall, fel, hamtad_at}."""
        ...

    async def put_sidcache(self, tenant_id: str, url: str, *, innehall: str | None, fel: str | None) -> None:
        """Skriver över raden för (kund, url) och stämplar hamtad_at = nu."""
        ...

    async def ta_sidcacheplats(self, tenant_id: str, url: str, *, tak: int) -> bool:
        """En räknare i sidcachen (P9, granskningen M2/S3): ökar raden för (kund, url) med
        ett och svarar True, eller svarar False utan att öka när räknaren redan står på
        `tak`. Atomiskt: två samtidiga anrop kan aldrig båda ta den sista platsen."""
        ...

    async def slapp_sidcacheplats(self, tenant_id: str, url: str) -> None:
        """Lämnar tillbaka en plats som tagits med ta_sidcacheplats (aldrig under noll)."""
        ...

    async def set_korning_styrning(self, tenant_id: str, job_id: str, styrning: str | None) -> bool:
        """Sätter `korning.styrning` ('paus' | 'avbruten' | None) atomiskt på
        en pågående Iris-körning. Bara den här metoden skriver fältet:
        set_leads_job_status bevarar det, så motorns helskrivning av
        tillståndet (som kan ha läst före pausen) aldrig nollar den. False när
        körningen inte finns, inte är en pågående batch eller redan är klar."""
        ...

    async def get_leads_korning(
        self, tenant_id: str, job_id: str, *, arbetsminne: bool = True
    ) -> dict[str, Any] | None:
        """EN körning med samma fält som list_leads_korningar, eller None.
        Här är arbetsminnet MED som standard: motorn läser tillståndet och
        skriver tillbaka det helt, och ett bortskuret arbetsminne vore borta."""
        ...

    async def get_korning_styrning(self, tenant_id: str, job_id: str) -> str | None:
        """Bara `korning.styrning` ('paus' | 'avbruten' | None). Motorn frågar
        före varje bolag; att läsa hela tillståndet för det låste API:t."""
        ...

    async def sum_leads_tokens(self, tenant_id: str, *, hours: int = 24) -> int:
        """Summan tokens_in + tokens_out för leads-agenttyperna
        ('leads_research', 'leads_outreach', 'leads_svar', 'leads_followup')
        de senaste `hours` timmarna — budgetgrindens fråga
        (app/leads/budget.py). Testkörningar räknas MED: de kostar samma
        pengar hos leverantören som skarpa körningar."""
        ...

    async def sum_support_tokens(self, tenant_id: str, *, hours: int = 24) -> int:
        """Supportens motsvarighet till sum_leads_tokens: summan för
        SUPPORT_BUDGET_AGENT_TYPES de senaste `hours` timmarna — frågan
        bakom supportbudgeten (app/budget.py). Testkörningar räknas MED,
        av samma skäl."""
        ...

    async def daily_support_usage(
        self, tenant_id: str, *, days: int = 30
    ) -> list[dict[str, Any]]:
        """Journalens dagliga serie (GET /api/usage): en rad per dag med
        körningar för SUPPORT_BUDGET_AGENT_TYPES, nyaste först. Fält per rad:
        `datum` (ISO-dag), `korningar`, `korningar_test`, `tokens_in`,
        `tokens_out`. Dagar utan körningar utelämnas — en tom dag är ingen
        rad, inte en nollrad (till skillnad från weekly_analytics, som är en
        kurva och behöver sina hål ifyllda)."""
        ...

    # -- Leadslistor (tillägget 'leadlists', migration 060) -----------------
    #
    # Metoderna står i PROTOKOLLET av samma skäl som log_agent_run: en
    # signatur som bara finns i ett lager är så halvårsbuggar föds.

    async def create_lead_list(
        self,
        tenant_id: str,
        *,
        titel: str,
        icp: dict[str, Any],
        antal: int,
        is_test: bool = False,
        kalla: str = "sok",
        kallistor: list[str] | None = None,
        kontaktfilter: str | None = None,
        importinfo: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """`kalla`, `kallistor`, `kontaktfilter` (migration 082): en kombinerad
        lista bär sina källistor och filtret som användes, så bygget går att
        granska i efterhand. 'sok' för allt som byggs av en sökning.
        `importinfo` (migration 152): importens kvitto, bara för import/crm."""
        ...

    async def satt_importinfo(self, tenant_id: str, list_id: str, importinfo: dict[str, Any] | None) -> None:
        """Ersätter listans importkvitto (migration 152): en import i flera
        delar skriver det slutliga kvittot med den sista delen."""
        ...

    async def set_lead_list_status(
        self, tenant_id: str, list_id: str, *, status: str, felorsak: str | None = None
    ) -> None:
        """'bestalld' | 'byggs' | 'klar' | 'fel' — spegel av check-villkoret
        i migration 060 (minnet ska kasta där Postgres kastar)."""
        ...

    async def list_lead_lists(self, tenant_id: str, *, limit: int = 50) -> list[dict[str, Any]]:
        """Nyaste först, med `item_count` per rad."""
        ...

    async def saljlista_fyll_pa(self, tenant_id: str, rader: list[dict[str, Any]]) -> int:
        """Skriver färdiga rader till arbetsytans säljlista (public.saljlista,
        migration 103/105): nycklarna foretagsnamn, orgnr, kontaktperson,
        kontaktnummer, kontaktmail, anteckningar. Dedupliklerar mot befintliga
        rader på orgnr-siffror eller bolagsnamn och returnerar antalet
        inlagda. Finns ingen arbetsyta för tenanten skrivs ingenting (0)."""
        ...

    async def get_lead_list(self, tenant_id: str, list_id: str) -> dict[str, Any] | None: ...

    async def add_lead_list_item(
        self, tenant_id: str, *, list_id: str, **falt: Any
    ) -> dict[str, Any]:
        """En rad i listan. `item_typ` defaultar till 'bolag' — MVP:n skriver
        aldrig 'privatperson' (juridiskt beslut, se migration 060).
        `avtalsslut` (ISO-datum) och `extra` (dict) från importen (migration
        152) skrivs bara när de har ett värde, och kommer tillbaka som ISO-
        sträng respektive dict."""
        ...

    async def list_lead_list_items(
        self, tenant_id: str, list_id: str, *, med_flyttade: bool = False
    ) -> list[dict[str, Any]]:
        """Listans rader utom de som flyttats till Iris eller ringlistan
        (`signal='flyttad'`): ett bolag visas på ett ställe (2026-10-08).
        `med_flyttade` för åtgärder på EN rad som redan kan ha flyttats."""
        ...

    async def uppdatera_listrad(self, tenant_id: str, item_id: str, falt: dict[str, Any]) -> None:
        """Processa om (2026-10-08): kontaktsökningens fynd skrivs på raden.
        Bara LISTRAD_UPPDATERBARA; övriga nycklar ignoreras."""
        ...

    async def satt_listprocessering(self, tenant_id: str, list_id: str, processering: dict[str, Any] | None) -> None:
        """Förloppet för listans Processa om / Skapa utkast (migration 110)."""
        ...

    async def listkopplade_prospekt(self, tenant_id: str) -> set[str]:
        """Prospekt som är en listrads bakgrundspost (migration 110). Iris-
        tabellen visar dem inte: bolaget står i sin lista."""
        ...

    async def markera_listrad_flyttad(self, tenant_id: str, item_id: str, *, signal_detalj: str) -> None:
        """Raden blev ett prospekt. Den raderas aldrig (Antons beslut
        2026-10-07) men döljs: `signal='flyttad'` och var den hamnade."""
        ...

    # -- Efterkontrollen (P8, migration 190) -----------------------------------

    async def spara_kontaktspar(
        self,
        tenant_id: str,
        *,
        prospect_id: str | None = None,
        item_id: str | None = None,
        spar: dict[str, Any],
        falt: dict[str, Any] | None = None,
        kontrollerad: datetime | None = None,
    ) -> None:
        """Efterkontrollens spår på ett prospekt ELLER en listrad (exakt ett
        av id:na), `efterkontroll_at = now()` (eller `kontrollerad`, som flytten
        till main tar med från development), och de kontaktfält kontrollen
        hittat. `website` skrivs när ett värde finns (kontrollen prövar
        radens sajt först och ersätter bara en som fallit); `contact_email`
        och `contact_phone` fyller bara ett tomt fält, ett befintligt skrivs
        aldrig över (granskningen 2026-12-05). Ett id i fel form är en rad
        som inte finns: ingenting skrivs."""
        ...

    async def efterkontroll_urval(
        self, tenant_id: str, *, aldre_an: datetime, skapad_efter: datetime, limit: int,
        max_dagliga: int = 2,
    ) -> list[dict[str, Any]]:
        """Det dagliga svepets rader: skarpa ringprospekt (inte arkiverade,
        inte avslutade) och listspårets rader (`signal` listspar eller ring,
        i en lista som inte är en provkörning), skapade efter `skapad_efter`,
        aldrig en enskild firma, och kontrollerade före `aldre_an` eller
        aldrig. Av dem bara (a) rader som aldrig kontrollerats och (b) rader
        vars spår bär `omprova` (ett betalt steg stängdes av kredit, kvot,
        tak eller tid) och som det dagliga svepet skrivit färre än
        `max_dagliga` gånger (`kontaktspar.dagliga`). Ingen periodisk
        omkontroll: INV-DATA-005, en återkommande teknisk skrivning på gamla
        rader håller dem vid liv i gallringen. Aldrig kontrollerade först.
        Varje rad bär `typ` ('prospekt' eller 'listrad') och `id`."""
        ...

    async def byt_prospekt_ursprung(
        self, tenant_id: str, prospect_id: str, *, fran: str, till: str
    ) -> dict[str, Any] | None:
        """Villkorat byte av `origin`: bara om raden fortfarande har `fran`,
        i en enda sats (Postgres: update ... where origin = fran returning).
        Raden efter bytet, eller None när den inte finns eller redan bytts.
        Två samtidiga klick på Gör till lead får därför ett byte, inte två
        (granskningen av P8, 2026-12-05)."""
        ...

    async def efterkontroll_antal_sedan(self, tenant_id: str, sedan: datetime) -> int:
        """Rader det dagliga svepet (`kontaktspar.nar = 'dagligt'`)
        kontrollerat sedan `sedan`: dagstaket överlever en omstart."""
        ...

    async def spara_listutkast(
        self, tenant_id: str, item_id: str, utkast: dict[str, Any] | None
    ) -> None:
        """Sätter (eller nollar) listradens utkast (migration 106,
        app/leads/listutkast.py)."""
        ...

    async def uteslutningssalt(self, tenant_id: str, *, skapa: bool = False) -> str | None:
        """Kundens salt för den skyddade uteslutningslistan (migration 200):
        64 hextecken. Med `skapa` skapas det vid första läsningen; det byts
        aldrig, eftersom varje sparad summa är räknad med det."""
        ...

    async def skapa_skyddad_lista(self, tenant_id: str, *, titel: str) -> dict[str, Any]:
        """En skyddad uteslutningslista: `kalla='crm'`, `skyddad=true`,
        status klar. Dess rader är summor (`lagg_uteslutningssummor`), aldrig
        rader i lead_list_items."""
        ...

    async def lagg_uteslutningssummor(self, tenant_id: str, list_id: str, rader: list[list[str]]) -> int:
        """Lägger en rad per bolag (dess summor) och returnerar hur många som
        lades. Ett bolag vars summor redan står på en rad i SAMMA lista hoppas
        över; mellan listor dedupliceras inget."""
        ...

    async def lista_uteslutningssummor(self, tenant_id: str) -> list[str]:
        """Varje summa i kundens skyddade listor, platt. Tom lista också när
        tabellen saknas (koden får ligga före migrationen)."""
        ...

    async def rakna_uteslutningssummor(self, tenant_id: str) -> dict[str, int]:
        """Antal bolag per skyddad lista: `{list_id: antal}`."""
        ...

    async def finns_uteslutningssumma(self, tenant_id: str, summor: list[str]) -> bool:
        """Står någon av summorna i kundens skyddade listor?"""
        ...

    async def lista_kundlistans_bolag(self, tenant_id: str) -> list[dict[str, Any]]:
        """Raderna i kundens uppladdade kundlistor (`lead_lists.kalla='crm'`),
        i formen `lista_upptagna_bolag` lämnar: `company_name`, `orgnr`,
        `website`, `contact_email`, `kalla='crm'` och `list_id`. Sändspärren
        läser dem vid varje utskick (app/leads/upptagna.py:
        kund_enligt_listan), så läsningen bär bara kundlistan, inte varje
        prospekt och listrad."""
        ...

    async def lista_upptagna_bolag(self, tenant_id: str) -> list[dict[str, Any]]:
        """`company_name` och `orgnr` för varje bolag kunden redan har: alla
        prospekt och alla rader i alla leadslistor (CRM-kunder inräknade).
        Iris och listbygget utesluter dem (app/leads/upptagna.py).

        Varje rad bär också `kalla` — 'crm' för en rad i en CRM-kundlista,
        annars 'lead' — och `list_id` (None för ett prospekt), så att
        importen kan skilja en befintlig kund från ett bolag som redan är
        lead och bortse från listan den själv fyller på."""
        ...

    async def rensa_lead_list_items(self, tenant_id: str, list_id: str) -> int:
        """Tar bort EN listas rader. Returnerar antal borttagna.

        För listor som inte blev klara: en misslyckad lista ska inte visa en
        halv tabell (uppmätt 2026-09-13: tre skräprader under en lista som
        stod i 'byggs' i dagar)."""
        ...

    async def delete_lead_list(self, tenant_id: str, list_id: str) -> bool:
        """Raderar EN lista; raderna följer med (on delete cascade, 060).
        Bara kundens eller adminens uttryckliga Ta bort lista, och flytten av
        en lista till en annan kund, går hit. False om listan inte fanns."""
        ...

    async def stada_hangande_leadsjobb(
        self, tenant_id: str, *, aldre_an_minuter: int, utom: list[str] | None = None
    ) -> list[str]:
        """Markerar liggarrader i queued/processing med updated_at äldre än
        `aldre_an_minuter` som failed (pausade körningar undantagna). `utom` är job_id som körs i den här
        processen och aldrig ska städas. Returnerar de städade job_id:na.
        Se app/jobs/stadare.py."""
        ...

    async def stada_hangande_leadslistor(
        self,
        tenant_id: str,
        *,
        aldre_an_minuter: int,
        felorsak: str,
        utom: list[str] | None = None,
    ) -> list[str]:
        """Markerar listor i bestalld/byggs äldre än `aldre_an_minuter` som
        'fel' med `felorsak`, och tar bort deras rader i samma svep.
        Returnerar de städade list_id:na. Se app/jobs/stadare.py."""
        ...

    async def support_oversikt_underlag(
        self, tenant_id: str, *, sedan: str, is_test: bool | None
    ) -> dict[str, Any]:
        """Råraderna bakom Kundtjänst › Översikt (app/support_oversikt.py).

        Returnerar `{"mejl": [...], "korningar": {...}, "kb_artiklar": int}`.
        Varje mejl: `id, received_at, status, category, escalate,
        kb_traffar (int | None), forsta_svar (iso | None)`, för supportmejl
        mottagna från och med `sedan`. Larm, leads och dolda räknas inte.
        `forsta_svar` är första `auto_sent`/`approved_and_sent` i
        beslutsloggen. `korningar` summerar periodens supportkörningar
        (utan is_test): `antal, tokens_in, tokens_out, cache, modell`.

        Aggregeringen sker i Python och inte här, så att Postgres och minnet
        inte kan räkna olika.
        """
        ...

    async def weekly_analytics(self, tenant_id: str, *, weeks: int = 8) -> dict[str, Any]:
        """Veckovis utfall för kundens analysvy — EN tenant, aldrig aggregerat.

        Returnerar `{"weeks": [...], "coverage": {...}}` där varje vecka bär
        ISO-veckan och de tal som faktiskt går att räkna ur databasen.

        ## Varför `coverage` finns, och varför den inte får tas bort

        Kundens analysvy visade fram till nu `analyticsSeries` ur
        `lib/mock-data.ts` — v16–v21, 188 skick, 21 svar — för VARJE inloggad
        kund. Talen var påhittade och såg kompletta ut, vilket är den värsta
        kombinationen: ingen ifrågasätter en tabell som är fylld.

        `coverage` säger per mätvärde om det finns en källa alls. `meetings` är
        `false` här och kommer att vara det tills någon skriver bokade möten
        till databasen — autonominivån `meeting` i leads/autonomy.py har ingen
        produktionsanropare, så det finns ingenting att räkna. En nolla hade
        betytt "noll möten den här veckan"; `false` betyder "vi mäter det inte
        ännu". Frontenden visar det ena som en siffra och det andra som ett
        streck, och skillnaden är hela poängen med vyn.

        Metoden står i PROTOKOLLET och inte bara i Postgres-implementationen,
        av samma skäl som `record_agent_run` gör det ovan.
        """
        ...

    # -- Skill-spegeln (INV-SKILL-007) --------------------------------------
    #
    # Ingen tenant_id: delad baselinekatalog, samma avsiktliga undantag som
    # get_segment_ab_aggregate. PostgresStorage använder därför inte _scoped()
    # här — det är inte en glömd RLS-scoping, det finns ingen kolumn att
    # scopa på (se migration 016).

    async def list_skill_files(
        self, *, manifest_hash: str
    ) -> list[dict[str, Any]]:
        """Alla speglade filer för EN manifest_hash. Uppslagning sker alltid
        på den lokalt utcheckade hashen, vilket gör versionsskev strukturellt
        omöjlig."""
        ...

    async def publish_skill_files(
        self, *, manifest_hash: str, rows: list[dict[str, Any]], published_by: str = ""
    ) -> int:
        """Idempotent publicering. Returnerar antal nya rader."""
        ...

    # -- Leads: skriva ett utkast + köa (aldrig skicka, INV-SEC-004) --------

    async def queue_outreach_message(
        self,
        tenant_id: str,
        *,
        thread_id: str,
        body: str,
        subject: str,
        humanizer_variant: str,
        scheduled_at: Any,
        status: str = "queued",
        gate_checks: dict[str, Any] | None = None,
        kampanj_id: str | None = None,
    ) -> dict[str, Any]:
        """Skapar meddelandet (sent_at=NULL) OCH send_queue-raden i samma
        operation — det finns ingen kodväg som skapar det ena utan det andra.

        `kampanj_id` (migration 114) märker ett kampanjutskick till en
        befintlig lista: sändspärren släpper det till kundens egna kunder, och
        utfallet räknas per kampanj (`kampanjens_poster`).

        `status` avgörs av kundens autonominivå (app/leads/autonomy.py):
        'queued' släpps till schemaläggaren, 'awaiting_review' väntar på att
        en människa godkänner. Default är 'queued' för att inte ändra
        beteendet för anropare som inte känner till nivån.

        `gate_checks` blir köpostens första grindanteckning. Köningen lägger
        `held` där när text- eller stilkontrollen tvingat granskning, så att
        granskaren ser varför (utkaststatus.harled läser den)."""
        ...

    async def kampanjens_poster(self, tenant_id: str, kampanj_id: str) -> list[dict[str, Any]]:
        """Kampanjens utskick, ett per mottagare: queue_item_id, status (köpostens),
        prospect_id, company_name, email, sent_at och svar (ett inkommande
        meddelande i tråden efter utskicket)."""
        ...

    async def tilldela_erbjudande(self, tenant_id: str, thread_id: str, *, nyckel: str) -> str:
        """Kopplar tråden till kundens erbjudande `nyckel` (app/leads/erbjudanden.py):
        get-or-create en `offers`-rad per kund och nyckel (name = nyckeln) och
        sätt `outreach_threads.offer_id`. Returnerar offer-id:t."""
        ...

    async def erbjudande_utfall(self, tenant_id: str) -> list[dict[str, Any]]:
        """Utfallet per erbjudande, räknat på trådar med `offer_id`: en rad per
        nyckel med `utkast` (trådar med ett utgående meddelande), `skickade`
        (med ett skickat), och bland de skickade `svar`, `positiva` och `moten`.

        Härledningen, eftersom svarsklassen inte sparas i en egen kolumn:
        app/leads/svar.py är den enda kodvägen som sätter prospektets status
        med källan 'kod' till replied/meeting/lost/suppressed (statusloggen,
        migration 086), och 'meeting' med 'kod' är just klassen positivt. Ett
        möte är ett samtalsutfall 'mote' (lead_samtal), en manuell flytt till
        'meeting' eller status 'won'. Bara loggrader från trådens start räknas.

        Sedan 2026-11-15 (migration 116) även svarsklasserna och demolänken:
        `ja` (positivt), `nej` (negativt, avregistrering), `kanske`
        (aterkom), `fragor` (fraga, invandning), `klick` (ett klick som inte
        ser ut som en skanner, eller ett besök) och `besok` (mottagarens
        interaktion på demosidan). Klassen är `outreach_threads.svarsklass`,
        och för svar från före kolumnen den klass statusloggen bär."""
        ...

    async def struktur_utfall(self, tenant_id: str) -> list[dict[str, Any]]:
        """Samma räkning som `erbjudande_utfall`, grupperad på trådens
        utkaststruktur (`outreach_threads.struktur`, "a"/"b"). Trådar utan
        struktur (från före strukturvalet) räknas inte."""
        ...

    async def markera_uppfoljningsstopp(
        self, tenant_id: str, thread_id: str, sekvens: int, *, nar: Any = None
    ) -> int:
        """En uppföljning i steget `sekvens` blev inte köad (migration 160).
        `nar` är svepets klocka (standard: nu).
        Räknar stoppen per steg och returnerar antalet; ett nytt steg börjar
        om på 1."""
        ...

    async def nollstall_uppfoljningsstopp(self, tenant_id: str, thread_id: str) -> None:
        """Uppföljningen köades: trådens stopp glöms."""
        ...

    async def satt_svarsklass(self, tenant_id: str, thread_id: str, klass: str) -> None:
        """Sparar prospektsvarets klass på tråden (app/leads/svar.py). Senaste
        meningsfulla svaret vinner; anroparen skickar aldrig 'autosvar'."""
        ...

    async def satt_trad_struktur(self, tenant_id: str, thread_id: str, struktur: str) -> None:
        """Trådens utkaststruktur, satt av första mejlet. Skriver bara över ett
        tomt värde: ett omskrivet första mejl ska inte byta arm."""
        ...

    async def satt_trad_upplagg(
        self,
        tenant_id: str,
        thread_id: str,
        *,
        upplagg_id: str,
        test_id: str | None = None,
        test_arm: str | None = None,
    ) -> None:
        """Trådens upplägg (migration 195), och armen i testet när upplägget
        lottades av ett. Satt av första mejlet och skriver bara över ett tomt
        värde, som `satt_trad_struktur`: ett omskrivet första mejl byter inte arm."""
        ...

    async def byt_trad_upplagg(
        self, tenant_id: str, thread_id: str, *, upplagg_id: str, struktur: str
    ) -> None:
        """Tråden lämnar testet (granskningen av P6, M2): ett uttryckligt val vid
        Skriv om skriver mejlet i ett annat upplägg. Tråden får det uppläggets id
        och struktur, och test_id och test_arm töms så att armen inte räknar den.
        Skriver över, till skillnad från `satt_trad_upplagg`."""
        ...

    async def satt_prospekt_produkt(
        self, tenant_id: str, prospect_id: str, produkt_id: str | None, *, bara_tom: bool = False
    ) -> None:
        """Vilken produkt leadet hör till (`prospects.produkt_id`). Med
        `bara_tom` behåller ett lead som redan har en produkt sin."""
        ...

    async def satt_ansvarig(
        self, tenant_id: str, prospect_id: str, anvandare: str | None
    ) -> dict[str, Any] | None:
        """Byter leadets ansvariga (`prospects.ansvarig_anvandare`, migration
        196, planen P11). None tar bort den. Returnerar prospektet, eller None
        när det inte finns hos kunden."""
        ...

    async def testarm_utfall(self, tenant_id: str, test_id: str) -> list[dict[str, Any]]:
        """Samma räkning som `erbjudande_utfall`, grupperad på trådens arm
        (`outreach_threads.test_arm`) och bara för trådar i testet `test_id`."""
        ...

    # -- Produkter, upplägg och test (migration 195) -------------------------
    #
    # Raderna är kundens inställningar. Lagringen håller isoleringen och
    # tabellens egna regler (ett namn per kund, ett låst upplägg per bas, ett
    # standardupplägg och ett oavslutat test per produkt); vad ett fält får
    # innehålla avgörs i app/leads/produkter.py, upplagg.py och upplaggstest.py.
    # Fel som anroparen ska kunna svara på är ValueError med en kod:
    # namn_upptaget, produkt_saknas, last_fel, last_finns, test_finns.

    async def lista_produkter(
        self, tenant_id: str, *, med_arkiverade: bool = False
    ) -> list[dict[str, Any]]:
        """Kundens produkter i kundens ordning (`ordning`, sedan skapelsetid)."""
        ...

    async def hamta_produkt(self, tenant_id: str, produkt_id: str) -> dict[str, Any] | None:
        ...

    async def skapa_produkt(
        self,
        tenant_id: str,
        *,
        namn: str,
        nytta: str = "",
        instruktion: str = "",
        lankar: list[dict[str, Any]] | None = None,
        malgrupp: dict[str, Any] | None = None,
        ordning: int | None = None,
    ) -> dict[str, Any]:
        """Ny produkt. Utan `ordning` hamnar den sist. Ett namn som en av
        kundens oarkiverade produkter redan bär (versaler räknas inte) ger
        ValueError("namn_upptaget")."""
        ...

    async def uppdatera_produkt(
        self, tenant_id: str, produkt_id: str, **falt: Any
    ) -> dict[str, Any] | None:
        """Ändrar fälten i `PRODUKTFALT`. None när produkten inte är kundens."""
        ...

    async def ordna_produkter(self, tenant_id: str, ids: list[str]) -> None:
        """Sätter ordningen efter listan. Id:n som inte är kundens hoppas över."""
        ...

    async def lista_upplagg(
        self, tenant_id: str, produkt_id: str, *, med_arkiverade: bool = False
    ) -> list[dict[str, Any]]:
        """Produktens upplägg i skapelseordning (de låsta A och B först)."""
        ...

    async def hamta_upplagg(self, tenant_id: str, upplagg_id: str) -> dict[str, Any] | None:
        ...

    async def skapa_upplagg(
        self,
        tenant_id: str,
        *,
        produkt_id: str,
        namn: str,
        bas: str = "eget",
        falt: dict[str, Any] | None = None,
        last: bool = False,
        standard: bool = False,
    ) -> dict[str, Any]:
        """Nytt upplägg. Låst är precis baserna "a" och "b" (annars
        ValueError("last_fel")), ett per bas och produkt ("last_finns"), och
        produkten ska vara kundens ("produkt_saknas"). Med `standard` lämnar
        produktens tidigare standardupplägg platsen."""
        ...

    async def uppdatera_upplagg(
        self, tenant_id: str, upplagg_id: str, **falt: Any
    ) -> dict[str, Any] | None:
        """Ändrar fälten i `UPPLAGGSFALT`. None när upplägget inte är kundens."""
        ...

    async def borja_upplaggsexempel(
        self, tenant_id: str, upplagg_id: str, exempel: dict[str, Any], *, pagar_sedan: datetime
    ) -> bool:
        """Sätter ett pågående prov (Visa exempel) i en villkorad skrivning:
        bara när upplägget inte är arkiverat och inget prov pågår, eller det
        pågående startade före `pagar_sedan` (avbrutet). False när ett annat
        prov hann före (granskningen av P6: två snabba klick gav två körningar)."""
        ...

    async def satt_standardupplagg(
        self, tenant_id: str, produkt_id: str, upplagg_id: str
    ) -> dict[str, Any] | None:
        """Gör upplägget till produktens standard. None när det inte är
        produktens eget eller är arkiverat."""
        ...

    async def lista_tester(self, tenant_id: str, produkt_id: str) -> list[dict[str, Any]]:
        """Produktens test, nyast först."""
        ...

    async def hamta_test(self, tenant_id: str, test_id: str) -> dict[str, Any] | None:
        ...

    async def aktivt_test(self, tenant_id: str, produkt_id: str) -> dict[str, Any] | None:
        """Testet som lottar nya trådar (status aktivt), om produkten har ett."""
        ...

    async def oavslutat_test(self, tenant_id: str, produkt_id: str) -> dict[str, Any] | None:
        """Produktens aktiva eller pausade test: det som spärrar ett nytt."""
        ...

    async def skapa_test(
        self, tenant_id: str, *, produkt_id: str, armar: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """Nytt aktivt test. ValueError("test_finns") när produkten har ett
        oavslutat, "produkt_saknas" när produkten inte är kundens."""
        ...

    async def satt_teststatus(
        self, tenant_id: str, test_id: str, status: str
    ) -> dict[str, Any] | None:
        """Pausar, återupptar eller avslutar testet (`TESTSTATUS`). Ett avslutat
        test väcks inte: None då, och när testet inte är kundens."""
        ...

    async def demolanktoken(
        self, tenant_id: str, *, thread_id: str, mal_url: str, slag: str = "demo"
    ) -> str:
        """Den spårade länkens ogenomskinliga token för tråden och slaget
        ('demo': app/leads/demolank.py, 'webbplats': app/leads/webblank.py).
        Idempotent per tråd och slag, så att uppföljningar och omskrivna utkast
        bär samma länk. En befintlig token behåller sitt mål (`mal_url`), också
        när kunden bytt adress: länken i ett skickat mejl ska fortsätta räknas."""
        ...

    async def webblank_provtoken(self, tenant_id: str, *, mal_url: str) -> str:
        """Kundens provtoken för skriptet på sajten (slag 'prov', ingen tråd).
        En per kund; `mal_url` uppdateras."""
        ...

    async def webblank_skript_hort(self, tenant_id: str) -> Any:
        """När skriptet på kundens sajt senast rapporterade något (en händelse
        på en webbplats- eller provtoken), eller None."""
        ...

    async def registrera_demolank(
        self, token: str, *, typ: str, user_agent: str | None = None, origin: str | None = None
    ) -> str | None:
        """Loggar ett klick ('klick') eller besök ('besok'), som Next-routen
        app/prova/[token] gör via SQL-funktionerna (migration 116 och 173).
        Med `origin` är det skriptet på kundens sajt (webblank_handelse).
        Returnerar mål-URL:en (demoklick) eller "ok", None när händelsen
        inte togs emot."""
        ...

    async def demobesok(
        self, tenant_id: str, *, limit: int = 200, slag: str = "demo"
    ) -> list[dict[str, Any]]:
        """Trådar vars länk av slaget klickats eller besökts, senast aktiva
        först: prospect_id, foretag, kontakt, epost (mottagarens adress),
        erbjudande (nyckel), struktur, klick, forsta_klick, senaste_klick,
        besok, forsta_besok, senaste_besok (besök märkta skanner räknas inte),
        skanner_klick (händelser märkta som skanner)."""
        ...

    async def demolank_totalt(self, tenant_id: str, *, slag: str = "demo") -> dict[str, int]:
        """{lankar, klickade, besokta}: trådar med länk av slaget, med klick,
        med besök. Skannerhändelser räknas inte."""
        ...

    async def demolank_konton(self, tenant_id: str) -> set[str]:
        """Demolänkens mottagare som skapat ett konto: adresserna (gemener)
        bland kundens demolänkar som har ett konto skapat EFTER att länken
        skapades. Ingen ny spårning: mottagarens adress jämförs med de
        registrerade kontonas. Den som registrerar sig med en annan adress
        räknas inte."""
        ...

    async def lankhandelser(
        self, tenant_id: str, *, thread_id: str, slag: str
    ) -> list[dict[str, Any]]:
        """Trådens händelser på länken av slaget, äldst först: id, typ, skanner, created_at."""
        ...

    # -- Leads: proveniensregister (Fas B, INV-DATA-001, research-verktygets allowlist) --

    async def create_prospect(
        self,
        tenant_id: str,
        *,
        company_name: str,
        contact_name: str | None = None,
        contact_email: str | None = None,
        origin: str = "manual",
        profil: dict[str, Any] | None = None,
        ansvarig_anvandare: str | None = None,
    ) -> dict[str, Any]:
        """Ingången till hela leads-pipelinen. Utan den här fanns inget sätt
        att skapa ett prospekt alls — research/outreach kunde aldrig köras.

        `ansvarig_anvandare` (migration 196): användaren leadet hör till. Utan
        värde blir det begärans skapare (`omfang.skapare()`), alltså den som
        lade till bolaget eller startade körningen; autopiloten ger ingen."""
        ...

    async def get_prospect(self, tenant_id: str, prospect_id: str) -> dict[str, Any] | None: ...

    async def get_prospects(self, tenant_id: str, prospect_ids: list[str]) -> list[dict[str, Any]]:
        """Exakt de här prospekten, oavsett ålder (list_prospects tar bara de nyaste)."""
        ...

    async def list_prospects(
        self,
        tenant_id: str,
        *,
        limit: int = 500,
        offset: int = 0,
        kolumner: Sequence[str] | None = None,
    ) -> list[dict[str, Any]]:
        """En sida prospekt, nyast först. `kolumner` = bara de kolumnerna (id
        följer alltid med): listorna ska inte läsa researchen de inte visar
        (app/leads/listvy.py). Utan den: hela raden."""
        ...

    async def arkivera_prospekt(
        self, tenant_id: str, prospect_ids: list[str], *, arkivera: bool
    ) -> list[str]:
        """Sätter (arkivera=True) eller nollar `arkiverad_at` (migration 107).
        Ett arkiverat lead är dolt i Iris-listan men behåller historiken och
        står kvar i uteslutningsmängden. Returnerar id:na som fanns."""
        ...

    async def radera_prospekt(self, tenant_id: str, prospect_ids: list[str]) -> dict[str, list[str]]:
        """Raderar de leads som ALDRIG kontaktats (inget utgående meddelande
        med sent_at), i en transaktion. {"raderade": [...], "kontaktade": [...]}:
        ett kontaktat lead raderas aldrig — utskicksloggen bär 90-dagars-
        spärren och avregistreringarna, så det arkiveras i stället. Trådar,
        utkast, köposter och Suite-raderna följer med (on delete cascade)."""
        ...

    async def update_prospect(
        self,
        tenant_id: str,
        prospect_id: str,
        *,
        status: str | None = None,
        icp_fit: float | None = None,
        qualified: bool | None = None,
        disqualifiers: list[str] | None = None,
        origin: str | None = None,
        orgnr: str | None = None,
        website: str | None = None,
        contact_email: str | None = None,
        contact_name: str | None = None,
        contact_role: str | None = None,
        contact_level: str | None = None,
        contact_form_url: str | None = None,
        kontakt_kalla: str | None = None,
        kontakt_hamtad_at: Any = None,
        kontakt_profil_url: str | None = None,
        status_kalla: str = "kod",
    ) -> dict[str, Any] | None:
        """Fas B:s bedömning (icp_fit, qualified, disqualifiers) landar här,
        migration 024. Innan den fanns räknades icp_fit ut av modellen och
        kastades bort — den gick inte att sortera, mäta eller motivera i
        efterhand.

        `origin` (Fas 3, §4) är den enda vägen `POST .../befordra` skriver:
        'test'/'example' → 'manual', efter att valideringen i
        `leads/befordran.py` godkänt bolaget.

        `contact_name`/`contact_role`/`contact_level`/`contact_form_url`
        (migration 058) är UPPGRADERINGSVägen för kontaktfältets
        fallback-trappa: Fas B:s per-prospekt research läser det redan
        skrapade källmaterialet och kan hitta en namngiven person där den
        breda `hitta_bolag()`-sökningen bara verifierade en rollbaserad
        adress. Se `app/agent/leads_agent.py::_uppgradera_kontakt`.

        `kontakt_kalla`/`kontakt_hamtad_at`/`kontakt_profil_url` (migration 203,
        P12): varifrån kontakten kom när det inte är bolagets sajt eller
        registret. Bara `sources/kaspr.berika` skriver dem; foten och
        leadpanelen läser källan.

        `status_kalla` (migration 086): när `status` ändrar prospektets status
        skrivs en rad i `prospect_status_logg` med `kalla` — här och bara här,
        så att svarshanteringen, sändningen och PATCH loggas likadant."""
        ...

    # -- Leads Suite (migration 086) -----------------------------------------

    async def add_lead_note(self, tenant_id: str, *, prospect_id: str, text: str) -> dict[str, Any]: ...

    async def list_lead_notes(self, tenant_id: str, prospect_id: str) -> list[dict[str, Any]]:
        """Äldst först."""
        ...

    async def add_lead_task(
        self, tenant_id: str, *, prospect_id: str, titel: str, forfaller: str | None
    ) -> dict[str, Any]: ...

    async def update_lead_task(
        self, tenant_id: str, task_id: str, *, klar: bool | None = None
    ) -> dict[str, Any] | None:
        """`klar_at` sätts när `klar` blir True och nollas när den blir False."""
        ...

    async def list_lead_tasks(
        self, tenant_id: str, *, prospect_id: str | None = None, bara_oppna: bool = False
    ) -> list[dict[str, Any]]:
        """Förfallodag stigande, uppgifter utan förfallodag sist."""
        ...

    async def list_status_logg(
        self, tenant_id: str, *, prospect_id: str | None = None
    ) -> list[dict[str, Any]]:
        """Nyast först."""
        ...

    # -- Samtal (migration 107, app/leads/samtal.py) ---------------------------

    async def add_lead_samtal(
        self,
        tenant_id: str,
        *,
        prospect_id: str,
        utfall: str,
        aterkom_datum: str | None,
        anteckning: str | None,
    ) -> dict[str, Any]: ...

    async def list_lead_samtal(
        self, tenant_id: str, *, prospect_id: str | None = None
    ) -> list[dict[str, Any]]:
        """Äldst först. Utan `prospect_id`: hela tenantens samtal."""
        ...

    async def list_lead_views(self, tenant_id: str) -> list[dict[str, Any]]: ...

    async def create_lead_view(
        self, tenant_id: str, *, namn: str, filter: dict[str, Any]
    ) -> dict[str, Any]: ...

    async def delete_lead_view(self, tenant_id: str, view_id: str) -> bool: ...

    async def spara_bedomning(
        self, tenant_id: str, prospect_id: str, *, bedomning: dict[str, Any]
    ) -> dict[str, Any] | None:
        """Iris-bedömningen (migration 079 + 024 + 031) i ETT anrop:
        niva, score_total, score_breakdown, motivering, profil_version, jev,
        icp_fit, qualified, disqualifiers, status — plus ort/postnr/anstallda
        när researchen hittade dem. Nycklar som saknas i `bedomning` rörs inte.
        Se app/leads/bedomning.py."""
        ...

    async def create_prospect_source(
        self,
        tenant_id: str,
        *,
        prospect_id: str,
        source_url: str,
        source_type: str,
        lawful_basis: str,
    ) -> dict[str, Any]: ...

    async def list_prospect_source_urls(self, tenant_id: str, prospect_id: str) -> set[str]:
        """URL:er redan registrerade som källor för prospektet — det
        app/agent/research_tools.py:s skrapningsverktyg kontrollerar
        url-argumentet mot innan det gör ett riktigt nätverksanrop."""
        ...

    async def log_metric(
        self, tenant_id: str, *, ticket_id: str | None, metric_name: str, value: float | None
    ) -> None: ...

    # -- Email-pipeline ------------------------------------------------------

    async def save_email(
        self,
        tenant_id: str,
        *,
        provider: str,
        provider_message_id: str,
        from_email: str,
        from_name: str | None,
        subject: str,
        body_text: str,
        received_at: str | None = None,
        is_test: bool = False,
        automatutskick: bool = False,
        mailbox_id: str | None = None,
        last_i_brevladan: bool = False,
        besvarat_i_brevladan: bool = False,
        autentisering: str | None = None,
        fran_styrkt: bool | None = None,
    ) -> dict[str, Any] | None:
        """Sparar ett inkommande mail. Returnerar None vid dublett (dedupe).
        `last_i_brevladan` (migration 150): mejlet var läst på servern när det
        hämtades, så en människa har öppnat det; det kvalificeras som vanligt
        men skickas aldrig av sig självt. `besvarat_i_brevladan`: det var
        dessutom besvarat från brevlådan, och då skrivs inget AI-utkast.
        `autentisering` och `fran_styrkt` (migration 221, email_pipeline/akthet.py):
        den översta raden Authentication-Results och om den styrker From-domänen
        enligt brons regel (DMARC, eller DKIM signerat av just From-domänen;
        akthet.styrkt_for_bron). Skickas bara med brytaren MEJLINGANG_PA; utan dem sparas
        raden som förut, och frågan rör inte kolumnerna."""
        ...

    async def delete_emails_by_provider(self, tenant_id: str, provider: str) -> int:
        """Tar bort tenantens mail från EN provider. Returnerar antalet.

        Finns för "Hämta testmail", som ska BYTA UT demoinkorgen och inte fylla
        på den. Avgränsningen till provider är spärren: ett anrop kan aldrig
        träffa riktiga mail från IMAP eller API-ingesten, hur det än anropas.
        """
        ...

    async def delete_mock_emails(self, tenant_id: str, *, category: str | None = None) -> int:
        """Tar bort testmail, valfritt bara ur ETT fack.

        Provider är hårdkodad till "mock" och inte en parameter: det är samma
        spärr som i `delete_emails_by_provider`, fast omöjlig att kringgå av en
        anropare som skickar fel sträng. Ett anrop kan aldrig träffa riktiga
        mail från IMAP eller API-ingesten.

        `category` läses ur den SENASTE klassificeringen. Ett mail som ännu
        inte hunnit klassificeras hör inte till något fack och rensas därför
        bara av det ofiltrerade anropet — annars hade "Uppdatera" i ett fack
        kunnat radera ärenden som just höll på att processas i ett annat.
        """
        ...

    async def list_emails(
        self,
        tenant_id: str,
        *,
        status: str | None = None,
        category: str | None = None,
        search: str | None = None,
        limit: int = 50,
        is_test: bool | None = False,
        inkludera_larm: bool = False,
        klass: str | None = None,
    ) -> list[dict[str, Any]]:
        """Utan statusfilter utesluts 'att_hantera' (migration 078) — utom
        när `inkludera_larm` är satt, vilket get_email-uppslag behöver.
        `klass` (migration 084, 177): support | lead | ej_relaterat | kontomejl; None = alla.
        Utan klassfilter och utan statusfilter visas inte heller 'lead' och
        'ej_relaterat' — de bor i leads-inkorgen respektive Dolda."""
        ...

    async def get_email(self, tenant_id: str, email_id: str) -> dict[str, Any] | None: ...

    async def update_email(
        self,
        tenant_id: str,
        email_id: str,
        *,
        status: str | None = None,
        ticket_id: str | None = None,
        is_test: bool | None = None,
        hanterad: bool | None = None,
        klass: str | None = None,
        klass_kalla: str | None = None,
    ) -> dict[str, Any] | None:
        """`hanterad` styr `hanterad_at` (migration 071): True stämplar (om
        inte redan stämplad), False nollar, None rör inte. Oberoende av
        `status` — se migrationens motivering. `klass`/`klass_kalla`
        (migration 084) skrivs bara när de ges."""
        ...

    async def add_attachment(
        self,
        tenant_id: str,
        *,
        email_id: str,
        filename: str,
        content_type: str,
        data_url: str | None,
        is_image: bool,
        size_bytes: int = 0,
    ) -> dict[str, Any]: ...

    async def save_classification(
        self,
        tenant_id: str,
        *,
        email_id: str,
        category: str,
        priority: str,
        sentiment: float | None,
        confidence: float,
        escalate: bool,
        escalation_reason: str | None,
        reasoning: str,
        kb_sources: list[dict[str, Any]],
        model: str,
        offertforfragan: bool = False,
        utbildningsintresse: bool = False,
    ) -> dict[str, Any]: ...

    async def create_draft(
        self,
        tenant_id: str,
        *,
        email_id: str,
        ticket_id: str | None,
        content: str,
        status: str,
        auto: bool,
        confidence: float,
    ) -> dict[str, Any]: ...

    async def get_draft(self, tenant_id: str, draft_id: str) -> dict[str, Any] | None: ...

    async def update_draft(
        self,
        tenant_id: str,
        draft_id: str,
        *,
        status: str | None = None,
        content: str | None = None,
    ) -> dict[str, Any] | None: ...

    async def add_review(
        self,
        tenant_id: str,
        *,
        draft_id: str,
        action: str,
        edited_content: str | None = None,
        note: str | None = None,
    ) -> dict[str, Any]: ...

    async def get_category_rules(self, tenant_id: str) -> dict[str, str]: ...

    async def set_category_rule(self, tenant_id: str, category: str, mode: str) -> None: ...

    async def log_decision(
        self, tenant_id: str, *, email_id: str | None, event: str, detail: dict[str, Any]
    ) -> None: ...

    async def list_decisions(
        self, tenant_id: str, email_id: str
    ) -> list[dict[str, Any]]: ...

    async def senaste_beslut(self, tenant_id: str, event: str) -> datetime | None:
        """När händelsen senast loggades för kunden, eller None."""
        ...

    async def boka_beslut(
        self, tenant_id: str, *, event: str, sedan: datetime, detail: dict[str, Any]
    ) -> bool:
        """Loggar händelsen bara om ingen likadan loggats sedan `sedan`, i ett
        steg som håller mot två repliker samtidigt. True = den loggades nu."""
        ...

    async def antal_oppna_kontomejl(self, tenant_id: str) -> int:
        """Kontomejl (händelsen kontomejl) som fortfarande ligger i Att hantera."""
        ...

    # -- API-nycklar (validering sker INNAN tenant är känd) -----------------

    async def validate_api_key(self, raw_key: str) -> dict[str, Any] | None: ...

    async def create_api_key(
        self, tenant_id: str, *, tenant_name: str, raw_key: str
    ) -> dict[str, Any]: ...

    # -- Rate limiting (plattformsnivå, inte tenant-skopad) ------------------
    #
    # Ligger UTANFÖR tenant-skopet med flit: ett av tre scope är en IP-adress
    # från den anonyma demon, som per definition inte har någon tenant.

    async def count_rate_events(
        self, *, scope_kind: str, scope_id: str, kind: str, since: Any
    ) -> int: ...

    async def record_rate_events(
        self, *, scope_kind: str, scope_id: str, kind: str, count: int
    ) -> None: ...

    async def reservera_rate_events(
        self, *, scope_kind: str, scope_id: str, kind: str, count: int, cap: int, since: Any, hela: bool = False
    ) -> int:
        """Räknar och bokför i EN sats: så många av `count` händelser som ryms
        under `cap` sedan `since` bokförs, och antalet lämnas. Med `hela`
        bokförs alla eller ingen. Två samtidiga anrop kan aldrig båda få plats
        på samma lediga utrymme (P7, rättning 2.2: ett tak för något som
        kostar räknas innan anropet går ut, inte efter)."""
        ...

    async def aterlamna_rate_events(
        self, *, scope_kind: str, scope_id: str, kind: str, count: int
    ) -> None:
        """Tar bort de `count` senast bokförda händelserna: det som
        reserverades men inte användes."""
        ...

    # -- Agentkonfiguration (autonomi + ICP, migration 023) ------------------

    async def alla_agent_settings(self, tenant_ids: list[str], *, agent_type: str) -> dict[str, dict[str, Any]]:
        """De givna kundernas inställningar för agenten, tenant_id → settings,
        över en anslutning. Bara för plattformsadmin (Admin › Kunder läser
        autopilotens läge för alla kunder; granskningen 2026-12-06, N+1). Kunder
        utan rad saknas i svaret."""
        ...

    async def get_agent_settings(self, tenant_id: str, *, agent_type: str) -> dict[str, Any]:
        """agent_configs.settings, eller {} om raden saknas. En saknad rad är
        inte ett fel — den betyder att kunden aldrig rört inställningarna, och
        då gäller defaultarna i autonomy.py."""
        ...

    async def set_agent_settings(
        self, tenant_id: str, *, agent_type: str, settings: dict[str, Any]
    ) -> dict[str, Any]:
        """Skriver inställningarna. Nycklarna i `RIKTADE_INSTALLNINGAR`
        (testläget, app/testlage.py) skrivs ALDRIG härifrån: det sparade värdet
        står kvar vad `settings` än bär, så att en kunds sparning av något den
        läste innan inte kan återinföra ett gammalt läge. De skrivs bara med
        `satt_agent_installning`."""
        ...

    async def las_agent_installning(self, tenant_id: str, *, agent_type: str, nyckel: str) -> Any:
        """EN nyckel ur inställningarna, eller None."""
        ...

    async def satt_agent_installning(self, tenant_id: str, *, agent_type: str, nyckel: str, varde: Any) -> None:
        """Skriver EN nyckel i inställningarna i ett steg (jsonb-sammanslagning i
        databasen), utan att läsa och skriva tillbaka resten. Skapar raden om
        den saknas."""
        ...

    # -- Instruktionslagret (migration 049) ---------------------------------
    #
    # VÅR text, inte kundens. Går i SYSTEMposition. Kundskriven text (SOUL,
    # affärskontext, KB) ligger kvar i USERposition — se app/leads/soul.py för
    # varför den skillnaden är mekanismen och inte en försiktighetsåtgärd.

    async def get_global_instructions(self, agent_type: str = "alla") -> dict[str, Any] | None:
        """Den aktiva globala instruktionen för `agent_type` (migration 099:
        'alla', 'support' eller 'leads'), eller None.

        None betyder "ingen har skrivit någon ännu" och är inte ett fel:
        app/agentcore/instruktioner.py faller då tillbaka på den incheckade
        agent-core/AGENTS.md, som är det beteende som gällde före 049.
        """
        ...

    async def save_global_instructions(
        self,
        *,
        ravtext: str,
        strukturerad_md: str,
        kalla: str = "ai",
        uppdaterad_av: str | None = None,
        agent_type: str = "alla",
        feedback: str = "",
    ) -> dict[str, Any]:
        """Ny version för `agent_type`. Avaktiverar den föregående i SAMMA transaktion — det
        partiella unika indexet tillåter bara en aktiv rad, så två steg utan
        transaktion hade kunnat lämna noll aktiva efter ett avbrott."""
        ...

    async def list_global_instructions(
        self, *, limit: int = 20, agent_type: str = "alla", med_text: bool = False
    ) -> list[dict[str, Any]]:
        """Historiken för `agent_type`, nyast först. `med_text` tar med
        dokumentet och feedbacken (för återställning och visning). Driftverktyg: svarar på 'vad stod det när
        den där körningen gjordes?'."""
        ...

    async def get_global_instruction(self, instruktion_id: str) -> dict[str, Any] | None:
        """En version, aktiv eller inte, med hela texten. För återställning."""
        ...

    async def get_agent_config(self, tenant_id: str, *, agent_type: str) -> dict[str, Any]:
        """Hela raden ur agent_configs, eller defaultvärden om den saknas.

        Skild från get_agent_settings, som bara ger jsonb-kolumnen. De två
        hade kunnat vara en, men settings läses av varje leads-körning medan
        det här bara läses av admin och av prompten — och en bredare läsning i
        den heta vägen är inte gratis.
        """
        ...

    async def set_agent_instructions(
        self,
        tenant_id: str,
        *,
        agent_type: str,
        instructions_md: str,
        instructions_rav: str = "",
        tone: str | None = None,
    ) -> dict[str, Any]: ...

    async def list_review_queue(self, tenant_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
        """Utkast som väntar på granskning (send_queue.status='awaiting_review'),
        nyaste utkastet först (Sebbe 2026-10-29), så att gränsen klipper de äldsta."""
        ...

    async def osanda_utkast(self, tenant_id: str) -> list[dict[str, Any]]:
        """Varje osänt utkast som väntar på granskning eller ligger i kön
        (`awaiting_review`, `queued`): `message_id`, `body`, `thread_id`,
        `language_state`, `outbound_sent_count` och leadets
        `ansvarig_anvandare`. Signaturbytet läser det (signatur.byt_i_utkast,
        Anton 2026-12-10)."""
        ...

    async def skriv_utkasttexter(self, tenant_id: str, texter: list[tuple[str, str]]) -> None:
        """Skriver om brödtexten i flera EJ skickade utkast, `(message_id, body)`,
        i ett svep. Ett skickat meddelande rörs aldrig."""
        ...

    # -- Admin: cross-tenant-läsning (Fas 6, kräver master-nyckel) ----------
    #
    # Ingen tenant_id-parameter är inte en glömd scoping — det ÄR poängen.
    # require_tenant avvisar master-nyckeln mot kunddata (deps.py), rätt
    # designat, och därför behöver admin-vyn en egen väg. Metoderna nedan
    # anropas ENBART från app/api/admin.py, som helt ligger bakom
    # require_master_key.
    #
    # Implementeras i BÅDA lagringarna. MemoryStorage får aldrig sacka efter
    # protokollet — det är precis så agent_runs.agent_type-buggen kunde gömma
    # sig i ett halvår.

    async def list_tenants_with_stats(self) -> list[dict[str, Any]]:
        """Alla tenants med nyckeltal: ärenden, körningar, tokens, senaste
        aktivitet.

        `runs` räknar KUNDVOLYM, alltså inte rader med `is_test`. `test_runs`
        redovisar våra egna provkörningar separat — de göms inte, de räknas bara
        inte som något kunden gjort. Tokens räknar båda: en provkörning kostar
        lika mycket som en riktig.
        """
        ...

    async def list_agent_runs_all(
        self,
        *,
        tenant_id: str | None = None,
        agent_type: str | None = None,
        limit: int = 50,
        # Insynens kedja per bolag (Fas 7). None = alla.
        prospect_id: str | None = None,
        # Bara listans fält (SAMMANDRAG_FALT) — utan input, output och
        # step_log, som är 99 % av radens vikt. Adminlistorna läser inget mer.
        sammandrag: bool = False,
    ) -> list[dict[str, Any]]: ...

    async def get_agent_run(self, run_id: str) -> dict[str, Any] | None: ...

    async def list_platform_events(
        self,
        *,
        level: str | None = None,
        tenant_id: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]: ...

    async def log_platform_event(
        self,
        *,
        level: str,
        source: str,
        message: str,
        tenant_id: str | None = None,
        run_id: str | None = None,
        detail: dict[str, Any] | None = None,
    ) -> None: ...

    # -- Supportåtkomsten (migration 201, app/api/sakerhet.py) --------------

    async def supportatkomst(self, tenant_id: str) -> dict[str, Any] | None:
        """Kundens rad: `{tillaten_till, satt_av, updated_at}`, eller None när
        kunden aldrig har satt något (eller tabellen saknas)."""

    async def satt_supportatkomst(
        self, tenant_id: str, *, tillaten_till: datetime | None, satt_av: str = "kund"
    ) -> dict[str, Any]:
        """Sätter till när Snajps personal får öppna arbetsytan. None stänger.
        Anropas bara i kundens eget namn (aldrig under ett kundbesök)."""

    async def kundens_atkomstlogg(self, tenant_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
        """Kundens rader ur åtkomstloggen, nyast först: `{nar, kanal, atgard,
        resurs, aktor}`. `aktor` är `support`, `system`, `kund` eller `agent`, aldrig
        ett id. Granskarens besök (kanalen `granskare`, migration 216) står som en rad
        per ärende, den senaste; varje besök finns kvar i tabellen."""

    # -- Åtkomstloggen (migration 123, app/api/adminlogg.py) ----------------

    async def logga_adminatkomst(
        self,
        *,
        kanal: str,
        admin_user_id: str | None,
        tenant_id: str | None,
        metod: str | None,
        resurs: str,
        entity_id: str | None = None,
        request_id: str | None = None,
    ) -> None:
        """En rad i audit_logs genom databasfunktionen logga_adminatkomst, som
        också gallrar rader äldre än 365 dagar. Inget innehåll, bara vem, när,
        åtgärd, kund och resurs. Kanalen är `master`, `kundbesok`, `kund` eller
        `granskare` (granskarens besök, migration 216: ärendet som `entity_id`)."""
        ...

    async def ar_plattformsadmin(self, user_id: str) -> bool:
        """Om id:t står i platform_admins (migration 193, funktionen
        ar_plattformsadmin). Adminbeviset (app/api/adminbevis.py) godtas bara
        då. Ett id som inte är ett uuid är aldrig admin."""
        ...

    # -- Gallring (migration 119, app/jobs/gallring.py) ---------------------
    #
    # Raderingen görs av databasfunktionen gallra_alla, aldrig av appens egna
    # frågor: urvalet, ordningen och taket ska finnas på ETT ställe, och det
    # stället är testat mot en riktig Postgres (tests/db/test_gallring.py).

    async def gallra_dygnet(self, *, tak: int) -> dict[str, Any]:
        """Den schemalagda gallringen: alla kunder med beslutad policy, högst
        en gång per svenskt dygn; i en spegel bara det synken inte för över
        (migration 133). Svaret är gallra_alla:s {status, dag, kunder, spegel}. Minneslagret gallrar inte ({status: 'ingen_databas'})."""
        ...

    async def list_gallringslogg(
        self, *, tenant_id: str | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        """Gallringsloggen, nyast först, med kundens slug."""
        ...

    async def list_gallringspolicyer(self) -> list[dict[str, Any]]:
        """Varje kund med sin beslutade period (dagar, beslutad_av,
        beslutad_at; null om ingen policy) och senaste skarpa körning."""
        ...

    async def list_gallringskorningar(self, *, limit: int = 14) -> list[dict[str, Any]]:
        """Dygnsspärrens rader, nyast först: när den schemalagda körningen
        startade, blev klar och vad den gjorde."""
        ...

    # -- Kundregister (migration 053, kräver master-nyckel) -----------------
    #
    # Samma åtkomstmodell som admin-läsningarna ovan: metoderna anropas
    # enbart från app/api/admin_kunddata.py bakom require_master_key, och
    # RLS-policyn i 053 släpper bara fram dem på en OSKOPAD anslutning.
    # Skrivsemantiken delas via normalisera_kunddata(): utelämnat fält rörs
    # inte, tom sträng nollställer.

    async def get_customer_details(self, tenant_id: str) -> dict[str, Any] | None:
        """Kundens registerrad, eller None när ingen skrivits ännu."""
        ...

    async def upsert_customer_details(
        self, tenant_id: str, falt: dict[str, Any]
    ) -> dict[str, Any]:
        """Skriver de fält som skickats med och returnerar hela raden."""
        ...

    async def fyll_policylank_om_tom(self, tenant_id: str, policy_url: str) -> bool:
        """Sökningens skrivning av policylänken: bara när fältet är tomt.

        Villkoret prövas i samma sats som skrivningen. En länk kunden sparar
        medan sökningen hämtar sidor skrivs därför aldrig över. Länken märks
        som hittad på webbplatsen (`policy_url_kalla`), tills kunden eller
        plattformsadmin sparar den. Svarar True när länken skrevs."""
        ...

    async def spara_kunduppgifter(
        self,
        tenant_id: str,
        *,
        foretagsnamn: str | None = None,
        orgnr: str | None = None,
        foretagsadress: str | None = None,
        policy_url: str | None = None,
    ) -> dict[str, Any]:
        """Kundens egen skrivning av uppgifterna i utskicken (P1 Redo att skicka).

        Företagsnamnet (`ss_tenants.name`, och nycklarnas kopia `tenant_name`
        som utkasten läser) och tre fält i kundregistret: org.nr,
        företagsadress och policylänk. Inget annat i registret går att nå
        härifrån. `tenant_id` kommer alltid ur kundens nyckel. None rör inte,
        tom sträng nollställer, utom namnet som aldrig får bli tomt.
        Returnerar `{foretagsnamn, orgnr, foretagsadress, policy_url}`.
        """
        ...

    async def list_customer_contacts(self, tenant_id: str) -> list[dict[str, Any]]: ...

    async def create_customer_contact(
        self,
        tenant_id: str,
        *,
        namn: str,
        roll: str | None = None,
        mejl: str | None = None,
        telefon: str | None = None,
    ) -> dict[str, Any]: ...

    async def update_customer_contact(
        self,
        tenant_id: str,
        contact_id: str,
        *,
        namn: str | None = None,
        roll: str | None = None,
        mejl: str | None = None,
        telefon: str | None = None,
    ) -> dict[str, Any] | None:
        """None när kontakten inte finns HOS DEN TENANTEN — ett id ur en annan
        kunds lista ska svara 404, inte uppdateras."""
        ...

    async def delete_customer_contact(self, tenant_id: str, contact_id: str) -> bool: ...

    # -- Bokföring (migration 045) ------------------------------------------
    #
    # Belopp är `Decimal` genom hela kedjan, aldrig float — kolumnerna är
    # `numeric(14,2)` och asyncpg ger tillbaka Decimal. Se
    # app/bookkeeping/math.py för varför float avvisas.
    #
    # Filen sparas ALDRIG. `sha256` är allt som blir kvar av originalet, och
    # det räcker för att svara på "har vi sett det här kvittot förut?".

    async def create_bk_underlag(
        self,
        tenant_id: str,
        *,
        sha256: str,
        filnamn: str,
        mimetyp: str,
        status: str,
        datum: date | None = None,
        motpart: str | None = None,
        brutto: Decimal | None = None,
        momssats: Decimal | None = None,
        riktning: str | None = None,
        kategori: str | None = None,
        betalstatus: str | None = None,
        anmarkning: str = "",
        kalla: str = "uppladdning",
        mejl_id: str | None = None,
        mejl_amne: str | None = None,
        mejl_avsandare: str | None = None,
        valuta: str = "SEK",
        belopp_original: str | None = None,
        granskning: dict[str, Any] | None = None,
        granskningsstatus: str | None = None,
    ) -> dict[str, Any]:
        """Ett underlag, med de fält avläsningen faktiskt hittade.

        `granskning`/`granskningsstatus` (migration 096) bär kvittohanterarens
        hela avläsning enligt grundprompten: varje fält med säkerhet och källa,
        flaggorna, kontrollräkningarna och statusen ur avsnitt 9.2. De platta
        kolumnerna ovan är det verifikatet och summorna räknar på.

        Kvittofälten (migration 063): `kalla` säger VAR kvittot kom ifrån
        (uppladdning eller mejl), mejl_*-fälten bär avsändare och ämne när
        källan är ett mejl, och `valuta`/`belopp_original` bär ett utländskt
        belopp som INTE räknats om — SEK-kolumnen lämnas då tom och grinden
        flaggar raden.

        Fälten är `None`-bara med flit: ett underlag där grinden fällt SKA gå
        att spara med hål i, annars finns ingen granskningskö att fylla.
        Grinden, inte databasen, avgör om det får bli en periodrapport.
        """
        ...

    async def markera_kvittomejl_last(
        self, tenant_id: str, fingeravtryck: str, *, klass: str
    ) -> None:
        """Ett mejl kvittohanteraren läst och som INTE gav något underlag
        (migration 096). Utan minnet hade samma nyhetsbrev lästs av modellen
        vid varje skanning. Idempotent."""
        ...

    async def ar_kvittomejl_last(self, tenant_id: str, fingeravtryck: str) -> bool: ...

    async def get_bk_underlag(
        self, tenant_id: str, underlag_id: str
    ) -> dict[str, Any] | None: ...

    async def get_bk_underlag_by_sha256(
        self, tenant_id: str, sha256: str
    ) -> dict[str, Any] | None:
        """Svaret på "har vi sett det här kvittot förut?" — hela skälet till
        att sha256 sparas, se noten ovan. Äldsta träffen om flera finns."""
        ...

    async def list_bk_underlag(
        self,
        tenant_id: str,
        *,
        fran: date | None = None,
        till: date | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]: ...

    async def update_bk_underlag(
        self,
        tenant_id: str,
        underlag_id: str,
        *,
        status: str | None = None,
        datum: date | None = None,
        motpart: str | None = None,
        brutto: Decimal | None = None,
        momssats: Decimal | None = None,
        riktning: str | None = None,
        kategori: str | None = None,
        betalstatus: str | None = None,
        anmarkning: str | None = None,
    ) -> dict[str, Any] | None:
        """Människans rättelse av ett fällt underlag. Bara satta fält skrivs."""
        ...

    async def create_bk_verifikat(
        self,
        tenant_id: str,
        *,
        underlag_id: str,
        serie: str,
        nummer: str | None = None,
        datum: date,
        text: str,
        rader: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Verifikatet med sina konteringsrader, i EN transaktion.

        Rader och huvud i samma skrivning: ett verifikat utan rader balanserar
        inte, och ett halvskrivet verifikat är precis den sortens post som får
        en periodrapport att se rimlig ut och vara fel.

        `nummer=None` betyder "nästa lediga i serien", räknat av LAGRINGEN i
        själva skrivningen. Anropare ska inte räkna numret själva ur en
        listlängd — två samtidiga anrop läser då samma längd och skriver samma
        nummer (granskningsfynd snipe-a4y). Postgres backar upp med ett unikt
        index per (tenant, serie, nummer) och försöker om vid kollision.
        """
        ...

    async def list_bk_verifikat(
        self,
        tenant_id: str,
        *,
        fran: date | None = None,
        till: date | None = None,
    ) -> list[dict[str, Any]]:
        """Verifikat med `rader` ifyllda. Sorterade på datum, sedan nummer."""
        ...

    async def rensa_bk_period(
        self,
        tenant_id: str,
        *,
        fran: date | None = None,
        till: date | None = None,
    ) -> int:
        """Raderar underlagen i perioden och verifikaten som hänger på dem.

        URVALET ÄR SAMMA SOM `list_bk_underlag`, inte ett snävare. Ett underlag
        utan datum tas alltså MED, precis som listan tar med det — det är just
        de posterna grinden fällt, och en rensning som lämnar kvar det man ser
        i vyn är en knapp som ljuger om vad den gjorde.

        Verifikaten följer med. I Postgres via `on delete cascade` (migration
        045), i minnet för hand — och det är därför returvärdet räknar
        UNDERLAG och inget annat: talet ska betyda samma sak i båda
        lagringarna.

        Originalfilerna finns inte att radera; bara `sha256` sparades någonsin.
        """
        ...

    async def close(self) -> None: ...

    # -- Hjälprutan: plattformsärenden och förslag ur chatten (migration 156, 157)
    #
    # Plattformsärendena är kundernas felrapporter till SNAJP, inte en kunds
    # data i en kunds tenant: tabellerna saknar tenant_id och nås bara
    # oskopat, av backendens roll (se migration 156). Vägarna ovanför
    # (app/api/plattformsarenden.py) filtrerar alltid på rapportören.

    async def skapa_plattformsarende(
        self, falt: dict[str, Any], *, aktor: str = "kund", synlig_for_kund: bool = True,
        ingang: str | None = None,
    ) -> dict[str, Any]:
        """Sparar en ny felrapport med status 'mottagen', ett unikt nummer
        (`nytt_arendenummer`) och händelsen 'skapad'. `falt` bär kolumnerna
        ur PlattformsarendeRequest. `aktor` och `synlig_for_kund` gäller den
        första händelsen: Hjälprutans rapporter skapas av kunden, synkens
        (app/crm/supportrapport.py) av 'system' och internt. `ingang`
        (migration 221, uppgift 4.6) avgörs av `plattformsarendets_ingang`;
        en som inte stämmer med `aktor` ger ValueError innan något sparas.
        Returnerar ärendet med `handelser`."""
        ...

    async def hitta_oppet_plattformsarende(
        self, *, rapportor_user_id: str, kund_workspace_id: str, kund_tenant_slug: str, gjorde: str
    ) -> dict[str, Any] | None:
        """Det senast skapade ärendet som inte är stängt, från rapportören, för
        arbetsytan och kunden och med samma `gjorde`. Bara `{id, nummer,
        status}`, inga händelser: synken frågar så varje körning med fel, och
        en riktad fråga hittar också ett gammalt öppet ärende."""
        ...

    async def hamta_plattformsarende(self, arende_id: str) -> dict[str, Any] | None:
        """Ärendet med ALLA händelser, äldst först. None för okänt id."""
        ...

    async def hamta_plattformsarende_bild(self, arende_id: str) -> str | None:
        """Kundens bild till ärendet som den lagrades (en data-URL), eller None
        när ärendet saknas eller inte har någon bild. Bara adminvägen
        (admin_plattformsarenden.py) läser den, ett ärende i taget och på
        begäran: listor och uppslag bär bara `har_bild`. Typen prövas av
        anroparen innan bilden lämnas ut."""
        ...

    async def rakna_upp_stopp(self, arende_id: str, *, dag: str) -> dict[str, Any] | None:
        """Räknar ett stoppat utskick i ärendets räknare (`lage`, P4 efter
        granskningen 2026-12-06): `stopp_antal` +1, `stopp_dygn` +1 när `dag`
        (svensk kalenderdag, ISO) är ett nytt dygn, `stopp_idag` stoppen det
        dygnet, `stopp_forst` och `stopp_senast`. I ETT steg, så att samtidiga
        anrop räknas rätt. None när ärendet saknas eller är stängt. Returnerar
        räknarna; `stopp_idag == 1` betyder att dygnet är nytt."""
        ...

    async def list_plattformsarenden(
        self, *, rapportor_user_id: str | None = None, status: str | None = None, limit: int = 200,
        kalla: str | None = None, oppna: bool = False,
    ) -> list[dict[str, Any]]:
        """Ärenden med händelser, nyast först. `rapportor_user_id` None ger
        alla (bara adminvägen gör så). `kalla` ('kund' eller 'system') väljer
        källan i frågan, så att systemets ärenden aldrig tränger ut kundernas
        ur fönstret (granskningen 2026-12-06, M2); `oppna` utesluter stängda.

        SPÄRR: en väg som lämnar ärenden vidare till en kodande agent (Hjälprutans
        plan, del 5–7) ska filtrera med `demoforfragan.far_lamnas_till_agent`.
        Demoförfrågningarna bär en besökares namn, adress och fritext och når aldrig
        en agent (CLAUDE.md, Hjälprutan regel 2)."""
        ...

    async def andra_plattformsarende(
        self,
        arende_id: str,
        *,
        status: str,
        handelse: dict[str, Any],
        kraver_status: tuple[str, ...] | None = None,
        rapportor_user_id: str | None = None,
        testversion_url: str | None = None,
        satt_testversion: bool = False,
    ) -> dict[str, Any] | None:
        """Byter status och skriver händelsen i SAMMA skrivning.

        Villkoren (`kraver_status`, `rapportor_user_id`) prövas i samma steg
        som bytet, så två samtidiga klick inte båda går igenom. None när
        ärendet saknas eller ett villkor inte håller; anroparen avgör vilket.
        `handelse` bär typ, meddelande, synlig_for_kund och aktor; status
        sätts till den nya. `satt_testversion` skriver `testversion_url`
        (även None, som tömmer den)."""
        ...

    # -- Den kodande agentens varv (migration 183, planen 2026-12-04 del L4) ---
    #
    # Samma radskydd som plattformsärendena: oskopat, bara backendens roll.
    # Ärendets `kalla` ('kund' eller 'system') sätts av skapa_plattformsarende
    # ur `aktor`: bara ett ärende som kunden skapade kan tas av dirigenten.

    async def skapa_ka_varv(
        self, arende_id: str, *, varv: int, slag: str = "rattning", lage: str = "underlag", skugga: bool = False,
        bedomning: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        """Ett nytt varv för ärendet. None när ärendet saknas eller varvet redan finns
        (unikt per ärende och nummer), så att två samtidiga dirigenter inte skapar samma.
        `skugga` (migration 223, uppgift 6.1): varvet går i skuggläget. Sätts bara här och
        ändras aldrig: `andra_ka_varv` kan inte skriva det. `bedomning` (uppgift 6.2): agentens
        första bedömning, sparad i samma skrivning som skapar varvet och låst därefter."""
        ...

    async def andra_ka_varv(
        self, varv_id: str, *, falt: dict[str, Any], kraver_lage: tuple[str, ...] | None = None
    ) -> dict[str, Any] | None:
        """Skriver fälten (lage, granskarvarv, gren, andringsbegaran, version, underlag,
        grind_utslag, granskare_utslag, bilder, forhandsvisning_url, kostnad_ore,
        eskalering, och från migration 211 bas, kodkorning, granskorning, andring_sha256,
        forsok och main_andringsbegaran) och stämplar updated_at. `kraver_lage` prövas i samma skrivning.
        Okända fält ger ValueError. None när varvet saknas eller villkoret inte håller.
        `bedomning` skrivs bara på ett varv som saknar en (uppgift 6.2): annars nekas hela
        skrivningen med `BedomningenArLast`, och ingenting av den når varvet."""
        ...

    async def list_ka_varv(self, *, arende_ids: list[str]) -> list[dict[str, Any]]:
        """Varven för ärendena, ordnade på ärende och varvnummer."""
        ...

    async def list_ka_varv_sedan(self, *, sedan: datetime) -> list[dict[str, Any]]:
        """Alla ärendens varv som ändrats sedan `sedan`, också stängda ärendens, för
        dirigentens tak och säkring (planen 2026-12-13, uppgift 1.9). Ordnade på updated_at."""
        ...

    async def andra_ka_kunskap(
        self, varv_id: str, *, kunskap: dict[str, Any] | None, kraver: tuple[str | None, ...] | None = None
    ) -> dict[str, Any] | None:
        """Skriver varvets kunskapsfil (`kunskap`, migration 222, uppgift 5.5) och inget annat. Rör
        inte varvets updated_at: varvets tidsgränser och säkringen gäller rättningen. `kraver` är
        kunskapsfilens läge före skrivningen (None: varvet har ingen), prövat i samma skrivning.
        Ett okänt läge eller fält ger ValueError. None när varvet saknas eller villkoret inte håller."""
        ...

    async def list_ka_varv_med_kunskap(self, *, lagen: tuple[str, ...]) -> list[dict[str, Any]]:
        """Alla ärendens varv vars kunskapsfil står i ett av `lagen`, också stängda ärendens.
        Ordnade på updated_at."""
        ...

    # -- Protokollet (migration 225, planen 2026-12-13 uppgift 6.3) ---------------------------
    #
    # Ett protokoll per varv som slutar hos en människa (`ka.lardomar.LARDOMSLAGEN`), skrivet av
    # lagringen i samma skrivning som för varvet dit (`skapa_ka_varv`, `andra_ka_varv`): i
    # Postgres av utlösaren `ka_lardom_av_varvet`. Agentens del räknas ur varvet
    # (`ka.lardomar.agentens_del`). Samma radskydd som varven: oskopat, bara backendens roll.

    async def list_ka_lardomar(
        self, *, arende_ids: list[str] | None = None, sedan: datetime | None = None,
    ) -> list[dict[str, Any]]:
        """Protokollen för ärendena (alla när `arende_ids` är None), skapade från `sedan`.
        Ordnade på ärende och varvnummer."""
        ...

    async def andra_ka_lardom(self, lardom_id: str, *, falt: dict[str, Any]) -> dict[str, Any] | None:
        """Skriver människans del (`manniskans_vag`, `skillnad`, `atgard`) och stämplar updated_at.
        Agentens del skrivs aldrig härifrån. Fält i fel form ger ValueError
        (`ka.lardomar.kontrollera_falt`). None när protokollet saknas."""
        ...

    # -- Dirigentens inställningar (migration 212, planen 2026-12-13 uppgift 1.9) ---
    #
    # En enda rad som plattformsadmin ändrar utan driftsättning: pausen, och spärren som
    # dirigenten själv skriver när säkringen gått eller månadens tak nåtts.

    async def hamta_ka_installningar(self) -> dict[str, Any]:
        """Raden, eller `KA_INSTALLNINGAR_STANDARD` när ingen finns."""
        ...

    async def andra_ka_installningar(self, *, falt: dict[str, Any]) -> dict[str, Any]:
        """Skriver fälten (`KA_INSTALLNINGAR_FALT`), skapar raden om den saknas och stämplar
        updated_at. Okända fält och en okänd spärr ger ValueError. Svarar med hela raden."""
        ...

    # -- Granskarens biljetter (migration 213, uppgift 2.1, app/granskare/session.py) ---
    #
    # Samma radskydd som varven: oskopat, bara backendens roll. Bara summorna av biljetten
    # och sessionsnyckeln sparas, och ingen metod lämnar ut dem.

    async def skapa_granskarbiljett(
        self,
        *,
        arende_id: str,
        tenant_id: str,
        kund_workspace_id: str,
        kund_tenant_slug: str,
        biljett_hash: str,
        giltig_till: datetime,
    ) -> dict[str, Any]:
        """En ny biljett, inte inlöst. Svarar med raden utan summorna."""
        ...

    async def losa_in_granskarbiljett(
        self, *, biljett_hash: str, session_hash: str, nu: datetime
    ) -> dict[str, Any] | None:
        """Löser in biljetten: sätter sessionens summa och inlost_at, i samma skrivning som
        villkoren (inte inlöst, giltig_till efter `nu`). Svarar med raden utan summorna,
        eller None när biljetten är okänd, använd eller gammal."""
        ...

    async def hamta_granskarsession(self, *, session_hash: str, nu: datetime) -> dict[str, Any] | None:
        """Den inlösta biljetten vars session har summan, om giltig_till är efter `nu`.
        Raden utan summorna, eller None."""
        ...

    async def hamta_granskarens_arbetsyta(self, *, tenant_id: str, kund_workspace_id: str) -> dict[str, Any] | None:
        """Ärendets arbetsyta för granskarens vy i webben (K2): `name`, `products` och
        `addons`, och inget annat. Bara när arbetsytan hör till kunden (`ss_tenant_id`),
        annars None. Ett id i fel form ger None utan att fråga."""
        ...

    async def hamta_granskarens_rapportor(self, *, arende_id: str, tenant_id: str) -> dict[str, Any] | None:
        """Ärendets rapportör för granskarens omfång (resten av K2): `anvandare`
        (rapportor_user_id), `besok_av_admin`, `roll` (profiles.role, lagrat värde) och
        `insyn` (raden i medlemsinsyn: `produkter`, `bara_tilldelade`, `far_kora_iris`, eller
        None utan rad). `roll` och `insyn` är None när rapportören inte står i ärendets
        arbetsyta, eller när arbetsytan inte hör till kunden. None när ärendet saknas eller
        ett id har fel form. Postgres läser genom `granskarens_rapportor` (migration 217)."""
        ...

    # -- Granskarens rapporter och bilder (migration 214, uppgift 2.3, app/granskare/rapport.py) ---
    #
    # Samma radskydd som varven: oskopat, bara backendens roll. Bilderna lämnar aldrig
    # lagret med raden: en rad bär `har_bilder`, och bilderna hämtas för sig.

    async def spara_granskning(
        self,
        *,
        arende_id: str,
        varv: int | None,
        utfall: str,
        skal: str | None,
        rapport: dict[str, Any],
        modell: str | None,
        bild_bred: str | None,
        bild_telefon: str | None,
        bilder_gallras_at: datetime,
        svarspaket: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """En ny granskning av ärendet. Svarar med raden utan bilderna och utan svarspaketet.
        ValueError när ärendet saknas eller fälten bryter mot migrationens villkor
        (`kontrollera_granskning`). `svarspaket` (migration 218) är paketet med påhittade
        värden (app/granskare/svarspaket.py), aldrig fångstens egna svar."""
        ...

    async def hamta_svarspaket(self, arende_id: str) -> dict[str, Any] | None:
        """Svarspaketet på ärendets senaste granskning (migration 218), eller None när den
        senaste granskningen saknar paket, ärendet saknar granskning eller id:t inte är ett uuid."""
        ...

    async def list_granskningar(self, arende_id: str) -> list[dict[str, Any]]:
        """Ärendets granskningar, nyaste först, utan bilderna."""
        ...

    async def senaste_granskningar(self, arende_ids: list[str]) -> dict[str, dict[str, Any]]:
        """Den senaste granskningen per ärende, utan bilderna, i en enda läsning (adminens lista,
        uppgift 2.6). Ett ärende utan granskning saknas i svaret. Ett id som inte är ett uuid
        hoppas över."""
        ...

    async def hamta_granskningsbilder(self, granskning_id: str) -> dict[str, Any] | None:
        """Granskningens bilder, `{"bred": ..., "telefon": ...}` (None för en gallrad eller
        saknad bild), eller None när granskningen saknas."""
        ...

    async def gallra_granskningsbilder(self, *, nu: datetime) -> dict[str, int]:
        """Tar bort bilderna på varje granskning vars `bilder_gallras_at` passerat och
        stämplar `bilder_gallrade_at`. Rapporten står kvar. Svarar med hur många som
        gallrades och hur många granskningar som fortfarande bär bilder."""
        ...

    async def skapa_kb_forslag(
        self,
        tenant_id: str,
        *,
        title: str,
        content: str,
        category: str,
        kalla: str,
        kalla_ref: str | None = None,
        skapad_av: str | None = None,
    ) -> dict[str, Any]:
        """Ett väntande förslag i tenantens kunskapsbas från en annan källa än
        skanningen (migration 157). Beslutas på den vanliga vägen."""
        ...


# Värdemängden för agent_runs.agent_type, spegel av check-villkoret i
# migration 025. Bor här, inte i respektive lagring, av ett skäl som kostade
# ett halvår att lära sig: villkoret fanns bara i Postgres, MemoryStorage tog
# emot vad som helst, testerna körde mot minnet och var gröna — samtidigt som
# ingen enda leads-körning sparades i produktion.
# Värdemängden för agent_feedback.verdict, spegel av check-villkoret i
# migration 010. Samma regel som AGENT_RUN_TYPES nedan.
FEEDBACK_VERDICTS = ("good", "bad", "needs_review")

AGENT_RUN_TYPES = (
    "support",
    "leads",
    "leads_research",
    "leads_outreach",
    "demo",
    # Bokföringsagenten (migration 045). Lades till HÄR och i migrationen i
    # samma ändring — det är hela läxan ovan.
    "bookkeeping",
    # Svarshanteringen och uppföljningsgeneratorn (migration 051). Samma
    # regel: konstanten och migrationen i SAMMA ändring.
    "leads_svar",
    "leads_followup",
    # Anropen utanför stegmotorn — bolagssökningen, Jev-triagen och
    # profilkompileringen (migration 101, app/agentcore/insyn.samla_anrop).
    "leads_underlag",
)

#: Agenttyperna som räknas mot leads-budgeten (sum_leads_tokens /
#: app/leads/budget.py). Delmängd av AGENT_RUN_TYPES — bor här av samma skäl
#: som resten: EN lista, speglad av båda lagringarna, aldrig två svar.
LEADS_BUDGET_AGENT_TYPES = ("leads_research", "leads_outreach", "leads_svar", "leads_followup")

#: Agenttyperna som räknas mot supportbudgeten (sum_support_tokens /
#: app/budget.py). Bara 'support' i dag: chatten och kanalerna loggar sina
#: körningar så, medan e-postpipelinens fristående triage-anrop inte loggas
#: som agent_runs alls — grinden prövas ändå i processorn.
SUPPORT_BUDGET_AGENT_TYPES = ("support",)


# Värdemängden för bk_underlag.status, spegel av check-villkoret i migration
# 045. Bor här av exakt samma skäl som AGENT_RUN_TYPES ovan — och `klar`/
# `granska_manuellt` är dessutom verifieringsgrindens två utgångar, så
# tests/bookkeeping/test_status_domain.py kontrollerar att de två listorna
# inte glidit isär.
BK_STATUSAR = ("granska_manuellt", "klar", "godkand")

BK_RIKTNINGAR = ("intakt", "kostnad")

#: Spegel av check-villkoret i migration 062. Samma mekanism som BK_RIKTNINGAR:
#: minnet får aldrig ta emot mer än databasen, annars är sviten grön medan
#: Postgres fäller på check-violation vid första riktiga skrivning.
BK_BETALSTATUSAR = ("betald", "obetald")


class BkValideringsfel(ValueError):
    """Ett värde Postgres hade avvisat med check-violation.

    Kastas av BÅDA lagringarna via hjälparna nedan. Att minnet tar emot mer än
    databasen är hela mekanismen bakom "ingen leads-körning har någonsin
    sparats" — se AGENT_RUN_TYPES.
    """


def kontrollera_bk_status(status: str) -> None:
    if status not in BK_STATUSAR:
        raise BkValideringsfel(
            f"status={status!r} finns inte i bk_underlag check-villkoret {BK_STATUSAR}."
        )


def kontrollera_bk_riktning(riktning: str | None) -> None:
    if riktning is not None and riktning not in BK_RIKTNINGAR:
        raise BkValideringsfel(
            f"riktning={riktning!r} finns inte i bk_underlag check-villkoret {BK_RIKTNINGAR}."
        )


def kontrollera_bk_betalstatus(betalstatus: str | None) -> None:
    if betalstatus is not None and betalstatus not in BK_BETALSTATUSAR:
        raise BkValideringsfel(
            f"betalstatus={betalstatus!r} finns inte i bk_underlag "
            f"check-villkoret {BK_BETALSTATUSAR}."
        )


#: Kvittots väg in (migration 063). Spegel av check-villkoret i migrationen.
BK_KALLOR: tuple[str, ...] = ("uppladdning", "mejl")


def kontrollera_bk_kalla(kalla: str) -> None:
    if kalla not in BK_KALLOR:
        raise BkValideringsfel(
            f"kalla={kalla!r} finns inte i bk_underlag check-villkoret {BK_KALLOR}."
        )


#: Kvittohanterarens status ur grundpromptens avsnitt 9.2 (migration 096).
#: Spegel av check-villkoret; `kvitton/granskning.GRANSKNINGSSTATUSAR` ska
#: vara samma lista (testas i tests/kvitton/test_granskning.py).
BK_GRANSKNINGSSTATUSAR: tuple[str, ...] = (
    "KLAR_FÖR_GRANSKNING",
    "BEHÖVER_GRANSKNING",
    "PRIORITERAD_GRANSKNING",
    "KRÄVER_MANUELL_HÄMTNING",
)


def kontrollera_bk_granskningsstatus(status: str | None) -> None:
    if status is not None and status not in BK_GRANSKNINGSSTATUSAR:
        raise BkValideringsfel(
            f"granskningsstatus={status!r} finns inte i bk_underlag "
            f"check-villkoret {BK_GRANSKNINGSSTATUSAR}."
        )


#: Kolumnernas skala i migration 045. `momssats` är numeric(5,4), resten
#: numeric(14,2).
BK_SKALA: dict[str, Decimal] = {"momssats": Decimal("0.0001")}
BK_SKALA_STANDARD = Decimal("0.01")


def bk_belopp(varde: object, falt: str) -> Decimal | None:
    """None förblir None; allt annat måste vara Decimal — kvantiserat till
    kolumnens skala.

    Float avvisas HÄR också och inte bara i math.py: kolumnen är
    numeric(14,2), och asyncpg skickar en float som en approximation utan att
    säga till. Ett öre som försvinner i lagringen är osynligt tills en
    periodrapport inte går ihop.

    KVANTISERINGEN är inte kosmetik. Postgres lagrar `numeric(5,4)` och ger
    tillbaka `Decimal("0.2500")`; MemoryStorage gav `Decimal("0.25")` — samma
    värde, olika STRÄNG. API:t serialiserar belopp som strängar (se `_kr` i
    app/api/bookkeeping.py), så vyn fick "0.06" i varje test och "0.0600" i
    drift. Den skillnaden hann bli en bugg: momsetiketten räknade ut 60 %
    i stället för 6 %, och bara mot Postgres.
    """
    if varde is None:
        return None
    if isinstance(varde, Decimal):
        return varde.quantize(BK_SKALA.get(falt, BK_SKALA_STANDARD))
    raise BkValideringsfel(
        f"{falt}: {type(varde).__name__} går inte att lagra som numeric — skicka Decimal."
    )


def bk_datum(varde: object) -> date | None:
    """Normaliserar inmatat datum till `date`. Accepterar även ISO-sträng.

    Finns för att BÅDA lagringarna ska ta emot samma sak. Utgången är däremot
    alltid en ISO-STRÄNG i båda — Postgres via `_row`, som isoformatar allt med
    `.isoformat()`, och minnet genom att lagra strängen direkt. Utan den
    symmetrin hade en vy som fungerade mot minnet fått ett `date`-objekt där
    produktionen ger en sträng, och felet hade dykt upp först i drift.
    """
    if varde is None:
        return None
    if isinstance(varde, datetime):
        return varde.date()
    if isinstance(varde, date):
        return varde
    if isinstance(varde, str):
        try:
            return date.fromisoformat(varde)
        except ValueError as orsak:
            raise BkValideringsfel(f"datum: {varde!r} är inte ISO-format") from orsak
    raise BkValideringsfel(f"datum: {type(varde).__name__} är inte ett datum")


def kontrollera_bk_balans(rader: list[dict[str, Any]]) -> None:
    """Debet minus kredit måste vara noll.

    Villkoret finns i BÅDA lagringarna och inte bara i grinden: ett obalanserat
    verifikat som ändå hamnar i databasen gör varje senare periodrapport fel,
    och då är felet en rad i en tabell i stället för ett verdikt i en kö.
    """
    if not rader:
        raise BkValideringsfel("verifikat utan rader kan inte balansera")
    debet = sum((bk_belopp(r.get("debet"), "debet") or Decimal(0) for r in rader), Decimal(0))
    kredit = sum((bk_belopp(r.get("kredit"), "kredit") or Decimal(0) for r in rader), Decimal(0))
    if debet != kredit:
        raise BkValideringsfel(
            f"verifikatet balanserar inte: debet {debet} mot kredit {kredit}"
        )


#: Vilka mätvärden i `weekly_analytics` som har en källa i databasen.
#:
#: Bor här och inte i respektive lagring av exakt samma skäl som
#: AGENT_RUN_TYPES ovan: två kopior blir förr eller senare två svar, och det
#: ena hade sagt att vi mäter något vi inte mäter.
#:
#: `meetings` är false eftersom ingenting skriver bokade möten. Autonominivån
#: `meeting` i leads/autonomy.py saknar produktionsanropare, och `public.meetings`
#: är workspace-skopad i Next-appens schema — inte något backenden når per tenant.
#: Demons analysvy har visat en möteskolumn sedan start; den kolumnen har aldrig
#: haft en motsvarighet i drift. Sätt det här till true samma dag en rad skrivs,
#: inte innan.
ANALYTICS_COVERAGE: dict[str, bool] = {
    "sent": True,
    "replies": True,
    "leads_runs": True,
    "support_runs": True,
    "tickets": True,
    "escalated": True,
    "resolved": True,
    "new_leads": True,
    "meetings": False,
}


#: ss_messages.author (migration 066). None är också giltigt — en äldre rad.
MEDDELANDE_AVSANDARE = ("customer", "agent", "human")

#: ss_chat_state.lage (migration 066).
SAMTALSLAGEN = ("agent", "overlamnad")


def standard_samtalslage(tenant_id: str, customer_id: str) -> dict[str, Any]:
    """Läget för en kund utan rad: agenten svarar, inget räknat, inget erbjudet.

    Delad av båda lagringarna så att "ingen rad" betyder exakt samma dict i
    sviten som i drift — samma skäl som bk-valideringarna ovan bor här."""
    return {
        "tenant_id": tenant_id,
        "customer_id": customer_id,
        "lage": "agent",
        "misslyckade_i_rad": 0,
        "erbjod_manniska": False,
        "overlamnad_orsak": None,
        "overlamnad_ticket_id": None,
        "overlamnad_at": None,
        "sprak": None,
        "updated_at": None,
    }


def kontrollera_samtalslage(lage: str, misslyckade_i_rad: int) -> None:
    """Samma villkor som tabellens check-constraints, körda FÖRE skrivningen
    i båda lagringarna — annars säger minnet ja där Postgres säger nej."""
    if lage not in SAMTALSLAGEN:
        raise ValueError(f"Okänt samtalsläge: {lage!r}")
    if misslyckade_i_rad < 0:
        raise ValueError("misslyckade_i_rad kan inte vara negativ.")


# -- Hjälprutan: plattformsärenden (migration 156) ---------------------------

#: Spegel av check-villkoret i migration 156. Samma läxa som AGENT_RUN_TYPES:
#: minnet får aldrig ta emot mer än databasen.
PLATTFORMSARENDE_STATUSAR = (
    "mottagen",
    "undersoks",
    "rattning_pagar",
    "redo_att_testa",
    "kund_godkand",
    "i_development",
    "i_main",
    "behover_mer",
    "stangd",
)

#: Lägena där ärendet väntar på kunden (kontraktet: `vantar_pa_kund`).
PLATTFORMSARENDE_VANTAR_PA_KUND = ("behover_mer", "redo_att_testa")

#: Ärendets ingång (migration 221, planen för den autonoma supportagenten uppgift 4.6), spegel
#: av check-villkoret: hjälprutan i appen, mejlbron i Snajps inkorg (4.3), samma ruta i chatten
#: på startsidan (4.5), och systemets egna ärenden. De tre första har källan 'kund'.
PLATTFORMSARENDE_INGANGAR = ("hjalpruta", "mejl", "chatt", "system")


def plattformsarendets_ingang(aktor: str, ingang: str | None) -> str:
    """Ingången ett nytt ärende sparas med. Utan uppgift: hjälprutan för kundens ärenden
    (så skapades varje kundärende före migration 221) och 'system' för systemets. En ingång
    som inte finns, eller som inte stämmer med källan, ger ValueError: ett systemärende kan
    aldrig se ut att komma från en kund, och tvärtom."""
    kund = aktor == "kund"
    if ingang is None:
        return "hjalpruta" if kund else "system"
    if ingang not in PLATTFORMSARENDE_INGANGAR or (ingang == "system") == kund:
        raise ValueError(f"ingang={ingang!r} passar inte ett ärende som skapats av {aktor!r}.")
    return ingang

#: Fälten på ett varv som `andra_ka_varv` får skriva (migration 183, körningarnas fält
#: från migration 211, sorteringens bedömning från migration 215).
KA_VARV_FALT: tuple[str, ...] = (
    "lage", "granskarvarv", "gren", "andringsbegaran", "version", "underlag", "grind_utslag",
    "granskare_utslag", "bilder", "forhandsvisning_url", "kostnad_ore", "eskalering",
    "bas", "kodkorning", "granskorning", "andring_sha256", "forsok", "main_andringsbegaran",
    "bedomning", "ihopslagen_version", "ihopslagen_at",
    # Skuggläget (migration 223, uppgift 6.1): vad som skulle ha publicerats. Markeringen `skugga`
    # står inte här: den sätts när varvet skapas (`skapa_ka_varv`) och ändras aldrig.
    "skuggans_utfall",
    # Kontrollen i main (migration 226, uppgift 8.2b): villkorens utfall, bara koder, sant och tal.
    "main_kontroll",
    # Slutkontrollen i kundens vy (migration 227, uppgift 8.1b): utfallet, bara koder och tal.
    "slutkontroll",
)
#: jsonb-kolumnerna bland dem, och kunskapsfilen, som bara `andra_ka_kunskap` skriver (migration 222).
KA_VARV_JSONB: tuple[str, ...] = (
    "underlag", "grind_utslag", "granskare_utslag", "bilder", "bedomning", "kunskap", "skuggans_utfall",
    "main_kontroll", "slutkontroll",
)
#: Skuggans utfall (migration 223, uppgift 6.1): bara de här fälten, och bara koder och tal.
KA_SKUGGANS_FALT: tuple[str, ...] = (
    "utfall", "skal", "profil", "filer", "tillagda", "borttagna", "vyer", "bilder", "granskarvarv", "kostnad_ore",
    "forsok", "kunskapsfil", "kraver_manniskans_merge", "brister", "besked_utan_nasta_steg", "delas_av",
)


def _ar_kod(varde: Any) -> bool:
    """En fast kod: gemena a–z, siffror och understreck, högst 64 tecken. Aldrig fri text."""
    return isinstance(varde, str) and 0 < len(varde) <= 64 and all(t in "abcdefghijklmnopqrstuvwxyz0123456789_" for t in varde)


def kontrollera_skuggans_utfall(utfall: Any) -> None:
    """Skuggans utfall (migration 223): None, eller ett objekt med en kod i `utfall` och i övrigt
    bara kända fält vars värden är sant/falskt, heltal från noll, koder eller listor med koder.
    Så kan inget av kundens ord eller ändringens fria texter sparas där."""
    if utfall is None:
        return
    if not isinstance(utfall, dict) or not _ar_kod(utfall.get("utfall")):
        raise ValueError("Skuggans utfall saknar en kod i utfall.")
    okanda = set(utfall) - set(KA_SKUGGANS_FALT)
    if okanda:
        raise ValueError(f"Okända fält i skuggans utfall: {sorted(okanda)}")
    for namn, varde in utfall.items():
        if isinstance(varde, bool) or varde is None or _ar_kod(varde):
            continue
        if isinstance(varde, int) and varde >= 0:
            continue
        if isinstance(varde, list) and len(varde) <= 50 and all(_ar_kod(x) for x in varde):
            continue
        raise ValueError(f"Skuggans utfall bär något annat än koder och tal i {namn!r}.")


def kontrollera_main_kontroll(utfall: Any) -> None:
    """Kontrollens utfall i main (migration 226, uppgift 8.2b): None, eller ett objekt med `utfall`
    `ja` eller `nej`, villkoren som sant eller falskt och `delas_av` som ett heltal från noll. Inget
    annat fält och inget annat värde, så att inget av kundens ord kan sparas där."""
    from ..ka.kontroll_main import UTFALLETS_FALT, VILLKOR

    if utfall is None:
        return
    if not isinstance(utfall, dict) or utfall.get("utfall") not in ("ja", "nej"):
        raise ValueError("Kontrollen i main saknar sitt utfall.")
    okanda = set(utfall) - set(UTFALLETS_FALT)
    if okanda:
        raise ValueError(f"Okända fält i kontrollen i main: {sorted(okanda)}")
    for namn in VILLKOR:
        if namn in utfall and not isinstance(utfall[namn], bool):
            raise ValueError(f"Villkoret {namn!r} i kontrollen i main är inte sant eller falskt.")
    delas = utfall.get("delas_av", 0)
    if not isinstance(delas, int) or isinstance(delas, bool) or delas < 0:
        raise ValueError("delas_av i kontrollen i main är inte ett heltal från noll.")


def kontrollera_slutkontroll(utfall: Any) -> None:
    """Slutkontrollens utfall (migration 227, uppgift 8.1b): None, eller ett objekt med `utfall` ur
    `granskare.slutkontroll.UTFALL`, `skal` som None eller en av dess koder, `sidfel` och `svarsfel`
    som heltal från noll och `visar_vantat`/`visar_faktiskt` som None, ja, nej eller oklart. Inget
    annat fält och inget annat värde, så att inget av kundens ord kan sparas där."""
    from ..granskare.slutkontroll import ALLA_SKAL, UTFALL, UTFALLETS_FALT, VISAR

    if utfall is None:
        return
    if not isinstance(utfall, dict) or utfall.get("utfall") not in UTFALL:
        raise ValueError("Slutkontrollen saknar sitt utfall.")
    okanda = set(utfall) - set(UTFALLETS_FALT)
    if okanda:
        raise ValueError(f"Okända fält i slutkontrollen: {sorted(okanda)}")
    if utfall.get("skal") is not None and utfall["skal"] not in ALLA_SKAL:
        raise ValueError("Slutkontrollens skäl är ingen känd kod.")
    for namn in ("sidfel", "svarsfel"):
        tal = utfall.get(namn, 0)
        if not isinstance(tal, int) or isinstance(tal, bool) or tal < 0:
            raise ValueError(f"{namn} i slutkontrollen är inte ett heltal från noll.")
    for namn in ("visar_vantat", "visar_faktiskt"):
        if utfall.get(namn) is not None and utfall[namn] not in VISAR:
            raise ValueError(f"{namn} i slutkontrollen är ingen känd kod.")


#: Kunskapsfilens lägen (migration 222, uppgift 5.5): fälld eller godkänd av grinden, under
#: publicering, öppen och väntande på en människa, ihopslagen eller stängd av henne, en publicering
#: som föll, och avbruten (varvet slutade innan kunskapsfilen publicerades).
KA_KUNSKAPSLAGEN: tuple[str, ...] = (
    "falld", "godkand", "publiceras", "vantar_manniska", "ihopslagen", "stangd", "publicering_fel", "avbruten",
)
#: Kunskapsfilens fält: bara koder, nummer, versioner och tider, aldrig kundens text.
KA_KUNSKAPENS_FALT: tuple[str, ...] = (
    "lage", "sha256", "brister", "arende", "varv", "gren", "andringsbegaran", "version", "ihopslagen_version",
    "ihopslagen_at",
)


def kontrollera_ka_kunskap(kunskap: dict[str, Any] | None) -> None:
    """Kunskapsfilens form (migration 222): None, eller ett objekt med ett känt läge och bara kända fält."""
    if kunskap is None:
        return
    if not isinstance(kunskap, dict) or kunskap.get("lage") not in KA_KUNSKAPSLAGEN:
        raise ValueError("Kunskapsfilen saknar ett känt läge.")
    okanda = set(kunskap) - set(KA_KUNSKAPENS_FALT)
    if okanda:
        raise ValueError(f"Okända fält i kunskapsfilen: {sorted(okanda)}")


class BedomningenArLast(ValueError):
    """Varvet bär redan en bedömning (uppgift 6.2): agentens första bedömning skrivs aldrig om,
    inte heller till null eller till samma värde igen. Databasen nekar detsamma (migration 224,
    utlösaren `ka_varv_bedomning_last`), så låset håller också för en skrivning förbi lagringen."""


def kontrollera_ka_varv_falt(falt: dict[str, Any]) -> None:
    from ..ka.tillstand import LAGEN

    okanda = set(falt) - set(KA_VARV_FALT)
    if okanda:
        raise ValueError(f"Okända fält på ett varv: {sorted(okanda)}")
    if "lage" in falt and falt["lage"] not in LAGEN:
        raise ValueError(f"Okänt läge för ett varv: {falt['lage']!r}")
    if "skuggans_utfall" in falt:
        kontrollera_skuggans_utfall(falt["skuggans_utfall"])
    if "main_kontroll" in falt:
        kontrollera_main_kontroll(falt["main_kontroll"])
    if "slutkontroll" in falt:
        kontrollera_slutkontroll(falt["slutkontroll"])
    if falt.get("bedomning") is not None and not isinstance(falt["bedomning"], dict):
        raise ValueError("Bedömningen på ett varv är ett objekt eller null.")


#: Fälten i dirigentens inställningar som `andra_ka_installningar` får skriva (migration 212).
KA_INSTALLNINGAR_FALT: tuple[str, ...] = (
    "pausad", "pausad_av", "pausad_at", "aterupptagen_at", "sparr", "sparr_at",
)
#: Spärrarna dirigenten skriver: säkringen gick, eller månadens tak är nått.
KA_SPARRAR: tuple[str, ...] = ("sakringen", "manadstaket")
#: Inställningarna när ingen rad finns: inte pausad, ingen spärr.
KA_INSTALLNINGAR_STANDARD: dict[str, Any] = {
    "pausad": False, "pausad_av": None, "pausad_at": None, "aterupptagen_at": None,
    "sparr": None, "sparr_at": None, "updated_at": None,
}


def kontrollera_ka_installningar(falt: dict[str, Any]) -> None:
    okanda = set(falt) - set(KA_INSTALLNINGAR_FALT)
    if okanda:
        raise ValueError(f"Okända fält i dirigentens inställningar: {sorted(okanda)}")
    if falt.get("sparr") is not None and falt["sparr"] not in KA_SPARRAR:
        raise ValueError(f"Okänd spärr: {falt['sparr']!r}")
    if "pausad" in falt and not isinstance(falt["pausad"], bool):
        raise ValueError("pausad ska vara sant eller falskt.")


#: Granskningens utfall (migration 214, app/granskare/rapport.py).
GRANSKNING_UTFALL: tuple[str, ...] = ("rapport", "overlamning")


#: Största svarspaket som sparas, i byte JSON (migration 218).
SVARSPAKET_TAK_BYTE = 4_000_000


def kontrollera_granskning(*, utfall: str, skal: str | None, varv: int | None, rapport: Any,
                           svarspaket: Any = None) -> None:
    """Samma villkor som migration 214 och 218, så att minnet och Postgres säger nej till samma rad."""
    if svarspaket is not None:
        import json

        if not isinstance(svarspaket, dict):
            raise ValueError("Svarspaketet ska vara ett objekt.")
        if len(json.dumps(svarspaket, ensure_ascii=False).encode("utf-8")) > SVARSPAKET_TAK_BYTE:
            raise ValueError("Svarspaketet är för stort.")
    if utfall not in GRANSKNING_UTFALL:
        raise ValueError(f"Okänt utfall för en granskning: {utfall!r}")
    if (utfall == "overlamning") != bool(skal):
        raise ValueError("En överlämning bär ett skäl, och bara en överlämning gör det.")
    if skal is not None and len(skal) > 64:
        raise ValueError("Skälet är för långt.")
    if varv is not None and int(varv) < 1:
        raise ValueError("Varvet räknas från 1.")
    if not isinstance(rapport, dict):
        raise ValueError("Rapporten ska vara ett objekt.")

#: Ärendenumrets tecken: inga som förväxlas när de läses upp eller skrivs av
#: (0/O, 1/I/L, 2/Z, 5/S, 8/B, G/6). 22^4 ≈ 234 000 nummer.
ARENDENUMMER_ALFABET = "ACDEFHJKMNPRTUVWXY3479"


def nytt_arendenummer() -> str:
    """`F-` och fyra slumpade tecken ur ARENDENUMMER_ALFABET. Unikheten
    garanteras av lagringen (unikt index och ett nytt försök)."""
    import secrets

    return "F-" + "".join(secrets.choice(ARENDENUMMER_ALFABET) for _ in range(4))


def kontrollera_plattformsarende_status(status: str) -> None:
    if status not in PLATTFORMSARENDE_STATUSAR:
        raise ValueError(f"Okänd status för plattformsärende: {status!r}")


#: Källorna för ett förslag i kunskapsbasen, spegel av migration 157.
KB_FORSLAG_KALLOR = ("skanning", "chatt", "agent")


# Framåtriktade statusövergångar, som i referensrepot (forward-only).
STATUS_ORDER = ["open", "in_progress", "escalated", "resolved", "closed"]


def status_transition_allowed(current: str, new: str) -> bool:
    try:
        return STATUS_ORDER.index(new) >= STATUS_ORDER.index(current)
    except ValueError:
        return False


#: Mötets lägen, form och sätt att bekräftas (migration 179, check-villkoren).
MOTESLAGEN = (
    "forhandlas", "bekraftad", "inbjuden", "accepterad", "ombokas", "avbokad", "genomford", "uteblev", "utan_tid",
)
#: Lägen som räknas som trådens aktiva möte (det delvis unika indexet).
AKTIVA_MOTESLAGEN = ("forhandlas", "bekraftad", "inbjuden", "accepterad", "ombokas", "utan_tid")
#: Lägen där tiden är bestämd: mötet räknas som bokat.
BOKADE_MOTESLAGEN = ("bekraftad", "inbjuden", "accepterad", "genomford")

#: Fälten `uppdatera_produkt` och `uppdatera_upplagg` får ändra (migration 195).
PRODUKTFALT = ("namn", "nytta", "instruktion", "lankar", "malgrupp", "avsandare_id", "ordning", "arkiverad")
UPPLAGGSFALT = ("namn", "falt", "arkiverad", "exempel")
TESTSTATUS = ("aktivt", "pausat", "avslutat")
MOTESFORMER = ("teams", "meet", "telefon", "besok", "lank", "oklar")
BEKRAFTELSESATT = ("exakt_tid", "fonster", "prospektets_inbjudan", "manuell")
MOTESTID_RIKTNINGAR = ("prospektet", "vi")
MOTESTID_SLAG = ("exakt", "fonster", "dag")
MOTESTID_LAGEN = ("oppen", "vald", "avbojd", "utgangen")

#: Kolumnerna i lead_moten som går att skriva utöver tenant, prospekt och tråd.
MOTESFALT = (
    "lage", "start_at", "slut_at", "tidszon", "form", "plats", "inbjuden_av", "deltagare_epost",
    "deltagare_namn", "vard_user_id", "bekraftat_genom", "bekraftande_meddelande_id",
    "extern_leverantor", "extern_id", "ical_uid", "ical_sekvens", "crm_bolag_id", "crm_affar_id",
)


def kontrollera_mote(falt: dict[str, Any]) -> dict[str, Any]:
    """Prövar ett mötes fält mot check-villkoren i migration 179, i båda
    lagringarna. Kastar ValueError. Returnerar fälten med normaliserad adress
    och namn."""
    okanda = set(falt) - set(MOTESFALT)
    if okanda:
        raise ValueError(f"Okända fält på mötet: {sorted(okanda)}")
    for nyckel, tillatna in (
        ("lage", MOTESLAGEN), ("form", MOTESFORMER), ("bekraftat_genom", BEKRAFTELSESATT),
        ("inbjuden_av", ("kunden", "prospektet")),
    ):
        if nyckel in falt and falt[nyckel] is not None and falt[nyckel] not in tillatna:
            raise ValueError(f"{nyckel}={falt[nyckel]!r} bryter mot checken (179).")
    ut = dict(falt)
    if "deltagare_epost" in ut:
        ut["deltagare_epost"] = (str(ut["deltagare_epost"] or "")).strip().casefold() or None
    if "deltagare_namn" in ut:
        ut["deltagare_namn"] = (str(ut["deltagare_namn"] or "")).strip()[:200] or None
    if "plats" in ut and ut["plats"] is not None:
        ut["plats"] = str(ut["plats"]).strip()[:500] or None
    return ut


def kontrollera_mote_rad(rad: dict[str, Any]) -> None:
    """Villkoren över hela raden: ett bokat läge har en tid och ett sätt, och
    slutet ligger efter starten."""
    if rad.get("lage") in BOKADE_MOTESLAGEN + ("uteblev",) and rad.get("start_at") is None:
        raise ValueError("Ett bokat möte har en tid (179).")
    if rad.get("lage") == "bekraftad" and not rad.get("bekraftat_genom"):
        raise ValueError("Ett bekräftat möte säger hur det bekräftades (179).")
    if rad.get("start_at") is not None and rad.get("slut_at") is not None and rad["slut_at"] <= rad["start_at"]:
        raise ValueError("Mötets slut ligger före starten (179).")


def kontrollera_motestid(*, riktning: str, slag: str, start_at: Any, slut_at: Any, lage: str = "oppen") -> None:
    if riktning not in MOTESTID_RIKTNINGAR or slag not in MOTESTID_SLAG or lage not in MOTESTID_LAGEN:
        raise ValueError(f"riktning={riktning!r}/slag={slag!r}/lage={lage!r} bryter mot checken (179).")
    if slut_at <= start_at:
        raise ValueError("Tidens slut ligger före starten (179).")


#: Kalenderkopplingen (migration 181, check-villkoren).
KALENDERLEVERANTORER = ("microsoft", "google", "pahittad")
KALENDERKOPPLINGSLAGEN = ("aktiv", "behover_kopplas_om", "frankopplad")
#: Kolumnerna i kalenderkopplingar som går att skriva efter kopplingen.
KALENDERKOPPLINGSFALT = (
    "konto_epost", "behorigheter", "nycklar", "atkomst_giltig_till", "lage", "senaste_fel", "fornyas_till",
)


KALENDERUTSKICK_ATGARDER = ("skapa", "flytta", "stall_in")
KALENDERUTSKICK_STATUSAR = ("koad", "skickad", "stoppad", "misslyckad")
#: Kolumnerna i kalender_utskick som går att skriva efter köandet (migration 182).
KALENDERUTSKICKSFALT = ("status", "leverantor", "extern_id", "lank", "regel", "skal", "forsok", "nasta_forsok")


def kontrollera_kalenderutskick(falt: dict[str, Any]) -> dict[str, Any]:
    okanda = set(falt) - set(KALENDERUTSKICKSFALT) - {"atgard"}
    if okanda:
        raise ValueError(f"Okända fält på kalenderutskicket: {sorted(okanda)}")
    if "atgard" in falt and falt["atgard"] not in KALENDERUTSKICK_ATGARDER:
        raise ValueError(f"atgard={falt['atgard']!r} bryter mot checken (182).")
    if "status" in falt and falt["status"] not in KALENDERUTSKICK_STATUSAR:
        raise ValueError(f"status={falt['status']!r} bryter mot checken (182).")
    if falt.get("leverantor") is not None and falt["leverantor"] not in KALENDERLEVERANTORER:
        raise ValueError(f"leverantor={falt['leverantor']!r} bryter mot checken (182).")
    ut = dict(falt)
    for nyckel, tak in (("regel", 60), ("skal", 300), ("lank", 500), ("extern_id", 1024)):
        if ut.get(nyckel) is not None:
            ut[nyckel] = str(ut[nyckel])[:tak]
    return ut


def kontrollera_kalenderkoppling(falt: dict[str, Any]) -> dict[str, Any]:
    """Prövar fälten mot migration 181 i båda lagringarna. Kastar ValueError."""
    okanda = set(falt) - set(KALENDERKOPPLINGSFALT) - {"leverantor"}
    if okanda:
        raise ValueError(f"Okända fält på kalenderkopplingen: {sorted(okanda)}")
    if "leverantor" in falt and falt["leverantor"] not in KALENDERLEVERANTORER:
        raise ValueError(f"leverantor={falt['leverantor']!r} bryter mot checken (181).")
    if "lage" in falt and falt["lage"] not in KALENDERKOPPLINGSLAGEN:
        raise ValueError(f"lage={falt['lage']!r} bryter mot checken (181).")
    ut = dict(falt)
    if "konto_epost" in ut:
        ut["konto_epost"] = (str(ut["konto_epost"] or "")).strip()[:320] or None
    if "senaste_fel" in ut and ut["senaste_fel"] is not None:
        ut["senaste_fel"] = str(ut["senaste_fel"])[:300]
    if "behorigheter" in ut:
        ut["behorigheter"] = [str(b) for b in (ut["behorigheter"] or [])]
    return ut


#: Kundens val av mejlväg (ss_tenants.mejlval, migration 186).
MEJLVAL = ("egen_doman", "inkorg", "snajp_adress")
AVSANDARSLAG = ("egen", "snajp", "inkorg")
SVARSLAGEN = ("via_snajp", "direkt")
AVSANDARFALT = ("namn", "adress", "slag", "signatur", "svarslage", "vidare_till", "anvandare_id")
#: Alfabetet i en svarskod (base32, gemener): sexton tecken ur åttio slumpade bitar.
SVARSKOD_LANGD = 16


def ny_svarskod() -> str:
    """En svarskod som inte går att gissa: 80 bitar ur `secrets`."""
    import base64
    import secrets

    return base64.b32encode(secrets.token_bytes(10)).decode("ascii").lower()


def ar_svarskod(varde: object) -> bool:
    text = str(varde or "")
    return len(text) == SVARSKOD_LANGD and all(c in "abcdefghijklmnopqrstuvwxyz234567" for c in text)


def kontrollera_mejlval(mejlval: object) -> str | None:
    if mejlval is None or mejlval == "":
        return None
    if mejlval not in MEJLVAL:
        raise ValueError(f"mejlval={mejlval!r} bryter mot checken (186).")
    return str(mejlval)


def _adress(varde: object, falt: str) -> str:
    text = str(varde or "").strip().lower()
    if "\x00" in text or not (3 <= len(text) <= 320) or text.count("@") != 1 or " " in text:
        raise ValueError(f"{falt} är inte en mejladress.")
    lokal, doman = text.split("@")
    if not lokal or "." not in doman or doman.startswith(".") or doman.endswith("."):
        raise ValueError(f"{falt} är inte en mejladress.")
    return text


def _avsandaradress(falt: dict[str, Any]) -> str:
    """Adressen som pekar ut raden i `spara_avsandare`, prövad."""
    return _adress(falt.get("adress"), "adress")


def anvandaradress(varde: object) -> str | None:
    """Adressen i den form `anvandare_for_adress` jämför i (utan mellanslag
    runt, små bokstäver), eller None när det inte är en ensam mejladress.
    Ett namn med adressen inom hakar, en lista eller en halv adress ger None:
    den som frågar läser ut adressen först."""
    try:
        text = _adress(varde, "adress")
    except ValueError:
        return None
    if any(tecken in text for tecken in "<>,;\"'()[]\\") or any(t.isspace() for t in text):
        return None
    return text


def _ar_uuid(varde: object) -> bool:
    """Ett id i uuid-form. Postgres kastar på allt annat; lagren svarar som
    om raden saknas, lika i båda."""
    import uuid

    try:
        uuid.UUID(str(varde))
    except (ValueError, AttributeError, TypeError):
        return False
    return True


def kontrollera_avsandare(falt: dict[str, Any], *, ny: bool) -> dict[str, Any]:
    """Prövar fälten mot migration 186 i båda lagringarna. Kastar ValueError.
    `ny`: raden skapas, då krävs adress och slag."""
    okanda = set(falt) - set(AVSANDARFALT)
    if okanda:
        raise ValueError(f"Okända fält på avsändaren: {sorted(okanda)}")
    ut = dict(falt)
    if ny and not (ut.get("adress") and ut.get("slag")):
        raise ValueError("En ny avsändare kräver adress och slag.")
    if "adress" in ut:
        ut["adress"] = _adress(ut["adress"], "adress")
    if "slag" in ut and ut["slag"] not in AVSANDARSLAG:
        raise ValueError(f"slag={ut['slag']!r} bryter mot checken (186).")
    if "svarslage" in ut and ut["svarslage"] not in SVARSLAGEN:
        raise ValueError(f"svarslage={ut['svarslage']!r} bryter mot checken (186).")
    if "namn" in ut:
        namn = " ".join(str(ut["namn"] or "").split())
        if "\x00" in namn or len(namn) > 120:
            raise ValueError("namn är för långt eller bär otillåtna tecken.")
        ut["namn"] = namn
    if "vidare_till" in ut:
        ut["vidare_till"] = _adress(ut["vidare_till"], "vidare_till") if ut["vidare_till"] else None
    if "signatur" in ut and ut["signatur"] is not None:
        signatur = str(ut["signatur"])
        if "\x00" in signatur or len(signatur) > 4000:
            raise ValueError("signatur är för lång eller bär otillåtna tecken.")
        ut["signatur"] = signatur
    if ut.get("anvandare_id") is not None:
        import uuid

        ut["anvandare_id"] = str(uuid.UUID(str(ut["anvandare_id"])))
    return ut


def utgaende_avsandare(avsandare: dict[str, Any] | None) -> dict[str, Any]:
    """Avsändaren på ett skickat mejl, i kolumnernas form (migration 186)."""
    a = avsandare or {}

    def text(nyckel: str, tak: int) -> str | None:
        varde = str(a.get(nyckel) or "").replace("\x00", "").strip()
        return varde[:tak] or None

    return {
        "fran_adress": (text("fran_adress", 320) or "").lower() or None,
        "fran_namn": text("fran_namn", 200),
        "svar_till": (text("svar_till", 320) or "").lower() or None,
        "leverantor_id": text("leverantor_id", 200),
    }


def giltigt_message_id(varde: object) -> str | None:
    """Ett mejls Message-ID i formen <...@...>, eller None (migration 178).

    Mock, API-ingest och IMAP utan header bär syntetiska id:n ("mock-1",
    "imap-3"). De får aldrig bli en trådningsheader: en ogiltig References är
    värre för trådningen än ingen alls (samma regel som
    email_pipeline/sender.py:_svarsheaders)."""
    text = str(varde or "").strip()
    if text.startswith("<") and text.endswith(">") and "@" in text and len(text) <= 998 and " " not in text:
        return text
    return None
