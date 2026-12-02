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
sidan avgör gränssnittet och därmed vilka artiklar agenten får se.
"""

from __future__ import annotations

_KOR = "Snajp CRM: så kör du Iris"
_GODKANN = "Snajp CRM: så godkänner du ett utkast"
_KONV = "Snajp CRM: Konversationer, svar från leads"
_UPPF = "Snajp CRM: Uppföljningar"
_SAMTAL = "Snajp CRM: Samtal, återkopplingen och ringlistan"
_LISTOR = "Snajp CRM: Listor, beställ, importera och er kundlista"
_KAMP = "Snajp CRM: Kampanjer och erbjudanden"
_KORN = "Snajp CRM: Körningar och autopiloten"
_IRISINST = "Snajp CRM: Iris inställningar, målgrupp, produkter och automation"
_INST = "Snajp CRM: Inställningar"
_KB = "Snajp CRM: så lägger du till kunskap i kunskapsbasen"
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
_FEL = "Rapportera ett fel i Snajp, och vad som händer sedan"
_LOSEN = "Byta eller återställa lösenordet"

#: (sidan kunden står på, frågan, artikeln som ska vara bland träffarna).
HJALPFRAGOR: list[tuple[str, str, str]] = [
    # --- Snajp CRM -----------------------------------------------------------
    ("/crm/iris", "Hur kör jag Iris?", _KOR),
    ("/crm/iris", "Hur startar jag en körning?", _KOR),
    ("/crm/iris", "Hur får jag nya leads?", _KOR),
    ("/crm/iris/korningar", "Kan jag pausa en körning?", _KOR),
    ("/crm/iris/korningar", "Hur avbryter jag körningen?", _KOR),
    ("/crm/iris/korningar", "Varför fick jag färre leads än jag beställde?", _KOR),
    ("/crm/iris/utkast", "Hur godkänner jag ett utkast?", _GODKANN),
    ("/crm/iris/utkast", "Hur godkänner jag det här?", _GODKANN),
    ("/crm/iris/utkast", "När skickas mejlen?", _GODKANN),
    ("/crm/iris/utkast", "Kan jag ändra texten i mejlet innan det skickas?", _GODKANN),
    ("/crm/iris/utkast", "Hur skickar jag ett provmejl till mig själv?", _GODKANN),
    ("/crm/iris/konversationer", "Ett bolag har svarat, vad gör jag?", _KONV),
    ("/crm/iris/konversationer", "Var ser jag svaren från mina leads?", _KONV),
    ("/crm/iris/uppfoljningar", "Hur fungerar uppföljningarna?", _UPPF),
    ("/crm/iris/uppfoljningar", "Skickas uppföljningar automatiskt?", _UPPF),
    ("/crm/iris/samtal", "Var hittar jag ringlistan?", _SAMTAL),
    ("/crm/iris/samtal", "Vad händer när jag väljer Ej svar?", _SAMTAL),
    ("/crm/iris/samtal", "Hur registrerar jag ett samtal?", _SAMTAL),
    ("/crm/iris/listor", "Hur importerar jag en lista?", _LISTOR),
    ("/crm/iris/listor", "Hur laddar jag upp våra befintliga kunder?", _LISTOR),
    ("/crm/iris/listor", "Hur beställer jag en lista med bolag?", _LISTOR),
    ("/crm/iris/kampanjer", "Hur skapar jag en kampanj?", _KAMP),
    ("/crm/iris/kampanjer", "Hur lägger jag till ett erbjudande?", _KAMP),
    ("/crm/iris/korningar", "Hur slår jag på autopiloten?", _KORN),
    ("/crm/iris/korningar", "Vad betyder tratten?", _KORN),
    ("/crm/iris", "Var ändrar jag målgruppen?", _IRISINST),
    ("/crm/installningar/iris", "Hur lägger jag till en produkt?", _IRISINST),
    ("/crm/installningar/iris", "Hur ändrar jag signaturen i mejlen?", _IRISINST),
    ("/crm/iris", "Kan Iris skicka mejl utan att jag godkänner?", _GODKANN),
    ("/crm/installningar", "Var hittar jag fakturering?", _INST),
    ("/crm/installningar", "Var ändrar jag vad vi säljer?", _INST),
    ("/crm/installningar", "Hur bjuder jag in en kollega?", _INST),
    ("/crm/installningar/kunskapsbas", "Hur lägger jag till en artikel i kunskapsbasen?", _KB),
    ("/crm/installningar/kunskapsbas", "Kan jag ladda upp en fil?", _KB),
    ("/crm/kundtjanst", "Var ser jag ärendena?", _SUPPORT),
    ("/crm/kundtjanst", "Hur kopplar jag en inkorg?", _SUPPORT),
    # Supportens sidor i Snajp CRM (2026-12-02).
    ("/crm/kundtjanst/arenden", "Hur godkänner jag ett svar till kunden?", _ARENDEN),
    ("/crm/kundtjanst/arenden", "Hur godkänner jag det här?", _ARENDEN),
    ("/crm/kundtjanst/arenden", "Hur tar jag över ett ärende?", _ARENDEN),
    ("/crm/kundtjanst/arenden", "Var hamnar nyhetsbreven?", _ARENDEN),
    ("/crm/kundtjanst/arenden", "Agenten lämnade ärendet till en människa, vad gör jag?", _ARENDEN),
    ("/crm/kundtjanst", "Hur testar jag agenten?", _TESTCHATT),
    ("/crm/kundtjanst/testchatt", "Svaret var fel, hur säger jag det?", _TESTCHATT),
    ("/crm/kundtjanst/testchatt", "Kan jag ladda upp en PDF?", _TESTCHATT),
    ("/crm/kundtjanst/overlamnade", "Hur svarar jag kunden?", _OVERL),
    ("/crm/kundtjanst/overlamnade", "Hur lämnar jag tillbaka samtalet till agenten?", _OVERL),
    ("/crm/kundtjanst", "Var ser jag samtalen som väntar på en människa?", _OVERL),
    ("/crm/installningar/kanaler", "Hur ansluter jag WhatsApp?", _KANALER),
    ("/crm/installningar", "Kan agenten svara i Slack?", _KANALER),
    ("/crm/installningar/kanaler", "Var hittar jag webhookadressen?", _KANALER),
    ("/crm/installningar/integrationer", "Hur kopplar jag vårt ordersystem?", _INTEGR),
    ("/crm/installningar/integrationer", "Hur provar jag att integrationen fungerar?", _INTEGR),
    ("/crm/kundtjanst", "Var godkänner jag agentens förslag?", _LARANDE),
    ("/crm/larande", "Vad händer när jag godkänner ett förslag?", _LARANDE),
    ("/crm", "Var hittar jag hjälpen?", _MENY),
    ("/crm", "Hur byter jag till mörkt läge?", _MENY),
    ("/crm/bolag", "Hur lägger jag till ett bolag?", _KUNDER),
    ("/crm/affarer", "Hur skapar jag en affär?", _KUNDER),
    ("/crm/sparrar", "Hur spärrar jag en mejladress?", _DATA),
    ("/crm/synk", "Hur kopplar jag vårt CRM?", _DATA),
    ("/crm/utvecklare", "Hur skapar jag en API-nyckel?", _DATA),
    ("/crm/iris", "Något är fel, hur rapporterar jag det?", _FEL),
    ("/crm/installningar", "Hur byter jag lösenord?", _LOSEN),
    ("/crm", "Jag har glömt mitt lösenord", _LOSEN),
    # --- Arbetsytan -----------------------------------------------------------
    ("/dashboard/leads", "Hur kör jag Iris?", "Så kör du Iris"),
    ("/dashboard/leads", "Hur godkänner jag ett utkast?", "Så godkänner du ett utkast"),
    ("/dashboard/leads", "Var hittar jag ringlistan?", "Samtal: ringlistan och återkopplingen"),
    ("/dashboard/leads", "Hur fungerar uppföljningarna?", "Uppföljningar"),
    ("/dashboard/leads", "Hur lägger jag till ett erbjudande?", "Erbjudanden"),
    ("/settings/leads", "Hur lägger jag till en produkt?", "Så lägger du till en produkt"),
    ("/settings/kunskapsbas", "Hur lägger jag till kunskap?", "Så lägger du till kunskap i kunskapsbasen"),
    ("/dashboard/att-gora", "Vad är Att göra?", "Att göra"),
    ("/settings", "Var hittar jag fakturering?", "Inställningar"),
    ("/dashboard", "Något är fel, hur rapporterar jag det?", _FEL),
    ("/settings", "Hur byter jag lösenord?", _LOSEN),
    ("/dashboard", "Hur ändrar jag mitt lösenord?", _LOSEN),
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
