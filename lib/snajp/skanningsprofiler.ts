/**
 * Vad hämtningen av kundens webbplats ska ta ut, efter kundens paket (P7,
 * planen 2026-12-04).
 *
 * "support" är hämtningen som den var före P7: artikelutkast till
 * supportagentens kunskapsbas. "salj" är säljfakta i sex slag till Iris. En
 * kund med både Leads och Support får båda i samma hämtning, så att sajten
 * läses en gång. Backenden tar emot listan som `profiler` i
 * POST /api/kb/skanna (snajp-support/app/api/schemas.py, KbSkannaRequest).
 *
 * `null` är en onboarding utan paketval: den startade supporthämtningen före
 * P7 och gör det fortfarande.
 */
export type Skanningsprofil = "support" | "salj";

export function skanningsprofiler(produkter: readonly string[] | null): Skanningsprofil[] {
  if (produkter === null) return ["support"];
  const profiler: Skanningsprofil[] = [];
  if (produkter.includes("support")) profiler.push("support");
  if (produkter.includes("leads")) profiler.push("salj");
  return profiler;
}
