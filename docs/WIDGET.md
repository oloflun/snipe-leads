# Chattwidgeten — inbäddad support på kundens egen sajt

Byggd för Livrustning-piloten (2026-09-19) som en generell per-tenant-widget,
inte en engångslösning. Kundens besökare chattar med supportagenten direkt på
kundens webbplats, i en panel som bär kundens logotyp, färger och typsnitt.
Omgjord 2026-11-30 (Shadow DOM, lat laddning, kundens formspråk, se
`docs/BESLUT.md`). Läget inför skarp drift, med testresultat och GO/NO-GO:
[`docs/widget-2026-12/SLUTRAPPORT.md`](widget-2026-12/SLUTRAPPORT.md).

## Vad kunden lägger in

```html
<script src="https://www.snajp.se/widget.js"
        data-nyckel="pk_<kund>_…" async></script>
```

En rad, före `</body>` eller i sajtens gemensamma layout, så finns knappen på
varje sida. Livrustnings nyckel står i `lib/tenants/livrustning.ts`
(`publicKey`). Nyckeln är publik: den pekar ut vilken chatt som visas och ger
ingen åtkomst.

Valfria attribut på script-taggen:

| Attribut | Vad det gör |
|---|---|
| `data-farg`, `data-textfarg` | Knappens färg från första stund, innan inställningarna hämtats. Annars visas knappen när de kommit, eller efter 1,5 s i neutral färg. |
| `data-epost`, `data-telefon`, `data-kontaktsida` | Kundens egna kontaktvägar. Reservläget visar dem även när ingenting hos oss går att nå. |

I en Next-sajt: `next/script` med `strategy="lazyOnload"` i rotlayouten
(Livrustnings `src/components/Chattwidget.tsx` i Umeå Webbdesigns repo är
mönstret, med nyckel och adress i miljövariabler).

Sidan kan öppna chatten själv, till exempel från en länk:
`window.SnajpWidget.oppna()` och `window.SnajpWidget.stang()`.

## Arkitekturen

1. **`public/widget.js`** ritar knappen och panelen i en **Shadow DOM** på
   kundens sida: sajtens CSS når inte in och vår når inte ut. Det enda som
   ärvs med flit är typsnittet. Ren DOM, inga beroenden, allt i en IIFE som
   aldrig kan fälla kundens sida.
2. **`GET /api/widget/<nyckel>`** ger knappen dess inställningar: kundens
   färger, namn, inbjudan och kontaktvägar (`lib/tenants/widget.ts`,
   `widgetKonfig`). Ren kod ur registret, ingen databas och ingen backend.
   CORS släpper bara igenom kundens egna domäner.
3. **Chatten laddas lat.** Iframen mot `/embed/<nyckel>` skapas först när
   besökaren pekar på, tabbar till eller trycker på knappen, eller hade
   chatten öppen på förra sidan. En sidvisning hos kunden kostar alltså ett
   litet skript och ett cachat JSON-svar, inte en hel chatt.
4. **`app/embed/[nyckel]/page.tsx`** löser nyckeln mot registret, sätter
   kundens palett och typsnitt och renderar `SupportChat` i fyll-layout —
   samma chatt och samma anonyma API som `/chat/<slug>`.
5. **`proxy.ts`** sätter `Content-Security-Policy: frame-ancestors` per nyckel
   ur tenantens `embedOrigins` — webbläsaren vägrar rendera iframen på en
   domän som inte står i listan.
6. Chatten går same-origin inuti iframen till `/api/snajp-support/chat` —
   **ingen CORS behövs där**, och ingen hemlig nyckel finns i klientkod.

Meddelanden mellan sidan och iframen (postMessage, bara mot vår origin):
`snajp:redo` och `snajp:stang` från iframen, `snajp:oppnad` till den.

## Beteendet

| | |
|---|---|
| Plats | Fast nere till höger, 24 px från kanterna (16 px under 640 px bredd), plus telefonens säkerhetsmarginaler. Knappen är 58 px (56 px på mobil). |
| Hovring | Knappen växer 10 % på 180 ms. Sker bara under en riktig muspekare. |
| Öppna | Dator: panel 380 × 600 px ovanför knappen. Under 480 px bredd eller 520 px höjd: hela skärmen, knappen viker undan och chatten har ett eget kryss. |
| Stänga | Knappen, krysset i chatten, eller Esc (också när fokus står inne i chatten). |
| Fokus | Öppnas panelen ställs markören i skrivfältet (på telefon bara i panelen, så att tangentbordet inte fälls upp). Stängs den går fokus tillbaka till knappen, med synlig ring när det skedde från tangentbordet. |
| Sidbyten | Öppet eller stängt läge följer med mellan sidor i samma flik (`sessionStorage` på kundens origin). Ett återställt läge tar aldrig fokus. |
| Samtalet | Följer med mellan sidor, omladdningar och flikar: identiteten ligger i iframens `localStorage` (vår origin, uppdelad per kundsajt av webbläsaren) och historiken hämtas från backenden. Efter ett dygn utan besök börjar besökaren om (`lib/sessionslagring.ts`). |
| Etikett | `widgetEtikett` (högst 40 tecken, till exempel "Behöver du hjälp?") står som en liten rad ovanför knappen så länge chatten är stängd, också på mobil. Den är tryckbar och öppnar chatten. Per kund: utan fältet visas ingen rad. |
| Inbjudan | Pratbubblan ur `widgetInbjudan` visas en gång per session efter 4,5 s, bara över 640 px bredd, och drar sig undan efter 12 s. Visas inte för en kund som har en etikett. |
| Minskad rörelse | Inget glider eller växer av sig självt. Knappens förstoring under pekaren står kvar, eftersom den bara sker på besökarens egen pekning. |
| Språk | Svenska. Engelska bara när kundens sida själv är märkt `<html lang="en">`; inne i chatten väljer besökaren under Meny. |

Under skrivfältet står alltid "Chatten använder AI. Dela inte känsliga
personuppgifter." med länk till kundens integritetspolicy
(`integritetspolicy` i configfilen). Kunden är personuppgiftsansvarig, så det
är deras policy som länkas.

## Säkerhetsmodellen

| Fråga | Svar |
|---|---|
| Är nyckeln hemlig? | Nej — den är en adressbokspost, samma exponering som sluggen i `/chat/<slug>`. Slumpad så att `/embed` inte går att räkna upp. |
| Vad händer om nyckeln läcker? | Ingenting utöver det publika: `frame-ancestors` stoppar rendering på främmande domäner, och direktöppning visar bara den publika chatten. |
| Vad lämnar `/api/widget/<nyckel>` ut? | Färger, visningsnamn, inbjudans text och kundens offentliga kontaktvägar. Ingen nyckel, ingen slug, inget namn på en miljövariabel (`lib/tenants/widget.test.ts`). |
| Kan kundens sajt läsa samtalet? | Nej. Samtalets identitet ligger i iframens lagring på vår origin; kundens skript når varken den eller iframens innehåll. |
| Rate limits? | Se Skyddet mot missbruk nedan. |
| Avtalsgrinden? | `kraver_avtal` utan registrerat avtal ⇒ chatten svarar med den vänliga spärrtexten (migration 070, `app/avtalsgrind.py`). |

## Skyddet mot missbruk

Chatten är anonym med flit, så skyddet är tak och inte inloggning. Sedan
2026-12-01 i två led. Före det gällde bara tenant-taket, fast äldre versioner
av det här dokumentet påstod något annat.

**I Next-proxyn** (`lib/snajp/anonymtak.ts`, de tre anonyma routerna under
`app/api/snajp-support`):

| Skydd | Vad det gör |
|---|---|
| Ursprungskontroll | Ett anrop som en webbläsare märkt som korsande (`Origin`, `Sec-Fetch-Site`) nekas med 403. Chatten anropar alltid sin egen origin, så en annan webbplats kan inte låta sina besökare ställa frågor till en kunds agent. Ett skript utan de huvudena släpps igenom: mot det hjälper taken. |
| Skurspärr | I processminnet, per minut: 120 nya frågor per adress, 60 hämtningar av samtalet per adress, och 120 hämtningar av ett svar per adress och jobb (högst 6 000 per adress över alla jobb). Nollställs vid omstart och är ett komplement till databastaken. Talen höjdes 2026-12-01 så att trettio besökare bakom samma adress ryms. |
| Storlekstak | Kroppen till chatten får vara högst 19 miljoner tecken (tre bilder), samtalshämtningen 2 000. |
| Fält som inte får sättas härifrån | `arbetsyta` och `is_test` stryks. Identiteten måste vara en chattsession (`<uuid>@session.snajp.se`). |

**I backenden** (`snajp-support/app/api/rate_limit_db.py`,
`anonyma_chattscopes`), i databasen. Taken räknas i **frågor** sedan
2026-12-01: en händelse per mottaget meddelande. Den första versionen räknade
LLM-anrop, och ett svar är mellan fyra och sexton anrop, så en besökare
stoppades efter ungefär tjugo frågor.

| Tak | Värde |
|---|---|
| Per chattsession och timme | 150 frågor |
| Per chattsession och dygn | 500 frågor |
| Per adress och timme | 600 frågor (ett kontor eller ett klassrum delar adress) |
| Per kund och timme, den anonyma chatten | 400 frågor, på en egen räknare. Sätts per kund med `SUPPORT_CHATT_TIMTAK_<SLUG>` |
| Per kund och dygn | `SUPPORT_BUDGET_<SLUG>` i tokens, annars det globala `SUPPORT_DAILY_TOKEN_BUDGET` |

- **Dygnsbudgeten är det tak som nås först.** I produktionen är det globala
  värdet 2 miljoner tokens per kund och dygn (läst 2026-12-01). Ett svar kostar
  ungefär 27 000 tokens (räknat ur `docs/KOSTNADER-SPRAKMODELL.md`, inte uppmätt
  per kund), så en kunds alla besökare delar på ungefär 75 svar per dygn. Taken
  ovan tål 100 frågor i ett samtal; budgeten gör det inte förrän den höjs för
  kunden.
- Kundens vanliga tak (400 LLM-anrop per timme) delas av testchatten,
  skanningen och kanalerna och gäller inte den anonyma chatten längre.
- Den publika demon (chatten utan kund) behåller de tak den hade: 20 frågor per
  session och timme, 60 per dygn och 40 per adress, och kundens tak i
  LLM-anrop (400 per timme), som är demons enda tak över alla besökare
  tillsammans. Next-proxyn märker den med `X-Snajp-Demochatt`.
- **Frågan bokförs när den tas emot**, inte när svaret är klart. Kontroll och
  bokföring är ändå två steg, så verkligt samtidiga frågor kan passera några
  fler än taket: högst så många som tas emot samtidigt
  (`tests/db/test_chattak_db.py`).
- **Adressen lagras aldrig som den är**, bara som ett avtryck av kund och
  adress. IPv6 räknas per /64. Sessionens räknare bär inte heller identiteten.
- Adressen kommer från Next-proxyn i `X-Snajp-Klient-Ip`, läst ur `x-real-ip`
  eller sista värdet i `x-forwarded-for`. **Hur Railways kant skriver de
  huvudena är inte mätt.** Går adressen inte att läsa ut gäller inget
  adresstak (sessions- och kundtaken står kvar), hellre än ett tak som alla
  besökare delar.
- Taken är fail-open som de äldre: en trasig räknare stoppar inte chatten. Ett
  fallet uppslag släpper bara sitt eget tak, inte de andra.

**Dubbelsändningsskyddet.** Klienten ger varje meddelande ett `klient_id` och
skickar samma id vid omförsök. Backenden ger då samma jobb tillbaka
(`jobs.reservera`, `SET NX` i Redis), så agenten svarar inte två gånger och
skapar inte två ärenden. Nyckeln bär kund och session: samma `klient_id` från
en annan session ger aldrig någon annans jobb.

Skyddet släpper ett dött jobb (2026-12-01). Förut svarade samma frågetext med
det döda jobbet i upp till en timme, och besökaren kunde inte ställa just den
frågan igen. Nu får frågan ett nytt försök när jobbet har misslyckats, när
köläggningen föll efter reservationen, och när jobbet stått köat i över fem
minuter utan att någon arbetare tagit det.

**Kön.** Tolv svar tas fram åt gången (`CHAT_WORKERS`). Ett jobb står som
`queued` tills en arbetare tar det, och jobbets tio minuter räknas från att
arbetet börjar. Den som väntat i kö i över fem sekunder ser "Många frågar just
nu. Din fråga står på tur." Väntar fler än 150 frågor tas nya inte emot
(`ko_full`). Kön är gemensam för alla kunder, testchatten och hjälprutan.
`/health/ready` visar hur många som väntar (`chattko.vantande`).

**Besked till besökaren.** Varje avvisning från taken, budgeten, avtalet, kön
och proxyn, och varje fallet jobb, bär en kod
(`tak_timme`, `tak_dygn`, `tak_kund`, `budget`, `avtal`, `ko_full`,
`kunde_inte_ta_emot`, `kvot`, `kreditslut`, `tidsgrans`, `allmant`,
`for_stor`, `kunde_inte_starta`). Chatten visar bara texter ur sin egen tabell
(`lib/snajp/chattbesked.ts`), på svenska eller engelska efter besökarens
språk: aldrig serverns text, aldrig en statuskod. En kod den inte känner igen
ger det allmänna beskedet. Felsvaren från `POST /api/chat` har formen
`{"detail": {"message": ..., "kod": ...}}`; texten är svensk och finns kvar
för en äldre klient. Ett valideringsfel från backenden (422, till exempel en
för stor bild som inte gått genom chattens egen förminskning) bär ingen kod
och ger det allmänna beskedet.

Ett jobb som chatten gett upp om märks övergivet och körs inte om dess post
ändå levereras ur strömmen senare. Annars hade ett meddelande kunnat ge två
ärenden och två svar.

**Klienten** (`components/snajp/SupportChat.tsx`): tidsgräns på varje anrop,
tre omförsök med växande paus när ett meddelande inte fick svar, och texten
läggs tillbaka i fältet om den aldrig kom fram. Efter ett fel visas kundens
mejl och telefon i chatten. Har svaret inte kommit efter ungefär tre och en
halv minut säger chatten "Det tar längre än vanligt. Svaret kommer här så fort
det är klart.", låser upp fältet och hämtar svaret var femte sekund i tio
minuter. Svaret läggs in efter sin fråga.

**Vad som inte finns:** ingen captcha och ingen beviskedja för att avsändaren
är en människa. Den som byter både session och adress för varje fråga stoppas
först av kundens timtak och dygnsbudget. Budgeten är också det som avgör hur
många svar en kund får per dygn, så sätt `SUPPORT_BUDGET_<SLUG>` medvetet för
varje kund som har widgeten ute.

## Drift och larm

| Vad som går fel | Vem märker det | Hur |
|---|---|---|
| Webben eller api:t svarar inte, api:t kör i minnet eller simulering | `scripts/overvakning.py`, var femtonde minut från development | Mejl till `snajpsupport@gmail.com`, högst en gång per sex timmar och avvikelse |
| `widget.js` går inte att hämta (knappen försvinner från kundernas sajter) | Samma jobb, sedan 2026-12-01 | Samma mejl |
| Tjänsten svarar men chattsvaren misslyckas | `snajp-support/app/chattlarm.py`, inifrån api:t | "Chatten misslyckas ofta": minst tre fel som är minst hälften av den senaste halvtimmens svar. Högst ett mejl i timmen, plus en rad i händelserna (källa chat) |
| AI-krediten är slut | `kvotfel.larma_kreditslut` | Ett mejl per dygn |
| Kundens dygnsbudget är nådd | `app/budget.py` | Mejl vid 80 % och 100 % av kundens tak (`SUPPORT_BUDGET_<SLUG>`, annars det globala) |
| Besökare stoppas (tak, slut budget, full kö, fallen köläggning) | `app/chattlarm.py` (`bokfor_stopp`), sedan 2026-12-01 | "Besökare stoppas i chatten": tio stopp av samma slag för en kund inom en timme. Högst ett mejl i timmen per kund och slag, plus en rad i händelserna. Varje stopp loggas (`handelse=chattstopp`, `slag`, `tenant`) |
| Frågor står länge i kö, eller strömmen ger upp om ett jobb | `app/chattlarm.py` | Räknas som fel i "Chatten misslyckas ofta" (`klass=kotid` efter 60 sekunder i kö eller när chatten ger upp om ett köat jobb, `klass=uppgivet`). Ett sådant jobb räknas en gång, också om svaret sedan blir bra |
| Kön töms inte (ingen arbetare läser den) | `scripts/overvakning.py`, ur `/health/ready` | Larm när fler än 50 frågor väntar. En okänd kölängd (Redis utan fältet `lag`) larmar inte |
| Stopp i Next-proxyn (skurspärr, främmande ursprung, för stor kropp) | Webbens logg | En rad per stopp: `handelse=chattstopp_proxy`, `slag`, `kund`. Aldrig besökarens adress. Inget larm |
| Chattens sida eller knappens inställningar svarar inte | `scripts/overvakning.py`, när `WIDGET_NYCKEL` är satt | Samma mejl som de andra kontrollerna. Prövar `/embed/<nyckel>` och `/api/widget/<nyckel>` |

Varje chattkörning skriver dessutom en loggrad med utfall, tid, felets slag,
jobb och kund (aldrig felets text, som kan bära kundens ord). Med
`LOG_FORMAT=json` på `api` är de egna fält: `handelse=chattsvar`, `utfall`,
`ms`, `klass`, `job`, `tenant`. Ett lyckat svar som tog över 30 sekunder loggas
som varning.

Larmet inifrån api:t har sitt fönster i processminnet. Det nollställs vid en
omstart, och det ser bara körningar som avslutas: en process som dör mitt i
ett svar fångas av jobbets tidsgräns och av den yttre övervakningen.

**En oberoende övervakning utanför Railway finns inte.** Vill ni ha en
(UptimeRobot, BetterStack eller liknande, en kontroll i minuten), är det de
här adresserna som ska bevakas, alla med väntat svar HTTP 200:

- `https://www.snajp.se/api/health` (kroppen ska innehålla `"status":"ok"`)
- `https://www.snajp.se/widget.js`
- `https://api-production-d7695.up.railway.app/health/ready` (kroppen ska
  innehålla `"degraded":false`)

Och när widgeten är släppt till main: `https://www.snajp.se/api/widget/<nyckel>`
för en kund. Sätt då också `WIDGET_NYCKEL` (kundens publika nyckel) på
övervakningsjobbet, så prövar det chattens sida och knappens inställningar.
Före releasen ska variabeln vara osatt: `/api/widget/` finns inte i main än.
Övervaka inte chatten med riktiga frågor: varje fråga är modellanrop.

Chatten visar inte längre serverns texter för besökaren. Stoppen och felen syns
därför bara i larmen ovan och i loggen, inte i en skärmbild från en kund.

## Graciös degradering

- `widget.js` går inte att hämta ⇒ ingenting händer på kundens sida.
- Inställningarna går inte att hämta ⇒ knappen visas ändå, i färgen från
  script-taggen eller i neutral färg. Ett omförsök efter 3 s.
- Iframen blir inte redo inom 15 s ⇒ panelen visar "Chatten gick inte att
  öppna just nu" med kundens mejl, telefon och kontaktsida samt Försök igen.
  Aldrig en tom ruta och aldrig en evig laddindikator. Prövat med hela
  Next-appen avstängd.
- Backend nere ⇒ chatten visar sin egen vänliga mening; kundens sida påverkas
  inte.
- Rate limit eller budget nådd ⇒ backendens egna svenska 429-text visas.

## Lägga till widget för en ny kund

1. Sätt `publicKey` (slumpad, `pk_<slug>_<24 hex>`) och `embedOrigins`
   (fullständiga origins med schema) i kundens `lib/tenants/<slug>.ts`.
2. Sätt kundens utseende i samma fil: `palette` (sajtens färger i OKLCH),
   `accentText` (minst 4,5:1 mot accenten), `logo`, och `typsnitt` om sajten
   har ett eget. Ett nytt typsnitt läggs till i `lib/fonts-tenant.ts` och i
   `TenantTypsnitt` (`lib/tenants/types.ts`).
3. Sätt `visningsnamn` om namnet besökaren ska se skiljer sig från `name`,
   samt `integritetspolicy` och `kontaktsida` (sökvägar på kundens sajt).
4. Verifiera: öppna `/widget-test.html` (testsidan bäddar in via 'self'),
   och kontrollera att `/embed/<nyckel>` svarar med rätt
   `Content-Security-Policy`-huvud.
5. Skicka snippet-raden till kunden.

### Testa mot kundens sajt lokalt eller i en förhandsversion

Sätt `WIDGET_DEV_ORIGINS` (kommaseparerade origins, till exempel
`http://localhost:3002`) i Next-appens miljö. De läggs till i
`frame-ancestors` och i CORS för alla kunder, men **aldrig i produktion**
(`RAILWAY_ENVIRONMENT_NAME=main`). Peka sedan kundsajtens script-tagg på den
miljöns `widget.js`.

Testerna bor i `lib/tenants/widget.test.ts` och `lib/sessionslagring.test.ts`
(`npm test`).

## Kvar att göra

Inte gjort i omgången 2026-11-30, som gällde utseende och beteende:

- Mäta hur Railways kant skriver `x-real-ip` och `x-forwarded-for`, så att
  adresstaket är bekräftat i drift och inte bara i test.
- Sätta `SUPPORT_BUDGET_LIVRUSTNING` i både development och main.
- Reservmodell hos modelleverantören och Redis-reserv under drift. Båda rör
  hur agenten körs och ska mätas före och efter.
- En oberoende övervakning utanför Railway (se Drift och larm), och
  `LOG_FORMAT=json` på `api` i main.
- Gallring av samtal: koden finns (`app/jobs/gallring.py`) men är av, och
  perioden per kund är inte beslutad.
- Testchatten och hjälprutan bär inte `klient_id` genom sina egna routes och
  har därför kvar det gamla beteendet (ett omförsök, bara vid offline).
- Ingen webbläsartest (e2e) av widgeten finns i CI; `widget-test.html` är en
  manuell sida.
