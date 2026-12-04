/**
 * Kalendern (planen 2026-12-04, del H): kontraktet med `GET /api/kalender`
 * (snajp-support/app/kalender/vy.py) och logiken bakom vyn, utan React, så att
 * den går att köra under `node --test`.
 *
 * Posterna lagras inte: de läses ur mötena, uppgifterna, återkomdatumen och
 * samtalen, och varje post leder till den panel där den bor, med dagens
 * adressparametrar (`?trad=`, `?lead=`, `?uppgift=`).
 *
 * Dagarna är `ÅÅÅÅ-MM-DD` och räknas i arbetsytans tidszon. Aritmetiken går i
 * UTC på datumsträngar, så att sommartiden aldrig flyttar en dag.
 */
import type { Localized } from "@/lib/i18n";

export type Kalendertyp = "mote" | "uppgift" | "irisuppgift" | "aterkom" | "samtal";

export type Kalenderpost = {
  id: string;
  typ: Kalendertyp;
  /** ISO-tid, eller en dag (`ÅÅÅÅ-MM-DD`) för en heldagspost. */
  start: string;
  slut: string | null;
  heldag: boolean;
  rubrik: string | null;
  under: string | null;
  lank: { slag: "konversation" | "lead" | "uppgift" | "samtal"; id: string } | null;
  detalj: { lage?: string; form?: string; tidszon?: string; lead?: string; lista?: string; status?: string };
};

export type Kalendersvar = {
  fran: string;
  till: string;
  tidszon: string;
  kallor: { leads: boolean; crm: boolean };
  poster: Kalenderpost[];
};

export type Kalenderlage = "lista" | "vecka" | "manad";

/** Typens namn, som det står under raden. */
export const TYPNAMN: Record<Kalendertyp, Localized> = {
  mote: { sv: "Möte", en: "Meeting" },
  uppgift: { sv: "Uppgift", en: "Task" },
  irisuppgift: { sv: "Uppgift hos Iris", en: "Task at Iris" },
  aterkom: { sv: "Återkom", en: "Get back" },
  samtal: { sv: "Ring tillbaka", en: "Call back" }
};

export const STANDARDZON = "Europe/Stockholm";
/** Lista visar två veckor åt gången, med förflyttningen lika lång. */
export const LISTDAGAR = 14;

const tvaSiffror = (n: number) => String(n).padStart(2, "0");

function utc(dag: string): Date {
  const [ar, manad, d] = dag.slice(0, 10).split("-").map(Number);
  return new Date(Date.UTC(ar, (manad || 1) - 1, d || 1));
}

function dagUr(d: Date): string {
  return `${d.getUTCFullYear()}-${tvaSiffror(d.getUTCMonth() + 1)}-${tvaSiffror(d.getUTCDate())}`;
}

export function plusDagar(dag: string, n: number): string {
  const d = utc(dag);
  d.setUTCDate(d.getUTCDate() + n);
  return dagUr(d);
}

/** Veckodagen, måndag 0 till söndag 6. */
export function veckodag(dag: string): number {
  return (utc(dag).getUTCDay() + 6) % 7;
}

export const arDag = (v: string | null | undefined): v is string => !!v && /^\d{4}-\d{2}-\d{2}$/.test(v) && !Number.isNaN(utc(v).getTime());

/** Månadens rutnät, måndag först: hela veckor från veckan med den första till veckan med den sista. */
export function manadsrutnat(dag: string): string[][] {
  const forsta = `${dag.slice(0, 7)}-01`;
  const d = utc(forsta);
  d.setUTCMonth(d.getUTCMonth() + 1);
  d.setUTCDate(0);
  const sista = dagUr(d);
  let nu = plusDagar(forsta, -veckodag(forsta));
  const slutet = plusDagar(sista, 6 - veckodag(sista));
  const veckor: string[][] = [];
  while (nu <= slutet) {
    const vecka: string[] = [];
    for (let i = 0; i < 7; i++) vecka.push(plusDagar(nu, i));
    veckor.push(vecka);
    nu = plusDagar(nu, 7);
  }
  return veckor;
}

/** Veckans måndag. */
export const veckansMandag = (dag: string): string => plusDagar(dag, -veckodag(dag));

/**
 * Dagarna läget läser: rutnätets första och sista dag, listans fjorton dagar, eller veckan från måndag
 * till söndag. Vecka på telefon (`smal`) visar en dag i taget.
 */
export function intervall(lage: Kalenderlage, dag: string, smal = false): { fran: string; till: string } {
  if (lage === "manad") {
    const veckor = manadsrutnat(dag);
    return { fran: veckor[0][0], till: veckor[veckor.length - 1][6] };
  }
  if (lage === "vecka") {
    if (smal) return { fran: dag, till: dag };
    const mandag = veckansMandag(dag);
    return { fran: mandag, till: plusDagar(mandag, 6) };
  }
  return { fran: dag, till: plusDagar(dag, LISTDAGAR - 1) };
}

/**
 * Bakåt (-1) eller framåt (1): en månad (till dess första dag), fjorton dagar, en vecka (till dess
 * måndag), eller på telefon i Vecka en dag.
 */
export function flytta(lage: Kalenderlage, dag: string, steg: -1 | 1, smal = false): string {
  if (lage === "lista") return plusDagar(dag, steg * LISTDAGAR);
  if (lage === "vecka") return smal ? plusDagar(dag, steg) : plusDagar(veckansMandag(dag), steg * 7);
  const d = utc(`${dag.slice(0, 7)}-01`);
  d.setUTCMonth(d.getUTCMonth() + steg);
  return dagUr(d);
}

/** Dagen en post står på, i arbetsytans zon. En heldagspost står på sin dag. */
export function dagForPost(post: Pick<Kalenderpost, "start" | "heldag">, zon = STANDARDZON): string {
  if (post.heldag) return post.start.slice(0, 10);
  const d = new Date(post.start);
  if (Number.isNaN(d.getTime())) return post.start.slice(0, 10);
  const delar = new Intl.DateTimeFormat("sv-SE", { timeZone: zon, year: "numeric", month: "2-digit", day: "2-digit" }).formatToParts(d);
  const del = (t: string) => delar.find((p) => p.type === t)?.value ?? "";
  return `${del("year")}-${del("month")}-${del("day")}`;
}

/** Posterna per dag, i den ordning servern lämnade dem (heldag först, sedan tid). */
export function perDag(poster: readonly Kalenderpost[], zon = STANDARDZON): Map<string, Kalenderpost[]> {
  const ut = new Map<string, Kalenderpost[]>();
  for (const p of poster) {
    const dag = dagForPost(p, zon);
    const lista = ut.get(dag);
    if (lista) lista.push(p);
    else ut.set(dag, [p]);
  }
  return ut;
}

/** Klockslaget i arbetsytans zon: "09:30–10:00", "12:00", eller null för en heldagspost. */
export function klockslag(post: Pick<Kalenderpost, "start" | "slut" | "heldag">, zon = STANDARDZON, locale: "sv" | "en" = "sv"): string | null {
  if (post.heldag) return null;
  const start = new Date(post.start);
  if (Number.isNaN(start.getTime())) return null;
  const format = (d: Date) => new Intl.DateTimeFormat(locale === "en" ? "en-GB" : "sv-SE", { hour: "2-digit", minute: "2-digit", hour12: false, timeZone: zon }).format(d);
  const slut = post.slut ? new Date(post.slut) : null;
  return slut && !Number.isNaN(slut.getTime()) ? `${format(start)}–${format(slut)}` : format(start);
}

/** Panelen posten bor i, med dagens adressparametrar. */
export function postHref(post: Pick<Kalenderpost, "lank">, bas: string): string | null {
  const l = post.lank;
  if (!l) return null;
  const id = encodeURIComponent(l.id);
  if (l.slag === "konversation") return `${bas}/leads/konversationer?trad=${id}`;
  if (l.slag === "lead") return `${bas}/leads/alla?lead=${id}`;
  if (l.slag === "uppgift") return `${bas}/uppgifter?uppgift=${id}`;
  return `${bas}/leads/samtal?lead=${id}`;
}

/** Läget ur adressen. Utan val: Lista på telefon, Månad annars. */
export function lageUr(varde: string | null | undefined, smal: boolean): Kalenderlage {
  if (varde === "lista" || varde === "vecka" || varde === "manad") return varde;
  return smal ? "lista" : "manad";
}

/** En rubrik börjar med stor bokstav: "December 2026", "Fredag 4 december". */
export const rubrikform = (s: string): string => s.charAt(0).toLocaleUpperCase("sv-SE") + s.slice(1);

/** Månaden som rubrik i vyraden: "december 2026". */
export function manadsnamn(dag: string, locale: "sv" | "en"): string {
  return new Intl.DateTimeFormat(locale === "en" ? "en-GB" : "sv-SE", { month: "long", year: "numeric", timeZone: "UTC" }).format(utc(dag));
}

/** En dag som rubrik i listan: "fredag 4 december". */
export function dagnamn(dag: string, locale: "sv" | "en"): string {
  return new Intl.DateTimeFormat(locale === "en" ? "en-GB" : "sv-SE", { weekday: "long", day: "numeric", month: "long", timeZone: "UTC" }).format(utc(dag));
}

/** Listans intervall som rubrik: "4–17 dec 2026", eller över ett månadsskifte "28 dec–10 jan". */
export function intervallnamn(fran: string, till: string, locale: "sv" | "en"): string {
  const sprak = locale === "en" ? "en-GB" : "sv-SE";
  const kort = (d: string, ar: boolean) =>
    new Intl.DateTimeFormat(sprak, { day: "numeric", month: "short", ...(ar ? { year: "numeric" } : {}), timeZone: "UTC" }).format(utc(d)).replace(/\./g, "");
  return `${kort(fran, fran.slice(0, 4) !== till.slice(0, 4))}–${kort(till, true)}`;
}

/* -- Vecka med tidsaxel ------------------------------------------------------------------------- */

/** Minuter efter midnatt i arbetsytans zon. */
export function minutPaDagen(iso: string, zon = STANDARDZON): number | null {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return null;
  const delar = new Intl.DateTimeFormat("sv-SE", { timeZone: zon, hour: "2-digit", minute: "2-digit", hour12: false }).formatToParts(d);
  const del = (t: string) => Number(delar.find((p) => p.type === t)?.value ?? "0");
  return (del("hour") % 24) * 60 + del("minute");
}

/** En post utan sluttid får så här mycket plats på axeln. */
export const MINSTA_LANGD = 30;

export type Axelpost = {
  post: Kalenderpost;
  /** Minuter efter midnatt, i zonen. */
  start: number;
  slut: number;
  /** Spalten posten står i när den krockar med andra, och hur många spalter gruppen har. */
  spalt: number;
  spalter: number;
};

/**
 * En dags poster med klockslag lagda på tidsaxeln. Poster som går om varandra delar bredden i spalter,
 * en grupp i taget, så att ingen post döljer en annan. En post som fortsätter efter midnatt slutar vid
 * dagens slut. Heldagsposterna lämnas utanför: de står i raden ovanför axeln.
 */
export function laggPaAxeln(poster: readonly Kalenderpost[], zon = STANDARDZON): Axelpost[] {
  const lagda = poster
    .filter((p) => !p.heldag)
    .map((post) => {
      const start = minutPaDagen(post.start, zon);
      if (start === null) return null;
      const slutMin = post.slut ? minutPaDagen(post.slut, zon) : null;
      const slutISamma = post.slut && dagForPost({ start: post.slut, heldag: false }, zon) === dagForPost(post, zon);
      const slut = slutMin !== null && slutISamma && slutMin > start ? slutMin : post.slut && !slutISamma ? 24 * 60 : start + MINSTA_LANGD;
      return { post, start, slut: Math.min(Math.max(slut, start + 15), 24 * 60), spalt: 0, spalter: 1 };
    })
    .filter((p): p is Axelpost => p !== null)
    .sort((a, b) => a.start - b.start || b.slut - a.slut);
  let grupp: Axelpost[] = [];
  let gruppensSlut = -1;
  const stang = () => {
    const antal = Math.max(1, ...grupp.map((g) => g.spalt + 1));
    for (const g of grupp) g.spalter = antal;
    grupp = [];
  };
  for (const p of lagda) {
    if (p.start >= gruppensSlut && grupp.length) stang();
    const upptagna = new Set(grupp.filter((g) => g.slut > p.start).map((g) => g.spalt));
    let spalt = 0;
    while (upptagna.has(spalt)) spalt++;
    p.spalt = spalt;
    grupp.push(p);
    gruppensSlut = Math.max(gruppensSlut, p.slut);
  }
  if (grupp.length) stang();
  return lagda;
}

/** Timmarna axeln visar: arbetsdagen 8 till 18, utökad så att varje post ryms. */
export function axelnsTimmar(lagda: readonly Axelpost[]): { fran: number; till: number } {
  const fran = Math.min(8, ...lagda.map((p) => Math.floor(p.start / 60)));
  const till = Math.max(18, ...lagda.map((p) => Math.ceil(p.slut / 60)));
  return { fran: Math.max(0, fran), till: Math.min(24, till) };
}
