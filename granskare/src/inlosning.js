// Inlösningen (K2, planen 2026-12-13, uppgift 2.1 och 2.2): fångsten löser in
// biljetten EN gång, från Node och aldrig från webbläsaren, mot värdens
// POST /api/granskare/session med biljetten som Bearer. Värden svarar med
// sessionskakan, som fångsten lägger i webbläsarens kontext för båda vyerna.
// Biljetten lämnar alltså aldrig den här processen mot sidan, och en kopia av
// den är värdelös efter inlösningen.
//
// Biljetten och kakan står aldrig i en adress, ett fel, ett utfall eller en
// logg: felen är koder, och funktionerna här skriver ingenting.
import { FangstFel } from './grans.js';

/** Värdens väg för inlösningen (app/api/granskare/session/route.ts). */
export const INLOSNINGSVAG = '/api/granskare/session';

/** Kakan värden sätter (lib/snajp/granskare.ts: GRANSKARE_COOKIE). */
export const SESSIONSKAKA = 'snajp.granskare';

// Samma form som värdens sessionsnyckel. En biljett eller annat skräp blir ingen kaka.
const KAKANS_FORM = /^snajp_gsess_[A-Za-z0-9_-]{43}$/;

// Sessionen gäller högst biljettens tio minuter, vad värden än säger.
const LANGSTA_S = 600;

const TIDSGRANS_INLOSNING = 10_000;

function kakraderUr(rubriker) {
  if (typeof rubriker?.getSetCookie === 'function') return rubriker.getSetCookie();
  const en = rubriker?.get?.('set-cookie');
  return en ? [en] : [];
}

/**
 * Sessionskakan ur svarets Set-Cookie-rader, som en kaka för Playwrights
 * `addCookies`: bunden till värden (`url`), httpOnly och SameSite=Strict. Null
 * när kakan saknas, har fel form eller saknar en tid som inte gått ut.
 */
export function sessionskakaUr(rader, ursprung, nu = Date.now()) {
  for (const rad of rader ?? []) {
    const [forsta, ...attribut] = String(rad).split(';');
    const lika = forsta.indexOf('=');
    if (lika < 0) continue;
    const namn = forsta.slice(0, lika).trim();
    const varde = forsta.slice(lika + 1).trim();
    if (namn !== SESSIONSKAKA || !KAKANS_FORM.test(varde)) continue;
    let sekunder = null;
    for (const del of attribut) {
      const [nyckel, ...resten] = del.split('=');
      if (nyckel.trim().toLowerCase() === 'max-age') sekunder = Number.parseInt(resten.join('=').trim(), 10);
    }
    if (!Number.isInteger(sekunder) || sekunder <= 0) return null;
    const url = new URL(ursprung);
    return {
      name: SESSIONSKAKA,
      value: varde,
      url: url.origin,
      httpOnly: true,
      secure: url.protocol === 'https:',
      sameSite: 'Strict',
      expires: Math.floor(nu / 1000) + Math.min(sekunder, LANGSTA_S),
    };
  }
  return null;
}

/**
 * Löser in biljetten mot värden och svarar med sessionskakan. Kastar FangstFel:
 * `biljett_nekad` när värden inte godtar biljetten (gammal, använd, okänd, eller
 * en webbläsare med inloggning), `inlosning_misslyckad` för varje annat svar,
 * också en omdirigering, som aldrig följs, och `inlosning_natfel` när värden
 * inte svarar.
 */
export async function losaIn({ ursprung, biljett, hamta = fetch, tidsgrans = TIDSGRANS_INLOSNING, nu = Date.now }) {
  const avbryt = new AbortController();
  const timer = setTimeout(() => avbryt.abort(), tidsgrans);
  let svar;
  try {
    svar = await hamta(new URL(INLOSNINGSVAG, ursprung).href, {
      method: 'POST',
      headers: { authorization: `Bearer ${biljett}` },
      redirect: 'manual',
      cache: 'no-store',
      signal: avbryt.signal,
    });
  } catch {
    // Felet säger ingenting om biljetten, och dess text följer inte med.
    throw new FangstFel('inlosning_natfel', 502);
  } finally {
    clearTimeout(timer);
  }
  // Kroppen bär bara tiden och läses inte; den töms så att anslutningen släpps.
  if (typeof svar.arrayBuffer === 'function') await svar.arrayBuffer().catch(() => {});
  if (svar.status === 401 || svar.status === 403) throw new FangstFel('biljett_nekad', 422);
  if (svar.status !== 200) throw new FangstFel('inlosning_misslyckad', 502);
  const kaka = sessionskakaUr(kakraderUr(svar.headers), ursprung, nu());
  if (!kaka) throw new FangstFel('inlosning_misslyckad', 502);
  return kaka;
}
