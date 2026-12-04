import { AgentErbjudande } from "@/components/crm/app/AgentErbjudande";
import { resolveDashboardState } from "@/lib/data/dashboard";

export const dynamic = "force-dynamic";

/**
 * Produktgrinden för Leads (steg 7 D, docs/crm/bestallningar/steg-7-demo-och-flikar.md § 2):
 * en arbetsyta utan produkten Leads, kund som testkund, får ingen vy under `/dashboard/leads`.
 * I stället för vyn visas Leads erbjudande (AgentErbjudande.tsx), som dagens app gjorde
 * (WorkspaceSection.tsx: AgentLast): posten står låst i menyn (lib/crm/erbjudande.ts) och leder hit.
 * Vyn monteras aldrig, så inget anrop för Leads görs. På en underadress (`/dashboard/leads/korningar`)
 * byter skalet adressen till `/dashboard/leads` (CrmRam.tsx: `tillErbjudandet`). Att menyn och
 * kommandopaletten visar bara den låsta posten är hövlighet; grinden är den här raden.
 * `resolveDashboardState()` är cachad per request, så layouten och skalet läser samma läge.
 * Supportens motsvarighet står i dashboard/support/layout.tsx.
 */
export default async function LeadsLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const state = await resolveDashboardState();
  if (!state.products.includes("leads")) return <AgentErbjudande agent="leads" />;
  return children;
}
