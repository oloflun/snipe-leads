/**
 * Kundbesökets flagga på en skrivning: `is_test=true`, alltid. Proxyn
 * (app/api/snajp-support/_auth.ts) lägger den på varje skrivning när admin tittar som
 * kunden. En befintlig `is_test` stryks först, hur den än stavas: förut hoppade proxyn
 * över sökvägar som redan bar `is_test=`, så en klient kunde välja `?is_test=yes` eller
 * `?is_test=false` (andra rättningsrundan av P2, 2026-12-06). Andra parametrar står kvar
 * i sin ordning och sin kodning. Ett `+` i namnet läses som mellanslag, som en
 * formulärkodad frågesträng (spår D:s variant, P10).
 */
export function medTestflagga(sokvag: string): string {
  const i = sokvag.indexOf("?");
  const bas = i < 0 ? sokvag : sokvag.slice(0, i);
  const delar = i < 0 ? [] : sokvag.slice(i + 1).split("&");
  const kvar = delar.filter((del) => {
    if (!del) return false;
    const namn = del.split("=", 1)[0];
    let avkodat = namn;
    try {
      avkodat = decodeURIComponent(namn.replace(/\+/g, " "));
    } catch {
      // Ogiltig kodning: namnet jämförs som det står.
    }
    return avkodat.trim().toLowerCase() !== "is_test";
  });
  return `${bas}?${[...kvar, "is_test=true"].join("&")}`;
}
