/**
 * Affärer och deras steg, som API:t lämnar dem (`/api/crm/v1/deals`,
 * `/deal-stages`, `/deals/board`; docs/crm/API.md).
 */
import type { Localized } from "@/lib/i18n";

export type Stegtyp = "open" | "won" | "lost";

/** Varför en affär förlorades, ur API:ts lista (`lost_reason_code`). Fritexten `lost_reason` står bredvid. */
export type Forlustorsak = "price" | "competitor" | "timing" | "no_need" | "no_budget" | "no_response" | "other";

export const FORLUSTORSAKER: Record<Forlustorsak, Localized> = {
  price: { sv: "Priset", en: "Price" },
  competitor: { sv: "Valde en konkurrent", en: "Chose a competitor" },
  timing: { sv: "Fel tidpunkt", en: "Wrong timing" },
  no_need: { sv: "Inget behov", en: "No need" },
  no_budget: { sv: "Ingen budget", en: "No budget" },
  no_response: { sv: "Inget svar", en: "No response" },
  other: { sv: "Annat", en: "Other" }
};

export type Affarssteg = {
  id: string;
  name: string;
  position: number;
  /** Stegets egen sannolikhet i procent. Affären får den om den inte har en egen. */
  probability: number;
  type: Stegtyp;
  color: string | null;
};

export type Affar = {
  id: string;
  name: string | null;
  company_id: string | null;
  person_id: string | null;
  stage_id: string | null;
  /** Hela kronor (eller hela enheter av `currency`). */
  amount: number | null;
  currency: string | null;
  probability: number | null;
  expected_close_date: string | null;
  closed_at: string | null;
  lost_reason: string | null;
  lost_reason_code?: Forlustorsak | null;
  owner: string | null;
  position: number | null;
  created_at: string | null;
  updated_at: string | null;
  deleted_at: string | null;
  purge_at?: string | null;
};

/** Ett steg på tavlan: steget, dess affärer i tavlans ordning, antal och summa. */
export type Tavelsteg = Affarssteg & {
  deals: Affar[];
  count: number;
  amount_total: number;
  amount_by_currency: Record<string, number>;
};

export type Tavla = { stages: Tavelsteg[] };

/**
 * Steg som inte står som kolumn på tavlan (Sebbes beslut 2026-12-04): Kvalificerad, Förhandling och
 * det vunna steget. Nya arbetsytor får inte Kvalificerad och Förhandling alls (objekt.STANDARDSTEG),
 * men äldre arbetsytor har dem kvar, och ett vunnet steg måste finnas (det är så en affär avslutas).
 *
 * En kolumn med affärer i visas ändå: annars gick affärerna inte att nå. Den försvinner när den
 * sista affären flyttats ur den. `count` ska vara stegets hela antal, inte en söknings träffar.
 */
const DOLDA_STEGNAMN = new Set(["kvalificerad", "förhandling", "qualified", "negotiation"]);
export function doljsPaTavlan(steg: Pick<Tavelsteg, "name" | "type" | "count">): boolean {
  if (steg.count > 0) return false;
  return steg.type === "won" || DOLDA_STEGNAMN.has((steg.name ?? "").trim().toLocaleLowerCase("sv"));
}

export const STEGTYPER: Record<Stegtyp, Localized> = {
  open: { sv: "Öppen", en: "Open" },
  won: { sv: "Vunnen", en: "Won" },
  lost: { sv: "Förlorad", en: "Lost" }
};

/** `120000` blir `120 000 kr`. Annan valuta än SEK skrivs med sin kod. */
export function belopp(varde: number | null, valuta: string | null, sprak: "sv" | "en"): string | null {
  if (varde == null) return null;
  return new Intl.NumberFormat(sprak === "sv" ? "sv-SE" : "en-GB", {
    style: "currency",
    currency: valuta || "SEK",
    maximumFractionDigits: 0
  }).format(varde);
}

/** Summan per valuta som en rad: `1 240 000 kr` eller `1 240 000 kr + 12 000 €`. */
export function summa(perValuta: Record<string, number>, sprak: "sv" | "en"): string {
  const delar = Object.entries(perValuta)
    .filter(([, v]) => v > 0)
    .sort(([a], [b]) => (a === "SEK" ? -1 : b === "SEK" ? 1 : a.localeCompare(b)))
    .map(([valuta, v]) => belopp(v, valuta, sprak));
  return delar.length ? delar.join(" + ") : (belopp(0, "SEK", sprak) ?? "0");
}

/** Affärens sannolikhet: dess egen, annars stegets. */
export const sannolikhet = (a: Affar, steg: Affarssteg | undefined): number | null => a.probability ?? steg?.probability ?? null;
