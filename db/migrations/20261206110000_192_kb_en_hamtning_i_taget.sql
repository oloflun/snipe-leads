-- 192: en hämtning av webbplatsen i taget per kund, och aldrig samma
-- säljartikel ur webbplatsen två gånger (P7, rättningsrundan 2026-12-05).
--
-- Granskningen av P7 (docs/plan-buddy/p7.md, rättning 2.1) visade att "en
-- hämtning i taget" bara var en läsning följd av en skrivning i koden
-- (snajp-support/app/api/kb.py): två starter samtidigt gav två hämtningar, och
-- onboardingens direkta tillägg lade då in varje säljartikel två gånger. Här
-- får databasen sista ordet.
--
--   ss_kb_skanningar_en_pagaende_idx   högst en rad med status 'pagar' per kund.
--       Koden fångar krocken och svarar som när en hämtning redan pågår
--       (app/storage/postgres.py: skapa_kb_skanning lämnar None).
--   ss_knowledge_base_webbplats_slag_idx   högst en artikel ur webbplatsen
--       (ursprung 'webbplats') per kund, produkt och slag. Kundens egna
--       artiklar och godkända förslag berörs inte.
--   ss_kb_skanningar.fel_kod   en stabil kod bredvid meningen i `fel`
--       (rättning 2.8), så att gränssnittet kan välja text på koden.
--
-- Städningen först, annars går indexen inte att skapa:
--
--   1. Rader som stått som 'pagar' i mer än en halvtimme hålls inte av någon
--      process (hämtningen körs i api-processen och överlever ingen omstart).
--      De avslutas som 'fel' med skälet. Har en kund ändå flera pågående står
--      den nyaste kvar.
--   2. Säljartiklar ur webbplatsen som finns två gånger för samma kund,
--      produkt och slag: den äldsta står kvar, de senare tas bort. De har
--      lagts till av felet ovan, utan att någon människa sett dem, och bär
--      samma belägg som den som står kvar. Före 191 finns inga sådana rader
--      alls, så i en miljö där 191 och 192 körs tillsammans tas ingenting bort.
--
-- Additiv i övrigt och idempotent. Måste vara körd innan koden som skriver
-- `fel_kod` går live (app/storage/postgres.py: skapa_kb_skanning,
-- avsluta_kb_skanning, avbryt_pagaende_kb_skanningar).

alter table public.ss_kb_skanningar
  add column if not exists fel_kod text;

comment on column public.ss_kb_skanningar.fel_kod is
  'Stabil kod för skälet i fel (t.ex. tiden_ute, omstart, inte_egen_webbplats). Null på rader från före migration 192.';

-- 1. Döda pågående rader.
update public.ss_kb_skanningar
   set status = 'fel',
       fel = 'Hämtningen avbröts. Starta den igen.',
       fel_kod = 'avbruten',
       klar_at = now()
 where status = 'pagar'
   and startad_at < now() - interval '30 minutes';

update public.ss_kb_skanningar s
   set status = 'fel',
       fel = 'Hämtningen avbröts. Starta den igen.',
       fel_kod = 'avbruten',
       klar_at = now()
 where s.status = 'pagar'
   and exists (
     select 1 from public.ss_kb_skanningar n
      where n.tenant_id = s.tenant_id
        and n.status = 'pagar'
        and (n.startad_at, n.id) > (s.startad_at, s.id)
   );

create unique index if not exists ss_kb_skanningar_en_pagaende_idx
  on public.ss_kb_skanningar (tenant_id)
  where status = 'pagar';

-- 2. Dubbletter bland artiklarna ur webbplatsen.
delete from public.ss_knowledge_base d
 where d.ursprung = 'webbplats'
   and d.slag is not null
   and exists (
     select 1 from public.ss_knowledge_base k
      where k.tenant_id = d.tenant_id
        and k.ursprung = 'webbplats'
        and k.slag = d.slag
        and lower(btrim(coalesce(k.produkt, ''))) = lower(btrim(coalesce(d.produkt, '')))
        and (k.created_at, k.id) < (d.created_at, d.id)
   );

create unique index if not exists ss_knowledge_base_webbplats_slag_idx
  on public.ss_knowledge_base (tenant_id, slag, lower(btrim(coalesce(produkt, ''))))
  where ursprung = 'webbplats' and slag is not null;
