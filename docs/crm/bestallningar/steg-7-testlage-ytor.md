# Steg 7 C: testkundens läge i gränssnittet

**Beställare:** Anton, 2026-12-03 (`docs/BESLUT.md`, posten "Det nya gränssnittet tar över /dashboard och
/admin, och testkunden får ett eget läge"). Hans krav på ytan: "Detta behöver kommuniceras enkelt men
tydligt i onboardingen, bannern i demoläget och i körningar, med alternativet för att registrera sig för
provperioden och testa alla funktioner i 2 mån."

**Du är byggaren.** Du delegerar inte till egna agenter. Inga git-skrivningar. Ingen server, ingen `tsc`,
ingen `next build` (orkestratören kör typkontrollen och tar bilderna). Enskilda nodtester får köras.

Läs först: `docs/crm/bestallningar/ui-gemensamt.md`, `docs/crm/DESIGN-CRM.md`, `docs/crm/TESTLAGE.md`
(kontraktet från backenden: det är facit för ändpunkter, fält och felkoder, läs inte backendens kod för
att gissa något annat), `docs/crm/bestallningar/steg-7-adresser.md` § 1 (adresserna som gäller nu),
`components/crm/app/Banderoll.tsx`, `components/crm/app/CrmRam.tsx`, `components/crm/app/konto/Onboarding.tsx`,
`lib/crm/onboarding.ts`, `lib/actions/onboarding.ts`, `lib/actions/testlage.ts`,
`components/crm/app/iris/KorIris.tsx`, och `CLAUDE.md` i roten (regeln "En ny funktion byggs in i den
befintliga ytan, aldrig ovanpå den" och regeln om att följa flödet).

## 1. Vad som ska finnas

1. **Onboardingen.** Kryssrutan "Hoppa över organisationsnumret" ersätts av ett val mellan två vägar, som
   två jämbördiga alternativ i formulärets egen form (inte en ny ruta ovanpå):
   - **Starta provperioden:** alla funktioner i två månader utan kostnad, med mejl och eget CRM kopplat
     och riktiga utskick. Kräver organisationsnummer och faktureringsadress, som i dag.
   - **Testa först:** kör med egna uppgifter och se vad agenterna gör. Inget skickas, inget kopplas, högst
     10 körningar per dygn. Inga bolagsuppgifter krävs. Det går att starta provperioden senare utan att
     något går förlorat.
   Valet styr samma fält som kryssrutan gjorde (`testkund`). Provperioden är förvald.
2. **Banderollen i testläget.** När läget är testläge visar skalet en banderoll i samma form som demons
   och kundbesökets (`Banderoll.tsx`): att det är testläge, att inget skickas och inget kopplas, hur många
   körningar som är kvar i dag, och knappen "Starta provperioden". Den skymmer aldrig menyn eller listan
   och går inte att stänga (läget är inte ett besked, det är ett tillstånd).
3. **Den publika demons banderoll** (`/demo`) får två vägar: "Starta provperioden" (huvudvägen) och
   "Skapa testkonto". Båda leder till registreringen med valet förifyllt.
4. **Körningar.** I dialogen som startar en Iris-körning och i den som bygger en lista, som en rad i den
   befintliga dialogen: gränsen per körning (5 leads, 25 rader), körningar kvar i dag, och att utkasten
   skapas men inte skickas. Antalsfältet går inte över gränsen. När taket är nått är knappen avstängd med
   skälet och när taket nollställs, och vägen till provperioden står bredvid. Körningens sida och
   utkastvyn säger att utkasten inte skickas i testläget, där knappen Godkänn annars står.
5. **Låsta ytor.** Inställningarnas Kanaler, Integrationer, Synk och Utvecklare (API-nycklar) visas med
   sitt innehåll i låst form och en mening om varför, plus vägen till provperioden. Exportknappar och
   kopiering (leads, listor, samtal) är avstängda med samma skäl. Använd ett gemensamt mönster för "låst i
   testläget" (en liten komponent i verktygslådan), inte en egen lösning per vy.
6. **Starta provperioden.** En väg från banderollen och från varje låst yta till ett formulär
   (organisationsnummer, faktureringsadress, samma validering och texter som onboardingen) som anropar
   `lib/actions/testlage.ts`. Efteråt: ett kvitto på sidan som säger att provperioden gäller till datumet,
   att allt är kvar, och att utkast från testläget kräver ett nytt godkännande. Bygg den som en sektion
   under inställningarna eller en sida i skalet, inte som en ny ruta på översikten.
7. **Felkoderna** `testlage`, `testlage_dagstak` och `testlage_max` (och övriga i kontraktet) får texter
   på svenska och engelska i `lib/crm/felkoder.ts`, så att ett stoppat anrop alltid förklarar sig även
   där en knapp råkat stå öppen.
8. **Admin › kundens sida.** Läget (testläge, undantagen, provperiod till datum) syns bland kundens
   uppgifter i en befintlig flik, och en plattformsadmin kan undanta kunden och ta tillbaka det. Det
   kräver ingen ny flik.
9. **Förhandsvisningen.** Lägg svar för lägets ändpunkt i `app/forhandsvisning/crm/svar/` och ett läge i
   adressen (`?testlage=1`, och `?testlage=slut` för taket nått), så att varje yta ovan går att se utan
   inloggning. Onboardingen i ny form ska gå att se med båda valen.

## 2. Regler

- Läget läses EN gång i skalet och lämnas vidare (en källa, som notiserna), inte ett anrop per vy.
- Bara backendens besked låser upp: går läget inte att läsa för en testkund visas ytan som låst.
- Varje text är tvåspråkig (`lib/i18n.tsx`). Skriv enkelt: vad som gäller och vad man kan göra, i en
  eller två meningar. Inga spärrade mikroetiketter, inga förklarande bildtexter.
- Inget nytt tal eller kort på översikterna för testläget. Det hör hemma i banderollen.
- Rör inte: `snajp-support/`, `app/demo/**` och `lib/demo/**` (en annan byggare), `lib/crm/navigering.ts`
  (samma byggare), `docs/BESLUT.md`, `docs/crm/STATUS-MIGRERING.md`. Kvitton byggs inte vidare.
- Stämmer inte kontraktet med det du behöver: bygg inte runt det i klienten. Redovisa luckan.

## 3. Rapporten

(1) Varje yta du byggt med fil, och adressen i förhandsvisningen där den syns (bred, telefon, och vilket
läge i adressen), (2) texterna ordagrant på svenska, (3) luckor i kontraktet, (4) vad du körde, (5) vad
du inte kunnat verifiera, (6) osäkerheter.
