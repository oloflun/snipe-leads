---
name: bygg-om-app-efter-forlaga
description: "Bygg en ny svit eller flytta en hel befintlig app in i ett nytt gränssnitt med en annan produkt som förlaga, med alla funktioner kvar och utan att dagens app rörs. Använd när Anton säger 'bygg X med Y som förlaga', 'flytta hela appen till det nya gränssnittet', 'bygg ut resten av appen i den nya miljön', 'ett eget CRM/ärendesystem/adminverktyg som Z', 'paritet mot', 'migrera gränssnittet', eller när ett arbete är för stort för en session och ska drivas med byggare, granskare och rättare i följd. Gäller också på engelska: 'rebuild the app in the new UI', 'clone the feature set of', 'full parity with'."
version: 1.0.0
metadata:
  tags: [orkestrering, migrering, granssnitt, paritet, arbetsflode, granskning, handoff]
  category: process
---

# Bygg om en app efter en förlaga

Hur man tar ett arbete av storleken "en hel svit med en annan produkt som förlaga" eller "hela dagens
app i ett nytt gränssnitt" från beställning till granskad, sedd och överlämnad kod. Kokat ur Snajp CRM
(2026-11-25 till 11-28): 73 commits, 526 filer, 93 000 rader, fyra dygn, användningsgränsen nådd minst
fem gånger. Hela utvärderingen står i `references/retrospektiv-snajp-crm-2026-11.md`. Läs den en gång:
varje regel nedan kommer ur något som gick fel eller rätt där.

## When to Use

- Arbetet har ett MÅTT som går att räkna: en förlaga vars funktioner ska finnas, eller en befintlig
  app vars funktioner ska finnas kvar.
- Det ryms inte i en session, och flera agenter ska bygga efter varandra i samma kodbas.
- Ägaren ska kunna se läget utan att läsa kod, och arbetet ska kunna lämnas över mitt i.

Använd den INTE för en enskild vy, en funktion eller en omdesign av en sida. Då är den för tung.

## De sju sakerna som avgör utfallet

Kan du bara läsa en sak, läs det här.

1. **Lås formen innan du bygger bredd.** Bygg tre till fem nyckelvyer, låt ägaren döma dem, och skriv
   domen ordagrant överst i ett designkontrakt. Allt efter byggs UR kontraktet. I Snajp CRM byggdes
   version 1 utan kontrakt och underkändes som generisk: en dag gick förlorad.
2. **Måttet är en numrerad lista, inte en känsla.** Varje funktion får ett ID, en plats i det nya, en
   fas och ett läge. Byggaren redovisar ID för ID, granskaren svarar med ID:n som saknas.
3. **Ytan ska gå att se utan inloggning och utan databas, från första vyn.** En förhandsvisning som
   svarar på anropen i webbläsaren. Den bär alla bilder, all granskning och en deploy utan nycklar.
4. **Tre agenter per steg, i följd: byggare, granskare, rättare.** Granskaren får inte ändra något.
   Rättaren prövar varje fynd mot koden innan den rättar. En byggare i taget i samma arbetskatalog.
5. **Huvudagenten ser varje vy med egna ögon efter varje omgång.** Det går inte att lämna bort. I varje
   omgång hittades något som byggaren sett och låtit stå.
6. **Allt som ska överleva sessionen ligger i repot från dag ett:** beställningar, arbetsflödets skript,
   statusens data, hjälpskript. Sessionens scratchpad försvinner, och ett arbetsflöde går bara att
   återuppta i samma session.
7. **Säg vad grenen bär i varje rapport.** Ägaren trodde att grenen bar en tredjedel av det den bar.

## Procedure

### Fas 0: förutsättningar (en timme, hoppa aldrig över)

Kör och skriv ner svaren i en fil i repot (`docs/<projekt>/FORUTSATTNINGAR.md`):

1. **Maskinen.** Ledigt på systemdisken, ledigt virtuellt minne, antal kärnor. Under 10 GB ledigt:
   lägg byggcachen, nedladdat och paketcachen på en annan disk INNAN något byggs. Under 4 GB ledigt
   minne: en tung process i taget, avgränsad typkontroll, aldrig produktionsbygge lokalt.
2. **Kvoten.** Fråga ägaren hur mycket av veckans kvot arbetet får ta. Räkna med ungefär en miljon
   subagent-tokens och 40 minuter per steg (bygg, granska, rätta), plus huvudagentens granskning.
   Tolv agenter samtidigt tömde femtimmarsfönstret på under en timme: högst tre åt gången, helst i följd.
3. **En riktig testmiljö.** Går det att köra appen inloggad mot en backend med påhittad data, lokalt
   eller hos värden? Om inte: säg det till ägaren NU och bestäm vad som ersätter det. I Snajp CRM kördes
   aldrig en enda vy inloggat, och det är den största skulden som lämnades.
4. **Licensen** för förlagan, om kod eller bara beteende får användas, och vilka filer som inte får
   läsas alls. Ägarens val skrivs i beslutsloggen.
5. **Gränserna:** vad som aldrig får röras (dagens app, delad backend, produktionsdata), var allt arbete
   landar (en egen gren, aldrig standardgrenen), och att inget pushas utan ägarens ord.
6. **Grenplanen.** Ska arbetet delas i lager som kan slås ihop var för sig (kärna, flytt av dagens
   app, ändringar i delad kod)? Bestäm det nu. Att skära isär efteråt är dyrt.

### Fas 1: underlaget (läsare, parallellt i omgångar om tre)

Tre inventeringar, var och en som filer i `docs/<projekt>/underlag/`, en fil per område, varje rad med
ett ID och en källa (fil och rad, eller adress):

- **Dagens app** rad för rad: vad den gör, anrop, gränser, felmeddelanden, tomlägen, roll. Det här är
  det hårda kravet. Gör den HELT.
- **Förlagan** på bredden: områden och huvudfunktioner. Gå på djupet bara i det ägaren sedan väljer.
  I Snajp CRM lästes förlagan till 3 665 rader innan något valdes, och 2 319 är fortfarande inte
  gjorda: djupet kom för tidigt.
- **Det egna** som måste gälla: projektets regler, invarianter, sekretess, lokala standarder.

Varje läsare får en kontrolläsare som prövar ett urval rader mot källan. Där det gjordes ändrades var
åttonde prövad rad. Läsare kan köras på en lägre modell BARA med ägarens uttryckliga ja.

### Fas 2: lås formen

1. Skriv en designriktning i en mening och ett referenslås: vilka skärmar ur förlagan som är måttet.
2. Bygg verktygslådan och tre till fem nyckelvyer (lista, post, formulär, översikt) med påhittad data.
3. Mät mot referensens bilder, sida vid sida, i bred skärm och telefon, ljust och mörkt.
4. Visa ägaren. Vänta på domen. **Anta aldrig att tystnad är ett ja.**
5. Skriv domen ordagrant överst i `DESIGN-<projekt>.md` och märk dokumentet LÅST. Nya mönster läggs till
   under egna rubriker märkta "inte sett av ägaren än".

### Fas 3: måtten

- **Funktionslistan** (`MIGRERING-FUNKTIONSLISTA.md`): en rad per funktion i dagens app med kolumnerna
  ID, vad, plats och mönster i det nya, fas, backend (finns, saknas), läge. Plus navigeringen i det
  nya, tabellen "var varje gammal adress hamnar", nya mönster som måste byggas, ordningen, och
  sekretessreglerna med raderna de gäller.
- **Paritetslistan** mot förlagan: ID, läge (verifierad, byggd, delvis, inte gjord, avstår).
- **Förslagen till ägaren:** det förlagan har som dagens app saknar, numrerade, med en mening var.
  Ägaren svarar ja eller nej per nummer. Det blir kärnans omfattning.

### Fas 4: kärnan (backend först, sedan gränssnitt)

Backend i byggen om ett tema i taget (datamodell, API, synk, händelser), var och en med tester och en
granskning ur tre vinklar: rätthet, säkerhet och kundisolering, och regler. Migrationer additiva och
idempotenta, körda två gånger mot en riktig databasmotor innan de committas. API:t dokumenteras medan
det byggs. Gränssnittet byggs sedan mot det API som finns.

### Fas 5: bredden, ett steg i taget

Det här är huvuddelen. Mallarna ligger i `templates/`.

1. **Lägg det tvärgående i verktygslådan FÖRE första vyn:** skrivrätt (läsroll, kundbesök), språk,
   felkoder, fokus när en rad försvinner, regionen som säger upp utfall, navigeringen som ett register.
   Det som inte låg där från början blev en skuld i sju vyer.
2. **Skriv den gemensamma beställningen** (`templates/gemensam-bestallning.md`): uppdraget, läsordningen,
   gränserna, formen, reglerna, förhandsvisningen, kontrollerna, bilderna, commitreglerna, rapporten.
3. **Skriv en beställning per steg** (`templates/stegbestallning.md`): raderna (ID-spann och
   underlagsfil), facit för beteendet (dagens komponenter: beteendet, aldrig formen), vad som ska byggas
   numrerat, nya mönster utpekade, commit-raden. Ett steg är en vyfamilj, högst omkring hundra rader.
4. **Ordna stegen** så att det andra vilar på kommer först (skal, grindar, mönster), sedan det som
   återanvänder mest, och sist det som läser allt annat (översikter).
5. **Kör två steg per omgång** med arbetsflödet i `templates/arbetsflode-steg.js`: byggare, granskare,
   rättare, i följd, strukturerad rapport. Kräver ägarens ja till arbetsflöden med flera agenter.
6. **Efter varje omgång gör huvudagenten själv, i den här ordningen:**
   a. Läs rapporterna: inte byggda rader, saknas i backenden, inte verifierat.
   b. Kontrollera i journalen vilken modell som gjorde jobbet.
   c. Starta EN server, ta bilder av varje ny vy (bred ljus, bred mörk, telefon, läsroll, kundbesök)
      och LÄS dem. Rätta det som syns. Stäng servern.
   d. Avgränsad typkontroll och invarianterna.
   e. Committa rättningarna med sökvägar.
   f. Skriv in steget i status, beslut och design. Lägg det som gick fel i bild som en regel i den
      gemensamma beställningens avsnitt Lärdomar, så att nästa byggare gör rätt från början.
7. **En backend, ett API.** De nya vyerna anropar samma ändpunkter som dagens. Saknas ett fält eller
   en ändpunkt byggs det inte runt i klienten: det redovisas och samlas i en tabell.

### Fas 6: visa, lämna över

1. **Statussidan** för ägaren: varje krav med läge, vad som är kontrollerat och hur, vad som inte är
   gjort, och vad som väntar på ägaren. Generera den ur en datafil i repot.
2. **Egen deploy för grenen:** en TOM miljö med bara webbtjänsten, utan databas och utan nycklar, så
   att förhandsvisningen går att se. Aldrig en kopia av en miljö som bär kunddata.
3. **Handoffdokumentet** (`templates/handoff.md`): var allt finns, vad grenen bär i lager, vad som är
   verifierat och hur, vad som inte är det, vad som återstår i ordning, öppna beslut, arbetssättet,
   fällorna, och första timmen för den som tar över.

### Fas 7: växlingen (bara på ägarens ord)

Omdirigeringar från gamla adresser, det nya öppnat för kunder, dagens komponenter borttagna, kopierad
logik sammanslagen. Görs inte förrän allt i fas 5 är kört inloggat mot riktig backend.

## Filerna i skillen

| Fil | När |
|---|---|
| `templates/forutsattningar-och-matt.md` | Fas 0 och 3: förutsättningarnas tabell, funktionslistans kolumner, statusfilens rader, beslutsloggens två sorters poster |
| `templates/gemensam-bestallning.md` | Fas 5: det varje byggare läser först |
| `templates/stegbestallning.md` | Fas 5: en per steg |
| `templates/arbetsflode-steg.js` | Fas 5: byggare, granskare, rättare i följd, med rapportens och fyndens scheman |
| `templates/handoff.md` | Fas 6: överlämningens tio avsnitt |
| `references/retrospektiv-snajp-crm-2026-11.md` | En gång, före fas 0: vad som fungerade, vad som inte gjorde det, och tal att planera med |
| `references/exempel-snajp-crm/` | Ifyllda exempel: den gemensamma beställningen, två stegbeställningar och arbetsflödet som kördes |

## Regler för beställningar som håller

- **Peka, skriv inte om.** Beställningen pekar på underlaget, designkontraktet och förebildsfilerna.
  Byggaren läser dem själv.
- **Säg vad som är facit för vad.** Dagens komponent är facit för beteendet, designkontraktet för formen.
- **Mätbara krav slår omdömen:** "tabellens scrollWidth är lika med förälderns clientWidth i 1440",
  "ingen cell visar tre punkter medan en annan kolumn har tomrum", "ingen vågrät rullning i 390".
- **Rapporten har fält som tvingar fram ärlighet:** inte byggda rader med skäl, saknas i backenden,
  inte verifierat. "En lucka du redovisar är bättre än en du döljer."
- **Granskaren får ett scenario-krav:** varje fynd säger vad användaren gör och vad som då blir fel.
  Av 122 fynd i Snajp CRM avfärdades inget av rättarna.
- **Beslut som byggaren tar själv märks som byggarens** i beslutsloggen, inte som ägarens.

## Pitfalls

| Fälla | Vad som hände | Gör så här |
|---|---|---|
| Bygga bredd före en godkänd form | Version 1 underkänd, en dag förlorad | Fas 2 före allt annat |
| För många agenter samtidigt | Kvoten slut på en timme, arbetsflöden avbrutna mitt i | I följd eller högst tre. Skriv läget i en anteckning FÖRE en lång körning. Stoppa arbetsflödet när gränsen nås |
| Beställningar och skript i scratchpaden | Nära att gå förlorade vid sessionsslut | I repot från dag ett |
| Förhandsvisningens svar skrivna efter läsning | Svarens form är aldrig prövad mot backenden | Kontraktstest: validera svaren mot backendens schema, eller kör backenden mot minneslagring |
| Ingen testmiljö | Inget kört inloggat på fyra dygn | Fas 0 punkt 3 |
| Byggaren bedömer sina egna bilder | Kapade kolumner, knappar under vecket, vyrad på två rader, i varje omgång | Huvudagenten läser bilderna. Mätbara krav i beställningen |
| Tvärgående saker glöms | Läsroll saknas i sju äldre vyer | In i verktygslådan före första vyn |
| Dagens kod får inte röras | Logik kopierades i stället för att delas | Tillåt att ren logik flyttas till ett delat bibliotek tidigt, med ägarens ja |
| Grenen växer i tysthet | Ägaren trodde den bar en tredjedel | "Vad grenen bär" i varje rapport. Fråga innan omfånget vidgas |
| Paritetslistan åldras | Det som byggts står som inte gjort | Läs om området när ett bygge i det är klart, inte i efterhand |
| Statussidan lappas ur gamla källor | Skör kedja av textbyten | En datafil i repot, sidan genereras ur den |
| Heredoc till Python på Windows | `\n` blev radbrytning, skriptet föll | Skriv skriptet till en fil. Låt det avbryta om antalet träffar inte stämmer |
| `write_text` på Windows | CRLF i hela filen | `write_bytes(text.encode("utf-8"))` |
| Kvarlämnad utvecklingsserver | Nästa byggare faller | Stäng, döda porten, återställ genererade filer, efter varje bildomgång |
| `git add -A` i delad arbetskatalog | Risk att ta med någon annans filer | Alltid `git add <filer>` och `git commit -F <fil> -- <filer>` |
| Ägaren väntar på en fil | "Hallå, DOKUMENTET" | Skicka det som efterfrågats först, fortsätt arbetet sedan |

## Verification

Arbetet är på rätt spår när allt det här är sant, och det ska gå att visa:

- Designkontraktet bär ägarens dom ordagrant och är märkt låst.
- Varje byggt steg har: en commit från byggaren, en från rättaren, en från huvudagentens bildgranskning,
  och en rad i statusfilen med commits och öppna rader.
- Varje ny vy finns i bild i tre storlekar, plus läsroll och kundbesök.
- Typkontrollen och invarianterna är gröna efter sista commit, med tal.
- Journalen visar rätt modell för varje agent.
- Det som inte är verifierat står under en egen rubrik, i klartext, i handoffen.
- Grenen är ren, pushad dit ägaren sa, och inget ligger kvar bara i sessionens scratchpad.

## Changelog
- 2026-11-28 v1.0.0 — Första versionen, ur Snajp CRM (fyra dygn, 73 commits).
