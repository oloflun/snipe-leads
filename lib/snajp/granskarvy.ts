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
 *     formen, och en läsning den annars släppt prövas mot backenden (`granskarSessionsminne`,
 *     ett anrop med kort minne); en kaka backenden inte känner ger samma svar som ingen kaka.
 *     Layouten prövar sessionen igen vid varje sida.
 *  3. Arbetsytan (`granskarensArbetsytaUr`, `granskarensRapportorUr`, `granskarTillstand`):
 *     kundens namn, produkter och tillägg och rapportörens roll och insyn ur backendens
 *     svar på `GET /api/granskare/session`, som layouten frågar vid varje sida (`lib/vy.ts:
 *     granskarensArbetsyta`). Granskaren ser det rapportören ser; skrivskyddet sitter i
 *     proxyn, webbens API-proxy, backenden och lagret och hänger inte på rollen.
 *
 * Modulen är ren (inga Next-anrop), så att `lib/snajp/granskarvy.test.ts` prövar den med
 * `node --test`.
 */
import { arAdminnyckel } from "../crm/adress.ts";
import { NAVDATA, SEKTIONSALIAS, SEKTIONSDATA, type Navdata, type Sektionsdata } from "../crm/vyregister.ts";
import { isAddonKey, type AddonKey } from "../addons.ts";
import { arVilande, isProductKey, type ProductKey, type Scope } from "../routes.ts";
import type { DashboardState } from "../data/dashboard.ts";
import { ROLLER, type Roll } from "../auth/roller.ts";
import { arSessionsnyckel, granskarNekar, granskarlageUr, type GranskarNej, type Granskarlage } from "./granskare.ts";
import { INGEN_INSYN, type Insyn, type Omfang } from "./omfangsrubriker.ts";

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

/**
 * Vyerna som har en detaljsida, `<vy>/<id>` (`app/(app)/dashboard/<vy>/[id]/page.tsx`).
 * Bara de får ett led till; `lib/snajp/granskarvy.test.ts` prövar listan mot disken.
 */
export const DETALJSIDOR: readonly string[] = ["bolag", "leads/korningar", "leads/listor", "leads/produkter"];

function kundvy(nyckel: string): boolean {
  const post = NAVDATA.find((p) => p.nyckel === nyckel);
  return post !== undefined && post.byggd && !arAdminvy(post);
}

/**
 * Vägen slås upp exakt mot vyerna (K2): en vy ur registret, eller en detaljsida med ett id.
 * Aldrig som prefix, så att `bolag/admin/kunder` inte räknas som Bolag.
 */
function vyTillaten(nyckel: string): boolean {
  if (kundvy(nyckel)) return true;
  const snitt = nyckel.lastIndexOf("/");
  if (snitt < 0) return false;
  const vy = nyckel.slice(0, snitt);
  return DETALJSIDOR.includes(vy) && kundvy(vy);
}

/** Inställningarnas sektion slås upp exakt, med aliasen, aldrig som prefix. */
function sektionTillaten(rest: string): boolean {
  if (rest === "") return true;
  const nyckel = Object.prototype.hasOwnProperty.call(SEKTIONSALIAS, rest) ? SEKTIONSALIAS[rest].nyckel : rest;
  const sektion = SEKTIONSDATA.find((s) => s.nyckel === nyckel);
  return sektion !== undefined && sektion.byggd && !arAdminsektion(sektion);
}

/** `/dashboard` och dess undersidor, med segment av bokstäver, siffror, `_` och `-`. */
const APPVAG = /^\/dashboard((?:\/[A-Za-z0-9_-]+)*)\/?$/;

/**
 * Får granskarens session rita sidan på `pathname`? Bara kundens vyer och sektioner ur
 * registret, exakt, och detaljsidorna (`/dashboard/bolag/<id>`). Allt annat är nej: adminytan,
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
 *   inloggning, utan en kaka i sessionens form och med nödbromsen.
 * - `"slapp"`: en läsning av en av kundens sidor. Proxyn prövar då kakan mot backenden
 *   (`granskarSessionsminne`) innan den släpper igenom, och layouten prövar sessionen igen.
 * - ett svar: varje skrivning, serveråtgärder med, nekas med 403 `granskare_las`
 *   (en adminväg 404), som i webbens API-proxy och i backenden. En läsning av en sida
 *   granskaren inte får öppna svarar 404 `finns_inte`.
 *
 * Beslutet tar ingen roll: skrivskyddet gäller lika för varje rapportör, ägaren med.
 */
export function granskarProxybeslut(fall: GranskarProxyfall): "slapp" | GranskarNej | null {
  if (!fall.pa || fall.inloggad || !arSessionsnyckel(fall.kaka)) return null;
  const metod = String(fall.metod || "GET").toUpperCase();
  if (!SIDLASNING.has(metod)) {
    // OPTIONS läser i API:t men är ingen sidläsning: den nekas här som en skrivning.
    return granskarNekar(metod === "OPTIONS" ? "POST" : metod, fall.pathname);
  }
  if (fall.broms) return null;
  // En sida granskaren inte får öppna (adminytan, Plattform, allt utanför kundens vyer)
  // svarar 404 i stället för inloggningens omdirigering: ingen inloggningssida i bilderna.
  return granskarenFarOppna(fall.pathname) ? "slapp" : granskarensSidaFinnsInte();
}

/**
 * Backendens besked om en sessionsnyckel (`GET /api/granskare/session`): gäller till en tid,
 * eller gäller inte. `saker` säger att backenden svarade nej (401, 403 eller 404); ett nätfel
 * eller ett annat svar är inget säkert nej och minns inte.
 */
export type Sessionsprov = { galler: true; giltigTill: number } | { galler: false; saker: boolean };

/** Beskedet ur backendens status och kropp. Kroppen läses som lib/vy.ts läser den, strikt. */
export function sessionsprovUr(status: number, kropp: unknown, nu: number = Date.now()): Sessionsprov {
  if (status === 200) {
    const lage = granskarlageUr(kropp, nu);
    return lage ? { galler: true, giltigTill: Date.parse(lage.giltigTill) } : { galler: false, saker: true };
  }
  return { galler: false, saker: status === 401 || status === 403 || status === 404 };
}

/** Hur länge proxyn minns ett besked: en sidladdning ger då ett anrop till backenden. */
export const SESSIONSMINNE_MS = 10_000;

/**
 * Proxyns prövning av kakan mot backenden (K2): en kaka i sessionens form som backenden inte
 * känner är ingen session. Ett anrop per nyckel och `ttlMs`: samtidiga frågor delar samma
 * anrop, och beskedet minns kort, aldrig efter sessionens slut. Nycklat på nyckelns sha256,
 * så att nyckeln själv aldrig ligger i minnet som nyckel. Ett fel i prövningen är ett nej.
 */
export function granskarSessionsminne(
  prova: (nyckel: string) => Promise<Sessionsprov>,
  { ttlMs = SESSIONSMINNE_MS, nu = Date.now, tak = 1000 }: { ttlMs?: number; nu?: () => number; tak?: number } = {}
): (nyckel: string | null | undefined) => Promise<boolean> {
  const minne = new Map<string, { galler: boolean; till: number }>();
  const pagar = new Map<string, Promise<boolean>>();
  return async (nyckel) => {
    if (!arSessionsnyckel(nyckel)) return false;
    const id = await summa(nyckel);
    const traff = minne.get(id);
    if (traff && traff.till > nu()) return traff.galler;
    const igang = pagar.get(id);
    if (igang) return igang;
    const fraga = (async () => {
      let prov: Sessionsprov;
      try {
        prov = await prova(nyckel);
      } catch {
        prov = { galler: false, saker: false };
      }
      const efter = nu();
      if (minne.size >= tak) minne.clear();
      if (prov.galler && prov.giltigTill > efter) {
        minne.set(id, { galler: true, till: Math.min(efter + ttlMs, prov.giltigTill) });
        return true;
      }
      if (!prov.galler && prov.saker) minne.set(id, { galler: false, till: efter + ttlMs });
      else minne.delete(id);
      return false;
    })().finally(() => pagar.delete(id));
    pagar.set(id, fraga);
    return fraga;
  };
}

async function summa(nyckel: string): Promise<string> {
  const bytes = new Uint8Array(await globalThis.crypto.subtle.digest("SHA-256", new TextEncoder().encode(nyckel)));
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

/** Svaret på en sida granskaren inte får öppna: 404, som adminproxyn för den som inte är admin. */
export function granskarensSidaFinnsInte(): GranskarNej {
  return {
    status: 404,
    kropp: { detail: { code: "finns_inte", message: "Not found.", meddelande: "Finns inte." } }
  };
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
 * Rapportörens roll och insyn ur backendens svar (`rapportor` i `GET /api/granskare/session`),
 * som backenden läst ur ärendet och registret (`snajp-support/app/granskare/session.py:
 * rapportoren`). Null när rollen saknas eller är okänd: då finns ingen session att rita.
 * Ägaren och adminen har ingen insyn (de ser allt, som i `lib/data/dashboard.ts`), och en
 * säljare eller läsare utan läsbar insyn ser ingenting (`INGEN_INSYN`), aldrig allt.
 */
export function granskarensRapportorUr(svar: unknown): Omfang | null {
  if (!svar || typeof svar !== "object") return null;
  const r = (svar as Record<string, unknown>).rapportor;
  if (!r || typeof r !== "object") return null;
  const { roll, insyn } = r as Record<string, unknown>;
  if (typeof roll !== "string" || !(ROLLER as readonly string[]).includes(roll)) return null;
  const tabellroll = roll as Roll;
  if (tabellroll === "agare" || tabellroll === "admin") return { roll: tabellroll, insyn: null };
  return { roll: tabellroll, insyn: insynUrSvar(insyn) };
}

function insynUrSvar(insyn: unknown): Insyn {
  if (!insyn || typeof insyn !== "object") return INGEN_INSYN;
  const { produkter, tilldelade, kor_iris } = insyn as Record<string, unknown>;
  if (produkter === null) return { produkter: null, tilldelade: tilldelade === true, korIris: kor_iris === true };
  if (!Array.isArray(produkter) || produkter.some((p) => typeof p !== "string")) return INGEN_INSYN;
  return { produkter: produkter as string[], tilldelade: tilldelade === true, korIris: kor_iris === true };
}

/**
 * Tillståndet layouten ger granskarens session: kundens arbetsyta som rapportören ser den,
 * med rapportörens roll och insyn (resten av K2). Samma knappar och samma rader som hos
 * rapportören, och läsbehörighetens remsa bara när rapportören själv är läsare.
 *
 * Skrivskyddet hänger inte på rollen: proxyn nekar allt utom GET och HEAD, serveråtgärderna
 * ser aldrig granskaren (`lib/vy.ts`), webbens API-proxy och backenden nekar varje skrivning
 * och lagret vägrar skriva. `signedIn` är falskt, så att hjälpen, notiserna och testläget
 * inte ritas, och `isPlatformAdmin` alltid falskt, också när rapportören är plattformsadmin.
 * Det vyn därmed saknar står i `snajp-support/app/granskare/vyn.py`.
 */
export function granskarTillstand(
  lage: Granskarlage,
  arbetsyta: GranskarArbetsyta,
  rapportor: Omfang,
  initialScope: Scope
): DashboardState {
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
    arLasare: rapportor.roll === "lasare",
    arAgare: rapportor.roll === "agare",
    roll: rapportor.roll,
    insyn: rapportor.roll === "saljare" || rapportor.roll === "lasare" ? (rapportor.insyn ?? INGEN_INSYN) : null,
    arTestkund: lage.slug === "testkund" || lage.slug.startsWith("testkund-"),
    initialScope,
    granskare: { arendeId: lage.arendeId, giltigTill: lage.giltigTill }
  };
}
