/**
 * Granskarens vy i appen (den autonoma supportagenten, K2 efter uppgift 2.1 och 2.2).
 *
 * Granskaren öppnar kundens sida i en egen webbläsare utan inloggning, med kakan
 * `snajp.granskare` som fångsten fått genom att lösa in biljetten
 * (`app/api/granskare/session/route.ts`, `granskare/src/inlosning.js`). Här står de tre
 * regler som låter den sessionen rita kundens sidor, och bara dem:
 *
 *  1. Vägarna (`granskarenFarOppna`): kundens vyer under `/dashboard`, ur navigationens
 *     register (`lib/crm/vyregister.ts`). Aldrig en adminvy, aldrig något under Plattform,
 *     aldrig en vy för plattformsadmin och aldrig något registret inte känner. Allt annat
 *     nekas, också en väg i fel form.
 *  2. Proxyns beslut (`granskarProxybeslut`): bara med brytaren GRANSKARE_PA på, bara utan
 *     inloggning och bara med en kaka i sessionens form. Varje skrivning nekas, också en
 *     serveråtgärd, som är en POST till sidans adress. Kakan är klientdata: proxyn prövar
 *     bara formen, och layouten prövar sessionen mot backenden.
 *  3. Arbetsytan (`granskarensArbetsytaUr`, `granskarTillstand`): kundens namn, produkter
 *     och tillägg ur backendens svar på `GET /api/granskare/session`, som layouten frågar
 *     vid varje sida (`lib/vy.ts: granskarensArbetsyta`). Skrivskyddad: läsarens roll och
 *     omfånget 2.1 valde (läsare med hela insynen, som `requireSnajpTenant`).
 *
 * Modulen är ren (inga Next-anrop), så att `lib/snajp/granskarvy.test.ts` prövar den med
 * `node --test`.
 */
import { arAdminnyckel } from "../crm/adress.ts";
import { NAVDATA, SEKTIONSALIAS, SEKTIONSDATA, type Navdata, type Sektionsdata } from "../crm/vyregister.ts";
import { isAddonKey, type AddonKey } from "../addons.ts";
import { arVilande, isProductKey, type ProductKey, type Scope } from "../routes.ts";
import type { DashboardState } from "../data/dashboard.ts";
import { arSessionsnyckel, granskarNekar, type GranskarNej, type Granskarlage } from "./granskare.ts";
import { STANDARDINSYN } from "./omfangsrubriker.ts";

// ---------------------------------------------------------------------------
// 1. Vägarna
// ---------------------------------------------------------------------------

/** Inställningarnas väg under `/dashboard`. Sektionerna står i SEKTIONSDATA. */
const INSTALLNINGAR = "installningar";

/** En adminvy: plattformsadminens, under Plattform eller under adminytans rot. */
function arAdminvy(post: Navdata): boolean {
  return post.roll === "plattformsadmin" || post.kategori === "plattform" || arAdminnyckel(post.nyckel);
}

/** En sektion bara plattformsadmin når: plattformens reglage och tvåstegsverifieringen. */
function arAdminsektion(sektion: Sektionsdata): boolean {
  return Boolean(sektion.adminOnly) || sektion.grupp === "plattformen" || Boolean(sektion.utanTvafaktorkrav);
}

/** Posten med den längsta nyckel som vägen står under, eller null. */
function langsta<T>(nyckel: string, poster: readonly T[], nyckelFor: (post: T) => string): T | null {
  let basta: T | null = null;
  let langd = -1;
  for (const post of poster) {
    const n = nyckelFor(post);
    if ((nyckel === n || nyckel.startsWith(`${n}/`)) && n.length > langd) {
      basta = post;
      langd = n.length;
    }
  }
  return basta;
}

function vyTillaten(nyckel: string): boolean {
  const post = langsta(nyckel, NAVDATA, (p) => p.nyckel);
  return post !== null && post.byggd && !arAdminvy(post);
}

function sektionTillaten(rest: string): boolean {
  if (rest === "") return true;
  const alias = langsta(rest, Object.keys(SEKTIONSALIAS), (n) => n);
  const nyckel = alias ? SEKTIONSALIAS[alias].nyckel : rest;
  const sektion = langsta(nyckel, SEKTIONSDATA, (s) => s.nyckel);
  return sektion !== null && sektion.byggd && !arAdminsektion(sektion);
}

/** `/dashboard` och dess undersidor, med segment av bokstäver, siffror, `_` och `-`. */
const APPVAG = /^\/dashboard((?:\/[A-Za-z0-9_-]+)*)\/?$/;

/**
 * Får granskarens session rita sidan på `pathname`? Bara kundens vyer och sektioner ur
 * registret, med undersidor (`/dashboard/bolag/<id>`). Allt annat är nej: adminytan,
 * Plattform, vyerna för plattformsadmin, `/settings`, `/onboarding`, dagens app bakom
 * nödbromsen, en okänd vy och varje väg i fel form.
 */
export function granskarenFarOppna(pathname: string): boolean {
  if (typeof pathname !== "string") return false;
  const traff = APPVAG.exec(pathname);
  if (!traff) return false;
  const nyckel = traff[1].replace(/^\//, "");
  if (nyckel === "") return true;
  if (nyckel === INSTALLNINGAR || nyckel.startsWith(`${INSTALLNINGAR}/`)) {
    return sektionTillaten(nyckel.slice(INSTALLNINGAR.length).replace(/^\//, ""));
  }
  return vyTillaten(nyckel);
}

// ---------------------------------------------------------------------------
// 2. Proxyns beslut
// ---------------------------------------------------------------------------

/** Metoder som bara läser en sida. En serveråtgärd är en POST och nekas. */
const SIDLASNING = new Set(["GET", "HEAD"]);

export type GranskarProxyfall = {
  metod: string;
  pathname: string;
  /** Finns en inloggning (proxyns sessions-JWT)? Då finns inget granskarläge. */
  inloggad: boolean;
  /** Brytaren GRANSKARE_PA (`granskarePa()`). */
  pa: boolean;
  /** Kakan `snajp.granskare`, som den kom. Bara formen prövas här. */
  kaka: string | null | undefined;
  /** Nödbromsen GAMLA_GRANSSNITTET: dagens app ritas aldrig för granskaren. */
  broms: boolean;
};

/**
 * Vad proxyn gör med en begäran utan inloggning på en skyddad väg.
 *
 * - `null`: som förut (inloggningens omdirigering). Alltid med brytaren av, med en
 *   inloggning, utan en kaka i sessionens form, med nödbromsen och för varje väg
 *   granskaren inte får öppna.
 * - `"slapp"`: en läsning av en av kundens sidor; layouten prövar sessionen.
 * - ett svar: varje skrivning, serveråtgärder med, nekas med 403 `granskare_las`
 *   (en adminväg 404), som i webbens API-proxy och i backenden.
 */
export function granskarProxybeslut(fall: GranskarProxyfall): "slapp" | GranskarNej | null {
  if (!fall.pa || fall.inloggad || !arSessionsnyckel(fall.kaka)) return null;
  const metod = String(fall.metod || "GET").toUpperCase();
  if (!SIDLASNING.has(metod)) {
    // OPTIONS läser i API:t men är ingen sidläsning: den nekas här som en skrivning.
    return granskarNekar(metod === "OPTIONS" ? "POST" : metod, fall.pathname);
  }
  if (fall.broms) return null;
  return granskarenFarOppna(fall.pathname) ? "slapp" : null;
}

/**
 * Är begäran en serveråtgärd? Med JavaScript bär den huvudet `Next-Action`; utan bär den
 * en formulärkropp, som en sidläsning aldrig har. Granskarens läge finns inte under en
 * serveråtgärd (`lib/vy.ts`), så att varje åtgärd ser en besökare utan inloggning.
 */
export function arServeratgard(huvuden: { get(namn: string): string | null }): boolean {
  if (huvuden.get("next-action")) return true;
  const typ = (huvuden.get("content-type") ?? "").toLowerCase();
  return typ.startsWith("multipart/form-data") || typ.startsWith("application/x-www-form-urlencoded");
}

// ---------------------------------------------------------------------------
// 3. Arbetsytan
// ---------------------------------------------------------------------------

export type GranskarArbetsyta = {
  /** Arbetsytans namn, eller null när backenden inte har det. */
  namn: string | null;
  /** Kundens produkter, utan de vilande (som kunden själv ser dem). */
  produkter: ProductKey[];
  tillagg: AddonKey[];
};

/**
 * Arbetsytan ur backendens svar (`arbetsyta` i `GET /api/granskare/session`), eller null
 * när fältet saknas eller har fel form. Okända produkter och tillägg stryks: granskaren
 * ser mindre, aldrig mer.
 */
export function granskarensArbetsytaUr(svar: unknown): GranskarArbetsyta | null {
  if (!svar || typeof svar !== "object") return null;
  const a = (svar as Record<string, unknown>).arbetsyta;
  if (!a || typeof a !== "object") return null;
  const { namn, produkter, tillagg } = a as Record<string, unknown>;
  if (namn !== null && typeof namn !== "string") return null;
  if (!Array.isArray(produkter) || !Array.isArray(tillagg)) return null;
  return {
    namn: typeof namn === "string" && namn.trim() ? namn.trim() : null,
    produkter: produkter
      .filter((p): p is ProductKey => typeof p === "string" && isProductKey(p))
      .filter((p) => !arVilande(p)),
    tillagg: tillagg.filter((t): t is AddonKey => typeof t === "string" && isAddonKey(t))
  };
}

/**
 * Tillståndet layouten ger granskarens session: kundens arbetsyta, skrivskyddad.
 *
 * Läsarens roll stänger varje skrivande knapp (`useSkrivratt`), och `signedIn` är falskt
 * så att hjälpen, notiserna och testläget inte ritas: de hör till en inloggad användare.
 * Spärren som räknas sitter ändå i proxyn, webbens API-proxy och backenden.
 */
export function granskarTillstand(lage: Granskarlage, arbetsyta: GranskarArbetsyta, initialScope: Scope): DashboardState {
  return {
    products: arbetsyta.produkter,
    addons: arbetsyta.tillagg,
    workspaceName: arbetsyta.namn ?? lage.slug,
    userEmail: null,
    signedIn: false,
    isDemo: false,
    isPlatformAdmin: false,
    vy: "admin",
    impersonation: null,
    arLasare: true,
    arAgare: false,
    roll: "lasare",
    insyn: STANDARDINSYN,
    arTestkund: lage.slug === "testkund" || lage.slug.startsWith("testkund-"),
    initialScope,
    granskare: { arendeId: lage.arendeId, giltigTill: lage.giltigTill }
  };
}
