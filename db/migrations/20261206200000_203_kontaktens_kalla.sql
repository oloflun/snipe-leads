-- 203: kontaktens källa på prospektet (planen P12, Kaspr: infrastrukturen byggs,
-- källan slås inte på).
--
-- ## Varför
--
-- Antons beslut 2026-12-04: Kaspr ska kunna berika ett lead med en kontaktperson,
-- och källan ska sägas. GDPR art. 14.2 f och 14.3 b: när en uppgift inte kommer
-- från personen själv ska den första kontakten säga varifrån den kom. Kasprs egna
-- villkor (avsnitt 15.2) lägger samma skyldighet på den som använder datan.
--
-- Prospektet visste inte varifrån kontakten kom. Nu bär det:
--
--   * kontakt_kalla      varifrån kontaktpersonen kom. 'kaspr' är det enda värde
--                        som skrivs i dag (app/leads/sources/kaspr.py); null är
--                        allt som fanns förut (bolagets sajt, registret, kundens
--                        egen inmatning). Utskicksfoten och leadpanelen läser det.
--   * kontakt_hamtad_at  när uppgiften hämtades, för svaret på en fråga om
--                        källan (art. 15) och för lagringstiden.
--   * kontakt_profil_url profilens adress som Kaspr fick som indata. Den är en
--                        personuppgift och står därför på prospektet och ingen
--                        annanstans.
--
-- ## Gallringen
--
-- Kolumnerna står på public.prospects och gallras med raden: gallra_tenant (202)
-- raderar prospektet, inte enskilda fält. Ingen ny tabell, alltså inget nytt att
-- gallra, spegla eller radnivåskydda (prospects har redan tenant_isolation).
-- tests/test_kontaktens_kalla_migration.py håller det sant.
--
-- ## Beteende
--
-- Inget ändras av migrationen i sig: inget skriver 'kaspr' förrän brytaren är på
-- hos en kund, och den går inte att slå på i den här omgången.
--
-- Additiv och idempotent: kan köras om utan verkan.

alter table public.prospects add column if not exists kontakt_kalla text;
alter table public.prospects add column if not exists kontakt_hamtad_at timestamptz;
alter table public.prospects add column if not exists kontakt_profil_url text;

-- Bara kända källor. Ett nytt värde kräver en ny migration och en ny mening i
-- foten (app/leads/utskicksfot.py: KALLOR), så att källan aldrig skrivs utan att
-- den kan sägas.
--
-- Checkarna läggs `not valid` och valideras sedan för sig. Var för sig hade
-- `add constraint` tagit ACCESS EXCLUSIVE bara ett ögonblick och `validate
-- constraint` gått igenom raderna under SHARE UPDATE EXCLUSIVE. Men
-- scripts/railway_migrate.py kör filen i en transaktion: `add column` och `add
-- constraint` tar ACCESS EXCLUSIVE på prospects och håller det till commit, så
-- genomgången går under det tabellåset (granskningen av samlat, småsak 7).
-- Den är kort: kolumnerna är nya och null på varje rad. Formen står kvar så att
-- satserna går att köra var för sig om tabellen växer.
alter table public.prospects drop constraint if exists prospects_kontakt_kalla_check;
alter table public.prospects add constraint prospects_kontakt_kalla_check
  check (kontakt_kalla is null or kontakt_kalla in ('kaspr')) not valid;
alter table public.prospects validate constraint prospects_kontakt_kalla_check;

-- En Kaspr-kontakt bär alltid sitt datum och sin profil, så att källan går att
-- redovisa.
alter table public.prospects drop constraint if exists prospects_kontakt_kaspr_spar;
alter table public.prospects add constraint prospects_kontakt_kaspr_spar
  check (kontakt_kalla is distinct from 'kaspr' or (kontakt_hamtad_at is not null and kontakt_profil_url is not null)) not valid;
alter table public.prospects validate constraint prospects_kontakt_kaspr_spar;

comment on column public.prospects.kontakt_kalla is
  'Varifrån kontaktpersonen kom när det inte är bolagets egen sajt eller registret: kaspr. Null = som förut. Migration 203, planen P12.';
comment on column public.prospects.kontakt_hamtad_at is
  'När kontaktuppgiften hämtades från kontakt_kalla. Migration 203.';
comment on column public.prospects.kontakt_profil_url is
  'Profiladressen som skickades till kontakt_kalla. Personuppgift: gallras med prospektet. Migration 203.';
