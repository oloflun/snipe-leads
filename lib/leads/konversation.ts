/**
 * Konversationen bakom ett skickat leadsmejl (Leads › Inkorg › Skickat,
 * Sebbe 2026-11-02: "man ska se hela konversationen"). Backend:
 * GET /api/leads/skickat lägger `konversation` på varje rad vars tråd fått svar.
 */

export type KonversationsMejl = {
  id: string;
  direction: "inbound" | "outbound";
  subject: string | null;
  body: string;
  sent_at: string;
};

/** Raderna där ett svar börjar citera det tidigare mejlet: Gmails "Den … skrev
 *  …:" / "On … wrote:" (ibland radbruten), Outlooks Från:/Skickat:-block,
 *  avdelaren "-----Ursprungligt meddelande-----" och ">"-citat. */
const CITATSTART = [
  /^(?:Den|On)\s[^\n]*(?:\n[^\n]*)?\b(?:skrev|wrote)\b[^\n]*:[ \t]*$/m,
  // Gmail i mobilen och Apple Mail: "18 nov. 2026 kl. 12:56 skrev Namn <a@b.se>:"
  // (inget "Den" först). Kräver en siffra före "skrev", så att en vanlig rad
  // som slutar med kolon inte klipps (Leads › Konversationer 2026-11-22).
  /^[^\n]*\d[^\n]*\b(?:skrev|wrote)\b[^\n]*:[ \t]*$/m,
  /^-{2,}\s*(?:Ursprungligt meddelande|Original Message|Vidarebefordrat meddelande|Forwarded message)\s*-{2,}/im,
  /^(?:Från|From):[^\n]*\n(?:Skickat|Sent|Datum|Date):/m,
  /^>/m
];

/** Delar ett inkommet svar i det mottagaren skrev och det citerade mejlet
 *  under. Utan citat, eller när allt är citat, är hela texten svaret. */
export function delaCitat(body: string): [svar: string, citat: string] {
  const start = CITATSTART.map((re) => body.search(re)).filter((i) => i > 0);
  if (start.length === 0) return [body.trim(), ""];
  const i = Math.min(...start);
  const svar = body.slice(0, i).trim();
  return svar ? [svar, body.slice(i).trim()] : [body.trim(), ""];
}

/** Det senaste inkomna svaret i konversationen, eller null. */
export function senasteSvar(konversation: readonly KonversationsMejl[] | undefined): KonversationsMejl | null {
  const svar = (konversation ?? []).filter((m) => m.direction === "inbound");
  return svar.length ? svar[svar.length - 1] : null;
}

/** Den som svarade, när det är någon annan än kontakten (fel 4, migration 175): namnet ur
 *  avsändarraden, annars adressen. Null när svaret kom från kontakten själv eller när
 *  avsändaren inte är känd (svar från före migrationen). */
export function annanAvsandare(
  svar: Readonly<{ avsandare_epost?: string | null; avsandare_namn?: string | null }>,
  kontaktEpost: string | null | undefined
): string | null {
  const epost = (svar.avsandare_epost ?? "").trim();
  if (!epost || epost.toLowerCase() === (kontaktEpost ?? "").trim().toLowerCase()) return null;
  return (svar.avsandare_namn ?? "").trim() || epost;
}

/** Adressen ett av våra mejl i tråden gick till (fel 4, migration 175), utan en kolumn per mejl.
 *  Svarshanteringen loggar en händelse `svar` med `svarsadress: true` och `avsandare_epost` när
 *  ett svar gör avsändaren till trådens svarsadress, och utskicket går sedan dit. Ett mejl skickat
 *  efter den senaste sådana händelsen gick alltså till den adressen; ett mejl före alla sådana
 *  gick till kontakten. */
export function mottagareVid(
  tid: string | null | undefined,
  handelser: readonly Readonly<{ typ: string; tid: string; detalj?: Record<string, unknown> | null }>[],
  kontaktEpost: string | null | undefined
): string | null {
  const nar = tid ? Date.parse(tid) : Number.NaN;
  const ordnade = [...handelser].sort((a, b) => Date.parse(a.tid) - Date.parse(b.tid));
  let adress: string | null = null;
  let senast = -Infinity;
  for (const [i, h] of ordnade.entries()) {
    const d = h.detalj ?? {};
    const epost = typeof d.avsandare_epost === "string" ? d.avsandare_epost.trim() : "";
    const t = Date.parse(h.tid);
    if (h.typ !== "svar" || d.svarsadress !== true || !epost || !(t <= nar) || t < senast) continue;
    // Modellen klassade svaret som autosvar: adressen byttes tillbaka (svar.py), mejlet gick inte dit.
    // Bara klassningen av just det svaret: den som kommer före nästa svar.
    const klassad = ordnade.slice(i + 1).find((x) => x.typ === "klassad" || x.typ === "svar");
    if (klassad?.detalj?.klass === "autosvar") continue;
    senast = t;
    adress = epost;
  }
  return adress ?? (kontaktEpost?.trim() || null);
}
