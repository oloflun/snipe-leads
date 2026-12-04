# Session Log — 2026-12-04 (2)

## Session Summary
Planen för de större delarna efter Antons genomgång skrevs färdigt (tolv delar, A till L, med steg, tester och 21 beslut) och byggdes sedan av en Opus-byggare per del på en egen gren i ett arbetsträd på D:. Varje synlig yta sågs i bild på bred skärm och telefon, och det byggda slogs ihop med den andra agentens arbete och pushades till `development` på Antons ord, där det ligger i PR 135 mot `main`. Migrationerna 175 till 183 blev gröna i `development`. Kalenderkopplingen och den kodande agenten är byggda mot påhittade motparter och är avstängda.

## What Changed

### Files Created
- `D:/snajp-push/docs/crm/plan-2026-12-04/PLAN-STORA-DELAR.md` — planen för del A till L.
- `D:/snajp-push/docs/crm/HANDOFF-2026-12-04-STORA-DELAR.md` och pekaren `D:/snajp-push/HANDOFF-2026-12-04-STORA-DELAR.md` — handoffen med öppna punkter, det opushade och vad Anton kan pröva.
- `D:/snajp-push/docs/crm/plan-2026-12-04/FORSLAG-CI-OCH-GRENSKYDD.md` — förslaget om CI och grenskydd.
- `D:/snajp-push/docs/kalender/verifiering/` — sju filer med underlaget för Google och Microsoft.
- `D:/snajp-push/db/migrations/` 175 till 183 — nio migrationer (avsändare och svarsadress, kundnotiser, kontomejl, svarets Message-ID, möten, felrapportens lägesbild, kalenderkopplingar, kalenderutskick, den kodande agentens varv).
- `D:/snajp-push/snajp-support/app/leads/svarsadress.py`, `moten.py`, `tidsuttryck.py`, `motesautomatik.py` — kontaktpersonen, mötesregeln, tidstolken och spärrarna för möteslogistiken.
- `D:/snajp-push/snajp-support/app/notifications/kundnotis.py` — notismejl till kundens användare.
- `D:/snajp-push/snajp-support/app/kalender/` — kalenderkopplingen, inbjudan och avläsningen.
- `D:/snajp-push/snajp-support/app/ka/` — den kodande agentens tillståndsmaskin, underlag och dirigent.
- `D:/snajp-push/snajp-support/app/hjalp_lagesbild.py`, `app/tenants/hjalp_funktionsgraf.py`, `funktionsgraf.json` — hjälpens signerade lägesbild och funktionsgrafen.
- `D:/snajp-push/lib/crm/vyregister.ts`, `lib/crm/kalender.ts`, `lib/snajp/hjalplage.ts` — det rena navigeringsregistret, kalendern och lägesbilden.
- `D:/snajp-push/components/crm/app/KalenderVy.tsx`, `BolagSida.tsx`, `installningar/KalenderSektion.tsx`, `installningar/iris/MotesSektion.tsx` — de nya ytorna.
- `D:/snajp-push/scripts/ka_grind.py`, `scripts/funktionsgraf.mjs`, `scripts/rakna_svarsavsandare.py`, `scripts/rakna_moten_utan_tid.py` — grinden, grafens generator och två räkneskript.
- `C:/Users/Anton L/.claude/projects/C--Users-Anton-L-snipe-leads/memory/arbetstrad-pa-d-och-bilder.md` — hur ett arbetsträd på D: förhandsvisas och fotograferas.

### Files Modified
- `D:/snajp-push/snajp-support/app/leads/svar.py`, `scheduler.py`, `autonomy.py`, `konversation.py` — avsändaren, mötet, möteslogistiken bakom en brytare.
- `D:/snajp-push/snajp-support/app/email_pipeline/processor.py`, `klassning.py`, `agent/triage.py`, `textkvalitet.py` — kontomejl, språket på mejlvägen.
- `D:/snajp-push/snajp-support/app/storage/base.py`, `memory.py`, `postgres.py` — lagringen för allt ovan.
- `D:/snajp-push/lib/crm/navigering.ts`, `installningar.ts`, `components/crm/app/kit.tsx` — läser det rena registret.
- `D:/snajp-push/components/crm/app/OversiktVy.tsx`, `iris/Konversation.tsx`, `iris/LeadPanel.tsx`, `BolagPanel.tsx`, `components/snajp/HjalpRuta.tsx` — mötesrader, vem som svarade, bolagets delar, förloppet i hjälprutan.
- `D:/snajp-push/app/integritetspolicy/IntegritetspolicySida.tsx`, `lib/bolag.ts`, `docs/registerforteckning.md`, `docs/FALTKARTA.md` — kalenderavsnittet och de nya fälten.
- `D:/snajp-push/CLAUDE.md`, `ARCHITECTURE_INVARIANTS.md`, `docs/BESLUT.md`, `DEPLOY.md` — en mening under Leads-regel 17, sex nya invarianter, en beslutspost per del, nya inställningar.
- `D:/snajp-push/STATUS.md`, `GOALS.md`, `snipe-leads.md` — avslutet.

### Files Moved/Deleted
- `snajp-support/app/kalender.py` flyttad till `snajp-support/app/kalender/vy.py` (paketet).

## Decisions Made
- **Pusha till development (Anton):** grenen slogs ihop med `origin/development` och pushades, så att allt ligger i den öppna PR 135.
- **Bygg i ett eget arbetsträd på D: (agenten):** den andra agenten arbetade i det gamla arbetsträdet och C: har 4 GB ledigt.
- **En byggare i taget (agenten):** maskinen har cirka 3 GB ledigt minne.
- **Planens 21 beslut är inte fattade:** byggarna följde agentens förslag, och varje post i `docs/BESLUT.md` säger att Anton inte tagit ställning.
- **Kalenderinbjudan fick en egen kö (byggaren, godtaget av agenten):** en post i sändkön hade visats som ett mejlutkast i granskningen.
- **Modellkorrekturen körs bara på svensk text på mejlvägen (agenten):** den svenska instruktionen kunde översätta ett engelskt svar.
- **Ändringar i `.github/` skrevs som förslag, inte i koden (agenten):** arbetsflöden med hemligheter är Antons.
- **Ingen text på startsidan om kalenderkopplingen (agenten):** den är inte granskad av Google eller verifierad hos Microsoft.

## Context & Discussion
- Repot är publikt på GitHub, och `development` saknar grenskydd. Den som kan pusha en gren kan få ut hemligheter ur CI.
- `SEND_QUEUE_POLL_SECONDS` är osatt i båda miljöerna, så inget skickas av sig självt.
- Googles granskning kräver en film av det fungerande flödet, så ansökan kan inte skickas dag ett. Bolagsformen är den längsta ledtiden.
- Kontrolltalen i hjälpartiklarna fällde sammanslagningen när den andra agenten flyttat Utvecklare in i Synk: artikeln lästes om och talet uppdaterades.
- Webbläsarrutan i appen slutade rita mellan varven. Bilderna togs med ett Playwright-skript.

## Open Threads
- En byggare arbetade i `D:/snajp-stora` när sessionen avslutades: fyra opushade commits (veckoläget, Senast hos kunderna, bokade möten på körningens rad, knappen Det blev sämre) och ocommittat arbete med förhandsvisningen i en ram. Inget av det är sett i bild. Nästa agent tar över enligt handoffens avsnitt 3.
- Evalsviterna för mejlvägen och svarsklassningen är byggda men inte körda, så promptändringarna är inte mätta före och efter.
- Anton behöver svara på de 21 besluten, göra ändringarna i CI och grenskydd, och skapa kontona hos Google och Microsoft.
- Ingenting är sett inloggat i `development`. Handoffens avsnitt 8 säger vad Anton kan pröva och hur.
- PR 135:s text beskriver inte det nya innehållet.

## Cross-Project Handoffs
- None this session.

## Current State After This Session
`development` bär planens tolv delar så långt de byggts, med migrationerna 175 till 183 körda där. `main` är orörd. Det mesta nya som kan påverka en kund är avstängt som standard (Iris bokar själv, den kodande agenten) eller väntar på en inställning (kalenderkopplingen, talen i hjälpen). Nästa session tar över det opushade, mäter evalsviterna och går igenom ytorna inloggat.

<!-- session-state
date: 2026-12-04
type: planering-och-bygge
files_created:
  - D:/snajp-push/docs/crm/plan-2026-12-04/PLAN-STORA-DELAR.md
  - D:/snajp-push/docs/crm/HANDOFF-2026-12-04-STORA-DELAR.md
  - D:/snajp-push/HANDOFF-2026-12-04-STORA-DELAR.md
  - D:/snajp-push/docs/crm/plan-2026-12-04/FORSLAG-CI-OCH-GRENSKYDD.md
files_modified:
  - D:/snajp-push/CLAUDE.md
  - D:/snajp-push/docs/BESLUT.md
  - D:/snajp-push/STATUS.md
  - D:/snajp-push/GOALS.md
  - D:/snajp-push/snipe-leads.md
decisions_made: 8
open_threads: 5
handoffs_pending: []
priority_changes: true
status_updated: true
goals_updated: yes
next_session_focus: "Ta över det opushade i D:/snajp-stora, mät evalsviterna och gå igenom ytorna inloggat i development"
session-state -->
