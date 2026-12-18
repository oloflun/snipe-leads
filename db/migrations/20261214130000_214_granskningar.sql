-- 214: granskarens rapporter och bilder på ärendet (den autonoma supportagenten,
-- uppgift 2.3: rapporten).
--
-- ## Varför
--
-- Granskaren öppnar kundens sida skrivskyddat (migration 213), tar två bilder och
-- läser sidans text, konsolfel och de svar sidan fick. Ett modellsteg utan verktyg, på
-- Vertex i EU, skriver därefter en rapport i fast form. Sorteringen (uppgift 2.4) läser
-- rapporten, och en människa som tar över ärendet ser rapporten och bilderna. Ett svar
-- utanför formen, en fångst som föll eller ett styrförsök ger en överlämning i stället
-- för en rapport: raden bär då bara de fält vanlig kod räknat fram, och skälet.
-- Ingenting här gör något av sig självt: brytaren GRANSKARE_PA är av.
--
-- ## Vad som läggs till
--
-- plattformsarende_granskningar: en rad per granskning av ett ärende.
--   arende_id, varv: ärendet, och vilket varv granskningen gjordes på om den hör till ett.
--   utfall: 'rapport' eller 'overlamning'. skal: överlämningens kod, bara vid överlämning.
--   rapport: rapportens fält (app/granskare/rapport.py). Bara uppräkningar, heltal,
--   sökvägar utan frågedel och modellens fritext med längdtak.
--   modell: modellen som skrev rapporten.
--   bild_bred, bild_telefon: bilderna som data-adresser. De visar kundens sida och kan
--   bära kundens kunders uppgifter, och gallras därför (nedan).
--   bilder_gallras_at: när bilderna senast tas bort, satt när raden skrivs.
--   bilder_gallrade_at: när de togs bort. Rapporten står kvar.
--
-- ## Gallringen
--
-- Bilderna tas bort, inte raden: rapporten är ärendets historia, bilderna är kunddata.
-- Gallringen är en uppdatering (bilderna sätts till null), så att backendens roll inte
-- behöver rätt att radera. Den körs av app/jobs/granskare_gallring.py.
--
-- Samma radskydd som ka_varv och granskarens biljetter: bara backendens roll utan
-- tenant-kontext, ingen rätt för webben, ingen radering.
--
-- Additiv och idempotent.

create table if not exists public.plattformsarende_granskningar (
  id                  uuid primary key default gen_random_uuid(),
  arende_id           uuid not null references public.plattformsarenden(id) on delete cascade,
  varv                integer,
  utfall              text not null,
  skal                text,
  rapport             jsonb not null default '{}'::jsonb,
  modell              text,
  bild_bred           text,
  bild_telefon        text,
  bilder_gallras_at   timestamptz not null,
  bilder_gallrade_at  timestamptz,
  created_at          timestamptz not null default now()
);

-- Villkoren som namngivna villkor, så att en andra körning byter dem i stället för
-- att lägga till dubbletter (samma mönster som 211 till 213).
alter table public.plattformsarende_granskningar drop constraint if exists plattformsarende_granskningar_falt_check;
alter table public.plattformsarende_granskningar add constraint plattformsarende_granskningar_falt_check
  check (utfall in ('rapport', 'overlamning')
     and (utfall = 'overlamning') = (skal is not null)
     and (skal is null or length(skal) <= 64)
     and (modell is null or length(modell) <= 128)
     and (varv is null or varv >= 1)
     and jsonb_typeof(rapport) = 'object');

alter table public.plattformsarende_granskningar drop constraint if exists plattformsarende_granskningar_bilder_check;
alter table public.plattformsarende_granskningar add constraint plattformsarende_granskningar_bilder_check
  check ((bild_bred is null or length(bild_bred) <= 8000000)
     and (bild_telefon is null or length(bild_telefon) <= 8000000)
     and (bilder_gallrade_at is null or (bild_bred is null and bild_telefon is null)));

create index if not exists plattformsarende_granskningar_arende_idx
  on public.plattformsarende_granskningar (arende_id, created_at desc);
create index if not exists plattformsarende_granskningar_gallras_idx
  on public.plattformsarende_granskningar (bilder_gallras_at) where bilder_gallrade_at is null;

comment on table public.plattformsarende_granskningar is
  'Granskarens rapporter och bilder på ett ärende. Bilderna gallras, rapporten står kvar. Migration 214.';
comment on column public.plattformsarende_granskningar.rapport is
  'Rapportens fält i fast form (app/granskare/rapport.py). Vid överlämning bara kodens fält. Migration 214.';
comment on column public.plattformsarende_granskningar.bilder_gallras_at is
  'När bilderna senast tas bort. Satt när raden skrivs. Migration 214.';

alter table public.plattformsarende_granskningar enable row level security;

drop policy if exists plattformsarende_granskningar_backend on public.plattformsarende_granskningar;
create policy plattformsarende_granskningar_backend on public.plattformsarende_granskningar
  for all to snajp_app
  using (nullif(current_setting('app.tenant_id', true), '') is null)
  with check (nullif(current_setting('app.tenant_id', true), '') is null);

revoke all on table public.plattformsarende_granskningar from public;

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'snajp_web') then
    revoke all on table public.plattformsarende_granskningar from snajp_web;
  end if;
  if exists (select 1 from pg_roles where rolname = 'snajp_app') then
    revoke delete, truncate on table public.plattformsarende_granskningar from snajp_app;
    grant select, insert, update on table public.plattformsarende_granskningar to snajp_app;
  end if;
end;
$$;
