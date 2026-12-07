-- 204: händelser per bolag på prospektet (planen P9, tillägg D).
--
-- ## Varför
--
-- Ett lead ska bära det som hänt hos bolaget, med källa: platsannonser på
-- arbetsgivarens org.nr, pressmeddelanden ur bolagets eget pressrum, en
-- nyhetssökning (av som standard) och (bakom en avslagen brytare) inlägg på
-- bolagets egen LinkedIn-sida. Researchen får dem under egen rubrik och
-- leadpanelen visar dem med länk. Koden: snajp-support/app/leads/sources/handelser.py.
--
-- ## Formen
--
-- handelser: en lista med högst fem poster, nyast först, var och en
--   {"typ", "rubrik", "datum", "adress", "kalla"}
-- där typ är platsannons, pressmeddelande, nyhet eller linkedin och källa är
-- jobtech, mynewsdesk, pressflode, nyhetssokning eller apify. Bara poster med
-- adress sparas; koden prövar det (handelser.giltig). Varje hämtning skriver över
-- listan, också med en tom lista, så att en händelse äldre än 180 dagar inte står
-- kvar.
--
-- handelser_utfall: hämtningens tidpunkt och vad varje källa gav
--   {"hamtad_at": "<ISO-tid>", "kallor": [{"kalla", "utfall", "antal"?, "cache"?}]}
-- där utfall är en kod (traff, inga, hoppad, ingen_sida, tak, avstangt,
-- nyckel_saknas, kredit_slut, fel, raknare_fel). Inga felklasser och ingen
-- kostnad. Null = aldrig hämtat. Kunden ser bara tidpunkten och om något hittades;
-- källornas skäl visas bara för plattformsadmin (lib/crm/drift.ts).
--
-- ## Personuppgifter och gallring
--
-- Rubrikerna är bolagens egna publicerade rubriker och kan bära namn ("Anna
-- Svensson ny vd för Nord AB"); de sparas som de står, här och i cachen per
-- källa i den befintliga leads_sidcache (093). Kolumnerna står på public.prospects
-- och gallras med raden (gallra_tenant raderar prospektet); cachen gallras efter
-- sin livslängd. Ingen ny tabell.
--
-- Additiv och idempotent.

alter table public.prospects add column if not exists handelser jsonb;
alter table public.prospects add column if not exists handelser_utfall jsonb;

alter table public.prospects drop constraint if exists prospects_handelser_lista;
alter table public.prospects add constraint prospects_handelser_lista
  check (handelser is null or (jsonb_typeof(handelser) = 'array' and jsonb_array_length(handelser) <= 5)) not valid;
alter table public.prospects drop constraint if exists prospects_handelser_utfall_objekt;
alter table public.prospects add constraint prospects_handelser_utfall_objekt
  check (handelser_utfall is null or jsonb_typeof(handelser_utfall) = 'object') not valid;
-- Som 203: not valid och sedan validate. Filen körs i en transaktion, så
-- tabellåset (ACCESS EXCLUSIVE) från `add column` och `add constraint` gäller
-- också under valideringen. Genomgången är kort: kolumnerna är nya, och alla
-- rader har null.
alter table public.prospects validate constraint prospects_handelser_lista;
alter table public.prospects validate constraint prospects_handelser_utfall_objekt;

comment on column public.prospects.handelser is
  'Bolagets händelser med källa (typ, rubrik, datum, adress, kalla), högst fem, nyast först. Migration 204, planen P9.';
comment on column public.prospects.handelser_utfall is
  'Senaste hämtningen av händelserna: hamtad_at och utfallet per källa (koder, inga felklasser). Null = aldrig hämtat. Migration 204.';
