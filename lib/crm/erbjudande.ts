/**
 * Agenterna arbetsytan inte har (FLIKJAMFORELSE-2026-12-03.md, det som saknades: Skalet).
 *
 * Dagens app (components/AppShell.tsx, `morkaRoutes` och `vilandeRoutes`) döljer inte en agent
 * kunden saknar. Den står kvar i menyn, mörklagd och låst, som EN post utan underposter, och leder
 * till agentens erbjudande (components/dashboard/AgentLast.tsx). Antons ord 2026-12-03: "Det ska
 * fortfarande se ut såhär för kunder och testkunder, att det är mörklagt och låst, så att de ser
 * tjänsten och blir mer intresserade." En vilande agent (lib/routes.ts: VILANDE_PRODUKTER, i dag
 * Kvitton) står i kundens meny med namnet, låst och utan länk: den säljs inte, så den har inget
 * erbjudande (WorkspaceSection.tsx leder adressen till översikten, som dashboard/kvitton/layout.tsx).
 *
 * Ren logik utan beroenden till React, så att `node --test` kan läsa den
 * (lib/crm/produktgrind.test.ts). Skalet (CrmRam.tsx), registret (navigering.ts), servergrindarna
 * (app/(app)/dashboard/leads|support/layout.tsx) och förhandsvisningen läser härifrån.
 */
import { arVilande, productKeys, type ProductKey } from "../routes.ts";

/** De säljbara agenterna med en egen del i menyn, och nyckeln där delen börjar (erbjudandets adress). */
export type Saljbar = "leads" | "support";

export const SALJBARA_AGENTER: readonly { produkt: Saljbar; nyckel: Saljbar }[] = [
  { produkt: "leads", nyckel: "leads" },
  { produkt: "support", nyckel: "support" }
];

/** Nyckeln en låst post står på i registret: agentens del. Kvitton (`bookkeeping`) står på `kvitton`. */
export const AGENTNYCKEL: Record<ProductKey, string> = { leads: "leads", support: "support", bookkeeping: "kvitton" };

export type Lastagent = {
  produkt: ProductKey;
  /** `erbjudande`: säljs, posten leder till erbjudandet. `vilande`: står på is, posten går inte att öppna. */
  slag: "erbjudande" | "vilande";
};

export type Lastlage = {
  products: readonly ProductKey[];
  isPlatformAdmin: boolean;
  /** Den publika demon (`/demo`): har alltid sina agenter och visar aldrig en låst post. */
  publikDemo?: boolean;
};

/**
 * Agenterna sidofältet visar låsta, i produktordningen (Leads, Support, Kvitton), som dagens meny
 * (AppShell sorterar på `appRoutes`). Säljbar och saknad: för alla, kund, testkund och plattformsadmin
 * (dagens `morkaRoutes` frågar inte om rollen). Vilande: bara för den som inte är plattformsadmin
 * (dagens `vilandeRoutes`); kundens `products` saknar den alltid (lib/data/dashboard.ts filtrerar bort den).
 */
export function lastaAgenter(lage: Lastlage): Lastagent[] {
  if (lage.publikDemo) return [];
  const ut: Lastagent[] = [];
  for (const produkt of productKeys) {
    // En vilande agent (Kvitton) syns inte alls för en kund, inte ens mörklagd (Anton 2026-12-04).
    if (arVilande(produkt)) continue;
    if (!lage.products.includes(produkt)) {
      ut.push({ produkt, slag: "erbjudande" });
    }
  }
  return ut;
}

/**
 * Agenten vars del adressens nyckel står i, när arbetsytan saknar den: `leads/korningar` utan Leads
 * ger `leads`. Annars null. Nyckeln är vägen under basen (lib/crm/adress.ts: `nyckelUr`).
 */
export function saknadAgent(nyckel: string, products: readonly ProductKey[]): Saljbar | null {
  const ren = nyckel.split(/[?#]/)[0].replace(/^\/+|\/+$/g, "");
  for (const a of SALJBARA_AGENTER) {
    if ((ren === a.nyckel || ren.startsWith(`${a.nyckel}/`)) && !products.includes(a.produkt)) return a.nyckel;
  }
  return null;
}
