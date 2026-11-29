# Växlingen till main: allt som krävs för att köra Snajp CRM skarpt

Antons beställning 2026-11-29: "Förbered allt som behövs för att kunna köra appen skarpt på main i den
nya miljön, var grundlig och utelämna inte något, lämna inte något enbart på datorn, skriv in allt i
dokument som följer med pushen och handoffen till nästa agent, med löpande statusuppdatering på varje
punkt."

**Så hänger dokumenten ihop**

| Fil | Vad |
|---|---|
| Den här filen | Ordningen i åtta etapper, vad som blockerar, besluten Anton behöver fatta, och hur status förs |
| `docs/crm/vaxling/punkter.json` | Datafilen: 231 punkter med vad, bevis, åtgärd, vem, beroenden, risk och logg. **Status förs här** |
| `docs/crm/vaxling/PUNKTERNA.md` | Genererad ur datafilen (`python scripts/crm_vaxling_dokument.py`). Varje punkt i sin helhet |
| `docs/crm/HANDOFF-2026-11-29.md` | Den löpande handoffen för bygget av fas 5 |
| `docs/crm/STATUS-MIGRERING.md` | Läget per steg i bygget |

Punkterna kartlades 2026-11-29 av fem läsare (backend, gränssnitt, release, säkerhet, verifiering) och en
fullständighetsgranskare, alla på Opus, utan att något ändrades, startades eller kördes mot en databas.
Varje punkt har bevis (fil och rad, commit, kommandots utfall). Det läsarna inte kunde avgöra står som
`okänt`, med skälet.

**Läget 2026-11-29 16:30:** 231 punkter. Klart 30, delvis 46, saknas 81, väntar på Anton 56, okänt 18.

---

## 0. Prioriteringen gäller före allt annat i den här filen (Anton 2026-11-29 kväll)

> En viktig ändring för att spara användning och skynda på arbetet både för oss och Sebbe: Vi gör bara
> klart appen för att köras skarpt med Leads, support behöver endast vara klart i demovyn, kunden som ska
> onboardas imorgon kommer endast använda och ska endast se Leads, ingen av de andra kunderna påverkas
> eftersom vi inte har någon annan riktig kund, Livrustning är fortfarande internt testat av oss själva,
> Umeå Webbdesign och Alunix är våra egna bolag- duoanvändare men vi använder endast leads, support enbart
> för utvärdering, vilket inte borde hindra att vi endast förbereder Leads för main. [...] fokusera på att
> få allt klart för Leads skarpt i main, support endast i demo, och det är sist i prioriteringen

**Det betyder:** av de 231 punkterna har 158 prioriteten *Leads skarpt*, 69 *senare* och 4 *Support i
demo, sist* (fältet `prioritet` i datafilen, och listan "Leads skarpt" överst i `vaxling/PUNKTERNA.md`).
Etapperna i § 2 gäller fortfarande, men bara för Leads-punkterna. Allt med prioriteten *senare* väntar
tills Leads är i drift på main.

**Leads-kunden ser:** Översikten, kategorin Leads (Översikt, Leads, Konversationer, Samtal, Utkast,
Uppföljningar, Körningar, Listor, Kampanjer), Inställningar (Företaget, Vad ni säljer, Så ska agenten låta,
Iris, Inkorgar, och kontots sektioner) och arbetsytemenyn. Inte Support (kunden har inte produkten), inte
Kunder och Data (kunden har inte tillägget Snajp CRM), inte Plattform. Det styrs redan av produkt och
tillägg i `lib/crm/navigering.ts`, utom tilläggsgrinden som i dag stänger hela skalet (UI-16, rättas i
L2).

### Leads-vägen, L1 till L8

| | Vad | Vem | Punkter | Läge 2026-11-29 |
|---|---|---|---|---|
| L1 | **Inställningar som en Leads-kund behöver.** Byggt: Företaget, Vad ni säljer, Så ska agenten låta, Iris, Inkorgar. Kvar: kontots sektioner ur beställning 5.5 utom Kvitton (Team, Plan och fakturering, Tillägg, Notiser, Tema, Dataskydd). Sektioner som inte är byggda leder till dagens `/settings/<sektion>` i stället för att saknas (L2). Kanaler och Integrationer (5.4) och Kunskapsbas är Support och väntar | Sebbe eller agent | UI-05 | 7 av 18 sektioner byggda |
| L2 | **Växlingens kod för Leads, bakom flaggor** (beställning 6.1): kundgrind (`CRM_FOR_KUNDER` plus läget per arbetsyta), tilläggsgrinden bara på Kunder och Data, omdirigeringar från dagens Leads-adresser och `/dashboard`, startsida efter inloggning och onboarding, manifest, 404, förhandsvisningen stängd mot riktiga API:t, `robots` | agent | UI-14 till UI-27, UI-32, UI-36, X-13, SEC-14, UI-28, UI-29, UI-35 | beställning skriven, bygget startar 2026-11-29 |
| L3 | **Grenen grön i CI** (utkast-PR `crm` → `development`, mergas inte) | agent, Antons ja | REL-14, TEST-02, DB-06, DB-07 | väntar på Antons ja |
| L4 | **Backendens grindar som rör Leads-kunden**: demolänkens data bara för plattformsadmin, webbpoolens fält och `webbpool_startad` bara för kunder som får se bedömningen, spärr i proxyn för utskick under kundbesök, CRM-API:t stängt för kunder utan tillägget | Sebbe eller agent, Antons ja | SEC-02 till SEC-04, SEC-08, SEC-10, SEC-15, REL-23 | väntar på Antons ja |
| L5 | **Kört inloggat** mot riktig backend med syntetisk data: Leads-vyerna, som kund, läsare, plattformsadmin och kundbesök | agent, Antons beslut om testmiljö | VER-01, VER-08, VER-10, UI-40 | inte påbörjat |
| L6 | **`crm` in i `development`**, migrationerna 160 till 168 körda där, acceptans i spegeln som plattformsadmin | Anton mergar | BES-01, REL-28, REL-34, DB-01 | inte påbörjat |
| L7 | **Release till `main`**: först en egen release av det som redan ligger på development (153, 156 till 159), sedan CRM-releasen med flaggorna av | Anton mergar | REL-04, REL-02, DB-03, DB-05 | inte påbörjat |
| L8 | **Leads-kunden i det nya**: läget `crm` på kundens arbetsyta, uppföljning, väg tillbaka med samma växel | Anton | X-11, X-12, X-13, KUND-06 | inte påbörjat |

### Kunden som onboardas 2026-11-30

**Kunden som onboardas 2026-11-30 startar DIREKT i det nya (Anton 2026-11-29 kväll):**

> Starta dem direkt i den nya miljön, så allt måste vara klart, anpassa handoffen till Sebbe för detta

Därför måste L1 till L7 vara klara FÖRE onboardingen, och L8 (läget `crm` på kundens arbetsyta) slås på
när kunden skapas. Antons sessionskvot är slut till 2026-12-02 00:59, så **Sebbe bär hela vägen**
(`PAKET-PARALLELLT-ARBETE.md` § 0). Den kritiska vägen, i ordning:

| # | Vad | Klart när |
|---|---|---|
| K1 | Översikten för en kund utan tillägget: CRM-korten och Nytt bolag bort (handoffen § 6 punkt 1) | bild 1440 ljust, mörkt, 390 med `?tillagg=saknas&produkter=leads` |
| K2 | Kontots inställningar som Leads-kunden behöver, eller länkarna till dagens sidor (finns redan, `3fbfde22`). 5.5 kan vänta: länkarna räcker för onboardingen | länkarna leder rätt inloggat |
| K3 | CI grön: utkast-PR `crm` → `development`, rätta tills Verify är grön (asyncpg, databastestet, migrationskedjan 000 till 169) | Verify grön |
| K4 | Backendens grindar som Anton säger ja till (demolänken, webbpoolens fält, utskick under kundbesök, CRM-API:t utan tillägg) | test gröna |
| K5 | Kört inloggat som Leads-kund mot riktig backend med syntetisk data: inloggning, onboarding, startsidan `/crm`, Översikt, Leads, Konversationer, Samtal, Utkast, Körningar (kör Iris), Listor, Kampanjer, Inställningar, läsroll | testplanen genomgången |
| K6 | `crm` → `development` (Antons merge), migrationerna 160 till 169 körda, acceptans i spegeln | `migrera` grön, acceptans klar |
| K7 | Release till `main`: först det som redan ligger på development, sedan CRM-releasen. `CRM_FOR_KUNDER=1` på web i main efter releasen | `/api/health` grön, en testkund når `/crm` |
| K8 | Kunden skapas och onboardas, läget `crm` sätts i Admin › kunden, kunden landar i `/crm` | kunden inloggad i det nya |

Går K3 till K7 inte att hinna före onboardingen: säg det till Anton i tid. Den enda säkra reserven är att
onboarda i dagens app och slå på läget `crm` senare (samma växel, ingen ny onboarding).

Tidigare förslag (ersatt av Antons beslut ovan):


L3 till L7 kräver Antons ord i varje steg, och inget i det nya gränssnittet är kört inloggat än. **Agentens
förslag:** kunden onboardas i morgon i dagens app på main, som fungerar i dag och visar Leads. När L1 till L7
är gröna slås läget `crm` på för kundens arbetsyta (L2 bygger växeln), och kunden möter det nya utan ny
onboarding. Samma växel flyttar tillbaka om något inte håller. Väljer Anton att kunden ska börja direkt i
det nya, måste L2 till L7 vara klara före onboardingen.

### Det som väntar (prioriteten *senare*)

Kunder och Data för kunderna (CRM-kärnan, tillägget), adminytan i det nya (Anton och Sebbe använder dagens
`/admin` tills vidare), inloggning och onboarding i CRM:ets form (dagens sidor används), Kvitton, Att göra,
Lärande, Kanaler och Integrationer, installera som app och kundens domän, SCB-nyckeln, juridiken för
CRM-data (PUB, registerförteckning, gallring), kom igång och veckans utfall i översikten.

### Sist: Support i demovyn

Support behöver bara fungera i demovyn (arbetsytan i demoläge och förhandsvisningen). Översikten för Support
finns. Ärenden, testchatt och överlämnade (5.7 till 5.9) byggs sist och bara så långt demon kräver. Punkter:
UI-06, BES-06, SEC-09, BES-15.

---

## 1. Det viktigaste på en halv sida

1. **CRM-koden finns bara på grenen `crm`.** 110 commits före `main`, 107 före `development`, 0 efter
   `development`. En provsammanslagning med `development` (`git merge-tree`) ger inga konflikter.
2. **Inget är kört inloggat mot riktig backend.** Alla vyer är sedda i förhandsvisningen. CI (Verify) har
   aldrig körts på grenen, så asyncpg-vägen, databastestet för CRM-lagret som `snajp_app` och
   migrationskedjan från noll är oprövade (DB-06, DB-07, TEST-02, REL-14, VER-01).
3. **Nio migrationer (160 till 168) är aldrig körda mot Railway.** De är additiva och omkörbara (DB-04),
   tidsstämplarna krockar inte (DB-02; numret 160 finns två gånger sedan kostnadsläckans fix, ordningen avgörs av tidsstämpeln). 168 låser `prospects` kort medan ett index byggs (DB-05). Main måste först
   få 153 och 156 till 159 som redan ligger på development (DB-03, REL-04).
4. **`/crm` släpper i dag bara in plattformsadmin** (`app/crm/layout.tsx`). Växlingen kräver en grind för
   kunderna, omdirigeringar från varje gammal adress, ny startsida efter inloggning och onboarding, nytt
   appmanifest, ny 404 och att tilläggsgrinden bara stänger Kunder och Data (UI-14 till UI-27, UI-31 till
   UI-36).
5. **Säkerhetsluckor i backenden som gäller oavsett växlingen:** demolänkens data går till alla roller
   (SEC-08), webbpoolens `lan`, `signal_detalj`, `source_name` och körningens `webbpool_startad` går till
   kunder som inte får se bedömningen (SEC-02 till SEC-04), utskick under kundbesök har inget testläge
   (SEC-10), CRM-API:t nås av kunder på provperiod fast ytan är stängd (SEC-15, REL-23), ingen CSP
   (SEC-33), `robots.txt` stänger inte `/crm` och `/forhandsvisning` (SEC-34), förhandsvisningen släpper
   igenom anrop till riktiga API:t (UI-29).
6. **Juridiken före kunddata i CRM:et:** PUB-avtalet och registerförteckningen saknar CRM:et (SEC-29,
   SEC-30), gallringen omfattar inte CRM-data (SEC-28, REL-27), lagringstiden är beslutad men inte byggd
   (BES-21).
7. **Bygget är inte klart:** av Inställningarnas 18 sektioner är 5 byggda, Support har bara översikten,
   adminytan, Kvitton, Att göra, Lärande, inloggning och onboarding saknas i det nya (UI-03 till UI-12).

## 2. Ordningen: åtta etapper

Varje etapp har en grind. Nästa etapp börjar först när grinden är grön och, där det står, Anton har sagt
ja. Punkternas id leder till `vaxling/PUNKTERNA.md`.

### Etapp A: bygget färdigt (agenter, pågår)

Fas 5 enligt `HANDOFF-2026-11-29.md` § 3. Funktionslistans lägeskolumn förs in (UI-02, VER-09), status och
beställningar rättas där de säger fel (UI-13, VER-19), varje ny vy ärver läsroll, kundbesök och webbgrind
(SEC-38).
Punkter: UI-02 till UI-13, UI-41, VER-09, VER-19, VER-20, SEC-38.
**Grind:** varje steg byggt, granskat, rättat och sett i bild, eller redovisat som inte byggt med skälet.

### Etapp B: grenen grön i CI (agent, Antons ja till en utkast-PR)

Öppna en **utkast-PR `crm` → `development`** (mergas inte) så att Verify körs: full typkontroll, full
pytest, invarianterna, licensgrinden, hemlighetsskanningen, migrationskedjan från noll mot pgvector och
`tests/db/test_crm_lagring.py` som `snajp_app`. Rätta på `crm` tills allt är grönt. Sekvensrätten på
`crm_handelser` (DB-06) prövas här.
Punkter: REL-14, TEST-01 till TEST-05, DB-06, DB-07, VER-04, VER-05, SEC-35, REL-05, REL-06, VER-13,
VER-18, REL-29.
**Grind:** Verify grön på grenens topp. **Kräver Antons ja** (PLAN-MIGRERING § 3: inget till development
utan hans ord; en utkast-PR mergar inget men riktar sig mot development).

### Etapp C: kört inloggat mot riktig backend (agent, Antons beslut om miljö)

Två vägar: den lokala stacken (`scripts/lokal_stack.py --apply`, kräver Docker, disk och minne som
maskinen inte har i dag) eller **Railway-miljön `crm` utökad med egen Postgres, api på grenen `crm` och
bara syntetisk data** (VER-10, VER-11). Seed för CRM:et (VER-03), testplan per vy (VER-08),
kontraktstest mellan förhandsvisningens svar och backendens scheman (VER-07), e2e-test för CRM:et
(VER-06), synk och webhooks mot riktiga testmottagare (VER-15), bilagornas binära väg (SEC-22),
sektionsgrinden i Inställningar (VER-17).
Punkter: VER-01 till VER-03, VER-06 till VER-08, VER-10 till VER-12, VER-15 till VER-17, SEC-22,
KUND-07, UI-40, BES-23.
**Grind:** testplanen genomgången inloggad, varje vy, varje roll (kund, läsare, plattformsadmin,
kundbesök). **Kräver Antons beslut** om testmiljön och hans egen genomgång av ytorna (BES-23).

### Etapp D: säkerhet och juridik (agent bygger, Anton beslutar)

Backendgrindar: demolänkens data bara för plattformsadmin (SEC-08, BES-22), webbpoolens fält och
`webbpool_startad` (SEC-02 till SEC-04, BES-05), driftdata i supportöversikten (SEC-09, BES-06), utskick
under kundbesök (SEC-10, BES-07, SEC-11, BES-08), CRM-API:t för kunder före växlingen (SEC-15, REL-23),
test för proxyns CRM-grenar (SEC-13). Webben: CSP och skydd mot inramning (SEC-33), `robots.txt`
(SEC-34, UI-35, REL-24), förhandsvisningen ska aldrig nå riktiga API:t (UI-29) och inte vara sökbar i
produktion (UI-28), `CRM_FORHANDSVISNING` får aldrig sättas i main eller development (ENV-04, REL-20,
UI-30). Juridik: PUB-avtalet (SEC-29, BES-20), registerförteckningen (SEC-30), gallring och lagringstid
(SEC-28, REL-27, BES-21, DB-12), raderingsverktyget (SEC-27, DB-13), avtalsgrinden (SEC-32, GRIND-04),
API-nycklarnas ägare och logg (SEC-18), bilagornas skanning och säkerhetskopia (SEC-21, DB-11),
cookiesidan (SEC-36), en kunds data när tillgången upphör (X-10), återställning av en kunds data (X-22).
**Grind:** varje backendgrind byggd med test, varje juridisk punkt beslutad av Anton och införd i
`docs/JURIDIK_ATGARDER.md`.

### Etapp E: växlingens kod, bakom flaggor (agent)

Allt som växlingen kräver byggs på `crm` men stängt, så att main kan bära koden utan att något ändras för
kunderna:
- Grinden för kunder bakom en flagga, till exempel `CRM_FOR_KUNDER=1` (UI-14, UI-15, SEC-14).
- Tilläggsgrinden stänger bara Kunder och Data, inte Leads, Support, Översikt och Inställningar (UI-16).
- En flagga per arbetsyta (`workspaces.settings.yta = 'crm' | 'klassisk'`, additiv), så att en kund går
  att flytta fram och tillbaka utan deploy (X-13), med knapp i Admin › kunden.
- Omdirigeringarna i en egen fil, 307 först, med test över hela tabellen, frågeparametrarna bevarade
  (UI-20 till UI-24).
- Startsidan efter inloggning och onboarding, vybytet, adminlayoutens länkar, 404-sidan och appmanifestet
  följer flaggan (UI-17 till UI-19, UI-32, UI-36).
- Backendens länkar till `/admin` fortsätter fungera (UI-25). Länkarna ut från CRM:et till dagens app
  pekas om (UI-26). Kopierad mejllogik slås ihop (UI-27).
- Kundens domän (UI-31), service worker och offline (UI-33), Installera som app (UI-34), hjälpagentens
  kunskap om menyn (UI-37), tvåspråkighetsgrinden för `.ts`-filer (UI-38), navigeringsregistret komplett
  (UI-39).
- En strömbrytare som stänger CRM:ets jobb och API i produktion utan ny kod (REL-31).
Punkter: UI-14 till UI-27, UI-31 till UI-39, SEC-14, REL-31, X-13, BES-03, GRIND-02, GRIND-03, X-05.
**Grind:** med flaggorna av beter sig main exakt som i dag (ett test per flagga), och med dem på når en
testkund hela appen i det nya. **Anton beslutar** BES-03 (tillägg eller standard).

### Etapp F: `crm` in i `development` (Antons merge)

Förutsättningar: etapp B grön, Anton har valt hur grenen går in (REL-28: en PR med merge-commit
föreslås, lager 3 granskat först, REL-29), parallella grenar mot `crm` hanterade (REL-35), development
skyddad (REL-12). Efter merge: jobbet `migrera` och Railway-tjänsten `migrera` gröna, `railway_migrate.py
--env development` säger att inget väntar, `/api/health` grön. CRM-tabellerna i speglingen till
development (DB-10, BES-19, REL-26) och spärren mot att spegelns jobb skickar webhooks eller ärenden
(REL-25, SEC-26). Acceptans inloggad i development, spegeln, som plattformsadmin (REL-34). Hjälpens kund
`snajp-hjalp` finns (REL-21).
Punkter: BES-01, REL-01 till REL-03, REL-12, REL-25, REL-26, REL-28, REL-34, REL-35, REL-21, DB-02,
DB-10, BES-19, SEC-26, JOB-01 till JOB-05.
**Grind:** acceptansen i development klar. **Kräver Antons ord** för PR:en och mergen.

### Etapp G: release till main (Antons merge)

Först en egen release av det som redan ligger på development (REL-04), så att CRM-releasen blir egen.
Sedan release-PR `development` → `main`: kontrollen `releasens migrationer` ska lista exakt 160 till 168
(DB-01, DB-03), mergen läggs på en tid utan Iris-körning (DB-05, VER-14). Railway main: `INTEGRATION_NYCKEL`
på api (ENV-03, SEC-25), `SCB_API_NYCKEL` eller beslut att vänta (ENV-01, REL-19, BES-13),
variabelbaslinjen omläst (ENV-05), `python-multipart` i bygget (ENV-06), Postgres säkerhetskopior och
bilagornas storlek (REL-22, DB-11), kapacitet och sidvikt (X-20, X-21). Återställningsplanen skriven och
prövad i development (REL-09, REL-30), grenskyddet som dokumenten säger (REL-11), Railway väntar på CI
(REL-37). PR-texten med mallens frågor (REL-15).
Punkter: REL-02, REL-04, REL-07 till REL-11, REL-13, REL-15 till REL-19, REL-22, REL-30, REL-37, DB-01,
DB-03, DB-05, DB-11, ENV-01 till ENV-06, SEC-25, VER-14, X-07, X-08, X-16, X-18 till X-21.
**Grind:** main kör den nya koden med flaggorna av, och allt beter sig som före releasen. **Kräver Antons
ord** (§8.1a i CLAUDE.md: varje release mot produktion).

### Etapp H: kunderna (Anton)

Pilot med en eller två namngivna kunder under bestämd tid (X-11), mätpunkter för att växlingen lyckats
(X-12), väg tillbaka per kund (X-13, byggd i etapp E), tillägget per kund (KUND-05, GRIND-02), information
till kunderna (KUND-06), utbildning för supporten och guide för kunderna (X-14), driftbesked till kunder
med integrationer (X-23), övervakning och larm för CRM:ets jobb och API (X-01 till X-04), sökindex
(X-06), tillgänglighet prövad maskinellt (X-15). Befintliga kundlistor, HubSpot och Pipedrive, Buddy
(KUND-02 till KUND-04). Pris och fakturering av tillägget (X-09). Sist: fas 6 i sin helhet, dagens
komponenter bort (REL-33, BES-02).
**Grind:** piloten utvärderad, Anton säger ja till alla kunder.

## 3. Besluten Anton behöver fatta, i den ordning de blockerar

Alla 56 står med id i `vaxling/PUNKTERNA.md` (läget "väntar på Anton"). De som blockerar nästa etapp:

| Blockerar | Beslut | Id | Agentens förslag |
|---|---|---|---|
| B | Får en utkast-PR `crm` → `development` öppnas för att köra CI, utan merge? | REL-14, TEST-02 | Ja: den enda vägen att pröva asyncpg och databastestet utan Docker |
| C | Testmiljö: Railway `crm` med egen Postgres och syntetisk data, eller lokal stack? | VER-10, VER-11 | Railway `crm`: maskinen har inte minnet för Docker och Next samtidigt |
| C | Anton går igenom de nya ytorna själv | BES-23, BES-24 | I förhandsvisningen nu, inloggad efter etapp C |
| D | Demolänkens data bara för plattformsadmin även i backenden | BES-22, SEC-08 | Ja, följer av beslutet 2026-11-29 |
| D | Webbpoolens fält och `webbpool_startad` skalas av för kunder utan bedömning | BES-05, SEC-02 till SEC-04 | Ja, regeln 2026-10-08 kräver det |
| D | Spärr i proxyn för skickande vägar under kundbesök | BES-07, SEC-10 | Ja: banderollen lovar test, dagens app kan skicka riktiga mejl |
| D | CRM-API:t stängt för kunder tills växlingen | REL-23, SEC-15 | Ja, i proxyn, med test |
| D | PUB-avtalet och registerförteckningen med CRM:et | BES-20, SEC-29, SEC-30 | Före första kunddata i CRM:et |
| E | CRM:et som tillägg eller standard när det ersätter appen | BES-03 | Leads, Support, Översikt, Inställningar för alla; Kunder och Data bakom tillägget |
| F | När och hur grenen går in i development (en PR eller flera, bilderna med eller inte) | BES-01, REL-28 | En PR, merge-commit, lager 3 granskat först |
| F | CRM-tabellerna i speglingen till development | BES-19, DB-10 | Ja, med spärr mot webhooks och ärenden från spegeln |
| G | Egen release av det som redan ligger på development först | REL-04 | Ja |
| H | Pilotkunder, tid och mätpunkter | X-11, X-12 | En CRM-kund (Buddy när avtalet finns) och en Leads-kund, två veckor |
| H | Datum och ordning för fas 6 | BES-02 | Efter piloten |

## 4. Hur status förs

- Varje gång en punkt ändrar läge: ändra `lage` i `docs/crm/vaxling/punkter.json`, lägg en rad i punktens
  `logg` (datum, vem, vad, commit), kör `python scripts/crm_vaxling_dokument.py`, och committa båda filerna
  med sökvägarna utskrivna.
- Uppdatera talen under "Läget" överst i den här filen och etappens rad i handoffen.
- En punkt är `klart` först när beviset är skrivet i loggen (commit, test, bild eller kommandots utfall).
- Nya punkter får nästa lediga id i sitt område och samma fält.

## 5. Gränser som gäller hela vägen

- Allt arbete på `crm` (eller en gren från den). **Ingen push till `development` eller `main`** (Antons
  ord 2026-11-29). PR mot `development` och release mot `main` är alltid Antons handgrepp.
- Development-databasen är en spegel av produktionen: ingen lokal server mot den, inga skärmdumpar därifrån.
- Agenten rör aldrig Railway-miljöerna `development` och `main` och läser inte deras databaser. Det som
  kräver en läsning där står som `okänt` och är Antons att kontrollera.
- Migrationer additiva och idempotenta. Ingen migration byter namn efter att den körts någonstans.
