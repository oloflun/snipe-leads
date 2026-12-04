# Sidan för kundens IT-administratör

Planen 2026-12-04, del F0 steg 17. Sidan finns i två former:

- **Publik sida:** `/kalender-for-it` (`app/kalender-for-it/`), utan inloggning, på
  svenska och engelska. Länkas från Inställningar › Kalender (För er IT-administratör).
- **Hjälpartikel:** "Snajp CRM: kalendern och er IT-administratör" i
  `snajp-support/app/tenants/snajp_hjalp_crm.py`.

**Texten bor i `lib/crm/kalender-for-it.json`** (båda språken). Ändra den där, inte här.
`tests/test_kalender_dataskydd.py` prövar den mot hjälpens spärr (INV-HJALP-003: inga
källsökvägar, interna ändpunkter, miljövariabelnamn, tabellnamn eller kundnamn).

## Vad sidan säger, i korthet

1. Vad kopplingen gör: den anställdes egen kalender, upptagen tid och Snajps egna möten,
   inga ämnen eller deltagare i andra möten, ingenting till en språkmodell.
2. **Microsoft 365:** Snajp begär `Calendars.ReadWrite` och `offline_access` (delegerade),
   inget annat. En administratör (Cloud Application Administrator eller Global
   Administrator) godkänner för hela organisationen med länken
   `https://login.microsoftonline.com/organizations/v2.0/adminconsent?client_id=<id>&scope=https://graph.microsoft.com/.default&redirect_uri=<domän>/kalender-for-it`.
   Sidan bygger länken när webben har `KALENDER_MICROSOFT_KLIENT_ID`; annars står det
   vart man skriver. `.default` betyder de behörigheter appregistreringen har, alltså
   också inloggningens (`openid`, `profile`, `email`, `User.Read`).
3. **Google Workspace:** Snajp begär `calendar.freebusy` och `calendar.events.owned`. En
   administratör som spärrar okända appar lägger till Snajp som betrodd i
   administratörskonsolen (Säkerhet › Åtkomst och datakontroll › API-kontroller ›
   Hantera åtkomst för tredjepartsappar) med klient-id:t som sidan visar när webben har
   `KALENDER_GOOGLE_KLIENT_ID`.
4. Läget: byggd men inte granskad av Google eller verifierad hos Microsoft.

## Inte prövat

Länken för administratörens godkännande och vägen i Googles administratörskonsol är
skrivna ur leverantörernas dokumentation, inte prövade mot en riktig katalog. Prövas i
checklista-microsoft.md steg D och när Googles granskning är klar.
