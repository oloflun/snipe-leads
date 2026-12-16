"use client";

/**
 * Listorna bakom talen i kortet Fel och eskaleringar på Admin-översikten: eskalerade
 * ärenden per kund, felrapporterna och demoförfrågningarna. De står i SAMMA kort som
 * talen, under felen, med kortets radform (en prick, rubrik, en dämpad rad och läget till
 * höger), och talen leder hit. Ingen egen ruta: CLAUDE.md, "En ny funktion byggs in i den
 * befintliga ytan".
 *
 * Beteendet är dagens (components/admin/Felrapporter.tsx i Kunder & Data): samma lista,
 * samma filter med Öppna förvalt, samma ordning, och en rad som just bytt läge står kvar
 * under filtret tills filtret byts. Raden öppnar posten i en panel från höger
 * (`?felrapport=<id>`, FelrapportPanel.tsx) i stället för att fällas ut på plats.
 *
 * Mejlens länkar (snajp-support/app/notifications/prioriterat_mejl.py):
 * - `/admin?felrapport=<id>` öppnar panelen, väljer ett filter som visar raden, markerar
 *   den och rullar dit.
 * - `/admin/kunder?arende=<id>` leds hit (app/(app)/admin/kunder/page.tsx) som
 *   `/admin?arende=<id>` och rullar till Eskalerade ärenden. Ärendet självt går inte att
 *   öppna: backenden har ingen adminväg som hämtar ett ärende över alla kunder. Kundens
 *   ärenden läses under ett kundbesök (Öppna), som loggas, som Flytt till main kräver
 *   innan kundens mejl visas.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { CalendarClock } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { Selector } from "@astryxdesign/core/Selector";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import { Icon } from "@astryxdesign/core/Icon";
import { FelrapportPanel, Lagesetikett } from "@/components/crm/app/admin/FelrapportPanel";
import { OppnaKund } from "@/components/crm/app/admin/kunder/OppnaKund";
import { Postchip, Prick } from "@/components/crm/app/kit";
import { Kortfel, Radskelett, useTal } from "@/components/crm/app/oversiktdelar";
import { ADMIN, a } from "@/lib/admin/sprak";
import { FILTER, ersatt, kaRad, passarFilter, synligaArenden, type AdminArende, type Filter } from "@/lib/admin/plattformsarenden";
import {
  ANKARE,
  ARENDE_PARAM,
  FELRAPPORT_PARAM,
  VISA_FORST,
  arendeUrAdress,
  delaArenden,
  demofalt,
  eskaleradePerKund,
  filterSomVisar,
  forstaRader,
  lageston,
  ordnaDemo,
  stoppetsRad
} from "@/lib/crm/adminfelrapporter";
import { oppnaStoppade } from "@/lib/crm/admin";
import { lasFelrapporter } from "@/lib/crm/adminfelrapportanrop";
import { adress } from "@/lib/crm/adress";
import type { TenantRow } from "@/lib/data/admin";
import { useLocale } from "@/lib/i18n";

/**
 * Felrapportlistan, hämtad en gång för hela översikten: talet Felrapporter, öppna, raden
 * om demoförfrågningarna och listorna läser samma svar, och ett lägesbyte ersätter
 * ärendet i det, så att talet följer med utan att listan hämtas om.
 */
export function useFelrapportlista() {
  const [data, setData] = useState<AdminArende[] | null>(null);
  const [fel, setFel] = useState<unknown>(null);
  const [laddar, setLaddar] = useState(true);
  const igen = useCallback(() => {
    setLaddar(true);
    lasFelrapporter()
      .then((d) => {
        setData(d);
        setFel(null);
      })
      .catch((e) => setFel(e))
      .finally(() => setLaddar(false));
  }, []);
  useEffect(() => igen(), [igen]);
  const uppdatera = useCallback((nytt: AdminArende) => setData((forra) => (forra ? ersatt(forra, nytt) : forra)), []);
  return { data, fel, laddar, igen, uppdatera };
}

export type Felrapportlista = ReturnType<typeof useFelrapportlista>;

/** Kundens sida under Kunder (steg 5.15). */
const KUNDPROFIL = (bas: string, id: string) => adress(bas, `admin/kunder/${encodeURIComponent(id)}`);

/** Rubriken för en del av kortet: samma vikt som felens lista ovanför, med antalet som etikett. */
function Delrubrik({ id, children, antal, hoger }: Readonly<{ id: string; children: string; antal?: string | null; hoger?: React.ReactNode }>) {
  return (
    <div className="flex min-w-0 flex-wrap items-center justify-between gap-x-3 gap-y-2">
      <h3 id={id} className="flex min-w-0 items-center gap-2 text-[0.875rem] font-semibold text-ink">
        {children}
        {antal != null ? <Badge variant="neutral" label={<span className="tabular-nums">{antal}</span>} /> : null}
      </h3>
      {hoger}
    </div>
  );
}

/** En rad som öppnar posten i panelen. Kortradens form (oversiktdelar.tsx), som knapp och med markering. */
function Postrad({
  id,
  vald,
  rubrik,
  under,
  ton,
  slut,
  oppna
}: Readonly<{ id: string; vald: boolean; rubrik: string; under: React.ReactNode; ton: Parameters<typeof Prick>[0]["ton"]; slut: React.ReactNode; oppna: () => void }>) {
  return (
    <li id={id} className="scroll-mt-24">
      <button
        type="button"
        onClick={oppna}
        aria-current={vald ? "true" : undefined}
        className={`crm-tradrad flex min-h-11 w-full flex-wrap items-center gap-x-3 gap-y-1.5 rounded-[10px] px-2 py-2 text-left sm:flex-nowrap ${vald ? "crm-tradrad-vald" : ""}`}
      >
        <Prick ton={ton} />
        <span className="flex min-w-0 flex-1 flex-col">
          <span className="truncate text-[0.875rem] font-semibold text-ink">{rubrik}</span>
          <span className="line-clamp-2 text-[0.8125rem] text-ink-muted">{under}</span>
        </span>
        {/* På smal skärm står etiketterna under rubriken: agentens etikett är lång och fick
            annars rubriken att krympa till ingenting (sett i bild 2026-12-16). */}
        <span className="flex w-full flex-wrap gap-1 pl-5 sm:w-auto sm:shrink-0 sm:flex-col sm:flex-nowrap sm:items-end sm:pl-0">{slut}</span>
      </button>
    </li>
  );
}

/**
 * Den kodande agentens spår på raden: varvet och läget ("Agent v2 · Granskas", eller "Agent v1 ·
 * Väntar på dig" när en ändring i backenden väntar på en människas merge). Hela spåret, länken
 * till ändringsbegäran och knappen som stoppar agenten står i panelen (FelrapportPanel.tsx:
 * KodandeAgenten): raden är en knapp, och en länk i en knapp går inte att trycka på för sig.
 */
function kaRadText(x: AdminArende, locale: Parameters<typeof a>[1]): string | null {
  const rad = kaRad(x.ka_varv);
  if (!rad) return null;
  const nyckel = `frKaLage_${rad.lage}`;
  const lage = nyckel in ADMIN ? a(nyckel, locale) : rad.lage;
  return `${a("frKa", locale)} v${rad.varv} · ${lage}`;
}

/** Första raden i en text, för radens rubrik. Hela texten står i panelen. */
const forstaRaden = (s: string) => s.split("\n").find((r) => r.trim())?.trim() ?? "";

export function Felrapportlistor({
  bas,
  tenants,
  tenantsFel,
  tenantsIgen,
  rapporter
}: Readonly<{
  bas: string;
  tenants: TenantRow[] | null;
  tenantsFel: unknown;
  tenantsIgen: () => void;
  rapporter: Felrapportlista;
}>) {
  const { text, locale } = useLocale();
  const tal = useTal();
  const params = useSearchParams();
  const router = useRouter();
  const vag = usePathname();

  const valdId = params?.get(FELRAPPORT_PARAM) ?? null;
  const arendeId = arendeUrAdress(params?.get(ARENDE_PARAM));

  const [filter, setFilter] = useState<Filter>("oppna");
  // Ärenden admin bytt läge på under det här filtret: de står kvar tills filtret byts (som i dagens).
  const [kvar, setKvar] = useState<ReadonlySet<string>>(() => new Set());
  const [allaFel, setAllaFel] = useState(false);
  const [allaDemo, setAllaDemo] = useState(false);
  const [allaStoppade, setAllaStoppade] = useState(false);
  const [allaKunder, setAllaKunder] = useState(false);

  const { felrapporter, stoppade, demo } = useMemo(() => delaArenden(rapporter.data ?? []), [rapporter.data]);
  const ordnadeStoppade = useMemo(() => ordnaDemo(stoppade), [stoppade]);
  const synligaFel = useMemo(() => synligaArenden(felrapporter, filter, kvar), [felrapporter, filter, kvar]);
  const ordnadDemo = useMemo(() => ordnaDemo(demo), [demo]);
  const kunder = useMemo(() => eskaleradePerKund(tenants ?? []), [tenants]);
  const vald = valdId ? (rapporter.data?.find((x) => x.id === valdId) ?? null) : null;

  // Mejlets länk: ett filter som visar raden, och rullning dit en gång när listan kommit.
  // Bara för rapporten adressen bar när sidan öppnades: en rad man trycker på står redan där man ser den.
  const franAdress = useRef(valdId);
  useEffect(() => {
    if (!vald || franAdress.current !== vald.id) return;
    franAdress.current = null;
    if (!vald.demoforfragan) setFilter((f) => filterSomVisar(vald.status, f));
    window.requestAnimationFrame(() => document.getElementById(`felrapport-${vald.id}`)?.scrollIntoView({ block: "center" }));
  }, [vald]);
  const rulladArende = useRef<string | null>(null);
  useEffect(() => {
    if (!arendeId || !tenants || rulladArende.current === arendeId) return;
    rulladArende.current = arendeId;
    window.requestAnimationFrame(() => document.getElementById(ANKARE.eskalerade)?.scrollIntoView({ block: "start" }));
  }, [arendeId, tenants]);

  const sattPanel = (id: string | null) => {
    const q = new URLSearchParams(params?.toString() ?? "");
    if (id) q.set(FELRAPPORT_PARAM, id);
    else q.delete(FELRAPPORT_PARAM);
    const fraga = q.toString();
    router.replace(fraga ? `${vag}?${fraga}` : (vag ?? ""), { scroll: false });
  };

  const uppdatera = (nytt: AdminArende) => {
    if (!nytt.demoforfragan && !passarFilter(nytt.status, filter)) setKvar((forra) => new Set(forra).add(nytt.id));
    rapporter.uppdatera(nytt);
  };

  const tid = (v: string) => <Timestamp value={v} format="relative" />;
  const listaFel = forstaRader(synligaFel, allaFel, valdId);
  const listaDemo = forstaRader(ordnadDemo, allaDemo, valdId);
  const listaStoppade = forstaRader(ordnadeStoppade, allaStoppade, valdId);
  const listaKunder = allaKunder ? kunder : kunder.slice(0, VISA_FORST);
  const visaAlla = (antal: number, satt: () => void) => (
    <div className="pt-1">
      <Button size="sm" variant="ghost" label={text({ sv: `Visa alla ${tal(antal)}`, en: `Show all ${tal(antal)}` })} onClick={satt} />
    </div>
  );
  const rapportfel = rapporter.fel && !rapporter.data;

  return (
    <>
      {/* Eskalerade ärenden per kund: talet i kortet, fördelat. */}
      <section id={ANKARE.eskalerade} aria-labelledby="admin-eskalerade" className="flex scroll-mt-24 flex-col gap-2 border-t border-ink/[0.08] pt-3">
        <Delrubrik id="admin-eskalerade" antal={tenants ? tal(kunder.length) : null}>
          {text({ sv: "Eskalerade ärenden per kund", en: "Escalated tickets per customer" })}
        </Delrubrik>
        {arendeId ? (
          <p role="status" className="text-[0.8125rem] text-ink2">
            {text({
              sv: "Länken gällde ett eskalerat ärende. Det går inte att öppna härifrån, eftersom backenden bara lämnar antalet per kund. Öppna kunden och läs ärendet under Support.",
              en: "The link was for an escalated ticket. It cannot be opened from here, because the backend only gives the number per customer. Open the customer and read the ticket under Support."
            })}
          </p>
        ) : null}
        {tenantsFel && !tenants ? (
          <Kortfel igen={tenantsIgen} />
        ) : !tenants ? (
          <Radskelett antal={2} />
        ) : kunder.length === 0 ? (
          <p className="text-[0.875rem] text-ink-muted">{text({ sv: "Ingen kund har ett eskalerat ärende.", en: "No customer has an escalated ticket." })}</p>
        ) : (
          <>
            <ul className="-mx-2 flex flex-col">
              {listaKunder.map((k) => (
                <li key={k.id} className="flex min-h-11 items-center gap-3 px-2 py-1.5">
                  <span className="min-w-0 flex-1">
                    <Postchip namn={k.namn} href={KUNDPROFIL(bas, k.id)} storlek="sm" label={text({ sv: `Öppna kundprofilen för ${k.namn}`, en: `Open the customer profile for ${k.namn}` })} />
                  </span>
                  <span className="shrink-0 text-[0.875rem] font-semibold tabular-nums text-ink">
                    {k.antal === 1 ? text({ sv: "1 ärende", en: "1 ticket" }) : text({ sv: `${tal(k.antal)} ärenden`, en: `${tal(k.antal)} tickets` })}
                  </span>
                  {k.slug ? (
                    <span className="shrink-0">
                      <OppnaKund slug={k.slug} namn={k.namn} ikon />
                    </span>
                  ) : null}
                </li>
              ))}
            </ul>
            {!allaKunder && kunder.length > VISA_FORST ? visaAlla(kunder.length, () => setAllaKunder(true)) : null}
            <p className="text-[0.8125rem] text-ink-muted">
              {text({
                sv: "Ögat öppnar kundens arbetsyta i admin-läge. Besöket loggas, och ärendena står under Support.",
                en: "The eye opens the customer's workspace in admin mode. The visit is logged, and the tickets are under Support."
              })}
            </p>
          </>
        )}
      </section>

      {/* Felrapporterna ur Hjälprutan. */}
      <section id={ANKARE.felrapporter} aria-labelledby="admin-felrapporter" className="flex scroll-mt-24 flex-col gap-2 border-t border-ink/[0.08] pt-3">
        <Delrubrik
          id="admin-felrapporter"
          antal={rapporter.data ? tal(synligaFel.length) : null}
          hoger={
            <span className="w-48 max-w-full">
              <Selector
                label={a("frFilter", locale)}
                isLabelHidden
                size="sm"
                variant="secondary"
                value={filter}
                onChange={(v) => {
                  if (!v) return;
                  setFilter(v as Filter);
                  setKvar(new Set());
                }}
                options={FILTER.map((f) => ({ value: f, label: a(`frFilter_${f}`, locale) }))}
              />
            </span>
          }
        >
          {a("frRubrik", locale)}
        </Delrubrik>
        {rapportfel ? (
          <Kortfel igen={rapporter.igen} />
        ) : !rapporter.data ? (
          <Radskelett antal={3} />
        ) : synligaFel.length === 0 ? (
          <p className="text-[0.875rem] text-ink-muted">{a(felrapporter.length === 0 ? "frTomt" : "frTomtFilter", locale)}</p>
        ) : (
          <>
            <ul className="-mx-2 flex flex-col">
              {listaFel.map((x) => (
                <Postrad
                  key={x.id}
                  id={`felrapport-${x.id}`}
                  vald={x.id === valdId}
                  ton={lageston(x.status)}
                  rubrik={`${x.nummer} · ${forstaRaden(x.hande) || x.sida}`}
                  under={
                    <>
                      {x.rapportor_namn ?? a("frAktor_kund", locale)} · {x.kund_tenant_slug} · {tid(x.updated_at || x.created_at)}
                      {kvar.has(x.id) && !passarFilter(x.status, filter) ? <span className="block">{a("frAndradDoljs", locale)}</span> : null}
                    </>
                  }
                  slut={
                    <>
                      <Lagesetikett status={x.status} />
                      {x.besok_av_admin ? <Badge variant="red" label={a("frBesokAvAdmin", locale)} /> : null}
                      {kaRadText(x, locale) ? (
                        // Väntar på dig (uppgift 5.3): samma etikett, i den ton som säger att du har nästa drag.
                        <Badge variant={kaRad(x.ka_varv)?.lage === "vantar_manniska" ? "yellow" : "neutral"} label={kaRadText(x, locale)} />
                      ) : null}
                    </>
                  }
                  oppna={() => sattPanel(x.id)}
                />
              ))}
            </ul>
            {!allaFel && synligaFel.length > VISA_FORST ? visaAlla(synligaFel.length, () => setAllaFel(true)) : null}
          </>
        )}
      </section>

      {/* Stoppade utskick (P4): systemets anmälan att en kund fastnat på ett krav. Ett ärende per kund och krav,
          som räknar stoppen och dygnen och stängs av sig självt när kravet är uppfyllt (granskningen 2026-12-06). */}
      <section id={ANKARE.stoppade} aria-labelledby="admin-stoppade-utskick" className="flex scroll-mt-24 flex-col gap-2 border-t border-ink/[0.08] pt-3">
        <Delrubrik id="admin-stoppade-utskick" antal={rapporter.data ? tal(oppnaStoppade(stoppade)) : null}>
          {text({ sv: "Stoppade utskick", en: "Stopped emails" })}
        </Delrubrik>
        {rapportfel ? null : !rapporter.data ? (
          <Radskelett antal={2} />
        ) : ordnadeStoppade.length === 0 ? (
          <p className="text-[0.875rem] text-ink-muted">
            {text({ sv: "Inga kunders utskick har stoppats av ett krav.", en: "No customer's emails have been stopped by a requirement." })}
          </p>
        ) : (
          <>
            <ul className="-mx-2 flex flex-col">
              {listaStoppade.map((x) => {
                const rad = stoppetsRad(x);
                // Rubriken ur beredskapen (backendens `stopp`), annars kravets nyckel.
                const namn = rad.rubrik ? text(rad.rubrik) : (rad.krav ?? forstaRaden(x.gjorde));
                const rakning = text({
                  sv: `${tal(rad.dygn)} dygn · ${tal(rad.antal)} stopp`,
                  en: `${tal(rad.dygn)} ${rad.dygn === 1 ? "day" : "days"} · ${tal(rad.antal)} ${rad.antal === 1 ? "stop" : "stops"}`
                });
                return (
                  <Postrad
                    key={x.id}
                    id={`felrapport-${x.id}`}
                    vald={x.id === valdId}
                    ton={lageston(x.status)}
                    rubrik={`${x.nummer} · ${namn}`}
                    under={
                      <>
                        {x.kund_tenant_slug} · {rakning}
                        {rad.senast ? ` · ${text({ sv: "senast", en: "last" })} ${rad.senast}` : null} · {tid(x.updated_at || x.created_at)}
                      </>
                    }
                    slut={<Lagesetikett status={x.status} />}
                    oppna={() => sattPanel(x.id)}
                  />
                );
              })}
            </ul>
            {!allaStoppade && ordnadeStoppade.length > VISA_FORST ? visaAlla(ordnadeStoppade.length, () => setAllaStoppade(true)) : null}
          </>
        )}
      </section>

      {/* Demoförfrågningarna från /boka-demo: samma lista i backenden, men inga felrapporter. */}
      <section id={ANKARE.demo} aria-labelledby="admin-demoforfragningar" className="flex scroll-mt-24 flex-col gap-2 border-t border-ink/[0.08] pt-3">
        <Delrubrik id="admin-demoforfragningar" antal={rapporter.data ? tal(demo.length) : null}>
          {text({ sv: "Demoförfrågningar", en: "Demo requests" })}
        </Delrubrik>
        {rapportfel ? null : !rapporter.data ? (
          <Radskelett antal={2} />
        ) : ordnadDemo.length === 0 ? (
          <p className="text-[0.875rem] text-ink-muted">{text({ sv: "Inga demoförfrågningar än.", en: "No demo requests yet." })}</p>
        ) : (
          <>
            <ul className="-mx-2 flex flex-col">
              {listaDemo.map((x) => {
                const f = demofalt(x.hande);
                const vem = [f.namn, f.foretag].filter(Boolean).join(", ");
                return (
                  <Postrad
                    key={x.id}
                    id={`felrapport-${x.id}`}
                    vald={x.id === valdId}
                    ton={lageston(x.status)}
                    rubrik={`${x.nummer} · ${vem || text({ sv: "Demoförfrågan", en: "Demo request" })}`}
                    under={
                      <>
                        {f.tid ? (
                          <span className="inline-flex items-center gap-1">
                            <Icon icon={CalendarClock} size="xsm" color="inherit" />
                            {f.tid}
                            {" · "}
                          </span>
                        ) : null}
                        {tid(x.created_at)}
                      </>
                    }
                    slut={<Lagesetikett status={x.status} />}
                    oppna={() => sattPanel(x.id)}
                  />
                );
              })}
            </ul>
            {!allaDemo && ordnadDemo.length > VISA_FORST ? visaAlla(ordnadDemo.length, () => setAllaDemo(true)) : null}
          </>
        )}
      </section>

      <FelrapportPanel oppen={valdId != null} arende={vald} laddar={rapporter.laddar || (!rapporter.data && !rapporter.fel)} stang={() => sattPanel(null)} uppdatera={uppdatera} />
    </>
  );
}
