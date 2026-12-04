/**
 * Förhandsvisningens bolag och deras utkast, handskrivna ett och ett.
 *
 * Antons beställning 2026-11-30 (handoffen § 2.5): förr fick alla bolag samma
 * mall där bara namn, ort och förnamn byttes. Här har varje bolag sin egen
 * signal (det researchen hittade), sin egen ingång och sin egen längd, på
 * utkastkedjans nivå (docs/UTKASTKEDJAN-REFERENS-2026-10-16.md):
 *
 * - Ingången tar något i bolagets egen vardag och ställer det mot momentet
 *   avsändarens produkt löser. Aldrig "Jag såg att ni växer".
 * - Ämnesraden är två till fem ord om deras vardag, aldrig bolagets namn och
 *   aldrig produkten.
 * - Namngiven mottagare: förnamn och du-form rakt igenom. Annars "Hej," och ni.
 * - Tre former blandas: A (ingång, erbjudande, handling), B (en rad om dem och
 *   en fråga om utfallet) och bara frågan.
 *
 * Avsändaren är förhandsvisningens exempelkund (svar/foretaget.ts): telefoni
 * och molnväxel för mindre bolag, utan bindningstid, två månader utan
 * månadsavgift för nya kunder och hjälp med nummerflytten. Hälsningsfrasen,
 * signaturen och foten läggs på av koden (svar/utkast.ts), som i drift.
 *
 * Påhittade bolag, personer och händelser, märkta som exempel här och bara här.
 * Inga importer: filen läses också av `node --test` (lib/crm/iris/exempelutkast.test.ts).
 */

// Exempel: inga riktiga bolag.
export const BOLAG = [
  ["Exempelbolaget AB", "Umeå", "Kim Exempel", "VD"],
  ["Hittepå Bygg AB", "Göteborg", "Robin Prov", "Ägare"],
  ["Låtsas Logistik AB", "Halmstad", null, null],
  ["Attrapp Energi AB", "Luleå", "Alex Test", "Driftchef"],
  ["Skissad Verkstad AB", "Örebro", "Sam Påhittsson", "VD"],
  ["Modellverket AB", "Uppsala", null, null],
  ["Prototyp Livsmedel AB", "Malmö", "Noor Exempeldotter", "Inköpschef"],
  ["Kuliss Event AB", "Stockholm", "Viktor Provström", "VD"],
  ["Övningsbolaget AB", "Umeå", "Elin Testberg", "Ekonomichef"],
  ["Mockup Mode AB", "Göteborg", null, null],
  ["Skenet Konsult AB", "Stockholm", "Jonas Skisslund", "Delägare"],
  ["Testgränd Fastigheter AB", "Uppsala", "Maja Låtsasson", "VD"],
  ["Utkast Arkitekter AB", "Luleå", "Ola Modellén", "Kontorschef"],
  ["Dummy Transport AB", "Halmstad", null, null],
  ["Nordisk Påhitt AB", "Umeå", "Sara Attrappius", "VD"],
  ["Fiktiv Telefoni AB", "Malmö", "Karim Utkastare", "IT-ansvarig"],
  ["Provkörning Media AB", "Örebro", "Linnea Exempelsson", "VD"],
  ["Skenbar Redovisning AB", "Stockholm", "Erik Påhittsdotter", "Ägare"],
  ["Kulissbygg Norr AB", "Luleå", "Anna Provström", "VD"],
  ["Hittepå Måleri AB", "Göteborg", null, null],
  ["Låtsas Café AB", "Uppsala", "Johan Testberg", "Ägare"],
  ["Attrapp Tryck AB", "Umeå", "Kim Skisslund", "VD"],
  ["Modell Städ AB", "Halmstad", "Robin Låtsasson", "VD"],
  ["Exempel Elteknik AB", "Örebro", "Alex Modellén", "Ägare"],
  ["Prototyp Plåt AB", "Malmö", null, null],
  ["Skiss Snickeri AB", "Luleå", "Sam Attrappius", "VD"],
  ["Påhitt Juridik AB", "Stockholm", "Noor Utkastare", "Delägare"],
  ["Övning Bilvård AB", "Göteborg", "Viktor Exempelsson", "VD"],
  ["Dummy Däck AB", "Umeå", "Elin Påhittsdotter", "Ägare"],
  ["Mockup Möbler AB", "Uppsala", null, null],
  ["Fiktiv Frakt AB", "Halmstad", "Jonas Provström", "VD"],
  ["Skenbar Säkerhet AB", "Örebro", "Maja Testberg", "VD"],
  ["Testvägen Måleri AB", "Malmö", "Ola Skisslund", "Ägare"]
] as const;

export type Exempelutkast = {
  /** Det researchen hittade om bolaget: bedömningens motivering, och det ingången bygger på. */
  signal: string;
  amne: string;
  /** Brödtexten med hälsningsraden, utan hälsningsfras, signatur och fot. */
  brodtext: string;
};

export const UTKAST: Record<(typeof BOLAG)[number][0], Exempelutkast> = {
  "Exempelbolaget AB": {
    signal: "Kundtjänsten flyttar till större lokaler i höst, och bolaget söker två nya medarbetare dit.",
    amne: "Samtalen under flytten",
    brodtext:
      "Hej Kim,\n\n" +
      "En kundtjänst som byter lokal mitt i hösten får räkna med att kunderna ringer som vanligt, också den vecka då skrivborden står i flyttkartonger.\n\n" +
      "Vår molnväxel följer med i mobilen och datorn, så att samtalen kommer fram var dina medarbetare än sitter. Vi flyttar numren åt dig, och de två första månaderna är utan månadsavgift.\n\n" +
      "Hör av dig, så tar vi ett kort samtal om hur du har det i dag."
  },
  "Hittepå Bygg AB": {
    signal: "Byggfirma som renoverar åt bostadsrättsföreningar. På webbplatsen lovar de att alltid svara samma dag.",
    amne: "Svar samma dag",
    brodtext:
      "Hej Robin,\n\n" +
      "Du lovar dina kunder svar samma dag, också när hela laget står på en ställning.\n\n" +
      "Om samtalen till kontoret gick vidare till den som är ledig på bygget, och den som ringde fick ett sms när ingen kunde svara, skulle det göra löftet lättare att hålla?"
  },
  "Låtsas Logistik AB": {
    signal: "Öppnade en andra terminal utanför Halmstad i våras. Samma växelnummer ska nu räcka för två lager.",
    amne: "Ett nummer, två terminaler",
    brodtext:
      "Hej,\n\n" +
      "Med en andra terminal ringer chaufförer och kunder samma nummer som förut, men den som vet svaret står numera på ett av två lager.\n\n" +
      "Vår molnväxel skickar samtalet till rätt terminal efter vad den som ringer väljer, och visar vem som är ledig. Nya kunder får de två första månaderna utan månadsavgift, och vi sköter nummerflytten.\n\n" +
      "Hör av er, så går vi igenom hur samtalen går i dag."
  },
  "Attrapp Energi AB": {
    signal: "Har nyligen anställt en driftchef och annonserar efter tre servicetekniker till jouren.",
    amne: "Jouren efter kontorstid",
    brodtext:
      "Hej Alex,\n\n" +
      "Tre nya tekniker till jouren betyder fler som ska kunna ta ett larmsamtal en lördagskväll.\n\n" +
      "Om journumret gick runt mellan dem efter schemat, utan att du behöver lägga om något för hand, skulle det hjälpa dig?"
  },
  "Skissad Verkstad AB": {
    signal: "Bilverkstad som tagit in ett andra märke i år. Tidsbokningen sker på telefon.",
    amne: "När kunden ringer om bilen",
    brodtext:
      "Hej Sam,\n\n" +
      "Den som lämnat in bilen ringer för att höra om den är klar, och den som svarar ligger oftast under en annan. Med ett andra märke i verkstaden lär samtalen inte bli färre.\n\n" +
      "Vår molnväxel låter kunden välja bokning eller pågående jobb, och den som har händerna fria tar samtalet i mobilen. Missade samtal ligger kvar i en lista, så att ingen kund behöver ringa två gånger. De två första månaderna är utan månadsavgift, och vi flyttar numren åt dig.\n\n" +
      "Hör av dig, så tar vi ett kort samtal om hur du har det i dag."
  },
  "Modellverket AB": {
    signal: "Tillverkar modeller åt arkitektkontor och har vuxit snabbt de senaste två åren.",
    amne: "Den som sitter närmast",
    brodtext:
      "Hej,\n\n" +
      "När ni var en handfull räckte det att den som satt närmast tog luren. Nu hamnar samma samtal lätt hos den som just limmar en fasad.\n\n" +
      "Vår molnväxel ger var och en ett eget nummer i mobilen och håller huvudnumret öppet för kunderna. Vi flyttar de nummer ni redan har.\n\n" +
      "Hör av er, så berättar vi hur andra verkstäder i er storlek har lagt upp det."
  },
  "Prototyp Livsmedel AB": {
    signal: "Grossist som annonserar efter två innesäljare. Krögarnas order tas på telefon tidigt på morgonen.",
    amne: "Orderna före klockan åtta",
    brodtext:
      "Hej Noor,\n\n" +
      "Krögarna ringer in sina order tidigt, och med två nya innesäljare är det fler som ska dela på samma morgontimme.\n\n" +
      "Om samtalen fördelades jämnt mellan säljarna och ingen krögare möttes av en upptagetton, vore det värt en titt?"
  },
  "Kuliss Event AB": {
    signal: "Eventbyrå som tar in ett tjugotal extra projektledare och värdar inför varje säsong.",
    amne: "Säsongens extra personal",
    brodtext:
      "Hej Viktor,\n\n" +
      "Inför varje säsong tar du in ett tjugotal extra projektledare och värdar, och efter den ska abonnemangen bort igen.\n\n" +
      "Vår växel och mobilabonnemangen saknar bindningstid, så du lägger till användare i maj och tar bort dem i september. Vill du se vad det hade kostat förra säsongen?"
  },
  "Övningsbolaget AB": {
    signal: "Utbildningsbolag som efter ett förvärv har tre leverantörer av telefoni. Ekonomichefen ansvarar för avtalen.",
    amne: "Tre fakturor för samma sak",
    brodtext:
      "Hej Elin,\n\n" +
      "Efter förvärvet har du tre leverantörer av telefoni och tre fakturor att stämma av varje månad, för något som borde vara en rad.\n\n" +
      "Vi samlar växel och mobiler i ett avtal med en faktura, utan bindningstid. Numren flyttar vi åt dig, och de två första månaderna är utan månadsavgift.\n\n" +
      "Hör av dig, så räknar jag på vad de tre avtalen kostar tillsammans i dag."
  },
  "Mockup Mode AB": {
    signal: "Klädkedja med tre butiker i Göteborg och egen webbshop. Kundtjänsten delas mellan butikerna.",
    amne: "Kundtjänst i tre butiker",
    brodtext:
      "Hej,\n\n" +
      "Era tre butiker delar på kundtjänsten för webbshoppen.\n\n" +
      "Om samtalen gick till den butik som har minst att göra just då, i stället för alltid till samma kassa, skulle det avlasta er?"
  },
  "Skenet Konsult AB": {
    signal: "Konsultbolag där de flesta sitter ute hos kund fyra dagar av fem.",
    amne: "Nåbar ute hos kund",
    brodtext:
      "Hej Jonas,\n\n" +
      "Dina konsulter sitter hos kunderna fyra dagar av fem, och kontorets nummer ringer i ett rum där ingen är.\n\n" +
      "Med vår molnväxel svarar den som är ledig i mobilen, med kontorets nummer som avsändare. Den som ringer märker ingen skillnad på om konsulten sitter på kontoret eller hos någon annan.\n\n" +
      "Hör av dig, så visar jag hur det ser ut i mobilen."
  },
  "Testgränd Fastigheter AB": {
    signal: "Förvaltar hyresfastigheter i Uppsala och tar felanmälan på telefon vardagar 8 till 16.",
    amne: "Felanmälan efter fyra",
    brodtext:
      "Hej Maja,\n\n" +
      "Dina hyresgäster kan göra felanmälan på telefon till klockan fyra, men kranen börjar sällan droppa på kontorstid.\n\n" +
      "Om samtal efter fyra gick till jouren vid akuta fel och blev ett ärende till morgonen vid allt annat, skulle det vara till nytta?"
  },
  "Utkast Arkitekter AB": {
    signal: "Arkitektkontor med kontor i både Luleå och Umeå. Kontorschefen sköter inköpen.",
    amne: "Två kontor, en reception",
    brodtext:
      "Hej Ola,\n\n" +
      "Med kontor i både Luleå och Umeå får den som ringer fel stad börja om från början, och du får frågan om varför det inte går att koppla.\n\n" +
      "Vår molnväxel gör de två kontoren till en växel. Samtal kopplas mellan städerna som mellan två rum, och receptionen ser vem som sitter i möte. Två månader utan månadsavgift ingår för nya kunder.\n\n" +
      "Hör av dig, så visar jag hur det ser ut."
  },
  "Dummy Transport AB": {
    signal: "Åkeri där trafikledningen nås på ett enda nummer dygnet runt, av både chaufförer och kunder.",
    amne: "Trafikledningens enda nummer",
    brodtext:
      "Hej,\n\n" +
      "Chaufförerna och alla era kunder ringer samma nummer till trafikledningen, dygnet runt.\n\n" +
      "Vår molnväxel ger chaufförerna en egen ingång och kunderna en annan, så att en bokning inte fastnar bakom en fråga om en lastkaj. Nattetid går samtalen till den som har jouren. Vi flyttar numret åt er, utan avbrott.\n\n" +
      "Hör av er, så tar vi ett kort samtal om hur det går till i dag."
  },
  "Nordisk Påhitt AB": {
    signal: "Byrå som precis flyttat ihop med ett annat bolag och delar lokal och reception.",
    amne: "Två bolag i samma lokal",
    brodtext:
      "Hej Sara,\n\n" +
      "Nu när du delar lokal med ett annat bolag ringer det på två växlar i samma rum.\n\n" +
      "Om ditt bolag fick ett eget svarsbesked och egna öppettider, utan en egen telefon på väggen, vore det intressant?"
  },
  "Fiktiv Telefoni AB": {
    signal: "Säljer och lagar mobiler i två butiker. IT-ansvarig sköter kassasystem och telefoni.",
    amne: "Butikens egna samtal",
    brodtext:
      "Hej Karim,\n\n" +
      "Du lagar andras telefoner hela dagarna, och butikens egen står och ringer på disken medan kön växer.\n\n" +
      "Vår molnväxel svarar med öppettider och reparationstider, och släpper bara fram de samtal som behöver en människa. Det sätts upp på en eftermiddag, utan ny hårdvara.\n\n" +
      "Hör av dig, så går vi igenom vilka frågor som går att svara på i förväg."
  },
  "Provkörning Media AB": {
    signal: "Produktionsbolag som anställt fem personer i år och söker en projektkoordinator.",
    amne: "Fem nya i år",
    brodtext:
      "Hej Linnea,\n\n" +
      "Fem nya kollegor i år, och var och en behövde ett nummer och en mobil första dagen.\n\n" +
      "Om en ny medarbetare gick att lägga upp på fem minuter, med nummer, röstbrevlåda och plats i växeln, skulle det spara tid för dig?"
  },
  "Skenbar Redovisning AB": {
    signal: "Redovisningsbyrå som enligt platsannonsen svarar på kundernas frågor per telefon under deklarationsperioden.",
    amne: "Telefontid i deklarationstider",
    brodtext:
      "Hej Erik,\n\n" +
      "I april ringer alla kunder samtidigt, och de frågar efter just sin redovisningskonsult.\n\n" +
      "Vår molnväxel låter kunden välja sin kontaktperson direkt, och den som sitter upptagen får ett meddelande med namn och ärende i stället för ett missat samtal. De två första månaderna är utan månadsavgift, och det finns ingen bindningstid.\n\n" +
      "Hör av dig före årsskiftet, så är allt på plats när deklarationerna börjar."
  },
  "Kulissbygg Norr AB": {
    signal: "Bygger åt kommuner i Norrbotten och har platskontor på tre orter samtidigt.",
    amne: "Tre platskontor samtidigt",
    brodtext:
      "Hej Anna,\n\n" +
      "Du har platskontor på tre orter, och beställaren ringer huvudkontoret vilket bygge frågan än gäller.\n\n" +
      "Om den som ringer fick välja bygge och kom direkt till platschefen där, skulle det korta vägen för dina beställare?"
  },
  "Hittepå Måleri AB": {
    signal: "Måleri utan växel i dag. Offertförfrågningar kommer på telefon medan målarna är ute på jobb.",
    amne: "Offertförfrågan på lunchen",
    brodtext:
      "Hej,\n\n" +
      "Den som vill ha en offert på ommålning ringer helst på lunchen, när ni själva står på en stege.\n\n" +
      "Om samtalet togs emot med ett besked om när ni ringer upp, och låg kvar i en lista tills det är gjort, skulle det ge er fler offerter?"
  },
  "Låtsas Café AB": {
    signal: "Kafé med catering till företag. Beställningarna tas på telefon och mejl.",
    amne: "Cateringen på telefon",
    brodtext:
      "Hej Johan,\n\n" +
      "Cateringbeställningarna kommer på telefon mitt i lunchrusningen, när ingen bakom disken har en hand ledig.\n\n" +
      "Vår molnväxel tar emot beställningssamtalen på en egen linje och skickar dem till din mobil när rusningen är över. Kaféets nummer ringer som vanligt.\n\n" +
      "Hör av dig, så tar vi ett kort samtal om hur du har det i dag."
  },
  "Attrapp Tryck AB": {
    signal: "Tryckeri som tagit över en konkurrents kundstock och fått två gamla telefonnummer på köpet.",
    amne: "De övertagna numren",
    brodtext:
      "Hej Kim,\n\n" +
      "Med den övertagna kundstocken följde två gamla nummer, och kunderna ringer dem fortfarande.\n\n" +
      "Vi flyttar in alla tre numren i en växel, så att samtalen hamnar hos samma säljare vilket nummer kunden än har sparat. Flytten tar fem till tio arbetsdagar och sker utan avbrott, och de två första månaderna är utan månadsavgift.\n\n" +
      "Hör av dig, så tar vi ett kort samtal om hur du har det i dag."
  },
  "Modell Städ AB": {
    signal: "Städbolag där arbetsledarna är ute hos kund hela dagarna och kontoret ofta står tomt.",
    amne: "Arbetsledaren i bilen",
    brodtext:
      "Hej Robin,\n\n" +
      "Dina arbetsledare sitter i bilen mellan objekten, och kunden som vill ändra en städning når kontorets svarare.\n\n" +
      "Om kundens samtal gick till arbetsledaren för just det området, också när kontoret är tomt, skulle det minska antalet missade ändringar?"
  },
  "Exempel Elteknik AB": {
    signal: "Elfirma som tar jouruppdrag åt två fastighetsbolag, dygnet runt.",
    amne: "Jouren åt fastighetsbolagen",
    brodtext:
      "Hej Alex,\n\n" +
      "Två fastighetsbolag räknar med att din jour svarar, också den natt då montören som har telefonen redan står i ett ställverk.\n\n" +
      "Vår molnväxel ringer nästa montör på listan när den första inte svarar inom tjugo sekunder, och loggar vem som tog samtalet. Jourlistan lägger du själv i mobilen.\n\n" +
      "Hör av dig, så tar vi ett kort samtal om hur jouren är upplagd i dag."
  },
  "Prototyp Plåt AB": {
    signal: "Plåtslageri som öppnat en filial i Lund och nu har två telefonnummer.",
    amne: "Filialen i Lund",
    brodtext:
      "Hej,\n\n" +
      "Sedan filialen i Lund öppnade har ni två nummer, och kunden vet sällan vilket som gäller för just deras tak.\n\n" +
      "Vår molnväxel samlar båda orterna bakom ett nummer och kopplar efter postnummer eller val. Nya kunder får två månader utan månadsavgift, och vi flyttar numren åt er.\n\n" +
      "Hör av er, så går vi igenom hur samtalen går i dag."
  },
  "Skiss Snickeri AB": {
    signal: "Litet snickeri där ägaren själv svarar i telefon mellan jobben.",
    amne: "Samtalen i verkstaden",
    brodtext:
      "Hej Sam,\n\n" +
      "Hur många samtal hinner du inte ta en vanlig dag vid hyveln?\n\n" +
      "Om de låg kvar i mobilen med namn och nummer, och den som ringde fick ett sms om att du hör av dig före fem, skulle det vara värt något för dig?"
  },
  "Påhitt Juridik AB": {
    signal: "Advokatbyrå vars webbplats lovar att nya klienter får tala med en jurist inom en timme.",
    amne: "En jurist inom en timme",
    brodtext:
      "Hej Noor,\n\n" +
      "Du lovar nya klienter att få tala med en jurist inom en timme. Det avgörs i växeln, långt innan någon har öppnat ett ärende.\n\n" +
      "Vår molnväxel visar vilka jurister som är lediga och ringer dem i tur och ordning, och ett samtal som ingen hann ta blir en påminnelse med klockslag. Samtalsloggarna lagras inom EU.\n\n" +
      "Hör av dig, så tar vi ett kort samtal om hur du har det i dag."
  },
  "Övning Bilvård AB": {
    signal: "Bilvårdskedja med fyra anläggningar och gemensam tidsbokning, men ett telefonnummer per anläggning.",
    amne: "Bokningen på fyra anläggningar",
    brodtext:
      "Hej Viktor,\n\n" +
      "Du har fyra anläggningar och en gemensam tidsbokning, men varje anläggning svarar i sin egen telefon.\n\n" +
      "Om alla bokningssamtal kom till ett nummer och gick till den anläggning som har personal ledig, skulle det fylla fler tider?"
  },
  "Dummy Däck AB": {
    signal: "Däckverkstad som tar in fyra säsongsanställda vid varje däckbyte.",
    amne: "Säsongens två veckor",
    brodtext:
      "Hej Elin,\n\n" +
      "Två gånger om året ringer hela Umeå samma vecka, och resten av året räcker en telefon gott.\n\n" +
      "Vår växel har ingen bindningstid, så du lägger till fyra användare när säsongen börjar och tar bort dem när den är över. Under tiden får kunderna besked om sin plats i kön, i stället för en upptagetton.\n\n" +
      "Hör av dig i god tid före nästa byte, så hinner vi flytta numret."
  },
  "Mockup Möbler AB": {
    signal: "Möbelbutik med egen utkörning i Uppsala län. De flesta samtal gäller leveranser.",
    amne: "Frågan om leveransen",
    brodtext:
      "Hej,\n\n" +
      "De flesta som ringer er butik undrar när soffan kommer.\n\n" +
      "Om den som väntar på en leverans fick tala direkt med utkörningen, och butikens telefon var fri för den som står i butiken, skulle det underlätta för er?"
  },
  "Fiktiv Frakt AB": {
    signal: "Speditör med kontor i Halmstad och tullager i hamnen, med var sitt telefonnummer.",
    amne: "Mellan kontoret och hamnen",
    brodtext:
      "Hej Jonas,\n\n" +
      "Tullagret i hamnen och kontoret i stan har var sitt nummer, och den som söker en sändning får ofta ringa båda.\n\n" +
      "Med vår molnväxel kopplar kontoret samtalet till lagret som ett internsamtal, och lagrets mobiler fungerar som anknytningar. Två månader utan månadsavgift ingår, och numren flyttar vi åt dig.\n\n" +
      "Hör av dig, så tar vi ett kort samtal om hur du har det i dag."
  },
  "Skenbar Säkerhet AB": {
    signal: "Låssmed och larminstallatör med jour dygnet runt.",
    amne: "Jouren klockan tre",
    brodtext:
      "Hej Maja,\n\n" +
      "Den som har låst sig ute klockan tre på natten ringer en gång. Svarar ingen går samtalet till nästa låssmed.\n\n" +
      "Om jouren ringde på två mobiler samtidigt och den första som svarade tog uppdraget, skulle det ge dig fler av nattens jobb?"
  },
  "Testvägen Måleri AB": {
    signal: "Måleri som tagit ett ramavtal med en bostadsförvaltare, där hyresgästerna bokar tid direkt.",
    amne: "Ramavtalet med förvaltaren",
    brodtext:
      "Hej Ola,\n\n" +
      "Med ramavtalet kommer hyresgäster att ringa dig direkt om tider, inte bara förvaltaren.\n\n" +
      "Vår molnväxel ger avtalet ett eget nummer med egna svarstider, så att de samtalen inte blandas med offertförfrågningarna. Du ser i efterhand hur många som ringde och hur länge de väntade, vilket brukar vara en fråga vid avtalsuppföljningen.\n\n" +
      "Hör av dig, så tar vi ett kort samtal om hur du har det i dag."
  }
};

/** Bolagets handskrivna utkast. Varje bolag i BOLAG har ett (testat). */
export function exempelutkast(bolagsnamn: string): Exempelutkast {
  return UTKAST[bolagsnamn as keyof typeof UTKAST];
}
