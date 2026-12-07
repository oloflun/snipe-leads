import { sqlAsUser } from "@/lib/db";
import { loggaKundbesok, type Besokare } from "@/lib/snajp/kundbesokslogg";

/**
 * Kundbesökets rad i åtkomstloggen, mot databasen (planen P10, steg 7). Anropas
 * av varje proxyväg som vidarebefordrar ett anrop till backenden: kundproxyn
 * (app/api/snajp-support/_auth.ts), bokföringen, kvittona och CRM:ets bilagor
 * och synk. Gör ingenting utanför ett kundbesök, och kastar aldrig.
 */
export function loggaOmKundbesok(b: Besokare, metod: string, vag: string): Promise<void> {
  return loggaKundbesok((userId, sql, parametrar) => sqlAsUser(userId, sql, parametrar), b, metod, vag);
}
