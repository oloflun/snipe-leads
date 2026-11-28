/**
 * Förhandsvisningens svar för översikterna (den totala, Leads och Support). Samma
 * form som backenden:
 *
 * - `GET /api/snajp-support/analytics/weekly?weeks=` → `{ weeks: [{ week, start, new_leads, replies, sent, tickets, resolved, escalated }] }` (analytics.py)
 * - `GET /api/snajp-support/leads/prospects/fordelning` → `{ antal, status, kontaktvag }` (leads.py, listvy.fordelning)
 * - `GET /api/snajp-support/leads/konversationer` → `{ konversationer, antal, sammanfattning }` (leads_konversationer.py)
 * - `GET /api/snajp-support/support/oversikt` → `OversiktSvar` (support_oversikt.py), ur demons data
 * - `GET /api/snajp-support/inbox?limit=` → `{ emails }` (inbox.py)
 *
 * Påhittade bolag, märkta som exempel här och bara här.
 */
import { demoSupportOversikt } from "@/lib/demo/support-oversikt";
import { RADER } from "./iris";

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

// Exempel: konversationer med leads ur förhandsvisningens Iris-lista, så att en rad öppnar rätt lead.
const KONVERSATIONER = [
  { i: 2, steg: "svarat", svar: "Hej, låter intressant. Kan ni ringa mig på torsdag förmiddag?", tid: 25, olasta: 1, utkast: true, att_gora: true },
  { i: 5, steg: "mote", svar: "Tack, vi ses den 4 december klockan 10.", tid: 60 * 5, olasta: 0, utkast: false, att_gora: false },
  { i: 8, steg: "svarat", svar: "Vi har redan en leverantör, men skicka gärna en offert.", tid: 60 * 20, olasta: 1, utkast: true, att_gora: true },
  { i: 11, steg: "aterkom", svar: "Hör av er efter nyår, då har vi budgeten klar.", tid: 60 * 30, olasta: 0, utkast: false, att_gora: true },
  { i: 14, steg: "svarat", svar: "Vad kostar det per månad för tio användare?", tid: 60 * 50, olasta: 0, utkast: true, att_gora: true }
].map((k) => {
  const r = RADER[k.i % RADER.length];
  return {
    thread_id: `00000000-0000-4000-c000-${String(100000000000 + k.i).slice(-12)}`,
    prospect_id: r.id,
    company_name: r.company_name,
    contact_name: r.contact_name,
    contact_email: r.contact_email,
    steg: k.steg,
    svarsklass: null,
    aterkom_datum: null,
    aterkom_forfallet: false,
    senaste_svar: { utdrag: k.svar, tid: iso(k.tid) },
    utkast: k.utkast ? { message_id: `m-${k.i}`, subject: "Re: Telefoni för företag", tid: iso(k.tid - 5), flaggat: false } : null,
    olasta: k.olasta,
    antal_meddelanden: 3,
    att_gora: k.att_gora,
    senast: iso(k.tid)
  };
});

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
    return vanta(() => ({
      antal: RADER.length,
      status: RADER.reduce<Record<string, number>>((s, r) => ({ ...s, [r.status]: (s[r.status] ?? 0) + 1 }), {}),
      kontaktvag: {
        bada: RADER.filter((r) => r.contact_email && r.contact_phone).length,
        mejl: RADER.filter((r) => r.contact_email && !r.contact_phone).length,
        telefon: RADER.filter((r) => !r.contact_email && r.contact_phone).length,
        saknas: RADER.filter((r) => !r.contact_email && !r.contact_phone).length
      }
    }));
  }
  if (v === "/leads/konversationer") {
    return vanta(() => ({
      konversationer: KONVERSATIONER,
      antal: { alla: KONVERSATIONER.length, att_gora: KONVERSATIONER.filter((k) => k.att_gora).length, utkast: KONVERSATIONER.filter((k) => k.utkast).length, mote: 1 },
      sammanfattning: {
        nya_svar: KONVERSATIONER.filter((k) => k.olasta && k.senaste_svar).length,
        utkast_vantar: KONVERSATIONER.filter((k) => k.utkast).length,
        moten: KONVERSATIONER.filter((k) => k.steg === "mote").length,
        aterkom_idag: 0
      }
    }));
  }
  if (v === "/support/oversikt") return vanta(() => demoSupportOversikt());
  if (v === "/inbox") return vanta(() => ({ emails: INBOX.slice(0, Number(url.searchParams.get("limit") ?? 8)), category_counts: {} }));
  return null;
}
