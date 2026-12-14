-- 219: läget vantar_manniska på den kodande agentens varv (planen för den autonoma
-- supportagenten, uppgift 5.3; besluten står i docs/BESLUT.md 2026-12-13 och 2026-12-14).
--
-- ## Varför
--
-- En ändring i backenden slås aldrig ihop av dirigenten. Ändringsbegäran öppnas och
-- förhandsmiljön byggs som för en rättning i gränssnittet, och sedan väntar varvet på att en
-- människa slår ihop den eller stänger den. Läget vantar_manniska ligger efter forhandsvisning,
-- bredvid merge. Ingenting här gör något av sig självt: dirigenten är avstängd (KA_PA av), och
-- backendspåret har en egen brytare (KA_BACKEND_PA av).
--
-- ## Vad som ändras
--
-- ka_varv_lage_check tas bort och läggs till med vantar_manniska. Inga nya kolumner: länken
-- byggs av ändringsbegärans nummer, som varvet redan bär.
--
-- Radskyddet och rättigheterna från 183 gäller tabellen och ändras inte.
--
-- Additiv och idempotent.

alter table public.ka_varv drop constraint if exists ka_varv_lage_check;
alter table public.ka_varv add constraint ka_varv_lage_check
  check (lage in ('underlag', 'kodar', 'grind', 'granskas', 'publiceras', 'forhandsvisning', 'merge',
                  'vantar_manniska', 'hos_kunden',
                  'lost', 'nytt_varv', 'aterstalls', 'aterstalld', 'eskalerad', 'stoppad', 'utgangen'));
