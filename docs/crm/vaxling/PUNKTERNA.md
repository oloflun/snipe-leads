# Punkterna för skarp drift på main (genererad fil)

Genererad av `scripts/crm_vaxling_dokument.py` ur `docs/crm/vaxling/punkter.json`. Redigera inte
den här filen: ändra datafilen och kör skriptet. Ordningen och besluten står i
`docs/crm/VAXLINGEN-TILL-MAIN.md`.

Kartlagd 2026-11-29. 231 punkter: klart 46, delvis 49, saknas 62, väntar på Anton 56, okänt 18.

**Prioritering:** Antons beslut 2026-11-29: bara Leads görs klart för skarp drift på main. Support behöver bara vara klart i demovyn och kommer sist. Kunden som onboardas 2026-11-30 använder och ser bara Leads. Inga andra riktiga kunder påverkas: Livrustning testas internt, Umeå Webbdesign och Alunix är Snajps egna bolag (Duo, men använder bara Leads; Support bara för utvärdering).

## Leads skarpt på main: alla punkter som inte är klara

Bara punkter med prioriteten Leads skarpt, per område. Ordningen (L1 till L8) står i `docs/crm/VAXLINGEN-TILL-MAIN.md` § 0. Resten väntar tills Leads är i drift.

| Id | Punkt | Läge | Vem |
|---|---|---|---|
| [REL-00](#rel-00) | Föreslagen ordning från crm till skarp drift på main | saknas | Anton |
| [REL-04](#rel-04) | Development bär osläppt arbete som skulle följa med CRM:et till main | väntar på Anton | Anton |
| [REL-05](#rel-05) | Ocommittat arbete i worktreet | delvis | agent |
| [REL-06](#rel-06) | Listan över befintliga filer som ändrats är ofullständig | delvis | agent |
| [REL-07](#rel-07) | Migrationerna rör tre delade tabeller | delvis | agent |
| [REL-08](#rel-08) | Migrationerna 160 till 168 är aldrig körda mot Railway | saknas | agent |
| [REL-09](#rel-09) | Migrationerna går inte att backa | saknas | agent |
| [REL-10](#rel-10) | Schemat måste ligga före koden, särskilt för sändspärren | saknas | Anton |
| [REL-11](#rel-11) | Grenskyddet på main är svagare än dokumenten säger | delvis | Anton |
| [REL-12](#rel-12) | Development har inget skydd alls | väntar på Anton | Anton |
| [REL-14](#rel-14) | CI har aldrig körts på CRM-grenen | saknas | agent |
| [REL-15](#rel-15) | PR-texten och mallens frågor | saknas | agent |
| [REL-17](#rel-17) | Hur main deployar, och en inaktuell rad i DEPLOY.md | delvis | agent |
| [REL-20](#rel-20) | CRM_FORHANDSVISNING får inte finnas i development eller main | okänt | agent |
| [REL-21](#rel-21) | Hjälpens kund snajp-hjalp måste finnas för synkens ärenden | okänt | agent |
| [REL-22](#rel-22) | Postgres i main: bilagor i databasen och säkerhetskopior | okänt | Anton |
| [REL-23](#rel-23) | Kunder på provperiod når CRM-API:t genom proxyn, fast ytan bara är öppen för admin | väntar på Anton | Anton |
| [REL-24](#rel-24) | robots.txt i produktion stänger inte /crm och /forhandsvisning | saknas | agent |
| [REL-25](#rel-25) | CRM-jobben i spegeln har ingen spegelspärr | okänt | agent |
| [REL-26](#rel-26) | Synken mellan miljöerna och CRM-tabellerna | delvis | agent |
| [REL-28](#rel-28) | Lagren och om grenen ska delas upp i flera PR:er | väntar på Anton | Anton |
| [REL-29](#rel-29) | Lager 3 måste granskas för sig, före resten | delvis | agent |
| [REL-30](#rel-30) | Återställning av deploy är inte beskriven | saknas | agent |
| [REL-31](#rel-31) | Strömbrytare för CRM i produktionen | delvis | Sebbe eller agent |
| [REL-34](#rel-34) | Körning inloggat i development (spegeln) som acceptans | saknas | agent |
| [REL-35](#rel-35) | Parallella grenar mot crm före PR:en | väntar på Anton | Anton |
| [REL-37](#rel-37) | Railway väntar inte på CI | delvis | Anton |
| [VER-01](#ver-01) | Ingen CRM-vy är körd inloggat mot riktig backend | saknas | agent |
| [VER-02](#ver-02) | Den lokala stacken: vad som krävs | delvis | agent |
| [VER-03](#ver-03) | Lokala stacken seedar inget för CRM:et | saknas | agent |
| [VER-04](#ver-04) | Migrationskedjan 000 till 168 i en följd mot riktig Postgres med pgvector | delvis | agent |
| [VER-05](#ver-05) | CI har aldrig kört CRM-testerna | saknas | Anton |
| [VER-06](#ver-06) | E2e-testerna täcker inte CRM:et | saknas | agent |
| [VER-07](#ver-07) | Kontraktstest mellan förhandsvisningens svar och backenden saknas | saknas | agent |
| [VER-08](#ver-08) | Testplan per vy före växlingen saknas | saknas | agent |
| [VER-09](#ver-09) | Funktionslistans läge är aldrig uppdaterat | saknas | agent |
| [VER-10](#ver-10) | Railway-miljön crm som testmiljö med egen Postgres och påhittad data | väntar på Anton | Anton |
| [VER-11](#ver-11) | Modellnyckel och adminlösenord för en crm-miljö | väntar på Anton | Anton |
| [VER-12](#ver-12) | Leadsflödets ändringar från CRM-grenen är inte körda mot riktig data | delvis | agent |
| [VER-13](#ver-13) | Ändringen i app/globals.css är inte omkontrollerad mot dagens sidor | saknas | agent |
| [VER-14](#ver-14) | Migration 168 låser prospects kort i produktion | delvis | Sebbe eller agent |
| [VER-17](#ver-17) | Serverns sektionsgrind i Inställningar är bara typkontrollerad | saknas | agent |
| [VER-18](#ver-18) | Ocommittat arbete ligger bara på datorn | delvis | agent |
| [VER-19](#ver-19) | Statusdokumenten är inaktuella och ett hänvisat dokument saknas | saknas | agent |
| [BES-01](#bes-01) | När grenen crm slås ihop med development | väntar på Anton | Anton |
| [BES-02](#bes-02) | När kunderna får det nya, och hur växlingen går till | väntar på Anton | Anton |
| [BES-03](#bes-03) | CRM:et som tillägg eller standard när det ersätter appen | väntar på Anton | Anton |
| [BES-04](#bes-04) | Vem ser webbplatsbedömningen: roll eller arbetsyta (E1) | väntar på Anton | Anton |
| [BES-05](#bes-05) | webbpool.dolj släpper lan, signal_detalj och source_name | väntar på Anton | Anton |
| [BES-07](#bes-07) | Spärr i proxyn för skickande vägar under kundbesök | väntar på Anton | Anton |
| [BES-08](#bes-08) | Skrivningar under kundbesök i CRM:et | väntar på Anton | Anton |
| [BES-19](#bes-19) | CRM-tabellerna i speglingen till development | väntar på Anton | Anton |
| [BES-22](#bes-22) | Demolänkens data grindas i backenden | saknas | agent |
| [BES-23](#bes-23) | Anton har inte sett de nya ytorna | väntar på Anton | Anton |
| [BES-24](#bes-24) | Texter och små avvikelser som väntar på dom | väntar på Anton | Anton |
| [KUND-05](#kund-05) | Tillägget per kund vid växlingen | okänt | Anton |
| [KUND-06](#kund-06) | Information till kunderna | saknas | Anton |
| [KUND-07](#kund-07) | Testkonton för verifieringen | delvis | agent |
| [DB-01](#db-01) | Nio CRM-migrationer på grenen, 160 till 168 | delvis | Anton |
| [DB-02](#db-02) | Nummerserien krockar inte med development | delvis | agent |
| [DB-03](#db-03) | Ordningen mot main: först 153 och 156 till 159, sedan 160 till 168 | delvis | Anton |
| [DB-05](#db-05) | Migration 168 låser prospects medan indexet byggs | delvis | Anton |
| [DB-06](#db-06) | Radskydd och rättigheter på de nya tabellerna | delvis | agent |
| [DB-07](#db-07) | asyncpg-vägen (typade parametrar) är inte prövad | saknas | agent |
| [DB-10](#db-10) | CRM-tabellerna speglas inte till development | väntar på Anton | Anton |
| [JOB-01](#job-01) | Webhookjobbet startar alltid med backenden | delvis | agent |
| [JOB-05](#job-05) | Leadsflödets sändspärr och ringlistor läser CRM:et | delvis | Sebbe eller agent |
| [ENV-04](#env-04) | CRM_FORHANDSVISNING får aldrig sättas i main eller development | delvis | agent |
| [ENV-05](#env-05) | Baslinjen över Railways variabler är tio dagar gammal | okänt | agent |
| [GRIND-02](#grind-02) | Så slås tillägget på per kund | väntar på Anton | Anton |
| [GRIND-03](#grind-03) | Bara plattformsadmin är en regel i gränssnittet, inte i backenden | delvis | Anton |
| [TEST-01](#test-01) | Backendtesterna i snajp-support/tests/crm | delvis | agent |
| [TEST-02](#test-02) | CI har aldrig körts för grenen, och databastestet för CRM-lagret saknas därför | saknas | agent |
| [TEST-03](#test-03) | Omkörningen av migrationerna prövas inte i CI | delvis | agent |
| [TEST-04](#test-04) | Testet för tilläggskatalogen körs inte i CI | delvis | agent |
| [TEST-05](#test-05) | Invarianterna är inte omkörda efter de senaste commitarna | okänt | agent |
| [REL-01](#rel-01) | Sammanslagningen crm → development | väntar på Anton | Anton |
| [REL-02](#rel-02) | Release-PR:en development → main | väntar på Anton | Anton |
| [REL-03](#rel-03) | Inget flöde är kört inloggat mot en riktig backend | saknas | Anton |
| [UI-02](#ui-02) | Funktionslistans lägeskolumn är aldrig uppdaterad | saknas | agent |
| [UI-04](#ui-04) | Leads (fas 4): byggt, men med kvarvarande rader | delvis | Anton |
| [UI-05](#ui-05) | Inställningar: 5 av 18 sektioner byggda | delvis | Sebbe eller agent |
| [UI-13](#ui-13) | STATUS-MIGRERING.md säger fel om 5.2 och 5.18 | saknas | agent |
| [UI-14](#ui-14) | /crm släpper bara in plattformsadmin | väntar på Anton | Anton |
| [UI-15](#ui-15) | Menyposten /crm i dagens skal är bara för admin | väntar på Anton | Anton |
| [UI-25](#ui-25) | Backendens länkar till /admin måste fortsätta fungera | delvis | agent |
| [UI-26](#ui-26) | Länkar ut från CRM:et till dagens app | delvis | agent |
| [UI-27](#ui-27) | Kopierad mejllogik ska slås ihop vid växlingen | saknas | agent |
| [UI-28](#ui-28) | /forhandsvisning/crm blir publik och sökbar i produktionen | väntar på Anton | Anton |
| [UI-30](#ui-30) | CRM_FORHANDSVISNING får aldrig sättas i produktionen | okänt | agent |
| [UI-32](#ui-32) | Appmanifestet pekar på /dashboard | delvis | agent |
| [UI-37](#ui-37) | Hjälpagentens kunskap beskriver den gamla menyn | saknas | agent |
| [UI-38](#ui-38) | Tvåspråkigheten: grinden håller men täcker inte .ts-filer | delvis | agent |
| [UI-39](#ui-39) | Navigeringsregistret är inte komplett för växlingen | delvis | agent |
| [UI-40](#ui-40) | Ingen vy är prövad inloggad mot riktig backend | saknas | Anton |
| [SEC-05](#sec-05) | Vem som ser webbplatsbedömningen: per arbetsyta i koden, per roll i regeln (E1) | väntar på Anton | Anton |
| [SEC-06](#sec-06) | Produktionens värden för webbgrinden är inte kontrollerade | okänt | agent |
| [SEC-08](#sec-08) | Demolänkens data går till alla roller i backenden | delvis | agent |
| [SEC-10](#sec-10) | Kundbesök kan skicka riktiga mejl: utskicken saknar testläge och proxyn stoppar dem inte | väntar på Anton | Anton |
| [SEC-11](#sec-11) | Andra skrivningar under kundbesök saknar testläge i backenden | delvis | Anton |
| [SEC-13](#sec-13) | Inga automatiska tester för proxyns CRM-grenar | saknas | agent |
| [SEC-14](#sec-14) | /crm släpper bara in plattformsadmin: grinden måste bytas vid växlingen | väntar på Anton | Anton |
| [SEC-15](#sec-15) | CRM-backenden nås av varje kund i provperiod genom proxyn, fast ytan är stängd | väntar på Anton | Anton |
| [SEC-16](#sec-16) | Radskydd (RLS) på varje CRM-tabell | delvis | agent |
| [SEC-25](#sec-25) | INTEGRATION_NYCKEL måste finnas på api i main för webhookhemligheterna | okänt | agent |
| [SEC-33](#sec-33) | Säkerhetshuvuden: ingen CSP och inget skydd mot inramning för /crm | saknas | agent |
| [SEC-35](#sec-35) | Hemlighetsskanningen och CI har aldrig körts på grenens 107 commits | saknas | agent |
| [SEC-36](#sec-36) | Cookiesidan saknar CRM:ets lagringsnycklar | saknas | agent |
| [SEC-38](#sec-38) | Nya vyer i fas 5 måste ärva läsroll, kundbesök och webbgrind | delvis | agent |
| [X-01](#x-01) | Bakgrundsjobbens fel hamnar bara i stdout | saknas | agent |
| [X-02](#x-02) | Den externa övervakningen ser inte CRM:et | saknas | agent |
| [X-03](#x-03) | Supportens rutin för CRM-fel och incidenter saknas | saknas | agent |
| [X-11](#x-11) | Ingen plan för en pilot med en eller två kunder | saknas | Anton |
| [X-12](#x-12) | Inga mätpunkter för att växlingen lyckats | saknas | agent |
| [X-14](#x-14) | Utbildning för supporten och en guide för kunderna | saknas | Sebbe eller agent |
| [X-16](#x-16) | Webbläsarstöd: light-dark() kräver webbläsare från 2024 | okänt | agent |
| [X-17](#x-17) | Astryx globala CSS kan följa med till dagens app | okänt | agent |
| [X-18](#x-18) | Beroendet Astryx är förhandsversion och mycket nytt | delvis | agent |
| [X-20](#x-20) | Kapacitet i Railway: minne och repliker för web och api | okänt | agent |
| [X-21](#x-21) | Sidvikt och laddtid för /crm är inte mätt | okänt | agent |

## Sammanställning per område

| Område | Punkter | klart | delvis | saknas | väntar på Anton | okänt |
|---|---|---|---|---|---|---|
| Grenar, sammanslagning och release | 38 | 6 | 10 | 11 | 7 | 4 |
| Verifiering, öppna beslut och kunderna | 54 | 3 | 7 | 16 | 27 | 1 |
| Backend och databas | 37 | 10 | 14 | 3 | 7 | 3 |
| Gränssnittet och adresserna | 41 | 12 | 10 | 13 | 5 | 1 |
| Säkerhet, sekretess och dataskydd | 38 | 14 | 6 | 6 | 9 | 3 |
| fullständighet | 23 | 1 | 2 | 13 | 1 | 6 |

## Grenar, sammanslagning och release

| Id | Punkt | Prioritet | Läge | Vem | Beror på |
|---|---|---|---|---|---|
| [REL-00](#rel-00) | Föreslagen ordning från crm till skarp drift på main | Leads skarpt | saknas | Anton | REL-04, REL-10, REL-14, REL-23, REL-30, REL-34 |
| [REL-01](#rel-01) | Grenen mot origin/development: 107 före, 0 efter | Leads skarpt | klart | agent | - |
| [REL-02](#rel-02) | Grenen mot origin/main: 110 före, 22 efter (bara merge-commits) | Leads skarpt | klart | agent | - |
| [REL-03](#rel-03) | Sammanslagning med development ger inga konflikter | Leads skarpt | klart | agent | REL-01 |
| [REL-04](#rel-04) | Development bär osläppt arbete som skulle följa med CRM:et till main | Leads skarpt | väntar på Anton | Anton | - |
| [REL-05](#rel-05) | Ocommittat arbete i worktreet | Leads skarpt | delvis | agent | - |
| [REL-06](#rel-06) | Listan över befintliga filer som ändrats är ofullständig | Leads skarpt | delvis | agent | - |
| [REL-07](#rel-07) | Migrationerna rör tre delade tabeller | Leads skarpt | delvis | agent | - |
| [REL-08](#rel-08) | Migrationerna 160 till 168 är aldrig körda mot Railway | Leads skarpt | saknas | agent | REL-14 |
| [REL-09](#rel-09) | Migrationerna går inte att backa | Leads skarpt | saknas | agent | - |
| [REL-10](#rel-10) | Schemat måste ligga före koden, särskilt för sändspärren | Leads skarpt | saknas | Anton | REL-08 |
| [REL-11](#rel-11) | Grenskyddet på main är svagare än dokumenten säger | Leads skarpt | delvis | Anton | - |
| [REL-12](#rel-12) | Development har inget skydd alls | Leads skarpt | väntar på Anton | Anton | - |
| [REL-13](#rel-13) | Release-PR:ens kontroller | Leads skarpt | klart | agent | REL-11 |
| [REL-14](#rel-14) | CI har aldrig körts på CRM-grenen | Leads skarpt | saknas | agent | REL-12 |
| [REL-15](#rel-15) | PR-texten och mallens frågor | Leads skarpt | saknas | agent | REL-06 |
| [REL-16](#rel-16) | Hur development deployar | Leads skarpt | klart | agent | - |
| [REL-17](#rel-17) | Hur main deployar, och en inaktuell rad i DEPLOY.md | Leads skarpt | delvis | agent | - |
| [REL-18](#rel-18) | Tjänster, volymer och domäner i Railway main | Leads skarpt | klart | agent | - |
| [REL-19](#rel-19) | SCB-nyckeln saknas | senare | väntar på Anton | Anton | - |
| [REL-20](#rel-20) | CRM_FORHANDSVISNING får inte finnas i development eller main | Leads skarpt | okänt | agent | - |
| [REL-21](#rel-21) | Hjälpens kund snajp-hjalp måste finnas för synkens ärenden | Leads skarpt | okänt | agent | REL-34 |
| [REL-22](#rel-22) | Postgres i main: bilagor i databasen och säkerhetskopior | Leads skarpt | okänt | Anton | - |
| [REL-23](#rel-23) | Kunder på provperiod når CRM-API:t genom proxyn, fast ytan bara är öppen för admin | Leads skarpt | väntar på Anton | Anton | - |
| [REL-24](#rel-24) | robots.txt i produktion stänger inte /crm och /forhandsvisning | Leads skarpt | saknas | agent | - |
| [REL-25](#rel-25) | CRM-jobben i spegeln har ingen spegelspärr | Leads skarpt | okänt | agent | - |
| [REL-26](#rel-26) | Synken mellan miljöerna och CRM-tabellerna | Leads skarpt | delvis | agent | - |
| [REL-27](#rel-27) | Gallringen omfattar inte CRM-data | senare | väntar på Anton | Anton | - |
| [REL-28](#rel-28) | Lagren och om grenen ska delas upp i flera PR:er | Leads skarpt | väntar på Anton | Anton | REL-06 |
| [REL-29](#rel-29) | Lager 3 måste granskas för sig, före resten | Leads skarpt | delvis | agent | REL-34 |
| [REL-30](#rel-30) | Återställning av deploy är inte beskriven | Leads skarpt | saknas | agent | - |
| [REL-31](#rel-31) | Strömbrytare för CRM i produktionen | Leads skarpt | delvis | Sebbe eller agent | REL-23 |
| [REL-32](#rel-32) | Railway-miljön crm och dokumentationen av den | senare | delvis | agent | - |
| [REL-33](#rel-33) | Fas 6, växlingen: CRM:et ersätter dagens app | senare | saknas | Anton | REL-34 |
| [REL-34](#rel-34) | Körning inloggat i development (spegeln) som acceptans | Leads skarpt | saknas | agent | REL-08 |
| [REL-35](#rel-35) | Parallella grenar mot crm före PR:en | Leads skarpt | väntar på Anton | Anton | - |
| [REL-36](#rel-36) | Dokumentet för växlingen till main finns inte | senare | saknas | agent | - |
| [REL-37](#rel-37) | Railway väntar inte på CI | Leads skarpt | delvis | Anton | REL-11, REL-14 |

### REL-00

**Föreslagen ordning från crm till skarp drift på main** (saknas, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** CRM:et når main i en kontrollerad följd där varje steg har en grön kontroll och Antons ord, och där schemat alltid ligger före koden.
- **Bevis för läget:** Ingen PR finns: `gh pr list --state all --head crm` gav []. HANDOFF-2026-11-29.md:28 och :43 hänvisar till docs/crm/VAXLINGEN-TILL-MAIN.md, som inte finns (`ls` gav 'No such file'). BESLUT.md:16 (2026-11-29, Anton): "INGEN push till development, ENDAST grenen." PLAN-MIGRERING.md:57: "Inget pushas och inget går till development utan Antons ord, fas för fas."
- **Åtgärd:** 1) Frys crm: pågående omgång (5.3) committas och pushas, parallella PR:er mot crm slås ihop eller väntar, `git checkout -- AGENTS.md`. 2) Anton släpper först det som redan ligger på development (3 commits, migrationerna 153 och 156 till 159) med en egen release-PR development -> main, så att CRM-releasen blir egen (REL-04). 3) Rättelserna före PR görs på crm: REL-06, REL-17, REL-23 (beslut), REL-24, REL-30, REL-32, REL-37. 4) Anton häver förbudet mot development för just den här PR:en. Öppna PR crm -> development, först som utkast, så att Verify och pr-granskning körs (REL-14). Kör `git merge-tree --write-tree origin/development HEAD` direkt före. 5) Anton granskar och mergar med en merge-commit. Kontrollera sedan att jobbet `migrera` (GitHub) och Railway-tjänsten `migrera` blev gröna, att `python scripts/railway_migrate.py --env development` säger att inget väntar, och att `/api/health` svarar 200. 6) Kör i development (spegeln) enligt REL-34 i minst ett dygn och läs api-loggarna för webhook- och städjobbet. 7) Release-PR development -> main. Kör `migrera` för hand: först workflow_dispatch med miljo=main och apply=false, sedan apply=true på Antons ord, så att 160 till 168 ligger i main före koden (REL-10). Kontrollen `releasens migrationer` ska vara grön. Anton mergar. 8) Efter mergen: läs `migrera` och `migrera-main`, `/api/health` och `/crm` som plattformsadmin i produktion, och ha återställningsplanen (REL-30) framme. 9) Fas 6 (REL-33) som egen ändring, på Antons ord.
- **Risk om det missas:** CRM och osläppt development-arbete går ut i samma release. Koden kan nå main före schemat och fälla sändspärren. Ingen vet vad som ska göras när något går fel.
- **Beror på:** REL-04, REL-10, REL-14, REL-23, REL-30, REL-34

### REL-01

**Grenen mot origin/development: 107 före, 0 efter** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** crm innehåller allt på development, och development har inte gått vidare sedan grenen senast slogs ihop med den.
- **Bevis för läget:** `git rev-list --left-right --count origin/development...HEAD` gav `0 107` (HEAD 71d53e9b = origin/crm enligt `git ls-remote`; origin/development c42a00e1 2026-11-26, samma som ls-remote). `git merge-base --is-ancestor origin/development HEAD` sant. En merge-commit på grenen: 07d831fc "merge: development in i CRM-grenen". Alla 107 commits är skrivna som Anton L.
- **Åtgärd:** Kör om `git fetch origin` och räkningen direkt före PR:en. Har development gått vidare: `git merge origin/development` in i crm (aldrig rebase), och ge nya migrationer nästa lediga nummer (HANDOFF-2026-11-28.md:308-310).
- **Risk om det missas:** En PR mot en inaktuell bas ger konflikter, eller CRM-migrationer med nummer som krockar med Sebbes nya.

### REL-02

**Grenen mot origin/main: 110 före, 22 efter (bara merge-commits)** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** main har inget innehåll som saknas på grenen.
- **Bevis för läget:** `git rev-list --left-right --count origin/main...HEAD` gav `22 110`. `git log --oneline origin/development..origin/main` visar 22 commits, alla 'Merge pull request #NN from oloflun/development' (senast 522093ee #113, 2026-11-24). `git merge-tree --write-tree origin/main HEAD` exit 0 med samma träd som HEAD.
- **Åtgärd:** Inget. Kontrollera igen före release-PR:en.
- **Risk om det missas:** Liten. En hotfix direkt på main skulle visa sig här först.

### REL-03

**Sammanslagning med development ger inga konflikter** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** PR:en crm -> development går att slå ihop utan konflikter.
- **Bevis för läget:** `git merge-tree --write-tree origin/development HEAD` gav exit 0 och trädet 02c1e35f, samma som `git rev-parse HEAD^{tree}`. Ingen konfliktfil. Snabbspolning är möjlig, eftersom development är förfader till HEAD.
- **Åtgärd:** Kör om provet direkt före PR:en (`git fetch origin && git merge-tree --write-tree origin/development HEAD`) och skriv utfallet i PR-texten.
- **Risk om det missas:** Konflikter upptäcks först i GitHub, mitt i Antons granskning.
- **Beror på:** REL-01

### REL-04

**Development bär osläppt arbete som skulle följa med CRM:et till main** (väntar på Anton, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Releasen av CRM till main bär bara CRM:et, eller så vet Anton exakt vad mer den bär.
- **Bevis för läget:** `git log origin/main..origin/development`: 40d4773c (Buddy-demon, Hjälprutan fas 1–2), a7822a96, c42a00e1. `git diff --name-status origin/main origin/development -- db/migrations`: 153_kb_kategori_salj, 156_plattformsarenden, 157_kb_forslag_kalla, 158_pafyllt_lead, 159_kb_exempel_rensas finns inte på main. Release-PR:en går alltid från development (BESLUT.md:3520-3545, prejudikatet med #42, där en del revertades ut ur development för att hållas utanför).
- **Åtgärd:** Anton beslutar om nuvarande development släpps till main FÖRE crm -> development. Rekommendation: ja, med en egen release-PR. Då bär CRM-releasen bara 160 till 168 och CRM-koden.
- **Risk om det missas:** En release med två oberoende stora ändringar, där ett fel inte går att härleda och en återställning tar med båda.

### REL-05

**Ocommittat arbete i worktreet** (delvis, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Inget som ska med ligger bara på datorn. Det som aldrig ska med (AGENTS.md) står kvar orört.
- **Bevis för läget:** `git status --short` (2026-11-29, efter 71d53e9b): ` M AGENTS.md`, ` M components/crm/app/installningar/InstallningarVy.tsx`, ` M lib/crm/installningar.ts`, `?? components/crm/app/Stegguide.tsx`, `?? components/crm/app/installningar/InkorgarSektion.tsx`, `?? .../KundtjanstSektion.tsx`, `?? .../inkorgar/`, `?? lib/crm/support.ts` (255 rader, steg 5.3). HANDOFF-2026-11-29.md:26: 5.2 och 5.3 "pågår (omgång 2)". HANDOFF-2026-11-28.md:249: AGENTS.md ändras av next dev och ska aldrig committas.
- **Åtgärd:** Den pågående omgången committar sina filer med sökvägar (`git commit -F <fil> -- <filer>`) och pushar till crm. Före PR:en: `git checkout -- AGENTS.md`, och `git status --short` ska vara tomt.
- **Risk om det missas:** Steg 5.3 tappas vid ett avbrott, eller så följer AGENTS.md med i PR:en.

### REL-06

**Listan över befintliga filer som ändrats är ofullständig** (delvis, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Statusfilen räknar upp varje fil utanför CRM:ets mappar som grenen ändrar, så att Antons granskning av delad kod blir fullständig.
- **Bevis för läget:** STATUS-MIGRERING.md:301-309 har fem rader. `git diff --name-status origin/development...HEAD` utanför CRM-mapparna ger fler. Utöver dem på listan: `app/api/snajp-support/_auth.ts` (+17, 403 för CRM-skrivning under kundbesök), `app/forhandsvisning/felrapporter/page.tsx` (+23), `tailwind.config.ts` (+12, rail-färger), `package.json` och `package-lock.json` (+2342), `snajp-support/requirements.txt` (python-multipart), `snajp-support/app/config.py` (+15), `snajp-support/app/api/leads.py` (+22), `leads_suite.py` (+28), `leads/samtal.py` (+31), `leads/upptagna.py` (+30), `storage/base.py`, `memory.py`, `postgres.py`, `lib/addons.ts`, `components/settings/AddonSettings.tsx`, `lib/admin/sprak.ts`, `tests/test_gdpr_radera.py`, `.gitignore`, `DEPLOY.md`, `DESIGN.md` (+46), `docs/BESLUT.md` (+776), `astryx.config.mjs`, `.claude/skills/` (12 filer), `.agents/skills/astryx-project/SKILL.md`, `scripts/crm_forkontroll.py`, `crm_openapi.py` och `railway_crm_miljo.py`. Totalt 37 filer med 4 120 rader utanför docs/crm och CRM-mapparna. HANDOFF-2026-11-28.md:49-60 täcker fler, men saknar _auth.ts, felrapporter, tailwind.config.ts, requirements.txt och test_gdpr_radera.py.
- **Åtgärd:** Skriv om tabellen i STATUS-MIGRERING.md § Befintliga filer ur `git diff --stat origin/development...HEAD -- . ':!docs/crm' ':!app/crm' ':!components/crm/app' ':!lib/crm' ':!snajp-support/app/crm' ':!app/api/snajp-support/crm' ':!app/forhandsvisning/crm' ':!snajp-support/tests/crm'`, och för in samma lista i PR-texten.
- **Risk om det missas:** En ändring i delad kod, till exempel i proxyn eller sändspärren, går igenom granskningen osedd och påverkar dagens kunder.

### REL-07

**Migrationerna rör tre delade tabeller** (delvis, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Migrationerna 160 till 168 är additiva och idempotenta också där de rör tabeller som dagens app använder.
- **Bevis för läget:** 160_crm_grund.sql:260-262: `ss_api_keys` får `omfang text[] not null default '{*}'`, `namn` och `revoked_at` (befintliga nycklar behåller fullt omfång). 161_crm_beslut.sql:18-34 skriver om `workspaces_addons_check`. Listan är densamma som i 060_leadlists.sql:28-38 plus 'crm', alltså ingen nyckel försvinner. 168_crm_reklamsparr.sql:35 `create index if not exists prospects_kund_sparrad_idx on public.prospects (tenant_id) where status = 'suppressed'` utan concurrently (STATUS-MIGRERING.md:58: skrivningar låses kort). Övriga ändringar är `create table if not exists` och `drop constraint if exists` + `add constraint` på crm_*-tabeller.
- **Åtgärd:** Mät hur stor `prospects` är i main innan releasen, med en läsande väg som redan godkänts. Är den stor: lägg releasen på en lugn tid eller skriv om 168 med `create index concurrently` (i en migration utan transaktion). Det är ett beslut, eftersom railway_migrate kör varje fil i en transaktion (scripts/railway_migrate.py:117).
- **Risk om det missas:** Indexbygget låser skrivningar till prospects under releasen, och leadskörningar står still så länge.

### REL-08

**Migrationerna 160 till 168 är aldrig körda mot Railway** (saknas, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Kedjan har gått grönt mot development (spegeln) innan den når main.
- **Bevis för läget:** HANDOFF-2026-11-28.md:124: "Migrationerna 160 till 168 är aldrig körda mot Railway. asyncpg:s typinferens är inte prövad." STATUS-MIGRERING.md:58-59 säger detsamma, och att databasvägen i drift "väntar". migrera.yml:197-200 fäller release-PR:en om development har okörda migrationer.
- **Åtgärd:** Körs av sig själv när PR:en crm -> development mergas (migrera.yml rad 34-41, push till development som rör db/migrations, och Railway-tjänsten `migrera`, DEPLOY.md:96-99). Kontrollera att jobbet `kör migrationerna` och tjänsten blev gröna. Kör sedan `python scripts/railway_migrate.py --env development` som torrkörning och kontrollera att inget väntar.
- **Risk om det missas:** Ett fel i asyncpg:s typhärledning eller i en migration syns först i produktionen.
- **Beror på:** REL-14

### REL-09

**Migrationerna går inte att backa** (saknas, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Det finns en skriven och granskad väg tillbaka för schemat, även om den aldrig behöver köras.
- **Bevis för läget:** Inga nedåtmigrationer i db/migrations (`ls db/migrations | grep -iE 'down|revert|rollback'` gav bara en orelaterad fil från 2026-08-07). scripts/railway_migrate.py:117-173 kör varje fil i en egen transaktion och rullar bara tillbaka den som faller. migrera.yml:24-25: migrationerna ska vara additiva så att schemat får ligga före koden.
- **Åtgärd:** Skriv `docs/crm/ATERSTALLNING.md`: (a) kod tillbaka, schemat kvar. Det är normalfallet och fungerar eftersom allt är additivt: dagens kod läser inga crm_*-tabeller, och ss_api_keys nya kolumner har standardvärden. (b) Schemat tillbaka, bara på Antons ord och efter export: `drop table ... crm_* cascade`, `alter table ss_api_keys drop column if exists omfang, namn, revoked_at`, `drop index if exists prospects_kund_sparrad_idx`, 161:s check-villkor tillbaka till 060:s lista (fäller om någon arbetsyta har 'crm' i addons), och raderna 160 till 168 ur `supabase_migrations.schema_migrations`. Kör det aldrig mot main utan Antons ord.
- **Risk om det missas:** Vid ett allvarligt fel improviseras SQL mot produktionen under tidspress.

### REL-10

**Schemat måste ligga före koden, särskilt för sändspärren** (saknas, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Ingen api-process med CRM-koden startar mot en databas som saknar crm_*-tabellerna.
- **Bevis för läget:** snajp-support/app/leads/scheduler.py (diff): `_kor_send_guard` anropar `crm_sparr.sparrade_domaner`, `crm_sparr.sparrade_orgnr` och `crm_lagring.kontakta_inte_adresser` före varje utskick. main.py (diff): `run_webhookjobb` startar alltid och `run_stadjobb` startar som standard. migrera.yml:13-16: "Det är en ordning, ingen grind: Railway väntar inte på GitHub Actions." DEPLOY.md:59-60: migrationerna "går fortfarande att köra för hand före mergen, torrkörning först." Railway-tjänsten `migrera-main` bygger också en egen image (DEPLOY.md:99, 103) och är alltså inte säkert snabbare än api.
- **Åtgärd:** Före release-mergen till main: Actions › migrera › Run workflow med miljo=main och apply=false (torrkörning, ska lista 160 till 168), därefter apply=true på Antons ord. Sedan mergen. Gör samma sak mot development före PR-mergen om ordningen ska vara säker där också. Skriv ordningen i VAXLINGEN-TILL-MAIN.md.
- **Risk om det missas:** Sändvakten faller på en saknad tabell, och leadsutskicken stoppas eller ger fel tills migrationen gått.
- **Beror på:** REL-08

### REL-11

**Grenskyddet på main är svagare än dokumenten säger** (delvis, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Skyddet på main är det dokumenten beskriver, eller så beskriver dokumenten det som faktiskt gäller.
- **Bevis för läget:** `gh api repos/{owner}/{repo}/rules/branches/main`: deletion (main-1), non_fast_forward (main-2, bypass: användaren oloflun) och pull_request (main-3: required_approving_review_count 1, require_code_owner_review false, bypass för RepositoryRole 5, alltså admin, 'always'). Klassiskt skydd: require_code_owner_reviews false, allow_force_pushes true, enforce_admins false, required_status_checks contexts [] (enforcement_level off). CODEOWNERS: `* @oloflun`. PR #113 (författare Sebbe) mergades av oloflun med `reviews: []`, alltså via admins förbikoppling. `gh api user` = oloflun och `gh repo view` viewerPermission ADMIN, så agentens gh-token är Antons. CLAUDE.md och DEPLOY.md:50-53 säger att grenskyddet kräver code owner-review från oloflun.
- **Åtgärd:** Anton beslutar: (a) om Verify och `releasens migrationer` ska bli krävda statuskontroller på main, (b) om code owner-review ska krävas på riktigt, och (c) om admins förbikoppling ska stå kvar. Agenten rättar sedan DEPLOY.md och CLAUDE.md så att de beskriver det som gäller. Agenten mergar aldrig till main, även om token tekniskt kan.
- **Risk om det missas:** En röd migrationskontroll stoppar inte mergen, och en agent med Antons token kan tekniskt merga till main.

### REL-12

**Development har inget skydd alls** (väntar på Anton, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** PR:en crm -> development granskas av Anton och har grön CI innan den mergas.
- **Bevis för läget:** `gh api .../branches/development/protection` gav 404 'Branch not protected'. `gh api .../rules/branches/development` gav []. Ruleset 'Standard rules' har `include: []`, alltså inga grenar (se osäkert). Antons ord 2026-11-29 (BESLUT.md:16): "INGEN push till development, ENDAST grenen."
- **Åtgärd:** Anton ger ett uttryckligt ja till just PR:en crm -> development. Agenten öppnar PR:en men mergar den inte. Mergen görs av Anton efter grön Verify och pr-granskning.
- **Risk om det missas:** En push eller merge till development deployar direkt till spegeln av produktionen och kör migrationerna där, utan att någon granskat.

### REL-13

**Release-PR:ens kontroller** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Release-PR:en development -> main får de kontroller som visar vilka migrationer den bär och att development redan har dem.
- **Bevis för läget:** migrera.yml:42-44 (pull_request mot main) och jobbet `releasens migrationer` (143-200). Jobbet frågar api:erna över HTTPS med SCHEMA_LASNYCKEL (156-165), annars kör det railway_migrate mot båda miljöerna, och fäller om development har okörda migrationer (197-200). Jobbet `kör migrationerna` körs på push till main (11-17). verify.yml körs på varje pull_request. pr-granskning.yml (INV-PROC-001) kräver kryss i .github/pull_request_template.md. PR #113 hade 'releasens migrationer' SUCCESS och 'Verify' SUCCESS. Ingen av kontrollerna är krävd (REL-11).
- **Åtgärd:** Inget att bygga. Kontrollera i release-PR:en att 'releasens migrationer' listar exakt 160 till 168 (plus 153 och 156 till 159 om REL-04 inte görs först).
- **Risk om det missas:** Liten. Kontrollen finns men stoppar inget av sig själv.
- **Beror på:** REL-11

### REL-14

**CI har aldrig körts på CRM-grenen** (saknas, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Hela Verify har gått grönt för grenen: full typkontroll, full pytest, invarianterna och CRM:s databastest mot Postgres.
- **Bevis för läget:** `gh run list --branch crm` gav inga körningar. verify.yml körs bara på push till development och main och på pull_request (rad 19-24). HANDOFF-2026-11-28.md:112: typkontrollen är "Avgränsad ... bara CRM-mapparna". STATUS-MIGRERING.md:59: asyncpg-vägen "bara prövat i ett CI-jobb som inte körts". verify.yml (diff) lägger `tests/db/test_crm_lagring.py` i databassteget, och ett överhoppat test räknas som fel.
- **Åtgärd:** Öppna PR:en crm -> development som utkast när Anton sagt ja (REL-12), så att Verify körs utan att något mergas. Rätta det som fälls på crm tills allt är grönt: hemlighetsskanningen, licensgrinden, pytest, invarianterna, databassteget med test_crm_lagring och `npm run type-check`. Kör aldrig full tsc lokalt (minnet, HANDOFF §8).
- **Risk om det missas:** Typfel utanför CRM-mapparna eller asyncpg-fel i CRM-lagret upptäcks först i Railway-bygget eller i drift.
- **Beror på:** REL-12
- **2026-11-29, agent:** Förberett lokalt på Sebbes dator mot bf300952, ingen PR öppnad: licensgrinden, compliance-testerna, invarianterna (852), INV-SKILL-006 och typkontrollen gröna. pytest i snajp-support 5 008 gröna och 7 röda i tests/crm som bara faller på Windows (minneslagrets klocka ger samma tid för rader som skapas tätt; gröna med unika tider). Inte kört: gitleaks, databasstegen (kedjan från noll, test_crm_lagring med asyncpg) och de två Docker-byggena. Se HANDOFF-2026-11-29.md, K3 förberett lokalt.
- **2026-11-29, agent:** Verify har körts för CRM-koden i PR 115 (crm-sebbe -> crm, körning 46307837620 på 155d3c2e): allt grönt utom två tester i tests/db/test_crm_lagring.py, som föll i sin egen uppsättning (arbetsytan lades in utan name, obligatorisk i den riktiga kedjan). Migrationskedjan 000 till 169 restes från noll, de övriga 29 testerna i CRM-lagret gick med asyncpg som snajp_app, och de sju Windows-röda testerna är gröna på Linux. Testerna är rättade; nästa körning visar om de går hela vägen.

### REL-15

**PR-texten och mallens frågor** (saknas, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** PR:en besvarar säkerhets- och AI-frågan sant och redovisar vad som inte är verifierat.
- **Bevis för läget:** .github/pull_request_template.md: minst ett kryss under Säkerhet och dataskydd, och ett under AI-påverkan, annars fäller scripts/pr_granskning.py PR:en. CRM:et rör persondata (crm_personer), behörighet (ss_api_keys omfång, deps.py), beroenden (package.json, requirements.txt) och visar webbplatsbedömningen (lib/crm/iris/webb.ts enligt STATUS-MIGRERING.md:139).
- **Åtgärd:** Skriv PR-texten ur HANDOFF-2026-11-28 §2 (lagren), §5 (verifierat och inte verifierat) och REL-06. Kryssa rad 2 och 3 under säkerhet med skydden (INV-SEC-008, tillgang.py, impersonation_read_only i _auth.ts). AI-raden avgörs efter en kontroll av om någon prompt eller modellvariabel ändras på grenen.
- **Risk om det missas:** pr-granskning fäller PR:en, eller så godkänner Anton på ofullständigt underlag.
- **Beror på:** REL-06

### REL-16

**Hur development deployar** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** En merge till development bygger web och api i Railway-miljön development och kör migrationerna där.
- **Bevis för läget:** DEPLOY.md:27-44: deploymentTrigger för web och api i development pekar på grenen development. DEPLOY.md:96-99: Railway-tjänsten `migrera` (development) körs vid deploy som rör db/migrations. migrera.yml:34-41 gör samma sak från GitHub, och de två vägarna väntar på varandra genom samma rådgivande lås (DEPLOY.md:113-115). Verify på development: senaste körningen (c42a00e1, 2026-11-26) success.
- **Åtgärd:** Efter mergen: läs `railway logs --service migrera --environment development` och Actions-jobbet `migrera`, och kontrollera `/api/health` på development.
- **Risk om det missas:** Ett tyst fel i migrationerna i development upptäcks först av release-PR:ens kontroll.

### REL-17

**Hur main deployar, och en inaktuell rad i DEPLOY.md** (delvis, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Dokumentationen säger utan motsägelse att mergen till main deployar web och api och kör migrera-main.
- **Bevis för läget:** DEPLOY.md:46-60 och :578: deploy-grenen för main är `main` sedan 2026-09-15. DEPLOY.md:99: Railway-tjänsten `migrera-main`. Men tabellen i DEPLOY.md:18 säger fortfarande "`railway-main` (tills vidare, se nedan)", och CLAUDE.md säger att railway-main är pensionerad.
- **Åtgärd:** Rätta DEPLOY.md:18 till `main` i samma ändring som VAXLINGEN-TILL-MAIN.md skrivs.
- **Risk om det missas:** Någon följer tabellen och pushar till den pensionerade railway-main.

### REL-18

**Tjänster, volymer och domäner i Railway main** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** CRM:et kräver inga nya tjänster eller domäner i main. Det körs i befintliga web (Next, /crm) och api (FastAPI).
- **Bevis för läget:** snajp-support/app/main.py (diff): routrarna crm_v1, crm och admin_crm, samt två bakgrundsjobb i api-processen (webhookjobbet var 10:e sekund, städjobbet per dygn). Ingen ny Dockerfile eller tjänst i diffen. `grep process.env` i app/crm, lib/crm, components/crm/app och app/api/snajp-support/crm gav inga träffar. /crm ligger under samma webbdomän (lib/routes.ts diff). Webhookjobbet reserverar med `for update skip locked` (crm/webhooks.py:232-244), så flera api-repliker dubblerar inte.
- **Åtgärd:** Inget att skapa. Skriv det i VAXLINGEN-TILL-MAIN.md, så att ingen lägger upp en egen CRM-tjänst i main.
- **Risk om det missas:** Liten.

### REL-19

**SCB-nyckeln saknas** (väntar på Anton, Anton, prioritet: senare)

- **Vad som ska vara sant:** Uppslaget i SCB:s företagsregister fungerar i main, eller visas uttryckligen som inte konfigurerat.
- **Bevis för läget:** snajp-support/app/config.py (diff): `scb_api_nyckel: str = ""` och 'Tom nyckel = ... 503 enrichment_not_configured'. HANDOFF-2026-11-28.md:186: SCB:s nyckel och om en personlig nyckel får användas i en tjänst åt flera kunder väntar på Anton.
- **Åtgärd:** Anton beslutar om nyckelns villkor. Därefter läggs värdet in med api-key-setup-skillen (SCB_API_NYCKEL på api i development och main). Agenten skriver aldrig ut värdet.
- **Risk om det missas:** Knappen Hämta ur registret svarar 503 för varje kund i produktionen.

### REL-20

**CRM_FORHANDSVISNING får inte finnas i development eller main** (okänt, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Variabeln som leder hela /crm till förhandsvisningen finns bara i miljön crm.
- **Bevis för läget:** proxy.ts (diff): `if (process.env.CRM_FORHANDSVISNING === "1")` skickar varje begäran till `/forhandsvisning/crm`. scripts/railway_crm_miljo.py:119 sätter den i miljön crm. Railways variabler i main och development är inte lästa i den här kartläggningen.
- **Åtgärd:** Läs variablerna på web i development och main med `scripts/railway.py` (bara läsning) och kontrollera att CRM_FORHANDSVISNING saknas. Lägg kontrollen i scripts/verify_railway.py.
- **Risk om det missas:** Den inloggade ytan i produktionen leder om till påhittad data (ytan ser ut att fungera men visar fel).

### REL-21

**Hjälpens kund snajp-hjalp måste finnas för synkens ärenden** (okänt, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** En synkkörning med fel i main blir ett plattformsärende och ett mejl till Snajp.
- **Bevis för läget:** snajp-support/app/crm/supportrapport.py:230-237 letar upp kunden med slug `HJALP_TENANT_SLUG` (standard 'snajp-hjalp', config.py:547), och svarar None om den saknas. CRM_SUPPORTARENDEN är på som standard (config.py diff). STATUS-MIGRERING.md:69: mejlet är inte provat mot en riktig mejltjänst. Huruvida kunden finns i main är inte läst.
- **Åtgärd:** Kontrollera med en läsande väg att snajp-hjalp finns i main och development. Pröva en synk med fel i development (REL-34) och se att ärendet skapas.
- **Risk om det missas:** Synkfel hos kunder blir inga ärenden, och supporten får aldrig veta.
- **Beror på:** REL-34

### REL-22

**Postgres i main: bilagor i databasen och säkerhetskopior** (okänt, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Mains Postgres-volym har plats för bilagorna och har säkerhetskopior innan CRM-data börjar skrivas.
- **Bevis för läget:** 164_crm_affarer_uppgifter.sql:22 och :183: bilagans innehåll ligger som bytea i raden. crm/objekt.py:67-68: 10 MB per fil, 500 MB per kund. docs/compliance/BESLUTSUNDERLAG-2026-11-17.md:110: produktionens Postgres-volym hade 2026-11-17 inget backupschema och ingen kopia. BESLUT.md:2810: Anton sa ja till att slå på säkerhetskopior. Om det är gjort framgår inte av repot.
- **Åtgärd:** Anton bekräftar att säkerhetskopior är påslagna för mains volym, och att ett återställningsprov gjorts. Agenten läser volymens storlek och fyllnadsgrad (bara läsning) och skriver dem i VAXLINGEN-TILL-MAIN.md.
- **Risk om det missas:** Kundernas CRM-register och filer kan inte återställas efter ett fel, och volymen kan bli full.

### REL-23

**Kunder på provperiod når CRM-API:t genom proxyn, fast ytan bara är öppen för admin** (väntar på Anton, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Tills Anton öppnat CRM:et för kunderna kan ingen kund läsa, skriva eller skapa nycklar i CRM:et i produktionen.
- **Bevis för läget:** app/crm/layout.tsx:39-51 ger notFound för den som inte är plattformsadmin, men det gäller bara sidorna. app/api/snajp-support/[...path]/route.ts vidarebefordrar varje `/api/...` med proxyAsTenant, utan någon admingrind för /api/crm (_auth.ts:58 stoppar bara skrivning under kundbesök). Backendens grind snajp-support/app/api/crm.py:23-27 och crm/tillgang.py släpper in den som har tillägget, den som är i en provperiod och den som saknar arbetsyta. `POST /api/crm/nycklar` (crm.py:45) skapar en API-nyckel.
- **Åtgärd:** Anton beslutar om det ska vara så. Om inte: lägg en grind i proxyn (403 för /api/crm/* utan plattformsadmin) eller i crm.py tills fas 6, med test, i samma PR.
- **Risk om det missas:** En kund på provperiod kan använda ett ej lanserat CRM och skapa API-nycklar i produktionen innan pris och villkor är bestämda.
- **2026-11-29, agent:** Samma ändring som SEC-15, e9ce9f20 (väntar på Antons ja): en kund i provperiod når inte /api/crm/* (nycklar, webhooks, v1) medan CRM_OPPEN är av. Test i tests/crm/test_beslut.py prövar /v1/me och POST /api/crm/nycklar.

### REL-24

**robots.txt i produktion stänger inte /crm och /forhandsvisning** (saknas, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Sökmotorer indexerar varken CRM:et eller förhandsvisningarna i produktionen.
- **Bevis för läget:** app/robots.ts: i produktion är disallow `["/dashboard", "/settings", "/admin", "/onboarding", "/avregistrera", "/api"]`, alltså varken /crm eller /forhandsvisning. app/forhandsvisning/crm/[[...vy]]/page.tsx har ingen grind och visar hela CRM:et med påhittad data utan inloggning.
- **Åtgärd:** Lägg till "/crm" och "/forhandsvisning" i disallow och överväg noindex på förhandsvisningarna, i samma PR.
- **Risk om det missas:** Ett ej lanserat gränssnitt med påhittade bolag indexeras under snajps produktionsdomän.

### REL-25

**CRM-jobben i spegeln har ingen spegelspärr** (okänt, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Development (spegeln) skickar inget till kunders riktiga mottagare från CRM:et.
- **Bevis för läget:** main.py (diff): webhookjobbet startar alltid. `grep -iE 'mirror|spegel|envags|skickas_har' snajp-support/app/crm/*.py` gav inga träffar. Leadsutskick spärras i spegeln (railway_synk.py:36-41, `mirror_meta.lage = 'envags'`), men den spärren gäller inte crm/webhooks.py. Huruvida supportrapportens mejl går ut från development är inte läst.
- **Åtgärd:** Läs crm/webhooks.py och supportrapport.py med frågan: vad skickas ut från en spegel? Om något kan nå en extern mottagare: grinda på samma sätt som scheduler.skickas_har, med test, före mergen till development.
- **Risk om det missas:** En prövning i spegeln skickar webhooks eller mejl till riktiga mottagare.

### REL-26

**Synken mellan miljöerna och CRM-tabellerna** (delvis, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Det är känt hur CRM-data beter sig mellan main och development.
- **Bevis för läget:** scripts/railway_synk.py:118-148: tabellerna i SYNK saknar crm_*. BESLUT.md:729: "CRM-tabellerna speglas inte till development än." Synken tål att development ligger före main (railway_synk.py:26-34) men stoppar om main ligger före. scripts/railway_seed_dev.py:185-187 (för hand, inget arbetsflöde anropar den) kör `truncate auth.users cascade` och truncate på varje tabell i main, och crm_*-tabellerna har `references public.ss_tenants(id) on delete cascade` (160_crm_grund.sql:45 m.fl.).
- **Åtgärd:** Skriv i VAXLINGEN-TILL-MAIN.md: (1) CRM-data i main syns inte i development, så prövningar i development görs på en provkund där, (2) en manuell spegling med railway_seed_dev tömmer CRM-tabellerna i development, och (3) migrationerna körs alltid i development före main, annars stoppar synken. Om CRM ska speglas till development är Antons beslut.
- **Risk om det missas:** Förvirring när data saknas i development, eller att synken stannar om main migreras först.

### REL-27

**Gallringen omfattar inte CRM-data** (väntar på Anton, Anton, prioritet: senare)

- **Vad som ska vara sant:** Det finns ett beslut om CRM-data ska gallras som kundens övriga data.
- **Bevis för läget:** BESLUT.md:740-741 (öppen fråga 4): "CRM-data gallras inte av `gallra_tenant`. Är det kundens register på kundens ansvar, eller ska det in i gallringen (24 månader)?" GDPR-raderingen omfattar CRM (scripts/gdpr_radera.py +30 rader, tests/test_gdpr_radera.py).
- **Åtgärd:** Anton beslutar före produktionen. Det skrivs i BESLUT.md och i PUB-avtalets beskrivning.
- **Risk om det missas:** Produktionen sparar persondata (crm_personer) utan beslutad lagringstid.

### REL-28

**Lagren och om grenen ska delas upp i flera PR:er** (väntar på Anton, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Anton har valt hur grenen går in i development: en PR eller flera, och om referensbilderna följer med.
- **Bevis för läget:** HANDOFF-2026-11-28.md:25-63 beskriver tre lager: 1 CRM-kärnan, 2 dagens app i den nya miljön (fas 4 och 5) och 3 ändringar i delad kod (det enda som kan påverka dagens kunder). HANDOFF och PLAN säger inget om att dela upp PR:en. PLAN-MIGRERING.md:57 säger "fas för fas" om pushar. Storleken: 1 087 filer, 120 037 rader tillagda, 107 commits. Därav docs/crm 825 filer och 46 253 rader, components/crm/app 41 k, och 715 binärfiler (`git ls-tree -r -l HEAD docs/crm/bilder` = 103,7 MB). Commitarna blandar lagren.
- **Åtgärd:** Förslag till Anton: (A) en PR med hela grenen och merge-commit, med lager 3 uppräknat (REL-06) och granskat först. Det är minst risk, eftersom en uppdelning kräver nya grenar med utplockade filer ur blandade commits. (B) Om bilderna (104 MB) inte ska in i development och main: en commit på crm som tar bort docs/crm/bilder ur PR:ens innehåll, plus squash-merge. Med en vanlig merge följer historiken och blobbarna med ändå. Bilderna stannar då på crm, där Anton krävde dem (BESLUT.md 2026-11-29). Agenten gör inget av det utan hans val.
- **Risk om det missas:** Antingen en granskning som inte går att göra ordentligt, eller 104 MB bilder för alltid i mains historik.
- **Beror på:** REL-06

### REL-29

**Lager 3 måste granskas för sig, före resten** (delvis, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Ändringarna i delad kod, som påverkar dagens kunder i main, är granskade och körda mot riktig data i development.
- **Bevis för läget:** HANDOFF-2026-11-28.md:49-60: sändspärren och ringlistorna läser CRM:ets spärrlista ("Inte kört mot leadsflödet med riktig data"), deps.py nycklar med omfång, städjobbet och ärendeskapandet PÅ som standard, och app/globals.css "Rör varje sida. Sett i bild på dagens sidor 2026-11-25, inte efter det" (HANDOFF :133). Tester: 359 gröna för CRM, utskick, ringlistor och ärenden (HANDOFF :110).
- **Åtgärd:** I development efter mergen: kör en leadskörning och ett utkastflöde hos en provkund med tom spärrlista och jämför med före (REL-34). Ta bilder av dagens sidor (/dashboard, /settings, /admin) i 1440 och 390 och jämför globals.css-effekten. Läs de nio delade backendfilerna rad för rad i PR:en.
- **Risk om det missas:** Dagens kunder får ändrat utskicksbeteende eller trasig stil utan att någon sett det.
- **Beror på:** REL-34

### REL-30

**Återställning av deploy är inte beskriven** (saknas, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Det finns en prövad, skriven väg att ta tillbaka en dålig release i main inom minuter.
- **Bevis för läget:** `grep -iE 'rollback|rulla tillbaka|återställ|redeploy|revert' DEPLOY.md INCIDENT_RESPONSE.md` gav inga träffar om deployer. Inget skript i scripts/ använder Railways deploymentRollback eller deploymentRedeploy. Prejudikat för revert på development: BESLUT.md:3534-3541 (#42).
- **Åtgärd:** Skriv `docs/crm/ATERSTALLNING.md` (samma fil som REL-09): (1) snabbast är att i Railway, under tjänsterna web och api i miljön main, Deployments, välja föregående lyckade deploy och Redeploy. Det är Antons handgrepp, eller ett skript via scripts/railway.py om han vill. (2) Varaktigt: PR med `git revert -m 1 <merge-sha>` mot development och en ny release-PR. (3) Schemat står kvar (additivt). (4) Stäng av jobben med CRM_STADJOBB=0 och CRM_SUPPORTARENDEN=0. Skriv in sha:n för mains senaste deploy före releasen.
- **Risk om det missas:** Ett fel i produktionen blir långvarigt medan någon letar efter hur man backar.

### REL-31

**Strömbrytare för CRM i produktionen** (delvis, Sebbe eller agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** CRM:ets bakgrundsjobb och ytor går att stänga av i main utan ny kod.
- **Bevis för läget:** config.py (diff): CRM_STADJOBB och CRM_SUPPORTARENDEN, båda på som standard. main.py (diff): webhookjobbet har ingen brytare ("Körs alltid"). Ytan: menyposten har `adminOnly: true` (lib/routes.ts) och layout.tsx ger notFound för andra än admin. API:t har ingen brytare (REL-23).
- **Åtgärd:** Föreslå Anton en variabel (till exempel CRM_AKTIV=0) som stänger webhookjobbet och svarar 404 på /api/crm/* i backenden, byggd och testad på crm före PR:en. Annars dokumentera att återställningen (REL-30) är den enda brytaren.
- **Risk om det missas:** Ett fel i webhookjobbet går bara att stoppa med en ny deploy.
- **Beror på:** REL-23
- **2026-11-29, agent:** Beskrivet i steg 6.1 (dc16edba), inte byggt (backenden utanför steget): CRM_AKTIV i snajp-support/app/config.py, läst i main.py där webhookjobbet och städjobbet startas (hoppa över båda) och som ett beroende på routern för /api/crm (404 när den är 0). Webbens motsvarighet finns: CRM_FOR_KUNDER av stänger /crm för kunderna.

### REL-32

**Railway-miljön crm och dokumentationen av den** (delvis, agent, prioritet: senare)

- **Vad som ska vara sant:** Det är bestämt vad som händer med miljön crm efter sammanslagningen, och dokumenten beskriver den rätt.
- **Bevis för läget:** DEPLOY.md (diff, +18) och HANDOFF-2026-11-28.md:274-276 räknar fyra variabler, men scripts/railway_crm_miljo.py:117-122 sätter också CRM_FORHANDSVISNING (commit 22f421fd). Det infogade avsnittet hamnade mellan identitetstabellen och meningen "Verifierat mot Railways API — grenarna är lästa ur deploymentTriggers" (DEPLOY.md:599-600), som nu ser ut att gälla miljön crm. Miljön bygger grenen crm och hålls levande av den (HANDOFF :277).
- **Åtgärd:** Rätta variabellistan till fem i DEPLOY.md och HANDOFF. Flytta tillbaka meningen om deploymentTriggers under identitetstabellen. Anton beslutar om miljön ska stå kvar som förhandsvisning medan fas 5 byggs på crm, eller tas bort (Railway, miljön crm, Delete).
- **Risk om det missas:** Fel dokumentation när någon felsöker miljöerna.

### REL-33

**Fas 6, växlingen: CRM:et ersätter dagens app** (saknas, Anton, prioritet: senare)

- **Vad som ska vara sant:** Kunderna använder CRM:et i stället för dagens app, med samma funktioner, gamla adresser omdirigerade och gammal kod borttagen på Antons ord.
- **Bevis för läget:** STATUS-MIGRERING.md:297-299: "Fas 6: växlingen. Inte påbörjat." Fas 5: bara 5.1, 5.2 och beställning 5.19 är byggda. 5.3 pågår, och 5.4 till 5.22 är inte påbörjade (STATUS :255-276, HANDOFF-2026-11-29.md:55-65). HANDOFF-2026-11-28.md:175-180: omdirigeringar, /crm öppet för kunder, inloggningen utbytt och dagens komponenter borttagna. Vid växlingen ska kopiorna av delaMejl och forstaMening i lib/crm/iris/mejl.ts slås ihop. PLAN-MIGRERING.md:138-142: båda körs sida vid sida och Anton avgör.
- **Åtgärd:** Inte en del av första releasen. Första releasen tar CRM:et till main bakom admingrinden. Fas 6 blir en egen PR-serie efter att fas 5 är klar och körd inloggat. Den tar bort adminOnly (lib/routes.ts) och plattformsadminkravet (app/crm/layout.tsx), lägger in omdirigeringarna ur MIGRERING-FUNKTIONSLISTA.md och tar bort gammal kod i en separat ändring.
- **Risk om det missas:** CRM:et öppnas för kunder innan halva appen finns där, eller så tas dagens app bort för tidigt.
- **Beror på:** REL-34

### REL-34

**Körning inloggat i development (spegeln) som acceptans** (saknas, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Varje CRM-vy och de delade flödena är körda inloggat mot riktig backend och riktig databas innan något når main.
- **Bevis för läget:** HANDOFF-2026-11-28.md:120-122: "Ingenting är kört inloggat mot en riktig backend. Inte en enda vy." HANDOFF-2026-11-29.md:29: "INTE gjort, för någon vy". STATUS-MIGRERING.md:121-125: plattformsadmin möts av "tillägget saknas" för en kund vars provperiod är slut. Tillägget slås på under Admin, kunden, Tillägg. Development är en spegel med riktig kunddata (CLAUDE.md): inga skärmdumpar med kunddata och inga utomstående länkar.
- **Åtgärd:** Efter mergen till development: logga in som plattformsadmin på development och välj en provkund eller demokund, aldrig en riktig kunds register för skrivprov. Slå på tillägget crm där och gå igenom varje vy i STATUS-MIGRERING § Fas 3, 4 och 5. Pröva: nycklar, synk med en testfil, spärrlistan och en leadskörning med spärr, kundbesök och läsroll (403 vid skrivning), filer upp till 10 MB genom proxyn och webbplatsbedömningens grind. Läs api-loggarna för webhook- och städjobbet. Skriv utfallet per rad i STATUS-MIGRERING.md. Bilder bara utan kunddata.
- **Risk om det missas:** Fältnamn som skiljer sig mellan förhandsvisningens påhittade svar och backenden syns först hos kunden.
- **Beror på:** REL-08

### REL-35

**Parallella grenar mot crm före PR:en** (väntar på Anton, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Allt parallellt arbete (Sebbes fas) är antingen inne i crm eller uttryckligen utanför när PR:en crm -> development öppnas.
- **Bevis för läget:** PAKET-PARALLELLT-ARBETE.md:60 och :308: parallella byggare öppnar PR mot crm, aldrig mot development. Avsnittet 4 (:106-124) ger Sebbe provisoriskt 5.14 till 5.16 och säger att skalet ska slås ihop med origin/crm precis före.
- **Åtgärd:** Före PR:en: lista öppna PR:er mot crm (`gh pr list --base crm`). Anton avgör om de ska in före eller efter. Frys crm under granskningen.
- **Risk om det missas:** Halvfärdigt parallellt arbete följer med till development, eller så krockar det med granskningen.

### REL-36

**Dokumentet för växlingen till main finns inte** (saknas, agent, prioritet: senare)

- **Vad som ska vara sant:** Allt i den här kartläggningen ligger i ett dokument på grenen, med löpande läge per punkt, så att nästa agent kan ta över.
- **Bevis för läget:** HANDOFF-2026-11-29.md:28 och :43 pekar på `docs/crm/VAXLINGEN-TILL-MAIN.md`. `ls docs/crm/VAXLINGEN-TILL-MAIN.md` gav 'No such file or directory'.
- **Åtgärd:** Skriv docs/crm/VAXLINGEN-TILL-MAIN.md med punkterna REL-00 till REL-37 (läge, bevis, åtgärd, vem), commit och push till crm, och uppdatera HANDOFF-2026-11-29.md § 0.
- **Risk om det missas:** Kartläggningen lever bara i den här sessionen och försvinner vid nästa överlämning.

### REL-37

**Railway väntar inte på CI** (delvis, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Ingen ändring når development eller main med röd Verify.
- **Bevis för läget:** migrera.yml:13-16 och DEPLOY.md:128-130: "Det är en ordning och ingen grind: Railway väntar inte på GitHub Actions." Railways triggers bygger på pushen (DEPLOY.md:39-44, :55-58). Inga krävda statuskontroller på main (REL-11), och inget skydd på development (REL-12). Senaste exemplet: 40d4773c fick Verify failure på development 2026-11-26 och deployades ändå, rättat i a7822a96.
- **Åtgärd:** Mergeregeln för båda PR:erna (crm -> development och development -> main): Verify grön på PR:en före merge, skriven i VAXLINGEN-TILL-MAIN.md. Krävda kontroller på main är Antons beslut (REL-11).
- **Risk om det missas:** En röd ändring deployas till spegeln eller produktionen innan någon ser att CI fallit.
- **Beror på:** REL-11, REL-14

#### Det läsaren inte kunde avgöra

- Rulesetet 'Standard rules' (id 20942445) har `ref_name.include: []`. Jag tolkar det som att det inte gäller någon gren, och `gh api .../rules/branches/development` gav [], vilket stöder tolkningen. Ändå är det inte prövat med en riktig push.
- Railways variabler i main och development (CRM_FORHANDSVISNING, SCB_API_NYCKEL, MIGRERA_APPLY på migrera-main) är inte lästa. Uppgiften förbjöd att röra Railway, och jag har inte använt ens läsande Railway-anrop.
- Om säkerhetskopior av mains Postgres-volym slogs på efter Antons ja 2026-11-17 framgår inte av repot.
- Om kunden snajp-hjalp finns i main och development är inte kontrollerat. Det kräver en databasläsning.
- Hur stor prospects är i main, och därmed hur länge indexbygget i migration 168 låser, är okänt.
- Om supportrapportens mejl och CRM-webhooks faktiskt går ut från development är inte läst i detalj. Jag sökte bara efter en spegelspärr i app/crm och hittade ingen.
- Om Railway-bygget av crm-web lyckats för den senaste commiten (71d53e9b) är inte kontrollerat. Att bygget går är bara belagt indirekt, av att Anton klickade igenom förhandsvisningen på Railway 2026-11-28 (STATUS-MIGRERING.md:153).
- Worktreet ändrades under kartläggningen. En annan session pushade 71d53e9b och arbetar med steg 5.3. Räkningarna gäller HEAD 71d53e9b (= origin/crm). Den första provsammanslagningen kördes troligen redan mot den commiten.
- Om grenen ändrar någon prompt eller modellvariabel (AI-raden i PR-mallen) är inte kontrollerat.

## Verifiering, öppna beslut och kunderna

| Id | Punkt | Prioritet | Läge | Vem | Beror på |
|---|---|---|---|---|---|
| [VER-01](#ver-01) | Ingen CRM-vy är körd inloggat mot riktig backend | Leads skarpt | saknas | agent | VER-02, VER-03, VER-09, VER-10 |
| [VER-02](#ver-02) | Den lokala stacken: vad som krävs | Leads skarpt | delvis | agent | - |
| [VER-03](#ver-03) | Lokala stacken seedar inget för CRM:et | Leads skarpt | saknas | agent | VER-02 |
| [VER-04](#ver-04) | Migrationskedjan 000 till 168 i en följd mot riktig Postgres med pgvector | Leads skarpt | delvis | agent | VER-02 |
| [VER-05](#ver-05) | CI har aldrig kört CRM-testerna | Leads skarpt | saknas | Anton | - |
| [VER-06](#ver-06) | E2e-testerna täcker inte CRM:et | Leads skarpt | saknas | agent | VER-02, VER-03 |
| [VER-07](#ver-07) | Kontraktstest mellan förhandsvisningens svar och backenden saknas | Leads skarpt | saknas | agent | VER-02 |
| [VER-08](#ver-08) | Testplan per vy före växlingen saknas | Leads skarpt | saknas | agent | - |
| [VER-09](#ver-09) | Funktionslistans läge är aldrig uppdaterat | Leads skarpt | saknas | agent | - |
| [VER-10](#ver-10) | Railway-miljön crm som testmiljö med egen Postgres och påhittad data | Leads skarpt | väntar på Anton | Anton | VER-11 |
| [VER-11](#ver-11) | Modellnyckel och adminlösenord för en crm-miljö | Leads skarpt | väntar på Anton | Anton | - |
| [VER-12](#ver-12) | Leadsflödets ändringar från CRM-grenen är inte körda mot riktig data | Leads skarpt | delvis | agent | VER-02, VER-03 |
| [VER-13](#ver-13) | Ändringen i app/globals.css är inte omkontrollerad mot dagens sidor | Leads skarpt | saknas | agent | VER-02 |
| [VER-14](#ver-14) | Migration 168 låser prospects kort i produktion | Leads skarpt | delvis | Sebbe eller agent | - |
| [VER-15](#ver-15) | Synk, webhooks och synkärendets mejl är inte prövade mot riktiga mottagare | senare | saknas | agent | VER-02, BES-12 |
| [VER-16](#ver-16) | Tillgänglighet och kapplöpningar är bara kodlästa | senare | saknas | Sebbe eller agent | VER-02 |
| [VER-17](#ver-17) | Serverns sektionsgrind i Inställningar är bara typkontrollerad | Leads skarpt | saknas | agent | VER-06 |
| [VER-18](#ver-18) | Ocommittat arbete ligger bara på datorn | Leads skarpt | delvis | agent | - |
| [VER-19](#ver-19) | Statusdokumenten är inaktuella och ett hänvisat dokument saknas | Leads skarpt | saknas | agent | - |
| [VER-20](#ver-20) | Pariteten mot Twenty är inte kontrolläst | senare | delvis | agent | - |
| [BES-01](#bes-01) | När grenen crm slås ihop med development | Leads skarpt | väntar på Anton | Anton | VER-04, VER-05 |
| [BES-02](#bes-02) | När kunderna får det nya, och hur växlingen går till | Leads skarpt | väntar på Anton | Anton | VER-08, BES-03 |
| [BES-03](#bes-03) | CRM:et som tillägg eller standard när det ersätter appen | Leads skarpt | väntar på Anton | Anton | - |
| [BES-04](#bes-04) | Vem ser webbplatsbedömningen: roll eller arbetsyta (E1) | Leads skarpt | väntar på Anton | Anton | - |
| [BES-05](#bes-05) | webbpool.dolj släpper lan, signal_detalj och source_name | Leads skarpt | väntar på Anton | Anton | - |
| [BES-06](#bes-06) | Driftdata i supportöversiktens svar (E3) | Support i demo, sist | väntar på Anton | Anton | - |
| [BES-07](#bes-07) | Spärr i proxyn för skickande vägar under kundbesök | Leads skarpt | väntar på Anton | Anton | - |
| [BES-08](#bes-08) | Skrivningar under kundbesök i CRM:et | Leads skarpt | väntar på Anton | Anton | - |
| [BES-09](#bes-09) | Kortet Kundval i Iris inställningar | senare | väntar på Anton | Anton | - |
| [BES-10](#bes-10) | Pausa för en vilande körning | senare | väntar på Anton | Anton | - |
| [BES-11](#bes-11) | Tre produktval i kundlistan och utfallen | senare | väntar på Anton | Anton | - |
| [BES-12](#bes-12) | Testkonton i källsystemen och synkprovet | senare | väntar på Anton | Anton | VER-02 |
| [BES-13](#bes-13) | SCB-nyckeln och dess villkor | senare | väntar på Anton | Anton | - |
| [BES-14](#bes-14) | Demon, Lärande och Att göra i navigeringen, Assistent och Analys | senare | väntar på Anton | Anton | - |
| [BES-15](#bes-15) | Supportportalen support-webb | Support i demo, sist | väntar på Anton | Anton | - |
| [BES-16](#bes-16) | Team-vyn och kostnadsmodellen (E6, E7) | senare | väntar på Anton | Anton | - |
| [BES-17](#bes-17) | Den gamla bokföringsytan och Kvitton | senare | väntar på Anton | Anton | - |
| [BES-18](#bes-18) | Pipelinen som tavla för Iris leads | senare | väntar på Anton | Anton | - |
| [BES-19](#bes-19) | CRM-tabellerna i speglingen till development | Leads skarpt | väntar på Anton | Anton | - |
| [BES-20](#bes-20) | Juridiken före kunddata i CRM:et | senare | väntar på Anton | Anton | - |
| [BES-21](#bes-21) | Lagringstiden i CRM:et är beslutad men inte byggd | senare | saknas | agent | - |
| [BES-22](#bes-22) | Demolänkens data grindas i backenden | Leads skarpt | saknas | agent | BES-06 |
| [BES-23](#bes-23) | Anton har inte sett de nya ytorna | Leads skarpt | väntar på Anton | Anton | - |
| [BES-24](#bes-24) | Texter och små avvikelser som väntar på dom | Leads skarpt | väntar på Anton | Anton | BES-23 |
| [BES-25](#bes-25) | Vilka luckor mot Twenty stoppar växlingen | senare | väntar på Anton | Anton | - |
| [BES-26](#bes-26) | Svensk standard: de tio frågorna är besvarade | senare | klart | agent | - |
| [KUND-01](#kund-01) | Kundernas data finns redan i samma databas | Leads skarpt | klart | agent | - |
| [KUND-02](#kund-02) | Befintliga kundlistor (kalla='crm') flyttas inte in i CRM:ets bolag | senare | väntar på Anton | Anton | BES-01 |
| [KUND-03](#kund-03) | HubSpot och Pipedrive: dagens synk ut och CRM:ets synk in | senare | saknas | Anton | - |
| [KUND-04](#kund-04) | Buddy: avtalsdatum och källsystem | senare | väntar på Anton | Anton | BES-12, BES-20 |
| [KUND-05](#kund-05) | Tillägget per kund vid växlingen | Leads skarpt | okänt | Anton | BES-03 |
| [KUND-06](#kund-06) | Information till kunderna | Leads skarpt | saknas | Anton | BES-02 |
| [KUND-07](#kund-07) | Testkonton för verifieringen | Leads skarpt | delvis | agent | VER-03 |
| [KUND-08](#kund-08) | Antons ordning för grenen, development och kunderna | Leads skarpt | klart | Anton | - |

### VER-01

**Ingen CRM-vy är körd inloggat mot riktig backend** (saknas, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Varje vy under /crm har körts inloggat mot en riktig backend och databas, i varje roll, innan växlingen
- **Bevis för läget:** docs/crm/HANDOFF-2026-11-28.md:120-123 ('Ingenting är kört inloggat mot en riktig backend. Inte en enda vy'); HANDOFF-2026-11-29.md:31 och 72-73; STATUS-MIGRERING.md:60 ('Körning med inloggning mot den lokala stacken: inte påbörjat'). Förhandsvisningens svar är skrivna efter att ha läst backendkoden (app/forhandsvisning/crm/svar/*.ts, 13 filer)
- **Åtgärd:** Välj väg (lokal stack enligt VER-02 eller crm-miljö med egen Postgres enligt VER-10). Kör sedan testplanen i VER-09 vy för vy, och skriv utfallet per vy i docs/crm/STATUS-MIGRERING.md
- **Risk om det missas:** Fält som heter fel i förhandsvisningen syns först hos kunderna i produktion, med tomma eller trasiga vyer
- **Beror på:** VER-02, VER-03, VER-09, VER-10

### VER-02

**Den lokala stacken: vad som krävs** (delvis, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Hela stacken (Postgres 16 med pgvector, migrationskedjan, backend, webb) går att resa lokalt mot en tom, syntetisk databas
- **Bevis för läget:** scripts/lokal_stack.py:56 (DSN 127.0.0.1:5432, databasen railway), 83-118 (kontrollerar Postgres, pgvector, node_modules), 394-410 (.env.local), 450-470 (backend med uvicorn, webben, inloggningarna). Skriptet kräver inte Docker i sig; Docker-avbildningen pgvector/pgvector:pg16 användes förut (HANDOFF-2026-09-19-TILL-SEBBE.md:119). Docker CLI finns (`which docker` gav .../DockerDesktop/resources/bin/docker); om daemonen startar är inte prövat. C: har nu 12 GB ledigt (`df -h /c`: 225G av 237G använt), mot under 2 GB i handoffen. psql saknas. Backend mot loopback räknas som syntetisk (snajp-support/app/config.py:806-820), så modellspärren gäller inte där
- **Åtgärd:** 1) Starta Docker Desktop och `docker run -d --name snajp-pg -e POSTGRES_PASSWORD=localdev -p 5432:5432 -v D:/snajp-pg:/var/lib/postgresql/data pgvector/pgvector:pg16` (volymen på D:). 2) `python scripts/lokal_stack.py --kontrollera`, sedan `--apply`. 3) Backenden enligt NASTA_STEG i skriptet, webben med `npm run dev` eller produktionsbygge (bygge på C: kräver minneskontroll först, CLAUDE.md). 4) Kör skriptet igen för SNAJP_KEY_*. Kontrollera ledigt virtuellt minne (>4 GB) före varje tung process
- **Risk om det missas:** Utan den enda tillåtna lokala vägen går inget att köra inloggat; development-databasen får aldrig nås lokalt

### VER-03

**Lokala stacken seedar inget för CRM:et** (saknas, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** En syntetisk testkund har tillägget crm (eller giltig provperiod), registrerat biträdesavtal, en CRM-nyckel med omfång och påhittade bolag, personer, affärer, uppgifter, spärrar och en synkkörning med fel
- **Bevis för läget:** `grep -n crm scripts/lokal_stack.py` ger noll träffar. Testkunden kopplas till livrustning (lokal_stack.py:260-318). Tillgången avgörs av workspaces.addons eller trial_slut (snajp-support/app/crm/tillgang.py:45-53). Skrivningar i CRM-API:t ger 403 agreement_missing utan registrerat avtal (snajp-support/app/api/crm_v1.py:110-114, 497, 544)
- **Åtgärd:** Skriv scripts/crm_lokal_seed.py (idempotent, bara mot 127.0.0.1, vägrar annars): sätt 'crm' i workspaces.addons för testkunden, registrera avtalsdatum, utfärda en CRM-nyckel via backenden och lägg in data över /api/crm/v1 (som scripts/seed_demo.py gör över HTTPS, inte med SQL). Lägg också en andra kund för isoleringsprov och en läsrollsanvändare
- **Risk om det missas:** Vyerna visar tomlägen eller 'tillägget saknas' och ser ut att fungera utan att något är prövat
- **Beror på:** VER-02

### VER-04

**Migrationskedjan 000 till 168 i en följd mot riktig Postgres med pgvector** (delvis, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Hela kedjan har gått från noll och ovanpå en databas på 159, två gånger, mot Postgres 16 med pgvector, och CRM-lagrets databastester (asyncpg) är gröna
- **Bevis för läget:** HANDOFF-2026-11-28.md:116 (160-164 mot lokal Postgres 17, 165-168 mot PGlite), 124 (asyncpg:s typinferens inte prövad), 296-297 (asyncpg hänger mot PGlite, testerna gick genom psycopg2). snajp-support/tests/db/test_crm_lagring.py: 31 tester, importerar asyncpg, hoppas över utan DATABASE_URL. Main står på 152 (`git ls-tree origin/main db/migrations/`), development på 159, grenen på 168
- **Åtgärd:** I lokala stacken: `python scripts/lokal_stack.py --apply --nollstall`, sedan från snajp-support/: `DATABASE_URL=postgresql://snajp_app:localapp@127.0.0.1:5432/railway python -m pytest tests/db/test_crm_lagring.py tests/db -q -p no:cacheprovider`. Kör också kedjan ovanpå en databas som står på 159 (simulerar development) och 152 (simulerar main)
- **Risk om det missas:** En migration eller en asyncpg-parameter faller först mot development eller produktionen, där migrera-jobbet kör av sig självt
- **Beror på:** VER-02

### VER-05

**CI har aldrig kört CRM-testerna** (saknas, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** verify.yml (enhetstester, invarianter, databastesterna med test_crm_lagring.py) har gått grönt på grenens innehåll
- **Bevis för läget:** .github/workflows/verify.yml:18-23 (triggar bara på pull_request och push till development/main); verify.yml:250 tar med tests/db/test_crm_lagring.py. `gh pr list --head crm --state all` gav tomt; `gh run list` visar bara schemalagda jobb på main. STATUS-MIGRERING.md:59 ('bara prövat i ett CI-jobb som inte körts')
- **Åtgärd:** Med Antons ja: öppna en utkast-PR från crm mot development (ingen merge, ingen push till development) så att verify körs, eller lägg till grenen crm under push.branches i verify.yml på grenen. Läs jobbet databastester och åtgärda fel
- **Risk om det missas:** Releasen blir första gången CI ser 107 commits, och ett rött jobb stoppar releasen eller missas

### VER-06

**E2e-testerna täcker inte CRM:et** (saknas, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Ett Playwright-test går igenom varje /crm-vy inloggat, med samma felvakt som kundresan, i rollerna plattformsadmin och kund
- **Bevis för läget:** tests/e2e/ har bara kundresa.spec.ts (564 rader), playwright.config.ts och testkund.ts. `grep -n /crm tests/e2e/*.ts` ger noll träffar; vylistan i kundresa.spec.ts:251-283 är /dashboard och /settings. scripts/qa_vyer.mjs har 0 träffar på /crm. Playwright är med flit inget beroende (playwright.config.ts:6-9) och konfigurationen vägrar produktionsadresser (rad 18-22). Kundresan kördes mot development 2026-11-24 (kundresa.spec.ts:9-12)
- **Åtgärd:** Skriv tests/e2e/crm.spec.ts: återanvänd vakta/kravRent och sparraUtskick ur kundresa.spec.ts, gå igenom alla 21 sidor under app/crm (`find app/crm -name page.tsx`), öppna varje panel (?lead=, ?uppgift=, bolag, affär), pröva isolering (annan kunds id ger 404), läsroll och kundbesök (skrivande knappar avstängda, 403 vid försök). Kör mot lokala stacken eller crm-miljön, aldrig mot main. Lägg /crm-vyerna i qa_vyer.mjs
- **Risk om det missas:** Regressioner i CRM-vyerna upptäcks av kunder, och växlingen saknar en mekanisk grind
- **Beror på:** VER-02, VER-03

### VER-07

**Kontraktstest mellan förhandsvisningens svar och backenden saknas** (saknas, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Varje sökväg och varje svarsfält som förhandsvisningen påhittar finns i backenden med samma namn och typ
- **Bevis för läget:** app/forhandsvisning/crm/svar/*.ts (13 filer, cirka 4 200 rader inklusive den ocommittade support.ts) och Forhandsvisning.tsx (1 623 rader, rutter som /v1/companies/... på rad 738-1433). Inget test läser dem (Grep i tests/ träffar bara test_inv_ui_001.py). docs/crm/openapi.json har 61 vägar och täcker bara crm_v1; snajp-support/tests/crm/test_openapi_fil.py jämför bara specifikationen med koden. `grep -rn response_model snajp-support/app/api/*.py` ger 0 i 55 filer; leads.py har 69 rutter utan svarsmodell. Mönstret för ett ruttkontrakt finns i tests/test_leads_ui_endpoints.py
- **Åtgärd:** Tre lager: 1) tests/test_crm_ui_rutter.py efter mönstret i test_leads_ui_endpoints.py: varje sökväg i lib/crm/**/*.ts och components/crm/app/**/*.tsx ska matcha en rutt i app.main. 2) För /api/crm/v1: validera förhandsvisningens CRM-svar mot schemana i docs/crm/openapi.json. 3) För /leads, /support, inställningar: spela in riktiga svar ur lokala stacken (VER-02) som facit och jämför nyckelmängderna med svar/*.ts i ett skript (scripts/crm_kontrakt.py) som fäller vid avvikelse
- **Risk om det missas:** Ett fältnamn som skiljer sig ger en tom eller trasig vy i produktion trots att förhandsvisningen ser rätt ut
- **Beror på:** VER-02

### VER-08

**Testplan per vy före växlingen saknas** (saknas, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Ett dokument i repot listar för varje vy vad som ska prövas, med utfall och datum, och är grinden för fas 6
- **Bevis för läget:** Inget dokument finns (docs/crm/ har ingen testplan; VAXLINGEN-TILL-MAIN.md som HANDOFF-2026-11-29.md:29 och 42 hänvisar till finns inte, `ls` fallerar och filen saknas i origin/crm). PLAN-MIGRERING.md:140 kräver att varje vy jämförs med sin gamla funktion för funktion, och :119 att varje flöde körs mot lokala stacken med kundisolering prövad
- **Åtgärd:** Skriv docs/crm/TESTPLAN-VAXLING.md med en rad per vy (21 sidor, paneler, dialoger) och kolumner: roller (plattformsadmin egen arbetsyta, plattformsadmin i kundbesök, kund, läsroll, kund utan tillägg och utgången provperiod), isolering (annan kunds id), webbgrind (Alunix/Umeå mot övrig kund: fälten finns eller saknas i svaret), sv och en, 1440 ljust och mörkt samt 390, förlopp kvar efter omladdning, skickande vägar under kundbesök, 0 svar 4xx/5xx och 0 konsolfel, funktionslistans rad-ID mot gamla vyn, utfall och datum
- **Risk om det missas:** Växlingen avgörs på känsla, och en tappad funktion syns först hos kund

### VER-09

**Funktionslistans läge är aldrig uppdaterat** (saknas, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Varje rad i MIGRERING-FUNKTIONSLISTA.md har rätt läge (byggd, verifierad, inte gjord med Antons ord), så att fas 5-grinden går att mäta
- **Bevis för läget:** Räkning av sista kolumnen i docs/crm/MIGRERING-FUNKTIONSLISTA.md: 1 306 rader 'inte gjord', fast fas 4 (alla tolv steg) och 5.1 är byggda enligt STATUS-MIGRERING.md:138-149 och 255. Grinden: PLAN-MIGRERING.md:136 ('funktionslistan har ingen rad som är inte gjord utan Antons ord')
- **Åtgärd:** För in läget per rad ur stegens commits och STATUS-anteckningar (rad-ID står i STATUS-tabellerna), och skriv ett skript som räknar lägena och fäller om en rad saknar läge eller skäl
- **Risk om det missas:** Det går inte att visa att inget tappats, och fas 5-grinden är omätbar

### VER-10

**Railway-miljön crm som testmiljö med egen Postgres och påhittad data** (väntar på Anton, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Miljön crm bär en hel stack (egen Postgres, api på grenen crm, crm-web) med enbart syntetisk data, så att CRM:et går att köra inloggat utan maskinens begränsningar
- **Bevis för läget:** HANDOFF-2026-11-28.md:281-284 ('För en hel stack i miljön krävs ... Det är inte gjort och väntar på Antons ord'); DEPLOY.md:581-600 (miljön da3dc201-..., bara crm-web och fyra variabler). scripts/railway_crm_miljo.py:119 sätter CRM_FORHANDSVISNING=1, och proxy.ts:22-27 skickar då hela /crm till förhandsvisningen. scripts/railway_migrate.py:107 tar bara --env main|development och :84-95 kräver att MIGRERA_PG_URL hör till miljön. scripts/railway_seed_dev.py är en spegling main till development med hårdkodat mål och kan inte användas
- **Åtgärd:** Efter Antons ja, utöka railway_crm_miljo.py (med --apply, körbart igen): 1) Postgres-tjänst med volym och pgvector (avbildningen pgvector/pgvector:pg16 om Railways mall saknar vector). 2) Tjänsten api på grenen crm. 3) Lägg 'crm' i railway_migrate.py --env och en migrera-tjänst i miljön, eller kör kedjan för hand. 4) Webbens variabler: DATABASE_URL (snajp_web), SNAJP_SUPPORT_URL, SNAJP_INTERNAL_API_KEY, SNAJP_MASTER_API_KEY (egen), SNAJP_KEY_<slug>, och ta bort CRM_FORHANDSVISNING. 5) Syntetisk seed över API:t (lokal_stack-seedens innehåll plus VER-03) med påhittade slugs, och WEBBBEDOMNING_SYNLIG satt till en syntetisk webbyrå. 6) Kontrollera att ingen variabel pekar på development eller main
- **Risk om det missas:** Den enda vägen att köra inloggat förblir maskinen, som har kraschat av minnesbrist; eller så frestas någon att testa mot development-spegeln
- **Beror på:** VER-11

### VER-11

**Modellnyckel och adminlösenord för en crm-miljö** (väntar på Anton, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** En crm-miljö med egen databas startar, vilket kräver Gemini via Vertex i EU med läsbart servicekonto, och ett eget adminlösenord
- **Bevis för läget:** snajp-support/app/config.py:819-820 (en databas som inte är loopback räknas som riktig kunddata), :900-910 (openai fäller uppstarten), deepseek fäller (CLAUDE.md, config.py:886-893), :950-960 (gemini utan läsbart servicekonto fäller). Adminlösenordet läses ur SNAJP_ADMIN_PASSWORD (scripts/lokal_stack.py:61-67)
- **Åtgärd:** Anton lägger GOOGLE_SERVICE_ACCOUNT_JSON (kreditprojektet) och SNAJP_ADMIN_PASSWORD på api-tjänsten i miljön crm via skillen api-key-setup; LLM_PROVIDER=gemini och en EU-region sätts av agenten
- **Risk om det missas:** api-tjänsten i crm-miljön dör vid uppstart, eller frestas någon kopiera nycklar från development

### VER-12

**Leadsflödets ändringar från CRM-grenen är inte körda mot riktig data** (delvis, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Sändspärren, ringlistorna och upptagna-regeln som nu läser CRM:ets spärrlista och bolag fungerar för alla kunder i ett riktigt Iris-flöde
- **Bevis för läget:** HANDOFF-2026-11-28.md:54 ('Inte kört mot leadsflödet med riktig data'); BESLUT.md 2026-11-27 punkt 3 (gäller varje kund). 359 enhetstester gröna enligt HANDOFF-2026-11-28.md:110
- **Åtgärd:** I lokala stacken: lägg CRM-bolag och spärrar för testkunden, kör en Iris-körning och ett utskick med sändspärren aktiv (inga riktiga mejl, SMTP mot en lokal mottagare) och kontrollera att spärrade adresser, domäner, nummer och organisationsnummer stoppas och att CRM-bolag räknas som upptagna
- **Risk om det missas:** Ett fel i sändspärren skickar mejl till spärrade mottagare eller stoppar alla utskick hos alla kunder
- **Beror på:** VER-02, VER-03

### VER-13

**Ändringen i app/globals.css är inte omkontrollerad mot dagens sidor** (saknas, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Tailwinds grundstilar i lagret tw-base ändrar inget på dagens sidor
- **Bevis för läget:** HANDOFF-2026-11-28.md:58 och 133 ('inte omkontrollerad mot dagens sidor efter 11-25'); commit e86d6675 (STATUS-MIGRERING.md:305)
- **Åtgärd:** Ta före- och efterbilder av dagens vyer (/dashboard, /settings, /admin och förhandsvisningarna under app/forhandsvisning/) på development och på grenen, i 1440 och 390, ljust och mörkt, med typsnitten laddade, och jämför bildpunkt för bildpunkt
- **Risk om det missas:** Knappar och kanter i dagens app ändras för alla kunder i samma release
- **Beror på:** VER-02

### VER-14

**Migration 168 låser prospects kort i produktion** (delvis, Sebbe eller agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Indexet prospects_kund_sparrad_idx byggs utan att blockera leadsflödets skrivningar på ett märkbart sätt
- **Bevis för läget:** STATUS-MIGRERING.md:58 ('utan concurrently: skrivningar låses kort medan det byggs'); db/migrations/20261127120000_168_crm_reklamsparr.sql
- **Åtgärd:** Mät antalet rader i prospects i main med en läsande fråga (av Anton eller med hans ja), och avgör: köra releasen utanför utskicksfönstret 08-17 vardagar, eller göra indexet till en egen migration med create index concurrently utanför transaktionen (kräver stöd i railway_migrate.py)
- **Risk om det missas:** Utskick och körningar hänger medan indexet byggs vid releasen

### VER-15

**Synk, webhooks och synkärendets mejl är inte prövade mot riktiga mottagare** (saknas, agent, prioritet: senare)

- **Vad som ska vara sant:** En synk från ett riktigt källsystem, en webhook till en riktig mottagare med signatur och omförsök, och mejlet om ett nytt synkärende fungerar
- **Bevis för läget:** HANDOFF-2026-11-28.md:125-129; STATUS-MIGRERING.md:67 och 69
- **Åtgärd:** Webhooks och ärendemejl: i lokala stacken mot en lokal mottagare (en liten HTTP-server som loggar och kontrollerar signaturen) och en lokal SMTP-fälla. Synken: efter Antons ja per testkonto (BES-12)
- **Risk om det missas:** Kundens integration faller första dagen, och Snajp får inget ärende om det
- **Beror på:** VER-02, BES-12

### VER-16

**Tillgänglighet och kapplöpningar är bara kodlästa** (saknas, Sebbe eller agent, prioritet: senare)

- **Vad som ska vara sant:** Skärmläsare, tangentbord och fördröjda svar (byte av post medan ett svar är på väg) är prövade
- **Bevis för läget:** HANDOFF-2026-11-28.md:130-132; STATUS-MIGRERING.md:207 och 223-224
- **Åtgärd:** Playwright med page.route och fördröjda svar för kapplöpningarna; en människa går igenom huvudflödena med NVDA och bara tangentbord
- **Risk om det missas:** Fel post sparas eller visas efter snabba byten, och vyerna går inte att använda utan mus
- **Beror på:** VER-02

### VER-17

**Serverns sektionsgrind i Inställningar är bara typkontrollerad** (saknas, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** /crm/installningar/<sektion> svarar 404 för en sektion rollen inte får se
- **Bevis för läget:** STATUS-MIGRERING.md:255; HANDOFF-2026-11-29.md:74
- **Åtgärd:** Ta med i testplanen (VER-08) och e2e (VER-06): varje sektion i varje roll
- **Risk om det missas:** En kund ser plattformssektioner som Instruktioner eller tvåstegsverifiering
- **Beror på:** VER-06

### VER-18

**Ocommittat arbete ligger bara på datorn** (delvis, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Allt arbete finns i commits på origin/crm, inget enbart i arbetskatalogen
- **Bevis för läget:** `git status --short` 2026-11-29: ändrade app/forhandsvisning/crm/Forhandsvisning.tsx, components/crm/app/installningar/InstallningarVy.tsx, lib/crm/installningar.ts; ospårade app/forhandsvisning/crm/svar/support.ts, components/crm/app/Stegguide.tsx, installningar/InkorgarSektion.tsx, KundtjanstSektion.tsx, installningar/inkorgar/, lib/crm/support.ts (omgång 2, steg 5.3). AGENTS.md är ändrad av next dev och ska aldrig committas (HANDOFF-2026-11-28.md:249)
- **Åtgärd:** Orkestratorn granskar omgång 2, committar med sökvägar (`git commit -F <fil> -- <filer>`) och pushar till crm. Skriv i HANDOFF-2026-11-29.md vad som var ocommittat om sessionen stannar
- **Risk om det missas:** Steg 5.3 försvinner om worktreet städas eller maskinen kraschar

### VER-19

**Statusdokumenten är inaktuella och ett hänvisat dokument saknas** (saknas, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** STATUS-MIGRERING.md och handoffen säger samma sak som commit-loggen, och VAXLINGEN-TILL-MAIN.md finns
- **Bevis för läget:** STATUS-MIGRERING.md:256 säger att 5.2 är 'inte påbörjat', men commits 6c543796 och e6ee0ba2 bygger 5.2 och HANDOFF-2026-11-29.md:28 säger 'pågår'. HANDOFF-2026-11-29.md:29 och 42 hänvisar till docs/crm/VAXLINGEN-TILL-MAIN.md, som inte finns. Statussidan (artifact) genereras av ett skript i en scratchpad som inte finns kvar (HANDOFF-2026-11-28.md:17)
- **Åtgärd:** Uppdatera 5.2 och 5.3 i STATUS-MIGRERING.md, skriv VAXLINGEN-TILL-MAIN.md ur den här kartläggningen och lägg statussidans generator i docs/crm/verktyg/
- **Risk om det missas:** Nästa agent gör om arbete eller hoppar över en punkt som tros vara klar

### VER-20

**Pariteten mot Twenty är inte kontrolläst** (delvis, agent, prioritet: senare)

- **Vad som ska vara sant:** Det är känt vilka Twenty-luckor som finns kvar vid växlingen och om någon av dem stoppar den
- **Bevis för läget:** docs/crm/PARITET.md:43 (3 665 rader: 135 verifierade, 78 byggda, 736 delvis, 2 319 inte gjorda, 397 avstår), :102-106 (kontroll av tolv områden inte gjord), :79-100 (de tio största luckorna)
- **Åtgärd:** Kontrolläs de återstående områdena när kvoten tillåter, och lägg frågan om vilka luckor som stoppar växlingen till Anton (BES-25)
- **Risk om det missas:** Kunder som väntar sig ett CRM saknar sparade vyer, import och export i gränssnittet

### BES-01

**När grenen crm slås ihop med development** (väntar på Anton, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Anton har sagt när och hur grenen (107 commits, migrationerna 160-168) går till development
- **Bevis för läget:** HANDOFF-2026-11-28.md:200 (§7 punkt 10); BESLUT.md 2026-11-29 ('INGEN push till development, ENDAST grenen'); PLAN-MIGRERING.md:57. `git rev-list --left-right --count origin/development...HEAD` = 0 107
- **Åtgärd:** Fråga Anton. Förslag (agentens, inte skrivet förut): först VER-02 till VER-05, sedan en PR crm mot development som Anton godkänner; migrera-tjänsten kör 160-168 mot development av sig själv (DEPLOY.md:122-140). /crm förblir bara för plattformsadmin efter sammanslagningen (app/crm/layout.tsx:50-52)
- **Risk om det missas:** Utan sammanslagning går CRM:et aldrig att pröva mot speglad data; med en för tidig sammanslagning körs oprövade migrationer mot spegeln
- **Beror på:** VER-04, VER-05

### BES-02

**När kunderna får det nya, och hur växlingen går till** (väntar på Anton, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Anton har bestämt tidpunkt, ordning och omfattning för fas 6: /crm öppet för kunder, omdirigeringarna, inloggningen, borttagning av gammal kod
- **Bevis för läget:** PLAN-MIGRERING.md:138-142; MIGRERING-FUNKTIONSLISTA.md:112-152 (tabellen över gamla adresser) och Oklarheter punkt 12; app/crm/layout.tsx:39-52 (notFound för alla utom plattformsadmin); lib/routes.ts:153 (adminOnly). HANDOFF-2026-11-28.md:161-162 och 175-180 (/login, /auth/reset, /onboarding rörs först i fas 6). Ingen beställning för fas 6 finns i docs/crm/bestallningar/
- **Åtgärd:** Agenten skriver en beställning för fas 6 (ui-steg-6.md) med raderna att ta bort i layout.tsx och routes.ts, omdirigeringarna i proxy.ts, sammanslagningen av delaMejl och forstaMening (lib/crm/iris/mejl.ts), och en separat ändring för borttagning av gammal kod. Anton avgör datum och om båda apparna ska leva sida vid sida en period
- **Risk om det missas:** Kunderna möter en halvfärdig växling, eller gamla länkar i mejl och bokmärken går sönder
- **Beror på:** VER-08, BES-03

### BES-03

**CRM:et som tillägg eller standard när det ersätter appen** (väntar på Anton, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Det är bestämt vad en kund utan tillägget och med utgången provperiod ser i det nya gränssnittet
- **Bevis för läget:** snajp-support/app/crm/tillgang.py:45-53 (tillägget eller provperioden; kund utan arbetsyta släpps igenom); lib/addons.ts:96-100 (crm dolt i kundens katalog); BESLUT.md 2026-11-26 ('Pris: CRM:et är ett tillägg, med fri tillgång under provperioden'); HANDOFF-2026-11-28.md:199 (§7 punkt 9). Inget förslag för växlingen står skrivet
- **Åtgärd:** Fråga Anton: ska Bolag, Personer, Affärer, Uppgifter, Synk och Spärrar vara dolda för kunder utan tillägget när skalet blir standard, och ska tillägget synas i kundens katalog? Agenten kontrollerar sedan att navigeringsregistret (lib/crm/navigering.ts) döljer posterna i stället för att visa helsidesläget
- **Risk om det missas:** Varje kund med utgången provperiod landar på 'tillägget saknas' i halva menyn

### BES-04

**Vem ser webbplatsbedömningen: roll eller arbetsyta (E1)** (väntar på Anton, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Grinden för webbplatsbedömningen följer ett beslut, inte bara koden
- **Bevis för läget:** snajp-support/app/leads/webbpool.py:93-117 (SYNLIGA är två slugs, ingen rollkontroll); CLAUDE.md ('BARA för plattformsadmin och kunderna Umeå Webdesign och Alunix'); HANDOFF-2026-11-28.md:194-195; MIGRERING-FUNKTIONSLISTA.md Oklarheter 1; underlag/app-99-luckor.md:450
- **Åtgärd:** Fråga Anton. Förslag i handoffen: det nya gränssnittet följer koden (visar bara det svaret bär, lib/crm/iris/webb.ts). Ska plattformsadmin se bedömningen som roll behövs en ändring i far_se
- **Risk om det missas:** Plattformsadmin ser inte bedömningen där han väntar sig, eller regel och kod glider isär

### BES-05

**webbpool.dolj släpper lan, signal_detalj och source_name** (väntar på Anton, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Kunder som inte får se bedömningen får inga fält som härleds ur den, i någon yta
- **Bevis för läget:** snajp-support/app/leads/webbpool.py:97 och 119-120 (DOLDA_FALT är bara webbrevision och webbniva); STATUS-MIGRERING.md:245; BESLUT.md 2026-11-29 ('Rättas i backenden')
- **Åtgärd:** Med Antons ja: lägg lan, signal_detalj och source_name='webbpool' i dolj, med ett test i snajp-support/tests/leads, i en egen commit (gäller dagens app också)
- **Risk om det missas:** Den hemliga bedömningen läcker till alla kunder i API-svaren, oavsett gränssnitt

### BES-06

**Driftdata i supportöversiktens svar (E3)** (väntar på Anton, Anton, prioritet: Support i demo, sist)

- **Vad som ska vara sant:** Fältet drift (körningar, tokens, cache, modell) skickas bara till plattformsadmin
- **Bevis för läget:** HANDOFF-2026-11-28.md:191-193; STATUS-MIGRERING.md:39-41 och 261 ('grindas i backenden först'); app/api/snajp-support/_lib.ts:224 (X-Snajp-Admin sätts bara i adminfallet); underlag/app-99-luckor.md:452
- **Åtgärd:** Fråga Anton. Förslag i handoffen: grinda i ändpunkten, vilket kräver att proxyn märker plattformsadmin även när kundens nyckel används. Ska göras före steg 5.7
- **Risk om det missas:** Kunder kan läsa Snajps driftsiffror i nätverksfliken

### BES-07

**Spärr i proxyn för skickande vägar under kundbesök** (väntar på Anton, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Ingen yta kan skicka ett riktigt mejl till en kunds lead medan plattformsadmin är i kundbesök
- **Bevis för läget:** STATUS-MIGRERING.md:244 ('Dagens app kan fortfarande skicka riktiga mejl under kundbesök'); BESLUT.md 2026-11-29, Öppet för Anton punkt 1 (förslag: spärr i app/api/snajp-support/_auth.ts)
- **Åtgärd:** Med Antons ja: spärra queue/*/approve, skicka-nu, schemalagg, konversationer/*/utkast/skicka, korningar/*/utkast/skicka*, listor/*/koa, kampanjer/*/skicka* i proxyn när sessionen är ett kundbesök, med test
- **Risk om det missas:** Ett test under kundbesök skickar ett riktigt mejl i kundens namn

### BES-08

**Skrivningar under kundbesök i CRM:et** (väntar på Anton, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Det är bestämt om plattformsadmin får ändra kundens riktiga data (Iris inställningar, flytt av lista, kundlista, CRM-poster) under kundbesök
- **Bevis för läget:** BESLUT.md 2026-11-29 agentens val 3 och Öppet punkt 3; BESLUT.md 2026-11-27 punkt 12 (CRM:et är läsläge under kundbesök); STATUS-MIGRERING.md:246
- **Åtgärd:** Fråga Anton: ska admin kunna ändra med en uttrycklig bekräftelse, och i så fall i vilka vyer? Ingen förslag står skrivet utöver dagens läsläge
- **Risk om det missas:** Supporten kan inte hjälpa en kund efter växlingen, där dagens app tillåter det

### BES-09

**Kortet Kundval i Iris inställningar** (väntar på Anton, Anton, prioritet: senare)

- **Vad som ska vara sant:** Det är bestämt om kortet (webbplatskrav och behovskrav, i dag satt med skript) står kvar för plattformsadmin
- **Bevis för läget:** BESLUT.md 2026-11-29, Öppet för Anton punkt 4; CLAUDE.md regel 22
- **Åtgärd:** Fråga Anton; ta bort kortet om svaret är nej
- **Risk om det missas:** En ny skrivväg för kundval i produktion som Anton inte beställt

### BES-10

**Pausa för en vilande körning** (väntar på Anton, Anton, prioritet: senare)

- **Vad som ska vara sant:** Det nya gränssnittets avvikelse från dagens app (Pausa visas inte för vilande körning) är bekräftad eller ändrad
- **Bevis för läget:** BESLUT.md 2026-11-27 (utkasten och körningarna) punkt 7; STATUS-MIGRERING.md:211-213; HANDOFF-2026-11-28.md:190
- **Åtgärd:** Fråga Anton; byggarens skäl står i STATUS (Återuppta väcker motorn utanför vilans takt)
- **Risk om det missas:** Kunder som pausar i dag hittar inte knappen efter växlingen

### BES-11

**Tre produktval i kundlistan och utfallen** (väntar på Anton, Anton, prioritet: senare)

- **Vad som ska vara sant:** Anton har bekräftat: vunnet Iris-lead för bolag märkt Ej aktuell döljs i kundlistan; Ej intresserad sätter inte Ej aktuell; samtalsutfallets kod (mote mot meeting_booked) på tidslinjen
- **Bevis för läget:** BESLUT.md 2026-11-27 (spärrar, uppgifter ...), stycket 'Väntar på Antons bekräftelse'; HANDOFF-2026-11-28.md:188-189; STATUS-MIGRERING.md:75
- **Åtgärd:** Fråga Anton; att göra API:ts kod enhetlig ändrar ett svar som integrationer läser och bör göras före första kundens integration
- **Risk om det missas:** Kundlistan och utfallen beter sig på ett sätt ingen beslutat, och API:t ändras efter att kunder byggt mot det

### BES-12

**Testkonton i källsystemen och synkprovet** (väntar på Anton, Anton, prioritet: senare)

- **Vad som ska vara sant:** Synken är prövad mot minst HubSpot och Pipedrive från riktiga testkonton
- **Bevis för läget:** BESLUT.md 2026-11-27 punkt 5 ('ja, men vänta till i morgon'); HANDOFF-2026-11-28.md:127 och 187 ('Inget konto skapas utan hans ja per konto'); STATUS-MIGRERING.md:87; SVENSK-STANDARD.md:316 (fältnamn för Upsales, Visma.net och Fortnox antagna)
- **Åtgärd:** Be Anton om ja per konto. Kontot skapas av Anton (lösenord och verifiering är hans), agenten kör synken mot crm-miljön eller lokala stacken, aldrig mot development
- **Risk om det missas:** Adaptrarna är skrivna efter dokumentation och kan fela mot verkliga svar
- **Beror på:** VER-02

### BES-13

**SCB-nyckeln och dess villkor** (väntar på Anton, Anton, prioritet: senare)

- **Vad som ska vara sant:** Det är avgjort om en personlig SCB-nyckel får användas i en tjänst åt flera kunder, och nyckeln ligger i main om svaret är ja
- **Bevis för läget:** BESLUT.md 2026-11-27 punkt 13; HANDOFF-2026-11-28.md:186; STATUS-MIGRERING.md:77 (utan SCB_API_NYCKEL svarar uppslagen 503); snajp-support/app/config.py:525-530
- **Åtgärd:** Anton läser SCB:s villkor och avgör; vid ja läggs nyckeln med api-key-setup. Vid nej: dölj rutan Hämta ur registret i stället för att visa 503
- **Risk om det missas:** Kunderna ser en funktion som alltid svarar att registret inte går att nå, eller Snajp bryter mot SCB:s villkor

### BES-14

**Demon, Lärande och Att göra i navigeringen, Assistent och Analys** (väntar på Anton, Anton, prioritet: senare)

- **Vad som ska vara sant:** Anton har avgjort demon (5.22, beställning 5.20 STOPP), Duo-demon, demobokningen, var Att göra och Lärande står, och Assistent- och Analysvyerna
- **Bevis för läget:** HANDOFF-2026-11-28.md:196; BESLUT.md 2026-11-28 agentens punkt 9; MIGRERING-FUNKTIONSLISTA.md Oklarheter 5, 6 och 10; STATUS-MIGRERING.md:276 och 292; HANDOFF-2026-11-29.md:57
- **Åtgärd:** Fråga Anton. Förslag i funktionslistan: Lärande under Arbetsyta, Analys som kort, Assistent utelämnas
- **Risk om det missas:** Steg 5.10, 5.11 och 5.20 kan inte byggas, och demon saknas efter växlingen

### BES-15

**Supportportalen support-webb** (väntar på Anton, Anton, prioritet: Support i demo, sist)

- **Vad som ska vara sant:** Det är avgjort om Överlämnade, Kanaler och Integrationer flyttar in i CRM:et och portalen läggs ner
- **Bevis för läget:** MIGRERING-FUNKTIONSLISTA.md Oklarheter 8; HANDOFF-2026-11-28.md:196; DEPLOY.md, raden support ('Står kvar tills Anton och Sebbe avgjort'); STATUS-MIGRERING.md:263
- **Åtgärd:** Fråga Anton och Sebbe; steg 5.4 och 5.9 bygger ytorna oavsett
- **Risk om det missas:** Två ytor för samma sak efter växlingen, eller en portal som stängs utan ersättning

### BES-16

**Team-vyn och kostnadsmodellen (E6, E7)** (väntar på Anton, Anton, prioritet: senare)

- **Vad som ska vara sant:** Inställningsskalet har en betydelse av 'vy' för Team, och översikt och adminlogg visar kostnad i en modell
- **Bevis för läget:** MIGRERING-FUNKTIONSLISTA.md Oklarheter 3 och 4; underlag/app-99-luckor.md:455-456
- **Åtgärd:** Fråga Anton; inget förslag står skrivet
- **Risk om det missas:** Team syns för fel roll, och kostnaden visas i kronor på ett ställe och dollar på ett annat

### BES-17

**Den gamla bokföringsytan och Kvitton** (väntar på Anton, Anton, prioritet: senare)

- **Vad som ska vara sant:** Det är avgjort om SIE4 och avstämning (KV-150 till KV-153) får en vy i /crm/kvitton
- **Bevis för läget:** MIGRERING-FUNKTIONSLISTA.md Oklarheter 7; STATUS-MIGRERING.md:267 (Kvitton vilande, bara plattformsadmin)
- **Åtgärd:** Fråga Anton
- **Risk om det missas:** En funktion tappas utan att någon beslutat det

### BES-18

**Pipelinen som tavla för Iris leads** (väntar på Anton, Anton, prioritet: senare)

- **Vad som ska vara sant:** Det är avgjort om /crm/iris/leads får en tavla som alternativ vy
- **Bevis för läget:** MIGRERING-FUNKTIONSLISTA.md Oklarheter 11
- **Åtgärd:** Fråga Anton; mönstret finns i AffarerVy
- **Risk om det missas:** Liten; ingen funktion tappas

### BES-19

**CRM-tabellerna i speglingen till development** (väntar på Anton, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Det är avgjort om crm_* speglas från main till development, så att CRM:et går att utvärdera med produktionens data efter växlingen
- **Bevis för läget:** BESLUT.md 2026-11-25 ('CRM-tabellerna speglas inte till development än'); SVENSK-STANDARD.md § 2.7 ('väntar på beslut'); scripts/railway_synk.py:118 (SYNK saknar crm-tabeller); scripts/railway_seed_dev.py:75-79 (den fulla speglingen för hand tar ALLA tabeller i public, alltså också crm_*); .github/workflows/spegla-dev.yml finns inte längre
- **Åtgärd:** Fråga Anton. Utan beslut: lägg crm_* i SYNK med regler per rad (som ss_*) och ge synk_las läsrätt i en ny migration (mönster: migration 122), eller uteslut dem uttryckligen också i den fulla speglingen så att de två vägarna säger samma sak
- **Risk om det missas:** Development-regeln (spegel av produktionen) gäller inte för CRM:et, och de två speglingsvägarna beter sig olika

### BES-20

**Juridiken före kunddata i CRM:et** (väntar på Anton, Anton, prioritet: senare)

- **Vad som ska vara sant:** Biträdesavtalet tar upp CRM:et och webhooks, registerförteckningen har en post för CRM:et, och juristfrågorna är besvarade
- **Bevis för läget:** docs/JURIDIK_ATGARDER.md:80 (punkt 22, 'Kanaler och CRM som kunden slår på saknas i PUB-avtalet'); BESLUT.md 2026-11-25 Öppet punkt 7; SVENSK-STANDARD.md § 2.7 (registerförteckning, logg per API-nyckel: föreslås) och § 5 (J1 till J9 till jurist); BESLUT.md 2026-11-25 (gränsen mot härlett verk av Twenty är inte prövad av jurist)
- **Åtgärd:** Anton tar texten till jurist; agenten skriver utkast till avtalsbilaga och registerpost ur SVENSK-STANDARD.md
- **Risk om det missas:** Kunders kundregister behandlas utan avtalsgrund när CRM:et öppnas

### BES-21

**Lagringstiden i CRM:et är beslutad men inte byggd** (saknas, agent, prioritet: senare)

- **Vad som ska vara sant:** Listan över personer utan händelse på 24 månader och raderingen när avtalet upphör finns i koden
- **Bevis för läget:** SVENSK-STANDARD.md § 2.7 ('beslutat, inte byggt ... Ingen kod hittad för listan eller raderingen vid avtalsslut'); BESLUT.md 2026-11-26 (agentens val om lagringstid)
- **Åtgärd:** Bygg listan och raderingen vid avtalsslut i snajp-support/app/crm/ med tester och en ruta i Inställningar, Dataskydd (steg 5.5)
- **Risk om det missas:** Kundregistret sparas utan gräns efter avtalsslut

### BES-22

**Demolänkens data grindas i backenden** (saknas, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** /leads/demobesok och klick och besök per erbjudande i /leads/erbjudanden svarar bara plattformsadmin
- **Bevis för läget:** HANDOFF-2026-11-29.md:69-71; STATUS-MIGRERING.md:291; BESLUT.md 2026-11-29 (Anton: 'ENDAST synligt från Admin-översikten')
- **Åtgärd:** Grinda ändpunkterna på plattformsadmin (kräver samma proxymärkning som BES-06), med test
- **Risk om det missas:** Kunder kan läsa demobesöken i nätverksfliken trots Antons beslut
- **Beror på:** BES-06

### BES-23

**Anton har inte sett de nya ytorna** (väntar på Anton, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Anton har godkänt varje ny yta i bild före växlingen
- **Bevis för läget:** HANDOFF-2026-11-28.md:197-198 (tavlan, historikens skrivyta, Filer, Spärrar, Uppgifter, stegdialogen, registret, allt i fas 4); STATUS-MIGRERING.md:181-182; DESIGN-CRM.md (version 2 är det enda godkända)
- **Åtgärd:** Lägg en genomgångslista med adresser i förhandsvisningen på Railway per vy och be Anton om dom; skriv domarna i BESLUT.md
- **Risk om det missas:** Ytor släpps till kunder som Anton underkänner efteråt

### BES-24

**Texter och små avvikelser som väntar på dom** (väntar på Anton, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Kontakt och Dataskydd i arbetsytemenyn, 'Skicka 0 mejl' på testytan, Arbetsytemenyns Inställningar som pekar på /settings, och uppföljningarnas förlopp i localStorage är bedömda
- **Bevis för läget:** STATUS-MIGRERING.md:203-205 och 217-219; HANDOFF-2026-11-28.md:212-220
- **Åtgärd:** Ta med i genomgången i BES-23
- **Risk om det missas:** Små fel i kundens första möte med det nya gränssnittet
- **Beror på:** BES-23

### BES-25

**Vilka luckor mot Twenty stoppar växlingen** (väntar på Anton, Anton, prioritet: senare)

- **Vad som ska vara sant:** Det är avgjort om sparade vyer, postsida, import och export i gränssnittet, egna fält med flera måste finnas före växlingen
- **Bevis för läget:** docs/crm/PARITET.md:79-100; HANDOFF-2026-11-28.md:167-173 ('Ingen av dem har en beställning')
- **Åtgärd:** Fråga Anton; växlingens grind i planen är funktionslistan över dagens app (PLAN-MIGRERING.md:136), inte pariteten
- **Risk om det missas:** Växlingen dras ut för saker kunderna inte har i dag, eller släpps utan saker Anton räknar med

### BES-26

**Svensk standard: de tio frågorna är besvarade** (klart, agent, prioritet: senare)

- **Vad som ska vara sant:** De tio frågorna i SVENSK-STANDARD.md § 4 har svar
- **Bevis för läget:** SVENSK-STANDARD.md:225-285 (tio frågor med förslag); BESLUT.md 2026-11-27, Antons ja till sexton förslag, punkterna 7 till 16 motsvarar frågorna 1 till 10. Kvar: 'pågående' och 'Uppskjuten' väntar (punkt 15 och 16), SEK-format i hela ytan inte gjort (STATUS-MIGRERING.md:76)
- **Åtgärd:** Inget beslut kvar; bygg SEK-formatet i hela ytan före växlingen
- **Risk om det missas:** Liten

### KUND-01

**Kundernas data finns redan i samma databas** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Iris, utkast, konversationer, samtal, support och inställningar behöver ingen dataflytt: det nya gränssnittet läser samma ändpunkter
- **Bevis för läget:** PLAN-MIGRERING.md:52-54 ('En backend, ett API'); BESLUT.md 2026-11-27 (resten av appen) punkt 3; HANDOFF-2026-11-28.md:45-47 (samma ändpunkter genom samma proxy). CRM-tabellerna 160-168 är nya och tomma vid releasen
- **Åtgärd:** Inget att flytta för dagens funktioner. Säg i kundinformationen att Bolag och Personer är tomma tills kunden synkar eller laddar upp
- **Risk om det missas:** Kunder tror att deras kunder försvunnit när CRM-delen är tom

### KUND-02

**Befintliga kundlistor (kalla='crm') flyttas inte in i CRM:ets bolag** (väntar på Anton, Anton, prioritet: senare)

- **Vad som ska vara sant:** Kundens uppladdade kundbas och CRM:ets bolag är ett register, eller medvetet två
- **Bevis för läget:** MIGRERING-FUNKTIONSLISTA.md Oklarheter 9; BESLUT.md 2026-11-25 Öppet punkt 1; BESLUT.md 2026-11-26 ('hålls isär nu ... samlad kundlista senare'); components/crm/app/iris/ListorVy.tsx:98 (Befintliga kunder visar kalla=crm); inget skript flyttar listan (grep i scripts/ träffar bara omklassa_listspar.py:184, som läser den)
- **Åtgärd:** Fråga Anton. Vid ja: skriv scripts/crm_flytta_kundlista.py (torrkörning först, per kund, idempotent, matchning på organisationsnummer som synken gör) och kör det mot development först
- **Risk om det missas:** Två register för samma kunder, och Iris utesluter mot båda utan att kunden ser varför
- **Beror på:** BES-01

### KUND-03

**HubSpot och Pipedrive: dagens synk ut och CRM:ets synk in** (saknas, Anton, prioritet: senare)

- **Vad som ska vara sant:** Kunder med HubSpot eller Pipedrive vet vad som händer med dagens envägssynk ut, och hur de matar CRM:et
- **Bevis för läget:** snajp-support/app/leads/crm_synk.py:1-10 (dagens envägssynk UT, nyckeln krypterad i integrationen); BESLUT.md 2026-11-25 ('Synken är ett anrop kunden gör ... ingen nyckel till kundens system i Snajps databas'); nycklar med omfång (snajp-support/app/api/deps.py, migration 160). Vilka kunder som har en HubSpot- eller Pipedrive-integration i dag går inte att läsa utan databasen
- **Åtgärd:** Anton eller Sebbe listar kunderna med integration (läsande fråga mot main med hans ja). Agenten skriver en kort guide per källsystem (vem anropar /api/crm/v1/sync, vilken nyckel, var den skapas i /crm/utvecklare) i docs/crm/API.md
- **Risk om det missas:** Kunder förväntar sig att deras HubSpot dyker upp i CRM:et av sig själv

### KUND-04

**Buddy: avtalsdatum och källsystem** (väntar på Anton, Anton, prioritet: senare)

- **Vad som ska vara sant:** Buddy har registrerat biträdesavtal, ett känt källsystem och ett prov mot testkonto innan synken slås på
- **Bevis för läget:** BESLUT.md 2026-11-26 ('Buddy har inget avtalsdatum än. Synken körs mot ett testkonto'); BESLUT.md 2026-11-25 Öppet punkt 7 (avtalsgrinden stoppar Buddys skrivningar); snajp-support/app/api/crm_v1.py:110-114 (403 agreement_missing); SVENSK-STANDARD.md:271 ('Buddys system är inte känt'); STATUS-MIGRERING.md:88
- **Åtgärd:** Anton registrerar avtalsdatum när avtalet finns och tar reda på Buddys system; agenten provar adaptern mot ett testkonto (BES-12)
- **Risk om det missas:** Den kund CRM:et byggdes för kan inte skriva något, eller synkar fel fält
- **Beror på:** BES-12, BES-20

### KUND-05

**Tillägget per kund vid växlingen** (okänt, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Varje befintlig kund har det tillägg eller den provperiod Anton bestämt
- **Bevis för läget:** STATUS-MIGRERING.md:121-125 (också plattformsadmin möter 'tillägget saknas' där provperioden är slut; slås på under Admin, kunden, Tillägg); tillgang.py:45-53. Kundernas provperioder och tillägg går inte att läsa utan databasen
- **Åtgärd:** Efter BES-03: lista kunderna och deras trial_slut och addons (läsande fråga, Antons ja), och slå på tillägget där han säger till
- **Risk om det missas:** Kunder möter en spärrad CRM-del dag ett
- **Beror på:** BES-03

### KUND-06

**Information till kunderna** (saknas, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Kunderna får veta vad som ändras, när, att gamla adresser leder om, och var de hittar sina funktioner, på svenska och engelska
- **Bevis för läget:** Ingen träff på kundinformation eller meddelande om växlingen i docs/crm/*.md eller docs/BESLUT.md (grep). PLAN-MIGRERING.md:141 ('Anton avgör när kunderna får det nya')
- **Åtgärd:** Agenten skriver ett utkast (mejl och en rad i appen, sv och en) ur funktionslistans adresstabell; Anton godkänner text och tidpunkt. Inget skickas utan hans ja
- **Risk om det missas:** Kunder tror att appen gått sönder och hör av sig till supporten
- **Beror på:** BES-02

### KUND-07

**Testkonton för verifieringen** (delvis, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Det finns syntetiska konton i varje roll för lokala stacken och crm-miljön, och inga testkonton skapas i development eller main för CRM-provet
- **Bevis för läget:** scripts/lokal_stack.py:61-67 och 252-318 (admin och en vanlig kund kopplad till livrustning); tests/e2e/testkund.ts; scripts/qa_radera_konto.py (städning i development). Ingen läsroll och ingen andra kund för isoleringsprov i lokala stacken; inget konto alls i crm-miljön
- **Åtgärd:** Lägg läsroll och en andra kund i VER-03:s seedskript; samma skript används i crm-miljön
- **Risk om det missas:** Isolering och läsroll prövas inte, eller prövas mot spegelns riktiga kunder
- **Beror på:** VER-03

### KUND-08

**Antons ordning för grenen, development och kunderna** (klart, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Ordningen Anton sagt är skriven och följs: bara grenen crm pushas, development och main bara på hans ord, kunderna ser inget förrän han säger till
- **Bevis för läget:** BESLUT.md 2026-11-29 ('INGEN push till development, ENDAST grenen'); PLAN-MIGRERING.md:57 ('Inget pushas och inget går till development utan Antons ord, fas för fas'), :140-142 ('Båda apparna körs sida vid sida ... Anton avgör när kunderna får det nya. Gamla adresser leder om. Gammal kod tas bort först efter hans ord, i en egen ändring'); BESLUT.md 2026-11-26 ('Kunderna ser inte länken till CRM:et än'); CLAUDE.md (release = PR development till main som Anton mergar)
- **Åtgärd:** Följ ordningen; varje steg mot development eller main kräver Antons uttryckliga ord
- **Risk om det missas:** Ett halvfärdigt gränssnitt når kunder eller spegeln utan beslut

#### Det läsaren inte kunde avgöra

- Om Railways standardmall för Postgres har pgvector: main och development har extensionen (migration 002 kräver den), men hur den kom dit står inte i repot. För crm-miljön föreslås därför avbildningen pgvector/pgvector:pg16.
- Om Docker Desktops daemon startar på maskinen: CLI:t finns, men att starta Docker räknas som att starta en server och gjordes inte.
- Vilka kunder som finns i main, deras provperioder, tillägg, avtalsdatum och HubSpot- eller Pipedrive-integrationer går inte att läsa utan databasen. Uppgiften förbjöd att röra någon databas.
- Hur stor tabellen prospects är i main, och därmed hur länge migration 168 låser den, är okänt av samma skäl.
- Om primärknappen (bläck eller ockra, BESLUT 2026-11-25 Öppet punkt 1) räknas som avgjord: version 2 är låst med bläck, men frågan besvaras inte uttryckligen någonstans.
- Om spegla-dev.yml (den nattliga fulla speglingen) ersatts helt av railway_synk.py: filen finns inte längre i .github/workflows/, men railway_seed_dev.py finns kvar och tar alla tabeller i public. Vilken väg som gäller för crm-tabellerna efter release är därför oklart.
- Pytest och den avgränsade typkontrollen kördes inte (bara läsning var tillåten). Talen för gröna tester (359 CRM, 830 invarianter) är dokumentens, inte omkörda.
- Omgång 2 (steg 5.2 och 5.3) pågick under kartläggningen. Läget för 5.3 bygger på git status, inte på en läst rapport.

## Backend och databas

| Id | Punkt | Prioritet | Läge | Vem | Beror på |
|---|---|---|---|---|---|
| [DB-01](#db-01) | Nio CRM-migrationer på grenen, 160 till 168 | Leads skarpt | delvis | Anton | REL-01, REL-02 |
| [DB-02](#db-02) | Nummerserien krockar inte med development | Leads skarpt | delvis | agent | - |
| [DB-03](#db-03) | Ordningen mot main: först 153 och 156 till 159, sedan 160 till 168 | Leads skarpt | delvis | Anton | REL-02 |
| [DB-04](#db-04) | Migrationerna är additiva och omkörbara | Leads skarpt | klart | agent | - |
| [DB-05](#db-05) | Migration 168 låser prospects medan indexet byggs | Leads skarpt | delvis | Anton | REL-02 |
| [DB-06](#db-06) | Radskydd och rättigheter på de nya tabellerna | Leads skarpt | delvis | agent | TEST-02 |
| [DB-07](#db-07) | asyncpg-vägen (typade parametrar) är inte prövad | Leads skarpt | saknas | agent | TEST-02 |
| [DB-08](#db-08) | Så kör migrera.yml och Railways tjänster migrationerna | Leads skarpt | klart | agent | - |
| [DB-09](#db-09) | Koden tål att schemat ligger efter | Leads skarpt | klart | agent | - |
| [DB-10](#db-10) | CRM-tabellerna speglas inte till development | Leads skarpt | väntar på Anton | Anton | - |
| [DB-11](#db-11) | Bilagor som bytea i main-databasen | senare | okänt | Anton | - |
| [DB-12](#db-12) | Lagringstid för händelseloggen, idempotensen och CRM-data | senare | väntar på Anton | Anton | - |
| [DB-13](#db-13) | Rättighetsskriptet (GDPR) täcker CRM-tabellerna | senare | delvis | agent | - |
| [JOB-01](#job-01) | Webhookjobbet startar alltid med backenden | Leads skarpt | delvis | agent | - |
| [JOB-02](#job-02) | Städjobbet tömmer papperskorgarna (CRM_STADJOBB) | senare | klart | agent | DB-07 |
| [JOB-03](#job-03) | Synkens fel blir plattformsärenden (CRM_SUPPORTARENDEN) | senare | delvis | Sebbe eller agent | DB-03 |
| [JOB-04](#job-04) | Inget synkjobb: synken är kundens anrop | senare | klart | Anton | - |
| [JOB-05](#job-05) | Leadsflödets sändspärr och ringlistor läser CRM:et | Leads skarpt | delvis | Sebbe eller agent | DB-07 |
| [ENV-01](#env-01) | SCB_API_NYCKEL saknas | senare | väntar på Anton | Anton | - |
| [ENV-02](#env-02) | CRM_STADJOBB och CRM_SUPPORTARENDEN behöver inte sättas | Leads skarpt | klart | agent | - |
| [ENV-03](#env-03) | INTEGRATION_NYCKEL krävs för webhook-hemligheterna | Leads skarpt | klart | agent | - |
| [ENV-04](#env-04) | CRM_FORHANDSVISNING får aldrig sättas i main eller development | Leads skarpt | delvis | agent | - |
| [ENV-05](#env-05) | Baslinjen över Railways variabler är tio dagar gammal | Leads skarpt | okänt | agent | - |
| [ENV-06](#env-06) | Nytt Python-beroende: python-multipart | Leads skarpt | klart | agent | TEST-02 |
| [GRIND-01](#grind-01) | Tillägget Snajp CRM som grind (app/crm/tillgang.py) | Leads skarpt | klart | agent | - |
| [GRIND-02](#grind-02) | Så slås tillägget på per kund | Leads skarpt | väntar på Anton | Anton | REL-02 |
| [GRIND-03](#grind-03) | Bara plattformsadmin är en regel i gränssnittet, inte i backenden | Leads skarpt | delvis | Anton | - |
| [GRIND-04](#grind-04) | Avtalsgrinden stoppar CRM-skrivningar utan registrerat PUB-avtal | senare | väntar på Anton | Anton | - |
| [GRIND-05](#grind-05) | Nycklar med omfång, master-vägen och anropstaket | senare | klart | agent | - |
| [TEST-01](#test-01) | Backendtesterna i snajp-support/tests/crm | Leads skarpt | delvis | agent | TEST-02 |
| [TEST-02](#test-02) | CI har aldrig körts för grenen, och databastestet för CRM-lagret saknas därför | Leads skarpt | saknas | agent | - |
| [TEST-03](#test-03) | Omkörningen av migrationerna prövas inte i CI | Leads skarpt | delvis | agent | - |
| [TEST-04](#test-04) | Testet för tilläggskatalogen körs inte i CI | Leads skarpt | delvis | agent | - |
| [TEST-05](#test-05) | Invarianterna är inte omkörda efter de senaste commitarna | Leads skarpt | okänt | agent | TEST-02 |
| [REL-01](#rel-01) | Sammanslagningen crm → development | Leads skarpt | väntar på Anton | Anton | TEST-02 |
| [REL-02](#rel-02) | Release-PR:en development → main | Leads skarpt | väntar på Anton | Anton | REL-01, DB-05, GRIND-03, GRIND-04 |
| [REL-03](#rel-03) | Inget flöde är kört inloggat mot en riktig backend | Leads skarpt | saknas | Anton | - |

### DB-01

**Nio CRM-migrationer på grenen, 160 till 168** (delvis, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Alla CRM-tabeller och kolumner finns i main innan, eller samtidigt som, CRM-koden körs där.
- **Bevis för läget:** `git diff --name-only origin/development...HEAD -- db/migrations` ger nio filer: 20261126090000_160_crm_grund, 20261126100000_161_crm_beslut, 20261126110000_162_crm_handelser_webhooks, 20261126120000_163_crm_supportrapport, 20261126130000_164_crm_affarer_uppgifter, 20261127090000_165_crm_kalla_forlustorsak, 20261127100000_166_crm_sparrar, 20261127110000_167_crm_registerstatus och 20261127120000_168_crm_reklamsparr. HEAD är 71d53e9b, lika med origin/crm. (Under läsningen flyttade huvudsessionen HEAD från e6ee0ba2 till 71d53e9b, och den committen ändrade bara dokument.) Ingen av de nio är körd mot någon Railway-databas (STATUS-MIGRERING.md:58, HANDOFF §5 punkt 2).
- **Åtgärd:** Ingen kodändring behövs. De nio körs mot development när grenen slås ihop med development (se REL-01), och mot main när release-PR:en mergas (se REL-02).
- **Risk om det missas:** Nycklar med omfång, CRM-rutterna och sändspärrens CRM-läsning saknar sina tabeller. Koden tål det (se DB-10), men CRM:et fungerar då inte alls.
- **Beror på:** REL-01, REL-02

### DB-02

**Nummerserien krockar inte med development** (delvis, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Inget nummer och ingen tidsstämpel i db/migrations krockar mellan grenen och development, eller med någon annan gren på GitHub.
- **Bevis för läget:** `git merge-base HEAD origin/development` ger c42a00e1, samma commit som origin/development. `git rev-list --left-right --count origin/development...HEAD` ger 0 och 107, alltså 0 commits efter development. Development slutar på 20261125140000_159_kb_exempel_rensas. En sökning efter migrationer med nummer 154 till 179 på alla remote-grenar (`git ls-tree` per gren) hittar bara developments 156 till 159. `git merge-tree --write-tree origin/development HEAD` går igenom utan konflikt. Nummer 154 och 155 saknas helt, vilket inte gör något eftersom ordningen följer filnamnet. Skälet till numret 160: docs/BESLUT.md:548.
- **Åtgärd:** Kör om kontrollen före sammanslagningen: `git fetch origin && git ls-tree --name-only origin/development db/migrations/ | tail -5`. Har development fått en ny migration, slå ihop development IN i grenen (aldrig rebase) och kontrollera att CRM-filernas tidsstämplar fortfarande sorterar efter den. Byt aldrig namn på en migration som redan körts någonstans: liggarens nyckel är filnamnet utan .sql (scripts/railway_migrate.py:98-101, 146-171).
- **Risk om det missas:** En migration som byter namn efter körning körs en gång till. Ett nummer som delas av två filer gör loggarna förvirrande, men ordningen styrs av tidsstämpeln.
- **2026-11-29, agent:** Numret 160 krockar nu: development har 20261129120000_160_uppfoljningens_stopp.sql (kostnadsläckans fix, 5e67d19a, PR 116) och grenen 20261126090000_160_crm_grund.sql. Tidsstämplarna krockar inte, och kedjan (scripts/railway_migrate.py) kör per filnamn i tidsstämpelordning och hoppar över det som körts, så båda ordningarna fungerar. Filen döps inte om: den är körd i development och liggaren nycklar på filnamnet.

### DB-03

**Ordningen mot main: först 153 och 156 till 159, sedan 160 till 168** (delvis, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Main kör de migrationer development redan bär (153, 156, 157, 158, 159) och därefter CRM:ets 160 till 168, i filnamnsordning.
- **Bevis för läget:** `git ls-tree origin/main db/migrations/` slutar på 20261123110000_152_import_avtalsslut_extra. `git diff --name-only origin/main...origin/development -- db/migrations` ger 153 och 156 till 159. Development körde dem 2026-11-26 07:52 (gh run 45778548538: `+ 20261125100000_153_kb_kategori_salj` till `+ 20261125140000_159_kb_exempel_rensas`). Körordningen är `sorted(MIGRATIONS.glob("*.sql"))` (railway_migrate.py:100), och varje migration körs i en egen transaktion. Inbördes beroenden: 161, 163 och 165 kräver 160 och 164. 166 kräver 160 och 162 (den byter crm_handelser_typ_check). 168 kräver 160 och prospects. Koden i supportrapport.py kräver tabellen plattformsarenden ur 156, som inte finns i main.
- **Åtgärd:** Inget att ändra. Release-PR:ens kontroll `releasens migrationer` (migrera.yml:143-200) listar vad main kommer att få. Kontrollera att listan är 153, 156 till 159 och 160 till 168, och inget annat.
- **Risk om det missas:** Släpps CRM-koden utan 156 skapas inga plattformsärenden. Felet fångas och loggas (supportrapport.py:318-321) men går inte att se utifrån.
- **Beror på:** REL-02

### DB-04

**Migrationerna är additiva och omkörbara** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Varje migration går att köra igen utan fel och tar inte bort något som dagens app använder.
- **Bevis för läget:** Lästa en och en. De använder `create table if not exists`, `create index if not exists`, `add column if not exists`, `drop constraint if exists` följt av `add constraint`, och `drop policy if exists` följt av `create policy`. Tre villkor byts ut, och alla tre vidgas: 161 byter workspaces_addons_check till listan från 060_leadlists.sql:28-37 plus 'crm', 165 lägger 'ej_aktuell' till crm_bolag_relation_check och 166 lägger 'havd' till crm_handelser_typ_check. Befintliga rader i workspaces bär bara de sju gamla värdena, så omvalideringen går igenom. 160 lägger `omfang text[] not null default '{*}'` på ss_api_keys, vilket ger befintliga nycklar full åtkomst som förut. Omkörningen är prövad två gånger per migration mot PGlite (165 till 168) och mot en lokal Postgres 17 (160 till 164) (STATUS-MIGRERING.md:58).
- **Åtgärd:** Ingen åtgärd.
- **Risk om det missas:** Ingen känd risk.

### DB-05

**Migration 168 låser prospects medan indexet byggs** (delvis, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Indexet prospects_kund_sparrad_idx byggs i main utan att leadsflödet märker det.
- **Bevis för läget:** 20261127120000_168_crm_reklamsparr.sql bygger `create index if not exists prospects_kund_sparrad_idx on public.prospects (tenant_id) where status = 'suppressed'` utan `concurrently`, inne i transaktionen som railway_migrate.py öppnar. Skrivningar till prospects väntar medan indexet byggs (STATUS-MIGRERING.md:58). Hur stor prospects är i main framgår inte av repot.
- **Åtgärd:** Anton väljer en tid med lite trafik för release-mergen, till exempel inte medan en Iris-körning pågår. Vill han veta hur lång låsningen blir kan han själv läsa antalet rader i prospects i main (`select count(*) from prospects`); agenten rör inte main-databasen.
- **Risk om det missas:** Körningar och utskick som skriver till prospects väntar tills indexet är byggt. Med en stor tabell kan det bli sekunder eller mer.
- **Beror på:** REL-02

### DB-06

**Radskydd och rättigheter på de nya tabellerna** (delvis, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Varje CRM-tabell har radskydd per kund och rätta rättigheter för snajp_app. Varken snajp_web eller en oskopad anslutning ser en annan kunds rader.
- **Bevis för läget:** 160, 162, 164 och 166 slår på och tvingar radskyddet (`enable` och `force row level security`), sätter policyn tenant_isolation på `nullif(current_setting('app.tenant_id', true), '')::uuid` och ger snajp_app select, insert, update och delete om rollen finns. snajp_web får breda rättigheter genom default privileges (030_snajp_web_role.sql), men policyn håller ute den eftersom webben sätter app.user_id och inte app.tenant_id. crm_handelser har `id bigint generated always as identity` (162), och ingen migration ger snajp_app rätt på sekvensen (019 gör det för en serial-kolumn). tests/db/test_crm_lagring.py kör som snajp_app (`set local role snajp_app`, rad 93) och har testet test_rls_en_kund_nar_aldrig_en_annans_rader (rad 235). Det har aldrig körts i CI.
- **Åtgärd:** Låt CI-steget med databastesterna gå (se TEST-02). Faller en insert i crm_handelser på `permission denied for sequence`: lägg en ny migration med `grant usage, select on sequence public.crm_handelser_id_seq to snajp_app` i samma do-block-form.
- **Risk om det missas:** Varje skrivning i CRM:et loggar en händelse. Om den insertn fäller, faller alla CRM-skrivningar i drift.
- **Beror på:** TEST-02
- **2026-11-29, agent:** Verify har körts för CRM-koden i PR 115 (crm-sebbe -> crm, körning 46307837620 på 155d3c2e): allt grönt utom två tester i tests/db/test_crm_lagring.py, som föll i sin egen uppsättning (arbetsytan lades in utan name, obligatorisk i den riktiga kedjan). Migrationskedjan 000 till 169 restes från noll, de övriga 29 testerna i CRM-lagret gick med asyncpg som snajp_app, och de sju Windows-röda testerna är gröna på Linux. Testerna är rättade; nästa körning visar om de går hela vägen.

### DB-07

**asyncpg-vägen (typade parametrar) är inte prövad** (saknas, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Varje CRM-fråga går igenom asyncpg mot Postgres 17 med rätt typer på parametrarna (`$1::text::uuid`, `::text[]`, `::uuid[]`, `::jsonb`, bytea).
- **Bevis för läget:** STATUS-MIGRERING.md:59: "Hur asyncpg tolkar parametrarna är bara prövat i ett CI-jobb som inte körts". HANDOFF §9: asyncpg hänger sig mot PGlite, så testerna gick genom ett skal runt psycopg2 (docs/crm/verktyg/kor_dbtest.py), och "asyncpgs egen typhärledning ... prövas först mot en riktig Postgres". Frågorna byggs dynamiskt i snajp-support/app/crm/lagring.py:398-441 (`_valj`, `_plats`, `_varde`).
- **Åtgärd:** Kör CI-jobbet Verify för grenen (se TEST-02). Ett alternativ är att köra `python scripts/lokal_stack.py --apply` med Docker, och sedan `DATABASE_URL=... pytest tests/db/test_crm_lagring.py` i snajp-support, men det kräver disk och minne som maskinen inte har i dag.
- **Risk om det missas:** Ett typfel i drift fäller CRM-rutterna med 500. Det fäller också leadsflödets sändspärr, som läser spärrlistan i varje utskick (se JOB-05).
- **Beror på:** TEST-02
- **2026-11-29, agent:** Verify har körts för CRM-koden i PR 115 (crm-sebbe -> crm, körning 46307837620 på 155d3c2e): allt grönt utom två tester i tests/db/test_crm_lagring.py, som föll i sin egen uppsättning (arbetsytan lades in utan name, obligatorisk i den riktiga kedjan). Migrationskedjan 000 till 169 restes från noll, de övriga 29 testerna i CRM-lagret gick med asyncpg som snajp_app, och de sju Windows-röda testerna är gröna på Linux. Testerna är rättade; nästa körning visar om de går hela vägen.

### DB-08

**Så kör migrera.yml och Railways tjänster migrationerna** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Migrationerna körs av sig själva mot development vid sammanslagningen och mot main vid releasen, och det syns om de lyckades.
- **Bevis för läget:** .github/workflows/migrera.yml:34-41 startar vid push till development eller main när db/migrations/** eller railway/000_auth_compat.sql ändrats. Rad 63-125: torrkörning, sedan `--apply`, sedan en kontroll att inget väntar. Rad 143-200: på en PR mot main fäller den om development har okörda migrationer och listar vad main kommer att få. Railway har dessutom tjänsterna `migrera` (development) och `migrera-main` (main), som kör samma kedja vid deploy (DEPLOY.md:90-117). MIGRERA_APPLY=1 i båda: development sedan 2026-11-19 och main sedan 2026-11-23 (docs/compliance/synkflytt-runbook.md:25). De två vägarna delar ett rådgivande lås (railway_migrate.py:121-124). GitHub Actions går igen: senaste lyckade migrera-körning var development 2026-11-26 (`gh run list --workflow migrera.yml`).
- **Åtgärd:** Efter varje push: `gh run list --workflow migrera.yml --limit 3`, sedan `gh run view <id> --log | grep -E '  [+!] '`. Rader med `+ 20261126090000_160_crm_grund` till `+ 20261127120000_168_crm_reklamsparr` ska finnas, och ingen rad med `!`. Railways tjänstlogg är den andra källan (`railway logs --service migrera-main --environment main`, bara läsning).
- **Risk om det missas:** En migration som fäller stoppar kedjan, och ingen ser det om ingen läser jobbet.

### DB-09

**Koden tål att schemat ligger efter** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Under minuterna mellan deploy och migration fäller CRM-koden inte dagens flöden.
- **Bevis för läget:** lagring.py:177-178 `_saknar_tabell` fångar sqlstate 42P01 och 42703. `_valj` svarar med en tom lista när tabellen saknas (rad 434-440). SENA_KOLUMNER (rad 186-190) skriver utan kolumnerna från 165, 167 och 168 om de saknas. Nyckeluppslaget använder `select k.*` (storage/postgres.py:4669), så det fäller inte när omfang saknas. deps.py läser `record.get("omfang") or ["*"]`. sparrade_varden fångar en saknad tabell (lagring.py:776-783).
- **Åtgärd:** Ingen åtgärd. När 165, 167 och 168 har gått i main ska raderna i SENA_KOLUMNER strykas, som kommentaren på rad 185 säger.
- **Risk om det missas:** Ingen, så länge felet är en saknad tabell eller kolumn. Andra fel (typer, rättigheter) går upp: se DB-06 och DB-07.

### DB-10

**CRM-tabellerna speglas inte till development** (väntar på Anton, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Det är bestämt om development ska vara en spegel av produktionens CRM-data, eller ha sina egna CRM-poster.
- **Bevis för läget:** Kommentaren i migration 160 ("Tabellerna speglas INTE till development än"), och docs/BESLUT.md:729. scripts/railway_synk.py:118-147 (SYNK) saknar crm_*. Synken stoppas inte av ändringen: inga nya kolumner i SYNK-tabellerna, 160 ändrar ss_api_keys som inte synkas, och 168 lägger bara ett index. Development får ligga före main (railway_synk.py:26-34).
- **Åtgärd:** Anton bestämmer om CRM:et ska in i speglingen. Säger han ja: lägg crm_* i SYNK (föräldrar före barn, med synk_andrad_at och läsrätt för spegelns roll) i en egen ändring. Fram till dess står det i DEPLOY.md under spegeln att development inte speglar CRM:et.
- **Risk om det missas:** En ändring som provas i development provas mot tomma CRM-tabeller, så projektregeln om spegeln gäller inte för CRM:et.

### DB-11

**Bilagor som bytea i main-databasen** (okänt, Anton, prioritet: senare)

- **Vad som ska vara sant:** Main-databasens volym och säkerhetskopior klarar kundernas filer.
- **Bevis för läget:** Migration 164: crm_bilagor.innehall är bytea, med villkoret storlek mellan 0 och 10485760. objekt.py:30: högst 10 MB per fil och 500 MB per kund (Antons ja 2026-11-27, STATUS-MIGRERING.md:72). Main-volymens storlek framgår inte av repot.
- **Åtgärd:** Läs main-Postgres-volymens storlek och nuvarande användning i Railway (bara läsning, Antons hand eller med hans ok) och jämför med 500 MB gånger antalet kunder som får tillägget.
- **Risk om det missas:** En full volym stoppar hela databasen och därmed hela appen.

### DB-12

**Lagringstid för händelseloggen, idempotensen och CRM-data** (väntar på Anton, Anton, prioritet: senare)

- **Vad som ska vara sant:** Det finns ett beslut om gallring för crm_handelser, crm_idempotens och kundregistret.
- **Bevis för läget:** Ingen kod raderar ur crm_handelser (sökning efter delete och gallr i app/crm). crm_idempotens rensas bara vid kundens nästa skrivning (lagring.py:1154). crm_webhook_leveranser gallras efter 30 dagar (webhooks.py:64, `_gallra`). app/jobs/gallring.py nämner inte crm. Den öppna frågan står i docs/BESLUT.md:739, och agentens val (inte gallra som leads) i BESLUT.md:581-586.
- **Åtgärd:** Anton bekräftar eller ändrar agentens val om lagringstid. Därefter läggs en gallring för crm_handelser (till exempel 24 månader) i stadning.py eller gallring.py.
- **Risk om det missas:** Händelseloggen växer utan gräns. Lagringsminimeringen enligt GDPR är inte avgjord.

### DB-13

**Rättighetsskriptet (GDPR) täcker CRM-tabellerna** (delvis, agent, prioritet: senare)

- **Vad som ska vara sant:** En begäran om radering eller utdrag når alla CRM-tabeller som kan bära en persons uppgifter.
- **Bevis för läget:** I diffen mot development lägger scripts/gdpr_radera.py till crm_externa_id, crm_webhook_leveranser, crm_bilagor, crm_anteckningar, crm_aktiviteter, crm_personer, crm_bolag, crm_affarer och fritextkolumnerna. tests/test_gdpr_radera.py körs i CI (verify.yml:213), och test_gdpr_radera_db.py i databassteget. crm_idempotens.svar (svaret på ett anrop, kan bära personens fält i upp till ett dygn) och crm_sparrar.varde (e-post och telefon i spärrlistan) finns inte i listan.
- **Åtgärd:** Bestäm om spärrlistans värde ska stå kvar efter en radering, eftersom spärren måste överleva för att gälla. Lägg crm_idempotens i gdpr_radera.py (sökning i svar::text) i samma commit som testet.
- **Risk om det missas:** Ett utdrag eller en radering missar en kopia av personens uppgifter.

### JOB-01

**Webhookjobbet startar alltid med backenden** (delvis, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Webhookjobbet går i main utan fel, och det går att stänga av om det behövs.
- **Bevis för läget:** main.py (diff): `webhook_task = asyncio.create_task(run_webhookjobb(app.state))` startas utan flagga. webhooks.py:360-372 kör ett varv var tionde sekund, och vart trettionde varv (var femte minut) går det igenom alla aktiva kunder (`list_tenants`) och gallrar loggen (rad 336-357). Hemligheterna dekrypteras med INTEGRATION_NYCKEL (integrationer/hemligheter.py:65-75), som finns på api i main och development enligt docs/compliance/railway-baslinje.json (hämtad 2026-11-19). Utgående anrop går genom nätvakten (natvakt.kontrollera_url). Jobbet körs också i development och skickar där developments egna webhooks.
- **Åtgärd:** Valfritt: lägg en flagga `crm_webhookjobb: bool = True` i config.py, likt CRM_STADJOBB, så att jobbet går att stänga av utan deploy. Lägg också till en rad om jobbet i DEPLOY.md.
- **Risk om det missas:** Ingen avstängning om jobbet börjar svämma över eller fäller. Med många kunder blir det också ett svep med en fråga per kund var femte minut.

### JOB-02

**Städjobbet tömmer papperskorgarna (CRM_STADJOBB)** (klart, agent, prioritet: senare)

- **Vad som ska vara sant:** Papperskorgarna töms för gott efter 30 dagar, en gång per dygn, hos alla kunder.
- **Bevis för läget:** config.py (diff): `crm_stadjobb: bool = True`. main.py startar run_stadjobb bara om flaggan är på. stadning.py:40-49: FORDROJNING är 60 sekunder och DYGN 24*3600. kor_varv läser storage.list_alla_tenant_ids() (storage/postgres.py, diff), som tar med pausade kunder. Kunder med begränsad behandling (GDPR art. 18) undantas. Testerna i tests/crm/test_stadning.py (9 stycken) prövar flaggan med setenv CRM_STADJOBB=0.
- **Åtgärd:** Skriv CRM_STADJOBB (standard på, 0 stänger av) i DEPLOY.md, där variablerna för api beskrivs.
- **Risk om det missas:** Jobbet raderar för gott. Saknas variabeln i dokumentationen vet nästa person inte att det kan stängas av vid en incident.
- **Beror på:** DB-07

### JOB-03

**Synkens fel blir plattformsärenden (CRM_SUPPORTARENDEN)** (delvis, Sebbe eller agent, prioritet: senare)

- **Vad som ska vara sant:** En synkkörning med fel blir ett internt plattformsärende, och Snajp får ett mejl om det.
- **Bevis för läget:** config.py (diff): `crm_supportarenden: bool = True`. supportrapport.py:173 skapar ärendet med SYSTEMRAPPORTOR, ett uuid5 (rad 61). plattformsarenden.rapportor_user_id har ingen främmande nyckel (156_plattformsarenden.sql:38), så det fasta id:t går att använda. Mejlet går till hjälpens kund, HJALP_TENANT_SLUG med standardvärdet 'snajp-hjalp' (config.py:547, supportrapport.py:230-248). Saknas den kunden hoppar koden över mejlet och loggar det (rad 241-243). Tabellerna kommer från migration 156 (Hjälprutan), som inte finns i main. Inte prövat mot en riktig databas eller mejltjänst (STATUS-MIGRERING.md:69).
- **Åtgärd:** Släpp CRM:et i samma release som Hjälprutan, eller efter den. Kontrollera efter releasen att kunden snajp-hjalp finns i main (Admin, Kunder). Skriv CRM_SUPPORTARENDEN i DEPLOY.md.
- **Risk om det missas:** Ett synkfel syns för kunden som "vidarebefordrat till supporten", men inget ärende eller mejl når Snajp.
- **Beror på:** DB-03

### JOB-04

**Inget synkjobb: synken är kundens anrop** (klart, Anton, prioritet: senare)

- **Vad som ska vara sant:** Ingen bakgrundssynk mot kundernas källsystem körs från Snajp. Kundsynken är ett API-anrop som kunden gör.
- **Bevis för läget:** docs/BESLUT.md:725-728: "Synken är ett anrop kunden gör, inte ett jobb Snajp kör". main.py (diff) startar bara webhook- och städjobbet. Adaptrarna (app/crm/adaptrar.py) är aldrig körda mot ett riktigt källsystem (HANDOFF §5 punkt 3).
- **Åtgärd:** Provsynken mot testkonton i källsystemen görs efter Antons ja per konto (HANDOFF §7.2).
- **Risk om det missas:** Den första riktiga synken (till exempel Buddy) blir det första provet av adaptern.

### JOB-05

**Leadsflödets sändspärr och ringlistor läser CRM:et** (delvis, Sebbe eller agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Utskick och ringlistor i main hos alla kunder fortsätter att fungera, och CRM:ets spärrar gäller.
- **Bevis för läget:** Diff i snajp-support/app/leads/scheduler.py: `_kor_send_guard` läser crm_sparr.sparrade_domaner och sparrade_orgnr, och lägger crm_lagring.kontakta_inte_adresser och kundadresser till suppressions och egna_kunder. Diffar finns också i leads/samtal.py och leads/upptagna.py, och storage/postgres.py lägger crm_lagring.upptagna_rader till upptagna. En tom spärrlista ändrar ingenting (HANDOFF §2, lager 3). Inte kört mot leadsflödet med riktig data.
- **Åtgärd:** Efter sammanslagningen med development: kontrollera i development-api:s logg att sändspärren inte kastar (Railway-loggen för api i development, bara läsning), och att ett utkast går att godkänna i development.
- **Risk om det missas:** Ett fel i CRM-läsningen (typ eller rättighet) fäller sändspärren, och då stoppas alla Iris-utskick för alla kunder.
- **Beror på:** DB-07

### ENV-01

**SCB_API_NYCKEL saknas** (väntar på Anton, Anton, prioritet: senare)

- **Vad som ska vara sant:** Uppslaget i SCB:s företagsregister fungerar i main, eller svarar tydligt att det inte är konfigurerat.
- **Bevis för läget:** config.py (diff): `scb_api_nyckel: str = ""` och `scb_bas_url: str = "https://apiafr.scb.se"`. scb.py:90 och 126: utan nyckel svarar /v1/lookup/companies och /v1/companies/{id}/enrich med 503 enrichment_not_configured. Variabeln finns inte i railway-baslinje.json för någon miljö. Nyckeln är personlig (HANDOFF §7.1).
- **Åtgärd:** Anton avgör om en personlig SCB-nyckel får användas i en tjänst åt flera kunder. Säger han ja: lägg in den med skillen api-key-setup på api i main och development, och lägg till raden i DEPLOY.md.
- **Risk om det missas:** Hämta ur registret svarar 503. Inget annat påverkas.

### ENV-02

**CRM_STADJOBB och CRM_SUPPORTARENDEN behöver inte sättas** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Main kör med rätt värden utan att någon variabel sätts.
- **Bevis för läget:** Standardvärdet är True för båda (config.py, diff rad 516-524). Ingen av dem finns på api i någon miljö enligt railway-baslinje.json (hämtad 2026-11-19), och ingen behövs. Varken DEPLOY.md eller något skript nämner dem; de står bara i config.py, stadning.py, supportrapport.py och CRM-dokumenten.
- **Åtgärd:** Lägg in dem i DEPLOY.md, se JOB-02 och JOB-03.
- **Risk om det missas:** Ingen i drift. Däremot vet ingen att avstängningen finns.

### ENV-03

**INTEGRATION_NYCKEL krävs för webhook-hemligheterna** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Webhooks går att skapa och skicka i main.
- **Bevis för läget:** hemligheter.py:65-75 kastar IngenNyckelError när INTEGRATION_NYCKEL saknas i en miljö med riktig kunddata. Variabeln finns på api i main och development (railway-baslinje.json, `variabler`, hämtad 2026-11-19). Den skapas och kontrolleras med scripts/integration_nyckel.py.
- **Åtgärd:** Kontrollera att den fortfarande finns innan releasen: `python scripts/integration_nyckel.py` utan --apply visar läget utan att skriva ut värdet. Kräver Antons ok, eftersom skriptet läser Railway.
- **Risk om det missas:** POST /webhooks svarar med fel, och leveranserna kan inte signeras.

### ENV-04

**CRM_FORHANDSVISNING får aldrig sättas i main eller development** (delvis, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Variabeln finns bara i Railway-miljön crm.
- **Bevis för läget:** proxy.ts:22-27 (diff): `if (process.env.CRM_FORHANDSVISNING === "1")` skickar varje sida som proxyns matcher täcker (/dashboard, /settings, /onboarding, /admin och /crm) vidare till /forhandsvisning/crm. scripts/railway_crm_miljo.py:119 sätter den i miljön crm. DEPLOY.md:593 listar fyra variabler för miljön crm men inte den här.
- **Åtgärd:** Lägg CRM_FORHANDSVISNING i tabellen i DEPLOY.md:593, med en varning om att den aldrig får finnas i main eller development. Gärna också en kontroll i scripts/verify_railway.py som slår larm om den finns där.
- **Risk om det missas:** Sätts den i main kommer ingen kund åt sin arbetsyta, bara påhittad förhandsvisning.

### ENV-05

**Baslinjen över Railways variabler är tio dagar gammal** (okänt, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Det finns en aktuell bild av vilka variabler main-api och main-web har före releasen.
- **Bevis för läget:** docs/compliance/railway-baslinje.json är hämtad 2026-11-19T00:20:26Z (commit 3ade061d). Den är äldre än Hjälprutan (SNAJP_KEY_SNAJP_HJALP och kunden snajp-hjalp) och CRM:et. På api i main finns där DATABASE_URL, INTEGRATION_NYCKEL, SNAJP_MASTER_API_KEY, LLM_PROVIDER=gemini och PUBLIC_BASE_URL, men inga CRM_* eller SCB_*.
- **Åtgärd:** Hämta om baslinjen innan releasen, med skriptet som skrev filen (tests/test_railway_baslinje.py visar vilket). Det läser Railway och kräver Antons ok. Jämför sedan main-api med listan ovan.
- **Risk om det missas:** En variabel som Hjälprutan eller CRM:et behöver saknas i main, och det märks först i drift.

### ENV-06

**Nytt Python-beroende: python-multipart** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Backendens image i main innehåller python-multipart för CRM:ets bilagor.
- **Bevis för läget:** snajp-support/requirements.txt (diff, commit 2fa09eb3): `python-multipart>=0.0.20,<1`. Paketet kom förut bara in transitivt via mcp. Licenskontrollen körs i CI (verify.yml:183-187). Inga andra nya Python-beroenden.
- **Åtgärd:** Ingen åtgärd. Licensgrinden prövar beroendet när Verify körs.
- **Risk om det missas:** Ingen.
- **Beror på:** TEST-02

### GRIND-01

**Tillägget Snajp CRM som grind (app/crm/tillgang.py)** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Bara kunder med tillägget, eller med en provperiod som inte gått ut, når CRM-API:t.
- **Bevis för läget:** tillgang.py:45-54: åtkomst om 'crm' finns i workspaces.addons eller om trial_slut >= i dag. En kund utan arbetsyta släpps igenom (rad 47-48). Svaret sparas 60 sekunder per kund (rad 24-25 och 69-79). Läsningen är oskopad, samma som get_tenant_products (storage/postgres.py:426-445). Grinden används i api/crm.py:25 och api/crm_v1.py:80.
- **Åtgärd:** Ingen åtgärd i koden.
- **Risk om det missas:** Ingen.

### GRIND-02

**Så slås tillägget på per kund** (väntar på Anton, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Plattformsadmin kan slå på tillägget för de kunder som ska använda CRM:et i main.
- **Bevis för läget:** Admin, kunden, Tillägg anropar lib/actions/tillagg.ts, som anropar set_workspace_addons (063_workspace_addons_admin.sql:50). Värdet godkänns först när 161 har lagt 'crm' i workspaces_addons_check. I lib/addons.ts:96-101 är tillägget `dold: true`, så kunden ser det inte. STATUS-MIGRERING.md:121-125: det slår igenom inom en minut, och också plattformsadmin stoppas för en kund vars provperiod är slut.
- **Åtgärd:** Efter releasen slår Anton på tillägget för de kunder han vill visa CRM:et för (HANDOFF §7.9).
- **Risk om det missas:** Plattformsadmin möter "tillägget saknas" för kunder vars provperiod är slut.
- **Beror på:** REL-02

### GRIND-03

**Bara plattformsadmin är en regel i gränssnittet, inte i backenden** (delvis, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Antons beslut "bara plattformsadmin ser CRM:et" gäller också API:t i main, eller så är det uttryckligen accepterat att det inte gör det.
- **Bevis för läget:** app/api/snajp-support/[...path]/route.ts skickar varje sökväg, också /api/crm/*, vidare med kundens nyckel (proxyAsTenant). _auth.ts:58 stoppar bara skrivningar under kundbesök. Backenden grindar bara på tillägg eller provperiod (GRIND-01). api/crm.py:40-56 låter kunden skapa CRM-nycklar. Begränsningen till plattformsadmin sitter i app/crm/layout.tsx (HANDOFF §2, lager 3). Följden i main: varje inloggad kund i provperiod når CRM-API:t och kan skapa nycklar, om kunden känner till adressen.
- **Åtgärd:** Anton avgör. Antingen grindar backenden på plattformsadmin tills fas 6 (till exempel stoppar proxyn /api/crm/ för den som inte är plattformsadmin, i samma mönster som _auth.ts:58), eller så accepterar han att API:t är öppet under provperioden.
- **Risk om det missas:** Kunder kan skriva in kunddata i ett CRM som Anton inte öppnat för dem, och skapa API-nycklar till det.

### GRIND-04

**Avtalsgrinden stoppar CRM-skrivningar utan registrerat PUB-avtal** (väntar på Anton, Anton, prioritet: senare)

- **Vad som ska vara sant:** Kunder som ska använda CRM:et har ett registrerat personuppgiftsbiträdesavtal som täcker CRM:et.
- **Bevis för läget:** api/crm_v1.py:24-26 och 110-114: varje skrivning anropar `_avtal`, som svarar med fel när avtal_saknas (app/avtalsgrind.py, INV-AVTAL-001). Skrivrutterna i crm_v1_objekt.py går via `_skapa` (crm_v1.py:497). docs/JURIDIK_ATGARDER.md:80 (punkt 22): CRM:et saknas i PUB-avtalet. docs/BESLUT.md:745-746: grinden stoppar Buddys skrivningar tills ett avtalsdatum är registrerat.
- **Åtgärd:** Anton uppdaterar PUB-avtalet med CRM:et (först text, sedan jurist) och registrerar avtalsdatum per kund i Kunder & Data.
- **Risk om det missas:** Kundens synk och skrivningar avvisas. Eller så behandlas kunddata utan avtal, om grinden kringgås.

### GRIND-05

**Nycklar med omfång, master-vägen och anropstaket** (klart, agent, prioritet: senare)

- **Vad som ska vara sant:** En CRM-nyckel når bara CRM-API:t, adminvägen kräver master-nyckeln och loggas, och taket per kund gäller.
- **Bevis för läget:** deps.py (diff): require_tenant avvisar nycklar utan '*' i omfang med 403 "Nyckeln gäller bara CRM-API:t". require_crm_nyckel används bara av CRM-API:t. admin_crm.py:27 har `dependencies=[Depends(require_master_key)]`, vilket åtkomstloggen kräver (INV-SEC-013). crm_v1.py:53: taket är 600 anrop per minut och kund, räknat i minnet per process. 99 rutter: 92 i crm_v1*.py, 4 i crm.py och 3 i admin_crm.py.
- **Åtgärd:** Ingen åtgärd. Kör api med flera repliker blir taket 600 per replik; se osäkerheterna.
- **Risk om det missas:** Liten.

### TEST-01

**Backendtesterna i snajp-support/tests/crm** (delvis, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** CRM-logiken är prövad i CI mot minneslagret.
- **Bevis för läget:** 15 testfiler med 219 testfunktioner (räknat med grep efter `def test_`): test_api 38, test_falt_och_adaptrar 30, test_sparr 24, test_objekt_ovriga 19, test_kalla_forlustorsak 18, test_scb 14, test_supportarende 13, test_handelser_webhooks 12, test_objekt 11, test_beslut 9, test_stadning 9, test_utfall_kundlista 8, test_tidslinje 7, test_supportrapport 5 och test_openapi_fil 2. Ingen skip. CI-steget `pytest (snajp-support)` (verify.yml:189-192, pytest.ini testpaths=tests) tar med dem. HANDOFF §5: 359 gröna lokalt efter 83ed8c57, tillsammans med leads och plattformsärenden. De har aldrig körts i CI för grenen: `gh run list --branch crm` ger ingenting.
- **Åtgärd:** Se TEST-02, samma körning.
- **Risk om det missas:** Ett test som bara går grönt på Windows lokalt fäller i CI först vid releasen.
- **Beror på:** TEST-02

### TEST-02

**CI har aldrig körts för grenen, och databastestet för CRM-lagret saknas därför** (saknas, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Verify, med migrationskedjan från noll mot pgvector/pg17 och tests/db/test_crm_lagring.py som snajp_app, är grön för grenens topp innan den slås ihop.
- **Bevis för läget:** verify.yml:18-24 startar bara vid pull_request och vid push till development eller main. `gh pr list --head crm --state all` ger [], och `gh run list --branch crm` ger ingenting. tests/db/test_crm_lagring.py har 31 tester, hoppas över utan DATABASE_URL (rad 23-27) och finns i databassteget (verify.yml:238-251, där ett överhoppat test räknas som fel). STATUS-MIGRERING.md:59 anger skälet "inget är pushat". Det skälet gäller inte längre: grenen är pushad, men en push till crm startar inte Verify.
- **Åtgärd:** Öppna en utkast-PR crm → development med `gh pr create --draft --base development --head crm`. Den mergas inte, och den startar Verify (kedjan från noll, CRM-lagret i databassteget, invarianterna, licenserna, pytest och typkontrollen). Fråga Anton först, eftersom PLAN-MIGRERING §3 säger att inget går till development utan hans ord. Rätta det som fäller, och skriv in utfallet i STATUS-MIGRERING.md:59.
- **Risk om det missas:** Typ- och rättighetsfel i asyncpg-vägen syns först när development-databasen (en spegel av produktionen) och leadsflödet redan kör koden.
- **2026-11-29, agent:** Verify har körts för CRM-koden i PR 115 (crm-sebbe -> crm, körning 46307837620 på 155d3c2e): allt grönt utom två tester i tests/db/test_crm_lagring.py, som föll i sin egen uppsättning (arbetsytan lades in utan name, obligatorisk i den riktiga kedjan). Migrationskedjan 000 till 169 restes från noll, de övriga 29 testerna i CRM-lagret gick med asyncpg som snajp_app, och de sju Windows-röda testerna är gröna på Linux. Testerna är rättade; nästa körning visar om de går hela vägen.

### TEST-03

**Omkörningen av migrationerna prövas inte i CI** (delvis, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Att varje migration går att köra två gånger är visat mot riktig Postgres 17.
- **Bevis för läget:** lokal_stack.kor_kedjan (scripts/lokal_stack.py:153-190), som verify.yml:225-226 kör, kör varje migration en gång. Den dubbla körningen är bara gjord lokalt mot PGlite med docs/crm/verktyg/db_forbered.py (HANDOFF §9).
- **Åtgärd:** Valfritt: kör kedjan en andra gång efter `databas - res migrationskedjan från noll` i verify.yml, med liggaren tömd på 160 till 168, eller kör filerna direkt med psql. Annars räcker PGlite-provet, eftersom mönstren är de vanliga (DB-04).
- **Risk om det missas:** Liten. En migration som fäller vid omkörning märks bara om liggaren och schemat glider isär.

### TEST-04

**Testet för tilläggskatalogen körs inte i CI** (delvis, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Att lib/addons.ts och workspaces_addons_check är samma lista prövas automatiskt.
- **Bevis för läget:** tests/test_tillagg_synk.py ligger i rotens tests/. verify.yml kör av rotens tester bara tests/invariants, test_licenser.py, test_gdpr_radera.py, test_sakerhetsbevakning.py och test_railway_baslinje.py (rad 186 och 213). I dag stämmer listorna: 161 är 060_leadlists.sql:29-37 plus 'crm', och lib/addons.ts:29 har 'crm'.
- **Åtgärd:** Kör `python -m pytest tests/test_tillagg_synk.py -q` från repo-roten före sammanslagningen, och lägg gärna testet i steget på verify.yml:213.
- **Risk om det missas:** Ett tillägg som ser påslagbart ut men fäller med ett check-brott, om listorna glider isär i en senare ändring.

### TEST-05

**Invarianterna är inte omkörda efter de senaste commitarna** (okänt, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** `pytest tests/invariants` är grönt för grenens topp.
- **Bevis för läget:** HANDOFF §5: 769 gröna och 89 överhoppade efter c8985e14. Därefter har grenen fått fler commits (fas 4, 5.1, 5.2, 5.19 med flera, se `git log`). Ingen körning finns för 71d53e9b.
- **Åtgärd:** Kör `python -m pytest tests/invariants -q -p no:cacheprovider` från repo-roten, eller låt Verify på utkast-PR:en göra det (TEST-02).
- **Risk om det missas:** En invariant (till exempel INV-SEC-010, INV-SEC-013 eller INV-COPY-001) fäller först i release-PR:en.
- **Beror på:** TEST-02

### REL-01

**Sammanslagningen crm → development** (väntar på Anton, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Grenen är sammanslagen med development efter Antons ord, och migrationerna 160 till 168 har gått mot development-databasen.
- **Bevis för läget:** HANDOFF §7.10 och PLAN-MIGRERING.md §3: "Inget pushas och inget går till development utan Antons ord". Grenen ligger 107 commits före development och 0 efter, och sammanslagningen är konfliktfri (`git merge-tree`). En push till development startar migrera.yml (kör 160 till 168 mot development-databasen, en spegel av produktionen) och Verify.
- **Åtgärd:** Efter Antons ja, och efter att TEST-02 är grönt: `git fetch origin`, sedan `git checkout development && git merge --no-ff origin/crm` i ett rent worktree och `git push origin development`. Följ därefter DB-08 och läs api-loggen i development efter undantag från crm (JOB-05).
- **Risk om det missas:** Utan sammanslagningen når CRM:et aldrig main. Görs den utan TEST-02 riskerar development, med riktig kunddata, att få en trasig sändspärr.
- **Beror på:** TEST-02

### REL-02

**Release-PR:en development → main** (väntar på Anton, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** PR:en mergas av Anton, och main kör 153, 156 till 159 och 160 till 168 och startar med CRM-jobben.
- **Bevis för läget:** CLAUDE.md: release är en PR development → main som bara Anton mergar (code owner-review från oloflun). migrera.yml:143-200 kontrollerar PR:en, och mergen kör migrationerna mot main (migrera.yml och Railway-tjänsten migrera-main). Senaste release: PR #113, 2026-11-24 (origin/main 522093ee).
- **Åtgärd:** Öppna PR:en först när REL-01 är klar och development har kört 160 till 168. Läs kontrollen `releasens migrationer`. Efter Antons merge: läs migrera-loggen för main (DB-08), att /api/health svarar, och att api-loggen i main har raden "CRM:ets städjobb aktivt" och inga undantag från crm.webhooks eller crm.stadning.
- **Risk om det missas:** Ingen CRM-funktion i produktion. Eller, om stegen hoppas över, fel som syns först hos kunderna.
- **Beror på:** REL-01, DB-05, GRIND-03, GRIND-04

### REL-03

**Inget flöde är kört inloggat mot en riktig backend** (saknas, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Varje CRM-flöde har körts en gång med inloggning mot en riktig backend och databas, innan kunderna får det.
- **Bevis för läget:** STATUS-MIGRERING.md:60: "Körning med inloggning mot den lokala stacken: inte påbörjat". HANDOFF §5 punkt 1: svaren i förhandsvisningen är skrivna efter att ha läst backendkoden. HANDOFF §9: miljön crm har ingen databas och ingen api. En hel stack där kräver en egen Postgres, en api-tjänst på grenen crm, migrationerna 000 till 168, en master-nyckel och en påhittad kund (förebild: scripts/railway_seed_dev.py), och väntar på Antons ord.
- **Åtgärd:** Antingen kör man `python scripts/lokal_stack.py --apply` med Docker när disken räcker, eller så bygger man efter Antons ja ut miljön crm med en egen Postgres och api enligt HANDOFF §9. Aldrig en kopia av development-databasen.
- **Risk om det missas:** Fält som heter fel mellan gränssnittet och backenden syns först i development, eller hos kunderna.

#### Det läsaren inte kunde avgöra

- Om main-databasen faktiskt har kört 152 och allt äldre: jag läste bara filerna på origin/main, inte liggaren i main (Railway rördes inte). Release-PR:ens kontroll visar det.
- Om kunden snajp-hjalp (HJALP_TENANT_SLUG) finns i main. Den kommer med Hjälprutan, som ännu inte är släppt till main, och utan den skickas inget mejl om synkens ärenden.
- Railways variabler i dag: baslinjen docs/compliance/railway-baslinje.json är från 2026-11-19 och äldre än Hjälprutan och CRM:et.
- Om snajp_app kan göra insert i crm_handelser utan rättighet på sekvensen bakom identity-kolumnen. Jag tror att Postgres inte kräver det för identity-kolumner, men det är inte prövat förrän databastestet körs i CI.
- Hur stor prospects är i main, och alltså hur länge migration 168 låser tabellen. Hur stor main-Postgres-volymen är, mot bilagornas 500 MB per kund.
- Om api i main kör med flera repliker: anropstaket (600 per minut) räknas i minnet per process, och webhookjobbet reserverar leveranser mellan processer.
- Avtalsgrinden: jag följde den genom hjälpfunktionerna (_skapa i crm_v1.py:497) för bolag och affärer, men kontrollerade inte var och en av de 60 skrivrutterna.
- Vilken databasroll api i main använder (snajp_app eller postgres). DEPLOY.md:616-632 och migration 028 talar för snajp_app, men värdet i DATABASE_URL går inte att läsa ur repot.
- Medan jag läste flyttade huvudsessionen HEAD och origin/crm från e6ee0ba2 till 71d53e9b ("docs(crm): lopande handoff 2026-11-29", bara dokument). Inga migrationer eller backendfiler ändrades i den committen.

## Gränssnittet och adresserna

| Id | Punkt | Prioritet | Läge | Vem | Beror på |
|---|---|---|---|---|---|
| [UI-01](#ui-01) | CRM-koden finns inte på main eller development | senare | väntar på Anton | Anton | - |
| [UI-02](#ui-02) | Funktionslistans lägeskolumn är aldrig uppdaterad | Leads skarpt | saknas | agent | - |
| [UI-03](#ui-03) | Sammanräkning per område: byggt och kvar | senare | delvis | Sebbe eller agent | UI-02 |
| [UI-04](#ui-04) | Leads (fas 4): byggt, men med kvarvarande rader | Leads skarpt | delvis | Anton | UI-02 |
| [UI-05](#ui-05) | Inställningar: 5 av 18 sektioner byggda | Leads skarpt | delvis | Sebbe eller agent | - |
| [UI-06](#ui-06) | Support: bara översikten finns | Support i demo, sist | saknas | Sebbe eller agent | UI-05 |
| [UI-07](#ui-07) | Att göra och Lärande saknas, och deras plats är inte avgjord | senare | saknas | Anton | - |
| [UI-08](#ui-08) | Översikten saknar Kom igång och veckans utfall | senare | delvis | Sebbe eller agent | - |
| [UI-09](#ui-09) | Kvitton saknas helt | senare | saknas | Anton | - |
| [UI-10](#ui-10) | Adminytan finns inte under /crm/admin | senare | saknas | Sebbe eller agent | - |
| [UI-11](#ui-11) | Inloggning, återställning och onboarding i CRM:ets form saknas | senare | saknas | Sebbe eller agent | UI-17, UI-18 |
| [UI-12](#ui-12) | Demons luckor väntar på Antons beslut | senare | väntar på Anton | Anton | - |
| [UI-13](#ui-13) | STATUS-MIGRERING.md säger fel om 5.2 och 5.18 | Leads skarpt | saknas | agent | - |
| [UI-14](#ui-14) | /crm släpper bara in plattformsadmin | Leads skarpt | väntar på Anton | Anton | UI-16, UI-20 |
| [UI-15](#ui-15) | Menyposten /crm i dagens skal är bara för admin | Leads skarpt | väntar på Anton | Anton | - |
| [UI-16](#ui-16) | Tilläggsgrinden stänger hela CRM-skalet, också Leads och Support | Leads skarpt | klart | agent | - |
| [UI-17](#ui-17) | Onboardingen skickar till /dashboard | Leads skarpt | klart | agent | UI-14 |
| [UI-18](#ui-18) | Inloggningens startsida är /dashboard och /admin | Leads skarpt | klart | agent | UI-05, UI-10, UI-14 |
| [UI-19](#ui-19) | Vybytet och adminlayouten leder till /dashboard och /admin | Leads skarpt | klart | agent | UI-10 |
| [UI-20](#ui-20) | Inga omdirigeringar till /crm finns | Leads skarpt | klart | agent | UI-21, UI-22, UI-23, UI-24 |
| [UI-21](#ui-21) | Leads-adresserna kräver omdirigering på frågeparametrar | Leads skarpt | klart | agent | UI-20 |
| [UI-22](#ui-22) | Inställningarnas gamla och nya sluggar är inte desamma | Leads skarpt | klart | agent | UI-05 |
| [UI-23](#ui-23) | Adresser som saknas i omdirigeringstabellen | Leads skarpt | klart | agent | UI-20 |
| [UI-24](#ui-24) | Flera mål i tabellen finns inte än | Leads skarpt | klart | agent | UI-05, UI-06, UI-07, UI-09, UI-10 |
| [UI-25](#ui-25) | Backendens länkar till /admin måste fortsätta fungera | Leads skarpt | delvis | agent | UI-10, UI-20 |
| [UI-26](#ui-26) | Länkar ut från CRM:et till dagens app | Leads skarpt | delvis | agent | UI-06, UI-07, UI-10 |
| [UI-27](#ui-27) | Kopierad mejllogik ska slås ihop vid växlingen | Leads skarpt | saknas | agent | - |
| [UI-28](#ui-28) | /forhandsvisning/crm blir publik och sökbar i produktionen | Leads skarpt | väntar på Anton | Anton | - |
| [UI-29](#ui-29) | Förhandsvisningen släpper igenom anrop till riktiga API:t | Leads skarpt | klart | agent | - |
| [UI-30](#ui-30) | CRM_FORHANDSVISNING får aldrig sättas i produktionen | Leads skarpt | okänt | agent | - |
| [UI-31](#ui-31) | Kundens domän: CRM:et grindas inte på värdnamnet | senare | saknas | agent | - |
| [UI-32](#ui-32) | Appmanifestet pekar på /dashboard | Leads skarpt | delvis | agent | UI-14 |
| [UI-33](#ui-33) | Service workern och offlinesidan | senare | delvis | agent | - |
| [UI-34](#ui-34) | Installera som app saknas i CRM:ets meny | senare | saknas | Sebbe eller agent | - |
| [UI-35](#ui-35) | robots.txt utesluter inte /crm | Leads skarpt | klart | agent | - |
| [UI-36](#ui-36) | 404-sidan leder till /dashboard | Leads skarpt | klart | agent | - |
| [UI-37](#ui-37) | Hjälpagentens kunskap beskriver den gamla menyn | Leads skarpt | saknas | agent | UI-14 |
| [UI-38](#ui-38) | Tvåspråkigheten: grinden håller men täcker inte .ts-filer | Leads skarpt | delvis | agent | - |
| [UI-39](#ui-39) | Navigeringsregistret är inte komplett för växlingen | Leads skarpt | delvis | agent | UI-16 |
| [UI-40](#ui-40) | Ingen vy är prövad inloggad mot riktig backend | Leads skarpt | saknas | Anton | - |
| [UI-41](#ui-41) | Ingen checklista för sida vid sida-jämförelsen | senare | saknas | agent | UI-02, UI-13 |

### UI-01

**CRM-koden finns inte på main eller development** (väntar på Anton, Anton, prioritet: senare)

- **Vad som ska vara sant:** Allt under app/crm, components/crm/app, lib/crm, app/forhandsvisning/crm och app/api/snajp-support/crm finns på main, efter en release-PR development -> main som Anton mergar.
- **Bevis för läget:** git ls-tree -r origin/main -- app/crm app/forhandsvisning/crm components/crm/app lib/crm: 0 CRM-filer (bara 11 äldre sidor under app/forhandsvisning/*). git grep '/crm' origin/main -- proxy.ts lib/routes.ts: ingen träff. git ls-remote 2026-11-29: crm=71d53e9b, development=c42a00e1, main=522093ee. git rev-list --left-right --count origin/development...HEAD = 0 106, så grenen är 106 commits före development och 0 efter. De 22 commits main har som grenen saknar är bara PR-sammanslagningar (git log HEAD..origin/main). docs/crm/HANDOFF-2026-11-29.md (i 71d53e9b) § 1: Antons ord 2026-11-29 'INGEN push till development, ENDAST grenen'.
- **Åtgärd:** Ingen åtgärd förrän Anton säger till. Då: git fetch origin; slå ihop development in i crm (aldrig rebase), lös konflikter, kör grindarna, PR crm -> development, sedan release-PR development -> main som Anton mergar. Skriv in ordningen i docs/crm/VAXLINGEN-TILL-MAIN.md.
- **Risk om det missas:** Utan Antons ord når inget av CRM:et produktionen. Pushar någon ändå till development hamnar migrationerna 160–168 och /forhandsvisning/crm i drift utan beslut.

### UI-02

**Funktionslistans lägeskolumn är aldrig uppdaterad** (saknas, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Varje rad i MIGRERING-FUNKTIONSLISTA.md har läget byggd, verifierad eller inte gjord med Antons ord. Det är planens grind för fas 5 (PLAN-MIGRERING.md:136).
- **Bevis för läget:** Ett skript i scratchpad räknade sista kolumnen per område: alla 1306 rader står som 'inte gjord', också de 99 LR-raderna som är byggda i steg 4.2–4.12. Filen ändrades senast i 8be1859b (2026-11-28). Läget per steg står bara i STATUS-MIGRERING.md.
- **Åtgärd:** Uppdatera kolumnen Läge rad för rad ur STATUS-MIGRERING.md (fas 4–5) och stegens commits. Sätt 'byggd' för radintervallen i de byggda stegen, och 'verifierad' först när vyn körts inloggat. Skriv ett litet skript (scripts/crm_funktionslista_lage.py) som räknar om sammanräkningen (rad 1699–1716) så att talen inte skrivs för hand.
- **Risk om det missas:** Ingen kan visa att varje funktion i dagens app finns i den nya. Växlingen görs då på känsla, och funktioner försvinner för kunderna utan att någon märker det.

### UI-03

**Sammanräkning per område: byggt och kvar** (delvis, Sebbe eller agent, prioritet: senare)

- **Vad som ska vara sant:** Varje område i dagens app har sin plats i /crm innan kunderna flyttas.
- **Bevis för läget:** Uppskattning med skript: radintervallen i STATUS-MIGRERING.md:138-149 (4.1–4.12) och 255 (5.1), plus 5.2 ur commit 6c543796 (IN-020–026, IN-030–037, SU-120–130, IN-040–042), jämförda med funktionslistans ID. Undantagna rader som statusfilen säger inte är byggda. Av 1306 rader ligger 394 i byggda steg. SK 25/121 (79 kvar med egen vy, 17 'ingen egen vy'). OV 7/85 (74 kvar). LR 99/104. LK 92/132 (14 kvar, 26 utan vy). LU 107/129 (2 kvar). SU 11/176 (116 kvar, 49 utan vy). KV 0/141 (64 kvar, 77 utan vy). IN 47/109 (61 kvar). AD 5/116 (88 kvar, 23 utan vy). AP 1/179 (178 är ändpunkter utan vy). LX 0/14.
- **Åtgärd:** Bygg kvarvarande steg i beställningarnas ordning (HANDOFF-2026-11-29.md § 3): 5.3–5.6 Inställningar, 5.7–5.9 Support, 5.10–5.11 Att göra och Lärande, 5.12 Översikten, 5.13 Kvitton, 5.14–5.16 Admin, 5.17 Inloggning och onboarding, 5.18 Installera som app, och 5.20 demon efter Antons beslut. Räkna om efter varje steg med skriptet i UI-02.
- **Risk om det missas:** Växlas appen nu saknar kunderna Support (ärenden, testchatt, överlämnade), Att göra, Lärande, Kvitton, 13 av 18 inställningssektioner, hela adminytan och inloggningen i ny form.
- **Beror på:** UI-02

### UI-04

**Leads (fas 4): byggt, men med kvarvarande rader** (delvis, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Varje Leads-rad (LR, LK, LU) är byggd eller avstådd med Antons ord.
- **Bevis för läget:** STATUS-MIGRERING.md:138-149: alla tolv steg 'byggt, granskat', ingen 'kört inloggat'. Utanför stegen (skriptet): LR-009, LR-010, LR-052, LR-095 (demoläget, väntar 5.22), LR-059 (radanimationen), LK-015 och LK-130–133 (demons exempelkörning), LK-016 och LK-134 (adminens testkörningar, hör till /crm/admin/logg), LK-126 och LK-127 (fas 5 admin), LK-111, LK-112, LK-142 (bakgrund, ingen vy), LK-116 (ingen vy anropar den), LK-152 (förhandsvisning), LU-089 (avstådd utan Antons ord), LU-106 (sveppet på begäran, inte byggt). STATUS:211-213: Pausa för en vilande körning är byggarens val och väntar på Antons bekräftelse.
- **Åtgärd:** Låt Anton avgöra LU-089, LU-106, LR-059 och Pausa för en vilande körning, och skriv besluten i docs/BESLUT.md. LK-016 och LK-134 byggs i 5.16 (loggen). Demoraderna går med 5.20. Märk LK-111, LK-112, LK-142 och LK-152 'ingen egen vy, oförändrad backend' i funktionslistan.
- **Risk om det missas:** Funktioner som finns i dagens Leads (sveppet, demons exempelkörning, Pausa på en vilande körning) försvinner utan beslut.
- **Beror på:** UI-02

### UI-05

**Inställningar: 5 av 18 sektioner byggda** (delvis, Sebbe eller agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Varje sektion under /settings och /admin/installningar har en byggd motsvarighet under /crm/installningar/<sektion>.
- **Bevis för läget:** git show HEAD:lib/crm/installningar.ts: byggd: true för foretaget, vad-ni-saljer, kunskapsbas, rost, iris. byggd: false för kundtjanst, inkorgar, kanaler, integrationer, team, plan, tillagg, notiser, tema, dataskydd, kvitton, plattformen/instruktioner, plattformen/tvasteg. app/crm/installningar/[[...sektion]]/page.tsx:29 ger 404 för sektioner som inte är byggda. Ocommittat i worktreet under läsningen (5.3 pågår): KundtjanstSektion.tsx, InkorgarSektion.tsx, inkorgar/, Stegguide.tsx, lib/crm/support.ts, och ändringar i lib/crm/installningar.ts.
- **Åtgärd:** Bygg ui-steg-5-3.md (pågår), 5-4.md (Kanaler och Integrationer), 5-5.md (Team, Plan, Tillägg, Notiser, Tema, Dataskydd, Kvitton; IN-083 saknar ändpunkt) och 5-6.md (Plattformen). Slå om byggd i lib/crm/installningar.ts för varje sektion. Serverns 404-grind (page.tsx:39-48) är bara typkontrollerad: pröva den inloggat.
- **Risk om det missas:** Efter växlingen når kunden inte Team, fakturering, tillägg, notiser eller inkorgar. Admin når inte tvåstegsverifieringen, och lib/actions/auth.ts:199 skickar admin dit vid inloggning.
- **2026-11-29, agent:** Steg 5.1 till 5.3 byggda: Företaget, Vad ni säljer, Kunskapsbas, Så ska agenten låta, När agenten får svara själv, Inkorgar och Iris inställningar (7 av 18 sektioner). Commits 7bbd1b75, 5aeb1df0, 6c543796, e6ee0ba2, bfef46f9, 8f34a97c.

### UI-06

**Support: bara översikten finns** (saknas, Sebbe eller agent, prioritet: Support i demo, sist)

- **Vad som ska vara sant:** /crm/kundtjanst med Ärenden, Testmail och Dolda, /crm/kundtjanst/testchatt och /crm/kundtjanst/overlamnade finns.
- **Bevis för läget:** app/crm/kundtjanst/page.tsx renderar bara SupportOversiktVy. Inga undermappar under app/crm/kundtjanst. lib/crm/navigering.ts:106-116 har bara posten 'kundtjanst'. STATUS-MIGRERING.md:261-263: 5.7 'Översikten byggd, resten inte påbörjat', 5.8 och 5.9 inte påbörjade. Driftdatan (E3) ska grindas i backenden först. Beslut om supportportalen väntar på Anton.
- **Åtgärd:** Bygg ui-steg-5-7.md, 5-8.md och 5-9.md. Lägg posterna i NAVPOSTER (byggd: true). Grinda drift i backendens supportöversikt på plattformsadmin innan vyn läser den (HANDOFF-2026-11-28 § 7 punkt 5).
- **Risk om det missas:** Supportkunderna förlorar ärendeinkorgen, testchatten och överlämningarna vid växlingen.
- **Beror på:** UI-05

### UI-07

**Att göra och Lärande saknas, och deras plats är inte avgjord** (saknas, Anton, prioritet: senare)

- **Vad som ska vara sant:** /crm/att-gora och /crm/larande finns och har en plats i navigeringen.
- **Bevis för läget:** Inga mappar app/crm/att-gora eller app/crm/larande. lib/crm/navigering.ts:25-34 saknar dem. Funktionslistan rad 54: 'Var Att göra och Lärande står är inte avgjort'. STATUS:264-265: 5.10 och 5.11 inte påbörjade. Oklarhet 5 (rad 1742): Lärande i menyn är Antons beslut.
- **Åtgärd:** Fråga Anton var Att göra och Lärande står. Bygg sedan ui-steg-5-10.md och 5-11.md och lägg posterna i registret.
- **Risk om det missas:** Kön där kunden godkänner utkast och svar för båda agenterna (OV-060–079) finns inte i det nya gränssnittet.

### UI-08

**Översikten saknar Kom igång och veckans utfall** (delvis, Sebbe eller agent, prioritet: senare)

- **Vad som ska vara sant:** /crm (översikten) bär Kom igång och veckans utfall (OV-020–OV-048), dit /dashboard/analytics leds.
- **Bevis för läget:** STATUS-MIGRERING.md:266: 5.12 'agentavsnitten byggda 2026-11-28 (66c586d0); Kom igång och veckans utfall inte påbörjat'. Funktionslistan rad 136: /dashboard/analytics -> /crm (kortet för veckans utfall).
- **Åtgärd:** Bygg ui-steg-5-12.md. Regeln 'byggs in, aldrig ovanpå' gäller: kortet hamnar i översiktens befintliga rutnät.
- **Risk om det missas:** Nya kunder får ingen startguide, och omdirigeringen från /dashboard/analytics leder till en sida utan det som fanns där.

### UI-09

**Kvitton saknas helt** (saknas, Anton, prioritet: senare)

- **Vad som ska vara sant:** /crm/kvitton finns för plattformsadmin (produkten är vilande).
- **Bevis för läget:** Ingen app/crm/kvitton. lib/crm/navigering.ts:31 har kategorin 'kvitton' men ingen post i NAVPOSTER, så kategorin syns inte (synligaKategorier, rad 150-153). STATUS:267: 5.13 inte påbörjat. Oklarhet 7 (rad 1746): den gamla bokföringsytan är Antons beslut.
- **Åtgärd:** Bygg ui-steg-5-13.md, eller låt Anton besluta att Kvitton stannar i dagens app tills vidare. Då pekas /dashboard/kvitton inte om.
- **Risk om det missas:** Plattformsadmin förlorar kvittoytan, och /dashboard/kvitton leder till en 404.

### UI-10

**Adminytan finns inte under /crm/admin** (saknas, Sebbe eller agent, prioritet: senare)

- **Vad som ska vara sant:** /crm/admin, /crm/admin/kunder[/id], /crm/admin/paket och /crm/admin/logg[/id] finns, och kategorin Plattform har poster.
- **Bevis för läget:** Ingen app/crm/admin. components/crm/app/admin/Demolank.tsx finns men används ingenstans (git grep: bara kommentarer). lib/crm/navigering.ts:33 har kategorin 'plattform' utan poster. docs/crm/parallellt/STATUS-SEBBE.md: 5.14–5.16 'inte påbörjat'. git ls-remote: ingen gren crm-sebbe. Själva skalets delar finns redan: Byt kund, Admin och Demo ligger i Arbetsytemeny.tsx:129-156.
- **Åtgärd:** Bygg ui-steg-5-15.md, 5-16.md och sedan 5-14.md (PAKET-PARALLELLT-ARBETE.md:114-130). Lägg posterna i kategorin plattform med roll: 'plattformsadmin'.
- **Risk om det missas:** /admin kan inte ledas om. Backendens länkar till /admin/kunder?arende= och /admin/handelser (UI-25) blir döda, och admin landar på /admin vid inloggning (lib/actions/auth.ts:201).

### UI-11

**Inloggning, återställning och onboarding i CRM:ets form saknas** (saknas, Sebbe eller agent, prioritet: senare)

- **Vad som ska vara sant:** /login, /auth/reset och /onboarding har CRM:ets form och leder in i /crm.
- **Bevis för läget:** STATUS-MIGRERING.md:273-274 och beställningstabellen rad 289: ui-steg-5-17.md (5.19 och 5.20 i tabellen) är inte påbörjad. HANDOFF-2026-11-28.md § 6: '5.17 byter inte ut dagens sidor ... rörs först i fas 6'. Dagens sidor: app/login/page.tsx, app/auth/reset/page.tsx, app/onboarding/page.tsx.
- **Åtgärd:** Bygg ui-steg-5-17.md som komponenter, visade i förhandsvisningen. Byt sidorna i fas 6 i samma ändring som UI-17 och UI-18.
- **Risk om det missas:** Kunden möter dagens inloggning och onboarding och landar sedan i den gamla arbetsytan.
- **Beror på:** UI-17, UI-18

### UI-12

**Demons luckor väntar på Antons beslut** (väntar på Anton, Anton, prioritet: senare)

- **Vad som ska vara sant:** LX-001–LX-015 (demon, Duo-demon, demobokningen) och demoläget med påhittade leads i CRM-vyerna är avgjorda.
- **Bevis för läget:** STATUS-MIGRERING.md:276 och 292: 'STOPP tills Anton beslutat om demon'. Funktionslistan rad 151: /demo/..., /duo-demo och /boka-demo står oförändrade utanför /crm. Admins Demo-läge i CRM:et finns (Arbetsytemeny.tsx:149-155), men demoleads saknas (LR-009, LR-010, LR-052, LR-095).
- **Åtgärd:** Anton beslutar om demon. Bygg sedan ui-steg-5-20.md.
- **Risk om det missas:** Admins Demo-vy i CRM:et visar tomma Leads-vyer vid säljvisningar.

### UI-13

**STATUS-MIGRERING.md säger fel om 5.2 och 5.18** (saknas, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Statusfilen stämmer med koden, så att nästa agent inte gör om arbete.
- **Bevis för läget:** STATUS-MIGRERING.md:256 säger 5.2 'inte påbörjat', men 6c543796 och e6ee0ba2 bygger Vad ni säljer, Kunskapsbas och Rösten, och HEAD:lib/crm/installningar.ts har dem som byggd: true. STATUS:272 säger 5.18 'Byt kund, Admin/Demo ... inte påbörjat', men Arbetsytemeny.tsx:129-156 har Byt kund, Admin och Demo (byggda i 4.1, AD-008–011). Driftkorten saknas. HANDOFF-2026-11-29.md pekar på docs/crm/VAXLINGEN-TILL-MAIN.md, som inte finns (Test-Path: False).
- **Åtgärd:** Sätt 5.2 till byggt med commits. Skriv i 5.18 att Byt kund och Admin/Demo finns och att bara driftkorten och Admin-översikten återstår. Skapa docs/crm/VAXLINGEN-TILL-MAIN.md med punkterna här.
- **Risk om det missas:** Steg byggs två gånger, och handoffen pekar på ett dokument som inte finns.

### UI-14

**/crm släpper bara in plattformsadmin** (väntar på Anton, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Vid växlingen når varje inloggad, onboardad kund /crm. Grinden för plattformsadmin ersätts av produkt- och tilläggsgrindar.
- **Bevis för läget:** app/crm/layout.tsx:50-52: if (!state.isPlatformAdmin) notFound(). Kommentaren på rad 39-49 hänvisar till Antons svar 2026-11-26 och säger att raden tas bort den dag kunderna släpps in. I main finns /crm inte alls (UI-01), så kunderna når det inte i dag, inte heller bakom en flagga.
- **Åtgärd:** På Antons ord: ta bort rad 50-52 i app/crm/layout.tsx i samma ändring som UI-15, UI-16 och omdirigeringarna (UI-20). Gör det gärna bakom en miljövariabel (CRM_FOR_KUNDER=1), så att main kan bära koden stängd före växlingen och öppnas utan ny deploy av koden.
- **Risk om det missas:** Tas grinden bort för tidigt når kunderna ett halvfärdigt gränssnitt. Glöms den vid växlingen får varje kund 404 på /crm.
- **Beror på:** UI-16, UI-20
- **2026-11-29, agent:** Grinden byggd bakom flaggan i dc16edba: app/crm/layout.tsx släpper in en kund när CRM_FOR_KUNDER=1 och arbetsytans läge är crm (lib/vaxling-server.ts: narCrmForInloggad). Med flaggan av som förut, testat i lib/vaxling.test.ts. Påslaget är Antons.

### UI-15

**Menyposten /crm i dagens skal är bara för admin** (väntar på Anton, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Dagens skal (AppShell) bär antingen en länk till CRM:et för kunderna under övergången, eller tas bort vid växlingen.
- **Bevis för läget:** lib/routes.ts:149-153: { href: '/crm', labelKey: 'nav.crm', product: 'shared', adminOnly: true }. Filtret på rad 170. components/AppShell.tsx:115 har ikonen för /crm.
- **Åtgärd:** Anton väljer: ta bort adminOnly för att släppa in kunderna gradvis, eller låta posten försvinna med det gamla skalet i fas 6.
- **Risk om det missas:** Kunderna hittar inte CRM:et under en övergång, eller ser en länk till en sida som ger 404.

### UI-16

**Tilläggsgrinden stänger hela CRM-skalet, också Leads och Support** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** En kund utan tillägget Snajp CRM (provperioden slut) når Leads, Support, Översikt och Inställningar i det nya gränssnittet. Bara Kunder (Bolag, Personer, Affärer, Uppgifter) och Data (Synk, Spärrar, Utvecklare) grindas på tillägget.
- **Bevis för läget:** components/crm/app/CrmRam.tsx:218-220: if (tillgang === 'saknas') return <TillaggSaknas /> för hela innehållet. Tillagg.tsx:33-46 avgör tillgången med crmAnrop('/v1/me'), och vilket CRM-anrop som helst som får 403 addon_missing stänger skalet. lib/crm/navigering.ts:73-76 och 117-119 sätter inget tillagg: 'crm' på Bolag, Personer, Affärer, Uppgifter, Synk, Spärrar och Utvecklare (funktionslistan rad 69-70 och 86-87 säger 'alla med CRM-tillägget'). STATUS:123-125: också plattformsadmin möts av 'tillägget saknas' när provperioden är slut.
- **Åtgärd:** Flytta TillaggSaknas från Innehall (CrmRam.tsx) till vyerna under Kunder och Data, eller grinda per post i registret. Sätt tillagg: 'crm' på de sju posterna i navigering.ts. Låt /v1/me-svaret bara styra de vyerna. Pröva i förhandsvisningen med ?tillagg=saknas att Iris, Support och Inställningar fortfarande öppnas.
- **Risk om det missas:** Efter växlingen förlorar varje Leads- och Supportkund utan CRM-tillägg hela appen. Det är den största kunden av dagens produkter.
- **2026-11-29, agent:** Byggt i steg 6.1 men INTE committat i dc16edba: tillagg crm på de sju posterna i lib/crm/navigering.ts (navigeringen läser backendens besked, Navlage.crm) och KraverTillagg i vyerna under Kunder och Data i stället för i skalet. Ligger ocommittat i worktree:n tills ytan setts i bild (maskinen hade under 3000 MB ledigt virtuellt minne). Översikten visar sina CRM-kort med fel när tillägget saknas: inte en del av steget.
- **2026-11-29, agent:** Committat i fix(crm): rattelser efter granskning av steg 6.1, sett i bild med ?tillagg=saknas (docs/crm/bilder/fas6/61-bolag-utan-tillagg-*, 61-leads-utan-tillagg-1440, 61-oversikt-utan-tillagg-1440): Kunder och Data försvinner ur menyn och visar helsidan, Leads, Support, Översikten och Inställningar öppnas. lib/vaxling.test.ts fäller TillaggSaknas i CrmRams Innehall. Kvar: Översiktens CRM-kort (Kunder, Väntar på dig, Bolag per relation, Senaste synkarna) och knappen Nytt bolag visas med fel för en kund utan tillägget.
- **2026-11-29, agent:** K1 klart (Sebbes session): Översikten hämtar och visar inget ur CRM:et utan tillägget (components/crm/app/OversiktVy.tsx, useNarCrm i Tillagg.tsx). Inga CRM-kort, inget Nytt bolag, Väntar på dig bär uppgifterna hos Iris. Sett i bild med ?tillagg=saknas&produkter=leads i 1440 ljust, mörkt och 390 (docs/crm/bilder/fas6/k1-*). Inte granskat av en andra agent, inte kört inloggat.
- **2026-11-29, agent:** K1 granskat i två omgångar och rättat på grenen crm-sebbe: beskedet om tillägget är ja, nej eller okänt (useCrmlage), och medan det är okänt står översiktens rad och Väntar på dig som skelett, så att en arbetsyta i provperiod inte först ritas utan tillägget. Utan tillägget, Leads och Support visas helsidan TillaggSaknas. Skalet hämtar inte synken utan tillägget. Mätt med /v1/me fördröjt: inget CRM-anrop före beskedet. Rättningarna ligger inte på crm förrän crm-sebbe slagits ihop dit.

### UI-17

**Onboardingen skickar till /dashboard** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** En kund som blir klar med onboardingen, eller redan är klar och öppnar /onboarding, landar i /crm.
- **Bevis för läget:** lib/actions/onboarding.ts:612: redirect('/dashboard'). lib/auth/onboarding-gate.ts:61: redirect('/dashboard') i redirectIfOnboarded. app/crm/layout.tsx:53-55 kör requireOnboarded, som skickar till /onboarding (onboarding-gate.ts:48). components/crm/app/installningar/ForetagetSektion.tsx:74 länkar till /onboarding.
- **Åtgärd:** Byt målen till /crm vid växlingen. Lägg det i en delad konstant (till exempel lib/routes.ts: STARTSIDA) som proxyn, nasta.ts, auth.ts och onboarding läser, så att växlingen blir en rad.
- **Risk om det missas:** Nya kunder landar i den gamla arbetsytan, eller i en kedja av omdirigeringar, direkt efter onboardingen.
- **Beror på:** UI-14
- **2026-11-29, agent:** dc16edba: onboardingens slut (lib/actions/onboarding.ts) och redirectIfOnboarded (lib/auth/onboarding-gate.ts) går till startsidaForInloggad: /crm/oversikt för en växlad arbetsyta, annars /dashboard.

### UI-18

**Inloggningens startsida är /dashboard och /admin** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Efter inloggning landar kunden i /crm och admin i /crm (eller /crm/admin). Den som redan är inloggad och öppnar /login skickas också till /crm.
- **Bevis för läget:** lib/auth/nasta.ts:10: const STANDARD = '/dashboard'. lib/actions/auth.ts:95 och 496: nextPath = '/dashboard'. auth.ts:189-194 och 201: kund till /dashboard, admin till /admin. auth.ts:199: admin utan tvåfaktor till /settings/tvafaktor. proxy.ts:79-84: inloggad på /login -> /dashboard. lib/auth/nasta.test.ts:22-29 låser '/dashboard' som standard.
- **Åtgärd:** Byt STANDARD och auth.ts-målen till /crm och /crm/admin, och /settings/tvafaktor till /crm/installningar/plattformen/tvasteg när den sektionen är byggd (UI-05). Uppdatera nasta.test.ts. Behåll regeln att en kund som skickas till /admin landar i kundens start.
- **Risk om det missas:** Varje inloggning landar i den gamla appen eller går genom två omdirigeringar. Admin utan tvåfaktor hamnar på en sida som inte finns i CRM:et.
- **Beror på:** UI-05, UI-10, UI-14
- **2026-11-29, agent:** dc16edba: en kund som loggar in landar på /crm/oversikt när arbetsytan växlats (lib/actions/auth.ts: startsidaFor, lib/vaxling-server.ts: startsidaForKund). Den inloggade på /login går via /dashboard, som leder vidare (proxyn kan inte läsa läget). Admin landar på /admin som förut, och tvåfaktorvägen är oförändrad tills /crm/admin och plattformen/tvasteg finns (UI-10, UI-05).
- **2026-12-03, agent:** ocommittat, orkestratören committar: med CRM_FOR_ADMIN=1 landar plattformsadmin i /crm/admin efter inloggningen (lib/actions/auth.ts: adminStartsida) och efter onboardingen och på 404 (lib/vaxling.ts: startsida). Den inloggade på /login går via /dashboard, vars layout leder adminen vidare (adminMalICrm) och kunden genom sidan (vaxlaTillCrm). Testat i lib/vaxling.test.ts, inte kört inloggat.
- **2026-12-03, agent:** ocommittat, orkestratören committar, efter granskningen: en admin i adminvyn som öppnar /login eller /dashboard landar på /crm/admin, i demovyn och kundbesöket på /crm/oversikt. En admin som stoppas av tvåfaktorkravet får /settings/tvafaktor i stället för /crm/admin (startsidaForInloggad), som 404-sidans länk också följer. Testat i lib/vaxling.test.ts.

### UI-19

**Vybytet och adminlayouten leder till /dashboard och /admin** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Vybyte (Admin/Demo, Byt kund) och adminens grindar landar i /crm.
- **Bevis för läget:** lib/actions/vy.ts:70 och 81 returnerar '/dashboard' eller '/admin'. CRM:et ignorerar adressen och laddar om samma sida (components/crm/app/Skalet.tsx:40-45), men dagens bytVyOchOppna (components/dashboard/DashboardContext.tsx:50-53) följer den. app/admin/layout.tsx:63 och 72 skickar till /settings/tvafaktor och /dashboard.
- **Åtgärd:** Vid växlingen: låt vy.ts returnera /crm-adresser, eller ta bort url ur svaret när den gamla appen tas bort. app/admin/layout.tsx försvinner med adminytan (UI-10, fas 6).
- **Risk om det missas:** Admin som byter kund eller vy från en gammal sida hamnar i den gamla appen.
- **Beror på:** UI-10
- **2026-11-29, agent:** dc16edba: adminytans grind skickar en kund till startsidaForInloggad. Vybytet (lib/actions/vy.ts) är adminens och oförändrat tills adminytan finns i det nya (UI-10).
- **2026-12-03, agent:** ocommittat, orkestratören committar: vybytet (lib/actions/vy.ts) svarar /crm/oversikt för demovyn och kundbesöket och /crm/admin för adminvyn när CRM_FOR_ADMIN=1, annars /dashboard och /admin som förut. Adminens grindar (app/admin/layout.tsx, app/crm/admin/layout.tsx) leder till startsidaForInloggad, som för adminen är /crm/admin med flaggan. CrmRam döljer Till arbetsytan med flaggan på. Inte kört inloggat.
- **2026-12-03, agent:** ocommittat, orkestratören committar, efter granskningen: adminens omdirigering sitter i varje sida under /admin, /dashboard och /settings (vaxlaTillCrm), inte i layouterna, som inte renderas om vid navigering i webbläsaren. Proxyn och adminytans och inställningarnas layouter är tillbaka som i HEAD. Målen väljs efter adminens läge: plattformens inställningar bara i adminvyn, Team, adminytan och Kvitton inte i demovyn.

### UI-20

**Inga omdirigeringar till /crm finns** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Varje gammal adress i funktionslistans tabell (rad 112-151) leder till sin nya adress när Anton säger till, med frågeparametrarna bevarade.
- **Bevis för läget:** next.config.ts:100-131 har bara de äldre 308-omdirigeringarna (/snajp-support, /dashboard/leads/kontroll -> /settings/leads, /settings/general, workspaceSlugs -> /dashboard/<slug>). git grep '/crm' i app/dashboard, app/settings, app/admin, lib/actions, lib/auth, next.config.ts och proxy.ts: inget utom menyposten i lib/routes.ts. Funktionslistan rad 114: 'Omdirigeringarna slås på först i fas 6'.
- **Åtgärd:** Skriv omdirigeringarna i en egen fil (lib/vaxling.ts) som next.config.ts eller proxyn läser, påslagna med en flagga. Använd 307 först, så att växlingen går att backa. Byt till 308 när den står fast. Kedjan /companies -> /dashboard/companies (308, sparad i webbläsarna) måste då leda vidare till /crm/bolag. Lägg ett test som går igenom tabellen: varje källa ger rätt mål och målet finns.
- **Risk om det missas:** Bokmärken, mejllänkar, installerade appar och notiser leder till den gamla appen eller till 404. En 308 till fel mål sitter kvar i kundernas webbläsare.
- **Beror på:** UI-21, UI-22, UI-23, UI-24
- **2026-11-29, agent:** dc16edba: tabellen i lib/vaxling.ts (OMDIRIGERINGAR, crmAdress), 307 genom redirect() i app/dashboard och app/settings (vaxlaTillCrm), frågeparametrarna bevarade, bara med CRM_FOR_KUNDER=1 och läget crm. lib/vaxling.test.ts går igenom hela tabellen och kontrollerar att målet finns. Byte till 308 när växlingen står fast.
- **2026-12-03, agent:** ocommittat, orkestratören committar: tabellen utökad efter Antons beställning 2026-12-02 (hela appen): Kvitton för kunden till översikten, och en egen tabell för plattformsadmin (OMDIRIGERINGAR_ADMIN, crmAdminAdress) bakom CRM_FOR_ADMIN. Testet går igenom båda tabellerna, frågeparametrarna och att varje mål finns som sida och som byggd post i lib/crm/navigering.ts.

### UI-21

**Leads-adresserna kräver omdirigering på frågeparametrar** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** /dashboard/leads?vy=korningar|konversationer|uppfoljningar|inkorg|samtal|listor|erbjudanden, ?lead=<id> och &trad= hamnar på rätt /crm/iris-adress.
- **Bevis för läget:** Funktionslistan rad 122-133 skiljer målen på ?vy= och ?del=, och ?vy=inkorg på Inkommande eller Skickat. Det finns ingen sådan omdirigering. Dagens /dashboard är en enda sida (app/dashboard/[[...slug]]/page.tsx). CRM:ets vyer läser ?lead=, ?trad= och ?vy= (till exempel LeadsVy.tsx:183, KonversationerVy.tsx:44).
- **Åtgärd:** Gör omdirigeringen på servern i app/dashboard/[[...slug]]/page.tsx (som kan läsa searchParams), eller som has-villkor per vy i next.config. Bevara ?lead= och gör &trad= till ?trad=. Bestäm vad ?vy=inkorg utan underflik leder till.
- **Risk om det missas:** Länkar till ett lead eller en konversation, i notiser, mejl och bokmärken, öppnar fel vy eller tappar posten.
- **Beror på:** UI-20
- **2026-11-29, agent:** dc16edba: ?vy=, ?del=, ?flik=skickat, ?lead= (går före fliken) och &trad= översätts i lib/vaxling.ts: leadsMal. ?vy=inkorg utan flik leder till Konversationer, Inkommande.

### UI-22

**Inställningarnas gamla och nya sluggar är inte desamma** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Varje /settings/<slug> och /admin/installningar/<slug> leder till rätt /crm/installningar/<nyckel>.
- **Bevis för läget:** Funktionslistan rad 141 säger '/settings/<sektion> -> /crm/installningar/<sektion>', alltså samma namn. lib/routes.ts:267-328 och lib/crm/installningar.ts visar andra namn: affarskontext -> vad-ni-saljer, soul -> rost, leads -> iris, regler -> kundtjanst, mailboxes -> inkorgar, billing -> plan, addons -> tillagg, /admin/installningar/agentinstruktioner -> plattformen/instruktioner, tvafaktor -> plattformen/tvasteg. Lika namn: kunskapsbas, team, notiser, tema. /settings ensam -> foretaget. next.config.ts:112 och 115 leder redan /dashboard/leads/kontroll och /settings/general till gamla sluggar.
- **Åtgärd:** Rätta tabellen i funktionslistan till en uttrycklig karta per slug, och bygg omdirigeringen ur kartan, inte med ett :slug-mönster. Ta med de äldre målen i next.config.ts:112-115 så att de leder ända fram i ett steg.
- **Risk om det missas:** Ett generellt mönster ger 404 för de flesta inställningssidorna, till exempel Plan och fakturering och tvåstegsverifieringen.
- **Beror på:** UI-05
- **2026-11-29, agent:** dc16edba: uttrycklig karta INSTALLNINGSSLUGGAR i lib/vaxling.ts, med general i ett steg. Bara byggda sektioner leds om; /admin/installningar växlas inte (adminen).

### UI-23

**Adresser som saknas i omdirigeringstabellen** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Tabellen täcker varje rutt i dagens app.
- **Bevis för läget:** next.config.ts:12-20: workspaceSlugs innehåller campaigns och emails, som tabellen inte nämner (emails bara via OV-007). Detaljadresser som /dashboard/companies/<id> och /dashboard/contacts/<id> (workspaceSlugs/:path*) saknas. git ls-files: app/admin/[...slug]/page.tsx, app/admin/kunder/[id]/data och /insyn (tabellen säger /data och /insyn), app/admin/arbetsyta och app/admin/installningar/[[...slug]]. /crm leder till /crm/oversikt (app/crm/page.tsx:5), så /dashboard -> /crm blir två omdirigeringar.
- **Åtgärd:** Komplettera tabellen med /dashboard/campaigns, /dashboard/emails, /dashboard/companies/<id>, /dashboard/contacts/<id> (ny adress, troligen /crm/bolag?post= eller /crm/iris/leads?lead=) och /admin/kunder/[id]/data|insyn -> /crm/admin/kunder/[id]?flik=…. Peka /dashboard direkt på /crm/oversikt.
- **Risk om det missas:** Sparade länkar till enskilda bolag och kampanjer ger 404 efter växlingen.
- **Beror på:** UI-20
- **2026-11-29, agent:** dc16edba: campaigns, emails, inbox, analytics, aktivitet, companies/<id> och contacts/<id> (till leadets panel) och /dashboard direkt till /crm/oversikt är med. Adminens adresser (/admin/kunder/[id]/data, /insyn) väntar på adminytan (UI-10).
- **2026-12-03, agent:** ocommittat, orkestratören committar: adminens adresser är med: /admin, /admin/arbetsyta, /admin/kunder[/id[/data|/insyn]], /admin/paket, /admin/korningar[/id], /admin/handelser (?level= blir ?niva=), /admin/testkorningar, /admin/agentanvandning, /admin/bokforingsanvandning, /admin/installningar/<slug> och adminprefixet för kundens vyer, plus /dashboard/kvitton och /dashboard/bokforing. Utan mål med flit: /dashboard/assistant och /admin/assistant (exempelvyn, Antons beslut).
- **2026-12-03, agent:** ocommittat, orkestratören committar, efter granskningen: adminens tabell prövas i alla tre lägena (adminvy, kundbesök, demovy), och testet kontrollerar att läget får öppna varje mål (inställningarnas sektionTillaten och navigeringens roll).

### UI-24

**Flera mål i tabellen finns inte än** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Varje mål i omdirigeringstabellen svarar 200 för en behörig användare innan omdirigeringen slås på.
- **Bevis för läget:** Tabellen (rad 119-149) leder till /crm/att-gora, /crm/larande, /crm/kundtjanst/arenden, /crm/kundtjanst/testchatt, /crm/kundtjanst/overlamnade, /crm/kvitton, /crm/admin, /crm/admin/kunder, /crm/admin/paket och /crm/admin/logg. Ingen av mapparna finns under app/crm, och 13 sektioner under /crm/installningar ger 404 (UI-05).
- **Åtgärd:** Slå bara på omdirigeringar vars mål finns. Ett test kan läsa tabellen och kontrollera att målets mapp finns under app/crm och att sektionen har byggd: true.
- **Risk om det missas:** Kunderna leds från en fungerande gammal sida till 404.
- **Beror på:** UI-05, UI-06, UI-07, UI-09, UI-10
- **2026-11-29, agent:** dc16edba: en adress leds bara om när målet finns (sektionen byggd, sidan under app/crm). Att göra, Lärande, Support, Kvitton och obyggda inställningar står kvar i dagens app, i tabellen med till null.
- **2026-12-03, agent:** ocommittat, orkestratören committar: Att göra, Lärande, Support och Kvitton har mål nu. Testet kontrollerar att varje mål i båda tabellerna har en sida under app/crm (också dynamiska [id]) och en byggd post i navigeringsregistret, och att varje inställningsmål är en byggd sektion.

### UI-25

**Backendens länkar till /admin måste fortsätta fungera** (delvis, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Länkar som backenden skriver i mejl och händelser (till /admin/…) leder till rätt plats efter växlingen, med frågeparametrarna kvar.
- **Bevis för läget:** snajp-support/app/notifications/prioriterat_mejl.py:317 (f'{bas}/admin/kunder?arende={ticket_id}') och :333 (f'{bas}/admin?felrapport={arende_id}'). snajp-support/app/budget.py:149 och kvotfel.py:262 (lank='/admin/handelser'). snajp-support/app/agentcore/insyn.py:171 ('/admin/installningar/agentinstruktioner'), :323 och :327 (f'/admin/kunder/{tenant_id}').
- **Åtgärd:** Ta med ?arende= och ?felrapport= i omdirigeringarna för /admin/kunder och /admin, och se till att /crm/admin och kundsidan läser dem. Alternativt: byt länkarna i backenden när målen finns.
- **Risk om det missas:** Prioriterade ärendemejl till Snajp och kostnadsvarningar leder till en sida som inte finns, eller tappar ärendet.
- **Beror på:** UI-10, UI-20
- **2026-11-29, agent:** dc16edba: /admin växlas inte, så backendens länkar till /admin fungerar som i dag. När adminytan flyttar (UI-10) ska ?arende= och ?felrapport= följa med.
- **2026-12-03, agent:** ocommittat, orkestratören committar, rättat efter granskningen: parametrarna följer med till det nya (/crm/admin/kunder?arende=, /crm/admin?felrapport=, /crm/admin/logg?flik=handelser), men ingen vy läser ?arende= eller ?felrapport=, varken i dag eller i det nya. Länkarna landar alltså på rätt sida men öppnar inte ärendet eller felrapporten. Ingen proxy är inblandad längre: sidorna under /admin anropar växlingen själva.

### UI-26

**Länkar ut från CRM:et till dagens app** (delvis, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Ingen länk i det nya gränssnittet pekar på dagens app efter växlingen, och ingen text hänvisar till 'dagens app'.
- **Bevis för läget:** components/crm/app/CrmRam.tsx:473 'Till arbetsytan' -> /dashboard. Tillagg.tsx:97 -> /admin/kunder och :101 -> /dashboard. SupportOversiktVy.tsx:130, 163 och 180 -> /dashboard/support, :224 -> /dashboard/larande, och texterna på :131 och :164 ('Öppna ärendena i arbetsytan', 'Ärendena öppnas i arbetsytan tills de finns här'). iris/LeadHistorik.tsx:306-307 -> /dashboard/att-gora ('Svara under Att göra i dagens app'). iris/LeadsVy.tsx:1128 ('De kontaktade finns under Skickat i dagens Leads') och :1136 'Kör Iris i Leads' -> /dashboard/leads, fast Kör Iris finns under /crm/iris/korningar. installningar/ForetagetSektion.tsx:74 -> /onboarding. Notiser.tsx:63-67 har en reservväg till /dashboard/leads som är död sedan iris/konversationer är byggd.
- **Åtgärd:** Peka om varje länk när dess mål finns: Kör Iris -> ${bas}/iris/korningar, Skickat -> ${bas}/iris/utkast?vy=skickat, ärendena -> ${bas}/kundtjanst/arenden, Lärande och Att göra -> ${bas}/larande och ${bas}/att-gora, Tillägg -> ${bas}/admin/kunder. Ta bort 'Till arbetsytan' vid växlingen. Ta bort reservvägen i Notiser.tsx. Lägg en invariant som fäller '/dashboard', '/settings' och '/admin' i components/crm/app.
- **Risk om det missas:** Kunden skickas tillbaka till den gamla appen, eller via en omdirigering i en cirkel, och texterna talar om en app som inte finns.
- **Beror på:** UI-06, UI-07, UI-10
- **2026-11-29, agent:** dc16edba: notisernas reservväg till /dashboard borttagen. Byggt men inte committat (bild saknas): Till arbetsytan bara för plattformsadmin, Kör Iris i Leads tomläge till iris/korningar?ny=1, texten om Skickat, tilläggssidans andra knapp till översikten. Kvar: Support-översiktens länkar (Support, sist), Att göra i LeadHistorik.tsx och /onboarding i ForetagetSektion.tsx tills målen finns.
- **2026-12-03, agent:** ocommittat, orkestratören committar: Till arbetsytan i CrmRam döljs när adminen växlats (CRM_FOR_ADMIN). Kvar, och leds vidare av växlingen i stället för att gå fel: Till kunderna i Admin i components/crm/app/Tillagg.tsx (/admin/kunder) och återställningens oppna("/dashboard") i components/crm/app/konto/Aterstallning.tsx.

### UI-27

**Kopierad mejllogik ska slås ihop vid växlingen** (saknas, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** delaMejl och forstaMening finns på ett ställe.
- **Bevis för läget:** STATUS-MIGRERING.md:214-216 och HANDOFF-2026-11-28.md § 6: kopior i lib/crm/iris/mejl.ts, original i components/leads/. 'Vid växlingen (fas 6) ska en av dem bort.'
- **Åtgärd:** I fas 6, när components/leads/ tas bort: behåll lib/crm/iris/mejl.ts och byt importen i det som finns kvar.
- **Risk om det missas:** Två versioner av samma logik glider isär, och utkast delas olika i gammal och ny vy.

### UI-28

**/forhandsvisning/crm blir publik och sökbar i produktionen** (väntar på Anton, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Anton har beslutat om förhandsvisningen ska nås på produktionens domän, och den är i så fall noindex.
- **Bevis för läget:** app/forhandsvisning/crm/[[...vy]]/page.tsx har ingen grind (git grep notFound|arProduktion|noindex i app/forhandsvisning: inga träffar). Den ligger utanför proxyns matcher (proxy.ts:107-125). app/robots.ts:39 utesluter inte /forhandsvisning. app/layout.tsx:29 sätter noindex bara utanför main (lib/miljo.ts: arProduktion = aktivMiljo() === 'main'). Det finns ett prejudikat: 11 andra sidor under app/forhandsvisning/ ligger redan på main. Sidan visar hela CRM:et med påhittad data, alla lägen (?besok=1, ?roll=lasare, ?demo=1) och adminens Byt kund, Admin och Demo.
- **Åtgärd:** Rekommendation: grinda sidan i produktionen med notFound() när arProduktion() och CRM_FORHANDSVISNING inte är '1', eller kräv plattformsadmin. Lägg i alla fall '/forhandsvisning' i robots.ts disallow och sätt metadata robots noindex på sidan. Anton avgör.
- **Risk om det missas:** Hela produktens gränssnitt, adminfunktionerna inräknade, ligger öppet och sökbart på snajp.se, med påhittad data som kan förväxlas med riktig.
- **2026-11-29, agent:** dc16edba: sidan har robots noindex och /forhandsvisning står i robots.txt. Om sidan ska nås alls på produktionens domän är Antons beslut.

### UI-29

**Förhandsvisningen släpper igenom anrop till riktiga API:t** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** I förhandsvisningen når inget anrop den riktiga backenden, och ingen server action körs mot en riktig session.
- **Bevis för läget:** app/forhandsvisning/crm/Forhandsvisning.tsx:1468-1500: anrop som ingen svar-funktion tar hand om går till riktig(in_, init), alltså webbläsarens fetch med besökarens cookies. Bara /api/snajp-support/crm fångas helt (rad 1499-1500). svaraIris slutar med return null (svar/iris.ts:509), och svaraForetaget släpper allt utom /kb, /leads/soul och /leads/context-docs (svar/foretaget.ts). Vilka vyer som faktiskt gör ett anrop som inte fångas är inte prövat.
- **Åtgärd:** Svara 404 med en tydlig kod på varje /api/ (och varje server action-POST) som inte fångas medan sökvägen börjar med /forhandsvisning/, i stället för riktig(). Lägg ett test som kör vyerna i förhandsvisningen och fäller ett anrop som går ut.
- **Risk om det missas:** En inloggad kund eller admin som öppnar förhandsvisningen i produktionen kan få riktig kunddata inblandad i 'påhittad' yta, och i värsta fall utföra en riktig skrivning.
- **2026-11-29, agent:** dc16edba: varje /api/ och server action som förhandsvisningen inte fångar får 404 forhandsvisning_fangar_inte (lib/crm/forhandsvisning.ts), med test i lib/crm/forhandsvisning.test.ts.

### UI-30

**CRM_FORHANDSVISNING får aldrig sättas i produktionen** (okänt, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Produktionens webbtjänst har inte CRM_FORHANDSVISNING=1.
- **Bevis för läget:** proxy.ts:22-27: när variabeln är '1' leds varje adress i matchern (/dashboard, /settings, /onboarding, /crm, /admin, /login, /embed) om till /forhandsvisning/crm. Variabeln sätts bara av scripts/railway_crm_miljo.py:119 för miljön crm (commit 22f421fd). Railways variabler för main är inte lästa (uppdraget förbjuder att röra Railway).
- **Åtgärd:** Läs main-tjänsten web:s variabler (scripts/verify_railway.py eller Railway-CLI, utan att skriva ut värden) och bekräfta att variabeln saknas. Lägg en kontroll i verify_railway.py som fäller main om den finns.
- **Risk om det missas:** Produktionen leder varje inloggning, varje sida i arbetsytan och widgeten till låtsasdata. Det vore ett totalt avbrott.

### UI-31

**Kundens domän: CRM:et grindas inte på värdnamnet** (saknas, agent, prioritet: senare)

- **Vad som ska vara sant:** /crm och /forhandsvisning/crm svarar inte på en kunds egen domän, enligt SK-172–SK-174 ('CRM:et svarar aldrig på kundens domän').
- **Bevis för läget:** Funktionslistan rad 265-267 säger att CRM:et aldrig svarar på kundens domän. app/crm/layout.tsx anropar inte notFoundOnTenant (lib/tenants/server.ts:25). Det gör inte heller app/forhandsvisning/crm eller dagens app/dashboard (git grep notFoundOnTenant: bara marknads- och demosidor). app/layout.tsx:32 och :149 tar bort manifest och installation på kundens domän.
- **Åtgärd:** Lägg await notFoundOnTenant() i app/crm/layout.tsx och i app/forhandsvisning/crm/[[...vy]]/page.tsx. Fråga Anton om dagens /dashboard ska få samma grind.
- **Risk om det missas:** Snajps CRM, och förhandsvisningen med Snajps namn, öppnas under en kunds egen domän.

### UI-32

**Appmanifestet pekar på /dashboard** (delvis, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** En installerad app startar i /crm, genvägarna leder till CRM:ets Leads och Support, och skärmbilderna visar det nya gränssnittet.
- **Bevis för läget:** app/manifest.ts:47 start_url '/dashboard'. :114-127 genvägarna url '/dashboard/support' och '/dashboard/leads'. :77-113 skärmbilderna är tagna ur dagens app (genererade av scripts/generera_butiksbilder.mjs). :58-59 background_color och theme_color är dagens papper (#f6f3ed). id '/?app=snajp' (:42) fryser appens identitet, så start_url går att byta utan att installerade appar dubbleras.
- **Åtgärd:** Byt start_url till /crm, genvägarna till /crm/iris och /crm/kundtjanst, ta nya skärmbilder ur CRM:et (1280x800 wide och 390x664 narrow, måtten måste stämma), och bestäm temafärgen mot CRM:ets marinblå sidofält. Hör till ui-steg-5-18.md, som säger 'Rör inte app/manifest.ts'. Därför görs detta i fas 6.
- **Risk om det missas:** Kunder som installerat appen öppnar den gamla arbetsytan, eller går via en omdirigering, varje gång. Installationsdialogen visar det gamla gränssnittet.
- **Beror på:** UI-14
- **2026-11-29, agent:** dc16edba: manifestet rörs inte, med flit: det hämtas utan kundens session och kan inte veta läget. start_url /dashboard och genvägen /dashboard/leads leder en växlad kund vidare till CRM:et. Nya skärmbilder och temafärg i fas 6.

### UI-33

**Service workern och offlinesidan** (delvis, agent, prioritet: senare)

- **Vad som ska vara sant:** Service workern behandlar /crm som känsligt, och offlinesidan har CRM:ets form.
- **Bevis för läget:** public/sw.js:77-85: arKanslig listar /api/, /dashboard, /admin, /settings och /chat/, men inte /crm. Sidnavigeringar går alltid till nätet först (:105-110), och bara /icons/ cachas (:135-149), så ingen CRM-data cachas i dag. CACHE = 'snajp-v4' (:44). public/offline.html är dagens form. components/InstalleraApp.tsx:51-52 registrerar /sw.js och renderas i rotlayouten (app/layout.tsx:149), alltså också på /crm.
- **Åtgärd:** Lägg /crm i arKanslig för tydlighetens skull. Bygg offlinebeskedet i CRM:ets form (ui-steg-5-18.md), och höj CACHE till snajp-v5 om offline.html ändras.
- **Risk om det missas:** Liten i dag. Ändras cachereglerna senare utan /crm i listan kan CRM-svar hamna i cachen.

### UI-34

**Installera som app saknas i CRM:ets meny** (saknas, Sebbe eller agent, prioritet: senare)

- **Vad som ska vara sant:** CRM:ets arbetsytemeny erbjuder Installera som app där dagens app gör det (SK-150–SK-154).
- **Bevis för läget:** components/crm/app/Arbetsytemeny.tsx:79-167 har ingen post för installation. STATUS-MIGRERING.md:275: 5.21 (beställning ui-steg-5-18.md) inte påbörjat.
- **Åtgärd:** Bygg ui-steg-5-18.md med components/InstalleraApp.tsx som facit för beteendet.
- **Risk om det missas:** Kunder kan inte installera det nya gränssnittet från menyn.

### UI-35

**robots.txt utesluter inte /crm** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** robots.txt i produktionen utesluter /crm (och /forhandsvisning om den lämnas publik).
- **Bevis för läget:** app/robots.ts:39: disallow ['/dashboard', '/settings', '/admin', '/onboarding', '/avregistrera', '/api'].
- **Åtgärd:** Lägg till '/crm' och '/forhandsvisning'.
- **Risk om det missas:** Låg: /crm grindas av inloggningen, men inloggningssidan med ?next=/crm kan indexeras.
- **2026-11-29, agent:** dc16edba: /crm och /forhandsvisning i app/robots.ts disallow.

### UI-36

**404-sidan leder till /dashboard** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** 404-sidan på Snajps domän leder till /crm.
- **Bevis för läget:** app/not-found.tsx:53: <ButtonLink href='/dashboard'>Till dashboard</ButtonLink>. CRM:et har egen felgräns (app/crm/error.tsx) och laddning, men ingen not-found.tsx, så layoutens notFound() visar rotens 404.
- **Åtgärd:** Byt länken till /crm vid växlingen. Överväg en app/crm/not-found.tsx i skalets form.
- **Risk om det missas:** Den som hamnar fel skickas till den gamla appen.
- **2026-11-29, agent:** dc16edba: 404-sidans knapp leder till startsidaForInloggad (/dashboard med flaggan av, utan databasfråga). Ingen egen not-found under /crm.

### UI-37

**Hjälpagentens kunskap beskriver den gamla menyn** (saknas, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Hjälpagenten (kunden snajp-hjalp) svarar med det nya gränssnittets namn och vägar.
- **Bevis för läget:** snajp-support/app/tenants/snajp_hjalp.py:53-66 ('Arbetsytans meny', 'Knappen Meny längst ned i sidomenyn'), :135 (Leads › Körningar), :146 (utkasten under Leads › Översikt), :160 (Leads › Uppföljningar), :187 (Leads › Listor), :203 (Leads › Erbjudanden, i CRM:et Kampanjer), :217 (Inställningar › Iris › Målgrupp och automation), :240 (Inställningar › Kundtjänst), :248 och :273-291 (Inställningar, Hjälp och fel). snajp-support/app/tenants/snajp_kb.py:64 ('Hitta rätt på arbetsytan').
- **Åtgärd:** Skriv om artiklarna efter lib/crm/navigering.ts (kategorierna Kunder, Leads, Support, Data) och lib/crm/installningar.ts, i samma release som växlingen. Fråga Anton om hjälpen ska svara olika beroende på yta under övergången (Arbetsytemeny skickar 'Yta: crm', Arbetsytemeny.tsx:40).
- **Risk om det missas:** Kunden får hjälp som pekar på menyer som inte finns.
- **Beror på:** UI-14

### UI-38

**Tvåspråkigheten: grinden håller men täcker inte .ts-filer** (delvis, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Varje text som syns i CRM:et finns på svenska och engelska, och INV-COPY-001 täcker alla filer som bär sådan text.
- **Bevis för läget:** tests/invariants/test_inv_ui_001.py:30-31 och test_inv_copy_001.py:58 tar med app/crm/**/*.tsx och components/crm/**/*.tsx. Körda 2026-11-29 med 'python -B -m pytest tests/invariants/test_inv_copy_001.py tests/invariants/test_inv_ui_001.py -q -p no:cacheprovider': 8 gröna. Inte i grinden: .ts-filer i lib/crm (navigering.ts och installningar.ts bär Localized), components/crm/app/**/*.ts och app/forhandsvisning/crm. Grindens egen _fynd() körd på dem gav 8 rader i lib/crm, alla data eller backendfraser som koden matchar mot (foretaget.ts:50 och 64, iris/korning.ts:294, iris/saljlista.ts:133-135, iris/utkast.ts:192), och 336 rader i förhandsvisningens påhittade data. Backendens texter för sammanfattning och trattens steg och skäl finns bara på svenska och visas så även på engelska (STATUS-MIGRERING.md:242).
- **Åtgärd:** Ta med lib/crm/**/*.ts och components/crm/app/**/*.ts i YTOR i test_inv_copy_001.py, och märk matchningsfraserna med '// inte-copy'. Lämna förhandsvisningens data utanför. Ge backendens trattsteg en engelsk motsvarighet (en kod och en ordlista i klienten).
- **Risk om det missas:** En svensk text i en .ts-fil, till exempel ett nytt felbesked i lib/crm, når engelska kunder utan att grinden fäller den.

### UI-39

**Navigeringsregistret är inte komplett för växlingen** (delvis, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Varje vy som ersätter en del av dagens app har en post i lib/crm/navigering.ts med rätt synlighet (produkt, tillägg, roll).
- **Bevis för läget:** lib/crm/navigering.ts:70-120: 17 poster, alla byggd: true. Kategorierna kvitton och plattform (rad 31 och 33) saknar poster. Att göra och Lärande finns inte. Kundtjänst har bara översikten. Synk, Spärrar och Utvecklare (rad 117-119) och Kunder (rad 73-76) saknar tillagg: 'crm'.
- **Åtgärd:** Varje steg i UI-03 lägger sin post. Lägg tillagg: 'crm' på de sju posterna (se UI-16). Ett test kan kontrollera att varje post med byggd: true har en mapp under app/crm.
- **Risk om det missas:** Byggda vyer går inte att hitta, eller syns för kunder som saknar tillägget och möts då av helsidan.
- **Beror på:** UI-16

### UI-40

**Ingen vy är prövad inloggad mot riktig backend** (saknas, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Varje CRM-vy är körd inloggad mot en riktig backend (lokala stacken, eller en full stack i miljön crm), med kundbesök och läsroll.
- **Bevis för läget:** HANDOFF-2026-11-29.md § 4: 'Inget är kört inloggat mot riktig backend'. STATUS-MIGRERING.md:60: 'Körning med inloggning mot den lokala stacken: inte påbörjat'. Varje steg 4.1–5.2 står som 'inte kört inloggat'. Förhandsvisningens svar är skrivna efter att backendkoden lästs (HANDOFF-2026-11-28 § 5 punkt 1).
- **Åtgärd:** Kör scripts/lokal_stack.py --apply (kräver Docker och diskutrymme), eller bygg en full stack i Railway-miljön crm med egen Postgres och påhittad kund (HANDOFF-2026-11-28 § 9, kräver Antons ord). Gå igenom varje vy i 1440 och 390, som kund, i kundbesök och med läsroll. Rätta varje fält som heter fel.
- **Risk om det missas:** Fält med fel namn eller form syns först hos kunderna efter växlingen, i alla vyer samtidigt.

### UI-41

**Ingen checklista för sida vid sida-jämförelsen** (saknas, agent, prioritet: senare)

- **Vad som ska vara sant:** Det finns en lista per vy för jämförelsen i fas 6 ('varje vy jämförs med sin gamla, funktion för funktion', PLAN-MIGRERING.md:140), med Antons signatur per område.
- **Bevis för läget:** STATUS-MIGRERING.md:297-299: 'Fas 6: växlingen. Inte påbörjat.' docs/crm/VAXLINGEN-TILL-MAIN.md finns inte (Test-Path False), fast HANDOFF-2026-11-29.md pekar på den.
- **Åtgärd:** Skapa docs/crm/VAXLINGEN-TILL-MAIN.md med en rad per gammal adress: ny adress, steg, byggd, kört inloggat, omdirigering påslagen, Antons ja. Ta punkterna här som grund.
- **Risk om det missas:** Växlingen görs utan en gemensam lista över vad som är kontrollerat, och handoffen pekar på ett dokument som inte finns.
- **Beror på:** UI-02, UI-13

#### Det läsaren inte kunde avgöra

- Under läsningen ändrades worktreet av en annan session: HEAD gick från e6ee0ba2 till 71d53e9b, och ocommittade filer för steg 5.3 dök upp (KundtjanstSektion.tsx, InkorgarSektion.tsx, Stegguide.tsx, lib/crm/support.ts, och ändringar i lib/crm/installningar.ts, InstallningarVy.tsx och Forhandsvisning.tsx). Talen för Inställningar bygger på det committade (git show HEAD:lib/crm/installningar.ts), inte på det som pågår.
- Sammanräkningen per område (UI-03) är en uppskattning. Den räknar ID-intervallen i statusfilens noter för byggda steg och undantar rader statusfilen säger inte är byggda. Intervallen kan omfatta rader som byggaren redovisat som inte byggda i en rapport jag inte läst. Ingen rad är kontrollerad mot koden en och en.
- Jag har inte läst Railways variabler för main (förbjudet i uppdraget). Därför står det som okänt om CRM_FORHANDSVISNING saknas där (UI-30), och om något annat i produktionens webbmiljö påverkar /crm.
- Att förhandsvisningen släpper igenom anrop (UI-29) är läst i koden, inte framkallat. Jag vet inte vilka vyer som faktiskt gör ett anrop som ingen svar-funktion fångar, eller om någon server action körs skarpt därifrån. Vad ni säljer sägs i 6c543796 svara 'ur minnet', och jag har inte kontrollerat hur.
- Om CRM-tillägget ska gälla hela CRM:et eller bara Kunder och Data (UI-16) bygger på funktionslistans rader 69-70 och 86-87 ('alla med CRM-tillägget' bara för Bolag, Personer, Synk och Utvecklare). Jag har inte läst snajp-support/app/crm/tillgang.py, och vet därför inte hur provperioden räknas eller hur många kunder som i dag saknar tillgång.
- Jag har inte avgjort om dagens /dashboard ska grindas på kundens domän (UI-31). Funktionslistan säger att CRM:et aldrig svarar där, men dagens arbetsyta har ingen sådan grind heller, så det kan vara en medveten likhet.
- Om /forhandsvisning/crm ska vara publik i produktionen (UI-28) är Antons beslut. Det finns ett prejudikat: 11 andra förhandsvisningssidor ligger redan publikt på main.
- Jag har inte jämfört innehållet i varje steg mot läsarnas underlag (app-01 till app-10). Byggt betyder här att statusfilen säger byggt och granskat, inte att jag prövat funktionen.

## Säkerhet, sekretess och dataskydd

| Id | Punkt | Prioritet | Läge | Vem | Beror på |
|---|---|---|---|---|---|
| [SEC-01](#sec-01) | Webbgrinden i det nya gränssnittet visar bedömningen bara när svaret bär fälten | Leads skarpt | klart | agent | - |
| [SEC-02](#sec-02) | Backenden skickar prospektets lan till alla kunder | Leads skarpt | klart | Anton | - |
| [SEC-03](#sec-03) | Webbpoolsradens signal_detalj och source_name skalas inte av för kunder som inte får se bedömningen | Leads skarpt | klart | agent | SEC-02 |
| [SEC-04](#sec-04) | Körningens webbpool_startad går ut till alla kunder | Leads skarpt | klart | agent | - |
| [SEC-05](#sec-05) | Vem som ser webbplatsbedömningen: per arbetsyta i koden, per roll i regeln (E1) | Leads skarpt | väntar på Anton | Anton | - |
| [SEC-06](#sec-06) | Produktionens värden för webbgrinden är inte kontrollerade | Leads skarpt | okänt | agent | - |
| [SEC-07](#sec-07) | Bedömningen når inte prompten hos andra kunder | Leads skarpt | klart | agent | - |
| [SEC-08](#sec-08) | Demolänkens data går till alla roller i backenden | Leads skarpt | delvis | agent | SEC-09 |
| [SEC-09](#sec-09) | Driftdatan i supportöversikten (E3) och saknad adminmarkering från proxyn | Support i demo, sist | väntar på Anton | Anton | - |
| [SEC-10](#sec-10) | Kundbesök kan skicka riktiga mejl: utskicken saknar testläge och proxyn stoppar dem inte | Leads skarpt | väntar på Anton | Anton | - |
| [SEC-11](#sec-11) | Andra skrivningar under kundbesök saknar testläge i backenden | Leads skarpt | delvis | Anton | SEC-10 |
| [SEC-12](#sec-12) | Läsrollen i proxyn stoppar varje skrivning, också CRM:ets bilagor | Leads skarpt | klart | agent | - |
| [SEC-13](#sec-13) | Inga automatiska tester för proxyns CRM-grenar | Leads skarpt | saknas | agent | - |
| [SEC-14](#sec-14) | /crm släpper bara in plattformsadmin: grinden måste bytas vid växlingen | Leads skarpt | väntar på Anton | Anton | - |
| [SEC-15](#sec-15) | CRM-backenden nås av varje kund i provperiod genom proxyn, fast ytan är stängd | Leads skarpt | väntar på Anton | Anton | - |
| [SEC-16](#sec-16) | Radskydd (RLS) på varje CRM-tabell | Leads skarpt | delvis | agent | SEC-35 |
| [SEC-17](#sec-17) | Kundisolering i API:t och lagret | Leads skarpt | klart | agent | - |
| [SEC-18](#sec-18) | API-nycklar med omfång: alla medlemmar kan skapa dem, och ingen logg säger vem | senare | väntar på Anton | Anton | - |
| [SEC-19](#sec-19) | DeepSeek-spärren är orörd och CRM:et anropar ingen språkmodell | Leads skarpt | klart | agent | - |
| [SEC-20](#sec-20) | Bilagor: gränser, filtyper och nedladdning | senare | klart | agent | - |
| [SEC-21](#sec-21) | Bilagor: ingen virusskanning, ingen innehållskontroll, och filerna saknar säkerhetskopia | senare | väntar på Anton | Anton | - |
| [SEC-22](#sec-22) | Bilagornas binära väg är aldrig körd mot backenden | senare | okänt | agent | - |
| [SEC-23](#sec-23) | Händelseloggen bär bara fältnamn, och webhooks för personer är tunna | senare | klart | agent | - |
| [SEC-24](#sec-24) | Webhooks: signering, hemlighet och nätvakt | senare | klart | agent | - |
| [SEC-25](#sec-25) | INTEGRATION_NYCKEL måste finnas på api i main för webhookhemligheterna | Leads skarpt | okänt | agent | - |
| [SEC-26](#sec-26) | Webhookjobbet körs i varje miljö: spegeln får inte börja bära CRM-tabellerna | Leads skarpt | klart | agent | - |
| [SEC-27](#sec-27) | Raderingsverktyget täcker CRM:et delvis | senare | delvis | agent | - |
| [SEC-28](#sec-28) | Gallringen omfattar inte CRM:et | senare | saknas | Anton | - |
| [SEC-29](#sec-29) | PUB-avtalet saknar CRM:et som ändamål och nya kategorier | senare | väntar på Anton | Anton | - |
| [SEC-30](#sec-30) | Registerförteckningen saknar CRM:et | senare | saknas | agent | - |
| [SEC-31](#sec-31) | Inga nya underbiträden, men SCB-nyckelns villkor är öppna | senare | väntar på Anton | Anton | - |
| [SEC-32](#sec-32) | Avtalsgrinden täcker inte alla CRM-skrivningar | senare | delvis | agent | - |
| [SEC-33](#sec-33) | Säkerhetshuvuden: ingen CSP och inget skydd mot inramning för /crm | Leads skarpt | saknas | agent | - |
| [SEC-34](#sec-34) | robots.txt stänger inte /crm och /forhandsvisning i produktion | Leads skarpt | klart | agent | - |
| [SEC-35](#sec-35) | Hemlighetsskanningen och CI har aldrig körts på grenens 107 commits | Leads skarpt | saknas | agent | - |
| [SEC-36](#sec-36) | Cookiesidan saknar CRM:ets lagringsnycklar | Leads skarpt | saknas | agent | - |
| [SEC-37](#sec-37) | Synkens felrapport och ärende bär inga personuppgifter | senare | klart | agent | - |
| [SEC-38](#sec-38) | Nya vyer i fas 5 måste ärva läsroll, kundbesök och webbgrind | Leads skarpt | delvis | agent | - |

### SEC-01

**Webbgrinden i det nya gränssnittet visar bedömningen bara när svaret bär fälten** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Ingen CRM-vy, CSV-export eller listkopiering visar webbrevision, webbniva, betyg, brister, platshallare, lan, webbpoolens källa eller en webbpoolsrads signal_detalj om inte backenden lämnat fälten i svaret.
- **Bevis för läget:** lib/crm/iris/webb.ts:1-30 (barWebb, nagonHarBetyg, betyg, forstaBrist). LeadsVy.tsx:317 och 859 (kolumn och filter bara om något betyg finns), LeadPanel.tsx:357 och 529. ListaVy.tsx:181-182, 408, 432, 510 (län, nivå och källa bara när synlig). lib/crm/iris/listor.ts:319 (bedomningSynlig), 322 (arWebbpoolsrad), 395-407 (signalen), 441-461 (byggListCsv: aldrig nivå, revision eller län, signal_detalj tom för webbpoolsrad, source_name bara om synlig). ListorVy.tsx:330-332 (Kopiera till kund döljs för kalla webbpool och crm). Backendens CRM-kod läser aldrig fälten: grep på webbrevision|webbniva i snajp-support/app/crm och app/api/crm*.py ger 0 träffar. tidslinje.py:90 och kundlista.py:35 har uttryckliga kolumnlistor utan bedömningen. Inte kört mot riktig backend (HANDOFF §5 punkt 1).
- **Åtgärd:** Inget att bygga. I varje nytt steg (4.11/4.12-rester, 5.14 Admin, webbpoolen i admin) ska webbfälten läsas BARA via lib/crm/iris/webb.ts eller listor.ts:bedomningSynlig. Lägg gärna en invariant (tests/invariants/test_inv_sec_crm_webb.py) som fäller en fil under components/crm/app som nämner webbrevision|webbniva|\.lan\b|signal_detalj utan att importera webb.ts eller listor.ts.
- **Risk om det missas:** En ny vy som räknar ut eller visar bedömningen själv läcker den till en kund som inte får se den, i strid med projektregeln 2026-10-08.

### SEC-02

**Backenden skickar prospektets lan till alla kunder** (klart, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Fältet lan (länfördelningen) når bara plattformsadmin, Umeå Webbdesign och Alunix i varje API-svar.
- **Bevis för läget:** webbpool.py:97 DOLDA_FALT = ("webbrevision", "webbniva"); dolj på rad 119-120 tar bara bort de två. leads.py:2635 skriver {"lan": lan_for(bolag)} i profilen på VARJE prospekt som en körning skapar, hos alla kunder (_skapa_prospekt_ur_kandidat, rad 2581). postgres.py:72 visar att lan är en kolumn på prospects (migration 108). GET /api/leads/prospects/{id} (leads.py:751-753) och listan utan lista-läge (leads.py:672-673) svarar med raden efter dolj, alltså med lan. listvy.py:30-51 LISTKOLUMNER saknar lan, så bara listläget är rent. STATUS-MIGRERING.md:216 säger 'Rättas i backenden, Antons beslut'.
- **Åtgärd:** Antons beslut: räknas en enskild rads län som en del av bedömningen? Vid ja: lägg "lan" i DOLDA_FALT (snajp-support/app/leads/webbpool.py:97) och utöka tests/api/test_webbbedomning_skrivsvar.py med en kund utanför synliga() som får en rad med lan och kontrollerar att GET /prospects, GET /prospects/{id}, skrivsvaren och GET /listor/{id} saknar fältet. Kör: cd snajp-support && python -m pytest tests/api/test_webbbedomning_skrivsvar.py tests/leads/test_leadslistor.py -q.
- **Risk om det missas:** Länfördelningen, som projektregeln kallar hemlig, går ut i varje prospektsvar till varje kund, också i det nya gränssnittets nätverkstrafik, även om ytan inte visar den.
- **2026-11-29, agent:** Byggt i d146ecb9: lan i webbpool.DOLDA_FALT (webbpool.py). Nytt test i tests/api/test_webbbedomning_skrivsvar.py prövar GET /prospects, GET /prospects/{id}, PATCH-svaret och GET /listor/{id} för en kund utanför synliga() och fäller utan ändringen. Regeln i CLAUDE.md räknar lan-fördelningen som hemlig, så inget nytt beslut krävdes. cd snajp-support && python -m pytest tests/api tests/leads -q -x: 2088 gröna; python -m pytest tests/invariants -q: 855 gröna, 98 hoppade.

### SEC-03

**Webbpoolsradens signal_detalj och source_name skalas inte av för kunder som inte får se bedömningen** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** En listrad ur webbpoolen bär aldrig sitt skäl ('Akut · modernitet 3/10 · …') eller source_name='webbpool' till en kund utanför synliga().
- **Bevis för läget:** GET /api/leads/listor/{id} kör bara webbpool.dolj (leads.py:5073-5074), som lämnar signal_detalj och source_name. webbpool.py:362-367 skapar webbpoolsrader bara hos mottagarna, som ingår i synliga() (webbpool.py:101-105), så i dag uppstår läckan bara om WEBBBEDOMNING_SYNLIG ändras, en mottagare tas bort eller rader flyttas (admin_flytt.py:146-150 tar med signal_detalj, lan, webbniva, webbrevision inom samma kund). Kopiera till kund nollar redan skälet (admin_listor.py:108-110). Gränssnittet döljer det (listor.ts:322, 407, 461). STATUS-MIGRERING.md:216.
- **Åtgärd:** I hamta_leadslista (leads.py:5060-) och i kombinera (leads.py:4929-4965): när far_se är falskt, sätt signal_detalj=None och source_name=None på rader med source_name=='webbpool' eller lista.kalla=='webbpool', samma test som admin_listor.py:108. Test i tests/api/test_webbbedomning_skrivsvar.py.
- **Risk om det missas:** Ändras listan över vem som får se bedömningen ligger hela webbpoolens klartextbedömning kvar i svaren till kunder som inte längre får se den.
- **Beror på:** SEC-02
- **2026-11-29, agent:** Byggt i 222eaed7: webbpool.dolj_listrad nollar signal_detalj och source_name på webbpoolsrader (källan eller listans kalla) i GET /listor/{id} och i svaret från Kombinera listor; den kombinerade listans rader känns igen på source_name. Test i test_webbbedomning_skrivsvar.py, fäller utan ändringen. cd snajp-support && python -m pytest tests/api tests/leads -q -x: 2088 gröna; python -m pytest tests/invariants -q: 855 gröna, 98 hoppade.

### SEC-04

**Körningens webbpool_startad går ut till alla kunder** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Inget i körningens svar avslöjar att webbpoolen finns för en kund som inte får se bedömningen.
- **Bevis för läget:** leads.py:1998 _ARBETSMINNE = {kandidater, webbpool, listspar, utslag, rapporterade} rensar webbpool men inte nyckeln webbpool_startad, som sätts på leads.py:3602-3605 och följer med i GET /api/leads/korningar och /korningar/{id}.
- **Åtgärd:** Lägg "webbpool_startad" i _ARBETSMINNE (snajp-support/app/api/leads.py:1998) och kontrollera att ingen vy läser den: grep -rn webbpool_startad components lib app.
- **Risk om det missas:** Liten: en kund ser att körningen matat en webbpool, alltså att bolagen bedöms för någon annan.
- **2026-11-29, agent:** Byggt i d4123d77: webbpool_startad i _ARBETSMINNE (api/leads.py), bara i API:t så att flaggan överlever återtag. Ny läcka hittad och stängd i samma commit: GET /api/jobs/{id} svarade med hela körningstillståndet (kandidater, webbpool med län); get_job skär nu med _utan_kandidater. grep webbpool_startad i components, lib, app: 0 träffar. Test i tests/api/test_korningar.py. cd snajp-support && python -m pytest tests/api tests/leads -q -x: 2088 gröna; python -m pytest tests/invariants -q: 855 gröna, 98 hoppade.

### SEC-05

**Vem som ser webbplatsbedömningen: per arbetsyta i koden, per roll i regeln (E1)** (väntar på Anton, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Ett beslutat och dokumenterat svar på om plattformsadmin ser bedömningen när den tittar på en vanlig kund, och koden följer det.
- **Bevis för läget:** webbpool.py:108-116 far_se avgör på arbetsytans slug eller id, aldrig på användarens roll. CLAUDE.md säger plattformsadmin och de två webbyråerna. HANDOFF-2026-11-28.md §7 punkt 6 och STATUS-MIGRERING.md:10 (E1) står öppna. Det nya gränssnittet följer koden (webb.ts:4-10).
- **Åtgärd:** Anton beslutar. Skriv beslutet i docs/BESLUT.md. Ska plattformsadmin se den i kundvyn behövs en adminmarkering från proxyn (se SEC-09), annars räcker koden som den är.
- **Risk om det missas:** Regel och kod säger olika saker. En senare ändring 'efter regeln' kan öppna bedömningen för fel roll.

### SEC-06

**Produktionens värden för webbgrinden är inte kontrollerade** (okänt, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** WEBBBEDOMNING_SYNLIG, WEBBPOOL_UTESLUT, WEBBPOOL_INSPIRATION och mottagarlistan på api i main ger exakt plattformsadmin, Alunix och Umeå Webbdesign.
- **Bevis för läget:** webbpool.py:94-105: SYNLIGA = ("kund-ea08b974", "kund-362d9dc5") som standard, och WEBBBEDOMNING_SYNLIG ersätter listan helt om den är satt. Railway lästes inte (uppdraget förbjuder det).
- **Åtgärd:** Läs variablerna på api i main och development med Railways CLI eller API, utan att skriva ut andra värden, och jämför med slugs i ss_tenants. Skriv utfallet i STATUS-MIGRERING.md.
- **Risk om det missas:** En felsatt variabel i main ger bedömningen till fel kund, eller tar den från en webbyrå, utan att något test märker det.

### SEC-07

**Bedömningen når inte prompten hos andra kunder** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Research, utkast och AI-hjälpen i redigeraren får aldrig webbrevision för en kund utanför synliga().
- **Bevis för läget:** leads_research_v2.py:430-445: utan far_se blir webbrevision {} eller {saknas: True}. CRM:ets AI-hjälp skickar bara companyName, signal (lagesbeskrivning plus signaler), offer och contactName (lib/crm/iris/utkast.ts:166-171, 212-226; LeadUtkast.tsx:258, UtkastPanel.tsx:193). app/api/email-studio/route.ts är inte ändrad på grenen (git diff --stat tom).
- **Åtgärd:** Inget. Håll Studiokontext utan webbfält när nya vyer använder redigeraren.
- **Risk om det missas:** Bedömningen kan synas i ett utkast som går till kunden eller mottagaren.

### SEC-08

**Demolänkens data går till alla roller i backenden** (delvis, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Klick och besök på demolänken (lista och per erbjudande) syns ENDAST i Admin-översikten, enligt Antons beslut 2026-11-29, och backenden lämnar dem bara till plattformsadmin.
- **Bevis för läget:** GET /api/leads/demobesok (leads.py:1901-1930) och GET /api/leads/erbjudanden (leads.py:1864-1869, resultat ur erbjudanden.sammanstall med UTFALLSFALT klick och besok, erbjudanden.py:678 och 696) har bara Depends(require_tenant): varje kund, läsroll och kundbesök får datan. Beslutet står i docs/BESLUT.md:37-40. Det nya gränssnittet visar datan bara i components/crm/app/admin/Demolank.tsx, som ingen vy monterar än (steg 5.14), och Erbjudanden.tsx:86-87 och 744 visar den inte. Dagens app visar den för kunden: components/leads/IrisErbjudanden.tsx:726. STATUS-MIGRERING.md:262.
- **Åtgärd:** Flytta läsningen till en master-grindad adminväg, till exempel GET /api/admin/demolank/{tenant_id} i en ny snajp-support/app/api/admin_demolank.py med router-dependency require_master_key, som också fångas av INV-SEC-013. Ta bort klick och besök ur /api/leads/erbjudanden-svaret (eller nolla dem utan adminmarkering), och låt Demolank.tsx anropa adminvägen när 5.14 byggs. Test: en kundnyckel får 403/404 på adminvägen och inga klick- eller besöksfält i /leads/erbjudanden.
- **Risk om det missas:** Kunden ser vilka mottagare som klickat och besökt demon, data som Anton bestämt bara ska vara plattformsadminens, och dagens app visar den redan i dag.
- **Beror på:** SEC-09
- **2026-11-29, agent:** Backenden byggd i efada10f: GET /api/leads/demobesok borttagen, /api/leads/erbjudanden utan klick, besok och andelarna (erbjudanden.utan_demolank), ny master-väg GET /api/admin/tenants/{id}/demolank i api/admin.py (INV-SEC-013 grön). Test tests/api/test_demolank_bara_admin.py. Kvar: dagens app (IrisErbjudanden.tsx) visar klick och besök som 0 och besökslistan ett felmeddelande; rättningen (dölj när fältet saknas, besökslistan bort) är skriven men inte committad eftersom ytan inte kunde ses (under 2 GB ledigt minne). Demolank.tsx ska anropa adminvägen när 5.14 byggs; lib/crm/iris/kampanjer.ts:hamtaDemobesok pekar på den borttagna vägen. cd snajp-support && python -m pytest tests/api tests/leads -q -x: 2088 gröna; python -m pytest tests/invariants -q: 855 gröna, 98 hoppade.

### SEC-09

**Driftdatan i supportöversikten (E3) och saknad adminmarkering från proxyn** (väntar på Anton, Anton, prioritet: Support i demo, sist)

- **Vad som ska vara sant:** Tokens, cacheandel, modell och körningar i supportöversiktens svar når bara plattformsadmin, och backenden kan avgöra det även när kundens egen nyckel används.
- **Bevis för läget:** snajp-support/app/support_oversikt.py:181 lägger "drift" i svaret till varje kund. Bara vyn grindar: SupportOversiktVy.tsx:230 (isPlatformAdmin). X-Snajp-Admin skickas bara med master-nyckeln (app/api/snajp-support/_lib.ts:218-226). HANDOFF-2026-11-28.md §7 punkt 5 och STATUS-MIGRERING.md:10-12 (E3, ska rättas före fas 5).
- **Åtgärd:** Anton väljer: (a) proxyn sätter en signerad adminmarkering på varje anrop från en plattformsadmin (även med kundens nyckel) och backenden litar bara på den när användaren står i platform_admins, eller (b) adminens drift- och demolänksdata hämtas över master-vägen. Bygg sedan grinden i support_oversikt.py och samma mönster för SEC-08.
- **Risk om det missas:** Driftuppgifter som är Snajps interna går ut i varje kunds nätverkstrafik, och samma brist hindrar en riktig grind för demolänken.

### SEC-10

**Kundbesök kan skicka riktiga mejl: utskicken saknar testläge och proxyn stoppar dem inte** (väntar på Anton, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** När plattformsadmin tittar som kund kan inget anrop skicka ett riktigt mejl, oavsett vilken yta som anropar.
- **Bevis för läget:** Proxyn lägger bara till is_test (app/api/snajp-support/_auth.ts:69-84) och stoppar bara CRM-skrivningar (rad 56-67). POST /api/leads/queue/{id}/approve (leads.py:2339-2366) och /queue/{id}/skicka-nu (leads.py:2425-2443) läser inte is_test och anropar skicka_godkant direkt. Samma för schemalagg (2368), korningar/*/utkast/skicka och skicka-jobb (2152, 2170), konversationer/*/utkast/skicka (leads_konversationer.py:326), kampanjer/*/skicka och skicka-jobb (leads_kampanjer.py:247, 259) och listor/*/koa. STATUS-MIGRERING.md:215: 'Dagens app kan fortfarande skicka riktiga mejl under kundbesök. Antons beslut: spärr i proxyn?' Det nya gränssnittet stänger knapparna (useSkrivratt("skicka")), men det skyddar inte ett direkt anrop.
- **Åtgärd:** Anton beslutar om spärren. Vid ja: i _auth.ts, efter läsrollsspärren, returnera 403 {detail:{code:"impersonation_no_send",message,meddelande}} när tenant.impersonerar && arSkrivning && backendPath matchar /^\/api\/leads\/(queue\/[^/]+\/(approve|skicka-nu)|queue\/schemalagg|korningar\/[^/]+\/utkast\/skicka|konversationer\/[^/]+\/utkast\/skicka|kampanjer\/[^/]+\/skicka|listor\/[^/]+\/koa)/. Lägg en invariant som listar varje backendrutt som anropar skicka_godkant eller send_provider och kräver att den står i proxyns lista. Skriv beslutet i docs/BESLUT.md.
- **Risk om det missas:** Ett klick i dagens app, eller ett anrop förbi gränssnittet, under ett kundbesök skickar ett riktigt kallmejl i kundens namn.
- **2026-11-29, agent:** Byggt i d1f8f34e, väntar på Antons ja: UTSKICK_VAGAR och 403 impersonation_no_send (sv och en) i app/api/snajp-support/_auth.ts före is_test-grenen. INV-SEC-015 (tests/invariants/test_inv_sec_015.py, ARCHITECTURE_INVARIANTS.md) hittar nio sändande rutter och kräver att de och schemalägg/koa matchar; provmejlet och supportutkastets godkännande är med utöver punktens lista. Avgränsad tsc på _auth.ts utan fel. Beslutet är inte skrivet i BESLUT.md: det skrivs när Anton sagt ja. cd snajp-support && python -m pytest tests/api tests/leads -q -x: 2088 gröna; python -m pytest tests/invariants -q: 855 gröna, 98 hoppade.

### SEC-11

**Andra skrivningar under kundbesök saknar testläge i backenden** (delvis, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Under kundbesök skriver ingen ändpunkt till kundens riktiga data utan att den hanterar is_test.
- **Bevis för läget:** STATUS-MIGRERING.md:217: konversationerna, Iris inställningar (LeadsConfigRequest), önskemål, samtal, import, kombinera, kampanjer och erbjudanden saknar testläge. STATUS:214: POST /leads/notiser/last svarar 422 på is_test. Det nya gränssnittet stänger skrivandet (useSkrivratt, STATUS:113-118, 262), men proxyn släpper igenom anropen med is_test, som backenden ignorerar.
- **Åtgärd:** Samma beslut som SEC-10, men allmännare: under kundbesök släpper proxyn bara skrivningar mot en uttrycklig lista av vägar som bevisat hanterar is_test (allowlist i _auth.ts), allt annat ger 403. Alternativt: backenden får testläge per ändpunkt. Lista vägarna med grep -n 'is_test' snajp-support/app/api/leads*.py.
- **Risk om det missas:** Kundbesöket ändrar kundens riktiga inställningar, samtal och listor, och efter växlingen finns ingen gammal yta som visar att det hänt.
- **Beror på:** SEC-10

### SEC-12

**Läsrollen i proxyn stoppar varje skrivning, också CRM:ets bilagor** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** En användare med rollen viewer kan inte skriva något i backenden, varken via den allmänna proxyn eller via bilagornas binära väg.
- **Bevis för läget:** app/api/snajp-support/_auth.ts:47-50 (403 lasroll för varje icke-GET). app/api/snajp-support/crm/_binar.ts:34 (samma för uppladdning) och 35-37 (kundbesök skriver inget i CRM:et). Bilagornas rutter anropar requireSnajpTenant själva (attachments/route.ts:21-26, [id]/content/route.ts:11-16) så att INV-SEC-010 ser grinden. Steg 5.19 stänger knapparna i de äldre CRM-vyerna (04ef9b3d, 179e8539; STATUS-MIGRERING.md:262).
- **Åtgärd:** Inget i koden. Se SEC-13 för tester.
- **Risk om det missas:** —

### SEC-13

**Inga automatiska tester för proxyns CRM-grenar** (saknas, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Ett test fäller en ändring som tar bort kundbesökets CRM-spärr i _auth.ts eller läsrolls- och storleksspärren i _binar.ts.
- **Bevis för läget:** grep -rn 'impersonation_read_only' i tests och *.test.ts ger inga träffar. Ingen test- eller invariantfil nämner lasroll för CRM-vägarna (grep -rln 'lasroll' tests/invariants gav 0).
- **Åtgärd:** Lägg tests/invariants/test_inv_sec_crm_proxy.py (statisk läsning, som INV-SEC-010): kräver att _auth.ts har grenen tenant.impersonerar && arSkrivning && backendPath.startsWith("/api/crm/") före is_test-grenen, och att _binar.ts prövar LASROLL, impersonerar och MAX_KROPP före arrayBuffer(). Eller en node:test i app/api/snajp-support/crm/_binar.test.ts med mockad requireSnajpTenant.
- **Risk om det missas:** En refaktorering av proxyn kan ta bort spärren tyst, och då skriver kundbesöket i kundens riktiga CRM.

### SEC-14

**/crm släpper bara in plattformsadmin: grinden måste bytas vid växlingen** (väntar på Anton, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** När CRM:et ersätter dagens app i main når kunderna /crm genom en grind som är beslutad, och inga andra grindar (onboarding, demo, läsroll) försvagas.
- **Bevis för läget:** app/crm/layout.tsx:50-52 notFound() för alla som inte är plattformsadmin; kommentaren rad 41-49 säger att raden tas bort den dag kunderna släpps in och att tillägget då är den grind som återstår. HANDOFF §6 Fas 6 och §7 punkt 10: kräver Antons ord.
- **Åtgärd:** I fas 6, med Antons ja: ersätt grinden i app/crm/layout.tsx med samma kontroll som app/dashboard/layout.tsx (inloggning, onboarding, plattformsadmin till rätt vy) plus tilläggets besked från backenden. Lägg /crm i robots.ts disallow (se SEC-31). Pröva inloggat som owner, member, viewer och kundbesök innan release-PR:en.
- **Risk om det missas:** Antingen når ingen kund det nya gränssnittet, eller så öppnas det utan att roller och onboarding prövats.
- **2026-11-29, agent:** Grinden bytt bakom flaggan i dc16edba: onboardinggrinden, läsrollen och kundbesöket som förut; en admin som stoppas av tvåfaktorkravet släpps inte in som kund. Påslaget och provet inloggat (owner, member, viewer, kundbesök) återstår.

### SEC-15

**CRM-backenden nås av varje kund i provperiod genom proxyn, fast ytan är stängd** (väntar på Anton, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Det är ett medvetet val vilka kunder som når CRM-API:t (nycklar, webhooks, bilagor) i main innan fas 6.
- **Bevis för läget:** tillgang.py:46-54: en kund utan arbetsyta, med tillägget, eller inom provperioden får tillgång. crm.py:24-25 och crm_v1.py:79-80 grindar bara på det. Catch-all-proxyn vidarebefordrar varje sökväg till /api/<path> (app/api/snajp-support/[...path]/route.ts:16-18), så en inloggad kund kan anropa /api/snajp-support/crm/nycklar och skapa en nyckel med crm:admin eller registrera en webhook, trots att /crm ger 404.
- **Åtgärd:** Anton väljer: lämna öppet (kundens egen data), eller låt tillgang.har_tillgang kräva en flagga CRM_OPPEN=1 (av i main) tills fas 6. Skriv valet i docs/BESLUT.md.
- **Risk om det missas:** Kunder kan skapa nycklar och webhooks som skickar deras data vidare innan någon i Snajp vet att funktionen används.
- **2026-11-29, agent:** Byggt i e9ce9f20, väntar på Antons ja: tillgang.avgor räknar provperioden bara när CRM_OPPEN=1 (Settings.crm_oppen, av som standard); tillägget crm i addons och kunder utan arbetsyta som förut. /v1/me svarar 403 addon_missing direkt, så useCrmlage får 'saknas'. Plattformsadmins egen arbetsyta behöver tillägget om den bara har provperiod. tests/crm: 271 gröna. Beslutet skrivs i BESLUT.md när Anton sagt ja.

### SEC-16

**Radskydd (RLS) på varje CRM-tabell** (delvis, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Varje crm_*-tabell har tenant_isolation med force row level security, och lagret frågar alltid genom en kundskopad anslutning.
- **Bevis för läget:** Migration 160:242-253 (sex tabeller), 162:92-102 (tre), 164:211-222 (sex), 166:83-90 (crm_sparrar): enable och force RLS, policyn tenant_isolation, grant till snajp_app. Bara två oskopade läsningar, båda på workspaces och avsiktliga: tillgang.py:63 och supportrapport.py:222. RLS-testet test_crm_lagring.py:235-260 prövar bara crm_bolag, crm_anslutningar, crm_synkkorningar och crm_idempotens, inte personer, externa_id, handelser, webhooks, leveranser, affärssteg, affärer, uppgifter, anteckningar, aktiviteter, bilagor eller sparrar. Migrationerna är aldrig körda mot Railway (STATUS-MIGRERING.md:29-30).
- **Åtgärd:** Utöka test_rls_en_kund_nar_aldrig_en_annans_rader i snajp-support/tests/db/test_crm_lagring.py till alla 16 crm_*-tabeller (en rad per tabell hos kund a, count 0 hos kund b, insert i a:s namn från b fäller InsufficientPrivilegeError). Lägg en statisk kontroll som läser db/migrations och kräver force row level security för varje create table public.crm_*. Kör i CI via PR:en (SEC-35).
- **Risk om det missas:** En tabell utan fungerande policy märks först när en kund ser en annan kunds anteckningar eller filer.
- **Beror på:** SEC-35

### SEC-17

**Kundisolering i API:t och lagret** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Varje fråga bär tenant_id, och en koppling till en annan kunds post avvisas.
- **Bevis för läget:** tests/crm/test_api.py:74 (annan kund kan inte dra in nyckeln), 98-101 (samma orgnr hos annan kund är egen post, person kan inte knytas till annan kunds bolag); tests/db/test_crm_lagring.py:189 och 501; tidslinje.py:117-120 och kundlista.py:43 har tenant_id = $1 i frågan och går genom storage._scoped. webhooks.py:226-245 och 343-357 läser kön per kund. HANDOFF §5: 359 gröna i minnet, inte kört mot Railway.
- **Åtgärd:** Inget utöver SEC-16.
- **Risk om det missas:** —

### SEC-18

**API-nycklar med omfång: alla medlemmar kan skapa dem, och ingen logg säger vem** (väntar på Anton, Anton, prioritet: senare)

- **Vad som ska vara sant:** Bara den som får (beslutad roll) kan skapa och dra in CRM-nycklar och webhooks, och det syns i efterhand vem som gjorde det.
- **Bevis för läget:** crm.py:40-56: POST och DELETE /api/crm/nycklar kräver bara require_tenant, så owner och member kan (viewer stoppas i proxyn). nycklar.py sparar bara sha256 (rad 19, 63) och skriver ingen skapare eller loggrad (grep logga|audit i nycklar.py och crm.py: 0). Rollerna är owner, member, viewer (lib/actions/team.ts:31). require_tenant avvisar nycklar utan '*' utanför CRM-API:t (deps.py:65-85).
- **Åtgärd:** Anton beslutar om owner-only. Vid ja: proxyn skickar redan X-Snajp-User; låt webben bära rollen eller kontrollera owner i en server action före anropet. Lägg created_by (X-Snajp-User) på ss_api_keys och crm_webhooks i en ny additiv migration, och en rad i crm_handelser eller audit_logs vid skapa och dra in.
- **Risk om det missas:** En medlem kan skapa en nyckel med crm:admin eller en webhook som skickar kundens register till en egen adress, och ingen kan se vem.

### SEC-19

**DeepSeek-spärren är orörd och CRM:et anropar ingen språkmodell** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Settings.llm_provider_fault fäller fortfarande uppstarten i main och development, och ingen ny CRM-väg skickar kunddata till en modell.
- **Bevis för läget:** git diff origin/development...HEAD -- snajp-support/app/config.py ändrar bara tre nya inställningar (crm_stadjobb, crm_supportarenden, scb_api_nyckel); llm_provider_fault (config.py:823-) är oförändrad, liksom anropet i main.py:125-132. grep llm|anthropic|gemini|deepseek|vertex i snajp-support/app/crm och app/api/crm*.py ger bara falska träffar (re.fullmatch). lib/llm och app/api/email-studio är oförändrade på grenen.
- **Åtgärd:** Inget.
- **Risk om det missas:** —

### SEC-20

**Bilagor: gränser, filtyper och nedladdning** (klart, agent, prioritet: senare)

- **Vad som ska vara sant:** Högst 10 MB per fil och 500 MB per kund, bara tillåtna filtyper där angiven typ passar ändelsen, alltid nedladdning med nosniff och utan cache.
- **Bevis för läget:** objekt.py:67-68 (MAX_BILAGA 10 MB, MAX_BILAGOR_PER_KUND 500 MB), 75-88 (pdf, png, jpg, webp, gif, txt, csv, docx, xlsx, pptx), 568-576 (filtyp: html döpt till .pdf avvisas), 579-600 (kvot efter tömda papperskorgar). crm_v1_objekt.py:781-798 (Content-Disposition attachment, X-Content-Type-Options nosniff, Cache-Control private no-store). _binar.ts:20 och 38-41 (11 MB prövas före läsning), 67-73. Test: tests/crm/test_objekt_ovriga.py:187 och 218.
- **Åtgärd:** Inget i koden. Prövas mot riktig backend i SEC-22.
- **Risk om det missas:** —

### SEC-21

**Bilagor: ingen virusskanning, ingen innehållskontroll, och filerna saknar säkerhetskopia** (väntar på Anton, Anton, prioritet: senare)

- **Vad som ska vara sant:** Det är beslutat om uppladdade filer ska skannas, och kundfilerna i databasen omfattas av en säkerhetskopia.
- **Bevis för läget:** grep virus|clam|magic i snajp-support/app/crm och app/api/crm_v1*.py: 0 träffar. filtyp (objekt.py:568-576) litar på ändelse och angiven typ, inte på filens innehåll. Filerna ligger som bytea i crm_bilagor (objekt.py:596-598, migration 164:177-). JURIDIK_ATGARDER.md:47 (4b): produktionsdatabasen har ingen säkerhetskopia.
- **Åtgärd:** Anton beslutar: (a) godta utan skanning och skriv det i PUB-avtalets Bilaga 2, eller (b) skanna vid uppladdning (till exempel ClamAV som egen tjänst i Railway, Amsterdam) innan raden sparas. Säkerhetskopian följer beslutet i JURIDIK 4b.
- **Risk om det missas:** En skadlig fil som en användare laddar upp kan laddas ned av en kollega, och en förlorad databas tar kundernas filer med sig.

### SEC-22

**Bilagornas binära väg är aldrig körd mot backenden** (okänt, agent, prioritet: senare)

- **Vad som ska vara sant:** Uppladdning, nedladdning, 413, läsroll och kundbesök är prövade inloggat mot en riktig backend innan release.
- **Bevis för läget:** STATUS-MIGRERING.md:43: 'Proxyvägen är typkontrollerad men inte körd mot backenden'. HANDOFF §5 punkt 1: ingenting kört inloggat.
- **Åtgärd:** I en lokal stack (scripts/lokal_stack.py --apply) eller en egen Railway-stack utan spegeldata: ladda upp en pdf, en 10,5 MB-fil (413), en html döpt .pdf (422 file_type_not_allowed), ladda ned (Content-Disposition attachment), och pröva som viewer och under kundbesök (403). Skriv utfallet i STATUS-MIGRERING.md.
- **Risk om det missas:** En binär väg som förstör filen eller släpper igenom en skrivning syns först hos en kund.

### SEC-23

**Händelseloggen bär bara fältnamn, och webhooks för personer är tunna** (klart, agent, prioritet: senare)

- **Vad som ska vara sant:** crm_handelser lagrar vilka fält som ändrades, aldrig värdena, och en webhook om en person eller enskild firma bär bara id, typ och fältnamn.
- **Bevis för läget:** handelser.py:9-11 ('Loggen bär VILKA fält som ändrades, aldrig värdena'), 97-99 (insert med falt som sorterade namn), 51-61 (ar_tunn för person, enskild firma, privatperson), 122-128. Test: tests/crm/test_objekt_ovriga.py:390 (webhooken bär ingen fil).
- **Åtgärd:** Inget.
- **Risk om det missas:** —

### SEC-24

**Webhooks: signering, hemlighet och nätvakt** (klart, agent, prioritet: senare)

- **Vad som ska vara sant:** Varje leverans är HMAC-SHA256-signerad med tid, hemligheten är krypterad i vila och visas en gång, och bara publika https-adresser nås.
- **Bevis för läget:** webhooks.py:9-14 och 90-92 (signera: HMAC-SHA256 över 't.kropp'), 262-272 (X-Snajp-Signature t=…,v1=…, X-Snajp-Delivery), 121-131 (whsec_ + token_urlsafe(32), hemligheter.kryptera, Fernet), 18-22 (sju försök, avstängd efter 20 fel i rad). natvakt.py:64-86 (is_global, bara https), 18-25 (DNS-ombindning dokumenterad som kvarstående). Test: tests/crm/test_handelser_webhooks.py:194. Inte prövat mot riktig mottagare (HANDOFF §5 punkt 5).
- **Åtgärd:** Pröva mot en riktig mottagare i en testmiljö (till exempel en egen tjänst som verifierar signaturen) innan release. Dokumentera verifieringen för kunden i docs/crm/API.md om det saknas.
- **Risk om det missas:** —

### SEC-25

**INTEGRATION_NYCKEL måste finnas på api i main för webhookhemligheterna** (okänt, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** api-tjänsten i main har en Fernet-nyckel i INTEGRATION_NYCKEL med säkerhetskopia, så att webhookhemligheter kan sparas och läsas.
- **Bevis för läget:** hemligheter.py:65-75: utan nyckel i en miljö med riktig kunddata kastas IngenNyckelError, alltså faller POST /api/crm/v1/webhooks. scripts/integration_nyckel.py:2-39 är verktyget. DEPLOY.md nämner varken INTEGRATION_NYCKEL, CRM_STADJOBB, CRM_SUPPORTARENDEN eller SCB_API_NYCKEL (grep: 0 träffar). Railway lästes inte.
- **Åtgärd:** Kör scripts/integration_nyckel.py i kontrolläge mot main (värdet skrivs aldrig ut). Lägg de fyra variablerna i DEPLOY.md under main: INTEGRATION_NYCKEL (krävs), CRM_STADJOBB och CRM_SUPPORTARENDEN (på som standard), SCB_API_NYCKEL (tom = 503).
- **Risk om det missas:** Webhooks går inte att skapa i produktion, och en roterad nyckel utan den gamla i listan gör alla sparade hemligheter oläsbara.

### SEC-26

**Webhookjobbet körs i varje miljö: spegeln får inte börja bära CRM-tabellerna** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Development levererar aldrig webhooks som hör till produktionens kunder.
- **Bevis för läget:** main.py (diff): run_webhookjobb startas alltid. scripts/railway_synk.py:118-149 (SYNK) saknar alla crm_*-tabeller, och migration 160:228-233 säger att tabellerna inte speglas. Development har därför inga av produktionens webhooks.
- **Åtgärd:** Om CRM-tabellerna någon gång läggs i SYNK: lägg samtidigt en spärr i webhooks.kor_varv som inte skickar i en spegel (samma mönster som scheduler.skickas_har / mirror_meta.lage = 'envags'), och ett test.
- **Risk om det missas:** En spegling av crm_webhooks skulle få development att skicka kundens data en gång till till kundens mottagare.

### SEC-27

**Raderingsverktyget täcker CRM:et delvis** (delvis, agent, prioritet: senare)

- **Vad som ska vara sant:** scripts/gdpr_radera.py hittar och raderar (eller tar medvetet beslut om) varje CRM-uppgift om en registrerad, och verktyget är provkört.
- **Bevis för läget:** gdpr_radera.py:101-103 hittar en CRM-person bara på epost, inte på telefon, mobil eller namn. Täckt: crm_externa_id, crm_webhook_leveranser, crm_bilagor, crm_anteckningar, crm_aktiviteter, crm_personer (133-143), MANUELLT crm_bolag och crm_affarer (202-206), FRITEXT (237-245). Saknas helt i alla listor: crm_sparrar (värde är e-post eller nummer; bör stå i BEHALLS som suppressions), crm_idempotens (svar jsonb med hela svaret, rensas bara vid kundens nästa skrivning, lagring.py:1123 och 1148-1156), crm_handelser (aktor), crm_webhooks (url). tests/test_gdpr_radera.py:107-109 fångar bara kolumnnamn som email|namn|telefon|adress, så varde, svar och kropp passerar. snajp-support/tests/db/test_gdpr_radera_db.py nämner inget crm_ (grep 0). JURIDIK_ATGARDER.md:71 (18): aldrig provkört.
- **Åtgärd:** Lägg crm_sparrar i BEHALLS med motivering (spärren ska stå kvar), crm_idempotens i TABELLER med villkoret svar::text ilike '%'||%s||'%' eller radera kundens rader äldre än 24 h i städjobbet (app/crm/stadning.py), och sök personer även på telefon och mobil (normaliserat). Lägg CRM-fall i tests/db/test_gdpr_radera_db.py. Torrkör mot lokal stack.
- **Risk om det missas:** En begäran om radering lämnar kvar en persons uppgifter i CRM:et, och Snajp kan inte visa att den uppfyllts.

### SEC-28

**Gallringen omfattar inte CRM:et** (saknas, Anton, prioritet: senare)

- **Vad som ska vara sant:** Kundens beslutade lagringstid gäller också CRM-tabellerna, eller så är det uttryckligen beslutat att CRM:et är kundens register utan Snajps gallring.
- **Bevis för läget:** grep crm i snajp-support/app/jobs/gallring.py och scripts/gallra.py: 0 träffar. PUB-avtalet Bilaga 1 punkt 5 (pub-avtal.md:525-530) lovar gallring enligt kundens policy. JURIDIK_ATGARDER.md:56 (8): gallringen täcker bara supportmejl.
- **Åtgärd:** Anton beslutar om CRM:et ingår i gallringspolicyn. Vid ja: lägg crm_anteckningar, crm_aktiviteter, crm_bilagor, crm_webhook_leveranser och crm_synkkorningar i gallringen per kund. Vid nej: skriv i PUB-avtalet att CRM-poster lever tills kunden raderar dem.
- **Risk om det missas:** Avtalet och integritetstexten lovar en gallring som inte sker för CRM:ets personuppgifter.

### SEC-29

**PUB-avtalet saknar CRM:et som ändamål och nya kategorier** (väntar på Anton, Anton, prioritet: senare)

- **Vad som ska vara sant:** PUB-avtalets Bilaga 1 (ändamål, registrerade, kategorier) och Bilaga 2 täcker Snajp CRM innan en kund använder det i produktion.
- **Bevis för läget:** pub-avtal.md:476-488 listar ändamålen support, leads och kvitton, inte CRM. Registrerade (490-498) saknar kontaktpersoner hos kundens kunder, leverantörer och partner som inte är prospekt, privatpersoner och enskilda firmor som poster. Kategorier (500-511) saknar fritext i anteckningar och aktiviteter, bilagor upp till 10 MB per fil, rättslig grund samt källa och insamlingsdag (migration 165), NIX-utfall och spärrade telefonnummer (migration 166), och överföring till kundens egna mottagare via webhooks och nycklar. JURIDIK_ATGARDER.md:80 (22): 'Kanaler och CRM … saknas i PUB-avtalet (blir B när en kund aktiverar en kanal)'. Grenen ändrar inga juridiska dokument (git diff --stat på app/cookies, app/integritetspolicy, docs/pub-avtal.md, docs/registerforteckning.md, lib/bolag.ts, docs/JURIDIK_ATGARDER.md: tomt).
- **Åtgärd:** Agenten skriver ett utkast: Bilaga 1 punkt 1.5 'Snajp CRM: lagra och synkronisera Kundens kund-, leverantörs- och kontaktregister, filer och aktiviteter, och lämna ut dem till de system Kunden kopplar med nyckel eller webhook', nya registrerade och kategorier enligt beviset, och i Bilaga 2 bilagornas skydd (SEC-20, SEC-21). Anton och jurist godkänner. Flytta JURIDIK punkt 22 till 'Blockerar första kund' för CRM.
- **Risk om det missas:** Snajp behandlar personuppgifter i CRM:et utan instruktion i avtalet, vilket bryter mot art. 28.3.

### SEC-30

**Registerförteckningen saknar CRM:et** (saknas, agent, prioritet: senare)

- **Vad som ska vara sant:** docs/registerforteckning.md har en B-post för Snajp CRM (biträde), med SCB som källa för bolagsnivå.
- **Bevis för läget:** docs/registerforteckning.md:86-123 har B1 Supportagenten, B2 Leadsagenten och B3 Bokföringsagenten; grep -i crm ger 0 träffar. SCB nämns inte någonstans i lib/bolag.ts, docs/pub-avtal.md, docs/pilotavtal.md eller docs/registerforteckning.md (grep -i scb: 0).
- **Åtgärd:** Lägg 'B4. Snajp CRM' med ändamål, kategorier (samma som SEC-29), mottagare (kundens egna system via nyckel och webhook), lagring (Railway Amsterdam), radering (gdpr_radera.py) och SCB:s företagsregister som källa för bolagsuppgifter (aldrig personer, enskild firma slås inte upp: scb.py:1-20, 227-231). Uppdatera de fyra ställena i JURIDIK 'Löpande' om något underbiträde tillkommer.
- **Risk om det missas:** Förteckningen enligt art. 30 stämmer inte med driften.

### SEC-31

**Inga nya underbiträden, men SCB-nyckelns villkor är öppna** (väntar på Anton, Anton, prioritet: senare)

- **Vad som ska vara sant:** Det är belagt att CRM:et inte för in något nytt underbiträde, och att SCB-nyckeln får användas i en tjänst åt flera kunder.
- **Bevis för läget:** CRM:et lagrar i Railways Postgres, anropar ingen modell (SEC-19), och adaptrarna tar emot data som kunden skickar (crm_anslutningar har ingen kolumn för kundens inloggningsuppgifter, migration 160:43-56). Astryx är ett npm-paket utan anrop ut (grep efter adresser i node_modules/@astryxdesign/core/dist: bara dokumentationslänkar). SCB får organisationsnumret för aktiebolag (scb.py:237-239, X-API-Key), aldrig för enskild firma (227-231). Nyckeln är personlig enligt SCB (scb.py:17-18; HANDOFF §7 punkt 1), och SCB_API_NYCKEL finns inte (STATUS:48).
- **Åtgärd:** Anton frågar SCB om nyckeln får användas i en tjänst åt flera kunder, eller skaffar en nyckel i bolagets namn, och lägger in den med api-key-setup-skillen på api i main och development. Skriv svaret i docs/BESLUT.md.
- **Risk om det missas:** En personlig nyckel i en tjänst åt flera kunder kan bryta SCB:s villkor och stängas av.

### SEC-32

**Avtalsgrinden täcker inte alla CRM-skrivningar** (delvis, agent, prioritet: senare)

- **Vad som ska vara sant:** Varje CRM-väg som tar in eller ändrar personuppgifter står bakom avtalsgrinden, som crm_v1.py:24-26 utlovar.
- **Bevis för läget:** _avtal (crm_v1.py:110-114) anropas av hjälparna för bolag och personer (crm_v1.py:497, 544, 562, 578), webhooks (818, 840), synk (1059, 1090, 1125, 1138) och objekten (crm_v1_objekt.py:319-354, 380-429, 498, 744). Inga anrop i crm_v1_sparr.py (4 skrivvägar), crm_v1_berikning.py (POST /companies/{id}/enrich, rad 161) och crm_v1_tidslinje.py (POST /companies/{id}/outcome, rad 149). Grinden är av som standard (JURIDIK_ATGARDER.md:57, punkt 9).
- **Åtgärd:** Lägg await _avtal(request, tenant) i enrich och outcome; för spärrlistan är det rimligt att låta den vara öppen (en spärr minskar behandlingen), men skriv det i modulens docstring. Lägg ett test som listar varje skrivrutt under /api/crm/v1 och kräver avtalsgrinden eller ett namngivet undantag.
- **Risk om det missas:** När grinden slås på kan en kund utan avtal fortfarande berika och ändra poster.

### SEC-33

**Säkerhetshuvuden: ingen CSP och inget skydd mot inramning för /crm** (saknas, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** /crm och resten av den inloggade ytan svarar med Content-Security-Policy (minst frame-ancestors 'none'), Referrer-Policy och X-Content-Type-Options.
- **Bevis för läget:** next.config.ts:47-50 sätter bara Strict-Transport-Security. proxy.ts:30-39 sätter CSP frame-ancestors bara för widgetens inbäddningssida. grep efter X-Frame-Options, Referrer-Policy och Permissions-Policy i next.config.ts, proxy.ts och lib: 0 träffar. Bilagornas svar har nosniff (_binar.ts:70-72) men sidorna har det inte.
- **Åtgärd:** Lägg en header-regel i next.config.ts för /crm/:path*, /dashboard/:path*, /settings/:path*, /admin/:path*: Content-Security-Policy "frame-ancestors 'none'; base-uri 'self'; object-src 'none'" (börja utan script-src så att Astryx/StyleX och Next inte bryts), Referrer-Policy strict-origin-when-cross-origin, X-Content-Type-Options nosniff. Pröva i förhandsvisning och inloggat, desktop och mobil, före commit (projektregeln om bild).
- **Risk om det missas:** En främmande sida kan rama in CRM:et och lura en inloggad användare att klicka (clickjacking) på ytor med kunddata.

### SEC-34

**robots.txt stänger inte /crm och /forhandsvisning i produktion** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Den inloggade CRM-ytan och förhandsvisningen står i disallow i produktion.
- **Bevis för läget:** app/robots.ts:39 disallow: /dashboard, /settings, /admin, /onboarding, /avregistrera, /api. /crm och /forhandsvisning saknas. Förhandsvisningen är öppen utan inloggning i varje miljö (app/forhandsvisning/crm/[[...vy]]/page.tsx saknar grind).
- **Åtgärd:** Lägg "/crm" och "/forhandsvisning" i disallow i app/robots.ts. Överväg att stänga /forhandsvisning med notFound() när arProduktion() (lib/miljo), utom i miljön crm.
- **Risk om det missas:** Liten: förhandsvisningen med påhittad data kan indexeras och visa produktens inre.
- **2026-11-29, agent:** dc16edba: /crm och /forhandsvisning i app/robots.ts disallow, och förhandsvisningen har noindex. En grind i produktionen är UI-28, Antons beslut.

### SEC-35

**Hemlighetsskanningen och CI har aldrig körts på grenens 107 commits** (saknas, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** gitleaks-jobbet och databastesterna i verify.yml har körts grönt på allt grenen bär innan något når development.
- **Bevis för läget:** verify.yml:18-23: on: pull_request och push till development och main. gh run list --branch crm gav inga körningar; gh pr list --head crm gav ingen PR. git rev-list --left-right --count origin/development...HEAD = 0 107. Förhandsvisningen bär en påhittad hemlighet 'whsec_exempel4f2a9c0e1d7b3a5c8e6f0a2b4c6d8e0f' (app/forhandsvisning/crm/Forhandsvisning.tsx:1372), och .gitleaks.toml undantar bara tests/.
- **Åtgärd:** När Anton säger ja till sammanslagningen: öppna PR:en crm → development (triggar verify.yml, alla jobb inklusive hemligheter och databas). Byt den påhittade hemligheten mot en sträng som inte liknar en nyckel (till exempel 'whsec_' + 'EXEMPEL'), inte ett undantag i .gitleaks.toml. Kontrollera att jobbet databas med tests/db/test_crm_lagring.py blev grönt (verify.yml:250).
- **Risk om det missas:** En hemlighet i någon av 107 commits går oupptäckt till development, och asyncpg-vägen mot Postgres är oprövad tills dess.

### SEC-36

**Cookiesidan saknar CRM:ets lagringsnycklar** (saknas, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** app/cookies/CookiesSida.tsx listar varje post CRM:et sparar i webbläsaren, enligt sidans egen regel.
- **Bevis för läget:** CookiesSida.tsx:9-25 kräver att varje ny lagringsnyckel läggs in i samma ändring. CRM:et sparar snajp.crm.nav-hopfalld (CrmRam.tsx:265), snajp.crm.sparrimport:<arbetsyta> (SparrarVy.tsx:100, 592), snajp.crm.kb.uppladdning:<arbetsyta> (KunskapsbasSektion.tsx:53, 98), snajp:crm:kampanjutskick:<id> (KampanjerVy.tsx:90), crm-iris-uppfoljningar (UtkastVy.tsx:81), crm-iris-start:<identitet> (KorningarVy.tsx:46), crm-iris-skriver:<id> (KorningVy.tsx:75), snajp.crm.saljlista.bestallning-stangd (Saljlista.tsx:346). Ingen av dem står på sidan. Värdena är rensade från personuppgifter (SparrarVy.tsx:607-608).
- **Åtgärd:** Lägg en rad för CRM:ets lokala lagring (vad, varför, hur länge) på svenska och engelska i CookiesSida.tsx och lägg filerna i kommentarens lista. Gör crm-iris-uppfoljningar per arbetsyta som de andra.
- **Risk om det missas:** Informationen om vad tjänsten sparar i webbläsaren stämmer inte med koden.

### SEC-37

**Synkens felrapport och ärende bär inga personuppgifter** (klart, agent, prioritet: senare)

- **Vad som ska vara sant:** Supportens rapport visar ett otolkbart värde bara som form, och ärendet och loggarna bär räknare och koder, aldrig värden.
- **Bevis för läget:** supportrapport.py:18-22 (070-123 45 blir 999-999 99), 34-38 (ärendet bär räknare och felkodernas namn). Loggraderna i app/crm (grep logger.*): bara tenant- och körnings-id, statuskoder och feltyper. admin_crm.py:27 router med require_master_key (fångas av INV-SEC-013).
- **Åtgärd:** Inget.
- **Risk om det missas:** —

### SEC-38

**Nya vyer i fas 5 måste ärva läsroll, kundbesök och webbgrind** (delvis, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Varje vy som byggs i 5.2 till 5.18 stänger skrivande och skickande knappar med useSkrivratt och läser webbfält bara via webb.ts/listor.ts.
- **Bevis för läget:** useSkrivratt finns i components/crm/app/kit.tsx och används i Iris-vyerna och de äldre vyerna (5.19). STATUS-MIGRERING.md:230-247: 5.2 till 5.18 är inte påbörjade, utom delar av 5.1 och 5.7. 5.14 ska bära Demolank.tsx (SEC-08) och 5.18 driftkortet (SEC-09).
- **Åtgärd:** Lägg kraven i docs/crm/bestallningar/ui-gemensamt.md (om de inte står där) och låt granskaren pröva ?roll=lasare och ?besok=1 i förhandsvisningen för varje ny vy.
- **Risk om det missas:** En ny vy visar en tryckbar knapp som faller på 403, eller skickar under kundbesök om SEC-10 inte är löst.
- **2026-11-29, agent:** Beställning 5.19 (läsroll och kundbesök i de äldre vyerna) byggd: 04ef9b3d, 179e8539. 5.1 till 5.3 använder useSkrivratt.

#### Det läsaren inte kunde avgöra

- Railways miljövariabler lästes inte (uppdraget förbjuder det). Därför går det inte att säga om WEBBBEDOMNING_SYNLIG, WEBBPOOL_*, INTEGRATION_NYCKEL och SCB_API_NYCKEL är rätt satta i main (SEC-06, SEC-25).
- Om lan för en enskild rad räknas som en del av den hemliga bedömningen är Antons beslut. Projektregeln nämner 'lan-fördelningen', och STATUS-MIGRERING.md:216 kallar fältet en läcka (SEC-02).
- Om gitleaks standardregler fäller den påhittade strängen whsec_exempel… i Forhandsvisning.tsx:1372 vet jag inte. gitleaks finns inte på maskinen och har aldrig körts på grenen (SEC-35).
- RLS och asyncpg-frågorna för CRM-tabellerna är bara körda mot PGlite och en lokal Postgres via psycopg2. Om de håller mot Railways Postgres är okänt tills CI eller en riktig stack kört dem (SEC-16).
- Jag prövade inte om en CSP med script-src bryter Astryx/StyleX eller Next. Förslaget i SEC-33 börjar därför med frame-ancestors och utan script-src.
- docs/pub-avtal.md säger själv på rad 14 att delar finns lokalt och inte i repot. Den granskade texten kan alltså skilja sig från Antons gällande utkast (SEC-29).
- Jag spårade inte hela vägen hur tenant.impersonerar sätts. Det gäller till exempel om plattformsadminens vybyte till en kund och ett riktigt kundbesök båda ger impersonerar=true i proxyn. CRM-spärren i _auth.ts:56 och SEC-10 bygger på den flaggan.
- Om filtyperna docx, xlsx och pptx utan virusskanning är godtagbara är ett risk- och avtalsbeslut, inte något koden avgör (SEC-21).

## fullständighet

| Id | Punkt | Prioritet | Läge | Vem | Beror på |
|---|---|---|---|---|---|
| [X-01](#x-01) | Bakgrundsjobbens fel hamnar bara i stdout | Leads skarpt | saknas | agent | - |
| [X-02](#x-02) | Den externa övervakningen ser inte CRM:et | Leads skarpt | saknas | agent | X-01 |
| [X-03](#x-03) | Supportens rutin för CRM-fel och incidenter saknas | Leads skarpt | saknas | agent | - |
| [X-04](#x-04) | Webhookleveransens kapacitet och kö mellan kunder | senare | okänt | agent | VER-02 |
| [X-05](#x-05) | Spärrlistan bakom tillägget efter provperioden | senare | saknas | Anton | - |
| [X-06](#x-06) | Fritextsökningen saknar index | senare | okänt | agent | VER-02 |
| [X-07](#x-07) | En stabil API-domän för kundernas integrationer | senare | saknas | Anton | - |
| [X-08](#x-08) | Ingen ändringspolicy för det publika API:t | senare | saknas | agent | - |
| [X-09](#x-09) | Pris, fakturering och kostnad för tillägget | senare | väntar på Anton | Anton | - |
| [X-10](#x-10) | Kundens data när tillgången upphör | senare | saknas | Anton | X-09 |
| [X-11](#x-11) | Ingen plan för en pilot med en eller två kunder | Leads skarpt | saknas | Anton | X-12, X-13 |
| [X-12](#x-12) | Inga mätpunkter för att växlingen lyckats | Leads skarpt | saknas | agent | - |
| [X-13](#x-13) | Ingen väg tillbaka till dagens app per kund | Leads skarpt | klart | agent | UI-20 |
| [X-14](#x-14) | Utbildning för supporten och en guide för kunderna | Leads skarpt | saknas | Sebbe eller agent | UI-37 |
| [X-15](#x-15) | Tillgänglighet prövas inte maskinellt | senare | saknas | agent | VER-06 |
| [X-16](#x-16) | Webbläsarstöd: light-dark() kräver webbläsare från 2024 | Leads skarpt | okänt | agent | - |
| [X-17](#x-17) | Astryx globala CSS kan följa med till dagens app | Leads skarpt | okänt | agent | - |
| [X-18](#x-18) | Beroendet Astryx är förhandsversion och mycket nytt | Leads skarpt | delvis | agent | - |
| [X-19](#x-19) | Referensbilder och underlag om Twenty följer med till main | senare | delvis | Anton | REL-28 |
| [X-20](#x-20) | Kapacitet i Railway: minne och repliker för web och api | Leads skarpt | okänt | agent | - |
| [X-21](#x-21) | Sidvikt och laddtid för /crm är inte mätt | Leads skarpt | okänt | agent | - |
| [X-22](#x-22) | Återställning av en enskild kunds CRM-data | senare | saknas | Anton | REL-22 |
| [X-23](#x-23) | Ingen kanal för driftbesked till kunder med integrationer | senare | saknas | Anton | - |

### X-01

**Bakgrundsjobbens fel hamnar bara i stdout** (saknas, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Ett fel i CRM:ets webhookjobb eller städjobb, eller i sändspärrens CRM-läsning, når en människa inom en timme utan att någon behöver läsa Railways logg.
- **Bevis för läget:** snajp-support/app/crm/webhooks.py:351-372 och stadning.py:75-79 fångar varje fel med logger.exception och fortsätter. install_exception_handler (main.py:530-532) skriver bara ohanterade fel i förfrågningar till platform_events. Ingen logging.Handler i snajp-support/app (grep 'logging.Handler|def emit' ger 0). Sentry valdes bort med flit: docs/BESLUT.md:3323 ('Sentry (kräver ett konto)'). Ett jobb som faller på varje varv ser alltså friskt ut utifrån.
- **Åtgärd:** Lägg en räknare för fel per jobb och tiden för senaste lyckade varv i app.state (webhooks.run_webhookjobb, stadning.run_stadjobb), och skriv ett fel till platform_events (samma tabell som migration 026) när ett varv faller, högst en rad per jobb och timme. Alternativt: Anton beslutar om Sentry eller motsvarande (kräver ett konto, hans hand). Test i snajp-support/tests/crm/test_handelser_webhooks.py och test_stadning.py.
- **Risk om det missas:** Webhooks slutar levereras eller papperskorgar töms inte, i dagar, utan att någon märker det. Kunden ser det först.

### X-02

**Den externa övervakningen ser inte CRM:et** (saknas, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** overvakning.yml larmar när CRM-jobben står still eller /crm inte svarar i main.
- **Bevis för läget:** .github/workflows/overvakning.yml:1-11 och scripts/overvakning.py:21-22, 54-55 kontrollerar bara webbens startsida, /health och /health/ready. health() (main.py:560-571) säger inget om webhook- eller städjobbet. overvakning.yml:38-39 säger själv att fel bakom inloggning inte syns.
- **Åtgärd:** Lägg ett fält i /health/ready (till exempel crm_jobb: {webhook_senast, stad_senast}, bara tider, inga kunddata) och en kontroll i scripts/overvakning.py som larmar när webhookjobbets senaste varv är äldre än 10 minuter. Lägg också en kontroll att /crm svarar 307 eller 404 (inte 500) utan inloggning. Kräver X-01:s tider.
- **Risk om det missas:** Driftlarmet säger friskt medan CRM-delen ligger nere.
- **Beror på:** X-01

### X-03

**Supportens rutin för CRM-fel och incidenter saknas** (saknas, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Den som har jouren vet vad som ska göras när en kund rapporterar fel i synk, webhooks, bilagor eller spärrlistan: var man läser, vad som stängs av och vad kunden får höra.
- **Bevis för läget:** INCIDENT_RESPONSE.md nämner inte CRM (grep 'crm' ger 0 träffar). docs/compliance/driftplan.md nämner inte CRM. Avstängningarna CRM_STADJOBB och CRM_SUPPORTARENDEN står bara i config.py (ENV-02). admin_crm.py (supportens vy av synkrapporterna) har ingen beskrivning för support.
- **Åtgärd:** Skriv ett avsnitt 'CRM' i INCIDENT_RESPONSE.md och i docs/crm/VAXLINGEN-TILL-MAIN.md: symptom, var man läser (api-loggen, crm_synkkorningar via admin_crm, plattformsärenden), strömbrytarna (CRM_STADJOBB=0, CRM_SUPPORTARENDEN=0, och REL-31 om den byggs), återställningen (REL-30) och en kort text till kunden. Gå igenom det med Sebbe.
- **Risk om det missas:** Första incidenten hanteras på improvisation av den som råkar vara vaken.

### X-04

**Webhookleveransens kapacitet och kö mellan kunder** (okänt, agent, prioritet: senare)

- **Vad som ska vara sant:** En stor synk hos en kund ger inte timmars fördröjning i webhooks, och en långsam mottagare hos en kund fördröjer inte de andra kundernas leveranser.
- **Bevis för läget:** webhooks.py:59 MAX_PER_KUND = 10 och :63 TIDSGRANS = 10.0; run_webhookjobb (rad 360-372) tar ett varv var tionde sekund, och kor_varv (rad 337-357) går igenom kunderna en i taget och levererar sekventiellt (natvakt.anropa, rad 269). Det ger högst cirka en leverans per sekund och kund och process. En mottagare som svarar efter 10 sekunder gör att ett varv för den kunden tar upp till 100 sekunder, och alla andra kunder väntar under tiden. Om en synk av 500 bolag (MAX_SATS, crm_v1.py:51) ger en händelse per bolag är det inte prövat.
- **Åtgärd:** Mät i lokala stacken (VER-02) med en mottagare som svarar långsamt och en synk på 500 och 5 000 poster. Om det håller inte: leverera kunderna parallellt med en övre gräns (asyncio.gather med semafor), och skriv den förväntade fördröjningen i docs/crm/API.md.
- **Risk om det missas:** Kundernas integrationer får sina händelser långt efter ändringen, och en kunds trasiga mottagare saktar ner alla andra.
- **Beror på:** VER-02

### X-05

**Spärrlistan bakom tillägget efter provperioden** (saknas, Anton, prioritet: senare)

- **Vad som ska vara sant:** En kund vars provperiod gått ut, eller som saknar tillägget, kan fortfarande se, lägga till och ta bort spärrar (kontakta inte, NIX, reklamspärr), eftersom spärrarna fortsätter att gälla i utskicken.
- **Bevis för läget:** crm_v1_sparr.py:101-113 bygger spärrlistans rutter med crm_v1:s kraev, som går genom tilläggsgrinden (crm_v1.py:75-80, tillgang.py:45-54). Sändspärren läser spärrarna utan tilläggskontroll (scheduler.py diff, JOB-05). Efter provperioden gäller alltså spärrarna fortfarande, men kunden kan inte se eller ändra dem i CRM:et. Det nya gränssnittets Data-kategori ska enligt UI-16 grindas på tillägget.
- **Åtgärd:** Anton beslutar om spärrlistan är en del av tillägget eller ett grundskydd. Förslag: grundskydd. Släpp då /suppressions förbi tilläggsgrinden (men behåll nyckelns omfång och avtalsgrinden), och visa Spärrar för alla kunder i navigeringen. Test: en kund utan tillägget kan lista och skapa en spärr.
- **Risk om det missas:** En mottagare som ber att inte kontaktas kan inte spärras av kunden, och en spärr som lagts fel kan inte tas bort. Det är ett avtals- och marknadsföringslagsproblem, inte bara ett gränssnittsproblem.

### X-06

**Fritextsökningen saknar index** (okänt, agent, prioritet: senare)

- **Vad som ska vara sant:** Sökning i bolag och personer svarar snabbt också för en kund med tiotusentals poster.
- **Bevis för läget:** snajp-support/app/crm/lagring.py:629 bygger 'kolumn ilike $n' över flera kolumner. Ingen migration 160-168 skapar ett gin- eller trigramindex (grep 'trgm|gin' i db/migrations/*16[0-8]_crm*.sql ger 0). Varje sökning blir därför en sekventiell genomläsning av kundens rader (radskyddet filtrerar på tenant_id). Om pg_trgm finns i main är inte kontrollerat.
- **Åtgärd:** Mät i lokala stacken med 50 000 påhittade bolag hos en kund (EXPLAIN ANALYZE på frågan). Är den långsam: lägg en additiv migration med create extension if not exists pg_trgm och gin-index (gin_trgm_ops) på namn, orgnr och e-post, med create index concurrently i en egen fil om tabellen redan är stor i main.
- **Risk om det missas:** Sök och kommandopalett blir långsamma för de största kunderna, och belastar databasen som leadsflödet delar.
- **Beror på:** VER-02

### X-07

**En stabil API-domän för kundernas integrationer** (saknas, Anton, prioritet: senare)

- **Vad som ska vara sant:** Kunderna bygger sina integrationer mot en adress som Snajp äger (till exempel api.snajp.se), inte mot Railways genererade värdnamn.
- **Bevis för läget:** docs/crm/API.md:7: 'Bas-URL: https://<api-värden>/api/crm/v1', alltså ingen adress. Produktionens api nås i dag som api-production-d7695.up.railway.app (scripts/overvakning.py:54). Byts tjänsten eller projektet i Railway ändras adressen.
- **Åtgärd:** Anton beslutar om domänen och lägger DNS-posten (hans hand). Agenten kopplar domänen till api-tjänsten i main via Railways API, skriver adressen i API.md och openapi.json (servers), och kontrollerar CORS och nätvakten. Gör det innan första kunden (Buddy) får dokumentationen.
- **Risk om det missas:** Kundernas integrationer går sönder vid en omflyttning i Railway, och dokumentationen kan inte lämnas ut utan en adress.

### X-08

**Ingen ändringspolicy för det publika API:t** (saknas, agent, prioritet: senare)

- **Vad som ska vara sant:** Kunderna vet hur länge v1 gäller, hur brytande ändringar meddelas och hur lång varseltiden är.
- **Bevis för läget:** grep 'deprecat|bakåtkompat|versioner|breaking|sunset' i docs/crm/API.md ger 0 träffar. BES-11 föreslår redan en ändring av en kod i API:t (mote mot meeting_booked) som integrationer läser.
- **Åtgärd:** Skriv ett avsnitt i API.md: vad som räknas som brytande, varsel (till exempel 90 dagar), huvudet Deprecation/Sunset, och var ändringar annonseras. Anton godkänner texten. Gör BES-11:s kodändring före första kundintegrationen.
- **Risk om det missas:** Varje framtida ändring i API:t kan bryta en kunds integration utan förvarning.

### X-09

**Pris, fakturering och kostnad för tillägget** (väntar på Anton, Anton, prioritet: senare)

- **Vad som ska vara sant:** Tillägget Snajp CRM har ett pris, en faktureringsväg och en kalkyl för lagringskostnaden innan provperioderna går ut.
- **Bevis för läget:** lib/addons.ts:95-102: tillägget saknar pris och säger 'Det ingår fritt under provperioden'. lib/crm/installningar.ts:150: sektionen Plan och fakturering är byggd: false. Ingen kod om fakturering i app/crm eller lib/crm. Bilagorna tillåter 500 MB per kund i main-Postgres (objekt.py:68), och kostnaden per GB i Railway är inte räknad.
- **Åtgärd:** Anton bestämmer pris och vad som händer när provperioden går ut. Agenten räknar lagringskostnaden (bilagor och händelselogg per kund) mot Railways pris och skriver underlaget i docs/crm/VAXLINGEN-TILL-MAIN.md.
- **Risk om det missas:** Kunderna använder CRM:et gratis utan slut, eller förlorar tillgången utan att veta vad det kostar att behålla den.

### X-10

**Kundens data när tillgången upphör** (saknas, Anton, prioritet: senare)

- **Vad som ska vara sant:** En kund som förlorar tillägget eller säger upp avtalet kan få ut sitt register (bolag, personer, affärer, filer), och det är bestämt hur länge datan ligger kvar.
- **Bevis för läget:** tillgang.py:45-54: utan tillägget och efter provperioden svarar hela CRM-API:t 403 addon_missing, och datan ligger kvar i tabellerna utan tidsgräns (DB-12, BES-21). Ingen exportfunktion i gränssnittet (docs/crm/PARITET.md:79-100 listar export som lucka). Bilagorna går bara att hämta en och en.
- **Åtgärd:** Anton beslutar: (a) får en kund utan tillägget läsa och exportera i en period, och (b) hur länge datan sparas efter det. Agenten bygger sedan en export (CSV eller zip per objekt, via API:t) och en rad i PUB-utkastet (SEC-29) om återlämnande.
- **Risk om det missas:** Kunden kan inte ta med sig sina uppgifter, vilket strider mot PUB-avtalets löfte om återlämnande, och persondata ligger kvar utan beslutad tid.
- **Beror på:** X-09

### X-11

**Ingen plan för en pilot med en eller två kunder** (saknas, Anton, prioritet: Leads skarpt)

- **Vad som ska vara sant:** CRM:et och sedan det nya gränssnittet släpps först till en eller två namngivna kunder, under en bestämd tid, med uppföljning, innan alla får det.
- **Bevis för läget:** PLAN-MIGRERING.md:138-142 säger att båda apparna körs sida vid sida och att Anton avgör, men inte för vilka kunder. Grinden är i dag antingen plattformsadmin (app/crm/layout.tsx:50-52) eller alla (UI-14). Tillägget kan slås på per kund (GRIND-02), men det gäller bara API:t, inte skalet.
- **Åtgärd:** Agenten föreslår pilotkunder (till exempel Buddy för CRM-delen och en Leads-kund för skalet), längd, vad som mäts (X-12) och avbrottskriterier. Bygg grinden per arbetsyta (X-13). Anton väljer kunder och tid.
- **Risk om det missas:** Ett fel som en pilot hade fångat drabbar alla kunder samtidigt.
- **Beror på:** X-12, X-13

### X-12

**Inga mätpunkter för att växlingen lyckats** (saknas, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Det finns några uppmätta tal före och efter växlingen, och en gräns för när den backas.
- **Bevis för läget:** Ingen träff på mätpunkter, nyckeltal eller avbrottskriterier för växlingen i docs/crm/*.md (PLAN-MIGRERING, STATUS-MIGRERING, HANDOFF). Övervakningen mäter bara hälsa (X-02).
- **Åtgärd:** Skriv i VAXLINGEN-TILL-MAIN.md: andel 4xx/5xx på /api/snajp-support/* per vy, antal godkända utkast och skickade mejl per dag (ska inte sjunka), supportärenden om gränssnittet, tid till första vy. Läs före-värden ur development och main (läsande, med Antons ok) innan piloten startar.
- **Risk om det missas:** Ingen kan säga om växlingen gick bra, och beslutet att backa tas på känsla.

### X-13

**Ingen väg tillbaka till dagens app per kund** (klart, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** En enskild kund kan flyttas tillbaka till dagens app under övergången, utan deploy och utan att andra påverkas.
- **Bevis för läget:** app/crm/layout.tsx:50-52 och lib/routes.ts:149-153 grindar för alla på en gång. UI-14 föreslår en global miljövariabel (CRM_FOR_KUNDER). Inga omdirigeringar finns än (UI-20). Ingen flagga per arbetsyta (grep 'ny_yta|crm_for_kunder' ger 0).
- **Åtgärd:** Lägg en flagga per arbetsyta (till exempel workspaces.settings.yta = 'crm'|'klassisk', additiv) som layouten, omdirigeringarna (UI-20) och inloggningens startsida (UI-18) läser, och en knapp i Admin › kunden. Bygg den före fas 6.
- **Risk om det missas:** En kund som fastnar i det nya gränssnittet kan bara hjälpas genom att backa alla.
- **Beror på:** UI-20
- **2026-11-29, agent:** dc16edba: migration 169 (workspaces.settings, yta crm eller klassisk, set_workspace_yta och admin_workspace_yta grindade på platform_admins), läst i lib/vaxling-server.ts, och växeln Snajp CRM som arbetsyta i dagens Admin, kunden (components/admin/Ytavaljare.tsx), bara med CRM_FOR_KUNDER=1. Migrationen är inte körd mot någon databas.
- **2026-12-03, agent:** ocommittat, orkestratören committar: växeln för läget finns också på kundens sida i det nya gränssnittet (Admin › Kunder › kunden, fliken Agentprofil och tillägg, kortet Gränssnitt: components/crm/app/admin/kunder/Ytakort.tsx), genom samma server actions (lib/actions/yta.ts) via lib/crm/adminkundkalla.ts. Kortet ritas inte när CRM_FOR_KUNDER är av. Ingen ny migration: 169 bär läget.
- **2026-12-03, agent:** ocommittat, orkestratören committar, efter granskningen: kortets kvitto säger det som är sant. Till CRM: nästa gång kunden öppnar en sida i arbetsytan. Tillbaka: när kunden laddar om sidan eller loggar in igen, eftersom CRM:ets grind sitter i layouten och inte prövas vid klick inne i /crm. Samma text i dagens components/admin/Ytavaljare.tsx (renderas bara med CRM_FOR_KUNDER=1).

### X-14

**Utbildning för supporten och en guide för kunderna** (saknas, Sebbe eller agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Sebbe och supporten har gått igenom det nya gränssnittet, och kunderna har en kort guide (sv och en) till var funktionerna finns.
- **Bevis för läget:** Ingen användarguide för CRM-gränssnittet i repot. docs/crm/API.md riktar sig till utvecklare. Hjälpagentens kunskap beskriver den gamla menyn (UI-37). KUND-06 täcker utskicket, inte guiden eller utbildningen.
- **Åtgärd:** Skriv en guide per kategori (Leads, Support, Kunder, Data, Inställningar) ur lib/crm/navigering.ts och funktionslistans adresstabell, lägg den som kunskap i hjälpagenten (snajp_hjalp.py) och som sida. Boka en genomgång med Sebbe innan piloten (Anton bokar).
- **Risk om det missas:** Supporten kan inte svara på frågor om det nya gränssnittet, och kunderna hör av sig om saker som bara flyttat.
- **Beror på:** UI-37

### X-15

**Tillgänglighet prövas inte maskinellt** (saknas, agent, prioritet: senare)

- **Vad som ska vara sant:** Varje CRM-vy klarar en automatisk tillgänglighetskontroll (WCAG 2.1 AA) och tangentbordsflödet är prövat.
- **Bevis för läget:** Varken axe, pa11y eller lighthouse finns i package.json eller under tests och scripts (grep ger 0). VER-16 nämner bara manuell prövning. Ingen tillgänglighetsredogörelse finns under app/.
- **Åtgärd:** Lägg @axe-core/playwright (devberoende, licens MIT, prövas av licensgrinden) i tests/e2e/crm.spec.ts (VER-06) och fäll på allvarliga fynd. Anton beslutar om nivån (AA) och om en redogörelse behövs.
- **Risk om det missas:** Kontrast-, etikett- och fokusfel når kunderna, och upphandlande kunder kan inte visa att tjänsten håller kraven.
- **Beror på:** VER-06

### X-16

**Webbläsarstöd: light-dark() kräver webbläsare från 2024** (okänt, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Det är bestämt vilka webbläsare CRM:et stöder, och färgerna faller inte bort i äldre Safari på iPad.
- **Bevis för läget:** lib/crm/astryx/snajp.css har 62 och components/crm/app/crm.css 9 anrop av CSS-funktionen light-dark(), som kräver ungefär Chrome 123, Firefox 120 och Safari 17.5. Utan stöd blir hela deklarationen ogiltig, och variabeln saknar värde. package.json saknar browserslist.
- **Åtgärd:** Anton beslutar om minsta webbläsare. Agenten provar /forhandsvisning/crm i Safari 16 eller 17.0 (till exempel med Playwright webkit eller en äldre iPad) och lägger vid behov reservvärden före light-dark() eller en @supports-gren. Skriv stödet i kundguiden (X-14).
- **Risk om det missas:** Kunder med äldre iPad eller Mac ser ett gränssnitt utan färger eller med osynlig text.

### X-17

**Astryx globala CSS kan följa med till dagens app** (okänt, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Astryx reset.css och astryx.css påverkar bara /crm, också efter en mjuk navigering till /dashboard.
- **Bevis för läget:** components/crm/app/CrmRam.tsx:5-6 importerar '@astryxdesign/core/reset.css' och 'astryx.css'. CrmRam.tsx:473 länkar 'Till arbetsytan' till /dashboard i samma app. Next App Router behåller laddad CSS vid navigering på klientsidan, så en återställning av grundstilar kan ligga kvar på dagens sidor tills omladdning. Inte prövat (VER-13 gäller globals.css, inte detta).
- **Åtgärd:** I förhandsvisningen och lokala stacken: öppna /crm, klicka 'Till arbetsytan' och jämför /dashboard i bild mot en hård omladdning (1440 och 390). Faller det: skopa Astryx stilar under CRM-skalets rotklass, eller gör länken till en hård navigering (a href).
- **Risk om det missas:** Dagens app ser trasig ut för admin, och senare för kunder, efter ett besök i CRM:et.

### X-18

**Beroendet Astryx är förhandsversion och mycket nytt** (delvis, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Det finns en bedömning av Astryx som långsiktigt beroende, en uppgraderingsrutin och en reserv om paketet överges.
- **Bevis för läget:** package.json (diff): @astryxdesign/core, theme-neutral och cli låsta exakt på 0.7.17, @stylexjs/stylex 0.19.2 (peer till Astryx). npm: 0.7.17 publicerad 2026-11-20, alltså nio dagar gammal, med canary-versioner flera gånger om dagen (0.7.18-canary 2026-11-22). Licens MIT, källa github.com/meta/astryx. @stylexjs/stylex används inte direkt i appens kod (grep ger 0), bara som peer. recharts fanns redan på development.
- **Åtgärd:** Behåll exakta versioner. Skriv i DESIGN-CRM.md eller VAXLINGEN-TILL-MAIN.md: uppgradering bara som egen ändring med bilder av alla vyer, och vilka komponenter som är kritiska (AppShell, SideNav, fälten). Kontrollera att licensgrinden (test_licenser.py) täcker paketen och att MIT-notiserna följer med där tredjepartslicenser redovisas.
- **Risk om det missas:** En brytande uppdatering eller ett övergivet paket tvingar fram en omskrivning av skalet.

### X-19

**Referensbilder och underlag om Twenty följer med till main** (delvis, Anton, prioritet: senare)

- **Vad som ska vara sant:** Det är bestämt om skärmbilder av Twenty och inventeringen av Twentys funktioner ska ligga i main, och att ingen AGPL-kod finns i grenen.
- **Bevis för läget:** docs/BESLUT.md:749-781 (2026-11-25): Twenty är förlaga, ingen källkod ur AGPL-paketen kopieras. grep 'twenty|agpl|copyright' i components/crm, app/crm, lib/crm och snajp-support/app/crm ger bara kommentarer om mönster ('som Twentys'), ingen kod eller licenstext. docs/crm/bilder/twenty har 17 bilder (412 kB) av Twentys gränssnitt, och docs/crm/underlag har 44 inventeringsfiler. Ingen maskinell kontroll mot kopiering.
- **Åtgärd:** Anton avgör om bilderna av Twenty ska stanna på grenen crm (beslutet om bilderna i REL-28). Agenten kör en jämförelse av CRM-mapparna mot twentyhq/twentys källträd (till exempel med en enkel tokenjämförelse av längre kodstycken) och skriver utfallet i BESLUT.md.
- **Risk om det missas:** Tredjeparts skärmbilder ligger för alltid i mains historik, och påståendet att ingen AGPL-kod kopierats är inte belagt.
- **Beror på:** REL-28

### X-20

**Kapacitet i Railway: minne och repliker för web och api** (okänt, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** Det är känt hur mycket minne web och api har i main och hur många repliker som körs, och det räcker för bilagor genom proxyn och de två nya jobben.
- **Bevis för läget:** DEPLOY.md nämner varken minne eller repliker (grep 'replicas|minne|RAM' ger 0). _binar.ts läser upp till 11 MB i minnet per uppladdning i web, och api läser filen och sparar den som bytea. Anropstaket (600 per minut) och webhookjobbets kö ligger i minnet per process (GRIND-05, osäkerheterna).
- **Åtgärd:** Läs tjänsternas inställningar och minnesanvändning i main via Railways API (bara läsning, med Antons ok) och skriv dem i DEPLOY.md. Pröva tio samtidiga uppladdningar på 10 MB i lokala stacken och mät web-processens minne.
- **Risk om det missas:** Några samtidiga uppladdningar kan få web att slå i minnestaket och starta om mitt i dagen.

### X-21

**Sidvikt och laddtid för /crm är inte mätt** (okänt, agent, prioritet: Leads skarpt)

- **Vad som ska vara sant:** /crm laddar inom en budget på mobil (JS, CSS och typsnitt), mätt i ett produktionsbygge.
- **Bevis för läget:** CrmRam.tsx laddar Astryx hela astryx.css och reset.css, app/crm/layout.tsx laddar extra rubriktypsnitt (lib/fonts-rubrik). Förhandsvisningens påhittade svar (cirka 4 200 rader i app/forhandsvisning/crm/svar) och Forhandsvisning.tsx (1 623 rader) byggs in i produktionen. Inget bygge eller mätning finns i dokumenten.
- **Åtgärd:** Bygg med 'next build' i lokala stacken eller läs CI:s byggutdata, skriv storleken per /crm-rutt i STATUS-MIGRERING.md och mät LCP på mobilprofil med Lighthouse mot förhandsvisningen. Sätt en budget, och överväg att låta förhandsvisningen bara byggas utanför main.
- **Risk om det missas:** Det nya gränssnittet känns långsammare än det gamla på telefon, och växlingen får ett dåligt första intryck.

### X-22

**Återställning av en enskild kunds CRM-data** (saknas, Anton, prioritet: senare)

- **Vad som ska vara sant:** Om en kunds register skrivs över (en synk med fel data, en massradering) kan just den kundens data återställas utan att hela databasen läses tillbaka.
- **Bevis för läget:** Papperskorgen räcker 30 dagar och bara för raderade poster (stadning.py). Händelseloggen bär fältnamn men aldrig värden (handelser.py:9-11), så en överskriven uppgift går inte att återskapa ur den. Säkerhetskopian av main-volymen är inte bekräftad (REL-22) och skulle i så fall vara hela databasen.
- **Åtgärd:** Anton beslutar om detta behövs till piloten. Förslag: ett skript scripts/crm_kund_export.py som tar en daglig export per kund med tillägget (bara crm_*-tabellerna) till en krypterad lagring i EU, och en återläsning per kund. Annars: skriv i VAXLINGEN-TILL-MAIN.md och i kundguiden att en felaktig synk inte kan backas.
- **Risk om det missas:** En kunds felaktiga synk förstör registret för gott, eller kräver en återställning som tar tillbaka alla kunders data.
- **Beror på:** REL-22

### X-23

**Ingen kanal för driftbesked till kunder med integrationer** (saknas, Anton, prioritet: senare)

- **Vad som ska vara sant:** Kunder som bygger mot API:t och webhooks får veta om störningar och planerade ändringar.
- **Bevis för läget:** Ingen statussida eller driftkanal finns (grep 'statussida|driftstatus|status page' i app, lib och BESLUT.md ger 0). Larmet går bara till repots ägare (overvakning.yml:36-37).
- **Åtgärd:** Anton beslutar om en enkel statussida eller en e-postlista för integrationskunder. Skriv kanalen i API.md.
- **Risk om det missas:** Kundernas utvecklare felsöker sina egna system när felet ligger hos Snajp.

#### Det läsaren inte kunde avgöra

- DB-06 (backend) är troligen fel i sak: crm_handelser.id är 'bigint generated always as identity' (162_crm_handelser_webhooks.sql:25), och Postgres anropar identitetens sekvens internt utan behörighetskontroll. snajp_app behöver alltså sannolikt ingen grant på sekvensen. Det blir slutgiltigt prövat först när databastestet körs (TEST-02), men en extra migration med grant på sekvensen behövs troligen inte.
- GRIND-01 (backend) stämmer: tillgang.py:45-54 släpper igenom en kund utan arbetsyta (grund is None ger True), med tillägget eller med trial_slut >= i dag. DB-02:s sammanfattning stämmer också. Det enda kvarvarande är att de nio filerna heter 160-168 i db/migrations.
- UI-16 och UI-17 (gränssnitt) stämmer: CrmRam.tsx:218-220 returnerar TillaggSaknas för allt innehåll, och lib/actions/onboarding.ts:612 gör redirect('/dashboard').
- REL-28 (release) underskattar vikten. Bilderna på HEAD är 715 filer och 103,7 MB, men alla nya blobbar i origin/development..HEAD är 144,9 MB, eftersom ersatta versioner av bilderna ligger kvar i historiken. En merge-commit för alltså in cirka 145 MB i development och main, inte 104. REL-02 stämmer: alla 22 commits på main som saknas på grenen är merge-commits (git log origin/development..origin/main utan 'Merge pull request' ger 0).
- SEC-02 och SEC-35 (säkerhet) stämmer: leads.py:2635 lägger {'lan': ...} i varje prospekts profil, och Forhandsvisning.tsx:1372 bär strängen whsec_exempel4f2a9c0e…. Om gitleaks fäller strängen är fortfarande okänt.
- VER-02 (verifiering) rekommenderar avbildningen pgvector/pgvector:pg16, men driften och CI kör Postgres 17 (verify.yml:52-57: 'samma huvudversion som driften, 17', image pgvector/pgvector:pg17). Den lokala stacken bör alltså köra pg17, och samma sak gäller förslaget för crm-miljön i VER-10 och osäkerheten om pgvector. VER-06 stämmer: tests/e2e har bara kundresa.spec.ts, playwright.config.ts och testkund.ts.
- verify.yml:44 hoppar över Verify på en PR vars huvudgren är development eller main, och litar på push-körningen för samma commit. REL-13 säger att PR #113 hade Verify SUCCESS. Det är alltså push-körningen på development som visas, inte en egen körning på PR:en. Det påverkar inte PR:en crm → development, eftersom huvudgrenen där heter crm.
- .dockerignore utesluter docs (rad 22), så bilderna bör inte öka byggkontexten för tjänster som byggs med Dockerfile. Om web i Railway byggs med Railpack och respekterar .dockerignore är inte kontrollerat.
- Bakgrundsjobben fångar asyncpg:s fel för inaktuell cachad fråga (efter att 165, 167 och 168 ändrat tabeller) bara genom sitt allmänna except, medan förfrågningar har en egen hanterare (main.py, _inaktuell_cachad_fraga). Om ett jobb återhämtar sig på nästa varv eller fastnar med samma anslutning är inte prövat.
- Om appen redan redovisar tredjepartslicenser (MIT-notiser för Astryx och StyleX) har jag inte kontrollerat. grep hittade bara app/villkor/VillkorSida.tsx med ett möjligt omnämnande.
- Om en synk av N poster ger N webhookhändelser (X-04) har jag inte följt hela vägen genom handelser.py och adaptrarna. Kapacitetstalen bygger på konstanterna i webhooks.py.
- Railway lästes inte (förbjudet). Därför är minne, repliker, Postgres-version i main och pg_trgm i main okända (X-06, X-20).
