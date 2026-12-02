/**
 * Installera som app och offlinebeskedet i CRM:ets skal (steg 5.18), utan
 * gränssnitt. Ren logik utan `@/`-importer (appinstallation.test.ts).
 *
 * Installationen har EN källa, `useInstallation` i lib/pwa.ts: händelsen
 * `beforeinstallprompt` fångas på modulnivå och kan bara `prompt()`:as en gång.
 * Menyvalet i arbetsytemenyn prenumererar på samma källa som dagens ruta i
 * sidfoten (components/InstalleraApp.tsx) och hjältebildens knapp, och lägger
 * aldrig till en egen lyssnare.
 */

/** Plattformen så som lib/pwa.ts avgör den (null före montering). */
export type Plattform = "kan-installera" | "ios" | "mac-safari" | "utan-stod" | "installerad";

/** Text på båda språken (samma form som `Localized` i lib/i18n.tsx). */
export type Text = { sv: string; en: string };

/**
 * Vad menyn erbjuder, med samma villkor som dagens ruta (SK-153): en knapp där
 * webbläsaren erbjuder installation, instruktionen på iOS, och ingenting när appen
 * redan körs installerad, på macOS Safari, i Firefox eller före montering. Aldrig
 * på kundens domän (SK-002: där finns inget Snajp-manifest).
 */
export function installationsval(plattform: Plattform | null, lage: { kundensDoman?: boolean } = {}): "knapp" | "instruktion" | null {
  if (lage.kundensDoman) return null;
  if (plattform === "kan-installera") return "knapp";
  if (plattform === "ios") return "instruktion";
  return null;
}

/**
 * Uppkopplingen ur `navigator.onLine`. Bara ett uttryckligt `false` är offline;
 * okänt (servern, före montering) ger inget besked, så att ingen rad blinkar fram.
 */
export function uppkoppling(onLine: boolean | undefined): "online" | "offline" {
  return onLine === false ? "offline" : "online";
}

/** Samma ord som dagens offlinesida (public/offline.html, SK-152). */
export const OFFLINE = {
  rubrik: { sv: "Ingen uppkoppling", en: "No connection" },
  text: {
    sv: "Appen når inte servern just nu. Din data ligger kvar, ingenting har gått förlorat. Försök igen när du har nät.",
    en: "The app cannot reach the server right now. Your data is still there and nothing has been lost. Try again when you are online."
  },
  igen: { sv: "Försök igen", en: "Try again" }
} satisfies Record<string, Text>;

/** Dagens ord för installationen (components/InstalleraApp.tsx), nu på båda språken. */
export const INSTALLATION = {
  rubrik: { sv: "Installera Snajp som app", en: "Install Snajp as an app" },
  knapp: { sv: "Egen ikon, eget fönster, ingen adressrad.", en: "Its own icon, its own window, no address bar." },
  ios: { sv: "Tryck på Dela och välj Lägg till på hemskärmen.", en: "Tap Share and choose Add to Home Screen." }
} satisfies Record<string, Text>;
