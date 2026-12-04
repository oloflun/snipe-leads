# Session Log — 2026-12-03

## Session Summary
Sebbes krav på chattwidgeten (2026-12-01) delades i tre delar. Del 1 (stabilitet) och del 2 (fylligare svar närmare frågan) är byggda och mergade till `development`. Båda följde med till `main` i PR 131 (`cb6f3d2b`, 2026-12-04). Del 2 är inte mätt med riktig modell, och del 3 (snabbare lärande) är inte påbörjad.

## What Changed

### Mergat till `development`
| PR | Innehåll | Merge |
|---|---|---|
| #129 | Del 1: chatten tål många frågor och många samtidiga utan felkod eller låsning | `eb2c91eb` |
| #130 | Provet i development med riktig modell, skrivet i slutrapporten | `150ed4a1` |
| #132 | Del 2: längden följer frågan, bredare sökning, delfrågor | `2e8f7c74` |

Development kör `2e8f7c7` (läst ur `/health` 2026-12-03).

### Files Created
- `docs/PLAN-CHATT-SVAR-2026-12-03.md` — designen för del 2
- `snajp-support/tests/agent/test_chatt_svar.py` — 21 tester för del 2
- `snajp-support/tests/db/test_soktraff_evalsvit_db.py` — sökträffen på evalsvitens frågor mot riktig Postgres

### Files Modified
- `docs/widget-2026-12/SLUTRAPPORT.md` — utfallet av provet i development
- `docs/BESLUT.md` — beslutet 2026-12-03 om svarslängd och delfrågor
- `agent-core/prompts/support-systemprompt.md` (§8.2) och `agent-core/overlays/support-conversation.md` — längdregeln
- `snajp-support/app/agent/support_agent.py` — 5 träffar per sökfråga, högst 8 artiklar, `delfragor`
- `snajp-support/app/email_pipeline/processor.py` — mejlets tak på 7 artiklar står kvar i en egen konstant
- `snajp-support/evals/bedomning.py`, `snajp-support/evals/support_livrustning.json`, `snajp-support/tests/test_evalsviter.py` — åtta nya fall och ett tak på 1 450 tecken
- `.github/workflows/verify.yml` — det nya databastestet körs i CI

## Decisions Made
- **Svarets längd följer frågan:** kort på ja/nej och enskilda uppgifter, förklaring ur källorna på hur- och varför-frågor. Skälet är kravet att kunna förklara väl utan att korta svar blir långa.
- **Varje delfråga söks för sig:** annars tar den första frågans artiklar alla platser.
- **Inga fler chattprov tills vidare (Sebbe):** dygnsbudgeten tar slut. Evalsviten med riktig modell körs bara med hans ok.

## Context & Discussion
- **Prov i development med riktig modell (2026-12-02):**
  - 30 samtidiga frågor mot `livrustning` gav 30 svar, i median 10,8 s.
  - 100 frågor i rad mot `testkund` gav 49 svar. Därefter var dygnsbudgeten på 2 M token slut.
  - 100 besvarade frågor i ett och samma samtal är alltså inte visat med riktig modell.
- **Sökträff i CI, bara ordsökning på frågans egen text:** 20 av 29 fall med 5 träffar per sökfråga, 18 med 3. Inget fall tappade en träff.
- Proven skapade 49 testärenden hos `testkund` och 30 hos `livrustning` i development. De ligger kvar.

## Open Threads
- **Evalsviten efter del 2:** skulle ha körts före släppet till `main`, men släppet kom först. Del 2 ligger alltså i `main` utan mätning med riktig modell. Körningen kostar omkring 17 kr, går mot evalkunderna och kräver Sebbes ok. Godkänt: minst 48 av de 50 gamla fallen, inga nya faktafel och de åtta nya fallen.
- **Dygnsbudgeten:** 2 M token räckte i provet till 49 korta eller 30 fylligare svar per kund och dygn. Förslaget är 20 M. Anton eller Sebbe beslutar.
- **Besökaradressen:** provet från två olika nät behöver Sebbe (planen för del 1, uppgift 14 steg 3).
- **Livrustning i produktion:** bytet av `NEXT_PUBLIC_SNAJP_WIDGET_URL` och motsägelserna i kunskapsbasen kräver Sebbes ok.
- **Del 3, snabbare lärande med mänskligt godkännande (INV-LEARN-001):** inte beställd än.

## Cross-Project Handoffs
None this session.

## Current State After This Session
Del 1 och 2 ligger i `development` och `main`. Nästa session börjar med evalsviten, om Sebbe säger ja, och skriver utfallet i `docs/PLAN-CHATT-SVAR-2026-12-03.md`. Faller mätningen rättas eller backas del 2 i `main`, och det är Antons beslut.

<!-- session-state
date: 2026-12-03
type: implementation
files_created:
  - docs/PLAN-CHATT-SVAR-2026-12-03.md
  - snajp-support/tests/agent/test_chatt_svar.py
  - snajp-support/tests/db/test_soktraff_evalsvit_db.py
files_modified:
  - docs/widget-2026-12/SLUTRAPPORT.md
  - docs/BESLUT.md
  - agent-core/prompts/support-systemprompt.md
  - agent-core/overlays/support-conversation.md
  - snajp-support/app/agent/support_agent.py
  - snajp-support/app/email_pipeline/processor.py
  - snajp-support/evals/bedomning.py
  - snajp-support/evals/support_livrustning.json
  - snajp-support/tests/test_evalsviter.py
  - .github/workflows/verify.yml
  - STATUS.md
decisions_made: 3
open_threads: 5
handoffs_pending: []
priority_changes: false
status_updated: true
goals_updated: "skipped -- inget delmål i GOALS.md ändrades"
next_session_focus: "Evalsviten mot development efter del 2, med Sebbes ok"
session-state -->
