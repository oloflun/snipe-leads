/**
 * Anropen för felrapporterna och demoförfrågningarna på Admin-översikten. Samma vägar som
 * dagens adminyta (components/admin/Felrapporter.tsx), genom samma adminproxy
 * (`app/api/admin/[...path]/route.ts`):
 *
 * - `GET /api/admin/plattformsarenden` → `{ arenden }`
 * - `GET /api/admin/plattformsarenden/{id}/bild` → `{ bild }` (en data-URL, på adminens begäran)
 * - `GET /api/admin/plattformsarenden/{id}/granskningar/{granskning}/bilder/{vy}` → `{ bild }`: en av
 *   granskarens bilder, på adminens begäran och en i taget (planen 2026-12-13, uppgift 2.6).
 * - `POST /api/admin/plattformsarenden/{id}/status` → hela ärendet med den nya händelsen.
 * - `POST /api/admin/plattformsarenden/{id}/ka/stoppa` → hela ärendet med varven.
 *   De två skrivningar på ett ärende proxyn släpper igenom, och bara för en uuid.
 * - `GET /api/admin/ka/lage` → den kodande agentens paus, spärr och månadskostnad.
 * - `POST /api/admin/ka/paus` (`{ pausad }`) → samma läge efter bytet (planen 2026-12-13,
 *   uppgift 1.9). Proxyns tredje och sista skrivning.
 *
 * Grinden sitter på servern (getPlatformAdmin och master-nyckeln i proxyn,
 * `require_master_key` i backenden), inte här.
 */
import { CrmFel } from "@/lib/crm/api";
import { adminAnrop } from "@/lib/crm/adminanrop";
import { lasBild, type AdminArende, type Statuskropp } from "@/lib/admin/plattformsarenden";
import { granskningsbildvag, type Granskningsbildvy } from "@/lib/crm/granskning";
import { lasAgentlage, type Agentlage } from "@/lib/crm/kodandeagent";
import { readJsonBody } from "@/lib/http/json";

export async function lasFelrapporter(): Promise<AdminArende[]> {
  const arenden = await adminAnrop<AdminArende[] | undefined>("/plattformsarenden", "arenden");
  return Array.isArray(arenden) ? arenden : [];
}

/** Kundens bild till ett ärende. Kastar `CrmFel` (415 när formatet inte visas). */
export async function hamtaBild(id: string): Promise<string> {
  const kropp = await adminAnrop<unknown>(`/plattformsarenden/${encodeURIComponent(id)}/bild`);
  const url = lasBild(kropp);
  if (!url) throw new CrmFel({ sv: "Bilden har ett format som inte visas här.", en: "The image has a format that is not shown here." }, 415, null);
  return url;
}

/** En av granskarens bilder till ett ärende. Kastar `CrmFel` (404 när den gallrats, 415 när formatet inte visas). */
export async function hamtaGranskningsbild(arendeId: string, granskningId: string, vy: Granskningsbildvy): Promise<string> {
  const kropp = await adminAnrop<unknown>(granskningsbildvag(arendeId, granskningId, vy));
  const url = lasBild(kropp);
  if (!url) throw new CrmFel({ sv: "Bilden har ett format som inte visas här.", en: "The image has a format that is not shown here." }, 415, null);
  return url;
}

/** Byter läge. Svarar med hela ärendet; kastar `CrmFel` med backendens förklaring när den finns. */
export async function bytLage(id: string, kropp: Statuskropp): Promise<AdminArende> {
  let svar: Response;
  try {
    svar = await fetch(`/api/admin/plattformsarenden/${encodeURIComponent(id)}/status`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(kropp),
      cache: "no-store"
    });
  } catch {
    throw new CrmFel({ sv: "Det gick inte att nå servern. Försök igen.", en: "The server could not be reached. Try again." }, 0, null);
  }
  const data = await readJsonBody<AdminArende & { detail?: unknown; error?: unknown }>(svar).catch(() => null);
  if (svar.ok && data && typeof data.id === "string") return data;
  // Backendens förklaring (422: meddelande krävs) och proxyns (503: nyckeln saknas) står på svenska, som i dagens adminyta.
  const ord = typeof data?.detail === "string" ? data.detail : typeof data?.error === "string" ? data.error : null;
  throw new CrmFel(
    ord ? { sv: ord, en: `The status was not saved (${svar.status}).` } : { sv: "Läget sparades inte. Försök igen.", en: "The status was not saved. Try again." },
    svar.status,
    null
  );
}

/**
 * Stoppar den kodande agenten för ärendet (`POST /api/admin/plattformsarenden/{id}/ka/stoppa`,
 * planen 2026-12-04 del L4). Svarar med hela ärendet och dess varv.
 */
export async function stoppaAgenten(id: string): Promise<AdminArende> {
  let svar: Response;
  try {
    svar = await fetch(`/api/admin/plattformsarenden/${encodeURIComponent(id)}/ka/stoppa`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}",
      cache: "no-store"
    });
  } catch {
    throw new CrmFel({ sv: "Det gick inte att nå servern. Försök igen.", en: "The server could not be reached. Try again." }, 0, null);
  }
  const data = await readJsonBody<AdminArende>(svar).catch(() => null);
  if (svar.ok && data && typeof data.id === "string") return data;
  throw new CrmFel({ sv: "Agenten stoppades inte. Försök igen.", en: "The agent was not stopped. Try again." }, svar.status, null);
}

/** Den kodande agentens läge (`GET /api/admin/ka/lage`). Kastar `CrmFel` när svaret inte har läget. */
export async function lasAgentlaget(): Promise<Agentlage> {
  const lage = lasAgentlage(await adminAnrop<unknown>("/ka/lage"));
  if (!lage) throw new CrmFel({ sv: "Agentens läge gick inte att läsa.", en: "The agent's status could not be read." }, 502, null);
  return lage;
}

/**
 * Pausar eller återupptar den kodande agenten (`POST /api/admin/ka/paus`). Pausen sparas i
 * databasen och läses av dirigenten varje runda. Svarar med läget efter bytet.
 */
export async function bytAgentpaus(pausad: boolean): Promise<Agentlage> {
  let svar: Response;
  try {
    svar = await fetch("/api/admin/ka/paus", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pausad }),
      cache: "no-store"
    });
  } catch {
    throw new CrmFel({ sv: "Det gick inte att nå servern. Försök igen.", en: "The server could not be reached. Try again." }, 0, null);
  }
  const lage = svar.ok ? lasAgentlage(await readJsonBody<unknown>(svar).catch(() => null)) : null;
  if (lage) return lage;
  throw new CrmFel(
    pausad ? { sv: "Agenten pausades inte. Försök igen.", en: "The agent was not paused. Try again." } : { sv: "Agenten återupptogs inte. Försök igen.", en: "The agent was not resumed. Try again." },
    svar.status,
    null
  );
}
