-- 224: den låsta bedömningen på varvet (planen för den autonoma supportagenten, uppgift 6.2;
-- besluten står i docs/BESLUT.md).
--
-- ## Varför
--
-- Lärslingan (fas 6) jämför agentens första bedömning med vad en människa sedan gjorde. Det
-- håller bara om bedömningen står som den gjordes: en bedömning som skrivits om i efterhand ser
-- alltid rätt ut. Bedömningen sparas därför på varvet när den görs (215, och från 6.2 också när
-- sorteringen ger ärendet till den kodande agenten) och går därefter inte att ändra.
-- Lagringen nekar redan en sådan skrivning (app/storage: BedomningenArLast). Ett villkor kan inte
-- jämföra raden före och efter en skrivning, så låset i databasen är en utlösare: den håller
-- också för en skrivning som går förbi lagringen. Ingenting här gör något av sig
-- självt: dirigenten är avstängd (KA_PA av).
--
-- ## Vad som läggs till
--
-- public.ka_varv_bedomning_last(): utlösarens funktion. Nekar varje skrivning av kolumnen
-- bedomning på en rad som redan bär en bedömning, också till null och till samma värde igen,
-- med felkoden restrict_violation och villkorsnamnet ka_varv_bedomning_last (så att lagringen
-- känner igen just det här nekandet).
-- Utlösaren ka_varv_bedomning_last: före en uppdatering som skriver bedomning. Den första
-- bedömningen (en rad där kolumnen är null) skrivs som förut, och varvets övriga kolumner rörs
-- inte av låset. En rad som raderas (ärendet gallras eller raderas) raderas som förut.
--
-- Radskyddet och rättigheterna från 183 gäller tabellen och ändras inte.
--
-- Additiv och idempotent.

create or replace function public.ka_varv_bedomning_last() returns trigger
language plpgsql
set search_path = pg_catalog
as $$
begin
  if old.bedomning is not null then
    raise exception 'agentens första bedömning på varvet skrivs aldrig om'
      using errcode = 'restrict_violation', constraint = 'ka_varv_bedomning_last';
  end if;
  return new;
end $$;

revoke all on function public.ka_varv_bedomning_last() from public;

-- Samma namn varje körning: en andra körning byter utlösaren i stället för att lägga till en
-- till (samma mönster som de namngivna villkoren i 211).
drop trigger if exists ka_varv_bedomning_last on public.ka_varv;
create trigger ka_varv_bedomning_last before update of bedomning on public.ka_varv
  for each row execute function public.ka_varv_bedomning_last();

comment on function public.ka_varv_bedomning_last() is
  'Den låsta bedömningen (uppgift 6.2): nekar en skrivning av ka_varv.bedomning när raden redan bär en. Migration 224.';
