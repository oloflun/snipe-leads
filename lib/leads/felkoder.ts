import type { Localized } from "@/lib/i18n";

/**
 * Backendens felkoder på kundens språk, och besked för ett fallet jobb.
 *
 * Bor i en egen fil utan körtidsimporter så att `node --test` kan läsa den
 * (`lib/leads/suite.ts` drar in komponenter); suite.ts återexporterar allt,
 * så tabellen är en och samma för körningsformuläret och utkastrutorna.
 *
 * Backendens text är svensk; koden är det ytan översätter. Koderna kommer ur
 * `detail.kod` (felsvar), `draft_note_kod` (jobbresultat) och `error_kod`
 * (GET /api/jobs/{id}, snajp-support/app/api/chat.py:_FELKODER).
 */
export const KUNDFELKODER: Record<string, Localized> = {
  // business_context.SAKNAR_PRODUKT: produkterna står under Inställningar ›
  // Iris › Målgrupp och automation (IrisInstallningar renderar IrisProdukter).
  saknar_produkt: {
    sv: "Lägg till minst en produkt under Inställningar › Målgrupp och automation innan Iris skriver utkast.",
    en: "Add at least one product under Settings › Audience and automation before Iris writes drafts."
  },
  // business_context.SAKNAR_BESKRIVNING: texten under Inställningar › Vad ni
  // säljer (/settings/affarskontext) saknas eller är för kort.
  saknar_beskrivning: {
    sv: "Beskrivningen av vad ni säljer saknas eller är för kort för att skriva ett mejl på. Fyll i den under Inställningar › Vad ni säljer och försök igen.",
    en: "The description of what you sell is missing or too short to write an email from. Fill it in under Settings › What you sell and try again."
  },
  // kvotfel.KUNDTEXT_KREDITSLUT
  kreditslut: {
    sv: "AI-kapaciteten är slut hos oss för tillfället. Det beror inte på ditt ärende, och inget har gått förlorat. Vi har larmats och fyller på.",
    en: "Our AI capacity has run out for the moment. It is not caused by your request, and nothing has been lost. We have been alerted and are topping it up."
  },
  // kvotfel.KUNDTEXT_KVOT
  kvot: {
    sv: "AI-leverantörens kvot är slut just nu. Det är inte ett fel i ditt ärende, försök igen om en stund.",
    en: "The AI provider's quota is used up right now. It is not a fault in your request, please try again in a moment."
  },
  // leads/dagstak.py: högst 50 Iris-leads per kund och dag (Anton 2026-11-29).
  // Backendens svar bär också `kvar`, men tabellen är fast text per kod.
  dagstak_natt: {
    sv: "Ni kan beställa högst 50 Iris-leads per dag, och den här beställningen ryms inte i dag. Beställ färre, eller fortsätt i morgon.",
    en: "You can order at most 50 Iris leads per day, and this order does not fit today. Order fewer, or continue tomorrow."
  },
  // jobs/store.py: jobbet passerade tidsgränsen.
  tidsgrans: {
    sv: "Jobbet tog för lång tid och avbröts. Försök igen.",
    en: "The job took too long and was stopped. Please try again."
  }
};

/** Beskedet när ett jobb fallit utan känd kod. */
export const JOBBFEL_ALLMANT: Localized = {
  sv: "Utkastet kunde inte skapas. Försök igen om en stund.",
  en: "The draft could not be created. Please try again in a moment."
};

/** Felkoden i ett felsvar ({"detail": {"message": …, "kod": …}}), om den är känd. */
export function kundfelkod(kropp: unknown): Localized | null {
  if (!kropp || typeof kropp !== "object") return null;
  const detalj = (kropp as { detail?: unknown }).detail;
  const kod = detalj && typeof detalj === "object" ? (detalj as { kod?: unknown }).kod : null;
  return kandKod(kod) ? KUNDFELKODER[kod] : null;
}

function kandKod(kod: unknown): kod is string {
  return typeof kod === "string" && Object.prototype.hasOwnProperty.call(KUNDFELKODER, kod);
}

/**
 * Ett fallet jobbs besked på båda språken.
 *
 * En känd kod ger tabellens text. Annars får svenskan backendens text (den är
 * svensk och bär diagnosen) och engelskan den allmänna reserven: backendens
 * råa text når aldrig den engelska ytan.
 */
export function jobbfel(
  kod: unknown,
  text?: string | null,
  reserv: Localized = JOBBFEL_ALLMANT
): Localized {
  if (kandKod(kod)) return KUNDFELKODER[kod];
  const svensk = typeof text === "string" ? text.trim() : "";
  return { sv: svensk || reserv.sv, en: reserv.en };
}

/** Massutskickets besked (lib/leads/utskicksjobb.ts), på var sitt språk. */
export const UTSKICK_STARTAR_INTE: Localized = {
  sv: "Utskicket kunde inte starta. Försök igen om en stund.",
  en: "The send could not start. Try again shortly."
};
export const UTSKICK_FORLOPP: Localized = {
  sv: "Förloppet gick inte att hämta.",
  en: "The progress could not be fetched."
};
export const UTSKICK_FOLL: Localized = {
  sv: "Utskicket gick inte att slutföra. Det som hann skickas är skickat.",
  en: "The send could not be completed. What was already sent stays sent."
};
export const UTSKICK_PAGAR: Localized = {
  sv: "Utskicket pågår fortfarande. Ladda om sidan för att se läget.",
  en: "The send is still running. Reload the page to see where it stands."
};

/**
 * Beskedet när ett utskick inte kunde starta. Ett stopp före start (409 `krav`)
 * bär meningen på båda språken (`meddelande`, `message_en`); en svensk sträng
 * utan par blir svenskan och engelskan reserven. Förut klistrades språken ihop
 * till "sv / en" på en rad (granskningen av P2 2026-12-05, fynd 13).
 */
export function utskicksstartfel(kropp: unknown): Localized {
  const k = kropp && typeof kropp === "object" ? (kropp as { error?: unknown; detail?: unknown }) : {};
  const kand = kundfelkod(kropp);
  if (kand) return kand;
  const d = k.detail && typeof k.detail === "object" ? (k.detail as { meddelande?: unknown; message_en?: unknown }) : null;
  if (d && typeof d.meddelande === "string" && d.meddelande) {
    const en = typeof d.message_en === "string" && d.message_en ? d.message_en : UTSKICK_STARTAR_INTE.en;
    return { sv: d.meddelande, en };
  }
  const svensk = typeof k.error === "string" && k.error ? k.error : typeof k.detail === "string" ? k.detail : null;
  return jobbfel(null, svensk, UTSKICK_STARTAR_INTE);
}

/** Ett fel som bär sitt besked på båda språken, så att rutan kan följa språkvalet. */
export class JobbFel extends Error {
  readonly besked: Localized;

  constructor(besked: Localized) {
    super(besked.sv);
    this.besked = besked;
    this.name = "JobbFel";
  }
}
