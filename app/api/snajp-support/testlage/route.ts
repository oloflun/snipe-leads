import { proxyAsTenant } from "../_auth";

export const runtime = "nodejs";
export const maxDuration = 60;

/**
 * Testkundens läge (docs/crm/TESTLAGE.md § 2.1): backendens GET /api/testlage
 * för den INLOGGADE arbetsytan. Tenanten kommer ur sessionen
 * (`proxyAsTenant`), aldrig ur något klienten skickar.
 *
 * Bara GET. Provperiodens start går genom serveråtgärden
 * lib/actions/testlage.ts (ägarrollen, orgnr och adress prövas där) och
 * undantaget genom adminvägarna: ingen av dem ska gå att nå härifrån.
 */
export async function GET() {
  return proxyAsTenant("/api/testlage", { method: "GET" });
}
