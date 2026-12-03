/**
 * Kvittoproxyns skrivspärr (steg 5.13), samma skydd som kundproxyn
 * (app/api/snajp-support/_auth.ts: `proxyAsTenant`) ger de andra ytorna. Ren fil utan
 * beroenden, prövad i kvittosparr.test.ts; proxyn (`app/api/snajp-support/kvitton/
 * [[...path]]/route.ts`) frågar den innan något når backenden.
 *
 * - **Läsrollen** skriver ingenting: godkänna, byta riktning, ladda upp, skanna och rensa
 *   svarar 403 `lasroll`, som i `proxyAsTenant`. Läsningar (listan, sammanfattningen,
 *   mejlkontot, skanningens förlopp och CSV-exporten) går igenom.
 * - **Kundbesöket** läser bara. Kvittomotorn har inget testläge (kvitton.py läser inte
 *   `is_test`), så en skrivning hade ändrat kundens riktiga underlag och läst kundens
 *   riktiga inkorg. Samma behandling som CRM-registret, som inte heller har testläge:
 *   403 `impersonation_read_only`.
 * - **Assistenten** (`POST /chat`) är en läsning: den hämtar siffror med läsande verktyg
 *   och skriver inget i kundens data (bara körningsloggen). Den är öppen för båda.
 *
 * Svaret bär också `error` som en sträng, så att dagens kvittoyta (components/kvitton/
 * KvittoYta.tsx, som läser `error` eller `detail` som text) visar meningen och inte ett
 * tekniskt fel. Dagens sidor används i dag bara av plattformsadmin i sin egen arbetsyta,
 * där inget av det här slår till.
 */

export const LASROLL_TEXT = "Ditt konto har läsbehörighet. Du kan följa allt, men inte ändra något.";
export const BESOK_TEXT = "Du tittar som kunden. I det läget ändras inga underlag och ingen inkorg läses in.";

/** Skrivningar som ändå bara läser: assistentens frågor. */
const LASANDE_POST = /^chat\/?$/;

export type Kvittosparr = { status: 403; kropp: Record<string, unknown> } | null;

/**
 * `vag` är vägen under `/kvitton` utan inledande snedstreck (`chat`, `abc/godkann`, `""`).
 * Svarar spärren som ska skickas, eller null när anropet får gå vidare.
 */
export function kvittosparr(metod: string, vag: string, vem: { arLasare: boolean; impersonerar: boolean }): Kvittosparr {
  const m = metod.toUpperCase();
  if (m === "GET" || m === "HEAD") return null;
  if (LASANDE_POST.test(vag.replace(/^\/+/, ""))) return null;
  if (vem.arLasare) return { status: 403, kropp: { error: LASROLL_TEXT, kod: "lasroll" } };
  if (vem.impersonerar) {
    return {
      status: 403,
      kropp: {
        error: BESOK_TEXT,
        detail: {
          code: "impersonation_read_only",
          message: "You are viewing as the customer. No documents change and no mailbox is read in that mode.",
          meddelande: BESOK_TEXT
        }
      }
    };
  }
  return null;
}
