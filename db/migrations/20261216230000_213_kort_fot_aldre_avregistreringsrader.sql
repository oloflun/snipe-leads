-- 213: den korta foten också i osända utkast vars fot slutar med en äldre
-- avregistreringsrad (Anton 2026-12-16, samma beställning som 212).
--
-- 212 byggde bara om foten när sista raden var dagens ("Vill du inte få fler
-- mejl …"). I development stod 840 av Snajps 3 957 osända utkast kvar med äldre
-- rader: "Avregistrera dig: <länk>" och "Vill du slippa fler mejl från oss:
-- <länk>". Här byggs de om till samma korta fot som 212: bolaget med org.nr,
-- policyraden och dagens avregistreringsrad med samma länk (engelsk rad när
-- länken bär ?l=en). Bara för Snajps två avsändarkonton, bara osända utkast.
-- Sändvägen bygger om foten i sändögonblicket ändå; det här gör att
-- granskaren ser det som skickas. Idempotent.

create or replace function pg_temp.kort_fot_aldre(t text, namn text, orgnr text, policy text) returns text
language plpgsql as $$
declare
  p int;
  pos int;
  svans text;
  rader text[];
  sista text;
  lank text;
  ny_sista text;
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
  rader := regexp_split_to_array(rtrim(svans, E'\n'), E'\n');
  sista := rader[array_length(rader, 1)];
  if sista is null or sista ~ '^(Vill du inte få fler mejl|Don''t want more emails)' then
    return t;
  end if;
  if sista !~* '^(Avregistrera|Vill du slippa|Unsubscribe)' then
    return t;
  end if;
  lank := substring(sista from '(https?://\S+)\s*$');
  if lank is null then
    return t;
  end if;
  ny_sista := case when lank ~ '\?l=en$'
                   then 'Don''t want more emails from us? Click here: ' || lank
                   else 'Vill du inte få fler mejl från oss? Klicka här: ' || lank end;
  return left(t, pos - 1) || E'\n--\n' || namn || ', org.nr ' || orgnr || E'\n'
         || 'Så behandlar ' || namn || ' personuppgifter: ' || policy || E'\n' || ny_sista;
end $$;

do $$
declare
  k uuid;
  v_namn text;
  v_orgnr text;
  policy text;
begin
  for k, v_namn, v_orgnr, policy in
    select d.tenant_id, d.juridiskt_namn, d.orgnr, btrim(d.policy_url)
      from public.ss_customer_details d
      join public.ss_tenants t on t.id = d.tenant_id
     where t.slug in ('snajp', 'kund-d2ae900d')
       and nullif(btrim(d.juridiskt_namn), '') is not null
       and nullif(btrim(d.orgnr), '') is not null
       and nullif(btrim(d.policy_url), '') is not null
  loop
    update public.outreach_messages m
       set body = pg_temp.kort_fot_aldre(m.body, v_namn, v_orgnr, policy)
     where m.tenant_id = k and m.direction = 'outbound' and m.sent_at is null and m.kasserad_at is null
       and pg_temp.kort_fot_aldre(m.body, v_namn, v_orgnr, policy) is distinct from m.body;
  end loop;
end $$;
