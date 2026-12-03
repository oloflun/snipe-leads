"use client";

/**
 * Fliken Underlag och flöde på kundens sida (steg 5.15, AD-070 till AD-077): allt agenten
 * läser för kunden, visat som flöde. Flödeskartan, lagerstapeln och källmatrisen är nya
 * mönster (Flodeskarta.tsx, Lagerstapel.tsx, Kallmatris.tsx).
 *
 * Beteendet är dagens (app/admin/kunder/[id]/insyn/page.tsx och components/admin/insyn/*):
 * - Insynen läses genom adminproxyn (`GET /tenants/{id}/insyn?agent=`), byggd ur samma
 *   funktioner som bygger prompten. Iris är standard; Kundtjänst är det andra valet.
 * - Kundens 40 senaste körningar av agentens typer (`GET /runs?tenant_id=&limit=80`) går
 *   att lägga över kartan. En leads-körning med prospekt hämtar hela bolagets kedja
 *   (`GET /prospects/{pid}/kedja`), annars körningens stegspår (`GET /runs/{id}`).
 *   Spåren hämtas först när en körning väljs.
 * - Prova en fråga mot kunskapsbasen (bara Kundtjänst) skriver inget och anropar ingen
 *   modell (`provaKb`, POST genom en server action, eftersom proxyn bara tar GET).
 *
 * Förbedömningen heter så här, inte med sitt interna namn (insynsord.ts).
 */
import { useEffect, useMemo, useRef, useState } from "react";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { Selector } from "@astryxdesign/core/Selector";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Spinner } from "@astryxdesign/core/Spinner";
import { TextInput } from "@astryxdesign/core/TextInput";
import { MousePointerClick, Search } from "lucide-react";
import { Flodeskarta } from "@/components/crm/app/admin/kunder/Flodeskarta";
import { insynsord, ordEller } from "@/components/crm/app/admin/kunder/insynsord";
import { Kallmatris } from "@/components/crm/app/admin/kunder/Kallmatris";
import { Lagerstapel } from "@/components/crm/app/admin/kunder/Lagerstapel";
import { Panelkort, Vyval } from "@/components/crm/app/kit";
import { Felruta } from "@/components/crm/app/Sida";
import type { KbProv, Kedja, KedjeNod, KorningSteg } from "@/lib/actions/insyn";
import type { Adminkundkalla } from "@/lib/crm/adminkundkalla";
import { hamtarKedja, korningsval, noderUtfall, type Agent, type Korningsval } from "@/lib/crm/adminkunder";
import { adminAnrop } from "@/lib/crm/adminanrop";
import { CrmFel } from "@/lib/crm/api";
import { navpost } from "@/lib/crm/navigering";
import type { Insyn, InsynGrind, InsynSteg, RunRow, StepLogEntry } from "@/lib/data/admin";
import { useLocale, type Localized } from "@/lib/i18n";
import { adress } from "@/lib/crm/adress";

const AGENTNAMN: Record<Agent, Localized> = {
  leads: { sv: "Iris", en: "Iris" },
  support: { sv: "Kundtjänst", en: "Customer service" }
};

/** `step_log` kan komma som en sträng från en äldre backend (lib/data/admin.ts: normaliseraSteg). */
function stegspar(rå: unknown): StepLogEntry[] {
  let logg = rå;
  if (typeof rå === "string") {
    try {
      logg = JSON.parse(rå);
    } catch {
      logg = [];
    }
  }
  return Array.isArray(logg) ? (logg as StepLogEntry[]) : [];
}

const felord = (e: unknown, text: (l: Localized) => string) => (e instanceof CrmFel ? text(e.text) : text({ sv: "Kunde inte hämta insynen.", en: "Could not load the inputs view." }));

export function UnderlagFlik({ id, agent, valjAgent, kalla, bas }: Readonly<{ id: string; agent: Agent; valjAgent: (a: Agent) => void; kalla: Adminkundkalla; bas: string }>) {
  const { text, locale } = useLocale();
  const [insyn, setInsyn] = useState<{ agent: Agent; data: Insyn | null; fel: unknown } | null>(null);
  const [runs, setRuns] = useState<RunRow[] | null>(null);
  const [forsok, setForsok] = useState(0);

  useEffect(() => {
    let avbruten = false;
    setInsyn(null);
    adminAnrop<Insyn>(`/tenants/${encodeURIComponent(id)}/insyn?agent=${agent}`, "insyn")
      .then((d) => !avbruten && setInsyn({ agent, data: d, fel: null }))
      .catch((e) => !avbruten && setInsyn({ agent, data: null, fel: e }));
    return () => {
      avbruten = true;
    };
  }, [id, agent, forsok]);

  // Körningarna skickas utan spår: listan bär id, typ, tid och etikett. Ett fel här tömmer bara väljaren.
  useEffect(() => {
    let avbruten = false;
    adminAnrop<RunRow[]>(`/runs?tenant_id=${encodeURIComponent(id)}&limit=80`, "runs")
      .then((r) => !avbruten && setRuns(Array.isArray(r) ? r : []))
      .catch(() => !avbruten && setRuns([]));
    return () => {
      avbruten = true;
    };
  }, [id]);

  const data = insyn?.agent === agent ? insyn.data : null;
  const fel = insyn?.agent === agent ? insyn.fel : null;
  const val = useMemo(() => (runs ? korningsval(runs, agent) : []), [runs, agent]);

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Vyval<Agent> value={agent} onChange={valjAgent} label={text({ sv: "Agent", en: "Agent" })} val={(["leads", "support"] as const).map((x) => ({ v: x, namn: text(AGENTNAMN[x]) }))} />
        {data ? (
          <p className="text-[0.8125rem] text-ink-muted">
            {text({ sv: "Kedja i miljön", en: "Chain in this environment" })}: <span className="font-mono text-ink">{data.kedja}</span>
          </p>
        ) : null}
      </div>
      {fel && !data ? (
        <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => setForsok((f) => f + 1)} />} />
      ) : !data ? (
        <Panelkort id="insyn-laddar" titel={text({ sv: "Flödeskarta", en: "Flow map" })}>
          <div className="flex gap-3">
            {[0, 1, 2, 3].map((i) => (
              <Skeleton key={i} width={176} height={80} radius={3} index={i} />
            ))}
          </div>
        </Panelkort>
      ) : (
        <Insynsvy key={`${data.agent}-${data.kedja}`} id={id} insyn={data} korningar={val} korningarLaddar={runs == null} kalla={kalla} bas={bas} locale={locale} />
      )}
    </div>
  );
}

function Insynsvy({
  id,
  insyn,
  korningar,
  korningarLaddar,
  kalla,
  bas,
  locale
}: Readonly<{ id: string; insyn: Insyn; korningar: Korningsval[]; korningarLaddar: boolean; kalla: Adminkundkalla; bas: string; locale: "sv" | "en" }>) {
  const { text } = useLocale();
  const allaNoder = useMemo(() => insyn.banor.flatMap((b) => b.noder), [insyn]);
  const [vald, setVald] = useState<string | null>(() => allaNoder.find((n) => n.typ === "steg")?.id ?? null);
  const [markerad, setMarkerad] = useState<string | null>(null);
  const [valdKorning, setValdKorning] = useState<string | null>(null);
  const [kedja, setKedja] = useState<Kedja | null>(null);
  const [korning, setKorning] = useState<(KorningSteg & { agent_type: string }) | null>(null);
  const [laddar, setLaddar] = useState(false);
  const [fel, setFel] = useState<string | null>(null);

  const tid = (v: string) => new Date(v).toLocaleString(locale === "sv" ? "sv-SE" : "en-GB", { timeZone: "Europe/Stockholm", dateStyle: "short", timeStyle: "short" });

  // Bara det senaste valet får skriva: ett långsammare svar för en tidigare vald körning kastas.
  const valnummer = useRef(0);

  async function valjKorning(rid: string | null) {
    const nr = ++valnummer.current;
    const senast = () => nr === valnummer.current;
    setValdKorning(rid);
    setKedja(null);
    setKorning(null);
    setFel(null);
    const k = korningar.find((x) => x.id === rid);
    if (!k) {
      setLaddar(false);
      return;
    }
    setLaddar(true);
    try {
      if (hamtarKedja(k, insyn.agent)) {
        const kedjan = await adminAnrop<Kedja>(`/prospects/${encodeURIComponent(k.prospect_id as string)}/kedja?tenant_id=${encodeURIComponent(id)}`, "kedja");
        if (senast()) setKedja(kedjan);
      } else {
        const run = await adminAnrop<{ step_log: unknown; lagertexter?: Record<string, string> }>(`/runs/${encodeURIComponent(k.id)}`, "run");
        if (senast()) setKorning({ step_log: stegspar(run?.step_log), lagertexter: run?.lagertexter ?? {}, agent_type: k.agent_type });
      }
    } catch (e) {
      if (senast()) setFel(felord(e, text));
    } finally {
      if (senast()) setLaddar(false);
    }
  }

  const kedjenoder = useMemo(() => new Map((kedja?.noder ?? []).map((n) => [n.id, n])), [kedja]);
  const utfall = useMemo(() => noderUtfall(allaNoder, kedja?.noder ?? null, korning), [allaNoder, kedja, korning]);
  const valdNod = allaNoder.find((n) => n.id === vald) ?? null;
  const kedjenod = vald ? kedjenoder.get(vald) : undefined;
  const korningspost: StepLogEntry | null =
    (kedjenod?.post as StepLogEntry | undefined) ??
    (korning && valdNod?.typ === "steg" && valdNod.agent_type === korning.agent_type ? (korning.step_log.find((p) => p.skill === valdNod.skill) ?? null) : null);
  const korningstexter = kedja?.texter ?? korning?.lagertexter ?? {};
  // Körningens spår: Logg i CRM:et när den sidan finns (steg 5.16), annars dagens adminyta.
  const sparvag = (rid: string) => (navpost("admin/logg")?.byggd ? adress(bas, `admin/logg/${encodeURIComponent(rid)}`) : `/admin/korningar/${encodeURIComponent(rid)}`);

  const skalText = (skal: KedjeNod["skal"]): string | null => {
    if (!skal) return null;
    const delar: string[] = [];
    if (typeof skal.kod === "string") {
      const ord = insynsord(`skal_${skal.kod}`);
      delar.push(ord ? text(ord).replace("{n}", Number(skal.tecken ?? 0).toLocaleString(locale === "sv" ? "sv-SE" : "en-GB")) : skal.kod);
    }
    if (typeof skal.text === "string" && skal.text) delar.push(skal.text);
    return delar.join(": ") || null;
  };

  const utfallsmarke = (u: KedjeNod["utfall"], gott: KedjeNod["utfall"]) => {
    const ord = insynsord(`utfall_${u}`);
    return <Badge variant={u === gott ? "green" : u === "stoppad" || u === "falld" ? "red" : "neutral"} label={ord ? text(ord) : u} />;
  };

  return (
    <>
      <Panelkort
        id="insyn-karta"
        titel={text({ sv: "Flödeskarta", en: "Flow map" })}
        fot={text({ sv: "Välj ett steg eller en kodgrind för att se det i lagerstapeln nedan. En vald körning färgar noderna efter utfall.", en: "Pick a step or a code gate to see it in the layer stack below. A selected run colours the nodes by outcome." })}
      >
        <div className="flex flex-col gap-4">
          <div className="flex flex-wrap items-end gap-3">
            <div className="w-full max-w-[32rem]">
              <Selector
                label={text({ sv: "Färga kartan efter en körning", en: "Colour the map by a run" })}
                value={valdKorning}
                hasClear
                hasSearch
                searchPlaceholder={text({ sv: "Filtrera på bolag eller ärende", en: "Filter by company or ticket" })}
                emptyText={korningarLaddar ? text({ sv: "Hämtar körningarna", en: "Loading the runs" }) : text({ sv: "Ingen körning än för den här agenten", en: "No run yet for this agent" })}
                emptySearchText={text({ sv: "Ingen körning matchar", en: "No run matches" })}
                placeholder={text({ sv: "Ingen körning vald", en: "No run selected" })}
                options={korningar.map((k) => ({ value: k.id, label: `${tid(k.created_at)} · ${k.agent_type} · ${k.etikett.slice(0, 60)}`, description: k.etikett.length > 60 ? k.etikett : undefined }))}
                onChange={(v) => void valjKorning(v)}
                width="100%"
              />
            </div>
            {laddar ? (
              <span className="flex items-center gap-2 pb-2 text-[0.8125rem] text-ink-muted" role="status">
                <Spinner size="sm" />
                {text({ sv: "Hämtar körningens spår", en: "Loading the run's trace" })}
              </span>
            ) : null}
          </div>
          {fel ? <Banner status="error" container="card" title={text({ sv: "Det gick inte att hämta", en: "Could not load" })} description={fel} /> : null}
          {kedja?.stannade ? (
            <p className="text-[0.875rem] text-ink">
              <span className="font-semibold">{text({ sv: "Kedjan stannade vid", en: "The chain stopped at" })}</span> <span className="font-mono">{kedja.stannade.nod}</span>
              {skalText(kedja.stannade.skal) ? `: ${skalText(kedja.stannade.skal)}` : ""}
            </p>
          ) : null}
          <Flodeskarta banor={insyn.banor} vald={vald} utfall={utfall} onValj={(nid) => (setVald(nid), setMarkerad(null))} />
        </div>
      </Panelkort>

      <Panelkort id="insyn-stapel" titel={text({ sv: "Lagerstapel", en: "Layer stack" })}>
        {!valdNod ? (
          <EmptyState isCompact icon={<Icon icon={MousePointerClick} size="lg" color="secondary" />} title={text({ sv: "Välj ett steg i kartan för att se prompten lager för lager.", en: "Pick a step on the map to see the prompt layer by layer." })} />
        ) : valdNod.typ === "grind" ? (
          <Grind nod={valdNod} kedjenod={kedjenod} skalText={skalText} utfallsmarke={utfallsmarke} />
        ) : (
          <div className="flex min-w-0 flex-col gap-5">
            <p className="font-mono text-[0.8125rem] text-ink-muted">
              {valdNod.playbook} · {valdNod.id}
            </p>
            <Steginfo steg={valdNod} />
            {kedjenod || korningspost ? (
              <div className="crm-kallkort flex flex-col gap-3 rounded-[16px] p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="flex items-center gap-2 text-[0.875rem] font-semibold text-ink">
                    {text({ sv: "Körning", en: "Run" })}
                    {kedjenod ? utfallsmarke(kedjenod.utfall, "kord") : null}
                  </span>
                  {kedjenod?.run_id || valdKorning ? <Button size="sm" variant="ghost" href={sparvag(kedjenod?.run_id ?? (valdKorning as string))} label={text({ sv: "Öppna spåret", en: "Open the trace" })} /> : null}
                </div>
                {skalText(kedjenod?.skal ?? null) ? <p className={kedjenod?.utfall === "stoppad" || kedjenod?.utfall === "falld" ? "text-[0.875rem] text-danger" : "text-[0.875rem] text-ink-muted"}>{skalText(kedjenod?.skal ?? null)}</p> : null}
                {kedjenod?.sidoanrop?.length ? (
                  <div>
                    <p className="text-[0.8125rem] font-semibold text-ink-muted">{text({ sv: "Anrop utanför stegmotorn", en: "Calls outside the step engine" })}</p>
                    <ul className="mt-1 flex flex-col divide-y divide-ink/[0.07]">
                      {kedjenod.sidoanrop.map((p, i) => (
                        <li key={i} className="py-2 text-[0.8125rem]">
                          <span className="font-mono text-ink">{String(p.anrop ?? p.step)}</span>
                          {p.model ? <span className="ml-2 font-mono text-ink-muted">{p.model}</span> : null}
                          <details className="mt-1">
                            <summary className="cursor-pointer font-semibold text-ink-muted hover:text-ink">{text({ sv: "Indata och utdata", en: "Input and output" })}</summary>
                            <Json varde={p.user_message ?? ""} />
                            <Json varde={p.raw_output ?? ""} />
                          </details>
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}
                {korningspost?.lager?.length ? <Lagerstapel lager={korningspost.lager} texter={korningstexter} anvandartext={korningspost.user_message} skilldelar={korningspost.skilldelar} markerad={markerad} /> : null}
                {korningspost?.raw_output ? (
                  <details>
                    <summary className="cursor-pointer text-[0.8125rem] font-semibold text-ink-muted hover:text-ink">{text({ sv: "Modellens utdata", en: "The model's output" })}</summary>
                    <Json varde={korningspost.raw_output} />
                  </details>
                ) : null}
              </div>
            ) : (
              <div className="flex flex-col gap-2">
                {valdNod.anvandare ? (
                  <p className="text-[0.8125rem] text-ink-muted">
                    {text({ sv: `Ur senaste körningen: ${tid(valdNod.anvandare.created_at)}`, en: `From the latest run: ${tid(valdNod.anvandare.created_at)}` })}
                    {valdNod.anvandare.kapat ? text({ sv: " · Körningen är äldre än lagerlagringen: användarmeddelandet kan vara kapat vid 8 000 tecken.", en: " · The run predates layer storage: the user message may be cut at 8,000 characters." }) : ""}
                  </p>
                ) : null}
                <Lagerstapel lager={[...valdNod.lager, ...(valdNod.anvandare?.lager ?? [])]} texter={insyn.texter} skilldelar={valdNod.skilldelar} markerad={markerad} />
                {!valdNod.anvandare ? <p className="text-[0.8125rem] text-ink-muted">{text({ sv: "Ingen körning än för det här steget. Användarmeddelandet syns när steget har körts.", en: "No run yet for this step. The user message appears once the step has run." })}</p> : null}
              </div>
            )}
          </div>
        )}
      </Panelkort>

      <Panelkort id="insyn-matris" titel={text({ sv: "Källmatris", en: "Source matrix" })}>
        <Kallmatris matris={insyn.matris} onValj={(steg, hash) => (setVald(steg), setMarkerad(hash))} />
      </Panelkort>

      {kedja?.skills.length ? (
        <Panelkort id="insyn-skills" titel={text({ sv: "Skills i den här körningen", en: "Skills in this run" })}>
          <ul className="flex flex-col divide-y divide-ink/[0.07]">
            {kedja.skills.map((s) => (
              <li key={`${s.steg}-${s.skill}`} className="py-2.5">
                <p className="text-[0.875rem] font-semibold text-ink">
                  <span className="font-mono">{s.steg}</span> · <span className="font-mono">{s.skill}</span>
                </p>
                <ul className="mt-1 flex flex-col gap-1">
                  {s.delar.map((d, i) => (
                    <li key={i} className="flex min-w-0 flex-wrap items-center gap-x-3 text-[0.8125rem]">
                      <span className="font-mono text-ink">{d.skill}</span>
                      <span className="text-ink-muted">{d.del ?? d.fil}</span>
                      <span className="tabular-nums text-ink-muted">{(d.tecken ?? 0).toLocaleString(locale === "sv" ? "sv-SE" : "en-GB")}</span>
                      <span className="font-mono text-ink-muted">{(d.sha256 ?? "").slice(0, 12)}</span>
                      <Badge variant={d.orord ? "green" : "red"} label={d.orord ? text({ sv: "orörd", en: "untouched" }) : text({ sv: "avviker från manifestet", en: "differs from the manifest" })} />
                    </li>
                  ))}
                </ul>
              </li>
            ))}
          </ul>
        </Panelkort>
      ) : null}

      {insyn.agent === "support" ? <ProvaKb id={id} kalla={kalla} /> : null}
    </>
  );
}

function Json({ varde }: Readonly<{ varde: unknown }>) {
  return <pre className="mt-2 max-h-[20rem] overflow-auto whitespace-pre-wrap break-words rounded-[10px] bg-paper2 p-3 font-mono text-[0.8125rem] leading-6 text-ink-muted">{typeof varde === "string" ? varde : JSON.stringify(varde, null, 2)}</pre>;
}

function Uppgiftsrad({ etikett, children, brett = false }: Readonly<{ etikett: string; children: React.ReactNode; brett?: boolean }>) {
  return (
    <div className={brett ? "min-w-0 sm:col-span-2" : "min-w-0"}>
      <dt className="text-[0.8125rem] text-ink-muted">{etikett}</dt>
      <dd className="mt-0.5 min-w-0 break-words text-[0.875rem] text-ink">{children}</dd>
    </div>
  );
}

/** Steginfo (AD-073): skill, modell, motivering, extra skills, overlays, krav, villkor och radändringar. */
function Steginfo({ steg }: Readonly<{ steg: InsynSteg }>) {
  const { text, locale } = useLocale();
  return (
    <dl className="grid grid-cols-1 gap-x-8 gap-y-3 sm:grid-cols-2">
      <Uppgiftsrad etikett={text({ sv: "Skill", en: "Skill" })}>
        <span className="font-mono">{steg.skill}</span> · {steg.laddning === "hel" ? text({ sv: "hela skillen", en: "whole skill" }) : text({ sv: "skopa", en: "scope" })}
        {steg.skopa.length ? <span className="block text-ink-muted">{steg.skopa.join(" · ")}</span> : null}
      </Uppgiftsrad>
      <Uppgiftsrad etikett={text({ sv: "Modell", en: "Model" })}>
        <span className="font-mono">{steg.modell}</span>
        {steg.modell_falt ? <span className="block font-mono text-ink-muted">{steg.modell_falt}</span> : null}
        <span className="block text-ink-muted">{text({ sv: `Temperatur ${steg.temperatur} · thinking ${steg.thinking}`, en: `Temperature ${steg.temperatur} · thinking ${steg.thinking}` })}</span>
      </Uppgiftsrad>
      {steg.motivering ? (
        <Uppgiftsrad etikett={text({ sv: "Playbookens motivering", en: "Playbook rationale" })} brett>
          {steg.motivering}
        </Uppgiftsrad>
      ) : null}
      {steg.extra_skills.length ? (
        <Uppgiftsrad etikett={text({ sv: "Fler skills i steget", en: "More skills in the step" })}>
          {steg.extra_skills.map((x) => (
            <span key={x.skill} className="block">
              <span className="font-mono">{x.skill}</span>
              {x.skopa.length ? <span className="text-ink-muted"> · {x.skopa.join(" · ")}</span> : null}
            </span>
          ))}
        </Uppgiftsrad>
      ) : null}
      {steg.overlays.length ? (
        <Uppgiftsrad etikett={text({ sv: "Overlays", en: "Overlays" })}>
          <span className="font-mono">{steg.overlays.join(" + ")}</span>
        </Uppgiftsrad>
      ) : null}
      <Uppgiftsrad etikett={text({ sv: "Kräver", en: "Requires" })}>
        <span className="font-mono">{steg.kraver.join(", ") || "–"}</span>
      </Uppgiftsrad>
      {steg.villkor ? <Uppgiftsrad etikett={text({ sv: "Villkor", en: "Condition" })}>{steg.villkor_text ? steg.villkor_text[locale] : <span className="font-mono">{steg.villkor}</span>}</Uppgiftsrad> : null}
      {steg.radandringar.length ? (
        <Uppgiftsrad etikett={text({ sv: "Radändringar", en: "Line edits" })} brett>
          <ul className="flex flex-col divide-y divide-ink/[0.07]">
            {steg.radandringar.map((r, i) => (
              <li key={i} className="py-2">
                <span className="block whitespace-pre-wrap font-mono text-[0.8125rem] text-ink-muted line-through">{r.gammal}</span>
                <span className="block text-[0.8125rem] text-ink">
                  {r.ny ? (
                    <>
                      {text({ sv: "ersätts med", en: "replaced by" })}: <span className="whitespace-pre-wrap font-mono">{r.ny}</span>
                    </>
                  ) : (
                    text({ sv: "stryks", en: "removed" })
                  )}
                </span>
                <span className="block text-[0.8125rem] text-ink-muted">{text({ sv: `Skäl: ${r.skal}`, en: `Reason: ${r.skal}` })}</span>
              </li>
            ))}
          </ul>
        </Uppgiftsrad>
      ) : null}
    </dl>
  );
}

/** En kodgrind (AD-073): namnet, kodstället och med en körning utfallet, skälet, källorna och utdata. */
function Grind({
  nod,
  kedjenod,
  skalText,
  utfallsmarke
}: Readonly<{ nod: InsynGrind; kedjenod?: KedjeNod; skalText: (s: KedjeNod["skal"]) => string | null; utfallsmarke: (u: KedjeNod["utfall"], gott: KedjeNod["utfall"]) => React.ReactNode }>) {
  const { text } = useLocale();
  return (
    <div className="flex min-w-0 flex-col gap-3">
      <p className="text-[0.875rem] font-semibold text-ink">{text({ sv: `Kodgrind: ${ordEller(`grind_${nod.grind}`, text, nod.grind)}`, en: `Code gate: ${ordEller(`grind_${nod.grind}`, text, nod.grind)}` })}</p>
      <p className="break-all font-mono text-[0.8125rem] text-ink-muted">{nod.kod}</p>
      {kedjenod ? (
        <div className="crm-kallkort flex flex-col gap-2 rounded-[16px] p-4">
          <span className="flex items-center gap-2 text-[0.875rem] font-semibold text-ink">
            {text({ sv: "Körning", en: "Run" })}
            {utfallsmarke(kedjenod.utfall, "slappt")}
          </span>
          {skalText(kedjenod.skal) ? <p className="text-[0.875rem] text-danger">{skalText(kedjenod.skal)}</p> : null}
          {kedjenod.kallor?.length ? (
            <div>
              <p className="text-[0.8125rem] font-semibold text-ink-muted">{text({ sv: "Källadresser", en: "Source addresses" })}</p>
              <ul className="mt-1 flex flex-col gap-0.5">
                {kedjenod.kallor.map((k) => (
                  <li key={k} className="break-all font-mono text-[0.8125rem] text-ink-muted">
                    {k}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          {kedjenod.utdata ? (
            <details>
              <summary className="cursor-pointer text-[0.8125rem] font-semibold text-ink-muted hover:text-ink">{text({ sv: "Utdata", en: "Output" })}</summary>
              <Json varde={kedjenod.utdata} />
            </details>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

/** Prova en fråga mot kundens kunskapsbas (AD-077): vilka artiklar sökningen hade hämtat, utan modellanrop. */
function ProvaKb({ id, kalla }: Readonly<{ id: string; kalla: Adminkundkalla }>) {
  const { text } = useLocale();
  const [fraga, setFraga] = useState("");
  const [svar, setSvar] = useState<KbProv | null>(null);
  const [fel, setFel] = useState<string | null>(null);
  const [tomfel, setTomfel] = useState(false);
  const [laddar, setLaddar] = useState(false);

  async function prova(e: React.FormEvent) {
    e.preventDefault();
    if (laddar) return;
    if (!fraga.trim()) {
      setTomfel(true);
      return;
    }
    setLaddar(true);
    setFel(null);
    const ut = await kalla.provaKb(id, fraga.trim()).catch(() => ({ prov: undefined, error: undefined }));
    setLaddar(false);
    if (ut.prov) setSvar(ut.prov);
    else setFel(ut.error ?? text({ sv: "Kunde inte hämta insynen.", en: "Could not load the inputs view." }));
  }

  return (
    <Panelkort
      id="insyn-kb"
      titel={text({ sv: "Prova en fråga", en: "Try a question" })}
      fot={text({ sv: "Utan modellanrop: triagestegets svenska omformulering av frågan ingår inte. Inget sparas.", en: "No model call: the triage step's Swedish rephrasing of the question is not included. Nothing is saved." })}
    >
      <div className="flex flex-col gap-3">
        <form onSubmit={(e) => void prova(e)} className="flex flex-wrap items-end gap-2">
          <div className="min-w-[14rem] flex-1">
            <TextInput
              label={text({ sv: "Fråga till kunskapsbasen", en: "Question for the knowledge base" })}
              value={fraga}
              onChange={(v) => {
                setFraga(v.slice(0, 2000));
                setTomfel(false);
              }}
              startIcon="search"
              width="100%"
              status={tomfel ? { type: "error", message: text({ sv: "Skriv en fråga.", en: "Write a question." }) } : undefined}
            />
          </div>
          <Button type="submit" variant="secondary" icon={<Icon icon={Search} size="sm" />} label={text({ sv: "Visa vilka artiklar som hämtas", en: "Show which articles are retrieved" })} isLoading={laddar} />
        </form>
        {fel ? <Banner status="error" container="card" title={text({ sv: "Det gick inte", en: "That did not work" })} description={fel} /> : null}
        <div role="status">
          {svar ? (
            <div className="flex flex-col gap-2">
              <p className="text-[0.8125rem] text-ink-muted">{text({ sv: `Sökningar: ${svar.forsok.join(" · ")}`, en: `Searches: ${svar.forsok.join(" · ")}` })}</p>
              {svar.artiklar.length ? (
                <ol className="flex flex-col divide-y divide-ink/[0.07]">
                  {svar.artiklar.map((art, i) => (
                    <li key={art.id || i} className="py-2.5">
                      <div className="flex flex-wrap items-baseline justify-between gap-2">
                        <span className="text-[0.875rem] font-semibold text-ink">{`${i + 1}. ${art.title ?? art.id}`}</span>
                        <span className="text-[0.8125rem] tabular-nums text-ink-muted">{text({ sv: `${art.tecken.toLocaleString("sv-SE")} tecken`, en: `${art.tecken.toLocaleString("en-GB")} characters` })}</span>
                      </div>
                      <p className="mt-1 max-w-[80ch] break-words text-[0.8125rem] leading-6 text-ink-muted">{art.utdrag}</p>
                    </li>
                  ))}
                </ol>
              ) : (
                <p className="text-[0.875rem] text-ink-muted">{text({ sv: "Inga artiklar hade hämtats för den frågan.", en: "No articles would be retrieved for that question." })}</p>
              )}
            </div>
          ) : null}
        </div>
      </div>
    </Panelkort>
  );
}
