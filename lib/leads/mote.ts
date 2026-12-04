import type { Localized } from "@/lib/i18n";

/**
 * Mötet som post (planen 2026-12-04, del E). Kontraktet står i
 * snajp-support/app/api/leads_konversationer.py (`mote_ut`) och lägena i
 * migration 179. Mötet blir bekräftat bara genom snajp-support/app/leads/moten.py
 * (INV-MOTE-002); vyerna visar det, de avgör det aldrig.
 */

export type MotesLage =
  | "forhandlas"
  | "bekraftad"
  | "inbjuden"
  | "accepterad"
  | "ombokas"
  | "avbokad"
  | "genomford"
  | "uteblev"
  | "utan_tid";

export type MotesForm = "teams" | "meet" | "telefon" | "besok" | "lank" | "oklar";

export type Mote = {
  id: string;
  lage: MotesLage;
  start: string | null;
  slut: string | null;
  tidszon: string;
  form: MotesForm;
  deltagare_namn: string | null;
  bekraftat_genom: string | null;
  /** Etiketten "Tid förhandlas": ett läge systemet visar, inget steg. */
  tid_forhandlas: boolean;
};

/** Lägen där mötet räknas som bokat. Speglar moten.BOKADE. */
export const BOKADE_LAGEN: readonly MotesLage[] = ["bekraftad", "inbjuden", "accepterad", "genomford"];

export const TID_FORHANDLAS: Localized = { sv: "Tid förhandlas", en: "Time being agreed" };

export const MOTES_LAGE: Record<MotesLage, Localized> = {
  forhandlas: TID_FORHANDLAS,
  bekraftad: { sv: "Bekräftat", en: "Confirmed" },
  inbjuden: { sv: "Inbjudan skickad", en: "Invitation sent" },
  accepterad: { sv: "Accepterat", en: "Accepted" },
  ombokas: { sv: "Ombokas", en: "Being rescheduled" },
  avbokad: { sv: "Avbokat", en: "Cancelled" },
  genomford: { sv: "Genomfört", en: "Held" },
  uteblev: { sv: "Uteblev", en: "No-show" },
  utan_tid: { sv: "Utan tid", en: "No time set" }
};

export const MOTES_FORM: Record<MotesForm, Localized> = {
  teams: { sv: "Teams", en: "Teams" },
  meet: { sv: "Google Meet", en: "Google Meet" },
  telefon: { sv: "Telefon", en: "Phone" },
  besok: { sv: "Besök", en: "In person" },
  lank: { sv: "Länk", en: "Link" },
  oklar: { sv: "Form inte bestämd", en: "Format not set" }
};

export function arBokat(mote: Mote | null | undefined): boolean {
  return !!mote && BOKADE_LAGEN.includes(mote.lage);
}

/**
 * Mötets tid i mötets egen tidszon: "tis 8 dec 09:30–10:00" eller
 * "Tue 8 Dec 09:30–10:00". Null när mötet saknar tid.
 */
export function moteTid(mote: Pick<Mote, "start" | "slut" | "tidszon"> | null | undefined, locale: "sv" | "en"): string | null {
  if (!mote?.start) return null;
  const start = new Date(mote.start);
  if (Number.isNaN(start.getTime())) return null;
  const sprak = locale === "en" ? "en-GB" : "sv-SE";
  const zon = mote.tidszon || "Europe/Stockholm";
  const dag = new Intl.DateTimeFormat(sprak, { weekday: "short", day: "numeric", month: "short", timeZone: zon })
    .format(start)
    .replace(/\./g, "");
  const klocka = (d: Date) =>
    new Intl.DateTimeFormat(sprak, { hour: "2-digit", minute: "2-digit", hour12: false, timeZone: zon }).format(d);
  const slut = mote.slut ? new Date(mote.slut) : null;
  return slut && !Number.isNaN(slut.getTime()) ? `${dag} ${klocka(start)}–${klocka(slut)}` : `${dag} ${klocka(start)}`;
}

/**
 * Talet Möten bokade med de äldre utan tid som delsiffra (del E steg 13). Med delsiffran står den
 * ensam: raden ryms då på två rader också på telefon, där kortets rad annars klipptes (granskningen
 * i bild av del E, 2026-12-04). Utan möten utan tid står kortets egen rad.
 */
export function motenRad(
  utanTid: number | undefined,
  annars: Localized,
  tal: (n: number) => string = String
): Localized {
  if (!utanTid) return annars;
  return {
    sv: `varav ${tal(utanTid)} utan tid`,
    en: `${tal(utanTid)} without a time`
  };
}

/** En konversation med sitt möte, som `GET /leads/konversationer` lämnar den (Konversationsrad). */
export type Motesrad = {
  thread_id: string;
  company_name: string | null;
  contact_name: string | null;
  steg: string;
  mote?: Mote | null;
};

/**
 * Det Väntar på dig visar om mötena (planen 2026-12-04, del H steg 4 och del E steg 15): de
 * närmaste bokade mötena inom `dagar` (ett pågående möte står kvar tills det slutat), och trådarna
 * i Möte bokat utan bekräftad tid, som en människa ska ange tid för. Samma urval som delsiffran i
 * Möten bokade (konversationernas `moten_utan_tid`).
 */
export function vantandeMoten(
  rader: readonly Motesrad[],
  nu: number,
  dagar = 7,
  max: { moten: number; utanTid: number } = { moten: 3, utanTid: 2 }
): { moten: Motesrad[]; utanTid: Motesrad[] } {
  const grans = nu + dagar * 864e5;
  const moten = rader
    .filter((r) => arBokat(r.mote) && r.mote?.start)
    .filter((r) => Date.parse(r.mote!.slut ?? r.mote!.start!) >= nu && Date.parse(r.mote!.start!) <= grans)
    .sort((a, b) => Date.parse(a.mote!.start!) - Date.parse(b.mote!.start!))
    .slice(0, max.moten);
  const utanTid = rader.filter((r) => r.steg === "mote" && !arBokat(r.mote)).slice(0, max.utanTid);
  return { moten, utanTid };
}
