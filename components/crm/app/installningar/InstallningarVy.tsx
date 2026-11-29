"use client";

import { useEffect, useMemo } from "react";
import { useRouter } from "next/navigation";
import { ForetagetSektion } from "@/components/crm/app/installningar/ForetagetSektion";
import { Installningsskal } from "@/components/crm/app/installningar/Installningsskal";
import { IrisInstallningarVy } from "@/components/crm/app/installningar/iris/IrisInstallningarVy";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { FORSTA_SEKTION, INSTALLNINGSSEKTIONER, sektionTillaten, sektionsvag } from "@/lib/crm/installningar";

/**
 * Inställningarna (steg 5.1, `/crm/installningar/<sektion>`): skalet med den
 * öppna sektionen. En byggd sektion kopplas in här med en rad, och slås på i
 * registret (lib/crm/installningar.ts: `byggd`).
 *
 * Servern har redan avgjort att sektionen får öppnas. Byts läget medan sidan
 * står öppen (produkten tas bort, vyn byts till demo) och sektionen inte längre
 * får visas, går sidan till Företaget, som alla får se.
 */
export function InstallningarVy({ bas = "/crm", sektion }: Readonly<{ bas?: string; sektion: string }>) {
  const router = useRouter();
  const { products, addons, isPlatformAdmin, vy } = useDashboard();
  const post = INSTALLNINGSSEKTIONER.find((s) => s.nyckel === sektion);
  const tillaten = useMemo(
    () => post != null && sektionTillaten(post, { products, addons, isPlatformAdmin, vy }),
    [post, products, addons, isPlatformAdmin, vy]
  );

  useEffect(() => {
    if (!tillaten && sektion !== FORSTA_SEKTION) router.replace(sektionsvag(bas, FORSTA_SEKTION));
  }, [tillaten, sektion, router, bas]);

  if (!post || !tillaten) return null;

  return (
    <Installningsskal bas={bas} aktiv={post.nyckel}>
      {post.nyckel === "foretaget" ? <ForetagetSektion /> : null}
      {post.nyckel === "iris" ? <IrisInstallningarVy bas={bas} /> : null}
    </Installningsskal>
  );
}
