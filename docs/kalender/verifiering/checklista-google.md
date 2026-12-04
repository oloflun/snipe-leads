# Checklista, Google Cloud (Antons steg 5)

Planen 2026-12-04, del F0 steg 5. Två projekt: ett för test (testläge, namngivna
testanvändare, används lokalt och mot en testkund) och ett för produktionen, som är det
som granskas. Ingen ändring under bygget rör då det granskade projektet.

Gör allt inloggad med kontot som äger domänegendomen i Search Console (etapp 1 steg 4).

## Båda projekten

- [ ] **Skapa projektet.** Namn: `snajp-kalender-test` respektive `snajp-kalender`.
- [ ] **APIs & Services › Library:** slå på **Google Calendar API**.
- [ ] **Google Auth Platform › Branding** (samtyckesskärmen), värdena i `ansokan-svar.md`:
  - App name: `Snajp`
  - User support email: brevlådan från etapp 1 steg 2
  - App logo: 120 × 120 px PNG
  - Application home page, privacy policy, terms of service: `https://[domän]/`,
    `/integritetspolicy`, `/villkor`
  - Authorized domains: `snajp.se`
  - Developer contact: `[FYLLS I]`
- [ ] **Audience:** User type **External**. Testprojektet: Publishing status **Testing**,
      lägg till testanvändarna (högst 100; kopplingen slutar gälla efter sju dagar, och
      Snajp visar då "Kalendern behöver kopplas om"). Produktionsprojektet: lämnas i
      Testing tills filmen är inspelad (steg 19).
- [ ] **Data access › Add or remove scopes:** lägg till exakt
  - `https://www.googleapis.com/auth/calendar.freebusy`
  - `https://www.googleapis.com/auth/calendar.events.owned`
  - (inloggningens `openid`, `email`, `profile` om webbens inloggning använder samma projekt)
- [ ] **Läs klassningen** av de två kalenderbehörigheterna i listan (känslig eller
      begränsad) och skriv den här: freebusy `____`, events.owned `____`. Är någon inte
      känslig blir granskningen mindre.
- [ ] **Clients › Create client**, två stycken, typ **Web application**:
  1. **Webben (inloggning):** Authorized redirect URI
     `https://[domän]/api/auth/callback/google` (testprojektet också
     `http://localhost:3000/api/auth/callback/google`).
  2. **Backenden (kalendern):** Authorized redirect URI
     `https://[domän]/api/kalender/aterkomst/google` (testprojektet också
     `http://localhost:3000/api/kalender/aterkomst/google`).

## Värdena till miljöerna

Lägg in med skillen `api-key-setup` (värdet via stdin, aldrig i en terminalrad eller ett
mejl). Agenten läser dem aldrig.

| Variabel | Tjänst | Värde | Miljö |
|---|---|---|---|
| `KALENDER_GOOGLE_KLIENT_ID` | api (backend) | Backendklientens Client ID | development: testprojektets; main: produktionens |
| `KALENDER_GOOGLE_KLIENTHEMLIGHET` | api (backend) | Backendklientens Client secret | som ovan |
| `KALENDER_GOOGLE_KLIENT_ID` | web | Samma Client ID (visas på sidan för IT-administratören; inte hemligt) | som ovan |
| `AUTH_GOOGLE_ID`, `AUTH_GOOGLE_SECRET` | web | Webbklientens värden (inloggningen, finns redan som variabelnamn i `lib/auth.ts`) | som ovan |

**Development speglar produktionen.** Där kopplas ingen riktig kalender: spegelmarkören
stoppar varje inbjudan. Testprojektets klient används lokalt (`scripts/lokal_stack.py`)
och mot en testarbetsyta.

## Det som fryses före ansökan (steg 19)

Appens namn, logotyp, startsidans adress, policyns adress och återanropen. En ändring
efter godkännandet ger en ny granskning; en ny behörighet prövas först i testprojektet.

- [ ] Klassning läst och ifylld ovan
- [ ] Filmen inspelad mot produktionens klient (`filmmanus.md`)
- [ ] Ansökan skickad (datum i `ansokan-logg.md`)
