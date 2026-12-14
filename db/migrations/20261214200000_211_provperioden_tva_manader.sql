-- 211: provperioden är två månader i Snajps erbjudande och i osända utkast
-- (Antons beslut 2026-11-30, Sebbes beställning 2026-12-14).
--
-- Koden säger två månader sedan 2026-11-30, men Snajps sparade erbjudande i
-- databasen sa ännu tre, så varje nytt utkast fick fel längd och hölls av
-- sändvägens spärr (scheduler, `provperiod_tre_manader`). Här rättas
--   1. settings.erbjudanden hos Snajps egna avsändare, och
--   2. deras utkast som inte gått ut: bara talet byts, allt annat står
--      tecken för tecken som förut.
-- Samma regler som scripts/provperiod_i_utkast.py och
-- app/leads/provperiod.py:med_tva_manader: talet byts bara i en mening som
-- också nämner provet, och aldrig när den talar om tre månader bakåt i tiden.
-- Ett skickat mejl ändras aldrig. Ingen köpost byter status: det som väntar på
-- granskning väntar kvar, och ett godkänt utkast behåller sitt godkännande.
-- Idempotent: en andra körning hittar inget att byta.

create or replace function pg_temp.tva_manader(t text) returns text
language plpgsql as $$
declare
  m text[];
  mening text;
  ut text := '';
begin
  if t is null or t !~* '(tre|3|three)\s*-?\s*(månad|mån\M|month)' then
    return t;
  end if;
  for m in
    select regexp_matches(t, '((?:[^.!?\n]|[.!?](?!\s|$))*(?:[.!?]|\n|$))', 'g')
  loop
    mening := m[1];
    if mening ~* '(pilot|provperiod|provtid|prova|\mprov\M|testperiod|testa|kostnadsfri|gratis|utan kostnad|trial|free)'
       and mening !~* '(tre|3|three)\s*-?\s*(månad|mån|month)\w*\s+(sedan|sen|tillbaka|ago|back)\M'
       and mening !~* '(senaste|sista|förra|gångna|last|past|previous|varje|every)\s+(tre|3|three)\s*-?\s*(månad|mån|month)'
    then
      mening := regexp_replace(mening, '(?<![\w,.])tre(\s*-\s*|\s*)(?=månad|mån\M|month)', 'två\1', 'g');
      mening := regexp_replace(mening, '(?<![\w,.])Tre(\s*-\s*|\s*)(?=månad|mån\M|month)', 'Två\1', 'g');
      mening := regexp_replace(mening, '(?<![\w,.])3(\s*-\s*|\s*)(?=månad|mån\M|month)', '2\1', 'g');
      mening := regexp_replace(mening, '(?<![\w,.])three(\s*-\s*|\s*)(?=month)', 'two\1', 'g');
      mening := regexp_replace(mening, '(?<![\w,.])Three(\s*-\s*|\s*)(?=month)', 'Two\1', 'g');
    end if;
    ut := ut || mening;
  end loop;
  return ut;
end $$;

do $$
declare
  kunder uuid[];
begin
  select array_agg(id) into kunder from public.ss_tenants where slug in ('snajp', 'kund-d2ae900d');
  if kunder is null then
    return;
  end if;

  update public.agent_configs c
     set settings = jsonb_set(c.settings, '{erbjudanden}', pg_temp.tva_manader((c.settings->'erbjudanden')::text)::jsonb)
   where c.tenant_id = any(kunder)
     and c.settings ? 'erbjudanden'
     and pg_temp.tva_manader((c.settings->'erbjudanden')::text) is distinct from (c.settings->'erbjudanden')::text;

  create temp table provperiod_bytta on commit drop as
    select m.id, m.thread_id, pg_temp.tva_manader(m.subject) as subject, pg_temp.tva_manader(m.body) as body
      from public.outreach_messages m
     where m.tenant_id = any(kunder) and m.direction = 'outbound' and m.sent_at is null and m.kasserad_at is null
       and (m.body ~* '(tre|3|three)\s*-?\s*(månad|mån\M|month)' or m.subject ~* '(tre|3|three)\s*-?\s*(månad|mån\M|month)');

  update public.outreach_messages m
     set subject = b.subject, body = b.body
    from provperiod_bytta b
   where m.id = b.id and (m.subject is distinct from b.subject or m.body is distinct from b.body);

  -- Spärrens skäl gäller inte längre för de utkast som nu säger två.
  update public.send_queue q
     set gate_checks = q.gate_checks - 'send_guard_regel' - 'send_guard_skal' - 'send_guard_skal_en'
    from provperiod_bytta b
   where q.tenant_id = any(kunder) and q.thread_id = b.thread_id
     and q.gate_checks->>'send_guard_regel' = 'provperiod_tre_manader'
     and b.body !~* '(tre|3|three)\s*-?\s*(månad|mån\M|month)';
end $$;
