-- 220: den ihopslagna versionen och tiden på den kodande agentens varv (planen för den autonoma
-- supportagenten, uppgift 5.4, räknaren).
--
-- ## Varför
--
-- En ändring i backenden slås ihop av en människa (uppgift 5.3). Räknaren säger hur många av
-- dem som slogs ihop utan att en människa ändrat dem: ändringsbegärans sista commit vid
-- ihopslagningen är den publiceringen lade dit, alltså agentens. Varvet bär redan den
-- publicerade versionen (version). Här läggs versionen GitHub visade när ändringsbegäran var
-- ihopslagen, och när dirigenten såg det, så att veckorapporten och adminens lägesrad kan
-- räkna per period ur varven utan att fråga GitHub igen. Ingenting här gör något av sig
-- självt: dirigenten är avstängd (KA_PA av), och backendspåret har en egen brytare
-- (KA_BACKEND_PA av).
--
-- ## Vad som läggs till
--
-- ka_varv.ihopslagen_version: ändringsbegärans senaste commit när den var ihopslagen.
-- ka_varv.ihopslagen_at: när dirigenten såg ihopslagningen.
--
-- Radskyddet och rättigheterna från 183 gäller tabellen och ändras inte.
--
-- Additiv och idempotent.

alter table public.ka_varv add column if not exists ihopslagen_version text;
alter table public.ka_varv add column if not exists ihopslagen_at timestamptz;

-- Villkoret som ett namngivet villkor, så att en andra körning byter det i stället för att
-- lägga till en dubblett (samma mönster som 211).
alter table public.ka_varv drop constraint if exists ka_varv_ihopslagen_check;
alter table public.ka_varv add constraint ka_varv_ihopslagen_check
  check (ihopslagen_version is null or length(ihopslagen_version) <= 64);

comment on column public.ka_varv.ihopslagen_version is
  'Ändringsbegärans senaste commit när den var ihopslagen. Lika med version: ingen människa ändrade den. Migration 220.';
comment on column public.ka_varv.ihopslagen_at is
  'När dirigenten såg att ändringsbegäran var ihopslagen. Migration 220.';
