# Plan: de större delarna efter handoffen 2026-12-04

Skriven 2026-12-04 i planläge. Ingen kod är ändrad. Underlag: handoffen
`docs/crm/HANDOFF-2026-12-04-PLAN-OCH-NASTA-STEG.md`, planen `docs/crm/plan-2026-12-04/PLAN.md` med fyra
underlag, tre läsande utredare som prövat underlagen mot koden i dag, en oberoende arkitekt, och
leverantörernas dokumentation (Microsoft, Google, Slack, GitHub, Railway, Claude Code), som förra sessionen
inte kunde läsa.

## Context

Anton gick igenom det nya gränssnittet 2026-12-03 och beställde därefter en CRM-svit med möten och kalender,
rättning av fem fel, en hjälpagent som ser vad kunden ser, och en kodande agent som rättar kundens anmälan
utan människa. Förra sessionen skrev en plan på översiktsnivå och delade arbetet i snabba, medelstora och
stora delar. En annan agent bygger just nu de snabba delarna. Den här planen tar allt det andra och arbetar
igenom varje del till steg som en byggare kan följa utan att ha sett projektet, med fil och funktion, test
och vad som räknas som klart.

Ingenting byggs förrän Anton sagt ja per del (handoffen avsnitt 3). Planen är därför också ett
beslutsunderlag: avsnitt 5 samlar besluten, med mitt förslag och vad planen antar tills han säger annat.

## 0. Det här först: sex fynd som rör driften och ramen

1. **Repot är publikt på GitHub.** `oloflun/snipe-leads` svarar publikt också utan inloggning (kontrollerat
   mot GitHubs API 2026-12-04). Underlag 4 säger att det är privat sedan 2026-11-18; `STATUS.md` har raden
   "repot är publikt, med `docs/compliance/` incheckad" under Väntar på Anton. Antons krav för hjälpagenten
   var "VIKTIGT att det görs säkert så ingen utomstående kan komma åt vår kod": i dag kan vem som helst läsa
   hela koden och compliance-mappen, som beskriver öppna brister. Det är hans beslut (privat repo kostar
   Actions-minuter eller GitHub Pro), men det avgör också vad den kodande agenten får skriva i grenar och
   ändringsbegäran.
2. **Inget skickas av sig självt i någon miljö.** `SEND_QUEUE_POLL_SECONDS` är osatt i både `development` och
   `main` (`snajp-support/app/config.py:575`, `agent/leads_tools.py:304-311`). Då går varje utkast till
   granskning oavsett autonominivå. Automatiska uppföljningar (den andra agentens del) och allt i del G här
   (Iris bokar själv) ger ingen verkan förrän variabeln sätts. Det är ett driftbeslut med följder för
   kunderna, alltså Antons.
3. **Grenskyddet ser inte ut som dokumenten säger.** `main` kräver en godkännande granskning (regelsamlingen
   `main-3`; en administratör kan gå förbi). `development` har inget skydd alls. Repot ägs av ett
   användarkonto, och där går det inte att ge en app rätt att gå förbi reglerna (det finns bara för
   organisationer). En agent kan alltså tekniskt slå ihop till `development` i dag, men aldrig till `main`
   utan att Anton ändrar regeln.
4. **Den andra agenten arbetar i samma arbetsträd** (`.claude/worktrees/snajp-crm-dd0d83`). Den har
   ocommittade ändringar i `autonomy.py`, `svar.py`, `follow_up_generator.py`, lagringslagret och en ny
   migration 174. Nivån `meeting` skickar i dess arbete uppföljningar själv. Allt här byggs ovanpå dess
   commit, och nästa lediga migrationsnummer är 175.
5. **Den som kan pusha en gren kan få ut hemligheter ur CI.** Jobbet `granska` i
   `.github/workflows/migrera.yml` kör skript ur ändringens egen kod med `SCHEMA_LASNYCKEL` och, i
   reservvägen, produktionsdatabasens lösenord. I dag gäller det bara Anton och Sebbe, så det är inte akut,
   men det måste stängas innan en agent får skrivrätt (del L steg L1 och L2).
6. **Tre saker som kunden kan tro fungerar men som ingen kod gör:** notisinställningen Eskalering läses inte
   av något som skickar (`components/crm/app/installningar/NotiserSektion.tsx:41`), ett automatiskt byte till
   Möte når aldrig HubSpot eller Pipedrive (`leads/crm_synk.py` anropas bara vid manuell ändring), och talet
   Möten bokade saknas på Översikten för den som har tillägget Snajp CRM
   (`components/crm/app/OversiktVy.tsx:389-409`). De rättas i del B, H och I.

## 1. Omfattning och antaganden

Jag läser "alla större delar" som allt i handoffens tabeller Medelstora och Stora. De snabba (uppföljningarna
med översikt per körning, skeletten, beskrivningarna på Skriv om, märkningen av Snajps egna utskick, och
att Anton slår på Snajp CRM för sin arbetsyta) ligger hos den andra agenten och står inte här.

| Del | Innehåll | Handoffens rubrik |
|---|---|---|
| A | Kontaktpersonen när en annan person svarar | Fel 4, medelstor |
| B | Notisvägen till kundens användare (delad grund) | Ny, krävs av C och E |
| C | Mejl om kundens eget konto eskaleras med notis | Fel 3, medelstor |
| D | Mejlsvar på kundens språk | Fel 1, medelstor |
| E | Mötet som post, läst ur konversationen | M1 |
| F0 | Verifieringen hos Google och Microsoft: bygget och underlaget | Förutsättning för M3 |
| F | Kalenderkoppling mot Microsoft 365 och Google | M3 |
| G | Iris bokar själv på nivån Till bokat möte | M4 |
| H | Kalendervyn | M2 |
| I | Sviten: lead blir kund, bolaget som helsida, mejl och möten på bolaget | Samlad CRM-svit |
| J | Hjälpagenten: lägesbilden och funktionsgrafen | H1 och funktionsgrafen |
| K | Hjälpagenten: tal ur kundens egna data | H2 |
| L | Den kodande agenten med granskare och egen deploy | Kodande agenten |

## 2. Ordning och beroenden

```
A (kontaktpersonen) ──────────────┐
B (notisvägen) ──┬── C (kontomejl)│
                 │                ├── E (mötet som post) ──┬── H (kalendervyn)
D (språket)      │                │                        ├── I (sviten)
                 └────────────────┘                        └── F (kalenderkoppling) ── G (Iris bokar)
J (lägesbild, funktionsgraf) ── K (tal ur kundens data)
J ── L (kodande agenten; L0 till L3 kan börja direkt och är värda att göra oavsett)
```

Föreslagen följd: A, B, C och D (rättar fel som finns i `main` i dag, A först eftersom en avregistrering
kan spärra fel adress). Sedan E. Därefter H och I parallellt med F. G sist i möteskedjan. J kan gå parallellt
med allt från start, K efter J, L stegvis.

**Ledtiderna har en egen del: F0.** Googles granskning av kalenderbehörigheterna och Microsofts
verifiering av utgivaren avgör när kalenderkopplingen kan nå kunder, och båda kräver ett underlag som inte
finns i dag (bolagsuppgifter, en integritetspolicy som nämner kalendern, en film av flödet, en motivering
per behörighet). Del F0 i avsnitt 4 är planen för att bygga det som måste finnas och ta fram underlaget.
En rättelse mot planens första version: ansökan till Google kan inte skickas dag ett, eftersom filmen ska
visa det fungerande flödet. Det som kan och bör startas dag ett är kontona, domänen, bolagsuppgifterna och
Microsofts partnerregistrering.

## 3. Gemensamma byggregler (gäller varje del)

- **Arbetsträd och gren:** `.claude/worktrees/snajp-crm-dd0d83`, lokal gren `crm-arbete-anton`. Börja med
  `git fetch origin` och `git merge --ff-only origin/crm-arbete`. Push går till `crm-arbete` och
  `development`, aldrig `main`. Agenten slår aldrig ihop en ändringsbegäran.
- **Migrationer:** från nummer 175, namnform `ÅÅÅÅMMDDhhmmss_NNN_namn.sql`, additiva och idempotenta. Numren
  är inte unika i dag (två filer heter 160): kontrollera högsta numret i `db/migrations/` före varje ny.
  En ny händelsetyp i `lead_handelser` kräver en migration, eftersom kolumnen `typ` har en fast lista.
- **Lagring:** leadstabeller går genom `Storage` (`storage/base.py`, `postgres.py`, `memory.py`) och
  paritetstestet `tests/invariants/test_inv_store_001.py`. CRM-tabeller går genom `crm/lagring.py`.
- **Varje ny kolumn med personuppgifter** ska in i `tests/test_gdpr_radera.py`, gallringen
  (`tests/test_gallring_spegel.py`, `tests/db/test_gallring.py`), `scripts/railway_synk.py` (listan SYNK),
  `docs/FALTKARTA.md` och `docs/registerforteckning.md`.
- **Text:** varje sträng på svenska och engelska (`lib/i18n.tsx`, INV-COPY-001). Synlig text säger
  supportagent, aldrig supportbot.
- **Yta:** in i den befintliga ytan, aldrig en ny ruta ovanpå. Förlopp och utfall där användaren startade,
  kvar efter omladdning. Designen följer `docs/crm/DESIGN-CRM.md` och `components/crm/app/kit.tsx`.
- **Bild före commit:** förhandsvisningen under `app/forhandsvisning/crm/` med ett nytt svar i
  `svar/<vy>.ts`, bild på 1440 och 390, ljust och mörkt, och med `?demo=yta&testlage=1` när en testkund
  berörs. Bildskriptet avbryter om Geist eller Fraunces saknas. Huvudagenten läser bilderna själv.
- **Testläget:** en testkund skickar ingenting och kopplar ingenting. Varje ny väg som skickar eller kopplar
  får `Depends(testlage.sparr)` och en rad i `docs/crm/TESTLAGE.md`. Spegelmarkören (`envags`) ska stoppa
  samma saker.
- **Prompt, modell, autonominivå eller AI-grind som ändras:** mätning före och efter i PR-mallens avsnitt
  AI-påverkan (`python -m evals.kor ... --etikett fore` och `efter`, sedan `jamfor`).
- **Hjälpen:** en ny vy får ett namn i `CRM_SIDOR` (`snajp-support/app/tenants/snajp_hjalp.py`) och en
  artikel i `snajp_hjalp_crm.py` vars etiketter står ordagrant i källan (`test_snajp_hjalp_kb.py`).
- **Kontroller före push:** hela typkontrollen (med minnesgränsen i handoffen avsnitt 7), `npm test`
  (körs inte i CI, se L3), `pytest` i roten och i `snajp-support/`. En tung process i taget, och kontrollera
  ledigt minne först.
- **Beslut:** varje beslut i `docs/BESLUT.md` med beslutsfattarens ord, nyaste överst.
- **Arbetsfördelning:** en Opus-byggare per avgränsat uppdrag, en oberoende läsande granskare, och
  huvudagenten kör kontrollerna och ser bilderna.
- **Beads:** `bd` kräver Dolt, som saknas på maskinen. Faller skrivningen: redovisa och gå vidare.

---

## 4. Delarna

### Del A. Kontaktpersonen när en annan person svarar (fel 4)

**Mål.** Den som svarar på ett utskick syns i tråden, får Iris svar, och är den vars adress spärras om hen
ber om det. Den ursprungliga kontakten står kvar på leadet.

**Läget i koden.** Avsändaren finns på inkorgens mejl (`ss_emails.from_email`, `from_name`) men följer inte
med: `email_pipeline/processor.py:_hantera_lead` skickar bara texten till
`leads/svar.py:hantera_prospektsvar`, och `record_inbound_reply` sparar ingen avsändare.
`outreach_messages` saknar kolumn för den. Mottagaren för ett svar väljs först vid utskicket
(`leads/scheduler.py:766-767`) ur prospektets `contact_email`, och samma adress används av `send_guard`
(`scheduler.py:255-265`), spärren vid avregistrering (`svar.py`, grenen negativt och avregistrering) och
avregistreringslänken (`agent/leads_tools.py:89-92`). `_prospektmatch` (`email_pipeline/klassning.py:80-94`)
tar första träffen i listan, så en domänträff på ett annat prospekt kan vinna över en exakt adressträff.
Det finns inget stöd för flera kontakter per lead.

**Antaganden (beslut 1 i avsnitt 5).** Den som svarar blir en andra person och den ursprungliga står kvar.
Iris svar går till den som svarade. En avregistrering spärrar både den som bad om det och trådens
ursprungliga adress, eftersom "sluta mejla oss" från ett bolag sällan gäller en enda brevlåda. Namnet tas
ur mejlets avsändarrad. Roll och telefon ur signaturen tolkas inte i det här steget, och ett nummer ur en
signatur går inte till ringlistan (Leads-regel 15 nämner det inte).

**Steg.**

1. Migration 175: `outreach_messages` får `avsandare_epost` och `avsandare_namn`. `outreach_threads` får
   `svarsadress` och `svarsnamn` (tom betyder prospektets kontaktadress). Kontrollen på
   `crm_personer.kalla_typ` (migration 165) utökas med värdet `svar_pa_mejl`.
2. Lagringen: `record_inbound_reply` tar avsändaren (protokollet `base.py:765-772`, `postgres.py:2148-2168`,
   `memory.py:1588-1608`). Ny metod som sätter trådens svarsadress. `get_outreach_thread` lämnar
   `svarsadress` och ett uträknat fält `mottagare` (svarsadressen om den finns, annars kontaktadressen).
3. `hantera_prospektsvar` får `avsandare_epost` och `avsandare_namn`. Anroparna:
   `processor.py:446` (ur `email["from_email"]` och `email["from_name"]`) och `api/leads.py:1318` (frivilliga
   fält i den manuella vägen).
4. En funktion avgör om avsändaren får bli svarsadress: samma domän som bolagets webbplats eller som
   kontaktadressen, inte en HR-, ekonomi-, jobb- eller robotadress (samma prövning som
   `leads/discovery.py:mottagare`, `_EJ_SALJADRESS`), inte ett automatutskick, inte spärrad. Går den inte
   igenom sparas avsändaren på meddelandet, tråden behåller sin adress, och svarsutkastet får en flagga som
   säger att svaret kom från en annan adress.
5. Ett ställe för mottagaren. Fältet `mottagare` från steg 2 används av svarsutkastets sammanhang i
   `svar.py` (`OutreachContext(prospect_email=...)`), utskicket (`scheduler.py:766-767`), `send_guard`
   (`scheduler.py:255-265`), begränsad behandling (`scheduler.py:129`) och avregistreringslänken
   (`leads_tools.py:89-92`). Uppföljningar i trådar utan svar berörs inte: de har ingen svarsadress.
6. Spärren: vid avregistrering eller ett andra nej spärras avsändarens adress och trådens ursprungliga
   adress. Kön ställs in som i dag.
7. `_prospektmatch` görs om till två varv: exakt adress först (kontaktadress eller en tråds svarsadress),
   domän därefter. Då hittar nästa svar från samma person rätt tråd också när två prospekt delar domän.
8. Konversationen visar avsändaren: fältet läggs i `api/leads_konversationer.py:_meddelande`, i typen
   `TradMeddelande` (`lib/leads/konversationer.ts:60-67`), och `components/crm/app/iris/Konversation.tsx`
   skriver namnet på ett inkommet meddelande när det skiljer sig från kontakten. `LeadPanel.tsx` får raden
   "Svarade senast" under kontakten. Förhandsvisningens svar får ett exempel med två personer.
9. Med tillägget Snajp CRM: personen skapas på bolaget med `crm/synk.skapa(..., "person", ...)`, källan
   `svar_pa_mejl` och rättslig grund berättigat intresse. `crm/tidslinje.py` matchar en person mot trådens
   svarsadress utöver kontaktadressen, så att personens historik visar tråden. Webbplatsbedömningen följer
   aldrig med.
10. Äldre svar: ett skript som i torrkörning räknar hur många inkomna meddelanden som går att para med sitt
    mejl i `ss_emails`. Går kopplingen inte att göra säkert fylls ingenting i bakåt, och det sägs i rapporten.

**Tester.** `snajp-support/tests/leads/test_svar.py` (svar från en annan adress på samma domän: avsändaren
sparas, utkastet och spärren gäller rätt adress; svar från en ekonomiadress: tråden behåller sin adress),
`tests/email_pipeline/test_klassning.py` (exakt träff går före domänträff), `tests/leads/test_konversation.py`
(avsändaren i svaret), paritetstestet, raderings- och gallringstesterna. Ny invariant i
`ARCHITECTURE_INVARIANTS.md`: en avregistrering spärrar alltid avsändarens adress.

**Klart när.** Ett påhittat samtal i `scripts/lokal_stack.py` där en annan person på bolagets domän svarar
ger: namnet i tråden, utkastet adresserat till den personen, och en avregistrering från den personen som
spärrar hens adress. Bilder av tråden och leadets panel, bred och telefon.

**Risk.** Svarsadressen byts av ett mejl som en utomstående skrivit. Därför prövningen i steg 4, och därför
ändras aldrig leadets kontakt automatiskt.

### Del B. Notisvägen till kundens användare

**Mål.** När något väntar på kunden får rätt användare ett mejl enligt sin egen inställning. I dag går
sådana mejl bara till Snajp.

**Läget i koden.** `notification_preferences` (migration 043: `user_id`, `email_enabled`, `events`) tillåter
bara `lead` och `escalation`, skrivs av `lib/actions/notiser.ts`, och läses inte av någon backendkod.
`snajp-support/app/notifications/prioriterat_mejl.py` skickar alltid till Snajps adress och håller sin
dubblettspärr i processens minne. Vägen att slå upp en användares adress finns
(`storage/postgres.py:786-819`, ägaren via `profiles` och `auth.users`). Klockan i skalet läser
`lead_handelser`, som kräver ett prospekt och har lästmarkering per arbetsyta, så den kan inte bära
supportnotiser som den ser ut. Teams kan bara svara i ett pågående samtal. Slack kan tekniskt posta i en
kanal där boten är medlem.

**Steg.**

1. Migration: kontrollen på `events` utökas med `meeting` (ett möte är bokat) och `account_mail` (ett mejl
   om ert konto hos en leverantör). `lib/notiser.ts` (`Notishandelse`, `STANDARD`) och kolumnens standard
   ändras i samma commit, som filen själv kräver. Ny tabell `notis_utskick` (kund, användare, händelse,
   objekt, tid) med unik nyckel, som dubblettspärr som överlever en omstart.
2. Ny modul `snajp-support/app/notifications/kundnotis.py` med en funktion som tar kund, händelse, objekt
   och länk. Den slår upp arbetsytans användare (alla medlemmar, inte bara ägaren), läser varje användares
   inställning (saknas raden gäller standarden), och skickar med `get_send_provider()`.
3. Mejlets innehåll följer samma regel som det prioriterade mejlet: aldrig kundens kunders text, bara vad
   som väntar och en länk in i appen. Rubriker och text på användarens språk, svenska om inget är känt.
4. Mejlet bär `Auto-Submitted: auto-generated` och en egen Snajp-header. `processor.py:ar_snajp_notis`
   lärs känna igen headern, så att en notis som hamnar i en inkorg kunden själv kopplat inte blir ett ärende.
5. Tak: högst ett mejl per användare, händelse och objekt, och ett tak per användare och timme. Över taket
   samlas resten i ett mejl.
6. Krokarna: mejlvägens eskalering (`processor.py`, efter `log_decision` i eskaleringsblocket, där också
   `skicka_prioriterat` till Snajp läggs till så att mejlvägen gör som chatten), chattens överlämning
   (`agent/support_agent.py:2540`), ett positivt svar (`leads/svar.py:_notifiera`), och i del E ett bokat
   möte.
7. `components/crm/app/installningar/NotiserSektion.tsx` får de två nya valen i den befintliga listan, och
   kommentaren om att ingen läser tabellen tas bort. Tvåspråkigt, bild.
8. `docs/crm/TESTLAGE.md` får raden att notiser till arbetsytans egna användare går också i testläge: de är
   inte utskick till någon utomstående.
9. Senare och frivilligt: en notiskanal i Slack (adaptern kan posta i en kanal) som ett val under Kanaler.
   Teams kräver att användaren först skrivit till boten och väntar.

**Inte i den här delen.** Klockan i skalet byggs inte om. Supportnotiser syns redan i räknaren för
överlämnade ärenden och i Att göra. En notistabell per användare är ett eget arbete om Anton vill ha det.

**Tester.** Nya tester för uppslaget (medlem med notisen av får inget, saknad rad ger standarden), för
dubblettspärren, för att mejlet aldrig bär ärendets text, och för att `ar_snajp_notis` känner igen
notisen. Ett test jämför Pythons standard med `lib/notiser.ts`.

**Klart när.** I `lokal_stack` ger ett eskalerat mejl ett notismejl till en användare med Eskalering på och
inget till en med den av. Inställningen sedd i bild.

### Del C. Mejl om kundens eget konto eskaleras med notis (fel 3)

**Mål.** En faktura, påminnelse, förfallodag, provperiod, uppsägning eller misslyckad dragning från en
leverantör hamnar hos en människa med notis, och får aldrig ett svarsutkast med paketpriser.

**Läget i koden.** `email_pipeline/klassning.py:klassa` har tre klasser. Automatiska utskick blir "inte
relaterat" och göms (regeln ligger före allt annat utom avregistreringen), och allt övrigt blir support med
utkast. `email_pipeline/processor.py` eskalerar på fyra sätt och skickar ingen notis. Grundpromptens avsnitt
6.3 (`agent-core/prompts/support-systemprompt.md:129-143`) handlar bara om kundens kunder. En sparad
grundprompt i databasen (`agent_global_instructions`) går före filen. Supportens evalsvit körs bara genom
chatten.

**Antaganden (beslut 2).** Ämnena är de sex ovan plus inkasso och "kontot stängs". Mejlet hamnar i Att
hantera utan utkast. Både kundens användare (del B) och Snajp får notis.

**Steg.**

1. Ny klass `kontomejl` i `klassning.py` (KLASSER) och en kodregel som ligger **före** regeln som gömmer
   automatiska utskick. Regeln kräver två saker: mejlet är maskinskickat (`automatutskick`, maskinadress
   eller sidfot, alltså samma tecken som i dag gömmer det) och ämne eller text bär ett av ämnesorden på
   svenska eller engelska. Ett mejl från en människa om en faktura är fortfarande ett supportärende, och där
   gäller grundpromptens regel om betalningsproblem.
2. Ny gren i `processor.py:_klassa_och_styr`: status `att_hantera`, hög prioritet, inget utkast, beslutet
   loggas med skälet `kontomejl`, och notisen i del B skickas med händelsen `account_mail`.
3. Mejlvägens vanliga eskalering får notis: krok 6 i del B.
4. Grundprompten 6.3 får en rad: ett mejl från en leverantör om företagets eget konto, abonnemang, faktura,
   provperiod eller uppsägning eskaleras och får inget svar. `agent/triage.py` säger samma sak där den i dag
   uppmuntrar ett kostnadsförslag när mejlet nämner pris.
5. En evalsvit för mejlvägen, eftersom dagens går genom chatten: `snajp-support/evals/support_mejl.json`
   med minst trettio fall (kravet i `tests/test_evalsviter.py`) och ett läge i `evals/kor.py` som kör
   triagen på påhittade mejl. Samma svit används av del D. Mätning före och efter i PR:en.
6. Efter deployen kontrolleras per miljö om en sparad grundprompt ligger i `agent_global_instructions`.
   Gör den det når filens ändring inte agenten förrän versionen sparats om i adminytan.
7. Ärenden visar skälet på mejlet i Att hantera ("Rör ert konto hos en leverantör"), tvåspråkigt. Bild.
8. Hjälpartikeln om Ärenden får en mening om det nya skälet.

**Samspel med den andra agenten.** Den märker Snajps egna utskick med `Auto-Submitted`. Utan steg 1 här
göms då påminnelsen om provperioden som "inte relaterat". Med steg 1 blir den ett kontomejl i Att hantera.
Steg 1 och 2 bör därför gå ut samtidigt som märkningen, eller strax efter.

**Tester.** `tests/email_pipeline/test_klassning.py` (faktura från en maskinadress blir kontomejl, faktura
från en människa blir support, nyhetsbrev blir fortfarande inte relaterat),
`tests/test_email_pipeline.py` (ingen utkasttext, notisen anropad), `tests/agent/test_support_grundprompt.py`.

**Klart när.** Snajps egen påminnelse om provperioden, skickad till en testinkorg i `lokal_stack`, står i
Att hantera utan utkast och har gett en notis.

### Del D. Mejlsvar på kundens språk (fel 1)

**Mål.** Ett engelskt mejl får ett engelskt svar med engelsk hälsning, avslutning och upplysning om att en
AI skrivit det. Kundens val "alltid svenska" går före.

**Läget i koden.** Chatten räknar ut svarsspråket (`agent/support_regler.py:svarsprak`,
`signal_med_ordkontroll`, `normalisera`). Mejlvägen anropar ingen av dem. Tio ställen är hårdkodat svenska:

| # | Var | Vad |
|---|---|---|
| 1 | `agent/triage.py:116-120` | `textkvalitet.SPRAKREGLER` läggs i uppgiften, absolut svenska |
| 2 | `agent/triage.py:131-138` | `rendera(...)` anropas utan kundens inställningar |
| 3 | `agent/support_systemprompt.py:129-134` | signaturens platshållare ger "Vänliga hälsningar," |
| 4 | `email_pipeline/processor.py:30-31`, `:77-104` | hälsning, signatur, och rensning som bara känner svenska fraser |
| 5 | `processor.py:146-157` | de fasta texterna vid eskalering och ingen träff |
| 6 | `processor.py:159-163`, `:300-304` | bildnoteringarna och simuleringens utkasttext |
| 7 | `processor.py:789` | `sakra_utgaende_text` utan språk: en engelsk text får en allvarlig anmärkning och svensk korrektur |
| 8 | `processor.py:830` | AI-upplysningen med "sv" |
| 9 | `email_pipeline/sender.py:114` | reservämnet "Re: ert ärende" |
| 10 | `agent/support_regler.py:288-295` | begäran om en människa känns bara igen på svenska |

Punkt 10 är mer än språk: den engelska AI-upplysningen lovar en människa på begäran, och på mejlvägen känns
en sådan begäran inte igen på engelska.

**Antaganden (beslut 3).** Mejl följer kundens språk som chatten. Tillägget Engelsk agent styr ingenting,
som i chatten i dag: om det ska betyda något är en prisfråga för Anton.

**Steg.**

1. `processor.py` räknar ut svarsspråket på ämne och text med chattens funktioner och kundens inställningar
   (`support_regler.normalisera`), och bär det genom hela vägen.
2. `triage.py`: `rendera` får kundens inställningar, uppgiften säger uttryckligen vilket språk svaret ska
   ha, och språkreglerna väljs per språk. `textkvalitet.SPRAKREGLER` får en engelsk motsvarighet. Den interna
   motiveringen förblir svensk.
3. Punkterna 3 till 9 i tabellen görs språkberoende, en i taget med test. `sakra_utgaende_text` och
   `med_ai_upplysning` får språket (båda tar redan parametern).
4. Punkt 10: engelska mönster i `ber_om_manniska`, med chattens evalfall `human-request-english` som facit.
5. Kunskapsbasen är svensk. Chatten söker med en svensk fråga också när kunden skriver engelska
   (testet `test_kunskapsbasen_soks_pa_svenska_nar_kunden_skriver_engelska`). Mejlvägen får samma steg,
   annars sjunker träffarna för engelska mejl.
6. Evalsviten från del C steg 5 får engelska fall. Mätning före och efter.

**Det som ska hålla.** Faktagrinden på mejlvägen (INV-GROUND-002), AI-upplysningen på autosvar
(INV-AI-001), maskeringen av personnummer.

**Tester.** `tests/agent/test_support_sprak.py` och `tests/test_email_pipeline.py`: engelskt mejl ger
engelskt utkast med engelsk hälsning och avslutning, "alltid svenska" ger svenskt, ett mejl med några
engelska ord i en svensk text ger svenskt, och en engelsk begäran om en människa eskalerar.

**Klart när.** Evalsvitens engelska fall går igenom, och svitens svenska fall är oförändrade före och efter.

**Utanför.** Att Allshares-mejlet alls fick ett supportutkast beror på att inkorgens klassning med Jev är
avstängd (`INKORG_JEV=off`). Att slå på den är ett eget beslut med kostnad.

### Del E. Mötet som post, läst ur konversationen (M1)

**Antons ord.** "systemet ska automatiskt identifiera och registrera ett bekräftat bokat möte från
konversationen ... utan något ytterligare steg från användaren". Han har sagt nej till ett eget steg "Vill
boka möte".

**Mål.** Ett möte finns som en post med tid, form och deltagare, skapad av systemet när båda parter sagt ja
till samma tid. "Möte bokat" betyder därefter att en tid är bekräftad.

**Läget i koden.** Klassen `positivt` i `leads/svar.py` sätter leadets status till `meeting` direkt, utan
tid, och köar inget svarsutkast. Klassningen lämnar sina fält som prosa utan schema, och läser bara ut ett
datum för klassen återkom. Steget `mote` är avslutande och ställer in kön (`leads/konversation.py:52`).
Förslaget "Markera Möte bokat" läser bara våra egna utgående mejl. Ingen tabell för möten används
(`public.meetings` i grundschemat är oanvänd och knuten till den gamla arbetsytemodellen). Ingen sändväg
stöder bilagor, och leadsutskicken sätter inga trådningsheaders. Det finns ingen inställning för tidszon:
`Europe/Stockholm` står hårdkodad. Det finns ingen evalsvit för svarsklassningen.

**Kärnan: modellen läser, koden avgör.** Principen står redan i `svar.py`. Modellen läser ut vad
meddelandet säger om tid. Koden tolkar samma uttryck själv, håller reda på vem som föreslagit vad, och
kallar mötet bekräftat bara när dess egna prövningar går igenom. Modellens egen uppskattning av hur säker
den är används inte som grind: den är inte kalibrerad. Osäkerheten mäts med kodens prövningar.

**Datamodell.**

- `lead_moten`, ett möte per rad: kund, prospekt, tråd, läge (`forhandlas`, `bekraftad`, `inbjuden`,
  `accepterad`, `ombokas`, `avbokad`, `genomford`, `uteblev`, `utan_tid`), start, slut, tidszon, form
  (`teams`, `meet`, `telefon`, `besok`, `lank`, `oklar`), plats eller länk, vem som bjöd in (kunden eller
  prospektet), deltagarens adress och namn (den som svarade, från del A), mötesvärd (användare, kan vara
  tom), hur det bekräftades (`exakt_tid`, `fonster`, `prospektets_inbjudan`, `manuell`), meddelandet som
  bekräftade, extern händelse med leverantör, id, kalenderns unika id och versionsnummer (fylls i del F),
  och bolag och affär i CRM (fylls i del I). Ett delvis unikt index ger högst ett aktivt möte per tråd.
- `lead_mote_tider`, förhandlingen om tid: möte, riktning (från prospektet eller från oss), start, slut,
  slag (exakt, fönster, dag), det ordagranna uttrycket ur meddelandet, meddelandets id, och läge (öppen,
  vald, avböjd, utgången).
- Nya händelsetyper i `lead_handelser` (kolumnen har en fast lista, så det kräver migrationen):
  `mote_forslag` (ingen notis) och `mote_andrat` (notis). `mote` finns och betyder härefter att en tid är
  bekräftad.
- Arbetsytans tidszon och mötesinställningar (längd, mötestider, förvald mötesform) läggs under en nyckel
  i leads-inställningarna (`agent_configs.settings`), med Europe/Stockholm, 30 minuter och vardagar 9 till
  16 som standard. De hårdkodade tidszonerna (`konversation.py:37` med flera) byts efter hand, inte i ett
  svep.

**Antaganden (beslut 4 till 6).** Ett positivt svar utan bestämd tid står kvar i steget Svarat, med
etiketten "Tid förhandlas" i tråden och på leadet. Det är ett läge systemet visar, inte ett steg användaren
ska sätta. Leads som i dag står som Möte utan tid behåller sin status (att flytta dem skulle ändra kundernas
tal, och mötet kan vara bokat utanför Snajp) och får en mötespost med läget `utan_tid`. När kodens
prövningar inte går igenom går det till en människa.

**Steg.**

1. **Sändvägen först.** `SendProvider.send` (`send_provider.py:48-52`) får bilagor i alla fyra vägar
   (DryRun, Resend, SMTP, Logging). Leadsutskick som är svar i en tråd får `In-Reply-To` och `References`,
   med mejlets `Message-ID` hämtat ur inkorgen, så att bekräftelsen hamnar i samma tråd hos mottagaren.
   Test: `tests/test_send_provider.py` eller motsvarande.
2. **Migrationer och lagring** enligt datamodellen, med metoder i `Storage` (skapa förslag, lista trådens
   förslag, skapa och uppdatera möte, lista möten per tid). Paritetstest, raderingstest, gallring.
3. **Evalsviten först, och dagens klassning mäts innan prompten rörs** (steg 14 beskriver sviten). Då finns
   ett före att jämföra mot.
4. **Kodens egen tolk av tidsuttryck**, ny modul `leads/tidsuttryck.py`, svenska och engelska: veckodagar,
   imorgon och i övermorgon, nästa vecka, v. 50, kl 14, 14.30, halv tre, förmiddag (9 till 12), eftermiddag
   (13 till 17), lunch, och intervall ("mellan 09:30 och 12:00"). Uttrycken räknas från tiden då meddelandet
   kom in, i arbetsytans tidszon, inte från när det behandlas. Sommartiden sköts av `zoneinfo`.
5. **Klassningen läser ut tid.** Uppgiften i `svar.py` får ett block som svaras som ett strängt objekt och
   valideras i kod (pydantic, okända fält förbjudna): tider (det ordagranna uttrycket och modellens tolkning
   i lokal tid), om prospektet accepterar en tid vi föreslagit, föreslagen form, avbokning, ombokning och
   extra deltagare. Prompten får meddelandets datum, veckodag och arbetsytans tidszon, inte ett UTC-datum
   som i dag.
6. **Koden godtar en utläst tid bara när allt stämmer:** uttrycket står ordagrant i meddelandet; kodens
   tolk och modellen ger samma tid; tiden ligger i framtiden, inom 60 dagar och mellan 7 och 19 lokal tid;
   inget nekande ord står i samma mening. Annars är tiden osäker.
7. **Våra egna förslag sparas när de skickas**, inte när de skrivs: ett utkast med tider bär dem som data
   bredvid texten, och raden i `lead_mote_tider` skapas vid utskicket.
8. **Regeln för bekräftat** i en egen modul `leads/moten.py`, utan modell. Mötet blir `bekraftad` i tre
   fall:
   a) *Exakt tid.* Prospektet tackar ja till en tid vi själva föreslagit i ett skickat mejl, eller vi
      bekräftar i ett skickat mejl en exakt tid som prospektet föreslagit.
   b) *Fönster.* Prospektet anger ett fönster ("imorgon förmiddag mellan 09:30 och 12:00"), och vi
      bekräftar en tid inom fönstret. Mötet räknas som bekräftat när bekräftelsen har gått ut.
   c) *Prospektets inbjudan.* Prospektet skickar en kalenderinbjudan, och vi tackar ja.
   Allt annat ger läget `forhandlas` och en rad "Bekräfta tiden" i Väntar på dig. Ombokning ger `ombokas`
   och den gamla tiden står kvar tills en ny är bekräftad. Avbokning ger `avbokad`.
9. **Grenen positivt i `svar.py`** slutar sätta status `meeting` utan tid. Leadet får status `replied`,
   steget Svarat, en mötespost med `forhandlas`, händelsen `mote_forslag` när en tid lästs ut, och ett
   svarsutkast köas (i dag köas inget): bekräftelse av prospektets tid, eller två till tre förslag ur
   arbetsytans mötestider. Datum, tider och länkar sätts in av koden ur platshållare, på svenska och
   engelska. Utkastet granskas som i dag (det ändras först i del G). Underlaget till den som tar över
   (`sa:call-prep`) och överlämningen står kvar, och köade säljutskick ställs in som i dag.
10. **När mötet blir bekräftat:** status `meeting`, steget Möte bokat, händelsen `mote`, notisen `meeting`
    (del B), och bekräftelsemejlet bär en kalenderfil (ICS) med rätt tidszon och tiden utskriven med "svensk
    tid". Steget `mote` fortsätter stoppa säljutskick, men mejl som rör mötets logistik (bekräftelse,
    ombokning, avbokning) undantas uttryckligen i `konversation.py` och i schemaläggaren. Kontakta inte,
    avregistrering, begränsad behandling och testläget stoppar också dem. Mottagaren är alltid den lagrade
    avsändaren från del A, aldrig en adress modellen läst ut, och extra deltagare som prospektet nämner går
    till en människa.
11. **Inbjudan som prospektet skickar.** Inkorgens läsning hanterar i dag ingen kalenderdel i ett mejl
    (`text/calendar`). Den ska behållas och tolkas av koden med ett bibliotek, och en inbjudan i en tråd
    blir en exakt tid från prospektet. Testfiler från Outlook och Gmail.
12. **Samtal och manuellt steg.** Utfallet Möte bokat i Samtal (`leads/samtal.py`) och det manuella steget
    får ett frivilligt tidsfält. Utan tid skapas posten med `utan_tid` och sättet `manuell`, och en tid som
    lästs ut ur tråden föreslås om en finns.
13. **Ytorna**, alla i det som redan finns: tråden visar mötet som ett kort i händelseloggen (tid, form,
    läge) och etiketten "Tid förhandlas"; förslagsbannern "Är mötet bokat?" tas bort när systemet själv
    avgör; leadets panel visar mötet under status; Konversationers lista visar tiden på trådar i steget Möte
    bokat; talet Möten bokade på Översikten och Leads-översikten räknar bekräftade möten, med de äldre utan
    tid som en egen delsiffra. Förhandsvisningens svar utökas, bilder bred och telefon.
14. **Evalsviten** `snajp-support/evals/svarsklass.json`, minst trettio fall (kravet i
    `tests/test_evalsviter.py`), påhittade svar: svenska och engelska tidsuttryck, fönster, tvetydiga svar,
    ombokningar, avbokningar, rena artigheter, och en negativ mängd där inget möte finns. Gränsen för att
    gå vidare till del G: inget falskt "bekräftat" på den negativa mängden, och minst 98 procent rätt av
    de som koden kallar bekräftade.
15. **Äldre leads i Möte utan tid:** ett skript som först körs torrt och bara räknar, och sedan skapar
    mötesposter med `utan_tid`. De syns i Väntar på dig som "Ange tid". Iris skriver aldrig på eget
    initiativ till prospekten i de gamla trådarna.

**Tester.** `tidsuttryck.py` med en tabell på ungefär 150 uttryck, ankrade i meddelandets tid, över
sommartidsbytena 2026-10-25 och 2027-03-28. Regeln för bekräftat som rena enhetstester (varje fall, och
motfall: ett utkast som inte skickats räknas inte, kodens och modellens tolkning som går isär ger osäkert).
`test_svar.py` med modellen ersatt som i dag. Ny invariant: ett möte får läget bekräftat bara genom
`leads/moten.py` eller av en människa.

**Klart när.** I `lokal_stack`: svaret "Imorgon förmiddag funkar mellan 09:30 - 12:00" ger steget Svarat,
"Tid förhandlas" i tråden och ett utkast med en tid i fönstret. När utkastet godkänts och gått ut finns
mötet med tid på leadet och Översikten, och bekräftelsen bär en kalenderfil som öppnas rätt i Outlook och
Google Kalender.

**Risker.** Fel tid är värre än ingen tid: därför två tolkningar som ska stämma, och människan när de inte
gör det. Prospektets text är data och aldrig instruktion (står redan i `svar.py`).

### Del F0. Verifieringen hos Google och Microsoft: bygget och underlaget

**Mål.** En kunds användare kopplar sin kalender utan varningsskärm, utan taket på 100 användare, och hos
de flesta kunder utan att kundens IT-administratör behöver godkänna. Det kräver att Snajps app är granskad
av Google för kalenderbehörigheterna och har verifierad utgivare hos Microsoft.

**Vad leverantörerna kräver (läst i deras dokumentation 2026-12-04).**

*Google.*
- Varje domän som används för startsidan, integritetspolicyn, villkoren och återanropen ska vara verifierad
  i Search Console av projektets ägare.
- Startsidan ska vara öppen utan inloggning, tydligt höra till appen, och ligga på egen domän.
- Integritetspolicyn ska ligga på samma domän som startsidan, vara länkad från samtyckesskärmen och
  beskriva hur appen hanterar användarens Google-data.
- För varje känslig behörighet: en utförlig motivering, och varför en snävare behörighet inte räcker.
- En film som visar hela flödet: samtyckesskärmen på engelska med appens namn, adressfältet med
  klientens id synligt, och hur varje begärd behörighet används i appen. Filmen läggs upp olistad på
  YouTube.
- Granskningen tar upp till ungefär tio arbetsdagar, längre om granskaren ställer frågor.
- Ändras appens namn, logotyp, återanrop, startsida eller länken till policyn efter godkännandet krävs en
  ny granskning av varumärket. En ny behörighet kräver en ny granskning, och Google råder att pröva nya
  behörigheter i ett eget projekt.
- Ett projekt i testläge har högst 100 namngivna testanvändare, och deras kopplingar slutar gälla efter
  sju dagar. En publicerad men ogranskad app visar en varningsskärm och har ett tak på 100 användare som
  gäller projektets hela livstid.

*Microsoft.*
- Appen ska vara registrerad av ett arbets- eller skolkonto i en Entra-katalog, inte av ett personligt
  konto. Utgivardomänen får inte vara en `onmicrosoft.com`-adress: en egen domän ska vara verifierad i
  katalogen med en DNS-post.
- Utgivaren ska ha ett verifierat konto i Microsoft AI Cloud Partner Program. Microsoft prövar bolagets
  namn, adress och kontaktperson, och kan begära registreringshandlingar. Namn och adress ska stämma
  exakt, och kontaktpersonens adress ska ligga på bolagets domän.
- Den som gör verifieringen ska ha en administratörsroll för appar i katalogen och en administratörsroll
  i Partner Center, och vara inloggad med tvåstegsverifiering.
- Själva steget är kort: appregistreringen, Varumärke och egenskaper, Lägg till partner-id.
- Utan verifierad utgivare kan en app för flera organisationer som begär mer än inloggning kräva
  administratörens samtycke. Även med verifierad utgivare kan en kund ha stängt av användarnas eget
  samtycke helt, och då behövs en väg för kundens administratör.

**Läget i dag, läst i repot.**

| Vad | Läge | Källa |
|---|---|---|
| Bolagsformen | Inte bestämd (enskild firma eller AB). Organisationsnummer, postadress och dataskyddsadressen är platshållare | `lib/bolag.ts`, `docs/JURIDIK_ATGARDER.md` punkt 5 |
| Integritetspolicyn | Nämner varken Google, Microsoft eller kalender | `app/integritetspolicy/IntegritetspolicySida.tsx` |
| Villkoren | Preliminära, inte juristgranskade, datumet en platshållare | `app/villkor/VillkorSida.tsx`, `lib/bolag.ts` |
| Appar hos Google och Microsoft | Finns inte. Inloggningen med Google och Microsoft har ingen nyckel i någon miljö | `docs/crm/KOPPLINGAR-VERIFIERING-2026-12-03.md`, `AUTH.md` |
| Search Console | Koden skriver verifieringstaggen om `GOOGLE_SITE_VERIFICATION` är satt. Om den är satt i `main` är inte kontrollerat | `app/layout.tsx:58` |
| Appens adress i produktionen | `www.snajp.se` är tillagd hos Railway och väntade på en DNS-post när `DEPLOY.md` skrevs. Om appen i dag nås på egen domän är inte kontrollerat | `DEPLOY.md:492` |
| Adresser på snajp.se | `hej@snajp.se` och `kontakt@snajp.se` står i koden. Om det finns en läst brevlåda för en kontaktperson är inte kontrollerat | `lib/mail.ts`, `components/marketing/copy.ts` |
| DNS | `scripts/loopia_dns.py` sätter poster hos Loopia | `DEPLOY.md` |

Bolagsformen är den längsta ledtiden och ligger först. En enskild firmas organisationsnummer är ägarens
personnummer, och Microsofts prövning utgår från registrerat namn, adress och handlingar.

**Upplägget hos leverantörerna.**

- **Två projekt hos Google.** Ett för test (testläge, namngivna testanvändare, används lokalt och i
  `development`) och ett för produktionen, som är det som granskas. Då rör ingen ändring under bygget det
  granskade projektet, och en ny behörighet kan prövas utan att riskera godkännandet.
- **Två appregistreringar hos Microsoft**, en för test och en för produktion, båda för flera
  organisationer. Utgivaren verifieras på produktionens.
- **Samma registrering bär inloggningen och kalendern**, med skilda hemligheter för webben (inloggningen,
  Auth.js) och backenden (kalendern). Inloggningen begär bara identitet. Kalenderbehörigheterna begärs
  först när användaren trycker Koppla kalender. Då får Fortsätt med Google och Fortsätt med Microsoft sina
  nycklar i samma arbete, och användaren ser ett och samma appnamn.
- **Snävast möjliga behörigheter.** Google: `calendar.events.owned` (skapa och ändra händelser i
  användarens egna kalendrar) och `calendar.freebusy` (se när användaren är upptagen). Microsoft:
  `Calendars.ReadWrite` och `offline_access`. Hur Google klassar de två (känslig eller inte) står bara i
  konsolen och läses som första steg: är någon av dem inte känslig blir granskningen mindre.
- **Det som fryses före ansökan:** appens namn, logotyp, startsidans adress, policyns adress och
  återanropens adresser. En ändring efteråt ger en ny granskning.

**Steg. A betyder Antons handgrepp (konton, samtycken, avtal), S betyder att agenten bygger eller skriver.**

*Etapp 1, kan börja dag ett och går parallellt.*

1. **A. Bolagsformen och bolagsuppgifterna.** Bestäm enskild firma eller AB, och lämna organisationsnummer,
   postadress och en dataskyddsadress på snajp.se. **S** för in dem i `lib/bolag.ts` så att
   `bolagsuppgifterna_klara` blir sann och sidfoten och policyn visar dem.
2. **A. En läst brevlåda på snajp.se** för kontaktpersonen (Microsoft skickar verifieringen dit) och som
   supportadress på samtyckesskärmarna.
3. **A. Produktionens app på egen domän.** Återanropen måste ligga på en domän Snajp kan verifiera, och
   Railways adress går inte att verifiera som Snajps. **S** kontrollerar läget, sätter DNS-posten med
   `scripts/loopia_dns.py` och ställer `SITE_URL` rätt om det återstår.
4. **A. Search Console.** Lägg till snajp.se som domänegendom med kontot som ska äga Google-projektet.
   **S** sätter DNS-posten med skriptet.
5. **A. Google Cloud.** Skapa de två projekten, slå på Calendar API, fyll i samtyckesskärmen (namn,
   logotyp, supportadress, startsida, policy, villkor, godkända domäner), skapa två klienter per projekt
   (webben och backenden), och läs klassningen av de två behörigheterna. **S** lämnar alla värden att fylla
   i, logotypen i rätt mått, och lägger hemligheterna i Railway med skillen `api-key-setup`.
6. **A. Microsoft.** Skapa eller välj Snajps Entra-katalog, verifiera snajp.se där (**S** sätter
   DNS-posten), registrera de två apparna för flera organisationer med återanropen, och börja
   registreringen i Microsoft AI Cloud Partner Program med bolagets handlingar. **S** lämnar en checklista
   med exakt de uppgifter formulären frågar efter.
7. **S. Integritetspolicyn får ett avsnitt om kalenderkopplingen**, på svenska och engelska, i
   `app/integritetspolicy/IntegritetspolicySida.tsx`, med datumet uppdaterat i `lib/bolag.ts`: vilka
   uppgifter Snajp läser (när användaren är upptagen, aldrig ämnen eller deltagare i andra möten), vad
   Snajp skapar (mötet med tid, länk och deltagare), vad som lagras (krypterade nycklar, kontots adress,
   de möten Snajp själv skapat), att uppgifterna inte delas, inte säljs, inte används för annonser, inte
   skickas till en språkmodell och inte används för att träna modeller, hur länge de sparas, och hur
   användaren kopplar från och får uppgifterna raderade. Texten läses mot Googles policy för användardata
   och dess krav på begränsad användning när den skrivs. Leverantörerna förs in på de fem ställena i del F
   steg 2 i samma ändring.
8. **S. Startsidan säger vad kalenderkopplingen gör**, sanningsenligt och först när den finns, med länk
   till policyn i sidfoten. Texten "She never books a time without confirmation" på landningssidan
   (`lib/landningssidor.ts:216`) ses över mot vad del G faktiskt gör.

*Etapp 2, det som måste vara byggt innan filmen kan spelas in.*

9. **S. Kopplingsflödet mot testprojekten** (del F leverans F-a och F-b i sin minsta form): koppla, läsa
   upptagen tid, skapa ett möte med länk, koppla från. Ytan finns på engelska, eftersom samtyckesskärmen
   och appen ska visas på engelska i filmen.
10. **S. Upplysningen före samtycket.** Innan användaren skickas till Google eller Microsoft säger Snajp i
    klartext vad som kommer att läsas och skapas och varför, med länk till policyn.
11. **S. Kopplingen syns och går att ta bort** under Inställningar: vilket konto, vad Snajp får göra i
    klartext, och Koppla från, som raderar nycklarna och återkallar dem hos Google.
12. **S. Testlägets sju dagar hanteras.** I testprojektet slutar kopplingen gälla efter en vecka. Det är
    samma väg som när en kund återkallar åtkomsten (läget "behöver kopplas om" i del F steg 5), och den
    prövas alltså här.

*Etapp 3, underlaget.* Allt läggs i `docs/kalender/verifiering/`, så att nästa ansökan inte börjar om.

13. **S. Motiveringen per behörighet**, på engelska: vad funktionen gör för användaren, exakt vilka anrop
    som görs, och varför en snävare behörighet inte räcker.
14. **S. Filmens manus**, scen för scen: startsidan och inloggningen; Inställningar och Koppla kalender;
    upplysningen; samtyckesskärmen på engelska med adressfältet inzoomat så att klientens id syns;
    tillbaka i Snajp med kopplingen aktiv; Iris föreslår tider som undviker en upptagen tid, med
    kalendern bredvid; ett bokat möte dyker upp i kalendern med länk; Koppla från. Engelsk berättarröst
    eller textning. Bara påhittade data i en testarbetsyta, aldrig `development`, som speglar produktionen.
15. **A. Filmen spelas in och läggs upp olistad.** **S** kan förbereda testarbetsytan och gå igenom manuset
    i en lokal miljö innan inspelningen.
16. **S. Ansökans svar** i ett dokument: appens beskrivning, behörigheterna, motiveringarna, länkarna och
    filmens adress, färdiga att klistra in.
17. **S. En sida för kundens IT-administratör**, publik och som hjälpartikel: vad Snajp begär och varför,
    länken som låter en administratör hos Microsoft godkänna för hela organisationen, och hur en
    administratör i Google Workspace tillåter appen om organisationen spärrar okända appar.
18. **S. En logg över ansökan** i samma mapp: datum, granskarens frågor och svaren.

*Etapp 4, ansökan och driftsättning.*

19. **A. Skicka in till Google** när flödet fungerar i produktionens projekt och filmen visar just den
    klienten. **S** svarar på granskarens frågor i utkast som Anton skickar.
20. **A. Verifiera utgivaren hos Microsoft** när partnerkontot är godkänt: lägg till partner-id på
    produktionens app.
21. **S. Produktionen pekas om** till de granskade klienterna, och kopplingen slås på för kunder: Microsoft
    när utgivaren är verifierad, Google när granskningen är godkänd. Före det används Google bara med
    Snajps egna konton.

**Tidslinjen, som den ser ut utan fördröjningar.** Etapp 1 beror på Anton och på Microsofts prövning av
bolaget (några arbetsdagar enligt användares uppgifter, inte Microsofts egna). Etapp 2 är byggtid. Googles
granskning läggs därefter, upp till ungefär tio arbetsdagar. Microsoft kan alltså vara i drift före Google.
Jag ger ingen sammanlagd tid: den längsta posten är bolagsformen, och den är inte ett bygge.

**Tester.** Flödet mot en påhittad leverantör (del F). Ett test som fäller om policyns kalenderavsnitt
saknas på något av språken. Kontrollen i del J (spärren mot förbjudet innehåll) gäller också sidan för
IT-administratören.

**Klart när.** Ett nytt Google-konto utanför Snajp kopplar sin kalender utan varningsskärm, och
projektets status är granskad för de två behörigheterna. Samtyckesrutan hos Microsoft visar den
verifierade utgivaren, en användare i en testkatalog med standardinställningar kan samtycka själv, och
administratörens länk fungerar i en katalog där användarsamtycke är avstängt.

**Risker.**
- *Bolagsformen dröjer.* Då står både Microsoft och policyn still. Därför ligger den först.
- *Microsoft godtar inte en enskild firma utan vidare.* Inte utrett: det avgörs i partnerregistreringen,
  och ett tidigt försök ger svaret.
- *Google avslår filmen.* De vanligaste skälen enligt deras egna krav: klientens id syns inte, flödet är
  inte på engelska, eller en behörighet visas inte i bruk. Manuset är skrivet mot just de punkterna.
- *Google anser en behörighet för bred.* Därför de snävaste, och en färdig motivering.
- *En kunds organisation spärrar appen.* Därför sidan för IT-administratören.
- *En ändring efter godkännandet drar i gång en ny granskning.* Därför frysningen, och testprojektet.

### Del F. Kalenderkoppling mot Microsoft 365 och Google (M3)

**Mål.** En användare kopplar sin kalender. Iris ser när användaren är upptagen, och ett bokat möte skapas i
kalendern med Teams- eller Meet-länk och en inbjudan till prospektet.

**Kontrollerat mot leverantörerna i dag.**

- **Microsoft Graph:** en kalenderhändelse med Teams-länk skapas med `isOnlineMeeting: true` och
  `onlineMeetingProvider: "teamsForBusiness"` under den delegerade behörigheten `Calendars.ReadWrite`.
  Behörigheten kräver enligt referensen inte administratörens samtycke, men en kunds organisation kan ha
  stängt av användarnas eget samtycke, och då krävs administratören eller en verifierad utgivare. Upptagen
  tid läses med `getSchedule` (lägsta behörighet `Calendars.ReadBasic`). Personliga konton får inga
  Teams-länkar. `offline_access` behövs för förnyelse.
- **Google Calendar:** `events.insert` med `conferenceData.createRequest` och `conferenceDataVersion=1` ger
  en Meet-länk, asynkront (läget är först `pending`). Behörigheterna är känsliga och kräver Googles
  granskning. Snävast möjliga ska begäras: `calendar.events.owned` och `calendar.freebusy`.
- **Slack:** har inget gränssnitt för att boka ett möte eller en huddle, bara meddelanden (också
  schemalagda). Slack används alltså för notisen om mötet, inte för mötet.

**Läget i koden.** Det finns inget inloggningsflöde mot en leverantör med återanrop och lagrade nycklar:
allt som liknar det är terminalskript per miljö (`scripts/kvitto_oauth.py`). Alla kopplingar är per
arbetsyta, och ingen backendtabell har en användare. Krypteringen finns och går att återanvända
(`integrationer/hemligheter.py`, `INTEGRATION_NYCKEL`, roterbar). En användare tillhör en enda arbetsyta, och
adressen finns bara i `auth.users`.

**Antaganden (beslut 7 och 8).** Varje användares egen kalender. Mötesvärden är den användare som valts
under Iris inställningar, annars ägaren. Mötet är ett Teams- eller Meet-möte i kalendern, och formen följer
det som sagts i tråden.

**Steg.**

1. **Kontona, apparna och granskningen hos leverantörerna** är del F0. Den här delen bygger mot
   testprojekten därifrån, och går i drift för kunder när F0 etapp 4 är klar.
2. **Dataskyddet i samma ändring som koden:** `lib/bolag.ts` (`UNDERLEVERANTORER`), `docs/pub-avtal.md`
   Bilaga 3, `docs/pilotavtal.md` Bilaga 1, `docs/registerforteckning.md`, `docs/compliance/leverantorer.json`,
   och punkt 22 i `docs/JURIDIK_ATGARDER.md` (kanaler och kopplingar kunden slår på saknas i PUB-avtalet).
   Behandlingen är ny: upptagen tid och mötesposter i en användares kalender.
3. **Tabell** `kalenderkopplingar`: kund, användare, leverantör, kontots adress, behörigheter, krypterade
   nycklar (förnyelsenyckel, åtkomstnyckel, utgångstid), läge (`aktiv`, `behover_kopplas_om`,
   `frankopplad`), senaste fel. Unik per användare och leverantör. Första backendtabellen med en användare:
   radspärren är per kund, och koden prövar användaren.
4. **Flödet bor i backenden**, där krypteringen och jobben finns. Starten ger en adress hos leverantören med
   PKCE och ett signerat, tidsbegränsat tillstånd bundet till kund och användare. Leverantören skickar
   tillbaka till en väg i webben som kräver session och lämnar koden vidare till backenden, som byter den mot
   nycklar och krypterar dem. Klienthemligheten finns bara i backendens miljö. Vägarna får
   `Depends(testlage.sparr)`.
5. **Förnyelse** vid användning, med lås så att två jobb inte förnyar samtidigt. Microsoft byter
   förnyelsenyckeln vid varje förnyelse: den nya sparas i samma transaktion. Ett avvisat nyckelpar sätter
   läget `behover_kopplas_om` och ger användaren en notis.
6. **Ett gränssnitt för leverantören** i `snajp-support/app/kalender/`: upptagen tid i ett intervall, skapa
   möte, läs möte, flytta, ställ in. Tre genomföranden: Microsoft, Google och en påhittad för tester,
   `lokal_stack` och förhandsvisningen. Bara upptagen tid läses, aldrig ämnen eller deltagare i användarens
   andra möten, och inget ur kalendern skickas till en språkmodell: tiderna väljs av kod. Det är också vad
   integritetspolicyn lovar i del F0 steg 7.
7. **Inbjudan går genom sändkön.** Leverantören skickar inbjudan från användarens konto, utanför Snajps
   sändväg. För att den ändå ska stå bakom samma spärrar blir den en egen post i sändkön (slaget
   kalenderinbjudan) som schemaläggaren behandlar som ett utskick: testläget, autonomin, `send_guard`
   (Kontakta inte, avregistrering, begränsad behandling, kredittak, takt) och spegelmarkören prövas före
   anropet. En enda modul, `snajp-support/app/kalender/utskick.py`, får skapa, ändra eller ta bort en
   händelse med deltagare. Svaret i tråden ("inbjudan är skickad") går ut först när inbjudan lyckats, så att
   påståendet är sant. Utan koppling gäller kalenderfilen från del E.
8. **Ändringar i kalendern kommer tillbaka** genom att läsa av, inte genom leverantörens prenumerationer:
   var femtonde minut, och alltid före en åtgärd, läses de egna händelserna för aktiva möten (flyttad tid,
   borttagen händelse, och om prospektet tackat ja eller nej, som ger läget `accepterad`). Prenumerationer
   kräver förnyelse och en publik mottagare och väntar tills antalet möten kräver det.
9. **Frånkoppling** raderar nycklarna och återkallar dem hos Google. Microsoft har ingen återkallelse per
   nyckel för det här: användaren får veta var appens åtkomst tas bort. En användare som tas bort ur
   arbetsytan förlorar kopplingen i samma steg.
10. **Ytorna:** Inställningar, under kontot bredvid Notiser ("Gäller bara dig"): Kalender med koppla,
    läge och koppla från. Iris inställningar, sektionen om överlämning: vem som håller mötena, mötets längd,
    tider och förvald form. Låst i testläget med förklaring, som Kanaler. Tvåspråkigt, bild.
11. **Development speglar produktionen.** En riktig kalender kopplas aldrig där: flödet prövas med en
    testkund och ett testkonto hos leverantören, och spegelmarkören stoppar skapandet av händelser.

**Tre leveranser, Microsoft först** (Google när granskningen är klar):
F-a kopplingen och läsning av upptagen tid; F-b händelsen skapas efter att en människa godkänt utkastet;
F-c avläsningen av svar och flyttade tider. Ett personligt Microsoft-konto får ingen Teams-länk: formen
blir då telefon eller en fast länk ur arbetsytans inställningar, annars går det till en människa.

**Tester.** Flödet mot den påhittade leverantören (tillståndet går inte att återanvända, fel användare
nekas), förnyelsen med byte av nyckel under lås, att inget nyckelvärde loggas, spärrarna före inbjudan,
avläsningen med påhittade svar från leverantören. Ny invariant INV-MOTE-001, ett statiskt test: ingen
annan kod än `kalender/utskick.py` skapar en händelse med deltagare, och anrop mot Google utanför modulen
skickar inga utskick till deltagarna.

**Klart när.** Ett testkonto hos Microsoft är kopplat i en lokal miljö, ett bekräftat möte finns i
kalendern med länk, prospektets testadress har fått inbjudan, en spärrad mottagare har inte fått någon,
och en flytt i kalendern syns i Snajp inom en kvart.

### Del G. Iris bokar själv på nivån Till bokat möte (M4)

**Antons ord.** "om eskaleringen är satt till bokat möte är det dit agenten ska driva det och även lösa det
logistiska", och att systemet ska "automatiskt skicka en förfrågan om teamsmöte eller vad som tidigare
kommunicerats".

**Läget i koden.** Svarsutkast köas med `force_review=True` ovillkorligt (`svar.py:_skriv_svarsutkast`), så
ett svar i ett samtal granskas alltid oavsett nivå. Den andra agenten har låtit `meeting` skicka
uppföljningar men lämnat svaren hos människan (`autonomy.py`, kommentaren vid `MEETING_REQUIRES_HANDOFF`).
Schemaläggaren är avstängd i båda miljöerna (fynd 2). Sändfönstret är 8 till 16.

**Förutsättningar.** Del E och F i drift. `SEND_QUEUE_POLL_SECONDS` satt. Undantaget skrivet i `CLAUDE.md`
och `docs/BESLUT.md` med Antons ord (beslutet finns från 2026-12-04; regeltexten om att ett svar i ett
samtal alltid granskas ska ändras i samma commit som koden).

**Två etapper, så att varje går att mäta för sig.**

*G1. Logistiken.* På nivån `meeting`, med kopplad kalender hos mötesvärden:
1. `_skriv_svarsutkast` får en uttrycklig lista över utkastslag som får gå utan granskning på nivån
   `meeting`: ett svar med två eller tre lediga tider, bekräftelsen tillsammans med inbjudan, svaret vid en
   ombokning, och bekräftelsen av en avbokning. Allt annat behåller `force_review`. Prövningen läggs i en
   egen funktion bredvid `allowed_action` i `autonomy.py`, så att regeln fortfarande bor på ett ställe.
2. Texten i de fyra slagen skrivs till största delen av koden: datum, tider och länkar sätts in ur
   platshållare. Modellen får skriva högst en inledande mening, som går genom de vanliga grindarna och
   fälls om den själv innehåller en tid eller ett datum.
3. Tiderna tas ur kalendern: första lediga i prospektets fönster, eller två till tre lediga tider inom
   arbetsytans mötestider de närmaste dagarna. Aldrig tidigare än nästa arbetsdag.
4. Formen följer tråden (det klassningen läst ut i del E), annars arbetsytans förval. Teams och Meet kräver
   kopplingen, telefon och besök gör det inte.
5. Går alltid till en människa: ett svar som också bär en fråga, en invändning eller pris (klassningens
   fält för det finns redan), extra deltagare, avtal eller juridik, en tid som kodens prövningar inte
   godtar, en tid utanför mötestiderna, fler än tre automatiska mejl i samma tråd utan att en människa sett
   den, och allt som stoppar utskick i dag. Då blir det ett utkast och en notis.
6. Bakom en brytare per arbetsyta, först bara Snajps egen, och först när evalgränsen i del E steg 14 är
   nådd.
7. Utan kopplad kalender faller nivån tillbaka på utkast, och inställningen säger det rakt ut i stället för
   dagens "Svar i ett samtal väntar fortfarande på dig".
8. Varje automatisk åtgärd syns i tråden som en händelse, och i körningens översikt (den andra agentens
   del) som bokade möten.
9. Påståenden om gjorda handlingar ("jag har skickat en inbjudan") är i dag flaggade för att en människa ska
   intyga dem (`konversation.py:176-209`). När systemet själv skapat händelsen prövas påståendet mot
   mötesposten i stället.

*G2. Att driva dit.* Svar på frågor och invändningar skickas också själv, med ett mötesförslag. Det är en
större ändring av vad som går ut utan människa, och den föreslås först när G1 gått en period och evalsviten
för svar visar att faktagrinden håller (beslut 9).

**Mätning.** Evalsviten från del E, plus en provperiod på en testkund där varje automatiskt mejl läses i
efterhand. PR-mallens AI-fråga besvaras med siffrorna.

**Klart när.** En testkund på nivån Till bokat möte i en lokal miljö med påhittad kalender: ett positivt
svar med ett fönster ger en bekräftelse och en händelse i kalendern utan att någon rört något, och samma
svar från en adress med Kontakta inte ger ingenting.

**Risk.** Ett mejl i användarens namn till fel person. Stängs av spärrarna i del F steg 7, taket per tråd,
och att nivån är kundens eget val som går att sänka.

### Del H. Kalendervyn (M2)

**Mål.** En vy där möten, uppgifter med tid, återkomdatum och ringlistans nästa samtal står på samma
tidslinje.

**Läget i koden.** Astryx 0.7.17 har bara en datumväljare (`Calendar`, månad, högst två månader). Vecka och
agenda finns i en förhandsutgåva som inte används; `docs/BESLUT.md` säger både att förhandsutgåvor får
användas som utgångspunkt och att frågan om dem i drift är öppen. Menyposten kan i dag grindas på en produkt
eller ett tillägg, inte på "det ena eller det andra" (`lib/crm/navigering.ts:narbar`).

**Antaganden (beslut 10).** Kalender står under Kunder bredvid Uppgifter, och syns för den som har Leads
eller tillägget Snajp CRM: mötena kommer ur Leads, och en Leads-kund utan tillägget ska kunna se sina möten.

**Steg.**

1. En läsande väg i backenden som för ett intervall lämnar poster med typ, start, slut, rubrik och länk:
   möten (`lead_moten`), uppgifter i CRM med förfallotid och Iris uppgifter, återkomdatum på trådar och
   samtal, och ringlistans återkomster. Inget nytt lagras. Webbplatsbedömningen följer aldrig med, och
   källorna grindas på vad arbetsytan har.
2. Checklistan för en ny vy: `lib/crm/navigering.ts` (posten, och `narbar` lär sig "produkt eller tillägg"),
   `OBJEKT` i `components/crm/app/kit.tsx`, `app/(app)/dashboard/kalender/page.tsx`, `CrmVy` i
   `components/crm/app/CrmRam.tsx`, `KANDA_VYER` i `lib/crm/forhandsvisning.ts`, vyväxeln och svarskedjan i
   `app/forhandsvisning/crm/Forhandsvisning.tsx` med ett nytt `svar/kalender.ts`, `CRM_SIDOR` och en
   hjälpartikel, `lib/crm/omdirigering.ts` om en gammal adress finns, och listan över rullande behållare i
   `components/crm/app/crm.css`.
3. Vyn byggs med verktygslådans delar i två lägen först: Lista (dag för dag, förval på telefon) och Månad.
   Vecka med tidsaxel är steg två. Ett klick på en post öppnar den befintliga panelen (tråden, leadet,
   uppgiften) med dagens adressparametrar.
4. Översikten: de närmaste mötena som en ny sorts rad i den befintliga panelen Väntar på dig
   (`OversiktVy.tsx`, typen `Vantar`), också för den som har tillägget, där talet i dag saknas.
5. Bilder: Lista och Månad, bred och telefon, ljust och mörkt, tomt läge.

**Klart när.** Förhandsvisningen visar en vecka med möte, uppgift och återkomdatum, och varje post leder
till rätt panel.

### Del I. Sviten: lead blir kund, bolaget som helsida, mejl och möten på bolaget

**Läget i koden.** Bolaget öppnas som en panel med `?bolag=<id>` och har flikarna Översikt, Personer,
Historik, Filer och Källa; det finns ingen helsida. `crm_bolag.prospect_id` finns men skrivs inte. Ingen
funktion gör ett lead till ett bolag (`crm/kundlista.py:19-20` kallar det ett beslut som återstår). Bolag
och affär går att skapa i kod (`crm/synk.skapa`, `crm/objekt.skapa`). Trådkomponenten vet inget om Iris och
går att återanvända (`components/crm/app/Tradvy.tsx`). Det finns ingen väg som ger ett bolags trådar.
Webhooks byggs ur objekt och typ, så en möteshändelse måste läggas till för hand (`crm/webhooks.py:54-57`).

**Antaganden (beslut 11 och 12).** Ett bekräftat möte gör leadet till ett bolag med en affär i steget Möte
bokat, för arbetsytor med tillägget. Av Twenty-delarna tas mejltråden på bolaget och bolaget som helsida in
nu. Arbetsflöden och egna dashboards väntar.

**Steg.**

1. **Lead blir bolag** i en funktion i `snajp-support/app/crm/` som anropas när ett möte bekräftas (del E
   steg 10): bolaget hittas på organisationsnummer eller domän, annars skapas det med `synk.skapa` och källan
   Iris; `prospect_id` sätts; kontakten och den som svarade blir personer med källa; en affär skapas i steget
   Möte bokat om bolaget saknar en öppen; mötet knyts till bolag och affär. Funktionen går att köra om utan
   dubbletter. Registrets personer och nummer följer aldrig med (Leads-regel 1), och inte
   webbplatsbedömningen.
2. **Synk och webhook:** bytet till Möte anropar `crm_synk.synka_prospekt` också när systemet gör det (felet
   i fynd 5), och `meeting.booked` läggs till bland webhookhändelserna, med fältnamn och utan personuppgifter
   som de andra.
3. **Bolagets trådar:** en väg som lämnar bolagets Iris-trådar (matchade som tidslinjen gör) och
   supportärenden (genom personernas adresser), med ämne, senaste tid och läge.
4. **Bolaget som helsida:** `app/(app)/dashboard/bolag/[id]/page.tsx` med flikarna Översikt, Personer,
   Affärer, Möten, Mejl, Historik, Filer och Källa. Flikarnas innehåll är panelens befintliga delar, och
   panelen får "Öppna som sida". Mejl listar trådarna från steg 3 och visar en tråd med den befintliga
   trådkomponenten, läsande: svaret skrivs i Konversationer eller Ärenden, dit en länk leder. Möten listar
   bolagets möten. Sidan grindas på tillägget som de andra.
5. **Översikten:** "senast hos kunderna" i de paneler som finns (med tillägget), de närmaste mötena från
   del H steg 4.
6. Hjälpartiklar, `CRM_SIDOR`, förhandsvisning, bilder.

**Utanför.** De två uppgiftstabellerna slås inte ihop: Översikten och kalendern läser redan båda.

**Klart när.** Förhandsvisningen visar ett bolag som helsida med en tråd under Mejl och ett möte under
Möten, och ett bekräftat möte i `lokal_stack` har gett ett bolag, en person och en affär, en gång.

### Del J. Hjälpagenten: lägesbilden och funktionsgrafen (H1)

**Antons ord.** Hjälpagenten "ska kunna se allt som kunden ser, vilken sida den befinner sig på, se och
förstå exakt vad allting gör", och uppdelningen "låter rimligt".

**Läget i koden.** Rutan skickar sidans sökväg, och servern gör om den till gränssnitt och sidnamn ur en
fast tabell (`lib/snajp/hjalp.ts:renSida`, `tenants/snajp_hjalp.py:plats`). Söksträngen klipps bort.
Paket, tillägg, roll och testläge når inte agenten. INV-HJALP-001 fäller ordet `arbetsyta` i `hjalp.ts` och
i rutterna, och varje användning av kundens nyckel i rutterna. Ett nytt fält i chatten måste in på tre
ställen i `api/chat.py` (rad 135, 319 och 655), annars försvinner det i drift men inte lokalt. Registren i
`lib/crm/navigering.ts` och `installningar.ts` går inte att läsa från ett skript, eftersom de importerar
ikoner och komponenter. `npm test` körs inte i CI. Artiklarna i hjälpen innehåller redan adresser
(`/dashboard/...` och det publika `/api/crm/v1`), och paketfilen innehåller belopp, som kunskapsbasen
förbjuder.

**J1. Lägesbilden ur sessionen.**

1. Klienten (`components/snajp/SupportChat.tsx:727-734`, och felrapportkortet i `HjalpRuta.tsx`) skickar
   söksträngen bredvid sökvägen.
2. Servern (`lib/snajp/hjalp.ts`) bygger fältet `lage`. Ur söksträngen behålls bara parametrar med värden
   ur en fast mängd (`flik`, `vy`, `status`, `steg`, `lager`, `lista`, `niva`, `urval`), prövade mot
   uppräkningar. Parametrar som bär ett id (`lead`, `bolag`, `trad`, `arende` och de andra) blir bara
   uppgiften att en panel av den sorten är öppen. Ur sessionen läggs paket, tillägg, roll (ägare, medlem,
   läsare, plattformsadmin), om kontot är i testläge, vyn (kund, demo, besök) och språk. Inget namn, ingen
   adress, inget id. Ordet `arbetsyta` används inte i koden.
3. Backenden: `ChatRequest` (`api/schemas.py`) får `lage` som en sträng modell med uppräkningar och
   okända fält förbjudna. Fältet klassas som bara-inloggat i `lib/snajp/anonymChatt.ts` (INV-SEC-010 fäller
   annars), och förs genom alla tre ställena i `chat.py`.
4. `snajp_hjalp.py` får en funktion som gör lägesbilden till rader ur fasta tabeller ("Paket: Leads.
   Tillägg: inga. Roll: läsare, kan se men inte ändra. Testläge: inget skickas och inga kopplingar görs."),
   och blocket blir källa för faktagrinden på samma sätt som sifferblocket
   (`agent/arbetsyta_siffror.py`, `support_agent.py:2358-2359`), så att agenten får säga det.
5. Samma lägesbild följer med felrapporten (`rapportkropp`), som den kodande agenten sedan utgår från.

**J2. Funktionsgrafen.**

6. Registren delas så att de går att läsa: de rena uppgifterna (nyckel, namn, kategori, produkt, tillägg,
   roll) flyttas till en fil utan ikoner och komponenter, som `navigering.ts` och `installningar.ts` läser
   och klär på. Inget beteende ändras, och `lib/crm/*.test.ts` håller det.
7. Ett skript skriver `funktionsgraf.json` ur en vitlista av källor: vyerna, inställningarnas sektioner,
   felkoderna (`lib/crm/felkoder.ts`), omdirigeringarna, tilläggen (`lib/addons.ts`), paketens namn och
   innehåll utan belopp, och testlägets koder. Varje nod har namnet kunden ser, var den finns, vad den
   kräver, vem som ser den och vilka koder den kan ge. Filen checkas in.
8. Ett test i `npm test` bygger grafen i minnet och fäller när filen avviker (mönstret från
   `scripts/crm_openapi.py --kontroll`).
9. Python läser filen. Varje nod för kunder ska ha en artikel och varje artikel en nod, åt båda hållen
   (mönstret från `CRM_SIDOR`). Skelettet (finns på, kräver, låst för, ger koden) skrivs ur grafen, och
   beskrivningen av vad saken gör skrivs av en agent och granskas, som dagens 23 artiklar. `CRM_SIDOR`
   genereras ur samma fil i stället för att skrivas för hand.
10. Plattformsadminens sidor behåller sina namn (testet kräver dem) men deras artiklar märks och lämnas bara
    när lägesbilden säger plattformsadmin.
11. **Spärren, som ny invariant INV-HJALP-003:** ett test läser varje artikel i hjälpens tre källor och
    fäller på källsökvägar och filändelser, interna ändpunkter (allt under `/api/` utom det publika
    `/api/crm/v1`), namn på miljövariabler, tabellnamn och migrationsnummer, invarianternas id, ord ur
    webbplatsbedömningen, belopp, och kundnamn ur en lista. En träff rättas i källan. Ett undantag läggs
    aldrig in för att komma förbi.
12. **Inaktuella beskrivningar:** varje artikel sparar ett kontrolltal över sin nod i grafen. Ändras noden
    faller ett test tills artikeln lästs om och talet uppdaterats. Det fångar ett ändrat flöde som inte bytt
    namn, vilket dagens etikettest inte gör.
13. `scripts/hjalp_sokprov.py` får frågor för de nya artiklarna.
14. Hjälpens kund och nyckel i `main` är obekräftade (handoffen avsnitt 9). Utan dem svarar rutan 503, och
    då når inget av det här kunden: stäms av med Anton först.

**Tester.** Lägesbilden: ett id eller en sökväg når aldrig prompten, ett okänt värde tappas, den anonyma
vägen kan inte sätta fältet, `lib/snajp/hjalp.test.ts` (jämför hela kroppen) uppdateras. INV-HJALP-001 och
002 ska vara gröna utan ändring.

**Klart när.** En läsare som står på Kampanjer och frågar varför knappen är grå får svaret att rollen är
läsare, och en fråga om en vy hittar vyns artikel i sökprovet. Spärren fäller en artikel där en källsökväg
planterats.

### Del K. Hjälpagenten: tal ur kundens egna data (H2)

**Varför en egen del.** Testlägets "nio körningar kvar i dag" och en körnings utfall kan inte läsas utan
kundens nyckel: webbens databasroll saknar rätt till tabellerna, och radspärren kräver kunden. `CLAUDE.md`
regel 1 under Hjälprutan (aldrig kundens nyckel i hjälpen) står kvar enligt punkt 7.

**Förslag som håller regeln ordagrant.** Hjälpens vägar rör aldrig kundens nyckel. I stället hämtar
klienten en lägesbild på kundens egen väg, och den bär en signatur som bara backenden kan göra:

1. En väg utanför `hjalp/`, under kundens nyckel som alla andra kundvägar, lämnar en lägesbild med enbart
   tal, lägen och koder: kvar av dagens körningar, senaste körningens läge, x av y och stoppkod, antal
   utkast som väntar, antal kopplingar och deras felkod, antal artiklar i kunskapsbasen. Backenden signerar
   den med tid och användare.
2. Rutan skickar den signerade lägesbilden med frågan. Hjälpens väg lämnar den vidare orörd.
3. Backenden, på hjälpens sida, prövar signaturen, åldern (fem minuter) och att användaren är densamma, och
   använder talen som källa för faktagrinden. En lägesbild som inte går igenom kastas tyst.
4. Ny invariant INV-HJALP-004: lägesbildens form innehåller bara uppräkningar, heltal och tider. Ett
   textfält fäller testet.

Hjälpens nyckel når då aldrig kundens data, och kundens nyckel når aldrig plattformsärendena. Det som korsar
gränsen är ett signerat, formbundet sammandrag. Hjälpens gemensamma kund lagrar sammandragen i sina spår:
det är ett beslut om vad som lagras (beslut 13), och en rad i registerförteckningen.

**Byggs** när J gått en tid och en fråga visar att talen behövs.

### Del L. Den kodande agenten med granskare och egen deploy

**Antons ord.** "en egen branch och deploy med ändringen byggs enbart mot kundens inlogg och mergas
automatiskt UTAN människa, efter review av en agent som sett verifierat ändringen med sina ögon". Och
tidigare: "en egen deploy av detta som blir synligt för endast den inloggade kunden för feedback, som
antingen eskaleras eller går vidare i ett nytt försök."

**Läget.** Felrapporter finns som ärenden (`plattformsarenden`, migration 156) med lägena mottagen,
undersöks, rättning pågår, redo att testa, kund godkänd, i development, i main, behöver mer och stängd, och
ett fält för testversionens adress. Det finns inga fält för gren, ändringsbegäran eller varv. Systemet
skapar också egna ärenden (felrapporter ur koden, synken, demoförfrågningar, testläget). Skripten som den
äldre planen nämner finns inte (`felrapport_agent.py`, `railway_forhandsmiljo.py`), inte heller
`SPEGEL_ARBETSYTOR` eller en flagga per kund. Det som finns: `scripts/railway_crm_miljo.py` (en miljö som
bygger en gren utan databas), `scripts/lokal_stack.py`, förhandsvisningarna som svarar på alla anrop i
webbläsaren, bildskripten `scripts/shoot.mjs` och `shoot.py`, och markören `envags` som stänger av utskick,
inkorg och autopilot. `scripts/pr_granskning.py` undantar inloggningar som slutar på `[bot]`. Anthropic står
inte som underbiträde för kunddata.

**Principen som bär säkerheten.** Två agenter gör det som kräver omdöme: skriver ändringen och granskar den.
Allt som kräver behörighet görs av vanlig kod utan modell (dirigenten): startar agenterna, läser deras
utslag i ett fast format, prövar vilka filer som rörts, bygger kundens miljö, slår ihop. Ingen agent har en
hemlighet som når produktionen eller en annan kunds data, och ingen agents ord räcker för att släppa något:
dirigenten kräver granskarens ja, gröna kontroller och att ändringen håller sig inom en vitlista av filer.

**Flödet.**

```
Kunden anmäler i hjälprutan (kundens klick skapar ärendet, som i dag)
  ▼
Dirigenten: bara ärenden som en kund skapat, inte systemets egna. Brytare, tak per kund och dygn,
och en lista över det som alltid eskaleras (säkerhet, betalning, data, en annan kund).
  ▼
Underlaget: ett modellsteg utan verktyg (Vertex i EU) skriver sida, lägesbild, steg, väntat och
faktiskt. Därefter söker vanlig kod efter adresser, nummer och namn. Träff → eskalering.
  ▼
Kodande agent (molnsession): egen gren från development, ändring, test, bilder ur förhandsvisningen,
en ändringsbegäran mot development
  ▼
Grinden (vanlig kod, i CI utan hemligheter): tillåtna filer, förbjudna konstruktioner, storlek,
gröna kontroller, inget av kundens ord i ändringen
  │ faller → eskalering
  ▼
Granskande agent (egen molnsession, kan inte skriva): läser diffen, kör testerna, tar egna bilder
bred och telefon före och efter, och lämnar ett utslag i fast form
  │ underkänt → tillbaka till den kodande agenten, högst två varv, sedan eskalering
  ▼
Förhandsvisningen läggs ut för den kund som anmälde, och bara den
  ▼
Automatisk merge till development, utan människa
  ▼
Kundens återkoppling i samma hjälpruta
  ├─ det löste det → ärendet klart i development; i den vanliga appen efter nästa release
  ├─ inte riktigt → nytt varv ovanpå det som ligger, högst tre, sedan eskalering
  ├─ det blev sämre → en ändringsbegäran som återställer går samma väg
  └─ inget svar på sju dagar → förhandsvisningen rivs, ärendet stängs med besked
```

**Tre preciseringar av förra planens bild (beslut 14 till 16).**

- **Ordningen följer Antons ord:** granskarens ja, sedan mergen, sedan kundens återkoppling. Ett nej från
  kunden rättas då ovanpå något som redan ligger i `development`, eller återställs. Det är godtagbart
  eftersom kunderna kör `main`: det som slås ihop når dem först vid nästa release. Jag har övervägt att
  vänta med mergen till kundens ja. Det ger renare historik men längre livslängd på grenarna, och det är
  inte vad Anton beskrev. Frågan står som beslut 14.
- **Den automatiska mergen går till `development`.** `main` kräver en godkännande granskning och följer
  med nästa release, som är Antons handgrepp. En automatisk väg till `main` kräver att han själv tar bort
  sitt grenskydd, och jag avråder tills flödet gått ett antal ärenden. Kunden får därför ett ärligt besked
  i rutan: rättningen syns i förhandsvisningen nu, och i den vanliga appen efter nästa uppdatering.
- **Kundens text når agenten genom ett filter, inte ordagrant.** Ingen människa godkänner underlaget, som
  Anton bestämt. Men steget som gör om kundens text till ett strukturerat underlag behålls, utan verktyg
  och utan människa, av två skäl: det tar bort det mesta av möjligheten att styra agenten med text, och
  Anthropic ser då aldrig kundens namn eller data, vilket förenklar dataskyddet.

**Förhandsvisningen som bara kunden ser: fyra vägar, och den jag valt.**

| Väg | Kunden ser sina data | Risk | Bedömning |
|---|---|---|---|
| Flagga per kund i den vanliga miljön | Ja | Oprövad kod körs i produktionen med dess hemligheter, och måste in i `main` först | Nej. Avvisad redan i den äldre planen |
| Railways miljö per ändringsbegäran, ur `development` | Allas | Ärver hemligheterna och spegeln med alla kunders data | Nej |
| Egen miljö per ärende med ett utdrag av bara den kundens rader | Ja, en kopia | Ny utdragskod mot produktionen, en kopia av kunddata, en vitlista som kan brista, kostnad | Senare, när ändringar i backenden ska med |
| **Bara webben byggs, utan backend och utan hemligheter. Kundens data läses av den vanliga appen och lämnas till förhandsvisningen i kundens egen webbläsare** | Ja, de riktiga | Fungerar bara för ändringar i gränssnittet | **Vald för första versionen** |

Så fungerar den valda vägen. Förhandsvisningarna under `app/forhandsvisning/` byter redan ut alla anrop
mot påhittade svar i webbläsaren (`lib/crm/forhandsvisning.ts`). Grenens webbdel byggs i en egen miljö hos
Railway utan en enda hemlighet och utan backend (mönstret i `scripts/railway_crm_miljo.py`). Den visas i
en avgränsad ram inne i den vanliga appen, för den inloggade kund som äger ärendet. När förhandsvisningen
ber om data frågar den ramen runt sig, och den vanliga appen, som har kundens session, gör läsningen och
lämnar svaret. Bara läsningar släpps igenom, och en skrivning svarar "sparas inte i förhandsvisningen".
Den oprövade koden får alltså aldrig en nyckel, når aldrig en backend, och ser bara det kunden själv redan
får se, med webbplatsbedömningen grindad som vanligt. En betrodd mellanserver, vars inställning kommer från
`main` och inte från agentens gren, sätter innehållsreglerna så att koden inte kan skicka något vidare, och
ramen hindrar att sidan navigerar bort. Regeln om ingen ny flik hålls också.

Följden är att första versionen bara tar ändringar i gränssnittet. Fel som kräver en ändring i backenden
eskaleras till en människa tills vägen med egen miljö och utdrag är byggd.

**Steg.**

- **L0. Beslut och konton (Anton).** Publikt eller privat repo. Om bara det tvättade underlaget får nå
  Anthropic, eller om Anthropic tas in som underbiträde. En app på GitHub för dirigenten, rutinerna och
  molnmiljön hos Claude. Kostnaden hos Railway. Vem som får larmet vid eskalering.
- **L1. Stäng hemligheterna i CI innan en agent får skrivrätt.** Den som kan pusha en gren kan i dag få ut
  hemligheter: jobbet `granska` i `.github/workflows/migrera.yml` (rad 143 och framåt) körs vid varje
  ändringsbegäran mot `main` från en gren i repot, och kör då skript ur ändringens egen kod med
  `SCHEMA_LASNYCKEL` och, i reservvägen, produktionsdatabasens lösenord och `ENV_DEPLOY`. Villkoret snävas
  till ändringar från `development` av en känd författare, eller läggs bakom en skyddad miljö på GitHub.
  Varje arbetsflöde gås igenom med samma fråga: kan kod ur en agents gren köras med en hemlighet?
  `.github/` ägs av Anton, så ändringen är hans att godkänna.
- **L2. Skydda `development`.** Grenen har inget skydd och deployar sig själv mot spegeln av produktionen.
  En regelsamling krävs innan en agent får skrivrätt: ändringsbegäran krävs, kontrollerna Verify, grinden
  och granskningen krävs (granskningen med dirigentens app som enda godkända källa), ingen framtvingad
  push och ingen borttagning. Hur Anton och Sebbe fortsätter pusha direkt (undantag per roll) kontrolleras
  mot GitHub när steget görs: repot ägs av ett användarkonto, och där går appar inte att undanta.
- **L3. Grinden.** `scripts/ka_grind.py` i ett eget arbetsflöde utan hemligheter, som obligatorisk
  kontroll för grenar med agentens prefix. Tillåtna filer i första versionen: `components/`, `app/` utom
  `app/api/`, `lib/crm/` utom serverdelar, förhandsvisningens svar och översättningstexter. Alltid
  spärrat: `.github/`, `CODEOWNERS`, `db/`, `lib/auth*`, `proxy.ts`, `scripts/`, `snajp-support/`,
  beroendefilerna, `next.config*`, invarianterna, `waivers.yml` och projektreglerna. Förbjudet i ändringen:
  läsning av miljövariabler, serveråtgärder, import av databas-, inloggnings- eller servermoduler, absoluta
  adresser och nya värdar, `eval` och dynamisk import. Tak på ändringens storlek. Ändringen, commitraderna
  och texten prövas mot ärendets råa text så att inget av kundens ord hamnar på GitHub. Granskarens
  godkännande gäller en bestämd version: en ny push gör det ogiltigt. `npm test` läggs i `verify.yml`
  (CI kör i dag Node 20, och testerna behöver en nyare), och `scripts/pr_granskning.py` slutar undanta
  agentens identitet (rad 48 till 55).
- **L4. Ärendet som tillståndsmaskin.** Ny tabell `ka_varv` (ärende, varv, läge, gren, ändringsbegäran,
  version, grindens och granskarens utslag, bilder, förhandsvisningens adress, kostnad).
  `plattformsarenden` får en källa (kund eller system) så att systemets egna ärenden aldrig tas. Kundens
  läge härleds ur varven och visas i de steg som redan finns i hjälprutan, kvar efter omladdning. Adminens
  lista (`components/crm/app/admin/Felrapportlistor.tsx`) visar spåret och har en knapp som stoppar ärendet.
- **L5. Underlaget.** Modellsteget utan verktyg med kundens text kapslad som opålitlig, fält med längdtak,
  och sidan ur den fasta tabellen. Kodens kontroll efteråt söker mejladresser, telefonnummer, person- och
  organisationsnummer, adresser med parametrar, och kundens egna bolags- och personnamn. Bilder som kunden
  bifogat följer aldrig med. Prov: femtio påhittade rapporter med personuppgifter och försök att styra
  agenten, noll läckor.
- **L6. Den kodande agenten.** En rutin i Claude Code i molnet som startas med ett anrop och underlaget som
  text. Molnmiljön har inga hemligheter, nätåtkomst bara till GitHub och paketregistren, och ett
  uppstartsskript som installerar beroenden, Playwright och typsnitten. Rutinens fasta uppdrag: arbeta från
  `development`, följ projektreglerna, verifiera mot förhandsvisningen, öppna en ändringsbegäran som bara
  bär ärendenumret och en teknisk sammanfattning. Kodgrafen som agenten navigerar efter (filer, anrop,
  ändpunkter) genereras ur repot och ligger i repot, aldrig i hjälpens kunskapsbas. Funktionen är i
  förhandsläge hos Anthropic: anropets form, gränserna (högst 30 starter i timmen per rutin) och vad
  sessionen får pusha kontrolleras mot dokumentationen när steget byggs. Som härdning kan agenten arbeta i
  en egen kopia av repot och öppna ändringsbegäran därifrån: en sådan får aldrig hemligheter i CI.
- **L7. Granskaren.** En andra rutin med bara läsrätt. Den får diffen och kontrollernas utfall, aldrig
  kundens text, underlaget eller kundens data. Den bygger webben före och efter, tar bilder av de berörda
  vyerna i förhandsvisningen på 1440 och 390 (`scripts/shoot.mjs`), kontrollerar att konsolen är felfri och
  att inget spiller över i sidled på telefon, och läser bilderna. Utslaget har fast form och hänvisar till
  varje bild. Dirigenten lägger bilderna i Snajps lagring, inte på GitHub, och sätter granskningens status
  bara om bilderna finns och täcker de vyer ändringen rör (en fast tabell från komponent till vy).
- **L8. Förhandsvisningen för kunden.** Miljön utan hemligheter, mellanservern med innehållsreglerna,
  ramen i den vanliga appen och läsningen genom den, enligt den valda vägen ovan. Prov: en annan kund
  nekas, ett försök att skicka data vidare stoppas, miljön har inga variabler utöver en vitlista. Miljön
  rivs efter kundens svar eller efter sju dagar.
- **L9. Dirigenten.** Ett jobb i backenden som driver ärendet mellan lägena, läser GitHub med några
  minuters mellanrum, slår på den automatiska mergen, tar emot kundens svar, öppnar en återställning när
  kunden säger att det blev sämre, och eskalerar med hela spåret till plattformsadmin (listan Felrapporter
  och ett prioriterat mejl utan kundtext). Varvtaken, kostnadstaket och brytaren avgörs här, av kod.
- **L10. Provet.** Först för hand från adminytan och utan merge. Sedan i skuggläge: fem ärenden där det som
  skulle ha slagits ihop bara loggas. Därefter på, för en miljö i taget. Mät byggtid, kostnad och hur ofta
  grinden och granskaren stoppar.
- **L11. Reglerna.** `CLAUDE.md` (Hjälprutan punkt 4 till 7) och `docs/BESLUT.md` får det som faktiskt
  byggdes: ordningen, första versionens omfattning, vart mergen går och vad som alltid eskaleras.

**Vem som har vad.**

| Var | Har | Har inte |
|---|---|---|
| Dirigenten (backenden) | Nyckeln som startar rutinerna, appen på GitHub (kontroller, status, ändringsbegäran), nyckeln för förhandsmiljöer hos Railway | |
| Den kodande sessionen | Rätt att skriva sin egen gren och öppna en ändringsbegäran | `.env.deploy`, Railway, databas, rätt att ändra arbetsflöden |
| Granskarens session | Läsrätt | Rätt att sätta status |
| Förhandsvisningens build | Ingenting hemligt | Allt annat |

**Dataskydd.** Antingen når bara det tvättade underlaget Anthropic (då behövs ett beslut om att det inte är
kunddata), eller så tas Anthropic in som underbiträde på de fem ställena i del F steg 2. I dag står
Anthropic som godkänd för annat än kunddata (`docs/compliance/leverantorer.json`).

**Det publika repot.** Allt agenten skriver i en gren, en ändringsbegäran eller en CI-logg kan läsas av
vem som helst. Därför bara ärendenummer och teknisk text, och inga bilder på GitHub. Skyddet får inte vila
på att grindens regler är hemliga: de ligger i samma repo.

**Klart när.** Tio påhittade ärenden har gått från anmälan till ihopslagen ändring utan en människa. Fyra
elaka ändringsförsök har fällts av grinden (rör inloggningen, lägger till en främmande värd, ett nytt
beroende, bär ärendets text). En medvetet trasig ändring har underkänts av granskaren. En annan kund har
nekats i förhandsvisningen.

---

## 5. Besluten Anton behöver fatta

Planen antar förslaget på varje rad tills han säger annat. Frågorna ställs i klartext.

| # | Del | Fråga | Mitt förslag |
|---|---|---|---|
| 1 | A | Ska den som svarar bli en andra person, och ska Iris svara den personen? Ska en avregistrering spärra båda adresserna? | Ja på alla tre |
| 2 | C | Vilka mejl om kundens konto ska alltid till en människa, ska de få utkast, och vem får notisen? | Faktura, påminnelse, förfallodag, provperiod, uppsägning, misslyckad dragning, inkasso. Inget utkast. Kunden och Snajp |
| 3 | D | Ska mejlsvar följa kundens språk som chatten, och ska tillägget Engelsk agent betyda något? | Ja. Tillägget är en prisfråga och styr ingenting tills du sagt annat |
| 4 | E | Ett positivt svar utan bestämd tid: får det stå kvar som Svarat med en rad om att ett möte bokas? | Ja |
| 5 | E | Leads som redan står som Möte utan tid: märkas "tid saknas", och fyllas i om utläsningen är säker? | Ja, efter en torrkörning du får se |
| 6 | E, B | Vem hos kunden får veta om ett positivt svar och ett bokat möte? | Varje användare efter sin notisinställning, och Snajp som i dag |
| 7 | F | Vems kalender, och vem håller mötet när arbetsytan har flera användare? | Varje användares egen. Mötesvärden väljs under Iris inställningar, annars ägaren |
| 8 | F0 | Enskild firma eller AB, och vilka är organisationsnummer, postadress och dataskyddsadress? | Ditt beslut. Det är den längsta ledtiden i F0 och står redan öppet i `docs/JURIDIK_ATGARDER.md` punkt 5 |
| 8b | F0 | Vilket konto ska äga Google-projekten och Snajps katalog hos Microsoft, och finns en läst brevlåda på snajp.se för kontaktpersonen? | Ett konto på snajp.se, inte en privat adress |
| 8c | F0 | Ska produktionens app ligga på en egen adress under snajp.se (krävs för återanropen)? | Ja |
| 8d | F0 | Startar du etapp 1 nu: kontona, domänen och Microsofts partnerregistrering? | Ja. Ansökan till Google skickas när flödet finns att filma |
| 9 | G | Gäller automatiken på nivån Till bokat möte bara logistiken, eller också svar på frågor och invändningar? | Logistiken först (G1), resten efter mätning (G2) |
| 10 | H | Ska Kalender synas för den som har Leads eller Snajp CRM, eller bara med tillägget? | Leads eller Snajp CRM |
| 11 | I | Ska ett bokat möte göra leadet till ett bolag med en affär? | Ja, för arbetsytor med tillägget |
| 12 | I | Vilka Twenty-delar utöver möten och kalender ska in nu? | Mejltråden på bolaget och bolaget som helsida |
| 13 | K | Får hjälpens gemensamma kund lagra tal om en kunds körningar och lägen? | Ja, bara tal, lägen och koder |
| 14 | L | Mergen sker direkt efter granskarens ja, före kundens svar, som du beskrev. Ska den i stället vänta på kundens ja? | Som du beskrev: efter granskaren. Ett nej rättas ovanpå eller återställs |
| 15 | L | Vart går den automatiska mergen? | `development`. `main` följer releasen tills flödet bevisat sig |
| 16 | L | Får kundens text göras om till ett underlag av ett modellsteg utan människa, i stället för att nå agenten ordagrant? | Ja |
| 17 | L | Hur många varv hos granskaren och hos kunden före eskalering, och vem får larmet? | Två och tre. Plattformsadmin |
| 17b | L | Får första versionen ta bara ändringar i gränssnittet, och eskalera fel som kräver backenden? | Ja. Det är vad som går att visa kunden utan att oprövad kod får hemligheter |
| 17c | L | Godkänner du ändringen i `migrera.yml` och ett skydd på `development` innan en agent får skrivrätt? | Ja. Båda är värda att göra oavsett den kodande agenten |
| 18 | Drift | Ska repot bli privat igen? | Ja, om koden ska vara skyddad. Compliance-mappen ska annars flyttas ut |
| 19 | Drift | Ska `SEND_QUEUE_POLL_SECONDS` sättas, och i vilken miljö först? | Ja, `development` först, när den andra agentens uppföljningar är granskade |

Äldre frågor som står kvar från statusrapporten (supportärendenas tak, provmejlet i testläget, priset på
Spårad webbplatslänk, kostnaden i testläget, den tomma kunskapsbasen efter onboardingen, juristens punkter)
rörs inte av den här planen.

## 6. Efter godkännandet

1. Planen sparas i repot som `docs/crm/plan-2026-12-04/PLAN-STORA-DELAR.md`, med en rad överst i
   `PLAN.md` och i handoffen som pekar dit, och en post i `docs/BESLUT.md` för de beslut Anton fattat i och
   med sitt svar, med hans ord.
2. Bara de filerna committas (den andra agentens ocommittade arbete i samma arbetsträd rörs inte). Push till
   `crm-arbete` och `development` när Anton sagt till.
3. Byggandet börjar med den del Anton säger ja till. Mitt förslag är A, eftersom en avregistrering i dag kan
   spärra fel adress i `main`.

## 7. Verifiering av helheten

- Varje del har sitt eget "Klart när" ovan, och det prövas i `scripts/lokal_stack.py` med påhittade data,
  aldrig mot `development`, som speglar produktionen.
- Varje synlig ändring ses i bild av huvudagenten, bred och telefon.
- Varje ändrad prompt eller autonominivå har en mätning före och efter i ändringsbegäran.
- Hela typkontrollen, `npm test`, och `pytest` i roten och i `snajp-support/` före varje push.
- Efter deploy till `development`: jobbet `migrera` grönt, och en kontroll per miljö av det som inte syns i
  kod (sparad grundprompt, hjälpens nyckel, schemaläggarens variabel).

## 8. Inte verifierat

- Ingen av delarna är byggd eller körd. Allt om koden är läst i dag, i ett arbetsträd där en annan agent
  samtidigt ändrar `svar.py`, `autonomy.py` och lagringslagret: radnummer där har redan flyttat.
- Om ramen och innehållsreglerna i del L steg L8 räcker för att hindra en oprövad build från att skicka
  kundens data vidare. Det är designat, inte prövat, och ska rödlagsprövas innan det slås på.
- Om en roll går att undanta i en regelsamling på ett repo som ägs av ett användarkonto (del L steg L2).
- Om ett inkommet svar går att para med sitt mejl i inkorgen bakåt i tiden (del A steg 10).
- Formen på anropet som startar en molnsession, och vad molnmiljön kan begränsa: funktionen är i
  förhandsläge, och jag har läst dokumentationens sammanfattning, inte prövat den.
- Om en verifierad utgivare hos Microsoft räcker för att kundernas användare ska kunna samtycka själva:
  det beror på varje kunds egen inställning.
- Hur Google klassar `calendar.events.owned` och `calendar.freebusy` (känslig eller inte): det står bara i
  konsolen. Om Googles krav på begränsad användning formellt gäller dem är inte heller läst.
- Om Microsofts partnerregistrering godtar en enskild firma, och hur lång tid prövningen tar: tiden kommer
  från användares uppgifter, inte från Microsoft.
- Om produktionens app nås på en egen domän i dag, om `GOOGLE_SITE_VERIFICATION` är satt i `main`, och om
  Snajp redan har en katalog hos Microsoft eller ett konto på snajp.se hos Google.
- Om HubSpot och Pipedrive har möten i sina gränssnitt (rör bara en framtida synk av möten dit).
- Om hjälpens kund och nyckel finns i `main`.

## Källor (leverantörernas dokumentation, lästa 2026-12-04)

- Microsoft Graph, skapa händelse som onlinemöte: https://learn.microsoft.com/en-us/graph/outlook-calendar-online-meetings
- Microsoft Graph, getSchedule: https://learn.microsoft.com/en-us/graph/api/calendar-getschedule?view=graph-rest-1.0
- Microsoft Graph, behörighetsreferensen: https://learn.microsoft.com/en-us/graph/permissions-reference
- Microsoft Entra, användarens och administratörens samtycke: https://learn.microsoft.com/en-us/entra/identity/enterprise-apps/user-admin-consent-overview
- Google Calendar, skapa händelser: https://developers.google.com/workspace/calendar/api/guides/create-events
- Google, behörigheter för Googles API:er: https://developers.google.com/identity/protocols/oauth2/scopes
- Google, overifierade appar och taket på 100 användare: https://support.google.com/cloud/answer/7454865?hl=en
- Google, granskningen av känsliga behörigheter: https://developers.google.com/identity/protocols/oauth2/production-readiness/sensitive-scope-verification
- Google, kraven på filmen: https://support.google.com/cloud/answer/13804565?hl=en
- Google, testläge, testanvändare och sju dagar: https://support.google.com/cloud/answer/15549945?hl=en
- Google, välja behörigheter för Calendar API: https://developers.google.com/workspace/calendar/api/auth
- Microsoft, verifierad utgivare: https://learn.microsoft.com/en-us/entra/identity-platform/publisher-verification-overview
- Microsoft, märk en app som verifierad: https://learn.microsoft.com/en-us/entra/identity-platform/mark-app-as-publisher-verified
- Microsoft, registrering i partnerprogrammet: https://learn.microsoft.com/en-us/partner-center/enroll/partner-center-enroll-overview
- Slack, schemalagda meddelanden: https://docs.slack.dev/reference/methods/chat.scheduleMessage/
- GitHub, regelsamlingar och vem som kan gå förbi: https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets
- Railway, miljöer per ändringsbegäran: https://docs.railway.com/guides/ship-on-merge-pr-canaries
- Claude Code, rutiner och anropet som startar en session: https://code.claude.com/docs/en/routines och https://platform.claude.com/docs/en/api/claude-code/routines-fire
