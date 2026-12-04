/**
 * Hjälprutans hämtning av kundens signerade tal (planen 2026-12-04, del K).
 *
 * Kuvertet hämtas på KUNDENS egen väg (`/api/snajp-support/lagesbild`, webbens
 * allmänna proxy under kundens nyckel), aldrig på hjälpens. Rutan skickar det
 * sedan med frågan, och hjälpens väg lämnar det vidare orört
 * (lib/snajp/hjalp.ts: renLagesbild). Backenden kastar det efter fem minuter,
 * så ett kuvert återanvänds bara i fyra.
 *
 * Hämtningen fäller aldrig frågan: ett fel, en tidsgräns eller ett tomt svar
 * ger null, och frågan går fram som förut, utan tal.
 */

export const LAGESBILD_VAG = "/api/snajp-support/lagesbild";
/** Ett hämtat kuvert används så här länge (backenden godtar det i fem minuter). */
export const LAGESBILD_GILTIG_MS = 4 * 60_000;
/** Frågan väntar högst så här länge på talen. */
export const LAGESBILD_VANTA_MS = 3_000;

type Sparat = { kuvert: Record<string, unknown> | null; hamtad: number };
let sparat: Sparat | null = null;

/** Glömmer det sparade kuvertet (tester, och när användaren byts). */
export function glomLagesbild(): void {
  sparat = null;
}

export async function hamtaLagesbild(nu: number = Date.now()): Promise<Record<string, unknown> | null> {
  if (sparat && nu - sparat.hamtad < LAGESBILD_GILTIG_MS) return sparat.kuvert;
  const avbryt = new AbortController();
  const timer = setTimeout(() => avbryt.abort(), LAGESBILD_VANTA_MS);
  try {
    const svar = await fetch(LAGESBILD_VAG, { cache: "no-store", signal: avbryt.signal });
    if (!svar.ok) return null;
    const kropp = (await svar.json().catch(() => null)) as { lagesbild?: unknown } | null;
    const kuvert = kropp?.lagesbild;
    const giltigt =
      kuvert && typeof kuvert === "object" && !Array.isArray(kuvert) ? (kuvert as Record<string, unknown>) : null;
    sparat = { kuvert: giltigt, hamtad: nu };
    return giltigt;
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
  }
}
