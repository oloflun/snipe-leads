# Språkmodellens kostnad: underlag, spärrar och uppföljning

Skapad 2026-11-20 på Antons beställning: "spara det här kostnadsunderlaget att
följa upp, se även hur du kan begränsa och hålla koll på kostnaden så den inte
sticker iväg av misstag." Mätningarna bakom finns i
[`compliance/modellbyte-underlag.md`](compliance/modellbyte-underlag.md)
§ 3.7, § 4 och § 6.6. Besluten finns i [`BESLUT.md`](BESLUT.md) 2026-11-20.

## 1. Vad som körs (development 2026-11-20, main sedan 2026-11-22)

| Steg | Modell | Pris i `eu`, USD per M tokens (in / ut) |
|---|---|---|
| Support, triage, Iris-utkast, humanizer, profil (`MODEL`) | gemini-3.5-flash-lite | 0,33 / 2,75 |
| Webbplatsbedömningen (`VISION_MODEL`) | gemini-3.8-flash | 0,825 / 4,125 till 2026-12-31, därefter 1,65 / 8,25 |
| Kvitton (`KVITTO_MODEL`) | gemini-3.8-flash, men pausade och utan verkan | |

Tänkandet räknas som utdata. `eu`-priset är AI Studios globala pris plus 10 %.
Dollarn räknas som 10,5 kr.

## 2. Kostnad per enhet

| Enhet | Kostnad | Källa |
|---|---|---|
| En webbplatsbedömning med 3.8 | 0,047 kr (0,094 kr från 2027) | 2,59 kr för 55 bildbedömda sajter, 2026-11-18 |
| Samma med Lite | 0,011 kr | 0,59 kr för samma sajter |
| **Merkostnad för 3.8 per 100 leads** | **3,60 kr (8,40 kr från 2027)** | Antons godkännande 2026-11-20: "fullt acceptabelt" |
| Skärmbild per sajt (ScrapeGraph) | 2 krediter, 7 med stealth | Samma oavsett modell |
| Hela evalsviten med Lite (50 support, 7 golden, 50 triage, 10 utkast) | 17 kr | 2026-11-20 |
| 1 000 supportchattar med Lite | ~160 kr | Underlaget § 4 |
| 1 000 triagerade mejl med Lite | ~49 kr | Underlaget § 4 |
| Leads per månad med Lite överallt, vid oktobers volym | ~1 340 kr | Underlaget § 4 (354 M tokens i månaden) |
| Efterkontrollen (P8): en sökning (grounded uppslag med Lite) | ~0,37 kr, **beräknad, inte mätt** | Antaget pris för sökgrundningen 35 USD per 1 000 frågor och 10,5 kr/USD; tokens försumbara (en kort fråga). Priset ska stämmas av mot Cloud Billing (SKU för Grounding with Google Search) |
| Efterkontrollen: en sida med JavaScript (ScrapeGraph) | 2 krediter, **beräknad** | Samma läge som skärmbilden ovan |
| Efterkontrollen: register, domängissningar, startsidan och kontaktsidorna | 0 kr | allabolag, hitta.se, HEAD och vanlig hämtning; aldrig ScrapeGraph (`betald=False`) |
| **Efterkontrollen per ring- eller ej kvalificerat bolag, högst** | **~0,37 kr + 6 krediter**, beräknad | Taket per bolag: en sökning och tre sidor med JavaScript. De flesta bolag når inte taket: sökningen körs bara när register och gissningar inte gav en sajt och körningen inte redan sökt bolaget, JavaScript bara när sajten inte gick att läsa utan. En svag gissning (delnamn, `.com`, `.nu`, bindestreck) får aldrig en sida med JavaScript. En sökning räknas som kostnad bara när anropet faktiskt gick iväg |
| Hämtningen av kundens webbplats med säljfakta (P7): språkmodellen | högst 8 anrop per hämtning (4 utan säljprofilen, som förut), högst 24 000 tecken sidtext per anrop. Ungefär 100 000 tokens när taket nås, runt 0,45 kr med Lite. **Beräknad, inte mätt** | `app/kb_skanning.py`, `SALJ_MAX_LLM_ANROP`, `MAX_LLM_ANROP`, `TECKEN_PER_ANROP`. Kronorna efter förhållandet i avsnitt 3 (40 M tokens är omkring 180 kr). Stöd och sälj tas ut i samma anrop, så en kund med båda betalar inte två gånger. Mäts ur den första skarpa hämtningen |
| Hämtningen av kundens webbplats: en sida med JavaScript (ScrapeGraph) | 2 krediter, **beräknad** | Samma läge som skärmbilden ovan. Bara för en sida som inte gav text utan JavaScript |
| **Hämtningen av kundens webbplats, högst** | **~0,45 kr + 10 krediter per hämtning**, beräknad | Taken: 8 anrop och 5 sidor med JavaScript. Sidorna hämtas annars direkt från kundens sajt, 0 kr |

Utkasten är huvuddelen av leadsens kostnad: ett utkast läste omkring 150 000
tokens med 2.5-flash. **Siffran per lead för Lite är inte uppmätt i drift.**
Den ska tas fram ur de första skarpa körningarna (avsnitt 5).

## 3. Spärrarna som finns i dag

| Spärr | Var | Värde nu | Vad den skyddar | Svaghet |
|---|---|---|---|---|
| Leadsbudget per kund och dygn | `app/leads/budget.py`, `LEADS_DAILY_TOKEN_BUDGET` | 40 M i development (sedan 2026-11-21) och main (sedan 2026-11-22) | Nya körningar avvisas när taket nås. Förvarning vid 80 % till `platform_events`. 40 M är omkring 180 kr per kund och dygn med Lite. Ett jobb som redan står i kön stoppas inte. |
| Supportbudget per kund och dygn | `app/budget.py`, `SUPPORT_BUDGET_<SLUG>` och `SUPPORT_DAILY_TOKEN_BUDGET` | Livrustning: 1 M tokens. Globalt: 2 M i development (2026-11-21) och main (2026-11-22) | Chatten svarar 429 när taket nås. Förvarning vid 80 %. | – |
| Chattens tak per kund och timme (den anonyma chatten) | `app/api/rate_limit_db.py`, `SUPPORT_CHATT_TIMTAK_<SLUG>` | 400 frågor (på grenen `widget/chatt-stabilitet`, inte släppt) | Besökarna får "Det är många som frågar just nu". Budgeten ovan nås först: 2 M tokens är ungefär 75 svar per dygn vid 27 000 tokens per svar (räknat ur avsnitt 2, inte uppmätt per kund) |
| Webbpoolens dygnstak | `app/leads/webbpool.py`, `WEBBPOOL_DAGSTAK` | 300 domäner (kodens standard) | Högst omkring 14 kr bildmodell per dygn, plus 600–2 100 ScrapeGraph-krediter | Räknas per process. En omstart nollställer räknaren. |
| ScrapeGraph-tak per körning | `app/leads/sidhamtning.py` | Per körning | Stoppar betalda hämtningar i en körning | Krediten är förbetald, så den sätter ett naturligt tak. |
| Efterkontrollen per bolag (P8) | `app/leads/efterkontroll.py`, `TAK_SOKNINGAR`, `TAK_JS_SIDOR` | 1 sökning och 3 sidor med JavaScript | Ett bolag kan aldrig kosta mer än ~0,37 kr + 6 krediter (beräknat) | – |
| Efterkontrollen per körning | `EFTERKONTROLL_SOK_PER_KORNING`, `EFTERKONTROLL_JS_PER_KORNING` | 20 sökningar och 30 sidor (kodens standard), delat av körningens alla sökrundor och svepet efter den | Högst ~7,40 kr + 60 krediter per körning (beräknat). JavaScript-sidorna räknas dessutom mot körningens webbtak i sidhämtningen | Räknas per process: en omstart mitt i en körning ger den ett nytt tak |
| Efterkontrollens dagliga svep | `EFTERKONTROLL_BETALT_DAGLIGT` (betalda steg i svepet), `EFTERKONTROLL_DAGSTAK` (rader per kund och dygn, räknat i databasen), `EFTERKONTROLL_SOK_PER_DYGN`, `EFTERKONTROLL_JS_PER_DYGN` | **Betalda steg av som standard** (osatt = av, `1` slår på): svepet kostar då 0 kr. 20 rader per kund och dygn; påslaget 20 sökningar och 30 sidor per kund och dygn. Bara i main (inte i spegeln), inte för pausade kunder, kunder i testläge eller demokunderna, aldrig enskilda firmor. Bara rader från de senaste 90 dygnen, högst två dagliga skrivningar per rad | Avstängt 0 kr; påslaget högst ~7,40 kr + 60 krediter per kund och dygn (beräknat) | Sök- och sidtaket per dygn räknas per process; radtaket i databasen håller ändå sökningarna till högst 20 per kund och dygn |
| Efterkontrollens stängda läge | `EFTERKONTROLL_BETALT=0` stänger de betalda stegen överallt, `LEADS_EFTERKONTROLL=""` hela kontrollen, `EFTERKONTROLL_DAGSTAK=0` det dagliga svepet | Körningen och svepet efter den: på (osatt). Det dagliga svepet: betalt av | Ett kvot- eller kreditfel från sökningen stänger den i tio minuter i processen; ScrapeGraphs kreditpaus gäller JavaScript-sidorna. Ett steg som inte körs står i bolagets spår (`stangt`). Bara `kredit_slut`, `tak` och `tid` tas om av svepen; en rad som är ofullständig för att betalt är avstängt eller nyckeln saknas tas inte om (samma svar, ingen ny kostnad) | – |
| Efterkontrollens tidsgränser | `EFTERKONTROLL_MAX_S_BOLAG`, `EFTERKONTROLL_MAX_S_RUNDA` | 45 s per bolag, 300 s per sökrunda | Kontrollen äter aldrig sökrundans 15 minuter; det som inte hinns tas av svepet efter körningen | – |
| Hämtningen av kundens webbplats (P7) | `app/api/kb.py`: `SKANNINGAR_PER_TIMME`, `SIDOR_PER_TIMME`; `app/kb_skanning.py`: `SALJ_MAX_SIDOR`, `SALJ_MAX_LLM_ANROP`, `KB_JS_PER_SKANNING`, `KB_JS_PER_DYGN`, `KB_SKANNING_JS` | 5 hela hämtningar och 30 enskilda sidor per kund och timme. 40 sidor och 8 modellanrop per hämtning med säljprofilen (20 och 4 utan). JavaScript: 5 sidor per hämtning och 20 per kund och dygn, räknat i databasen. En hämtning i taget per kund, med eller utan `spara` | Högst ~0,45 kr + 10 krediter per hämtning och 40 krediter per kund och dygn (beräknat). Modellanropen räknas dessutom mot kundens vanliga tak. `KB_SKANNING_JS=0` stänger JavaScript-hämtningen; utan nyckel eller med slut kredit går inget anrop ut, och läget står i hämtningens svar (`js.lage`). Demonyckeln får aldrig JavaScript-hämtningen, säljprofilen eller enskilda sidor | **Taken reserveras innan anropet går ut** (rättningen 2026-12-05, `reservera_rate_events`: räkning och bokföring i en sats under ett lås per kund och slag). Hämtningen reserverar sina 5 JavaScript-sidor av dygnets 20 när den startar och lämnar tillbaka dem som inte användes när den är klar; samtidiga hämtningar kan därför inte läsa samma saldo, och dygnstaket går inte att överskrida. Timtaken (5 hämtningar, 30 sidor) bokförs på samma sätt när hämtningen startar. Går JavaScript-räknaren inte att läsa eller skriva går inget anrop ut, med läget `raknare_fel` (stängt hellre än öppet); timtaken släpper i samma läge igenom, som den vanliga takten, eftersom de gäller takt och inte kostnad. Två JavaScript-anrop i rad som faller (ogiltig nyckel, tjänsten nere) stoppar resten av hämtningens JavaScript-anrop, läge `fel`. En reservation som inte går att lämna tillbaka står kvar: för högt räknat, aldrig för lågt. Hela jobbet avbryts efter 12 minuter (`JOBB_MAX_SEKUNDER`) |
| Google Cloud, kreditkontot | `0159BE-C0FCCA-881885`, projekt `rock-sentinel-515323-r8` | Budget 3 000 kr/mån (brutto, larm 50/80/100 % utfall och 100 % prognos). Tak 8 000 kr/mån på Vertex. Båda sedan 2026-11-21 | Larm vid varje oväntad ökning. Taket pausar Vertex i projektet | Taket slår inom minuter, inte direkt. Kontot är ett betalkonto, så kortet dras när krediten är slut |
| Google Cloud, reservkontot | `01ED6E-368813-0D5E07`, projekt `snajp-vertex-reserv` (olofantonlundin) | Budget 3 000 kr/mån (brutto, larm 50/80/100 % och 100 % prognos). Tak 8 000 kr/mån på Vertex. Båda sedan 2026-11-30 | Reserv när kreditkontot tar slut: 2 979 kr kredit till 2027-02-28. Byts in med `python scripts/vertex_nyckel.py --till snajp-vertex-reserv --env <miljö> --apply` | Uppgraderat betalkonto, så kortet dras när krediten är slut. Bär ingen trafik förrän det byts in |
| Google Cloud, Snajp-kontot | `01D8D9-D35BE6-BE0D5D`, projekt `snajp-506221` | **Ingen budget, inget larm, inget tak** | – | Bär inget sedan 2026-11-22 (main flyttad). Läggs ned eller får en budget |

Sedan 2026-11-22 fakturerar både development och main kreditprojektet
(samma servicekonto; ett eget för main återstår, se avsnitt 4, punkt 5).

## 4. Spärrarna Anton godkände 2026-11-21

Anton: "Det låter bra, men vi ska använda oss av det nya kreditprojektet även
för main". Läget per punkt står sist i varje punkt.

1. **Budget med larm i Google Cloud** (bara larm, stoppar inget). Förslag:
   3 000 kr i månaden för projektet, med mejl vid 50, 80 och 100 % av faktiskt
   utfall och vid 100 % av prognosen. Fångar varje oväntad ökning, vad den än
   beror på. **Gjort** på kreditkontot (3 000 kr, brutto före kredit).
2. **Utgiftstak på Vertex** ("Spend cap enforcement", GA november 2026, gäller
   `aiplatform.googleapis.com`). Taket pausar Vertex i hela projektet tills det
   lyfts, alltså även kundernas chatt. Det ska därför ligga långt över det
   normala, som sista skydd mot en skenande loop. Förslag: 8 000 kr i månaden. **Gjort** på
   kreditprojektet.
   Taket kräver exakt trösklarna 50/80/100 %. Det räknas på uppskattad
   bruttokostnad och slår inom minuter, men inte direkt, och det som hinner
   användas faktureras ändå.
3. **Sänk leadsbudgeten** från 150 M till omkring 40 M tokens per kund och dygn.
   Det rymmer en körning på 200 leads (~30 M) med marginal och motsvarar
   omkring 180 kr per kund och dygn med Lite, mot 670 kr i dag. **Gjort i
   development.** Main fick det 2026-11-22.
4. **Sätt ett globalt supporttak**, till exempel `SUPPORT_DAILY_TOKEN_BUDGET`
   = 2 M tokens per kund och dygn (omkring 12 kr med Lite), så att nya kunder inte
   startar utan tak. Livrustnings eget värde gäller före det globala. **Gjort i development och main.**
5. **Development och main till kreditprojektet.** Driften blir gratis så länge
   krediten räcker (omkring 2 600 kr kvar efter 2026-11-20). **Development gjort**
   2026-11-21. **Main flyttad 2026-11-22** med Lite och 3.8 (mains kod stöder `eu`). Ge main ett eget servicekonto i
   projektet vid bytet (JURIDIK_ATGARDER #14). Skillen `vertex-gratiskrediter`
   beskriver uppsättningen.

## 5. Uppföljning

| När | Vad | Hur |
|---|---|---|
| Efter de första 2–3 skarpa körningarna med Lite | Faktisk kostnad per lead och per körning, mot uppskattningen i avsnitt 2 | Tokens ur `agent_runs` (`LEADS_BUDGET_AGENT_TYPES`) × priset ovan, och Vertex-raden i Cloud Billing → Reports filtrerad på tjänsten |
| Varje månadsskifte | Vertex-kostnad per modell (SKU) mot prognosen i avsnitt 2 | Cloud Billing → Reports, gruppera på SKU. Kreditprojektet: Credits-sidans "Remaining value", inte Reports (som visar nettot efter kredit) |
| Före 2026-12-31 | 3.8:s pris dubblas. Bildbedömningen går från 0,047 till 0,094 kr per sajt. | Ingen åtgärd krävs, eftersom Anton har godkänt det. Stäm av prognosen. |
| Före 2027-01-28 | Inget att göra för oss: 3.6 och 3.7 stängs, men vi kör ingen av dem | – |
| När main får ett eget servicekonto | Skapa kontot i kreditprojektet och byt mains `GOOGLE_SERVICE_ACCOUNT_JSON` (main delar i dag developments) | Kontrollera Vertex-anrop i mains logg efter deployen |
| När krediten närmar sig noll | Kortet börjar dras. Budgeten mejlar på bruttokostnaden, inte på krediten | Credits-sidans "Remaining value" vid månadsskiftet |
| När en kund läggs till | Att kunden har ett supporttak | `SUPPORT_BUDGET_<SLUG>` eller det globala taket (punkt 4) |

Båda budgetarna skriver sina förvarningar (80 %) och stopp (100 %) till
`platform_events`.

## 6. Läckan 2026-11-22 till 29: uppföljningssvepet

Kreditkontot drog 1 469 kr brutto på nio dagar. 338 kr var modellprovet
2026-11-20 och omkring 17 kr leadskörningarnas bildbedömning. Resten, omkring
1 100 kr, var Lite-anrop dygnet runt som växte från 10 M till 52 M inputtokens
per dygn. Orsaken var uppföljningssvepet i main: en uppföljning som en grind
stoppade köades inte, och svepet skrev om den var tionde minut. Rättat med
migration 160 och `STOPP_PAUS`/`MAX_STOPP` i `follow_up_generator.py`
(`BESLUT.md` 2026-11-29). Läckan i siffror: omkring 200 kr per dygn, så krediten
hade tagit slut runt 2026-12-07 och kortet börjat dras.

**Hur en sådan läcka syns:** Cloud Billing → Reports, en dag i taget, grupperat på
SKU. Leadskörningar syns som `Gemini 3.8 Flash Regional Image Input`. Lite-tokens
utan bildrader under ett dygn utan körningar betyder att något i bakgrunden
anropar modellen. Tidsmönstret per minut finns i Metrics Explorer:
`sum(increase(aiplatform_googleapis_com:publisher_online_serving_token_count{type="input"}[1m]))`.

Budgeten på 3 000 kr/mån fångade inte läckan, eftersom den bara mejlar vid 50 %
(1 500 kr) och läckan låg under det fram till nu.
