# Plan: Kunskaps-API:t (/api/knowledge/v1)

2026-12-01. Beställt av Sebbe: när supportagenten sätts in hos en ny kund ska
den läsa in kundens verksamhet (webbplats, dokument, policyer) så att den
svarar brett och rätt från första dagen och sällan behöver lämna över.
Första kund och provfall: Livrustning. Bygget ska vara generellt och följa det
som redan finns: "bygg inte parallella system om något redan finns".

Beställningens sista del saknas (texten bröts mitt i "SVARSLOGIK I AGENTEN").
Planen bygger på det som kom fram. Fas 3 nedan är den del som berörs mest.

## 1. Vad som redan fanns

Det mesta fanns, i en annan form än beställningen beskriver:

| Beställt | Fanns redan |
|---|---|
| Läsa in en webbplats | `app/kb_skanning.py`: robots.txt, samma domän, sidtak, egen HTML-rensning, högst fyra modellanrop per skanning |
| Asynkront jobb med läge | `POST /api/kb/skanna` (202 + jobb), `ss_kb_skanningar`, en skanning i taget, fem per timme |
| Dokument | PDF till text med förhandsvisning (`POST /api/kb/extrahera`), textfiler i webben |
| Vektorsök med kundisolering | pgvector i `ss_knowledge_base`, hybrid med fulltext, RLS per kund |
| Företagsprofil | Affärskontexten (`agent_context_docs`, slag `product_marketing`), som supportagenten redan får med varje samtal |
| Kunskapsluckor | `agent_suggestions`: agenten föreslår en artikel när basen saknade svaret |
| Godkända svar | Två beslutsvägar som båda skapar en vanlig artikel |
| Start vid ny kund | Onboardingen startar skanningen (`lib/actions/onboarding.ts`) |
| Webhooks, idempotens, versionerat API | Bara i CRM-API:t (`/api/crm/v1`) |

Det som saknades helt: en versionerad yta, sitemap, källor som egen sak,
ändringsdetektering, hur OFTA en lucka kommer upp, och en markering för
verifierad kunskap.

## 2. Fyra regler som formar API:t

Beställningen krockade med fyra regler i kodbasen. Sebbe valde 2026-12-01 att
följa reglerna.

1. **Nyckeln avgör kunden.** Beställningen hade `/tenants/{tenantId}/...`. Här
   avgör API-nyckeln kunden på varje väg (`app/api/deps.py`), och ett kund-id i
   sökvägen finns bara på adminvägar med master-nyckel. API:t har därför ingen
   kund i sökvägen. Det är också det starkaste skyddet mot att en kund läser
   en annans kunskap: det finns inget id att byta.
2. **Inläsningen skriver utkast, aldrig artiklar** (INV-LEARN-001, Antons
   beslut 2026-11-18). En människa lägger till dem.
3. **Profilen är underlag, inte instruktion.** Beställningen ville ha den i
   systemprompten. Kundskriven och inläst text får aldrig stå i
   instruktionsposition (INV-SEC-009, INV-SEC-012): den går in i samtalet som
   användartext, inramad och kapad till 4 000 tecken.
4. **Löpande omläsning är tillägget `kb_autoingest`** (`lib/addons.ts`), och
   onboardingen ska "aldrig schemalägga en ny hämtning"
   (`docs/pilot_onboarding.md`).

Och ett val som inte var en krock: **pgvector behålls, Chroma tas inte in.**
Kunskapen ligger redan i Postgres med RLS, och kundisoleringen är då samma
mekanism som för all annan kunddata, med samma tester. En andra databas hade
krävt en egen isolering, egen backup och en synk mellan de två.

## 3. Fas 1: byggd i den här PR:en

Ett versionerat API som är en yta ovanpå det som finns. Ingen migration och
ingen ändring av hur agenten svarar.

| Väg | Gör |
|---|---|
| `GET /status` | Antal artiklar, väntande utkast och öppna luckor, senaste inläsningen, om profil finns |
| `POST /ingest` | Läser in kundens webbplats till utkast. 202 med `job_id`. Tar `Idempotency-Key`. En i taget per kund |
| `GET /jobs/{job_id}` | `queued`, `running`, `completed`, `failed`, med lästa sidor, spärrade sidor, sitemapadresser, utkast och fel |
| `GET /suggestions` | Utkasten som väntar |
| `POST /suggestions/decision` | Lägger till eller avvisar utkast |
| `GET /articles`, `POST /articles`, `DELETE /articles/{id}` | Artiklarna. `POST` är för text en människa skrivit: policy, prislista, FAQ |
| `GET /profile`, `PUT /profile` | Företagsprofilen, med hur mycket av den som når agenten |
| `GET /gaps` | Ämnen agenten saknade svar på, med dess föreslagna svar |
| `POST /answers` | Godtar det föreslagna svaret eller ersätter det med ett eget. Blir en artikel |
| `GET /openapi.json` | Specifikationen |

Formen är CRM-API:ts: engelska fältnamn, fel som
`{"detail": {"code", "message", "meddelande"}}`, 600 anrop per minut och kund.
Varje väg anropar samma kod som den interna ytan under `/api/kb`.

**Sitemapen läses först.** Skanningen hittade förut bara det som var länkat
från startsidan. Nu läggs sitemapens adresser (ur robots.txt eller
`/sitemap.xml`, högst 200 adresser ur tre filer) i samma kö och rankas på samma
sätt. Sidtaket och modelltaket är oförändrade, så kostnaden per inläsning är
densamma.

Nyckeln är kundens egen. Nycklar med omfång (`app/crm/nycklar.py`) når bara
CRM-API:t tills ett omfång för kunskapen finns.

## 4. Det beställda, punkt för punkt

| # | Beställt | Läge |
|---|---|---|
| 1 | Registrera källor (webb, dokument, text, FAQ) med sidtak, djup och sökvägar | **Fas 2.** I fas 1 finns inläsning av webbplats och artiklar skrivna av en människa. Ingen källa som egen sak |
| 2 | Starta inläsning, 202, idempotent | **Fas 1** |
| 3 | Jobbets läge och förlopp | **Fas 1**, utan fel per sida (fas 2) |
| 4 | Omläsning, schemalagd, bara ändrade sidor, borttagna sidor | **Fas 2**, och schemat är tillägget `kb_autoingest` |
| 5 | Lista och ta bort källor med deras kunskap | **Fas 2**. I fas 1 går artiklar att lista och ta bort en och en |
| 6 | Företagsprofil, genererad och redigerbar | **Fas 1** för läsa och skriva. Att generera den ur webbplatsen: **fas 3** |
| 7 | Kunskapsluckor efter frekvens | **Fas 1** utan frekvens. Frekvensen: **fas 3** |
| 8 | Godkända svar som verifierad kunskap med högsta prioritet | **Fas 1** för godkännandet. Verifierad och prioriterad: **fas 3** |
| 9 | Webhook när ett jobb är klart | **Fas 2** |
| 10 | Första inläsningen automatiskt vid ny kund | **Fanns** i onboardingen |

## 5. Fas 2: källor och omläsning (kräver migration)

- Tabellen `ss_kb_kallor`: slag, adress, sidtak, djup, tillåtna och uteslutna
  sökvägar, språk, senaste läge. RLS som övriga kunskapstabeller.
- Avtryck per sida (innehållets hash, ETag, Last-Modified), så att en omläsning
  bara skriver utkast för sidor som ändrats, och säger till när en sida som
  bär en artikel har försvunnit. En försvunnen sida tar ALDRIG bort en artikel
  av sig själv: den blir ett förslag om borttagning.
- `POST /sources`, `GET /sources`, `DELETE /sources/{id}`, `POST /refresh`.
- Fel per sida i jobbets svar.
- Händelserna `knowledge.ingest.completed` och `.failed` genom den befintliga
  webhookleveransen (`app/crm/webhooks.py`), som i dag står bakom CRM-tillägget.
- Ett eget omfång för nycklar (`kunskap:las`, `kunskap:skriv`).
- Inläsningen körs i dag i api-processen och dör med en deploy. Den bör gå
  genom den beständiga kön (`app/jobs/stream.py`) som chatten gör.
- Den schemalagda omläsningen byggs bakom `kb_autoingest`.

JavaScript-renderade sidor: skanningen kör med flit inget JavaScript, och
redovisar i stället sidor som kom tillbaka tomma. Livrustnings sajt är
förrenderad och berörs inte. Om en kund behöver det är ScrapeGraph-vägen som
leads använder (`app/leads/sidhamtning.py`, med kredittak) den som finns.

## 6. Fas 3: ändrar vad agenten svarar (kräver mätning)

Allt här ändrar agentens underlag eller svar och ska mätas mot evalsviten före
och efter (PR-mallens AI-påverkan).

- Uppdelning per rubrik i stället för per tecken, utan modell, och utkast som
  bär sin rubrikväg. Kräver ett beslut om artikeln eller biten är enheten.
- En markering för verifierad kunskap (ett svar en människa skrivit på en
  lucka) som sökningen rankar först.
- Frågelogg för luckor: varje fråga agenten inte kunde besvara sparas (utan
  personuppgifter) och grupperas, så att `GET /gaps` kan sortera på hur ofta.
- Källänk i svaret när det hjälper kunden. Sökningen lämnar redan
  `source_url`, men prompten bär bara `[KB-n]`.
- Profilen genererad ur webbplatsen som ett UTKAST som en människa godkänner.

Det här är den del av beställningen som bröts. Den behöver läsas i sin helhet
innan fas 3 planeras i detalj.

## 7. Prov mot Livrustning

Livrustnings kunskapsbas är handskriven 2026-09-19 och stämmer inte längre
(Täfteå, "säljer inte hjärtstartare"). Provet för fas 1:

1. `POST /ingest` med `https://livrustning.vercel.app` och Livrustnings nyckel i
   development. Sajten har en sitemap (`src/app/sitemap.ts`), så paketsidorna
   under `/kop-hjartstartare/` ska komma med.
2. Granska utkasten i `GET /suggestions`, lägg till de som stämmer.
3. Ta bort de gamla artiklarna som säger emot sajten.
4. Ställ de fem startfrågorna i widgeten.

Steg 1 kräver Livrustnings nyckel, som bara finns i Railway. **Provet är inte
kört.** API:t är prövat mot minneslagringen i testsviten.

**Ett hinder upptäcktes 2026-12-01:** förhandssajten har `Disallow: /` i
robots.txt (den ska inte indexeras förrän domänen är flyttad), och
inläsningen respekterar det. Genomsökningen mot `livrustning.vercel.app` läste
därför noll sidor och redovisade startsidan som spärrad. Det är rätt beteende.
För att provet ska gå behöver sajtens robots.txt släppa in just Snajps läsare
(robots-namnet `snajp-pilot-kb`, `ROBOTS_AGENT` i `app/kb_skanning.py`) medan
sökmotorerna fortsatt hålls ute, eller så körs provet när sajten öppnats för
indexering. Sajtens sitemap pekar dessutom på `www.livrustning.se`, inte på
förhandsadressen: på `livrustning.vercel.app` räknas de adresserna som en
annan domän och används inte. Där hittas sidorna i stället genom startsidans
meny, som förut.

## 8. Öppna frågor

- Resten av beställningen (avsnittet om svarslogik).
- Ska fas 2 gå före fas 3? Fas 2 gör inläsningen hållbar över tid, fas 3 gör
  svaren bättre. För en pilot med en sajt som sällan ändras väger fas 3 tyngre.
- Vem får nycklar med kunskapsomfång, och ska API:t stå bakom ett tillägg som
  CRM-API:t gör?
