import { AdminText } from "@/components/admin/AdminText";
import { Testkorningar } from "@/components/admin/Testkorningar";
import { AdminVyhuvud } from "@/components/admin/AdminVyhuvud";
import { vaxlaTillCrm, type Sokparametrar } from "@/lib/vaxling-server";

export const dynamic = "force-dynamic";

/**
 * Provkörning av båda agenterna. Grinden är app/admin/layout.tsx.
 *
 * Ingen maxDuration här: sidan hämtar ingenting server-side. Körningarna startas
 * från klienten mot /api/snajp-support/*, och de routerna har redan sitt eget
 * tak (INV-API-001).
 */
export default async function Page({ searchParams }: Readonly<{ searchParams: Promise<Sokparametrar> }>) {
  // Växlingen (steg 6.1, lib/vaxling.ts): med CRM_FOR_ADMIN=1 leds adminen till samma sak i
  // Snajp CRM. I sidan och inte i layouten, som inte renderas om vid navigering. Med flaggan av ingenting.
  await vaxlaTillCrm("/admin/testkorningar", await searchParams);
  return (
    <div>
      <AdminVyhuvud grupp="logg" />
      <div className="mt-8">
        <Testkorningar />
      </div>
    </div>
  );
}
