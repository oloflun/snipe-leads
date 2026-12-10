-- 210: bilder och filer i mejlsignaturen (Inställningar › Mejl › Signatur,
-- Sebbe 2026-12-10).
--
-- Signaturen skrivs i en editor som i Gmail, och bilder och filer laddas upp
-- från datorn. Ett mejl kan inte bära en bild från kundens dator: mottagarens
-- mejlklient hämtar den från en adress. Filerna lagras här och nås på
-- webbens `/epost/signatur/<id>` (app/epost/signatur/[id]/route.ts), som
-- hämtar dem från backendens publika väg utan nyckel. Id:t är ett slumpat
-- uuid och det enda som pekar ut filen; ingen lista går att läsa utan nyckel.
--
-- Plattformstabell som notis_utskick (176): backenden skriver med kundens
-- tenant_id i raden och läser den publika filen utan tenant-kontext.
-- Raden försvinner med kunden (on delete cascade). Additiv och idempotent.

create table if not exists public.signaturfiler (
  id         uuid primary key default gen_random_uuid(),
  tenant_id  uuid not null references public.ss_tenants(id) on delete cascade,
  filnamn    text not null check (length(filnamn) between 1 and 200),
  mime       text not null check (length(mime) between 3 and 100),
  storlek    integer not null check (storlek between 1 and 5242880),
  data       bytea not null,
  created_at timestamptz not null default now()
);

create index if not exists signaturfiler_tenant_idx on public.signaturfiler (tenant_id, created_at desc);

alter table public.signaturfiler enable row level security;
drop policy if exists signaturfiler_platform on public.signaturfiler;
create policy signaturfiler_platform on public.signaturfiler
  for all to snajp_app
  using (nullif(current_setting('app.tenant_id', true), '') is null)
  with check (nullif(current_setting('app.tenant_id', true), '') is null);

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'snajp_app') then
    grant select, insert, delete on table public.signaturfiler to snajp_app;
  end if;
end $$;

comment on table public.signaturfiler is
  'Bilder och filer i kundernas mejlsignaturer (migration 210). Serveras publikt '
  'på webbens /epost/signatur/<id>, så att mottagarens mejlklient kan visa dem.';
