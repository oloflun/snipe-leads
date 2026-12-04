/**
 * Det som en vy sparar i webbläsaren åt arbetsytan: nyckeln och det senaste
 * beskedet (Lärande, Ärenden) som står kvar en kvart efter en omladdning.
 *
 * Nyckeln bär arbetsytans identitet OCH roten (`bas`): `/dashboard`, förhandsvisningen
 * och demon har samma påhittade arbetsyta (ingen identitet, samma namn), och ett
 * besked med en artikelrubrik ur förhandsvisningen får aldrig stå över en riktig
 * arbetsytas lista, inte heller vid ett kundbesök inom en kvart. Steg 5.4 gjorde
 * samma sak för provutfallen (`useProvnyckel`, som bygger sin nyckel här utan rot
 * och därför är oförändrad).
 *
 * Inga `@/`-importer, så att rotens testkörare kan läsa filen.
 */

/** Text på båda språken (samma form som `Localized` i lib/i18n.tsx). */
export type Text = { sv: string; en: string };

/** Det som skiljer två arbetsytor åt, i fallande ordning: sidans identitet, kundbesökets slug, namnet. */
export type Arbetsyta = { identitet?: string | null; slug?: string | null; namn?: string | null };

/**
 * `<prefix>:<arbetsyta>`, och med en rot `<prefix>:<arbetsyta>@<bas>`. Sidans
 * identitet (DashboardContext, en hash av användaren, vyn och arbetsytans slug)
 * går först; utan den (förhandsvisningen) kundbesökets slug och sist namnet.
 */
export function arbetsytenyckel(prefix: string, yta: Arbetsyta, bas?: string | null): string {
  const id = yta.identitet ?? yta.slug ?? yta.namn ?? "";
  return bas ? `${prefix}:${id}@${bas}` : `${prefix}:${id}`;
}

/** Hur länge ett sparat besked står kvar (samma regel i Lärande och Ärenden). */
export const BESKED_MS = 15 * 60_000;

/** Minsta delen av `Storage` som behövs, så att testerna kan ge en egen. */
export type Beskedslagring = Pick<Storage, "getItem" | "setItem" | "removeItem">;

/** Det sparade beskedet under `nyckel`, eller ingenting när det är äldre än en kvart eller trasigt. */
export function lasBesked<T extends object>(lagring: Beskedslagring | null, nyckel: string, nu = Date.now()): T | null {
  try {
    const r = JSON.parse(lagring?.getItem(nyckel) ?? "null") as (T & { tid?: unknown }) | null;
    if (!r || typeof r !== "object" || typeof r.tid !== "number" || nu - r.tid >= BESKED_MS) return null;
    const { tid: _tid, ...besked } = r;
    return besked as unknown as T;
  } catch {
    return null;
  }
}

/** Sparar beskedet under `nyckel` med tiden, eller tar bort det. Utan lagring står beskedet kvar tills sidan laddas om. */
export function sparaBesked<T extends object>(lagring: Beskedslagring | null, nyckel: string, besked: T | null, nu = Date.now()): void {
  try {
    if (besked) lagring?.setItem(nyckel, JSON.stringify({ ...besked, tid: nu }));
    else lagring?.removeItem(nyckel);
  } catch {
    // Full eller spärrad lagring: beskedet står kvar i minnet.
  }
}
