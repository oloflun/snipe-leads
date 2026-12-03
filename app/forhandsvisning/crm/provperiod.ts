import type { Provperiodatgard } from "@/components/crm/app/installningar/ProvperiodSektion";
import { valideraProvperiod, type Testlage } from "@/lib/snajp/testlage";

/**
 * Förhandsvisningens påhittade `startaProvperiod` (steg 7 C), med serveråtgärdens
 * signatur och svar (docs/crm/TESTLAGE.md § 2.2). Inget anrop görs: förhandsvisningen
 * spärrar alla serveråtgärder. Samma validering som åtgärden (`valideraProvperiod`).
 *
 * En gatuadress med ordet Felgatan ger åtgärdens fel när backenden inte svarar; annars
 * startar provperioden efter några sekunder och slutar två kalendermånader från i dag.
 */
export const FORHANDS_PROVPERIOD: Provperiodatgard = async (input) => {
  await new Promise<void>((klar) => window.setTimeout(klar, 2000));
  const validerad = valideraProvperiod(input);
  if (!validerad.ok) return { success: false, error: validerad.fel.sv, errorEn: validerad.fel.en };
  if (input.faktureringsadress.gata.includes("Felgatan")) {
    return {
      success: false,
      error: "Provperioden gick inte att starta just nu. Försök igen om en stund. Det du fyllt i ligger kvar.",
      errorEn: "The trial could not be started right now. Try again in a moment. What you filled in is kept."
    };
  }
  const start = new Date();
  const slut = new Date(Date.UTC(start.getUTCFullYear(), start.getUTCMonth() + 2, start.getUTCDate() - 1));
  const provperiodSlut = slut.toISOString().slice(0, 10);
  const testlage: Testlage = {
    testlage: false,
    testkund: true,
    lyft: "provperiod",
    provperiod_start: start.toISOString(),
    provperiod_slut: provperiodSlut,
    undantag: false,
    korningar_per_dygn: 10,
    korningar_kvar_idag: null,
    arenden_per_dygn: 10,
    arenden_kvar_idag: null,
    max_meddelanden_per_arende: 5,
    nollstalls: null,
    max_leads_per_korning: 5,
    max_rader_per_lista: 25
  };
  return { success: true, testlage, provperiodSlut };
};
