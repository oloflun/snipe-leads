import { WorkspaceSection } from "@/components/dashboard/WorkspaceSection";
import { vaxlaTillCrm, type Sokparametrar } from "@/lib/vaxling-server";

export const dynamic = "force-dynamic";

/**
 * Arbetsytans flikar INUTI adminytan: /admin/leads, /admin/support, /admin/emails …
 *
 * Vanlig catch-all och inte optional: `[[...slug]]` matchar även /admin självt
 * och kan därför inte samexistera med de statiska syskonen (kunder, korningar,
 * handelser). Med `[...slug]` vinner de statiska routerna, och den här fångar
 * bara det som blir över.
 *
 * Grinden är app/admin/layout.tsx, som svarar notFound() för den som inte är
 * plattformsadmin. Entitlement per produkt kontrolleras dessutom inuti
 * WorkspaceSection, precis som på kundens yta.
 */
export default async function Page({
  params,
  searchParams
}: Readonly<{ params: Promise<{ slug?: string[] }>; searchParams: Promise<Sokparametrar> }>) {
  const { slug = [] } = await params;
  // Växlingen (steg 6.1, lib/vaxling.ts): med CRM_FOR_ADMIN=1 leds adminen till samma sak i
  // Snajp CRM. I sidan och inte i layouten, som inte renderas om vid navigering. Med flaggan av ingenting.
  await vaxlaTillCrm(`/admin/${slug.join("/")}`, await searchParams);
  return <WorkspaceSection slug={slug} base="/admin" />;
}
