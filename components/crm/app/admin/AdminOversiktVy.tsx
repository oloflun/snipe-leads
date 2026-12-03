"use client";

/**
 * Admin-översikten i Snajp CRM (steg 5.14, `/admin`, AD-020 till AD-027): hela
 * kundportföljen på en sida, i ordningen "vad admin ska göra", byggd som de andra
 * översikterna (OversiktVy, SupportOversiktVy): en rad om fyra nyckeltal och kort två
 * i bredd.
 *
 * Beteendet är dagens (app/admin/page.tsx och components/admin/Portfoljvy.tsx): samma
 * ändpunkt (`GET /api/admin/tenants` genom adminproxyn), samma exempeldata på tomma
 * rader (`lib/admin/exempeldata.ts`, märkta Exempel), samma hälsa och ekonomi per kund
 * (`lib/admin/halsa.ts`), samma ordning, samma topplistor och samma regelbaserade
 * rådgivare (`lib/admin/radgivare.ts`). Felen och eskaleringarna är dagens kort ur
 * Kunder (FelOchEskaleringar.tsx): `GET /api/admin/events` och felrapporterna.
 *
 * Demolänken (Antons beslut 2026-11-29: bara här) är kundens arbetsyta: den kund admin
 * valt i Byt kund, annars adminens egen. Kortets fot säger vilken.
 *
 * SEKRETESS: bara plattformsadmin. Grinden sitter i servern (`app/(app)/admin/layout.tsx`,
 * getPlatformAdmin) och i adminproxyn. Importera aldrig den här vyn i en vy en kund ser.
 *
 * Kundraderna leder till kundens sida under Kunder (steg 5.15, `/admin/kunder/<id>`).
 */

import { useMemo, useState } from "react";
import { Activity, AlertTriangle, Building2, Coins, Inbox, Package, Percent, Radar, Users, Wallet } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Grid } from "@astryxdesign/core/Grid";
import { Icon } from "@astryxdesign/core/Icon";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Table, pixel, proportional, type TableColumn } from "@astryxdesign/core/Table";
import { DemoBesokare, DemolankKort } from "@/components/crm/app/admin/Demolank";
import { Felrapportlistor, useFelrapportlista } from "@/components/crm/app/admin/Felrapportlistor";
import { Fragaruta } from "@/components/crm/app/admin/Fragaruta";
import { Ringdiagram, type Ringdel } from "@/components/crm/app/diagram";
import { Kolumnrubrik, Nyckeltalskort, Panelkort, Postchip, useSmal, type Ton } from "@/components/crm/app/kit";
import { Kortfel, Kortlank, Kortrad, Radskelett, useSvar, useTal } from "@/components/crm/app/oversiktdelar";
import { Felruta, Sida } from "@/components/crm/app/Sida";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { berikaAlla, type BerikadTenant } from "@/lib/admin/exempeldata";
import { TOKENKOSTNAD_MODELL, bedomKund, sammanfattaPortfolj, type KundEkonomi } from "@/lib/admin/halsa";
import { kallnamn, tolkaHandelse } from "@/lib/admin/handelsetext";
import { exempelfragor, fragaRadgivaren } from "@/lib/admin/radgivare";
import { ADMIN, a } from "@/lib/admin/sprak";
import { arTestyta } from "@/lib/admin/statistik";
import {
  FELFONSTER_DAGAR,
  HANDELSETAK,
  demolanksKund,
  harLagradeProdukter,
  harledProdukter,
  halsofordelning,
  intaktPerPaket,
  kraverAtgard,
  nyaDemoforfragningar,
  oppnaFelrapporter,
  ordnaPortfolj,
  sammanfattaFel,
  topplista,
  type Halsolage
} from "@/lib/crm/admin";
import { adminAnrop } from "@/lib/crm/adminanrop";
import type { EventRow, TenantRow } from "@/lib/data/admin";
import { useLocale, type Localized } from "@/lib/i18n";
import { formateraPris } from "@/lib/pricing";
import { adress } from "@/lib/crm/adress";
import { ANKARE } from "@/lib/crm/adminfelrapporter";

/** Kundens sida under Kunder (steg 5.15). */
const KUNDPROFIL = (bas: string, id: string) => adress(bas, `admin/kunder/${encodeURIComponent(id)}`);

const HALSONAMN: Record<Halsolage, Localized> = {
  bra: ADMIN.halsaBra,
  ok: ADMIN.halsaOk,
  dalig: ADMIN.halsaDalig,
  tyst: ADMIN.halsaTyst,
  okand: ADMIN.halsaOkand,
  test: { sv: "Testarbetsyta", en: "Test workspace" }
};

/** Färg i ringen och ton på pricken per hälsoläge: mossa bra, ockra och rött det som kräver något. */
const HALSOTON: Record<Halsolage, { farg: string; ton: Ton | "fara" | null; badge: "green" | "yellow" | "red" | "neutral" }> = {
  bra: { farg: "oklch(var(--moss))", ton: "mossa", badge: "green" },
  ok: { farg: "oklch(var(--chart-ochre))", ton: "ockra", badge: "yellow" },
  dalig: { farg: "oklch(var(--danger))", ton: "fara", badge: "red" },
  tyst: { farg: "oklch(var(--mineral))", ton: "mineral", badge: "yellow" },
  okand: { farg: "oklch(var(--ink) / 0.3)", ton: null, badge: "neutral" },
  test: { farg: "oklch(var(--seal))", ton: "sigill", badge: "neutral" }
};

const PAKETFARG: { farg: string; ton: Ton }[] = [
  { farg: "oklch(var(--chart-blue))", ton: "bla" },
  { farg: "oklch(var(--moss))", ton: "mossa" },
  { farg: "oklch(var(--chart-ochre))", ton: "ockra" },
  { farg: "oklch(var(--seal))", ton: "sigill" },
  { farg: "oklch(var(--mineral))", ton: "mineral" }
];

type Rad = { rad: BerikadTenant; ekonomi: KundEkonomi };
type Tabellrad = Rad & Record<string, unknown> & { id: string };

/** En liten etikett bredvid kundens namn (Inaktiv, Exempel). */
function Markning({ children, title }: Readonly<{ children: string; title?: string }>) {
  return (
    <span title={title} className="shrink-0">
      <Badge variant="neutral" label={children} />
    </span>
  );
}

export function AdminOversiktVy({
  bas = "/dashboard",
  egen
}: Readonly<{
  bas?: string;
  /** Adminens egen arbetsyta (`workspaces.ss_tenant_id` och `slug`), läst i servern: demolänken visar den utan kundbesök. */
  egen?: { id?: string | null; slug?: string | null };
}>) {
  const { text, locale } = useLocale();
  const tal = useTal();
  const smal = useSmal();
  const { impersonation, workspaceName } = useDashboard();
  // En klocka för hela sidan: berikningen, hälsan och felfönstret räknar mot samma tidpunkt.
  const [nu] = useState(() => Date.now());
  const portfolj = useSvar(() => adminAnrop<TenantRow[]>("/tenants", "tenants"));
  const handelser = useSvar(() => adminAnrop<EventRow[]>(`/events?limit=${HANDELSETAK}`, "events"));
  // Felrapporterna och demoförfrågningarna: talen nedan och listorna i samma kort läser samma svar (Felrapportlistor.tsx).
  const rapporter = useFelrapportlista();

  const rader = useMemo<Rad[] | null>(() => {
    if (!portfolj.data) return null;
    const berikade = berikaAlla(Array.isArray(portfolj.data) ? portfolj.data : [], new Date(nu));
    return ordnaPortfolj(
      berikade.map((rad) => ({
        rad,
        ekonomi: bedomKund({
          produkter: harledProdukter(rad),
          tokensIn: rad.tokens_in ?? 0,
          tokensUt: rad.tokens_out ?? 0,
          korningar: rad.runs ?? 0,
          testkorningar: rad.test_runs ?? 0,
          arenden: rad.tickets ?? 0,
          senasteAktivitet: rad.last_activity,
          arTestyta: arTestyta(rad.slug, rad.testlage),
          nu
        })
      }))
    );
  }, [portfolj.data, nu]);

  const p = rader ? sammanfattaPortfolj(rader.map((r) => r.ekonomi)) : null;
  const kraver = rader ? rader.filter((r) => kraverAtgard(r.ekonomi.halsa)) : [];
  const exempelrader = rader ? rader.filter((r) => r.rad.ar_exempel).length : 0;
  const kr = (n: number) => formateraPris(Math.round(n), locale === "sv" ? "sv-SE" : "en-GB");
  const procent = (andel: number | null) => (andel == null ? "–" : text({ sv: `${Math.round(andel * 100)} %`, en: `${Math.round(andel * 100)}%` }));
  const fel = rader ? sammanfattaFel(handelser.data ?? [], portfolj.data ?? [], nu, (handelser.data?.length ?? 0) >= HANDELSETAK) : null;
  const oppna = rapporter.data ? oppnaFelrapporter(rapporter.data) : null;
  // Demoförfrågningarna från /boka-demo ligger i samma lista men räknas för sig, inte som felrapporter.
  const nyaDemo = rapporter.data ? nyaDemoforfragningar(rapporter.data) : null;
  const tom = rader != null && rader.length === 0;

  // Demolänken läser kundens arbetsyta: den kund admin valt i Byt kund, annars adminens egen.
  // Id:t slås upp i kundlistan (`/tenants`), och datan hämtas genom adminproxyn (SEC-08).
  const demokund = demolanksKund(Array.isArray(portfolj.data) ? portfolj.data : null, {
    besokSlug: impersonation?.slug,
    egenId: egen?.id,
    egenSlug: egen?.slug
  });
  const demoTenant = demokund === undefined ? undefined : (demokund?.id ?? null);
  const kundrad = impersonation
    ? text({ sv: `Visar ${impersonation.namn}, kunden du valt i Byt kund.`, en: `Showing ${impersonation.namn}, the customer you chose in Switch customer.` })
    : text({
        sv: `Visar din egen arbetsyta${workspaceName ? `, ${workspaceName}` : ""}. Välj en kund i Byt kund för att se kundens.`,
        en: `Showing your own workspace${workspaceName ? `, ${workspaceName}` : ""}. Choose a customer in Switch customer to see theirs.`
      });

  const paketcell = ({ rad, ekonomi }: Rad) => (
    <span className="flex min-w-0 flex-col">
      <span className="truncate text-[0.875rem] text-ink2">
        {ekonomi.paketNamn ?? "–"}
        {ekonomi.paketNamn && !harLagradeProdukter(rad) ? (
          <span className="text-ink-muted" title={text({ sv: "Härlett ur aktivitet, eftersom arbetsytans produkter inte gick att läsa.", en: "Inferred from activity, because the workspace's products could not be read." })}>
            {text({ sv: ", härlett", en: ", inferred" })}
          </span>
        ) : null}
      </span>
      {ekonomi.intakt > 0 ? <span className="text-[0.8125rem] tabular-nums text-ink-muted">{`${kr(ekonomi.intakt)}${a("perManad", locale)}`}</span> : null}
    </span>
  );
  const status = (h: Halsolage) => <Badge variant={HALSOTON[h].badge} label={text(HALSONAMN[h])} />;
  const siffra = (varde: React.ReactNode, under?: React.ReactNode, varning = false) => (
    <span className="flex flex-col items-end">
      <span className={varning ? "text-[0.875rem] font-semibold tabular-nums text-warning" : "text-[0.875rem] tabular-nums text-ink2"}>{varde}</span>
      {under ? <span className="text-[0.8125rem] tabular-nums text-ink-muted">{under}</span> : null}
    </span>
  );

  const kolumner: TableColumn<Tabellrad>[] = [
    {
      key: "kund",
      header: <Kolumnrubrik ikon={Building2}>{a("kolKund", locale)}</Kolumnrubrik>,
      width: proportional(1, { minWidth: 240 }),
      renderCell: ({ rad, ekonomi }) => (
        <span className="flex min-w-0 flex-col items-start gap-0.5 py-1">
          <span className="flex max-w-full items-center gap-1.5">
            <Postchip namn={rad.name} href={KUNDPROFIL(bas, rad.id)} label={text({ sv: `Öppna kundprofilen för ${rad.name}`, en: `Open the customer profile for ${rad.name}` })} />
            {rad.active === false ? <Markning>{text({ sv: "Inaktiv", en: "Inactive" })}</Markning> : null}
            {rad.ar_exempel ? <Markning title={a("exempeldataMarkning", locale)}>{a("exempel", locale)}</Markning> : null}
          </span>
          <span className="line-clamp-2 whitespace-normal pl-8 text-[0.8125rem] text-ink-muted">{text(ekonomi.motivering)}</span>
        </span>
      )
    },
    { key: "paket", header: <Kolumnrubrik ikon={Package}>{a("kolPaket", locale)}</Kolumnrubrik>, width: pixel(128), renderCell: paketcell },
    { key: "arenden", align: "end", header: <Kolumnrubrik ikon={Inbox}>{a("kolArenden", locale)}</Kolumnrubrik>, width: pixel(98), renderCell: ({ rad }) => siffra(tal(rad.tickets ?? 0)) },
    {
      key: "korningar",
      align: "end",
      header: <Kolumnrubrik ikon={Radar}>{a("kolKorningar", locale)}</Kolumnrubrik>,
      width: pixel(116),
      renderCell: ({ rad }) => siffra(tal(rad.runs ?? 0), rad.test_runs ? `+${tal(rad.test_runs)} ${a("test", locale)}` : null)
    },
    { key: "tokens", align: "end", header: <Kolumnrubrik ikon={Coins}>{a("kolTokens", locale)}</Kolumnrubrik>, width: pixel(100), renderCell: ({ rad }) => siffra(tal((rad.tokens_in ?? 0) + (rad.tokens_out ?? 0))) },
    { key: "kostnad", align: "end", header: <Kolumnrubrik ikon={Wallet}>{a("kolKostnad", locale)}</Kolumnrubrik>, width: pixel(96), renderCell: ({ ekonomi }) => siffra(kr(ekonomi.kostnad)) },
    { key: "marginal", align: "end", header: <Kolumnrubrik ikon={Percent}>{a("kolMarginal", locale)}</Kolumnrubrik>, width: pixel(106), renderCell: ({ ekonomi }) => siffra(procent(ekonomi.marginal)) },
    { key: "fel", align: "end", header: <Kolumnrubrik ikon={AlertTriangle}>{a("kolFel", locale)}</Kolumnrubrik>, width: pixel(68), renderCell: ({ rad }) => siffra(tal(rad.errors ?? 0), null, (rad.errors ?? 0) > 0) },
    { key: "status", header: <Kolumnrubrik ikon={Activity}>{text({ sv: "Status", en: "Status" })}</Kolumnrubrik>, width: pixel(116), renderCell: ({ ekonomi }) => status(ekonomi.halsa) }
  ];

  // Topplistorna (AD-025): testarbetsytorna räknas inte.
  const kostsamma = rader ? topplista(rader, (r) => r.ekonomi.kostnad) : [];
  const aktivast = rader ? topplista(rader, (r) => (r.rad.runs ?? 0) + (r.rad.tickets ?? 0)) : [];
  const paket = rader ? intaktPerPaket(rader) : [];
  const fordelning = rader ? halsofordelning(rader) : null;

  const staplar = (lista: Rad[], varde: (r: Rad) => number, visning: (r: Rad) => string, under: (r: Rad) => string, farg: string) => {
    const storst = Math.max(1, ...lista.map(varde));
    return (
      <ul className="flex flex-col gap-3.5">
        {lista.map((r) => (
          <li key={r.rad.id} className="flex flex-col gap-1.5">
            <span className="flex min-w-0 items-center gap-3">
              <span className="min-w-0 flex-1">
                <Postchip namn={r.rad.name} href={KUNDPROFIL(bas, r.rad.id)} storlek="sm" />
              </span>
              <span className="shrink-0 text-[0.875rem] font-semibold tabular-nums text-ink">{visning(r)}</span>
            </span>
            <span className="h-2 overflow-hidden rounded-full bg-ink/[0.06]" aria-hidden>
              <span className="block h-full rounded-full" style={{ width: `${Math.max(4, (varde(r) / storst) * 100)}%`, backgroundColor: farg }} />
            </span>
            <span className="text-[0.8125rem] text-ink-muted">{under(r)}</span>
          </li>
        ))}
      </ul>
    );
  };

  return (
    <Sida objekt="oversikt" rubrik={a("oversiktRubrik", locale)} utfyllnad="sida">
      <div className="flex flex-col gap-4 pt-2">
        {portfolj.fel && !portfolj.data ? (
          <Felruta fel={portfolj.fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={portfolj.igen} />} />
        ) : (
          <div className="flex flex-col gap-3">
            <Grid columns={{ minWidth: 420, max: 2, repeat: "fit" }} gap={4}>
              <Grid columns={{ minWidth: 190, max: 2, repeat: "fit" }} gap={4}>
                <Nyckeltalskort
                  etikett={a("manadsintakt", locale)}
                  varde={p ? kr(p.mrr) : null}
                  rad={p ? text({ sv: `${tal(p.antalBetalande)} av ${tal(p.antalKunder)} kunder betalar`, en: `${tal(p.antalBetalande)} of ${tal(p.antalKunder)} customers pay` }) : undefined}
                />
                <Nyckeltalskort
                  etikett={text({ sv: "Uppskattad tokenkostnad", en: "Estimated token cost" })}
                  varde={p ? kr(p.kostnad) : null}
                  rad={text({ sv: `Listpris, ${TOKENKOSTNAD_MODELL}`, en: `List price, ${TOKENKOSTNAD_MODELL}` })}
                />
              </Grid>
              <Grid columns={{ minWidth: 190, max: 2, repeat: "fit" }} gap={4}>
                <Nyckeltalskort
                  etikett={text({ sv: "Marginal efter tokenkostnad", en: "Margin after token cost" })}
                  varde={p ? procent(p.marginal) : null}
                  rad={p ? (p.marginal == null ? text(ADMIN.ingenIntakt) : text({ sv: "av månadsintäkten blir kvar", en: "of the monthly revenue remains" })) : undefined}
                />
                {/* Sidans enda framhävda ruta: kunderna som kräver något, och talet leder till listan. */}
                <Nyckeltalskort
                  framhavd={kraver.length > 0}
                  etikett={a("kraverAtgard", locale)}
                  varde={p ? kraver.length : null}
                  rad={p ? text({ sv: `av ${tal(p.antalKunder)} kunder`, en: `of ${tal(p.antalKunder)} customers` }) : undefined}
                  href="#kraver-atgard"
                  label={text({ sv: `Kräver åtgärd: ${kraver.length}. Gå till listan.`, en: `Needs attention: ${kraver.length}. Go to the list.` })}
                />
              </Grid>
            </Grid>
            {/* AD-027: exempelraderna räknas med i talen ovan, och det ska synas innan någon läser intäkten som ett utfall. */}
            {exempelrader > 0 ? (
              <p className="max-w-[70ch] text-[0.8125rem] text-ink-muted">
                {exempelrader === 1
                  ? text({ sv: "Nyckeltalen räknar med exempeldata från en kund.", en: "The key figures include example data from one customer." })
                  : text({ sv: `Nyckeltalen räknar med exempeldata från ${tal(exempelrader)} kunder.`, en: `The key figures include example data from ${tal(exempelrader)} customers.` })}
              </p>
            ) : null}
          </div>
        )}

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {tom ? (
            <div className="min-w-0 lg:col-span-2">
              <Panelkort id="admin-kunder" titel={text({ sv: "Kunderna", en: "The customers" })}>
                <EmptyState isCompact icon={<Icon icon={Users} size="lg" color="secondary" />} title={a("ingaRegistrerade", locale)} />
              </Panelkort>
            </div>
          ) : portfolj.fel && !portfolj.data ? null : (
            <>
              <Panelkort id="admin-halsa" titel={text({ sv: "Kundernas hälsa", en: "Customer health" })}>
                {fordelning ? (
                  <Ringdiagram
                    delar={(Object.keys(HALSOTON) as Halsolage[]).map((h): Ringdel => ({ nyckel: h, namn: HALSONAMN[h], antal: fordelning[h], farg: HALSOTON[h].farg, ton: HALSOTON[h].ton }))}
                    enhet={{ sv: "kunder", en: "customers" }}
                    enhetEtt={{ sv: "kund", en: "customer" }}
                    etikett={{ sv: "Status per kund", en: "Status per customer" }}
                    storlek={180}
                  />
                ) : (
                  <Skeleton width="100%" height={180} radius={3} />
                )}
              </Panelkort>

              <Panelkort id="admin-paket" titel={text({ sv: "Intäkt per paket", en: "Revenue per plan" })} fot={text({ sv: "Listpris per månad för paketet kunden har.", en: "List price per month for the plan the customer has." })}>
                {!rader ? (
                  <Skeleton width="100%" height={180} radius={3} />
                ) : paket.length === 0 ? (
                  <EmptyState isCompact icon={<Icon icon={Package} size="lg" color="secondary" />} title={text({ sv: "Ingen kund betalar för ett paket än.", en: "No customer pays for a plan yet." })} />
                ) : (
                  <Ringdiagram
                    delar={paket.map((x, i) => ({ nyckel: x.namn, namn: { sv: x.namn, en: x.namn }, antal: x.summa, farg: PAKETFARG[i % PAKETFARG.length].farg, ton: PAKETFARG[i % PAKETFARG.length].ton }))}
                    enhet={{ sv: "kr i månaden", en: "SEK a month" }}
                    etikett={{ sv: "Intäkt per paket, kronor per månad", en: "Revenue per plan, SEK per month" }}
                    storlek={180}
                  />
                )}
              </Panelkort>

              <Panelkort
                id="admin-marginal"
                titel={text({ sv: "Marginal efter tokenkostnad", en: "Margin after token cost" })}
                fot={text({ sv: `Listpris, ${TOKENKOSTNAD_MODELL}. En uppskattning, inte en faktura.`, en: `List price, ${TOKENKOSTNAD_MODELL}. An estimate, not an invoice.` })}
              >
                {!p ? (
                  <Skeleton width="100%" height={180} radius={3} />
                ) : p.mrr <= 0 ? (
                  <EmptyState isCompact icon={<Icon icon={Percent} size="lg" color="secondary" />} title={text(ADMIN.ingenIntakt)} />
                ) : (
                  <div className="flex flex-col gap-4">
                    <Ringdiagram
                      delar={[
                        { nyckel: "kvar", namn: { sv: "Kvar efter kostnad", en: "Left after cost" }, antal: Math.max(0, Math.round(p.mrr - p.kostnad)), farg: "oklch(var(--moss))", ton: "mossa" },
                        { nyckel: "kostnad", namn: { sv: "Tokenkostnad", en: "Token cost" }, antal: Math.min(Math.round(p.kostnad), p.mrr), farg: "oklch(var(--chart-ochre))", ton: "ockra" }
                      ]}
                      enhet={{ sv: "kr i månaden", en: "SEK a month" }}
                      etikett={{ sv: "Månadsintäkten efter tokenkostnad", en: "The monthly revenue after token cost" }}
                      storlek={160}
                    />
                    <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-2 border-t border-ink/[0.08] pt-3 text-[0.875rem]">
                      <dt className="text-ink-muted">{a("manadsintakt", locale)}</dt>
                      <dd className="text-right tabular-nums text-ink">{kr(p.mrr)}</dd>
                      <dt className="text-ink-muted">{text({ sv: "Uppskattad tokenkostnad", en: "Estimated token cost" })}</dt>
                      <dd className="text-right tabular-nums text-ink">{`− ${kr(p.kostnad)}`}</dd>
                      <dt className="font-semibold text-ink">{text({ sv: "Kvar efter kostnad", en: "Left after cost" })}</dt>
                      <dd className="text-right font-semibold tabular-nums text-ink">{kr(p.mrr - p.kostnad)}</dd>
                    </dl>
                  </div>
                )}
              </Panelkort>
            </>
          )}

          {/* Antons beslut 2026-11-29: demolänkens data syns bara här. */}
          {/* Utan kundlistan går kunden inte att slå upp: felrutan överst säger varför. */}
          {portfolj.fel && !portfolj.data ? null : <DemolankKort bas={bas} kundrad={kundrad} tenantId={demoTenant} />}

          {tom || (portfolj.fel && !portfolj.data) ? null : (
            <>
              <div id="kraver-atgard" className="min-w-0 scroll-mt-4 lg:col-span-2">
                <Panelkort
                  id="admin-kraver"
                  titel={a("kraverAtgard", locale)}
                  hoger={
                    <span className="flex items-center gap-2">
                      {rader ? <Badge variant="neutral" label={<span className="tabular-nums">{tal(kraver.length)}</span>} /> : null}
                      <Kortlank label={text({ sv: "Alla kunder", en: "All customers" })} href={adress(bas, `admin/kunder`)} />
                    </span>
                  }
                  fot={text({ sv: "Låg marginal eller ingen aktivitet, sämst först. Namnet leder till kundens profil.", en: "Low margin or no activity, worst first. The name leads to the customer's profile." })}
                >
                  {!rader ? (
                    <Radskelett antal={3} />
                  ) : kraver.length === 0 ? (
                    <EmptyState isCompact icon={<Icon icon={Activity} size="lg" color="secondary" />} title={text({ sv: "Ingen kund kräver åtgärd.", en: "No customer needs attention." })} />
                  ) : smal ? (
                    <ul className="-mx-2 flex flex-col">
                      {kraver.map(({ rad, ekonomi }) => (
                        <Kortrad
                          key={rad.id}
                          href={KUNDPROFIL(bas, rad.id)}
                          rubrik={rad.name}
                          under={`${text(ekonomi.motivering)} ${ekonomi.paketNamn ? `· ${ekonomi.paketNamn}` : ""}`.trim()}
                          ton={HALSOTON[ekonomi.halsa].ton}
                          slut={<span className="shrink-0">{status(ekonomi.halsa)}</span>}
                        />
                      ))}
                    </ul>
                  ) : (
                    <div className="crm-tabell crm-tabell-utan-val crm-tabellram">
                      <Table<Tabellrad>
                        data={kraver.map((r) => ({ ...r, id: r.rad.id }))}
                        columns={kolumner}
                        idKey="id"
                        density="balanced"
                        dividers="rows"
                        textOverflow="truncate"
                      />
                    </div>
                  )}
                </Panelkort>
              </div>

              <Panelkort id="admin-kostnad" titel={text({ sv: "Störst tokenkostnad", en: "Highest token cost" })} fot={text({ sv: "Uppskattad kostnad per kund, med marginalen under.", en: "Estimated cost per customer, with the margin below." })}>
                {!rader ? (
                  <Radskelett />
                ) : kostsamma.length === 0 ? (
                  <EmptyState isCompact icon={<Icon icon={Coins} size="lg" color="secondary" />} title={text({ sv: "Ingen kund har någon tokenkostnad än.", en: "No customer has any token cost yet." })} />
                ) : (
                  staplar(
                    kostsamma,
                    (r) => r.ekonomi.kostnad,
                    (r) => kr(r.ekonomi.kostnad),
                    (r) =>
                      r.ekonomi.marginal == null
                        ? text({ sv: "ingen intäkt att räkna marginal på", en: "no revenue to measure margin against" })
                        : text({ sv: `marginal ${Math.round(r.ekonomi.marginal * 100)} %`, en: `margin ${Math.round(r.ekonomi.marginal * 100)}%` }),
                    "oklch(var(--chart-ochre))"
                  )
                )}
              </Panelkort>

              <Panelkort id="admin-aktivitet" titel={text({ sv: "Mest aktivitet", en: "Most activity" })} fot={text({ sv: "Körningar och ärenden per kund. Testkörningar räknas inte.", en: "Runs and cases per customer. Test runs are not counted." })}>
                {!rader ? (
                  <Radskelett />
                ) : aktivast.length === 0 ? (
                  <EmptyState isCompact icon={<Icon icon={Radar} size="lg" color="secondary" />} title={text({ sv: "Ingen kund har någon aktivitet än.", en: "No customer has any activity yet." })} />
                ) : (
                  staplar(
                    aktivast,
                    (r) => (r.rad.runs ?? 0) + (r.rad.tickets ?? 0),
                    (r) => tal((r.rad.runs ?? 0) + (r.rad.tickets ?? 0)),
                    (r) => {
                      const korningar = r.rad.runs ?? 0;
                      const arenden = r.rad.tickets ?? 0;
                      const senast = r.rad.last_activity ? new Date(r.rad.last_activity).toLocaleDateString(locale === "sv" ? "sv-SE" : "en-GB") : "–";
                      const k = korningar === 1 ? text({ sv: "1 körning", en: "1 run" }) : text({ sv: `${tal(korningar)} körningar`, en: `${tal(korningar)} runs` });
                      const e = arenden === 1 ? text({ sv: "1 ärende", en: "1 case" }) : text({ sv: `${tal(arenden)} ärenden`, en: `${tal(arenden)} cases` });
                      return `${k} · ${e} · ${text({ sv: `senast ${senast}`, en: `last ${senast}` })}`;
                    },
                    "oklch(var(--chart-blue))"
                  )
                )}
              </Panelkort>
            </>
          )}

          <Panelkort
            id="admin-fel"
            titel={text({ sv: "Fel och eskaleringar", en: "Errors and escalations" })}
            hoger={<Kortlank label={text({ sv: "Alla händelser", en: "All events" })} href={adress(bas, `admin/logg?flik=handelser`)} />}
            fot={text({ sv: `Felen de senaste ${FELFONSTER_DAGAR} dagarna, grupperade på källa och meddelande.`, en: `The errors of the last ${FELFONSTER_DAGAR} days, grouped by source and message.` })}
          >
            <div className="flex flex-col gap-4">
              <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                {[
                  { id: "fel", namn: text({ sv: `Fel, ${FELFONSTER_DAGAR} dagar`, en: `Errors, ${FELFONSTER_DAGAR} days` }), varde: handelser.data && fel ? `${fel.minst ? a("minst", locale) : ""}${tal(fel.fel)}` : "–", varning: (fel?.fel ?? 0) > 0 },
                  { id: "varningar", namn: text({ sv: `Varningar, ${FELFONSTER_DAGAR} dagar`, en: `Warnings, ${FELFONSTER_DAGAR} days` }), varde: handelser.data && fel ? `${fel.minst ? a("minst", locale) : ""}${tal(fel.varningar)}` : "–", varning: false },
                  // De två talen leder till sin lista längre ned i samma kort (Felrapportlistor.tsx).
                  { id: "eskalerade", namn: a("eskaleradeArenden", locale), varde: fel ? tal(fel.eskalerade) : "–", varning: false, lank: ANKARE.eskalerade },
                  { id: "rapporter", namn: a("frOppna", locale), varde: oppna == null ? "–" : tal(oppna), varning: (oppna ?? 0) > 0, lank: ANKARE.felrapporter }
                ].map((x: { id: string; namn: string; varde: string; varning: boolean; lank?: string }) => (
                  <div key={x.id} className="relative min-w-0">
                    <dt className="line-clamp-2 text-[0.8125rem] text-ink-muted">{x.namn}</dt>
                    <dd className={x.varning ? "crm-tal mt-1 text-[1.5rem] font-semibold leading-none tabular-nums text-warning" : "crm-tal mt-1 text-[1.5rem] font-semibold leading-none tabular-nums text-ink"}>{x.varde}</dd>
                    {/* Hela rutan är länken, utan att bryta listan av termer: en länk över, med talet i namnet. */}
                    {x.lank ? (
                      <a
                        href={`#${x.lank}`}
                        aria-label={text({ sv: `${x.namn}: ${x.varde}. Gå till listan.`, en: `${x.namn}: ${x.varde}. Go to the list.` })}
                        className="crm-synkrad absolute -inset-2 rounded-[10px]"
                      />
                    ) : null}
                  </div>
                ))}
              </dl>
              {/* Demoförfrågningarna (snajp-support/app/demoforfragan.py): i samma kort, men inte bland felrapporterna. */}
              {nyaDemo != null ? (
                <p className="text-[0.875rem] text-ink-muted">
                  {/* Raden leder till demolistan längre ned i kortet. */}
                  <a href={`#${ANKARE.demo}`} className="text-ink-muted underline decoration-ink/30 underline-offset-4 hover:text-ink">
                    {nyaDemo === 1
                      ? text({ sv: "Demoförfrågningar, 1 ny", en: "Demo requests, 1 new" })
                      : text({ sv: `Demoförfrågningar, ${tal(nyaDemo)} nya`, en: `Demo requests, ${tal(nyaDemo)} new` })}
                  </a>
                </p>
              ) : null}
              <div className="border-t border-ink/[0.08] pt-3">
                {handelser.fel && !handelser.data ? (
                  <Kortfel igen={handelser.igen} />
                ) : !handelser.data || !fel ? (
                  <Radskelett antal={3} />
                ) : fel.grupper.length === 0 ? (
                  <p className="text-[0.875rem] text-ink-muted">{text({ sv: `Inga fel de senaste ${FELFONSTER_DAGAR} dagarna.`, en: `No errors in the last ${FELFONSTER_DAGAR} days.` })}</p>
                ) : (
                  <ul className="-mx-2 flex flex-col">
                    {fel.grupper.map(({ antal, senaste }) => {
                      const kalla = kallnamn(senaste.source);
                      const kallaText = kalla.sv === senaste.source ? senaste.source : text(kalla);
                      const var_ = senaste.tenant_slug ?? a("plattformsniva", locale);
                      const ganger = antal > 1 ? text({ sv: `, ${tal(antal)} gånger`, en: `, ${tal(antal)} times` }) : "";
                      return (
                        <Kortrad
                          key={senaste.id}
                          href={senaste.run_id ? adress(bas, `admin/logg/${encodeURIComponent(senaste.run_id)}`) : adress(bas, `admin/logg?flik=handelser&niva=error`)}
                          rubrik={text(tolkaHandelse(senaste.message).rubrik)}
                          under={`${kallaText} · ${var_}${ganger}`}
                          ton="fara"
                          tid={senaste.created_at}
                        />
                      );
                    })}
                  </ul>
                )}
              </div>
              {/* Listorna bakom talen ovan: eskalerade ärenden per kund, felrapporterna och demoförfrågningarna. */}
              <Felrapportlistor bas={bas} tenants={Array.isArray(portfolj.data) ? portfolj.data : null} tenantsFel={portfolj.fel} tenantsIgen={portfolj.igen} rapporter={rapporter} />
            </div>
          </Panelkort>

          {/* AD-026: rådgivaren räknar på SAMMA rader som korten ovan, i webbläsaren och utan modell. */}
          {rader && !tom ? (
            <Fragaruta
              id="admin-fraga"
              titel={text({ sv: "Fråga om siffrorna", en: "Ask about the figures" })}
              forslag={exempelfragor(locale)}
              svara={(fraga) => fragaRadgivaren(fraga, rader.map(({ rad, ekonomi }) => ({ namn: rad.name, ekonomi })), locale)}
              platshallare={text({ sv: "Skriv en fråga om intäkter, kostnad eller risk", en: "Ask a question about revenue, cost or risk" })}
              fot={text({ sv: "Svaren räknas på kundtabellen ovan, utan språkmodell.", en: "The answers are calculated from the customer table above, without a language model." })}
            />
          ) : null}
        </div>

        {/* Hela listan över demobesöken, som kortets länk Alla besök leder till. Kant i kant med bladet, som där den stod förut. */}
        {portfolj.fel && !portfolj.data ? null : (
          <div className="-mx-4 sm:-mx-6">
            <DemoBesokare bas={bas} tenantId={demoTenant} />
          </div>
        )}
      </div>
    </Sida>
  );
}
