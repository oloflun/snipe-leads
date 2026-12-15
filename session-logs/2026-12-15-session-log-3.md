# Session Log — 2026-12-15 (3)

## Session Summary
Iris släpper nu bara igenom bolag med ett behov Snajp löser: en målgruppsgrind i kod före Jev och Gemini, med nyckeltalssignaler (omsättning upp eller ner, ny lokal). SR Energy fälls, och Buddy har signalerna påslagna i development. Iris ger heller inte upp vid första nejet: ett, och bara ett, säljförsök till byggt på kundens skäl. Det är provat på sex riktiga nej i development, och de tre fel provet visade är rättade. Startsidans hjälte visar utkastet till E-Tech i stället för Byggnads AB Norr. Skuggan under hjältens rutor ligger inte längre som ett grått band över grannrutan, och den står still på mobil, vilket tog bort lagg. Allt ligger i `development` (`c0e9cbf4`) och i release-PR 147, som väntar på Anton.

## What Changed

Arbetet gjordes i arbetsträdet `.claude/worktrees/iris-icp` (gren `iris-malgruppsgrind`, pushad som `HEAD:development`). Commits: `37024247`, `5242c7a3`, `5f8fc146`, `da76adde`, `ee98bc72`, `b6b63d0a`, `c0e9cbf4`.

### Files Created
- `snajp-support/app/leads/malgruppsgrind.py` — grinden: högst 50 anställda, ingen storkoncern, inga fond-, investment-, holding-, pensions- eller försäkringsbolag och inga bolag ägda av dem, inga icke säljdrivna SNI-koder, inga offentliga aktörer eller föreningar. Plus behovssignaler och flaggor för okänd storlek eller okänt ägande.
- `snajp-support/app/leads/nyckeltal.py` — signaler ur senaste nyckeltalen: omsättning upp, omsättning ner (kan vara positivt för Snajp) och ny lokal.
- `snajp-support/tests/leads/test_malgruppsgrind.py` (46 tester) och fixturen `tests/leads/fixtures/allabolag_bolagssidor_2026-12-15.json`; SR Energy är negativfallet.
- `lib/data/exempelmejl.ts` — det publika exempelmejlet (David på E-Tech), utflyttat ur `lib/data/emails.ts`.
- `session-logs/2026-12-15-session-log-3.md` — den här loggen.

### Files Modified
- `snajp-support/app/leads/sources/allabolag.py`, `sources/merinfo.py`, `korning.py`, `profil.py`, `leads_research_v2.py`, `bedomning.py`, `rangpoang.py`, `schemas.py`, `app/api/leads.py`, `scripts/snajp_malgrupp.py` — grinden kopplad in före Jev, och kundvalet `nyckeltalssignaler`.
- `snajp-support/app/agent/leads_tools.py` — ett flaggat lead går alltid till granskning, med skälet "Okänd storlek/okänt ägande".
- `snajp-support/app/leads/svarston.py` — `SALJFORSOK`, `SALJFORSOKSTYPER`, inriktningen för `nej`/`inte_nu`/`invandning`, underskrifter med dubbla avslutsfraser, hårt fynd för "fullt upp" när kunden inte skrivit om tid (`Krav.kundens_ord`, `tid_i_svaret`).
- `snajp-support/app/leads/svar.py` — säljförsökets längd (högst 120 ord, åtta meningar), ingen eskalering för stoppade säljförsök, frågevinkeln först när svaret inte nämner tid.
- `snajp-support/app/leads/halsning.py` — `utan_upprepat_namn` i hälsningspasset.
- `agent-core/overlays/leads-reply.md` — Sebbes förebild utan namnet, exempel för "nej tack" och "egen lösning".
- `components/marketing/ProduktBilder.tsx`, `Startsida.tsx`, `useLandingMotion.ts`, `app/globals.css` — `ExempelutkastYta` i hjälten. Skuggornas isolation sitter nu på den gemensamma behållaren, och lyftet vid hovring ligger på `.hem-yta`. Andningen är avstängd vid `(hover: none), (max-width: 767px)`.
- Tester: `tests/agent/test_leads_tools.py`, `tests/leads/test_svarston.py`, `tests/leads/test_halsning.py`.
- `docs/BESLUT.md`, `CLAUDE.md` (regel 25), `ARCHITECTURE_INVARIANTS` (INV-LEADS-ICP-001), `STATUS.md`, `GOALS.md`. Hubbdokumentet `snipe-leads.md` var redan daterat i dag och behövde ingen ändring.
- PR 147:s beskrivning på GitHub (grinden, säljförsöket med provet, utkastet i hjälten, skuggan och driftsteg).
- Data i development: `snajp_malgrupp.py --apply` skrev Snajps målgrupp och Iris-instruktion. Buddys (`kund-62efc34e`) `nyckeltalssignaler` är satt till true via `PUT /api/leads/config`.

### Files Moved/Deleted
- Inga i git. Sex provutkast i Snajps development-trådar skapades två gånger och kasserades direkt.

## Decisions Made
- **Målgruppsgrinden i kod, före varje modellanrop (Sebbe):** deterministisk och per kund, utan inverkan på andra kunder. Okänd storlek eller okänt ägande flaggas och sänker prioriteten, och data hittas aldrig på.
- **Nyckeltal som signal (Sebbe):** fallande omsättning kan vara en köpsignal för Snajp, och en ny lokal är det (Buddy AB / Telecom Buddy).
- **Flaggat lead går alltid till granskning:** en människa kontrollerar bolaget innan något skickas.
- **Iris ger inte upp vid första nejet (Sebbe):** ett enda säljförsök till, byggt på kundens skäl. "Fullt upp" används bara när kunden själv skrivit om tid. Annars ställer Iris en fråga för att ta reda på vad problemet är. Ett andra nej spärrar adressen som förut.
- **Utkastruta, inte Email Studio, i hjälten (Sebbe ändrade sig):** samma form som supportrutan, med E-Tech-mejlet.
- **Stillastående skugga på mobil (agenten, efter Sebbes "inget lagg"):** andningen kostade 20–30 % av bildrutorna med fyrfalt strypt CPU. På dator med mus andas skuggan som förut.

## Context & Discussion
- Ett nytt svarsutkast ersätter det väntande, och det gamla blir kasserat och går att återställa. Därför kan säljförsöket provas på riktiga trådar i development utan spår: `POST /api/leads/konversationer/{id}/utkast/generera`, läs, och sedan `…/utkast/kassera`. Nyckeln är `RAILWAY_DEVELOPMENT_KEY_SNAJP` i `.env.deploy`. Skripten ligger i scratchpad (`nejprov/prova.py`).
- Prestandamätning i headless Playwright störs kraftigt av att testsviten körs samtidigt. De första siffrorna (210 mot 590 bildrutor) var för stora. Bara samtidiga A/B-par gäller.
- Layoutskiftet på startsidan (cirka 0,03) kommer från skrivmarkören i rubriken, både i development och i produktionen.
- `bd.exe` blockeras av Windows App Control, så commits görs med `git -c core.hooksPath=/dev/null`, med Sebbes ja.
- Arbetsträdet saknar `node_modules`. Huvudmappens Playwright och venv användes.

## Open Threads
- **PR 147 väntar på Antons granskning och merge.** Säljförsöket ändrar tonen i svaren och är märkt "Behöver ditt öga".
- **Efter mergen:** kör `scripts/snajp_malgrupp.py --env main`, först som torrkörning och sedan med `--apply`. Sätt Buddys `nyckeltalssignaler` i main på samma sätt som i development. Skriv om de cirka 1 440 väntande uppföljningarna med `behall_autopilot: true` (se föregående loggar).
- **Ett säljförsök skrev "ta fram sådana bolag"** utan att säga vilka. Det är en språklig skönhetsfläck som lämnades. Ett filterfynd kan byggas om det återkommer.
- **Grinden har inte gått igenom en hel Iris-körning,** bara enhetstester och ett prov mot allabolag (SR Energy fälls, Account i Mölndal släpps igenom).

## Cross-Project Handoffs
- None this session.

## Current State After This Session
`development` står på `c0e9cbf4` och bär grinden, säljförsöket, hjältens utkastruta och skuggrättningarna. PR 147 mot main är klar att merga (MERGEABLE, kontrollerna gröna) och väntar på Anton. Nästa session tar driftstegen efter mergen, eller en första hel Iris-körning med grinden i development.

Upstream: no changes. Agent configs: CLAUDE.md ändrades i `37024247` (regel 25); ingen AGENTS.md i projektet att synka.

<!-- session-state
date: 2026-12-15
type: feature
files_created:
  - snajp-support/app/leads/malgruppsgrind.py
  - snajp-support/app/leads/nyckeltal.py
  - snajp-support/tests/leads/test_malgruppsgrind.py
  - snajp-support/tests/leads/fixtures/allabolag_bolagssidor_2026-12-15.json
  - lib/data/exempelmejl.ts
  - session-logs/2026-12-15-session-log-3.md
files_modified:
  - snajp-support/app/leads/svarston.py
  - snajp-support/app/leads/svar.py
  - snajp-support/app/leads/halsning.py
  - snajp-support/app/agent/leads_tools.py
  - agent-core/overlays/leads-reply.md
  - components/marketing/ProduktBilder.tsx
  - components/marketing/Startsida.tsx
  - app/globals.css
  - docs/BESLUT.md
  - STATUS.md
  - GOALS.md
decisions_made: 6
open_threads: 4
handoffs_pending: []
priority_changes: false
status_updated: true
goals_updated: yes
next_session_focus: "Driftstegen efter Antons merge av PR 147 (snajp_malgrupp --env main, Buddys nyckeltal, uppföljningarna), eller en hel Iris-körning med grinden i development"
session-state -->
