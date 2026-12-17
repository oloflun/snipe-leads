-- 218: granskningens svarspaket (den autonoma supportagenten, uppgift 3.4).
--
-- ## Varför
--
-- Granskaren öppnar kundens sida skrivskyddat (migration 213) och fångar de svar sidan fick.
-- Svaren är kundens data och sparas aldrig (migration 214 sparar bara rapportens fält och
-- bilderna). Den kodande agenten når aldrig en riktig miljö, och ser kundens sida bara i
-- förhandsvisningen. Svarspaketet ger förhandsvisningen samma svar i samma form och med
-- samma lägen, men med påhittade värden: inget värde ur inspelningen står kvar
-- (snajp-support/app/granskare/svarspaket.py). Paketet byggs i samma steg som rapporten, ur
-- fångsten, och bara paketet sparas. Dirigenten lägger det i uppdraget till den kodande
-- agenten (fältet svarspaket i uppdrag.json).
--
-- Ingenting här gör något av sig självt: brytarna GRANSKARE_PA och KA_MASKNING_PA är av, och
-- utan båda byggs inget paket och kolumnen står tom.
--
-- ## Vad som läggs till
--
-- plattformsarende_granskningar.svarspaket: paketet som ett objekt, eller null när inget
-- byggdes (brytaren av, fångsten föll, en äldre granskning). Läses bara av backendens roll,
-- med samma radskydd som resten av raden (migration 214).
--
-- Additiv och idempotent: kan köras om utan verkan.

alter table public.plattformsarende_granskningar add column if not exists svarspaket jsonb;

alter table public.plattformsarende_granskningar drop constraint if exists plattformsarende_granskningar_svarspaket_check;
alter table public.plattformsarende_granskningar add constraint plattformsarende_granskningar_svarspaket_check
  check (svarspaket is null
     or (jsonb_typeof(svarspaket) = 'object' and octet_length(svarspaket::text) <= 4000000));

comment on column public.plattformsarende_granskningar.svarspaket is
  'Svarspaketet: svaren sidan fick, i samma form och med påhittade värden (app/granskare/svarspaket.py). Null när inget byggdes. Migration 218.';
