# Session Log — 2026-12-12

## Session Summary
En vecka (6–12 december) med fel som kunder och Anton stötte på i tjänsten efter mötet med Buddy: inkorgskopplingen, avsändaren, autopiloten, signaturen, foten under mejlen, larmen och speglingen till development. Allt som byggdes ligger i `main` sedan Anton mergade release-PR 146 den 12 december. Sessionen avslutades med en genomgång av varje problem (kundens ord, agentens första tolkning, Antons tolkning och vad som var sant), som underlag för nästa agents arbete med supportagenten.

## What Changed

Arbetet gjordes i `D:\snajp-push` (grenen `anton/buddy-fynd`, som följer `origin/development`) och pushades med `git push origin HEAD:development`. Koden står i git-historiken 2026-12-06 till 2026-12-12, och skälen står i `docs/BESLUT.md`. Här listas avslutets filer och veckans större delar.

### Files Created
- `D:\snajp-push\HANDOFF-2026-12-12-SUPPORTAGENTEN.md` — handoffen till nästa agent: läget, vad som byggdes, vad som återstår, fällor.
- `D:\snajp-push\session-logs\2026-12-12-session-log.md` — den här loggen.
- `C:\Users\Anton L\snipe-leads\docs\supportagent-lokalt\UNDERLAG-KUNDPROBLEM-2026-12-12.md` — underlaget för supportagentens vidareutveckling: 28 ärenden i sex områden, mönstren, och vad hjälpagenten saknar i dag. **Lokal fil, inte i git** (repot är publikt).
- `C:\Users\Anton L\snipe-leads\docs\supportagent-lokalt\bilagor\` — sex genomgångar (114 avsnitt), Antons meddelanden ordagrant och Buddys återkoppling från mötet. Lokalt.
- `C:\Users\Anton L\snipe-leads\docs\supportagent-lokalt\transkript\` — sessionen i utdrag, det genomgångarna hänvisar till. Lokalt.
- Under veckan: migrationerna 206–209, `scripts/laga_htmlsvar.py`, `components/crm/app/installningar/Fotkort.tsx`, `lib/crm/signaturfot.ts`, `snajp-support/tests/leads/test_fotkortets_exempel.py` med flera (se git).

### Files Modified
- `D:\snajp-push\STATUS.md` — nytt avsnitt för 2026-12-12.
- `D:\snajp-push\GOALS.md` — rad i ändringsloggen, och luckan att hjälpagenten saknar eget delmål.
- `D:\snajp-push\snipe-leads.md` — projektöversikten: datum, läget 2026-12-12, inaktuella hinder strukna.
- `D:\snajp-push\docs\BESLUT.md` — veckans beslut, senast 2026-12-12 (redan pushat före avslutet).
- `C:\Users\Anton L\snipe-leads\.git\info\exclude` — raden `docs/supportagent-lokalt/`, så att underlaget inte kan committas av misstag.

### Files Moved/Deleted
- Inga.

## Decisions Made
- **Snajps fot är standard (Anton, 2026-12-12):** den korta foten slås inte på för någon kund i produktion. Anton: "Behåll nej som standard." Kunden kan i stället skriva sin egen fot, med länkarna kvar.
- **Underlaget ligger lokalt, inte i repot (agentens val vid avslutet):** repot är publikt, och underlaget bär kundens ord, Antons ord och svaga punkter i säkerheten. Alternativet, att pusha det till development som tidigare handoffar, hade publicerat det.
- **Genomgången gjordes av sex genomläsare på Opus, en per skede, och lästes sedan av huvudagenten:** transkriptet är för stort för en läsning, och en läsare som inte bär agentens egna antaganden hittar mer. Stickprov av 14 citat mot källan: 13 ordagranna.
- Veckans övriga beslut står i `docs/BESLUT.md` 2026-12-08 till 2026-12-12 (15 poster).

## Context & Discussion
- Antons återkommande krav under veckan: gör det i stället för att lämna steg till honom, säg exakt var och hur, förtroende före teknik, det kunden ser ska vara det som går ut, kunden får det kunden ber om inom lagen, och det som gäller en kund gäller alla, även Snajp.
- Agentens vanligaste fel: "klart" efter kontroll av fel sak (databasen i stället för vyn, development i stället för main, standardläget i stället för kundens läge), vägar i gränssnittet ur minnet, och tekniska svar på frågor om förtroende.
- Anton 2026-12-11: "Skicka exempelbilder som tidigare och var mer nogrann, det gick för snabbt". Den noggrannare rundan hittade femton saker som den snabba missat.
- Hjälpagenten ser inte kundens läge i produktion: `HJALP_LAGESBILD_NYCKEL` saknas på `api` i både main och development (bara namnen lästa 2026-12-12).
- Kundens egna ord finns bara i Antons mötesanteckningar. Kundens mejl har ingen agent läst.

## Open Threads
- **Supportagentens vidareutveckling är nästa agents uppgift.** Underlaget föreslår fem delar, och den första är att slå på och bygga ut lägesbilden, så att hjälpagenten ser kundens mejlval, avsändarhinder och kö. Inget är beslutat av Anton, och `GOALS.md` saknar ett delmål för hjälpagenten.
- **Mejl sparade som kod i kundtjänstens inkorg hos fyra kunder** (210 enligt räkningen 11 december) är inte lagade. `scripts/laga_htmlsvar.py` torrkör som standard, och lagningen väntar på Antons ja eftersom den ändrar kunders data i produktion.
- **Åtkomstloggen under Inställningar › Säkerhet** är för detaljerad enligt Anton. Ett förslag finns (en rad per besök för kunden), men han har inte svarat, och inget är byggt.
- **Provet med den skyddade kundlistan** (planen P10) är inte gjort. Nästa steg är att köra en snäv Iris-körning mot en uppladdad lista i development och se att inget listat bolag kommer med.
- **Googles app för inkorgskopplingen är inte granskad** och har ett tak på 100 konton. Nästa steg är att lämna in den för granskning innan fler kunder kopplar. Det är Antons beslut, eftersom granskningen kostar.
- **Repot är publikt.** Frågan står hos Anton sedan 2026-12-04.
- **Snajp saknar org.nr och postadress i kundregistret**, så Snajps egen fot visar bara namnet. Anton behöver lämna uppgifterna.

## Cross-Project Handoffs
- None this session.

## Current State After This Session
`main` och `development` bär samma kod (`16a2988e` respektive `00d76b9b` plus avslutets dokument), Verify är grön på main och inga PR:er är öppna. Kunderna kan koppla Gmail och Outlook med inloggning, välja avsändare, ändra signatur och fot och se mejlet som det går ut. Nästa session bör börja i det lokala underlaget och i `HANDOFF-2026-12-12-SUPPORTAGENTEN.md`, och få Antons svar på frågorna i underlagets avsnitt 8 innan något byggs.

<!-- session-state
date: 2026-12-12
type: kundfel, release och genomgång
files_created:
  - D:\snajp-push\HANDOFF-2026-12-12-SUPPORTAGENTEN.md
  - D:\snajp-push\session-logs\2026-12-12-session-log.md
  - C:\Users\Anton L\snipe-leads\docs\supportagent-lokalt\UNDERLAG-KUNDPROBLEM-2026-12-12.md
files_modified:
  - D:\snajp-push\STATUS.md
  - D:\snajp-push\GOALS.md
  - D:\snajp-push\snipe-leads.md
decisions_made: 3
open_threads: 7
handoffs_pending: []
priority_changes: true
status_updated: true
goals_updated: yes
next_session_focus: "Supportagentens vidareutveckling: läs det lokala underlaget, få Antons svar på frågorna i avsnitt 8, slå på och bygg ut lägesbilden"
session-state -->
