/**
 * Förhandsvisningens svar för översikterna (den totala, Leads och Support). Samma
 * form som backenden:
 *
 * - `GET /api/snajp-support/analytics/weekly?weeks=` → `{ weeks: [{ week, start, new_leads, replies, sent, tickets, resolved, escalated }] }` (analytics.py)
 * - `GET /api/snajp-support/leads/prospects/fordelning` → `{ antal, status, kontaktvag, provkorda, status_provkorda, status_godkanda }` (leads.py, listvy.fordelning)
 * - `GET /api/snajp-support/leads/konversationer`: svarar svar/konversationer.ts (steg 4.6), så att översikten och
 *   konversationerna visar samma trådar
 * - `GET /api/snajp-support/support/oversikt` → `OversiktSvar` (support_oversikt.py), ur demons data
 * - `GET /api/snajp-support/inbox?limit=` → `{ emails }` (inbox.py)
 *
 * Påhittade bolag, märkta som exempel här och bara här.
 */
import { demoSupportOversikt } from "@/lib/demo/support-oversikt";
import { aktivaRader } from "./iris";

const nu = Date.now();
const iso = (minuter: number) => new Date(nu - minuter * 6e4).toISOString();

function json(kropp: unknown, status = 200) {
  return new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
}

/** Tolv veckor, äldst först. Nya leads kommer i körningarnas takt, svaren i utskickens. */
function veckor(antal: number) {
  const nya = [0, 0, 18, 42, 64, 31, 0, 96, 188, 120, 74, 52];
  const svar = [0, 0, 1, 2, 4, 3, 2, 5, 9, 11, 8, 6];
  const skickade = [0, 0, 12, 30, 51, 40, 22, 70, 140, 162, 118, 90];
  const arenden = [38, 41, 36, 44, 47, 43, 52, 49, 55, 58, 54, 61];
  const losta = [33, 37, 33, 40, 44, 40, 49, 46, 52, 55, 52, 58];
  const iDag = new Date(nu);
  const vecka = (d: Date) => {
    const t = new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()));
    const dag = t.getUTCDay() || 7;
    t.setUTCDate(t.getUTCDate() + 4 - dag);
    const ar = new Date(Date.UTC(t.getUTCFullYear(), 0, 1));
    return Math.ceil(((t.getTime() - ar.getTime()) / 864e5 + 1) / 7);
  };
  return nya.slice(-antal).map((n, i, lista) => {
    const start = new Date(iDag.getTime() - (lista.length - 1 - i) * 7 * 864e5);
    const j = nya.length - lista.length + i;
    return { week: `v${vecka(start)}`, start: start.toISOString(), new_leads: n, replies: svar[j], sent: skickade[j], tickets: arenden[j], resolved: losta[j], escalated: 3 };
  });
}

const INBOX = [
  { id: "e1", subject: "Var är min beställning?", from_name: "Exempelkund", from_email: "kund1@exempel.test", received_at: iso(18), status: "awaiting_approval", classification: { category: "orderstatus" } },
  { id: "e2", subject: "Fel storlek, vill byta", from_name: "Exempelkund", from_email: "kund2@exempel.test", received_at: iso(52), status: "escalated", classification: { category: "retur_reklamation" } },
  { id: "e3", subject: "Faktura saknas", from_name: "Exempelkund", from_email: "kund3@exempel.test", received_at: iso(140), status: "sent", classification: { category: "betalning" } },
  { id: "e4", subject: "Leveranstid till norra Sverige", from_name: "Exempelkund", from_email: "kund4@exempel.test", received_at: iso(260), status: "sent", classification: { category: "leverans" } },
  { id: "e5", subject: "Garantin på laddaren", from_name: "Exempelkund", from_email: "kund5@exempel.test", received_at: iso(400), status: "auto_sent", classification: { category: "garanti" } }
];

/** Svarar på översikternas vägar, och `null` för allt annat. */
export function svaraOversikt(url: URL, init?: RequestInit): Promise<Response> | null {
  const metod = (init?.method ?? "GET").toUpperCase();
  if (metod !== "GET" || !url.pathname.startsWith("/api/snajp-support/")) return null;
  const v = url.pathname.slice("/api/snajp-support".length);
  const vanta = (svar: () => unknown) => new Promise<Response>((r) => setTimeout(() => r(json(svar())), 180));

  if (v === "/analytics/weekly") return vanta(() => ({ weeks: veckor(Math.min(12, Number(url.searchParams.get("weeks") ?? 8))), coverage: null }));
  if (v === "/leads/prospects/fordelning") {
    return vanta(() => {
      // Samma rader som listan visar, så att översiktens tal går att jämföra med den.
      const rader = aktivaRader();
      return {
        antal: rader.length,
        status: rader.reduce<Record<string, number>>((s, r) => ({ ...s, [r.status]: (s[r.status] ?? 0) + 1 }), {}),
        kontaktvag: {
          bada: rader.filter((r) => r.contact_email && r.contact_phone).length,
          mejl: rader.filter((r) => r.contact_email && !r.contact_phone).length,
          telefon: rader.filter((r) => !r.contact_email && r.contact_phone).length,
          saknas: rader.filter((r) => !r.contact_email && !r.contact_phone).length
        },
        // Provkörda leads för sig, som backenden lämnar dem (listvy.fordelning): översikten drar av dem.
        provkorda: rader.filter((r) => r.origin === "test").length,
        status_provkorda: rader.filter((r) => r.origin === "test").reduce<Record<string, number>>((s, r) => ({ ...s, [r.status]: (s[r.status] ?? 0) + 1 }), {}),
        status_godkanda: rader.filter((r) => r.origin !== "test" && r.utkast_status === "godkant").reduce<Record<string, number>>((s, r) => ({ ...s, [r.status]: (s[r.status] ?? 0) + 1 }), {})
      };
    });
  }
  if (v === "/support/oversikt") return vanta(() => demoSupportOversikt());
  if (v === "/inbox") return vanta(() => ({ emails: INBOX.slice(0, Number(url.searchParams.get("limit") ?? 8)), category_counts: {} }));
  return null;
}
