/**
 * Iris svarsutkast (2026-12-13): förslagens namn, skälen till att en människa
 * ska läsa noga, och varför Iris inte skrev något alls. Koderna är backendens
 * (snajp-support/app/leads/svarston.py: MEJLTYPER, INRIKTNING; svar.py).
 */
import type { Trad } from "@/lib/leads/konversationer";
import type { Localized } from "@/lib/i18n";

/** Förslagens angreppssätt, kort nog för en knapp. */
const VINKEL: Record<string, Localized> = {
  dag: { sv: "Föreslå en dag", en: "Suggest a day" },
  tider: { sv: "Två lediga tider", en: "Two free times" },
  oppen: { sv: "Öppen fråga", en: "Open question" },
  demo: { sv: "Erbjud en visning", en: "Offer a demo" },
  svar: { sv: "Rakt svar", en: "Straight answer" },
  samtal: { sv: "Föreslå ett samtal", en: "Suggest a call" },
  fraga: { sv: "Fråga tillbaka", en: "Ask back" },
  lagt: { sv: "Lägre tröskel", en: "Lower the bar" },
  kort: { sv: "Kort", en: "Short" },
  kortast: { sv: "Kortast", en: "Shortest" },
  namn: { sv: "Fråga efter namn", en: "Ask for a name" },
  vidare: { sv: "Be dem skicka vidare", en: "Ask them to forward" },
  erbjud: { sv: "Säg vad det gällde", en: "Say what it was about" }
};

export const vinkelnamn = (vinkel: string, nr: number): Localized => VINKEL[vinkel] ?? { sv: `Förslag ${nr}`, en: `Suggestion ${nr}` };

/** Svar där en bestämd tid kan vara nästa steg. Aldrig efter ett nej eller "inte nu". */
const TID_PASSAR = new Set(["intresserad", "fraga", "pris", "invandning"]);
export const tidPassar = (mejltyp: string | null | undefined) => !mejltyp || TID_PASSAR.has(mejltyp);

/** Varför utkastet ska läsas noga innan det skickas, per mejltyp. */
export function granskaText(mejltyp: string | null | undefined): Localized {
  if (mejltyp === "pris") {
    return {
      sv: "Svaret handlar om pris. Kontrollera att siffrorna och villkoren stämmer.",
      en: "The reply is about price. Check that the figures and terms are right."
    };
  }
  if (mejltyp === "oklart") {
    return {
      sv: "Iris är osäker på vad svaret betyder. Läs det själv först.",
      en: "Iris is unsure what the reply means. Read it yourself first."
    };
  }
  return { sv: "Läs svaret och utkastet innan du skickar.", en: "Read the reply and the draft before you send." };
}

/** Skälen till att Iris lämnade över utan utkast (händelsen `overlamnat`, `detalj.eskalerat`). */
const OVERLAMNING: Record<string, Localized> = {
  forhandling: {
    sv: "De vill förhandla om priset, och Iris lovar aldrig rabatt. Svara från din egen mejl.",
    en: "They want to negotiate the price, and Iris never promises a discount. Reply from your own email."
  },
  juridik: {
    sv: "Det rör avtal, juridik eller personuppgifter. Svara från din egen mejl.",
    en: "It concerns contracts, legal matters or personal data. Reply from your own email."
  },
  klagomal: {
    sv: "De är missnöjda eller hotar med en anmälan. Svara från din egen mejl, eller ring.",
    en: "They are unhappy or threaten to file a complaint. Reply from your own email, or call."
  },
  utkast_stoppat: {
    sv: "Iris fick inte till ett svar som håller, så inget utkast sparades.",
    en: "Iris could not write a reply that holds up, so no draft was saved."
  },
  klassning_fel: {
    sv: "Iris kunde inte läsa svaret. Läs det själv, eller be om ett nytt utkast.",
    en: "Iris could not read the reply. Read it yourself, or ask for a new draft."
  },
  hantering_fel: {
    sv: "Något gick fel när Iris läste svaret. Läs det själv, eller be om ett nytt utkast.",
    en: "Something went wrong when Iris read the reply. Read it yourself, or ask for a new draft."
  }
};

export const overlamningstext = (koder: unknown): Localized | null =>
  Array.isArray(koder) ? (koder.map((k) => OVERLAMNING[String(k)]).find(Boolean) ?? null) : null;

/** Varför rutan är tom: den senaste överlämningen efter deras senaste svar. Något nyare från oss gör den inaktuell. */
export function overlamnadUtanUtkast(trad: Trad): Localized | null {
  for (const h of [...trad.handelser].sort((a, b) => b.tid.localeCompare(a.tid))) {
    if (h.typ === "overlamnat") return overlamningstext(h.detalj?.eskalerat);
    if (h.typ === "skickat" || h.typ === "utkast" || h.typ === "extern" || h.typ === "svar") return null;
  }
  return null;
}
