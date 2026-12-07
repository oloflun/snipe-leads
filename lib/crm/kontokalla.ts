/**
 * Kontots vägar till servern (steg 5.5): SAMMA server actions som dagens
 * inställningar, inga nya. Vyerna tar källan som ett värde, så att
 * förhandsvisningen kan svara ur minnet med exakt samma form (som Vad ni säljer,
 * lib/crm/foretaget.ts: `SERVERKALLA`).
 *
 * - Team: `listTeam`, `inviteMember`, `revokeInvite`, `andraMedlem`, `skickaInbjudanIgen`
 *   (lib/actions/team.ts), som själva grindar inloggning, rollen (ägare och
 *   admin, planen P11) och demo- eller kundvy (`aktivVy`). Produkterna som
 *   insynen väljs bland hämtas som Leads › Produkter gör (`hamtaProdukter`).
 * - Notiser: `hamtaNotiser`, `sparaNotiser` (lib/actions/notiser.ts), en rad per
 *   användare i `notification_preferences`.
 *
 * Plan, Tillägg och Tema skriver ingenting: paketet och tilläggen läses ur
 * `useDashboard()` (servern har redan läst dem), temat är en cookie.
 */
import { hamtaNotiser, sparaNotiser } from "@/lib/actions/notiser";
import { andraMedlem, inviteMember, listTeam, revokeInvite, skickaInbjudanIgen } from "@/lib/actions/team";
import { hamtaProdukter } from "@/lib/crm/iris/produktanrop";
import type { Notiskalla, Teamkalla, Teamprodukt } from "@/lib/crm/konto";

/** Kundens produkter med id. En kund utan Leads har inga, och då väljs bara alla produkter. */
async function teamprodukter(): Promise<Teamprodukt[]> {
  try {
    const { produkter } = await hamtaProdukter();
    return produkter.flatMap((p) => (p.id ? [{ id: p.id, namn: p.namn }] : []));
  } catch {
    return [];
  }
}

export const TEAMKALLA: Teamkalla = {
  lista: listTeam,
  bjudIn: inviteMember,
  taBort: revokeInvite,
  andra: andraMedlem,
  produkter: teamprodukter,
  skickaIgen: skickaInbjudanIgen
};

export const NOTISKALLA: Notiskalla = { hamta: hamtaNotiser, spara: sparaNotiser };
