/**
 * Förhandsvisningen för kunden (planen 2026-12-04, del L steg L8): den kodande agentens rättning
 * visas för den kund som anmälde, med kundens riktiga data, utan att den oprövade koden får en
 * nyckel eller når en backend.
 *
 * Så fungerar det. Grenens webbdel byggs i en egen miljö utan hemligheter och utan backend. Den
 * visas i en avgränsad ram inne i den vanliga appen (`components/snajp/KaForhandsram.tsx`). När
 * förhandsvisningen ber om data frågar den ramen runt sig (`postMessage`), och den vanliga appen,
 * som har kundens session, gör läsningen och lämnar svaret. Webbplatsbedömningen och allt annat
 * grindas som vanligt, eftersom läsningen går genom appens egna vägar med kundens egen session.
 *
 * Fyra lås, alla här och prövade i `forhandsram.test.ts`:
 *
 * 1. **Bara läsningar.** GET mot en vitlista av vägar (`LASVAGAR`). En skrivning svarar "Sparas
 *    inte i förhandsvisningen" utan att lämna förhandsvisningen, och appen vägrar den igen.
 * 2. **Ursprunget prövas åt båda hållen.** Appen svarar bara ramens eget fönster från den adress
 *    den laddade, och förhandsvisningen tar bara emot svar från appens ursprung och sitt
 *    föräldrafönster. Svaren skickas aldrig till `*`.
 * 3. **Ramen är avgränsad.** `sandbox` utan rätt att navigera bort, öppna fönster eller skicka
 *    formulär, och förhandsvisningens ursprung får aldrig vara appens eget (då kunde den ta bort
 *    sin egen sandlåda).
 * 4. **Brytaren.** Allt står bakom `NEXT_PUBLIC_KA_PA` (av), samma brytare som dirigentens `KA_PA`.
 *
 * Mellanservern framför förhandsmiljön sätter innehållsreglerna (se
 * `docs/crm/plan-2026-12-04/forhandsram-mellanserver.Caddyfile`). Ren logik utan React, så att
 * `node --test` kan pröva den.
 */

export const MEDDELANDE_FRAGA = "snajp-forhandsram:las";
export const MEDDELANDE_SVAR = "snajp-forhandsram:svar";

/** Svaret på en skrivning, på båda språken. */
export const SPARAS_INTE = { sv: "Sparas inte i förhandsvisningen.", en: "Not saved in the preview." } as const;
export const INTE_TILLATET = { sv: "Förhandsvisningen får inte läsa den här vägen.", en: "The preview may not read this path." } as const;

/** Längst så här länge väntar förhandsvisningen på ett svar. */
export const VANTETID_MS = 20_000;
/** Större svar lämnas inte vidare. */
export const MAX_SVAR_TECKEN = 2_000_000;

const UUID = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}";

/**
 * Vägarna förhandsvisningen får läsa genom ramen. Bara läsningar av det vyerna visar. Aldrig
 * nycklar (`/api/crm/nycklar`), adminens vägar, hjälpen, exporter eller inställningar som bär
 * hemligheter. En ny vy som rättas läggs till här, i `main`, av en människa.
 */
export const LASVAGAR: readonly RegExp[] = [
  /^\/api\/crm\/oversikt$/,
  new RegExp(`^/api/crm/v1/(?:companies|people|deals|tasks|notes|activities|connections)(?:/${UUID}(?:/(?:timeline|threads|meetings|iris|history))?)?$`),
  new RegExp(`^/api/snajp-support/leads/(?:korningar|konversationer|uppgifter|queue|uppfoljningar|samtal)(?:/${UUID})?$`),
  /^\/api\/snajp-support\/(?:kalender|analytics\/weekly|support\/oversikt|usage)$/
];

export type Lasprov = { ok: true; vag: string } | { ok: false; skal: "skrivning" | "inte_vitlistad" | "ogiltig_vag" };

/**
 * Får förhandsvisningen läsa adressen? `adress` är det förhandsvisningen bad om, relativt appen.
 * Metoden prövas först: en skrivning stoppas oavsett väg.
 */
export function provaLasning(metod: string | undefined, adress: string, appensUrsprung: string): Lasprov {
  const m = (metod ?? "GET").toUpperCase();
  if (m !== "GET") return { ok: false, skal: "skrivning" };
  if (typeof adress !== "string" || adress.length > 2000 || /\.\.|%2e|%2f|%5c|\\|\/\//i.test(adress.replace(/^https?:\/\//i, ""))) {
    return { ok: false, skal: "ogiltig_vag" };
  }
  let url: URL;
  try {
    url = new URL(adress, appensUrsprung);
  } catch {
    return { ok: false, skal: "ogiltig_vag" };
  }
  if (url.origin !== appensUrsprung || url.username || url.password) return { ok: false, skal: "ogiltig_vag" };
  if (!LASVAGAR.some((v) => v.test(url.pathname))) return { ok: false, skal: "inte_vitlistad" };
  return { ok: true, vag: `${url.pathname}${url.search}` };
}

/**
 * Förhandsmiljöns ursprung, när adressen är en sådan: https, och ursprunget följer mönstret
 * (`NEXT_PUBLIC_KA_FORHANDS_MONSTER`, ett reguljärt uttryck över hela ursprunget). Aldrig appens
 * eget ursprung. Null annars.
 */
export function forhandsursprung(adress: string | null | undefined, monster: string | undefined, appensUrsprung: string): string | null {
  if (!adress || !monster) return null;
  let url: URL;
  try {
    url = new URL(adress);
  } catch {
    return null;
  }
  if (url.protocol !== "https:" || url.username || url.password) return null;
  if (url.origin === appensUrsprung) return null;
  let regel: RegExp;
  try {
    regel = new RegExp(`^(?:${monster})$`);
  } catch {
    return null;
  }
  return regel.test(url.origin) ? url.origin : null;
}

/** Stämmer avsändarens ursprung exakt? `null` (en sandlåda utan ursprung) godtas aldrig. */
export function provaUrsprung(ursprung: string | null | undefined, vantat: string | null | undefined): boolean {
  return !!ursprung && !!vantat && ursprung !== "null" && ursprung === vantat;
}

export type Fraga = { typ: typeof MEDDELANDE_FRAGA; id: string; metod: string; vag: string };
export type Svar = { typ: typeof MEDDELANDE_SVAR; id: string; status: number; kropp: string };

const arText = (v: unknown, max: number): v is string => typeof v === "string" && v.length > 0 && v.length <= max;

export function arFraga(d: unknown): d is Fraga {
  const x = d as Partial<Fraga> | null;
  return !!x && typeof x === "object" && x.typ === MEDDELANDE_FRAGA && arText(x.id, 80) && arText(x.metod, 10) && arText(x.vag, 2000);
}

export function arSvar(d: unknown): d is Svar {
  const x = d as Partial<Svar> | null;
  return !!x && typeof x === "object" && x.typ === MEDDELANDE_SVAR && arText(x.id, 80) && typeof x.status === "number" && typeof x.kropp === "string";
}

const felkropp = (t: { sv: string; en: string }, kod: string) => JSON.stringify({ detail: t.sv, detail_en: t.en, kod });

/** Ett händelseobjekt från `message`, med det som prövas. */
export type Meddelande = { origin: string; source: unknown; data: unknown };

/**
 * Appens sida: besvarar en fråga från ramen. Allt annat ignoreras tyst: ett annat fönster, ett
 * annat ursprung, en okänd form. En skrivning eller en väg utanför vitlistan får ett nej utan att
 * något läses. `las` gör läsningen med kundens session (appens egen `fetch`), `svara` postar
 * svaret till ramens ursprung, aldrig till `*`.
 */
export async function besvara(
  e: Meddelande,
  ram: {
    fonster: unknown;
    ursprung: string;
    appensUrsprung: string;
    las: (vag: string) => Promise<{ status: number; kropp: string }>;
    svara: (svar: Svar, malursprung: string) => void;
  }
): Promise<"besvarad" | "nekad" | "ignorerad"> {
  if (!ram.fonster || e.source !== ram.fonster || !provaUrsprung(e.origin, ram.ursprung) || !arFraga(e.data)) return "ignorerad";
  const fraga = e.data;
  const prov = provaLasning(fraga.metod, fraga.vag, ram.appensUrsprung);
  if (!prov.ok) {
    const skrivning = prov.skal === "skrivning";
    ram.svara(
      { typ: MEDDELANDE_SVAR, id: fraga.id, status: skrivning ? 403 : 404, kropp: felkropp(skrivning ? SPARAS_INTE : INTE_TILLATET, prov.skal) },
      ram.ursprung
    );
    return "nekad";
  }
  let svar: { status: number; kropp: string };
  try {
    svar = await ram.las(prov.vag);
  } catch {
    svar = { status: 502, kropp: JSON.stringify({ detail: "Läsningen misslyckades.", detail_en: "The read failed." }) };
  }
  const kropp = svar.kropp.length > MAX_SVAR_TECKEN ? JSON.stringify({ detail: "Svaret är för stort.", detail_en: "The response is too large." }) : svar.kropp;
  ram.svara({ typ: MEDDELANDE_SVAR, id: fraga.id, status: svar.kropp.length > MAX_SVAR_TECKEN ? 413 : svar.status, kropp }, ram.ursprung);
  return "besvarad";
}

const jsonSvar = (status: number, kropp: string) => new Response(kropp, { status, headers: { "Content-Type": "application/json" } });

/**
 * Förhandsvisningens sida: en `fetch` mot appens API som frågar ramen runt sig. En skrivning
 * stoppas här, utan att lämna förhandsvisningen. Svar tas bara emot från appens ursprung och
 * föräldrafönstret, med samma id som frågan.
 */
export function skapaRamklient(o: {
  appensUrsprung: string;
  foralder: { postMessage: (data: Fraga, malursprung: string) => void };
  lyssna: (fn: (e: Meddelande) => void) => () => void;
  nyttId?: () => string;
  vantetid?: number;
}) {
  let raknare = 0;
  const nyttId = o.nyttId ?? (() => `${Date.now().toString(36)}-${(raknare += 1)}-${Math.random().toString(36).slice(2, 10)}`);
  return {
    fraga(url: URL, init?: { method?: string }): Promise<Response> {
      const metod = (init?.method ?? "GET").toUpperCase();
      if (metod !== "GET") return Promise.resolve(jsonSvar(403, felkropp(SPARAS_INTE, "skrivning")));
      const prov = provaLasning(metod, `${url.pathname}${url.search}`, o.appensUrsprung);
      if (!prov.ok) return Promise.resolve(jsonSvar(404, felkropp(INTE_TILLATET, prov.skal)));
      const id = nyttId();
      return new Promise((resolve) => {
        const klar = (r: Response) => {
          clearTimeout(timer);
          sluta();
          resolve(r);
        };
        const sluta = o.lyssna((e) => {
          if (e.source !== o.foralder || !provaUrsprung(e.origin, o.appensUrsprung) || !arSvar(e.data) || e.data.id !== id) return;
          klar(jsonSvar(e.data.status, e.data.kropp));
        });
        const timer = setTimeout(() => klar(jsonSvar(504, JSON.stringify({ detail: "Appen svarade inte.", detail_en: "The app did not answer." }))), o.vantetid ?? VANTETID_MS);
        o.foralder.postMessage({ typ: MEDDELANDE_FRAGA, id, metod, vag: prov.vag }, o.appensUrsprung);
      });
    }
  };
}

/** Är brytaren på? `NEXT_PUBLIC_KA_PA` måste vara exakt "1" eller "true". */
export const kaPa = (varde: string | undefined): boolean => varde === "1" || varde === "true";

/** Ramens sandlåda: skript och eget ursprung, inget annat (ingen navigering bort, inga fönster, inga formulär). */
export const RAMENS_SANDLADA = "allow-scripts allow-same-origin";
