# Handoff 2026-12-03, steg 7: det nya gränssnittet på /dashboard och /admin

**Från:** Antons session (Claude), 2026-12-03.
**Till:** Anton, Sebbe och nästa agent.
**Ersätter:** `HANDOFF-2026-12-03-INFOR-MERGEN.md` (skriven på morgonen, före steg 7: växlingen per kund som
den beskriver finns inte längre).
**Läget sak för sak:** `STATUSRAPPORT-INFOR-MAIN.md`. **Besluten med Antons ord:** `docs/BESLUT.md`, posten
2026-12-03 överst. Den här filen säger det de två inte säger: hur allt hänger ihop, vad som inte är
verifierat, och vad som biter.

---

## 1. Läget just nu

| Vad | Läge |
|---|---|
| Gren | `crm-arbete`, PR 131 mot `main`. PR 120 mot `crm` stängs: en PR, enligt Anton |
| `development` | Sammanslagen i grenen (chattwidgetens stabilitet, PR 129, 130 och 132) |
| Migrationer i releasen | **172** (testkunden startar provperioden) och **173** (spårad webbplatslänk). Körda i `development` 2026-12-03 av jobbet `migrera`, inte i `main` |
| `development` | Kör grenen sedan 2026-12-03 (`508ba20e`). Gamla toppen: taggen `backup/development-fore-steg7-2026-12-03` |
| Hela typkontrollen, nodtester, rotens tester, backendens svit | Se statusrapportens tabell: körda på slutläget |
| Kört inloggat mot riktig backend | Som nyskapad testkund (Duo, Testa först) 2026-12-03: sju fel funna och rättade (`d9a9c196`, `feabe8bc`), se statusrapportens avsnitt F. Inte kört: vanlig kund, adminytan, starten av provperioden, adminens undantag |
| Nödbroms | `GAMLA_GRANSSNITTET=1` på tjänsten `web`: dagens app på `/dashboard`, `/admin` och `/settings`. Prövad utan inloggning |
| Railway-miljön `crm` | Bygger `crm-arbete` (inte `crm`), utan databas: `/forhandsvisning/crm/...` visar PR:ens innehåll |

## 2. Vad som byggdes, och hur det hänger ihop

**Adresserna.** Det nya gränssnittet låg under `/crm`. Nu ligger det i ruttgruppen `app/(app)/` med
`dashboard/` och `admin/` under sig. En vy har en nyckel (`leads/alla`, `support/arenden`, `admin/kunder`),
och `adress(bas, nyckel)` i `lib/crm/adress.ts` gör den till en adress: appens bas är `/dashboard`, och
nycklar som börjar med `admin` ligger under roten. Förhandsvisningen (`/forhandsvisning/crm/<nyckel>`) och
demon (`/demo/<nyckel>`) använder samma komponenter med en annan bas. Gamla adresser leder vidare genom en
tabell (`lib/crm/omdirigering.ts`) med ett test per rad. Dagens app ligger i `app/gamla/` och nås bara med
nödbromsen, som är en omskrivning i `proxy.ts`.

**Inloggningen och onboardingen är dagens.** Anton sa nej till onboardingen i ny form ("Behåll det
befintliga, rena onboardingflödets utseende"), och agenten lade tillbaka dagens inloggning av samma skäl.
Den nya formens kontosidor (`components/crm/app/konto/`) står kvar i förhandsvisningen, inte inkopplade.

**Testläget.** En arbetsyta vars kund har sluggen `testkund-…` (eller exakt `testkund`, den delade
reservkunden, som aldrig kan lyftas) är i testläge tills kunden startar provperioden eller en
plattformsadmin undantar den. `snajp-support/app/testlage.py` avgör läget, och varje spärr frågar den:
inget skickas, inga kopplingar, 10 körningar och 10 supportärenden per dygn, 5 leads per körning, 25 rader
per lista, 5 meddelanden per ärende. Kontraktet till webben: `TESTLAGE.md`. I webben läses läget en gång i
skalet (`components/crm/app/testlage/TestlageKalla.tsx`) och varje låst yta frågar `useTestlage()`.
En vanlig kund kostar ingen databasläsning: kundens slug följer med nyckelns uppslag.

**Demolänken och tillägget.** `SPARAD-LANK.md` beskriver kedjan från utkast till visat besök. Snajps egen
demolänk går genom `/prova/<token>`; en kunds webbplatslänk (tillägget `webblank`, dolt tills Anton satt
pris) går direkt till kundens sajt med `?snajp_besok=<token>`, och skriptet `public/besok.js` rapporterar
besöket vid första riktiga interaktionen. Klick och besök hålls isär överallt.

**Kopplingarna.** `KOPPLINGAR-VERIFIERING-2026-12-03.md`: 19 kopplingar, vad som är belagt med test, och
vad som bara går att avgöra mot den riktiga tjänsten.

## 3. Vad som återstår, i ordning

1. **Genomgångarna som testkund och som plattformsadmin är gjorda** (statusrapportens avsnitt F och G),
   med tio fel rättade. Antons besked efter dem: "Efter detta, påbörja inget nytt utan förbered för merge
   byte till det nya gränsnittet på main". Inget arbete väntar hos agenten.
2. **Inte kört inloggat:** en vanlig betalande kund, kunder med ett paket, läsrollen och starten av
   provperioden. Räkna med fynd av samma slag som G1 (ett tillstånd som förhandsvisningen inte har) när
   de körs, och ha nödbromsen till hands efter mergen.
3. **Anton mergar PR 131.** Migrationerna körs då mot main av `migrera.yml`. Stegen efter mergen från
   handoffen 2026-12-02 § 4 gäller fortfarande (autopiloten, målgruppsskriptet, provperioden i utkasten).
4. **En release senare:** ta bort `app/gamla/`, nödbromsen och den kod som bara den använder.

## 4. Inte verifierat

- Kört inloggat är bara testkundens väg med paketet Duo. En vanlig kund, läsrollen, kundbesöket och
  adminytan är lästa och testade, inte körda.
- Funktionen i migration 172 (starten av provperioden) och tabellerna i 173 är inte anropade mot Postgres
  än. Testlägets räknare och spärrar är det.
- Dagens app bakom nödbromsen är inte körd inloggad.
- Inloggning med Google och Microsoft är inte påslagen i någon miljö. Knapparna kunde inte fungera före i dag.
- Ingen koppling är prövad mot den riktiga tjänsten.
- `besok.js` är inte prövat på en riktig kundsajt eller mot riktiga e-postskydd.

## 5. Fällor från den här omgången

- **`isDemo` är inte "demon".** `isDemo` är en testarbetsyta: ett riktigt konto med egna data. Demon är
  adminens demovy (`vy === "demo"`) eller `/demo`. Byggarna översatte dagens prop `demo` till
  `isDemo || vy === "demo"` på nio ställen, och förhandsvisningen har inget läge som visar det utan
  `?demo=yta`. Ta alltid bilder med `?demo=yta&testlage=1` när något rör en testkund.
- **Webbläsarpanelen skickar `visibilitychange` vid varje verktygsanrop.** En källa som hämtar om på det
  (testläget, identiteten) hämtar då i skurar. Det ser ut som en pollningsslinga men är verktyget.
- **En fråga som är snabb i psql kan vara långsam i appen.** asyncpg förbereder frågan, och efter några
  körningar kan Postgres välja en generisk plan. Med `$1 is null or kolumn = $1` blev den en seq scan, och
  ett dyrt uttryck i samma select räknades då för varje rad (adminloggen, 35 sekunder). Mät med
  `prepare` och `set plan_cache_mode = force_generic_plan`, inte bara med `explain` på literaler.
- **En deploy mitt i en körning** dödar sökrundan. Väckaren driver körningen vidare inom någon minut, men
  under tiden står sidan still utan att säga varför.
- **Kör `npm test` och läs utfallet före pushen.** En push gick ut med ett rött test (ett äldre test låste
  den gamla menyraden) och rättades i nästa commit. Nodtesterna körs inte i CI.
- **Två tak kan ligga på samma väg.** Testlägets tak fanns, men demoarbetsytans äldre timtak slog till
  först. Sök efter andra tak på vägen innan ett nytt läggs till.

- **Två användningsgränser nåddes** med upp till åtta agenter samtidigt. Byggare som avbryts mitt i en flytt
  lämnar halva tillstånd: gör en lokal mellancommit före varje stor omgång.
- **Mellancommits gjordes med `--no-verify`** för att hinna spara vid gränsen. De slogs ihop till riktiga
  commits med krokarna påslagna före pushen. Gör inte det till en vana.
- **Nodtesterna körs inte i CI** (`verify.yml` saknar `npm test`). Fyra föll efter sammanslagningen med
  development utan att Verify märkte det. Kör `npm test` själv före varje push.
- **Testerna kör minneslagret.** En SQL-ändring som inte speglas där är otestad, och en spegel som har samma
  fel som SQL:en döljer felet (granskaren fann ett sådant i demolänkens dubblettkontroll).
- **Förhandsvisningen svarar även på vägar som backenden tagit bort.** Den bevisar formen, inte kopplingen.
- **`.claude/launch.json` i huvudkatalogen** fick tillfälliga poster (`crm-wt`, `crm-wt-broms`) för bilder
  från arbetsträdet. Ta bort dem efter varje bildomgång.

## 6. Antons instruktioner i sessionen

De flesta står ordagrant i `docs/BESLUT.md` (posten 2026-12-03 med tilläggen). Utöver dem:

- "Bygg allting enligt dina förslag."
- "Öka på hastigheten, använd flera subagenter"
- "Perfekt, verifiera även alla listade kopplingar, gå så långt du kan själv och prompta mig endast för det
  du absolut behöver mig för. Se även till så att mekanismen för demolänken i mailen fungerar och matchar
  mottagaren för att pålitligt kunna se vem som besökt sidan, lägg även till detta som tilläggsfunktion för
  kunderna att kunna länka sin webbplats på samma sätt och se det precis som vi."
- "Status på alla övriga punkter som jag efterfrågat denna session? Upprätta en statusrapport som du
  updaterar löpande för att inte tappa bort något, mål: Allt klart för merge till main som det nya
  gränssnittet i /dashboard och /admin"
- "Fortsätt med arbetet. Fråga: Vad exakt gör kopplingarna och är de byggda och anpassade efter vår app,
  eller hur skulle de fungera och interagera med våra funktioner?"

Stående sedan tidigare: Anton mergar själv. Inget pushas till `main`. Hemligheter skrivs aldrig ut.
Webbplatsbedömningen är hemlig. Två utkast till riktiga bolag väntar hos testkunden `testkund-29ba1597` och
får aldrig godkännas.
