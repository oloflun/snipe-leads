-- 185: plattformsadmin byter en kunds inloggningsmejl genom en smal dörr.
--
-- FELET: `andraInloggningsmejl` (lib/actions/adminkonton.ts, Antons akuta
-- beställning 2026-12-04) körde
--
--     update auth.users set email = $2, email_confirmed_at = ..., updated_at = now()
--
-- som snajp_web. Sedan 126 får webbens roll bara skriva `encrypted_password`
-- och `updated_at` i auth.users, så satsen vägras: "permission denied for
-- table users". Knappen Ändra e-post hade aldrig fungerat i en riktig miljö,
-- och CI-jobbet `databas` föll (test_webbens_satser_gar_att_kora_som_snajp_web).
--
-- RÄTTELSEN följer 127: en funktion som kan göra EN sak, i stället för en
-- kolumnrätt. `grant update (email)` hade låtit webbens roll byta adress på
-- vilket konto som helst, också en plattformsadmins, och kontrollprovet i
-- test_snajp_web_rattigheter.py ("e-posten får webben inte ändra") står kvar.
--
-- Funktionen byter adressen bara när ALLT detta gäller, och svarar annars
-- med skälet utan att röra något:
--   * den som anropar är plattformsadmin (identiteten ur `app.user_id`, som
--     `sqlAsUser` sätter i transaktionen): 'ej_admin';
--   * adressen ser ut som en adress och är högst 254 tecken: 'ogiltig';
--   * kontot hör till en arbetsyta som är kopplad till just den kunden
--     (`workspaces.ss_tenant_id`): 'inte_kundens';
--   * kontot är inte en plattformsadmin, annars kunde en admin ta över en
--     annan admins inloggning: 'plattformsadmin';
--   * ingen annan har adressen: 'upptagen'.
-- Vid 'ok' är adressen bytt och bekräftad (admin har tagit emot den av
-- kunden), och kontots äldre återställningslänkar är borta: de gick till den
-- gamla adressen.
--
-- Skydden stod förut bara i webbens kod. Nu står de också i databasen, så att
-- ett direkt anrop som snajp_web inte kommer förbi dem. Identiteten sätter
-- webben själv, så kravet på plattformsadmin är ett andra lager, inte det
-- enda: `getPlatformAdmin()` (med tvåfaktor) prövas fortfarande först.
--
-- Additiv och idempotent: create or replace, revoke och grant kan köras om.

create or replace function public.admin_byt_inloggningsmejl(
  p_tenant uuid, p_konto uuid, p_epost text
)
returns text
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  v_admin uuid := nullif(current_setting('app.user_id', true), '')::uuid;
  v_epost text := lower(btrim(coalesce(p_epost, '')));
begin
  if v_admin is null
     or not exists (select 1 from public.platform_admins a where a.user_id = v_admin) then
    return 'ej_admin';
  end if;

  if length(v_epost) > 254
     or v_epost !~ '^[^[:space:]@]+@[^[:space:]@]+\.[^[:space:]@]{2,}$' then
    return 'ogiltig';
  end if;

  if p_tenant is null or p_konto is null or not exists (
    select 1
      from public.profiles p
      join public.workspaces w on w.id = p.workspace_id
     where p.id = p_konto
       and w.ss_tenant_id = p_tenant
  ) then
    return 'inte_kundens';
  end if;

  if exists (select 1 from public.platform_admins a where a.user_id = p_konto) then
    return 'plattformsadmin';
  end if;

  if exists (select 1 from auth.users u where lower(u.email) = v_epost and u.id <> p_konto) then
    return 'upptagen';
  end if;

  update auth.users u
     set email = v_epost,
         email_confirmed_at = coalesce(u.email_confirmed_at, now()),
         updated_at = now()
   where u.id = p_konto;
  if not found then
    return 'inte_kundens';
  end if;

  delete from public.password_reset_tokens t where t.user_id = p_konto;
  return 'ok';
end;
$$;

comment on function public.admin_byt_inloggningsmejl(uuid, uuid, text) is
  'Byter inloggningsmejlet på ett konto i en kunds arbetsyta (185). Bara när '
  'app.user_id är en plattformsadmin, kontot hör till kundens arbetsyta och '
  'inte självt är plattformsadmin, och adressen är ledig. Svarar med skälet.';

revoke all on function public.admin_byt_inloggningsmejl(uuid, uuid, text) from public;

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'anon') then
    revoke all on function public.admin_byt_inloggningsmejl(uuid, uuid, text) from anon;
  end if;
  if exists (select 1 from pg_roles where rolname = 'snajp_web') then
    grant execute on function public.admin_byt_inloggningsmejl(uuid, uuid, text) to snajp_web;
  end if;
end;
$$;
