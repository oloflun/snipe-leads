import { sqlAsUser } from "@/lib/db";
import { DEMO_TENANT_SLUG } from "@/lib/vy";
import { kundbesokTillatet } from "@/lib/snajp/supportatkomst";

/**
 * Frågan mot databasen bakom supportåtkomsten (planen P10, migration 201).
 * Logiken står i lib/snajp/supportatkomst.ts, som går att pröva utan databas.
 *
 * `supportatkomst_galler` gör om kontrollen att anroparen är plattformsadmin:
 * för alla andra svarar den nej. Flaggan SUPPORTATKOMST_KRAVS av: ingen fråga
 * ställs och svaret är ja.
 */
export async function kundbesokFarOppnas(userId: string, slug: string): Promise<boolean> {
  return kundbesokTillatet(slug, DEMO_TENANT_SLUG, async (s) => {
    const rader = await sqlAsUser<{ galler: boolean | null }>(userId, "select public.supportatkomst_galler($1) as galler", [s]);
    return rader[0]?.galler === true;
  });
}
