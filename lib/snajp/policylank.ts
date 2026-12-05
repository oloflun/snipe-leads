import "server-only";

import { SNAJP_SUPPORT_URL } from "@/app/api/snajp-support/_lib";

/**
 * Letar upp policylänken på kundens webbplats när onboardingen sparas, och när
 * en kund som började med Testa först startar provperioden (P1 Redo att skicka,
 * planen 2026-12-04; lib/actions/onboarding.ts och lib/actions/testlage.ts).
 *
 * Backenden (POST /api/kunduppgifter/policylank) läser startsidan och några
 * vanliga sökvägar, och fyller fältet bara om det är tomt. Sökningen ryms
 * under nio sekunder; svaret väntas in så att Kom igång och Inställningar ›
 * Företaget visar länken redan när arbetsytan öppnas.
 *
 * Fäller aldrig onboardingen: ingen träff, en sajt som inte svarar eller ett
 * fel ger bara en loggrad. Kunden fyller då i länken själv, och beredskapen
 * säger var.
 */
export async function hittaPolicylank(apiKey: string, webbplats: string): Promise<void> {
  if (!webbplats.trim()) return;
  try {
    const svar = await fetch(`${SNAJP_SUPPORT_URL}/api/kunduppgifter/policylank`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-API-Key": apiKey },
      body: JSON.stringify({ webbplats }),
      cache: "no-store",
      signal: AbortSignal.timeout(9_000)
    });
    if (!svar.ok && svar.status !== 422) {
      // 422 är en adress som inte är bolagets egen; den har skanningen redan
      // nekat med skäl. Allt annat loggas.
      console.error(`[onboarding] policylänken söktes inte: ${svar.status}`);
    }
  } catch (error) {
    console.error("[onboarding] policylänken söktes inte:", error);
  }
}
