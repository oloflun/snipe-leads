"use client";

import { useState } from "react";
import { BookOpen, FilePen, Inbox, Timer } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Grid } from "@astryxdesign/core/Grid";
import { Icon } from "@astryxdesign/core/Icon";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { kostnadUsd } from "@/components/admin/AgentAnvandning";
import { Ringdiagram, Veckograf } from "@/components/crm/app/diagram";
import { Nyckeltalskort, Panelkort } from "@/components/crm/app/kit";
import { Kortfel, Kortlank, Kortrad, Radskelett, forandring, useSvar, useTal } from "@/components/crm/app/oversiktdelar";
import { Sida } from "@/components/crm/app/Sida";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { irisAnrop } from "@/lib/crm/iris/anrop";
import { driftnyckeltal, eskaleradeFack, hanteringsdelar, kategorirader, svarsnyckeltal, svarstidsrader, type Period, type Supportoversikt as Svar } from "@/lib/crm/supportoversikt";
import { useLocale, type Localized } from "@/lib/i18n";

type Mejl = {
  id: string;
  subject: string | null;
  from_name: string | null;
  from_email: string;
  received_at: string;
  status: string;
  classification?: { category?: string | null } | null;
  draft?: { confidence?: number | null } | null;
};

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

/** Utkasten som väntar: så många hämtas, så många visas innan Visa alla (SU-057). */
const UTKAST_HAMTAS = 30;
const UTKAST_VISAS = 3;

/** En underrubrik i ett kort (samma som Iris översikt). */
function Underrubrik({ children }: Readonly<{ children: React.ReactNode }>) {
  return <h3 className="font-sans text-[0.8125rem] font-semibold tracking-normal text-ink-muted">{children}</h3>;
}

/**
 * Support-översikten (Antons beställning 2026-11-28): det viktigaste ur
 * kundtjänsten, i den nya formen. Beteendet följer dagens Kundtjänst › Översikt
 * (components/snajp/SupportOversikt.tsx): samma ändpunkter, samma period, och
 * jämförelsen mot perioden innan. Den bär allt dagens översikt bär (SU-050 till
 * SU-064); de nya korten står bredvid de godkända, och nya tal i de befintliga.
 *
 * Raderna, Väntar på dig och utkasten leder till Ärenden (steg 5.7, `?arende=<id>`
 * öppnar ärendet, `?status=` väljer urvalet). Ett utkast godkänns aldrig härifrån.
 * Driften visas bara för plattformsadmin i vyn admin, och dess fält läses bara
 * där (utom `drift.kb_artiklar`, som kunskapsbasens träffbild visar för alla).
 *
 * Luckorna leder till förslaget i Lärande (steg 5.11, `?forslag=<id>`), under samma
 * rot som vyn: i CRM:et, i förhandsvisningen och i den publika demon, där Lärande
 * finns med exempeldata som Ärenden.
 */
export function SupportOversiktVy({
  bas = "/crm"
}: Readonly<{
  /** Den publika demon (/demo). Sedan steg 5.11 skiljer inget: Lärande finns där med exempeldata. */
  publikDemo?: boolean;
  bas?: string;
}>) {
  const { text, locale } = useLocale();
  const tal = useTal();
  const { isPlatformAdmin, vy } = useDashboard();
  /** Ärenden (steg 5.7) och Lärande (steg 5.11), under samma rot som vyn. */
  const arenden = `${bas}/kundtjanst/arenden`;
  const larande = (id: string) => `${bas}/larande?forslag=${encodeURIComponent(id)}`;
  const svar = useSvar<Svar>(() => irisAnrop<Svar>("/support/oversikt"));
  const inkorg = useSvar<Mejl[]>(async () => (await irisAnrop<{ emails?: Mejl[] }>("/inbox?limit=6")).emails ?? []);
  const utkast = useSvar<Mejl[]>(async () => (await irisAnrop<{ emails?: Mejl[] }>(`/inbox?status=awaiting_approval&limit=${UTKAST_HAMTAS}`)).emails ?? []);
  const [allaUtkast, setAllaUtkast] = useState(false);
  const s = svar.data;
  // Som dagens Driftruta: bara plattformsadmin, och bara i adminens egen vy (inte i ett kundbesök eller demovyn).
  const visaDrift = isPlatformAdmin && vy === "admin";

  const besvarade = (p: Period) => p.auto + p.godkant;
  const andel = (p: Period) => (p.inkomna > 0 ? Math.round((besvarade(p) / p.inkomna) * 100) : null);
  const procent = (n: number | null | undefined) => (n == null ? "–" : text({ sv: `${Math.round(n * 100)} %`, en: `${Math.round(n * 100)}%` }));
  const decimal = (n: number | null, siffror = 1) => (n == null ? "–" : n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB", { maximumFractionDigits: siffror }));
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
  const kategorier = kategorirader(s?.kategorier ?? []);
  const storst = Math.max(1, ...kategorier.map((k) => k.antal));
  const eskalerade = eskaleradeFack(s?.kategorier ?? []);
  const nyckel = s ? svarsnyckeltal(s.nu) : null;
  const hinkar = svarstidsrader(s?.svarstider);
  const storstHink = Math.max(1, ...hinkar.rader.map((h) => h.antal));
  const utkastlista = utkast.data ?? [];
  const visadeUtkast = allaUtkast ? utkastlista : utkastlista.slice(0, UTKAST_VISAS);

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
              href={`${arenden}?status=awaiting_approval`}
              label={text({ sv: `Ärenden som väntar: ${s?.vantande.antal ?? 0}. Öppna dem i Ärenden.`, en: `Cases waiting: ${s?.vantande.antal ?? 0}. Open them in Cases.` })}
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
            <Panelkort
              id="support-veckor"
              titel={text({ sv: "Inkomna och besvarade per vecka", en: "Received and answered per week" })}
              fot={
                // SU-054: talen under grafen, som dagens Aktivitetsgraf.
                nyckel ? (
                  <dl className="grid grid-cols-1 gap-3 border-t border-ink/[0.08] pt-4 sm:grid-cols-3 sm:gap-4">
                    {[
                      { id: "frekvens", namn: text({ sv: "Svarsfrekvens", en: "Response rate" }), varde: procent(nyckel.frekvens) },
                      { id: "timme", namn: text({ sv: "Svar inom en timme", en: "Replied within an hour" }), varde: procent(nyckel.inomTimme) },
                      { id: "manniska", namn: text({ sv: "Till en människa", en: "To a person" }), varde: procent(nyckel.manniska) }
                    ].map((x) => (
                      <div key={x.id} className="flex items-baseline justify-between gap-3 sm:block">
                        <dt className="text-[0.8125rem] text-ink-muted">{x.namn}</dt>
                        <dd className="crm-tal text-[1.25rem] font-semibold tabular-nums text-ink sm:mt-1">{x.varde}</dd>
                      </div>
                    ))}
                  </dl>
                ) : undefined
              }
            >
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
            hoger={<Kortlank label={text({ sv: "Alla ärenden", en: "All cases" })} href={arenden} />}
            fot={text({ sv: "En rad öppnar ärendet i Ärenden.", en: "A row opens the case in Cases." })}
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
                      href={`${arenden}?arende=${encodeURIComponent(m.id)}`}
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
              <div className="flex flex-col gap-5">
                <ul className="flex flex-col gap-3.5">
                  {kategorier.map((k) => (
                    <li key={k.id} className="grid grid-cols-[minmax(0,9.5rem)_1fr_2.5rem] items-center gap-3">
                      <span className="truncate text-[0.875rem] text-ink2">{text(kategori(k.id))}</span>
                      <span className="h-3 overflow-hidden rounded-full bg-ink/[0.06]" aria-hidden>
                        <span
                          className="block h-full rounded-full"
                          style={{ width: `${Math.max(4, (k.antal / storst) * 100)}%`, backgroundColor: "oklch(var(--chart-blue))" }}
                        />
                      </span>
                      <span className="text-right text-[0.875rem] font-semibold tabular-nums text-ink">{tal(k.antal)}</span>
                    </li>
                  ))}
                </ul>
                {/* SU-062: hur många i facket som gick till en människa, bara när någon gjorde det. */}
                {eskalerade.total > 0 ? (
                  <div className="flex flex-col gap-2 border-t border-ink/[0.08] pt-4">
                    <Underrubrik>{text({ sv: "Till en människa, per fack", en: "To a person, by category" })}</Underrubrik>
                    <ul className="flex flex-col gap-2">
                      {eskalerade.rader.map((k) => (
                        <li key={k.id} className="grid grid-cols-[minmax(0,1fr)_2.5rem_3rem] items-center gap-3 text-[0.8125rem]">
                          <span className="truncate text-ink2">{text(kategori(k.id))}</span>
                          <span className="text-right font-semibold tabular-nums text-ink">{tal(k.eskalerade)}</span>
                          <span className="text-right tabular-nums text-ink-muted">{procent(k.andel)}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}
              </div>
            )}
          </Panelkort>

          <Panelkort
            id="support-luckor"
            titel={text({ sv: "Luckor i kunskapsbasen", en: "Gaps in the knowledge base" })}
            fot={text({ sv: "Frågor agenten inte kunde svara på. Ett förslag granskas i Lärande.", en: "Questions the agent could not answer. A suggestion is reviewed in Learning." })}
          >
            {!s ? (
              <Radskelett antal={3} />
            ) : (
              <div className="flex flex-col gap-4">
                {/* SU-060: kunskapsbasens träffbild. `drift.kb_artiklar` är det enda ur driften som alla ser. */}
                <div className="flex items-baseline gap-3">
                  <span className="crm-tal shrink-0 whitespace-nowrap text-[1.5rem] font-semibold leading-none tabular-nums text-ink">{procent(s.nu.kb_traff)}</span>
                  <span className="min-w-0 text-[0.8125rem] text-ink-muted">
                    {text({ sv: "av ärendena hittade minst en källa i kunskapsbasen", en: "of the cases found at least one source in the knowledge base" })}
                    {s.drift ? ` · ${s.drift.kb_artiklar === 1 ? text({ sv: "1 artikel", en: "1 article" }) : text({ sv: `${tal(s.drift.kb_artiklar)} artiklar`, en: `${tal(s.drift.kb_artiklar)} articles` })}` : ""}
                  </span>
                </div>
                <div className="border-t border-ink/[0.08] pt-3">
                  {s.kb_luckor.rader.length === 0 ? (
                    <EmptyState isCompact icon={<Icon icon={BookOpen} size="lg" color="secondary" />} title={text({ sv: "Inga luckor just nu", en: "No gaps right now" })} />
                  ) : (
                    <ul className="-mx-2 flex flex-col">
                      {s.kb_luckor.rader.slice(0, 5).map((r) => (
                        <Kortrad key={r.id} href={larande(r.id)} rubrik={r.titel} ton="ockra" tid={r.created_at} />
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            )}
          </Panelkort>

          {/* SU-057: utkasten som väntar. De godkänns i Ärenden, där hela ärendet står, aldrig härifrån. */}
          <Panelkort
            id="support-utkast"
            titel={text({ sv: "Utkast som väntar", en: "Drafts waiting" })}
            hoger={
              utkastlista.length > UTKAST_VISAS ? (
                <Button size="sm" variant="ghost" label={allaUtkast ? text({ sv: "Visa färre", en: "Show fewer" }) : text({ sv: `Visa alla ${utkastlista.length}`, en: `Show all ${utkastlista.length}` })} aria-expanded={allaUtkast} onClick={() => setAllaUtkast((x) => !x)} />
              ) : undefined
            }
            fot={text({ sv: "En rad öppnar ärendet i Ärenden, där svaret godkänns.", en: "A row opens the case in Cases, where the reply is approved." })}
          >
            {utkast.fel && !utkast.data ? (
              <Kortfel igen={utkast.igen} />
            ) : !utkast.data ? (
              <Radskelett antal={3} />
            ) : utkastlista.length === 0 ? (
              <EmptyState isCompact icon={<Icon icon={FilePen} size="lg" color="secondary" />} title={text({ sv: "Inga utkast väntar på dig", en: "No drafts are waiting for you" })} />
            ) : (
              <ul className="-mx-2 flex flex-col">
                {visadeUtkast.map((m) => {
                  const sakerhet = typeof m.draft?.confidence === "number" ? text({ sv: `säkerhet ${Math.round(m.draft.confidence * 100)} %`, en: `confidence ${Math.round(m.draft.confidence * 100)}%` }) : null;
                  return (
                    <Kortrad
                      key={m.id}
                      href={`${arenden}?arende=${encodeURIComponent(m.id)}`}
                      rubrik={m.subject || text({ sv: "Utan ämne", en: "No subject" })}
                      under={[m.from_name || m.from_email, sakerhet].filter(Boolean).join(" · ")}
                      ton="ockra"
                      tid={m.received_at}
                    />
                  );
                })}
              </ul>
            )}
          </Panelkort>

          {/* SU-055: hur ärendena besvarades. */}
          <Panelkort id="support-hantering" titel={text({ sv: "Hur ärendena besvarades", en: "How the cases were answered" })} fot={text({ sv: `Senaste ${dygn} dygnen.`, en: `Last ${dygn} days.` })}>
            {!s ? (
              <Skeleton width="100%" height={180} radius={3} />
            ) : s.nu.inkomna === 0 ? (
              <EmptyState isCompact icon={<Icon icon={Inbox} size="lg" color="secondary" />} title={text({ sv: "Inga ärenden under perioden", en: "No cases in the period" })} />
            ) : (
              <Ringdiagram
                delar={hanteringsdelar(s.nu)}
                enhet={{ sv: "ärenden", en: "cases" }}
                enhetEtt={{ sv: "ärende", en: "case" }}
                etikett={{ sv: "Hur ärendena besvarades", en: "How the cases were answered" }}
                storlek={180}
              />
            )}
          </Panelkort>

          {/* SU-058: svarstiderna, per besvarat ärende. */}
          <Panelkort id="support-svarstider" titel={text({ sv: "Svarstider", en: "Response times" })} fot={text({ sv: "Tid till första svaret, per besvarat ärende.", en: "Time to the first reply, per answered case." })}>
            {!s ? (
              <Radskelett antal={5} />
            ) : hinkar.total === 0 ? (
              <EmptyState isCompact icon={<Icon icon={Timer} size="lg" color="secondary" />} title={text({ sv: "Inga besvarade ärenden i perioden än", en: "No answered cases in the period yet" })} />
            ) : (
              <ul className="flex flex-col gap-3.5">
                {hinkar.rader.map((h) => (
                  <li key={h.id} className="grid grid-cols-[minmax(0,6.5rem)_1fr_2rem_2.5rem] items-center gap-2 sm:grid-cols-[minmax(0,8rem)_1fr_2.5rem_3rem] sm:gap-3">
                    <span className="truncate text-[0.875rem] text-ink2">{text(h.namn)}</span>
                    <span className="h-3 overflow-hidden rounded-full bg-ink/[0.06]" aria-hidden>
                      <span className="block h-full rounded-full" style={{ width: h.antal ? `${Math.max(4, (h.antal / storstHink) * 100)}%` : 0, backgroundColor: "oklch(var(--moss))" }} />
                    </span>
                    <span className="text-right text-[0.875rem] font-semibold tabular-nums text-ink">{tal(h.antal)}</span>
                    <span className="text-right text-[0.8125rem] tabular-nums text-ink-muted">{procent(h.andel)}</span>
                  </li>
                ))}
              </ul>
            )}
          </Panelkort>

          {visaDrift && s?.drift ? (
            <Panelkort id="support-drift" titel={text({ sv: "Driften", en: "Operations" })} fot={text({ sv: `Syns bara för Snajp-admin. Senaste ${dygn} dygnen.`, en: `Visible to Snajp admins only. Last ${dygn} days.` })}>
              {(() => {
                const usd = kostnadUsd(s.drift.tokens_in, s.drift.tokens_out);
                const d = driftnyckeltal(s.drift, s.nu.inkomna, usd);
                return (
                  <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-[0.875rem]">
                    <dt className="text-ink-muted">{text({ sv: "Körningar", en: "Runs" })}</dt>
                    <dd className="text-right font-semibold tabular-nums text-ink">{tal(s.drift.korningar)}</dd>
                    <dt className="text-ink-muted">{text({ sv: "Körningar per ärende", en: "Runs per case" })}</dt>
                    <dd className="text-right tabular-nums text-ink">{decimal(d.perArende)}</dd>
                    <dt className="text-ink-muted">{text({ sv: "Uppskattad kostnad", en: "Estimated cost" })}</dt>
                    <dd className="text-right tabular-nums text-ink">
                      {`$${usd.toFixed(2)}`}
                      {d.usdPerArende != null ? <span className="text-ink-muted">{text({ sv: ` ($${d.usdPerArende.toFixed(3)} per ärende)`, en: ` ($${d.usdPerArende.toFixed(3)} per case)` })}</span> : null}
                    </dd>
                    <dt className="text-ink-muted">{text({ sv: "Svar ur cachen", en: "Answers from cache" })}</dt>
                    <dd className="text-right tabular-nums text-ink">{procent(d.cacheAndel)}</dd>
                    <dt className="text-ink-muted">{text({ sv: "Tokens in och ut", en: "Tokens in and out" })}</dt>
                    <dd className="text-right tabular-nums text-ink">{`${tal(s.drift.tokens_in)} / ${tal(s.drift.tokens_out)}`}</dd>
                    <dt className="text-ink-muted">{text({ sv: "Artiklar i kunskapsbasen", en: "Knowledge base articles" })}</dt>
                    <dd className="text-right tabular-nums text-ink">{tal(s.drift.kb_artiklar)}</dd>
                    <dt className="text-ink-muted">{text({ sv: "Modell", en: "Model" })}</dt>
                    <dd className="truncate text-right text-ink">{s.drift.modell ?? "–"}</dd>
                  </dl>
                );
              })()}
            </Panelkort>
          ) : null}
        </div>
      </div>
    </Sida>
  );
}
