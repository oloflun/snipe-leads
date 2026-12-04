import { redirect } from "next/navigation";
import { STARTSIDA } from "@/lib/crm/adress";
import { resolveDashboardState } from "@/lib/data/dashboard";

export const dynamic = "force-dynamic";

/**
 * Kvitton i Snajp CRM (steg 5.13, `/dashboard/kvitton`). Produkten `bookkeeping` är vilande sedan 2026-10-17
 * (lib/routes.ts: VILANDE_PRODUKTER) och når bara plattformsadmin (KV-01, KV-02, AD-139).
 * Grinden sitter HÄR, i servern, med samma utfall som dagens WorkspaceSection: den som
 * inte är plattformsadmin och skriver adressen själv landar på översikten, utan data.
 * Adminens demovy har ingen kvittoyta (som plattformens poster, AD-017).
 *
 * Saknar arbetsytan produkten visar vyn själv förklaringen (KV-03, `KvittoGrind`), och
 * kvittoproxyn (`/api/snajp-support/kvitton`, KV-04) svarar 404 på varje anrop. Att
 * sidofältet döljer kategorin (lib/crm/navigering.ts) är hövlighet, inte grind.
 */
export default async function KvittonLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const state = await resolveDashboardState();
  if (!state.isPlatformAdmin) redirect(STARTSIDA);
  // Bara i adminens egen arbetsyta: kundbesöket och demon är kundens yta (Anton 2026-12-04).
  if (state.vy !== "admin") redirect(STARTSIDA);
  return children;
}
