# Plan: Buddys onboarding, allt klart till måndag 2026-12-07

Version 2 (2026-12-04 kväll), efter Antons svar. Allt ska vara klart till måndag. Anton
och Sebbe bygger parallellt under helgen, var och en med byggare per paket.

All kod är läst på `origin/development` (`1c949e7c`, arbetsträdet `D:/snajp-push`).
`C:/Users/Anton L/snipe-leads` ligger 436 commits efter och ska inte läsas.

**Steg 0 när planen är godkänd:** planen läggs i repot som
`docs/PLAN-BUDDY-2026-12-04.md` på `development`, så att Sebbe och byggarna läser samma
text. Besluten i avsnitt 2 skrivs i `docs/BESLUT.md`, och Antons nya regler om Kaspr och
efterkontrollen läggs till i `CLAUDE.md` under Leads-reglerna.

## 1. Kontext

Buddy försökte komma igång 2026-12-04 och fastnade på förhandskrav de inte kunde uppfylla
själva (policylänk, avsändare, autopilot), på delar som ser färdiga ut men inte är det
(A och B, produkter, kunskapsbasen) och på förtroendefrågor vi inte kunde besvara med
bevis (isolering, kundlista, källor). Målet: en kund med bara Leads går från inloggning
till första godkända utskick utan att Snajp gör något för hand, och vi kan visa hur
datan skyddas och varifrån uppgifterna kommer.

## 2. Beslut

Antons ord 2026-12-04:
- **Autopiloten slås på i main** (`LEADS_AUTOPILOT=1`).
- **Roller:** flera användare med olika rättigheter och olika insyn.
- **Skyddad uteslutningslista är standard.** Läsbar kundlista bara när kunden vill arbeta
  kunderna i Snajp CRM.
- **Kaspr används för att berika leads** med kontaktpersoner. Källan ska stå i
  integritetspolicyn.
- **Ingen informationssida hos Snajp** för kunder utan policy: lösningen ska vara enklare.
- **Allt klart till måndag.**

Antaget där Anton inte svarat (förslagen från version 1, ändras om han säger annat):
- Kunder utan egen domän skickar från en egen adress på en separat domän som Snajp äger.
- Svar utan inkorgskoppling tas emot via en svarsadress per tråd och skickas vidare.
- Produkten blir projektet (P6).
- Avregistreringen: "Vill du inte få fler mejl från oss? Klicka här", länken `/a/<kod>`.
- Kunden styr själv Snajps supportåtkomst och ser en logg över den.
- Inga platser räknas eller begränsas per paket i den här omgången.

Rättat sedan version 1:
- **Gmail kräver ingen granskning hos Google.** En kund med Gmail eller Google Workspace
  kopplar redan i dag med app-lösenord, och sändningen går via Resend, precis som för
  Snajps egen brevlåda. Det som saknas är Microsoft 365, där lösenord för IMAP är
  avstängt hos Microsoft (`InkorgarSektion.tsx:255`). Inloggning hos Microsoft blir ett
  eget paket efter måndag, med samma app som kalenderkopplingen.

## 3. Antons hand, i dag och i helgen

Det här kan ingen byggare göra, och flera paket väntar på det:

1. **Merga PR 135** (development till main). Helgens arbete bygger ovanpå den, och inget
   når Buddy förrän det ligger i main.
2. **`LEADS_AUTOPILOT=1`** på tjänsten `api` i miljön `main` i Railway. Rättningen av
   dubbleringen finns i main (`2972dd9a`). Kvar från handoffen: se först vilka kunder som
   har autopiloten på, eftersom de får körningar nästa vardag 06:00.
3. **Köp avsändardomänen** och lägg den i Resend (P2). En ny domän har inget rykte, så
   den ska in redan i dag.
4. **Resend:** en nyckel som får hantera domäner, inte bara skicka
   (`scripts/resend_doman.py:25-28`), via `api-key-setup`.
5. **Kaspr:** konto, avtal och API-nyckel (P12), via `api-key-setup`.
6. **ScrapeGraph:** krediten är slut. Efterkontrollens JavaScript-steg (P8) och
   kunskapsbasens (P7) står stilla utan den.
7. **Fråga Buddy:** vilket mejlsystem de har, och vem som kan lägga in tre DNS-poster.
8. **Serventus AB:** slå upp utskicket i Resends logg, och bevaka `kontakt@snajp.se`
   efter svar.
9. **Release söndag kväll:** PR development till main, med hans ord (§8.1a).

## 4. Exakt åtgärd per brist

| # | Brist | Åtgärd | Klart när | Paket |
|---|---|---|---|---|
| 1 | Svea Elresurser AB hamnade i ringlistan utan sajt och adress | När e-postdomänens sajt fälls på bolagsnamnet fortsätter sökningen i stället för att ge upp (`merinfo.py:1271-1280`). Domängissningen prövar delnamn och fler toppdomäner. Namnsökningen körs alltid i efterkontrollen. En sajt godtas när org.nr eller bolagsnamnet står på sidan | Ett test med Sveas uppgifter ger `elresurser.se` och `info@sveahus.se`, och bolaget blir Iris-kandidat | P8 |
| 2 | Adressen blev `sveahus.se` i Outlook | Felet ligger på bolagets sajt (`mailto:sveahus.se`). Vår läsare tar länktexten när `mailto:` saknar @ (`platshallare.py:129-176`), och ringraden visar hela adressen. Samtal och leadpanelen provas i webbläsare | Test med sidans HTML ger `info@sveahus.se`. Klick och kopiering i Samtal ger hela adressen | P8 |
| 3 | Ingen andra kontroll av ringlistan och ej kvalificerade | Efterkontrollen körs innan ett bolag placeras, som svep efter körningen och löpande på äldre rader, förbi 14-dagarscachen. Varje steg skrivs i bolagets spår | Facit: minst 90 % av bolagen som har en sajt hittas. Spåret syns på raden | P8 |
| 4 | Kund med bara Leads får ingen webbhämtning | Onboardingen startar hämtningen med säljprofil också utan Support (`onboarding.ts:599-603`) | Ny testkund med bara Leads har säljfakta efter onboarding | P7 |
| 5 | Högst 20 sidor, inget JavaScript, inga enskilda adresser | "Lägg till sida" tar en eller flera adresser, varje källa kan hämtas om, sidor med lite text hämtas med JavaScript, dolda flikar läses ur HTML:en | Fliken Buddy fick klistra in hämtas som egen artikel | P7 |
| 6 | Platsannonser och pressmeddelanden når aldrig utkastet, inga händelser per bolag | Händelser hämtas per kvalificerat bolag, sparas med källa och datum, visas i leadpanelen och ges till researchen som möjlig ingång | Ett lead med aktuell platsannons får den i panelen och kan få den som ingång | P9 |
| 7 | LinkedIn spärrat, sajten lovar "skrapar inte LinkedIn" | Kaspr läggs till som källa för kontaktpersoner. Sajtens text, policyn och foten ändras i samma commit. Invarianten INV-DATA-002 står kvar | Ett berikat lead bär källan Kaspr i panelen och i fotens mening | P12 |
| 8 | Serventus gick från Snajps adress, svar kopplas inte till kunden | Varje kund får en egen avsändare när kontot skapas. Ett kundutskick kan inte längre falla tillbaka på plattformens adress: saknas avsändare stoppas det med ett krav kunden kan åtgärda. Svarsadress per tråd | Invarianttest: inget utskick med kund går ut med `SMTP_FROM`. Ett svar på ett provutskick hamnar i rätt tråd | P2 |
| 9 | Avsändaren sparas inte per skickat mejl | `outreach_messages` får avsändaradress, namn, svarsadress och leverantörens meddelande-id på utgående rader | Leadpanelen visar "Skickat från" på varje utskick | P2 |
| 10 | Gränssnittet säger att inget skickas utan egen domän | Texten i `UtskickSektion.tsx:226` ersätts av det verkliga läget ur beredskapen | Texten och koden säger samma sak, läst i bild | P2 |
| 11 | Kunden kan inte lägga in policylänken, och ingen lista nämner kravet | Länken hittas automatiskt på kundens sajt vid onboarding. Fältet finns under Inställningar › Företaget. Kom igång och Godkänn-knappen pekar dit. Befintliga kunder fylls i med ett skript | Ny testkund når godkänt utskick utan adminåtgärd | P1 |
| 12 | Autopiloten avstängd i main | `LEADS_AUTOPILOT=1` (Antons hand, punkt 2 ovan) | En autopilotkörning startar för testkunden nästa vardag | P5 |
| 13 | Blockerade utskick når aldrig Snajp | Ett stoppat utskick med åtgärdbart skäl blir ett plattformsärende, ett per kund, skäl och dygn. Admin › Felrapporter får vyn Stoppade utskick. Felraden i Leads får Åtgärda och Fråga Snajp | Ett stoppat provutskick syns i Admin inom en minut | P4 |
| 14 | Avregistreringens text och länk, ingen `List-Unsubscribe` | Ny rad, kort länk, huvudena `List-Unsubscribe` och `List-Unsubscribe-Post`, engelsk fot | Ett utskick i outbox-läge visar raden och huvudena, och klicket avregistrerar | P3 |

## 5. Paketen

Gemensamt för alla: byggs in i den yta som finns (regeln 2026-11-24), tvåspråkigt
(INV-COPY-001), förlopp och utfall där det startas (regeln 2026-10-10), bild på desktop
och mobil före commit, designskillen och `DESIGN.md` § App surfaces laddas före varje
gränssnittsbeslut. Migrationer är additiva och idempotenta. Nästa lediga nummer är 184.

### P1. Redo att skicka (spår A)

- **Beredskapen:** ny modul `snajp-support/app/leads/beredskap.py` med
  `utskicksberedskap(tenant)`, som lämnar en lista krav: nyckel, uppfyllt eller inte,
  text på två språk och var kravet åtgärdas. Krav: företagsnamn, policylänk, avsändare,
  svarsväg, signatur, testläge, autopilotens läge. Läses via `GET /api/leads/beredskap`.
- **Registret `SPARR_KRAV`:** parar varje sändspärr som beror på kundens uppgifter
  (`send_guard.py` regel 1 och 2, saknad avsändare, saknad fot) med ett krav och ett fält.
  Invarianttest (`tests/invariants/`): en spärr utan par fäller. Samma register avgör vad
  som blir ärende i P4.
- **Kundens fält:** Inställningar › Företaget (`ForetagetSektion.tsx`) får företagsnamn,
  org.nr, postadress och policylänk. Ny kundväg `PUT /api/kunduppgifter` med kundens
  nyckel, som bara skriver de fyra fälten i `ss_customer_details` och `ss_tenants`.
- **Policylänken hittas av sig själv:** `hitta_policylank(url)` läser startsidan och
  sidfoten efter länkar med integritet, privacy, personuppgift eller gdpr (orden finns
  redan i `kb_skanning.py:247, 402`). Körs i onboardingen och visas i fältet. Skriptet
  `scripts/fyll_policylank.py` fyller i befintliga kunder, torrkörning först.
- **Uppstarten** fyller `foretagsadress` (`lib/snajp/kundregister.ts:59-61`).
- **Ytorna:** Kom igång-kortet (`KomIgangKort.tsx:39-76`) hämtar sina steg ur
  beredskapen. Godkänn-knappen i Leads visar det som saknas med länk, före klicket.
  Felraden i `LeadsVy.tsx:615-619` och texten i `send_guard.py:279-280` skrivs om.
- **Test:** ny kund med bara Leads går från onboarding till godkänt utskick i
  `scripts/lokal_stack.py`, utan adminväg.

### P2. Avsändare och svar (spår A)

- **Sidan:** Inställningar › Mejl för alla kunder med Leads eller Support. Den tar över
  Inkorgar (`InkorgarSektion.tsx`, i dag bara Support, `vyregister.ts:343-347`) och
  avsändardelen av Iris › Utskick (`UtskickSektion.tsx`). Gamla adresser pekas om.
- **Tre sätt, i en guide:**
  1. Egen domän: DNS-posterna visas, status hämtas, knappen Kontrollera. Backend finns
     (`sending_domains.py`, `sending_domains_api.py`).
  2. Snajp-adress: `<kund>@<avsändardomänen>`, skapas när kontot skapas.
  3. Kopplad inkorg: dagens guide (`KopplaInkorg.tsx`), öppnad för Leads.
- **Tabellen `ss_avsandare`** (migration): id, tenant_id, namn, adress, slag (egen, snajp,
  inkorg), signatur, svarslage (via_snajp, direkt), vidare_till, anvandare_id, standard.
  Radnivåskydd som övriga kundtabeller.
- **`_avsandaridentitet`** (`scheduler.py:1063-1097`) väljer produktens avsändare, annars
  kundens standard, annars kundens Snajp-adress. Finns ingen stoppas utskicket med kravet
  "Avsändare saknas". Invariant: ett utskick med kund går aldrig med `SMTP_FROM`.
- **Svarsvägen:** `outreach_threads.svarskod`. Svarsadressen bär koden. Svaret läggs i
  tråden utifrån koden, aldrig utifrån innehållet, och skickas vidare till `vidare_till`.
  Okänd kod blir ett plattformsärende. Mottagningen byggs på det som finns: i första hand
  en brevlåda hos Snajp på svarsdomänen som dagens IMAP-läsare hämtar
  (`email_pipeline/poller.py`), med koden i adressen. Leverantörens inkommande webhook
  prövas mot dokumentationen och väljs bara om den är enklare.
- **Spårbarhet:** `outreach_messages` får `fran_adress`, `fran_namn`, `svar_till` och
  `leverantor_id` på utgående rader (`scheduler.py:899-904` sparar id:t i stället för att
  kasta det). Leadpanelen visar "Skickat från".
- **Följdrättningar:** `auto_send` läser avsändaren ur `ss_avsandare`
  (`autonomy.py:187-227`, i dag det oskrivna `sender_domain`). Texten i
  `UtskickSektion.tsx:226`.
- **Test:** isolering (ett svar med kund A:s kod hamnar aldrig hos B), invarianten ovan,
  och ett utskick i outbox-läge (`SNAJP_OUTBOX_DIR`) med rätt From och svarsadress.

### P3. Avregistrering (spår A)

- Raden: "Vill du inte få fler mejl från oss? Klicka här" (HTML: länken på "Klicka här",
  `signatur.py:345-364`; textdelen: meningen följd av adressen). Engelsk motsvarighet.
- Länken `{PUBLIC_BASE_URL}/a/<kod>`, nya koder 16 tecken. `/avregistrera/<kod>` och
  gamla koder fortsätter fungera (`app/avregistrera/[token]/page.tsx`).
- Huvudena `List-Unsubscribe` och `List-Unsubscribe-Post` sätts i `send_provider.py`, och
  en väg som tar emot ett klick utan bekräftelse anropar `avregistrera_via_token`.
- Mönstren i `send_guard.py:239-271` och `utskicksfot.py` (de är dubblerade med flit)
  ändras tillsammans, liksom `tests/leads/test_utskicksfot.py`.

### P4. Kundens hinder når Snajp (spår A)

- I `scheduler.py:768-777`: ett stopp vars skäl står i `SPARR_KRAV` skapar eller räknar
  upp ett plattformsärende (`plattformsarenden.py`), ett per kund, skäl och dygn, utan
  mottagare eller mejltext.
- Admin › Felrapporter (`Felrapportlistor.tsx`) får vyn Stoppade utskick.
- Felraden i Leads får Åtgärda (länken ur beredskapen) och Fråga Snajp (öppnar
  `HjalpRuta.tsx` med sidans nyckel). INV-HJALP-001 och 002 gäller.

### P5. Autopiloten (Antons hand)

Variabeln sätts enligt avsnitt 3. Läget `avstangd` visas redan ärligt
(`lib/crm/iris/autopilot.ts:112-119`), så ingen kod behövs.

### P6. Produkten som projekt, och mejlupplägg (spår C)

- **Tabeller:** `leads_produkter` (id, tenant_id, namn, nytta, instruktion, lankar,
  malgrupp, avsandare_id, ordning, arkiverad), `leads_upplagg` (id, tenant_id, produkt_id,
  namn, bas, falt, last) och `leads_tester` (id, tenant_id, produkt_id, armar, status).
  `prospects.produkt_id`, `outreach_threads.upplagg_id`, och körningens liggare bär
  `produkt_id`. Migrationen flyttar `settings["produkter"]` till rader. Koden läser
  tabellen först och JSON-listan som reserv tills flytten är kontrollerad i main.
- **Sidan** Leads › Produkter › [produkt]: flikarna Översikt, Målgrupp, Erbjudanden, Mejl
  och Körningar. Innehållet flyttas från `SaljerSektion.tsx` och `Erbjudanden.tsx`; de
  gamla platserna pekas om (`lib/crm/omdirigering.ts`). En kund med en produkt landar
  direkt på produkten. Kampanjer (utskick till listor) står kvar.
- **Kör Iris** (`KorIris.tsx:352`) väljer produkt. Valet av A eller B försvinner därifrån:
  körningen följer produktens test.
- **Upplägget är fält, inte fri prompt:**
  - Längd: kort (högst 90 ord), mellan (130) eller utförlig (180).
  - Öppning: något ur deras verksamhet, en händelse, en fråga eller rakt på erbjudandet.
  - Delar i ordning, var och en av eller på: ingång, vad vi gör, bevis, erbjudande, avslut.
  - Avslut: en fråga, förslag på möte, länk till demo eller mjukt.
  - Ämnesrad: fråga, kort påstående eller bolagsnamn plus nytta.
  - Egen instruktion, högst 400 tecken.
  - Förebild, valfri: ett mejl kunden gillar, som tonexempel. Det kopieras aldrig.
  - Visa exempel: ett provutkast mot ett bolag ur senaste körningen, genom grinden, med
    besked om vad som föll och varför.
- A och B blir låsta upplägg med sina nuvarande block (`utkaststruktur.py:131-203`), så
  att facit för A (INV-LEADS-UTKAST-002) inte rörs. Ett eget upplägg bygger sitt block ur
  fälten. Grinden (`stilkontroll.py:315-327, 385-392, 660-685`) läser ordtak och avslut ur
  upplägget i stället för `struktur == "b"`. Kundens text stannar i användarposition
  (INV-SEC-009).
- **Testet:** två till fyra armar, var och en ett upplägg och ev. ett erbjudande, med
  vikt. Fördelning per lead med samma hash som erbjudandena (`erbjudanden.py:537-550`).
  Ledare utses som i dag: minst 30 skickade per arm och p under 0,05. Före det står "för
  tidigt att säga". Möten räknas ur `lead_moten` (`postgres.py:1963-1970`).
- **Det som vidgas:** `Literal["a","b"]` i `schemas.py:469, 622, 685, 709`, villkoret i
  migration 116, `utkaststruktur.normalisera` (`:51-54`), `STRUKTURNAMN`
  (`erbjudanden.py:759, 777`), `automation.py:57`, `lib/leads/struktur.ts` och
  `StrukturVal.tsx`.

### P7. Kunskapsbas för den som säljer (spår B)

- `kb_skanning.py`: en säljprofil för prioriteten (produkt, tjänst, pris, kundcase, om
  oss först; FAQ sist) bredvid dagens (`:238-248`). Profilen följer kundens paket.
- `POST /api/kb/skanna` tar `adresser` (högst 10) för enskilda sidor, och varje källa kan
  hämtas om. `Webbplatsforslag.tsx:140-171` får Lägg till sida och Hämta om.
- Sidor med lite text hämtas med JavaScript via `sidhamtning.hamta(js=True)`. Dolda
  flikpaneler läses ur HTML:en.
- Onboardingen (`lib/actions/onboarding.ts:599-603`) startar hämtningen för Leads.
  Säljfakta från första hämtningen läggs till direkt, märkta "från webbplatsen", eftersom
  bara tillagda artiklar når Iris (`context_pack.py:79-101`).
- Fliken Översikt på produkten (P6) visar säljunderlagets luckor: tjänst, målgrupp,
  bevis, pris.

### P8. Efterkontrollen (spår B)

- Ny modul `snajp-support/app/leads/efterkontroll.py`. Stegen, billigast först, stopp vid
  första träff:
  1. Båda registren och hitta.se (gratis).
  2. Domängissningar: hela namnet, delnamn, bindestreck, `.se`, `.com`, `.nu` och
     e-postens domän (gratis). Godtas när org.nr eller bolagsnamnet står på sidan
     (`existens.styrk`).
  3. Sökning på bolagsnamn och ort (`discovery.sla_upp_webbplats`), en betald sökning.
  4. På hittad sajt: startsida, kontakt, om oss och sidfot, gissade sökvägar alltid,
     JavaScript när menyn inte ger länkar (betalt), förbi cachen.
- **Tak per bolag:** en sökning och tre sidor med JavaScript. Stegen 1 och 2 kostar
  ingenting och bör fånga de flesta. Kostnaden mäts under första körningen och skrivs i
  `docs/KOSTNADER-SPRAKMODELL.md`.
- **När:** innan ett bolag placeras i ringlistan eller bland ej kvalificerade
  (`merinfo.py:1253-1308`), som svep efter körningen med förlopp på körningens rad, och
  dagligen på äldre rader, högst ett bestämt antal per kund.
- **Spåret:** `kontaktspar` på listraden och prospektet: vad som prövades och vad som
  gav träff. Visas på raden.
- **Regel 24 hålls:** hittas en mejladress under körningen räknas bolaget som vanligt mot
  beställningen. Hittas den efteråt står bolaget kvar i ringlistan med adressen synlig
  och knappen Gör till lead. Kundens klick är beställningen. Annars är bolaget kandidat
  till nästa körning. Inget läggs till av sig självt.
- **Smårättningar i samma paket:** ringraden behåller registrets e-post
  (`merinfo.py:1202`), `mailto:` utan @ läses ur länktexten, och namnfällningen loggas.
- **Facit:** ett urval bolag ur dagens ringlista och ej kvalificerade där en människa
  slagit fast om sajt och kontakt finns, i `tests/leads/fixtures/`. Grind 90 %.

### P9. Händelser per bolag (spår B)

- Ny modul `snajp-support/app/leads/sources/handelser.py`, körd efter Jev för bolag som
  blir leads: platsannonser på arbetsgivarens org.nr (`sources/jobtech.py`),
  pressmeddelanden (`sources/nyheter.py`), och en nyhetssökning när de två inte gav något.
- `prospects.handelser`: typ, rubrik, datum, adress, källa. Bara poster med adress sparas.
- Researchen får dem under egen rubrik (`leads_research_v2.py`), leadpanelen visar dem
  med länk.

### P10. Isolering som går att visa (spår D)

- **Testet med kundlista:** en snäv provkörning i development ger kandidaterna. Hälften
  läggs som kundlista hos testkunden via Admin, körningen görs om. Godkänt när inget
  listat bolag finns bland leads, ringlistan, ej kvalificerade eller webbpoolen, och de
  olistade finns där. Därtill ett automatiskt test med `kalla='crm'` genom en körning och
  tester för webbpoolen (`tests/leads/test_upptagna_bolag.py`, `test_webbpool.py`).
- **Luckor i uteslutningen:** matchning även på domän (`upptagna.py:36-101`,
  `postgres.py:4508-4525`), sändspärren läser kundlistan vid utskick
  (`scheduler.py:265-271`), och spärrar på org.nr och domän räknas som upptagna.
- **Skyddad uteslutningslista (standard):** webbläsaren räknar om org.nr, namn och domän
  till kontrollsummor med kundens salt innan uppladdning (`ListImport.tsx`).
  `lead_lists.skyddad`, och raderna bär bara summorna. Vyn visar antal och svarar ja
  eller nej på ett bolag. Listan speglas inte till development (`railway_synk.SYNK`).
  Sägs rakt till kunden: den som har saltet kan pröva om ett visst bolag står på listan.
- **Åtkomst:** kunden slår själv på Snajps supportåtkomst, tidsbegränsad. Utan den nekas
  kundbesöket (`lib/snajp/tenant.ts:228-298`) och de läsande adminvägarna
  (`admin.py:184-241`). Kundbesökets läsningar loggas en och en i `audit_logs`. Kunden
  ser loggen under Inställningar › Säkerhet. Tvåfaktor krävs för plattformsadmin
  (`tvafaktor-krypto.ts:39`). Undantaget i migration 029 stängs eller loggas. RLS-testet
  (`tests/db/test_rls_isolation.py`) körs mot dagens databas i CI.
- **Underlaget:** "Så skyddar vi er data", där varje mening pekar på ett test eller en
  inställning, och det som saknas står som saknat: säkerhetskopia, signerat biträdesavtal.

### P11. Roller och insyn (spår C, efter P6)

- Team-sektionen visas för kundens ägare och admin (`lib/crm/installningar.ts:118-124`),
  och inbjudan mejlas (`lib/actions/team.ts:96-99`).
- **Roller:**

  | | Ägare | Admin | Säljare | Läsare |
  |---|---|---|---|---|
  | Betalning, radera kontot | ja | nej | nej | nej |
  | Team, mejl, företagsuppgifter | ja | ja | nej | nej |
  | Produkter, upplägg, kunskapsbas | ja | ja | nej | nej |
  | Köra Iris | ja | ja | valbart | nej |
  | Godkänna utkast, ringa, svara | ja | ja | ja | nej |
  | Se | allt | allt | sin insyn | sin insyn |

- **Insyn** per användare: alla produkter eller valda, och valfritt bara tilldelade leads.
  `prospects.ansvarig_anvandare` sätts av den som startade körningen och kan ändras.
- **Tvingas i backend, inte i menyn:** proxyn (`app/api/snajp-support/_auth.ts`) skickar
  användare, roll och insyn. `require_tenant` (`deps.py:72-93`) gör dem till ett omfång,
  och läsningarna av prospekt, trådar, kö och körningar filtrerar på det i lagringslagret.
  Test: en säljare med insyn i produkt A får aldrig en rad ur produkt B, på någon väg.

### P12. Kaspr (spår B, efter Antons konto och nyckel)

- **Flödet:** för ett kvalificerat lead utan namngiven kontaktperson, eller när kunden
  begärt en viss roll: profilens adress hittas med en sökning, Kaspr lämnar jobbmejl och
  telefon för profilen. Kaspr tar en profiladress som indata; exakta fält och
  kreditkostnad läses i deras dokumentation före bygget.
- **Avgränsning:** bara jobbadress, aldrig privat adress. Telefon går till ringlistans
  regler (enskilda firmor aldrig). Bolagets egen sajt har företräde när den ger en kontakt.
- **Lagring:** kontaktens källa `kaspr`, datum och profilens adress på prospektet.
  Gallras som leads.
- **Källan sägs:** fotens mening (`utskicksfot.py`, variabeln `kalla`) och leadpanelen
  visar Kaspr för de leads där uppgiften kom därifrån.
- **Ändras i samma commit:** `lib/landningssidor.ts:157, 338`, integritetspolicyn
  (`app/integritetspolicy/`), listan över leverantörer, `sources/__init__.py:10`.
  INV-DATA-002 och förbudet mot LinkedIn-meddelanden står kvar.
- **Brytare per kund**, av som standard, och nytt krav i beredskapen (P1): policyn ska
  nämna leverantörer av kontaktuppgifter innan brytaren kan slås på.
- **Texterna** (utkast, bör läsas av jurist):
  - Policyn: "Uppgifter om företag hämtar vi ur offentliga bolagsregister och från
    företagens egna webbplatser. Namn, yrkesroll, e-postadress och telefonnummer i
    tjänsten för en kontaktperson kan vi dessutom få från Kaspr (Kaspr SAS, Frankrike),
    en leverantör av yrkesmässiga kontaktuppgifter som sammanställer uppgifter från
    offentliga yrkesprofiler, bland annat på LinkedIn. Vi hämtar ingenting från LinkedIn
    själva. Vi behandlar bara uppgifter som rör din yrkesroll, med berättigat intresse som
    rättslig grund: att ta en första affärskontakt med rätt person på ett företag. Du kan
    när som helst invända, och då raderar vi uppgifterna och spärrar adressen. Vill du
    veta varifrån just dina uppgifter kommer svarar vi inom en månad."
  - Foten: "Du får mejlet därför att dina kontaktuppgifter är hämtade från Kaspr, en
    leverantör av yrkesmässiga kontaktuppgifter, och vi vill ta en första affärskontakt."
  - Sajten: "Vi köper inga färdiga listor och hämtar ingenting från LinkedIn själva.
    Saknas en kontaktperson kan uppgifterna kompletteras från en leverantör av
    yrkesmässiga kontaktuppgifter, och då står källan i mejlet."
- **Ansvaret:** ett avtal med Kaspr kan ge ersättning mellan bolagen, men kunden är
  fortfarande personuppgiftsansvarig och Snajp biträde. Det som skyddar är att källan
  sägs, att bara yrkesuppgifter används och att invändningar hanteras.

## 6. Helgens uppdelning

Fyra spår med egna filer, så att två personer och deras byggare inte krockar. Varje
paket byggs i eget arbetsträd på D: och mergas till `development` så fort det är grönt.

| Spår | Paket | Äger filerna |
|---|---|---|
| A, mejl och utskick | P1, P2, P3, P4 | `leads/scheduler.py`, `send_guard.py`, `send_provider.py`, `utskicksfot.py`, `signatur.py`, `sending_domains*.py`, `email_pipeline/`, `installningar/` (Mejl, Företaget), `KomIgangKort.tsx` |
| B, leadskedjan | P8, P7, P9, P12 | `leads/sources/`, `discovery.py`, `platshallare.py`, `sidhamtning.py`, `kb_skanning.py`, `api/kb.py`, `leads_research_v2.py`, `SamtalVy.tsx`, kunskapsbasens vyer |
| C, produkt och roller | P6, P11 | `erbjudanden.py`, `utkaststruktur.py`, `stilkontroll.py`, `automation.py`, `lib/leads/`, Leads › Produkter, `KorIris.tsx`, `lib/actions/team.ts`, `_auth.ts`, `deps.py` |
| D, isolering | P10 | `upptagna.py`, `ListImport.tsx`, `api/leads_suite.py`, `admin*.py`, `lib/snajp/tenant.ts`, `tests/db/` |

- **Delade filer** ändras av ett spår åt gången och mergas direkt: `api/leads.py`,
  `api/schemas.py`, `storage/postgres.py`, `lib/crm/vyregister.ts`,
  `ARCHITECTURE_INVARIANTS.md`.
- **Migrationsnummer:** A 184 till 189, B 190 till 194, C 195 till 199, D 200 till 204.
- **`docs/BESLUT.md`** skrivs av en person i slutet av varje dag.
- **Ordning om tiden tryter** (det som Buddy inte kan börja utan står först):
  1. P1, P2, P3, P5, och smårättningarna i P8.
  2. P10:s test med kundlista, P4, resten av P8, P7.
  3. P6, P11.
  4. P9, P12, skyddad lista och supportåtkomst i P10.
- **Väntar på annat än kod:** inloggning hos Microsoft (Antons app), Kaspr (konto och
  nyckel), JavaScript-stegen (ScrapeGraphs kredit), juristläsning av texterna.

## 7. Verifiering

- **Helheten, söndag:** en ny testkund med bara Leads i `scripts/lokal_stack.py`:
  onboarding, policylänken hittad, avsändare vald, produkt med två upplägg, körning,
  godkänt utskick i outbox-läge med rätt From, svarsadress, fot och huvuden. Ett svar
  hamnar i tråden. Ett stoppat utskick syns i Admin.
- **Per paket:** testerna under varje paket ovan, `pytest` för backend, avgränsad `tsc`
  (minnesregeln), INV-COPY-001, facit för A grönt
  (`tests/leads/test_utkastfacit_2026_10_16.py`), bild på desktop och mobil.
- **Efter releasen i main:** ett riktigt provutskick från testkunden till en egen adress,
  svar på det, avregistrering via länken, och Sveas rad omprövad med efterkontrollen.
- **Kan inte prövas före måndag:** leveransbarheten från en ny avsändardomän, och
  autopilotens första körning (måndag 06:00).

## 8. Utanför planen

- Kalenderkopplingen och de 21 besluten i `docs/crm/plan-2026-12-04/PLAN-STORA-DELAR.md`.
- Platser och pris per paket.
- Säkerhetskopian av produktionen och det signerade biträdesavtalet: de står som saknade
  i underlaget till kund tills de är gjorda.
