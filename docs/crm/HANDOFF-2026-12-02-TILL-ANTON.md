# Handoff till Anton 2026-12-02: läget i PR 120 och det som återstår av migreringen

**Från:** Sebbe (sessionen kördes med Claude, 2026-11-30 till 2026-12-02).
**Till:** Anton och Antons agent. Läs § 0 till § 4 innan något arbete startar.
**Utgångsläge:** grenen `crm-arbete`, PR 120 mot `crm`, toppen står i PR:en. Inget är mergat: `crm`-deployen
visar ingenting av det här förrän PR 120 är inne.

Den här filen är sammanfattningen. Detaljerna, med belägg och siffror per steg, står kvar i
`docs/crm/HANDOFF-2026-11-30-TILL-SEBBE.md` § 10, läget rad för rad i `docs/crm/STATUS-MIGRERING.md` och
skälen i `docs/BESLUT.md` (posterna 2026-11-30 till 2026-12-02).

---

## 0. Det viktigaste

1. **Allt ligger på `crm-arbete`, 117 commits före `crm`.** Inga migrationer på grenen. PR 120 väntar på
   din granskning och merge.
2. **Verify är grön på allt utom gitleaks**, som faller på ett falsklarm i historiken. Raden som släcker det
   kräver ditt ja (§ 4 punkt 1).
3. **Inget av det nya gränssnittet är sett inloggat mot en riktig backend.** Allt är sett i förhandsvisningen
   (1440 och 390, ljust och mörkt) och prövat med tester. `/crm` är stängt för kunder tills
   `CRM_FOR_KUNDER` sätts.
4. **Byggt sedan din handoff:** § 2.3 till § 6 i den, hela Support i `/crm`, hjälpagentens artiklar om det
   nya gränssnittet, och av resten av fas 5: kontots och plattformens inställningar, Kom igång och Att göra.
5. **Kvar att bygga:** adminytan och kvitton (§ 3 raderna 4 till 9). Inloggningen, onboardingen,
   appinstallationen och översiktens luckor byggdes efter att filen först skrevs: se § 7, som är slutläget.
6. **Kvar i drift:** `LEADS_AUTOPILOT` i main, CRM-flaggorna och genomgången som testkunden. Alla tre väntar
   på att PR 120 släpps (§ 4).

---

## 1. Det som är gjort

Varje del är byggd, granskad av en oberoende granskare mot funktionslistans rader och rättad. Kolumnen Var
pekar på avsnittet med detaljerna.

### Din handoff 2026-11-30, § 2 till § 6

| § | Läge | Var |
|---|---|---|
| 2.1 Driftstegen i main | steg 1 och 2 gjorda (hjälpens kund, bas och nyckel; den publika chattens bas utan priser). Steg 3 och 4 inte gjorda, se § 4 | handoffen 11-30 § 10 |
| 2.2 Genomgången | arbetsytan genomgången som testkunden `testkund-29ba1597`. **`/crm` inte genomgånget**: kräver releasen och flaggorna | handoffen 11-30 § 10 |
| 2.3 Varje fel når oss | byggt och testat | `snajp-support/app/felrapport.py`, `lib/felrapport.ts` |
| 2.4 Provperioden | spärren byggd, omskrivningen torrkörd mot development. Inget skrivet i någon databas | § 4 punkt 5 |
| 2.5 Demons utkast | skrivna och sedda | `app/forhandsvisning/crm/svar/iris-utkast.ts` |
| 3 Den publika demon | byggd: `/demo` visar förhandsvisningens sidor på kundens nivå | `app/demo/[[...slug]]/page.tsx` |
| 4 Autopiloten och dialogen | byggt och testat, en dubblering rättad (en köad autopilotkörning startades om varje minut) | `snajp-support/app/leads/autopilot.py` |
| 5 Kundens API och listor | hårdtestat och rättat (10 910 av 25 920 värden rätt före, alla efter) | `docs/crm/HARDTEST-KUNDDATA-2026-11-30.md` |
| 6 Hjälpagenten | byggd, i drift i main sedan 2026-12-01 med arbetsytans artiklar | `snajp-support/app/tenants/snajp_hjalp*.py` |

### Support i det nya gränssnittet (Sebbes beställning 2026-12-01)

| Steg | Vy | Commits |
|---|---|---|
| 5.7 | Ärenden, Testmail, Dolda, och supportöversiktens komplettering | `4b225e6c`, `4552b1d1` |
| 5.8 | Testchatt (mönstret `Chattvy.tsx`) | `5cf6b259`, `408a9e78` |
| 5.9 | Överlämnade | `e0f8df30`, `d6fa75e3`, `ec455ba9` |
| 5.4 | Kanaler och Integrationer i inställningarna | `c0f8e4f2`, `59eb1af8`, `8662037a` |
| 5.11 | Lärande, och köfunktionerna i Ärenden | `3d43fb62`, `49873866`, `b73cad88` |
| | Hjälpens artiklar om supportens sidor, och `scripts/hjalp_sokprov.py` | `3f874f8d`, `6002dc19` |

Proxyn stoppar nu, under kundbesök, medarbetarsvar, återlämning och provanrop mot kundens system
(`UTSKICK_VAGAR` i `app/api/snajp-support/_auth.ts`, INV-SEC-015).

### Resten av fas 5 (Sebbes beställning 2026-12-02)

| Steg | Vy | Commits |
|---|---|---|
| 5.5 | Inställningar, Kontot: Team, Plan och fakturering, Tillägg, Notiser, Tema, Dataskydd | `31ef8050`, `d1cef445` |
| 5.6 | Inställningar, Plattformen: globala agentinstruktioner och tvåstegsverifiering | `e9961091`, `d1cef445` |
| 5.12 | Kom igång och veckans utfall på översikten `/crm` | `df012f6c`, `3566a000` |
| 5.10 | Att göra `/crm/att-gora`, utanför menyn | `85abb4d2`, `2afa1192` |

Inget befintligt på översikten är flyttat eller ändrat (före- och efterbild: `512-fore-oversikt-1440.png`
mot `512-klar-bada-1440.png` i `docs/crm/bilder/fas5/`).

---

## 2. Det du bör läsa med egna ögon innan det når kunder

1. **Dataskyddstexten** (`components/crm/app/installningar/DataskyddSektion.tsx`, bild `55-dataskydd-1440.png`).
   Den är ny och möter en kund som fått en begäran från en registrerad. Varje mening är belagd i
   `scripts/gdpr_radera.py` eller integritetspolicyn, och belägget per mening står i handoffen 11-30 § 10
   (steg 5.5). Den säger med flit lite: det skriptet inte gör står inte där.
2. **Att göra skickar mejl från raden.** "Godkänn och skicka" i kön skickar ett supportsvar eller ett
   Iris-utkast efter en bekräftelse. Efter granskningen visar bekräftelsen hela texten som går ut, posten
   läses om precis före sändningen och ett tomt utkast går inte att godkänna (`2afa1192`). Det är samma anrop
   som Ärenden och Utkast gör, men det är en andra plats att trycka på.
3. **Plattformens inställningar svarar 404 för en admin i kundbesök och demovy.** Dagens sidor släppte igenom
   adminen där. Skärpningen är min (`plattformsvy` i `lib/crm/plattformen.ts`).
4. **Raden om vilande samtal i Överlämnade** säger nu det backenden gör: efter 24 timmar utan rörelse svarar
   agenten igen. Portalens rad (`support-webb/components/vyer/ChattarVy.tsx`) säger fortfarande tvärtom.

---

## 3. Det som återstår att bygga

Beställningarna ligger i `docs/crm/bestallningar/`. Ordningen är ett förslag: kundens delar först.

| # | Del | Beställning | Att veta |
|---|---|---|---|
| 1 | Det av dagens översikt som saknas i det nya: körningar per vecka med testkörningar, kundens kostnad i kronor, dygnsbudgeten med ringen, listan per dag (OV-024, OV-027 till OV-030, OV-038, OV-039, OV-041) | ingen skriven | byggs in i `IrisOversiktVy` och `SupportOversiktVy`, inte på `/crm`. `GET /usage` bär dagarna och budgeten |
| 2 | Inloggning, återställning och onboarding i CRM:ets form (statusens 5.19 och 5.20) | `ui-steg-5-17.md` | bara komponenter, visade i förhandsvisningen. Dagens sidor byts först vid växlingen |
| 3 | Installera som app och offlinebeskedet (5.21) | `ui-steg-5-18.md` | litet. Flera rader är "ingen egen vy" |
| 4 | Admin-översikten, plattformsadmin i skalet och demolänken (5.14 och 5.18) | `ui-steg-5-14.md` | du skrev 2026-11-29 att plattformsadmin i det nya väntar. Grinden ska sitta på servern |
| 5 | Admin: kunder och kundens sida med fyra flikar (5.15) | `ui-steg-5-15.md` | kopiering av en lista till en annan kund bär aldrig webbplatsbedömningen |
| 6 | Admin: paket och logg med stegspår (5.16 och 5.17) | `ui-steg-5-16.md` | IN-094 och IN-095 (slå på tillägg, byta paket) hör hit |
| 7 | Kvitton (5.13) | `ui-steg-5-13.md` | produkten är vilande och syns bara för plattformsadmin. Att göra länkar i dag till `/dashboard/kvitton` |
| 8 | Demons luckor (5.22) | `ui-steg-5-20.md` | **STOPP i beställningen** tills du beslutat (§ 4 punkt 12). Inte rört |
| 9 | Växlingen (fas 6) | `ui-steg-6-1.md` | delar finns redan: `lib/vaxling.ts` med tabellen över gamla adresser |

**Smått som lämnats, med skälet:**

- Minidiagram i nyckeltalskorten (OV-023, SU-050, SU-053): `Nyckeltalskort` har inget sådant mönster.
- Rollbyte och att ta bort en medlem i Team (IN-083): ingen skrivväg finns, inte i dagens app heller.
- Kvittoinställningen (IN-145): dagens app har ingen.
- Följer systemet i Tema: cookien `snajp.tema` bär ljust och mörkt, och `app/layout.tsx` stämplar temat.
- Säljvyn för en arbetsyta utan produkten Support (SU-001), omklassning av ett ärende till lead (SU-029),
  Eskalera i ärendet (ingen ändpunkt), radanimationen vid statusbyte (LR-059).
- Demoläget med påhittade leads i Iris-vyerna och på översikten (LR-009, LR-010, LR-052, LR-095, OV-043):
  hänger på ditt beslut om demon.
- Hjälpagenten har ingen egen artikel om Att göra. Artiklarna om menyn, översikten och inställningarna är
  uppdaterade för stegen ovan.

---

## 4. Det som väntar på dig

### Släpp och drift

1. **Raden i `.gitleaksignore`.** Fyndet är ett påhittat chattsessions-id i ett nodtest i commit `9b2728fa`.
   Raden och skälet står färdiga i handoffen 11-30 § 10 ("Verify är röd på ett falsklarm"). Filen kräver
   ditt ja för varje rad, så den är inte inlagd.
2. **Granska och merga PR 120 till `crm`**, och sedan releasen till `main`. Grenen bär inga migrationer.
   `crm-arbete` bär redan `main` till och med PR 128; `crm` själv ligger 27 commits efter `main` och får dem
   med PR 120.
3. **Efter releasen, § 2.1 steg 3:** `LEADS_AUTOPILOT=1` på api i main. Lista först vilka arbetsytor som har
   autopiloten på. Variabeln får inte sättas före releasen: rättningen av dubbleringen finns bara på grenen.
4. **Efter releasen, § 2.2 och § 2.1 steg 4:** gå igenom `/crm` som testkunden, och sätt sedan
   `CRM_FOR_KUNDER=1` och `CRM_NYA_KUNDER=1` på web. Testkunden är "Testkund Sebbe", `testkund-29ba1597`.
   `WEBBPOOL_UTESLUT=testkund-29ba1597` är satt på api i main. **Två utkast till riktiga bolag väntar hos
   testkunden och får aldrig godkännas.** Listimporten och dagstakets besked är inte prövade (skälen står i
   handoffen 11-30 § 10).
5. **§ 2.4 i databasen:** `python scripts/snajp_malgrupp.py --env main` och
   `python scripts/provperiod_i_utkast.py --env main`, i den ordningen, efter att koden är släppt. Och
   avgör om spärren ska gälla alla kunder (`PROVPERIOD_SPARR_KUNDER=*`).
6. **`httpx2`:** en miljö som byggs om från en gren utan rättningen i `snajp-support/app/agent/llm.py` får
   `TypeError` i varje LLM-klient. Rättningen finns på grenen.

### Beslut om produkten

7. **Var Att göra står i menyn.** Sidan är byggd utanför menyn. Raden i `lib/crm/navigering.ts`:
   `fran("attgora", undefined, { nyckel: "att-gora", iMenyn: false, raknare: "attgora" })`. Tar du bort
   `iMenyn: false` hamnar den under Översikt, och skalet börjar då hämta alla köer varje minut för
   räknaren. Bygg en lätt räkneändpunkt i backenden först.
8. **Får kön visa egna antal?** Beställningen säger att kön inte får upprepa översiktens nyckeltal. Kön
   har inga nyckeltal, men köernas rubriker och ringen visar antal, och två av dem är samma tal som på
   översikten (svar från leads, utkast att granska). "Svar från leads" räknas dessutom olika på de två
   sidorna (översikten: `sammanfattning.nya_svar`; kön: ohanterade leadsmejl i inkorgen).
9. **Notiser lovar mejl som inget skickar.** Ingen kod läser `notification_preferences`. Gäller dagens
   sida också. Bygg utskicket, eller säg på sidan att det inte finns.
10. **Kundbesök:** ska proxyn stoppa inställningsskrivningar, Ta över och Bocka av under kundbesök? I dag
    stänger bara vyerna dem. Utskick, medarbetarsvar och provanrop stoppas redan i proxyn.
11. **Läsrollen:** ska posten Testchatt döljas för läsrollen (beställningen säger det; i dag syns den i
    läsläge)? Läsrollen får ändra sina egna notiser, som IN-121 säger.
12. **Demon (5.22):** `/demo/crm`, demoförfrågningarna som ingen läser (personuppgifter), Duo-demon. De
    fyra frågorna står i `ui-steg-5-20.md`.
13. **Tvåstegsverifiering med tvånget på:** `app/crm/layout.tsx` stänger då hela CRM:et för en admin utan
    tvåfaktor, så inrullningen nås bara på dagens `/settings/tvafaktor`. Ingen inlåsning, men sektionen i
    CRM:et går då inte att nå när den behövs.
14. **Kunden och skrivande provanrop:** får kunden själv provköra ett anrop som ändrar data i sitt system
    (i dag: ja, efter en bekräftelse)?
15. **Det som stod kvar i din egen § 7 och i § 10:** admin-arbetsytor utan dagstak, "möte" som autonominivå,
    veckopotten, uppföljningar utan autopilot, Leads-kundens väg för API och egna listor, `/design-drafts`,
    villkorens två ofärdiga avsnitt.

### Luckor i backenden (inget är ändrat i `snajp-support/` utöver det stegen krävde)

| Lucka | Följd |
|---|---|
| `/support/oversikt` lämnar `drift` (modellnamn, tokens) till varje kund och läsroll | vyn döljer det, svaret bär det. E3 i STATUS, sedan oktober |
| `webbpool.dolj` tar bara bort `webbniva` och `webbrevision`: `lan`, `signal_detalj` och `source_name="webbpool"` går ut till kunder som inte får se bedömningen | CRM:et visar dem inte. **Sekretessen: rätta i backenden** |
| `_sok_fulltext` stammar orden två gånger (`to_tsvector`, sedan `to_tsquery('swedish')`) | ordet Testchatt blir `testch` och träffar aldrig. Rättningen ändrar rangen i varje kunds kunskapsbas |
| `drafts.approve` saknar sändlås (Iris har `_sandlas`) | två samtidiga godkännanden av samma supportsvar kan båda gå ut |
| `godkann_forslag` sätter status före artikeln skapas och saknar statusspärr | ett godkänt förslag utan artikel, eller två artiklar |
| PUT för agentinstruktionerna saknar versionskontroll, och bär inte vem som sparade | två admins skriver tyst över varandra |
| Ett mejl som flyttas tillbaka från Dolda läses inte om (`processa-om` hoppar över `klass_kalla="manuell"`) | det står som Ny utan utkast |
| Leveransutfallet för ett medarbetarsvar sparas inte | beskedet försvinner vid omladdning |
| `GET /inbox?status=` har taket 50 utan total | Att göra skriver "50+" |
| Ingen räkneändpunkt för Att göra, ingen källa för "målgruppen granskad" och "rösten ändrad", Möten mäts inte | räknaren är dyr, två steg i Kom igång kan inte bockas av |
| Ingen skrivväg för rollbyte eller att ta bort en medlem, ingen ändpunkt för en GDPR-begäran | Team och Dataskydd säger det |

Hela listan från fas 4 står i `docs/crm/STATUS-MIGRERING.md` ("Saknas i backenden").

---

## 5. Så fortsätter du

Samma arbetssätt som dina beställningar beskriver, med det som skilde sig på Sebbes dator:

- **Per steg:** en byggare, en granskare och en rättare, alla på Opus. Granskaren får commiten och raderna,
  inte byggarens slutsatser. **Hoppa inte över granskaren:** den hittade riktiga fel i varje steg, senast
  att Att göra kunde skicka ett tomt utkast och att dataskyddstexten lovade mer än skriptet gör.
- **Två spår.** Byggare och rättare delar en server (port 3111) och ett git-index, så de går en i taget.
  Granskaren läser bara och kan gå samtidigt som nästa byggare. Det halverar väntan.
- **Före push, själv:** hela `npm run type-check` (byggarna kör bara en avgränsad), `npm test`, hela
  `pytest` i `snajp-support/` när backenden rörts, och `python scripts/crm_forkontroll.py`.
- **En ny sida under `app/crm` kräver ett namn i `CRM_SIDOR`** (`snajp-support/app/tenants/snajp_hjalp.py`),
  annars faller backendens svit i Verify.
- **Efter en ändrad hjälpartikel:** `python scripts/hjalp_sokprov.py`. Det kör kundfrågorna mot svensk
  fulltext i en lokal Postgres på två sekunder och fångar att en ny artikel tränger undan en gammal.
- **En ny väg genom kundproxyn som skickar något ut ur Snajp** läggs i `UTSKICK_VAGAR` med rad i
  `tests/invariants/test_inv_sec_015.py`. Backenden läser sällan `is_test`.
- **Bilderna** tas med Python-Playwright mot förhandsvisningen. Mörkt läge är cookien `snajp.tema=morkt`.
  Kontrollera att Geist och Fraunces är laddade, annars är bilden ogiltig.
- **`AGENTS.md`** får ett block av `next dev` och ska inte committas.

---

## 6. Inte verifierat

- **Inloggat:** ingenting av `/crm` är kört mot en riktig session eller en riktig backend. Serverns 404 för
  plattformens sektioner, serveråtgärderna för Team och Notiser, utskicken från Att göra, kanalernas och
  integrationernas prov och kundbesökets spärrar är lästa i koden och prövade med tester.
- **Bilder som inte togs om** efter rättningar: `512-ny-bada-1440-morkt`, `512-ny-bada-390`,
  `512-ny-bada-390-morkt`, `512-ny-leads-utan-crm-1440` (visar de gamla veckotalen).
- **Verify startade inte för de två sista pusharna** (`0c61cd89` med översiktens rättningar, och toppen med
  Att göra och den här filen): GitHub skapade ingen körning alls, varken Verify eller pr-granskning, och
  ingen orsak syns. Kör om den från PR:en eller med en ny push innan du mergar.
  Senaste lästa körningen (`d1cef445`, inställningarna) var grön på allt utom gitleaks. Lokalt på toppen:
  hela typkontrollen 0 fel, 805 nodtester, 1 389 tester i roten, hela backendens svit och sökprovets 76
  frågor.

---

## 7. Slutläget 2026-12-02 natt: du tar över härifrån

Sebbe 2026-12-02: "när du är klar med detta så comiita, pusha och gör en pr till main och notera anton att han
tar över arbetet framåt". Sessionen byggde tre steg till efter att den här filen först skrevs, och stannade
sedan. **Inget pågår. Ingen session skriver i grenen längre.**

**Byggt efter § 1 till § 6 (granskat och rättat som de förra):**

| Steg | Vad | Commits |
|---|---|---|
| Delarnas översikter | dygnsbudget, körningar per vecka, per dag, överlämnade chattsamtal i `/crm/kundtjanst`, och Pågår nu i `/crm/iris` | `1ba2132b`, `4a1a328f` |
| Inloggning, återställning, onboarding | komponenter i `components/crm/app/konto/`, visade bara under `/forhandsvisning/crm-konto` | `ca3b4836`, `40e40ceb` |
| Installera som app och offline | menyval i arbetsytemenyn och en rad i banderollen | `9ae07f80`, `40e40ceb` |

Raderna 1 till 3 i tabellen i § 3 är alltså gjorda. **Kvar att bygga är raderna 4 till 9:** admin-översikten
med plattformsadmin i skalet, admin kunder, admin paket och logg, kvitton, demons luckor (STOPP) och växlingen.

**Det som tillkom till din lista i § 4:**

1. **Kostnaden i kronor visas inte i det nya.** Dagens översikt visar "Uppskattad kostnad" för kunden, räknad
   med `tokenkostnad()` i `lib/admin/halsa.ts` på listpriset för `gemini-3.6-flash`. Driften kör en annan modell
   (`docs/BESLUT.md` 2026-11-20 och 2026-11-22), testkörningarnas tokens räknas in, och kunden kan läsa talet
   som vad den ska betala. Avgör om kunden ska se ett kostnadstal, och rätta priset i `halsa.ts` (dagens app
   visar det felaktiga talet i dag).
2. **Veckonumren i dagens app blir fel från 2026-12-28.** `isoVecka` i `lib/admin/statistik.ts` flyttar till
   fredag i stället för torsdag: v1 i stället för v53, och varje vecka 2027 ett nummer för högt. Rättat i
   CRM:et (`lib/crm/isovecka.ts`, med tester), inte i dagens app (`Aktivitet.tsx`, `lib/demo/`).
3. **Förhandsinloggningen.** En publik sida som ser ut som Snajps inloggning och tar emot ett lösenord är en
   risk i sig. Den är märkt överst, svarar 404 i produktion (`arProduktion()` och `CRM_FORHANDSVISNING` i
   `app/forhandsvisning/crm-konto/layout.tsx`), bjuder inte in lösenordshanterare och kan inte nå en riktig
   ändpunkt. Webbläsarnas egna lösenordshanterare går inte att stänga av: märkningen och 404 är skyddet.
   **404 i produktion är inte sett**, bara belagt med test och läsning.
4. **Onboardingen säger "Byta paket går när som helst under Inställningar › Plan".** Ordagrant dagens text, men
   kunden kan inte byta själv: `bytPaket` kräver plattformsadmin och Plan öppnar ett mejl till Snajp.
5. **Den installerade appen öppnar `/dashboard`** (manifestets `start_url`), och dagens fasta installationsruta
   i rotlayouten syns också under `/crm`, bredvid det nya menyvalet. Båda hör till växlingen.
6. **Utan nät kan en del av appen som inte hunnit laddas ge helsidesfelet** (ChunkLoadError), sett i
   utvecklingsläget. Offlineraden hjälper inte där.
7. **Commit-kroken på Sebbes dator.** Windows programkontroll blockerar `bd.exe`, så beads-krokarna fäller
   varje commit. De sista commitsen är gjorda med `git -c core.hooksPath=/dev/null` på Sebbes ord; krokarna
   bär bara beads-integrationen. Inget i beads är uppdaterat för de här stegen.

**PR:erna.** PR 120 (`crm-arbete` mot `crm`) bär allt. På Sebbes ord finns också en PR mot `main` från samma
gren, så att releasen är din att granska och merga när du vill: grenen bär hela `main` och inga migrationer.
Mergar du PR:en mot `main` gäller § 4 punkt 3 till 5 direkt efteråt (autopiloten, genomgången som testkunden,
flaggorna, provperioden i databasen). **Verify behöver köras om först:** GitHub startade ingen körning för de
sista pusharna.

**Lokalt på toppen:** hela typkontrollen 0 fel, 870 nodtester, 1 413 tester i roten, sökprovets 76 frågor.
Backendens svit (5 407) kördes senast före de tre sista stegen, som inte rör `snajp-support/`.

**Bilder som inte togs om** efter rättningarna: ett tjugotal `517-`-bilder saknar förhandsradens märkning, och
`518-meny-installera-1440`. Listan står i STATUS-noten för stegen och i commiten `40e40ceb`.
