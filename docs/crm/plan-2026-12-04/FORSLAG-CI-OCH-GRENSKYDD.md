# Förslag: CI och grenskydd innan den kodande agenten får skrivrätt (del L1 till L3)

> **Ersatt 2026-12-17. Följ inte det här dokumentet.** Det som byggdes står i `DEPLOY.md`, avsnitten
> "CI:s hemligheter i miljöer, och skyddet på `development` (steg S3)" och "Den kodande agenten:
> `KA_PA`". Tre saker här säger emot det byggda:
>
> - Avsnitt 3: `drift-main` har **ingen** granskare som måste godkänna. Med en sådan väntar
>   migrationerna efter release-mergen på ett godkännande.
> - Avsnitt 4: ingen miljö `release` används. Jobbet `granska` ligger i `drift-development`.
> - Avsnitt 7, 8 och 10: det finns ingen kontroll `ka-grind` och inget arbetsflöde `ka-grind.yml`.
>   Grinden (`snajp-support/app/ka/grind.py`, med `scripts/ka_grind.py` som kommandorad) körs i
>   dirigenten. Görs `ka-grind` till en obligatorisk kontroll
>   rapporteras den aldrig, och då spärras varje ändringsbegäran mot `development`. Kontrollerna som
>   krävs är `Verify` och `säkerhets- och AI-frågan besvarad` (DEPLOY.md, S3 steg 4).
>
> Avsnitt 9 (apparna) är också ersatt: dirigenten har en enda nyckel, `KA_KORAR_NYCKEL`, och
> publiceringen sker från körar-repots arbetsflöden. Resten står kvar som bakgrund till besluten.

Skrivet 2026-12-04 av byggaren för del L (`PLAN-STORA-DELAR.md`). **Ett förslag, inte en ändring.**
`.github/` ägs av Anton (`CODEOWNERS`), och arbetsflöden med hemligheter ska han ändra själv.
Ingenting här är inlagt i `.github/`, och inga regler är ändrade hos GitHub. Det enda som är ändrat i
koden är `scripts/pr_granskning.py` (agentens identitet undantas inte längre, se avsnitt 6).

Antons ord om flödet, ur planen: "en egen branch och deploy med ändringen byggs enbart mot kundens inlogg
och mergas automatiskt UTAN människa, efter review av en agent som sett verifierat ändringen med sina
ögon". Det här dokumentet är det som måste vara stängt innan en agent får skriva en gren i repot.

## 1. Grundfrågan, och varför den är svårare än planen säger

Planens fråga per arbetsflöde: **kan kod ur en agents gren köras med en hemlighet?**

Läsningen av arbetsflödena gav tre vägar dit, inte en:

1. **Ett arbetsflöde som körs på `pull_request` och kör ändringens egen kod med en hemlighet.** Jobbet
   `granska` i `migrera.yml` (planens fynd 5).
2. **En `GITHUB_TOKEN` med skrivrätt i ett jobb som kör ändringens kod.** Jobbet `verify` i `verify.yml`
   har `actions: write` och `issues: write` också på en ändringsbegäran från repots egna grenar, och kör
   ändringens kod (pytest, `npm ci`, `scripts/overvakning_dodman.sh`). Med `actions: write` kan koden
   starta ett annat arbetsflöde med `workflow_dispatch` på sin egen gren (`gh workflow run synk.yml
   --ref ka/...`), och det arbetsflödet kör då **grenens** version av sina skript med produktionens
   databaslösenord. GitHub hindrar att en `GITHUB_TOKEN` startar nya körningar, men gör undantag just för
   `workflow_dispatch`. Grinden stoppar inte det här: CI kör på ändringen innan dirigenten hunnit pröva den.
3. **Hemligheter som inte är bundna till en gren.** `ENV_DEPLOY` och `RAILWAY_*_PG_*` ligger som
   repohemligheter och lämnas till varje körning som når dem, oavsett gren. Den som kan starta ett
   arbetsflöde på en egen gren (`workflow_dispatch` med `--ref`) eller lägga till ett arbetsflöde i en gren
   som körs på `push` får dem.

Den hållbara stängningen är därför tre lager, och de två första gäller oavsett agenten:

- **Hemligheterna flyttas till miljöer hos GitHub** (`drift-main`, `drift-development`) med regeln att
  bara grenarna `main` respektive `development` får använda miljön. Då når ingen annan gren dem, oavsett
  hur körningen startades. Det stänger väg 1 och 3 för alla arbetsflöden på en gång.
- **Inget jobb som kör en ändringsbegärans kod har skrivrätt med `GITHUB_TOKEN`.** Det stänger väg 2.
- **Agentens identitet (en app hos GitHub) får `contents: write` och `pull_requests: write`, aldrig
  `workflows`, `actions` eller `administration`.** Utan `workflows` kan den inte lägga till eller ändra en
  fil under `.github/workflows/`; GitHub nekar pushen.

## 2. Genomgång av varje arbetsflöde

| Arbetsflöde | Utlösare | Hemligheter och skrivrätt | Kan kod ur en agents gren köras med en hemlighet? | Förslag |
|---|---|---|---|---|
| `migrera.yml`, jobbet `kor` | `push` till `development`/`main` (bara `db/migrations/**`), `workflow_dispatch` | `ENV_DEPLOY`, `RAILWAY_*_PG_*` | **Ja via `workflow_dispatch`**: den som kan starta flödet väljer gren (`--ref`), och grenens `scripts/railway_migrate.py` körs med lösenorden. Via `push` nej (bara de två grenarna) | Miljöbundna hemligheter (avsnitt 3), och `if: github.ref == 'refs/heads/development' \|\| github.ref == 'refs/heads/main'` på jobbet |
| `migrera.yml`, jobbet `granska` | `pull_request` mot `main` från repots egna grenar | `SCHEMA_LASNYCKEL`, i reserven `ENV_DEPLOY` och `RAILWAY_*_PG_*` | **Ja**: kör ändringens `scripts/releasens_migrationer.py` och `railway_migrate.py` med hemligheterna. En agent som öppnar en ändringsbegäran mot `main` från sin gren får ut dem | Diffen i avsnitt 4: bara `development` → `main`, bara av en känd författare, och miljön `release` |
| `verify.yml` | `pull_request` (alla), `push` till `development`/`main` | Inga hemligheter, men `actions: write` och `issues: write` | **Indirekt ja**: ändringens kod körs med en token som kan starta `synk.yml` eller `migrera.yml` på grenen (väg 2) | Läsrätt för ändringsbegäran; dödmanskontrollerna och reserven bara på `push` (avsnitt 5). Lägg till `npm test` |
| `pr-granskning.yml` | `pull_request` | Inga, `contents: read`, `persist-credentials: false` | Nej | Inget. `scripts/pr_granskning.py` undantar inte längre agentens identitet (ändrat i koden) |
| `synk.yml` | `workflow_dispatch` | `ENV_DEPLOY`, `RAILWAY_*_PG_*` | **Ja via `--ref`**: grenens `scripts/railway_synk.py` körs med båda databasernas lösenord | Miljöbundna hemligheter, och samma `if` på grenen som ovan |
| `overvakning.yml` | `schedule`, `workflow_dispatch` | `issues: write` | Via `--ref`: grenens skript med en token som kan skriva ärenden. Ingen hemlighet | `if: github.ref == 'refs/heads/development' \|\| github.ref == 'refs/heads/main'` på jobbet |
| `sakerhetsbevakning.yml` | `schedule`, `workflow_dispatch` | `issues: write` | Som ovan | Som ovan |
| `indexnow.yml` | `push` till `main`, `workflow_dispatch` | Inga lästa hemligheter | Nej via `push`. Via `--ref` körs grenens skript, utan hemlighet | Samma `if` som ovan, för ordningens skull |

**Agentens egna grenar triggar inget med hemligheter på `push`:** inga arbetsflöden körs på `push` till
andra grenar än `development` och `main`. Det håller så länge agenten inte kan lägga till ett nytt
arbetsflöde, alltså så länge appen saknar behörigheten `workflows`.

## 3. Hemligheterna till miljöer (det viktigaste steget)

Hos GitHub, under Settings › Environments:

1. Skapa `drift-development` med Deployment branches: **Selected branches**, `development`.
2. Skapa `drift-main` med Deployment branches: **Selected branches**, `main`, och Required reviewers: Anton.
3. Flytta `RAILWAY_DEVELOPMENT_PG_*` till `drift-development` och `RAILWAY_MAIN_PG_*` till `drift-main`.
   `ENV_DEPLOY` (den breda reserven) tas bort helt när de smala är på plats, eller flyttas till `drift-main`.
4. Varje jobb som behöver dem får `environment: drift-development` eller `drift-main`. Ett jobb som
   behöver båda (`synk.yml`, `granska`) delas i två jobb eller läggs på `drift-main`.

En repohemlighet går inte att begränsa till en gren. En miljöhemlighet gör det, oavsett utlösare.

## 4. Den exakta ändringen av jobbet `granska` i `.github/workflows/migrera.yml`

Villkoret snävas till release-ändringsbegäran (`development` → `main`) av en känd författare, och jobbet
läggs i miljön `release`, vars hemligheter bara lämnas ut när Anton godkänt körningen. `<SEBBES-INLOGGNING>`
fylls i av Anton: byggaren känner inte inloggningen och har inte gissat den.

```diff
   granska:
     name: releasens migrationer
-    # Bara PR:er från repots egna grenar: en PR från en fork har inga hemligheter.
-    if: github.event_name == 'pull_request' && github.event.pull_request.head.repo.full_name == github.repository
+    # Bara release-PR:en development -> main, från repot självt och av en känd författare.
+    # En agents gren (ka/...) och varje annan gren får aldrig de här hemligheterna:
+    # jobbet kör ändringens egen kod (scripts/releasens_migrationer.py, railway_migrate.py).
+    # Planen 2026-12-04 del L1.
+    if: >-
+      github.event_name == 'pull_request'
+      && github.event.pull_request.head.repo.full_name == github.repository
+      && github.event.pull_request.head.ref == 'development'
+      && contains(fromJSON('["oloflun", "<SEBBES-INLOGGNING>"]'), github.event.pull_request.user.login)
     runs-on: ubuntu-latest
     timeout-minutes: 10
+    # Hemligheterna lämnas bara ut till miljön, och miljön tar bara grenen development
+    # (Settings > Environments > release > Deployment branches: development).
+    environment: release
     env:
       SCHEMA_LASNYCKEL: ${{ secrets.SCHEMA_LASNYCKEL }}
```

Och samma skydd på jobbet `kor` (och `synk.yml`), så att en `workflow_dispatch` med `--ref` på en annan
gren aldrig når lösenorden:

```diff
   kor:
-    if: github.event_name != 'pull_request'
+    if: >-
+      github.event_name != 'pull_request'
+      && (github.ref == 'refs/heads/development' || github.ref == 'refs/heads/main')
     runs-on: ubuntu-latest
```

Om grenskyddet på `main` kräver kontrollen `releasens migrationer`: en kontroll som hoppas över räknas
som godkänd av GitHub, så en ändringsbegäran mot `main` från en annan gren än `development` måste stoppas
av regelsamlingen (avsnitt 7, regeln om att bara `development` får gå till `main`), inte av det här jobbet.

## 5. `verify.yml`: läsrätt för ändringsbegäran, och `npm test`

```diff
   verify:
     name: Verify
     if: github.event_name != 'pull_request' || (github.head_ref != 'development' && github.head_ref != 'main')
     runs-on: ubuntu-latest
     timeout-minutes: 30
     permissions:
       contents: read
-      # write: säkerhetsbevakningens reserv startar flödet (workflow_dispatch).
-      actions: write
-      issues: write
```

Dödmanskontrollerna och säkerhetsbevakningens reserv flyttas till ett eget litet jobb som bara körs på
`push` till `development` och `main`, och som inte checkar ut någon ändringsbegäran:

```yaml
  bevakning:
    name: dödman och reserv
    if: github.event_name == 'push'
    runs-on: ubuntu-latest
    timeout-minutes: 5
    permissions:
      contents: read
      actions: write
      issues: write
    steps:
      - uses: actions/checkout@v7
        with:
          persist-credentials: false
      # De tre stegen "dödman - har övervakningen gått?", "säkerhetsbevakningens reserv" och
      # "dödman - har säkerhetsbevakningen gått?" flyttas hit oförändrade, utan villkoret
      # på pull_request (jobbet körs bara på push).
```

`npm test` körs inte i CI i dag. Testerna (`node --test` på `.ts`-filer) behöver Node 22.6 eller senare;
CI kör Node 20. Förslaget byter version och lägger till steget efter typkontrollen:

```diff
       - uses: actions/setup-node@v7
         if: ${{ !cancelled() && steps.omfang.outputs.kod == 'true' }}
         with:
-          node-version: 20
+          node-version: 24
           cache: npm

       - name: npm run type-check
         if: ${{ !cancelled() && steps.omfang.outputs.kod == 'true' }}
         run: |
           npm ci
           npm run type-check
+
+      - name: npm test
+        if: ${{ !cancelled() && steps.omfang.outputs.kod == 'true' }}
+        run: npm test
```

Lokalt körs sviten i dag med Node 24.11 (`node --test "lib/crm/*.test.ts" "lib/snajp/*.test.ts"`, 632
gröna 2026-12-04). Hela `npm test` (`lib/**/*.test.ts`) är inte körd i CI förut och kan ha röda tester
utanför de två katalogerna: kör den en gång för hand innan steget görs obligatoriskt.

## 6. `scripts/pr_granskning.py` (ändrat i koden, med test)

Före ändringen undantogs varje ändringsbegäran från en inloggning som slutar på `[bot]`. Agentens app
hade då sluppit säkerhets- och AI-frågan. Nu undantas bara `dependabot[bot]` (`UNDANTAGNA_BOTAR`), och
en gren med agentens prefix `ka/` undantas aldrig, oavsett vem som öppnat den eller vilken gren den går
mot. Test: `tests/test_pr_granskning.py`. `tests/invariants/test_inv_proc_001.py` är oförändrat och grönt.

## 7. Regelsamlingen för `development`

`development` har inget skydd i dag (planens fynd 3) och deployar sig själv mot spegeln av produktionen.
Förslag till en regelsamling (Settings › Rules › Rulesets › New branch ruleset), mål: `development`:

| Regel | Värde | Varför |
|---|---|---|
| Restrict deletions | på | Grenen deployar; en radering är en driftstörning |
| Block force pushes | på | Ingen ska kunna skriva över historiken, inte heller en agent |
| Require a pull request before merging | på, 0 godkännanden krävs av människa | Agentens ändring går alltid som ändringsbegäran; Antons flöde utan människa behåller sin form |
| Require status checks to pass | `Verify`, `säkerhets- och AI-frågan besvarad`, `ka-grind` (avsnitt 8), och granskarens kontroll när L7 finns | Grinden och granskaren blir obligatoriska, inte rådgivande |
| Require branches to be up to date | på | Granskarens ja gäller en bestämd version |
| Dismiss stale approvals / ny push gör godkännandet ogiltigt | på | Planens krav: "en ny push gör det ogiltigt" |
| Bypass list | Repository admin (Anton), och Sebbes roll om han ska fortsätta pusha direkt | Se nedan |

**Det som måste kontrolleras mot GitHub när steget görs:** repot ägs av ett användarkonto. Där går det inte
att ge en app rätt att gå förbi reglerna (planens fynd 3), och om Sebbe kan stå på undantagslistan beror
på hans roll i repot. Antingen pushar Anton och Sebbe direkt med undantaget, eller så går även deras
arbete som ändringsbegäran. Det är Antons val.

För `main` gäller i dag regelsamlingen `main-3`. Förslag: lägg till regeln att bara `development` får gå
till `main` (Restrict source branch, om planen hos GitHub har den, annars ett villkor i ett obligatoriskt
jobb som fäller allt annat än `head.ref == 'development'`).

## 8. Arbetsflödet för grinden, utan hemligheter (färdig fil att klistra in)

Spara som `.github/workflows/ka-grind.yml`. Det körs på varje ändringsbegäran från en gren med agentens
prefix, utan hemligheter och med läsrätt. I CI prövas filerna, konstruktionerna och storleken. Kundens ord
prövas av dirigenten i backenden, som är den enda som har ärendets text (`app/ka/dirigent.py`); CI har den
inte och ska aldrig få den.

```yaml
# Grinden för den kodande agentens ändringar (planen 2026-12-04, del L3).
#
# Utan hemligheter och med läsrätt. Prövar tillåtna och spärrade filer, förbjudna
# konstruktioner och storleken (scripts/ka_grind.py). Kundens ord prövas av dirigenten i
# backenden, som har ärendets text; den lämnas aldrig hit.
#
# Skriptet läses ur BASGRENEN, inte ur ändringen: en ändring kan aldrig skriva om sin
# egen grind. Ändringens kod checkas ut men körs aldrig.
name: ka-grind

on:
  pull_request:
    types: [opened, reopened, synchronize]

permissions:
  contents: read

jobs:
  grind:
    name: ka-grind
    if: startsWith(github.head_ref, 'ka/')
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - name: grinden ur basgrenen
        uses: actions/checkout@v7
        with:
          ref: ${{ github.event.pull_request.base.sha }}
          path: bas
          persist-credentials: false
      - name: ändringen, bara som data
        uses: actions/checkout@v7
        with:
          ref: ${{ github.event.pull_request.head.sha }}
          path: andring
          fetch-depth: 0
          persist-credentials: false
      - name: pröva ändringen
        shell: bash
        env:
          BAS: ${{ github.event.pull_request.base.sha }}
          TOPP: ${{ github.event.pull_request.head.sha }}
          TITEL: ${{ github.event.pull_request.title }}
          TEXT: ${{ github.event.pull_request.body }}
        run: |
          set -euo pipefail
          cd andring
          git diff --no-color "$BAS...$TOPP" > ../andring.diff
          git log --format=%B "$BAS..$TOPP" > ../commits.txt
          cd ..
          printf '%s\n\n%s\n' "$TITEL" "$TEXT" > pr.txt
          : > arende.txt
          python3 bas/scripts/ka_grind.py --diff andring.diff --arende arende.txt \
            --commits commits.txt --text pr.txt
```

Anmärkningar: `ka_grind.py` läser `package.json` ur sin egen rot (basgrenens), så ett beroende som
ändringen lägger till räknas som nytt. Titel och text går in som miljövariabler, aldrig inklistrade i
skriptet, så att en titel med skalkod inte körs. Kontrollen `ka-grind` görs obligatorisk för
`development` (avsnitt 7).

## 9. Agentens app hos GitHub (L0, Antons steg)

| Behörighet | Värde |
|---|---|
| Contents | Read and write (bara för att pusha grenen `ka/...`) |
| Pull requests | Read and write |
| Checks | Read |
| Workflows | **Ingen** |
| Actions | **Ingen** |
| Administration, Secrets, Environments | **Ingen** |

Dirigentens app (som slår på den automatiska mergen och sätter granskarens status) är en annan app än den
kodande agentens, med `pull_requests: write`, `checks: write` och `contents: read`. Ingen av dem får
`workflows`. Som extra härdning (planen L6) kan den kodande agenten arbeta i en egen kopia av repot och
öppna ändringsbegäran därifrån: en ändringsbegäran från en kopia får aldrig hemligheter i CI.

## 10. Ordningen

1. Hemligheterna till miljöer (avsnitt 3). Värt att göra oavsett agenten.
2. `granska` och `kor` snävas (avsnitt 4), `verify.yml` får läsrätt (avsnitt 5).
3. Regelsamlingen för `development` (avsnitt 7) och arbetsflödet `ka-grind` (avsnitt 8).
4. Apparna (avsnitt 9), först därefter L6 till L8 och `KA_PA`.
