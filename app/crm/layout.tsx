import type { Metadata } from "next";
import { cookies } from "next/headers";
import { notFound } from "next/navigation";
import { CrmRam } from "@/components/crm/app/CrmRam";
import { DashboardProvider } from "@/components/dashboard/DashboardContext";
import { requireOnboarded } from "@/lib/auth/onboarding-gate";
import { resolveDashboardState } from "@/lib/data/dashboard";
import { TEMA_COOKIE, parseTema } from "@/lib/tema";
import { crmForAdmin } from "@/lib/vaxling";
import { narCrmForInloggad } from "@/lib/vaxling-server";
// Förladdar Fraunces på den här sidan (lib/fonts-rubrik.ts säger varför).
import "@/lib/fonts-rubrik";

export const metadata: Metadata = { title: "Snajp CRM" };

/**
 * Snajp CRM är en egen app bredvid arbetsytan, inte en flik i den: eget skal,
 * egen navigering, samma inloggning och samma kund. Inloggningen grindas av
 * proxy.ts (`/crm` står i matchern och i `protectedRoutePrefixes`), och kunden
 * avgörs av samma `resolveDashboardState()` som arbetsytan använder. Varje
 * anrop vyerna gör går genom `/api/snajp-support/…`, som bär kundens nyckel.
 *
 * Plattformsadmin skickas INTE vidare till /admin här, till skillnad från
 * app/dashboard/layout.tsx: CRM:et har ingen adminvariant, och adminen ser den
 * kund som vyväxeln pekar på.
 *
 * Grindarna (SK-038 till SK-042), så att layouten aldrig är svagare än arbetsytans:
 * - Plattformsadmin avgörs fail closed i `resolveDashboardState()` (`getPlatformAdmin`).
 * - Läsrollen och kundbesöket spärras i proxyn (`proxyAsTenant`: 403 `lasroll`,
 *   `impersonation_read_only` för CRM:et och `is_test` för agenterna). Skalet visar
 *   banderollen och vyerna stänger av skrivande knappar (`useSkrivratt` i kit.tsx).
 * - Onboardinggrinden körs som i arbetsytan och hoppas över i demovyn.
 * - Tillståndet avgörs en gång per request och lämnas till klienten via `DashboardProvider`.
 * - SK-041 (admin i skarpt läge flyttas till /admin) gäller inte här: CRM:et är ett
 *   enda skal för både kunden och adminen, som visar den arbetsyta vyväxeln pekar på
 *   och banderollen för kundbesöket utifrån sessionen (MIGRERING-FUNKTIONSLISTA.md
 *   § Navigeringen).
 */
export default async function CrmLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const state = await resolveDashboardState();
  // Plattformsadmin når CRM:et som förut. En kund når det bara när växlingen
  // släpper in den (steg 6.1, lib/vaxling.ts): miljövariabeln CRM_FOR_KUNDER=1
  // OCH arbetsytans läge `crm` (workspaces.settings.yta, migration 169). Med
  // flaggan av är grinden densamma som före växlingen (Antons svar 2026-11-26):
  // bara plattformsadmin. `adminOnly` i lib/routes.ts döljer bara menyposten,
  // så grinden måste stå här. 404 och inte en omdirigering, som adminytan: en
  // sida kunden inte har ska inte avslöja att den finns.
  //
  // Tillägget (`crm` i lib/addons.ts, fritt under provperioden) grindas inte
  // här utan i backenden (snajp-support/app/crm/tillgang.py), eftersom CRM:et
  // har ett publikt API som inte passerar webben. Det stänger bara Kunder och
  // Data (UI-16): vyerna där visar backendens besked (`addon_missing`), medan
  // Översikten, Leads, Support och Inställningar öppnas utan tillägget.
  if (!(await narCrmForInloggad(state.isPlatformAdmin))) {
    notFound();
  }
  if (state.vy !== "demo") {
    await requireOnboarded();
  }
  const tema = parseTema((await cookies()).get(TEMA_COOKIE)?.value);

  return (
    <DashboardProvider state={state}>
      <CrmRam
        tema={tema}
        arbetsyta={state.workspaceName ?? undefined}
        hjalp={state.signedIn && !state.isDemo && state.vy !== "demo"}
        notiser={state.signedIn && !state.isDemo}
        tillArbetsytan={!crmForAdmin()}
      >
        {children}
      </CrmRam>
    </DashboardProvider>
  );
}
