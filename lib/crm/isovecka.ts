/**
 * ISO-veckan för ett UTC-datum, för CRM:ets veckografer (Support-översiktens
 * körningar och Leads-översiktens beställt och levererat). Ren fil utan
 * `@/`-importer, prövad i isovecka.test.ts.
 *
 * Torsdagsregeln: veckan hör till det år dess torsdag ligger i. Dagens app
 * (lib/admin/statistik.ts: isoVecka) flyttar till fredagen och räknar fel från
 * 2026-12-28; den rörs inte härifrån.
 */
const DYGN = 864e5;

export function isoVecka(dag: Date): number {
  const d = new Date(Date.UTC(dag.getUTCFullYear(), dag.getUTCMonth(), dag.getUTCDate()));
  // Måndag 1 till söndag 7, flyttat till veckans torsdag.
  d.setUTCDate(d.getUTCDate() + 4 - (d.getUTCDay() || 7));
  const arsstart = new Date(Date.UTC(d.getUTCFullYear(), 0, 1));
  return Math.ceil(((d.getTime() - arsstart.getTime()) / DYGN + 1) / 7);
}
