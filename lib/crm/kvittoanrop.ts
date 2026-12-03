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

/** Proxyns 503 `{ offline, error }`: motorn svarar inte. Proxyns `error` är bara svensk och visas inte. */
const MOTORN_SVARAR_INTE: Localized = {
  sv: "Kvittohanteraren når inte sin motor just nu. Den brukar vara tillbaka inom en minut. Vänta en stund och försök igen.",
  en: "Receipts cannot reach its engine right now. It is usually back within a minute. Wait a moment and try again."
};
/** Proxyns 404 `{ error: "Hittades inte." }`: produkten saknas, eller vägen finns inte. */
const HITTADES_INTE: Localized = { sv: "Hittades inte.", en: "Not found." };

/** `detail` med båda språken (`meddelande` svensk, `message` engelsk), som kundbesökets spärr (kvittosparr.ts). */
function tvasprakig(d: unknown): Localized | null {
  if (!d || typeof d !== "object" || Array.isArray(d)) return null;
  const { meddelande, message } = d as { meddelande?: unknown; message?: unknown };
  return typeof meddelande === "string" && typeof message === "string" ? { sv: meddelande, en: message } : null;
}

/**
 * Ett felsvar som `CrmFel`. Proxyns koder översatta (felkoder.ts), `detail` med båda språken
 * på sina språk, backendens övriga text som den står. Proxyns `error` är bara svensk och visas
 * aldrig: i stället en egen text för 503 och 404, annars reservtexten.
 */
export function kvittofel(status: number, kropp: unknown): CrmFel {
  const k = (kropp && typeof kropp === "object" ? kropp : {}) as { detail?: unknown; kod?: unknown; offline?: unknown };
  const kod = typeof k.kod === "string" ? k.kod : null;
  const bada = tvasprakig(k.detail);
  const egen = bada ? null : detaljtext(k.detail);
  const text: Localized =
    kod && PROXYKODER[kod]
      ? PROXYKODER[kod]
      : (bada ??
        (egen
          ? { sv: egen, en: egen }
          : k.offline === true || status === 503
            ? MOTORN_SVARAR_INTE
            : status === 404
              ? HITTADES_INTE
              : { sv: `Anropet gick inte igenom (HTTP ${status}).`, en: `The request failed (HTTP ${status}).` }));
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

/**
 * Arbetsytan som det sparade läget hör till: kundbesökets slug, annars arbetsytans namn (samma
 * nyckel som kunskapsbasens uppladdning, KunskapsbasSektion.tsx). sessionStorage delas av alla
 * arbetsytor i fliken, så utan den följer en skanning eller ett utfall med till en annan kund.
 */
export function kvittoArbetsyta(d: { impersonation?: { slug: string } | null; workspaceName?: string | null }): string {
  return d.impersonation?.slug ?? d.workspaceName ?? "";
}

/**
 * Den pågående skanningens jobb-id per arbetsyta (KV-23). Nyckeln bär arbetsytan, så en
 * skanning som startats i dagens kvittoyta (utan arbetsyta i nyckeln) följs inte här.
 */
const SKANNINGSNYCKEL = "snajp:kvittoskanning";

export function minnsSkanning(arbetsyta: string, jobbId: string | null) {
  try {
    if (jobbId) window.sessionStorage.setItem(`${SKANNINGSNYCKEL}:${arbetsyta}`, jobbId);
    else window.sessionStorage.removeItem(`${SKANNINGSNYCKEL}:${arbetsyta}`);
  } catch {
    // Blockerad lagring: förloppet visas ändå, bara inte efter en omladdning.
  }
}

export function mindSkanning(arbetsyta: string): string | null {
  try {
    return window.sessionStorage.getItem(`${SKANNINGSNYCKEL}:${arbetsyta}`);
  } catch {
    return null;
  }
}

/** Senaste uppladdningens utfall per arbetsyta, så att det finns kvar efter en omladdning (CLAUDE.md, förlopp och utfall). */
const UPPLADDNINGSNYCKEL = "snajp:kvittouppladdning";

export function sparaUppladdning<T>(arbetsyta: string, utfall: T | null) {
  try {
    if (utfall) window.sessionStorage.setItem(`${UPPLADDNINGSNYCKEL}:${arbetsyta}`, JSON.stringify(utfall));
    else window.sessionStorage.removeItem(`${UPPLADDNINGSNYCKEL}:${arbetsyta}`);
  } catch {
    // Utan lagring står utfallet kvar tills sidan laddas om.
  }
}

export function lasUppladdning<T>(arbetsyta: string): T | null {
  try {
    return JSON.parse(window.sessionStorage.getItem(`${UPPLADDNINGSNYCKEL}:${arbetsyta}`) ?? "null") as T | null;
  } catch {
    return null;
  }
}
