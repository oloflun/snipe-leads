import type { Metadata } from "next";
import { InnehallsSida } from "@/components/marketing/InnehallsSida";
import { VartTeam } from "@/components/marketing/VartTeam";
import { sidmeta } from "@/lib/seo";
import { notFoundOnTenant } from "@/lib/tenants/server";

export const metadata: Metadata = {
  ...sidmeta({
    vag: "/vart-team",
    titel: "Vårt team: AI-agenter byggda i Göteborg och Umeå | Snajp",
    beskrivning:
      "Vilka som bygger Snajp, varför bolaget finns och hur vi arbetar. Svenska AI-agenter för leads och kundtjänst, utvecklade i Göteborg och Umeå för svensk B2B."
  })
};

export default async function Page() {
  await notFoundOnTenant();

  return (
    <InnehallsSida bredd="vid">
      <VartTeam />
    </InnehallsSida>
  );
}
