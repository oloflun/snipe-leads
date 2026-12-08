-- 209: en inkorg går att koppla ur fast mejl redan hämtats ur den (Anton 2026-12-08).
--
-- "Koppla ur" svarade HTTP 500: ss_emails.mailbox_id pekade på ss_mailboxes
-- utan regel för radering (004), så en inkorg som hämtat mejl gick aldrig att
-- ta bort ("violates foreign key constraint ss_emails_mailbox_id_fkey").
-- Urkopplingen lovar att redan hämtade mejl ligger kvar som ärenden, så
-- mejlen står kvar och bara pekaren till inkorgen nollas.
-- Kolumnen får redan vara tom. Idempotent.

do $$
begin
  if to_regclass('public.ss_emails') is null or to_regclass('public.ss_mailboxes') is null then
    return;
  end if;
  alter table public.ss_emails drop constraint if exists ss_emails_mailbox_id_fkey;
  alter table public.ss_emails
    add constraint ss_emails_mailbox_id_fkey
    foreign key (mailbox_id) references public.ss_mailboxes(id) on delete set null
    -- not valid: development speglar mejlen men aldrig inkorgarna (railway_synk.EJ_SPEGLAS),
    -- så där finns mejl vars inkorg saknas. Nya rader prövas, gamla rör vi inte.
    not valid;
end $$;
