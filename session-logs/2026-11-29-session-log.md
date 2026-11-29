# Session Log — 2026-11-29

## Session Summary
Fas 4 av Snajp CRM gjordes klar och pushades till grenen `crm`. Paketet för parallellt arbete byggdes med förkontroll, Astryx projektskill och referensbilder på GitHub. Fas 5 steg 5.1 till 5.3 och beställning 5.19 byggdes, och växlingen till main kartlades i 231 punkter. Anton prioriterade om till bara Leads skarpt på main och beslutade att kunden som onboardas 2026-11-30 startar direkt i det nya. Steg 6.1 (växlingens kod för Leads bakom flaggor) byggdes. Sessionen lämnade över vid 88 procent av veckokvoten, och Sebbe bär nu den kritiska vägen.

## What Changed

### Files Created
- `docs/crm/HANDOFF-2026-11-29.md` — löpande handoff; § 6 är överlämningen, med den kritiska vägen K1 till K8
- `docs/crm/VAXLINGEN-TILL-MAIN.md` — växlingen till main: § 0 Leads-vägen och kunden 2026-11-30, åtta etapper, Antons beslut i blockerande ordning
- `docs/crm/vaxling/punkter.json`, `docs/crm/vaxling/PUNKTERNA.md`, `scripts/crm_vaxling_dokument.py` — 231 punkter med prioritet och läge (datafil, genererad bilaga, generator)
- `docs/crm/PAKET-PARALLELLT-ARBETE.md`, `docs/crm/parallellt/STATUS-SEBBE.md` — Sebbes paket och hans statusfil
- `scripts/crm_forkontroll.py` — grind för Astryx, referenserna, Playwright och typsnitt; arbetsflödet stoppar om den faller
- `.claude/skills/astryx-project/`, `.agents/skills/astryx-project/`, `astryx.config.mjs` — Astryx projektskill (`npx astryx init --features agents --to skills`)
- `.claude/skills/bygg-om-app-efter-forlaga/` — arbetssättet i repot
- `docs/crm/bilder/referens/` (v1 till v5, oversikter, README) — referensbilderna
- `docs/crm/bestallningar/ui-steg-5-20.md` och `ui-steg-6-1.md` — beställningarna för demons luckor och växlingens kod
- `components/crm/app/admin/Demolank.tsx` — demolänkens data, bara för Admin-översikten
- Kod för 5.1 till 5.3, 5.19 och 6.1 (se commits nedan), migration `db/migrations/20261129090000_169_workspace_yta.sql`, `lib/vaxling.ts`

### Files Modified
- `docs/BESLUT.md`, `docs/crm/STATUS-MIGRERING.md`, `docs/crm/bestallningar/ui-gemensamt.md`, `bygge-gemensamt.md`, `crm-ui-steg.workflow.js` (generella sökvägar, förkontrollen)
- `components/crm/app/iris/IrisOversiktVy.tsx`, `Erbjudanden.tsx`, `KonversationerVy.tsx` — demolänken ut, Svar och Möten till Konversationer

### Commits (grenen `crm`, allt pushat)
`6bbc2b39`, `0a38a6ff`, `ae816071`, `5b9dacdf`, `7bbd1b75`, `5aeb1df0`, `04ef9b3d`, `179e8539`, `6c543796`, `e6ee0ba2`, `bfef46f9`, `8f34a97c`, `dc16edba`, `b56e3004`, `3fbfde22`, med docs-commits fram till `1083c451`.

## Decisions Made
- **Referenserna och Astryx innan något arbete:** förkontrollen är en mekanisk grind. Det är Antons krav att den inte får arbetas runt.
- **Demolänkens data bara i Admin-översikten:** Antons beslut. Backenden skickar den fortfarande till alla roller (punkt SEC-08, väntar på ja).
- **Bara Leads skarpt på main, Support i demo, sist:** Antons beslut, för att spara kvot och hinna med kunden.
- **Kunden 2026-11-30 startar direkt i det nya:** Antons beslut, som ersätter agentens förslag om dagens app. Kraven K1 till K8 måste vara klara före onboardingen.
- **Sebbe bär den kritiska vägen** medan Antons agentkvot är slut till 2026-12-02.

## Context & Discussion
- Antons instruktioner står ordagrant i `docs/BESLUT.md` 2026-11-29 och i § 0 i `VAXLINGEN-TILL-MAIN.md`.
- Push får bara gå till grenen `crm`, aldrig till `development` eller `main` (Antons ord).
- Omgång 3 i sin ursprungliga form (5.4, 5.5) kördes inte. Det var ett medvetet val efter omprioriteringen.

## Open Threads
- K1 (Sebbe eller agent): dölj Översiktens CRM-kort och knappen Nytt bolag för en kund utan tillägget. Bild: `docs/crm/bilder/fas6/61-oversikt-utan-tillagg-1440.png`.
- Anton: ja eller nej till en utkast-PR `crm` → `development` för att köra CI (K3).
- Anton: testmiljön för körning inloggat (K5). Railway `crm` med egen Postgres föreslås.
- Anton: ja eller nej till var och en av fyra backendgrindar (K4).
- K6 och K7 (Antons merge): `crm` till `development`, och release till `main` med `CRM_FOR_KUNDER=1`.
- Inget i det nya gränssnittet är kört inloggat. Migration 169 och 160 till 168 är inte körda någonstans.

## Cross-Project Handoffs
None this session.

## Current State After This Session
Grenen `crm` bär hela fas 4, fas 5 till och med 5.3, och växlingens kod för Leads bakom flaggor, allt pushat. Kunden som onboardas 2026-11-30 ska börja direkt i det nya, vilket kräver K1 till K8 i `docs/crm/VAXLINGEN-TILL-MAIN.md` § 0 före onboardingen. Sebbe tar vägen. Antons agentkvot nollställs 2026-12-02 00:59. Nästa session börjar i `docs/crm/HANDOFF-2026-11-29.md` § 6.

<!-- session-state
date: 2026-11-29
type: implementation
files_created:
  - ~/snipe-leads/.claude/worktrees/snajp-crm-dd0d83/docs/crm/HANDOFF-2026-11-29.md
  - ~/snipe-leads/.claude/worktrees/snajp-crm-dd0d83/docs/crm/VAXLINGEN-TILL-MAIN.md
  - ~/snipe-leads/.claude/worktrees/snajp-crm-dd0d83/docs/crm/PAKET-PARALLELLT-ARBETE.md
  - ~/snipe-leads/.claude/worktrees/snajp-crm-dd0d83/scripts/crm_forkontroll.py
  - ~/snipe-leads/.claude/worktrees/snajp-crm-dd0d83/lib/vaxling.ts
files_modified:
  - ~/snipe-leads/.claude/worktrees/snajp-crm-dd0d83/docs/BESLUT.md
  - ~/snipe-leads/.claude/worktrees/snajp-crm-dd0d83/docs/crm/STATUS-MIGRERING.md
decisions_made: 5
open_threads: 6
handoffs_pending: []
priority_changes: true
status_updated: true
goals_updated: "skipped -- malbilden i GOALS.md ligger pa development; CRM-vagen och prioriteringen star i VAXLINGEN-TILL-MAIN.md och BESLUT.md pa grenen crm"
next_session_focus: "K1 till K8 for Leads-kunden 2026-11-30 enligt docs/crm/HANDOFF-2026-11-29.md § 6"
session-state -->
