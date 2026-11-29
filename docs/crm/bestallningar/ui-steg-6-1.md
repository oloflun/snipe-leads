# Steg 6.1: växlingens kod bakom flaggor (L2 i `docs/crm/VAXLINGEN-TILL-MAIN.md` § 0)

**Bara Leads (Antons beslut 2026-11-29):** kunden som växlas har produkten Leads, inte Support och inte
tillägget Snajp CRM. Allt nedan byggs så att en sådan kund når Översikten, Leads, Inställningar och
arbetsytemenyn i det nya, och ingenting annat. Support och CRM-kärnan för kunder är inte en del av steget.

Bildernas prefix: `61-`, och de sparas i `docs/crm/bilder/fas6/`. Läs först `docs/crm/VAXLINGEN-TILL-MAIN.md`
§ 2 etapp E och varje punkt nedan i `docs/crm/vaxling/PUNKTERNA.md` (vad, bevis, åtgärd, risk). Punkternas
åtgärd är beställningen; den här filen säger gränserna och ordningen.

**Det här steget får röra filer utanför CRM:ets mappar** (`app/layout.tsx`, `app/crm/layout.tsx`,
`proxy.ts`/`middleware`, `next.config.ts`, `app/robots.ts`, `app/manifest.ts`, `app/not-found.tsx`,
`lib/routes.ts`, inloggningens och onboardingens omdirigeringar), men BARA bakom flaggor, så att main med
flaggorna av beter sig exakt som i dag. Backend (`snajp-support/`) och `db/` rörs inte här, med ett undantag:
en additiv migration för flaggan per arbetsyta (punkt 3), om den behövs.

## Det som ska byggas, i ordning

1. **Flaggorna** i en fil (`lib/vaxling.ts`): `CRM_FOR_KUNDER` (miljö, av som standard) och läget per
   arbetsyta (`'crm' | 'klassisk'`, punkt X-13). En funktion `anvanderCrm(arbetsyta)` som allt annat läser.
2. **Grinden för kunder** (UI-14, UI-15, SEC-14): `app/crm/layout.tsx` släpper in kunder när flaggan är på
   och arbetsytan har läget `crm`; plattformsadmin som i dag.
3. **Läget per arbetsyta** (X-13): additivt (`workspaces.settings.yta`), med en knapp i Admin › kunden i
   det nya gränssnittet om 5.15 är byggt, annars i dagens admin bakom flaggan. Om en migration behövs:
   additiv, idempotent, nästa lediga nummer efter grenens senaste.
4. **Tilläggsgrinden** stänger bara Kunder och Data (UI-16): `tillagg: 'crm'` på de sju posterna i
   `lib/crm/navigering.ts`, helsidesläget flyttat från `Innehall` i `CrmRam.tsx` till de vyerna.
5. **Omdirigeringarna** (UI-20 till UI-24): tabellen i `lib/vaxling.ts`, ur funktionslistans tabell över
   gamla adresser, 307, frågeparametrarna bevarade, Leads-adresserna med parametrar, Inställningarnas
   gamla och nya sluggar, bara när `anvanderCrm` är sant. Test som går igenom hela tabellen.
6. **Inställningar som inte är byggda** leder till dagens `/settings/<sektion>` från inställningsskalets
   meny (en post per sektion som Leads-kunden ser i dag, märkt så att det syns att den öppnas i
   arbetsytan), i stället för att saknas. Läs `lib/routes.ts` för vilka sektioner en Leads-kund ser.
7. **Startsidorna och länkarna** (UI-17 till UI-19, UI-25, UI-26, UI-32, UI-36): efter inloggning och
   onboarding, vybytet, adminlayouten, appmanifestet och 404-sidan följer `anvanderCrm`. Backendens länkar
   till `/admin` fortsätter fungera.
8. **Förhandsvisningen** (UI-29, UI-28): varje `/api/`-anrop och server action som inte fångas under
   `/forhandsvisning/` svarar 404 med en tydlig kod i stället för att gå till riktiga API:t, med test.
   `robots` stänger `/forhandsvisning` och `/crm` (SEC-34, UI-35).
9. **Strömbrytaren** (REL-31): beskriv i rapporten var en `CRM_AKTIV=0` skulle sitta i backenden. Bygg den
   inte här (backenden är utanför steget).

## Kontroller utöver de gemensamma

- Ett test per flagga som visar att allt med flaggorna av är oförändrat (startsidor, omdirigeringar,
  manifest, 404).
- Bilder: dagens `/dashboard` och `/login` före och efter med flaggorna av (ska vara identiska), och
  `/crm` som kund med flaggan på i förhandsvisningen om det går.
- Uppdatera varje punkt du rör i `docs/crm/vaxling/punkter.json` (`lage` och en rad i `logg` med commit)
  och kör `python scripts/crm_vaxling_dokument.py`.

Commit: `feat(crm): vaxlingens kod bakom flaggor`.
