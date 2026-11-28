"use client";

import { useEffect, useMemo, useState } from "react";
import NextLink from "next/link";
import { CalendarClock, CalendarX2, ListTodo, Plus, RefreshCw } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Grid } from "@astryxdesign/core/Grid";
import { Icon } from "@astryxdesign/core/Icon";
import { ProgressBar } from "@astryxdesign/core/ProgressBar";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import { Ringdiagram, Veckograf, type Ringdel } from "@/components/crm/app/diagram";
import { Nyckeltalskort, Objektikon, Panelkort, Prick, type Ton } from "@/components/crm/app/kit";
import { Kortfel, Kortlank, Kortrad, Radskelett, useSvar, useTal } from "@/components/crm/app/oversiktdelar";
import { Felruta, Sida } from "@/components/crm/app/Sida";
import { avslutar, klara, pagar, useAktuell, useSynklage } from "@/components/crm/app/synklage";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { SYSTEMNAMN, crmAnrop, dagtext, idagLokalt, type Anslutning, type Bolag, type Korning, type Oversikt, type Person, type Sida as Svarssida } from "@/lib/crm/api";
import type { Affar } from "@/lib/crm/affar";
// Samma räkning som Synk-vyns kolumn Att rätta (felkoder.ts: attRatta).
import { KORNINGSFEL, attRatta, kodtext } from "@/lib/crm/felkoder";
import { irisAnrop } from "@/lib/crm/iris/anrop";
import { lage as korningslage, LAGE, utfallText, type KorningsRad } from "@/lib/crm/iris/korning";
import { lokalDag, type Uppgift } from "@/lib/crm/uppgift";
import { useLocale, type Localized } from "@/lib/i18n";

/**
 * Ringens sektorer: översiktens svenska nycklar, i kontraktets relationsfärger.
 * Partner och leverantör är båda blå i tabellen; i ringen ligger de bredvid
 * varandra och skiljs därför med två steg av samma blå.
 */
const RING: { nyckel: string; namn: Localized; farg: string; ton: Ton | null }[] = [
  { nyckel: "kund", namn: { sv: "Kund", en: "Customer" }, farg: "oklch(var(--moss))", ton: "mossa" },
  { nyckel: "prospekt", namn: { sv: "Prospekt", en: "Prospect" }, farg: "oklch(var(--ochre))", ton: "ockra" },
  { nyckel: "tidigare_kund", namn: { sv: "Tidigare kund", en: "Former customer" }, farg: "oklch(var(--mineral))", ton: "mineral" },
  { nyckel: "partner", namn: { sv: "Partner", en: "Partner" }, farg: "oklch(var(--chart-blue))", ton: "bla" },
  { nyckel: "leverantor", namn: { sv: "Leverantör", en: "Supplier" }, farg: "oklch(var(--chart-ramp-3))", ton: "bla" },
  { nyckel: "ovrigt", namn: { sv: "Övrigt", en: "Other" }, farg: "oklch(var(--ink) / 0.3)", ton: null }
];

/** Så långt fram Väntar på dig ser: en vecka, och allt som redan passerat. */
const FRAMAT_DAGAR = 7;

type Crmdata = { oversikt: Oversikt; anslutningar: Record<string, Anslutning> };
type Irisuppgift = { id: string; prospect_id: string; titel: string; forfaller: string | null; klar: boolean };
type Konversationer = { sammanfattning: { nya_svar: number; utkast_vantar: number; moten: number; aterkom_idag: number } };
type Vecka = { week: string; new_leads?: number; replies?: number };
type Supportsvar = {
  period_dygn: number;
  veckor: { week: string; inkomna: number; besvarade: number }[];
  nu: { inkomna: number; auto: number; godkant: number; vantar: number };
  forra: { inkomna: number; auto: number; godkant: number };
  vantande: { antal: number; aldsta: string | null };
};

/** En rad i Väntar på dig: en uppgift ur CRM:et eller hos Iris. */
type Vantar = { nyckel: string; titel: string; dag: string | null; under: string | null; href: string; slag: "crm" | "iris" };

/**
 * Den totala översikten (Antons punkt 8, 2026-11-28): det viktigaste ur varje
 * del arbetsytan har, på en sida. En rad nyckeltal, där varje tal länkar dit
 * det kommer ifrån; vad som väntar på den som tittar; och ett kort per del
 * (Leads, Support, Kunder) med en länk till delens egen översikt.
 *
 * Leads och Support syns bara med produkten. Varje källa hämtas för sig: en som
 * faller tömmer bara sitt eget kort.
 */
export function OversiktVy({ bas = "/crm" }: Readonly<{ bas?: string }>) {
  const { text, locale } = useLocale();
  const tal = useTal();
  const { products } = useDashboard();
  const harLeads = products.includes("leads");
  const harSupport = products.includes("support");
  const idag = idagLokalt();

  const crm = useSvar<Crmdata>(async () => {
    const [oversikt, anslutningar] = await Promise.all([crmAnrop<Oversikt>("/oversikt"), crmAnrop<{ data: Anslutning[] }>("/v1/connections")]);
    return { oversikt, anslutningar: Object.fromEntries(anslutningar.data.map((a) => [a.id, a])) };
  });
  const uppgifter = useSvar<Uppgift[]>(async () => {
    const q = (status: string) => new URLSearchParams({ limit: "100", status, sort: "due" });
    const [att, pagaende] = await Promise.all([
      crmAnrop<Svarssida<Uppgift>>(`/v1/tasks?${q("todo")}`),
      crmAnrop<Svarssida<Uppgift>>(`/v1/tasks?${q("in_progress")}`).catch(() => ({ data: [] as Uppgift[], next_cursor: null }))
    ]);
    return [...att.data, ...pagaende.data];
  });
  const irisuppgifter = useSvar<Irisuppgift[]>(harLeads ? async () => (await irisAnrop<{ uppgifter: Irisuppgift[] }>("/leads/uppgifter?oppna=1")).uppgifter : null);
  const konversationer = useSvar<Konversationer>(harLeads ? () => irisAnrop<Konversationer>("/leads/konversationer") : null);
  const ko = useSvar<number>(harLeads ? async () => ((await irisAnrop<{ items?: unknown[] }>("/leads/queue")).items ?? []).length : null);
  const veckor = useSvar<Vecka[]>(harLeads ? async () => (await irisAnrop<{ weeks: Vecka[] }>("/analytics/weekly?weeks=8")).weeks : null);
  const senasteKorning = useSvar<KorningsRad | null>(harLeads ? async () => (await irisAnrop<{ korningar?: KorningsRad[] }>("/leads/korningar?limit=1")).korningar?.[0] ?? null : null);
  const support = useSvar<Supportsvar>(harSupport ? () => irisAnrop<Supportsvar>("/support/oversikt") : null);

  // Synkens körningar delas med skalet (pricken på Data) och Synk.
  const { publicera } = useSynklage();
  useEffect(() => {
    if (crm.data) publicera(crm.data.oversikt.korningar);
  }, [crm.data, publicera]);
  const korningar = useAktuell(crm.data?.oversikt.korningar ?? null);

  const o = crm.data?.oversikt;
  const alla = o?.bolag.alla ?? 0;
  const kunder = o?.bolag.kund ?? 0;

  // Att rätta: poster som inte kom in i den senaste avslutade körningen per anslutning.
  const { rattas, rattaKorning } = useMemo(() => {
    if (!korningar) return { rattas: null, rattaKorning: null };
    const sedda = new Set<string>();
    let summa = 0;
    let forsta: Korning | null = null;
    for (const k of korningar) {
      if (k.status !== "completed") continue;
      const nyckel = k.connection_id ?? "";
      if (sedda.has(nyckel)) continue;
      sedda.add(nyckel);
      summa += attRatta(k);
      if (!forsta && attRatta(k) > 0) forsta = k;
    }
    return { rattas: summa, rattaKorning: forsta };
  }, [korningar]);

  // Uppgifterna: i dag och försenade räknas, och Väntar på dig visar den närmaste veckan.
  const gransen = lokalDag(new Date(Date.now() + FRAMAT_DAGAR * 864e5).toISOString());
  const crmUppgifter = uppgifter.data ?? [];
  const forsenade = crmUppgifter.filter((u) => u.due_at && lokalDag(u.due_at) < idag).length + (irisuppgifter.data ?? []).filter((u) => u.forfaller && u.forfaller < idag).length;
  const iDag = crmUppgifter.filter((u) => u.due_at && lokalDag(u.due_at) === idag).length + (irisuppgifter.data ?? []).filter((u) => u.forfaller === idag).length;

  const vantar = useMemo<Vantar[]>(() => {
    const rader: Vantar[] = [
      ...crmUppgifter
        .filter((u) => u.due_at && lokalDag(u.due_at) <= gransen)
        .map((u) => ({
          nyckel: `c:${u.id}`,
          titel: u.title ?? text({ sv: "Utan titel", en: "Untitled" }),
          dag: u.due_at ? lokalDag(u.due_at) : null,
          under: null,
          href: `${bas}/uppgifter?uppgift=${encodeURIComponent(u.id)}`,
          slag: "crm" as const
        })),
      ...(irisuppgifter.data ?? [])
        .filter((u) => u.forfaller && u.forfaller <= gransen)
        .map((u) => ({
          nyckel: `i:${u.id}`,
          titel: u.titel,
          dag: u.forfaller,
          under: null,
          href: `${bas}/iris/leads?lead=${encodeURIComponent(u.prospect_id)}`,
          slag: "iris" as const
        }))
    ];
    return rader.sort((a, b) => (a.dag ?? "9999").localeCompare(b.dag ?? "9999")).slice(0, 6);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [uppgifter.data, irisuppgifter.data, gransen, bas, text]);
  const vantarNamn = useVantarNamn(vantar, crmUppgifter, irisuppgifter.data ?? []);

  const anslutningsnamn = (k: Korning) => {
    const a = k.connection_id ? crm.data?.anslutningar[k.connection_id] : undefined;
    return a ? (SYSTEMNAMN[a.system] ?? a.name) : text({ sv: "Okänd anslutning", en: "Unknown connection" });
  };

  if (crm.fel && !crm.data && !harLeads && !harSupport) {
    return (
      <Sida objekt="oversikt" rubrik={text({ sv: "Översikt", en: "Overview" })} utfyllnad="sida">
        <Felruta fel={crm.fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={crm.igen} />} />
      </Sida>
    );
  }

  // ---- Nyckeltalen: ett per del, och den mest brådskande rutan framhävd --------
  const nyaSvar = konversationer.data?.sammanfattning.nya_svar ?? null;
  const framhavd = forsenade > 0 ? "uppgifter" : (nyaSvar ?? 0) > 0 ? "leads" : (rattas ?? 0) > 0 ? "ratta" : null;
  const kort: React.ReactNode[] = [
    <Nyckeltalskort
      key="kunder"
      etikett={text({ sv: "Kunder", en: "Customers" })}
      varde={o ? kunder : null}
      rad={alla > 0 ? text({ sv: `av ${tal(alla)} bolag i registret`, en: `of ${tal(alla)} companies in the register` }) : text({ sv: "inga bolag än", en: "no companies yet" })}
      href={`${bas}/bolag`}
      label={text({ sv: `Kunder: ${kunder}. Öppna Bolag.`, en: `Customers: ${kunder}. Open Companies.` })}
    />
  ];
  if (harLeads) {
    kort.push(
      <Nyckeltalskort
        key="leads"
        framhavd={framhavd === "leads"}
        etikett={text({ sv: "Svar från leads", en: "Replies from leads" })}
        varde={nyaSvar}
        rad={ko.data != null ? text({ sv: `${tal(ko.data)} utkast att granska`, en: `${tal(ko.data)} drafts to review` }) : undefined}
        href={`${bas}/iris`}
        label={text({ sv: `Nya svar från leads: ${nyaSvar ?? 0}. Öppna Leads-översikten.`, en: `New replies from leads: ${nyaSvar ?? 0}. Open the Leads overview.` })}
      />
    );
  }
  if (harSupport) {
    const s = support.data;
    kort.push(
      <Nyckeltalskort
        key="support"
        etikett={text({ sv: "Ärenden som väntar", en: "Cases waiting" })}
        varde={s ? s.vantande.antal : null}
        rad={s ? text({ sv: `${tal(s.nu.inkomna)} inkomna senaste ${s.period_dygn} dygnen`, en: `${tal(s.nu.inkomna)} received in the last ${s.period_dygn} days` }) : undefined}
        href={`${bas}/kundtjanst`}
        label={text({ sv: `Ärenden som väntar: ${s?.vantande.antal ?? 0}. Öppna Support-översikten.`, en: `Cases waiting: ${s?.vantande.antal ?? 0}. Open the Support overview.` })}
      />
    );
  }
  kort.push(
    <Nyckeltalskort
      key="uppgifter"
      framhavd={framhavd === "uppgifter"}
      etikett={text({ sv: "Uppgifter i dag", en: "Tasks today" })}
      varde={uppgifter.data ? iDag + forsenade : null}
      rad={forsenade > 0 ? text({ sv: `varav ${tal(forsenade)} försenade`, en: `of which ${tal(forsenade)} overdue` }) : text({ sv: "inget är försenat", en: "nothing is overdue" })}
      href={`${bas}/uppgifter`}
      label={text({ sv: `Uppgifter i dag: ${iDag + forsenade}. Öppna Uppgifter.`, en: `Tasks today: ${iDag + forsenade}. Open Tasks.` })}
    />
  );
  // Fyra i raden: utan en produkt fyller synkens Att rätta och sedan personerna platsen.
  if (kort.length < 4) {
    kort.splice(
      kort.length - 1,
      0,
      <Nyckeltalskort
        key="ratta"
        framhavd={framhavd === "ratta"}
        etikett={text({ sv: "Att rätta", en: "To fix" })}
        varde={rattas}
        rad={rattas === 0 ? text({ sv: "allt kom in i senaste synken", en: "everything came in on the last sync" }) : text({ sv: "poster som inte kom in i synken", en: "records the sync could not import" })}
        href={rattaKorning ? `${bas}/synk?korning=${encodeURIComponent(rattaKorning.id)}` : `${bas}/synk`}
        label={text({ sv: `Att rätta: ${rattas ?? 0}. Öppna Synk.`, en: `To fix: ${rattas ?? 0}. Open Sync.` })}
      />
    );
  }
  if (kort.length < 4) {
    kort.splice(
      1,
      0,
      <Nyckeltalskort
        key="personer"
        etikett={text({ sv: "Personer", en: "People" })}
        varde={o ? o.personer : null}
        rad={text({ sv: "kontaktpersoner hos bolagen", en: "contacts at the companies" })}
        href={`${bas}/personer`}
        label={text({ sv: `Personer: ${o?.personer ?? 0}. Öppna Personer.`, en: `People: ${o?.personer ?? 0}. Open People.` })}
      />
    );
  }

  // ---- Korten: Väntar på dig, och ett per del --------------------------------
  const paneler: React.ReactNode[] = [];
  paneler.push(
    <Panelkort key="vantar" id="crm-vantar" titel={text({ sv: "Väntar på dig", en: "Waiting for you" })} hoger={<Kortlank label={text({ sv: "Alla uppgifter", en: "All tasks" })} href={`${bas}/uppgifter`} />}>
      {uppgifter.fel && !uppgifter.data ? (
        <Kortfel igen={uppgifter.igen} />
      ) : !uppgifter.data || (harLeads && irisuppgifter.laddar && !irisuppgifter.data) ? (
        <Radskelett />
      ) : vantar.length === 0 ? (
        <EmptyState
          isCompact
          icon={<Icon icon={ListTodo} size="lg" color="secondary" />}
          title={text({ sv: "Inget förfaller den närmaste veckan", en: "Nothing is due in the coming week" })}
          description={text({ sv: "Uppgifter med en dag hamnar här när dagen närmar sig.", en: "Tasks with a date show up here as the date draws near." })}
        />
      ) : (
        <ul className="-mx-2 flex flex-col">
          {vantar.map((v) => (
            <Kortrad
              key={v.nyckel}
              href={v.href}
              rubrik={v.titel}
              under={vantarNamn[v.nyckel] ?? (v.slag === "iris" ? text({ sv: "Lead hos Iris", en: "Lead at Iris" }) : undefined)}
              start={<Objektikon objekt={v.slag === "iris" ? "leads" : "uppgifter"} storlek={24} />}
              slut={<Dag dag={v.dag} idag={idag} sprak={locale} />}
            />
          ))}
        </ul>
      )}
    </Panelkort>
  );

  if (harLeads) {
    const k = senasteKorning.data;
    const kl = k ? korningslage(k) : null;
    paneler.push(
      <Panelkort key="leads" id="crm-leads" titel={text({ sv: "Leads", en: "Leads" })} hoger={<Kortlank label={text({ sv: "Leads-översikt", en: "Leads overview" })} href={`${bas}/iris`} />}>
        <div className="flex flex-col gap-4">
          {veckor.fel && !veckor.data ? (
            <Kortfel igen={veckor.igen} />
          ) : veckor.data ? (
            <Veckograf
              veckor={veckor.data}
              etikett={{ sv: "Nya leads och svar per vecka", en: "New leads and replies per week" }}
              serier={[
                { nyckel: "new_leads", namn: { sv: "Nya leads", en: "New leads" }, farg: "oklch(var(--ochre))", ton: "ockra" },
                { nyckel: "replies", namn: { sv: "Svar", en: "Replies" }, farg: "oklch(var(--chart-blue))", ton: "bla" }
              ]}
              hojd={180}
            />
          ) : (
            <Skeleton width="100%" height={200} radius={3} />
          )}
          {k && kl ? (
            <ul className="-mx-2 flex flex-col border-t border-ink/[0.07] pt-2">
              <Kortrad
                href={`${bas}/iris/korningar/${encodeURIComponent(k.job_id)}`}
                rubrik={text({ sv: "Senaste körningen", en: "Latest run" })}
                under={utfallText(k, text)}
                ton={LAGE[kl].prick}
                pulserar={kl === "pagar"}
                tid={k.completed_at ?? k.created_at}
              />
            </ul>
          ) : null}
        </div>
      </Panelkort>
    );
  }

  if (harSupport) {
    const s = support.data;
    const besvaradeNu = s ? s.nu.auto + s.nu.godkant : 0;
    const andelNu = s && s.nu.inkomna > 0 ? Math.round((besvaradeNu / s.nu.inkomna) * 100) : null;
    const andelForra = s && s.forra.inkomna > 0 ? Math.round(((s.forra.auto + s.forra.godkant) / s.forra.inkomna) * 100) : null;
    paneler.push(
      <Panelkort
        key="support"
        id="crm-support"
        titel={text({ sv: "Support", en: "Support" })}
        hoger={<Kortlank label={text({ sv: "Support-översikt", en: "Support overview" })} href={`${bas}/kundtjanst`} />}
        fot={
          andelNu != null
            ? andelForra != null
              ? text({
                  sv: `Agenten besvarade ${andelNu} % av ärendena de senaste ${s?.period_dygn} dygnen, mot ${andelForra} % perioden innan.`,
                  en: `The agent answered ${andelNu}% of the cases in the last ${s?.period_dygn} days, against ${andelForra}% the period before.`
                })
              : text({ sv: `Agenten besvarade ${andelNu} % av ärendena de senaste ${s?.period_dygn} dygnen.`, en: `The agent answered ${andelNu}% of the cases in the last ${s?.period_dygn} days.` })
            : undefined
        }
      >
        {support.fel && !s ? (
          <Kortfel igen={support.igen} />
        ) : s ? (
          <Veckograf
            veckor={s.veckor.slice(-8)}
            etikett={{ sv: "Inkomna och besvarade ärenden per vecka", en: "Received and answered cases per week" }}
            serier={[
              { nyckel: "inkomna", namn: { sv: "Inkomna", en: "Received" }, farg: "oklch(var(--chart-blue))", ton: "bla" },
              { nyckel: "besvarade", namn: { sv: "Besvarade", en: "Answered" }, farg: "oklch(var(--moss))", ton: "mossa" }
            ]}
            hojd={180}
          />
        ) : (
          <Skeleton width="100%" height={200} radius={3} />
        )}
      </Panelkort>
    );
  }

  paneler.push(
    <Panelkort key="kunder" id="crm-kunder" titel={text({ sv: "Kunder", en: "Customers" })} hoger={<Kortlank label={text({ sv: "Öppna Bolag", en: "Open Companies" })} href={`${bas}/bolag`} />}>
      <div className="flex flex-col gap-4">
        {crm.fel && !o ? (
          <Kortfel igen={crm.igen} />
        ) : o ? (
          alla === 0 ? (
            <EmptyState
              isCompact
              icon={<Icon icon={RefreshCw} size="lg" color="secondary" />}
              title={text({ sv: "Inga bolag än", en: "No companies yet" })}
              description={text({ sv: "Koppla ert CRM eller ekonomisystem så kommer kundstocken in här.", en: "Connect your CRM or accounting system and the customer base comes in here." })}
              actions={<Button label={text({ sv: "Ny anslutning", en: "New connection" })} href={`${bas}/synk?ny=1`} />}
            />
          ) : (
            <Ringdiagram
              delar={RING.map<Ringdel>((r) => ({ ...r, antal: o.bolag[r.nyckel] ?? 0 }))}
              enhet={{ sv: "bolag", en: "companies" }}
              etikett={{ sv: "Bolag per relation", en: "Companies by relation" }}
              totalt={alla}
              storlek={180}
            />
          )
        ) : (
          <Skeleton width="100%" height={200} radius={3} />
        )}
        {korningar && korningar.length > 0 ? (
          <ul className="-mx-2 flex flex-col border-t border-ink/[0.07] pt-2">
            <Synkrad k={korningar[0]} namn={anslutningsnamn(korningar[0])} href={`${bas}/synk?korning=${encodeURIComponent(korningar[0].id)}`} />
          </ul>
        ) : null}
      </div>
    </Panelkort>
  );

  const udda = paneler.length % 2 === 1;

  return (
    <Sida
      objekt="oversikt"
      rubrik={text({ sv: "Översikt", en: "Overview" })}
      atgarder={<Button variant="primary" label={text({ sv: "Ny uppgift", en: "New task" })} icon={<Icon icon={Plus} size="sm" />} href={`${bas}/uppgifter?ny=1`} />}
      utfyllnad="sida"
    >
      <div className="flex flex-col gap-4 pt-2">
        {/* Fyra nyckeltal: 4 i bredd, 2 + 2 på mellanbredd, 1 på mobil, aldrig 3 + 1. */}
        <Grid columns={{ minWidth: 420, max: 2, repeat: "fit" }} gap={4}>
          <Grid columns={{ minWidth: 150, max: 2, repeat: "fit" }} gap={4}>
            {kort.slice(0, 2)}
          </Grid>
          <Grid columns={{ minWidth: 150, max: 2, repeat: "fit" }} gap={4}>
            {kort.slice(2, 4)}
          </Grid>
        </Grid>

        {/* Två kort i bredd. Är de udda till antalet tar Väntar på dig hela bredden. */}
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {paneler.map((p, i) => (
            <div key={i} className={udda && i === 0 ? "min-w-0 lg:col-span-2" : "min-w-0"}>
              {p}
            </div>
          ))}
        </div>
      </div>
    </Sida>
  );
}

/** Förfallodagen i Väntar på dig: passerad i varningsfärg med egen ikon, dagens dag halvfet. */
function Dag({ dag, idag, sprak }: Readonly<{ dag: string | null; idag: string; sprak: "sv" | "en" }>) {
  const { text } = useLocale();
  if (!dag) return null;
  const sen = dag < idag;
  return (
    <span className={`inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap text-[0.8125rem] tabular-nums ${sen ? "text-danger" : dag === idag ? "font-semibold text-ink" : "text-ink2"}`}>
      <Icon icon={sen ? CalendarX2 : CalendarClock} size="xsm" color="inherit" />
      {dag === idag ? text({ sv: "I dag", en: "Today" }) : dagtext(dag, sprak, true)}
      {sen ? <span className="sr-only">{text({ sv: ", har passerat", en: ", has passed" })}</span> : null}
    </span>
  );
}

/**
 * Namnen under raderna i Väntar på dig: bolaget, personen eller affären för en
 * CRM-uppgift, bolaget för en uppgift hos Iris. Bara de högst sex rader som visas.
 */
function useVantarNamn(rader: Vantar[], crm: Uppgift[], iris: Irisuppgift[]): Record<string, string> {
  const [namn, setNamn] = useState<Record<string, string>>({});
  const nycklar = rader.map((r) => r.nyckel).join(",");
  useEffect(() => {
    let levande = true;
    for (const r of rader) {
      if (namn[r.nyckel]) continue;
      const id = r.nyckel.slice(2);
      let uppslag: Promise<string | null>;
      if (r.slag === "iris") {
        const u = iris.find((x) => x.id === id);
        if (!u) continue;
        uppslag = irisAnrop<{ prospect?: { company_name?: string | null } }>(`/leads/prospects/${encodeURIComponent(u.prospect_id)}`).then((s) => s.prospect?.company_name ?? null);
      } else {
        const u = crm.find((x) => x.id === id);
        if (!u) continue;
        uppslag = u.company_id
          ? crmAnrop<Bolag>(`/v1/companies/${encodeURIComponent(u.company_id)}`).then((b) => b.name)
          : u.deal_id
            ? crmAnrop<Affar>(`/v1/deals/${encodeURIComponent(u.deal_id)}`).then((a) => a.name)
            : u.person_id
              ? crmAnrop<Person>(`/v1/people/${encodeURIComponent(u.person_id)}`).then((p) => [p.first_name, p.last_name].filter(Boolean).join(" ") || null)
              : Promise.resolve(null);
      }
      uppslag.then((n) => levande && n && setNamn((f) => ({ ...f, [r.nyckel]: n }))).catch(() => undefined);
    }
    return () => {
      levande = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nycklar]);
  return namn;
}

/** En körning: statusprick, anslutning, utfall i klartext, relativ tid. Pågående har förloppsstapel. */
function Synkrad({ k, namn, href }: Readonly<{ k: Korning; namn: string; href: string }>) {
  const { text } = useLocale();
  const tal = (n: number) => n.toLocaleString("sv-SE");
  const ratta = attRatta(k);
  const utfall =
    k.status === "failed"
      ? text(k.error ? kodtext(KORNINGSFEL, k.error) : { sv: "Körningen misslyckades.", en: "The run failed." })
      : k.status === "queued"
        ? text({ sv: "Väntar på att starta", en: "Waiting to start" })
        : avslutar(k)
          ? text({ sv: `Avslutar, ${tal(k.counts.total)} poster behandlade`, en: `Finishing, ${tal(k.counts.total)} records processed` })
          : k.status === "processing"
            ? text({ sv: `${tal(klara(k))} av ${tal(k.counts.total)} poster`, en: `${tal(klara(k))} of ${tal(k.counts.total)} records` })
            : ratta > 0
              ? text({ sv: `${k.counts.created} nya, ${k.counts.updated} ändrade, ${ratta} att rätta`, en: `${k.counts.created} new, ${k.counts.updated} changed, ${ratta} to fix` })
              : text({ sv: `${k.counts.created} nya, ${k.counts.updated} ändrade, inget att rätta`, en: `${k.counts.created} new, ${k.counts.updated} changed, nothing to fix` });
  const ton = k.status === "failed" ? ("fara" as const) : pagar(k) || ratta > 0 ? ("ockra" as const) : ("mossa" as const);
  const tid = k.completed_at ?? k.created_at;
  return (
    <li>
      <NextLink href={href} className="crm-synkrad flex min-h-11 flex-col justify-center gap-1.5 rounded-[10px] px-2 py-2 no-underline">
        <span className="flex items-center gap-3">
          <Prick ton={ton} pulserar={pagar(k)} />
          <span className="flex min-w-0 flex-1 flex-col">
            <span className="truncate text-[0.875rem] font-semibold text-ink">{text({ sv: `Senaste synken, ${namn}`, en: `Latest sync, ${namn}` })}</span>
            <span className="line-clamp-2 text-[0.8125rem] text-ink-muted" title={utfall}>
              {utfall}
            </span>
          </span>
          {tid ? (
            <span className="shrink-0 whitespace-nowrap text-right">
              <Timestamp value={tid} format="relative" isLive={pagar(k)} />
            </span>
          ) : null}
        </span>
        {k.status === "processing" ? (
          <span className="pl-5">
            <ProgressBar
              label={text({ sv: `Förloppet för ${namn}`, en: `Progress for ${namn}` })}
              isLabelHidden
              value={klara(k)}
              max={Math.max(k.counts.total, 1)}
              isIndeterminate={k.counts.total === 0 || avslutar(k)}
            />
          </span>
        ) : null}
      </NextLink>
    </li>
  );
}

