-- 221: avsändarens äkthet sparas med mejlet (planen för den autonoma supportagenten,
-- uppgift 4.1; brytaren MEJLINGANG_PA), och ärendet bär sin ingång (uppgift 4.6,
-- sist i filen).
--
-- ## Varför
--
-- Om mottagarservern styrkt avsändarens domän prövades förut bara för svar på
-- leadsutskick, och utfallet sparades inte. Ingångarna i fas 4 ska kunna lita på
-- ett mejl från en registrerad användare bara när domänen är styrkt, och det ska
-- gå att se efteråt vad beslutet byggde på. Kontrollen bor i
-- snajp-support/app/email_pipeline/akthet.py och används av både
-- svarsmottagningen och inkorgarnas ingest.
--
-- ## Vad som läggs till
--
-- ss_emails.autentisering: den översta raden Authentication-Results, den som
-- mottagarservern själv satte, som en rad och högst 2000 tecken. Null när mejlet
-- saknar huvudet eller sparades med brytaren av.
-- ss_emails.fran_styrkt: sant när DMARC godkänts för From-domänen, eller en
-- DKIM-signatur av just From-domänen (brons regel, akthet.styrkt_for_bron; SPF
-- ensam räcker inte), falskt annars. Null när mejlet sparades med brytaren av.
--
-- Koden skriver kolumnerna bara med MEJLINGANG_PA på; av är frågan densamma som
-- före migrationen. Radskyddet och rättigheterna på ss_emails gäller kolumnerna
-- och ändras inte. Kolumnerna gallras med raden.
--
-- Additiv och idempotent. Checken läggs till som not valid: befintliga rader är
-- null och behöver inte läsas om.

alter table public.ss_emails add column if not exists autentisering text;
alter table public.ss_emails add column if not exists fran_styrkt boolean;

alter table public.ss_emails drop constraint if exists ss_emails_autentisering_check;
alter table public.ss_emails add constraint ss_emails_autentisering_check
  check (autentisering is null or length(autentisering) <= 2000) not valid;

comment on column public.ss_emails.autentisering is
  'Den översta raden Authentication-Results, satt av mottagarservern. Migration 221.';
comment on column public.ss_emails.fran_styrkt is
  'Sant när DMARC, eller DKIM signerad av From-domänen, godkänts för From-domänen. Null: inte prövat. Migration 221.';

-- ## Ärendets ingång (uppgift 4.6, samma migration)
--
-- plattformsarenden.ingang: var ärendet kom in. 'hjalpruta' är rapporten i appens
-- hjälpruta, 'chatt' samma ruta i chatten på startsidan (4.5), 'mejl' bron i Snajps
-- inkorg (4.3) och 'system' systemets egna ärenden. Dirigenten tar ärenden från
-- kundens tre ingångar (snajp-support/app/ka/dirigent.py, KUNDINGANGAR) och aldrig
-- systemets. Villkoret knyter kundens tre till källan 'kund' och 'system' till källan
-- 'system', så att ett systemärende aldrig kan se ut att komma från en kund.
--
-- Befintliga rader får ingången ur källan: ett kundärende före migrationen kom alltid
-- ur hjälprutan. Kolumnen saknar standardvärde, eftersom det beror på källan; en rad
-- som skrivs av kod före den här migrationen är null, och lagringen läser då
-- ingången ur källan efter samma regel. Radskyddet och rättigheterna från 156 gäller
-- kolumnen och ändras inte.

alter table public.plattformsarenden add column if not exists ingang text;

update public.plattformsarenden
   set ingang = case when kalla = 'kund' then 'hjalpruta' else 'system' end
 where ingang is null;

alter table public.plattformsarenden drop constraint if exists plattformsarenden_ingang_check;
alter table public.plattformsarenden add constraint plattformsarenden_ingang_check
  check (ingang is null
      or (ingang in ('hjalpruta', 'mejl', 'chatt') and kalla = 'kund')
      or (ingang = 'system' and kalla = 'system'));

comment on column public.plattformsarenden.ingang is
  'Var ärendet kom in: hjalpruta, mejl, chatt eller system. Migration 221.';
