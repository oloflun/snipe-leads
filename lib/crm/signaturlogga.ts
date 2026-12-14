/**
 * Snajps nya logotyp i förhandsvisningen av signaturen, Inställningar › Mejl › Signatur
 * (Anton 2026-12-14). Bara där: de sparade signaturerna och utkasten bär den gamla filen
 * (`/epost/snajp-logga.png`) tills Anton säger att alla utkast ska byta.
 *
 * Adressen byts mot den nya filen på samma webb, oavsett vilken värd den gamla stod på,
 * så att förhandsvisningen visar den i development innan den finns på www.snajp.se.
 * Andra bilder i signaturen rörs inte. Beslutet: `docs/BESLUT.md` 2026-12-14.
 */
export const LOGGA_V2_SRC = "/epost/snajp-logga-v2.png";

const LOGGA_V1_SRC = /(["'])(?:https?:\/\/[^"'\s]*)?\/epost\/snajp-logga\.png\1/g;

export function medNyLogga(html: string): string {
  return html.replace(LOGGA_V1_SRC, `$1${LOGGA_V2_SRC}$1`);
}
