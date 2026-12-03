"use client";

import { OnboardingWizard } from "@/components/auth/OnboardingWizard";
import { sparraAnrop } from "@/lib/crm/forhandsvisning";

/**
 * Dagens onboarding med påhittad inskickning (steg 7 C). Inget når en riktig ändpunkt:
 * spärren (lib/crm/forhandsvisning.ts, samma som /forhandsvisning/crm-konto) ger varje
 * anrop och serveråtgärd härifrån ett 404, installerad före första renderingen.
 *
 * Inskickningen: ett företagsnamn med ordet Felbolaget ger serverns sparfel; annars
 * läggs arbetsytan upp (några sekunder) och förhandsvisningen av CRM:et öppnas, i
 * testläget (`?testlage=1`) när Testa först är valt. Logga ut är en riktig
 * serveråtgärd och fungerar inte här.
 */
if (typeof window !== "undefined") {
  window.fetch = sparraAnrop(window.fetch.bind(window), () => window.location);
}

const vanta = (ms: number) => new Promise<void>((klar) => window.setTimeout(klar, ms));

export function OnboardingWizardForhand() {
  return (
    <OnboardingWizard
      epost="kim@exempel.test"
      namn="Kim Exempel"
      standardMalgrupp={{ roller: ["VD", "Inköpschef"], anstallda: [1, 50] }}
      standardRost={"Skriv kort och sakligt.\nDu-tilltal, inga utropstecken.\nEn fråga per mejl."}
      skickaIn={async (input) => {
        await vanta(2500);
        if (input.foretag.includes("Felbolaget"))
          return { success: false, error: "Uppgifterna gick inte att spara just nu. Försök igen om en stund. Det du fyllt i ligger kvar." };
        // Dagens åtgärd skickar vidare (redirect) och svarar aldrig: samma här.
        window.location.assign(input.testkund ? "/forhandsvisning/crm/oversikt?testlage=1" : "/forhandsvisning/crm/oversikt");
        return new Promise(() => undefined);
      }}
    />
  );
}
