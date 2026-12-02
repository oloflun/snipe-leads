/**
 * Förhandsvisningens svar för Att göra (steg 5.10). Köerna läser i övrigt SAMMA svar
 * som sina vyer (svar/arenden.ts, konversationer.ts, utkast.ts och iris.ts,
 * samtal.ts), så att kön och vyn raden leder till visar samma rader. Här står bara
 * det som inget annat svar bär, och bara på sidan Att göra:
 *
 * - `GET /kvitton?fran=&till=` → `{ kvitton }` (kvitton.py, `GET /api/kvitton`) för
 *   arbetsytor med produkten (`?produkter=leads,support,bookkeeping`).
 * - `?ko=tom`: varje kö tom (`/inbox?status=`, `/inbox?klass=lead`, `/leads/queue`,
 *   `/leads/samtal/antal`, `/kvitton`), för tomläget "Inget väntar på dig".
 * - `?ko=utkastfel`: `/leads/queue` svarar 503, så att en kö faller medan de andra står.
 *   (`?arenden=fel` i svar/arenden.ts fäller kundtjänstens tre köer.)
 *
 * Lägena gäller aldrig i den publika demon (/demo). Påhittade kvitton, märkta som
 * exempel här och bara här.
 */
import { arPublikDemo } from "@/lib/crm/forhandsvisning";

const nu = Date.now();
const datum = (dagar: number) => new Date(nu - dagar * 864e5).toISOString().slice(0, 10);

function json(kropp: unknown, status = 200) {
  return new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
}
const vanta = (svar: () => Response, ms = 220) => new Promise<Response>((r) => setTimeout(() => r(svar()), ms));

/** Exempelkvitton (kvitton.py: `Kvitto`). Status `klar` räknas inte som att granska. */
const KVITTON = [
  { id: "kv-1", datum: datum(3), motpart: "Exempelkontoret AB", filnamn: "faktura-1042.pdf", brutto: "1250.00", valuta: "SEK", status: "granska", kategorietikett: "Kontorsmaterial" },
  { id: "kv-2", datum: datum(9), motpart: null, filnamn: "kvitto-taxi.jpg", brutto: "389.50", valuta: "SEK", status: "ny", kategorietikett: "Resor" },
  { id: "kv-3", datum: datum(14), motpart: "Exempelhotellet", filnamn: "hotell.pdf", brutto: null, valuta: null, status: "granska", kategorietikett: null },
  { id: "kv-4", datum: datum(20), motpart: "Exempelbyrån AB", filnamn: "faktura-77.pdf", brutto: "4800.00", valuta: "SEK", status: "klar", kategorietikett: "Tjänster" }
];

function lage(): "tom" | "utkastfel" | null {
  if (typeof window === "undefined" || arPublikDemo(window.location.pathname)) return null;
  if (!window.location.pathname.endsWith("/att-gora")) return null;
  const v = new URLSearchParams(window.location.search).get("ko");
  return v === "tom" || v === "utkastfel" ? v : null;
}

const paAttGora = () => typeof window !== "undefined" && window.location.pathname.endsWith("/att-gora");

/** Svarar på Att görs egna lägen och kvittona, och `null` för allt annat. */
export function svaraAttGora(url: URL, init?: RequestInit): Promise<Response> | null {
  if (!url.pathname.startsWith("/api/snajp-support/") || !paAttGora()) return null;
  const v = url.pathname.slice("/api/snajp-support".length);
  const metod = (init?.method ?? "GET").toUpperCase();
  if (metod !== "GET") return null;
  const l = lage();
  if (v === "/kvitton") return vanta(() => json({ kvitton: l === "tom" ? [] : KVITTON }));
  if (l === "utkastfel" && v === "/leads/queue") return vanta(() => json({ detail: "Granskningskön gick inte att hämta just nu." }, 503));
  if (l !== "tom") return null;
  if (v === "/inbox") return vanta(() => json({ emails: [], category_counts: {}, status_counts: {}, visar_test_i_arenden: false }));
  if (v === "/leads/queue") return vanta(() => json({ items: [], signatur: null }));
  if (v === "/leads/samtal/antal") return vanta(() => json({ aterkoppling: 0, ring: 0 }));
  return null;
}
