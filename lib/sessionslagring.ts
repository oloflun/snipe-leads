/**
 * Chattens sessionsidentitet, läst ur sessionStorage utan att kunna kasta.
 *
 * Widgeten ligger i en iframe på kundens sajt. Webbläsare som blockerar
 * tredjepartslagring (Safari som standard, Firefox och Chrome i strikt läge)
 * kastar då `SecurityError` redan på `window.sessionStorage`, och före
 * 2026-11-09 föll hela chatten på det: slutkunden såg en felsida i stället för
 * en chatt (Fas 0-fyndet H8). Identiteten är inte värd att fälla chatten för.
 * Går lagringen inte att nå hålls den i minnet, och gäller då så länge sidan
 * är öppen. Samma val som språkväljaren gör i lib/i18n.tsx.
 */

const iMinnet = new Map<string, string>();

function nyttId(): string {
  try {
    return crypto.randomUUID();
  } catch {
    // randomUUID kräver säker kontext; getRandomValues gör det inte. Id:t är
    // nyckeln som läser tillbaka samtalet (/api/chat/samtal), så reserven får
    // inte vara gissningsbar: Math.random var det (kodskanningen 2026-11-17).
    const bytes = crypto.getRandomValues(new Uint8Array(16));
    const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
    return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
  }
}

/**
 * Finns det redan en identitet under nyckeln? Skapar ingen. En identitet som
 * inte fanns före sidladdningen kan inte ha något samtal att hämta.
 */
export function harSessionsId(nyckel: string): boolean {
  try {
    return !!window.sessionStorage.getItem(nyckel);
  } catch {
    return iMinnet.has(nyckel);
  }
}

export function sessionsId(nyckel: string): string {
  try {
    const sparat = window.sessionStorage.getItem(nyckel);
    if (sparat) return sparat;
    const nytt = nyttId();
    window.sessionStorage.setItem(nyckel, nytt);
    return nytt;
  } catch {
    const sparat = iMinnet.get(nyckel);
    if (sparat) return sparat;
    const nytt = nyttId();
    iMinnet.set(nyckel, nytt);
    return nytt;
  }
}

/**
 * Glömmer identiteten under nyckeln, så att nästa `sessionsId` ger en ny: ett nytt samtal
 * (testchattens Nytt samtal i testläget, steg 7 C). Det gamla samtalet finns kvar hos backenden.
 */
export function glomSessionsId(nyckel: string): void {
  try {
    window.sessionStorage.removeItem(nyckel);
  } catch {
    /* sessionStorage nås inte: minnet nedan */
  }
  iMinnet.delete(nyckel);
}

/** Så länge får widgetens samtal ligga orört innan besökaren börjar om. */
export const WIDGET_SESSION_MAX_MS = 24 * 60 * 60 * 1000;

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/**
 * Widgetens identitet: överlever omladdning OCH en ny flik.
 *
 * `sessionsId` ovan bor i sessionStorage, alltså per flik: öppnade besökaren
 * kundens sajt i en ny flik var chatten tom, mitt i ett pågående ärende. Här
 * ligger identiteten i localStorage i stället, som flikarna delar. (Lagringen
 * är iframens, på vår origin och uppdelad per kundsajt av webbläsaren;
 * kundens egna skript når den inte.)
 *
 * localStorage har inget slutdatum, så identiteten bär ett själv: har
 * samtalet legat orört längre än `maxAlderMs` börjar besökaren om med en ny.
 * Annars hade nästa person vid en delad dator fått den förras samtal, hur
 * länge efteråt som helst. Varje läsning räknas som aktivitet.
 *
 * Kastar aldrig. Går localStorage inte att nå faller den tillbaka på
 * `sessionsId` (sessionStorage, sedan minnet).
 */
export function bestandigtSessionsId(
  nyckel: string,
  maxAlderMs: number = WIDGET_SESSION_MAX_MS,
  nu: number = Date.now()
): string {
  try {
    const lagring = window.localStorage;
    let id: string | null = null;
    try {
      const sparat = JSON.parse(lagring.getItem(nyckel) ?? "null") as { id?: unknown; senast?: unknown } | null;
      if (
        sparat &&
        typeof sparat.id === "string" &&
        UUID.test(sparat.id) &&
        typeof sparat.senast === "number" &&
        nu - sparat.senast < maxAlderMs
      ) {
        id = sparat.id;
      }
    } catch {
      // Trasigt värde: behandlas som inget värde.
    }
    if (!id) {
      // En identitet från före bytet (sessionStorage) följer med, så att ett
      // pågående samtal inte tappas i samma stund som den här koden går ut.
      try {
        const arv = window.sessionStorage.getItem(nyckel);
        if (arv && UUID.test(arv)) id = arv;
      } catch {
        // Ingen sessionStorage: inget att ärva.
      }
    }
    if (!id) id = nyttId();
    lagring.setItem(nyckel, JSON.stringify({ id, senast: nu }));
    return id;
  } catch {
    return sessionsId(nyckel);
  }
}
