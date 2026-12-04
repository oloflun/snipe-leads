"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import NextLink from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { CalendarCheck, CalendarDays, ChevronLeft, ChevronRight, ListTodo, MessagesSquare, PhoneCall, Target, type LucideIcon } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { IconButton } from "@astryxdesign/core/IconButton";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Objektikon, Prick, Vyval, useSmal, type Ton } from "@/components/crm/app/kit";
import { Felruta, Sida } from "@/components/crm/app/Sida";
import { idagLokalt } from "@/lib/crm/api";
import { irisAnrop } from "@/lib/crm/iris/anrop";
import {
  STANDARDZON,
  TYPNAMN,
  arDag,
  dagnamn,
  flytta,
  intervall,
  intervallnamn,
  klockslag,
  lageUr,
  manadsnamn,
  manadsrutnat,
  perDag,
  postHref,
  rubrikform,
  veckodag,
  type Kalenderlage,
  type Kalenderpost,
  type Kalendersvar,
  type Kalendertyp
} from "@/lib/crm/kalender";
import { MOTES_FORM, type MotesForm } from "@/lib/leads/mote";
import { useLocale, type Localized } from "@/lib/i18n";

/** Ikon och ton per slag av post, så att mötet och uppgiften skiljs åt i en blick. */
const UTSEENDE: Record<Kalendertyp, { ikon: LucideIcon; ton: Ton }> = {
  mote: { ikon: CalendarCheck, ton: "ockra" },
  uppgift: { ikon: ListTodo, ton: "mineral" },
  irisuppgift: { ikon: Target, ton: "bla" },
  aterkom: { ikon: MessagesSquare, ton: "sigill" },
  samtal: { ikon: PhoneCall, ton: "mossa" }
};

const VECKODAGAR: Localized[] = [
  { sv: "mån", en: "Mon" },
  { sv: "tis", en: "Tue" },
  { sv: "ons", en: "Wed" },
  { sv: "tor", en: "Thu" },
  { sv: "fre", en: "Fri" },
  { sv: "lör", en: "Sat" },
  { sv: "sön", en: "Sun" }
];

/** Så många poster en dag i Månad visar innan den säger "N till". */
const PER_RUTA = 3;

/**
 * Kalendern (planen 2026-12-04, del H): möten, uppgifter med tid, återkomdatum
 * och ringlistans återkomster på samma tidslinje. Läsande: ett klick på en post
 * öppnar den befintliga panelen där posten bor (tråden, leadet, uppgiften), med
 * dagens adressparametrar. Två lägen: Lista, dag för dag i fjorton dagar (förval
 * på telefon), och Månad. Läget och dagen står i adressen (`?lage=`, `?dag=`),
 * så att de står kvar efter en omladdning.
 *
 * Syns för den som har Leads eller tillägget Snajp CRM (antagande 10). Vad som
 * står beror på samma sak: utan tillägget inga CRM-uppgifter, utan Leads inga
 * möten. Servern avgör (`GET /api/kalender`), vyn visar det den får.
 */
export function KalenderVy({ bas = "/dashboard" }: Readonly<{ bas?: string }>) {
  const { text, locale } = useLocale();
  const smal = useSmal();
  const params = useSearchParams();
  const router = useRouter();
  const vag = usePathname();
  const idag = idagLokalt();
  const lage = lageUr(params?.get("lage"), smal);
  const dagParam = params?.get("dag");
  const dag = arDag(dagParam) ? dagParam : idag;
  const { fran, till } = intervall(lage, dag);

  const svar = useKalender(fran, till);
  const zon = svar.data?.tidszon ?? STANDARDZON;
  const dagar = useMemo(() => perDag(svar.data?.poster ?? [], zon), [svar.data, zon]);

  const satt = (andring: { lage?: Kalenderlage; dag?: string }) => {
    const q = new URLSearchParams(params?.toString() ?? "");
    if (andring.lage) q.set("lage", andring.lage);
    if (andring.dag) {
      if (andring.dag === idag) q.delete("dag");
      else q.set("dag", andring.dag);
    }
    const fraga = q.toString();
    router.replace(fraga ? `${vag}?${fraga}` : (vag ?? ""), { scroll: false });
  };

  const period = rubrikform(lage === "manad" ? manadsnamn(dag, locale) : intervallnamn(fran, till, locale));
  const bakat = lage === "manad" ? text({ sv: "Förra månaden", en: "Previous month" }) : text({ sv: "Två veckor bakåt", en: "Two weeks back" });
  const framat = lage === "manad" ? text({ sv: "Nästa månad", en: "Next month" }) : text({ sv: "Två veckor framåt", en: "Two weeks ahead" });
  const visarIdag = lage === "manad" ? dag.slice(0, 7) === idag.slice(0, 7) : dag === idag;

  return (
    <Sida
      objekt="kalender"
      rubrik={text({ sv: "Kalender", en: "Calendar" })}
      utfyllnad="sida"
      vyrad={
        <Vyval
          value={lage}
          onChange={(v) => satt({ lage: v })}
          label={text({ sv: "Visa kalendern som", en: "Show the calendar as" })}
          val={[
            { v: "lista", namn: text({ sv: "Lista", en: "List" }) },
            { v: "manad", namn: text({ sv: "Månad", en: "Month" }) }
          ]}
        />
      }
      vyradHoger={
        <div className="flex w-full items-center gap-1 sm:w-auto">
          <IconButton label={bakat} tooltip={bakat} variant="ghost" icon={<Icon icon={ChevronLeft} size="sm" />} onClick={() => satt({ dag: flytta(lage, dag, -1) })} />
          <span className="min-w-0 flex-1 truncate text-center text-[0.875rem] font-semibold text-ink sm:min-w-[11rem] sm:flex-none" aria-live="polite">
            {period}
          </span>
          <IconButton label={framat} tooltip={framat} variant="ghost" icon={<Icon icon={ChevronRight} size="sm" />} onClick={() => satt({ dag: flytta(lage, dag, 1) })} />
          <Button variant="secondary" size="sm" label={text({ sv: "I dag", en: "Today" })} isDisabled={visarIdag} onClick={() => satt({ dag: idag })} />
        </div>
      }
    >
      <div className="pt-4">
        {svar.fel && !svar.data ? (
          <Felruta fel={svar.fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={svar.igen} />} />
        ) : !svar.data ? (
          <Kalenderskelett lage={lage} />
        ) : lage === "manad" ? (
          <Manad dag={dag} idag={idag} dagar={dagar} zon={zon} bas={bas} visaDag={(d) => satt({ lage: "lista", dag: d })} />
        ) : (
          <Lista fran={fran} till={till} idag={idag} dagar={dagar} zon={zon} bas={bas} />
        )}
      </div>
    </Sida>
  );
}

/**
 * Kalenderns poster för intervallet. Ett nytt intervall visar skelett tills det kommit: det förra
 * intervallets poster står inte kvar under fel rubrik. Ett svar som kommer efter att intervallet
 * bytts igen kastas.
 */
function useKalender(fran: string, till: string): { data: Kalendersvar | null; fel: unknown; igen: () => void } {
  const [lage, setLage] = useState<{ nyckel: string; data: Kalendersvar | null; fel: unknown }>({ nyckel: "", data: null, fel: null });
  const [omgang, setOmgang] = useState(0);
  const nyckel = `${fran}/${till}`;
  useEffect(() => {
    let aktuell = true;
    irisAnrop<Kalendersvar>(`/kalender?${new URLSearchParams({ fran, till })}`)
      .then((data) => aktuell && setLage({ nyckel, data, fel: null }))
      .catch((fel) => aktuell && setLage({ nyckel, data: null, fel }));
    return () => {
      aktuell = false;
    };
  }, [fran, till, nyckel, omgang]);
  const igen = useCallback(() => setOmgang((n) => n + 1), []);
  return lage.nyckel === nyckel ? { data: lage.data, fel: lage.fel, igen } : { data: null, fel: null, igen };
}

/** Raden under rubriken: typen, formen för ett möte, och den som står under posten. */
function underrad(p: Kalenderpost, text: (l: Localized) => string): string {
  const delar = [text(TYPNAMN[p.typ])];
  if (p.typ === "mote" && p.detalj.form && p.detalj.form !== "oklar") delar.push(text(MOTES_FORM[p.detalj.form as MotesForm]));
  if (p.under) delar.push(p.under);
  return delar.join(" · ");
}

function Postrad({ post, zon, bas }: Readonly<{ post: Kalenderpost; zon: string; bas: string }>) {
  const { text, locale } = useLocale();
  const href = postHref(post, bas);
  const u = UTSEENDE[post.typ];
  const tid = klockslag(post, zon, locale) ?? text({ sv: "Hela dagen", en: "All day" });
  const innehall = (
    <>
      <span className="w-[5.5rem] shrink-0 whitespace-nowrap text-[0.8125rem] tabular-nums text-ink2">{tid}</span>
      <Objektikon ikon={u.ikon} ton={u.ton} storlek={24} />
      <span className="flex min-w-0 flex-1 flex-col">
        <span className="truncate text-[0.875rem] font-semibold text-ink">{post.rubrik ?? text({ sv: "Utan namn", en: "Untitled" })}</span>
        <span className="line-clamp-2 text-[0.8125rem] text-ink-muted">{underrad(post, text)}</span>
      </span>
    </>
  );
  return (
    <li>
      {href ? (
        <NextLink href={href} className="crm-synkrad flex min-h-11 items-center gap-3 rounded-[10px] px-2 py-2 no-underline">
          {innehall}
        </NextLink>
      ) : (
        <div className="flex min-h-11 items-center gap-3 px-2 py-2">{innehall}</div>
      )}
    </li>
  );
}

/** Lista: dag för dag, bara de dagar som har något. Dagens dag står alltid, så att man ser var man är. */
function Lista({ fran, till, idag, dagar, zon, bas }: Readonly<{ fran: string; till: string; idag: string; dagar: Map<string, Kalenderpost[]>; zon: string; bas: string }>) {
  const { text, locale } = useLocale();
  const visade = [...dagar.keys()].filter((d) => d >= fran && d <= till).sort();
  if (visade.length === 0) {
    return (
      <Card padding={5} className="crm-kort">
        <EmptyState
          isCompact
          icon={<Icon icon={CalendarDays} size="lg" color="secondary" />}
          title={text({ sv: "Inget i kalendern de här dagarna", en: "Nothing in the calendar these days" })}
          description={text({
            sv: "Möten, uppgifter med en dag och dagar att återkomma på hamnar här.",
            en: "Meetings, tasks with a date and days to get back on show up here."
          })}
        />
      </Card>
    );
  }
  return (
    <div className="flex flex-col gap-4">
      {visade.map((d) => (
        <Card key={d} padding={5} className="crm-kort">
          <section aria-labelledby={`kalender-${d}`} className="flex flex-col gap-2">
            <h2 id={`kalender-${d}`} className="flex items-baseline gap-2 font-sans text-[0.9375rem] font-semibold tracking-normal text-ink">
              {rubrikform(dagnamn(d, locale))}
              {d === idag ? <span className="text-[0.8125rem] font-medium text-ink-muted">{text({ sv: "I dag", en: "Today" })}</span> : null}
            </h2>
            <ul className="-mx-2 flex flex-col">
              {(dagar.get(d) ?? []).map((p) => (
                <Postrad key={p.id} post={p} zon={zon} bas={bas} />
              ))}
            </ul>
          </section>
        </Card>
      ))}
    </div>
  );
}

/** Månad: veckorna i ett rutnät, måndag först. En dag med fler poster än som ryms säger hur många till och öppnar dagen i Lista. */
function Manad({
  dag,
  idag,
  dagar,
  zon,
  bas,
  visaDag
}: Readonly<{ dag: string; idag: string; dagar: Map<string, Kalenderpost[]>; zon: string; bas: string; visaDag: (d: string) => void }>) {
  const { text, locale } = useLocale();
  const smal = useSmal();
  const manad = dag.slice(0, 7);
  const veckor = manadsrutnat(dag);
  const tom = veckor.every((v) => v.every((d) => !(dagar.get(d)?.length)));
  return (
    <div className="flex flex-col gap-4">
      <Card padding={0} className="crm-kort overflow-hidden">
        <table className="crm-manad w-full table-fixed border-collapse">
          <caption className="sr-only">{manadsnamn(dag, locale)}</caption>
          <thead>
            <tr>
              {VECKODAGAR.map((v, i) => (
                <th key={i} scope="col" className="border-b border-ink/[0.08] px-2 py-2 text-left text-[0.75rem] font-medium text-ink-muted">
                  {text(v)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {veckor.map((v) => (
              <tr key={v[0]}>
                {v.map((d) => {
                  const poster = dagar.get(d) ?? [];
                  const utanfor = d.slice(0, 7) !== manad;
                  const helg = veckodag(d) >= 5;
                  return (
                    <td key={d} className={`h-24 border-b border-r border-ink/[0.06] p-1 align-top last:border-r-0 sm:h-28 sm:p-1.5 ${helg || utanfor ? "bg-ink/[0.025]" : ""}`}>
                      <div className="flex h-full min-w-0 flex-col gap-1">
                        <span
                          className={`inline-flex h-6 min-w-6 items-center justify-center self-start rounded-full px-1 text-[0.75rem] tabular-nums ${d === idag ? "bg-ink font-semibold text-paper" : utanfor ? "text-ink-muted" : "text-ink2"}`}
                          aria-label={dagnamn(d, locale)}
                        >
                          {Number(d.slice(8))}
                        </span>
                        {smal ? (
                          poster.length > 0 ? (
                            <button type="button" onClick={() => visaDag(d)} className="crm-synkrad flex flex-wrap gap-0.5 rounded-[6px] p-0.5" aria-label={text({ sv: `${poster.length} i kalendern ${dagnamn(d, "sv")}. Visa dagen.`, en: `${poster.length} in the calendar on ${dagnamn(d, "en")}. Show the day.` })}>
                              {poster.slice(0, 4).map((p) => (
                                <Prick key={p.id} ton={UTSEENDE[p.typ].ton} />
                              ))}
                            </button>
                          ) : null
                        ) : (
                          <ul className="flex min-w-0 flex-col gap-0.5">
                            {poster.slice(0, PER_RUTA).map((p) => {
                              const href = postHref(p, bas);
                              const tid = klockslag({ ...p, slut: null }, zon, locale);
                              const etikett = `${tid ? `${tid} ` : ""}${p.rubrik ?? text({ sv: "Utan namn", en: "Untitled" })}`;
                              const titel = `${etikett} · ${underrad(p, text)}`;
                              const klass = `crm-platta crm-kalenderpost flex min-w-0 items-center gap-1 rounded-[6px] px-1 py-0.5 text-[0.75rem] no-underline crm-ton-${UTSEENDE[p.typ].ton}`;
                              const innehall = (
                                <>
                                  <Icon icon={UTSEENDE[p.typ].ikon} size="xsm" color="inherit" />
                                  <span className="truncate text-ink">{etikett}</span>
                                </>
                              );
                              return (
                                <li key={p.id} className="min-w-0">
                                  {href ? (
                                    <NextLink href={href} className={klass} title={titel} aria-label={titel}>
                                      {innehall}
                                    </NextLink>
                                  ) : (
                                    <span className={klass} title={titel}>
                                      {innehall}
                                    </span>
                                  )}
                                </li>
                              );
                            })}
                            {poster.length > PER_RUTA ? (
                              <li>
                                <button type="button" onClick={() => visaDag(d)} className="crm-synkrad rounded-[6px] px-1 py-0.5 text-left text-[0.75rem] font-medium text-ink2">
                                  {text({ sv: `${poster.length - PER_RUTA} till`, en: `${poster.length - PER_RUTA} more` })}
                                </button>
                              </li>
                            ) : null}
                          </ul>
                        )}
                      </div>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      {tom ? (
        <p className="text-[0.875rem] text-ink-muted">
          {text({ sv: "Inget i kalendern den här månaden.", en: "Nothing in the calendar this month." })}
        </p>
      ) : null}
    </div>
  );
}

function Kalenderskelett({ lage }: Readonly<{ lage: Kalenderlage }>) {
  const { text } = useLocale();
  return (
    <div role="status" aria-busy="true" aria-label={text({ sv: "Hämtar kalendern", en: "Loading the calendar" })}>
      {lage === "manad" ? (
        <Skeleton width="100%" height={520} radius={3} />
      ) : (
        <div className="flex flex-col gap-4">
          {Array.from({ length: 3 }, (_, i) => (
            <Skeleton key={i} width="100%" height={120} radius={3} index={i} />
          ))}
        </div>
      )}
    </div>
  );
}
