# Testläget: testkunden kör med sina egna data, men inget skickas

Antons beställning 2026-12-03 (`docs/crm/bestallningar/steg-7-testlage-backend.md`):
en kund som väljer Testkund i onboardingen kan testa utfallen av körningar med
sina data, men inget skickas, inga riktiga kopplingar görs och taket är tio
körningar per dygn. Läget lyfts när kunden startar provperioden (två månader)
eller när en plattformsadmin undantar kunden.

Backenden: `snajp-support/app/testlage.py` (den centrala funktionen; varje
spärr frågar den), `snajp-support/app/api/testlage_api.py` (vägarna).
Webben: `lib/snajp/testlage.ts` (typer, felkoder, validering),
`lib/actions/testlage.ts` (serveråtgärden), `app/api/snajp-support/testlage/route.ts`
(läsvägen). Migration: `db/migrations/20261203120000_172_testkund_startar_provperioden.sql`.
Invariant: `tests/invariants/test_inv_testlage_001.py` (INV-TESTLAGE-001).

Radnumren nedan gäller arbetsträdet 2026-12-03, efter ändringen. En annan byggare flyttar samtidigt webbens rutter: radnummer i `app/` kan ha flyttat.

---

## 1. Vad som fanns, och var spärren sitter

### 1.1 Vem som är testkund

- Onboardingens kryssruta (`lib/actions/onboarding.ts:92`, `:492`) ger arbetsytan en
  egen tenant `testkund-<8>` (`lib/snajp/testtenant.ts:62`, migration 040,
  `link_test_tenant`), sätter `is_demo` och skriver "Organisationsnummer: —
  (TESTARBETSYTA …)" i affärskontexten (`lib/actions/onboarding.ts:349`).
- `is_test` i agenterna och leadsjobben är en enskild testkörning (adminens
  körningar, kundbesök, provkörningar). Det är något annat och blandas inte ihop
  med testläget. Testläget räknar provkörningarna (`is_test`) mot taket.

**Regeln (`app/testlage.py:lage`)**: testläge = slug börjar med `testkund-` OCH
varken `provperiod_start` eller `undantag` står under nyckeln `testlage` i kundens
leads-inställningar (`agent_configs.settings`, agent_type `leads`). Går
inställningarna inte att läsa gäller testläget (fail closed).

**Den delade testkunden (slug exakt `testkund`, utan bindestreck).** Faller
kopplingen av en ny testarbetsyta tar onboardingen en reservväg och kopplar den till
den gamla delade kunden `testkund` (`lib/actions/onboarding.ts`, migration 038), med
inkorg och kunskapsbas gemensamma med alla andra på reserven. Den kunden är **alltid i
testläge och kan aldrig lyftas** (`testlage.ar_delad_testkund`): läget svarar
`testlage: true, testkund: true`, ett sparat lyft räknas inte, och både
provperiodsstarten och undantaget svarar 409 `delad_testkund` (§ 2.4). Arbetsytan
behöver först en egen kund (`testkund-<8>`); det är en flytt som Snajp gör.
`ar_testkund_slug` tar både `testkund-…` och `testkund`, så den delade kunden går
aldrig den snabba vägen för vanliga kunder och minns aldrig som en sådan. Webben har
samma regel i `lib/snajp/testlage.ts` (`arTestkundSlug`, `arDeladTestkund`), och
serveråtgärden svarar med samma besked utan att anropa backenden.

**Vad det kostar en vanlig kund (granskningen 2026-12-03).** Funktionen tar emot
kundens slug när anroparen har den: nyckelns uppslag bär den
(`validate_api_key` → `tenant_slug`, `app/api/deps.py:require_api_key`), och
`list_tenants` bär den. Med en känd slug som inte börjar på `testkund-` rör
funktionen aldrig databasen. Utan slug (schemaläggaren, kanalleveransen, webhook-
jobbet m.fl.) slås kunden upp en gång per process och lager och minns sedan
(`testlage._vanliga`; en kunds slug ändras aldrig). En testkund med känd slug kostar
en läsning: bara nyckeln `testlage` (`storage.las_agent_installning`). Går
kundraden inte att läsa (bara utan slug) kastar funktionen vidare; varje väg där en
vanlig kund annars hade fått 500 fångar det: supportsvaret (`SandningsFel`, 502),
kanalleveransen (`KanalFel`), provmejlet (503), kanalens webhook (503), agentens
verktyg (simuleras), CRM-synken och integrationshändelserna (hoppar över, som vid
andra läsfel där), autopilotens läge (fångas av körningslistan).

**Lagringen, utan migration.** Nyckeln skrivs bara med en riktad skrivning
(`storage.satt_agent_installning`: `settings || jsonb_build_object(...)` i Postgres,
motsvarande i minneslagret). `set_agent_settings` skriver ALDRIG nyckeln: den tas bort
ur det som skrivs och det sparade står kvar, i samma sats
(`storage.base.RIKTADE_INSTALLNINGAR`). En kunds `PUT /api/leads/config` (eller någon
annan sparning av en gammal kopia) kan därför inte återinföra ett borttaget
undantag eller ta bort ett lyft.

### 1.2 Sändvägar (inget skickas)

| Väg | Lägsta lager, spärr | Ändpunkt, spärr |
|---|---|---|
| Iris första mejl, uppföljningar, kampanjer, autopiloten, utskick ur listor (allt i `send_queue`) | `app/leads/scheduler.py:616` (`_process_due_item`): posten går till `awaiting_review` med regel `testlage`, godkännandet följer inte med | — (kön och schemaläggaren har ingen ändpunkt) |
| Mötets logistik i en lead-tråd (bekräftelse med kalenderfil, Iris tidsförslag; planen 2026-12-04, del E) | Samma kö och samma spärr som raden ovan (`app/leads/scheduler.py`, `_process_due_item`): utkastet köas med `force_review` och mötesdata, och testläget, spegelmarkören, avregistreringen, Kontakta inte och begränsad behandling stoppar det som andra utskick. Mötet blir bekräftat först när mejlet gått ut, så ett stoppat utkast bekräftar ingenting | Samma ändpunkter som raden ovan |
| Godkänn och skicka, Skicka nu, massgodkännande, kampanjutskick, konversationens Skicka | `app/leads/scheduler.py:942` (`skicka_godkant`): 403 `testlage` innan något läses | `app/api/leads.py:2376` (approve), `:2462` (skicka-nu), `:2189`, `:2207` (körningens utkast), `app/api/leads_kampanjer.py:258`, `:270`, `app/api/leads_konversationer.py:327` |
| **Provmejl** (utkastet till en adress kunden anger, bland annat signaturens e-post, som kan vara någon annans): **spärrat i testläge** | `app/leads/provmejl.py:133` (`skicka_provmejl`) | `app/api/leads.py:2493` |
| Supportsvar per mejl, godkända och automatiska | `app/email_pipeline/sender.py:149` (`skicka_supportsvar`): `TestlageSparr` (ett `SandningsFel`), så att autosvaret i `email_pipeline/processor.py:835` blir ett utkast i granskningskön | `app/api/drafts.py:24` (approve), och `:73` översätter `TestlageSparr` till samma 403 |
| Meddelanden i en extern kanal (Slack, Teams, Messenger, WhatsApp) | `app/kanaler/leverans.py:35` (`leverera`): `KanalFel` | (kanalerna går inte att koppla, se 1.3) |
| Svar i kanalen på ett inkommande meddelande (`app/kanaler/mottagning.py:75`) | Nås bara genom den spärrade webhooken (1.3) | `app/api/kanaler.py:251` |
| Agentens skrivande verktyg mot kundens integrationer (HTTP och MCP) | `app/integrationer/katalog.py:135` (`bygg_katalog`): simuleras i testläge, samma väg som testchattens `is_test`, också för en integration skapad före testläget. MCP-serverns verktygslista hämtas ändå, och läsande anrop går (1.7) | — |

Mejl till kunden själv går som vanligt: provperiodens påminnelser
(`app/jobs/trial_paminnare.py:88`), notiser och inloggning (webben). Mejl till
Snajp (`app/notifications/prioriterat_mejl.py`) går som vanligt.

**Notiserna till arbetsytans egna användare går också i testläge**
(`app/notifications/kundnotis.py`, migration 176, planen 2026-12-04 del B): de
går bara till arbetsytans medlemmar efter deras egen inställning under
Inställningar › Notiser, inte till någon utomstående, och har sitt eget tak (ett
mejl per händelse och objekt, högst fem i timmen). Spegelmarkören stoppar dem
däremot: från development går inga notiser, eftersom användarna där är
produktionens riktiga kunder (`spegel_info`).

**Utkast skapas och visas som vanligt.** Körningar, research, Skapa utkast, Skriv
om, uppföljningar som kunden skapar, kampanjer och listutkast fungerar. Det som
köas hålls i kön med skälet `testlage` (svenska och engelska i `send_guard_skal`
och `send_guard_skal_en`) och syns i granskningskön.

### 1.3 Kopplingsvägar (inga riktiga kopplingar)

| Väg | Spärr |
|---|---|
| Koppla brevlåda (IMAP; Gmail, Outlook, iCloud genom samma väg) | `app/api/inbox.py:267` |
| Synka brevlådan nu | `app/api/inbox.py:382` |
| Ta emot inkommande mejl (API-ingest) | `app/api/inbox.py:465` |
| Den periodiska hämtningen av brevlådor | `app/email_pipeline/poller.py:340` (hoppar över kunden; okänt läge = ingen hämtning; sluggen ur `list_tenants`) |
| Kanaler: skapa, ändra, prova | `app/api/kanaler.py:123`, `:155`, `:193` |
| Kanalernas inkommande webhook (verifiering och meddelanden) | `app/api/kanaler.py:234` (`_kraev_ej_testlage_webhook`, 503 när läget inte går att läsa), anropad i `:251` och `:262` |
| Integrationer (HTTP mot kundens system): skapa, ändra, prova | `app/api/integrationer.py:134`, `:158`, `:262` |
| Integrationernas händelser ut | `app/integrationer/handelser.py:189` |
| Leads-synken till kundens CRM (HubSpot, Pipedrive) | `app/leads/crm_synk.py:127` |
| API-nyckel till det publika CRM-API:t | `app/api/crm.py:46` |
| CRM-API:ts webhooks: skapa, ändra, ping, skicka om | `app/api/crm_v1.py:832`, `:857`, `:878`, `:897` |
| CRM-API:ts anslutningar (eget CRM som källa): skapa, ändra | `app/api/crm_v1.py:953`, `:981` |
| CRM-API:ts synk: starta körning, satser, slutför, en-anrops-synk | `app/api/crm_v1.py:1095`, `:1149`, `:1154`, `:1161`, `:1195`, `:1203` |
| CRM-API:ts webhookleveranser (utgående anrop) | `app/crm/webhooks.py:289` (`leverera_for_kund`): i testläge stoppas varje leverans som tas (status `misslyckad`, skälet `testlage.WEBHOOK_SKAL` i leveransloggen). När läget lyfts stoppas de som väntar (`webhooks.stoppa_vantande`, anropad FÖRE lyftet sparas; går det inte lyfts inte läget). Inget från testläget går alltså ut av sig självt; Skicka om är det nya ja:et. |
| Egen sändningsdomän (Resend): registrera, verifiera | `app/api/sending_domains_api.py:12`, `:19` |
| Chattwidgeten på kundens sajt och kundens chattlänkar | `app/api/chat.py:453` |
| Kalenderkopplingen mot Microsoft 365 och Google (planen 2026-12-04, del F): starta kopplingen och återanropet | `app/api/kalenderkoppling.py` (`Depends(testlage.sparr)` på `/api/kalender/kopplingar/{leverantör}/start` och `/aterkomst`). Ytan Inställningar › Kalender är låst med förklaring. Frånkopplingen har ingen spärr: den minskar alltid åtkomsten |
| Kalenderinbjudan, flytt och avbokning i värdens kalender (del F steg 7) | `app/kalender/utskick.py` (`behandla_kon`): posten i `kalender_utskick` stoppas med regeln `testlage` och går inte ut när läget lyfts (en ny bekräftelse krävs). Spegelmarkören stoppar likadant (regeln `spegel`) |
| Spårad webbplatslänk (tillägget `webblank`): spara adressen, provlänken | `app/api/leads.py` (`webblank_grind`, i `put_leads_erbjudanden` och `post_leads_webblank_prov`; att ta bort adressen går alltid) |

**CRM-API:ts ordning.** Spärren ligger sist i `crm_v1.kraev(omfång, testlage=True)`
(`app/api/crm_v1.py:102`), efter nyckeln, omfånget, tillägget och taket. En vanlig
kund får samma svar i samma ordning som förut, och en testkund utan CRM-tillägget
får `addon_missing` före `testlage`.

**Testchatten och widgeten.** Båda når `POST /api/chat` med kundens nyckel. Testchatten
inne i appen går genom `app/api/snajp-support/testchatt/route.ts` → `proxyAsTenant`,
som sätter `X-Snajp-User` ur sessionen. Widgeten och chattlänkarna går genom den
anonyma `app/api/snajp-support/chat/route.ts`, utan användare (med
`X-Snajp-Klient-Ip`). Spärren prövar därför på `X-Snajp-User`: utan inloggad
användare svarar chatten 403 `testlage` i testläge, med svarar den som vanligt mot
kundens egen kunskapsbas. Spärren står före taken: med nyckelns slug kostar den en
vanlig kund ingen läsning, och en testkunds widgetfråga äter då inte av taken eller
budgeten.

Kvittomejlen (`app/kvitton/mejl.py`) kopplas per miljö (`KVITTO_MEJL_*`), inte av
kunden, och berörs inte.

### 1.4 Körningsstarter (taket)

| Start | Räknas | Var |
|---|---|---|
| Iris-körning, också provkörning (`POST /api/leads/runs/batch`, alla scope) | Ja | `app/api/leads.py:4206` (`testlage.forbered_start`; platsen släpps om något faller innan körningen ligger i kön, också själva köandet) |
| Listbygge (`POST /api/leads/listor`) | Ja | `app/api/leads.py:4962` (platsen släpps på samma sätt) |
| Fortsätt en körning (`/korningar/{id}/fortsatt`), en vilande körning som letar vidare | Nej (samma beställning) | — |
| Autopiloten | Startar inget i testläge | `app/leads/autopilot.py:114`, läget `testlage` i `:214` |
| Skapa utkast, research av ett enskilt bolag, Processa om (leads) | Nej | — |

Dagstaket för Iris-leads (`app/leads/dagstak.py`, 50 per dygn) gäller som förut
ovanpå testlägets tak.

**Timtaket per användare (2026-12-03).** En testkund är en demoarbetsyta (`is_demo`), och webben skickar
då `X-Snajp-Demo`, som sänker användarens timtak till 20 LLM-anrop (`rate_limit_db.DEMO_USER_HOURLY_LLM_CALLS`).
Det slog till efter ungefär fyra svar, före testlägets egna tak. I `app/api/chat.py` och `app/api/triage.py`
får en kund i testläge därför användarens vanliga timtak (120). En vanlig demoarbetsyta behåller 20. Test:
`test_testkunden_far_inte_demoarbetsytans_sankta_timtak`.

**Supportärenden: ett eget tak (Anton 2026-12-03).** "Pröva agenten med 10
körningar/supportärenden per dygn, utan utskick eller kopplingar." Högst 10
supportärenden per svensk kalenderdag, räknade för sig: en kund med båda agenterna
kan göra 10 körningar OCH pröva 10 supportärenden samma dygn. Samma mekanism som
körningarna (en plats i liggaren, scope `testlage_arende`, id
`testlage-arende:<kund>:<datum>:<n>`). Och högst **5 meddelanden från kunden per
ärende** ("begränsa varje ärende till 5 meddelanden också för att kunder inte ska
kunna utnyttja en enda lång konversation"): agentens svar räknas inte. Meddelandena
räknas i liggaren (scope `testlage_meddelande`, id
`testlage-medd:<kund>:<samtalets avtryck>:<1..5>`), utan ny tabell: varje id är
primärnyckeln, så samtidiga meddelanden kan inte gå över gränsen. Att räkna ur de
lagrade konversationsmeddelandena hade inte varit atomärt (de skrivs av agenten i
bakgrunden, efter att anropet svarat).

| Ärende | Var platsen bokas | Ett ärende | Ett meddelande |
|---|---|---|---|
| Testchatten (ett nytt samtal = en ny sessionsadress, `customer_email`) | `app/api/chat.py:556` (`testlage.boka_supportmeddelande`), efter alla andra avvisningar och före jobbet skapas; platserna släpps om mottagningen faller (`:574`) eller anropet är en dubblett (`:570`) | Samtalets första meddelande, en gång (markör `testlage-samtal:<kund>:<avtryck>`, utan datum) | Varje meddelande från kunden |
| Testmejl (`POST /api/inbox/mock`) | `app/api/inbox.py:102` (`testlage.boka_plats`): alla platser bokas FÖRE inkorgen rörs, högst det begärda `antal` (3 per tryck om inget anges, `testlage.TESTMEJL_PER_TRYCK`) och högst det som är kvar. Inget kvar: 429 och inkorgen orörd (`:107`). Efter inläsningen `:155` (`registrera_ny_mejlarende`): markören och meddelande 1; en plats som inte blev ett mejl släpps. `ingested` säger hur många som lästes in | Varje inläst testmejl | Inläsningen är meddelande 1 |
| En körning av supportagenten på ett mejl från appen (`POST /api/inbox/{id}/processa-om`) | `app/api/inbox.py:746` (`boka_supportmeddelande`, nyckeln `mejl:<id>`); släpps om körningen faller (`:759`) | Bara om mejlet inte redan räknats som ett ärende (ett inläst testmejl kostar ingen ny plats) | Varje körning; den sjätte på samma mejl svarar 429 |

Vad som inte räknas, och varför:
- **Chattwidgeten och chattlänkarna**: svarar inte alls i testläge (1.3).
- **Ett anrop utan `customer_email`** i chatten är ett nytt ärende varje gång (ingen
  nyckel att känna igen samtalet på): det kostar en plats, aldrig mindre.
- **Hjälpchatten** (Snajps egen, kunden `snajp-hjalp`) är inte kundens supportagent.
- **Mejl i den riktiga inkorgen**: kan inte tas emot i testläge (1.3).
- **`POST /api/triage`** går med webbens interna nyckel mot demokunden, inte mot
  kundens: den rör aldrig en testkunds ärenden.
- **Personalens svar och övertagande** (`/api/chattar/.../svar`, `takeover`): inte
  kundens meddelanden.

**Ordningen i `testlage.boka_arende` (granskningen 2026-12-03).** (1) Står samtalets
markör redan som klar är meddelandet ett följdmeddelande och kostar ingen plats,
vilket dygn det än är. (2) Annars bokas en ärendeplats först: 429 om ingen finns.
(3) Sist markören; hann ett samtidigt anrop med samma samtal ta den släpps platsen och
meddelandet är ett följdmeddelande. En markör skrivs alltså bara när en plats bokats:
samtidiga första meddelanden när platserna är slut går aldrig igenom, och ett
samtals-id som aldrig bokade en plats räknas aldrig som en fortsättning.

Ett samtal som fortsätter ett senare dygn kostar ingen ny plats, och får 429 bara när
dess fem meddelanden är slut. Ett meddelande med ett nytt samtals-id är ett nytt
ärende och bokar en plats. Ett jobb som tagits emot men faller senare i bakgrunden
behåller sin plats.

### 1.5 Export och kopiering

| Väg | Spärr |
|---|---|
| Kvittonas CSV (`GET /api/kvitton/export.csv`) | `app/api/kvitton.py:653` |
| Adminens Kopiera eller flytta till kund, från en kund i testläge | `app/api/admin_listor.py:66` |
| Leadslistornas och säljlistans CSV | **Byggs i webbläsaren** av rader som redan är hämtade (`components/leads/LeadslistorView.tsx:533`, `components/leads/Saljlista.tsx:469`, `components/crm/app/iris/Saljlista.tsx:269`, `lib/crm/iris/listor.ts:418`). Backenden kan inte spärra dem. **Gränssnittet ska dölja eller låsa knappen när `testlage` är sant** (§ 2.6). |

### 1.6 Ställen som särbehandlar prefixet `testkund-`

Sluggen står kvar efter ett lyft. Varje ställe är prövat:

| Ställe | Vad det gör | Valet |
|---|---|---|
| `snajp-support/app/api/inbox.py` (`_visar_test_i_arenden`) | Testmejl visas under Ärenden | **Frågar nu `testlage.ar_testkund_slug`** (också den delade `testkund`). Ingen läsning av läget, bara sluggen. Det är en visning av kundens egna testmejl, inte ett läge; efter lyftet ska de testmejl kunden redan har synas där de syntes. |
| `snajp-support/app/api/keys.py:61` | Nordlys exempelbas vid tenantens skapande (`exempel_kb`) | **Prefixet står kvar.** Gäller bara när tenanten skapas, och då är den alltid i testläge. |
| `snajp-support/app/scripts/seed_kb.py:82` | Docstring om samma sak | Oförändrad. |
| `snajp-support/app/tenants/konvertera.py:58`, `:60` | Konvertera testkund → kund (admin, envägs) | **Prefixet står kvar.** Det avgör varifrån data får flyttas, inte vad kunden får göra. En kund som startat provperioden har inget att konvertera; adminen kan fortfarande göra det. |
| `snajp-support/app/api/admin_flytt.py` | Nämnd i beställningen, men särbehandlar `is_test` och `origin`, inte prefixet | Oförändrad. |
| `db/migrations/20261125140000_159_kb_exempel_rensas.sql` | Engångsrensning | Oförändrad. |
| `snajp-support/app/api/admin.py:36` (`GET /api/admin/tenants`) | — | **Nytt fält `testlage`** per rad, ur den centrala funktionen, så att adminytan kan sluta läsa prefixet. Radens slug följer med: en vanlig kund läses inte alls, en testkund med en läsning. |
| `lib/admin/statistik.ts:48` (`testkund-` räknas aldrig som kund) | Webben | **Ska fråga `testlage`-fältet.** En kund som startat provperioden är en riktig provkund. Rörs inte här (webbens filer flyttas av en annan byggare). |
| `lib/crm/adminpaket.ts:53` (`arTestkund`), `app/admin/paket/page.tsx:33` (under ruttflytten i `app/gamla/admin/paket/page.tsx`) | Testkunderna står inte i paketlistan | **Ska fråga `testlage`-fältet**: en lyft kund behöver ett paket. Rörs inte här. |
| `lib/crm/adminkunder.ts:91` (`arTestyta` ur `lib/admin/statistik.ts`, provperiodslistan; också `:108`, `:124`) | En testyta står inte bland provperioderna | **Ska fråga `testlage`-fältet**: en lyft kund ska stå i provperiodslistan. Rörs inte här. |
| `lib/admin/halsa.ts:82` | Testytan bedöms som test i hälsan | **Ska fråga `testlage`-fältet.** Rörs inte här. |
| `app/admin/kunder/[id]/page.tsx:145`, `:150` (under ruttflytten i `app/gamla/admin/kunder/[id]/page.tsx`) | Konverteringspanelen och målkundlistan | Panelen kan stå kvar på prefixet (se konvertera ovan). Kundsidan ska visa läget ur `GET /api/admin/tenants/{id}/testlage` (§ 2.3). |
| `lib/tenants/index.ts:34`, `lib/snajp/kopplingsvag.ts:14`, `lib/snajp/testtenant.ts:62`, `lib/actions/onboarding.ts` | Tenantens konfiguration och onboardingens kopplingsväg | **Prefixet står kvar.** De avgör vilken tenant arbetsytan har, inte vad den får göra. |

### 1.7 Luckor jag känner till

- **Läsande verktyg mot en integration som fanns före testläget.** Agentens
  skrivande anrop simuleras (1.2), men ett läsande anrop (GET) mot en sådan
  integration går fortfarande. En ny integration går inte att skapa i testläge.
- **MCP-serverns verktyg listas också i testläge.** `bygg_katalog` hämtar en
  MCP-integrations verktygslista från servern (`mcp_klient.lista_verktyg_cachat`) även
  för en kund i testläge; skrivande verktyg simuleras och läsande anrop går. Det gäller
  bara en MCP-integration som skapades innan testläget fanns.
- **Adminens kundlista läser en testkund i taget.** `agent_configs` har ingen
  läspolicy utan kundkontext (migration 029 tar inte med tabellen), så alla
  testkunders läge går inte att läsa i EN fråga utan en migration. Listan läser
  därför en gång per testkund (förut två), och vanliga kunder inte alls.
- **En CRM-webhookleverans med ett omförsök schemalagt efter lyftet** och tagen
  först då: den väntade inte när läget lyftes och stoppas därför inte. Det kräver en
  leverans som misslyckades innan testläget fanns.
- **CSV i webbläsaren** (1.5): bara gränssnittet kan låsa den.

---

## 2. Kontraktet till webben

Alla fel bär en stabil kod och text på båda språken. Leads- och kundvägarna har
formen `{"detail": {"kod", "code", "message" (sv), "message_en", "meddelande" (sv), …}}`.
CRM-API:t (`/api/crm/v1`) har sin egen form: `{"detail": {"code", "kod", "message" (en), "meddelande" (sv)}}`.
Läs koden med `testlageKod(detail)` i `lib/snajp/testlage.ts`, som tar båda.

### 2.1 Läs läget (kunden)

`GET /api/snajp-support/testlage` (webben, sessionens arbetsyta) →
backendens `GET /api/testlage` (kundens nyckel).

Svar 200, typen `Testlage` i `lib/snajp/testlage.ts`:

| Fält | Typ | Betydelse |
|---|---|---|
| `testlage` | bool | Sant: inget skickas, inga kopplingar, taket gäller. Det enda fält en spärr i gränssnittet ska läsa. |
| `testkund` | bool | Arbetsytan skapades som testkund (`testkund-`), också efter ett lyft. |
| `lyft` | `"provperiod"` \| `"undantag"` \| null | Varför läget är lyft; null i testläge och för vanliga kunder. |
| `provperiod_start` | ISO-tid \| null | När kunden startade provperioden. |
| `provperiod_slut` | `ÅÅÅÅ-MM-DD` \| null | Provperiodens sista dag (två kalendermånader från startdagen, svensk tid). |
| `undantag` | bool | En plattformsadmin har undantagit kunden. |
| `korningar_per_dygn` | int | 10. |
| `korningar_kvar_idag` | int \| null | Körningar kvar i dag; null utanför testläge. |
| `arenden_per_dygn` | int | 10. Supportärenden per dygn, ett eget tak bredvid körningarnas. |
| `arenden_kvar_idag` | int \| null | Supportärenden kvar i dag; null utanför testläge. |
| `max_meddelanden_per_arende` | int | 5. Meddelanden från kunden per supportärende i testläge. |
| `nollstalls` | ISO-tid \| null | När taket nollställs (nästa midnatt svensk tid, i UTC); null utanför testläge. |
| `max_leads_per_korning` | int | 5. |
| `max_rader_per_lista` | int | 25. |

Svaret bär aldrig webbplatsbedömningen. Fel: 401 utan nyckel, och webbens vanliga
tenantfel (409 `ej_aktiverad` m.fl.) från `proxyAsTenant`.

### 2.2 Starta provperioden (kunden, ägaren)

Serveråtgärden `startaProvperiod(input)` i `lib/actions/testlage.ts`. Ingen HTTP-väg
för kunden: backendens väg ligger bakom master-nyckeln.

Indata (`ProvperiodInput`):

```ts
{ orgnr: string; faktureringsadress: { gata: string; postnummer: string; ort: string } }
```

Svar:

```ts
{ success: true; testlage: Testlage; provperiodSlut: string | null }
| { success: false; error: string /* sv */; errorEn: string }
```

Felen (`error` / `errorEn`):

| Fall | Svenska | Engelska |
|---|---|---|
| Ingen session | Du måste vara inloggad. | You need to be signed in. |
| Inte ägare | Bara arbetsytans ägare kan starta provperioden. | Only the owner of the workspace can start the trial. |
| Inte en testarbetsyta | Arbetsytan är inte en testarbetsyta. | The workspace is not a test workspace. |
| Den delade testkunden (slug `testkund`, § 1.1) | Arbetsytan använder den delade testkunden och kan inte lyftas ur testläget. Den behöver först en egen kund: kontakta Snajp, så flyttar vi den. | The workspace uses the shared test customer and cannot leave test mode. It first needs its own customer: contact Snajp and we will move it. |
| Orgnr | Samma text som onboardingen (`orgnrFel`, svenska) | Check the organisation number. It has ten digits, for example 556824-9022. |
| Adress saknas | Fyll i faktureringsadressen. Dit går fakturan efter gratisperioden. | Fill in the billing address. The invoice goes there after the free period. |
| Postnummer | Postnumret ska ha fem siffror. | The postcode has five digits. |
| Backenden eller databasen | Provperioden gick inte att starta just nu. Försök igen om en stund. Det du fyllt i ligger kvar. | The trial could not be started right now. Try again in a moment. What you filled in is kept. |

Vad som händer, i ordning (åtgärden går att göra om efter ett fel):
1. Kundregistret får orgnr och faktureringsadress, affärskontextens
   testmärkning byts mot det riktiga numret och adressen läggs till.
2. Backenden lyfter testläget (`POST /api/admin/tenants/{tenant_id}/testlage/provperiod`,
   kroppen `{"user_id": "<den inloggades id>"}`). Väntande CRM-webhookleveranser från
   testläget stoppas först. Den inloggades användar-id (aldrig namn eller adress)
   sparas i läget (`provperiod_av`), i plattformsloggen (`source` =
   `testlage.provperiod`, `detail.user_id`) och i plattformsärendet. Mejlet till
   Snajp bär bara ärendets nummer och länken. En provperiod som redan startat
   startas inte om.
3. Arbetsytan får `trial_slut` = provperiodens slut och `is_demo` = false
   (migration 172, `starta_provperiod_for_testarbetsyta`).

Allt i arbetsytan står kvar: profil, kunskapsbas, körningar, leads och utkast.
**Utkast som skrevs under testläget går inte ut av sig själva**: de står i
granskningskön med regeln `testlage_fore_lyft` (2.5) och kräver ett nytt Godkänn och
skicka. Efter ett lyckat svar: läs om läget (2.1) och dölj testlägets banner.

### 2.3 Adminens läsning och undantag

Alla tre ligger under `/api/admin` (master-nyckeln, åtkomstloggen med adminens id
ur `X-Snajp-Admin`), och nås från webbens adminyta med `proxyWithApiKey(…, SNAJP_MASTER_API_KEY)`
som resten av adminens anrop.

| Metod och väg | Kropp | Svar 200 | Fel |
|---|---|---|---|
| `GET /api/admin/tenants/{tenant_id}/testlage` | — | Samma fält som 2.1 | 403 utan master-nyckel, 404 `kund_saknas` (okänd eller felformad kund) |
| `PUT /api/admin/tenants/{tenant_id}/testlage` | `{"undantag": true \| false}` | Fälten i 2.1 och `andrat` (bool: läget ändrades av anropet) | 403, 404 `kund_saknas`, 409 `inte_testkund` eller `delad_testkund`, 422 felaktig kropp (FastAPI:s valideringsfel, `detail` är en lista utan kod) |
| `POST /api/admin/tenants/{tenant_id}/testlage/provperiod` | `{"user_id": "<uuid>"}` (frivillig; annat än ett uuid sparas som null) | `startad` (bool, nu i det här anropet), `provperiod_start`, `provperiod_slut` och fälten i 2.1 | 403, 404 `kund_saknas`, 409 `inte_testkund` eller `delad_testkund` |

Felen `kund_saknas`, `inte_testkund` och `delad_testkund` har formen
`{"detail": {"kod", "code", "message" (sv), "message_en", "meddelande" (sv)}}`.
403 utan master-nyckel är `{"detail": "Kräver master-nyckel."}`, en sträng som i
resten av adminvägarna.

Undantaget skrivs också som en händelse i plattformsloggen (`source` =
`admin.testlage`, `detail.undantag`, `detail.admin_user_id`). Att ta tillbaka
undantaget återinför testläget, om kunden inte startat provperioden.

`GET /api/admin/tenants` bär nu `testlage` (bool) per kund. Adminytan ska läsa det
fältet, inte prefixet (1.6).

### 2.4 Felkoderna

| Kod | Status | Svenska | Engelska | När |
|---|---|---|---|---|
| `testlage` | 403 | Arbetsytan är i testläge. Där skickas inget och inga riktiga kopplingar görs. Starta provperioden för att testa alla funktioner i två månader. | The workspace is in test mode. Nothing is sent and no real connections are made. Start the trial to try every feature for two months. | Godkänn, skicka, provmejl, koppla, synka, ta emot, export, CRM-API:ts webhooks, anslutningar och synk, widgeten (§ 1.2, 1.3, 1.5) |
| `testlage_dagstak` (`tak` = `"korningar"`) | 429 | I testläge går det att göra 10 körningar per dygn, och dagens är gjorda. Taket nollställs vid midnatt. | In test mode you can make 10 runs per day, and today's are used. The limit resets at midnight. | Den elfte Iris-körningen eller det elfte listbygget i dag. |
| `testlage_dagstak` (`tak` = `"arenden"`) | 429 | I testläge går det att pröva 10 supportärenden per dygn, och dagens är gjorda. Taket nollställs vid midnatt. | In test mode you can try 10 support cases per day, and today's are used. The limit resets at midnight. | Det elfte supportärendet i dag: en ny testchatt, ett testmejl, en körning av supportagenten på ett mejl som inte räknats i dag. |
| `testlage_meddelanden` | 429 | I testläge kan ett supportärende ha högst 5 meddelanden. Starta ett nytt ärende, eller starta provperioden för att fortsätta utan gräns. | In test mode a support case can have at most 5 messages. Start a new case, or start the trial to continue without a limit. | Kundens sjätte meddelande i samma testchatt, eller den sjätte körningen av supportagenten på samma mejl. Extra fält: `max_meddelanden` (5). |
| `testlage_max` | 422 | I testläge kan en körning ge högst 5 leads. Beställ 5 eller färre, eller starta provperioden. (Lista: … en lista kan ha högst 25 rader …) | In test mode a run can give at most 5 leads. Order 5 or fewer, or start the trial. (List: … a list can have at most 25 rows …) | En Iris-beställning över 5 (`limit`) eller ett listbygge över 25 (`antal`). Extra fält: `grans`, `slag` (`iris` \| `lista`), `bestallt`. Ingen plats bokas. |
| `inte_testkund` | 409 | Kunden är inte en testkund. | The customer is not a test customer. | Adminens undantag eller provperiodsstart på en vanlig kund. |
| `kund_saknas` | 404 | Kunden finns inte. | The customer does not exist. | Adminens vägar i 2.3 med ett okänt eller felformat kund-id. |
| `delad_testkund` | 409 | Arbetsytan använder den delade testkunden och kan inte lyftas ur testläget. Den behöver först en egen kund: kontakta Snajp, så flyttar vi den. | The workspace uses the shared test customer and cannot leave test mode. It first needs its own customer: contact Snajp and we will move it. | Provperiodsstart eller undantag för den delade testkunden (slug exakt `testkund`, § 1.1). Serveråtgärden svarar med samma text (`error`/`errorEn`) utan att anropa backenden. |

Provmejlet (`POST /api/leads/provmejl`) är spärrat i testläge och svarar 403
`testlage`.

Båda formerna av `testlage_dagstak` bär fälten `tak` (`"korningar"` eller
`"arenden"`: vilket tak, läs det med `testlageTak(detail)` i `lib/snajp/testlage.ts`),
`per_dygn` (10), `kvar` (0) och `nollstalls` (ISO-tid, nästa midnatt svensk tid),
och rubriken `Retry-After` i sekunder. **Ändrat 2026-12-03:** `tak` var förut talet
10; talet står nu i `per_dygn`.

Texterna står i `detail.message`/`detail.meddelande` (svenska) och
`detail.message_en` (engelska; i CRM-API:t `detail.message`). Gränssnittet bör ha
egna texter per kod i `lib/i18n.tsx` och använda backendens text bara som reserv.

### 2.5 Köposternas skäl

En köpost som hålls av testläget har `status = "awaiting_review"` och i
`gate_checks`. Granskningskön `GET /api/leads/queue` bär posten i `items[]` med hela
köraden (`snajp-support/app/storage/postgres.py:list_review_queue`, `select q.*`),
alltså också `gate_checks`. I Postgres kommer `gate_checks` som en JSON-sträng (inget
jsonb-kodek är registrerat), i minneslagret som ett objekt: tolka strängen.

| `send_guard_regel` | `send_guard_skal` (sv) | `send_guard_skal_en` |
|---|---|---|
| `testlage` | Arbetsytan är i testläge: utkasten skapas och visas, men inget skickas. Starta provperioden för att skicka. | The workspace is in test mode: drafts are created and shown, but nothing is sent. Start the trial to send. |
| `testlage_fore_lyft` | Utkastet skrevs medan arbetsytan var i testläge och skickas inte av sig självt. Läs det och välj Godkänn och skicka om det ska gå ut. | The draft was written while the workspace was in test mode and is not sent automatically. Read it and choose Approve and send if it should go out. |

Autopilotens läge (`app/leads/autopilot.py:lage`, som körningslistan
`GET /api/leads/korningar` bär under `autopilot`) kan nu ha `utfall = "testlage"`: autopiloten startar inget hos en kund i
testläge.

### 2.6 Vad gränssnittet ska göra

- **Onboardingen, testlägets banner och körningsytan**: läs 2.1. Visa att inget
  skickas och inga kopplingar görs, körningar kvar i dag (`korningar_kvar_idag` av
  `korningar_per_dygn`, nollställs `nollstalls`), gränserna 5 och 25, och knappen
  Starta provperioden (2.2, bara för ägaren; övriga roller ser texten utan knappen).
- **Testchatten och ärendena**: visa supportärenden kvar i dag (`arenden_kvar_idag` av
  `arenden_per_dygn`) och att ett ärende har högst `max_meddelanden_per_arende`
  meddelanden; vid `testlage_meddelanden` erbjud Nytt samtal. Förhandsvisningens svar
  (`app/forhandsvisning/crm/svar/testlage.ts`, en annan byggares fil) behöver de tre
  nya fälten.
- **Körningsformuläret och listbeställningen**: begränsa antalet till
  `max_leads_per_korning` respektive `max_rader_per_lista` i testläge, och visa
  `testlage_dagstak` med tiden.
- **CSV-knapparna** i leadslistorna och säljlistan: dölj eller lås dem när
  `testlage` är sant (backenden kan inte spärra dem, 1.5). Kvittonas CSV svarar 403.
- **Provmejlet**: lås knappen i testläge (403 `testlage`).
- **Godkänn och skicka, Skicka nu, kopplingsytorna** (inkorgar, kanaler,
  integrationer, CRM-nycklar, webhooks, synk, sändningsdomän): lås dem i testläge
  och visa varför; svaret är annars 403 `testlage`.
- **Adminens kundsida**: läs 2.3 och visa läget och undantaget, med en knapp för
  att sätta och ta bort det.
- **Adminens listor** (statistik, paket, provperioder, hälsa): byt prefixet mot
  fältet `testlage` (1.6).
