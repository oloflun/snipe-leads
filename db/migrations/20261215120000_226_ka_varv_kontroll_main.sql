-- 226: varvlägena vantar_main och kontroll_main, och kontrollens utfall, på den kodande agentens
-- varv (planen för den autonoma supportagenten, uppgift 8.2b; besluten står i docs/BESLUT.md).
--
-- ## Varför
--
-- Ett ärende är löst när det stämmer för kunden i main, i kundens vy och kundens läge. I dag
-- slutar flödet i lost med kundens status i_development. Med brytaren KA_MAIN_PA på går kundens
-- ja i stället till vantar_main, där varvet väntar på att en människa slår ihop ändringsbegäran
-- mot main, och sedan till kontroll_main, där granskaren ser kundens sida i main och fem villkor
-- prövas av kod. Först då sätts kundens status i_main. Ingenting här gör något av sig självt:
-- dirigenten är avstängd (KA_PA av), och kontrollen i main har en egen brytare (KA_MAIN_PA av).
--
-- ## Vad som läggs till
--
-- ka_varv.main_kontroll: kontrollens utfall i main, villkor för villkor. Bara utfallet (ja eller
-- nej), villkoren som sant eller falskt och hur många kunder som delar läget, aldrig kundens text.
-- Överlämningskortet visar det, så att den som tar ärendet ser vilket villkor som inte höll.
-- ka_varv_lage_check: lägena vantar_main och kontroll_main.
--
-- Radskyddet och rättigheterna från 183 gäller tabellen och ändras inte.
--
-- Additiv och idempotent.

alter table public.ka_varv add column if not exists main_kontroll jsonb;

-- Villkoren som namngivna villkor, så att en andra körning byter dem i stället för att lägga till
-- dubbletter (samma mönster som 211).
alter table public.ka_varv drop constraint if exists ka_varv_main_kontroll_check;
alter table public.ka_varv add constraint ka_varv_main_kontroll_check
  check (
    main_kontroll is null
    or (jsonb_typeof(main_kontroll) = 'object'
        and main_kontroll ->> 'utfall' in ('ja', 'nej')
        and length(main_kontroll::text) <= 1000)
  );

alter table public.ka_varv drop constraint if exists ka_varv_lage_check;
alter table public.ka_varv add constraint ka_varv_lage_check
  check (lage in ('underlag', 'kodar', 'grind', 'granskas', 'publiceras', 'forhandsvisning', 'merge',
                  'vantar_manniska', 'hos_kunden', 'vantar_main', 'kontroll_main',
                  'lost', 'nytt_varv', 'aterstalls', 'aterstalld', 'eskalerad', 'stoppad', 'utgangen',
                  'skuggad'));

comment on column public.ka_varv.main_kontroll is
  'Kontrollen i main (KA_MAIN_PA, uppgift 8.2b): utfallet ja eller nej, villkoren som sant eller falskt och delas_av. Bara koder och tal. Migration 226.';
