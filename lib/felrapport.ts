/**
 * Varje fel når Snajp direkt (Antons beställning 2026-11-30,
 * docs/crm/HANDOFF-2026-11-30-TILL-SEBBE.md § 2.3).
 *
 * Webbens del: felgränserna och oväntade svar på anrop från webbläsaren
 * rapporteras till `/api/felrapport`, som skickar dem vidare till backenden
 * (snajp-support/app/felrapport.py). Där blir felet ett plattformsärende och
 * ett prioriterat mejl, avdubblat så att samma fel ger ett ärende.
 *
 * Rapporten bär felets yttre form och ingenting annat: källan, felkoden,
 * metoden, SÖKVÄGEN utan frågesträng och med id:n utbytta mot `:id`, och
 * backendens referens. Aldrig en kropp, ett felmeddelande eller en adress med
 * frågesträng: de kan bära kunddata.
 *
 * Användaren ser `FELBESKED`: att något verkar ha gått fel och att supporten
 * åtgärdar det. Inga koder i texten.
 */
import type { Localized } from "@/lib/i18n";

/** Beskedet till användaren, i ytans egen form (Antons lydelse). */
export const FELBESKED: Localized = {
  sv: "Något verkar ha gått fel. Vi har skickat det till vår support, som åtgärdar det så snart som möjligt.",
  en: "Something seems to have gone wrong. We have sent it to our support team, who will fix it as soon as possible."
};

/** Rubriken över beskedet. */
export const FELRUBRIK: Localized = { sv: "Något gick fel", en: "Something went wrong" };

/**
 * Svar som hör till det vanliga flödet och inte är fel hos oss: utloggad (401),
 * saknad rätt eller tillägg (403), en post som inte finns (404), en krock (409),
 * ett formulärfel (422) och en gräns som nåtts (429). Vyn visar dem själv.
 */
export const VANTADE_SVAR: ReadonlySet<number> = new Set([401, 403, 404, 409, 422, 429]);

/** Ska svaret rapporteras? Alla 5xx, och varje 4xx som inte är väntat. */
export function skaRapporteras(status: number): boolean {
  if (!Number.isInteger(status)) return false;
  if (status >= 500 && status <= 599) return true;
  return status >= 400 && status <= 499 && !VANTADE_SVAR.has(status);
}

const UUID = /[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/gi;
const LANGT_ID = /(?<=\/)(?:\d+|[0-9a-f]{16,}|[A-Za-z0-9_-]{24,})(?=\/|$)/gi;

/**
 * Sökvägen utan värd, frågesträng och fragment, med id:n utbytta mot `:id`.
 * Ett id i vägen är en kunds lead, körning eller ärende; det behövs inte för
 * att hitta felet, och utan det blir samma fel på två poster samma fel.
 * Samma regel som backendens `felrapport.ren_vag`.
 */
export function renVag(adress: string | null | undefined): string {
  let vag = String(adress ?? "").trim();
  const protokoll = vag.match(/^[a-z][a-z0-9+.-]*:\/\/[^/]*/i);
  if (protokoll) vag = vag.slice(protokoll[0].length);
  vag = vag.split("?")[0].split("#")[0];
  if (!vag.startsWith("/") || vag.startsWith("//") || /\s/.test(vag)) return "/";
  return vag.replace(UUID, ":id").replace(LANGT_ID, ":id").slice(0, 200) || "/";
}

export type Felrapport = {
  /** Felkoden, eller null för en felgräns (felet uppstod när vyn ritades). */
  kod: number | null;
  /** Adressen eller sökvägen där felet uppstod. Tvättas med `renVag`. */
  vag: string;
  metod?: string | null;
  /** Backendens `referens` ur felsvaret, eller Nexts `digest`. */
  referens?: string | null;
  feltyp: "felgrans" | "fetch";
  /**
   * Felgränsens felklass (`error.name`, t.ex. ChunkLoadError eller TypeError), aldrig
   * meddelandet: klassen säger vad som föll utan att bära text ur sidan. Utan den gick
   * F-REMR och F-ET9N (2026-12-08) inte att följa upp.
   */
  felnamn?: string | null;
  /**
   * Kraschens spår i fast form (`sparUrFel`): en rad per ram, innerst först,
   * `fil:rad[:kolumn] funktion`. Tvättas med `renSpar`.
   */
  spar?: string | null;
};

/** En felklass är ett namn som `TypeError`: bokstäver, siffror och understreck. */
const FELNAMN = /^[A-Za-z][A-Za-z0-9_]{0,39}$/;

/**
 * Så många ramar av spåret följer med, innerst först. Platsen där felet
 * uppstod och vägen dit räcker för att hitta det; resten är ramverket.
 */
export const SPARRADER = 8;

/**
 * Ett filnamn i spåret: vår egen kods fil, med en kodfils ändelse. Aldrig en
 * värd (en kunds egen domän), aldrig `..` eller en rotad sökväg. En backendram
 * får bära sin väg inom appen (`app/leads/korning.py`), webbens bara namnet.
 */
const SPARFIL = /^(?!.*\.\.)(?!.*\/\/)[A-Za-z0-9_][A-Za-z0-9_.\-/]{0,79}\.(?:py|js|mjs|cjs|jsx|ts|tsx)$/;
/** Ett funktionsnamn som `Object.ladda` eller `<module>`, eller `?` när ramen saknar namn. */
const SPARFUNKTION = /^(?:\?|[A-Za-z_$<][A-Za-z0-9_$.<>]{0,99})$/;
const SPARRAD = /^([^\s:]+):(\d{1,7})(?::(\d{1,7}))? (\S+)$/;

/**
 * Spåret i fast form, eller null när inget av det håller. Varje rad prövas för
 * sig: filnamn, rad, kanske kolumn, och funktionsnamn. En rad som inte håller
 * stryks hel, så att text ur ett felmeddelande aldrig kan smita med.
 * Samma regel som backendens `felrapport.ren_spar`.
 */
export function renSpar(text: string | null | undefined): string | null {
  const rader: string[] = [];
  for (const rad of String(text ?? "").split("\n")) {
    const m = rad.trim().match(SPARRAD);
    if (!m || !SPARFIL.test(m[1]) || !SPARFUNKTION.test(m[4])) continue;
    rader.push(`${m[1]}:${Number(m[2])}${m[3] ? `:${Number(m[3])}` : ""} ${m[4]}`);
    if (rader.length >= SPARRADER) break;
  }
  return rader.length ? rader.join("\n") : null;
}

/** `adress:rad[:kolumn]` till filnamnet (utan värd, mapp, frågesträng och fragment), rad och kolumn. */
function plats(text: string): string | null {
  const m = text.trim().match(/^(.*?):(\d{1,7})(?::(\d{1,7}))?$/);
  if (!m) return null;
  const fil = m[1].split("?")[0].split("#")[0].split(/[\\/]/).pop() ?? "";
  if (!SPARFIL.test(fil)) return null;
  return `${fil}:${Number(m[2])}${m[3] ? `:${Number(m[3])}` : ""}`;
}

/** Ett funktionsnamn ur en ram, eller `?`: `async`, `new` och `[as x]` tas bort. */
function funktion(text: string): string {
  const namn = text.replace(/^(?:async\s+)?(?:new\s+)?/, "").replace(/\s*\[as [^\]]*\]$/, "").trim();
  return namn && SPARFUNKTION.test(namn) ? namn : "?";
}

/**
 * Kraschens spår ur ett fel: filnamn, funktionsnamn och rader, innerst först,
 * aldrig felmeddelandets text. Meddelandet tas bort ur `stack` innan raderna
 * läses, och varje rad måste sedan se ut som en ram (Chromiums `at f (adress)`
 * eller Firefox och Safaris `f@adress`). Filnamnet är bara namnet: adressens
 * värd kan vara en kunds egen domän. Kastar aldrig.
 */
export function sparUrFel(fel: unknown): string | null {
  try {
    if (typeof fel !== "object" || fel === null) return null;
    const { stack, message } = fel as { stack?: unknown; message?: unknown };
    if (typeof stack !== "string" || !stack) return null;
    let text = stack;
    if (typeof message === "string" && message) text = text.split(message).join(" ");
    const rader: string[] = [];
    for (const rad of text.split("\n")) {
      const r = rad.trim();
      let ram: string | null = null;
      if (r.startsWith("at ")) {
        const resten = r.slice(3);
        const m = resten.match(/^(.*?) \((.*)\)$/);
        const p = plats(m ? m[2] : resten);
        if (p) ram = `${p} ${m ? funktion(m[1]) : "?"}`;
      } else if (r.includes("@")) {
        const vid = r.indexOf("@");
        const p = plats(r.slice(vid + 1));
        if (p) ram = `${p} ${funktion(r.slice(0, vid))}`;
      }
      if (ram) rader.push(ram);
      if (rader.length >= SPARRADER) break;
    }
    return renSpar(rader.join("\n"));
  } catch {
    return null;
  }
}

/**
 * Brytaren för kraschens spår (`GRANSKARE_PA`, av som standard). Läses på
 * servern: webbläsaren skickar spåret, och `/api/felrapport` och
 * `instrumentation.ts` släpper det vidare till backenden bara när den är på.
 */
export function granskarePa(miljo?: Record<string, string | undefined>): boolean {
  const env = miljo ?? (typeof process !== "undefined" ? process.env : {});
  return ["1", "true", "ja", "on", "yes"].includes(String(env.GRANSKARE_PA ?? "").trim().toLowerCase());
}

/** Rapportens kropp som `/api/felrapport` tar emot, eller null om den inte ska skickas. */
export function rapportkropp(f: Felrapport): Record<string, string | number> | null {
  const vag = renVag(f.vag);
  // Rapportvägens egna fel rapporteras aldrig: det blir annars en ring.
  if (vag.startsWith("/api/felrapport")) return null;
  const kropp: Record<string, string | number> = { vag, feltyp: f.feltyp };
  if (typeof f.kod === "number" && f.kod >= 400 && f.kod <= 599) kropp.kod = f.kod;
  const metod = String(f.metod ?? "").toUpperCase();
  if (["GET", "POST", "PUT", "PATCH", "DELETE"].includes(metod)) kropp.metod = metod;
  const referens = String(f.referens ?? "").replace(/[^A-Za-z0-9_.:-]/g, "").slice(0, 64);
  if (referens) kropp.referens = referens;
  const felnamn = String(f.felnamn ?? "");
  if (f.feltyp === "felgrans" && FELNAMN.test(felnamn) && felnamn !== "Error") kropp.felnamn = felnamn;
  const spar = renSpar(f.spar);
  if (spar) kropp.spar = spar;
  return kropp;
}

/** Så länge räknas samma fel som redan rapporterat från den här fliken. */
export const RAPPORTFONSTER_MS = 10 * 60_000;
/** Högst så här många rapporter per flik och fönster: en vy som faller i en slinga ska inte dränka rapportvägen. */
export const RAPPORTTAK = 10;

const skickade = new Map<string, number>();

/** Får rapporten skickas nu? Samma fel en gång per fönster, och högst `RAPPORTTAK` olika. */
export function farSkickas(nyckel: string, nu: number, minne: Map<string, number> = skickade): boolean {
  for (const [k, tid] of minne) if (nu - tid >= RAPPORTFONSTER_MS) minne.delete(k);
  if (minne.has(nyckel) || minne.size >= RAPPORTTAK) return false;
  minne.set(nyckel, nu);
  return true;
}

/**
 * Skickar felet till Snajp. Väntar inte på svaret, kastar aldrig och gör
 * ingenting på servern: felet är redan visat för användaren, och rapporten får
 * inte bli ett nytt fel.
 */
export function rapporteraFel(f: Felrapport): void {
  try {
    if (typeof window === "undefined") return;
    const kropp = rapportkropp(f);
    if (!kropp) return;
    const nyckel = `${kropp.feltyp}|${kropp.kod ?? ""}|${kropp.metod ?? ""}|${kropp.vag}`;
    if (!farSkickas(nyckel, Date.now())) return;
    void window
      .fetch("/api/felrapport", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(kropp),
        keepalive: true,
        cache: "no-store"
      })
      .catch(() => undefined);
  } catch {
    // Rapporten får aldrig fälla sidan.
  }
}
