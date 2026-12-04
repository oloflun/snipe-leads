"use client";

/**
 * Översikternas diagram (DESIGN-CRM.md § Översikterna): ringen och veckografen,
 * delade av den totala översikten, Leads-översikten och Support-översikten, så
 * att tipset, förklaringen och färgerna beter sig likadant överallt.
 *
 * Tipset ligger alltid överst och ringens mittetikett tonas bort medan det
 * visas (Antons punkt 1, 2026-11-28: texten hamnade bakom diagrammet). Färg
 * bara ur tokens. Varje serie står också i förklaringen med sitt tal, så att
 * färgen aldrig bär betydelsen ensam.
 */

import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip as DiagramTips, XAxis, YAxis } from "recharts";
import { Prick, type Ton } from "@/components/crm/app/kit";
import { useLocale, type Localized } from "@/lib/i18n";

/** Tipsets ruta: papper, hårlinje och en mjuk skugga, ovanpå allt i diagrammet. */
const TIPSRUTA =
  "rounded-[10px] bg-paper px-3 py-2 text-[0.8125rem] text-ink shadow-[0_0_0_1px_oklch(var(--ink)/0.1),0_8px_24px_oklch(var(--seal)/0.1)]";
const TIPSLAGER = { zIndex: 5, outline: "none" } as const;

/** `fler`: delens antal är ett tak (svaret gav inte fler), och talet står med plustecken ("50+"), liksom totalen. */
export type Ringdel = { nyckel: string; namn: Localized; antal: number; farg: string; ton: Ton | "fara" | null; fler?: boolean };

/**
 * Ringen: delarna runt om, totalen i mitten, förklaringen bredvid (under på
 * telefon). `enhet` är det som räknas i flertal ("bolag", "leads") och
 * `enhetEtt` samma sak i ental ("lead", "körning"), för talet 1 i mitten och i
 * tipset. `totalt` är talet i mitten när det är fler än delarnas summa
 * (privatpersoner har ingen sektor men räknas i registret): då säger ringen samma
 * tal som nyckeltalet bredvid.
 *
 * `utanMitt` döljer talet i mitten. Använd den på den andra ringen i ett kort som
 * räknar samma poster en gång till (leadsen per status och per kontaktväg), så att
 * samma total inte står två gånger.
 */
export function Ringdiagram({
  delar,
  enhet,
  etikett,
  enhetEtt,
  totalt: helt,
  storlek = 200,
  utanMitt = false
}: Readonly<{ delar: Ringdel[]; enhet: Localized; enhetEtt?: Localized; etikett: Localized; totalt?: number; storlek?: number; utanMitt?: boolean }>) {
  const { text, locale } = useLocale();
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");
  const [aktiv, setAktiv] = useState(false);
  const synliga = delar.filter((d) => d.antal > 0);
  const totalt = Math.max(helt ?? 0, synliga.reduce((s, d) => s + d.antal, 0));
  const andel = (n: number) => (totalt > 0 ? Math.round((n / totalt) * 100) : 0);
  const plus = (d: { fler?: boolean }) => (d.fler ? "+" : "");
  const totalPlus = synliga.some((d) => d.fler) ? "+" : "";
  const beskrivning = synliga.map((d) => `${text(d.namn)} ${d.antal}${plus(d)}`).join(", ");
  const inre = Math.round(storlek * 0.34);
  const enheten = (n: number) => text(n === 1 && enhetEtt ? enhetEtt : enhet);

  return (
    <div className="flex flex-col items-center gap-5 sm:flex-row sm:items-center sm:gap-8">
      <figure
        className="relative shrink-0"
        style={{ width: storlek, height: storlek }}
        role="img"
        aria-label={`${text(etikett)}: ${tal(totalt)}${totalPlus} ${enheten(totalt)}, ${beskrivning}`}
      >
        <PieChart width={storlek} height={storlek} onMouseLeave={() => setAktiv(false)}>
          <Pie
            data={synliga}
            dataKey="antal"
            nameKey="nyckel"
            cx="50%"
            cy="50%"
            innerRadius={inre}
            outerRadius={storlek / 2}
            paddingAngle={synliga.length > 1 ? 2 : 0}
            cornerRadius={6}
            startAngle={90}
            endAngle={-270}
            stroke="none"
            isAnimationActive={false}
            onMouseEnter={() => setAktiv(true)}
            onMouseLeave={() => setAktiv(false)}
          >
            {synliga.map((d) => (
              <Cell key={d.nyckel} style={{ fill: d.farg, outline: "none" }} />
            ))}
          </Pie>
          <DiagramTips
            cursor={false}
            wrapperStyle={TIPSLAGER}
            allowEscapeViewBox={{ x: true, y: true }}
            content={({ active, payload }) => {
              const rad = active ? (payload?.[0]?.payload as Ringdel | undefined) : undefined;
              if (!rad) return null;
              return (
                <div className={TIPSRUTA}>
                  <span className="flex items-center gap-2 whitespace-nowrap">
                    <Prick ton={rad.ton} />
                    <span className="font-semibold">{text(rad.namn)}</span>
                  </span>
                  <span className="mt-0.5 block whitespace-nowrap tabular-nums text-ink-muted">
                    {`${tal(rad.antal)}${plus(rad)} ${enheten(rad.antal)}, ${text({ sv: `${andel(rad.antal)} %`, en: `${andel(rad.antal)}%` })}`}
                  </span>
                </div>
              );
            }}
          />
        </PieChart>
        {utanMitt ? null : (
          <figcaption
            className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center transition-opacity duration-150"
            style={{ opacity: aktiv ? 0 : 1 }}
            aria-hidden
          >
            <span className="crm-tal text-[2rem] leading-none text-ink">{`${tal(totalt)}${totalPlus}`}</span>
            <span className="mt-1 text-[0.8125rem] text-ink-muted">{enheten(totalt)}</span>
          </figcaption>
        )}
      </figure>
      <ul className="grid w-full grid-cols-[auto_1fr_auto_auto] items-center gap-x-3 gap-y-2.5 text-[0.875rem] sm:w-auto sm:min-w-[14rem]">
        {synliga.map((d) => (
          <li key={d.nyckel} className="contents">
            <span aria-hidden className="size-2.5 rounded-full" style={{ backgroundColor: d.farg }} />
            <span className="text-ink2">{text(d.namn)}</span>
            <span className="text-right font-semibold tabular-nums text-ink">{`${tal(d.antal)}${plus(d)}`}</span>
            <span className="w-10 text-right tabular-nums text-ink-muted">{text({ sv: `${andel(d.antal)} %`, en: `${andel(d.antal)}%` })}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export type Veckoserie = { nyckel: string; namn: Localized; farg: string; ton: Ton };

/**
 * Veckografen: två serier som staplar bredvid varandra per vecka, en axel.
 * Förklaringen står överst med periodens summa per serie.
 *
 * `axel` (steg 5.13) ger y-axeln en egen bredd och ett eget format, för tal som inte
 * ryms på 36 px (kronor: "10 tkr"). Tipset och förklaringen visar alltid hela talet.
 */
export function Veckograf({
  veckor,
  serier,
  etikett,
  hojd = 220,
  axel
}: Readonly<{
  veckor: ({ week: string } & Record<string, number | string | null | undefined>)[];
  serier: Veckoserie[];
  etikett: Localized;
  hojd?: number;
  axel?: { bredd?: number; format?: (n: number) => string };
}>) {
  const { text, locale } = useLocale();
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");
  const varde = (v: unknown) => (typeof v === "number" ? v : 0);
  const summa = (nyckel: string) => veckor.reduce((s, v) => s + varde(v[nyckel]), 0);
  const beskrivning = serier.map((s) => `${text(s.namn)} ${tal(summa(s.nyckel))}`).join(", ");

  return (
    <figure className="flex flex-col gap-3" role="img" aria-label={`${text(etikett)}: ${beskrivning}`}>
      <ul className="flex flex-wrap items-center gap-x-5 gap-y-1 text-[0.8125rem]" aria-hidden>
        {serier.map((s) => (
          <li key={s.nyckel} className="flex items-center gap-2">
            <span className="size-2.5 rounded-full" style={{ backgroundColor: s.farg }} />
            <span className="text-ink2">{text(s.namn)}</span>
            <span className="font-semibold tabular-nums text-ink">{tal(summa(s.nyckel))}</span>
          </li>
        ))}
      </ul>
      <div style={{ height: hojd }} aria-hidden>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={veckor} barGap={2} barCategoryGap="22%" margin={{ top: 6, right: 4, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke="oklch(var(--ink) / 0.08)" />
            <XAxis dataKey="week" tickLine={false} axisLine={false} tick={{ fill: "oklch(var(--ink-muted))", fontSize: 12 }} interval="preserveStartEnd" minTickGap={12} />
            <YAxis tickLine={false} axisLine={false} allowDecimals={false} tick={{ fill: "oklch(var(--ink-muted))", fontSize: 12 }} width={axel?.bredd ?? 36} tickFormatter={axel?.format} />
            <DiagramTips
              cursor={{ fill: "oklch(var(--ink) / 0.05)", radius: 6 }}
              wrapperStyle={TIPSLAGER}
              content={({ active, payload, label }) => {
                if (!active || !payload?.length) return null;
                return (
                  <div className={TIPSRUTA}>
                    <span className="block font-semibold">{label}</span>
                    {serier.map((s) => {
                      const rad = payload.find((p) => p.dataKey === s.nyckel);
                      return (
                        <span key={s.nyckel} className="mt-0.5 flex items-center gap-2 whitespace-nowrap tabular-nums text-ink-muted">
                          <Prick ton={s.ton} />
                          {`${text(s.namn)}: ${tal(varde(rad?.value))}`}
                        </span>
                      );
                    })}
                  </div>
                );
              }}
            />
            {serier.map((s) => (
              <Bar key={s.nyckel} dataKey={s.nyckel} fill={s.farg} radius={[4, 4, 0, 0]} maxBarSize={14} isAnimationActive={false} />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>
    </figure>
  );
}
