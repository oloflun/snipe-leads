"use client";

/**
 * Kunder i Snajp CRM (steg 5.15, `/admin/kunder`, AD-030 till AD-036): alla
 * registrerade kunder som en listvy, med kundbasens nyckeltal, fördelning, provperioder
 * och kurvan över nya kunder och avtal, i samma form som Admin-översikten.
 *
 * Beteendet är dagens (app/admin/kunder/page.tsx, components/admin/KunderOversikt.tsx
 * och Kundtabell.tsx): samma ändpunkt (`GET /api/admin/tenants` genom adminproxyn),
 * samma exempeldata på tomma rader (`lib/admin/exempeldata.ts`, märkta Exempel), samma
 * statistik (`lib/admin/statistik.ts:beraknaKundstatistik`) och samma provperiodsräkning
 * i Stockholmstid (lib/crm/adminkunder.ts).
 *
 * Fel och eskaleringar (AD-037) står på Admin-översikten (steg 5.14), som byggdes ur
 * dagens kort härifrån; de står inte två gånger.
 *
 * SEKRETESS: bara plattformsadmin. Grinden sitter i servern (`app/(app)/admin/layout.tsx`)
 * och i adminproxyn. Importera aldrig vyn i en vy en kund ser.
 */
import { useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { AlertTriangle, Bot, Building2, CalendarCheck, CalendarClock, Clock, FileSignature, Inbox, Radar, Search, Users } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Grid } from "@astryxdesign/core/Grid";
import { Icon } from "@astryxdesign/core/Icon";
import { Selector } from "@astryxdesign/core/Selector";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Table, pixel, proportional, type TableColumn } from "@astryxdesign/core/Table";
import { TextInput } from "@astryxdesign/core/TextInput";
import { OppnaKund } from "@/components/crm/app/admin/kunder/OppnaKund";
import { Ringdiagram, Veckograf, type Ringdel } from "@/components/crm/app/diagram";
import { Kolumnrubrik, Nyckeltalskort, Panelkort, Postchip, Vyval, useSmal } from "@/components/crm/app/kit";
import { Kortrad, Radskelett, forandring, useSvar, useTal } from "@/components/crm/app/oversiktdelar";
import { Felruta, Sida } from "@/components/crm/app/Sida";
import { berikaAlla, type BerikadTenant } from "@/lib/admin/exempeldata";
import { ADMIN, a } from "@/lib/admin/sprak";
import { beraknaKundstatistik } from "@/lib/admin/statistik";
import { autopilotcell, autopilotkort, autopilotsummering, iTestlage, idagIStockholm, iNamnordning, kontolagen, kundtal, provperiod, provperioder, provperiodston, sokKunder, trialDagar, type Kontolage } from "@/lib/crm/adminkunder";
import { adminAnrop } from "@/lib/crm/adminanrop";
import { navpost } from "@/lib/crm/navigering";
import type { TenantRow } from "@/lib/data/admin";
import { useLocale, type Localized } from "@/lib/i18n";
import { paketForProdukter } from "@/lib/paket";
import { adress } from "@/lib/crm/adress";

type Rad = BerikadTenant & Record<string, unknown>;

const KONTOLAGE: Record<Kontolage, { namn: Localized; farg: string; ton: Ringdel["ton"] }> = {
  aktiv: { namn: { sv: "Aktiv", en: "Active" }, farg: "oklch(var(--moss))", ton: "mossa" },
  pausad: { namn: { sv: "Pausad", en: "Paused" }, farg: "oklch(var(--chart-ochre))", ton: "ockra" },
  avstangd: { namn: { sv: "Avslutad", en: "Closed" }, farg: "oklch(var(--danger))", ton: "fara" },
  testyta: { namn: { sv: "Testarbetsyta", en: "Test workspace" }, farg: "oklch(var(--seal))", ton: "sigill" }
};

const PAKETFARG: { farg: string; ton: Ringdel["ton"] }[] = [
  { farg: "oklch(var(--chart-blue))", ton: "bla" },
  { farg: "oklch(var(--moss))", ton: "mossa" },
  { farg: "oklch(var(--chart-ochre))", ton: "ockra" },
  { farg: "oklch(var(--seal))", ton: "sigill" }
];

type Fordelning = "kontolage" | "avtal" | "paket";

/** Kundsidans adress. */
export const kundvag = (bas: string, id: string, flik?: string) => adress(bas, `admin/kunder/${encodeURIComponent(id)}${flik ? `?flik=${flik}` : ""}`);

export function KunderVy({ bas = "/dashboard" }: Readonly<{ bas?: string }>) {
  const { text, locale } = useLocale();
  const tal = useTal();
  const smal = useSmal();
  const router = useRouter();
  // En klocka för hela sidan: berikningen, statistiken och provperioderna räknar mot samma dag.
  const [nu] = useState(() => Date.now());
  const idag = idagIStockholm(new Date(nu));
  const svar = useSvar(() => adminAnrop<TenantRow[]>("/tenants", "tenants"));
  const [sok, setSok] = useState("");
  const [fordelning, setFordelning] = useState<Fordelning>("kontolage");
  const [veckotabell, setVeckotabell] = useState(false);

  const kunder = useMemo(() => (svar.data ? berikaAlla(Array.isArray(svar.data) ? svar.data : [], new Date(nu)) : null), [svar.data, nu]);
  const sorterade = useMemo(() => (kunder ? iNamnordning(kunder, locale) : []), [kunder, locale]);
  const synliga = useMemo(() => sokKunder(sorterade, sok), [sorterade, sok]);
  const stat = useMemo(() => (kunder ? beraknaKundstatistik(kunder, new Date(nu)) : null), [kunder, nu]);
  const k = kunder ? kundtal(kunder, idag) : null;
  const tom = kunder != null && kunder.length === 0;
  const exempelrader = sorterade.filter((r) => r.ar_exempel).length;
  const paketvy = navpost("admin/paket");

  const dag = (v: string | null | undefined) => (v ? new Date(v).toLocaleDateString(locale === "sv" ? "sv-SE" : "en-GB", { timeZone: "Europe/Stockholm" }) : "–");
  const veckoetikett = (v: number) => (locale === "sv" ? `v.${v}` : `w.${v}`);

  /** Provperiodens text och ton (AD-035). */
  const provperiodstext = (r: BerikadTenant): { text: string; varning: boolean } | null => {
    const p = provperiod(r, idag);
    if (p.slag === "ingen") return null;
    if (p.slag === "slut") return { text: text({ sv: `Slut ${dag(p.datum)}`, en: `Ended ${dag(p.datum)}` }), varning: false };
    if (p.slag === "sista") return { text: text({ sv: "Sista dagen", en: "Last day" }), varning: true };
    if (p.slag === "veckor") return { text: text({ sv: `${p.veckor} veckor kvar`, en: `${p.veckor} weeks left` }), varning: false };
    return {
      text: p.dagar === 1 ? text({ sv: "1 dag kvar", en: "1 day left" }) : text({ sv: `${p.dagar} dagar kvar`, en: `${p.dagar} days left` }),
      varning: p.snart
    };
  };

  const markningar = (r: BerikadTenant) => (
    <>
      {/* Steg 7: backendens fält `testlage` avgör (TESTLAGE.md § 1.6); en testkund som startat provperioden märks inte. */}
      {iTestlage(r) ? <Badge variant="neutral" label={text({ sv: "Testläge", en: "Test mode" })} /> : null}
      {r.active === false ? <Badge variant="neutral" label={text({ sv: "Inaktiv", en: "Inactive" })} /> : null}
      {r.ar_exempel ? (
        <span title={a("exempeldataMarkning", locale)} className="shrink-0">
          <Badge variant="neutral" label={a("exempel", locale)} />
        </span>
      ) : null}
    </>
  );

  // Tillägg E: autopilotens läge per kund, backendens `autopilot.adminlage` i ord (lib/crm/adminkunder.ts).
  const AUTOPILOTPRICK = { pa: "bg-moss", vantar: "bg-ochre", av: "bg-ink/25", spegel: "bg-ink/25", okant: "bg-ink/25" } as const;
  const AUTOPILOTTITEL = {
    vantar: { sv: "På hos kunden, men LEADS_AUTOPILOT är av: inga körningar startar förrän den slås på.", en: "On for the customer, but LEADS_AUTOPILOT is off: no runs start until it is switched on." },
    spegel: { sv: "Den här miljön är en spegel av main: autopiloten startar inga körningar här. Main kör, och synken för över körningarna.", en: "This environment mirrors main: the autopilot starts no runs here. Main runs them, and the sync brings them over." }
  } as const;
  const autopilot = (r: BerikadTenant) => {
    const c = autopilotcell(r.autopilot);
    return (
      <span className="flex min-w-0 items-start gap-2" title={c.ton === "vantar" || c.ton === "spegel" ? text(AUTOPILOTTITEL[c.ton]) : undefined}>
        <span aria-hidden className={`mt-[0.4rem] size-2 shrink-0 rounded-full ${AUTOPILOTPRICK[c.ton]}`} />
        <span className="flex min-w-0 flex-col">
          <span className={c.ton === "av" || c.ton === "okant" || c.ton === "spegel" ? "text-ink-muted" : "font-semibold text-ink2"}>{text(c.text)}</span>
          {c.under ? <span className="truncate text-[0.8125rem] text-ink-muted">{text(c.under)}</span> : null}
        </span>
      </span>
    );
  };

  const siffra = (varde: React.ReactNode, under?: React.ReactNode, varning = false) => (
    <span className="flex flex-col items-end">
      <span className={varning ? "text-[0.875rem] font-semibold tabular-nums text-danger" : "text-[0.875rem] tabular-nums text-ink2"}>{varde}</span>
      {under ? <span className="text-[0.8125rem] tabular-nums text-ink-muted">{under}</span> : null}
    </span>
  );

  // Tabellen ryms okapad i bladet i 1440 (ui-gemensamt): sluggen och märkena står under namnet,
  // kund sedan och avtal delar cell, och Öppna är en ikonknapp. Kolumnerna med känt innehåll har
  // fast bredd som rymmer rubriken och det längsta värdet på båda språken.
  const kolumner: TableColumn<Rad>[] = [
    {
      key: "kund",
      header: <Kolumnrubrik ikon={Building2}>{a("kolKund", locale)}</Kolumnrubrik>,
      width: proportional(1, { minWidth: 190 }),
      renderCell: (r) => (
        <span className="flex min-w-0 flex-col items-start gap-0.5 py-1">
          <Postchip namn={r.name} href={kundvag(bas, r.id, "uppgifter")} label={text({ sv: `Öppna kunden ${r.name}`, en: `Open the customer ${r.name}` })} />
          <span className="flex max-w-full flex-wrap items-center gap-1.5 pl-8">
            {r.slug ? <span className="font-mono text-[0.8125rem] text-ink-muted">{r.slug}</span> : <span className="text-[0.8125rem] text-danger">{text({ sv: "slug saknas", en: "slug missing" })}</span>}
            {markningar(r)}
          </span>
        </span>
      )
    },
    {
      key: "sedan",
      header: <Kolumnrubrik ikon={CalendarCheck}>{a("kolKundSedan", locale)}</Kolumnrubrik>,
      width: pixel(144),
      renderCell: (r) => (
        <span className="flex flex-col">
          <span className="tabular-nums text-ink2">{dag(r.kund_sedan)}</span>
          <span className="text-[0.8125rem] tabular-nums text-ink-muted">
            {r.avtal_signerat ? text({ sv: `avtal ${dag(r.avtal_signerat)}`, en: `contract ${dag(r.avtal_signerat)}` }) : text({ sv: "inget avtal", en: "no contract" })}
          </span>
        </span>
      )
    },
    {
      key: "trial",
      header: <Kolumnrubrik ikon={CalendarClock}>{text({ sv: "Provperiod", en: "Trial" })}</Kolumnrubrik>,
      width: pixel(140),
      renderCell: (r) => {
        const p = provperiodstext(r);
        return p ? <span className={p.varning ? "font-semibold text-danger" : "text-ink2"}>{p.text}</span> : <span className="text-ink-muted">–</span>;
      }
    },
    { key: "arenden", align: "end", header: <Kolumnrubrik ikon={Inbox}>{a("kolArenden", locale)}</Kolumnrubrik>, width: pixel(100), renderCell: (r) => siffra(tal(r.tickets ?? 0)) },
    {
      key: "korningar",
      align: "end",
      header: <Kolumnrubrik ikon={Radar}>{a("kolKorningar", locale)}</Kolumnrubrik>,
      width: pixel(116),
      renderCell: (r) => siffra(tal(r.runs ?? 0), r.test_runs ? `+${tal(r.test_runs)} ${a("test", locale)}` : null)
    },
    {
      key: "autopilot",
      header: <Kolumnrubrik ikon={Bot}>{text({ sv: "Autopilot", en: "Autopilot" })}</Kolumnrubrik>,
      width: pixel(112),
      renderCell: (r) => autopilot(r)
    },
    { key: "fel", align: "end", header: <Kolumnrubrik ikon={AlertTriangle}>{a("kolFel", locale)}</Kolumnrubrik>, width: pixel(84), renderCell: (r) => siffra(tal(r.errors ?? 0), null, (r.errors ?? 0) > 0) },
    { key: "senast", header: <Kolumnrubrik ikon={Clock}>{a("kolSenastAktiv", locale)}</Kolumnrubrik>, width: pixel(128), renderCell: (r) => <span className="tabular-nums text-ink-muted">{dag(r.last_activity)}</span> },
    {
      key: "oppna",
      align: "end",
      header: <span className="sr-only">{text({ sv: "Öppna arbetsytan", en: "Open the workspace" })}</span>,
      width: pixel(56),
      renderCell: (r) => (r.slug ? <OppnaKund slug={r.slug} namn={r.name} ikon /> : null)
    }
  ];

  // Fördelningen (AD-033): kontoläge över alla rader, avtal och paket bara över de riktiga kunderna.
  const riktiga = kunder ? kunder.filter((r) => !iTestlage(r)) : [];
  const ringdelar = (): Ringdel[] => {
    if (!kunder || !k) return [];
    if (fordelning === "kontolage") {
      const lagen = kontolagen(kunder);
      return (Object.keys(KONTOLAGE) as Kontolage[]).map((l) => ({ nyckel: l, namn: KONTOLAGE[l].namn, antal: lagen[l], farg: KONTOLAGE[l].farg, ton: KONTOLAGE[l].ton }));
    }
    if (fordelning === "avtal") {
      return [
        { nyckel: "avtal", namn: { sv: "Avtal signerat", en: "Contract signed" }, antal: k.medAvtal, farg: "oklch(var(--moss))", ton: "mossa" },
        { nyckel: "trial", namn: { sv: "I provperiod", en: "On trial" }, antal: k.iTrial, farg: "oklch(var(--chart-blue))", ton: "bla" },
        { nyckel: "slut", namn: { sv: "Provperiod slut, inget avtal", en: "Trial ended, no contract" }, antal: k.trialSlut, farg: "oklch(var(--chart-ochre))", ton: "ockra" },
        { nyckel: "inget", namn: { sv: "Inget avtal, ingen provperiod", en: "No contract, no trial" }, antal: k.kunder - k.medAvtal - k.iTrial - k.trialSlut, farg: "oklch(var(--ink) / 0.3)", ton: null }
      ];
    }
    const per = new Map<string, number>();
    for (const r of riktiga) {
      const namn = paketForProdukter(r.products)?.namn ?? (r.products?.length ? "eget" : "inget");
      per.set(namn, (per.get(namn) ?? 0) + 1);
    }
    return [...per.entries()]
      .sort((x, y) => y[1] - x[1])
      .map(([namn, n], i) => ({
        nyckel: namn,
        namn: namn === "eget" ? { sv: "Eget urval", en: "Custom selection" } : namn === "inget" ? { sv: "Inget paket", en: "No plan" } : { sv: namn, en: namn },
        antal: n,
        farg: namn === "eget" || namn === "inget" ? "oklch(var(--ink) / 0.3)" : PAKETFARG[i % PAKETFARG.length].farg,
        ton: namn === "eget" || namn === "inget" ? null : PAKETFARG[i % PAKETFARG.length].ton
      }));
  };

  const trialer = kunder ? provperioder(kunder, idag) : [];

  const tabell = !kunder ? (
    <Radskelett antal={6} />
  ) : synliga.length === 0 ? (
    <EmptyState
      isCompact
      icon={<Icon icon={Search} size="lg" color="secondary" />}
      title={text({ sv: "Ingen kund matchar sökningen", en: "No customer matches the search" })}
      actions={<Button variant="secondary" label={text({ sv: "Rensa sökningen", en: "Clear the search" })} onClick={() => setSok("")} />}
    />
  ) : smal ? (
    <ul className="-mx-2 flex flex-col">
      {synliga.map((r) => {
        const p = provperiodstext(r);
        return (
          <Kortrad
            key={r.id}
            href={kundvag(bas, r.id, "uppgifter")}
            rubrik={r.name}
            under={[
              r.slug ?? a("saknas", locale),
              // Tillägg E: före datumen, så att raden aldrig klipper bort den.
              text(autopilotkort(r.autopilot)),
              text({ sv: `kund sedan ${dag(r.kund_sedan)}`, en: `customer since ${dag(r.kund_sedan)}` }),
              p?.text
            ].filter(Boolean).join(" · ")}
            ton={r.active === false ? "mineral" : (r.errors ?? 0) > 0 ? "fara" : "mossa"}
            slut={<span className="flex shrink-0 flex-wrap justify-end gap-1">{markningar(r)}</span>}
          />
        );
      })}
    </ul>
  ) : (
    <div className="crm-tabell crm-tabell-utan-val crm-tabellram">
      <Table<Rad> data={synliga as Rad[]} columns={kolumner} idKey="id" density="balanced" dividers="rows" hasHover textOverflow="truncate" />
    </div>
  );

  return (
    <Sida
      objekt="bolag"
      rubrik={text({ sv: "Kunder", en: "Customers" })}
      antal={kunder ? tal(kunder.length) : undefined}
      utfyllnad="sida"
      vyrad={
        <Vyval<"alla" | "paket">
          value="alla"
          onChange={(v) => v === "paket" && router.push(adress(bas, `admin/paket`))}
          label={text({ sv: "Visa", en: "Show" })}
          val={[
            { v: "alla", namn: text({ sv: "Alla kunder", en: "All customers" }), antal: kunder ? tal(kunder.length) : undefined },
            // Paket och avtal är en egen sida (steg 5.16): fliken står bara när den sidan finns i registret.
            ...(paketvy?.byggd ? [{ v: "paket" as const, namn: text({ sv: "Paket och avtal", en: "Plans and contracts" }) }] : [])
          ]}
        />
      }
      vyradHoger={
        <div className="min-w-0 flex-1 sm:w-[260px] sm:flex-none">
          <TextInput
            type="search"
            label={text({ sv: "Sök kund eller slug", en: "Search customer or slug" })}
            isLabelHidden
            placeholder={text({ sv: "Sök kund eller slug", en: "Search customer or slug" })}
            startIcon="search"
            hasClear
            value={sok}
            onChange={(v) => setSok(v)}
            width="100%"
            controlClassName="crm-sokfalt"
          />
        </div>
      }
    >
      <div className="flex flex-col gap-4 pt-2">
        {svar.fel && !svar.data ? (
          <Felruta fel={svar.fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={svar.igen} />} />
        ) : tom ? (
          // AD-030: en tom kundlista är bara tabellens tomläge.
          <div className="py-10">
            <EmptyState icon={<Icon icon={Users} size="lg" color="secondary" />} title={a("ingaRegistrerade", locale)} />
          </div>
        ) : (
          <>
            <Grid columns={{ minWidth: 420, max: 2, repeat: "fit" }} gap={4}>
              <Grid columns={{ minWidth: 190, max: 2, repeat: "fit" }} gap={4}>
                <Nyckeltalskort
                  etikett={text({ sv: "Kunder", en: "Customers" })}
                  varde={k ? k.kunder : null}
                  rad={k ? text({ sv: `${tal(k.medAvtal)} med avtal · ${tal(k.iTrial)} i provperiod`, en: `${tal(k.medAvtal)} with a contract · ${tal(k.iTrial)} on trial` }) : undefined}
                />
                <Nyckeltalskort
                  etikett={a("avtalAret", locale)}
                  varde={stat ? stat.avtal.aret : null}
                  rad={stat ? text({ sv: `${tal(stat.avtal.totalt)} totalt`, en: `${tal(stat.avtal.totalt)} in total` }) : undefined}
                />
              </Grid>
              <Grid columns={{ minWidth: 190, max: 2, repeat: "fit" }} gap={4}>
                <Nyckeltalskort
                  etikett={a("nyaKunder", locale)}
                  varde={stat ? stat.takt.senaste.kunder : null}
                  rad={text({ sv: "de senaste fyra veckorna", en: "the last four weeks" })}
                  jamforelse={stat ? (() => {
                    const p = forandring(stat.takt.senaste.kunder, stat.takt.foregaende.kunder);
                    return p == null ? null : { procent: p, battre: "upp" as const };
                  })() : null}
                />
                {/* Sidans enda framhävda ruta: provperioderna som slutar snart, och talet leder till listan. */}
                <Nyckeltalskort
                  framhavd={(k?.trialSnart ?? 0) > 0}
                  etikett={text({ sv: "Provperioder som slutar", en: "Trials ending" })}
                  varde={k ? k.trialSnart : null}
                  rad={text({ sv: "inom sju dagar, utan avtal", en: "within seven days, without a contract" })}
                  href="#provperioder"
                  label={text({ sv: `Provperioder som slutar inom sju dagar: ${k?.trialSnart ?? 0}. Gå till listan.`, en: `Trials ending within seven days: ${k?.trialSnart ?? 0}. Go to the list.` })}
                />
              </Grid>
            </Grid>

            <Panelkort
              id="alla-kunder"
              titel={text({ sv: "Alla kunder", en: "All customers" })}
              hoger={kunder ? <Badge variant="neutral" label={<span className="tabular-nums">{sok ? `${tal(synliga.length)} / ${tal(kunder.length)}` : tal(kunder.length)}</span>} /> : null}
              fot={
                exempelrader > 0
                  ? text({
                      sv: `${tal(exempelrader)} av ${tal(sorterade.length)} rader visar exempeldata och är märkta Exempel. Arbetsytorna finns men har ingen egen aktivitet, så talen är påhittade, härledda ur arbetsytans id och desamma vid varje laddning. Stäng av dem med NEXT_PUBLIC_ADMIN_EXEMPELDATA=av.`,
                      en: `${tal(exempelrader)} of ${tal(sorterade.length)} rows show example data and carry an Example tag. Those workspaces exist but have no activity of their own, so the figures are made up, derived from the workspace id and the same on every load. Turn them off with NEXT_PUBLIC_ADMIN_EXEMPELDATA=av.`
                    })
                  : text(ADMIN.kunderIngress)
              }
            >
              {kunder ? <Autopilotrad kunder={kunder} /> : null}
              {tabell}
            </Panelkort>

            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <Panelkort
                id="kunder-fordelning"
                titel={text({ sv: "Fördelning", en: "Breakdown" })}
                hoger={
                  <Selector
                    label={text({ sv: "Fördelning efter", en: "Breakdown by" })}
                    isLabelHidden
                    variant="ghost"
                    size="sm"
                    value={fordelning}
                    onChange={(v) => v && setFordelning(v as Fordelning)}
                    options={[
                      { value: "kontolage", label: text({ sv: "Kontoläge", en: "Account status" }) },
                      { value: "avtal", label: text({ sv: "Avtal och provperiod", en: "Contract and trial" }) },
                      { value: "paket", label: text({ sv: "Paket", en: "Plan" }) }
                    ]}
                  />
                }
                fot={
                  fordelning === "kontolage"
                    ? text({ sv: "Alla arbetsytor, testarbetsytorna för sig.", en: "All workspaces, the test workspaces on their own." })
                    : text({ sv: "Testarbetsytorna räknas inte.", en: "The test workspaces are not counted." })
                }
              >
                {kunder ? (
                  <Ringdiagram
                    delar={ringdelar()}
                    enhet={{ sv: "kunder", en: "customers" }}
                    enhetEtt={{ sv: "kund", en: "customer" }}
                    etikett={
                      fordelning === "kontolage"
                        ? { sv: "Kontoläge", en: "Account status" }
                        : fordelning === "avtal"
                          ? { sv: "Avtal och provperiod", en: "Contract and trial" }
                          : { sv: "Paket", en: "Plan" }
                    }
                    storlek={180}
                  />
                ) : (
                  <Skeleton width="100%" height={180} radius={3} />
                )}
              </Panelkort>

              <div id="provperioder" className="min-w-0 scroll-mt-4">
                <Panelkort
                  id="kunder-provperioder"
                  titel={text({ sv: "Provperioder", en: "Trials" })}
                  hoger={k ? <Badge variant="neutral" label={<span className="tabular-nums">{tal(k.iTrial)}</span>} /> : null}
                  fot={text({ sv: "Kunder utan avtal, den som slutar först överst. Slutade perioder står kvar i fyra veckor.", en: "Customers without a contract, the one ending first on top. Ended trials stay for four weeks." })}
                >
                  {!kunder ? (
                    <Radskelett antal={4} />
                  ) : trialer.length === 0 ? (
                    <EmptyState isCompact icon={<Icon icon={CalendarClock} size="lg" color="secondary" />} title={text({ sv: "Ingen kund är i provperiod just nu.", en: "No customer is on trial right now." })} />
                  ) : (
                    <ul className="-mx-2 flex flex-col">
                      {trialer.map((r) => {
                        const dagar = trialDagar(r.trial_slut as string, idag);
                        const p = provperiodstext(r);
                        return (
                          <Kortrad
                            key={r.id}
                            href={kundvag(bas, r.id, "uppgifter")}
                            rubrik={r.name}
                            under={text({ sv: `kund sedan ${dag(r.kund_sedan)}`, en: `customer since ${dag(r.kund_sedan)}` })}
                            slut={<span className="shrink-0"><Badge variant={provperiodston(dagar)} label={p?.text ?? "–"} /></span>}
                          />
                        );
                      })}
                    </ul>
                  )}
                </Panelkort>
              </div>

              <div className="min-w-0 lg:col-span-2">
                <Panelkort
                  id="kunder-kurva"
                  titel={text({ sv: "Nya kunder och signerade avtal", en: "New customers and signed contracts" })}
                  hoger={
                    <Button
                      size="sm"
                      variant="ghost"
                      label={veckotabell ? text({ sv: "Visa som diagram", en: "Show as chart" }) : a("visaSomTabell", locale)}
                      onClick={() => setVeckotabell((v) => !v)}
                    />
                  }
                  fot={
                    stat ? (
                      <div className="flex flex-col gap-3">
                        <p className="max-w-[80ch] text-[0.875rem] text-ink-muted">
                          {text({
                            sv: `${tal(stat.takt.senaste.kunder)} nya kunder och ${tal(stat.takt.senaste.avtal)} signerade avtal de senaste fyra veckorna, mot ${tal(stat.takt.foregaende.kunder)} respektive ${tal(stat.takt.foregaende.avtal)} de fyra veckorna före.`,
                            en: `${tal(stat.takt.senaste.kunder)} new customers and ${tal(stat.takt.senaste.avtal)} signed contracts in the last four weeks, against ${tal(stat.takt.foregaende.kunder)} and ${tal(stat.takt.foregaende.avtal)} in the four weeks before.`
                          })}
                          {stat.exempel > 0
                            ? ` ${
                                stat.exempel === 1
                                  ? text({ sv: "Talen och kurvan räknar med exempeldata från en kund, och dess datum är påhittade.", en: "The figures and the chart include example data from one customer, and its dates are made up." })
                                  : text({ sv: `Talen och kurvan räknar med exempeldata från ${tal(stat.exempel)} kunder, och deras datum är påhittade.`, en: `The figures and the chart include example data from ${tal(stat.exempel)} customers, and their dates are made up.` })
                              }`
                            : ""}
                        </p>
                        <dl className="grid grid-cols-2 gap-3 border-t border-ink/[0.08] pt-3 sm:grid-cols-4">
                          {(
                            [
                              ["idag", "avtalIdag", stat.avtal.idag],
                              ["veckan", "avtalVeckan", stat.avtal.veckan],
                              ["manaden", "avtalManaden", stat.avtal.manaden],
                              ["aret", "avtalAret", stat.avtal.aret]
                            ] as const
                          ).map(([id, nyckel, varde]) => (
                            <div key={id} className="min-w-0">
                              <dt className="text-[0.8125rem] text-ink-muted">{a(nyckel, locale)}</dt>
                              <dd className="crm-tal mt-1 text-[1.5rem] font-semibold leading-none tabular-nums text-ink">{tal(varde)}</dd>
                            </div>
                          ))}
                        </dl>
                      </div>
                    ) : undefined
                  }
                >
                  {!stat ? (
                    <Skeleton width="100%" height={220} radius={3} />
                  ) : veckotabell ? (
                    <div className="crm-tabell crm-tabell-utan-val crm-tabellram">
                      <Table<{ id: string; vecka: string; nya: number; avtal: number }>
                        data={stat.veckor.map((v, i) => ({ id: `${v.vecka}-${i}`, vecka: veckoetikett(v.vecka), nya: v.nyaKunder, avtal: v.avtal }))}
                        columns={[
                          { key: "vecka", header: <Kolumnrubrik ikon={CalendarCheck}>{a("vecka", locale)}</Kolumnrubrik>, width: proportional(1), renderCell: (r) => r.vecka },
                          { key: "nya", align: "end", header: <Kolumnrubrik ikon={Users}>{a("nyaKunder", locale)}</Kolumnrubrik>, width: proportional(1), renderCell: (r) => <span className="tabular-nums">{tal(r.nya)}</span> },
                          { key: "avtal", align: "end", header: <Kolumnrubrik ikon={FileSignature}>{a("signeradeAvtal", locale)}</Kolumnrubrik>, width: proportional(1), renderCell: (r) => <span className="tabular-nums">{tal(r.avtal)}</span> }
                        ]}
                        idKey="id"
                        density="compact"
                        dividers="rows"
                      />
                    </div>
                  ) : (
                    <Veckograf
                      veckor={stat.veckor.map((v) => ({ week: veckoetikett(v.vecka), nya_kunder: v.nyaKunder, avtal: v.avtal }))}
                      serier={[
                        { nyckel: "nya_kunder", namn: ADMIN.nyaKunder, farg: "oklch(var(--chart-blue))", ton: "bla" },
                        { nyckel: "avtal", namn: ADMIN.signeradeAvtal, farg: "oklch(var(--chart-ochre))", ton: "ockra" }
                      ]}
                      etikett={{ sv: "Nya kunder och signerade avtal per vecka, tolv veckor", en: "New customers and signed contracts per week, twelve weeks" }}
                    />
                  )}
                </Panelkort>
              </div>
            </div>
          </>
        )}
      </div>
    </Sida>
  );
}

/**
 * Tillägg E: vem får körningar nu, och vem får dem när `LEADS_AUTOPILOT` slås på. Står över
 * tabellen så att det syns innan miljöns lås ändras.
 */
function Autopilotrad({ kunder }: Readonly<{ kunder: readonly BerikadTenant[] }>) {
  const { text } = useLocale();
  const tal = useTal();
  const s = autopilotsummering(kunder);
  const vantar = s.narLasetSlasPa - s.nu;
  const kund = (n: number) => (n === 1 ? { sv: "1 kund", en: "1 customer" } : { sv: `${tal(n)} kunder`, en: `${tal(n)} customers` });
  // I en spegel (development) startar svepet inget: meningen säger det i stället för
  // "får körningar nu" (granskningen 2026-12-06).
  const delar: { sv: string; en: string }[] =
    s.spegel > 0 && s.nu === 0
      ? [
          {
            sv: `Autopiloten kör inte i den här miljön, som är en spegel av main: ${kund(s.spegel).sv} har den på och får sina körningar i main.`,
            en: `The autopilot does not run in this environment, which mirrors main: ${kund(s.spegel).en} have it on and get their runs in main.`
          }
        ]
      : [{ sv: `Autopiloten: ${kund(s.nu).sv} får körningar nu.`, en: `Autopilot: ${kund(s.nu).en} get runs now.` }];
  if (vantar > 0) {
    delar.push({
      sv: `${kund(vantar).sv} har den på men får inga förrän LEADS_AUTOPILOT=1.`,
      en: `${kund(vantar).en} have it on but get none until LEADS_AUTOPILOT=1.`
    });
  }
  if (s.okanda > 0) delar.push({ sv: `${kund(s.okanda).sv} gick inte att läsa.`, en: `${kund(s.okanda).en} could not be read.` });
  return (
    <p className="mb-3 flex items-start gap-2 text-[0.8125rem] text-ink-muted">
      <Bot aria-hidden className="mt-0.5 size-4 shrink-0" />
      <span>{delar.map((d) => text(d)).join(" ")}</span>
    </p>
  );
}
