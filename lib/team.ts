/**
 * Teamet på /vart-team.
 *
 * ## Namnen är bekräftade, inte härledda
 *
 * De två stod som `[Namn Efternamn]` fram till 2026-08-25. Git-historiken
 * visade visserligen två återkommande författare, och efternamnen gick att
 * gissa ur mejladresserna — men en gissad stavning av en verklig persons namn,
 * på just den sida som ska svara på frågan "vem köper vi av", är sämre än en
 * tom ruta. Uppgifterna nedan är därför inhämtade och inte uträknade.
 *
 * ## Titeln är en rad: "Grundare" och befattningen
 *
 * Fram till 2026-11-17 fanns ingen funktionsuppdelning, med flit: inget i
 * kodbasen belade en, och en titel som ser proffsig ut men inte stämmer är
 * precis den sortens detalj en köpare kontrollerar. 2026-11-17 bestämdes
 * uppdelningen (Sebastian marknadsansvarig, Anton tekniskt ansvarig) och stod
 * på en egen rad under "Grundare". Sedan 2026-11-19 (Sebbe, docs/BESLUT.md)
 * är titeln en enda rad: "Grundare & VD" och "Grundare & Teknikchef". Båda
 * har ordet grundare, så att ingen av dem läses som anställd hos den andra.
 *
 * ## Bioraderna beskriver ARBETE, inte bakgrund
 *
 * Ingen kan skriva någon annans livshistoria åt dem, så meningarna nedan
 * påstår inget om utbildning, tidigare jobb eller varför bolaget startade.
 * De säger vad var och en faktiskt har byggt, och det går att kontrollera i
 * git-loggen: Anton står för 423 av 424 filändringar i `agent-core`, alltså
 * färdighetsregistret som styr vad agenterna kan; Sebastian har tyngdpunkten
 * i `snajp-support/app`, `components`, `lib` och `db` (förut `supabase`), alltså backend,
 * gränssnitt och schema.
 *
 * Tom sträng är fortfarande giltig och betyder "utelämnas" — kortet renderar
 * då utan biorad, och utkastnotisen bryr sig inte om fältet.
 *
 * BÅDA BIORADERNA ÄR TOMMA sedan 2026-11-17 (Sebbe): korten på /vart-team
 * står med namn och titel. Resonemanget ovan gäller om de skrivs tillbaka.
 *
 * ## Mejladresserna står INTE här
 *
 * De personliga adresserna används för att veta vem som är vem i git-loggen,
 * inte för att publiceras. En privat adress på en publik sida är en
 * spamfälla, och kontaktvägen till bolaget finns redan i sidfoten
 * (KONTAKT_MEJL i components/marketing/copy.ts).
 *
 * ## Citatet är personens egna ord
 *
 * `citat` är det personen själv säger, i jag-form. Båda texterna kom
 * från Sebbe 2026-12-14; Antons byttes mot hans egen text 2026-12-16 (docs/BESLUT.md). `null`
 * utelämnas på samma sätt som en tom bio.
 *
 * Foton: lägg dem i public/images/team/ och peka `foto` dit. Saknas fotot
 * ritas en initialbubbla i stället — aldrig en trasig bildikon. Sedan
 * 2026-11-19 har båda foto: kvadratiska, 800 px, beskurna så att huvudena
 * blir lika stora, och med bakgrunden ljusmatchad till samma neutrala grå så
 * att korten ser tagna i samma ljus ut.
 */

import type { Localized } from "@/lib/i18n";

export type Teammedlem = {
  /** Stabil nyckel för React och för ankare. Ändra inte när fälten fylls i. */
  id: string;
  namn: string;
  roll: Localized;
  /** Tom sträng = utelämnas. Se resonemanget ovan. */
  bio: string;
  /** Personens egna ord, eller null = utelämnas. */
  citat: Localized | null;
  /** Sökväg under /public, eller null för initialbubbla. */
  foto: string | null;
};

export const TEAM: Teammedlem[] = [
  {
    id: "sebastian-bergman",
    namn: "Sebastian Bergman",
    roll: { sv: "Grundare & VD", en: "Founder & CEO" },
    bio: "",
    citat: {
      sv: "Jag har suttit på båda sidor av bordet: som säljare som missat leads, och som kund som fått tråkiga massmejl. Efter 10+ år av försäljning mot företag vet jag vad som får en kund att svara, och det har vi byggt in i Snajp. Det är vårt svar på hur B2B-försäljning borde fungera.",
      en: "I have sat on both sides of the table: as a salesperson who missed leads, and as a customer who got dull mass emails. After 10+ years of selling to businesses I know what makes a customer reply, and we have built that into Snajp. It is our answer to how B2B sales should work."
    },
    foto: "/images/team/sebastian-bergman.webp"
  },
  {
    id: "anton-lundin",
    namn: "Anton Lundin",
    roll: { sv: "Grundare & Teknikchef", en: "Founder & CTO" },
    bio: "",
    citat: {
      sv: "Jag har tillbringat större delen av mitt arbetsliv med att arbeta med olika typer av system och tekniska lösningar. Jag har alltid haft en stor nyfikenhet och vilja att göra det där lilla extra som inte bara gör att något fungerar, utan tar användarupplevelsen till en helt ny nivå. Det är den filosofin som genomsyrat hela utvecklandet av Snajp, där vi hela tiden försöker flytta fram gränserna för vad en sådan här tjänst kan leverera.",
      en: "I have spent most of my working life working with different kinds of systems and technical solutions. I have always had a deep curiosity and a drive to do that little extra that doesn't just make something work, but takes the user experience to a whole new level. That philosophy has run through the entire development of Snajp, where we keep pushing the limits of what a service like this can deliver."
    },
    foto: "/images/team/anton-lundin.webp"
  }
];

/**
 * Initialerna för bubblan när foto saknas.
 *
 * Hakparenteser rensas först: en platshållare som "[Namn Efternamn]" hade gett
 * "[N" som initialer, vilket är sämre än ingenting. Blir det inget kvar
 * returneras en punkt, som fyller bubblan utan att påstå ett namn.
 */
export function initialer(namn: string): string {
  const rent = namn.replace(/[[\]]/g, "").trim();
  const delar = rent.split(/\s+/).filter(Boolean);
  if (!delar.length) return "·";
  return delar
    .slice(0, 2)
    .map((d) => d[0]?.toUpperCase() ?? "")
    .join("");
}

/**
 * Om sidan är publicerbar.
 *
 * Mäter NAMN och ROLL, inte bio. Bion är valfri (se ovan), och att låta en
 * utelämnad bio hålla kvar utkastnotisen hade gjort notisen permanent —
 * alltså en varning som ingen kan släcka och därför ingen läser.
 */
export function teametArIfyllt(): boolean {
  return TEAM.every((m) => ![m.namn, m.roll.sv, m.roll.en].some((f) => f.includes("[")));
}
