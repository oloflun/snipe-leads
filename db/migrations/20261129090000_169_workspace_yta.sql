-- 169: Växlingen per arbetsyta, dagens arbetsyta eller Snajp CRM.
--
-- Steg 6.1 (docs/crm/VAXLINGEN-TILL-MAIN.md § 2 etapp E, punkt X-13): en kund
-- ska gå att flytta till det nya gränssnittet och tillbaka utan deploy och
-- utan att andra kunder påverkas. Webben läser läget i lib/vaxling.ts, och det
-- gäller bara när miljövariabeln CRM_FOR_KUNDER=1 är satt. Utan den gör
-- kolumnen ingenting.
--
-- workspaces.settings: arbetsytans inställningar som jsonb. I dag bara
--   `yta`: 'crm' (det nya gränssnittet) eller 'klassisk' (dagens arbetsyta).
--   Saknas nyckeln är arbetsytan klassisk. Kolumnen läses redan av
--   `select w.*` i lib/workspace.ts, så inget i webben behöver ändras för att
--   den finns.
--
-- Skrivs bara av plattformsadmin, genom set_workspace_yta. Samma skäl som 063:
-- en UPDATE-policy på workspaces gäller raden och hade öppnat slug och
-- ss_tenant_id, och adminen skriver en annan arbetsyta än sin egen.
--
-- Additiv och idempotent.

alter table public.workspaces
  add column if not exists settings jsonb not null default '{}'::jsonb;

alter table public.workspaces
  drop constraint if exists workspaces_settings_yta_check;

alter table public.workspaces
  add constraint workspaces_settings_yta_check check (
    settings->>'yta' is null or settings->>'yta' in ('crm', 'klassisk')
  );

comment on column public.workspaces.settings is
  'Arbetsytans inställningar. yta: crm | klassisk (migration 169, lib/vaxling.ts). '
  'Saknas yta är arbetsytan klassisk. Skrivs bara genom set_workspace_yta.';

-- ---------------------------------------------------------------------------
-- Skrivningen. Grindad på platform_admins, adresserad på ss_tenant_id som 063.
-- ---------------------------------------------------------------------------

create or replace function public.set_workspace_yta(mal_tenant uuid, ny text)
returns text
language plpgsql
security definer
set search_path to 'public', 'pg_temp'
as $$
declare
  anvandare uuid := nullif(current_setting('app.user_id', true), '')::uuid;
  resultat text;
begin
  if anvandare is null then
    raise exception 'ingen inloggad användare';
  end if;

  if not exists (select 1 from public.platform_admins where user_id = anvandare) then
    -- Samma svar som en okänd tenant: ett särskilt behörighetsfel bekräftar
    -- att arbetsytan finns.
    raise exception 'arbetsytan finns inte';
  end if;

  if ny is null or ny not in ('crm', 'klassisk') then
    raise exception 'okänt läge: %', coalesce(ny, 'null');
  end if;

  update public.workspaces
     set settings = coalesce(settings, '{}'::jsonb) || jsonb_build_object('yta', ny)
   where ss_tenant_id = mal_tenant
  returning settings->>'yta' into resultat;

  if resultat is null then
    raise exception 'arbetsytan finns inte';
  end if;

  return resultat;
end;
$$;

-- ---------------------------------------------------------------------------
-- Läsningen. Samma grind, samma svar på en okänd tenant.
-- ---------------------------------------------------------------------------

create or replace function public.admin_workspace_yta(mal_tenant uuid)
returns text
language plpgsql
security definer
set search_path to 'public', 'pg_temp'
as $$
declare
  anvandare uuid := nullif(current_setting('app.user_id', true), '')::uuid;
  hittad boolean;
  resultat text;
begin
  if anvandare is null then
    raise exception 'ingen inloggad användare';
  end if;

  if not exists (select 1 from public.platform_admins where user_id = anvandare) then
    raise exception 'arbetsytan finns inte';
  end if;

  select true, coalesce(settings->>'yta', 'klassisk') into hittad, resultat
    from public.workspaces
   where ss_tenant_id = mal_tenant;

  if hittad is null then
    raise exception 'arbetsytan finns inte';
  end if;

  return resultat;
end;
$$;

revoke all on function public.set_workspace_yta(uuid, text) from public;
revoke all on function public.admin_workspace_yta(uuid) from public;

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'snajp_web') then
    grant execute on function public.set_workspace_yta(uuid, text) to snajp_web;
    grant execute on function public.admin_workspace_yta(uuid) to snajp_web;
  end if;
  if exists (select 1 from pg_roles where rolname = 'authenticated') then
    grant execute on function public.set_workspace_yta(uuid, text) to authenticated;
    grant execute on function public.admin_workspace_yta(uuid) to authenticated;
  end if;
end $$;

comment on function public.set_workspace_yta(uuid, text) is
  'Plattformsadmin flyttar en arbetsyta mellan dagens arbetsyta (klassisk) och '
  'Snajp CRM (crm). Gäller bara med CRM_FOR_KUNDER=1 i webben.';
comment on function public.admin_workspace_yta(uuid) is
  'Plattformsadmin läser en arbetsytas läge (klassisk eller crm).';
