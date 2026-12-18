-- 225: protokollet när en människa tar över (planen för den autonoma supportagenten, uppgift 6.3;
-- besluten står i docs/BESLUT.md). Planen gav numret 218; det togs av svarspaketet, och 221 till
-- 224 av fas 4, 5 och 6, så protokollet får nästa lediga.
--
-- ## Varför
--
-- Lärslingan (fas 6) jämför vad agenten gjorde med vad en människa sedan gjorde. Varje varv som
-- slutar hos en människa ska därför få ett protokoll av sig självt, utan att någon fyller i det:
-- agentens första bedömning (den låsta, migration 224), agentens lösning om den hann göra en,
-- varför en människa tog över (en kod), människans väg (uppgift 6.4), skillnaden på fem punkter
-- och åtgärden. Ingenting här gör något av sig självt i drift: dirigenten är avstängd (KA_PA av),
-- och utan varv skrivs inget protokoll.
--
-- ## Vad som läggs till
--
-- ka_lardomar: ett protokoll per varv.
--   arende_id, varv_id, nummer, varv: ärendet, varvet, ärendets nummer och varvets nummer.
--   slutlage: lärdomsläget varvet slutade i: eskalerad, aterstalld, stoppad eller skuggad
--   (app/ka/lardomar.py: LARDOMSLAGEN).
--   skal: varför en människa tog över, som en kod: eskaleringens skäl, eller läget självt.
--   skugga: varvet gick i skuggläget (migration 223), och ärendet sköttes av en människa.
--   bedomning: kopian av varvets låsta bedömning.
--   losning: agentens lösning, om den hann göra en (en ändringsfil eller skuggans utfall): bara
--   grindens och granskarens fasta fält och varvets tal, aldrig ändringens texter.
--   bortrensat: varvets bedömning eller lösning bar något annat än koder och tal, och skrevs inte.
--   manniskans_vag, skillnad, atgard: människans del, skriven efteråt (app/storage:
--   andra_ka_lardom). Skillnaden har bara de fem punkterna diagnosen, sparet, fall_eller_klass,
--   kontrollerat och svaret, var och en samma eller annan. Åtgärden är en regel i skillen, ett prov
--   i facit, en ändring i produkten, en hjälpartikel eller en ändring i grinden.
--
-- Inga kundord: varje text i bedomning, losning och manniskans_vag är ett ord utan mellanslag ur
-- koder, filnamn, kontrollsummor och ärendenummer, och varje nyckel är en kod (villkoret
-- ka_lardomar_innehall_check, samma regel som app/ka/lardomar.py: TOKEN och _NYCKEL). Villkoren
-- prövas också för en skrivning förbi lagringen.
--
-- ## Av sig självt
--
-- Utlösaren ka_lardom_av_varvet skriver protokollet efter varje skrivning som lämnar ett varv i
-- ett lärdomsläge, i samma transaktion: vem som än skrev varvet (dirigenten, stoppet i adminen,
-- en skrivning för hand). Ett protokoll per varv (unikt varv_id). Så länge varvet står i läget
-- följer agentens del varvet, så att ett fält som skrivs efter läget (skuggans utfall för
-- kontrollfrågan) når protokollet; människans del och updated_at rörs aldrig av varvet. Bär
-- varvets bedömning eller lösning något som villkoren nekar skrivs protokollet utan dem och märks
-- bortrensat: ett protokoll fäller aldrig varvets skrivning. Lagringen i minnet gör detsamma
-- (app/storage/memory.py: _lardom_efter_skrivning).
--
-- ## Gallringen
--
-- Protokollet bär inga personuppgifter: koder, tal, filnamn och ärendenummer. Det raderas med
-- ärendet och med varvet (on delete cascade), som varven själva (migration 183): ärendena gallras
-- inte av appen (migration 156) och raderas på begäran (scripts/gdpr_radera.py).
--
-- Samma radskydd som ka_varv och granskarens tabeller: bara backendens roll utan tenant-kontext,
-- ingen rätt för webben, ingen radering.
--
-- Additiv och idempotent.

create table if not exists public.ka_lardomar (
  id              uuid primary key default gen_random_uuid(),
  arende_id       uuid not null references public.plattformsarenden(id) on delete cascade,
  varv_id         uuid not null references public.ka_varv(id) on delete cascade,
  nummer          text not null,
  varv            integer not null,
  slutlage        text not null,
  skal            text not null,
  skugga          boolean not null default false,
  bedomning       jsonb,
  losning         jsonb,
  bortrensat      boolean not null default false,
  manniskans_vag  jsonb,
  skillnad        jsonb,
  atgard          text,
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now()
);

-- Villkoren som namngivna villkor, så att en andra körning byter dem i stället för att lägga till
-- dubbletter (samma mönster som 211 till 214).
alter table public.ka_lardomar drop constraint if exists ka_lardomar_falt_check;
alter table public.ka_lardomar add constraint ka_lardomar_falt_check
  check (slutlage in ('eskalerad', 'aterstalld', 'stoppad', 'skuggad')
     and skal ~ '^[a-z0-9_]{1,64}$'
     and length(nummer) between 1 and 32
     and varv between 1 and 20
     and (atgard is null or atgard in ('regel_i_skillen', 'prov_i_facit', 'andring_i_produkten', 'hjalpartikel',
                                       'andring_i_grinden')));

alter table public.ka_lardomar drop constraint if exists ka_lardomar_innehall_check;
alter table public.ka_lardomar add constraint ka_lardomar_innehall_check
  check ((bedomning is null or (jsonb_typeof(bedomning) = 'object' and octet_length(bedomning::text) <= 16000
          and not jsonb_path_exists(bedomning,
            'lax $.** ? (@.type() == "string" && !(@ like_regex "^[][A-Za-z0-9_./@+()-]{1,200}$"))')
          and not jsonb_path_exists(bedomning,
            'lax $.** ? (@.type() == "object").keyvalue() ? (!(@.key like_regex "^[A-Za-z0-9_]{1,64}$"))')))
     and (losning is null or (jsonb_typeof(losning) = 'object' and octet_length(losning::text) <= 16000
          and not jsonb_path_exists(losning,
            'lax $.** ? (@.type() == "string" && !(@ like_regex "^[][A-Za-z0-9_./@+()-]{1,200}$"))')
          and not jsonb_path_exists(losning,
            'lax $.** ? (@.type() == "object").keyvalue() ? (!(@.key like_regex "^[A-Za-z0-9_]{1,64}$"))')))
     and (manniskans_vag is null or (jsonb_typeof(manniskans_vag) = 'object'
          and octet_length(manniskans_vag::text) <= 16000
          and not jsonb_path_exists(manniskans_vag,
            'lax $.** ? (@.type() == "string" && !(@ like_regex "^[][A-Za-z0-9_./@+()-]{1,200}$"))')
          and not jsonb_path_exists(manniskans_vag,
            'lax $.** ? (@.type() == "object").keyvalue() ? (!(@.key like_regex "^[A-Za-z0-9_]{1,64}$"))'))));

alter table public.ka_lardomar drop constraint if exists ka_lardomar_skillnad_check;
alter table public.ka_lardomar add constraint ka_lardomar_skillnad_check
  check (skillnad is null
      or (jsonb_typeof(skillnad) = 'object'
          and skillnad - array['diagnosen', 'sparet', 'fall_eller_klass', 'kontrollerat', 'svaret'] = '{}'::jsonb
          and not jsonb_path_exists(skillnad, 'lax $.* ? (@.type() != "string" || (@ != "samma" && @ != "annan"))')));

create unique index if not exists ka_lardomar_varv_idx on public.ka_lardomar (varv_id);
create index if not exists ka_lardomar_arende_idx on public.ka_lardomar (arende_id, varv);
create index if not exists ka_lardomar_created_idx on public.ka_lardomar (created_at);

comment on table public.ka_lardomar is
  'Protokollet per varv som slutar hos en människa: koder, tal, filnamn och ärendenummer, aldrig kundens ord. Migration 225.';
comment on column public.ka_lardomar.skal is
  'Varför en människa tog över: eskaleringens skäl, eller läget självt. Migration 225.';
comment on column public.ka_lardomar.bortrensat is
  'Varvets bedömning eller lösning bar något annat än koder och tal och skrevs inte. Migration 225.';

alter table public.ka_lardomar enable row level security;

drop policy if exists ka_lardomar_backend on public.ka_lardomar;
create policy ka_lardomar_backend on public.ka_lardomar
  for all to snajp_app
  using (nullif(current_setting('app.tenant_id', true), '') is null)
  with check (nullif(current_setting('app.tenant_id', true), '') is null);

revoke all on table public.ka_lardomar from public;

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'snajp_web') then
    revoke all on table public.ka_lardomar from snajp_web;
  end if;
  if exists (select 1 from pg_roles where rolname = 'snajp_app') then
    revoke delete, truncate on table public.ka_lardomar from snajp_app;
    grant select, insert, update on table public.ka_lardomar to snajp_app;
  end if;
end;
$$;

-- ---------------------------------------------------------------------------
-- Utlösaren: protokollet av sig självt. Samma regler som app/ka/lardomar.py: agentens_del.
-- ---------------------------------------------------------------------------

create or replace function public.ka_lardom_av_varvet() returns trigger
language plpgsql
set search_path = pg_catalog
as $$
declare
  v_nummer    text;
  v_skal      text;
  v_losning   jsonb;
  v_grind     jsonb := case when jsonb_typeof(new.grind_utslag) = 'object' then new.grind_utslag else '{}'::jsonb end;
  v_granskare jsonb := case when jsonb_typeof(new.granskare_utslag) = 'object' then new.granskare_utslag
                            else '{}'::jsonb end;
begin
  select a.nummer into v_nummer from public.plattformsarenden a where a.id = new.arende_id;
  if v_nummer is null then
    return null;
  end if;

  v_skal := case when new.lage in ('eskalerad', 'aterstalld') and new.eskalering ~ '^[a-z0-9_]{1,64}$'
                 then new.eskalering else new.lage end;

  -- Agentens lösning, om den hann göra en. Ett fält utan värde utelämnas, och en tom lista med det.
  if coalesce(new.andring_sha256, '') <> '' or new.skuggans_utfall is not null then
    select jsonb_object_agg(f.key, f.value) into v_losning
      from jsonb_each(jsonb_build_object(
        'andring_sha256', case when new.andring_sha256 ~ '^[0-9a-f]{64}$' then new.andring_sha256 end,
        'profil', case when jsonb_typeof(v_grind -> 'profil') = 'string'
                        and v_grind ->> 'profil' ~ '^[a-z0-9_]{1,64}$' then v_grind ->> 'profil' end,
        'vyer', (select jsonb_agg(e.x order by e.n)
                   from jsonb_array_elements(case when jsonb_typeof(v_grind -> 'vyer') = 'array'
                                                  then v_grind -> 'vyer' else '[]'::jsonb end)
                        with ordinality as e(x, n)
                  where jsonb_typeof(e.x) = 'string' and e.x #>> '{}' ~ '^[a-z0-9_]{1,64}$'),
        'grind_godkand', case when jsonb_typeof(v_grind -> 'godkand') = 'boolean' then v_grind -> 'godkand' end,
        'granskaren', case when jsonb_typeof(v_granskare -> 'beslut') = 'string'
                            and v_granskare ->> 'beslut' ~ '^[a-z0-9_]{1,64}$' then v_granskare ->> 'beslut' end,
        'granskarens_skal', (select jsonb_agg(e.x order by e.n)
                               from jsonb_array_elements(case when jsonb_typeof(v_granskare -> 'skal') = 'array'
                                                              then v_granskare -> 'skal' else '[]'::jsonb end)
                                    with ordinality as e(x, n)
                              where jsonb_typeof(e.x) = 'string' and e.x #>> '{}' ~ '^[a-z0-9_]{1,64}$'),
        'andringsbegaran', new.andringsbegaran,
        'granskarvarv', new.granskarvarv,
        'forsok', new.forsok,
        'kostnad_ore', new.kostnad_ore,
        'skuggans_utfall', new.skuggans_utfall
      )) as f
     where f.value <> 'null'::jsonb;
  end if;

  begin
    insert into public.ka_lardomar (arende_id, varv_id, nummer, varv, slutlage, skal, skugga, bedomning, losning,
                                    bortrensat)
    values (new.arende_id, new.id, v_nummer, new.varv, new.lage, v_skal, new.skugga, new.bedomning, v_losning, false)
    on conflict (varv_id) do update
       set nummer = excluded.nummer, varv = excluded.varv, slutlage = excluded.slutlage, skal = excluded.skal,
           skugga = excluded.skugga, bedomning = excluded.bedomning, losning = excluded.losning,
           bortrensat = excluded.bortrensat
     where (ka_lardomar.nummer, ka_lardomar.varv, ka_lardomar.slutlage, ka_lardomar.skal, ka_lardomar.skugga,
            ka_lardomar.bedomning, ka_lardomar.losning, ka_lardomar.bortrensat)
           is distinct from
           (excluded.nummer, excluded.varv, excluded.slutlage, excluded.skal, excluded.skugga,
            excluded.bedomning, excluded.losning, excluded.bortrensat);
  exception when check_violation then
    -- Bedömningen eller lösningen bar något annat än koder och tal: protokollet skrivs utan dem.
    insert into public.ka_lardomar (arende_id, varv_id, nummer, varv, slutlage, skal, skugga, bedomning, losning,
                                    bortrensat)
    values (new.arende_id, new.id, v_nummer, new.varv, new.lage, v_skal, new.skugga, null, null, true)
    on conflict (varv_id) do update
       set nummer = excluded.nummer, varv = excluded.varv, slutlage = excluded.slutlage, skal = excluded.skal,
           skugga = excluded.skugga, bedomning = null, losning = null, bortrensat = true
     where (ka_lardomar.nummer, ka_lardomar.varv, ka_lardomar.slutlage, ka_lardomar.skal, ka_lardomar.skugga,
            ka_lardomar.bedomning, ka_lardomar.losning, ka_lardomar.bortrensat)
           is distinct from
           (excluded.nummer, excluded.varv, excluded.slutlage, excluded.skal, excluded.skugga,
            null::jsonb, null::jsonb, true);
  end;
  return null;
end $$;

revoke all on function public.ka_lardom_av_varvet() from public;

-- Samma namn varje körning: en andra körning byter utlösaren i stället för att lägga till en till
-- (samma mönster som 224).
drop trigger if exists ka_lardom_av_varvet on public.ka_varv;
create trigger ka_lardom_av_varvet after insert or update on public.ka_varv
  for each row when (new.lage in ('eskalerad', 'aterstalld', 'stoppad', 'skuggad'))
  execute function public.ka_lardom_av_varvet();

comment on function public.ka_lardom_av_varvet() is
  'Protokollet av sig självt (uppgift 6.3): skriver ka_lardomar när ett varv lämnas i ett lärdomsläge. Migration 225.';
