"use client";

/**
 * Logg › Kostnad per agent (steg 5.16, AD-093, KV-172): Iris, Kundtjänst och Kvitton
 * sida vid sida, sedan ett kort per agent med kunderna, dyrast först. Kvittona delas i
 * underlag och frågor (bokföringschatten).
 *
 * Facit för beteendet: app/admin/agentanvandning/page.tsx, components/admin/KostnadOversikt.tsx
 * och AgentAnvandning.tsx. Samma sju anrop (`GET /api/admin/runs?agent_type=…&limit=200&sammandrag=true`),
 * samma tak (vid taket är talen en undre gräns och säger det) och samma pris (`kostnadUsd`,
 * listpris, inte en faktura). En agent vars hämtning föll visar felet i sitt eget kort.
 */

import { useMemo } from "react";
import { Building2, Clock, Coins, FileText, MessageSquare, Radar, Wallet } from "lucide-react";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Grid } from "@astryxdesign/core/Grid";
import { Icon } from "@astryxdesign/core/Icon";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Table, pixel, proportional, type TableColumn } from "@astryxdesign/core/Table";
import { USD_PER_MILJON, kostnadUsd } from "@/components/admin/AgentAnvandning";
import { Staplar, Tvaradstid } from "@/components/crm/app/admin/logg/delar";
import { Ringdiagram } from "@/components/crm/app/diagram";
import { Kolumnrubrik, Nyckeltalskort, Panelkort, Tabellskelett, useSmal, type Ton } from "@/components/crm/app/kit";
import { Kortfel, Kortrad, useSvar, useTal } from "@/components/crm/app/oversiktdelar";
import { ADMIN, a } from "@/lib/admin/sprak";
import { adminAnrop } from "@/lib/crm/adminanrop";
import { KORNINGSTAK, KOSTNADSAGENTER, arBokforingschatt, dyrastKunder, perKund, type Kostnadsagent, type Kundkostnad } from "@/lib/crm/adminlogg";
import type { RunRow } from "@/lib/data/admin";
import { useLocale, type Localized } from "@/lib/i18n";

const AGENT: Record<Kostnadsagent, { namn: Localized; farg: string; ton: Ton; tom: Localized }> = {
  iris: { namn: ADMIN.railIris, farg: "oklch(var(--chart-ochre))", ton: "ockra", tom: { sv: "Ingen leadskörning loggad ännu.", en: "No leads run logged yet." } },
  kundtjanst: { namn: ADMIN.railKundtjanst, farg: "oklch(var(--chart-blue))", ton: "bla", tom: { sv: "Ingen supportkörning loggad ännu.", en: "No support run logged yet." } },
  kvitton: { namn: ADMIN.railKvitton, farg: "oklch(var(--moss))", ton: "mossa", tom: { sv: "Ingen bokföringskörning loggad ännu.", en: "No bookkeeping run logged yet." } }
};

/** Prisunderlaget, som dagens: i kostnadens tooltip, inte som en ingress. */
const PRISUNDERLAG: Localized = {
  sv: `Räknad på Vertex listpris för Gemini 2.5 Flash ($${USD_PER_MILJON.in} per miljon tokens in, $${USD_PER_MILJON.ut} per miljon ut, avläst 2026-09-15), inte på Googles faktura.`,
  en: `Based on the Vertex list price for Gemini 2.5 Flash ($${USD_PER_MILJON.in} per million tokens in, $${USD_PER_MILJON.ut} per million out, read 2026-09-15), not on Google's invoice.`
};

const usd = (n: number) => `$${n.toFixed(2)}`;

/** En agents körningar: typerna hämtas var för sig och läggs ihop. Ett fel i en typ är agentens fel. */
async function hamtaAgent(typer: readonly string[]): Promise<{ runs: RunRow[]; vidTaket: boolean }> {
  const delar = await Promise.all(typer.map((t) => adminAnrop<RunRow[]>(`/runs?agent_type=${encodeURIComponent(t)}&limit=${KORNINGSTAK}&sammandrag=true`, "runs")));
  const runs = delar.flatMap((d) => (Array.isArray(d) ? d : []));
  return { runs, vidTaket: delar.some((d) => Array.isArray(d) && d.length >= KORNINGSTAK) };
}

type Rad = Kundkostnad & Record<string, unknown> & { id: string };

export function KostnadFlik() {
  const { text, locale } = useLocale();
  const tal = useTal();
  const iris = useSvar(() => hamtaAgent(KOSTNADSAGENTER[0].typer));
  const kundtjanst = useSvar(() => hamtaAgent(KOSTNADSAGENTER[1].typer));
  const kvitton = useSvar(() => hamtaAgent(KOSTNADSAGENTER[2].typer));
  const svar: Record<Kostnadsagent, typeof iris> = { iris, kundtjanst, kvitton };
  const klara = (Object.keys(svar) as Kostnadsagent[]).every((k) => svar[k].data || svar[k].fel);

  const perAgent = useMemo(
    () =>
      (Object.keys(AGENT) as Kostnadsagent[]).map((id) => {
        const d = svar[id].data;
        const tin = d?.runs.reduce((s, r) => s + (r.tokens_in ?? 0), 0) ?? 0;
        const tut = d?.runs.reduce((s, r) => s + (r.tokens_out ?? 0), 0) ?? 0;
        return { id, runs: d?.runs ?? [], vidTaket: d?.vidTaket ?? false, tokensIn: tin, tokensUt: tut, kostnad: kostnadUsd(tin, tut), fel: svar[id].fel != null && !d };
      }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [iris.data, kundtjanst.data, kvitton.data, iris.fel, kundtjanst.fel, kvitton.fel]
  );
  const total = perAgent.reduce((s, ag) => s + ag.kostnad, 0);
  const antal = perAgent.reduce((s, ag) => s + ag.runs.length, 0);
  const minst = perAgent.some((ag) => ag.vidTaket);
  const plus = (n: number, vid: boolean) => `${tal(n)}${vid ? "+" : ""}`;
  const dyrast = klara ? dyrastKunder(perAgent, kostnadUsd) : [];

  return (
    <>
      <Grid columns={{ minWidth: 420, max: 2, repeat: "fit" }} gap={4}>
        <Grid columns={{ minWidth: 190, max: 2, repeat: "fit" }} gap={4}>
          <Nyckeltalskort
            etikett={a("aiKostnadUppskattad", locale)}
            varde={klara ? usd(total) : null}
            rad={
              minst
                ? text({ sv: `Minst; de senaste ${KORNINGSTAK} körningarna per agenttyp`, en: `At least; the latest ${KORNINGSTAK} runs per agent type` })
                : text({ sv: `${tal(antal)} körningar, alla tre agenterna`, en: `${tal(antal)} runs, all three agents` })
            }
          />
          {perAgent.slice(0, 1).map((ag) => (
            <Nyckeltalskort key={ag.id} etikett={text(AGENT[ag.id].namn)} varde={svar[ag.id].data ? usd(ag.kostnad) : ag.fel ? "–" : null} rad={text({ sv: `${plus(ag.runs.length, ag.vidTaket)} körningar · ${tal(ag.tokensIn + ag.tokensUt)} tokens`, en: `${plus(ag.runs.length, ag.vidTaket)} runs · ${tal(ag.tokensIn + ag.tokensUt)} tokens` })} href={`#kostnad-${ag.id}`} />
          ))}
        </Grid>
        <Grid columns={{ minWidth: 190, max: 2, repeat: "fit" }} gap={4}>
          {perAgent.slice(1).map((ag) => (
            <Nyckeltalskort key={ag.id} etikett={text(AGENT[ag.id].namn)} varde={svar[ag.id].data ? usd(ag.kostnad) : ag.fel ? "–" : null} rad={text({ sv: `${plus(ag.runs.length, ag.vidTaket)} körningar · ${tal(ag.tokensIn + ag.tokensUt)} tokens`, en: `${plus(ag.runs.length, ag.vidTaket)} runs · ${tal(ag.tokensIn + ag.tokensUt)} tokens` })} href={`#kostnad-${ag.id}`} />
          ))}
        </Grid>
      </Grid>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Panelkort id="kostnad-fordelning" titel={text({ sv: "Fördelning per agent", en: "Breakdown per agent" })}>
          {!klara ? (
            <Skeleton width="100%" height={220} radius={3} />
          ) : antal === 0 ? (
            <EmptyState isCompact icon={<Icon icon={Radar} size="lg" color="secondary" />} title={text({ sv: "Ingen körning loggad ännu.", en: "No run logged yet." })} />
          ) : (
            <div className="flex flex-col gap-6">
              <Ringdiagram
                delar={perAgent.map((ag) => ({ nyckel: ag.id, namn: AGENT[ag.id].namn, antal: Math.round((ag.tokensIn + ag.tokensUt) / 1000), farg: AGENT[ag.id].farg, ton: AGENT[ag.id].ton, fler: ag.vidTaket }))}
                enhet={{ sv: "tusen tokens", en: "thousand tokens" }}
                etikett={{ sv: "Tokens per agent", en: "Tokens per agent" }}
                storlek={150}
              />
              <Ringdiagram
                delar={perAgent.map((ag) => ({ nyckel: ag.id, namn: AGENT[ag.id].namn, antal: ag.runs.length, farg: AGENT[ag.id].farg, ton: AGENT[ag.id].ton, fler: ag.vidTaket }))}
                enhet={{ sv: "körningar", en: "runs" }}
                enhetEtt={{ sv: "körning", en: "run" }}
                etikett={{ sv: "Körningar per agent", en: "Runs per agent" }}
                storlek={150}
              />
            </div>
          )}
        </Panelkort>
        <Panelkort id="kostnad-kunder" titel={text({ sv: "Dyraste kunderna", en: "Most expensive customers" })} fot={text({ sv: "Uppskattad AI-kostnad per kund, alla agenter tillsammans.", en: "Estimated AI cost per customer, all agents together." })}>
          {!klara ? (
            <Skeleton width="100%" height={220} radius={3} />
          ) : dyrast.length === 0 ? (
            <EmptyState isCompact icon={<Icon icon={Wallet} size="lg" color="secondary" />} title={text({ sv: "Ingen körning loggad ännu.", en: "No run logged yet." })} />
          ) : (
            <Staplar
              farg="oklch(var(--chart-ochre))"
              rader={dyrast.map((k) => ({
                id: k.kund || "okand",
                namn: k.kund || a("okand", locale),
                varde: k.kostnad,
                visning: usd(k.kostnad),
                under: `${k.agenter.map((id) => text(AGENT[id].namn)).join(", ")} · ${tal(k.tokens)} tokens`
              }))}
            />
          )}
        </Panelkort>
      </div>

      {perAgent.map((ag) => (
        <div key={ag.id} id={`kostnad-${ag.id}`} className="scroll-mt-4">
          <Agentkort id={ag.id} runs={ag.runs} vidTaket={ag.vidTaket} laddar={!svar[ag.id].data && !svar[ag.id].fel} fel={ag.fel} igen={svar[ag.id].igen} />
        </div>
      ))}
    </>
  );
}

/** En agents kort: fyra tal och kunderna, dyrast först. Kvittona delas i underlag och frågor. */
function Agentkort({ id, runs, vidTaket, laddar, fel, igen }: Readonly<{ id: Kostnadsagent; runs: RunRow[]; vidTaket: boolean; laddar: boolean; fel: boolean; igen: () => void }>) {
  const { text, locale } = useLocale();
  const tal = useTal();
  const smal = useSmal();
  const delad = id === "kvitton";
  const rader = perKund(runs, kostnadUsd, delad ? arBokforingschatt : undefined);
  const sa = rader.reduce((s, r) => s + r.a, 0);
  const sb = rader.reduce((s, r) => s + r.b, 0);
  const tin = rader.reduce((s, r) => s + r.tokensIn, 0);
  const tut = rader.reduce((s, r) => s + r.tokensUt, 0);
  const okand = a("okand", locale);

  const talruta = (etikett: string, varde: string, under?: string, titel?: string) => (
    <div className="crm-talruta" title={titel}>
      <div className="text-[0.8125rem] text-ink-muted">{etikett}</div>
      <div className="crm-tal text-[1.5rem] leading-tight text-ink">{varde}</div>
      {under ? <div className="mt-0.5 line-clamp-2 text-[0.75rem] text-ink-muted">{under}</div> : null}
    </div>
  );

  const kolumner: TableColumn<Rad>[] = [
    { key: "kund", header: <Kolumnrubrik ikon={Building2}>{a("kolKund", locale)}</Kolumnrubrik>, width: proportional(1, { minWidth: 160 }), renderCell: (r) => <span className="line-clamp-2 whitespace-normal text-[0.875rem] font-semibold text-ink">{r.kund || okand}</span> },
    {
      key: "a",
      align: "end",
      header: <Kolumnrubrik ikon={delad ? FileText : Radar}>{delad ? text({ sv: "Underlag", en: "Receipts" }) : a("kolKorningar", locale)}</Kolumnrubrik>,
      width: pixel(120),
      renderCell: (r) => <span className="text-[0.875rem] tabular-nums text-ink2">{tal(r.a)}</span>
    },
    ...(delad
      ? [
          {
            key: "b",
            align: "end" as const,
            header: <Kolumnrubrik ikon={MessageSquare}>{text({ sv: "Frågor", en: "Questions" })}</Kolumnrubrik>,
            width: pixel(110),
            renderCell: (r: Rad) => <span className="text-[0.875rem] tabular-nums text-ink2">{tal(r.b)}</span>
          }
        ]
      : []),
    { key: "tokens", align: "end", header: <Kolumnrubrik ikon={Coins}>{a("kolTokens", locale)}</Kolumnrubrik>, width: pixel(130), renderCell: (r) => <span className="text-[0.875rem] tabular-nums text-ink2">{tal(r.tokensIn + r.tokensUt)}</span> },
    { key: "kostnad", align: "end", header: <Kolumnrubrik ikon={Wallet}>{a("kolKostnad", locale)}</Kolumnrubrik>, width: pixel(110), renderCell: (r) => <span className="text-[0.875rem] tabular-nums text-ink2">{usd(kostnadUsd(r.tokensIn, r.tokensUt))}</span> },
    { key: "senast", align: "end", header: <Kolumnrubrik ikon={Clock}>{text({ sv: "Senast, UTC", en: "Last, UTC" })}</Kolumnrubrik>, width: pixel(130), renderCell: (r) => (r.senast ? <span className="flex justify-end text-right"><Tvaradstid iso={r.senast} /></span> : <span className="text-ink-muted">–</span>) }
  ];

  return (
    <Panelkort id={`kostnad-rubrik-${id}`} titel={text(AGENT[id].namn)} fot={vidTaket ? text({ sv: `De senaste ${KORNINGSTAK} per agenttyp. Äldre körningar räknas inte.`, en: `The latest ${KORNINGSTAK} per agent type. Older runs are not counted.` }) : undefined}>
      {fel ? (
        <Kortfel igen={igen} />
      ) : laddar ? (
        <Tabellskelett rader={3} kolumner={5} markering={false} />
      ) : runs.length === 0 ? (
        <EmptyState isCompact icon={<Icon icon={Radar} size="lg" color="secondary" />} title={text(AGENT[id].tom)} />
      ) : (
        <div className="flex flex-col gap-4">
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            {talruta(
              a("kolKorningar", locale),
              vidTaket ? `${tal(sa + sb)}+` : tal(sa + sb),
              delad ? text({ sv: `${tal(sa)} underlag, ${tal(sb)} frågor`, en: `${tal(sa)} receipts, ${tal(sb)} questions` }) : undefined
            )}
            {talruta(a("kunderLank", locale), tal(rader.length))}
            {talruta(a("kolTokens", locale), tal(tin + tut), text({ sv: `${tal(tin)} in, ${tal(tut)} ut`, en: `${tal(tin)} in, ${tal(tut)} out` }))}
            {talruta(a("aiKostnadUppskattad", locale), usd(kostnadUsd(tin, tut)), text({ sv: "Listpris, inte en faktura", en: "List price, not an invoice" }), text(PRISUNDERLAG))}
          </div>
          {smal ? (
            <ul className="-mx-2 flex flex-col">
              {rader.map((r) => (
                <Kortrad
                  key={r.kund || "okand"}
                  rubrik={r.kund || okand}
                  under={`${delad ? text({ sv: `${tal(r.a)} underlag, ${tal(r.b)} frågor`, en: `${tal(r.a)} receipts, ${tal(r.b)} questions` }) : text({ sv: `${tal(r.a)} körningar`, en: `${tal(r.a)} runs` })} · ${tal(r.tokensIn + r.tokensUt)} tokens`}
                  slut={<span className="shrink-0 text-[0.875rem] font-semibold tabular-nums text-ink">{usd(kostnadUsd(r.tokensIn, r.tokensUt))}</span>}
                  ton={AGENT[id].ton}
                />
              ))}
            </ul>
          ) : (
            <div className="crm-tabell crm-tabell-utan-val crm-tabellram">
              <Table<Rad> data={rader.map((r) => ({ ...r, id: r.kund || "okand" })) as Rad[]} columns={kolumner} idKey="id" density="balanced" dividers="rows" textOverflow="truncate" />
            </div>
          )}
        </div>
      )}
    </Panelkort>
  );
}
