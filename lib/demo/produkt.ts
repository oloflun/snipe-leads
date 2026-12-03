/**
 * Demon för en produkt: bara Leads, bara Support eller båda (Antons beslut
 * 2026-12-03, docs/BESLUT.md, svar 4: "CRM:ets totala översikt, testkund får
 * egen/separat vy utifrån vald produkt").
 *
 * ## Valet står i adressen, och bara valet
 *
 * Marknadssidan och demolänkar länkar till `/demo?produkt=leads`,
 * `/demo?produkt=support` eller `/demo?produkt=duo`. Sidan leder vidare till
 * en väg där valet är ett led i adressen (`/demo/bara-leads`,
 * `/demo/bara-support`, eller `/demo` för båda), och det ledet blir demons rot.
 * Så följer valet med i varje länk i menyn och vyerna, som alla bygger på
 * roten, utan att någon vy behöver känna till det.
 *
 * Ur adressen läses ALDRIG något annat än produkterna. Admin, kundbesök,
 * läsroll, demovy och tillägg finns inte i den publika demon
 * (`PUBLIK_DEMOLAGE`), vad adressen än säger.
 *
 * Ren logik utan React, så att `node --test` kan pröva den.
 */
import type { DashboardState } from "../data/dashboard.ts";
import { DEMO_BAS, PUBLIK_DEMOLAGE } from "../crm/forhandsvisning.ts";

export type Demoprodukt = "leads" | "support";

/** Ledet i adressen och produkterna det ger. Båda produkterna har inget led: det är `/demo`. */
export const PRODUKTLED: Readonly<Record<string, readonly Demoprodukt[]>> = {
  "bara-leads": ["leads"],
  "bara-support": ["support"]
};

/** Båda produkterna, som `PUBLIK_DEMOLAGE`. */
export const BADA: readonly Demoprodukt[] = ["leads", "support"];

/**
 * `?produkt=` till ledet: `leads` och `support` ger sitt led, `duo` (eller
 * `bada`, `alla`) ger `""` (båda, roten `/demo`). Allt annat ger `null`: inget
 * val, adressen lämnas som den är.
 */
export function ledForProdukt(varde: string | null | undefined): string | null {
  const v = (varde ?? "").trim().toLowerCase();
  if (v === "leads" || v === "iris") return "bara-leads";
  if (v === "support" || v === "kundtjanst") return "bara-support";
  if (v === "duo" || v === "bada" || v === "alla") return "";
  return null;
}

/** Demons rot för ledet. */
export function demobas(led: string | null | undefined): string {
  return led ? `${DEMO_BAS}/${led}` : DEMO_BAS;
}

/** Delar demons väg i produktledet (om det finns) och vyns väg. */
export function delaDemovag(slug: readonly string[]): { led: string | null; produkter: readonly Demoprodukt[]; vag: string[] } {
  const [forsta, ...resten] = slug;
  if (forsta && PRODUKTLED[forsta]) return { led: forsta, produkter: PRODUKTLED[forsta], vag: resten };
  return { led: null, produkter: BADA, vag: [...slug] };
}

/** Den som tittar i demon, med produkterna ur adressen. Allt annat är `PUBLIK_DEMOLAGE`. */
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

/** Produkten en vy hör till, eller null när den hör till båda (översikten, CRM:et, Att göra, Lärande). */
export function vynsProdukt(vy: string): Demoprodukt | null {
  if (vy === "iris" || vy.startsWith("iris/") || vy === "installningar/iris" || vy.startsWith("installningar/iris/")) return "leads";
  if (vy === "kundtjanst" || vy.startsWith("kundtjanst/") || vy === "installningar/kundtjanst" || vy.startsWith("installningar/kundtjanst/")) return "support";
  return null;
}

/** Finns vyn i demon för de valda produkterna? En vy för den andra produkten finns inte (404). */
export function vynFinnsFor(vy: string, produkter: readonly Demoprodukt[]): boolean {
  const produkt = vynsProdukt(vy);
  return produkt == null || produkter.includes(produkt);
}

/**
 * Vart `?produkt=` leder: samma vy under produktens rot, med besökstoken kvar.
 * `null` när adressen inte bär något giltigt val (då lämnas den som den är).
 */
export function adressForProdukt(varde: string | null | undefined, vag: readonly string[], besok?: string | null): string | null {
  const led = ledForProdukt(varde);
  if (led == null) return null;
  const mal = `${demobas(led)}${vag.length ? `/${vag.map(encodeURIComponent).join("/")}` : ""}`;
  return besok ? `${mal}?besok=${encodeURIComponent(besok)}` : mal;
}
