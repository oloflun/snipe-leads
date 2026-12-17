-- 216: granskarens besök i kundens åtkomstlogg (den autonoma supportagenten, uppgift 2.6:
-- ytan).
--
-- ## Varför
--
-- Granskaren öppnar kundens sida skrivskyddat med en biljett för ett ärende (migration 213).
-- Kunden ska se det i sin åtkomstlogg, under Inställningar, Säkerhet, som allt annat Snajp
-- läser hos kunden (P10, migration 201). Ett besök ger många läsningar, och en rad per
-- läsning hade gjort loggen svår att läsa. Kunden ser därför en rad per ärende: det
-- senaste besöket. Varje besök finns kvar i tabellen.
-- Ingenting här gör något av sig självt: brytaren GRANSKARE_PA är av, och utan den
-- utfärdas ingen biljett och skrivs ingen rad.
--
-- ## Vad som ändras
--
--   * Kanalen 'granskare' i audit_logs_kanal_check. Raden skrivs av backenden när en
--     biljett löses in (snajp-support/app/granskare/session.py: logga_besoket): kunden ur
--     biljetten, ärendet som entity_id och ärendets nummer som resurs ('arende:F-XXXX').
--     Aldrig något ur ärendets text, och aldrig en person: åtgärden är 'granska' och
--     aktören 'granskare'.
--   * logga_adminatkomst godtar kanalen. I övrigt samma funktion som i 201.
--   * kundens_atkomstlogg lämnar granskarens rader som en rad per ärende, den senaste, med
--     aktören 'agent'. Övriga rader som i 201.
--   * Ett delindex för granskarens rader per kund och ärende.
--
-- Additiv och idempotent: kan köras om utan verkan.
--
-- Kontrollen läggs `not valid` och valideras inte. Den nya mängden rymmer den gamla, så
-- varje befintlig rad uppfyller den redan, och nya rader prövas ändå. En validering hade
-- sökt igenom hela audit_logs, och eftersom scripts/railway_migrate.py kör filen i en
-- transaktion hade det skett under tabellåset (ACCESS EXCLUSIVE) från `drop constraint`,
-- så att varje skrivning till åtkomstloggen fått vänta (se 203 om samma lås).

alter table public.audit_logs drop constraint if exists audit_logs_kanal_check;
alter table public.audit_logs
  add constraint audit_logs_kanal_check
  check (kanal is null or kanal in ('master', 'kundbesok', 'kund', 'granskare')) not valid;

create index if not exists audit_logs_granskare_idx
  on public.audit_logs (tenant_id, entity_id, created_at desc) where kanal = 'granskare';

comment on column public.audit_logs.kanal is
  'Åtkomstloggen (123, 201, 216): master = anrop med master-nyckeln, kundbesok = '
  'plattformsadmin i en kunds arbetsyta, kund = kundens fråga mot den skyddade listan, '
  'granskare = granskarens besök för ett ärende. Null för äldre radtyper.';

-- ---------------------------------------------------------------------------
-- Skrivningen: samma funktion som i 201, med kanalen granskare.
-- ---------------------------------------------------------------------------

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
  if p_kanal not in ('master', 'kundbesok', 'kund', 'granskare') then
    raise exception 'okänd kanal %', p_kanal;
  end if;

  -- Bara en admin som finns räknas; ett påhittat id ger en rad utan admin. Granskaren är
  -- aldrig en admin, vilket id som än skickas med.
  if p_kanal <> 'granskare' then
    select pa.user_id into v_admin
      from public.platform_admins pa where pa.user_id = p_admin;
  end if;
  -- En kund som inte finns (fel id i sökvägen) ger en rad utan kund, inte ett
  -- fel: anropet ska loggas även när det svarar 404.
  select t.id into v_tenant from public.ss_tenants t where t.id = p_tenant;

  insert into public.audit_logs
    (workspace_id, actor_user_id, action, entity_type, entity_id, metadata,
     tenant_id, kanal, aktor, metod, resurs, request_id)
  values
    (null, case when p_kanal = 'kund' then null else v_admin end,
     case when p_kanal = 'kund' then 'fraga'
          when p_kanal = 'granskare' then 'granska'
          when p_kanal = 'kundbesok' and v_metod = '' then 'oppna'
          when v_metod in ('GET', 'HEAD', 'OPTIONS') then 'las'
          else 'andra' end,
     case when p_kanal = 'kundbesok' then 'arbetsyta'
          when p_kanal = 'kund' then 'uteslutning'
          when p_kanal = 'granskare' then 'arende'
          else 'admin_api' end,
     p_entity, '{}'::jsonb,
     v_tenant, p_kanal,
     case when p_kanal = 'kund' then 'kund'
          when p_kanal = 'granskare' then 'granskare'
          when v_admin is not null then 'plattformsadmin'
          when p_kanal = 'master' then 'master-nyckel'
          else 'okand' end,
     nullif(v_metod, ''), left(p_resurs, 300), left(p_request_id, 64));

  -- Gallringen: 365 dagar, bara åtkomstloggens rader, i ungefär vart hundrade
  -- anrop (201).
  if random() < 0.01 then
    delete from public.audit_logs
     where kanal is not null
       and created_at < now() - interval '365 days';
  end if;

  return v_admin is not null;
end;
$$;

revoke all on function public.logga_adminatkomst(text, uuid, uuid, text, text, uuid, text) from public;
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'snajp_app') then
    grant execute on function public.logga_adminatkomst(text, uuid, uuid, text, text, uuid, text) to snajp_app;
  end if;
end;
$$;

-- ---------------------------------------------------------------------------
-- Kunden läser sin egen åtkomstlogg: granskarens besök som en rad per ärende.
-- ---------------------------------------------------------------------------
--
-- Samma villkor som i 201: bara kundens egna rader, och bara i kundens omfång. Adminens
-- id lämnas aldrig ut. Granskarens rader väljs för sig, den senaste per ärende, och
-- blandas sedan med de övriga i tidsordning. De inre kolumnerna heter annorlunda än
-- funktionens utdata, så att plpgsql inte blandar ihop dem.

create or replace function public.kundens_atkomstlogg(p_tenant uuid, p_limit integer default 100)
returns table (nar timestamptz, kanal text, atgard text, resurs text, aktor text)
language plpgsql
stable
security definer
set search_path = public, pg_temp
as $$
declare
  v_limit integer := least(greatest(coalesce(p_limit, 100), 1), 500);
begin
  if p_tenant is null
     or p_tenant is distinct from nullif(current_setting('app.tenant_id', true), '')::uuid then
    return;
  end if;
  return query
    select u.t_nar, u.t_kanal, u.t_atgard, u.t_resurs, u.t_aktor
      from (
        (select a.created_at as t_nar, a.kanal as t_kanal, a.action as t_atgard, a.resurs as t_resurs,
                case when a.kanal = 'kund' then 'kund'
                     when a.actor_user_id is not null then 'support' else 'system' end as t_aktor
           from public.audit_logs a
          where a.tenant_id = p_tenant
            and a.kanal is not null
            and a.kanal <> 'granskare'
          order by a.created_at desc
          limit v_limit)
        union all
        (select distinct on (coalesce(g.entity_id::text, g.resurs))
                g.created_at, g.kanal, g.action, g.resurs, 'agent'::text
           from public.audit_logs g
          where g.tenant_id = p_tenant
            and g.kanal = 'granskare'
          order by coalesce(g.entity_id::text, g.resurs), g.created_at desc)
      ) u
     order by u.t_nar desc
     limit v_limit;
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
  'Kundens egen vy av åtkomstloggen (201, 216): när, kanal, åtgärd, ruttens mall och om '
  'aktören var en person hos Snajp, systemet, kunden eller agenten. Granskarens besök som '
  'en rad per ärende, den senaste. Aldrig adminens id.';
