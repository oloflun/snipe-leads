/**
 * Skalets fråga om tillägget Snajp CRM: vad backendens svar på `/v1/me` betyder.
 *
 * Webbens väg `app/api/snajp-support/crm/tillgang/route.ts` frågar backenden och
 * svarar skalet 200 med beskedet. Förut frågade skalet `/v1/me` direkt, och en
 * Leads-kund utan tillägget fick 403: det väntade svaret, men ett rött fel i
 * konsolen på varje sida (sett i main 2026-12-01).
 *
 * Ren fil utan beroenden, så att nodens testkörare läser den som den är
 * (tillgang.test.ts). Koderna är backendens (`crm_v1.tillagg_saknas`) och
 * proxyns (`lib/snajp/tenant.ts`), samma som `lib/crm/api.ts` bär.
 */

/** Beskedet skalet läser: tillägget finns, saknas, eller arbetsytan är inte kopplad än. */
export type Tillgangsbesked = "ja" | "saknas" | "aktiveras";

const KOD_TILLAGG_SAKNAS = "addon_missing";
const KOD_EJ_AKTIVERAD = "ej_aktiverad";

/**
 * Backendens svar som ett besked. `null` betyder att svaret är ett annat fel
 * (utloggad, backenden nere): det är inget besked om tillägget, och vägen
 * skickar det vidare som det är.
 */
export function tillgangAv(status: number, kropp: unknown): Tillgangsbesked | null {
  if (status >= 200 && status < 300) return "ja";
  const k = kropp && typeof kropp === "object" ? (kropp as { detail?: unknown; kod?: unknown }) : null;
  const detalj = k?.detail && typeof k.detail === "object" ? (k.detail as { code?: unknown }) : null;
  const kod = detalj?.code ?? k?.kod;
  if (status === 403 && kod === KOD_TILLAGG_SAKNAS) return "saknas";
  if (status === 409 && kod === KOD_EJ_AKTIVERAD) return "aktiveras";
  return null;
}
