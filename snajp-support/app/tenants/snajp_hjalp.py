"""Hjälpens egen kund i systemet: Snajps supportagent för den inloggade ytan.

Plan: docs/PLAN-HJALPRUTAN-2026-11-25.md, del 2. Hjälprutan i appen frågar
Snajps agent under en EGEN tenant (`Settings.hjalp_tenant_slug`, förvalt
"snajp-hjalp"), skild från "snajp" som marknadssidans anonyma demo använder:
en anstormning på marknadssidan ska inte stänga kundernas hjälp, och den
anonyma vägen ska inte kunna nå kundernas samtal.

## Kunskapsbasen

Snajps befintliga artiklar (snajp_kb.py) plus produkthjälp för den inloggade
ytan. Två undantag: snajp_kb.py:s "Hitta rätt på arbetsytan" är skriven för
chatten på snajp.se, som inte vet var en inloggad kund står, och hänvisar hit.
Den följer därför inte med. Här står "Arbetsytans meny" och "Snajp CRM:
menyn och var du hittar saker" i dess ställe. Inte heller "Dataskydd och var
uppgifterna finns": hjälpen bär löftestabellen i dess ställe (hjalp_loften.py).

Varje påstående nedan är belagt i koden eller gränssnittets texter, med
källan i en kommentar. Ändras gränssnittet ska artikeln ändras i samma
ändring, annars beskriver agenten en knapp som inte finns.

## Två gränssnitt, en kund har ett av dem

Sedan steg 7 (docs/crm/bestallningar/steg-7-adresser.md, 2026-12-03) är Snajp CRM
gränssnittet för alla, på adresserna under /dashboard och /admin (före steg 7 under
/crm, och de adresserna leder dit). Den äldre arbetsytan (klassisk) finns kvar en
release bakom en nödbroms och nås då på samma adresser; bara /settings hör ensamt
till den, eftersom adressen annars leder till det nya gränssnittets inställningar.
Produkthjälpen finns därför i två uppsättningar: PRODUKTHJALP nedan för arbetsytan
och PRODUKTHJALP_CRM (snajp_hjalp_crm.py) för Snajp CRM, märkta med `yta`. Artiklar
utan `yta` gäller båda.

Hjälprutan skickar med sidan kunden står på. `plats` översätter den till
gränssnittet och sidans namn ur en fast tabell, och agenten får då bara se
artiklarna för det gränssnittet (`for_ytan`). Sökvägen själv når aldrig
prompten: den kommer ur klienten, och bara namn ur tabellen skrivs dit.
Utan känd sida ser agenten båda uppsättningarna, och rubriken säger vilken
en artikel hör till.

Rubrikerna är unika över båda uppsättningarna, eftersom seedningen och
urvalet går på rubrik.

## Så skapas kunden i en miljö

Kunden skapas inte av koden vid uppstart. Ordningen, med en människa vid
tangentbordet (CLAUDE.md: Railway och nycklar är driftsteg):

  1. `seed_hjalp` nedan, via `python -m app.tenants.snajp_hjalp` med
     miljöns DATABASE_URL. Den skapar tenanten med `kraver_avtal = false`
     (en intern tenant; avtalsgrinden hade annars svarat 403 på varje
     fråga, se app/avtalsgrind.py) och lägger in artiklarna.
  2. `python scripts/railway_tenantnyckel.py --slug snajp-hjalp --name "Snajp Hjälp" --env development --apply`
     utfärdar nyckeln (upsert: tenanten från steg 1 återanvänds och dess
     avtalsflagga rörs inte). Skriptet sätter variabeln SNAJP_KEY_SNAJP_HJALP
     på web, och det är samma namn som Next läser (lib/snajp/hjalp.ts).
     Körs steg 2 före steg 1 får tenanten avtalsgrinden PÅ och måste slås
     av i Kunder & Data.
"""

from __future__ import annotations

import re

from . import egen_kb, hjalp_funktionsgraf, hjalp_loften
from .snajp_hjalp_crm import PRODUKTHJALP_CRM
from .snajp_kb import FORLEGADE_RUBRIKER as SNAJP_FORLEGADE
from .snajp_kb import KB_ARTICLES as SNAJP_KB


def _hjalpens_slug() -> str:
    """Inställningarna läses först här. Då går filens artiklar att läsa utan backendens beroenden
    (scripts/snajps_egna_kunder.py lägger dem i en miljö genom API:t, med vanlig Python)."""
    from ..config import get_settings

    return get_settings().hjalp_tenant_slug


#: De två gränssnitten: den äldre arbetsytan och Snajp CRM.
KLASSISK = "klassisk"
CRM = "crm"

#: Namnet i ss_tenants. create_tenant är en upsert som skriver om namnet, så
#: det står här och härleds inte ur sluggen (se app/tenants/__init__.py).
HJALP_TENANT_NAME = "Snajp Hjälp"

#: snajp_kb.py-artiklar som INTE följer med till hjälpen (se docstringen). "Dataskydd och var
#: uppgifterna finns" lovar mer än löftestabellen, som hjälpen bär i dess ställe
#: (hjalp_loften.py, planen för den autonoma supportagenten, fas 7).
UTESLUTNA_SNAJP_RUBRIKER: tuple[str, ...] = ("Hitta rätt på arbetsytan", "Dataskydd och var uppgifterna finns")

PRODUKTHJALP: list[dict] = [
    {
        # lib/routes.ts appRoutes och settingsSections, lib/i18n.tsx nav.*.
        "title": "Arbetsytans meny",
        "category": "teknisk_support",
        "yta": KLASSISK,
        "content": (
            "Arbetsytan nås efter inloggning och har en meny till vänster (på mobilen en rad "
            "längst ned). Vilka poster som syns beror på vilka agenter ni har.\n"
            "• Översikt: alla agenters körningar och resultat på ett ställe.\n"
            "• Att göra: det som väntar på ett beslut från dig.\n"
            "• Leads: Iris, leadsagenten. Flikarna är Översikt, Konversationer, Uppföljningar, "
            "Inkorg, Samtal, Listor, Körningar och Erbjudanden.\n"
            "• Kundtjänst: supportagentens ärenden, med flikarna Översikt, Ärenden och Testchatt "
            "(och Testmail på riktiga konton).\n"
            "• Inställningar: företaget, kunskapsbasen, Iris, kundtjänsten och kontot.\n"
            "Knappen Meny längst ned i sidomenyn öppnar Hjälp och fel, där du frågar om Snajp "
            "och rapporterar fel."
        ),
    },
    {
        # components/dashboard/StartView.tsx och Aktivitet.tsx.
        "title": "Översikt",
        "category": "teknisk_support",
        "yta": KLASSISK,
        "content": (
            "Översikt är startsidan. Den visar alla agenters arbete på ett ställe: nyckeltal för "
            "körningar, levererade leads, överlämningar och kostnad, vilka Iris-körningar som pågår "
            "just nu med förloppet, beställt mot levererat per vecka och hur körningarna slutade, "
            "samt kundtjänstens körningar per vecka, dygnsbudgeten och de samtal agenten lämnat "
            "över till en människa. Saker som väntar på ditt beslut står inte här utan under Att göra."
        ),
    },
    {
        # components/leads/AttGora.tsx.
        "title": "Att göra",
        "category": "teknisk_support",
        "yta": KLASSISK,
        "content": (
            "Att göra samlar det som väntar på ett beslut från dig, i viktordning. Överst står hur "
            "mycket som väntar och hur länge det väntat. Därunder står köerna:\n"
            "• Eskalerat till dig: ärenden supportagenten lämnat över till en människa.\n"
            "• Svar att godkänna: agentens svar som väntar på ditt ja innan de skickas.\n"
            "• Larm: avvisade utskick och systemfel. Likadana larm står som en rad.\n"
            "• Leads: svar från dina leads, Iris utkast och dagens samtal. De hanteras under Leads, "
            "och länkarna Öppna inkorgen, Öppna utkasten och Öppna samtalen tar dig dit.\n"
            "• Kvitton att granska, för den som har kvittohanteraren.\n"
            "När inget väntar står det Inget väntar på dig."
        ),
    },
    {
        # components/leads/LeadsSida.tsx SEGMENT_ETIKETT, LeadsOversikt.tsx,
        # Konversationer.tsx, IrisInkorg.tsx.
        "title": "Leads: flikarna och vad de visar",
        "category": "teknisk_support",
        "yta": KLASSISK,
        "content": (
            "Leads är Iris, leadsagenten som hittar bolag, läser deras webbplatser och skriver "
            "utkast till mejl. Sidan har åtta flikar:\n"
            "• Översikt: nyckeltalen (utkast att godkänna, skickade mejl, svar från leads, leads i "
            "listan, möten bokade), de senaste utkasten, pågående körningar och listan med "
            "Iris-leads. Nyaste överst; Ny är bolag Iris just hittat, Redo de du granskat och vill "
            "kontakta.\n"
            "• Konversationer: när ett bolag svarar på ett mejl från Iris hamnar svaret här, med ett "
            "utkast till svar.\n"
            "• Uppföljningar: bolag som fått mejl utan att svara, och uppföljningarna som väntar på "
            "ditt ja.\n"
            "• Inkorg: Inkommande och Skickat. Under Skickat syns varje mejl som Skickas snart, "
            "Väntar på svar, Svarat, Möte eller Ej intresserad.\n"
            "• Samtal: ringlistan och återkopplingen.\n"
            "• Listor: egna importerade listor, beställda listor och er kundlista.\n"
            "• Körningar: varje körning med förlopp och resultat.\n"
            "• Erbjudanden: erbjudandena Iris får använda i mejlen.\n"
            "Ett bolag öppnas i en låda från höger, var du än står."
        ),
    },
    {
        # components/leads/LeadsSida.tsx (Kör Iris), LeadsRunForm.tsx,
        # IrisKorningar.tsx.
        "title": "Så kör du Iris",
        "category": "teknisk_support",
        "yta": KLASSISK,
        "content": (
            "1. Gå till Leads och tryck Kör Iris.\n"
            "2. Välj Antal leads och Omfattning: Research och utkast, eller Bara research. Under "
            "Filtrera kan du snäva in sökningen, till exempel antal anställda, eller lägga in egna "
            "bolag (ett per rad). Lämnar du filtren tomma letar Iris själv utifrån er sparade "
            "målgrupp.\n"
            "3. Tryck Starta körning. Följ körningen visar förloppet.\n"
            "Körningen fortsätter på servern, så du kan lämna sidan och komma tillbaka. Under "
            "Leads › Körningar ser du varje körning med förlopp och resultat, och där kan du pausa, "
            "fortsätta eller avbryta en körning. Vid paus eller avbrott blir bolag som redan "
            "researchas klara, men inga nya startas. Ett avbrott går inte att ångra.\n"
            "Hittar sökningen inga bolag, prova en bredare målgrupp."
        ),
    },
    {
        # IrisGranskning.tsx, KorningensUtkast.tsx, Bolagssida.tsx.
        "title": "Så godkänner du ett utkast",
        "category": "teknisk_support",
        "yta": KLASSISK,
        "content": (
            "Iris skickar inget mejl utan ditt ja. Utkasten som väntar står under Leads › Översikt "
            "(Utkast att godkänna), i varje körning och i bolagets låda.\n"
            "1. Öppna utkastet och läs det. Du kan ändra texten innan du godkänner.\n"
            "2. Tryck Godkänn och skicka.\n"
            "Ett godkänt mejl går genom sändspärrarna och skickas i tur och ordning från kön, "
            "vardagar från 08:00. I listan står det då Godkänt, skickas 08–16. Ett utkast som "
            "stoppats av en sändspärr märks Stoppat av sändspärr."
        ),
    },
    {
        # components/leads/Uppfoljningar.tsx.
        "title": "Uppföljningar",
        "category": "teknisk_support",
        "yta": KLASSISK,
        "content": (
            "När Iris mejl gått ut utan svar står bolagen under Leads › Uppföljningar, med datumet "
            "för nästa uppföljning. Med automatiska uppföljningar påslagna skriver Iris förfallna "
            "uppföljningar en gång i timmen; annars skrivs en uppföljning när du väljer Skapa "
            "uppföljning. Varje uppföljning väntar på ditt ja innan den skickas, och ett svar från "
            "bolaget stoppar resten."
        ),
    },
    {
        # components/leads/Samtalslista.tsx, lib/leads/konversationer.ts.
        "title": "Samtal: ringlistan och återkopplingen",
        "category": "teknisk_support",
        "yta": KLASSISK,
        "content": (
            "Ringlistan och återkopplingen hittar du under Leads › Samtal, som har två delar.\n"
            "• Återkoppling: kontaktade leads med telefonnummer, äldst kontakt först. De som ska "
            "ringas i dag står överst.\n"
            "• Ringlista: bolag utan mejladress men med telefon och namngiven VD. Numret är "
            "bolagets och antas gå till VD.\n"
            "Efter ett samtal väljer du utfall (till exempel Ej svar, Återkom med ett datum, Ej "
            "intresserad, Kontakta inte eller Möte bokat), skriver en anteckning om du vill och "
            "trycker Spara."
        ),
    },
    {
        # components/leads/LeadslistorView.tsx.
        "title": "Listor",
        "category": "teknisk_support",
        "yta": KLASSISK,
        "content": (
            "Under Leads › Listor finns egna listor ur ert CRM eller ett kalkylblad, listor ni "
            "beställt och er kundlista. Varje bolag i en lista öppnas som ett lead, och Skapa "
            "utkast gör samma research och utkast som för Iris-leads.\n"
            "Listorna är bredare och kallare än Iris: bolag med VD:ns telefon eller mejl, för samtal "
            "eller ett mer generellt utskick. Ett bolag som redan är ett Iris-lead, står i en annan "
            "lista eller är er befintliga kund kommer aldrig med.\n"
            "Kunder ni laddar upp (Ladda upp befintliga kunder) utesluts från Iris och listor. Två "
            "eller fler klara listor kan slås ihop; dubbletter tas bort på organisationsnummer och "
            "källistorna rörs inte."
        ),
    },
    {
        # components/leads/IrisErbjudanden.tsx.
        "title": "Erbjudanden",
        "category": "teknisk_support",
        "yta": KLASSISK,
        "content": (
            "Under Leads › Erbjudanden skriver ni de erbjudanden Iris får använda i mejlen. Iris "
            "fördelar de påslagna erbjudandena mellan bolagen efter vikten och mäter vad som ger "
            "svar. Erbjudandet styr hela mejlet, och agenten anpassar det till varje bolags "
            "verksamhet. Mejlet lovar bara det som står i villkoren. Ändringar gäller nya utkast.\n"
            "Tryck Lägg till erbjudande och beskriv med era ord vad mottagaren får, vad det kostar "
            "och vad de gör för att få det. Fyll i villkoren för minst en produkt först."
        ),
    },
    {
        # components/leads/IrisProdukter.tsx, IrisInstallningar.tsx,
        # lib/routes.ts (/settings/leads).
        "title": "Så lägger du till en produkt",
        "category": "teknisk_support",
        "yta": KLASSISK,
        "content": (
            "Produkterna Iris säljer står under Inställningar › Iris › Målgrupp och automation, i "
            "rutan Produkter och målgrupp.\n"
            "1. Tryck Lägg till produkt.\n"
            "2. Fyll i Namn och Nyttan för kunden.\n"
            "3. Tryck Spara produkter och målgrupp.\n"
            "Ändringen gäller från nästa körning. Iris väljer den produkt som passar varje bolag "
            "bäst och skriver bara om den. Högst åtta produkter. I samma ruta står målsegmenten, "
            "bäst först, som sökningen tar i tur och ordning."
        ),
    },
    {
        # components/snajp/SupportWorkspaceTabs.tsx, AttGora.tsx,
        # lib/routes.ts settingsSections (Kundtjänst).
        "title": "Kundtjänst",
        "category": "teknisk_support",
        "yta": KLASSISK,
        "content": (
            "Kundtjänst är supportagentens yta. Den svarar på inkommande ärenden utifrån er egen "
            "kunskapsbas.\n"
            "• Ärenden: den interna inkorgen med agentens svar.\n"
            "• Testmail (på riktiga konton): testärenden som inte blandas med skarpa.\n"
            "• Testchatt: en riktig agent mot er egen kunskapsbas, för att prova svaren. "
            "Testkörningar räknas inte som kundvolym.\n"
            "Svar som väntar på ditt ja och ärenden agenten lämnat över står under Att göra. Under "
            "Inställningar › Kundtjänst kopplar ni inkorgar och bestämmer när agenten får svara själv."
        ),
    },
    {
        # components/settings/Kunskapsbas.tsx, WebbplatsForslag.tsx.
        "title": "Så lägger du till kunskap i kunskapsbasen",
        "category": "teknisk_support",
        "yta": KLASSISK,
        "content": (
            "Kunskapsbasen är det agenterna svarar ur. Den finns under Inställningar › Företaget › "
            "Kunskapsbas.\n"
            "Skriv själv: under Skriv eller klistra in fyller du i en rubrik (till exempel Ångerrätt "
            "och returer) och texten agenterna ska svara ur, och trycker Spara i kunskapsbasen.\n"
            "Från er webbplats: Läs in er webbplats läser sajten och skriver förslag. Det brukar ta "
            "en till tre minuter, och ni kan lämna sidan under tiden. Förslagen blir artiklar först "
            "när ni lägger till dem, och era egna texter ändras inte. Ett förslag med samma rubrik "
            "som en befintlig artikel läggs inte till.\n"
            "Kategorin Erbjudande och säljfakta är det Iris läser om vad ni säljer."
        ),
    },
    {
        # Planens del 3 (POST /api/kb/forslag med källan chatt).
        "title": "Lär agenten om ert företag från Hjälprutan",
        "category": "teknisk_support",
        "content": (
            "I Hjälp och fel kan du skriva eller klistra in text om ert företag. Rutan visar exakt "
            "den rubrik och text som sparas, och du kan ändra båda. Texten hamnar som ett förslag i "
            "er egen kunskapsbas, i samma förslagslista som webbplatsens förslag, märkt med var den "
            "kom ifrån. Den blir en artikel först när ni lägger till den. Snajps agent skriver "
            "aldrig i någon annans kunskapsbas."
        ),
    },
    {
        # lib/routes.ts settingsSections.
        "title": "Inställningar",
        "category": "teknisk_support",
        "yta": KLASSISK,
        "content": (
            "Inställningar är uppdelade i delar:\n"
            "• Företaget: Företaget, Vad ni säljer, Kunskapsbas och Så ska agenten låta.\n"
            "• Iris: Målgrupp och automation, med produkter och målsegment.\n"
            "• Kundtjänst: När agenten får svara själv, och Inkorgar.\n"
            "• Kontot: Team, Plan och fakturering, Tillägg, Notiser och Tema. Fakturering hittar du "
            "alltså under Kontot.\n"
            "Vad ni säljer fyller ni i med fyra fält: vad ni säljer, vem ni säljer till, erbjudandet "
            "och nästa steg ni vill ha. Tryck Spara affärskontexten."
        ),
    },
    {
        # Gäller båda gränssnitten: inloggningen är gemensam. Luckan syntes i provfrågorna mot
        # main 2026-11-30 ("Hur byter jag lösenord?" hade ingen artikel). Orden lösenord,
        # lösenordet, byta, ändra och glömt står alla i texten: ordstamningen gör inte
        # "lösenordet" till "lösenord".
        "title": "Byta eller återställa lösenordet",
        "category": "teknisk_support",
        "kallor": ("components/auth/LoginForm.tsx", "components/auth/ResetPasswordForm.tsx"),
        "etiketter": ("Glömt lösenordet?", "Nytt lösenord", "Upprepa lösenordet", "Spara lösenordet"),
        "content": (
            "Ditt lösenord byter du från inloggningssidan. Det finns ingen inställning för att ändra "
            "lösenord inne i Snajp, så gör så här, oavsett om du har glömt lösenordet eller bara vill "
            "byta det:\n"
            "1. Logga ut och gå till inloggningssidan.\n"
            "2. Tryck Glömt lösenordet? och skriv adressen du registrerade dig med. Vi skickar en "
            "länk till den adressen.\n"
            "3. Öppna länken. Under Nytt lösenord väljer du ett lösenord med minst 8 tecken, fyller "
            "i det igen under Upprepa lösenordet och trycker Spara lösenordet. Du loggas in direkt "
            "efteråt.\n"
            "Länken går ut efter en timme och kan bara användas en gång. Har den gått ut begär du "
            "en ny på samma sätt. Kommer inget mejl: titta i skräpposten och kontrollera att det är "
            "adressen du registrerade dig med."
        ),
    },
    {
        # Planens del 1 och 5, och statusorden i kontraktet
        # (app/api/plattformsarenden.py, migration 156).
        "title": "Rapportera ett fel i Snajp, och vad som händer sedan",
        "category": "teknisk_support",
        "content": (
            "I Hjälp och fel väljer du Något är fel och fyller i vad du gjorde, vad som hände och "
            "vad du väntade dig. Du kan lägga till en bild. Under "
            "fälten står vad som skickas med: sidan, tiden, din roll och läget, alltså ert paket, "
            "era tillägg, vald flik och om kontot är ett testkonto. Rapporten kvitteras direkt "
            "med ett ärendenummer som börjar på F-.\n"
            "Under Mina ärenden i samma ruta ser du var rapporten står:\n"
            "• Mottaget: rapporten är sparad hos Snajp.\n"
            "• Vi undersöker: en människa hos Snajp har läst den.\n"
            "• Rättning på gång: rättningen tas fram.\n"
            "• Redo att testa: en testversion är klar. Öppna den och svara på Fungerade det? Svarar "
            "du nej går ärendet tillbaka till Rättning på gång med din kommentar och samma nummer. "
            "Svarar du Det blev sämre går det också tillbaka till Rättning på gång, och ändringen "
            "tas bort i stället för att rättas vidare.\n"
            "• Godkänd, granskas av oss: du svarade ja, och Snajp granskar innan något går ut.\n"
            "• Ute i Snajp: rättningen finns i Snajp.\n"
            "• Behöver mer från dig: Snajp har en fråga, och du svarar i kortet.\n"
            "• Stängd: en människa har skrivit varför.\n"
            "Bara du som skrev rapporten ser den. Du kan fortsätta fråga i Hjälp och fel medan felet rättas."
        ),
    },
]


def _med_skelett(artikel: dict) -> dict:
    """En artikel utan egen text får skelettet ur funktionsgrafen: var saken står, vad den kräver
    och vem som ser den (hjalp_funktionsgraf.skelett). En artikel med text står som den är skriven.
    En artikel med `ur_grafen` skrivs helt ur grafen: talen på en översikt eller i menyn, eller
    lägena (hjalp_funktionsgraf.artikeltext), så att den följer grafen utan att läsas om."""
    if artikel.get("ur_grafen") and not artikel["content"].strip():
        return {**artikel, "content": hjalp_funktionsgraf.artikeltext(artikel["ur_grafen"])}
    if artikel.get("noder") and not artikel["content"].strip():
        return {**artikel, "content": hjalp_funktionsgraf.skelett(artikel["noder"])}
    return artikel


def _artiklar() -> list[dict]:
    snajp = [a for a in SNAJP_KB if a["title"] not in UTESLUTNA_SNAJP_RUBRIKER]
    return snajp + PRODUKTHJALP + [hjalp_loften.artikel()] + [_med_skelett(a) for a in PRODUKTHJALP_CRM]


#: Hjälpens kunskapsbas: Snajps artiklar och produkthjälpen för båda gränssnitten.
KB_ARTICLES: list[dict] = _artiklar()


def _nyckel(rubrik: str | None) -> str:
    return (rubrik or "").strip().lower()

#: Rubriker som stått i filen och sedan tagits bort eller döpts om. Seedningen
#: raderar dem, annars svarar agenten ur en artikel som filen inte längre bär
#: (samma mönster som snajp_kb.FORLEGADE_RUBRIKER). När arbetsytan stängs och
#: PRODUKTHJALP tas bort ska dess rubriker stå här.
FORLEGADE_RUBRIKER: tuple[str, ...] = (
    # Erbjudandena flyttade till produkterna i planen P6 steg 8.
    "Snajp CRM: Kampanjer och erbjudanden",
    # Snajps artikel om dataskyddet följer inte längre med hit (UTESLUTNA_SNAJP_RUBRIKER).
    "Dataskydd och var uppgifterna finns",
)


def forlegade() -> tuple[str, ...]:
    """Rubrikerna synken ska radera hos hjälpens kund: de egna och Snajps.

    Hjälpen bär också snajp_kb.py:s artiklar. Döps en av dem om där raderas
    den gamla rubriken hos kunden `snajp` (snajp_kb.FORLEGADE_RUBRIKER), och
    utan den listan hade hjälpens kund burit både den gamla och den nya för
    alltid. En rubrik som står i hjälpens fil i dag raderas aldrig."""
    finns = {_nyckel(a["title"]) for a in KB_ARTICLES}
    return tuple(r for r in (*SNAJP_FORLEGADE, *FORLEGADE_RUBRIKER) if _nyckel(r) not in finns)


#: Gränssnittet varje märkt artikel beskriver, per rubrik. Filen äger hjälpens
#: artiklar, så filen är också registret: databasen behöver ingen egen kolumn.
YTA_PER_RUBRIK: dict[str, str] = {_nyckel(a["title"]): a["yta"] for a in KB_ARTICLES if a.get("yta")}


#: Plattformsadminens artiklar (planen 2026-12-04, del J2 steg 10), per rubrik. De lämnas bara
#: ut när lägesbilden säger plattformsadmin (urval nedan).
PLATTFORMSADMINS_RUBRIKER: frozenset[str] = frozenset(
    _nyckel(a["title"]) for a in KB_ARTICLES if a.get("bara_plattformsadmin")
)


def urval(artiklar: list[dict], yta: str | None = None, lage: dict | None = None) -> list[dict]:
    """Hjälpens urval bland träffarna: det andra gränssnittets artiklar bort (for_ytan), och
    plattformsadminens artiklar bort utom när lägesbilden säger plattformsadmin. Utan lägesbild
    räknas frågan som en kunds."""
    ar_admin = bool(lage) and lage.get("roll") == "plattformsadmin"
    kvar = for_ytan(artiklar, yta)
    if ar_admin:
        return kvar
    return [a for a in kvar if _nyckel(a.get("title")) not in PLATTFORMSADMINS_RUBRIKER]


def for_ytan(artiklar: list[dict], yta: str | None) -> list[dict]:
    """Träffarna utan det ANDRA gränssnittets artiklar.

    En artikel utan märkning (Snajps allmänna artiklar, felrapporten, en
    artikel lagd för hand) gäller båda och följer alltid med. Utan känd yta
    rörs ingenting."""
    if yta not in (KLASSISK, CRM):
        return artiklar
    return [a for a in artiklar if YTA_PER_RUBRIK.get(_nyckel(a.get("title")), yta) == yta]


#: Sidorna i Snajp CRM: vyns nyckel (vägen under /dashboard, eller under roten för
#: adminens vyer: `admin/kunder` står på /admin/kunder) och namnet som står i menyn.
#: Sedan 2026-12-04 (planen del J2 steg 9) skrivs tabellen ur funktionsgrafen, som byggs
#: ur samma register som menyn (lib/crm/vyregister.ts), i stället för för hand. Den
#: längsta nyckeln som adressen börjar med gäller, så att en körnings egen sida
#: (leads/korningar/<id>) hör till Körningar.
CRM_SIDOR: dict[str, str] = hjalp_funktionsgraf.crm_sidor()

#: Den äldre arbetsytans inställningar (lib/routes.ts settingsSections), hela vägen. Sedan
#: steg 7 är /settings den enda adress som bara den äldre arbetsytan har: med nödbromsen
#: av leder adressen till det nya gränssnittets inställningar, och då frågar ingen därifrån.
KLASSISKA_SIDOR: dict[str, str] = {
    "/settings": "Inställningar",
    "/settings/affarskontext": "Inställningar › Vad ni säljer",
    "/settings/kunskapsbas": "Inställningar › Kunskapsbas",
    "/settings/soul": "Inställningar › Så ska agenten låta",
    "/settings/leads": "Inställningar › Iris › Målgrupp och automation",
    "/settings/regler": "Inställningar › Kundtjänst › När agenten får svara själv",
    "/settings/mailboxes": "Inställningar › Kundtjänst › Inkorgar",
}

#: Det en sökväg får bestå av. Allt annat är ingen sida.
_SOKVAG = re.compile(r"/[A-Za-z0-9/_\-\[\].%]{0,299}")


def _langsta(vag: str, tabell: dict[str, str]) -> str:
    """Namnet för den längsta nyckeln som vägen är eller börjar med, annars tomt."""
    for nyckel in sorted(tabell, key=len, reverse=True):
        if vag == nyckel or (nyckel and vag.startswith(f"{nyckel}/")):
            return tabell[nyckel]
    return ""


def _ny_nyckel(gammal: str) -> str:
    """Nycklarna före steg 7 mot de nya, som lib/crm/adress.ts (`nyNyckel`): `iris` blev
    `leads`, `iris/leads` blev `leads/alla` och `kundtjanst` blev `support`."""
    if gammal == "iris/leads" or gammal.startswith("iris/leads/"):
        return "leads/alla" + gammal[len("iris/leads"):]
    if gammal == "iris" or gammal.startswith("iris/"):
        return "leads" + gammal[len("iris"):]
    if gammal == "kundtjanst" or gammal.startswith("kundtjanst/"):
        return "support" + gammal[len("kundtjanst"):]
    return gammal


def _under(vag: str, rot: str) -> str | None:
    """Vägen under roten utan snedstreck i ändarna, eller None när vägen inte hör dit."""
    if vag == rot or vag.startswith(f"{rot}/"):
        return vag[len(rot):].strip("/")
    return None


def plats(sida: str | None) -> tuple[str | None, str]:
    """(gränssnitt, sidans namn) för sidan kunden står på. (None, "") för allt okänt.

    Sidan kommer ur klienten. Ur den tas bara två saker, båda ur fasta
    tabeller: vilket gränssnitt adressen hör till, och sidans namn i menyn.

    Allt under /dashboard och /admin är Snajp CRM sedan steg 7 (lib/crm/adress.ts):
    `/dashboard/<nyckel>` och `/admin/<x>` (nyckeln `admin/<x>`). De gamla adresserna
    under /crm leder dit och ger samma sida. /settings är den äldre arbetsytans."""
    vag = (sida or "").split("?")[0].split("#")[0].strip()
    if not _SOKVAG.fullmatch(vag):
        return None, ""
    vag = vag.rstrip("/") or "/"
    dashboard = _under(vag, "/dashboard")
    if dashboard is not None:
        return CRM, _langsta(dashboard, CRM_SIDOR)
    admin = _under(vag, "/admin")
    if admin is not None:
        return CRM, _langsta(f"admin/{admin}".rstrip("/"), CRM_SIDOR)
    crm = _under(vag, "/crm")
    if crm is not None:
        return CRM, _langsta(_ny_nyckel(crm), CRM_SIDOR)
    if _under(vag, "/settings") is not None:
        return KLASSISK, _langsta(vag, KLASSISKA_SIDOR)
    return None, ""


def ytblock(yta: str | None, sidnamn: str = "") -> str:
    """Raden i ärendekontexten om var kunden står. Vår egen text, aldrig kundens."""
    pa_sidan = f", på sidan {sidnamn}" if sidnamn else ""
    if yta == CRM:
        return (
            f"VAR KUNDEN STÅR: i Snajp CRM, Snajps nya gränssnitt{pa_sidan}. Underlaget innehåller bara "
            "artiklar som gäller det gränssnittet. Beskriv vägar och knappar som de står där, och säg inte "
            '"Snajp CRM" i varje mening: kunden ser bara ett gränssnitt. Säger kunden "här" eller "den här '
            'sidan" menas sidan ovan.'
        )
    if yta == KLASSISK:
        return (
            f"VAR KUNDEN STÅR: i arbetsytan, Snajps klassiska gränssnitt{pa_sidan}. Underlaget innehåller bara "
            'artiklar som gäller det gränssnittet. Säger kunden "här" eller "den här sidan" menas sidan ovan.'
        )
    return (
        "VAR KUNDEN STÅR: okänt. Snajp har två gränssnitt. En artikel vars rubrik börjar med "
        '"Snajp CRM:" gäller det nya gränssnittet, som alla kunder har; övrig produkthjälp gäller den '
        "äldre arbetsytan, som bara visas under en övergång. Svara i första hand utifrån Snajp CRM, och "
        "skiljer sig svaret, säg vilket gränssnitt du beskriver."
    )


# --- Lägesbilden (planen 2026-12-04, del J1) ---------------------------------
#
# Next-servern bygger lägesbilden ur sessionen (lib/snajp/hjalp.ts: hjalpLage), och
# backenden har redan prövat den mot listorna i schemas.HjalpLage. Här blir den rader
# ur fasta tabeller: varje ord i blocket står i en tabell nedan, aldrig något som
# kommit ur klienten. Blocket blir också källa för faktagrinden (support_agent.py),
# så att agenten får säga "du har läsbehörighet" utan att grinden stryker det.

#: lib/routes.ts: productKeys, med namnen kunden ser i menyn.
LAGE_PRODUKTNAMN: dict[str, str] = {
    "leads": "Leads (Iris, leadsagenten)",
    "support": "Support (supportagenten)",
    "bookkeeping": "Kvitton (kvittohanteraren)",
}

#: lib/addons.ts: addonCatalog, namnen på svenska.
LAGE_TILLAGGSNAMN: dict[str, str] = {
    "inbox": "Kopplad inkorg",
    "vision": "Bildanalys",
    "kb_autoingest": "Synkad kunskapsbas",
    "multilang": "Engelsk agent",
    "own_domain": "Egen domän",
    "reports": "Månadsrapport",
    "leadlists": "Leadslistor",
    "crm": "Snajp CRM",
    "webblank": "Spårad webbplatslänk",
}

#: Rollen och vad den betyder (lib/crm/felkoder.ts: PROXYKODER.lasroll, lib/data/dashboard.ts: arAgare).
LAGE_ROLLTEXT: dict[str, str] = {
    "agare": "ägare av arbetsytan. Bara ägaren kan starta provperioden",
    "medlem": "medlem, kan se och ändra",
    "lasare": (
        "läsbehörighet. Kunden kan följa allt men inte ändra något, så knappar som ändrar "
        "något är avstängda eller dolda för kunden"
    ),
    "plattformsadmin": "plattformsadmin hos Snajp, som också ser plattformens sidor",
}

#: Vyn (lib/vy.ts): kundens egen, adminens demovy eller ett besök hos en kund.
LAGE_VYTEXT: dict[str, str] = {
    "kund": "den egna arbetsytan",
    "demo": "demovyn, som visar demokontot",
    "besok": "ett besök hos en kunds arbetsyta, som plattformsadmin",
}

LAGE_SPRAKTEXT: dict[str, str] = {"sv": "svenska", "en": "engelska"}

#: Parametrarna i sidans adress och vad de heter för kunden.
LAGE_PARAMETERNAMN: dict[str, str] = {
    "flik": "Fliken",
    "vy": "Vyn",
    "steg": "Steget i filtret",
    "lager": "Lagret",
    "lista": "Listan",
    "niva": "Nivån",
    "urval": "Urvalet",
}

#: Värdena med namnen som står i vyerna (components/crm/app). Samma värde kan finnas på
#: flera sidor; namnet är då det de har gemensamt, och sidans namn står på raden ovan.
LAGE_VARDENAMN: dict[str, str] = {
    "profil": "Profil och målgrupp",
    "saljer": "Vad ni säljer",
    "automation": "Automation",
    "overlamning": "Överlämning",
    "utskick": "Utskick",
    "onskemal": "Önskemål",
    "regler": "Regler",
    "artiklar": "Artiklar",
    "forslag": "Förslag",
    "oversikt": "Översikt",
    "personer": "Personer",
    "affarer": "Affärer",
    "moten": "Möten",
    "mejl": "Mejl",
    "historik": "Historik",
    "filer": "Filer",
    "kalla": "Källa",
    "leads": "Leads",
    "bortvalda": "Bortvalda",
    "agentprofil": "Agentprofil och tillägg",
    "uppgifter": "Uppgifter och kontakter",
    "underlag": "Underlag och flöde",
    "flytt": "Flytt till main",
    "korningar": "Körningar",
    "handelser": "Händelser",
    "testkorningar": "Testkörningar",
    "kostnad": "Kostnad per agent",
    "kampanjer": "Kampanjer",
    "erbjudanden": "Erbjudanden",
    "alla": "Alla",
    "inkommande": "Inkommande",
    "att_gora": "Att göra",
    "listor": "Listor",
    "saljlista": "Säljlista",
    "kunder": "Befintliga kunder",
    "vantar": "Väntar",
    "nasta": "Nästa uppföljning",
    "skickade": "Skickade",
    "granska": "Att granska",
    "snart": "Skickas snart",
    "skickat": "Skickat",
    "domar": "Domar från teamet",
    "utkast": "Utkast väntar",
    "svarat": "Svarat",
    "mote": "Möte bokat",
    "aterkom": "Återkom",
    "ej_intresserad": "Ej intresserad",
    "kontakta_inte": "Kontakta inte",
    "support": "Support",
    "aterkoppling": "Återkoppling",
    "ring": "Ringlista",
    "error": "Fel",
    "warning": "Varning",
    "info": "Info",
    "klara": "Klara",
}

#: Panelernas sorter: en parameter som bär ett id blir bara det här ordet.
LAGE_PANELNAMN: dict[str, str] = {
    "lead": "ett lead",
    "bolag": "ett bolag",
    "person": "en person",
    "affar": "en affär",
    "uppgift": "en uppgift",
    "trad": "en konversation",
    "mejl": "ett mejl",
    "utkast": "ett utkast",
    "korning": "en körning",
    "samtal": "ett samtal",
    "arende": "ett ärende",
    "kampanj": "en kampanj",
    "erbjudande": "ett erbjudande",
    "artikel": "en kunskapsartikel",
    "forslag": "ett förslag",
    "kanal": "en kanal",
    "integration": "en integration",
    "webhook": "en webhook",
    "kvitto": "ett kvitto",
    "kund": "en kund",
    "felrapport": "en felrapport",
}


def _upprakning(ord: list[str]) -> str:
    if not ord:
        return ""
    return ord[0] if len(ord) == 1 else f"{', '.join(ord[:-1])} och {ord[-1]}"


def lagerader(lage: dict | None) -> list[str]:
    """Lägesbilden som rader ur tabellerna ovan. Ett värde som inte står i en tabell
    hoppas över: schemat har redan stoppat det, och här skrivs bara vår egen text."""
    if not lage:
        return []
    rader: list[str] = []
    produkter = [LAGE_PRODUKTNAMN[p] for p in lage.get("produkter") or [] if p in LAGE_PRODUKTNAMN]
    rader.append(f"Paket: {_upprakning(produkter) or 'ingen agent'}.")
    tillagg = [LAGE_TILLAGGSNAMN[t] for t in lage.get("tillagg") or [] if t in LAGE_TILLAGGSNAMN]
    rader.append(f"Tillägg: {_upprakning(tillagg) or 'inga'}.")
    if lage.get("roll") in LAGE_ROLLTEXT:
        rader.append(f"Roll: {LAGE_ROLLTEXT[lage['roll']]}.")
    if lage.get("testkonto") is True:
        rader.append(
            "Testkonto: ja. Kontot skapades som testkonto. Har provperioden inte startats är det i testläge: "
            "inget skickas, inga riktiga kopplingar görs och antalet körningar per dygn är begränsat."
        )
    else:
        rader.append("Testkonto: nej.")
    if lage.get("vy") in LAGE_VYTEXT:
        rader.append(f"Vy: {LAGE_VYTEXT[lage['vy']]}.")
    if lage.get("sprak") in LAGE_SPRAKTEXT:
        rader.append(f"Gränssnittets språk: {LAGE_SPRAKTEXT[lage['sprak']]}.")
    sidan = lage.get("sidan") or {}
    for param, namn in LAGE_PARAMETERNAMN.items():
        varde = sidan.get(param)
        if varde in LAGE_VARDENAMN:
            rader.append(f"{namn} som är vald på sidan: {LAGE_VARDENAMN[varde]}.")
    paneler = [LAGE_PANELNAMN[p] for p in lage.get("paneler") or [] if p in LAGE_PANELNAMN]
    if paneler:
        rader.append(f"Öppet på sidan: {_upprakning(paneler)}.")
    return rader


def lageblock(lage: dict | None) -> str:
    """Blocket i ärendekontexten. Tomt utan lägesbild, så att en äldre klient frågar som förut."""
    rader = lagerader(lage)
    if not rader:
        return ""
    return (
        "LÄGET FÖR KUNDEN (ur inloggningen, inte ur kundens text; du får säga det rakt ut, "
        "till exempel att en knapp är grå för att kunden har läsbehörighet):\n"
        + "\n".join(f"- {rad}" for rad in rader)
    )


#: Sidnamn som inte pekar ut ett ämne. Arbetsytans Leads är åtta flikar bakom en
#: adress, och ordet stod i så många artiklar att "Var hittar jag ringlistan?"
#: därifrån hittade flikarnas artikel i stället för ringlistans (sökprovet
#: 2026-11-30).
_SAGER_INGET = frozenset({"", "Översikt", "Leads", "Inställningar", "Kundtjänst", "Företaget"})


def sokord(sidnamn: str) -> str:
    """Ordet att lägga till sökfrågan: sidans eget namn, så att "hur godkänner jag det här?"
    på sidan Utkast hittar artikeln om utkast. Ett namn som inte pekar ut ett ämne ger inget ord."""
    sista = sidnamn.split("›")[-1].strip()
    return "" if sista in _SAGER_INGET else sista


async def ar_hjalpens(storage, tenant_id: str) -> bool:
    """Är det här hjälpens egen kund. Bara den får urvalet och raden om var kunden står."""
    rad = await storage.get_tenant(tenant_id)
    return bool(rad) and rad.get("slug") == _hjalpens_slug()


def artiklar_for(ytor: tuple[str, ...] | None = None, *, ka_pa: bool = False) -> list[dict]:
    """Filens artiklar. Med `ytor`: de omärkta plus de som hör till något av gränssnitten.

    Urvalet finns för en miljö vars kod ännu inte kan välja efter gränssnitt
    (`for_ytan` kom 2026-11-30): där får basen inte bära det andra
    gränssnittets artiklar, för agenten skulle visa dem för alla.

    `ka_pa` (Settings.ka_pa, skickas in av den som läst inställningarna): löftesartikeln
    i den form som gäller när den kodande agenten är på (hjalp_loften.artikel)."""
    artiklar = KB_ARTICLES
    if ka_pa:
        loftet = hjalp_loften.artikel(ka_pa=True)
        artiklar = [loftet if a["title"] == hjalp_loften.RUBRIK else a for a in KB_ARTICLES]
    if ytor is None:
        return list(artiklar)
    return [a for a in artiklar if a.get("yta") is None or a["yta"] in ytor]


async def seed_hjalp(storage, *, slug: str | None = None, ytor: tuple[str, ...] | None = None) -> dict[str, int]:
    """Skapar hjälpens kund (om den saknas) och synkar dess kunskapsbas mot filen.

    Filen ÄGER artiklarna (egen_kb.synka): en som saknas läggs till, en ändrad
    byts, en oförändrad lämnas, förlegade rubriker raderas och en rubrik som
    aldrig stått i filen rörs inte. Idempotent: en andra körning gör
    ingenting. Två artiklar med samma rubrik i filen vore en dubblett i basen;
    KB_ARTICLES har inga, och testet vaktar det (tests/test_snajp_hjalp_kb.py).
    `ytor` begränsar till ett gränssnitts artiklar (se `artiklar_for`); det
    andra gränssnittets artiklar som redan ligger i basen rörs då inte.

    När kunden väl finns följer basen filen vid varje uppstart
    (egen_kb.synka_vid_uppstart), så skriptet behövs bara första gången.

    Returnerar {"tillagda": n, "bytta": n, "borttagna": n}.
    """
    from ..config import get_settings

    slug = slug or _hjalpens_slug()
    # kraver_avtal=False gäller bara en NY tenant (create_tenant är en upsert
    # som aldrig rör en befintligs flagga). Hjälpen är en intern tenant.
    tenant = await storage.create_tenant(slug=slug, name=HJALP_TENANT_NAME, kraver_avtal=False)
    artiklar = artiklar_for(ytor, ka_pa=get_settings().ka_pa)
    return await egen_kb.synka(storage, tenant["id"], artiklar, forlegade=forlegade())


async def main() -> None:
    from ..config import get_settings

    settings = get_settings()
    if not settings.database_url:
        print("DATABASE_URL saknas. Inget att seeda.")
        return
    from ..storage.postgres import PostgresStorage

    import sys

    # `--bara-klassisk`: för en miljö vars kod inte väljer artiklar efter gränssnitt än (se artiklar_for).
    ytor = (KLASSISK,) if "--bara-klassisk" in sys.argv[1:] else None
    storage = await PostgresStorage.connect(settings.database_url)
    try:
        utfall = await seed_hjalp(storage, ytor=ytor)
        print(
            f"{settings.hjalp_tenant_slug}: {utfall['tillagda']} nya, {utfall['bytta']} bytta och "
            f"{utfall['borttagna']} borttagna artiklar"
            + (" (bara arbetsytans och de allmänna)" if ytor else "")
            + ". Utan vektorer; scripts/fyll_embeddings.py fyller dem."
        )
    finally:
        await storage.close()


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())
