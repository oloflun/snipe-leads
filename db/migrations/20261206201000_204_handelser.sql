-- 204: händelser per bolag på prospektet (planen P9, tillägg D).
--
-- ## Varför
--
-- Ett lead ska bära det som hänt hos bolaget, med källa: platsannonser på
-- arbetsgivarens org.nr, pressmeddelanden ur bolagets eget pressrum, en
-- nyhetssökning och (bakom en avslagen brytare) inlägg på bolagets egen
-- LinkedIn-sida. Researchen får dem under egen rubrik och leadpanelen visar dem
-- med länk. Koden: snajp-support/app/leads/sources/handelser.py.
--
-- ## Formen
--
-- En lista med högst fem poster, nyast först, var och en
--   {"typ", "rubrik", "datum", "adress", "kalla"}
-- där typ är platsannons, pressmeddelande, nyhet eller linkedin och källa är
-- jobtech, mynewsdesk, nyhetssokning eller apify. Bara poster med adress
-- sparas; koden prövar det (handelser.giltig). Null = aldrig hämtat.
--
-- ## Gallringen
--
-- Kolumnen står på public.prospects och gallras med raden (gallra_tenant
-- raderar prospektet). Ingen ny tabell. Cachen per källa ligger i den
-- befintliga leads_sidcache (093), per kund och utan personuppgifter.
--
-- Additiv och idempotent.

alter table public.prospects add column if not exists handelser jsonb;

alter table public.prospects drop constraint if exists prospects_handelser_lista;
alter table public.prospects add constraint prospects_handelser_lista
  check (handelser is null or (jsonb_typeof(handelser) = 'array' and jsonb_array_length(handelser) <= 5)) not valid;
-- Som 203: not valid och sedan validate, så att checken inte låser prospects
-- under hela genomgången. Kolumnen är ny, alla rader har null.
alter table public.prospects validate constraint prospects_handelser_lista;

comment on column public.prospects.handelser is
  'Bolagets händelser med källa (typ, rubrik, datum, adress, kalla), högst fem, nyast först. Migration 204, planen P9.';
