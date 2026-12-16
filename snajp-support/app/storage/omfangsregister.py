"""Läsningar av tabeller som bär ett lead som med flit INTE filtreras på
användarens omfång (planen P11 steg 3, granskningen M2, app/omfang.py).

Tabellerna tas fram ur migrationerna (prospekt, varje tabell med
`prospect_id` och det som obligatoriskt pekar på dem; se
tests/invariants/test_inv_sec_019.py:leadtabeller). Varje annan metod i
storage/postgres.py som läser någon av dem lägger till omfångets villkor (`_omfang_prospekt`, `_omfang_via_prospekt`,
`_omfang_via_trad`, `_omfang_korning`), och dess tvilling i storage/memory.py
filtrerar likadant. tests/invariants/test_inv_sec_019.py (INV-SEC-019) fäller
en ny läsning som varken filtrerar eller står här med sitt skäl, och en rad här
vars metod inte längre finns.

Skälen är av fyra slag: motorn och schemaläggaren behöver hela kunden
(dubblettskydd, takt, tak), en räkning utan rader (inga namn, inga id), en
skrivning vars id redan prövats mot omfånget i `api/deps.py`, och
plattformsadmins egna vyer. Listornas rader och Kampanjernas poster filtreras
sedan granskningen (fråga 3 struken).
"""

from __future__ import annotations

#: Tabeller som bär ett lead men med flit inte filtreras på insynen. Själva
#: tabellistan tas fram ur migrationerna i tests/invariants/test_inv_sec_019.py.
TABELLER_UTAN_INSYN: dict[str, str] = {
    "crm_bolag": "CRM-bolaget är kundens eget register, inte ett lead; kopplingen till leadet följs bara genom "
    "prospektläsningar som filtrerar (granskningen M1).",
}

OSKOPADE_LASNINGAR: dict[str, str] = {
    # Motorn och schemaläggaren: hela kunden, aldrig i en användares begäran.
    "list_due_send_queue": "Sändaren (schemaläggaren) skickar kundens förfallna poster.",
    "godkand_ko_ordning": "Sändarens ordning för kundens godkända poster.",
    "markera_autosvar": "Svarshanteringen märker ett inkommet autosvar; ingen begäran.",
    "boka_uppfoljning": "Uppföljningssvepet bokar sin plats i liggaren; ingen rad lämnar.",
    "autopilot_idag": "Autopiloten räknar dagens körningar för kunden.",
    "osanda_utkast": (
        "Signaturbytet (signatur.byt_i_utkast) gäller alla kundens osända utkast, vem som än sparade "
        "signaturen (Anton 2026-12-10); bara text, ingen rad lämnar till användaren."
    ),
    "boka_iris_korning": "Dagstaket bokar körningen mot kundens tak, som gäller alla användare.",
    "summa_iris_bestallt": "Dagstaket räknar kundens beställda leads; taket gäller alla användare.",
    "list_andra_korningars_bolag": "Dubblettskyddet: en körning får aldrig ta ett bolag en annan körning har, vems den än är.",
    "lista_upptagna_bolag": "Dubblettskyddet vid import: bara bolagsnycklar lämnar, aldrig rader.",
    "lista_kundlistans_bolag": "Sändspärren (upptagna.kund_enligt_listan): kundens uppladdade kundlista gäller alla "
    "användare, och bara bolagsnycklar lämnar.",
    "last_contact_with_company": "Utskicksspärren: senaste kontakt med bolaget, oavsett vem som skickade.",
    "efterkontroll_urval": "Efterkontrollens svep (P8) väljer bland kundens rader; schemaläggaren och körningens eget svep, ingen begäran.",
    "kund_har_mejlat": "Svarsmottagningen (P2) prövar om avsändaren är någon kunden mejlat; ett ja eller nej, ingen rad lämnar.",
    "create_prospect": "Dubblettgrinden läser alla prospekt; ett bolag utanför omfånget döljs av omfang.dubblett_utanfor.",
    # Räkningar utan rader.
    "efterkontroll_antal_sedan": "Efterkontrollens dygnstak (P8) räknar kundens kontroller; ett tal.",
    "count_sent_outreach": "Räknar dagens utskick mot kundens tak; ett tal.",
    "storsta_dagsvolym": "Utskickstaktens största dagsvolym; ett tal.",
    "leveransutfall": "Leveransens utfall i procent för kunden; tal.",
    "utskick_for_studs": "Inkorgssynken knyter en studs i kundens brevlåda till kundens utskick; ingen begäran.",
    "erbjudande_utfall": "Utfall per erbjudande; tal, inga bolag.",
    "struktur_utfall": "Utfall per mejlstruktur; tal, inga bolag.",
    "testarm_utfall": "Utfall per testarm; tal, inga bolag.",
    "autopilot_period": "Autopilotens andel godkända under perioden; tal.",
    "manuellt_uppfoljda": "Räknar manuella uppföljningar; tal.",
    "antal_godkanda_utkast": "Autopilotens förslag: antalet godkända utkast; ett tal.",
    "utskickskons_lage": "Köns läge för miljöns läsning och de proaktiva kontrollerna: antal per status, spärrarnas "
    "koder, antal försenade och senaste utskickets tid. Bakgrundsjobb, och inga bolag eller rader lämnar. "
    "Hjälpens lägesbild läser den bara för den som ser hela kunden (hjalp_lagesbild.bygg).",
    "weekly_analytics": "Veckostatistiken: antal per vecka, inga bolag.",
    "antal_skickade": "Antal skickade och svarade sedan ett datum; två tal.",
    # Skrivningar vars id prövats mot omfånget före vägen (api/deps.py:_prova_adressens_id).
    "ensure_outreach_thread": "Skapar eller hämtar tråden för ett prospekt som anroparen redan nått genom omfånget.",
    # update_prospect skriver genom _uppdatera_prospekt (spår D, P9), där frågan står.
    "_uppdatera_prospekt": "Skrivning på ett prospekt vars id prövats mot omfånget i vägen (update_prospect).",
    "radera_prospekt": "Raderingen är en företagshandling (ägare och admin) med hela kundens insyn.",
    "skapa_mote": "Skapar mötet för en tråd som anroparen redan nått genom omfånget; läsningen är krockkontrollen.",
    # Motorn: mötesbokningen, kalenderutskicken och researchen, aldrig en begärans lista.
    "list_motestider": "Mötets tider läses efter get_mote/aktivt_mote, som filtrerar; id:t kommer därifrån.",
    "koa_kalenderutskick": "Kalenderutskicken köas av mötesmotorn för ett möte den redan hämtat.",
    "list_kalenderutskick": "Kalenderutskickens sändare och mötesmotorn; ingen begärans lista.",
    "list_prospect_source_urls": "Researchen och /prospects/{id}/sources, där prospektets id prövats i vägen.",
    # Plattformsadmin och kundens förbrukning (räkningar, inga bolag).
    "get_agent_run": "Plattformsadmins insyn i en körning (/admin), aldrig en kunds begäran.",
    "list_agent_runs_all": "Plattformsadmins insyn och motorns sparade research; aldrig en kunds lista.",
    "list_tenants_with_stats": "Plattformsadmins kundlista; räkningar per kund.",
    "daily_support_usage": "Förbrukningen per dag; tal, inga bolag.",
    "sum_leads_tokens": "Dygnsbudgetens förbrukning; ett tal.",
    "sum_support_tokens": "Dygnsbudgetens förbrukning; ett tal.",
    "support_oversikt_underlag": "Supportöversiktens räkningar; tal, inga bolag.",
    "demolank_totalt": "Demolänkarnas totaler; tal, inga bolag.",
    "webblank_skript_hort": "Senaste gången webbplatsskriptet hördes av; en tidpunkt.",
    "list_lead_lists": "Listornas namn och antal rader; raderna själva filtreras i list_lead_list_items.",
    # Feedback finns bara på testkörningar (api/leads.py: feedbackvägen nekar riktiga körningar).
    "save_agent_feedback": "Feedback sparas bara på en testkörning som hamta_agent_run (filtrerad) redan gett.",
    "list_agent_feedback": "Feedback finns bara på testkörningar, som inte bär kundens leads.",
}

#: Egna SQL-frågor utanför lagringen (fil:funktion) mot tabellerna som bär ett
#: lead, som med flit inte filtreras (granskningen M1). Varje annan sådan
#: funktion filtrerar på omfånget (tidslinjen, kundlistan).
EGEN_SQL_UTAN_INSYN: dict[str, str] = {
    "app/crm/sparr.py:leadens_sparrade_nummer": "Spärrkontrollen: ett nummer som kunden spärrat gäller alla "
    "användare, och bara numren lämnar.",
    "app/tenants/konvertera.py:_verkstall_postgres": "Plattformsadmins konvertering av en hel kund; ingen användares begäran.",
}

#: Skrivningar (`update`, `delete`) på tabellerna som bär ett lead utan
#: omfångets villkor i frågan (granskningen M3). En massåtgärd med id i
#: kroppen hör aldrig hemma här: den bär villkoret själv (arkivera_prospekt,
#: markera_notiser_lasta). Det som står här skriver en rad vars id anroparen
#: fått genom en läsning som filtrerar, eller körs av motorn utan begäran.
OSKOPADE_SKRIVNINGAR: dict[str, str] = {
    # En rad vars id prövats i vägen (api/deps.py:_prova_adressens_id) eller
    # hämtats genom en filtrerad läsning i samma väg.
    "_uppdatera_prospekt": "update_prospect skriver genom den (spår D, P9); id:t prövas mot omfånget i vägen.",
    "byt_prospekt_ursprung": "/prospects/{prospect_id}/gor-till-lead: id:t prövas i vägen och get_prospect (filtrerad) läser före bytet.",
    "satt_ansvarig": "/prospects/{prospect_id}/ansvarig: id:t prövas i vägen, och handlingen är företagets.",
    "satt_prospekt_produkt": "Iris sätter produkten på ett lead den nyss skapat i körningen; ingen begärans id.",
    "update_send_queue_status": "Köpostens id prövas i vägen (/queue/{item_id}) eller hämtas med get_send_queue_item, som filtrerar.",
    "update_outreach_message_text": "Meddelandet hämtas genom tråden, vars id prövats i vägen.",
    "skriv_utkasttexter": (
        "Signaturbytet skriver den aktuella signaturen i alla kundens osända utkast (osanda_utkast); "
        "signaturen är kundens, inte en användares urval."
    ),
    "reschedule_pending_sends": "Tråden hämtas ur en köpost som get_send_queue_item (filtrerad) gett.",
    "cancel_pending_sends": "Tråden kommer ur en filtrerad läsning eller ur motorn (svar, möten, uppföljning).",
    "aterstall_utkast": "/konversationer/{thread_id}/utkast/...: trådens id prövas i vägen.",
    "satt_trad_steg": "/konversationer/{thread_id}/steg: trådens id prövas i vägen; annars motorn.",
    "set_korning_styrning": "/korningar/{job_id}/{atgard}: körningens id prövas i vägen.",
    "spara_bedomning": "Bedömningen sparas på ett prospekt som researchen eller vägen redan hämtat filtrerat.",
    "uppdatera_listrad": "Listraden kommer ur list_lead_list_items, som filtrerar på leadets insyn.",
    "spara_listutkast": "Listraden kommer ur list_lead_list_items, som filtrerar på leadets insyn.",
    "markera_listrad_flyttad": "Flytten av en listrad till Iris; raden kommer ur en filtrerad läsning.",
    "rensa_lead_list_items": "Ombyggnaden tömmer hela listan; listan är kundens gemensamma och bygget kräver körrätt.",
    "radera_prospekt": "Raderingen är en företagshandling (ägare och admin) med hela kundens insyn.",
    # Motorn: sändaren, svarshanteringen, mötena, researchen och städningen.
    "markera_leverans": "Leveransens kvitto från mejlleverantören; ingen begäran.",
    "spara_kontaktspar": "Efterkontrollens svep och körningens nya prospekt (motorn), och flytten till main "
    "(plattformsadmin); ingen begärans id.",
    "sakra_svarskod": "Avsändarvalet med tråden (avsandarens_sparr): sändaren och köläggningen utan begäran, och "
    "Godkänn och skicka i begäran, där tråden kommer ur köposten som get_send_queue_item (filtrerad) gett. "
    "Koden sätts en gång per tråd och lämnar aldrig svaret.",
    "mark_outreach_message_sent": "Sändaren märker ett skickat meddelande; ingen begäran.",
    "queue_outreach_message": "Iris och flytten köar utkast på en tråd de själva hämtat; ingen begärans id.",
    "tilldela_erbjudande": "Utkastmotorn tilldelar trådens erbjudande; ingen begäran.",
    "markera_uppfoljningsstopp": "Uppföljningssvepet stoppar en tråd; ingen begäran.",
    "nollstall_uppfoljningsstopp": "Uppföljningssvepet nollställer en tråd; ingen begäran.",
    "satt_svarsklass": "Svarshanteringen klassar ett inkommet svar; ingen begäran.",
    "satt_trad_struktur": "Utkastmotorn sparar trådens mejlstruktur; ingen begäran.",
    "satt_trad_upplagg": "Utkastmotorn sparar trådens upplägg; ingen begäran.",
    "byt_trad_upplagg": "Upplägget byts på kundens trådar när produktens upplägg ändras (företagshandling).",
    "record_inbound_reply": "Svarshanteringen sparar ett inkommet svar; ingen begäran.",
    "satt_svarsadress": "Svarshanteringen sparar trådens svarsadress; ingen begäran.",
    "satt_tradsprak": "Svarshanteringen sparar trådens språk; ingen begäran.",
    "markera_autosvar": "Svarshanteringen märker ett autosvar; ingen begäran.",
    "nolla_trad_steg": "Svarshanteringen nollställer trådens steg vid ett nytt svar; ingen begäran.",
    "uppdatera_mote": "Mötesmotorn uppdaterar ett möte den hämtat med get_mote (filtrerad).",
    "satt_motestid_lage": "Mötesmotorn uppdaterar en föreslagen tid; ingen begärans id.",
    "satt_mote_data": "Iris sparar mötesdata på en tråd den själv arbetar med; ingen begäran.",
    "satt_kalenderutskick": "Kalenderutskickens sändare; ingen begäran.",
    "ledger_slapp": "Dagstaket och autopiloten släpper en bokning i liggaren; ingen begäran.",
    "stada_hangande_leadsjobb": "Städningen av hängande jobb vid uppstart; ingen begäran.",
    "stada_hangande_leadslistor": "Städningen av hängande listbyggen vid uppstart; ingen begäran.",
}
