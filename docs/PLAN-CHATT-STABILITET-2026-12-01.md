# Chattwidgeten ska tåla 100 frågor och många besökare, utan felkoder och utan att låsa sig

Design för del 1 av 3. Skriven 2026-12-01 efter Sebbes beställning samma dag, och rättad samma dag efter
en oberoende läsning mot koden. Ingenting är byggt än: dokumentet ska godkännas av Sebbe först.

## 1. Varför

Sebbes krav på supportwidgeten, ordagrant: den "får inte ge felkoder eller bli slö efter 100 frågor",
den ska "kunna hantera många olika frågor samtidigt", och "säkerställ att den inte låser sig".

Samma beställning ber också om smartare och fylligare svar och om snabbare lärande. Det är del 2 och 3 och
står inte här (avsnitt 8). Del 1 rör inte agentens svar: ingen prompt, modell, sökning eller AI-grind
ändras, så ingen mätning före och efter behövs för den här delen.

## 2. Så är det i dag (läst i koden 2026-12-01, `origin/development` `ea147a70`)

| Krav | I dag | Var |
|---|---|---|
| 100 frågor | **Dygnsbudgeten är det tak som nås först.** I produktionen är den 2 miljoner tokens per kund och dygn (läst ur Railway 2026-12-01). Ett svar kostar ungefär 27 000 tokens, så en kunds alla besökare delar på ungefär 75 svar per dygn. Därefter får alla "Chatten har nått sitt kapacitetstak för dygnet". | `snajp-support/app/budget.py`, `docs/KOSTNADER-SPRAKMODELL.md:42` |
| 100 frågor | En besökare stoppas efter ungefär 20 frågor per timme och 60 per dygn. Taken räknas i modellanrop (100 per timme, 300 per dygn), och ett svar kostar ungefär fem. | `snajp-support/app/api/rate_limit_db.py:70-72` |
| Många samtidigt | Kundens alla besökare delar på 400 modellanrop per timme, ungefär 80 frågor, tillsammans med testchatten, skanningen och kanalerna. | `rate_limit_db.py:52`, `:131` |
| Många samtidigt | Fyra svar tas fram åt gången, resten köar (`CHAT_WORKERS` är inte satt i produktionen). Uppmätt i development 2026-11-10: åtta samtidiga frågor kom i två omgångar, 7–9 och 14–18 sekunder. | `snajp-support/app/config.py:376`, `docs/stabilitet-2026-11/last/efter.json` |
| Många samtidigt | Tre till fyra besökare bakom samma adress (ett kontor) som väntar på svar samtidigt når pollningens skurspärr, 300 anrop per minut. | `lib/snajp/anonymtak.ts:142`, `lib/snajp/chattfas.ts:39` |
| Inga felkoder | "Oväntat svar från servern (status N)." kan visas i chattbubblan. | `lib/http/json.ts:77` |
| Inga felkoder | "Tidsgräns överskriden (10 min)." kan visas i chattbubblan. Backenden skickar redan en kod för det (`error_kod`), men chatten läser inte koden utan visar texten. | `snajp-support/app/jobs/store.py:21`, `snajp-support/app/api/chat.py:479-494`, `components/snajp/SupportChat.tsx:885-886` |
| Inga felkoder | En rad med svenska och engelska ihop visas vid nekat ursprung, och backendens besked finns bara på svenska. | `app/api/snajp-support/chat/route.ts`, `rate_limit_db.py:81-91` |
| Inte låsa sig | Faller köläggningen efter att frågan reserverats, svarar samma frågetext med det döda jobbet i upp till en timme. | `snajp-support/app/jobs/store.py:165-188`, `chat.py:340-345`, `:385` |
| Inte låsa sig | Chatten slutar vänta efter ungefär 3,5 minuter. Kommer svaret senare visas det aldrig, bara efter omladdning. | `SupportChat.tsx`, `chattfas.ts:28` |
| Inte låsa sig | Ett jobb som strömmen ger upp om (vid fjärde leveransen) står som pågående i tio minuter. Kroken för att märka det finns, men chattströmmen byggs utan den. | `snajp-support/app/jobs/stream.py:138-146`, `:316`, `snajp-support/app/main.py:245` |
| Inte slö | Varje svar läser meddelandena för upp till 20 ärenden, ett ärende i taget, före och efter körningen (upp till ungefär 44 frågor mot databasen i rad). | `snajp-support/app/minne/arbetsminne.py:269-301`, anropad från `snajp-support/app/agent/support_agent.py:142` och `:2506` |
| Inte slö | Kötiden räknas in i jobbets tio minuter, och besökaren får inget veta om att frågan står i kö. Jobblagret har redan läget `queued`, men chattens jobb skapas som `processing`. | `store.py:49-57`, `:218-223`, `chat.py:363-368` |

Siffran 27 000 tokens per svar är räknad ur kostnadsdokumentets två tal (1 000 supportchattar omkring
160 kr, 2 miljoner tokens omkring 12 kr). Den är inte uppmätt för Livrustning.

Taken per besökare är de som infördes 2026-12-01 (`docs/BESLUT.md`, "Den anonyma chatten får tak per
besökare"). Talen var Claudes förslag. Den här designen ändrar dem.

**Rättelse av tidigare uppgift.** Slutrapporten för piloten (`docs/widget-2026-12/SLUTRAPPORT.md`) och
release-PR:en säger att Livrustning saknar dygnsbudget i produktionen. Det stämmer att
`SUPPORT_BUDGET_LIVRUSTNING` inte är satt där, men det globala taket på 2 miljoner gäller för kunden.
Uppgiften byggde på en ögonblicksbild från 2026-11-19, före taket sattes.

## 3. Mål, det som inte ingår, och det som vore ett misslyckande

**Mål.** Efter del 1 ska det här gå att visa med ett prov:

1. En besökare ställer 100 frågor i ett samtal inom en timme. Ingen fråga nekas, ingen felbubbla visas,
   och svarstiden för fråga 91–100 är inte märkbart längre än för fråga 1–10 (högst 20 % längre median).
2. Trettio besökare ställer tre frågor var under samma minuter. Alla får svar. Den som får vänta ser att
   frågan står på tur, inte ett fel. Det ska hålla också när alla trettio sitter bakom samma adress (ett
   klassrum eller ett kontor).
3. Ingen text i chatten innehåller en statuskod, en teknisk term eller två språk i samma rad, oavsett
   vilket fel som inträffar. Varje besked finns på svenska och engelska.
4. Inget fel gör att en fråga eller chattfönstret fastnar. Efter varje fel går det att skicka frågan igen
   direkt, och den får då ett nytt försök.

**Ingår inte.** Bättre eller fylligare svar, modellbyte, sökningen i kunskapsbasen och lärandet (del 2
och 3). Strömmade svar. En andra replik av `api` eller `web` (avsnitt 6, sista punkten). Fler än de
20 senaste frågorna vid omladdning. Den publika demon på snajp.se, som behåller dagens tak.

**Misslyckande, även om proven går igenom.** Att skyddet mot missbruk försvinner: en enskild besökare
eller ett skript ska fortfarande inte kunna bränna en kunds dygnsbudget obemärkt. Att ett fel döljs för
oss bara för att det inte längre visas för besökaren.

## 4. Vägar som prövades

**A. Bara höja talen.** Minsta ändringen: sessionens tak från 100 till 750 modellanrop och så vidare.
Avfärdad som enda åtgärd: den löser taket men varken låsningen, de tekniska texterna, kön eller det
sena svaret, och ett tak räknat i modellanrop slår olika beroende på hur många steg ett svar råkar ta
(4 till 16).

**B. Rätta varje ställe där kravet bryts, i den kedja som finns (vald).** Taken för den anonyma chatten
räknas om till frågor och höjs, kön får fler arbetare och ett besked till den som väntar, låsningen och
de tekniska texterna rättas vid källan, och allt bevisas med ett prov. Ingen ny infrastruktur. Vald
därför att varje punkt i avsnitt 2 är ett litet, avgränsat fel i kod som redan finns, och därför att
del 1 då kan gå ut utan mätning av agenten.

**C. Bygga om transporten.** Strömmade svar (SSE eller WebSocket) i stället för pollning, och taken i
Redis i stället för Postgres. Ger snabbare upplevd svarstid och tar bort pollningens last. Avfärdad nu:
det är en ombyggnad av en väg som har invarianter och tester (INV-JOB-001), den rör inte de fel som
faktiskt bryter kraven, och den hör ihop med del 2 (svarstiden). Kan tas upp där.

## 5. Designen

### 5.1 Taken för den anonyma chatten räknas i frågor och tål 100+

- De tre taken för den anonyma chatten (per chattsession, per adress och per kund) räknar **en fråga**
  per mottaget meddelande, och bokförs när frågan tas emot. Förbokningen finns redan för sessionen och
  adressen; `record()` lägger inget mer på de taken. Då spelar det ingen roll hur många steg ett svar
  tar eller hur lång kön är.
- Kundens tak för den anonyma chatten får en **egen räknare**, skild från den som testchatten,
  skanningen och kanalerna delar (400 modellanrop per timme, oförändrad). Räknaren ligger i samma tabell
  med `scope_kind` `tenant` och ett eget prefix på identiteten, på samma sätt som sessionen i dag bokförs
  som `user` med prefixet `chatt:`. Tabellens villkor tillåter bara `tenant`, `user` och `ip`
  (`db/migrations/019_rate_limit.sql:28`), och ingen migration görs. Ett test mot riktig Postgres ska
  visa att raden tas emot: minneslagret har inget sådant villkor, och bokföringen sväljer fel.
- Nya tal (förslag, avsnitt 7 punkt 1):

  | Tak | I dag | Nytt |
  |---|---|---|
  | Per chattsession och timme | ungefär 20 frågor | 150 frågor |
  | Per chattsession och dygn | ungefär 60 frågor | 500 frågor |
  | Per adress och timme | ungefär 40 frågor | 600 frågor |
  | Per kund och timme, den anonyma chatten | ungefär 80 frågor, delat | 400 frågor, egen räknare |
  | Skurspärr i Next, frågor per adress och minut | 20 | 120 |

- Den publika demon (kunden utan slug) behåller dagens tak, omräknade till frågor (20, 60 och 40).
  Kundernas widgetar och chattlänkar får de nya.
- **Dygnsbudgeten är det som avgör om mål 1 går att nå.** Med 2 miljoner tokens tar budgeten slut efter
  ungefär 75 svar. Hundra frågor från en besökare, plus andra besökare samma dag, kräver en högre budget
  för de kunder som har widgeten. Förslag: 20 miljoner tokens per dygn, ungefär 750 svar och som mest
  omkring 120 kr per kund och dygn med dagens modell. Talet sätts per kund med `SUPPORT_BUDGET_<SLUG>`,
  som i dag. Ingen kod ändras för budgeten; det är ett värde i Railway och ett beslut (avsnitt 7 punkt 2).
- Det som håller mot missbruk efter höjningen är, i ordning: skurspärren per adress, taket per adress,
  kundens tak för chatten och dygnsbudgeten. Budgeten varnar vid 80 %, som i dag.
- Kontroll och bokföring är två steg, så verkligt samtidiga anrop kan passera några fler än taket.
  Det godtas: överskottet är högst så många anrop som hinner tas emot samtidigt, och skurspärren
  begränsar det. Testet i 5.6 ska visa att överskottet har en gräns, inte att taket är exakt.
- `enforce()` fortsätter till nästa tak när ett uppslag faller, i stället för att släppa alla.

### 5.2 Fler samtidiga svar, och ett besked till den som väntar

- `chat_workers` höjs från 4 till 12 som standard. Arbetet i ett svar är väntan på modellen, så det som
  begränsar är databasens anslutningar (20, delade med leads) och leverantörens kvot. Koden har noterat
  avvisningar från Vertex vid tio samtidiga anrop i bakgrundsjobben (`config.py:405-407`), så talet 12
  gäller först när provet mot development (5.6) gått igenom. Faller det sänks talet till det som höll.
- Meddelandena för historiken läses med en fråga per svar i stället för en per ärende
  (`alla_samtalsrader`), före och efter körningen. Det är samma data i samma ordning.
- Chattens jobb skapas som `queued` och märks `processing` när en arbetare tar det. Jobblagret har redan
  båda lägena, och de tio minuterna räknas då från att arbetet börjar. Har frågan stått i kö i mer än
  fem sekunder visar chatten "Många frågar just nu. Din fråga står på tur." i stället för fasraden.
- Är kön längre än vad som hinner besvaras inom besökarens väntan (fler än 150 väntande) tas frågan inte
  emot. Besökaren får "Det är många som frågar just nu. Försök igen om en liten stund.", och texten
  ligger kvar i fältet. Kön är gemensam för alla kunder, testchatten och hjälprutan, så gränsen är det
  också. En kunds rusning kan alltså ge andra kunder det beskedet. Det godtas i del 1, eftersom varje
  kund redan hålls av sitt eget tak på 400 frågor per timme.
- Pollningen: de första pollningarna glesas från 0,7 till 1 sekund. Skurspärren för pollning räknas per
  adress och jobb (120 per minut) med ett högt tak per adress (6 000 per minut) ovanpå.

### 5.3 Ingenting låser sig

- Faller köläggningen efter att frågan reserverats släpps reservationen och jobbet märks misslyckat.
  Nästa försök får ett nytt jobb. (Förbokningen kan inte falla utåt: den sväljer sina fel.)
- `hitta_reserverat` lämnar bara ut ett jobb som finns och inte har misslyckats. Ett misslyckat jobb
  släpper sin nyckel, så samma fråga går att skicka igen direkt.
- Chattströmmen byggs med kroken för uppgivna jobb, så att ett jobb som strömmen ger upp om märks
  misslyckat direkt, med det vanliga beskedet.
- När chatten slutat vänta (ungefär 3,5 minuter) visar den "Det tar längre än vanligt. Svaret kommer här
  så fort det är klart." och fortsätter fråga efter svaret var femte sekund i upp till tio minuter.
  Fältet är upplåst under tiden. Kommer svaret läggs det in på sin plats i samtalet.

### 5.4 Inga felkoder, och alla besked på två språk

- Det mesta finns redan: jobbsvaret bär `error_kod` för tidsgräns, kvot och kredit, felsvaren bär
  `detail.kod`, och `lib/leads/felkoder.ts` har en tabell från kod till text på svenska och engelska.
  Chatten läser inte koderna i dag. Arbetet är att ge varje besked som kan nå en besökare en kod
  (också taken, budgeten, avtalet, full kö, för stor bild och "kunde inte starta"), och att låta chatten
  visa texten ur tabellen.
- Chatten visar aldrig en text som kom från servern eller från `lib/http/json.ts`, och aldrig en
  statuskod. En kod den inte känner igen ger det allmänna beskedet "Svaret gick inte att ta fram den här
  gången. Prova gärna igen om en liten stund." med kontaktraden.
- Tidsgränsen visas som det allmänna beskedet, inte med tabellens nuvarande text för den koden.
- En för stor bild får sitt eget besked ("Bilden är för stor. Prova en mindre.") i stället för ett
  slumpat fel.

### 5.5 Vi ser det besökaren inte längre ser

- Varje gång en besökare stoppas (tak, budget, kö full) skrivs en loggrad med slag och kund, aldrig
  frågans text. Tio stopp av samma slag för en kund inom en timme ger ett mejl till driften, högst ett i
  timmen, på samma sätt som felprocentlarmet (`app/chattlarm.py`).
- Ett jobb som gett upp, eller som väntat i kö i mer än 60 sekunder, räknas som ett fel i
  felprocentlarmet.
- `/health/ready` visar köns längd. Övervakningsjobbet (`scripts/overvakning.py`) prövar också
  `/embed/<nyckel>` och `/api/widget/<nyckel>` för Livrustning.

### 5.6 Proven som ska visa att målen håller

- **Enhetstester** för varje punkt ovan. Taken prövas med verkligt samtidiga anrop mot riktig Postgres
  (repots databastester), inte i en slinga mot minneslagret.
- **Lokalt prov av mekaniken.** `lokal_support.py` duger inte: den kör utan databas och utan Redis, så
  varken kön, arbetarna eller låsningen går att pröva där, och fejkmodellen svarar direkt. Provet behöver
  backenden mot lokal Postgres och lokal Redis med en fejkmodell som väntar en till tre sekunder per
  steg, och ett skript som går genom Next-proxyn som widgeten gör. Det visar mål 2, 3 och 4, och att
  mål 1 inte stoppas av något tak. Skriptet sätter olika adresser i `x-real-ip` för att pröva både en
  och trettio adresser. Docker finns på Sebbes dator men är inte igång; utan den behövs en annan lokal
  Redis.
- **Widgeten i en riktig webbläsare** med 100 frågor i samma samtal: fönstret ska gå att rulla och
  skriva i utan fördröjning. Blir det trögt begränsas antalet bubblor som ritas; annars lämnas det.
- **Provet mot development, med riktig modell**, innan något släpps till produktionen. Samma skript
  genom Next-proxyn mot kunden `testkund`. Det behöver ingen kundnyckel, eftersom skriptet bara skickar
  kundens slug och nyckeln ligger kvar på servern. Det gör ungefär 190 riktiga frågor (omkring 30 kr),
  som blir riktiga ärenden hos testkunden, och det kräver att testkundens budget räcker.
  Kravet på högst 20 % längre median i mål 1 gäller det här provet. Faller det för att agentens
  underlag växer i ett långt samtal skrivs det upp för del 2: del 1 får inte ändra vad agenten läser.
- **Besökarens adress bakom Railways kant.** Ingen har mätt att två besökare från olika nät får olika
  adress. Ger kanten alla samma adress blir taken per adress gemensamma för en hel kund. Det prövas med
  två enheter på olika nät (till exempel en telefon på mobilnät), och kräver Sebbes hjälp.

## 6. Ramar

- Arbetet görs på grenen `widget/chatt-stabilitet`, skapad från `origin/development`. Widgeten och
  supportkoden finns bara där: grenen `crm` ligger 25 commits efter och har inte widgetarbetet.
- Ingen prompt, modell, modellvariabel, region eller AI-grind ändras. Den rutan kryssas i PR-mallen.
- Säkerhet och dataskydd: taken ändras, så PR:en beskriver skyddet (avsnitt 5.1) och testerna.
  Besökarens adress lagras som förut bara som avtryck. Loggraderna bär aldrig frågans text.
- Ingen migration: räknarna ligger i `platform_rate_events` som förut.
- INV-JOB-001 (ett återtaget jobb ger exakt ett ärende) och INV-SEC-010 (anonyma vägar) ska vara gröna
  som förut. Varje användarvänd text finns på svenska och engelska (INV-COPY-001).
- Nytt beslut i `docs/BESLUT.md`, som ersätter talen i beslutet 2026-12-01.
- Skurspärren i Next och larmens minne ligger i processens minne. Det håller med en replik, som i dag.
  Läggs en andra replik till måste de flyttas till Redis först. Det ingår inte här.

## 7. Det som är Sebbes eller Antons att avgöra

1. **Talen i 5.1.** De är förslag. Högre tal ger mer utrymme för besökarna och mer att förlora om någon
   missbrukar chatten innan dygnsbudgeten slår till.
2. **Dygnsbudgeten.** Utan en högre budget går mål 1 inte att nå i produktionen, oavsett vad som byggs.
   Förslaget är 20 miljoner tokens per dygn för kunder med widgeten (omkring 120 kr per kund och dygn
   som mest). Kostnadstaken är Antons (beslut 2026-11-21).
3. **Vart arbetet ska.** Antons handoff 2026-11-30 säger att `development` är hans reserv och ska ligga
   orörd, och att supporten är sist i prioriteringen. Widgetarbetet (PR #123–#127) ligger redan i
   `development`. Grenen byggs oavsett, men den mergas inte förrän Sebbe sagt vart.
4. **Provet mot development.** Ett tidigare försök till lastprov nekades av behörighetsspärren. Provet
   behöver Sebbes uttryckliga ja, och testkundens budget i development behöver rymma det. Utan det
   provet är del 1 bara visad mot fejkmodell, och talet 12 för arbetarna är oprövat mot leverantören.

## 8. Senare delar

- **Del 2, bättre svar:** fylligare förklaringar (grundprompten siktar i dag på 40–120 ord), bredare
  sökning i kunskapsbasen, historikens rader och sammanfattningen i långa samtal, och svarstiden. Kräver
  mätning före och efter med evalsviten, och modellvalet är Antons.
- **Del 3, snabbare lärande:** frågor utan svar räknas, visas överst och godkänns med ett klick.
  INV-LEARN-001 står kvar: agenten skriver aldrig själv in sin kunskap.

## 9. Lämnat åt den som bygger

Namn på koder, variabler och funktioner. Var texterna för de nya koderna bor (i den befintliga tabellen
eller en egen för chatten). Hur kölängden läses ur strömmen. Hur historiken hämtas i en fråga. Hur den
lokala provmiljön startas. Ordningen på stegen, så länge varje steg har sina tester gröna innan nästa
börjar.
