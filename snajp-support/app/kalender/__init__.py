"""Kalendern (planen 2026-12-04, del F och H).

- `vy`: kalendervyns poster (del H). Läser bara Snajps egna data.
- `leverantor`: gränssnittet mot en kalenderleverantör, och registret över
  vilka som är påslagna i miljön. Tre genomföranden: `microsoft` (Graph),
  `google` (Calendar API) och `pahittad` (tester, lokal stack och
  förhandsvisningen).
- `flode`: inloggningsflödet med PKCE och ett signerat, tidsbegränsat
  tillstånd bundet till kund och användare.
- `koppling`: kopplingarna, åtkomsten med förnyelse under lås, läget
  behöver kopplas om, frånkopplingen och upptagen tid.
- `utskick`: den ENDA modulen som skapar, flyttar eller ställer in en
  händelse med deltagare (INV-MOTE-001).
- `avlasning`: läser av Snajps egna händelser för aktiva möten var femtonde
  minut.

Vad som aldrig händer: Snajp läser inga ämnen, inga deltagare och ingen text
ur användarens andra möten, bara när användaren är upptagen. Inget ur
kalendern skickas till en språkmodell; tiderna väljs av kod.

Paketets `__init__` importerar ingenting, så att `app.kalender.vy` kan läsas
utan att leverantörerna laddas.
"""
