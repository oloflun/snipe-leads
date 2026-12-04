import { KalenderVy } from "@/components/crm/app/KalenderVy";
import { KraverLeadsEllerTillagg } from "@/components/crm/app/Tillagg";

/** Under Kunder: syns med Leads eller tillägget Snajp CRM (planen 2026-12-04, del H, antagande 10). */
export default function Page() {
  return (
    <KraverLeadsEllerTillagg>
      <KalenderVy />
    </KraverLeadsEllerTillagg>
  );
}
