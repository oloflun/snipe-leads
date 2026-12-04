/**
 * Förhandsvisningens svar för Admin-översikten (steg 5.14), i adminproxyns form
 * (`/api/admin/[...path]` → backendens `snajp-support/app/api/admin.py`):
 *
 * - `GET /api/admin/tenants` → `{ tenants }` (list_tenants_with_stats: products, tickets, escalated,
 *   runs, test_runs, tokens_in, tokens_out, errors, last_activity, active)
 * - `GET /api/admin/events?limit=` → `{ events }` (list_platform_events, senast först)
 * - `GET /api/admin/plattformsarenden` → `{ arenden }` (felrapporterna ur Hjälprutan)
 * - `GET /api/admin/tenants/{id}/demolank?limit=` → `{ besokare, totalt, resultat }`, utan nyckel runt
 *   (admin.py:tenant_demolank → leads.py:demolankslage). Kundens väg `/leads/demobesok` finns inte
 *   (SEC-08), och förhandsvisningen svarar inte heller på den. En okänd kund svarar som backenden: tomt.
 *
 * Lägen i adressen:
 * `?admin=tom` (inga kunder, inga händelser, inga felrapporter) och `?admin=fel`
 * (proxyn svarar 503, som när master-nyckeln saknas i miljön).
 *
 * Exempel: alla bolag är påhittade, märkta som exempel här och bara här. En rad är helt
 * tom med flit, så att vyns exempeldata (lib/admin/exempeldata.ts) och märket Exempel syns.
 */

import { RADER } from "./iris";

const nu = Date.now();
const iso = (timmar: number) => new Date(nu - timmar * 36e5).toISOString();
const M = 1_000_000;

type Tenant = Record<string, unknown> & { id: string; name: string };

/** Exporterad för Kunder (steg 5.15, svar/admin-kunder.ts), som lägger på registrets datum och ändrar kontots läge. */
export const TENANTS: Tenant[] = [
  { id: "00000000-0000-4000-a000-000000000001", slug: "exempelbolaget", name: "Exempelbolaget AB", active: true, products: ["leads", "support"], tickets: 412, escalated: 6, runs: 38, test_runs: 4, tokens_in: 52 * M, tokens_out: 31 * M, errors: 2, last_activity: iso(2) },
  { id: "00000000-0000-4000-a000-000000000002", slug: "provhandeln", name: "Provhandeln i Norr AB", active: true, products: ["support"], tickets: 1210, escalated: 14, runs: 0, test_runs: 0, tokens_in: 100 * M, tokens_out: 130 * M, errors: 5, last_activity: iso(5) },
  { id: "00000000-0000-4000-a000-000000000003", slug: "latsasbygg", name: "Låtsasbygg AB", active: true, products: ["leads"], tickets: 0, escalated: 0, runs: 64, test_runs: 2, tokens_in: 50 * M, tokens_out: 80 * M, errors: 0, last_activity: iso(20) },
  { id: "00000000-0000-4000-a000-000000000004", slug: "fiktiva-fastigheter", name: "Fiktiva Fastigheter AB", active: true, products: ["leads"], tickets: 0, escalated: 0, runs: 12, test_runs: 0, tokens_in: 4 * M, tokens_out: 2 * M, errors: 0, last_activity: iso(31 * 24) },
  { id: "00000000-0000-4000-a000-000000000005", slug: "pahittade-partners", name: "Påhittade Partners HB", active: true, products: [], tickets: 0, escalated: 0, runs: 3, test_runs: 0, tokens_in: 1 * M, tokens_out: 1 * M, errors: 1, last_activity: iso(30) },
  { id: "00000000-0000-4000-a000-000000000006", slug: "skissforetaget", name: "Skissföretaget AB", active: true, products: null, tickets: 88, escalated: 1, runs: 0, test_runs: 0, tokens_in: 6 * M, tokens_out: 3 * M, errors: 0, last_activity: iso(9) },
  { id: "00000000-0000-4000-a000-000000000007", slug: "exempelverkstaden", name: "Exempelverkstaden AB", active: true, products: ["support"], tickets: 0, escalated: 0, runs: 0, test_runs: 0, tokens_in: 0, tokens_out: 0, errors: 0, last_activity: null },
  { id: "00000000-0000-4000-a000-000000000008", slug: "testkund-exempel", name: "Testarbetsyta Exempel", active: true, products: ["leads"], tickets: 0, escalated: 0, runs: 0, test_runs: 9, tokens_in: 3 * M, tokens_out: 2 * M, errors: 0, last_activity: iso(26) },
  { id: "00000000-0000-4000-a000-000000000009", slug: "mockupmedia", name: "Mockupmedia AB", active: false, products: ["support"], tickets: 20, escalated: 0, runs: 0, test_runs: 0, tokens_in: 1 * M, tokens_out: 1 * M, errors: 0, last_activity: iso(70) }
];

const EVENTS = [
  { id: "e1", tenant_slug: "provhandeln", level: "error", source: "leads.research", message: "ScrapeGraph svarade 429 (Too Many Requests)", detail: {}, run_id: "00000000-0000-4000-b000-000000000001", created_at: iso(3) },
  { id: "e2", tenant_slug: "provhandeln", level: "error", source: "leads.research", message: "ScrapeGraph svarade 429 (Too Many Requests)", detail: {}, run_id: null, created_at: iso(9) },
  { id: "e3", tenant_slug: "latsasbygg", level: "error", source: "leads.research", message: "ScrapeGraph svarade 429 (Too Many Requests)", detail: {}, run_id: null, created_at: iso(30) },
  { id: "e4", tenant_slug: "exempelbolaget", level: "error", source: "support.smtp", message: "SMTP-anslutningen avbröts innan svaret skickades", detail: {}, run_id: null, created_at: iso(14) },
  { id: "e5", tenant_slug: null, level: "error", source: "scheduler", message: "Ett schemalagt jobb tog längre tid än 10 minuter", detail: {}, run_id: null, created_at: iso(50) },
  { id: "e6", tenant_slug: "exempelbolaget", level: "warning", source: "leads.kontakt", message: "Ingen kontaktmejl hittades på sajten", detail: {}, run_id: null, created_at: iso(20) },
  { id: "e7", tenant_slug: "skissforetaget", level: "warning", source: "support.kb", message: "Kunskapsbasen saknar svar på en återkommande fråga", detail: {}, run_id: null, created_at: iso(40) },
  { id: "e8", tenant_slug: "pahittade-partners", level: "info", source: "admin.impersonation", message: "Plattformsadmin öppnade arbetsytan för Påhittade Partners HB.", detail: {}, run_id: null, created_at: iso(4) },
  { id: "e9", tenant_slug: "provhandeln", level: "error", source: "support.smtp", message: "Gammalt fel utanför fönstret", detail: {}, run_id: null, created_at: iso(10 * 24) }
];

const arende = (nr: number, status: string, timmar: number) => ({
  id: `00000000-0000-4000-c000-${String(nr).padStart(12, "0")}`,
  nummer: `F-00${nr}`,
  status,
  sida: "/dashboard/leads/alla",
  gjorde: "Exempel: öppnade ett lead.",
  created_at: iso(timmar),
  updated_at: iso(timmar / 2),
  vantar_pa_kund: false,
  testversion_url: null,
  rapportor_user_id: "00000000-0000-4000-d000-000000000001",
  rapportor_namn: "Kim Exempel",
  kund_workspace_id: "00000000-0000-4000-d000-000000000002",
  kund_tenant_slug: "exempelbolaget",
  vy: "admin",
  roll: "owner",
  besok_av_admin: false,
  hande: "Exempel: panelen öppnades inte.",
  vantade: "Exempel: att panelen skulle öppnas.",
  har_bild: false,
  handelser: []
});

const ARENDEN = [arende(51, "mottagen", 6), arende(50, "undersoks", 30), arende(49, "stangd", 120)];

// Exempel: demolänkens besökare är leads ur Iris påhittade lista (svar/iris.ts).
const BESOKARE = [0, 2, 5, 7, 9, 13].map((i, n) => ({
  foretag: RADER[i].company_name,
  kontakt: RADER[i].contact_name,
  struktur: n % 2 ? "b" : "a",
  prospect_id: RADER[i].id,
  erbjudande: n % 3 ? "Testa gratis" : "Höstpris på växeln",
  klick: 1 + (n % 3),
  besok: n < 3 ? 1 + n : 0,
  forsta_klick: iso(30 + n * 20),
  senaste_klick: iso(2 + n * 15),
  forsta_besok: n < 3 ? iso(28 + n * 20) : null,
  senaste_besok: n < 3 ? iso(1.5 + n * 15) : null,
  skanner_misstankt: n === 5
}));

const arm = (nyckel: string, namn: string, skickade: number, klick: number, besok: number) => ({
  nyckel,
  namn,
  skickade,
  klick,
  besok,
  klick_andel: skickade ? klick / skickade : null,
  besok_andel: skickade ? besok / skickade : null
});

/** Demolänken i backendens form (leads.py:demolankslage). Bara Exempelbolaget AB har länkar. */
function demolank(tenantId: string, limit: number) {
  if (tenantId !== TENANTS[0].id) return { besokare: [], totalt: { lankar: 0, klickade: 0, besokta: 0, konton: 0 }, resultat: { armar: [], strukturer: [] } };
  return {
    // Den första besökaren har skapat konto, så att rutans tredje tal och listans märkning syns.
    besokare: BESOKARE.slice(0, limit).map((b, i) => ({ ...b, konto: i === 0 && b.besok > 0 })),
    totalt: { lankar: 86, klickade: BESOKARE.length, besokta: BESOKARE.filter((b) => b.besok > 0).length, konton: BESOKARE[0]?.besok ? 1 : 0 },
    resultat: {
      armar: [arm("testa_gratis", "Testa gratis", 52, 4, 2), arm("hostpris", "Höstpris på växeln", 34, 2, 1)],
      strukturer: [arm("a", "A", 46, 3, 2), arm("b", "B", 40, 3, 1)]
    }
  };
}

function json(kropp: unknown, status = 200) {
  return new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
}

/** Svarar på Admin-översiktens vägar, och `null` för allt annat. */
export function svaraAdmin(url: URL, init?: RequestInit): Promise<Response> | null {
  const metod = (init?.method ?? "GET").toUpperCase();
  const vag = url.pathname;
  const demo = vag.match(/^\/api\/admin\/tenants\/([^/]+)\/demolank$/);
  if (metod !== "GET" || (!demo && !["/api/admin/tenants", "/api/admin/events", "/api/admin/plattformsarenden"].includes(vag))) return null;
  const lage = typeof window === "undefined" ? null : new URLSearchParams(window.location.search).get("admin");
  const vanta = (svar: () => Response) => new Promise<Response>((r) => setTimeout(() => r(svar()), 300));
  if (lage === "fel" && vag !== "/api/admin/plattformsarenden") {
    return vanta(() =>
      json({ error: "SNAJP_MASTER_API_KEY är inte satt i den här miljön. Adminvyn kan inte nå backenden förrän den finns.", configured: false }, 503)
    );
  }
  const tom = lage === "tom";
  if (demo) {
    const grans = Math.max(1, Math.min(Number(url.searchParams.get("limit") ?? 200) || 200, 500));
    return vanta(() => json(demolank(tom ? "" : decodeURIComponent(demo[1]), grans)));
  }
  if (vag === "/api/admin/tenants") return vanta(() => json({ tenants: tom ? [] : TENANTS }));
  if (vag === "/api/admin/events") {
    const grans = Math.max(1, Math.min(Number(url.searchParams.get("limit") ?? 100) || 100, 500));
    return vanta(() => json({ events: tom ? [] : EVENTS.slice(0, grans) }));
  }
  return vanta(() => json({ arenden: tom ? [] : ARENDEN }));
}
