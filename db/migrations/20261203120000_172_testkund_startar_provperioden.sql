-- 172: en testkund startar provperioden i samma arbetsyta.
--
-- Antons beställning 2026-12-03 (docs/crm/TESTLAGE.md): en kund som valde
-- Testkund i onboardingen kan starta provperioden. Testläget lyfts i backenden
-- (snajp-support/app/testlage.py, utan migration), och arbetsytan i webbens
-- databas får två ändringar, som den här funktionen gör:
--
--   * `trial_slut` blir provperiodens sista dag, två månader från den dag
--     kunden startade den (migration 074 satte den två månader från
--     kontoskapandet, och för en testkund kan den tiden redan ha gått).
--   * `is_demo` blir false: märkningen gav testarbetsytan demons lägre tak
--     (rate_limit_db.scopes_for) och ska inte följa med in i provperioden.
--
-- ## Varför en RPC
--
-- Samma skäl som 120 och 169: `workspaces` har radskydd utan uppdateringsregel
-- och raden bär `slug` och `ss_tenant_id`. Funktionen skriver två kolumner på
-- den inloggades egen arbetsyta, och bara när:
--   * den inloggade är arbetsytans ägare (profiles.role = 'owner'),
--   * arbetsytans slug börjar med `testkund-`,
--   * datumet ligger mellan i dag och två månader och en dag fram (svensk tid).
-- Datumet kommer ur backendens svar (provperiodens slut), så att båda
-- databaserna säger samma dag. En ny körning med samma datum skriver samma
-- värden: funktionen är idempotent, och webbens serveråtgärd
-- (lib/actions/testlage.ts) kan göras om efter ett fel.
--
-- Additiv och idempotent: `create or replace`, inga kolumner rörs i schemat.
-- Körd två gånger ger samma funktion och samma rättigheter.

create or replace function public.starta_provperiod_for_testarbetsyta(p_slut date)
returns date
language plpgsql
security definer
set search_path to 'public', 'pg_temp'
as $$
declare
  anvandare uuid := nullif(current_setting('app.user_id', true), '')::uuid;
  arbetsyta uuid;
  roll text;
  idag date := (now() at time zone 'Europe/Stockholm')::date;
  resultat date;
begin
  if anvandare is null then
    raise exception 'ingen inloggad användare';
  end if;

  select workspace_id, role into arbetsyta, roll from public.profiles where id = anvandare;
  if arbetsyta is null then
    raise exception 'användaren saknar arbetsyta';
  end if;
  if roll is distinct from 'owner' then
    raise exception 'bara arbetsytans ägare kan starta provperioden';
  end if;

  if p_slut is null or p_slut < idag or p_slut > (idag + interval '2 months' + interval '1 day')::date then
    raise exception 'provperiodens slut ligger utanför två månader från i dag';
  end if;

  update public.workspaces
     set trial_slut = p_slut,
         is_demo = false
   where id = arbetsyta
     and slug like 'testkund-%'
  returning trial_slut into resultat;

  if resultat is null then
    raise exception 'arbetsytan är inte en testarbetsyta';
  end if;

  return resultat;
end;
$$;

-- Migration 018 återkallade execute på public för alla funktioner.
revoke all on function public.starta_provperiod_for_testarbetsyta(date) from public;

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'snajp_web') then
    grant execute on function public.starta_provperiod_for_testarbetsyta(date) to snajp_web;
  end if;
  if exists (select 1 from pg_roles where rolname = 'authenticated') then
    grant execute on function public.starta_provperiod_for_testarbetsyta(date) to authenticated;
  end if;
end $$;

comment on function public.starta_provperiod_for_testarbetsyta(date) is
  'Testkunden startar provperioden (172): trial_slut = p_slut och is_demo = false '
  'på den inloggade ägarens testarbetsyta. Testläget lyfts i backenden (app/testlage.py).';
