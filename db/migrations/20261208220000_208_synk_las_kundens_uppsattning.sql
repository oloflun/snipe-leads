-- 208: speglingens läsroll får läsa kundens uppsättning (2026-12-08).
--
-- Synken i main läser som synk_las (migration 122), som bara fick läsrätt på
-- tabellerna som speglades då. Sedan 2026-12-07 speglas också kundens
-- uppsättning (scripts/railway_synk.py: KONFIG), och synken kraschade i main:
-- "permission denied for table workspaces". Här får rollen läsrätt på varje
-- tabell den nu läser. Bara läsning; rollen är fortfarande skrivskyddad.
-- Additiv och idempotent; en tabell som saknas hoppas över.

do $$
declare
  t text;
begin
  if not exists (select 1 from pg_roles where rolname = 'synk_las') then
    return;
  end if;
  foreach t in array array[
    'ss_tenants', 'workspaces', 'workspace_tenant_keys',
    'ss_customer_details', 'ss_customer_contacts', 'ss_category_rules', 'ss_channel_configs',
    'ss_gallringspolicy', 'ss_sending_domains',
    'ss_knowledge_base', 'ss_kb_version', 'ss_kb_forslag', 'ss_kb_skanningar',
    'agent_configs', 'agent_context_docs', 'agent_feedback',
    'ab_variants', 'ab_results', 'offers', 'lead_vyer',
    'crm_bolag', 'crm_personer', 'crm_affarer', 'crm_affarssteg', 'crm_aktiviteter',
    'crm_anteckningar', 'crm_bilagor', 'crm_externa_id', 'crm_handelser', 'crm_sparrar', 'crm_uppgifter',
    'bk_underlag', 'bk_verifikat', 'bk_verifikat_rad',
    'ss_avsandare', 'leads_produkter', 'leads_upplagg', 'leads_tester',
    'lead_handelser', 'lead_moten', 'lead_mote_tider', 'behandlingsbegransningar'
  ] loop
    if to_regclass('public.' || t) is not null then
      execute format('grant select on table public.%I to synk_las', t);
    end if;
  end loop;
end $$;
