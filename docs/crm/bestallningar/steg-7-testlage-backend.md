# Steg 7 B: testkundens läge i backenden

**Beställare:** Anton, 2026-12-03. Hans ord: "Om en kund väljer Testkund och inte riktig kund under
provperioden, så kan den endast testa utfallen av körningar med sina data, men inget skickas och inga
riktiga kopplingar av mejl och egna CRM görs, det dagliga taket är på 10 körningar. Detta behöver
kommuniceras enkelt men tydligt i onboardingen, bannern i demoläget och i körningar, med alternativet
för att registrera sig för provperioden och testa alla funktioner i 2 mån."

Orkestratörens förslag, som han godkände med "Bygg allting enligt dina förslag", står i § 2.

**Du är byggaren av backenden.** Du delegerar inte till egna agenter. Inga git-skrivningar. Ingen server.
Du får köra enskilda pytest-filer, en process i taget, aldrig hela sviten (orkestratören kör den).
En annan byggare flyttar samtidigt hela webbens rutter: du rör INGET under `app/` (utom nya filer under
`app/api/snajp-support/testlage/`), `components/` eller `proxy.ts`, och i `lib/` bara NYA filer
(`lib/actions/testlage.ts`, `lib/snajp/testlage.ts` med tester). Du rör inte
`snajp-support/app/agent/snajp_hjalp.py`, `docs/BESLUT.md` eller `docs/crm/STATUS-MIGRERING.md`.

## 1. Vad som finns i dag

- Onboardingen har en kryssruta som märker arbetsytan som testkund (`lib/actions/onboarding.ts`,
  `lib/snajp/testtenant.ts`, `lib/snajp/kopplingsvag.ts`). Den får en egen tenant `testkund-<8>`
  (migration 040).
- Sluggens prefix särbehandlas på några ställen (`api/inbox.py`, `api/keys.py`, `scripts/seed_kb.py`,
  `tenants/konvertera.py`, `api/admin_flytt.py`).
- `is_test` i agenterna är något annat (en enskild testkörning) och ska inte blandas ihop med det här.
- Dagstaket för Iris-leads finns (`app/leads/dagstak.py`, 50 per dygn) och bokas atomärt.
- Sändspärrar finns redan i flera lager (`sandlas` i `api/drafts.py` och `leads/scheduler.py`,
  `send_guard_*`, provperiodens spärr). Läs dem innan du bygger.
- Demoförfrågan (`app/demoforfragan.py`, `api/demoforfragningar.py`) visar mönstret för en notis till
  Snajp: ett plattformsärende och ett mejl utan personuppgifter.
- Provperioden är två månader och räknas i backenden (`api/crm_v1.py`, `app/crm/tillgang.py`).

Kartlägg först, skriv sedan `docs/crm/TESTLAGE.md` § 1 (vad du fann, med fil och rad), och bygg därefter.

## 2. Reglerna

Testläget gäller en tenant vars slug börjar med `testkund-`, tills det lyfts. Det lyfts på två sätt:
kunden startar provperioden (punkt 7), eller en plattformsadmin undantar kunden (punkt 8). Går läget inte
att avgöra för en sådan tenant gäller testläget (fail closed). En central funktion avgör det, i en egen
modul, och varje spärr nedan frågar den.

1. **Inget skickas.** Inget mejl eller meddelande går till någon utanför Snajp för kundens räkning:
   första mejl, uppföljningar, kampanjer, autopiloten, supportsvar per mejl, utskick ur listor. Utkast
   skapas och visas som vanligt. Ett försök att godkänna eller skicka svarar 403 med koden `testlage`.
   Spärren ska sitta i det lägsta gemensamma lagret för varje sändväg OCH i ändpunkten, så att ingen väg
   (kö, schemaläggare, autopilot, manuellt klick, massgodkännande) går förbi. Mejl till kunden själv
   (inloggning, notiser) går som vanligt.
2. **Inga riktiga kopplingar.** Att koppla en brevlåda (IMAP, SMTP, Gmail, Outlook), ett eget CRM eller
   en annan integration (HubSpot och övriga, synken, webhooks), att skapa en API-nyckel till det publika
   CRM-API:t, och att ta emot inkommande mejl svarar 403 `testlage`. Chattwidgeten på kundens egen sajt
   svarar inte för en tenant i testläge. Testchatten inne i appen fungerar mot kundens egen kunskapsbas.
   Ta reda på hur testchatten och den publika widgeten skiljs åt innan du spärrar.
3. **Högst 10 körningar per dygn.** Iris-körningar (också provkörningar) och listbyggen räknas, per
   kalenderdygn i svensk tid, bokat atomärt som dagstaket. Den elfte svarar 429 `testlage_dagstak` med
   när taket nollställs. Testchattens frågor räknas inte. En vilande körning som letar vidare räknas inte
   en gång till.
4. **Högst 5 leads per Iris-körning och högst 25 rader per listbygge.** En större beställning svarar 422
   `testlage_max` med gränsen. Regel 23 i `CLAUDE.md` (aldrig under beställt antal) gäller som vanligt.
5. **Export och kopiering är låsta.** CSV-exporter och listkopiering svarar 403 `testlage`. Allt syns på
   skärmen som för en vanlig kund.
6. **Läget går att läsa.** En ändpunkt (eller ett fält på en som skalet redan läser) ger:
   `testlage` (sant eller falskt), körningar kvar i dag och per dygn, när taket nollställs, och gränserna i
   punkt 4. Webben läser den genom en ny väg under `app/api/snajp-support/testlage/`.
7. **Starta provperioden.** Kunden (ägarrollen) lämnar organisationsnummer och faktureringsadress, samma
   validering som onboardingen. Då lyfts testläget i SAMMA arbetsyta med allt kvar (profil, kunskapsbas,
   körningar, leads, utkast), och provperioden räknas två månader från den dagen. Det sker direkt, utan
   godkännande, och Snajp får en notis (plattformsärende och mejl, som demoförfrågan). Sluggen får stå
   kvar: gå då igenom varje ställe som särbehandlar prefixet och avgör, ställe för ställe, om det ska
   fråga den centrala funktionen i stället. Redovisa varje ställe och vad du valde. Utkast som skapades
   under testläget får INTE gå ut av sig själva när läget lyfts: de ska kräva ett nytt godkännande.
   Arbetsytans uppgifter (orgnr, adress, märkningen) ligger i webbens databas: skriv serveråtgärden i
   `lib/actions/testlage.ts` med samma mönster som `lib/actions/onboarding.ts`.
8. **Undantaget.** En plattformsadmin kan undanta en testkund (Snajps egna testkunder), och ta tillbaka
   det. En ändpunkt under adminvägarna, loggad i adminloggen. Kundens sida i admin ska kunna läsa läget.
9. **Lagringen.** Helst utan migration (en befintlig inställningskolumn). Krävs en migration ska den vara
   additiv och idempotent, numrerad efter den senaste i `db/migrations/`, och körd två gånger i tanken:
   redovisa den tydligt.

## 3. Tester

- För varje spärrad väg: ett test där en tenant i testläge stoppas, och ett där en vanlig kund går
  igenom oförändrat. En vanlig kunds beteende får inte ändras någonstans.
- En invariant under `tests/invariants/` (roten) som fäller en ny sändväg som inte frågar testläget, om
  det går att uttrycka mekaniskt. Annars: lista sändvägarna i `docs/crm/TESTLAGE.md` med fil och rad.
- Taket: samtidiga bokningar går inte över 10. Dygnsskiftet i svensk tid.
- Uppgraderingen: läget lyfts, gamla utkast kräver nytt godkännande, provperiodens slut är rätt.
- Undantaget: sätts, tas bort, loggas, kräver plattformsadmin.

## 4. Kontraktet till webben

Skriv `docs/crm/TESTLAGE.md` § 2: varje ändpunkt med metod, väg, fält i svar och fel, och varje felkod
med dess betydelse på svenska och engelska. Nästa byggare bygger gränssnittet ur det dokumentet utan att
läsa din kod, så det måste vara fullständigt och stämma.

## 5. Regler som alltid gäller här

Hemligheter skrivs aldrig ut. `LLM_PROVIDER=deepseek` rörs inte. Webbplatsbedömningen är hemlig: inget
nytt svar får bära den. Kundens text når aldrig en kodande agent. Inga personuppgifter i mejlet till Snajp.

## 6. Rapporten

Avsluta med: (1) varje sändväg och kopplingsväg du fann och var spärren sitter, (2) varje ställe som
särbehandlar `testkund-` och vad du valde, (3) nya och ändrade filer, (4) testerna du körde och utfallet,
(5) vad du INTE kunnat verifiera, (6) frågor och osäkerheter. En lucka du redovisar är bättre än en du
döljer.
