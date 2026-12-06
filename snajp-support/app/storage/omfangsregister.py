"""Läsningar av prospekt, trådar, meddelanden, kö och körningar som med flit
INTE filtreras på användarens omfång (planen P11 steg 3, app/omfang.py).

Varje annan metod i storage/postgres.py som läser någon av tabellerna nedan
lägger till omfångets villkor (`_omfang_prospekt`, `_omfang_via_prospekt`,
`_omfang_via_trad`, `_omfang_korning`), och dess tvilling i storage/memory.py
filtrerar likadant. tests/invariants/test_inv_sec_019.py (INV-SEC-019) fäller
en ny läsning som varken filtrerar eller står här med sitt skäl, och en rad här
vars metod inte längre finns.

Skälen är av fyra slag: motorn och schemaläggaren behöver hela kunden
(dubblettskydd, takt, tak), en räkning utan rader (inga namn, inga id), en
skrivning vars id redan prövats mot omfånget i `api/deps.py`, och Kampanjer,
som inte filtreras (fråga 3 till Anton i docs/plan-buddy/p11.md).
"""

from __future__ import annotations

TABELLER = ("prospects", "outreach_threads", "outreach_messages", "send_queue", "leads_job_ledger")

OSKOPADE_LASNINGAR: dict[str, str] = {
    # Motorn och schemaläggaren: hela kunden, aldrig i en användares begäran.
    "list_due_send_queue": "Sändaren (schemaläggaren) skickar kundens förfallna poster.",
    "godkand_ko_ordning": "Sändarens ordning för kundens godkända poster.",
    "markera_autosvar": "Svarshanteringen märker ett inkommet autosvar; ingen begäran.",
    "boka_uppfoljning": "Uppföljningssvepet bokar sin plats i liggaren; ingen rad lämnar.",
    "autopilot_idag": "Autopiloten räknar dagens körningar för kunden.",
    "boka_iris_korning": "Dagstaket bokar körningen mot kundens tak, som gäller alla användare.",
    "summa_iris_bestallt": "Dagstaket räknar kundens beställda leads; taket gäller alla användare.",
    "list_andra_korningars_bolag": "Dubblettskyddet: en körning får aldrig ta ett bolag en annan körning har, vems den än är.",
    "lista_upptagna_bolag": "Dubblettskyddet vid import: bara bolagsnycklar lämnar, aldrig rader.",
    "last_contact_with_company": "Utskicksspärren: senaste kontakt med bolaget, oavsett vem som skickade.",
    "efterkontroll_urval": "Efterkontrollens svep (P8) väljer bland kundens rader; schemaläggaren och körningens eget svep, ingen begäran.",
    "kund_har_mejlat": "Svarsmottagningen (P2) prövar om avsändaren är någon kunden mejlat; ett ja eller nej, ingen rad lämnar.",
    "create_prospect": "Dubblettgrinden läser alla prospekt; ett bolag utanför omfånget döljs av omfang.dubblett_utanfor.",
    # Räkningar utan rader.
    "efterkontroll_antal_sedan": "Efterkontrollens dygnstak (P8) räknar kundens kontroller; ett tal.",
    "count_sent_outreach": "Räknar dagens utskick mot kundens tak; ett tal.",
    "storsta_dagsvolym": "Utskickstaktens största dagsvolym; ett tal.",
    "leveransutfall": "Leveransens utfall i procent för kunden; tal.",
    "erbjudande_utfall": "Utfall per erbjudande; tal, inga bolag.",
    "struktur_utfall": "Utfall per mejlstruktur; tal, inga bolag.",
    "testarm_utfall": "Utfall per testarm; tal, inga bolag.",
    "autopilot_period": "Autopilotens andel godkända under perioden; tal.",
    "manuellt_uppfoljda": "Räknar manuella uppföljningar; tal.",
    "antal_godkanda_utkast": "Autopilotens förslag: antalet godkända utkast; ett tal.",
    "weekly_analytics": "Veckostatistiken: antal per vecka, inga bolag.",
    "antal_skickade": "Antal skickade och svarade sedan ett datum; två tal.",
    # Skrivningar vars id prövats mot omfånget före vägen (api/deps.py:_prova_adressens_id).
    "ensure_outreach_thread": "Skapar eller hämtar tråden för ett prospekt som anroparen redan nått genom omfånget.",
    # update_prospect skriver genom _uppdatera_prospekt (spår D, P9), där frågan står.
    "_uppdatera_prospekt": "Skrivning på ett prospekt vars id prövats mot omfånget i vägen (update_prospect).",
    "radera_prospekt": "Raderingen är en företagshandling (ägare och admin) med hela kundens insyn.",
    # Kampanjer filtreras inte (fråga 3).
    "kampanjens_poster": "Kampanjer filtreras inte på produkt (fråga 3 till Anton); att skicka kräver körrätt.",
}
