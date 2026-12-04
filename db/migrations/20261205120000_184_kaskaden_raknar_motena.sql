-- 184: gallringens tak räknar mötena och det som hänger på dem.
--
-- Migration 179 lade till lead_moten och lead_mote_tider, och 182
-- kalender_utskick. Alla tre försvinner med sitt prospekt genom ON DELETE
-- CASCADE (mötet med prospektet och tråden, tiderna och utskicken med mötet).
-- Taket i gallringen (146) räknar varje rad kaskaden tar, och katalogtestet i
-- snajp-support/tests/db/test_gallring.py
-- (test_varje_kaskad_fran_gallringen_raknas) fällde de nya tabellerna: ett
-- prospekt med tio möten hade vägt lika mycket som ett utan.
--
-- gallring_kaskad är 151 med tre rader till. Mötet räknas en gång, på
-- prospektet: varje möte bär prospect_id (not null), och tråden det kan peka
-- på hör till samma prospekt. Tiderna och utskicken räknas på sitt möte.
-- Additiv och idempotent.
--
-- Känd gräns, samma som i 151: mötets egen tid ingår inte i prospektets
-- senaste aktivitet i gallringens urval. Ett möte bokas genom ett svar eller
-- ett utkast på tråden, som redan räknas som aktivitet.

create or replace function public.gallring_kaskad(
  p_mejl uuid[], p_arenden uuid[], p_minne uuid[], p_kunder uuid[],
  p_prospekt uuid[], p_genererade uuid[]
)
returns jsonb
language sql
stable
set search_path = public, pg_temp
as $$
  with arenden as (
    select unnest(p_arenden) as id
    union
    select t.id from public.ss_tickets t where t.customer_id = any(p_kunder)
  ),
  utkast as (select d.id from public.ss_drafts d where d.email_id = any(p_mejl)),
  samtal as (select c.id from public.ss_conversations c where c.ticket_id in (select id from arenden)),
  tradar as (select t.id from public.outreach_threads t where t.prospect_id = any(p_prospekt)),
  demolankar as (select d.token from public.ss_demolankar d where d.thread_id in (select id from tradar)),
  moten as (select m.id from public.lead_moten m where m.prospect_id = any(p_prospekt))
  select jsonb_build_object(
    -- Under mejlen.
    'ss_drafts',               (select count(*) from utkast),
    'ss_human_reviews',        (select count(*) from public.ss_human_reviews r where r.draft_id in (select id from utkast)),
    'ss_email_attachments',    (select count(*) from public.ss_email_attachments a where a.email_id = any(p_mejl)),
    'ss_classifications',      (select count(*) from public.ss_classifications c where c.email_id = any(p_mejl)),
    'ss_decision_log',         (select count(*) from public.ss_decision_log l where l.email_id = any(p_mejl)),
    -- Under kunderna och ärendena.
    'ss_tickets',              (select count(*) from arenden a where a.id <> all(p_arenden)),
    'customer_memory',         (select count(*) from public.customer_memory m
                                 where m.customer_id = any(p_kunder) and m.id <> all(p_minne)),
    'ss_customer_identifiers', (select count(*) from public.ss_customer_identifiers i where i.customer_id = any(p_kunder)),
    'ss_chat_state',           (select count(*) from public.ss_chat_state s where s.customer_id = any(p_kunder)),
    'ss_channel_contacts',     (select count(*) from public.ss_channel_contacts k where k.customer_id = any(p_kunder)),
    'ss_conversations',        (select count(*) from samtal),
    'ss_messages',             (select count(*) from public.ss_messages m where m.conversation_id in (select id from samtal)),
    -- Under prospekten.
    'outreach_threads',        (select count(*) from tradar),
    'outreach_messages',       (select count(*) from public.outreach_messages m where m.thread_id in (select id from tradar)),
    'send_queue',              (select count(*) from public.send_queue q where q.thread_id in (select id from tradar)),
    'ss_demolankar',           (select count(*) from demolankar),
    'ss_demolank_handelser',   (select count(*) from public.ss_demolank_handelser h where h.token in (select token from demolankar)),
    'prospect_sources',        (select count(*) from public.prospect_sources s where s.prospect_id = any(p_prospekt)),
    'lead_samtal',             (select count(*) from public.lead_samtal s where s.prospect_id = any(p_prospekt)),
    'lead_anteckningar',       (select count(*) from public.lead_anteckningar a where a.prospect_id = any(p_prospekt)),
    'lead_uppgifter',          (select count(*) from public.lead_uppgifter u where u.prospect_id = any(p_prospekt)),
    'prospect_status_logg',    (select count(*) from public.prospect_status_logg l where l.prospect_id = any(p_prospekt)),
    -- 151: konversationernas händelser och notiser (149).
    'lead_handelser',          (select count(*) from public.lead_handelser h where h.prospect_id = any(p_prospekt)),
    -- 184: mötena (179) med sina tider, och kalenderutskicken (182).
    'lead_moten',              (select count(*) from moten),
    'lead_mote_tider',         (select count(*) from public.lead_mote_tider t where t.mote_id in (select id from moten)),
    'kalender_utskick',        (select count(*) from public.kalender_utskick k where k.mote_id in (select id from moten)),
    -- Under kampanjutkasten.
    'email_events',            (select count(*) from public.email_events e where e.generated_email_id = any(p_genererade))
  )
$$;

revoke all on function public.gallring_kaskad(uuid[], uuid[], uuid[], uuid[], uuid[], uuid[]) from public;
