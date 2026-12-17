// Fångstens HTTP-yta (planen 2026-12-13, uppgift 2.2). Avstängd som standard:
// utan GRANSKARE_PA, GRANSKARE_VARD och GRANSKARE_NYCKEL vägras varje fångst.
//
//   POST /fanga   Authorization: Bearer <GRANSKARE_NYCKEL>
//                 x-granskare-biljett: <biljetten från uppgift 2.1>
//                 {"adress": "https://<värden>/<sida>"}
//            ->   200 {"adress", "bilder": {"bred", "telefon"}, "text", "status",
//                      "konsolfel", "svar", "nekade"}
//                 4xx/5xx {"fel": "<kod>"}
//   GET  /halsa   {"ok": true, "pa": <brytaren>}
//
// En fångst åt gången, eftersom en Chromium tar sitt minne. Loggen bär bara
// metod, väg, status, tid och antal: aldrig adressen, biljetten eller något
// ur sidan.
import { createHash, timingSafeEqual } from 'node:crypto';
import http from 'node:http';
import { pathToFileURL } from 'node:url';

import { fanga as standardFanga } from './fangst.js';
import { BILJETTRUBRIK, FangstFel, kontrolleraAdress, kontrolleraBiljett, kontrolleraVard } from './grans.js';
import { lasInstallningar } from './installningar.js';

const KROPP_MAX = 8 * 1024;

function standardLogga(falt) {
  const tillatna = ['metod', 'vag', 'status', 'ms', 'fel', 'bilder', 'svar', 'nekade', 'konsolfel'];
  const rad = tillatna
    .filter((nyckel) => falt[nyckel] !== undefined)
    .map((nyckel) => `${nyckel}=${falt[nyckel]}`)
    .join(' ');
  console.log(`granskare ${rad}`);
}

function skicka(res, status, kropp) {
  const text = JSON.stringify(kropp);
  res.writeHead(status, {
    'content-type': 'application/json; charset=utf-8',
    'cache-control': 'no-store',
    'content-length': Buffer.byteLength(text),
  });
  res.end(text);
}

function sammaNyckel(given, ratt) {
  if (typeof given !== 'string' || typeof ratt !== 'string' || ratt === '') return false;
  const a = createHash('sha256').update(given).digest();
  const b = createHash('sha256').update(ratt).digest();
  return timingSafeEqual(a, b);
}

function lasKropp(req) {
  return new Promise((klar, avbryt) => {
    const delar = [];
    let storlek = 0;
    let forStor = false;
    req.on('data', (del) => {
      storlek += del.length;
      if (storlek > KROPP_MAX) {
        forStor = true;
        return;
      }
      delar.push(del);
    });
    req.on('end', () => (forStor ? avbryt(new FangstFel('for_stor', 413)) : klar(Buffer.concat(delar))));
    req.on('error', () => avbryt(new FangstFel('trasig_kropp')));
  });
}

/**
 * Skapar servern. `fanga` och `logga` går att byta i prov; inställningarna
 * läses en gång, vid start.
 */
export function skapaServer({ installningar, fanga = standardFanga, logga = standardLogga } = {}) {
  const inst = installningar ?? lasInstallningar(process.env);
  let upptagen = false;

  return http.createServer(async (req, res) => {
    const start = Date.now();
    const vag = new URL(req.url ?? '/', 'http://granskare').pathname;
    const falt = { metod: req.method, vag };
    const avsluta = (status, kropp) => {
      skicka(res, status, kropp);
      logga({ ...falt, status, ms: Date.now() - start, fel: kropp.fel });
    };

    if (vag === '/halsa') {
      if (req.method !== 'GET') return avsluta(405, { fel: 'metod' });
      return avsluta(200, { ok: true, pa: inst.pa });
    }
    if (vag !== '/fanga') return avsluta(404, { fel: 'saknas' });
    if (req.method !== 'POST') return avsluta(405, { fel: 'metod' });

    if (!inst.pa) return avsluta(503, { fel: 'avstangd' });
    let ursprung;
    try {
      ursprung = kontrolleraVard(inst.vard);
    } catch {
      return avsluta(503, { fel: 'vard_saknas' });
    }
    if (!inst.nyckel) return avsluta(503, { fel: 'nyckel_saknas' });

    const auth = req.headers.authorization ?? '';
    const given = auth.startsWith('Bearer ') ? auth.slice('Bearer '.length) : '';
    if (!sammaNyckel(given, inst.nyckel)) return avsluta(401, { fel: 'nyckel' });

    let adress;
    let biljett;
    try {
      const kropp = await lasKropp(req);
      let data;
      try {
        data = JSON.parse(kropp.toString('utf8'));
      } catch {
        throw new FangstFel('trasig_kropp');
      }
      if (!data || typeof data !== 'object' || Array.isArray(data)) throw new FangstFel('trasig_kropp');
      biljett = kontrolleraBiljett(req.headers[BILJETTRUBRIK]);
      adress = kontrolleraAdress(data.adress, ursprung, biljett);
    } catch (fel) {
      if (fel instanceof FangstFel) return avsluta(fel.status, { fel: fel.kod });
      return avsluta(400, { fel: 'trasig_kropp' });
    }

    if (upptagen) return avsluta(429, { fel: 'upptagen' });
    upptagen = true;
    try {
      const utfall = await fanga({ adress, biljett, vard: ursprung });
      skicka(res, 200, utfall);
      logga({
        ...falt,
        status: 200,
        ms: Date.now() - start,
        bilder: Object.keys(utfall.bilder ?? {}).length,
        svar: (utfall.svar ?? []).length,
        nekade: (utfall.nekade ?? []).length,
        konsolfel: (utfall.konsolfel ?? []).length,
      });
    } catch (fel) {
      if (fel instanceof FangstFel) avsluta(fel.status, { fel: fel.kod });
      else avsluta(500, { fel: 'internt' });
    } finally {
      upptagen = false;
    }
  });
}

// Startas bara när filen körs direkt (`node src/server.js`), inte när proven importerar den.
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const installningar = lasInstallningar(process.env);
  const server = skapaServer({ installningar });
  server.listen(installningar.port, () => {
    standardLogga({ metod: 'START', vag: '-', status: installningar.pa ? 'pa' : 'av' });
  });
  const stang = () => server.close(() => process.exit(0));
  process.on('SIGTERM', stang);
  process.on('SIGINT', stang);
}
