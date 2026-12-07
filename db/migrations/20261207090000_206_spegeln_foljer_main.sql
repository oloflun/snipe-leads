-- 206: spegeln följer main i allt (Antons beslut 2026-12-07, docs/BESLUT.md).
--
-- scripts/railway_synk.py speglar sedan i dag också kundens uppsättning
-- (railway_synk.KONFIG: kunden själv, inställningar, kunskapsbas, CRM,
-- produkter m.m.), och en ändring i development står kvar i 48 timmar innan
-- main skriver över den. Det kräver samma två saker som migration 111 gav
-- körningarna:
--
-- * synk_andrad_at: när raden senast skrevs, satt av en trigger. Kolumnen
--   läggs till UTAN värde på befintliga rader och får standardvärdet först
--   efteråt: en rad som fanns före i dag räknas inte som en färsk ändring i
--   development, så att spegeln blir lik main vid första synken.
-- * synk_raderingar: en radering i main förs över till development.
--
-- Körs i båda miljöerna. Additiv och idempotent; en tabell som saknas hoppas
-- över (tabellerna från migration 186–205 finns i main först efter releasen).

do $$
declare
  t text;
  nycklar text;
begin
  foreach t in array array[
    'ss_tenants',
    'ss_customer_details', 'ss_customer_contacts', 'ss_category_rules', 'ss_channel_configs',
    'ss_gallringspolicy', 'ss_sending_domains',
    'ss_knowledge_base', 'ss_kb_version', 'ss_kb_forslag', 'ss_kb_skanningar',
    'agent_configs', 'agent_context_docs', 'agent_feedback',
    'ab_variants', 'ab_results', 'offers', 'lead_vyer',
    'crm_bolag', 'crm_personer', 'crm_affarer', 'crm_affarssteg', 'crm_aktiviteter',
    'crm_anteckningar', 'crm_bilagor', 'crm_externa_id', 'crm_handelser', 'crm_sparrar', 'crm_uppgifter',
    'bk_underlag', 'bk_verifikat', 'bk_verifikat_rad',
    'ss_avsandare', 'leads_produkter', 'leads_upplagg', 'leads_tester', 'medlemsinsyn'
  ]
  loop
    if to_regclass('public.' || t) is null then
      continue;
    end if;
    select string_agg(quote_literal(a.attname), ', ' order by array_position(i.indkey::int2[], a.attnum))
      into nycklar
      from pg_index i
      join pg_attribute a on a.attrelid = i.indrelid and a.attnum = any(i.indkey)
     where i.indrelid = ('public.' || t)::regclass and i.indisprimary;
    if nycklar is null then
      continue;  -- ingen primärnyckel: synken kan inte para raderna
    end if;
    execute format('alter table public.%I add column if not exists synk_andrad_at timestamptz', t);
    execute format('alter table public.%I alter column synk_andrad_at set default now()', t);
    execute format('drop trigger if exists synk_markera on public.%I', t);
    execute format('create trigger synk_markera before insert or update on public.%I
                    for each row execute function public.synk_markera()', t);
    execute format('drop trigger if exists synk_radera on public.%I', t);
    execute format('create trigger synk_radera after delete on public.%I
                    for each row execute function public.synk_radera(%s)', t, nycklar);
  end loop;
end $$;
