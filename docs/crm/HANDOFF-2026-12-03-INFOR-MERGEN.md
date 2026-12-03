# Handoff 2026-12-03: inför mergen av PR 120 och PR 131

> **Ersatt samma dag av [`HANDOFF-2026-12-03-STEG-7.md`](HANDOFF-2026-12-03-STEG-7.md).** Växlingen per kund
> med flaggor (§ 4 nedan), adresserna under `/crm` och `/demo/bara-leads` finns inte längre: det nya
> gränssnittet ligger på `/dashboard` och `/admin`, och PR 120 stängs. Läs den nya filen. Den här står kvar
> som historik.

**Från:** Antons session (Claude), 2026-12-02 kväll till 2026-12-03.
**Till:** Anton, Sebbe och nästa agent. Läs § 1 till § 5 före mergen.
**Utgångsläge:** grenen `crm-arbete`. PR 120 (mot `crm`) och PR 131 (mot `main`) har samma källgren och
samma topp, så de bär exakt samma kod. Föregående handoff: `docs/crm/HANDOFF-2026-12-02-TILL-ANTON.md`.

---

## 1. Läget, verifierat 2026-12-03

| Vad | Läge |
|---|---|
| Commits på `crm` eller `main` som saknas i `crm-arbete` | 0 och 0 |
| Migrationer i releasen | inga (169 och 170 ligger redan i `main`) |
| Hela typkontrollen | 0 fel |
| `npm test` | 995 av 995 |
| `pytest tests` i roten (med invarianterna) | 1 496 gröna, 119 överhoppade |
| Backendens hela svit | 5 434 gröna, 103 överhoppade |
| `python scripts/crm_forkontroll.py` | grön |
| Kört inloggat mot en riktig backend | **ingenting av `/crm`** |
| Flaggor satta i någon miljö | inga |

`development` har 22 commits som varken finns i `main` eller i `crm-arbete` (chattwidgetens stabilitet,
PR 129 och 130). De följer inte med i den här releasen. När de släpps till `main` blir det konflikt i
`.github/workflows/verify.yml` och `docs/BESLUT.md` (prövat med `git merge-tree`).

---

## 2. Det som byggdes i den här omgången

Varje del: en Opus-byggare utan egna agenter, orkestratörens bildgranskning (1440 ljust och mörkt, 390),
och för adminytan, växlingen, demon och rutans logik en oberoende granskare vars fynd är rättade.

| Del | Var | Commits |
|---|---|---|
| Adminytan: översikt, kunder med fyra flikar, paket, logg med stegspår (5.14 till 5.18) | `app/crm/admin/`, `components/crm/app/admin/` | `cd415f6f` |
| Kvitton: översikt, lista, assistent (5.13) | `app/crm/kvitton/`, `components/crm/app/kvitton/` | `cd415f6f`, `a8707178` |
| Backenden: webbpoolen röjs inte i listhuvud och kopior, sändlås på supportsvar | `snajp-support/app/leads/webbpool.py`, `api/drafts.py` | `c9c9b53f` |
| Växlingen bakom flaggor för hela appen och för plattformsadmin (6.1) | `lib/vaxling.ts`, `lib/vaxling-server.ts`, sidorna under `app/admin` | `ac543893` |
| Demon efter Antons fyra svar (5.22) | `app/demo/`, `lib/demo/`, `snajp-support/app/demoforfragan.py` | `ac543893`, `b8ecd676` |
| Rutan för det som pågår, och widgeten i översikterna | `components/crm/app/pagar/`, `lib/crm/pagar.ts` | `ac543893`, `9310a6d6`, `b8ecd676` |
| Demobannern på `/demo`, gitleaks-raden | `components/crm/app/Banderoll.tsx`, `.gitleaksignore` | `c0fb5c77`, `98b1961d` |

Besluten står i `docs/BESLUT.md` (posten 2026-12-03, med Antons ord ordagrant).

**Dubbelarbete som togs bort:** inloggningen och onboardingen byggdes av både Sebbes och Antons session
samma kväll. Sebbes version (granskad och inkopplad) står kvar; vår är borttagen (`8b8b2c75`).

---

## 3. Det granskarna hittade, som inte syntes i förhandsvisningen

Värt att känna till, eftersom samma sorts fel kan finnas i delar som inte fått en oberoende granskare.

1. **Demolänken på Admin-översikten läste en väg som backenden tagit bort** (SEC-08). Förhandsvisningen
   svarade fortfarande på den. Inloggat hade kortet gett fel varje gång.
2. **Stegspåret sa att varje lyckad supportkörning stoppades av en kodgrind.** Regeln läste vilken post som
   låg sist, inte grindens utfall.
3. **Flytt till main visade kundens mejl utan ett loggat kundbesök.**
4. **Raderingsskriptet för GDPR matchade delsträngar**, så en begäran från `a@b.se` träffade `anna@b.se`.
5. **Adminens omdirigering satt i en layout**, som Next inte renderar om vid klick.
6. **En pausad körning fick rutan att fråga servern var tredje sekund.**
7. **Den publika demons kod bar exempeldata för webbplatsbedömningen** (fanns före omgången).

Ingen oberoende granskare har gått igenom **Kvitton** eller Sebbes steg efter 2026-12-02 med de här ögonen.

---

## 4. Efter mergen: ordningen

**Mergen.** PR 120 först (crm-sidan uppdateras, utan databas, så att allt går att se), sedan PR 131.
Beskrivningen i PR 131 är omskriven så att den säger vad releasen bär.

**Direkt efter releasen till `main`, i den här ordningen** (detaljerna i handoffen 2026-12-02 § 4):

1. Kontrollera att jobbet `migrera` inte hade något att köra, och att web och api startade.
2. `LEADS_AUTOPILOT=1` på api. Lista först vilka arbetsytor som har autopiloten på.
3. Gå igenom `/crm` som testkunden `testkund-29ba1597`. Två utkast till riktiga bolag väntar där och får
   aldrig godkännas.
4. `python scripts/snajp_malgrupp.py --env main` och `python scripts/provperiod_i_utkast.py --env main`.

**Växla en arbetsyta till det nya gränssnittet** (först när punkt 3 är grön):

1. `CRM_FOR_KUNDER=1` på web i `main`.
2. Admin › kunden › Gränssnitt: slå på "Snajp CRM som arbetsyta". En kund i taget.
3. Valfritt: `CRM_NYA_KUNDER=1` (nya kunder börjar i det nya).
4. Separat: `CRM_FOR_ADMIN=1` för plattformsadmin.

**Backa:** slå av kundens knapp (gäller när kunden laddar om sidan eller loggar in igen), eller ta bort
variabeln (backar alla). Bara värdet `1` räknas som på.

---

## 5. Det som väntar på Anton

1. **"Testkund får egen/separat vy utifrån vald produkt."** Byggt som en öppen demo per produkt
   (`/demo/bara-leads`, `/demo/bara-support`). Ingen marknadssida länkar dit. Menade du den öppna demon,
   den inloggade testkunden, eller båda?
2. **Demon visar en körning som pågår.** Beslutet 2026-11-09 sa att ingen demokörning ska stå som
   pågående; beställningen 2026-12-03 ber om att en pågående körning syns. Den står kvar.
3. **`lan` på vanliga listrader** döljs för kunder utan rätten, också när det är bolagets eget län.
4. **Kvittons tre delar** som kräver ditt ord: SIE4-export, avstämning, den äldre bokföringschatten.
5. **Dagens app har samma demolänksfel** som punkt 1 i § 3 (`components/leads/IrisErbjudanden.tsx`). Inte
   rört. Försvinner för växlade kunder.
6. **Gallring av demoförfrågningarna:** varken `demo_requests` eller ärendena gallras. Kräver en frist och
   en migration (delete-rätt för jobbet).
7. Allt i handoffen 2026-12-02 § 4 står kvar (Att göra i menyn, notismejlen, kundbesökets spärrar,
   kostnaden i kronor, veckonumren från 2026-12-28).

---

## 6. Inte verifierat, och kända luckor

- **Inloggat:** ingenting av `/crm`. Grindarna på servern, serveråtgärderna, omdirigeringarna och
  demoförfrågans väg (`after()` i Next 16 på Railway) är lästa i koden och prövade med tester.
- **Demoförfrågningar som sparas utan notis** (fem fall): master-nyckeln saknas i Next; backenden nås
  inte inom 4 s; databasen faller när ärendet skrivs och mejlinställningen saknas; taket nått (ett larm
  i timmen); Next startar om innan `after()` kört. Hitta raderna för hand:

  ```sql
  select d.id, d.created_at, d.namn, d.foretag, d.epost, d.kalla from public.demo_requests d
  where not exists (select 1 from public.plattformsarenden p
    where p.rapportor_user_id = 'ee0374f1-32ce-5f2b-b818-00075599199f'
      and position(lower(E'\nE-post: ' || d.epost || E'\n') in lower(E'\n' || p.hande || E'\n')) > 0
      and p.created_at between d.created_at - interval '1 hour' and d.created_at + interval '1 hour')
  order by d.created_at desc;
  ```
- **Webbplatsbedömningen i demons kod:** exempeldatan är borta ur demon, men komponenterna demon delar
  med appen (`LeadPanel`, `KorningVy`, `ListaVy`, `lib/crm/iris/webb.ts`) bär fortfarande fältnamnen för
  sin grindning. Ingen bedömning följer med; namnen gör det.
- **SQL-villkoret i `scripts/gdpr_radera.py`** är prövat genom sin Python-motsvarighet, inte mot Postgres.
- **Kvar i dagens app, utan motsvarighet i det nya:** `/dashboard/assistant`, inloggningen och
  onboardingen (CRM-formen finns bara i förhandsvisningen), kundportalen `support-webb`.
- **Bilderna** från omgången ligger i `docs/crm/bilder/fas5/` (513 till 516, 518-demo) och `fas6/`.

---

## 7. Fällor från den här omgången

- **Två sessioner på samma gren byggde samma steg.** Kommentaren i PR:en räckte inte: den andra sessionen
  hade redan börjat. Hämta grenen före varje start av en byggare, inte bara vid sessionsstart.
- **Byggare som inte kan köra typkontrollen lämnar fel efter sig.** Minnet låg kring 4 GB, och byggarna
  hoppade över `tsc`. Orkestratörens körning fann två anrop till en omdöpt funktion som alla tester missat.
  Kör alltid hela typkontrollen själv före commit.
- **Designhooken länkar om `node_modules/gsap` och `lenis`** vid varje prompt, och då svarar varje sida 500.
  Byt länkarna mot kopior före varje bildomgång.
- **Bilder på höga sidor** tas med hög fönsterhöjd (innehållet rullar i en inre yta, så `full_page` ger
  bara fönstret), och sidofältets beteende måste ses i låga fönster (1280x720), inte bara 1440x900.
- **Git Bash skriver om adresser som börjar med `/`** till filsökvägar: kör bildskripten från PowerShell.
