/**
 * Kundtjänstens översikt (`/dashboard/support`, SU-050 till SU-064): logiken utan
 * gränssnitt, prövad i supportoversikt.test.ts. Ren fil utan beroenden.
 *
 * Svarets form är backendens (`snajp-support/app/support_oversikt.py`), och talen
 * räknas som dagens `components/snajp/SupportOversikt.tsx` räknar dem. Inget här
 * avgör något backenden avgör.
 */

/** Text på båda språken (samma form som `Localized` i lib/i18n.tsx). */
export type Text = { sv: string; en: string };

export type Period = {
  inkomna: number;
  auto: number;
  godkant: number;
  manniska: number;
  vantar: number;
  svarstid_median: number | null;
  inom_timme: number | null;
  kb_traff: number | null;
};

export type Kategori = { id: string; antal: number; eskalerade: number };

/** `GET /support/oversikt`. `drift` läses bara i Driften (plattformsadmin), utom `kb_artiklar`. */
export type Supportoversikt = {
  period_dygn: number;
  veckor: { week: string; start: string; inkomna: number; besvarade: number; eskalerade: number; svarstid_median: number | null }[];
  nu: Period;
  forra: Period;
  kategorier: Kategori[];
  svarstider?: { id: string; antal: number }[];
  vantande: { antal: number; aldsta: string | null };
  kb_luckor: { antal: number; rader: { id: string; titel: string; created_at: string }[] };
  drift?: { korningar: number; tokens_in: number; tokens_out: number; cache: number; modell: string | null; kb_artiklar: number };
};

const andel = (del: number, helhet: number): number | null => (helhet > 0 ? del / helhet : null);

/** Hur ärendena besvarades (SU-055): mejlets status, i dagens ordning och färger. */
export function hanteringsdelar(nu: Period): { nyckel: string; namn: Text; antal: number; farg: string; ton: "mossa" | "bla" | "ockra" | "fara" }[] {
  return [
    { nyckel: "auto", namn: { sv: "Svarat automatiskt", en: "Answered automatically" }, antal: nu.auto, farg: "oklch(var(--moss))", ton: "mossa" },
    { nyckel: "godkant", namn: { sv: "Svar efter ditt ja", en: "Answered after your yes" }, antal: nu.godkant, farg: "oklch(var(--chart-blue))", ton: "bla" },
    { nyckel: "manniska", namn: { sv: "Till en människa", en: "To a person" }, antal: nu.manniska, farg: "oklch(var(--chart-ochre))", ton: "ockra" },
    { nyckel: "vantar", namn: { sv: "Väntar på svar", en: "Awaiting a reply" }, antal: nu.vantar, farg: "oklch(var(--danger))", ton: "fara" }
  ];
}

/** Talen under veckografen (SU-054), som andelar. En tom period har inga andelar. */
export function svarsnyckeltal(nu: Period): { frekvens: number | null; inomTimme: number | null; manniska: number | null } {
  return { frekvens: andel(nu.auto + nu.godkant, nu.inkomna), inomTimme: nu.inom_timme, manniska: andel(nu.manniska, nu.inkomna) };
}

/** Svarstidens hinkar (support_oversikt.HINKAR) i ord. */
const HINK: Record<string, Text> = {
  "15m": { sv: "Under 15 min", en: "Under 15 min" },
  "1h": { sv: "15 till 60 min", en: "15 to 60 min" },
  "4h": { sv: "1 till 4 timmar", en: "1 to 4 hours" },
  "24h": { sv: "4 till 24 timmar", en: "4 to 24 hours" },
  mer: { sv: "Mer än ett dygn", en: "More than a day" }
};

/** Svarstiderna (SU-058): hinkarna med antal och andel av de besvarade. */
export function svarstidsrader(svarstider: { id: string; antal: number }[] | undefined): { total: number; rader: { id: string; namn: Text; antal: number; andel: number }[] } {
  const lista = svarstider ?? [];
  const total = lista.reduce((s, h) => s + h.antal, 0);
  return { total, rader: lista.map((h) => ({ id: h.id, namn: HINK[h.id] ?? { sv: h.id, en: h.id }, antal: h.antal, andel: total > 0 ? h.antal / total : 0 })) };
}

/**
 * Facken (SU-056): de sex största, resten samlat i Övrigt (antal och eskaleringar),
 * som dagens översikt. "Ej klassad" (`okand`) och kundens egna fack står som egna rader.
 */
export function kategorirader(kategorier: Kategori[]): Kategori[] {
  const sorterade = [...kategorier].sort((a, b) => b.antal - a.antal);
  const toppen = sorterade.filter((k) => k.id !== "ovrigt").slice(0, 6);
  const resten = sorterade.filter((k) => !toppen.includes(k));
  if (!resten.length) return toppen;
  return [...toppen, { id: "ovrigt", antal: resten.reduce((s, k) => s + k.antal, 0), eskalerade: resten.reduce((s, k) => s + k.eskalerade, 0) }];
}

/** Till en människa per fack (SU-062): de fem med flest, med andel av alla eskaleringar. */
export function eskaleradeFack(kategorier: Kategori[]): { total: number; rader: (Kategori & { andel: number })[] } {
  const med = kategorier.filter((k) => k.eskalerade > 0).sort((a, b) => b.eskalerade - a.eskalerade);
  const total = med.reduce((s, k) => s + k.eskalerade, 0);
  return { total, rader: med.slice(0, 5).map((k) => ({ ...k, andel: k.eskalerade / total })) };
}

/**
 * Driftens räknade tal (SU-063), som dagens `Driftruta`: körningar per inkommet
 * ärende, kostnad per ärende (kostnaden räknas ur tokens av anroparen) och andel
 * körningar ur cachen.
 */
export function driftnyckeltal(drift: { korningar: number; cache: number }, inkomna: number, usd: number): { perArende: number | null; usdPerArende: number | null; cacheAndel: number | null } {
  return { perArende: andel(drift.korningar, inkomna), usdPerArende: andel(usd, inkomna), cacheAndel: andel(drift.cache, drift.korningar) };
}
