-- 207: plattformsadmin läser en kunds konton (Anton 2026-12-08).
--
-- Admin › Kunder › Uppgifter och kontakter › Inloggning visade "Arbetsytan har
-- inga konton" för kunder som har ett konto. lib/actions/adminkonton.ts läste
-- profiles och auth.users med webbens roll utan app.user_id, och profiles
-- släpper bara igenom den egna arbetsytans rader (policyn "members can manage
-- own profile") eller snajp_app utan kund. Kontot fanns hela tiden; läsningen
-- såg det inte. Gällde main och development.
--
-- Den här funktionen prövar själv att anroparen (app.user_id) är plattformsadmin,
-- som admin_byt_inloggningsmejl (185), och lämnar bara de fält Inloggning visar.
-- Additiv och idempotent.

create or replace function public.admin_kundkonton(p_tenant uuid)
returns table (
  id uuid,
  email text,
  full_name text,
  role text,
  har_losenord boolean,
  bekraftad boolean,
  plattformsadmin boolean,
  created_at text
)
language plpgsql
stable
security definer
set search_path = public, pg_temp
as $$
declare
  v_admin uuid := nullif(current_setting('app.user_id', true), '')::uuid;
begin
  if v_admin is null
     or not exists (select 1 from public.platform_admins a where a.user_id = v_admin) then
    return;
  end if;
  return query
    select u.id, u.email::text, p.full_name::text, p.role::text,
           coalesce(u.encrypted_password, '') <> '',
           u.email_confirmed_at is not null,
           exists (select 1 from public.platform_admins a where a.user_id = u.id),
           u.created_at::text
      from public.workspaces w
      join public.profiles p on p.workspace_id = w.id
      join auth.users u on u.id = p.id
     where w.ss_tenant_id = p_tenant
     order by u.created_at;
end;
$$;

comment on function public.admin_kundkonton(uuid) is
  'Kundens konton för Admin › Kunder › Inloggning (207). Svarar bara när '
  'app.user_id är en plattformsadmin; annars inga rader.';

revoke all on function public.admin_kundkonton(uuid) from public;

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'anon') then
    revoke all on function public.admin_kundkonton(uuid) from anon;
  end if;
  if exists (select 1 from pg_roles where rolname = 'snajp_web') then
    grant execute on function public.admin_kundkonton(uuid) to snajp_web;
  end if;
end;
$$;
