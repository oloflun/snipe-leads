# Läget per paket

Uppdateras när ett paket är klart. Nyaste raderna sist.

| Paket | Läge |
|---|---|
| P1 Redo att skicka | byggt i buddy/spar-a 2026-12-05, åtta steg. Granskningens fynd och orkestratörens bildfynd rättade 2026-12-06 (`p1.md`), med bilder i 1440 och 390, ljust och mörkt, svenska och engelska. Rättningarna ligger som en commitserie utanför git (beads-hooken stoppar varje commit) och väntar på Sebbes ja; därefter granskning och merge till development |
| P2 Avsändare, svar, mejlval | byggt i buddy/spar-a 2026-12-05, tio steg med tillägg A (`p2.md`). Granskningens fynd 1–20, småsakerna och bildfynden B1–B9 rättade 2026-12-06, ett steg per fynd med test först, och committade. Andra rättningsrundan (fem punkter och fem småsaker) rättad och committad samma dag; åtta frågor till Anton överst i `p2.md`. Därefter granskning och merge till development. Migration 186 är inte körd i någon miljö. Får inte nå main innan avsändardomänen är köpt, verifierad och `SNAJP_AVSANDARDOMAN` satt (`DEPLOY.md`: Kundernas avsändare). Inget sett inloggat mot en riktig miljö, inget riktigt mejl skickat eller mottaget |
| P3 Avregistrering | byggt i buddy/spar-a 2026-12-06, tre steg (`p3.md`): raden "Vill du inte få fler mejl från oss? Klicka här" med `/a/<kod>` (16 tecken), sidan `/a/<kod>`, List-Unsubscribe och ett klick som POST. Gamla länkar gäller. Väntar på granskning. |
| P4 Hinder når Snajp | byggt i buddy/spar-a 2026-12-06, tre steg (`p4.md`): ett plattformsärende per kund, krav och dygn när ett utskick stoppas av ett krav, listan Stoppade utskick i Admin › Felrapporter, och Fråga Snajp i felraden. Väntar på granskning. |
| P5 Autopiloten | Antons hand (variabeln i main). Kolumnen i Admin (tillägg E): väntar |
| P6 Produkten som projekt | väntar |
| P7 Kunskapsbas för säljaren | väntar |
| P8 Efterkontrollen | väntar |
| P9 Händelser, Apify | väntar |
| P10 Isolering | väntar |
| P11 Roller och insyn | väntar |
| P12 Kaspr, avstängt | väntar |

**2026-12-06 kväll:** samtliga paket P1–P12 och tilläggen A–E är inslagna i `development` via PR #140 (`c41c5030`); migrationerna 186–205 körda i development, inga i main. Genomklickning i förhandsvisningen utan fel; inloggat, riktiga mejl och DKIM osedda. Frågorna till Anton samlade i `03-OVERLAMNING-TILL-ANTON-2026-12-06.md`. Release till main väntar på Antons ord.
