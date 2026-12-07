# Överlämning till Anton: planen P1–P12 i development (2026-12-06)

Hela `docs/PLAN-BUDDY-2026-12-04.md` (P1–P12) och tilläggen A–E i `00-INSTRUKTION.md` är byggda,
granskade, rättade och inslagna i `development` genom PR #140 (merge `c41c5030`). Ingenting är släppt
till `main`, och en release kräver ditt ord.

## Vad som är gjort och sett

- **Migrationerna 186–205** kördes mot development av `migrera` (körning 47674238856). Kontrollsteget
  visar att ingen väntar. **Ingen av dem är körd mot main.** Kör dem mot main med torrkörning först,
  före mergen, när releasen görs.
- **CI** var grön på PR:en: Verify med databastesterna från noll på Postgres. Lokalt före mergen gick
  backend (8525) och roten (1846) igenom, och tsc gav 0 fel. Det enda som föll var de kända
  CRLF-nodtesterna.
- **Development svarar efter deployen.** `/api/health` gav `status ok` och `database ok`.
- **Genomklickningen gjordes bara i förhandsvisningen** (`/forhandsvisning/crm/...`) med syntetisk
  data, aldrig mot speglingen:
  - 35 vyer med drygt 400 knappar, flikar och paneler;
  - rollerna ägare, admin, säljare och läsare;
  - en tom insyn och adminytan.
  - Resultatet var 0 JS-fel och 0 misslyckade anrop.

## Inloggat i development (2026-12-06 kväll)

Testet loggade in med en riktig session och skrev bara ut status, sidrubrik och fel. Inga
skärmbilder togs och ingen kunddata visades. Det klickades bara läsande, inga knappar som kör
eller skickar.

- **Plattformsadmin:** hela adminytan och de gamla adminflikarnas omdirigeringar
  (`scripts/qa_vyer.mjs`), plus tre kundsidor och tre loggposter. Allt renderar utan JS-fel.
- **Kundbesök i Snajps egen arbetsyta:** 42 vyer i arbetsytan (leads, support, CRM, alla
  inställningar) gav 200 och inga fel.
- **Rättat:** knappen Öppna i Admin › Kunder startade besöket men lämnade admin på
  kundlistan med banderollen. Nu öppnas arbetsytan (`Skalet.tsx`, `12810504`), verifierat i development efter deployen.
- **Avregistreringen** svarar publikt. `/a/<kod>` renderar, GET svarar 303 och POST med
  `List-Unsubscribe=One-Click` svarar 200 även för en okänd kod.
- **Hjälprutan svarar 503 `hjalp_av` i development.** Skälet är din regel från 2026-11-30:
  development får hjälpens kund först på ditt ord (`scripts/snajps_egna_kunder.py` stannar
  där). Ska den slås på i development?
- **Kundrollen och rollerna säljare och läsare är inte testade inloggat.** QA-kontot
  `kund@example.com` finns inte i development längre, eftersom speglingen tar bort det.
  Att skapa det (`scripts/skapa_qa_kund.py --apply`) stoppades av behörighetsspärren och
  kräver Sebbes eller ditt ja. Säljare och läsare kräver dessutom inbjudna konton i samma
  arbetsyta.

## Vad som INTE är sett

- **Inloggat som kund i egen roll** (ägare, säljare, läsare). Se ovan.
- **Riktiga mejl.** Inget mejl är skickat eller mottaget. Avsändardomänen (P2) är inte köpt eller
  verifierad, och `SNAJP_AVSANDARDOMAN` är inte satt, så P2 får inte nå main före det (`DEPLOY.md`:
  Kundernas avsändare).
- **DKIM över List-Unsubscribe-huvudena** (P3, RFC 8058) är inte kontrollerad mot en riktig
  signatur.
- **Kaspr och LinkedIn/Apify** är byggda men avstängda. Ingen brytare är påslagen.
- **Nyhetssökningen** (`LEADS_HANDELSER_NYHETSSOK`) är av som standard och ännu inte mätt.

## Två små visuella saker, medvetet ej rättade

Sebbe bad om funktion före utseende.

- **Klockan i 390-läget** bryts under en avstängd Kör Iris-knapp.
- **Produkttabellen i mörkt läge** har ett rubrikband i fel ton.

## Frågor som väntar på dig

Koden gör i dag det som står vid varje fråga, och ett svar ändrar det. Hela resonemanget står överst
i respektive fil.

| Paket | Frågor (fil) | Det viktigaste |
|---|---|---|
| P1 | `p1.md` § Öppen fråga | Ska alla roller utom läsaren få ändra företagsnamn och policylänk, eller bara ägaren? |
| P2 | `p2.md`, 8 frågor | Mejlvalets ifyllnad för befintliga kunder (186), svarsadress utan kod med aktiv inkorg, säljare som kopplar inkorg, dagstak utan andel per kund, rutan som täcker hela CRM:et, kalenderinbjudans arrangör, DMARC/SPF vid vidarebefordran |
| P3/P4 | `p3.md`, `p4.md` | Engelsk fot, DKIM över huvudena, Fråga Snajp-knappen, testläget som ärende |
| P6 | `p6.md`, T1–T5 | Ska sparat A/B gå före produktens test? Hur räknas möten? Synken main → development för de nya tabellerna |
| P7 | `p7.md`, 5 frågor | Var luckorna står, okända produktnamn, citat eller modelltext i direkta tillägg (`KB_SALJ_DIREKT_TILLAGG`) |
| P8 | `p8.md`, 4 frågor | Efterkontrollen syns bara för plattformsadmin, Umeå Webdesign och Alunix (behandlas som härledd ur webbedömningen). Är det rätt? |
| P9 | `p9.md`, 3 frågor | Nyhetssökningen står av tills den mätts. Vem ser hämtningens utfall? Namn i rubriker |
| P10 | `p10.md`, 4 frågor | Provkörningar i development ser inte den skyddade listan. Skyddade listor gallras aldrig. Flaggorna `SUPPORTATKOMST_KRAVS` och `SNAJP_ADMIN_KRAVER_TVAFAKTOR` |
| P11 | `p11.md`, fråga 0–6 | **Är CRM:et gemensamt för hela teamet?** I dag räknas `member` som admin. Leads utan produkt, vem som ändrar ansvarig, inbjudan från plattformens adress |
| P12 | `p12.md`, `p12-policyutkast.md` | Kaspr-avtalet och policyn före påslag. Provet i development rör speglade kunders leads. Lagringstid för dolda leads |

## Inför en release till main

1. Ditt uttryckliga ja.
2. `python scripts/railway_migrate.py --env main`, först som torrkörning och sedan `--apply`, för
   186–205.
3. P2:s avsändardomän ska vara verifierad innan utskick via Snajp-adresser kan slås på i main.
4. `LEADS_HANDELSER_NYHETSSOK`, Kaspr och LinkedIn ska förbli av tills du sagt annat.
