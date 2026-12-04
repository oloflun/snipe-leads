# Checklista, etapp 1: bolaget, brevlådan, domänen och Search Console (Antons steg 1 till 4)

Planen 2026-12-04, del F0 etapp 1. Kan börja dag ett och går parallellt. Agenten
skapar inga konton och läser inga värden; där det står **S** gör agenten resten när
Anton är klar.

## Steg 1. Bolagsformen och bolagsuppgifterna (A)

Den längsta ledtiden, och den Microsoft prövar (namn och adress ska stämma exakt).

- [ ] Beslut: enskild firma eller aktiebolag. (En enskild firmas organisationsnummer
      är ägarens personnummer. Om Microsoft godtar en enskild firma som utgivare är inte
      utrett; ett tidigt försök i partnerregistreringen ger svaret.)
- [ ] Registrerat namn, exakt som hos Bolagsverket: `_______________`
- [ ] Organisationsnummer: `_______________`
- [ ] Postadress (gatuadress, postnummer, ort): `_______________`
- [ ] Dataskyddsadress på snajp.se (ersätter platshållaren `[integritet@snajp.se]`): `_______________`
- **S:** för in dem i `lib/bolag.ts` (`BOLAG.orgnr`, `BOLAG.postadress`, `DATASKYDD_MEJL`),
  så att sidfoten och integritetspolicyn visar dem.

## Steg 2. En läst brevlåda på snajp.se (A)

- [ ] Adress för kontaktpersonen hos Microsoft (verifieringsmejlen går dit), på bolagets
      domän: `_______________`
- [ ] Supportadress på samtyckesskärmarna (kan vara samma): `_______________`
- [ ] Bekräftat att brevlådan läses (skicka ett provmejl och svara).

## Steg 3. Produktionens app på egen domän (A, sedan S)

Återanropen måste ligga på en domän Snajp kan verifiera; Railways adress går inte.

- [ ] Beslut: vilken adress produktionen ska nås på (förslag i `DEPLOY.md`: `www.snajp.se`).
- **S:** kontrollerar läget hos Railway, sätter DNS-posten med `scripts/loopia_dns.py`
  och sätter `SITE_URL` (webben) och `PUBLIK_BAS_URL` (backenden) till samma adress.
  Kräver Loopias API-användare (DEPLOY.md § DNS hos Loopia).

## Steg 4. Search Console (A, sedan S)

- [ ] Logga in i Google Search Console med **det konto som ska äga Google-projekten**.
- [ ] Lägg till egendomen som **domänegendom**: `snajp.se`.
- [ ] Kopiera TXT-posten Google visar och lämna den till agenten (den är inte hemlig).
- **S:** sätter TXT-posten med `scripts/loopia_dns.py`. Anton trycker Verifiera.
- [ ] Verifierad (datum): `_______________`

När steg 1 till 4 är klara: checklista-google.md och checklista-microsoft.md.
