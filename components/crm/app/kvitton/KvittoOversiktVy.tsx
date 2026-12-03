"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { CheckCheck, Mail, Receipt, ScanLine } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Grid } from "@astryxdesign/core/Grid";
import { Icon } from "@astryxdesign/core/Icon";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Ringdiagram, Veckograf, type Ringdel } from "@/components/crm/app/diagram";
import { Nyckeltalskort, Panelkort } from "@/components/crm/app/kit";
import { Etikettal, Forbehall, Kvittostatus } from "@/components/crm/app/kvitton/delar";
import { KvittoPanel } from "@/components/crm/app/kvitton/KvittoPanel";
import { Kortfel, Kortlank, Kortrad, Radskelett, useTal } from "@/components/crm/app/oversiktdelar";
import { Felruta, Sida } from "@/components/crm/app/Sida";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { kvittoAnrop } from "@/lib/crm/kvittoanrop";
import {
  FLAGGOR,
  PRIORITERAD,
  STATUS,
  arIntakt,
  avlasning,
  berakna,
  bruttoOre,
  datumKort,
  forandring,
  helaKronor,
  idagLokalt,
  kallaText,
  kategoriAv,
  korthet,
  kronor,
  mandagar,
  momsPerSats,
  namnAv,
  obetalda,
  oreTillStrang,
  over,
  perKategori,
  radbelopp,
  senaste,
  sorteraGranska,
  statusAv,
  topplista,
  utanAnmarkning,
  type Kvitto,
  type Mejlkonto,
  type Statusnyckel
} from "@/lib/crm/kvitton";
import { useLocale, type Localized } from "@/lib/i18n";

const ORDNING_FARG = ["oklch(var(--chart-blue))", "oklch(var(--chart-ochre))", "oklch(var(--moss))", "oklch(var(--chart-ramp-3))", "oklch(var(--chart-ramp-5))"];
const ORDNING_TON = ["bla", "ockra", "mossa", null, null] as const;
const STATUSFARG: Record<Statusnyckel, string> = {
  klar: "oklch(var(--moss))",
  granska: "oklch(var(--chart-ochre))",
  hamta: "oklch(var(--chart-blue))",
  prioriterad: "oklch(var(--danger))"
};

/** En underrubrik i ett kort (samma som Support-översikten). */
function Underrubrik({ children }: Readonly<{ children: React.ReactNode }>) {
  return <h3 className="font-sans text-[0.8125rem] font-semibold tracking-normal text-ink-muted">{children}</h3>;
}

/**
 * Kvitton › Översikt (steg 5.13, KV-50 till KV-59, AD-138): dagens kvittoöversikt
 * (components/kvitton/KvittoOversikt.tsx) i CRM:ets översiktsform (DESIGN-CRM.md §
 * Översikterna): en rad om fyra nyckeltal, ett framhävt, och korten två i bredd.
 *
 * Allt räknas ur ETT svar, listan för tolv veckor (`GET /kvitton?fran=&till=`), plus
 * mejlkontot. Beloppen i ören, bara klara underlag bidrar (lib/crm/kvitton.ts). En rad
 * i Att granska eller Senaste underlagen öppnar underlagets panel här (`?kvitto=<id>`),
 * där det godkänns. Avläsningen visas bara för plattformsadmin.
 */
export function KvittoOversiktVy({ bas = "/dashboard" }: Readonly<{ bas?: string }>) {
  const { text, locale } = useLocale();
  const tal = useTal();
  const { isPlatformAdmin } = useDashboard();
  const router = useRouter();
  const vag = usePathname();
  const params = useSearchParams();
  const [idag] = useState(() => idagLokalt());
  const fran = mandagar(idag)[0];
  const [kvitton, setKvitton] = useState<Kvitto[] | null>(null);
  const [konto, setKonto] = useState<Mejlkonto | null>(null);
  const [fel, setFel] = useState<unknown>(null);
  const [allaGranska, setAllaGranska] = useState(false);
  const underlag = `${bas}/kvitton/underlag`;

  const ladda = useCallback(async () => {
    try {
      const [lista, k] = await Promise.all([
        kvittoAnrop<{ kvitton?: Kvitto[] }>(`?fran=${fran}&till=${idag}`),
        // Ett fel på kontoläsningen ger "ej kopplad", aldrig evig laddning (KV-50).
        kvittoAnrop<Mejlkonto>("/mejlkonto").catch(() => ({ kopplad: false }))
      ]);
      setKvitton(lista?.kvitton ?? []);
      setKonto(k ?? { kopplad: false });
      setFel(null);
    } catch (e) {
      setFel(e);
      setKonto((nu) => nu ?? { kopplad: false });
    }
  }, [fran, idag]);

  useEffect(() => {
    void ladda();
  }, [ladda]);

  const s = useMemo(() => (kvitton ? berakna(kvitton, idag) : null), [kvitton, idag]);

  // Panelen styrs av adressen.
  const valdId = params?.get("kvitto") ?? null;
  const vald = valdId ? (kvitton?.find((k) => k.id === valdId) ?? null) : null;
  const panel = (id: string | null) => {
    const q = new URLSearchParams(params?.toString() ?? "");
    if (id) q.set("kvitto", id);
    else q.delete("kvitto");
    const fraga = q.toString();
    return fraga ? `${vag}?${fraga}` : (vag ?? "");
  };

  const laddar = s == null;
  const granska = s ? sorteraGranska(s.granska) : [];
  const prioriterade = granska.filter((k) => k.granskningsstatus === PRIORITERAD).length;
  const momsnetto = s ? s.nu.utgaende - s.nu.ingaende : 0;
  const jamfor = (nu: number, forr: number, battre: "upp" | "ned") => {
    const p = forandring(nu, forr);
    return p == null ? null : { procent: p, battre };
  };
  const kategorier = s ? perKategori(s.period) : [];
  const moms = momsPerSats(s?.period ?? []);
  const storstMoms = Math.max(1, ...moms.rader.flatMap((r) => [r.ut, r.in]));
  const periodKvitton = s ? s.period.filter((k) => k.status === "klar" && !arIntakt(k)) : [];
  const storsta = periodKvitton.reduce<Kvitto | null>((a, k) => (!a || bruttoOre(k) > bruttoOre(a) ? k : a), null);
  const rena = utanAnmarkning(s?.period ?? []);
  const procent = (n: number | null) => (n == null ? "-" : text({ sv: `${Math.round(n * 100)} %`, en: `${Math.round(n * 100)}%` }));
  const harVeckor = s?.veckor.some((v) => v.underlag > 0) ?? false;
  const tusental = (n: number) => {
    if (Math.abs(n) < 1000) return tal(n);
    const t = (n / 1000).toLocaleString(locale === "sv" ? "sv-SE" : "en-GB", { maximumFractionDigits: 1 });
    return text({ sv: `${t} tkr`, en: `${t}k` });
  };

  const inUt: Ringdel[] = s
    ? [
        { nyckel: "in", namn: { sv: "Fakturerat", en: "Invoiced" }, antal: Math.round(s.nu.in / 100), farg: "oklch(var(--moss))", ton: "mossa" },
        { nyckel: "ut", namn: { sv: "Utlägg", en: "Expenses" }, antal: Math.round(s.nu.ut / 100), farg: "oklch(var(--chart-ochre))", ton: "ockra" }
      ]
    : [];
  const kategoridelar: Ringdel[] = kategorier.slice(0, 5).map((k, i) => ({ nyckel: k.nyckel, namn: k.etikett, antal: Math.round(k.ore / 100), farg: ORDNING_FARG[i], ton: ORDNING_TON[i] }));
  if (kategorier.length > 5) {
    kategoridelar.push({
      nyckel: "ovriga",
      namn: { sv: "Övriga kategorier", en: "Other categories" },
      antal: Math.round(kategorier.slice(5).reduce((a, k) => a + k.ore, 0) / 100),
      farg: "oklch(var(--ink-subtle))",
      ton: null
    });
  }
  const statusdelar: Ringdel[] = (["klar", "granska", "hamta", "prioriterad"] as Statusnyckel[]).map((n) => ({
    nyckel: n,
    namn: STATUS[n].namn,
    antal: s ? s.period.filter((k) => statusAv(k) === n).length : 0,
    farg: STATUSFARG[n],
    ton: STATUS[n].prick
  }));
  const kort = korthet(s ?? berakna([], idag));
  const obet = obetalda(kvitton ?? []);
  const klara = s?.klara ?? [];
  const kunder = topplista(klara.filter(arIntakt), 5);
  const leverantorer = topplista(klara.filter((k) => !arIntakt(k)), 8);
  const avl = avlasning(kvitton ?? []);
  const visadeGranska = allaGranska ? granska : granska.slice(0, 3);

  const rad = (k: Kvitto, lank = true) => (
    <Kortrad
      key={k.id}
      href={lank ? panel(k.id) : undefined}
      rubrik={text(namnAv(k))}
      under={[datumKort(k.datum, locale), text(kategoriAv(k)), text(kallaText(k.kalla))].join(" · ")}
      ton={STATUS[statusAv(k)].prick}
      slut={
        <span className="flex shrink-0 flex-col items-end gap-1 sm:flex-row sm:items-center sm:gap-3">
          <span className={`whitespace-nowrap text-[0.875rem] font-semibold tabular-nums ${arIntakt(k) ? "text-moss" : "text-ink"}`}>{radbelopp(k, locale)}</span>
          <Kvittostatus kvitto={k} />
        </span>
      }
    />
  );

  const topp = (rader: ReturnType<typeof topplista>, farg: string) => (
    <ul className="flex flex-col gap-3">
      {rader.map((r) => (
        <li key={r.namn}>
          <div className="flex items-baseline justify-between gap-4 text-[0.875rem]">
            <span className="min-w-0 truncate font-semibold text-ink">
              {r.namn}
              <span className="ml-1.5 text-[0.75rem] font-normal text-ink-muted">×{tal(r.antal)}</span>
            </span>
            <span className="shrink-0 tabular-nums text-ink">{helaKronor(r.ore, locale)}</span>
          </div>
          <span className="mt-1.5 block h-1.5 overflow-hidden rounded-full bg-ink/[0.06]" aria-hidden>
            <span className="block h-full rounded-full" style={{ width: `${Math.max(3, r.andel * 100)}%`, backgroundColor: farg }} />
          </span>
        </li>
      ))}
    </ul>
  );

  const forfallolista = (rubrik: Localized, rader: Kvitto[]) =>
    rader.length ? (
      <div className="flex flex-col gap-2">
        <Underrubrik>{text(rubrik)}</Underrubrik>
        <ul className="flex flex-col divide-y divide-ink/[0.08]">
          {rader.map((k) => (
            <li key={k.id} className="flex items-baseline justify-between gap-3 py-2 text-[0.8125rem]">
              <span className="min-w-0 truncate text-ink2">{k.motpart || k.filnamn}</span>
              <span className="shrink-0 tabular-nums text-ink-muted">
                {text({ sv: "förfaller", en: "due" })} {datumKort(k.forfallodatum, locale)}
              </span>
              <span className="w-24 shrink-0 text-right font-semibold tabular-nums text-ink">{kronor(k.brutto, locale)}</span>
            </li>
          ))}
        </ul>
      </div>
    ) : null;

  return (
    <Sida
      objekt="kvitton"
      rubrik={text({ sv: "Kvitto-översikt", en: "Receipts overview" })}
      utfyllnad="sida"
      atgarder={<Button variant="secondary" label={text({ sv: "Skanna och ladda upp", en: "Scan and upload" })} icon={<Icon icon={ScanLine} size="sm" />} href={underlag} />}
      vyrad={
        // KV-50: inkorgen överst, "…" medan den hämtas.
        <span className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-0.5 text-[0.875rem] leading-5 text-ink-muted">
          <Icon icon={Mail} size="sm" color="inherit" />
          {konto == null ? (
            <Skeleton width={180} height={10} radius="rounded" />
          ) : konto.kopplad ? (
            <>
              {text({ sv: "Kopplad inkorg:", en: "Connected mailbox:" })} <span className="font-semibold text-ink">{konto.adress}</span>
            </>
          ) : (
            text({ sv: "Ingen inkorg kopplad.", en: "No mailbox connected." })
          )}
        </span>
      }
    >
      <div className="flex flex-col gap-4 pt-2">
        {fel && !kvitton ? (
          // KV-59: en rad, sidan blir inte tom.
          <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void ladda()} />} />
        ) : null}

        <Grid columns={{ minWidth: 420, max: 2, repeat: "fit" }} gap={4}>
          <Grid columns={{ minWidth: 190, max: 2, repeat: "fit" }} gap={4}>
            <Nyckeltalskort
              etikett={text({ sv: "Fakturerat", en: "Invoiced" })}
              varde={s ? helaKronor(s.nu.in, locale) : null}
              laddar={laddar && !fel}
              rad={
                s
                  ? s.antalNu.fakturor === 1
                    ? text({ sv: "1 kundfaktura, 4 veckor", en: "1 customer invoice, 4 weeks" })
                    : text({ sv: `${tal(s.antalNu.fakturor)} kundfakturor, 4 veckor`, en: `${tal(s.antalNu.fakturor)} customer invoices, 4 weeks` })
                  : undefined
              }
              jamforelse={s ? jamfor(s.nu.in, s.forra.in, "upp") : null}
            />
            <Nyckeltalskort
              etikett={text({ sv: "Utlägg", en: "Expenses" })}
              varde={s ? helaKronor(s.nu.ut, locale) : null}
              laddar={laddar && !fel}
              rad={
                s
                  ? s.antalNu.kvitton === 1
                    ? text({ sv: "1 kvitto, 4 veckor", en: "1 receipt, 4 weeks" })
                    : text({ sv: `${tal(s.antalNu.kvitton)} kvitton, 4 veckor`, en: `${tal(s.antalNu.kvitton)} receipts, 4 weeks` })
                  : undefined
              }
              jamforelse={s ? jamfor(s.nu.ut, s.forra.ut, "ned") : null}
            />
          </Grid>
          <Grid columns={{ minWidth: 190, max: 2, repeat: "fit" }} gap={4}>
            <Nyckeltalskort
              etikett={text({ sv: "Moms, netto", en: "VAT, net" })}
              varde={s ? helaKronor(Math.abs(momsnetto), locale) : null}
              laddar={laddar && !fel}
              rad={momsnetto >= 0 ? text({ sv: "att betala in, senaste 4 veckorna", en: "to pay, last 4 weeks" }) : text({ sv: "att få tillbaka, senaste 4 veckorna", en: "to reclaim, last 4 weeks" })}
            />
            {/* Sidans enda framhävda ruta: det som väntar på ett ja. Leder till listan med samma tolv veckor. */}
            <Nyckeltalskort
              framhavd={granska.length > 0}
              etikett={text({ sv: "Att granska", en: "To review" })}
              varde={s ? granska.length : null}
              laddar={laddar && !fel}
              rad={
                prioriterade === 1
                  ? text({ sv: "väntar på ditt ja · 1 prioriterad", en: "waiting for your yes · 1 priority" })
                  : prioriterade > 1
                    ? text({ sv: `väntar på ditt ja · ${tal(prioriterade)} prioriterade`, en: `waiting for your yes · ${tal(prioriterade)} priority` })
                    : text({ sv: "väntar på ditt ja", en: "waiting for your yes" })
              }
              href={`${underlag}?urval=granska&fran=${fran}&till=${idag}`}
              label={text({ sv: `Att granska: ${granska.length}. Öppna dem i Kvitton.`, en: `To review: ${granska.length}. Open them in Receipts.` })}
            />
          </Grid>
        </Grid>

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <div className="min-w-0 lg:col-span-2">
            <Panelkort
              id="kvitto-veckor"
              titel={text({ sv: "In och ut per vecka", en: "In and out per week" })}
              hoger={<span className="text-[0.8125rem] text-ink-muted">{text({ sv: "Tolv veckor, klara underlag", en: "Twelve weeks, approved documents" })}</span>}
              fot={
                s && harVeckor ? (
                  <dl className="grid grid-cols-1 gap-3 border-t border-ink/[0.08] pt-4 sm:grid-cols-3 sm:gap-4">
                    <Etikettal etikett={text({ sv: "Överskott exkl. moms, 4 veckor", en: "Surplus excl. VAT, 4 weeks" })} varde={helaKronor(over(s.nu), locale)} under={text({ sv: "fakturerat minus utlägg", en: "invoiced minus expenses" })} />
                    <Etikettal etikett={text({ sv: "Största utlägget", en: "Largest expense" })} varde={storsta ? helaKronor(bruttoOre(storsta), locale) : "-"} under={storsta?.motpart ?? null} />
                    <Etikettal etikett={text({ sv: "Lästa utan anmärkning", en: "Read without issues" })} varde={procent(rena.andel)} under={rena.av ? text({ sv: `${tal(rena.rena)} av ${tal(rena.av)}`, en: `${tal(rena.rena)} of ${tal(rena.av)}` }) : null} />
                  </dl>
                ) : undefined
              }
            >
              {!s ? (
                fel ? <Kortfel igen={() => void ladda()} /> : <Skeleton width="100%" height={240} radius={3} />
              ) : !harVeckor ? (
                <EmptyState isCompact icon={<Icon icon={Receipt} size="lg" color="secondary" />} title={text({ sv: "Inga underlag att visa än", en: "No documents to show yet" })} />
              ) : (
                <Veckograf
                  veckor={s.veckor}
                  etikett={{ sv: "Fakturerat och utlägg per vecka, kronor", en: "Invoiced and expenses per week, SEK" }}
                  // Kronorna kapades på 36 px: tusental som "10 tkr", och axeln får plats för det.
                  axel={{ bredd: 56, format: tusental }}
                  serier={[
                    { nyckel: "intakter", namn: { sv: "Fakturerat, kr", en: "Invoiced, SEK" }, farg: "oklch(var(--chart-blue))", ton: "bla" },
                    { nyckel: "utlagg", namn: { sv: "Utlägg, kr", en: "Expenses, SEK" }, farg: "oklch(var(--chart-ochre))", ton: "ockra" }
                  ]}
                />
              )}
            </Panelkort>
          </div>

          {/* KV-54: de mest angelägna först; en rad öppnar panelen, där underlaget godkänns. */}
          <Panelkort
            id="kvitto-granska"
            titel={granska.length ? text({ sv: `Att granska (${tal(granska.length)})`, en: `To review (${tal(granska.length)})` }) : text({ sv: "Att granska", en: "To review" })}
            hoger={
              granska.length > 3 ? (
                <Button size="sm" variant="ghost" aria-expanded={allaGranska} label={allaGranska ? text({ sv: "Visa färre", en: "Show fewer" }) : text({ sv: `Visa alla ${tal(granska.length)}`, en: `Show all ${tal(granska.length)}` })} onClick={() => setAllaGranska((a) => !a)} />
              ) : undefined
            }
            fot={text({ sv: "En rad öppnar underlaget, där det godkänns.", en: "A row opens the document, where it is approved." })}
          >
            {!s ? (
              fel ? <Kortfel igen={() => void ladda()} /> : <Radskelett antal={3} />
            ) : granska.length === 0 ? (
              <EmptyState isCompact icon={<Icon icon={CheckCheck} size="lg" color="secondary" />} title={text({ sv: "Inget väntar på dig. Allt är avläst.", en: "Nothing is waiting for you. Everything has been read." })} />
            ) : (
              <ul className="-mx-2 flex flex-col">{visadeGranska.map((k) => rad(k))}</ul>
            )}
          </Panelkort>

          {/* KV-55: underlag till momsdeklarationen. */}
          <Panelkort
            id="kvitto-moms"
            titel={text({ sv: "Moms per sats", en: "VAT by rate" })}
            fot={text({ sv: "Utgående moms på fakturorna och ingående på kvittona, senaste fyra veckorna. Underlag till momsdeklarationen, stäm av med din redovisningskonsult.", en: "Output VAT on invoices and input VAT on receipts, last four weeks. A basis for your VAT return; check it with your accountant." })}
          >
            {!s ? (
              fel ? <Kortfel igen={() => void ladda()} /> : <Radskelett antal={4} />
            ) : (
              <div className="flex flex-col gap-4">
                <ul className="flex flex-wrap gap-x-5 gap-y-1 text-[0.8125rem] text-ink2" aria-hidden>
                  <li className="flex items-center gap-2">
                    <span className="size-2.5 rounded-full" style={{ backgroundColor: "oklch(var(--chart-blue))" }} />
                    {text({ sv: "Utgående moms", en: "Output VAT" })}
                  </li>
                  <li className="flex items-center gap-2">
                    <span className="size-2.5 rounded-full" style={{ backgroundColor: "oklch(var(--chart-ochre))" }} />
                    {text({ sv: "Ingående moms", en: "Input VAT" })}
                  </li>
                </ul>
                <ul className="flex flex-col gap-3">
                  {moms.rader.map((r) => (
                    <li key={r.sats} className="grid grid-cols-[3rem_1fr_auto] items-center gap-x-3 gap-y-1 text-[0.8125rem]">
                      <span className="row-span-2 tabular-nums text-ink2">{r.etikett}</span>
                      <span className="h-2 overflow-hidden rounded-full bg-ink/[0.06]" aria-hidden>
                        <span className="block h-full rounded-full" style={{ width: `${(r.ut / storstMoms) * 100}%`, backgroundColor: "oklch(var(--chart-blue))" }} />
                      </span>
                      <span className="text-right tabular-nums text-ink">
                        <span className="sr-only">{text({ sv: "Utgående moms ", en: "Output VAT " })}</span>
                        {helaKronor(r.ut, locale)}
                      </span>
                      <span className="h-2 overflow-hidden rounded-full bg-ink/[0.06]" aria-hidden>
                        <span className="block h-full rounded-full" style={{ width: `${(r.in / storstMoms) * 100}%`, backgroundColor: "oklch(var(--chart-ochre))" }} />
                      </span>
                      <span className="text-right tabular-nums text-ink-muted">
                        <span className="sr-only">{text({ sv: "Ingående moms ", en: "Input VAT " })}</span>
                        {helaKronor(r.in, locale)}
                      </span>
                    </li>
                  ))}
                </ul>
                <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 border-t border-ink/[0.08] pt-3 text-[0.875rem]">
                  <dt className="text-ink-muted">{text({ sv: "Utgående moms", en: "Output VAT" })}</dt>
                  <dd className="text-right tabular-nums text-ink">{kronor(oreTillStrang(moms.utgaende), locale)}</dd>
                  <dt className="text-ink-muted">{text({ sv: "Ingående moms", en: "Input VAT" })}</dt>
                  <dd className="text-right tabular-nums text-ink">−{kronor(oreTillStrang(moms.ingaende), locale)}</dd>
                  <dt className="font-semibold text-ink">{moms.netto >= 0 ? text({ sv: "Att betala in", en: "To pay" }) : text({ sv: "Att få tillbaka", en: "To reclaim" })}</dt>
                  <dd className="text-right font-semibold tabular-nums text-ink">{kronor(oreTillStrang(Math.abs(moms.netto)), locale)}</dd>
                </dl>
              </div>
            )}
          </Panelkort>

          {/* KV-53: tre fördelningar för de senaste fyra veckorna. Överskottet står under veckografen, inte en gång till här. */}
          <Panelkort id="kvitto-inut" titel={text({ sv: "Pengar in och ut", en: "Money in and out" })} fot={text({ sv: "Klara underlag, senaste fyra veckorna, kronor.", en: "Approved documents, last four weeks, SEK." })}>
            {!s ? (
              fel ? <Kortfel igen={() => void ladda()} /> : <Skeleton width="100%" height={180} radius={3} />
            ) : s.nu.in + s.nu.ut === 0 ? (
              <EmptyState isCompact icon={<Icon icon={Receipt} size="lg" color="secondary" />} title={text({ sv: "Inga klara underlag de senaste fyra veckorna", en: "No approved documents in the last four weeks" })} />
            ) : (
              <Ringdiagram delar={inUt} enhet={{ sv: "kr", en: "SEK" }} etikett={{ sv: "Pengar in och ut", en: "Money in and out" }} storlek={180} utanMitt />
            )}
          </Panelkort>

          <Panelkort id="kvitto-kategori" titel={text({ sv: "Utlägg per kategori", en: "Expenses by category" })} fot={text({ sv: "De fem största kategorierna, senaste fyra veckorna, kronor.", en: "The five largest categories, last four weeks, SEK." })}>
            {!s ? (
              fel ? <Kortfel igen={() => void ladda()} /> : <Skeleton width="100%" height={180} radius={3} />
            ) : kategoridelar.length === 0 ? (
              <EmptyState isCompact icon={<Icon icon={Receipt} size="lg" color="secondary" />} title={text({ sv: "Inga klara utlägg de senaste fyra veckorna", en: "No approved expenses in the last four weeks" })} />
            ) : (
              <Ringdiagram delar={kategoridelar} enhet={{ sv: "kr", en: "SEK" }} etikett={{ sv: "Utlägg per kategori", en: "Expenses by category" }} storlek={180} />
            )}
          </Panelkort>

          <Panelkort id="kvitto-granskning" titel={text({ sv: "Granskning", en: "Review" })} fot={text({ sv: "Underlagen de senaste fyra veckorna, efter status.", en: "The documents in the last four weeks, by status." })}>
            {!s ? (
              fel ? <Kortfel igen={() => void ladda()} /> : <Skeleton width="100%" height={180} radius={3} />
            ) : s.period.length === 0 ? (
              <EmptyState isCompact icon={<Icon icon={Receipt} size="lg" color="secondary" />} title={text({ sv: "Inga underlag de senaste fyra veckorna", en: "No documents in the last four weeks" })} />
            ) : (
              <Ringdiagram delar={statusdelar} enhet={{ sv: "underlag", en: "documents" }} enhetEtt={{ sv: "underlag", en: "document" }} etikett={{ sv: "Granskning", en: "Review" }} storlek={180} />
            )}
          </Panelkort>

          {/* KV-56: de femton senaste, med status i samma färger som i listan. */}
          <Panelkort id="kvitto-senaste" titel={text({ sv: "Senaste underlagen", en: "Latest documents" })} hoger={<Kortlank label={text({ sv: "Alla underlag", en: "All documents" })} href={underlag} />} fot={text({ sv: "Kvitton och kundfakturor. En rad öppnar underlaget.", en: "Receipts and customer invoices. A row opens the document." })}>
            {!kvitton ? (
              fel ? <Kortfel igen={() => void ladda()} /> : <Radskelett />
            ) : kvitton.length === 0 ? (
              <EmptyState isCompact icon={<Icon icon={Receipt} size="lg" color="secondary" />} title={text({ sv: "Inga underlag än", en: "No documents yet" })} actions={<Button size="sm" variant="secondary" label={text({ sv: "Skanna och ladda upp", en: "Scan and upload" })} href={underlag} />} />
            ) : (
              <ul className="-mx-2 flex max-h-[28rem] flex-col overflow-y-auto">{senaste(kvitton).map((k) => rad(k))}</ul>
            )}
          </Panelkort>

          {/* KV-57: vart pengarna gick och varifrån de kom, med en kort text byggd i kod. */}
          <Panelkort id="kvitto-motparter" titel={text({ sv: "Kunder och leverantörer", en: "Customers and suppliers" })} fot={text({ sv: "Klara underlag, senaste tolv veckorna.", en: "Approved documents, last twelve weeks." })}>
            {!s ? (
              fel ? <Kortfel igen={() => void ladda()} /> : <Radskelett />
            ) : (
              <div className="flex flex-col gap-5">
                {kort ? (
                  <div className="crm-kallkort rounded-[12px] px-3.5 py-3">
                    <Underrubrik>{text({ sv: "I korthet", en: "In short" })}</Underrubrik>
                    <p className="mt-1 text-[0.875rem] leading-6 text-ink2">{text(kort)}</p>
                  </div>
                ) : null}
                {kunder.length ? (
                  <div className="flex flex-col gap-2">
                    <Underrubrik>{text({ sv: "Kunder", en: "Customers" })}</Underrubrik>
                    {topp(kunder, "oklch(var(--moss))")}
                  </div>
                ) : null}
                {leverantorer.length ? (
                  <div className="flex flex-col gap-2">
                    <Underrubrik>{text({ sv: "Leverantörer", en: "Suppliers" })}</Underrubrik>
                    {topp(leverantorer, "oklch(var(--chart-blue))")}
                  </div>
                ) : null}
                {forfallolista({ sv: "Obetalda kundfakturor", en: "Unpaid customer invoices" }, obet.filter(arIntakt))}
                {forfallolista({ sv: "Obetalda leverantörsfakturor", en: "Unpaid supplier invoices" }, obet.filter((k) => !arIntakt(k)))}
                {!kort && !kunder.length && !leverantorer.length && !obet.length ? (
                  <p className="text-[0.875rem] text-ink-muted">{text({ sv: "Inga klara underlag än.", en: "No approved documents yet." })}</p>
                ) : null}
              </div>
            )}
          </Panelkort>

          {/* KV-58, AD-138: hur väl agenten läser. Bara plattformsadmin; kvittona är vilande och bara admin når dem i dag. */}
          {isPlatformAdmin && kvitton ? (
            <Panelkort id="kvitto-avlasning" titel={text({ sv: "Avläsning", en: "Reading" })} fot={text({ sv: "Syns bara för Snajp-admin. Hur ofta agenten läser underlagen utan hjälp och vad som stoppar den, tolv veckor.", en: "Visible to Snajp admins only. How often the agent reads documents unaided and what stops it, twelve weeks." })}>
              <div className="flex flex-col gap-5">
                <dl className="grid grid-cols-2 gap-x-6 gap-y-4">
                  <Etikettal etikett={text({ sv: "Lästa utan anmärkning", en: "Read without issues" })} varde={procent(avl.andel)} under={text({ sv: `${tal(avl.rena)} av ${tal(avl.av)}`, en: `${tal(avl.rena)} of ${tal(avl.av)}` })} />
                  <Etikettal etikett={text({ sv: "Mejl / uppladdat", en: "Email / uploaded" })} varde={`${tal(avl.mejl)} / ${tal(avl.uppladdat)}`} />
                  <Etikettal etikett={text({ sv: "Kvitton utan kategori", en: "Receipts, no category" })} varde={tal(avl.utanKategori)} />
                  <Etikettal etikett={text({ sv: "Utan momssats", en: "No VAT rate" })} varde={tal(avl.utanMoms)} />
                  <Etikettal etikett={text({ sv: "Utan datum", en: "No date" })} varde={tal(avl.utanDatum)} />
                </dl>
                <div className="flex flex-col gap-2 border-t border-ink/[0.08] pt-4">
                  <Underrubrik>{text({ sv: "Vanligaste flaggorna", en: "Most common flags" })}</Underrubrik>
                  {avl.flaggor.length === 0 ? (
                    <p className="text-[0.875rem] text-ink-muted">{text({ sv: "Inga flaggor de senaste tolv veckorna.", en: "No flags in the last twelve weeks." })}</p>
                  ) : (
                    <ul className="flex flex-col gap-1.5">
                      {avl.flaggor.map((f) => (
                        <li key={f.flagga} className="grid grid-cols-[minmax(0,1fr)_2.5rem_3rem] items-center gap-3 text-[0.8125rem]">
                          <span className="truncate text-ink2">{FLAGGOR[f.flagga] ? text(FLAGGOR[f.flagga]) : f.flagga}</span>
                          <span className="text-right font-semibold tabular-nums text-ink">{tal(f.antal)}</span>
                          <span className="text-right tabular-nums text-ink-muted">{procent(f.andel)}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            </Panelkort>
          ) : null}
        </div>

        <Forbehall />
      </div>

      <KvittoPanel kvitto={vald} stang={() => router.replace(panel(null), { scroll: false })} andrat={ladda} />
    </Sida>
  );
}
