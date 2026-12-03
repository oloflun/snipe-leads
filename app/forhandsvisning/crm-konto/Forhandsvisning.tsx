"use client";

import { Aterstallning } from "@/components/crm/app/konto/Aterstallning";
import { Inloggning } from "@/components/crm/app/konto/Inloggning";
import { Onboarding } from "@/components/crm/app/konto/Onboarding";
import { sparraAnrop } from "@/lib/crm/forhandsvisning";
import type { AuthActionResult } from "@/lib/actions/auth";
import type { Tema } from "@/lib/tema";

type Svar = AuthActionResult;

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
 * - `kast@…`: åtgärden kastar i stället för att svara (nätet föll), också vid återställning.
 * - allt annat: fel e-postadress eller lösenord.
 *
 * Återställningen: `?inloggad=nej` ger serverns svar när sessionen inte gick att
 * sätta (logga in med det nya lösenordet), annars är man inloggad efter bytet.
 *
 * Onboardingen: ett företagsnamn med ordet Felbolaget ger serverns sparfel, ordet
 * Kastbolaget att åtgärden kastar; annars läggs arbetsytan upp (några sekunder) och
 * förhandsvisningen av CRM:et öppnas. Valet i första steget följer adressen
 * (steg 7 C): `onboarding?vag=testa` förväljer Testa först, `?vag=provperiod` eller
 * inget val Starta provperioden. `inloggning?mode=signup&vag=testa` bär valet vidare
 * till onboardingen när kontot skapas. Onboardingen här är den nya formen, som inte
 * är inkopplad (Anton 2026-12-03); dagens onboarding med valet visas på
 * /forhandsvisning/onboarding.
 *
 * Varje komponent får `forhandsvisning`: sidan märks överst som förhandsvisning med
 * länken till den riktiga inloggningen, och fälten bjuder inte in lösenordshanteraren.
 * Sidorna finns inte i produktionen (layout.tsx).
 */

/**
 * Spärren mot riktiga anrop (samma som /forhandsvisning/crm, lib/crm/forhandsvisning.ts):
 * varje anrop till appens API och varje server action härifrån får ett 404 med koden
 * `forhandsvisning_fangar_inte`, så att inget på de här sidorna någonsin når en riktig
 * ändpunkt. Installerad när modulen laddas i webbläsaren, före första renderingen.
 */
if (typeof window !== "undefined") {
  window.fetch = sparraAnrop(window.fetch.bind(window), () => window.location);
}

/** Åtgärden kastar, som när nätet faller mitt i ett anrop. */
function kasta(): never {
  throw new TypeError("Failed to fetch");
}

const BAS = "/forhandsvisning/crm-konto";
const CRM = "/forhandsvisning/crm/oversikt";

const vanta = (ms: number) => new Promise<void>((klar) => window.setTimeout(klar, ms));
const borjar = (epost: string, med: string) => epost.trim().toLowerCase().startsWith(med);

/** Påhittad `signInWithPassword`. Lösenordet läses inte: det tas emot och kastas. */
async function loggaIn(email: string, _password: string, _nextPath?: string, totp?: string): Promise<Svar> {
  await vanta(500);
  if (borjar(email, "kast@")) kasta();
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
  if (borjar(email, "kast@")) kasta();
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
function sparaLosenord(inloggad: boolean) {
  return async (password: string): Promise<Svar> => {
    await vanta(600);
    if (password.length < 8) return { success: false, error: "Lösenordet är för kort." };
    return { success: true, message: inloggad ? "Lösenordet är bytt. Du är inloggad." : "Lösenordet är bytt. Logga in med det nya lösenordet." };
  };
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
      forhandsvisning
    />
  );
}

export function AterstallningForhand({ tema, giltig, inloggad }: Readonly<{ tema: Tema; giltig: boolean; inloggad: boolean }>) {
  // Beskedet efter bytet står kvar tills knappen väljs.
  return (
    <Aterstallning
      tema={tema}
      giltig={giltig}
      token={giltig ? "exempel" : undefined}
      spara={sparaLosenord(inloggad)}
      oppna={(url) => oppna(url)}
      inloggning={`${BAS}/inloggning`}
      forhandsvisning
    />
  );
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
        if (input.foretag.includes("Kastbolaget")) kasta();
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
      forhandsvisning
    />
  );
}
