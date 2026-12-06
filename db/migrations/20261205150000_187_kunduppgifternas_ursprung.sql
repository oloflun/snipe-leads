-- 187: varifrån policylänken och företagsnamnet kommer
-- (P1 Redo att skicka, rättningarna efter granskningen 2026-12-05,
-- docs/plan-buddy/p1.md och docs/BESLUT.md 2026-12-05).
--
-- Två uppgifter i kundens utskick kunde skrivas av systemet utan att det
-- syntes, och skrivas över utan att kunden visste om det:
--
-- 1. ss_customer_details.policy_url_kalla: 'webbplats' när länken är den som
--    sökningen hittade på kundens webbplats (POST /api/kunduppgifter/policylank
--    och scripts/fyll_policylank.py). Tomt (null) när kunden eller
--    plattformsadmin sparat länken. Inställningar › Företaget visar "Hittad
--    på er webbplats, kontrollera att den stämmer" så länge värdet står kvar:
--    länken går ut i varje mejl till en namngiven person, och en felgissad
--    länk ska kunden kunna se och rätta.
-- 2. ss_tenants.namn_fran_kund: true när kunden själv sparat företagsnamnet
--    (Inställningar › Företaget). När en ny nyckel utfärdas skriver
--    create_tenant namnet ur arbetsytan över ss_tenants.name; ett namn kunden
--    sparat ska stå kvar. Kolumnen avgör också att ett sparat namn aldrig
--    räknas som platshållare ("… workspace") i beredskapen.
--
-- Befintliga rader: policy_url_kalla lämnas tom (ingen länk är märkt i
-- efterhand) och namn_fran_kund blir false (nästa nyckel skriver namnet som
-- förut tills kunden sparat det).
--
-- Additiv och idempotent.

alter table public.ss_customer_details add column if not exists policy_url_kalla text;
alter table public.ss_customer_details drop constraint if exists ss_customer_details_policy_url_kalla_check;
alter table public.ss_customer_details add constraint ss_customer_details_policy_url_kalla_check
  check (policy_url_kalla is null or policy_url_kalla in ('webbplats'));

comment on column public.ss_customer_details.policy_url_kalla is
  'webbplats = policylänken hittades av sökningen på kundens webbplats och är inte bekräftad av kunden. Null = sparad av kunden eller plattformsadmin. Se app/api/beredskap.py.';

alter table public.ss_tenants add column if not exists namn_fran_kund boolean not null default false;

comment on column public.ss_tenants.namn_fran_kund is
  'true = kunden har själv sparat företagsnamnet (Inställningar › Företaget). create_tenant skriver då inte över name, och namnet räknas aldrig som platshållare.';
