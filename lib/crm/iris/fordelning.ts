/**
 * Leads före utskick och översiktens räkning Att bearbeta.
 *
 * Ren fil utan beroenden, så att nodens testkörare läser den som den är
 * (fordelning.test.ts). lib/crm/iris/lead.ts exporterar den vidare.
 */

/** Leads före utskick: det Att bearbeta visar (LR-033). Resten är bearbetade. */
export const FORE_UTSKICK = ["researching", "new", "ready"] as const;

/**
 * Är leadet bearbetat (Sebbes beslut 2026-12-04)? Ja när statusen lämnat tiden före utskick
 * (kontaktad, svarat, möte, vunnen, förlorad, spärrad) eller när utkastet är godkänt och står i
 * sändkön. Listans vy Bearbetade visar dem, Att bearbeta resten: ett lead står alltid i exakt en
 * av de två. Samma gräns som `attBearbetaAv` räknar med, så att översikten och listan säger samma tal.
 */
export function arBearbetat(p: { status: string; utkast_status?: string | null }): boolean {
  return !(FORE_UTSKICK as readonly string[]).includes(p.status) || p.utkast_status === "godkant";
}

/** Antal leads per status och kontaktväg (`GET /leads/prospects/fordelning`, listvy.fordelning). */
export type Fordelning = {
  antal: number;
  status: Record<string, number>;
  kontaktvag: Record<string, number>;
  /** Hur många av raderna som kommer ur en provkörning (origin `test`). Saknas hos en äldre backend. */
  provkorda?: number;
  status_provkorda?: Record<string, number>;
  /** De övriga radernas antal med godkänt utkast, per status. Listan lägger dem under Skickat. */
  status_godkanda?: Record<string, number>;
};

/**
 * Översiktens tal Att bearbeta och "av N leads i listan", räknade som listan visar dem.
 * Listans vy Att bearbeta bär inte provkörda leads (de bor i vyn Testyta) och inte leads vars utkast
 * är godkänt (de bor under Skickat), så båda dras av här.
 * Före 2026-12-01 räknade översikten med dem och sa 2 där listan visade 0 (sett hos testkunden
 * i main). Saknas de nya fälten räknas allt som förut.
 */
export function attBearbetaAv(f: Fordelning): { attBearbeta: number; iListan: number } {
  const prov = f.status_provkorda ?? {};
  const godkanda = f.status_godkanda ?? {};
  const attBearbeta = FORE_UTSKICK.reduce((summa, status) => summa + Math.max(0, (f.status[status] ?? 0) - (prov[status] ?? 0) - (godkanda[status] ?? 0)), 0);
  return { attBearbeta, iListan: Math.max(0, f.antal - (f.provkorda ?? 0)) };
}
