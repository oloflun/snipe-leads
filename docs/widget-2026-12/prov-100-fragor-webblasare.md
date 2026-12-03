# Prov i webbläsaren: 100 frågor i samma samtal, och beskeden vid fel

Kört 2026-12-01 mot den lokala provmiljön (`snajp-support/lokal_chattprov.py`:
fejkmodell med en sekunds paus per steg, tolv arbetare, minneslagring och en
Redis-ersättare) och chattens egen sida, `/embed/<Livrustnings publika nyckel>`,
i en riktig webbläsare (800 × 600, utvecklingsläge). Frågorna skrevs och
skickades av ett skript i sidan, genom fältet och skicka-knappen.

Design: `docs/PLAN-CHATT-STABILITET-2026-12-01.md`, mål 1, 3 och 4.

## 100 frågor i samma samtal

Alla 100 frågor fick svar i samma samtal. Ingen felbubbla visades, och ingen
bubbla innehöll en statuskod. Provet tog 646 sekunder (testsviten kördes
samtidigt på samma dator, så tiden per svar säger inget här; den mäts i
`prov-100-fragor-lokalt.json`).

| Mätning | Efter 10 frågor | Efter 100 frågor |
|---|---|---|
| Bubblor i samtalet | 20 | 200 |
| Element i sidan | 177 | 717 |
| Samtalets höjd | 1 288 px | 12 808 px |
| Omritning när ett tecken skrivs, median av 30 | 10,5 ms | 7,4 ms |
| Samma, längsta | 14,4 ms | 44,5 ms |
| Rullning från botten till toppen och tillbaka, median av 10 | 0,2 ms | 1,0 ms |
| Samma, längsta | 1,3 ms | 1,9 ms |

Kravet var att ingen av tiderna skulle gå över 100 ms vid fråga 100. Det höll
med god marginal, så antalet ritade bubblor är inte begränsat. Mätningarna är
gjorda i utvecklingsläge, som är långsammare än ett produktionsbygge.

Omritningen mättes som tiden för en inmatningshändelse i fältet (React ritar om
synkront i händelsen), och rullningen som tiden för att flytta samtalet till
toppen och tillbaka med framtvingad layout.

## Beskeden vid fel

| Läge | Hur det framkallades | Vad chatten visade |
|---|---|---|
| Sessionens tak per timme, svenska | Sessionens 150 frågor fylldes mot backenden, sedan en fråga i chatten | "Det har kommit många frågor på kort tid. Vänta en stund och försök igen. Du når oss också direkt på info@nicetobealive.se eller 070-733 32 54." Texten låg kvar i fältet och knappen var upplåst. |
| Samma, engelska | Språket bytt till engelska, sidan omladdad | "A lot of questions have come in a short time. Please wait a moment and try again. You can also reach us directly at info@nicetobealive.se or 070-733 32 54." |
| Redis nere, engelska | Redis-ersättaren stoppad, sedan en fråga | "The answer could not be produced this time. Please try again in a little while." med kontaktraden, inom en sekund. Texten låg kvar i fältet och knappen var upplåst. |

Ingen av bubblorna innehöll en statuskod, en teknisk term eller två språk.

## Ett svar som dröjer

Backenden startades med 58 sekunders paus per modellsteg, så att ett svar tog
ungefär fyra minuter, längre än chatten väntar aktivt.

| Tid efter att fråga A skickades | Vad som hände |
|---|---|
| 0 s | Fråga A skickad. Fasraden gick genom "Läser din fråga", "Söker efter svaret" och "Skriver svaret" |
| 224 s | Chatten slutade vänta och visade "Det tar längre än vanligt. Svaret kommer här så fort det är klart." Fältet var upplåst |
| 224 s | Fråga B skrevs och skickades |
| 234 s | Svaret på A kom. Det lades in direkt efter fråga A, före fråga B, och väntebeskedet togs bort |

Ordningen i samtalet efteråt: fråga A, svaret på A, fråga B, och fasraden för
B. Förut hade svaret på A aldrig visats utan en omladdning.

## Inte sett i webbläsaren

- **Full kö** (`ko_full`) och **ett fallet jobb**. Deras texter kommer ur samma
  tabell och är prövade i `lib/snajp/chattbesked.test.ts`, men de är inte
  framkallade i chatten.
- **Beskedet "din fråga står på tur"** i chattfönstret. Backenden skickade
  fasen till 45 av 90 frågor i provet med trettio besökare
  (`prov-30-besokare-lokalt.json`), och texten är prövad i
  `lib/snajp/chattfas.test.ts`, men raden är inte sedd i fönstret.
- Widgeten på en kunds sajt (knappen och iframen). Provet gjordes på chattens
  egen sida, som är det iframen visar.
- En riktig telefon.
