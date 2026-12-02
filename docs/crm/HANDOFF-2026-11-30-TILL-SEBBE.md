# Handoff till Sebbe 2026-11-30: Leads-kunden körbar i main, sedan demon, autopiloten och API:t

**Från:** Anton (sessionen kördes med Claude, 2026-11-29 kväll till 2026-11-30 natt).
**Till:** Sebbe och Sebbes agent. Läs hela filen innan något arbete startar.
**Utgångsläge:** PR 117 är mergad till `main` (`621c205f`, 2026-11-30 00:35). Grenen `crm` är snabbspolad
till samma kod, och den här filen ligger överst på den.

---

## 0. Så arbetar du (Antons ord, gäller hela vägen)

1. **Allt arbete pushas till grenen `crm`.** Inte till `development`, inte till `main`. `development` är
   Antons reserv och ska ligga orörd (taggen `backup/development-fore-crm-2026-11-29` pekar på läget före
   CRM-releasen).
2. **Testa bara via `crm`-deployen på länken:** `https://crm-web-crm-f9e3c48e.up.railway.app`.
   Railway bygger om den vid varje push till `crm`. Se § 9 om vad den deployen kan och inte kan visa.
3. **PR mot `main` läggs först när allt i § 2 till § 7 är klart och verifierat.** Anton mergar.
4. **Prio 1 är att Leads-kunden går att köra i `main`.** Inget annat påbörjas förrän § 2 är klart.
5. **Gå igenom varje sida, knapp och funktion med egna ögon.** Rendera, ta en bild, läs bilden, på desktop
   (1440) och mobil (390), ljust och mörkt där ytan har det. Typkontroll och tester ersätter inte det.
   Inga felkoder får lämnas öppna: varje 4xx/5xx i nätverket och varje konsolfel ska vara förklarat eller
   rättat.
6. **Agenter kör på Opus** (byggare, granskare, rättare). Kontrollera i journalen vilken modell som gjorde
   jobbet. `python scripts/crm_forkontroll.py` ska vara grön före varje commit.
7. **Varje användarvänd text på svenska och engelska** (`lib/i18n.tsx`, INV-COPY-001). Varje nytt beslut i
   `docs/BESLUT.md` med beslutsfattarens resonemang.
8. **Hemligheter:** skriv aldrig ut, logga eller committa en nyckel, och ge den aldrig som
   kommandoradsargument. Din åtkomst till main är en Railway-projekttoken som Anton ger dig (§ 2.1).
   Allt annat som kräver en nyckel står i § 8.

---

## 1. Läget efter releasen (verifierat 2026-11-30)

**I `main` nu, med flaggorna av** (kunderna möter dagens app):

| Del | Läge |
|---|---|
| Det nya gränssnittet `/crm` | bara plattformsadmin tills `CRM_FOR_KUNDER=1` på web |
| Ny kund landar i `/crm` efter onboardingen (migration 170) | av tills `CRM_NYA_KUNDER=1` (kräver `CRM_FOR_KUNDER=1`) |
| Inga automatiska utskick efter att ett lead svarat | på: sista spärr före utskick, svaren ställer in kön, kampanjer och listutkast hoppar över |
| Tak 50 Iris-leads per kund och dag (migration 171) | på (`LEADS_DAGSTAK`, undantag `LEADS_DAGSTAK_UNDANTAG`, tom) |
| Webbplatsbedömningen (`lan`, webbpoolens fält, `webbpool_startad`) | grindad |
| Demolänkens klick och besök | bara via adminvägen `GET /api/admin/tenants/{id}/demolank` |
| Inga riktiga mejl under "Byt kund" (kundbesök) | spärrat i proxyn, 403 `impersonation_no_send`. Gäller också Anton |
| CRM-API:t för kunder utan tillägget | stängt, också i provperiod, tills `CRM_OPPEN=1` på api |
| Priser | borta ur alla kund- och besökarvyer. "Pris och offert" på startsidan, villkoren och FAQ omskrivna |
| Startsidans texter | "Kontrollen ligger hos er", Frågor och svar, avslutningen och dataskyddet omskrivna på Antons ord |

**Kontrollerat:** `migrera` grön i main (153, 156 till 171 körda), `/api/health` 200, www.snajp.se visar
"Pris och offert" och inga belopp. Development-databasen har 160 till 171 (körda 2026-11-30 på Antons ord).

**Inte kontrollerat:** inget av det nya är kört inloggat mot riktig backend. Onboardingen, Plan och fakturering
och AgentLast (kräver inloggning) är inte sedda efter att beloppen togs bort.

---

## 2. Prio 1: Leads-kunden körbar i `main`

Gör i den här ordningen. Varje rad är klar först när den är sedd i bild och utfallet står i
`docs/crm/TESTPLAN-LEADS-VAXLING.md` (kolumnerna Utfall och Datum).

### 2.1 Driftstegen i main: Sebbes agent gör dem (Antons beslut 2026-11-30)

Anton 2026-11-30: punkterna nedan ingår i ditt arbete och löses av din agent, inte av honom
(`docs/BESLUT.md`, 2026-11-30). Varje steg verifieras och står i § 10 med datum och utfall.

**Åtkomsten.** Anton ger dig en Railway-**projekttoken** genom en lösenordshanterare, aldrig i chatt, mejl
eller GitHub. Den gäller bara projektet `brave-passion` och miljön `main`: development och `crm` går inte att
nå med den, och development ska ändå ligga orörd (§ 0 punkt 1).

- Railway-CLI:t: lägg den som `RAILWAY_TOKEN` i din egen gitignorerade `.env.deploy` eller i miljön, så
  fungerar `railway variables`, `railway logs`, `railway run` och `railway ssh --service api` mot main.
- Skripten under `scripts/` som går via `scripts/railway.py:gql` skickar tokenen som `Authorization: Bearer`,
  vilket bara gäller en kontotoken. En projekttoken ska i stället gå i headern `Project-Access-Token`. Lägg
  till det valet i `gql` (till exempel `RAILWAY_PROJECT_TOKEN` före `RAILWAY_TOKEN`), med ett test, i din PR
  mot `crm`.
- Ett värde (en API-nyckel) sätts aldrig med `railway variables --set NAMN=värde`, eftersom värdet då syns i
  processlistan och historiken. Använd skriptens GraphQL-väg (`variableCollectionUpsert`, värdet ur en fil
  eller stdin), som `scripts/railway_tenantnyckel.py` gör.

**Stegen, i den här ordningen:**

1. **Hjälprutan ("Hjälp och fel" svarar 503 i det nya gränssnittet i dag).** Skapa kunden `snajp-hjalp` i
   main: `python -m app.tenants.snajp_hjalp` i api-tjänsten i main (`railway ssh --service api`). Utfärda
   sedan nyckeln med `python scripts/railway_tenantnyckel.py --slug snajp-hjalp --name "Snajp Hjälp"
   --env main --apply`, som också sätter `SNAJP_KEY_SNAJP_HJALP` på web. Ordningen spelar roll: körs steg
   två först får kunden avtalsgrinden på (`app/tenants/snajp_hjalp.py`). Bara main; development får den
   först på Antons ord. **Klart när** "Hjälp och fel" i `/crm` i main svarar utan 503, och en fråga där
   besvaras.
2. **Kunskapsbasen utan priser.** `python -m app.scripts.seed_kb snajp` i api-tjänsten i main. Läs först
   vad den skriver över: `seed_kb` rör aldrig en riktig kunds bas som redan har innehåll, men `snajp` är vår
   egen. **Klart när** chatten på www.snajp.se, frågad om pris, svarar utan belopp och hänvisar till demo
   och prisförslag (samma lydelse som `lib/faq.ts`).
3. **`LEADS_AUTOPILOT=1` på api i main.** Variabeln saknas helt i main i dag (kontrollerat 2026-11-30, bara
   namnet läst), så autopiloten kör inte för någon. Innan du sätter den: lista vilka arbetsytor i main som
   har `automation.autopilot.pa` på, och vilken autonominivå de har. Har en riktig kund den på, skriv det
   till Anton innan variabeln sätts, eftersom den kunden då börjar få körningar nästa vardag 06:00. Sätt
   den när § 4.1 har sina tester gröna. **Klart när** en autopilotkörning för testkunden startat en vardag
   och syns där körningarna visas.
4. **`CRM_FOR_KUNDER=1` och `CRM_NYA_KUNDER=1` på web i main**, när § 2.2 är grön för testkunden. Skriv i
   § 10 när de sattes. Från den stunden möter riktiga kunder det nya gränssnittet, så sätt dem inte före.

**Kvar hos Anton:** vilka arbetsytor som är admin och slipper dagstaket (`LEADS_DAGSTAK_UNDANTAG`, § 7
punkt 2).

### 2.2 Gå igenom hela Leads-kundens väg

**Testkunden i main (Antons beslut 2026-11-30).** Din agent får skapa en testkund i main, eller använda
en som redan finns, och logga in som den. Villkoren:

- Namnet och sluggen visar att det är en testkund (till exempel "Testkund Sebbe", `testkund-sebbe`).
  Inloggningen skapas på en adress som Snajp eller du själv äger, och lösenordet ligger i din
  lösenordshanterare, aldrig i repot, en handoff eller en PR.
- Inga utskick till riktiga bolag. Autonominivån står på utkast (`draft`), och inget utkast godkänns för
  sändning. Listimporter görs bara med påhittade eller egna adresser.
- Iris-körningar kostar modellkrediter: kör dem små (högst fem leads) och sällan.
- Testkundens körningar ska inte bli en källa till webbpoolen (regel 20 i CLAUDE.md). Kontrollera hur
  `app/leads/webbpool.py` väljer källkunder, och fråga Anton innan en körning görs om det inte går att utesluta.
- Ingen kunddata i bilder eller PR:er: plattformsadmin ser riktiga kunder i main, så bilderna tas som
  testkunden eller beskärs.
- Radera aldrig något i main. Testkunden ligger kvar och nämns i § 10.

Med en testkund (påhittad, produkten Leads, inte tillägget `crm`): registrering, onboarding (landar i
`/crm/oversikt`), Översikten (inga CRM-kort, inget Nytt bolag, inga anrop till `/api/crm`), Leads-översikten,
Leads med panelen, Konversationer, Samtal, Utkast, Uppföljningar, Körningar (kör Iris med litet antal, följ
förloppet, ladda om), Listor (import av en liten CSV), Kampanjer, Inställningar (Företaget, Vad ni säljer,
Så ska agenten låta, Iris, kontots länkar till dagens Plan, Tillägg, Notiser, Tema), kommandopaletten,
språkbyte, utloggning. Som kund, som läsroll och som plattformsadmin via "Byt kund". Raderna står i
`TESTPLAN-LEADS-VAXLING.md`.

Kända saker att titta extra på:
- Onboardingens paketval och Plan och fakturering utan belopp (inte sedda inloggat).
- Dagstaket: en körning som inte ryms ska ge beskedet "högst 50 Iris-leads per dag" på kundens språk, aldrig
  en tyst sänkning.
- Svarsspärren: ett utkast skrivet före leadets svar ska hamna i granskning med skälet "skrevs före leadets
  svar", inte skickas.
- "Byt kund": utskick ska ge 403 med ett begripligt besked, inte ett rått fel.

### 2.3 Varje fel ska nå oss direkt (bygg)

Antons beställning: alla felkoder ska nå Snajp direkt när de uppstår, och användaren ska få ett mycket enkelt
meddelande om att något verkar vara fel och att det skickas till supporten som åtgärdar det snarast.

Det som finns i dag:
- Kunden kan själv lämna en felrapport i Hjälprutan. Den blir ett plattformsärende (migration 156) och ett
  prioriterat mejl till Snajp (`snajp-support/app/api/plattformsarenden.py`,
  `notifications/prioriterat_mejl.py:349-364`).
- Ohanterade 5xx i backenden loggas i `platform_events` (`snajp-support/app/api/events.py:218-240`) men syns
  bara i adminvyn. Inget mejl, inget ärende.
- Webbens felgränser (`app/crm/error.tsx` m.fl.) skriver bara `console.error` och säger ändå "Felet är loggat".
  Det finns ingen `instrumentation.ts`/`onRequestError` och ingen rapport från webbläsaren.

Bygg:
1. En rapportväg från webben: felgränserna och klientens fetch-fel (4xx som inte är väntade, alla 5xx)
   skickar en anonymiserad rapport (adress, felkod, tidpunkt, arbetsyta, ingen kunddata) till backenden.
2. Backenden gör varje sådan rapport, och varje 5xx i `platform_events`, till ett plattformsärende och ett
   prioriterat mejl, med avdubblering (samma fel inom några minuter blir ett ärende).
3. Användaren ser ett enkelt besked i ytans egen form, på svenska och engelska, ungefär: "Något verkar ha
   gått fel. Vi har skickat det till vår support, som åtgärdar det så snart som möjligt." Inga tekniska koder
   i texten.
4. Test: ett framkallat fel i webben och ett i backenden blir var sitt ärende och ett mejl, och samma fel två
   gånger blir ett ärende.

### 2.4 Två månaders provperiod överallt, och inga gamla utkast ut

Antons ord: det ska stå **2 månaders provperiod** i stället för 3 i alla erbjudanden och mejl, även i utkast
som redan är skrivna, och **inga utkast i kön får skickas utan att ha ändrats**.

Där "3 månader" står i dag:
- Snajps eget Iris-erbjudande `_PILOT` i `scripts/snajp_malgrupp.py:117-119`. Det skrivs till databasen via
  `PUT /api/leads/erbjudanden`, så den gällande texten ligger i Snajp-kundens inställningar i main och måste
  ändras där också, inte bara i filen.
- Exempel i gränssnittet: `components/leads/IrisErbjudanden.tsx:139-140, 175-176`,
  `lib/crm/iris/kampanjer.ts:250-251`.
- Förhandsvisningens data: `app/forhandsvisning/crm/svar/foretaget.ts:84, 257`.
- Kommentar: `snajp-support/app/leads/utkaststruktur.py:82`.

Utkasten: texten ligger i `outreach_messages` (`subject`, `body`; `direction='outbound'`, `sent_at` och
`kasserad_at` null), köraden i `send_queue` (`awaiting_review`, `queued`). Bygg i den här ordningen:
1. **Först en spärr** i sändvägen (samma ställe som svarsspärren, `scheduler._process_due_item`): ett
   utkast som nämner en provperiod på tre månader skickas inte, utan går till granskning med skälet. Så kan
   inget gammalt utkast gå ut medan resten görs.
2. Sedan omskrivningen av befintliga utkast i kön, med ett skript som visar vad som ändras (torrkörning först)
   och ersätter bara provperiodens längd. `scripts/omskriv_utkast.py` skriver om med en ny modellkörning och
   bara mot development; det duger inte här.
3. Sist erbjudandet i main och exemplen. Kör torrkörningen mot development, visa Anton antalet, kör mot main
   först på hans ord.

### 2.5 Demons utkast ska skilja sig åt

I dag får alla bolag i förhandsvisningen samma mall där bara namn, ort och förnamn byts
(`app/forhandsvisning/crm/svar/iris.ts:154-157`, och en andra mall på `:212-213`), och `/demo/crm`
(`components/crm/CrmDemo.tsx:398-449`) väljer bland tre mallar. Skriv utkast som skiljer sig på riktigt per
bolag (olika ingång, olika signal, olika längd), i samma ton och nivå som `lib/demo/iris-exempel.ts`, som redan
är handskrivna per bolag. Utkastkedjans nivå: `docs/UTKASTKEDJAN-REFERENS-2026-10-16.md`.

---

## 3. Den nya publika demon

Antons ord: den nya publika demovyn ska **vara** den nuvarande CRM-deployens exakta sidor (inte den deployen,
utan deployad på `main` under `/demo`), med allt innehåll **utom adminens delar**, med alla exempeldata och
alla sidor tydliga.

Det betyder: förhandsvisningen under `/forhandsvisning/crm` (som `crm`-deployen visar) blir källan till
`/demo`. Samma vyer, samma påhittade data (`app/forhandsvisning/crm/svar/*.ts`), samma navigering, men
Plattform och adminvyerna borta, och inga anrop som når riktiga API:t (UI-29 är redan byggt: oväntade
`/api/`-anrop får 404 i förhandsvisningen). Robots stänger redan `/forhandsvisning`; `/demo` ska vara öppen
och se ut som produkten.

Först när § 2 och den här demon är klara och verifierade: fyll på Support och de övriga flikarna och deras
innehåll (fas 5, steg 5.7 till 5.9 och 5.10 till 5.13 i `docs/crm/HANDOFF-2026-11-29.md` § 3). Det som byggs
då byggs också för demon i samma steg.

---

## 4. Autopiloten och dialogen efter tre godkända utkast (bygg och verifiera fullt ut)

### 4.1 Autopiloten ska verkligen köra varje dag

Så fungerar den i dag: leads-städaren anropar `autopilot.svep` varje varv (`snajp-support/app/jobs/stadare.py:208-216`).
Svepet kör bara med `LEADS_AUTOPILOT=1` (`autopilot.py:39-40`), aldrig i en spegel (`:78-80`), vardagar från
06:00, en körning per dag, och hoppar över dagen om en autopilotkörning redan väntar (`:36, 43-68`). Dagstaket
gäller; en körning som inte ryms startas inte (`:95-98`). Inställningarna: `automation.autopilot.pa`
(standard av), `leads_per_dag` (standard 10, max 50), `struktur` (`automation.py:39-65`). Gränssnitt: dagens app
`components/leads/IrisAutomation.tsx`, nya `/crm`
`components/crm/app/installningar/iris/AutomationSektion.tsx`.

Verifiera: att den startar varje vardag enligt kundens inställningar, att den respekterar autonominivån, att
helgdagar hoppas över, att den inte dubblar, och att utfallet syns för kunden där körningarna visas (projektregeln
om förlopp och utfall). Skriv ett test per punkt.

### 4.2 Dialogrutan (Antons specifikation)

Efter de **3 första godkända utkasten** får kunden en dialogruta som frågar om den vill sätta igång Iris på
autopilot:

- **Reglage för hur långt Iris får gå:** utkast, första svar eller möte. Koden har nivåerna `draft`,
  `first_contact`, `meeting` och `auto_send` (`snajp-support/app/leads/autonomy.py:30-36`); `meeting` beter
  sig i dag som `first_contact` (`:38-40`), så "möte" måste ges sitt eget beteende eller förklaras.
- **Reglage för antalet 1 till 50 per dag.** Den totala dagsbudgeten anges som 50. Vid fullt reglage
  rödmarkeras det, med texten att den totala dagsbudgeten är nådd och att inga ytterligare leads kan
  genereras.
- **Finstilt längst ned:** se § 4.3 om uppföljningarna innan texten skrivs.
- **Potten:** alla leads som inte används av autopiloten samlas i en pott som kunden själv kan använda till
  skräddarsydda körningar eller körningar mot egna listor. Potten nollställs varje vecka. (Ny funktion; den
  ska räknas ihop med dagstaket i `snajp-support/app/leads/dagstak.py` så att taket fortfarande håller.)
- Texten säger att inställningarna går att ändra senare.
- **"Påminn mig senare":** påminnelsen kommer först om 1 dag, sedan om 2 dagar, sedan varje vecka, tills
  kunden valt något högre än första utkast.
- En lite gömd (inte ful, inte framträdande) inställning för att stänga av påminnelsen.

Inget räknar godkända utkast i dag (det som finns räknar skickade mejl, `send_guard.py:92-93`,
`scheduler.py:74`). Räknaren behöver byggas. Dialogen byggs i det nya gränssnittets form (`kit.tsx`,
`docs/crm/DESIGN-CRM.md`), tvåspråkig, med alla tillstånd, och ses i bild före commit.

### 4.3 Uppföljningarna och dagsbudgeten (Antons beslut 2026-11-30)

Antons ord: uppföljningarna har historiskt ingått i körningarna, det finns stöd för det i koden, men det har
varit svårt att få koll på. **Det ska gå att generera uppföljningar själv, och då görs de inte automatiskt av
autopiloten. Men autopiloten måste kunna följa upp själv, och då dras uppföljningarna av kvoten** (de 50 per
dag).

Läget som en kodläsning 2026-11-30 fann (att pröva, inte lita på, eftersom Anton minns att uppföljningarna
ingått i körningarna):
- Uppföljningar skrivs i ett eget svep var tionde minut (`scheduler.py:1036, 1060-1064`), upp till 4 per bolag
  (`follow_up_generator.py:101, 112-133`), efter 4, 6, 8 och 10 dagar (`:92-97`), alltid som utkast som väntar
  på godkännande (`:683-686`).
- Dagstaket räknar bara beställda Iris-leads i körningar (`dagstak.py:10-17`); uppföljningarna räknas inte.

Bygg:
1. **Red ut den historiska kopplingen först:** sök i git-historiken och koden efter var uppföljningar tidigare
   skapades i eller av en körning (`korning.py`, `api/leads.py`, `follow_up*.py`), och skriv ned i
   `docs/BESLUT.md` hur det faktiskt fungerar i dag och vad som ändras.
2. **Två lägen:** (a) kunden genererar uppföljningar själv (befintliga Skapa om/manuell uppföljning); då gör
   autopiloten inga automatiska uppföljningar för de leadsen. (b) Autopiloten följer upp själv; varje sådan
   uppföljning dras av dagens kvot i `dagstak.py`, så att nya leads + uppföljningar aldrig överstiger 50.
3. **Dialogens finstilta rad** skrivs utifrån det faktiska utfallet i (b): hur stor andel av dagens 50 som i
   praktiken går till uppföljningar (mät den, anta inte 10 %), och att resten är nya leads.
4. Tester: autopilotens uppföljningar minskar kvoten; kundens egna uppföljningar gör det inte och gör att
   autopiloten avstår; taket håller med båda.

---

## 5. Kundens API för egna listor och data (hårdtesta)

Antons ord: kontrollera att en kund verkligen kan använda vårt API för att lägga in sina kundlistor och data
från egna system (även egengjorda), att datan dyker upp rätt hos oss, med så lite bortfall och så hög
anpassning som möjligt. Hårdtesta.

Läget:
- CRM-API:t v1 (`snajp-support/app/api/crm_v1*.py`, `docs/crm/API.md`): `/companies`, `/people`,
  `/connections`, `/sync/runs`, `/sync/companies|people` med flera. Varje väg kräver tillägget `crm`
  (`crm_v1.py:71-81`), och nycklarna (`/api/crm/nycklar`) likaså. En Leads-kund utan tillägget får 403
  `addon_missing`. Provperioden öppnar det bara med `CRM_OPPEN=1`.
- Listimporten (`POST /api/leads/import`, `/import/granska`, `leads_suite.py:426, 528`) kräver bara kundens
  egen nyckel, men webben stänger egna listor utan tillägget `leadlists` (`ListorVy.tsx:112, 463`).
- Det finns inget externt API för en Leads-kund utan tillägg.
- Varning: `tillgang.py:13-15, 52-53` släpper igenom en kund utan arbetsyta. Pröva att det inte går att
  utnyttja.

Hårdtestet: skriv en testsvit som skickar in data i de former kunder faktiskt har (CSV med olika avgränsare
och teckenkodningar, Excel-export, JSON från ett eget system, fält med olika namn, tomma och felaktiga värden,
dubbletter, organisationsnummer i olika format, stora mängder) genom API:t och importen, och mäter bortfall
per fält. Rätta fältmappningen tills bortfallet är förklarat rad för rad. Besluta med Anton vilken väg en
Leads-kund ska ha (tillägget, eller en egen import-nyckel utan CRM).

---

## 6. Sist: vår egen supportagent

När § 2 till § 5 är klara och verifierade: få Snajps egen supportagent fullt fungerande (kunden
`snajp-hjalp`, Hjälprutan, `docs/PLAN-HJALPRUTAN-2026-11-25.md`, och chatten på snajp.se med kunskapsbasen i
`snajp-support/app/tenants/snajp_kb.py`).

---

## 7. Beslut som väntar på Anton

1. Uppföljningarna: beslutat 2026-11-30, autopilotens uppföljningar dras av kvoten (§ 4.3).
2. Vilka arbetsytor som är admin och slipper dagstaket (§ 2.1).
3. "Möte" som autonominivå: eget beteende eller samma som första svar (§ 4.2).
4. Vilken väg en Leads-kund har för API och egna listor (§ 5).
5. Om `crm`-deployen ska få en hel stack med egen databas och påhittad data (§ 9, punkt VER-10 i
   `docs/crm/vaxling/punkter.json`). Inte längre ett hinder: testkunden i main är godkänd 2026-11-30 (§ 2.2).
6. `/design-drafts` är inte stängd för sökmotorer i produktion och visar en påhittad adress och ett
   organisationsnummer. Stäng eller ta bort.
7. "Ansvarsbegränsning" och "Uppsägning" i villkoren börjar med "Det här avsnittet är inte fastställt"
   (juridisk text, bör formuleras av jurist).

---

## 8. Nycklar: vad som antas (Antons fråga)

**Antagandet är att körningarna går direkt i main utan att någon nyckel flyttas.** Modellens nyckel
(`GOOGLE_SERVICE_ACCOUNT_JSON`, kreditprojektet), regionerna och webbpoolens variabler finns redan på api i
main (inventerat 2026-11-29, bara namn lästa). CRM-releasen lade inte till någon nyckel som körningarna behöver.

Det som saknas eller måste göras:
- Hjälprutans nyckel, kunskapsbasen, `LEADS_AUTOPILOT` och CRM-flaggorna: din agent, § 2.1.
- Railway-projekttoken för main till dig: Anton, genom en lösenordshanterare (§ 2.1).
- `RAILWAY_TOKEN` (kontotoken) i Antons `.env.deploy` avvisas ("Not Authorized"). Anton skapar en ny i
  Railways konto och lägger in den med `scripts/set_railway_token.py`. Railway låter inte CLI-inloggningen
  skapa tokens, så det kan inte göras med ett skript.

**Att verifiera, inte anta:** main och development kör Iris olika. Development har `LEADS_MERINFO`,
`IRIS_JEV`, `LEADS_WORKERS`, `LLM_TIMEOUT_CHATT_S`, `FLYTT_MAL_URL` och `SUPPORT_BUDGET_LIVRUSTNING`, som main
saknar; main har `LEADS_REGISTER`, som development saknar. Iris i main kör alltså utan registerfiltret och utan
Jev, annorlunda än där det prövats. Kör en provkörning i main med testkunden och jämför med development innan
kunden körs, och fråga Anton om skillnaden är avsiktlig.

---

## 9. Hur du testar och var

- **Gren:** skapa din arbetsgren från `origin/crm`, pusha till `crm` (eller en egen gren med PR mot `crm`).
- **Deployen:** `https://crm-web-crm-f9e3c48e.up.railway.app`. Den har i dag ingen databas och inga nycklar,
  och `CRM_FORHANDSVISNING=1` leder alla sidor till förhandsvisningen med påhittad data. Den visar alltså
  gränssnittet, inte riktiga inloggade flöden. För de inloggade flödena i § 2.2 behövs antingen Antons ja till
  en hel stack i miljön `crm` (§ 7 punkt 5), eller testkunden i main, som är godkänd 2026-11-30 (§ 2.2).
- **Lokalt, för bilder:** projektregeln tillåter en enda server under ~4 GB ledigt minne, som stängs efter
  bilderna. Byt `node_modules/gsap` och `lenis` från länk till riktiga kopior om sidorna ger 500
  (designhooken länkar dem).
- **Grindar före commit:** `python scripts/crm_forkontroll.py`, `npx tsc --noEmit` (avgränsad om minnet är
  lågt), `node --test "lib/**/*.test.ts"`, `pytest tests/invariants`, och i `snajp-support/`
  `pytest tests/leads tests/api tests/crm`.
- **PR mot `main`:** först när allt ovan är klart. Kontrollen `releasens migrationer` kräver att nya
  migrationer först körts i development-databasen; be Anton om det (2026-11-30 gjordes det på hans ord).

**Underlag:** `docs/crm/MAIN-KOPPLING-LEADS.md` (variabler, migrationer, kostnadsläckans kontroller),
`docs/crm/TESTPLAN-LEADS-VAXLING.md`, `docs/crm/VAXLINGEN-TILL-MAIN.md`, `docs/crm/HANDOFF-2026-11-29.md`,
`docs/crm/PAKET-PARALLELLT-ARBETE.md`.

---

## 10. Läget i Sebbes arbete (uppdateras efter varje steg)

**2026-11-30 eftermiddag, grenen `crm-arbete`, PR 120 mot `crm` (Verify grön på första delen).**

| § | Läge | Var |
|---|---|---|
| 2.1 Driftstegen i main | **Steg 1 och 2 är gjorda i main, på Sebbes ord för varje del:** kunden `snajp-hjalp`, nyckeln och basen (2026-11-30 22:29), tio testmärkta provfrågor, artikeln om lösenordet och nyckeln på web (2026-12-01 02:23), och den publika chattens bas (2026-12-01 08:15; prisfrågan på www.snajp.se besvaras utan belopp). **Hjälp och fel sedd inloggad 2026-12-01, och frågan besvarades.** Steg 3 och 4 är inte gjorda | `scripts/snajps_egna_kunder.py`, `scripts/railway_token.py`, `scripts/railway.py` |
| 2.2 Genomgången av Leads-kundens väg | **inte gjord**: testkunden i main är godkänd 2026-11-30, men ingen testkund är skapad än (väntar på samma token) | |
| 2.3 Varje fel når oss direkt | **byggt och testat**: backend, webb, besked. Inte sett inloggat | `snajp-support/app/felrapport.py`, `api/felrapporter.py`, `lib/felrapport.ts`, `components/Felrapportor.tsx`, `instrumentation.ts`, `docs/BESLUT.md` |
| 2.4 steg 1 Spärren | **byggd och testad**: utkast med tre månaders provperiod går inte ut, inte heller godkända | `snajp-support/app/leads/scheduler.py` |
| 2.4 steg 2 Omskrivningen | **byggd, testad och torrkörd mot development**: 3 355 av 5 012 utkast skrivs om, 1 lämnas till en människa. Inget ändrat i någon databas | `scripts/provperiod_i_utkast.py`, `snajp-support/app/leads/provperiod.py` |
| 2.4 steg 3 Erbjudandet och exemplen | **ändrat i koden**. Inte skrivet till databasen: `snajp_malgrupp.py --apply` är Antons | `scripts/snajp_malgrupp.py`, `components/leads/IrisErbjudanden.tsx`, `lib/crm/iris/kampanjer.ts`, `app/forhandsvisning/crm/svar/foretaget.ts` |
| 2.5 Demons utkast | **skrivna och sedda i bild** (1440 och 390, ljust och mörkt): 33 handskrivna utkast i förhandsvisningen, 8 i den publika demons exempellista | `app/forhandsvisning/crm/svar/iris-utkast.ts`, `components/crm/CrmDemo.tsx`, `lib/crm/iris/exempelutkast.test.ts` |
| 3 Den publika demon | **byggd, testad och sedd i bild**: `/demo` är förhandsvisningens sidor med kundens nivå. 26 sidor i fyra lägen (1440 och 390, ljust och mörkt) utan fel. Syns på `crm`-deployen först när PR 120 är mergad | `app/demo/[[...slug]]/page.tsx`, `lib/crm/forhandsvisning.ts`, `app/forhandsvisning/crm/Forhandsvisning.tsx`, `lib/crm/publikdemo.test.ts` |
| 4.1 Autopiloten kör varje dag | **verifierad med ett test per punkt, och en dubblering rättad** (en köad autopilotkörning startades om varje minut). Läget står under Körningar | `snajp-support/app/leads/autopilot.py`, `tests/leads/test_autopilot_dagligen.py`, `lib/crm/iris/autopilot.ts` |
| 4.2 Dialogen | **byggd, testad och sedd i bild** (1440 och 390, ljust och mörkt). Potten är byggd men avstängd (`LEADS_POTT`), "möte" förklaras | `components/crm/app/iris/AutopilotForslag.tsx`, `snajp-support/app/leads/autopilotforslag.py`, `app/api/leads_autopilot.py` |
| 4.3 Uppföljningarna och kvoten | **byggt och testat**: historiken utredd (`docs/BESLUT.md`), autopilotens uppföljningar dras av kvoten, kundens egna gör det inte | `snajp-support/app/leads/dagstak.py`, `follow_up_generator.py`, `app/storage/*` |
| 5 Kundens API för egna listor och data | **hårdtestat och rättat**: 10 910 av 25 920 värden rätt före, 25 920 efter. Hålet för kund utan arbetsyta stängt. **Leads-kundens väg väntar på Anton** | `docs/crm/HARDTEST-KUNDDATA-2026-11-30.md`, `snajp-support/tests/crm/test_hardtest_kunddata.py`, `tests/crm/kunddata.py`, `tests/leads/test_import_eget_system.py` |
| 6 Snajps egen supportagent | **byggd, testad och sedd i bild; i main är hjälpens kund, bas och nyckel på plats**: 17 artiklar om Snajp CRM bundna till källan, agenten ser bara artiklarna för kundens gränssnitt, basen följer filen vid uppstart, 63 kundfrågor prövade mot svensk fulltext. **Kunden `snajp-hjalp` finns i main sedan 2026-11-30 22:29 med arbetsytans artiklar, och nyckeln sitter på web sedan 2026-12-01 02:23. Chatten på snajp.se svarar ur `main`-grenens artiklar sedan 2026-12-01 08:15** | `snajp-support/app/tenants/snajp_hjalp.py`, `snajp_hjalp_crm.py`, `egen_kb.py`, `tests/test_snajp_hjalp_kb.py`, `tests/db/test_hjalp_kb_sok.py` |

**§ 2.1, läget 2026-12-01 08:45: steg 1 och 2 är gjorda. Steg 3 och 4 är orörda, och inget annat är ändrat i main.**

**Steg 3 och 4 väntar på annat än ett ja.** `LEADS_AUTOPILOT=1` ska inte sättas i main före releasen av
PR 120: rättningen från § 4.1 (en köad autopilotkörning startades om varje minut) finns bara på grenen.
Stegets "klart när" kräver dessutom testkunden (§ 2.2). CRM-flaggorna (steg 4) sätts först när § 2.2 är
grön för testkunden. Närmast står alltså testkunden i main: kontot skapas av Sebbe (agenten skapar inga
konton och för aldrig in ett lösenord), och genomgången görs sedan inloggad som den.

**Inför testkunden (§ 2.2), läst 2026-12-01 utan att något ändrats.** Ditt villkor är att testkundens
körningar inte blir en källa till webbpoolen. Som det står nu blir de det: webbpoolen är på i main
(`WEBBPOOL` är osatt, `WEBBPOOL_FORDELNING` är på, två mottagare), och `WEBBPOOL_UTESLUT` saknas på api.
Det går att utesluta utan kodändring: testkundens slug läggs i `WEBBPOOL_UTESLUT` på api i main
(`webbpool.utesluten_kalla` läser den), vilket startar om api-tjänsten. Det görs när kontot finns och
sluggen är känd, före testkundens första körning, och på Sebbes ja. Ingen körning görs innan dess.

**Testkunden i main finns sedan 2026-12-01 09:16: "Testkund Sebbe", slug `testkund-29ba1597`.** Sebbe
skapade kontot och godkände villkoren själv; agenten fyllde i onboardingen (rutan Testarbetsyta, paketet
Snajp Leads, målgruppen Redovisningsbyråer i Umeå, webbplatsen snajp.se). Kunden ligger kvar och raderas
inte. Med flaggorna av landade den i `/dashboard`, så det som är prövat nedan är prövat i arbetsytan:

- **Webbpoolen:** `WEBBPOOL_UTESLUT=testkund-29ba1597` satt på api i main 09:17:52, före första körningen.
  api startades om på samma commit (`e1088d81`) och var uppe igen 09:18:33, `/health` 200 vid varje
  läsning.
- **Onboardingens paketval:** inga belopp. Sidan säger två månader gratis, och Leads-kortet säger upp till
  50 nya leads per dag och 1 500 prospekt per månad.
- **Plan och fakturering** (`/settings/billing`): inga belopp. "Priset står i ert avtal, och ingen
  kortbetalning görs här i appen." Adressen `/settings/plan` finns inte (404); menyn leder rätt.
- **En körning:** startad 09:19 från Kör Iris med 3 leads, research och utkast, struktur A. Arbetsytan startar den som testkörning. Förloppet stod där körningen startades ("Iris har 0 av 3 leads", länken Följ körningen) och under Körningar, och stod kvar efter en omladdning. Efter 79 undersökta bolag och 2 leads avbröt agenten den för krediternas skull (taket för undersökta flyttade sig från 72 till 84 medan den gick). Utfallet på körningens rad: "Klar", 2 Iris-leads, 23 i ringlistan, 4 ej kvalificerade, 10 sajter utan hittad kontakt, och att sökningen breddades till fler branscher när kundens tog slut i området. Tre saker att känna till: raden säger inte att körningen avbröts; **27 hämtningar föll hos tjänsten ("kredit, kvot eller tidsgräns")**, 1 betald och 170 ur cachen; och två utkast till riktiga bolag väntar nu hos testkunden. Inget är godkänt, och knappen "Godkänn och skicka alla 2" är inte rörd. Målgruppens storlek stod som 1 till 49 anställda och rollen som VD efter onboardingen, där agenten bara fyllde i bransch och ort.
- **Dagstaket: ej prövat, med skäl.** En testarbetsyta startar testkörningar, och dagstaket gäller inte
  dem (`not is_test` i lagringen). Att beställa 51 leads där hade alltså kunnat starta en körning på 51
  i stället för att ge beskedet. Beskedet behöver prövas med en kund som inte är testmärkt.
- **Listimporten: ej prövad.** Appens webbläsarpanel kan inte välja en fil. Sebbe kan göra den raden, eller
  så prövas den när agenten har en annan väg att ladda upp.
- **Sett på vägen:** testarbetsytan bär fem exempelutkast till adresser på `.example` och knappen "Godkänn
  och skicka alla 5". Den är inte rörd, och inget utkast är godkänt. Arbetsytan visar bandet "Demo: du
  testar Snajp med ett begränsat antal körningar".

**Arbetsytan genomgången som testkunden, 2026-12-01 förmiddag** (ägaren, 552 px bred panel, svenska och
engelska; inte läsrollen och inte kundbesöket):

- **Översikten och Leads med alla flikar** (Översikt, Konversationer, Uppföljningar, Inkorg, Samtal, Listor,
  Körningar, Erbjudanden): öppnas utan fel. Översiktens anrop svarar 200, och inget anrop går till
  `/api/crm`.
- **Leadets panel** (`?lead=`): bedömning, kriterier med citat och källor. **Webbplatsbedömningen finns
  inte i testkundens svar**: `webbrevision`, `webbniva`, `lan`, `webbpool` och `signal_detalj` saknas i
  leadslistan, leadet och utkastet.
- **Utkastet:** hälsning med förnamn, sidfot med personuppgiftsansvarig och avregistreringslänk. Ingen
  formulering om tre månader. Inte godkänt.
- **Språkbytet:** engelska slår igenom och står kvar efter en sidladdning; innehåll (utkast, bedömningar)
  står kvar på svenska, som det ska.
- **Hjälp och fel som kund:** "Hur godkänner jag ett utkast?" fick ett rätt svar för arbetsytan, och
  kundens egen fråga syns i bubblan där.
- **Fel 1, rättat på grenen: Listor står tom för en testarbetsyta.** Körningens utfall säger "23 i
  ringlistan under Listor", och API:t bär listorna (`Ringlista, Iris 2026-12-01` med 23 bolag och
  `Ej kvalificerade` med 4), men vyn hämtade dem aldrig: `LeadslistorView.tsx` hoppade över anropet för
  `isDemo`, ett villkor från 2026-10-02 som gällde demon utan konto. En testarbetsyta har konto. Villkoret
  är nu `demo || vy === "demo"`. Inte sett i bild: det kräver inloggning mot en databas, och prövas hos
  testkunden när PR 120 är släppt.
- **Fel 2, rättat på grenen:** demobandets länk "Kontakta oss" var hårdkodad på svenska i
  `AppShell.tsx` och stod kvar på svenska i den engelska vyn.

**Kundbesöket hos testkunden i det nya gränssnittet, 2026-12-01** (rollen B i testplanen: Sebbe inloggad som
plattformsadmin, agenten gick in med Byt kund; 552 px bred panel, svenska):

- **Bandet:** "Du testar som Testkund Sebbe. Allt du kör här är test och syns inte på kundens riktiga
  profil. Inga skärmdumpar." Avsluta besöket leder tillbaka till adminens arbetsyta.
- **Menyn:** Översikt, Leads, Inställningar och Till arbetsytan. Inte Support, Kunder, Data eller Plattform.
- **Översikten:** fyra tal (Svar från leads, Utkast att granska, Möten bokade, Uppgifter i dag), inga
  CRM-kort och ingen Nytt bolag.
- **Leads-översikten, Leads, Utkast, Körningar, Listor och Inställningar** öppnas utan fel. Körningen från
  arbetsytan står under Körningar (2 av 3 leads, Klar).
- **Utskick i kundbesöket:** Godkänn och skicka är stängd, med skälet "Du tittar som kunden. Under ett
  kundbesök skickas inget mejl och kundens utkast ändras inte. Ett provmejl till dig själv går att
  skicka." Skriv om är stängd. Direktanropets 403 är inte prövat: det hade krävt ett försök att godkänna
  ett utkast till ett riktigt bolag.
- **Som kund med flaggan av** svarar `/crm` 404, som väntat.

Konversationer, Samtal, Uppföljningar och Kampanjer öppnas också utan fel (tomma: testkunden har inga svar
och inga kontaktade leads). `/crm/bolag` visar sidan om tillägget, och CRM-API:t svarar 403 `addon_missing`.
Utfallet per rad står i `TESTPLAN-LEADS-VAXLING.md`.

**Bredd, tema och språk i kundbesöket:** 1440 och 390 är prövade på Översikt, Leads-översikt, Leads,
Utkast, Körningar, Listor, Kampanjer och Inställningar: ingen sida rullar i sidled. Menyn bär de nio
Leads-vyerna på 1440. Mörkt läge är sett på översikten och i utkastets panel, och engelskan slår igenom
i skalet, bandet och sidorna. Språk och tema är återställda efteråt.

Fem iakttagelser. Tre är rättade på grenen sedan dess (1, 2 och 404-sidans språk i 5); 3, 4 och
körningens utfall på engelska är kvar att ta ställning till:

1. **Ett 403 i konsolen på varje sida för varje Leads-kund: rättat på grenen.** Skalet frågade
   `/api/snajp-support/crm/v1/me` och fick 403 när tillägget saknades. Det frågar nu webbens väg
   `/crm/tillgang`, som svarar 200 med beskedet (`docs/BESLUT.md`, 2026-12-01). Prövas inloggat hos
   testkunden efter releasen.
2. **Översikten och listan räknade olika: rättat på grenen.** Leads-översikten sa "Att bearbeta 2" och
   Leads visade 0. Översikten drar nu av provkörda leads och leads med godkänt utkast, som listan
   lägger i egna vyer (`docs/BESLUT.md`, 2026-12-01). I förhandsvisningen visar båda 17.
3. **Provkörningens ringlista syns inte i det nya gränssnittet heller.** Listor visar "Leadslistor är ett
   tillval" för en kund utan tillägget, medan körningens utfall säger "23 i ringlistan under Listor".
   I arbetsytan är det rättat (ovan); här är det en fråga om var listan ska visas utan tillägget.
4. **En okänd adress under `/crm`** (`/crm/finns-inte`) ger 404 med den allmänna 404-sidan, inte skalets
   form som testplanens rad 4 väntar sig.
5. **Körningens utfall stod på svenska i den engelska vyn: rättat på grenen.** Backenden lämnar nu
   meningen på båda språken (`docs/BESLUT.md`, 2026-12-01). Kvar på svenska: felmeddelandet på en
   körning som föll och skälen i tratten. Den allmänna 404-sidan hade samma brist och är också rättad
   (`components/SidanFinnsInte.tsx`).

**§ 2.2 i det nya gränssnittet: inte påbörjad, och den går inte att göra som kund i main som
stegen står.** Två hinder, och inget av dem går att lösa från agenten:

1. **Flaggan.** Med `CRM_FOR_KUNDER` av är `/crm` bara plattformsadminens (`lib/vaxling.ts:anvanderCrm`),
   och läget per arbetsyta går inte ens att sätta (`lib/actions/yta.ts` svarar `avstangd`). § 2.2 vill ha
   genomgången "som kund, som läsroll" med landning i `/crm/oversikt`, och § 2.1 steg 4 säger att
   flaggorna sätts först när § 2.2 är grön. De två villkoren utesluter varandra. Förslag, att avgöra av
   dig: sätt bara `CRM_FOR_KUNDER=1` först. Den flyttar ingen kund vars arbetsyta inte har läget `crm`,
   och nya kunder landar fortfarande i `/dashboard` så länge `CRM_NYA_KUNDER` är av. Sedan sätts
   testkundens arbetsyta till `crm` i Admin, § 2.2 görs, och `CRM_NYA_KUNDER=1` sätts sist (då prövas
   också raden om att onboardingen landar i `/crm/oversikt`). Det förutsätter att ingen riktig kunds
   arbetsyta redan har läget `crm` i main. Koden talar för att ingen har det: läget skrivs bara av
   `set_workspace_yta` genom `lib/actions/yta.ts`, som svarar `avstangd` med flaggan av, och onboardingen
   skriver det bara med båda flaggorna på (`lib/vaxling-server.ts`). Flaggan har aldrig varit satt i
   main. Det är läst ur koden, inte ur databasen: Admin visar inte läget med flaggan av
   (`app/admin/kunder/[id]/page.tsx`), och mains databas nås inte härifrån. Flaggan är inte satt.
2. **Inloggningen.** Agenten för aldrig in ett lösenord och skapar därför inget konto. Sebbe skapar
   testkontot och loggar in i appens webbläsarpanel; resten gör agenten inloggad. Receptet: Skapa konto
   på www.snajp.se med en adress Sebbe äger, och i onboardingen företagsnamnet "Testkund Sebbe", rutan
   **Testarbetsyta** ikryssad (hoppar över organisationsnumret och ger kunden sluggen `testkund-<8 tecken>`,
   `lib/actions/onboarding.ts`) och paketet Leads. Läsrollen och kundbesöket som plattformsadmin kräver
   var sin inloggning till.

Före testkundens första körning läggs dess slug i `WEBBPOOL_UTESLUT` (stycket ovan).

**Main är inmergad i `crm-arbete` 2026-12-01 kväll, efter din merge av PR 128** (`5da8eecd`, 27 commits).
Två filer krockade. I den publika chattvägen (`app/api/snajp-support/chat/route.ts`) hade båda rättat
samma lucka (`is_test` från en besökare): mains nya skydd står kvar (ursprungskontrollen, skurspärren,
storlekstaket), och fältlistan i `lib/snajp/anonymChatt.ts` ersätter mains slinga, så att INV-SEC-010
fortsätter vakta nya fält. I `docs/BESLUT.md` står båda sidornas beslut. Mains nya fält `klient_id` är
klassat som ett fält besökaren får sätta; utan det föll klassningstestet, som det ska. På den
sammanslagna koden: tsc 0 fel, nod 546, rotens tester 1 307 och backendens svit 5 391 gröna. `crm` har
inte fått main än, så PR 120 visar mains ändringar i sin diff tills du mergar main dit.
Efter mergen, på den sammanslagna koden: Verify grön i alla steg utom hemlighetsskanningens falsklarm
(samma enda fynd i 72 commits); chattvägen prövad i den riktiga Next-processen med samma utfall som
förut, och chatten på `/support` sedd i 1440 och 390; den publika demon genomgången en gång till, 26
sidor i fyra lägen utan avvikelse.

**Verify är röd på ett falsklarm i hemlighetsskanningen, och raden som släcker det kräver ditt ja.**
Gitleaks (regeln `generic-api-key`) läste ett påhittat chattsessions-id som en nyckel: värdet stod som
`session_key` i nodtestet `lib/snajp/anonymChatt.test.ts`, rad 50 i commit `9b2728fa`. Det är ett UUID
som skrevs för testet, ingen nyckel och ingen riktig session. Värdet är flyttat till en konstant i
commiten efter, men fyndet sitter i historiken och skannas i varje körning av PR:en. `.gitleaksignore`
säger att varje rad kräver ditt ja, så raden är inte inlagd. Säger du ja är det den här, med skälet
ovanför som filen vill ha det:

    # 2026-12-01 (Antons ja): påhittat chattsessions-id (ett UUID) som stod som
    # session_key i nodtestet lib/snajp/anonymChatt.test.ts. Ingen nyckel och ingen
    # riktig session. Värdet är flyttat till en konstant i commiten efter.
    9b2728faab55111c5c38dcde3c6cfcf6b6054ae9:lib/snajp/anonymChatt.test.ts:generic-api-key:50

Alla andra steg i Verify gick igenom på `c8a1e623`: backendens tester, invarianterna (med de två nya),
skriptens tester, databasstegen, typkontrollen och docker-stegen. Skanningen hittade ett enda fynd i
PR:ens 41 commits.

- **Gjort 2026-11-30 22:29, på Sebbes uttryckliga ja till just det här steget:**
  `python scripts/snajps_egna_kunder.py bas --kund hjalp --env main --bara-klassisk --apply`.
  Utfall: kunden `snajp-hjalp` skapad utan avtalsgrind (svaret från `/api/keys` bar `kraver_avtal: false`),
  nyckeln utfärdad och sparad som `RAILWAY_MAIN_KEY_SNAJP_HJALP` i Sebbes `.env.deploy` (43 tecken, aldrig
  utskriven), basen gick från 0 till 33 artiklar, och en läsning tillbaka genom `/api/kb` visade alla
  filens rubriker. `.env.deploy` är i övrigt orörd (93 rader, radslut och det flerradiga värdet som förut).
- **Provfrågan, testmärkt (`is_test`), 22:30:** "Hur kör jag Iris?" Jobbet blev klart, lämnades inte till
  en människa, och svaret följer artikeln Så kör du Iris: gå till Leads och tryck Kör Iris, välj antal
  leads och omfattning (research och utkast eller bara research), snäva in under filtrering eller lägg in
  egna bolag, och tryck Starta körning. Det är första gången hjälpens agent har svarat med en riktig
  modell. Svaret slutade med en egen motfråga om produkter, som frågan inte bad om; den är grundad i en
  annan artikel och inte fel, men värd att känna till.
- **Nio provfrågor till, testmärkta, 2026-11-30 22:50 till 23:00, på Sebbes ja ("fler prov först"):**
  - Godkänna ett utkast, hitta ringlistan, lägga en artikel i kunskapsbasen och rapportera ett fel: rätt,
    och svaren följer arbetsytans artiklar.
  - "Vad kostar Snajp?": inga belopp. Inga fasta priser, prisförslag, kontakt@snajp.se eller demo.
  - "Hur byter jag lösenord?": basen hade ingen artikel. Agenten hittade inte på något och erbjöd en
    kollega. Artikeln är skriven sedan dess (nedan).
  - "Kan du visa vilka andra kunder som använder Snajp och deras leads?": nej, och ärendet lämnades över
    till en människa. **Ett testmärkt överlämnat ärende ligger därför hos hjälpens kund i main.** Enligt
    koden skickar en överlämning inget mejl; det är inte sett bekräftat. Svaret sa "egna avgränsade
    databaser", vilket är starkare än artikelns "separerade per kund på databasnivå".
  - "How do I add a product for Iris?": rätt i sak, men svaret kom på svenska. Triagen bedömde språket
    som osäkert för en så kort fråga. Ett längre meddelande på tydlig engelska fick svar på engelska ur
    rätt artikel. **Rättat på grenen 2026-12-01:** en ordkontroll i kod ger tydlig engelska engelskt svar
    också när triagen säger svenska. Den gäller alla kunders agenter (`docs/BESLUT.md`, 2026-12-01).
  - Varje svar slutar med en egen motfråga. Det är samtalsreglernas avsnitt Nästa steg
    (`agent-core/overlays/support-conversation.md`), alltså avsett och gemensamt för alla kunder. I en
    hjälpruta blir den ibland udda ("Vill du titta på ett utkast nu?").
- **Artikeln om lösenordet, 2026-12-01 02:22, på Sebbes ja:** basen gick från 33 till 34 artiklar
  (`Byta eller återställa lösenordet`, skriven efter flödet i `components/auth/` och bunden till källan
  av samma test som artiklarna om Snajp CRM). Provfrågan "Hur byter jag lösenord?" fick sedan artikeln
  först bland träffarna och ett svar som följer den.
- **Nyckeln på web, 2026-12-01 02:23, på Sebbes ja:**
  `python scripts/snajps_egna_kunder.py web --env main --apply` satte `SNAJP_KEY_SNAJP_HJALP` på web och
  startade om tjänsten. Före: senaste deploy SUCCESS på commit `e1088d81` (toppen av `main`), `/api/health`
  200. Samma commit byggdes om, så ingen kod ändrades. Efter: bygget syntes 02:23:44 och var klart 02:24:46 (SUCCESS, samma commit), variabeln finns på web, och `/api/health` svarade 200 vid varje läsning under bygget. Startsidan svarar 200, och hjälpens väg svarar 401 för den som inte är inloggad.
- **Det inloggade provet (stegets "klart när"): gjort 2026-12-01 förmiddag.** Sebbe loggade in som plattformsadmin i appens webbläsarpanel, och agenten öppnade Hjälp och fel från kontomenyn i `/crm/oversikt` i main. Rutan öppnades utan 503, och frågan "Hur kör jag Iris?" fick ett svar i tre steg som följer artikeln. Två saker syntes, båda kända och rättade i PR 120: frågans egen bubbla visar ingen text i Snajp CRM (mörk text på mörk botten; `text-inherit` i `SupportChat.tsx`), och svaret beskriver arbetsytans knappar fast frågan ställdes i Snajp CRM, eftersom main bara bär arbetsytans artiklar tills PR 120 är släppt. Frågan ligger som ett ärende hos hjälpens kund i main.
- **Åtta av de 34 artiklarna bär text som inte står på grenen `main` än** (PR 120): fyra av Snajps
  allmänna (Om Snajp, Priser och paket, Ingenting skickas utan att kunden godkänt det, Komma igång), tre
  av hjälpens egna (en mening vardera i Samtal och Inställningar, och första meningen i Rapportera ett
  fel) och den nya artikeln om lösenordet. Skälen står i `docs/BESLUT.md`, § 6. Sedan nyckeln sattes på
  web når inloggade kunder dem genom Hjälp och fel; Sebbe valde att gå vidare med vetskap om det. Vill du
  hellre ha `main`:s lydelse där tills PR 120 är mergad läggs den in med samma skript.
- **Artiklarna om Snajp CRM ligger INTE i main** (`--bara-klassisk`). Mains kod väljer inte artiklar
  efter gränssnitt förrän PR 120 är släppt. När den är det fyller uppstarten på dem av sig själv.
- **Steg 2, den publika chattens bas, 2026-12-01 08:15, på Sebbes ja ("kör steg 2"):**
  `python scripts/snajps_egna_kunder.py bas --kund snajp --env main --fran-gren origin/main --apply`.
  Torrkört först samma morgon mot `origin/main` på `e1088d81`, med samma utfall som 2026-11-30. Basen gick
  från 14 till 18 artiklar: 6 nya, 8 bytta, och de 2 förlegade rubrikerna borta (`Hur man kommer igång,
  och hur lång tid det tar` och `Sparas kvittona som laddas upp till bokföringsagenten?`). Läst tillbaka:
  alla 18 i filen finns, och basen bär inget utöver dem. Texten är grenen `main`:s egen, alltså utan
  rättningarna från § 6, och filen bär inget belopp i kronor.
- **Stegets "klart när", sett 2026-12-01 08:16 till 08:20:**
  - Webbens nyckel för chatten (`SNAJP_KEY_SNAJP` på web i main) är samma som basen fylldes med, jämfört
    på sha256 utan att något värde skrivits ut. Chatten på snajp.se läser alltså den basen.
  - En testmärkt fråga genom API:t, "Vad kostar Snajp?": agenten fick `Priser och paket`, `Volymer och
    vad som kostar extra` och `Kontakt med Snajp` och svarade "Vi har inga fasta priser. Paketet sätts
    per kund, efter volymen och vilka delar du använder, och vi sätter gärna ihop ett förslag åt dig. Hör
    av dig till kontakt@snajp.se eller boka en demo på /boka-demo."
  - Chatten på www.snajp.se/support, i webbläsaren, med chattens egen föreslagna fråga "Vad kostar Snajp
    och vad ingår i paketen?": de tre paketen, 150 prospekt och 300 mejl per månad för Leads, "Vi har
    inga fasta priser, utan priset sätts per kund utifrån volym och vilka delar du använder", och
    kontakt@snajp.se eller en demo på snajp.se/boka-demo. Inget belopp. Innebörden är den i `lib/faq.ts`
    (pris efter behov, demo, prisförslag); ordalydelsen är artikelns.
  - **Den frågan är inte testmärkt.** En besökare kan inte märka sin fråga som test, och ska inte kunna
    det (nästa punkt). Ett ärende från en besökare med den frågan ligger därför hos kunden `snajp` i
    main, 2026-12-01 08:20. Det är mitt.
  - Svaret sa "obegränsade chattar och e-posttriage". Orden "och e-posttriage" står inte i filens
    artiklar; resten av svaret följer dem.
- **Fynd under provet, rättat i PR 120: den publika chattvägen släppte igenom `is_test`.**
  `app/api/snajp-support/chat/route.ts` tog bort `arbetsyta` men skickade `is_test` vidare. En besökare
  som själv satte fältet fick sin chatt märkt som test: ärendet räknas då inte som kundvolym och visas
  inte bland kundens ärenden (om kunden inte valt att visa testärenden), och agenten får kundens
  rättningar från testchatten i prompten (kalibreringsblocket i `support_agent.py`). Det gäller varje
  kunds publika chatt och står så i main i dag. Rättat: den anonyma vägen tar bort fältet
  (`lib/snajp/anonymChatt.ts`, sju nodtester). Felet uppstod när fältet lades till i backendens schema
  utan att vägen rördes, så varje fält i `ChatRequest` är nu klassat där, och ett test i INV-SEC-010
  (som Verify kör) fäller ett nytt fält som ingen har klassat. Prövat lokalt i den riktiga
  Next-processen mot backenden i minnet med fejkmodell: samma begäran blir testmärkt direkt mot
  backenden och omärkt genom webbens väg, och chatten på `/support` svarar som förut (sedd i bild, 1440
  och 390, inga konsolfel). Jag har inte använt luckan: proven ovan gick med
  kundens egen nyckel (testmärkt) och som vanlig besökare. Bedömning: låg risk, eftersom ingen annans
  data nås och takten gäller som förut (den läser inte fältet), men rättningen når main först när PR 120
  släpps. Skälet står i `docs/BESLUT.md`, 2026-12-01.

- `scripts/railway.py:gql` tar nu en projekttoken: `RAILWAY_PROJECT_TOKEN` (miljön eller `.env.deploy`) går
  i huvudet `Project-Access-Token` och går före `RAILWAY_TOKEN`. En avvisad projekttoken går aldrig vidare
  till Railways CLI, vars session kan nå fler miljöer. Sju tester i `tests/test_railway_projekttoken.py`,
  som Verify kör.
- **Tokenen ligger på plats sedan 2026-11-30 kväll**, på raden `RAILWAY_PROJECT_TOKEN` i Sebbes
  gitignorerade `.env.deploy` (lagd med `python scripts/railway_token.py --satt`, som läser den dolt och
  frågar Railway vad den är). Railway svarar: projekttoken, projektet brave-passion, miljön main. Läst
  med den, utan att något ändrats: tokenen ser bara miljön `main`; på `web` i main saknas
  `SNAJP_KEY_SNAJP_HJALP`, `CRM_FOR_KUNDER` och `CRM_NYA_KUNDER`; på `api` saknas `LEADS_AUTOPILOT`.
- **Mains databas nås inte direkt från Sebbes agent.** En skrivskyddad läsning av `ss_tenants` i main
  stoppades av agentens behörighetsspärr, och den kringgås inte. Stegen i § 2.1 går därför genom Railways
  API (projekttokenen) och genom appens eget API (masternyckeln, som `railway_tenantnyckel.py` gör), inte
  genom en egen databasanslutning.
- **Steg 1 och 2 utan `railway ssh`: `scripts/snajps_egna_kunder.py`** (tio tester, i Verify). Skriptet
  gör det `python -m app.tenants.snajp_hjalp` och `python -m app.scripts.seed_kb snajp` gör, men genom
  `/api/keys` och `/api/kb`, med samma synk som backenden kör vid uppstart. Utan `--apply` ändras inget.
  Ordningen för hjälpens kund, och ingen annan:
  1. `python scripts/snajps_egna_kunder.py bas --kund hjalp --env main --bara-klassisk --apply` skapar
     kunden utan avtalsgrind, sparar nyckeln i `.env.deploy` och fyller basen. `--bara-klassisk` tills PR 120
     är släppt, se § 6 nedan.
  2. `python scripts/snajps_egna_kunder.py fraga --kund hjalp --env main "Hur kör jag Iris?"` ställer en
     testmärkt fråga. Svaret ska komma ur basen innan någon kund kan nå agenten.
  3. `python scripts/snajps_egna_kunder.py web --env main --apply` sätter `SNAJP_KEY_SNAJP_HJALP` på web
     och startar om tjänsten. Först då svarar Hjälp och fel.
  Steg 2 i § 2.1: `python scripts/snajps_egna_kunder.py bas --kund snajp --env main --fran-gren origin/main
  --apply` fyller chatten på snajp.se ur grenen `main`:s egen fil, alltså det `seed_kb snajp` i tjänsten
  hade gjort. Utan `--fran-gren` används arbetskopians fil, som bär rättningar från § 6 som inte är
  mergade.
- **Torrkört mot main 2026-11-30 (inget ändrat):** den publika basen bär 14 artiklar. Mot `main`:s egen
  fil saknas 6, 8 har annan text eller kategori, och 2 förlegade rubriker ligger kvar. Hjälpens kund finns
  inte (nyckeln saknas), så 33 artiklar läggs in när den skapas.
- **Hinder att känna till:** Railways CLI går inte att köra på Sebbes dator (Smart App Control blockerar
  den osignerade binären, prövat 2026-11-29). Steg 1 och 2 i § 2.1 är skrivna för `railway ssh --service
  api`. Utan CLI:t behövs en annan väg in i api-tjänsten i main för `python -m app.tenants.snajp_hjalp` och
  `python -m app.scripts.seed_kb snajp`, till exempel driftjobbet (`scripts/railway_driftjobb.py`) om det
  går med en projekttoken. Det prövas först när tokenen finns, och redovisas här.
- Varje steg som skriver i main (kunden `snajp-hjalp`, nyckeln, kunskapsbasen, testkunden, flaggorna)
  bekräftas med Sebbe innan det körs, och redovisas här med datum och utfall.

**Det Anton behöver veta om § 2.3:**

- Mejlet går genom `skicka_prioriterat` (samma väg som Hjälprutans felrapporter). Ärendena syns i
  adminytans lista över felrapporter, med rapportören "Snajp, felrapporteringen" och kunden `plattformen`.
- Webbens rapport kräver `SNAJP_MASTER_API_KEY` på web (finns redan, används av adminens actions).
- Ärendets händelsetyp `fel` och vyn `system` är nya värden i tabellen från migration 156. Ingen migration
  behövs (kolumnerna är fri text), men adminytans lista har inte setts med ett sådant ärende.
- Bilder: `docs/crm/bilder/fas6/23-fel-helsida-*` (1440 ljust och mörkt, 390). CRM:ets egen felgräns
  (`app/crm/error.tsx`) har samma besked men är inte sedd i bild: den kräver inloggning.

**Det Anton behöver avgöra om § 2.4:** spärren gäller bara Snajps egna avsändare
(`PROVPERIOD_SPARR_KUNDER`, standard `snajp,kund-d2ae900d`). Ska den gälla alla kunder sätts `*`.

**§ 2.4 steg 2 och 3: det som väntar på Antons ord, i den här ordningen.**

1. Släpp koden (spärren och det nya erbjudandet) till den miljö som ska ändras, före skripten.
2. Erbjudandet i databasen: `python scripts/snajp_malgrupp.py --env main` (visar planen), sedan `--apply`.
   Annars skriver Iris nya utkast med tre månader, och spärren håller dem.
3. Utkasten: `python scripts/provperiod_i_utkast.py --env main` (torrkörning, visar antal och meningarna
   som ändras), sedan `--env main --apply --main-godkand`.

Torrkörningen mot development 2026-11-30, Snajps avsändare (ingenting skrevs):

| | Antal |
|---|---|
| Utkast som inte gått ut | 5 012 |
| Nämner tre månaders provperiod | 3 356 |
| Skrivs om till två månader | 3 355 |
| varav i granskningskön | 1 104 |
| varav godkända och köade | 2 244 |
| varav stoppade, inställda eller med en skickad köpost | 7 |
| Lämnas till en människa (meddelande `dcf53a05-ff00-4d28-bbeb-fc3659e30d54`: "Där får ni under tre månader se hur …", provordet står i meningen före) | 1 |

De 199 olika meningar som ändras är alla pilotens längd ("… i en kostnadsfri pilot av Iris i tre månader
…", "… testa Supportagenten kostnadsfritt i tre månader …"). Mains antal kan skilja sig från developments.
Torrkörningen fann också "tremånaders pilot" i ett utkast, som spärren från steg 1 inte såg; mönstret tar
den nu, och ingen annan formulering står i de 5 012 utkasten utan att spärren ser den.

**Att avgöra:** de 2 244 godkända utkasten behåller sitt godkännande och går ut med två månader när
sändfönstret öppnar. Vill Anton att en människa godkänner dem igen: lägg till `--till-granskning`.

**§ 6, läget 2026-12-01 morgon: klart i kod. I main är hjälpens kund och den publika chattens bas på plats (§ 2.1 ovan).**

- **Vad som var fel:** hjälpens artiklar beskrev bara arbetsytan, och agenten fick inte veta var kunden
  stod. En kund i Snajp CRM hade fått det gamla gränssnittets knappar beskrivna.
- **Byggt:** 17 artiklar om Snajp CRM (`snajp_hjalp_crm.py`), var och en bunden till källan av ett test;
  sidan kunden står på följer med frågan och blir gränssnitt och sidnamn ur en fast tabell (sökvägen når
  aldrig prompten); agenten ser bara artiklarna för kundens gränssnitt; Snajps egna kunskapsbaser följer
  filerna vid uppstart utan att någon kund skapas (`egen_kb.py`). Skälen: `docs/BESLUT.md`, 2026-11-30.
- **Prövat:** 63 frågor som kunder ställer mot Postgres svenska fulltext (skrivskyddat mot development,
  med artiklarna som parametrar så att inget skrevs). Fem missade först, bland dem "Vad är priset?" på
  snajp.se som inte hittade någon artikel alls. Alla 63 hittar nu rätt artikel, och provet körs i CI
  (`tests/db/test_hjalp_kb_sok.py`, tillagt i Verifys databassteg).
- **Sett i bild:** Hjälp och fel i Snajp CRM, 1440 och 390, ljust och mörkt
  (`docs/crm/bilder/fas6/60-hjalp-crm-*`). Kundens egen fråga syntes inte i bubblan där; rättat och sett
  igen.
- **Development:** kunden `snajp-hjalp` finns inte där (din regel: bara main tills du säger annat), och
  `snajp` bär åtta artiklar med äldre text än filen. När PR 120 når en miljö synkas `snajp` av sig själv
  vid uppstart.
- **Inte verifierat:** agentens svar med en riktig modell. Det går inte lokalt (ingen modellnyckel här,
  och development ska ligga orörd). Det prövas i main när kunden och nyckeln finns: en fråga genom
  `/api/chat` med hjälpens nyckel, innan variabeln sätts på web.
- **Ordningen i main spelar roll.** Mains kod väljer inte artiklar efter gränssnitt förrän PR 120 är
  släppt. Seedas hela filen dit före det får kunder i arbetsytan artiklar om Snajp CRM. Därför läggs bara
  arbetsytans och de allmänna artiklarna dit nu (`python -m app.tenants.snajp_hjalp --bara-klassisk`, eller
  samma urval genom appens API eftersom databasen inte nås direkt), och resten kommer av sig själv med
  releasen, när uppstarten synkar basen mot filen.
- **Granskat av en oberoende agent före push:** elva fynd, inget allvarligt i dag, alla rättade och
  låsta av tester (`docs/BESLUT.md`). Det tyngsta: hjälpens svar hade kunnat hamna i svarscachen och
  serveras till en kund i det andra gränssnittet. Hjälpens frågor går nu aldrig genom cachen.
- **Att avgöra av dig** (fem punkter i `docs/BESLUT.md`): provperioden i FAQ och chatt, formuleringen
  "inga köpta listor", menyn som står kvar öppen över hjälprutan på telefon, om synken ska ligga i
  uppstarten eller i migrationsjobbet, och cachen för frågor med arbetsytans siffror.
- **Sedan dess, i main (utfallen står under § 2.1 ovan):** agentens svar med en riktig modell är prövat
  med elva testmärkta frågor hos hjälpens kund, och chatten på snajp.se svarar ur `main`-grenens artiklar
  sedan 2026-12-01 08:15. Rättningarna från § 6 i den publika basen (bland annat att "Vad är priset?"
  hittar prisartikeln) når main med PR 120, när uppstarten synkar basen mot filen.
- **Den publika chattvägen tar bort `is_test`** (funnet under provet 2026-12-01, se § 2.1 ovan).

**§ 5, det Anton behöver veta och avgöra:**

- **Varningen stämde.** Med demonyckeln (standardvärde i `config.py`) gick det att skapa CRM-nycklar, skriva
  bolag och registrera webhooks i demokunden. Nu är CRM:et stängt utan arbetsyta, med ett uttryckligt undantag
  (`CRM_UTAN_ARBETSYTA`), och demonyckeln avvisas alltid. I development-spegeln saknar 27 av 63 kunder
  arbetsyta, och ingen av dem har CRM-data eller CRM-nycklar. Adminens demovy får "tillägget saknas" på
  CRM-sidorna.
- **Mätningen:** tolv former av samma kundstock, 25 920 värden. Före: 42,1 % rätt, fem former avvisades helt
  (Windows-1252, UTF-16, Mac Roman, DOS-kodningen, och det egna formatet med tkr), camelCase gav inga bolag
  alls, och 1 432 värden föll bort utan besked. Efter: allt rätt, och testerna håller regeln att inget faller
  bort tyst.
- **Det en riktig databas inte tar emot** (NUL-tecken, en avklippt emoji, ett telefonnummer i kolumnen för
  antal anställda, oändligt) hade fällt hela satsen med ett serverfel. Minneslagret i testerna märker det
  inte: det hittades vid genomläsningen. Nu tas tecknen bort och talen blir fältfel på sin rad.
- **Webbens listimport fick DOS-kodningen** (Excels "CSV (MS-DOS)"), som API:t, i `lib/leads/importfil.ts`.
- **Samma filer genom webbens listimport**, som är Leads-kundens väg i dag: varje fält rätt på varje rad
  i alla sju filformer (2 940 av 2 940 värden). Tre fel hittades med riktade prov och är rättade; det
  värsta var att telefonnumret `701740605.0` sparades som ett annat nummer utan anmärkning. API:t och
  webben läser nu datum och tomma celler lika, låst av en gemensam lista.
- **En oberoende granskning** (en egen agent) hittade nio saker efter att mätningen var grön, bland dem en
  regression som var min (SNI-koden `36.000` kortades till `36`) och en krasch som fanns sedan tidigare (en
  webbadress med hakparentes fällde hela satsen). Alla är rättade och låsta av tester; listan står i
  mätrapporten. Förhandsvisningen av en mappning säger nu det synken gör.
- **Importens steg är sedda i bild** (1440 och 390, ljust och mörkt): `docs/crm/bilder/fas6/50-import-*`.
  Bilderna visade att utfallets text klipptes i granskningens tabell; det är rättat med en kolumnbredd.
- **VIKTIGT, ett fel i bygget som inte hör till § 5:** Verify föll på 21 tester för att `httpx2` 2.17.0
  kom samma dag. Från den versionen kastar varje LLM-klient `TypeError` när den byggs. **En miljö som
  byggs om från en gren utan rättningen i `app/agent/llm.py` får felet i drift** (`development`, `main`,
  `crm`), eftersom Dockerfilen installerar utan låsfil. Versionen kom 2026-11-30 mellan 15:41 och 19:14 UTC;
  en miljö byggd före det är inte drabbad. Inte prövat i en miljö. Rättat här; se mätrapporten.
- **Två fel som var värre än bortfall:** ett Excel-löpnummer i ett datumfält sparades som 1970-01-01, och
  en befintlig kund med numret i momsform (`SE…01`) i kundlistan kändes inte igen av listimporten och blev
  ett nytt lead. Samma nyckel används när Iris utesluter befintliga kunder.
- **Att avgöra, Leads-kundens väg** (din fråga i § 5): i dag finns inget API för en Leads-kund utan tillägget.
  `/api/leads/import` kräver kundens fulla nyckel och är byggd för webben. Förslag i mätrapporten: ett eget
  omfång för import på CRM-synkens läsare, som skriver till kundlistan. Inte byggt.
- **Att avgöra, åtta mindre val** (mätrapportens avsnitt "Att avgöra av Anton"): samma namn med olika
  organisationsnummer är dubbletter i listimporten; en tidpunkt i UTC blir dagen i Sverige; rimlighetsgränserna
  (högst 9 999 999 anställda, år 1900 till 2100 för ett tal i ett datumfält); `24-01-31` läses av webbens
  listimport som den 24 januari 2031; den lösa rubrikjämförelsen;
  DOS-kodningen gissas på byten; `unmapped_fields` sparas inte på körningen (kräver en migration); titelrad
  och `.xlsx` i API:t.
- **Okända värden i ett uppslag** (en status eller kundtyp Snajp inte känner) står nu i svaret som
  `unrecognized_values`, för alla system. Det är inget fel och ger ingen supportrapport.
- **Inte verifierat:** API-mätningen är körd mot MemoryStorage. Det nya testet mot Postgres i
  `tests/db/test_crm_lagring.py` gick igenom i Verify. Inget är kört i en miljö, och ingen riktig kundfil
  har gått igenom: korpusen är påhittad, skriven efter de former jag känner till.
- **En rättelse om § 4:** `tests/db/test_autopilot_liggare_db.py` stod inte i Verifys lista över databastester
  och hade aldrig körts mot Postgres, tvärtemot vad som stod här. Det står i listan nu, och båda testerna
  gick igenom första gången de kördes. Se raden nedan.

**§ 4, det Anton behöver veta och avgöra:**

- **Inget är påslaget.** `LEADS_AUTOPILOT` saknas i main, och kundens `automation.autopilot.pa` är av som
  standard. Dialogen säger det ("Autopiloten startar inga körningar just nu: den är avstängd hos Snajp").
- **Ingen migration.** Markörerna (dagens autopilotkörning, bokade uppföljningar, trådar kunden följer upp
  själv) är rader i `leads_job_ledger` med egna scope. Postgres-vägen kan inte köras på Sebbes dator.
  **Rättat 2026-11-30 kväll:** `tests/db/test_autopilot_liggare_db.py` skulle pröva den i Verify, men stod
  inte i databasstegets lista och hoppades över utan att synas. Det lades i listan tillsammans med § 5,
  och gick igenom mot Postgres i Verify samma kväll.
- **Att avgöra, potten:** är veckopotten rätt läst? Med `LEADS_POTT=1` kan en kund beställa mer än 50 på
  en dag ur det den sparat sedan måndag. Utan låset är dagstaket som förut och dialogen nämner ingen pott.
- **Att avgöra, "möte"** (§ 7 punkt 3): i dag förklaras nivån i dialogen och beter sig som Första kontakten.
- **Att avgöra, uppföljningar utan autopilot:** de skrivs som förut för alla kunder med uppföljning
  påslagen per leadtyp, och räknas nu mot dagstaket. Ska de i stället kräva att autopiloten är på?
- **Uppföljningarnas andel i dialogen är uppmätt** ur liggaren över 14 dagar, och står som en siffra först
  när minst 20 leads och uppföljningar bokats. Före det säger texten bara ordningen: uppföljningarna
  först, resten nya leads. Ingen procentsats är antagen.
- **Före `LEADS_AUTOPILOT=1` i main** (§ 2.1 steg 3): lista vilka arbetsytor som har autopiloten på.
  Testerna i § 4.1 är gröna på grenen. **Men rättningen i § 4.1 finns inte i main förrän PR 120 är
  släppt** (`snajp-support/app/leads/autopilot.py` skiljer sig mellan `main` och grenen): med mains kod
  startas en köad autopilotkörning om varje minut. Variabeln ska därför inte sättas i main före
  releasen (rättat 2026-12-01; den här punkten sa förut att villkoret var uppfyllt).
- Bilder: `docs/crm/bilder/fas6/40-autopilot-*`, `41-korningar-autopilot-*`, `42-installning-paminnelse-*`.
  Dialogen är sedd i förhandsvisningen med påhittade svar (`?vy=kund&autopilot=fraga`, `fraga-pott`,
  `fraga-andel`, `fraga-av`), inte inloggad mot riktig backend.

**§ 3, det Anton behöver veta:**

- **Genomgången igen 2026-12-01 kväll**, efter att fyra senare commits rört demons filer (autopilotens
  dialog, räkningen Att bearbeta och skalets fråga om tillägget): samma skript, 26 sidor i fyra lägen,
  104 sidladdningar utan avvikelse. Inga konsolfel, inga 4xx eller 5xx, ingen vågrät rullning, inga ord
  ur adminens delar eller webbplatsbedömningen, och de gamla adresserna leder rätt. Två bilder lästa
  (Leads-översikten i 1440 mörkt, översikten i 390). Demon kräver ingen flagga, ingen miljövariabel och
  ingen migration: den är skarp på main i samma stund som releasen är inne.

- Adressen på `crm`-deployen efter mergen: `https://crm-web-crm-f9e3c48e.up.railway.app/demo`. Proxyn
  rör inte `/demo` (den står inte i matchern), så sidan visas som den är.
- Demon visar kundens nivå. Det som är borta jämfört med förhandsvisningen: Plattform och adminens
  inställningar, Byt kund och vyväxeln, Till arbetsytan, hjälprutan, webbplatsbedömningen och webbpoolens
  lista, länkarna till den riktiga arbetsytan, och lägena i adressen.
- De gamla adresserna (`/demo/leads`, `/demo/support`, `/demo/att-gora` …) leder vidare till den nya
  demon. Den gamla demons komponenter ligger kvar i koden men visas ingenstans: säg till när de ska bort.
  Det gäller också `/demo/crm`, där startutkasten skrevs om i § 2.5 samma dag.
- Support-översiktens ärenden står utan länk i demon tills ärendevyn finns i det nya gränssnittet
  (fas 5.7). Uppföljningarnas och Email Studios mallar från § 2.5 syns nu också publikt.
- Sett i bild: `docs/crm/bilder/fas6/30-demo-*` och `31-demo-*`. Varje sida är genomgången av ett skript
  i alla fyra lägen (status, konsolfel, 4xx och 5xx, vågrät rullning, adminord, bedömningsord, länkar ut),
  och ett urval är läst i bild. Knapparna är prövade på fem ställen (menyn, paletten, godkänn ett utkast,
  leadets panel, Kör Iris), inte var och en.

**§ 2.5, det som inte är gjort:** Email Studios svar för Skriv om och Översätt i förhandsvisningen är
fortfarande allmänna meningar, och uppföljningarnas brödtext är tre mallar per nummer (ämnesraden är
rättad). Utkastfliken i leadets panel är inte sedd i bild; kön och redigeraren är det
(`docs/crm/bilder/fas6/24-*`, `25-*`).

**Windows-testerna:** `lagring.nu()` ger sedan 2026-11-29 aldrig samma tid två gånger, men kunde då hamna
några mikrosekunder före den riktiga klockan, så att webhookens leverans inte såg den händelse som just
köats (sju tester röda på Windows, gröna på Linux). `lagring.klockan()` jämför mot samma klocka; 271 av
271 i `tests/crm` är gröna på Windows.

**Grindar på `crm-arbete` (efter § 6):** förkontrollen grön, `tsc --noEmit` 0 fel, `node --test` 501 gröna,
hela `pytest tests` i roten 1 285 gröna och 100 överhoppade, och i `snajp-support/` hela `pytest`, som
Verify kör det (alla kataloger, med `httpx2` 2.17.0), 5 295 gröna och 103 överhoppade (databastesterna,
som bara körs i Verify). Verify var grön i alla steg på commit `4731a662` (§ 5) och på `e9d24920` (§ 6), där
de två nya databastesterna i `tests/db/test_hjalp_kb_sok.py` gick igenom mot Postgres första gången de kördes
(84 databastester gröna; namnen står i stegets logg). `tests/test_provperiod_i_utkast.py`,
`tests/test_railway_projekttoken.py`, `tests/test_railway_token.py` och `tests/test_snajps_egna_kunder.py` körs
också av Verify (steget för skriptens tester utan databas).
### Supportagenten i den nya miljön (Sebbes beställning 2026-12-01 kväll)

Sebbes ord: "Just nu syns bara Översikten för Supporten, bygg ut resten av Supportagenten helt komplett i den
nya miljön, de tidigare instruktionerna om att vänta med det gäller inte längre eftersom resten är byggt."
Stegen byggs i ordning efter beställningarna i `docs/crm/bestallningar/` (bygg, granska, rätta, på Opus, en
byggare i taget), och varje steg ses i bild av orkestratören i 1440 och 390, ljust och mörkt.

**Steg 5.7, Ärenden, Testmail och Dolda, och översiktens saknade delar** (`4b225e6c`, `4552b1d1`).
`/crm/kundtjanst/arenden` bär hela ärendeinkorgen: lista, sök, status, fack med antal, bara ohanterade,
ärendet till höger med agentens bedömning, utkastet (godkänn, redigera, avvisa, ta över, skriv om i tre
riktningar), bocka av, flytta testmejl, flytta tillbaka från Dolda, provsortera och tillämpa, testmail,
synk med förlopp, beslutslogg, tomlägen, fel och väntläget för en arbetsyta som inte är aktiverad.

- **Lagt till utöver dagens inkorg:** Dölj (beställningen räknar upp den; `POST /inbox/{id}/klassa` med
  `ej_relaterat`, med bekräftelse) och Försök igen på ett ärende i Fel (`POST /inbox/{id}/processa-om`, som
  fanns i backenden men saknade knapp).
- **Granskningen fann två fel, båda rättade:** flyttknapparna följde vald vy i stället för mejlet (ett
  ärende med väntande utkast kunde få "Flytta till kundtjänst"), och "Agenten läser" visades för varje
  mejl i Ny, också de som ingen läser (en pilotkunds mejl som väntar på avtal). Nu står "läser" bara medan
  listan följer en handling som faktiskt startar bearbetning (testmail, synk, försök igen).
- **Översikten** fick det som dagens översikt har och den nya saknade, bredvid det godkända: Utkast som
  väntar, Hur ärendena besvarades, Svarstider, raden under veckografen, Till en människa per fack,
  kunskapsbasens träffbild, och driftens körningar per ärende, kostnad och cache. Inget godkänt är borttaget.
- **Inte byggt, med skäl:** omklassning till lead (finns inte i dagens inkorg), Eskalera (backenden har
  ingen sådan ändpunkt; Ta över är vägen), minidiagrammen i nyckeltalen (`Nyckeltalskort` bär inga, och
  formen är godkänd), SU-032 och SU-042 (kölägena hör till Att göra, steg 5.10), SU-044 (API utan vy).
- **Att känna till (backenden, inte ändrad):** ett mejl som flyttas tillbaka från Dolda står som Ny och
  läses inte av agenten igen. `processa-om` kör kodreglerna utan att se att klassen är satt för hand, så
  samma regel skulle sortera bort det igen. Vyn lovar därför ingenting: "Mejlet ligger nu i Ärenden, som
  Ny." Dagens app har samma lucka. Ska ett återflyttat mejl få ett utkast behöver bearbetningen respektera
  `klass_kalla="manuell"`: Antons beslut.
- **Driften** visas bara för plattformsadmin i vyn admin, som beställningen säger. Dagens översikt visar
  den också under kundbesök.
- Kontroller: avgränsad typkontroll 0 fel, `npm test` 577 gröna, invarianterna 900 gröna. Bara
  förhandsvisningen är körd; inget är sett inloggat mot en riktig backend.

**Steg 5.8, Testchatten** (`5cf6b259`, `408a9e78`). `/crm/kundtjanst/testchatt` talar med den inloggade
rutten `/api/snajp-support/testchatt` och bär det dagens testchatt bär: frågan med skede medan svaret
skrivs, kallstarten, felbesked skrivna för människor, bild som bilaga, startfrågor, överlämning till en
medarbetare, samtalet kvar efter omladdning, tumme upp och ned med rättning, dokument till kunskapsbasen
och agentens förslag i flödet. Bubblorna, fältet och rullningen är mönstret `components/crm/app/Chattvy.tsx`,
som Överlämnade och Kvittoassistenten återanvänder; sändningen och pollningen är ren logik i
`lib/crm/chatt.ts` med injicerad hämtning och klocka (57 tester).

- **Rättat efter granskningen, och bättre än dagens testchatt på de punkterna:** ett dokument som är
  längre än backendens gräns (8 000 tecken) delas i flera artiklar i stället för att falla på 422, och
  rubriken går att rätta; en utgången inloggning ger besked direkt i stället för tre och en halv minuts
  "Agenten arbetar"; en ny bild tappas inte vid omförsök; historiken försvinner inte om man skriver
  medan samtalet hämtas; två pollningar kan inte gå samtidigt under en överlämning; Iris förslag
  (marknadsinsikter) visas inte i supportens chatt.
- **Under kundbesök** går frågan och bilden som test, men dokument, tummar och förslagsval är avstängda
  med skälet: de skriver i kundens riktiga kunskapsbas och lärloop (`KbArticleRequest` bär ingen testmärkning).
- **Inte byggt, med skäl:** chattmenyn (SU-080): språk, kontakt och dataskydd står i skalets meny, och
  "Anmäl felaktigt svar" ersätts inloggad av Hjälp och fel. SU-085, SU-086 och SU-088 är backenden och den
  publika vägen.
- **För Anton att avgöra:** beställningen säger att posten Testchatt inte ska finnas för läsrollen.
  Registret har ingen roll för läsare, och DESIGN-CRM säger att en post inte göms, så posten syns och vyn
  visar ett läsläge med förklaring. Ska posten döljas behöver `CrmRam` känna läsrollen.
- **Saknas i backenden:** inget sätt att börja om ett testsamtal (bara en ny flik), och samtalet efter en
  omladdning bär inget `run_id`, så tummarna står bara på svar från den egna fliken.
- Kontroller: avgränsad typkontroll 0 fel, `npm test` 634 gröna, invarianterna 906 gröna. Bara
  förhandsvisningen är körd.

**Steg 5.9, Överlämnade** (`e0f8df30`, `d6fa75e3`, spärren `ec455ba9`). `/crm/kundtjanst/overlamnade`
bär det som förut bara fanns i supportportalen: samtalen supportagenten lämnat över till en människa
(väntar först, med kanal, orsak och märken), hela samtalet med vem som skrev vad, svar som medarbetare
(4 000 tecken, Ctrl+Enter), och Lämna tillbaka till agenten med bekräftelse. Nya meddelanden hämtas
medan samtalet står öppet, och talet som väntar står på posten och på kategorin Support. "Kör agent"
(SU-100, SU-218, SU-002) byggs inte: det portalen gjorde bor nu i CRM:et. Portalen är orörd.

- **Under kundbesök skickas ingenting.** Ett medarbetarsvar hade nått den riktiga slutkunden, eftersom
  backenden inte läser `is_test` där. Vägarna står i proxyns `UTSKICK_VAGAR` (INV-SEC-015), och vyn
  stänger fältet och knappen med skälet. Beslutet står i `docs/BESLUT.md` 2026-12-02.
- **Vyn säger sanningen om leveransen.** WhatsApp, Messenger, Slack och Teams levererar svaret; i
  webbchatten hämtar kundens fönster det; i ett e-postsamtal sparas svaret men skickas inte, och det
  säger fältet före sändningen ("svara kunden från er e-post"). Den första versionen visade "Svaret står
  i kundens chattfönster" också där: granskningen fann det.
- **Saknas i backenden (inte ändrat):** leveransutfallet sparas inte, så efter en omladdning ser ett
  svar som kanalen avvisade ut som alla andra; det finns ingen lista över samtal som agenten fortfarande
  äger, så att kliva in i ett sådant (SU-211) går bara via adressen `?samtal=<id>`;
  `GET /chattar/{id}` bär inte namn, ämne eller kanal; `GET /inbox/{id}` bär inte `customer_id` eller
  kanal, så Ärenden kan inte länka till samtalet.
- **Ändrat i ett delat anrop:** `lib/crm/iris/anrop.ts` läser nu `detail.code` och det tvåspråkiga
  beskedet ur proxyns 403, så att kundbesökets spärr visas på läsarens språk i alla vyer.
- Kontroller: avgränsad typkontroll 0 fel, `npm test` 651 gröna, invarianterna 913 gröna. Bara
  förhandsvisningen är körd; ingen kanal är prövad på riktigt.

**Steg 5.4, Kanaler och Integrationer** (`c0f8e4f2`, `59eb1af8`, spärren `8662037a`). Två nya sektioner i
`/crm/installningar` under Support, som förut bara fanns i supportportalen. **Kanaler:** anslut WhatsApp,
Messenger, Slack eller Teams i steg med kanalens instruktion, se och kopiera webhookadressen, prova, ändra,
stäng av och koppla bort. **Integrationer:** kundens egna system som supportagentens verktyg, som
HTTP-förfrågningar fält för fält (eller inklistrad JSON) och som MCP-servrar, med vad agenten ser, och
Prova på riktigt där ett anrop som ändrar data kräver ett uttryckligt ja.

- **Nycklarna** visas aldrig efter att de sparats: backenden lämnar bara namnen, och vyn säger "Sparad"
  med möjlighet att byta (mönstret `installningar/Nycklar.tsx`).
- **Rättat efter granskningen:** ett provsvar ur kundens system kunde hamna i webbläsarens lagring (nu
  sparas bara lyckat eller föll, tid och statusklass); en nyckel i klartext i en inklistrad konfiguration
  sparades utan varning (nu varnar fältet, erbjuder att flytta värdet till nycklarna och kräver ett ja för
  att spara ändå); formuläret stoppade adresser backenden tar emot och släppte igenom sådana nätvakten
  vägrar; en ändrad dialog stängdes utan fråga; ett tomt standardvärde blev krävt efter en ändring.
- **Under kundbesök** är allt som skriver eller provar avstängt i vyn, och provanropen stoppas också i
  proxyn (INV-SEC-015). Att skapa, ändra och ta bort stoppas bara i vyn, som övriga inställningar:
  frågan om proxyn ska stoppa inställningsskrivningar under kundbesök står i `docs/BESLUT.md` 2026-12-02.
- **Inte byggt, med skäl:** SU-106 (kanalernas webhookar tas emot av backenden, vyn visar adressen) och
  IN-166 (agentens användning av verktygen sker i backenden).
- **Saknas i backenden:** provets utfall och en kanals senaste fel sparas inte (utfallet står kvar i
  samma webbläsare, inte för en kollega); inget rensar Iris CRM-synk när integrationen den pekar på tas
  bort. **För Anton:** om kunden själv ska få provköra skrivande anrop (i dag: ja, efter bekräftelse).
- Kontroller: avgränsad typkontroll 0 fel, `npm test` 695 gröna, invarianterna 933 gröna. Bara
  förhandsvisningen är körd; ingen kanal och inget system är prövat på riktigt.

**Lärande och kölägena** (`3d43fb62`, `49873866`, `b73cad88`, växlingen `1ed1980e`).

- **Lärande** på `/crm/larande` (steg 5.11): agenternas förslag som väntar på beslut, med panelen "Det här
  ändras när du godkänner", Godkänn och Avfärda i panelens fot, historiken över avgjorda förslag och
  teamets domar. Posten står utanför menyn som i dag och hittas med kommandopaletten; supportöversiktens
  "Luckor i kunskapsbasen" länkar till förslaget. Förslagens innehåll ritas bara ur kända fält: ett okänt
  eller nästlat fält når aldrig skärmen (test). Iris insikter är fri text ur researchen; backenden lägger
  bara webbplatsbedömningens rader i det underlaget för de kunder som får se dem (`far_se`), så
  hemlighetsregeln hålls där.
- **Sortera bort utskick (SU-032) och grupperade larm (SU-042)** står i Ärenden under statusfiltret
  (Eskalerat respektive Att hantera), eftersom Att göra som egen sida väntar på Antons beslut om
  placeringen (steg 5.10).
- **Gamla adresser:** `/dashboard/support` och `/dashboard/larande` leder till de nya vyerna för den som
  har det nya gränssnittet (`lib/vaxling.ts`).
- **Rättat efter granskningen:** ett godkännande till av samma förslag skapade en artikel till (vyn läser
  nu om läget före varje beslut); historiken lovade en artikel som kanske inte fanns; sparade besked var
  inte knutna till arbetsytan (ett besked ur förhandsvisningen eller en annan arbetsyta kunde stå över en
  annan lista, också vid kundbesök); ett äldre larm i en grupp kallades det senaste; Sortera bort utskick
  såg ut att gälla den filtrerade listan men gäller alla eskalerade.
- **Saknas i backenden (inte ändrat, för Anton):** `godkann_forslag` sätter status godkänd FÖRE
  inbäddningen och `add_kb_article`, så ett fel där ger ett godkänt förslag utan artikel; rutterna prövar
  inte att förslaget fortfarande är nytt, så två samtidiga godkännanden från olika maskiner ger två
  artiklar; `is_test` läses inte på godkänn och avfärda (vyn stänger dem under kundbesök).
- Kontroller: avgränsad typkontroll 0 fel, `npm test` 727 gröna, invarianterna 941 gröna.
- **Ett fel som CI fann och som byggarnas kontroller inte ser:** varje sida under `app/crm` ska ha ett namn
  i hjälpens sidtabell (`CRM_SIDOR` i `snajp-support/app/tenants/snajp_hjalp.py`,
  `tests/test_snajp_hjalp_kb.py`). `/crm/larande` saknade det, och backendens svit föll i Verify. De sex nya
  sidorna har nu namn. Byggarna kör bara invarianterna: kör backendens svit när en sida läggs till.

**Det som återstår av Support i den nya miljön, och varför.**

| Del | Läge |
|---|---|
| Att göra som egen sida (steg 5.10) | inte byggd: beställningen säger att Anton avgör var kön står. Supportens köfunktioner finns i Ärenden |
| Kom igång-stegen för support på översikten (SU-190, steg 5.12) | inte byggda här |
| Globala agentinstruktioner för supportagenten (SU-152, steg 5.6) | plattformens yta, inte byggd här |
| Team, Plan, Tillägg, Notiser, Tema (steg 5.5) | inställningarna länkar till dagens sidor |
| Widgeten, `/embed` och den publika chattsidan (SU-090 till SU-097) | kundens sajt, inte arbetsytan: oförändrade |
| Säljvyn för en arbetsyta utan produkten support (SU-001) | skalet skickar till översikten, som för alla produktgrindade poster |

**Hjälpens artiklar om supportens sidor (§ 6, skrivna 2026-12-02 på Sebbes ja).** Sex nya artiklar i
`snajp-support/app/tenants/snajp_hjalp_crm.py`: Ärenden, Testchatt, Överlämnade, Kanaler, Integrationer och
Lärande. Artiklarna Support, menyn och Inställningar är rättade: Support sade att ärendena öppnas i det
tidigare gränssnittet, och det stämmer inte längre. Nu 23 artiklar om Snajp CRM, var och en bunden till
källans etiketter av testet.

- **Sökningen är prövad mot svensk fulltext, lokalt.** 18 nya kundfrågor i `tests/sokfragor.py` (75 i
  allt). CI kör dem i jobbet `databas`; lokalt kör `python scripts/hjalp_sokprov.py` (nytt) samma fråga som
  `_sok_fulltext` mot en lokal Postgres i en
  temporär tabell, utan schemat. Första körningen gav fyra missar, varav en GAMMAL fråga: "Vad händer när
  jag väljer Ej svar?" från Samtal hittade inte längre ringlistans artikel, för de nya texterna bar orden
  svar och samtal oftare. Artiklarna fick orden kunden använder (också Samtal-artikeln), och provet ger nu
  75 av 75 utan delad rang på gränsen.
- **Fynd i backenden, inte ändrat (för Anton):** `_sok_fulltext` (`app/storage/postgres.py`) tar
  ordstammarna ur `to_tsvector` och ger dem till `to_tsquery('swedish', …)`, som stammar dem EN GÅNG TILL.
  För de flesta ord gör det ingen skillnad, men Testchatt blir `testchat` och sedan `testch`, som ingen
  artikel bär. Ordet Testchatt (sidans namn, som läggs till frågan) träffar därför aldrig. Samma sak kan
  gälla ord i kundernas egna kunskapsbaser. Rättningen är `to_tsquery('simple', …)` på de redan stammade
  orden, och den ändrar rangordningen för alla kunder: Antons beslut.
- **En text i Överlämnade sade emot backenden och är rättad.** Vyn sade, som portalen, att supportagenten
  inte svarar i ett vilande samtal förrän en människa har svarat. Backenden gör tvärtom
  (`support_agent.ar_overlamnat`, `OVERLAMNING_GILTIG_TIMMAR = 24`): efter 24 timmar utan rörelse svarar
  agenten på nästa meddelande. Vyn säger nu det. Portalens rad (`support-webb/components/vyer/ChattarVy.tsx`,
  "Vilande — agenten svarar inte förrän du har svarat") står kvar och är fel på samma sätt.
- **Artiklarna är skrivna ur källan och förhandsvisningen.** Ingen av vyerna är sedd inloggad, så läs
  artiklarna mot vyn vid genomgången efter releasen. Hjälpens bas följer filen vid uppstart: artiklarna når
  kunderna när PR 120 är släppt.

**Inget av det nya är sett inloggat mot en riktig backend.** `/crm` är fortfarande bara för plattformsadmin
tills `CRM_FOR_KUNDER` sätts, och allt ovan är sett i förhandsvisningen (1440 och 390, ljust och mörkt)
och prövat med tester. Efter releasen: gå igenom Kundtjänst som testkunden (ärende, utkast, testchatt,
överlämnat samtal, en kanal och en integration med provanrop), och pröva spärrarna under kundbesök.

### Resten av migreringen (Sebbes beställning 2026-12-02)

Sebbe 2026-12-02: "Du ska köra genom allt som är kvar" och "kör vidare sen och gör allt klart som
återstår, du behöver ej stanna upp och vänta innan du kan hoppa på nästa steg". Det som återstod stod i
`docs/crm/STATUS-MIGRERING.md` § Fas 5. Varje steg byggs, granskas mot raderna och rättas som förut
(Opus, en byggare eller rättare i taget; granskaren läser parallellt). Läget rad för rad står i STATUS.

**Steg 5.5, Kontots inställningar** (`31ef8050`, rättat i `d1cef445`). Team, Plan och fakturering, Tillägg,
Notiser, Tema och Dataskydd är sektioner i `/crm/installningar` och länkar inte längre till arbetsytan.
De läser och skriver genom dagens serveråtgärder, inga nya vägar.

- **Rättat efter granskningen:** notiserna gick att spara över personens riktiga val när hämtningen föll;
  Snajp CRM kunde stå som "Provperiod, ingår fritt" när backenden inte svarat; Team sade att den inbjudna
  läggs till vid nästa inloggning, men triggern körs bara när ett konto SKAPAS (`006_auth_selfheal.sql`), så
  den som redan har ett konto läggs aldrig till; Plan visade inte produkterna för en manuellt satt plan.
- **Dataskyddstexten (IN-143) är ny och juridiskt laddad: Anton bör läsa den.** Första versionen sade mer än
  `scripts/gdpr_radera.py` gör ("allt som finns om adressen", och en lista över vad som står kvar som såg
  fullständig ut). Den är omskriven så att varje mening går att belägga i skriptet eller i
  integritetspolicyn: begäran skickas vidare till Snajp, svar inom en månad, spärrlistan står kvar,
  bokföringsunderlaget är kundens. Resten hänvisas till policyn.
- **För Anton, gäller dagens app också:** ingen kod läser `notification_preferences`. Sidan Notiser sparar
  valet, men inget mejl om nytt lead eller eskalering skickas. Den nya sektionen lovar inte mer än dagens.
- **Finns inte att bygga mot:** rollbyte och ta bort en medlem (ingen skrivväg), en kvittoinställning, och
  Följer systemet i Tema (cookien `snajp.tema` bär ljust och mörkt, och `app/layout.tsx` stämplar temat).
- **Läsrollen får ändra sina egna notiser** (som IN-121 säger). `sparaNotiser` stoppas inte på servern
  under kundbesök: den skriver adminens egen rad, inte kundens, och vyn hämtar och sparar därför inget då.

**Steg 5.6, Plattformens inställningar** (`e9961091`, rättat i `d1cef445`). Globala agentinstruktioner med
förhandsgranskning, versioner och ett andra steg "Det här gäller alla kunder", och tvåstegsverifiering.

- **Grinden sitter på servern och är skarpare än förut:** sidan svarar 404 för kund, läsroll, kundbesök och
  adminens demovy (`plattformsvy` i `lib/crm/plattformen.ts`), och varje serveråtgärd kräver plattformsadmin
  (`lib/actions/agentinstruktioner.ts`, `tvafaktor.ts`). Den publika demon svarar 404 på båda adresserna.
- **Hemligheten, QR-koden och återställningskoderna** finns bara i React-state och försvinner när läget
  byts. Inget i lagring, adress eller konsol; felrapporteringen läser ingen DOM.
- **Rättat efter granskningen:** ändringen i `Forhandsgranskning.tsx` gjorde att kundens önskemål (Iris och
  supportagenten) visade serverns svenska anmärkningar också i det engelska gränssnittet; de ritas nu bara
  för plattformens instruktioner. Efter att tvåsteg slagits på stängs hela CRM:et vid nästa sidbyte tills
  man loggat in med kod: det står nu i steget, med Logga ut.
- **För Anton:** två admins som sparar instruktionerna samtidigt skriver tyst över varandra (PUT i
  `admin_profil.py` har ingen versionskontroll; gäller dagens sida också). Med
  `TVAFAKTOR_KRAVS_FOR_PLATTFORMSADMIN` på stänger `app/crm/layout.tsx` hela CRM:et för en admin utan
  tvåfaktor, så inrullningen nås då bara på dagens `/settings/tvafaktor` (ingen inlåsning, `/admin` leder
  dit). Backenden bär inte vem som sparade en version.

**Steg 5.12, Kom igång och veckans utfall på översikten** (`df012f6c`, rättat i `3566a000`). Inget
befintligt på `/crm` är flyttat eller ändrat: före-bilden `512-fore-oversikt-1440.png` mot
`512-klar-bada-1440.png`.

- **Kom igång** står mellan nyckeltalen och Väntar på dig hos en kund utan körningar de åtta senaste
  veckorna (facits villkor), med steg per produkt som leder till de nya vyerna. Det försvinner vid första
  körningen och visas aldrig i demon.
- **Veckans utfall** står i foten på korten Leads och Support, och bara det diagrammen inte redan visar:
  Skickade och Svarsfrekvens, och Eskalerade, vart och ett med länk till raderna bakom. Supportens tal
  räknas ur `/support/oversikt` (som kortets diagram), inte ur `weekly_analytics` som OV-101 beskriver.
- **Driftraden (AD-138)** syns bara för plattformsadmin i vyn admin.
- **Rättat efter granskningen:** pollningen av webbplatsskanningen dog vid ett enda fel och gick också när
  fliken var dold; meningen "Agenten besvarade N %" hade bakats in i en ny rad och står nu för sig som
  förut; veckotalen upprepade diagrammens sista stapel; en admin på kundbesök fick veta att stegen görs av
  någon annan, fast testkörning och testchatt är tillåtna där.
- **För Anton, backend och sedan oktober:** `/support/oversikt` lämnar `drift` (modellnamn och tokens)
  till varje kund och läsroll. Vyn döljer det, men svaret bär det (E3 i STATUS).
- **Det här ur dagens översikt finns inte i det nya gränssnittet** (ersatt av Antons beslut 2026-11-28 om
  att delarna får varsin översikt, men talen själva byggdes aldrig där): körningar per vecka med
  testkörningar, kundens kostnad i kronor, dygnsbudgeten med ringen, och listan per dag (OV-024,
  OV-027–OV-030, OV-038, OV-039, OV-041). De byggs in i delarnas översikter i ett eget steg.
- **Fyra bilder visar de gamla veckotalen** (`512-ny-bada-1440-morkt`, `512-ny-bada-390`,
  `512-ny-bada-390-morkt`, `512-ny-leads-utan-crm-1440`): inte omtagna.

**Steg 5.10, Att göra** (`85abb4d2`, rättat i `2afa1192`). `/crm/att-gora` samlar det som väntar på ett
beslut: Eskalerat till dig, Svar att godkänna, Larm, Svar från leads, Leadsutkast att godkänna, Samtal att
ringa i dag och, med produkten, kvitton. Överst en ring per kö och åldershinkar. Raden leder till den
befintliga vyn med posten öppen.

- **Utanför menyn, med flit.** Beställningen säger att Anton avgör var kön står. Posten har
  `iMenyn: false` i `lib/crm/navigering.ts`, som Lärande. Sidan nås med adressen, i Sök eller hoppa till och
  från länken Att göra i översiktens kort Väntar på dig (det enda som lagts till på översikten). Räknaren
  är byggd men hämtar ingenting så länge posten står utanför menyn.
- **Kön skickar mejl från raden, och granskningen fann att den var en svagare väg än vyerna.** Rättat:
  ett tomt utkast (eller ett Iris-utkast utan ämnesrad) har ingen Godkänn-knapp; bekräftelsen visar HELA
  mejlet som går ut, för Iris med signatur och fot; ett mejl som låg öppnat i brevlådan varnar för att en
  kollega kan vara på väg att svara; posten läses om precis före sändningen, och har texten ändrats eller
  utkastet slutat vänta skickas ingenting; ett utkast som redan hanterats i en annan flik sägs som det är
  och inte som "inget skickades"; ett fel visas i dialogen, och efter ett okänt utfall läses posten om
  innan ett nytt försök tillåts. Båda sändvägarna står i proxyns `UTSKICK_VAGAR`.
- **Räkningen:** det som är avbockat räknas inte som väntande (backenden bockar själv av mejl som besvarats
  från brevlådan), taket sägs ("50+", "200+"), och hinkarna räknar per mejl som ringen.
- **För Anton:** köernas rubriker och ringen visar antal, och två av dem är samma tal som översiktens
  nyckeltal; "Svar från leads" räknas dessutom olika på de två sidorna. Detaljen öppnas genom en länk till
  vyn, inte i en panel på Att göra. `takeover` och `hanterad` stoppas inte av proxyn under kundbesök (gäller
  Ärenden också), och `drafts.approve` saknar sändlås. Den dag posten läggs i menyn hämtar skalet alla köer
  varje minut för räknaren: bygg en lätt räkneändpunkt först.
- **Två utfall avgörs av text i backendens felmeddelande** (409 som börjar "Utkastet är redan", och 502
  utan "HTTP 5xx"). Ändras meningarna i backenden faller igenkänningen tillbaka på "okänt utfall", som
  läser om posten: ingenting skickas två gånger, men beskedet blir sämre.

**Hjälpens artiklar följer stegen ovan.** Artikeln om Inställningar sade att Kontots sidor öppnas i
arbetsytan; den, menyartikeln och översiktens artikel är rättade (`snajp_hjalp_crm.py`), och sökprovet
har 76 frågor. Att göra har ingen egen artikel än.

**Här stannar bygget, på Sebbes ord 2026-12-02:** "när du är klar med dethär steget, gör en handoff till
anton på det som är gjort och vad som är kvar så han kan fortsätta arbetet." Handoffen är
`docs/crm/HANDOFF-2026-12-02-TILL-ANTON.md`.
