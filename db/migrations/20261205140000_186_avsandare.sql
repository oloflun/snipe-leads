-- 186: kundens avsändare, mejlvalet, svarskoden och spårbarheten per mejl
-- (planen docs/PLAN-BUDDY-2026-12-04.md § P2 och tillägg A i
-- docs/plan-buddy/00-INSTRUKTION.md, stegspec docs/plan-buddy/p2.md).
--
-- Bakgrund: Serventus leadsmejl gick 2026-12-04 från plattformens adress, och
-- svaren gick inte att knyta till kunden. Ett kundutskick ska aldrig gå från
-- plattformens adress, och ett svar knyts till kund och tråd genom en kod i
-- svarsadressen, aldrig genom innehållet.
--
-- 1. ss_tenants.mejlval: hur kunden valt att skicka. Tomt (null) betyder att
--    valet inte är gjort: då stoppas varje godkännande och köläggning.
-- 2. ss_avsandare: en rad per adress kunden kan skicka från. `slag`:
--    egen (kundens verifierade domän), snajp (kundens adress på Snajps
--    avsändardomän), inkorg (en kopplad inkorg). `svarslage`: via_snajp
--    (svarsadressen bär trådens kod och svaret tas emot av Snajp) eller
--    direkt (svaret går till kundens inkorg eller vidare-adress).
--    `vidare_till` är adressen dit ett mottaget svar skickas vidare.
--    `signatur` och `anvandare_id` finns för signaturen per användare (P11)
--    och används inte än.
-- 3. outreach_threads.svarskod: trådens kod i svarsadressen. Slumpad i koden
--    (80 bitar), aldrig härledd ur kund eller tråd, så att den inte går att
--    gissa.
-- 4. outreach_messages.fran_adress, fran_namn, svar_till, leverantor_id:
--    avsändaren som mejlet faktiskt gick med och leverantörens id, på
--    utgående rader.
-- 5. Tre funktioner som security definer. Mottagningen av svar vet inte
--    vilken kund ett mejl hör till förrän koden slagits upp, och varje
--    radspärr här skopar på app.tenant_id. Funktionerna är den enda dörren
--    (samma mönster som 046): den som inte kan koden får ingenting.
--    Taket för Snajp-adresser är gemensamt för alla kunder och räknas därför
--    också över kundgränsen, men funktionen lämnar bara ett antal.
-- 6. Befintliga kunder som redan skickar får sitt val ifyllt (Agentens val 1
--    i stegspecen): en verifierad domän ger egen_doman, annars ger en aktiv
--    riktig inkorg inkorg. Övriga står tomma och får välja vid inloggning.
--
-- Additiv och idempotent.

alter table public.ss_tenants add column if not exists mejlval text;
alter table public.ss_tenants drop constraint if exists ss_tenants_mejlval_check;
alter table public.ss_tenants add constraint ss_tenants_mejlval_check
  check (mejlval is null or mejlval in ('egen_doman', 'inkorg', 'snajp_adress'));

create table if not exists public.ss_avsandare (
  id            uuid primary key default gen_random_uuid(),
  tenant_id     uuid not null references public.ss_tenants(id) on delete cascade,
  namn          text not null default '' check (length(namn) <= 120),
  adress        text not null check (length(adress) between 3 and 320 and adress = lower(adress)),
  slag          text not null check (slag in ('egen', 'snajp', 'inkorg')),
  signatur      text check (signatur is null or length(signatur) <= 4000),
  svarslage     text not null default 'direkt' check (svarslage in ('via_snajp', 'direkt')),
  vidare_till   text check (vidare_till is null or length(vidare_till) <= 320),
  anvandare_id  uuid,
  standard      boolean not null default false,
  created_at    timestamptz not null default now(),
  updated_at    timestamptz not null default now()
);

create unique index if not exists ss_avsandare_kund_adress_idx
  on public.ss_avsandare (tenant_id, adress);
-- Högst en standard per kund.
create unique index if not exists ss_avsandare_standard_idx
  on public.ss_avsandare (tenant_id) where standard;
-- En Snajp-adress pekar ut exakt en kund: mottagningen slår upp kunden på den.
create unique index if not exists ss_avsandare_snajpadress_idx
  on public.ss_avsandare (adress) where slag = 'snajp';

alter table public.ss_avsandare enable row level security;
alter table public.ss_avsandare force row level security;
drop policy if exists tenant_isolation on public.ss_avsandare;
create policy tenant_isolation on public.ss_avsandare
  using (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid)
  with check (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid);

comment on table public.ss_avsandare is
  'Kundens avsändare för leadsutskick (migration 186). Skrivs av '
  'app/leads/avsandare.py, läses av sändaren (scheduler._avsandaridentitet).';

alter table public.outreach_threads add column if not exists svarskod text;
alter table public.outreach_threads drop constraint if exists outreach_threads_svarskod_check;
alter table public.outreach_threads add constraint outreach_threads_svarskod_check
  check (svarskod is null or svarskod ~ '^[a-z2-7]{16}$');
create unique index if not exists outreach_threads_svarskod_idx
  on public.outreach_threads (svarskod) where svarskod is not null;

alter table public.outreach_messages add column if not exists fran_adress text;
alter table public.outreach_messages add column if not exists fran_namn text;
alter table public.outreach_messages add column if not exists svar_till text;
alter table public.outreach_messages add column if not exists leverantor_id text;
-- Dygnets utskick från avsändardomänen räknas på den här (ss_snajpadress_skickade).
create index if not exists outreach_messages_fran_skickat_idx
  on public.outreach_messages (sent_at) where fran_adress is not null;

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'snajp_app') then
    grant select, insert, update, delete on table public.ss_avsandare to snajp_app;
  end if;
end $$;

-- Koden i en svarsadress till kund och tråd. Okänd kod ger ingen rad.
create or replace function public.ss_svarskod_trad(p_kod text)
returns table (tenant_id uuid, thread_id uuid)
language sql
stable
security definer
set search_path = public, pg_temp
as $$
  select t.tenant_id, t.id
    from public.outreach_threads t
   where t.svarskod = lower(p_kod)
     and p_kod is not null and length(p_kod) = 16
   limit 1;
$$;

-- Kunden bakom en Snajp-adress. Okänd adress ger ingen rad.
create or replace function public.ss_snajpadress_kund(p_adress text)
returns table (tenant_id uuid, avsandare_id uuid)
language sql
stable
security definer
set search_path = public, pg_temp
as $$
  select a.tenant_id, a.id
    from public.ss_avsandare a
   where a.slag = 'snajp' and a.adress = lower(p_adress)
   limit 1;
$$;

-- Antalet utskick från en avsändardomän sedan en tidpunkt, över alla kunder.
-- Lämnar bara antalet: det gemensamma taket för Snajp-adresser.
create or replace function public.ss_snajpadress_skickade(p_doman text, p_fran timestamptz)
returns integer
language sql
stable
security definer
set search_path = public, pg_temp
as $$
  select count(*)::integer
    from public.outreach_messages m
   where m.sent_at >= p_fran
     and m.fran_adress is not null
     and p_doman is not null and p_doman <> ''
     and split_part(m.fran_adress, '@', 2) = lower(p_doman);
$$;

revoke all on function public.ss_svarskod_trad(text) from public;
revoke all on function public.ss_snajpadress_kund(text) from public;
revoke all on function public.ss_snajpadress_skickade(text, timestamptz) from public;
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'snajp_app') then
    grant execute on function public.ss_svarskod_trad(text) to snajp_app;
    grant execute on function public.ss_snajpadress_kund(text) to snajp_app;
    grant execute on function public.ss_snajpadress_skickade(text, timestamptz) to snajp_app;
  end if;
end $$;

-- Befintliga kunder som redan skickar: valet de gjort i handling.
-- Namnet viks till en rad och klipps till kolumnens tak, och svarsadressen förs
-- bara in när den är en adress (annars null, så att kravet på svarsväg visar
-- det): en rad som bröt mot kolumnernas villkor hade fällt migrationen
-- (granskningen av P2 2026-12-05, fynd 9 och orkestratörens beslut).
insert into public.ss_avsandare (tenant_id, namn, adress, slag, svarslage, vidare_till, standard)
select d.tenant_id,
       left(btrim(regexp_replace(coalesce(d.from_name, ''), '\s+', ' ', 'g')), 120),
       lower(d.from_local_part || '@' || d.sending_domain),
       'egen', 'direkt',
       case when length(btrim(d.reply_to)) <= 320
             and btrim(d.reply_to) ~* '^[a-z0-9.!#$%&''*+/=?^_`{|}~-]+@[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$'
            then lower(btrim(d.reply_to)) end,
       true
  from public.ss_sending_domains d
 where d.status = 'verified'
   and not exists (select 1 from public.ss_avsandare a where a.tenant_id = d.tenant_id and a.standard)
on conflict (tenant_id, adress) do nothing;

update public.ss_tenants t
   set mejlval = 'egen_doman'
 where t.mejlval is null
   and exists (select 1 from public.ss_sending_domains d where d.tenant_id = t.id and d.status = 'verified');

update public.ss_tenants t
   set mejlval = 'inkorg'
 where t.mejlval is null
   and exists (
     select 1 from public.ss_mailboxes m
      where m.tenant_id = t.id and m.status = 'active' and m.provider <> 'mock'
        and coalesce(m.address, '') <> ''
   );
