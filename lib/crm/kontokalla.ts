/**
 * Kontots vägar till servern (steg 5.5): SAMMA server actions som dagens
 * inställningar, inga nya. Vyerna tar källan som ett värde, så att
 * förhandsvisningen kan svara ur minnet med exakt samma form (som Vad ni säljer,
 * lib/crm/foretaget.ts: `SERVERKALLA`).
 *
 * - Team: `listTeam`, `inviteMember`, `revokeInvite` (lib/actions/team.ts), som
 *   själva grindar inloggning, ägarskap och demo- eller kundvy (`aktivVy`).
 * - Notiser: `hamtaNotiser`, `sparaNotiser` (lib/actions/notiser.ts), en rad per
 *   användare i `notification_preferences`.
 *
 * Plan, Tillägg och Tema skriver ingenting: paketet och tilläggen läses ur
 * `useDashboard()` (servern har redan läst dem), temat är en cookie.
 */
import { hamtaNotiser, sparaNotiser } from "@/lib/actions/notiser";
import { inviteMember, listTeam, revokeInvite } from "@/lib/actions/team";
import type { Notiskalla, Teamkalla } from "@/lib/crm/konto";

export const TEAMKALLA: Teamkalla = { lista: listTeam, bjudIn: inviteMember, taBort: revokeInvite };

export const NOTISKALLA: Notiskalla = { hamta: hamtaNotiser, spara: sparaNotiser };
