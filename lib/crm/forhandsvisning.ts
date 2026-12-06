/**
 * Förhandsvisningen når aldrig den riktiga backenden (steg 6.1, UI-29).
 *
 * app/forhandsvisning/crm/Forhandsvisning.tsx byter ut `window.fetch` och svarar
 * med påhittad data på de vägar vyerna anropar. Ett anrop som ingen svarsfil tar
 * hand om gick förut vidare till den riktiga `fetch`, med besökarens cookies: en
 * inloggad kund eller admin som öppnade förhandsvisningen kunde få riktig data
 * inblandad i den påhittade ytan, och i värsta fall göra en riktig skrivning.
 *
 * Nu svarar förhandsvisningen 404 med koden nedan på varje anrop till appens API
 * och varje server action som inget svar fångat. Andra anrop (sidbyten, typsnitt,
 * bilder) går som förut. Ren logik, så att `node --test` kan pröva den.
 *
 * Den publika demon (`/demo`, Antons beställning 2026-11-30, handoffen § 3) är
 * samma sidor och samma påhittade data, öppen för vem som helst. Allt här gäller
 * därför båda ytorna: vilka vyer som finns, att inget anrop lämnar ytan, och vart
 * den gamla demons adresser leder.
 */
import type { DashboardState } from "../data/dashboard.ts";
import { nyNyckel } from "./adress.ts";

/** Roten förhandsvisningens vyer ligger under. */
export const FORHANDS_BAS = "/forhandsvisning/crm";
/** Roten den publika demons vyer ligger under. */
export const DEMO_BAS = "/demo";

/** Är adressen den publika demon? */
export function arPublikDemo(pathname: string): boolean {
  return pathname === DEMO_BAS || pathname.startsWith(`${DEMO_BAS}/`);
}

/** Är adressen en yta med påhittad data, där inget anrop får nå den riktiga backenden? */
export function arPahittadYta(pathname: string): boolean {
  return pathname.startsWith("/forhandsvisning/") || arPublikDemo(pathname);
}

/**
 * Den som tittar i den publika demon: en kund hos Exempelbolaget AB med Leads,
 * Support och tillägget Leadslistor. Aldrig plattformsadmin, så Plattform, Byt
 * kund, vyväxeln och adminens inställningar finns inte, och aldrig inloggad, så
 * ingen knapp låtsas logga ut. Ett påhittat läge, aldrig en riktig session.
 */
export const PUBLIK_DEMOLAGE: DashboardState = {
  products: ["leads", "support"],
  addons: ["leadlists"],
  workspaceName: "Exempelbolaget AB",
  userEmail: null,
  signedIn: false,
  isDemo: false,
  isPlatformAdmin: false,
  vy: "admin",
  impersonation: null,
  arLasare: false,
  initialScope: "both"
};

/** Vyerna ytan kan visa. En ny vy läggs till här och i renderingen (Forhandsvisning.tsx). */
export const KANDA_VYER = [
  "oversikt", "bolag", "personer", "affarer", "uppgifter", "kalender", "synk", "sparrar", "utvecklare",
  "leads", "leads/alla", "leads/utkast", "leads/korningar", "leads/konversationer", "leads/uppfoljningar", "leads/samtal", "leads/listor", "leads/kampanjer", "leads/produkter",
  "support", "support/arenden", "support/testchatt", "support/overlamnade",
  "larande", "att-gora"
] as const;

/**
 * Plattformsadminens vyer (steg 5.14): bara i förhandsvisningen, bara när den som tittar
 * är plattformsadmin och inte i demovyn. De står INTE i `KANDA_VYER`, så att den publika
 * demon aldrig känner dem (`kandVy` svarar falskt och sidan 404).
 */
export const ADMINVYER = ["admin", "admin/kunder", "admin/paket", "admin/logg"] as const;

/** En kunds sida under Kunder (steg 5.15): `admin/kunder/<id>`. */
export const ADMINKUND = /^admin\/kunder\/[^/]+$/;

/** Visar förhandsvisningen adminvyn: en adminvy, ett adminläge, och aldrig den publika demon. */
export function adminvyVisas(vy: string, lage: Pick<DashboardState, "isPlatformAdmin" | "vy">, publik: boolean): boolean {
  return !publik && ((ADMINVYER as readonly string[]).includes(vy) || ADMINKUND.test(vy)) && lage.isPlatformAdmin && lage.vy !== "demo";
}

/**
 * Kvittons vyer (steg 5.13): produkten är vilande och når bara plattformsadmin (KV-01, AD-139),
 * aldrig i demovyn och aldrig i den publika demon. Som adminvyerna står de inte i `KANDA_VYER`.
 * Saknar arbetsytan produkten visar vyn själv förklaringen (KV-03, `?produkter=` styr den).
 */
export const KVITTOVYER = ["kvitton", "kvitton/underlag", "kvitton/assistenten"] as const;

export function kvittovyVisas(vy: string, lage: Pick<DashboardState, "isPlatformAdmin" | "vy">, publik: boolean): boolean {
  return !publik && (KVITTOVYER as readonly string[]).includes(vy) && lage.isPlatformAdmin && lage.vy !== "demo";
}

/**
 * Finns vyn: en känd vy, en körnings eller en listas egen sida, eller en
 * inställningssektion. Förhandsvisningen visar översikten för en okänd väg; den
 * publika demon svarar 404, eftersom den är öppen och får länkas till.
 * `sektionFinns` frågar inställningsregistret (lib/crm/installningar.ts), som bär
 * ikoner och därför inte laddas härifrån.
 */
export function kandVy(vy: string, sektionFinns: (delar: string[]) => boolean): boolean {
  if ((KANDA_VYER as readonly string[]).includes(vy)) return true;
  if (/^leads\/(korningar|listor|produkter)\/[^/]+$/.test(vy)) return true;
  // Bolaget som helsida (planen 2026-12-04, del I steg 4).
  if (/^bolag\/[^/]+$/.test(vy)) return true;
  if (vy === "installningar") return true;
  if (vy.startsWith("installningar/")) return sektionFinns(vy.slice("installningar/".length).split("/"));
  return false;
}

/**
 * Den gamla demons adresser (till och med 2026-11-30: arbetsytans vyer mot
 * exempeldata) och var samma sak finns i den nya. Utskick och marknadssidor bär
 * de gamla länkarna, så de ska landa rätt och inte i en 404. `null` = ingen
 * gammal adress. `vy` är den gamla sidans `?vy=`.
 */
export function gammalDemoadress(slug: readonly string[], vy?: string | null): string | null {
  const [sektion, under] = slug;
  if (!sektion) return null;
  // Nycklarna före steg 7 (lib/crm/adress.ts: `nyNyckel`): `iris/...` och `kundtjanst/...`
  // är samma vy under `leads/...` och `support/...`. Iris äldsta undersidor i två led först.
  if (sektion === "iris" || sektion === "kundtjanst") {
    const aldre: Record<string, string> = { pipeline: "leads/alla", granskning: "leads/utkast", installningar: "installningar/iris" };
    if (sektion === "iris" && under && slug.length === 2 && aldre[under]) return `${DEMO_BAS}/${aldre[under]}`;
    return `${DEMO_BAS}/${nyNyckel(slug.join("/"))}`;
  }
  if (under) return null;
  // `leads` och `support` är sedan steg 7 vyer i sig (Leads- och Support-översikten). Bara
  // den gamla demons flikval (`?vy=`) leds vidare.
  if (sektion === "leads") {
    if (!vy) return null;
    return `${DEMO_BAS}/${vy === "listor" ? "leads/listor" : vy === "korningar" ? "leads/korningar" : "leads/alla"}`;
  }
  const mal: Record<string, string> = {
    aktivitet: "oversikt",
    emails: "leads/utkast",
    crm: "leads/listor",
    companies: "bolag",
    contacts: "personer",
    inbox: "support",
    regler: "installningar/kundtjanst",
    kontroll: "installningar/iris",
    analytics: "oversikt",
    assistant: "oversikt",
    // Kvittohanteraren står på is sedan 2026-10-17 (lib/routes.ts: VILANDE_PRODUKTER).
    kvitton: "oversikt",
    bokforing: "oversikt"
  };
  return mal[sektion] ? `${DEMO_BAS}/${mal[sektion]}` : null;
}

/**
 * Testkundens läge i förhandsvisningen (steg 7 C), ur adressen: `?testlage=1` är testläge med
 * körningar kvar i dag, `?testlage=slut` är testläge med taket nått. Utan parametern svarar
 * förhandsvisningen som för en vanlig kund. Den publika demon får aldrig testläge ur adressen.
 */
export type Forhandstestlage = "av" | "kvar" | "slut";

export function forhandsTestlage(pathname: string, search: string): Forhandstestlage {
  if (arPublikDemo(pathname) || !arPahittadYta(pathname)) return "av";
  const varde = new URLSearchParams(search).get("testlage");
  return varde === "1" ? "kvar" : varde === "slut" ? "slut" : "av";
}

/** Koden i 404-svaret, så att en vy som saknar sitt påhittade svar syns som just det. */
export const FORHANDSVISNING_FANGAR_INTE = "forhandsvisning_fangar_inte";

/** Nexts rubrik på en server action (next/dist/client/components/app-router-headers.js). */
const SERVER_ACTION = "next-action";

/**
 * Ska anropet stoppas: sidan är förhandsvisningen eller den publika demon, och
 * anropet går till appens eget API eller är en server action. `sida` är `window.location`.
 */
export function stoppasIForhandsvisning(sida: { pathname: string; origin: string }, url: URL, init?: { headers?: HeadersInit }): boolean {
  if (!arPahittadYta(sida.pathname)) return false;
  if (url.origin !== sida.origin) return false;
  if (url.pathname === "/api" || url.pathname.startsWith("/api/")) return true;
  return new Headers(init?.headers).has(SERVER_ACTION);
}

/**
 * Adminens anrop (`/api/admin/…`) i den publika demon: de stoppas FÖRE de påhittade
 * svaren. Förhandsvisningen svarar på Byt kunds kundlista, så att plattformsadminens
 * vy går att visa; i demon finns ingen admin, och då ska inte heller hans väg svara.
 */
export function adminanropIDemon(sida: { pathname: string; origin: string }, url: URL): boolean {
  if (!arPublikDemo(sida.pathname) || url.origin !== sida.origin) return false;
  return url.pathname === "/api/admin" || url.pathname.startsWith("/api/admin/");
}

/**
 * Spärren ensam, för förhandssidor som inte har några påhittade svar att ge
 * (kontots sidor under /forhandsvisning/crm-konto, steg 5.17): `riktig` lindad
 * så att varje anrop till appens API och varje server action får `stoppatSvar`
 * medan adressen är en yta med påhittad data. Allt annat (sidbyten, typsnitt,
 * statiska filer) går till `riktig` som förut. `sida` läses vid varje anrop,
 * så att en sida som lämnat förhandsvisningen inte längre stoppas.
 */
export function sparraAnrop(riktig: typeof fetch, sida: () => { pathname: string; origin: string }): typeof fetch {
  return (in_: RequestInfo | URL, init?: RequestInit) => {
    const s = sida();
    const href = typeof in_ === "string" ? in_ : in_ instanceof URL ? in_.href : in_.url;
    const url = new URL(href, s.origin);
    const rubriker = init?.headers ?? (typeof in_ === "object" && !(in_ instanceof URL) ? in_.headers : undefined);
    if (stoppasIForhandsvisning(s, url, { headers: rubriker })) return Promise.resolve(stoppatSvar(url));
    return riktig(in_, init);
  };
}

/**
 * Syns förhandssidorna under /forhandsvisning/crm-konto (inloggningen,
 * återställningen och onboardingen med påhittade svar)? Överallt utom i den
 * skarpa produktionen (`arProduktion()` i lib/miljo.ts), och där bara om
 * förhandsvisningen uttryckligen är påslagen med `CRM_FORHANDSVISNING=1`, samma
 * variabel som miljön `crm` bär (proxy.ts). En riktig kund ska inte kunna landa
 * på en sida som ser ut som inloggningen och tar emot ett lösenord.
 */
export function forhandssidornaSyns(miljo: { produktion: boolean; flagga?: string | null }): boolean {
  return !miljo.produktion || miljo.flagga === "1";
}

/** Svaret på ett stoppat anrop, i samma form som proxyns fel (`kod`, `error`) och API:ts (`detail.code`). */
export function stoppatSvar(url: URL): Response {
  const text = {
    sv: `Förhandsvisningen svarar inte på ${url.pathname}. Inget anrop lämnar förhandsvisningen.`,
    en: `The preview does not answer ${url.pathname}. No request leaves the preview.`
  };
  return new Response(
    JSON.stringify({
      kod: FORHANDSVISNING_FANGAR_INTE,
      error: text.sv,
      detail: { code: FORHANDSVISNING_FANGAR_INTE, meddelande: text.sv, message: text.en }
    }),
    { status: 404, headers: { "Content-Type": "application/json" } }
  );
}
