-- 195: produkten som projekt, mejlupplägg och test (planen
-- docs/PLAN-BUDDY-2026-12-04.md, P6; stegspecen docs/plan-buddy/p6.md).
--
-- Förut var kundens produkter en JSON-lista i agent_configs.settings
-- ("produkter": [{namn, nytta}]), och utkastens struktur ett val mellan A och B
-- vid varje körning. Nu är produkten en rad med egen målgrupp, egna upplägg
-- för mejlen och ett eget test, så att en kund kan pröva upplägg mot varandra.
--
-- 1. leads_produkter: en rad per produkt. `malgrupp` är {segment, offentlig_sektor},
--    `lankar` [{etikett, url}]. `avsandare_id` pekar på kundens avsändare (P2,
--    tabellen ss_avsandare); främmande nyckeln läggs till när båda finns.
-- 2. leads_upplagg: ett upplägg för mejlen. `bas` 'a' och 'b' är de låsta
--    uppläggen (blocken i app/leads/erbjudanden.py och utkaststruktur.py, facit
--    INV-LEADS-UTKAST-002), 'eget' bygger sitt block ur `falt`
--    (app/leads/upplagg.py). `exempel` är provutkastets förlopp och utfall.
-- 3. leads_tester: två till fyra armar, var och en ett upplägg och eventuellt
--    ett erbjudande, med vikt. Armarna ändras inte efter start.
-- 4. prospects.produkt_id, outreach_threads.upplagg_id, test_id och test_arm:
--    vilken produkt leadet hör till och vilket upplägg (och vilken arm i vilket
--    test) trådens första mejl skrevs i. outreach_threads.struktur får 'eget'.
-- 5. Flytten: varje rad i settings.produkter blir en produktrad, och varje
--    produkt får de låsta uppläggen A och B. JSON-listan står kvar som reserv:
--    koden läser tabellen först (app/leads/produkter.py).
--
-- Tabellerna är kundens inställningar, som agent_configs och offers: de synkas
-- inte main → development (scripts/railway_synk.py), och app/leads/produkter.py
-- gör samma flytt för en kund vars tabell är tom.
--
-- Additiv och idempotent: körs den om rörs ingen befintlig rad.

create table if not exists public.leads_produkter (
  id            uuid primary key default gen_random_uuid(),
  tenant_id     uuid not null references public.ss_tenants(id) on delete cascade,
  namn          text not null check (length(btrim(namn)) between 1 and 80),
  nytta         text not null default '' check (length(nytta) <= 400),
  instruktion   text not null default '' check (length(instruktion) <= 600),
  lankar        jsonb not null default '[]'::jsonb check (jsonb_typeof(lankar) = 'array'),
  malgrupp      jsonb not null default '{}'::jsonb check (jsonb_typeof(malgrupp) = 'object'),
  avsandare_id  uuid,
  ordning       integer not null default 0,
  arkiverad     boolean not null default false,
  created_at    timestamptz not null default now(),
  updated_at    timestamptz not null default now()
);

create unique index if not exists leads_produkter_namn_unikt
  on public.leads_produkter (tenant_id, lower(namn)) where not arkiverad;
create index if not exists leads_produkter_ordning_idx
  on public.leads_produkter (tenant_id, ordning, created_at);

create table if not exists public.leads_upplagg (
  id          uuid primary key default gen_random_uuid(),
  tenant_id   uuid not null references public.ss_tenants(id) on delete cascade,
  produkt_id  uuid not null references public.leads_produkter(id) on delete cascade,
  namn        text not null check (length(btrim(namn)) between 1 and 60),
  bas         text not null default 'eget' check (bas in ('a', 'b', 'eget')),
  falt        jsonb not null default '{}'::jsonb check (jsonb_typeof(falt) = 'object'),
  last        boolean not null default false,
  standard    boolean not null default false,
  arkiverad   boolean not null default false,
  exempel     jsonb,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now(),
  -- Ett låst upplägg är A eller B, och ett eget är aldrig låst.
  constraint leads_upplagg_last_ar_a_eller_b check (last = (bas in ('a', 'b')))
);

create unique index if not exists leads_upplagg_ett_last_per_bas
  on public.leads_upplagg (produkt_id, bas) where last;
create unique index if not exists leads_upplagg_en_standard
  on public.leads_upplagg (produkt_id) where standard;
create index if not exists leads_upplagg_produkt_idx
  on public.leads_upplagg (tenant_id, produkt_id, created_at);

create table if not exists public.leads_tester (
  id           uuid primary key default gen_random_uuid(),
  tenant_id    uuid not null references public.ss_tenants(id) on delete cascade,
  produkt_id   uuid not null references public.leads_produkter(id) on delete cascade,
  armar        jsonb not null check (jsonb_typeof(armar) = 'array' and jsonb_array_length(armar) between 2 and 4),
  status       text not null default 'aktivt' check (status in ('aktivt', 'pausat', 'avslutat')),
  created_at   timestamptz not null default now(),
  updated_at   timestamptz not null default now(),
  avslutat_at  timestamptz
);

create unique index if not exists leads_tester_ett_oavslutat
  on public.leads_tester (produkt_id) where status <> 'avslutat';
create index if not exists leads_tester_produkt_idx
  on public.leads_tester (tenant_id, produkt_id, created_at desc);

alter table public.prospects add column if not exists produkt_id uuid;
alter table public.outreach_threads add column if not exists upplagg_id uuid;
alter table public.outreach_threads add column if not exists test_id uuid;
alter table public.outreach_threads add column if not exists test_arm text;

do $$
begin
  if not exists (select 1 from pg_constraint where conname = 'prospects_produkt_id_fkey') then
    alter table public.prospects add constraint prospects_produkt_id_fkey
      foreign key (produkt_id) references public.leads_produkter(id) on delete set null;
  end if;
  if not exists (select 1 from pg_constraint where conname = 'outreach_threads_upplagg_id_fkey') then
    alter table public.outreach_threads add constraint outreach_threads_upplagg_id_fkey
      foreign key (upplagg_id) references public.leads_upplagg(id) on delete set null;
  end if;
  if not exists (select 1 from pg_constraint where conname = 'outreach_threads_test_id_fkey') then
    alter table public.outreach_threads add constraint outreach_threads_test_id_fkey
      foreign key (test_id) references public.leads_tester(id) on delete set null;
  end if;
end $$;

create index if not exists prospects_produkt_idx
  on public.prospects (tenant_id, produkt_id) where produkt_id is not null;
create index if not exists outreach_threads_test_idx
  on public.outreach_threads (tenant_id, test_id) where test_id is not null;

alter table public.outreach_threads drop constraint if exists outreach_threads_test_arm_check;
alter table public.outreach_threads add constraint outreach_threads_test_arm_check
  check (test_arm is null or length(test_arm) <= 40);

-- Strukturen (116) får det egna uppläggget bredvid A och B.
alter table public.outreach_threads drop constraint if exists outreach_threads_struktur_check;
alter table public.outreach_threads add constraint outreach_threads_struktur_check
  check (struktur is null or struktur in ('a', 'b', 'eget'));

-- Radnivåskydd och rättigheter, som de andra kundtabellerna.
do $$
declare
  t text;
begin
  foreach t in array array['leads_produkter', 'leads_upplagg', 'leads_tester'] loop
    execute format('alter table public.%I enable row level security', t);
    execute format('alter table public.%I force row level security', t);
    execute format('drop policy if exists tenant_isolation on public.%I', t);
    execute format(
      'create policy tenant_isolation on public.%I '
      'using (tenant_id = nullif(current_setting(''app.tenant_id'', true), '''')::uuid) '
      'with check (tenant_id = nullif(current_setting(''app.tenant_id'', true), '''')::uuid)', t);
    if exists (select 1 from pg_roles where rolname = 'snajp_app') then
      execute format('grant select, insert, update, delete on table public.%I to snajp_app', t);
    end if;
  end loop;
end $$;

-- Flytten. Bara namn som kunden inte redan har som rad (arkiverade räknas, så
-- att en borttagen produkt inte kommer tillbaka), och bara den första av två
-- rader med samma namn i listan. Segmenten och offentlig sektor, som förut var
-- kundens, följer med till den första produktens målgrupp.
with rader as (
  select c.tenant_id,
         left(btrim(p.v->>'namn'), 80) as namn,
         left(btrim(coalesce(p.v->>'nytta', '')), 400) as nytta,
         (p.ord - 1)::integer as ordning,
         c.settings,
         row_number() over (
           partition by c.tenant_id, lower(left(btrim(p.v->>'namn'), 80)) order by p.ord
         ) as kopia
    from public.agent_configs c
   cross join lateral jsonb_array_elements(
     case when jsonb_typeof(c.settings->'produkter') = 'array' then c.settings->'produkter' else '[]'::jsonb end
   ) with ordinality as p(v, ord)
   where c.agent_type = 'leads'
     and jsonb_typeof(p.v) = 'object'
     and btrim(coalesce(p.v->>'namn', '')) <> ''
     and p.ord <= 8
)
insert into public.leads_produkter (tenant_id, namn, nytta, ordning, malgrupp)
select r.tenant_id, r.namn, r.nytta, r.ordning,
       case when r.ordning = 0 then jsonb_strip_nulls(jsonb_build_object(
              'segment', case when jsonb_typeof(r.settings->'segment') = 'array' then r.settings->'segment' end,
              'offentlig_sektor', case when jsonb_typeof(r.settings->'offentlig_sektor') = 'boolean'
                                       then r.settings->'offentlig_sektor' end))
            else '{}'::jsonb end
  from rader r
 where r.kopia = 1
   and not exists (
     select 1 from public.leads_produkter x
      where x.tenant_id = r.tenant_id and lower(x.namn) = lower(r.namn)
   );

-- De låsta uppläggen A och B för varje produkt som saknar dem. Standard är det
-- kunden hade för automatiska körningar (automation.struktur), annars A, och
-- sätts bara på en produkt som inte redan har ett standardupplägg.
insert into public.leads_upplagg (tenant_id, produkt_id, namn, bas, last, standard)
select p.tenant_id, p.id, b.namn, b.bas, true,
       b.bas = (case when c.settings->'automation'->>'struktur' = 'b' then 'b' else 'a' end)
       and not exists (select 1 from public.leads_upplagg s where s.produkt_id = p.id and s.standard)
  from public.leads_produkter p
 cross join (values ('a', 'A, utförlig'), ('b', 'B, kort och rakt på')) as b(bas, namn)
  left join public.agent_configs c on c.tenant_id = p.tenant_id and c.agent_type = 'leads'
 where not exists (
   select 1 from public.leads_upplagg u where u.produkt_id = p.id and u.bas = b.bas and u.last
 );

comment on table public.leads_produkter is
  'Kundens produkter som rader (migration 195). Läses före agent_configs.settings.produkter, '
  'som skrivs om härifrån (app/leads/produkter.py).';
comment on table public.leads_upplagg is
  'Mejlens upplägg per produkt (migration 195): A och B låsta, egna byggda ur fälten '
  '(app/leads/upplagg.py).';
comment on table public.leads_tester is
  'Test av två till fyra upplägg mot varandra per produkt (migration 195, app/leads/upplaggstest.py).';
