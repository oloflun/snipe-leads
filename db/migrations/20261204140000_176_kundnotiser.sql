-- 176: notisvägen till kundens användare (planen 2026-12-04, del B,
-- docs/crm/plan-2026-12-04/PLAN-STORA-DELAR.md).
--
-- Förut lovade Inställningar › Notiser mejl som ingen kod skickade:
-- notification_preferences skrevs av webben men lästes aldrig av backenden.
-- Nu läser snajp-support/app/notifications/kundnotis.py tabellen och mejlar
-- varje användare i arbetsytan efter hens egen inställning.
--
-- 1. notification_preferences.events får två nya värden: 'meeting' (ett möte
--    med ett lead är bokat) och 'account_mail' (en leverantör skrev om
--    kundens eget konto, del C). Kolumnens standard får dem också, och den
--    speglas i lib/notiser.ts (STANDARD) och i kundnotis.py
--    (STANDARD_HANDELSER); ett test jämför de två.
-- 2. Rader som sparats FÖRE den här migrationen får de nya händelserna
--    tillagda. Den som sparade sina val har aldrig sett frågan, och en ny
--    användare får dem påslagna. Villkoret på updated_at gör satsen
--    idempotent: den som efter migrationen slår av en av dem har en senare
--    updated_at och rörs inte vid en omkörning.
-- 3. notis_utskick: ett mejl per användare, händelse och objekt, som
--    dubblettspärr som överlever en omstart (prioriterat_mejl.py håller sin
--    spärr i processens minne). Raden bär också utfallet, så att taket per
--    användare och timme går att räkna. Inga adresser och ingen text: bara
--    id:n. Raden försvinner med användaren (on delete cascade).
--
-- Additiv och idempotent.

alter table public.notification_preferences
  drop constraint if exists notification_preferences_events_check;

alter table public.notification_preferences
  add constraint notification_preferences_events_check check (
    events <@ array[
      'lead',          -- ett lead har svarat positivt
      'escalation',    -- ett ärende lämnades över till en människa
      'meeting',       -- ett möte med ett lead är bokat
      'account_mail'   -- en leverantör skrev om kundens eget konto
    ]::text[]
  );

alter table public.notification_preferences
  alter column events set default array['lead', 'escalation', 'meeting', 'account_mail']::text[];

update public.notification_preferences
   set events = events || array['meeting']::text[]
 where not ('meeting' = any(events))
   and updated_at < timestamptz '2026-12-04 14:00:00+00';

update public.notification_preferences
   set events = events || array['account_mail']::text[]
 where not ('account_mail' = any(events))
   and updated_at < timestamptz '2026-12-04 14:00:00+00';

create table if not exists public.notis_utskick (
  id         uuid primary key default gen_random_uuid(),
  tenant_id  uuid not null references public.ss_tenants(id) on delete cascade,
  user_id    uuid not null references auth.users(id) on delete cascade,
  handelse   text not null check (handelse in ('lead', 'escalation', 'meeting', 'account_mail')),
  objekt     text not null check (length(objekt) between 1 and 200),
  utfall     text not null default 'reserverad'
             check (utfall in ('reserverad', 'skickad', 'samlad', 'tyst')),
  created_at timestamptz not null default now(),
  unique (tenant_id, user_id, handelse, objekt)
);

-- Taket per användare och timme räknar de senaste raderna.
create index if not exists notis_utskick_anvandare_tid_idx
  on public.notis_utskick (user_id, created_at desc);

-- Plattformstabell som trial_paminnelser (074): skrivs och läses av
-- backenden utan tenant-kontext, samma läge som uppslaget av användarna
-- (profiles och auth.users läses bara utan tenant-kontext).
alter table public.notis_utskick enable row level security;
drop policy if exists notis_utskick_platform on public.notis_utskick;
create policy notis_utskick_platform on public.notis_utskick
  for all to snajp_app
  using (nullif(current_setting('app.tenant_id', true), '') is null)
  with check (nullif(current_setting('app.tenant_id', true), '') is null);

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'snajp_app') then
    grant select, insert, update, delete on table public.notis_utskick to snajp_app;
  end if;
end $$;

comment on table public.notis_utskick is
  'Notismejl till kundens egna användare (migration 176). En rad per användare, '
  'händelse och objekt: dubblettspärren och taket per timme i '
  'snajp-support/app/notifications/kundnotis.py. Bär inga adresser och ingen text.';
