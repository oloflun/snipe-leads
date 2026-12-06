/**
 * Kontaktens källa på ett lead (planen P12, migration 203).
 *
 * När kontaktpersonen inte kommer från bolagets egen sajt eller registret står källan på
 * prospektet (`kontakt_kalla`, i dag bara `kaspr`), med datumet och profiladressen som
 * skickades dit. Panelen säger källan med samma ord som mejlets fot
 * (snajp-support/app/leads/utskicksfot.py:KALLOR), så att det kunden ser är det
 * mottagaren läser. Kaspr är byggt men avstängt: ingen kund har brytaren på.
 */
import type { Localized } from "@/lib/i18n";

export type Kontaktkallfalt = {
  kontakt_kalla?: string | null;
  kontakt_hamtad_at?: string | null;
  kontakt_profil_url?: string | null;
};

export type Kontaktkalla = {
  /** Källans namn, samma på båda språken. */
  namn: string;
  /** En mening om vad källan är. */
  forklaring: Localized;
  /** Fotens mening om källan, som mejlet säger den. */
  fot: Localized;
  hamtad: string | null;
  profil: string | null;
};

const KANDA: Record<string, Omit<Kontaktkalla, "hamtad" | "profil">> = {
  kaspr: {
    namn: "Kaspr",
    forklaring: {
      sv: "Kontaktpersonen kommer från Kaspr. Bara jobbadressen på bolagets domän används.",
      en: "The contact person comes from Kaspr. Only the work address on the company's domain is used.",
    },
    fot: {
      sv: "Mejlet säger att adressen är hämtad ur Kaspr, en leverantör av yrkesmässiga kontaktuppgifter.",
      en: "The email says that the address was obtained from Kaspr, a provider of professional contact details.",
    },
  },
};

const text = (v: string | null | undefined) => (typeof v === "string" && v.trim() ? v.trim() : null);

/** Källan, eller null när kontakten kommer därifrån den alltid kommit (sajten, registret). */
export function kontaktkalla(lead: Kontaktkallfalt): Kontaktkalla | null {
  const kalla = text(lead.kontakt_kalla);
  if (!kalla) return null;
  const kand = KANDA[kalla] ?? {
    namn: kalla,
    forklaring: { sv: `Kontaktpersonen kommer från ${kalla}.`, en: `The contact person comes from ${kalla}.` },
    // Foten känner inte källan och säger då den vanliga (utskicksfot.fotkalla); panelen
    // säger det mejlet faktiskt säger (granskningen 2026-12-06).
    fot: {
      sv: "Mejlet säger att adressen är hämtad ur offentliga företagsuppgifter: foten känner inte den här källan.",
      en: "The email says that the address was obtained from public company information: the footer does not know this source.",
    },
  };
  return { ...kand, hamtad: text(lead.kontakt_hamtad_at), profil: text(lead.kontakt_profil_url) };
}
