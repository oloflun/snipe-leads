import { SettingsSection } from "@/components/settings/SettingsSection";
import { vaxlaTillCrm } from "@/lib/vaxling-server";

export const dynamic = "force-dynamic";

/**
 * Kundens inställningar. Tunn med flit — dispatchern bor i SettingsSection,
 * som adminytan använder likadant. Se den filen för varför de delar kod.
 *
 * Växlingen (steg 6.1, lib/vaxling.ts): en sektion som finns i Snajp CRM leder
 * dit för en växlad kund. En sektion som inte är byggd där stannar här. Med
 * CRM_FOR_KUNDER av gör anropet ingenting.
 */
export default async function Page({
  params,
  searchParams
}: Readonly<{ params: Promise<{ slug?: string[] }>; searchParams: Promise<Record<string, string | string[] | undefined>> }>) {
  const { slug = [] } = await params;
  await vaxlaTillCrm(`/settings/${slug.join("/")}`, await searchParams);
  return <SettingsSection slug={slug} />;
}
