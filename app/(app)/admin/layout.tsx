import { redirect } from "next/navigation";
import { auth } from "@/lib/auth";
import { getPlatformAdmin, getPlatformAdminUtanTvafaktorkrav } from "@/lib/auth/admin";
import { resolveDashboardState } from "@/lib/data/dashboard";

export const dynamic = "force-dynamic";

/**
 * Adminytan i Snajp CRM (steg 5.14, AD-001; på `/admin` sedan steg 7): grinden sitter
 * HÄR, i servern, med samma kontroll och samma utfall som dagens adminyta. Att sidofältet
 * döljer gruppen Plattform för andra (lib/crm/navigering.ts, `roll`) är hövlighet, inte
 * grind. CRM:ets eget skal (app/(app)/layout.tsx) ritas runt den här layouten.
 *
 * 1. Ingen session: inloggningen, med vägen tillbaka (INV-AUTH-002). Avgörs med `auth()`,
 *    inte med admin-uppslaget, som svarar null både utan session och för icke-admin.
 * 2. En admin som stoppas av tvåfaktorn: inrullningen (`/settings/tvafaktor` leder dit,
 *    lib/crm/omdirigering.ts, och till dagens sida med nödbromsen).
 * 3. En inloggad som inte är plattformsadmin: sin startsida, inte en felsida
 *    (Antons krav 2026-11-24 efter kunddemon).
 * 4. Adminens demovy har inga adminkontroller (AD-017): översikten.
 *
 * Grind ett av tre. Adminproxyn `/api/admin/[...path]` frågar `getPlatformAdmin()`
 * igen och kräver master-nyckeln, och backendens `/api/admin/*` kräver den själv.
 */
export default async function AdminLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const session = await auth();
  if (!session?.user?.id) {
    redirect("/login?next=/admin");
  }
  const admin = await getPlatformAdmin();
  if (!admin) {
    if (await getPlatformAdminUtanTvafaktorkrav()) redirect("/settings/tvafaktor");
    redirect("/dashboard");
  }
  const state = await resolveDashboardState();
  if (state.vy === "demo") {
    redirect("/dashboard");
  }
  return children;
}
