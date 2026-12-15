"""Produkthjälpen för Snajp CRM, det nya gränssnittet (adresser under /dashboard och /admin).

Sedan steg 7 (docs/crm/bestallningar/steg-7-adresser.md, 2026-12-03) är Snajp CRM
gränssnittet för alla kunder, och allt under /dashboard och /admin är det nya
gränssnittet. De gamla adresserna under /crm leder dit. Systern är PRODUKTHJALP i
snajp_hjalp.py, som beskriver den äldre arbetsytan (det klassiska gränssnittet),
som bara nås en release till bakom en nödbroms. Agenten får bara se artiklarna
för det gränssnitt kunden står i (snajp_hjalp.for_ytan). Annars beskriver den en
knapp som kunden inte har.

Ren data utan importer, så att filen går att läsa var som helst.

## Så hålls artiklarna sanna

Varje artikel bär `etiketter`: knappar, flikar och rubriker som texten nämner,
och `kallor`: filerna eller katalogerna där de står. Testet
tests/test_snajp_hjalp_kb.py kräver att varje etikett finns ordagrant i
källan och i artikelns text. Byter någon namn på en knapp faller testet och
pekar på artikeln. Ändras ett flöde utan att en etikett byter namn fångas det
inte: läs artikeln när vyn ändras.

## Bundna till funktionsgrafen (planen 2026-12-04, del J2)

Varje artikel bär `noder`: noderna i funktionsgrafen (funktionsgraf.json bredvid
filen, skriven ur webbens register) som den beskriver, och `kontrolltal`: ett tal
över de noderna (hjalp_funktionsgraf.kontrolltal). tests/test_hjalp_funktionsgraf.py
kräver att varje plats en kund kan stå på har en artikel och att varje artikels nod
finns, och fäller när en nod ändrats (ett nytt krav, en ny kod, en flytt i menyn)
utan att artikeln lästs om och talet förts in. `python -m app.tenants.hjalp_funktionsgraf`
skriver de nya talen. En artikel utan text (`content` tom) får bara skelettet ur
grafen: var saken står, vad den kräver och vem som ser den. `bara_plattformsadmin`
märker plattformsadminens artiklar, som bara lämnas ut när lägesbilden säger
plattformsadmin (snajp_hjalp.urval).

Inget i en artikel får vara källsökvägar, interna ändpunkter, miljövariabler,
tabellnamn, invarianternas id, webbplatsbedömningen, belopp eller kundnamn: allt här
räknas som läsbart för den som skaffar ett konto (INV-HJALP-003).

Texterna är skrivna efter det kunden ser, läst ur förhandsvisningen
(/forhandsvisning/crm, 2026-11-30) och sedan kontrollerat mot källan för allt
som beror på produkt, tillägg eller roll. Förhandsvisningen är en demo och
visar mer än en riktig kund ser.

Supportens sidor (Ärenden, Testchatt, Överlämnade, Kanaler, Integrationer och
Lärande) kom 2026-12-02, när de byggts i Snajp CRM. De artiklarna är skrivna
ur källan och förhandsvisningen: ingen av vyerna var då sedd inloggad mot en
riktig backend. Läs dem mot vyn första gången den körs skarpt.
"""

from __future__ import annotations

_APP = "components/crm/app"
_IRIS = f"{_APP}/iris"
_INST = f"{_APP}/installningar"
_KT = f"{_APP}/kundtjanst"

PRODUKTHJALP_CRM: list[dict] = [
    {
        "title": "Snajp CRM: menyn och var du hittar saker",
        "noder": ("kategori:kunder", "kategori:leads", "kategori:kundtjanst", "kategori:data"),
        "kontrolltal": "6c6c9d72a918",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": ("lib/crm/navigering.ts", "lib/crm/vyregister.ts", "components/crm/app/kit.tsx", "components/crm/app/CrmRam.tsx",
                   "components/crm/app/Arbetsytemeny.tsx", "components/crm/app/Notiser.tsx"),
        "etiketter": ("Översikt", "Leads", "Support", "Kunder", "Data", "Inställningar", "Sök eller hoppa till",
                      "Iris inställningar", "Mörkt läge", "Kontakt", "Dataskydd", "Hjälp och fel", "Notiser",
                      "Ärenden", "Testchatt", "Överlämnade", "Lärande", "Att göra"),
        "content": (
            "Snajp CRM är Snajps gränssnitt, och adressen börjar med /dashboard. Menyn står i "
            "sidofältet till vänster.\n"
            "• Översikt: startsidan, med det som väntar på dig och läget i varje del.\n"
            "• Att göra: direkt under Översikt, samlar det som väntar på ditt beslut.\n"
            "• Leads: Iris, leadsagenten. Under Leads står Översikt, Leads (med fliken Utkast), "
            "Konversationer (med flikarna Inkorg, Uppföljningar och Samtal), Körningar, Listor och "
            "Kampanjer.\n"
            "• Support: supportagenten. Under Support står Översikt, Ärenden, Testchatt och "
            "Överlämnade.\n"
            "• Kunder (Bolag, Personer, Affärer och Uppgifter) och Data (Synk, Spärrar och "
            "Utvecklare) syns när ni har tillägget Snajp CRM.\n"
            "• Inställningar: företaget, Iris, supporten och kontot.\n"
            "Vilka delar som syns beror på vilka agenter och tillägg ni har.\n"
            "Överst i sidofältet står ert företagsnamn. Tryck på det för att öppna menyn med Iris "
            "inställningar, byte av språk, Mörkt läge, Kontakt, Dataskydd och Hjälp och fel. I Hjälp "
            "och fel frågar du om Snajp och rapporterar fel. Sök eller hoppa till tar dig till en sida "
            "utan att du behöver leta i menyn, och Notiser visar det som hänt, till exempel ett nytt "
            "svar från ett lead. Lärande, där du godkänner eller avfärdar agenternas förslag, står "
            "inte i menyn: skriv namnet i Sök eller hoppa till."
        ),
    },
    {
        "title": "Snajp CRM: Översikt, startsidan",
        "noder": ("vy:oversikt",),
        "kontrolltal": "7c776102a498",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": ("components/crm/app/OversiktVy.tsx", "components/crm/app/KomIgangKort.tsx", "lib/crm/navigering.ts"),
        "etiketter": ("Svar från leads", "Ärenden som väntar", "Väntar på dig", "Leads-översikt", "Support-översikt",
                      "Kom igång", "Ange tid", "Välj hur ni skickar", "Fyll i företagsnamnet",
                      "Länka till er integritetspolicy"),
        "content": (
            "Översikt är startsidan i Snajp CRM. Överst står nyckeltalen, till exempel Svar från "
            "leads med antalet utkast att granska och Ärenden som väntar. Därunder står Väntar på "
            "dig, med uppgifterna den närmaste veckan, de närmaste bokade mötena och Ange tid för "
            "ett möte som är bokat men saknar tid; ett tryck öppnar konversationen. Sedan en ruta per del: Leads med nya leads och svar per vecka och den senaste "
            "körningen, och Support med inkomna och besvarade ärenden. Varje ruta har en länk till "
            "sin del, Leads-översikt och Support-översikt. Med tillägget Snajp CRM visas också "
            "de senaste synkarna. Bolagen själva står under Kunder › Bolag. "
            "Vilka rutor som syns beror på vilka agenter och tillägg ni har. En ny arbetsyta ser "
            "också Kom igång överst: stegen fram till den första körningen, med en knapp till "
            "rätt sida för varje steg. Med Leads står också Välj hur ni skickar, Fyll i "
            "företagsnamnet och Länka till er integritetspolicy som steg, eftersom utskicken stoppas "
            "utan dem: utan valet och utan namnet stoppas varje mejl, utan länken mejl till en "
            "namngiven person. Välj hur ni skickar leder till Inställningar › Företaget › Mejl. "
            "Bara arbetsytans ägare och admin kan välja, och andra ser att en admin behöver göra det. Ett "
            "ifyllt steg bockas av. Rutan försvinner efter den första körningen, men står kvar "
            "tills valet, namnet och länken finns."
        ),
    },
    {
        "title": "Snajp CRM: Leads, sidorna och vad de visar",
        "noder": ("vy:leads", "vy:leads/alla"),
        "kontrolltal": "1c4a02d24170",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": ("lib/crm/navigering.ts", "components/crm/app/kit.tsx", _IRIS, "lib/crm/iris/lead.ts", "lib/prospekt.ts",
                   "lib/crm/mejl.ts"),
        "etiketter": ("Leads-översikt", "Kör Iris", "Att bearbeta", "Utkast att granska", "Möten bokade", "Skickat från",
                      "Svar som väntar på dig", "Senaste utkasten", "Senaste körningarna", "Research pågår", "Bearbetade", "Signal",
                      "Bortvalda", "Arkiverade", "Bedömning", "Historik", "Källa", "Konversationer", "Inkorg", "Samtal",
                      "Utkast", "Uppföljningar", "Körningar", "Listor", "Kampanjer"),
        "content": (
            "Leads är Iris, leadsagenten som hittar bolag, läser deras webbplatser och skriver "
            "utkast till mejl. I Snajp CRM står sju poster under Leads i sidofältet, och två av "
            "dem har flikar högst upp på sidan:\n"
            "• Översikt (Leads-översikt): nyckeltalen Att bearbeta, Utkast att granska, svaren de "
            "senaste fyra veckorna och Möten bokade, där äldre möten som saknar en bekräftad tid står "
            "som en egen delsiffra. Därunder står Svar som väntar på dig, Senaste "
            "utkasten, nya leads och svar per vecka, leadsen i listan per status och Senaste "
            "körningarna. Knappen Kör Iris står här.\n"
            "• Leads: alla leads i en lista. Flikarna Ny, Att bearbeta och Bearbetade snävar in "
            "listan, och under Fler står Research pågår, Bortvalda och Arkiverade. Ett lead "
            "flyttas till Bearbetade så fort utkastet är godkänt eller skickat, utan att sidan "
            "behöver laddas om. Ett tryck på texten under Signal visar hela texten i en ruta. "
            "Ett lead öppnas i en panel till höger med Bedömning, Historik och Källa. Under "
            "Historik står varje skickat mejl med raden Skickat från: adressen mejlet gick från "
            "och vart svaret går. Sidan har två flikar, Leads och Utkast. Utkast visar det som "
            "väntar på ditt ja, det som skickas snart och det som är skickat. Knappen Körningar i "
            "sidhuvudet leder till Körningar.\n"
            "• Konversationer: tre flikar. Inkorg är svar från leads, med Iris utkast till svar. "
            "Uppföljningar är bolag som fått mejl utan att svara. Samtal är återkopplingen och "
            "ringlistan.\n"
            "• Körningar: varje körning med förlopp och utfall.\n"
            "• Listor: beställda och importerade listor, och er kundlista.\n"
            "• Produkter: det ni säljer, var produkt med sin målgrupp, sina erbjudanden, sina mejl "
            "och sina körningar.\n"
            "• Kampanjer: utskick till en lista ni redan har."
        ),
    },
    {
        "title": "Snajp CRM: så kör du Iris",
        "noder": ("vy:leads/korningar",),
        "kontrolltal": "24389c9f7313",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_IRIS}/KorIris.tsx", f"{_IRIS}/KorningVy.tsx", f"{_IRIS}/KorningarVy.tsx",
                   f"{_IRIS}/IrisOversiktVy.tsx", f"{_IRIS}/StrukturVal.tsx"),
        "etiketter": ("Kör Iris", "Antal leads", "Omfattning", "Research och utkast", "Bara research", "Produkt",
                      "Iris väljer för varje bolag",
                      "Filtrera", "Egna bolag", "Starta körningen", "Pausa", "Fortsätt körningen", "Avbryt körningen",
                      "Tratten", "Kontaktade", "Bokade möten"),
        "content": (
            "Nya leads får ni genom att köra Iris: en körning där Iris letar bolag i er "
            "målgrupp, researchar dem och skriver utkast.\n"
            "1. Gå till Leads › Översikt eller Leads › Körningar och tryck Kör Iris.\n"
            "2. Fyll i Antal leads, 1 till 200. Talet räknar leverbara leads, inte bolag som "
            "prövas. Välj Omfattning: Research och utkast, eller Bara research. Har ni fler än en "
            "produkt väljer du också Produkt: en av dem, eller Iris väljer för varje bolag. Mejlen "
            "skrivs i produktens upplägg, och en körning för en viss produkt letar i produktens "
            "målgrupp.\n"
            "3. Vill du snäva in just den här körningen trycker du Filtrera. Där kan du också lägga "
            "in Egna bolag. Filtret gäller bara körningen och ändrar inte den sparade målgruppen. "
            "Utan filter letar Iris i den sparade målgruppen.\n"
            "4. Tryck Starta körningen.\n"
            "Körningen fortsätter på servern, så du kan lämna sidan och komma tillbaka. Under "
            "Leads › Körningar står varje körning med förlopp och utfall. Öppna körningen för att "
            "trycka Pausa, Fortsätt körningen eller Avbryt körningen. Vid paus eller avbrott blir "
            "bolag som redan researchas klara, men inga nya startas. Ett avbrott går inte att "
            "ångra. Körningens sida visar också Tratten: hur många bolag som undersöktes och i "
            "vilket steg de föll bort. När utskicken gått står också körningens leads efteråt på "
            "samma rad: Kontaktade (och hur många som svarat), Uppföljningar och Bokade möten, "
            "leadsen med ett bokat möte.\n"
            "Hittar körningen färre leads än du beställt står skälet i körningens utfall, till "
            "exempel att det inte fanns fler bolag i målgruppen. Pröva då en bredare målgrupp."
        ),
    },
    {
        "title": "Snajp CRM: så godkänner du ett utkast",
        "noder": ("vy:leads/utkast",),
        "kontrolltal": "25d50e9bd7e2",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_IRIS}/UtkastVy.tsx", f"{_IRIS}/Utkastredigerare.tsx", f"{_IRIS}/UtkastPanel.tsx",
                   "lib/crm/iris/installningar.ts", "lib/crm/iris/utkast.ts", f"{_INST}/iris", "lib/crm/beredskap.ts"),
        "etiketter": ("Att granska", "Skickas snart", "Skickat", "Ämnesrad", "Mejltext", "Skriv om", "Skicka provmejl",
                      "Godkänn och skicka", "Avvisa", "Bara utkast", "Hur långt agenterna får gå"),
        "content": (
            "Med inställningen Bara utkast skickas ingenting förrän du godkänt det: Iris "
            "skickar då aldrig ett mejl utan att du godkänner. Om Iris får skicka själv "
            "styrs under Iris inställningar, vid Hur långt agenterna får gå.\n"
            "1. Gå till Leads och välj fliken Utkast högst upp. Vyn Att granska visar utkasten som "
            "väntar på ditt ja.\n"
            "2. Öppna ett utkast. Du ser mottagaren, Ämnesrad och Mejltext, och under texten "
            "signaturen och foten så som mottagaren ser dem. Signatur och fot läggs till av Snajp. "
            "Du kan ändra ämnesraden och texten själv, eller trycka Skriv om och låta Iris skriva "
            "om utkastet.\n"
            "3. Vill du se mejlet i din egen inkorg först trycker du Skicka provmejl.\n"
            "4. Tryck Godkänn och skicka. Avvisa tar bort utkastet ur granskningen.\n"
            "Saknas något för att mejlet ska kunna gå ut, till exempel valet av hur ni skickar, "
            "säger raden vad som saknas och har en knapp till inställningen som åtgärdar det. "
            "Samma besked kommer när du skickar från en körning, en kampanj eller en konversation. "
            "Hur ni skickar väljer arbetsytans ägare: är du inte ägare står det att en admin "
            "behöver välja.\n"
            "Godkända mejl står under Skickas snart. De går ut ett i taget, ungefär ett i minuten, "
            "vardagar 08 till 16. Ett svar i en konversation där bolaget har svarat går till 17. "
            "Tiden som visas är en uppskattning: en spärr eller ett svar "
            "däremellan flyttar resten. Under Skickat står varje mejl med sitt läge, till exempel "
            "Svarat, Möte eller Ej intresserad."
        ),
    },
    {
        "title": "Snajp CRM: Konversationer, svar från leads",
        "noder": ("vy:leads/konversationer",),
        "kontrolltal": "c4b04360a473",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_IRIS}/KonversationerVy.tsx", f"{_IRIS}/Konversation.tsx", f"{_IRIS}/Utkastredigerare.tsx",
                   "lib/leads/mote.ts", "lib/leads/konversationer.ts"),
        "etiketter": ("Att göra", "Inkommande", "Svarsutkast", "Skriv om", "Godkänn och skicka", "Kassera",
                      "Lägg in ett mejl skickat utanför Snajp", "Händelselogg", "Tid förhandlas", "Möte bokat",
                      "Mötestid"),
        "content": (
            "Under Leads › Konversationer, fliken Inkorg, ser du svaren från era leads. När ett bolag "
            "svarar på ett mejl från Iris hamnar svaret här. Sidans andra flikar är Uppföljningar och "
            "Samtal. Inkorgens vyer är Att göra, Alla och Inkommande. Välj en konversation i listan, så visas "
            "hela tråden, med Iris utkast till svar sist under Svarsutkast.\n"
            "Ofta finns två eller tre förslag att byta mellan. Lägg till en tid sätter in en dag och ett "
            "klockslag i mejlet. Du kan ändra texten själv eller trycka Skriv om. Tryck sedan Godkänn och skicka, eller "
            "Kassera om utkastet inte ska användas. Lägg in ett mejl skickat utanför Snajp lägger "
            "till ett mejl ni skickat från en annan brevlåda, så att tråden blir hel. Händelselogg "
            "visar vad som hänt i konversationen.\n"
            "Säger bolaget ja utan en bestämd tid står konversationen kvar i Svarat med etiketten Tid "
            "förhandlas, och Iris svarsutkast bekräftar deras tid eller föreslår en dag. Möte bokat "
            "blir den först när tiden är bekräftad och bekräftelsen med kalenderinbjudan har gått ut; "
            "sätter du steget själv kan du ange en Mötestid.\n"
            "Ett svar om pris får ett utkast som du bör läsa noga. Vill bolaget förhandla, eller gäller "
            "svaret avtal, juridik, personuppgifter eller ett klagomål, skriver Iris inget utkast utan "
            "lämnar svaret till dig. Vad du får mejl om styrs under Iris inställningar, fliken Överlämning."
        ),
    },
    {
        "title": "Snajp CRM: Uppföljningar",
        "noder": ("vy:leads/uppfoljningar",),
        "kontrolltal": "dfb03b992fc8",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_IRIS}/UppfoljningarVy.tsx", f"{_INST}/iris"),
        "etiketter": ("Väntar på ditt ja", "Nästa uppföljning", "Skickade", "Inget svar", "Automation"),
        "content": (
            "Under Leads › Konversationer, fliken Uppföljningar, står bolag som fått mejl utan att "
            "svara. Vyn Väntar på ditt ja visar uppföljningar som är skrivna och väntar på att du godkänner dem. Nästa "
            "uppföljning visar när nästa är dags för varje bolag, Skickade visar de som gått "
            "ut, och Inget svar visar bolagen som fått alla uppföljningar utan att svara.\n"
            "Iris skriver förfallna uppföljningar en gång i timmen. Varje uppföljning väntar på "
            "ditt ja innan den skickas, och ett svar från bolaget stoppar resten. Under Nästa "
            "uppföljning kan du markera bolag och skapa uppföljningen direkt, utan att vänta.\n"
            "Efter hur många vardagar utan svar en uppföljning ska gå, och hur många uppföljningar ett "
            "bolag får som mest, ställs in under Iris inställningar, fliken Automation. 0 betyder ingen "
            "uppföljning."
        ),
    },
    {
        "title": "Snajp CRM: Samtal, återkopplingen och ringlistan",
        "noder": ("vy:leads/samtal",),
        "kontrolltal": "ec83250b65c2",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_IRIS}/SamtalVy.tsx", "lib/crm/iris/samtal.ts", "lib/crm/iris/lead.ts", "lib/leads/suite.ts",
                   "lib/leads/konversationer.ts"),
        "etiketter": ("Återkoppling", "Ringlista", "Ringd", "Utfall", "Ej svar", "Återkom", "Ej intresserad",
                      "Kontakta inte", "Möte bokat", "Spara samtalet"),
        "content": (
            "Ringlistan och återkopplingen hittar du under Leads › Konversationer, fliken Samtal, som "
            "har två delar.\n"
            "• Återkoppling: kontaktade leads med telefonnummer, äldst kontakt först. De som ska "
            "ringas i dag står överst.\n"
            "• Ringlista: bolag utan mejladress men med telefon och namngiven VD. Numret är "
            "bolagets och antas gå till VD.\n"
            "Numret kan gå till någon annan än VD när bolaget har flera anställda; antalet "
            "anställda står i leadets panel.\n"
            "Efter ett samtal trycker du Ringd, väljer Utfall och trycker Spara samtalet. Vad som "
            "händer sedan beror på utfallet du väljer:\n"
            "• Ej svar: bolaget kommer tillbaka i listan efter två arbetsdagar.\n"
            "• Återkom: bolaget kommer tillbaka i listan den dag du väljer.\n"
            "• Ej intresserad: leadet blir förlorat, väntande utskick ställs in och bolaget lämnar "
            "listan.\n"
            "• Kontakta inte: leadet spärras, kontaktmejlet läggs i spärrlistan och alla utskick "
            "stoppas.\n"
            "• Möte bokat: leadet går till Möte, väntande utskick ställs in och bolaget lämnar "
            "listan.\n"
            "Du kan skriva en anteckning. Ett sparat samtal står i leadets historik och i "
            "konversationen, och går inte att ändra i efterhand."
        ),
    },
    {
        "title": "Snajp CRM: Listor, beställ, importera och er kundlista",
        "noder": ("vy:leads/listor",),
        "kontrolltal": "a89613a64701",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_IRIS}/ListorVy.tsx", f"{_IRIS}/ListaVy.tsx", f"{_IRIS}/ListImport.tsx",
                   f"{_IRIS}/SkyddadLista.tsx", "lib/addons.ts"),
        "etiketter": ("Beställ en lista", "Importera lista", "Befintliga kunder", "Ladda upp kundlista", "Ladda ner CSV",
                      "Leadslistor", "Kombinera", "Skyddad", "Läsbar", "Står bolaget på listan?"),
        "content": (
            "Under Leads › Listor står egna listor ur ert CRM eller ett kalkylblad, och listor ni "
            "beställt. Varje bolag i en lista öppnas som ett lead, och Skapa utkast gör samma "
            "research och utkast som för Iris-leads.\n"
            "• Beställ en lista: beskriv vilka bolag listan ska hitta och hur många. Agenten bygger "
            "listan i bakgrunden, utan utkast och utan utskick, och den räknas mot er dagliga "
            "budget. Listorna är bredare och kallare än Iris: bolag med VD:ns telefon eller mejl, "
            "för samtal eller ett mer generellt utskick. Ett bolag som redan är ett Iris-lead, står "
            "i en annan lista eller är er befintliga kund kommer aldrig med.\n"
            "• Importera lista: välj en fil (CSV, text eller Excel), para ihop kolumnerna och "
            "granska raderna. Filen läses i webbläsaren och inget sparas förrän du importerar. "
            "Granskningen säger varför en rad hoppas över.\n"
            "• Befintliga kunder: med Ladda upp kundlista laddar ni upp er kundlista. Iris och "
            "listorna hoppar sedan över de bolagen, så att ni aldrig får en befintlig kund som "
            "lead. Listan lagras Skyddad om ni inte väljer annat: webbläsaren räknar om "
            "organisationsnummer, namn och webbadress till kontrollsummor, och bara summorna "
            "sparas. En skyddad lista går inte att läsa eller ladda ner i efterhand, men öppnad "
            "svarar den ja eller nej på Står bolaget på listan? för ett bolag i taget. Välj Läsbar om ni vill "
            "arbeta kunderna i Snajp CRM. En läsbar lista blir skyddad genom att ni laddar upp "
            "filen igen som Skyddad och tar bort den gamla.\n"
            "Att beställa och importera listor hör till tillägget Leadslistor. Befintliga kunder "
            "finns utan tillägget.\n"
            "En öppnad lista har Ladda ner CSV, Processa om och Skapa utkast. Markera två eller "
            "fler klara listor och tryck Kombinera för att slå ihop dem."
        ),
    },
    {
        "title": "Snajp CRM: Kampanjer",
        "noder": ("vy:leads/kampanjer",),
        "kontrolltal": "60900fd60932",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_IRIS}/KampanjerVy.tsx",),
        "etiketter": ("Ny kampanj", "Kampanjens namn", "Ämnesrad", "Text efter hälsningen", "Skapa kampanj"),
        "content": (
            "Leads › Kampanjer är ett utskick till en lista ni redan har.\n"
            "1. Tryck Ny kampanj.\n"
            "2. Fyll i Kampanjens namn, välj mottagare (en lista eller en körning) och skriv "
            "Ämnesrad och Text efter hälsningen.\n"
            "3. Tryck Skapa kampanj.\n"
            "Varje mottagare får Hej med sitt förnamn när kontakten är styrkt, annars bara Hej, "
            "och sedan er text, utan research. Högst 1 000 mottagare. Bolag utan mejladress, "
            "dubbletter och bolag som redan har ett utkast som väntar hoppas över. Utkasten hamnar "
            "i granskningen under Leads, fliken Utkast, och inget skickas förrän ni godkänt dem.\n"
            "Erbjudandena Iris får använda i mejlen står per produkt, under Leads › Produkter, "
            "fliken Erbjudanden."
        ),
    },
    {
        "title": "Snajp CRM: Produkter, målgrupp, erbjudanden, mejl och test",
        "noder": ("vy:leads/produkter",),
        "kontrolltal": "cef3b722adf5",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_IRIS}/ProdukterVy.tsx", f"{_IRIS}/ProduktVy.tsx", f"{_IRIS}/ProduktMejl.tsx",
                   f"{_IRIS}/Erbjudanden.tsx", "lib/crm/iris/produkter.ts"),
        "etiketter": ("Lägg till produkt", "Spara produkten", "Målgrupp", "Lägg till segment", "Spara målgruppen",
                      "Erbjudanden", "Nytt erbjudande", "Mejlets form", "Lägg till erbjudandet",
                      "Mejl", "Nytt upplägg", "Gör till standard", "Visa exempel", "Starta ett test", "Avsluta testet",
                      "Kör Iris för produkten", "Ta tillbaka produkten"),
        "content": (
            "Under Leads › Produkter står det ni säljer, en produkt i taget. Har ni en enda "
            "produkt öppnas den direkt. Tryck Lägg till produkt för en ny, med namnet och nyttan "
            "för kunden. En produkt har fem flikar:\n"
            "• Översikt: namnet, nyttan, det Iris ska veta om produkten och upp till fem länkar. "
            "Tryck Spara produkten. Här står också vilket mejlupplägg som skriver mejlen just nu.\n"
            "• Målgrupp: branscherna produkten säljs till, i den ordning de passar bäst, och om den "
            "säljs till offentlig sektor och skolor. Tryck Lägg till segment och sedan Spara "
            "målgruppen. När Iris körs för produkten blir segmenten körningens branscher.\n"
            "• Erbjudanden: de erbjudanden Iris får använda i produktens mejl. Iris fördelar de "
            "påslagna erbjudandena mellan bolagen efter vikten och mäter vad som ger svar. "
            "Erbjudandet styr hela mejlet, och mejlet lovar bara det som står i villkoren. Tryck "
            "Nytt erbjudande, ge det ett namn, välj Mejlets form och vikten och skriv villkoren. "
            "Tryck Lägg till erbjudandet. Ett erbjudande kallas ledande först när skillnaden "
            "håller statistiskt, tidigast efter 30 skickade.\n"
            "• Mejl: uppläggen, alltså hur mejlen är byggda. A är Snajps utförliga mejl och B "
            "Snajps korta. De två är låsta. Tryck Nytt upplägg för att bygga ett eget av fälten: "
            "längd, öppning, delarna i ordning, avslut, ämnesrad, en egen instruktion och ett mejl "
            "att ta efter tonen i. Gör till standard väljer upplägget som skriver nya utkast. Visa "
            "exempel skriver ett prov i det sparade upplägget mot ett bolag ur era senaste "
            "körningar. Inget köas och inget skickas, och provet står kvar om du laddar om sidan. "
            "Starta ett test prövar två till fyra upplägg mot varandra, gärna med var sitt "
            "erbjudande: nya leads för produkten fördelas mellan dem efter vikten. Ett upplägg "
            "kallas ledande först när skillnaden håller statistiskt, tidigast efter 30 skickade "
            "per upplägg. Ett upplägg som ingår i ett test går inte att ändra förrän du trycker "
            "Avsluta testet. När du skapar eller skriver om ett utkast börjar valet alltid på "
            "produktens upplägg. Väljer du A eller B för ett lead som står i testet lämnar leadet "
            "testet och räknas inte i det.\n"
            "• Körningar: körningarna som beställts för produkten. Kör Iris för produkten startar "
            "en körning i produktens målgrupp, och mejlen skrivs om just den produkten.\n"
            "Ändringar gäller nya utkast. En arkiverad produkt används inte i nya körningar och "
            "avslutar sitt test. Den står under Arkiverade, och Ta tillbaka produkten gör den "
            "aktiv igen."
        ),
    },
    {
        "title": "Snajp CRM: Körningar och autopiloten",
        "noder": ("vy:leads/korningar",),
        "kontrolltal": "24389c9f7313",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_IRIS}/KorningarVy.tsx", f"{_IRIS}/KorningVy.tsx", f"{_INST}/iris", "lib/crm/iris/installningar.ts"),
        "etiketter": ("Pågår", "Klara", "Misslyckade", "Tratten", "Autopilot", "Leads per vardag", "Automation",
                      "Hur långt agenterna får gå"),
        "content": (
            "Leads › Körningar visar varje körning med typ, status, leads av beställt antal, "
            "undersökta bolag och utfall. Filtren är Alla, Pågår, Klara och Misslyckade, och sidan "
            "följer förloppet medan en körning pågår. Öppna en körning för att se Tratten, de "
            "bortvalda bolagen och vad körningen kördes med. En körning som avbröts av en omstart "
            "hos Snajp markeras som misslyckad och kan köras om.\n"
            "Autopilot startar en körning med research och utkast varje vardag från 06:00, utom "
            "helgdagar. Den slås på under Iris inställningar, fliken Automation, där ni också "
            "anger Leads per vardag, 1 till 50. Uppföljningar räknas in: de skrivs först, och "
            "resten blir nya leads. Autopilotens körningar syns under Körningar som vilken "
            "Iris-körning som helst. Vad som skickas utan ert ja styrs av Hur långt agenterna får "
            "gå."
        ),
    },
    {
        "title": "Snajp CRM: Iris inställningar, målgrupp, produkter och automation",
        "noder": ("installning:iris",),
        "kontrolltal": "a1eb7da61ce4",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_INST}/iris", "lib/crm/iris/installningar.ts", "components/crm/app/Arbetsytemeny.tsx",
                   "lib/crm/installningar.ts", "lib/crm/vyregister.ts", "components/settings/AgentOnskemal.tsx"),
        "etiketter": ("Iris inställningar", "Målgrupp och automation", "Profil och målgrupp", "Vad ni säljer",
                      "Automation", "Överlämning", "Utskick", "Önskemål", "Spara målgruppen",
                      "Hur långt agenterna får gå", "Bara utkast", "Första kontakten", "Till bokat möte",
                      "Produkter och målgrupp", "Till produkterna", "Låt produkten avgöra",
                      "Förhandsgranska", "Mötena", "Vem håller mötena", "Mötets längd", "Mötesdagar", "Förvald form"),
        "content": (
            "Iris inställningar nås på tre sätt: i menyn under ert företagsnamn överst i "
            "sidofältet, med knappen Iris inställningar under Leads › Körningar, och under "
            "Inställningar › Iris › Målgrupp och automation. Sidan har sex flikar.\n"
            "• Profil och målgrupp: här ändrar du målgruppen Iris letar i, med branscher, branscher att undvika, "
            "stad, regioner, SNI-koder, antal anställda, beslutsfattarroller, signaler som krävs "
            "och egna kriterier. Målgruppen styr urvalet, inte tonen. Tryck Spara målgruppen. Här "
            "står också Hur långt agenterna får gå: Bara utkast, Första kontakten eller Till bokat "
            "möte. Med Bara utkast skickas ingenting förrän du godkänt det. Med Första kontakten "
            "skickar agenten första mejlet själv, och uppföljningarna väntar på dig.\n"
            "• Vad ni säljer: Produkter och målgrupp visar era produkter med var sin målgrupp. "
            "Produkterna, målgrupperna och erbjudandena ändrar ni under Leads › Produkter: tryck "
            "Till produkterna.\n"
            "• Automation: autopiloten, förbedömningen, och om utkast och uppföljningar ska skrivas "
            "automatiskt för varje typ av lead. Mejlen i automatiska körningar skrivs i varje "
            "produkts upplägg. Har ni valt A eller B här tidigare gäller det valet tills ni trycker "
            "Låt produkten avgöra, och de leaden räknas inte i produktens test.\n"
            "• Överlämning: när Iris lämnar över till dig, till exempel vid ett svar om pris och "
            "budget. Under Så låter Iris i svar och uppföljningar väljer du ton, tilltal och hälsning. "
            "Här står också Mötena: Vem håller mötena (den valda, annars arbetsytans ägare), "
            "Mötets längd, Mötesdagar, de tidigaste och senaste tiderna och Förvald form. Iris "
            "föreslår en dag ur dem. Har den som håller mötena kopplat sin kalender skapas mötet där "
            "och Iris föreslår bara tider då personen är ledig; annars bär bekräftelsen en "
            "kalenderfil.\n"
            "• Utskick: avsändaren, schemat och spärrlistan. Signaturen skrivs under Inställningar › Mejl › "
            "Signatur; Öppna Signatur leder dit.\n"
            "• Önskemål: skriv med egna ord vad Iris ska göra annorlunda. Önskemålen styr ton och "
            "fokus, inte reglerna för vad Iris får påstå. Tryck Förhandsgranska, så ser ni "
            "ändringarna innan något sparas."
        ),
    },
    {
        "title": "Snajp CRM: Inställningar",
        "noder": ("installning:foretaget", "installning:vad-ni-saljer", "installning:rost", "installning:team", "installning:plan", "installning:tillagg", "installning:notiser", "installning:tema", "installning:dataskydd"),
        "kontrolltal": "de71e6405e8c",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": ("lib/crm/installningar.ts", "lib/crm/vyregister.ts", _INST),
        "etiketter": ("Företaget", "Vad ni säljer", "Kunskapsbas", "Så ska agenten låta", "Målgrupp och automation",
                      "Mejl", "När agenten får svara själv", "Kanaler", "Integrationer", "Plan och fakturering",
                      "Tillägg", "Notiser", "Tema", "Team", "Dataskydd", "Bjud in", "Spara affärskontexten",
                      "Uppgifter i utskicken", "Spara uppgifterna", "Integritetspolicy"),
        "content": (
            "Inställningar i Snajp CRM är uppdelade i delar:\n"
            "• Företaget: Företaget, Vad ni säljer, Kunskapsbas, Så ska agenten låta och Mejl. Under "
            "Mejl väljer ni hur era mejl skickas och kopplar era inkorgar.\n"
            "• Iris: Målgrupp och automation.\n"
            "• Support: När agenten får svara själv, Inkorgar, Kanaler och Integrationer.\n"
            "• Kontot: Team, Plan och fakturering, Tillägg, Notiser, Kalender, Tema, Säkerhet och Dataskydd. "
            "Fakturering hittar du alltså under Kontot: Plan och fakturering visar ert paket, "
            "priset står i ert avtal och ingen kortbetalning görs i appen. Under Team bjuder "
            "arbetsytans ägare och admin in kollegor med Bjud in. Tillägg visar vilka tillägg ni har, "
            "Notiser, Kalender och Tema gäller bara dig, Säkerhet avgör om Snajps support får öppna "
            "arbetsytan, och Dataskydd säger hur ni skickar vidare en begäran om en persons uppgifter.\n"
            "Under Företaget står kortet Uppgifter i utskicken: Företagsnamn, Org.nr, Postadress och "
            "Integritetspolicy, som foten under varje leadsmejl visar. Ändra och tryck Spara "
            "uppgifterna. Utan företagsnamnet stoppas varje utskick, och utan länken till er "
            "integritetspolicy stoppas mejl till en namngiven person; mejl till adresser som info@ "
            "går ut. Org.nr och postadress stoppar aldrig något och visas när de finns. Länken letas "
            "upp på er webbplats när arbetsytan skapas. Började ni med Testa först letas den upp när "
            "ni startar provperioden. En länk som hittats på det sättet är märkt Hittad på er "
            "webbplats: kontrollera att den går till er egen policy och tryck Spara uppgifterna, så "
            "står den som er egen. Hittas ingen fyller ni i den här. Företagsnamnet är "
            "det mottagaren ser; arbetsytans namn i kortet Arbetsytan syns bara för er.\n"
            "Vad ni säljer fyller ni i med fyra fält: vad ni säljer, vem ni säljer till, "
            "erbjudandet och nästa steg ni vill ha. Tryck Spara affärskontexten. Båda agenterna "
            "läser den. Så ska agenten låta är röstdokumentet, som styr tonen och orden i utskick "
            "och svar, inte reglerna för vad agenterna får påstå."
        ),
    },
    {
        "title": "Snajp CRM: Mejl, hur era mejl skickas och vart svaren går",
        "noder": ("installning:mejl",),
        "kontrolltal": "6f8ec8f55b6e",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_INST}/MejlSektion.tsx", f"{_APP}/mejl", "lib/crm/mejl.ts", f"{_INST}/InkorgarSektion.tsx",
                   f"{_INST}/inkorgar", "lib/crm/vyregister.ts"),
        "etiketter": ("Mejl", "Så går era mejl i dag", "Hur ni skickar", "Välj hur ni skickar", "Snajp-adress",
                      "Kopplad inkorg", "Egen domän", "Spara valet", "Lägg till domänen", "Kontrollera", "Namn och svar", "Namn som mottagaren ser",
                      "Skicka svaren till", "Visa svaren i Snajp", "Inkorgar", "Koppla inkorg"),
        "content": (
            "Under Inställningar › Företaget › Mejl bestämmer ni varifrån era leadsmejl går och vart "
            "svaren kommer. Sidan har fyra kort.\n"
            "• Så går era mejl i dag: adressen mejlen går från, vart svaren går och om svaren syns "
            "i Snajp. Står det att inget utskick går än säger kortet vad som saknas.\n"
            "• Hur ni skickar: välj ett av tre sätt och tryck Spara valet. Inget mejl går ut förrän "
            "valet är gjort. Körningar och utkast fungerar som vanligt under tiden, och valet går "
            "att byta när som helst. Bara arbetsytans ägare och admin kan välja. Har ni Leads och inget val "
            "är gjort får ägaren eller adminen rutan Välj hur ni skickar vid inloggningen. Den går inte att "
            "stänga utan ett val, och valet är samma som här. Säljare och läsare ser inte rutan: "
            "när de försöker godkänna ett utkast står det att en admin behöver välja.\n"
            "  Snajp-adress: mejlen går från en adress hos Snajp med ert företagsnamn. Det är klart "
            "direkt. Adressen har ingen egen inkorg, så ni anger vart svaren ska skickas vidare.\n"
            "  Kopplad inkorg: svaren kommer till er egen inkorg och syns i Snajp. Med Gmail, Google "
            "Workspace, Outlook eller Microsoft 365 trycker ni Logga in med Google eller Logga in med "
            "Microsoft och godkänner åtkomsten. Då går mejlen från er egen adress, och det tar ungefär "
            "två minuter. iCloud och andra brevlådor med IMAP kopplas med ett app-lösenord. Då läses "
            "inkorgen, men mejlen går från er Snajp-adress.\n"
            "  Egen domän: mejlen går från en adress på er egen domän. Fyll i domänen och adressen "
            "och tryck Lägg till domänen. Då får ni några rader att lägga in hos den som sköter er "
            "domän. Tryck sedan Kontrollera. Det brukar vara klart inom ett dygn, och tills dess går "
            "mejlen från er Snajp-adress.\n"
            "• Namn och svar: Namn som mottagaren ser står före adressen i mottagarens inkorg. "
            "Skicka svaren till är adressen svaren går till när ingen inkorg är kopplad. Finns "
            "reglaget Visa svaren i Snajp tar Snajp emot svaren, visar dem under Konversationer och "
            "skickar dem vidare till er.\n"
            "• Inkorgar: brevlådorna Snajp hämtar mejl ur. Tryck Koppla inkorg och följ stegen. Med "
            "en kopplad inkorg kommer svaren på era leadsmejl in under Konversationer, och "
            "supportagenten hämtar kundmejlen ur den."
        ),
    },
    {
        "title": "Snajp CRM: Signatur, det som står sist i era mejl",
        "noder": ("installning:mejl/signatur",),
        "kontrolltal": "f438a864630a",
        "category": "teknisk_support",
        "yta": "crm",
        # Fotkort.tsx står här sedan fas 7 (planen för den autonoma supportagenten): kortet om foten
        # ritas på samma sida, och artikeln ska märka när det ändras.
        "kallor": (f"{_INST}/SignaturSektion.tsx", f"{_INST}/Fotkort.tsx", "lib/crm/signatur.ts", "lib/crm/vyregister.ts"),
        "etiketter": ("Vems signatur", "Signaturen du ändrar", "Företagets signatur (standard)",
                      "Lägg signaturen under mejlen", "Använd en egen signatur", "Nya utskick",
                      "Uppföljningar och svar", "Bildens storlek", "Ta bort bilden", "Skicka testmejl till mig",
                      "Spara signaturen", "Så ser mottagaren det", "Foten under signaturen"),
        "content": (
            "Under Inställningar › Företaget › Mejl › Signatur skriver ni signaturen som står under "
            "era leadsmejl, efter texten och före den lagstadgade foten. Fliken Signatur syns under "
            "Mejl när Mejl är vald.\n"
            "• Vems signatur: i listan Signaturen du ändrar väljer arbetsytans ägare och admin "
            "Företagets signatur (standard) eller en användares egen. En säljare ser bara sin egen. "
            "En användares egen signatur läggs under mejlen till de leads hen är ansvarig för; alla "
            "andra mejl får företagets. Reglaget Lägg signaturen under mejlen slår av och på "
            "företagets signatur, och Använd en egen signatur gör detsamma för en användare.\n"
            "• Editorn fungerar som i Gmail: fet, kursiv och understruken text, storlek, färg och "
            "länkar. Lägg in en bild eller bifoga en fil från datorn (bilder, PDF och Office-filer, "
            "högst 5 MB). Klicka på bilden för Bildens storlek: Liten, Mellan, Stor eller ett eget "
            "mått, och Ta bort bilden. Text som klistras in från Word eller en webbsida rensas från "
            "främmande formatering.\n"
            "• Lägg signaturen under: kryssa i Nya utskick, Uppföljningar och svar eller båda. Minst "
            "en måste vara ikryssad.\n"
            "• Skicka testmejl till mig skickar signaturen till din egen adress från er "
            "avsändaradress, med osparade ändringar, så att du ser den i en riktig inkorg. Tryck "
            "Spara signaturen när den är klar. Så ser mottagaren det visar mejlet både som nytt "
            "utskick och som uppföljning.\n"
            "• En sparad signatur byts också i alla utkast som inte har skickats, både de som väntar "
            "på granskning och de som är godkända och står i kö. Den byts igen när mejlet skickas, så "
            "det du ser i utkastet är det som går ut.\n"
            "• Foten står i kortet Foten under signaturen, längre ned på samma sida."
        ),
    },
    {
        "title": "Snajp CRM: Team, roller och insyn",
        "noder": ("installning:team",),
        "kontrolltal": "cb6f7c1513f5",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_INST}/TeamSektion.tsx", "lib/crm/konto.ts", f"{_IRIS}/Ansvarig.tsx"),
        "etiketter": ("Bjud in", "Ägare", "Admin", "Säljare", "Läsare", "Insyn", "Alla produkter", "Valda produkter",
                      "Bara leads där personen är ansvarig", "Får köra Iris", "Ändra roll och insyn",
                      "Ta bort inbjudan", "Ansvarig"),
        "content": (
            "Under Inställningar › Kontot › Team ser ni vilka som är med i arbetsytan och vilka "
            "inbjudningar som väntar. Bara ägaren och admin ser Team och bjuder in kollegor.\n"
            "Det finns fyra roller:\n"
            "• Ägare: allt, också betalningen och kontot.\n"
            "• Admin: allt utom betalningen, alltså teamet, inkorgen, företaget, produkterna och "
            "körningarna.\n"
            "• Säljare: arbetar med leadsen inom sin insyn, godkänner utkast, ringer, svarar och "
            "antecknar.\n"
            "• Läsare: följer arbetet inom sin insyn men rör ingenting.\n"
            "Tryck Bjud in, skriv adressen personen ska skapa sitt konto med och välj roll. Personen "
            "får ett mejl med en länk till registreringen och kommer in i arbetsytan när kontot är "
            "skapat med samma adress. Gick mejlet inte iväg säger kvittot det, och då skickar ni "
            "länken själva. Ta bort inbjudan drar tillbaka en inbjudan som inte använts.\n"
            "Rollerna utom ägare och admin har en Insyn: Alla produkter eller Valda produkter, och "
            "valfritt Bara leads där personen är ansvarig. Med Får köra Iris kan personen dessutom "
            "starta körningar inom sin insyn; utan den visas Kör Iris med skälet. Admin ser alltid "
            "hela arbetsytan. Ändra roll och insyn byter rollen och insynen för en medlem; för en "
            "inbjudan går bara insynen att byta.\n"
            "Varje lead har en Ansvarig, som står i leadpanelen. Den som lägger till leadet eller "
            "startar körningen blir ansvarig, och ägaren och admin kan byta. Leads som lades till "
            "innan ni hade produkter syns bara för den som har insyn i alla produkter."
        ),
    },
    {
        "title": "Snajp CRM: så lägger du till kunskap i kunskapsbasen",
        "noder": ("installning:kunskapsbas",),
        "kontrolltal": "f5812fc1ee3d",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_INST}/KunskapsbasSektion.tsx", f"{_INST}/kunskapsbas", "components/settings/WebbplatsForslag.tsx",
                   "lib/crm/installningar.ts", "lib/crm/vyregister.ts"),
        "etiketter": ("Kunskapsbas", "Ny artikel", "Spara i kunskapsbasen", "Ladda upp filer", "Förslag", "Läs in igen",
                      "Erbjudande och säljfakta"),
        "content": (
            "Kunskapsbasen är det agenterna svarar ur. I Snajp CRM finns den under Inställningar › "
            "Företaget › Kunskapsbas.\n"
            "• Ny artikel: fyll i rubriken och texten agenterna ska svara ur och tryck Spara i "
            "kunskapsbasen. Agenterna svarar ur texten som den står. Har ni texten i PDF eller "
            "Word kopierar ni den och klistrar in den.\n"
            "• Ladda upp filer: varje textfil blir en artikel, med filnamnet som rubrik.\n"
            "• Fliken Förslag: förslag skrivna ur er webbplats, och text ni lagt till från Hjälp "
            "och fel. De blir artiklar först när ni lägger till dem, och era egna texter ändras "
            "inte. Läs in igen läser webbplatsen på nytt.\n"
            "Kategorin Erbjudande och säljfakta är det Iris läser om vad ni säljer."
        ),
    },
    {
        "title": "Snajp CRM: Support",
        "noder": ("vy:support", "installning:kundtjanst"),
        "kontrolltal": "364cc8ce778f",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_APP}/SupportOversiktVy.tsx", f"{_APP}/kit.tsx", "lib/crm/installningar.ts", "lib/crm/navigering.ts",
                   "lib/crm/vyregister.ts",
                   f"{_INST}/KundtjanstSektion.tsx", f"{_INST}/InkorgarSektion.tsx", f"{_INST}/inkorgar"),
        "etiketter": ("Support-översikt", "Inkomna ärenden", "Besvarade av agenten", "Väntar på dig",
                      "Utkast som väntar", "Senaste ärendena", "Alla ärenden", "Hur ärendena besvarades",
                      "Svarstider", "Vad kunderna frågar om", "Ärenden", "Testchatt",
                      "Överlämnade", "När agenten får svara själv", "Inkorgar", "Koppla inkorg", "Kanaler",
                      "Integrationer"),
        "content": (
            "Support är supportagentens del i Snajp CRM. Den har fyra sidor: Översikt, Ärenden, "
            "Testchatt och Överlämnade.\n"
            "• Översikt (Support-översikt): Inkomna ärenden, Besvarade av agenten, svarstiden och "
            "Väntar på dig, följt av inkomna och besvarade per vecka, Utkast som väntar, Senaste "
            "ärendena, Hur ärendena besvarades, Svarstider och Vad kunderna frågar om. "
            "En rad under Senaste ärendena eller Utkast som väntar öppnar ärendet, "
            "och länken Alla ärenden visar resten.\n"
            "• Ärenden: här ser du ärendena, alltså kundmejlen med agentens svar. Där godkänner du "
            "svar och tar över ärenden.\n"
            "• Testchatt: prova agenten mot er egen kunskapsbas.\n"
            "• Överlämnade: samtal agenten lämnat över till en människa, där du svarar kunden.\n"
            "Under Inställningar › Support › När agenten får svara själv väljer ni vad som händer "
            "med svaret i varje fack: utkast som du godkänner, att agenten väljer själv, eller att "
            "ärendet alltid går till en människa. Brevlådorna agenten hämtar kundmejlen ur kopplar "
            "ni under Inställningar › Företaget › Mejl, i kortet Inkorgar, med Koppla inkorg. Gmail och "
            "Outlook kopplas med inloggning hos leverantören. Nya mejl hämtas automatiskt och blir ärenden. Under Kanaler ansluter ni WhatsApp, Messenger, Slack och Teams, och under "
            "Integrationer kopplar ni era egna system, som agenten får som verktyg."
        ),
    },
    {
        "title": "Snajp CRM: Ärenden, kundmejlen och agentens svar",
        "noder": ("vy:support/arenden",),
        "kontrolltal": "209cffe3e00e",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_KT}/ArendenVy.tsx", f"{_KT}/Arende.tsx", "lib/crm/arenden.ts", f"{_IRIS}/Utkastredigerare.tsx",
                   f"{_INST}/NotiserSektion.tsx"),
        "etiketter": ("Ärenden", "Testmail", "Dolda", "Väntar på godkännande", "Eskalerat", "Fel", "Utkast avvisat",
                      "Agentens bedömning", "Beslutslogg", "Förbättra", "Kortare", "Mer personlig",
                      "Godkänn och skicka", "Avvisa", "Ta över ärendet", "Markera som hanterat", "Försök igen",
                      "Dölj", "Flytta till kundtjänst", "Flytta till ärenden", "Synka inkorg", "Koppla inkorg",
                      "Hämta testmail", "Provsortera", "Sortera bort utskick", "Att hantera",
                      "Rör ert konto hos en leverantör"),
        "content": (
            "Under Support › Ärenden står kundmejlen supportagenten har läst, nyast först. Sidan "
            "har vyerna Ärenden, Testmail och Dolda. Testmail finns på riktiga konton, så att "
            "testärenden inte blandas med skarpa. I Dolda ligger det som sorterats bort, till "
            "exempel nyhetsbrev och automatiska utskick.\n"
            "Du kan söka på avsändare, ämne eller text och filtrera på status och fack. Ett ärende "
            "som väntar på ditt ja har statusen Väntar på godkännande, ett som agenten lämnat till "
            "en människa har Eskalerat, och ett där bearbetningen föll har Fel.\n"
            "Välj ett ärende i listan, så visas mejlet med Agentens bedömning, svarsutkastet och "
            "Beslutslogg, som visar vad som hänt med ärendet.\n"
            "Så godkänner du ett svar till kunden:\n"
            "1. Öppna ett ärende med statusen Väntar på godkännande.\n"
            "2. Läs utkastet. Det som står i rutan skickas till kunden när du godkänner. Du kan "
            "ändra texten själv, eller trycka Förbättra, Kortare eller Mer personlig, så skriver "
            "agenten om texten i rutan.\n"
            "3. Tryck Godkänn och skicka. Med Avvisa skickas utkastet aldrig, och ärendet står som "
            "Utkast avvisat.\n"
            "Så tar du över ett ärende: tryck Ta över ärendet. Utkastet avvisas, och du svarar "
            "kunden själv från er egen brevlåda. "
            "Ett eskalerat ärende har inget utkast: svara kunden från er egen brevlåda och tryck "
            "Markera som hanterat. Försök igen, på ett ärende i Fel, låter agenten läsa mejlet "
            "igen från början. Dölj flyttar ett mejl som inte hör till kundtjänsten till Dolda, "
            "och därifrån flyttar Flytta till kundtjänst tillbaka det. Med Flytta till ärenden "
            "blir ett testmejl ett skarpt ärende.\n"
            "Överst på sidan hämtar Synka inkorg olästa mejl från er kopplade inkorg. Koppla "
            "inkorg visas när ingen brevlåda är kopplad. Då finns också Hämta testmail, på riktiga "
            "konton i vyn Testmail: knappen läser in testärenden, så att du ser hur agenten svarar "
            "ur er kunskapsbas. Provsortera "
            "visar hur mejlen hade sorterats i support, lead och ej relaterat, och inget flyttas "
            "förrän du tillämpar. Med statusfiltret på Eskalerat flyttar Sortera bort utskick "
            "nyhetsbrev, notiser och automatiska utskick till Dolda. Riktiga ärenden står kvar.\n"
            "Ett automatiskt mejl från en leverantör om ert eget konto, till exempel en faktura, en "
            "påminnelse eller en provperiod som går ut, får inget svarsutkast: det står i Att hantera "
            "med skälet Rör ert konto hos en leverantör, och ni får en notis om ni har Mejl om ert "
            "konto på under Notiser."
        ),
    },
    {
        "title": "Snajp CRM: Testchatt, prova supportagenten",
        "noder": ("vy:support/testchatt",),
        "kontrolltal": "9a7f30897601",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_KT}/TestchattVy.tsx", f"{_APP}/Chattvy.tsx", f"{_APP}/kit.tsx"),
        "etiketter": ("Testchatt", "Skicka", "Bifoga bild", "Bra svar", "Dåligt svar", "Skicka rättning",
                      "Öppna som ärende", "Spara som kunskapsartikel", "Avfärda",
                      "Lägg till dokument i kunskapsbasen", "Lägg till i kunskapsbasen"),
        "content": (
            "Under Support › Testchatt provar du supportagenten innan kunderna möter den. Du "
            "testar en riktig agent mot er egen kunskapsbas. Körningar här märks som test och "
            "räknas inte som kundtrafik.\n"
            "Skriv en fråga som en kund hade skrivit den och tryck Skicka, eller välj en av "
            "startfrågorna. Med Bifoga bild skickar du med en bild.\n"
            "Under varje svar står Bra svar och Dåligt svar, och där säger du vad du tycker om "
            "svaret. Var svaret fel trycker du Dåligt svar, skriver vad agenten borde ha svarat "
            "och trycker Skicka rättning. Nästa "
            "testsvar tar hänsyn till återkopplingen, och omdömena samlas under Lärande.\n"
            "Ibland behöver agenten undersöka något innan den kan svara. Då visar den ett "
            "förslag, och du väljer Öppna som ärende, Spara som kunskapsartikel eller Avfärda.\n"
            "Du kan också ladda upp ett dokument härifrån: med knappen Lägg till dokument i "
            "kunskapsbasen väljer du en textfil eller en PDF att ladda upp. Du "
            "ser rubriken och texten som lästes ut ur filen, och kan ändra rubriken innan du "
            "trycker Lägg till i kunskapsbasen. En text längre än 8 000 tecken blir flera "
            "artiklar, en per del.\n"
            "Har du läsbehörighet kan du följa samtalet men inte skriva i det."
        ),
    },
    {
        "title": "Snajp CRM: Överlämnade, svara kunden när agenten lämnat över",
        "noder": ("vy:support/overlamnade",),
        "kontrolltal": "8d6704e44508",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_KT}/OverlamnadeVy.tsx", "lib/crm/overlamnade.ts", f"{_APP}/Chattvy.tsx", f"{_APP}/kit.tsx"),
        "etiketter": ("Överlämnade", "Alla", "Väntar", "Vilande", "Ditt svar", "Skicka",
                      "Lämna tillbaka till agenten"),
        "content": (
            "När supportagenten lämnar över ett samtal till en människa hamnar det under Support "
            "› Överlämnade, och där svarar du kunden. Siffran vid Överlämnade i menyn är antalet "
            "samtal där kunden väntar på svar.\n"
            "Listan visar samtalen som väntar först, och urvalet är Alla, Väntar och Vilande. "
            "Väntar betyder att kunden väntar på en människa, och då svarar supportagenten inte. "
            "Vilande betyder att samtalet legat stilla i mer än 24 timmar. Skriver kunden igen "
            "svarar supportagenten.\n"
            "Välj ett samtal, så visas hela samtalet, var agenten lämnade över och varför, till "
            "exempel att kunden bad om att få prata med en människa eller att kunskapsbasen "
            "saknar svar.\n"
            "Skriv under Ditt svar och tryck Skicka. Svaret får vara högst 4 000 tecken. Vid "
            "fältet står vart svaret går: det visas i kundens chattfönster, eller skickas till "
            "kunden i kanalen hen skrev i, till exempel WhatsApp. Skrev kunden med e-post sparas "
            "svaret i samtalet men skickas inte härifrån. Svara då kunden från er e-post.\n"
            "Med Lämna tillbaka till agenten svarar supportagenten kunden igen från nästa "
            "meddelande, och samtalet lämnar listan. Svarar du i ett samtal som agenten har "
            "tagit tillbaka tar du över det igen, och det står som överlämnat i 24 timmar från "
            "ditt senaste svar."
        ),
    },
    {
        "title": "Snajp CRM: Kanaler, WhatsApp, Messenger, Slack och Teams",
        "noder": ("installning:kanaler",),
        "kontrolltal": "6569082a4532",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_INST}/KanalerSektion.tsx", f"{_INST}/kanaler", "lib/crm/kanaler.ts", "lib/crm/installningar.ts",
                   "lib/crm/vyregister.ts"),
        "etiketter": ("Kanaler", "Microsoft Teams", "Anslut kanal", "Webhookadressen", "Prova anslutningen",
                      "Aktiv", "Saknar nycklar", "Avstängd", "Senaste provet", "Ändra", "Stäng av", "Koppla bort"),
        "content": (
            "Under Inställningar › Support › Kanaler ansluter ni WhatsApp, Messenger, Slack eller "
            "Microsoft Teams. Supportagenten svarar då kunderna i kanalen, där de redan skriver, "
            "med samma kunskapsbas och regler som i chatten.\n"
            "1. Tryck Anslut kanal och välj kanal.\n"
            "2. Fyll i anslutningens id. Guiden visar var det står hos kanalen och vad ni ska "
            "ställa in där.\n"
            "3. Klistra in nycklarna från kanalen. De sparas krypterade och visas aldrig igen, "
            "inte heller för er.\n"
            "4. När anslutningen är sparad visas Webhookadressen. Kopiera den, klistra in den "
            "hos kanalen och tryck Prova anslutningen.\n"
            "Prova anslutningen frågar kanalen om nycklarna fungerar. Inget meddelande skickas "
            "till någon. I listan står varje anslutning med läget Aktiv, Saknar nycklar eller "
            "Avstängd och med Senaste provet.\n"
            "Öppna en anslutning för att se webhookadressen och vilka nycklar som är sparade. "
            "Ändra byter namnet eller nycklarna. En sparad nyckel visas aldrig, och de ni inte "
            "rör ligger kvar. Med Stäng av slutar agenten svara i kanalen tills den "
            "aktiveras igen. Koppla bort raderar nycklarna, och agenten slutar svara i kanalen "
            "direkt. Pågående samtal ligger kvar."
        ),
    },
    {
        "title": "Snajp CRM: Integrationer, era egna system som verktyg",
        "noder": ("installning:integrationer",),
        "kontrolltal": "3f2ea255b385",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_INST}/IntegrationerSektion.tsx", f"{_INST}/integrationer", f"{_INST}/Nycklar.tsx",
                   "lib/crm/installningar.ts", "lib/crm/vyregister.ts"),
        "etiketter": ("Integrationer", "Lägg till system", "HTTP-anrop", "MCP-server", "Lägg till förfrågan",
                      "Klistra in JSON", "Nycklar", "Lägg till nyckel", "Lägg till systemet", "Det agenten ser",
                      "Prova på riktigt", "Kör provet", "Ändra", "Stäng av", "Ta bort"),
        "content": (
            "Under Inställningar › Support › Integrationer kopplar ni era egna system till "
            "supportagenten, till exempel ordersystemet, webbutiken eller ärendesystemet. Agenten "
            "får systemet som verktyg och kan slå upp en order eller skapa ett ärende när "
            "kunskapsbasen inte räcker. Den ändrar data högst en gång per ärende.\n"
            "1. Tryck Lägg till system och välj typ: HTTP-anrop mot ert API, eller MCP-server, "
            "en fjärrserver som erbjuder verktyg.\n"
            "2. Ge systemet ett namn och gärna en beskrivning.\n"
            "3. För HTTP-anrop trycker ni Lägg till förfrågan och fyller i namn, beskrivning, "
            "metod och adress. Varje förfrågan blir ett verktyg agenten kan använda, och bara "
            "https-adresser är tillåtna. Klistra in JSON lägger in en färdig konfiguration. För "
            "en MCP-server fyller ni i serverns adress.\n"
            "4. Under Nycklar trycker ni Lägg till nyckel. Nycklarna sparas krypterade och visas "
            "aldrig, varken för agenten eller för er. Skriv aldrig en nyckel direkt i en "
            "förfrågan.\n"
            "5. Tryck Lägg till systemet.\n"
            "Öppna systemet för att se verktygen under Det agenten ser. Under Prova på riktigt "
            "väljer ni ett verktyg, fyller i exempelvärden och trycker Kör provet. Anropet görs "
            "mot ert riktiga system, och svaret visas som agenten får det. Ett verktyg som "
            "ändrar data provas först när ni bekräftat det, och i testchatten simuleras sådana "
            "anrop.\n"
            "Ändra öppnar guiden igen. Med Stäng av slutar agenten använda systemet tills "
            "det aktiveras, och Ta bort tar bort systemet med sina nycklar."
        ),
    },
    {
        "title": "Snajp CRM: Lärande, agenternas förslag",
        "noder": ("vy:larande",),
        "kontrolltal": "fa8643401002",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_APP}/LarandeVy.tsx", "lib/crm/larande.ts", f"{_APP}/kit.tsx", f"{_APP}/SupportOversiktVy.tsx"),
        "etiketter": ("Lärande", "Kunskapsartikel", "Marknadsinsikt", "Väntar på beslut",
                      "Historik", "Domar från teamet", "Godkänn och skapa artikeln", "Godkänn", "Avfärda"),
        "content": (
            "Lärande samlar agenternas förslag, som du godkänner eller avfärdar. Sidan står "
            "inte i menyn. Du når den genom att skriva Lärande i Sök eller hoppa till.\n"
            "När supportagenten inte hittar svaret i kunskapsbasen föreslår den en "
            "Kunskapsartikel. När Iris ser något nytt om målgruppen föreslår den en "
            "Marknadsinsikt.\n"
            "Sidan har tre vyer: Väntar på beslut, Historik och Domar från teamet. Du kan "
            "filtrera på agent.\n"
            "1. Öppna ett förslag under Väntar på beslut. Du ser förslaget och vad som ändras "
            "när du godkänner.\n"
            "2. För en kunskapsartikel trycker du Godkänn och skapa artikeln. Förslaget blir en "
            "ny artikel i kunskapsbasen, och supportagenten använder den från nästa svar. För "
            "en marknadsinsikt trycker du Godkänn. Då ändras ingenting av sig självt: "
            "målgruppen ändrar ni själva under Inställningar › Iris.\n"
            "3. Avfärda tar bort förslaget ur listan, och inget ändras i kunskapsbasen. Samma "
            "lucka kan föreslås igen.\n"
            "Historik visar det som är avgjort. Domar från teamet visar omdömena ni lämnat på "
            "agentens svar i testchatten: Bra, Fel eller Granska, med kommentar och rättad text."
        ),
    },
    {
        "title": "Snajp CRM: Kunder, registret med bolag, personer, affärer och uppgifter",
        "noder": ("vy:bolag", "vy:personer", "vy:affarer", "vy:uppgifter"),
        "kontrolltal": "db6a9c2e5fb2",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": ("components/crm/app", "lib/crm"),
        "etiketter": ("Bolag", "Personer", "Affärer", "Uppgifter", "Nytt bolag", "Ny person", "Ny affär",
                      "Anpassa stegen", "Ny uppgift", "Papperskorg", "Prospekt", "Tidigare kund", "Partner"),
        "content": (
            "Kunder hör till tillägget Snajp CRM och är ert kundregister. Utan tillägget syns "
            "inte Kunder i menyn, utom Kalender för den som har Leads.\n"
            "• Bolag: registret, där varje bolag har en relation: Kund, Prospekt, Tidigare kund "
            "eller Partner. Relationen står i bolagets panel, och där ändrar du den. Nytt bolag "
            "lägger till ett. Ett raderat bolag ligger i Papperskorg. "
            "En privatperson i registret kontaktas aldrig.\n"
            "• Personer: kontaktpersonerna, med titel, e-post, telefon och källa. Ny person lägger "
            "till en.\n"
            "• Affärer: en tavla med affärerna per steg. Ny affär lägger till en, och Anpassa "
            "stegen ändrar stegen.\n"
            "• Uppgifter: det som ska göras, det som är försenat och det som är klart. Ny uppgift "
            "lägger till en.\n"
            "Iris hämtar aldrig ett bolag som redan är er kund."
        ),
    },
    {
        "title": "Snajp CRM: bolaget som helsida, med affärer, möten och mejl",
        "noder": ("vy:bolag",),
        "kontrolltal": "7ece63835358",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": ("components/crm/app/BolagSida.tsx", "components/crm/app/BolagPanel.tsx"),
        "etiketter": ("Öppna som sida", "Alla bolag", "Redigera", "Affärer", "Möten", "Mejl", "Svara i Konversationer",
                      "Öppna i Ärenden"),
        "content": (
            "Ett bolag öppnas i en panel till höger i Bolag. Öppna som sida, ikonen överst i panelen, "
            "öppnar bolaget som en egen sida med fler flikar: Översikt, Personer, Affärer, Möten, Mejl, "
            "Historik, Filer och Källa. Alla bolag leder tillbaka till listan, och Redigera ändrar "
            "bolagets uppgifter.\n"
            "• Affärer: bolagets affärer med steg och belopp. En affär öppnas på tavlan.\n"
            "• Möten: de bokade mötena med bolagets leads hos Iris, de kommande först. Ett möte öppnar "
            "konversationen där det bokades.\n"
            "• Mejl: konversationerna med bolagets leads hos Iris och supportärenden från bolagets "
            "personer. Här läser du tråden; svaret skrivs där tråden bor, med Svara i Konversationer "
            "eller Öppna i Ärenden.\n"
            "När ett möte med ett lead bekräftas och ni har tillägget Snajp CRM blir leadet ett bolag "
            "här, med kontaktpersonen och den som svarade som personer och en affär i steget Möte "
            "bokat. Det händer en gång per bolag: ett bolag som redan finns får inga dubbletter."
        ),
    },
    {
        "title": "Snajp CRM: Kalender, möten, uppgifter och återkomster på en tidslinje",
        "noder": ("vy:kalender",),
        "kontrolltal": "c5eed78e35f1",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": ("components/crm/app/KalenderVy.tsx", "lib/crm/kalender.ts", "lib/crm/navigering.ts"),
        "etiketter": ("Kalender", "Lista", "Vecka", "Månad", "I dag", "Hela dagen", "Möte", "Uppgift hos Iris",
                      "Återkom", "Ring tillbaka"),
        "content": (
            "Kalender står under Kunder och syns för den som har Leads eller tillägget Snajp CRM. "
            "Den visar det som har en dag eller en tid på samma tidslinje:\n"
            "• Möte: de bokade mötena med bolagen Iris kontaktat, med tid och form.\n"
            "• Uppgifter: uppgifterna i Kunder med en förfallotid (med tillägget), och Uppgift hos "
            "Iris, uppgifterna på leadsen med en dag.\n"
            "• Återkom: dagen ett lead bett er höra av er igen i en konversation.\n"
            "• Ring tillbaka: dagen någon bett er ringa igen, i Samtal.\n"
            "Lista visar två veckor dag för dag, och är förvalet på telefon. Vecka visar veckans "
            "dagar bredvid varandra på en tidsaxel, där poster som krockar delar bredden; på telefon "
            "visar Vecka en dag i taget. Månad visar hela månaden. Pilarna bläddrar bakåt och framåt, "
            "och I dag går tillbaka till i dag. En post "
            "utan klockslag står som Hela dagen. Ett tryck på en post öppnar den där den bor: "
            "mötet och återkomsten i konversationen, uppgiften i sin panel och samtalet i Samtal. "
            "Kalendern ändrar ingenting själv. Ett möte som ännu saknar tid står inte i kalendern; "
            "det står i Väntar på dig på Översikt."
        ),
    },
    {
        "title": "Snajp CRM: Data, synk, spärrar och utvecklare",
        "noder": ("vy:synk", "vy:sparrar", "vy:utvecklare"),
        "kontrolltal": "f52998409b6c",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": ("components/crm/app", "lib/crm"),
        "etiketter": ("Synk", "Spärrar", "Utvecklare", "Ny anslutning", "Ny spärr", "Ladda upp lista", "Kontrollera",
                      "Häv", "Ny nyckel", "Ny webhook"),
        "content": (
            "Data hör till tillägget Snajp CRM.\n"
            "• Synk: anslutningarna till ert eget CRM eller affärssystem. Ny anslutning lägger "
            "till en. Varje körning visar hur många poster som är nya, ändrade eller behöver "
            "rättas, och en körning som pågår visar förloppet.\n"
            "• Spärrar: adresser, domäner och nummer som aldrig ska kontaktas. Spärrade får inga "
            "mejl, i något utskick. Ny spärr lägger till en, Ladda upp lista laddar upp flera på en "
            "gång, Kontrollera prövar om en adress eller ett nummer är spärrat och Häv tar bort en "
            "spärr.\n"
            "• Utvecklare står inte längre som egen post i menyn: API-nycklar och webhooks ligger "
            "längst ned i Synk. Ny nyckel skapar en nyckel, och Ny webhook "
            "lägger till en adress dit Snajp skickar en signerad händelse när en post skapas, "
            "ändras eller raderas, och när en synk blir klar. API:t ligger under /api/crm/v1, och "
            "nyckeln skickas i huvudet X-API-Key."
        ),
    },
    {
        "title": "Snajp CRM: Att göra, det som väntar på ditt beslut",
        "noder": ("vy:att-gora",),
        "kontrolltal": "17420e2d757e",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": ("components/crm/app/AttGoraVy.tsx", "lib/crm/attgora.ts", "lib/crm/vyregister.ts"),
        "etiketter": ("Att göra", "Eskalerat till dig", "Svar att godkänna", "Larm", "Svar från leads",
                      "Leadsutkast att godkänna", "Samtal att ringa i dag", "Vad som väntar", "Hur länge det väntat",
                      "Godkänn och skicka", "Ta över", "Bocka av", "Uppdatera", "Inget väntar på dig"),
        "content": (
            "Att göra samlar det som väntar på ett beslut från dig, från alla agenter ni har. Sidan "
            "står i menyn direkt under Översikt. Köerna står i viktordning, det som brådskar mest "
            "först, och du ser bara köerna för de agenter ni har:\n"
            "• Eskalerat till dig: ärenden supportagenten lämnat över till en människa.\n"
            "• Svar att godkänna: supportagentens svar som väntar på ditt ja innan de skickas.\n"
            "• Larm: avvisade utskick och systemfel. Likadana larm står som en rad.\n"
            "• Svar från leads: mejl från leads som ingen bockat av än.\n"
            "• Leadsutkast att godkänna: mejl Iris skrivit som väntar på ditt ja.\n"
            "• Samtal att ringa i dag: återkopplingar och ringlistan, de som ska ringas i dag.\n"
            "Vad som väntar visar hur mycket som väntar i varje kö, och Hur länge det väntat visar hur "
            "länge ärenden, svar och utkast har väntat. I raderna kan du, beroende på kön, trycka "
            "Godkänn och skicka, Ta över eller Bocka av. Uppdatera läser om alla köer. När inget "
            "väntar står det Inget väntar på dig."
        ),
    },
    {
        "title": "Snajp CRM: Starta provperioden, från testkonto till alla funktioner",
        "noder": ("installning:provperiod",),
        "kontrolltal": "931f1daf7e5f",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_INST}/ProvperiodSektion.tsx", "lib/crm/vyregister.ts"),
        "etiketter": ("Starta provperioden", "Två månader med alla funktioner", "Provperioden är startad"),
        "content": (
            "Ett konto som skapades som testkonto är i testläge: inget skickas, inga riktiga "
            "kopplingar görs och antalet körningar per dygn är begränsat. Du kommer ur testläget "
            "genom att starta provperioden, under Inställningar › Kontot › Starta provperioden.\n"
            "Rutan Två månader med alla funktioner säger vad som gäller: under provperioden får ni "
            "alla funktioner utan kostnad, med mejl, egna kopplingar och riktiga utskick från er "
            "adress, och allt ni gjort i testläget finns kvar. Snajp hör av sig i god tid innan "
            "perioden tar slut och avtalar pris med er. Inget dras och ingen faktura skickas förrän "
            "ni har godkänt ett pris.\n"
            "Bara arbetsytans ägare kan starta provperioden. Fyll i bolagets uppgifter och tryck "
            "Starta provperioden. Därefter står det Provperioden är startad, och perioden gäller i "
            "två kalendermånader. Utkast från testläget skickas inte av sig själva: läs dem och "
            "godkänn de som ska gå ut."
        ),
    },
    {
        # Kalenderkopplingen (planen 2026-12-04, del F). Bara det koden gör: upptagen tid som
        # intervall, Snajps egna möten, ingenting till en språkmodell.
        "title": "Snajp CRM: Koppla din kalender",
        "noder": ("installning:kalender",),
        "kontrolltal": "0a869801b85d",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_INST}/KalenderSektion.tsx", "lib/crm/kalenderkoppling.ts", "lib/crm/vyregister.ts"),
        "etiketter": ("Kalender", "Koppla Microsoft 365", "Koppla Google Kalender", "Fortsätt till inloggningen",
                      "Koppla från", "Koppla om", "Kalendern behöver kopplas om"),
        "content": (
            "Under Inställningar › Kontot › Kalender kopplar du din egen kalender till Snajp. Kopplingen "
            "gäller bara dig: varje användare kopplar sin egen.\n"
            "Tryck Koppla Microsoft 365 eller Koppla Google Kalender. Innan du skickas vidare står det i "
            "klartext vad Snajp får göra: se när du är upptagen, skapa ett bekräftat möte med ett lead i "
            "din kalender med tid, länk och leadet som deltagare, och läsa av, flytta eller ställa in de "
            "möten Snajp själv skapat. Snajp läser aldrig ämnen, deltagare eller text i dina andra möten, "
            "och ingenting ur kalendern skickas till en språkmodell. Tryck Fortsätt till inloggningen och "
            "godkänn hos Microsoft eller Google. Sedan kommer du tillbaka till sidan, där det står vilket "
            "konto som är kopplat.\n"
            "När ett möte med ett lead bekräftas och du är den som håller mötena (valet under "
            "Inställningar › Iris › Målgrupp och automation, fliken Överlämning, annars arbetsytans ägare) "
            "skapas mötet i din kalender, och "
            "inbjudan går därifrån till leadet. Bekräftelsemejlet går ut först när inbjudan har gått. "
            "Den som avregistrerat sig eller är märkt Kontakta inte får ingen inbjudan. Utan kopplad "
            "kalender bär bekräftelsen en kalenderfil, som förut.\n"
            "Tackar leadet ja eller nej, eller flyttas eller tas mötet bort i kalendern, syns det på "
            "mötet i Snajp inom en kvart.\n"
            "Står det Kalendern behöver kopplas om har åtkomsten tagits bort hos leverantören eller gått "
            "ut. Du får då också ett mejl. Tryck Koppla om. Koppla från raderar Snajps nycklar; hos Google "
            "återkallas åtkomsten samtidigt, hos Microsoft tar du bort appens åtkomst själv under Mina "
            "appar.\n"
            "I testläget kopplas ingen kalender."
        ),
    },
    {
        "title": "Snajp CRM: kalendern och er IT-administratör",
        "noder": ("installning:kalender",),
        "kontrolltal": "0a869801b85d",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_INST}/KalenderSektion.tsx",),
        "etiketter": ("För er IT-administratör",),
        "content": (
            "Vissa organisationer tillåter inte att en anställd själv godkänner en ny app. Då stannar "
            "kopplingen hos Microsoft eller Google med ett besked om att en administratör måste godkänna. "
            "Under Inställningar › Kontot › Kalender finns knappen För er IT-administratör, som leder till "
            "en sida att skicka vidare.\n"
            "Sidan säger vad Snajp begär och varför. Hos Microsoft begär Snajp att läsa och skriva i "
            "användarens egen kalender och att behålla åtkomsten, och inget annat. Hos Google begär Snajp "
            "att se när användaren är upptagen och att skapa och ändra händelser i användarens egna "
            "kalendrar.\n"
            "En administratör hos Microsoft kan godkänna Snajp för hela organisationen med länken på "
            "sidan. En administratör i Google Workspace som spärrar okända appar lägger till Snajp som "
            "betrodd app i administratörskonsolen, under säkerhet och API-kontroller, med appens "
            "klient-id som står på sidan.\n"
            "Kalenderkopplingen är byggd men ännu inte granskad av Google eller verifierad hos Microsoft. "
            "Fråga Snajp innan ni räknar med den."
        ),
    },
    # --- Luckorna som skrevs ikapp (planen för den autonoma supportagenten, fas 7) ------------
    # Varje påstående är läst i koden som står i kommentaren, och varje klickväg i
    # navigationskoden (lib/crm/vyregister.ts: Inställningar › Företaget › Mejl). Exemplen är
    # påhittade bolag.
    {
        # Sändfönstret står på två ställen: tidsgrinden (leads/timing_gate.py) stänger kallmejlen
        # 16, sändspärrens regel 5a (leads/send_guard.py) stänger 17. I körningen
        # (leads/scheduler.py: sandfonster_oppet och process_godkanda) går kallmejl och
        # uppföljningar 08–16 och svar i en tråd där bolaget svarat 08–17, tidigast en timme efter
        # svaret (send_decision.py). Dagens tak och karensen: send_guard.py regel 5 och 6.
        # Skicka nu: UtkastVy.tsx. Talen prövas mot koden i tests/test_snajp_hjalp_kb.py.
        "title": "Snajp CRM: när godkända mejl skickas, sändfönstret och dagens tak",
        "noder": ("vy:leads/utkast",),
        "kontrolltal": "25d50e9bd7e2",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_IRIS}/UtkastVy.tsx", f"{_IRIS}/UtkastPanel.tsx", "lib/crm/iris/korning.ts"),
        "etiketter": ("Skickas snart", "Skicka nu", "Godkänt, skickas 08 till 16"),
        "content": (
            "Ett godkänt mejl går inte alltid iväg direkt. Det läggs i en kö, och Snajp skickar kön i "
            "tur och ordning, äldst först, ungefär ett mejl i minuten. Under Leads › Leads, fliken "
            "Utkast, står mejlet i vyn Skickas snart med en uppskattad tid, och i en körnings lista står "
            "det Godkänt, skickas 08 till 16.\n"
            "Sändfönstret, svensk tid:\n"
            "• Nya mejl och uppföljningar går på vardagar mellan 08 och 16.\n"
            "• Ett svar i en konversation där bolaget har svarat går på vardagar mellan 08 och 17, "
            "tidigast en timme efter bolagets senaste mejl.\n"
            "• Inget går på lördagar, söndagar och helgdagar, och inte heller på midsommarafton, "
            "julafton och nyårsafton.\n"
            "Ett nytt mejl som godkänns efter 16, eller på en helg, går alltså nästa vardag från 08.\n"
            "Dagens tak:\n"
            "• De första två veckorna efter att kontot skapades går högst 20 mejl om dagen.\n"
            "• Därefter är taket den största dagsvolymen de senaste 7 dagarna plus 5, aldrig under 20 "
            "och aldrig över 100. Taket växer alltså med högst 5 mejl om dagen.\n"
            "• Det som inte hinner gå i dag går kommande vardagar, äldst först.\n"
            "Samma bolag kontaktas högst en gång på 90 dagar, och de tre första utskicken på ett nytt "
            "konto granskas alltid av en människa. Studsar för många mejl, eller markerar för många "
            "mottagare dem som skräppost, står alla utskick still tills andelen de senaste 14 dagarna "
            "är under gränsen igen.\n"
            "Varför reglerna finns: mottagarnas skräppostfilter lär sig av hur volymen växer. En "
            "avsändare som plötsligt skickar mycket hamnar i skräpposten, och en spärrad "
            "avsändardomän går inte att få tillbaka. Ett mejl mitt i natten läses dessutom som "
            "maskinellt. Reglerna är desamma för alla kunder.\n"
            "Ska ett mejl gå direkt markerar du det under Skickas snart och trycker Skicka nu. Det går "
            "då ut även utanför sändfönstret, men dagens tak och de andra spärrarna gäller som vanligt. "
            "Tiden under Skickas snart är en uppskattning: en spärr eller ett svar däremellan flyttar "
            "resten."
        ),
    },
    {
        # Hindren: lib/crm/mejl.ts (HINDERTEXT, BE_AGAREN), MejlSektion.tsx (HINDERVAG, IdagKort),
        # leads/beredskap.py (_saknad_avsandare), leads/scheduler.py (AVSANDARE_SKAL, AVSANDARE_HALLER:
        # posten köas om och står kvar som godkänd), InkorgarSektion.tsx (kanInteSkicka).
        "title": "Snajp CRM: Avsändare saknas och andra besked om att inget mejl går ut",
        "noder": ("installning:mejl",),
        "kontrolltal": "6f8ec8f55b6e",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_INST}/MejlSektion.tsx", "lib/crm/mejl.ts", f"{_INST}/InkorgarSektion.tsx", f"{_APP}/mejl"),
        "etiketter": ("Så går era mejl i dag", "Inget utskick går än", "Välj hur ni skickar", "Avsändare saknas",
                      "Gör klart avsändaren", "Svaren har ingenstans att ta vägen", "Ange vart svaren går",
                      "Kontrollera", "Namn och svar", "Skicka svaren till"),
        "content": (
            "Går inga mejl ut, eller står ett godkänt utkast stilla med ett besked om avsändaren, saknas "
            "något i valet av hur ni skickar. Varför mejlen står stilla syns överst i kortet Så går era "
            "mejl i dag, med en länk till det som "
            "åtgärdar det. Kortet hittar du så här: tryck Inställningar i sidofältet och sedan Mejl "
            "under Företaget.\n"
            "• Inget utskick går än: ingen har valt hur ni skickar. Länken Välj hur ni skickar tar dig "
            "till valet. Körningar och utkast fungerar som vanligt under tiden.\n"
            "• Avsändare saknas: sättet ni valt kan inte skicka än, och Snajp-adressen kan inte användas "
            "i stället just nu. Länken heter Gör klart avsändaren. Med Egen domän är domänen inte klar: "
            "lägg in raderna hos den som sköter er domän och tryck Kontrollera. Med er egen brevlåda kan "
            "den inte skicka, se nästa punkt.\n"
            "• Brevlådan tar emot svaren men kan inte skicka: den är ansluten med ett app-lösenord. Är det "
            "Gmail, Google Workspace, Outlook eller Microsoft 365 står knappen Logga in med Google eller "
            "Logga in med Microsoft på brevlådans rad. Logga in med samma adress, så går mejlen från den. "
            "Annars väljer ni Egen domän, eller en brevlåda som ni loggar in till.\n"
            "• Svaren har ingenstans att ta vägen: Snajp-adressen har ingen egen brevlåda. Fyll i Skicka "
            "svaren till i kortet Namn och svar (länken Ange vart svaren går), eller lägg till er egen "
            "brevlåda.\n"
            "Inget mejl går ut förrän beskedet är borta. Godkända mejl står kvar i kön under tiden och "
            "går i tur och ordning när det är åtgärdat. Bara arbetsytans ägare och admin kan ändra "
            "valet. Andra ser i beskedet att de behöver be ägaren eller en admin."
        ),
    },
    {
        # KopplaInkorg.tsx (INLOGGNING_GOOGLE, INLOGGNING_MICROSOFT, PROBLEM och guidens två steg),
        # InkorgarSektion.tsx (Inloggad med, Kan skicka från den här adressen), lib/crm/mejl.ts
        # (inkorgsrad: Microsofts väg finns bara när inloggningen är uppsatt).
        "title": "Snajp CRM: koppla Gmail eller Outlook, Googles varning och vanliga problem",
        "noder": ("installning:mejl",),
        "kontrolltal": "6f8ec8f55b6e",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_INST}/inkorgar/KopplaInkorg.tsx", f"{_INST}/InkorgarSektion.tsx", "lib/crm/mejl.ts"),
        "etiketter": ("Koppla inkorg", "Fungerar det inte? Vanliga problem", "Kan skicka från den här adressen",
                      "Inloggad med", "Skapa ett app-lösenord", "App-lösenord"),
        "content": (
            "Gmail, Google Workspace, Outlook och Microsoft 365 ansluts genom att logga in hos "
            "leverantören, inte med ett app-lösenord. Så gör du med Gmail:\n"
            "1. Tryck Inställningar i sidofältet, sedan Mejl under Företaget, och tryck Koppla inkorg.\n"
            "2. Skriv adressen. Snajp letar upp leverantören. Går det att logga in hos den blir guiden "
            "två steg, adressen och inloggningen, och steget Skapa ett app-lösenord visas inte.\n"
            "3. Tryck Logga in med Google och välj samma konto som adressen. Är du inloggad i flera "
            "Google-konton väljer du rätt i Googles lista.\n"
            "4. Säger Google att appen inte är verifierad är det väntat: Google har inte granskat Snajp "
            "än. Tryck Avancerat längst ned och sedan länken som öppnar Snajp.\n"
            "5. När Google frågar vad Snajp får komma åt kryssar du i rutan för Gmail. Utan den kan "
            "Snajp varken läsa eller skicka.\n"
            "6. Du kommer tillbaka till sidan, och adressen står i listan.\n"
            "Står det sedan Inloggad med Google och Kan skicka från den här adressen på raden är allt "
            "klart. Har ni valt att skicka från er egen brevlåda går era leadsmejl då från den adressen.\n"
            "Outlook och Microsoft 365 går likadant med Logga in med Microsoft, när den vägen finns "
            "bland valen. App-lösenord fungerar inte där: Microsoft har stängt det.\n"
            "App-lösenord är för iCloud och andra brevlådor. Då läser Snajp brevlådan, men leadsmejlen "
            "går från er Snajp-adress. Google nekar ofta app-lösenord som används från servrar som "
            "Snajps, så för Gmail gäller inloggningen.\n"
            "Blev det fel konto, eller står adressen kvar med ett fel: ta bort den i listan med Koppla ur "
            "och gör om stegen. I guiden finns också Fungerar det inte? Vanliga problem."
        ),
    },
    {
        # InkorgarSektion.tsx: kopplaUrKnapp, Bekraftelse (texten om vad som händer), useRollratt("mejl"),
        # och `andrad`, som säger till sidan att vart svaren går kan ha ändrats.
        "title": "Snajp CRM: ta bort en brevlåda ur Snajp",
        "noder": ("installning:mejl",),
        "kontrolltal": "6f8ec8f55b6e",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_INST}/InkorgarSektion.tsx", f"{_INST}/MejlSektion.tsx"),
        "etiketter": ("Koppla ur", "Koppla ur inkorgen?", "Hur ni skickar", "Så går era mejl i dag"),
        "content": (
            "Ska Snajp sluta läsa en brevlåda tar du bort den så här: tryck Inställningar i sidofältet "
            "och sedan Mejl under Företaget. Brevlådorna står i kortet Hur ni skickar, under de tre "
            "sätten att skicka. Har ni bara Support står de i ett eget kort.\n"
            "1. Tryck Koppla ur på brevlådans rad.\n"
            "2. Rutan Koppla ur inkorgen? säger vad som händer. Tryck Koppla ur.\n"
            "Snajp slutar då hämta mejl därifrån, och inloggningen eller app-lösenordet raderas. Mejl "
            "som redan hämtats ligger kvar som ärenden. Vill ni ha tillbaka den loggar ni in på nytt "
            "eller skapar ett nytt app-lösenord.\n"
            "Gick era leadsmejl från brevlådan, eller kom svaren dit, ändras det när den tas bort. Se "
            "kortet Så går era mejl i dag efteråt. Bara arbetsytans ägare och admin kan ta bort en "
            "brevlåda."
        ),
    },
    {
        # leads/autopilot.py (ska_kora, svep: helgdagar, KORTIMME, en körning per dag, vilande körning,
        # testläget, uppföljningarna först, dagstaket), leads/dagstak.py, AutomationSektion.tsx.
        "title": "Snajp CRM: när autopiloten inte startar",
        "noder": ("installning:iris",),
        "kontrolltal": "a1eb7da61ce4",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_INST}/iris/AutomationSektion.tsx", "components/crm/app/Arbetsytemeny.tsx"),
        "etiketter": ("Autopilot", "En körning varje vardag", "Leads per vardag", "Iris inställningar"),
        "content": (
            "Autopiloten startar en körning med research och utkast varje vardag från 06:00. Du slår på "
            "den i Iris inställningar, fliken Automation, i kortet Autopilot med reglaget En körning "
            "varje vardag. Där anger du också Leads per vardag. Iris inställningar öppnar du i menyn "
            "under ert företagsnamn överst i sidofältet.\n"
            "Står autopiloten still fast den är på är det oftast något av det här:\n"
            "• Det är helg eller helgdag, eller klockan är inte 06 än. Autopiloten kör bara vardagar.\n"
            "• Dagens körning har redan startat. Det blir en körning om dagen, också när den står i kö. "
            "En tidigare autopilotkörning som pågår, eller vilar och letar vidare för att målgruppen "
            "inte räckt, räknas som dagens försök, och då startas ingen ny bredvid den.\n"
            "• Kontot är i testläge. Då startar autopiloten inga körningar. Testläget upphör när "
            "provperioden startas.\n"
            "• Uppföljningarna tog hela antalet. Leads per vardag räknar uppföljningar och nya leads "
            "tillsammans: uppföljningarna skrivs först, och resten blir nya leads. Är dagens "
            "uppföljningar minst lika många som antalet startas ingen körning den dagen.\n"
            "• Dagens tak för beställda leads är nått. Era egna körningar samma dag räknas mot samma "
            "tak, och ryms inte autopilotens körning startas den inte. Den prövas igen under dagen.\n"
            "Autopilotens körningar står under Leads › Körningar som vilken Iris-körning som helst. Att "
            "körningen gått betyder inte att mejlen gått: vad som skickas utan ert ja styrs av Hur långt "
            "agenterna får gå, och ett godkänt mejl går i sändfönstret.\n"
            "Stämmer inget av det här kan orsaken ligga hos Snajp, där ni inte ser den. Rapportera det "
            "då i Hjälp och fel."
        ),
    },
    {
        # Fotkort.tsx (exemplet, Varför behövs det här?, den egna foten och dess krav), lib/crm/signaturfot.ts
        # (FOT_MAX_RADER), api/leads_signatur.py (_spara_fot bygger om foten i osända utkast),
        # leads/egen_fot.py (en egen fot utan namnet eller länken används inte).
        "title": "Snajp CRM: foten i mejlen och en egen fot",
        "noder": ("installning:mejl/signatur",),
        "kontrolltal": "f438a864630a",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_INST}/Fotkort.tsx", f"{_INST}/SignaturSektion.tsx", "lib/crm/signaturfot.ts"),
        "etiketter": ("Foten under signaturen", "Länken till er integritetspolicy", "Öppna länken",
                      "Så ser Snajps fot ut i era mejl", "Varför behövs det här?", "Skriv en egen fot", "Fotens rader",
                      "Texten på länken till er integritetspolicy", "Texten på avregistreringslänken", "Spara foten"),
        "content": (
            "Längst ned i varje leadsmejl, under signaturen, står foten. Den säger vem som skriver och "
            "har en länk till er integritetspolicy och en länk för att avregistrera sig. I mejl till en "
            "namngiven person står där också ett stycke om personuppgifter. Snajp lägger till foten, och "
            "utkastet visar den så som mottagaren ser den.\n"
            "Du ändrar den så här: tryck Inställningar i sidofältet, sedan Mejl under Företaget och "
            "fliken Signatur. Kortet heter Foten under signaturen.\n"
            "• Länken till er integritetspolicy: dit policylänken i foten går. Det är samma länk som i "
            "kortet Uppgifter i utskicken under Inställningar › Företaget. Öppna länken visar sidan.\n"
            "• Så ser Snajps fot ut i era mejl: exemplet med era egna uppgifter. Till en namngiven person, "
            "som fornamn.efternamn@bolaget.se, har foten ett stycke om personuppgifter. Till en adress som "
            "info@ har den inte det. Har ni den korta foten går den till alla adresser, och Snajps hela "
            "fot står under den som jämförelse.\n"
            "• Varför behövs det här?: varför stycket finns, med lagrummen, och vem som bär ansvaret. Det "
            "är Snajps sammanfattning och ingen juridisk rådgivning.\n"
            "• Skriv en egen fot: slå på reglaget och skriv Fotens rader, högst 6 rader, med "
            "företagsnamnet. Skriv också Texten på länken till er integritetspolicy och Texten på "
            "avregistreringslänken, till exempel från mig i stället för från oss. Länkarna lägger Snajp in "
            "sist i foten, så de finns alltid kvar. En egen fot kräver länken till er integritetspolicy. "
            "Med reglaget avstängt går Snajps fot ut.\n"
            "Tryck Spara foten. Den nya foten byts då också i utkasten som inte har skickats, och "
            "beskedet säger hur många.\n"
            "Valet är ert: ni är personuppgiftsansvariga för era utskick. Skriver ni en egen fot utan "
            "upplysningarna om personuppgifter är det ert ansvar att mottagaren får dem på annat sätt, "
            "till exempel i policyn. Saknar en sparad egen fot företagsnamnet eller policylänken används "
            "den inte, och Snajps fot går ut tills den är rättad. Bara arbetsytans ägare och admin kan "
            "ändra foten."
        ),
    },
    {
        # Lagrummen bakom fotens stycke till namngivna personer (planen för den autonoma
        # supportagenten, fas 7). Samma lagrum som Varför behövs det här? i Fotkort.tsx, som lästes
        # i källorna när kortet skrevs: dataskyddsförordningen i EU:s svenska text,
        # marknadsföringslagen (2008:486) och riktlinjerna om öppenhet. tests/test_hjalp_loften.py
        # fäller när kortet och artikeln går isär. Ändras ett lagrum: läs källan, inte kortet.
        "title": "Snajp CRM: lagrummen bakom stycket om personuppgifter i foten",
        "noder": ("installning:mejl/signatur",),
        "kontrolltal": "f438a864630a",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_INST}/Fotkort.tsx", f"{_INST}/SignaturSektion.tsx"),
        "etiketter": ("Foten under signaturen", "Varför behövs det här?", "Skriv en egen fot"),
        "content": (
            "I mejl till en namngiven person har foten ett stycke om personuppgifter. Skälen och "
            "lagrummen står under Varför behövs det här? i kortet Foten under signaturen:\n"
            "• En adress som pekar ut en person, som fornamn.efternamn@bolaget.se, är en personuppgift "
            "också i arbetet: dataskyddsförordningen (GDPR) artikel 4.1. Adresser som info@ hör till "
            "bolaget och omfattas inte (skäl 14). Därför står stycket bara i mejl till namngivna "
            "personer.\n"
            "• Mottagaren har inte själv gett er adressen. Då ska hen få veta vem som behandlar "
            "uppgiften, varför, varifrån den kommer och vilka rättigheter hen har (artikel 14.1 och "
            "14.2), senast i det första mejlet (artikel 14.3 b).\n"
            "• Rätten att invända mot direktmarknadsföring ska sägas uttryckligen vid den första "
            "kontakten, tydligt och skilt från annan information (artikel 21.4). Enbart en länk till "
            "policyn gör normalt inte det.\n"
            "• Resten får stå i policyn. EU:s dataskyddsmyndigheter godtar information i lager, men det "
            "första lagret bör säga vem ni är, varför ni skriver och vilka rättigheter mottagaren har "
            "(riktlinjerna om öppenhet, WP260 rev.01, punkt 35 och 36).\n"
            "• Företagsnamnet och avregistreringslänken krävs i alla mejl, också till bolag "
            "(marknadsföringslagen 9 § och 20 §).\n"
            "Brister i informationen kan leda till tillsyn och sanktionsavgift (artikel 83.5 b).\n"
            "Valet är ert: ni är personuppgiftsansvariga för era utskick, och Snajp är ert "
            "personuppgiftsbiträde. Vill ni ha en annan fot, tryck Inställningar i sidofältet, sedan "
            "Mejl under Företaget och fliken Signatur, och slå på Skriv en egen fot i kortet Foten under "
            "signaturen. Skriver ni en egen fot utan upplysningarna är det ert ansvar att mottagaren får "
            "dem på annat sätt, till exempel i policyn som foten länkar till. En egen fot ska säga "
            "företagsnamnet, och länken till er integritetspolicy och avregistreringslänken lägger "
            "Snajp alltid in sist. Det här är Snajps sammanfattning och ingen juridisk rådgivning."
        ),
    },
    {
        # UtskicksuppgifterKort.tsx (fältet, Hittad på er webbplats), leads/send_guard.py regel 2
        # (stoppar mejl till en personlig adress utan länk, och kräver ett nytt godkännande),
        # leads/policylank.py och api/beredskap.py (sökningen fyller bara ett tomt fält),
        # lib/crm/iris/korning.ts (Stoppat av sändspärr).
        "title": "Snajp CRM: länken till er integritetspolicy",
        "noder": ("installning:foretaget",),
        "kontrolltal": "05b92c2bce72",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_INST}/UtskicksuppgifterKort.tsx", f"{_INST}/Fotkort.tsx", "lib/crm/iris/korning.ts"),
        "etiketter": ("Uppgifter i utskicken", "Integritetspolicy", "Spara uppgifterna", "Länken till er integritetspolicy",
                      "Foten under signaturen", "Stoppat av sändspärr"),
        "content": (
            "Varje mejl till en namngiven person, som fornamn.efternamn@bolaget.se, ska ha en länk till "
            "er integritetspolicy i foten. Utan länken stoppas de mejlen. Mejl till adresser som info@ "
            "går ut ändå.\n"
            "Var länken står: tryck Inställningar i sidofältet. Sidan öppnas på Företaget, och där står "
            "kortet Uppgifter i utskicken med fältet Integritetspolicy. Fyll i adressen till policyn på er "
            "webbplats och tryck Spara uppgifterna. Samma länk står också vid Länken till er "
            "integritetspolicy i kortet Foten under signaturen, under Inställningar › Företaget › Mejl › "
            "Signatur.\n"
            "Snajp letar själv upp länken på er webbplats när arbetsytan skapas, eller när provperioden "
            "startas om ni började med ett testkonto. Bara ett tomt fält fylls i: en länk ni redan har "
            "skrivs aldrig över. Sökningen tar hellre ingen länk än fel länk, och en plattforms egen policy, "
            "som webbutikens leverantörs, räknas inte som er. En länk som hittats så är märkt Hittad på er "
            "webbplats tills ni kontrollerat den och tryckt Spara uppgifterna. Hittas ingen fyller ni i "
            "den själva.\n"
            "Saknas integritetspolicyn stoppas ett mejl till en namngiven person när utkastet godkänns "
            "eller ska skickas, och det står som Stoppat av sändspärr. Fyll i länken och godkänn utkastet igen, så lägger foten in den.\n"
            "Varför: mottagaren ska få veta vem som behandlar adressen, varför och vilka rättigheter hen "
            "har, och länken i foten leder dit. Skälen står under Varför behövs det här? i kortet Foten "
            "under signaturen. Bara arbetsytans ägare och admin kan ändra uppgifterna."
        ),
    },
    {
        # leads/avsandare.py (lokaldel_ur_namn, _RESERVERADE_LOKALDELAR, sakra_snajp_adress: en adress
        # byts aldrig; svarsvägen i modulens docstring), lib/crm/mejl.ts (HINDERTEXT.svarsvag),
        # MejlSektion.tsx (IdagKort, Namn och svar). Domänen står i miljön och nämns inte här.
        "title": "Snajp CRM: Snajp-adressen, hur den bildas och vart svaren går",
        "noder": ("installning:mejl",),
        "kontrolltal": "6f8ec8f55b6e",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_INST}/MejlSektion.tsx", "lib/crm/mejl.ts", f"{_APP}/mejl"),
        "etiketter": ("Snajp-adress", "Hur ni skickar", "Så går era mejl i dag", "Namn och svar", "Skicka svaren till",
                      "Visa svaren i Snajp", "Namn som mottagaren ser", "Svaren har ingenstans att ta vägen"),
        "content": (
            "Väljer ni Snajp-adress i kortet Hur ni skickar går era leadsmejl från en adress hos Snajp med "
            "ert företagsnamn. Den är klar direkt. Kortet hittar du så här: tryck Inställningar i "
            "sidofältet och sedan Mejl under Företaget.\n"
            "Så bildas adressen: delen före @ är företagsnamnet med små bokstäver. Å och ä blir a och ö "
            "blir o, allt som inte är bokstäver eller siffror blir bindestreck, och en bolagsform sist i "
            "namnet, som AB eller HB, tas bort. Bygg & Fönster AB blir alltså bygg-fonster. Delen klipps "
            "vid 40 tecken. Ger namnet inget som går att använda, eller ett ord som är reserverat, som "
            "info, kontakt eller support, används kontots namn hos Snajp i stället. Hade en annan kund "
            "redan adressen får den ett kort tillägg. Hela adressen står vid Från i kortet Så går era mejl "
            "i dag.\n"
            "En adress som skapats byts aldrig, inte heller när ni byter företagsnamn, eftersom svar kan "
            "vara på väg till den.\n"
            "Vart svaren går: adressen har ingen egen brevlåda. Svaren går därför, i den här ordningen:\n"
            "• till er kopplade inkorg, om ni har en. Då står de under Konversationer.\n"
            "• annars till Snajp, när reglaget Visa svaren i Snajp finns och är på. Snajp visar dem under "
            "Konversationer och skickar dem vidare till adressen vid Skicka svaren till.\n"
            "• annars direkt till adressen vid Skicka svaren till, i kortet Namn och svar.\n"
            "Finns ingen av dem stoppas utskicken med beskedet Svaren har ingenstans att ta vägen, "
            "eftersom svaren annars hade försvunnit. Namnet mottagaren ser före adressen ändrar ni vid "
            "Namn som mottagaren ser i samma kort."
        ),
    },
    {
        # email_pipeline/klassning.py (ar_kontomejl, och att mejlet ska vara maskinskickat),
        # email_pipeline/processor.py (_hantera_kontomejl: Att hantera, inget utkast),
        # lib/crm/arenden.ts (statusen och skälet), NotiserSektion.tsx (Mejl om ert konto).
        "title": "Snajp CRM: kontomejl, mejl om ert eget konto",
        "noder": ("vy:support/arenden",),
        "kontrolltal": "209cffe3e00e",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": ("lib/crm/arenden.ts", f"{_INST}/NotiserSektion.tsx"),
        "etiketter": ("Att hantera", "Rör ert konto hos en leverantör", "Mejl om ert konto"),
        "content": (
            "Ett kontomejl är ett automatiskt mejl från en leverantör om ert eget konto hos den: en "
            "faktura, en betalningspåminnelse, en betalning som inte gick igenom, en provperiod som går "
            "ut, en uppsägning, ett inkassokrav eller ett besked om att kontot stängs. Snajp känner igen "
            "dem när de kommer in i en kopplad inkorg.\n"
            "Ett kontomejl är inget kundärende, så supportagenten skriver inget svarsutkast. Mejlet läggs i "
            "stället under Support › Ärenden med statusen Att hantera och skälet Rör ert konto hos en "
            "leverantör, så att någon hos er tar hand om det. Filtrera på statusen Att hantera för att se "
            "dem.\n"
            "Är Mejl om ert konto påslaget under Inställningar › Kontot › Notiser får du en notis för varje "
            "kontomejl.\n"
            "Bara automatiska mejl räknas. Skriver en människa om en faktura blir det ett vanligt ärende, "
            "och ett mejl med nyhetsbrev i ämnet blir aldrig ett kontomejl."
        ),
    },
    {
        # Plattformsadminens sidor (planen 2026-12-04, del J2 steg 10). Artikeln lämnas bara
        # ut när lägesbilden säger plattformsadmin (snajp_hjalp.urval). Bara skelettet ur
        # grafen: vad sidorna gör är inte beskrivet här ännu.
        "title": "Snajp CRM: Plattformens sidor, för Snajps plattformsadmin",
        "noder": ("kategori:plattform", "vy:admin", "vy:admin/kunder", "vy:admin/paket", "vy:admin/logg",
                  "installning:plattformen/instruktioner", "installning:plattformen/tvasteg", "kategori:kvitton",
                  "vy:kvitton", "vy:kvitton/underlag", "vy:kvitton/assistenten"),
        "kontrolltal": "6e2e42d62142",
        "bara_plattformsadmin": True,
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": ("lib/crm/vyregister.ts",),
        "etiketter": ("Admin-översikt", "Paket och avtal", "Logg", "Globala agentinstruktioner", "Tvåstegsverifiering"),
        "content": "",
    },
    {
        # Planen P10, steg 7: supportåtkomsten och åtkomstloggen. Varje mening går att belägga i
        # SakerhetSektion.tsx, lib/crm/sakerhet.ts och snajp-support/app/api/sakerhet.py.
        "title": "Snajp CRM: Säkerhet, supportåtkomst och åtkomstlogg",
        "noder": ("installning:sakerhet",),
        "kontrolltal": "10bd5c3f96dc",
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_INST}/SakerhetSektion.tsx", "lib/crm/sakerhet.ts", "lib/crm/vyregister.ts"),
        "etiketter": ("Säkerhet", "Supportåtkomst", "Åtkomstlogg", "1 dag", "7 dagar", "30 dagar", "Stäng"),
        "content": (
            "Under Inställningar › Kontot › Säkerhet avgör ni om Snajps support får öppna er "
            "arbetsyta, och ser varje gång någon hos Snajp har läst eller ändrat något hos er.\n"
            "• Supportåtkomst: tryck 1 dag, 7 dagar eller 30 dagar så får Snajps support öppna "
            "arbetsytan så länge. Stäng stänger den direkt. Den som har läsbehörighet ser läget men "
            "ändrar det inte, och Snajp kan inte öppna åtkomsten åt sig själv.\n"
            "• Står det att ert tillstånd inte krävs ännu kan Snajps support öppna arbetsytan utan "
            "det. Valet sparas ändå, och varje besök står i loggen.\n"
            "• Åtkomstlogg: de senaste 100 gångerna Snajps personal läst eller ändrat något hos er, "
            "med när, vad och var. Loggen visar aldrig innehållet och aldrig vem hos Snajp, bara "
            "Snajp support eller Snajps system."
        ),
    },
    # --- Ur funktionsgrafen (planen för den autonoma supportagenten, fas 7: underlagets Ä17 och Ä21) ---
    # Texten skrivs ur grafen (hjalp_funktionsgraf.artikeltext): talen ur lib/crm/talen.ts, lägena och
    # vägarna ur lib/crm/funktionsgraf.ts. lib/crm/funktionsgraf.test.ts håller dem i takt med korten,
    # sidofältet och inställningarnas meny, så artiklarna läses inte om för hand.
    {
        "title": "Snajp CRM: talen på Översikt, vad de räknar och var raderna står",
        "noder": ("vy:oversikt",),
        "kontrolltal": "7c776102a498",
        "ur_grafen": ("tal", "vy:oversikt"),
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": ("components/crm/app/OversiktVy.tsx",),
        "etiketter": ("Kunder", "Svar från leads", "Ärenden som väntar", "Uppgifter i dag", "Utkast att granska",
                      "Möten bokade", "Besvarade av agenten", "Att rätta", "Personer"),
        "content": "",
    },
    {
        "title": "Snajp CRM: talen på Leads-översikten, vad de räknar och var raderna står",
        "noder": ("vy:leads",),
        "kontrolltal": "fbbf9f369e18",
        "ur_grafen": ("tal", "vy:leads"),
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_IRIS}/IrisOversiktVy.tsx", f"{_IRIS}/LeadsVy.tsx"),
        "etiketter": ("Att bearbeta", "Bearbetade", "Utkast att granska", "Svar, 4 veckor", "Möten bokade"),
        "content": "",
    },
    {
        "title": "Snajp CRM: talen på Support-översikten, vad de räknar och var raderna står",
        "noder": ("vy:support",),
        "kontrolltal": "44b40a6ebf5a",
        "ur_grafen": ("tal", "vy:support"),
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_APP}/SupportOversiktVy.tsx", "lib/crm/arenden.ts"),
        "etiketter": ("Inkomna ärenden", "Besvarade av agenten", "Svarstid, median", "Väntar på dig",
                      "Väntar på godkännande"),
        "content": "",
    },
    {
        "title": "Snajp CRM: talen i menyn, på Konversationer, Samtal och Överlämnade",
        "noder": ("vy:leads/konversationer", "vy:leads/samtal", "vy:support/overlamnade"),
        "kontrolltal": "cdeded8e5a42",
        "ur_grafen": ("menytal",),
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": ("lib/crm/vyregister.ts", f"{_APP}/Notiser.tsx", f"{_APP}/Flikrad.tsx"),
        "etiketter": ("Konversationer", "Samtal", "Överlämnade", "Inkorg"),
        "content": "",
    },
    {
        "title": "Snajp CRM: var du står i menyn, på datorn och på telefonen",
        "noder": ("vy:oversikt",),
        "kontrolltal": "7c776102a498",
        "ur_grafen": ("lagen", ("kund", "mobil")),
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": (f"{_APP}/CrmRam.tsx", "lib/crm/vyregister.ts"),
        "etiketter": ("Sök eller hoppa till", "Inställningar", "Att göra", "Översikt"),
        "content": "",
    },
    {
        # Bara för plattformsadmin: lägena, delen Plattform och de två posterna som heter Kunder.
        "title": "Snajp CRM: adminens lägen, Plattform och kundbesöket i menyn",
        "noder": ("kategori:plattform", "vy:admin"),
        "kontrolltal": "093af9ffcc7c",
        "bara_plattformsadmin": True,
        "ur_grafen": ("lagen", ("admin", "kundbesok")),
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": ("lib/crm/navigering.ts", f"{_APP}/Arbetsytemeny.tsx", f"{_APP}/Banderoll.tsx",
                   "lib/crm/vyregister.ts", f"{_APP}/admin/kunder/OppnaKund.tsx"),
        "etiketter": ("Arbetsytan", "Byt kund", "Avsluta besöket", "Plattform", "Admin", "Öppna"),
        "content": "",
    },
    {
        # Kundbesöket (planen för den autonoma supportagenten, fas 7: raden om att ett kundbesök är
        # skrivskyddat). kit.tsx (useSkrivratt under besöket), lib/crm/mejl.ts (farValjaMejlvag och
        # mejlsparr: inget val under ett besök, backenden svarar kundbesöket nej), Banderoll.tsx,
        # admin/kunder/OppnaKund.tsx (kundens tillstånd prövas först), Arbetsytemeny.tsx (Byt kund).
        # Bara för plattformsadmin: kunderna gör inga besök.
        "title": "Snajp CRM: kundbesöket, att titta som kunden",
        "noder": ("vy:admin/kunder",),
        "kontrolltal": "e832f3dc0b05",
        "bara_plattformsadmin": True,
        "category": "teknisk_support",
        "yta": "crm",
        "kallor": ("components/crm/app/kit.tsx", "components/crm/app/Banderoll.tsx",
                   "components/crm/app/admin/kunder/OppnaKund.tsx", "components/crm/app/Arbetsytemeny.tsx"),
        "etiketter": ("Byt kund", "Avsluta besöket", "Öppna arbetsytan för"),
        "content": (
            "Som plattformsadmin öppnar du en kunds arbetsyta från Plattform › Kunder, med ögat på "
            "kundens rad (Öppna arbetsytan för och kundens namn), eller med Byt kund i menyn under "
            "företagsnamnet överst i sidofältet. Krävs kundens tillstånd och saknas det öppnas inget, och "
            "beskedet säger varför. Banderollen överst säger vems arbetsyta du tittar i, och Avsluta "
            "besöket tar dig tillbaka.\n"
            "Ett kundbesök är skrivskyddat. Ingenting i kundens riktiga uppgifter ändras: valet av hur "
            "kunden skickar går inte att spara, rutan Välj hur ni skickar visas inte, inget mejl skickas "
            "och kundens utkast ändras inte. Knapparna är avstängda med skälet bredvid. Det du kör, som "
            "körningar och utkast, märks som test och syns inte på kundens riktiga profil, och ett "
            "provmejl till dig själv går att skicka.\n"
            "Ska kunden välja något, till exempel hur kunden skickar, gör kundens ägare eller admin det "
            "inloggad som sig själv. Inga skärmdumpar under ett besök."
        ),
    },
]
