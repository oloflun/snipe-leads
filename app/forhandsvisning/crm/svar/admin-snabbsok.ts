/**
 * Förhandsvisningens svar för Sök bolag under Logg › Testkörningar, i leads-API:ts form
 * (`snajp-support/app/api/leads.py`):
 *
 * - `POST /leads/runs/batch` med `scope: "sok"` → 202 `{ jobs: [{ job_id }], scope, count: 0,
 *   overrides, is_test, struktur, fase: "soker" }` (start_batch_run)
 * - `GET /leads/jobb/{id}` → `{ status, result, error }`; klart: `result` är grenen `sok` i
 *   `_run_batch`: `{ fase: "klar", prospects, count, utan_kontakt }`, bara bolagsnivå och
 *   kontaktväg, inget ur webbplatsbedömningen. 404 `Jobbet finns inte eller har städats bort.`
 *
 * Svarar bara på sidorna under `/admin/logg` och bara på sökningens egna jobb, så att
 * körningarnas svar (svar/korningar.ts) står orörda. Jobbets id bär läget och starttiden,
 * så att utfallet står kvar efter en omladdning, som mot backenden (som har jobbet en timme).
 *
 * Lägen i adressen: `?snabbsok=tom` (inga bolag med kontaktväg, två utan), `?snabbsok=fel`
 * (jobbet fäller med backendens text) och `?snabbsok=startfel` (starten svarar 422 med
 * FastAPI:s `detail`). Utan läge: sex bolag med kontaktväg och ett utan.
 *
 * Exempel: alla bolag, personer och adresser är påhittade (domänen .test), märkta som exempel
 * här och bara här.
 */

const PREFIX = "00000000-0000-4000-5000-";
const LAGEN = ["ok", "tom", "fel"] as const;
type Lage = (typeof LAGEN)[number];
/** Sökningen tar några sekunder, så att förloppet syns. */
const SOKTID = 5000;

const TRAFFAR = [
  { company_name: "Exempelbygg i Skåne AB", website: "https://exempelbygg.test", ort: "Malmö", contact_name: "Kim Exempel", contact_role: "VD", contact_email: "kim@exempelbygg.test", contact_level: "named_role_match", contact_form_url: null },
  { company_name: "Låtsasbyggarna AB", website: "https://latsasbyggarna.test", ort: "Lund", contact_name: "Robin Prov", contact_role: "Platschef", contact_email: "robin.prov@latsasbyggarna.test", contact_level: "named_other", contact_form_url: null },
  { company_name: "Provhus Syd AB", website: "https://provhussyd.test", ort: "Helsingborg", contact_name: null, contact_role: null, contact_email: "info@provhussyd.test", contact_level: "role_address", contact_form_url: null },
  { company_name: "Fiktiva Fasader AB", website: "https://fiktivafasader.test", ort: "Kristianstad", contact_name: null, contact_role: null, contact_email: null, contact_level: "contact_form", contact_form_url: "https://fiktivafasader.test/kontakt" },
  { company_name: "Skissade Tak och Bygg AB", website: "https://skissadetak.test", ort: "Ystad", contact_name: "Alex Test", contact_role: "Ägare", contact_email: "alex@skissadetak.test", contact_level: "named_role_match", contact_form_url: null },
  { company_name: "Attrappbyggen i Norr AB", website: null, ort: "Trelleborg", contact_name: null, contact_role: null, contact_email: "kontakt@attrappbyggen.test", contact_level: null, contact_form_url: null }
].map((t, i) => ({ prospect_id: `${PREFIX}${String(900000000000 + i).slice(-12)}`, ...t }));

function json(kropp: unknown, status = 200) {
  return new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
}

/** `snabbsok-<läge>-<starttid>`: jobbet går att läsa ur sitt id, också efter en omladdning. */
function lasId(id: string): { lage: Lage; start: number } | null {
  const m = id.match(/^snabbsok-(ok|tom|fel)-(\d+)$/);
  return m ? { lage: m[1] as Lage, start: Number(m[2]) } : null;
}

/** Svarar på sökningens vägar på loggens sidor, och `null` för allt annat. */
export function svaraAdminSnabbsok(url: URL, init?: RequestInit): Promise<Response> | null {
  if (typeof window === "undefined" || !window.location.pathname.includes("/admin/logg")) return null;
  const metod = (init?.method ?? "GET").toUpperCase();
  const vag = url.pathname;
  const vanta = (svar: () => Response, ms = 400) => new Promise<Response>((r) => setTimeout(() => r(svar()), ms));

  if (vag === "/api/snajp-support/leads/runs/batch" && metod === "POST") {
    let kropp: Record<string, unknown> = {};
    try {
      kropp = typeof init?.body === "string" ? (JSON.parse(init.body) as Record<string, unknown>) : {};
    } catch {
      kropp = {};
    }
    if (kropp.scope !== "sok") return null;
    const valt = new URLSearchParams(window.location.search).get("snabbsok");
    if (valt === "startfel") {
      return vanta(() => json({ detail: "Arbetsytan har ingen sparad målgrupp än. Lägg till bransch eller område i inställningarna och sök igen." }, 422));
    }
    const lage: Lage = (LAGEN as readonly string[]).includes(valt ?? "") ? (valt as Lage) : "ok";
    const overrides = (kropp.overrides ?? null) as Record<string, unknown> | null;
    return vanta(
      () => json({ jobs: [{ job_id: `snabbsok-${lage}-${Date.now()}` }], scope: "sok", count: 0, overrides, is_test: kropp.is_test === true, struktur: kropp.struktur ?? "a", fase: "soker" }, 202),
      600
    );
  }

  const jobb = vag.match(/^\/api\/snajp-support\/leads\/jobb\/(snabbsok-[^/]+)$/);
  if (jobb && metod === "GET") {
    return vanta(() => {
      const j = lasId(decodeURIComponent(jobb[1]));
      if (!j || Date.now() - j.start > 3_600_000) return json({ detail: "Jobbet finns inte eller har städats bort." }, 404);
      if (Date.now() - j.start < SOKTID) return json({ status: "processing", result: null, error: null });
      if (j.lage === "fel") {
        return json({ status: "failed", result: null, error: "Sökningen hittade inga bolag i målgruppen. Kontrollera stavningen på orterna eller bredda bransch eller område och sök igen." });
      }
      const prospects = j.lage === "tom" ? [] : TRAFFAR;
      return json({ status: "completed", result: { fase: "klar", prospects, count: prospects.length, utan_kontakt: j.lage === "tom" ? 2 : 1 }, error: null });
    }, 200);
  }
  return null;
}
