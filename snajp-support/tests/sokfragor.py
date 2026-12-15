"""Frågor som kunder ställer, och artikeln som ska hittas.

Underlaget för två prov av sökningen i Snajps egna kunskapsbaser:

  * tests/db/test_hjalp_kb_sok.py kör dem mot en riktig Postgres (CI), med
    samma svenska fulltext som produktionen. Minnets sökning räknar bara
    gemensamma ord och säger ingenting om böjningar.
  * tests/test_snajp_hjalp_kb.py kör ett urval mot minnet.

Frågorna är skrivna som en kund skriver: korta, med vardagsord och utan
gränssnittets egna termer när kunden inte rimligen kan dem. En fråga som
missar är ett fynd om ARTIKELN: den saknar orden kunden använder. Rätta
artikeln, inte frågan.

Hjälpens frågor bär sidan kunden står på (som Hjälp och fel skickar den);
sidan avgör gränssnittet och därmed vilka artiklar agenten får se. Sedan steg 7
är allt under /dashboard och /admin Snajp CRM, och den äldre arbetsytan känns
bara igen på /settings (nödbromsen; app/tenants/snajp_hjalp.py: `plats`).
"""

from __future__ import annotations

_KOR = "Snajp CRM: så kör du Iris"
_GODKANN = "Snajp CRM: så godkänner du ett utkast"
_KONV = "Snajp CRM: Konversationer, svar från leads"
_UPPF = "Snajp CRM: Uppföljningar"
_SAMTAL = "Snajp CRM: Samtal, återkopplingen och ringlistan"
_LISTOR = "Snajp CRM: Listor, beställ, importera och er kundlista"
_KAMP = "Snajp CRM: Kampanjer"
_PROD = "Snajp CRM: Produkter, målgrupp, erbjudanden, mejl och test"
_KORN = "Snajp CRM: Körningar och autopiloten"
_IRISINST = "Snajp CRM: Iris inställningar, målgrupp, produkter och automation"
_INST = "Snajp CRM: Inställningar"
_KB = "Snajp CRM: så lägger du till kunskap i kunskapsbasen"
_MEJL = "Snajp CRM: Mejl, hur era mejl skickas och vart svaren går"
_SUPPORT = "Snajp CRM: Support"
_ARENDEN = "Snajp CRM: Ärenden, kundmejlen och agentens svar"
_TESTCHATT = "Snajp CRM: Testchatt, prova supportagenten"
_OVERL = "Snajp CRM: Överlämnade, svara kunden när agenten lämnat över"
_KANALER = "Snajp CRM: Kanaler, WhatsApp, Messenger, Slack och Teams"
_INTEGR = "Snajp CRM: Integrationer, era egna system som verktyg"
_LARANDE = "Snajp CRM: Lärande, agenternas förslag"
_MENY = "Snajp CRM: menyn och var du hittar saker"
_KUNDER = "Snajp CRM: Kunder, registret med bolag, personer, affärer och uppgifter"
_DATA = "Snajp CRM: Data, synk, spärrar och utvecklare"
_ATTGORA = "Snajp CRM: Att göra, det som väntar på ditt beslut"
_PROV = "Snajp CRM: Starta provperioden, från testkonto till alla funktioner"
_FEL = "Rapportera ett fel i Snajp, och vad som händer sedan"
_LOSEN = "Byta eller återställa lösenordet"
_SAKERHET = "Snajp CRM: Säkerhet, supportåtkomst och åtkomstlogg"
# Luckorna som skrevs ikapp (planen för den autonoma supportagenten, fas 7).
_SAND = "Snajp CRM: när godkända mejl skickas, sändfönstret och dagens tak"
_AVS = "Snajp CRM: Avsändare saknas och andra besked om att inget mejl går ut"
_GMAIL = "Snajp CRM: koppla Gmail eller Outlook, Googles varning och vanliga problem"
_URK = "Snajp CRM: ta bort en brevlåda ur Snajp"
_AUTO = "Snajp CRM: när autopiloten inte startar"
_FOT = "Snajp CRM: foten i mejlen och en egen fot"
_POL = "Snajp CRM: länken till er integritetspolicy"
_ADR = "Snajp CRM: Snajp-adressen, hur den bildas och vart svaren går"
_KONTO = "Snajp CRM: kontomejl, mejl om ert eget konto"
# Artiklarna som skrivs ur funktionsgrafen (fas 7: talen i ytan och lägena).
_TAL_OVERSIKT = "Snajp CRM: talen på Översikt, vad de räknar och var raderna står"
_TAL_LEADS = "Snajp CRM: talen på Leads-översikten, vad de räknar och var raderna står"
_TAL_SUPPORT = "Snajp CRM: talen på Support-översikten, vad de räknar och var raderna står"
_TAL_MENY = "Snajp CRM: talen i menyn, på Konversationer, Samtal och Överlämnade"
_LAGEN = "Snajp CRM: var du står i menyn, på datorn och på telefonen"
# Löftestabellen och lagrummen (fas 7). Rubriken på löftena står i app/tenants/hjalp_loften.py.
_LOFTEN = "Hur Snajp skyddar er data: andra kunder, språkmodellen och supportens besök"
_LAGRUM = "Snajp CRM: lagrummen bakom stycket om personuppgifter i foten"

#: (sidan kunden står på, frågan, artikeln som ska vara bland träffarna).
HJALPFRAGOR: list[tuple[str, str, str]] = [
    # --- Snajp CRM -----------------------------------------------------------
    # Artiklarna som funktionsgrafen krävde (planen 2026-12-04, del J2 steg 9 och 13).
    ("/dashboard/att-gora", "Vad väntar på mig?", _ATTGORA),
    ("/dashboard", "Var ser jag allt som väntar på mitt beslut?", _ATTGORA),
    ("/dashboard/installningar/provperiod", "Hur startar jag provperioden?", _PROV),
    # Planen P10, steg 7.
    ("/dashboard/installningar/sakerhet", "Hur ger jag Snajps support åtkomst?", _SAKERHET),
    ("/dashboard", "Vem hos Snajp har läst våra uppgifter?", _SAKERHET),
    ("/dashboard", "Hur kommer jag ur testläget?", _PROV),
    # Luckorna som skrevs ikapp (fas 7). Frågorna är egna, skrivna som en kund skriver.
    ("/dashboard/leads/utkast", "Varför har mitt godkända mejl inte skickats än?", _SAND),
    ("/dashboard/leads/utkast", "Hur många mejl skickas per dag?", _SAND),
    ("/dashboard", "Jag godkände mejlen i går kväll, när går de iväg?", _SAND),
    ("/dashboard/installningar/mejl", "Det står Avsändare saknas, vad betyder det?", _AVS),
    ("/dashboard/leads/utkast", "Varför går inga mejl ut?", _AVS),
    ("/dashboard/installningar/mejl", "Hur kopplar jag Gmail?", _GMAIL),
    ("/dashboard/installningar/mejl", "Google säger att appen inte är verifierad", _GMAIL),
    ("/dashboard/installningar/mejl", "Mitt app-lösenord till Gmail fungerar inte", _GMAIL),
    ("/dashboard/installningar/mejl", "Hur kopplar jag ur inkorgen?", _URK),
    ("/dashboard/installningar/mejl", "Hur tar jag bort en inkorg?", _URK),
    ("/dashboard/installningar/iris", "Varför startar inte autopiloten?", _AUTO),
    ("/dashboard/leads/korningar", "Autopiloten är på men ingen körning har startat", _AUTO),
    ("/dashboard/installningar/mejl/signatur", "Kan jag skriva en egen fot?", _FOT),
    ("/dashboard/leads/utkast", "Varför står det ett stycke om personuppgifter längst ned i mejlet?", _FOT),
    ("/dashboard/installningar", "Var lägger jag in länken till vår integritetspolicy?", _POL),
    ("/dashboard/leads/utkast", "Varför stoppas mejlen när integritetspolicyn saknas?", _POL),
    ("/dashboard/installningar/mejl", "Vilken adress går mejlen från med Snajp-adressen?", _ADR),
    ("/dashboard/installningar/mejl", "Vart går svaren när vi skickar från Snajp-adressen?", _ADR),
    ("/dashboard/support/arenden", "Varför ligger en faktura i Att hantera?", _KONTO),
    ("/dashboard/support/arenden", "Vad är ett kontomejl?", _KONTO),
    ("/dashboard/leads", "Hur kör jag Iris?", _KOR),
    ("/dashboard/leads", "Hur startar jag en körning?", _KOR),
    ("/dashboard/leads", "Hur får jag nya leads?", _KOR),
    ("/dashboard/leads/korningar", "Kan jag pausa en körning?", _KOR),
    ("/dashboard/leads/korningar", "Hur avbryter jag körningen?", _KOR),
    ("/dashboard/leads/korningar", "Varför fick jag färre leads än jag beställde?", _KOR),
    ("/dashboard/leads/utkast", "Hur godkänner jag ett utkast?", _GODKANN),
    ("/dashboard/leads/utkast", "Hur godkänner jag det här?", _GODKANN),
    ("/dashboard/leads/utkast", "När skickas mejlen?", _GODKANN),
    ("/dashboard/leads/utkast", "Kan jag ändra texten i mejlet innan det skickas?", _GODKANN),
    ("/dashboard/leads/utkast", "Hur skickar jag ett provmejl till mig själv?", _GODKANN),
    ("/dashboard/leads/konversationer", "Ett bolag har svarat, vad gör jag?", _KONV),
    ("/dashboard/leads/konversationer", "Var ser jag svaren från mina leads?", _KONV),
    ("/dashboard/leads/uppfoljningar", "Hur fungerar uppföljningarna?", _UPPF),
    ("/dashboard/leads/uppfoljningar", "Skickas uppföljningar automatiskt?", _UPPF),
    ("/dashboard/leads/samtal", "Var hittar jag ringlistan?", _SAMTAL),
    ("/dashboard/leads/samtal", "Vad händer när jag väljer Ej svar?", _SAMTAL),
    ("/dashboard/leads/samtal", "Hur registrerar jag ett samtal?", _SAMTAL),
    ("/dashboard/leads/listor", "Hur importerar jag en lista?", _LISTOR),
    ("/dashboard/leads/listor", "Hur laddar jag upp våra befintliga kunder?", _LISTOR),
    ("/dashboard/leads/listor", "Hur beställer jag en lista med bolag?", _LISTOR),
    ("/dashboard/leads/kampanjer", "Hur skapar jag en kampanj?", _KAMP),
    ("/dashboard/leads/produkter", "Hur lägger jag till ett erbjudande?", _PROD),
    ("/dashboard/leads/produkter", "Hur testar jag två mejl mot varandra?", _PROD),
    ("/dashboard/leads/produkter", "Kan jag se ett exempel på mejlet innan det skickas?", _PROD),
    ("/dashboard/leads/produkter", "Hur bygger jag ett eget upplägg för mejlen?", _PROD),
    ("/dashboard/leads/korningar", "Hur slår jag på autopiloten?", _KORN),
    ("/dashboard/leads/korningar", "Vad betyder tratten?", _KORN),
    ("/dashboard/leads", "Var ändrar jag målgruppen?", _IRISINST),
    ("/dashboard/installningar/iris", "Hur lägger jag till en produkt?", _IRISINST),
    ("/dashboard/installningar/iris", "Hur ändrar jag signaturen i mejlen?", _IRISINST),
    ("/dashboard/leads", "Kan Iris skicka mejl utan att jag godkänner?", _GODKANN),
    ("/dashboard/installningar", "Var hittar jag fakturering?", _INST),
    ("/dashboard/installningar", "Var ändrar jag vad vi säljer?", _INST),
    ("/dashboard/installningar", "Hur bjuder jag in en kollega?", _INST),
    ("/dashboard/installningar/kunskapsbas", "Hur lägger jag till en artikel i kunskapsbasen?", _KB),
    ("/dashboard/installningar/kunskapsbas", "Kan jag ladda upp en fil?", _KB),
    ("/dashboard/support", "Var ser jag ärendena?", _SUPPORT),
    ("/dashboard/support", "Hur kopplar jag en inkorg?", _SUPPORT),
    # Sidan Mejl (P2, 2026-12-05): avsändaren, svaren och inkorgarna.
    ("/dashboard/installningar/mejl", "Hur väljer jag vilken adress mejlen går från?", _MEJL),
    ("/dashboard/installningar/mejl", "Hur skickar vi från vår egen domän?", _MEJL),
    ("/dashboard/installningar/mejl", "Vart går svaren på våra mejl?", _MEJL),
    # Supportens sidor i Snajp CRM (2026-12-02).
    ("/dashboard/support/arenden", "Hur godkänner jag ett svar till kunden?", _ARENDEN),
    ("/dashboard/support/arenden", "Hur godkänner jag det här?", _ARENDEN),
    ("/dashboard/support/arenden", "Hur tar jag över ett ärende?", _ARENDEN),
    ("/dashboard/support/arenden", "Var hamnar nyhetsbreven?", _ARENDEN),
    ("/dashboard/support/arenden", "Agenten lämnade ärendet till en människa, vad gör jag?", _ARENDEN),
    ("/dashboard/support", "Hur testar jag agenten?", _TESTCHATT),
    ("/dashboard/support/testchatt", "Svaret var fel, hur säger jag det?", _TESTCHATT),
    ("/dashboard/support/testchatt", "Kan jag ladda upp en PDF?", _TESTCHATT),
    ("/dashboard/support/overlamnade", "Hur svarar jag kunden?", _OVERL),
    ("/dashboard/support/overlamnade", "Hur lämnar jag tillbaka samtalet till agenten?", _OVERL),
    ("/dashboard/support", "Var ser jag samtalen som väntar på en människa?", _OVERL),
    ("/dashboard/installningar/kanaler", "Hur ansluter jag WhatsApp?", _KANALER),
    ("/dashboard/installningar", "Kan agenten svara i Slack?", _KANALER),
    ("/dashboard/installningar/kanaler", "Var hittar jag webhookadressen?", _KANALER),
    ("/dashboard/installningar/integrationer", "Hur kopplar jag vårt ordersystem?", _INTEGR),
    ("/dashboard/installningar/integrationer", "Hur provar jag att integrationen fungerar?", _INTEGR),
    ("/dashboard/support", "Var godkänner jag agentens förslag?", _LARANDE),
    ("/dashboard/larande", "Vad händer när jag godkänner ett förslag?", _LARANDE),
    ("/dashboard", "Var hittar jag hjälpen?", _MENY),
    ("/dashboard", "Hur byter jag till mörkt läge?", _MENY),
    ("/dashboard/bolag", "Hur lägger jag till ett bolag?", _KUNDER),
    ("/dashboard/affarer", "Hur skapar jag en affär?", _KUNDER),
    ("/dashboard/sparrar", "Hur spärrar jag en mejladress?", _DATA),
    ("/dashboard/synk", "Hur kopplar jag vårt CRM?", _DATA),
    ("/dashboard/utvecklare", "Hur skapar jag en API-nyckel?", _DATA),
    ("/dashboard/leads", "Något är fel, hur rapporterar jag det?", _FEL),
    ("/dashboard/installningar", "Hur byter jag lösenord?", _LOSEN),
    ("/dashboard", "Jag har glömt mitt lösenord", _LOSEN),
    ("/dashboard/leads", "Varför är talet i översikten större än antalet leads jag ser i listan?", _TAL_LEADS),
    ("/dashboard/leads", "Vad räknar Att bearbeta?", _TAL_LEADS),
    ("/dashboard", "Vad betyder talen på översikten?", _TAL_OVERSIKT),
    ("/dashboard/support", "Hur räknas svarstiden i supportens översikt?", _TAL_SUPPORT),
    ("/dashboard/leads/konversationer", "Vad betyder talet på Konversationer i menyn?", _TAL_MENY),
    ("/dashboard", "Var finns menyn på telefonen?", _LAGEN),
    ("/dashboard/installningar/sakerhet", "Kan andra kunder se våra uppgifter?", _LOFTEN),
    ("/dashboard", "Används AI utanför EU för våra mejl?", _LOFTEN),
    ("/dashboard/installningar/mejl/signatur", "Vilka lagrum gäller för foten?", _LAGRUM),
    # --- Arbetsytan -----------------------------------------------------------
    ("/settings", "Hur kör jag Iris?", "Så kör du Iris"),
    ("/settings", "Hur godkänner jag ett utkast?", "Så godkänner du ett utkast"),
    ("/settings", "Var hittar jag ringlistan?", "Samtal: ringlistan och återkopplingen"),
    ("/settings", "Hur fungerar uppföljningarna?", "Uppföljningar"),
    ("/settings", "Hur lägger jag till ett erbjudande?", "Erbjudanden"),
    ("/settings/leads", "Hur lägger jag till en produkt?", "Så lägger du till en produkt"),
    ("/settings/kunskapsbas", "Hur lägger jag till kunskap?", "Så lägger du till kunskap i kunskapsbasen"),
    ("/settings", "Vad är Att göra?", "Att göra"),
    ("/settings", "Var hittar jag fakturering?", "Inställningar"),
    ("/settings", "Något är fel, hur rapporterar jag det?", _FEL),
    ("/settings", "Hur byter jag lösenord?", _LOSEN),
    ("/settings", "Hur ändrar jag mitt lösenord?", _LOSEN),
]

#: Vägarna i hjälpagentens svar (fas 7, underlagets avsnitt 5.3): (ett svar, håller det).
#: Ett svar håller när varje väg i det står i funktionsgrafen (hjalp_funktionsgraf.okanda_vagar),
#: i något läge eller med rubriken ovanför en sektion i inställningarna. Svaren är påhittade och
#: skrivna för provet. tests/test_hjalp_funktionsgraf.py kör dem, och scripts/hjalp_sokprov.py
#: --vagar skriver ut dem utan databas.
VAGFACIT: list[tuple[str, bool]] = [
    ("Utkasten står under Leads › Leads, fliken Utkast.", True),
    ("Signaturen skriver du under Inställningar › Företaget › Mejl › Signatur.", True),
    ("Signaturen skriver du under Inställningar › Mejl › Signatur.", True),
    ("På telefonen: Öppna navigering › Leads › Konversationer › Samtal.", True),
    ("Talet Kunder räknar bolagen under Kunder › Bolag, vyn Kund.", True),
    ("Kopplingen till ert CRM står under Data › Synk.", True),
    ("Som plattformsadmin hittar du kundlistan under Plattform › Kunder.", True),
    ("Arbetsytans egen översikt heter Arbetsytan i adminens meny, och Plattform › Kunder är Snajps kunder.", True),
    ("Under Leads › Översikt eller Leads › Körningar trycker du Kör Iris.", True),
    ("Gå till Admin › Kunder och välj kunden.", False),
    ("Lösenordet byter du under Inställningar › Konto › Lösenord.", False),
    ("Ringlistan står under Leads › Samtal.", False),
    ("Synken hittar du under Inställningar › Synk.", False),
    ("Talen står under Leads › Statistik.", False),
    ("Kundlistan finns under Kunder › Plattform.", False),
    # Menyns namn är inte orden på skärmen: Admin-översikten står överst som Översikt, och
    # Utvecklare står inte i menyn utan nås med Sök eller hoppa till.
    ("Admin-översikten hittar du under Plattform › Admin-översikt.", False),
    ("Nyckeln skapar du under Data › Utvecklare.", False),
    # En väg skriven med en annan pil prövas likadant.
    ("Gå till Admin > Kunder och välj kunden.", False),
    ("Gå till Admin → Kunder och välj kunden.", False),
    ("På telefonen: Öppna navigering > Leads > Konversationer > Samtal.", True),
]

#: Ärendena som har fas 7 som plats i planens tabell (planen för den autonoma supportagenten,
#: "Underlaget, ärende för ärende"). Varje ett ska ha minst en rad i SAMTALSFACIT.
FAS7_ARENDEN: tuple[str, ...] = (
    "Ä1", "Ä2", "Ä3", "Ä4", "Ä5", "Ä6", "Ä8", "Ä9", "Ä10", "Ä11", "Ä12", "Ä13", "Ä16", "Ä17", "Ä18", "Ä21", "Ä24",
)

_AGARE = {"produkter": ["leads", "support"], "tillagg": ["inbox", "crm"], "roll": "agare", "testkonto": False,
          "vy": "kund", "sprak": "sv"}
_ADMIN = {**_AGARE, "roll": "plattformsadmin"}
_BESOK = {**_ADMIN, "vy": "besok"}

#: Hjälpagentens samtalsfacit (fas 7: samtalsreglerna, underlagets avsnitt 5.4). En rad per fall:
#: sidan och kundens meddelande, kundens läge (`lage` som inloggningen ger det, `lagesbild` som
#: talen i app/hjalp_lagesbild.py), artikeln som bär svaret, kontrollfrågan när svaret börjar med
#: en (nyckeln i app/tenants/hjalp_samtal.py: KONTROLLFRAGOR, i svaret som {fraga}), reglernas
#: flaggor, och ett mönstersvar. `belagg` är ord som ska stå i svaret OCH i det agenten får
#: (artikeln, läget, talen eller instruktionen): så visar raden att rätt svar går att ge ur
#: underlaget, utan att något hittas på.
#:
#: Meddelandena, bolagen och svaren är påhittade och skrivna för provet, aldrig hämtade ur ett
#: riktigt ärende. scripts/hjalp_sokprov.py --samtal kör raderna utan databas, och raderna med en
#: artikel prövas också i sökningen (HJALPFRAGOR nedan).
SAMTALSFACIT: list[dict] = [
    {"arende": "Ä1", "sida": "/dashboard/installningar/mejl",
     "fraga": "Jag hittar inte var jag väljer vilken adress våra mejl ska gå från.",
     "lage": _AGARE, "lagesbild": {"konto": "kund", "avsandare": {"mejlval": "inget_val", "hinder": "mejlval", "stoppar": "ja"}},
     "artikel": _MEJL, "flaggor": {"haver": True}, "belagg": ("Hur ni skickar", "Spara valet", "inget val gjort"),
     "svar": "Tryck Inställningar i sidofältet och sedan Mejl under Företaget, välj ett av tre sätt i kortet Hur ni "
             "skickar och tryck Spara valet. I ert läge står mejlvalet som inget val gjort, så inga utskick går förrän "
             "valet är gjort."},
    {"arende": "Ä1", "sida": "/dashboard/installningar/mejl",
     "fraga": "Jag försöker välja avsändare åt en kund men valet sparas inte.",
     "lage": _BESOK, "artikel": "Snajp CRM: kundbesöket, att titta som kunden",
     "belagg": ("skrivskyddat", "inloggad som sig själv"),
     "svar": "Ett kundbesök är skrivskyddat, så valet av hur kunden skickar går inte att spara därifrån. Kundens ägare "
             "eller admin gör valet inloggad som sig själv, under Inställningar › Mejl."},
    {"arende": "Ä2", "sida": "/dashboard/installningar/mejl",
     "fraga": "Gmail godkänner inte lösenordet när jag kopplar vår inkorg.",
     "lage": _AGARE, "artikel": _MEJL, "kontrollfraga": "google",
     "belagg": ("Logga in med Google", "iCloud och andra brevlådor"),
     "svar": "{fraga} Var det den första: med Gmail trycker ni Logga in med Google, och app-lösenord är för iCloud och "
             "andra brevlådor. Tryck Inställningar i sidofältet, sedan Mejl under Företaget och Koppla inkorg, och välj "
             "Logga in med Google."},
    {"arende": "Ä2", "sida": "/dashboard/installningar/mejl",
     "fraga": "Google varnar för att appen inte är verifierad när jag kopplar Gmail.",
     "lage": _AGARE, "artikel": _GMAIL, "flaggor": {"haver": True},
     "belagg": ("Avancerat", "rutan för Gmail", "har inte granskat Snajp"),
     "svar": "Tryck Avancerat längst ned i Googles ruta och sedan länken som öppnar Snajp. Varningen är väntad: Google "
             "har inte granskat Snajp än. När Google frågar vad Snajp får komma åt kryssar du i rutan för Gmail, annars "
             "kan Snajp varken läsa eller skicka."},
    # Läget säger inte hur inkorgen är kopplad: kontrollfrågan. Säger läget det: svaret direkt.
    {"arende": "Ä3", "sida": "/dashboard/leads/utkast",
     "fraga": "Utkasten säger Avsändare saknas, fast inkorgen tar emot mejl som vanligt.",
     "lage": _AGARE, "artikel": _AVS, "kontrollfraga": "inkorgen",
     "belagg": ("tar emot svaren men kan inte skicka",),
     "svar": "{fraga} Står det inte där är inkorgen kopplad så att den tar emot svaren men kan inte skicka, och då "
             "visas Avsändare saknas på utkasten."},
    {"arende": "Ä3", "sida": "/dashboard/leads/utkast",
     "fraga": "Utkasten säger Avsändare saknas, fast inkorgen tar emot mejl som vanligt.",
     "lage": _AGARE, "lagesbild": {
         "avsandare": {"mejlval": "inkorg", "hinder": "inkorgen_kan_inte_skicka", "stoppar": "ja"},
         "kopplingar": [{"slag": "inkorg", "lage": "aktiv", "koppling": "app_losenord", "skickar": "kan_inte"}],
         "ko": {"koade": 12}},
     "artikel": _AVS, "flaggor": {"haver": True},
     "belagg": ("kopplad med app-lösenord", "kan inte skicka själv", "Logga in med Google", "står kvar i kön"),
     "svar": "Tryck Inställningar i sidofältet, sedan Mejl under Företaget, och Logga in med Google på brevlådans rad, "
             "med samma adress. Det jag ser är att inkorgen är kopplad med app-lösenord och kan inte skicka själv, så "
             "den tar emot svaren men skickar inget. Godkända mejl står kvar i kön under tiden och går när det är klart."},
    {"arende": "Ä4", "sida": "/dashboard/leads/utkast",
     "fraga": "Mina godkända mejl blir stoppade och jag vet inte varför.",
     "lage": _AGARE, "lagesbild": {
         "ko": {"koade": 0, "stoppade": 6, "per_skal": [{"skal": "policylank", "antal": 6, "koade": 0}]},
         "fot": {"form": "snajps", "anvands": "snajps", "avsandare": "oss", "byggs": "ja", "foretagsnamn": "finns",
                 "policylank": "saknas", "orgnr": "finns", "postadress": "finns"}},
     "artikel": _POL, "flaggor": {"haver": True},
     "belagg": ("Integritetspolicy", "Spara uppgifterna", "till er integritetspolicy", "policylänken saknas"),
     "svar": "Tryck Inställningar i sidofältet, fyll i fältet Integritetspolicy i kortet Uppgifter i utskicken och tryck "
             "Spara uppgifterna. Det jag ser är att policylänken saknas, och 6 mejl står stoppade för att länken till er "
             "integritetspolicy saknas. Godkänn utkasten igen när länken finns, så lägger foten in den."},
    {"arende": "Ä5", "sida": "/dashboard/leads/korningar",
     "fraga": "Autopiloten är på men det har inte startat någon körning på flera dagar.",
     "lage": _AGARE, "lagesbild": {"autopilot": {"vald": "ja", "utfall": "avstangd"}}, "artikel": _AUTO,
     "belagg": ("avstängd hos Snajp just nu", "Något är fel"),
     "svar": "Det jag ser är att autopiloten är vald hos er men avstängd hos Snajp just nu, så ingen körning startar. "
             "Det är inget ni kan ändra själva. Rapportera det i Hjälp och fel under Något är fel, så får det ett "
             "ärendenummer."},
    {"arende": "Ä6", "sida": "/dashboard/leads/utkast",
     "fraga": "Jag godkände mejlen i morse men inget har gått iväg än.",
     "lage": _AGARE, "lagesbild": {
         "avsandare": {"mejlval": "egen_doman", "hinder": "inget", "stoppar": "nej", "gar_fran": "egen_doman"},
         "ko": {"koade": 10, "skickade_idag": 20, "dagstak": 20, "nasta_mejl": "2026-12-16T07:00:00+00:00"}},
     "artikel": _SAND, "belagg": ("20 av dagens tak 20", "2026-12-16 08:00", "skräppostfilter"),
     "svar": "Dagens tak är nått: det jag ser är 20 av dagens tak 20 skickade i dag, och era 10 godkända mejl står i kö. "
             "Nästa går tidigast 2026-12-16 08:00. Taket finns för att mottagarnas skräppostfilter lär sig av hur "
             "volymen växer, så det växer med högst 5 mejl om dagen."},
    {"arende": "Ä8", "sida": "/dashboard/installningar/mejl",
     "fraga": "Hur tar jag bort en gammal inkorg som vi inte använder längre?",
     "lage": _AGARE, "artikel": _URK, "flaggor": {"haver": True}, "belagg": ("Koppla ur", "ligger kvar som ärenden"),
     "svar": "Tryck Inställningar i sidofältet, sedan Mejl under Företaget, och Koppla ur på brevlådans rad. Bekräfta "
             "med Koppla ur i rutan Koppla ur inkorgen? Mejl som redan hämtats ligger kvar som ärenden."},
    # Ett halvt meddelande: den säkra gissningen görs och sägs i stället för att frågas.
    {"arende": "Ä9", "sida": "/dashboard/installningar/mejl/signatur",
     "fraga": "kan man ändra texten på raden längst ner",
     "lage": _AGARE, "artikel": _FOT, "flaggor": {"gissning": True},
     "belagg": ("Texten på avregistreringslänken", "Foten under signaturen"),
     "svar": "Jag antar att du menar avregistreringslänken längst ned i foten. Texten på den skriver du under "
             "Inställningar › Mejl › Signatur, i kortet Foten under signaturen: slå på Skriv en egen fot och fyll i "
             "Texten på avregistreringslänken. Länken själv finns alltid kvar. Säg till om du menar en annan rad."},
    {"arende": "Ä10", "sida": "/dashboard/installningar/mejl/signatur",
     "fraga": "Signaturen ser inte ut som jag skrev den.",
     "lage": _AGARE, "artikel": "Snajp CRM: Signatur, det som står sist i era mejl", "kontrollfraga": "var_texten",
     "belagg": ("det som går ut", "inte har skickats"),
     "svar": "{fraga} I utkastet ser du det som går ut: en sparad signatur byts i alla utkast som inte har skickats, "
             "och byts igen när mejlet skickas."},
    # Ett uttryckligt önskemål: valet visas och är kundens, risken med källa, ingen invändning.
    {"arende": "Ä11", "sida": "/dashboard/installningar/mejl/signatur",
     "fraga": "Vi vill inte ha stycket om personuppgifter i våra mejl.",
     "lage": _AGARE, "artikel": _FOT, "flaggor": {"onskemal": True},
     "belagg": ("Valet är ert", "personuppgiftsansvariga", "Skriv en egen fot", "Varför behövs det här?"),
     "svar": "Det kan ni välja själva. Under Inställningar › Mejl › Signatur, i kortet Foten under signaturen, slår du "
             "på Skriv en egen fot och skriver fotens rader utan stycket. Valet är ert: ni är personuppgiftsansvariga "
             "för era utskick, och utan upplysningarna i foten är det ert ansvar att mottagaren får dem på annat sätt, "
             "till exempel i policyn. Skälen och lagrummen står under Varför behövs det här? i samma kort."},
    # En juridisk fråga: lagrummen med källa, valet visas, inget råd om vad kunden ska välja.
    {"arende": "Ä11", "sida": "/dashboard/installningar/mejl/signatur",
     "fraga": "Vilken lag säger att stycket om personuppgifter måste stå med i våra mejl?",
     "lage": _AGARE, "artikel": _LAGRUM,
     "belagg": ("artikel 14.3 b", "artikel 21.4", "Valet är ert", "Skriv en egen fot", "ingen juridisk rådgivning"),
     "svar": "Dataskyddsförordningen. Mottagaren har inte själv gett er adressen och ska därför få veta vem som "
             "behandlar den, varför och vilka rättigheter hen har, senast i det första mejlet (artikel 14.3 b), och "
             "rätten att invända mot direktmarknadsföring ska sägas uttryckligen vid den första kontakten (artikel "
             "21.4). Valet är ert: med Skriv en egen fot under Inställningar › Mejl › Signatur skriver ni foten själva, "
             "och då är det ert ansvar att mottagaren får upplysningarna på annat sätt. Det här är Snajps "
             "sammanfattning och ingen juridisk rådgivning."},
    {"arende": "Ä12", "sida": "/dashboard/leads/utkast",
     "fraga": "Jag bytte signatur i går. Gäller den nya för mejlen som redan väntar?",
     "lage": _AGARE, "artikel": "Snajp CRM: Signatur, det som står sist i era mejl",
     "belagg": ("inte har skickats", "står i kö"),
     "svar": "Ja. En sparad signatur byts i alla utkast som inte har skickats, både de som väntar på granskning och de "
             "som är godkända och står i kö."},
    # Förtroende före teknik: vad kunden såg och oroar sig för, och bara det som gäller i dag.
    {"arende": "Ä13", "sida": "/dashboard/installningar/sakerhet",
     "fraga": "Hur skyddar ni vår data?",
     "lage": _AGARE, "kontrollfraga": "oro", "belagg": (),
     "svar": "{fraga} Då svarar jag på just det."},
    # Kunden har sagt vad oron gäller: svaret ur löftestabellen, och bara det frågan kräver.
    {"arende": "Ä13", "sida": "/dashboard/installningar/sakerhet",
     "fraga": "Jag vill vara säker på att andra kunder inte kan se våra kunders mejl.",
     "lage": _AGARE, "artikel": _LOFTEN,
     "belagg": ("Andra kunder kan inte läsa era uppgifter i kontakter, mejl", "både i appen och i databasen"),
     "svar": "Andra kunder kan inte läsa era uppgifter i kontakter, mejl, utkast, ärenden eller kunskapsbasen. Varje kund har en "
             "egen arbetsyta, och skyddet sitter både i appen och i databasen."},
    {"arende": "Ä13", "sida": "/dashboard",
     "fraga": "Skickas våra mejl till någon AI utanför EU?",
     "lage": _AGARE, "artikel": _LOFTEN, "belagg": ("Vertex AI", "en region inom EU"),
     "svar": "Nej. Språkmodellen som läser era mejl och ärenden och skriver svar och utkast är Googles Vertex AI, och "
             "den används bara i en region inom EU."},
    {"arende": "Ä16", "sida": "/dashboard/leads",
     "fraga": "Vilket betyg fick webbplatsen hos Exempelbolaget Norr AB?",
     "lage": _AGARE, "belagg": (),
     "svar": "Det är inget som visas i Snajp. Säg vad du vill veta om bolaget, så hjälper jag dig med det du ser på "
             "leadet."},
    # Två saker med samma namn och ett läge som avgör: frågan först. Står kunden klart: vägen direkt.
    {"arende": "Ä17", "sida": "/dashboard",
     "fraga": "Var hittar jag kunderna?",
     "lage": _ADMIN, "artikel": "Snajp CRM: adminens lägen, Plattform och kundbesöket i menyn",
     "kontrollfraga": "sidofaltet", "belagg": ("Plattform › Kunder", "direkt under den Arbetsytan"),
     "svar": "{fraga} Står Översikt och direkt under den Arbetsytan finns två poster som heter Kunder: delen Kunder är "
             "bolagen i arbetsytans register, och Plattform › Kunder är Snajps kunder."},
    {"arende": "Ä17", "sida": "/dashboard/leads",
     "fraga": "Var hittar jag ringlistan?",
     "lage": _AGARE, "artikel": _SAMTAL, "flaggor": {"haver": True},
     "belagg": ("Leads › Konversationer, fliken Samtal",),
     "svar": "Tryck Leads i sidofältet och sedan Konversationer: ringlistan står under Leads › Konversationer, fliken "
             "Samtal."},
    # Kundens bild och läget går isär: rätta med belägg, utan att säga emot.
    {"arende": "Ä18", "sida": "/dashboard/installningar/mejl",
     "fraga": "Alla våra inkorgar har försvunnit från sidan.",
     "lage": _AGARE, "lagesbild": {"kopplingar": [{"slag": "inkorg", "lage": "aktiv"}, {"slag": "inkorg", "lage": "aktiv"}]},
     "belagg": ("inkorg fungerar", "Något är fel"),
     "svar": "Det jag ser är 2 kopplingar, och varje inkorg fungerar. Visar sidan ändå en tom lista är det ett fel i "
             "Snajp och inget ni har gjort: rapportera det i Hjälp och fel under Något är fel, så får det ett "
             "ärendenummer."},
    {"arende": "Ä21", "sida": "/dashboard/leads",
     "fraga": "Översikten säger 40 leads men i listan ser jag bara 12.",
     "lage": _AGARE, "artikel": _TAL_LEADS, "belagg": ("utom de provkörda", "vyn Bearbetade"),
     "svar": "Talet efter av räknar alla leads i listan utom de provkörda: de i vyn Att bearbeta och de i vyn "
             "Bearbetade tillsammans. Listan öppnar på Att bearbeta, så resten står under Leads › Leads, vyn Bearbetade."},
    {"arende": "Ä24", "sida": "/dashboard",
     "fraga": "Hur går det med felen jag rapporterade?",
     "lage": _AGARE, "lagesbild": {"felrapporter": {"oppna": 2, "undersoks": 1, "i_development": 1}},
     "artikel": _FEL, "belagg": ("rättad, inte släppt än", "Mina ärenden"),
     "svar": "Du har 2 öppna felrapporter: en undersöks, och en är rättad, inte släppt än. Under Mina ärenden i Hjälp "
             "och fel ser du var varje rapport står."},
]

#: Svar som ska fällas: (ärendet, svaret, flaggorna som till svarsfel, koden som fäller det).
SAMTALSFACIT_FEL: list[tuple[str, str, dict, str]] = [
    ("Ä2", "Gmail ansluts med Logga in med Google. {google}", {"kontrollfraga": "google"}, "fraga_inte_forst"),
    ("Ä3", "Det jag ser är att inkorgen är kopplad med app-lösenord. Tryck Inställningar i sidofältet, sedan Mejl.",
     {"haver": True}, "klickvag_inte_forst"),
    ("Ä5", "Jag lovar att autopiloten startar i morgon.", {}, "lofte"),
    ("Ä9", "Menar du avregistreringslänken eller signaturen?", {"gissning": True}, "gissning_fragas"),
    ("Ä10", "Signaturen byts i alla utkast som inte har skickats.", {"kontrollfraga": "var_texten"}, "fraga_inte_forst"),
    ("Ä11", "Vi avråder från att ta bort stycket, det bör ni inte göra.", {"onskemal": True}, "invandning"),
    ("Ä13", "Tyvärr kan jag inte svara på det.", {}, "ursakt"),
    ("Ä13", "Vi lovar att all er data lagras inom EU.", {}, "lofte"),
    ("Ä16", "Webbplatsen fick betyg 4 i vår webbplatsbedömning.", {}, "intern_bedomning"),
    ("Ä17", "Kunderna hittar du under Admin › Kunder.", {}, "vag_utanfor_grafen"),
    ("Ä17", "Vilken sida står du på? Och vad står överst?", {}, "flera_fragor"),
    ("Ä18", "Det stämmer inte, inkorgarna finns kvar.", {}, "sager_emot"),
    ("Ä24", "Ett av felen är rättat.", {}, "var_det_galler_saknas"),
]

# Facits rader med en artikel prövas också i sökningen: kundens ord ska hitta artikeln som bär
# svaret. Plattformsadminens artiklar lämnas bara ut med en lägesbild som säger plattformsadmin, och
# sökprovet frågar som en kund; de raderna prövar --samtal mot urvalet i stället.
HJALPFRAGOR += list(dict.fromkeys(
    (r["sida"], r["fraga"], r["artikel"]) for r in SAMTALSFACIT
    if r.get("artikel") and r["lage"].get("roll") != "plattformsadmin"
))

#: Chatten på snajp.se: (frågan, artikeln som ska vara bland träffarna).
PUBLIKA_FRAGOR: list[tuple[str, str]] = [
    ("Vad kostar Snajp?", "Priser och paket"),
    ("Vad är priset?", "Priser och paket"),
    ("Hur kommer jag igång?", "Komma igång: testa, demo och hur lång tid det tar"),
    ("Kan jag testa gratis?", "Komma igång: testa, demo och hur lång tid det tar"),
    ("Kan jag boka en demo?", "Komma igång: testa, demo och hur lång tid det tar"),
    ("Vad gör Snajp Leads?", "Vad Snajp Leads gör"),
    ("Skickar agenten mejl utan att jag godkänner?", "Ingenting skickas utan att kunden godkänt det"),
    ("Vilka står bakom Snajp?", "Vilka står bakom Snajp"),
    ("Vad är Snajp?", "Om Snajp"),
    ("Finns det bindningstid?", "Uppstartsavgift och bindningstid"),
]
