# Referensbilderna för Snajp CRM

Uppladdade till grenen `crm` 2026-11-29 på Antons beställning, så att den som bygger vidare (också
parallellt, på en annan maskin) har samma referenser som Anton och orkestratören. Alla bilder visar
förhandsvisningen med påhittad data (domänen `.test`, Exempelbolaget AB, Kim Exempel). Inga kunddata.

Förkontrollen (`python scripts/crm_forkontroll.py`) stoppar allt arbete om de här mapparna saknas eller
inte finns på `origin/crm`.

## Ordningen när två referenser säger olika

1. Antons ord i `docs/crm/DESIGN-CRM.md` (överst, ordagrant) och i `docs/BESLUT.md`.
2. `oversikter/` och `v2/` plus `docs/crm/bilder/app/`: det Anton har godkänt.
3. `docs/crm/bilder/genomgang1/` och `docs/crm/bilder/fas4/`: byggt efter hans första genomgång,
   sett av orkestratören, inte underkänt.
4. `docs/crm/bilder/twenty/`: förlagans STRUKTUR (lista, panel från höger, vyer, tomlägen). Aldrig dess
   färger eller typsnitt.
5. `v1-underkand/`: hur det INTE ska se ut.

## Mapparna

| Mapp | Vad | Läge |
|---|---|---|
| `oversikter/` | De tre översikterna som de ser ut 2026-11-29 (Leads-översikt `/crm/iris`, total översikt `/crm/oversikt`, Support-översikt `/crm/kundtjanst`), 1440 ljust och mörkt per skärm (bladet rullar inuti sig självt, därför `-1`, `-2`, `-3`) och 390 som hel sida.  Tagna från Railway-miljön `crm` efter att demolänken flyttat till Admin-översikten (commit `6bbc2b39`). | **Godkänd av Anton 2026-11-29** ("den nuvarande översikten som också är godkänd"). Måttet för varje ny översikt, kortrad och panel |
| `v2/` | Version 2, commit `d438ff84` (2026-11-26 03:55). Bolag, Personer, Översikt, Synk, Utvecklare, palett, paneler, dialoger, fel, tomlägen, mörkt läge, mobil. Filerna `slut-*` är slutbilderna. | **Godkänd och låst av Anton 2026-11-26** ("Lås in precis alla delar av det som framtida referens att bygga utifrån") |
| `v3/` | Antons tillägg samma dag: sidofältet marinblått i båda lägena, Snajps logga, ockra som accent, arbetsytemenyn. `utkast-a.png` och `utkast-b.png` är två prövade utföranden. | Beställt av Anton, byggt 2026-11-26 13:00 |
| `v4/` | Fas 3 i bild: historik, krockar, papperskorg, privatperson, synk som kund och admin, tillägg, webhooks, mobilens toppfält. | Byggt 2026-11-26 21:00, sett av orkestratören |
| `v5/` | Slutläget för fas 3 innan fas 4: bolag, personer, översikt, synk, tillägg, utvecklare. | 2026-11-26 22:00 |
| `v1-underkand/` | Version 1, commit `b6c08ef2` (2026-11-25). | **Underkänd av Anton**: "ett generiskt 00-tals-CRM" (mörk rail, naken tabell, inget synligt av Astryx). Bygg aldrig åt det hållet |

Andra bildmappar på grenen:

| Mapp | Vad |
|---|---|
| `docs/crm/bilder/app/` | De låsta bilderna som DESIGN-CRM.md pekar på (13 st) |
| `docs/crm/bilder/twenty/` | Twenty, förlagan, 17 skärmar (bolagstabellen, vyval, filter, posten i sidopanel och helsida, tavlan, tomläge) |
| `docs/crm/bilder/genomgang1/` | Efter Antons första genomgång 2026-11-28: navigeringen i kategorier, tooltip, meny, tavlan i sidled |
| `docs/crm/bilder/fas4/` | Varje steg i fas 4 (4.1 till 4.12), alla storlekar, läsroll och kundbesök |
| `docs/crm/bilder/fas3/` | Fas 3 per vy |

## Så används de

Lägg din bild bredvid referensen i samma storlek och läge och svara på frågorna i
`docs/crm/PAKET-PARALLELLT-ARBETE.md` § 5.4. "Ser rimligt ut" är inget svar. Version 1 var hel och läsbar
och föll ändå, för att den inte nådde referensernas nivå.
