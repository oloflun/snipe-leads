-- 179: mötet som post, läst ur konversationen (planen
-- docs/crm/plan-2026-12-04/PLAN-STORA-DELAR.md, del E steg 2).
--
-- Antons ord: "systemet ska automatiskt identifiera och registrera ett
-- bekräftat bokat möte från konversationen ... utan något ytterligare steg
-- från användaren". Förut satte ett positivt svar leadet som Möte direkt, utan
-- tid, och ingen tabell för möten användes (public.meetings i grundschemat är
-- knuten till den gamla arbetsytemodellen och oanvänd).
--
-- 1. lead_moten: ett möte per rad. `lage` är mötets läge; bara
--    app/leads/moten.py eller en människa får sätta 'bekraftad'
--    (INV-MOTE-002). Deltagaren är den som svarade på utskicket (migration
--    175), aldrig en adress modellen läst ut. Högst ett aktivt möte per tråd.
--    Kolumnerna för extern kalenderhändelse fylls i del F och CRM-kopplingen i
--    del I; de är tomma tills dess.
-- 2. lead_mote_tider: förhandlingen om tid. Varje tid som prospektet eller vi
--    föreslagit, med det ordagranna uttrycket och meddelandet. Våra förslag
--    skapas när mejlet skickas, inte när utkastet skrivs.
-- 3. outreach_messages.mote_data: tiderna ett utkast föreslår eller
--    bekräftar, som data bredvid texten. Läses vid utskicket.
-- 4. lead_handelser.typ får 'mote_forslag' (en tid lästes ut eller
--    föreslogs, ingen notis) och 'mote_andrat' (ombokning eller avbokning,
--    notis). 'mote' betyder härefter att en tid är bekräftad.
--
-- Spegeln: båda tabellerna synkas main → development som lead_handelser
-- (scripts/railway_synk.py: SYNK) och kaskaderar från prospektet
-- (scripts/gdpr_radera.py: KASKAD).
--
-- Additiv och idempotent.

create table if not exists public.lead_moten (
  id                    uuid primary key default gen_random_uuid(),
  tenant_id             uuid not null references public.ss_tenants(id) on delete cascade,
  prospect_id           uuid not null references public.prospects(id) on delete cascade,
  thread_id             uuid references public.outreach_threads(id) on delete cascade,
  lage                  text not null default 'forhandlas' check (lage in (
                          'forhandlas', 'bekraftad', 'inbjuden', 'accepterad', 'ombokas',
                          'avbokad', 'genomford', 'uteblev', 'utan_tid')),
  start_at              timestamptz,
  slut_at               timestamptz,
  tidszon               text not null default 'Europe/Stockholm',
  form                  text not null default 'oklar' check (form in (
                          'teams', 'meet', 'telefon', 'besok', 'lank', 'oklar')),
  plats                 text check (plats is null or length(plats) <= 500),
  inbjuden_av           text check (inbjuden_av is null or inbjuden_av in ('kunden', 'prospektet')),
  deltagare_epost       text,
  deltagare_namn        text check (deltagare_namn is null or length(deltagare_namn) <= 200),
  vard_user_id          uuid,
  bekraftat_genom       text check (bekraftat_genom is null or bekraftat_genom in (
                          'exakt_tid', 'fonster', 'prospektets_inbjudan', 'manuell')),
  bekraftande_meddelande_id uuid references public.outreach_messages(id) on delete set null,
  extern_leverantor     text,
  extern_id             text,
  ical_uid              text,
  ical_sekvens          integer not null default 0,
  crm_bolag_id          uuid,
  crm_affar_id          uuid,
  created_at            timestamptz not null default now(),
  updated_at            timestamptz not null default now(),
  constraint lead_moten_tid_ordning check (slut_at is null or start_at is null or slut_at > start_at),
  constraint lead_moten_bekraftad_har_tid check (
    lage not in ('bekraftad', 'inbjuden', 'accepterad', 'genomford', 'uteblev') or start_at is not null),
  constraint lead_moten_bekraftad_har_satt check (lage <> 'bekraftad' or bekraftat_genom is not null)
);

create unique index if not exists lead_moten_ett_aktivt_per_trad
  on public.lead_moten (tenant_id, thread_id)
  where thread_id is not null and lage in ('forhandlas', 'bekraftad', 'inbjuden', 'accepterad', 'ombokas', 'utan_tid');
create index if not exists lead_moten_tid_idx
  on public.lead_moten (tenant_id, start_at) where start_at is not null;
create index if not exists lead_moten_prospekt_idx
  on public.lead_moten (tenant_id, prospect_id);

create table if not exists public.lead_mote_tider (
  id             uuid primary key default gen_random_uuid(),
  tenant_id      uuid not null references public.ss_tenants(id) on delete cascade,
  mote_id        uuid not null references public.lead_moten(id) on delete cascade,
  riktning       text not null check (riktning in ('prospektet', 'vi')),
  start_at       timestamptz not null,
  slut_at        timestamptz not null,
  slag           text not null check (slag in ('exakt', 'fonster', 'dag')),
  uttryck        text check (uttryck is null or length(uttryck) <= 300),
  meddelande_id  uuid references public.outreach_messages(id) on delete set null,
  lage           text not null default 'oppen' check (lage in ('oppen', 'vald', 'avbojd', 'utgangen')),
  created_at     timestamptz not null default now(),
  constraint lead_mote_tider_ordning check (slut_at > start_at)
);

create index if not exists lead_mote_tider_mote_idx
  on public.lead_mote_tider (tenant_id, mote_id, created_at);

alter table public.outreach_messages add column if not exists mote_data jsonb;

alter table public.lead_handelser drop constraint if exists lead_handelser_typ_check;
alter table public.lead_handelser add constraint lead_handelser_typ_check
  check (typ in (
    'svar', 'klassad', 'utkast', 'utkast_ersatt', 'utkast_kasserat',
    'utkast_aterstallt', 'utkast_redigerat', 'generering_startad',
    'generering_fel', 'skickat', 'steg', 'mote', 'overlamnat',
    'extern', 'mote_forslag', 'mote_andrat'));

alter table public.lead_moten enable row level security;
alter table public.lead_moten force row level security;
drop policy if exists tenant_isolation on public.lead_moten;
create policy tenant_isolation on public.lead_moten
  using (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid)
  with check (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid);

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'snajp_app') then
    grant select, insert, update, delete on table public.lead_moten to snajp_app;
  end if;
  if exists (select 1 from pg_roles where rolname = 'synk_las') then
    grant select on table public.lead_moten to synk_las;
  end if;
end $$;

-- Synken (111): ändringstid och raderingslogg, som de andra synkade tabellerna.
alter table public.lead_moten
  add column if not exists synk_andrad_at timestamptz not null default now();
drop trigger if exists synk_markera on public.lead_moten;
create trigger synk_markera before insert or update on public.lead_moten
  for each row execute function public.synk_markera();
drop trigger if exists synk_radera on public.lead_moten;
create trigger synk_radera after delete on public.lead_moten
  for each row execute function public.synk_radera('id');

alter table public.lead_mote_tider enable row level security;
alter table public.lead_mote_tider force row level security;
drop policy if exists tenant_isolation on public.lead_mote_tider;
create policy tenant_isolation on public.lead_mote_tider
  using (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid)
  with check (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid);

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'snajp_app') then
    grant select, insert, update, delete on table public.lead_mote_tider to snajp_app;
  end if;
  if exists (select 1 from pg_roles where rolname = 'synk_las') then
    grant select on table public.lead_mote_tider to synk_las;
  end if;
end $$;

-- Synken (111): ändringstid och raderingslogg, som de andra synkade tabellerna.
alter table public.lead_mote_tider
  add column if not exists synk_andrad_at timestamptz not null default now();
drop trigger if exists synk_markera on public.lead_mote_tider;
create trigger synk_markera before insert or update on public.lead_mote_tider
  for each row execute function public.synk_markera();
drop trigger if exists synk_radera on public.lead_mote_tider;
create trigger synk_radera after delete on public.lead_mote_tider
  for each row execute function public.synk_radera('id');

comment on table public.lead_moten is
  'Mötet som post, läst ur konversationen (migration 179). Läget bekraftad sätts bara av '
  'app/leads/moten.py eller en människa (INV-MOTE-002).';
comment on table public.lead_mote_tider is
  'Förhandlingen om mötets tid (migration 179): förslag från prospektet och från oss.';
