/**
 * Vem som äger sidans scroll (Sebbe 2026-12-14: samma mjuka scroll överallt).
 *
 * - "fonster": Snajps publika sidor. Fönstret scrollar och Lenis mjukar det.
 * - "behallare": produkten, demon och onboardingen. Innehållet rullar inuti sidan,
 *   och lib/hjulscroll.ts mjukar det. Lenis får inte ta hjulet här: den försökte
 *   rulla fönstret, som står still, och hjulet var dött i hela arbetsytan för den
 *   som kom in via startsidan.
 * - "egen": chattarna som bäddas in hos kunder eller öppnas av deras besökare.
 *   Webbläsarens scroll gäller.
 */
export type Scrollagare = "fonster" | "behallare" | "egen";

const BEHALLARE = ["/dashboard", "/admin", "/gamla", "/demo", "/onboarding", "/forhandsvisning", "/design-drafts"];
const EGEN = ["/embed", "/chat"];

export function scrollagare(sokvag: string | null): Scrollagare {
  const under = (rot: string) => sokvag === rot || !!sokvag?.startsWith(`${rot}/`);
  if (!sokvag || EGEN.some(under)) return "egen";
  return BEHALLARE.some(under) ? "behallare" : "fonster";
}
