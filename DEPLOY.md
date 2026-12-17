# Miljöer och driftsättning

Inget deployas genom att någon klickar i en dashboard.

> **LÄS DET HÄR FÖRST.** Repot har **två deploy-kedjor, och bara den ena är
> levande.** Fram till 2026-08-29 gick den döda kedjan fortfarande grön i
> GitHub Actions utan att säga ifrån — den byggde bara en miljö ingen
> använder. Uppmätt 2026-08-23, efter att en push till `development` inte syntes
> någonstans. De två arbetsflödena som gav den falska signalen
> (`deploy-production.yml`, `deploy-development.yml`) är sedan 2026-08-29
> borttagna (§8.3) — kvar är dokumentationen av den döda kedjan nedan, för att
> förklara varför saker fortfarande ser ut som de gör.

## Den levande kedjan: Railway

| | Produktion | Development |
|---|---|---|
| **Gren som deployar** | `railway-main` (tills vidare, se nedan) | **`development`** |
| Tjänster | Railway `web` + `api` | samma, i miljön `development` |
| Databas | Railway Postgres (`main`) | Railway Postgres (`development`) |
| Webb-URL | `web-production-1fe2c.up.railway.app` | `web-development-6c85.up.railway.app` |
| API-URL | `api-production-d7695.up.railway.app` | `api-development-5cc3.up.railway.app` |

URL:erna står i `.env.deploy` som `RAILWAY_{MAIN,DEVELOPMENT}_{WEB,API}_URL`.
Railway-projektet är `b4ec4f98-2d00-4410-bfae-12fb69652d0b`.

### `development` deployar sig själv sedan 2026-08-27

Vi har släppt Vercel helt (se legacy-avsnittet nedan). Railways `deploymentTrigger`
för `web` och `api` i miljön `development` pekade tidigare på grenen
`railway-development` — en spegelgren som fanns bara för att trigga Railway,
och som krävde en andra push varje gång:

```bash
git push origin development
git push origin development:railway-development   # den här raden fanns förut
```

**Det behövs inte längre.** Triggerns `branch`-fält ändrades via Railways
GraphQL-API (`deploymentTriggerUpdate`) från `railway-development` till
`development` direkt. En push till `development` startar nu byggen av `web`
och `api` i Railway-miljön `development` utan mellansteg. `railway-development`
som gren är därmed överflödig för development — den kan lämnas orörd eller
tas bort, inget läser den längre.

**Produktionen (`main`) är omlagd sedan 2026-09-15.** §8.1-ordningen i
`plans/2026-08-28-skarpa-korningar-och-produktion.md` kördes i sin helhet
2026-09-14/15 med Antons godkännande: merge av `railway-main` in i
`development` (`ffda526`), migrationer 043–064 applicerade mot main-databasen,
fast-forward till `railway-main`, PR #11 mergad till `main` av `oloflun`
(grenskyddet kräver code owner-review från det kontot — en PR-författare kan
inte godkänna sin egen), och **båda main-tjänsternas deployment triggers
omlagda via `deploymentTriggerUpdate` till grenen `main` direkt**.

**Releaseflödet är nu:** allt arbete på `development` (deployar sig själv),
release till produktion = PR `development` → `main` som Anton (`oloflun`)
godkänner och mergar — mergen deployar `web` + `api` i main-miljön utan
mellansteg. Migrationerna mot main körs av `.github/workflows/migrera.yml`
när PR:en mergas (se "Migrationer körs mot Railway" nedan); de går
fortfarande att köra för hand före mergen, torrkörning först.

> ## ⛔ `railway-main` är pensionerad
>
> Grenen triggar ingenting längre och ska inte pushas till. Den gamla
> tvåstegskedjan (`git push origin main:railway-main`) stod här som en
> uppmätt FARLIG instruktion i tre veckor — historiken finns i planens §8.1.
> Ser du den kedjan i ett äldre dokument eller en handoff: följ inte den.

Kontrollera grenen innan du felsöker "min ändring syns inte". Det är andra gången samma fälla slog till för development innan den
lagades — `verify_railway.py` bär en kommentar om att `web` byggde fel gren i
tre deployer i rad medan felsökningen letade i byggkontexten. Byggmeddelandet
var sant hela tiden; det beskrev en annan commit.

```bash
python scripts/verify_railway.py     # kontrollerar bland annat trigger-grenen
```

Trigger-configen läses och ändras med `scripts/railway.py` (rå GraphQL-klient,
token ur `.env.deploy`). Exempel — lista aktuell branch för en trigger:

```bash
python scripts/railway.py q \
  'query($p:String!,$e:String!,$s:String!){ deploymentTriggers(projectId:$p,environmentId:$e,serviceId:$s){ edges{ node{ id branch } } } }' \
  '{"p":"b4ec4f98-2d00-4410-bfae-12fb69652d0b","e":"<environmentId>","s":"<serviceId>"}'
```

`environmentId`/`serviceId` för respektive miljö och tjänst står i "Faktiska
identiteter" längst ned i den här filen.

### Driftjobben körs hos Railway (2026-11-23)

Synken, migrationerna och övervakningen går som egna tjänster hos Railway och
är inte längre beroende av GitHub Actions. 2026-11-23 slutade GitHub starta
jobb för repot, och alla tre stod still tills de flyttades.

| Tjänst | Miljö | Gren | Körs | Vad |
|---|---|---|---|---|
| `migrera` | development | `development` | vid deploy som rör `db/migrations/` | migrationskedjan mot development |
| `migrera-main` | main | `main` | vid deploy som rör `db/migrations/` | migrationskedjan mot main |
| `synk` | main | `main` | var tionde minut | speglar main till development |
| `overvakning` | development | `development` | var femtonde minut | kontrollerar produktionens publika adresser, mejlar larm |

- Alla bygger `railway/Dockerfile.drift` och startar `scripts/railway_drift.py <jobb>`.
- Uppsättningen är ett kommando som går att köra om:
  `python scripts/railway_driftjobb.py` (visar läget), `--apply` (skapar det som
  saknas), `--skarp` (slår på skrivningen: `MIGRERA_APPLY`, `SYNK_APPLY`).
  Synkens anslutningar: `python scripts/railway_synk_anslut.py --apply`.
- Utfallet läses med `railway logs --service <tjänst> --environment <miljö>`
  eller i Railway under tjänsten (Deployments, Cron Runs).
- Larmet från `overvakning` går som mejl till `snajpsupport@gmail.com`, högst
  en gång per sex timmar för samma avvikelse. Prov utan att något är nere:
  sätt `SIMULERA_FEL=1` på tjänsten, vänta en körning och ta bort den igen.
- `overvakning` ser sedan 2026-12-01 också webbens `/api/health` och
  `/widget.js`, filen kundernas sajter laddar chattknappen från. Den ser om
  tjänsterna SVARAR, inte om chattsvaren går att ta fram: det larmet går
  inifrån api:t (`snajp-support/app/chattlarm.py`, "Chatten misslyckas ofta",
  högst ett mejl i timmen). Sätt `LOG_FORMAT=json` på `api` för att kunna söka
  på chattens utfall som fält (`handelse=chattsvar`, `utfall`, `ms`, `klass`).
- GitHub-flödena `migrera.yml` och `overvakning.yml` står kvar som en andra
  väg när GitHub går. Migrationerna håller samma rådgivande lås, så de två
  vägarna väntar på varandra. `synk.yml` har inget schema längre.
- Kvar på GitHub: testerna (`verify.yml`, `pr-granskning.yml`) och
  säkerhetsbevakningen, som skriver ärenden och behöver en GitHub-token.

Bakgrund och stegen i detalj: `docs/compliance/synkflytt-plan.md` och
`synkflytt-runbook.md`. Beslutet: `docs/BESLUT.md` 2026-11-23.

### Migrationer körs mot Railway

**Av sig själva sedan 2026-11-16** (`.github/workflows/migrera.yml`), och
sedan 2026-11-23 också av tjänsterna `migrera` och `migrera-main` ovan:

- En push till `development` eller `main` som rör `db/migrations/`
  kör kedjan mot den miljön. Jobbet tar under en minut och Railways bygge
  flera, så schemat ligger före koden. Det är en ordning och ingen grind:
  Railway väntar inte på GitHub Actions. Kontrollera att jobbet `migrera`
  blev grönt.
- Release-PR:en mot `main` visar kontrollen `releasens migrationer`, som visar
  vad releasen bär och fäller om development har okörda migrationer. Sedan
  2026-12-14 körs den på varje push till `development` (efter kedjan) och
  syns på PR:en genom developments senaste commit; se "CI:s hemligheter i
  miljöer" nedan.
- För hand under Actions › migrera › Run workflow (torrkörning eller körning),
  startad från grenen med miljöns namn:
  `gh workflow run migrera.yml --ref main -f miljo=main -f apply=true`.

Skälet: 2026-11-10 kördes migration 115 i development men inte i main, och
synken mellan miljöerna (`synk.yml`) stod röd i sex dagar, eftersom den vägrar
när schemaversionerna skiljer sig. Sedan samma dag får development ligga
före main i synken (`scripts/railway_synk.py`, "Development före main"): en
migration som väntar på nästa release stoppar den inte längre. Main före
development stoppar den fortfarande.

Samma skript för hand:

```bash
python scripts/railway_migrate.py --env development --apply
python scripts/railway_migrate.py --env main --apply
```

**Inte** genom Supabase Management-API:t. Det registrerar sin egen 14-siffriga
version utan motsvarande fil i katalogen, vilket är den dubbla bokföring som
fällt liggaren två gånger. Se `MIGRATIONS-PENDING.md`.

Verifiera alltid som `snajp_web` med `app.user_id` satt — aldrig som `postgres`.
Tabellägaren kringgår RLS utan att något syns i en diff.

### CI:s hemligheter i miljöer, och skyddet på `development` (steg S3) ▸ Anton

Arbetsflödena läser sedan ändringen 2026-12-14 sina hemligheter ur två miljöer
hos GitHub i stället för ur repot: `drift-development` (bara grenen
`development` når den) och `drift-main` (bara `main`). Inget jobb som kör en
ändringsbegärans kod har en hemlighet eller skrivrätt: Verify har läsrätt,
dödmanskontrollerna och säkerhetsbevakningens reserv körs i jobbet `bevakning`
på push, och `releasens migrationer` körs på push till `development`. Synken
för hand startas från main (`gh workflow run synk.yml --ref main`), migrera för
hand från grenen med miljöns namn. Vilken hemlighet som går till vilken miljö
avgör `scripts/ci_hemligheter_till_miljoer.py` ur repots hemligheter i dag.

Ändringen i `.github/workflows/` ligger i ändringsbegäran #149 (grenen
`ka/autonom-supportagent` mot `development`). Den anger miljöerna, och en miljö som
inte finns skapas av GitHub utan grenregel när ett jobb nämner den. Kör därför
steg 1 före ihopslagningen. Slås ändringen ihop först är det ofarligt så länge
repohemligheten `ENV_DEPLOY` finns kvar: jobben läser den tills miljön har en egen,
och skriptet ger en miljö som GitHub redan skapat sin grenregel i efterhand.

1. **Miljöerna skapas**, med sin enda gren, före ihopslagningen av #149:
   `python scripts/ci_hemligheter_till_miljoer.py` visar planen,
   `python scripts/ci_hemligheter_till_miljoer.py --apply` skapar dem. Inga värden sätts.
2. **Hemligheterna sätts.** Sätt först de smala i repot om de saknas, så att den breda
   `ENV_DEPLOY` (som bär mains lösenord) bara behövs i `drift-main`:
   `gh secret set RAILWAY_DEVELOPMENT_PG_PASSWORD --repo oloflun/snipe-leads` och likadant för
   `_HOST`, `_PORT`, mains tre och `SCHEMA_LASNYCKEL` (`docs/compliance/synkflytt-runbook.md`,
   steg 10b). Skriptet listar de som saknas. Kör sedan skriptet igen: det skriver ett kommando
   per hemlighet och miljö, till exempel
   `gh secret set RAILWAY_MAIN_PG_PASSWORD --repo oloflun/snipe-leads --env drift-main`, och `gh`
   frågar efter värdet med dold inmatning. Värdena står i `.env.deploy`. Lägg dem aldrig som
   argument. **`ENV_DEPLOY` är hela filen och klistras aldrig in**: frågan tar bara första raden,
   och då faller nästa migrering. Kör dess kommando i Git Bash, i katalogen där `.env.deploy` ligger:
   `gh secret set ENV_DEPLOY --repo oloflun/snipe-leads --env drift-main < .env.deploy`. Inte i
   Windows PowerShell 5.1, som saknar `<` och kodar om en pipe.
3. **Ändringen slås ihop** till `development`. Se att `migrera` (kontrollen
   `releasens migrationer`) och `Verify` går gröna på pushen. Därefter tas
   repohemligheterna bort:
   `python scripts/ci_hemligheter_till_miljoer.py --ta-bort-repohemligheter --apply`.
   Skriptet tar bara bort en hemlighet som finns i varje miljö den ska till, och
   bara när miljöernas grenregler är de rätta.
4. **Grenskyddet på `development` slås på** (Settings › Rules › Rulesets, mål
   `development`): radering och force push spärrade, ändringsbegäran krävs, och
   kontrollerna `Verify` och `säkerhets- och AI-frågan besvarad` måste vara gröna.
   `releasens migrationer` krävs inte där: den körs efter pushen, inte på
   ändringsbegäran. Om du och Sebbe ska kunna pusha direkt behöver ni stå på
   undantagslistan. Det är ditt val.

`drift-main` har ingen granskare som måste godkänna: med en sådan skulle
migrationerna efter release-mergen vänta på ett godkännande, och i dag går de
direkt. Vill du ha det steget läggs det till under miljöns inställningar.
Miljöhemligheter kräver ett publikt repo eller en betald plan hos GitHub.

---

## Den döda kedjan: Vercel + Render + Supabase

Beskrivs längre ner i den här filen och i avsnitten om Render, Vercel och
Supabase-grenar. **Den driver ingenting längre.** Avsnitten står kvar för att de
förklarar varför saker ser ut som de gör, inte för att de beskriver hur något
deployas i dag.

**Render är avvecklat och bortplockat ur repot 2026-11-18** (blueprinten,
driftkontrollen och skrivvägen i `scripts/keys.py`, se `docs/BESLUT.md`). Använd
inte Render till något.

Två konkreta konsekvenser som annars ser ut som buggar:

* `.github/workflows/deploy-production.yml` deployade en Vercel-förhandsvisning
  mot den döda stacken på varje push till `main` och gick **grönt** — en falsk
  hälsosignal, eftersom den aldrig nådde produkten. Borttagen 2026-08-29 (§8.3
  i `plans/2026-08-28-skarpa-korningar-och-produktion.md`).
* `.github/workflows/deploy-development.yml` gjorde samma sak för
  `development` fram till 2026-08-25, då den byttes till att i stället spegla
  `development` → `railway-development` (se ovan). Den speglingen blev själv
  överflödig 2026-08-27 när `development`s trigger lades om till att lyssna på
  `development` direkt — och filen, vars enda uppgift var speglingssteget, är
  därför också borttagen 2026-08-29.
* Vercel-previewen läser Supabase-grenen `development`, som står i
  `MIGRATIONS_FAILED` sedan 2026-08-15. Inloggning där ger
  `CallbackRouteError` — `authorize` i `lib/auth.ts` kastar mot en databas som
  saknar halva schemat. Det är inte ett kodfel och ska inte felsökas som ett.

Skrivvägarna från repot till den döda kedjan är borttagna: `onboard_tenant.py`
skriver inte längre till Vercel, och `keys.py` har sedan 2026-11-18 varken
Render-push eller Vercels push och pull.

---

## PROJEKTREGEL: development-databasen är en spegel av produktionen

Gäller **Railway-miljön `development`**, som bär en spegelmarkör (`mirror_meta`)
och kontrolleras av `verify_railway.py`. Regeln följde med från Supabase-grenen
och gäller oförändrad — bara databasen under den har bytts.

**Varför:** en ändring ska gå att utvärdera med allt annat lika. En tom databas
testar bara att koden startar — inte att den fungerar mot verklig datamängd,
riktiga tenants och de kanttillfällen som bara finns i verklig data. Skiljer sig
underlaget går skillnaden i utfall inte att tillskriva ändringen.

**Konsekvensen, som måste stå skriven:** miljön innehåller därmed **riktiga
kunders ärenden, mejladresser och kunskapsbaser**. Den ska behandlas med samma
sekretess som produktionen:

- Inga länkar till `web-development-6c85.up.railway.app` för utomstående.
- Inga skärmdumpar med kunddata i chattar, ärenden eller dokument.
- Samma personkrets som har åtkomst till produktionen, ingen bredare.
- Peka inte en lokal utvecklingsserver mot den. Kör `scripts/lokal_stack.py`
  i stället — den reser hela kedjan från noll mot en tom lokal databas.

`main` får ALDRIG en spegelmarkör. Den är målets kännetecken; dyker den upp där
har riktningen vänts.

### Main är sanningen i allt (Anton 2026-12-07)

Synken (`scripts/railway_synk.py`, tjänsten `synk` var tionde minut) speglar
varje kund i main, med körningar och ärenden (`SYNK`) och kundens uppsättning
(`KONFIG`). Hemligheter och kopplingar speglas aldrig (`EJ_SPEGLAS`).

- Arbetsytans nyckel mot backenden speglas (`workspace_tenant_keys`), och synken
  ger den en rad i developments `ss_api_keys` (`sakra_arbetsytenycklar`), så att
  en kund som kommit till i main går att öppna i development. Utan raden svarar
  development "Ogiltig API-nyckel" på kundens alla sidor (Buddy 2026-12-11).
  Kundernas egna integrationsnycklar speglas aldrig.
- En ändring i development står kvar i 48 timmar från ändringen, sedan skriver
  main över den. En rad eller kund som bara finns i development raderas efter
  samma tid. Ändrar main raden först vinner main direkt.
- Kunskapsbaserna för Snajps egna kunder (`snajp` och hjälpens `snajp-hjalp`)
  speglas inte (2026-12-17). De ägs av filerna och synkas av varje miljös `api`
  vid uppstart (`app/tenants/egen_kb.py`), så development bär grenens artiklar.
  Synktjänsten kör från `main`: undantaget verkar först när det är släppt dit.
  Till dess lägger synken tillbaka mains äldre rader bredvid developments inom
  tio minuter, och raderar developments rader 48 timmar efter senaste deployen.
  Prova hjälpens svar i development direkt efter en deploy och räkna med mains
  gamla artiklar bredvid.
- Längre test: `python scripts/spegel_behall.py --kund <slug> --dagar 5 --skal "..."`
  (eller `--alla`), högst 14 dagar åt gången. `--lista` visar förlängningarna,
  `--avsluta` gör kunden lik main vid nästa synk.
- Synken för hand, torrkörning först: `python scripts/railway_synk.py`, sedan
  `--apply` (lägg till `--kopia` för en kopia av tabellerna i development innan
  något skrivs över).
- Tjänsten `synk` kör koden från grenen `main`: den nya regeln går därifrån
  först efter releasen. Fram till dess körs den för hand.

---

## Migrationskedjan är självbärande sedan `000_base_schema.sql`

`db/migrations/000_base_schema.sql` innehåller dashboardens grundtabeller
(`workspaces`, `profiles`, `business_contexts` …). Den finns för att kedjan inte
var självbärande: `001` och framåt förutsätter att `workspaces` finns, men den
skapades bara av `supabase/schema.sql` — som ingen migrationsmekanism kör.

Det märktes först när den första preview-grenen skapades: Supabase replayar
`migrations/`, och grenen fick `ss_tenants` (från `002`) men **inte**
`workspaces`. Ett halvt schema som såg ut att vara helt. Samma lucka gällde
varje framtida gren och varje återställning från noll.

`000` är idempotent — `create table if not exists` och `drop policy if exists`
före varje `create policy` — så den är en no-op mot en databas som redan har
tabellerna.

---

## Render

> **AVVECKLAT 2026-11-18.** Render fyller ingen funktion. Blueprinten
> (`snajp-support/render.yaml`), driftkontrollen (`scripts/verify_render.py`)
> och skrivvägen i `scripts/keys.py` är borttagna ur repot, och pingen som höll
> tjänsten vaken togs bort 2026-11-17. Tjänsterna hos Render stängs och raderas
> av ägaren (`docs/BESLUT.md`). Återskapa inget av det: driften ligger på
> Railway, se "Den levande kedjan" högst upp. Lärdomen om byggkontexten lever
> kvar i `INV-DEPLOY-001` och `INV-DEPLOY-002`.

---

## Vercel

> **LEGACY — driver ingenting i dag.** Produkten deployas från Railway; se
> "Den levande kedjan" högst upp. Avsnittet står kvar för att det förklarar
> varför saker ser ut som de gör, inte för att beskriva hur något deployas nu.

Variabler sätts **per scope**. `vercel env add <namn> preview`.

Efter Auth.js-bytet (`3c2cb2b`) är de kritiska Preview-variablerna:

`AUTH_SECRET` — signerar sessions-JWT:n. Utan den är ALLA oinloggade: proxyn
redirectar `/dashboard` → `/login` (fail-closed) och inloggningen svarar med en
konfig-felsträng i stället för en generisk 500. Generera: `openssl rand -base64 32`.

`DATABASE_URL` — pooler-värdet för Postgres (se fälla 3 nedan). PER MILJÖ:
preview pekar på preview-grenens databas, production på produktionsdatabasen.
Utan den kastar `lib/db.ts` och inloggningen 500:ar.

Sedan de som redan fanns: `SNAJP_SUPPORT_URL`, `SNAJP_INTERNAL_API_KEY`,
`SNAJP_MASTER_API_KEY` (backend-proxy + admin), `OPENAI_API_KEY` (email-studio,
simulerar utan), `AUTH_GOOGLE_ID` / `AUTH_MICROSOFT_ENTRA_ID_ID` (SSO, valfria).

De gamla Supabase-auth-variablerna (`NEXT_PUBLIC_SUPABASE_URL`,
`NEXT_PUBLIC_SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`,
`NEXT_PUBLIC_SITE_URL`) konsumeras INTE längre av frontenden — Supabase-klienten
är borttagen i Auth.js-bytet.

### `NEXT_PUBLIC_SITE_URL` är fällan

Den läses i `lib/actions/auth.ts` med defaulten `http://localhost:3000` och
**bakas in vid build**, inte vid runtime. Tre konsekvenser:

1. Sätts den inte i Preview-scopet ärvs produktionsvärdet, och varje magic link
   och lösenordsåterställning från previewen skickar användaren till
   **produktionssajten**.
2. Sätts den inte alls hamnar de på `localhost:3000`.
3. Den går inte att ändra efter deploy utan ombyggnad.

Använd den **stabila grenaliasen**
(`https://snajp-git-development-olofluns-projects.vercel.app`), inte
deployment-URL:en som byts vid varje push.

Supabase Auth → URL Configuration i **preview-grenens** projekt måste lista
`<grenalias>/auth/callback`, annars avvisas varje inloggningsredirect.

### Saknas Supabase-env står auth-grinden helt öppen

`hasServerSupabaseEnv()` gör att `proxy.ts` **står åt sidan** i stället för att
kasta — det var medvetet, eftersom ett kast tog ner de publika sidorna. Men
följden är att `/dashboard/*` och `/settings/*` inte grindas alls när
variablerna saknas. Alla tre Supabase-variablerna måste sättas i preview.

---

## Känd begränsning: kundytor går inte att testa på `.vercel.app`

> **LEGACY — driver ingenting i dag.** Produkten deployas från Railway; se
> "Den levande kedjan" högst upp. Avsnittet står kvar för att det förklarar
> varför saker ser ut som de gör, inte för att beskriva hur något deployas nu.

`tenantSlugFromHost()` (`lib/tenants/index.ts`) returnerar medvetet `null` för
allt som slutar på `.vercel.app`, eftersom preview-URL:er har formen
`snajp-git-branch-team.vercel.app` där första etiketten inte är en kund.

Kundspecifika ytor kräver alltså en egen wildcard-domän för att kunna testas i
preview. Dokumenterat i stället för kringgått.

---

## Email Studio behöver en modellnyckel på WEBB-tjänsten

Åtgärderna i Email Studio (Kortare, Skriv om, Förbättra, Personalisera,
Översätt, Uppföljning, Analysera, A/B) körs av `app/api/email-studio/route.ts`,
alltså i Next-appen — **inte** av agent-backenden. Nyckeln måste därför ligga på
`web`, inte bara på `api`.

Så var det inte. Uppmätt 2026-08-23 saknades `OPENAI_API_KEY` på `web` i båda
miljöerna, och routen föll då till sitt simuleringsläge. Följden var att varje
**inloggad, betalande** kund fick mallgenererad text med `success: true` och
ingenting som sa att den inte kom från en modell. Åtgärderna tog noll sekunder,
vilket var det enda som avslöjade det.

| Variabel | Tjänst | Betydelse |
|---|---|---|
| `OPENAI_API_KEY` | `web` | Används först när den finns |
| `DEEPSEEK_API_KEY` | `web` | Används annars, mot `https://api.deepseek.com` |
| `EMAIL_STUDIO_MODEL` | `web` | Valfri. Default `gpt-4o-mini` / `deepseek-chat` |

DeepSeek talar OpenAI-protokollet och är vad agenterna redan kör mot, så
projektet betalar inte för en ny leverantör. Nyckeln är kopierad från `api` till
`web` i båda miljöerna.

**Saknas båda simulerar routen fortfarande** — men svaret bär nu `simulated:
true` och editorn skriver "Exempelsvar" ovanför resultatet. Ta inte bort den
markeringen: utan den går ett simulerat svar inte att skilja från agentens
arbete.

**Anonyma anrop simuleras ALLTID**, oavsett vilka nycklar som finns. Det är den
raden som gör att marknadssidans knappar fungerar utan att en oinloggad kan
bränna nyckeln (INV-SEC-010). Den kontrollen får inte tas bort.

## Prioriterat mejl vid eskalering — kräver ett app-lösenord ▸ Anton

När support, bokföring eller leads lämnar över ett ärende till en människa går
ett mejl till `snajpsupport@gmail.com` med `[PRIORITERAT]` i ämnesraden och en
direktlänk in i adminvyn. Sändvägen är `app/notifications/prioriterat_mejl.py` — ETT
konto för hela plattformen, inte per kund, och ingenting med kundutskick att
göra. Det är ett mejl, inte ett larmsystem: ingen sida övervakas och ingen jour
väcks.

| Variabel | Tjänst | Betydelse |
|---|---|---|
| `INTERNLARM_SMTP_ANVANDARE` | `api` | `snajpsupport@gmail.com` |
| `INTERNLARM_SMTP_LOSENORD` | `api` | **App-lösenord**, 16 tecken — inte kontolösenordet |
| `PUBLIC_BASE_URL` | `api` | Utan den bygger mejlet ingen länk in i adminvyn — och ingen avregistreringslänk i kallmejl (se nedan) |

**Lösenordet är inte kontolösenordet.** Ett Gmail med tvåstegsverifiering kan
inte logga in på SMTP med det. Ett app-specifikt lösenord skapas under
Google-kontots säkerhetsinställningar → *Appspecifika lösenord*, och kräver att
tvåstegsverifiering redan är påslagen. Nycklar och lösenord är undantaget i
`CLAUDE.md` — det här är din hand, inte agentens.

Variabelnamnen bär fortfarande `INTERNLARM_`. De behålls med flit: de står i
Railway och här, och att döpa om dem är en driftändring — inte en omdöpning i
koden.

`PUBLIC_BASE_URL` står redan som en post i
[`docs/JURIDIK_ATGARDER.md`](docs/JURIDIK_ATGARDER.md) (avregistreringslänken
behöver den). Mejlet är alltså ett andra skäl att sätta samma variabel, inte ett
nytt.

**Om namnet:** koden läser sedan 2026-09-20 BÅDA formerna `PUBLIC_BASE_URL`
och `PUBLIK_BAS_URL` (alias i `snajp-support/app/config.py`). Fram till dess
lästes bara den svenska formen — den engelska, som stod här och i Railway,
gjorde ingenting, så utskicksfoten kunde aldrig byggas och send_guard hade
blockerat varje kallmejl. Värdet ska peka på **Next-appen** (webben), inte på
API:t: det är webben som renderar `/avregistrera/<token>`. I `development`:
`https://web-development-6c85.up.railway.app`.

**En ren origin, inget annat (sedan P3, 2026-12-06).** Foten skriver den korta
länken `<PUBLIC_BASE_URL>/a/<kod>`, regel 2 i send_guard godtar bara den värden,
och `List-Unsubscribe` byggs av samma adress. Värdet ska därför vara
`https://<värd>` utan sökväg, fråga eller ankare: med `https://x.se/app`
stoppar regel 2 varje kallmejl. `scripts/publik_bas_url.py` vägrar en sådan
adress och varnar när den som står i Railway är en.

## Kundernas avsändare: `SNAJP_AVSANDARDOMAN` (P2, 2026-12-05) ▸ Anton

Sedan P2 går ett leadsmejl aldrig från plattformens adress (INV-AVS-001). Varje kund
skickar från en egen verifierad domän eller från sin Snajp-adress (`<kund>@<domänen>`).
Domänens namn står inte i koden. **P2 får inte nå main innan stegen nedan är gjorda:**
utan dem stannar varje kund som saknar egen verifierad domän.

1. Köp avsändardomänen (en egen domän, inte plattformens: en ny domän har inget rykte
   och ska inte dra ner snajp.se).
2. Lägg till och verifiera den hos Resend (SPF, DKIM, DMARC).
3. Kör migration 186 (torrkörning först): `python scripts/railway_migrate.py --env <miljö> --apply`.
4. Sätt variablerna på tjänsten `api`:

| Variabel | Betydelse |
|---|---|
| `SNAJP_AVSANDARDOMAN` | Domänen för kundernas Snajp-adresser. Tom: valet Snajp-adress är inte tillgängligt och utskick som skulle gått därifrån stoppas med kravet Avsändare saknas |
| `SNAJP_SVARSDOMAN` | Valfri. Domänen i svarsadresserna `<kod>@<domänen>`. Tom: `svar.<avsändardomänen>` |
| `SNAJP_SVAR_IMAP_HOST`, `SNAJP_SVAR_IMAP_USER`, `SNAJP_SVAR_IMAP_PASSWORD` | Valfria, alla tre eller ingen. Brevlådan som tar emot allt på svarsdomänen (MX och en catch-all). Saknas någon är mottagningen av: svaren går då till kundens inkorg eller vidare-adress och syns inte i Snajp, och ingen svarsadress med kod sätts |
| `SNAJP_ADRESS_DAGSTAK` | Gemensamt tak per svensk kalenderdag för alla kunders utskick från Snajp-adresser. Standard 50. Håll det lågt de första veckorna. 0 stoppar alla utskick från Snajp-adresser |
| `INBOX_POLL_SECONDS` | Måste vara större än 0 för att mottagningen ska vara på. Bara inkorgspollern läser svarsbrevlådan (minst var 30:e sekund); med 0 räknas mottagningen som av även när brevlådans tre variabler finns, och ingen svarsadress med kod sätts (`avsandare.mottagning_pa`) |

**DNS för svaren.** Svarsdomänen (`svar.<avsändardomänen>` om inget annat är satt)
behöver en MX-post till brevlådans leverantör och en catch-all, så att varje
`<kod>@<svarsdomänen>` landar i samma brevlåda. **Avsändardomänens rot behöver också
en MX-post till samma brevlåda:** en mottagare som svarar till From i stället för
Reply-To, eller skriver till en kunds Snajp-adress, skriver till
`<kund>@<avsändardomänen>`. Utan MX på roten studsar de mejlen. Med MX skickas de vidare
till kunden (svarsmottagning.py, fall 2), men bara när brevlådans server satt ett
`Authentication-Results` överst med `dmarc=pass` eller `spf=pass` för avsändarens domän
(Gmail och Microsoft 365 gör det; en leverantör som inte gör det får aldrig något
vidaresänt). SPF, DKIM och DMARC hos Resend gäller avsändningen och påverkar inte MX.

**Adressen.** Snajp-adressen byggs av företagsnamnet när den skapas (`Företaget AB` blir
`foretaget@<domänen>`, `avsandare.lokaldel_ur_namn`), med kontot eller vid första läsningen
av sidan Mejl. En bestämd adress (Buddy 2026-12-07: `buddy@`) sätts i förväg med
`python scripts/snajpadress.py --env <miljö> --kund <slug> --doman <domänen> --adress buddy`
(torrkörning, sedan `--apply`; `--lista` visar alla). Tjänsten tar den raden när domänen slås
på och skapar ingen ny. En adress som skickat mejl byts aldrig. Mejlvalet och vidare-adressen
gör kunden själv under Inställningar › Mejl.

**Svarsbrevlådan gallras.** Ett svar som sparats hos kunden och vars kopia gått ut, och en
dublett, raderas ur brevlådan samma varv. Allt annat Snajp läst (okänd kod, nekad avsändare,
en kopia som inte gick ut, ett mejl som skickats vidare men aldrig sparas, Snajps egen kopia
som kommit tillbaka) står kvar som läst och raderas efter 30 dagar
(`svarsmottagning.GALLRING_DAGAR`). **Olästa mejl raderas aldrig**: gallringen söker bara
lästa (`SEEN BEFORE`), och den körs bara efter ett varv där hämtningen gick igenom och inga
olästa återstod (ett varv hämtar högst `MAX_MESSAGES_PER_SYNC`). Ett mejl vars mottagning
föll står kvar oläst och prövas igen. Brevlådan är alltså inget arkiv: svaret självt står i
databasen, som har sin egen gallring (`docs/compliance/datamangder.md` § 4).

**När variablerna tas bort:**

- `SNAJP_AVSANDARDOMAN` tom: valet Snajp-adress försvinner ur ytan, och varje kund som
  valt det får kravet Avsändare saknas. Deras utskick står kvar i kön, inget skickas
  från någon annan adress, och Kom igång och Godkänn visar kravet. Kunder med egen
  domän eller kopplad inkorg påverkas inte.
- `SNAJP_SVAR_IMAP_*` eller `INBOX_POLL_SECONDS` borttagna: mottagningen är av. Nya
  utskick får ingen svarsadress med kod; svaren går till kundens inkorg eller
  vidare-adress. Svar på mejl som redan gått ut med kod landar fortfarande i
  brevlådan (MX står kvar) men läses inte. De står olästa, gallras aldrig (gallringen tar
  bara lästa) och hämtas när mottagningen är på igen, några per varv tills inga återstår.
- `SNAJP_SVARSDOMAN` bytt: svarsadresserna på redan skickade mejl pekar på den gamla
  domänen. Låt dess MX stå kvar till samma brevlåda tills de trådarna svalnat.
- `SNAJP_ADRESS_DAGSTAK=0`: alla utskick från Snajp-adresser stannar i kön med skälet
  dagstaket, och går ut när taket höjs.

Befintliga kunder med en verifierad domän eller en aktiv inkorg får sitt val ifyllt av
migrationen. Övriga får rutan Välj hur ni skickar vid nästa inloggning, och deras
utskick står kvar i kön tills valet är gjort. Brevlådans leverantör ska in i
registerförteckningen innan mottagningen slås på (`docs/registerforteckning.md`, A2).

## Kundvänd utgående SMTP (leads-utskick + godkända supportsvar)

Sändvägen är opt-in: utan alla tre variablerna nedan väljer backenden
`LoggingSendProvider`, ingenting skickas, och `/health/ready` visar
"Ingen riktig sändväg". Halvsatt räknas som osatt (loggas som varning).
ETT konto för hela plattformen i v1 — per-tenant-avsändare är Del F.
(Sedan P2, 2026-12-05: leadsutskicken tar aldrig `SMTP_FROM`. Avsändaren kommer ur
`ss_avsandare`, se Kundernas avsändare ovan. `SMTP_FROM` gäller plattformens egna mejl.)

| Variabel | Tjänst | Betydelse |
|---|---|---|
| `SMTP_HOST` | `api` | t.ex. `smtp.gmail.com` |
| `SMTP_PORT` | `api` | 587 (STARTTLS, default) eller 465 (implicit TLS) |
| `SMTP_USER` | `api` | Kontot som loggar in |
| `SMTP_PASSWORD` | `api` | **App-lösenord** — samma regel som internlarmet |
| `SMTP_FROM` | `api` | Avsändaradress i From:. Tom => `SMTP_USER` |
| `SMTP_FROM_NAME` | `api` | Visningsnamn, valfritt |

### Railway blockerar SMTP — MÄTT 2026-08-28, läs det här först

Verifierat inifrån den körande containern med `GET /api/admin/sandvag`
(master-nyckel): portarna 587, 465 och 2525 ger alla timeout ut mot
smtp.gmail.com. Kör den endpointen innan någon felsöker ett SMTP-lösenord.

Railway släpper igenom utgående SMTP (portarna 25/465/587/2525) **bara på Pro
och uppåt**. Projektet `brave-passion` ligger på `trial`, så SMTP-vägen kan
inte fungera i drift oavsett hur rätt uppgifterna är — containern får
`Network is unreachable`. Samma blockering fanns på Render och löstes
2026-07-30 (commit `0d3ac1d`).

**Vägen som fungerar på nuvarande plan är Resend över HTTPS:**

| Variabel | Tjänst | Betydelse |
|---|---|---|
| `RESEND_API_KEY` | `api` | Nyckeln från resend.com. Ensam räcker den — kanalen väljs automatiskt |
| `SMTP_FROM` | `api` | Avsändaradress, t.ex. `hej@snajp.se`. Måste ligga på en domän som är **verifierad hos Resend** |
| `SMTP_FROM_NAME` | `api` | Visningsnamn, t.ex. `Snajp` |
| `EMAIL_PROVIDER` | `api` | Valfri. Tom = auto. `smtp` tvingar SMTP-vägen för mätning |

Tre steg: skapa konto på resend.com, lägg till `snajp.se` och för in de tre
DNS-posterna Resend visar hos Loopia (DKIM + SPF + return-path), och sätt
`RESEND_API_KEY` i Railway. Domänverifieringen ger DKIM-signering, alltså
bättre leveransbarhet än både Gmail och en delad SMTP-brevlåda — och den löser
samtidigt att `hej@snajp.se` måste vara en riktig avsändare.

Gratisnivån är 3 000 mejl/månad och 100/dag, vilket rymmer paketens 300
mejl/månad med marginal.

**Sätt dem med skriptet, inte för hand:**

```bash
python scripts/smtp_konfig.py --env development            # visa läget
python scripts/smtp_konfig.py --env development --apply    # testa inloggning + sätt
```

Skriptet loggar in på SMTP-servern INNAN det rör Railway. Ett fel lösenord
ger annars inget felmeddelande vid deploy — bara mejl som tyst inte går fram.
Lösenordet läses med `getpass` och skrivs aldrig ut.

**Kontot måste ligga hos Loopia.** `snajp.se` har SPF-posten
`v=spf1 include:spf.loopia.se -all`, och `-all` är ett HÅRT avslag: bara
Loopias servrar får skicka som @snajp.se. Ett Gmail-konto med
`From: hej@snajp.se` skulle inte hamna i skräpposten — det skulle avvisas.
Brevlådan skapas i Loopias kundzon under E-post (LoopiaAPI-uppgifterna i
`.env.deploy` är tomma, och ett kontolösenord kräver en människa ändå).
Utgående server: `mailcluster.loopia.se` port **587** — 465 svarar inte där.

Skild från `INTERNLARM_SMTP_*` med flit — de två vägarna får aldrig dela
konto eller egenskaper (`app/notifications/prioriterat_mejl.py` skriver ut
varför). Tre saker som INTE ändras av att variablerna sätts: send_guard-
spärrarna gäller varje leads-utskick som förut, testmejl (`provider='mock'`)
skickas aldrig oavsett konfiguration, och `SNAJP_OUTBOX_DIR` (torrkörning)
vinner över SMTP om båda är satta — den kollisionen ska kosta en .eml-fil,
aldrig ett riktigt mejl.

**Saknas variablerna skickas ingenting, tyst.** Det är rätt utfall lokalt och i
testsviten — men det betyder också att ett bortglömt steg inte märks förrän
någon undrar var mejlen tog vägen. `prioriterat_mejl.har_konfiguration()` svarar på
om steget är gjort, utan att skicka ett provmejl och utan att något värde kan
hamna i en logg.

**Mejlet kan aldrig fälla det det handlar om.** Varje undantag fångas, SMTP körs
i en tråd med tio sekunders tak, och `skicka_prioriterat()` returnerar `False` i
stället för att kasta. Ett ärende som eskalerar har redan gått fel för kunden; att svaret
också uteblev för att Gmail hade en dålig dag vore att göra ett problem till
två.

**Ett mejl per eskaleringshändelse.** För support går dedupen på om KUNDEN redan
har ett eskalerat ärende — varje meddelande i chatten öppnar ett eget ärende, så
utan det hade en pågående, redan överlämnad tråd mejlat en gång per replik. För
bokföringsperioden bär nyckeln periodens brister, eftersom rapporten hämtas varje
gång någon öppnar vyn.

Dubblettminnet är PROCESSLOKALT. Två repliker har var sitt, och en omstart
glömmer. Följden är i värsta fall ett extra mejl, aldrig ett uteblivet — och de
två ställen där dubbletter annars skulle bli många dedupliceras dessutom mot
databasen.

## Kalenderkopplingen (Microsoft 365 och Google) ▸ Anton

Byggd 2026-12-05 (planen 2026-12-04, del F) och prövad mot en påhittad
leverantör, **inte mot Microsoft eller Google**. Ingen leverantör erbjuds förrän
dess klient är satt på **backendens** tjänst (`api`) i miljön. Klienthemligheten
finns bara i backenden. Webben (`web`) får bara klientens id, som inte är hemligt,
för sidan för IT-administratören (`/kalender-for-it`): `KALENDER_MICROSOFT_KLIENT_ID`
och `KALENDER_GOOGLE_KLIENT_ID`, samma värden som i backenden. Utan dem visar sidan
vart man skriver i stället för länken.

| Variabel (tjänsten `api`) | Värde | Var det kommer ifrån |
|---|---|---|
| `KALENDER_MICROSOFT_KLIENT_ID` | Appregistreringens Application (client) ID | Entra, appregistreringen för flera organisationer (`docs/kalender/verifiering/checklista-microsoft.md`) |
| `KALENDER_MICROSOFT_KLIENTHEMLIGHET` | En klienthemlighet för backenden | Samma appregistrering, Certificates & secrets |
| `KALENDER_GOOGLE_KLIENT_ID` | OAuth-klientens id (typ Web application, backenden) | Google Cloud, Credentials (`docs/kalender/verifiering/checklista-google.md`) |
| `KALENDER_GOOGLE_KLIENTHEMLIGHET` | Klientens hemlighet | Samma klient |
| `KALENDER_PAHITTAD` | `1` lokalt för den påhittade leverantören | Gäller aldrig där riktig kunddata finns (`har_riktig_kunddata`), vad som än står |

Förutsättningar som redan ska finnas: `INTEGRATION_NYCKEL` (krypterar nycklarna;
utan den svarar kopplingen 503 i en miljö med riktig data) och `PUBLIK_BAS_URL`
(återanropet byggs av den: `PUBLIK_BAS_URL` + `/api/kalender/aterkomst/microsoft`
respektive `/google`; samma adress registreras hos leverantören).

Development speglar produktionen: där kopplas aldrig en riktig kalender, och
spegelmarkören stoppar varje inbjudan (`kalender/utskick.py`). Prova flödet
lokalt med `KALENDER_PAHITTAD=1`, eller mot testprojekten med en testkund.

Variablerna läggs in med `scripts/railway_hemlighet.py`, en i taget och miljö för miljö:
`python scripts/railway_hemlighet.py --namn KALENDER_GOOGLE_KLIENTHEMLIGHET --env <miljön> --apply`
frågar efter hemligheten med dold inmatning och skriver den aldrig ut. Klientens id är inte hemligt
och ges med `--varde`; skriptet sätter det på både `api` och `web`. Agenten skapar inga appar hos
leverantörerna och läser inga värden.

## Inkorgen med inloggning hos Google och Microsoft (Buddy 2026-12-08) ▸ Anton

Kunden kopplar sin inkorg genom att logga in hos Google eller Microsoft i stället för
att skapa ett app-lösenord. Inkorgen läses med IMAP och XOAUTH2 (port 993), och
utskicken går **från inkorgens egen adress** genom Gmail API respektive Microsoft
Graph, båda över HTTPS. Railway släpper inte ut SMTP i någon av miljöerna
(`/api/admin/sandvag` 2026-12-08: 587, 465 och 2525 stängda, 993 öppen). Koden finns i
`snajp-support/app/email_pipeline/inkorg_oauth.py` och `app/leads/inkorg_sandning.py`.
Skälen står i `docs/BESLUT.md` 2026-12-08.

**Utan klienterna ändras ingenting för kunden.** Då står Outlook som "kommer snart",
och en Gmail med app-lösenord skickar från Snajp-adressen som förut.

| Variabel (tjänsten `api`) | Värde | Anmärkning |
|---|---|---|
| `INKORG_GOOGLE_KLIENT_ID` / `_KLIENTHEMLIGHET` | OAuth-klient av typen Web application | Tomt betyder att kalenderns klient används (`KALENDER_GOOGLE_*`). En registrering räcker |
| `INKORG_MICROSOFT_KLIENT_ID` / `_KLIENTHEMLIGHET` | Entra-appregistrering för flera organisationer och personliga konton | Tomt betyder kalenderns (`KALENDER_MICROSOFT_*`) |
| `INKORG_SMTP_SANDNING` | `true` först när `/api/admin/sandvag` svarar `smtp_mojligt: true` | En inkorg med app-lösenord (Gmail, iCloud, Loopia …) skickar då från sin egen adress över SMTP. Kräver Railway Pro |

Förutsättningar: `INTEGRATION_NYCKEL` och `PUBLIK_BAS_URL`, som för kalendern. Återanropet
är `PUBLIK_BAS_URL` + `/api/inkorg/aterkomst/<google|microsoft>`. Adresserna nedan förutsätter
att `PUBLIK_BAS_URL` är `https://snajp.se` i main. Kontrollera värdet, för adressen hos
leverantören måste stämma tecken för tecken.

**Google Cloud** (samma projekt och klient som kalendern går bra):

1. APIs & Services: slå på **Gmail API**.
2. OAuth consent screen: lägg till behörigheterna `openid`, `email` och `https://mail.google.com/`.
   `mail.google.com` är en *begränsad* behörighet. Tills Google har granskat appen ser kunden
   varningen "Google har inte verifierat appen" och klickar sig förbi via Avancerat. Det gäller
   för högst 100 användare. Sätt appen i läget **In production**. I läget Testing dör
   förnyelsenyckeln efter sju dagar.
3. Credentials, klienten: lägg till de auktoriserade omdirigeringsadresserna
   `https://snajp.se/api/inkorg/aterkomst/google` (main) och
   `https://web-development-6c85.up.railway.app/api/inkorg/aterkomst/google` (development).

**Microsoft Entra** (samma appregistrering som kalendern går bra):

1. Supported account types: *Accounts in any organizational directory and personal Microsoft accounts*.
   Det krävs för att outlook.com och hotmail ska fungera.
2. API permissions, delegated: `offline_access`, `openid`, `email`,
   `Office 365 Exchange Online › IMAP.AccessAsUser.All` och `Microsoft Graph › Mail.Send`.
   Ingen av dem kräver adminsamtycke, men en organisation kan ha stängt användarsamtycke.
   Då behöver kundens IT godkänna appen.
3. Authentication, Web: lägg till redirect-adresserna
   `https://snajp.se/api/inkorg/aterkomst/microsoft` och
   `https://web-development-6c85.up.railway.app/api/inkorg/aterkomst/microsoft`.

**Development speglar produktionen.** Spegelns inkorgar bär mains krypterade
nycklar, som development inte kan läsa, och spegelmarkören stoppar utskicken där.
Prova kopplingen i development med en egen adress (läsningen och provmejlet).
Prova utskicket i main.

Variablerna läggs in med `scripts/railway_hemlighet.py` (till exempel
`--namn INKORG_GOOGLE_KLIENTHEMLIGHET --env <miljön> --apply`, dold inmatning) och skrivs aldrig ut.

## Hjälpens tal ur kundens data: `HJALP_LAGESBILD_NYCKEL` ▸ Anton

Byggd 2026-12-04 (planen 2026-12-04, del K, `snajp-support/app/hjalp_lagesbild.py`).
Hjälprutan hämtar en lägesbild på kundens egen väg (`GET /api/lagesbild`, kundens
nyckel), med bara tal, lägen och koder, och skickar den med frågan till hjälpen.
Backenden signerar den med tid och användare och prövar den på hjälpens sida
(signatur, högst fem minuter gammal, samma användare). Båda sidorna är samma
tjänst, så nyckeln behövs bara där.

| Variabel (tjänsten `api`) | Värde | Var det kommer ifrån |
|---|---|---|
| `HJALP_LAGESBILD_NYCKEL` | En slumpad hemlighet, minst 32 tecken, egen per miljö | Skapas och sätts av `python scripts/railway_hemlighet.py --namn HJALP_LAGESBILD_NYCKEL --env <miljön> --apply`. Värdet skrivs aldrig ut och sparas bara hos Railway |

Saknas variabeln i en miljö skickas ingen lägesbild och ingen godtas: hjälpen svarar
som förut, utan tal. Ett värde under 32 tecken räknas som saknat (`hjalp_lagesbild.nyckel_duger`),
och `api`:s logg säger en gång variabelns namn och längd, aldrig värdet. Webben (`web`) behöver ingenting nytt. Agenten har inte satt
variabeln i någon miljö.

Hjälpens egen kundnyckel på `web` (`SNAJP_KEY_SNAJP_HJALP`, se "Hjälprutan och felrapporter" i
`CLAUDE.md`) är en annan sak och sätts av `scripts/snajps_egna_kunder.py`, inte av
`railway_hemlighet.py`: först `python scripts/snajps_egna_kunder.py bas --kund hjalp --env development
--skapa-utanfor-main --apply`, sedan `python scripts/snajps_egna_kunder.py web --env development --apply`.

**Tillägg 2026-12-15 (planen 2026-12-13, fas 7): `HJALP_LAGESBILD_UTOKAD` (av).** Med
brytaren på tjänsten `api` bär lägesbilden också mejlvalet och avsändarens hinder, hur
varje inkorg är kopplad, om den kan skicka och när den senast hämtades, utskickskön per
stoppskäl och när nästa godkända mejl går, autopiloten och varför den står still, fotens
form och vilka uppgifter som saknas för den, den frågandes egna öppna felrapporter hos
kunden och kontots sort. Allt som koder, heltal och tider (INV-HJALP-004). Bara `1` och
`true` räknas som på. Verkar bara när `HJALP_LAGESBILD_NYCKEL` också är satt. Av: bilden
är densamma som före fas 7. Agenten har inte satt variabeln i någon miljö.

## Den kodande agenten: `KA_PA` (av) ▸ Anton

Byggd 2026-12-04 (planen 2026-12-04, del L, `snajp-support/app/ka/`), **av i varje
miljö**. `KA_PA` på tjänsten `api` styr dirigenten; utan värdet (förvalt falskt)
gör den ingenting. Bara `1` och `true` räknas som på. Påslagen startar uppstarten
dirigenten först när `KA_POLL_SEKUNDER` är över noll och alla sex motparternas
variabler är satta (`KA_KORAR_REPO`, `KA_KORAR_NYCKEL`, `KA_GITHUB_REPO`,
`KA_RAILWAY_PROJEKT`, `KA_RAILWAY_NYCKEL`, `KA_APPENS_URSPRUNG`, tabellerna nedan). Allt
är prövat mot påhittade motparter och ersatta http-anrop, inget mot tjänsterna. Slå
på den bara genom "Påslagningen, miljö för miljö" nedan, med migrationerna körda först.

`KA_PA` styr också hjälpens löftesartikel (`app/tenants/hjalp_loften.py`, 2026-12-17). På:
raden om språkmodellen gäller bara inkorgen och säger att det kunden skriver om ett fel kan läsas
av en annan språkmodell när felet rättas. Uppstartens synk byter artikeln, och Railway startar om
`api` när variabeln ändras. Synkas hjälpens bas för hand i en miljö med `KA_PA` på:
`python scripts/snajps_egna_kunder.py bas --kund hjalp --env <miljön> --ka-pa`. I `development`
lägger speglingen tillbaka mains artikel tills undantaget för Snajps egna kunskapsbaser är släppt
till `main` (se "Main är sanningen i allt").

*Ersatt 2026-12-17:* stycket sa tidigare att motparterna inte var byggda, att jobbet inte
var inkopplat i uppstarten och att variabeln inte skulle sättas före stegen L0 till L8 i
planen 2026-12-04. Motparterna och inkopplingen finns sedan 2026-12-14 (nedan), och
påslagningen ersätter de stegen.

**Tillägg 2026-12-04 (L6 till L9):** de riktiga motparterna är skrivna i
`snajp-support/app/ka/motparter.py` (`GitHubHttp`, `RailwayHttp`, `riktiga_motparter`; köraren
`ActionsKorare` i `korare.py` sedan 2026-12-14) **mot leverantörernas dokumentation, inte prövade mot tjänsterna**.
De prövas bara med ersatta http-anrop (`tests/ka/test_motparter_riktiga.py`). Sedan
2026-12-14 (uppgift 1.9) startar uppstarten jobbet `snajp-support/app/jobs/ka_dirigent.py`, men
bara när `KA_PA` är sann, `KA_POLL_SEKUNDER` är över noll och `riktiga_motparter` ger motparter,
vilket den inte gör så länge `KA_PA` är av eller ett värde nedan saknas. Inget är satt i någon miljö.

Tjänsten `api` (alla variabler läggs in med `python scripts/railway_hemlighet.py --namn <namn> --env
<miljön> --apply`: hemligheterna med dold inmatning, aldrig som argument och aldrig för hand i ett
skal; de öppna med `--varde`, och `KA_GITHUB_REPO` och `KA_RAILWAY_PROJEKT` får repots och projektets
värden om `--varde` saknas):

| Variabel | Vad | Var den kommer ifrån |
|---|---|---|
| `KA_GITHUB_REPO` | Det publika repot, `ägare/namn`. Läses bara, med dirigentens nyckel `KA_KORAR_NYCKEL` (nedan) | |
| `KA_RAILWAY_PROJEKT` | Railway-projektets id | Projektets inställningar |
| `KA_RAILWAY_NYCKEL` | En nyckel för **arbetsytan** hos Railway (hemlig), för att bygga och riva förhandsmiljöer. Inte en projektnyckel, se "Nycklarnas sort" nedan | Arbetsytans inställningar, Tokens |
| `KA_APPENS_URSPRUNG` | Appens ursprung, t.ex. `https://app.snajp.se`; förhandsmiljön får bara ramas in av det | |

**Tillägg 2026-12-13 (Antons beslut om körsättet, `docs/BESLUT.md`):** kodaren och granskaren
körs mot Anthropics API i GitHub Actions i ett eget privat körar-repo, inte som molnrutiner.
Inställningarna nedan byggs i fas 1 av planen och är **inte satta i någon miljö**. Förvalen gör
att ingenting startas.

| Variabel | Förval | Vad |
|---|---|---|
| `KA_KORAR_REPO` | tom | Körar-repot, `ägare/namn`, med arbetsflödena `koda.yml`, `granska.yml`, `publicera.yml` och `slaihop.yml` |
| `KA_KORAR_NYCKEL` | tom | Dirigentens nyckel (hemlig): starta och läsa arbetsflöden i körar-repot, läsa det publika repot (grenens topp, ändringsbegäran, kontrollerna). Ingen skrivrätt i det publika repot |
| `KA_POLL_SEKUNDER` | `0` | Hur ofta dirigenten går en runda. Jobbet startas bara när `KA_PA` är sann, värdet är över noll och riktiga motparter finns |
| `KA_TAK_ORE_KORNING` | `15000` | Tak per körning i öre (150 kronor) |
| `KA_TAK_ORE_MANAD` | `150000` | Månadens tak i öre (1 500 kronor). Över taket tar dirigenten inga nya ärenden och aviserar en gång |
| `KA_SAKRING_FEL_I_RAD` | `3` | Säkringen: så många varv i rad som slutat i `kodningen_foll`, `granskningen_foll`, `starten_avvisad` eller `tidsgransen` gör att dirigenten inte tar nya ärenden och aviserar en gång |

En körning som dog utan resultat räknas med körningens hela tak, så att månadstaket och säkringen
aldrig räknar för lågt. Avvisar GitHub ett startanrop (fel eller utgången `KA_KORAR_NYCKEL`, en nyckel
utan rätt att starta arbetsflöden, ett arbetsflöde som saknas på körar-repots huvudgren eller indata
som arbetsflödet inte tar) eskaleras varvet direkt med `starten_avvisad`, utan körningens tak, och
statuskoden står i dirigentens logg ("GitHub avvisade starten för ... med ..."). En granskning vars
körning föll eskaleras direkt med `granskningen_foll`. Ett tillfälligt fel hos GitHub (5xx,
hastighetsgränsen, en artefakt som inte gick att hämta) görs om nästa runda. Pausen ("Pausa agenten" i adminens Felrapporter) är ingen variabel: den
sparas i databasen (tabellen `ka_installningar`, migration 212) och läses varje runda, så att den
går att slå på utan driftsättning. Med pausen på tas inga nya ärenden och inga nya körningar
startas, men det som pågår läses färdigt. Att återuppta agenten nollställer säkringen: den räknar
bara varv som slutat efter återupptagandet. Månadstaket släpper först när månaden byts eller
taket höjs. Spärren och månadens kostnad syns i samma yta (`GET /api/admin/ka/lage`).

**Nycklarnas sort (sömgranskningen 2026-12-17).** Ingen av nycklarna är prövad mot tjänsterna än.
`python scripts/ka_lage.py --env <miljön>` läser med dem och säger ja eller nej.

- `KA_KORAR_NYCKEL` är en **finkornig personlig nyckel** hos GitHub (Settings, Developer settings,
  Fine-grained tokens) med samma ägare som körar-repot. Repository access: bara körar-repot.
  Rättigheter: Actions läs och skriv, Metadata läs. Läsningen av det publika repot följer med för
  varje finkornig nyckel, eftersom repot är publikt. Välj ett utgångsdatum själv och lägg en
  påminnelse: förvalet är 30 dagar, och när nyckeln går ut avvisas varje start (`starten_avvisad`).
  En klassisk nyckel ska inte användas: den får skrivrätt i det publika repot. En GitHub-apps
  nyckel fungerar inte: den går ut efter en timme.
- `PUBLIKA_REPOT_NYCKEL` (i körar-repots miljö `publika-repot`, aldrig hos Railway) är också en
  finkornig personlig nyckel. Repository access: bara det publika repot. Rättigheter: Contents läs
  och skriv, Pull requests läs och skriv, Metadata läs. Ändringsbegäran står då på nyckelns ägare.
  Kräver grenskyddet på `main` en granskning av samma person kan den personen inte godkänna sin
  egen ändringsbegäran. Det spelar ingen roll för `development`, men avgörs före steg 5
  (`KA_MAIN_PA`): antingen ett eget konto för publiceringen, eller ägarens förbigång som administratör.
- `KA_RAILWAY_NYCKEL` är en nyckel för **arbetsytan** (Railway, arbetsytans inställningar, Tokens).
  En projektnyckel räcker inte: enligt Railways dokumentation är den bunden till en miljö och når
  bara den, och dirigenten skapar en miljö per ärende. Dirigenten avgör nyckelns sort själv och
  skickar den i rätt rubrik (`motparter.railways_rubriker`), så en projektnyckel går att lägga in,
  men `ka_lage.py` svarar då nej. En nyckel för arbetsytan når varje projekt och varje miljö i
  arbetsytan, också produktionens variabler. Vill ägaren hålla den borta från produktionen läggs
  förhandsmiljöerna i ett eget projekt i en egen arbetsyta, och `KA_RAILWAY_PROJEKT` och nyckeln
  pekar dit. Koden kräver inget annat än projektets id och en nyckel som får skapa miljöer där.

**GitHubs kvot för körar-repot.** Körar-repot är privat och drar på kontots minuter och lagring för
Actions. På gratisplanen är det ungefär 2 000 minuter och 500 MB i månaden. Ett varv är en kodning
(upp till 80 minuter), en granskning (upp till 50) och en publicering, så kvoten räcker till
något tiotal varv. När den är slut startar GitHub inga jobb: varven slutar i `kodningen_foll` eller
`tidsgransen`, säkringen slår till, och orsaken syns bara hos GitHub (Settings, Billing and plans).
Månadstaket här räknar bara Anthropics kostnad. Ägaren väljer därför plan eller ett betalsätt med
en budget för Actions innan flödet slås på för kunder. Förbrukningen per varv mäts i de tre
körningarna för hand nedan och skrivs in här.

API-nyckeln till Anthropic och nyckeln som publicerar i det publika repot ligger **aldrig hos
Railway**. De ligger i körar-repots miljöer hos GitHub, bundna till dess huvudgren: API-nyckeln
bara i agentens steg, publiceringsnyckeln bara i `publicera.yml` och `slaihop.yml`. Dirigenten
publicerar och slår ihop genom att starta de arbetsflödena.

`KA_CLAUDE_KODARE_URL`, `KA_CLAUDE_KODARE_NYCKEL`, `KA_CLAUDE_GRANSKARE_URL`,
`KA_CLAUDE_GRANSKARE_NYCKEL`, `KA_CLAUDE_BETA` och `KA_GRANSKARE_GITHUB_LOGIN` är borttagna
(2026-12-14, uppgift 1.5): köraren mot GitHub Actions (`snajp-support/app/ka/korare.py`) ersätter
molnrutinerna, och granskarens utslag läses ur körningens artefakt i stället för ur en kommentar.
De läses inte längre av koden och ska inte sättas.

`KA_GITHUB_NYCKEL` är också borttagen (2026-12-14, härdningen efter varv 1). Planen har en enda
dirigentnyckel, `KA_KORAR_NYCKEL`, som både startar och läser arbetsflödena i körar-repot och läser
det publika repot. Variabeln läses inte längre och ska inte sättas.

Kontraktet med körar-repot (arbetsflödenas namn och indata, körningarnas namn, artefakternas namn
och filer) står i körar-repots kontraktsfil. En kopia ligger i
`snajp-support/tests/ka/fixtures/korar_kontrakt.json`, och `tests/ka/test_korar_kontrakt.py` fäller
dirigentens sida om den avviker. Ändras filen i körar-repot kopieras den hit.

**De tre riktiga körningarna för hand (planen 2026-12-13, uppgift 1.10, efter S1).** Inget av
det här är kört. När API-nyckeln ligger i körar-repots miljö startas tre kodningar för hand mot
påhittade underlag. Kommandona är skrivna för Git Bash, inte Windows PowerShell 5.1. Indatan tas
fram med `python scripts/ka_tidsmaskin.py <lista> --korar-repo <körar-repot> --indata <katalog>`,
med listan och katalogen utanför git. Skriptet räknar körningens id ur raden och skriver
`<katalog>/<id>.json`, exakt den indata köraren skulle skicka (`korning` och `uppdrag`, där uppdraget
bär samma id; koda.yml fäller en körning vars uppdrag har ett annat id). Det skriver också kommandot
som startar körningen med din egen inloggning i gh, utan någon nyckel i skalet:
`gh workflow run koda.yml --repo <körar-repot> --ref main --json < <katalog>/<id>.json`. Hitta aldrig
på ett eget id för kodningen. (`--kor` startar samma körningar genom köraren, men kräver
`KA_KORAR_NYCKEL` i skalets miljö och används inte här.) Varje kodning som lämnat en ändringsfil
granskas sedan med `gh workflow run granska.yml --repo <körar-repot> --ref main -f korning=<nytt id>
-f bas=<basen> -f kodkorning=<kodningens id> -f andring_sha256=<kontrollsumman ur resultat.json>`,
där det nya id:t är 32 hexadecimala tecken, till exempel ur
`python -c "import secrets; print(secrets.token_hex(16))"` (ett id, ingen hemlighet). Tre
granskade ändringsfiler är fasens "Klart när". Mät för varje körning:

- **Tid:** jobbens start och slut i `gh run view <körningens nummer> --json jobs`, mot
  arbetsflödenas tidsgränser (kodningen 80 minuter, granskningen 50 sammanlagt) och lägenas
  tidsgränser i `tillstand.TIDSGRANSER` (`kodar` 90 minuter, `granskas` 60).
- **Kostnad:** `kostnad_usd` och `steg` i `resultat.json` (artefakten `kodning-<id>`, hämtas med
  `gh run download --repo <körar-repot> --name kodning-<id>`), jämförd med förbrukningen för
  nyckeln hos Anthropic och med körningens tak (`KA_TAK_ORE_KORNING`, 13,63 dollar i uppdraget).
- **Minne:** maskinen i ett privat repo har 2 kärnor och 8 GB, och arbetsflödet skriver inte
  minnet i loggen i dag. Under de tre körningarna läggs ett tillfälligt `vmstat 5` i bakgrunden
  i agentens steg, och det minsta lediga minnet under bygget och bilderna läses ur loggen.
  Räcker det inte är reserven en egen tjänst hos Railway som kör samma körprogram (planen).

Utfallet skrivs i `docs/BESLUT.md`. Därefter körs tidsmaskinsprovet med veckans riktiga
rättningar (`scripts/ka_tidsmaskin.py`, listan utanför git), och antalet lösta av antalet
försökta skrivs där också: det är måttet som avgör när flödet slås på (S8).

Tjänsten `web` (förhandsvisningen för kunden, L8, `components/snajp/KaForhandsram.tsx`). Byggs in
vid bygget, så en ändring kräver en ny deploy:

| Variabel | Vad |
|---|---|
| `NEXT_PUBLIC_KA_PA` | `1` slår på ramen i hjälprutans ärende. Av som standard |
| `NEXT_PUBLIC_KA_FORHANDS_MONSTER` | Reguljärt uttryck över förhandsmiljöernas hela ursprung, t.ex. `https://ka-[0-9a-f]{12}-web-[a-z0-9-]+\.up\.railway\.app`; kontrollera mot Railways faktiska adressform först |

Förhandsmiljön själv får bara variablerna i `FORHANDSMILJONS_VARIABLER` (`motparter.py`). Dirigenten
sätter dem själv när den bygger miljön, bland dem `NEXT_PUBLIC_KA_PA` och
`NEXT_PUBLIC_KA_APPENS_URSPRUNG` (förhandsvisningens inramning, `app/forhandsvisning/crm/Forhandsvisning.tsx`)
med värdet ur `api`:s `KA_APPENS_URSPRUNG`. De sätts aldrig för hand, och inte på `web`. Mellanservern
framför den står som färdig inställning i
`docs/crm/plan-2026-12-04/forhandsram-mellanserver.Caddyfile` (inte driftsatt). Granskarens bilder
sparas på raden i `granskningar` (migration 214). Öppet: hur förhandsmiljöns Dockerfile-steg startar
Caddy framför Next.

*Ersatt 2026-12-14 av körar-repot:* molnrutinernas fasta uppdrag i `snajp-support/app/ka/uppdrag/` och
molnmiljöns uppstartsskript `scripts/ka_molnmiljo_uppstart.sh` används inte längre. Rollernas uppdrag
ligger i körar-repots `uppdrag/` och körs i dess arbetsflöden (se körar-repots README). Filerna står kvar
i repot men läses inte av något körsätt.

### Granskaren: `GRANSKARE_PA`, `GRANSKARE_URL` och `GRANSKARE_NYCKEL` (av) ▸ Anton

Granskarens ögon (planen 2026-12-13, fas 2, och K3). Med `GRANSKARE_PA` på startar dirigenten själv
granskningen av ett nytt ärende: en biljett för ärendet, fångsttjänsten (`granskare/`) för ärendets
sida och rapporten. Faller något sparas en överlämning, och ärendet går till en människa. Inget är
satt i någon miljö, och förvalen gör att ingenting startas.

**Fångsttjänsten sätts upp med ett skript** (Antons steg S5), en miljö i taget:

```bash
python scripts/railway_granskare.py --env development            # visar läget och planen
python scripts/railway_granskare.py --env development --apply    # skapar och ställer in
python scripts/railway_region.py --env development               # tjänsten ska stå i EU
```

Skriptet skapar tjänsten (`granskare` i `development`, `granskare-main` i `main`) ur repot med
`railway/Dockerfile.granskare`, rotkatalogen `/`, hälsokontrollen `/halsa` och de bevakade sökvägarna
`granskare/**` och `railway/Dockerfile.granskare*`, så att en push som inte rör fångsten inte bygger om
avbilden. Regionen kopieras från `api` i samma miljö innan repot kopplas, så att tjänsten aldrig byggs
utanför EU (INV-DATA-006); går regionen inte att läsa kopplas repot inte. Tjänsten får ingen publik
domän. Skriptet sätter fångsttjänstens `PORT`, `GRANSKARE_VARD` och `GRANSKARE_NYCKEL`, och `api`:s
`GRANSKARE_NYCKEL` och `GRANSKARE_URL`. Nyckeln skapas av skriptet, får samma värde på båda tjänsterna och
skrivs aldrig ut. `GRANSKARE_URL` är tjänstens interna namn med porten
(`http://<tjänst>.railway.internal:8080`), och namnet finns först när tjänsten är skapad: kör skriptet en
gång till efter första bygget. En ändring i `api`:s variabler bygger om `api`. Brytaren `GRANSKARE_PA`
sätter skriptet aldrig.

Tjänsten `api`:

| Variabel | Förval | Vad |
|---|---|---|
| `GRANSKARE_PA` | av | Brytaren. Slås på samtidigt i `api`, `web` och fångsttjänsten |
| `GRANSKARE_URL` | tom | Fångsttjänstens interna adress, `http://<tjänst>.railway.internal:8080`. Sätts av `scripts/railway_granskare.py`. Tom: ingen fångst anropas, och varje granskning blir en överlämning med skälet `fangsten_foll` |
| `GRANSKARE_NYCKEL` | tom | Den delade nyckeln (hemlig), samma värde som fångsttjänstens `GRANSKARE_NYCKEL`. Skapas och sätts av `scripts/railway_granskare.py`. Tom: som för `GRANSKARE_URL` |
| `GRANSKARE_PER_RUNDA` | 3 | Granskningar en runda av dirigenten högst startar. Fångstens anrop går i följd och får ta upp till 120 s vardera. Resten tas nästa runda, äldst först. Under 1 räknas som 1 |
| `KA_SLUTKONTROLL_URSPRUNG` | tom | Slutkontrollen i kundens vy (uppgift 8.1b): förhandsmiljöns ursprung, http eller https utan inloggning i adressen. Med `GRANSKARE_PA` på går en ihopslagen rättning till läget `slutkontroll`, där granskaren öppnar ärendets sida här och jämför med kundens väntat och faktiskt innan kunden får Redo att testa. Tom: ingen fångst anropas, och varje slutkontroll går till en människa i stället för till kunden. **Lämnas tom tills uppgift 8.1 är byggd** (se nedan) |

Tjänsten `web`:

| Variabel | Förval | Vad |
|---|---|---|
| `GRANSKARE_PA` | av | Brytaren för granskarens session (`/api/granskare/session`, som fångsten löser in biljetten mot), granskarens läge i appen och kraschrapporternas spår (`/api/felrapport`). Av: vägen svarar 404, och fångsten får `inlosning_misslyckad` |

Fångsttjänsten (`granskare`, `granskare-main`):

| Variabel | Förval | Vad |
|---|---|---|
| `GRANSKARE_PA` | av | Brytaren. Bara `1` och `true` räknas som på, som på `api` och `web`. Av: varje fångst svarar 503 `avstangd` |
| `GRANSKARE_VARD` | tom | Den enda värd tjänsten når: ursprunget i `api`:s `PUBLIK_BAS_URL` i samma miljö. Sätts av skriptet. Tom: 503 `vard_saknas` |
| `GRANSKARE_NYCKEL` | tom | Samma värde som `api`:s `GRANSKARE_NYCKEL` (hemlig). Sätts av skriptet. Tom: 503 `nyckel_saknas` |
| `PORT` | 8080 | Porten tjänsten lyssnar på. Sätts av skriptet till 8080, så att `GRANSKARE_URL` går att skriva i förväg |

Fångsten öppnar `PUBLIK_BAS_URL` med ärendets sökväg. Fångsttjänstens `GRANSKARE_VARD` ska därför ha
samma ursprung som `PUBLIK_BAS_URL` i samma miljö, annars nekar tjänsten adressen och granskningen
blir en överlämning. Leder sidan vidare till en annan sida på värden, till exempel inloggningen, svarar
fångsten `fel_sida` och granskningen blir en överlämning i stället för en rapport om fel sida.

**`KA_SLUTKONTROLL_URSPRUNG` lämnas tom tills uppgift 8.1 är byggd.** Slutkontrollen utfärdar biljetten i
`api`:s egen databas, och fångsten löser in den mot förhandsmiljöns `POST /api/granskare/session`.
Förhandsmiljön skapas per ärende med en egen adress (`ka-<id>`), har ingen backend och får bara
variablerna i `FORHANDSMILJONS_VARIABLER`, utan `GRANSKARE_PA`. Den kan därför inte lösa in en biljett som
`api` utfärdat, och ett fast ursprung kan inte peka på en miljö som skapas per ärende. En andra
fångsttjänst räcker inte. Med `GRANSKARE_PA` på och inställningen tom går varje ihopslagen rättning till en
människa i stället för till kunden: det är det väntade utfallet tills 8.1 är byggd.

### Påslagningen, miljö för miljö (planen 2026-12-13, uppgift 8.3 och 8.4) ▸ Anton

Varje steg är Antons ja (S8) och görs på tjänsten `api` om inget annat står. Värdena står inte här.
Vad som återstår i en miljö visar `python scripts/ka_lage.py --env <miljön>`: variablerna på `api`,
`web` och fångsttjänsten (bara namn och ja eller nej, brytarna på eller av), fångsttjänstens
Dockerfile, att `KA_KORAR_NYCKEL` läser körar-repots arbetsflöden och det publika repot, att
`KA_RAILWAY_NYCKEL` läser projektet, GitHubs miljöer från S3 och migrationerna som inte är körda.
Skriptet läser bara. Kör det före varje steg.
Överblicken före påslagningen ger `python scripts/ka_forkontroll.py --env <miljön>` (med
`--korar-repo <ägare>/<namn>` innan `KA_KORAR_REPO` är satt): en rad KLART, SAKNAS eller GÅR INTE ATT
LÄSA för byggets kod i grenen hos GitHub, migrationerna 211 till 227, variablerna per steg och
brytarna, körar-repot och dess miljöer, det publika repots miljöer och skydd, och api:s hälsa, med ditt
steg och nästa kommando, och sist listan över det som återstår i ordning. Inga värden skrivs ut, och
slutkoden är 0 när miljön är redo för steg 1.
Först `development`, sedan `main`. I varje miljö först appens egna kraschrapporter, sedan kundernas
ärenden, och var och en först i skuggläget. Mellan två steg körs
`python scripts/ka_veckorapport.py --env <miljön> --sedan <tiden då förra steget togs>` (till exempel
`--sedan 2026-12-18T09:30`, svensk tid; `--sedan` utan värde ger de senaste 24 timmarna): mätningen
(uppgift 8.5) ska visa noll läckor och de varv steget gav innan nästa steg tas. Utan `--sedan` läser
skriptet förra hela veckan, alltså tiden innan steget togs.

0. Migrationerna, innan något annat. `api`:s nya kod läser kolumnerna från agentens migrationer
   oavsett brytarna: kundens ärendelista och Rapportera fel i hjälprutan, systemets kraschrapporter
   och adminens Felrapporter svarar 500 eller sparar inget så länge schemat är det gamla. Railway
   väntar inte på jobbet `migrera`, och `railway_migrate.py` stannar vid första migration som
   faller, så att alla efter den står okörda. I `development` kör Anton därför, från grenens
   utcheckning och **före ihopslagningen** till `development`:
   - `python scripts/railway_migrate.py --env development` (torrkörning). Den ska lista agentens
     sjutton migrationer, versionerna `20261214100000` (`_211_ka_korningar`) till `20261215130000`
     (`_227_ka_varv_slutkontroll`), och inga andra. Står en annan där: ta reda på varför först.
   - `python scripts/railway_migrate.py --env development --apply`. Varje rad ska sluta utan
     `FAILED`; en ny torrkörning ska inte lista något.

   Har ihopslagningen redan skett: se att jobbet `kör migrationerna` i `migrera.yml` blev grönt för
   ihopslagningens commit, och att en torrkörning inte listar något, innan nästa steg. I `main` körs
   migrationerna av `migrera.yml` när release-PR:en mergas; kontrollen `releasens migrationer` ska
   vara grön, och jobbet `kör migrationerna` grönt, innan något slås på där.
1. Granskaren. Först `python scripts/railway_granskare.py --env <miljön> --apply`, två gånger (se
   Granskaren ovan), och `python scripts/railway_region.py --env <miljön>`. Sedan `GRANSKARE_PA` på
   `api`, `web` och fångsttjänsten. Efter steget ska varje tjänst ha:
   - `api`: `GRANSKARE_PA`, `GRANSKARE_URL` och `GRANSKARE_NYCKEL`;
   - `web`: `GRANSKARE_PA`;
   - fångsttjänsten: `GRANSKARE_PA`, `GRANSKARE_VARD`, `GRANSKARE_NYCKEL` och `PORT`.

   Kraschrapporterna bär kraschens spår, och utan spår tar dirigenten ingen. Granskningen startas av
   dirigenten och syns därför först i steg 2: blir varje granskning en överlämning med skälet
   `fangsten_foll` saknas en av variablerna ovan, eller så svarar fångsten med en felkod.
2. Kraschrapporterna i skuggläget. Först motparternas sex variabler (tabellerna ovan; var och en med
   `python scripts/railway_hemlighet.py --namn <namn> --env <miljön> --apply`): `KA_KORAR_REPO`, `KA_KORAR_NYCKEL`, `KA_GITHUB_REPO`,
   `KA_RAILWAY_PROJEKT`, `KA_RAILWAY_NYCKEL` och `KA_APPENS_URSPRUNG`. Saknas en av dem startas
   dirigenten inte, också i skuggläget, och loggen namnger de som saknas (bara namnen).
   `python scripts/ka_lage.py --env <miljön>` ska visa alla sex och motparternas rader med ja. Sedan `KA_PA`,
   `KA_POLL_SEKUNDER` (över noll), `KA_SKUGGA`, `KA_KRASCHRAPPORTER_PA` och
   `KA_BARA_KRASCHRAPPORTER`. Efter omstarten ska `api`:s logg visa raden "Den kodande agentens
   dirigent aktiv" innan nästa steg tas. Står där i stället "dirigenten startas inte" eller
   "varje granskning blir en överlämning", säger raden vilken variabel som saknas.
3. Kraschrapporterna skarpt: `KA_SKUGGA` av.
4. Kundernas ärenden i skuggläget, fem riktiga ärenden (8.3): `KA_SKUGGA` på och
   `KA_BARA_KRASCHRAPPORTER` av.
5. Kundernas ärenden skarpt: `KA_SKUGGA` av.

En krasch i backenden tas först när också `KA_BACKEND_PA` är på. `KA_MASKNING_PA`, `KA_KUNSKAP_PA`,
`KA_MAIN_PA`, `KA_MANNISKANS_VAG_PA` och de proaktiva kontrollerna ingår inte i den här ordningen: när
de slås på är ett eget beslut. Agentens och granskarens brytare räknar bara `1` och `true` som på.
Ett tomt eller otolkbart värde i `KA_POLL_SEKUNDER`, `KA_TAK_ORE_KORNING`, `KA_TAK_ORE_MANAD`,
`KA_SAKRING_FEL_I_RAD`, `GRANSKARE_PER_RUNDA` eller `PROAKTIVA_SEKUNDER` ger förvalet och en varning
med variabelns namn i loggen, så `KA_POLL_SEKUNDER` måste vara ett heltal över noll för att något ska
starta. Undantaget är `KA_TAK_ORE_MANAD`: ett värde som står där men inte är ett heltal (till exempel
`50 000`) räknas som 0, så att inga nya ärenden tas förrän det är rättat.

Tjänsten `api`, brytarna utanför ordningen som inte står ovan:

| Variabel | Förval | Vad |
|---|---|---|
| `KA_MANNISKANS_VAG_PA` | av | Människans väg utan skrivarbete (uppgift 6.4, `app/ka/manniskans_vag.py`, migration 225). På: dirigentens runda läser commits som bär ärendenumret när ärendet en människa tagit över är klart, och `POST /api/admin/ka/manniskans-vag` tar emot sessionens sammanfattning i koder och filnamn. Av: ingen läsning, och vägen svarar 404 |
| `PROAKTIVA_PA` | av | De proaktiva kontrollerna (uppgift 2.8, `app/jobs/proaktiva.py`): det som står i systemet innan någon säger till blir systemärenden genom sorteringen. Startas bara när också `GRANSKARE_PA` är på; annars en varning i loggen |
| `PROAKTIVA_SEKUNDER` | `3600` | Sekunder mellan två rundor av de proaktiva kontrollerna; under 300 räknas som 300. `0` startar inget jobb och ger en varning i loggen |

### Ingångarna: `MEJLINGANG_PA`, `MEJLINGANG_BETRODDA`, `SNAJP_SUPPORTADRESS` och `CHATT_HJALP_PA` (av) ▸ Anton

Kundens ingångar till hjälpen (planen 2026-12-13, fas 4): ett mejl till Snajps egna adresser från en
registrerad användare blir ett hjälpsamtal under användarens egen identitet
(`snajp-support/app/email_pipeline/kundmejl.py`), och chatten i hörnet på startsidan ger en inloggad
kund hjälprutan (`lib/snajp/startchatt.ts`). Inget är satt i någon miljö, och förvalen gör att
allt är som förut. Värdena står aldrig här.

Tjänsten `api`:

| Variabel | Förval | Vad |
|---|---|---|
| `MEJLINGANG_PA` | av | Brytaren för mejlvägen. På: avsändarens äkthet sparas med varje mottaget mejl (`email_pipeline/akthet.py`), och ett styrkt mejl i Snajps egen inkorg från en registrerad användare hos en kund går till hjälpen i stället för till klassningen. Styrkt betyder här `dmarc=pass` för just From-domänen, eller `dkim=pass` med `header.d` på just From-domänen (`akthet.styrkt_for_bron`). Gmail skriver signaturen som `header.i` utan `header.d`: då räknas den när domänen i `header.i` är just From-domänen, vilket betyder att signaturen är gjord av From-domänen eller av dess överdomän. `spf=pass` ensam räcker inte, och ett sådant mejl går den vanliga vägen. Bara `1` och `true` räknas som på. Migrationen `221` (mejlets äkthet och ärendets ingång) ska vara körd först |
| `MEJLINGANG_BETRODDA` | tom | De servrar (authserv-id, kommaseparerade) vars översta rad Authentication-Results får styrka en avsändare, både när mejlet tas emot och när bron prövar om det. Ska vara den server som sätter huvudet i Snajps inkorg. Tom: inget mejl räknas som styrkt och inget går till hjälpen, allt går den vanliga vägen |
| `SNAJP_SUPPORTADRESS` | tom | Snajps supportadress, `Namn <adress>` eller bara adressen: avsändare och svarsadress på hjälpens svar till kunden. Domänen måste vara verifierad hos sändleverantören. Tom eller ogiltig: inget svar skickas, och mejlet står kvar oavbockat i Att hantera för en människa |

I `development` går bron att pröva fram till svaret: hjälpsamtalet, ärendet och mejlet i Att
hantera. Själva svaret skickas aldrig där (`sender.skicka_kundsvar` stannar vid spegelmarkören,
2026-12-17), eftersom registret i development är mains riktiga användare. Mejlet står då kvar
oavbockat i Att hantera, och beslutsloggen säger att miljön speglar produktionen. Utskicket provas i
`main`.

Tjänsten `web` (läses när sidan körs, inte vid bygget):

| Variabel | Förval | Vad |
|---|---|---|
| `CHATT_HJALP_PA` | av | Chatten i hörnet på marknadssidorna. På: en inloggad kund får hjälprutan, alla andra den publika chatten med en länk till inloggningen. Av: hörnet är som förut och ingen session läses. Bara `1` och `true` räknas som på |

## Säljfakta ur kundens webbplats: `KB_SALJ_DIREKT_TILLAGG` (på) och `KB_SKANNING_JS` (på) ▸ Anton

Byggt 2026-12-05 (P7, `docs/plan-buddy/p7.md`). Båda sätts på tjänsten `api` och läses vid varje
start av en hämtning, så en ändrad variabel gäller utan ny kod (tjänsten startas om av Railway när
variabeln ändras).

| Variabel | Osatt | Avstängd | Vad den styr |
|---|---|---|---|
| `KB_SALJ_DIREKT_TILLAGG` | På | `0`, `false`, `nej`, `av`, `off` eller tom | Onboardingens första hämtning lägger säljfakta ur kundens webbplats direkt i kunskapsbasen, märkta `ursprung = 'webbplats'`, utan att kunden läst dem. Avstängd blir allt förslag som kunden godkänner, också i onboardingen |
| `KB_SKANNING_JS` | På | `0` eller tom | En sida som inte ger text utan JavaScript får ett försök genom ScrapeGraph (2 krediter), inom taken 5 sidor per hämtning och 20 per kund och dygn |

**`KB_SALJ_DIREKT_TILLAGG` är avstängningen för en öppen fråga till Anton** (`docs/plan-buddy/p7.md`,
"Öppna frågor till Anton", 3.1): kontrollen i kod prövar att citatet och talen står på sidan, inte
att meningen modellen skrev säger samma sak som citatet. Tills han svarat är det den här variabeln
som stänger det direkta tillägget, i en miljö i taget. Den är på som standard eftersom tillägg B i
instruktionen beställer det.

**Kravet på samma push:** gränssnittet som visar märket "från webbplatsen" och låter kunden ta bort
artikeln ska släppas i samma push som backenden. Släpps backenden ensam med variabeln på når
ogranskade fakta Iris utan att kunden kan se vilka de är. Går gränssnittet inte med: sätt
`KB_SALJ_DIREKT_TILLAGG=0` i miljön först.

Variabeln rör bara vad som läggs till framåt. Artiklar som redan lagts till direkt står kvar; de
hittas på `ursprung = 'webbplats'` och tas bort av kunden i kunskapsbasen.

Migration 192 (`db/migrations/20261206110000_192_kb_en_hamtning_i_taget.sql`) ska köras före
deployen: koden skriver `ss_kb_skanningar.fel_kod`. Den avslutar gamla rader som står kvar som
pågående och tar bort senare dubbletter av ogranskade webbplatsartiklar med samma produkt och slag
(den äldsta behålls); torrkör först och läs antalet.

Migration 193 (`db/migrations/20261206120000_193_ar_plattformsadmin.sql`) ger api:t funktionen
`ar_plattformsadmin`, som adminbeviset prövas mot (`snajp-support/app/api/adminbevis.py`, beslutet i
`docs/BESLUT.md` 2026-12-06). Koden svarar nej utan den: körs migrationen efter deployen ser
plattformsadmin kostnaden och felets klassnamn i kundens vyer först när den körts, inget annat ändras.
Adminbeviset signeras med `SNAJP_MASTER_API_KEY`, som redan finns på `web` och `api` i båda miljöerna.

## Isoleringens flaggor: `SUPPORTATKOMST_KRAVS` och `SNAJP_ADMIN_KRAVER_TVAFAKTOR` (av) ▸ Anton

Byggda i planen P10 (`docs/plan-buddy/p10.md`, steg 6 till 8), **av i varje miljö**. Att slå
på dem är Antons beslut. Ingen av dem behöver ett nytt bygge: båda läses vid varje fråga, så
en ändrad variabel gäller efter tjänstens omstart (som Railway gör när variabeln sparas).

### `SUPPORTATKOMST_KRAVS`: kunden avgör om Snajps personal får öppna arbetsytan

| | |
|---|---|
| Var | **Både** `api` och `web`, samma namn och samma värde. Bara den ena ger halva spärren: `web` stoppar kundbesöket, `api` adminytans vägar till kundinnehåll |
| Värde | `1` är på (`web` godtar också `true`; `api` läser den som pydantic-bool). Utan variabel: av |
| Av (i dag) | Ingenting nekas. Kunden kan ändå öppna och stänga åtkomsten under Inställningar › Säkerhet och se åtkomstloggen, och texten där säger rakt ut att tillståndet inte krävs ännu |
| På | Ett kundbesök hos en kund utan gällande åtkomst nekas: Byt kund och Öppna svarar "Kunden har inte tillåtit supportåtkomst", och en öppen flik får 403 `supportatkomst_saknas` vid nästa anrop. Adminytans vägar som läser kundens innehåll (`api/admin.py`: `KUNDINNEHALL`, alltså inkorgen, utkasten, leadsunderlaget, bolagets kedja och kunskapsbasprovet) svarar 403 med samma kod. Kundlistan, förbrukningen, händelserna och paketen berörs inte. Demokontot berörs aldrig |

**Vem som stängs ute:** Snajps personal, från varje kund som inte öppnat åtkomsten. Kunden
själv märker ingenting.

**Gjort först, i den här ordningen:**

1. Migration 201 är körd i miljön (`python scripts/railway_migrate.py --env <miljö>`, torrkörning
   först). Utan `supportatkomst_galler` kan frågan inte ställas, och svaret är då nej för varje
   kund (spärren släpper aldrig igenom det den inte kan läsa).
2. Varje kund som har ett pågående ärende hos supporten har fått veta att de öppnar åtkomsten
   under Inställningar › Säkerhet, och de som behöver hjälp har gjort det.
3. Sätt variabeln på `api` och `web` i samma veva. Pröva med en testkund: utan åtkomst ska
   Byt kund ge beskedet, med åtkomst ska besöket öppnas och raderna stå i kundens åtkomstlogg.

Tillbaka: ta bort variabeln på båda tjänsterna.

### `SNAJP_ADMIN_KRAVER_TVAFAKTOR`: plattformsadmin måste ha tvåstegsverifiering

| | |
|---|---|
| Var | `web` |
| Värde | Exakt `1` är på. Allt annat (`true`, `ja`, tomt, ingen variabel) är av, så att ett skrivfel inte tyst stänger ute någon |
| Av (i dag) | Tvåstegsverifieringen är valfri. Den som slagit på den måste ange koden vid inloggningen ändå |
| På | En plattformsadmin utan aktiv tvåstegsverifiering har ingen adminrätt (`getPlatformAdmin()` svarar null: layouten, API-proxyn och varje admin-åtgärd). Efter inloggningen skickas hen till `/settings/tvafaktor`, som leder till Inställningar › Plattformen › Tvåstegsverifiering, där inrullningen går att göra (`getPlatformAdminUtanTvafaktorkrav`, prövat i `lib/auth/tvafaktor-inrullning.test.ts`) |

**Vem som stängs ute:** varje plattformsadmin utan aktiv tvåstegsverifiering, tills hen rullat
in. Kunderna berörs inte. **Värst drabbad:** en admin som bara loggar in med Google eller
Microsoft. Inrullningen kräver lösenordet (`paborjaInrullning`: `kraver_losenord`), så ett
konto utan lösenord kan inte rulla in och blir utan adminrätt.

**Gjort först:**

1. Varje plattformsadmin har ett lösenord, och har slagit på tvåstegsverifieringen under
   Inställningar › Plattformen › Tvåstegsverifiering, med återställningskoderna sparade.
   Kontrollera i databasen att varje rad i `platform_admins` har en aktiv rad i `tvafaktor`.
2. Ägarrollen vet hur en admin som tappat både telefonen och koderna släpps in igen (`AUTH.md`,
   raden som tar bort `tvafaktor`-raden).
3. Sätt variabeln på `web`. Logga in som admin: utan kod ska adminytan inte öppnas.

Tillbaka: ta bort variabeln.


## DNS hos Loopia — automatiserat, utom API-användaren

`www.snajp.se` är tillagd i Railway och väntar på en CNAME. Posten sätts med

```bash
python scripts/loopia_dns.py            # visa nuvarande poster
python scripts/loopia_dns.py --apply    # sätt CNAME mot Railway
```

Skriptet talar XML-RPC mot `https://api.loopia.se/RPCSERV`, städar bort poster
som krockar med en CNAME på samma namn, och skriver ut zonen före och efter.

**API-användaren är VALFRI.** Utan `LOOPIA_API_USER` och
`LOOPIA_API_PASSWORD` i `.env.deploy` kör skriptet i kontrolläge: det slår upp
`www` live, säger om posten är satt, och skriver ut exakt vad som ska fyllas i
om den inte är det. Posten går att sätta för hand i kundzonen på två minuter —
målet är en DNS-post, inte ett API.

Skapa API-användaren om du vill kunna ändra DNS **härifrån** i framtiden.

API-användaren Den skapas i
kundzonen under **Kontoinställningar → LoopiaAPI** och är en egen inloggning,
skild från kontolösenordet. Lägg den i `.env.deploy`:

```
LOOPIA_API_USER=nagot@loopiaapi
LOOPIA_API_PASSWORD=...
```

Det är ett kontolösenord, alltså ett av undantagen i CLAUDE.md som alltid
kräver dig. Allt efter den punkten är ett kommando.

### Apex går inte att peka på Railway

Och det är inte en begränsning i skriptet:

* En CNAME får enligt DNS-standarden inte samexistera med andra poster på
  samma namn, och apex MÅSTE ha NS och SOA. Det kräver ALIAS/ANAME, som är en
  leverantörsspecifik utökning — Loopia har den inte.
* Railways plan tillåter dessutom bara **en** egen domän per tjänst, och den är
  använd av `www`. Apex avvisades med *"You have reached the limit for custom
  domains per service on your plan."*

**Löst 2026-10-20 utan handgrepp, via Vercel.** Loopias webbvidarebefordran
finns inte i LoopiaAPI, så i stället bär ett eget litet Vercel-projekt apex:

* Vercel-projektet `snajp-apex` (team `olofluns-projects`) innehåller bara en
  `vercel.json` med `redirects` som skickar `/` och `/:path*` permanent (308)
  till samma sökväg på `https://www.snajp.se`, plus en `index.html` med en
  länk som reserv. Appen ligger kvar på Railway; Vercel svarar bara på apex.
  Domänen är kopplad med `vercel domains add snajp.se snajp-apex`.
* Apex `A`-posten hos Loopia är `76.76.21.21` (Vercel), satt med
  `python ~/.agents/skills/loopia-vercel-domain/scripts/loopia_dns.py snajp.se
  --apex-a 76.76.21.21 --apply` (bara `@`-A-posterna byts; MX, NS, SPF och
  `www` rörs inte). Vercel utfärdade certifikatet själv när båda Loopias
  namnservrar svarade.
* Regeln `/:path*` ensam träffade inte roten: `https://snajp.se/` serverade
  `index.html` med 200. Därför står `/` som egen regel först.

`scripts/loopia_dns.py` säger till om apex står på Loopias parkering
(194.9.94.85/86) och pekar hit.

Verifiera kopplingen från Railways sida när DNS spridit sig:

```bash
python scripts/railway_doman.py --env main
```

Den skriver `OK` i stället för `VÄNTAR` när posten pekar rätt.

## Ny kund

```bash
python scripts/onboard_tenant.py --slug bolaget --name "Bolaget AB" --env preview
```

Skriptet gör de fem maskinella stegen: tenant + API-nyckel, workspace-kopplingen,
configfilen, KB-stubben och nyckeln till rätt Vercel-scope. Research, KB-innehåll,
logotyp och besiktning kräver ögon och skrivs ut som checklista. Se `TENANTS.md`.


---

## Faktiska identiteter

### Railway — det som gäller

| | Värde |
|---|---|
| Projekt | `b4ec4f98-2d00-4410-bfae-12fb69652d0b` |
| Miljöer | `main` (`47bc7047-a458-404b-a1de-ccec612cb96e`), `development` (`02c39616-1b8e-47b7-beea-d8c6cfba1acd`) |
| Tjänster | `web` (`0261f633-1247-4d92-b5ab-40c2a1828b90`), `api` (`5828c279-ad8f-429b-b5e1-969372db8a0a`), `Postgres` (en uppsättning per miljö) |
| `bokforing`, `leads` | **Bortlagda ur koden 2026-09-19.** `bokforing-webb/` och `leads-webb/` veks in i huvudappen (Kvitton och Iris under `/dashboard`). Miljövariablerna `BOKFORING_EXTERN_URL`, `BOKFORING_SSO_SECRET` och `LEADS_EXTERN_URL` är borttagna från `web` i båda miljöerna (2026-09-19). Railway-tjänsterna `bokforing`, `leads` och dubbletten `bokforing-4f55535c-…` raderades 2026-09-28 (med Sebbes ok) — de byggde från de borttagna katalogerna och fällde varje deploy sedan 09-19 med `railpack prepare exited with an error`, vilket fick releaser att se ut att faila fast web/api/support gick grönt. |
| `support` (båda miljöerna) | Fristående agentsajt ur `support-webb/` (leads-sajten bortlagd 2026-09-19, se raden ovan) — development 2026-09-15, main 2026-09-16 via `scripts/railway_agentsajt.py --tjanst <x> --env main --apply`. Samma mönster som bokforing: vänsterrail, /logga-in (`AGENTSAJT_EPOST`/`AGENTSAJT_LOSEN`), SSO-kundsession, generisk tenant-proxy under `/api/ag`. Domäner: `support-development` / `support-main.up.railway.app`. "Kör Agent"-knappen i webbens flik styrs av `SUPPORT_EXTERN_URL` på web-tjänsten, satt i båda miljöerna (`LEADS_EXTERN_URL` försvann med leads-tjänsten) | Står kvar tills Anton och Sebbe avgjort om supportportalen ska vika in i huvudappen som de andra två. |
| Deploy-gren, main | **`main`** (omlagd 2026-09-15, var `railway-main`; verifierat mot `deploymentTriggers` 2026-09-28) |
| Deploy-gren, development | **`development`** (omlagd 2026-08-27, var `railway-development`) |

### Miljön `crm`: Snajp CRM för sig (2026-11-28)

En egen, TOM miljö för grenen `crm`, så att CRM:et går att se utan att
`development` rörs. Skapad med `python scripts/railway_crm_miljo.py --apply`
(körbart igen; utan `--apply` visas bara läget).

| | Värde |
|---|---|
| Miljö | `crm` (`da3dc201-2bd2-4665-b5ac-a69d7265c811`) |
| Tjänst | `crm-web` (`609d904a-62bc-4514-b687-f9ebb6acf47d`), bygger grenen `crm`, region Amsterdam |
| Adress | `https://crm-web-crm-f9e3c48e.up.railway.app/forhandsvisning/crm` |
| Variabler | `AUTH_SECRET` (slumpad), `AUTH_TRUST_HOST`, `NEXT_PUBLIC_SITE_URL`, `SITE_URL`. Ingen databas, inga nycklar |

Miljön är inte en kopia av `development`, med flit: en kopia tar med sig
adressen till development-databasen, som är en spegel av produktionen. Det som
går att se är förhandsvisningen med påhittad data. Inloggning och `/api/health`
fungerar inte där. Mer i `docs/crm/HANDOFF-2026-11-28.md`, avsnitt 9.

Verifierat mot Railways API — grenarna är lästa ur `deploymentTriggers`, inte
antagna. Senast omkontrollerat 2026-08-27 efter omläggningen av development.

### Nödbromsen `GAMLA_GRANSSNITTET`: dagens app en release till (steg 7, 2026-12-03)

Sedan steg 7 är Snajp CRM gränssnittet på `/dashboard` och `/admin` för alla kunder och
för plattformsadmin, utan flaggor per kund. Dagens app (arbetsytan, adminytan och
inställningarna) ligger kvar under `app/gamla/` och nås bara med nödbromsen.
Inloggningen, återställningen och onboardingen är undantagen: `/login`, `/auth/reset` och
`/onboarding` visar dagens sidor (`components/auth/LoginForm.tsx`,
`ResetPasswordForm.tsx`, `OnboardingWizard.tsx`) med och utan bromsen, med valet mellan
provperioden och testläget inlagt i onboardingen (Antons beslut 2026-12-03: en ny kund
ska inte möta två formspråk i samma flöde).

**Dra bromsen:** sätt variabeln `GAMLA_GRANSSNITTET=1` på tjänsten `web` i den miljö det
gäller (`main` eller `development`), i Railways gränssnitt eller med Railways API. Bara
exakt värdet `1` gäller; allt annat (`true`, `ja`, tomt) är av. Railway startar om
tjänsten när variabeln ändras, så bromsen gäller efter omstarten, utan ny deploy. Proxyn
(`proxy.ts`, `lib/crm/omdirigering.ts`) skriver då om (rewrite, inte redirect)
`/dashboard`, `/admin` och `/settings` till `/gamla/...`: kunderna ser dagens app på
sina vanliga adresser. `/login`, `/auth/reset` och `/onboarding` skrivs inte om, eftersom
de redan är dagens sidor.

**Släpp bromsen (backa tillbaka):** ta bort variabeln från `web` i samma miljö (eller sätt
den till något annat än `1`). Railway startar om tjänsten och det nya gränssnittet gäller
igen. Utan bromsen svarar `/gamla/...` 404, också om adressen skrivs direkt.

**Det bromsen inte gör, och det den gör utöver omskrivningen:**

- **Testlägets lås i gränssnittet.** Dagens app bakom bromsen har inga av testlägets lås
  (`components/crm/app/testlage/`): backendens spärrar gäller ändå (inget skickas, inget
  kopplas, taket), men CSV-exporterna i dagens leadslistor och säljlista byggs i webbläsaren
  och är öppna för en testkund medan bromsen är dragen (docs/crm/TESTLAGE.md § 1.5).

- **Den omvända vägen.** Med bromsen dragen leder en adress som bara det nya gränssnittet
  har till närmaste flik i dagens app i stället för 404 (`gammalReserv` i
  `lib/crm/omdirigering.ts`): Leads-vyerna (`/dashboard/leads/<vy>`) till dagens Leads med
  `?vy=` och `?lead=` kvar, Support-vyerna till dagens Kundtjänst, inställningarna till
  dagens `/settings/<slugg>` (eller `/settings`), Kvittons undersidor till `/dashboard/kvitton`,
  loggen (`/admin/logg[/id]`) till dagens `/admin/korningar[/id]`, och de gamla `/crm/...`
  likaså. Kunder och Data (`/dashboard/bolag` med flera), som dagens app saknar, leder till
  översikten `/dashboard`. Den är liten med flit: kunden hamnar på rätt flik, inte alltid
  på samma post.
- **Hjälpens agent vet inte om bromsen.** Backenden (`snajp-support/app/tenants/snajp_hjalp.py`,
  `plats`) avgör gränssnittet ur sökvägen, och allt under `/dashboard` och `/admin` räknas som
  Snajp CRM. Med bromsen dragen får en kund i dagens app därför hjälpens svar för det nya
  gränssnittet (vägar och knappar som inte finns där). Bara `/settings/...` känns igen som
  dagens app. Det byggs ingen koppling för det: bromsen är en nödåtgärd för en kort tid.
- Miljön `crm` (`CRM_FORHANDSVISNING=1`) leder hela den inloggade ytan till förhandsvisningen
  oavsett broms.

**Bromsen finns en release till.** När det nya gränssnittet gått en release i produktionen
utan att bromsen behövts tas den bort i en egen ändring, tillsammans med `app/gamla/`,
`gammalOmskrivning` och `gammalReserv` i `lib/crm/omdirigering.ts`, grenen i `proxy.ts`,
`/gamla` i `protectedRoutePrefixes` och matchern, och den här texten.

### Vercel och Supabase (2026-08-15) — LEGACY

| | Värde |
|---|---|
| Vercel-projekt | `snajp` — `prj_ZXXMG8Jlz0zHeLdg5NTMhN0tHpw9` |
| Preview-alias | `https://snajp-git-development-olofluns-projects.vercel.app` |
| Supabase produktion | `spsmblyvasagpekjmgmf` (org Snipe, eu-west-1) |
| Supabase preview-gren | `eppgmjswfnrfwnqvtrge`, persistent, `with_data: true` |

Hemligheter och anslutningssträngar ligger i `.env.deploy` (gitignorerad).

Render-raderna och avsnittet om Render-driftkontrollen är struket 2026-11-18:
Render är avvecklat, se avsnittet "Render" ovan.

## Migrationer 028 och 029 — kör BÅDA före rollbytet

Bevisade mot preview-spegeln, med produktionens verkliga datamängd:

- **028** stoppar kraschen `invalid input syntax for type uuid: ""`. Efter en
  skopad fråga blir `app.tenant_id` tom sträng, inte NULL, för resten av
  anslutningen — och varje senare oskopad fråga föll på `''::uuid`.
- **029** stoppar TYSTNADEN. 028 räckte inte: `list_agent_runs_all` gav 0 rader
  trots 10 i databasen, och kundöversikten fyra kunder med nollställda tal.
  Trovärdiga men felaktiga siffror är värre än en tom vy.

Efter båda, mätt som `snajp_app` utan BYPASSRLS: rätt antal överallt, och
skopade frågor ger fortfarande en delmängd — isoleringen håller.


---

## Två fällor som slog till på riktigt vid uppsättningen

**1. `vercel env rm NAME preview` raderar HELA posten.**
Vercel lagrar en variabel som gäller flera miljöer som EN post. `SNAJP_SUPPORT_URL`
och `SNAJP_INTERNAL_API_KEY` gällde "Production, Preview" — att sätta ett
preview-värde tog bort dem ur **produktionen**. Upptäckt genom att lista
scopet efteråt, inte av något felmeddelande.

`scripts/keys.py:vercel_env_set()` vägrade efter det att skriva till en delad
post. Funktionen togs bort 2026-11-18 med resten av Vercel-skrivvägen.

**2. Preview-deployen är SSO-skyddad, och ska förbli det.**
`ssoProtection` är på för allt utom egna domäner, så `*.vercel.app` kräver
Vercel-inloggning. Med spegelregeln innehåller previewen riktig kunddata —
att stänga av skyddet vore ett dataläckage.

Följden: automatiserad verifiering (`scripts/verify_inv_sec_010.sh`) når inte
preview-frontenden. Skapa en **Protection Bypass for Automation**-token i
Vercel → Settings → Deployment Protection, och skicka den som
`x-vercel-protection-bypass`. Då kommer skript in medan människor fortfarande
måste logga in.

**3. Supabases direktvärd (`db.<ref>.supabase.co`) nås inte från Render.**
Den är IPv6-only. `DATABASE_URL` måste använda pooler-värden
(`aws-1-eu-west-1.pooler.supabase.com:6543`) med användarnamnet
`<roll>.<projektref>`. Symptomet är inte ett anslutningsfel utan att tjänsten
tyst faller tillbaka på `MemoryStorage` — vilket `/health/ready` numera säger
rakt ut med `storage: "memory"`.


---

## Neon som fallback

Beslut 2026-08-16: vi utvärderar Supabase-branching, och behåller Neon som
alternativ om speglingen visar sig otillräcklig. Neon har mer trogen
grenspegling och gratis branching (100 projekt, 10 grenar per projekt).

**Priset för ett byte är inte databasen — det är inloggningen.** Mätt i den här
kodbasen:

- **21 referenser** till `auth.users` / `auth.uid()` i 6 migrationsfiler
- **14 auth-anrop** över **13 filer** (`signInWithOAuth`,
  `exchangeCodeForSession`, `resetPasswordForEmail` …)
- Främmande nycklar från `platform_admins`, `workspace_invites` och `profiles`
  rakt in i `auth.users`
- Triggern `on_auth_user_created`, som skapar workspacet vid registrering

Ett byte kräver alltså att autentiseringen skrivs om — mot Neon Auth, Clerk
eller Auth.js — inte bara att anslutningssträngen ändras.

**Vad som skulle göra bytet billigare:** RLS-policyerna delar redan databasen i
två halvor. Backendens tabeller (`ss_*`, `agent_*`) grindas enbart på
`app.tenant_id` och rör aldrig `auth.uid()`. Bara dashboardens tabeller behöver
Supabase. Backenden skulle alltså kunna flytta först, med
`workspaces.ss_tenant_id` nedgraderad från främmande nyckel till mjuk referens.

Utvärderingskriterium: om Supabase-grenens spegling driver isär från
produktionen på ett sätt som gör utvärderingar otillförlitliga, är det signalen
att ta Neon-spåret.


---

## Varför Supabase-workflowen visade MIGRATIONS: FAILED

> **LEGACY.** Supabase-grenen används inte längre. Felet är dokumenterat
> i `MIGRATIONS-PENDING.md`, där beslutet att lämna grenen som den är
> också står. Migrationer körs mot Railway.

Två numreringssystem som aldrig möttes.

Repots filer heter `000_base_schema.sql`, `019_rate_limit.sql` och så vidare —
Supabase läser versionen som `000`, `019`. Men allt som faktiskt applicerats
gjordes via Management-API:t, som registrerar sina egna **14-siffriga
tidsstämplar** (`20260815150826`).

Uppmätt i produktionen före fixen:

    totalt: 30    tidsstämplade: 30    repo-numrerade: 0

Branching-workflowen läser `db/migrations/` från git-grenen, ser
versionerna `000`–`029`, hittar ingen av dem i `schema_migrations` och försöker
applicera **alla trettio**. De faller direkt, eftersom tabellerna och policyerna
redan finns.

Det var alltså aldrig ett fel i migrationerna. Databasen var korrekt hela
tiden — bokföringen sa bara emot.

**Fixen:** repots versionsnummer är nu registrerade som applicerade i BÅDE
produktionen och grenen. Ingen SQL kördes om; bara liggaren stämmer nu med
verkligheten.

**Regel framåt:** applicera migrationer så att versionen matchar filnamnet, och
kontrollera efteråt:

```sql
select count(*) from supabase_migrations.schema_migrations where version ~ '^[0-9]{1,3}$';
-- ska vara lika många som antalet filer i db/migrations/
```

## Spegling main → development och Flytta till main (plan del E, 2026-10-02)

- **Nattlig spegling:** `.github/workflows/spegla-dev.yml` (cron 02:00 UTC) kör
  `scripts/railway_seed_dev.py --apply --behall-flyttko` med `.env.deploy` ur
  repo-hemligheten `ENV_DEPLOY`. Envägs: truncate + copy, markören
  `public.mirror_meta` sätts sist. Schemaversionerna måste matcha, annars
  avbryter skriptet (kör migrationerna mot development först).
- **Allt oflyttat i development försvinner vid speglingen.** Det som ska sparas
  flyttas INNAN, via Byt kund → Flytta till main (bara synlig i development, bara
  för plattformsadmin, bara under ett kundbesök).
- **Flyttvägen:** development-api bygger ett paket (mejl eller körning med
  prospekt), signerar det med HMAC-SHA256 (`FLYTT_NYCKEL`) och POSTar till
  `FLYTT_MAL_URL/api/admin/flytt/importera`. Mottagaren kräver ingen masternyckel
  (den kan inte: annan miljö, annan nyckel) utan verifierar signaturen, vägrar i en
  spegel (409) och importerar idempotent. Kvitto per rad i `dev_flytt_ko`.
- **Variabler (Antons hand, `scripts/keys.py`):** `FLYTT_NYCKEL` i main OCH
  development (samma värde), `FLYTT_MAL_URL` bara i development (mains api-URL).
  Utan dem är vägen stängd och panelen säger det.
- **Spärren:** `--behall-flyttko` vägrar spegla om en flytt misslyckats de senaste
  sju dagarna. Invariant: INV-DATA-003.
