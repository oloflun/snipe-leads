# Filmens manus (Googles granskning, och som underlag hos Microsoft)

Planen 2026-12-04, del F0 steg 14. Googles krav som manuset är skrivet mot: hela
flödet på engelska, samtyckesskärmen med appens namn, **adressfältet med klientens
id synligt**, och hur varje begärd behörighet används i appen. Filmen läggs upp
olistad på YouTube (steg 15, Antons).

**Förutsättningar före inspelningen**

- Produktionens Google-projekt (det som granskas) och dess klient, inte testprojektets:
  filmen ska visa just den klient som ansökan gäller.
- En testarbetsyta med **bara påhittade data**, aldrig `development` (som speglar
  produktionen). Arbetsytan får inte vara i testläge, annars är Kalender låst.
- Språket i Snajp satt till engelska. Webbläsaren i ett rent fönster utan tillägg,
  zoom 100 %, upplösning 1920 × 1080.
- Ett Google-konto för inspelningen, med en händelse i morgon kl. 10–11 som syns
  som upptagen (scen 6) och inget annat i kalendern som visar personuppgifter.
- Ett påhittat lead i arbetsytan med en adress du själv läser, som "svarar" i scen 6.

**Berättarröst eller textning på engelska.** Texten nedan är förslaget.

| # | Bild | Text (engelska) | Behörighet som visas |
|---|---|---|---|
| 1 | Startsidan snajp.se, sedan inloggningen | "This is Snajp, a sales and support assistant for small businesses. I sign in to my workspace." | – |
| 2 | Inställningar › Kontot › Calendar. Tryck Connect Google Calendar | "Under Settings, Calendar, each user can connect their own calendar." | – |
| 3 | Upplysningen "What Snajp may do in your calendar" i sin helhet, och listan What Snajp may do med calendar.freebusy och calendar.events.owned. Peka på länken till integritetspolicyn | "Before anything is shared, Snajp explains what it will read and create: when I am busy, and the meetings it books for me. It never reads subjects or attendees of my other meetings." | båda, i klartext |
| 4 | Tryck Continue to sign-in. Googles kontoväljare och samtyckesskärm. **Zooma in på adressfältet** så att `client_id=` syns tydligt i minst två sekunder. Visa appens namn Snajp och de två behörigheterna på samtyckesskärmen | "Google shows the consent screen for Snajp. The client ID is visible in the address bar. I allow the two permissions." | båda, Googles egen text |
| 5 | Tillbaka i Snajp: "The calendar is connected." och kontots adress | "I am back in Snajp, and the connection is active." | – |
| 6 | Delad skärm: Google Kalender bredvid Snajp. I kalendern syns upptagen tid i morgon 10–11. I Snajp öppnas ett leads svar och Iris svarsutkast med tre tidsförslag; inget förslag ligger i morgon 10–11 | "When a lead wants to meet, Iris suggests times. Snajp reads only when I am busy, so no suggestion overlaps my booked time." | calendar.freebusy |
| 7 | Leadet tackar ja till en tid (svarsmejlet), Snajp föreslår en bekräftelse; tryck Approve and send. Byt till Google Kalender: mötet finns med Meet-länk och leadet som deltagare | "A person approves the confirmation. Snajp creates the meeting in my calendar with a Meet link, and the invitation goes to the lead from my calendar." | calendar.events.owned |
| 8 | I Google Kalender: öppna händelsen och visa att leadets svar uppdateras (efter avläsningen syns mötet som accepterat i Snajp). Visa en flytt i kalendern och att Snajps möte visar den nya tiden | "Snajp reads back only the event it created, to see whether the lead accepted or the time changed." | calendar.events.owned |
| 9 | Inställningar › Calendar › Disconnect, bekräfta. Visa "access is revoked at the provider". Visa myaccount.google.com › Security › Third-party apps där Snajp inte längre står | "I can disconnect at any time. Snajp deletes its keys and revokes the access at Google." | – |
| 10 | Integritetspolicyns avsnitt The calendar connection, inklusive meningen om Google API Services User Data Policy och Limited Use | "The privacy policy describes the calendar connection and our Limited Use commitment." | – |

**Det som INTE får synas:** riktiga kunders data, development-miljön, andra möten med
ämnen, och adressfält med en annan klient än den som ansökan gäller.

**Genomgång före inspelningen (S, lokalt):** `KALENDER_PAHITTAD=1` och
`scripts/lokal_stack.py` visar scen 2–5 och 9 med den påhittade leverantören. Scen 4,
6–8 kräver testprojektets riktiga klient och spelas in mot produktionens klient när
den finns.

**Inspelning gjord:** [fylls i: datum, YouTube-adress (olistad)] — förs också in i
`ansokan-logg.md`.
