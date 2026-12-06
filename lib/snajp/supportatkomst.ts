/**
 * Supportåtkomsten på webbens sida (planen P10, migration 201): får Snajps
 * personal öppna kundens arbetsyta just nu?
 *
 * Ren logik utan databas, så att den går att pröva (supportatkomst.test.ts).
 * Frågan mot databasen (`supportatkomst_galler`) skickas in av den som anropar:
 * lib/snajp/tenant.ts vid varje anrop under ett kundbesök, och lib/actions/vy.ts
 * när besöket öppnas.
 *
 * ## Flaggan
 *
 * `SUPPORTATKOMST_KRAVS` är AV som standard, och har samma namn i `api`
 * (snajp-support/app/config.py). Av: kundbesöket går som förut. På: utan
 * gällande åtkomst nekas kundbesöket. Vad som måste vara gjort innan den slås
 * på står i DEPLOY.md, avsnittet Isoleringens flaggor.
 */

export const SUPPORTATKOMST_FLAGGA = "SUPPORTATKOMST_KRAVS";

/** `1` eller `true` är på. Allt annat, också en tom eller felstavad variabel, är av. */
export function supportatkomstKravs(env: Record<string, string | undefined> = process.env): boolean {
  const v = (env[SUPPORTATKOMST_FLAGGA] ?? "").trim().toLowerCase();
  return v === "1" || v === "true";
}

/**
 * Får kundbesöket hos `slug` gå vidare?
 *
 * - Flaggan av: ja, utan att fråga.
 * - Demokontot: ja. Det är ingen kunds data, och det finns ingen kund som kan
 *   tillåta åtkomsten.
 * - Annars avgör kundens val. Går frågan inte att ställa (databasen svarar
 *   inte, funktionen saknas) är svaret NEJ: en spärr som släpper igenom när
 *   den inte kan läsas är ingen spärr.
 */
export async function kundbesokTillatet(
  slug: string,
  demoSlug: string,
  galler: (slug: string) => Promise<boolean>,
  env: Record<string, string | undefined> = process.env
): Promise<boolean> {
  if (!supportatkomstKravs(env)) return true;
  if (slug === demoSlug) return true;
  try {
    return (await galler(slug)) === true;
  } catch {
    return false;
  }
}

/** Det den som försökte öppna kunden får läsa. Samma mening i tenantfelet och i gränssnittet. */
export const SUPPORTATKOMST_SAKNAS = {
  sv: "Kunden har inte tillåtit supportåtkomst. Be kunden slå på den under Inställningar, Säkerhet.",
  en: "The customer has not allowed support access. Ask the customer to turn it on under Settings, Security."
};

/** Frågan om supportåtkomsten gick inte fram (nätet, servern): inget nej från kunden. */
export const SUPPORTATKOMST_OKAND = {
  sv: "Det gick inte att fråga om kundens supportåtkomst. Kontrollera anslutningen och försök igen.",
  en: "Could not check the customer's support access. Check the connection and try again."
};

/**
 * Beskedet när ett kundbesök ska öppnas: inget när det får öppnas, kundens nej när
 * åtkomsten saknas, och ett eget besked när frågan inte gick fram (`null`), så att
 * ett nätfel inte läses som att kunden sagt nej (granskningen 2026-12-06).
 */
export function besoksbesked(far: boolean | null): { sv: string; en: string } | null {
  if (far === true) return null;
  return far === false ? SUPPORTATKOMST_SAKNAS : SUPPORTATKOMST_OKAND;
}
