/**
 * Chatten i hörnet på startsidan (planen för den autonoma supportagenten, uppgift 4.5).
 *
 * Bakom brytaren CHATT_HJALP_PA, av som standard:
 *  - En inloggad kund får hjälprutan (components/snajp/HjalpRuta.tsx) i stället för
 *    den publika chatten, med samma identitet och samma väg som i appen.
 *  - Alla andra får den publika chatten mot Snajps allmänna kunskap och en länk
 *    till inloggningen. Den vägen har ingen kontoinsyn (INV-SEC-010), vad besökaren
 *    än skriver om vem den är.
 *
 * Utan brytaren är hörnet exakt som förut ("som_i_dag"): ingen session läses och
 * ingen länk läggs till.
 *
 * Valet görs bara ur serverns session (lib/snajp/startchattServer.ts), aldrig ur
 * något besökaren skickar. Ren modul utan importer, så att nodens testkörare prövar
 * den som den är (startchatt.test.ts).
 */

export const CHATT_HJALP_FLAGGA = "CHATT_HJALP_PA";

/** `1` eller `true` är på. Allt annat, också en tom eller felstavad variabel, är av. */
export function chattHjalpPa(env: Record<string, string | undefined> = process.env): boolean {
  const v = (env[CHATT_HJALP_FLAGGA] ?? "").trim().toLowerCase();
  return v === "1" || v === "true";
}

/** Hörnets läge: som i dag (brytaren av), den publika chatten med inloggningslänk, eller hjälprutan. */
export type Startchatt = "som_i_dag" | "anonym" | "hjalp";

/** De fält ur serverns DashboardState som valet läser. Inget annat tas in. */
export type Startbesokare = {
  signedIn: boolean;
  isDemo: boolean;
  vy: string;
};

/**
 * Samma regel som appens hjälp ((app)/layout.tsx: `hjalp`): inloggad, inte en
 * demoarbetsyta och inte adminens demovy. Utan session, eller med något annat,
 * är besökaren anonym.
 */
export function startchatt(pa: boolean, besokare: Startbesokare | null): Startchatt {
  if (!pa) return "som_i_dag";
  if (besokare && besokare.signedIn === true && besokare.isDemo !== true && besokare.vy !== "demo") return "hjalp";
  return "anonym";
}
