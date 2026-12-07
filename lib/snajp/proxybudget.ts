/**
 * Proxyns tidsbudget per väg (app/api/snajp-support/_lib.ts), i en egen fil
 * utan körtidsimporter så att `node --test` kan läsa den.
 *
 * Standardbudgeten (5 × 9 s för GET, 1 × 9 s för POST) är byggd för
 * kallstarten. En POST som själv gör ett nätverksarbete kan ta längre av helt
 * friska skäl och dödades då mitt i: kunden fick "Assistenten har svårt att nå
 * sin motor" fast backenden arbetade.
 *
 * - IMAP-synken och kopplingen av en inkorg (felrapporten 2026-09-21).
 * - Egen domän: backenden väntar upp till 20 s per anrop på Resend, och
 *   Kontrollera gör två (granskningen av P2 2026-12-05, fynd 15).
 *
 * 45 s ryms under routernas maxDuration = 60 med marginal för svarshanteringen.
 */

export const ATTEMPT_TIMEOUT_MS = 9_000;
export const LANGSAM_BUDGET_MS = 45_000;

const LANGSAMMA_POST_VAGAR = ["/api/inbox/sync", "/api/inbox/mailboxes", "/api/sending-domain", "/api/sending-domain/verify"];

export function budgetFor(path: string, metod: string): number {
  const ren = path.split("?")[0];
  if (metod === "POST" && LANGSAMMA_POST_VAGAR.includes(ren)) return LANGSAM_BUDGET_MS;
  return ATTEMPT_TIMEOUT_MS;
}

type Besked = { sv: string; en: string };

const DOMAN_TIDSGRANS: Besked = {
  sv: "Mejlleverantören svarade inte i tid. Domänen kan ändå ha sparats: ladda om sidan och se läget innan du försöker igen.",
  en: "The email provider did not answer in time. The domain may still have been saved: reload the page and check before you try again."
};

const TIDSGRANSBESKED: Record<string, Besked> = {
  "/api/sending-domain": DOMAN_TIDSGRANS,
  "/api/sending-domain/verify": DOMAN_TIDSGRANS
};

/**
 * Beskedet när en långsam väg ändå når tidsgränsen, i leadsvägarnas felform
 * (lib/crm/felkoder.ts: detaljpar). Null för vägar utan eget besked: de får
 * proxyns vanliga svar.
 */
export function tidsgransbesked(
  path: string
): { kod: "tidsgrans"; code: "tidsgrans"; message: string; meddelande: string; message_en: string } | null {
  const ren = path.split("?")[0];
  const b = Object.hasOwn(TIDSGRANSBESKED, ren) ? TIDSGRANSBESKED[ren] : null;
  return b ? { kod: "tidsgrans", code: "tidsgrans", message: b.sv, meddelande: b.sv, message_en: b.en } : null;
}
