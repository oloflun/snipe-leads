"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { CheckCircle2, Inbox } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { ProgressBar } from "@astryxdesign/core/ProgressBar";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { CrmFel } from "@/lib/crm/api";
import { kvittoAnrop, kvittoArbetsyta, mindSkanning, minnsSkanning } from "@/lib/crm/kvittoanrop";
import { handelseUtfall, kronor, skanningstext, type Handelse, type Kvitto, type Skanningsjobb } from "@/lib/crm/kvitton";
import { useLocale, type Localized } from "@/lib/i18n";
import { taligHamtning } from "@/lib/leads/pollning";

/** Uppspelningens takt: ett mejl var 420 ms, som dagens inkorgsruta (KV-25). */
const STEG_MS = 420;
const PULS_MS = 1200;

export type Skanningslage =
  | { fas: "vilar" }
  | { fas: "pagar"; forlopp: { lasta: number; totalt: number } | null }
  | { fas: "klar"; handelser: Handelse[] }
  | { fas: "fel"; fel: Localized };

/**
 * Skanningen av inkorgen (KV-23, KV-24, KV-71): `POST /kvitton/skanning` startar ett jobb,
 * och vyn frågar `GET /kvitton/skanning/{id}` var 1,2 s tills det är klart, med tålig
 * hämtning. Jobbets id minns i sessionStorage (samma nyckel som dagens kvittoyta), så att
 * förloppet följs vidare efter en omladdning. Ett städat jobb (404) är inget fel.
 *
 * Skanningen hämtar alltid de senaste mejlen i inkorgen (KV-192); perioden styr bara vilken
 * lista svaret bär. `klar` får listan ur jobbets svar, så att listan står rätt direkt.
 */
export function useSkanning(period: { fran: string; till: string }, klar: (kvitton: Kvitto[] | null) => void) {
  const [lage, setLage] = useState<Skanningslage>({ fas: "vilar" });
  // Jobbets id sparas per arbetsyta: ett kundbesök följer inte en annan arbetsytas skanning.
  const arbetsyta = kvittoArbetsyta(useDashboard());
  const levande = useRef(true);
  const klarRef = useRef(klar);
  klarRef.current = klar;
  useEffect(() => {
    levande.current = true;
    return () => {
      levande.current = false;
    };
  }, []);

  const folj = useCallback(async (jobbId: string) => {
    setLage({ fas: "pagar", forlopp: null });
    const hamta = taligHamtning(() => kvittoAnrop<Skanningsjobb>(`/skanning/${encodeURIComponent(jobbId)}`));
    try {
      // Tjugo minuter: femtio mejl med ett modellanrop var ryms med marginal. En fallerad
      // hämtning hoppas över; först den femte i rad kastas (taligHamtning, KV-24).
      for (let varv = 0; varv < 1000; varv += 1) {
        const jobb = await hamta();
        if (!levande.current) return;
        if (jobb?.status === "completed") {
          minnsSkanning(arbetsyta, null);
          setLage({ fas: "klar", handelser: jobb.result?.handelser ?? [] });
          klarRef.current(jobb.result?.kvitton ?? null);
          return;
        }
        if (jobb?.status === "failed") {
          minnsSkanning(arbetsyta, null);
          setLage({ fas: "fel", fel: jobb.error ? { sv: jobb.error, en: jobb.error } : { sv: "Skanningen gick inte att slutföra. Försök igen om en stund.", en: "The scan could not be completed. Try again shortly." } });
          return;
        }
        if (jobb) setLage({ fas: "pagar", forlopp: jobb.forlopp ?? null });
        await new Promise((r) => window.setTimeout(r, PULS_MS));
        if (!levande.current) return;
      }
      minnsSkanning(arbetsyta, null);
      setLage({ fas: "vilar" });
    } catch (e) {
      minnsSkanning(arbetsyta, null);
      if (!levande.current) return;
      // Ett städat jobb (en gammal flik, jobb lever en timme): inget att visa, inget fel.
      if (e instanceof CrmFel && e.status === 404) setLage({ fas: "vilar" });
      else setLage({ fas: "fel", fel: e instanceof CrmFel ? e.text : { sv: "Förloppet gick inte att hämta.", en: "The progress could not be loaded." } });
    }
  }, [arbetsyta]);

  // En skanning som pågick när sidan laddades om följs vidare.
  useEffect(() => {
    const id = mindSkanning(arbetsyta);
    if (id) void folj(id);
  }, [folj]);

  const starta = useCallback(async () => {
    setLage({ fas: "pagar", forlopp: null });
    try {
      const start = await kvittoAnrop<{ job_id?: string }>(`/skanning?fran=${period.fran}&till=${period.till}`, { method: "POST" });
      if (!start?.job_id) throw new CrmFel({ sv: "Skanningen kunde inte starta.", en: "The scan could not start." }, 500, null);
      minnsSkanning(arbetsyta, start.job_id);
      await folj(start.job_id);
    } catch (e) {
      setLage({ fas: "fel", fel: e instanceof CrmFel ? e.text : { sv: "Skanningen kunde inte starta.", en: "The scan could not start." } });
    }
  }, [period.fran, period.till, folj]);

  return { lage, starta, stang: () => setLage({ fas: "vilar" }) };
}

/**
 * Förloppet och utfallet där skanningen startades: en rad överst i listan medan den går
 * (KV-24), felet med skälet, och när den är klar inkorgsrutan som spelar upp varje
 * genomläst mejl (KV-25): en ny rad var 420 ms, allt direkt med reducerad rörelse.
 * Raderna är riktiga händelser ur körningen, inte en inspelning.
 */
export function Skanningsrad({ lage, stang }: Readonly<{ lage: Skanningslage; stang: () => void }>) {
  const { text, locale } = useLocale();
  const [visade, setVisade] = useState(0);
  const handelser = lage.fas === "klar" ? lage.handelser : null;

  useEffect(() => {
    setVisade(0);
  }, [handelser]);
  useEffect(() => {
    if (!handelser || visade >= handelser.length) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setVisade(handelser.length);
      return;
    }
    const t = window.setTimeout(() => setVisade((n) => n + 1), STEG_MS);
    return () => window.clearTimeout(t);
  }, [handelser, visade]);

  if (lage.fas === "vilar") return null;
  if (lage.fas === "pagar") {
    return (
      <div className="px-4 pt-4 sm:px-6">
        <Banner
          status="info"
          container="card"
          title={text(skanningstext(lage.forlopp))}
          description={
            <div className="flex flex-col gap-2 pt-1">
              <ProgressBar label={text({ sv: "Skanningens förlopp", en: "Progress of the scan" })} isLabelHidden value={lage.forlopp?.lasta ?? 0} max={Math.max(lage.forlopp?.totalt ?? 1, 1)} isIndeterminate={!lage.forlopp?.totalt} />
              <span>{text({ sv: "Kvittohanteraren läser de senaste mejlen i inkorgen. Du kan lämna sidan, skanningen fortsätter på servern.", en: "The receipt agent is reading the latest emails in the mailbox. You can leave the page, the scan continues on the server." })}</span>
            </div>
          }
        />
      </div>
    );
  }
  if (lage.fas === "fel") {
    return (
      <div className="px-4 pt-4 sm:px-6">
        <Banner status="error" container="card" title={text({ sv: "Skanningen gick inte igenom", en: "The scan did not go through" })} description={text(lage.fel)} endContent={<Button size="sm" variant="ghost" label={text({ sv: "Stäng", en: "Close" })} onClick={stang} />} />
      </div>
    );
  }
  const alla = lage.handelser;
  const klart = visade >= alla.length;
  return (
    <div className="px-4 pt-4 sm:px-6">
      <section className="crm-kallkort flex flex-col gap-2 rounded-[16px] p-4" aria-label={text({ sv: "Inkorgen", en: "Mailbox" })}>
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
          <span className="inline-flex items-center gap-2 text-[0.9375rem] font-semibold text-ink">
            <Icon icon={Inbox} size="sm" color="inherit" />
            {text({ sv: "Inkorgen", en: "Mailbox" })}
          </span>
          <span className="flex items-center gap-2">
            <span role="status" className="text-[0.8125rem] tabular-nums text-ink-muted">
              {klart
                ? alla.length === 1
                  ? text({ sv: "1 mejl genomläst", en: "1 email read" })
                  : text({ sv: `${alla.length} mejl genomlästa`, en: `${alla.length} emails read` })
                : text({ sv: `Läser mejl ${Math.min(visade + 1, alla.length)} av ${alla.length}`, en: `Reading email ${Math.min(visade + 1, alla.length)} of ${alla.length}` })}
            </span>
            <Button size="sm" variant="ghost" label={text({ sv: "Stäng", en: "Close" })} onClick={stang} />
          </span>
        </div>
        {alla.length === 0 ? (
          <p className="text-[0.875rem] text-ink-muted">{text({ sv: "Inga nya mejl i inkorgen.", en: "No new emails in the mailbox." })}</p>
        ) : (
          <ul className="flex max-h-[18rem] flex-col overflow-y-auto border-t border-ink/[0.08]">
            {alla.slice(0, visade).map((h) => {
              const u = handelseUtfall(h);
              return (
                <li key={h.mejl_id} className="flex min-w-0 flex-wrap items-center justify-between gap-x-3 gap-y-1 border-b border-ink/[0.07] py-2 last:border-b-0">
                  <span className="min-w-0 flex-1 truncate text-[0.875rem]">
                    <span className="font-semibold text-ink">{h.avsandare}</span>
                    <span className="ml-2 text-ink-muted">{h.amne}</span>
                  </span>
                  <span className="flex shrink-0 items-center gap-2">
                    {h.belopp || h.belopp_original ? <span className="text-[0.8125rem] font-semibold tabular-nums text-ink">{h.belopp ? kronor(h.belopp, locale) : h.belopp_original}</span> : null}
                    {u.badge ? <Badge variant={u.badge} label={text(u.namn)} /> : <span className="text-[0.8125rem] text-ink-muted">{text(u.namn)}</span>}
                  </span>
                </li>
              );
            })}
          </ul>
        )}
        {klart && alla.length ? (
          <p className="inline-flex items-center gap-2 text-[0.8125rem] text-moss">
            <Icon icon={CheckCircle2} size="sm" color="inherit" />
            {text({ sv: "Klart. Nya underlag står i listan.", en: "Done. New documents are in the list." })}
          </p>
        ) : null}
      </section>
    </div>
  );
}
