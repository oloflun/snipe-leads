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
 * Granskningen 2026-12-02 (utskicket i raden och räkningen), samma svarsform som backenden:
 *
 * - `?ko=tomtutkast`: det första svaret att godkänna har tom text, det första Iris-utkastet
 *   tom text och det andra ingen ämnesrad (raden har då ingen Godkänn).
 * - `?ko=andrad`: utkastet ändras medan bekräftelsen står öppen: den omläsning som görs
 *   precis före sändningen (`GET /inbox/{id}`, `GET /leads/queue` efter den första) bär
 *   en ny mening.
 * - `?ko=redan`: godkännandet möter ett utkast som redan hanterats någon annanstans
 *   (drafts.py: 409 "Utkastet är redan godkänt."; leads.py: 200 `utfall: redan_hanterad`).
 * - `?ko=fel`: godkännandet får inget svar från backenden (504 utan kropp), så det är
 *   okänt om mejlet gick ut; omläsningen visar att utkastet fortfarande väntar.
 * - `?ko=tak`: Eskalerat svarar med 50 ärenden, backendens standardtak (inbox.py).
 * - `?ko=halvgrupp`: avbockningen av en larmgrupp faller på det tredje larmet
 *   (`POST /inbox/{id}/hanterad` svarar 503).
 *
 * Lägena gäller aldrig i den publika demon (/demo). Påhittade kvitton och ärenden,
 * märkta som exempel här och bara här.
 */
import { arPublikDemo } from "@/lib/crm/forhandsvisning";
import { svaraArenden } from "./arenden";
import { svaraUppfoljningar } from "./uppfoljningar";
import { svaraUtkast } from "./utkast";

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

const LAGEN = ["tom", "utkastfel", "tomtutkast", "andrad", "redan", "fel", "tak", "halvgrupp"] as const;
type Lage = (typeof LAGEN)[number];

function lage(): Lage | null {
  if (typeof window === "undefined" || arPublikDemo(window.location.pathname)) return null;
  if (!window.location.pathname.endsWith("/att-gora")) return null;
  const v = new URLSearchParams(window.location.search).get("ko");
  return (LAGEN as readonly string[]).includes(v ?? "") ? (v as Lage) : null;
}

const paAttGora = () => typeof window !== "undefined" && window.location.pathname.endsWith("/att-gora");

/** Ett svar från en annan svarsfil, med kroppen ändrad (samma status och rubriker). */
function andra<T>(svar: Promise<Response> | null, fn: (k: T) => T): Promise<Response> | null {
  if (!svar) return null;
  return svar.then(async (r) => json(fn((await r.json().catch(() => ({}))) as T), r.status));
}

const TILLAGG = "\n\nTillägg från en kollega: vi bjuder på frakten den här gången.";
let koLasningar = 0;
let avbockningar = 0;

/** Exempelärenden för taket: 50 påhittade eskalerade ärenden. */
const TAKRADER = Array.from({ length: 50 }, (_, i) => ({
  id: `tak-${i + 1}`,
  from_email: `kund${i + 1}@exempel.test`,
  from_name: `Kund ${i + 1}`,
  subject: `Fråga om leverans ${i + 1}`,
  received_at: new Date(nu - (i + 1) * 47 * 60_000).toISOString(),
  status: "escalated",
  classification: null,
  draft: null,
  is_test: false,
  hanterad_at: null,
  klass: "support",
  klass_kalla: "regel",
  attachment_count: 0,
  has_image: false
}));

type Inkorg = { emails: { id: string; draft?: { content: string } | null }[] };
type Ko = { items: { id: string; subject?: string | null; brodtext?: string | null; body?: string | null; created_at?: string | null }[] };

/** Granskningskön som kedjan i Forhandsvisning.tsx svarar den: uppföljningarna lägger sin text först, sedan utkasten. */
function iriskon(url: URL, init?: RequestInit): Promise<Response> | null {
  void svaraUppfoljningar(url, init);
  return svaraUtkast(url, init);
}

/** Svarar på Att görs egna lägen och kvittona, och `null` för allt annat. */
export function svaraAttGora(url: URL, init?: RequestInit): Promise<Response> | null {
  if (!url.pathname.startsWith("/api/snajp-support/") || !paAttGora()) return null;
  const v = url.pathname.slice("/api/snajp-support".length);
  const metod = (init?.method ?? "GET").toUpperCase();
  const l = lage();
  const status = url.searchParams.get("status");

  if (metod === "POST") {
    const godkann = /^\/drafts\/[^/]+\/approve$/.test(v);
    const irisGodkann = /^\/leads\/queue\/[^/]+\/approve$/.test(v);
    if (l === "redan" && godkann) return vanta(() => json({ detail: "Utkastet är redan godkänt." }, 409), 700);
    if (l === "redan" && irisGodkann) {
      return vanta(() => json({ id: v.split("/")[3], status: "redan_hanterad", utfall: "redan_hanterad", besked: "Utkastet är redan hanterat.", skal: null }), 700);
    }
    if (l === "fel" && (godkann || irisGodkann)) return vanta(() => new Response("", { status: 504 }), 900);
    if (l === "halvgrupp" && /^\/inbox\/[^/]+\/hanterad$/.test(v)) {
      avbockningar += 1;
      if (avbockningar === 3) return vanta(() => json({ detail: "Inkorgen svarade inte just nu." }, 503), 400);
    }
    return null;
  }
  if (metod !== "GET") return null;

  if (v === "/kvitton") return vanta(() => json({ kvitton: l === "tom" ? [] : KVITTON }));
  if (l === "utkastfel" && v === "/leads/queue") return vanta(() => json({ detail: "Granskningskön gick inte att hämta just nu." }, 503));
  if (l === "tak" && v === "/inbox" && status === "escalated") return vanta(() => json({ emails: TAKRADER, category_counts: {}, status_counts: { escalated: 50 }, visar_test_i_arenden: false }));
  if (l === "tomtutkast") {
    if (v === "/inbox" && status === "awaiting_approval") {
      return andra<Inkorg>(svaraArenden(url, init), (k) => ({ ...k, emails: k.emails.map((m, i) => (i === 0 && m.draft ? { ...m, draft: { ...m.draft, content: "" } } : m)) }));
    }
    if (v === "/leads/queue") {
      // Kön visar det som väntat längst först: de två äldsta får bristerna, så att de syns överst.
      return andra<Ko>(iriskon(url, init), (k) => {
        const aldst = [...k.items].sort((a, b) => String(a.created_at ?? "").localeCompare(String(b.created_at ?? ""))).map((it) => it.id);
        return { ...k, items: k.items.map((it) => (it.id === aldst[0] ? { ...it, brodtext: "", body: "" } : it.id === aldst[1] ? { ...it, subject: "" } : it)) };
      });
    }
  }
  if (l === "andrad") {
    if (/^\/inbox\/[^/]+$/.test(v)) {
      return andra<{ draft?: { content: string; status: string } | null }>(svaraArenden(url, init), (m) =>
        m.draft && m.draft.status === "pending" ? { ...m, draft: { ...m.draft, content: `${m.draft.content.trimEnd()}${TILLAGG}` } } : m
      );
    }
    if (v === "/leads/queue") {
      koLasningar += 1;
      if (koLasningar > 1) {
        return andra<Ko>(iriskon(url, init), (k) => ({ ...k, items: k.items.map((it) => ({ ...it, brodtext: `${(it.brodtext ?? "").trimEnd()}${TILLAGG}` })) }));
      }
    }
  }
  if (l !== "tom") return null;
  if (v === "/inbox") return vanta(() => json({ emails: [], category_counts: {}, status_counts: {}, visar_test_i_arenden: false }));
  if (v === "/leads/queue") return vanta(() => json({ items: [], signatur: null }));
  if (v === "/leads/samtal/antal") return vanta(() => json({ aterkoppling: 0, ring: 0 }));
  return null;
}
