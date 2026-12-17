# Registerförteckning (GDPR art. 30)

Internt dokument. Ska inte publiceras, men ska kunna lämnas till IMY på
begäran — och det är precis då man inte hinner skriva den.

**Håll den i synk med tre andra ställen:** leverantörslistan i
[`lib/bolag.ts`](../lib/bolag.ts), bilagan till PUB-avtalet (och pilotavtalets
Bilaga 1), och tabell-listan i [`scripts/gdpr_radera.py`](../scripts/gdpr_radera.py).
Läggs en behandling eller en leverantör till någonstans ska den läggas till här
i samma ändring.

Fält markerade **[fylls i]** kräver ett beslut som inte kan härledas ur koden.

Mottagare, regioner och överföringsmekanismer: läget 2026-11-17, ur
leverantörsgranskningen samma dag och Railways regionlista. Kortformerna nedan:

| Leverantör | Plats | Avtal | Överföring |
|---|---|---|---|
| Google Cloud, Vertex AI | Inom EU (anrop i Belgien, Nederländerna, Finland; inte nödvändigtvis i det landet). Flaggade meddelanden upp till 90 dagar | Cloud DPA, automatiskt. Avtalspart **[fylls i]** | DPF och SCC |
| Railway | Amsterdam (EU West), alla tjänster och volymer. Jobbkö och cache sedan 2026-11-17, över det privata nätverket och med en egen databas per miljö. Backupplats **[fylls i: Railways besked]** | DPA signeras via DocuSign, ännu inte signerad 2026-11-17 | DPF, annars SCC, när DPA:n är signerad |
| Redis Cloud (Redis EMEA Ltd, UK), avvecklas | Google Cloud europe-west1 (Belgien). Används inte i driften sedan 2026-11-17; kvarvarande cache och arbetsminne tills databasen raderats | DPA automatiskt via Redis Cloud Agreement §5.3; betald plan **[fylls i]** | SCC med UK-tillägg |
| Resend | Skickar från Irland; innehåll och loggar lagras i USA i 30 dagar | DPA automatiskt med avtalet | DPF (under omprövning) och SCC. TIA ej gjord |
| TypeSafe AI, Inc. (Jev) | USA. Bara leadsdelen; kundmejl går inte hit sedan 2026-11-17 | DPA inkorporerad i MCA; ej belagt vilka villkor kontot accepterade. Telemetrivillkor utan tidsgräns | SCC; ej i DPF |
| ScrapeGraphAI, Inc. | USA | Ingen publicerad DPA | Ingen angiven; ej i DPF |
| GitHub (Actions-synken) | Region anges inte (Azure, vissa AWS) | DPA gäller inte Free-planen, som kontot har | Ingen avtalad |
| Supabase (avvecklas) | Irland (eu-west-1). Historiska uppgifter tills projektet raderats | DPA automatiskt | SCC |
| Microsoft (Microsoft Graph), kalenderkopplingen | Där användarens Microsoft 365 lagras. Byggd 2026-12-05, inte i drift (B4) | **[fylls i]** | **[fylls i]** |
| Google (Google Calendar API), kalenderkopplingen | Där användarens Google-konto lagras. Byggd 2026-12-05, inte i drift (B4) | **[fylls i]** | **[fylls i]** |
| Anthropic (Anthropic Ireland, Limited), den kodande agenten | USA/global, ingen EU-inferens i förstapartens API. Får bara maskat felunderlag och svarspaket med påhittade värden, aldrig kunddata eller kundens bilder (A3, beslutet 2026-12-13). Byggs bakom brytare som är av, inte i drift | DPA automatiskt med Commercial Terms | SCC; ej i DPF |

---

## A. Snajp som personuppgiftsansvarig

Det vi behandlar för vår egen räkning.

### A1. Konton och arbetsytor

| | |
|---|---|
| **Ändamål** | Ge inloggning och knyta en användare till rätt arbetsyta, och mejla användaren notiser hen valt under Inställningar › Notiser |
| **Kategorier av registrerade** | Anställda hos våra kunder |
| **Kategorier av uppgifter** | Namn, e-postadress, lösenordshash, inloggningstidpunkter, notisval och vilka notiser som mejlats (sedan migration 176: händelse och objektets id, ingen text) |
| **Rättslig grund** | Fullgörande av avtal (art. 6.1 b) |
| **Mottagare** | Railway (drift och databas, Amsterdam), GitHub (synken från produktion till testmiljö bär produktionens persondata), Supabase (historiska uppgifter tills det gamla projektet raderats) |
| **Tredjelandsöverföring** | Databasen ligger i EU. Railway och GitHub är amerikanska bolag: Railway enligt DPA (DPF, annars SCC) när den är signerad; GitHub utan avtalad mekanism. Se tabellen överst |
| **Lagringstid** | **[fylls i — förslag: raderas X månader efter att avtalet upphört]** |
| **Var i systemet** | `auth.users`, `profiles`, `workspaces`, `notification_preferences`, `notis_utskick` (migration 176, raderas med användaren genom `on delete cascade`). Notismejlen går genom Resend som övriga utskick (`snajp-support/app/notifications/kundnotis.py`) och bär aldrig kundens kunders text. Sedan migration 181 också användarens kopplade kalender (`kalenderkopplingar`: kontots adress, krypterade nycklar, läge), se B4. Sedan migration 196 (planen P11, inte körd någonstans 2026-12-06) också medlemmens roll i teamet (`profiles.role`: ägare, admin, säljare eller läsare) och insyn (`medlemsinsyn`: arbetsyta, användarens id eller, för en inbjudan, adressen, valda produkter, bara tilldelade, körrätt, vem som ändrade och när). En inbjudans rad står på adressen, så att insynen kan sättas redan vid inbjudan, och flyttas till användarens id när inbjudan löses in; den raderas med arbetsytan och med användaren (`on delete cascade`) och genom `scripts/gdpr_radera.py`. Inbjudan mejlas till den inbjudna adressen genom Resend (plattformens avsändare), med arbetsytans namn, inbjudarens namn och rollen; länken bär ingen adress |

### A2. Utgående försäljning (våra egna kallmejl)

| | |
|---|---|
| **Ändamål** | Ta en första affärskontakt med potentiella kunder |
| **Kategorier av registrerade** | Kontaktpersoner hos svenska företag |
| **Kategorier av uppgifter** | Namn, tjänstemejladress, roll, bolagsuppgifter |
| **Rättslig grund** | Berättigat intresse (art. 6.1 f). Intresseavvägningen ska dokumenteras **[fylls i]** |
| **Informationsplikt** | Art. 14 — uppgifterna kommer inte från personen själv. Lämnas i varje utskick, se `snajp-support/app/leads/utskicksfot.py` |
| **Källor** | Bolagens egna webbplatser; bolagsregister som filter: merinfo.se (hämtas via ScrapeGraphAI) och allabolag.se (direkthämtning, inget avtal); hitta.se (telefon och e-post på org.nr, kan vara en persons nummer); JobTech/Arbetsförmedlingen (platsannonser som köpsignal); nyheter, RSS och Mynewsdesk (bolagshändelser, kan innehålla namn). Registrets personsidor används inte |
| **Mottagare** | Google Cloud Vertex AI (research, textgenerering, grundad sökning med bolagskriterier), TypeSafe (klassning av bolag; e-post och telefon bortfiltrerade), ScrapeGraphAI (hämtning av publika sidor), Resend (utskick), Railway (drift och databas), GitHub (synken), Supabase (historiska uppgifter) |
| **Tredjelandsöverföring** | Ja: TypeSafe och ScrapeGraphAI i USA, Resends lagring i USA, GitHubs körmaskiner i ospecificerad region. Mekanismer enligt tabellen överst |
| **Lagringstid** | **[fylls i]**. Undantag: raden i `suppressions` behålls tills vidare — den finns för att personen inte ska kontaktas igen |
| **Var i systemet** | `contacts`, `prospects`, `companies`, `outreach_threads`, `outreach_messages`, `suppressions`, `workspace_invites`. Adressen kan dessutom stå i löptext i `generated_emails` och `agent_runs`. Sedan migration 175 också den som svarat på ett utskick i stället för kontakten (en kollega på bolaget): namn och adress ur mejlets avsändarrad i `outreach_messages.avsandare_epost`/`avsandare_namn` och `outreach_threads.svarsadress`/`svarsnamn`, och med Snajp CRM en person på bolaget med källan svar på mejl (`crm_personer.kalla_typ = 'svar_pa_mejl'`). Raderas genom nollning (`scripts/gdpr_radera.py`, `NOLLAS`) och gallras med tråden. Sedan migration 179 också mötet som post: deltagarens namn och adress (den som svarade eller kontakten) i `lead_moten.deltagare_epost`/`deltagare_namn`, mötets tid, form och plats, och prospektets ordagranna tidsuttryck i `lead_mote_tider.uttryck`. Raderas med prospektet (`KASKAD`) och gallras med det |

**Tillägg 2026-12-05 (P2 Avsändare och svar, migration 186, inte i drift än).** Varje
skickat mejl bär nu avsändaren det gick med (`outreach_messages.fran_adress`, `fran_namn`,
`svar_till`, `leverantor_id`), och tråden en slumpad svarskod (`outreach_threads.svarskod`).
Kundens egna avsändare står i `ss_avsandare` (kundens uppgifter, inga mottagare). Väljer
kunden att svaren går genom Snajp tas prospektets svar emot i en brevlåda hos Snajp
(`SNAJP_SVAR_IMAP_*`), läggs i tråden och skickas vidare till kunden som en kopia. Det är en
ny plats där mottagarens svar behandlas: **brevlådans leverantör ska stå i tabellen överst
innan mottagningen slås på [fylls i av Anton]**. Mottagningen är av tills variablerna finns.
Brevlådan är inget arkiv (orkestratörens beslut 2026-12-05, preciserat 2026-12-06): ett svar
raderas ur den när det är sparat i databasen och kopian skickad, en dublett likaså. Det Snajp
läst men inte sparat (okänd kod, nekad avsändare, en kopia som inte gick ut, ett mejl som
skickats vidare till kunden) gallras efter 30 dagar (`svarsmottagning.GALLRING_DAGAR`). Olästa
mejl raderas aldrig. Svaret självt gallras med tråden i databasen.

### A2b. Webbpoolen (bedömning av bolagssajter) — preliminär 2026-10-08

| | |
|---|---|
| **Ändamål** | Bedöma bolags publika webbplatser och fördela bolag med trasig eller föråldrad sajt till webbyråkunderna efter län |
| **Kategorier av registrerade** | Inga: bara juridiska personer. Enskilda firmor (orgnr = personnummer) utesluts i kod, `webbpool.ar_enskild_firma` |
| **Kategorier av uppgifter** | Bolagsnamn, organisationsnummer, webbplats, ort, postnummer, län, SNI, sidbedömning |
| **Rättslig grund** | Ej personuppgifter (juridiska personer) |
| **Mottagare** | Webbyråkunderna (Alunix, Umeå Webbdesign), Google Cloud Vertex AI (bildbedömning, inom EU), ScrapeGraphAI (skärmbild, USA) |
| **Lagringstid** | **[fylls i — förslag: 12 månader efter senaste observation]** |
| **Var i systemet** | `webbpool`, `webbpool_fordelad` (migration 108), `app/leads/webbpool.py`, INV-SEC-008 |

### A3. Support till våra egna kunder

| | |
|---|---|
| **Ändamål** | Besvara frågor från våra kunder |
| **Kategorier av registrerade** | Kontaktpersoner hos kunder |
| **Kategorier av uppgifter** | Namn, e-postadress, ärendeinnehåll |
| **Rättslig grund** | Fullgörande av avtal / berättigat intresse |
| **Lagringstid** | **[fylls i]** |
| **Var i systemet** | Hjälprutan går under hjälpens egen gemensamma kund (`snajp-hjalp`): samtalen som ärenden och körningsspår under den kunden, felrapporterna i `plattformsarenden`. Sedan 2026-12-04 (planen del K) kan en fråga bära kundens signerade tal om den egna arbetsytan: kvar av dagens körningar, senaste körningens läge, antal och stoppkod, antal väntande utkast, kopplingarnas antal, läge och felkod, och antalet artiklar i kunskapsbasen. Bara uppräkningar, heltal och tider, inga namn, adresser eller fri text (INV-HJALP-004, `snajp-support/app/hjalp_lagesbild.py`). Talen hamnar i agentens ärendekontext och därmed i hjälpkundens körningsspår (`agent_runs`), som gallras som övriga körningar. Att hjälpkunden lagrar talen är agentens förslag (planen beslut 13), inte prövat av Anton. Sedan migration 183 (planen del L, byggd men avstängd) bär `ka_varv` den kodande agentens varv per felrapport, med ett underlag som ett modellsteg utan verktyg (Vertex i EU) skrivit ur rapportens tre fält, efter kodens kontroll av adresser, nummer och namn. Underlaget kan ändå bära rester av kundens text och raderas med ärendet (`scripts/gdpr_radera.py` KASKAD). Antons beslut 2026-12-13 (`docs/BESLUT.md`) avgör frågan i planen L0: den kodande agenten och granskaren (Anthropics API, Agent SDK, i engångsmaskiner utan riktig data) får **bara** felunderlaget efter maskningen, ärendets svarspaket med påhittade värden och formbeskrivningar. Ett underlag som bär ett namn maskningen inte kände stoppar ärendet. Kundens bild och omaskad text lämnar aldrig EU, och Anthropic tas inte in som underbiträde för kunddata (rollen "kodande agent, maskat felunderlag" i `docs/compliance/leverantorer.json`). Flödet byggs bakom brytare som är av; de första riktiga körningarna görs på appens egna kraschrapporter, som inte bär kundtext |

---

## B. Snajp som personuppgiftsbiträde

Det vi behandlar **för kundens räkning**. Här är kunden ansvarig och vi
biträde. Förteckningen ska ändå finnas — art. 30.2 gäller biträden också.

### B1. Supportagenten

| | |
|---|---|
| **Personuppgiftsansvarig** | Kunden |
| **Ändamål** | Klassificera inkommande kundmejl och föreslå svar |
| **Kategorier av registrerade** | Kundens kunder — alltså konsumenter, inte bara företagskontakter |
| **Kategorier av uppgifter** | Avsändarens namn och e-postadress, meddelandeinnehåll, bilagor. Innehållet är **okontrollerat**: en kund kan skriva vad som helst i ett supportmejl, inklusive personnummer och hälsouppgifter |
| **Mottagare (underbiträden)** | Google Cloud Vertex AI (språkmodell, inom EU), Railway (drift, databas och jobbkö/cache med TTL, Amsterdam), Redis Cloud (tidigare jobbkö/cache, europe-west1; används inte sedan 2026-11-17 men har kvar tillfälliga uppgifter tills databasen raderats), Resend (utgående mejlsvar; lagring i USA i 30 dagar), GitHub (synken bär produktionens persondata), Supabase (historiska uppgifter tills det gamla projektet raderats) |
| **Tredjelandsöverföring** | Ja: Resends lagring (DPF och SCC), GitHub (ingen avtalad mekanism), Railway och Google som amerikanska bolag (DPF och SCC; Railways först när DPA:n är signerad). Se tabellen överst. TypeSafe fick mejltext utan adresser fram till 2026-11-17, då ägaren stoppade flödet och inkorgsklassningen stängdes av i båda miljöerna. Det som redan skickats ligger kvar hos TypeSafe; radering är inte begärd |
| **Lagringstid** | Enligt `ss_gallringspolicy`. **Perioden är ännu inte beslutad** — se `scripts/gallra.py` |
| **Var i systemet** | `ss_emails`, `ss_email_attachments`, `ss_classifications`, `ss_drafts`, `ss_human_reviews`, `ss_tickets` |
| **Säkerhetsåtgärder** | Radnivåsäkerhet per tenant i databasen; ingen delning mellan kunder; utgående mejl kräver mänskligt godkännande; personnummer maskeras innan texten går till modelleverantören |

### B2. Leadsagenten

Samma som A2 (källor, mottagare och överföringar), men uppgifterna är
kundens och ändamålet kundens försäljning.
Kunden är ansvarig, vi är biträde. **Avsändaridentiteten i varje utskick är
kundens** — se de sex spärrarna i `snajp-support/app/leads/send_guard.py`.

Produkterna och mejluppläggen (migration 195, planen P6) är kundens egna
beskrivningar och bär ingen personuppgift som fält: `leads_produkter`
(namn, nytta, instruktion, länkar, målgrupp), `leads_upplagg` (fasta val,
kundens instruktion och förebild, provutkastet i `exempel`) och
`leads_tester` (armar och vikter). Två fält är **fritext där en
personuppgift kan stå**: uppläggets förebild (ett mejl kunden klistrar in som
tonexempel, högst 1 500 tecken) och provutkastet i `exempel`, som skrivs till
ett bolag ur kundens senaste körning och då kan bära kontaktpersonens namn.
Gränssnittet ber kunden ta bort namn och kontaktuppgifter till andra personer
ur förebilden; den gallras inte särskilt. Båda går till Vertex AI som vilket
utkast som helst och raderas med kunden. Leadets produkt och trådens
upplägg och testarm står i `prospects.produkt_id` och
`outreach_threads.upplagg_id`, `test_id`, `test_arm`.

Leadets ansvariga (migration 196, planen P11) står i `prospects.ansvarig_anvandare` som användarens id i arbetsytan, utan namn eller adress; körningen bär den som startade den (`korning.startad_av` i körningens tillstånd). Namnen läses ur `profiles` när panelen visas. Id:t har ingen främmande nyckel: när en medlem raderas står id:t kvar som en pseudonym som inte längre pekar på någon, och panelen säger att medlemmen inte längre är med. Det är kundens arbetsfördelning, inte en uppgift om leadets kontaktperson.

### B3. Bokföringsagenten

| | |
|---|---|
| **Ändamål** | Läsa av kvitton och föreslå kontering |
| **Kategorier av uppgifter** | Det som står på underlaget: motpart, belopp, datum. Kan innehålla personnamn |
| **Särskilt** | **Originalfilen lagras inte.** Bara en sha256-summa sparas — se `db/migrations/045_bookkeeping.sql`. En fil vi inte har kan inte läcka och behöver ingen gallring |
| **Var i systemet** | `bk_underlag` |

### B4. Kalenderkopplingen (byggd 2026-12-05, inte i drift)

Planen 2026-12-04, del F. Byggd och prövad mot en påhittad leverantör, inte mot
Microsoft eller Google. Ingen kund kan koppla förrän apparna finns hos
leverantörerna och klienterna satts i backendens miljö (`DEPLOY.md`).

| | |
|---|---|
| **Personuppgiftsansvarig** | Kunden (mötena bokas för kundens försäljning). **[fylls i: bekräftas i PUB-avtalet, Bilaga 3]** |
| **Ändamål** | Låta Iris föreslå tider då användaren är ledig, och skapa ett bekräftat möte med ett lead i användarens egen kalender med inbjudan till leadet |
| **Kategorier av registrerade** | Kundens användare (kalenderns ägare); leadets kontaktperson (deltagare i mötet Snajp skapar) |
| **Kategorier av uppgifter** | Användarens kalenderkontos adress; nycklarna till kalendern (krypterade); när användaren är upptagen, som tidsintervall (läses vid användning, lagras inte); de möten Snajp skapat: tid, länk, deltagarens namn och adress, och om deltagaren tackat ja eller nej. **Inte**: ämnen, deltagare eller text i användarens andra möten |
| **Mottagare (underbiträden)** | Microsoft (Microsoft Graph) eller Google (Google Calendar API), efter användarens val; Railway (databas). Inget ur kalendern skickas till en språkmodell |
| **Tredjelandsöverföring** | Microsoft och Google är amerikanska bolag. **[fylls i: mekanism ur respektive avtal, och om kundens egen Microsoft- eller Google-avtal täcker kalendern]** |
| **Lagringstid** | Nycklarna och kontots adress tills användaren kopplar från, lämnar arbetsytan eller kontot raderas. Mötet som post enligt B2 |
| **Var i systemet** | `kalenderkopplingar`, `kalender_tillstand` (migration 181), `lead_moten.extern_leverantor`/`extern_id`/`plats`, `kalender_utskick` (migration 182). Koden: `snajp-support/app/kalender/` |
| **Säkerhetsåtgärder** | Nycklarna krypteras med INTEGRATION_NYCKEL och loggas aldrig (testat). Snävaste behörigheterna (Google `calendar.events.owned` och `calendar.freebusy`; Microsoft `Calendars.ReadWrite` och `offline_access`). Ingen synk till development. Inbjudan går genom samma spärrar som ett utskick (testläget, Kontakta inte, begränsad behandling, spegelmarkören) |

### B5. Kundlistan, supportåtkomsten och åtkomstloggen (planen P10, 2026-12-05)

Byggt på grenen `buddy/p10`, inte släppt. Underlaget för kunden:
[`docs/SA-SKYDDAR-VI-ER-DATA.md`](SA-SKYDDAR-VI-ER-DATA.md).

| | |
|---|---|
| **Personuppgiftsansvarig** | Kunden |
| **Ändamål** | Hålla kundens egna kunder utanför Iris körningar och utskick (kundlistan); låta kunden avgöra om Snajps personal får öppna arbetsytan och se när det skett (supportåtkomsten och åtkomstloggen) |
| **Kategorier av registrerade** | Kundens kunder (bolag; för en enskild firma kan organisationsnumret vara ett personnummer). Snajps plattformsadmin, i åtkomstloggen |
| **Kategorier av uppgifter** | Skyddad kundlista: bara kontrollsummor (HMAC-SHA256 med kundens salt) över organisationsnummer, namn och domän, räknade i kundens webbläsare; ingen klartext når servern. Läsbar kundlista: som B2 (`lead_list_items`). Supportåtkomsten: till när, ingen person. Åtkomstloggen: tid, kanal, åtgärd och ruttens mall, adminens id (visas aldrig för kunden) |
| **Mottagare (underbiträden)** | Railway (databas). Ingenting går till en språkmodell |
| **Tredjelandsöverföring** | Som Railway i tabellen överst |
| **Lagringstid** | Skyddad lista: tills kunden raderar den (en gammal skyddad lista räknas som tom av gallringen i migration 119, se `docs/compliance/datamangder.md`). Saltet och supportåtkomsten: så länge kunden finns. Åtkomstloggen: 365 dagar (migration 123) |
| **Var i systemet** | `lead_lists.skyddad`, `uteslutning_summor`, `uteslutning_salt` (migration 200), `ss_supportatkomst` och funktionerna `supportatkomst_galler`, `logga_kundbesok`, `kundens_atkomstlogg` (migration 201), `audit_logs` |
| **Säkerhetsåtgärder** | Radnivåskydd per kund; webbrollen har ingen rättighet på de nya tabellerna; saltet i en egen tabell som approllen inte kan ändra; den skyddade listan speglas aldrig till development; summorna loggas aldrig. Supportåtkomsten ändras bara av kunden, och tvånget slås på med `SUPPORTATKOMST_KRAVS` (av i dag, `DEPLOY.md`). Kundbesökets läsningar och ändringar loggas en och en |

---

## C. Vad som saknas

Skrivs av så snart det är gjort, inte innan:

- [ ] Intresseavvägning för A2 dokumenterad
- [ ] Lagringstider beslutade och ifyllda ovan
- [x] Modellnivå: chatten går via Vertex AI på betalt Google Cloud-projekt sedan 2026-09-12. Reservvägen till Google AI Studio finns kvar i koden och ska spärras där data är riktig
- [x] Googles dataregion och överföringsmekanism bekräftade (2026-11-17): inom EU, DPF och SCC. Avtalsparten **[fylls i]**
- [ ] OpenAI:s dataregion och avtalsform bekräftad (om den tas i drift; inte i drift 2026-11-17)
- [x] Railways region bekräftad: Amsterdam för alla tjänster och volymer (2026-11-17)
- [ ] Railways DPA signerad och besked om backupplats
- [x] Redis Clouds region (europe-west1) och avtalsläge (DPA automatisk) bekräftade 2026-11-17
- [x] Jobbkön skyddad i transit: flyttad 2026-11-17 till Railways egen Redis över det privata nätverket, en databas per miljö, verifierad i uppstartsloggen i båda miljöerna
- [ ] Redis Cloud-databasen raderad och kontot uppsagt (ägarens beslut)
- [x] Resends region, DPA och DPF/SCC-status bekräftade 2026-11-17 (lagring i USA)
- [ ] Resends USA-lagring godkänd av ägaren, med TIA
- [x] Beslut om TypeSafe för kundmejl: stoppat 2026-11-17 genom ägarens beslut, inkorgsklassningen avstängd i båda miljöerna. Kvar: begära radering av det som redan skickats, och beslut om leadsdelen
- [ ] ScrapeGraphAI: betald plan bekräftad och DPA begärd
- [ ] Synken flyttad från GitHub Actions, eller plan som omfattas av GitHubs DPA
- [ ] Supabase-projektet raderat och raderingen bekräftad
- [ ] DPIA för supportagentens automatiska klassificering och eskalering
