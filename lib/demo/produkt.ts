/**
 * Den publika demon har alltid båda produkterna (Antons beslut 2026-12-03, steg 7 D,
 * docs/crm/bestallningar/steg-7-demo-och-flikar.md § 1): "den öppna /demo med exempeldata ska
 * dock vara öppen med båda agenterna, de separerade vyerna ska endast vara för
 * kunder/testkunder med VALD produkt."
 *
 * ## Det som togs bort, och vart gamla länkar leder
 *
 * Mellan steg 5.22 och steg 7 D fanns produktens demo som ett led i adressen
 * (`/demo/bara-leads`, `/demo/bara-support`) och valet `/demo?produkt=leads|support|duo`.
 * Båda är borta. En sådan länk leder till samma vy i `/demo` (`gammalProduktadress`),
 * eller till `/demo` när vyn inte finns, med besökstoken kvar. Ledet och parametern
 * läses bara för att tas bort: de väljer ingenting längre.
 *
 * Ur adressen läses ALDRIG något läge. Admin, kundbesök, läsroll, demovy, tillägg och
 * produkter finns inte i den publika demon (`PUBLIK_DEMOLAGE`), vad adressen än säger.
 *
 * `demolage` står kvar för förhandsvisningens komponent (app/forhandsvisning/crm/Forhandsvisning.tsx),
 * som fortfarande kan ge en delmängd av produkterna. Demosidan ger den aldrig någon.
 *
 * Ren logik utan React, så att `node --test` kan pröva den.
 */
import type { DashboardState } from "../data/dashboard.ts";
import { DEMO_BAS, PUBLIK_DEMOLAGE } from "../crm/forhandsvisning.ts";

export type Demoprodukt = "leads" | "support";

/** Båda produkterna, som `PUBLIK_DEMOLAGE`. */
export const BADA: readonly Demoprodukt[] = ["leads", "support"];

/** Leden som fanns till och med 2026-12-03. De leder vidare till samma vy utan ledet. */
export const GAMLA_PRODUKTLED: readonly string[] = ["bara-leads", "bara-support"];

/** Ett läge med bara de givna produkterna. Allt annat är `PUBLIK_DEMOLAGE`. */
export function demolage(produkter: readonly Demoprodukt[]): DashboardState {
  const bada = BADA.every((p) => produkter.includes(p));
  if (bada) return PUBLIK_DEMOLAGE;
  const egna = BADA.filter((p) => produkter.includes(p));
  return {
    ...PUBLIK_DEMOLAGE,
    products: egna,
    // Tillägget Leadslistor hör till Leads.
    addons: egna.includes("leads") ? PUBLIK_DEMOLAGE.addons : []
  };
}

/** Demons väg utan ett gammalt produktled först, och om ledet fanns. */
export function utanProduktled(slug: readonly string[]): { vag: string[]; hadeLed: boolean } {
  const [forsta, ...resten] = slug;
  if (forsta && GAMLA_PRODUKTLED.includes(forsta)) return { vag: resten, hadeLed: true };
  return { vag: [...slug], hadeLed: false };
}

/** Adressen till en väg i demon. */
export function demoadress(vag: readonly string[]): string {
  return vag.length ? `${DEMO_BAS}/${vag.map(encodeURIComponent).join("/")}` : DEMO_BAS;
}

/**
 * Vart en gammal produktlänk leder: samma vy i `/demo` om den finns, annars `/demo`.
 * `null` när adressen inte är en gammal produktlänk (inget led och ingen `?produkt=`).
 * `finns` är sidans egen fråga om vyn (`kandVy`), så att regeln står på ett ställe.
 */
export function gammalProduktadress(
  slug: readonly string[],
  produktparam: string | null | undefined,
  finns: (vag: readonly string[]) => boolean
): string | null {
  const { vag, hadeLed } = utanProduktled(slug);
  if (!hadeLed && produktparam == null) return null;
  return finns(vag) ? demoadress(vag) : DEMO_BAS;
}
