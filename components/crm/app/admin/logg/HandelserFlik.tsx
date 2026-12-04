"use client";

/**
 * Logg › Händelser (steg 5.16, AD-090, AD-091, AD-130, AD-131): notiscentret över alla
 * kunder och plattformen. De 300 senaste (backendens tak är 500), med nivåfiltret i
 * adressen. Samma källa och samma meddelande blir en rad, senaste först, med en
 * begriplig rubrik och råtexten bakom Tekniska detaljer. Adminens egna skrivningar och
 * kundbesöken står här (AD-130, AD-131), med källans namn och koden bredvid.
 *
 * Facit för beteendet: app/admin/handelser/page.tsx, components/admin/HandelseOversikt.tsx
 * och Handelselista.tsx, samma anrop (`GET /api/admin/events?level=&limit=300`).
 */

import NextLink from "next/link";
import { Bell, ChevronRight } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { Collapsible } from "@astryxdesign/core/Collapsible";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Grid } from "@astryxdesign/core/Grid";
import { Icon } from "@astryxdesign/core/Icon";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import { useDagEtikett, useSpann } from "@/components/crm/app/admin/logg/delar";
import { Ringdiagram, Veckograf, type Ringdel, type Veckoserie } from "@/components/crm/app/diagram";
import { Nyckeltalskort, Panelkort, Prick, type Ton } from "@/components/crm/app/kit";
import { Radskelett, useSvar, useTal } from "@/components/crm/app/oversiktdelar";
import { Felruta } from "@/components/crm/app/Sida";
import { NIVANAMN, kallnamn, tolkaHandelse } from "@/lib/admin/handelsetext";
import { ADMIN, a } from "@/lib/admin/sprak";
import { adminAnrop } from "@/lib/crm/adminanrop";
import { ADMINKALLOR, dagarBakat, grupperaHandelser, handelsefraga, handelserPerDag, rakna, sammanfattaHandelser, type Niva } from "@/lib/crm/adminlogg";
import type { EventRow } from "@/lib/data/admin";
import { useLocale, type Localized } from "@/lib/i18n";
import { adress } from "@/lib/crm/adress";

const NIVATON: Record<string, { badge: "red" | "yellow" | "neutral"; prick: Ton | "fara" | null }> = {
  error: { badge: "red", prick: "fara" },
  warning: { badge: "yellow", prick: "ockra" },
  info: { badge: "neutral", prick: null }
};

const DELFARG: { farg: string; ton: Ton | null }[] = [
  { farg: "oklch(var(--chart-blue))", ton: "bla" },
  { farg: "oklch(var(--chart-ochre))", ton: "ockra" },
  { farg: "oklch(var(--moss))", ton: "mossa" },
  { farg: "oklch(var(--seal))", ton: "sigill" },
  { farg: "oklch(var(--mineral))", ton: "mineral" }
];

/** Källans namn: adminens egna källor först, sedan dagens tolkning, annars null (koden står då ensam). */
function kallans(source: string): Localized | null {
  if (ADMINKALLOR[source]) return ADMINKALLOR[source];
  const k = kallnamn(source);
  return k.sv === source ? null : k;
}

export function HandelserFlik({ bas, niva, vag, allaNivaer }: Readonly<{ bas: string; niva: Niva | ""; vag: string; allaNivaer: () => void }>) {
  const { text, locale } = useLocale();
  const tal = useTal();
  const dag = useDagEtikett();
  const spann = useSpann();
  const svar = useSvar(() => adminAnrop<EventRow[]>(`/events${handelsefraga(niva)}`, "events"));
  const events = Array.isArray(svar.data) ? svar.data : null;

  if (svar.fel && !events) {
    return <Felruta fel={svar.fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={svar.igen} />} />;
  }

  const s = events ? sammanfattaHandelser(events) : null;
  const grupper = events ? grupperaHandelser(events) : [];
  const dagar = s ? dagarBakat(s.sista) : [];
  const perDag = events ? handelserPerDag(events, dagar) : [];
  const fonster = s && s.forsta ? text({ sv: `${tal(s.antal)} händelser, ${spann(s.forsta, s.sista)}`, en: `${tal(s.antal)} events, ${spann(s.forsta, s.sista)}` }) : undefined;
  const nivalank = (n: Niva) => (niva === n ? undefined : `${vag}?flik=handelser&niva=${n}`);
  const serier: Veckoserie[] =
    niva === "info"
      ? [{ nyckel: "info", namn: ADMIN.filterInfo, farg: "oklch(var(--chart-blue))", ton: "bla" }]
      : niva === "warning"
        ? [{ nyckel: "varningar", namn: ADMIN.filterVarningar, farg: "oklch(var(--chart-blue))", ton: "bla" }]
        : niva === "error"
          ? [{ nyckel: "fel", namn: ADMIN.filterFel, farg: "oklch(var(--chart-ochre))", ton: "ockra" }]
          : [
              { nyckel: "fel", namn: ADMIN.filterFel, farg: "oklch(var(--chart-ochre))", ton: "ockra" },
              { nyckel: "varningar", namn: ADMIN.filterVarningar, farg: "oklch(var(--chart-blue))", ton: "bla" }
            ];
  const delar = (lista: { nyckel: string; antal: number }[], namn: (k: string) => Localized): Ringdel[] =>
    lista.map((x, i) => {
      const f = x.nyckel === "ovriga" ? { farg: "oklch(var(--ink) / 0.3)", ton: null } : DELFARG[i % DELFARG.length];
      return { nyckel: x.nyckel || "plattform", namn: x.nyckel === "ovriga" ? { sv: "Övriga", en: "Others" } : namn(x.nyckel), antal: x.antal, farg: f.farg, ton: f.ton };
    });

  return (
    <>
      <Grid columns={{ minWidth: 420, max: 2, repeat: "fit" }} gap={4}>
        <Grid columns={{ minWidth: 190, max: 2, repeat: "fit" }} gap={4}>
          <Nyckeltalskort
            etikett={a("filterFel", locale)}
            varde={s ? s.fel : null}
            rad={fonster}
            framhavd={(s?.fel ?? 0) > 0}
            href={nivalank("error")}
            label={text({ sv: `Fel: ${s?.fel ?? 0}. Visa bara felen.`, en: `Errors: ${s?.fel ?? 0}. Show only the errors.` })}
          />
          <Nyckeltalskort etikett={a("filterVarningar", locale)} varde={s ? s.varningar : null} rad={fonster} href={nivalank("warning")} label={text({ sv: "Visa bara varningarna", en: "Show only the warnings" })} />
        </Grid>
        <Grid columns={{ minWidth: 190, max: 2, repeat: "fit" }} gap={4}>
          <Nyckeltalskort etikett={a("filterInfo", locale)} varde={s ? s.info : null} rad={fonster} href={nivalank("info")} label={text({ sv: "Visa bara info", en: "Show only info" })} />
          <Nyckeltalskort
            etikett={text({ sv: "Unika problem", en: "Distinct problems" })}
            varde={s ? s.unika : null}
            rad={
              s?.vanligast
                ? text({
                    sv: `Vanligast: ${tolkaHandelse(s.vanligast.senaste.message).rubrik.sv} (${tal(s.vanligast.antal)})`,
                    en: `Most common: ${tolkaHandelse(s.vanligast.senaste.message).rubrik.en} (${tal(s.vanligast.antal)})`
                  })
                : text({ sv: "Grupperade på källa och orsak", en: "Grouped by source and cause" })
            }
          />
        </Grid>
      </Grid>

      {events && events.length === 0 ? null : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <Panelkort id="handelser-perdag" titel={text({ sv: "Händelser per dag", en: "Events per day" })} fot={text({ sv: `De ${dagar.length || 14} dagarna fram till den senaste händelsen.`, en: `The ${dagar.length || 14} days up to the latest event.` })}>
            {!events ? (
              <Skeleton width="100%" height={220} radius={3} />
            ) : (
              <Veckograf veckor={perDag.map((d) => ({ week: dag(d.dag), fel: d.fel, varningar: d.varningar, info: d.info }))} serier={serier} etikett={{ sv: "Händelser per dag", en: "Events per day" }} />
            )}
          </Panelkort>
          <Panelkort id="handelser-fordelning" titel={text({ sv: "Varifrån de kommer", en: "Where they come from" })}>
            {!events ? (
              <Skeleton width="100%" height={220} radius={3} />
            ) : (
              <div className="flex flex-col gap-6">
                <Ringdiagram
                  delar={delar(rakna(events, (e) => e.source, 5), (k) => kallans(k) ?? { sv: k, en: k })}
                  enhet={{ sv: "händelser", en: "events" }}
                  enhetEtt={{ sv: "händelse", en: "event" }}
                  etikett={{ sv: "Per källa", en: "Per source" }}
                  storlek={150}
                />
                <Ringdiagram
                  delar={delar(rakna(events, (e) => e.tenant_slug ?? "", 5), (k) => (k ? { sv: k, en: k } : { sv: "Plattformsnivå", en: "Platform level" }))}
                  enhet={{ sv: "händelser", en: "events" }}
                  enhetEtt={{ sv: "händelse", en: "event" }}
                  etikett={{ sv: "Per kund", en: "Per customer" }}
                  storlek={150}
                  utanMitt
                />
              </div>
            )}
          </Panelkort>
        </div>
      )}

      <Panelkort
        id="handelser-lista"
        titel={a("handelser", locale)}
        hoger={events ? <Badge variant="neutral" label={<span className="tabular-nums">{tal(grupper.length)}</span>} /> : null}
        fot={text({
          sv: "Samma källa och samma meddelande står på en rad, senaste först. Adminens ändringar och kundbesöken loggas här.",
          en: "The same source and message share a row, latest first. Admin changes and customer visits are logged here."
        })}
      >
        {!events ? (
          <Radskelett antal={5} />
        ) : grupper.length === 0 ? (
          <EmptyState
            isCompact
            icon={<Icon icon={Bell} size="lg" color="secondary" />}
            title={niva ? text({ sv: "Inga händelser för filtret.", en: "No events for the filter." }) : text({ sv: "Inga händelser.", en: "No events." })}
            actions={niva ? <Button size="sm" label={text({ sv: "Alla nivåer", en: "All levels" })} onClick={allaNivaer} /> : undefined}
          />
        ) : (
          <ul className="flex flex-col">
            {grupper.map(({ nyckel, antal, senaste, forsta }) => {
              const tolkning = tolkaHandelse(senaste.message);
              const namn = kallans(senaste.source);
              const ton = NIVATON[senaste.level] ?? NIVATON.info;
              const rubrik = text(tolkning.rubrik);
              const teknisk = tolkning.teknisk.trim();
              return (
                <li key={nyckel} className="flex items-start gap-3 border-t border-ink/[0.08] py-3.5 first:border-t-0 first:pt-1">
                  <span className="mt-1.5">
                    <Prick ton={ton.prick} />
                  </span>
                  <div className="flex min-w-0 flex-1 flex-col gap-1">
                    <div className="flex min-w-0 flex-wrap items-start justify-between gap-x-4 gap-y-1">
                      <h3 className="min-w-0 break-words text-[0.9375rem] font-semibold text-ink">{rubrik}</h3>
                      <span className="flex shrink-0 items-center gap-2">
                        {antal > 1 ? <span className="text-[0.8125rem] tabular-nums text-ink-muted">{text({ sv: `${tal(antal)} gånger`, en: `${tal(antal)} times` })}</span> : null}
                        <Badge variant={ton.badge} label={text(NIVANAMN[senaste.level] ?? { sv: senaste.level, en: senaste.level })} />
                      </span>
                    </div>
                    {tolkning.forklaring ? <p className="max-w-[78ch] text-[0.875rem] leading-relaxed text-ink2">{text(tolkning.forklaring)}</p> : null}
                    <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[0.8125rem] text-ink-muted">
                      {namn ? <span>{text(namn)}</span> : null}
                      <code className="crm-kod">{senaste.source}</code>
                      <span aria-hidden>·</span>
                      <span>{senaste.tenant_slug ?? a("plattformsniva", locale)}</span>
                      <span aria-hidden>·</span>
                      <span>
                        {text({ sv: "Senast ", en: "Last " })}
                        <Timestamp value={senaste.created_at} format="date_time" size="sm" />
                      </span>
                      {antal > 1 && forsta.created_at !== senaste.created_at ? (
                        <>
                          <span aria-hidden>·</span>
                          <span>
                            {text({ sv: "första ", en: "first " })}
                            <Timestamp value={forsta.created_at} format="date_time" size="sm" />
                          </span>
                        </>
                      ) : null}
                      {senaste.run_id ? (
                        <>
                          <span aria-hidden>·</span>
                          <NextLink href={adress(bas, `admin/logg/${encodeURIComponent(senaste.run_id)}`)} className="crm-tidslinje-lank inline-flex items-center gap-0.5 font-semibold text-ink2">
                            {text({ sv: "Till körningen", en: "To the run" })}
                            <Icon icon={ChevronRight} size="xsm" color="inherit" />
                          </NextLink>
                        </>
                      ) : null}
                    </p>
                    {/* Råtexten göms, kastas inte. Bara när den säger mer än rubriken. */}
                    {teknisk && teknisk !== rubrik.trim() ? (
                      <Collapsible defaultIsOpen={false} chevronPosition="start" trigger={<span className="text-[0.8125rem] font-semibold text-ink-muted">{a("tekniskaDetaljer", locale)}</span>}>
                        <pre className="mt-1 max-h-64 overflow-auto whitespace-pre-wrap break-words rounded-[10px] bg-ink/[0.04] p-3 font-mono text-[0.8125rem] leading-[1.55] text-ink-muted">{tolkning.teknisk}</pre>
                      </Collapsible>
                    ) : null}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </Panelkort>
    </>
  );
}
