import { BolagSida } from "@/components/crm/app/BolagSida";
import { KraverTillagg } from "@/components/crm/app/Tillagg";

/** Bolaget som helsida, under Kunder: kräver tillägget Snajp CRM som de andra (planen 2026-12-04, del I steg 4). */
export default async function Page({ params }: Readonly<{ params: Promise<{ id: string }> }>) {
  const { id } = await params;
  return (
    <KraverTillagg>
      <BolagSida id={decodeURIComponent(id)} />
    </KraverTillagg>
  );
}
