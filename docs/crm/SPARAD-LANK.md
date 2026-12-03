# Den spårade länken: demolänken och kundens egen webbplats

Antons beställning 2026-12-03, ordagrant: "Se även till så att mekanismen för demolänken i mailen
fungerar och matchar mottagaren för att pålitligt kunna se vem som besökt sidan, lägg även till
detta som tilläggsfunktion för kunderna att kunna länka sin webbplats på samma sätt och se det
precis som vi."

Byggt 2026-12-03 i grenen `crm-arbete-anton`. Inget av det är i drift: migration 173 är inte körd
någonstans, och tillägget är inte påslaget för någon kund.

## Kedjan, från utkast till visat besök

| Steg | Demolänken (Snajp och kunder med demo) | Kundens webbplats (tillägget `webblank`) |
|---|---|---|
| 1. Raden i utkastet | `app/leads/demolank.py:lagg_till`, anropad vid köningen (`leads_tools`) och vid godkännandet (`scheduler._fot_vid_godkannande`). Koden skriver raden, aldrig modellen, i ett eget stycke före hälsningsfrasen. Aldrig i ett svar till någon som svarat. | Samma funktion och samma plats. Har kunden tillägget och en adress för produkten står webbplatsraden i demoradens ställe: ett mejl bär en länk (`app/leads/webblank.py`). |
| 2. Länken | `{PUBLIK_BAS_URL}/prova/<token>` | `https://kundens-sajt/sida?snajp_besok=<token>`, direkt, ingen omväg. `GET /prova/<token>` leder aldrig en webbplats- eller provtoken vidare |
| 3. Token | En per tråd och slag (`ss_demolankar`, unikt på `(tenant_id, thread_id, slag)`, migration 173). Tråden är en per prospekt, prospektet ett per bolag. | Samma tabell, slag `webbplats`. |
| 4. Klicket | `GET /prova/<token>` → `demolank_klick` loggar och leder till demon med `besok=<token>` (bara till vår egen domän). | Skriptet på kundens sajt (`public/besok.js`) postar `POST /prova/<token>?typ=klick` när sidan öppnats med token. |
| 5. Besöket | `components/demo/DemoBesok.tsx` (monterad i `app/demo/[[...slug]]`) postar `POST /prova/<token>` vid första betrodda klick, tangent, hjul eller touch. | Skriptet postar `?typ=besok` vid samma slags interaktion, efter klicket. |
| 6. Prövningen | `POST` går till `lank_handelse`, som väljer väg efter tokenens slag i databasen. `demolank_besok(token, ua)`: bara demotoken, bara efter ett klick inom 12 h, ett riktigt besök per halvtimme. | `webblank_handelse(token, typ, origin, ua)`: bara webbplats- och provtoken, bara när kundens arbetsyta har tillägget, bara från sidor på tokenens webbplats (origin, utan www, underdomän åt endera hållet; `Origin: null` avvisas), besök bara efter skriptets klick inom 12 h. |
| 7. Var det syns | Admin-översikten: kortet Demolänken och listan "Vilka har besökt demon" (`components/crm/app/admin/Demolank.tsx`, master-vägen `GET /api/admin/tenants/{id}/demolank`). Bara plattformsadmin (SEC-08). | Kundens egen arbetsyta: Leads › Kampanjer › Erbjudanden, avsnittet "Vilka har besökt er webbplats", och leadets historik (händelsen `webbesok`). `GET /api/leads/webblank`, grindad på tillägget. |

Vem: bolag, kontaktperson och mottagarens adress (prospektets `contact_email`, som tråden och
därmed länken gick till). När: första och senaste klick och besök. Hur många gånger: antal klick
och besök. Klick och besök står i egna kolumner och med egna ord: ett klick visas aldrig som ett
besök.

## Del 1: vad som var trasigt och vad som rättades

1. **`scroll` räknades som ett besök.** `DemoBesok` lyssnade på `scroll`, som också avfyras när
   sidan skrollar själv (ett ankare, en återställd position, en vy som rullar fram ett avsnitt).
   En skanner som bara laddar sidan kunde då räknas som en människa. Nu bara `pointerdown`,
   `keydown`, `wheel` och `touchstart`, och bara betrodda händelser (`isTrusted`).
2. **`/duo-demo` tappade token.** Sidan ledde alltid till `/demo` utan `besok`. Nu följer en giltig
   token med.
3. **Ett besök kunde postas utan att länken öppnats.** `demolank_besok` tog emot vilken token som
   helst. Nu krävs ett klick på samma token inom tolv timmar, och bara demotoken.
4. **Ett besök från ett e-postskydd räknades.** Skannerregeln gällde bara klick. Nu märks också
   besök som `skanner` efter user agent (tom user agent är alltid skanner), och de räknas inte
   någonstans. Tvåminutersregeln gäller bara klick: den som öppnar mejlet direkt och klickar på
   sidan är den mest intresserade (granskningen 2026-12-03, fynd 1).
5. **Inget tak per token.** En loop kunde fylla tabellen med klick. Nu högst 50 händelser per
   token och dygn; mottagaren leds alltid vidare.
6. **Mottagarens adress syntes inte.** Adminlistan visade bolag och kontaktnamn. Nu också
   adressen, och antalet besök.
7. **Dagens app bakom nödbromsen anropade en borttagen väg.** `components/leads/IrisErbjudanden.tsx`
   hämtade `GET /leads/demobesok` (404 sedan SEC-08) och visade klick och besök per arm som
   alltid var noll. Listan och de två måtten är borttagna där; datan finns i Admin-översikten.

Det som redan fungerade: raden och dess plats, en token per tråd, idempotensen (en omskriven eller
godkänd text får ingen andra rad), att svar inte får länken, `/prova` med och utan `www`, att
token följer med genom de gamla demoadresserna och produktleden (`medBesok` i
`app/demo/[[...slug]]/page.tsx`), att `/demo/leads` och `/demo/support` (Snajps inställning)
finns i den nya demon, att `DemoBesok` är monterad, skickar en gång och tar bort `besok` ur
adressen, och att `POST` alltid svarar 204 utan innehåll.

## Fall som avgörs, och hur

| Fall | Utfall |
|---|---|
| E-postskyddets förhämtning (Safe Links, Proofpoint) | Klick märkt skanner på user agent eller tid. Inget besök: sidan rörs inte. |
| Sandlåda som kör sidan och skrollar | `scroll` räknas inte, syntetiska händelser räknas inte, och en sandlåda som avslöjar sig i user agent märks skanner. En sandlåda med en vanlig webbläsares user agent som efterliknar ett riktigt musklick räknas: det går inte att skilja. Ett besök märkt skanner spärrar aldrig mottagarens eget besök senare. |
| Länkförhandsvisning i en chattapp | Följer `GET` utan att köra skriptet: ett klick, ofta märkt på user agent. Aldrig ett besök. |
| Botar | Samma som ovan. Tom user agent är alltid skanner. |
| Dubbla flikar, omladdning | Token tas bort ur adressen direkt, så en omladdning skickar inget. Två flikar: ett besök per halvtimme, ett skriptklick per minut. Taket och spärren hålls också vid samtidiga anrop: varje funktion tar ett transaktionslås per token. |
| Vidarebefordrat mejl | Räknas som mottagaren. Går inte att skilja; texten under listan säger det. |
| Uppföljning i samma tråd | Samma token. |
| Kunden byter adress | En befintlig token behåller sitt mål, så länkar i redan skickade mejl räknas som förut. Nya trådar får den nya adressen. |
| Tillägget stängs eller adressen tas bort | Från den stunden sparas inga klick eller besök på kundens webbplatslänkar (`webblank_handelse` prövar tillägget), raden tas bort ur utkast som ännu inte godkänts (`demolank.lagg_till`, vid köningen och vid godkännandet), och demolänken står i dess ställe om kunden har en. Ett mejl som redan skickats kan inte ändras: länken i det står kvar hos mottagaren, men inget registreras. |
| Utkastet skrivs om | Samma token (idempotent per tråd och slag), ingen andra rad. |
| Två mottagare i samma bolag | Ett bolag är ett prospekt (grinden i `create_prospect`), alltså en tråd och en token. |
| Gissad eller uppräknad token | 11 tecken ur `secrets.token_urlsafe(8)`, 64 bitar. En okänd token loggar ingenting och leder till `/demo`; `POST` svarar 204 oavsett token. Inget eget tak mot gissningar per IP: med 64 bitar och 50 händelser per token och dygn bedömdes det onödigt. |
| En annan kunds token | Demolänkar går alla genom snajp.se, så en annan kunds demotoken är bara den kundens länk. En webbplatstoken prövas mot sidans origin: den går inte att använda från en annan sajt. |
| Någon postar ett besök med annans token | Kräver token. Demon: kräver ett klick först (GET, loggat med user agent). Webbplatsen: kräver ett klick först och rätt origin; en webbläsare kan inte sätta en annan origin, ett skript utanför webbläsaren kan. |
| Läsa något ur token utan inloggning | Inget: GET leder vidare, POST svarar 204, SQL-funktionerna är security definer och webbens roll når inte tabellerna. |
| En kund ser en annan kunds besök | Varje läsning är tenant-skopad (RLS, `_scoped`), och `GET /api/leads/webblank` läser bara den inloggade kundens. |

## Del 2: tillägget, valen och skälen

### Länkens form: direkt till kundens sajt

Tre alternativ vägdes:

1. **Omledning genom Snajps domän** (`snajp.se/prova/<token>` → kundens sajt). Ger klick utan
   skript. Men kunden skickar från sin egen domän, och en länk till snajp.se i ett mejl från
   acme.se som leder till acme.se är just mönstret filter och mottagare läser som nätfiske:
   länkens domän är varken avsändarens eller målets. Alla kunders kalla mejl hade dessutom delat
   Snajps domänrykte.
2. **Omledning genom kundens egen domän** (tillägget Egen domän). Rätt domän, men Egen domän
   gäller chatten, finns hos få kunder och kräver DNS och certifikat per kund. Det hade gjort
   tillägget beroende av ett annat.
3. **Direkt länk med token i adressen** (valt). Länken går till avsändarens egen sajt, utan omväg
   och utan främmande domän. Priset: inget klick loggas på servern. Skriptet loggar klicket när
   sidan öppnas och besöket vid första interaktionen. **Utan skriptet ser kunden ingenting, inte ens
   klick**, och inställningen säger just det ("Utan den ser ni inga besök, och inte heller att
   länken öppnats").

Parametern heter `snajp_besok` på kundens sajt: ett namn som bara kan vara Snajps, så att skriptet
och widgeten aldrig rör en parameter kunden själv använder (granskningen, fynd 2). Snajps egen
demo på Snajps domän behåller `besok`. Den syns för mottagaren, med flit: den döljer inget.
Länken byggs genom att `&snajp_besok=<token>` läggs sist i kundens adress, som annars lämnas
tecken för tecken.

### Skriptet

`public/besok.js` (cache fem minuter, `next.config.ts`). En rad: `<script src="https://<vår
domän>/besok.js" async></script>`. Utan `snajp_besok` i adressen gör det ingenting. Med: klipper
ut just den parametern ur frågesträngen (resten, hashen och `history.state` står kvar orörda), postar klicket, väntar på första betrodda interaktion och postar besöket. Inga
kakor, ingen `localStorage`, `sessionStorage` eller IndexedDB, `credentials: "omit"`, och
`referrerPolicy: "strict-origin"`, så att Snajp får sajtens origin men aldrig sidans hela adress.
Ingen `sendBeacon` som reserv: den går inte att ge den inställningen. Har kunden
redan chattwidgeten laddar `public/widget.js` skriptet självt när adressen bär en token: ingen
extra rad.

Kunden måste ha raden på varje sida länken kan leda till, och en sida med en strikt
`Content-Security-Policy` behöver släppa in Snajps domän i `script-src` och `connect-src`. Ett
anrop med `Origin: null` kan inte prövas och tas inte emot. Enligt Fetch-specifikationen blir
Origin `null` för den här sortens anrop när anropets referrer-policy är `no-referrer`, eller
`same-origin` mot en annan sajt. Skriptet sätter `strict-origin` på sitt eget anrop, och det går
före sajtens `Referrer-Policy`, så en sajt med `no-referrer` eller `same-origin` bör ändå ge
besök. Det är inte provat i en riktig webbläsare: blir det `null` ändå, eller tar ett tillägg i
webbläsaren bort Origin, ger sajten inga besök. "Prova raden" säger det när raden inte hörts av
efter ett prov (Snajp kan inte se vilket skäl det var). Ett analysverktyg på kundens sajt som laddas före skriptet kan
hinna se token i adressen.

### Var det bor

Inställningen bor i dialogen bakom knappen i Erbjudandens sidhuvud, där demolänken bor. Med
tillägget heter knappen "Länk i mejlen" och dialogen får avsnittet "Er webbplats" under demons
fält: adressen (en för alla eller en per produkt), raden att kopiera, om raden hörts av, och
"Prova raden" som öppnar kundens sida med en provtoken (slag `prov`, räknas aldrig som en
mottagare). Skälet: det är samma rad i mejlet, och ett mejl bär en länk; två knappar för samma rad
hade varit en funktion ovanpå sidan. Besöken står i samma blad som erbjudandena och strukturen,
under en avsnittsrubrik i samma röst, där demobesöken stod innan de flyttade till
Admin-översikten, och i leadets historik.

### Grinden

`webblank` i `lib/addons.ts` och `workspaces_addons_check` (migration 173). Backenden läser
tillägget ur `workspaces.addons` (`webblank.har_tillagg`, samma väg som CRM-tillägget): utan det
ingen rad i utkasten, `GET /api/leads/webblank` svarar `{ tillagg: false }`, och adressen och
provlänken svarar 403 `addon_missing`. I testläge svarar de 403 `testlage`. Att ta bort en adress
går alltid. Tillägget är `dold: true` i katalogen tills Anton prissatt det och juristfrågorna är
avgjorda (`docs/JURIDIK_ATGARDER.md`, punkt 31); adminen kan slå på det per kund.

En vanlig kund utan tillägget och utan adress får exakt samma utkast som förut.

## Vad kunden gör

1. Får tillägget påslaget av Snajp.
2. Leads › Kampanjer › Erbjudanden › Länk i mejlen: anger adressen till sin sajt och sparar.
3. Kopierar raden och lägger den på sajten före `</body>` (behövs inte med chattwidgeten).
4. Trycker "Prova raden", klickar någonstans på sin sida och kommer tillbaka: läget visar när
   raden senast hördes av.
5. Upplyser om registreringen i sina utskick och på sin sajt (se juridikdokumentet).

## Förhandsvisningen

- `/forhandsvisning/crm/leads/kampanjer?vy=erbjudanden`: tillägget på, raden hörd, två besökare.
  `&webblank=tyst`: raden inte hörd, inga besök. `&webblank=av`: utan tillägget (som förut).
- `/forhandsvisning/crm/leads/alla?lead=00000000-0000-4000-8000-100000000008`, fliken Historik:
  två besök och två klick på webbplatsen.
- Den publika demon (`/demo`) har aldrig tillägget.

Svaren: `app/forhandsvisning/crm/svar/webblank.ts`.

## Migration 173

`db/migrations/20261203150000_173_sparad_webbplatslank.sql`. Additiv och idempotent: tillägget i
check-villkoret, `ss_demolankar.slag` och nullbar `thread_id` (bara för `prov`), nytt unikt index
per tråd och slag (det gamla per tråd tas bort), funktionerna `demolank_klick` (bara demotoken),
`demolank_besok(token, ua)` (den gamla signaturen står kvar och anropar den nya),
`webblank_handelse` (prövar tillägget och origin), `lank_handelse` (väljer väg efter tokenens
slag) och behörigheterna. Taket och dubblettspärrarna tar ett transaktionslås per token
(`pg_advisory_xact_lock`). Under fönstret mellan migrationen och den nya koden kan
den gamla koden inte skapa en demotoken (indexbytet); `lagg_till` fångar felet och köar
utkastet utan rad.

## Inte verifierat

- Migrationen är inte körd mot någon databas. SQL-funktionerna är speglade i `MemoryStorage` och
  testade där, inte i Postgres.
- Ingen riktig mottagare, inget riktigt e-postskydd och ingen riktig kundsajt med skriptet.
  Skriptet är kört i en låtsad webbläsare (`lib/demo/provalank.test.ts`).
- Att Chrome, Safari och Firefox skickar `Origin` på skriptets `no-cors`-POST med
  `referrerPolicy: "strict-origin"`, också från en sajt med `Referrer-Policy: no-referrer` eller
  `same-origin`.
- Transaktionslåset vid samtidiga anrop (bara läst, inte kört mot Postgres).
- Att en omledning `www` ↔ utan `www` hos Railway eller DNS behåller frågesträngen.
- Typkontrollen (`tsc`) och bygget: körs av orkestratören.
