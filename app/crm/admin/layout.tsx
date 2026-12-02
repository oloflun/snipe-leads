import { redirect } from "next/navigation";
import { auth } from "@/lib/auth";
import { getPlatformAdmin, getPlatformAdminUtanTvafaktorkrav } from "@/lib/auth/admin";
import { resolveDashboardState } from "@/lib/data/dashboard";
import { startsidaForInloggad } from "@/lib/vaxling-server";

export const dynamic = "force-dynamic";

/**
 * Plattformsgruppen i Snajp CRM (steg 5.14, AD-001): grinden sitter HÄR, i servern,
 * med samma kontroll och samma utfall som dagens app/admin/layout.tsx. Att sidofältet
 * döljer gruppen Plattform för andra (lib/crm/navigering.ts, `roll`) är hövlighet,
 * inte grind. CRM:ets eget skal (app/crm/layout.tsx) ritas runt den här layouten.
 *
 * 1. Ingen session: inloggningen, med vägen tillbaka.
 * 2. En admin som stoppas av tvåfaktorn: tvåfaktorsidan.
 * 3. En inloggad som inte är plattformsadmin: sin startsida (arbetsytan eller CRM:et),
 *    som dagens adminyta sedan 2026-11-24, inte en felsida.
 * 4. Adminens demovy har inga adminkontroller (AD-017): översikten i CRM:et.
 *
 * Grind ett av tre. Adminproxyn `/api/admin/[...path]` frågar `getPlatformAdmin()`
 * igen och kräver master-nyckeln, och backendens `/api/admin/*` kräver den själv.
 */
export default async function CrmAdminLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const session = await auth();
  if (!session?.user?.id) {
    redirect("/login?next=/crm/admin");
  }
  const admin = await getPlatformAdmin();
  if (!admin) {
    redirect((await getPlatformAdminUtanTvafaktorkrav()) ? "/settings/tvafaktor" : await startsidaForInloggad());
  }
  const state = await resolveDashboardState();
  if (state.vy === "demo") {
    redirect("/crm/oversikt");
  }
  return children;
}
