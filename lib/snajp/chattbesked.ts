/**
 * Chattens besked till en besökare: en tabell från kod till text, på svenska
 * och engelska.
 *
 * Backenden och proxyn skickar en kod med varje avvisning och varje fallet
 * jobb (snajp-support/app/api/chat.py, app/api/snajp-support/chat/route.ts).
 * Den anonyma chatten visar BARA texter härifrån, aldrig serverns egen text.
 * Före 2026-12-01 visades serverns text som den var, och då kunde
 * "Oväntat svar från servern (status 502)." och "Tidsgräns överskriden
 * (10 min)." hamna i chattbubblan hos en kunds kund, och en engelsk besökare
 * fick svenska besked. Sebbes krav: chatten får inte ge felkoder.
 *
 * Texterna är skrivna för en besökare på en kunds sajt: inga statuskoder,
 * inga av våra egna ord ("kvot", "tak", "jobb"), ett språk per text.
 *
 * Inga importer, så att rotens testkörare kan läsa filen.
 */

export type Sprak = "sv" | "en";
type Tvasprakig = { sv: string; en: string };

const ALLMANT: Tvasprakig = {
  sv: "Svaret gick inte att ta fram den här gången. Prova gärna igen om en liten stund.",
  en: "The answer could not be produced this time. Please try again in a little while."
};

const MANGA_FRAGAR: Tvasprakig = {
  sv: "Det är många som frågar just nu. Försök igen om en liten stund.",
  en: "Many people are asking right now. Please try again in a little while."
};

const GAR_INTE_ATT_NA: Tvasprakig = {
  sv: "Chatten går inte att nå just nu. Försök gärna igen om en liten stund.",
  en: "The chat cannot be reached right now. Please try again in a little while."
};

export const CHATTBESKED: Record<string, Tvasprakig> = {
  allmant: ALLMANT,
  // Jobbet tog längre än sin tidsgräns. Besökaren behöver inte veta varför.
  tidsgrans: ALLMANT,
  // Frågan kom fram men gick inte att lägga i kö.
  kunde_inte_ta_emot: ALLMANT,
  // Besökarens eget tak per timme, adressens, och proxyns skurspärr.
  tak_timme: {
    sv: "Det har kommit många frågor på kort tid. Vänta en stund och försök igen.",
    en: "A lot of questions have come in a short time. Please wait a moment and try again."
  },
  // Taket släpper inte förrän i morgon, så "vänta en stund" vore fel besked.
  tak_dygn: {
    sv: "Du har ställt många frågor i dag, så chatten tar en paus till i morgon. Hör gärna av dig direkt till oss så hjälper vi dig vidare.",
    en: "You have asked a lot of questions today, so the chat is taking a break until tomorrow. Feel free to contact us directly and we will help you."
  },
  // Kundens alla besökare tillsammans, en full kö, eller leverantörens kvot:
  // för besökaren är det samma sak, och samma råd.
  tak_kund: MANGA_FRAGAR,
  ko_full: MANGA_FRAGAR,
  kvot: MANGA_FRAGAR,
  budget: {
    sv: "Chatten har nått sitt tak för i dag. Hör gärna av dig direkt till oss, eller försök igen i morgon.",
    en: "The chat has reached its limit for today. Feel free to contact us directly, or try again tomorrow."
  },
  avtal: {
    sv: "Chatten är inte öppnad ännu. Försök gärna igen senare.",
    en: "The chat is not open yet. Please try again later."
  },
  kreditslut: GAR_INTE_ATT_NA,
  offline: GAR_INTE_ATT_NA,
  for_stor: {
    sv: "Bilden är för stor. Prova en mindre.",
    en: "The image is too large. Try a smaller one."
  },
  kunde_inte_starta: {
    sv: "Chatten kunde inte starta. Ladda om sidan och försök igen.",
    en: "The chat could not start. Reload the page and try again."
  },
  // Chatten har slutat vänta aktivt men hämtar svaret i bakgrunden.
  vantar_lange: {
    sv: "Det tar längre än vanligt. Svaret kommer här så fort det är klart.",
    en: "This is taking longer than usual. The answer will appear here as soon as it is ready."
  }
};

function kandKod(kod: unknown): kod is string {
  return typeof kod === "string" && Object.prototype.hasOwnProperty.call(CHATTBESKED, kod);
}

/** Beskedet för en kod. En kod chatten inte känner igen ger det allmänna. */
export function chattbesked(kod: unknown, sprak: Sprak): string {
  return (kandKod(kod) ? CHATTBESKED[kod] : ALLMANT)[sprak];
}

/**
 * Koden för ett avvisat anrop.
 *
 * Proxyn lägger koden direkt i kroppen (`kod`), backenden under `detail.kod`.
 * Saknas den avgör statusen, och allt okänt blir det allmänna beskedet: hellre
 * en vänlig mening för mycket än en teknisk text i chattbubblan.
 */
export function kodUrSvar(status: number, kropp: unknown): string {
  if (kropp && typeof kropp === "object" && !Array.isArray(kropp)) {
    const svar = kropp as { kod?: unknown; detail?: unknown; offline?: unknown };
    if (kandKod(svar.kod)) return svar.kod;
    const detalj = svar.detail;
    if (detalj && typeof detalj === "object" && !Array.isArray(detalj)) {
      const kod = (detalj as { kod?: unknown }).kod;
      if (kandKod(kod)) return kod;
    }
    if (svar.offline === true) return "offline";
  }
  if (status === 429) return "tak_timme";
  if (status === 413) return "for_stor";
  if (status === 403) return "kunde_inte_starta";
  return "allmant";
}
