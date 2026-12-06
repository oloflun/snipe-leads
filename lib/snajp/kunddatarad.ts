/**
 * Kroppen onboardingen och provperiodens start skickar till kundregistret
 * (lib/snajp/kundregister.ts). Rena funktioner i egen fil, så att nodtestet når
 * dem utan server-only.
 *
 * Företagsadressen (P1 Redo att skicka, planen 2026-12-04) tas ur
 * faktureringsadressen: uppstarten frågar bara efter en adress, och foten i
 * varje utskick visar `foretagsadress` när den finns. Kunden ändrar den under
 * Inställningar › Företaget om fakturorna går till en annan adress än den
 * bolaget vill visa.
 *
 * Den fylls BARA när kunden inte har någon (granskningen 2026-12-05):
 * provperiodens start skrev annars fakturaadressen över den postadress kunden
 * själv satt, och foten i nästa mejl bytte adress utan att någon bett om det.
 *
 * `befintligForetagsadress`: adressen som står i registret nu. `null` eller tom
 * betyder att fältet är tomt och får fyllas. `undefined` betyder att registret
 * inte gick att läsa: då skrivs ingen företagsadress alls.
 */
export function kunddataRad(
  uppgifter: {
    orgnr?: string | null;
    faktureringsadress?: string | null;
  },
  befintligForetagsadress: string | null | undefined
): Record<string, string> {
  const rad: Record<string, string> = {};
  const orgnr = (uppgifter.orgnr ?? "").trim();
  const adress = (uppgifter.faktureringsadress ?? "").trim();
  if (orgnr) rad.orgnr = orgnr;
  if (adress) {
    rad.faktureringsadress = adress;
    if (befintligForetagsadress !== undefined && !(befintligForetagsadress ?? "").trim()) rad.foretagsadress = adress;
  }
  return rad;
}

/**
 * Företagsadressen ur svaret från `GET /api/admin/tenants/{id}/kunddata`
 * (`{ kunddata: { falt: { foretagsadress: { varde } } } }`). `null` när fältet
 * är tomt, `undefined` när svaret inte har den väntade formen.
 */
export function foretagsadressUrKunddata(svar: unknown): string | null | undefined {
  const falt = (svar as { kunddata?: { falt?: Record<string, { varde?: unknown } | undefined> } } | null)?.kunddata?.falt;
  if (!falt || typeof falt !== "object") return undefined;
  const varde = falt.foretagsadress?.varde;
  return typeof varde === "string" && varde.trim() ? varde : null;
}
