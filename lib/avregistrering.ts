import { sql } from "@/lib/db";
import { utfallUr, type Utfall } from "@/lib/avregistreringsutfall";

/**
 * Löser in en avregistreringskod. Den enda vägen in: sidorna `/avregistrera/<kod>` och
 * `/a/<kod>` (knappen) och routen för ett klick utan bekräftelse
 * (`/api/avregistrera/<kod>`, List-Unsubscribe-Post) går alla hit.
 *
 * `avregistrera_via_token` är security definer och den enda dörr en oautentiserad
 * besökare har in i `suppressions` (migration 046/049). Koden slås upp som den står,
 * så både de gamla 32-teckenskoderna och de nya 16-teckenskoderna gäller.
 */
export async function losIn(kod: string): Promise<Utfall> {
  try {
    const rader = await sql<{ avregistrera_via_token: string }>(
      "select public.avregistrera_via_token($1) as avregistrera_via_token",
      [kod]
    );
    return utfallUr(rader[0]?.avregistrera_via_token);
  } catch {
    // Felet loggas av pg-lagret; besökaren ska få ett besked som går att agera på.
    return "fel";
  }
}
