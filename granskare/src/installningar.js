// Tjänstens inställningar ur miljön. Läses vid start; inga hemligheter
// skrivs ut.
//
// GRANSKARE_PA     brytaren, av som standard. Av betyder att varje fångst vägras.
// GRANSKARE_VARD   den enda värd tjänsten når, som ursprung (https://värd[:port]).
// GRANSKARE_NYCKEL den delade nyckel anroparen skickar som Bearer.
// PORT             porten tjänsten lyssnar på (Railway sätter den).

// Samma sanna värden som api:ts och webbens brytare: bara 1 och true, oavsett versaler
// (snajp-support/app/config.py och lib/snajp/granskare.ts).
const SANNA = new Set(['1', 'true']);

export function arSann(varde) {
  return typeof varde === 'string' && SANNA.has(varde.trim().toLowerCase());
}

export function lasInstallningar(env) {
  const port = Number.parseInt(env.PORT ?? '', 10);
  return {
    pa: arSann(env.GRANSKARE_PA),
    vard: (env.GRANSKARE_VARD ?? '').trim(),
    nyckel: env.GRANSKARE_NYCKEL ?? '',
    port: Number.isInteger(port) && port >= 0 ? port : 8080,
  };
}
