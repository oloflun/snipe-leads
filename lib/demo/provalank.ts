/**
 * Reglerna bakom den spårade länken (`app/prova/[token]/route.ts`), som rena funktioner så att
 * de går att testa utan server. Hela kedjan: docs/crm/SPARAD-LANK.md.
 *
 * Två slag av länk delar vägen `/prova/<token>`:
 *
 * - **Demolänken** (slag `demo`): GET loggar ett klick och leder till demon med `besok=<token>`,
 *   och demosidan (components/demo/DemoBesok.tsx) postar besöket.
 * - **Kundens webbplatslänk** (slag `webbplats`, tillägget webblank): länken i mejlet går direkt
 *   till kundens sajt med `snajp_besok=<token>`, och skriptet där (public/besok.js) postar klick
 *   och besök hit. GET leder aldrig en sådan token vidare.
 *
 * Vilket slag ett POST gäller avgör databasen ur tokenen (`lank_handelse`, migration 173), inte
 * anroparens `Origin`. Origin används bara för att pröva att sidan ligger på tokenens webbplats.
 */

/** Tokenens form: ogenomskinlig, 6 till 64 tecken ur URL-säkra base64. */
export const TOKEN = /^[A-Za-z0-9_-]{6,64}$/;

/** Värdnamnet utan `www.` och port, i gemener. */
export function varden(host: string | null | undefined): string {
  return (host ?? "").trim().toLowerCase().replace(/:\d+$/, "").replace(/^www\./, "");
}

/** Värden ur en origin (`https://www.acme.se`), eller "" för en saknad eller ogiltig origin (också `null`). */
export function originsVard(origin: string | null | undefined): string {
  if (!origin || origin === "null") return "";
  try {
    const url = new URL(origin);
    return url.protocol === "https:" || url.protocol === "http:" ? varden(url.host) : "";
  } catch {
    return "";
  }
}

/** Skriptets händelse ur `?typ=`: klick (sidan öppnad med token) eller besök (första interaktionen). */
export function handelsetyp(varde: string | null | undefined): "klick" | "besok" | null {
  return varde === "klick" || varde === "besok" ? varde : null;
}

/**
 * Målet för ett demoklick som absolut URL, med `besok` bara när målet är vår egen sajt. Token går
 * aldrig till en främmande domän via omledningen: där säger den ingenting, och den knyter
 * mottagaren till ett utskick. `null` när målet inte är en http(s)-adress.
 */
export function malMedBesok(mal: string, publikOrigin: string, egnaVardar: ReadonlySet<string>, token: string): URL | null {
  let url: URL;
  try {
    url = new URL(mal, publikOrigin);
  } catch {
    return null;
  }
  if (url.protocol !== "https:" && url.protocol !== "http:") return null;
  if (egnaVardar.has(varden(url.host))) url.searchParams.set("besok", token);
  return url;
}
