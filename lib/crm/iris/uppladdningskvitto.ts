/**
 * Varför rader i en sats till den skyddade listan inte sparades (granskningen 2026-12-06).
 * Servern skiljer på en dubblett av ett bolag som redan står i listan och en rad som bara
 * bar en allmän domän (gmail, hotmail); `utanSummor` är raderna som inte gav något att
 * räkna på här i webbläsaren. Ett svar från en äldre server utan fälten räknas som förut.
 */
export type Uppladdningshopp = { dubbletter: number; allman_doman: number; utan_bolag: number };

export function uppladdningensHopp(
  svar: { hoppade_over: number; dubbletter?: number; allman_doman?: number },
  utanSummor: number
): Uppladdningshopp {
  if (svar.dubbletter === undefined || svar.allman_doman === undefined) {
    return { dubbletter: svar.hoppade_over, allman_doman: 0, utan_bolag: utanSummor };
  }
  return { dubbletter: svar.dubbletter, allman_doman: svar.allman_doman, utan_bolag: utanSummor };
}
