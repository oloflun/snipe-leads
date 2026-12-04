"use client";

/**
 * Logg › Körningar (steg 5.16, AD-081 till AD-083): agenternas körningar över alla kunder.
 * En rad om fyra nyckeltal och kort två i bredd räknar på exakt de rader som hämtats
 * (de senaste 200, filtrerade som tabellen), och säger det: en logg har inget totalt,
 * bara ett fönster. Tabellen visar 50 rader och växlar till alla med `?alla=1`.
 *
 * Facit för beteendet: app/admin/korningar/page.tsx och components/admin/KorningsOversikt.tsx,
 * samma anrop (`GET /api/admin/runs?tenant_id=&agent_type=&limit=200&sammandrag=true`).
 */

import { useMemo } from "react";
import { Bot, Building2, Clock, Coins, Package, Route, Timer } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Grid } from "@astryxdesign/core/Grid";
import { Icon } from "@astryxdesign/core/Icon";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Table, pixel, proportional, type TableColumn } from "@astryxdesign/core/Table";
import { kostnadUsd } from "@/components/admin/AgentAnvandning";
import { Staplar, Tvaradstid, Typ, typnamn, useDagEtikett, useSpann } from "@/components/crm/app/admin/logg/delar";
import { Ringdiagram, Veckograf, type Ringdel } from "@/components/crm/app/diagram";
import { Kolumnrubrik, Nyckeltalskort, Panelkort, Tabellskelett, useSmal, type Ton } from "@/components/crm/app/kit";
import { Kortrad, useSvar, useTal } from "@/components/crm/app/oversiktdelar";
import { Felruta } from "@/components/crm/app/Sida";
import { ADMIN, a } from "@/lib/admin/sprak";
import { adminAnrop } from "@/lib/crm/adminanrop";
import {
  VISA_KORNINGAR,
  dagarBakat,
  korningarPerDag,
  korningsfraga,
  kundnamn,
  latenshinkar,
  rakna,
  sammanfattaKorningar,
  sekunder,
  tokens,
  tyngsta,
  utcTid
} from "@/lib/crm/adminlogg";
import type { RunRow } from "@/lib/data/admin";
import { useLocale, type Localized } from "@/lib/i18n";
import { adress } from "@/lib/crm/adress";

const DELFARG: { farg: string; ton: Ton | null }[] = [
  { farg: "oklch(var(--chart-blue))", ton: "bla" },
  { farg: "oklch(var(--chart-ochre))", ton: "ockra" },
  { farg: "oklch(var(--moss))", ton: "mossa" },
  { farg: "oklch(var(--seal))", ton: "sigill" },
  { farg: "oklch(var(--mineral))", ton: "mineral" }
];
const OVRIGA = { farg: "oklch(var(--ink) / 0.3)", ton: null };

const HINKFARG = ["oklch(var(--moss))", "oklch(var(--chart-blue))", "oklch(var(--seal))", "oklch(var(--chart-ochre))", "oklch(var(--danger))"];

type Rad = RunRow & Record<string, unknown>;

export function KorningarFlik({
  bas,
  agent,
  tenantId,
  alla,
  visaAlla,
  utanKund,
  allaAgenter
}: Readonly<{
  bas: string;
  agent: string;
  tenantId: string | null;
  alla: boolean;
  visaAlla: (pa: boolean) => void;
  utanKund: () => void;
  allaAgenter: () => void;
}>) {
  const { text, locale } = useLocale();
  const tal = useTal();
  const smal = useSmal();
  const dag = useDagEtikett();
  const spann = useSpann();
  const svar = useSvar(() => adminAnrop<RunRow[]>(`/runs${korningsfraga(tenantId, agent)}`, "runs"));
  const runs = useMemo(() => (Array.isArray(svar.data) ? svar.data : null), [svar.data]);
  const s = runs ? sammanfattaKorningar(runs) : null;
  const spar = (id: string) => adress(bas, `admin/logg/${encodeURIComponent(id)}`);
  const okand = a("okand", locale);
  const kund = (r: RunRow) => kundnamn(r) || okand;
  const usd = (n: number) => `$${n.toFixed(2)}`;

  if (svar.fel && !runs) {
    return <Felruta fel={svar.fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={svar.igen} />} />;
  }

  const visade = runs ? (alla ? runs : runs.slice(0, VISA_KORNINGAR)) : [];
  const dagar = s ? dagarBakat(s.sista) : [];
  const perDag = runs ? korningarPerDag(runs, dagar) : [];
  const fonster = s && s.forsta ? text({ sv: `De senaste i loggen, ${spann(s.forsta, s.sista)}`, en: `The latest in the log, ${spann(s.forsta, s.sista)}` }) : undefined;
  const delar = (lista: { nyckel: string; antal: number }[], namn: (k: string) => Localized): Ringdel[] =>
    lista.map((x, i) => {
      const f = x.nyckel === "ovriga" ? OVRIGA : DELFARG[i % DELFARG.length];
      return { nyckel: x.nyckel, namn: x.nyckel === "ovriga" ? { sv: "Övriga", en: "Others" } : namn(x.nyckel), antal: x.antal, farg: f.farg, ton: f.ton };
    });
  const filtrerad = Boolean(agent);
  const enKund = tenantId ? (runs?.[0] ? kund(runs[0]) : null) : null;

  const kolumner: TableColumn<Rad>[] = [
    {
      key: "tid",
      header: <Kolumnrubrik ikon={Clock}>{text({ sv: "Tid, UTC", en: "Time, UTC" })}</Kolumnrubrik>,
      width: pixel(124),
      renderCell: (r) => <Tvaradstid iso={r.created_at} />
    },
    {
      key: "kund",
      header: <Kolumnrubrik ikon={Building2}>{a("kolKund", locale)}</Kolumnrubrik>,
      width: proportional(1, { minWidth: 150 }),
      renderCell: (r) => <span className="line-clamp-2 whitespace-normal text-[0.875rem] font-semibold text-ink">{kund(r)}</span>
    },
    { key: "typ", header: <Kolumnrubrik ikon={Bot}>{a("kolTyp", locale)}</Kolumnrubrik>, width: pixel(170), renderCell: (r) => <Typ agentType={r.agent_type} /> },
    {
      key: "pack",
      header: <Kolumnrubrik ikon={Package}>{a("kolPack", locale)}</Kolumnrubrik>,
      width: pixel(260),
      renderCell: (r) => <code className="crm-kod whitespace-nowrap">{r.pack_version}</code>
    },
    { key: "tokens", align: "end", header: <Kolumnrubrik ikon={Coins}>{a("kolTokens", locale)}</Kolumnrubrik>, width: pixel(100), renderCell: (r) => <span className="text-[0.875rem] tabular-nums text-ink2">{tal(tokens(r))}</span> },
    { key: "latens", align: "end", header: <Kolumnrubrik ikon={Timer}>{a("kolLatens", locale)}</Kolumnrubrik>, width: pixel(100), renderCell: (r) => <span className="text-[0.875rem] tabular-nums text-ink2">{sekunder(r.latency_ms, locale)}</span> },
    {
      key: "spar",
      align: "end",
      header: <span className="sr-only">{a("kolSpar", locale)}</span>,
      width: pixel(124),
      renderCell: (r) => <Button size="sm" variant="ghost" icon={<Icon icon={Route} size="sm" />} label={a("kolSpar", locale)} href={spar(r.id)} />
    }
  ];

  return (
    <>
      <Grid columns={{ minWidth: 420, max: 2, repeat: "fit" }} gap={4}>
        <Grid columns={{ minWidth: 190, max: 2, repeat: "fit" }} gap={4}>
          <Nyckeltalskort etikett={a("kolKorningar", locale)} varde={s ? s.antal : null} rad={fonster} />
          <Nyckeltalskort
            etikett={a("kolTokens", locale)}
            varde={s ? s.tokensIn + s.tokensUt : null}
            rad={s ? text({ sv: `${tal(s.tokensIn)} in, ${tal(s.tokensUt)} ut`, en: `${tal(s.tokensIn)} in, ${tal(s.tokensUt)} out` }) : undefined}
          />
        </Grid>
        <Grid columns={{ minWidth: 190, max: 2, repeat: "fit" }} gap={4}>
          <Nyckeltalskort
            etikett={text({ sv: "Svarstid, median", en: "Latency, median" })}
            varde={s ? sekunder(s.median, locale) : null}
            rad={s && s.p90 != null ? text({ sv: `9 av 10 under ${sekunder(s.p90, "sv")}`, en: `9 in 10 under ${sekunder(s.p90, "en")}` }) : undefined}
          />
          <Nyckeltalskort etikett={a("aiKostnadUppskattad", locale)} varde={s ? usd(kostnadUsd(s.tokensIn, s.tokensUt)) : null} rad={text({ sv: "Listpris, inte en faktura", en: "List price, not an invoice" })} />
        </Grid>
      </Grid>

      {runs && runs.length === 0 ? null : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <Panelkort id="logg-perdag" titel={text({ sv: "Körningar per dag", en: "Runs per day" })} fot={text({ sv: `De ${dagar.length || 14} dagarna fram till den senaste körningen.`, en: `The ${dagar.length || 14} days up to the latest run.` })}>
            {!runs ? (
              <Skeleton width="100%" height={220} radius={3} />
            ) : (
              <Veckograf
                veckor={perDag.map((d) => ({ week: dag(d.dag), alla: d.alla, kundtjanst: d.kundtjanst, iris: d.iris }))}
                serier={
                  filtrerad
                    ? [{ nyckel: "alla", namn: typnamn(agent), farg: "oklch(var(--chart-blue))", ton: "bla" }]
                    : [
                        { nyckel: "kundtjanst", namn: ADMIN.railKundtjanst, farg: "oklch(var(--chart-blue))", ton: "bla" },
                        { nyckel: "iris", namn: ADMIN.railIris, farg: "oklch(var(--chart-ochre))", ton: "ockra" }
                      ]
                }
                etikett={{ sv: "Körningar per dag", en: "Runs per day" }}
              />
            )}
          </Panelkort>

          <Panelkort id="logg-fordelning" titel={text({ sv: "Fördelning", en: "Breakdown" })}>
            {!runs ? (
              <Skeleton width="100%" height={220} radius={3} />
            ) : (
              <div className="flex flex-col gap-6">
                <Ringdiagram delar={delar(rakna(runs, (r) => r.agent_type, 5), typnamn)} enhet={{ sv: "körningar", en: "runs" }} enhetEtt={{ sv: "körning", en: "run" }} etikett={{ sv: "Per agent", en: "Per agent" }} storlek={150} />
                <Ringdiagram
                  delar={delar(rakna(runs, (r) => kund(r), 5), (k) => ({ sv: k, en: k }))}
                  enhet={{ sv: "körningar", en: "runs" }}
                  enhetEtt={{ sv: "körning", en: "run" }}
                  etikett={{ sv: "Per kund", en: "Per customer" }}
                  storlek={150}
                  utanMitt
                />
              </div>
            )}
          </Panelkort>

          <Panelkort id="logg-latens" titel={text({ sv: "Svarstider", en: "Latency" })} fot={text({ sv: "Hur lång tid körningarna tog, från start till svar.", en: "How long the runs took, from start to answer." })}>
            {!runs || !s ? (
              <Skeleton width="100%" height={160} radius={3} />
            ) : s.medLatens === 0 ? (
              <EmptyState isCompact icon={<Icon icon={Timer} size="lg" color="secondary" />} title={text({ sv: "Inga svarstider loggade.", en: "No latency logged." })} />
            ) : (
              <Staplar
                farg="oklch(var(--chart-blue))"
                rader={latenshinkar(runs).map((h, i) => ({
                  id: h.id,
                  namn: text(h.namn),
                  varde: h.antal,
                  visning: h.antal === 1 ? text({ sv: "1 körning", en: "1 run" }) : text({ sv: `${tal(h.antal)} körningar`, en: `${tal(h.antal)} runs` }),
                  farg: HINKFARG[i]
                }))}
              />
            )}
          </Panelkort>

          <Panelkort id="logg-tyngsta" titel={text({ sv: "Tyngsta körningarna", en: "Heaviest runs" })} fot={text({ sv: "Flest tokens. Namnet öppnar spåret steg för steg.", en: "Most tokens. The name opens the step-by-step trace." })}>
            {!runs ? (
              <Skeleton width="100%" height={160} radius={3} />
            ) : (
              <Staplar
                farg="oklch(var(--chart-ochre))"
                rader={tyngsta(runs).map((r) => ({
                  id: r.id,
                  namn: kund(r),
                  varde: tokens(r),
                  visning: tal(tokens(r)),
                  under: `${text(typnamn(r.agent_type))} · ${utcTid(r.created_at)} · ${sekunder(r.latency_ms, locale)}`,
                  href: spar(r.id)
                }))}
              />
            )}
          </Panelkort>
        </div>
      )}

      <Panelkort
        id="logg-tabell"
        titel={a("korningarRubrik", locale)}
        hoger={runs ? <Badge variant="neutral" label={<span className="tabular-nums">{tal(runs.length)}</span>} /> : null}
        fot={
          runs && runs.length > 0 ? (
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-[0.8125rem] text-ink-muted">
                {tenantId
                  ? text({ sv: `Bara ${enKund ?? "en kund"}. Tiden är UTC.`, en: `Only ${enKund ?? "one customer"}. The time is UTC.` })
                  : text({ sv: `Visar ${tal(visade.length)} av ${tal(runs.length)}. Tiden är UTC.`, en: `Showing ${tal(visade.length)} of ${tal(runs.length)}. The time is UTC.` })}
              </span>
              <span className="flex items-center gap-2">
                {tenantId ? <Button size="sm" variant="ghost" label={text({ sv: "Alla kunder", en: "All customers" })} onClick={utanKund} /> : null}
                {runs.length > VISA_KORNINGAR ? (
                  <Button
                    size="sm"
                    variant="secondary"
                    label={alla ? a("visaFarre", locale) : text({ sv: `Visa alla körningar (${tal(runs.length)})`, en: `Show all runs (${tal(runs.length)})` })}
                    onClick={() => visaAlla(!alla)}
                  />
                ) : null}
              </span>
            </div>
          ) : undefined
        }
      >
        {!runs ? (
          <Tabellskelett rader={6} kolumner={6} markering={false} />
        ) : runs.length === 0 ? (
          <EmptyState
            isCompact
            icon={<Icon icon={Route} size="lg" color="secondary" />}
            title={a("ingaKorningarMatchar", locale)}
            description={filtrerad || tenantId ? text({ sv: "Filtret döljer kanske körningarna.", en: "The filter may be hiding the runs." }) : text({ sv: "Agenternas körningar syns här när de har körts.", en: "The agents' runs show here once they have run." })}
            actions={
              filtrerad ? <Button size="sm" label={text({ sv: "Visa alla agenter", en: "Show all agents" })} onClick={allaAgenter} /> : tenantId ? <Button size="sm" label={text({ sv: "Alla kunder", en: "All customers" })} onClick={utanKund} /> : undefined
            }
          />
        ) : smal ? (
          <ul className="-mx-2 flex flex-col">
            {visade.map((r) => (
              <Kortrad key={r.id} href={spar(r.id)} rubrik={kund(r)} under={`${text(typnamn(r.agent_type))} · ${utcTid(r.created_at)} · ${tal(tokens(r))} ${a("kolTokens", locale).toLowerCase()}`} ton="bla" />
            ))}
          </ul>
        ) : (
          <div className="crm-tabell crm-tabell-utan-val crm-tabellram">
            <Table<Rad> data={visade as Rad[]} columns={kolumner} idKey="id" density="balanced" dividers="rows" textOverflow="truncate" />
          </div>
        )}
      </Panelkort>
    </>
  );
}
