-- 181: kalenderkopplingen mot Microsoft 365 och Google (planen
-- docs/crm/plan-2026-12-04/PLAN-STORA-DELAR.md, del F steg 3 till 5 och 9).
--
-- Varje användare kopplar sin EGEN kalender (antagande 7, agentens förslag).
-- Det här är den första backendtabellen med en användare: radspärren är per
-- kund som alltid, och koden prövar att användaren hör till kunden
-- (app/kalender/koppling.py).
--
-- 1. kalenderkopplingar: en rad per användare och leverantör. Nycklarna
--    (förnyelsenyckeln och åtkomstnyckeln) ligger krypterade i `nycklar`
--    med INTEGRATION_NYCKEL (app/integrationer/hemligheter.py) och lämnar
--    bara koden som klartext i det ögonblick ett anrop byggs. Kontots adress
--    är användarens egen. `fornyas_till` är låset vid förnyelse: den som
--    tagit det förnyar, andra väntar och läser om (del F steg 5).
--    Läget `behover_kopplas_om` sätts när leverantören avvisat nycklarna,
--    `frankopplad` finns för en rad som inte kunnat raderas. Frånkoppling
--    raderar raden. Raden försvinner med användaren (on delete cascade).
-- 2. kalender_tillstand: tillståndet i inloggningsflödet. En rad per påbörjad
--    koppling, med PKCE-verifieraren krypterad. Raden tas bort när
--    återanropet läser den, så att ett tillstånd aldrig går att använda två
--    gånger. Giltig i tio minuter.
-- 3. notis_utskick.handelse får 'kalender': notisen till användaren när
--    kopplingen behöver kopplas om (app/notifications/kundnotis.py).
--
-- Spegeln: ingen av tabellerna synkas till development (scripts/railway_synk.py
-- SYNK nämner dem inte, och tests/test_kalender_dataskydd.py kräver det).
-- Nycklar till en riktig kalender lämnar aldrig main.
--
-- Additiv och idempotent.

create table if not exists public.kalenderkopplingar (
  id                   uuid primary key default gen_random_uuid(),
  tenant_id            uuid not null references public.ss_tenants(id) on delete cascade,
  user_id              uuid not null references auth.users(id) on delete cascade,
  leverantor           text not null check (leverantor in ('microsoft', 'google', 'pahittad')),
  konto_epost          text check (konto_epost is null or length(konto_epost) <= 320),
  behorigheter         text[] not null default array[]::text[],
  nycklar              text,
  atkomst_giltig_till  timestamptz,
  lage                 text not null default 'aktiv'
                       check (lage in ('aktiv', 'behover_kopplas_om', 'frankopplad')),
  senaste_fel          text check (senaste_fel is null or length(senaste_fel) <= 300),
  fornyas_till         timestamptz,
  created_at           timestamptz not null default now(),
  updated_at           timestamptz not null default now(),
  unique (user_id, leverantor)
);

create index if not exists kalenderkopplingar_kund_idx
  on public.kalenderkopplingar (tenant_id, user_id);

alter table public.kalenderkopplingar enable row level security;
alter table public.kalenderkopplingar force row level security;
drop policy if exists tenant_isolation on public.kalenderkopplingar;
create policy tenant_isolation on public.kalenderkopplingar
  using (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid)
  with check (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid);

create table if not exists public.kalender_tillstand (
  nonce        text primary key check (length(nonce) between 16 and 128),
  tenant_id    uuid not null references public.ss_tenants(id) on delete cascade,
  user_id      uuid not null references auth.users(id) on delete cascade,
  leverantor   text not null check (leverantor in ('microsoft', 'google', 'pahittad')),
  verifierare  text not null,
  giltig_till  timestamptz not null,
  created_at   timestamptz not null default now()
);

create index if not exists kalender_tillstand_giltig_idx
  on public.kalender_tillstand (giltig_till);

alter table public.kalender_tillstand enable row level security;
alter table public.kalender_tillstand force row level security;
drop policy if exists tenant_isolation on public.kalender_tillstand;
create policy tenant_isolation on public.kalender_tillstand
  using (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid)
  with check (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid);

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'snajp_app') then
    grant select, insert, update, delete on table public.kalenderkopplingar to snajp_app;
    grant select, insert, update, delete on table public.kalender_tillstand to snajp_app;
  end if;
end $$;

alter table public.notis_utskick drop constraint if exists notis_utskick_handelse_check;
alter table public.notis_utskick add constraint notis_utskick_handelse_check
  check (handelse in ('lead', 'escalation', 'meeting', 'account_mail', 'kalender'));

comment on table public.kalenderkopplingar is
  'Användarens kopplade kalender (migration 181). Nycklarna krypterade med INTEGRATION_NYCKEL. '
  'Läses och skrivs bara av app/kalender/. Synkas aldrig till development.';
comment on table public.kalender_tillstand is
  'Tillståndet i kalenderns inloggningsflöde (migration 181): engångs, tio minuter, '
  'PKCE-verifieraren krypterad.';
