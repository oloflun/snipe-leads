import type { Localized } from "../i18n.tsx";

/** Knappens text när urklippet inte gick att nå. */
export const KOPIERING_GICK_INTE: Localized = { sv: "Kopieringen gick inte här. Markera texten och kopiera den själv.", en: "Copying did not work here. Select the text and copy it yourself." };

/**
 * Kopiera text till urklipp utan att kasta: `navigator.clipboard` saknas i ett
 * osäkert sammanhang (http utan localhost, en inbäddad ram utan behörighet), och
 * då gav `navigator.clipboard.writeText` ett TypeError i klickhanteraren
 * (granskningen av gränssnitten 2026-12-06). Ger true när texten kopierades.
 */
export async function kopiera(text: string, nav: { clipboard?: { writeText?: (t: string) => Promise<void> } } | undefined = globalThis.navigator): Promise<boolean> {
  const skriv = nav?.clipboard?.writeText;
  if (typeof skriv !== "function") return false;
  try {
    await skriv.call(nav!.clipboard, text);
    return true;
  } catch {
    return false;
  }
}
