import { WorkspaceSection } from "@/components/dashboard/WorkspaceSection";
import { vaxlaTillCrm } from "@/lib/vaxling-server";

/**
 * Kundens arbetsyta. Tunn med flit — dispatchern bor i WorkspaceSection, som
 * adminytan använder likadant. Se den filen för varför de delar kod.
 *
 * Växlingen (steg 6.1, lib/vaxling.ts): en kund vars arbetsyta flyttats till
 * Snajp CRM leds till samma sak där, med frågeparametrarna kvar. Med
 * CRM_FOR_KUNDER av gör anropet ingenting.
 */
export default async function Page({
  params,
  searchParams
}: Readonly<{ params: Promise<{ slug?: string[] }>; searchParams: Promise<Record<string, string | string[] | undefined>> }>) {
  const { slug = [] } = await params;
  await vaxlaTillCrm(`/dashboard/${slug.join("/")}`, await searchParams);
  return <WorkspaceSection slug={slug} />;
}
