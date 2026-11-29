import { AffarerVy } from "@/components/crm/app/AffarerVy";
import { KraverTillagg } from "@/components/crm/app/Tillagg";

/** Under Kunder: kräver tillägget Snajp CRM (steg 6.1, UI-16). */
export default function Page() {
  return (
    <KraverTillagg>
      <AffarerVy />
    </KraverTillagg>
  );
}
