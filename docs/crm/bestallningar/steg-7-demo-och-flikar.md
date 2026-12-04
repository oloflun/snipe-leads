# Steg 7 D: demon, Att göra i menyn, och jämförelsen flik för flik

**Beställare:** Anton, 2026-12-03 (`docs/BESLUT.md`, posten "Det nya gränssnittet tar över /dashboard och
/admin, och testkunden får ett eget läge"). Hans ord om demon: "Gällande: /demo/bara-leads,
/demo/bara-support , detta ska skötas automatiskt utan sådant prefix synligt för kund, den öppna /demo med
exempeldata ska dock vara öppen med båda agenterna, de separerade vyerna ska endast vara för
kunder/testkunder med VALD produkt." Och om flikarna: "med ALLA flikar från den befintliga appen,
inklusive Admin-översikt".

**Du är byggaren.** Du delegerar inte till egna agenter. Inga git-skrivningar. Ingen server, ingen `tsc`,
ingen `next build`. Enskilda nodtester får köras.

Läs först: `docs/crm/bestallningar/ui-gemensamt.md`, `docs/crm/bestallningar/steg-7-adresser.md` (adresserna
som gäller nu, och att dagens app ligger i `app/gamla/`), `lib/crm/navigering.ts`, `lib/demo/produkt.ts`,
`app/demo/[[...slug]]/page.tsx`, `docs/crm/MIGRERING-FUNKTIONSLISTA.md` och `docs/crm/STATUS-MIGRERING.md`.

## 1. Demon

1. `/demo` är öppen med båda agenterna och exempeldata, alltid. Leden `bara-leads` och `bara-support` och
   parametern `?produkt=` tas bort (`lib/demo/produkt.ts`, sidan, testerna, länkar på marknadssidorna).
   En gammal länk dit leder till `/demo` (samma vy om den finns).
2. Rör inte demons banderoll (`components/crm/app/Banderoll.tsx`): en annan byggare lägger knapparna där.
3. Demon visar en körning som pågår (beslutet 2026-12-03 om rutan för det som pågår). Den står kvar.

## 2. En produkt för den inloggade

Menyn grindar redan på arbetsytans produkter (`narbar` i `navigering.ts`). Belägg med tester, och rätta
där det inte håller, att en kund med bara Leads:

- inte ser Support i menyn, i kommandopaletten, på översikten (kort, tal, genvägar) eller i notiserna,
- inte når en supportvy med adressen (och tvärtom för en kund med bara Support),
- inte får inställningssektioner som bara gäller den andra produkten.

Samma sak gäller en testkund. Redovisa varje ställe du prövat, med fil och rad, och varje ställe du rättat.

## 3. Att göra i menyn

Posten `att-gora` läggs i menyn, direkt under Översikt, UTAN räknare (ta bort `raknare` på posten tills
backenden har en lätt räkneväg: kommentaren i registret säger varför). Uppdatera kommentaren. Vyn själv
och översiktens kort Väntar på dig rörs inte.

## 4. Jämförelsen flik för flik

Skriv `docs/crm/FLIKJAMFORELSE-2026-12-03.md`: en tabell över VARJE flik, underflik, sektion och sida i
dagens app (`app/gamla/dashboard`, `app/gamla/admin`, `app/gamla/settings`, `lib/routes.ts`: `appRoutes`
och `settingsGroups`, och komponenterna de visar) med kolumnerna: dagens adress, vad den gör i en mening,
var det finns i det nya (adress och fil), och läge (finns, finns delvis med vad som saknas, saknas, utgår
med skäl). Läs koden: gissa inte ur filnamn och lita inte på statusfilen utan att öppna vyn.

Kända, så att du inte behöver leta: `/dashboard/assistant` och `/dashboard/analytics` utgår (Antons
godkända förslag). Kvitton byggs inte vidare: lista vad som saknas där, bygg inget. Ta reda på vad
"kundportalen support-webb" är och var den ligger, och om den berörs av att dagens app flyttas.

**Bygg inget av det som saknas utan att det är litet** (en saknad länk, en saknad rad i en meny, en saknad
omdirigering). Allt större redovisas i tabellen och i rapporten, i storleksordning, så att orkestratören
kan beställa det.

## 5. Rör inte

`snajp-support/`, `components/crm/app/Banderoll.tsx`, `components/crm/app/konto/**`, `lib/crm/onboarding.ts`,
`components/crm/app/iris/KorIris.tsx`, `lib/crm/felkoder.ts`, inställningssektionerna för Kanaler,
Integrationer, Synk och Utvecklare (en annan byggare arbetar där samtidigt), `docs/BESLUT.md`,
`docs/crm/STATUS-MIGRERING.md`. Varje text en användare ser är tvåspråkig.

## 6. Rapporten

(1) Vad som togs bort ur demon och vart gamla länkar leder, (2) produktgrinden: prövade och rättade
ställen, (3) jämförelsens sammanfattning: antal flikar, antal som finns, delvis, saknas, utgår, och listan
över det som saknas i storleksordning, (4) vad du körde, (5) vad du inte kunnat verifiera, (6) osäkerheter.
