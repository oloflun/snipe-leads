-- 196: roller och insyn (planen docs/PLAN-BUDDY-2026-12-04.md, P11; stegspecen
-- docs/plan-buddy/p11.md).
--
-- Rolltabellen (ägare, admin, säljare, läsare) står i app/roller.py och
-- lib/auth/roller.ts. Lagrade värden i profiles.role och workspace_invites.role:
-- 'owner', 'admin', 'saljare', 'viewer' (läsaren), och det äldre 'member' som
-- räknas som admin (fråga 1 till Anton i p11.md). Kolumnerna är text utan
-- check-villkor, och triggern on_auth_user_created för rollen vidare oförändrad.
--
-- 1. prospects.ansvarig_anvandare: användaren (auth.users.id) som leadet hör
--    till. Sätts av den som startade körningen eller lade till bolaget, och kan
--    ändras av ägare och admin. En säljare med "bara tilldelade" ser bara sina.
--    Ingen främmande nyckel mot auth.users: en medlem som lämnar ska inte ta
--    leadet med sig eller stoppa en radering.
-- 2. medlemsinsyn: en säljares och läsares insyn i en arbetsyta. En medlems
--    rad står på användarens id, en inbjudans på adressen (inget konto finns
--    ännu), och raden flyttas till id:t när inbjudan löses in (punkt 8). Så
--    överlever insynen att plattformsadmin byter medlemmens inloggningsmejl
--    (185), och en ny person med den gamla adressen ärver den inte
--    (granskningen av samlingsgrenen, S3). `produkter` null betyder alla
--    produkter. Saknas raden har användaren ingen insyn: insynen faller
--    stängd (granskningen S1), och ägaren eller en admin väljer den under Team.
-- 3. current_user_kan_hantera_team(): ägare och admin (och 'member').
-- 4. Inbjudningarna: ägare och admin får bjuda in och ta bort en obrukad
--    inbjudan. Ingen bjuder in en ny ägare. Ersätter 032:s ägarpolicyer.
-- 5. satt_medlemsroll(medlem, roll): byter rollen på en medlem i den egna
--    arbetsytan. Webbens roll har ingen update-rätt på profiles, så bytet går
--    genom funktionen, som prövar villkoren i databasen.
-- 6. satt_medlemsinsyn(medlem, ...) och medlemmarnas_insyn(): insynen för en
--    medlem, nycklad på medlemmens id. Adressen behövs inte och lämnar aldrig
--    auth-schemat: teamlistan visar namnet, inte adressen.
-- 7. set_workspace_products och set_workspace_name prövar rollen
--    (granskningen M4). Onboardingen anropar dem med den inloggades id, och
--    rollen prövas här och inte bara i serveråtgärden: paketen är
--    betalningens (ägaren), namnet företagets (ägare och admin).
-- 8. Inbjudan löses in bara med länken ur mejlet (granskningen S3). Kontot
--    skapas utan att adressen bekräftas, så den som kände till en inbjuden
--    adress kunde förut ta platsen. workspace_invites.token_hash är sha256 av
--    länkens token, och ensure_workspace_for_user löser in en inbjudan bara
--    när kontot bär samma hash (raw_user_meta_data->>'inbjudan', satt av
--    webben ur kakan som länken lade). Bland flera öppna vinner den nyaste.
--    En äldre inbjudan utan hash löses inte in: bjud in igen. En inbjudan
--    gäller i 14 dagar (andra granskningen): en länk i en gammal eller
--    vidarebefordrad inkorg ska inte gälla för alltid. Team visar den som
--    utgången och skickar den igen med en ny länk.
-- 9. rakna_inbjudningsmejl(tak): högst `tak` inbjudningsmejl per arbetsyta
--    och dygn (granskningen S3), räknat i platform_rate_events (019).
--
-- Additiv och idempotent: körs den om rörs ingen befintlig rad.

-- 1. Ansvarig för ett lead.
alter table public.prospects add column if not exists ansvarig_anvandare uuid;
create index if not exists prospects_ansvarig_idx
  on public.prospects (tenant_id, ansvarig_anvandare) where ansvarig_anvandare is not null;

-- 3. Vem som hanterar teamet.
create or replace function public.current_user_kan_hantera_team()
returns boolean
language sql
security definer
stable
set search_path = public, pg_temp
as $$
  select exists (
    select 1 from public.profiles
     where id = nullif(current_setting('app.user_id', true), '')::uuid
       and role in ('owner', 'admin', 'member')
  )
$$;

revoke execute on function public.current_user_kan_hantera_team() from public;

-- 2. Insynen.
create table if not exists public.medlemsinsyn (
  id               uuid primary key default gen_random_uuid(),
  workspace_id     uuid not null references public.workspaces(id) on delete cascade,
  -- Medlemmens rad: användarens id. Inbjudans rad: adressen. Aldrig båda.
  anvandare        uuid references auth.users(id) on delete cascade,
  email            text check (email is null or (email = lower(btrim(email)) and length(email) between 3 and 320)),
  produkter        uuid[],
  bara_tilldelade  boolean not null default false,
  far_kora_iris    boolean not null default false,
  updated_by       uuid,
  updated_at       timestamptz not null default now(),
  constraint medlemsinsyn_en_nyckel check ((anvandare is null) <> (email is null)),
  constraint medlemsinsyn_produkter_max check (produkter is null or cardinality(produkter) <= 200)
);

create unique index if not exists medlemsinsyn_medlem_key
  on public.medlemsinsyn (workspace_id, anvandare) where anvandare is not null;
create unique index if not exists medlemsinsyn_inbjudan_key
  on public.medlemsinsyn (workspace_id, email) where email is not null;

alter table public.medlemsinsyn enable row level security;
alter table public.medlemsinsyn force row level security;

-- Läsning: den egna raden (proxyn läser användarens insyn), och hela arbetsytans
-- för den som hanterar teamet.
drop policy if exists medlemsinsyn_las on public.medlemsinsyn;
create policy medlemsinsyn_las on public.medlemsinsyn
  for select
  using (
    workspace_id = public.current_workspace_id()
    and (
      public.current_user_kan_hantera_team()
      or anvandare = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

drop policy if exists medlemsinsyn_skriv on public.medlemsinsyn;
create policy medlemsinsyn_skriv on public.medlemsinsyn
  for all
  using (workspace_id = public.current_workspace_id() and public.current_user_kan_hantera_team())
  with check (workspace_id = public.current_workspace_id() and public.current_user_kan_hantera_team());

-- 4. Inbjudningarna: ägare och admin, aldrig en ny ägare.
drop policy if exists workspace_owners_write_invites on public.workspace_invites;
drop policy if exists workspace_team_write_invites on public.workspace_invites;
create policy workspace_team_write_invites on public.workspace_invites
  for insert
  with check (
    workspace_id = public.current_workspace_id()
    and public.current_user_kan_hantera_team()
    and role in ('admin', 'saljare', 'viewer')
  );

drop policy if exists workspace_owners_delete_invites on public.workspace_invites;
drop policy if exists workspace_team_delete_invites on public.workspace_invites;
create policy workspace_team_delete_invites on public.workspace_invites
  for delete
  using (
    workspace_id = public.current_workspace_id()
    and public.current_user_kan_hantera_team()
    and accepted_at is null
  );

-- 5. Rollbytet. Svarar med en kod som webben visar som mening:
--    'ok', 'nekad' (anroparen hanterar inte teamet), 'finns_inte' (ingen medlem
--    i den egna arbetsytan), 'agare' (ägarens roll byts inte), 'sig_sjalv',
--    'okand_roll'.
create or replace function public.satt_medlemsroll(medlem uuid, ny_roll text)
returns text
language plpgsql
security definer
volatile
set search_path = public, pg_temp
as $$
declare
  anropare uuid := nullif(current_setting('app.user_id', true), '')::uuid;
  arbetsyta uuid;
  nuvarande text;
begin
  if ny_roll is null or ny_roll not in ('admin', 'saljare', 'viewer') then
    return 'okand_roll';
  end if;
  if anropare is null or not public.current_user_kan_hantera_team() then
    return 'nekad';
  end if;
  if medlem = anropare then
    return 'sig_sjalv';
  end if;
  select workspace_id into arbetsyta from public.profiles where id = anropare;
  select role into nuvarande from public.profiles
   where id = medlem and workspace_id = arbetsyta;
  if not found then
    return 'finns_inte';
  end if;
  if nuvarande = 'owner' then
    return 'agare';
  end if;
  update public.profiles set role = ny_roll where id = medlem and workspace_id = arbetsyta;
  return 'ok';
end;
$$;

revoke execute on function public.satt_medlemsroll(uuid, text) from public;

-- 6. Insynen för en medlem. Svarar 'ok', 'nekad', 'finns_inte' eller
--    'ser_allt' (ägare och admin har alltid hela insynen).
create or replace function public.satt_medlemsinsyn(
  medlem uuid, ny_produkter uuid[], ny_bara_tilldelade boolean, ny_far_kora_iris boolean
)
returns text
language plpgsql
security definer
volatile
set search_path = public, pg_temp
as $$
declare
  anropare uuid := nullif(current_setting('app.user_id', true), '')::uuid;
  arbetsyta uuid;
  medlemsroll text;
begin
  if anropare is null or not public.current_user_kan_hantera_team() then
    return 'nekad';
  end if;
  select workspace_id into arbetsyta from public.profiles where id = anropare;
  select p.role into medlemsroll
    from public.profiles p
   where p.id = medlem and p.workspace_id = arbetsyta;
  if not found then
    return 'finns_inte';
  end if;
  if medlemsroll in ('owner', 'admin', 'member') then
    return 'ser_allt';
  end if;
  insert into public.medlemsinsyn (workspace_id, anvandare, produkter, bara_tilldelade, far_kora_iris, updated_by, updated_at)
  values (arbetsyta, medlem, ny_produkter, coalesce(ny_bara_tilldelade, false), coalesce(ny_far_kora_iris, false), anropare, now())
  on conflict (workspace_id, anvandare) where anvandare is not null do update
     set produkter = excluded.produkter,
         bara_tilldelade = excluded.bara_tilldelade,
         far_kora_iris = excluded.far_kora_iris,
         updated_by = excluded.updated_by,
         updated_at = now();
  return 'ok';
end;
$$;

revoke execute on function public.satt_medlemsinsyn(uuid, uuid[], boolean, boolean) from public;

-- Medlemmarnas insyn i den egna arbetsytan, per medlems id, för den som
-- hanterar teamet. Tomt för alla andra.
create or replace function public.medlemmarnas_insyn()
returns table (medlem uuid, produkter uuid[], bara_tilldelade boolean, far_kora_iris boolean)
language sql
security definer
stable
set search_path = public, pg_temp
as $$
  select p.id, i.produkter, i.bara_tilldelade, i.far_kora_iris
    from public.profiles p
    join public.medlemsinsyn i
      on i.workspace_id = p.workspace_id and i.anvandare = p.id
   where public.current_user_kan_hantera_team()
     and p.workspace_id = (
       select workspace_id from public.profiles
        where id = nullif(current_setting('app.user_id', true), '')::uuid
     )
$$;

revoke execute on function public.medlemmarnas_insyn() from public;

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'snajp_web') then
    execute 'grant execute on function public.current_user_kan_hantera_team() to snajp_web';
    execute 'grant execute on function public.satt_medlemsroll(uuid, text) to snajp_web';
    execute 'grant execute on function public.satt_medlemsinsyn(uuid, uuid[], boolean, boolean) to snajp_web';
    execute 'grant execute on function public.medlemmarnas_insyn() to snajp_web';
    execute 'grant select, insert, update, delete on public.medlemsinsyn to snajp_web';
  end if;
  if exists (select 1 from pg_roles where rolname = 'authenticated') then
    execute 'grant execute on function public.current_user_kan_hantera_team() to authenticated';
  end if;
end $$;

-- 7. Arbetsytans paket och namn prövar rollen (granskningen M4). Kropparna är
--    047:s och 120:s, med rollen läst i samma rad som arbetsytan. Felkoden
--    42501 (insufficient_privilege) är samma som ett policyavslag.
create or replace function public.set_workspace_products(nya text[])
returns text[]
language plpgsql
security definer
set search_path to 'public', 'pg_temp'
as $$
declare
  anvandare uuid := nullif(current_setting('app.user_id', true), '')::uuid;
  arbetsyta uuid;
  roll text;
  resultat text[];
begin
  if anvandare is null then
    raise exception 'ingen inloggad användare';
  end if;

  select workspace_id, role into arbetsyta, roll from public.profiles where id = anvandare;
  if arbetsyta is null then
    raise exception 'användaren saknar arbetsyta';
  end if;
  if roll is null or roll not in ('owner') then
    raise exception 'bara arbetsytans ägare byter paket' using errcode = '42501';
  end if;

  if nya is null or array_length(nya, 1) is null then
    raise exception 'en arbetsyta måste ha minst en produkt';
  end if;
  if not (nya <@ array['leads', 'support', 'bookkeeping']::text[]) then
    raise exception 'okänd produkt i listan';
  end if;

  update public.workspaces
     set products = nya
   where id = arbetsyta
  returning products into resultat;

  return resultat;
end;
$$;

revoke all on function public.set_workspace_products(text[]) from public;

create or replace function public.set_workspace_name(nytt text)
returns text
language plpgsql
security definer
set search_path to 'public', 'pg_temp'
as $$
declare
  anvandare uuid := nullif(current_setting('app.user_id', true), '')::uuid;
  arbetsyta uuid;
  roll text;
  rent text := btrim(regexp_replace(coalesce(nytt, ''), '\s+', ' ', 'g'));
  resultat text;
begin
  if anvandare is null then
    raise exception 'ingen inloggad användare';
  end if;

  select workspace_id, role into arbetsyta, roll from public.profiles where id = anvandare;
  if arbetsyta is null then
    raise exception 'användaren saknar arbetsyta';
  end if;
  if roll is null or roll not in ('owner', 'admin', 'member') then
    raise exception 'bara arbetsytans ägare och admin byter namn' using errcode = '42501';
  end if;

  if char_length(rent) < 2 or char_length(rent) > 80 then
    raise exception 'namnet ska vara mellan 2 och 80 tecken';
  end if;

  update public.workspaces
     set name = rent
   where id = arbetsyta
  returning name into resultat;

  return resultat;
end;
$$;

revoke all on function public.set_workspace_name(text) from public;

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'snajp_web') then
    grant execute on function public.set_workspace_products(text[]) to snajp_web;
    grant execute on function public.set_workspace_name(text) to snajp_web;
  end if;
  if exists (select 1 from pg_roles where rolname = 'authenticated') then
    grant execute on function public.set_workspace_products(text[]) to authenticated;
    grant execute on function public.set_workspace_name(text) to authenticated;
  end if;
end $$;

-- 8. Inbjudan löses in bara med länkens token (granskningen S3). Kroppen är
--    006:s, med inbjudan vald på token och den nyaste först.
alter table public.workspace_invites add column if not exists token_hash text;

create or replace function public.ensure_workspace_for_user(
  target_user uuid,
  display_name text default null
)
returns uuid
language plpgsql
security definer
set search_path = public
as $$
declare
  existing_workspace uuid;
  invite record;
  resolved_name text;
  user_email text;
  inbjudan_hash text;
begin
  select workspace_id into existing_workspace
  from public.profiles where id = target_user;

  if existing_workspace is not null then
    return existing_workspace;
  end if;

  select email, raw_user_meta_data->>'inbjudan' into user_email, inbjudan_hash
  from auth.users where id = target_user;

  if user_email is null then
    raise exception 'ensure_workspace_for_user: okänd användare %', target_user;
  end if;

  resolved_name := coalesce(
    nullif(trim(display_name), ''),
    nullif(split_part(user_email, '@', 1), ''),
    'Mitt workspace'
  );

  -- Inbjudan vinner över nytt workspace, men bara med länkens token: adressen
  -- ensam är inte bekräftad. Frågan körs alltid, så att `invite` är tilldelad
  -- (tom) också utan token: en otilldelad record fäller `invite.id` nedan, och
  -- triggern sväljer felet, så kontot blev utan arbetsyta.
  select * into invite
  from public.workspace_invites
  where inbjudan_hash is not null and inbjudan_hash <> ''
    and lower(email) = lower(user_email) and accepted_at is null
    and token_hash is not null and token_hash = inbjudan_hash
    and created_at > now() - interval '14 days'
  order by created_at desc
  limit 1;

  if invite.id is not null then
    existing_workspace := invite.workspace_id;
    update public.workspace_invites
      set accepted_at = now() where id = invite.id;
    -- Inbjudans insyn blir medlemmens: från adressen till id:t (S3), så att
    -- den gäller också efter ett byte av inloggningsmejl.
    update public.medlemsinsyn
       set anvandare = target_user, email = null, updated_at = now()
     where workspace_id = invite.workspace_id and email = lower(user_email)
       and not exists (
         select 1 from public.medlemsinsyn m
          where m.workspace_id = invite.workspace_id and m.anvandare = target_user
       );
  else
    insert into public.workspaces (name)
    values (resolved_name || ' workspace')
    returning id into existing_workspace;
  end if;

  insert into public.profiles (id, workspace_id, full_name, role)
  values (
    target_user,
    existing_workspace,
    resolved_name,
    coalesce(invite.role, 'owner')
  )
  on conflict (id) do nothing;

  return existing_workspace;
end;
$$;

revoke all on function public.ensure_workspace_for_user(uuid, text) from public, anon, authenticated;

-- 9. Taket för inbjudningsmejl (granskningen S3): sant och räknat om
--    arbetsytan skickat färre än `tak` det senaste dygnet, annars falskt.
--    Bara den som hanterar teamet räknas. scope_id bär arbetsytans id med
--    prefix, så att det aldrig krockar med en tenant i samma tabell.
create or replace function public.rakna_inbjudningsmejl(tak integer)
returns boolean
language plpgsql
security definer
volatile
set search_path = public, pg_temp
as $$
declare
  anropare uuid := nullif(current_setting('app.user_id', true), '')::uuid;
  arbetsyta uuid;
  nyckel text;
  antal integer;
begin
  if anropare is null or not public.current_user_kan_hantera_team() then
    return false;
  end if;
  select workspace_id into arbetsyta from public.profiles where id = anropare;
  if arbetsyta is null then
    return false;
  end if;
  nyckel := 'arbetsyta:' || arbetsyta::text;
  -- En arbetsyta i taget, så att två samtidiga inbjudningar inte båda ryms.
  perform pg_advisory_xact_lock(hashtext(nyckel));
  select count(*) into antal from public.platform_rate_events
   where scope_kind = 'tenant' and scope_id = nyckel and kind = 'inbjudningsmejl'
     and created_at > now() - interval '1 day';
  if antal >= coalesce(tak, 0) then
    return false;
  end if;
  insert into public.platform_rate_events (scope_kind, scope_id, kind)
  values ('tenant', nyckel, 'inbjudningsmejl');
  return true;
end;
$$;

revoke all on function public.rakna_inbjudningsmejl(integer) from public;

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'snajp_web') then
    grant execute on function public.rakna_inbjudningsmejl(integer) to snajp_web;
  end if;
end $$;
