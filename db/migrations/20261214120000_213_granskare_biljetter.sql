-- 213: granskarens biljetter och sessioner (den autonoma supportagenten, uppgift 2.1:
-- granskarsessionen).
--
-- ## Varför
--
-- Granskaren öppnar kundens sida skrivskyddat för att se felet i kundens vy. Den gör
-- det med en biljett som backenden utfärdar för ETT ärende och den arbetsyta ärendet
-- gäller. Biljetten gäller i tio minuter och kan lösas in en gång. Inlösningen ger en
-- sessionsnyckel som slutar gälla samtidigt som biljetten, och som backenden bara
-- släpper igenom för läsningar hos ärendets kund (app/api/deps.py, INV-GRANSK-001 till
-- 003). Ingenting här gör något av sig självt: brytaren GRANSKARE_PA är av.
--
-- ## Vad som läggs till
--
-- granskare_biljetter: en rad per biljett.
--   arende_id, tenant_id, kund_workspace_id, kund_tenant_slug: vad biljetten är bunden till.
--   biljett_hash, session_hash: sha256 av biljetten och sessionsnyckeln. Klartexten
--   sparas aldrig, så att en läsning av tabellen inte ger något att logga in med.
--   giltig_till: tio minuter efter utfärdandet. Gäller också sessionen.
--   inlost_at: när biljetten löstes in. En biljett med inlost_at löses aldrig in igen.
--
-- Inga kunddata utöver vilken kund och vilket ärende. Samma radskydd som ka_varv och
-- plattformsärendena: bara backendens roll utan tenant-kontext, ingen rätt för webben,
-- ingen radering.
--
-- Additiv och idempotent.

create table if not exists public.granskare_biljetter (
  id                uuid primary key default gen_random_uuid(),
  arende_id         uuid not null references public.plattformsarenden(id) on delete cascade,
  tenant_id         uuid not null,
  kund_workspace_id uuid not null,
  kund_tenant_slug  text not null,
  biljett_hash      text not null,
  session_hash      text,
  giltig_till       timestamptz not null,
  inlost_at         timestamptz,
  created_at        timestamptz not null default now()
);

-- Villkoren som namngivna villkor, så att en andra körning byter dem i stället för
-- att lägga till dubbletter (samma mönster som 211 och 212).
alter table public.granskare_biljetter drop constraint if exists granskare_biljetter_falt_check;
alter table public.granskare_biljetter add constraint granskare_biljetter_falt_check
  check (length(biljett_hash) = 64
     and (session_hash is null or length(session_hash) = 64)
     and (session_hash is null) = (inlost_at is null)
     and length(kund_tenant_slug) <= 64);

create unique index if not exists granskare_biljetter_biljett_idx
  on public.granskare_biljetter (biljett_hash);
create unique index if not exists granskare_biljetter_session_idx
  on public.granskare_biljetter (session_hash) where session_hash is not null;
create index if not exists granskare_biljetter_arende_idx
  on public.granskare_biljetter (arende_id, created_at desc);

comment on table public.granskare_biljetter is
  'Granskarens biljetter: ett ärende och en arbetsyta, tio minuter, en inlösning, bara läsningar. Migration 213.';
comment on column public.granskare_biljetter.biljett_hash is
  'sha256 av biljetten. Klartexten sparas aldrig. Migration 213.';
comment on column public.granskare_biljetter.session_hash is
  'sha256 av sessionsnyckeln som inlösningen gav. Klartexten sparas aldrig. Migration 213.';

alter table public.granskare_biljetter enable row level security;

drop policy if exists granskare_biljetter_backend on public.granskare_biljetter;
create policy granskare_biljetter_backend on public.granskare_biljetter
  for all to snajp_app
  using (nullif(current_setting('app.tenant_id', true), '') is null)
  with check (nullif(current_setting('app.tenant_id', true), '') is null);

revoke all on table public.granskare_biljetter from public;

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'snajp_web') then
    revoke all on table public.granskare_biljetter from snajp_web;
  end if;
  if exists (select 1 from pg_roles where rolname = 'snajp_app') then
    revoke delete, truncate on table public.granskare_biljetter from snajp_app;
    grant select, insert, update on table public.granskare_biljetter to snajp_app;
  end if;
end;
$$;
