/**
 * Förhandsvisningens svar för bolaget som helsida (planen 2026-12-04, del I steg 3 och 4), i
 * backendens form (snajp-support/app/api/crm_v1_tidslinje.py):
 *
 * - `GET /api/snajp-support/crm/v1/companies/{id}/threads` → `{ data: [...] }`
 * - `GET /api/snajp-support/crm/v1/companies/{id}/meetings` → `{ data: [...] }`
 *
 * Bolaget `b11` (Dummy Transport AB i Forhandsvisning.tsx) är samma bolag som leadet Dummy Transport AB
 * (`RADER[13]` i svar/iris.ts): tråden under Mejl är dess konversation i svar/konversationer.ts, som öppnas
 * läsande, och mötet under Möten är samma möte som på Översikten och i kalendern (svar/kalender.ts).
 * Övriga bolag har inga trådar och inga möten: det tomma läget.
 * Allt är påhittat och märkt som exempel här och bara här.
 */
import { RADER } from "./iris";
import { exempelutkast } from "./iris-utkast";

const tradId = (i: number) => `00000000-0000-4000-c000-${String(100000000000 + i).slice(-12)}`;
/** Bolaget med exempeldata. Dess namn ska vara leadets (RADER[13].company_name): ändra båda ihop. */
const MED_DATA = "b11";

function json(kropp: unknown, status = 200) {
  return new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
}

function tradar() {
  const r = RADER[13];
  return [
    {
      kind: "conversation", id: tradId(13), lead_id: r.id, subject: `Sv: ${r.amne ?? exempelutkast(r.company_name).amne}`,
      last_at: new Date(Date.now() - 24 * 36e5).toISOString(), state: "mote", messages: 3, channel: "mejl"
    }
  ];
}

function moten() {
  const r = RADER[13];
  const m = r.mote;
  if (!m) return [];
  return [
    {
      id: m.id, status: "confirmed", starts_at: m.start, ends_at: m.slut, timezone: m.tidszon, format: m.form,
      participant_name: m.deltagare_namn, conversation_id: tradId(13), lead_id: r.id, deal_id: null
    }
  ];
}

export function svaraBolagsida(url: URL, init?: RequestInit): Promise<Response> | null {
  if ((init?.method ?? "GET").toUpperCase() !== "GET") return null;
  const traff = /^\/api\/snajp-support\/crm\/v1\/companies\/([^/]+)\/(threads|meetings)$/.exec(url.pathname);
  if (!traff) return null;
  const id = decodeURIComponent(traff[1]);
  const data = id !== MED_DATA ? [] : traff[2] === "threads" ? tradar() : moten();
  return Promise.resolve(json({ data }));
}
