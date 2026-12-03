/**
 * Insynens ord (steg 5.15): adminytans ordbok (`lib/admin/sprak.ts`) slagen på nycklar
 * som backenden bestämmer (`grind_<namn>`, `bana_<id>`, `underlag_<id>`, `skal_<kod>`,
 * `lager_<etikett>`, `utfall_<utfall>`). En nyckel ordboken inte känner visas som den är,
 * som i dagens insyn.
 *
 * Två ord byts här mot CRM:ets: förfiltret som internt heter Jev heter Förbedömning i
 * gränssnittet (CLAUDE.md, ui-gemensamt.md: "Jev nämns aldrig").
 */
import { ADMIN } from "@/lib/admin/sprak";
import type { Localized } from "@/lib/i18n";

const EGNA: Record<string, Localized> = {
  grind_jev: { sv: "Förbedömning", en: "Pre-assessment" },
  skal_jev_av: { sv: "Förbedömningen är avstängd", en: "The pre-assessment is turned off" }
};

/** Ordet för en nyckel, eller `null` när ordboken inte har den. */
export function insynsord(nyckel: string): Localized | null {
  return EGNA[nyckel] ?? (ADMIN as unknown as Record<string, Localized | undefined>)[nyckel] ?? null;
}

/** Ordet på läsarens språk, eller nyckeln själv. */
export function ordEller(nyckel: string, text: (l: Localized) => string, reserv = nyckel): string {
  const ord = insynsord(nyckel);
  return ord ? text(ord) : reserv;
}
