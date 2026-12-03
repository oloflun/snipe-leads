"use client";

import { useCallback, useEffect, useState } from "react";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { arbetsytenyckel, lasBesked, sparaBesked, type Beskedslagring } from "@/lib/crm/sparatbesked";

/**
 * Nyckeln för det en vy sparar åt arbetsytan (lib/crm/sparatbesked.ts): sidans
 * identitet ur DashboardContext, med kundbesökets slug och sist namnet som
 * reserv. Med `bas` bär nyckeln också roten, så att förhandsvisningen, demon och
 * `/dashboard` aldrig läser varandras besked. Provutfallen (steg 5.4) använder den utan rot.
 */
export function useArbetsytenyckel(prefix: string, bas?: string): string {
  const { identitet, impersonation, workspaceName } = useDashboard();
  return arbetsytenyckel(prefix, { identitet, slug: impersonation?.slug, namn: workspaceName }, bas);
}

const sessionslagring = (): Beskedslagring | null => {
  try {
    return typeof window === "undefined" ? null : window.sessionStorage;
  } catch {
    return null;
  }
};

/**
 * Det senaste beskedet i en vy, kvar efter en omladdning i den här fliken och en
 * kvart, per arbetsyta och rot. `attSpara` väljer det som sparas (ett besked om
 * något som pågår sparas inte); utan den sparas allt.
 */
export function useSparatBesked<T extends object>(prefix: string, bas: string, attSpara: (b: T | null) => T | null = (b) => b) {
  const nyckel = useArbetsytenyckel(prefix, bas);
  const [besked, setState] = useState<T | null>(null);
  // En annan arbetsyta (eller rot) läser sitt eget besked, aldrig det som stod.
  useEffect(() => setState(lasBesked<T>(sessionslagring(), nyckel)), [nyckel]);
  const setBesked = useCallback(
    (b: T | null) => {
      setState(b);
      sparaBesked(sessionslagring(), nyckel, attSpara(b));
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [nyckel]
  );
  // Det tredje: ett besked som bara visas (inget utfall), och inte rör det sparade.
  return [besked, setBesked, setState] as const;
}
