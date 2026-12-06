# LinkedIn-inlägg via Apify: undersökning och underlag (P9, tillägg D)

Skriven 2026-12-06 av spår D. Underlag till Antons beslut om källan ska slås på.
Ingenting är provat mot Apify eller LinkedIn: inget konto, ingen nyckel (huvudmappens
`.env.deploy` har ingen APIFY-nyckel, kontrollerat med ett skript som bara läser
nyckelnamnen), inget anrop. Allt nedan är läst på webben samma dag; uppgifterna om
skraparna kommer från deras egna sidor i Apify Store och är inte prövade.

Märkning: **[dok]** står i källan. **[slutsats]** mitt resonemang.

## 1. Skrapare som läser bolagssidors inlägg utan inloggning

Apify Store har många sådana, nästan alla byggda av tredje part (inte Apify). Tre som säger
uttryckligen att de varken behöver cookies, konto eller inloggning, och som tar en
bolagssida (`linkedin.com/company/<namn>`) som indata:

| Skrapare | Pris [dok] | Indata | Tak per bolag | Datumfilter | Ut per inlägg |
|---|---|---|---|---|---|
| `curly/linkedin-company-posts-scraper` | 0,0005 USD per returnerat inlägg (0,50 per 1 000), ingen startavgift, plattformen ingår | `companies` (upp till 100 per körning), `maxResultsPerUrl` (1–10) | 10 | nej | `text`, `published_at`, `post_url`, `is_repost`, `original_author` (bara vid delning), `company_name`, `company_url`, räknare |
| `harvestapi/linkedin-company-posts` | "från 1,50 USD / 1 000 inlägg" på sidan, "2 USD per 1 000" i beskrivningen; reaktioner och kommentarer debiteras som egna inlägg | `targetUrls`, `maxPosts` (standard 10), `postedLimit` (`24h`, `week`, `month`) eller `postedLimitDate`, `includeReposts`, `includeQuotePosts`, `scrapeReactions`, `scrapeComments` | valfritt | ja | `content`, `postedAt` (med `date`), `linkedinUrl`, `author` (namn, profiladress), `engagement` |
| `apimaestro/linkedin-company-posts` | "från 5 USD / 1 000 resultat" | `company_name`, `page_number`, `limit` (1–100), `sort` | 100 per sida | nej | text och adress; datum och författare anges inte på sidan |

Källor: https://apify.com/curly/linkedin-company-posts-scraper,
https://apify.com/harvestapi/linkedin-company-posts,
https://apify.com/apimaestro/linkedin-company-posts.

**[slutsats] Förvalet i adaptern är `curly/linkedin-company-posts-scraper`:**
- billigast per inlägg och utan startavgift;
- tar bara bolagssidor och avvisar personprofiler, så "bara bolagets egna inlägg" hålls av
  skraparen själv och inte bara av vår kod;
- inget författarfält utom vid delningar, och inga kommentarer, bara antalet.

Taket på tio inlägg per bolag räcker: vi vill ha den senaste händelsen, inte historiken.
Datumfiltret saknas och görs i vår kod (90 dagar). `harvestapi` är reserv (det har
datumfilter, men lämnar författarens namn och profil, som vi då måste kasta). Skraparen
väljs med miljöns `APIFY_LINKEDIN_AKTOR`; adaptern läser båda formaten.

Uppgifterna går isär mellan skraparna precis som instruktionen sa ("någon anger högst tio
inlägg per bolag, någon att inloggning krävs"). De tre ovan anger alla att inloggning inte
krävs. Ingen av dem säger HUR de når inläggen utan inloggning; det är okänt för oss.

## 2. Pris per körning och per bolag

- **Apifys plan [dok]** (https://apify.com/pricing): Free 0 USD med 5 USD förbrukning i
  månaden, Starter 19 USD med 19 USD, Scale 199 USD med 199 USD. Skraparnas avgifter dras
  från förbrukningen. På Free spärras kontot när potten är slut, till nästa månad; på de
  betalda planerna faktureras överskottet. Inget kort krävs för Free.
- **Per bolag [slutsats]**, med förvalet: högst tio inlägg à 0,0005 USD = högst 0,005 USD
  (cirka 5 öre) per bolag med en LinkedIn-sida. Ett bolag utan inlägg kostar ingenting
  ("you pay for returned dataset items, not failed or duplicate company inputs").
- **Per körning [slutsats]:** en körning på 30 leads där hälften saknar fria händelser och
  hälften av dem har en LinkedIn-länk på sajten ger cirka 8 frågor, högst 0,04 USD. Taket i
  adaptern (en fråga per bolag, tak per körning och per kund och dygn) gör att det inte kan
  bli mer än taket gånger 0,005 USD.
- **Anropet [dok]** (https://docs.apify.com/api/v2/act-run-sync-get-dataset-items-post):
  `POST https://api.apify.com/v2/actors/<ägare>~<namn>/run-sync-get-dataset-items`, kroppen
  är skraparens indata, svaret är en lista med dataposterna. Parametrarna `maxItems` och
  `maxTotalChargeUsd` sätter ett tak för det som debiteras per körning; adaptern skickar
  båda. Synkrona körningar avbryts efter 300 sekunder (408). 402 betyder att planens gräns
  är nådd, 429 för många anrop. Nyckeln skickas som `Authorization: Bearer <nyckel>`
  (https://docs.apify.com/api/v2, avsnittet Authentication: rekommenderat framför
  parametern `token`).

## 3. Vad som faktiskt kommer tillbaka

Enligt skraparnas egna beskrivningar (ovan): inläggets text, publiceringsdatum och länk,
plus räknare. Det vi sparar som händelse: typen `linkedin`, rubriken (inläggets första
mening, högst 160 tecken), datumet, länken och källan `apify`. Inte sparat: bilder,
räknare, hashtaggar, omnämnanden (`mentions` kan bära namn på personer), delningens
ursprungliga författare. En delning (`is_repost`) är inte bolagets eget inlägg och kastas.

**[slutsats] Det som inte går att utesluta:** inläggets egen text kan nämna en anställd
("Välkommen till teamet, Anna!"). Vi sparar bara första meningen, men den kan ändå bära ett
namn. Det är bolagets eget publicerade inlägg, och rubriken visas bara för kunden och för
researchen. Fråga 4 i `p9.md`.

## 4. Villkoren och vem som står för insamlingen

- **Apify [dok]** (https://docs.apify.com/legal/general-terms-and-conditions): kunden är
  "solely responsible for the legality, accuracy, quality, appropriateness, and use of all
  Customer Data" (5.8) och ansvarar om tjänsten används för att hämta data "from
  unauthorized sources" (11.1). Skrapare i Store är "not part of the Services provided by
  Apify" (3.1); Apify ansvarar inte för dem. Villkoren nämner inte GDPR utöver att
  databehandlingstillägget gäller.
- **Databehandlingen [dok]** (https://docs.apify.com/legal/data-processing-addendum): Apify
  är biträde ("(Sub)Processor") för kundens personuppgifter; tillägget ingår automatiskt i
  avtalet; överföring till USA och andra länder där underbiträdena finns, med EU:s
  standardavtalsklausuler (7.1, 7.3). Apify sitter i Prag.
- **LinkedIn [dok]** (https://www.linkedin.com/legal/user-agreement, 8.2): förbjuder att
  "scrape or copy the Services, including profiles and other data from the Services" och att
  använda "bots or other unauthorized automated methods to access the Services". Avtalet
  säger inte uttryckligen om det gäller sidor som syns utan inloggning.
- **[slutsats] Vem som samlar in:** skraparen (en tredje part) hämtar från LinkedIn på vårt
  uppdrag och med vår nyckel; Apify är biträde; Snajp (och kunden som
  personuppgiftsansvarig för utskicken) står för att insamlingen är laglig. Att skraparen
  inte loggar in ändrar inte att LinkedIns villkor förbjuder automatisk insamling. Det är
  samma sak som modulregeln i `sources/__init__.py` säger om att skrapa LinkedIn-profiler,
  nu för bolagssidor och via en mellanhand. Det är fråga 1 i `p9.md`, och den avgör om
  källan alls kan slås på, oavsett vad mätningen visar.

## 5. Hur bolagets LinkedIn-sida hittas

**Länken på bolagets egen sajt** (instruktionen: billigast och säkrast). Startsidan och
kontaktsidorna är redan hämtade i kontaktsökningen och researchen och ligger i
sidhämtningens cache (`leads_sidcache`, 14 dagar). Adaptern läser materialet som researchen
redan har och letar efter `linkedin.com/company/<namn>`; ingen ny hämtning, ingen kostnad.
Bara en bolagssida godtas (`/company/`, inte `/in/`, `/school/` eller `/showcase/`), och bara
en: länkar sajten till flera bolagssidor (en koncern) väljs ingen.

**Sökning som reserv: byggs inte.** En grundad sökning efter bolagets LinkedIn-sida kostar
ett modellanrop per bolag och kan träffa fel bolag med liknande namn. Den tas bara om
mätningen visar att för få sajter länkar till sin sida.

## 6. Mätningen (tillägg D punkt 2): görs inte nu, så här körs den

Den läser riktiga körningar i development och kostar betalda anrop, så den kräver Antons
ja och en nyckel. Utförandet:

1. **Urvalet.** De Iris-leads som skapades i development de senaste 30 dagarna, hos högst
   tre kunder med olika målgrupper, högst 200 bolag. Bara bolagsnivå: namn, org.nr,
   webbplats. Inga kontakter läses.
2. **LinkedIn-sidan.** För varje bolag: `apify.linkedin_sida(material)` på det cachade
   sajtmaterialet (startsidan, kontaktsidorna). Räkna andelen med en länk. Kostnad: noll.
3. **De fria källorna.** För varje bolag: `handelser.hamta_fria(...)` (platsannonser,
   pressmeddelanden, nyhetssökning). Räkna andelen med minst en händelse de senaste 90
   dagarna. Kostnad: en grundad sökning per bolag utan platsannons eller pressmeddelande,
   samma slags anrop som webbplatsuppslaget i `discovery.sla_upp_webbplats` (priset per
   sökning är inte uppmätt här; läs det ur Vertex-faktureringen efter mätningen), högst
   200 sökningar. Platsannonserna och pressmeddelandena är gratis.
4. **LinkedIn-inläggen.** Bara för bolag utan fri händelse och med en länk: ett anrop per
   bolag via adaptern med brytaren på för en intern testkund. Räkna andelen med ett eget
   inlägg de senaste 90 dagarna, och den faktiska kostnaden ur Apifys förbrukning.
   Kostnad: högst 0,005 USD per bolag, för 200 bolag högst 1 USD, alltså inom Free-planens
   5 USD.
5. **Svaret till Anton:** andel med LinkedIn-sida, andel med inlägg inom 90 dagar, andel
   som fick en händelse BARA ur LinkedIn (det är källans värde), och kostnaden per bolag med
   användbar händelse = Apifys debitering / antalet bolag där LinkedIn gav den enda
   händelsen.

Apify kostar högst 1 USD för 200 bolag; de grundade sökningarna tillkommer. Körtiden är under en timme. Siffran som avgör är andelen
bolag där LinkedIn ger den enda händelsen: många små svenska bolag har en tom sida.

## 7. Det som måste ändras innan brytaren kan slås på

- **Integritetspolicyn:** en mening om att offentliga inlägg på bolagets egen LinkedIn-sida
  kan läsas via en leverantör (Apify, och skraparens utvecklare som underbiträde), och att
  inga personprofiler läses.
- **Sajten:** `lib/landningssidor.ts:157, 338` säger "skrapar inte LinkedIn". Med källan på
  är det inte sant längre för bolagssidor; meningen måste ändras samtidigt (förslag: "läser
  inga personprofiler på LinkedIn").
- **Modulregeln** i `sources/__init__.py` (LinkedIn-profiler skrapas inte) står kvar men
  behöver en rad om bolagssidor via Apify, med beslutet.
- **Underbiträdeslistan:** Apify (Tjeckien, överföring till USA med standardklausuler).
- **Avtalet:** ett betalt Apify-konto i Snajps namn, med databehandlingstillägget.

Inget av det är gjort: brytaren är av och går inte att slå på i gränssnittet.
