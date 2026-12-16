-- 212: Snajps juridiska namn och organisationsnummer i utskicksfoten, den korta
-- foten och den nya logotypen i signaturen (Anton 2026-12-16).
--
-- Antons ord: "lägg till den logotypen som standard för våra signaturer och se
-- till att det följer med i mergen och byts ut i alla utkast, även de som ligger
-- för att skickas imorgon … Lägg även till Snajp AI Handelsbolag som namn och
-- org nmr 969805-3783 … Ändra även foten i signaturen till det … så att vi kan
-- använda den korta foten i signaturen, med endast det fullständiga bolagsnamnet
-- och orgnmr samt länk till policyn och avregistreringslänken."
--
-- Gäller Snajps egna avsändare (slug 'snajp' och 'kund-d2ae900d', samma par
-- som 211). Ingen annan kund rörs.
--   1. ss_customer_details.juridiskt_namn (ny, additiv): namnet foten och
--      spärrens regel 1 använder. Arbetsytans visningsnamn (ss_tenants.name),
--      avsändarnamnet och supportens namn är oförändrade: bara foten säger
--      "Snajp AI Handelsbolag". Läses i get_tenant (postgres.py).
--   2. Organisationsnumret, och policylänken om den saknas.
--   3. Den korta foten (settings.fot_form = 'minimal'). En egen fot går före
--      den korta, så en sparad egen fot flyttas undan till fot_egen_fore_212
--      i stället för att raderas.
--   4. Signaturens logotyp pekar på /epost/snajp-logga-v3.png (orange överdel).
--      Nytt filnamn med flit: mejlklienternas bildproxy (Gmail) cachar per
--      adress, och den gamla adressen hade visat den gamla loggan länge.
--      Mejlets HTML byggs av signaturen i sändögonblicket, så alla osända
--      utkast får loggan när de skickas.
--   5. Foten i osända utkast byts mot den korta, så att granskaren ser det som
--      skickas. Sändvägen bygger om foten och signaturen även för redan
--      godkända, schemalagda utkast (scheduler._fot_vid_godkannande, anropad
--      i sändslingan), så också morgondagens utskick får den.
-- Ett skickat mejl ändras aldrig. Ingen köpost byter status.
-- Idempotent: en andra körning hittar inget att byta.

alter table public.ss_customer_details add column if not exists juridiskt_namn text;

comment on column public.ss_customer_details.juridiskt_namn is
  'Registrerat firmanamn i utskicksfoten och för send_guard regel 1, när det skiljer sig från arbetsytans namn (212).';

create or replace function pg_temp.kort_fot(t text, namn text, orgnr text, policy text) returns text
language plpgsql as $$
declare
  p int;
  pos int;
  svans text;
  sista text;
begin
  if t is null then
    return t;
  end if;
  p := strpos(reverse(t), E'\n--\n');
  if p = 0 then
    return t;
  end if;
  pos := length(t) - p - 2;
  svans := substr(t, pos + 4);
  sista := (regexp_split_to_array(rtrim(svans, E'\n'), E'\n'))[array_length(regexp_split_to_array(rtrim(svans, E'\n'), E'\n'), 1)];
  -- Bara en fot som slutar med avregistreringsraden byggs om; allt annat lämnas.
  if sista is null or sista !~ '^(Vill du inte få fler mejl|Don''t want more emails)' then
    return t;
  end if;
  return left(t, pos - 1) || E'\n--\n' || namn || ', org.nr ' || orgnr || E'\n'
         || 'Så behandlar ' || namn || ' personuppgifter: ' || policy || E'\n' || sista;
end $$;

do $$
declare
  kunder uuid[];
  v_namn constant text := 'Snajp AI Handelsbolag';
  v_orgnr constant text := '969805-3783';
  k uuid;
  policy text;
begin
  select array_agg(id) into kunder from public.ss_tenants where slug in ('snajp', 'kund-d2ae900d');
  if kunder is null then
    return;
  end if;

  foreach k in array kunder loop
    insert into public.ss_customer_details (tenant_id, orgnr, juridiskt_namn, policy_url)
    values (k, v_orgnr, v_namn, 'https://www.snajp.se/integritetspolicy')
    on conflict (tenant_id) do update
      set orgnr = excluded.orgnr,
          juridiskt_namn = excluded.juridiskt_namn,
          policy_url = coalesce(nullif(btrim(public.ss_customer_details.policy_url), ''), excluded.policy_url),
          updated_at = now()
      where public.ss_customer_details.orgnr is distinct from excluded.orgnr
         or public.ss_customer_details.juridiskt_namn is distinct from excluded.juridiskt_namn
         or nullif(btrim(public.ss_customer_details.policy_url), '') is null;
  end loop;

  update public.agent_configs c
     set settings = (
           (coalesce(c.settings, '{}'::jsonb) - 'fot_egen')
           || jsonb_build_object('fot_form', 'minimal')
           || case when c.settings ? 'fot_egen'
                   then jsonb_build_object('fot_egen_fore_212', c.settings->'fot_egen')
                   else '{}'::jsonb end
         ),
         updated_at = now()
   where c.tenant_id = any(kunder) and c.agent_type = 'leads'
     and (c.settings->>'fot_form' is distinct from 'minimal' or c.settings ? 'fot_egen');

  update public.agent_configs c
     set settings = replace(c.settings::text, '/epost/snajp-logga.png', '/epost/snajp-logga-v3.png')::jsonb,
         updated_at = now()
   where c.tenant_id = any(kunder) and c.agent_type = 'leads'
     and c.settings::text like '%/epost/snajp-logga.png%';

  foreach k in array kunder loop
    select d.policy_url into policy from public.ss_customer_details d where d.tenant_id = k;
    update public.outreach_messages m
       set body = pg_temp.kort_fot(m.body, v_namn, v_orgnr, btrim(policy))
     where m.tenant_id = k and m.direction = 'outbound' and m.sent_at is null and m.kasserad_at is null
       and pg_temp.kort_fot(m.body, v_namn, v_orgnr, btrim(policy)) is distinct from m.body;
  end loop;
end $$;
