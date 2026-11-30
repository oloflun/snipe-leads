# Handoff till Anton 2026-11-29 natt: Sebbes session på den kritiska vägen

**Från:** Sebbe (sessionen kördes med Claude, 2026-11-29 kväll och natt).
**Till:** Anton, när kvoten är tillbaka 2026-12-02, eller tidigare om du läser i webbläsaren.
**Gren:** `crm-sebbe`, öppen som [PR 115](https://github.com/oloflun/snipe-leads/pull/115) mot `crm`.
Ingenting är pushat till `development` eller `main`.

Den här filen är ingången. Detaljerna står i `HANDOFF-2026-11-29.md` (avsnitten "K1 klart", "K1 granskat
och rättat", "K3: Verify har körts" och "K3 förberett lokalt") och i växlingens punkter.

## Läget på en minut

| | Läge | Var |
|---|---|---|
| K1 Översikten utan tillägget | **klart**, granskat i två omgångar, sex fel rättade | `bf300952` på `crm`, rättningarna i PR 115 |
| K2 Länkarna för Leads-kunden | **granskat i koden**, två fel rättade, två kvar för dig (se K2 nedan). Inte kört inloggat | PR 115 |
| K3 CI grön | **Verify grön** på PR 115 (`77060f8d`): migrationskedjan 000–169 från noll, CRM-lagret med asyncpg, typkontroll, Docker | PR 115, körning 46308602126 |
| K4 Backendens grindar | väntar på ditt ja, inget gjort | `VAXLINGEN-TILL-MAIN.md` § 0 |
| K5 Kört inloggat | inte gjort, väntar på ditt beslut om testmiljö | |
| K6–K8 | inte påbörjade, dina merges | |
| Egen Railway-miljö för Sebbe | skriptet klart, **miljön inte skapad** (åtkomst saknas) | nedan |

**Kunden 2026-11-30:** K3–K7 hann inte bli klara i natt. K4, K5, K6 och K7 kräver ditt ord i varje steg.
Den säkra reserven från handoffen gäller: onboarda i dagens app på main och slå på läget `crm` för
arbetsytan när K1–K7 är gröna.

## K2: länkarna för Leads-kunden (2026-11-30)

Tre oberoende granskare följde koden väg för väg för en Leads-kund utan tillägget (länkar ut ur skalet,
vägen in efter inloggning, onboarding och mejlkoppling, och roller), och varje fynd prövades av en
skeptiker. Fyra fel bekräftades, alla med lågt allvar; tre fynd fälldes som redan kända.

| Fel | Läge |
|---|---|
| Iris inställningar, fliken Utskick: "Öppna Spärrar" ledde till helsidan om tillägget | **rättat**: länken visas bara med tillägget (`UtskickSektion.tsx`) |
| Kommandopaletten visade Skapa-kommandon för Kunder och Data (Nytt bolag, Ny spärr ...) utan tillägget, och bolagssöket gav 403 vid varje tangent | **rättat**: bara kommandon vars vy den som tittar når, bolagssöket bara med Bolag (`Kommandopalett.tsx`) |
| Företaget: knappen "Ändra i uppstartsformuläret" leder till `/onboarding`, som skickar en färdig kund vidare till översikten. Formuläret öppnas aldrig, och det är den första inställningssidan | **ditt beslut**: ta bort knappen och skriv att uppgifterna ändras via Snajp, eller ett ändringsläge på `/onboarding`. Samma rundgång finns i dagens app |
| Kommandopaletten saknar sektionerna som öppnas i dagens app (Plan och fakturering, Tillägg, Notiser, Tema) | **kvar**: paletten borde läsa samma källa som menyn (`menyGrupper`, `menyvag`). Lågt allvar |

Fällda som redan kända: leadets historik länkar till dagens Att göra för att svara, och en kund som
onboardar själv landar i `/dashboard` tills läget `crm` slås på (K8, ditt handgrepp).

Kontrollerat i förhandsvisningen: utan tillägget ingen spärrlänk och inga Skapa-kommandon; med
tillägget båda som förut. Typkontrollen 0 fel, 449 lib-tester och 870 Python-tester gröna.

## Det du behöver göra, i ordning

1. **Granska och merga PR 115** (`crm-sebbe` → `crm`). Tre commits: K1-rättningarna, miljöskriptet med
   spärrar och 18 tester, och en testrättning. Verify är grön.
2. **K3, formellt:** ja eller nej till utkast-PR `crm` → `development`. Koden är densamma som i PR 115
   (`crm` ligger 0 commits efter `development`). Det PR:en tillför är hemlighetsskanningen av alla
   CRM-commits; PR 115 skannade bara sina egna tre.
3. **K4:** ja eller nej per grind: demolänkens data bara för plattformsadmin, webbpoolens fält,
   spärr för utskick under kundbesök, CRM-API:t stängt utan tillägget.
4. **K5:** testmiljön (handoffen föreslår Railway `crm` med egen Postgres).
5. **Sebbes Railway-åtkomst:** bjud in Sebbes Railway-konto till projektet, eller ge en ny Account-token.
   Då skapas hans miljö med
   `python scripts/railway_crm_miljo.py --miljo crm-sebbe --tjanst crm-sebbe-web --gren crm-sebbe --apply`
   (tom miljö, ingen databas, inga nycklar). `RAILWAY_TOKEN` i `.env.deploy` avvisas, Railways CLI blockeras
   av Smart App Control på Sebbes dator, och hans eget konto ser inte projektet.
6. **Två beslut om provperioden:** en arbetsyta i provperiod väntar ett anrop (`/v1/me`) innan CRM:et
   hämtas, och en som bara har Support får i provperioden ett byte från två till fyra tal i översikten.
   Båda försvinner om webben får provperiodens slut på servern (`workspaces.trial_slut` i
   `lib/data/dashboard.ts`). Ditt val om det ska göras nu.

## Vad som ändrats och varför (kort)

- **Översikten** (`OversiktVy.tsx`, `Tillagg.tsx`, `kit.tsx`): beskedet om tillägget är ja, nej eller okänt
  (`useCrmlage`). Medan det är okänt står raden och Väntar på dig som skelett i kortens höjd, så att en
  provperiodskund inte först ritas utan tillägget. Utan tillägget, Leads och Support visas `TillaggSaknas`
  i stället för en tom sida. Talets skelett i `Nyckeltalskort` är 42 px som talet (var 40), vilket gäller
  alla översikter.
- **Skalet** (`synklage.tsx`, `CrmRam.tsx`): synken hämtas inte utan tillägget. Förut gick två anrop som
  svarade 403 vid varje vybyte för en Leads-kund.
- **`scripts/railway_crm_miljo.py`**: `--miljo`, `--tjanst`, `--gren` för en egen miljö per gren.
  Standardanropet är oförändrat. Miljön `crm`, tjänsten `crm-web` och grenen `crm` får bara förekomma
  tillsammans; utan den spärren lade `--gren X --apply` ensam om din miljö till en annan gren.
- **`tests/db/test_crm_lagring.py`**: två tester lade in en arbetsyta utan `name` och föll första gången
  databassteget kördes. Felet låg i testerna (och i den förenklade tabellen i `docs/crm/verktyg/db_forbered.py`),
  inte i CRM-koden.

## Så fortsätter du

1. `git fetch origin && git switch -c <din-gren> origin/crm-sebbe` (eller från `crm` efter att PR 115 mergats).
2. `npm ci`, sedan `python scripts/crm_forkontroll.py` ska vara grön.
3. Förhandsvisningen: `NODE_OPTIONS=--max-old-space-size=3072 npx next dev -p 3111`, öppna
   `/forhandsvisning/crm/oversikt?tillagg=saknas&produkter=leads`.
4. Grindarna: `npx tsc --noEmit`, `node --test "lib/**/*.test.ts"` (449),
   `pytest tests/invariants tests/test_railway_crm_miljo.py` (870 gröna, 98 hoppas över).

## Kända luckor

- Inget är kört inloggat mot riktig backend (K5).
- `tests/test_railway_crm_miljo.py` körs inte i Verify (filen står inte i `verify.yml`).
- Sju tester i `snajp-support/tests/crm` är röda på Windows (minneslagrets klocka ger samma tid för rader
  som skapas tätt) men gröna på Linux i CI.
- Lokalt på Sebbes dator går databastesterna inte att köra: Windows 11 Home utan WSL, så Docker startar inte.
- Den sista omgången rättningar (efter andra granskningen) är mätt och testad men inte läst av en tredje
  granskare.
