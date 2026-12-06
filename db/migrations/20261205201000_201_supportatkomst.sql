-- 201: supportåtkomsten, och kundbesökets läsningar i åtkomstloggen.
--
-- ## Varför
--
-- Planen P10 ("Isolering som går att visa"): en kund ska kunna se och styra när
-- Snajps personal får öppna kundens arbetsyta, och se vad som då lästes.
--
--   * Kundbesöket (042) loggades som EN rad när det öppnades (123). Vad admin
--     sedan läste i arbetsytan syntes inte. Nu loggas varje anrop under ett
--     kundbesök som läsning eller ändring, med ruttens mall.
--   * Kunden hade ingen egen vy av loggen. `kundens_atkomstlogg` lämnar kundens
--     egna rader utan adminens id.
--   * Kunden kunde inte säga nej. `ss_supportatkomst` bär till när kunden har
--     tillåtit åtkomst, och `supportatkomst_galler` är frågan kundbesöket
--     ställer. OM frågan ställs avgörs av flaggan SUPPORTATKOMST_KRAVS i
--     appen (av som standard, se DEPLOY.md): migrationen ändrar inget beteende
--     i sig.
--
-- ## Vem som får skriva
--
-- Raden i ss_supportatkomst skrivs av backenden i kundens omfång (snajp_app,
-- radnivåskydd på tenant_id), aldrig av webben. Den som tittar som kunden kan
-- inte ge sig själv åtkomst: backenden nekar skrivningen under ett kundbesök
-- (app/api/sakerhet.py), och snajp_web har ingen rättighet på tabellen.
--
-- Additiv och idempotent: kan köras om utan verkan.

create table if not exists public.ss_supportatkomst (
  tenant_id     uuid primary key references public.ss_tenants(id) on delete cascade,
  -- Null eller passerad tid: ingen åtkomst.
  tillaten_till timestamptz,
  -- Vem hos kunden som satte värdet: 'kund' i dag, en roll när P11 finns.
  -- Aldrig ett namn eller en mejladress.
  satt_av       text not null default 'kund',
  updated_at    timestamptz not null default now()
);

alter table public.ss_supportatkomst enable row level security;
alter table public.ss_supportatkomst force row level security;
drop policy if exists tenant_isolation on public.ss_supportatkomst;
create policy tenant_isolation on public.ss_supportatkomst
  using (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid)
  with check (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid);

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'snajp_app') then
    grant select, insert, update on table public.ss_supportatkomst to snajp_app;
  end if;
  if exists (select 1 from pg_roles where rolname = 'snajp_web') then
    revoke all on table public.ss_supportatkomst from snajp_web;
  end if;
end $$;

comment on table public.ss_supportatkomst is
  'Supportåtkomsten (201): till när kunden har tillåtit att Snajps personal '
  'öppnar arbetsytan. Skrivs bara av kunden själv genom backenden. Speglas '
  'inte till development.';

-- ---------------------------------------------------------------------------
-- Kundens arbetsyta → kundens tenant. En slug är arbetsytans eller tenantens.
-- ---------------------------------------------------------------------------

create or replace function public._kund_for_slug(p_slug text)
returns uuid
language sql
stable
security definer
set search_path = public, pg_temp
as $$
  select coalesce(
    (select w.ss_tenant_id from public.workspaces w where w.slug = p_slug and w.ss_tenant_id is not null limit 1),
    (select t.id from public.ss_tenants t where t.slug = p_slug limit 1)
  );
$$;

revoke all on function public._kund_for_slug(text) from public;

-- ---------------------------------------------------------------------------
-- Frågan kundbesöket ställer: har kunden tillåtit åtkomst just nu?
-- ---------------------------------------------------------------------------
--
-- Bara en plattformsadmin får ett svar. För alla andra är svaret nej, så att
-- funktionen inte blir ett sätt att se vilka kunder som har öppnat.

create or replace function public.supportatkomst_galler(p_slug text)
returns boolean
language plpgsql
stable
security definer
set search_path = public, pg_temp
as $$
declare
  anropare uuid := nullif(current_setting('app.user_id', true), '')::uuid;
begin
  if anropare is null
     or not exists (select 1 from public.platform_admins where user_id = anropare) then
    return false;
  end if;
  return exists (
    select 1 from public.ss_supportatkomst s
     where s.tenant_id = public._kund_for_slug(p_slug)
       and s.tillaten_till is not null
       and s.tillaten_till > now()
  );
end;
$$;

revoke all on function public.supportatkomst_galler(text) from public;
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'anon') then
    revoke execute on function public.supportatkomst_galler(text) from anon;
  end if;
  if exists (select 1 from pg_roles where rolname = 'snajp_web') then
    grant execute on function public.supportatkomst_galler(text) to snajp_web;
  end if;
  if exists (select 1 from pg_roles where rolname = 'authenticated') then
    grant execute on function public.supportatkomst_galler(text) to authenticated;
  end if;
end $$;

-- ---------------------------------------------------------------------------
-- Åtkomstloggen: ett kundbesök med metod är en läsning eller en ändring.
-- ---------------------------------------------------------------------------
--
-- Samma funktion som i 123, med tre skillnader:
--
--   * Förut blev varje rad i kanalen kundbesok 'oppna'. Nu är den 'oppna' bara
--     utan metod (själva öppnandet), och annars 'las' eller 'andra' som för
--     master-nyckeln.
--   * Kanalen 'kund': kundens egen fråga mot den skyddade uteslutningslistan
--     (200, POST /api/leads/uteslutning/finns). Åtgärden är 'fraga' och aktören
--     'kund'. Vägen, aldrig värdet. Granskningen av P10 2026-12-06: frågorna
--     syntes inte någonstans.
--   * Gallringen (365 dagar) körs i ungefär vart hundrade anrop, inte i varje:
--     varje kundbesök ger nu en rad per anrop, och en radering i varje
--     skrivning var en onödig fråga mot tabellen.

alter table public.audit_logs drop constraint if exists audit_logs_kanal_check;
alter table public.audit_logs
  add constraint audit_logs_kanal_check
  check (kanal is null or kanal in ('master', 'kundbesok', 'kund'));

create or replace function public.logga_adminatkomst(
  p_kanal      text,
  p_admin      uuid,
  p_tenant     uuid,
  p_metod      text,
  p_resurs     text,
  p_entity     uuid default null,
  p_request_id text default null
)
returns boolean
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  v_admin  uuid;
  v_tenant uuid;
  v_metod  text := upper(left(coalesce(p_metod, ''), 10));
begin
  if p_kanal not in ('master', 'kundbesok', 'kund') then
    raise exception 'okänd kanal %', p_kanal;
  end if;

  -- Bara en admin som finns räknas; ett påhittat id ger en rad utan admin.
  select pa.user_id into v_admin
    from public.platform_admins pa where pa.user_id = p_admin;
  -- En kund som inte finns (fel id i sökvägen) ger en rad utan kund, inte ett
  -- fel: anropet ska loggas även när det svarar 404.
  select t.id into v_tenant from public.ss_tenants t where t.id = p_tenant;

  insert into public.audit_logs
    (workspace_id, actor_user_id, action, entity_type, entity_id, metadata,
     tenant_id, kanal, aktor, metod, resurs, request_id)
  values
    (null, case when p_kanal = 'kund' then null else v_admin end,
     case when p_kanal = 'kund' then 'fraga'
          when p_kanal = 'kundbesok' and v_metod = '' then 'oppna'
          when v_metod in ('GET', 'HEAD', 'OPTIONS') then 'las'
          else 'andra' end,
     case when p_kanal = 'kundbesok' then 'arbetsyta'
          when p_kanal = 'kund' then 'uteslutning'
          else 'admin_api' end,
     p_entity, '{}'::jsonb,
     v_tenant, p_kanal,
     case when p_kanal = 'kund' then 'kund'
          when v_admin is not null then 'plattformsadmin'
          when p_kanal = 'master' then 'master-nyckel'
          else 'okand' end,
     nullif(v_metod, ''), left(p_resurs, 300), left(p_request_id, 64));

  -- Gallringen: 365 dagar, bara åtkomstloggens rader, i ungefär vart hundrade
  -- anrop. Ingen rad blir kvar mer än några anrop över tiden.
  if random() < 0.01 then
    delete from public.audit_logs
     where kanal is not null
       and created_at < now() - interval '365 days';
  end if;

  return v_admin is not null;
end;
$$;

-- ---------------------------------------------------------------------------
-- Webben loggar ett anrop under ett kundbesök.
-- ---------------------------------------------------------------------------
--
-- Anropas av lib/snajp/kundbesokslogg.ts med ruttens mall (id:n och
-- frågesträng bort). Bara en plattformsadmin ger en rad: för alla andra gör
-- funktionen ingenting, så att den inte går att fylla loggen med.

create or replace function public.logga_kundbesok(p_slug text, p_metod text, p_resurs text)
returns void
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  anropare uuid := nullif(current_setting('app.user_id', true), '')::uuid;
begin
  if anropare is null
     or not exists (select 1 from public.platform_admins where user_id = anropare) then
    return;
  end if;
  if coalesce(p_metod, '') = '' then
    return;
  end if;
  perform public.logga_adminatkomst('kundbesok', anropare, public._kund_for_slug(p_slug),
                                    p_metod, left(coalesce(p_resurs, ''), 300));
end;
$$;

revoke all on function public.logga_kundbesok(text, text, text) from public;
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'anon') then
    revoke execute on function public.logga_kundbesok(text, text, text) from anon;
  end if;
  if exists (select 1 from pg_roles where rolname = 'snajp_web') then
    grant execute on function public.logga_kundbesok(text, text, text) to snajp_web;
  end if;
  if exists (select 1 from pg_roles where rolname = 'authenticated') then
    grant execute on function public.logga_kundbesok(text, text, text) to authenticated;
  end if;
end $$;

-- ---------------------------------------------------------------------------
-- Kunden läser sin egen åtkomstlogg.
-- ---------------------------------------------------------------------------
--
-- Bara kundens egna rader, och bara i kundens omfång: p_tenant måste vara
-- samma kund som anslutningen är satt till (app.tenant_id). Adminens id lämnas
-- aldrig ut; aktören är 'support' (en person hos Snajp), 'system'
-- (master-nyckeln utan styrkt person, till exempel ett skript eller ett jobb)
-- eller 'kund' (kundens egen fråga mot den skyddade listan).

create or replace function public.kundens_atkomstlogg(p_tenant uuid, p_limit integer default 100)
returns table (nar timestamptz, kanal text, atgard text, resurs text, aktor text)
language plpgsql
stable
security definer
set search_path = public, pg_temp
as $$
begin
  if p_tenant is null
     or p_tenant is distinct from nullif(current_setting('app.tenant_id', true), '')::uuid then
    return;
  end if;
  return query
    select a.created_at, a.kanal, a.action, a.resurs,
           case when a.kanal = 'kund' then 'kund'
                when a.actor_user_id is not null then 'support' else 'system' end
      from public.audit_logs a
     where a.tenant_id = p_tenant
       and a.kanal is not null
     order by a.created_at desc
     limit least(greatest(coalesce(p_limit, 100), 1), 500);
end;
$$;

revoke all on function public.kundens_atkomstlogg(uuid, integer) from public;
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'snajp_app') then
    grant execute on function public.kundens_atkomstlogg(uuid, integer) to snajp_app;
  end if;
end $$;

comment on function public.kundens_atkomstlogg(uuid, integer) is
  'Kundens egen vy av åtkomstloggen (201): när, kanal, åtgärd, ruttens mall '
  'och om aktören var en person hos Snajp eller systemet. Aldrig adminens id.';
