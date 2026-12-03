import { notFound } from "next/navigation";
import { forhandssidornaSyns } from "@/lib/crm/forhandsvisning";
import { arProduktion } from "@/lib/miljo";

/**
 * Förhandsvisningen av dagens onboarding (components/auth/OnboardingWizard.tsx) med
 * valet mellan provperioden och testläget (steg 7 C). Påhittade svar, ingen databas och
 * ingen inloggning. Samma grind som app/forhandsvisning/crm-konto/layout.tsx: 404 i den
 * skarpa produktionen om inte `CRM_FORHANDSVISNING=1`, och aldrig i ett sökindex.
 */
export const dynamic = "force-dynamic";

export const metadata = { robots: { index: false, follow: false } };

export default function Layout({ children }: Readonly<{ children: React.ReactNode }>) {
  if (!forhandssidornaSyns({ produktion: arProduktion(), flagga: process.env.CRM_FORHANDSVISNING })) notFound();
  return children;
}
