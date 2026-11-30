"use client";

import { BookOpen, Inbox } from "lucide-react";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Grid } from "@astryxdesign/core/Grid";
import { Icon } from "@astryxdesign/core/Icon";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Veckograf } from "@/components/crm/app/diagram";
import { Nyckeltalskort, Panelkort } from "@/components/crm/app/kit";
import { Kortfel, Kortlank, Kortrad, Radskelett, forandring, useSvar, useTal } from "@/components/crm/app/oversiktdelar";
import { Sida } from "@/components/crm/app/Sida";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { irisAnrop } from "@/lib/crm/iris/anrop";
import { useLocale, type Localized } from "@/lib/i18n";

/** Svarets form (snajp-support/app/support_oversikt.py; samma som components/snajp/SupportOversikt.tsx). */
type Period = { inkomna: number; auto: number; godkant: number; manniska: number; vantar: number; svarstid_median: number | null; inom_timme: number | null; kb_traff: number | null };
type Svar = {
  period_dygn: number;
  veckor: { week: string; start: string; inkomna: number; besvarade: number; eskalerade: number; svarstid_median: number | null }[];
  nu: Period;
  forra: Period;
  kategorier: { id: string; antal: number; eskalerade: number }[];
  vantande: { antal: number; aldsta: string | null };
  kb_luckor: { antal: number; rader: { id: string; titel: string; created_at: string }[] };
  drift?: { korningar: number; tokens_in: number; tokens_out: number; cache: number; modell: string | null; kb_artiklar: number };
};
type Mejl = { id: string; subject: string | null; from_name: string | null; from_email: string; received_at: string; status: string; classification?: { category?: string | null } | null };

/** Kategoriernas namn (samma som dagens Kundtjänst › Översikt). Kundens egna kategorier står som de heter. */
const KATEGORI: Record<string, Localized> = {
  teknisk_support: { sv: "Teknisk support", en: "Technical support" },
  garanti: { sv: "Garanti", en: "Warranty" },
  leverans: { sv: "Leverans och frakt", en: "Delivery and shipping" },
  utbildning: { sv: "Utbildning och användarstöd", en: "Training and user help" },
  retur_reklamation: { sv: "Reklamation och retur", en: "Complaints and returns" },
  betalning: { sv: "Betalning och faktura", en: "Payment and invoices" },
  orderstatus: { sv: "Orderstatus", en: "Order status" },
  ovrigt: { sv: "Övrigt", en: "Other" },
  okand: { sv: "Ej klassad", en: "Not classified" }
};
const kategori = (id: string): Localized => {
  if (KATEGORI[id]) return KATEGORI[id];
  const namn = id.replace(/_/g, " ");
  const versal = namn.charAt(0).toUpperCase() + namn.slice(1);
  return { sv: versal, en: versal };
};

/** Ärendets läge i en mening, och prickens ton. */
const ARENDELAGE: Record<string, { namn: Localized; ton: "ockra" | "fara" | "mossa" | null }> = {
  awaiting_approval: { namn: { sv: "Svar väntar på ditt ja", en: "Reply waits for your yes" }, ton: "ockra" },
  escalated: { namn: { sv: "Lämnat till en människa", en: "Handed to a person" }, ton: "fara" },
  sent: { namn: { sv: "Besvarat", en: "Answered" }, ton: "mossa" },
  auto_sent: { namn: { sv: "Besvarat av agenten", en: "Answered by the agent" }, ton: "mossa" }
};

/**
 * Support-översikten (Antons beställning 2026-11-28): det viktigaste ur
 * kundtjänsten, i den nya formen. Beteendet följer dagens Kundtjänst › Översikt
 * (components/snajp/SupportOversikt.tsx): samma ändpunkt, samma period, och
 * jämförelsen mot perioden innan.
 *
 * Ärendena har ingen vy i det nya gränssnittet än (steg 5.7): raderna leder till
 * dagens ärendevy, och det står i raden. Driftens tal (körningar, tokens, modell)
 * visas bara för plattformsadmin, som i dag.
 *
 * `publikDemo` (/demo): dagens ärendevy är den riktiga arbetsytan, bakom
 * inloggning, så där står raderna och talet utan länk.
 */
export function SupportOversiktVy({ publikDemo = false }: Readonly<{ publikDemo?: boolean }>) {
  const { text, locale } = useLocale();
  const tal = useTal();
  const { isPlatformAdmin } = useDashboard();
  /** Dagens ärendevy och Lärande, eller ingenting i den publika demon. */
  const arenden = publikDemo ? undefined : "/dashboard/support";
  const larande = publikDemo ? undefined : "/dashboard/larande";
  const svar = useSvar<Svar>(() => irisAnrop<Svar>("/support/oversikt"));
  const inkorg = useSvar<Mejl[]>(async () => (await irisAnrop<{ emails?: Mejl[] }>("/inbox?limit=6")).emails ?? []);
  const s = svar.data;

  const besvarade = (p: Period) => p.auto + p.godkant;
  const andel = (p: Period) => (p.inkomna > 0 ? Math.round((besvarade(p) / p.inkomna) * 100) : null);
  const tid = (minuter: number | null) =>
    minuter == null
      ? "–"
      : minuter < 60
        ? `${Math.round(minuter)} min`
        : minuter < 1440
          ? `${(minuter / 60).toLocaleString(locale === "sv" ? "sv-SE" : "en-GB", { maximumFractionDigits: 1 })} ${text({ sv: "tim", en: "h" })}`
          : `${Math.round(minuter / 1440)} ${text({ sv: "dygn", en: "days" })}`;
  const aldst = (iso: string | null) => (iso ? tid((Date.now() - new Date(iso).getTime()) / 6e4) : null);
  const dygn = s?.period_dygn ?? 28;

  const forsta = andel(s?.nu ?? ({ inkomna: 0 } as Period));
  const forr = andel(s?.forra ?? ({ inkomna: 0 } as Period));
  const kategorier = [...(s?.kategorier ?? [])].sort((a, b) => b.antal - a.antal).slice(0, 7);
  const storst = kategorier[0]?.antal ?? 1;

  return (
    <Sida objekt="oversikt" rubrik={text({ sv: "Support-översikt", en: "Support overview" })} utfyllnad="sida">
      <div className="flex flex-col gap-4 pt-2">
        <Grid columns={{ minWidth: 420, max: 2, repeat: "fit" }} gap={4}>
          <Grid columns={{ minWidth: 150, max: 2, repeat: "fit" }} gap={4}>
            <Nyckeltalskort
              etikett={text({ sv: "Inkomna ärenden", en: "Incoming cases" })}
              varde={s ? s.nu.inkomna : null}
              rad={text({ sv: `senaste ${dygn} dygnen`, en: `last ${dygn} days` })}
              jamforelse={s ? (() => { const p = forandring(s.nu.inkomna, s.forra.inkomna); return p == null ? null : { procent: p, battre: "upp" as const }; })() : null}
            />
            <Nyckeltalskort
              etikett={text({ sv: "Besvarade av agenten", en: "Answered by the agent" })}
              varde={forsta != null ? text({ sv: `${forsta} %`, en: `${forsta}%` }) : s ? "–" : null}
              rad={s ? text({ sv: `${tal(besvarade(s.nu))} av ${tal(s.nu.inkomna)}, ${tal(s.nu.manniska)} till en människa`, en: `${tal(besvarade(s.nu))} of ${tal(s.nu.inkomna)}, ${tal(s.nu.manniska)} to a person` }) : undefined}
              jamforelse={forsta != null && forr != null ? { procent: forsta - forr, battre: "upp" } : null}
            />
          </Grid>
          <Grid columns={{ minWidth: 150, max: 2, repeat: "fit" }} gap={4}>
            <Nyckeltalskort
              etikett={text({ sv: "Svarstid, median", en: "Response time, median" })}
              varde={s ? tid(s.nu.svarstid_median) : null}
              rad={s?.nu.inom_timme != null ? text({ sv: `${Math.round(s.nu.inom_timme * 100)} % besvarade inom en timme`, en: `${Math.round(s.nu.inom_timme * 100)}% answered within an hour` }) : undefined}
              jamforelse={s ? (() => { const p = forandring(s.nu.svarstid_median, s.forra.svarstid_median); return p == null ? null : { procent: p, battre: "ned" as const }; })() : null}
            />
            {/* Sidans enda framhävda ruta: ärenden som väntar på en människa. */}
            <Nyckeltalskort
              framhavd={(s?.vantande.antal ?? 0) > 0}
              etikett={text({ sv: "Väntar på dig", en: "Waiting for you" })}
              varde={s ? s.vantande.antal : null}
              rad={
                s
                  ? s.vantande.antal > 0 && s.vantande.aldsta
                    ? text({ sv: `äldsta har väntat ${aldst(s.vantande.aldsta)}`, en: `the oldest has waited ${aldst(s.vantande.aldsta)}` })
                    : text({ sv: "inget väntar", en: "nothing is waiting" })
                  : undefined
              }
              href={arenden}
              label={arenden ? text({ sv: `Ärenden som väntar: ${s?.vantande.antal ?? 0}. Öppna ärendena i arbetsytan.`, en: `Cases waiting: ${s?.vantande.antal ?? 0}. Open the cases in the workspace.` }) : undefined}
            />
          </Grid>
        </Grid>

        {svar.fel && !s ? (
          <Panelkort titel={text({ sv: "Kundtjänsten", en: "Customer service" })}>
            <Kortfel igen={svar.igen} />
          </Panelkort>
        ) : null}

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <div className="min-w-0 lg:col-span-2">
            <Panelkort id="support-veckor" titel={text({ sv: "Inkomna och besvarade per vecka", en: "Received and answered per week" })}>
              {s ? (
                <Veckograf
                  veckor={s.veckor}
                  etikett={{ sv: "Inkomna och besvarade ärenden per vecka", en: "Received and answered cases per week" }}
                  serier={[
                    { nyckel: "inkomna", namn: { sv: "Inkomna", en: "Received" }, farg: "oklch(var(--chart-blue))", ton: "bla" },
                    { nyckel: "besvarade", namn: { sv: "Besvarade", en: "Answered" }, farg: "oklch(var(--moss))", ton: "mossa" }
                  ]}
                />
              ) : (
                <Skeleton width="100%" height={240} radius={3} />
              )}
            </Panelkort>
          </div>

          <Panelkort
            id="support-senaste"
            titel={text({ sv: "Senaste ärendena", en: "Latest cases" })}
            hoger={arenden ? <Kortlank label={text({ sv: "Alla ärenden", en: "All cases" })} href={arenden} /> : undefined}
            fot={
              arenden
                ? text({ sv: "Ärendena öppnas i arbetsytan tills de finns här.", en: "The cases open in the workspace until they are here." })
                : text({ sv: "Ärendena öppnas i arbetsytan, som inte ingår i demon.", en: "The cases open in the workspace, which is not part of the demo." })
            }
          >
            {inkorg.fel && !inkorg.data ? (
              <Kortfel igen={inkorg.igen} />
            ) : !inkorg.data ? (
              <Radskelett />
            ) : inkorg.data.length === 0 ? (
              <EmptyState isCompact icon={<Icon icon={Inbox} size="lg" color="secondary" />} title={text({ sv: "Inga ärenden än", en: "No cases yet" })} />
            ) : (
              <ul className="-mx-2 flex flex-col">
                {inkorg.data.map((m) => {
                  const l = ARENDELAGE[m.status];
                  const kat = m.classification?.category;
                  return (
                    <Kortrad
                      key={m.id}
                      href={arenden}
                      rubrik={m.subject ?? text({ sv: "Utan ämne", en: "No subject" })}
                      under={[l ? text(l.namn) : null, kat ? text(kategori(kat)) : null].filter(Boolean).join(" · ") || undefined}
                      ton={l?.ton ?? null}
                      tid={m.received_at}
                    />
                  );
                })}
              </ul>
            )}
          </Panelkort>

          <Panelkort id="support-kategorier" titel={text({ sv: "Vad kunderna frågar om", en: "What customers ask about" })} fot={text({ sv: `Senaste ${dygn} dygnen.`, en: `Last ${dygn} days.` })}>
            {!s ? (
              <Radskelett />
            ) : kategorier.length === 0 ? (
              <p className="text-[0.875rem] text-ink-muted">{text({ sv: "Inga ärenden under perioden.", en: "No cases in the period." })}</p>
            ) : (
              <ul className="flex flex-col gap-3.5">
                {kategorier.map((k) => (
                  <li key={k.id} className="grid grid-cols-[minmax(0,9.5rem)_1fr_2.5rem] items-center gap-3">
                    <span className="truncate text-[0.875rem] text-ink2">{text(kategori(k.id))}</span>
                    <span className="h-3 overflow-hidden rounded-full bg-ink/[0.06]" aria-hidden>
                      <span className="block h-full rounded-full" style={{ width: `${Math.max(4, (k.antal / storst) * 100)}%`, backgroundColor: "oklch(var(--chart-blue))" }} />
                    </span>
                    <span className="text-right text-[0.875rem] font-semibold tabular-nums text-ink">{tal(k.antal)}</span>
                  </li>
                ))}
              </ul>
            )}
          </Panelkort>

          <Panelkort
            id="support-luckor"
            titel={text({ sv: "Luckor i kunskapsbasen", en: "Gaps in the knowledge base" })}
            fot={text({ sv: "Frågor agenten inte kunde svara på. Ett förslag granskas i Lärande.", en: "Questions the agent could not answer. A suggestion is reviewed in Learning." })}
          >
            {!s ? (
              <Radskelett antal={3} />
            ) : s.kb_luckor.rader.length === 0 ? (
              <EmptyState isCompact icon={<Icon icon={BookOpen} size="lg" color="secondary" />} title={text({ sv: "Inga luckor just nu", en: "No gaps right now" })} />
            ) : (
              <ul className="-mx-2 flex flex-col">
                {s.kb_luckor.rader.slice(0, 5).map((r) => (
                  <Kortrad key={r.id} href={larande} rubrik={r.titel} ton="ockra" tid={r.created_at} />
                ))}
              </ul>
            )}
          </Panelkort>

          {isPlatformAdmin && s?.drift ? (
            <Panelkort id="support-drift" titel={text({ sv: "Driften", en: "Operations" })} fot={text({ sv: "Syns bara för Snajp-admin.", en: "Visible to Snajp admins only." })}>
              <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-[0.875rem]">
                <dt className="text-ink-muted">{text({ sv: "Körningar", en: "Runs" })}</dt>
                <dd className="text-right font-semibold tabular-nums text-ink">{tal(s.drift.korningar)}</dd>
                <dt className="text-ink-muted">{text({ sv: "Tokens in och ut", en: "Tokens in and out" })}</dt>
                <dd className="text-right tabular-nums text-ink">{`${tal(s.drift.tokens_in)} / ${tal(s.drift.tokens_out)}`}</dd>
                <dt className="text-ink-muted">{text({ sv: "Artiklar i kunskapsbasen", en: "Knowledge base articles" })}</dt>
                <dd className="text-right tabular-nums text-ink">{tal(s.drift.kb_artiklar)}</dd>
                <dt className="text-ink-muted">{text({ sv: "Modell", en: "Model" })}</dt>
                <dd className="truncate text-right text-ink">{s.drift.modell ?? "–"}</dd>
              </dl>
            </Panelkort>
          ) : null}
        </div>
      </div>
    </Sida>
  );
}
