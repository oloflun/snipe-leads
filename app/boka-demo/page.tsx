import type { Metadata } from "next";
import { BokaDemoFormular } from "@/components/marketing/BokaDemoFormular";
import { InnehallsSida, SidRubrik } from "@/components/marketing/InnehallsSida";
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
      <SidRubrik
        rubrik="Boka en demo"
        ingress="Femton till tjugo minuter. Vi visar plattformen live mot era egna ärenden, svarar på det ni undrar och säger rakt ut om vi tror att den passar er."
      />

      <ul className="mt-10 grid gap-x-8 gap-y-4 sm:grid-cols-3">
        {[
          ["15–20 minuter", "Ett möte, inte en säljprocess."],
          ["Live, inte bildspel", "Vi kör agenten mot riktiga exempel."],
          ["Inga förpliktelser", "Passar det inte säger vi det."]
        ].map(([rubrik, text]) => (
          <li key={rubrik} className="border-t border-ink/15 pt-4">
            <h2 className="text-[1rem] font-semibold leading-snug">{rubrik}</h2>
            <p className="mt-1.5 text-[0.9375rem] leading-[1.6] text-ink-muted">{text}</p>
          </li>
        ))}
      </ul>

      <div className="mt-12">
        <BokaDemoFormular />
      </div>
    </InnehallsSida>
  );
}
