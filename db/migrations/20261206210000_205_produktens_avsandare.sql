-- 205: produktens avsändare pekar på en avsändare som finns (granskningen av
-- buddy/samlat 2026-12-06, S5).
--
-- ## Varför
--
-- 195 gav leads_produkter kolumnen avsandare_id ("främmande nyckeln läggs till
-- när båda finns"), och 186 gav ss_avsandare. Nyckeln lades aldrig till: raderas
-- en avsändare pekar produkten på ett id som inte finns. Utskicken väljer nu
-- produktens avsändare först (app/leads/avsandare.py:valj), så pekaren ska nollas
-- när avsändaren försvinner, inte peka ut i tomma luften. Utan avsändare faller
-- valet tillbaka på kundens standard, som förut.
--
-- ## Låset
--
-- scripts/railway_migrate.py kör filen i en transaktion. `add constraint` tar
-- SHARE ROW EXCLUSIVE på båda tabellerna och håller det till commit, så
-- `validate` går under samma lås. Tabellerna är små (en rad per produkt och per
-- avsändare hos varje kund), och genomgången är kort. `not valid` och `validate`
-- står kvar som form, så att satserna går att köra var för sig om tabellerna växer.
--
-- Additiv och idempotent: kan köras om utan verkan. En rad som redan pekar på en
-- avsändare som inte finns nollas först, annars hade valideringen fallit.

update public.leads_produkter p
   set avsandare_id = null
 where p.avsandare_id is not null
   and not exists (select 1 from public.ss_avsandare a where a.id = p.avsandare_id);

do $$
begin
  if not exists (select 1 from pg_constraint where conname = 'leads_produkter_avsandare_id_fkey') then
    alter table public.leads_produkter add constraint leads_produkter_avsandare_id_fkey
      foreign key (avsandare_id) references public.ss_avsandare(id) on delete set null not valid;
  end if;
end $$;

alter table public.leads_produkter validate constraint leads_produkter_avsandare_id_fkey;

comment on column public.leads_produkter.avsandare_id is
  'Produktens avsändare (ss_avsandare), före kundens standard i utskicken. Nollas när avsändaren tas bort. Migration 195, nyckeln 205.';
