"use client";

import { Aterstallning } from "@/components/crm/app/konto/Aterstallning";
import { Inloggning } from "@/components/crm/app/konto/Inloggning";
import { Onboarding } from "@/components/crm/app/konto/Onboarding";
import type { AuthActionResult } from "@/lib/actions/auth";

type Svar = AuthActionResult;
import type { Tema } from "@/lib/tema";

/**
 * Förhandsvisningen av kontots sidor i CRM:ets form (steg 5.17): inloggningen,
 * återställningen och onboardingen, utan databas och utan inloggning. Dagens
 * /login, /auth/reset och /onboarding rörs inte; de nya komponenterna visas BARA här.
 *
 * Åtgärderna nedan är påhittade och har dagens signaturer (lib/actions/auth.ts,
 * lib/actions/onboarding.ts). De tar emot lösenordet och kastar det: inget sparas,
 * inget skrivs ut, inget skickas. Svaret styrs av adressens början, så att varje
 * besked går att se:
 *
 * - `kim@exempel.test`: inloggad, till förhandsvisningen av CRM:et.
 * - `tva@exempel.test`: kodsteget; koden 123456 släpper in, annan kod är fel.
 * - `sparr@…`: spärren efter för många försök (också vid återställning).
 * - `obekraftad@…`: obekräftad adress.
 * - `server@…`: serverfel (inloggning) eller att mejlet inte gick att skicka (återställning).
 * - `upptagen@…` vid Skapa konto: adressen har redan ett konto.
 * - allt annat: fel e-postadress eller lösenord.
 *
 * Onboardingen: ett företagsnamn med ordet Felbolaget ger serverns sparfel; annars
 * läggs arbetsytan upp (några sekunder) och förhandsvisningen av CRM:et öppnas.
 */

const BAS = "/forhandsvisning/crm-konto";
const CRM = "/forhandsvisning/crm/oversikt";

const vanta = (ms: number) => new Promise<void>((klar) => window.setTimeout(klar, ms));
const borjar = (epost: string, med: string) => epost.trim().toLowerCase().startsWith(med);

/** Påhittad `signInWithPassword`. Lösenordet läses inte: det tas emot och kastas. */
async function loggaIn(email: string, _password: string, _nextPath?: string, totp?: string): Promise<Svar> {
  await vanta(500);
  if (borjar(email, "sparr@")) return { success: false, kod: "for_manga_forsok" };
  if (borjar(email, "obekraftad@"))
    return { success: false, error: "Adressen är inte verifierad än. Klicka på länken i mailet vi skickade — kolla skräpposten om det inte kommit fram." };
  if (borjar(email, "server@")) return { success: false, error: "Det gick inte just nu. Försök igen om en stund, och hör av dig om det upprepas." };
  if (borjar(email, "tva@")) {
    if (!totp) return { success: false, kod: "tvafaktor_kravs" };
    return totp.replace(/\s/g, "") === "123456" ? { success: true, url: CRM } : { success: false, kod: "tvafaktor_fel" };
  }
  if (borjar(email, "kim@")) return { success: true, url: CRM };
  return { success: false, error: "Fel e-postadress eller lösenord." };
}

/** Påhittad `signUpWithPassword`. */
async function skapaKonto(email: string, password: string, _fullName: string): Promise<Svar> {
  await vanta(500);
  if (password.length < 8) return { success: false, error: "Lösenordet är för kort." };
  if (borjar(email, "upptagen@"))
    return { success: false, error: "Det finns redan ett konto med den adressen. Logga in, eller använd magic link om du glömt lösenordet." };
  return { success: true, url: `${BAS}/onboarding` };
}

/** Påhittad `requestPasswordReset`: samma svar med och utan konto. */
async function begarAterstallning(email: string): Promise<Svar> {
  await vanta(500);
  if (borjar(email, "sparr@")) return { success: false, kod: "for_manga_forsok" };
  if (borjar(email, "server@")) return { success: false, error: "Mailet kunde inte skickas just nu. Vänta en stund och försök igen, eller kontakta support." };
  return { success: true };
}

/** Påhittad `signInWithOAuth`: leverantörerna är inte konfigurerade här. */
async function oauthInloggning(provider: "google" | "azure"): Promise<Svar> {
  await vanta(300);
  return { success: false, error: `${provider === "google" ? "Google" : "Microsoft"}-inloggning är inte konfigurerad än. Kontakta support.` };
}

/** Påhittad `updatePassword`. Lösenordet läses bara för längden, som servern. */
async function sparaLosenord(password: string): Promise<Svar> {
  await vanta(600);
  if (password.length < 8) return { success: false, error: "Lösenordet är för kort." };
  return { success: true, message: "Lösenordet är bytt. Du är inloggad." };
}

/** Förhandsvisningens navigering: dagens mål pekas om till förhandsvisningen av CRM:et. */
function oppna(url: string, fordrojning = 0) {
  const mal = url === "/dashboard" ? CRM : url;
  window.setTimeout(() => window.location.assign(mal), fordrojning);
}

export function InloggningForhand({ tema, oauth }: Readonly<{ tema: Tema; oauth: boolean }>) {
  return (
    <Inloggning
      tema={tema}
      oauth={{ google: oauth, microsoft: oauth }}
      loggaIn={loggaIn}
      skapaKonto={skapaKonto}
      begarAterstallning={begarAterstallning}
      oauthInloggning={oauthInloggning}
      oppna={(url) => oppna(url)}
    />
  );
}

export function AterstallningForhand({ tema, giltig }: Readonly<{ tema: Tema; giltig: boolean }>) {
  // Beskedet efter bytet står en stund innan förhandsvisningen går vidare.
  return <Aterstallning tema={tema} giltig={giltig} token={giltig ? "exempel" : undefined} spara={sparaLosenord} oppna={(url) => oppna(url, 2500)} inloggning={`${BAS}/inloggning`} />;
}

export function OnboardingForhand({ tema }: Readonly<{ tema: Tema }>) {
  return (
    <Onboarding
      tema={tema}
      epost="kim@exempel.test"
      namn="Kim Exempel"
      standardMalgrupp={{ roller: ["VD", "Inköpschef"], anstallda: [1, 50] }}
      standardRost={"Skriv kort och sakligt.\nDu-tilltal, inga utropstecken.\nEn fråga per mejl."}
      skickaIn={async (input) => {
        await vanta(2500);
        if (input.foretag.includes("Felbolaget"))
          return { success: false, error: "Uppgifterna gick inte att spara just nu. Försök igen om en stund. Det du fyllt i ligger kvar." };
        // Dagens åtgärd skickar vidare (redirect) och svarar aldrig: samma här.
        window.location.assign(CRM);
        return new Promise(() => undefined);
      }}
      loggaUt={async () => {
        await vanta(300);
        return { url: `${BAS}/inloggning` };
      }}
      oppna={(url) => oppna(url)}
    />
  );
}
