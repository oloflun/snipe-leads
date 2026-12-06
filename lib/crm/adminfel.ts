/**
 * Adminvyns felbesked ur ett felsvar från `/api/admin/*` (lib/crm/adminanrop.ts).
 * Ren funktion utan importer, prövad i adminfel.test.ts.
 *
 * - Proxyn skriver sina fel i `error`, backenden sina i `detail` ("Körningen finns
 *   inte."): de står kvar på svenska, som i dagens adminyta, eftersom de är skrivna
 *   för den som rättar miljön.
 * - Ett `detail` med `meddelande` och `message` (supportåtkomsten, P10) går fram på
 *   båda språken: det säger varför kundens innehåll inte visas.
 */
export function adminfelText(kropp: Record<string, unknown> | null | undefined, status: number): { sv: string; en: string } {
  const reserv = { sv: `Adminvyn fick inget svar från backenden (${status}).`, en: `The admin view got no answer from the backend (${status}).` };
  const detail = kropp?.detail;
  if (detail && typeof detail === "object" && !Array.isArray(detail)) {
    const d = detail as Record<string, unknown>;
    if (typeof d.meddelande === "string" && typeof d.message === "string") return { sv: d.meddelande, en: d.message };
  }
  const forklaring = typeof kropp?.error === "string" ? kropp.error : typeof detail === "string" ? detail : null;
  return forklaring ? { sv: forklaring, en: reserv.en } : reserv;
}
