-- 160: tråden minns att dess uppföljning stoppades.
--
-- Anton 2026-11-29: "Kontrollera varför det dragits 1500, nästan hälften av
-- krediten på mindre än en vecka". Bevakningen (app/leads/scheduler.py,
-- run_godkand_sandare) sveper uppföljningarna var tionde minut. En uppföljning
-- som faktagrinden stoppar köas inte, så tråden stod kvar som förfallen och
-- skrevs om från början i nästa svep, med upp till sju modellanrop per tråd,
-- dygnet runt. Det drog omkring 50 M inputtokens per dygn i main.
--
-- Kolumnerna låter svepet vänta ett dygn efter ett stopp och ge upp efter tre
-- stopp på samma steg (app/leads/follow_up_generator.py). Additiv och
-- idempotent: koden läser kolumnerna med .get(), så schemat får ligga före.

alter table public.outreach_threads add column if not exists uppfoljning_stopp_sekvens int;
alter table public.outreach_threads add column if not exists uppfoljning_stopp_antal int not null default 0;
alter table public.outreach_threads add column if not exists uppfoljning_stoppad_at timestamptz;
