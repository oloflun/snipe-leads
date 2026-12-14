/**
 * Granskarens rapport och bilder i adminens Felrapporter (planen 2026-12-13, uppgift 2.6): det
 * panelen räknar ut, utan gränssnitt, så att `node --test` kan pröva det.
 * Kör: node --test lib/crm/granskning.test.ts
 *
 * Granskningen kommer ur backenden (`granskning` och `granskning_kunde_inte_lasas` på ärendet i
 * `GET /api/admin/plattformsarenden`, snajp-support/app/granskare/ytan.py), i samma vy som
 * överlämningskortet visar den: kodens fält, modellens fasta fält och granskarens egen bild,
 * aldrig kundens ord. Bilderna följer aldrig med listan. De hämtas en i taget på adminens
 * begäran (`GET /api/admin/plattformsarenden/{id}/granskningar/{granskning}/bilder/{vy}`), som
 * kundens egen bild. Med brytaren GRANSKARE_PA av har inget ärende en granskning.
 */
import type { Overlamning } from "./overlamning.ts";

/** Bildernas vyer i den ordning panelen visar dem (ytan.py: VYER). */
export const GRANSKNINGSVYER = ["bred", "telefon"] as const;
export type Granskningsbildvy = (typeof GRANSKNINGSVYER)[number];

/** Granskningen så som backenden skickar den: kortets rapport, granskningens id och om bilderna gallrats. */
export type Granskning = NonNullable<Overlamning["rapport"]> & {
  id: string;
  /** Bilderna gallras efter 30 dagar (migration 214). Rapporten står kvar. */
  bilder_gallrade: boolean;
};

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Är svaret en granskning? Ett äldre svar, eller ett i fel form, ritar ingenting. */
export function arGranskning(x: unknown): x is Granskning {
  if (!x || typeof x !== "object") return false;
  const g = x as Record<string, unknown>;
  return (
    typeof g.id === "string" &&
    (g.utfall === "rapport" || g.utfall === "overlamning") &&
    Array.isArray(g.bilder) &&
    Array.isArray(g.ror)
  );
}

/** Vyerna vars bild finns kvar att hämta, i panelens ordning. Inga utan ett riktigt id. */
export function bildvyer(g: Granskning): Granskningsbildvy[] {
  if (!UUID.test(g.id)) return [];
  return GRANSKNINGSVYER.filter((vy) => g.bilder.includes(vy));
}

/** Adressen till en av granskarens bilder genom adminproxyn. Kastar för ett id i fel form. */
export function granskningsbildvag(arendeId: string, granskningId: string, vy: Granskningsbildvy): string {
  if (!UUID.test(arendeId) || !UUID.test(granskningId) || !(GRANSKNINGSVYER as readonly string[]).includes(vy)) {
    throw new Error("Bildens adress byggs bara av ärendets och granskningens id och en känd vy.");
  }
  return `/plattformsarenden/${arendeId}/granskningar/${granskningId}/bilder/${vy}`;
}

/**
 * Vad panelens rad Granskaren såg under Rapporten visar: en rapport, att granskningen lämnade
 * över, att den inte gick att läsa, eller ingenting (null). Står raden där visar
 * överlämningskortet den inte en gång till.
 */
export type Granskningslage = "rapport" | "lamnade" | "olast" | null;

export function granskningslage(a: { granskning?: unknown; granskning_kunde_inte_lasas?: boolean }): Granskningslage {
  if (arGranskning(a.granskning)) return a.granskning.utfall === "rapport" ? "rapport" : "lamnade";
  return a.granskning_kunde_inte_lasas === true ? "olast" : null;
}
