-- 227: varvläget slutkontroll och slutkontrollens utfall, på den kodande agentens varv (planen för
-- den autonoma supportagenten, uppgift 8.1b; besluten står i docs/BESLUT.md).
--
-- ## Varför
--
-- Ett ärende är löst när det stämmer för kunden, i kundens vy och kundens läge. I dag går en
-- rättning till kunden ("Redo att testa") direkt när den slagits ihop med development. Med
-- brytaren GRANSKARE_PA på går den i stället till slutkontroll, där granskaren öppnar samma sida i
-- förhandsmiljön, med rättningen och kundens data, och jämför med det kunden väntade sig och det som
-- hände. Stämmer det går varvet till kunden. Stämmer det inte går ärendet tillbaka, ett nytt varv,
-- i stället för till kunden. Ingenting här gör något av sig självt: dirigenten är avstängd (KA_PA
-- av), och granskaren har sin egen brytare (GRANSKARE_PA av).
--
-- ## Vad som läggs till
--
-- ka_varv.slutkontroll: slutkontrollens utfall (stammer, stammer_inte eller kunde_inte_provas),
-- skälet som en kod, antalet sidfel och anrop som föll, och granskarens svar om det väntade och det
-- felaktiga syns, som koder. Aldrig kundens text. Överlämningskortet läser det.
-- ka_varv_lage_check: läget slutkontroll.
--
-- Radskyddet och rättigheterna från 183 gäller tabellen och ändras inte.
--
-- Additiv och idempotent.

alter table public.ka_varv add column if not exists slutkontroll jsonb;

-- Villkoren som namngivna villkor, så att en andra körning byter dem i stället för att lägga till
-- dubbletter (samma mönster som 211).
alter table public.ka_varv drop constraint if exists ka_varv_slutkontroll_check;
alter table public.ka_varv add constraint ka_varv_slutkontroll_check
  check (
    slutkontroll is null
    or (jsonb_typeof(slutkontroll) = 'object'
        and slutkontroll ->> 'utfall' in ('stammer', 'stammer_inte', 'kunde_inte_provas')
        and length(slutkontroll::text) <= 1000)
  );

alter table public.ka_varv drop constraint if exists ka_varv_lage_check;
alter table public.ka_varv add constraint ka_varv_lage_check
  check (lage in ('underlag', 'kodar', 'grind', 'granskas', 'publiceras', 'forhandsvisning', 'merge',
                  'vantar_manniska', 'slutkontroll', 'hos_kunden', 'vantar_main', 'kontroll_main',
                  'lost', 'nytt_varv', 'aterstalls', 'aterstalld', 'eskalerad', 'stoppad', 'utgangen',
                  'skuggad'));

comment on column public.ka_varv.slutkontroll is
  'Slutkontrollen i kundens vy (GRANSKARE_PA, uppgift 8.1b): utfallet, skälet som kod, sidfel och svarsfel som tal och visar_vantat/visar_faktiskt som koder. Bara koder och tal. Migration 227.';
