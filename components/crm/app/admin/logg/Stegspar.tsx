"use client";

/**
 * NYTT MÖNSTER (steg 5.16, AD-084): stegspåret. En körnings steg i ordning, med utfall
 * per steg, grindarna och anropen mellan stegen, och var körningen stannade, utgått från
 * SynkVy:s förloppsrader (`crm-platta` i radens ton, rubrik, en dämpad rad med detaljer).
 *
 * - Varje post är en rad med en platta till vänster och en tunn linje ned till nästa, så
 *   att ordningen syns. Steget har sitt nummer i plattan, grinden och anropet en ikon.
 * - Tonen säger utfallet: mossa gick igenom, ockra eskalerade, mineral är en grind eller
 *   ett anrop. Posten där körningen stannade bär etiketten Stannade här.
 * - Detaljerna står under rubriken i en dämpad rad (tokens, försök, svarstid, tänkande,
 *   overlay), skälet till en eskalering i varningsfärg, och det tunga (prompten lager för
 *   lager, råsvaret, grindens data) bakom en utfällning, så att spåret går att skumma.
 *
 * Logiken (ordningen, numreringen och var den stannade) står i lib/crm/adminlogg.ts:
 * `stegspar`. Återanvänd komponenten för andra spår i samma form (AP123, LK-027).
 */

import { Check, CornerDownRight, ShieldAlert, TriangleAlert } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Collapsible } from "@astryxdesign/core/Collapsible";
import { Icon } from "@astryxdesign/core/Icon";
import { Lagerlista } from "@/components/crm/app/admin/logg/Lagerlista";
import { tonklass, type Ton } from "@/components/crm/app/kit";
import { a } from "@/lib/admin/sprak";
import { sekunder, type Sparpost, type Stegspar as Spar } from "@/lib/crm/adminlogg";
import type { Loggkalla } from "@/lib/crm/adminloggkalla";
import { useLocale } from "@/lib/i18n";

const Kodtext = ({ children }: Readonly<{ children: string }>) => (
  <pre className="mt-2 max-h-[28rem] overflow-auto whitespace-pre-wrap break-words rounded-[10px] bg-ink/[0.04] p-3 font-mono text-[0.8125rem] leading-6 text-ink-muted">{children}</pre>
);

function Utfallning({ titel, children, oppen = false }: Readonly<{ titel: string; children: React.ReactNode; oppen?: boolean }>) {
  return (
    <Collapsible defaultIsOpen={oppen} chevronPosition="start" trigger={<span className="text-[0.8125rem] font-semibold text-ink-muted">{titel}</span>}>
      {children}
    </Collapsible>
  );
}

function ton(p: Sparpost): Ton {
  if (p.typ === "grind") return p.utfall === "falld" ? "ockra" : p.utfall === "slappt" ? "mossa" : "mineral";
  if (p.typ !== "steg") return "mineral";
  return p.utfall === "eskalerade" ? "ockra" : "mossa";
}

export function Stegspar({ spar, lagertexter, kalla }: Readonly<{ spar: Spar; lagertexter: Record<string, string>; kalla: Loggkalla }>) {
  const { text, locale } = useLocale();
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");

  return (
    <ol aria-label={text({ sv: "Körningens steg i ordning", en: "The run's steps in order" })} className="flex flex-col">
      {spar.poster.map((p, i) => {
        const sist = i === spar.poster.length - 1;
        const stannade = spar.stannade === i;
        const t = ton(p);
        const nyckel = p.typ === "steg" ? `steg-${p.nummer}` : `${p.typ}-${i}`;
        return (
          <li key={nyckel} className="relative flex gap-3">
            {/* Plattan och linjen ned till nästa post. */}
            <span className="relative flex w-7 shrink-0 flex-col items-center">
              <span aria-hidden className={`crm-platta ${tonklass(t)} z-[1] inline-flex size-7 items-center justify-center rounded-[8px] text-[0.8125rem] font-semibold tabular-nums`}>
                {p.typ === "steg" ? p.nummer : <Icon icon={p.typ === "grind" ? ShieldAlert : CornerDownRight} size="sm" color="inherit" />}
              </span>
              {sist ? null : <span aria-hidden className="w-px flex-1 bg-ink/[0.12]" />}
            </span>

            <div className={`flex min-w-0 flex-1 flex-col gap-1.5 ${sist ? "pb-1" : "pb-6"}`}>
              <div className="flex min-h-7 min-w-0 flex-wrap items-center gap-x-2 gap-y-1">
                {p.typ === "steg" ? (
                  <>
                    <h3 className="text-[0.9375rem] font-semibold text-ink">{text({ sv: `Steg ${p.nummer}`, en: `Step ${p.nummer}` })}</h3>
                    <code className="crm-kod min-w-0 break-all">{p.steg.skill}</code>
                    {p.utfall === "eskalerade" ? (
                      <Badge variant="yellow" label={a("eskalerade", locale)} />
                    ) : (
                      <span className="inline-flex items-center gap-1 text-[0.8125rem] text-moss">
                        <Icon icon={Check} size="xsm" color="inherit" />
                        {text({ sv: "Gick igenom", en: "Passed" })}
                      </span>
                    )}
                    {(Number(p.steg.attempts) || 1) > 1 ? <Badge variant="neutral" label={text({ sv: `${tal(Number(p.steg.attempts))} försök`, en: `${tal(Number(p.steg.attempts))} attempts` })} /> : null}
                  </>
                ) : (
                  <>
                    <h3 className="text-[0.9375rem] font-semibold text-ink">{p.typ === "grind" ? a("stegGrind", locale) : a("stegAnrop", locale)}</h3>
                    <code className="crm-kod min-w-0 break-all">{p.namn || "–"}</code>
                    {/* Grindens utslag ur dess egna fält (lib/crm/adminlogg.ts: grindutslag), aldrig ur var den står. */}
                    {p.typ === "grind" && p.utfall === "falld" ? <Badge variant="yellow" label={text({ sv: "Fällde", en: "Stopped" })} /> : null}
                    {p.typ === "grind" && p.utfall === "slappt" ? (
                      <span className="inline-flex items-center gap-1 text-[0.8125rem] text-moss">
                        <Icon icon={Check} size="xsm" color="inherit" />
                        {text({ sv: "Släppte igenom", en: "Let through" })}
                      </span>
                    ) : null}
                  </>
                )}
                {stannade ? (
                  <span className="inline-flex items-center gap-1 text-[0.8125rem] font-semibold text-warning">
                    <Icon icon={TriangleAlert} size="xsm" color="inherit" />
                    {text({ sv: "Stannade här", en: "Stopped here" })}
                  </span>
                ) : null}
              </div>

              {p.typ === "steg" ? (
                <>
                  <p className="flex flex-wrap gap-x-4 gap-y-1 text-[0.8125rem] tabular-nums text-ink-muted">
                    <span>{text({ sv: `${tal(p.steg.tokens_in ?? 0)} tokens in, ${tal(p.steg.tokens_out ?? 0)} ut`, en: `${tal(p.steg.tokens_in ?? 0)} tokens in, ${tal(p.steg.tokens_out ?? 0)} out` })}</span>
                    <span>{`${a("reasoning", locale)} ${tal(p.steg.reasoning_tokens ?? 0)}`}</span>
                    <span>{sekunder(typeof p.steg.latency_ms === "number" ? p.steg.latency_ms : null, locale)}</span>
                    {p.steg.thinking_mode ? <span>{`${a("thinking", locale)} ${p.steg.thinking_mode}`}</span> : null}
                    <span>{`${a("overlay", locale)} ${p.steg.overlay ?? "–"}`}</span>
                    {p.steg.model ? <span>{p.steg.model}</span> : null}
                  </p>
                  {/* Varningsfärgen, inte ockra: ockra bär aldrig text i brödstorlek. */}
                  {p.steg.escalation_reason ? <p className="max-w-[70ch] text-[0.875rem] leading-relaxed text-warning">{p.steg.escalation_reason}</p> : null}
                  {p.steg.sources_used?.length ? (
                    <p className="max-w-[78ch] text-[0.8125rem] text-ink2">
                      <span className="font-semibold text-ink-muted">{`${a("grundatI", locale)} `}</span>
                      {p.steg.sources_used.join(" · ")}
                    </p>
                  ) : null}
                  <div className="flex flex-col gap-1">
                    {p.steg.spar === 2 && p.steg.lager?.length ? (
                      <Utfallning titel={text({ sv: "Prompten lager för lager", en: "The prompt layer by layer" })}>
                        <div className="mt-2">
                          <Lagerlista lager={p.steg.lager} texter={lagertexter} anvandartext={p.steg.user_message} skilldelar={p.steg.skilldelar} kalla={kalla} />
                        </div>
                      </Utfallning>
                    ) : (
                      <>
                        {p.steg.system_prompt || p.steg.user_message ? <p className="max-w-[70ch] text-[0.8125rem] text-ink-muted">{a("sparKapat", locale)}</p> : null}
                        {p.steg.system_prompt ? (
                          <Utfallning titel={a("systemprompt", locale)}>
                            <Kodtext>{p.steg.system_prompt}</Kodtext>
                          </Utfallning>
                        ) : null}
                        {p.steg.user_message ? (
                          <Utfallning titel={a("anvandarmeddelande", locale)}>
                            <Kodtext>{p.steg.user_message}</Kodtext>
                          </Utfallning>
                        ) : null}
                      </>
                    )}
                    {p.steg.raw_output ? (
                      <Utfallning titel={a("rasvar", locale)}>
                        <Kodtext>{p.steg.raw_output}</Kodtext>
                      </Utfallning>
                    ) : null}
                    {p.steg.reasoning_content ? (
                      <Utfallning titel={a("reasoning", locale)}>
                        <Kodtext>{p.steg.reasoning_content}</Kodtext>
                      </Utfallning>
                    ) : null}
                  </div>
                </>
              ) : Object.keys(p.data).length ? (
                <Utfallning titel={text({ sv: "Data", en: "Data" })} oppen={stannade}>
                  <Kodtext>{JSON.stringify(p.data, null, 2)}</Kodtext>
                </Utfallning>
              ) : null}
            </div>
          </li>
        );
      })}
    </ol>
  );
}
