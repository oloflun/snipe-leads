/**
 * Förhandsvisningens svar för skalet (steg 4.1): leadsnotiserna och Byt kunds
 * kundlista. Samma form som backenden:
 *
 * - `GET  /api/snajp-support/leads/notiser/antal` → `{ olasta }`
 * - `GET  /api/snajp-support/leads/notiser?limit=` → `{ notiser, olasta }`
 *   (snajp-support/app/api/leads_konversationer.py: notiser)
 * - `POST /api/snajp-support/leads/notiser/last` `{ ids? }` → `{ lasta, olasta }`
 * - `GET  /api/admin/kunder` → `{ tenants: [{ slug, name }] }` (app/api/admin/kunder/route.ts)
 *
 * Påhittade bolag, märkta som exempel här och bara här. Notiserna kommer ur
 * konversationernas exempel (svar/konversationer.ts). Markera som lästa ändrar
 * datan, så att räknaren och listan följer med tills sidan laddas om.
 */
// Notiserna är konversationernas händelser, så att en öppnad tråd släcker sina.
import { markeraNotiserLasta, notiser, olastaNotiser } from "./konversationer";

const KUNDER = [
  { slug: "exempelbolaget", name: "Exempelbolaget AB" },
  { slug: "hittepa-bygg", name: "Hittepå Bygg AB" },
  { slug: "latsas-logistik", name: "Låtsas Logistik AB" },
  { slug: "attrapp-energi", name: "Attrapp Energi AB" },
  { slug: "skissad-verkstad", name: "Skissad Verkstad AB" },
  { slug: "demokontot", name: "Demokontot" }
];

function json(kropp: unknown, status = 200) {
  return new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
}

/** Svarar på skalets vägar, och `null` för allt annat. */
export function svaraSkalet(url: URL, init?: RequestInit): Promise<Response> | null {
  const metod = (init?.method ?? "GET").toUpperCase();
  const vag = url.pathname;
  const vanta = <T,>(svar: () => T) => new Promise<T>((r) => setTimeout(() => r(svar()), 160));

  if (vag === "/api/snajp-support/leads/notiser/antal" && metod === "GET") {
    return vanta(() => json({ olasta: olastaNotiser() }));
  }
  if (vag === "/api/snajp-support/leads/notiser" && metod === "GET") {
    const grans = Math.max(1, Math.min(Number(url.searchParams.get("limit") ?? 30) || 30, 100));
    return vanta(() => json({ notiser: notiser(grans), olasta: olastaNotiser() }));
  }
  if (vag === "/api/snajp-support/leads/notiser/last" && metod === "POST") {
    return vanta(() => {
      const kropp = (() => {
        try {
          return JSON.parse(String(init?.body ?? "{}")) as { ids?: string[] | null };
        } catch {
          return {};
        }
      })();
      const lasta = markeraNotiserLasta(kropp.ids ?? null);
      return json({ lasta, olasta: olastaNotiser() });
    });
  }
  if (vag === "/api/admin/kunder" && metod === "GET") {
    return vanta(() => json({ tenants: KUNDER }));
  }
  return null;
}
