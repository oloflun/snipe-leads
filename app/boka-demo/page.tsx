import type { Metadata } from "next";
import { BokaDemoInnehall } from "@/components/marketing/BokaDemoInnehall";
import { InnehallsSida } from "@/components/marketing/InnehallsSida";
import { sidmeta } from "@/lib/seo";
import { notFoundOnTenant } from "@/lib/tenants/server";

export const metadata: Metadata = {
  ...sidmeta({
    vag: "/boka-demo",
    titel: "Boka demo av Snajps AI-agenter för leads och support",
    beskrivning:
      "Femton till tjugo minuter där vi kör Iris eller supportagenten live mot era egna kunder och ärenden. Inga förpliktelser, och vi säger rakt ut om det passar."
  })
};

/**
 * ## Formuläret, en notis och ett mejl till Snajp
 *
 * Antons beslut 2026-12-03 (docs/BESLUT.md, "Demon, och rutan för det som
 * pågår", svar 3): "Notis i Snajp och mejl till oss". Formuläret sparar
 * förfrågan i `demo_requests`, och `bokaDemo` (lib/actions/demo.ts) lämnar den
 * sedan till backenden, som gör den till ett plattformsärende i adminytan och
 * mejlar Snajp. Ingen lista i CRM:et och inget Cal.com: kalenderinbäddningen
 * bakom `NEXT_PUBLIC_CAL_LANK` är borttagen, så att sidan alltid tar samma väg.
 */
export default async function Page() {
  await notFoundOnTenant();

  return (
    <InnehallsSida>
      <BokaDemoInnehall />
    </InnehallsSida>
  );
}
