-- 177: kontomejl, en leverantör som skriver om kundens eget konto (fel 3 i
-- Antons genomgång 2026-12-03, planen 2026-12-04 del C,
-- docs/crm/plan-2026-12-04/PLAN-STORA-DELAR.md).
--
-- En påminnelse om provperioden fick ett svarsutkast med paketpriser: mejlvägen
-- kände bara till support, lead och ej relaterat, och ett automatiskt utskick
-- göms som ej relaterat. Nu klassar en kodregel
-- (snajp-support/app/email_pipeline/klassning.py) ett maskinskickat mejl om
-- faktura, påminnelse, förfallodag, provperiod, uppsägning, misslyckad dragning,
-- inkasso eller ett konto som stängs som 'kontomejl'. Det går till Att hantera
-- med hög prioritet, utan utkast, och ger notis (del B, händelsen account_mail).
--
-- Additiv och idempotent: villkoret byts bara ut mot ett vidare. Det skapades
-- utan namn i 084 och fick då Postgres standardnamn.

alter table public.ss_emails drop constraint if exists ss_emails_klass_check;
alter table public.ss_emails add constraint ss_emails_klass_check
  check (klass is null or klass in ('support', 'lead', 'ej_relaterat', 'kontomejl'));
