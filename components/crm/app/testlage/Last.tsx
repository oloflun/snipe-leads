"use client";

import type { ReactNode } from "react";
import { Lock } from "lucide-react";
import { Banner } from "@astryxdesign/core/Banner";
import { Icon } from "@astryxdesign/core/Icon";
import { useTestlage } from "@/components/crm/app/testlage/kalla";
import { TillProvperioden } from "@/components/crm/app/testlage/TestlageKalla";
import { TESTLAGE_SKAL } from "@/components/crm/app/testlage/ratt";
import { useLocale, type Localized } from "@/lib/i18n";

/**
 * NYTT MÖNSTER (steg 7, docs/crm/bestallningar/steg-7-testlage-ytor.md punkt 5): "låst i
 * testläget". EN form för varje yta som testläget stänger (docs/crm/TESTLAGE.md § 1.3, 1.5,
 * 2.6): kopplingarna i inställningarna, Synk, Utvecklare, och det som låses i dialoger.
 *
 * - `TestlageSkal`: en mening om varför ytan är låst, och vägen till provperioden. Knappen
 *   Starta provperioden står bara för arbetsytans ägare (`agare` i läget); övriga roller ser
 *   meningen och att ägaren kan starta den. `vad` byter ut det allmänna skälet mot ytans eget.
 *   Formen är Astryx `Banner` som sektion, samma som de andra beskeden inne i en yta. Knappen
 *   är `TillProvperioden` ur TestlageKalla.tsx, samma som i dialogernas testlägesrad och där
 *   Godkänn annars står (`EjSkickasITestlaget`), så att vägen och villkoret finns på ett ställe.
 * - `LastITestlage`: ytans innehåll i låst form under skälet: synligt, dämpat, inte klickbart
 *   och `inert` (utanför tabbordningen och skärmläsarens träd, också dialoger i den). Utan
 *   låst läge ritas barnen som de är, utan omslag. `utfyllnad` ger skälet sidans marginal
 *   när innehållet självt går kant i kant (en tabell direkt i bladet, som Utvecklare).
 *
 * En enskild knapp (Ladda ner CSV, Kopiera till kund) låses inte med det här utan stängs av
 * med skälet som tooltip, som läsrollens knappar: `useTestlageratt` i `ratt.ts`.
 *
 * Läget läses i skalet (kalla.tsx). `last` är sant i testläge och när läget inte gick att
 * läsa för en testkund: bara backendens besked låser upp.
 */

export function TestlageSkal({ bas, vad }: { bas: string; vad?: Localized }) {
  const { text } = useLocale();
  const { agare } = useTestlage();
  return (
    <Banner
      status="info"
      container="section"
      icon={<Icon icon={Lock} size="sm" color="inherit" />}
      title={text(vad ?? TESTLAGE_SKAL)}
      description={
        agare
          ? text({
              sv: "Med provperioden får ni alla funktioner i två månader utan kostnad, och allt ni gjort i testläget finns kvar.",
              en: "With the trial you get every feature for two months free of charge, and everything you did in test mode stays."
            })
          : text({
              sv: "Arbetsytans ägare kan starta provperioden, med alla funktioner i två månader utan kostnad.",
              en: "The owner of the workspace can start the trial, with every feature for two months free of charge."
            })
      }
      // Samma knapp som dialogernas rader (TestlageKalla.tsx), bara för ägaren.
      endContent={agare ? <TillProvperioden bas={bas} /> : undefined}
    />
  );
}

export function LastITestlage({ bas, vad, utfyllnad = false, children }: { bas: string; vad?: Localized; utfyllnad?: boolean; children: ReactNode }) {
  const { last } = useTestlage();
  if (!last) return <>{children}</>;
  return (
    <div className="flex min-w-0 flex-col gap-3">
      <div className={utfyllnad ? "px-4 pt-4 sm:px-6" : undefined}>
        <TestlageSkal bas={bas} vad={vad} />
      </div>
      {/* Innehållet syns som det är, men går inte att nå: inert stänger klick, tangentbord och skärmläsare. */}
      <div inert className="pointer-events-none min-w-0 select-none opacity-50">
        {children}
      </div>
    </div>
  );
}
