# Statusrapport: det nya gränssnittet till main som /dashboard och /admin

**Mål:** allt klart för merge till `main`, med det nya gränssnittet på `/dashboard` och `/admin`.
**Uppdateras löpande** av agenten som driver arbetet. Senast uppdaterad: 2026-12-03, kväll.
**Gren:** `crm-arbete` (PR 131 mot `main`). Besluten med Antons ord: `docs/BESLUT.md`, posten 2026-12-03 överst.

## Läget i en mening

Allt Anton beställt är byggt, granskat och pushat. Det som återstår är att köra det inloggat mot en riktig
backend i `development`, rätta det den genomgången hittar, och Antons merge.

## Kontroller, senast körda

| Kontroll | Utfall | När |
|---|---|---|
| Hela typkontrollen | 0 fel | 2026-12-03, på slutläget |
| Nodtester (`npm test`) | 1 082 av 1 082 | samma |
| Tester i roten | 1 579 gröna, 122 överhoppade | samma |
| Backendens hela svit | 5 709 gröna, 112 överhoppade | samma |
| Verify på GitHub | Grön på senaste pushen (sammanslagningen med development) | 2026-12-03 |
| Migrationerna 172 och 173 mot Postgres | Körda i `development` av jobbet `migrera`, gröna | 2026-12-03 |
| `development` kör grenen | Ja, webben och api är ute. Adresserna prövade utan inloggning: gamla adresser leder vidare, `/gamla/...` nås inte | 2026-12-03 |
| Kört inloggat mot riktig backend | **Ingenting än**: kräver en inloggning i `development` | |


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

## Det som återstår före merge, i ordning

1. Grenen ligger på `development` sedan 2026-12-03 (gamla toppen: taggen `backup/development-fore-steg7-2026-12-03`).
   Allt gås igenom inloggat som testkund: konto med Testa först, en körning, ett utkast som stoppas,
   testchatten till gränsen, Hämta testmail, låsta inställningar, start av provperioden, adminens undantag,
   och gamla länkar.
2. Det genomgången hittar rättas.
3. Anton mergar PR 131.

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
| Merge av PR 131 | Antons handgrepp, när punkt 6 och 7 ovan är gjorda |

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

## Inte verifierat, sagt rakt

- Inget av det nya är kört inloggat. Grindar, serveråtgärder och omdirigeringar är lästa och testade, inte körda.
- Migrationerna 172 och 173 är körda i `development`, men funktionerna i dem och den nya SQL:en i lagringslagret är inte anropade där än.
- Nödbromsen är inte prövad i en webbläsare.
- Inloggning med Google och Microsoft genom det nya flödet är inte prövad.
- Kopplingarna är inte prövade mot de riktiga tjänsterna (se E1).
