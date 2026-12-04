# Steg 7 A: det nya gränssnittet tar över `/dashboard` och `/admin`

**Beställare:** Anton, 2026-12-03. Hans ord: "viktigt här är att befintliga /dashboard och /admin ska
ersättas helt av det nya CRM:et utan separat /crm prefix, med ALLA flikar från den befintliga appen,
inklusive Admin-översikt". Orkestratörens förslag, som han godkände med "Bygg allting enligt dina förslag":
de inre adresserna följer menyns ord, gamla adresser leder vidare, alla kunder byter samtidigt utan
flaggor per kund, och en enda nödbroms visar det gamla en release till.

**Du är byggaren.** Du delegerar inte till egna agenter. Du gör inga git-skrivningar (ingen add, commit,
push, stash, checkout; filer flyttas med vanliga filoperationer). Du startar ingen utvecklingsserver, kör
inte `tsc`, `next build` eller `next dev` (maskinen har för lite minne: orkestratören kör typkontrollen).
Du får köra enskilda nodtester (`node --test --import tsx <fil>` eller som `package.json` gör det) och
enskilda pytest-filer, en process i taget.

Läs först, i den här ordningen: `docs/crm/bestallningar/ui-gemensamt.md` (reglerna för allt UI-arbete här),
`lib/crm/navigering.ts`, `components/crm/app/CrmRam.tsx`, `app/crm/layout.tsx`, `app/crm/admin/layout.tsx`,
`proxy.ts`, `lib/routes.ts`, `lib/vaxling.ts`, `lib/vaxling-server.ts`, `lib/demo/produkt.ts`,
`app/forhandsvisning/crm/` (sidan och `Forhandsvisning.tsx`), `docs/crm/bestallningar/ui-steg-5-19.md` och
`ui-steg-5-20.md` (inloggningen och onboardingen i ny form).

## 1. Målet

| I dag | Efter |
|---|---|
| `/crm/oversikt` | `/dashboard/oversikt` (`/dashboard` leder dit) |
| `/crm/iris` | `/dashboard/leads` |
| `/crm/iris/leads` | `/dashboard/leads/alla` |
| `/crm/iris/<x>` (korningar, listor, utkast, samtal, konversationer, uppfoljningar, kampanjer) | `/dashboard/leads/<x>` |
| `/crm/kundtjanst`, `/crm/kundtjanst/<x>` | `/dashboard/support`, `/dashboard/support/<x>` |
| `/crm/admin`, `/crm/admin/<x>` | `/admin`, `/admin/<x>` |
| `/crm/installningar/...` | `/dashboard/installningar/...` |
| övriga `/crm/<x>` (bolag, personer, affarer, uppgifter, att-gora, larande, kvitton, sparrar, synk, utvecklare) | `/dashboard/<x>` |
| dagens `app/dashboard`, `app/admin`, `app/settings`, `app/login`, `app/onboarding`, `app/auth/reset` | flyttas till `app/gamla/...`, nås bara med nödbromsen |

Ordet `crm` ska inte synas i någon adress en kund ser. API-vägarna under `/api/...` rörs inte.

## 2. Så byggs det

1. **Nycklarna byts i registret**, inte bara i adresserna: `iris` blir `leads`, `iris/leads` blir
   `leads/alla`, `iris/<x>` blir `leads/<x>`, `kundtjanst` blir `support`. Förhandsvisningen
   (`/forhandsvisning/crm/<nyckel>`) och demon (`/demo/<nyckel>`) följer nycklarna. Komponentmappar
   (`components/crm/app/iris/`) och API-vägar byter INTE namn. Lagringsnycklar i webbläsaren som bär en
   vynyckel får byta med.
2. **En central adressfunktion** i `lib/crm/navigering.ts`: `adress(bas, nyckel)` och dess omvändning
   (ersätter `vagUnder` där den används mot webbläsarens adress). Appens bas är `/dashboard`. För den
   basen ligger varje nyckel som börjar med `admin` direkt under roten (`/admin/kunder`), allt annat under
   `/dashboard`. För förhandsvisningens och demons bas är det som i dag (`<bas>/admin/kunder`).
   Varje ställe som bygger en adress till en adminvy ska gå genom funktionen. Lägg ett test som fäller
   en hårdkodad `/crm/` i `app`, `components` och `lib` (utom API-vägar, omdirigeringstabellen och test
   av just den), och en `/dashboard/admin`.
3. **Rutterna:** en ruttgrupp, till exempel `app/(app)/`, med dagens `app/crm/layout.tsx` som layout och
   `dashboard/` och `admin/` under sig. Adminytans egen servergrind (`getPlatformAdmin`) följer med till
   `admin/layout.tsx`, kvittons till sin. Växlingsgrinden i layouten (`narCrmForInloggad`) tas bort: varje
   inloggad och onboardad kund kommer in. Övriga grindar står kvar oförändrade (läs kommentaren i
   layouten: plattformsadmin fail closed, läsroll, kundbesök, onboardinggrinden).
4. **Flaggorna tas bort:** `CRM_FOR_KUNDER`, arbetsytans `yta`, `CRM_NYA_KUNDER`, `CRM_FOR_ADMIN`,
   `vaxlaTillCrm` i dagens sidor, kortet Gränssnitt (`Ytakort.tsx`), `Ytavaljare.tsx`, länken
   "Till arbetsytan" i skalet och menyposten `/crm` i dagens meny. Migration 169 rörs inte.
5. **Nödbromsen:** miljövariabeln `GAMLA_GRANSSNITTET`. Bara värdet `1` är på. På: `proxy.ts` skriver om
   (rewrite, inte redirect) `/dashboard`, `/admin`, `/settings`, `/login`, `/onboarding` och `/auth/reset`
   till `/gamla/...`, så att dagens app visas på sina vanliga adresser. Av: `/gamla/...` svarar 404.
   Dagens app ska fungera oförändrad under omskrivningen (länkar, serveråtgärder, `usePathname`).
   Lägg `/gamla` i `protectedRoutePrefixes` och i matchern.
6. **Gamla adresser leder vidare** (med bromsen av): `/crm/...` till sin nya adress, `/settings/...` till
   rätt sektion under `/dashboard/installningar`, och varje gammal adress under `/dashboard` och `/admin`
   som inte längre är en sida till sin motsvarighet. Tabellen finns till större delen i `lib/vaxling.ts`
   (med mål per vy): gör om den till en ovillkorlig tabell och uppdatera målen. `/dashboard/analytics` och
   `/dashboard/assistant` leder till översikten (de utgår). Sökparametrar som dagens mejl och notiser
   bär (till exempel ett ärende eller en körning) ska följa med till rätt vy där tabellen redan kan det.
7. **Miljön `crm` hos Railway** (ingen databas): proxyn leder i dag `/crm` till förhandsvisningen. Den
   ska göra samma sak för `/dashboard` och `/admin`.
8. **Inloggningen, återställningen och onboardingen** i ny form kopplas in på `/login`, `/auth/reset` och
   `/onboarding` (komponenterna i `components/crm/app/konto/`, i dag bara i
   `/forhandsvisning/crm-konto`). Samma serveråtgärder som dagens sidor. Ändra INTE onboardingens
   innehåll eller fält: det gör nästa byggare.
9. **Hjälpens agent i backenden** vet vilket gränssnitt och vilken sida kunden står på utifrån
   sökvägen (`snajp-support/app/agent/snajp_hjalp.py`, `plats`, `for_ytan`, `sokord`). Uppdatera den och
   dess tester till de nya adresserna: allt under `/dashboard` och `/admin` är nu det nya gränssnittet.
   Det är den ENDA backendfilen du rör, plus dess tester. En annan byggare arbetar samtidigt i resten av
   `snajp-support/`. Hittar du länkar till `/crm/...` i mejltexter eller notiser i backenden: redovisa
   dem, rätta dem inte.
10. **Tester och invarianter** som bär adresser uppdateras (`lib/**/*.test.ts`, `tests/invariants/`,
    särskilt INV-AUTH-002 och INV-COPY-001:s skuldlista om filer flyttas). Ta inte bort ett test för att
    det faller: rätta det till det nya beteendet.

## 3. Rör inte

`snajp-support/` (utom punkt 9), `db/`, `docs/BESLUT.md`, `docs/crm/STATUS-MIGRERING.md`,
`app/demo/**` och `lib/demo/**` utöver det nyckelbytet kräver, `components/crm/app/konto/Onboarding.tsx`
utöver adresser, och inget under `app/api/`. Kvitton byggs inte vidare: flytta bara.

Varje text en användare ser är tvåspråkig (`lib/i18n.tsx`). Webbplatsbedömningen är hemlig: flytten får
inte öppna en väg till den.

## 4. Rapporten

Avsluta med: (1) tabellen gammal adress till ny, komplett, (2) varje fil som flyttats eller tagits bort,
(3) gamla adresser utan motsvarighet och vart de leder, (4) vad du körde och utfallet, (5) vad du INTE
kunnat verifiera (du har inte kört typkontrollen eller sett något i en webbläsare), (6) allt du är osäker
på. En lucka du redovisar är bättre än en du döljer.
