# Chattens lärande: luckorna räknas, och svaret ges med ett klick (del 3)

Design, 2026-12-04. Del 3 av tre i arbetet med chattwidgeten. Ramen stod i
`docs/PLAN-CHATT-STABILITET-2026-12-01.md`: "frågor utan svar räknas, visas
överst och godkänns med ett klick". Sebbe 2026-12-04: "den måste fortsätta vara
snål. Kör på del 3". Valen nedan är Claudes.

## Mål

- En fråga kunskapsbasen inte kunde besvara räknas varje gång den kommer.
- Det kunderna frågar oftast står överst för den som lär upp agenten.
- Medarbetaren skriver eller rättar svaret i förslaget och godkänner. Nästa svar
  använder det.
- **Snålt:** inga nya AI-anrop, och färre än i dag när samma fråga kommer igen.

## Det som ändras inte

- Agenten skriver aldrig själv i kunskapsbasen (INV-LEARN-001).
- Dygnsbudgeten, modellen och svarets längd.
- Ingen migration. Räkningen står i förslagets `content` (jsonb).

## Läget före

- Varje tydlig fråga utan svar kostade ett AI-anrop (`cs:kb-article`, omkring
  5 000 token enligt koden), också när samma lucka redan låg och väntade.
- Dubbletter kändes bara igen på exakt samma rubrik, och rubriken skrivs av modellen.
- Modellen skrev ett artikelförslag om något kunskapsbasen saknar. Sakuppgiften i
  förslaget kunde alltså vara påhittad, och den gick inte att rätta före godkännandet.
- Ett godkännande bumpade inte kunskapsbasens version, så svarscachen kunde ge det
  gamla svaret. Två godkännanden gav två artiklar.

## Så fungerar det

1. Triagen ger redan 2–4 svenska sökord per fråga. De blir en **nyckel** (sorterade,
   utan småord). Minst två ord krävs: "pris" ensamt säger inte vad frågan gäller.
2. Bär ett öppet förslag nyckeln räknas det upp. **Inget AI-anrop görs.**
3. Annars körs steget som förut, och ser rubrikerna på de öppna förslagen. Säger det
   att frågan är densamma som ett av dem räknas det upp, och nyckeln läggs till. Nästa
   gång samma ord kommer kostar det ingenting.
4. Steget skriver bara det underlaget säger. Det som saknas står som `[fyll i: …]`,
   och ett sådant förslag går inte att godkänna förrän en människa fyllt i det.
5. I Lärande står "Frågad 7 gånger", flest frågor först. Texten går att ändra direkt i
   förslaget före godkännandet.

Frågor från testchatten och evalsviten räknas inte.

## Övervägt

| Väg | Varför inte |
|---|---|
| Vektorlikhet mellan frågorna | Ett anrop per fråga, och inbäddningarna har inte fungerat i drift |
| En egen tabell för frågorna | Migration, gallring och synk för något som ryms i förslaget |
| Agenten lägger in svaret själv | Bryter INV-LEARN-001 |

Nyckeln är avsiktligt sträng. Två olika ordval för samma fråga ger i värsta fall ett
anrop till, som i dag. Två olika frågor som slogs ihop hade dolt en lucka.

## Inte visat

- Hur ofta triagens sökord blir desamma för samma fråga, med riktig modell.
- Att modellen använder `samma_som` och `[fyll i: …]` som tänkt.

Båda kräver en körning med riktig modell, och den kräver Sebbes ok.
