/**
 * Loggen i Snajp CRM (steg 5.16, `/crm/admin/logg`, AD-080 till AD-094, AD-130, AD-131,
 * KV-172, LK-134): det vyerna räknar ut ur adminens körningar och händelser, utan
 * gränssnitt, så att `node --test` kan pröva det.
 *
 * Beteendet är dagens (app/admin/korningar, korningar/[id], handelser, agentanvandning,
 * components/admin/KorningsOversikt.tsx, HandelseOversikt.tsx, Handelselista.tsx,
 * AgentAnvandning.tsx och KostnadOversikt.tsx): samma hämtningar och tak, samma fönster
 * (dagarna räknas bakåt från den senaste raden, inte från klockan), samma grupper på
 * källa och meddelande, samma delning av Kvitton i underlag och frågor.
 *
 * Nytt här är stegspåret (AD-084, NYTT MÖNSTER): körningens steg i ordning med utfall,
 * grindar och var den stannade, i stället för en lista utan sammanfattning.
 *
 * Bara plattformsadmin. Grinden sitter i servern (`app/crm/admin/layout.tsx`) och i
 * adminproxyn `/api/admin/[...path]` (getPlatformAdmin och master-nyckeln).
 */
import type { Localized } from "../i18n.tsx";
import type { EventRow, RunRow, StepLogEntry } from "../data/admin.ts";

// ---------------------------------------------------------------------------
// Vyerna och adressen
// ---------------------------------------------------------------------------

/** Loggens fyra vyer (AD-080), i vyradens ordning. Adressens `?flik=`. */
export const LOGGVYER = ["korningar", "handelser", "testkorningar", "kostnad"] as const;
export type Loggvy = (typeof LOGGVYER)[number];

export const arLoggvy = (v: string | null | undefined): v is Loggvy => (LOGGVYER as readonly string[]).includes(v ?? "");

/** Backendens tak per anrop (admin.py: `min(limit, 200)`). */
export const KORNINGSTAK = 200;
/** Tabellens rader innan Visa alla. Översikten räknar på alla hämtade. */
export const VISA_KORNINGAR = 50;
/** Händelserna som hämtas (backendens tak är 500). */
export const HANDELSER_HAMTAS = 300;
/** Graferna: så många dagar bakåt från den senaste raden. */
export const DAGAR = 14;
const DYGN = 86_400_000;

/** Nivåerna filtret får skicka vidare (AD-090). Allt annat är alla. */
export const NIVAER = ["error", "warning", "info"] as const;
export type Niva = (typeof NIVAER)[number];
export const nivaUrAdress = (v: string | null | undefined): Niva | "" => ((NIVAER as readonly string[]).includes(v ?? "") ? (v as Niva) : "");

/**
 * Agenttypen ur adressen: bara typer i filtret (lib/admin/korningstyper.ts) skickas
 * vidare. En okänd kod ska inte gå rakt in i en fråga mot backenden.
 */
export function agenttypUrAdress(v: string | null | undefined, kanda: readonly string[]): string {
  return v && kanda.includes(v) ? v : "";
}

/** Körningarnas fråga, som dagens: kund, agenttyp, taket och sammandraget (utan spår). */
export function korningsfraga(tenantId: string | null | undefined, agenttyp: string): string {
  const q = new URLSearchParams();
  if (tenantId) q.set("tenant_id", tenantId);
  if (agenttyp) q.set("agent_type", agenttyp);
  q.set("limit", String(KORNINGSTAK));
  q.set("sammandrag", "true");
  return `?${q.toString()}`;
}

export function handelsefraga(niva: Niva | ""): string {
  return niva ? `?level=${niva}&limit=${HANDELSER_HAMTAS}` : `?limit=${HANDELSER_HAMTAS}`;
}

// ---------------------------------------------------------------------------
// Körningarna
// ---------------------------------------------------------------------------

/**
 * Tiden i tabellen: den råa UTC-strängen ur `created_at`, ÅÅÅÅ-MM-DD hh:mm, som dagens
 * (AD-083, rättat vid kontroll: inte Stockholmstid). Rubriken säger UTC.
 */
export const utcTid = (iso: string) => iso.slice(0, 16).replace("T", " ");

export const tokens = (r: Pick<RunRow, "tokens_in" | "tokens_out">) => (r.tokens_in ?? 0) + (r.tokens_out ?? 0);

/** Den p:te percentilen (0 till 1), eller null utan värden. Samma som dagens. */
export function percentil(varden: readonly number[], p: number): number | null {
  if (varden.length === 0) return null;
  const s = [...varden].sort((x, y) => x - y);
  return s[Math.min(s.length - 1, Math.floor((s.length - 1) * p))];
}

export type Korningssammanfattning = {
  antal: number;
  tokensIn: number;
  tokensUt: number;
  median: number | null;
  p90: number | null;
  /** Första och sista tiden i fönstret. */
  forsta: string | null;
  sista: string | null;
  /** Antal körningar med en loggad svarstid. */
  medLatens: number;
};

export function sammanfattaKorningar(runs: readonly RunRow[]): Korningssammanfattning {
  const latenser = runs.map((r) => r.latency_ms).filter((x): x is number => typeof x === "number");
  const tider = runs.map((r) => r.created_at).sort();
  return {
    antal: runs.length,
    tokensIn: runs.reduce((s, r) => s + (r.tokens_in ?? 0), 0),
    tokensUt: runs.reduce((s, r) => s + (r.tokens_out ?? 0), 0),
    median: percentil(latenser, 0.5),
    p90: percentil(latenser, 0.9),
    forsta: tider[0] ?? null,
    sista: tider[tider.length - 1] ?? null,
    medLatens: latenser.length
  };
}

/**
 * De `dagar` dagarna fram till den senaste raden, äldst först, som `ÅÅÅÅ-MM-DD`.
 * Bakåt från raden och inte från klockan: samma rader ger samma graf varje gång.
 */
export function dagarBakat(senaste: string | null, dagar = DAGAR): string[] {
  if (!senaste) return [];
  const slut = new Date(`${senaste.slice(0, 10)}T12:00:00Z`).getTime();
  return Array.from({ length: dagar }, (_, i) => new Date(slut - (dagar - 1 - i) * DYGN).toISOString().slice(0, 10));
}

/** Iris är en familj av agenttyper: söksteget och research, utskick, svar och uppföljning. */
export const arIrisTyp = (agentType: string) => agentType === "leads" || agentType.startsWith("leads_");

/** Körningar per dag: alla, kundtjänsten och Iris (AD-082). */
export function korningarPerDag(runs: readonly RunRow[], dagar: readonly string[]): { dag: string; alla: number; kundtjanst: number; iris: number }[] {
  const ut = dagar.map((dag) => ({ dag, alla: 0, kundtjanst: 0, iris: 0 }));
  const index = new Map(dagar.map((d, i) => [d, i]));
  for (const r of runs) {
    const i = index.get(r.created_at.slice(0, 10));
    if (i === undefined) continue;
    ut[i].alla += 1;
    if (r.agent_type === "support") ut[i].kundtjanst += 1;
    if (arIrisTyp(r.agent_type)) ut[i].iris += 1;
  }
  return ut;
}

/**
 * Räknat per nyckel, flest först. Med `topp` står de `topp` största för sig och
 * resten som en post `ovriga`: en ring med tjugo smala delar går inte att läsa.
 */
export function rakna<T>(rader: readonly T[], nyckel: (r: T) => string, topp?: number): { nyckel: string; antal: number }[] {
  const per = new Map<string, number>();
  for (const r of rader) per.set(nyckel(r), (per.get(nyckel(r)) ?? 0) + 1);
  const lista = [...per.entries()].map(([k, antal]) => ({ nyckel: k, antal })).sort((x, y) => y.antal - x.antal);
  if (topp == null || lista.length <= topp) return lista;
  const ovriga = lista.slice(topp).reduce((s, x) => s + x.antal, 0);
  return [...lista.slice(0, topp), { nyckel: "ovriga", antal: ovriga }];
}

/** Kundens namn i loggen: namnet, annars slugen, annars tomt (vyn skriver Okänd). */
export const kundnamn = (r: Pick<RunRow, "tenant_name" | "tenant_slug">) => r.tenant_name || r.tenant_slug || "";

/** Svarstidernas hinkar (AD-082): under 1 s, 1 till 5, 5 till 15, 15 till 60, över en minut. */
export const LATENSHINKAR: { id: string; namn: Localized; tak: number }[] = [
  { id: "1s", namn: { sv: "Under 1 s", en: "Under 1 s" }, tak: 1_000 },
  { id: "5s", namn: { sv: "1 till 5 s", en: "1 to 5 s" }, tak: 5_000 },
  { id: "15s", namn: { sv: "5 till 15 s", en: "5 to 15 s" }, tak: 15_000 },
  { id: "60s", namn: { sv: "15 till 60 s", en: "15 to 60 s" }, tak: 60_000 },
  { id: "mer", namn: { sv: "Över en minut", en: "Over a minute" }, tak: Infinity }
];

export function latenshinkar(runs: readonly RunRow[]): { id: string; namn: Localized; antal: number }[] {
  const latenser = runs.map((r) => r.latency_ms).filter((x): x is number => typeof x === "number");
  return LATENSHINKAR.map((h, i) => ({
    id: h.id,
    namn: h.namn,
    antal: latenser.filter((ms) => ms < h.tak && (i === 0 || ms >= LATENSHINKAR[i - 1].tak)).length
  }));
}

/** De tyngsta körningarna: flest tokens, fem stycken (AD-082). */
export function tyngsta(runs: readonly RunRow[], antal = 5): RunRow[] {
  return [...runs].sort((x, y) => tokens(y) - tokens(x)).slice(0, antal);
}

/** Svarstiden i klartext: millisekunder under en sekund, annars sekunder med en decimal. */
export function sekunder(ms: number | null, locale: "sv" | "en"): string {
  if (ms === null) return "–";
  if (ms < 1000) return `${Math.round(ms)} ms`;
  return `${new Intl.NumberFormat(locale === "en" ? "en-GB" : "sv-SE", { maximumFractionDigits: 1 }).format(ms / 1000)} s`;
}

// ---------------------------------------------------------------------------
// Händelserna
// ---------------------------------------------------------------------------

export type Handelsegrupp = { nyckel: string; antal: number; senaste: EventRow; forsta: EventRow };

/**
 * Samma källa och samma meddelande blir en rad (AD-091), senaste först. Listan kommer
 * nyast först, så varje ny träff på en nyckel är äldre: den blir gruppens första.
 */
export function grupperaHandelser(events: readonly EventRow[]): Handelsegrupp[] {
  const grupper = new Map<string, Handelsegrupp>();
  for (const e of events) {
    const nyckel = `${e.source}::${e.message}`;
    const finns = grupper.get(nyckel);
    if (finns) {
      finns.antal += 1;
      if (e.created_at < finns.forsta.created_at) finns.forsta = e;
      if (e.created_at > finns.senaste.created_at) finns.senaste = e;
    } else grupper.set(nyckel, { nyckel, antal: 1, senaste: e, forsta: e });
  }
  return [...grupper.values()].sort((x, y) => y.senaste.created_at.localeCompare(x.senaste.created_at));
}

export type Handelsesammanfattning = {
  antal: number;
  fel: number;
  varningar: number;
  info: number;
  /** Antal grupper på källa och meddelande. */
  unika: number;
  /** Den vanligaste gruppen, eller null. */
  vanligast: Handelsegrupp | null;
  forsta: string | null;
  sista: string | null;
};

export function sammanfattaHandelser(events: readonly EventRow[]): Handelsesammanfattning {
  const grupper = grupperaHandelser(events);
  const tider = events.map((e) => e.created_at).sort();
  return {
    antal: events.length,
    fel: events.filter((e) => e.level === "error").length,
    varningar: events.filter((e) => e.level === "warning").length,
    info: events.filter((e) => e.level === "info").length,
    unika: grupper.length,
    vanligast: [...grupper].sort((x, y) => y.antal - x.antal)[0] ?? null,
    forsta: tider[0] ?? null,
    sista: tider[tider.length - 1] ?? null
  };
}

/** Händelser per dag och nivå. */
export function handelserPerDag(events: readonly EventRow[], dagar: readonly string[]): { dag: string; fel: number; varningar: number; info: number }[] {
  const ut = dagar.map((dag) => ({ dag, fel: 0, varningar: 0, info: 0 }));
  const index = new Map(dagar.map((d, i) => [d, i]));
  for (const e of events) {
    const i = index.get(e.created_at.slice(0, 10));
    if (i === undefined) continue;
    if (e.level === "error") ut[i].fel += 1;
    else if (e.level === "warning") ut[i].varningar += 1;
    else ut[i].info += 1;
  }
  return ut;
}

/**
 * Adminens egna källor i händelseloggen (AD-130, AD-131). `lib/admin/handelsetext.ts`
 * namnger bara tre av dem; de andra stod som rått id. Här får de ett namn, och koden
 * står kvar bredvid i vyn för den som söker på den.
 */
export const ADMINKALLOR: Record<string, Localized> = {
  "admin.impersonation": { sv: "Kundbesök", en: "Customer visit" },
  "admin.avstangning": { sv: "Avstängning", en: "Suspension" },
  "admin.kundstatus": { sv: "Kontoläge", en: "Account status" },
  "admin.konvertera": { sv: "Testkund blev kund", en: "Test customer converted" },
  "admin.lista_till_kund": { sv: "Lista till kund", en: "List to customer" },
  "admin.leads_ombedom": { sv: "Leads bedömda om", en: "Leads reassessed" },
  "admin.kb": { sv: "Kunskapsbasen ändrad av admin", en: "Knowledge base changed by admin" },
  "admin.flytt": { sv: "Flytt till main", en: "Move to main" }
};

// ---------------------------------------------------------------------------
// Kostnad per agent
// ---------------------------------------------------------------------------

/** Iris är en familj av typer och hämtas per typ (AD-093); kundtjänsten och kvittona är en typ var. */
export const IRIS_TYPER = ["leads", "leads_research", "leads_outreach", "leads_svar", "leads_followup"] as const;

export type Kostnadsagent = "iris" | "kundtjanst" | "kvitton";

/** Agenterna i sidans ordning, med typerna som hämtas för var och en (sju anrop). */
export const KOSTNADSAGENTER: { id: Kostnadsagent; typer: readonly string[] }[] = [
  { id: "iris", typer: IRIS_TYPER },
  { id: "kundtjanst", typer: ["support"] },
  { id: "kvitton", typer: ["bookkeeping"] }
];

/** Var kvittokörningen en fråga i bokföringschatten. Sammandraget bär svaret färdigräknat. */
export function arBokforingschatt(run: Pick<RunRow, "bokforingschatt" | "step_log">): boolean {
  if (typeof run.bokforingschatt === "boolean") return run.bokforingschatt;
  try {
    return JSON.stringify(run.step_log ?? "").includes("bokforing-chatt");
  } catch {
    return false;
  }
}

export type Kundkostnad = { kund: string; a: number; b: number; tokensIn: number; tokensUt: number; senast: string | null };

/**
 * En agents körningar per kund (AD-093): körningar (delade i A och B när `arB` ges,
 * Kvittons underlag och frågor), tokens och senaste. Sorterat med dyrast först efter
 * `kostnad`, sedan flest körningar.
 */
export function perKund(runs: readonly RunRow[], kostnad: (tokensIn: number, tokensUt: number) => number, arB?: (r: RunRow) => boolean): Kundkostnad[] {
  const per = new Map<string, Kundkostnad>();
  for (const r of runs) {
    const kund = kundnamn(r);
    const rad = per.get(kund) ?? { kund, a: 0, b: 0, tokensIn: 0, tokensUt: 0, senast: null };
    if (arB?.(r)) rad.b += 1;
    else rad.a += 1;
    rad.tokensIn += r.tokens_in ?? 0;
    rad.tokensUt += r.tokens_out ?? 0;
    if (!rad.senast || r.created_at > rad.senast) rad.senast = r.created_at;
    per.set(kund, rad);
  }
  return [...per.values()].sort((x, y) => kostnad(y.tokensIn, y.tokensUt) - kostnad(x.tokensIn, x.tokensUt) || y.a + y.b - (x.a + x.b));
}

/** De dyraste kunderna över alla agenter, med agenterna som körts för var och en. */
export function dyrastKunder(
  agenter: readonly { id: Kostnadsagent; runs: readonly RunRow[] }[],
  kostnad: (tokensIn: number, tokensUt: number) => number,
  antal = 7
): { kund: string; kostnad: number; tokens: number; agenter: Kostnadsagent[] }[] {
  const per = new Map<string, { in: number; ut: number; agenter: Set<Kostnadsagent> }>();
  for (const ag of agenter) {
    for (const r of ag.runs) {
      const kund = kundnamn(r);
      const post = per.get(kund) ?? { in: 0, ut: 0, agenter: new Set<Kostnadsagent>() };
      post.in += r.tokens_in ?? 0;
      post.ut += r.tokens_out ?? 0;
      post.agenter.add(ag.id);
      per.set(kund, post);
    }
  }
  return [...per.entries()]
    .map(([kund, p]) => ({ kund, kostnad: kostnad(p.in, p.ut), tokens: p.in + p.ut, agenter: [...p.agenter] }))
    .sort((x, y) => y.kostnad - x.kostnad)
    .slice(0, antal);
}

// ---------------------------------------------------------------------------
// Stegspåret (AD-084, NYTT MÖNSTER)
// ---------------------------------------------------------------------------

/**
 * `step_log` är jsonb och kom en tid tillbaka som en sträng (lib/data/admin.ts:
 * normaliseraSteg). Tolkas defensivt: en sträng som inte går att läsa, eller något
 * annat än en lista, blir inga steg, inte en krasch.
 */
export function normaliseraSteg(stepLog: unknown): StepLogEntry[] {
  let ra: unknown = stepLog;
  if (typeof stepLog === "string") {
    try {
      ra = JSON.parse(stepLog);
    } catch {
      ra = null;
    }
  }
  return Array.isArray(ra) ? (ra.filter((x) => x && typeof x === "object") as StepLogEntry[]) : [];
}

/**
 * En post i spåret: ett steg i stegmotorn, en kodgrind (`grind:…`) med sitt utslag, eller
 * en annan post utanför stegmotorn (`anrop:…`, `underlag:utkast`, `struktur`).
 */
export type Sparpost =
  | { typ: "steg"; nummer: number; steg: StepLogEntry; utfall: "ok" | "eskalerade" }
  | { typ: "grind"; namn: string; data: Record<string, unknown>; utfall: "slappt" | "falld" | "okant" }
  | { typ: "anrop"; namn: string; data: Record<string, unknown> };

/** Var körningen stannade, i den form vyn säger det. */
export type Stopp =
  | { typ: "tom" }
  | { typ: "eskalerade"; nummer: number; skill: string; skal: string | null }
  | { typ: "grind"; namn: string; skal: string | null }
  | { typ: "igenom"; steg: number };

export type Stegspar = {
  poster: Sparpost[];
  /** Index i `poster` för posten där körningen stannade, eller null när den gick igenom. */
  stannade: number | null;
  stopp: Stopp;
  antalSteg: number;
  eskalerade: number;
  forsok: number;
};

/**
 * Grindens utslag ur dess egna fält, som backendens insyn läser dem
 * (snajp-support/app/agentcore/insyn.py: `_kedja`):
 * - `grind:kallmaterial` (research): `utslag` "falld" fäller, "slappt" släpper.
 * - `grind:bedomning` (research): `qualified` falskt fäller.
 * - `grind:kontakt` (research): `saknas` sant fäller.
 * - `grind:faktagrind` (support och utkast): `ok` falskt fäller. Supporten skriver den
 *   ALLTID sist, så en grind sist i spåret säger ingenting i sig.
 * - `grind:ko` (utkast): `koad` falskt fäller.
 * En okänd grind läses på samma fält; säger den inget av dem är utslaget okänt, inte ett stopp.
 */
export function grindutslag(namn: string, data: Record<string, unknown>): "slappt" | "falld" | "okant" {
  const bool = (v: unknown) => (typeof v === "boolean" ? v : null);
  switch (namn) {
    case "grind:kallmaterial":
      return data.utslag === "falld" ? "falld" : data.utslag === "slappt" ? "slappt" : "okant";
    case "grind:bedomning":
      return bool(data.qualified) === null ? "okant" : data.qualified ? "slappt" : "falld";
    case "grind:kontakt":
      return data.saknas ? "falld" : "slappt";
    case "grind:faktagrind":
      return bool(data.ok) === null ? "okant" : data.ok ? "slappt" : "falld";
    case "grind:ko":
      return bool(data.koad) === null ? "okant" : data.koad ? "slappt" : "falld";
  }
  if (data.utslag === "falld" || data.utslag === "stopp") return "falld";
  if (data.utslag === "slappt") return "slappt";
  for (const falt of ["ok", "qualified", "koad"]) {
    const v = bool(data[falt]);
    if (v !== null) return v ? "slappt" : "falld";
  }
  return "okant";
}

/** Grindens skäl när den fäller: `skal` om den skrev ett, annars null. */
const grindskal = (data: Record<string, unknown>) => (typeof data.skal === "string" && data.skal ? data.skal : null);

/**
 * Spåret i ordning, med utfall per post och var körningen stannade: den första posten
 * som stoppar, alltså ett steg som eskalerade eller en grind vars eget utslag fäller
 * (`grindutslag`). Stoppar ingen gick körningen igenom. Stegen numreras för sig, så att
 * Steg 3 är det tredje steget även med grindar emellan.
 */
export function stegspar(stegLog: readonly StepLogEntry[]): Stegspar {
  const poster: Sparpost[] = [];
  let nummer = 0;
  for (const s of stegLog) {
    if (typeof s.skill === "string" && s.skill) {
      nummer += 1;
      poster.push({ typ: "steg", nummer, steg: s, utfall: s.escalated ? "eskalerade" : "ok" });
    } else {
      const { step, ...data } = s as StepLogEntry & { step?: unknown };
      const namn = String(step ?? "");
      if (namn.startsWith("grind:")) poster.push({ typ: "grind", namn, data, utfall: grindutslag(namn, data) });
      else poster.push({ typ: "anrop", namn, data });
    }
  }
  const antalSteg = nummer;
  const eskalerade = poster.filter((p) => p.typ === "steg" && p.utfall === "eskalerade").length;
  const forsok = poster.reduce((s, p) => s + (p.typ === "steg" ? Math.max(0, (Number(p.steg.attempts) || 1) - 1) : 0), 0);
  const bas = { poster, antalSteg, eskalerade, forsok };
  if (poster.length === 0) return { ...bas, stannade: null, stopp: { typ: "tom" } };
  const i = poster.findIndex((p) => (p.typ === "steg" && p.utfall === "eskalerade") || (p.typ === "grind" && p.utfall === "falld"));
  if (i < 0) return { ...bas, stannade: null, stopp: { typ: "igenom", steg: antalSteg } };
  const p = poster[i];
  if (p.typ === "steg") return { ...bas, stannade: i, stopp: { typ: "eskalerade", nummer: p.nummer, skill: p.steg.skill, skal: p.steg.escalation_reason ?? null } };
  const g = p as Extract<Sparpost, { typ: "grind" }>;
  return { ...bas, stannade: i, stopp: { typ: "grind", namn: g.namn, skal: grindskal(g.data) } };
}

/**
 * Användarlagren är sammanhängande bitar av användarmeddelandet, i ordning: texten
 * skärs ut med varje lagers teckenantal när lagret inte bär sin text själv.
 */
export function anvandartexter(lager: readonly { tecken: number; text?: string }[], anvandartext: string | null | undefined): (string | undefined)[] {
  const ut: (string | undefined)[] = [];
  let start = 0;
  for (const l of lager) {
    ut.push(l.text ?? (anvandartext ? anvandartext.slice(start, start + l.tecken) : undefined));
    start += l.tecken;
  }
  return ut;
}
