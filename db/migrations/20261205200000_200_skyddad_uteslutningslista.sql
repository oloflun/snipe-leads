-- 200: skyddad uteslutningslista (planen P10, docs/plan-buddy/p10.md steg 4).
--
-- Kundens befintliga kunder laddades förut upp i klartext som en lista med
-- kalla='crm' (migration 098): bolagsnamn, organisationsnummer, kontaktperson
-- och adress i lead_list_items. Listan finns för EN sak, att Iris och
-- listbygget ska hoppa över bolagen, och för det behövs inte klartexten.
--
-- Nu räknar webbläsaren om organisationsnummer, bolagsnamn och domän till
-- kontrollsummor (HMAC-SHA256 med ett salt per kund) innan något lämnar den.
-- Servern får bara summorna och jämför en kandidats summor mot dem.
--
-- 1. lead_lists.skyddad: listan bär inga rader i lead_list_items.
-- 2. uteslutning_summor: en rad per bolag, bara summor.
-- 3. uteslutning_salt: kundens salt, i en EGEN tabell. Varken listans rad
--    eller summornas rad bär saltet, så en kopia av en av tabellerna räcker
--    inte för att pröva ett bolag.
--
-- Vad skyddet är och inte är står i docs/plan-buddy/p10.md (Agentens val 4):
-- listan går inte att läsa ut, men den som har både saltet och summorna kan
-- pröva om ett visst bolag står på den.
--
-- Ingen av de två nya tabellerna speglas till development
-- (scripts/railway_synk.py: SYNK), och en skyddad lista räknas där som en rad
-- som aldrig synkas. snajp_web får inga rättigheter: webben läser dem aldrig.
--
-- Additiv och idempotent.

alter table public.lead_lists
  add column if not exists skyddad boolean not null default false;

comment on column public.lead_lists.skyddad is
  'Skyddad uteslutningslista (200): raderna står som kontrollsummor i '
  'uteslutning_summor, aldrig i lead_list_items.';

create table if not exists public.uteslutning_summor (
  id         uuid primary key default gen_random_uuid(),
  tenant_id  uuid not null references public.ss_tenants(id) on delete cascade,
  list_id    uuid not null references public.lead_lists(id) on delete cascade,
  -- Ett bolag: summan av organisationsnumret, av namnet och av domänerna
  -- (webbplatsens och mejladressens), de som fanns i kundens fil.
  summor     text[] not null,
  created_at timestamptz not null default now(),
  constraint uteslutning_summor_antal check (cardinality(summor) between 1 and 4),
  -- 64 hextecken per summa: en rad kan inte bära klartext.
  constraint uteslutning_summor_form
    check (array_to_string(summor, ',') ~ '^[0-9a-f]{64}(,[0-9a-f]{64})*$')
);

create index if not exists uteslutning_summor_lista_idx on public.uteslutning_summor (list_id);
create index if not exists uteslutning_summor_tenant_idx on public.uteslutning_summor (tenant_id);
create index if not exists uteslutning_summor_gin_idx on public.uteslutning_summor using gin (summor);

alter table public.uteslutning_summor enable row level security;
alter table public.uteslutning_summor force row level security;
drop policy if exists tenant_isolation on public.uteslutning_summor;
create policy tenant_isolation on public.uteslutning_summor
  using (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid)
  with check (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid);

create table if not exists public.uteslutning_salt (
  tenant_id  uuid primary key references public.ss_tenants(id) on delete cascade,
  salt       text not null check (salt ~ '^[0-9a-f]{64}$'),
  created_at timestamptz not null default now()
);

alter table public.uteslutning_salt enable row level security;
alter table public.uteslutning_salt force row level security;
drop policy if exists tenant_isolation on public.uteslutning_salt;
create policy tenant_isolation on public.uteslutning_salt
  using (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid)
  with check (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid);

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'snajp_app') then
    grant select, insert, delete on table public.uteslutning_summor to snajp_app;
    -- Saltet byts aldrig: en ny rad hade gjort varje sparad summa oläslig.
    -- Revoke först: standardrättigheterna (009, 041, 087) ger approllen
    -- update och delete på varje ny tabell, och grant tar inte bort dem.
    revoke update, delete, truncate on table public.uteslutning_salt from snajp_app;
    grant select, insert on table public.uteslutning_salt to snajp_app;
  end if;
  if exists (select 1 from pg_roles where rolname = 'snajp_web') then
    revoke all on table public.uteslutning_summor from snajp_web;
    revoke all on table public.uteslutning_salt from snajp_web;
  end if;
end $$;

comment on table public.uteslutning_summor is
  'Skyddad uteslutningslista (200): en rad per bolag, bara kontrollsummor '
  '(HMAC-SHA256 med kundens salt ur uteslutning_salt). Aldrig klartext. '
  'Speglas inte till development.';
comment on table public.uteslutning_salt is
  'Kundens salt för den skyddade uteslutningslistan (200). Egen tabell, så att '
  'summorna och saltet aldrig står i samma rad. Speglas inte till development.';
