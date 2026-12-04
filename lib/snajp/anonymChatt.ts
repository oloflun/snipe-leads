/**
 * Den anonyma chattvägens gräns mot backenden (INV-SEC-010).
 *
 * `app/api/snajp-support/chat/route.ts` tar emot vem som helst: besökaren på
 * snajp.se och kundernas egna chattlänkar. Backendens ChatRequest
 * (snajp-support/app/api/schemas.py) bär fält som bara en inloggad väg får
 * sätta. Skickas de vidare orörda är det besökaren som avgör dem.
 *
 * Varje fält i ChatRequest står i en av de två listorna nedan.
 * tests/invariants/test_inv_sec_010.py fäller ett nytt fält som ingen har
 * klassat: det var så `is_test` kom förbi (fältet lades till i schemat, och
 * den anonyma vägen rördes inte).
 *
 * Ren modul utan importer, så att nodens testkörare prövar den som den är
 * (anonymChatt.test.ts).
 */

/** Fälten en besökare får sätta själv. De går orörda till backenden. */
export const BESOKARENS_FALT = [
  "message",
  "subject",
  "channel",
  "customer_email",
  "customer_name",
  "attachments",
  // Chattfönstrets eget id per skickat meddelande: ett omförsök ger samma jobb tillbaka
  // (snajp-support/app/api/chat.py, 2026-12-01). Besökaren sätter det, och det gäller bara
  // inom besökarens egen chattsession.
  "klient_id",
] as const;

/**
 * Fälten som den anonyma vägen alltid tar bort, oavsett värde.
 *
 * - `arbetsyta` ger agenten kundens interna nyckeltal (2026-10-05). Sätts av
 *   den inloggade testchatten (app/api/snajp-support/testchatt/route.ts).
 * - `is_test` märker körningen som test (2026-12-01). Ärendet räknas då inte
 *   som kundvolym och visas inte bland kundens ärenden, och agenten får
 *   kundens rättningar från testchatten i sin prompt (kalibreringsblocket i
 *   snajp-support/app/agent/support_agent.py). Sätts av testchatten och av
 *   admins kundbesök (app/api/snajp-support/_auth.ts), aldrig av en besökare.
 * - `sida` är sidan en inloggad kund står på i Hjälp och fel. Servern sätter
 *   den i hjälpens egen väg (lib/snajp/hjalp.ts); en besökare har ingen sådan
 *   sida.
 * - `lage` är hjälpens lägesbild (paket, tillägg, roll, testkonto och sidans
 *   val ur fasta listor, planen 2026-12-04 del J1). Servern bygger den ur
 *   sessionen i hjälpens egen väg (lib/snajp/hjalp.ts: hjalpLage), och agenten
 *   får säga det den bär. En besökare som satte den kunde ge sig själv en roll.
 * - `lagesbild` är kundens signerade tal (planen 2026-12-04 del K). Rutan hämtar
 *   den på kundens egen väg och hjälpens väg lämnar den vidare; backenden prövar
 *   signaturen och användaren. En besökare har ingen användare att binda den till.
 */
export const BARA_INLOGGADE_FALT = ["arbetsyta", "is_test", "sida", "lage", "lagesbild"] as const;

/**
 * Tar bort fälten ur en tolkad begäran, på plats. Sant om något togs bort,
 * så att anroparen vet att kroppen ska skrivas om innan den går vidare.
 */
export function rensaAnonymChatt(kropp: Record<string, unknown>): boolean {
  let andrad = false;
  for (const falt of BARA_INLOGGADE_FALT) {
    if (falt in kropp) {
      delete kropp[falt];
      andrad = true;
    }
  }
  return andrad;
}
