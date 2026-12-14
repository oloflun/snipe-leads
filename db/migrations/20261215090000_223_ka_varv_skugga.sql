-- 223: skuggläget på den kodande agentens varv (planen för den autonoma supportagenten,
-- uppgift 6.1; besluten står i docs/BESLUT.md).
--
-- ## Varför
--
-- Innan agenten slås på ska den gå på riktiga ärenden utan att något når kunden. I skuggläget
-- (brytaren KA_SKUGGA) går flödet till och med granskarens utslag: underlaget, kodningen, grinden
-- och granskningen körs som vanligt, men ingenting publiceras, kundens status rörs inte och kunden
-- får ingen händelse. Det som skulle ha publicerats sparas på varvet som koder och tal, så att
-- skuggans tal går att läsa efteråt. Ingenting här gör något av sig självt: dirigenten är avstängd
-- (KA_PA av), och skuggläget har en egen brytare (KA_SKUGGA av).
--
-- ## Vad som läggs till
--
-- ka_varv.skugga: varvet skapades i skuggläget. Sätts när varvet skapas och skrivs aldrig om, så
-- att en brytare som slås om mitt i ett varv inte ändrar vad det får göra.
-- ka_varv.skuggans_utfall: det som skulle ha publicerats, eller hur varvet slutade. Bara koder och
-- tal, aldrig kundens text och aldrig ändringens fria texter.
-- ka_varv_lage_check: läget skuggad (granskaren sa ja, ingenting publicerades).
--
-- Radskyddet och rättigheterna från 183 gäller tabellen och ändras inte.
--
-- Additiv och idempotent.

alter table public.ka_varv add column if not exists skugga boolean not null default false;
alter table public.ka_varv add column if not exists skuggans_utfall jsonb;

-- Villkoren som namngivna villkor, så att en andra körning byter dem i stället för att lägga till
-- dubbletter (samma mönster som 211).
alter table public.ka_varv drop constraint if exists ka_varv_skuggans_utfall_check;
alter table public.ka_varv add constraint ka_varv_skuggans_utfall_check
  check (
    skuggans_utfall is null
    or (jsonb_typeof(skuggans_utfall) = 'object' and length(skuggans_utfall::text) <= 4000)
  );

alter table public.ka_varv drop constraint if exists ka_varv_lage_check;
alter table public.ka_varv add constraint ka_varv_lage_check
  check (lage in ('underlag', 'kodar', 'grind', 'granskas', 'publiceras', 'forhandsvisning', 'merge',
                  'vantar_manniska', 'hos_kunden',
                  'lost', 'nytt_varv', 'aterstalls', 'aterstalld', 'eskalerad', 'stoppad', 'utgangen',
                  'skuggad'));

comment on column public.ka_varv.skugga is
  'Varvet skapades i skuggläget (KA_SKUGGA, uppgift 6.1): ingenting publiceras och kunden ser inget. Sätts när varvet skapas. Migration 223.';
comment on column public.ka_varv.skuggans_utfall is
  'Det som skulle ha publicerats i skuggläget, eller hur varvet slutade. Bara koder och tal. Migration 223.';
