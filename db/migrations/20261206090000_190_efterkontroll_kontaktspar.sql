-- 190: efterkontrollens spår på ringprospektet och listspårets rader (P8).
--
-- Planen 2026-12-04 (docs/PLAN-BUDDY-2026-12-04.md, P8): en andra kontroll av
-- ringlistan och ej kvalificerade, före placeringen, som svep efter körningen
-- och dagligen på äldre rader (snajp-support/app/leads/efterkontroll.py).
-- Varje kontroll skriver vad som prövades och vad som gav träff:
--
--   prospects.kontaktspar           spåret (jsonb, koder utan fritext)
--   prospects.efterkontroll_at      när den senaste kontrollen gjordes
--   lead_list_items.kontaktspar     samma för en rad i en lista
--   lead_list_items.efterkontroll_at
--
-- Spåret bär aldrig webbplatsbedömningen (platshållarskäl, betyg, nivå): en
-- oanvändbar sajt står som den neutrala koden 'ej_vald' utan skäl.
--
-- Inga nya tabeller: radnivåskyddet, rättigheterna, gallringen och speglingen
-- följer tabellerna. Additiv och idempotent; null på gamla rader.

alter table public.prospects
  add column if not exists kontaktspar jsonb,
  add column if not exists efterkontroll_at timestamptz;

alter table public.lead_list_items
  add column if not exists kontaktspar jsonb,
  add column if not exists efterkontroll_at timestamptz;

-- Det dagliga urvalet: aldrig kontrollerade först, sedan äldst kontrollerade.
create index if not exists prospects_efterkontroll_idx
  on public.prospects (tenant_id, efterkontroll_at nulls first)
  where origin = 'ring' and arkiverad_at is null;

create index if not exists lead_list_items_efterkontroll_idx
  on public.lead_list_items (tenant_id, efterkontroll_at nulls first)
  where signal in ('listspar', 'ring');
