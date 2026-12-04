"use client";

import { Aterstallning } from "@/components/crm/app/konto/Aterstallning";
import { Inloggning, type OAuthUtbud } from "@/components/crm/app/konto/Inloggning";
import { Onboarding } from "@/components/crm/app/konto/Onboarding";
import { oppnaEfterIdentitetsbyte } from "@/components/dashboard/DashboardContext";
import { requestPasswordReset, signInWithOAuth, signInWithPassword, signOut, signUpWithPassword, updatePassword } from "@/lib/actions/auth";
import { saveBusinessContext } from "@/lib/actions/onboarding";
import type { Tema } from "@/lib/tema";

/**
 * INTE INKOPPLADE (2026-12-03). Ingen riktig sida använder de här komponenterna, och inte
 * heller Inloggning.tsx, Aterstallning.tsx, Onboarding.tsx och Kontoram.tsx: de visas bara
 * i förhandsvisningen (app/forhandsvisning/crm-konto). Anton sade nej till onboardingen i
 * ny form: "Behåll det befintliga, rena onboardingflödets utseende och lägg ändringarna om
 * testkontot där istället för att göra om det helt". Inloggningen leder rakt in i
 * onboardingen, så samma sak gäller den: en ny kund ska inte möta två formspråk i samma
 * flöde. `/login`, `/auth/reset` och `/onboarding` visar därför dagens sidor
 * (components/auth/LoginForm.tsx, ResetPasswordForm.tsx, OnboardingWizard.tsx).
 *
 * Kontots sidor i CRM:ets form, kopplade till de riktiga serveråtgärderna (steg 7,
 * docs/crm/bestallningar/steg-7-adresser.md § 2 punkt 8): `/login`, `/auth/reset` och
 * `/onboarding`. Samma åtgärder som dagens sidor (components/auth/LoginForm.tsx,
 * ResetPasswordForm.tsx, OnboardingWizard.tsx), och samma navigering efter dem:
 *
 * - En inloggning, en registrering och en utloggning byter identitet: en hård navigering
 *   som också säger till appens andra flikar (`oppnaEfterIdentitetsbyte`, INV-SEC-014).
 * - En OAuth-leverantör öppnas med `window.location.assign`, som i dag.
 *
 * Förhandsvisningen (app/forhandsvisning/crm-konto) visar samma komponenter med
 * påhittade åtgärder; dagens sidor ligger kvar bakom nödbromsen (app/gamla).
 */

export function InloggningSida({ tema, oauth }: Readonly<{ tema: Tema; oauth: OAuthUtbud }>) {
  return (
    <Inloggning
      tema={tema}
      oauth={oauth}
      loggaIn={signInWithPassword}
      skapaKonto={signUpWithPassword}
      begarAterstallning={requestPasswordReset}
      oauthInloggning={signInWithOAuth}
      oppna={(url, slag) => (slag === "leverantor" ? window.location.assign(url) : oppnaEfterIdentitetsbyte(url))}
    />
  );
}

export function AterstallningSida({ tema, giltig, token }: Readonly<{ tema: Tema; giltig: boolean; token?: string }>) {
  return (
    <Aterstallning
      tema={tema}
      giltig={giltig}
      token={token}
      spara={updatePassword}
      // Efter bytet är man inloggad (eller ska logga in med det nya lösenordet): en hård
      // navigering, så att inget från sessionen före bytet står kvar.
      oppna={(url) => oppnaEfterIdentitetsbyte(url)}
    />
  );
}

export function OnboardingSida({
  tema,
  epost,
  namn,
  standardMalgrupp,
  standardRost
}: Readonly<{
  tema: Tema;
  epost: string | null;
  namn: string | null;
  standardMalgrupp: { roller: string[]; anstallda: [number, number] };
  standardRost: string;
}>) {
  return (
    <Onboarding
      tema={tema}
      epost={epost}
      namn={namn}
      standardMalgrupp={standardMalgrupp}
      standardRost={standardRost}
      skickaIn={saveBusinessContext}
      loggaUt={signOut}
      oppna={(url) => oppnaEfterIdentitetsbyte(url)}
    />
  );
}
