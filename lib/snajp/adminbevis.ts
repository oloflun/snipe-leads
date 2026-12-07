import { createHash, createHmac } from "node:crypto";

/**
 * Adminbeviset (orkestratörens beslut 2026-12-06, granskningen S9).
 *
 * Plattformsadmin ska se driftens uppgifter (kostnaden och felets klassnamn)
 * i körningsvyn och spåret när hen besöker en kund, och det besöket går med
 * kundens nyckel. Next-proxyn (app/api/snajp-support/_lib.ts) sätter därför,
 * bara på servern och bara när sessionens användare är plattformsadmin,
 *
 *     X-Snajp-Admin-Bevis: <userId>.<unix-ts>.<hmac>
 *
 * där hmac = HMAC-SHA256(SNAJP_MASTER_API_KEY, "<sha256(kundens nyckel)>|<userId>|<ts>")
 * i hex. Proxyn känner inte kundens id, men båda sidor känner nyckeln: ett
 * bevis för en kund gäller inte för en annan. Backenden
 * (snajp-support/app/api/adminbevis.py) godtar det bara om HMAC:en stämmer,
 * tiden ligger inom fem minuter och id:t står i platform_admins. Kunden kan
 * inte förfalska det utan master-nyckeln.
 */

export const BEVIS_RUBRIK = "X-Snajp-Admin-Bevis";

/** Det som signeras: nyckelns kund, admin och tidpunkten. */
export function bevisunderlag(apiKey: string, userId: string, ts: number): string {
  const kund = createHash("sha256").update(apiKey).digest("hex");
  return `${kund}|${userId}|${ts}`;
}

/** Rubrikens värde. Samma som `signera` i adminbevis.py. */
export function signeraAdminbevis(master: string, apiKey: string, userId: string, ts: number): string {
  const hmac = createHmac("sha256", master).update(bevisunderlag(apiKey, userId, ts)).digest("hex");
  return `${userId}.${ts}.${hmac}`;
}

/**
 * Rubrikerna med beviset satt av servern: varje inkommande variant av
 * rubriken (oavsett skiftläge) tas bort först, så att klienten aldrig kan
 * skicka ett eget. Utan bevis står ingen rubrik med det namnet kvar.
 */
export function medAdminbevis(huvud: Record<string, string>, bevis: string | null): Record<string, string> {
  const namn = BEVIS_RUBRIK.toLowerCase();
  const ut: Record<string, string> = {};
  for (const [k, v] of Object.entries(huvud)) {
    if (k.toLowerCase() !== namn) ut[k] = v;
  }
  if (bevis) ut[BEVIS_RUBRIK] = bevis;
  return ut;
}
