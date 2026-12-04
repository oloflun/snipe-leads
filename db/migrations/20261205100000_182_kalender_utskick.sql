-- 182: sändkön för kalenderinbjudningar (planen
-- docs/crm/plan-2026-12-04/PLAN-STORA-DELAR.md, del F steg 7 och 8).
--
-- Inbjudan, flytten och avbokningen går från värdens egen kalender hos
-- Microsoft eller Google, utanför Snajps mejlväg. För att de ändå ska stå bakom
-- samma spärrar som ett utskick (testläget, spegelmarkören, Kontakta inte,
-- avregistreringen, begränsad behandling) blir varje sådan åtgärd en post här,
-- som app/kalender/utskick.py behandlar (INV-MOTE-001). En egen tabell och
-- inte en ny sort i send_queue: send_queue läses av granskningskön, väntande
-- utkast, räknarna och inställningen av köade säljutskick, och en inbjudan
-- där hade kunnat visas som ett mejlutkast eller räknats som ett skickat mejl.
--
-- Posten bär mötets önskade tid (`start_at`, `slut_at`), mejlet den hör till
-- (`meddelande_id`, så att ett omtag av samma mejl inte skapar två händelser)
-- och utfallet: händelsens id och länk, eller regeln och skälet till stoppet.
-- Ingen adress och ingen text: mottagaren läses ur tråden när posten behandlas.
--
-- lead_moten får inga nya kolumner: händelsen står redan där
-- (extern_leverantor, extern_id, vard_user_id; länken i plats).
--
-- Kaskaderar med mötet. Synkas inte till development.
--
-- Additiv och idempotent.

create table if not exists public.kalender_utskick (
  id             uuid primary key default gen_random_uuid(),
  tenant_id      uuid not null references public.ss_tenants(id) on delete cascade,
  mote_id        uuid not null references public.lead_moten(id) on delete cascade,
  atgard         text not null check (atgard in ('skapa', 'flytta', 'stall_in')),
  status         text not null default 'koad'
                 check (status in ('koad', 'skickad', 'stoppad', 'misslyckad')),
  start_at       timestamptz,
  slut_at        timestamptz,
  meddelande_id  uuid references public.outreach_messages(id) on delete set null,
  leverantor     text check (leverantor is null or leverantor in ('microsoft', 'google', 'pahittad')),
  extern_id      text check (extern_id is null or length(extern_id) <= 1024),
  lank           text check (lank is null or length(lank) <= 500),
  regel          text check (regel is null or length(regel) <= 60),
  skal           text check (skal is null or length(skal) <= 300),
  forsok         integer not null default 0,
  nasta_forsok   timestamptz,
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now(),
  constraint kalender_utskick_tid_ordning check (slut_at is null or start_at is null or slut_at > start_at)
);

create unique index if not exists kalender_utskick_en_koad
  on public.kalender_utskick (tenant_id, mote_id, atgard) where status = 'koad';
create index if not exists kalender_utskick_mote_idx
  on public.kalender_utskick (tenant_id, mote_id, created_at);

alter table public.kalender_utskick enable row level security;
alter table public.kalender_utskick force row level security;
drop policy if exists tenant_isolation on public.kalender_utskick;
create policy tenant_isolation on public.kalender_utskick
  using (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid)
  with check (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid);

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'snajp_app') then
    grant select, insert, update, delete on table public.kalender_utskick to snajp_app;
  end if;
end $$;

comment on table public.kalender_utskick is
  'Sändkön för kalenderinbjudningar (migration 182): skapa, flytta och ställ in en händelse med '
  'deltagare i värdens kalender. Behandlas bara av app/kalender/utskick.py (INV-MOTE-001).';
