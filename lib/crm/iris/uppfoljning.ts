/**
 * Iris uppföljningar i CRM:et (steg 4.7, LU-100 till LU-107): typerna för
 * `GET /api/leads/uppfoljningar` och anropet Skapa uppföljning, som leads-API:t
 * lämnar dem (snajp-support/app/api/leads_uppfoljningar.py).
 *
 * Facken (väntar, skrivs, förfallna, kommande, fel, skickade) härleder backenden
 * ur trådarna, kön och jobbliggaren varje gång listan hämtas, med samma policy som
 * svepet (`fordela`). Ingen regel räknas här: när nästa uppföljning är dags, vad
 * som hoppas över och varför avgör backenden.
 */
import { irisAnrop } from "@/lib/crm/iris/anrop";
import type { Localized } from "@/lib/i18n";

/** En tråd i ett av facken (leads_uppfoljningar._bas plus fackets fält). Fält utan värde kan saknas. */
export type Uppfoljningsrad = {
  prospect_id: string;
  thread_id: string;
  company_name: string | null;
  contact_email: string | null;
  /** Skickade mejl i tråden, det första medräknat. */
  skickade: number;
  senast_skickat: string | null;
  /** Uppföljningens nummer (1 till `av`, kundens högsta antal). */
  nummer: number;
  av: number;
  /** Kommande och förfallna: när nästa uppföljning blir aktuell. */
  nasta?: string;
  /** Kunden har stängt av automatiska uppföljningar för leadets typ. */
  avstangd?: boolean;
  /** Väntar: utkastets köpost, det redigeraren och Godkänn och skicka går mot. */
  queue_item_id?: string | null;
  ko_status?: string | null;
  subject?: string | null;
  body?: string;
  message_id?: string | null;
  /** Det senaste jobbet föll, med skälet. */
  fel?: string;
};

/** En uppföljning som gått ut de senaste 30 dagarna (`skickade_uppfoljningar`). */
export type SkickadUppfoljning = {
  message_id: string;
  thread_id: string;
  prospect_id: string;
  company_name: string | null;
  contact_email: string | null;
  subject: string | null;
  body: string;
  skickat_at: string;
  nummer: number;
  av: number;
  svarat: boolean;
};

export type Uppfoljningar = {
  vantar: Uppfoljningsrad[];
  skrivs: Uppfoljningsrad[];
  forfallna: Uppfoljningsrad[];
  kommande: Uppfoljningsrad[];
  /** Alla uppföljningar är skickade och ingen har svarat: Iris hör inte av sig mer. Saknas i en äldre backend. */
  inget_svar?: Uppfoljningsrad[];
  fel: Uppfoljningsrad[];
  skickade: SkickadUppfoljning[];
  /** Svepet går i miljön (förfallna skrivs av sig själva), annars bara på begäran. */
  automatiskt: boolean;
};

/** Svaret på Skapa uppföljning (202): antalet jobb, och de som hoppades över per skäl. */
export type Skapasvar = { count: number; hoppade?: Record<string, string[]> };

export const hamtaUppfoljningar = () => irisAnrop<Uppfoljningar>("/leads/uppfoljningar");

/** Skapa uppföljning för de markerade leadsen (högst 200 per anrop, backendens gräns). */
export const skapaUppfoljningar = (prospektIds: string[]) =>
  irisAnrop<Skapasvar>("/leads/uppfoljningar/skapa", { method: "POST", body: JSON.stringify({ prospect_ids: prospektIds }) });

/** Högst så här många leads per anrop till Skapa uppföljning (`SkapaRequest.prospect_ids`, max_length). */
export const SKAPA_TAK = 200;

/** "Uppföljning 1 av 2". Har kunden sänkt antalet efteråt räknas de som redan gått ut med. */
export function nummertext(r: { nummer: number; av: number }, text: (v: Localized) => string): string {
  const n = r.nummer;
  if (n < 1) return text({ sv: "Bara första mejlet", en: "First email only" });
  const av = Math.max(r.av, n);
  return text({ sv: `Uppföljning ${n} av ${av}`, en: `Follow-up ${n} of ${av}` });
}

/** "tors 27 nov.": en uppföljning blir aktuell en dag, inte ett klockslag (svepet går varje timme). */
export function uppfoljningsdag(iso: string, locale: "sv" | "en"): string {
  return new Date(iso).toLocaleDateString(locale === "en" ? "en-GB" : "sv-SE", { weekday: "short", day: "numeric", month: "short", timeZone: "Europe/Stockholm" });
}
