-- 173: den spårade länken till kundens egen webbplats, och pålitligare besök (Anton 2026-12-03).
--
-- Antons beställning: "Se även till så att mekanismen för demolänken i mailen
-- fungerar och matchar mottagaren för att pålitligt kunna se vem som besökt
-- sidan, lägg även till detta som tilläggsfunktion för kunderna att kunna
-- länka sin webbplats på samma sätt och se det precis som vi."
-- Beskrivningen av hela kedjan: docs/crm/SPARAD-LANK.md.
--
-- Fyra delar:
--
-- 1. Tillägget 'webblank' (lib/addons.ts, tests/test_tillagg_synk.py).
-- 2. ss_demolankar.slag: 'demo' (Snajps väg, /prova/<token>), 'webbplats'
--    (en direkt länk till kundens egen sajt med ?snajp_besok=<token>) eller 'prov'
--    (kundens provlänk för skriptet, utan tråd). En token per tråd OCH slag,
--    så att ett demobesök aldrig räknas som ett besök på kundens sajt eller
--    tvärtom. thread_id får vara null bara för 'prov'.
-- 3. ss_demolank_handelser.skanner gäller nu också besök: ett besök med en
--    skanners user agent (eller utan user agent) är ett e-postskydd, inte
--    mottagaren. Tvåminutersregeln från 116 gäller bara klick.
-- 4. Funktionerna: demolank_besok kräver ett klick på samma token inom tolv
--    timmar (länken går alltid genom /prova först), webblank_handelse tar
--    emot skriptets klick och besök från kundens sajt och prövar att sidans
--    origin är samma webbplats som tokenens mål och att kunden har tillägget,
--    lank_handelse väljer väg efter tokenens slag, och varje token har ett tak
--    på 50 händelser per dygn under ett transaktionslås per token.
--
-- Deploy: indexbytet i del 2 gör att den gamla koden (`on conflict
-- (tenant_id, thread_id)`) inte längre kan skapa en token. demolank.lagg_till
-- fångar felet och köar utkastet utan länk, så under fönstret mellan
-- migrationen och den nya koden blir enstaka utkast utan rad, aldrig fel.
--
-- Additiv och idempotent.

-- 1. Tillägget ------------------------------------------------------------

alter table public.workspaces
  drop constraint if exists workspaces_addons_check;

alter table public.workspaces
  add constraint workspaces_addons_check check (
    addons <@ array[
      'inbox',           -- kundens riktiga IMAP-inkorg kopplad
      'vision',          -- bildanalys av kundens bifogade foton
      'kb_autoingest',   -- kunskapsbasen synkas från kundens egen sajt
      'multilang',       -- engelsk agent vid sidan av den svenska
      'own_domain',      -- chatten på kundens egen domän
      'reports',         -- månatlig sammanställning
      'leadlists',       -- färdiga leadslistor (AP7, 2026-09-02)
      'crm',             -- Snajp CRM (2026-11-26), fritt under provperioden
      'webblank'         -- spårad länk till kundens egen webbplats (2026-12-03)
    ]::text[]
  );

-- 2. Länkens slag -----------------------------------------------------------

alter table public.ss_demolankar add column if not exists slag text not null default 'demo';

alter table public.ss_demolankar drop constraint if exists ss_demolankar_slag_check;
alter table public.ss_demolankar add constraint ss_demolankar_slag_check
  check (slag in ('demo', 'webbplats', 'prov'));

alter table public.ss_demolankar alter column thread_id drop not null;

alter table public.ss_demolankar drop constraint if exists ss_demolankar_trad_check;
alter table public.ss_demolankar add constraint ss_demolankar_trad_check
  check ((slag = 'prov') = (thread_id is null));

create unique index if not exists ss_demolankar_trad_slag_idx
  on public.ss_demolankar (tenant_id, thread_id, slag);
drop index if exists public.ss_demolankar_trad_idx;

-- Kundens provlänk: en per kund.
create unique index if not exists ss_demolankar_prov_idx
  on public.ss_demolankar (tenant_id) where slag = 'prov';

create index if not exists ss_demolank_handelser_tak_idx
  on public.ss_demolank_handelser (token, created_at);

comment on column public.ss_demolankar.slag is
  'demo: Snajps spårade demolänk (/prova/<token>). webbplats: direkt länk till kundens egen sajt '
  'med ?snajp_besok=<token> (tillägget webblank, public/besok.js). prov: kundens provlänk för skriptet.';

-- 3 och 4. Funktionerna -----------------------------------------------------
--
-- Varje funktion tar ett transaktionslås per token (pg_advisory_xact_lock på
-- en hash av token) innan den räknar: annars kunde två samtidiga anrop båda
-- passera taket eller dubblettspärren (granskningen 2026-12-03, fynd 10).

-- Klicket: som i 116, men bara för demolänkar (en webbplats- eller provtoken
-- leds aldrig vidare genom Snajps domän: fynd 4), och med taket. Mål-URL:en
-- returneras också när taket är nått: mottagaren ska alltid fram.
create or replace function public.demolank_klick(p_token text, p_ua text)
returns text
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  l record;
  v_ua text := left(coalesce(p_ua, ''), 300);
  v_skanner boolean;
begin
  select * into l from public.ss_demolankar where token = p_token and slag = 'demo';
  if not found then
    return null;
  end if;
  perform pg_advisory_xact_lock(hashtextextended(l.token, 173));

  if (select count(*) from public.ss_demolank_handelser h
       where h.token = l.token and h.created_at > now() - interval '1 day') >= 50 then
    return l.mal_url;
  end if;

  v_skanner := v_ua = ''
    or v_ua ~* '(bot|crawl|spider|preview|scan|safelinks|proofpoint|mimecast|barracuda|'
                'forcepoint|symantec|trend ?micro|sophos|fortinet|cisco|ironport|'
                'python|curl|wget|go-http|java/|okhttp|headless|phantom|httpclient|'
                'microsoft office|outlook-ios|googleimageproxy|yahoo! slurp)'
    or exists (
      select 1 from public.outreach_messages m
       where m.thread_id = l.thread_id and m.direction = 'outbound'
         and m.sent_at is not null and m.sent_at > now() - interval '2 minutes'
    );

  insert into public.ss_demolank_handelser (token, tenant_id, typ, skanner, user_agent)
  values (l.token, l.tenant_id, 'klick', v_skanner, nullif(v_ua, ''));

  return l.mal_url;
end;
$$;

-- Besöket på Snajps demo (components/demo/DemoBesok.tsx). Bara demolänkar,
-- bara efter ett klick på samma token inom tolv timmar. Skanner bara efter
-- user agent (tom är alltid skanner): tvåminutersregeln gäller inte besök,
-- för den som öppnar mejlet direkt och klickar är den mest intresserade, och
-- kravet på en betrodd interaktion utesluter redan de flesta skannrar. Ett
-- besök märkt skanner spärrar aldrig mottagarens eget (fynd 1 och 6).
create or replace function public.demolank_besok(p_token text, p_ua text)
returns boolean
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  l record;
  v_ua text := left(coalesce(p_ua, ''), 300);
  v_skanner boolean;
begin
  select * into l from public.ss_demolankar where token = p_token and slag = 'demo';
  if not found then
    return false;
  end if;
  perform pg_advisory_xact_lock(hashtextextended(l.token, 173));
  if not exists (
    select 1 from public.ss_demolank_handelser h
     where h.token = l.token and h.typ = 'klick' and h.created_at > now() - interval '12 hours'
  ) then
    return false;
  end if;
  -- Ett besök per token och halvtimme räcker: mätningen frågar om de
  -- besökt, och en loop i en webbläsare ska inte kunna fylla tabellen.
  if exists (
    select 1 from public.ss_demolank_handelser h
     where h.token = l.token and h.typ = 'besok' and not h.skanner
       and h.created_at > now() - interval '30 minutes'
  ) then
    return true;
  end if;
  if (select count(*) from public.ss_demolank_handelser h
       where h.token = l.token and h.created_at > now() - interval '1 day') >= 50 then
    return true;
  end if;

  v_skanner := v_ua = ''
    or v_ua ~* '(bot|crawl|spider|preview|scan|safelinks|proofpoint|mimecast|barracuda|'
                'forcepoint|symantec|trend ?micro|sophos|fortinet|cisco|ironport|'
                'python|curl|wget|go-http|java/|okhttp|headless|phantom|httpclient|'
                'microsoft office|outlook-ios|googleimageproxy|yahoo! slurp)';

  insert into public.ss_demolank_handelser (token, tenant_id, typ, skanner, user_agent)
  values (l.token, l.tenant_id, 'besok', v_skanner, nullif(v_ua, ''));
  return true;
end;
$$;

-- Den gamla signaturen (utan user agent) står kvar för koden som ännu
-- anropar den under deployen.
create or replace function public.demolank_besok(p_token text)
returns boolean
language sql
security definer
set search_path = public, pg_temp
as $$ select public.demolank_besok(p_token, null::text) $$;

-- Skriptet på kundens sajt (public/besok.js). Svarar med ett kort besked för
-- loggen och testerna; webben skickar det aldrig vidare (alltid 204).
create or replace function public.webblank_handelse(p_token text, p_typ text, p_origin text, p_ua text)
returns text
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  l record;
  v_ua text := left(coalesce(p_ua, ''), 300);
  v_mal text;
  v_fran text;
  v_skanner boolean;
begin
  if p_typ not in ('klick', 'besok') then
    return 'okand_typ';
  end if;
  select * into l from public.ss_demolankar where token = p_token and slag in ('webbplats', 'prov');
  if not found then
    return 'okand';
  end if;

  -- Utan tillägget sparas ingenting, också för länkar i redan skickade mejl (fynd 3).
  if not exists (
    select 1 from public.workspaces w
     where w.ss_tenant_id = l.tenant_id and 'webblank' = any(w.addons)
  ) then
    return 'utan_tillagg';
  end if;

  -- Samma webbplats: tokenens mål och sidans origin, utan www, och en
  -- underdomän åt endera hållet (acme.se och shop.acme.se). En token från en
  -- annan kund, en token som postas från en främmande sida, och ett anrop
  -- med Origin null (Referrer-Policy no-referrer) avvisas.
  v_mal := regexp_replace(lower(coalesce(substring(l.mal_url from '^[A-Za-z]+://([^/:?#]+)'), '')), '^www\.', '');
  v_fran := regexp_replace(lower(coalesce(substring(coalesce(p_origin, '') from '^[A-Za-z]+://([^/:?#]+)'), '')), '^www\.', '');
  if v_mal = '' or v_fran = '' or not (
    v_fran = v_mal or v_fran like '%.' || v_mal or v_mal like '%.' || v_fran
  ) then
    return 'fel_webbplats';
  end if;

  perform pg_advisory_xact_lock(hashtextextended(l.token, 173));

  if (select count(*) from public.ss_demolank_handelser h
       where h.token = l.token and h.created_at > now() - interval '1 day') >= 50 then
    return 'tak';
  end if;

  if p_typ = 'besok' then
    if not exists (
      select 1 from public.ss_demolank_handelser h
       where h.token = l.token and h.typ = 'klick' and h.created_at > now() - interval '12 hours'
    ) then
      return 'utan_klick';
    end if;
    if exists (
      select 1 from public.ss_demolank_handelser h
       where h.token = l.token and h.typ = 'besok' and not h.skanner
         and h.created_at > now() - interval '30 minutes'
    ) then
      return 'dubblett';
    end if;
  elsif exists (
    select 1 from public.ss_demolank_handelser h
     where h.token = l.token and h.typ = 'klick' and h.created_at > now() - interval '1 minute'
  ) then
    return 'dubblett';
  end if;

  -- Skanner efter user agent för båda; tvåminutersregeln bara för klick.
  v_skanner := v_ua = ''
    or v_ua ~* '(bot|crawl|spider|preview|scan|safelinks|proofpoint|mimecast|barracuda|'
                'forcepoint|symantec|trend ?micro|sophos|fortinet|cisco|ironport|'
                'python|curl|wget|go-http|java/|okhttp|headless|phantom|httpclient|'
                'microsoft office|outlook-ios|googleimageproxy|yahoo! slurp)'
    or (p_typ = 'klick' and l.thread_id is not null and exists (
      select 1 from public.outreach_messages m
       where m.thread_id = l.thread_id and m.direction = 'outbound'
         and m.sent_at is not null and m.sent_at > now() - interval '2 minutes'
    ));

  insert into public.ss_demolank_handelser (token, tenant_id, typ, skanner, user_agent)
  values (l.token, l.tenant_id, p_typ, v_skanner, nullif(v_ua, ''));
  return 'ok';
end;
$$;

-- POST /prova/<token> (app/prova/[token]/route.ts): slaget avgörs av tokenens
-- slag i databasen, inte av anroparens Origin (fynd 8). En demotoken tar bara
-- emot besök (klicket är GET); en webbplats- eller provtoken prövas mot sidans
-- origin i webblank_handelse.
create or replace function public.lank_handelse(p_token text, p_typ text, p_origin text, p_ua text)
returns text
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  v_slag text;
begin
  select slag into v_slag from public.ss_demolankar where token = p_token;
  if not found then
    return 'okand';
  end if;
  if v_slag = 'demo' then
    if p_typ <> 'besok' then
      return 'okand_typ';
    end if;
    return case when public.demolank_besok(p_token, p_ua) then 'ok' else 'avvisad' end;
  end if;
  return public.webblank_handelse(p_token, p_typ, p_origin, p_ua);
end;
$$;

revoke all on function public.demolank_klick(text, text) from public;
revoke all on function public.demolank_besok(text) from public;
revoke all on function public.demolank_besok(text, text) from public;
revoke all on function public.webblank_handelse(text, text, text, text) from public;
revoke all on function public.lank_handelse(text, text, text, text) from public;

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'snajp_web') then
    grant execute on function public.demolank_klick(text, text) to snajp_web;
    grant execute on function public.demolank_besok(text) to snajp_web;
    grant execute on function public.demolank_besok(text, text) to snajp_web;
    grant execute on function public.webblank_handelse(text, text, text, text) to snajp_web;
    grant execute on function public.lank_handelse(text, text, text, text) to snajp_web;
  end if;
  if exists (select 1 from pg_roles where rolname = 'snajp_app') then
    grant execute on function public.demolank_klick(text, text) to snajp_app;
    grant execute on function public.demolank_besok(text) to snajp_app;
    grant execute on function public.demolank_besok(text, text) to snajp_app;
    grant execute on function public.webblank_handelse(text, text, text, text) to snajp_app;
    grant execute on function public.lank_handelse(text, text, text, text) to snajp_app;
  end if;
end $$;
