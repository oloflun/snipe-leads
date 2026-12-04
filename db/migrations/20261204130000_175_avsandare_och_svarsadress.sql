-- 175: den som svarar på ett utskick syns i tråden, får Iris svar och är den
-- vars adress spärras (fel 4 i Antons genomgång 2026-12-03, planen
-- docs/crm/plan-2026-12-04/PLAN-STORA-DELAR.md, del A).
--
-- Förut sparades bara svarets text. När en kollega svarade i stället för
-- kontakten gick Iris svarsutkast till kontaktens adress, en avregistrering
-- spärrade kontaktens adress i stället för avsändarens, och konversationen
-- kunde inte visa vem som skrev.
--
-- 1. outreach_messages.avsandare_epost och avsandare_namn: avsändaren på ett
--    inkommet svar, ur mejlets avsändarrad. Tomma på utgående rader och på
--    äldre svar.
-- 2. outreach_threads.svarsadress och svarsnamn: adressen Iris svar går till
--    när någon annan än kontakten svarat och adressen klarat prövningen
--    (samma domän som bolaget, inte en funktions- eller robotadress, inte
--    spärrad; app/leads/svarsadress.py). Tom betyder prospektets
--    kontaktadress. Leadets kontakt ändras aldrig automatiskt.
-- 3. crm_personer.kalla_typ får värdet 'svar_pa_mejl': en person som lagts
--    till på bolaget i Snajp CRM för att hen svarat på ett mejl.
--
-- Additiv och idempotent: nya kolumner är nullbara, och villkoret byts bara
-- ut mot ett vidare.

alter table outreach_messages
  add column if not exists avsandare_epost text,
  add column if not exists avsandare_namn text;

alter table outreach_messages drop constraint if exists outreach_messages_avsandare_namn_langd;
alter table outreach_messages add constraint outreach_messages_avsandare_namn_langd
  check (avsandare_namn is null or length(avsandare_namn) <= 200);

alter table outreach_threads
  add column if not exists svarsadress text,
  add column if not exists svarsnamn text;

alter table outreach_threads drop constraint if exists outreach_threads_svarsnamn_langd;
alter table outreach_threads add constraint outreach_threads_svarsnamn_langd
  check (svarsnamn is null or length(svarsnamn) <= 200);

-- Nästa svar från samma person hittar rätt tråd på exakt adress
-- (email_pipeline/klassning.py:_prospektmatch, första varvet).
create index if not exists outreach_threads_svarsadress_idx
  on outreach_threads (tenant_id, lower(svarsadress))
  where svarsadress is not null;

alter table public.crm_personer drop constraint if exists crm_personer_kalla_typ_check;
alter table public.crm_personer add constraint crm_personer_kalla_typ_check
  check (kalla_typ is null or kalla_typ in
         ('bolagets_webbplats', 'register', 'kunden', 'synk', 'manuell', 'annan', 'svar_pa_mejl'));
