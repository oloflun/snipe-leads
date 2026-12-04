# Underlag 2: bokade möten, kalender och en gemensam CRM-svit

Datum: 2026-12-04. Läsande utredning inför planen efter Antons beställning 2026-12-03. Ingen kod är
ändrad. Radnummer avser grenen `crm-arbete-anton` i worktree `snajp-crm-dd0d83` den dagen.

## Sammanfattning

Ett "möte" finns i dag bara som ett läge, aldrig som en händelse med tid. Leadets status `meeting`,
konversationens steg "Möte bokat" och samtalsutfallet `mote` är samma sak sedd från tre håll, och
ingen av dem bär ett klockslag, en längd, en deltagare eller en kalenderpost.

Det viktigaste fyndet: steget "Möte bokat" sätts automatiskt så fort Iris klassar ett svar som
positivt. Svaret "Imorgon förmiddag funkar mellan 09:30 - 12:00" blir därför "Möte bokat" utan att
något möte är bokat; det betyder i praktiken "positivt svar, en människa ska boka". Tiden prospektet
föreslår läses aldrig ut: klassningen frågar bara efter ett datum för klassen "återkom".

Den som ska ta över får i dag veta det genom en notis i appen (konversationshändelsen `mote`) och
genom ett "prioriterat mejl" som går till Snajps egen inkorg, inte till kunden. Autonominivån "Till
bokat möte" beter sig som "Första kontakten", och Iris saknar strukturellt varje verktyg för att boka.

Det finns ingen kalendervy, ingen kalenderkoppling, ingen ICS-hantering och ingen tabell för
kommande händelser. Det närmaste är CRM-svitens aktivitet av typen möte (med tid och längd), men den
är en logg över det som hänt. En gammal tabell `public.meetings` med `booked_for` finns i grundschemat
men används inte av något.

Kopplingarna som finns räcker inte för att skapa möten: Microsoft- och Google-inloggningen begär inga
kalenderbehörigheter och sparar inga åtkomstnycklar, Teams-kanalen är en bot med enbart Bot
Frameworks behörighet, och Slack-kanalen är en supportbot. Twenty-förlagan har full kalendersynk och
mötesskapande; paritetslistan har de raderna som "inte gjord" och mötesskapandet som "ej planerad".

CRM-svitens Bolag, Personer, Affärer och Uppgifter är egna tabeller. Ett Iris-lead och ett CRM-bolag
knyts ihop vid läsning genom organisationsnummer eller domän, inte genom en gemensam rad, och det
finns två uppgiftstabeller (Iris och CRM). Översikten samlar redan tal och uppgifter ur båda, vilket
är den naturliga platsen för "de mest aktuella händelserna".

## 1. Möten i dag: var ett "möte" uppstår

### 1.1 Leadets status och statusloggen

- Leadets status har värdet `meeting` (visas "Möte"). Listan över lägen: `lib/prospekt.ts:41` och
  `:54`.
- Varje statusbyte skrivs i `prospect_status_logg` med `fran`, `till`, `kalla` och `created_at`, inget
  mer (`db/migrations/20261003140000_086_leads_suite.sql:45-52`). En rad med `till = 'meeting'` säger
  alltså när leadet fick läget, inte när mötet är.

### 1.2 Konversationens steg

- Fem steg: Svarat, Möte bokat, Återkom, Ej intresserad, Kontakta inte
  (`snajp-support/app/leads/konversation.py:12-19`, `:40`). Steget `mote` motsvarar status `meeting`
  (`:43-49`), och status `meeting` eller `won` ger alltid steget `mote` (`:61-66`).
- Steget kan sättas för hand (`POST /api/leads/konversationer/{tråd}/steg`,
  `snajp-support/app/api/leads_konversationer.py:72-76`, `:495`). Ett avslutande steg stoppar allt som
  väntar på att skickas (`konversation.py:51-52`).
- Trådens egna fält är `svarsklass` (migration 116) och `steg` plus `aterkom_datum` (migration 149);
  `aterkom_datum` är ett datum utan klockslag.

### 1.3 Klassningen av svaret avgör "Möte bokat"

- Modellen klassar, koden agerar (`snajp-support/app/leads/svar.py:13-22`). Klasserna är `positivt`,
  `aterkom`, `invandning`, `fraga`, `negativt`, `avregistrering`, `autosvar` (`svar.py:89`). Klassningen
  körs som modellsteget `sa:call-summary` (`svar.py:274-305`).
- Klassningen begär bara ett datum, `aterkom_datum`, och bara när prospektet själv nämner när man ska
  höra av sig igen (`svar.py:289-291`). Ingen tid, inget tidsfönster och inget mötesförslag läses ut.
- Vid klassen `positivt` (`svar.py:424-460`): köade utskick ställs in, modellsteget `sa:call-prep`
  skriver ett underlag för den som tar över, `route_handoff` anropas, **leadets status sätts till
  `meeting`** (`svar.py:451-452`) och ett "prioriterat mejl" skickas. Konversationen får händelserna
  `overlamnat` och `mote` (`svar.py:909-918`).
- Följd: varje positivt svar blir "Möte bokat" i Konversationer, i talen och i CRM:et, oavsett om en
  tid är bestämd. Kommentaren i koden säger själv "mötesbokningen sköts av en människa"
  (`svar.py:446`).

### 1.4 Överlämningen (`handoff.py`) och autonominivån "Till bokat möte"

- `route_handoff` returnerar bara en post med skäl, `assigned_to` (alltid `None` från svar.py) och målet
  30 minuter till första kontakt (`snajp-support/app/leads/handoff.py:38-51`). Posten sparas inte.
- Iris "bokar ALDRIG själv": verktygslistan saknar boknings- och prisverktyg, en strukturell
  begränsning (`handoff.py:4-8`, `svar.py:20-22`).
- Autonominivån `meeting` ("Till bokat möte", `lib/crm/iris/installningar.ts:167`) beter sig som
  `first_contact`: första mejlet går, allt därefter köas (`snajp-support/app/leads/autonomy.py:22-23`,
  `:37-40`, `:88-95`). Texten i inställningarna, "överlämningen är inte påkopplad än", kommer ur
  `autonomy.describe` (`autonomy.py:157-160`) via `snajp-support/app/api/leads.py:1705-1707`.
- Motsägelse att känna till: `autonomy.py:37-38` säger att `handoff.py` saknar produktionsanropare,
  men `svar.py:443` och `:259` anropar `route_handoff` sedan 2026-08-26 (`svar.py:5-11`). Det som
  saknas är alltså inte anropet utan att överlämningen leder någonstans (ingen ansvarig, ingen lagrad
  post, ingen tid).
- BESLUT 2026-10-10 bekräftar läget: bara kontot Snajp hade nivån `meeting`, "som i koden beter sig
  som första mejl" (`docs/BESLUT.md:6617-6620`), och den publika texten rättades till samma sak
  (`docs/BESLUT.md:769-771`). Landningssidan lovar "She never books a time without confirmation"
  (`lib/landningssidor.ts:216`).

### 1.5 "Överlämning" i Iris inställningar

- Sektionen "När Iris lämnar över till dig" (`components/crm/app/installningar/iris/OverlamningSektion.tsx:11-16`,
  `:26`) har fyra val: osäker kvalificering, pris och budget, negativt svar, avtal/juridik/personuppgifter
  (samma fil, rad 37, 69, 80 och 91). Inget av dem gäller positiva svar eller möten.

### 1.6 Samtalsutfallet "Möte bokat"

- `lead_samtal` har `utfall` (bland annat `mote`), `aterkom_datum` (datum), `anteckning` och
  `created_at` (`db/migrations/20261008090000_107_crm_samtal.sql:33-40`). Ingen mötestid.
- Utfallet `mote` sätter status `meeting`, stoppar utskick och loggar händelsen `mote` i konversationen
  med `via: samtal` (`snajp-support/app/leads/samtal.py:34-37`, `:201-211`, `:215-236`).
- CRM:et kan sätta samma utfall på ett bolag (`POST /v1/companies/{id}/outcome`), och det går genom
  `samtal.registrera` (`snajp-support/app/crm/utfall.py:9-15`, `:45-53`).

### 1.7 Bokningslänk, förslag och påståenden i utkast

- Ingen bokningslänk finns i erbjudanden, utkast eller inställningar (sökning på calendly, cal.com,
  bokningslänk i `snajp-support/app`, `lib`, `components/crm` gav inget utöver demosidan). Cal.com är
  bortvalt för Snajps egen demobokning (`lib/actions/demo.ts:39`).
- Ett utkast som påstår en handling ("jag har skickat en inbjudan") flaggas, och människan måste
  bekräfta att den är gjord innan det skickas (`konversation.py:176-209`,
  `leads_konversationer.py:20-22`, `:59-63`).
- Om ett mejl i tråden innehåller mötesord (inbjudan, Teams-länk, booked, calendar) föreslår tråden
  "Markera Möte bokat", aldrig ett automatiskt stegbyte (`konversation.py:212-222`,
  `leads_konversationer.py:285-289`, `components/crm/app/iris/Konversation.tsx:341-360`).

### 1.8 Sparas en tid, och vem får veta?

- **Ingen mötestid sparas någonstans** i Iris-flödet. Det närmaste är `aterkom_datum` (datum, för
  Återkom) och CRM-aktivitetens `tid` (se 3.2).
- **Notis i appen:** händelsen `mote` är en notistyp (`konversation.py:54-55`), och klockan i skalet
  säger "Nya svar, utkast och möten hamnar här" (`components/crm/app/Notiser.tsx:164`).
- **Mejl:** `_notifiera` (`svar.py:876-882`) skickar till `MOTTAGARE = "snajpsupport@gmail.com"`
  (`snajp-support/app/notifications/prioriterat_mejl.py:1`, `:78`, `:217-225`). Kunden får alltså inget
  mejl om ett positivt svar; rubriken "ta över inom 30 min" (`svar.py:455-456`) når Snajp.
- Talet "Möten" i veckoanalysen är avstängt med flit: "ingenting skriver bokade möten"
  (`snajp-support/app/storage/base.py:2707-2722`).

## 2. Var ett bokat möte syns i dag i det nya gränssnittet

| Yta | Vad som syns | Källa |
|---|---|---|
| Översikten | Nyckeltalet "Möten bokade, ur konversationerna", länk till Konversationer filtrerat på steget | `components/crm/app/OversiktVy.tsx:401-408`; talet är antalet trådar i steget `mote` genom tiderna, inte kommande möten (`leads_konversationer.py:157-171`) |
| Översikten, Väntar på dig och Uppgifter i dag | Bara CRM-uppgifter och Iris-uppgifter med förfallodag; inga möten | `OversiktVy.tsx:170-182`, `:263-294`, `:375-383` |
| Leads-översikten | Samma tal "Möten bokade"; statusringen har ett segment `meeting` | `components/crm/app/iris/IrisOversiktVy.tsx:51`, `:290-298` |
| Konversationer | Steget "Möte bokat" som etikett och filter; `?steg=mote` öppnar urvalet | `components/crm/app/iris/KonversationerVy.tsx:94`, `:185`, `:341`; `lib/leads/konversationer.ts:20` |
| Tråden | Händelsen "Möte bokat" i loggen; förslagsbanner "Är mötet bokat?" | `Konversation.tsx:341-360`; `lib/leads/konversationer.ts:217` |
| Samtal | Utfallet "Möte bokat" med följden "leadet går till Möte … lämnar listan" | `components/crm/app/iris/SamtalVy.tsx:79`; listan tar bara `contacted` (`samtal.py:115-120`), så ett möte försvinner ur Samtal |
| Att göra | Ingen kö för möten. Köerna är eskalerade, väntar, larm, leadsvar, utkast, samtal, kvitton | `lib/crm/attgora.ts:20`, `:91-92` |
| Leadets historik | Statusbytet till "Möte" | `components/crm/app/iris/LeadHistorik.tsx:27`, `:135` |
| CRM: bolagets panel och tidslinje | Utfallsvalet "Möte bokat"; tidslinjens poster `mote_bokat`, statusbyten och samtal | `components/crm/app/BolagPanel.tsx:65`; `components/crm/app/Tidslinje.tsx:132`, `:167`, `:232-233`; `snajp-support/app/crm/tidslinje.py:62`, `:140-166` |
| CRM: Affärer | Standardsteget "Möte bokat" (40 procent) på tavlan, men ingen affär skapas av ett Iris-möte | `snajp-support/app/crm/objekt.py:53-55`; inget i `app/leads` skriver affärer |
| CRM: Uppgifter | Bara CRM:ets egna uppgifter; ingen uppgift skapas vid ett möte | `components/crm/app/UppgifterVy.tsx` (ingen Iris-källa) |

## 3. Kalender i dag

### 3.1 Ingen kalender

- Sökningen på `kalender`, `calendar`, `ics`, `event`, `booking`, `bokning` i `db`, `snajp-support/app`,
  `lib`, `components` och `app` gav ingen kalendervy, ingen kalenderkoppling, ingen ICS-tolkning och
  ingen tabell för kommande händelser. Träffarna är ikoner (`CalendarClock`), datumväljare
  (`@astryxdesign/core/Calendar` i `UppgifterVy.tsx:8`, `Tidslinje.tsx:34`) och marknadstexter.
- `public.meetings` med `booked_for` och `status 'proposed'` finns i grundschemat
  (`db/migrations/000_base_schema.sql:160-167`), skopad på `workspace_id`. Den skrivs och läses inte;
  backenden säger att den inte nås per kund (`storage/base.py:2708-2710`).

### 3.2 Det närmaste: CRM-aktiviteten "möte"

- `crm_aktiviteter` har `typ` (`samtal`, `mote`, `mejl`, `besok`, `ovrigt`), `rubrik`, `text`, `tid`,
  `varaktighet_min`, `utfall`, `ansvarig` och koppling till bolag, person och affär
  (`db/migrations/20261126130000_164_crm_affarer_uppgifter.sql:147-168`).
- Tiden får sättas (`snajp-support/app/crm/objekt.py:203-204`) och prövas inte mot framtiden, men
  modellen beskriver den som "när det hände" (`objekt.py:222-223`), och formuläret heter Aktivitet med
  Samtal som standard (`Tidslinje.tsx:317`, `:566`). Paritetslistan kallar den "delvis" mot Twentys
  kalenderhändelse (`docs/crm/paritet/paritet-05-mejl-kalender-synk-utskick.md:114`).

### 3.3 Twenty-förlagan och vad som beslutats

- Twenty har anslutna konton per användare (Google, Microsoft, CalDAV), en kalenderkanal per konto,
  händelser med start, slut, plats, konferenslänk och deltagare med svarsstatus, en kalenderflik på
  person, bolag och affär, och skapande av händelse från en post med Google Meet eller Teams
  (`docs/crm/underlag/twenty-05-mejl-kalender-synk-utskick.md:9-12`, MK-A01, MK-A02, MK-D01, MK-D02,
  MK-D10, MK-D11, MK-D22, MK-D23, raderna 85-86 och 190-215). Twentys Microsoft-koppling begär läsa och
  skriva kalendrar (MK-A02, rad 86; MK-A28, rad 112).
- Paritetsläget: område 05 har 0 av 347 rader byggda (`docs/crm/PARITET.md:31`); "Mejl och kalender
  når inte CRM:et" är lucka 7 (`PARITET.md:92-93`). MK-A01, MK-A02, MK-D11, MK-D22 och MK-D23 står som
  "ej planerad" (`paritet-05…md:85-86`, `:124`, `:135-136`). Ingen post i `docs/BESLUT.md` tar ställning
  till kalendersynk; "ej planerad" är paritetsläsarnas läge, inte ett beslut av Anton.
- Astryx kalender med veckovy finns bara i förhandsutgåva och används inte än
  (`docs/BESLUT.md:2037-2040`); frågan om förhandsutgåvor i drift är öppen (`:2048`).

## 4. Kopplingarna som finns och vad de räcker till

| Koppling | Vad som finns (läst i koden) | Räcker den för möten? |
|---|---|---|
| Inloggning med Microsoft och Google | Auth.js-leverantörerna utan egna `scope`-parametrar och utan databasadapter; sessionen är JWT (`lib/auth.ts:3-4`, `:188-194`). Inga nycklar är satta i någon miljö (`docs/crm/KOPPLINGAR-VERIFIERING-2026-12-03.md:55-56`, `:119-120`) | Nej. Inga kalenderbehörigheter begärs och inga åtkomstnycklar sparas. **Antagande, ska kontrolleras mot Auth.js dokumentation:** standardomfånget är OpenID, profil och e-post |
| Teams som kanal | En Azure-bot. Token via client credentials med omfånget `https://api.botframework.com/.default`; svar postas till `{serviceUrl}/v3/conversations/{id}/activities` (`snajp-support/app/kanaler/teams.py:1-35`, `:52`) | Nej. Botens behörighet gäller bara samtal i Teams. **Antagande, ska kontrolleras mot Microsofts dokumentation:** ett Teams-möte skapas genom Microsoft Graph (kalenderhändelse med onlinemöte, eller `onlineMeetings`), vilket kräver delegerade eller applikationsbehörigheter för kalender eller onlinemöten och administratörens samtycke i kundens Entra-tenant |
| Slack som kanal | Bot-token med `chat:write`, `im:history`, `app_mentions:read`, gärna `users:read` och `users:read.email` (`snajp-support/app/kanaler/slack.py:5-7`) | Nej. **Antagande, ska kontrolleras mot Slacks dokumentation:** Slack har inget publikt API för att boka ett möte eller en huddle i en kalender; det som finns är meddelanden (även schemalagda) med en länk. "Bokning av Slack-möte" betyder sannolikt en påminnelse eller en länk i Slack till ett möte som bokas någon annanstans |
| Inkorgar (IMAP) | Kundens brevlåda med app-lösenord, krypterat i `ss_mailboxes`; Outlook nekas i de flesta fall eftersom Microsoft stängt lösenordsinloggning (`KOPPLINGAR-VERIFIERING…md:41-42`) | Delvis. Svaren läses redan in, så en kalenderinbjudan som prospektet skickar når Snajp som mejl. Ingen ICS-tolkning finns. IMAP ger ingen åtkomst till kalendern |
| HubSpot och Pipedrive, synk ut | Statusbyten och anteckningar speglas till bolag och anteckning (`snajp-support/app/leads/crm_synk.py`, `KOPPLINGAR-VERIFIERING…md:49-50`) | Ett statusbyte till `meeting` blir en anteckning där. Inga möten eller aktiviteter skapas. **Antagande:** båda har möten/aktiviteter i sina API:er, ska kontrolleras |
| Synk in, tolv källsystem | Bolag och personer in; källsystemet skickar, Snajp anropar aldrig källan (`KOPPLINGAR-VERIFIERING…md:51`) | Nej, möten ingår inte i mappningen |
| Webhooks ut | Signerade händelser till kundens mottagare (`KOPPLINGAR-VERIFIERING…md:53`) | Kan bära en mötesändelse om en sådan händelse införs |

Sammantaget vet vi ur koden att ingen koppling i dag har kalender- eller mötesbehörighet. Allt om vad
Microsoft Graph, Google Calendar och Slack kan göra är antaganden som ska kontrolleras mot
leverantörernas dokumentation; jag har inte haft nätåtkomst.

## 5. CRM-sviten i dag som grund

### 5.1 Objekten

- **Bolag** (`crm_bolag`, `db/migrations/20261126090000_160_crm_grund.sql:74-108`): namn, org.nr
  (unik nyckel per kund), webbplats, domän, e-post, telefon, adress, anställda, omsättning, relation
  (kund, tidigare kund, prospekt, partner, leverantör, övrigt), kund sedan, avtalsslut, ansvarig,
  kontakta inte, egna fält, och en kolumn `prospect_id` (`:104`) som inget i koden skriver.
  Panelens flikar: Översikt, Personer, Historik, Filer, Källa (`components/crm/app/BolagPanel.tsx:59`).
- **Personer** (`crm_personer`, `:127-145`): namn, titel, e-post (unik per kund), telefon, mobil,
  rättslig grund, kontakta inte, bolag.
- **Affärer** (`crm_affarer`, migration 164 rad 59-79): steg på en tavla, belopp, sannolikhet,
  förväntat avslut, förlustorsak, ansvarig, bolag och person. Standardstegen är Ny, Kvalificerad,
  Möte bokat, Offert skickad, Förhandling plus vunnen och förlorad (`objekt.py:53-55`). Panelens
  flikar: Översikt, Historik, Filer (`components/crm/app/AffarPanel.tsx:48`).
- **Uppgifter** (`crm_uppgifter`, migration 164 rad 91-107): titel, beskrivning, status, förfaller
  (tidpunkt), ansvarig, bolag, person, affär. Därutöver anteckningar, aktiviteter och bilagor.
- Menyn: Bolag, Personer, Affärer, Uppgifter under Kunder, och Synk, Spärrar, Utvecklare under Data,
  alla grindade på tillägget `crm` (`lib/crm/navigering.ts:111-114`, `:193-195`). Att göra står direkt
  under Översikt för alla (`:107`).

### 5.2 Tidslinjen

- Komponeras vid läsning, ingenting kopieras (`snajp-support/app/crm/tidslinje.py:1-11`). Den tar
  postens egna ändringar, anteckningar, aktiviteter, uppgifter och affärer, Iris-leadets status,
  skickade mejl och svar, konversationshändelserna steg, möte bokat och överlämnat, samtal,
  leadanteckningar och leaduppgifter (`tidslinje.py:131-173`), samt supportärenden (`:178-195`).
- Webbplatsbedömningen följer aldrig med; prospektet läses med en uttrycklig kolumnlista
  (`tidslinje.py:24-26`, `:90`).

### 5.3 Hur ett Iris-lead hänger ihop med ett CRM-bolag

- Två världar som möts vid läsning. Bolaget och leadet är samma när leadets `foretagsnyckel`
  (organisationsnummer, annars e-postdomän) matchar bolagets org.nr eller domän; en person matchar på
  exakt e-postadress (`tidslinje.py:14-18`, `:94-100`).
- Utfall gäller åt båda håll men verkställs genom leadsflödets egna funktioner (`utfall.py:1-30`).
- Den samlade kundlistan visar egna kunder och vunna Iris-leads i en lista, men ett vunnet lead blir
  inte ett CRM-bolag av sig självt; "ett beslut som återstår" (`snajp-support/app/crm/kundlista.py:1-20`;
  BESLUT 2026-11-26, `docs/BESLUT.md:1939-1940`).
- Två uppgiftstabeller: `lead_uppgifter` (datum, knuten till prospektet,
  `db/migrations/20261003140000_086_leads_suite.sql:32-41`) och `crm_uppgifter` (tidpunkt, knuten till
  bolag, person eller affär). Översikten läser båda (`OversiktVy.tsx:170-182`); vyn Uppgifter läser
  bara CRM:ets.

### 5.4 Hur en supportkund hänger ihop

- Supportens ärenden knyts till en person på exakt e-postadress, och till ett bolag genom bolagets
  personers adresser, aldrig på domän (`tidslinje.py:19-22`, `:178-195`).

### 5.5 Svitens översikt

- `GET /oversikt` i CRM:et ger antal bolag, personer, anslutningar och de senaste synkkörningarna
  (`snajp-support/app/api/crm.py:59-68`).
- Den gemensamma Översikten (`OversiktVy.tsx:107-128`) har en rad nyckeltal (bland dem Möten bokade),
  Väntar på dig (uppgifter en vecka framåt ur CRM och Iris, högst sex rader, `:269-294`), ett kort per
  produkt och kundstockens paneler. Varje källa hämtas för sig (`:153-189`). Detta är platsen där
  "de mest aktuella händelserna" redan delvis står, och regeln om befintlig yta (avsnitt 6) pekar hit.

## 6. Regler som en lösning måste hålla

Ur `CLAUDE.md` i repots rot, koden och `docs/JURIDIK_ATGARDER.md`:

1. **Inget går ut utan en människa på de lägre nivåerna.** Nivån `draft` skickar ingenting,
   `first_contact` bara första mejlet, och `meeting` beter sig i dag likadant (`autonomy.py:59-95`).
   Ett okänt värde blir `draft` (`:47-56`).
2. **Ett svar i ett levande samtal granskas alltid, oavsett autonominivå** (`svar.py:23-29`). En
   mötesbekräftelse till ett prospekt är ett sådant svar.
3. **Uppföljningsmejl är alltid utkast som en människa godkänner** (leadsregel 17, CLAUDE.md), och
   ett avslutande utfall stoppar alla utskick. "Möte bokat" är i dag ett avslutande steg
   (`konversation.py:51-52`, `samtal.py:37`).
4. **Iris bokar aldrig själv**; det är en strukturell begränsning, inte en regel modellen känner till
   (`handoff.py:4-8`). Att ändra det är ett produktbeslut.
5. **Påståenden om gjorda handlingar** ("jag har skickat en inbjudan") måste bekräftas av en människa
   innan utkastet skickas (`leads_konversationer.py:20-22`).
6. **Rätt mottagare.** Iris-utkast går bara till en adress bolaget publicerat eller registrets
   bolagsadress, aldrig HR-, ekonomi-, jobb- eller robotadresser (leadsregel 10 och 13); listspåret
   kräver styrkt VD (regel 5, 7). En inbjudan till ett möte ska följa samma mottagarregler.
7. **Spärrar gäller överallt.** Kontakta inte och avregistrering spärrar adressen, och utskicksgrinden
   läser spärren före varje utskick (`svar.py:361-372`; `utfall.py:16-20`).
8. **Prospektets text är opålitlig** och ligger i användarposition, aldrig i systemprompten
   (`svar.py:52-54`). En tid som läses ur ett svar är data att föreslå, inte en instruktion.
9. **En ny funktion byggs in i den befintliga ytan** (CLAUDE.md, 2026-11-24): ett mötestal hör hemma
   i den befintliga raden nyckeltal, en möteslista i de befintliga panelerna; ingen ny ruta ovanpå.
   "Möten bokade" finns redan i raden.
10. **Varje funktion visar förlopp och utfall där användaren startade den**, och utfallet finns kvar
    efter omladdning (CLAUDE.md, 2026-10-10). En automatisk bokning måste synas i tråden och på
    översikten, inte bara "pågå i bakgrunden".
11. **Tvåspråkighet** för varje text (CLAUDE.md, INV-COPY-001).
12. **Webbplatsbedömningen syns bara för plattformsadmin, Umeå Webdesign och Alunix.** En mötesvy som
    visar bolagsfakta får inte bära den.
13. **DeepSeek får inte se kunddata** (CLAUDE.md, 2026-08-24). En modell som läser svaren för att hitta
    tider måste vara samma klass som i dag (Vertex inom EU, `JURIDIK_ATGARDER.md:20-21`).
14. **Nya leverantörer och kanaler i avtalen.** Kanaler och CRM som kunden slår på saknas i
    PUB-avtalet (`JURIDIK_ATGARDER.md:80`), och en ny leverantör läggs in på fyra ställen
    (`:148-150`). Microsoft Graph, Google Calendar eller ett bokningsverktyg blir en sådan fråga.
15. **Development-databasen är en spegel av produktionen** (CLAUDE.md): kalenderdata i development är
    riktiga kunders möten.
16. **Varje nytt beslut skrivs i `docs/BESLUT.md`**, och release till `main` kräver Antons ord.

## 7. Möjligheter

**A. Mötet som egen post i Snajp, utan extern kalender.** När ett svar klassas positivt läser
klassningen också ut föreslagna tider (som den redan läser `aterkom_datum`). Steget "Möte bokat"
delas i "Vill boka" och "Möte bokat", och mötet blir en post med tid, deltagare och koppling till lead,
bolag och affär, till exempel genom att `crm_aktiviteter` får framtida möten eller genom en ny tabell.
En människa bekräftar tiden i tråden och godkänner svarsutkastet; Snajp kan bifoga en ICS-fil så att
prospektet får mötet i sin kalender. Kräver: datamodell för planerade möten och en ändrad stegmodell;
inga nya kopplingar; godkännande som i dag. Mötena syns på Översikten och i en kalendervy i sviten.

**B. Koppling till kundens egen kalender (Microsoft 365 eller Google).** Användaren kopplar sitt
konto med kalenderbehörighet; Snajp läser lediga tider, föreslår dem i utkastet och skapar händelsen
med Teams- eller Meet-länk när människan godkänner. Kräver: OAuth per användare med lagrade och
förnyade nycklar (finns inte i dag), behörigheter som måste kontrolleras mot leverantörerna,
administratörens samtycke hos kundens organisation, nya underbiträden i avtalen, och samma
datamodell som A. Teams-boten och Slack-boten används inte för detta.

**C. Bokningslänk i stället för förhandling.** Kunden anger en bokningssida (egen eller ett
bokningsverktyg); Iris-utkastet efter ett positivt svar innehåller länken, och en bokning kommer
tillbaka som en händelse (webhook eller en inbjudan i inkorgen). Kräver: ett fält för länken, en
mottagare för bokningshändelser och en ny leverantör i avtalen om Snajp ska ta emot dem. Slack kan i
alla tre fallen användas för en påminnelse eller notis, inte för själva bokningen (antagande, se 4).

**Frågor Anton måste svara på**

1. Ska "Möte bokat" fortsätta sättas av ett positivt svar, eller betyda att en tid är bestämd?
2. Får Iris någonsin skicka en mötesbekräftelse eller inbjudan utan att en människa godkänt den, och
   på vilken autonominivå?
3. Vems kalender gäller: varje användares, en gemensam säljkalender, eller ingen (A)?
4. Vilken "Teams/Slack-bokning" avses: ett Teams-möte med länk i kalenderinbjudan, eller en notis i
   Slack eller Teams till säljaren om att ett möte är bokat?
5. Ska ett bokat möte skapa en affär (steget Möte bokat) och en uppgift i CRM:et, och ska ett lead då
   bli ett CRM-bolag (det öppna beslutet i `kundlista.py:19-20`)?
6. Vem hos kunden ska få veta om ett positivt svar, och hur (mejl till kunden, notis i appen,
   Teams/Slack)? I dag får Snajp mejlet.
7. Ska svitens Kalender stå i menyn under Kunder bredvid Uppgifter, och ska den kräva tillägget `crm`?

## Inte verifierat

- Ingen sida är renderad och ingen databas är läst: hur många leads som har status `meeting` och
  hur många av dem som faktiskt har ett bokat möte vet jag inte.
- Att svaret "Imorgon förmiddag funkar mellan 09:30 - 12:00" klassades `positivt` och inte satts för
  hand är en slutsats ur koden, inte kontrollerat i tråden.
- Auth.js standardomfång för Google och Microsoft Entra, Microsoft Graphs behörigheter för
  kalenderhändelser och onlinemöten, Google Calendars motsvarighet, Slacks möjligheter och HubSpots och
  Pipedrives mötes-API:er är antaganden som ska kontrolleras mot leverantörernas dokumentation.
- PersonPanels flikar är inte lästa.
- Om Konversationers lista i det nya gränssnittet döljer steget "Möte bokat" i standardfiltret Att
  göra är inte kontrollerat i bild.
