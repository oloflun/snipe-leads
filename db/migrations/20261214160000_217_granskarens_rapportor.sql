-- 217: granskarens vy är rapportörens vy (den autonoma supportagenten, resten av K2).
--
-- ## Varför
--
-- Granskaren öppnar kundens sida skrivskyddat med en biljett för ett ärende (migration 213)
-- och ska fotografera det kunden såg. Jämförelsen mellan databasen och appen kräver samma
-- rader som den som anmälde felet ser. Backenden ger därför granskarens läsningar
-- rapportörens roll och insyn, lästa ur ärendet och registret vid varje läsning, aldrig ur
-- något webbläsaren eller fångsten skickar (snajp-support/app/granskare/session.py:
-- rapportoren, app/api/deps.py). Ingenting här gör något av sig självt: brytaren
-- GRANSKARE_PA är av, och utan den utfärdas ingen biljett och godtas ingen session.
--
-- ## Vad som läggs till
--
-- granskarens_rapportor(ärende, kund): en rad för ärendets rapportör, eller ingen rad när
-- ärendet saknas. Kolumnerna är rapportörens id, om ärendet anmäldes under en
-- plattformsadmins kundbesök, rollen (profiles.role, null när rapportören inte står i
-- ärendets arbetsyta eller arbetsytan inte hör till kunden) och raden i medlemsinsyn
-- (har_insyn falskt utan rad). snajp_app läser profiles utan tenant-kontext (074) men har
-- ingen rätt på medlemsinsyn (196), och får ingen: funktionen lämnar bara ärendets
-- rapportör, aldrig en annan medlems rad, och bara utan tenant-kontext, som adminytans
-- läsningar av ärendena (156).
--
-- Bara läsning. Additiv och idempotent: kan köras om utan verkan.

create or replace function public.granskarens_rapportor(p_arende uuid, p_tenant uuid)
returns table (
  anvandare       uuid,
  besok_av_admin  boolean,
  roll            text,
  har_insyn       boolean,
  produkter       uuid[],
  bara_tilldelade boolean,
  far_kora_iris   boolean
)
language sql
stable
security definer
set search_path = public, pg_temp
as $$
  select a.rapportor_user_id,
         a.besok_av_admin,
         case when p.id is null then null else coalesce(p.role, '') end,
         i.id is not null,
         i.produkter,
         coalesce(i.bara_tilldelade, false),
         coalesce(i.far_kora_iris, false)
    from public.plattformsarenden a
    left join public.workspaces w
      on w.id = a.kund_workspace_id and w.ss_tenant_id = p_tenant
    left join public.profiles p
      on p.id = a.rapportor_user_id and p.workspace_id = w.id
    left join public.medlemsinsyn i
      on i.workspace_id = w.id and i.anvandare = p.id
   where a.id = p_arende
     and nullif(current_setting('app.tenant_id', true), '') is null
$$;

revoke all on function public.granskarens_rapportor(uuid, uuid) from public;
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'snajp_app') then
    grant execute on function public.granskarens_rapportor(uuid, uuid) to snajp_app;
  end if;
end $$;

comment on function public.granskarens_rapportor(uuid, uuid) is
  'Ärendets rapportör för granskarens omfång (217): id, kundbesök, roll och insyn i ärendets '
  'arbetsyta hos kunden. Bara utan tenant-kontext, och aldrig en annan medlems rad.';
