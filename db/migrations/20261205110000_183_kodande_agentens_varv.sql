-- 183: den kodande agentens varv och felrapportens källa (planen
-- docs/crm/plan-2026-12-04/PLAN-STORA-DELAR.md, del L steg L4).
--
-- ## Varför
--
-- Antons ord (planen del L): "en egen branch och deploy med ändringen byggs enbart
-- mot kundens inlogg och mergas automatiskt UTAN människa, efter review av en agent
-- som sett verifierat ändringen med sina ögon". Ärendet drivs mellan lägena av
-- vanlig kod (dirigenten, snajp-support/app/ka/), och varje försök är ett varv med
-- gren, ändringsbegäran, version, grindens och granskarens utslag, bilder och
-- förhandsvisningens adress. Ingenting här gör något av sig självt: dirigenten är
-- avstängd (KA_PA av) och byggd mot påhittade motparter.
--
-- ## Vad som läggs till
--
-- plattformsarenden.kalla: 'kund' när kunden skapade ärendet i hjälprutan,
-- 'system' för systemets egna (synken, felrapporter ur koden, demoförfrågningar,
-- testläget). Dirigenten tar bara 'kund'. Äldre rader får 'kund' när deras första
-- händelse skapades av kunden, annars 'system'.
--
-- ka_varv: ett varv per försök. `underlag` är modellstegets tvättade underlag
-- (sida, steg, väntat, faktiskt) efter kodens kontroll av adresser, nummer och
-- namn: det kan ändå bära rester av kundens text och räknas som personuppgift. Det
-- raderas med ärendet (on delete cascade, scripts/gdpr_radera.py KASKAD). Bilderna
-- är nycklar i Snajps lagring, aldrig bilderna själva och aldrig på GitHub.
--
-- Samma radskydd som 156: tabellen är Snajps egen och nås bara av backendens roll
-- utan tenant-kontext. Webbens roll har ingen rätt alls.
--
-- Additiv och idempotent.

alter table public.plattformsarenden
  add column if not exists kalla text not null default 'system';

alter table public.plattformsarenden drop constraint if exists plattformsarenden_kalla_check;
alter table public.plattformsarenden add constraint plattformsarenden_kalla_check
  check (kalla in ('kund', 'system'));

update public.plattformsarenden a
   set kalla = 'kund'
 where a.kalla = 'system'
   and exists (
     select 1 from public.plattformsarende_handelser h
      where h.arende_id = a.id and h.typ = 'skapad' and h.aktor = 'kund'
   );

create table if not exists public.ka_varv (
  id                  uuid primary key default gen_random_uuid(),
  arende_id           uuid not null references public.plattformsarenden(id) on delete cascade,
  varv                integer not null check (varv between 1 and 20),
  -- 'rattning' eller 'aterstallning' (kunden sa att det blev sämre).
  slag                text not null default 'rattning',
  lage                text not null default 'underlag',
  granskarvarv        integer not null default 0 check (granskarvarv between 0 and 20),
  gren                text check (gren is null or length(gren) <= 120),
  andringsbegaran     integer,
  version             text check (version is null or length(version) <= 64),
  underlag            jsonb,
  grind_utslag        jsonb,
  granskare_utslag    jsonb,
  bilder              jsonb not null default '[]'::jsonb,
  forhandsvisning_url text check (forhandsvisning_url is null or length(forhandsvisning_url) <= 300),
  kostnad_ore         integer not null default 0 check (kostnad_ore >= 0),
  eskalering          text check (eskalering is null or length(eskalering) <= 64),
  created_at          timestamptz not null default now(),
  updated_at          timestamptz not null default now(),
  unique (arende_id, varv)
);

alter table public.ka_varv drop constraint if exists ka_varv_slag_check;
alter table public.ka_varv add constraint ka_varv_slag_check
  check (slag in ('rattning', 'aterstallning'));

alter table public.ka_varv drop constraint if exists ka_varv_lage_check;
alter table public.ka_varv add constraint ka_varv_lage_check
  check (lage in ('underlag', 'kodar', 'grind', 'granskas', 'forhandsvisning', 'merge', 'hos_kunden',
                  'lost', 'nytt_varv', 'aterstalls', 'aterstalld', 'eskalerad', 'stoppad', 'utgangen'));

alter table public.ka_varv drop constraint if exists ka_varv_jsonb_check;
alter table public.ka_varv add constraint ka_varv_jsonb_check
  check ((underlag is null or (jsonb_typeof(underlag) = 'object' and pg_column_size(underlag) <= 8000))
     and (grind_utslag is null or pg_column_size(grind_utslag) <= 8000)
     and (granskare_utslag is null or pg_column_size(granskare_utslag) <= 8000)
     and jsonb_typeof(bilder) = 'array');

create index if not exists ka_varv_arende_idx on public.ka_varv (arende_id, varv);
create index if not exists ka_varv_lage_idx on public.ka_varv (lage);

comment on table public.ka_varv is
  'Den kodande agentens varv per plattformsärende (planen 2026-12-04 del L4). Migration 183.';
comment on column public.plattformsarenden.kalla is
  'kund = skapad av kunden i hjälprutan; system = systemets egna. Dirigenten tar bara kund. Migration 183.';

alter table public.ka_varv enable row level security;

drop policy if exists ka_varv_backend on public.ka_varv;
create policy ka_varv_backend on public.ka_varv
  for all to snajp_app
  using (nullif(current_setting('app.tenant_id', true), '') is null)
  with check (nullif(current_setting('app.tenant_id', true), '') is null);

revoke all on table public.ka_varv from public;

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'snajp_web') then
    revoke all on table public.ka_varv from snajp_web;
  end if;
  if exists (select 1 from pg_roles where rolname = 'snajp_app') then
    revoke delete, truncate on table public.ka_varv from snajp_app;
    grant select, insert, update on table public.ka_varv to snajp_app;
  end if;
end;
$$;
