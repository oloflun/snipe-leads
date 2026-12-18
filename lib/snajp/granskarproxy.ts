/**
 * Proxyns prövning av granskarens kaka mot backenden (den autonoma supportagenten, K2).
 *
 * Proxyn (`proxy.ts`) släpper en läsning av en av kundens sidor med granskarens kaka först
 * när backenden känner sessionen: `GET /api/granskare/session` med nyckeln som `X-API-Key`,
 * som layouten (`lib/vy.ts`). En kaka i rätt form som backenden inte känner ger samma svar
 * som ingen kaka. Ett anrop per nyckel och sidladdning: beskedet minns i
 * `SESSIONSMINNE_MS` och aldrig efter sessionens slut (`granskarSessionsminne`). Ett nätfel
 * eller en tidsgräns är ett nej. Nyckeln går i ett huvud, aldrig i adressen, och skrivs
 * aldrig i en logg.
 */
import { granskarSessionsminne, sessionsprovUr, type Sessionsprov } from "@/lib/snajp/granskarvy";

/** Längsta väntan på backenden innan proxyn svarar som utan kaka. */
const TIDSGRANS_MS = 3000;

async function provaMotBackenden(nyckel: string): Promise<Sessionsprov> {
  const avbryt = new AbortController();
  const timer = setTimeout(() => avbryt.abort(), TIDSGRANS_MS);
  try {
    // Laddas här och inte överst, som i lib/vy.ts: med brytaren av nås raden aldrig.
    const { backendBas } = await import("@/app/api/snajp-support/_lib");
    const svar = await fetch(`${backendBas()}/api/granskare/session`, {
      method: "GET",
      headers: { "X-API-Key": nyckel },
      cache: "no-store",
      signal: avbryt.signal
    });
    return sessionsprovUr(svar.status, await svar.json().catch(() => null));
  } catch {
    // Nätfel eller tidsgräns: inget säkert nej, men heller ingen session.
    return { galler: false, saker: false };
  } finally {
    clearTimeout(timer);
  }
}

/** Känner backenden kakans session? Falskt för allt annat än ett giltigt svar. */
export const granskarSessionenGaller = granskarSessionsminne(provaMotBackenden);
