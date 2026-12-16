# Handoff 2026-12-13: Railway-kostnaden, synkens ombyggnad och kostnadsregeln

**Den här sessionen ändrade inte nästa agents huvuduppgift.** Huvuduppgiften är fortfarande att vidareutveckla
supportagenten, alltså hjälpagenten i Hjälprutan. Börja i
[`HANDOFF-2026-12-12-SUPPORTAGENTEN.md`](HANDOFF-2026-12-12-SUPPORTAGENTEN.md) och i det lokala underlaget med
varje kundproblem från 6–12 december:

    C:\Users\Anton L\snipe-leads\docs\supportagent-lokalt\UNDERLAG-KUNDPROBLEM-2026-12-12.md

Underlaget ligger bara i Antons arbetskatalog, inte i git: repot är publikt, och mappen står i
`.git/info/exclude`. Bilagorna, med Antons ord ordagrant och genomgången av varje problem, finns i
`docs/supportagent-lokalt/bilagor/`. Läs underlaget innan du föreslår något för supportagenten. Ingenting
därifrån får kopieras till en fil som committas, så länge namn, adresser och säkerhetsdetaljer inte tagits bort.

Den här handoffen gäller det som tillkom 12–13 december: Railway-räkningen, synken och regeln om driftkostnad.

## 1. Läget just nu, verifierat 2026-12-13

| Vad | Läge |
|---|---|
| `development` | `275831a1`, tre commits före `main`: `4153f011` (avslutet 12/12), `d372da27` (synken), `275831a1` (kostnadsregeln). Verify är grön på alla tre. |
| `main` | `16a2988e` (PR 146). Synkens rättning gäller inte där än, eftersom tjänsten `synk` bygger från `main`. |
| Öppna PR:er | Inga. |
| Railway | Pro-planen sedan 2026-12-12. Taket är höjt av Anton, och Snajp har varit uppe sedan 22:21 den 12/12. Snajp-projektet ligger på cirka 43 USD de senaste 30 dygnen. Databasen använder cirka 1,4–1,5 GB minne i main och 1,35 GB i development. |
| Arbetskatalog | Pushar görs från klonen `D:\snajp-push`, grenen `anton/buddy-fynd`, med `git push origin HEAD:development`. `C:\Users\Anton L\snipe-leads` ligger cirka 830 commits efter och har Antons ocommittade filer. Rör den inte. |

## 2. Vad som byggdes

**Felsökning av Railway-räkningen, på Antons fråga "VAD är det som drar, ta reda på det":**
- **Driftstoppet:** den 12/12 kl. 21:38 stängde Railway alla tjänster, eftersom Hobby-planens tak på 50 USD nåddes. Anton höjde taket och uppgraderade till Pro.
- **Orsaken:** mätningen visade att databasernas minne stod för den största delen. Spegelsynken läste var tionde minut hela körningshistoriken (`agent_runs`, med cirka 1 GB stora fält per databas). Postgres höll den då i minnet dygnet runt.
- **Jämförelsen:** 14/10 till 14/11 kostade Snajp 20,80 USD, med tusentals utkast. December, med nästan ingen användning, ligger på cirka 49 USD i månaden.

**Synken byggd om (`d372da27`), på Antons ord "säkerställ så att den är lika träffsäker":**
- **Vad som ändrades:** `scripts/railway_synk.py` jämför tunga tabeller (TOAST över 50 MB) på stämpeln `synk_andrad_at`. Innehållet läses bara där stämplarna skiljer sig eller saknas.
- **Villkoret:** triggern `synk_markera` måste vara påslagen i båda databaserna. Annars läses hela tabellen som förut.
- **Ny flagga:** `--fullstandig` tvingar fram den gamla, fullständiga jämförelsen.
- **Tester:** sex nya i `tests/test_railway_synk.py`.
- **Prov mot de riktiga databaserna, bara läsning:** båda sätten gav samma plan i alla 70 tabeller. `agent_runs` lästes för 26 av 17 966 rader, på 0,7 s i stället för 54 s.
- **Beslut:** `docs/BESLUT.md` 2026-12-13.

**Kostnadskalkyl för 5 och 10 kunder (lämnad i chatten, inte committad):**
- **Railway** efter rättningen: cirka 22 USD i månaden i dag, 24 USD vid 5 kunder och 30–38 USD vid 10 kunder.
- **Språkmodellen** är den stora posten: cirka 1,70 kr per lead och cirka 450 kr per kund och månad vid normal användning. Det blir cirka 2 200 kr vid 5 kunder och cirka 4 500 kr vid 10. Vid 10 kunder med hög användning blir det cirka 10 700 kr.
- **Vertex-taket** på 8 000 kr i månaden slår i vid 10 kunder med hög användning och pausar då även kundernas chatt. Det bör höjas innan dess.
- **Underlaget** står i `docs/KOSTNADER-SPRAKMODELL.md`.

**Kostnadsregeln (`275831a1`), på Antons ord "lägg till i projektinstruktionerna att ALLTID ha kostnadspåverkan i åtanke":**
- **Var den står:** i `CLAUDE.md` och `AGENTS.md`, under projektreglerna.
- **Vad den kräver:** varje ändring prövas mot tre frågor:
  1. Körs den oftare, eller på mer data, än förut?
  2. Anropar den en betaltjänst?
  3. Ändrar den minne, CPU eller tjänster hos Railway?
- **Redovisning:** påverkan som inte är noll skrivs i kr per månad, i dag och vid 10 kunder. En kostnad som kan växa utan tak, eller öka med mer än cirka 100 kr i månaden, tas upp med Anton före push.
- **Mätverktyg:** `scripts/railway_kostnad.py`.
  - `forbrukning [--fran --till]` ger kostnaden per miljö och tjänst.
  - `minne [--timmar --tjanst]` ger minnet över tid.
  - Skriptet bara läser. Det gav samma 20,80 USD för oktober–november som den tidigare mätningen. Tester finns i `tests/test_railway_kostnad.py`.

**Säkerhetsfrågan, besvarad i chatten:** Anton frågade om tillståndet för Snajps åtkomst och skyddet av en uppladdad kundlista.
- Spärren `SUPPORTATKOMST_KRAVS` är avslagen på `api` och `web` i båda miljöerna, och 0 kunder har öppnat åtkomst.
- Att slå på spärren är Antons beslut. Ordningen står i `DEPLOY.md`.
- Till dess får supportsvaren inte säga att Snajp bara går in med kundens tillstånd.

## 3. Vad som återstår, i prioritetsordning

1. **Supportagenten**, nästa agents huvuduppgift (agenten): enligt `HANDOFF-2026-12-12-SUPPORTAGENTEN.md` och det lokala underlaget `UNDERLAG-KUNDPROBLEM-2026-12-12.md`.
2. **Releasen till main** (Anton): synkrättningen och kostnadsregeln verkar först när Anton mergar en release-PR från `development` till `main`. Agenten öppnar PR:en när Anton ber om den. Mergen är alltid hans.
3. **Mät minnet efter releasen** (agenten): kör `python scripts/railway_kostnad.py minne --timmar 6`. Stannar Postgres över cirka 0,5 GB kan sidcachen sitta kvar.
   - I development startar agenten om databasen själv.
   - I main krävs Antons ja, eftersom Snajp då är borta några sekunder.
   - Jämför sedan med `forbrukning` över 7 dygn.
4. **Höj Vertex-taket** (Anton): från 8 000 kr till cirka 15 000 kr i månaden innan kundantalet närmar sig 10. Budgetlarmet på 3 000 kr går redan vid 5 kunder, men det stoppar inget.
5. **P10-provet med den skyddade kundlistan** (agenten): det står still.
   - Testkunderna `testkund-p10-kalla` och `testkund-p10-kund` finns i development.
   - Körningen bröts av driftstoppet den 12/12 och måste köras om när testkunderna har en profil.
   - Ingen lista är uppladdad, och inget mejl har gått ut.
6. **Spärren för supportåtkomst** (Anton): avgör om och när `SUPPORTATKOMST_KRAVS` ska slås på. Ordningen står i `DEPLOY.md`.
7. **Öppet sedan den 12/12** (Anton): se STATUS.md.
   - `HJALP_LAGESBILD_NYCKEL` på `api`
   - lagningen av mejl som ligger som kod i kundtjänstens inkorg (`scripts/laga_htmlsvar.py`)
   - åtkomstloggens form, granskningen av Googles app, Snajps org.nr och postadress
   - om repot ska vara publikt

## 4. Fällor

- **Synken bygger från `main`.** En rättning i `development` syns inte i synkens beteende förrän releasen är gjord.
- **Postgres sidcache räknas som containerns minne och debiteras.** Ett schemalagt jobb som läser stora fält håller dem i minnet dygnet runt, och det kostar varje månad.
- **Railways styckpris är detsamma på Hobby och Pro.** Pro-avgiften på 20 USD räknas av mot förbrukningen, så en uppgradering sänker inte kostnaden.
- **`metrics` ger ett tomt första prov** för ett ofullständigt intervall. `railway_kostnad.py minne` hoppar redan över det.
- **D:-klonen har en orelaterad ändring i `next-env.d.ts`.** Stagea den aldrig.

## 5. Antons instruktioner ordagrant (12–13 december)

- "Kan du utveckla kring detta? tillståndet för Snajps åtkomst och skyddet av en uppladdad kundlista."
- "Ja, gör provet"
- "Taket är höjt, men jag undrar HUR det kan dras så mycket, jag upgraderade till ProS-planen ... VAD är det som drar, ta reda på det"
- "Ja, bygg om synken, men säkerställ så att den är lika träffsäker och fortfarande fångar upp och synkar all data (som ändrats) När detta är löst, hur bör kostnadskalkylen se ut med 5 eller 10 kunder? räkna även med mer användning eftersom Buddy knappt kört och vi inte gjort nya egna körningar utan enbart låtit våra befintliga utkasten skickas ut"
- "Perfekt, lägg till i projektinstruktionerna att ALLTID ha kostnadspåverkan i åtanke vid varje ändring så att den inte spårar iväg oväntat på det här sättet."
- "Perfekt, updatera /conclude och stäng ned. Se till att du referar till Underlag-Kundproblem i handoffen med supportarbetet."
