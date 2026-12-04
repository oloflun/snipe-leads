-- 170: En ny kund startar i Snajp CRM direkt efter onboardingen.
--
-- Antons beslut 2026-11-29: kunden som onboardas startar direkt i det nya
-- systemet, och onboardingflödet på hemsidan ska leda dit. Läget per arbetsyta
-- (migration 169) går bara att sätta av plattformsadmin, och först när
-- arbetsytan har en tenant, alltså efter att kunden skickat in onboardingen.
-- Då hade kunden redan omdirigerats till dagens app (K2-granskningen
-- 2026-11-29, fynd 1).
--
-- ny_kund_till_crm(): den inloggade sätter läget 'crm' på SIN EGEN arbetsyta,
-- och bara om läget aldrig satts. Ett läge som plattformsadmin valt (även
-- 'klassisk') skrivs aldrig över. Läsrollen kan inte anropa den med verkan.
-- Webben anropar den bara när CRM_FOR_KUNDER=1 och CRM_NYA_KUNDER=1
-- (lib/actions/onboarding.ts), så funktionen gör ingenting förrän flaggorna
-- slås på.
--
-- Additiv och idempotent.

create or replace function public.ny_kund_till_crm()
returns text
language plpgsql
security definer
set search_path to 'public', 'pg_temp'
as $$
declare
  anvandare uuid := nullif(current_setting('app.user_id', true), '')::uuid;
  egen uuid;
  resultat text;
begin
  if anvandare is null then
    raise exception 'ingen inloggad användare';
  end if;

  select p.workspace_id into egen
    from public.profiles p
   where p.id = anvandare
     and p.role is distinct from 'viewer';

  if egen is null then
    raise exception 'arbetsytan finns inte';
  end if;

  update public.workspaces
     set settings = coalesce(settings, '{}'::jsonb) || jsonb_build_object('yta', 'crm')
   where id = egen
     and coalesce(settings, '{}'::jsonb)->>'yta' is null;

  select coalesce(settings->>'yta', 'klassisk') into resultat
    from public.workspaces
   where id = egen;

  return resultat;
end;
$$;

revoke all on function public.ny_kund_till_crm() from public;

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'snajp_web') then
    grant execute on function public.ny_kund_till_crm() to snajp_web;
  end if;
  if exists (select 1 from pg_roles where rolname = 'authenticated') then
    grant execute on function public.ny_kund_till_crm() to authenticated;
  end if;
end $$;

comment on function public.ny_kund_till_crm() is
  'Den inloggade sätter läget crm på sin egen arbetsyta om läget aldrig satts. '
  'Anropas av onboardingen när CRM_FOR_KUNDER=1 och CRM_NYA_KUNDER=1 (migration 170).';
