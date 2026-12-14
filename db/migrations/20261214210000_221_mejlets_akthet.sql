-- 221: avsändarens äkthet sparas med mejlet (planen för den autonoma supportagenten,
-- uppgift 4.1; brytaren MEJLINGANG_PA).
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
-- ss_emails.fran_styrkt: sant när DMARC eller SPF godkänts för From-domänen,
-- falskt annars. Null när mejlet sparades med brytaren av.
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
  'Sant när DMARC eller SPF godkänts för From-domänen. Null: inte prövat. Migration 221.';
