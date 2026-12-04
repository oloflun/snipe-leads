/**
 * Förhandsvisningens lägen för rutan Pågår och översikternas widget (Antons beställning
 * 2026-12-03, components/crm/app/pagar/). Den här filen svarar inte själv: den justerar
 * svaren från de andra svarsfilerna, så att formen förblir backendens:
 *
 * - `GET /api/snajp-support/crm/oversikt` → `korningar` (synkens körningar)
 * - `GET /api/snajp-support/crm/v1/sync/runs` → `data` (samma körningar i Synk)
 * - `GET /api/snajp-support/leads/korningar` → `korningar` (Iris-liggaren, svar/korningar.ts)
 * - `GET /api/snajp-support/chattar` → `chattar` (de överlämnade samtalen, svar/overlamnade.ts)
 *
 * Läget står i adressen, `?pagar=<läge>`:
 *
 * - `inget`: inget pågår. Synken blev klar för tre timmar sedan och är det senaste som hänt.
 * - `synk`: bara synken, med ett förlopp som rör sig vid varje hämtning tills den blir klar.
 * - `korning`: en Iris-körning pågår (svar/korningar.ts låter den leverera ett lead var åttonde sekund).
 * - `samtal`: överlämnade samtal väntar på en människa.
 * - `flera`: allt samtidigt: samtalen, körningen och synken.
 * - `klart`: en körning blev klar för två minuter sedan, inget pågår.
 *
 * Utan läge är svaren orörda. Aldrig i den publika demon (/demo): där visas exempeldatan
 * som den är, med körningen som går. Allt är påhittat och märkt som exempel här och bara här.
 */
import { arPublikDemo } from "@/lib/crm/forhandsvisning";

type Lage = "inget" | "synk" | "korning" | "samtal" | "flera" | "klart";
const LAGEN: Lage[] = ["inget", "synk", "korning", "samtal", "flera", "klart"];

function lage(): Lage | null {
  if (typeof window === "undefined" || arPublikDemo(window.location.pathname)) return null;
  const v = new URLSearchParams(window.location.search).get("pagar");
  return LAGEN.includes(v as Lage) ? (v as Lage) : null;
}

type Antal = { total: number; created: number; updated: number; unchanged: number; skipped: number; conflicts: number; removed: number };
type Synkkorning = { id: string; status: string; counts: Antal; created_at: string | null; completed_at: string | null };
type Liggarrad = {
  job_id: string;
  status: string;
  completed_at: string | null;
  updated_at: string | null;
  korning: (Record<string, unknown> & { klar?: boolean; vilande?: unknown; mal?: number; levererade?: number }) | null;
};

const SEDAN = (minuter: number) => new Date(Date.now() - minuter * 60_000).toISOString();
const klara = (a: Antal) => a.created + a.updated + a.unchanged + a.skipped + a.conflicts;

/** Synkens förlopp i lägena synk och flera: 37 poster per hämtning, sedan klar. */
let synkKlara: number | null = null;
let synkKlarVid: string | null = null;

function justeraSynk(k: Synkkorning, l: Lage): Synkkorning {
  const total = Math.max(k.counts.total, 900);
  const ovriga = k.counts.created + k.counts.updated + k.counts.skipped + k.counts.conflicts;
  const klar = (vid: string): Synkkorning => ({ ...k, status: "completed", completed_at: vid, counts: { ...k.counts, total, unchanged: total - ovriga } });
  if (l !== "synk" && l !== "flera") return klar(k.completed_at ?? SEDAN(180));
  if (synkKlarVid) return klar(synkKlarVid);
  synkKlara = Math.min(total, (synkKlara ?? klara(k.counts)) + 37);
  if (synkKlara >= total) {
    synkKlarVid = new Date().toISOString();
    return klar(synkKlarVid);
  }
  return { ...k, status: "processing", completed_at: null, counts: { ...k.counts, total, unchanged: synkKlara - ovriga } };
}

/** En körning som arbetar: köad, eller igång utan vila och inte klar. */
const arbetar = (r: Liggarrad) => r.status === "queued" || (r.status === "processing" && !r.korning?.vilande && !r.korning?.klar);

/** Den klara körningen i läget klart (finns i svar/korningar.ts, så att dess sida öppnas). */
const KLAR_KORNING = "00000000-0000-4000-7000-000000000003";

function justeraLiggaren(rader: Liggarrad[], l: Lage): Liggarrad[] {
  if (l === "korning" || l === "flera") return rader;
  const utan = rader.filter((r) => !arbetar(r));
  if (l !== "klart") return utan;
  const nyss = SEDAN(2);
  return utan.map((r) => (r.job_id === KLAR_KORNING ? { ...r, completed_at: nyss, updated_at: nyss } : r));
}

async function skrivOm(svar: Promise<Response>, gor: (kropp: Record<string, unknown>) => Record<string, unknown>): Promise<Response> {
  const r = await svar;
  if (!r.ok) return r;
  try {
    const kropp = (await r.clone().json()) as Record<string, unknown>;
    return new Response(JSON.stringify(gor(kropp)), { status: r.status, headers: { "Content-Type": "application/json" } });
  } catch {
    return r;
  }
}

/**
 * Justerar ett svar efter läget i adressen. Utan läge, för andra vägar än de fyra
 * ovan och för skrivningar lämnas svaret som det är.
 */
export function justeraPagar(url: URL, init: RequestInit | undefined, svar: Promise<Response>): Promise<Response> {
  const l = lage();
  if (!l || (init?.method ?? "GET").toUpperCase() !== "GET") return svar;
  const vag = url.pathname;
  if (vag === "/api/snajp-support/crm/oversikt") {
    return skrivOm(svar, (k) => ({ ...k, korningar: ((k.korningar as Synkkorning[]) ?? []).map((x, i) => (i === 0 ? justeraSynk(x, l) : x)) }));
  }
  if (vag === "/api/snajp-support/crm/v1/sync/runs") {
    return skrivOm(svar, (k) => ({ ...k, data: ((k.data as Synkkorning[]) ?? []).map((x, i) => (i === 0 ? justeraSynk(x, l) : x)) }));
  }
  if (vag === "/api/snajp-support/leads/korningar") {
    return skrivOm(svar, (k) => ({ ...k, korningar: justeraLiggaren((k.korningar as Liggarrad[]) ?? [], l) }));
  }
  if (vag === "/api/snajp-support/chattar" && l !== "samtal" && l !== "flera") {
    return skrivOm(svar, (k) => ({ ...k, chattar: [] }));
  }
  return svar;
}
