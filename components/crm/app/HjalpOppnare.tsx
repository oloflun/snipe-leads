"use client";

import { createContext, useContext, type ReactNode } from "react";

/**
 * Vägen till Hjälprutan för en knapp långt ned i en vy (planen 2026-12-04, P4: Fråga Snajp
 * i felraden). Ramen (CrmRam.tsx) ger funktionen som öppnar samma ruta som Hjälp i
 * arbetsytemenyn, eller null där hjälpen saknas (demon, utan inloggning). Knappen visas
 * bara när det finns en ruta att öppna.
 *
 * Bara öppningen: rutan själv går som förut genom hjälpens egna vägar, med identiteten ur
 * sessionen (INV-HJALP-001/002). Knappen skickar inga uppgifter. `utkast` är en fråga
 * som står osänd i rutans fält (Fråga Snajp: kravet med beredskapens rubrik,
 * lib/crm/beredskap.ts `fragaOmKrav`; granskningen 2026-12-06, A4). Kunden skickar den
 * själv, eller skriver om den.
 */
const Oppnare = createContext<((utkast?: string) => void) | null>(null);

export function HjalpOppnare({ varde, children }: Readonly<{ varde: ((utkast?: string) => void) | null; children: ReactNode }>) {
  return <Oppnare.Provider value={varde}>{children}</Oppnare.Provider>;
}

export function useHjalpOppnare(): ((utkast?: string) => void) | null {
  return useContext(Oppnare);
}
