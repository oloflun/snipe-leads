import { Familjen_Grotesk } from "next/font/google";
import type { TenantTypsnitt } from "@/lib/tenants/types";

/**
 * Kundernas egna typsnitt i widgeten.
 *
 * Importeras BARA av /embed, så att ingen annan sida hämtar dem. Varje
 * typsnitt självhostas av next/font (inga anrop till Google från kundens
 * besökare) och når chatten som variabeln --font-tenant, som embed-sidan
 * pekar Snajps --font-geist och --font-sans på.
 *
 * Ett nytt typsnitt: lägg till nyckeln i TenantTypsnitt (lib/tenants/types.ts),
 * en next/font-laddning här och en rad i tabellen nedan.
 */
const familjenGrotesk = Familjen_Grotesk({
  subsets: ["latin"],
  variable: "--font-tenant",
  display: "swap",
  // Chatten laddas först när besökaren öppnar den; då ska texten inte byta
  // typsnitt en halv sekund senare.
  preload: true
});

const TYPSNITT: Record<TenantTypsnitt, { variable: string }> = {
  "familjen-grotesk": familjenGrotesk
};

/** Klassen som sätter --font-tenant, eller null när kunden saknar eget typsnitt. */
export function tenantTypsnittKlass(nyckel: TenantTypsnitt | undefined): string | null {
  return nyckel ? TYPSNITT[nyckel].variable : null;
}
