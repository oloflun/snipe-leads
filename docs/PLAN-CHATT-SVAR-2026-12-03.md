# Chattens svar: fylligare och närmare frågan (del 2)

Design, 2026-12-03. Del 2 av tre i arbetet med chattwidgeten. Del 1
(stabilitet) är klar i `docs/PLAN-CHATT-STABILITET-2026-12-01.md`; del 3
(snabbare lärande) är inte påbörjad.

## Varför

Sebbes krav 2026-12-01: chatten ska vara smart, ha ett stort ordförråd,
koppla snabbare till vad kunden frågar specifikt, och kunna detaljera och
förklara väl. Den ska kunna hantera många olika frågor samtidigt.

Sebbe hoppade över frågorna och bad om designen direkt (2026-12-03). Det som
står nedan om vad "bättre" betyder är därför min tolkning av kravet, inte hans
ord.

## Läget i dag

Mätt med evalsviten i development 2026-11-18 (`modellbyte-dev-2026-11-18`,
`gemini-3.5-flash-lite`, samma modell som nu):

| | Utfall |
|---|---|
| Godkända fall | 48 av 50 |
| Svarslängd | median 33 ord (192 tecken), längst 138 ord |

Svaren är korta för att kedjan är byggd så:

- Grundprompten säger "sikta på 40–120 ord" (`agent-core/prompts/support-systemprompt.md` §8.2 punkt 4)
  och "Ett kort men korrekt svar är ett lyckat svar" (§2).
- Mallarna börjar med "Direkt svar i 1–2 meningar".
- Sökningen ger 3 träffar per sökfråga och högst 5 artiklar totalt
  (`search_kb(limit=3)`, `KB_TAK = 5` i `support_agent.py`).
- Triagen skriver en sökfråga med "gärna ett synonymt ord".
- Ett meddelande med flera frågor söks som en enda fråga.
- Evalsviten underkänner svar över 1 200 tecken (`SUPPORT_MAX_TECKEN`), och
  webbkanalen klipper vid 1 500 (`_korta_svar`).

Livrustnings kunskapsbas är 22 korta artiklar (53–1 199 tecken). Att dela
artiklar i stycken skulle därför inte ge något; att hämta fler gör det.

## Mål

1. **Förklarar när frågan kräver det.** En hur- eller varför-fråga får det
   direkta svaret först och sedan förklaringen ur källorna: varför, hur det går
   till, steg i ordning.
2. **Träffar den specifika frågan.** Kundens egna ord och vardagliga ord hittar
   rätt artikel, även när artikeln använder fackord, och tvärtom.
3. **Flera frågor i samma meddelande** besvaras var för sig, i den ordning
   kunden ställde dem.

## Inte mål

- Byte av modell eller tänkande i fler steg (Antons beslut, och budgeten är
  redan det som bromsar).
- Snabbare lärande (del 3).
- Snabbare svar, utöver det som följer av ändringarna.

## Får inte hända

- Ett fylligare svar får aldrig innehålla en uppgift som inte står i en källa
  (INV-GROUND-002). Längden kommer ur källorna, inte ur modellen.
- Ja/nej- och faktafrågor får inte bli längre. "Öppnar ni klockan nio?" ska
  fortfarande få en mening.
- Kostnaden per svar får inte öka mer än omkring 10 %. Dygnsbudgeten räckte
  till 30 svar hos Livrustning 2026-12-02.
- Inga nya tester i chatten utan Sebbes ok (budgeten).

## Vägar

| Väg | Vad | Bedömning |
|---|---|---|
| A. Bara instruktionerna | Längdregeln anpassas efter frågan, i grundprompten och överlagret | Billigast, men hjälper inte när sökningen missar rätt artikel |
| **B. Instruktionerna och sökningen** | A, plus fler träffar, bredare sökord och en sökning per delfråga | **Vald.** Täcker alla tre målen, kostar några procent fler token |
| C. Starkare modell eller tänkande i svarssteget | Byt modell för `cs:draft-response` | Valdes bort: Antons beslut, flera gånger dyrare, och budgeten bromsar redan |

## Design (väg B)

### 1. Längden följer frågan

Grundprompten §8.2 punkt 4 byts från "sikta på 40–120 ord" till en regel per
slag av fråga:

- **Ja/nej eller en enskild uppgift** (pris, tid, plats): en till tre meningar.
- **Hur, varför eller jämför:** det direkta svaret i första meningen, sedan
  förklaringen ur källorna. Upp till omkring 200 ord. Numrerade steg när
  kunden ska göra något i ordning.
- **Flera frågor:** ett kort stycke per fråga, i kundens ordning.
- Aldrig längre än källorna bär. Finns bara en mening i källan blir svaret en
  mening, plus erbjudandet om en kollega.

Samma regel står i överlagret `agent-core/overlays/support-conversation.md`
(den sanktionerade ytan, INV-SKILL-005), så att svarssteget och
humaniseraren får den. Skillsen ändras inte. §2 ("Ett kort men korrekt svar
är ett lyckat svar") står kvar: den rangordnar korrekt före trevligt.

Svaret hålls under 1 400 tecken så att webbkanalens klippning vid 1 500 inte
skär i det. Evalsvitens formattak höjs från 1 200 till 1 450 tecken.

### 2. Sökningen hittar mer, med kundens ord

- **Fler träffar:** 5 per sökfråga i stället för 3, och högst 8 artiklar i
  stället för 5. Med Livrustnings artiklar är det i snitt omkring 1 600 tecken
  mer per steg.
- **Bredare sökord:** triagens `sokfraga_sv` blir 2–4 sökord eller korta
  fraser: kundens eget ord, det vardagliga ordet och fackordet
  ("hjärtstartare AED defibrillator", "intyg certifikat diplom").
- **Delfrågor:** triagen får ett nytt fält, `delfragor`, en lista med högst tre
  frågor när meddelandet innehåller flera. Varje delfråga söks för sig,
  parallellt, och träfflistorna slås ihop som i dag.
- **Svarssteget** får delfrågorna i uppgiften och ska besvara var och en.
  Faktagrinden prövar svaret som förut.

### 3. Betydelsesökningen

En kommentar i `support_agent.py` säger att sökningen på betydelse
(embeddings) aldrig har fungerat i praktiken och att bara ordsökningen körs.
En nyare väg via Vertex finns, så kommentaren kan vara inaktuell. Det
kontrolleras utan chattanrop, genom att läsa vad som finns i development. Är
den trasig blir det en egen fråga till Anton, inte en del av den här ändringen.

## Kostnad

Uppskattning, inte mätt:

| | Token per svar |
|---|---|
| I dag (`docs/KOSTNADER-SPRAKMODELL.md`) | omkring 27 000 |
| Tre artiklar till, i tre steg | omkring +1 500 |
| Längre svar, i svarssteget och humaniseraren | omkring +300 |
| **Efter** | **omkring 28 800 (+7 %)** |

Med samma dygnsbudget blir det alltså omkring 7 % färre svar per dygn.

## Mätning

PR-mallen kräver mätning före och efter för en ändrad prompt.

**Gratis, i CI:**

- Enhetstester för delfrågorna, sökorden, de nya taken och att längdregeln
  står i grundprompten och överlagret.
- Sökträff på evalsvitens 50 frågor mot ögonblicksbilden av Livrustnings
  kunskapsbas, före och efter, i CI:s Postgres. Bara ordsökningen, eftersom
  CI saknar embeddings.

**Med riktig modell, bara efter Sebbes ok:**

- **Före:** den befintliga körningen från 2026-11-18 (48/50, median 33 ord).
  Samma modell och samma kunskapsbas, och del 1 ändrade inget i svarskedjan.
  Ingen ny körning behövs.
- **Efter:** en körning av evalsviten i development (omkring 17 kr). Den går mot
  evalkunderna (`eval-…`), som har egen budget. Livrustnings och testkundens
  budgetar påverkas inte.
- **Nya fall:** fem förklaringsfall med flera krävda uppgifter och tre fall med
  flera frågor i ett meddelande, skrivna ur ögonblicksbilden. De saknar
  föremätning, och redovisas därför bara som efter-utfall.

**Godkänt när:**

- minst 48 av de 50 gamla fallen går igenom;
- inget nytt fel i `inga_fel` (påhitt);
- svaren på hur- och varför-frågor är tydligt längre;
- svaren på ja/nej-frågor inte är längre;
- de nya fallen går igenom.

## Utrullning

PR mot `development`. Släppet till `main` är Antons beslut.

## Mina val som Sebbe kan ändra

- Taket på 200 ord för förklarande svar, och 1 400 tecken totalt.
- 5 träffar per sökfråga och högst 8 artiklar.
- Högst tre delfrågor per meddelande.
- Att grundpromptens längdrad ändras, och inte bara överlagret. Två regler
  som säger emot varandra ger ett osäkert utfall.
