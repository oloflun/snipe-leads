"use client";

import { useEffect, useMemo } from "react";
import { useRouter } from "next/navigation";
import { DataskyddSektion } from "@/components/crm/app/installningar/DataskyddSektion";
import { ForetagetSektion } from "@/components/crm/app/installningar/ForetagetSektion";
import { InstruktionerSektion } from "@/components/crm/app/installningar/InstruktionerSektion";
import { IntegrationerSektion } from "@/components/crm/app/installningar/IntegrationerSektion";
import { KalenderSektion } from "@/components/crm/app/installningar/KalenderSektion";
import { KanalerSektion } from "@/components/crm/app/installningar/KanalerSektion";
import { KundtjanstSektion } from "@/components/crm/app/installningar/KundtjanstSektion";
import { KunskapsbasSektion } from "@/components/crm/app/installningar/KunskapsbasSektion";
import { MejlSektion } from "@/components/crm/app/installningar/MejlSektion";
import { SignaturSektion } from "@/components/crm/app/installningar/SignaturSektion";
import { NotiserSektion } from "@/components/crm/app/installningar/NotiserSektion";
import { PlanSektion } from "@/components/crm/app/installningar/PlanSektion";
import { ProvperiodSektion, type Provperiodatgard } from "@/components/crm/app/installningar/ProvperiodSektion";
import { RostSektion } from "@/components/crm/app/installningar/RostSektion";
import { SakerhetSektion } from "@/components/crm/app/installningar/SakerhetSektion";
import { TeamSektion } from "@/components/crm/app/installningar/TeamSektion";
import { TemaSektion } from "@/components/crm/app/installningar/TemaSektion";
import { TillaggSektion } from "@/components/crm/app/installningar/TillaggSektion";
import { TvastegSektion } from "@/components/crm/app/installningar/TvastegSektion";
import { VadNiSaljerSektion } from "@/components/crm/app/installningar/VadNiSaljerSektion";
import { IrisInstallningarVy } from "@/components/crm/app/installningar/iris/IrisInstallningarVy";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import type { Affarskalla } from "@/lib/crm/foretaget";
import { INSTALLNINGSSEKTIONER, forstaSektionen, sektionTillaten, sektionsvag } from "@/lib/crm/installningar";
import type { Notiskalla, Teamkalla } from "@/lib/crm/konto";
import type { Instruktionskalla, Tvastegskalla } from "@/lib/crm/plattformen";

/**
 * Inställningarna (steg 5.1, `/dashboard/installningar/<sektion>`): den öppna
 * sektionens innehåll. Skalet med undermenyn ritas runt den av
 * app/(app)/dashboard/installningar/layout.tsx (i förhandsvisningen av Forhandsvisning.tsx),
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
 *
 * `affarskalla`: var Vad ni säljer läses och sparas. Standard är server actions
 * (lib/actions/affarskontext.ts); förhandsvisningen svarar ur minnet.
 * `teamkalla` och `notiskalla` likadant för Team och Notiser (steg 5.5,
 * lib/crm/kontokalla.ts). `instruktionskalla` och `tvastegskalla` likadant för
 * Plattformen (steg 5.6, lib/crm/plattformkalla.ts).
 */
export function InstallningarVy({
  bas = "/dashboard",
  sektion,
  adminUtanTvafaktorkrav = false,
  affarskalla,
  teamkalla,
  notiskalla,
  instruktionskalla,
  tvastegskalla,
  provperiodatgard
}: Readonly<{
  bas?: string;
  sektion: string;
  adminUtanTvafaktorkrav?: boolean;
  affarskalla?: Affarskalla;
  teamkalla?: Teamkalla;
  notiskalla?: Notiskalla;
  instruktionskalla?: Instruktionskalla;
  tvastegskalla?: Tvastegskalla;
  /** Starta provperioden (steg 7 C). Standard är serveråtgärden; förhandsvisningen ger en påhittad. */
  provperiodatgard?: Provperiodatgard;
}>) {
  const router = useRouter();
  const { products, addons, isPlatformAdmin, vy, impersonation, arLasare, roll } = useDashboard();
  const post = INSTALLNINGSSEKTIONER.find((s) => s.nyckel === sektion);
  const tillaten = useMemo(
    () => post != null && sektionTillaten(post, { products, addons, isPlatformAdmin, vy, adminUtanTvafaktorkrav, impersonation, arLasare, roll }),
    [post, products, addons, isPlatformAdmin, vy, adminUtanTvafaktorkrav, impersonation, arLasare, roll]
  );

  useEffect(() => {
    if (!tillaten) {
      const forsta = forstaSektionen({ products, addons, isPlatformAdmin, vy, adminUtanTvafaktorkrav, impersonation, arLasare, roll });
      if (forsta !== sektion) router.replace(sektionsvag(bas, forsta));
    }
  }, [tillaten, sektion, router, bas, products, addons, isPlatformAdmin, vy, adminUtanTvafaktorkrav, impersonation, arLasare, roll]);

  if (!post || !tillaten) return null;

  return (
    <>
      {post.nyckel === "foretaget" ? <ForetagetSektion bas={bas} /> : null}
      {post.nyckel === "vad-ni-saljer" ? <VadNiSaljerSektion kalla={affarskalla} /> : null}
      {post.nyckel === "kunskapsbas" ? <KunskapsbasSektion /> : null}
      {post.nyckel === "rost" ? <RostSektion /> : null}
      {/* P2: avsändaren, svaren och inkorgarna, som förut var en egen sektion (lib/crm/vyregister.ts: SEKTIONSALIAS). */}
      {post.nyckel === "mejl" ? <MejlSektion bas={bas} /> : null}
      {/* Underfliken Mejl › Signatur (2026-12-10). */}
      {post.nyckel === "mejl/signatur" ? <SignaturSektion /> : null}
      {post.nyckel === "iris" ? <IrisInstallningarVy bas={bas} /> : null}
      {post.nyckel === "kundtjanst" ? <KundtjanstSektion bas={bas} /> : null}
      {post.nyckel === "kanaler" ? <KanalerSektion /> : null}
      {post.nyckel === "integrationer" ? <IntegrationerSektion /> : null}
      {post.nyckel === "team" ? <TeamSektion kalla={teamkalla} /> : null}
      {post.nyckel === "plan" ? <PlanSektion /> : null}
      {post.nyckel === "provperiod" ? <ProvperiodSektion starta={provperiodatgard} /> : null}
      {post.nyckel === "tillagg" ? <TillaggSektion /> : null}
      {post.nyckel === "notiser" ? <NotiserSektion kalla={notiskalla} /> : null}
      {post.nyckel === "kalender" ? <KalenderSektion bas={bas} /> : null}
      {post.nyckel === "tema" ? <TemaSektion /> : null}
      {post.nyckel === "sakerhet" ? <SakerhetSektion /> : null}
      {post.nyckel === "dataskydd" ? <DataskyddSektion /> : null}
      {post.nyckel === "plattformen/instruktioner" ? <InstruktionerSektion kalla={instruktionskalla} /> : null}
      {post.nyckel === "plattformen/tvasteg" ? <TvastegSektion kalla={tvastegskalla} /> : null}
    </>
  );
}
