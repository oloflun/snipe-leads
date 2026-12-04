# P12: Kaspr, undersökning 2026-12-04

Underlag till `docs/plan-buddy/00-INSTRUKTION.md` avsnitt C. Inget konto skapat, inget anrop med
nyckel gjort. Dokumentationen är läst ur Kasprs publika Stoplight-projekt via Stoplights öppna API
(sidan `kaspr.stoplight.io` renderas med JavaScript och ger tom text vid vanlig hämtning).

Märkning: **[dok]** = står i källan. **[slutsats]** = mitt resonemang. **[ej hittat]** = letat, inte
funnet.

---

## 0. Det som kan stoppa bygget (läs först)

1. **Standardvillkoren förbjuder att använda Kaspr för att leverera tjänster åt andra.**
   Licensen är "personal, non-exclusive, non-transferable, non-sublicensable" och abonnenten får
   inte "use the Solution or Database to provide services to third parties", får bara använda
   datan för "its own internal needs, excluding any resale or provision of the Data to third
   parties, even in an exceptional and fragmentary manner". [dok] https://www.kaspr.io/terms
   (avsnitt 14.2, senast uppdaterade 1 juli 2023). [slutsats] Att Snajp med sin egen nyckel hämtar
   kontaktuppgifter till leads som går till Snajps kunder är just det. Det kräver ett separat avtal
   med Kaspr, eller att varje kund har eget Kaspr-abonnemang och egen nyckel som Snajp bara
   använder för kundens räkning. Båda vägarna måste bekräftas skriftligt av Kaspr.
2. **Kaspr har raderat sin databas och slutat samla från LinkedIn, enligt CNIL (mars 2026).**
   CNIL:s avslutsbeslut SAN-2026-004 (4 mars 2026): bolaget "chose to delete its database and cease
   all data collection on LinkedIn". [dok] https://www.cnil.fr/en/closure-order-issued-against-kaspr
   Själva beslutet på Légifrance säger både att all insamling på LinkedIn upphört (punkt 2) och att
   insamlingen från LinkedIn "s'effectue désormais dans le respect de l'article 6 du RGPD" (punkt 5).
   [dok] https://www.legifrance.gouv.fr/cnil/id/CNILTEXT000053623597. Kasprs integritetspolicy
   (december 2025) anger fortfarande "social networks such as LinkedIn" som källa. [dok]
   https://www.kaspr.io/privacy-policy. [slutsats] Vad databasen innehåller i dag, och hur stor
   träffbilden är för svenska småbolag, går inte att avgöra utan prov. Provet i development med ett
   fåtal profiler (planens punkt) är därför också ett prov av om tjänsten alls levererar.
3. **API:et tar bara en LinkedIn-profiladress för en person** (`id` + `name`). [dok] Snajp har inga
   sådana och kodbasen förbjuder att skrapa LinkedIn-profiler
   (`snajp-support/app/leads/sources/__init__.py` rad 10). [slutsats] Var profiladressen ska komma
   ifrån måste lösas innan anropet är användbart; att hämta den ur LinkedIn bryter mot den regeln.
4. **Obegränsade krediter via API är "abusive" enligt villkoren.** "Any use of Unlimited Credits
   through APIs or robots is considered as abusive and violates the licence" (avsnitt 9). [dok]
   https://www.kaspr.io/terms. Jobbadresser (B2B email) är obegränsade på betalplanerna [dok]
   https://www.kaspr.io/pricing, och API-exemplet visar `workEmailCredits: -1` (obegränsat). [dok]
   [slutsats] Motsägelse som Kaspr måste reda ut innan vi hämtar jobbadresser via API.

---

## 1. API:ets dokumentation

Källa för hela avsnittet: Kasprs API-dokumentation på Stoplight, projekt "KASPR API" (id 136323),
https://kaspr.stoplight.io/docs/kaspr-api/branches/main/2ptd62aajjv62-introduction, läst via
`https://stoplight.io/api/v1/projects/cHJqOjEzNjMyMw==/nodes/<nod-id>?branch=main`. [dok] Det finns
två grenar: `v1` (äldre) och `main` (version 2). Nedan gäller `main` om inget annat sägs.
Projektet senast ändrat 2023-04-03 enligt Stoplights metadata. [dok]

### 1.1 Bas-URL, autentisering, version [dok]
- Bas-URL: `https://api.developers.kaspr.io`
- Autentisering: `authorization: Bearer <API-nyckel>`. Nyckeln skapas i
  https://app.kaspr.io/settings/api.
- Version: standard är v1.0. För version 2 ska huvudet `accept-version: "v2.0"` skickas.
  Profilanropet säger uttryckligen "Do not forget to add "accept-version": "v2.0" to the header."
- "All requests should be made over SSL, and all request and response bodies are encoded in JSON."
- API:et fungerar bara med LinkedIn-URL:er, "it does not work with SalesNavigator URLs".

### 1.2 Ändpunkter [dok]
| Metod och sökväg | Syfte | Svar 200 (exempel) |
|---|---|---|
| `GET /keys/verifyKey` | Kontrollerar att nyckeln gäller | `{"user": "elliot@fs.com"}` |
| `GET /keys/rateLimits` | Arbetsytans gränser | `{"dailyLimit":1000,"hourlyLimit":100,"minutelyLimit":10}` |
| `GET /keys/remainingCredits` | Återstående krediter | `{"workEmailCredits":-1,"directEmailCredits":500,"phoneCredits":300,"exportCredits":1000}` |
| `POST /profile/linkedin` | Mejl och telefon för en person ur LinkedIn-id och fullständigt namn | se 1.3 |

### 1.3 `POST /profile/linkedin`, version 2 [dok]
Huvuden: `authorization: Bearer <nyckel>`, `accept-version: v2.0`, `Content-Type: application/json`.

Fråga (JSON):
| Fält | Typ | Krävs | Beskrivning ur dokumentationen |
|---|---|---|---|
| `id` | string | ja | "LinkedIn profile Id or URL" |
| `name` | string | ja | "profile full name" |
| `dataToGet` | array av `phone`, `directEmail`, `workEmail` | nej | "Specifies the types of data to include in the response. By default, all allowed fields are selected." |
| `requiredData` | array av samma värden | nej | Svar bara om dessa fält finns; ska vara en delmängd av `dataToGet`; standard ingen. |

Exempel: `{"id":"elliot-alderson","name":"Elliot Alderson","dataToGet":["phone","workEmail","directEmail"]}`

Svar 200, objektet `profile` med fälten (ur schemat):
`id`, `name`, `firstName`, `lastName`, `professionalEmails` (array), `starryProfessionalEmail`,
`personalEmails` (array), `starryPersonalEmail`, `phones` (array), `starryPhone`, `location`,
`title`, `company` (objekt), `companyName`, `fetchedAt`, `processingTime`.
`company` innehåller: `addresses`, `companyPageUrl`, `description`, `domains`, `fetchedAt`,
`followerCount`, `foundedOn`, `fundingInfo`, `hashtags`, `industries`, `name`, `specialities`,
`staffCount`, `staffRange`, `summary`, `type`, `universalName`, `staffInterval`, `industryName`,
`mainAddress`.
Vad "starry" betyder (troligen den adress Kaspr rankar högst) förklaras inte. [ej hittat]

Version 1 (grenen `v1`) har i stället `isPhoneRequired` i frågan och i svaret bland annat
`emails[{email, valid}]`, `professionalEmail`, `personalEmail`, `phone`. [dok]

### 1.4 Felkoder [dok]
- `402`: `{"message":"No credits left","reason":"No personal email credits left"}`, "you are asking
  for data that you cannot afford ... exclude the data that is causing that error from the
  dataToGet field".
- `429`: `{"message":"Too many requests, please try again later."}` (alla ändpunkter).
- 401/403 vid fel nyckel, 404 när profilen saknas, och vad som returneras när ingen uppgift hittas
  är inte dokumenterat. [ej hittat] Mät i provet.

### 1.5 Hastighetsgränser [dok]
- Per arbetsyta, per minut, timme och dygn; nyckeln blockeras när gränsen passeras och öppnas igen
  efter en tid.
- Huvuden i varje svar: `X-Daily-RateLimit-Limit/-Remaining/-Reset`,
  `X-Hourly-RateLimit-Limit/-Remaining/-Reset`, `X-Minutely-RateLimit-Limit/-Remaining`,
  `X-Minutely-Reset` (tid i ms till återställning).
- Exempelvärden 1000/dygn, 100/timme, 10/minut (exempel, inte avtalat). Prissidan nämner 20, 250
  och obegränsat per timme och 250, 500 och obegränsat per dygn utan att knyta dem till plan.
  [dok] https://www.kaspr.io/pricing

### 1.6 Kreditkostnad per slag av uppgift [dok]
- API-dokumentationen: krediter dras per slag av uppgift (jobbmejl, direktmejl, telefon); "Each
  successful request costs one credit. This applies even if multiple requests concern the same
  contact." Dessutom en exportkredit per lyckat anrop.
- Exempel i dokumentationen: ett anrop som hämtar jobbmejl, direktmejl och telefon drar 1
  telefonkredit, 1 direktmejlkredit, 0 jobbmejl (obegränsat, `-1`) och 1 exportkredit.
- Svarshuvuden: `Remaining-Phone-Credits`, `Remaining-Direct-Email-Credits`,
  `Remaining-Work-Email-Credits`, `Remaining-Export-Credits` (introduktionen i `v1` nämner också
  `Decreased-Credits` och `Remaining-Credits`).
- Hjälpcentret säger däremot att telefon-, B2B- och direktmejlkrediter "can only be spent once on a
  lead profile", och att flera nummer för samma person kostar en kredit. [dok]
  https://help.kaspr.io/en/articles/8865905-what-are-credits. [slutsats] API-texten och
  hjälpcentret säger emot varandra om upprepade anrop; spara svaret (vi cachar ändå) och anta att
  ett nytt anrop kostar igen.
- Planer (prissidan, motsägelsefull på flera punkter): Free 0 kr, 15 B2B / 5 direkt / 5 telefon i
  månaden, ingen API. Starter (45 eller 59 EUR per användare, siffrorna är omärkta) obegränsat B2B,
  "Limited API access" på begäran. Business (79 eller 99 EUR) obegränsat B2B, 200 direkt och 200
  telefon i månaden, API på begäran. Organization (årsvis, minst 5 användare). [dok]
  https://www.kaspr.io/pricing. API:et ingår inte gratis. [dok] https://kaspr.io/api

---

## 2. Jobbadress eller privat adress i svaret

- Kasprs hjälpcenter: "B2B email: Allows users to reveal professional email addresses of
  contacts." "Direct (personal) email: Allows users to reveal personal email addresses of
  professional contacts." [dok] https://help.kaspr.io/en/articles/8865905-what-are-credits
- API:et: `workEmail` i `dataToGet` motsvarar `professionalEmails`/`starryProfessionalEmail`;
  `directEmail` motsvarar `personalEmails`/`starryPersonalEmail`. [slutsats ur dokumentationen]
  402-svaret när direktmejl efterfrågas utan krediter lyder "No personal email credits left", och
  exemplet i v1 har `personalEmail: "mr.robot@gmail.com"`. [dok]
- Tredjepartsguider påstår att direktmejl är "firstname.lastname@company.com". Det strider mot
  Kasprs egen text och används inte. (t.ex. jämförelsesidor i sökresultat; ej primärkälla)
- [slutsats] För planens regel "bara jobbadresser, aldrig privata": skicka
  `dataToGet: ["workEmail"]` (och `requiredData: ["workEmail"]` om vi bara vill betala när en finns).
  Kasta ändå `personalEmails` och `starryPersonalEmail` i koden om de skulle komma med, och
  kontrollera att jobbadressens domän är bolagets (samma kontroll som `discovery.mottagare`).
  Telefon märks inte som jobb eller privat i svaret [ej hittat]; ett mobilnummer kan vara privat,
  så `phone` bör inte begäras utan Antons beslut.

---

## 3. Vidareanvändning i en SaaS-tjänst för andras räkning

Ur villkoren (TCUS, senast uppdaterade 1 juli 2023) https://www.kaspr.io/terms [dok]:
- 14.2: licensen är "personal, non-exclusive, non-transferable, non-sublicensable and limited".
- 14.2: abonnenten får hämta kontakter "for his or her internal business use".
- 14.2: abonnenten får inte "use the Solution or Database to provide services to third parties or
  to sublicense, sell, lease, assign, distribute, display, disclose, commercially exploit or
  otherwise make the Solution or Database available to any third party".
- 14.2: inte "re-use the Data for any purpose other than strictly necessary for its own internal
  needs, excluding any resale or provision of the Data to third parties, even in an exceptional and
  fragmentary manner".
- 14.2: inte skapa en ny databas som inte hänger ihop med egna interna ändamål.
- 8: abonnenten får föra över kontakter till sitt eget CRM.
- 9: obegränsade krediter via API eller robotar räknas som missbruk.
- 14.4: allt användaren laddar upp blir Kaspr-egendom ("All Data transmitted by the User shall become
  and remain the property of KASPR"). [slutsats] Det vi skickar (profiladress, namn) får Kaspr
  behålla och använda.

Separata API-villkor: [ej hittat]. [slutsats] Standardvillkoren tillåter inte P12 som det är
tänkt. Vägar: (a) skriftligt partner- eller Enterprise-avtal med Kaspr som tillåter
vidareförmedling, (b) varje kund tecknar eget Kaspr-abonnemang med API och lägger in sin nyckel,
Snajp anropar som kundens biträde och datan går bara till den kunden. Båda ska bekräftas av Kaspr
innan brytaren slås på.

---

## 4. Dataskydd

### 4.1 Bolaget [dok]
KASPR SAS, 38 rue Dunois, 75013 Paris, RCS Paris 843 898 396. https://www.kaspr.io/terms.
Helägt av Cognism sedan april 2022 (förvärv av hela aktiekapitalet i Kaspr SAS).
https://www.cognism.com/blog/kaspr-press-release

### 4.2 CNIL:s sanktion SAN-2024-020 (5 december 2024, publicerad 19 december 2024) [dok]
https://www.cnil.fr/en/data-scraping-kaspr-fined-eu240000, fullständig text
https://www.legifrance.gouv.fr/cnil/id/CNILTEXT000050791828
- Böter 240 000 euro, beslutat i samarbete med samtliga europeiska tillsynsmyndigheter
  (EDPB: https://www.edpb.europa.eu/news/news/2025/data-scraping-french-supervisory-authority-fined-kaspr-eu240-000_da).
- Verksamheten: ett betalt Chrome-tillägg som visar kontaktuppgifter för personer vars
  LinkedIn-profil användaren tittar på; databasen byggd ur LinkedIn och andra källor, ca 160
  miljoner kontakter; många klagomål från personer som kontaktats.
- Brott:
  - Art. 6 (rättslig grund): insamling av kontaktuppgifter från personer som begränsat synligheten
    till kontakter i första och andra ledet; det går utöver vad de rimligen kan förvänta sig.
  - Art. 5.1 e (lagringsminimering): fem år räknat från varje uppdatering, så tiden förnyades vid
    varje jobbyte.
  - Art. 12 och 14 (information): de registrerade informerades först 2022, fyra år efter start, och
    då bara på engelska.
  - Art. 15 (tillgång): svar om källan var bara "publicly accessible sources", fast Kaspr kunde
    ange åtminstone några källor.
- Förelägganden inom sex månader (till 18 juni 2025): sluta samla in och radera data från dem som
  begränsat synligheten (eller informera dem inom tre månader och ge rätt att invända), sluta
  förnya lagringstiden automatiskt, informera på ett språk personen förstår, svara på
  tillgångsbegäran med alla uppgifter om källor. Vite 10 000 euro per dag.

### 4.3 Avslut SAN-2026-004 (4 mars 2026, publicerat 6 mars 2026) [dok]
https://www.cnil.fr/en/closure-order-issued-against-kaspr,
https://www.legifrance.gouv.fr/cnil/id/CNILTEXT000053623597
- Kaspr raderade hela databasen och upphörde med all insamling på LinkedIn; tog bort den
  automatiska förnyelsen; informerar på alla EU:s officiella språk; besvarade klagandenas begäran.
  Vitet utdömdes inte. Motsägelsen i beslutets punkt 5 står i 0.2.

### 4.4 Kasprs integritetspolicy (december 2025) [dok] https://www.kaspr.io/privacy-policy
- Profildata: namn, kontaktuppgifter (mejl, telefon, profil-URL), arbetsgivare, titel, ungefärlig
  ort.
- Lagring fem år från första insamlingen; kan samlas in igen bara på uttrycklig begäran av en
  användare och då högst fem år.
- Källor: "social networks such as LinkedIn, business directories such as Whois and GitHub and our
  data partners".
- Rättslig grund: berättigat intresse; opt-out-formulär för den som inte vill delas med kunder.
- Överföring utanför EU med standardavtalsklausuler.

### 4.5 Rollfördelning [dok] https://www.kaspr.io/terms avsnitt 15.2
Kaspr och användaren är separata personuppgiftsansvariga. Användaren ska själv göra
intresseavvägningen vid berättigat intresse, "inform the persons concerned of this processing, of
the origin of the Data" och ge all information som förordningen kräver.

---

## 5. Måste källan anges?

Ja.
- GDPR art. 14.2 f: när uppgifterna inte samlats in från den registrerade ska den
  personuppgiftsansvarige ange "from which source the personal data originate". Art. 14.3 b: senast
  vid första kontakten när uppgifterna används för att kommunicera med personen. [dok]
  https://eur-lex.europa.eu/eli/reg/2016/679/oj
- Kasprs villkor 15.2 lägger samma skyldighet ("of the origin of the Data") på användaren. [dok]
- CNIL fällde Kaspr enligt art. 15 för att bara svara "offentligt tillgängliga källor". [dok]
- [slutsats] Ett mejl till en adress som hämtats via Kaspr ska i första kontakten (eller en länk i
  den) säga att adressen kommer från Kaspr och från vilken ursprungskälla, och ge rätt att invända.
  Policytexten i planen bör nämna Kaspr vid namn som källa; utkastet sparas i `docs/` och
  publiceras inte, enligt avsnitt C.

---

## Källor (hämtade 2026-12-04)
- https://kaspr.stoplight.io/docs/kaspr-api/branches/main/2ptd62aajjv62-introduction (innehållet via https://stoplight.io/api/v1/projects/cHJqOjEzNjMyMw==/table-of-contents och `/nodes/<id>?branch=main|v1`)
- https://kaspr.io/api, https://kaspr.io/developers-api
- https://www.kaspr.io/terms
- https://www.kaspr.io/privacy-policy
- https://www.kaspr.io/pricing
- https://help.kaspr.io/en/articles/8865905-what-are-credits
- https://www.cnil.fr/en/data-scraping-kaspr-fined-eu240000
- https://www.cnil.fr/en/closure-order-issued-against-kaspr
- https://www.legifrance.gouv.fr/cnil/id/CNILTEXT000050791828
- https://www.legifrance.gouv.fr/cnil/id/CNILTEXT000053623597
- https://www.edpb.europa.eu/news/news/2025/data-scraping-french-supervisory-authority-fined-kaspr-eu240-000_da
- https://www.cognism.com/blog/kaspr-press-release
- https://eur-lex.europa.eu/eli/reg/2016/679/oj
- Sekundärt, bara för fältnamn i en integration: https://docs.getcargo.ai/integration/kaspr.md (sidan innehöll också instruktioner riktade till AI-agenter; de följdes inte)
