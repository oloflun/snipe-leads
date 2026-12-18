-- 215: sorteringens bedömning på varvet (den autonoma supportagenten, uppgift 2.9:
-- överlämningskortet).
--
-- ## Varför
--
-- När sorteringen (uppgift 2.4) lämnar ett ärende till en människa ska den som tar över
-- se vad agenten bedömde och varför, inte börja från noll. Bedömningen räknas av vanlig
-- kod ur granskarens rapport och kundens läge i den miljö kunden använder (uppgift 2.5).
-- Läget läses om varje runda och kan ha ändrats när människan öppnar ärendet, så
-- bedömningen sparas på varvet i det ögonblick den gjordes. Kortet i adminens
-- Felrapporter läser den därifrån, och står därför kvar efter en omladdning.
-- Ingenting här gör något av sig självt: brytaren GRANSKARE_PA är av.
--
-- ## Vad som läggs till
--
-- ka_varv.bedomning: sorteringens spår och skäl, om ärendet ska till Snajp, vad som läses
-- först, hur många kunder som delar läget, systemärendets nummer och lägets koder
-- (app/ka/overlamning.py: bedomning). Bara koder, sant eller falskt och heltal: aldrig
-- kundens namn, adresser eller text.
--
-- Radskyddet och rättigheterna från 183 gäller tabellen och ändras inte.
--
-- Additiv och idempotent.

alter table public.ka_varv add column if not exists bedomning jsonb;

-- Villkoret som namngivet villkor, så att en andra körning byter det i stället för att
-- lägga till en dubblett (samma mönster som 183 och 211).
alter table public.ka_varv drop constraint if exists ka_varv_bedomning_check;
alter table public.ka_varv add constraint ka_varv_bedomning_check
  check (bedomning is null or jsonb_typeof(bedomning) = 'object');

comment on column public.ka_varv.bedomning is
  'Sorteringens bedömning när ärendet lämnades till en människa: bara koder och tal. Migration 215.';
