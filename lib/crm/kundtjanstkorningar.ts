/**
 * Kundtjänstens körningar i Support-översikten (`/crm/kundtjanst`, steg 5.13):
 * körningar per vecka, uppskattad kostnad i kronor, dygnsbudgeten, de överlämnade
 * samtalen och listan Per dag (OV-024, OV-028 till OV-030, OV-038, OV-039, OV-041).
 * Ren fil utan `@/`-importer, prövad i kundtjanstkorningar.test.ts.
 *
 * Facit för beteendet är dagens `components/dashboard/Aktivitet.tsx` (supportTal,
 * kpiBudget, kpiOverlamnade, PerDag), och svarets form `GET /usage?days=60`
 * (snajp-support/app/api/usage.py): dagar med körningar och tokens, dagar utan
 * körningar saknas, och budgetens tak (0 = inget tak) och förbrukning senaste 24 h.
 *
 * Kostnaden räknas som dagens app: kundtjänstens tokens in och ut till listpris
 * (`tokenkostnad` i lib/admin/halsa.ts, som vyn lämnar in som `kostnad`: backenden
 * skickar bara tokens), visad med två decimaler och " kr". Iris kostnad ingår inte.
 */
import type { Usagedag } from "./komigang.ts";

export type { Usagedag };

/** `GET /usage`: dagarna och dygnsbudgeten. */
export type Usagesvar = { dagar: Usagedag[]; budget: { tak: number; forbrukat_24h: number } };

/** Kronor för tokens in och ut (lib/admin/halsa.ts: tokenkostnad). */
export type Kostnad = (tokensIn: number, tokensUt: number) => number;

/** Perioden talen gäller, och den de jämförs med. */
export const PERIOD_DYGN = 28;
/** Veckorna i grafen (facit: `mandagar(8)`). */
export const VECKOR = 8;
/** Per dag visar de senaste 30 dygnen. */
export const PER_DAG_DYGN = 30;
/** Så många dagar visas innan Visa alla. */
export const PER_DAG_VISAS = 10;

const DYGN = 864e5;

/** ISO-veckan för ett UTC-datum (samma uträkning som lib/admin/statistik.ts: isoVecka). */
export function isoVecka(dag: Date): number {
  const d = new Date(Date.UTC(dag.getUTCFullYear(), dag.getUTCMonth(), dag.getUTCDate()));
  d.setUTCDate(d.getUTCDate() + 4 - ((d.getUTCDay() + 6) % 7));
  const arsstart = new Date(Date.UTC(d.getUTCFullYear(), 0, 1));
  return Math.ceil(((d.getTime() - arsstart.getTime()) / DYGN + 1) / 7);
}

/** Måndagarna för de `antal` senaste veckorna, äldst först, som lokal midnatt. */
function mandagar(antal: number, nu: number): Date[] {
  const idag = new Date(nu);
  const mandag = new Date(idag.getFullYear(), idag.getMonth(), idag.getDate() - ((idag.getDay() + 6) % 7));
  return Array.from({ length: antal }, (_, i) => new Date(mandag.getFullYear(), mandag.getMonth(), mandag.getDate() - (antal - 1 - i) * 7));
}

function veckoindex(start: Date[], tid: number): number {
  for (let i = start.length - 1; i >= 0; i--) {
    if (tid >= start[i].getTime()) return tid < start[i].getTime() + 7 * DYGN ? i : -1;
  }
  return -1;
}

/** Dagen räknas klockan 12 lokal tid, som facit. */
const dagtid = (d: Usagedag) => new Date(`${d.datum}T12:00:00`).getTime();

export type Periodsumma = { korningar: number; test: number; tokensIn: number; tokensUt: number; kostnad: number };
export type Kundtjanstvecka = { week: string; korningar: number; korningar_test: number };
export type Kundtjanstdag = Usagedag & { kostnad: number };

export type Kundtjanstkorningar = {
  nu: Periodsumma;
  forra: Periodsumma;
  /** Åtta kalenderveckor, äldst först. */
  veckor: Kundtjanstvecka[];
  /** Någon körning (testkörningar inräknade) i veckorna: annars tomläget. */
  harNagot: boolean;
  /** Kostnad per körning i perioden (körningar utan test), eller null utan körningar. */
  perKorning: number | null;
  /** Körningar per dygn i perioden. */
  perDygn: number;
  /** Dagarna med körningar de senaste 30 dygnen, nyast först. */
  dagar: Kundtjanstdag[];
  /** Den största dagens körningar (testkörningar inräknade), för stapeln. */
  storstaDag: number;
};

export function kundtjanstkorningar(dagar: readonly Usagedag[], kostnad: Kostnad, nu: number = Date.now()): Kundtjanstkorningar {
  const fran = nu - PERIOD_DYGN * DYGN;
  const fore = fran - PERIOD_DYGN * DYGN;
  const summa = (lista: readonly Usagedag[]): Periodsumma => {
    const tokensIn = lista.reduce((s, d) => s + d.tokens_in, 0);
    const tokensUt = lista.reduce((s, d) => s + d.tokens_out, 0);
    return {
      korningar: lista.reduce((s, d) => s + d.korningar, 0),
      test: lista.reduce((s, d) => s + d.korningar_test, 0),
      tokensIn,
      tokensUt,
      kostnad: kostnad(tokensIn, tokensUt)
    };
  };
  const start = mandagar(VECKOR, nu);
  const veckor: Kundtjanstvecka[] = start.map((m) => ({ week: `v${isoVecka(new Date(Date.UTC(m.getFullYear(), m.getMonth(), m.getDate())))}`, korningar: 0, korningar_test: 0 }));
  for (const d of dagar) {
    const i = veckoindex(start, dagtid(d));
    if (i < 0) continue;
    veckor[i].korningar += d.korningar;
    veckor[i].korningar_test += d.korningar_test;
  }
  const iNu = summa(dagar.filter((d) => dagtid(d) >= fran));
  const perDag = [...dagar]
    .filter((d) => dagtid(d) >= nu - PER_DAG_DYGN * DYGN)
    .sort((a, b) => b.datum.localeCompare(a.datum))
    .map((d) => ({ ...d, kostnad: kostnad(d.tokens_in, d.tokens_out) }));
  return {
    nu: iNu,
    forra: summa(dagar.filter((d) => dagtid(d) >= fore && dagtid(d) < fran)),
    veckor,
    harNagot: veckor.some((v) => v.korningar + v.korningar_test > 0),
    perKorning: iNu.korningar ? iNu.kostnad / iNu.korningar : null,
    perDygn: iNu.korningar / PERIOD_DYGN,
    dagar: perDag,
    storstaDag: Math.max(1, ...perDag.map((d) => d.korningar + d.korningar_test))
  };
}

export type Budgetlage = { andel: number | null; procent: number | null; lage: "utanTak" | "ok" | "nara" | "nadd" };

/**
 * Dygnsbudgeten (OV-030, OV-039): förbrukat senaste 24 h genom taket. Taket 0 är
 * inget tak. Nära från 80 procent (facit), nådd från 100: då pausar agenten.
 */
export function budgetlage(b: Usagesvar["budget"]): Budgetlage {
  if (!(b.tak > 0)) return { andel: null, procent: null, lage: "utanTak" };
  const andel = b.forbrukat_24h / b.tak;
  return { andel, procent: Math.round(andel * 100), lage: andel >= 1 ? "nadd" : andel >= 0.8 ? "nara" : "ok" };
}

/** En rad ur `GET /chattar` (det som räknas här). */
export type Overlamnat = { customer_id: string; aktiv?: boolean | null; overlamnad_at?: string | null };

/**
 * De överlämnade samtalen (OV-028, OV-039). `alla`, `vantar` och `vilande` räknas
 * som vyn Överlämnade räknar dem (lib/crm/overlamnade.ts: vantar, aktiv som inte
 * är falsk), så att talet och listan bakom det säger samma sak. `senaste` är de som
 * överlämnades de senaste 28 dygnen (facit: kpiOverlamnade); ett samtal som lämnats
 * tillbaka till agenten står inte i svaret och räknas alltså inte.
 */
export function overlamnadeTal(chattar: readonly Overlamnat[], nu: number = Date.now()): { alla: number; vantar: number; vilande: number; senaste: number } {
  const vantar = chattar.filter((c) => c.aktiv !== false).length;
  const fran = nu - PERIOD_DYGN * DYGN;
  const senaste = chattar.filter((c) => {
    if (!c.overlamnad_at) return false;
    const t = new Date(c.overlamnad_at).getTime();
    return t >= fran && t < nu + DYGN;
  }).length;
  return { alla: chattar.length, vantar, vilande: chattar.length - vantar, senaste };
}

/** Kronor som dagens app: två decimaler och " kr" på båda språken. */
export function kronor(varde: number, locale: "sv" | "en"): string {
  return `${new Intl.NumberFormat(locale === "en" ? "en-GB" : "sv-SE", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(varde)} kr`;
}

/**
 * Driftdata (tokens och listprisets modell) syns bara för plattformsadmin i vyn
 * admin, som Driften: aldrig för kunden, i ett kundbesök eller i demon.
 */
export function visaDriftdata(l: { isPlatformAdmin: boolean; vy: string }): boolean {
  return l.isPlatformAdmin && l.vy === "admin";
}
