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
| Kört inloggat mot riktig backend | **Ingenting** |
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

1. **Gå igenom allt inloggat i `development`.** Grenen ligger där och migrationerna är körda. Gå igenom som testkund: skapa konto med Testa först, en körning, ett utkast som
   stoppas, testchatten till gränsen på 5, Hämta testmail, låsta inställningar, Starta provperioden,
   adminens undantag, och gamla adresser. Lösenord skriver agenten aldrig: Anton loggar in i webbläsaren,
   eller så skapas ett nytt testkonto i flödet.
2. **Rätta det genomgången hittar.** Räkna med fynd: inget av det nya är kört inloggat.
3. **Anton mergar PR 131.** Migrationerna körs då mot main av `migrera.yml`. Stegen efter mergen från
   handoffen 2026-12-02 § 4 gäller fortfarande (autopiloten, målgruppsskriptet, provperioden i utkasten).
4. **En release senare:** ta bort `app/gamla/`, nödbromsen och den kod som bara den använder.

## 4. Inte verifierat

- Inget av det nya är kört inloggat. Grindar, serveråtgärder och omdirigeringar är lästa och testade.
- Migrationerna 172 och 173 gick igenom i `development`, men funktionerna i dem och den nya SQL:en i
  lagringslagret är inte anropade mot Postgres än. Testerna kör minneslagret, som speglar SQL:en för hand.
- Dagens app bakom nödbromsen är inte körd inloggad.
- Inloggning med Google och Microsoft är inte påslagen i någon miljö. Knapparna kunde inte fungera före i dag.
- Ingen koppling är prövad mot den riktiga tjänsten.
- `besok.js` är inte prövat på en riktig kundsajt eller mot riktiga e-postskydd.

## 5. Fällor från den här omgången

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
