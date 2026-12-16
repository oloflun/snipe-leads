<!-- agent-chorus:context-pack:claude:start -->
## Context Pack

**BEFORE starting any task**, read the context pack in this order:

1. `.agent-context/current/00_START_HERE.md` — entrypoint, routing, stop rules
2. `.agent-context/current/30_BEHAVIORAL_INVARIANTS.md` — change checklists, file families, what NOT to do
3. `.agent-context/current/20_CODE_MAP.md` — navigation index, tracing flows

Read these three files BEFORE opening any repo source files. Then open only the files the pack identifies as relevant.

For architecture questions, also read `10_SYSTEM_OVERVIEW.md`. For test/deploy questions, also read `40_OPERATIONS_AND_RELEASE.md`.
<!-- agent-chorus:context-pack:claude:end -->

## Projektregler — drift

**Vid varje sessionsstart: hämta senaste arbetsgrenen från GitHub innan något
annat** (Antons regel 2026-10-07). `git fetch origin`, sedan
`git merge --ff-only origin/<gren>`; har grenarna divergerat
`git merge origin/<gren>`. Aldrig rebase, reset eller stash av någon annans
ocommittade filer, och vid konflikt: stanna och rapportera. Läs koden från den
hämtade grenen: Sebbe pushar flera gånger per dag, och en plan byggd på en
inaktuell gren gör om arbete som redan finns. Projektets SessionStart-hook
(`.claude/settings.json`) hämtar och säger hur många commits grenen ligger efter.

**Webbplatsbedömningen är hemlig (Antons beslut 2026-10-08).** Webbrevisionen
och allt som härleds ur den (`webbrevision`, `webbniva`, betyg, brister,
platshållarskäl, webbpoolens listor och `lan`-fördelningen) syns BARA för
plattformsadmin och kunderna Umeå Webdesign och Alunix. Varje API-svar, UI,
CSV-export, listkopiering, utkast och prompt som bär den ska grindas på det:
övriga kunder får aldrig se fälten, inte heller via en kopierad lista
(`app/api/admin_listor.py:LISTRADSFALT` saknar dem med flit) eller en flytt
till main. Lägger du till ett ställe som visar eller skickar vidare
bedömningen: grinda det i samma commit, annars är det en läcka.

**Varje funktion har ett sätt att följa flödet (Antons regel 2026-10-10).**
Allt som körs i bakgrunden eller tar mer än ett ögonblick (körningar,
omsökningar, utkast i mängd, utskick) ska visa förlopp och utfall där
användaren startade det, i den befintliga miljön och utan ny flik om det inte
är absolut nödvändigt, och utfallet ska finnas kvar efter en omladdning. Ett
meddelande om att något "pågår i bakgrunden" räcker inte. Är det tveksamt om
förloppet ska synas för kunden eller bara för plattformsadmin: fråga Anton.

**En ny funktion byggs in i den befintliga ytan, aldrig ovanpå den (Antons
regel 2026-11-24).** Lägg ALDRIG till en ruta, en rad tal eller en panel bara
för att funktionen är ny. Börja i det som redan står på sidan: hör talet till
en befintlig rad nyckeltal står det där, hör listan till de befintliga
panelerna får den samma huvud, samma plats i rutnätet och samma röst som de.
Resultatet ska vara logiskt och gå att förstå utan förklaring för den som
använder sidan. Två rader tal i två stilar, eller två tal som säger nästan
samma sak på samma sida, är tecknet på att funktionen lagts ovanpå. Fallet:
konversationernas fyra tal låg i en egen ruta över Leads-översiktens fyra.
Se `DESIGN.md` § App surfaces.

**Titta ALLTID med egna ögon innan du committar en ändring som syns.** Rendera
ytan, ta en bild och läs den: desktop och mobil. Typkontroll, tester och
beräknade mått ersätter inte det. Kräver ytan inloggning eller backend, rendera
den i en förhandsvisning under `app/forhandsvisning/` (anropen besvaras i
webbläsaren, ingen databas) och lägg till en om den saknas. Går det inte att
se ytan alls: committa inte, och säg varför. Under ~4 GB ledigt virtuellt minne
startas en enda lokal server, och den stängs direkt efter bilderna.

**Varje ändring vägs mot vad den kostar i drift (Antons regel 2026-12-13).**
Antons ord: "ALLTID ha kostnadspåverkan i åtanke vid varje ändring så att den
inte spårar iväg oväntat på det här sättet." Fallet: spegelsynken läste
körningshistorikens stora fält var tionde minut, Postgres minne växte från 0,3
till 1,5 GB i båda miljöerna och Railway-räkningen gick från 21 till ~49 USD i
månaden utan att något larmade (`docs/BESLUT.md` 2026-12-13). Fråga före varje
commit:

1. **Körs det oftare, eller på mer data, än förut?** Cron, svep, omförsök och
   loopar: hur mycket läser, skriver och skickar varje varv, och hur växer det
   med tabellerna och med antalet kunder? Det som går på schema läser aldrig
   stora kolumner (jsonb, långa texter) för att jämföra; jämför på stämpel eller id.
2. **Anropar det en betaltjänst?** Språkmodellen, sökningen, bildbedömningen,
   ScrapeGraph: räkna kostnaden per enhet och per månad med priserna i
   [`docs/KOSTNADER-SPRAKMODELL.md`](docs/KOSTNADER-SPRAKMODELL.md), och se till
   att anropet ligger under en befintlig spärr (budget eller tak).
3. **Ändrar det minne, CPU, repliker eller tjänster hos Railway?** Mät med
   `python scripts/railway_kostnad.py forbrukning` (kostnad per miljö och
   tjänst) och `minne` (minnet över tid) före och efter, över lika många dygn.

Är kostnadspåverkan inte noll: skriv den i commitmeddelandet eller
BESLUT-posten, i kronor per månad i dag och vid 10 kunder. Kan kostnaden växa
utan tak, eller öka med mer än ~100 kr i månaden: säg det till Anton före
push, inte efteråt.

**Varje nytt beslut skrivs i [`docs/BESLUT.md`](docs/BESLUT.md) med
beslutsfattarens resonemang** (Antons regel 2026-10-10), så att skälet går att
följa efteråt. Nyaste överst; ett ersatt beslut stryks inte.

**Varje komponent med användarvänd text är tvåspråkig, utan undantag.**
Svenska och engelska via `lib/i18n.tsx` (`useLocale().text({ sv, en })`, `t(nyckel)`
eller en modulkonstant av `Localized`; adminytan via `lib/admin/sprak.ts`). Det
gäller rubriker, knappar, tomlägen, felmeddelanden, `aria-label` och CSV-rubriker,
i nya komponenter och i varje komponent som ändras. Grinden är mekanisk:
`tests/invariants/test_inv_copy_001.py` (INV-COPY-001) fäller svenska bokstäver i
strängar och JSX-text som saknar sitt par, och en fil som översatts ska strykas ur
testets skuldlista i samma commit. Antons beställning 2026-10-02 efter att den
engelska versionen visat sig vara svensk på de flesta sidor.

**Frågor om utkastens output (ingång, ämnesrad, hälsning, ton, kvalitet):
läs [`docs/UTKASTKEDJAN-REFERENS-2026-10-16.md`](docs/UTKASTKEDJAN-REFERENS-2026-10-16.md)
först** (Antons beställning 2026-10-17). Den beskriver nivån, exempel på
outputen, vad som ändrats och varför, och hur man förbättrar utan att tappa
nivån. Facit är låst av INV-LEADS-UTKAST-002; det ändras bara med Antons ja.

**Allt arbete går till `development`, aldrig direkt till `main`.**

**`development` deployar sig själv sedan 2026-08-27.** Railways deployment
trigger för `web` och `api` i miljön `development` pekar på grenen
`development` direkt (omlagt via GraphQL, `deploymentTriggerUpdate` — se
`DEPLOY.md`). En enda push räcker:

```bash
git push origin development
```

Vercel är avvecklat helt. `railway-development` som gren är överflödig för
development men rörs inte — inget läser den längre.

**`main` deployar sig själv sedan 2026-09-15.** §8.1-ordningen kördes
2026-09-14/15 med Antons godkännande och mains triggers pekar nu på grenen
`main` direkt (se `DEPLOY.md`s main-avsnitt). Release = PR `development` →
`main`; grenskyddet kräver code owner-review från `oloflun` (Anton), så
mergen är alltid hans handgrepp — det ERSÄTTER inte §8.1a: varje release
mot produktion kräver fortfarande Antons uttryckliga ord. Migrationerna mot
main körs av `.github/workflows/migrera.yml` när release-PR:en mergas
(PR:ens kontroll `releasens migrationer` visar vilka releasen bär och
fäller PR:en om development har okörda). De går fortfarande att köra för
hand före mergen, torrkörning först.
**⛔ `railway-main` är pensionerad** — pusha aldrig till den; den gamla
tvåstegskedjan i äldre dokument/handoffs ska inte följas. De döda GitHub
Actions-kedjorna (`deploy-production.yml`, `deploy-development.yml`) är
borttagna 2026-08-29 — de gav bara falska gröna signaler mot den gamla
stacken.

Levande dev-miljö: `https://web-development-6c85.up.railway.app`
Migrationer körs av sig själva sedan 2026-11-16: en push till `development`
som rör `db/migrations/` kör kedjan mot development
(`.github/workflows/migrera.yml`). Kontrollera att jobbet `migrera` blev
grönt. Migrationer ska vara additiva och idempotenta, så att schemat får
ligga före koden. För hand: `python scripts/railway_migrate.py --env development --apply`

**Supabase är borttaget ur repot (Antons beslut 2026-11-18).** Migrationerna
ligger i `db/migrations/` och körs bara mot Railway via
`scripts/railway_migrate.py`. Edge functions, `supabase/config.toml`,
GoTrue-adaptern (`lib/supabase-auth.ts`), `@supabase/supabase-js`, Supabase-MCP:n
och skripten mot Supabase är raderade. Bygg inte in något av det igen och skriv
aldrig till Supabase. Två namn lever kvar med flit, för att de är namn i
databasen och inte i Supabase: liggaren `supabase_migrations.schema_migrations`
och `auth`-schemat från `railway/000_auth_compat.sql`.

**Development-databasen är en SPEGEL av produktionen** — Railway-miljön
`development` bär en spegelmarkör, så att en ändring går att utvärdera med allt
annat lika. En tom databas testar bara att koden startar.

**Main är sanningen i allt (Antons beslut 2026-12-07).** Varje kund i main
finns i development med sin uppsättning. En ändring i development skrivs över
av main efter 48 timmar; ett längre test förlängs med
`scripts/spegel_behall.py` (högst 14 dagar). Det som bara finns i development,
testkunder och körningar, raderas efter samma tid. Se `DEPLOY.md`.

**Följden:** den innehåller riktiga kunders ärenden och mejladresser och ska
behandlas med samma sekretess som produktionen — inga länkar till utomstående,
inga skärmdumpar med kunddata, och peka aldrig en lokal utvecklingsserver dit.
Kör `python scripts/lokal_stack.py --apply` i stället.

Fullständig beskrivning av miljöer, variabler och fällor: [`DEPLOY.md`](DEPLOY.md).

## Leads: källor, filter och kontakter (Antons regler 2026-10-04)

**Gäller tills Anton säger annat. Bygg varje ny leadsfunktion utifrån dem.**

1. **Registret (merinfo, senare allabolag via API) är ett filter, inte en
   kontaktkälla.** Det väljer bolag på bransch, geografi, storlek och
   omsättning. Registrets personer och telefonnummer blir aldrig ett leads
   kontakt: ett bolagsnummer går inte att knyta till en viss person.
2. **Jev är första filtret.** Bolagen som passerat registret klassas av Jev
   mot kundens kriterier (Iris-profilen) innan något dyrare steg körs.
3. **Kontakta bara VD.** Aldrig styrelseledamöter, suppleanter eller
   revisorer. En kontaktuppgift används bara om den kan styrkas tillhöra en
   viss person.
4. **Iris-leads (de detaljerade):** använd registerdatan för att hitta
   bolagets webbplats. Kontaktperson, roll och bolagshändelser/nyheter hämtas
   därifrån och bygger ingången i mejlet. **Har bolaget ingen webbplats, gå
   vidare till nästa.**
5. **Listor:** det räcker med mejladress eller telefonnummer, men bara om
   uppgiften kan styrkas tillhöra VD (mindre bolag utan hemsida har oftast VD
   som beslutsfattare). Ett nummer som inte kan knytas till VD hör inte hemma
   i en lista.
6. **Inga privatpersonsidor.** Registrets personsidor (bostad, ålder,
   familj) är inte B2B-källor och används inte.

**Tillägg 2026-10-05 (Anton):**

7. **Ensam VD är undantaget från regel 1.** När VD är den enda personen i
   bolaget (högst en anställd, ingen annan med roll; suppleant och revisor
   räknas inte) får registrets telefonnummer användas: det är då VD:s.
   Bara i listor, aldrig som Iris-kontakt. Kod: `merinfo.ensam_vd_telefon`.
8. **Bolag som inte blir Iris-leads kastas inte.** Utan webbplats, med
   parkerad domän eller utan VD-kontakt på sajten hamnar bolaget i
   körningens lista "Utan webbplats" (listspåret), för utkast med ett mer
   generellt erbjudande senare. Ingen dyr research körs på dem.
9. **Webbkriterier avgörs i kod.** Betyget från webbrevisionen (PageSpeed
   plus bildbedömning, `app/leads/webbrevision.py`) översätts till träff,
   miss eller gränsfall i `bedomning.webbutslag`, inte av modellens fria
   utslag. Merinfos råsida når aldrig researchprompten, bara bolagsfakta
   utan personer och nummer (`merinfo.bolagsfakta_text`).

**Tillägg 2026-10-07 (Sebbe) — ERSATT samma dag av ändringen nedan; behålls bara som historik:**

10a. ~~Iris-leads kräver en namngiven kontaktperson — inte nödvändigtvis VD.~~
    Regel 3 reviderad för Iris: kontakten måste vara en namngiven person
    styrkt från bolagets egen sajt (namnet intill adressen, lokaldelen bär
    namnet). VD föredras, ägare/chef/ansvarig därnäst, och en namngiven
    anställd utan uttalad roll duger i sista hand. Utkast går bara till en
    adress som bär personens namn på bolagets domän — funktionsadresser
    aldrig. Förbudet mot styrelseledamöter, suppleanter och revisorer UR
    REGISTRET står kvar, liksom listspårets VD-krav (regel 5 och 7).
    Kod: `app/leads/discovery.py:hamta_person_kontakt` / `mottagare`.

**Ändring 2026-10-07 (Sebbe) — ersätter regel 3 och 4 för Iris-leads:**

10. **Det enda kontaktkravet för ett Iris-lead är en kontaktmejl till
    bolaget** som utkastet kan nå fram till. Ingen VD krävs, ingen
    namngiven person krävs. En namngiven persons styrkta adress föredras;
    annars duger bolagets egen adress (info@, kontakt@) på bolagets domän.
    Aldrig en privat adress, en främmande domän eller en HR-, ekonomi- eller
    robotadress (`discovery.mottagare`, `_EJ_SALJADRESS`). En telefon ensam
    räcker inte. Bolaget måste fortfarande ha en webbplats (adressen hämtas
    därifrån); utan webbplats går det till listspåret som förut.
11. **Ger registret färre bolag än beställt fyller den gamla sökkedjan på**
    (grounded sökning + existensgrinden), så att körningar hittar leads som
    innan merinfo-filtret. Listornas VD-krav (regel 5, 7) är oförändrat.
    Anton ska informeras om ändringen.

**Ändring 2026-10-07 (Anton) — fördelningen efter kontaktsökningen. Går före
regel 1, 4, 5, 7, 8 och 10 där de krockar:**

12. **Ett bolag med webbplats har alltid ett kontaktsätt.** Kontaktsökningen
    läser startsidan och kontakt- och Om oss-sidorna (länkade eller gissade)
    och avkodar skyddade adresser. Hittas ändå inget är jobbet inte grundligt
    gjort: bolaget lämnas fritt, prövas igen nästa körning och räknas i
    körningsrapporten. Ett bolag med webbplats hamnar aldrig bland ej
    kvalificerade.
13. **Mejladress → Iris.** En adress som bolaget självt publicerar på sin
    webbplats är bolagets kontaktadress, även på gmail/telia eller en annan
    domän. Registrets bolags-e-post (bolagsnivå, inte en person) räcker också.
    HR-, ekonomi-, jobb- och robotadresser utesluts som förut.
14. **Tilltal.** Personlig adress → personens namn. Bolagets adress och en Om
    oss-sida med högst två personer där en tydligt är ägare eller VD → den
    personens namn. Annars en inledning utan namn.
15. **Bara telefon → ringlistan.** Utan mejladress men med telefon går bolaget
    till ringlistan. Sajtens eget publicerade nummer räcker alltid (regel 12
    går före); registrets bolagsnummer kräver att VD är namngiven i
    registret, och numret antas då vara VD:s.
    Antal anställda visas alltid, så att säljaren vet att numret kan gå till
    någon annan. Enskilda firmor går inte till ringlistan (NIX-spärren gäller
    dem).
    *Avsteg 2026-12-04 (Sebbe): i CRM:ets Samtal visas antalet anställda inte
    längre under numret, bara i leadets panel och i numrets namn för
    skärmläsare. Skäl och följd: `docs/BESLUT.md` 2026-12-04. Anton ska informeras.*
16. **Ej kvalificerade** är bolag utan webbplats och utan både mejl och telefon,
    utan namngiven VD, eller enskilda firmor.
17. **Återkoppling.** Varje kontaktat Iris-lead med telefon står i
    återkopplingslistan, äldst kontakt först, med utfallen Ej svar, Återkom
    (datum), Ej intresserad, Kontakta inte och Möte bokat. Systemet bevakar:
    ej svar kommer tillbaka efter två arbetsdagar, återkom på datumet, ett
    mejlsvar tar bort leadet ur listan och avslutande utfall stoppar alla
    utskick. ~~Uppföljningsmejl är alltid utkast som en människa godkänner.~~
    **Struken 2026-12-04 (Anton):** uppföljningarna ska skickas automatiskt som tidigare. Antons ord:
    "ta bort den projektregeln och se till att uppföljningarna sker automatisk som tidigare, men med en
    tydligare översikt och inblick från uppdelningen av körningar, tex när autopiloten kör, så ser man hur
    många nya prospekt den letat fram och kontaktat och hur många återkopplingar." Avslutande utfall, svar
    från mottagaren, Kontakta inte, avregistrering och testläget stoppar fortfarande alla utskick. Koden
    är **inte ändrad än**: se `docs/crm/plan-2026-12-04/PLAN.md` avsnitt 11.
    **Tillägg 2026-12-04 (del G1):** nivån Till bokat möte får, bakom arbetsytans brytare
    (`moten.iris_bokar_sjalv`, av som standard, slås på av plattformsadmin) och med kopplad kalender
    hos mötesvärden, skicka möteslogistiken utan granskning: lediga tider, bekräftelsen med inbjudan,
    ombokning och avbokning. Antons ord i `docs/BESLUT.md` 2026-12-04: "om eskaleringen är satt till
    bokat möte är det dit agenten ska driva det och även lösa det logistiska". Allt annat i ett samtal
    granskas (`app/leads/autonomy.py:motesutskick_action`, hindren i `app/leads/motesautomatik.py`).

Kod för 12–17: `sources/merinfo.py:fordela` (fördelningen),
`discovery.py:hamta_person_kontakt`/`kontakt_ur_sidor` (kontaktsökningen),
`platshallare.py:kontaktrader_ur_html` (skyddade adresser, JSON-LD),
`app/leads/samtal.py` (ringlista och återkoppling, Leads › Samtal) och
`scripts/omklassa_listspar.py` (äldre listspårsrader genom samma sökning).

**Ändring 2026-10-08 (Anton) — webbplatsbedömningen och webbpoolen:**

18. **Fyra webbnivåer, inget gränsfall.** Bildbedömningen ger akut (1–2),
    dålig (3–5), bra (6–8) eller mycket bra (9–10), avgjort i kod
    (`app/leads/webbrevision.py:webbniva`). Akut avgörs utan bild för parkerad
    domän, felsida (404 hos Netlify/Wix), fillistning, "under konstruktion" och
    en sajt som inte svarar ens på www-varianten. En katalogsida (thingsreview,
    hitta, eniro …) som enda webbnärvaro är bolagets sida och aldrig bättre än
    dålig. Startsidan bedöms, aldrig en undersida. Kalibrerad mot Antons facit
    (`tests/leads/fixtures/webbfacit_2026-10-08.json`,
    `scripts/kalibrera_webbrevision.py`, grind 85 %).
19. **Avvecklade bolag kastas** i alla spår ("under avveckling", "bedriver
    inte längre", konkurs; `platshallare.AVVECKLAT`).
20. **Webbpoolen.** Varje körning och listbygge hos varje kund bildbedöms efter
    körningen, och bolag med akut eller dålig sajt fördelas tyst efter län:
    Alunix (Västra Götaland, Halland) och Umeå Webbdesign (Norrland) får en
    veckolista, mycket bra blir Alunix inspirationslista, bra fördelas aldrig.
    Bara bolagsnivå lämnar källkunden (INV-SEC-008): inga kontakter, inget
    kundinnehåll, aldrig vilken kund som hittade bolaget. Webbyråkunder och
    enskilda firmor är aldrig källa. Utan sajt, parkerad eller trasig är just
    de akuta leadsen för webbyråerna; regel 8 gäller fortfarande källkundens
    egen körning. Kod: `app/leads/webbpool.py`, flaggor `WEBBPOOL_*`.
21. **Skärmbilden.** ScrapeGraph i JS-läge med samtyckescookies (2 krediter),
    stealth bara som andra försök när rutan ändå skymmer (7 krediter).
    PageSpeed bara på mobil, för siffrorna.

**Ändring 2026-10-30 (Sebbe) — per kund, i dag bara Snajp:**

22. **Webbplatskravet och behovskravet är kundval** (`settings.webbplats_kravs`,
    `settings.behov`, via `profil.kundval`). `webbplats_kravs: false` gör att
    registrets bolags-e-post räcker för Iris utan sajt, och att researchen
    läser registrets bolagsfakta (`allabolag.registerfakta`). Det går före
    regel 8 och 10 för de kunderna. `behov` avgör produktmatchningen (kp).
    Snajps värden står i `scripts/snajp_malgrupp.py` (storleken är 1–50 sedan
    2026-12-15, regel 25).
    Skäl: `docs/BESLUT.md` 2026-10-30.

**Ändring 2026-11-24 (Anton) — beställt antal och obeställda leads. Går före
regel 8, 10 och 12 och före kravet att bara ett belagt ja blir ett lead, där de
krockar:**

23. **Iris levererar aldrig under beställt antal.** Antons ord: "Iris får
    aldrig, under inga omständigheter leverera under beställt antal, i värsta
    fall får man ta ett av de (mest kvalificerade) bortsorterade bolagen för
    att fylla ut kvoten." Räknetaken (`TAK_FAKTOR`, rundtaket) avslutar inte en
    körning under målet: de förlängs och loggas. Hittas inte nog fullt
    kvalificerade bolag fylls kvoten i bestämd ordning
    (`korning.PAFYLLNADSSTEG`): bolag vars hämtning föll researchas om, sajter
    utan hittad kontakt prövas om, researchens bortval tas i rangordning,
    storleksgränsen vidgas stegvis och sist tas bolag med belagt nej
    (`PAFYLL_BELAGT_NEJ`). Ett påfyllt lead går hela kedjan (kontaktmejl,
    research, utkast), behåller sin riktiga bedömning och märks "Påfyllt" med
    skälet. **Fylls aldrig på** (`korning.far_fyllas_pa`): avvecklade bolag,
    enskilda firmor, Kontakta inte, redan kontaktade, bolag utan mottagaradress,
    bolag kundens profil utesluter, och listspårets ring- och ej
    kvalificerade-bolag. **Geografin vidgas aldrig** (beslutet 2026-10-23 står
    kvar). Är allt uttömt, eller stoppar kredittaket, blir körningen vilande
    och letar vidare en gång per dygn (`korning.vila`): utfallet "Klar, under
    målet" finns inte längre för en Iris-körning. Gäller även provkörningar,
    inte listjobb.
24. **Inga obeställda och inga obedömda leads i leadslistan.** Antons ord: "det
    är också strängt förbjudet, både att lägga oprocessade leads i listan, samt
    lägga till fler leads än det som beställts, det är ingen bonus utan äter
    ofta på kundens budget." En körning skapar bara de Iris-leads som räknas mot
    beställningen. Ringlistans bolag (regel 15) är inte leads i listan: i en
    provkörning skrivs de till listan "Ringlista, Iris <datum>" under Listor, i
    en skarp körning ligger de i Samtal › Ringlista som förut (om även de ska
    till Listor är Antons beslut, inte fattat). `listvy.synliga` visar aldrig
    ett prospekt utan bedömning och utan mejl ur ring- eller provspåret, och
    veckoanalysen räknar inte ringbolag som nya leads.

**Ändring 2026-12-15 (Sebbe) — per kund, i dag bara Snajp. Går före regel 22:s
storlek 1–200:**

25. **Målgruppsgrinden och behovssignalen** (`settings.malgruppsgrind`). Före Jev
    och Gemini, i kod på allabolags bolagssida: högst 50 anställda, ingen koncern
    med fler än 5 bolag, inget utländskt moderbolag, ingen fond-, försäkrings-,
    pensions- eller investmentägare, ingen huvudbransch i SNI-listan
    (`malgruppsgrind.SNI_UTESLUT`). "Ingår i en koncern" fäller inte ensamt (ägarens
    holdingbolag). Varje lead kräver en citerad signal på försäljning eller
    kundhantering, och motiveringen skrivs i kod ur citatet. Okänd storlek eller
    ägande flaggas och blir högst B. Signaler ur bokslutet och registerhändelser
    (`settings.nyckeltalssignaler`, `app/leads/nyckeltal.py`) läggs i researchen;
    minskad omsättning är för Snajp ett skäl, inte ett hinder. Lägg aldrig till en
    SNI-kod utan att ha sett den i allabolags data. Skäl: `docs/BESLUT.md`
    2026-12-15, invariant INV-LEADS-ICP-001.

Koden: `snajp-support/app/leads/sources/merinfo.py` (filtret, `lage="iris"`
och `lage="lista"`), `app/leads/discovery.py:hamta_person_kontakt`
(kontaktkontrollen; `hamta_vd_kontakt` är listspårets strängare VD-variant).
För 23–24: `app/leads/korning.py` (påfyllnaden, spärren, vilan),
`app/api/leads.py:_fyll_pa_last` och `_spara_listspar`, `app/leads/listvy.py`.

## Hjälprutan och felrapporter (Antons beställning 2026-11-25)

Planen står i [`docs/PLAN-HJALPRUTAN-2026-11-25.md`](docs/PLAN-HJALPRUTAN-2026-11-25.md).
Tre regler som varje ändring där ska hålla:

1. **Hjälpen går under sin egen nyckel** (`SNAJP_KEY_SNAJP_HJALP`, kunden
   `snajp-hjalp`). Aldrig kundens nyckel, aldrig `proxyAsTenant`, aldrig
   `arbetsyta` i anropet (INV-HJALP-001 och 002). Kundens kunskapsbas skrivs
   bara genom kundens egen väg, efter kundens klick.
2. **Kundens text når aldrig en kodande agent direkt.** En människa hos Snajp
   godkänner först ett underlag utan namn, adresser och kunddata. Agenten får
   bara öppna en ändringsbegäran mot `development`, och inget av kundens ord
   skrivs till GitHub.
3. **Kundens ja är information.** Det släpper ingenting: `development` och
   `main` går som alltid.

**Ändring 2026-12-04 (Anton) — går före regel 2 och 3 ovan.** Antons ord: "jag vill ha flödet precis
som jag beskrev det, anpassa reglerna därefter. Nej, en egen branch och deploy med ändringen byggs enbart
mot kundens inlogg och mergas automatiskt UTAN människa, efter review av en agent som sett verifierat
ändringen med sina ögon, anpassa reglerna för att göra det möjligt."

4. **Den kodande agenten arbetar utan en människa emellan.** Kundens anmälan i hjälprutan går till en
   kodande agent (molnsession eller liknande) som gör ett första arbete på en egen gren. Ingen människa hos
   Snajp godkänner underlaget först. Regel 2 gäller alltså inte längre för det här flödet.
5. **En granskande agent släpper ändringen.** En egen agent granskar, och den ska ha sett ändringen med
   egna ögon (renderad, i bild) innan den godkänner. Därefter läggs ändringen ut så att **bara den
   inloggade kunden som anmälde** ser den, och mergas automatiskt utan människa. Regel 3 gäller alltså inte
   längre för det här flödet.
6. **Kundens återkoppling styr nästa steg:** ett nytt försök, eller en eskalering till en människa.
7. **Det som står kvar:** regel 1 (hjälpen går under sin egen nyckel), kundisoleringen, dataskyddet,
   webbplatsbedömningens sekretess och att hemligheter aldrig skrivs ut. Flödet **byggs bakom brytare
   som är av** i varje miljö (`KA_PA`, och en egen brytare för varje ny del), och ingenting slås på utan
   Antons ja. Arkitekturen och de öppna punkterna (vilken gren den automatiska mergen går till, grenskyddet
   på `main` som kräver Antons granskning, och vad agenten aldrig får röra) står i
   `docs/crm/plan-2026-12-04/PLAN.md` avsnitt 10 och 11. Besluten 2026-12-13 nedan går före där de
   krockar. Bygg inte förbi det som fortfarande är öppet: fråga Anton.

**Ändring 2026-12-13 (Anton) — körsättet, vad som får lämna EU och ingångarna.** Antons ord: "Utgå från
Anthropics API, eftersom vi har krediter där och allt kommer maskerat." och "Allt till kontakt@snajp.se,
team@snajp.se, sebastian, anton, samt en kommande support@snajp.se". Skälen och förvalen står i
[`docs/BESLUT.md`](docs/BESLUT.md) 2026-12-13.

8. **Körsättet och ändringsfilen.** Den kodande agenten och granskaren är Claude-agenter (Agent SDK mot
   Anthropics API) i engångsmaskiner i GitHub Actions i ett eget privat repo, utan riktig data och utan
   nycklar till Snajp. Agentens arbete lämnar maskinen som en ändringsfil med kontrollsumma, **aldrig som en
   push**: agenten har ingen skrivrätt utanför sin egen maskin och öppnar aldrig en ändringsbegäran. Vanlig
   kod prövar filen i grinden, granskaren ser den (i en egen maskin, utan att köra något ur ändringen), och
   först därefter publicerar ett betrott arbetsflöde den som en gren mot `development`. Kontrollsumman prövas
   i varje steg; en fil som bytts på vägen publiceras aldrig. Dirigenten är vanlig kod utan modell, med en
   tidsgräns på varje läge, och nyckeln med skrivrätt i det publika repot ligger aldrig hos Railway.
9. **Vad som får lämna EU.** Riktig kunddata (kundens text, bilder, kundens sida och konto) behandlas bara hos
   Snajp och i Vertex i en EU-region (INV-DATA-006). Granskarens besök i kundens konto sker i EU,
   skrivskyddat och bundet till ärendet. Till Anthropic går **bara** felunderlaget efter maskningen,
   ärendets svarspaket med påhittade värden och formbeskrivningar. Aldrig kundens bilder, aldrig omaskad
   text, aldrig en nyckel. Ett underlag som bär ett namn maskningen inte kände stoppar ärendet. Anthropic är
   inte underbiträde för kunddata (`docs/compliance/leverantorer.json`: "kodande agent, maskat felunderlag",
   åtgärden "aldrig kunddata" står kvar). Inget av kundens ord når GitHub, som förut.
10. **Mejl och chatt skapar ärendet utan klick.** I hjälprutan skapar kundens klick ärendet, som förut. Mejl
    till Snajps adresser (kontakt@, team@, sebastian@, anton@ och kommande support@ på snajp.se, alias till
    samma brevlåda) och chatten på startsidan har inget klick: där skapar agenten ärendet själv när den
    bedömer att något är fel. Det gäller bara en avsändare som är styrkt och registrerad användare hos en
    kund, och ärendet hamnar under användarens egen identitet. Ett ostyrkt mejl eller en anonym besökare får
    ingen insyn i något konto, och svaret går bara till den registrerade adressen. Brytaren är
    `MEJLINGANG_PA`, av.

## Dataskydd: DeepSeek får inte se kunddata

**Beslut 2026-08-24. Vänd inte tillbaka det utan att läsa varför.**

DeepSeek behandlar prompten i Kina. Allt som går genom support-agenten är
kundens kundmejl — namn, adresser, ärendetext — och en sådan
tredjelandsöverföring kräver SCC, en överföringskonsekvensbedömning och ett
uttryckligt villkor i PUB-avtalet. Inget av det finns.

`LLM_PROVIDER=deepseek` fäller därför uppstarten i varje miljö som bär eller
speglar riktig kunddata (`main`, `development` — kom ihåg att development är en
spegel av produktionen). Spärren sitter i `Settings.llm_provider_fault()` och
körs från `app/main.py` innan databasen ens öppnas. En felaktig deploy ska dö
högljutt, inte tyst skicka kunddata utomlands.

DeepSeek får köras lokalt och i testsviten, mot MemoryStorage och syntetiska
fixtures. Det är där den hör hemma.

Vill vi ta tillbaka den i drift av kostnadsskäl är det ett **avtalsbeslut**,
inte ett kodbeslut: SCC, TIA, PUB-villkor och information till kunden vid
tecknandet. Flagga till Anton — bygg inte tyst in det igen.

Status för resten av dataskyddsarbetet: [`docs/JURIDIK_ATGARDER.md`](docs/JURIDIK_ATGARDER.md).
Incidenter: [`INCIDENT_RESPONSE.md`](INCIDENT_RESPONSE.md).

## Arbetssätt: automatisera först, fråga sist

**Sträva alltid efter minsta möjliga friktion för användaren.** Varje fråga du
ställer är arbete du lämpar över. Innan du ber om något:

1. **Undersök om det verkligen kräver användarens hand.** Ofta finns ett CLI,
   ett API eller en MCP som gör samma sak. Att ett moment står beskrivet som
   "gör detta i dashboarden" betyder inte att det måste göras där.
2. **Installera verktyget själv** om tjänsten redan används i projektet.
   Railways API och CLI, `gh` — alla
   används här och får installeras och konfigureras utan att fråga.
3. **Bygg ett skript i stället för en instruktion.** `scripts/keys.py`,
   `scripts/onboard_tenant.py` och `scripts/verify_railway.py` är mönstret: det
   som annars blivit en punktlista i ett dokument blir ett kommando som går att
   köra om, verifiera och falsifiera.
4. **Fråga bara om du inte kan lösa det själv** — och säg då exakt varför, inte
   bara att det behövs.

Undantag som ALLTID kräver användaren, oavsett hur automatiserbart det ser ut:
lösenord till konton, betalningar och planuppgraderingar, OAuth-samtycken hos
tredjepartskonsoler, och åtgärder som är svåra att ångra (force-push som
skriver över någon annans arbete, radering av produktionsdata).

**Läckagespärr:** när du automatiserar med hemligheter — skriv aldrig ut dem.
Läs in dem ur `.env.deploy` (gitignorerad) i skriptet, echa dem aldrig i ett
skalkommando, och kom ihåg att en `cat` under felsökning läcker lika mycket som
en `echo`. Det har hänt i den här kodbasen.

<!-- agent-chorus:claude:start -->
## Agent Chorus Integration

This project is wired for cross-agent coordination via `chorus`.
Provider snippet: `.agent-chorus\providers\claude.md`

When a user asks for another agent status (for example "What is Claude doing?"),
run Agent Chorus commands first and answer with evidence from session output.

Session routing and defaults:
1. Start with `chorus read --agent <target-agent> --cwd <project-path> --json` (omit `--id` for latest).
2. "past session" means previous session: list 2 and read the second session ID.
3. "past N sessions" means exclude latest: list N+1 and read the older N session IDs.
4. "last N sessions" means include latest: list N and read/summarize those sessions.
5. Ask for a session ID only after an initial read/list attempt fails or when exact ID is requested.

Support commands:
- `chorus list --agent <agent> --cwd <project-path> --json`
- `chorus search "<query>" --agent <agent> --cwd <project-path> --json`
- `chorus compare --source codex --source gemini --source claude --cwd <project-path> --json`

If command syntax is unclear, run `chorus --help`.
<!-- agent-chorus:claude:end -->


<!-- BEGIN BEADS INTEGRATION v:1 profile:minimal hash:6cd5cc61 -->
## Beads Issue Tracker

This project uses **bd (beads)** for issue tracking. Run `bd prime` to see full workflow context and commands.

### Quick Reference

```bash
bd ready              # Find available work
bd show <id>          # View issue details
bd update <id> --claim  # Claim work
bd close <id>         # Complete work
```

### Rules

- Use `bd` for ALL task tracking — do NOT use TodoWrite, TaskCreate, or markdown TODO lists
- Run `bd prime` for detailed command reference and session close protocol
- Use `bd remember` for persistent knowledge — do NOT use MEMORY.md files

**Architecture in one line:** issues live in a local Dolt DB; sync uses `refs/dolt/data` on your git remote; `.beads/issues.jsonl` is a passive export. See https://github.com/gastownhall/beads/blob/main/docs/SYNC_CONCEPTS.md for details and anti-patterns.

## Agent Context Profiles

The managed Beads block is task-tracking guidance, not permission to override repository, user, or orchestrator instructions.

- **Conservative (default)**: Use `bd` for task tracking. Do not run git commits, git pushes, or Dolt remote sync unless explicitly asked. At handoff, report changed files, validation, and suggested next commands.
- **Minimal**: Keep tool instruction files as pointers to `bd prime`; use the same conservative git policy unless active instructions say otherwise.
- **Team-maintainer**: Only when the repository explicitly opts in, agents may close beads, run quality gates, commit, and push as part of session close. A current "do not commit" or "do not push" instruction still wins.

## Session Completion

This protocol applies when ending a Beads implementation workflow. It is subordinate to explicit user, repository, and orchestrator instructions.

1. **File issues for remaining work** - Create beads for anything that needs follow-up
2. **Run quality gates** (if code changed) - Tests, linters, builds
3. **Update issue status** - Close finished work, update in-progress items
4. **Handle git/sync by active profile**:
   ```bash
   # Conservative/minimal/default: report status and proposed commands; wait for approval.
   git status

   # Team-maintainer opt-in only, unless current instructions forbid it:
   git pull --rebase
   git push
   git status
   ```
5. **Hand off** - Summarize changes, validation, issue status, and any blocked sync/commit/push step

**Critical rules:**
- Explicit user or orchestrator instructions override this Beads block.
- Do not commit or push without clear authority from the active profile or the current user request.
- If a required sync or push is blocked, stop and report the exact command and error.
<!-- END BEADS INTEGRATION -->
