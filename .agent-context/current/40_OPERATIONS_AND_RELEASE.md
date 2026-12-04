# Operations And Release

## Standard Validation
<!-- AGENT: Add local validation commands (tests, linters, etc.). -->

## CI Checks
<!-- AGENT: List CI workflows/steps that gate merges. -->

## Release Flow
<!-- AGENT: Describe how releases are triggered and what they produce. -->

## Context Pack Maintenance
1. Initialize scaffolding: `chorus context-pack init` (pre-push hook installed automatically)
2. Have your agent fill in the template sections.
3. Seal the pack: `chorus context-pack seal`
4. When freshness warnings appear on push, update content then run `chorus context-pack seal`

## Nödbromsen för det nya gränssnittet (steg 7)
Snajp CRM står sedan steg 7 på `/dashboard` och `/admin` för alla. Dagens app ligger kvar i `app/gamla/` en release till.
- Dra bromsen: sätt `GAMLA_GRANSSNITTET=1` på tjänsten `web` i rätt miljö hos Railway (`main` eller `development`). Bara exakt `1` gäller. Railway startar om tjänsten; ingen deploy behövs. Proxyn skriver då om `/dashboard`, `/admin` och `/settings` till `/gamla/...`. `/login`, `/auth/reset` och `/onboarding` skrivs inte om: de är dagens sidor (`components/auth/`) med och utan bromsen, med valet mellan provperioden och testläget i onboardingen (Antons beslut 2026-12-03: en ny kund ska inte möta två formspråk i samma flöde).
- Släpp bromsen: ta bort variabeln (Railway startar om). Utan bromsen svarar `/gamla/...` 404.
- Med bromsen leder adresser som bara det nya har (`/dashboard/leads/alla`, `/dashboard/installningar/...`, `/admin/logg`, `/crm/...`) till närmaste flik i dagens app (`gammalReserv` i `lib/crm/omdirigering.ts`).
- Begränsning: hjälpens agent (`snajp-support/app/tenants/snajp_hjalp.py`, `plats`) räknar allt under `/dashboard` och `/admin` som det nya gränssnittet, också med bromsen dragen. Bara `/settings/...` känns igen som dagens app.
- Bromsen tas bort efter en release, tillsammans med `app/gamla/`. Hela beskrivningen: `DEPLOY.md`, avsnittet om `GAMLA_GRANSSNITTET`.

## Rollback/Recovery
- Restore latest snapshot: `chorus context-pack rollback`
- Restore named snapshot: `chorus context-pack rollback --snapshot <snapshot_id>`
