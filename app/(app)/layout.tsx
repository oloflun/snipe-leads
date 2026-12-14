import type { Metadata } from "next";
import { cookies } from "next/headers";
import { CrmRam } from "@/components/crm/app/CrmRam";
import { DashboardProvider } from "@/components/dashboard/DashboardContext";
import { requireOnboarded } from "@/lib/auth/onboarding-gate";
import { APPENS_BAS } from "@/lib/crm/adress";
import { resolveDashboardState } from "@/lib/data/dashboard";
import { TEMA_COOKIE, parseTema } from "@/lib/tema";
// Förladdar Fraunces på den här sidan (lib/fonts-rubrik.ts säger varför).
import "@/lib/fonts-rubrik";

export const metadata: Metadata = { title: "Snajp CRM" };

/**
 * Snajp CRM, appen på `/dashboard` och `/admin` sedan steg 7
 * (docs/crm/bestallningar/steg-7-adresser.md): eget skal, egen navigering, samma
 * inloggning och samma kund för alla. Ruttgruppen `(app)` syns inte i adressen;
 * `dashboard/` och `admin/` står under den med den här layouten. Inloggningen grindas
 * av proxy.ts (`/dashboard` och `/admin` står i matchern och i `protectedRoutePrefixes`),
 * och kunden avgörs av `resolveDashboardState()`. Varje anrop vyerna gör går genom
 * `/api/snajp-support/…`, som bär kundens nyckel.
 *
 * Varje inloggad och onboardad kund kommer in: växlingsgrinden (CRM_FOR_KUNDER och
 * arbetsytans läge) är borttagen i steg 7, och dagens app nås bara med nödbromsen
 * (`GAMLA_GRANSSNITTET=1`, app/gamla). Plattformsadmin skickas INTE vidare till /admin
 * här: skalet är ett enda för både kunden och adminen, och adminen ser den kund som
 * vyväxeln pekar på.
 *
 * Grindarna (SK-038 till SK-042), så att layouten aldrig är svagare än arbetsytans:
 * - Plattformsadmin avgörs fail closed i `resolveDashboardState()` (`getPlatformAdmin`).
 *   Adminytans egen grind sitter i admin/layout.tsx, Kvittons i dashboard/kvitton/layout.tsx.
 * - Läsrollen och kundbesöket spärras i proxyn (`proxyAsTenant`: 403 `lasroll`,
 *   `impersonation_read_only` för CRM:et och `is_test` för agenterna). Skalet visar
 *   banderollen och vyerna stänger av skrivande knappar (`useSkrivratt` i kit.tsx).
 * - Onboardinggrinden körs som i arbetsytan och hoppas över i demovyn.
 * - Tillståndet avgörs en gång per request och lämnas till klienten via `DashboardProvider`.
 *
 * Tillägget (`crm` i lib/addons.ts, fritt under provperioden) grindas inte här utan i
 * backenden (snajp-support/app/crm/tillgang.py), eftersom CRM:et har ett publikt API som
 * inte passerar webben. Det stänger bara Kunder och Data (UI-16): vyerna där visar
 * backendens besked (`addon_missing`), medan Översikten, Leads, Support och
 * Inställningar öppnas utan tillägget.
 */
export default async function AppLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const state = await resolveDashboardState();
  // Granskarens session (K2, lib/snajp/granskarvy.ts) har ingen inloggning och ingen onboarding:
  // tillståndet finns bara när backenden just bekräftat sessionen. Annars går grinden till /login.
  if (state.vy !== "demo" && !state.granskare) {
    await requireOnboarded();
  }
  const tema = parseTema((await cookies()).get(TEMA_COOKIE)?.value);

  return (
    <DashboardProvider state={state}>
      <CrmRam
        tema={tema}
        bas={APPENS_BAS}
        arbetsyta={state.workspaceName ?? undefined}
        hjalp={state.signedIn && !state.isDemo && state.vy !== "demo"}
        notiser={state.signedIn && !state.isDemo}
      >
        {children}
      </CrmRam>
    </DashboardProvider>
  );
}
