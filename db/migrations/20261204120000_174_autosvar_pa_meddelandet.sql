-- 174: ett autosvar märks på meddelandet och räknas inte som ett svar (Anton 2026-12-04).
--
-- Antons ord: "Se även till att autosvar som dessa slutar klassas som riktiga
-- konversationer". Ett inkommet mejl satte trådens last_inbound_at innan det
-- klassats, så en helpdesks kvittens ("We have received your inquiry") gjorde
-- tråden till en konversation och stoppade uppföljningarna för gott.
--
-- Nu märks ett autosvar (app/leads/autosvar.py, eller modellens klass
-- 'autosvar') med autosvar = true, och trådens last_inbound_at räknas om ur de
-- inkomna meddelanden som inte är autosvar. Konversationslistan läser bara
-- riktiga svar. Äldre rader märks av scripts/markera_autosvar.py.
--
-- Additiv och idempotent: kolumnen har ett standardvärde, och den gamla koden
-- läser den inte.

alter table outreach_messages
  add column if not exists autosvar boolean not null default false;
