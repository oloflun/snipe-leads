import { OnboardingWizardForhand } from "./Forhandsvisning";
// Förladdar Fraunces på den här sidan, som på /onboarding (lib/fonts-rubrik.ts säger varför).
import "@/lib/fonts-rubrik";

/**
 * Dagens onboarding med valet (steg 7 C), i samma ram som app/onboarding/page.tsx.
 * `?vag=testa` förväljer Testa först, `?vag=provperiod` eller inget val Starta provperioden.
 */
export default function Page() {
  return (
    <main className="min-h-screen bg-paper text-ink">
      <div className="mx-auto max-w-[1480px] px-6 py-10 md:px-8">
        <OnboardingWizardForhand />
      </div>
    </main>
  );
}
