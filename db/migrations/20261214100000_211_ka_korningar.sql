-- 211: den kodande agentens körningar på varvet och läget publiceras (planen för den
-- autonoma supportagenten, uppgift 1.1; besluten står i docs/BESLUT.md 2026-12-13 och 2026-12-14).
--
-- ## Varför
--
-- Agenten kör inte längre hos Railway utan som en körning i ett eget arbetsflöde.
-- Dirigenten startar körningen, läser resultatet och prövar ändringsfilen innan
-- något publiceras. Varvet måste därför bära vilken commit ändringen byggs mot,
-- vilka körningar som startats, kontrollsumman över ändringsfilen som grinden
-- prövade, hur många gånger starten försökts och ändringsbegäran mot main. Läget
-- publiceras ligger mellan granskas och forhandsvisning: ändringen publiceras
-- först efter granskarens ja, med exakt den kontrollsumma grinden prövade.
-- Övergångarna byggs i uppgift 1.4. Ingenting här gör något av sig självt:
-- dirigenten är avstängd (KA_PA av).
--
-- ## Vad som läggs till
--
-- ka_varv.bas: commitens hash på main som ändringen byggs mot.
-- ka_varv.kodkorning, granskorning: körningarnas id, så att samma start inte
-- skickas två gånger.
-- ka_varv.andring_sha256: kontrollsumman över ändringsfilen.
-- ka_varv.forsok: antal starter av körningen, 0 innan någon gjorts.
-- ka_varv.main_andringsbegaran: ändringsbegäran mot main.
--
-- Radskyddet och rättigheterna från 183 gäller tabellen och ändras inte.
--
-- Additiv och idempotent.

alter table public.ka_varv add column if not exists bas text;
alter table public.ka_varv add column if not exists kodkorning text;
alter table public.ka_varv add column if not exists granskorning text;
alter table public.ka_varv add column if not exists andring_sha256 text;
alter table public.ka_varv add column if not exists forsok integer not null default 0;
alter table public.ka_varv add column if not exists main_andringsbegaran integer;

-- Villkoren som namngivna villkor, så att en andra körning byter dem i stället för
-- att lägga till dubbletter (samma mönster som 183).
alter table public.ka_varv drop constraint if exists ka_varv_korning_check;
alter table public.ka_varv add constraint ka_varv_korning_check
  check ((bas is null or length(bas) <= 64)
     and (kodkorning is null or length(kodkorning) <= 64)
     and (granskorning is null or length(granskorning) <= 64)
     and (andring_sha256 is null or length(andring_sha256) <= 64)
     and forsok >= 0);

alter table public.ka_varv drop constraint if exists ka_varv_lage_check;
alter table public.ka_varv add constraint ka_varv_lage_check
  check (lage in ('underlag', 'kodar', 'grind', 'granskas', 'publiceras', 'forhandsvisning', 'merge', 'hos_kunden',
                  'lost', 'nytt_varv', 'aterstalls', 'aterstalld', 'eskalerad', 'stoppad', 'utgangen'));

comment on column public.ka_varv.bas is
  'Commitens hash på main som ändringen byggs mot. Migration 211.';
comment on column public.ka_varv.andring_sha256 is
  'Kontrollsumman över ändringsfilen som grinden prövade. Migration 211.';
comment on column public.ka_varv.forsok is
  'Antal starter av körningen på varvet. Migration 211.';
