# Session Log — 2026-12-13

## Session Summary
Railway-räkningen förklarades: spegelsynkens läsning av körningshistoriken höll Postgres minne på cirka 1,5 GB i båda miljöerna, vilket fördubblade kostnaden. Synken byggdes om så att den jämför på stämpeln, med samma plan i alla 70 tabeller mot riktig data (`d372da27`). Anton fick en kostnadskalkyl för 5 och 10 kunder, och hans regel om att väga varje ändring mot driftkostnaden står nu i projektinstruktionerna, tillsammans med mätverktyget `scripts/railway_kostnad.py` (`275831a1`).

## What Changed

### Files Created
- `D:/snajp-push/scripts/railway_kostnad.py` — Railways kostnad per miljö och tjänst, och minnet över tid. Bara läsning.
- `D:/snajp-push/tests/test_railway_kostnad.py` — test av omräkningen till USD.
- `D:/snajp-push/HANDOFF-2026-12-13-KOSTNAD.md` — handoffen. Den pekar på supportarbetet och det lokala underlaget med kundproblemen.

### Files Modified
- `D:/snajp-push/scripts/railway_synk.py` — tunga tabeller jämförs på `synk_andrad_at`. Flaggan `--fullstandig` är ny.
- `D:/snajp-push/tests/test_railway_synk.py` — sex nya tester.
- `D:/snajp-push/CLAUDE.md`, `D:/snajp-push/AGENTS.md` — regeln om driftkostnad.
- `D:/snajp-push/docs/BESLUT.md` — två beslut 2026-12-13: synken och kostnadsregeln.
- `D:/snajp-push/STATUS.md`, `D:/snajp-push/snipe-leads.md` — läget.

### Files Moved/Deleted
- Inga.

## Decisions Made
- **Synken jämför på stämpeln (Anton):** innehållet läses bara där stämplarna skiljer sig. Skälet är att samma stämpel på båda sidor betyder samma rad, eftersom triggern stämplar varje skrivning och synken kopierar mains stämpel. Utan påslagen trigger läses hela tabellen.
- **Kostnadsregeln (Anton):** varje ändring vägs mot sin driftkostnad före commit. Det som kan växa utan tak, eller öka med mer än cirka 100 kr i månaden, tas upp med Anton före push.

## Context & Discussion
- Railway stängde Snajp 2026-12-12 21:38–22:21 vid Hobby-planens tak på 50 USD. Anton höjde taket och uppgraderade till Pro.
- Railways styckpris är detsamma på Hobby och Pro, så kostnaden hänger på minnet, inte på planen.
- Kalkylen: Railway ligger på cirka 22–38 USD i månaden upp till 10 kunder. Språkmodellen kostar cirka 450 kr per kund och månad vid normal användning. Vertex-taket på 8 000 kr slår i vid 10 kunder med hög användning.
- Tillståndet för supportåtkomst: spärren `SUPPORTATKOMST_KRAVS` är avslagen, och 0 kunder har öppnat åtkomst.

## Open Threads
- Nästa agent vidareutvecklar supportagenten enligt `HANDOFF-2026-12-12-SUPPORTAGENTEN.md` och det lokala underlaget `C:\Users\Anton L\snipe-leads\docs\supportagent-lokalt\UNDERLAG-KUNDPROBLEM-2026-12-12.md`.
- Anton mergar en release-PR till main, så att synkrättningen börjar gälla. Därefter mäter agenten minnet med `railway_kostnad.py minne`. Startar om development själv, och main först efter Antons ja.
- Anton höjer Vertex-taket till cirka 15 000 kr innan kundantalet närmar sig 10.
- P10-provet med den skyddade kundlistan körs om när testkunderna har en profil.
- Anton avgör när spärren för supportåtkomst slås på.

## Cross-Project Handoffs
None this session.

## Current State After This Session
`development` (`275831a1`) ligger tre commits före `main`, och alla har grön Verify. Synkrättningen och kostnadsregeln väntar på Antons release. Snajp är uppe på Pro-planen och kostar cirka 43 USD de senaste 30 dygnen. Det väntas sjunka mot cirka 22 USD när synken gått ut. Nästa session tar upp supportagenten. Handoff: `HANDOFF-2026-12-13-KOSTNAD.md`.

<!-- session-state
date: 2026-12-13
type: drift och kostnad
files_created:
  - D:/snajp-push/scripts/railway_kostnad.py
  - D:/snajp-push/tests/test_railway_kostnad.py
  - D:/snajp-push/HANDOFF-2026-12-13-KOSTNAD.md
files_modified:
  - D:/snajp-push/scripts/railway_synk.py
  - D:/snajp-push/tests/test_railway_synk.py
  - D:/snajp-push/CLAUDE.md
  - D:/snajp-push/AGENTS.md
  - D:/snajp-push/docs/BESLUT.md
  - D:/snajp-push/STATUS.md
  - D:/snajp-push/snipe-leads.md
decisions_made: 2
open_threads: 5
handoffs_pending: []
priority_changes: false
status_updated: true
goals_updated: "skipped -- drifträttning och regel, delmålen orörda"
next_session_focus: "Vidareutveckla supportagenten enligt HANDOFF-2026-12-12-SUPPORTAGENTEN.md och UNDERLAG-KUNDPROBLEM-2026-12-12.md"
session-state -->
