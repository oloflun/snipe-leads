/**
 * Admin-översikten i Snajp CRM (steg 5.14, `/admin`, AD-020 till AD-027): det
 * vyn räknar ut ur adminens svar, utan gränssnitt, så att `node --test` kan pröva det.
 *
 * Beteendet är dagens (components/admin/Portfoljvy.tsx och FelOchEskaleringar.tsx):
 * samma ordning ("vad admin ska göra"), samma härledning av paket ur aktivitet,
 * samma villkor för Kräver åtgärd, samma topplistor och samma gruppering av fel.
 * Hälsan och ekonomin per kund räknas av `lib/admin/halsa.ts` (bedomKund), som
 * vyn anropar; här står bara det som läser dess utfall.
 *
 * Bara plattformsadmin ser något av det här. Grinden sitter i servern:
 * `app/(app)/admin/layout.tsx` (getPlatformAdmin) och adminproxyn
 * `/api/admin/[...path]` (getPlatformAdmin och master-nyckeln).
 */
import type { EventRow, TenantRow } from "../data/admin.ts";
import { arAvslutat, type Arendestatus } from "../admin/plattformsarenden.ts";

/** Hälsolägena, som `lib/admin/halsa.ts` (Halsa). Upprepade här för att filen inte ska ladda halsa.ts. */
export type Halsolage = "bra" | "ok" | "dalig" | "tyst" | "okand" | "test";

/** Det vyn behöver av en kunds ekonomi (KundEkonomi i lib/admin/halsa.ts). */
export type Ekonomidel = { halsa: Halsolage; intakt: number; kostnad: number; marginal: number | null; paketNamn: string | null };

/** Sämst först (AD-024), testarbetsytorna sist: de är inte kunder och ska inte konkurrera med raderna som kräver något. */
export const HALSOORDNING: Record<Halsolage, number> = { dalig: 0, tyst: 1, ok: 2, okand: 3, bra: 4, test: 5 };

/** Samma villkor som `sammanfattaPortfolj` räknar som Kräver åtgärd: dålig marginal eller tyst. */
export const kraverAtgard = (halsa: Halsolage) => halsa === "dalig" || halsa === "tyst";

/** Har backenden läst arbetsytans produkter. En tom lista räknas som läst: då påhittas inget paket. */
export const harLagradeProdukter = (rad: Pick<TenantRow, "products">) => Array.isArray(rad.products);

/**
 * Produkterna: de lagrade om de finns, annars härledda ur aktiviteten (körningar,
 * också testkörningar, är Leads; ärenden är Support). Paketcellen säger "härlett".
 */
export function harledProdukter(rad: Pick<TenantRow, "products" | "runs" | "test_runs" | "tickets">): string[] {
  if (Array.isArray(rad.products)) return rad.products;
  const produkter: string[] = [];
  if ((rad.runs ?? 0) + (rad.test_runs ?? 0) > 0) produkter.push("leads");
  if ((rad.tickets ?? 0) > 0) produkter.push("support");
  return produkter;
}

/** Raderna i vyns ordning: sämst först, sedan högst intäkt. Ändrar inte listan den får. */
export function ordnaPortfolj<R extends { ekonomi: Pick<Ekonomidel, "halsa" | "intakt"> }>(rader: readonly R[]): R[] {
  return [...rader].sort((x, y) => HALSOORDNING[x.ekonomi.halsa] - HALSOORDNING[y.ekonomi.halsa] || y.ekonomi.intakt - x.ekonomi.intakt);
}

/** Intäkten per paket, störst först. Bara kunder med intäkt och ett paket räknas (AD-023). */
export function intaktPerPaket(rader: readonly { ekonomi: Pick<Ekonomidel, "intakt" | "paketNamn"> }[]): { namn: string; summa: number }[] {
  const per = new Map<string, number>();
  for (const { ekonomi } of rader) {
    if (ekonomi.intakt > 0 && ekonomi.paketNamn) per.set(ekonomi.paketNamn, (per.get(ekonomi.paketNamn) ?? 0) + ekonomi.intakt);
  }
  return [...per.entries()].map(([namn, summa]) => ({ namn, summa })).sort((x, y) => y.summa - x.summa);
}

/** Antal kunder per hälsoläge, i munkens ordning. */
export function halsofordelning(rader: readonly { ekonomi: Pick<Ekonomidel, "halsa"> }[]): Record<Halsolage, number> {
  const ut: Record<Halsolage, number> = { bra: 0, ok: 0, dalig: 0, tyst: 0, okand: 0, test: 0 };
  for (const { ekonomi } of rader) ut[ekonomi.halsa] += 1;
  return ut;
}

/** Topplistornas längd (AD-025). */
export const TOPPLISTA = 6;

/**
 * De sex högsta på ett värde, testarbetsytorna borträknade (de konkurrerar inte om
 * platserna med dem som betalar). En kund med värdet noll står inte i listan, som i
 * dagens Rangstaplar, och står ingen kvar säger tomläget att ingen har något än.
 */
export function topplista<R extends { ekonomi: Pick<Ekonomidel, "halsa"> }>(rader: readonly R[], varde: (r: R) => number): R[] {
  return rader
    .filter((r) => r.ekonomi.halsa !== "test" && varde(r) > 0)
    .sort((x, y) => varde(y) - varde(x))
    .slice(0, TOPPLISTA);
}

// ---------------------------------------------------------------------------
// Fel och eskaleringar (som dagens Kunder › Fel & eskaleringar)
// ---------------------------------------------------------------------------

/** Fönstret felen räknas i, i dagar. */
export const FELFONSTER_DAGAR = 7;
/** Så många händelser hämtas. Fullt svar betyder att det kan finnas fler: talen säger då "minst". */
export const HANDELSETAK = 300;

export type Felgrupp = { antal: number; senaste: EventRow };

export type Felsammanfattning = {
  fel: number;
  varningar: number;
  eskalerade: number;
  /** Svaret var fullt: talen är ett golv, inte en räkning. */
  minst: boolean;
  /** De fem senaste felen, grupperade på källa och meddelande (hundra rader av samma trasiga källa är ETT problem). */
  grupper: Felgrupp[];
};

/** `nu` skickas in, så att samma tidpunkt gäller hela sidan. */
export function sammanfattaFel(events: readonly EventRow[], tenants: readonly Pick<TenantRow, "escalated">[], nu: number, taketNaddes: boolean): Felsammanfattning {
  const grans = nu - FELFONSTER_DAGAR * 86_400_000;
  const nyliga = events.filter((e) => new Date(e.created_at).getTime() >= grans);
  const fel = nyliga.filter((e) => e.level === "error");
  const grupper = new Map<string, Felgrupp>();
  for (const e of fel) {
    const nyckel = `${e.source}::${e.message}`;
    const finns = grupper.get(nyckel);
    if (finns) {
      finns.antal += 1;
      if (e.created_at > finns.senaste.created_at) finns.senaste = e;
    } else grupper.set(nyckel, { antal: 1, senaste: e });
  }
  return {
    fel: fel.length,
    varningar: nyliga.filter((e) => e.level === "warning").length,
    eskalerade: tenants.reduce((s, t) => s + (t.escalated ?? 0), 0),
    minst: taketNaddes,
    grupper: [...grupper.values()].sort((x, y) => y.senaste.created_at.localeCompare(x.senaste.created_at)).slice(0, 5)
  };
}

/** Öppna felrapporter ur Hjälprutan: allt som inte är i main eller stängt (lib/admin/plattformsarenden.ts). */
export function oppnaFelrapporter(arenden: readonly { status: string; demoforfragan?: boolean; stoppat_utskick?: boolean }[]): number {
  // Demoförfrågningarna från /boka-demo och de stoppade utskicken (P4) ligger i samma lista men är inga felrapporter.
  return arenden.filter((a) => !a.demoforfragan && !a.stoppat_utskick && !arAvslutat(a.status as Arendestatus)).length;
}

/** Öppna ärenden om stoppade utskick (snajp-support/app/leads/stoppat_utskick.py, P4). */
export function oppnaStoppade(arenden: readonly { status: string; stoppat_utskick?: boolean }[]): number {
  return arenden.filter((a) => a.stoppat_utskick === true && !arAvslutat(a.status as Arendestatus)).length;
}

/** Nya demoförfrågningar (snajp-support/app/demoforfragan.py): mottagna och ännu inte tagna om hand. */
export function nyaDemoforfragningar(arenden: readonly { status: string; demoforfragan?: boolean }[]): number {
  return arenden.filter((a) => a.demoforfragan === true && a.status === "mottagen").length;
}

// ---------------------------------------------------------------------------
// Demolänken (Antons beslut 2026-11-29: bara i Admin-översikten, SEC-08)
// ---------------------------------------------------------------------------

/**
 * Vägen genom adminproxyn till en kunds demolänk: `GET /api/admin/tenants/{id}/demolank?limit=`
 * (admin.py:tenant_demolank). Kundens gamla väg `GET /leads/demobesok` finns inte längre.
 */
export function demolankVag(tenantId: string, limit: number): string {
  return `/tenants/${encodeURIComponent(tenantId)}/demolank?limit=${Math.max(1, Math.min(Math.round(limit), 500))}`;
}

/**
 * Vems demolänk översikten visar: den kund admin valt i Byt kund (sluggen ur kundbesöket),
 * annars adminens egen arbetsyta (dess tenant-id, eller sluggen). `undefined` medan
 * kundlistan inte är hämtad, `null` när kunden inte har någon tenant att läsa ur.
 */
export function demolanksKund(
  tenants: readonly Pick<TenantRow, "id" | "slug" | "name">[] | null,
  kalla: { besokSlug?: string | null; egenId?: string | null; egenSlug?: string | null }
): Pick<TenantRow, "id" | "slug" | "name"> | null | undefined {
  if (!tenants) return undefined;
  if (kalla.besokSlug) return tenants.find((t) => t.slug === kalla.besokSlug) ?? null;
  if (kalla.egenId) {
    const egen = tenants.find((t) => t.id === kalla.egenId);
    if (egen) return egen;
  }
  if (kalla.egenSlug) return tenants.find((t) => t.slug === kalla.egenSlug) ?? null;
  return null;
}
