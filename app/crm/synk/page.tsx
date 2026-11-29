import { SynkVy } from "@/components/crm/app/SynkVy";
import { KraverTillagg } from "@/components/crm/app/Tillagg";

/** Under Data: kräver tillägget Snajp CRM (steg 6.1, UI-16). */
export default function Page() {
  return (
    <KraverTillagg>
      <SynkVy />
    </KraverTillagg>
  );
}
