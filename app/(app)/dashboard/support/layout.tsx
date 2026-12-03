import { AgentErbjudande } from "@/components/crm/app/AgentErbjudande";
import { resolveDashboardState } from "@/lib/data/dashboard";

export const dynamic = "force-dynamic";

/**
 * Produktgrinden för Support (steg 7 D, docs/crm/bestallningar/steg-7-demo-och-flikar.md § 2):
 * en arbetsyta utan produkten Support, kund som testkund, får ingen vy under `/dashboard/support`.
 * I stället för vyn visas Supports erbjudande (AgentErbjudande.tsx), som dagens app gjorde
 * (WorkspaceSection.tsx: AgentLast): posten står låst i menyn (lib/crm/erbjudande.ts) och leder hit.
 * Vyn monteras aldrig, så inget anrop för Support görs. På en underadress (`/dashboard/support/arenden`)
 * byter skalet adressen till `/dashboard/support` (CrmRam.tsx: `tillErbjudandet`). Att menyn och
 * kommandopaletten visar bara den låsta posten är hövlighet; grinden är den här raden.
 * Leads motsvarighet står i dashboard/leads/layout.tsx.
 */
export default async function SupportLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const state = await resolveDashboardState();
  if (!state.products.includes("support")) return <AgentErbjudande agent="support" />;
  return children;
}
