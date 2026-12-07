# Så skyddar vi er data

Underlag för att visa en kund, till exempel Buddy, hur deras data hålls isär från andra
kunders och vem hos Snajp som kan se den. Skrivet 2026-12-05 i planen P10
(`docs/plan-buddy/p10.md`). Det är ett internt underlag, inte ett avtal.

**Regeln för dokumentet:** varje påstående står i en egen punkt, och raden `Belägg:` under
den pekar på ett test eller en inställning i repot. `tests/test_skyddsunderlag.py` fäller
bygget om ett belägg pekar på en fil som inte finns eller ett test som inte finns i filen.
Det som inte går att belägga står under **Saknas**, inte bland påståendena.

Ett belägg skrivs `` `fil::testets namn` `` (ett namngivet test i filen) eller `` `fil` ``
(en inställning, en migration eller ett dokument). Databastesterna körs i CI-jobbet
`databastester` mot hela migrationskedjan, inte mot driftens databaser.

## Varje kund i sin egen del av databasen

- Backenden ansluter med en roll som inte kan gå förbi radnivåskyddet, och med en annan kund
  satt ger en direkt läsning av ett ärende noll rader.
  Belägg: `snajp-support/tests/db/test_rls_isolation.py::test_snajp_app_role_cannot_read_another_tenants_ticket_by_direct_id`; `scripts/verify_railway.py`
- Varje tabell med kundens id har radnivåskydd påslaget och minst en policy, och en policy
  som släpper allt (`using (true)`, också skriven med blanktecken eller parenteser) på en
  kundtabell fäller bygget om tabellen inte står i testet med skälet.
  Belägg: `snajp-support/tests/db/test_rls_tackning.py::test_varje_kundtabell_har_radnivaskydd_och_en_policy`; `snajp-support/tests/test_rls_tackning_tolkning.py::test_en_policy_utan_kundfilter_kanns_igen_i_alla_skrivsatt`
- Med en kund satt ser backenden ingenting ur en annan kunds prospekt, listor, listrader,
  skyddade summor, salt eller supportåtkomst, och ingen rad med en annan kunds id i någon
  annan tabell den får läsa (utom plattformens egna loggar, som står med skäl i testet).
  Vad som prövas på riktigt: den andra kunden får en rad i de sex uppräknade tabellerna
  och i varje annan kundtabell som testet kan fylla med minsta giltiga värden ur
  katalogen. En tabell det inte kan fylla (en vektorkolumn, en främmande nyckel till en
  tabell utan kund, en kontroll det inte kan tolka) hoppas över med skälet, och listan
  över prövade och överhoppade tabeller skrivs ut i CI-loggen vid varje körning. Testet
  fäller bygget om färre än tolv tabeller blir fyllda.
  Belägg: `snajp-support/tests/db/test_rls_tackning.py::test_approllen_ser_ingen_annan_kunds_rader`; `snajp-support/tests/test_rls_tackning_tolkning.py::test_minsta_varde_per_typ`
- Webbens databasroll har bara de rättigheter webben använder, och en ny tabell ger den inga.
  Belägg: `snajp-support/tests/db/test_snajp_web_rattigheter.py::test_snajp_web_har_inget_utover_listan`; `snajp-support/tests/db/test_snajp_web_rattigheter.py::test_nya_tabeller_ger_inte_webben_rattigheter`
- Adminytan läser åtta tabeller över alla kunder (migration 029). Varje sådan läsning står
  i ett register med skäl och varje fil som anropar den, och en ny läsning utan rad fäller
  bygget. Testet läser koden, inte databasen: det ser frågor på en anslutning direkt ur
  poolen (också via ett annat namn på poolen och utan `with`), med eller utan `public.`,
  citattecken och kommajoin, i lagringen och i varje annan fil som tar poolen ur den. Det
  ser INTE ett tabellnamn som byggs i koden (`f"from {tabell}"`) eller en hjälpfunktion som
  lämnar ut en anslutning ur poolen; sådana läsningar granskas för hand.
  Belägg: `snajp-support/tests/invariants/test_inv_sec_029.py::test_varje_oskopad_lasning_av_029s_tabeller_ar_registrerad`; `snajp-support/tests/invariants/test_inv_sec_029.py::test_varje_anropare_star_i_registret`; `snajp-support/tests/invariants/test_inv_sec_029.py::test_testets_blinda_flackar_star_skrivna`; `snajp-support/app/storage/oskopat.py`

## Era kunder får inga säljmejl från Iris

- Ett bolag i er kundlista kommer inte med i en körning, varken bland leads, i ringlistan,
  bland ej kvalificerade eller i webbpoolen.
  Belägg: `snajp-support/tests/leads/test_isolering_kundlista.py::test_inget_bolag_ur_kundlistan_kommer_ut_ur_korningen`
- Bolaget känns igen på organisationsnummer, på namn utan bolagsform och på webbplatsens
  domän. Allmänna adresser som gmail pekar inte ut ett bolag.
  Belägg: `snajp-support/tests/leads/test_upptagna_bolag.py::test_kundlistans_doman_faller_kandidaten_men_ett_leads_doman_gor_det_inte`; `snajp-support/tests/leads/test_upptagna_bolag.py::test_domannyckeln_ur_webbadress_och_epost_och_aldrig_for_allmanna_domaner`
- Spärrade organisationsnummer och domäner hålls utanför redan i körningen, inte först vid
  utskicket.
  Belägg: `snajp-support/tests/leads/test_upptagna_bolag.py::test_sparrat_organisationsnummer_och_sparrad_doman_ar_upptagna`
- Ett lead som läggs i kundlistan efter att utkastet godkänts får inget utskick, och går
  listan inte att läsa väntar utskicket i stället för att gå iväg.
  Belägg: `snajp-support/tests/leads/test_sandsparr_kundlista.py::test_ett_lead_som_sedan_laggs_i_kundlistan_far_inget_utskick`; `snajp-support/tests/leads/test_sandsparr_kundlista.py::test_gar_kundlistan_inte_att_lasa_vantar_utskicket`
- En annan kunds kundlista påverkar inte er körning, och er kundlista når aldrig en annan
  kunds lista ur webbpoolen.
  Belägg: `snajp-support/tests/leads/test_isolering_kundlista.py::test_en_annan_kunds_kundlista_paverkar_inte_korningen`; `snajp-support/tests/leads/test_webbpool.py::test_mottagarens_kundlista_haller_bolaget_utanfor_veckolistan`

## Den skyddade kundlistan

- Bolagens namn, organisationsnummer och webbadresser lämnar aldrig er webbläsare: den
  räknar kontrollsummor, och servern vägrar ett anrop som bär klartext.
  Belägg: `lib/leads/uteslutning.test.ts::summorna är 64 hextecken och bär aldrig klartexten`; `snajp-support/tests/leads/test_skyddad_lista.py::test_klartext_tas_aldrig_emot`
- Databasen vägrar spara något annat än summor i listans tabell.
  Belägg: `snajp-support/tests/db/test_skyddad_lista_db.py::test_tabellen_vagrar_klartext_och_webbrollen_har_ingen_rattighet`
- Webbläsaren och servern räknar samma summor ur samma provvärden, så att en kund i listan
  inte slinker igenom för att två program räknat olika.
  Belägg: `lib/leads/uteslutning.test.ts::vektorerna: webbläsaren räknar serverns summor`; `snajp-support/tests/leads/test_skyddad_lista.py::test_provvektorerna_ger_samma_nycklar_och_summor_som_webblasaren`
- Nyckeln (saltet) är er egen, ligger i en egen tabell skild från summorna och kan inte
  bytas av backenden.
  Belägg: `db/migrations/20261205200000_200_skyddad_uteslutningslista.sql`; `snajp-support/tests/db/test_skyddad_lista_db.py::test_tabellen_vagrar_klartext_och_webbrollen_har_ingen_rattighet`
- En annan kund ser varken er lista, er nyckel eller får träff på era bolag.
  Belägg: `snajp-support/tests/leads/test_skyddad_lista.py::test_en_annan_kund_ser_varken_lista_salt_eller_traff`; `snajp-support/tests/db/test_skyddad_lista_db.py::test_skyddad_lista_mot_schemat_och_radnivaskyddet`
- Listan kan inte läsas rad för rad eller exporteras, inte heller av Snajp i adminytan.
  Belägg: `snajp-support/tests/leads/test_skyddad_lista.py::test_en_skyddad_lista_kan_varken_laesas_fyllas_med_klartext_eller_lamna_kunden`
- Summorna skrivs aldrig i loggarna.
  Belägg: `snajp-support/tests/leads/test_skyddad_lista.py::test_summorna_skrivs_aldrig_i_loggen`
- Listan kopieras aldrig till vår testmiljö.
  Belägg: `tests/test_railway_synk.py::test_den_skyddade_uteslutningslistan_speglas_aldrig`
- Frågan "står bolaget på listan?" tar ett bolag åt gången, så att den inte går att använda
  för att pröva många bolag i ett anrop.
  Belägg: `snajp-support/tests/leads/test_skyddad_lista.py::test_fragan_tar_bara_ett_bolag_i_taget`
- Snajps personal kan inte ladda upp eller ändra listan under ett kundbesök, och demokontot
  kan det inte heller.
  Belägg: `snajp-support/tests/leads/test_skyddad_lista.py::test_demonyckeln_och_kundbesoket_nekas`
- Vad skyddet inte är: den som har både er nyckel och summorna kan pröva om ett visst bolag
  står på listan. Det är så Iris hoppar över era kunder utan att ni är inloggade. Listan går
  inte att läsa ut ur databasen, en säkerhetskopia eller testmiljön utan nyckeln, men den som
  har full åtkomst till produktionsdatabasen kan räkna. Texten till er säger detsamma.
  Belägg: `docs/plan-buddy/p10.md`; `lib/crm/iris/skyddad.ts`

## Supportåtkomsten: ni avgör om vi får öppna er arbetsyta

- Ni öppnar åtkomsten för 1, 7 eller 30 dagar och stänger den när ni vill, under
  Inställningar › Säkerhet. Tiden går ut av sig själv.
  Belägg: `snajp-support/tests/api/test_sakerhet.py::test_kunden_slar_pa_och_av`; `snajp-support/tests/api/test_sakerhet.py::test_tiden_gar_ut`
- Bara ni kan ändra den. Snajp kan inte ge sig själv åtkomst, inte under ett kundbesök och
  inte med demokontot, och en annan kund kan inte ändra er.
  Belägg: `snajp-support/tests/api/test_sakerhet.py::test_bara_kunden_sjalv_andrar`; `snajp-support/tests/api/test_sakerhet.py::test_en_kund_styr_inte_en_annans`; `snajp-support/tests/db/test_supportatkomst_db.py::test_kunden_satter_atkomsten_och_en_annan_kund_nar_den_inte`
- När spärren är påslagen nekas Snajps personal att öppna er arbetsyta och att läsa er
  inkorg, era utkast och ert leadsunderlag i adminytan, tills ni öppnat åtkomsten. Kan
  frågan inte ställas blir svaret nej.
  Belägg: `snajp-support/tests/api/test_sakerhet.py::test_flaggan_pa_adminvagarna_nekas_tills_kunden_tillater`; `lib/snajp/supportatkomst.test.ts::flaggan på: kundens val avgör`; `lib/snajp/supportatkomst.test.ts::flaggan på: en fråga som inte går att ställa nekar`; `snajp-support/tests/db/test_supportatkomst_db.py::test_fragan_svarar_bara_en_plattformsadmin_och_bara_medan_tiden_galler`
- **Spärren är av i dag** (flaggan `SUPPORTATKOMST_KRAVS`). Ni kan redan öppna och stänga
  åtkomsten och se loggen, men ingenting nekas förrän flaggan slås på. Texten i
  Inställningar › Säkerhet säger det.
  Belägg: `snajp-support/tests/api/test_sakerhet.py::test_flaggan_ar_av_som_standard`; `lib/snajp/supportatkomst.test.ts::flaggan är av som standard, och bara 1 eller true slår på den`; `DEPLOY.md`

## Åtkomstloggen: ni ser när vi läst

- Varje anrop till adminytans vägar skrivs i åtkomstloggen: vem hos Snajp, när, vilken kund
  och vilken väg. Aldrig frågesträng, innehåll eller svar.
  Belägg: `tests/invariants/test_inv_sec_013.py::test_varje_adminroute_gar_genom_require_master_key`; `tests/invariants/test_inv_sec_013.py::test_ett_masteranrop_ger_en_rad_utan_innehall`
- Under ett kundbesök skrivs varje läsning och ändring i er arbetsyta som en egen rad, med
  vägens mall och utan id, adresser eller frågesträng. Ett anrop som nekas ger ingen rad.
  Belägg: `lib/snajp/kundbesokslogg.test.ts::raden bär metoden och ruttens mall, aldrig id eller frågesträng`; `lib/identitet-proxy.test.ts::ett kundbesök ger en rad i kundens åtkomstlogg, med ruttens mall`; `lib/identitet-proxy.test.ts::ett anrop som nekas under kundbesöket når aldrig backenden och ger ingen rad`; `snajp-support/tests/db/test_supportatkomst_db.py::test_kundbesokets_lasningar_loggas_och_kunden_ser_dem_utan_admin`
- Ni ser era egna rader under Inställningar › Säkerhet. Där står "Snajp support", inte
  namnet på personen: namnet finns hos oss om ni frågar.
  Belägg: `snajp-support/tests/api/test_sakerhet.py::test_kunden_ser_sina_rader_utan_adminens_id`
- Backenden kan inte skriva, ändra eller radera i loggen utom genom loggens egen funktion,
  webben har ingen rättighet på tabellen, och raderna gallras efter 365 dagar.
  Belägg: `snajp-support/tests/db/test_adminlogg.py::test_appen_kan_inte_skriva_om_loggen`; `snajp-support/tests/db/test_snajp_web_rattigheter.py::test_snajp_web_har_inget_utover_listan`; `snajp-support/tests/db/test_adminlogg.py::test_gallringen_tar_bara_aldre_atkomstrader`

## Snajps administratörer

- Tvåstegsverifiering finns för plattformsadmin. Hemligheten lagras krypterad och
  återställningskoderna bara som summor.
  Belägg: `lib/auth/tvafaktor-krypto.test.ts::krypteringen åt båda hållen`; `lib/auth/tvafaktor-krypto.test.ts::hashen: normaliserad, nyckelbunden och utan klartext`; `snajp-support/tests/db/test_tvafaktor.py::test_inrullning_bara_for_plattformsadmin_och_egen_rad`
- **Tvånget är av i dag** (flaggan `SNAJP_ADMIN_KRAVER_TVAFAKTOR`): en admin som slagit på
  tvåstegsverifieringen måste ange koden, men ingen tvingas. När flaggan slås på når en admin
  utan tvåstegsverifiering bara inrullningen.
  Belägg: `lib/auth/tvafaktor-krypto.test.ts::tvånget är av som standard (Antons beslut)`; `lib/auth/tvafaktor-inrullning.test.ts::sektionen öppnas för en admin som stoppas av tvåfaktorkravet`; `DEPLOY.md`

## Språkmodellen

- Där data är riktig går språkmodellen genom Google Vertex AI inom EU. Saknas servicekontot
  stannar tjänsten i stället för att skicka till Googles konsumenttjänst.
  Belägg: `snajp-support/tests/invariants/test_inv_data_004.py::test_gemini_utan_servicekonto_falls_dar_data_ar_riktig`; `snajp-support/tests/invariants/test_inv_data_004.py::test_lifespan_dor_innan_databasen_oppnas`

## Saknas

Det här finns inte, eller går inte att belägga i repot. Det ska inte sägas till en kund som
om det fanns.

- **Säkerhetskopian av produktionen.** Det finns ingen prövad återläsning, och Railways
  besked om var säkerhetskopiorna ligger saknas (`docs/registerforteckning.md`, avsnitt C).
- **Det signerade biträdesavtalet.** Railways DPA var inte signerad 2026-11-17, och att
  kundernas biträdesavtal är signerade går inte att se i repot.
- **Undantaget i migration 029 är inte stängt.** Adminytan, schemaläggaren, gallringen
  och konverteringen av en testkund läser tabellerna utan kund. Kundens egna vägar
  (utkastets underlag och V2-utkastet) läser sedan 2026-12-06 i kundens omfång. För att stänga undantaget ska varje läsning i
  `snajp-support/app/storage/oskopat.py` skrivas om till en databasfunktion med egna
  rättigheter och 029:s policyer tas bort, med ett test per läsning som visar att den inte
  ger noll rader efteråt.
- **Plattformens notiscenter** (`platform_events`) läses av backenden över alla kunder
  oavsett vilken kund som är satt (migration 026, `using (true)`). Ingen kundväg läser
  tabellen i dag, men radnivåskyddet hindrar det inte.
- **Båda spärrarna är av:** supportåtkomsten och tvånget på tvåstegsverifiering. Vad som ska
  vara gjort innan de slås på står i `DEPLOY.md`, Isoleringens flaggor.
- **Rollerna hos er.** I dag kan alla i arbetsytan utom läsrollen ändra supportåtkomsten.
  Att bara ägare och admin ska kunna göra det kommer med rollerna (planen P11).
- **Agentsajterna under ett kundbesök.** Överlämningen till bokförings-, leads- och
  supportsajten skrivs i loggen, men inte de anrop agentsajten sedan gör.
- **Testmiljön är en spegel av produktionen.** Development bär riktiga kunders data
  (utom skyddade kundlistor och några tabeller som aldrig speglas), med samma sekretess som
  produktionen men med fler som arbetar i den.
- **Läsbara kundlistor räknas inte om.** En kundlista som laddades upp läsbar före den
  skyddade finns i klartext tills ni laddar upp den på nytt som skyddad och raderar den
  gamla.
- **Driftens databaser är inte avlästa.** Testerna går mot en databas som byggs ur
  migrationerna. Att rättigheterna och policyerna i produktionen är desamma är inte prövat
  (`docs/compliance/datamangder.md`, Avgränsning).
- **Lagringstiderna är inte beslutade**, och den automatiska gallringen är avslagen i drift
  (`docs/compliance/datamangder.md`, avsnitt 2).
