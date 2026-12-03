/**
 * Adresserna i Snajp CRM (steg 7, docs/crm/bestallningar/steg-7-adresser.md).
 *
 * Det nya gränssnittet tog över `/dashboard` och `/admin` 2026-12-03 (Antons
 * beställning: "utan separat /crm prefix"). Varje vy har en nyckel i
 * navigeringsregistret (lib/crm/navigering.ts): `bolag`, `leads/alla`,
 * `support/arenden`, `admin/kunder`. Den här modulen gör nyckeln till en adress
 * och tillbaka, så att ingen vy behöver veta var den står.
 *
 * - Appens bas är `/dashboard`. Där står varje nyckel som börjar med `admin`
 *   direkt under roten (`/admin/kunder`), och allt annat under `/dashboard`
 *   (`/dashboard/leads/alla`).
 * - Under varje annan bas (förhandsvisningen `/forhandsvisning/crm`, demon `/demo`)
 *   står allt under basen, som förut: `/forhandsvisning/crm/admin/kunder`.
 *
 * Ren logik utan beroenden, så att `node --test` kan läsa den (lib/crm/adress.test.ts).
 * lib/crm/navigering.ts exporterar samma funktioner.
 */

/** Appens bas: kundens vyer står under den. */
export const APPENS_BAS = "/dashboard";

/** Adminytans rot i appen. Nycklarna `admin` och `admin/<x>` står här, inte under `/dashboard`. */
export const ADMINROT = "/admin";

/** Startsidan efter inloggning, onboarding och en 404 (`/dashboard` leder också hit). */
export const STARTSIDA = "/dashboard/oversikt";

/** Plattformsadminens startsida: Admin-översikten. */
export const ADMINSTART = "/admin";

/** Hör nyckeln till adminytan: `admin` eller `admin/...` (också med en frågedel, `admin?felrapport=1`). */
export function arAdminnyckel(nyckel: string): boolean {
  return /^admin(?=$|[/?#])/.test(nyckel);
}

/**
 * Adressen till en nyckel under basen. Nyckeln får bära en frågedel
 * (`leads/alla?lead=1`). Utan nyckel: basens egen adress.
 *
 * `adress("/dashboard", "bolag")` blir `/dashboard/bolag`,
 * `adress("/dashboard", "admin/kunder")` blir `/admin/kunder`,
 * `adress("/forhandsvisning/crm", "admin/kunder")` blir `/forhandsvisning/crm/admin/kunder`.
 */
export function adress(bas: string, nyckel = ""): string {
  const ren = nyckel.replace(/^\/+/, "");
  if (bas === APPENS_BAS && arAdminnyckel(ren)) return `/${ren}`;
  if (!ren) return bas;
  return /^[?#]/.test(ren) ? `${bas}${ren}` : `${bas}/${ren}`;
}

/**
 * Omvändningen: nyckeln en adress i webbläsaren står för, utan frågedel och utan
 * snedstreck i ändarna. `/dashboard/leads/alla` blir `leads/alla`, `/admin/kunder`
 * blir `admin/kunder` (bara under appens bas). En adress utanför basen ger `""`.
 */
export function nyckelUr(vag: string, bas: string): string {
  const sokvag = vag.split(/[?#]/)[0];
  if (bas === APPENS_BAS && (sokvag === ADMINROT || sokvag.startsWith(`${ADMINROT}/`))) {
    return sokvag.slice(1).replace(/\/+$/g, "");
  }
  if (sokvag !== bas && !sokvag.startsWith(`${bas}/`)) return "";
  return sokvag.slice(bas.length).replace(/^\/+|\/+$/g, "");
}

/**
 * Nycklarna före steg 7 mot de nya (`iris` blev `leads`, `iris/leads` blev
 * `leads/alla`, `kundtjanst` blev `support`). Läses av omdirigeringen från de gamla CRM-adresserna
 * (lib/crm/omdirigering.ts) och av förhandsvisningen och demon, så att en sparad
 * länk med den gamla nyckeln når fram. Ny nyckel för en gammal, eller samma nyckel.
 */
export function nyNyckel(gammal: string): string {
  const ren = gammal.replace(/^\/+|\/+$/g, "");
  if (ren === "iris/leads" || ren.startsWith("iris/leads/")) return `leads/alla${ren.slice("iris/leads".length)}`;
  if (ren === "iris" || ren.startsWith("iris/")) return `leads${ren.slice("iris".length)}`;
  if (ren === "kundtjanst" || ren.startsWith("kundtjanst/")) return `support${ren.slice("kundtjanst".length)}`;
  return ren;
}
