# Statusrapport: det nya gränssnittet till main som /dashboard och /admin

**Mål:** allt klart för merge till `main`, med det nya gränssnittet på `/dashboard` och `/admin`.
**Uppdateras löpande** av agenten som driver arbetet. Senast uppdaterad: 2026-12-03, natt, efter genomgångarna som testkund och som plattformsadmin. **Läget: förberett för Antons merge.**
**Gren:** `crm-arbete` (PR 131 mot `main`). Besluten med Antons ord: `docs/BESLUT.md`, posten 2026-12-03 överst.

## Läget i en mening

Allt Anton beställt är byggt, granskat och pushat. Två inloggade genomgångar i `development` är gjorda, som
nyskapad testkund (avsnitt F) och som plattformsadmin (avsnitt G): de fann tio fel, som är rättade och sedda
live. Efter Antons besked "påbörja inget nytt utan förbered för merge" görs inget mer: PR 131 väntar på Antons
granskning och merge. Det som inte är kört står under Inte verifierat.

## Kontroller, senast körda

| Kontroll | Utfall | När |
|---|---|---|
| Hela typkontrollen | 0 fel | 2026-12-03, på slutläget |
| Nodtester (`npm test`) | 1 093 av 1 093 | 2026-12-03, på slutläget `cad1ec2b` |
| Tester i roten | 1 581 gröna, 122 överhoppade | 2026-12-03, på slutläget `cad1ec2b` |
| Backendens hela svit | 5 711 gröna, 112 överhoppade | 2026-12-03, på slutläget `cad1ec2b` |
| Verify på GitHub | Grön på senaste pushen (sammanslagningen med development) | 2026-12-03 |
| Migrationerna 172 och 173 mot Postgres | Körda i `development` av jobbet `migrera`, gröna | 2026-12-03 |
| `development` kör grenen | Ja, webben och api är ute. Adresserna prövade utan inloggning: gamla adresser leder vidare, `/gamla/...` nås inte | 2026-12-03 |
| Kört inloggat mot riktig backend | **Ja, som nyskapad testkund** (Duo, Testa först): onboardingen, en körning, utkastet, testchatten till gränsen, Hämta testmail, inställningarna, gamla länkar. Se avsnitt F | 2026-12-03 |
| Testlägets spärrar mot riktig backend, förbi gränssnittet | Sjätte meddelandet 429, inkorgssynk, koppling av inkorg och integration 403, 6 leads och 26 listrader 422, supportsvaret 403. Ingen plats drogs | 2026-12-03 |


## Varje sak Anton bett om i sessionen

Lägen: **Klart** (byggt, granskat där det står, sett i bild) · **Byggt** (klart i kod, något återstår att
se eller granska) · **Pågår** · **Återstår** · **Väntar på Anton**.

### A. Adresserna och flikarna

| # | Beställning | Läge | Kvar |
|---|---|---|---|
| A1 | Det nya ersätter `/dashboard` och `/admin` helt, utan `/crm` i adressen | Byggt, oberoende granskat, sex fynd rättade | Köras inloggat |
| A2 | Gamla adresser leder vidare (`/crm/...`, `/settings/...`, gamla flikar och länkar i skickade mejl) | Byggt, med test för varje rad och mot slingor | Prövas i webbläsare |
| A3 | Alla kunder byter samtidigt. En nödbroms (`GAMLA_GRANSSNITTET=1`) visar dagens app en release till | Byggt, beskrivet i `DEPLOY.md`. Prövad utan inloggning: med bromsen på leder nya adresser till närmaste sida i dagens app | Dagens app bakom bromsen är inte körd inloggad |
| A4 | Alla flikar från dagens app, också Admin-översikten | Byggt. Jämförelsen: 91 poster, 78 fanns, 9 utgår, resten byggda (`docs/crm/FLIKJAMFORELSE-2026-12-03.md`) | Inget |
| A5 | Snabbsöket under Testkörningar i admin (saknades) | Klart | |
| A6 | Felrapporter, demoförfrågningar och eskalerade ärenden per kund på Admin-översikten (saknades) | Byggt, sett i bild | Oberoende granskning |
| A7 | Att göra i menyn | Klart, utan räknare tills backenden har en lätt räkneväg | |
| A8 | Agenter kunden inte har: mörklagda och låsta i menyn, med en sida om erbjudandet. Kvitton säger "Kommer snart" | Klart, sett i bild | |
| A9 | Inloggningen och återställningen | Klart, sett i bild: dagens sidor ligger på `/login` och `/auth/reset`, som onboardingen. **Agentens val**, eftersom inloggningen leder rakt in i onboardingen som Anton ville behålla. Den nya formen står kvar i förhandsvisningen | Anton säger till om han hellre vill ha den nya (bilderna `inloggning-1440.png` och `broms-inloggning-1440.png` i `docs/crm/bilder/steg7/`) |
| A10 | Onboardingen behåller dagens utseende, med valet inlagt där kryssrutan stod | Klart, sett i bild | Paketsteget inte sett i bild |

### B. Demon

| # | Beställning | Läge | Kvar |
|---|---|---|---|
| B1 | `/demo` öppen med båda agenterna och exempeldata | Klart | |
| B2 | `/demo/bara-leads` och `/demo/bara-support` borta. En produkt visas bara för kunder med vald produkt, automatiskt | Klart, med servergrind och test | |
| B3 | Demons banderoll med två vägar: starta provperioden, skapa testkonto | Klart, sett i bild | |

### C. Testkunden

| # | Beställning | Läge | Kvar |
|---|---|---|---|
| C1 | Inget skickas och inga riktiga kopplingar i testläget | Byggt, oberoende granskat, åtta fynd rättade. Ingen väg förbi spärren funnen | Postgres-vägarna är inte körda |
| C2 | 10 körningar per dygn, högst 5 leads per körning, 25 rader per lista | Byggt, med test för samtidiga starter | |
| C3 | 10 supportärenden per dygn, för sig | Byggt, oberoende granskat, fynden rättade | Anton får säga om det ska vara en gemensam pott |
| C4 | Högst 5 meddelanden per supportärende | Byggt, oberoende granskat, sett i bild | |
| C5 | Tydligt i onboardingen, banderollen och körningarna, med vägen till provperioden | Klart, sett i bild (bred och telefon) | |
| C6 | Antons ordalydelse för de två valen | Klart, ordagrant | |
| C7 | Låsta ytor: Kanaler, Integrationer, Inkorgar, Synk, Utvecklare, Automation. Export och kopiering låsta | Byggt, oberoende granskat, sett i bild (Kanaler, Inkorgar, Utvecklare) | |
| C8 | Starta provperioden i samma arbetsyta, allt kvar, två månader från den dagen | Byggt, sett i bild. Migration 172 körd i `development` | Starten är inte körd inloggad |
| C9 | Adminens undantag för egna testkunder | Byggt, sett i bild | |
| C10 | "Pris avtalas innan provperioden tar slut", i texten under paketen | Klart | Villkorssidan och hjälptexten under Faktureringsadress är inte ändrade: till jurist |

### D. Kvitton, chatten och PR:erna

| # | Beställning | Läge | Kvar |
|---|---|---|---|
| D1 | Kvitton byggs inte vidare | Följt. Oberoende granskad för första gången: tio fel rättade, varav ett allvarligt (Rensa kunde radera fel period) | Rättningarna inte sedda i bild |
| D2 | Chattwidgetens stabilitet med i den stora PR:en | Klart och pushat (PR 129, 130 och 132) | |
| D3 | De två PR:erna blir en | Klart: PR 120 är stängd, PR 131 mot `main` bär allt och har ny beskrivning | |
| D4 | Förhandsvisningen visar PR:ens innehåll före mergen | Klart: miljön `crm` hos Railway bygger `crm-arbete` | |

### E. Det senaste

| # | Beställning | Läge | Kvar |
|---|---|---|---|
| E1 | Verifiera alla listade kopplingar så långt det går utan Anton | Klart så långt det går: 19 kopplingar, alla har nu tester, fyra fel rättade (`docs/crm/KOPPLINGAR-VERIFIERING-2026-12-03.md`). Värst: knapparna Fortsätt med Google och Microsoft kunde aldrig fungera, och Pipedrives nyckel skrevs i driftloggen | Ingen koppling är prövad mot den riktiga tjänsten: det kräver Antons konton (se nedan). Tre texter som lovar fel rättas nu |
| E2 | Demolänken i mejlen ska fungera och matcha mottagaren | Byggt: kedjan följd steg för steg, sex fel rättade (`docs/crm/SPARAD-LANK.md`). `/duo-demo` tappade besökstoken, en skanner som bara laddade sidan kunde räknas som besök, och ett besök godtogs utan föregående klick | Oberoende granskat, tio fynd rättade. Migration 173 körd i `development` |
| E3 | Samma spårning som tillägg för kundernas egna webbplatser | Byggt, sett i bild: tillägget Spårad webbplatslänk, inställningen i dialogen Länk i mejlen under Erbjudanden, listan över besök och leadets historik | Tillägget är dolt för kunder tills Anton satt pris (admin kan slå på det per kund). Dataskyddet till jurist |
| E4 | Den här statusrapporten | Klart, uppdateras löpande | |

### F. Genomgången inloggad som testkund, 2026-12-03

Anton skapade kontot, agenten gick igenom allt i webbläsarpanelen mot `development`. Kontot: Genomgång Duo
Test AB, paketet Duo, Testa först.

**Det som fungerade som beställt:**

| Steg | Utfall |
|---|---|
| Onboardingen, sex steg, Testa först förvalt ur registreringen | Landade i `/dashboard/oversikt` med testlägets banderoll (10 av 10 och 10 av 10) |
| En körning med 2 leads | Dialogen sa testlägets gränser, räknaren gick till 9 av 10, förloppet syntes i listan och i sidofältets ruta |
| Utkastet (till ett riktigt bolag) | Stoppat: "Testläge: utkasten skickas inte", Godkänn och skicka stängd. Agenten klickade aldrig på den |
| Testchatten | Svarade, räknade ärenden och meddelanden, och stängde fältet vid fem |
| Hämta testmail | Tre testmejl (testlägets tak per tryck), räknaren gick till 6 av 10 |
| Supportsvaret på ett testärende | Backenden svarade 403 `testlage`, ärendet stod kvar oskickat |
| Inkorgar, Kanaler, Integrationer | Låsta med testlägets egen text och vägen till provperioden |
| Sidan Starta provperioden | Rätt text och fält. Starten är inte gjord (se Väntar på Anton) |
| Gamla adresser, inloggad | `/crm/...`, `/settings`, `/settings/billing` och `/demo/bara-leads` leder rätt, `/gamla/dashboard` ger 404 |
| Avbryta en körning | Fungerade, med bekräftelse |
| Telefonbredd | Översikten och banderollen utan vågrät rullning i 375 |

**Det genomgången fann, och som är rättat** (commits `d9a9c196` och `feabe8bc`, sedda live efter deployen):

| # | Fel | Rättning |
|---|---|---|
| G1 | **Testarbetsytan behandlades som demon.** Testkunden fick påhittade exempelrader i Samtal, tomma Listor (felet som rättades i dagens app 2026-12-01), inställningar låsta med "I demon ändras ingenting" och bara fliken Profil under Iris | Nio ställen speglar nu dagens app: demobeteendet gäller bara adminens demovy och `/demo`. Ett test per ställe (`lib/crm/testarbetsyta.test.ts`). Sett live: egen ringlista, körningens lista, alla flikar |
| G2 | **Det femte meddelandet i testchatten stoppades** av demoarbetsytornas äldre timtak (20 LLM-anrop), med texten "många frågor på kort tid" | En testkund får användarens vanliga timtak i chatten och triagen (agentens val, se nedan). Sett live: fem meddelanden besvarade, det sjätte 429 `testlage_meddelanden` |
| G3 | Ett meddelande som aldrig kom fram räknades mot ärendets fem, så att fältet stängdes och frågan inte gick att skicka om | Räknas inte längre |
| G4 | Sidan Starta provperioden kunde stå på "Läser arbetsytans läge", och banderollen tappa sina tal, när läget hämtades tätt | Ett svar skrivs in om inget nyare redan gjort det, och fliken som blir synlig hämtar högst var femtonde sekund |
| G5 | Onboardingen lovade en gratisperiod på tre ställen också den som valt Testa först | Egna meningar för Testa först |
| G6 | Ärendets Godkänn och skicka var öppen i testläget och gav spärren först efter klicket | Stängd med samma ord som leadsutkastet |
| G7 | Plan och fakturering lovade en testkund e-faktura och avtalat pris | I testläget står att inget faktureras och var provperioden startas |

**Det genomgången fann som inte är rättat**, eftersom det är Antons beslut eller ligger utanför gränssnittet:
se de fem nya raderna under Väntar på Anton.

### G. Genomgången inloggad som plattformsadmin, 2026-12-03

Anton loggade in som plattformsadmin i webbläsarpanelen ("Gör samma genomgång fast i den adminvyn som jag
nu loggat in i"). Kunddata i `development` är en spegel av produktionen: inga kundnamn står här.

**Det som fungerade som beställt:**

| Steg | Utfall |
|---|---|
| Admin-översikten | Alla delar laddar: nyckeltal, kundernas hälsa, intäkt, marginal, demolänken, fel och eskaleringar, felrapporter, demoförfrågningar |
| Kunder | Listan (64 rader), kundsidan med fyra flikar, föregående och nästa kund |
| **Adminens undantag från testläget** | Slogs på och togs tillbaka på testkontot, mot den riktiga backenden. Raden, dialogerna och beskeden stämmer, och testkontot är i testläge igen |
| Kundbesök | Öppnat och avslutat hos testkontot (loggat). Besöksbanderollen visas, kundens egna utkast syns, och Godkänn och skicka, Skriv om och Avvisa är stängda under besöket |
| Flytt till main | Fliken kräver ett kundbesök och visar då vad som går att flytta. **Ingenting flyttades** |
| Paket och avtal | Nyckeltal, ringar och tabellen (61 rader) |
| Loggens flikar | Händelser och Testkörningar laddar. Körningar gav 503, se G8 |
| Demovyn | Demokontots namn och banderollen Demo, exempelrader i Samtal, låsta inställningar, och ingen adminyta (`/admin` leder till översikten) |
| Adminens inställningar | Team, Globala agentinstruktioner och Tvåstegsverifiering laddar. Lösenordsfältet rördes inte |
| Gamla adminadresser | `/admin/korningar`, `/admin/handelser?level=error`, `/admin/testkorningar`, `/admin/kunder/<id>/insyn?agent=support` och `/admin/leads?vy=korningar` landar rätt, med frågesträngen kvar |
| Alla 29 sidor under `/dashboard` och `/admin` | Svarar 200 för plattformsadmin |

**Det genomgången fann, och som är rättat** (commits `874021f1`, `b37a2f24`, `cad1ec2b`):

| # | Fel | Rättning |
|---|---|---|
| G8 | **Adminloggens Körningar gav 503 efter 51 sekunder.** Körningslistans fråga räknade stegloggen för varje körning när databasen valde en generisk plan: 35 sekunder mätt mot development. Samma fråga står i `main` | Urvalet görs först och stegloggen läses bara för de utvalda raderna: 0,2 sekunder i databasen, 0,6 genom hela vägen live. Test som läser frågan |
| G9 | Kundsidans ruta Kontot sa om en testkund att provperioden löper till ett datum och att kunden mejlas inför det | Rutan säger att kunden testar och inte har startat provperioden. Påminnaren mejlar aldrig en testarbetsyta (läst i koden). **Inte sedd live**: fliken svarade för trögt |
| G10 | Kortet Demolänken och listan under frågade var för sig om samma svar, Admin-översiktens tyngsta (5 till 7 sekunder) | De delar ett anrop. Sett live: en fråga i stället för två. Frågan i sig tar fortfarande drygt 5 sekunder |

**Antons besked under genomgången, byggt och sett live:** "Jag gillar inte att Admin-översikten ligger under
Plattform, det bör vara den stora Översikten man först kommer in på som Admin". Admin-översikten står nu först
i menyn som Översikt för en plattformsadmin, arbetsytans egen översikt står under den som Arbetsytan, loggan
leder till Admin-översikten, och Plattform behåller Kunder, Paket och Logg. En kund får menyn som förut.

**Körningen som stod still (Antons fråga).** Körningen från 15 november (100 beställda, 34 levererade) stod
som misslyckad utan feltext. Anton tryckte Fortsätt körningen, och den blev klar med 100 av 100 leads: 70
bolag researchades 21:38 till 21:43 svensk tid. Att inget syntes under några minuter beror med stor
sannolikhet på att api-tjänsten startade om mitt i sökrundan när agentens rättningar deployades. Väckaren,
som körs varje minut, drev då körningen vidare. Varför körningen föll den 15 november går inte att läsa ut:
ingen feltext sparades och händelseloggen har ingen rad om den. Det mönstret (misslyckad utan text) är det
städaren lämnar när en körning stått still i en timme efter att processen dött, till exempel vid en deploy.

### H. Tomrummet under listan, och planen för resten (2026-12-03 till 12-04)

Anton fann i sitt eget Chrome att en vy gick att rulla förbi listans slut ner i ett tomt blad, och bad om
att bara det skulle rättas före mergen. Orsaken: dolda skärmläsartexter i en lång lista räknades in i
bladets höjd (3 085 px i ett fönster på 783 med 56 konversationer, mätt i `development`). Rättat i
`640f1cae`: en rullande behållare i skalet är alltid positionerad. Prövat lokalt med riktigt mushjul och
en förlängd lista (före: bladet rullade 2 076 px ner i tomrum; efter: bara listan rullar), och regeln
ligger i den utlagda stilmallen i `development`. **Inte mätt live i en webbläsare**: panelen var dold.

Allt annat Anton tog upp samma gång är **planerat, inte byggt**: `docs/crm/plan-2026-12-04/PLAN.md`
(kanban-tavlan som inte är borttagen utan ligger bakom tillägget Snajp CRM, Twenty-luckorna, en samlad
CRM-svit med möten och kalender, fem fel varav fyra också finns i `main`, och hjälpagentens insyn med en
graf över kodbasen). Planen har fjorton beslut som väntar på Anton.

## Det som återstår före merge

Inget arbete är påbörjat eller väntar hos agenten. Kvar är Antons egna steg:

1. **Granska och merga PR 131.** Kontrollerna på PR:en står i tabellen överst. Migrationerna 172 och 173 körs
   mot `main` av `migrera.yml` när PR:en mergas.
2. **Efter mergen**, i den här ordningen (står också i PR:ens text):
   kontrollera att jobbet `migrera` blev grönt och att web och api startade, öppna `/dashboard` och `/admin` i
   `main`, och ha nödbromsen till hands (`GAMLA_GRANSSNITTET=1` på tjänsten `web`, `DEPLOY.md`).
3. Stegen från handoffen 2026-12-02 § 4 gäller som förut (autopiloten, målgruppsskriptet, provperioden i
   utkasten).

## Väntar på Anton

| Sak | Vad som behövs |
|---|---|
| Inloggningen | Dagens inloggning behålls, som onboardingen (agentens val). Säg till om den nya formen ska gälla i stället |
| Supportärendenas tak | 10 för sig (som byggt) eller en gemensam pott med körningarna |
| Genomgången i `development` | Eventuellt en inloggning i webbläsaren: lösenord skriver agenten aldrig själv |
| Provmejlet i testläget | Spärrat också till kundens egna adresser. Ska det tillåtas till den inloggades adress? |
| Kundportalen `support-webb` | Om den ska stängas. Knappen dit försvann med dagens gränssnitt |
| Kostnaden i kronor på översikten | Äldre fråga, inte byggd |
| Juristen | Villkorssidan om provperiod utan satt pris, hjälptexten om fakturan, och spårningen av besök (rad 31 i `docs/JURIDIK_ATGARDER.md`: rättslig grund, om kakreglerna gäller skriptets anrop, roller och biträdesavtal, gallring, och hur en mottagare som invänder stoppas) |
| Tillägget Spårad webbplatslänk | Pris, och när det ska synas för kunder. Utan skriptraden på sin sajt ser kunden ingenting, inte ens klick: länken går direkt till kundens egen sajt för att inte se ut som nätfiske |
| Våra egna demobesök | I dag syns de bara på Admin-översikten (beslutet 2026-11-29), medan kunderna ser sina i leadets historik. Ska våra också stå i vår egen leadshistorik? |
| Merge av PR 131 | Antons handgrepp |
| **Starten av provperioden på testkontot** | Den lyfter testläget för gott på det kontot och kräver organisationsnummer och faktureringsadress. Säg till om agenten ska göra den (med påhittade uppgifter) eller om kontot ska stå kvar i testläge så att du kan se det själv |
| **Adminens undantag** | Går bara att pröva inloggad som plattformsadmin: logga in i webbläsarpanelen, så prövar agenten det mot testkontot |
| **Kostnaden för en körning i testläget** | Genomgångens körning researchade 234 bolag för att hitta 2 leads och fick ett: nästan alla föll på att ingen av kundens produkter passade. Regeln att aldrig leverera under beställt antal gäller också testkunden, så tio körningar om dagen kan bli tusentals researchade bolag. Ska testläget ha ett tak för undersökta bolag per körning? |
| **Kunskapsbasen efter onboardingen** | Onboardingen säger att agenterna läser webbplatsen, men kunskapsbasen är tom tills kunden själv trycker Läs in webbplatsen. Supportagenten svarade därför "det har jag ingen uppgift om" på nästan allt. Samma sak i dagens app. Ska inläsningen starta av sig själv? |
| **Autopilotfrågan för en testkund** | Ställs inte i dag (`!isDemo` i `AutopilotForslag.tsx`). Autopiloten startar ändå inget i testläge |
| **Kontaktpersonen från onboardingen** | Sparas inte i kundregistret för en testkund (medvetet i dagens kod: "inget riktigt bolag bakom en testkund"). Kundsidan i admin visar därför inga kontaktpersoner för den som valt Testa först. Ska den sparas nu när testkunden är en väg in i provperioden? |
| **En misslyckad körning utan skäl** | Körningssidan säger bara "Körningen misslyckades" när städaren fällt den. Ska den säga att körningen avbröts av en omstart och går att fortsätta? |
| **Hjälprutan i development** | Svarar 503 (`hjalp_av`) på varje sida: nyckeln `SNAJP_KEY_SNAJP_HJALP` är inte lagd där. Kontrollera att den finns i `main` före mergen, annars säger hjälprutan "inte påslagen här ännu" också där |
| **Demolänkens fråga** | Tar drygt 5 sekunder för en kund med tusentals utskick. Rör bara Admin-översikten. Inte åtgärdad |

### Kopplingarna: det som bara Anton kan göra

Inget av det här hindrar mergen. Det är vad som krävs för att pröva varje koppling mot den riktiga tjänsten.

| Koppling | Vad Anton gör | Vad som sedan går att pröva |
|---|---|---|
| Inloggning med Google | En OAuth-klient i Google Cloud Console med återanropet till development, och två variabler på webbtjänsten | Knappen Fortsätt med Google hela vägen |
| Inloggning med Microsoft | En appregistrering i Microsoft Entra med återanropet, och variablerna på webbtjänsten | Knappen Fortsätt med Microsoft |
| CRM-API:ts adress | Bestäm vilken publik adress API:t ska ha för kunder | Utvecklare-sidan kan visa hela adressen, och en nyckel prövas utifrån |
| Slack | En gratis arbetsyta för prov och en app där | Prova, webhooken, och om namn och mejl kommer med i ärendena |
| WhatsApp och Messenger | En Meta-utvecklarapp med testnummer, och en Facebook-sida | Prova, verifieringen och ett svar i kanalen |
| Teams | En Azure Bot på gratisnivån och en Microsoft 365-tenant med Teams | Prova och en riktig aktivitet |
| HubSpot och Pipedrive | Ett gratis HubSpot-konto med en private app, och ett Pipedrive-prov | CRM-synken ut mot båda |
| Resend | Bekräfta att webhookarna pekar på API-tjänsten och att hemligheten är satt | Domänstatus och studsar |
| Inkorgar | Ett Gmail-konto med app-lösenord, gärna ett Outlook-konto | Kopplingen, och om Microsoft nekar som väntat |
| Sändningsdomän och widgetens kod | Beslut om kunden ska kunna ställa in dem själv i det nya gränssnittet | |

**Kända brister i kopplingarna som inte är rättade:** Outlook och Microsoft 365 går i praktiken inte att koppla
med app-lösenord (kräver inloggning via Microsoft per kund, ett större bygge). Slack ger troligen inga namn
eller mejladresser i ärendena (går bara att avgöra mot Slack).

## Agentens egna val, som går att ändra

Listbyggen räknas i taket på 10 och ger högst 25 rader. Testkontot har ingen tidsgräns. Provperioden
startar direkt och Snajp får en notis. `/dashboard/assistant` och `/dashboard/analytics` utgår.
Att göra står i menyn utan räknare.

Från adminens genomgång 2026-12-03: arbetsytans egen översikt heter Arbetsytan i plattformsadminens meny,
där Översikt är Admin-översikten (namnet är agentens, efter dagens `/admin/arbetsyta`).

Från genomgången 2026-12-03: en testkund får användarens vanliga timtak (120 LLM-anrop) i chatten och
triagen i stället för demoarbetsytans 20, eftersom testlägets egna tak (10 ärenden, 5 meddelanden) redan
håller volymen. En vanlig demoarbetsyta behåller 20. Och en testarbetsyta är ett konto med egna data i det
nya gränssnittet, som i dagens app: bara adminens demovy och `/demo` är "demon".

## Inte verifierat, sagt rakt

- Kört inloggat är det avsnitt F och G räknar upp: en testkund med paketet Duo, och plattformsadmin. Inte kört inloggat: en vanlig betalande kund, en kund med bara Leads eller bara Support, läsrollen, och starten av provperioden (den lyfter testläget för gott på testkontot och gjordes inte utan Antons ord).
- I adminytan är inget sparat eller ändrat utom undantaget på testkontot, som togs tillbaka: inga kunduppgifter, paket, instruktioner eller avstängningar, och ingenting flyttat till main.
- Rutan Kontot för en testkund (G9) och Kostnad per agent i loggen är inte sedda live.
- Migration 173:s tabeller och funktionen i 172 (starten av provperioden) är inte anropade mot Postgres än. Testlägets räknare och spärrar är det (avsnitt F).
- Godkänn och skicka på leadsutkastet klickades aldrig i testläget, eftersom mottagaren är ett riktigt bolag: spärren där är belagd med test, inte körd live. Supportsvarets spärr är körd live.
- En varning om att sidan skrev till urklipp kom en gång vid ett klick på Kör Iris. Ingen kod för det hittades, och det gick inte att upprepa.
- Nödbromsen är inte prövad i en webbläsare.
- Inloggning med Google och Microsoft genom det nya flödet är inte prövad.
- Kopplingarna är inte prövade mot de riktiga tjänsterna (se E1).
