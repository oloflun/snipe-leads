"use client";

import { useEffect, useMemo } from "react";
import { useRouter } from "next/navigation";
import { ForetagetSektion } from "@/components/crm/app/installningar/ForetagetSektion";
import { IrisInstallningarVy } from "@/components/crm/app/installningar/iris/IrisInstallningarVy";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { FORSTA_SEKTION, INSTALLNINGSSEKTIONER, sektionTillaten, sektionsvag } from "@/lib/crm/installningar";

/**
 * Inställningarna (steg 5.1, `/crm/installningar/<sektion>`): den öppna
 * sektionens innehåll. Skalet med undermenyn ritas runt den av
 * app/crm/installningar/layout.tsx (i förhandsvisningen av Forhandsvisning.tsx),
 * så att menyn står kvar när sektionen laddar eller faller. En byggd sektion
 * kopplas in här med en rad, och slås på i registret (lib/crm/installningar.ts: `byggd`).
 *
 * Servern har redan avgjort att sektionen får öppnas. Byts läget medan sidan
 * står öppen (produkten tas bort, vyn byts till demo) och sektionen inte längre
 * får visas, går sidan till Företaget, som alla får se.
 *
 * `adminUtanTvafaktorkrav`: serverns svar från `getPlatformAdminUtanTvafaktorkrav()`
 * för en sektion med `utanTvafaktorkrav` (Tvåstegsverifieringen). `isPlatformAdmin`
 * i läget räknas MED tvåfaktorkravet och kan inte avgöra den sektionen.
 */
export function InstallningarVy({
  bas = "/crm",
  sektion,
  adminUtanTvafaktorkrav = false
}: Readonly<{ bas?: string; sektion: string; adminUtanTvafaktorkrav?: boolean }>) {
  const router = useRouter();
  const { products, addons, isPlatformAdmin, vy } = useDashboard();
  const post = INSTALLNINGSSEKTIONER.find((s) => s.nyckel === sektion);
  const tillaten = useMemo(
    () => post != null && sektionTillaten(post, { products, addons, isPlatformAdmin, vy, adminUtanTvafaktorkrav }),
    [post, products, addons, isPlatformAdmin, vy, adminUtanTvafaktorkrav]
  );

  useEffect(() => {
    if (!tillaten && sektion !== FORSTA_SEKTION) router.replace(sektionsvag(bas, FORSTA_SEKTION));
  }, [tillaten, sektion, router, bas]);

  if (!post || !tillaten) return null;

  return (
    <>
      {post.nyckel === "foretaget" ? <ForetagetSektion /> : null}
      {post.nyckel === "iris" ? <IrisInstallningarVy bas={bas} /> : null}
    </>
  );
}
