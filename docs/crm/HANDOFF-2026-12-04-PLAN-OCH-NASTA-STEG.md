# Handoff 2026-12-04: planen för CRM-sviten, mötena, felen och hjälpagenten

**Från:** Antons session (Claude), 2026-12-03 till 12-04.
**Till:** nästa agent, Anton och Sebbe.
**Läs i den här ordningen:**
1. Den här filen.
2. `docs/crm/plan-2026-12-04/PLAN.md` (planen, med Antons svar i avsnitt 10).
3. De fyra underlagen i samma mapp (fil och rad för varje påstående om koden).
4. `docs/crm/STATUSRAPPORT-INFOR-MAIN.md` (allt Anton bett om i sessionen, med läge; avsnitt F, G och H är
   de inloggade genomgångarna).
5. `docs/crm/HANDOFF-2026-12-03-STEG-7.md` (hur steg 7 hänger ihop, och fällorna).
6. `CLAUDE.md` i repots rot: projektreglerna går före allt i den här filen.

Skriven för en agent som aldrig sett projektet.

---

## 1. Läget just nu, verifierat 2026-12-04

| Vad | Läge |
|---|---|
| Arbetsträd | `C:\Users\Anton L\snipe-leads\.claude\worktrees\snajp-crm-dd0d83`, lokal gren `crm-arbete-anton` |
| Push | `git push origin HEAD:crm-arbete` och `git push origin HEAD:development`. Aldrig `main` |
| Topp | Den commit som bär den här filen, ovanpå `e81570ae` (planen) och `640f1cae` (scrollrättningen). `crm-arbete` och `development` är lika |
| PR | **PR 131 är mergad till `main` av Anton 2026-12-04 00:39 svensk tid** (`cb6f3d2b`). Det nya gränssnittet är live. Jobbet `migrera` körde grönt mot main, och Verify på main är grön. Scrollrättningen (`640f1cae`) följde med. Efter mergen ligger bara dokument, regeländringarna och en inloggningsrättning från en annan session (`0d09d1a0`) i `development`. **Agenten mergar aldrig själv** |
| `development` | Kör grenen. `https://web-development-6c85.up.railway.app`. Databasen är en spegel av produktionen: riktiga kunders data |
| Migrationer | 172 och 173 körda i `development`, inte i `main` (körs av `migrera.yml` vid mergen) |
| Kontroller på `cad1ec2b` | Hela typkontrollen 0 fel, `npm test` 1 093 av 1 093, rotens tester 1 581 gröna, backendens hela svit 5 711 gröna |
| Efter `cad1ec2b` | `640f1cae` är en CSS-regel (Verify grön), resten är dokument. Kontrollerna är inte körda om lokalt efter den |
| Ocommittat i arbetsträdet | `AGENTS.md` och `next-env.d.ts` (ändrade av krokar, inte av sessionen) och mappen `koncept/`. Rör dem inte |
| Tillfällig post i `C:\Users\Anton L\snipe-leads\.claude\launch.json` | Borttagen. Posten `crm-wt` läggs till och tas bort med `scratchpad/launch_pa.py pa|av` (se avsnitt 7) |

**Testkontot från genomgången:** Genomgång Duo Test AB, kund-id `b2249270-0735-4a29-bec9-872565025da5`,
i testläge, paketet Duo. Det har ett utkast till ett riktigt bolag som **aldrig får godkännas**. Samma sak
gäller de två utkasten hos `testkund-29ba1597`.

## 2. Vad sessionen gjorde, i korthet

1. **Steg 7:** det nya gränssnittet tog över `/dashboard` och `/admin`, testläget för testkunder, demon,
   demolänken, kopplingarnas verifiering, en enda PR (131). Se `HANDOFF-2026-12-03-STEG-7.md`.
2. **Genomgång inloggad som nyskapad testkund** (Anton skapade kontot): sju fel rättade (`d9a9c196`,
   `feabe8bc`). Det största: testarbetsytan behandlades som demon.
3. **Genomgång inloggad som plattformsadmin:** tre fel rättade (`874021f1`), bland dem adminloggen som gav
   503 för att en databasfråga läste varje körnings hela steglogg (finns också i `main`).
4. **Admin-översikten** är plattformsadminens Översikt, först i menyn (`b37a2f24`, `cad1ec2b`).
5. **Scrollen:** vyn gick att rulla förbi listans slut ner i ett tomt blad (`640f1cae`).
6. **Planen** för allt Anton tog upp därefter (`e81570ae` och den här commiten). Ingen kod.

## 3. Uppdraget till nästa agent

Anton har inte sagt "bygg". Han har bett om planering, gett tre svar, och bett om den här handoffen.
**Bygg ingenting förrän han sagt ja per del.** Det han uttryckligen bett nästa agent om:

> "Be den även dela upp de snabbaste fixarna som kan implementeras snabbt, mot de större delarna"

### 3.1 Dela upp: snabba rättningar mot större delar

Gör uppdelningen till ditt första leverabel, som ett förslag Anton kan säga ja till rad för rad. Underlag 3
har grundorsak, filer och textförslag. Agentens egen första sortering, som du ska pröva mot koden:

**Snabba (Anton vill ha dem i drift direkt):**

| Rättning | Var | Varför den är snabb | Se upp |
|---|---|---|---|
| **Automatiska uppföljningar med översikt per körning** (Antons besked 2026-12-04, sent: överst bland de snabba) | Planens avsnitt 11 b. Uppföljningarnas schemaläggning under `snajp-support/app/leads/`, `snajp-support/app/api/leads_uppfoljningar.py`, autopiloten (`snajp-support/app/leads/autopilot.py`), körningens sida (`components/crm/app/iris/KorningVy.tsx`) | Anton: "som tidigare". Återställ det tidigare beteendet i stället för att bygga nytt, och lägg talen i körningens befintliga rad | **Inte utrett:** hur det fungerade tidigare, vilka tester som låser dagens godkännande. Läs `git log` först. Testläget, Kontakta inte, avregistrering och svar stoppar fortfarande utskick. Rör en autonomigrind: mät före och efter |
| Laddningsskeletten syns knappt (fel 5) | `lib/crm/astryx/snajp.css` (`--color-skeleton`, 8 % bläck, vilar på opacitet 0,25) | Ett värde i temat rör alla vyer | Det enda felet som bara finns i det nya gränssnittet. Ska ses i bild, ljust och mörkt, bred och telefon. Väntetiden i sig är inte mätt |
| Beskrivning på Skriv om-knapparna (fel 2) | `components/crm/app/iris/Utkastredigerare.tsx` (rad ~495 och ~758), `components/crm/app/kundtjanst/Arende.tsx` | Ett tips per knapp; vad varje knapp gör och ett textförslag står i underlag 3 | Tvåspråkigt (`text({ sv, en })`). På telefon går det inte att hovra: fråga Anton hur beskrivningen ska nås där |
| Snajps egna utskick märks som automatiska (del av fel 3) | `snajp-support/app/jobs/trial_paminnare.py` | En header | **Inte ensam:** med bara headern göms mejlet som "inte relaterat", tvärtemot vad Anton vill. Hör ihop med eskaleringsregeln nedan |
| Slå på Snajp CRM för Antons arbetsyta | Admin › Kunder › arbetsytan › Agentprofil och tillägg | Ingen kod | Antons eget handgrepp. Påminn honom |

**Medelstora (flera filer, tester, men ingen ny svit):**

| Rättning | Var | Vad som krävs |
|---|---|---|
| Kontaktpersonen när en annan person svarar (fel 4) | `snajp-support/app/email_pipeline/processor.py` (`_hantera_lead`, rad ~446), `snajp-support/app/leads/svar.py` (rad ~148), `record_inbound_reply`, lagringen i `postgres.py` och `memory.py`, en additiv migration | Avsändaren sparas, den som svarar blir en person, svar och spärrar gäller den adressen. **Viktigast av de fyra:** en avregistrering från den som svarade spärrar i dag fel adress. Antons svar på fråga 11 i planen saknas |
| Mejlsvar på kundens språk (fel 1) | `snajp-support/app/agent/triage.py` (rad 65, 116 till 120), `snajp-support/app/textkvalitet.py` (rad 47), `snajp-support/app/email_pipeline/processor.py` (rad 30, 77 till 104, 787 till 830) | Mejlvägen får chattens språkregel (`support_regler.svarsprak`). Rör prompten: mät med evalsviten före och efter (PR-mallens AI-fråga) |
| Kontomejl eskaleras med notis (fel 3) | `snajp-support/app/email_pipeline/klassning.py`, `agent-core/prompts/support-systemprompt.md` avsnitt 6.3, `snajp-support/app/notifications/prioriterat_mejl.py`, notisinställningarna | En regel för faktura, förfallodag, påminnelse, provperiod, uppsägning, misslyckad dragning. **Notisvägen till kunden finns inte** och är ett eget bygge |

**Stora (egna planer, beslut som saknas):**

| Del | Planens avsnitt | Förutsättning |
|---|---|---|
| Mötet som post, läst ur konversationen (M1) | 3 och 10 | Vad som räknas som ett bekräftat möte |
| Kalenderkoppling Microsoft 365 och Google (M3) | 3 och 10 | Behörigheter kontrollerade mot leverantörernas dokumentation, underbiträden i avtalen |
| Iris bokar själv på nivån Till bokat möte (M4) | 10 | M1 och M3, och att undantaget från Leads-regel 17 skrivs in i `CLAUDE.md` och `docs/BESLUT.md` |
| Kalendervyn (M2) | 3 | M1 |
| Samlad CRM-svit: bolaget som helsida, mejltråd, lead blir kund | 3 | Beslut 5 i planen (obesvarat) |
| Hjälpagenten: lägesbild H1 och H2, funktionsgrafen | 5 | Beslut 12 (Anton: uppdelningen "låter rimligt") |
| Den kodande agenten med granskare och förhandsdeploy | 10 | Fem frågor i avsnitt 10 |

### 3.2 Tolkningarna är avgjorda (Antons besked 2026-12-04, sent)

Anton: "Du tolkade de 2 första korrekt, men jag vill ha flödet precis som jag beskrev det, anpassa reglerna
därefter. Nej, en egen branch och deploy med ändringen byggs enbart mot kundens inlogg och mergas
automatiskt UTAN människa, efter review av en agent som sett verifierat ändringen med sina ögon, anpassa
reglerna för att göra det möjligt."

- "Nej" gällde ett eget steg "Vill boka möte": inget sådant steg.
- "Ja" gällde den öppna registreringen: den är avsiktlig.
- Den kodande agentens flöde går **utan människa**: reglerna 2 och 3 under Hjälprutan gäller inte längre
  för det flödet (`CLAUDE.md`, punkt 4 till 7). Fem saker måste lösas innan det byggs: planens avsnitt 11 c.
- Leads-regel 17: meningen om att uppföljningsmejl alltid är utkast är struken.

Texten nedan är den ursprungliga, sparad som historik:

Antons senaste meddelande innehöll två korta svar. Agentens läsning står i planens avsnitt 10, och den är
en tolkning:

- **"Svar: Nej, systemet ska automatiskt identifiera och registrera ett bekräftat bokat möte ..."** läst
  som svar på "ska Möte bokat få ett eget steg Vill boka möte". Följd: inget extra steg för användaren;
  systemet avgör, registrerar och sköter logistiken.
- **"Ja, våra kunder kräver enkelhet och låg barrier to entry för att undvika churn."** läst som svar på
  "är den öppna registreringen utan mejlverifiering avsiktlig". Det kan också vara svar på frågan om ett
  bokat möte ska göra leadet till ett bolag i CRM:et, eller på nivå 1 och 2 för hjälpagenten. **Fråga.**
- Antons beskrivning av den kodande agentens flöde nämner ingen människa mellan kunden och agenten.
  Regel 2 i `CLAUDE.md` ("Kundens text når aldrig en kodande agent direkt. En människa hos Snajp godkänner
  först ett underlag") står kvar tills Anton uttryckligen säger annat. **Fråga.**

### 3.3 Obesvarade beslut

Planens avsnitt 6: frågorna 1, 2, 4, 5, 6, 9, 10, 11, 14. Avsnitt 10: fem frågor om den kodande agenten,
och fyra saker som måste redas ut före M4. Äldre, från statusrapporten: supportärendenas tak, provmejlet i
testläget, pris på tillägget Spårad webbplatslänk, kostnaden i testläget (en körning researchade 234 bolag
för 2 leads), kunskapsbasen som är tom efter onboardingen, kontaktpersonen från onboardingen som inte
sparas för en testkund, juristens punkter.

## 4. Fynden som planen vilar på

- **Kanban-tavlan är inte borttagen.** Bolag, Personer, Affärer, Uppgifter, Synk, Spärrar och Utvecklare
  ligger bakom tillägget `crm` (`lib/crm/navigering.ts`, grindade sedan `3fbfde22`, 2026-11-29).
  Förhandsvisningen svarar alltid att tillägget finns (`app/forhandsvisning/crm/Forhandsvisning.tsx`
  rad ~792). `CRM_OPPEN=1` öppnar CRM:et för alla med provperiod och väntar på Antons ja.
- **"Möte bokat" sätts av ett positivt svar** (`snajp-support/app/leads/svar.py` rad 443 till 452). Ingen
  tid sparas. Det prioriterade mejlet går till Snajp (`snajp-support/app/notifications/prioriterat_mejl.py`
  rad 78). Nivån "meeting" beter sig som "first_contact" (`snajp-support/app/leads/autonomy.py` rad 37).
- **Ingen kalender finns**, och inloggningen med Microsoft och Google begär inga kalenderbehörigheter.
- **Lead och CRM-bolag möts bara vid läsning** (`snajp-support/app/crm/tidslinje.py`). Två
  uppgiftstabeller: `lead_uppgifter` och `crm_uppgifter`.
- **Hjälpen:** alla kunders hjälpsamtal ligger under kunden `snajp-hjalp` (`lib/snajp/hjalp.ts` rad 311
  till 326). Registreringen sätter `email_confirmed_at` direkt (`lib/actions/auth.ts` rad 230 till 237).
  Kunskapsbasen är en platt artikeltabell. Funktionslistan (`docs/crm/MIGRERING-FUNKTIONSLISTA.md`) och
  `.agent-context/current/20_CODE_MAP.md` är inaktuella: bygg grafen ur koden.
- **Paritetslistan släpar:** 4 av 13 stickprovade rader underskattade vad som finns.

## 5. Antons instruktioner, ordagrant

Läs dem som de står. Sammanfattningar ovan är agentens.

**2026-12-03, om genomgången i adminvyn:**
- "Innan du fortsätter: Gör samma genomgång fast i den adminvyn som jag nu loggat in i"
- "Jag gillar inte att Admin-översikten ligger under Plattform, det bör vara den stora Översikten man
  först kommer in på som Admin"
- "Ta även reda på varför körningen misslyckades, det har inte hänt något nytt på flera minuter sedan jag
  bad den fortsätta"
- "Efter detta, påbörja inget nytt utan förbered för merge byte till det nya gränsnittet på main"

**2026-12-03, om felen och sviten** (hela texten står i `PLAN.md` avsnitt 9). Kärnan:
- "Jag vill att du ENBART löser scrollen nu direkt, pushar det och förbereder för mergen så vi får appen
  live, och sedan endast djupdyker i och planerar för hur vi ska lösa resten innan vi går vidare med det."
- "Okej det fungerade i Chrome med nu efter refresh, det mer akuta att gå vidare med är tomrummet, pusha
  sedan och gå vidare med planeringen av de övriga felen"

**2026-12-04, om hjälpagenten:**
- "En sak till att inkludera och planera för, den interna supportagenten för våra kunder i dashboarden ska
  kunna se allt som kunden ser, vilken sida den befinner sig på, se och förstå exakt vad allting gör och ha
  en djupgående förståelse, undersök om det går att upprätta en passande graf för kodbasen som den kan ha
  tillgång till via kunskapsbasen, VIKTIGT att det görs säkert så ingen utomstående kan komma åt vår kod.
  Sätt igång med planeringsarbetet."

**2026-12-04, svaren och den här handoffen:**
- "Ett tillägg till hjälpagenten: Förslaget om uppdelningen låter rimligt, men jag vill att vi ritar ut
  arkitekturen för den kodande agenten med ett arbetsflöde som möjliggör ett första arbete, via cloud-
  session eller liknande, med en egen review-agent och sedan en egen deploy av detta som blir synligt för
  endast den inloggade kunden för feedback, som antingen eskaleras eller går vidare i ett nytt försök.
  Svar: Nej, systemet ska automatiskt identifiera och registrera ett bekräftat bokat möte från
  konversationen och automatiskt skicka en förfrågan om teamsmöte eller vad som tidigare kommunicerats och
  lösa detta, utan något ytterligare steg från användaren, om eskaleringen är satt till bokat möte är det
  dit agenten ska driva det och även lösa det logistiska. Ja, våra kunder kräver enkelhet och låg barrier
  to entry för att undvika churn. Lägg till detta i plandokumentet och skriv en extremt utförlig handoff
  med allt relevant kontext från denna session och alla mina instruktioner kopplat till detta till nästa
  agent. Be den även dela upp de snabbaste fixarna som kan implementeras snabbt, mot de större delarna, ta
  med namnen och sökvägarna för alla referensbilder"

**2026-12-04, sent, om uppföljningarna och den kodande agenten:**
- "Lägg till en notering om att ta bort den projektregeln och se till att uppföljningarna sker automatisk
  som tidigare, men med en tydligare översikt och inblick från uppdelningen av körningar, tex när
  autopiloten kör, så ser man hur många nya prospekt den letat fram och kontaktat och hur många
  återkopplingar. Se till att detta läggs bland de snabbt implementerade punkterna, så att det kan sättas i
  drift direkt. Du tolkade de 2 första korrekt, men jag vill ha flödet precis som jag beskrev det, anpassa
  reglerna därefter. Nej, en egen branch och deploy med ändringen byggs enbart mot kundens inlogg och
  mergas automatiskt UTAN människa, efter review av en agent som sett verifierat ändringen med sina ögon,
  anpassa reglerna för att göra det möjligt. Var NOGA med att inkludera mina explicita instruktioner"

**Stående, från tidigare i sessionen och ur projektreglerna:**
- Anton mergar själv. Ingen PR mergas av en agent, inte ens mellan arbetsgrenar.
- Inget pushas till `main`. Allt går till `development` (och `crm-arbete`).
- Hemligheter skrivs aldrig ut. De läses ur `.env.deploy` i ett skript, aldrig med `cat` eller `echo`.
- Lösenord, kontotoken och OAuth-samtycken skriver agenten aldrig: de är Antons.
- Webbplatsbedömningen är hemlig och ska grindas överallt.
- `development` speglar produktionen: inga skärmbilder med kunddata, och peka aldrig en lokal server dit.
- Subagenter körs på Opus (en Fable-session delegerar till Opus), aldrig en lägre klass. All visuell
  granskning gör huvudagenten själv.
- Titta med egna ögon före varje commit som syns: bred och telefon. Varje komponent med text är tvåspråkig.
- En ny funktion byggs in i den befintliga ytan, aldrig ovanpå den.
- Varje nytt beslut skrivs i `docs/BESLUT.md` med beslutsfattarens ord.
- Kvitton byggs inte vidare.
- Frågor till Anton ställs i klartext.
- Maskinen har 16 GB minne: en tung process i taget, och kontrollera ledigt minne före typkontrollen.

## 6. Referensbilderna

### 6.1 Antons skärmbilder från 2026-12-03 (felen och kanban-versionen)

De ligger i sessionens bildmapp, **inte i repot**, eftersom de visar riktiga kunders namn och adresser ur
`development`. Mappen är tillfällig och kan försvinna: be Anton om nya bilder om den är borta.

Mapp: `C:\Users\ANTONL~1\AppData\Local\Temp\claude\20bc186535c3c092\7056680a-770b-4c71-83ec-98143204fb61\images\`

Filerna `25.png` till `44.png` hör till Antons meddelande om felen, i den ordning han bifogade dem. Vad
bilderna visar, i den ordning agenten såg dem (numret per bild är inte kontrollerat mot filnamnet):

| Vad bilden visar | Vad den är referens för |
|---|---|
| Den äldre CRM-builden: `crm-web-crm-f9e3c48e.up.railway.app/forhandsvisning/crm/affarer?affar=d8`. Kanban-tavlan Affärer (Ny, Kvalificerad, Möte bokat), panelen "Treårsavtal, hela koncernen" med flikarna Översikt, Historik, Filer, sidofältet med grupperna Arbetsyta och Iris, rutan HubSpot synkar nu, Hjälp och fel, Till arbetsytan | Måttet för "versionen med kanban-boarden" |
| Konversationer i `development`, helt tom yta under rubriken och flikarna | Fel 5, sidor som ser tomma ut |
| Konversationer, innehållet uppskjutet så att "Visar 56 av 56" står högst upp och resten är tomt | Tomrummet (rättat i `640f1cae`) |
| Konversationer, Telecom Buddy AB, stegmenyn öppen: Svarat, Möte bokat, Återkom, Ej intresserad, Kontakta inte. Svaret "Imorgon förmiddag funkar mellan 09:30 - 12:00" | Mötet utan tid, och stegen |
| Samma tråd, ett tidigare svar från en annan person än leadets kontakt, med namn, roll, adress och nummer i signaturen | Fel 4, kontaktpersonen |
| Leads, panelen för samma bolag: status Möte, kontaktpersonen är den ursprungliga (två bilder) | Fel 4 |
| Ärenden: mejlet "Er provperiod hos Snajp går ut imorgon" med status Väntar på godkännande och ett utkast som räknar upp paketpriser (två bilder) | Fel 3, eskaleringen |
| Ärenden: ett engelskt mejl (uppföljning från en säljare) och utkastet på svenska; knapparna Förbättra, Kortare, Mer personlig med samma tips (fem bilder) | Fel 1 och fel 2 |
| Leads, utkastets panel: Bearbeta texten med Kortare, Förbättra, Personalisera, Ny vinkel, Översätt, A/B-varianter, Uppföljning, Analysera, och väljaren Mejlens struktur (två bilder) | Fel 2 |

Bilderna `45.png` och framåt i samma mapp, om de finns, hör till senare meddelanden (bland dem
Konversationer med tomrummet efter omladdning).

### 6.2 Bilder i repot från sessionen (förhandsvisningen, påhittad data)

Mapp: `docs/crm/bilder/steg7/`. Tagna med `scratchpad/bild7.py` mot `http://localhost:3007`.

| Fil | Visar |
|---|---|
| `g-samtal-testkund-1440.png`, `g-samtal-testkund-390.png` | Samtal som testkund: egen ringlista, inte exempelrader |
| `g-listor-testkund-1440.png` | Listor som testkund |
| `g-inst-iris-testkund-1440.png` | Iris-inställningarna med alla flikar för en testkund |
| `g-inst-kundtjanst-testkund-1440.png` | När agenten får svara själv, olåst för en testkund |
| `g-inst-integrationer-testkund-1440.png` | Integrationer, låst av testläget och inte av "demon" |
| `g-arenden-testkund-1440.png`, `g-arenden-testkund-390.png` | Ärenden som testkund |
| `g-oversikt-testkund-1440.png` | Översikten som testkund |
| `g-plan-testkund-1440.png`, `g-plan-testkund-390.png` | Plan och fakturering i testläget |
| `g-arende-utkast-testkund-1440.png` | Ärendets Godkänn och skicka stängd i testläget |
| `g-admin-oversikt-forst-1440.png`, `g-admin-oversikt-forst-390.png` | Admin-översikten som plattformsadminens Översikt |
| `g-admin-arbetsytan-1440.png` | Arbetsytans egen översikt, posten Arbetsytan |
| `g-admin-kunder-meny-1440.png` | Plattform med Kunder, Paket och Logg |
| `g-kund-meny-oforandrad-1440.png` | Kundens meny, oförändrad |
| `g-scroll-arende-1440.png`, `g-scroll-arende-390.png` | Ärenden efter scrollrättningen: lista och detalj rullar var för sig |
| `g-scroll-affarer-1440.png` | Kanban-tavlan Affärer i dagens kod (jämför med Antons bild av den äldre builden) |
| `g-scroll-testchatt-1440.png` | Testchatten efter scrollrättningen |

Äldre bilder i samma mapp (utan `g-`) hör till steg 7 och står i `HANDOFF-2026-12-03-STEG-7.md`.
Designens referens är `docs/crm/DESIGN-CRM.md` (låst) och verktygslådan `components/crm/app/kit.tsx`.

## 7. Verktyg och arbetssätt som fungerade

Sessionens scratchpad försvinner. Det som är värt att återskapa:

- **Bilder:** ett Playwright-skript (Python) mot en lokal server på port 3007, startad med en tillfällig
  post `crm-wt` i huvudkatalogens `.claude/launch.json` (`cwd` satt till arbetsträdet,
  `npm run dev -- -p 3007`). Skriptet döljer `nextjs-portal`, väntar bort skeletten och avbryter om
  typsnittet Geist saknas. Ta bort posten och stäng servern efter varje omgång.
- **Lägen i förhandsvisningen:** `?demo=yta` (en demoarbetsyta, alltså `isDemo`), `?testlage=1` och
  `?testlage=slut`, `?vy=kund`, `?produkter=leads|support`, `?roll=lasare`, `?besok=1`,
  `?tillagg=saknas`. **Ta alltid bilder med `?demo=yta&testlage=1` när något rör en testkund.**
- **Hjulprov:** ett skript som räknar upp alla rullande behållare i en vy, gör ett riktigt hjul över var
  och en (`page.mouse.wheel`) och säger vilka som rörde sig. För att återskapa `development` förlängdes
  listan genom att klona raderna i sidan: förhandsvisningens listor är för korta för att visa felet.
- **Frågeplaner mot `development`:** ett skript som återanvänder `scripts/railway_migrate.anslutning`,
  öppnar en läsande anslutning och kör `prepare` med `set plan_cache_mode = force_generic_plan`. Så
  hittades adminloggens 35 sekunder. Skriv aldrig ut anslutningen, och skriv aldrig ut kundrader.
- **Arbetsfördelning:** en Opus-byggare per avgränsat uppdrag, oberoende läsande granskare, huvudagenten
  kör hela typkontrollen och testerna och läser bilderna själv.

Kommandon:
```
NODE_OPTIONS=--max-old-space-size=3072 node node_modules/typescript/bin/tsc --noEmit
npm test
python -m pytest tests --ignore=tests/e2e -q        (i roten)
python -m pytest -q                                 (i snajp-support/)
```

## 8. Fällor

- **Kör `npm test` och läs utfallet före pushen.** Nodtesterna körs inte i CI (`verify.yml` saknar
  `npm test`), och en push i den här sessionen gick ut med ett rött test.
- **`isDemo` är inte "demon".** `isDemo` är en testarbetsyta med egna data. Demon är adminens demovy
  (`vy === "demo"`) eller `/demo`.
- **`.sr-only` i en rullande behållare** som inte är positionerad blåser upp förälderns rullhöjd. Regeln i
  `components/crm/app/crm.css` (lagret `reset`) täcker Tailwinds overflow-klasser och fyra egna klasser.
  En ny rullande behållare med en egen klass måste läggas till där.
- **En fråga som är snabb i psql kan vara långsam i appen** (generisk plan i asyncpg).
- **En deploy mitt i en Iris-körning** dödar sökrundan; väckaren driver den vidare inom någon minut.
- **Webbläsarpanelen i appen** slutar rita när fönstret är skymt, och skickar `visibilitychange` vid varje
  verktygsanrop. Läs med text i stället för bild, och lita inte på mätningar som beror på synlighet.
- **Heredoc till Python på Windows** äter omvända snedstreck. Skriv skript med Write-verktyget.
- **Python skriver CRLF** med `write_text`. Använd `write_bytes` och behåll filens radslut.
- **Paritetslistan och funktionslistan är inaktuella.** Pröva mot koden.
- **Utredarna hade ingen nätåtkomst.** Allt om Microsofts, Googles och Slacks API:er i planen är antaganden.

## 9. Inte verifierat

- Scrollrättningen är prövad lokalt och ligger i den utlagda stilmallen, men inte mätt i en webbläsare mot
  `development`. Att hjulet inte tog alls i Antons Chrome gick inte att återskapa, och försvann efter en
  omladdning.
- Inget av de fem felen är återskapat. Grundorsakerna är lästa ur koden.
- Rutan Kontot för en testkund på adminens kundsida (`874021f1`) är inte sedd live.
- Inte kört inloggat: en vanlig betalande kund, en kund med ett enda paket, läsrollen, starten av
  provperioden.
- Om kunden `snajp-hjalp` och nyckeln `SNAJP_KEY_SNAJP_HJALP` finns i `main`. I `development` svarar
  hjälprutan 503.

## 10. Första timmen för den som tar över

1. `git fetch origin`, `git merge --ff-only origin/crm-arbete` (projektregeln: hämta först).
2. Läs planen och underlag 3.
3. PR 131 är mergad. Stäm av med Anton att stegen efter mergen i PR-texten är gjorda (hjälprutans nyckel i main, autopiloten, målgruppsskriptet), och att `/dashboard` och `/admin` i main ser rätt ut.
4. Skriv uppdelningen i avsnitt 3.1 som ett förslag till Anton, med de tre tolkningarna i 3.2 som frågor.
5. Vänta på hans ja per rad innan något byggs.
