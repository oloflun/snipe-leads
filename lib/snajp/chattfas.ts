/**
 * Chattens väntläge: vad agenten gör just nu, och hur ofta svaret hämtas.
 *
 * Ett svar är fyra till fem modellanrop i följd. Backenden skriver skedet på
 * jobbet (snajp-support/app/api/chat.py, `fas`), och chattfönstret visar det
 * i stället för en stillastående rad. Skedena är fyra med flit: stegens
 * interna namn lämnar aldrig backenden.
 *
 * Inga importer, så att rotens testkörare kan läsa filen.
 */

type Tvasprakig = { sv: string; en: string };

const ALLMAN: Tvasprakig = { sv: "Agenten arbetar", en: "The agent is working" };

const FASER: Record<string, Tvasprakig> = {
  laser: { sv: "Läser din fråga", en: "Reading your question" },
  soker: { sv: "Söker efter svaret", en: "Looking for the answer" },
  skriver: { sv: "Skriver svaret", en: "Writing the reply" },
  kontrollerar: { sv: "Kontrollerar svaret", en: "Checking the reply" },
  // Frågan väntar på en ledig arbetare (snajp-support/app/api/chat.py,
  // KO_BESKED_EFTER_S). Utan raden stod "Agenten arbetar" stilla.
  ko: {
    sv: "Många frågar just nu. Din fråga står på tur.",
    en: "Many people are asking right now. Your question is next in line."
  }
};

export function fastext(fas: string | null | undefined): Tvasprakig {
  return (fas && FASER[fas]) || ALLMAN;
}

/** Antal hämtningar innan chatten ger upp. */
export const POLL_FORSOK = 110;

/**
 * Pausen före hämtning nummer `forsok` (0-baserat), i millisekunder.
 *
 * Tätt de första tjugo sekunderna, där ett vanligt svar blir klart; förut
 * var pausen två sekunder redan efter fyra, och ett färdigt svar väntade i
 * snitt en sekund på att hämtas. Därefter glesare: ett svar som tar en minut
 * är ett svar med omförsök, och då gör en halv sekund ingen skillnad.
 * Sammanlagt väntar chatten omkring tre och en halv minut.
 *
 * En sekund sedan 2026-12-01 (0,7 förut): tre till fyra besökare bakom samma
 * adress nådde annars proxyns skurspärr bara genom att vänta samtidigt.
 */
export function pollpaus(forsok: number): number {
  if (forsok < 20) return 1000;
  if (forsok < 50) return 1500;
  return 2500;
}

/**
 * Efter att chatten slutat vänta aktivt (POLL_FORSOK) hämtas svaret vidare i
 * bakgrunden: var femte sekund i tio minuter, så länge som jobbet får ta
 * (snajp-support/app/jobs/store.py). Fältet är upplåst under tiden. Förut
 * visades ett svar som kom efter tre och en halv minut aldrig, bara efter en
 * omladdning.
 */
export const EFTERPOLL_PAUS_MS = 5000;
export const EFTERPOLL_FORSOK = 120;

// Jobbsvaret bär fler fält (fel, fas, offline). Bara de här tre avgör utfallet.
type Jobblage = {
  httpStatus?: number;
  status?: string;
  result?: unknown;
  [annat: string]: unknown;
};

/**
 * Vad en hämtning i bakgrunden betyder: svaret är klart, jobbet har fallit
 * (eller finns inte längre), eller så är det bara att fråga igen. Allt som
 * inte är ett tydligt slut är "vantar": en skurspärr, en backend som startar
 * om och ett svar utan läge går alla över av sig själva.
 */
export function efterpollUtfall(jobb: Jobblage): "klart" | "fallet" | "vantar" {
  if (jobb.httpStatus === 404) return "fallet";
  if (jobb.status === "failed") return "fallet";
  if (jobb.status === "completed" && jobb.result) return "klart";
  return "vantar";
}
