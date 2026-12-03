import "server-only";

import { notFound, redirect } from "next/navigation";
import { resolveDashboardState } from "@/lib/data/dashboard";
import { gammalAdress } from "@/lib/crm/omdirigering";

/** Sidans `searchParams`, som Next lämnar dem. */
export type Sokparametrar = Record<string, string | string[] | undefined>;

/** Sidans sökparametrar som `URLSearchParams`, med varje värde kvar. */
export function sokstrang(sokparametrar: Sokparametrar): URLSearchParams {
  const sok = new URLSearchParams();
  for (const [nyckel, varde] of Object.entries(sokparametrar)) {
    for (const v of Array.isArray(varde) ? varde : varde === undefined ? [] : [varde]) sok.append(nyckel, v);
  }
  return sok;
}

/**
 * Omdirigeringen från en gammal adress under `/dashboard` eller `/admin` (steg 7,
 * lib/crm/omdirigering.ts), anropad av de fångande vägarna `[...gammal]` och av
 * Leads-översikten. Kastar Nexts omdirigering (307) till målet, med den inloggades
 * tillägg och roll, och svarar 404 när adressen inte har något mål. Med `bara: true`
 * gör den ingenting när målet saknas (Leads-översikten, som är en sida i sig).
 *
 * Grindarna står kvar där de står: målets layout och sida prövar inloggning, roll,
 * produkt och demovy som om adressen skrivits direkt.
 */
export async function ledGammalAdress(vag: string, sokparametrar: Sokparametrar, { bara = false }: { bara?: boolean } = {}): Promise<void> {
  const state = await resolveDashboardState();
  const mal = gammalAdress(vag, sokstrang(sokparametrar), { crmTillagg: state.addons.includes("crm"), admin: state.isPlatformAdmin });
  if (mal) redirect(mal);
  if (!bara) notFound();
}
