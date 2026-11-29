/**
 * Kundens önskemål till sin agent (`/agent/onskemal/{agent}`, IN-061 till IN-063
 * och IN-108), som anropen `Forhandsgranskning` tar emot. Backenden:
 * snajp-support/app/api/leads.py (hamta_onskemal, forhandsgranska_onskemal,
 * spara_onskemal, aterstall_onskemal) och app/leads/onskemal.py.
 */
import { installningsAnrop } from "@/lib/crm/iris/installningar";

/** En ändring i förhandsgranskningen: vad som läggs till, ersätts eller tas bort, och varför. */
export type Andring = { typ: "lagg_till" | "ersatt" | "ta_bort"; befintlig?: string; ny?: string; skal?: string };
/** Förhandsgranskningen: dokumentet som det blir, och ändringarna. Inget är sparat. */
export type Bakning = { dokument: string; andringar: Andring[]; sammanfattning?: string; varning?: string };
/** En sparad version. `feedback` är det kunden skrev (eller "Återställd version från ..."). */
export type Version = { id: string; created_at: string | null; content: string; feedback: string };
export type Dokumentlage = { dokument: string; max_tecken: number; historik: Version[] };

/** Det `Forhandsgranskning` behöver: läsa, förhandsgranska, spara det godkända och återställa en version. */
export type Forhandsgranskningsanrop = {
  hamta: () => Promise<Dokumentlage>;
  forhandsgranska: (feedback: string) => Promise<Bakning>;
  spara: (feedback: string, dokument: string) => Promise<unknown>;
  aterstall: (id: string) => Promise<unknown>;
};

/** Anropen för en agents önskemål: `leads` (Iris) eller `support` (supportagenten). */
export function onskemalAnrop(agent: "leads" | "support"): Forhandsgranskningsanrop {
  const bas = `/agent/onskemal/${agent}`;
  return {
    hamta: () => installningsAnrop<Dokumentlage>(bas),
    forhandsgranska: (feedback) => installningsAnrop<Bakning>(`${bas}/forhandsgranska`, { method: "POST", body: JSON.stringify({ feedback }) }),
    spara: (feedback, dokument) => installningsAnrop(bas, { method: "PUT", body: JSON.stringify({ feedback, dokument }) }),
    aterstall: (id) => installningsAnrop(`${bas}/aterstall/${encodeURIComponent(id)}`, { method: "POST" })
  };
}
