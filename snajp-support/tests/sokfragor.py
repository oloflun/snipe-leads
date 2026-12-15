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
