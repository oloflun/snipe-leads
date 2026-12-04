/**
 * Kalenderkopplingen (planen 2026-12-04, del F): kontraktet med backendens
 * `/api/kalender/kopplingar` (snajp-support/app/api/kalenderkoppling.py) och
 * texterna ytan visar, utan React, så att det går att köra under `node --test`.
 *
 * Varje användare kopplar sin egen kalender (antagande 7, agentens förslag).
 * Snajp läser bara när användaren är upptagen, aldrig ämnen eller deltagare i
 * andra möten, och skapar bara de möten som bokats genom Snajp.
 */
import type { Localized } from "@/lib/i18n";

export const KALENDER_LEVERANTORER = ["microsoft", "google", "pahittad"] as const;
export type Kalenderleverantor = (typeof KALENDER_LEVERANTORER)[number];

export type Kalenderkoppling = {
  id: string;
  leverantor: Kalenderleverantor;
  leverantor_namn: string;
  konto_epost: string | null;
  behorigheter: string[];
  lage: "aktiv" | "behover_kopplas_om" | "frankopplad";
  senaste_fel: string | null;
  kopplad_at: string | null;
  aterkallas_hos_leverantoren: boolean;
};

/** `GET /api/kalender/kopplingar`. */
export type Kopplingssvar = {
  kopplingar: Kalenderkoppling[];
  leverantorer: { namn: Kalenderleverantor; visningsnamn: string }[];
  testlage: boolean;
};

/** `DELETE /api/kalender/kopplingar/{id}`. */
export type Franskopplingssvar = {
  frankopplad: boolean;
  leverantor: Kalenderleverantor;
  aterkallad: boolean;
  ta_bort_atkomst_hos: string[];
};

/** Sektionens adress under inställningarna. */
export const KALENDER_SEKTION = "kalender";

/** Dit återanropet leder tillbaka, med utfallet i adressen så att det står kvar efter en omladdning. */
export function kalenderAterkomstMal(utfall: string): string {
  const rent = /^[a-z_]{1,40}$/.test(utfall) ? utfall : "ogiltigt_tillstand";
  return `/dashboard/installningar/${KALENDER_SEKTION}?kalender=${rent}`;
}

/** Utfallet efter återanropet (`?kalender=`), som ytan säger det. */
export const ATERKOMST_UTFALL: Record<string, { text: Localized; fel: boolean }> = {
  kopplad: { text: { sv: "Kalendern är kopplad.", en: "The calendar is connected." }, fel: false },
  nekad_av_leverantoren: {
    text: { sv: "Kopplingen godkändes inte i kalendern. Inget är ändrat.", en: "The connection was not approved in the calendar. Nothing has changed." },
    fel: true
  },
  ogiltigt_tillstand: { text: { sv: "Kopplingen gick inte att slutföra. Börja om.", en: "The connection could not be completed. Start again." }, fel: true },
  fel_anvandare: {
    text: { sv: "Kopplingen startades av någon annan. Börja om härifrån.", en: "The connection was started by someone else. Start again from here." },
    fel: true
  },
  tillstandet_ar_anvant: { text: { sv: "Länken har redan använts. Börja om.", en: "The link has already been used. Start again." }, fel: true },
  tillstandet_har_gatt_ut: { text: { sv: "Det tog för lång tid. Börja om.", en: "It took too long. Start again." }, fel: true },
  annan_kalender_kopplad: {
    text: { sv: "Du har redan en annan kalender kopplad. Koppla från den först.", en: "You already have another calendar connected. Disconnect it first." },
    fel: true
  },
  ingen_fornyelsenyckel: {
    text: { sv: "Kalendern lämnade ingen bestående åtkomst. Försök igen.", en: "The calendar did not grant lasting access. Try again." },
    fel: true
  },
  ej_tillganglig: { text: { sv: "Den kalendern går inte att koppla här ännu.", en: "That calendar cannot be connected here yet." }, fel: true },
  kundbesok: {
    text: { sv: "Under ett kundbesök kopplas ingen kalender.", en: "No calendar is connected during a customer visit." },
    fel: true
  },
  testlage: {
    text: { sv: "Arbetsytan är i testläge. Där kopplas ingen kalender.", en: "The workspace is in test mode. No calendar is connected there." },
    fel: true
  },
  nyckel_saknas: {
    text: { sv: "Kalenderkopplingen är inte uppsatt här ännu. Felet ligger hos oss.", en: "The calendar connection is not set up here yet. The fault is ours." },
    fel: true
  }
};

export function aterkomstUtfall(kod: string | null | undefined): { text: Localized; fel: boolean } | null {
  if (!kod) return null;
  return ATERKOMST_UTFALL[kod] ?? ATERKOMST_UTFALL.ogiltigt_tillstand;
}

/** Läget sektionen ritar. */
export type Kalenderlage = "inte_kopplad" | "kopplad" | "behover_kopplas_om";

export function kalenderlage(svar: Pick<Kopplingssvar, "kopplingar"> | null): { lage: Kalenderlage; koppling: Kalenderkoppling | null } {
  const kopplingar = svar?.kopplingar ?? [];
  const aktiv = kopplingar.find((k) => k.lage === "aktiv");
  if (aktiv) return { lage: "kopplad", koppling: aktiv };
  const omkoppling = kopplingar.find((k) => k.lage === "behover_kopplas_om");
  if (omkoppling) return { lage: "behover_kopplas_om", koppling: omkoppling };
  return { lage: "inte_kopplad", koppling: null };
}

/**
 * Upplysningen före samtycket (planen del F0 steg 10): vad Snajp läser, skapar och varför.
 * Samma löften som integritetspolicyns avsnitt om kalenderkopplingen. Ändras det ena ska det andra ändras.
 */
export const UPPLYSNING: { rubrik: Localized; punkter: Localized[] } = {
  rubrik: { sv: "Det här får Snajp göra i din kalender", en: "What Snajp may do in your calendar" },
  punkter: [
    {
      sv: "Se när du är upptagen, så att Iris bara föreslår tider då du är ledig. Snajp läser aldrig ämnen, deltagare eller text i dina andra möten.",
      en: "See when you are busy, so that Iris only suggests times when you are free. Snajp never reads subjects, attendees or text in your other meetings."
    },
    {
      sv: "Skapa mötet i din kalender när ett möte med ett lead är bekräftat, med tid, länk och leadet som deltagare. Inbjudan går från din kalender.",
      en: "Create the meeting in your calendar when a meeting with a lead is confirmed, with the time, a link and the lead as attendee. The invitation is sent from your calendar."
    },
    {
      sv: "Läsa av, flytta eller ställa in de möten Snajp själv skapat, och se om leadet tackat ja eller nej.",
      en: "Read, move or cancel the meetings Snajp itself created, and see whether the lead accepted or declined."
    },
    {
      sv: "Ingenting ur din kalender skickas till en språkmodell, säljs eller används för annonser. Nycklarna sparas krypterade och raderas när du kopplar från.",
      en: "Nothing from your calendar is sent to a language model, sold or used for advertising. The keys are stored encrypted and deleted when you disconnect."
    }
  ]
};

/** Behörigheterna hos varje leverantör, i klartext. */
export const BEHORIGHETER: Record<Kalenderleverantor, { namn: string; text: Localized }[]> = {
  microsoft: [
    { namn: "Calendars.ReadWrite", text: { sv: "Läsa när du är upptagen och skapa, flytta och ställa in Snajps möten.", en: "Read when you are busy and create, move and cancel Snajp's meetings." } },
    { namn: "offline_access", text: { sv: "Behålla åtkomsten utan att du loggar in varje gång.", en: "Keep access without you signing in every time." } }
  ],
  google: [
    { namn: "calendar.freebusy", text: { sv: "Se när du är upptagen, utan ämnen eller deltagare.", en: "See when you are busy, without subjects or attendees." } },
    { namn: "calendar.events.owned", text: { sv: "Skapa, flytta och ställa in Snajps möten i dina egna kalendrar.", en: "Create, move and cancel Snajp's meetings in your own calendars." } }
  ],
  pahittad: [
    { namn: "kalender.upptagen", text: { sv: "Exempel: se när du är upptagen.", en: "Example: see when you are busy." } },
    { namn: "kalender.egna_handelser", text: { sv: "Exempel: skapa Snajps möten.", en: "Example: create Snajp's meetings." } }
  ]
};

/** Länken till integritetspolicyns avsnitt om kalendern. */
export const POLICYLANK = "/integritetspolicy#kalender";

/** Sidan för kundens IT-administratör (planen del F0 steg 17). */
export const IT_ADMIN_SIDA = "/kalender-for-it";
