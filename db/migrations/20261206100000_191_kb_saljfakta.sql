-- 191: säljfakta ur kundens webbplats får slag, produkt, belägg och ursprung (P7).
--
-- Planen 2026-12-04 (docs/PLAN-BUDDY-2026-12-04.md, P7) och instruktionens
-- tillägg B (docs/plan-buddy/00-INSTRUKTION.md): webbplatshämtningen lämnar
-- säljfakta i sex fasta slag, varje med sidans adress och ett ordagrant citat,
-- knutna till en av kundens produkter eller till hela företaget
-- (snajp-support/app/kb_skanning.py). Stegspecen: docs/plan-buddy/p7.md.
--
--   ss_knowledge_base.slag          ett av de sex slagen, null för allt annat
--   ss_knowledge_base.produkt       produktens namn; null = hela företaget
--   ss_knowledge_base.belagg        [{text, citat}]: varje faktum med sitt citat
--   ss_knowledge_base.ursprung      'webbplats' = tillagd direkt ur onboardingens
--                                   första hämtning, utan kundens granskning;
--                                   'forslag' = ett webbplatsförslag kunden lagt
--                                   till; null = kundens egen artikel
--   ss_knowledge_base.uppdaterad_at när artikeln senast byttes mot ett förslag
--
--   ss_kb_forslag.slag, produkt, belagg   samma som ovan
--   ss_kb_forslag.ersatter_artikel_id     artikeln förslaget ersätter (det
--                                         gamla visas bredvid det nya)
--
--   ss_kb_skanningar.profiler   ['support'], ['salj'] eller båda
--   ss_kb_skanningar.adresser   enskilda sidor kunden lagt till
--   ss_kb_skanningar.forlopp    {steg, sidor, sidtak}: skrivs under hämtningen
--   ss_kb_skanningar.utfall     vad hämtningen gav, när den är klar
--
-- Inga nya tabeller: radnivåskyddet (121, 009), rättigheterna (009, 069, 121)
-- och speglingen följer tabellerna. Additiv och idempotent; null på gamla
-- rader, som då räknas som förut (hela företaget, inget slag).
--
-- Måste vara körd innan koden som läser kolumnerna går live
-- (app/storage/postgres.py: list_kb, add_kb_article, add_kb_forslag,
-- lagg_till_kb_forslag, skapa_kb_skanning, avsluta_kb_skanning).

alter table public.ss_knowledge_base
  add column if not exists slag text,
  add column if not exists produkt text,
  add column if not exists belagg jsonb,
  add column if not exists ursprung text,
  add column if not exists uppdaterad_at timestamptz;

alter table public.ss_kb_forslag
  add column if not exists slag text,
  add column if not exists produkt text,
  add column if not exists belagg jsonb,
  add column if not exists ersatter_artikel_id uuid;

alter table public.ss_kb_skanningar
  add column if not exists profiler jsonb,
  add column if not exists adresser jsonb,
  add column if not exists forlopp jsonb,
  add column if not exists utfall jsonb;

do $$
begin
  if not exists (select 1 from pg_constraint where conname = 'ss_knowledge_base_slag_check') then
    alter table public.ss_knowledge_base
      add constraint ss_knowledge_base_slag_check
      check (slag is null or slag in ('erbjudande', 'malgrupp', 'problem', 'bevis', 'pris', 'skillnad'));
  end if;
  if not exists (select 1 from pg_constraint where conname = 'ss_knowledge_base_ursprung_check') then
    alter table public.ss_knowledge_base
      add constraint ss_knowledge_base_ursprung_check
      check (ursprung is null or ursprung in ('webbplats', 'forslag'));
  end if;
  if not exists (select 1 from pg_constraint where conname = 'ss_kb_forslag_slag_check') then
    alter table public.ss_kb_forslag
      add constraint ss_kb_forslag_slag_check
      check (slag is null or slag in ('erbjudande', 'malgrupp', 'problem', 'bevis', 'pris', 'skillnad'));
  end if;
end;
$$;

-- Luckorna per produkt och Iris urval läser kundens säljartiklar.
create index if not exists ss_knowledge_base_salj_idx
  on public.ss_knowledge_base (tenant_id, produkt, slag)
  where category = 'salj';

comment on column public.ss_knowledge_base.slag is
  'Säljfaktumets slag: erbjudande, malgrupp, problem, bevis, pris eller skillnad. Migration 191.';
comment on column public.ss_knowledge_base.produkt is
  'Produkten faktumet gäller (namnet). Null = hela företaget. Migration 191.';
comment on column public.ss_knowledge_base.ursprung is
  'webbplats = tillagd direkt ur första hämtningen, forslag = godkänt webbplatsförslag, null = kundens egen. Migration 191.';
comment on column public.ss_kb_forslag.ersatter_artikel_id is
  'Artikeln förslaget ersätter när kunden lägger till det. Migration 191.';
