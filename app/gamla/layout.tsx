import { notFound } from "next/navigation";
import { gamlaGranssnittet } from "@/lib/crm/omdirigering";

export const dynamic = "force-dynamic";

/**
 * Dagens app, flyttad hit i steg 7 (docs/crm/bestallningar/steg-7-adresser.md):
 * arbetsytan, adminytan, inställningarna, inloggningen, återställningen och
 * onboardingen som de såg ut före det nya gränssnittet.
 *
 * Den nås BARA med nödbromsen (`GAMLA_GRANSSNITTET=1`, lib/crm/omdirigering.ts): proxy.ts
 * skriver då om `/dashboard`, `/admin`, `/settings`, `/login`, `/onboarding` och
 * `/auth/reset` hit, så att dagens app visas på sina vanliga adresser. Utan bromsen svarar
 * varje adress under `/gamla` 404, också den som skrivs direkt.
 */
export default function GamlaLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  if (!gamlaGranssnittet()) notFound();
  return children;
}
