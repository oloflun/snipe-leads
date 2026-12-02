import { notFound } from "next/navigation";
import { forhandssidornaSyns } from "@/lib/crm/forhandsvisning";
import { arProduktion } from "@/lib/miljo";

/**
 * Förhandsvisningen av kontots sidor i CRM:ets form (steg 5.17). Sidorna visar bara
 * påhittade svar och når ingen databas och ingen inloggning; dagens /login,
 * /auth/reset och /onboarding är oförändrade.
 *
 * De ser ut som inloggningen och tar emot ett lösenord, så de finns inte i den
 * skarpa produktionen: där svarar de 404 om inte förhandsvisningen uttryckligen är
 * påslagen (`CRM_FORHANDSVISNING=1`, samma variabel som miljön crm bär och proxy.ts
 * läser). Avgörandet sker här på servern, vid varje begäran, med `arProduktion()`
 * ur lib/miljo.ts (Railways miljönamn `main`, aldrig NODE_ENV). I development, i
 * miljön crm och lokalt syns de som förut. Aldrig i ett sökindex: metadata här, och
 * app/robots.ts stänger /forhandsvisning i produktionen och hela sajten utanför den.
 */
export const dynamic = "force-dynamic";

export const metadata = { robots: { index: false, follow: false } };

export default function Layout({ children }: Readonly<{ children: React.ReactNode }>) {
  if (!forhandssidornaSyns({ produktion: arProduktion(), flagga: process.env.CRM_FORHANDSVISNING })) notFound();
  return children;
}
