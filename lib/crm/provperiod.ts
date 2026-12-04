/**
 * Sektionen Starta provperioden (steg 7 C, components/crm/app/installningar/ProvperiodSektion.tsx):
 * vad sektionen visar ur läget (docs/crm/TESTLAGE.md § 2.1) och provperiodens datum.
 * Ren logik utan `@/`-importer, så att nodens testkörare läser filen som den är
 * (provperiod.test.ts).
 */

/** Fälten ur `Testlage` (lib/snajp/testlage.ts) som sektionen läser. */
type Lageutdrag = { testkund: boolean; lyft: "provperiod" | "undantag" | null; provperiod_slut: string | null };

/**
 * - `laddar`: läget är inte läst än.
 * - `kvitto`: provperioden är startad, nu eller tidigare. Kvittot står kvar efter en omladdning.
 * - `undantag`: en plattformsadmin har undantagit arbetsytan; inget att starta.
 * - `inte_testkund`: en vanlig arbetsyta; inget att starta.
 * - `formular`: testläge, eller ett läge som inte gick att läsa (då gäller testläget, och
 *   serveråtgärden avgör).
 */
export type Provperiodsvy = "laddar" | "kvitto" | "undantag" | "inte_testkund" | "formular";

export function provperiodsvy(v: { laddat: boolean; testlage: Lageutdrag | null; startadNu: boolean }): Provperiodsvy {
  if (v.startadNu) return "kvitto";
  if (!v.laddat) return "laddar";
  const t = v.testlage;
  if (t?.lyft === "provperiod") return "kvitto";
  if (t?.lyft === "undantag") return "undantag";
  if (t && !t.testkund) return "inte_testkund";
  return "formular";
}

/** Provperiodens sista dag (`ÅÅÅÅ-MM-DD`) som text: "3 februari 2027", "3 February 2027". */
export function provperiodDatum(slut: string, sprak: "sv" | "en"): string {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(slut)) return slut;
  const dag = new Date(`${slut}T00:00:00Z`);
  if (Number.isNaN(dag.getTime())) return slut;
  return new Intl.DateTimeFormat(sprak === "sv" ? "sv-SE" : "en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" }).format(dag);
}
