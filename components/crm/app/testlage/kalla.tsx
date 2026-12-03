"use client";

import { createContext, useContext } from "react";
import type { Testlage } from "@/lib/snajp/testlage";

/**
 * Testkundens läge, läst EN gång i skalet och lämnat vidare (docs/crm/TESTLAGE.md § 2.1).
 *
 * Skalet (`TestlageKalla.tsx`) hämtar läget och lägger det här. Varje vy som ska
 * låsa något i testläget läser `useTestlage()`, aldrig ändpunkten själv: ett anrop
 * per vy hade gett olika svar på samma sida och tio anrop per sidladdning.
 *
 * Bara backendens besked låser upp. `laddat` är falskt tills första svaret
 * kommit, och `last` är sant både i testläge och när läget inte gick att läsa för
 * en arbetsyta som är testkund (`okant`): då visas ytan som låst, inte som öppen.
 */
export type Testlagesbesked = {
  /** Backendens svar, eller null innan det kommit och när det inte gick att läsa. */
  testlage: Testlage | null;
  /** Sant när första läsningen är klar (lyckad eller inte). */
  laddat: boolean;
  /** Sant när ytor ska vara låsta: testläge, eller oläsbart läge för en testkund. */
  last: boolean;
  /** Sant när den inloggade får starta provperioden (arbetsytans ägare). */
  agare: boolean;
  /** Läs om läget, till exempel efter en startad körning eller en startad provperiod. */
  lasOm: () => void;
};

const UTAN: Testlagesbesked = { testlage: null, laddat: false, last: false, agare: false, lasOm: () => {} };

export const TestlageContext = createContext<Testlagesbesked>(UTAN);

/** Läget för den som tittar. Utanför skalet (inloggningen, onboardingen): aldrig låst. */
export function useTestlage(): Testlagesbesked {
  return useContext(TestlageContext);
}

/** Vyns nyckel för sidan där provperioden startas (`adress(bas, PROVPERIOD_NYCKEL)`). */
export const PROVPERIOD_NYCKEL = "installningar/provperiod";
