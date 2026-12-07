# Instruktion till den byggande agenten (2026-12-04)

Uppdrag: bygg planen [`docs/PLAN-BUDDY-2026-12-04.md`](../PLAN-BUDDY-2026-12-04.md) till
måndag 2026-12-07. Sebbes agent bygger. Den här filen går före planens text där de
säger olika: tilläggen längst ned är Antons besked efter att planen skrevs.

Planen säger VAD som ska byggas, VAR i koden och HUR det ska bete sig. Den är inte
skriven ner till varje kodrad. Luckor får inte fyllas med antaganden.

## Arbetsordning, per paket, utan undantag

1. **Hämta och avgränsa.** `git fetch origin`, eget arbetsträd på D: ur
   `origin/development`, gren `buddy/<paket>`.
2. **Läs koden paketet pekar ut, hela funktionerna.** Radnumren i planen gäller commit
   `1c949e7c`. Stämmer de inte: leta upp rätt ställe och skriv ner det.
3. **Skriv paketets stegspec före första kodraden**, i `docs/plan-buddy/<paket>.md`.
   Varje steg anger filen, funktionen, exakt vad som läggs till eller ändras, testet som
   bevisar steget, och vad användaren ser. Allt planen inte täckte står under rubriken
   Agentens val, med skäl. Sebbe läser stegspecen innan du bygger.
4. **Stanna och fråga Sebbe, gissa aldrig, när:**
   - planen och koden säger olika,
   - ett steg kräver en ändring i en fil som ett annat spår äger (planens avsnitt 6),
   - en regel i `CLAUDE.md` eller en invariant i `ARCHITECTURE_INVARIANTS.md` skulle
     brytas,
   - något rör utkastens facit (INV-LEADS-UTKAST-002), webbplatsbedömningens sekretess
     eller produktionen.
5. **Test först.** Varje brist i planens avsnitt 4 återskapas i ett test som faller
   innan den rättas.
6. **Ett steg i taget.** Efter varje steg: paketets tester, avgränsad `tsc` och
   INV-COPY-001. En commit per steg.
7. **Se med egna ögon.** Allt som syns renderas i en förhandsvisning under
   `app/forhandsvisning/` och läses i bild, desktop och mobil, före commit.
8. **Push till `development` först när paketets "Klart när" är uppfyllt.** Kontrollera
   att jobbet `migrera` blev grönt. Aldrig `main`: releasen är Antons.
9. **Handoff per paket:** vad som byggts, varje test med utfall, bilderna, och varje
   avvikelse från planen.

## Ordning

1. P1, P2, P3 och smårättningarna i P8: det Buddy inte kan börja utan.
2. P10:s test med kundlista, P4, resten av P8, P7.
3. P6, P11.
4. P9, P12, skyddad lista och supportåtkomst i P10.

## Fasta regler

- Inga utskick i development. En lokal server pekas aldrig mot development-databasen
  (`python scripts/lokal_stack.py --apply`).
- Hemligheter skrivs aldrig ut. Saknad nyckel: skillen `api-key-setup`.
- Migrationer är additiva och idempotenta. Nummer per spår: A 184 till 189, B 190 till
  194, C 195 till 199, D 200 till 204.
- Varje ny lagringsmetod läggs i både Postgres-lagringen och minneslagringen som
  testerna kör mot.
- Varje text är tvåspråkig via `lib/i18n.tsx`. En ny funktion byggs in i den yta som
  finns. Allt som tar tid visar förlopp och utfall där det startades.
- Subagenter körs på samma modellklass som den som delegerar.
- Supabase och DeepSeek byggs aldrig in.

## Bestämt, får inte tolkas om

- Ett utskick för en kund går aldrig från plattformens adress (`SMTP_FROM`).
- Ett svar knyts till kund och tråd genom koden i svarsadressen, aldrig genom innehållet.
- Inget lead läggs till utöver beställningen (regel 24). Efterkontrollen ger kandidater.
- A och B behåller sina nuvarande promptblock. Facit ändras inte.
- Uteslutningslistan lagras skyddad som standard.
- Avsändardomänens namn läses ur en miljövariabel och hårdkodas aldrig.
- Kaspr och varje LinkedIn-källa byggs avstängda och slås inte på i den här omgången.

## Tillägg till planen (Antons besked 2026-12-04 kväll)

### A. Mejlvalet vid nästa inloggning (P2)

Antons ord: kunden ska promptas att lägga in sin mejlväg vid nästa inloggning, utskicken
ska inte kunna skapas innan det, och annars används ett alias på avsändardomänen.

1. Kunden får fältet `mejlval`: tomt, `egen_doman`, `inkorg` eller `snajp_adress`. Tomt
   för alla befintliga kunder.
2. När ägare eller admin loggar in och `mejlval` är tomt visas rutan "Välj hur ni
   skickar" över appen. Den går inte att stänga utan ett val. Följ ett befintligt mönster
   för en ruta som visas vid inloggning (leta upp det: `AutopilotForslag.tsx`,
   testlägets banderoll eller onboardingens omdirigering). Bygg inget nytt mönster.
3. Tre val, med en mening var om innebörd och tidsåtgång: egen domän (DNS-poster,
   fungerar med alla mejlsystem), koppla inkorgen (Gmail med app-lösenord, annan IMAP,
   Microsoft 365), Snajp-adress (klart direkt).
4. Tills guiden för egen domän eller inkorg är klar och kontrollerad skickas från
   kundens Snajp-adress, och rutan säger det.
5. Med tomt `mejlval` stoppas varje godkännande och köläggning av utskick, på alla
   vägar (knapp, API, autopilot), med kravet "Välj hur ni skickar". Kravet står i
   beredskapen (P1) och har ett par i `SPARR_KRAV`. Körningar, research och utkast går
   som vanligt.
6. Säljare och läsare ser inte rutan. De ser kravet på Godkänn-knappen, med texten att
   en admin behöver välja.
7. Microsoft 365 som kopplad inkorg kräver Antons app hos Microsoft. Saknas den visas
   valet som "kommer snart" med hänvisning till egen domän, aldrig som en trasig guide.
8. Ett gemensamt dagstak för alla utskick från Snajp-adresser, i en miljövariabel, lågt
   de första veckorna. En ny domän har inget rykte.
9. Test: en kund med tomt `mejlval` kan inte godkänna ett utkast på någon väg, och kan
   det efter valet.

Avsändardomänen köps av Anton (förslag `snajpmail.se`, annars `viasnajp.se`).
Svarsadresserna ligger på underdomänen `svar.`.

### B. Så identifieras och hämtas säljfakta (P7)

Läs först dagens flöde i `snajp-support/app/kb_skanning.py`: `genomsok`, `SYSTEMPROMPT`
och `_sanera_artikel`. Det nya flödet:

1. **Start.** Adressen från onboardingen plus adresser kunden lagt till. robots.txt och
   sitemap läses som i dag.
2. **Urval av sidor.** Varje länk får poäng efter ord i adressen och i länktexten.
   Säljprofilen sätter högst: tjänster, produkter, lösningar, erbjudande, priser, paket,
   kunder, case, referenser, bransch, om oss. Lägst: FAQ, villkor, retur, integritet.
   Startsidan tas alltid. Taket höjs från 20 till 40 sidor för säljprofilen. En kund med
   både Leads och Support får båda profilerna i samma hämtning.
3. **Hämtning.** Vanlig hämtning först. Ger sidan för lite text, eller är den ett
   JavaScript-skal, hämtas den med JavaScript. Text i dolda flikar och utfällbara block
   läses ur HTML:en, eftersom den finns i sidan fast den inte syns.
4. **Uttag.** Modellen får sidans text och adress och lämnar fakta i sex fasta slag: vad
   ni säljer, för vem, vilket problem det löser, bevis (kunder, case, siffror), pris och
   villkor, skillnad mot alternativen. Varje faktum bär sidans adress och ett ordagrant
   citat ur sidan som belägg.
5. **Kontroll i kod, inte av modellen.** Ett faktum vars citat inte står på sidan
   kasseras. Siffror som inte står på sidan kasseras, och pris kasseras när sidan saknar
   pris, som i dag.
6. **Knytning till produkt.** Varje faktum knyts till en av kundens produkter (P6) genom
   namnet, eller till hela företaget. Tjänster som inte finns bland kundens produkter
   föreslås som nya produkter.
7. **Lagring.** Som artiklar i kategorin `salj`, med slag, källa och produkt. Vid
   onboarding läggs de till direkt, märkta "från webbplatsen". Senare hämtningar ger
   förslag som kunden godkänner, och ett ändrat faktum visas bredvid det gamla.
8. **Luckorna visas.** Per produkt syns vilka av de sex slagen som saknas, med
   knapparna Lägg till sida och Skriv själv.
9. **Användning.** Iris får bara fakta för leadets produkt och de som gäller hela
   företaget (`context_pack._kb_salj`), inte hela kunskapsbasen.
10. **Test.** En sparad kopia av en riktig sajt med tjänstesida, flikar och kundcase ger
    fakta i minst fyra av sex slag, varje med citat som står i sidan, och inget faktum
    med påhittad siffra.

### C. Kaspr (P12): infrastrukturen byggs, källan slås inte på

Antons ord: bygg ut infrastrukturen och förbered raderna i integritetspolicyn, men vänta
med att lägga till Kaspr som källa tills det är driftsatt och provat i development.

- Brytaren finns men går inte att slå på i gränssnittet i den här omgången.
- Policytexterna i planen sparas som utkast i `docs/` och publiceras inte. Sajtens
  mening om LinkedIn (`lib/landningssidor.ts`) ändras inte.
- Anropet byggs mot Kasprs dokumentation (läs den, anta inga fält) och provas i
  development med ett fåtal profiler när nyckeln finns. Utfallet står i handoffen.
- Bara jobbadresser, aldrig privata.

### D. LinkedIn-inlägg via Apify (P9): undersök och bygg ett kostnadseffektivt flöde

Antons ord: undersök Apify-spåret och bygg ett bra, kostnadseffektivt flöde även för det.

Det som är känt, och det som inte är det:
- Kaspr lämnar inga bolagshändelser, bara kontaktuppgifter.
- Hos Apify finns färdiga skrapare som läser bolagssidors publika inlägg utan
  inloggning. Deras egna uppgifter går isär: någon anger högst tio inlägg per bolag,
  någon att inloggning krävs. Inget av det är provat av oss.
- ScrapeGraph används aldrig direkt mot LinkedIn.

Gör så här, i den här ordningen:

1. **Undersök före bygget**, och skriv fynden i `docs/plan-buddy/apify.md`:
   - vilka skrapare som läser bolagssidors inlägg utan inloggning och utan kundens eller
     vårt LinkedIn-konto (ett flöde som kräver en inloggad session väljs bort),
   - pris per körning och per bolag, och hur priset räknas,
   - vad som faktiskt kommer tillbaka: text, datum, länk till inlägget,
   - Apifys och skraparens villkor, och vem som står för insamlingen,
   - hur bolagets LinkedIn-sida hittas från bolagsnamn och webbplats (länken i sajtens
     sidfot är billigast och säkrast; en sökning är reserv).
2. **Mät innan något byggs färdigt.** Ta bolagen ur en riktig körning i development och
   mät: hur stor del som har en LinkedIn-sida, hur stor del som har ett inlägg de
   senaste 90 dagarna, och kostnaden per bolag med användbar händelse. Många små svenska
   bolag har en tom sida, så siffran avgör om källan är värd pengarna.
3. **Bygg flödet billigast först:**
   - bara för bolag som passerat Jev och ska bli leads (regel 2),
   - bara när de fria källorna inte gav någon händelse (platsannonser på org.nr,
     pressmeddelanden, bolagets egen nyhetssida),
   - bara när bolaget har en LinkedIn-länk på sin egen sajt,
   - ett anrop per bolag, svaret sparat i 30 dagar så att samma bolag inte betalas två
     gånger,
   - ett tak per körning och per kund och dygn, i samma mönster som kredittaket i
     `webbrevision.py`.
4. **Bara bolagets egna inlägg.** Inga personprofiler, inga kommentarer, inga namn på
   anställda. Det som sparas är inläggets text, datum och länk, som en händelse med
   källa (`prospects.handelser`).
5. **Bakom samma gränssnitt för källor** som övriga händelser, och bakom en brytare som
   är av. Brytaren slås inte på i den här omgången.
6. **Lämna underlaget för beslutet:** mätningen, kostnaden per användbar händelse, och
   vad som måste ändras i sajtens text och integritetspolicyn innan brytaren kan slås
   på. Beslutet är Antons.

### E. Autopiloten i Admin

Admin › Kunder får en kolumn som visar vilka kunder som har autopiloten på, så att det
går att se vem som får körningar innan `LEADS_AUTOPILOT` ändras.
