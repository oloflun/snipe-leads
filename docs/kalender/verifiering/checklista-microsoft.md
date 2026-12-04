# Checklista, Microsoft (Antons steg 6)

Planen 2026-12-04, del F0 steg 6. Två appregistreringar, en för test och en för
produktion, båda för flera organisationer. Utgivaren verifieras på produktionens.

## A. Entra-katalogen och domänen

- [ ] Logga in på entra.microsoft.com med ett **arbets- eller skolkonto** (inte ett
      personligt Microsoft-konto) i Snajps egen Entra-katalog. Finns ingen: skapa en.
- [ ] Kontot har rollen **Application Administrator** (eller Cloud Application
      Administrator) och tvåstegsverifiering påslagen.
- [ ] **Entra ID › Domain names › Add custom domain:** `snajp.se`. Kopiera TXT-posten
      och lämna den till agenten (inte hemlig). **S** sätter den med `scripts/loopia_dns.py`.
      Tryck Verify.
- [ ] Domänen verifierad (datum): `_______________`

## B. Appregistreringarna (görs två gånger: `Snajp (test)` och `Snajp`)

- [ ] **App registrations › New registration**
  - Name: `Snajp` (testet: `Snajp (test)`)
  - Supported account types: **Accounts in any organizational directory and personal
    Microsoft accounts** (personliga konton får ingen Teams-länk; Snajp väljer då
    telefon eller en fast länk, se planen del F)
  - Redirect URI, plattform **Web**: `https://[domän]/api/kalender/aterkomst/microsoft`
- [ ] **Authentication › Web › Redirect URIs**, lägg också till
  - `https://[domän]/api/auth/callback/microsoft-entra-id` (inloggningen)
  - `https://[domän]/kalender-for-it` (administratörens godkännande för organisationen)
  - testet också `http://localhost:3000/api/kalender/aterkomst/microsoft` och
    `http://localhost:3000/api/auth/callback/microsoft-entra-id`
- [ ] **API permissions › Add a permission › Microsoft Graph › Delegated:**
      `Calendars.ReadWrite`, `offline_access` (och inloggningens `openid`, `profile`,
      `email`, `User.Read`). Inga application permissions.
- [ ] **Certificates & secrets › New client secret**, två stycken med var sin
      beskrivning: `backend-kalender` och `web-inloggning`. Kopiera värdet direkt (det
      visas en gång) in i `api-key-setup`, inte i ett dokument.
- [ ] **Branding & properties:** namn, logotyp, Home page, Terms of service och Privacy
      statement ur `ansokan-svar.md`. **Publisher domain:** `snajp.se`.

| Variabel | Tjänst | Värde | Miljö |
|---|---|---|---|
| `KALENDER_MICROSOFT_KLIENT_ID` | api (backend) | Application (client) ID | development: testets; main: produktionens |
| `KALENDER_MICROSOFT_KLIENTHEMLIGHET` | api (backend) | Hemligheten `backend-kalender` | som ovan |
| `KALENDER_MICROSOFT_KLIENT_ID` | web | Samma Application (client) ID (sidan för IT-administratören; inte hemligt) | som ovan |
| `AUTH_MICROSOFT_ENTRA_ID_ID`, `AUTH_MICROSOFT_ENTRA_ID_SECRET` | web | Inloggningens värden, hemligheten `web-inloggning` | som ovan |

## C. Microsoft AI Cloud Partner Program (för verifierad utgivare)

Formuläret frågar efter (namn och adress ska stämma **exakt** med registreringen):

- [ ] Juridiskt namn: `_______________` (som hos Bolagsverket, etapp 1 steg 1)
- [ ] Organisationsnummer / registreringsnummer: `_______________`
- [ ] Adress: `_______________`
- [ ] Webbplats: `https://snajp.se`
- [ ] Primär kontakt: namn, telefon, e-post **på snajp.se** (etapp 1 steg 2)
- [ ] Logga in i Partner Center med samma arbetskonto som i Entra (rollen
      Account Admin eller MPN Admin i Partner Center krävs för verifieringen)
- [ ] Registreringshandlingar om Microsoft begär dem (registreringsbevis)
- [ ] Partnerkontot verifierat (datum): `_______________`
- [ ] **Partner ID (MPN ID):** `_______________`

## D. Verifiera utgivaren (steg 20, när C är godkänt)

- [ ] Produktionens appregistrering › **Branding & properties › Publisher verification ›
      Add MPN ID**: Partner ID ovan. Samtyckesrutan visar sedan en blå bock och
      utgivarens namn.
- [ ] Prövat: en användare i en testkatalog med standardinställningar kan samtycka själv,
      och länken på `/kalender-for-it` fungerar i en katalog där användarsamtycke är
      avstängt.
