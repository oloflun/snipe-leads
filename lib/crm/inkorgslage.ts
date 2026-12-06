/**
 * Inkorgens läge i listan Inkorgar (InkorgarSektion). Fristående, så att
 * nodtesterna kan läsa det utan sökvägsalias.
 *
 * Förut kom läget bara ur `kan_synka` (det finns en värd och en nyckel), och en
 * inkorg vars senaste hämtning nekades stod som "Kopplad" med grön prick bredvid
 * det röda felet (bildfynd B8, granskningen av P2 2026-12-05). Backenden säger
 * nu `behover_kopplas_om` när mejlservern nekade inloggningen
 * (snajp-support/app/email_pipeline/connectors/imap.py: `ar_nekad`).
 */

type Tvasprakigt = { sv: string; en: string };

export type Inkorgslage = "kopplad" | "kopplas_om" | "vantar";

export const INKORGSLAGE: Record<Inkorgslage, { etikett: Tvasprakigt; ton: "mossa" | "ockra" | "fara" }> = {
  kopplad: { etikett: { sv: "Kopplad", en: "Connected" }, ton: "mossa" },
  kopplas_om: { etikett: { sv: "Behöver kopplas om", en: "Needs reconnecting" }, ton: "fara" },
  vantar: { etikett: { sv: "Väntar på koppling", en: "Awaiting connection" }, ton: "ockra" }
};

export function inkorgslage(m: { kan_synka: boolean; behover_kopplas_om?: boolean | null }): Inkorgslage {
  if (!m.kan_synka) return "vantar";
  return m.behover_kopplas_om ? "kopplas_om" : "kopplad";
}
