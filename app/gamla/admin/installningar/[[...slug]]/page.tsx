import { SettingsSection } from "@/components/settings/SettingsSection";
import type { Sokparametrar } from "@/lib/crm/omdirigering-server";

export const dynamic = "force-dynamic";

/**
 * Samma inställningssidor, inuti adminytan.
 *
 * Statisk mapp och inte `app/admin/[...slug]`: den senare skickar allt den
 * fångar till `WorkspaceSection`, som inte känner till några inställningar och
 * hade svarat 404. Ett statiskt segment vinner över en catch-all, så den här
 * filen tar `/admin/installningar/*` och arbetsytans dispatcher tar resten.
 *
 * Grinden är `app/admin/layout.tsx` (notFound för den som inte är
 * plattformsadmin). Entitlement per produkt kontrolleras dessutom inuti
 * SettingsSection, precis som på kundens yta.
 */
export default async function Page({
  params,
  searchParams
}: Readonly<{ params: Promise<{ slug?: string[] }>; searchParams: Promise<Sokparametrar> }>) {
  const { slug = [] } = await params;
  return <SettingsSection slug={slug} />;
}
