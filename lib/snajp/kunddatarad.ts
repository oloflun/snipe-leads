/**
 * Kroppen onboardingen skickar till kundregistret (lib/snajp/kundregister.ts).
 * Ren funktion i egen fil, så att nodtestet når den utan server-only.
 *
 * Företagsadressen (P1 Redo att skicka, planen 2026-12-04) tas ur
 * faktureringsadressen: uppstarten frågar bara efter en adress, och foten i
 * varje utskick visar `foretagsadress` när den finns. Kunden ändrar den under
 * Inställningar › Företaget om fakturorna går till en annan adress än den
 * bolaget vill visa.
 */
export function kunddataRad(uppgifter: {
  orgnr?: string | null;
  faktureringsadress?: string | null;
}): Record<string, string> {
  const rad: Record<string, string> = {};
  const orgnr = (uppgifter.orgnr ?? "").trim();
  const adress = (uppgifter.faktureringsadress ?? "").trim();
  if (orgnr) rad.orgnr = orgnr;
  if (adress) {
    rad.faktureringsadress = adress;
    rad.foretagsadress = adress;
  }
  return rad;
}
