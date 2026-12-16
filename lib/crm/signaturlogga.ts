import type { Signaturer, Signaturvy } from "./signatur.ts";

/**
 * Den nya logotypen i signaturens redigerare och förhandsvisning, Inställningar › Mejl › Signatur
 * (Anton 2026-12-16: "lägg in den nya logotypen så det syns i båda förhandsvisningarna").
 *
 * De sparade signaturerna pekar sedan migration 212 på `https://www.snajp.se/epost/snajp-logga-v3.png`
 * (äldre på `snajp-logga.png`), som produktionen inte serverar förrän releasen. Här visas därför samma
 * fil från webben man står på, med en versionsparameter så att webbläsarens cache inte visar den
 * gamla. Vid sparning skrivs adressen tillbaka, så att den sparade signaturen är oförändrad och
 * utskicken får den nya loggan när produktionen har den. Andra bilder rörs inte.
 */
export const SPARAD_LOGGA = "https://www.snajp.se/epost/snajp-logga-v3.png";
const VERSION = "?v=20261217";

const VILKEN_SOM_HELST = /(["'])(?:https?:\/\/[^"'\s]*)?\/epost\/snajp-logga(?:-v3)?\.png(?:\?v=\d+)?\1/g;

export function visadLogga(html: string, ursprung: string): string {
  return html.replace(VILKEN_SOM_HELST, `$1${ursprung}/epost/snajp-logga-v3.png${VERSION}$1`);
}

export function sparadLogga(html: string): string {
  return html.replace(VILKEN_SOM_HELST, `$1${SPARAD_LOGGA}$1`);
}

function vy(v: Signaturvy, ursprung: string): Signaturvy {
  return { ...v, html: visadLogga(v.html ?? "", ursprung) };
}

export function signaturerMedVisadLogga(s: Signaturer, ursprung: string): Signaturer {
  return {
    ...s,
    standard: vy(s.standard, ursprung),
    egna: Object.fromEntries(Object.entries(s.egna).map(([id, v]) => [id, vy(v, ursprung)]))
  };
}
