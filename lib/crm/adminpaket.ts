/**
 * Paket och avtal i Snajp CRM (steg 5.16, `/admin/paket`, AD-100 till AD-105,
 * IN-094, IN-095, KV-171): det vyn räknar ut ur adminens kundlista, utan
 * gränssnitt, så att `node --test` kan pröva det.
 *
 * Beteendet är dagens (app/admin/paket/page.tsx, components/admin/PaketOversikt.tsx
 * och PaketHantering.tsx): samma urval (testkunderna står inte med), samma kontoläge
 * ur `status` eller `active`, samma paketvärde (bara aktiva kunder med ett exakt
 * paket), samma tvåstegsbyte och samma regel för Kvittohanteraren (bara med Support).
 *
 * Skrivningarna är SAMMA server actions som dagens paketflik (lib/crm/adminpaketkalla.ts),
 * och vyn tar dem som en källa, så att förhandsvisningen kan svara ur minnet.
 *
 * Bara plattformsadmin. Grinden sitter i servern: `app/(app)/admin/layout.tsx`
 * (getPlatformAdmin), i varje action och i databasfunktionerna (migration 063, 080).
 */
import type { AddonKey } from "../addons.ts";
import type { Localized } from "../i18n.tsx";
import type { TenantRow } from "../data/admin.ts";

// ---------------------------------------------------------------------------
// Källan: dagens server actions i appen, minnet i förhandsvisningen
// ---------------------------------------------------------------------------

export type Kontolage = "aktiv" | "pausad" | "avstangd";

/** `bytPaket` (lib/actions/paket.ts). */
export type Paketbytessvar = { success: boolean; products?: string[]; error?: string; migrationSaknas?: boolean };
/** `hamtaTillagg` (lib/actions/tillagg.ts). */
export type Tillaggslasning = { addons?: AddonKey[]; error?: string; migrationSaknas?: boolean };
/** `sattTillagg` (lib/actions/tillagg.ts). */
export type Tillaggsbytessvar = { success: boolean; addons?: AddonKey[]; error?: string; migrationSaknas?: boolean };
/** `sattKundStatus` (lib/actions/kundstatus.ts). */
export type Statussvar = { status?: Kontolage; active?: boolean; error?: string };

/** Var paketen, tilläggen och kontoläget läses och skrivs. Samma form som dagens actions. */
export type Paketkalla = {
  bytPaket: (tenantId: string, paketId: string, kvittotillagg: boolean) => Promise<Paketbytessvar>;
  hamtaTillagg: (tenantId: string) => Promise<Tillaggslasning>;
  sattTillagg: (tenantId: string, addons: string[]) => Promise<Tillaggsbytessvar>;
  sattStatus: (tenantId: string, status: Kontolage, orsak: string) => Promise<Statussvar>;
};

// ---------------------------------------------------------------------------
// Urvalet och kontoläget
// ---------------------------------------------------------------------------

/**
 * Testkunderna står inte med: de har inget paket att fakturera och inget konto att
 * pausa (AD-100). Filtret är prefixet `testkund-`, som i dag: en kund med slugen
 * exakt `testkund` räknas här, men är test i hälsobedömningen (AD-022).
 *
 * Steg 7 (docs/crm/TESTLAGE.md § 1.6): backendens fält `testlage` avgör när svaret bär det,
 * så att en testkund som startat provperioden eller undantagits står med och får ett paket.
 * Ett äldre svar utan fältet faller tillbaka på prefixet.
 */
export const arTestkund = (rad: Pick<TenantRow, "slug"> & { testlage?: boolean | null }) =>
  typeof rad.testlage === "boolean" ? rad.testlage : Boolean(rad.slug?.startsWith("testkund-"));

export function utanTestkunder<R extends Pick<TenantRow, "slug"> & { testlage?: boolean | null }>(rader: readonly R[]): R[] {
  return rader.filter((r) => !arTestkund(r));
}

/** Kontoläget: backendens `status`, annars härlett ur `active` för äldre svar (false = avstängd). */
export function kontolage(rad: Pick<TenantRow, "status" | "active">): Kontolage {
  if (rad.status === "aktiv" || rad.status === "pausad" || rad.status === "avstangd") return rad.status;
  return rad.active === false ? "avstangd" : "aktiv";
}

/** Raderna sorterade på namn, som dagens tabell. */
export function sorteraPaNamn<R extends Pick<TenantRow, "name">>(rader: readonly R[]): R[] {
  return [...rader].sort((x, y) => x.name.localeCompare(y.name, "sv"));
}

// ---------------------------------------------------------------------------
// Paketen
// ---------------------------------------------------------------------------

/** Det vyn behöver av ett paket (lib/pricing.ts: Paket). */
export type Paketdel = { id: string; namn: string; prisPerManad: number | null };

/** Produkten som är Kvittohanteraren och produkten den kräver (lib/pricing.ts: KVITTO_TILLAGG). */
export const KVITTO = { produkt: "bookkeeping", kraver: "support" } as const;

/** Vad som står i paketcellen: ett paket, ett eget urval utan paket, eller ingen arbetsyta. */
export type Paketcell = { typ: "paket"; paket: Paketdel; kvitto: boolean } | { typ: "eget"; produkter: string[] } | { typ: "ingen" };

export function paketcell(rad: Pick<TenantRow, "products">, paketFor: (p: string[] | null | undefined) => Paketdel | null): Paketcell {
  const paket = paketFor(rad.products);
  if (paket) return { typ: "paket", paket, kvitto: Boolean(rad.products?.includes(KVITTO.produkt)) };
  if (rad.products && rad.products.length > 0) return { typ: "eget", produkter: rad.products };
  return { typ: "ingen" };
}

/** Avtalscellen: ett signerat avtal, annars provperiodens sista dag, annars inget (AD-101). */
export type Avtal = { typ: "avtal"; datum: string } | { typ: "trial"; datum: string } | { typ: "inget" };

export function avtal(rad: Pick<TenantRow, "avtal_signerat" | "trial_slut">): Avtal {
  if (rad.avtal_signerat) return { typ: "avtal", datum: String(rad.avtal_signerat).slice(0, 10) };
  if (rad.trial_slut) return { typ: "trial", datum: String(rad.trial_slut).slice(0, 10) };
  return { typ: "inget" };
}

export type Paketsammanfattning = {
  totalt: number;
  aktiva: number;
  pausade: number;
  avslutade: number;
  /** Listpris per månad för de aktiva kunder som har ett exakt paket. Ett eget urval räknas inte. */
  manadsvarde: number;
  /** Aktiva kunder per paket, flest först. `paket` null är Eget urval. */
  perPaket: { nyckel: string; paket: Paketdel | null; antal: number }[];
};

/** Korten överst (AD-100), räknade på raderna utan testkunder. */
export function sammanfattaPaket(rader: readonly Pick<TenantRow, "products" | "status" | "active">[], paketFor: (p: string[] | null | undefined) => Paketdel | null): Paketsammanfattning {
  const per = new Map<string, { paket: Paketdel | null; antal: number }>();
  let aktiva = 0;
  let pausade = 0;
  let avslutade = 0;
  let manadsvarde = 0;
  for (const rad of rader) {
    const lage = kontolage(rad);
    if (lage === "pausad") pausade += 1;
    else if (lage === "avstangd") avslutade += 1;
    else {
      aktiva += 1;
      const paket = paketFor(rad.products);
      const nyckel = paket?.id ?? "eget";
      const post = per.get(nyckel) ?? { paket, antal: 0 };
      post.antal += 1;
      per.set(nyckel, post);
      manadsvarde += paket?.prisPerManad ?? 0;
    }
  }
  return {
    totalt: rader.length,
    aktiva,
    pausade,
    avslutade,
    manadsvarde,
    perPaket: [...per.entries()].map(([nyckel, p]) => ({ nyckel, ...p })).sort((x, y) => y.antal - x.antal)
  };
}

/**
 * Paketbytet i två steg (AD-102, AD-103): valet säger vad som händer, och först den
 * namngivna knappen skriver. Ett klick på det nuvarande paketet väljer av.
 * Kvittohanteraren följer bara med ett paket som har Support.
 */
export type Paketval = {
  /** Paketet som gäller efter sparandet: det valda, annars det nuvarande. */
  kandidat: Paketdel | null;
  kandidatHarSupport: boolean;
  /** Kvittohanteraren efter sparandet. */
  kvittoEfter: boolean;
  /** Något skiljer sig från det som gäller: knappen visas. */
  andrat: boolean;
  /** Paketet byts (inte bara tillägget): knappen heter Byt till … */
  byter: boolean;
};

export function paketval(
  l: { aktuellt: Paketdel | null; valt: string | null; kvittoVal: boolean; aktuelltKvitto: boolean },
  paket: readonly Paketdel[],
  produkterFor: (paketId: string) => readonly string[]
): Paketval {
  const kandidat = (l.valt ? paket.find((p) => p.id === l.valt) : undefined) ?? l.aktuellt ?? null;
  const kandidatHarSupport = Boolean(kandidat && produkterFor(kandidat.id).includes(KVITTO.kraver));
  const kvittoEfter = l.kvittoVal && kandidatHarSupport;
  const byter = Boolean(kandidat) && kandidat?.id !== l.aktuellt?.id;
  const andrat = Boolean(kandidat) && (byter || kvittoEfter !== l.aktuelltKvitto);
  return { kandidat, kandidatHarSupport, kvittoEfter, andrat, byter };
}

/** Kvittot efter ett lyckat byte, som dagens (AD-102). */
export function bytesbesked(namn: string, paketnamn: string, medKvitto: boolean): Localized {
  return {
    sv: `${namn} har nu ${paketnamn}${medKvitto ? " med Kvittohanteraren" : ""}. Kundens meny och vyer följer direkt.`,
    en: `${namn} now has ${paketnamn}${medKvitto ? " with the receipt agent" : ""}. The customer's menu and views follow immediately.`
  };
}

// ---------------------------------------------------------------------------
// Kontoläget
// ---------------------------------------------------------------------------

/** Orsakens längd, som backendens (`orsak` max 500, AD-051, AD-105). */
export const ORSAK_MAX = 500;

/**
 * Orsaken som står i händelseloggen när kontot öppnas igen härifrån. Den är skriven
 * för den som läser loggen, på svenska, och visas aldrig i gränssnittet (som i dag).
 */
export const ATERAKTIVERING: Record<"pausad" | "avstangd", string> = {
  pausad: "Pausen hävd från paketfliken.",
  avstangd: "Återaktiverad från paketfliken."
};

/** Orsaken går att skicka: inte tom och inte för lång. */
export const orsakOk = (orsak: string) => orsak.trim().length > 0 && orsak.length <= ORSAK_MAX;

/** Vilka handlingar läget har (AD-105): aktivt pausas eller avslutas, pausat öppnas eller avslutas, avslutat öppnas. */
export function kontohandlingar(lage: Kontolage): ("pausa" | "avsluta" | "oppna")[] {
  if (lage === "aktiv") return ["pausa", "avsluta"];
  if (lage === "pausad") return ["oppna", "avsluta"];
  return ["oppna"];
}

// ---------------------------------------------------------------------------
// Tilläggen
// ---------------------------------------------------------------------------

/** Listan efter en växling: tillägget läggs till eller tas bort, inget annat rörs (IN-094). */
export function vaxlaTillagg<K extends string>(addons: readonly K[], nyckel: K, pa: boolean): K[] {
  const utan = addons.filter((a) => a !== nyckel);
  return pa ? [...utan, nyckel] : utan;
}
