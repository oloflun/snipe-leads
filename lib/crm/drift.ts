/**
 * Driftens skäl: varför något i Snajps drift inte kördes (tjänsten saknar sin
 * nyckel, krediten är slut, det är avstängt, tjänsten svarade inte, räknaren
 * föll). De säger något om vår drift, inte om kundens sajt eller bolag, och
 * visas bara för plattformsadmin; kunden får en neutral mening. En regel för
 * P7 (JavaScript-läsningen i kunskapsbasen) och P8 (efterkontrollens stängda
 * steg), granskningen av gränssnitten 2026-12-06 (M2).
 *
 * Taket (per hämtning, per dygn, per bolag) och tiden står kvar för alla: de
 * säger något om kundens egen körning. Ett skäl som inte är känt räknas som
 * drift för kunden, så att ett nytt skäl i backenden aldrig når kunden rått.
 *
 * Backenden skickar aldrig kostnaden eller felets klassnamn till kunden
 * (efterkontroll.spar_for_kund, efterkontroll_for_kund).
 */
import type { Localized } from "../i18n.tsx";

export const DRIFTSKAL: ReadonlySet<string> = new Set(["avstangt", "nyckel_saknas", "kredit_slut", "fel", "raknare_fel", "ej_tillganglig"]);

export const arDriftskal = (kod: string | null | undefined): boolean => Boolean(kod && DRIFTSKAL.has(kod));

/**
 * Texten för ett skäl: plattformsadmin får den exakta (`exakt`), kunden den
 * exakta bara för skäl i `forKunden` (taket, tiden), annars `neutral`.
 */
export function driftval(
  kod: string,
  admin: boolean,
  exakt: Localized | undefined,
  neutral: Localized,
  forKunden: readonly string[]
): Localized {
  if (admin) return exakt ?? { sv: kod, en: kod };
  if (exakt && forKunden.includes(kod) && !arDriftskal(kod)) return exakt;
  return neutral;
}
