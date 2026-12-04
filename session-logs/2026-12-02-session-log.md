# Session Log — 2026-12-02

## Session Summary
Sessionen (2026-11-30 till 2026-12-03, grenen `crm-arbete`) byggde hela Supportagenten i Snajp CRM, hjälpagentens artiklar om de nya sidorna, och sju steg till ur fas 5: kontots och plattformens inställningar, Kom igång, Att göra, delarnas översikter, inloggning och onboarding i CRM:ets form, och appinstallationen med offlineraden. Varje steg byggdes, granskades av en oberoende granskare och rättades. Arbetet lämnades till Anton med en handoff och PR 131 mot `main`; Verify är helt grön på toppen `ca2bfa7c`.

## What Changed

### Files Created
- `docs/crm/HANDOFF-2026-12-02-TILL-ANTON.md` — handoffen: gjort, kvar att bygga, Antons beslut, luckor i backenden, § 7 slutläget
- `scripts/hjalp_sokprov.py`, `tests/test_hjalp_sokprov.py` — kör hjälpens kundfrågor mot svensk fulltext i en lokal Postgres (TEMP-tabell)
- `app/crm/kundtjanst/{arenden,testchatt,overlamnade}/page.tsx`, `app/crm/larande/page.tsx`, `app/crm/att-gora/page.tsx` — nya sidor
- `components/crm/app/kundtjanst/` (ArendenVy, Arende, TestchattVy, OverlamnadeVy), `Chattvy.tsx`, `LarandeVy.tsx`, `AttGoraVy.tsx`, `Ko.tsx`, `KomIgangKort.tsx`, `Appen.tsx`
- `components/crm/app/installningar/` — Kanaler, Integrationer, Team, Plan, Tillägg, Notiser, Tema, Dataskydd, Instruktioner, Tvåsteg
- `components/crm/app/konto/` (Inloggning, Aterstallning, Onboarding, Kontoram) och `app/forhandsvisning/crm-konto/` — bara förhandsvisning, 404 i produktion
- `lib/crm/` — arenden, chatt, overlamnade, kanaler, integrationer, larande, konto, plattformen, komigang, attgora, kundtjanstkorningar, isovecka, inloggning, onboarding, appinstallation, med tester
- Bilder under `docs/crm/bilder/fas5/` (prefix 54 till 59, 510 till 513, 517, 518)

### Files Modified
- `snajp-support/app/tenants/snajp_hjalp_crm.py`, `snajp_hjalp.py`, `tests/sokfragor.py` — 23 artiklar om Snajp CRM, sidtabellen, 76 kundfrågor
- `app/api/snajp-support/_auth.ts`, `tests/invariants/test_inv_sec_015.py` — proxyn stoppar medarbetarsvar, återlämning och provanrop under kundbesök
- `components/crm/app/OversiktVy.tsx`, `SupportOversiktVy.tsx`, `iris/IrisOversiktVy.tsx`, `CrmRam.tsx`, `Banderoll.tsx`, `Arbetsytemeny.tsx`, `Forhandsgranskning.tsx`, `Stegguide.tsx`
- `lib/crm/navigering.ts`, `lib/crm/installningar.ts`, `lib/vaxling.ts`, `lib/crm/forhandsvisning.ts`
- `docs/BESLUT.md`, `docs/crm/STATUS-MIGRERING.md`, `docs/crm/HANDOFF-2026-11-30-TILL-SEBBE.md` § 10, `.github/workflows/verify.yml`

### Files Moved/Deleted
- Inga.

## Decisions Made
- **Hela Support byggs i det nya gränssnittet (Sebbe 12-01):** de tidigare instruktionerna om att vänta gällde inte längre, eftersom resten var byggt.
- **Resten av fas 5 byggs, sedan stopp och överlämning (Sebbe 12-02):** "kör genom allt som är kvar", senare "gör en pr till main och notera anton att han tar över".
- **Att göra byggs utanför menyn:** beställningen säger att Anton avgör placeringen; `iMenyn: false` lämnar den hos honom.
- **Kostnaden i kronor visas inte i det nya:** dagens tal räknas på listpriset för en annan modell än driftens och kan läsas som ett pris.
- **Förhandsinloggningen är märkt och svarar 404 i produktion:** en publik sida som ser ut som inloggningen och tar emot lösenord går att förväxla med den riktiga.
- **En kö får aldrig vara en svagare väg till ett utskick än vyn:** Att göra visar hela mejlet, läser om posten före sändning och tar aldrig ett tomt utkast.
- **Commits med beads-kroken avstängd (Sebbe 12-02):** Windows programkontroll blockerar `bd.exe`; krokarna bär bara beads.
- **Demons luckor byggs inte:** uttryckligt STOPP i beställningen tills Anton beslutat.

## Context & Discussion
- Arbetssättet som höll: byggare, granskare och rättare på Opus. Byggare och rättare delar server (3111) och git-index och går en i taget; granskaren läser parallellt. Granskaren hittade riktiga fel i varje steg.
- En subagent får aldrig ombes kringgå kroken: auto-lägets kontroll nekar hela agentstarten. Subagenter lämnar filerna ocommittade med fillista, orkestratören committar.
- Anton pushade själv till `crm-arbete` under sessionen (`98b1961d` gitleaks-raden, `c0fb5c77` demons banderoll). Hämta och merga före varje push.
- GitHub startade ingen Verify för flera pushar till PR 120 under kvällen; PR 131 gav en ny, helt grön körning.

## Open Threads
- Anton granskar och mergar PR 131 mot `main` (och PR 120 mot `crm`). Efter mergen: `LEADS_AUTOPILOT=1`, genomgången av `/crm` som testkunden `testkund-29ba1597`, CRM-flaggorna, och provperiodsskripten mot main.
- Anton bygger vidare: adminytan (`ui-steg-5-14` till `5-16`), kvitton (`5-13`), demons luckor efter sitt beslut, växlingen (`6-1`).
- Anton avgör: kundens kostnadstal och priset i `lib/admin/halsa.ts`, var Att göra står, Notiser som lovar mejl ingen kod skickar, dataskyddstexten, och övriga punkter i handoffen § 4 och § 7.
- Backenden: `webbpool.dolj` släpper `lan` och `signal_detalj` till kunder som inte får se webbplatsbedömningen. Inte rättat.
- `isoVecka` i `lib/admin/statistik.ts` (dagens app) ger fel veckonummer från 2026-12-28. Rättat bara i CRM:et.
- Inget av det nya gränssnittet är sett inloggat mot en riktig backend.
- Två utkast till riktiga bolag väntar hos testkunden och får aldrig godkännas.
- `bd.exe` är blockerad på Sebbes dator: inget i beads är uppdaterat för sessionen.

## Cross-Project Handoffs
- None this session.

## Current State After This Session
`crm-arbete` bär hela `main`, allt i PR 120 och sju steg till, 101 commits före `main`, utan migrationer. PR 131 mot `main` är öppen, mergebar och har grön Verify. Bygget i Sebbes session har stannat, och Anton har tagit över enligt `docs/crm/HANDOFF-2026-12-02-TILL-ANTON.md` § 7. Nästa session här startar bara på nytt ord från Sebbe eller Anton.

<!-- session-state
date: 2026-12-02
type: implementation
files_created:
  - docs/crm/HANDOFF-2026-12-02-TILL-ANTON.md
  - scripts/hjalp_sokprov.py
  - tests/test_hjalp_sokprov.py
  - components/crm/app/AttGoraVy.tsx
  - components/crm/app/konto/Inloggning.tsx
files_modified:
  - docs/BESLUT.md
  - docs/crm/STATUS-MIGRERING.md
  - docs/crm/HANDOFF-2026-11-30-TILL-SEBBE.md
  - snajp-support/app/tenants/snajp_hjalp_crm.py
  - STATUS.md
  - snipe-leads.md
decisions_made: 8
open_threads: 8
handoffs_pending: []
priority_changes: true
status_updated: true
goals_updated: "skipped -- malbilden i GOALS.md ligger pa development; CRM-vagen och det som aterstar star i HANDOFF-2026-12-02-TILL-ANTON.md och BESLUT.md pa grenen"
next_session_focus: "Inget bygge utan nytt ord. Anton granskar och mergar PR 131 och bygger vidare enligt docs/crm/HANDOFF-2026-12-02-TILL-ANTON.md § 7"
session-state -->
