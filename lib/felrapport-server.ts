import { backendBas } from "@/app/api/snajp-support/_lib";

/**
 * Serverns del av felrapporteringen (lib/felrapport.ts): vägen till backenden.
 * Egen fil, eftersom en route-fil bara får exportera sina HTTP-metoder, och
 * både `app/api/felrapport/route.ts` och `instrumentation.ts` skickar härifrån.
 */

/**
 * Rapporten till backenden under master-nyckeln, utan användar-id: det är
 * systemet som rapporterar, inte en plattformsadmin. Fyra sekunder räcker;
 * svarar backenden inte är felet redan loggat där det uppstod.
 */
export async function skickaTillBackenden(kropp: Record<string, string | number>): Promise<void> {
  const nyckel = process.env.SNAJP_MASTER_API_KEY;
  if (!nyckel) {
    console.error("felrapport: SNAJP_MASTER_API_KEY är inte satt i den här miljön; felet skickades inte vidare.");
    return;
  }
  await fetch(`${backendBas()}/api/felrapporter`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-API-Key": nyckel },
    body: JSON.stringify(kropp),
    cache: "no-store",
    signal: AbortSignal.timeout(4000)
  });
}
