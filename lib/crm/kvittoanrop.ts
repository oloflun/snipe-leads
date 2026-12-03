/**
 * Kvitton i CRM:et (steg 5.13): anropen mot kvittomotorn, genom samma grindade proxy
 * som dagens kvittoyta (`/api/snajp-support/kvitton/...`, KV-04). Proxyn svarar 404
 * "Hittades inte." för den som inte har produkten, och 503 `{ offline, error }` när
 * motorn inte svarar; backenden `{ detail }` med svensk text. Felen kommer som `CrmFel`,
 * så att CRM:ets `Felruta` visar dem som i de andra vyerna.
 *
 * Uppladdningen är multipart och exporten en fil: de går förbi JSON-vägen men genom
 * samma `fetch`, så att förhandsvisningen svarar på dem och inget anrop lämnar den.
 */
import { CrmFel } from "@/lib/crm/api";
import { PROXYKODER } from "@/lib/crm/felkoder";
import { exportfilnamn, type Riktning } from "@/lib/crm/kvitton";
import type { Localized } from "@/lib/i18n";

export const KVITTO_BAS = "/api/snajp-support/kvitton";

function detaljtext(d: unknown): string | null {
  if (typeof d === "string") return d;
  if (Array.isArray(d)) {
    const delar = d.map((x) => (x && typeof x === "object" && "msg" in x ? String((x as { msg: unknown }).msg) : String(x))).filter(Boolean);
    return delar.length ? delar.join("; ") : null;
  }
  if (d && typeof d === "object") {
    const m = (d as { meddelande?: unknown; message?: unknown }).meddelande ?? (d as { message?: unknown }).message;
    return typeof m === "string" ? m : null;
  }
  return null;
}

/** Ett felsvar som `CrmFel`: backendens och proxyns text som den står, proxyns koder översatta. */
export function kvittofel(status: number, kropp: unknown): CrmFel {
  const k = (kropp && typeof kropp === "object" ? kropp : {}) as { detail?: unknown; error?: unknown; kod?: unknown };
  const kod = typeof k.kod === "string" ? k.kod : null;
  const egen = detaljtext(k.detail) ?? (typeof k.error === "string" ? k.error : null);
  const text: Localized = kod && PROXYKODER[kod] ? PROXYKODER[kod] : egen ? { sv: egen, en: egen } : { sv: `Anropet gick inte igenom (HTTP ${status}).`, en: `The request failed (HTTP ${status}).` };
  return new CrmFel(text, status, kod);
}

/** `vag` efter `/kvitton`: `""`, `/mejlkonto`, `/{id}/godkann`. Kastar `CrmFel` vid felstatus. */
export async function kvittoAnrop<T>(vag: string, init?: RequestInit): Promise<T> {
  const json = init?.body != null && !(init.body instanceof FormData);
  const svar = await fetch(`${KVITTO_BAS}${vag}`, {
    cache: "no-store",
    ...init,
    headers: json ? { "Content-Type": "application/json", ...init?.headers } : init?.headers
  });
  if (svar.status === 204) return null as T;
  const kropp = (await svar.json().catch(() => null)) as unknown;
  if (!svar.ok) throw kvittofel(svar.status, kropp);
  return kropp as T;
}

/** En fil in (KV-26, KV-27): multipart `fil`, och `riktning=intakt` för en kundfaktura. */
export function laddaUppFil(fil: File, riktning: Riktning) {
  const kropp = new FormData();
  kropp.append("fil", fil);
  if (riktning === "intakt") kropp.append("riktning", "intakt");
  return kvittoAnrop<{ underlag?: unknown; status?: string; brister?: string[] }>("/underlag", { method: "POST", body: kropp });
}

/**
 * Periodens CSV (KV-29): hämtad och sparad som fil i webbläsaren, med backendens filnamn.
 * Inte en länk: en länk går förbi förhandsvisningens svar och når den riktiga backenden.
 */
export async function laddaNerExport(fran: string, till: string): Promise<void> {
  const svar = await fetch(`${KVITTO_BAS}/export.csv?fran=${encodeURIComponent(fran)}&till=${encodeURIComponent(till)}`, { cache: "no-store" });
  if (!svar.ok) throw kvittofel(svar.status, await svar.json().catch(() => null));
  const blob = await svar.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = exportfilnamn(svar.headers.get("Content-Disposition"), fran, till);
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** Den pågående skanningens jobb-id, samma nyckel som dagens kvittoyta: en skanning startad där följs här (KV-23). */
const SKANNINGSNYCKEL = "snajp:kvittoskanning";

export function minnsSkanning(jobbId: string | null) {
  try {
    if (jobbId) window.sessionStorage.setItem(SKANNINGSNYCKEL, jobbId);
    else window.sessionStorage.removeItem(SKANNINGSNYCKEL);
  } catch {
    // Blockerad lagring: förloppet visas ändå, bara inte efter en omladdning.
  }
}

export function mindSkanning(): string | null {
  try {
    return window.sessionStorage.getItem(SKANNINGSNYCKEL);
  } catch {
    return null;
  }
}

/** Senaste uppladdningens utfall, så att det finns kvar efter en omladdning (CLAUDE.md, förlopp och utfall). */
const UPPLADDNINGSNYCKEL = "snajp:kvittouppladdning";

export function sparaUppladdning<T>(utfall: T | null) {
  try {
    if (utfall) window.sessionStorage.setItem(UPPLADDNINGSNYCKEL, JSON.stringify(utfall));
    else window.sessionStorage.removeItem(UPPLADDNINGSNYCKEL);
  } catch {
    // Utan lagring står utfallet kvar tills sidan laddas om.
  }
}

export function lasUppladdning<T>(): T | null {
  try {
    return JSON.parse(window.sessionStorage.getItem(UPPLADDNINGSNYCKEL) ?? "null") as T | null;
  } catch {
    return null;
  }
}
