-- 178: ett inkommet svars Message-ID, så att Iris svar hamnar i samma tråd hos
-- mottagaren (planen docs/crm/plan-2026-12-04/PLAN-STORA-DELAR.md, del E
-- steg 1).
--
-- Leadsutskicken satte inga trådningsheaders: ett svar på prospektets mejl,
-- och senare mötets bekräftelse med kalenderfilen, landade som ett nytt mejl
-- hos mottagaren trots "Re:" i ämnet. Supportsvaren gör det redan
-- (email_pipeline/sender.py:_svarsheaders) med mejlets Message-ID ur inkorgen.
--
-- outreach_messages.rfc_message_id: mejlets Message-ID (<...@...>) på ett
-- inkommet svar som kom via inkorgen. Tom på utgående rader, på äldre svar och
-- på svar som registrerats för hand. Schemaläggaren sätter In-Reply-To och
-- References ur den när ett utgående mejl i tråden är ett svar.
--
-- Additiv och idempotent.

alter table outreach_messages
  add column if not exists rfc_message_id text;

alter table outreach_messages drop constraint if exists outreach_messages_rfc_message_id_form;
alter table outreach_messages add constraint outreach_messages_rfc_message_id_form
  check (rfc_message_id is null or (length(rfc_message_id) <= 998 and rfc_message_id like '<%@%>'));
