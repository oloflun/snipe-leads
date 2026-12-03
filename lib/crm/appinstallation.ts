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
export function installationsval(plattform: Plattform | null, lage: { kundensDoman?: boolean; publikDemo?: boolean } = {}): "knapp" | "instruktion" | null {
  if (lage.kundensDoman) return null;
  // Den publika demon (/demo): den installerade appen öppnar inloggningen, inte demon.
  if (lage.publikDemo) return null;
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

/**
 * Offlineradens ord (SK-152). Dagens offlinesida (public/offline.html) säger att
 * ingenting har gått förlorat; det stämmer för en sida som laddats om, inte för en
 * öppen CRM-sida med något osparat. Raden säger därför bara det som är sant: det
 * sparade finns kvar, det man gör nu sparas inte förrän nätet är tillbaka, och en
 * omladdning utan nät ger offlinesidan (service workern) och tar det osparade med sig.
 * I den publika demon finns ingen egen data: där säger raden bara att nätet saknas.
 */
export const OFFLINE = {
  rubrik: { sv: "Ingen uppkoppling", en: "No connection" },
  text: {
    sv: "Appen når inte servern. Det som redan är sparat finns kvar, men det du gör nu sparas inte förrän nätet är tillbaka. Ladda inte om sidan.",
    en: "The app cannot reach the server. What is already saved is still there, but what you do now is not saved until the connection is back. Do not reload the page."
  },
  demotext: { sv: "Webbläsaren saknar nät just nu.", en: "The browser has no connection right now." },
  igen: { sv: "Försök igen", en: "Try again" },
  fortfarande: { sv: "Fortfarande ingen uppkoppling", en: "Still no connection" },
  tillbaka: {
    sv: "Uppkopplingen är tillbaka. Det som inte hann hämtas kan hämtas om med vyns Försök igen.",
    en: "The connection is back. Anything that did not load can be fetched again with the view's Try again."
  }
} satisfies Record<string, Text>;

/** Förklaringen på offlineraden: i den publika demon bara att nätet saknas. */
export function offlinetext(lage: { publikDemo?: boolean } = {}): Text {
  return lage.publikDemo ? OFFLINE.demotext : OFFLINE.text;
}

/**
 * Nätprovet bakom Försök igen: ett litet anrop som går till servern och aldrig
 * besvaras ur en cache. `HEAD` på offlinesidan: service workern (public/sw.js)
 * släpper allt som inte är GET rakt till nätet, `no-store` hoppar förbi
 * webbläsarens cache, filen är statisk och rör varken databas eller inloggning,
 * och vägen ligger utanför /api, så att förhandsvisningens och demons spärr
 * (lib/crm/forhandsvisning.ts) inte svarar i nätets ställe.
 */
export const NATPROV = { url: "/offline.html", init: { method: "HEAD", cache: "no-store" } } as const;

/**
 * Finns nätet? Varje svar från servern, vilken status det än har, betyder att den
 * gick att nå; ett anrop som kastar (TypeError i webbläsaren) betyder att den inte
 * gick det. Laddar aldrig om sidan.
 */
export async function provaNatet(hamta: (url: string, init: RequestInit) => Promise<Response>): Promise<"finns" | "saknas"> {
  try {
    await hamta(NATPROV.url, { ...NATPROV.init });
    return "finns";
  } catch {
    return "saknas";
  }
}

/** Dagens ord för installationen (components/InstalleraApp.tsx), nu på båda språken. */
export const INSTALLATION = {
  rubrik: { sv: "Installera Snajp som app", en: "Install Snajp as an app" },
  knapp: { sv: "Egen ikon, eget fönster, ingen adressrad.", en: "Its own icon, its own window, no address bar." },
  ios: { sv: "Tryck på Dela och välj Lägg till på hemskärmen.", en: "Tap Share and choose Add to Home Screen." }
} satisfies Record<string, Text>;
