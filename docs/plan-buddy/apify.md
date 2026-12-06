# P9: bolagshändelser ur LinkedIn-bolagssidor via Apify, undersökning 2026-12-04

Svar på `docs/plan-buddy/00-INSTRUKTION.md` avsnitt D, punkt 1 (och upplägget för punkt 2).
Inget konto skapat, inget köpt, inget anrop med nyckel gjort. Allt nedan är läst ur offentlig
dokumentation, Apifys öppna metadata-API (`GET https://api.apify.com/v2/acts/<aktör>`, kräver
ingen nyckel för publika aktörer) och leverantörernas villkor, hämtat 2026-12-04.

Märkning: **[dok]** = står i källan. **[slutsats]** = mitt resonemang, inte belagt. **[ej hittat]**
= letat, inte funnet. Siffror i USD är leverantörernas egna; kronor är räknade med en antagen kurs
på 10 kr/USD och är inte en uppgift ur någon källa.

---

## 0. Det viktigaste först (läs innan något byggs)

1. **LinkedIns användaravtal förbjuder det här uttryckligen, även via tredje part.** Avtalet gäller
   både medlemmar och besökare (avsnitt 1.2) och förbjuder i 8.2 att "Copy, use, display or
   distribute any information (including content) obtained from the Services, whether directly or
   through third parties (such as search tools or data aggregators or brokers), without the consent
   of the content owner", och att utveckla eller använda program som skrapar tjänsten. [dok]
   Källa: https://www.linkedin.com/legal/user-agreement (gäller från 3 november 2025).
   Kodbasen har redan regeln att LinkedIn-profiler inte skrapas eftersom "en produkt vars
   datainsamling är kontraktsbrott går inte att sälja till ett bolag med en juristfunktion"
   (`snajp-support/app/leads/sources/__init__.py`, rad 10–13). [dok, egen kod]
   [slutsats] Bolagssidors inlägg är inte personprofiler, så den regeln täcker dem inte ordagrant,
   men skälet bakom den gör det. Att köpa skrapningen av en aktör flyttar inte frågan, eftersom 8.2
   nämner "through third parties". Det här är Antons beslut och bör stå i underlaget, inte
   avgöras i koden.
2. **"Utan inloggning" är leverantörens påstående om att *du* inte lämnar cookies, inte ett belägg
   för att skrapningen sker utloggad.** Den största aktören (HarvestAPI) säger "No cookies or
   account required" men inte hur den själv når LinkedIn. [ej hittat] Den kan hämta alla inlägg med
   sidbläddring, medan en utloggad besökare bara ser omkring tio. [slutsats] Det tyder på att den
   använder något annat än den publika utloggade sidan; om det är inloggade konton på leverantörens
   sida går inte att avgöra ur dokumentationen. Planens krav ("ett flöde som kräver en inloggad
   session väljs bort") gäller kundens och vårt konto; leverantörens egna konton nämns inte och bör
   avgöras av Anton.
3. **Bara en aktör säger uttryckligen att den läser den utloggade sidan** (sauliusautomatesit, ca
   10 inlägg per bolag). Den har 13 användare totalt. [dok] Det är den "renaste" men den minst
   beprövade.
4. **Kostnaden är inte problemet.** Rörlig kostnad räknas till runt 1–3 öre per bolag och några
   tiotals öre per användbar händelse (avsnitt 9). Den fasta kostnaden är Apifys abonnemang:
   gratisplanen har 5 USD användning i månaden och blockerar sedan; Starter kostar 19 USD/mån. [dok]

---

## 1. Vilka aktörer läser bolagssidors egna inlägg utan kundens eller vårt LinkedIn-konto

Alla nedan är "Community Actors", alltså byggda av tredje part och inte granskade av Apify (se 5).
Statistik ur Apifys metadata-API 2026-12-04 (`stats`, `publicActorRunStats30Days`). [dok]

| Aktör (id) | Utvecklare | Användare (30 d) | Körningar 30 d (lyckade/totalt) | Inloggning/cookie från oss | Hur den når LinkedIn |
|---|---|---|---|---|---|
| `harvestapi/linkedin-company-posts` | HarvestAPI (Aventra Technologies Ltd, Hongkong) | 21 343 (6 788) | 778 029 / 778 845 | Nej, "No cookies or account required" | [ej hittat]; eget API, se 1.1 |
| `sauliusautomatesit/linkedin-posts-scraper-api` | Saulius AutomatesIT | 13 (5) | 671 / 672 | Nej | Den publika utloggade bolagssidan, datacenter-IP [dok] |
| `apimaestro/linkedin-company-posts` | API Maestro | 9 510 (879) | 252 677 / 257 812 (5 127 FAILED) | Nej, "No account needed" | [ej hittat] |
| `datadoping/linkedin-company-posts-scraper` | Data Doping | 502 (57) | 3 875 / 3 875 | Nej, "No Cookies" | [ej hittat]; säger att den följer robots.txt [dok] |
| `vulnv/linkedin-company-posts` | VulnV | 115 (26) | 62 / 62 | Nej, "No login or cookies" | [ej hittat] |
| `unseenuser/company-posts` | Unseen User | 369 (81) | 3 131 / 3 135 | Nej | Omslag kring HarvestAPI eller Scrape Creators [dok] |

Källor: https://apify.com/harvestapi/linkedin-company-posts.md,
https://apify.com/sauliusautomatesit/linkedin-posts-scraper-api.md,
https://apify.com/apimaestro/linkedin-company-posts.md,
https://apify.com/datadoping/linkedin-company-posts-scraper.md,
https://apify.com/vulnv/linkedin-company-posts.md, https://apify.com/unseenuser/company-posts.md,
samt `https://api.apify.com/v2/acts/<användare>~<aktör>` för statistik och pris.

### 1.1 Vem står bakom HarvestAPI
- Tjänsten drivs av Aventra Technologies Limited, registrerat i Hongkong (Flat 5, 4/F, Won Hing
  Building, 74–78 Stanley Street, Central). [dok] https://harvest-api.com/info/terms-of-service
  (villkor senast uppdaterade 28 oktober 2026).
- HarvestAPI har ett eget REST-API för samma sak: `GET https://api.harvestapi.io/linkedin/company-posts`
  med huvudet `X-API-Key`. [dok] https://docs.harvestapi.io/linkedin-api-reference/company/company-posts.md
- `unseenuser/company-posts` anger i sina villkor att den är "a thin wrapper" som skickar vidare
  till HarvestAPI eller Scrape Creators och att de leverantörerna, inte aktören, "bear
  responsibility for the lawfulness of the data collection itself". [dok]
  https://apify.com/unseenuser/company-posts.md. [slutsats] Den aktören ger alltså inget utöver
  HarvestAPI, bara ett dyrare pris.
- HarvestAPI:s dokumentation säger om datumfiltret: "Since LinkedIn doesn't offer a way to filter
  by date, the filtering will be done on our side". [dok] (samma sida). [slutsats] Den hämtar alltså
  LinkedIns egen sidbläddring och filtrerar efteråt.

### 1.2 Varför uppgifterna om "högst tio inlägg" och "inloggning krävs" går isär
- sauliusautomatesit: "Company pages show about 10 recent posts to logged out visitors; older posts
  need their post links." [dok] Det är förklaringen till tio-gränsen: den gäller den utloggade
  publika sidan.
- datadoping: "Minimum 10 posts per company", och gratisanvändare får 4 bolag och 100 inlägg per
  bolag per körning. [dok]
- HarvestAPI: `maxPosts` standard 10, 0 betyder alla. [dok]
- [slutsats] För oss räcker tio: vi vill bara ha inlägg från de senaste 90 dagarna.
- Någon aktör som kräver inloggning har jag inte valt ut; de som kräver cookie är bortvalda per
  planen.

---

## 2. Pris per körning och per bolag, och hur priset räknas

Apify-aktörer prissätts av utvecklaren (Apify GTC 7.1, [dok]
https://docs.apify.com/legal/general-terms-and-conditions.md) och kan ändras av utvecklaren. Alla
nedan är "pay per event" (PPE): du betalar per händelse aktören definierar. De flesta PPE-aktörer
har plattformsanvändningen inräknad, men vissa debiterar den separat. [dok]
https://docs.apify.com/platform/actors/running/actors-in-store.md. Läsning av datasetet efter
körningen räknas som plattformsanvändning. [dok] samma sida.

Prisnivån beror på Apify-plan: Free = FREE-pris, Starter = Bronze, Scale = Silver, Business = Gold.
[dok] https://apify.com/pricing.md

| Aktör | Aktuellt pris (gäller från) | FREE / BRONZE | Tomt resultat | Startavgift |
|---|---|---|---|---|
| harvestapi | `post` 0,002 USD/inlägg; `no-result` "Charged for scraping URLs that don't contain posts" (2026-10-27) | 0,002 / 0,002 (Silver 0,00175, Gold 0,0015) | 0,001 USD | 0,00005 USD per GB minne, minst en (standardminne 256 MB) |
| sauliusautomatesit | `post` (2026-10-09) | 0,001 / 0,00095 | Gratis ("Not found links, profile links and pages with no posts are free error rows") | 0,00005 USD |
| apimaestro | `apify-default-dataset-item` 0,005 USD/rad (2026-11-02) | 0,005 / 0,005 | [ej hittat] | [ej hittat] |
| datadoping | 0,00155 USD/inlägg, minst 10 inlägg per bolag (2026-02-16) | 0,00155 / 0,0014 | [ej hittat] | – |
| vulnv | `post-item` 0,004 USD/inlägg (2026-06-16) | 0,004 | [ej hittat] | – |
| unseenuser | `url-processed` 0,004 + `post-scraped` 0,004 USD (2026-10-16) | samma | "empty pages and errors are free" | – |

Källa för samtliga pris: `pricingInfos` i `https://api.apify.com/v2/acts/<aktör>` och
aktörssidorna ovan. [dok]

Räknat per bolag (en körning per bolag, högst 3 inlägg, inga reaktioner eller kommentarer):
[slutsats, räknat inte mätt]
- harvestapi: 0,001 USD om bolaget saknar inlägg, upp till 0,006 USD med tre inlägg, plus 0,00005.
- sauliusautomatesit: 0 USD utan inlägg, upp till 0,003 USD med tre.
- datadoping: minst 10 inlägg debiteras om bolaget har så många, alltså ca 0,0155 USD per bolag.
- apimaestro: en körning per bolag (fältet `company_name` är en sträng), 0,005 USD per inlägg.

Okänt: om HarvestAPI debiterar `no-result` när bolaget har inlägg men alla filtreras bort av
datumgränsen, eller debiterar inget. [ej hittat] Mätningen i avsnitt 10 visar det.

---

## 3. Vad som kommer tillbaka: in- och utdata

### 3.1 harvestapi/linkedin-company-posts [dok] https://apify.com/harvestapi/linkedin-company-posts.md
Indata (input schema):
- `targetUrls` (array): profil- eller bolags-URL:er.
- `maxPosts` (integer): per bolag, standard 10, 0 = alla.
- `postedLimit` (string): `24h`, `week`, `month`.
- `postedLimitDate` (string): datum, t.ex. `2026-09-05`, inlägg från nu till och med datumet.
- `includeQuotePosts`, `includeReposts` (boolean): standard tar med allt.
- `scrapeReactions`, `maxReactions` (standard 5), `scrapeComments`, `maxComments` (standard 5),
  `commentsPostedLimit`: reaktioner och kommentarer debiteras som egna poster. README säger
  `scrapeReactions` är `false` som standard.
- `contextCountry` (string).

Utdata (exempel ur README; fältnamnen nedan står i exemplet):
`type`, `id`, `linkedinUrl` (länk till inlägget), `content` (texten), `author{universalName,
publicIdentifier, type, name, linkedinUrl, info, website, websiteLabel, avatar}`,
`postedAt{timestamp, date, postedAgoShort, postedAgoText}`, `postImages`, `document{...}`,
`socialContent{...}`, `engagement{likes, comments, shares, reactions[]}`.
Exemplet är ett inlägg från en personprofil; ett exempel från en bolagssida finns inte i README.
[ej hittat] Hur ett repost-inlägg märks (fält) står inte i exemplet. [ej hittat]

Text, datum och länk finns alltså: `content`, `postedAt.date`, `linkedinUrl`. [dok]

### 3.2 sauliusautomatesit/linkedin-posts-scraper-api [dok] https://apify.com/sauliusautomatesit/linkedin-posts-scraper-api.md
Indata: `urls` (array, bolags- eller inläggslänkar), `maxPostsPerCompany` (integer, "about 10"),
`postedAfter` (datum eller period, t.ex. `90 days` är inte nämnt men `1 month`, `2 weeks`, `7 days`
är det; "Skipped posts are not charged"), `includeReposts` (boolean), `postDetails` (boolean, öppnar
varje inlägg för topp-kommentarer, samma pris), `maxConcurrency`, `proxyConfiguration`.
Utdata per inlägg: `url`, `id`, `urn`, `shareUrn`, `postedAt` (exakt, ur inläggs-id), `author`
(name, url, type, headline, followers, image), `text`, `hashtags`, `mentions`, `links`,
`reactions`, `comments`, `topComments`, `images`, `video`, `hasDocument`, `article`, `sharedPost`,
`isRepost`, `repostedBy`, `companyUrl`, `companyName`, `input`, `source`.
Felrader (gratis) med `error`: `NOT_FOUND`, `NO_POSTS`, `BLOCKED`, `NOT_SUPPORTED`.

### 3.3 Övriga
- apimaestro: indata `company_name` (string, namn eller URL), `page_number`, `limit` (1–100),
  `sort` (`recent`). Utdatafält står inte i README. [ej hittat]
- datadoping: indata `companies` (array), `max_posts` (minst 10). Utdatafält beskrivs i ord, inga
  fältnamn. [ej hittat]
- vulnv: indata `companyUrls`, `maxPosts` (1–1000, standard 50); utdata `url`, `user_id`,
  `post_text`, `date_posted` och engagemang. [dok]

### 3.4 Vad vi sparar (planens regel 4) [slutsats]
Bara inläggets text, datum och länk som en händelse i `prospects.handelser`. Sätt
`scrapeReactions=false`, `scrapeComments=false`, `includeReposts=false`, `includeQuotePosts=false`.
Kasta `author`-objektet efter att ha kontrollerat att inlägget är bolagets eget (författaren är
bolaget). Inläggstexten kan ändå nämna anställda med namn; den texten är personuppgift och bör
sammanfattas till händelsen, inte sparas rå, om Anton vill följa "inga namn på anställda" fullt ut.
Apify-parametern `fields` kan begränsa svaret redan i anropet (se 7).

---

## 4. Begränsningar

- Utloggad sida: ca 10 senaste inlägg (sauliusautomatesit). [dok]
- HarvestAPI: 6 bolag samtidigt per körning; datumfiltret görs efter hämtning och sidbläddringen
  kan då bli fel. [dok]
- sauliusautomatesit: `BLOCKED` när LinkedIn vägrar fyra nya IP-adresser; kör igen senare. [dok]
- datadoping: 30 förfrågningar per minut mot LinkedIn; gratisnivån 4 bolag per körning. [dok]
- unseenuser: HTTP 429 från leverantören vid stora körningar. [dok]
- Apifys synkrona API: körningen får ta högst 300 sekunder, annars 408. [dok] (se 7)
- Apify-planer: Free 5 USD användning/mån, blockeras när den tar slut; Starter 19 USD/mån med
  användningsgräns man själv sätter, högst 100 USD på Starter; gratisplanen får inte köpa till. [dok]
  https://apify.com/pricing.md
- Apify förbjuder flera personliga konton (GTC 4.3). [dok]
- Aktören kan ändra pris när som helst (GTC 7.1). [dok] Prisändringshistoriken visar att två av
  aktörerna bytt prismodell under 2026. [dok, `pricingInfos`]

---

## 5. Villkor och vem som står för insamlingen

### Apify (Apify Technologies s.r.o., Na Příkopě 959/27, Prag, Tjeckien; tjeckisk lag) [dok]
https://docs.apify.com/legal/general-terms-and-conditions.md (gäller från 9 juli 2026)
- 3.1: aktörer ingår inte i Apifys tjänst om inget annat sägs; användningen styrs av Actor Terms.
- 6.2: du får bara bearbeta data du har rätt till och som följer tillämplig lag.
- 9.1: Apify är personuppgiftsbiträde enligt sitt DPA för personuppgifter i kunddata,
  "We are not responsible for your privacy obligations".

Actor Terms https://docs.apify.com/legal/actor-terms-and-conditions.md (gäller från 9 juli 2026):
- 2.2: aktörer får bara användas lagligt och enligt skaparens villkor.
- 4.1: skaparen är inte Apifys underbiträde.
- 9.1–9.4: Community Actors granskas inte av Apify; "You are solely responsible for conducting your
  own due diligence"; Apify tar inte risken för "non-compliance with applicable laws"; skaparen har
  tillgång till indata och utdata.
- 7.1: du håller Apify skadeslöst för anspråk från tredje part som följer av din användning.

### Aktörerna
- HarvestAPI:s villkor: "The data consists of information that is publicly available on the web";
  kunden ska ha en integritetspolicy, inte använda datan olagligt och "not store or cache data for
  longer than is reasonably necessary". [dok] https://harvest-api.com/info/terms-of-service
- unseenuser lägger ansvaret för insamlingens laglighet på HarvestAPI/Scrape Creators. [dok]
- Övriga aktörssidor har bara en friskrivning om att de inte är knutna till LinkedIn. [dok]

### LinkedIn
Se 0.1. Användaravtalet 8.2 förbjuder skrapning och användning av information "whether directly or
through third parties". [dok] https://www.linkedin.com/legal/user-agreement

### Vem står för insamlingen [slutsats]
Kedjan är Snajp → Apify (EU, biträde för vår kunddata) → aktörens skapare → i HarvestAPI:s fall
Aventra i Hongkong → LinkedIn. Insamlingen utförs av leverantören, men Snajp beställer den, väljer
bolagen och bestämmer ändamålet. Personuppgifter som följer med (namn i inläggstexten) blir därmed
Snajps (eller kundens) ansvar som personuppgiftsansvarig. Indata vi skickar är bara bolagets
LinkedIn-adress, inga kunduppgifter. Utdata kommer från Hongkong till oss; det är ingen överföring
av personuppgifter från EU, men leverantören i ett land utan adekvansbeslut gör det svårare att
granska hur insamlingen går till.

---

## 6. Hur bolagets LinkedIn-sida hittas billigast

1. **Länken på bolagets egen sajt (gratis).** Discovery hämtar redan startsida, kontakt- och
   Om oss-sidor. [dok, egen kod `discovery.py:hamta_person_kontakt`]. I dag står `linkedin.com` i
   `_AGGREGATORER` (rad 51) och `_SKRAPDOMANER` (rad 877), alltså bortfiltrerat som källa och som
   mejldomän; det finns ingen funktion som plockar ut bolagets LinkedIn-länk. [dok, egen kod]
   [slutsats] En liten extraktor räcker: leta `href` som matchar
   `https://(www.|se.)?linkedin.com/company/<slug>` (även numeriskt id), godta `/showcase/` med
   försiktighet, avvisa `/in/` (personprofil) och `/school/`. Normalisera till
   `https://www.linkedin.com/company/<slug>/`.
2. **Reserv, om Anton vill (planen säger att flödet bara körs när länken finns på sajten):**
   - `harvestapi/linkedin-company`: "Find LinkedIn company URLs by name in Bulk", 0,004 USD per
     resultat. [dok] https://api.apify.com/v2/acts/harvestapi~linkedin-company
   - `apify/google-search-scraper`: 0,0045 USD per sökresultatsida, fråga t.ex.
     `site:linkedin.com/company "<bolagsnamn>"`. [dok] https://api.apify.com/v2/acts/apify~google-search-scraper
   - [slutsats] Namnsökning ger fel bolag vid vanliga namn; länken på sajten är både billigare och
     säkrare, som planen säger.

---

## 7. Apifys API: köra en aktör synkront och läsa datasetet

[dok] https://docs.apify.com/api/v2/act-run-sync-get-dataset-items-post.md och
https://docs.apify.com/api/v2.md

**Synkront, svaret är datasetets rader:**
```
POST https://api.apify.com/v2/actors/harvestapi~linkedin-company-posts/run-sync-get-dataset-items
Authorization: Bearer <APIFY_TOKEN>
Content-Type: application/json
```
- Aktörs-id i sökvägen: `användare~aktör` med tilde, eller aktörens id. [dok] (Den äldre formen
  `/v2/acts/...` svarar fortfarande; jag läste metadata den vägen.)
- Kroppen skickas som aktörens INPUT, t.ex.:
  ```json
  {"targetUrls": ["https://www.linkedin.com/company/<slug>/"],
   "maxPosts": 3, "postedLimitDate": "<idag minus 90 dagar, ÅÅÅÅ-MM-DD>",
   "includeReposts": false, "includeQuotePosts": false,
   "scrapeReactions": false, "scrapeComments": false}
  ```
- Frågeparametrar för körningen: `timeout` (sekunder), `memory` (MB, potens av 2, minst 128),
  `maxItems` (bara pay-per-result), **`maxTotalChargeUsd`** (tak för hela körningens kostnad, gäller
  alla prismodeller; "you are never charged above the limit"), `build`, `webhooks`, `restartOnError`.
- Frågeparametrar för datasetet (samma som "Get dataset items"): `format` (`json` standard), `clean`,
  `limit`, `offset`, **`fields`** (kommaseparerade fält att behålla), `omit`, `unwind`, `flatten`.
- Svar 201 med raderna; huvuden `X-Apify-Pagination-Offset/-Limit/-Count/-Total`.
- Fel: 400, 401 (`token-not-provided`, `user-or-token-not-found`), 402 (planens gräns eller slut på
  användning), 404, 408 (`run-timeout-exceeded`, körningen över 300 s), 429 (`rate-limit-exceeded`).
- Hastighetsgränser: 250 000 förfrågningar/min globalt per användare; 60 förfrågningar/s per resurs
  som standard. [dok] https://docs.apify.com/api/v2.md
- Nyckeln i `Authorization: Bearer` rekommenderas; `?token=` fungerar men är mindre säkert. [dok]

**Asynkront (om körningen kan ta över 300 s):** `POST https://api.apify.com/v2/actors/<id>/runs`
med samma kropp, sedan `GET https://api.apify.com/v2/datasets/<defaultDatasetId>/items`. [dok,
hänvisas från samma sida: https://docs.apify.com/api/v2/actors-runs-post.md] [slutsats] För ett bolag
i taget räcker det synkrona.

[slutsats] Sätt alltid `maxTotalChargeUsd` (t.ex. 0,02 per bolag) som en andra spärr bakom vårt eget
tak per körning och kund och dygn.

---

## 8. Rekommendation [slutsats]

1. **Lägg fram 0.1 (LinkedIns avtal) och 0.2 (leverantörens egen åtkomst) för Anton innan bygget
   går längre än bakom en avslagen brytare.** Den juridiska frågan är större än kostnadsfrågan.
2. **Om det byggs: HarvestAPI som första val**, sauliusautomatesit som andra.
   - HarvestAPI: överlägset mest använd (778 845 körningar senaste 30 dagarna, 99,9 % lyckade),
     datumfilter, lågt pris för tomma bolag (0,001 USD), egna villkor och eget API som går att
     byta till utan Apify.
   - sauliusautomatesit: den enda som säger att den läser den utloggade publika sidan, billigast,
     tomma bolag gratis, utdata har `isRepost` och `companyUrl` som gör filtret på bolagets egna
     inlägg enkelt. Men 13 användare totalt; risken att den försvinner är verklig.
   - Välj inte: datadoping (minst 10 inlägg debiteras), apimaestro (0,005 USD/rad, ett bolag per
     körning, 2 % misslyckade), unseenuser (omslag kring HarvestAPI till dubbelt pris), vulnv (få
     körningar, 0,004 USD).
3. **Kör båda på samma bolag i mätningen (avsnitt 10).** Det kostar några kronor och avgör både
   täckning och om den utloggade aktören räcker.
4. Bygg bakom källgränssnittet med aktörens id som konfiguration, så att ett byte är en rad.

---

## 9. Kostnadsuppskattning per användbar händelse (RÄKNAD, INTE MÄTT)

Antaganden, alla mina: anrop bara för bolag som har LinkedIn-länk på sajten (länken kostar 0),
`maxPosts=3`, datumgräns 90 dagar, HarvestAPI på FREE/BRONZE-pris (0,002 USD per inlägg, 0,001 USD
per tomt bolag), i snitt 2,5 inlägg när bolaget har något, startavgift försummad (0,00005).
r = andel bolag med länk som har inlägg senaste 90 dagarna. u = andel av dem där inläggen ger en
användbar händelse.

Kostnad per bolag = r × 0,005 + (1 − r) × 0,001 USD. Per användbar händelse = det delat med r × u.

| r | u | USD per bolag | USD per användbar händelse | ≈ kr per händelse (10 kr/USD, antagen) |
|---|---|---|---|---|
| 0,2 | 0,3 | 0,0018 | 0,030 | 0,30 |
| 0,4 | 0,5 | 0,0026 | 0,013 | 0,13 |
| 0,6 | 0,6 | 0,0034 | 0,0094 | 0,09 |

Med sauliusautomatesit (0,001 USD per inlägg, tomma gratis) blir det ungefär hälften. Med
`maxPosts=1` sjunker kostnaden per bolag med inlägg till 0,002 USD, men det senaste inlägget är
oftare ointressant. Ej inräknat: Snajps egen modellkostnad för att bedöma om inlägget är en
händelse, och Apifys månadsavgift (Starter 19 USD/mån, vilket vid låg volym är den största posten).

---

## 10. Mätningen i D.2, när en Apify-nyckel finns [slutsats, förslag]

Mål: andel bolag med LinkedIn-sida, andel med inlägg senaste 90 dagarna, kostnad per bolag med
användbar händelse. Gratisplanens 5 USD räcker gott (100 bolag × 2 aktörer ≈ 1 USD enligt 9).

1. **Urval:** ta bolagen ur en riktig körning i development som passerat Jev, helst 100 st. Det är
   spegeldata; inget av det lämnar Snajp utom bolagets LinkedIn-adress. Inga kunduppgifter, ingen
   kontaktperson och inget kundnamn i anropen.
2. **Steg A, utan kostnad:** kör länkextraktorn (avsnitt 6.1) på de sidor discovery redan sparat
   eller hämtar. Räkna `har_linkedin_lank / urval`. Spara slug per bolag.
3. **Steg B:** för varje bolag med länk, ett synkront anrop mot HarvestAPI enligt 7, med
   `maxTotalChargeUsd=0.02`, `postedLimitDate` = i dag minus 90 dagar, `maxPosts=3`,
   `fields=id,linkedinUrl,content,postedAt,author`. Läs kostnaden per körning efteråt via
   `GET https://api.apify.com/v2/actor-runs/<runId>` (fält för debiterade händelser/kostnad; exakt
   fältnamn ska läsas ur svaret, inte antas) eller Apify Console. Upprepa med
   sauliusautomatesit (`urls`, `maxPostsPerCompany=3`, `postedAfter="3 months"` om det accepteras,
   annars ett datum).
4. **Steg C:** bedöm varje bolags inlägg med samma händelseklassare som P7 använder: är det en
   användbar händelse (ny anställning, ny lokal, order, produkt, utmärkelse) eller brus?
   Bedömningen görs i Snajps egen kedja, inte av aktören.
5. **Rapportera** per aktör: n urval, n med länk, n med inlägg ≤90 d, n med användbar händelse,
   total kostnad i USD, kostnad per bolag med användbar händelse, antal `BLOCKED`/fel, och om
   `no-result` debiterades när datumfiltret tömde svaret. Jämför med tabellen i 9 och skriv in den
   uppmätta siffran bredvid den räknade, tydligt märkt.
6. Mätningen är också provet av svaret: kontrollera att `author` för bolagets egna inlägg faktiskt
   är bolaget och hur ett repost-inlägg ser ut, eftersom exemplen i README inte visar det.

---

## Källor (hämtade 2026-12-04)
- https://apify.com/harvestapi/linkedin-company-posts.md
- https://apify.com/sauliusautomatesit/linkedin-posts-scraper-api.md
- https://apify.com/apimaestro/linkedin-company-posts.md
- https://apify.com/datadoping/linkedin-company-posts-scraper.md
- https://apify.com/vulnv/linkedin-company-posts.md
- https://apify.com/unseenuser/company-posts.md
- https://api.apify.com/v2/acts/harvestapi~linkedin-company-posts (och motsvarande för övriga, samt `harvestapi~linkedin-company`, `harvestapi~linkedin-company-search`, `apify~google-search-scraper`)
- https://harvest-api.com/info/terms-of-service
- https://docs.harvestapi.io/linkedin-api-reference/company/company-posts.md
- https://docs.apify.com/api/v2/act-run-sync-get-dataset-items-post.md
- https://docs.apify.com/api/v2.md
- https://docs.apify.com/platform/actors/running/actors-in-store.md
- https://docs.apify.com/legal/general-terms-and-conditions.md
- https://docs.apify.com/legal/actor-terms-and-conditions.md
- https://apify.com/pricing.md
- https://www.linkedin.com/legal/user-agreement
