/**
 * Plattformens vägar till servern (steg 5.6): SAMMA server actions som dagens
 * adminsidor, inga nya ändpunkter och ingen väg genom kundproxyn. Vyerna tar
 * källan som ett värde, så att förhandsvisningen kan svara ur minnet med exakt
 * samma form (som Kontots, lib/crm/kontokalla.ts).
 *
 * Grinden sitter i varje action, inte i vyn:
 * - Agentinstruktionerna: `hamtaInstruktioner`, `forhandsgranskaInstruktioner`,
 *   `sparaInstruktioner`, `aterstallInstruktioner` (lib/actions/agentinstruktioner.ts)
 *   går alla genom `masterFetch`, som först frågar `getPlatformAdmin()` och sedan
 *   kräver `SNAJP_MASTER_API_KEY`. Backenden (`/api/admin/*`) kräver själv
 *   master-nyckeln (`require_master_key`).
 * - Tvåstegsverifieringen: `hamtaTvafaktorStatus`, `paborjaInrullning`,
 *   `bekraftaInrullning`, `avbrytInrullning`, `avaktiveraMedKod`
 *   (lib/actions/tvafaktor.ts) frågar var och en `getPlatformAdminUtanTvafaktorkrav()`
 *   och svarar `ej_admin` för alla andra.
 */
import { aterstallInstruktioner, forhandsgranskaInstruktioner, hamtaInstruktioner, sparaInstruktioner } from "@/lib/actions/agentinstruktioner";
import { avaktiveraMedKod, avbrytInrullning, bekraftaInrullning, hamtaTvafaktorStatus, paborjaInrullning } from "@/lib/actions/tvafaktor";
import type { Instruktionskalla, Tvastegskalla } from "@/lib/crm/plattformen";

export const INSTRUKTIONSKALLA: Instruktionskalla = {
  hamta: hamtaInstruktioner,
  forhandsgranska: forhandsgranskaInstruktioner,
  spara: sparaInstruktioner,
  aterstall: aterstallInstruktioner
};

export const TVASTEGSKALLA: Tvastegskalla = {
  status: hamtaTvafaktorStatus,
  paborja: paborjaInrullning,
  bekrafta: bekraftaInrullning,
  avbryt: avbrytInrullning,
  avaktivera: avaktiveraMedKod
};
