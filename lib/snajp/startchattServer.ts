import "server-only";

import { resolveDashboardState } from "@/lib/data/dashboard";
import { chattHjalpPa, startchatt, type Startchatt } from "./startchatt.ts";

export type Startlage = { lage: Startchatt; lasare: boolean };

const SOM_I_DAG: Startlage = { lage: "som_i_dag", lasare: false };

/**
 * Hörnets läge för den som tittar, ur serverns session (uppgift 4.5,
 * lib/snajp/startchatt.ts). Anropas av rotlayouten utanför kundens domän.
 *
 * Utan brytaren läses ingen session alls, så att sidan är exakt som förut.
 * `resolveDashboardState` avdupliceras per request, så att appens egen layout
 * inte frågar en gång till. Ett fel i uppslaget ger den publika chatten, aldrig
 * hjälprutan.
 */
export async function startchattForBesokaren(): Promise<Startlage> {
  if (!chattHjalpPa()) return SOM_I_DAG;
  try {
    const state = await resolveDashboardState();
    const lage = startchatt(true, state);
    return { lage, lasare: lage === "hjalp" && state.arLasare === true };
  } catch {
    return { lage: "anonym", lasare: false };
  }
}
