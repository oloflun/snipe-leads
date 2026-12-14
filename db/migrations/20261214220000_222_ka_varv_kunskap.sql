-- 222: kunskapsfilen på den kodande agentens varv (planen för den autonoma supportagenten,
-- uppgift 5.5).
--
-- ## Varför
--
-- Ändrar en rättning vad hjälpagenten ska kunna svara lämnar den kodande agenten en kunskapsfil
-- bredvid ändringen: hjälpartiklarna, deras källistor och facit. Den prövas i en egen grind och
-- publiceras som en egen ändringsbegäran som alltid väntar på en människa. Rättningen går sin väg
-- utan att vänta på den. Varvet bär därför kunskapsfilens eget läge, skilt från varvets: läget,
-- kontrollsumman, grindens brister, ändringsbegärans nummer och version, och versionen GitHub
-- visade när en människa slog ihop den (samma räknare som uppgift 5.4). Bara koder, nummer,
-- versioner och tider: aldrig kundens text. Ingenting här gör något av sig självt: dirigenten är
-- avstängd (KA_PA av), och kunskapsfilen har en egen brytare (KA_KUNSKAP_PA av).
--
-- Kolumnen skrivs bara av lagrets egen metod (andra_ka_kunskap), som inte rör varvets
-- updated_at: varvets tidsgränser och säkringen gäller rättningen, inte kunskapsfilen.
--
-- ## Vad som läggs till
--
-- ka_varv.kunskap: kunskapsfilens läge som ett objekt, eller null när varvet inte har någon.
--
-- Radskyddet och rättigheterna från 183 gäller tabellen och ändras inte.
--
-- Additiv och idempotent.

alter table public.ka_varv add column if not exists kunskap jsonb;

-- Villkoret som ett namngivet villkor, så att en andra körning byter det i stället för att
-- lägga till en dubblett (samma mönster som 211).
alter table public.ka_varv drop constraint if exists ka_varv_kunskap_check;
alter table public.ka_varv add constraint ka_varv_kunskap_check
  check (
    kunskap is null
    or (
      jsonb_typeof(kunskap) = 'object'
      and kunskap->>'lage' in (
        'falld', 'godkand', 'publiceras', 'vantar_manniska', 'ihopslagen', 'stangd', 'publicering_fel',
        'avbruten'
      )
      and length(kunskap::text) <= 16000
    )
  );

-- Dirigenten läser varje runda de varv vars kunskapsfil väntar, också när ärendet är stängt.
create index if not exists ka_varv_kunskap_lage_idx
  on public.ka_varv ((kunskap->>'lage'))
  where kunskap is not null;

comment on column public.ka_varv.kunskap is
  'Kunskapsfilens läge (uppgift 5.5): lage, sha256, brister, ändringsbegäran, version och ihopslagen version. Bara koder, nummer, versioner och tider. Migration 222.';
