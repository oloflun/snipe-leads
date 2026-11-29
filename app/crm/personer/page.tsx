import { PersonerVy } from "@/components/crm/app/PersonerVy";
import { KraverTillagg } from "@/components/crm/app/Tillagg";

/** Under Kunder: kräver tillägget Snajp CRM (steg 6.1, UI-16). */
export default function Page() {
  return (
    <KraverTillagg>
      <PersonerVy />
    </KraverTillagg>
  );
}
