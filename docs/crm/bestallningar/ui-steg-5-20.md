# Steg 5.20: luckorna, demon, Duo-demon och demobokningen (väntar på Anton)

**Numreringen:** beställningarna följer sin egen numrering (se `docs/crm/STATUS-MIGRERING.md` § Fas 5,
tabellen Beställningarna). Det här steget heter 5.22 i statusens tabell.

**STOPP. Bygg ingenting i det här steget förrän Anton beslutat vad den öppna demon ska visa och vem som
läser demoförfrågningarna, och beslutet står i `docs/BESLUT.md`.** Posterna 2026-11-28 och 2026-11-29 har
inget beslut om demon. Frågan står öppen i `docs/crm/HANDOFF-2026-11-28.md` (§ 7, Väntar på Anton, punkt
7), i funktionslistans Oklarheter punkt 10 och i `docs/crm/underlag/app-99-luckor.md` (Oklarheter 1 och 2).
Orkestratören startar ingen byggare på den här filen förrän en ny post finns. En byggare som ändå får den
rör ingen fil och svarar med rapporten och `inte_verifierat: Antons beslut om demon saknas`.

Bildernas prefix: `520-`, och de sparas i `docs/crm/bilder/fas5/` (inte fas4: det är det enda
som skiljer fas 5 från den gemensamma beställningen). Läs `git log --oneline -25` och
`ls components/crm/app components/crm/app/*/` först: fas 4 är byggd, och du ÅTERANVÄNDER dess mönster
(läs dem) i stället för att bygga egna: navigeringsregistret (`lib/crm/navigering.ts`), `useSkrivratt()`,
banderollen, utkastredigeraren, tråd- och inkorgsvyn, förhandsgranskningen med versioner, importen i steg,
`Bekraftelse`. Finns ett mönster inte under det namn din beställning nämner: sök efter det (grep på
"NYTT MÖNSTER" i `components/crm/app/`) innan du bygger något.

## Raderna

LX-001 till LX-015 (`docs/crm/underlag/app-99-luckor.md`, avsnitt C). LX-009 finns inte: numreringen hoppar
från LX-008 till LX-010, i underlaget och i funktionslistan, så spannet är fjorton rader. Alla står i
funktionslistan som "Utanför `/crm` (publik demo); beslut Anton", och adresstabellen säger att `/demo/...`,
`/duo-demo` och `/boka-demo` är oförändrade utanför `/crm`. Utan beslut är det svaret: ingenting byggs.

Samma beslut håller tillbaka rader i andra steg: demoläget med påhittade leads i Iris-vyerna (LR-009,
LR-010, LR-052, LR-095), demons exempelkörning (LK-015, LK-130 till LK-133) och översiktens demoläge
(OV-043, steg 5.12). Demobanden (SK-078, SK-079) är byggda i banderollen i steg 4.1.

## Det Anton ska avgöra

1. **Den öppna demon `/demo`** (LX-014): visar den CRM:et med exempeldata, eller dagens arbetsyta fram
   till växlingen? Svaret avgör om demoläget i Iris-vyerna och översikten byggs, och vart onboardingens
   länk till demon (SK-117, steg 5.20) leder.
2. **CRM-listdemon `/demo/crm`** (LX-001 till LX-008): behålla, flytta in i CRM-demon, eller ta bort? Den
   står inte i någon meny men svarar, och den är närmaste förebild för "kundens egen lista in, utkast per
   bolag ut".
3. **Demoförfrågningarna** (LX-010 till LX-013): formuläret på `/boka-demo` sparar namn, e-post, företag
   och meddelande i `demo_requests`, och ingen läser dem (LX-012). En lista för plattformsadmin i CRM:et,
   en notis eller ett mejl till Snajp, eller Cal.com (`NEXT_PUBLIC_CAL_LANK`, ett konto hos Cal.com)?
   Personuppgifter samlas in utan att någon ser dem, så det är också en dataskyddsfråga.
4. **Duo-demon `/duo-demo`** (LX-015): kvar som i dag, eller CRM:ets totala översikt i demoläge?

## Facit för beteendet (läs, kopiera inte formen)

`app/demo/[[...slug]]/page.tsx` och `lib/demo/sektioner.ts` (sektionerna och omdirigeringarna, LX-014),
`components/crm/CrmDemo.tsx` (LX-001 till LX-008; den ligger INTE under `components/crm/app/` och är inte
det nya gränssnittet), `public/demo/crm-exempel.csv`, `components/email/EmailStudioEditor.tsx`,
`app/boka-demo/page.tsx`, `components/marketing/BokaDemoFormular.tsx`, `lib/actions/demo.ts:bokaDemo`,
`db/migrations/050_demo_requests.sql`, `scripts/gdpr_radera.py` (LX-013), `app/duo-demo/page.tsx` med
`components/dashboard/StartView.tsx`, och exempeldatan i `lib/demo/`. Anrop: bara `POST /api/email-studio`
(Next-rutten `app/api/email-studio/route.ts`, anonym och `simulated: true`, AP15). Ingen vy anropar
`snajp-support/app/api/`; `POST /api/demo/chat` (`demo.py`) finns men används inte. LX-012 saknar läsväg:
migration 050 ger en öppen insert och ingen select, så en lista kräver en ny läsning i backenden, som inte
byggs runt i klienten.

## Vart svaren pekar (beställningen skrivs om efter beslutet)

- **Demon visar CRM:et:** ett demoläge i Iris-vyerna och översikten som läser exempeldata och aldrig
  anropar (LR-095), med banderollens demoläge och samma vyer. Förhandsvisningens svar under
  `app/forhandsvisning/crm/svar/` är förebilden, men demon når aldrig en session eller databas (LX-014).
  Gränserna vidgas då till `app/demo/` och `lib/demo/`, och det gör bara orkestratören.
- **`/demo/crm` flyttas in:** listan in genom `Importguide` (4.9) och utkasten per bolag genom
  `Utkastredigerare` (4.3), inget nytt mönster. Tas den bort är det en ändring utanför CRM:et.
- **Demoförfrågningarna i CRM:et:** en listvy i kategorin `plattform` i `lib/crm/navigering.ts`
  (`roll: "plattformsadmin"`), byggd som `SparrarVy` med posten i panel från höger, när backenden har en
  läsväg. Väljs Cal.com ändras ingenting i CRM:et.
- **Duo-demon ersätts:** `OversiktVy` i demoläge på `/duo-demo`.

Demons exempeldata har inga riktiga bolag, personer eller adresser, och demon visar aldrig
webbplatsbedömningen.

Commit (när beslutet finns och beställningen är omskriven): `feat(crm): demon efter Antons beslut <datum>`.
