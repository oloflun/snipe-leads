-- 212: den kodande agentens dirigent får en paus och en spärr som sparas i databasen
-- (planen för den autonoma supportagenten, uppgift 1.9; besluten står i docs/BESLUT.md 2026-12-14).
--
-- ## Varför
--
-- Plattformsadmin ska kunna pausa agenten från telefonen, utan en driftsättning:
-- knappen "Pausa agenten" i adminens Felrapporter. Pausen sparas här och dirigenten
-- läser den varje runda. Med pausen på tar dirigenten inga nya ärenden och startar
-- inga nya körningar, men läser färdigt dem som pågår. När pausen tas bort stämplas
-- aterupptagen_at: säkringen räknar bara varv som slutat efter den, och de lägen som
-- pausen höll får sin tidsgräns räknad från den.
--
-- Dirigenten skriver själv spärren när säkringen gått (för många varv i rad som slutat
-- i kodningen_foll eller tidsgransen) eller månadens kostnad nått taket, så att
-- plattformsadmin aviseras en gång och ser skälet i samma yta.
--
-- ## Vad som läggs till
--
-- ka_installningar: en enda rad (id = true).
--   pausad, pausad_av, pausad_at: pausen och vem som satte den.
--   aterupptagen_at: när pausen senast togs bort.
--   sparr, sparr_at: 'sakringen' eller 'manadstaket', eller null.
--
-- Inga kunddata: tabellen har ingen tenant och speglas inte (scripts/railway_synk.py
-- varnar bara för kundtabeller). Samma radskydd och rättigheter som ka_varv (183).
--
-- Additiv och idempotent.

create table if not exists public.ka_installningar (
  id              boolean primary key default true,
  pausad          boolean not null default false,
  pausad_av       text,
  pausad_at       timestamptz,
  aterupptagen_at timestamptz,
  sparr           text,
  sparr_at        timestamptz,
  updated_at      timestamptz not null default now()
);

-- Villkoren som namngivna villkor, så att en andra körning byter dem i stället för
-- att lägga till dubbletter (samma mönster som 183 och 211).
alter table public.ka_installningar drop constraint if exists ka_installningar_en_rad_check;
alter table public.ka_installningar add constraint ka_installningar_en_rad_check check (id);

alter table public.ka_installningar drop constraint if exists ka_installningar_falt_check;
alter table public.ka_installningar add constraint ka_installningar_falt_check
  check ((pausad_av is null or length(pausad_av) <= 80)
     and (sparr is null or sparr in ('sakringen', 'manadstaket')));

insert into public.ka_installningar (id) values (true) on conflict (id) do nothing;

comment on table public.ka_installningar is
  'Den kodande agentens dirigent: pausen och spärren, en enda rad. Planen 2026-12-13 uppgift 1.9. Migration 212.';
comment on column public.ka_installningar.aterupptagen_at is
  'När pausen senast togs bort. Säkringen räknar bara varv som slutat efter den. Migration 212.';

alter table public.ka_installningar enable row level security;

drop policy if exists ka_installningar_backend on public.ka_installningar;
create policy ka_installningar_backend on public.ka_installningar
  for all to snajp_app
  using (nullif(current_setting('app.tenant_id', true), '') is null)
  with check (nullif(current_setting('app.tenant_id', true), '') is null);

revoke all on table public.ka_installningar from public;

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'snajp_web') then
    revoke all on table public.ka_installningar from snajp_web;
  end if;
  if exists (select 1 from pg_roles where rolname = 'snajp_app') then
    revoke delete, truncate on table public.ka_installningar from snajp_app;
    grant select, insert, update on table public.ka_installningar to snajp_app;
  end if;
end;
$$;
