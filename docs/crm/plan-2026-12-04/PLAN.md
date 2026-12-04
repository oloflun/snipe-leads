# Plan 2026-12-04: CRM-sviten, mötena, de fem felen och hjälpagenten

**Till:** Anton. **Från:** Antons session (Claude). **Läge:** förslag. Ingenting här är byggt, och inget byggs
innan Anton sagt ja per del.

Planen bygger på fyra underlag i samma mapp, skrivna av läsande utredare och stickprovade mot koden av
huvudagenten. Varje påstående om koden har fil och rad där.

| Underlag | Innehåll |
|---|---|
| `underlag-1-borttaget-och-twenty.md` | Vad som dolts eller tagits bort sedan versionen med kanban-tavlan, och allt från Twenty som inte kom med |
| `underlag-2-moten-kalender-svit.md` | Var ett möte uppstår och syns i dag, kalendern som saknas, och CRM-sviten som grund |
| `underlag-3-fem-fel.md` | Grundorsaken till de fem felen från genomgången 2026-12-03 |
| `underlag-4-hjalpagenten-och-kodgrafen.md` | Hjälpagentens insyn, en graf över kodbasen i kunskapsbasen, och hotbilden |

Antons beställning står ordagrant sist i dokumentet.

---

## 1. Svaret på frågan om kanban-tavlan: ingenting är borttaget

Bolag, Personer, Affärer med kanban-tavlan, Uppgifter, Synk, Spärrar och Utvecklare finns kvar i koden,
och affärens panel har samma flikar och fält som på bilden. Du ser dem inte i `development` av ett enda
skäl: de sju vyerna visas bara för en arbetsyta som har tillägget **Snajp CRM**, och din adminarbetsyta har
det inte. Bilden med tavlan kom från förhandsvisningen, som alltid svarar att tillägget finns.

**Så ser du dem i dag:** Admin › Kunder › din arbetsyta › fliken Agentprofil och tillägg › Tillägg › slå på
Snajp CRM. Det slår igenom inom en minut. Utan tillägget visar `/dashboard/affarer` en sida som säger var
det slås på.

**Det som faktiskt är borta ur sidofältet** sedan den versionen: länken Till arbetsytan (det finns ingen
gammal arbetsyta att gå tillbaka till sedan 2026-12-03), synkkortet (ersatt av rutan för det som pågår) och
den publika sidan `/demo/crm` (ditt beslut 2026-12-03). Hjälp och fel ligger i arbetsytans meny.
Hela tabellen, 20 rader: underlag 1, del A.

**En samlad kundbild finns delvis.** Bolagets panel har fliken Historik, som visar CRM:ets händelser
tillsammans med bolagets leads, mejl, svar, samtal och supportärenden. Det som saknas är en helsida för
ett bolag, en flik där en mejltråd går att läsa, och allt som rör möten och kalender.

## 2. Det från Twenty som inte kom med

Underlag 1, del B, har en tabell per område med paritetslistans nummer. Sammanfattat:

| Område | Inte gjort, av rader i paritetslistan | Det som saknas, i korthet |
|---|---|---|
| Mejl, kalender, synk | 317 av 347 | Mejlsynk per användare, kalendersynk, mötesskapande, trådar på postsidan |
| Arbetsflöden och automationer | 270 av 291 | Regelbyggare: "när X händer, gör Y" |
| AI-agenter och färdiga appar | 259 av 271 | Twentys egna agenter och appar (Snajp har Iris och supportagenten i stället) |
| Dashboards och diagram | 154 av 192 | Egna diagram och paneler som användaren bygger |
| Övriga sju områden | se underlaget | Egna objekt, grupperade vyer, favoriter, roller per fält, dubblettsammanslagning med flera |

**Motiveringarna.** För nästan allt i de fyra första raderna finns **ingen motivering nedskriven**.
Paritetslistan märker dem "ej planerad", vilket enligt listans egen definition bara betyder att planen
saknar en fas, inte att någon valt bort dem. Jag hittar inget beslut från dig om kalender eller möten. De
motiveringar som finns är citerade i underlaget, till exempel att historiken med flit inte visar värden
och att berikning bara får ske på bolagsnivå. Stickprovet visar också att listan släpar: 4 av 13 prövade
rader underskattade vad som finns.

**Mitt förslag om vad som ska tas in nu:** möten och kalender (avsnitt 3), mejltråden som flik på bolaget
(trådarna finns redan hos Iris och supporten), och bolaget som helsida. Arbetsflöden och egna dashboards
väntar: de är stora, och Översikten och Iris autonominivåer täcker i dag det mesta av behovet.

## 3. En samlad CRM-svit med möten och kalender

### Läget i dag, som förklarar det du såg

- **"Möte bokat" betyder i dag "positivt svar".** När Iris klassar ett svar som positivt sätts leadet till
  Möte av sig självt. Svaret "Imorgon förmiddag funkar mellan 09:30 - 12:00" blev Möte bokat utan att
  något möte fanns.
- **Ingen tid sparas någonstans.** Klassningen läser bara ut ett datum för svar av typen Återkom.
- **Mejlet om ett positivt svar går till Snajp, inte till kunden.** Kunden får bara en notis i appen.
- **Autonominivån "Till bokat möte" gör samma sak som "Första kontakten".** Iris har inga verktyg för att
  boka.
- **Det finns ingen kalender**: ingen vy, ingen koppling, ingen tabell för kommande möten.
- **Kopplingarna som finns räcker inte.** Inloggningen med Microsoft och Google begär inga
  kalenderbehörigheter, och Teams- och Slack-botarna är supportkanaler.
- **Lead och CRM-bolag är två världar** som bara möts vid läsning, på organisationsnummer eller domän. Det
  finns två uppgiftstabeller, en för Iris och en för CRM:et.

### Förslaget, i fyra steg som vart och ett går att leverera för sig

Regeln "en ny funktion byggs in i den befintliga ytan" styr: Översikten har redan talet Möten bokade och
listan Väntar på dig, och det är där mötena ska synas först.

| Steg | Vad kunden får | Vad det kräver |
|---|---|---|
| **M1. Mötet blir en post** | Steget delas i "Vill boka möte" och "Möte bokat". Iris läser ut tiderna prospektet föreslår, en människa bekräftar en tid i tråden, och mötet finns sedan på leadet, bolaget, affären och Översikten, med en kalenderfil (ICS) i bekräftelsen | Datamodell för planerade möten, ändrad stegmodell, klassningen läser ut tider. Inga nya kopplingar. Bekräftelsen är ett utkast som godkänns, som i dag |
| **M2. Kalendern i sviten** | En vy Kalender under Kunder, bredvid Uppgifter: möten, uppgifter med förfallotid, Återkom-datum och ringlistans nästa samtal på samma tidslinje | Bara läsning av det som finns efter M1. Vecka, månad och lista, bred och telefon |
| **M3. Kundens egen kalender** | Användaren kopplar Microsoft 365 eller Google. Iris föreslår lediga tider i utkastet och skapar händelsen med Teams- eller Meet-länk när människan godkänner | Inloggning per användare med lagrade nycklar (finns inte i dag), nya underbiträden i avtalen, kundens administratör måste samtycka. Behörigheterna ska kontrolleras mot leverantörernas dokumentation: utredaren hade ingen nätåtkomst |
| **M4. Bokning utan handpåläggning** | På nivån "Till bokat möte" skickar Iris själv förslaget och inbjudan | Ditt beslut: i dag gäller att uppföljningsmejl alltid är utkast som en människa godkänner (Leads-regel 17) |

**Om Slack:** jag tror inte att Slack går att schemalägga ett möte i, bara skicka ett meddelande med en
länk. Det är ett antagande som ska kontrolleras. Rimligast är att Slack och Teams används för **notisen**
om att ett möte är bokat, och att själva mötet är ett Teams- eller Meet-möte i kalendern.

### Sviten som helhet

- **Menyn:** en grupp för kundhanteringen med Bolag, Personer, Affärer, Uppgifter och Kalender, och Synk,
  Spärrar och Utvecklare kvar under Data. Det är dagens grupp Kunder plus en post.
- **Bolaget som helsida** med flikarna Översikt, Personer, Affärer, Möten, Mejl, Historik och Filer, så att
  en kund går att följa på ett ställe.
- **Översikten** visar de närmaste mötena och det som hänt senast hos kunderna, i de paneler som redan
  finns.
- **Lead blir kund:** ett lead som bokar möte blir ett bolag i CRM:et med en affär i steget Möte bokat.
  Det är ett beslut som stått öppet sedan 2026-11-26.

## 4. De fem felen

Fyra av fem finns likadant i `main` i dag. De hindrar alltså inte bytet till det nya gränssnittet.

| # | Fel | Grundorsak | Finns i main | Rättningen rör |
|---|---|---|---|---|
| 1 | Svaret till Allshares blev svenskt | Chatten följer kundens språk, men mejlvägen har ett absolut krav på svenska och klär svaret i svensk hälsning och signatur. Tillägget Engelsk agent styr ingenting | Ja | Mejlvägen får chattens språkregel. Prompt och kod, så den ska mätas med en evalsvit |
| 2 | Skriv om saknar beskrivning | Knapparna har inget fält för beskrivning. Supports tre får samma mening, Leads åtta ingen | Ja | Ett tips per knapp. Underlaget har vad varje knapp gör på riktigt och ett textförslag |
| 3 | Mejlet om provperioden eskalerades inte | Inga regler känner till mejl om kundens eget konto hos en leverantör, mejlvägen skickar ingen notis när den eskalerar, och Snajps egna påminnelser saknar märkningen som stoppar automatiska mejl | Ja | En regel för faktura, förfallodag, provperiod och uppsägning, en notisväg till kunden (finns inte i dag), och märkning av egna utskick |
| 4 | Kontaktpersonen byttes inte när Henrik svarade | Avsändaren av ett svar sparas aldrig, bara texten. Nästa utkast går till den ursprungliga kontakten, och en avregistrering spärrar fel adress | Ja | Avsändaren sparas, den som svarar blir en person på bolaget, och svar och spärrar gäller den adressen |
| 5 | Sidor ser tomma ut medan de laddar | Laddningsskeletten finns men syns knappt: de ritas med ungefär 2 % bläck | **Nej, bara i det nya** | Ett värde i temat. Väntetiden i sig är inte mätt |

**Fel 4 är mer än ett skönhetsfel:** en avregistrering från den som svarade spärrar i dag fel adress. Det
bör gå först av de fyra.

**Fel 5 är det enda som hör till det nya gränssnittet.** Det är en liten ändring, men den syns i varje vy.
Du har sagt att inget nytt ska påbörjas före mergen, så den står som första punkt efter den, om du inte
vill ha den med.

## 5. Hjälpagenten: se vad kunden ser, och förstå vad allt gör

### Två saker som avgör hur det ska byggas

1. **Hjälpens kunskapsbas ska räknas som läsbar för en utomstående.** Vem som helst kan skapa ett konto
   utan mejlverifiering och nå hjälprutan, och inget hindrar agenten från att återge en artikel ordagrant.
   Det du lägger i hjälpens kunskapsbas kan alltså läsas av den som anstränger sig. Slutsatsen är enkel:
   **koden ska aldrig ligga där.** En grind framför koden är svagare än att koden inte finns.
2. **Alla kunders hjälpsamtal ligger under en och samma kund**, `snajp-hjalp`. Allt som läggs i hjälpens
   fråga hamnar i en gemensam hög av ärenden och spår. Det är skälet till dagens regel att hjälpen aldrig
   går under kundens nyckel.

### Förslaget: tre nivåer, där de två första ryms inom dagens regler eller nära dem

| Nivå | Vad agenten kan | Vad det kräver |
|---|---|---|
| **H1. Var kunden står och vad som gäller** | "Knappen är grå för att du har läsrollen", "Kvitton ingår inte i ert paket", "du har nio provkörningar kvar i dag". Agenten vet sidan, fliken, paketet, rollen och testläget | Servern bygger lägesbilden ur sessionen. Ingen regel skrivs om |
| **H2. Vad som står på skärmen, utan persondata** | "Din senaste körning stannade på 34 av 100 för att kredittaket nåddes" | En enda läsväg i kundens namn med en lista över tillåtna fält: antal, lägen och felkoder, aldrig namn, adresser eller mejltext. Regeln om kundens nyckel skrivs om med just det undantaget |
| **H3. Full insyn i kundens data** | Frågor om enskilda leads och ärenden | Regeln upphävs för hjälpen, en ny behandling i registerförteckningen och biträdesavtalet, och troligen att hjälpsamtalen flyttas till varje kunds egen kund. En annan arkitektur |

### Grafen över kodbasen: två grafer ur samma källa

- **Funktionsgrafen, för hjälpagenten.** Varje vy, knapp, läge, gräns och felkod, och hur de hänger ihop,
  skriven på användarens språk. Den genereras ur appens egna register (vyerna, inställningarna,
  felkoderna, omdirigeringarna, testlägets kontrakt) och läggs som artiklar i hjälpens kunskapsbas.
  Kunskapsbasen är en platt artikeltabell, så relationerna skrivs ut som hänvisningar i artiklarna. Ingen
  kod, inga filnamn, inga ändpunkter.
- **Kodgrafen, för den kodande agenten.** Filer, anrop och ändpunkter. Den hör hemma hos den agent som
  bara arbetar efter att en människa hos Snajp godkänt ett underlag (dagens regel 2), aldrig i hjälpens
  kunskapsbas och aldrig nåbar för en kund.

**Så hålls den aktuell och säker utan handarbete:**
- Grafen byggs av ett skript vid varje bygge, och ett test fäller när en vy eller knapp bytt namn utan att
  grafen följt med. Mönstret finns redan för CRM-artiklarna och för API-beskrivningen.
- En spärr som fäller bygget om en artikel innehåller något ur en förbjuden lista: nycklar,
  miljövariabler, filnamn, ändpunkter, säkerhetsgrindarnas detaljer, webbplatsbedömningen, andra kunders
  namn, interna priser och marginaler. En lista över tillåtna källor, aldrig undantag för att komma runt
  spärren.
- De stora dokument som skulle kunna vara källa är inaktuella (funktionslistans 1 306 rader står alla som
  inte gjorda och pekar på `/crm`), så grafen ska byggas ur koden, inte ur dem.

**Min bedömning:** H1 och funktionsgrafen först. Det ger "vilken sida den befinner sig på" och "förstå
exakt vad allting gör" utan att någon kunds data lämnar kundens egen kund och utan att något i
kunskapsbasen behöver vara hemligt. H2 sedan, när funktionsgrafen visat sig hålla. H3 bara om du
uttryckligen vill ha det, för det är ett dataskyddsbeslut och inte ett bygge.

## 6. Besluten jag behöver, med mitt förslag

| # | Fråga | Mitt förslag |
|---|---|---|
| 1 | Ska Snajp CRM slås på för din egen arbetsyta nu, så att du ser tavlan | Ja, du gör det själv i admin |
| 2 | Ska skeletten (fel 5) rättas före mergen eller direkt efter | Direkt efter, enligt ditt besked om att inget nytt påbörjas |
| 3 | Ska "Möte bokat" betyda att en tid är bestämd, med ett eget steg för "Vill boka möte" | Ja |
| 4 | Vem hos kunden ska få veta om ett positivt svar, och hur | Kundens användare med mejl och notis, och Snajp som i dag |
| 5 | Ska ett bokat möte göra leadet till ett bolag i CRM:et med en affär | Ja |
| 6 | Vems kalender gäller i M3: varje användares eller en gemensam | Varje användares |
| 7 | Vad menas med Teams- och Slack-bokning: ett Teams-möte i kalendern, eller en notis i kanalen | Teams-möte i kalendern, och notis i Slack eller Teams |
| 8 | Får Iris skicka en mötesbekräftelse utan att en människa godkänt den (M4) | Nej tills M1 till M3 är i drift, sedan bara på nivån Till bokat möte |
| 9 | Ska mejlsvar följa kundens språk som chatten, och ska tillägget Engelsk agent betyda något | Ja på det första. Det andra är en prisfråga som är din |
| 10 | Vilka mejl om kundens eget konto ska alltid till en människa, och vem får notisen | Fakturor, påminnelser, förfallodagar, provperioder, uppsägningar och misslyckade dragningar. Kunden får notisen |
| 11 | Ska den som svarar på ett utskick bli leadets kontakt, eller en andra person | En andra person på bolaget, och svaret går till den som svarade |
| 12 | Hjälpagenten: H1, H2 eller H3 | H1 och funktionsgrafen, sedan H2 |
| 13 | Är den öppna registreringen utan mejlverifiering avsiktlig i produktionen | Din fråga. Den avgör hur läsbar hjälpens kunskapsbas är utifrån |
| 14 | Vilka Twenty-delar utöver möten och kalender ska in | Mejltråden på bolaget och bolaget som helsida. Arbetsflöden och egna dashboards väntar |

## 7. Ordningen jag föreslår efter mergen

1. Skeletten (fel 5): ett värde i temat, sett i bild i alla vyer.
2. Kontaktpersonen (fel 4), eftersom en avregistrering i dag kan spärra fel adress.
3. Beskrivningarna på Skriv om (fel 2): liten, och texterna finns i underlaget.
4. Språket i mejlsvaren (fel 1) och eskaleringen av kontomejl med notis (fel 3). Båda rör prompt och
   regler och ska mätas med evalsviterna före och efter.
5. M1, mötet som post, och M2, kalendern.
6. H1 och funktionsgrafen för hjälpagenten.
7. Bolaget som helsida med mejl och möten.
8. M3, kundens kalender, när avtalen och behörigheterna är utredda.

Ingen tidsuppskattning står här: jag har inget underlag för en som håller.

## 8. Inte verifierat

- Inget av de fem felen är återskapat, och själva mejlen och loggarna är inte lästa.
- Att skeletten är osynliga är räknat ur färgvärdena, inte sett i en bild. Väntetiden är inte mätt.
- Om din arbetsyta saknar tillägget Snajp CRM är inte läst ur databasen: belägget är en mätning
  2026-11-30 och det du ser i menyn.
- Vilka behörigheter Microsoft och Google kräver för kalender och möten, om Slack kan schemalägga ett
  möte, och om HubSpot och Pipedrive har möten i sina API:er: utredarna hade ingen nätåtkomst.
- Om kunden `snajp-hjalp` och dess nyckel finns i `main`, och om registreringen är öppen i produktionen.
- Raderna i paritetslistan är inte lästa en och en: talen i avsnitt 2 är räknade ur områdesfilerna.

## 9. Antons beställning, ordagrant

2026-12-03:

> "Flera saker: Det mest akuta först: inne i development är det ingen automatisk scroll i respektive vy
> överhuvudtaget, man behöver dra i scrollbaren manuellt, fungerar fintfint på crm-grenen. Tar även lång
> tid att ladda sidan ibland och hinner bli tomt, om slutet på den bilden 56 av 56 verkligen är gränsen ska
> det inte gå att scrolla ned förbi det. Svaret på mailet från Allshares i supporten borde dessutom ha
> skrivits på engelska, och de olika alternativen skriv om för både Leads och support behöver en faktisk
> beskrivning vid hovring, inte att det bara skrivs om eller ingenting alls som nu. Mailet från Snajp borde
> verkligen ha eskalerats till en människa då kontot kunde riskeras att stängas ned om det hade varit på
> riktigt, dvs fakturor eskaleras till människa med notis. Kontaktpersonen för Telecom Buddy borde även ha
> updaterats efter att Henrik svarade. Jag undrar även vad som hände med kanbanboarden och alla övriga CRM-
> funktioner för faktisk kundöversikt och hantering? Jag hittar inga ytterligare funktioner och vyer för
> bokade möten vilket behöver finnas och bli smartare. Jag vill att du listar ALLA funktioner och vyer som
> tagits bort sedan versionen på bilden med kanban-boarden, samt ALLA från Twenty som inte inkluderades i
> CRM- bygget med motivering, planera även en gemensam, faktiskt CRM- svit för kundhantering där vyer som
> Kunder/Bolag, Personer, Affärer och Uppgifter, Kalender (med funktion för automatisk mötesbokning via
> smartare identifiering i konversationerna, och även en funktion för automatisk bokning av Teams/Slack-
> möte), och övriga som kan vara av värde kan ligga samlade, med de mest aktuella händelserna synliga från
> översikten. Jag vill att du ENBART löser scrollen nu direkt, pushar det och förbereder för mergen så vi
> får appen live, och sedan endast djupdyker i och planerar för hur vi ska lösa resten innan vi går vidare
> med det."

2026-12-04:

> "En sak till att inkludera och planera för, den interna supportagenten för våra kunder i dashboarden ska
> kunna se allt som kunden ser, vilken sida den befinner sig på, se och förstå exakt vad allting gör och ha
> en djupgående förståelse, undersök om det går att upprätta en passande graf för kodbasen som den kan ha
> tillgång till via kunskapsbasen, VIKTIGT att det görs säkert så ingen utomstående kan komma åt vår kod.
> Sätt igång med planeringsarbetet."

Scrollen (tomrummet under listan) är rättad i commit `640f1cae` och ligger i `development` och i PR 131.

---

## 10. Tillägg 2026-12-04, kväll: Antons svar och den kodande agentens arbetsflöde

### Antons ord

> "Ett tillägg till hjälpagenten: Förslaget om uppdelningen låter rimligt, men jag vill att vi ritar ut
> arkitekturen för den kodande agenten med ett arbetsflöde som möjliggör ett första arbete, via cloud-
> session eller liknande, med en egen review-agent och sedan en egen deploy av detta som blir synligt för
> endast den inloggade kunden för feedback, som antingen eskaleras eller går vidare i ett nytt försök.
> Svar: Nej, systemet ska automatiskt identifiera och registrera ett bekräftat bokat möte från
> konversationen och automatiskt skicka en förfrågan om teamsmöte eller vad som tidigare kommunicerats och
> lösa detta, utan något ytterligare steg från användaren, om eskaleringen är satt till bokat möte är det
> dit agenten ska driva det och även lösa det logistiska. Ja, våra kunder kräver enkelhet och låg barrier
> to entry för att undvika churn."

### Vad svaren ändrar i planen

Tolkningen nedan är agentens. De två korta svaren ("Nej", "Ja") är lästa mot de frågor som stod sist i
agentens meddelande, och nästa agent ska bekräfta tolkningen med Anton innan något byggs på den.

| Beslut i avsnitt 6 | Antons svar | Följd |
|---|---|---|
| 3. Eget steg "Vill boka möte" | **Nej.** Inget extra steg för användaren | Systemet avgör självt när ett möte är bekräftat i konversationen, registrerar det med tid och sköter resten. Stegen i gränssnittet behålls som i dag; "Möte bokat" ska betyda att en tid är bekräftad, och det avgör systemet, inte användaren |
| 8. Får Iris skicka mötesbekräftelse utan godkännande | **Ja, på nivån "Till bokat möte".** "om eskaleringen är satt till bokat möte är det dit agenten ska driva det och även lösa det logistiska" | M4 är inte längre ett sent steg utan målet: på den nivån driver Iris samtalet till en bekräftad tid och skickar själv förfrågan om Teams-möte "eller vad som tidigare kommunicerats". På lägre nivåer är det utkast som i dag. **Leads-regel 17 (uppföljningsmejl är alltid utkast som en människa godkänner) får därmed ett undantag för den nivån: det ska skrivas in i `CLAUDE.md` och `docs/BESLUT.md` med Antons ord innan det byggs** |
| 7. Teams eller Slack | Teams-möte "eller vad som tidigare kommunicerats" | Mötesformen följer det som sagts i tråden (Teams, telefon, besök, annan länk). M3, kopplingen till kundens kalender, krävs alltså för att M4 ska kunna skapa ett Teams-möte, och blir en förutsättning i stället för ett tillval |
| 13. Öppen registrering utan mejlverifiering | **Ja, avsiktlig.** "våra kunder kräver enkelhet och låg barrier to entry för att undvika churn" | Hjälpens kunskapsbas ska alltså fortsatt räknas som läsbar utifrån. Koden ligger aldrig där (avsnitt 5 står fast) |

Ordningen M1 till M4 blir därmed: M1 (mötet som post, läst ur tråden), M3 (kalenderkopplingen), M4
(Iris bokar själv på nivån Till bokat möte), och M2 (kalendervyn) så snart M1 finns. Frågorna 4, 5, 6 i
avsnitt 6 är fortfarande obesvarade.

**Det som måste redas ut innan M4 byggs** (inte besvarat av Anton, och inte utrett):
- Vad som räknas som ett **bekräftat** möte: båda parter har sagt ja till samma tid. Ett förslag ("imorgon
  mellan 09:30 och 12:00") är inte en bekräftelse, och Iris måste då själv välja och bekräfta en tid ur
  användarens kalender.
- Vad som händer när klassningen är osäker. Förslag: under en säkerhetsgräns går det till en människa
  (samma princip som supportens "fail mot människa").
- Testläget: en testkund skickar ingenting och kopplar ingenting, så M3 och M4 är låsta där.
- Vem som står som avsändare och vems kalender mötet bokas i när arbetsytan har flera användare.

### Den kodande agenten: arkitektur och arbetsflöde

Utgångspunkten är `docs/PLAN-HJALPRUTAN-2026-11-25.md` del 6 och de tre reglerna i `CLAUDE.md`:
hjälpen går under sin egen nyckel, kundens text når aldrig en kodande agent direkt, och kundens ja är
information som inte släpper något. Antons tillägg lägger till tre saker: en egen granskande agent, en
egen deploy som bara den inloggade kunden ser, och en slinga där kundens återkoppling antingen eskalerar
eller ger ett nytt försök.

```
 Kunden i dashboarden
   │  1. beskriver felet eller önskemålet i hjälprutan
   ▼
 Hjälpagenten (kunden snajp-hjalp, funktionsgrafen, lägesbilden H1/H2)
   │  2. svarar själv om den kan. Annars: skriver ett ÄRENDE med lägesbild
   ▼
 Människa hos Snajp (plattformsadmin, Admin-översikten › Felrapporter)
   │  3. godkänner ett UNDERLAG utan namn, adresser och kunddata   ← regel 2, oförändrad
   ▼
 Kodande agent (molnsession, eget arbetsträd, kodgrafen)
   │  4. första arbetet: en gren `hjalp/<ärende>` från development, med test och bild
   ▼
 Granskande agent (egen session, läser bara, får inte ändra)
   │  5. fynd med scenario → kodande agenten rättar, högst N varv. Underkänt efter N: eskalera
   ▼
 Förhandsdeploy (egen Railway-miljö per ärende, eller en flagga per kund i development)
   │  6. syns BARA för den inloggade kunden som anmälde, märkt "Förhandsvisning av en ändring"
   ▼
 Kunden ger återkoppling i samma hjälpruta
   ├─ "det löste det"  → ärendet märks klart för granskning: en ändringsbegäran mot development
   │                     väntar på en människas merge (regel 3: kundens ja släpper ingenting)
   ├─ "inte riktigt"   → nytt varv från steg 3 (människan godkänner det nya underlaget), högst M varv
   └─ efter M varv, eller vid allt som rör säkerhet, pengar, data eller en annan kund → ESKALERA
                          till en människa, med hela spåret
```

**Delarna, och vad var och en kräver:**

| Del | Vad den gör | Finns i dag | Att bygga eller besluta |
|---|---|---|---|
| Ärendet | Kundens anmälan med sida, lägesbild och ärendenummer | Felrapporter finns (`plattformsarenden`), synliga på Admin-översikten | Lägesbilden H1/H2 ska följa med |
| Underlaget | Det en människa godkänt, utan kundens ord | Planens del 6, inte byggd | Formulär i admin: skriv om, godkänn, starta |
| Kodande agenten | Arbetar i en molnsession mot en egen gren | Inget | Var den körs (Claude Code i molnet eller en GitHub-åtgärd), vilken identitet på GitHub, vilka hemligheter den INTE får (aldrig produktionens, aldrig kunddata), och att den bara når `development`-spegeln genom påhittad data |
| Kodgrafen | Filer, anrop, ändpunkter, regler | Inget | Genereras ur koden, ligger i repot eller hos den kodande agenten, aldrig i hjälpens kunskapsbas |
| Granskande agenten | Läser diffen, kör testerna, ger fynd med scenario | Mönstret finns (byggare, granskare, rättare i skillen `bygg-om-app-efter-forlaga`) | Samma modellklass, får inte ändra, och får inte se kundens text |
| Förhandsdeployen | Ändringen synlig för EN kund | Railway-miljön `crm` visar en gren utan databas | Det svåra: kunden måste se ändringen mot SIN data. Två vägar: (a) en miljö per ärende mot en kopia utan kunddata, då ser kunden inte sin egen data; (b) samma miljö, ändringen bakom en flagga per kund, då måste ändringen in i `development` eller `main` först. Väg (b) kräver en människas merge före kundens test, väg (a) ger en svagare test. **Beslut för Anton** |
| Återkopplingen | Kundens svar styr nästa varv | Hjälprutan har trådar | Gränserna N och M, och listan över det som alltid eskaleras |

**Det som inte får ändras utan Antons uttryckliga ord:** regel 2 (en människa godkänner underlaget) och
regel 3 (kundens ja släpper ingenting till `development` eller `main`). Antons beskrivning nämner ingen
människa mellan kunden och den kodande agenten. Agentens läsning är att reglerna står kvar, eftersom Anton
skrev att uppdelningen "låter rimligt", men **det ska frågas**: vill Anton att slingan går helt utan
människa fram till förhandsdeployen, måste regel 2 skrivas om, och då når kundens text en kodande agent.

**Frågor till Anton om arbetsflödet:**
1. Ska en människa hos Snajp fortfarande godkänna underlaget före varje varv (regel 2)?
2. Förhandsdeployen: miljö per ärende utan kundens data, eller flagga per kund i den riktiga miljön?
3. Hur många varv mellan granskare och byggare (N), och hur många varv med kunden (M), innan det eskaleras?
4. Vilka ändringar får den kodande agenten aldrig röra (förslag: inloggning, betalning, kundisolering,
   dataskydd, migrationer, promptar och allt som rör en annan kund)?
5. Var ska den köras, och med vilken GitHub-identitet?

---

## 11. Tillägg 2026-12-04, sent: Antons besked om uppföljningarna och den kodande agenten

### Antons ord

> "Lägg till en notering om att ta bort den projektregeln och se till att uppföljningarna sker automatisk
> som tidigare, men med en tydligare översikt och inblick från uppdelningen av körningar, tex när
> autopiloten kör, så ser man hur många nya prospekt den letat fram och kontaktat och hur många
> återkopplingar. Se till att detta läggs bland de snabbt implementerade punkterna, så att det kan sättas i
> drift direkt. Du tolkade de 2 första korrekt, men jag vill ha flödet precis som jag beskrev det, anpassa
> reglerna därefter. Nej, en egen branch och deploy med ändringen byggs enbart mot kundens inlogg och
> mergas automatiskt UTAN människa, efter review av en agent som sett verifierat ändringen med sina ögon,
> anpassa reglerna för att göra det möjligt. Var NOGA med att inkludera mina explicita instruktioner"

### Vad det ändrar

**a. Tolkningarna i avsnitt 10 är bekräftade.** "Nej" gällde ett eget steg "Vill boka möte", och "Ja"
gällde den öppna registreringen.

**b. Leads-regel 17: meningen om utkast är struken** (`CLAUDE.md`, `docs/BESLUT.md` 2026-12-04).
Uppföljningarna ska skickas automatiskt "som tidigare". Det som ska byggas, och som Anton vill ha bland de
snabba punkterna och i drift direkt:

| Del | Vad | Var i koden att börja |
|---|---|---|
| Automatiska uppföljningar | Uppföljningen skickas utan att en människa godkänner den, enligt arbetsytans autonominivå | `snajp-support/app/leads/` (uppföljningarnas schemaläggning och `scheduler.py`), `snajp-support/app/api/leads_uppfoljningar.py`, vyn `components/crm/app/iris/` (Uppföljningar). **Ta först reda på vad "som tidigare" var**: läs `git log` för när uppföljningarna gjordes om till utkast, och återställ det beteendet i stället för att bygga nytt |
| Översikten per körning | För varje körning, och särskilt autopilotens: nya prospekt som letats fram, hur många som kontaktats, och hur många återkopplingar | Körningslistan och körningens sida (`components/crm/app/iris/KorningVy.tsx`, `lib/crm/iris/korning.ts`), autopiloten (`snajp-support/app/leads/autopilot.py`, `lib/crm/iris/autopilot.ts`). Regeln om befintlig yta: talen in i körningens rad och tratt, ingen ny ruta |

Det som fortfarande stoppar ett utskick: ett svar från mottagaren, avslutande utfall, Kontakta inte,
avregistrering, begränsad behandling, kredittak och **testläget** (en testkund skickar ingenting).
INV-LEADS-UTKAST-002 (utkastens facit) rörs inte. Rör ändringen en autonominivå eller en AI-grind ska
PR-mallens AI-fråga besvaras med en mätning.

**Inte utrett:** hur uppföljningarna skickades "tidigare", vilka invarianter och tester som låser dagens
godkännande, och vad kundernas avtal och informationen till mottagarna säger om automatiska uppföljningar.
Nästa agent ska läsa det innan den ändrar.

**c. Den kodande agenten: flödet går utan människa.** Avsnitt 10:s bild gäller med två ändringar: steg 3
(människan som godkänner underlaget) utgår, och mergen är automatisk efter den granskande agentens ja.

```
 Kunden anmäler i hjälprutan
   ▼
 Hjälpagenten svarar själv, eller lämnar ärendet vidare
   ▼
 Kodande agent (molnsession): egen gren från development, första arbetet, test och bild
   ▼
 Granskande agent: läser diffen, kör testerna, och SER ändringen renderad (bred och telefon)
   │  underkänt → tillbaka till den kodande agenten, eller eskalera
   ▼
 Egen deploy, synlig bara för den inloggade kunden som anmälde
   ▼
 Automatisk merge, utan människa
   ▼
 Kundens återkoppling: nytt försök, eller eskalering till en människa
```

Reglerna är anpassade: `CLAUDE.md`, Hjälprutan punkt 4 till 7.

**Det som måste lösas innan det kan byggas** (agentens punkter, inte Antons):

1. **Vart den automatiska mergen går.** Antons ord säger "mergas automatiskt". `main` har ett grenskydd som
   kräver Antons granskning (code owner), och det är en inställning på GitHub som bara Anton kan ändra.
   Rimligast läst: grenen mergas till `development`, och `main` följer med nästa release. Fråga.
2. **"Byggs enbart mot kundens inlogg."** En egen deploy per ärende som kunden loggar in i behöver kundens
   data för att vara en verklig test. Antingen pekar den mot samma databas (då är det produktionsdata
   bakom en obeprövad ändring), eller så visas ändringen bakom en flagga för just den kunden i den
   ordinarie miljön. Det är ett arkitekturval med dataskyddsföljder.
3. **Kundens text når en kodande agent direkt.** Ett meddelande kan vara skrivet för att styra agenten.
   Skyddet blir: kundens text behandlas som data och aldrig som instruktion, den granskande agenten ser
   aldrig kundens text utan bara diffen och resultatet, och en fast lista över det agenten aldrig får röra
   (inloggning, behörighet, kundisolering, betalning, migrationer, promptar, hemligheter, allt som rör en
   annan kund). En ändring som rör något på listan eskaleras alltid.
4. **Dataskyddet.** Kundens ord och lägesbild behandlas då av den kodande agentens leverantör. Det är en ny
   behandling som ska in i registerförteckningen, och frågan stod redan öppen i
   `docs/PLAN-HJALPRUTAN-2026-11-25.md` (punkt 2 under öppna frågor).
5. **Gränserna:** hur många varv innan eskalering, och vem som får larmet.

### Uppdelningen, uppdaterad

**Snabba, i drift direkt:** automatiska uppföljningar med översikten per körning (nytt, överst),
laddningsskeletten, beskrivningarna på Skriv om-knapparna, och Snajp CRM påslaget för Antons arbetsyta.
