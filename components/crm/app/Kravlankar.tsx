"use client";

import { useCallback } from "react";
import { Button } from "@astryxdesign/core/Button";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { useHjalpOppnare } from "@/components/crm/app/HjalpOppnare";
import { fragaOmKrav, kravlank, type Kravlank, type Kravsvar } from "@/lib/crm/beredskap";
import { farValjaMejlvag } from "@/lib/crm/mejl";
import { useLocale } from "@/lib/i18n";

/**
 * Får den som tittar åtgärda kraven som bara arbetsytans ägare åtgärdar (mejlvalet,
 * avsändaren, svarsvägen)? Säljaren och läsaren får veta att en admin behöver välja
 * i stället för en länk till en låst sida (tillägg A punkt 6).
 */
export function useFarValjaMejlvag(): boolean {
  return farValjaMejlvag(useDashboard());
}

/**
 * Kravet bakom ett stopp som länk eller besked, för den som tittar: vyn ger kravet ur
 * svaret (`krav`) och får det `Kravlankar` ritar (lib/crm/beredskap.ts: `kravlank`).
 */
export function useKravlank(bas: string): (krav: Kravsvar | null | undefined) => Kravlank | null {
  const { products } = useDashboard();
  const far = useFarValjaMejlvag();
  return useCallback((krav) => kravlank(krav, bas, products, far), [bas, products, far]);
}

/**
 * Vägen ur ett stoppat utskick: en knapp till fältet som åtgärdar kravet (Åtgärda), eller
 * beskedet när ingen länk hjälper. Står under skälen i felraden på varje väg som
 * godkänner och skickar: leadslistan, utkasten, körningen, kampanjen och
 * konversationen (granskningen av P1, 2026-12-05). En per krav
 * (`unikaKravlankar`). Sist Fråga Snajp (P4), som öppnar Hjälprutan där den finns, med en
 * osänd fråga om kraven i fältet (`fragaOmKrav`); Snajp har då redan fått stoppet som ett
 * ärende (snajp-support/app/leads/stoppat_utskick.py).
 */
export function Kravlankar({ lankar }: Readonly<{ lankar?: readonly Kravlank[] | null }>) {
  const { text } = useLocale();
  const oppnaHjalp = useHjalpOppnare();
  if (!lankar?.length) return null;
  return (
    <span data-kravlankar className="mt-2 flex flex-wrap items-center gap-2">
      {lankar.map((l) =>
        l.href ? (
          <Button key={l.nyckel} size="sm" variant="secondary" label={text(l.etikett)} href={l.href} />
        ) : l.not ? (
          <span key={l.nyckel} data-krav-not={l.nyckel}>
            {text(l.not)}
          </span>
        ) : null
      )}
      {oppnaHjalp ? <Button size="sm" variant="ghost" label={text({ sv: "Fråga Snajp", en: "Ask Snajp" })} onClick={() => oppnaHjalp(text(fragaOmKrav(lankar)))} /> : null}
    </span>
  );
}
