-- 193: om ett användar-id står i platform_admins, för api:ts adminbevis.
--
-- Orkestratörens beslut 2026-12-06 (granskningen S9, docs/BESLUT.md):
-- plattformsadmin ska se driftens uppgifter (kostnaden och felets klassnamn)
-- i körningsvyn och spåret när hen besöker en kund med kundens nyckel.
-- Next-proxyn skickar ett HMAC-bevis med adminens id
-- (snajp-support/app/api/adminbevis.py); api:t godtar det bara om id:t står
-- i platform_admins. snajp_app kan inte läsa tabellen (RLS, policyn gäller
-- bara `authenticated` och den egna raden, migration 033), så uppslaget går
-- genom en säkerhetsdefinierad funktion, samma villkor som
-- logga_adminatkomst (123) prövar admin med.
--
-- Funktionen svarar bara ja eller nej för ett givet id. Den räknar inte upp
-- några admins. Additiv och idempotent. Körs den inte svarar appen nej
-- (fail-closed): admin ser då fälten strippade som en kund, inget mer.

create or replace function public.ar_plattformsadmin(p_user uuid)
returns boolean
language sql
stable
security definer
set search_path = public, pg_temp
as $$
  select exists (select 1 from public.platform_admins pa where pa.user_id = p_user);
$$;

revoke all on function public.ar_plattformsadmin(uuid) from public;
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'snajp_app') then
    grant execute on function public.ar_plattformsadmin(uuid) to snajp_app;
  end if;
end;
$$;

comment on function public.ar_plattformsadmin(uuid) is
  'Om id:t står i platform_admins (193). Anropas av snajp-support '
  '(app/api/adminbevis.py) när ett adminbevis prövas; räknar aldrig upp admins.';
