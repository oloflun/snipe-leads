# Slutrapport: chattwidgeten hos Livrustning

2026-12-01. Uppdraget (Sebbe, 2026-11-30): installera Supportagentens
chattwidget på Livrustnings sajt, göra den snygg och enkel, och göra kedjan
bakom den driftsäker. Arbetet ligger i `development` (`91836de`) och är
utrullat i Snajps utvecklingsmiljö. Widgeten är ute på
`https://livrustning.vercel.app` och går mot utvecklingsmiljön. **Inget är
släppt till `main`.**

## 1. Slutsats

**GO för att fortsätta piloten på förhandssajten `livrustning.vercel.app`.
NO-GO för att köra skarpt mot riktiga besökare på `livrustning.se`.**

Widgeten fungerar, ser ut som en del av sajten och försämrar inte sajtens
prestanda. Skyddet mot missbruk, dubbelsändningsskyddet och larmen är byggda
och testade. Det som stoppar skarp drift är inte widgeten utan det runt den:

1. **Widgeten finns inte i produktionen.** Livrustnings sajt går mot
   utvecklingsmiljön, där besökarnas frågor hamnar i en databas som speglar
   produktionen. Beslutet 2026-11-29 (`docs/BESLUT.md`) säger dessutom att bara
   Leads görs klart för `main` och att supporten är sist i prioriteringen.
2. **`main` saknar rättningen av modellklienten** (`2d1b7f28`). Verify föll på
   `main` 2026-11-30 med samma fel, och produktionens api kör den committen.
   Om agenterna i produktionen faktiskt är drabbade är inte prövat.
3. **Agentens kunskap om Livrustning är från 2026-09-19.** Den säger
   Livrustning AB i Täfteå och att bolaget inte säljer hjärtstartare. Sajten
   säger Nice To Be Alive AB i Stockholm och säljer fyra hjärtstartarpaket.
   Samma fråga ("Vad ingår i en Säkerhetsdag?") fick 2026-12-01 ett korrekt
   svar en gång och "jag har inte den informationen" en annan.
4. **Dataskyddet är inte klart.** Personuppgiftsbiträdesavtalet är enligt
   `docs/pilot_onboarding.md` ett ogranskat utkast, gallringsperioden är inte
   beslutad, och ingen gallring körs (`docs/dpia_supportagenten.md`).
5. **Dygnsbudgeten räcker bara till ungefär 75 svar per dygn.** *Rättat
   2026-12-01:* den första versionen av rapporten sa att budgeten inte var
   satt. `SUPPORT_BUDGET_LIVRUSTNING` är mycket riktigt inte satt i `main`, men
   det globala taket `SUPPORT_DAILY_TOKEN_BUDGET` på 2 miljoner tokens gäller
   för kunden (läst ur Railway 2026-12-01; uppgiften byggde på en
   ögonblicksbild från 2026-11-19, före taket sattes). Ett svar kostar ungefär
   27 000 tokens, räknat ur `docs/KOSTNADER-SPRAKMODELL.md`. Budgeten skyddar
   alltså, men den stoppar också alla Livrustnings besökare efter ungefär 75
   svar på ett dygn.

Villkoren för GO står i avsnitt 8.

## 2. Vad som är gjort

| Steg | Innehåll | PR |
|---|---|---|
| 1 | Ny `public/widget.js` (Shadow DOM, lat laddning, fokus, reservläge), kundens formspråk, raden "Behöver du hjälp?", `GET /api/widget/<nyckel>` | oloflun/snipe-leads#123 |
| 1 | Widgeten i Livrustnings rotlayout, styrd av två miljövariabler | bergmansebastian2002/Umea-Webbdesign#53 |
| 2 | Tak per chattsession och adress, förbokning, dubbelsändningsskydd, ursprungskontroll, skurspärr, tåligare klient | oloflun/snipe-leads#124 |
| 3 | Larm när chattsvaren misslyckas, loggrad per svar, `widget.js` i övervakningen | oloflun/snipe-leads#125 |

Med steg 1 följde rättningen av modellklientens tidsgräns (`cb11715f` från
`crm-arbete`), eftersom ett nytt bygge av api:t annars hade fått felet i drift.

Installationsguide, säkerhetsmodell, tak och larm står i `docs/WIDGET.md`.
Besluten står i `docs/BESLUT.md` (2026-11-30 och 2026-12-01).

## 3. Kraven, ett i taget

| Krav | Läge |
|---|---|
| Flytande knapp nere till höger på varje sida, 20–24 px marginal (12–16 på mobil), säkerhetsmarginaler | Uppfyllt. 24 respektive 16 px, mätt. En komponent i rotlayouten |
| Stör inte sajten | Uppfyllt på de bredder som prövats. Sidfotens sista rad låg under knappen och fick mer luft. Ingen cookie-banner finns på sajten |
| Hovring: växer 8–12 % på 150–200 ms | Uppfyllt: 10 % på 180 ms |
| Panel 380 × 600, mobil nästan helskärm, Esc och kryss, tangentbord, fokusring | Uppfyllt. Esc fungerar också när fokus står inne i chatten |
| Tillgänglighet: `aria-label`, dialogroll, fokus, minskad rörelse, kontrast | Delvis. Byggt och prövat med tangentbord; vitt på magenta är 4,79:1. **Inte prövat med skärmläsare** |
| Svenska i all text | Uppfyllt, utom "Online"/"Offline" i chattens huvud |
| Samtalet och öppet läge följer med mellan sidor | Uppfyllt, också till en ny flik. Samtalet gäller ett dygn |
| Färger och typsnitt som sajtens | Uppfyllt: svart, ljusrosa, magenta, Familjen Grotesk, sajtens logga |
| Isolering, asynkron laddning, CLS 0 | Uppfyllt. Shadow DOM och iframe; chatten laddas först vid pekning eller klick |
| Ett ställe att lägga in den, publik nyckel | Uppfyllt |
| Aldrig sova eller kallstarta | Enligt ögonblicksbilden 2026-11-19 (`docs/compliance/railway-baslinje.json`): `sleep: false`, en replika, omstart vid fel. **Nuvarande inställning är inte läst, och en replika betyder avbrott vid varje deploy** |
| Extern övervakning en gång i minuten | **Inte gjort.** Kräver ett konto. Det egna jobbet går var femtonde minut och ser nu också `widget.js` |
| Uppvärmning vid hovring | Delvis. Chatten börjar laddas vid hovring; api:t sover inte och behöver ingen uppvärmning |
| Tidsgränser, omförsök, återanslutning, idempotens | Uppfyllt för den anonyma chatten. Chatten strömmar inte, så det finns ingen ström att återansluta |
| Redis nere: chatten fortsätter | **Delvis.** Vid uppstart faller api:t tillbaka på minnet. Faller Redis under drift svarar api:t 503 tills det är tillbaka; besökaren får då omförsök och ett vänligt besked |
| Modellen ger 429/5xx/tidsgräns: omförsök och reservväg | **Delvis.** Omförsök finns (`step_runner.py`). **Ingen reservmodell** |
| Aldrig tom ruta eller evig laddare | Uppfyllt, prövat med api:t respektive hela webben avstängd |
| Tak per IP och session, meddelandelängd, botskydd, tak per session och dygn | Uppfyllt, utom att botskyddet är enkelt (ingen captcha). Dygnsbudgeten gäller genom det globala taket (rättat 2026-12-01, se avsnitt 1 punkt 5) |
| Strukturerad logg och larm på felprocent | Uppfyllt i kod. `LOG_FORMAT=json` är inte satt i `main` |
| Strikt kundisolering, IDOR | Uppfyllt enligt kod och test. Samma `klient_id` från en annan session ger aldrig någon annans jobb |
| CORS och CSP | Uppfyllt. Sajten har ingen CSP att ta hänsyn till |
| GDPR: text i chatten, länk till kundens policy, kort lagringstid | Texten och länken finns. **Lagringstiden är inte löst** (punkt 4 ovan) |
| Inga hemligheter i klientkod eller repo | Uppfyllt |

## 4. Prestanda: Lighthouse före och efter

Startsidan på `livrustning.vercel.app`, mobil, simulerad strypning, Lighthouse
13.6.0, åtta körningar vardera 2026-12-01. "Utan" är samma driftsättning med
`widget.js` och inställningsanropet blockerade, så att bara widgeten skiljer.

| | Utan widget | Med widget |
|---|---|---|
| Prestanda, median (min–max) | 95 (86–98) | 96 (90–99) |
| LCP, median | 975 ms | 1 032 ms |
| Blockeringstid (TBT), median (min–max) | 263 ms (176–573) | 229 ms (143–400) |
| Speed Index, median | 1 547 | 1 546 |
| CLS | 0,000 | 0,000 |
| Sidvikt | 427 kB | 437 kB |

Ingen mätbar försämring: skillnaderna ligger inom spridningen mellan
körningarna. Widgeten lägger till två anrop (9,8 kB skript och 0,5 kB
inställningar) efter att sidan laddat. Chatten laddas inte förrän besökaren
närmar sig knappen. De tre första paren gav 97 mot 93, vilket är skälet till
att jämförelsen gjordes om med fler körningar.

## 5. Tester

- `npm test`: 472 av 472. `tsc --noEmit`: rent.
- `tests/invariants` med backendens paket: 886 gröna, 100 överhoppade.
- Backendsviten lokalt: 5 092 gröna, 7 fel i `tests/crm/`. Samma sju faller på
  orörd `development` med den lokala Python-miljön. Verify är grön på alla tre
  PR:erna. Databastesterna körs bara i CI.
- Nya tester: 26 för taken och dubbelsändningsskyddet (mutationsprovade: utan
  förbokningen faller sex), 11 för proxyns skydd, 13 för larmet och loggen, och
  testerna för inställningarna, CORS och sessionens giltighetstid.
- I utvecklingsmiljön efter varje steg: en riktig fråga fick ett riktigt svar
  (8–20 s), ett omskickat meddelande gav samma jobb med `dubblett: true`, och
  samtalet hämtades tillbaka efter omladdning.

## 6. Felprov

| Prov | Hur | Utfall |
|---|---|---|
| Api:t nere | Lokalt, backenden stoppad mitt i ett samtal | "Assistenten vaknar…", tre omförsök, sedan besked med kundens mejl och telefon. Frågan låg kvar i fältet, och gick fram utan dubblerad bubbla när api:t var tillbaka |
| Hela webben nere | Lokalt, Next-appen stoppad | Panelen visade efter 15 s "Chatten gick inte att öppna just nu" med mejl, telefon och kontaktsida. Provet hittade ett fel där felrutan gömde hela widgeten; rättat |
| Främmande webbplats anropar chatten | Lokalt och i utvecklingsmiljön | 403 |
| Skur från en adress | Lokalt, 24 frågor i följd | 20 togs emot, 4 fick 429 med `Retry-After`; en annan adress påverkades inte |
| Förfalskad adress i huvudena | Utvecklingsmiljön, 66 anrop med olika påhittade adresser | Spärren slog till vid anrop 60: Railways kant skriver över det klienten skickar |
| Modellen ger fel | Enhetstest med kastat undantag | Jobbet får en mänsklig mening, och larmet löser ut efter tre |
| Redis nere under drift | **Inte provat** | Enligt koden 503 tills Redis är tillbaka |
| Modellen ger 429 eller 5xx på riktigt | **Inte provat** mot leverantören | Enligt koden omförsök, sedan en ärlig mening till besökaren |
| Kall instans | **Går inte att prova**: tjänsten sover inte | |

## 7. Inte verifierat

- Att två besökare får var sin räknare för adresstaket. Det kräver ett prov
  från två nät samtidigt. Om Railways kant skulle ge alla besökare samma
  adress blir taket (ungefär 40 frågor i timmen) gemensamt för hela kunden.
- Att larmmejlet "Chatten misslyckas ofta" kommer fram i drift.
- Trösklarna i taken och i larmet mot riktig trafik.
- Riktig iPhone (säkerhetsmarginalerna), surfplattebredd 768 px, skärmläsare.
- Railways nuvarande inställningar. De är lästa ur en ögonblicksbild.
- Om agenterna i produktionen påverkas av modellklientfelet.

## 8. Vad som krävs för GO

I den här ordningen:

1. `main` får rättningen av modellklienten, och någon kontrollerar att
   agenterna i produktionen svarar.
2. Anton beslutar att supporten får gå skarpt (beslutet 2026-11-29) och släpper
   `development` till `main`.
3. Livrustnings kunskapsbas görs om efter den nuvarande sajten och provas med
   de fem startfrågorna.
4. Personuppgiftsbiträdesavtalet är granskat och registrerat, och en
   gallringsperiod är beslutad och påslagen för Livrustning.
5. `SUPPORT_BUDGET_LIVRUSTNING` sätts i `main` till ett tal som räcker för
   den trafik kunden ska tåla (det globala taket ger ungefär 75 svar per dygn),
   och `LOG_FORMAT=json` sätts.
6. Adresstaket provas från två nät.
7. `NEXT_PUBLIC_SNAJP_WIDGET_URL` i Livrustnings Vercel-projekt byts till
   `https://www.snajp.se`, och sajten driftsätts om.

Bör göras men stoppar inte en pilot med liten trafik: en oberoende övervakning
utanför Railway, en reservmodell hos leverantören, och en reserv för Redis
under drift. De två sista ändrar hur agenten körs och ska mätas före och efter.

Vill man stänga av widgeten: ta bort `NEXT_PUBLIC_SNAJP_WIDGET_NYCKEL` i
Livrustnings Vercel-projekt och driftsätt om.

## 9. Tillägg 2026-12-01: chatten ska tåla 100 frågor och många besökare

Efter rapporten beställde Sebbe att widgeten "får inte ge felkoder eller bli
slö efter 100 frågor", ska "kunna hantera många olika frågor samtidigt", och
att vi ska "säkerställa att den inte låser sig". Arbetet ligger på grenen
`widget/chatt-stabilitet` och är inte släppt till någon miljö. Design:
`docs/PLAN-CHATT-STABILITET-2026-12-01.md`. Beslut: `docs/BESLUT.md` 2026-12-01.

**Det som ändrats** står i `docs/WIDGET.md` (Skyddet mot missbruk, Drift och
larm): taken räknas i frågor och är högre, tolv svar tas fram åt gången, kön
ger ett besked, chatten visar bara egna besked på besökarens språk, en fallen
fråga går att skicka igen, och ett sent svar läggs in när det kommer.

**Prov, lokalt** (`scripts/chattprov.py` genom Next-proxyn, fejkmodell med en
sekunds paus per steg, tolv arbetare, minneslagring, Redis-ersättare):

| Prov | Utfall | Fil |
|---|---|---|
| 100 frågor i ett samtal | 100 svar, ingen nekad. Median 4,36 s för de tio första, 4,15 s för de tio sista | `prov-100-fragor-lokalt.json` |
| 30 besökare, tre frågor var, olika adresser | 90 svar, ingen nekad. Median 11,7 s, längsta 16,4 s. 45 såg "din fråga står på tur" | `prov-30-besokare-lokalt.json` |
| Samma, alla bakom en adress | 90 svar, ingen nekad. Median 11,4 s, längsta 15,6 s | `prov-30-besokare-samma-adress-lokalt.json` |
| Redis stoppad mitt i ett prov | Under avbrottet: 503 med vänlig text, chatten visar det allmänna beskedet. Pågående frågor föll inom sekunder, ingen hängde | inte sparad |

**Ett fel hittades i avbrottsprovet och är rättat.** Startade Redis om utan
sina data letade köns läsare efter en grupp som inte fanns, för alltid: nya
frågor togs emot men ingen läste dem förrän api:t startades om. Felet fanns
sedan förut och gällde också leadsens kö. Test:
`tests/test_chatt_strom.py::test_strommen_aterhamtar_sig_nar_redis_tappat_sina_data`.

**Inte visat:**

- **100 frågor i ett samtal med riktig modell.** Provet i development
  2026-12-02 (se sist i avsnittet) stoppades av dygnsbudgeten efter 49 svar.
  Svarstiden i ett långt samtal är alltså mätt över 49 frågor, inte 100.
- **Tolv arbetare under ihållande last.** 30 samtidiga frågor gick igenom mot
  riktig modell. Flera vågor i följd (30 besökare med tre frågor var) är inte
  körda, eftersom budgeten tog slut.
- **Hela provet mot Postgres.** De lokala proven med 100 frågor och 30 besökare
  är körda mot minneslagring. Proven i development gick mot Postgres, men nådde
  bara 49 frågor i ett samtal och 30 samtidiga.
- **En verklig omstart av Redis i driften.** Se nedan vad CI visar och inte visar.
- **100 frågor på ett dygn, i development eller produktionen.** Dygnsbudgeten
  på 2 M token räckte till 49 korta svar hos `testkund` och 30 fylligare hos
  `livrustning`, inte de ungefär 75 som designen räknade med. Det är ett värde
  i Railway och ett beslut om kostnad, inte kod.
- **Besökarens adress bakom Railways kant**, som förut (avsnitt 7).

**Visat i CI 2026-12-02** (PR #129, efter att grenen pushats):

| Vad | Utfall |
|---|---|
| Taken och historikens fråga mot Postgres 17 (`tests/db/test_chattak_db.py`, `test_samtalsrader_db.py`) | Tre tester gröna. De stod först inte i databasstegets lista i `verify.yml` och hoppades över också i CI; det är rättat, och ett överhoppat test fäller steget |
| Kölängden mot Redis 7 (`tests/redisprov`) | Gruppens `lag` är antalet poster som ingen arbetare fått: 5 efter fem frågor, 3 när två lämnats ut |
| Gränsen på 150 väntande, hela vägen genom `POST /api/chat` mot Redis 7 | Med 151 väntande: 429 med koden `ko_full`, inget läggs i kön. Med 150: frågan tas emot |
| Läsaren när Redis tappat sina data mitt i en blockerande läsning | Nästa fråga kördes efter 0,10 s |
| Samma, med varje anslutning bruten samtidigt | Nästa fråga kördes efter 0,05 s, och kön fungerade som vanligt efteråt |

Redis-proven körs i varje CI-körning från och med nu (tjänstcontainer `redis:7`).
Docker gick inte att köra på utvecklingsdatorn (WSL saknas), därför görs provet där.

Det CI **inte** visar om Redis: en verklig omstart, där Redis är borta i flera
sekunder och anslutningarna vägras under tiden (provet bryter anslutningarna och
tömmer databasen, men tjänsten står kvar), och vilken version Railway kör.
Kölängden kräver Redis 7 eller nyare. På en äldre saknas fältet `lag`, gränsen
gäller då aldrig, och `chattko.vantande` i `/health/ready` visar `null` i
stället för ett tal. Det ska läsas av i development när grenen är driftsatt där.

Ett test föll i den första CI-körningen utan att något var fel i koden:
`test_strommen_aterhamtar_sig_nar_redis_tappat_sina_data` väntade tre sekunder,
och CI:s fakeredis (2.41) blockerar läsningen i fem. Testet kortar nu läsningens
väntan i stället.

**Prov i development med riktig modell 2026-12-02** (commit `eb2c91e`,
`gemini-3.5-flash-lite`, Postgres, Redis, tolv arbetare, `scripts/chattprov.py
--utan-adress` genom webbens proxy):

| Prov | Utfall |
|---|---|
| 100 frågor i ett samtal, `testkund` | 49 svar, sedan 51 nekade med koden `budget` (429 inom 0,3 s). Inget jobb föll, ingen fråga blev hängande. Median 5,8 s, längst 7,2 s. De tio första 5,8 s, de tio sista 6,9 s: kvot 1,19 mot gränsen 1,2 |
| 30 besökare samtidigt, en fråga var, `livrustning` | 30 svar, ingen nekad, inget fel. Median 10,8 s, längst 15,9 s. Svaren kom i tre omgångar (omkring 7, 11 och 15 s), sex besökare fick köbeskedet |
| 100 frågor i ett samtal, `livrustning`, direkt efteråt | Inget svar: budgeten var slut efter de 30. 90 nekade med `budget`, de tio sista med `tak_timme` från proxyns skurspärr, eftersom nekade frågor skickas om utan väntan |
| `chattko.vantande` i `/health/ready` | Ett tal (0) före och efter proven. Railways Redis har alltså fältet `lag`, och gränsen på 150 gäller där |

Att läsa utfallen med:

- Kravet "100 frågor i ett samtal" är **inte** visat med riktig modell. Det som
  stoppade var budgeten, och chatten gav då ett eget besked och ingen felkod.
- Svarstiden steg mot slutet av de 49 frågorna (5,8 till 6,9 s). Kvoten håller
  sig under gränsen, men marginalen är liten och mätningen kort.
- 45 av `testkund`s 49 svar var korta överlämningar (130 tecken i median),
  eftersom kunden nästan saknar kunskapsbas. `livrustning`s 30 svar var
  fylligare (334 tecken i median, ingen överlämning) och drog budgeten fortare.
- Leverantören avvisade inget anrop vid tolv samtidiga. Det är prövat med en
  våg om 30 frågor, inte med ihållande last.
- Proven lade 49 testärenden hos `testkund` och 30 hos `livrustning` i
  development.
