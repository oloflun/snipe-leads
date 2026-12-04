-- 180: felrapportens lägesbild (planen docs/crm/plan-2026-12-04/PLAN-STORA-DELAR.md,
-- del J1 steg 5).
--
-- Hjälprutans felrapport bär sedan migration 156 sidan, vyn och rollen. Nu följer
-- samma lägesbild med som hjälpagenten får i chatten: paket, tillägg, roll,
-- testkonto, vy, språk och vad som var valt på sidan (fliken, vyn, en öppen panel
-- av en viss sort). Den som rättar felet, och sedan den kodande agenten, utgår
-- från den.
--
-- plattformsarenden.lage: ett objekt med bara uppräkningar och sant eller falskt,
-- byggt av Next-servern ur sessionen (lib/snajp/hjalp.ts: hjalpLage) och prövat
-- mot listorna i snajp-support/app/api/schemas.py (HjalpLage). Inget namn,
-- ingen adress, inget id: inga personuppgifter. Tom på äldre ärenden.
--
-- Additiv och idempotent.

alter table plattformsarenden
  add column if not exists lage jsonb;

alter table plattformsarenden drop constraint if exists plattformsarenden_lage_objekt;
alter table plattformsarenden add constraint plattformsarenden_lage_objekt
  check (lage is null or (jsonb_typeof(lage) = 'object' and pg_column_size(lage) <= 4000));
