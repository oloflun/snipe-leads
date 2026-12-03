/**
 * Det som pågår just nu, för kunden (Antons beställning 2026-12-03, docs/BESLUT.md):
 * logiken bakom rutan i sidofältet och widgeten på översikterna, utan gränssnitt.
 * Inga `@/`-importer, så att rotens testkörare kan läsa filen (pagar.test.ts).
 *
 * Tre källor, i den här ordningen när flera pågår:
 * 1. ett överlämnat supportsamtal där kunden väntar på en människa,
 * 2. en Iris-körning som arbetar,
 * 3. synken.
 *
 * Något som just blev klart står kvar en stund (`KLART_FONSTER_MS`) med sitt utfall,
 * så att det inte bara försvinner. Ingen affärsregel räknas här: vad som pågår och
 * när det är klart avgör backenden, och vyerna sätter ord på det.
 */

export type Pagarslag = "samtal" | "korning" | "synk";

/** `pagar`: arbetar nu. `klart`: blev klart. `fel`: slutade utan att bli klart. */
export type Pagarlage = "pagar" | "klart" | "fel";

/** Hur långt det kommit. Null: förloppet går inte att mäta (köad, avslutar, ett samtal). */
export type Forlopp = { klara: number; totalt: number } | null;

export type Pagande = {
  /** Unikt över källorna: `<slag>:<källans id>`. */
  id: string;
  slag: Pagarslag;
  lage: Pagarlage;
  /** När det började (pågår) eller blev klart (klart, fel), i millisekunder. */
  tid: number | null;
  forlopp: Forlopp;
};

/** Den som kommer först när flera pågår. */
export const PRIORITET: Record<Pagarslag, number> = { samtal: 0, korning: 1, synk: 2 };

/** Så länge ett utfall står kvar efter att något blivit klart. */
export const KLART_FONSTER_MS = 15 * 60_000;

/** Pågår det, eller blev det klart nyss? */
export function farsk(p: Pagande, nu: number): boolean {
  if (p.lage === "pagar") return true;
  return p.tid != null && nu - p.tid >= -60_000 && nu - p.tid <= KLART_FONSTER_MS;
}

/**
 * Ordningen: det som pågår först, efter prioritet och sedan det senast startade;
 * därefter det som just blev klart, senast först. `aktuell` är det rutan visar,
 * `ovriga` det som står bakom "+N". Det som blev klart för länge sedan räknas inte.
 */
export function ordna<T extends Pagande>(poster: readonly T[], nu: number): { aktuell: T | null; ovriga: T[]; pagar: number } {
  const farska = poster.filter((p) => farsk(p, nu));
  const pagande = farska
    .filter((p) => p.lage === "pagar")
    .sort((a, b) => PRIORITET[a.slag] - PRIORITET[b.slag] || (b.tid ?? 0) - (a.tid ?? 0));
  const klara = farska.filter((p) => p.lage !== "pagar").sort((a, b) => (b.tid ?? 0) - (a.tid ?? 0));
  const alla = [...pagande, ...klara];
  return { aktuell: alla[0] ?? null, ovriga: alla.slice(1), pagar: pagande.length };
}

/** Det senaste som blev klart, hur länge sedan det än var: tomläget säger vad som hände senast. */
export function senast<T extends Pagande>(poster: readonly T[]): T | null {
  let basta: T | null = null;
  for (const p of poster) {
    if (p.lage === "pagar" || p.tid == null) continue;
    if (!basta || (basta.tid ?? 0) < p.tid) basta = p;
  }
  return basta;
}

/** Andelen klart, 0 till 1, eller null när förloppet inte går att mäta. */
export function andel(f: Forlopp): number | null {
  if (!f || !(f.totalt > 0)) return null;
  return Math.max(0, Math.min(1, f.klara / f.totalt));
}

/** Andelen i hela procent, eller null. */
export function procent(f: Forlopp): number | null {
  const a = andel(f);
  return a == null ? null : Math.round(a * 100);
}

// ---------------------------------------------------------------------------
// Stängd ruta: valet minns per webbläsare tills något nytt börjar pågå
// ---------------------------------------------------------------------------

/** Nyckeln i webbläsarens lagring: id:na på det som pågick när rutan stängdes. */
export const STANGD_NYCKEL = "snajp.crm.pagar-stangd";

/** Läser det sparade valet. Null: rutan är inte stängd (eller lagringen gick inte att läsa). */
export function lasStangd(varde: string | null): string[] | null {
  if (varde == null) return null;
  try {
    const v: unknown = JSON.parse(varde);
    return Array.isArray(v) && v.every((x) => typeof x === "string") ? v : null;
  } catch {
    return null;
  }
}

/** Det som sparas när rutan stängs: id:na på allt som pågår just då. */
export function stangda(poster: readonly Pagande[]): string[] {
  return poster.filter((p) => p.lage === "pagar").map((p) => p.id);
}

/**
 * Är rutan stängd? Ja om den stängts och inget har börjat pågå sedan dess. En
 * ny körning eller ett nytt samtal (ett id som inte fanns när rutan stängdes)
 * öppnar den igen.
 */
export function arStangd(sparat: readonly string[] | null, poster: readonly Pagande[]): boolean {
  if (sparat == null) return false;
  return poster.filter((p) => p.lage === "pagar").every((p) => sparat.includes(p.id));
}

// ---------------------------------------------------------------------------
// Samtal som slutade vänta: utfallet står kvar en stund
// ---------------------------------------------------------------------------

/** Ett samtal som inte längre är överlämnat: id och när det märktes. Inga namn sparas. */
export type Avslutat = { id: string; tid: number };

/** Nyckeln i flikens lagring (sessionStorage), så att utfallet står kvar efter en omladdning. */
export const AVSLUTADE_NYCKEL = "snajp.crm.pagar-samtal";

/**
 * De samtal som väntade förra gången listan lästes men inte gör det nu läggs
 * till, de som blivit för gamla eller börjat vänta igen tas bort.
 */
export function avslutade(forr: readonly string[], nu: readonly string[], minne: readonly Avslutat[], tid: number): Avslutat[] {
  const vantar = new Set(nu);
  const behallna = minne.filter((m) => !vantar.has(m.id) && tid - m.tid <= KLART_FONSTER_MS);
  const kanda = new Set(behallna.map((m) => m.id));
  for (const id of forr) {
    if (!vantar.has(id) && !kanda.has(id)) behallna.push({ id, tid });
  }
  return behallna;
}

/** Läser minnet ur lagringen; ogiltigt innehåll ger ett tomt minne. */
export function lasAvslutade(varde: string | null): Avslutat[] {
  if (!varde) return [];
  try {
    const v: unknown = JSON.parse(varde);
    if (!Array.isArray(v)) return [];
    return v.filter((x): x is Avslutat => Boolean(x) && typeof x.id === "string" && typeof x.tid === "number");
  } catch {
    return [];
  }
}

// ---------------------------------------------------------------------------
// Ryms rutan under menyn?
// ---------------------------------------------------------------------------

/** Luften mellan menyn och rutan (pagar.css: `.crm-pagar-plats`) och navigeringens egen marginal. */
export const RUTANS_LUFT = 20;

/**
 * Ryms hela rutan under menyn utan att menyn måste rulla? Annars står rutan som en
 * rad i sidofältets fot, som går att öppna, och menyn rullar i sitt eget utrymme.
 * Alla mått i pixlar: menyns höjd, rutans höjd och navigeringens synliga höjd.
 */
export function rymsRutan(meny: number, ruta: number, yta: number): boolean {
  if (!(yta > 0)) return true;
  return meny + ruta + RUTANS_LUFT <= yta;
}
