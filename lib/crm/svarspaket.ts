/**
 * Svarspaketet i förhandsvisningen (planen för den autonoma supportagenten, uppgift 3.4).
 *
 * Granskaren spelar in svaren kundens sida fick, och `snajp-support/app/granskare/svarspaket.py`
 * gör om dem till ett paket med samma form, samma lägen och påhittade värden. Förhandsvisningen
 * laddar paketet och besvarar appens läsningar ur det, så att sidan visar samma lägen som
 * inspelningen i stället för förhandsvisningens egna påhittade svar. Det är förhandsvisningens
 * egna svar som kan dölja felet: ett svar backenden aldrig ger för kundens upplägg.
 *
 * Här står den rena logiken, så att `node --test` kan pröva den: paketets form, valet av svar
 * för ett anrop, svaret självt och var paketet hämtas. Läsaren som byter `fetch` står i
 * `app/forhandsvisning/crm/svar/svarspaket.ts`.
 *
 * Paketet väljs i adressen, bara i förhandsvisningen och aldrig i den publika demon:
 * `?svarspaket=exempel` (och `exempel-tom`, `exempel-fel`) är inbyggda exempel, och
 * `?svarspaket=/sokvag/till/paket.json` hämtar en fil på samma ursprung.
 */
import { arPahittadYta, arPublikDemo } from "./forhandsvisning.ts";

export const SVARSPAKET_VERSION = 1;
/** Fångsten lämnar högst 300 svar. */
export const SVARSPAKET_TAK_SVAR = 300;
/** Koden förhandsvisningen svarar med när ett valt paket inte gick att ladda. */
export const SVARSPAKET_SAKNAS = "svarspaket_saknas";
/** De inbyggda exemplen (svar/svarspaket-exempel.ts). */
export const SVARSPAKET_EXEMPEL = ["exempel", "exempel-tom", "exempel-fel"] as const;
export type Svarspaketsexempel = (typeof SVARSPAKET_EXEMPEL)[number];

export type Svarsvy = "bred" | "telefon";

export type Svarspost = {
  vy?: Svarsvy;
  metod: string;
  /** Väg och frågeled på samma ursprung, aldrig en värd. */
  url: string;
  typ?: string;
  status: number;
  innehallstyp?: string;
  /** JSON som text, som fångsten lämnar den. */
  kropp?: string;
  kropp_utelamnad?: string;
  fel?: string;
};

export type Svarspaket = {
  version: typeof SVARSPAKET_VERSION;
  adress: string;
  status: Partial<Record<Svarsvy, number>>;
  svar: Svarspost[];
};

export type Svarspaketskalla = { slag: "exempel"; namn: Svarspaketsexempel } | { slag: "fil"; vag: string } | { slag: "ogiltig" };

const arObjekt = (x: unknown): x is Record<string, unknown> => typeof x === "object" && x !== null && !Array.isArray(x);
const relativ = (x: unknown): x is string => typeof x === "string" && x.startsWith("/") && !x.startsWith("//") && !x.includes("\\");

/** Paketet, eller null när formen inte stämmer. Ett paket med en värd i en adress läses aldrig. */
export function lasSvarspaket(data: unknown): Svarspaket | null {
  if (!arObjekt(data) || data.version !== SVARSPAKET_VERSION || !relativ(data.adress) || !Array.isArray(data.svar)) return null;
  if (data.svar.length > SVARSPAKET_TAK_SVAR) return null;
  const status: Partial<Record<Svarsvy, number>> = {};
  if (arObjekt(data.status)) {
    for (const vy of ["bred", "telefon"] as const) {
      const v = data.status[vy];
      if (Number.isInteger(v)) status[vy] = v as number;
    }
  }
  const svar: Svarspost[] = [];
  for (const p of data.svar) {
    if (!arObjekt(p) || typeof p.metod !== "string" || !relativ(p.url) || !Number.isInteger(p.status)) return null;
    for (const falt of ["typ", "innehallstyp", "kropp", "kropp_utelamnad", "fel"] as const) {
      if (p[falt] !== undefined && typeof p[falt] !== "string") return null;
    }
    if (p.vy !== undefined && p.vy !== "bred" && p.vy !== "telefon") return null;
    const post: Svarspost = { metod: p.metod, url: p.url, status: p.status as number };
    if (p.vy !== undefined) post.vy = p.vy;
    for (const falt of ["typ", "innehallstyp", "kropp", "kropp_utelamnad", "fel"] as const) {
      if (p[falt] !== undefined) post[falt] = p[falt] as string;
    }
    svar.push(post);
  }
  return { version: SVARSPAKET_VERSION, adress: data.adress, status, svar };
}

/**
 * Svaret för ett anrop: samma väg och metod (HEAD läses som GET), och varje kod paketet bär i
 * frågeleden samma i anropet. Ett tomt värde i paketet är ett värde som inte följde med och
 * jämförs inte. Bland flera väljs vyns eget svar före den andras, och ett oanvänt före ett
 * använt, så att anrop i följd får inspelningens svar i följd. Är alla använda får anropet det
 * sista igen. Bara läsningar besvaras, och bara på sidans eget ursprung.
 */
export function valjSvar(
  paket: Svarspaket,
  anrop: { metod: string; url: URL },
  vy: Svarsvy,
  anvanda: Set<number>,
  ursprung: string = anrop.url.origin
): { index: number; post: Svarspost } | null {
  const metod = anrop.metod.toUpperCase();
  if ((metod !== "GET" && metod !== "HEAD") || anrop.url.origin !== ursprung) return null;
  let basta = -1;
  let bastaPoang = -1;
  for (let index = 0; index < paket.svar.length; index++) {
    const post = paket.svar[index];
    if (post.metod.toUpperCase() !== "GET" && post.metod.toUpperCase() !== "HEAD") continue;
    const mal = new URL(post.url, anrop.url.origin);
    if (mal.pathname !== anrop.url.pathname) continue;
    let traffar = 0;
    let skiljer = false;
    for (const [nyckel, varde] of mal.searchParams) {
      if (varde === "") continue;
      if (anrop.url.searchParams.get(nyckel) !== varde) {
        skiljer = true;
        break;
      }
      traffar += 1;
    }
    if (skiljer) continue;
    // Fler träffade koder först, sedan vyn, sedan ett oanvänt svar. Bland lika använda vinner det senare.
    const poang = traffar * 8 + (post.vy === vy ? 4 : 0) + (anvanda.has(index) ? 0 : 2);
    if (poang > bastaPoang || (poang === bastaPoang && anvanda.has(index))) {
      basta = index;
      bastaPoang = poang;
    }
  }
  return basta < 0 ? null : { index: basta, post: paket.svar[basta] };
}

const UTAN_KROPP = new Set([204, 205, 304]);

/**
 * Svaret ur en post: inspelningens status och kropp. `natfel` när anropet föll i nätet, och
 * null när posten inte kan besvaras (en lyckad läsning vars kropp inte följde med, eller en
 * status webbläsaren inte kan bära), så att förhandsvisningen svarar som förut.
 */
export function svarFranPost(post: Svarspost): Response | "natfel" | null {
  if (post.status === 0 || post.fel) return "natfel";
  if (post.status < 200 || post.status > 599) return null;
  const rubriker = { "Content-Type": post.innehallstyp || "application/json" };
  if (UTAN_KROPP.has(post.status)) return new Response(null, { status: post.status });
  if (post.kropp !== undefined) return new Response(post.kropp, { status: post.status, headers: rubriker });
  if (post.status >= 400) return new Response(null, { status: post.status });
  return null;
}

/**
 * Läsarens svar på ett anrop: valet ur paketet (`valjSvar`) och svaret ur posten (`svarFranPost`).
 * Null när anropet går vidare till förhandsvisningens egna svar: en skrivning, en väg eller en kod
 * paketet inte har, eller en lyckad läsning vars kropp inte följde med.
 */
export function besvara(
  paket: Svarspaket,
  anrop: { metod: string; url: URL },
  vy: Svarsvy,
  anvanda: Set<number>,
  ursprung: string = anrop.url.origin
): { index: number; svar: Response | "natfel" } | null {
  const val = valjSvar(paket, anrop, vy, anvanda, ursprung);
  if (!val) return null;
  const svar = svarFranPost(val.post);
  return svar === null ? null : { index: val.index, svar };
}

/** Var paketet hämtas, ur sidans adress. Null utan parametern, utanför förhandsvisningen och i den publika demon. */
export function svarspaketetsKalla(pathname: string, search: string): Svarspaketskalla | null {
  if (arPublikDemo(pathname) || !arPahittadYta(pathname)) return null;
  const varde = new URLSearchParams(search).get("svarspaket");
  if (varde === null || varde === "") return null;
  const exempel = SVARSPAKET_EXEMPEL.find((e) => e === varde);
  if (exempel) return { slag: "exempel", namn: exempel };
  if (/^\/(?!\/)(?:[A-Za-z0-9_-]+\/)*[A-Za-z0-9_.-]+\.json$/.test(varde) && !varde.includes("..") && !varde.startsWith("/api/")) {
    return { slag: "fil", vag: varde };
  }
  return { slag: "ogiltig" };
}

/**
 * Svaret på varje anrop till appens API när ett valt paket inte gick att ladda: 503 med koden
 * `svarspaket_saknas`. Sidan visar då sitt felläge i stället för förhandsvisningens egna svar,
 * så att ingen tar dem för inspelningens.
 */
export function svarspaketSaknasSvar(url: URL): Response {
  const text = {
    sv: `Svarspaketet gick inte att ladda, så förhandsvisningen svarar inte på ${url.pathname}.`,
    en: `The response package could not be loaded, so the preview does not answer ${url.pathname}.`
  };
  return new Response(
    JSON.stringify({ kod: SVARSPAKET_SAKNAS, error: text.sv, detail: { code: SVARSPAKET_SAKNAS, meddelande: text.sv, message: text.en } }),
    { status: 503, headers: { "Content-Type": "application/json" } }
  );
}
