-- 171: Beställt antal Iris-leads per körning, för dagstaket.
--
-- Antons beslut 2026-11-29: "Cappa leads för kunder (ej Admin) till 50 per
-- dag." Taket gäller Iris-leads, det som räknas mot kundens beställning.
-- Listor som blir en biprodukt (ej kvalificerade, ringlistan) och listbyggen
-- (scope 'lista') räknas inte.
--
-- Taket räknas ur liggaren (snajp-support/app/leads/dagstak.py): summan av
-- `bestallt` för kundens körningar (scope 'batch', inte test, inte failed)
-- sedan midnatt svensk tid. Kolumnen skrivs när körningen startar, så att en
-- körning som står i kö (korning är null tills motorn tar den) och två klick
-- i följd räknas: talet finns i samma transaktion som raden.
--
-- Null = körningen startades före den här migrationen, eller vägen räknas inte
-- mot taket (Flytta till Iris ur en lista). Sådana rader räknas inte.
--
-- Additiv och idempotent.

alter table public.leads_job_ledger
  add column if not exists bestallt integer;

comment on column public.leads_job_ledger.bestallt is
  'Beställt antal Iris-leads när körningen startade (app/leads/dagstak.py). '
  'Underlaget för dagstaket; null räknas inte.';
