// Gränserna för fångsten (planen 2026-12-13, uppgift 2.2): den enda värd som
// nås, hur biljetten ser ut och vilka metoder som räknas som läsningar. Rena
// funktioner, så att samma regel prövas före webbläsaren och i varje anrop
// webbläsaren gör.

// Rubriken biljetten går i in till tjänsten. Till värden går den bara en gång,
// som Bearer i inlösningen (K2, src/inlosning.js), aldrig på sidans anrop.
// Biljetten (uppgift 2.1) är ogenomskinlig här: den läses aldrig, skickas bara
// vidare, och står aldrig i en adress, ett utfall eller en logg.
export const BILJETTRUBRIK = 'x-granskare-biljett';

const BILJETT_MAX = 4096;
// Synliga ASCII-tecken utan mellanslag: inget som kan bryta en rubrik.
const BILJETT_TECKEN = /^[\x21-\x7e]+$/;

export class FangstFel extends Error {
  constructor(kod, status = 400) {
    super(kod);
    this.name = 'FangstFel';
    this.kod = kod;
    this.status = status;
  }
}

function tolka(adress) {
  if (typeof adress !== 'string' || adress === '') return null;
  try {
    return new URL(adress);
  } catch {
    return null;
  }
}

/** Den inställda värden som ursprung, eller FangstFel('vard_saknas'). */
export function kontrolleraVard(vard) {
  const url = tolka(typeof vard === 'string' ? vard.trim() : vard);
  if (!url || (url.protocol !== 'http:' && url.protocol !== 'https:') || url.username || url.password) {
    throw new FangstFel('vard_saknas', 503);
  }
  return url.origin;
}

/** Sant bara när adressen har exakt samma schema, värd och port som ursprunget. */
export function samma(adress, ursprung) {
  const url = tolka(adress);
  if (!url || (url.protocol !== 'http:' && url.protocol !== 'https:')) return false;
  if (url.username || url.password) return false;
  return url.origin === ursprung;
}

/** Ursprunget för en nekad adress, utan sökväg och fråga. */
export function ursprungFor(adress) {
  const url = tolka(adress);
  if (!url) return 'okant';
  if (url.origin && url.origin !== 'null') return url.origin;
  return `${url.protocol}`;
}

export function kontrolleraBiljett(biljett) {
  if (typeof biljett !== 'string' || biljett === '') throw new FangstFel('biljett_saknas');
  if (biljett.length > BILJETT_MAX || !BILJETT_TECKEN.test(biljett)) throw new FangstFel('biljett_ogiltig');
  return biljett;
}

/** Adressen som ska öppnas: på den inställda värden, utan inloggning och utan biljetten. */
export function kontrolleraAdress(adress, ursprung, biljett) {
  if (typeof adress !== 'string' || adress.trim() === '') throw new FangstFel('adress_saknas');
  if (!samma(adress, ursprung)) throw new FangstFel('fel_vard');
  if (typeof biljett === 'string' && biljett !== '') {
    const url = new URL(adress);
    const delar = [adress, url.href, decodeURIComponentSakert(url.href)];
    if (delar.some((del) => del.includes(biljett))) throw new FangstFel('biljett_i_adressen');
  }
  return adress;
}

function decodeURIComponentSakert(text) {
  try {
    return decodeURIComponent(text);
  } catch {
    return text;
  }
}

const LASMETODER = new Set(['GET', 'HEAD']);

/** Fångsten skriver aldrig: allt utom GET och HEAD nekas. */
export function arLasmetod(metod) {
  return typeof metod === 'string' && LASMETODER.has(metod.toUpperCase());
}
