import { StartView } from "@/components/dashboard/StartView";
import { vaxlaTillCrm, type Sokparametrar } from "@/lib/vaxling-server";

export const dynamic = "force-dynamic";

/**
 * Adminens EGEN arbetsyta — samma startsida som en kund ser på /dashboard.
 *
 * Routen finns för att den saknades. `tillAdminvag()` mappar `/dashboard` hit
 * och inte till `/admin`, som är portföljvyn (alla kunders siffror): fliken
 * "Min arbetsyta" ledde dit förut, och kundöversikten gick därför inte att nå
 * inifrån adminytan alls. `WorkspaceSection` kan inte heller rendera den:
 * `app/admin/[...slug]/page.tsx` är en icke-optional catch-all och får aldrig
 * ett tomt slug.
 *
 * Ingen egen datahämtning: `StartView` läser `useDashboard()`, och providern
 * sitter i `app/admin/layout.tsx`.
 */
export default async function Page({ searchParams }: Readonly<{ searchParams: Promise<Sokparametrar> }>) {
  // Växlingen (steg 6.1, lib/vaxling.ts): med CRM_FOR_ADMIN=1 leds adminen till samma sak i
  // Snajp CRM. I sidan och inte i layouten, som inte renderas om vid navigering. Med flaggan av ingenting.
  await vaxlaTillCrm("/admin/arbetsyta", await searchParams);
  return <StartView />;
}
