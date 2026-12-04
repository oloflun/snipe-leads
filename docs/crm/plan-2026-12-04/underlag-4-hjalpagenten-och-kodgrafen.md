# Underlag 4: Hjälpagenten, vad den ser, och en graf över kodbasen

Datum: 2026-12-04. Läsande utredning, ingen kod ändrad. Beställningen (Anton, 2026-12-04, ordagrant):
"den interna supportagenten för våra kunder i dashboarden ska kunna se allt som kunden ser, vilken sida
den befinner sig på, se och förstå exakt vad allting gör och ha en djupgående förståelse, undersök om det
går att upprätta en passande graf för kodbasen som den kan ha tillgång till via kunskapsbasen, VIKTIGT att
det görs säkert så ingen utomstående kan komma åt vår kod."

Radnummer gäller arbetsträdet `snajp-crm-dd0d83` (grenen `crm-arbete-anton`) 2026-12-04.

## Sammanfattning

Hjälpagenten är Snajps vanliga supportagent körd under en egen intern kund, `snajp-hjalp`, och den vet i dag
mycket lite om den som frågar: namnet ur profilen, en avsändaradress byggd av användarens id, frågans text,
en frivillig bild och vilken sida kunden står på, översatt till gränssnitt och sidnamn ur en fast tabell.
Den vet inte vilken kund, vilket paket eller vilken roll frågan kommer från, och den ser inga av kundens data.
Det är avsiktligt: alla kunders hjälpfrågor ligger under en och samma kund i systemet, så allt som läggs i
hjälpens prompt hamnar i en gemensam hög, och regel 1 (aldrig kundens nyckel, aldrig `arbetsyta`) finns för
att hjälpens nyckel aldrig ska nå en kunds data. "Se allt som kunden ser" går att uppnå i steg: en lägesbild
utan persondata som Next-servern bygger ur sessionen ryms nästan inom dagens regler, medan läsning i kundens
namn eller skärmens text som den är bryter regel 1 och för in persondata i hjälpens gemensamma loggar.
Kunskapsbasen är en platt artikeltabell utan relationer, så en "graf" måste skrivas ut som artiklar; det finns
redan ett bärande mönster för det (artiklar bundna till källfiler med test som fäller när en knapp byter namn,
och en sidtabell som testas mot ruttkatalogen). Den största säkerhetsfrågan är inte tekniken utan att allt i
hjälpens kunskapsbas ska räknas som läsbart för vem som helst: registreringen är öppen, varje inloggad når
hjälpen, och inget hindrar en kund från att få en artikel återgiven ordagrant. Därför ska källkod, filnamn,
ändpunkter och grindarnas detaljer aldrig ligga där. Min bedömning är att en genererad funktionsgraf på
användarens språk (nivå i), plus en lägesbild utan persondata, ger nästan allt beställningen vill och kan
byggas utan att röra regel 1 och 2; en kodgraf med filnamn hör hemma hos den kodande agenten, inte hos
kundernas hjälp.

---

## 1. Hjälpagenten i dag

### 1.1 Vägen

- Rutan `components/snajp/HjalpRuta.tsx` bär samtalet (`SupportChat` i hjälpläge) och felrapportkortet. Varje
  chattmeddelande skickar texten, en bild och `sida: window.location.pathname.slice(0, 300)`
  (`components/snajp/SupportChat.tsx:727-734`). Felrapportkortet tar sidan en gång när kortet öppnas
  (`HjalpRuta.tsx:569-571`), och kommentaren där säger varför bara sökvägen följer med: söksträngen kan bära
  ett id eller en token.
- Next-vägen `app/api/snajp-support/hjalp/route.ts:36-51` kräver session (`getWorkspaceContext`), bygger
  identiteten på servern och skickar vidare under `SNAJP_KEY_SNAJP_HJALP`.
- All omskrivning sker i `lib/snajp/hjalp.ts`. Chattkroppen blir `message`, `channel: "web"`,
  `customer_email: <användar-id>@kund.snajp.se`, `customer_name` ur profilen, högst en bild, `is_test: false`
  och `sida` rensad till en sökväg (`lib/snajp/hjalp.ts:135-150`, `renSida` `:96-109`). Allt annat i
  klientens kropp kastas.
- Backend: `POST /api/chat` tar fältet `sida` (`snajp-support/app/api/schemas.py:47-63`, chat.py:135, :319,
  :655) och `POST /api/hjalp/samtal` läser tillbaka samtalet, bara för avsändare på `@kund.snajp.se`
  (`snajp-support/app/api/hjalp.py:42-70`). Varje hjälpväg i backenden grindas av `require_hjalp_tenant`
  (`hjalp.py:34-39`), som svarar 404 för alla andra kunders nycklar.

### 1.2 Vad agenten vet om användaren

| Uppgift | Når agenten? | Hur, och källa |
|---|---|---|
| Namn | Ja | `customer_name` ur `profiles.full_name` (`lib/snajp/hjalp.ts:241`), i prompten som "Kund: namn <adress>" (`support_agent.py:1319`) |
| Vem (id) | Ja, som adress | `<användar-id>@kund.snajp.se` (`lib/snajp/hjalp.ts:70-72`) |
| Sidan | Ja, översatt | `snajp_hjalp.plats` gör sökvägen till gränssnitt (Snajp CRM eller den äldre arbetsytan) och sidnamn ur en fast tabell (`snajp-support/app/tenants/snajp_hjalp.py:527-551`); raden "VAR KUNDEN STÅR" läggs i ärendekontexten (`support_agent.py:1346-1352`, `snajp_hjalp.py:554-578`). Sökvägen själv skrivs aldrig in i prompten (`schemas.py:47-51`, testet `test_raden_om_var_kunden_star_bar_aldrig_sokvagen` i `snajp-support/tests/test_snajp_hjalp_kb.py:188`) |
| Gränssnittets artiklar | Ja | `for_ytan` filtrerar bort det andra gränssnittets artiklar (`snajp_hjalp.py:423-433`); sidnamnet läggs till sökfrågan (`sokord`, `:584-588`) |
| Vilken kund (arbetsyta, slug) | Nej, i chatten | Byggs i `hjalpIdentitet` (`lib/snajp/hjalp.ts:239-255`) men används bara i felrapporten (`rapportkropp`, `:173-193`) |
| Paket och tillägg (`products`, `addons`) | Nej | Finns i `DashboardState` (`lib/data/dashboard.ts:24-32`) men skickas inte |
| Roll (ägare, medlem, läsare) | Nej, i chatten | Bara i felrapporten (`lib/snajp/hjalp.ts:163`, `:185`) |
| Testläge, kvar av dagens körningar | Nej | Läses i skalet (`components/crm/app/testlage/kalla.tsx:7-28`) men når inte hjälpen |
| Kundens data (leads, ärenden, körningar) | Nej | Ingen väg finns |
| Det kunden själv bifogar | Ja | En bild går genom bildbeskrivningen in i prompten (`support_agent.py:1100-1103`). Kunden kan alltså redan i dag visa sin skärm frivilligt |

Hjälpen har också agentens vanliga samtalsminne och kundfakta per avsändare (`support_agent.py:1214-1220`,
`:1493-1502`), alltså per användare under hjälpens kund.

### 1.3 Vad den inte får veta, och varför

- **INV-HJALP-001** (`tests/invariants/test_inv_hjalp_001.py:1-21`, `ARCHITECTURE_INVARIANTS.md` strax före
  rad 1301): varje väg under `app/api/snajp-support/hjalp` ska läsa `SNAJP_KEY_SNAJP_HJALP`, får inte nämna
  `proxyAsTenant`, `proxyToBackend`, `apiKeyForTenant` eller `requireSnajpTenant` (`:45`), och ordet
  `arbetsyta` får inte stå i koden (`:101-110`). Skälet i testets huvud: "hjälpens nyckel får aldrig nå en
  kunds data, och kundens nyckel får aldrig nå plattformsärendena" (`:4-6`), och `arbetsyta` hade under
  hjälpens nyckel gett agenten Snajps egna nyckeltal (`:11-12`, `lib/snajp/hjalp.ts:27-28`).
- **INV-HJALP-002** (`ARCHITECTURE_INVARIANTS.md:1301-1319`, `snajp-support/tests/invariants/test_inv_hjalp_002.py:1-15`):
  backendens hjälpvägar når bara hjälpens kund, och domänerna `@kund.snajp.se` och marknadssidans
  `@session.snajp.se` hålls isär.
- Planen (`docs/PLAN-HJALPRUTAN-2026-11-25.md:101-110`): egen kund så att "en anstormning på marknadssidan ska
  inte stänga kundernas hjälp, och den anonyma vägen ska inte kunna nå kundernas samtal". `arbetsyta` tas
  alltid bort, "annars hamnar Snajps egna nyckeltal i svaret" (`:107-110`). Hotbildstabellen `:213-222`.
- En sak planen inte säger rakt ut men koden gör: **alla kunders hjälpfrågor ligger under samma kund**. Därför
  signeras jobb-id:t med användare och arbetsyta, annars hade en kund kunnat läsa en annans fråga och svar
  (`lib/snajp/hjalp.ts:311-326`). Det är den viktigaste bakgrunden för avsnitt 2: allt som läggs i hjälpens
  prompt lagras hos en gemensam intern kund, inte hos kunden det gäller.

### 1.4 Kunskapsbasen, och hur den hålls aktuell

- **Innehåll.** Snajps marknadsartiklar (`snajp_kb.py`, 18 rubriker, utom "Hitta rätt på arbetsytan") plus
  produkthjälp för den äldre arbetsytan (`PRODUKTHJALP`, `snajp_hjalp.py:88`) och för Snajp CRM
  (`PRODUKTHJALP_CRM`, `snajp-support/app/tenants/snajp_hjalp_crm.py:38`). Sammanslagningen står i
  `snajp_hjalp.py:388-394`.
- **Byggs för hand, i kod.** Artiklarna är text i Python-filer, skrivna av agenter och människor. Filen äger
  basen: `egen_kb.synka` lägger till, byter och raderar efter rubrik, och körs vid varje uppstart för de av
  Snajps egna kunder som finns i miljön (`snajp-support/app/tenants/egen_kb.py:1-28`, `:133-155`). Kunden
  `snajp-hjalp` skapas aldrig av uppstarten; det är ett driftsteg (`snajp_hjalp.py:41-56`). Enligt planens
  läge 2026-11-30 fanns kunden och nyckeln ännu inte i någon miljö (`PLAN-HJALPRUTAN:241-242`); om det ändrats
  sedan är inte verifierat.
- **Bara titel, text och kategori synkas** (`egen_kb.py:99-103`). Artiklarnas `kallor` och `etiketter` (filnamn
  och knappnamn) stannar i Python-filen och når varken databasen eller modellen.
- **Aktualiteten vaktas mekaniskt på två sätt.**
  1. Varje CRM-artikel bär `etiketter` och `kallor`; testet kräver att varje etikett står ordagrant i källfilen
     (`snajp_hjalp_crm.py:14-20`, `test_snajp_hjalp_kb.py:89-103`). Byter en knapp namn faller testet.
     Ändras ett flöde utan namnbyte fångas det inte, vilket filen själv säger (`snajp_hjalp_crm.py:18-20`).
  2. Sidtabellen `CRM_SIDOR` (`snajp_hjalp.py:439-482`) prövas mot ruttkatalogen åt båda hållen: varje nyckel
     ska ha en sida, och varje `page.tsx` under `app/(app)/dashboard` och `app/(app)/admin` ska ha ett namn
     (`test_snajp_hjalp_kb.py:118-139`). De nya adresserna från steg 7 (`/dashboard/...`, `/admin/...`) är
     redan inlagda, och de gamla `/crm`-nycklarna översätts (`snajp_hjalp.py:508-517`, `:527-551`).
  Därtill provar `scripts/hjalp_sokprov.py` att kundernas frågor hittar rätt artikel, och vägrar köra om
  sökningen i källan ändrats (`tests/test_hjalp_sokprov.py:26-34`).
- **Dubblering.** `CRM_SIDOR` är en handskriven kopia av namnen i `lib/crm/navigering.ts` och
  `lib/crm/installningar.ts`. Testet prövar att sidorna finns, inte att namnen är desamma som i menyn.

---

## 2. "Se allt som kunden ser"

Gemensamt för alla vägar nedan: prompten till hjälpagenten lagras under kunden `snajp-hjalp` (ärende,
meddelanden, `agent_runs.step_log` som bär användarmeddelandet så som det skickades, enligt
`snajp-support/app/agentcore/insyn.py:12-19`), syns i plattformsadminens spårvy, och behandlas av Vertex AI
inom EU (`docs/JURIDIK_ATGARDER.md:20-21`). DeepSeek får inte köras där data är riktig (`JURIDIK_ATGARDER.md:19`,
`CLAUDE.md` avsnittet Dataskydd). Personnummer maskeras före modellen (`support_agent.py:1321-1326`), men
namn, adresser och mejltext gör det inte.

### a. Sidans nyckel och vyns läge, utan data

- **Det finns till hälften.** Sidan skickas redan. Vyns läge (vald flik inne i en vy, filter, öppen panel)
  skickas inte, och söksträngen klipps bort med flit (`lib/snajp/hjalp.ts:95-109`). Om flikar och filter i
  Snajp CRM ligger i söksträngen eller i komponentens tillstånd är inte verifierat.
- **Kan då svara på:** "vad gör knappen här", "var hittar jag X härifrån", med rätt flik och panel i stället för
  bara sidan.
- **Regler:** inga ändras. Läget måste översättas på servern ur en fast tabell, som sidan i dag, så att
  klientens text aldrig skrivs i prompten. `ChatRequest` får ett nytt fält som måste klassas i
  `lib/snajp/anonymChatt.ts` (`schemas.py:16-18`; `sida` står redan som bara-inloggat fält,
  `lib/snajp/anonymChatt.ts:42-46`).
- **Persondata:** ingen, om läget är nycklar ur en tabell (flikens nyckel, panelens typ), aldrig ett id eller
  ett namn.
- **Godkänner:** ingen särskild; ett vanligt beslut i `docs/BESLUT.md`.

### b. En strukturerad lägesbild utan namn och adresser

- **Exempel:** "Körningar: 1 körning, misslyckad, 34 av 100 leads, felkod X", "Testläge: 9 av 10 körningar
  kvar i dag", "Paket: Leads, tillägg: inga", "Roll: läsare".
- **Det som redan kan bära den:**
  - `DashboardState` har `products`, `addons`, `arLasare`, `arAgare`, `arTestkund`, `vy` och `impersonation`
    (`lib/data/dashboard.ts:24-90`). Det är serverns svar, inte klientens.
  - Testläget och dess koder (`lib/crm/felkoder.ts:278-313`, `components/crm/app/testlage/kalla.tsx`,
    `docs/crm/TESTLAGE.md` § 1).
  - Felkoderna i klartext för synken (`lib/crm/felkoder.ts:12-30`, `:196`, `:237`, `:252`).
  - Rutan för det som pågår (synk, pågående körning, väntande samtal), beställd 2026-12-03
    (`docs/BESLUT.md:136-175`).
  - Ett prejudikat: `arbetsyta_siffror.py` bygger redan ett sifferblock ur kundens egna nyckeltal för den
    inloggade testchatten, under kundens egen nyckel och med blocket som källa för faktagrinden
    (`snajp-support/app/agent/arbetsyta_siffror.py:1-22`).
- **Vem bygger den?** Bygger *klienten* den kan kunden skriva vad som helst i den; den måste då behandlas som
  kundtext och kan inte vara faktakälla. Bygger *Next-servern* den ur sessionen (som `hjalpIdentitet` redan gör
  för roll och vy) är den betrodd. Allt som kräver kundens data (körningens utfall, antal leads) måste läsas i
  kundens namn, och då är vi i väg c för just de uppgifterna.
- **Kan då svara på:** "varför misslyckades min körning", "varför är knappen grå" (roll, testläge, paket),
  "hur många körningar har jag kvar", "varför syns inte Kvitton".
- **Regler:** paket, roll och testläge går att ta ur sessionen utan kundens nyckel; INV-HJALP-001 påverkas inte
  om fälten byggs i `lib/snajp/hjalp.ts` och inte heter `arbetsyta`. Körningens utfall kräver en läsning i
  kundens namn, och då måste INV-HJALP-001 skrivas om med ett avgränsat undantag (en enda läsväg med en
  vitlista av aggregerade fält). Webbplatsbedömningen får aldrig ingå: den är hemlig utom för plattformsadmin,
  Umeå Webdesign och Alunix (`CLAUDE.md`, Projektregler), och hjälpens kund är gemensam för alla.
- **Persondata:** ingen om bilden är tal, koder och lägen. Arbetsytans namn och kundens bransch är inte
  persondata i sig men är kunduppgifter, och de hamnar i hjälpens gemensamma loggar.
- **Godkänner:** Anton, eftersom en invariant och möjligen registerförteckningen berörs (vad hjälpens kund
  lagrar om varje kund).

### c. Läsning på servern i kundens namn

- **Vad det är:** hjälpen anropar backenden med kundens nyckel eller `proxyAsTenant` och läser det kunden ser:
  leads, utkast, ärenden, körningar.
- **Kan då svara på:** allt, också "varför fick Bolaget AB det här utkastet".
- **Regler:** bryter regel 1 rakt av och INV-HJALP-001 (`test_inv_hjalp_001.py:45`, `:74-83`). Det öppnar
  också vägen som tenantgränsen stänger: under hjälpens kund skulle prompten bära en kunds leads och kundmejl,
  och de lagras i `snajp-hjalp`, där alla kunders hjälpsamtal ligger.
- **Persondata:** ja: leadens namn, VD:s adress, ärendenas mejltext (kundens kunders persondata). Det blir en
  ny behandling för ett nytt ändamål (support till kunden i stället för kundens egen agent) och måste in i
  registerförteckningen och troligen i PUB-avtalets beskrivning. Läckan mellan kunder blir möjlig om
  identiteten blandas ihop (adminbesök, `hjalpIdentitet` faller tillbaka till adminens egen arbetsyta när den
  besöktas inte går att slå upp, `lib/snajp/hjalp.ts:229-238`).
- **Godkänner:** Anton, med ett dataskyddsbeslut. Det är inte ett kodbeslut.

### d. Skärmens text som den är (DOM eller skärmbild)

- **Vad det är:** klienten skickar sidans text eller en bild av den med varje fråga.
- **Redan i dag** kan kunden bifoga en bild själv (`lib/snajp/hjalp.ts:139-146`, bildbeskrivningen
  `support_agent.py:1100-1103`). Skillnaden är att det sker utan kundens val.
- **Kan då svara på:** det mesta som syns, men utan att veta vad som ligger bakom.
- **Regler:** strider inte mot bokstaven i INV-HJALP-001 (ingen nyckel byts), men mot syftet: kundens data når
  hjälpens gemensamma kund. Texten kommer ur klienten och är därmed opålitlig (promptinjektion via ett leads
  namn eller ett inkommet mejl som står på skärmen). Webbplatsbedömningen följer med på de skärmar där den
  syns.
- **Persondata:** allt som står på skärmen.
- **Godkänner:** Anton, med samma dataskyddsbeslut som c.

### Vad det betyder för regel 1

Spänningen löses inte av att välja mellan "se allt" och regel 1, utan av vad "se" betyder. Sidan, flikens läge,
paketet, rollen och testläget (a och den sessionsburna delen av b) går att ge agenten utan att röra regeln.
Kundens egna data (c, d och den datadrivna delen av b) kräver att regeln skrivs om och ett dataskyddsbeslut.

---

## 3. "Förstå exakt vad allting gör": en graf i kunskapsbasen

### 3.1 Det som redan beskriver appen, och hur aktuellt det är

| Källa | Vad den är | Aktuell? |
|---|---|---|
| `docs/crm/MIGRERING-FUNKTIONSLISTA.md` | 1 306 numrerade funktioner med plats, fas, backend och läge (`:23-36`) | Nej för läge och adress: alla 1 306 rader står på "inte gjord" (räknat 2026-12-04), platserna står under `/crm` (1 088 träffar) fast adresserna sedan steg 7 är `/dashboard`. Senaste ändring 2026-11-28 |
| `docs/crm/underlag/app-01` till `app-10` | Detaljerad beskrivning per funktion (beteende, gränser, felmeddelanden, roll) av den äldre appen | Skrivna 2026-11-26, om den äldre arbetsytan; beskriver inte Snajp CRM |
| `docs/crm/FLIKJAMFORELSE-2026-12-03.md` | 91 poster, gammalt mot nytt | Färsk, men "Inget är kört inloggat" (`:6`) |
| `docs/crm/TESTLAGE.md` | Testlägets spärrar med radnummer | Färsk (2026-12-03), radnummer kan ha flyttat (`:16`) |
| `docs/crm/API.md`, `docs/crm/openapi.json` | Det publika CRM-API:t | `openapi.json` genereras ur koden och fälls av test om den avviker (`scripts/crm_openapi.py:1-12`) |
| `lib/crm/navigering.ts` | Registret över vyer, vem som ser dem, räknare (`:1-21`, `:52-80`) | Levande kod: sidofält, palett och räknare läser härifrån |
| `lib/crm/installningar.ts`, `lib/crm/felkoder.ts`, `lib/crm/omdirigering.ts`, `lib/crm/adress.ts` | Inställningssektioner, koder i klartext, gamla adresser mot nya | Levande kod |
| `docs/FALTKARTA.md` | Varje fält, var det lagras och var i prompten det hamnar | 2026-11-26 |
| `.agent-context/current/20_CODE_MAP.md` | Tänkt kodkarta | En tom mall från 2026-05-23 (bara kommentarer) |
| `snajp_hjalp_crm.py` | 23 artiklar om Snajp CRM, bundna till källfiler | Vaktad av test (1.4) |

Slutsatsen: de levande registren i `lib/crm/` och de testvaktade artiklarna är aktuella; de stora dokumenten är
det inte, och kodkartan finns inte.

### 3.2 Tre sorters graf, från minst till mest känslig

1. **Funktionsgraf på användarens språk, utan kod.** Noder: vyer, flikar, knappar, lägen, felkoder, gränser
   (tak, testläge), roller och paket. Kanter: "finns på", "kräver paket", "låst för läsare", "leder till",
   "ger felkod". Allt med namnen kunden ser. Det här är vad en supportagent behöver för "vad gör det här" och
   "varför kan jag inte". Det mesta av underlaget finns redan som data: menyregistret, inställningsregistret,
   felkoderna i klartext, testlägets koder och adressöversättningen.
2. **Vyer, anrop, ändpunkter och regler, med filnamn.** Svarar på "vilken ändpunkt anropar knappen" och "vilken
   grind stoppar det här". Värdefullt för den som rättar fel, inte för den som använder appen. Det är en karta
   över angreppsytan: vilka vägar som finns, vilka grindar som sitter var, och var en grind saknas.
3. **Index över källkoden.** Symboler, anropsgraf, kodstycken. Det är koden.

**Var gränsen går.** En supportagent behöver förstå *vad* något gör och *varför* det är spärrat, aldrig *hur*
det är byggt. Nivå 1 räcker för det. Från nivå 2 och uppåt blir innehållet en risk, eftersom allt i hjälpens
kunskapsbas ska räknas som läsbart för en utomstående (avsnitt 4). Nivå 2 och 3 hör hemma hos den kodande
agenten i planens del 6, som redan arbetar i repot (`PLAN-HJALPRUTAN:156-178`).

### 3.3 Kan kunskapsbasen bära noder och relationer?

Nej, bara artiklar. Tabellen `ss_knowledge_base` har titel, text, kategori, vektor och en fulltextkolumn
(`db/migrations/002_snajp_support.sql:60-70`), senare källa, giltighetstid och exempelmärkning (migration 117
och 159). Inga kanter. Sökningen är hybrid vektor och fulltext per kund, under radspärren
(`snajp-support/app/storage/postgres.py:982-1004`, `_scoped` `:296-304`), och agenten får de tre bästa av åtta
kandidater (`scripts/hjalp_sokprov.py:83-86`, `tests/test_hjalp_sokprov.py:28`). I drift är det fulltexten som
körs (`scripts/hjalp_sokprov.py:28-29`).

En graf måste därför skrivas ut som artiklar: en artikel per vy (vad den gör, flikarna, knapparna, vem som ser
den, vad som låser den, vilka koder som kan synas) och korta artiklar per felkod och per gräns. Relationerna
blir meningar ("Kampanjer kräver paketet Leads; en läsare ser den men kan inte starta något"). Det passar
hur sökningen fungerar: en fråga hittar vyns artikel via sidnamnet (`sokord`) och gränssnittet (`for_ytan`).

Kunskaps-API:t (`docs/PLAN-KUNSKAPS-API-2026-12-01.md:12-30`) är byggt för kundernas egna baser (skanning av
webbplats, dokument, luckor) och tillför inga relationer. Inget skript i repot bygger i dag en kodgraf; det som
liknar det är kontextpaketet (tom kodkarta) och `scripts/crm_openapi.py`.

### 3.4 Generera och hålla aktuellt utan handarbete

Mönstret finns redan två gånger i repot: `scripts/crm_openapi.py` skriver en fil ur koden och fäller CI med
`--kontroll` när filen avviker (`scripts/crm_openapi.py:1-12`), och CRM-artiklarnas etiketter fälls när
källan byter namn (`test_snajp_hjalp_kb.py:89-103`). En funktionsgraf kan byggas likadant:

- Ett skript läser registren (`lib/crm/navigering.ts`, `lib/crm/installningar.ts`, `lib/crm/felkoder.ts`,
  `lib/crm/omdirigering.ts`, testlägets koder) och skriver artiklarnas skelett: vy, kategori, vem som ser den,
  koder. TypeScript-registren importerar ikoner och komponenter, så skriptet måste antingen läsa dem
  statiskt eller via ett litet exportsteg; det är inte prövat.
- Det beskrivande innehållet ("vad knappen gör") skrivs fortfarande av en människa eller agent, men skelettet
  avgör vilka artiklar som måste finnas. Ett test fäller när en vy i registret saknar artikel, eller en artikel
  pekar på en vy som inte finns (samma tvåvägsprov som sidtabellen har i dag).
- `CRM_SIDOR` kan då genereras ur samma register i stället för att skrivas för hand.
- Synken vid uppstart (`egen_kb.synka_vid_uppstart`) ser redan till att basen följer filen i varje deploy, så
  ingen extra driftsteg behövs.
- **Inaktualitet** upptäcks på tre nivåer: registret och artiklarna går isär (test), en knapp byter namn
  (etikettestet), ett flöde ändras utan namnbyte (fångas inte i dag; kan delvis fångas om varje artikel bär
  en kontrollsumma av sina källfiler och ett test kräver att artikeln granskas när summan ändras).

---

## 4. Säkerheten

### 4.1 Vem når hjälpens kunskapsbas och svar

- **Varje inloggad användare**, i alla roller och arbetsytor, når hjälpen (vägen kräver bara session,
  `app/api/snajp-support/hjalp/route.ts:37-38`).
- **Registreringen är öppen.** Inloggningssidan har läget Skapa konto (`components/auth/LoginForm.tsx:26`,
  `:186-187`, `:275-281`), och `signUpWithPassword` skapar ett bekräftat konto direkt utan mejlverifiering
  (`lib/actions/auth.ts:208-237`). Om registreringen är avstängd i någon miljö är inte verifierat. Om den är
  öppen kan vem som helst skaffa en inloggning och fråga hjälpen.
- **Den anonyma chatten** når inte `snajp-hjalp`: annan kund och annan nyckel, och `/api/chat/samtal` avvisar
  `@kund.snajp.se` (`hjalp.py:1-17`, INV-HJALP-002). Men `snajp_kb.py`-artiklarna ligger också hos kunden
  `snajp`, som marknadssidans anonyma chatt läser: allt som läggs i `snajp_kb.py` är publikt.
- **Kundisoleringen** i databasen: kunskapsbasen har `tenant_id` och radspärr per kund
  (`db/migrations/003_snajp_multitenant.sql:75-81`), och sökningen går genom `_scoped` (`postgres.py:296-304`).
  En annan kunds nyckel får 404 på hjälpvägarna (`hjalp.py:34-39`).

**Slutsats:** hjälpens kunskapsbas ska behandlas som läsbar för en utomstående. Det är inte en brist i
isoleringen, det är vad en hjälp för kunder är.

### 4.2 Kan en kund få underlaget återgivet ordagrant?

Ja, i praktiken. Skydden som finns är riktade mot annat:

- **Faktagrinden** stoppar påståenden som underlaget *inte* bär: nummer, adresser, tal, löftesord
  (`snajp-support/app/agent/support_faktagrind.py:1-50`). Den hindrar inte att underlaget återges; i nivån
  `ordagrant` byggs svaret till och med av meningar ur källan (`:52-60`).
- **Läckspärren** `_lacker_instruktioner` letar efter våra promptmarkörer ("GLOBALA REGLER",
  `untrusted-data` och liknande, `support_agent.py:505-515`), inte efter artikeltext.
- **Svarslängden** är kanalens tak (`support_agent.py:1317`). Varje fråga får bara de tre bästa artiklarna,
  men en kund kan ställa många frågor.
- **Kundens text** kapslas som opålitlig (`support_agent.py:1321-1326`), vilket försvårar att den tar över
  instruktionerna men inte att den ber om något agenten ändå får ge.

Så länge kunskapsbasen bara innehåller produkthjälp är det här ingen risk. Det blir det i samma stund som något
läggs där som inte får nå en utomstående.

### 4.3 Vägar ut ur systemet

| Väg | Vad som följer med | Källa |
|---|---|---|
| Svaret till kunden | Det agenten väljer ur underlaget | 4.2 |
| Hjälpens ärenden och meddelanden | Kundens fråga, namn, och allt som läggs i prompten | `hjalp.py:58-69` |
| `agent_runs.step_log` | Användarmeddelandet så som det skickades, alltså artiklarna och en eventuell lägesbild | `agentcore/insyn.py:12-19` |
| Adminytans spårvy | Samma, för plattformsadmin | `agentcore/insyn.py:24-26` |
| Förslag till kunskapsbasen | Agentens förslag på artikel efter en lucka, sparas som `agent_suggestions` hos hjälpens kund; en människa godkänner (INV-LEARN-001) | `support_agent.py:2178-2186`, `ARCHITECTURE_INVARIANTS.md:582` |
| Felrapporter | Rapportör, arbetsyta, vy, roll, sidan, de tre fälten, bild; lagras utan `tenant_id` | `lib/snajp/hjalp.ts:157-193`, `docs/FALTKARTA.md:99` |
| Språkmodellens leverantör | Hela prompten. Vertex AI, behandling inom EU; DeepSeek spärrad där data är riktig | `docs/JURIDIK_ATGARDER.md:19-21` |
| GitHub | Ingenting ur hjälpen i dag; planen tillåter bara ärendenummer och teknisk text | `PLAN-HJALPRUTAN:175-176` |

Repot är privat sedan 2026-11-18 (`docs/BESLUT.md:3948-3956`). Planen från 2026-11-25 säger fortfarande att
det är publikt (`PLAN-HJALPRUTAN:252-255`), och beslutet om extern övervakning, också daterat 2026-11-18,
gör det också (`docs/BESLUT.md:4062`, `:4075`); de raderna är inaktuella. Ett privat repo skyddar inte innehåll som kopierats in i
kunskapsbasen.

### 4.4 Det som aldrig får ligga i grafen, oavsett nivå

- Hemligheter, nycklar, miljövariablers namn och värden, Railway- och GitHub-identiteter.
- Källkod, filnamn, ändpunkter, tabellnamn och migrationsnummer (nivå 2 och 3).
- Säkerhetsgrindarnas detaljer: hur tenantgränsen, signeringen av jobb-id, testlägets spärrar, avtalsgrinden
  och proxyn fungerar, och vilka vägar som saknar grind.
- Webbplatsbedömningen och allt som härleds ur den: webbrevision, webbnivå, betyg, brister, webbpoolen och
  länsfördelningen (`CLAUDE.md`, Projektregler). Hjälpens kund är gemensam, så den kan inte grindas per kund.
- Andra kunders namn, webbyråkundernas roll i webbpoolen, demokundernas data.
- Interna priser och marginaler (`snajp_kb.py:10-12` förbjuder redan belopp).
- Plattformsadminens ytor (Plattform › Admin-översikt, Kunder, Paket och avtal, Logg står i dag i `CRM_SIDOR`,
  `snajp_hjalp.py:472-475`, som sidnamn; deras funktion ska inte beskrivas för kunder).

**En mekanisk spärr** kan se ut som exportens grind i plugin-projektet: en vitlista av källor och en scanning
som fäller bygget.

1. Generatorn läser bara en vitlista av register (avsnitt 3.4). Inget annat får bli artikel.
2. Ett test läser varje artikel i `KB_ARTICLES` och fäller på mönster: sökvägar (`lib/`, `app/`,
   `components/`, `snajp-support/`, `.ts`, `.py`, `.tsx`), `/api/`, versala miljövariabelnamn (`SNAJP_KEY_`,
   `_SECRET`, `DATABASE_URL`), ord ur den hemliga webbplatsbedömningen, kundnamn ur en lista, belopp.
3. En träff rättas i källan. Ett undantag läggs aldrig in för att komma förbi grinden.
4. gitleaks kör redan på varje commit (`.github/workflows/verify.yml:115-119`) och fångar hemligheter, men inte
   resten av listan.

### 4.5 Regel 2: kundens text når aldrig en kodande agent direkt

En funktionsgraf (nivå 1) rör inte regel 2: den går från koden till hjälpen, inte från kunden till koden. En
lägesbild (väg b) som följer med en felrapport gör underlaget bättre för den kodande agenten, men den passerar
då samma steg som kundens text: arbetsunderlaget utan namn och kunddata, godkänt av en människa
(`PLAN-HJALPRUTAN:160-164`). Väg c och d skulle bära kunddata in i felrapporten och måste rensas i samma steg.
Lägger man nivå 2 eller 3 i hjälpen uppstår en annan risk: kunden kan ställa frågor om koden och få svar, utan
att någon kodande agent är inblandad.

---

## 5. Vägar framåt

**Upplägg A: funktionsgraf och sessionens lägesbild (försiktigast).**
Ger kunden svar som utgår från exakt sidan, fliken, paketet, rollen och testläget: "knappen är grå för att du
har läsrollen", "Kvitton ingår inte i ert paket", "du har nio provkörningar kvar i dag". Kräver ett skript som
skriver funktionsgrafen som artiklar ur `lib/crm/`-registren, test åt båda hållen och en scanning som fäller
förbjudet innehåll, samt några fält till i `hjalpChattkropp` byggda ur sessionen och översatta på servern ur
fasta tabeller. Inga regler skrivs om; `ChatRequest`-fälten klassas i `anonymChatt.ts`.

**Upplägg B: A plus aggregerad kördata i kundens namn.**
Ger dessutom "din senaste körning stannade på 34 av 100 för att kredittaket nåddes". Kräver en enda läsväg i
kundens namn med en vitlista av aggregerade fält utan namn och adresser (som `arbetsyta_siffror.py`), att
INV-HJALP-001 skrivs om med just det undantaget, och ett beslut om att hjälpens gemensamma kund får lagra
sådana sammanfattningar.

**Upplägg C: full insyn (mest kapabelt).**
Agenten läser kundens data eller skärmen och svarar på frågor om enskilda leads och ärenden. Kräver att regel 1
upphävs för hjälpen, en ny behandling i registerförteckningen och PUB-avtalet, grindning av
webbplatsbedömningen per fråga, och troligen att hjälpsamtalen flyttas från den gemensamma kunden till varje
kunds egen, vilket är en annan arkitektur än planens.

**Frågor Anton måste svara på**
1. Betyder "se allt som kunden ser" att agenten ska veta *var* kunden står och *vad som gäller för kunden*
   (A), eller också *vilka data* kunden tittar på (B eller C)?
2. Får hjälpens gemensamma kund lagra lägesbilder om varje kund (B), och får den lagra kundens data (C)?
3. Ska "graf för kodbasen" läsas som en karta över funktionerna (nivå 1), eller vill du att agenten ska kunna
   svara med filnamn och ändpunkter (nivå 2), med vetskapen att det i så fall kan läsas av den som skaffar ett
   konto?
4. Är den öppna registreringen avsiktlig i produktionen?
5. Ska plattformsadminens sidor alls beskrivas för hjälpagenten, eller bara för adminens egen hjälp?

**Min bedömning:** upplägg A, och B först när en konkret fråga visar att kunderna behöver kördata i svaret.
Skälet: A ger det beställningen beskriver som "vilken sida den befinner sig på" och "förstå exakt vad allting
gör" utan att någon kunds data når en gemensam kund, och utan att något i kunskapsbasen behöver vara hemligt.
"Så ingen utomstående kan komma åt vår kod" uppfylls bäst av att koden aldrig finns där, inte av en grind
framför den. Nivå 2 och 3 är värdefulla för den kodande agenten bakom människan i planens del 6, och där bör de
byggas, om de byggs.

---

## Inte verifierat

- Om kunden `snajp-hjalp` och nyckeln `SNAJP_KEY_SNAJP_HJALP` finns i development eller main i dag (planen sade
  nej 2026-11-30).
- Om registreringen är öppen i produktionen, eller stängd av en inställning jag inte hittat.
- Om flikar, filter och öppna paneler i Snajp CRM ligger i söksträngen eller i komponenternas tillstånd.
- Vilken svarslängd hjälpens webbkanal har i drift.
- Att registren i `lib/crm/` går att läsa från ett skript utan att importera React-komponenter och ikoner.
- Om `agent_suggestions` faktiskt skapas för hjälpens kund i drift, och vem som granskar dem.
- Vilket av de två besluten 2026-11-18 (privat repo, extern övervakning) som skrevs först; övervakningens text
  säger att repot är publikt.
- Inget av detta är kört; allt är läst i koden.
