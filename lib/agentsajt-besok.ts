/**
 * Agentsajtens biljett under ett kundbesök (planen P10; granskningen 2026-12-06,
 * fynd 1b). Ren logik utan importer, så att den prövas med nodtest
 * (lib/agentsajt-besok.test.ts).
 *
 * Under ett kundbesök får plattformsadminen en biljett med kundens nyckel till
 * supportportalen (support-webb). Biljetten bär då kundbesökets märke och ett
 * slut. Portalen läser bara under ett besök (support-webb/lib/proxynyckel.ts:
 * `besoksbeslut`), och sessionen lever högst till slutet, som är högst
 * supportåtkomstens. Portalen frågar dessutom åtkomsten vid varje anrop, så att
 * ett besök stängs när kunden stänger åtkomsten.
 */

/** Längsta besök i portalen: kundsessionens tolv timmar (support-webb/lib/kundsession.ts). */
export const BESOK_MAX_MS = 12 * 60 * 60 * 1000;
/** Ett besök hos en kund utan gällande åtkomst, när tvånget är av: en timme. */
export const BESOK_UTAN_ATKOMST_MS = 60 * 60 * 1000;

/** Svaret från backendens GET /api/sakerhet/supportatkomst (app/api/sakerhet.py). */
export type Atkomstsvar = { kravs?: boolean; aktiv?: boolean; tillaten_till?: string | null };

/**
 * Besökets slut i epoch-ms, eller `null` när ingen biljett ska ges.
 *
 * - Gällande åtkomst: åtkomstens slut, högst tolv timmar fram.
 * - Annars, med tvånget på (i backenden eller i webben): ingen biljett. Det
 *   gäller också när svaret inte gick att läsa.
 * - Annars (tvånget av): en timme.
 */
export function besoksgrans(indata: { atkomst: Atkomstsvar | null; kravsWebb: boolean; nu: number }): number | null {
  const { atkomst, kravsWebb, nu } = indata;
  const till = atkomst?.aktiv && typeof atkomst.tillaten_till === "string" ? Date.parse(atkomst.tillaten_till) : NaN;
  if (Number.isFinite(till) && till > nu) return Math.min(till, nu + BESOK_MAX_MS);
  // Tvånget på, eller en åtkomst som sägs gälla men saknar giltig tid: ingen biljett.
  if (kravsWebb || atkomst?.kravs || atkomst?.aktiv) return null;
  return nu + BESOK_UTAN_ATKOMST_MS;
}
