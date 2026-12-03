"use client";

/**
 * En körning med stegspåret (steg 5.16, `/admin/logg/<id>`, AD-084): den enda platsen
 * som svarar på "varför skrev den så här?". Överst vad körningen var (agent, kund, tid,
 * pack) och fyra tal, sedan var den stannade i en mening, och sist stegen i ordning
 * (Stegspar.tsx, NYTT MÖNSTER) med prompten lager för lager bakom en utfällning.
 *
 * Facit för beteendet: app/admin/korningar/[id]/page.tsx, samma anrop
 * (`GET /api/admin/runs/{id}`, med `lagertexter` för systemlagrens hashar). `step_log`
 * som sträng tolkas defensivt. Saknas körningen: felet och vägen tillbaka till loggen.
 * Onboardingens Fas A skriver ingen step_log: tomläget säger att det är en känd lucka.
 *
 * SEKRETESS: bara plattformsadmin. Spåret visar kundens prompt och modellens svar.
 */

import { useMemo } from "react";
import { ArrowLeft, Route } from "lucide-react";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Stegspar } from "@/components/crm/app/admin/logg/Stegspar";
import { typnamn } from "@/components/crm/app/admin/logg/delar";
import { Panelkort } from "@/components/crm/app/kit";
import { Radskelett, useSvar, useTal } from "@/components/crm/app/oversiktdelar";
import { Felruta, Sida } from "@/components/crm/app/Sida";
import { a } from "@/lib/admin/sprak";
import { CrmFel } from "@/lib/crm/api";
import { adminAnrop } from "@/lib/crm/adminanrop";
import { kundnamn, normaliseraSteg, sekunder, stegspar, utcTid } from "@/lib/crm/adminlogg";
import { LOGGKALLA, type Loggkalla } from "@/lib/crm/adminloggkalla";
import type { RunRow } from "@/lib/data/admin";
import { useLocale } from "@/lib/i18n";
import { adress } from "@/lib/crm/adress";

export function KorningsparVy({ id, bas = "/dashboard", kalla = LOGGKALLA }: Readonly<{ id: string; bas?: string; kalla?: Loggkalla }>) {
  const { text, locale } = useLocale();
  const tal = useTal();
  const svar = useSvar(() => adminAnrop<RunRow>(`/runs/${encodeURIComponent(id)}`, "run"));
  const run = svar.data && typeof svar.data === "object" ? svar.data : null;
  const spar = useMemo(() => (run ? stegspar(normaliseraSteg(run.step_log)) : null), [run]);
  const saknas = svar.fel instanceof CrmFel && svar.fel.status === 404;
  const tillbaka = <Button variant="ghost" size="md" icon={<Icon icon={ArrowLeft} size="sm" />} label={text({ sv: "Till loggen", en: "To the log" })} href={adress(bas, `admin/logg`)} />;

  const talruta = (etikett: string, varde: string, under?: string, framhavd = false) => (
    <div className="crm-talruta" style={framhavd ? { backgroundColor: "oklch(var(--ochre) / 0.16)" } : undefined}>
      <div className="text-[0.8125rem] text-ink-muted">{etikett}</div>
      <div className="crm-tal text-[1.5rem] leading-tight text-ink">{varde}</div>
      {under ? <div className="mt-0.5 text-[0.75rem] text-ink-muted">{under}</div> : null}
    </div>
  );

  return (
    <Sida objekt="logg" rubrik={a("korningRubrik", locale)} atgarder={tillbaka} utfyllnad="sida">
      <div className="flex flex-col gap-4 pt-2">
        {saknas ? (
          <EmptyState
            icon={<Icon icon={Route} size="lg" color="secondary" />}
            title={a("korningSaknas", locale)}
            description={text({ sv: "Den kan vara borttagen, eller så är länken fel.", en: "It may have been removed, or the link is wrong." })}
            actions={<Button size="sm" label={text({ sv: "Till körningarna", en: "To the runs" })} href={adress(bas, `admin/logg`)} />}
          />
        ) : svar.fel && !run ? (
          <Felruta fel={svar.fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={svar.igen} />} />
        ) : !run || !spar ? (
          <>
            <Skeleton width="100%" height={120} radius={4} />
            <Radskelett antal={4} />
          </>
        ) : (
          <>
            <Panelkort
              id="spar-korning"
              titel={text(typnamn(run.agent_type))}
              fot={
                <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[0.8125rem] text-ink-muted">
                  <span className="font-semibold text-ink2">{kundnamn(run) || a("okand", locale)}</span>
                  <span aria-hidden>·</span>
                  <span className="tabular-nums">{text({ sv: `${utcTid(run.created_at)} UTC`, en: `${utcTid(run.created_at)} UTC` })}</span>
                  <span aria-hidden>·</span>
                  <code className="crm-kod">{run.agent_type}</code>
                  <span aria-hidden>·</span>
                  <code className="crm-kod break-all">{run.pack_version}</code>
                </p>
              }
            >
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                {talruta(text({ sv: "Steg", en: "Steps" }), tal(spar.antalSteg), spar.poster.length > spar.antalSteg ? text({ sv: `och ${tal(spar.poster.length - spar.antalSteg)} grindar och anrop`, en: `and ${tal(spar.poster.length - spar.antalSteg)} gates and calls` }) : undefined)}
                {talruta(
                  a("kolTokens", locale),
                  tal((run.tokens_in ?? 0) + (run.tokens_out ?? 0)),
                  text({ sv: `${tal(run.tokens_in ?? 0)} in, ${tal(run.tokens_out ?? 0)} ut`, en: `${tal(run.tokens_in ?? 0)} in, ${tal(run.tokens_out ?? 0)} out` })
                )}
                {talruta(text({ sv: "Svarstid", en: "Latency" }), sekunder(run.latency_ms, locale))}
                {talruta(
                  a("eskalerade", locale),
                  tal(spar.eskalerade),
                  spar.forsok > 0 ? (spar.forsok === 1 ? text({ sv: "1 försök till", en: "1 more attempt" }) : text({ sv: `${tal(spar.forsok)} försök till`, en: `${tal(spar.forsok)} more attempts` })) : undefined,
                  spar.eskalerade > 0
                )}
              </div>
            </Panelkort>

            {/* Var körningen stannade, i en mening, innan stegen. */}
            {spar.stopp.typ === "eskalerade" ? (
              <Banner
                status="warning"
                container="card"
                title={text({ sv: `Körningen eskalerade i steg ${spar.stopp.nummer}, ${spar.stopp.skill}`, en: `The run escalated in step ${spar.stopp.nummer}, ${spar.stopp.skill}` })}
                description={spar.stopp.skal ?? text({ sv: "Steget angav inget skäl.", en: "The step gave no reason." })}
              />
            ) : spar.stopp.typ === "grind" ? (
              <Banner
                status="warning"
                container="card"
                title={text({ sv: `Körningen stoppades av kodgrinden ${spar.stopp.namn}`, en: `The run was stopped by the code gate ${spar.stopp.namn}` })}
                description={spar.stopp.skal ?? text({ sv: "Grindens data står vid grinden i spåret.", en: "The gate's data is shown at the gate in the trace." })}
              />
            ) : spar.stopp.typ === "igenom" ? (
              <Banner
                status="success"
                container="card"
                title={spar.stopp.steg === 1 ? text({ sv: "Körningen gick igenom sitt enda steg", en: "The run passed its only step" }) : text({ sv: `Körningen gick igenom alla ${tal(spar.stopp.steg)} steg`, en: `The run passed all ${tal(spar.stopp.steg)} steps` })}
              />
            ) : null}

            <Panelkort id="spar-steg" titel={text({ sv: "Stegspåret", en: "The step trace" })} fot={spar.poster.length ? text({ sv: "Stegen i den ordning de kördes. Prompten, råsvaret och grindarnas data fälls ut per steg.", en: "The steps in the order they ran. The prompt, raw output and gate data expand per step." }) : undefined}>
              {spar.poster.length === 0 ? (
                <EmptyState
                  isCompact
                  icon={<Icon icon={Route} size="lg" color="secondary" />}
                  title={text({ sv: "Ingen spårning", en: "No trace" })}
                  description={text({
                    sv: "Körningen skrev inga steg. Onboardingens första fas skriver till exempel inget spår: det är en känd lucka, inte en körning utan steg.",
                    en: "The run wrote no steps. The onboarding's first phase, for example, writes no trace: it is a known gap, not a run without steps."
                  })}
                />
              ) : (
                <Stegspar spar={spar} lagertexter={run.lagertexter ?? {}} kalla={kalla} />
              )}
            </Panelkort>
          </>
        )}
      </div>
    </Sida>
  );
}
