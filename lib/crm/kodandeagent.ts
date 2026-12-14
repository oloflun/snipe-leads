/**
 * Den kodande agentens paus, spärr och kostnader i adminens Felrapporter (planen
 * 2026-12-13, uppgift 1.9): det panelen räknar ut, utan gränssnitt, så att `node --test`
 * kan pröva det. Kör: node --test "lib/**\/*.test.ts"
 *
 * Läget kommer ur backenden (`GET /api/admin/ka/lage`, snajp-support/app/api/
 * admin_plattformsarenden.py) och står därför kvar efter en omladdning. Pausen sätts med
 * `POST /api/admin/ka/paus` och läses av dirigenten varje runda. Bara tider, heltal och
 * fasta koder: inga ärenden och inga kunders ord.
 */

/** Spärrarna dirigenten själv skriver (snajp-support/app/storage/base.py, KA_SPARRAR). */
export const KA_SPARRAR = ["sakringen", "manadstaket"] as const;
export type KaSparr = (typeof KA_SPARRAR)[number];

/** Dirigentens läge som backenden svarar med. */
export type Agentlage = {
  /** KA_PA i miljön. Av: dirigenten gör ingenting, oavsett pausen. */
  pa: boolean;
  pausad: boolean;
  pausad_at: string | null;
  aterupptagen_at: string | null;
  sparr: KaSparr | null;
  sparr_at: string | null;
  manadens_kostnad_ore: number;
  tak_ore_manad: number;
  tak_ore_korning: number;
  /**
   * Räknaren (uppgift 5.4, snajp-support/app/ka/raknaren.py): månadens ihopslagna
   * backendändringar och hur många av dem ingen människa ändrat. Null när backendspåret är av
   * (KA_BACKEND_PA): då står ingen rad i panelen.
   */
  backend: Backendrakning | null;
  /**
   * Samma räknare för kunskapsfilen (uppgift 5.5, `raknaren.lagesradens_kunskap`): månadens
   * ihopslagna kunskapsfiler och hur många av dem ingen människa ändrat. Null när kunskapsfilen
   * är av (KA_KUNSKAP_PA).
   */
  kunskap: Backendrakning | null;
};

/** Månadens ihopslagna ändringar (backend eller kunskapsfil), och de av dem vars sista commit var agentens. */
export type Backendrakning = { ihopslagna: number; utan_andring: number };

/** Vad panelen säger om agenten, i den ordning det väger: brytaren, sedan pausen, sedan spärren. */
export type Agentstatus = "pausad" | KaSparr | "av" | "igang";

/** Det knappen gör: pausar, eller återupptar. Null när agenten är avstängd och inget finns att pausa. */
export type Pausatgard = { slag: "pausa" | "ateruppta"; pausad: boolean };

const tid = (x: unknown): x is string | null => x === null || (typeof x === "string" && x.length > 0);
const heltal = (x: unknown): x is number => typeof x === "number" && Number.isInteger(x) && x >= 0;

/**
 * En räknares del (backend eller kunskap): två heltal i ordning, annars null. Ett trasigt tal
 * släpper bara sin egen rad: hellre ingen rad än ett tal som inte stämmer, men aldrig hela
 * lägessvaret och pausknappen med det.
 */
function lasRakning(x: unknown): Backendrakning | null {
  if (!x || typeof x !== "object") return null;
  const b = x as Record<string, unknown>;
  if (!heltal(b.ihopslagna) || !heltal(b.utan_andring) || b.utan_andring > b.ihopslagna) return null;
  return { ihopslagna: b.ihopslagna, utan_andring: b.utan_andring };
}

/** Backendens svar i fast form, eller null när det inte är det (ett fel, en proxy som svarade annat). */
export function lasAgentlage(kropp: unknown): Agentlage | null {
  if (!kropp || typeof kropp !== "object") return null;
  const k = kropp as Record<string, unknown>;
  if (typeof k.pa !== "boolean" || typeof k.pausad !== "boolean") return null;
  if (!tid(k.pausad_at ?? null) || !tid(k.aterupptagen_at ?? null) || !tid(k.sparr_at ?? null)) return null;
  const sparr = k.sparr ?? null;
  if (sparr !== null && !KA_SPARRAR.includes(sparr as KaSparr)) return null;
  if (!heltal(k.manadens_kostnad_ore) || !heltal(k.tak_ore_manad) || !heltal(k.tak_ore_korning)) return null;
  return {
    pa: k.pa,
    pausad: k.pausad,
    pausad_at: (k.pausad_at as string | null | undefined) ?? null,
    aterupptagen_at: (k.aterupptagen_at as string | null | undefined) ?? null,
    sparr: sparr as KaSparr | null,
    sparr_at: (k.sparr_at as string | null | undefined) ?? null,
    manadens_kostnad_ore: k.manadens_kostnad_ore,
    tak_ore_manad: k.tak_ore_manad,
    tak_ore_korning: k.tak_ore_korning,
    backend: lasRakning(k.backend),
    kunskap: lasRakning(k.kunskap)
  };
}

/**
 * Det som väger tyngst. Är brytaren av gör dirigenten ingenting, och då säger panelen det
 * och inget annat. Annars står en paus, som är en människas beslut, före dirigentens spärr.
 */
export function agentstatus(lage: Agentlage): Agentstatus {
  if (!lage.pa) return "av";
  if (lage.pausad) return "pausad";
  if (lage.sparr) return lage.sparr;
  return "igang";
}

/**
 * Knappen i panelen. En pausad agent återupptas. En agent som säkringen stannat återupptas
 * också med ett tryck: backenden tar bort spärren när pausen sätts till av. Månadstaket
 * släpps inte av en människa i panelen, så där går agenten bara att pausa.
 */
export function pausatgard(lage: Pick<Agentlage, "pa" | "pausad" | "sparr">): Pausatgard | null {
  if (!lage.pa) return null;
  if (lage.pausad || lage.sparr === "sakringen") return { slag: "ateruppta", pausad: false };
  return { slag: "pausa", pausad: true };
}

/** Öre som hela kronor, avrundat uppåt så att en kostnad aldrig visas lägre än den är: `15000` blir `150 kr`. */
export function kronor(ore: number, sprak: "sv" | "en"): string {
  return new Intl.NumberFormat(sprak === "sv" ? "sv-SE" : "en-GB", {
    style: "currency",
    currency: "SEK",
    maximumFractionDigits: 0
  }).format(Math.ceil(Math.max(ore, 0) / 100));
}

/** Månadens kostnad mot taket: `320 kr av 1 500 kr`. */
export function manadensKostnad(lage: Pick<Agentlage, "manadens_kostnad_ore" | "tak_ore_manad">, sprak: "sv" | "en"): string {
  const av = sprak === "sv" ? "av" : "of";
  return `${kronor(lage.manadens_kostnad_ore, sprak)} ${av} ${kronor(lage.tak_ore_manad, sprak)}`;
}

/** Ett varvs kostnad att visa, eller null när ingen körning kostat något än. */
export function varvetsKostnad(v: { kostnad_ore?: number | null }, sprak: "sv" | "en"): string | null {
  const ore = v.kostnad_ore ?? 0;
  return ore > 0 ? kronor(ore, sprak) : null;
}

/** Räknarens rad i adminens mall (`frKaBackendVarde`, också för kunskapsfilen): `{k}` orörda av `{n}` ihopslagna. */
export function backendensRad(b: Backendrakning, mall: string): string {
  return mall.replace("{k}", String(b.utan_andring)).replace("{n}", String(b.ihopslagna));
}
